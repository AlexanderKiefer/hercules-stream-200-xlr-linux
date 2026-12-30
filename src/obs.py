"""obs.py — scenes, recording and stream of OBS on the buttons (obs-websocket 5, part of OBS since 28).

  obs:scene:<name>   switch to this scene
  obs:record         start / stop the recording
  obs:stream         start / stop the stream, after holding the button for a second (stream200.py)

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
EVENTS = 1 << 1 | 1 << 2 | 1 << 6                # Config, Scenes, Outputs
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


def request(ws, kind, **data):
    ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": kind, "requestData": data}}))


def scenes_of(d):
    """Names as in the list of OBS, which sends them from the bottom to the top."""
    return [str(s["sceneName"]) for s in reversed(d.get("scenes") or []) if isinstance(s, dict) and s.get("sceneName")]


def ask(settings, timeout=4):
    """For the window: ("ok", scenes), ("password", []) or ("away", []). Waits, so never call it from a loop."""
    try:
        ws, waiting = connect(settings, 0, timeout)
        try:
            request(ws, "GetSceneList")
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                for msg in waiting:
                    if msg.get("op") == 7 and msg["d"].get("requestId") == "GetSceneList":
                        return "ok", scenes_of(msg["d"].get("responseData") or {})
                waiting = ws.feed()
        finally:
            ws.close()
    except Denied:
        return "password", []
    except (OSError, ValueError):
        pass
    return "away", []


# ---------------------------------------------------------------- the running software


class Client(threading.Thread):
    """Stays connected while it is switched on. The device loop reads the fields and calls do()."""

    def __init__(self, log=lambda *a: None):
        super().__init__(daemon=True)
        self.log = log
        self.ok, self.scene, self.record, self.stream = False, None, False, False
        self.todo = deque()
        self.end, self.fresh = False, False
        self.bell, self.ear = socket.socketpair()       # wakes the thread
        self.bell.setblocking(False)
        self.told = None

    def _ring(self):
        try:
            self.bell.send(b"x")
        except OSError:                          # full: it wakes up anyway
            pass

    def reload(self):
        """The settings were changed."""
        self.fresh = True
        self._ring()

    def stop(self):
        self.end = True
        self._ring()

    def light(self, action):
        """How the button of an "obs:" action looks: "off", "on" or "red" (it runs)."""
        what, _, name = action[4:].partition(":")
        if not self.ok:
            return "off"
        if what == "scene":
            return "on" if name == self.scene else "off"
        if what not in ("record", "stream"):
            return "off"
        return "red" if getattr(self, what) else "on"

    def look(self, action):
        """The same for the display, see panel.LOOKS: "" = nothing special."""
        light = self.light(action)
        return "gone" if not self.ok else "run" if light == "red" else "live" if (
            light == "on" and action[4:10] == "scene:") else ""

    def do(self, arg):
        """Without a connection a press is lost on purpose: nothing may start later."""
        what, _, name = arg.partition(":")
        if not self.ok:
            self.log("OBS not connected, %s ignored", what)
            return
        if what == "scene" and name:
            self.todo.append(("SetCurrentProgramScene", {"sceneName": name}))
        elif what in ("record", "stream"):       # not Toggle: the light says what the press does
            self.todo.append((("Stop" if getattr(self, what) else "Start") + what.capitalize(), {}))
        self._ring()

    def _tell(self, text):
        if text != self.told:                    # not every three seconds
            self.told = text
            self.log("OBS %s", text)

    def _pause(self, seconds):
        """Until something was changed, or this long."""
        if not self.fresh and not self.end and select.select([self.ear], [], [], seconds)[0]:
            self.ear.recv(4096)

    def _lost(self):
        self.ok, self.scene, self.record, self.stream = False, None, False, False
        self.todo.clear()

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
            except Denied:
                self._tell("does not accept the password")
                wait = None                      # OBS shows every try, so not again with the same one
            except Exception as e:               # OBS not started, PC off ...
                self._tell("not connected: %s" % type(e).__name__)
            self._lost()
            while not self.fresh and not self.end:
                self._pause(wait)
                if wait:
                    break
        self.bell.close()
        self.ear.close()

    def _serve(self, ws, waiting):
        for kind in ("GetSceneList", "GetRecordStatus", "GetStreamStatus"):
            request(ws, kind)
        missing, pinged = {"GetSceneList", "GetRecordStatus", "GetStreamStatus"}, time.monotonic()
        waiting = waiting + ws.feed(False)
        while not self.end and not self.fresh:
            for msg in waiting:
                self._take(ws, msg)
                if msg.get("op") == 7:
                    missing.discard(msg["d"].get("requestType"))
            if not missing and not self.ok:
                self.ok = True
                self._tell("connected")
            while self.todo:
                kind, data = self.todo.popleft()
                self.log("OBS %s", kind)
                request(ws, kind, **data)
            now = time.monotonic()
            if now - ws.heard > GONE_S:          # the other PC sleeps
                raise Closed("silent")
            if now - pinged > PING_S:
                pinged = now
                ws.send(b"", 9)
            ready = select.select([ws.sock, self.ear], [], [], 5)[0]
            if self.ear in ready:
                self.ear.recv(4096)
            waiting = ws.feed() if ws.sock in ready else []

    def _take(self, ws, msg):
        d = msg["d"]
        if msg.get("op") == 7:
            kind, status = d.get("requestType"), d.get("requestStatus") or {}
            got = d.get("responseData") or {}
            if not status.get("result"):
                self.log("OBS %s refused: %s", kind, status.get("code"))
            elif kind == "GetSceneList":
                self.scene = got.get("currentProgramSceneName")
            elif kind in ("GetRecordStatus", "GetStreamStatus"):
                setattr(self, kind[3:9].lower(), bool(got.get("outputActive")))
        elif msg.get("op") == 5:
            kind, got = d.get("eventType"), d.get("eventData") or {}
            if kind == "CurrentProgramSceneChanged":
                self.scene = got.get("sceneName")
            elif kind == "SceneNameChanged" and got.get("oldSceneName") == self.scene:
                self.scene = got.get("sceneName")
            elif kind == "CurrentSceneCollectionChanged":
                request(ws, "GetSceneList")
            elif kind in ("RecordStateChanged", "StreamStateChanged"):
                state = str(got.get("outputState")).rpartition("OUTPUT_")[2]
                if state in ("STARTED", "STOPPED", "PAUSED", "RESUMED", "RECONNECTING", "RECONNECTED"):
                    setattr(self, kind[:6].lower(), state != "STOPPED")      # paused is still a recording


# ---------------------------------------------------------------- test


class FakeOBS(threading.Thread):
    """Enough of OBS for the tests: sign-in, three scenes, recording, stream."""

    def __init__(self, password="test only"):
        super().__init__(daemon=True)
        self.password, self.calls, self.conns = password, [], []
        self.scene, self.on = "Game", {"Record": False, "Stream": False}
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
                kind, given, got, ok = msg["d"]["requestType"], msg["d"].get("requestData") or {}, {}, True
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
            check("ask", ask(load()) == ("ok", ["Game", "Camera: Désk", "Pause"]))
            check("ask, wrong", ask(dict(load(), password="x")) == ("password", []) == ask(dict(load(), password="")))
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
            save(dict(load(), password="wrong"))
            c.reload()
            check("wrong password", until(lambda: "OBS does not accept the password" in logs) and not c.ok)
            n = len(logs)
            time.sleep(.4)
            check("only one try", len(logs) == n)
            save(good)
            c.reload()
            check("new password", until(lambda: c.ok))
            save(dict(load(), on=False))
            c.reload()
            check("off", until(lambda: not c.ok))
            c.stop()
            c.join(3)
            check("ends", not c.is_alive())
            check("log without password", not any(fake.password in t for t in logs))
            fake.close()
            check("away", ask(load(), 1) == ("away", []))
        finally:
            path, RETRY_S = real, retry
            fake.close()
    for b in bad:
        print("  obs: %s FAIL" % b)
    print("  obs: sign-in, scenes, recording, stream, lost connection: %s" % ("OK" if not bad else "FAIL"))
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
