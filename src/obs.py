"""obs.py — OBS on the buttons and knobs (obs-websocket 5, part of OBS since 28).

  obs:scene:<name>              switch to this scene
  obs:record                    start / stop the recording
  obs:stream                    start / stop the stream, after holding the button for a second (stream200.py)
  obs:source:<scene>/<source>   show / hide a source or group; for one inside a group the group is the scene
  obs:filter:<source>/<filter>  switch a filter on / off
  obs:media:<source>            play a media source from the start, stop it while it plays
  obs:profile:<name>            use this profile
  obs:collection:<name>         use this scene collection

A knob can have the volume of an audio source: obs:desktop and obs:mic are "Desktop Audio" and "Mic/Aux" in the
audio settings of OBS, whatever they are called there, and obs:input:<name> is any other one. Pushing it mutes.

Address and password are in obs.json next to config.toml, not in a profile, and only the user may read the
file. The password never goes over the network, only a hash of it, but the rest is not encrypted: use it at
home. Nothing here blocks the device loop: Client is a thread, do() only puts something into its list.
"""
import base64
import hashlib
import json
import os
import re
import select
import socket
import struct
import threading
import time
from collections import deque

import paths

STANDARD = {"on": False, "host": "127.0.0.1", "port": 4455, "password": ""}
# Config, Scenes, Inputs, Filters, Outputs, SceneItems, MediaInputs
EVENTS = 1 << 1 | 1 << 2 | 1 << 3 | 1 << 5 | 1 << 6 | 1 << 7 | 1 << 8
METERS = 1 << 16                                 # InputVolumeMeters, 20 a second: only for a knob
SPECIAL = {"obs:desktop": "desktop1", "obs:mic": "mic1"}
PLAYING = {"OBS_MEDIA_STATE_" + s for s in ("PLAYING", "OPENING", "BUFFERING")}
# after these a source may be new, gone, or called differently
CHANGES = {"SceneItemCreated", "SceneItemRemoved", "SceneNameChanged", "InputCreated", "InputRemoved", "InputNameChanged",
           "SourceFilterCreated", "SourceFilterRemoved", "SourceFilterNameChanged", "CurrentSceneCollectionChanged",
           "CurrentProfileChanged"}
WRONG_PASSWORD = 4009                            # close codes of obs-websocket and WebSocket
LIMIT = 8 << 20                                  # bytes of one message
HOLD_S = 1.0                                     # nobody goes live by accident
RETRY_S, PING_S, GONE_S = 3, 10, 25
GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Denied(Exception):
    """OBS does not accept the password."""


class Closed(OSError):
    """The connection has ended."""


# ---------------------------------------------------------------- settings


def path():
    return os.path.join(os.path.dirname(paths.default_config()), "obs.json")


def clean(d):
    """The settings if they can be used, else ValueError with the name of the bad field."""
    host = re.sub(r"^\w+://", "", str(d.get("host") or "").strip()).rstrip("/")
    port = str(d.get("port") or "").strip()
    m = re.fullmatch(r"([^:]+):(\d+)", host)     # pasted together
    if m:
        host, port = m[1], m[2]
    if not re.fullmatch(r"[\w.:%-]{1,253}", host):
        raise ValueError("host")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 0 < int(port) < 65536:
        raise ValueError("port")
    return {"on": d.get("on") is True, "host": host, "port": int(port), "password": str(d.get("password") or "")}


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError, AttributeError):
        return dict(STANDARD)


def save(d):
    d = clean(d)
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    new = path() + ".new"
    try:
        os.unlink(new)                           # left over, maybe with other rights
    except FileNotFoundError:
        pass
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(new, path())


# ---------------------------------------------------------------- connection


def answer(password, salt, challenge):
    """What OBS wants instead of the password."""
    def h(text):
        return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
    return h(h(password + salt) + challenge)


