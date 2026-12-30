"""discord.py — Discord on buttons and knobs, over the local connection (RPC) Discord has for that.

  discord:mute                 mute / unmute yourself in Discord, so that the others see it, too
  discord:deaf                 the same for what you hear
  discord:mode                 push to talk / voice activity
  discord:channel:<id>/<name>  join this voice channel, or leave it; the name is only for people
  discord:leave                hang up
  discord:user:<id>/<name>     mute this member for yourself; on a knob its volume
  discord:uservol:+10:<id>/<name>  this member louder, quieter (-10) or as loud as this (50)
  discord:output, :input       only on a knob: the volume of Discord, and of your microphone there

Discord lets only an application it knows do that, and one it has not approved only for its own testers. So
everybody uses an application of their own: its ID (and the client secret, if Discord insists on it) is in
discord.json next to config.toml together with the token Discord gives. Only the user may read the file.
Nothing here blocks the device loop: Client is a thread, do() only puts something into its list.

Discord lets an application connect only about twice a minute; whoever comes too early gets no answer for a long time,
and it does not help to try again. So only the running software is connected, and patient. The window reads what
Client(share=True) writes to a file in the private runtime folder.

Discord undoes what was set here when the connection ends: a microphone muted here is open again then.
Volumes are 0 to 100 percent. Discord can go up to 200; what is louder there is shown as 100.
"""
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import select
import socket
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import deque

import paths

STANDARD = {"on": False, "id": "", "secret": "", "token": "", "refresh": "", "until": 0, "mark": ""}      # mark: a new one with each sign-in
SCOPES = ["rpc", "rpc.voice.read", "rpc.voice.write"]
TOKEN_URL = "https://discord.com/api/oauth2/token"
PORTAL = "https://discord.com/developers/applications"
REDIRECT = "http://127.0.0.1"                    # must be in the application, nothing is ever opened there
APPS = "com.discordapp.Discord", "com.discordapp.DiscordPTB", "com.discordapp.DiscordCanary"
HANDSHAKE, FRAME, CLOSE, PING, PONG = range(5)
LIMIT = 4 << 20                                  # bytes of one message
ALLOW_S = 180                                    # time to press "Authorize" in Discord
PATIENCE_S = 70                                  # for the handshake, see above
RETRY_S, EARLY_S = 5, 86400


class Closed(OSError):
    """The connection has ended."""


class Gone(Closed):
    """Discord is not running."""


class Refused(Exception):
    """Discord does not want this. what: "id", "secret", "again" (sign in again),
    "redirect" or "public" (missing in the application) or "refused"; text: its words."""

    def __init__(self, what, text=""):
        super().__init__(what)
        self.what, self.text = what, text


# ---------------------------------------------------------------- settings


def path():
    return os.path.join(os.path.dirname(paths.default_config()), "discord.json")


def clean(d):
    """The settings if they can be used, else ValueError."""
    number, secret = str(d.get("id") or "").strip(), str(d.get("secret") or "").strip()
    if number and not re.fullmatch(r"[0-9]{15,21}", number):
        raise ValueError("id")
    until = d.get("until")
    return {"on": d.get("on") is True, "id": number, "secret": secret, "token": str(d.get("token") or ""),
            "refresh": str(d.get("refresh") or ""), "mark": str(d.get("mark") or ""), "until": until if isinstance(until, (int, float)) else 0}


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError, AttributeError):
        return dict(STANDARD)


def save(d):
    d = clean(d)
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    new = "%s.%d.new" % (path(), os.getpid())    # the window and the running software both write it
    try:
        os.unlink(new)
    except FileNotFoundError:
        pass
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(new, path())


# ---------------------------------------------------------------- connection


def places():
    """Where the socket of Discord may be: as Flatpak, Snap or package. Only in the folder of the user, because
    anybody could put one into /tmp."""
    run = os.environ.get("XDG_RUNTIME_DIR")
    if not run:
        return []
    inside = [os.path.join("app", a) for a in APPS] + [""] + [
        os.path.join(".flatpak", a, "xdg-run") for a in APPS] + ["snap.discord"]
    return [os.path.join(run, d, "discord-ipc-%d" % n) for d in inside for n in range(10)]


