"""discord.py — the microphone in Discord on a button, over the local connection (RPC) Discord has for that.

  discord:mute    mute / unmute yourself in Discord, so that the others see it, too

Discord lets only an application it knows do that, and one it has not approved only for its own testers. So
everybody uses an application of their own: its ID (and the client secret, if Discord insists on it) is in
discord.json next to config.toml together with the token Discord gives. Only the user may read the file.
Nothing here blocks the device loop: Client is a thread, do() only puts something into its list.

Discord undoes what was set here when the connection ends: a microphone muted here is open again then.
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

STANDARD = {"on": False, "id": "", "secret": "", "token": "", "refresh": "", "until": 0}
SCOPES = ["rpc", "rpc.voice.read", "rpc.voice.write"]
TOKEN_URL = "https://discord.com/api/oauth2/token"
PORTAL = "https://discord.com/developers/applications"
REDIRECT = "http://127.0.0.1"                    # must be in the application, nothing is ever opened there
APPS = "com.discordapp.Discord", "com.discordapp.DiscordPTB", "com.discordapp.DiscordCanary"
HANDSHAKE, FRAME, CLOSE, PING, PONG = range(5)
LIMIT = 4 << 20                                  # bytes of one message
ALLOW_S = 180                                    # time to press "Authorize" in Discord
RETRY_S, EARLY_S = 5, 86400


class Closed(OSError):
    """The connection has ended."""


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
            "refresh": str(d.get("refresh") or ""), "until": until if isinstance(until, (int, float)) else 0}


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

    def __init__(self, number, timeout=5):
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
            raise Closed("Discord is not running")
        try:
            self.send({"v": 1, "client_id": number}, HANDSHAKE)
            end = time.monotonic() + timeout
            while not any(m.get("evt") == "READY" for m in self.feed()):
                if time.monotonic() > end:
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
    pipe = Pipe(settings["id"])
    try:
        code = pipe.wait(pipe.ask("AUTHORIZE", client_id=settings["id"], scopes=SCOPES, code_challenge=challenge,
                                  code_challenge_method="S256"), ALLOW_S, ended).get("code")
    finally:
        pipe.close()
    if not code:
        raise Refused("refused", "no code")
    got = _token(settings, grant_type="authorization_code", code=code, redirect_uri=REDIRECT, code_verifier=verifier)
    try:                                         # else it would only be noticed when the token ends, days later
        return _token(got, grant_type="refresh_token", refresh_token=got["refresh"])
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


class Client(threading.Thread):
    """Stays connected while it is switched on. The device loop reads the fields and calls do()."""

    def __init__(self, log=lambda *a: None):
        super().__init__(daemon=True)
        self.log = log
        self.state = "asking"                    # for the window: "ok", "off", "away" or what of Refused
        self.ok, self.mute, self.deaf = False, False, False
        self.todo = deque()
        self.end, self.renew, self.told = False, False, None
        self.bell, self.ear = socket.socketpair()       # wakes the thread
        self.bell.setblocking(False)

    def _ring(self):
        try:
            self.bell.send(b"x")
        except OSError:                          # full: it wakes up anyway
            pass

    def reload(self):
        """The settings were changed."""
        self.renew, self.state = True, "asking"
        self._ring()

    def stop(self):
        self.end = True
        self._ring()

    def light(self, action):
        """As obs.Client.light: "off", "on" or "red" (muted)."""
        if not self.ok or action != "discord:mute":
            return "off"
        return "red" if self.mute or self.deaf else "on"

    def look(self, action):
        return "gone" if not self.ok else "run" if self.light(action) == "red" else ""

    def do(self, what):
        """Without a connection a press is lost on purpose: nothing may happen later."""
        if not self.ok:
            self.log("DISCORD not connected, %s ignored", what)
        elif what == "mute":                     # as in Discord: speaking again ends "deafened", too
            quiet = self.mute or self.deaf
            self.todo.append({"mute": not quiet, **({"deaf": False} if self.deaf else {})})
            self.mute, self.deaf = not quiet, False          # the next press may come before the answer
            self._ring()

    def _tell(self, text):
        if text != self.told:                    # not every few seconds
            self.told = text
            self.log("DISCORD %s", text)

    def run(self):
        while not self.end:
            self.renew, wait, state = False, None, "off"
            settings = load()
            try:
                if settings["on"] and settings["token"]:
                    state = "away"
                    self._connect(settings)
                    wait = RETRY_S
            except Refused as e:                 # it asks the user every time, so not again
                state = e.what
                self._tell("refused: %s" % e.what)
            except Exception as e:               # not started, no network ...
                wait = RETRY_S
                self._tell("not connected: %s" % type(e).__name__)
            self.ok = self.mute = self.deaf = False
            self.todo.clear()
            if not self.renew:
                self.state = state
            if not self.renew and not self.end and select.select([self.ear], [], [], wait)[0]:
                self.ear.recv(4096)
        self.bell.close()
        self.ear.close()

    def _connect(self, settings):
        pipe = Pipe(settings["id"])
        try:
            if settings["until"] - time.time() < EARLY_S:
                settings = fresh(settings["token"])
            try:
                pipe.wait(pipe.ask("AUTHENTICATE", access_token=settings["token"]), 10)
            except Refused:                      # taken back, or the clock is wrong: once with a new one
                settings = fresh(settings["token"])
                try:
                    pipe.wait(pipe.ask("AUTHENTICATE", access_token=settings["token"]), 10)
                except Refused:
                    raise Refused("again") from None
            self._voice(pipe.wait(pipe.ask("GET_VOICE_SETTINGS"), 10))
            pipe.wait(pipe.ask("SUBSCRIBE", "VOICE_SETTINGS_UPDATE"), 10)
            self.ok = True
            if not self.renew:
                self.state = "ok"
            self._tell("connected")
            self._serve(pipe)
        finally:
            pipe.close()

    def _voice(self, got):
        self.mute, self.deaf = bool(got.get("mute", self.mute)), bool(got.get("deaf", self.deaf))

    def _serve(self, pipe):
        waiting = 0                              # answers that are to come: what is reported until then is old
        while not self.end and not self.renew:
            while self.todo:
                self.log("DISCORD SET_VOICE_SETTINGS")
                pipe.ask("SET_VOICE_SETTINGS", **self.todo.popleft())
                waiting += 1
            ready = select.select([pipe.sock, self.ear], [], [], 30)[0]
            if self.ear in ready:
                self.ear.recv(4096)
            for m in pipe.feed() if pipe.sock in ready else []:
                data = m.get("data") or {}
                if m.get("cmd") == "SET_VOICE_SETTINGS":
                    waiting = max(0, waiting - 1)
                    if m.get("evt") == "ERROR":
                        self.log("DISCORD refused: %s", data.get("code"))
                        pipe.ask("GET_VOICE_SETTINGS")
                    elif not waiting and not self.todo:
                        self._voice(data)
                elif (m.get("cmd") == "GET_VOICE_SETTINGS" and m.get("evt") != "ERROR"
                      or m.get("evt") == "VOICE_SETTINGS_UPDATE") and not waiting and not self.todo:
                    self._voice(data)


# ---------------------------------------------------------------- test


class FakeDiscord(threading.Thread):
    """Enough of Discord for the tests: handshake, sign-in with PKCE, tokens that end, mute."""

    def __init__(self, folder, number="123456789012345678", secret=""):
        super().__init__(daemon=True)
        self.number, self.secret, self.allow, self.calls = number, secret, True, []
        self.public, self.redirect = True, REDIRECT
        self.voice, self.conns, self.tokens, self.turn, self.challenge = {"mute": False, "deaf": False}, [], {}, 0, None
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

    def set(self, **voice):
        self.voice.update(voice)
        for c in list(self.conns):
            try:
                self.put(c, {"cmd": "DISPATCH", "evt": "VOICE_SETTINGS_UPDATE", "data": self.voice})
            except OSError:
                self.conns.remove(c)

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
                    data = {} if known else {"code": 4009, "message": "Invalid token"}
                elif not known:
                    data, evt = {"code": 4006, "message": "Not authenticated"}, "ERROR"
                elif cmd == "SUBSCRIBE":
                    self.conns.append(c)
                elif cmd == "SET_VOICE_SETTINGS":
                    self.voice.update(args)
                    data = dict(self.voice)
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
    os.environ.pop("XDG_RUNTIME_DIR") if run is None else os.environ.__setitem__("XDG_RUNTIME_DIR", run)
    with tempfile.TemporaryDirectory() as tmp:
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
            c = Client(lambda t, *a: logs.append(t % a))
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
            check("both off", until(lambda: fake.voice == {"mute": False, "deaf": False}))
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
            check("ends", not c.is_alive())
            check("no token in the log", not any("access-" in t or "refresh-" in t for t in logs))
            fake.close()
            c = Client()
            save(dict(good, token="x", until=time.time() * 2))
            c.start()
            check("Discord ended", until(lambda: c.state == "away"))
            c.stop()
        finally:
            path, places, TOKEN_URL, RETRY_S = real
    for b in bad:
        print("  discord: %s FAIL" % b)
    print("  discord: sign-in, tokens, mute, lost connection: %s" % ("OK" if not bad else "FAIL"))
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