class Socket:
    """The little of WebSocket that OBS needs. feed() returns the messages that are complete."""

    def __init__(self, host, port, timeout=4):
        self.sock = socket.create_connection((host, port), timeout)
        self.rest, self.parts, self.heard = b"", b"", time.monotonic()
        try:
            self._shake(host, port, time.monotonic() + timeout)
        except BaseException:
            self.close()
            raise

    def _shake(self, host, port, end):
        key = base64.b64encode(os.urandom(16))
        self.sock.sendall(("GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n"
                           "Sec-WebSocket-Protocol: obswebsocket.json\r\n\r\n" % (host, port, key.decode())).encode())
        while b"\r\n\r\n" not in self.rest:
            if len(self.rest) > 16384 or time.monotonic() > end:
                raise Closed("no WebSocket")
            self._more()
        head, self.rest = self.rest.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] or base64.b64encode(hashlib.sha1(key + GUID).digest()) not in head:
            raise Closed("no WebSocket")

    def _more(self):
        data = self.sock.recv(65536)
        if not data:
            raise Closed("closed")
        self.rest += data
        self.heard = time.monotonic()

    def send(self, data, op=1):
        data = data.encode() if isinstance(data, str) else data
        n, mask = len(data), os.urandom(4)
        head = bytes((0x80 | op,)) + (bytes((0x80 | n,)) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536
                                      else b"\xff" + struct.pack(">Q", n))
        self.sock.sendall(head + mask + bytes(b ^ mask[i & 3] for i, b in enumerate(data)))

    def feed(self, read=True):
        """Read once (waits up to the timeout of the socket) and return the messages as dicts."""
        if read:
            self._more()
        out = []
        while len(self.rest) >= 2:
            b, n, at = self.rest, self.rest[1] & 127, 2
            if n > 125:
                size = 2 if n == 126 else 8
                if len(b) < 2 + size:
                    break
                n, at = int.from_bytes(b[2:2 + size], "big"), 2 + size
            if n + len(self.parts) > LIMIT or b[1] & 128:
                raise Closed("bad frame")
            if len(b) < at + n:
                break
            data, self.rest = b[at:at + n], b[at + n:]
            op = b[0] & 15
            if op == 8:
                code = int.from_bytes(data[:2], "big")
                raise Denied() if code == WRONG_PASSWORD else Closed("closed with %d" % code)
            if op == 9:
                self.send(data, 10)
            elif op < 3:
                self.parts += data
                if b[0] & 128:
                    whole, self.parts = self.parts, b""
                    msg = json.loads(whole)
                    if not isinstance(msg, dict) or not isinstance(msg.get("d"), dict):
                        raise Closed("bad message")
                    out.append(msg)
        return out

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def connect(settings, events=0, timeout=4):
    """(socket, messages that came already) after the sign-in. Denied, OSError or ValueError if it fails."""
    ws, end = Socket(settings["host"], settings["port"], timeout), time.monotonic() + timeout
    try:
        waiting, read = [], False
        while time.monotonic() < end:
            waiting += ws.feed(read)
            read = True
            while waiting:
                msg = waiting.pop(0)
                if msg.get("op") == 0:
                    d, auth = {"rpcVersion": 1, "eventSubscriptions": events}, msg["d"].get("authentication")
                    if auth:
                        if not settings["password"]:
                            raise Denied()
                        d["authentication"] = answer(settings["password"], str(auth["salt"]), str(auth["challenge"]))
                    ws.send(json.dumps({"op": 1, "d": d}))
                elif msg.get("op") == 2:
                    return ws, waiting
        raise Closed("no answer")
    except KeyError:
        ws.close()
        raise Closed("bad message") from None
    except BaseException:
        ws.close()
        raise


def request(ws, kind, about="", /, **data):
    """`about` comes back with the answer, see answered()."""
    ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": kind + "\n" + about, "requestData": data}}))


def answered(d):
    """(what the request was about, did it work, the answer)"""
    return (str(d.get("requestId")).partition("\n")[2], bool((d.get("requestStatus") or {}).get("result")),
            d.get("responseData") or {})


def pair(a, b):
    """Two names in one action. A name may contain anything."""
    return "/".join(n.replace("%", "%25").replace("/", "%2F") for n in (a, b))


def unpair(arg):
    a, _, b = arg.partition("/")
    return tuple(n.replace("%2F", "/").replace("%25", "%") for n in (a, b))


def is_obs(lane):
    return (lane or "").strip().startswith("obs:")


def _names(rows, key):
    return [str(r[key]) for r in rows or [] if isinstance(r, dict) and r.get(key)]


NOTHING = {"scenes": [], "items": {}, "filters": {}, "media": [], "audio": [], "profiles": [], "collections": [],
           "special": {}}


def ask(settings, timeout=4):
    """For the window: ("ok", what OBS has, as in NOTHING), or "password" or "away" with NOTHING.
    items = {scene or group: its sources}, filters = {source: its filters}. Waits, so never call it from a loop."""
    try:
        ws, waiting = connect(settings, 0, timeout)
        try:
            out, asked = {k: type(v)() for k, v in NOTHING.items()}, [0]

            def want(kind, about="", **data):
                asked[0] += 1
                request(ws, kind, about, **data)

            def inside(name, group=False):
                want("GetGroupSceneItemList" if group else "GetSceneItemList", name, sceneName=name)
                want("GetSourceFilterList", name, sourceName=name)
            for kind in ("GetSceneList", "GetGroupList", "GetInputList", "GetProfileList", "GetSceneCollectionList",
                         "GetSpecialInputs"):
                want(kind)
            end = time.monotonic() + timeout
            while asked[0] and time.monotonic() < end:
                for msg in waiting:
                    if msg.get("op") != 7:
                        continue
                    asked[0] -= 1
                    kind, (about, _ok, d) = msg["d"].get("requestType"), answered(msg["d"])
                    if kind == "GetSceneList":       # OBS sends them from the bottom to the top
                        out["scenes"] = _names(d.get("scenes"), "sceneName")[::-1]
                        for name in out["scenes"]:
                            inside(name)
                    elif kind == "GetGroupList":
                        for name in d.get("groups") or []:
                            inside(str(name), True)
                    elif kind == "GetInputList":
                        for i in d.get("inputs") or []:
                            name = str(i["inputName"])
                            want("GetSourceFilterList", name, sourceName=name)
                            if i.get("inputKindCaps", 2) & 2:                      # it can be heard
                                out["audio"].append(name)
                            if i.get("unversionedInputKind") in ("ffmpeg_source", "vlc_source"):
                                out["media"].append(name)
                    elif kind in ("GetSceneItemList", "GetGroupSceneItemList"):
                        out["items"][about] = list(dict.fromkeys(_names(d.get("sceneItems"), "sourceName")[::-1]))
                    elif kind == "GetSourceFilterList":
                        if d.get("filters"):
                            out["filters"][about] = _names(d["filters"], "filterName")
                    elif kind == "GetSpecialInputs":
                        out["special"] = {k: v for k, v in d.items() if v}
                    elif kind == "GetProfileList":
                        out["profiles"] = [str(p) for p in d.get("profiles") or []]
                    elif kind == "GetSceneCollectionList":
                        out["collections"] = [str(p) for p in d.get("sceneCollections") or []]
                waiting = ws.feed() if asked[0] else []
            if out["scenes"]:
                return "ok", out
        finally:
            ws.close()
    except Denied:
        return "password", NOTHING
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "away", NOTHING