class Pipe:
    """The connection after the handshake. feed() returns the messages that are complete."""

    def __init__(self, number, timeout=5, ended=lambda: False):
        self.rest, self.sock = b"", None
        for p in places():
            if os.path.exists(p):
                s = socket.socket(socket.AF_UNIX)
                s.settimeout(timeout)
                try:
                    s.connect(p)
                    self.sock = s
                    break
                except OSError:                  # left over from a Discord that has ended
                    s.close()
        if not self.sock:
            raise Gone("Discord is not running")
        try:
            self.send({"v": 1, "client_id": number}, HANDSHAKE)
            end = time.monotonic() + PATIENCE_S
            while not (select.select([self.sock], [], [], .2)[0] and any(m.get("evt") == "READY" for m in self.feed())):
                if time.monotonic() > end or ended():
                    raise Closed("no answer")
        except BaseException:
            self.close()
            raise

    def send(self, msg, op=FRAME):
        data = json.dumps(msg).encode()
        self.sock.sendall(struct.pack("<II", op, len(data)) + data)

    def ask(self, cmd, evt=None, **args):
        """Returns the number the answer comes with."""
        nonce = str(uuid.uuid4())
        self.send({"cmd": cmd, "args": args, "nonce": nonce, **({"evt": evt} if evt else {})})
        return nonce

    def feed(self):
        """Read once (waits up to the timeout of the socket)."""
        data = self.sock.recv(65536)
        if not data:
            raise Closed("closed")
        self.rest += data
        out = []
        while len(self.rest) >= 8:
            op, n = struct.unpack_from("<II", self.rest)
            if n > LIMIT:
                raise Closed("bad frame")
            if len(self.rest) < 8 + n:
                break
            msg, self.rest = json.loads(self.rest[8:8 + n] or b"{}"), self.rest[8 + n:]
            if not isinstance(msg, dict):
                raise Closed("bad message")
            if op == CLOSE:
                if msg.get("code") == 4000:
                    raise Refused("id")
                raise Closed("closed with %s" % msg.get("code"))
            if op == PING:
                self.send(msg, PONG)
            elif op == FRAME:
                out.append(msg)
        return out

    def wait(self, nonce, seconds, ended=lambda: False):
        """The answer to ask(), as its data."""
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ended():
            if select.select([self.sock], [], [], .2)[0]:
                for m in self.feed():
                    if m.get("nonce") == nonce:
                        data = m.get("data") or {}
                        if m.get("evt") == "ERROR":
                            text = str(data.get("message") or data.get("code"))
                            raise Refused("redirect" if "redirect_uri" in text else "refused", text)
                        return data
        raise Closed("no answer")

    def close(self):
        try:
            self.sock.close()
        except (OSError, AttributeError):
            pass


# ---------------------------------------------------------------- sign-in