# ---------------------------------------------------------------- the running software


class Client(threading.Thread):
    """Stays connected while it is switched on. The device loop reads the fields and calls do()."""

    def __init__(self, log=lambda *a: None):
        super().__init__(daemon=True)
        self.log = log
        self.heard = lambda: None                # called when a volume or a mute has changed
        self.wanted = frozenset()                # actions and knobs in use, without "obs:"
        self._empty()
        self.todo = deque()
        self.louder = {}                         # source -> volume to be sent, only the newest
        self.end, self.fresh, self.news = False, False, False
        self.bell, self.ear = socket.socketpair()       # wakes the thread
        self.bell.setblocking(False)
        self.told = None
        self.state, self.changes = "asking", 0   # for the window: "ok", "off", "password", "away"; counts CHANGES

    def _empty(self):
        self.ok, self.scene, self.record, self.stream = False, None, False, False
        self.profile = self.collection = None
        self.shown = {}                          # "source:...", "filter:...", "media:..." -> is it on?
        self.items = {}                          # "source:..." -> (scene, number of the source in it)
        self.missing = []                        # knobs whose source is switched off in the audio settings of OBS
        self.special = {}                        # "desktop1", "mic1" -> name of the source
        self.volumes, self.peaks = {}, {}        # source -> [percent, muted, turned here at], (peak, time)

    def watch(self, actions):
        """The buttons and knobs in use, "" and those that are not of OBS are left out."""
        wanted = frozenset(a.strip()[4:] for a in actions if is_obs(a))
        if wanted != self.wanted:
            self.wanted, self.news = wanted, True
            self._ring()

    def _ring(self):
        try:
            self.bell.send(b"x")
        except OSError:                          # full: it wakes up anyway
            pass

    def reload(self):
        """The settings were changed."""
        self.fresh, self.state = True, "asking"
        self._ring()

    def stop(self):
        self.end = True
        self._ring()

    def light(self, action):
        """How the button of an "obs:" action looks: "off", "on" or "red" (it runs)."""
        what, _, name = action[4:].partition(":")
        if not self.ok:
            return "off"
        if what in ("scene", "profile", "collection"):
            return "on" if name == getattr(self, what) else "off"
        if what in ("source", "filter", "media"):
            return "on" if self.shown.get(action[4:]) else "off"
        if what not in ("record", "stream"):
            return "off"
        return "red" if getattr(self, what) else "on"

    def look(self, action):
        """The same for the display, see panel.LOOKS: "" = nothing special."""
        light = self.light(action)
        return "gone" if not self.ok else "run" if light == "red" else "live" if (
            light == "on" and ":" in action[4:]) else ""

    def do(self, arg):
        """Without a connection a press is lost on purpose: nothing may start later."""
        what, _, name = arg.partition(":")
        if not self.ok:
            self.log("OBS not connected, %s ignored", what)
            return
        if what == "scene" and name:
            self.todo.append(("SetCurrentProgramScene", {"sceneName": name}))
        elif what == "profile" and name:
            self.todo.append(("SetCurrentProfile", {"profileName": name}))
        elif what == "collection" and name:
            self.todo.append(("SetCurrentSceneCollection", {"sceneCollectionName": name}))
        elif what == "media" and name:
            self.todo.append(("TriggerMediaInputAction", {"inputName": name, "mediaAction":
                              "OBS_WEBSOCKET_MEDIA_INPUT_ACTION_" + ("STOP" if self.shown.get(arg) else "RESTART")}))
        elif what in ("source", "filter") and arg not in self.shown:
            self.log("OBS %s not found", what)
            self.news = True                     # perhaps it is there now
        elif what == "source":
            scene, number = self.items[arg]
            self.todo.append(("SetSceneItemEnabled", {"sceneName": scene, "sceneItemId": number,
                                                      "sceneItemEnabled": not self.shown[arg]}))
        elif what == "filter":
            source, name = unpair(name)
            self.todo.append(("SetSourceFilterEnabled", {"sourceName": source, "filterName": name,
                                                         "filterEnabled": not self.shown[arg]}))
        elif what in ("record", "stream"):       # not Toggle: the light says what the press does
            self.todo.append((("Stop" if getattr(self, what) else "Start") + what.capitalize(), {}))
        self._ring()

    # ---- knobs. 100 % = 0 dB, and the steps are those of the slider in OBS (cubic).

    def _source(self, lane):
        return self.special.get(SPECIAL[lane]) if lane in SPECIAL else lane.partition(":")[2].partition(":")[2]

    def lane(self, lane):
        """Volume and mute as audio.lane_state gives them, None = not there."""
        v = self.volumes.get(self._source(lane))
        return {"pct": v[0], "muted": v[1]} if v else None

    def volume(self, lane, n, relative):
        name = self._source(lane)
        v = self.volumes.get(name)
        if v:
            v[0], v[2] = max(0, min(100, v[0] + n if relative else n)), time.monotonic()
            self.louder[name] = v[0]
            self._ring()
            self.heard()

    def mute(self, lane):
        name = self._source(lane)
        if name in self.volumes:
            v = self.volumes[name]
            v[1] = not v[1]                      # the next press may come before the answer
            self.todo.append(("SetInputMute", {"inputName": name, "inputMuted": v[1]}))
            self._ring()

    def peak(self, lane):
        """0..1, what is heard now."""
        v, at = self.peaks.get(self._source(lane), (0, 0))
        return v if time.monotonic() - at < .5 else 0

    def _lanes(self):
        return ["obs:" + w for w in self.wanted if "obs:" + w in SPECIAL or w.startswith("input:")]

    def _look_up(self, ws):
        """Ask for everything the buttons and knobs show."""
        self.news = False
        ws.send(json.dumps({"op": 3, "d": {"eventSubscriptions": EVENTS | (METERS if self._lanes() else 0)}}))
        self.shown = {k: v for k, v in self.shown.items() if k in self.wanted}
        for kind in ("GetSceneList", "GetProfileList", "GetSceneCollectionList"):
            request(ws, kind)
        if self._lanes():
            request(ws, "GetSpecialInputs")      # the volumes after that
        for w in self.wanted:
            what, _, name = w.partition(":")
            if what == "source":
                scene, source = unpair(name)
                request(ws, "GetSceneItemId", w, sceneName=scene, sourceName=source)
            elif what == "filter":
                source, name = unpair(name)
                request(ws, "GetSourceFilter", w, sourceName=source, filterName=name)
            elif what == "media":
                request(ws, "GetMediaInputStatus", w, inputName=name)

    def _now(self, state):
        if not self.fresh:                       # else it is about settings that were changed meanwhile
            self.state = state

    def _tell(self, text):
        if text != self.told:                    # not every three seconds
            self.told = text
            self.log("OBS %s", text)

    def _pause(self, seconds):
        """Until something was changed, or this long."""
        if not self.fresh and not self.end and select.select([self.ear], [], [], seconds)[0]:
            self.ear.recv(4096)

    def _lost(self):
        self._empty()
        self.todo.clear()
        self.louder.clear()
        self.heard()

    def run(self):
        while not self.end:
            self.fresh, wait = False, RETRY_S
            settings = load()
            try:
                if settings["on"]:
                    ws, waiting = connect(settings, EVENTS)
                    try:
                        self._serve(ws, waiting)
                    finally:
                        ws.close()
                else:
                    wait = None
                    self._now("off")
            except Denied:
                self._now("password")
                self._tell("does not accept the password")
                wait = None                      # OBS shows every try, so not again with the same one
            except Exception as e:               # OBS not started, PC off ...
                self._now("away")
                self._tell("not connected: %s" % type(e).__name__)
            self._lost()
            while not self.fresh and not self.end:
                self._pause(wait)
                if wait:
                    break
        self.bell.close()
        self.ear.close()

    def _serve(self, ws, waiting):
        self._look_up(ws)
        for kind in ("GetRecordStatus", "GetStreamStatus"):
            request(ws, kind)
        missing, pinged = {"GetSceneList", "GetRecordStatus", "GetStreamStatus"}, time.monotonic()
        looked = pinged
        waiting = waiting + ws.feed(False)
        while not self.end and not self.fresh:
            for msg in waiting:
                self._take(ws, msg)
                if msg.get("op") == 7:
                    missing.discard(msg["d"].get("requestType"))
            if not missing and not self.ok:
                self.ok = True
                self._now("ok")
                self._tell("connected")
            while self.todo:
                kind, data = self.todo.popleft()
                self.log("OBS %s", kind)
                request(ws, kind, **data)
            while self.louder:
                name, n = self.louder.popitem()
                request(ws, "SetInputVolume", inputName=name, inputVolumeMul=(n / 100) ** 3)
            if self.news:
                self._look_up(ws)
            now = time.monotonic()
            if now - ws.heard > GONE_S:          # the other PC sleeps
                raise Closed("silent")
            if now - pinged > PING_S:
                pinged = now
                ws.send(b"", 9)
                if any(not self._source(x) for x in self._lanes()):
                    request(ws, "GetSpecialInputs")        # perhaps it was set up in OBS now
            playing = [k for k, v in self.shown.items() if v and k.startswith("media:")]
            ready = select.select([ws.sock, self.ear], [], [], 1 if playing else 5)[0]
            if playing and now - looked > 1:     # not every way to stop it is reported
                looked = now
                for k in playing:
                    request(ws, "GetMediaInputStatus", k, inputName=k[6:])
            if self.ear in ready:
                self.ear.recv(4096)
            waiting = ws.feed() if ws.sock in ready else []

    def _take(self, ws, msg):
        d = msg["d"]
        if msg.get("op") == 7:
            kind, (about, fine, got) = d.get("requestType"), answered(d)
            if not fine:
                self.log("OBS %s refused: %s", kind, (d.get("requestStatus") or {}).get("code"))
                self.shown.pop(about, None)
                self.volumes.pop(about, None)
            elif kind == "GetSceneList":
                self.scene = got.get("currentProgramSceneName")
            elif kind == "GetProfileList":
                self.profile = got.get("currentProfileName")
            elif kind == "GetSceneCollectionList":
                self.collection = got.get("currentSceneCollectionName")
            elif kind == "GetSceneItemId":
                self.items[about] = unpair(about.partition(":")[2])[0], got.get("sceneItemId")
                request(ws, "GetSceneItemEnabled", about, sceneName=self.items[about][0], sceneItemId=self.items[about][1])
            elif kind == "GetSceneItemEnabled":
                self.shown[about] = bool(got.get("sceneItemEnabled"))
            elif kind == "GetSourceFilter":
                self.shown[about] = bool(got.get("filterEnabled"))
            elif kind == "GetMediaInputStatus":
                self.shown[about] = got.get("mediaState") in PLAYING
            elif kind == "GetSpecialInputs":
                self.special = got
                missing = [x for x in self._lanes() if x in SPECIAL and not got.get(SPECIAL[x])]
                if missing != self.missing:
                    self.missing = missing
                    if missing:
                        self.log("OBS has no %s", ", ".join(sorted(missing)))
                for name in {self._source(x) for x in self._lanes()} - {None, ""}:
                    for ask_for in ("GetInputVolume", "GetInputMute"):
                        request(ws, ask_for, name, inputName=name)
            elif kind in ("GetInputVolume", "GetInputMute"):
                self._sound(about, got)
            elif kind in ("GetRecordStatus", "GetStreamStatus"):
                setattr(self, kind[3:9].lower(), bool(got.get("outputActive")))
        elif msg.get("op") == 5:
            kind, got = d.get("eventType"), d.get("eventData") or {}
            if kind == "InputVolumeMeters":      # by far the most frequent one
                now = time.monotonic()
                for i in got.get("inputs") or []:
                    if i.get("inputName") in self.volumes:
                        self.peaks[i["inputName"]] = max((c[1] for c in i.get("inputLevelsMul") or []), default=0), now
                return
            if kind in CHANGES:
                self.news = True
                self.changes += 1
            if kind in ("InputVolumeChanged", "InputMuteStateChanged"):
                if got.get("inputName") in self.volumes:
                    self._sound(got["inputName"], got)
            elif kind == "SceneItemEnableStateChanged":
                at = got.get("sceneName"), got.get("sceneItemId")
                self.shown.update({k: bool(got.get("sceneItemEnabled")) for k, v in self.items.items()
                                   if v == at and k in self.shown})
            elif kind == "SourceFilterEnableStateChanged":
                k = "filter:" + pair(str(got.get("sourceName")), str(got.get("filterName")))
                if k in self.shown:
                    self.shown[k] = bool(got.get("filterEnabled"))
            elif kind in ("MediaInputPlaybackStarted", "MediaInputPlaybackEnded", "MediaInputActionTriggered"):
                k = "media:" + str(got.get("inputName"))
                if k in self.wanted:
                    request(ws, "GetMediaInputStatus", k, inputName=k[6:])
            elif kind == "CurrentProgramSceneChanged":
                self.scene = got.get("sceneName")
            elif kind == "SceneNameChanged" and got.get("oldSceneName") == self.scene:
                self.scene = got.get("sceneName")
            elif kind in ("RecordStateChanged", "StreamStateChanged"):
                state = str(got.get("outputState")).rpartition("OUTPUT_")[2]
                if state in ("STARTED", "STOPPED", "PAUSED", "RESUMED", "RECONNECTING", "RECONNECTED"):
                    setattr(self, kind[:6].lower(), state != "STOPPED")      # paused is still a recording

    def _sound(self, name, got):
        v = self.volumes.setdefault(name, [0, False, 0])
        if "inputMuted" in got:
            v[1] = bool(got["inputMuted"])
        if "inputVolumeMul" in got and time.monotonic() - v[2] > .5:       # else it is the echo of what was turned here
            v[0] = min(100, round(100 * max(0, float(got["inputVolumeMul"] or 0)) ** (1 / 3)))
        self.heard()


# ---------------------------------------------------------------- test


class FakeOBS(threading.Thread):
    """Enough of OBS for the tests: sign-in, three scenes, a group, filters, media, sound, recording, stream."""
    ITEMS = {"Game": ["Cam/1", "Box"], "Camera: Désk": ["Jingle"], "Pause": [], "Box": ["Logo"]}
    FILTERS = {"Cam/1": ["50 % grey", "Blur"]}
    INPUTS = {"Cam/1": ("dshow_input", 1), "Jingle": ("ffmpeg_source", 3), "Desktop Audio": ("wasapi_output_capture", 2),
              "Mic": ("wasapi_input_capture", 2), "Logo": ("image_source", 1)}

    def __init__(self, password="test only"):
        super().__init__(daemon=True)
        self.password, self.calls, self.conns = password, [], []
        self.scene, self.on = "Game", {"Record": False, "Stream": False}
        self.enabled = {**{(s, i): True for s in self.ITEMS for i in range(1, 3)}, ("Cam/1", "50 % grey"): False,
                        ("Cam/1", "Blur"): True}
        self.desktop = "Desktop Audio"
        self.playing, self.profile, self.collection, self.meters = False, "Main", "Home", []
        self.sound = {n: [1.0, False] for n, (_, caps) in self.INPUTS.items() if caps & 2}
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    @staticmethod
    def pack(d, op=1):
        b = d if isinstance(d, bytes) else json.dumps(d).encode()
        return bytes((0x80 | op,)) + (bytes((len(b),)) if len(b) < 126 else b"\x7e" + struct.pack(">H", len(b))) + b

    def event(self, kind, **data):
        for c in list(self.conns):
            try:
                c.sendall(self.pack({"op": 5, "d": {"eventType": kind, "eventIntent": 1, "eventData": data}}))
            except OSError:
                pass

    def run_output(self, what, on):
        self.on[what] = on
        for state in ("STARTING", "STARTED") if on else ("STOPPING", "STOPPED"):
            self.event(what + "StateChanged", outputActive=state == "STARTED", outputState="OBS_WEBSOCKET_OUTPUT_" + state)

    def switch(self, scene):
        self.scene = scene
        self.event("CurrentProgramSceneChanged", sceneName=scene)

    def level(self, **peaks):
        """One message of the level meters, only for those who want them."""
        every, self.conns = self.conns, list(self.meters)
        self.event("InputVolumeMeters", inputs=[{"inputName": n.replace("_", " "), "inputLevelsMul": [[v / 2, v, v], [0, v / 3, 0]]}
                                                for n, v in peaks.items()])
        self.conns = every

    def more(self, kind, d):
        """(answer or None, event to send after it)"""
        place, name = d.get("sceneName"), d.get("sourceName") or d.get("inputName")
        if kind == "GetGroupList":
            return {"groups": ["Box"]}, None
        if kind == "GetInputList":
            return {"inputs": [{"inputName": n, "unversionedInputKind": k, "inputKindCaps": c}
                               for n, (k, c) in self.INPUTS.items()]}, None
        if kind in ("GetSceneItemList", "GetGroupSceneItemList"):
            return {"sceneItems": [{"sourceName": n, "sceneItemId": i + 1} for i, n in enumerate(self.ITEMS[place])][::-1]}, None
        if kind == "GetSourceFilterList":
            return {"filters": [{"filterName": n} for n in self.FILTERS.get(name, [])]}, None
        if kind == "GetSceneItemId":
            here = self.ITEMS.get(place, [])
            return ({"sceneItemId": here.index(name) + 1} if name in here else None), None
        if kind == "GetSceneItemEnabled":
            return {"sceneItemEnabled": self.enabled[place, d["sceneItemId"]]}, None
        if kind == "SetSceneItemEnabled":
            self.enabled[place, d["sceneItemId"]] = d["sceneItemEnabled"]
            return {}, ("SceneItemEnableStateChanged", d)
        if kind == "GetSourceFilter":
            on = self.enabled.get((name, d["filterName"]))
            return (None if on is None else {"filterEnabled": on}), None
        if kind == "SetSourceFilterEnabled":
            self.enabled[name, d["filterName"]] = d["filterEnabled"]
            return {}, ("SourceFilterEnableStateChanged", d)
        if kind == "GetMediaInputStatus":
            return {"mediaState": "OBS_MEDIA_STATE_" + ("PLAYING" if self.playing else "ENDED")}, None
        if kind == "TriggerMediaInputAction":
            self.playing = d["mediaAction"].endswith("RESTART")
            return {}, ("MediaInputActionTriggered", d)
        if kind == "GetProfileList":
            return {"currentProfileName": self.profile, "profiles": ["Main", "Test"]}, None
        if kind == "SetCurrentProfile":
            self.profile = d["profileName"]
            return {}, ("CurrentProfileChanged", d)
        if kind == "GetSceneCollectionList":
            return {"currentSceneCollectionName": self.collection, "sceneCollections": ["Home", "Away"]}, None
        if kind == "SetCurrentSceneCollection":
            self.collection = d["sceneCollectionName"]
            return {}, ("CurrentSceneCollectionChanged", d)
        if kind == "GetSpecialInputs":
            return {"desktop1": self.desktop, "desktop2": None, "mic1": "Mic"}, None
        if kind in ("GetInputVolume", "GetInputMute"):
            v = self.sound.get(name)
            return v and {"inputVolumeMul": v[0], "inputMuted": v[1]} if kind[8:] == "Volume" else v and {"inputMuted": v[1]}, None
        if kind == "SetInputVolume":
            self.sound[name][0] = d["inputVolumeMul"]
            return {}, ("InputVolumeChanged", d)
        if kind == "SetInputMute":
            self.sound[name][1] = d["inputMuted"]
            return {}, ("InputMuteStateChanged", d)
        return {}, None

    def _frames(self, c):
        b = b""
        while True:
            while len(b) >= 6 and len(b) >= 6 + (b[1] & 127) + (2 + int.from_bytes(b[2:4], "big") - 126
                                                               if b[1] & 127 == 126 else 0):
                n, at = b[1] & 127, 2
                if n == 126:
                    n, at = int.from_bytes(b[2:4], "big"), 4
                mask, data = b[at:at + 4], b[at + 4:at + 4 + n]
                yield b[0] & 15, bytes(x ^ mask[i & 3] for i, x in enumerate(data))
                b = b[at + 4 + n:]
            d = c.recv(65536)
            if not d:
                return
            b += d

    def _client(self, c):
        try:
            head = b""
            while b"\r\n\r\n" not in head:
                head += c.recv(4096)
            key = re.search(rb"Sec-WebSocket-Key: (\S+)", head)[1]
            hello = json.dumps({"op": 0, "d": {"rpcVersion": 1, "authentication": {"challenge": "c+=", "salt": "s="}}}).encode()
            c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: "
                      + base64.b64encode(hashlib.sha1(key + GUID).digest()) + b"\r\n\r\n"
                      + bytes((1, 9)) + hello[:9] + bytes((0x80, len(hello) - 9)) + hello[9:])       # in two parts
            for op, data in self._frames(c):
                if op == 9:
                    c.sendall(self.pack(data, 10))
                if op != 1:
                    continue
                msg = json.loads(data)
                if msg["op"] == 1:
                    if msg["d"].get("authentication") != answer(self.password, "s=", "c+="):
                        c.sendall(self.pack(struct.pack(">H", WRONG_PASSWORD), 8))
                        return
                    c.sendall(self.pack({"op": 2, "d": {"negotiatedRpcVersion": 1}}))
                    if msg["d"]["eventSubscriptions"]:
                        self.conns.append(c)
                    continue
                if msg["op"] == 3:
                    self.meters = [c] if msg["d"]["eventSubscriptions"] & METERS else []
                    c.sendall(self.pack({"op": 2, "d": {"negotiatedRpcVersion": 1}}))
                    continue
                kind, given, ok = msg["d"]["requestType"], msg["d"].get("requestData") or {}, True
                got, after = self.more(kind, given)
                if got is None:
                    got, ok = {}, False
                self.calls.append((kind, given))
                if kind == "GetSceneList":
                    got = {"currentProgramSceneName": self.scene, "scenes": [
                        {"sceneIndex": i, "sceneName": n} for i, n in enumerate(("Pause", "Camera: Désk", "Game"))]}
                elif kind in ("GetRecordStatus", "GetStreamStatus"):
                    got = {"outputActive": self.on[kind[3:9]]}
                elif kind == "SetCurrentProgramScene":
                    ok = given["sceneName"] in ("Pause", "Camera: Désk", "Game")
                c.sendall(self.pack({"op": 7, "d": {"requestType": kind, "requestId": msg["d"]["requestId"],
                                                    "requestStatus": {"result": ok, "code": 100 if ok else 600},
                                                    "responseData": got}}))
                if kind == "SetCurrentProgramScene" and ok:
                    self.switch(given["sceneName"])
                elif after:
                    self.event(after[0], **after[1])
                elif kind[:4] == "Stop" or kind[:5] == "Start":
                    self.run_output(kind[-6:], kind[:5] == "Start")
        except (OSError, KeyError, TypeError):
            pass
        finally:
            if c in self.conns:
                self.conns.remove(c)
            c.close()

    def drop(self):
        for c in list(self.conns):
            c.shutdown(socket.SHUT_RDWR)

    def close(self):
        try:
            self.srv.shutdown(socket.SHUT_RDWR)  # else accept() still takes one
        except OSError:                          # closed already
            pass
        self.srv.close()
        self.drop()