def _token(settings, **form):
    """Ask Discord for a token; returns the settings with it."""
    form["client_id"] = settings["id"]
    if settings["secret"]:
        form["client_secret"] = settings["secret"]
    req = urllib.request.Request(TOKEN_URL, urllib.parse.urlencode(form).encode(), {
        "Content-Type": "application/x-www-form-urlencoded", "User-Agent": "hercules-stream"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            got = json.load(r)
        return dict(settings, token=str(got["access_token"]), refresh=str(got.get("refresh_token") or ""),
                    until=time.time() + float(got.get("expires_in") or 0))
    except urllib.error.HTTPError as e:
        if e.code not in (400, 401):             # Discord has a problem, not we
            raise Closed("HTTP %d" % e.code) from None
        try:
            why = json.load(e)
        except ValueError:
            why = {}
        why = why if isinstance(why, dict) else {}
        text = str(why.get("error_description") or why.get("error") or e.code)
        raise Refused("secret" if why.get("error") in ("invalid_client", "unauthorized_client") else
                      "redirect" if "redirect_uri" in text else "again", text) from None
    except (KeyError, TypeError, ValueError):
        raise Closed("bad answer") from None


def sign_in(settings, ended=lambda: False):
    """For the window: Discord asks the user, then the settings with the token. Waits, so call it in a thread.
    Refused or OSError if it does not work."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    pipe = Pipe(settings["id"], ended=ended)
    try:
        code = pipe.wait(pipe.ask("AUTHORIZE", client_id=settings["id"], scopes=SCOPES, code_challenge=challenge,
                                  code_challenge_method="S256"), ALLOW_S, ended).get("code")
    finally:
        pipe.close()
    if not code:
        raise Refused("refused", "no code")
    got = _token(settings, grant_type="authorization_code", code=code, redirect_uri=REDIRECT, code_verifier=verifier)
    try:                                         # else it would only be noticed when the token ends, days later
        return dict(_token(got, grant_type="refresh_token", refresh_token=got["refresh"]), mark=secrets.token_hex(4))
    except Refused as e:
        raise Refused("public" if e.what == "secret" and not settings["secret"] else e.what, e.text) from None


def fresh(old):
    """The settings with a new token instead of `old`. A refresh token works only once, and the window and the
    running software may both want one: the second one takes what the first one got."""
    import fcntl
    with open(path() + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = load()
        if now["token"] != old:
            return now
        if not now["refresh"]:
            raise Refused("again")
        now = _token(now, grant_type="refresh_token", refresh_token=now["refresh"])
        save(now)
        return now


# ---------------------------------------------------------------- the running software


def names(rows):
    """{name: id} of guilds or channels; a name that is there twice gets a number."""
    out = {}
    for r in rows:
        name, n = str(r.get("name") or r["id"]), 2
        while name in out:
            name, n = "%s (%d)" % (r["name"], n), n + 1
        out[name] = str(r["id"])
    return out


def ident(arg):
    """"<id>/<name>" -> id"""
    return arg.partition("/")[0]


def shared_path():
    run = os.environ.get("XDG_RUNTIME_DIR")
    return run and os.path.join(run, "hercules-stream-discord.json")


def shared():
    """For the window: {"state", "mark", "channels", "members"} of the running software, None if there is none."""
    try:
        with open(shared_path(), encoding="utf-8") as f:
            d = json.load(f)
        os.kill(d["pid"], 0)
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Client(threading.Thread):
    """Stays connected while it is switched on. The device loop reads the fields and calls do(), volume() and
    mute_lane(). share: write down for the window how it is, see shared()."""

    def __init__(self, log=lambda *a: None, share=False):
        super().__init__(daemon=True)
        self.log, self.share, self.written, self.mark = log, share, None, ""
        self.heard = lambda: None                # something has changed
        self.state = "asking"                    # for the window: "ok", "off", "away" or what of Refused
        self.ok = False
        self._empty()
        self.end, self.renew, self.again, self.told = False, False, False, None
        self.bell, self.ear = socket.socketpair()       # wakes the thread
        self.bell.setblocking(False)

    def _empty(self):
        self.mute = self.deaf = self.talk = False       # talk: push to talk
        self.loud = {}                           # "input", "output" -> percent
        self.channel, self.me = None, None       # ids: the voice channel you are in, yourself
        self.members = {}                        # id -> [name, volume, muted by you], without yourself
        self.channels = {}                       # after look_again(): server -> {voice channel: id}
        self.todo = {}                           # "voice", "channel" or (user,) -> the newest arguments
        self.sent = {}                           # number of the question -> (which of todo, when)

    def _ring(self):
        try:
            self.bell.send(b"x")
        except OSError:                          # full: it wakes up anyway
            pass

    def reload(self):
        """The settings were changed."""
        self.renew, self.state = True, "asking"
        self._ring()

    def look_again(self):
        """Read servers and channels anew."""
        self.again = True
        self._ring()

    def stop(self):
        self.end = True
        self._ring()

    def light(self, action):
        """As obs.Client.light: "off", "on" or "red" (muted)."""
        what, _, arg = action[8:].partition(":")
        if not self.ok:
            return "off"
        if what in ("mute", "deaf"):
            return "red" if self.deaf or what == "mute" and self.mute else "on"
        if what == "channel":
            return "on" if self.channel == ident(arg) else "off"
        if what == "uservol":
            return "on" if ident(arg.partition(":")[2]) in self.members else "off"
        if what == "user":
            m = self.members.get(ident(arg))
            return "off" if not m else "red" if m[2] else "on"
        return "on" if what == "mode" or what == "leave" and self.channel else "off"

    def look(self, action):
        what, light = action[8:].partition(":")[0], self.light(action)
        if not self.ok or light == "off" and what in ("leave", "user", "uservol"):
            return "gone"                        # nothing to hang up, member not there
        return "run" if light == "red" else "live" if (
            what == "channel" and light == "on" or what == "mode" and self.talk) else ""

    def _put(self, key, **args):
        """Only the newest value of each counts, the thread sends it as soon as Discord has answered the last one."""
        if not self.ok:
            return
        self.todo[key] = {**self.todo.get(key, {}), **args}
        self._ring()
        self.heard()

    def do(self, arg):
        """Without a connection a press is lost on purpose: nothing may happen later."""
        what, _, name = arg.partition(":")
        if not self.ok:
            self.log("DISCORD not connected, %s ignored", what)
        elif what == "mute":                     # as in Discord: speaking again ends "deafened", too
            quiet = self.mute or self.deaf
            args = {"mute": not quiet, **({"deaf": False} if self.deaf else {})}
            self.mute, self.deaf = not quiet, False          # the next press may come before the answer
            self._put("voice", **args)
        elif what == "deaf":
            self.deaf = not self.deaf
            self._put("voice", deaf=self.deaf)
        elif what == "mode":
            self.talk = not self.talk
            self._put("voice", mode={"type": "PUSH_TO_TALK" if self.talk else "VOICE_ACTIVITY"})
        elif what in ("channel", "leave") and self._busy("channel"):
            pass                                 # Discord is still at it: a second press would undo the first
        elif what == "channel" and ident(name) not in ("", self.channel):
            self._put("channel", channel_id=ident(name), force=True)         # the press is the consent to move
        elif what in ("channel", "leave") and self.channel:
            self._put("channel", channel_id=None)
        elif what == "uservol":
            step, _, who = name.partition(":")
            if re.fullmatch(r"[+-]?\d{1,3}", step):
                self.volume("discord:user:" + who, int(step), step[0] in "+-")
        elif what == "user":
            self.mute_lane("discord:user:" + name)

    def lane(self, lane):
        """Volume and mute as audio.lane_state gives them, None = not there."""
        what, _, name = lane[8:].partition(":")
        if what == "user":
            m = self.members.get(ident(name))
            return {"pct": min(100, m[1]), "muted": m[2]} if m else None
        return {"pct": min(100, self.loud[what]), "muted": self.deaf or what == "input" and self.mute
                } if what in self.loud else None

    def volume(self, lane, n, relative):
        now = self.lane(lane)
        if not now or not self.ok:
            return
        what, _, name = lane[8:].partition(":")
        n = max(0, min(100, now["pct"] + n if relative else n))
        if what == "user":
            self.members[ident(name)][1] = n
            self._put((ident(name),), volume=n)
        else:                                    # without the device: Discord would open it again for every step
            self.loud[what] = n
            self._put("voice", **{what: {"volume": n}})

    def mute_lane(self, lane):
        """The knob was pushed."""
        what, _, name = lane[8:].partition(":")
        if what == "user":
            m = self.members.get(ident(name))
            if m and self.ok:
                m[2] = not m[2]
                self._put((ident(name),), mute=m[2])
        elif what in ("input", "output"):
            self.do("mute" if what == "input" else "deaf")

    def peak(self, lane):
        """Discord does not say how loud it is."""
        return 0

    def _tell(self, text):
        if text != self.told:                    # not every few seconds
            self.told = text
            self.log("DISCORD %s", text)

    def _changed(self):
        self.heard()
        if self.share and shared_path():
            now = {"pid": os.getpid(), "state": self.state, "mark": self.mark, "channels": self.channels,
                   "members": names([{"id": k, "name": m[0]} for k, m in self.members.items()])}
            if now != self.written:
                self.written = now
                try:
                    new = shared_path() + ".new"
                    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                        json.dump(now, f)
                    os.replace(new, shared_path())
                except OSError as e:
                    self._tell("cannot tell the window: %s" % type(e).__name__)

    def run(self):
        while not self.end:
            self.renew, wait, state = False, None, "off"
            settings = load()
            self.mark = settings["mark"]
            self._changed()
            try:
                if settings["on"] and settings["token"]:
                    state = "away"
                    self._connect(settings)
                    wait = RETRY_S
            except Refused as e:                 # it asks the user every time, so not again
                state = e.what
                self._tell("refused: %s" % e.what)
            except Exception as e:               # not started, no network ...
                wait = RETRY_S if self.ok or isinstance(e, Gone) else 6 * RETRY_S
                self._tell("not connected: %s" % type(e).__name__)
            self.ok = False
            self._empty()
            if not self.renew:
                self.state = state
            self._changed()
            if not self.renew and not self.end and select.select([self.ear], [], [], wait)[0]:
                self.ear.recv(4096)
        self.bell.close()
        self.ear.close()
        if self.written:
            try:
                os.unlink(shared_path())
            except OSError:
                pass

    def _connect(self, settings):
        pipe = Pipe(settings["id"], ended=lambda: self.end or self.renew)
        try:
            if settings["until"] - time.time() < EARLY_S:
                settings = fresh(settings["token"])
            try:
                got = pipe.wait(pipe.ask("AUTHENTICATE", access_token=settings["token"]), 10)
            except Refused:                      # taken back, or the clock is wrong: once with a new one
                settings = fresh(settings["token"])
                try:
                    got = pipe.wait(pipe.ask("AUTHENTICATE", access_token=settings["token"]), 10)
                except Refused:
                    raise Refused("again") from None
            self.me = str((got.get("user") or {}).get("id") or "")
            self._voice(pipe.wait(pipe.ask("GET_VOICE_SETTINGS"), 10))
            pipe.wait(pipe.ask("SUBSCRIBE", "VOICE_SETTINGS_UPDATE"), 10)
            self.ok = True
            if not self.renew:
                self.state = "ok"
            self._tell("connected")
            self._changed()
            pipe.ask("SUBSCRIBE", "VOICE_CHANNEL_SELECT")
            pipe.ask("GET_SELECTED_VOICE_CHANNEL")
            self._serve(pipe)
        finally:
            pipe.close()

    def _voice(self, got):
        self.mute, self.deaf = bool(got.get("mute", self.mute)), bool(got.get("deaf", self.deaf))
        if isinstance(got.get("mode"), dict) and got["mode"].get("type"):
            self.talk = got["mode"]["type"] == "PUSH_TO_TALK"
        for k in ("input", "output"):
            d = got.get(k)
            if isinstance(d, dict):
                if isinstance(d.get("volume"), (int, float)):
                    self.loud[k] = round(d["volume"])

    def _member(self, d):
        """A voice state, of the list or of an event."""
        user = d.get("user") or {}
        uid = str(user.get("id") or "")
        if uid and uid != self.me:
            old = self.members.get(uid, ["", 100, False])
            name = str(d.get("nick") or user.get("global_name") or user.get("username") or uid)
            if self._busy((uid,)):               # what was set here is newer
                self.members[uid] = [name, *old[1:]]
            else:
                v = d.get("volume")
                self.members[uid] = [name, round(v) if isinstance(v, (int, float)) else old[1], bool(d.get("mute", old[2]))]

    def _enter(self, pipe, channel):
        """You are in this channel now, None = in none."""
        if channel != self.channel:
            for cmd, c in (("UNSUBSCRIBE", self.channel), ("SUBSCRIBE", channel)):
                for evt in ("CREATE", "UPDATE", "DELETE") if c else ():
                    pipe.ask(cmd, "VOICE_STATE_" + evt, channel_id=c)
            self.channel, self.members = channel, {}
            if channel:                          # who is there, now that nobody can be missed
                pipe.ask("GET_SELECTED_VOICE_CHANNEL")

    def _busy(self, key):
        return key in self.todo or any(k == key for k, _ in list(self.sent.values()))

    def _serve(self, pipe):
        servers = []                             # still to be asked for their channels
        found, looked = {}, 0
        while not self.end and not self.renew:
            now = time.monotonic()
            self.sent = {n: s for n, s in self.sent.items() if now - s[1] < 10}
            for key in list(self.todo):
                if not any(k == key for k, _ in self.sent.values()):
                    args = self.todo.pop(key)
                    cmd = {"voice": "SET_VOICE_SETTINGS", "channel": "SELECT_VOICE_CHANNEL"}.get(key, "SET_USER_VOICE_SETTINGS")
                    if type(key) is tuple:
                        args = dict(args, user_id=key[0])
                    elif key == "voice" and not {"input", "output"} & set(args) or key == "channel":
                        self.log("DISCORD %s", cmd)          # not for every step of a knob
                    self.sent[pipe.ask(cmd, **args)] = key, now
            if self.again:
                self.again = False
                if not servers and (not looked or now - looked > 10):
                    looked = now
                    pipe.ask("GET_GUILDS")
            ready = select.select([pipe.sock, self.ear], [], [], 5 if self.sent else 30)[0]
            if self.ear in ready:
                self.ear.recv(4096)
            for m in pipe.feed() if pipe.sock in ready else []:
                cmd, evt, data = m.get("cmd"), m.get("evt"), m.get("data") or {}
                key = self.sent.pop(m.get("nonce"), (None,))[0]
                if evt == "ERROR":
                    self.log("DISCORD refused %s: %s", cmd, data.get("code"))
                    if key == "voice":
                        pipe.ask("GET_VOICE_SETTINGS")
                    elif key:
                        pipe.ask("GET_SELECTED_VOICE_CHANNEL")
                    if cmd == "GET_CHANNELS" and servers:
                        servers.pop(0)
                elif cmd in ("SET_VOICE_SETTINGS", "GET_VOICE_SETTINGS") or evt == "VOICE_SETTINGS_UPDATE":
                    if not self._busy("voice"):
                        self._voice(data)
                elif cmd == "GET_SELECTED_VOICE_CHANNEL":
                    self._enter(pipe, str(data["id"]) if data.get("id") else None)
                    if self.channel:
                        for d in data.get("voice_states") or []:
                            self._member(d)
                elif evt == "VOICE_CHANNEL_SELECT" and cmd == "DISPATCH":
                    self._enter(pipe, str(data["channel_id"]) if data.get("channel_id") else None)
                elif evt in ("VOICE_STATE_CREATE", "VOICE_STATE_UPDATE") and cmd == "DISPATCH":
                    self._member(data)
                elif evt == "VOICE_STATE_DELETE" and cmd == "DISPATCH":
                    self.members.pop(str((data.get("user") or {}).get("id")), None)
                elif cmd == "GET_GUILDS":
                    servers = list(names(data.get("guilds") or []).items())
                    found = {}
                elif cmd == "GET_CHANNELS" and servers:      # voice and stage
                    rows = [c for c in data.get("channels") or [] if c.get("type") in (2, 13)]
                    if rows:
                        found[servers[0][0]] = names(rows)
                    servers.pop(0)
                else:
                    continue
                if cmd in ("GET_GUILDS", "GET_CHANNELS"):    # one after the other
                    if servers:
                        pipe.ask("GET_CHANNELS", guild_id=servers[0][1])
                    else:
                        self.channels = found
                self._changed()


# ---------------------------------------------------------------- test


class FakeDiscord(threading.Thread):
    """Enough of Discord for the tests: handshake, sign-in with PKCE, tokens that end, mute."""

    def __init__(self, folder, number="123456789012345678", secret=""):
        super().__init__(daemon=True)
        self.number, self.secret, self.allow, self.calls = number, secret, True, []
        self.public, self.redirect = True, REDIRECT
        self.slow, self.hands = 0, 0             # seconds until the handshake is answered, how many there were
        self.conns, self.tokens, self.turn, self.challenge = [], {}, 0, None
        self.voice = {"mute": False, "deaf": False, "mode": {"type": "VOICE_ACTIVITY", "delay": 20.0},
                      "input": {"device_id": "default", "volume": 80.0}, "output": {"device_id": "usb", "volume": 130.0}}
        self.guilds = {"1": ("Friends", {"11": ("Lobby", 2), "12": ("text", 0), "13": ("A/B 50 %", 2)}), "2": ("Empty", {"21": ("text", 0)}),
                       "3": ("Friends", {"31": ("Stage", 13)})}
        self.where, self.people = None, {"900": ["Me", 100, False], "901": ["Kim", 100, False], "902": ["Sam", 150, False]}
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "discord-ipc-0")
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(self.path)
        self.srv.listen()
        fake = self

        class Web(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
                code, got = fake.grant(form)
                self.send_response(code)
                self.end_headers()
                self.wfile.write(json.dumps(got).encode())

            def log_message(self, *a):
                pass
        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
        self.url = "http://127.0.0.1:%d/token" % self.web.server_port
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.start()

    def grant(self, f):
        self.calls.append(("token", f.get("grant_type")))
        if f.get("client_id") != self.number or f.get("client_secret", "") != self.secret:
            return 401, {"error": "invalid_client"}
        if f["grant_type"] == "authorization_code":
            made = base64.urlsafe_b64encode(hashlib.sha256(f["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            if f["redirect_uri"] != self.redirect:
                return 400, {"error": "invalid_request", "error_description": 'Invalid "redirect_uri" in request.'}
            good = f["code"] == "code-1" and made == self.challenge
        elif not self.public and not self.secret:
            return 401, {"error": "invalid_client"}
        else:
            good = f["refresh_token"] in self.tokens.values()
        if not good:
            return 400, {"error": "invalid_grant"}
        self.turn += 1
        self.tokens = {"access-%d" % self.turn: "refresh-%d" % self.turn}         # the old ones end
        return 200, {"access_token": "access-%d" % self.turn, "refresh_token": "refresh-%d" % self.turn, "expires_in": 604800}

    @staticmethod
    def put(c, msg, op=FRAME):
        data = json.dumps(msg).encode()
        whole = struct.pack("<II", op, len(data)) + data
        c.sendall(whole[:5])                     # in two parts
        c.sendall(whole[5:])

    def tell(self, evt, data):
        for c in list(self.conns):
            try:
                self.put(c, {"cmd": "DISPATCH", "evt": evt, "data": data})
            except OSError:
                self.conns.remove(c)

    def set(self, **voice):
        self.voice.update(voice)
        self.tell("VOICE_SETTINGS_UPDATE", self.voice)

    def state(self, uid):
        name, volume, mute = self.people[uid]
        return {"nick": name, "volume": volume, "mute": mute, "pan": {"left": 1.0, "right": 1.0},
                "voice_state": {"mute": False, "deaf": False}, "user": {"id": uid, "username": name.lower()}}

    def room(self):
        return self.where and {"id": self.where, "name": "x", "type": 2, "voice_states": [self.state(u) for u in self.people]}

    def go(self, channel):
        self.where = channel
        self.tell("VOICE_CHANNEL_SELECT", {"channel_id": channel, "guild_id": channel and "1"})

    def person(self, uid, name=None, volume=100, mute=False):
        """Comes, is changed, or goes (without a name)."""
        evt = "DELETE" if not name else "UPDATE" if uid in self.people else "CREATE"
        old = self.state(uid) if not name else None
        self.people.update({uid: [name, volume, mute]}) if name else self.people.pop(uid)
        self.tell("VOICE_STATE_" + evt, old or self.state(uid))

    def drop(self):
        for c in self.conns:
            c.shutdown(socket.SHUT_RDWR)
        self.conns = []

    def close(self):
        os.unlink(self.path)
        self.srv.shutdown(socket.SHUT_RDWR)
        self.srv.close()
        self.web.shutdown()
        self.drop()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    def _client(self, c):
        known = False
        f = c.makefile("rb")
        try:
            while True:
                head = f.read(8)
                if len(head) < 8:
                    return
                op, n = struct.unpack("<II", head)
                m = json.loads(f.read(n))
                if op == HANDSHAKE:
                    self.hands += 1
                    time.sleep(self.slow)
                    if m["client_id"] != self.number:
                        self.put(c, {"code": 4000, "message": "Invalid Client ID"}, CLOSE)
                        return
                    self.put(c, {"cmd": "DISPATCH", "evt": "READY", "data": {"v": 1}})
                    self.put(c, {"x": 1}, PING)
                    continue
                if op != FRAME:
                    continue
                cmd, args = m["cmd"], m["args"]
                self.calls.append((cmd, args))
                data, evt = {}, None
                if cmd == "AUTHORIZE":
                    self.challenge = args["code_challenge"]
                    data, evt = ({"code": "code-1"}, None) if self.allow else ({"code": 5000, "message": "Denied"}, "ERROR")
                    if not self.redirect:        # what the real one says when the application has no address
                        data, evt = {"code": 5000, "message": 'OAuth2 Error: invalid_request: Missing "redirect_uri" in request.'}, "ERROR"
                elif cmd == "AUTHENTICATE":
                    known = args["access_token"] in self.tokens
                    evt = None if known else "ERROR"
                    data = {"user": {"id": "900", "username": "me"}} if known else {"code": 4009, "message": "Invalid token"}
                elif not known:
                    data, evt = {"code": 4006, "message": "Not authenticated"}, "ERROR"
                elif cmd == "SUBSCRIBE":
                    if c not in self.conns:
                        self.conns.append(c)
                    data = {"evt": m["evt"]}
                elif cmd == "SET_VOICE_SETTINGS":
                    self.voice.update({k: {**self.voice[k], **v} if isinstance(v, dict) else v for k, v in args.items()})
                    data = dict(self.voice)
                elif cmd == "SELECT_VOICE_CHANNEL":
                    if self.where and args["channel_id"] and not args.get("force"):
                        data, evt = {"code": 5003, "message": "already there"}, "ERROR"
                    else:
                        self.go(args["channel_id"])
                        data = self.room()
                elif cmd == "GET_SELECTED_VOICE_CHANNEL":
                    data = self.room()
                elif cmd == "SET_USER_VOICE_SETTINGS":
                    p = self.people[args["user_id"]]
                    p[1:] = args.get("volume", p[1]), args.get("mute", p[2])
                    data = args
                elif cmd == "GET_GUILDS":
                    data = {"guilds": [{"id": k, "name": v[0]} for k, v in self.guilds.items()]}
                elif cmd == "GET_CHANNELS":
                    data = {"channels": [{"id": k, "name": n, "type": t} for k, (n, t) in self.guilds[args["guild_id"]][1].items()]}
                elif cmd == "GET_VOICE_SETTINGS":
                    data = dict(self.voice)
                self.put(c, {"cmd": cmd, "evt": evt, "nonce": m["nonce"], "data": data})
                if cmd == "SET_VOICE_SETTINGS":
                    self.set()
        except (OSError, ValueError):
            pass


def until(what, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(.01)
    return False


def selftest():
    """Offline: the whole way against a small copy of Discord on this computer."""
    global path, places, TOKEN_URL, RETRY_S
    import tempfile
    real, logs, bad = (path, places, TOKEN_URL, RETRY_S), [], []

    def check(name, ok):
        if not ok:
            bad.append(name)
    run = os.environ.get("XDG_RUNTIME_DIR")
    os.environ["XDG_RUNTIME_DIR"] = "/run/user/x"
    found = places()
    check("places", "/run/user/x/app/com.discordapp.Discord/discord-ipc-0" in found and "/run/user/x/discord-ipc-3" in found
          and all(p.startswith("/run/user/x/") for p in found))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["XDG_RUNTIME_DIR"] = tmp      # for shared()
        fake = FakeDiscord(os.path.join(tmp, "a"))
        path, places, TOKEN_URL, RETRY_S = (lambda: os.path.join(tmp, "sub", "discord.json"),
                                            lambda: [os.path.join(tmp, "gone"), fake.path], fake.url, .1)

        def refused(d):
            try:
                sign_in(d)
            except Refused as e:
                return e.what
        try:
            check("no file", load() == STANDARD)
            good = dict(STANDARD, on=True, id=fake.number)
            for wrong in ("12", "abc", "1" * 30):
                try:
                    clean({"id": wrong})
                    check("refuses " + wrong, False)
                except ValueError:
                    pass
            check("unknown application", refused(dict(good, id="999999999999999999")) == "id")
            fake.allow = False
            check("user says no", refused(good) == "refused")
            fake.allow, fake.secret = True, "s3"
            check("wants the secret", refused(good) == "secret")
            check("with the secret", sign_in(dict(good, secret="s3"))["token"] == "access-2")
            fake.secret, fake.redirect = "", None
            check("address is missing", refused(good) == "redirect" and fake.calls[-1][0] == "AUTHORIZE")
            fake.redirect = "http://localhost"
            check("another address", refused(good) == "redirect" and fake.calls[-1][0] == "token")
            fake.redirect, fake.public = REDIRECT, False
            check("not a public client", refused(good) == "public")
            fake.public, fake.turn = True, 0
            save(sign_in(good))
            check("file", load()["token"] == "access-2" and os.stat(path()).st_mode & 0o777 == 0o600)
            check("asks for no more than needed", [a["scopes"] for k, a in fake.calls if k == "AUTHORIZE"][-1] == SCOPES)
            c = Client(lambda t, *a: logs.append(t % a), share=True)
            c.do("mute")
            check("dark", c.light("discord:mute") == "off" and c.look("discord:mute") == "gone" and not c.todo)
            c.start()
            check("connects", until(lambda: c.ok) and c.state == "ok" and c.light("discord:mute") == "on")
            c.do("mute")
            check("muted at once", c.look("discord:mute") == "run" and until(lambda: fake.voice["mute"]))
            for _ in range(3):
                c.do("mute")
            check("fast presses", until(lambda: not fake.voice["mute"] and not c.todo) and until(lambda: not c.mute))
            time.sleep(.1)
            check("stays so", not c.mute and not fake.voice["mute"])
            fake.set(mute=True)
            check("muted in Discord", until(lambda: c.light("discord:mute") == "red"))
            fake.set(mute=False, deaf=True)
            check("deafened is muted", until(lambda: c.deaf) and c.light("discord:mute") == "red")
            c.do("mute")
            check("both off", until(lambda: not fake.voice["mute"] and not fake.voice["deaf"]))
            c.do("deaf")
            check("deafen", until(lambda: fake.voice["deaf"]) and c.look("discord:deaf") == "run")
            c.do("deaf")
            check("hear again", until(lambda: not fake.voice["deaf"]) and c.look("discord:deaf") == "")
            c.do("mode")
            check("push to talk", until(lambda: fake.voice["mode"] == {"type": "PUSH_TO_TALK", "delay": 20.0}) and c.look("discord:mode") == "live")
            check("louder than 100 is 100", c.lane("discord:output") == {"pct": 100, "muted": False})
            for _ in range(60):
                c.volume("discord:output", -1, True)
            check("knob: the last value arrives", until(lambda: fake.voice["output"] == {"device_id": "usb", "volume": 40}))
            check("the device is never sent", not any("device_id" in str(a) for k, a in fake.calls if k == "SET_VOICE_SETTINGS"))
            check("not every step is sent", sum(k == "SET_VOICE_SETTINGS" and "output" in a for k, a in fake.calls if type(a) is dict) < 30)
            c.volume("discord:input", 200, False)
            check("never above 100", until(lambda: fake.voice["input"]["volume"] == 100))
            c.mute_lane("discord:input")
            check("pushed: muted", until(lambda: fake.voice["mute"]) and c.lane("discord:input")["muted"])
            c.mute_lane("discord:input")
            until(lambda: not fake.voice["mute"])
            check("in no channel", c.look("discord:leave") == "gone" and c.look("discord:user:901/Kim") == "gone" and c.light("discord:channel:11/x") == "off")
            c.do("channel:11/Lobby")
            check("joined", until(lambda: c.look("discord:channel:11/x") == "live" and len(c.members) == 2) and c.look("discord:leave") == "")
            until(lambda: not c.sent)
            c.do("channel:11/Lobby")
            c.do("channel:11/Lobby")
            check("pressed again: left, a double press counts once", until(lambda: fake.where is None and not c.channel) and not c.todo)
            until(lambda: not c.sent)
            c.do("channel:11/Lobby")
            check("joined again", until(lambda: c.channel == "11" and len(c.members) == 2 and not c.sent))
            check("without yourself", sorted(m[0] for m in c.members.values()) == ["Kim", "Sam"])
            until(lambda: not c.sent)
            c.do("channel:13/B")
            check("moved", until(lambda: fake.where == "13" and c.channel == "13" and len(c.members) == 2))
            c.do("user:901/Kim")
            check("member muted", until(lambda: fake.people["901"][2]) and c.look("discord:user:901/Kim") == "run")
            c.volume("discord:user:902/Sam", -10, True)
            check("member volume", until(lambda: fake.people["902"][1] == 90) and c.lane("discord:user:902/Sam")["pct"] == 90)
            c.do("uservol:+5:902/Sam")
            check("louder", until(lambda: fake.people["902"][1] == 95) and c.look("discord:uservol:+5:902/Sam") == "")
            c.do("uservol:50:902/Sam")
            check("as loud as this", until(lambda: fake.people["902"][1] == 50) and c.look("discord:uservol:50:9/x") == "gone")
            until(lambda: not c.sent)
            fake.person("901", "Kim", 30)
            check("changed in Discord", until(lambda: c.lane("discord:user:901/Kim") == {"pct": 30, "muted": False}))
            fake.person("903", "Pat")
            check("comes", until(lambda: "903" in c.members))
            fake.person("903")
            check("goes", until(lambda: "903" not in c.members))
            until(lambda: not c.sent)
            c.do("leave")
            check("hung up", until(lambda: fake.where is None and not c.channel and not c.members))
            check("does not ask for servers by itself", not c.channels and not any(k == "GET_GUILDS" for k, _ in fake.calls))
            c.look_again()
            lists = {"Friends": {"Lobby": "11", "A/B 50 %": "13"}, "Friends (2)": {"Stage": "31"}}
            check("servers and voice channels", until(lambda: c.channels) and c.channels == lists)
            check("told the window", until(lambda: (shared() or {}).get("channels") == lists) and shared()["state"] == "ok"
                  and shared()["mark"] == load()["mark"] != "" and os.stat(shared_path()).st_mode & 0o777 == 0o600)
            fake.drop()
            check("comes back", until(lambda: not c.ok) and until(lambda: c.ok))
            save(dict(load(), until=time.time() + 60))
            c.reload()
            check("new token in time", until(lambda: load()["token"] == "access-3") and until(lambda: c.ok))
            check("only one takes it", fresh("access-2")["token"] == "access-3")
            fake.tokens = {"other": "refresh-3"}
            fake.drop()
            check("token taken back: a new one", until(lambda: load()["token"] == "access-4") and until(lambda: c.ok))
            fake.tokens = {}
            fake.drop()
            check("sign in again", until(lambda: c.state == "again") and not c.ok)
            n = len(fake.calls)
            time.sleep(.4)
            check("and does not go on trying", len(fake.calls) == n)
            save(dict(load(), on=False))
            c.reload()
            check("off", until(lambda: c.state == "off"))
            c.stop()
            c.join(3)
            check("ends", not c.is_alive() and shared() is None and not os.path.exists(shared_path()))
            save(dict(load(), on=True, token=list(fake.tokens or {"x": 1})[0]))
            fake.slow, hands = 60, fake.hands
            c = Client(share=True)
            c.start()
            time.sleep(1.5)
            check("waits for Discord, does not try again", fake.hands == hands + 1 and shared()["state"] == "asking")
            c.stop()
            c.join(3)
            check("can be stopped then", not c.is_alive())
            check("no token in the log", not any("access-" in t or "refresh-" in t for t in logs))
            fake.close()
            c = Client()
            save(dict(good, token="x", until=time.time() * 2))
            c.start()
            check("Discord ended", until(lambda: c.state == "away"))
            c.stop()
        finally:
            path, places, TOKEN_URL, RETRY_S = real
            os.environ.pop("XDG_RUNTIME_DIR") if run is None else os.environ.__setitem__("XDG_RUNTIME_DIR", run)
    for b in bad:
        print("  discord: %s FAIL" % b)
    print("  discord: sign-in, tokens, mute, lost connection: %s" % ("OK" if not bad else "FAIL"))
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