def until(what, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(.01)
    return False


def selftest():
    """Offline: the whole way against a small copy of OBS on this computer."""
    global path, RETRY_S
    import tempfile
    real, retry, logs, bad = path, RETRY_S, [], []

    def check(name, ok):
        if not ok:
            bad.append(name)
    # the example of the obs-websocket documentation has no result, so this one is checked by hand with openssl
    check("answer", answer("supersecretpassword", "lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=",
                           "+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=") == "1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4=")
    fake = FakeOBS()
    with tempfile.TemporaryDirectory() as tmp:
        path, RETRY_S = lambda: os.path.join(tmp, "sub", "obs.json"), .1
        try:
            good = {"on": True, "host": "ws://127.0.0.1:%d/" % fake.port, "port": 1, "password": fake.password}
            check("no file", load() == STANDARD)
            save(good)
            check("file", load() == dict(good, host="127.0.0.1", port=fake.port) and os.stat(path()).st_mode & 0o777 == 0o600)
            for wrong in ({"host": "a b"}, {"host": ""}, {"port": "x"}, {"port": 70000}):
                try:
                    clean(dict(good, host="pc", port=4455) | wrong)
                    check("refuses %s" % wrong, False)
                except ValueError as e:
                    check("names the field", str(e) in wrong)
            state, has = ask(load())
            check("ask", state == "ok" and has == {
                "scenes": ["Game", "Camera: Désk", "Pause"], "items": FakeOBS.ITEMS, "filters": FakeOBS.FILTERS,
                "media": ["Jingle"], "audio": ["Jingle", "Desktop Audio", "Mic"], "profiles": ["Main", "Test"],
                "collections": ["Home", "Away"], "special": {"desktop1": "Desktop Audio", "mic1": "Mic"}})
            check("ask, wrong", ask(dict(load(), password="x")) == ("password", NOTHING) == ask(dict(load(), password="")))
            check("two names", all(unpair(pair(*n)) == n for n in (("a/b", "50 %"), ("%2F", "x/%25"))) and
                  pair("a/b", "50 %") == "a%2Fb/50 %25")
            c = Client(lambda t, *a: logs.append(t % a))
            c.do("record")                       # not connected: lost
            check("dark", c.light("obs:record") == "off" == c.light("obs:scene:Game") and c.look("obs:record") == "gone")
            c.start()
            check("connects", until(lambda: c.ok) and not [k for k, _ in fake.calls if k[:3] != "Get"])
            check("lights", [c.light("obs:" + a) for a in ("scene:Game", "scene:Pause", "record", "stream", "x")] == [
                "on", "off", "on", "on", "off"])
            c.do("scene:Camera: Désk")
            check("scene", until(lambda: c.light("obs:scene:Camera: Désk") == "on") and c.light("obs:scene:Game") == "off")
            fake.switch("Pause")
            check("scene changed in OBS", until(lambda: c.scene == "Pause"))
            fake.scene = "Break"
            fake.event("SceneNameChanged", oldSceneName="Pause", sceneName="Break")
            check("scene renamed", until(lambda: c.scene == "Break"))
            c.do("scene:gone")
            check("scene that is gone", until(lambda: any("refused: 600" in t for t in logs)) and c.ok)
            c.do("record")
            check("record", until(lambda: c.light("obs:record") == "red") and fake.calls[-1][0] == "StartRecord")
            fake.event("RecordStateChanged", outputActive=False, outputState="OBS_WEBSOCKET_OUTPUT_PAUSED")
            c.do("stream")
            check("paused is red", until(lambda: c.light("obs:stream") == "red") and c.light("obs:record") == "red")
            c.do("record")
            check("record stops", until(lambda: c.light("obs:record") == "on") and fake.calls[-1][0] == "StopRecord")
            fake.scene = "Game"
            fake.drop()
            check("comes back", until(lambda: not c.ok) and until(lambda: c.ok) and c.scene == "Game" and c.stream)
            cam, logo = "source:" + pair("Game", "Cam/1"), "source:Box/Logo"
            grey, jingle, lanes = "filter:" + pair("Cam/1", "50 % grey"), "media:Jingle", ("obs:desktop", "obs:mic", "obs:input:Jingle")
            c.watch(["", "hw:mic", "none", *("obs:" + a for a in (cam, logo, grey, jingle, "source:Game/gone")), *lanes])
            check("states", until(lambda: [c.shown.get(k) for k in (cam, logo, grey, jingle)] == [True, True, False, False]))
            check("no such source", "source:Game/gone" not in c.shown and c.ok and c.look("obs:source:Game/gone") == "")
            for a in (cam, logo, grey, jingle, "source:Game/gone", "profile:Test", "collection:Away"):
                c.do(a)
            check("switched", until(lambda: [c.look("obs:" + k) for k in (cam, logo, grey, jingle)] == ["", "", "live", "live"])
                  and fake.enabled["Game", 1] is fake.enabled["Box", 1] is False)
            check("profile, collection", until(lambda: c.light("obs:profile:Test") == "on" == c.light("obs:collection:Away")))
            fake.playing = False                 # it has ended without a word
            check("media ended", until(lambda: c.light("obs:" + jingle) == "off"))
            fake.enabled["Game", 1] = True
            fake.event("SceneItemEnableStateChanged", sceneName="Game", sceneItemId=1, sceneItemEnabled=True)
            check("shown in OBS", until(lambda: c.light("obs:" + cam) == "on"))
            check("volumes", until(lambda: [c.lane(x) for x in lanes] == [{"pct": 100, "muted": False}] * 3) and
                  c.lane("obs:input:gone") is None)
            for _ in range(10):
                c.volume("obs:mic", -5, True)
            c.volume("obs:input:gone", 5, True)
            check("turned", c.lane("obs:mic")["pct"] == 50 and until(lambda: abs(fake.sound["Mic"][0] - .125) < 1e-6))
            c.mute("obs:mic")
            check("muted", c.lane("obs:mic")["muted"] and until(lambda: fake.sound["Mic"][1]))
            time.sleep(.55)
            fake.event("InputVolumeChanged", inputName="Mic", inputVolumeMul=.512, inputVolumeDb=-5.8)
            check("turned in OBS", until(lambda: c.lane("obs:mic") == {"pct": 80, "muted": True}))
            check("level", until(lambda: fake.level(Desktop_Audio=.5) or c.peak("obs:desktop") == .5) and not c.peak("obs:mic"))
            fake.desktop, n = None, c.changes
            fake.event("InputRemoved", inputName="Desktop Audio")
            check("no desktop audio", until(lambda: "OBS has no obs:desktop" in logs) and c.lane("obs:desktop") is None and
                  c.lane("obs:mic") and c.changes == n + 1)
            fake.desktop = "Desktop Audio"
            fake.event("InputCreated", inputName="Desktop Audio")
            check("desktop audio is back", until(lambda: c.lane("obs:desktop")))
            c.watch(["obs:record"])
            check("no meters without a knob", until(lambda: not fake.meters))
            save(dict(load(), password="wrong"))
            c.reload()
            check("wrong password", until(lambda: "OBS does not accept the password" in logs) and not c.ok and until(lambda: c.state == "password"))
            n = len(logs)
            time.sleep(.4)
            check("only one try", len(logs) == n)
            save(good)
            c.reload()
            check("new password", until(lambda: c.ok) and until(lambda: c.state == "ok"))
            save(dict(load(), on=False))
            c.reload()
            check("off", until(lambda: c.state == "off") and not c.ok)
            c.stop()
            c.join(3)
            check("ends", not c.is_alive())
            check("log without password", not any(fake.password in t for t in logs))
            fake.close()
            check("away", ask(load(), 1) == ("away", NOTHING))
        finally:
            path, RETRY_S = real, retry
            fake.close()
    for b in bad:
        print("  obs: %s FAIL" % b)
    print("  obs: sign-in, scenes, recording, stream, sources, filters, media, volume, lost connection: %s" % ("OK" if not bad else "FAIL"))
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
