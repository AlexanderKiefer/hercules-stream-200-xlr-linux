"""twitch.py — Twitch on buttons, over the web interface (Helix) Twitch has for that.

  twitch:clip            makes a clip of the last seconds
  twitch:marker[:text]   sets a marker in the recording, with a note
  twitch:chat:<text>     writes this into your chat
  twitch:viewers         shows how many are watching; a press asks again
  twitch:announce:<colour>:<text>   an announcement in your chat, see COLOURS
  twitch:shield          switches the shield mode
  twitch:rule:<what>     switches a rule of the chat, see RULES; "clear" deletes all messages (hold)
  twitch:ad:<seconds>    starts a commercial (hold)

The user allows it once in the browser with a code ("device code flow"). That needs no secret: the application ID of
this software is public (APP), what belongs to the user is in twitch.json next to config.toml, only readable by them.
Twitch lets the permission end 30 days after it was last renewed. It is renewed by itself while the software is used;
if it has ended, `expired` is called once and the window says what to do.

Nothing here blocks the device loop: Client is a thread, do() only puts something into its list. The window reads what
Client(share=True) writes to a file in the private runtime folder.
"""
import http.server
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import paths
from i18n import T

APP = "ol55lnwdgpg2dfhsiec1a559l0mqjm"           # ID of our application at Twitch, public; empty: everybody enters one
STANDARD = {"on": False, "id": "", "token": "", "refresh": "", "until": 0, "user": "", "login": "", "mark": ""}
NEEDS = {"clip": "clips:edit", "marker": "channel:manage:broadcast", "chat": "user:write:chat",
         "announce": "moderator:manage:announcements", "shield": "moderator:manage:shield_mode",
         "rule": "moderator:manage:chat_settings", "rule:clear": "moderator:manage:chat_messages",
         "ad": "channel:edit:commercial"}        # what a button needs; "viewers" needs nothing
SCOPES = list(NEEDS.values())                    # never more than that: Twitch may lock an application that asks for more
COLOURS = ["primary", "blue", "green", "orange", "purple"]
RULES = {"followers": "follower_mode", "subscribers": "subscriber_mode", "emotes": "emote_mode", "slow": "slow_mode"}
ADS = [30, 60, 90, 120, 150, 180]                # seconds
ID_URL, API_URL = "https://id.twitch.tv/oauth2/", "https://api.twitch.tv/helix/"
PORTAL = "https://dev.twitch.tv/console/apps"
PLACE = "https://www.twitch.tv/"                 # only a page of Twitch is opened in the browser
DEVICE = "urn:ietf:params:oauth:grant-type:device_code"
CHECK_S, LOOK_S, RETRY_S, EARLY_S = 3600, 60, 15, 600    # Twitch wants the token checked every hour
CLIP_S, SAY_S = (3, 60), 3                       # look for the new clip every .. seconds, for .. seconds
CHAT, NOTE = 500, 140                            # characters Twitch takes
told_end = set()                                 # sign-ins whose end the user already knows


class Closed(OSError):
    """Twitch cannot be reached or has a problem."""


class Refused(Exception):
    """Twitch does not want this. what: "id", "public" (kind of application), "again" (sign in again), "late" (the
    code was not used in time) or "refused"; text: its words."""

    def __init__(self, what, text=""):
        super().__init__(what)
        self.what, self.text = what, text


class Answer(Exception):
    """An answer that is not a success, but the connection is fine."""

    def __init__(self, code, text=""):
        super().__init__(code)
        self.code, self.text = code, text


def hold(action):
    """What cannot be taken back only happens when the button is held for a second."""
    return action.startswith("twitch:ad:") or action == "twitch:rule:clear"


def need(action):
    """The permission an action needs, None = none."""
    return NEEDS.get(action[7:]) or NEEDS.get(action[7:].partition(":")[0])


# ---------------------------------------------------------------- settings


def path():
    return os.path.join(os.path.dirname(paths.default_config()), "twitch.json")


def clean(d):
    """The settings if they can be used, else ValueError."""
    number, until = str(d.get("id") or "").strip(), d.get("until")
    if number and not re.fullmatch(r"[a-z0-9]{20,40}", number):
        raise ValueError("id")
    return {"on": d.get("on") is True, "id": number, "until": until if isinstance(until, (int, float)) else 0,
            **{k: str(d.get(k) or "") for k in ("token", "refresh", "user", "login", "mark")}}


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


# ---------------------------------------------------------------- requests


def _http(url, method="GET", form=None, body=None, head=None):
    """The answer as a dict. Answer for a refusal, Closed if there is no usable one."""
    head = dict(head or {}, **{"User-Agent": "hercules-stream"})
    data = None
    if form is not None:
        data, head["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    elif body is not None:
        data, head["Content-Type"] = json.dumps(body).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, head, method=method), timeout=10) as r:
            got = json.loads(r.read(1 << 20) or b"{}")
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise Closed("HTTP %d" % e.code) from None
        try:
            why = json.loads(e.read(1 << 16))
            text = str(why.get("message") or why.get("error") or "")
        except (ValueError, AttributeError, OSError):
            text = ""
        raise Answer(e.code, text) from None
    except ValueError:
        raise Closed("bad answer") from None
    except OSError as e:
        raise Closed(type(e).__name__) from None
    if not isinstance(got, dict):
        raise Closed("bad answer")
    return got


def app(settings):
    return APP or settings["id"]


def _with(settings, got):
    try:
        return dict(settings, token=str(got["access_token"]), refresh=str(got["refresh_token"]),
                    until=time.time() + float(got.get("expires_in") or 0))
    except (KeyError, TypeError, ValueError):
        raise Closed("bad answer") from None


def _check(settings):
    """Whose token it is: the settings with user, login and scopes. Answer 401 if it has ended."""
    got = _http(ID_URL + "validate", head={"Authorization": "OAuth " + settings["token"]})
    if not got.get("user_id"):
        raise Refused("again", "user")
    return dict(settings, user=str(got["user_id"]), login=str(got.get("login") or ""), scopes=got.get("scopes") or [])


def sign_in(settings, show, ended=lambda: False):
    """For the window: show(code, page) is called, the user allows it on that page, then the settings with the token.
    Waits, so call it in a thread. Refused or OSError if it does not work."""
    form = {"client_id": app(settings), "scopes": " ".join(SCOPES)}
    try:
        got = _http(ID_URL + "device", "POST", form)
        code, page = str(got["device_code"]), str(got["verification_uri"])
        step, end = max(1, float(got.get("interval") or 5)), time.monotonic() + float(got.get("expires_in") or 1800)
        shown = str(got["user_code"])
    except Answer as e:
        raise Refused("id" if "client" in e.text.lower() else "refused", e.text) from None
    except (KeyError, TypeError, ValueError):
        raise Closed("bad answer") from None
    show(shown, page if page.startswith(PLACE) else PLACE + "activate")
    due = time.monotonic() + step
    while not ended():
        if time.monotonic() > end:
            raise Refused("late")
        if time.monotonic() < due:
            time.sleep(.1)
            continue
        try:
            got = _with(settings, _http(ID_URL + "token", "POST", dict(form, device_code=code, grant_type=DEVICE)))
            return dict(_check(got), mark=secrets.token_hex(4))
        except Answer as e:
            text = e.text.lower()
            if "secret" in text:
                raise Refused("public", e.text) from None
            if "slow" in text or e.code == 429:
                step += 5
            elif "pending" not in text:
                raise Refused("late" if "device code" in text else "refused", e.text) from None
        except Closed:                           # a short interruption: the code is still good
            pass
        due = time.monotonic() + step
    raise Closed("cancelled")


def fresh(old):
    """The settings with a new token instead of `old`. A refresh token works only once: whoever comes second takes
    what the first one got."""
    import fcntl
    with open(path() + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = load()
        if now["token"] != old:
            return now
        if not now["refresh"]:
            raise Refused("again")
        try:
            now = _with(now, _http(ID_URL + "token", "POST", {
                "client_id": app(now), "grant_type": "refresh_token", "refresh_token": now["refresh"]}))
        except Answer as e:
            if e.code == 429:
                raise Closed("busy") from None
            raise Refused("again", e.text) from None
        save(now)
        return now


# ---------------------------------------------------------------- the running software


def shared_path():
    run = os.environ.get("XDG_RUNTIME_DIR")
    return run and os.path.join(run, "hercules-stream-twitch.json")


def shared():
    """For the window: {"state", "mark", "less"} of the running software, None if there is none. less: the permission is
    from an older version and not enough for all buttons."""
    try:
        with open(shared_path(), encoding="utf-8") as f:
            d = json.load(f)
        os.kill(d["pid"], 0)
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Client(threading.Thread):
    """Stays connected while it is switched on. The device loop reads light(), look() and text() and calls do().
    share: write down for the window how it is, see shared()."""

    def __init__(self, log=lambda *a: None, share=False):
        super().__init__(daemon=True)
        self.log, self.share, self.written, self.mark = log, share, None, ""
        self.expired = lambda: None              # the user has to connect again
        self.state = "asking"                    # for the window: "ok", "off", "away" or what of Refused
        self.ok, self.wanted = False, set()      # wanted: what the buttons need to know, "streams", "shield", "rules"
        self.settings = dict(STANDARD)
        self.may = set()                         # what the user has allowed, see NEEDS
        self.says = {}                           # action -> (text, look, until): what a button says for a moment
        self._empty()
        self.end, self.renew, self.told = False, False, None
        self.bell = threading.Event()

    def _empty(self):
        self.live, self.count = None, 0          # None = not known yet
        self.shield, self.rules = None, {}       # {follower_mode: True ...}
        self.todo, self.busy = [], set()         # actions; busy: until the answer is there
        self.clips = {}                          # action -> (id, look again at, give up at)

    def reload(self):
        """The settings were changed."""
        self.renew, self.state = True, "asking"
        self.bell.set()

    def watch(self, actions):
        """These are all the actions on the buttons."""
        kinds = {"clip": "streams", "marker": "streams", "viewers": "streams", "ad": "streams", "shield": "shield", "rule": "rules"}
        self.wanted = {kinds.get(a[7:].partition(":")[0]) for a in actions if a.startswith("twitch:") and a != "twitch:rule:clear"} - {None}
        self.bell.set()

    def stop(self):
        self.end = True
        self.bell.set()

    def _said(self, action):
        s = self.says.get(action)
        return s if s and time.monotonic() < s[2] else None

    def _say(self, action, text, look="", seconds=SAY_S):
        self.says[action] = text, look, time.monotonic() + seconds

    def _allowed(self, action):
        return need(action) is None or need(action) in self.may

    def look(self, action):
        """See panel.LOOKS."""
        said = self._said(action)
        if not self.ok or not self._allowed(action):
            return "gone"
        if said:
            return said[1]
        what = action[7:].partition(":")[0]
        if what == "viewers":
            return "live" if self.live else "gone"
        if what == "shield" and self.shield or what == "rule" and self.rules.get(RULES.get(action[12:])):
            return "live"
        return "gone" if what in ("clip", "marker", "ad") and self.live is False else ""

    def light(self, action):
        """As obs.Client.light: "off", "on" or "red"."""
        return {"gone": "off", "run": "red"}.get(self.look(action), "on")

    def text(self, action):
        """What the button is called now, "" = as the user has named it."""
        said = self._said(action)
        if not self.ok:
            return ""
        if said:
            return T(said[0])
        if action[7:] == "viewers" and self.live is not None:
            return str(self.count) if self.live else T("Offline")
        return ""

    def lane(self, lane):
        """There is nothing for a knob."""
        return None

    def do(self, arg):
        """Without a connection a press is lost on purpose: nothing may happen later."""
        action = "twitch:" + arg
        if not self.ok:
            self.log("TWITCH not connected, %s ignored", arg.partition(":")[0])
        elif not self._allowed(action):          # connected with an older version, the other buttons go on
            self._say(action, "Reconnect", "gone")
        elif action not in self.busy:            # a double press counts once
            self.busy.add(action)
            self.todo.append(action)
            if arg != "viewers":
                self._say(action, "…", seconds=30)
            self.bell.set()

    # ---- the thread

    def _tell(self, text):
        if text != self.told:                    # not every few seconds
            self.told = text
            self.log("TWITCH %s", text)

    def _changed(self):
        if self.share and shared_path():
            now = {"pid": os.getpid(), "state": self.state, "mark": self.mark, "less": self.ok and not set(SCOPES) <= self.may}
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
            self.settings = load()
            self.mark = self.settings["mark"]
            self._changed()
            try:
                if self.settings["on"] and self.settings["token"]:
                    state, wait = "away", RETRY_S
                    self._serve()
            except Refused as e:                 # only the user can change that
                state, wait = e.what, None
                self._tell("refused: %s" % e.what)
                if e.what == "again" and self.mark not in told_end:
                    told_end.add(self.mark)
                    self.expired()
            except Exception as e:               # no network ...
                self._tell("not connected: %s" % type(e).__name__)
            self.ok = False
            self._empty()
            if not self.renew:
                self.state = state
            self._changed()
            if not self.renew and not self.end:
                self._rest(wait)
        if self.written:
            try:
                os.unlink(shared_path())
            except OSError:
                pass

    def _rest(self, seconds):
        """Until then, or until something new is there."""
        end = None if seconds is None else time.monotonic() + seconds
        while not self.end and not self.renew:
            if self.ok and self.todo or end is not None and time.monotonic() >= end:
                return
            self.bell.wait(None if end is None else max(0, end - time.monotonic()))
            self.bell.clear()
            if self.ok:
                return

    def _ask(self, what, method="GET", body=None, **query):
        """A request to Twitch, with a new token if the old one has ended."""
        for turn in (0, 1):
            try:
                return _http(API_URL + what + ("?" + urllib.parse.urlencode(query) if query else ""), method, body=body, head={
                    "Authorization": "Bearer " + self.settings["token"], "Client-Id": app(self.settings)})
            except Answer as e:
                if e.code != 401:
                    raise
                if turn:
                    raise Refused("again") from None
                self.settings = fresh(self.settings["token"])

    def _validate(self):
        if self.settings["until"] - time.time() < EARLY_S:
            self.settings = fresh(self.settings["token"])
        try:
            self.settings = _check(self.settings)
        except Answer as e:
            if e.code != 401:
                raise Closed("HTTP %d" % e.code) from None
            self.settings = fresh(self.settings["token"])
            try:
                self.settings = _check(self.settings)
            except Answer:
                raise Refused("again") from None
        self.may = set(self.settings["scopes"])

    def _serve(self):
        self._validate()
        self.ok = True
        if not self.renew:
            self.state = "ok"
        self._tell("connected")
        self._changed()
        check, look = time.monotonic() + CHECK_S, 0
        while not self.end and not self.renew:
            now = time.monotonic()
            if self.todo:
                action = self.todo.pop(0)
                if action == "twitch:viewers":
                    look = 0
                else:
                    self._run(action)
                self.busy.discard(action)
            elif now >= check:
                self._validate()
                check = time.monotonic() + CHECK_S
            elif any(now >= c[1] for c in self.clips.values()):
                self._look_for_clips(now)
            elif self.wanted and now >= look:
                self._look()
                look = time.monotonic() + LOOK_S
            else:
                self._rest(max(0, min([check, *([look] if self.wanted else []), *(c[1] for c in self.clips.values())]) - now))

    def _me(self):
        return {"broadcaster_id": self.settings["user"], "moderator_id": self.settings["user"]}

    def _look(self):
        """Everything the buttons show."""
        for what in sorted(self.wanted):
            if not self._allowed({"shield": "twitch:shield", "rules": "twitch:rule"}.get(what, "")):
                continue
            try:
                {"streams": self._streams, "shield": self._shield, "rules": self._rules}[what]()
            except Answer as e:                  # too many questions: next time
                self._tell("%s: %d" % (what, e.code))

    def _shield(self, *change):
        got = self._ask("moderation/shield_mode", *change, **self._me()).get("data") or [{}]
        self.shield = got[0].get("is_active") is True

    def _rules(self, *change):
        got = self._ask("chat/settings", *change, **self._me()).get("data") or [{}]
        self.rules = {k: got[0].get(k) is True for k in RULES.values()}

    def _streams(self):
        rows = self._ask("streams", user_id=self.settings["user"]).get("data") or []
        self.count = int(rows[0].get("viewer_count") or 0) if rows else 0
        self.live = bool(rows)

    def _run(self, action):
        what, _, text = action[7:].partition(":")
        me = self.settings["user"]
        try:
            if what == "clip":
                got = self._ask("clips", "POST", broadcaster_id=me).get("data") or [{}]
                now = time.monotonic()
                self.clips[action] = str(got[0].get("id") or ""), now + CLIP_S[0], now + CLIP_S[1]
                self._say(action, "…", seconds=CLIP_S[1] + 30)       # it is ready when Twitch lists it
            elif what == "marker":
                self._ask("streams/markers", "POST", {"user_id": me, **({"description": text[:NOTE]} if text else {})})
                self._say(action, "Saved", "live")
            elif what == "chat" and text.strip():
                got = (self._ask("chat/messages", "POST", {"broadcaster_id": me, "sender_id": me, "message": text[:CHAT]}).get("data") or [{}])[0]
                if got.get("is_sent") is False:
                    self.log("TWITCH chat dropped: %s", (got.get("drop_reason") or {}).get("code"))
                self._say(action, *(("Failed", "run") if got.get("is_sent") is False else ("Sent", "live")))
            elif what == "announce" and text.partition(":")[2].strip():
                colour, _, text = text.partition(":")
                self._ask("chat/announcements", "POST", {"message": text[:CHAT], "color": colour if colour in COLOURS else COLOURS[0]},
                          **self._me())
                self._say(action, "Sent", "live")
            elif what == "shield":
                self._shield()                   # somebody may have switched it elsewhere
                self._shield("PUT", {"is_active": not self.shield})
                self._say(action, *(("On", "live") if self.shield else ("Off", "")))
            elif what == "rule" and text in RULES:
                self._rules()
                self._rules("PATCH", {RULES[text]: not self.rules[RULES[text]]})
                self._say(action, *(("On", "live") if self.rules[RULES[text]] else ("Off", "")))
            elif what == "rule" and text == "clear":
                self._ask("moderation/chat", "DELETE", **self._me())
                self._say(action, "Cleared", "live")
            elif what == "ad" and text.isdigit():
                self._streams()
                if not self.live:
                    raise Answer(404)
                self._ask("channels/commercial", "POST", {"broadcaster_id": me, "length": min(int(text), ADS[-1])})
                self._say(action, "Started", "live")
            else:
                self.says.pop(action, None)
                return
            self.log("TWITCH %s", what)
        except Answer as e:
            self.log("TWITCH refused %s: %d", what, e.code)
            if e.code == 404 and what in ("clip", "marker", "ad"):
                self.live = False
                self._say(action, "Not live", "gone")
            elif e.code == 429 and what == "ad":     # Twitch wants a break between two
                self._say(action, "Too early", "run")
            else:
                self._say(action, "Failed", "run")
        except Closed:
            self._say(action, "Failed", "run")
            raise

    def _look_for_clips(self, now):
        for action, (clip, due, end) in list(self.clips.items()):
            if now < due:
                continue
            try:
                there = clip and self._ask("clips", id=clip).get("data")
            except Answer:
                there = None
            if there or not clip or now >= end:
                del self.clips[action]
                self._say(action, *(("Saved", "live") if there else ("Failed", "run")))
            else:
                self.clips[action] = clip, time.monotonic() + CLIP_S[0], end


# ---------------------------------------------------------------- test


class FakeTwitch(threading.Thread):
    """Enough of Twitch for the tests: the code, tokens that end, stream, clips, markers, chat."""

    def __init__(self, number="abcdefghij0123456789abcdefghij"):
        super().__init__(daemon=True)
        self.number, self.public, self.allow, self.calls = number, True, None, []       # allow: None = not decided yet
        self.tokens, self.refreshes, self.turn, self.down, self.scopes = set(), set(), 0, False, SCOPES
        self.stream, self.clips, self.slow, self.markers, self.chat, self.drop = None, {}, 1, [], [], False
        self.news, self.shield, self.rules, self.cleared, self.ads, self.partner = [], False, dict.fromkeys(RULES.values(), False), 0, [], True
        fake = self

        class Web(http.server.BaseHTTPRequestHandler):
            def answer(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                where, _, query = self.path.partition("?")
                code, got = fake.reply(self.command, where, dict(urllib.parse.parse_qsl(query)), body, self.headers)
                self.send_response(code)
                self.end_headers()
                if code != 204:
                    self.wfile.write(json.dumps(got).encode())
            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = answer

            def log_message(self, *a):
                pass
        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
        self.url = "http://127.0.0.1:%d/" % self.web.server_port
        self.start()

    def run(self):
        self.web.serve_forever(.05)

    def close(self):
        self.web.shutdown()
        self.web.server_close()

    def grant(self):
        self.turn += 1
        self.tokens, self.refreshes = {"access-%d" % self.turn}, {"refresh-%d" % self.turn}
        return 200, {"access_token": "access-%d" % self.turn, "refresh_token": "refresh-%d" % self.turn,
                     "expires_in": 14400, "scope": SCOPES, "token_type": "bearer"}

    def reply(self, method, where, query, body, head):
        self.calls.append((method, where, query, body))
        if self.down:
            return 503, {}
        if where == "/id/device":
            form = dict(urllib.parse.parse_qsl(body))
            if form["client_id"] != self.number:
                return 400, {"status": 400, "message": "invalid client"}
            return 200, {"device_code": "device-1", "user_code": "ABCDEFGH", "expires_in": 1800, "interval": 1,
                         "verification_uri": "https://www.twitch.tv/activate?device-code=ABCDEFGH"}
        if where == "/id/token":
            form = dict(urllib.parse.parse_qsl(body))
            if not self.public:
                return 403, {"status": 403, "message": "invalid client secret"}
            if form["grant_type"] == "refresh_token":
                return self.grant() if form["refresh_token"] in self.refreshes else (400, {"message": "Invalid refresh token"})
            if self.allow is None:
                return 400, {"status": 400, "message": "authorization_pending"}
            self.scopes = SCOPES
            return self.grant() if self.allow else (400, {"status": 400, "message": "invalid device code"})
        token = (head.get("Authorization") or " ").split(" ")[1]
        if token not in self.tokens:
            return 401, {"status": 401, "message": "invalid access token"}
        if where == "/id/validate":
            return 200, {"client_id": self.number, "login": "tester", "scopes": self.scopes, "user_id": "900", "expires_in": 5000}
        if head.get("Client-Id") != self.number:
            return 401, {"message": "Client ID and OAuth token do not match"}
        if where == "/api/streams":
            return 200, {"data": [] if self.stream is None else [{"user_id": "900", "viewer_count": self.stream}]}
        if where == "/api/clips" and method == "GET":
            self.clips[query["id"]] -= 1
            return 200, {"data": [{"id": query["id"]}] if self.clips[query["id"]] < 0 else []}
        if where == "/api/chat/messages":
            self.chat.append(json.loads(body))
            return 200, {"data": [{"message_id": "1", "is_sent": not self.drop, "drop_reason": {"code": "msg_duplicate"} if self.drop else None}]}
        if where in ("/api/chat/announcements", "/api/moderation/shield_mode", "/api/chat/settings", "/api/moderation/chat"):
            if query != {"broadcaster_id": "900", "moderator_id": "900"}:
                return 400, {"message": "wrong query"}
            if where.endswith("announcements"):
                self.news.append(json.loads(body))
                return 204, None
            if method == "DELETE":
                self.cleared += 1
                return 204, None
            if where.endswith("shield_mode"):
                self.shield = json.loads(body)["is_active"] if method == "PUT" else self.shield
                return 200, {"data": [{"is_active": self.shield, "moderator_id": "900"}]}
            if method == "PATCH":
                self.rules.update(json.loads(body))
            return 200, {"data": [dict(self.rules, slow_mode_wait_time=None)]}
        if where == "/api/channels/commercial":
            if self.stream is None or not self.partner:
                return 400, {"message": "must be streaming live"}
            if self.ads:
                return 429, {"message": "cooldown"}
            self.ads.append(json.loads(body))
            return 200, {"data": [{"length": 30, "message": "", "retry_after": 480}]}
        if self.stream is None:
            return 404, {"message": "not live"}
        if where == "/api/clips":
            self.clips["Clip%d" % len(self.clips)] = self.slow
            return 202, {"data": [{"id": "Clip%d" % (len(self.clips) - 1), "edit_url": "https://x"}]}
        self.markers.append(json.loads(body))
        return 200, {"data": [{"id": "1"}]}


def until(what, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(.01)
    return bool(what())


def selftest():
    """Offline: the whole way against a small copy of Twitch on this computer."""
    global path, ID_URL, API_URL, RETRY_S, CLIP_S, SAY_S, APP, LOOK_S
    import tempfile
    real, logs, bad = (path, ID_URL, API_URL, RETRY_S, CLIP_S, SAY_S, APP, LOOK_S), [], []

    def check(name, ok):
        if not ok:
            bad.append(name)
    run, fake = os.environ.get("XDG_RUNTIME_DIR"), FakeTwitch()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["XDG_RUNTIME_DIR"] = tmp      # for shared()
        path, ID_URL, API_URL = (lambda: os.path.join(tmp, "sub", "twitch.json")), fake.url + "id/", fake.url + "api/"
        RETRY_S, CLIP_S, SAY_S, APP = .1, (.1, 1), .4, ""
        good, seen = dict(STANDARD, id=fake.number), []

        def refused(d):
            try:
                sign_in(d, lambda *a: seen.append(a))
            except Refused as e:
                return e.what
        try:
            check("no file", load() == STANDARD)
            for wrong in ("12", "ABC" * 10, "x" * 41, "a b" * 9):
                try:
                    clean({"id": wrong})
                    check("refuses " + wrong, False)
                except ValueError:
                    pass
            check("unknown application", refused(dict(good, id="z" * 30)) == "id" and not seen)
            fake.allow = False
            check("code not used", refused(good) == "late" and seen == [("ABCDEFGH", "https://www.twitch.tv/activate?device-code=ABCDEFGH")])
            fake.public = False
            check("wrong kind of application", refused(good) == "public")
            fake.public, fake.allow, got = True, None, []
            t = threading.Thread(target=lambda: got.append(sign_in(good, lambda *a: None)), daemon=True)
            t.start()
            time.sleep(1.3)
            check("waits for the user", not got and t.is_alive())
            fake.allow = True
            check("allowed", until(lambda: got) and got[0]["token"] == "access-1" and got[0]["login"] == "tester" and got[0]["user"] == "900")
            form = dict(urllib.parse.parse_qsl(next(c[3] for c in fake.calls if c[1] == "/id/device")))
            check("asks for no more than needed", form["scopes"].split() == SCOPES and "client_secret" not in form)
            save(dict(got[0], on=True))
            check("file", load()["token"] == "access-1" and os.stat(path()).st_mode & 0o777 == 0o600)
            c = Client(lambda t, *a: logs.append(t % a), share=True)
            c.expired = lambda: seen.append("expired")
            c.do("clip")
            check("dark", c.light("twitch:clip") == "off" and c.look("twitch:chat:x") == "gone" and not c.todo and c.text("twitch:viewers") == "")
            c.start()
            check("connects", until(lambda: c.ok) and c.state == "ok" and until(lambda: (shared() or {}).get("state") == "ok"))
            time.sleep(.2)
            check("asks nothing without a button", not any(x[1] == "/api/streams" for x in fake.calls))
            c.watch(["twitch:chat:Hi"])
            time.sleep(.2)
            check("nor for a message", not any(x[1] == "/api/streams" for x in fake.calls))
            c.watch(["", "twitch:viewers"])
            check("offline", until(lambda: c.live is False) and c.text("twitch:viewers") == T("Offline") and c.look("twitch:clip") == "gone"
                  and c.look("twitch:chat:Hi") == "")
            c.do("clip")
            check("clip: not live", until(lambda: c.text("twitch:clip") == T("Not live")) and until(lambda: c.text("twitch:clip") == ""))
            c.do("chat:Hi: 50 % ä")
            check("chat goes offline, too", until(lambda: c.text("twitch:chat:Hi: 50 % ä") == T("Sent")) and fake.chat == [
                {"broadcaster_id": "900", "sender_id": "900", "message": "Hi: 50 % ä"}])
            fake.drop = True
            c.do("chat:Hi")
            check("chat refused", until(lambda: c.text("twitch:chat:Hi") == T("Failed")) and c.light("twitch:chat:Hi") == "red")
            c.do("announce:blue:Hi: all")
            check("announcement", until(lambda: c.text("twitch:announce:blue:Hi: all") == T("Sent")) and fake.news == [{"message": "Hi: all", "color": "blue"}])
            c.do("announce:odd:Hi")
            check("unknown colour: the usual one", until(lambda: fake.news[1:] == [{"message": "Hi", "color": "primary"}]))
            c.do("announce:blue: ")
            c.do("rule")
            check("nothing chosen: nothing happens", until(lambda: not c.busy) and len(fake.news) == 2 and c.text("twitch:rule") == "")
            check("not asked for without a button", not any(x[0] == "GET" and x[1] in ("/api/moderation/shield_mode", "/api/chat/settings") for x in fake.calls))
            fake.shield = True
            c.watch(["twitch:viewers", "twitch:shield", "twitch:rule:slow"])
            c.do("viewers")
            check("shield mode is on already", until(lambda: c.look("twitch:shield") == "live") and c.look("twitch:rule:slow") == "")
            c.do("shield")
            check("shield mode off", until(lambda: c.text("twitch:shield") == T("Off")) and fake.shield is False and c.look("twitch:shield") == "")
            fake.shield = True                   # by a moderator meanwhile
            until(lambda: not c.text("twitch:shield"))
            c.do("shield")
            check("switches what is there now", until(lambda: c.text("twitch:shield") == T("Off")) and fake.shield is False)
            for rule, key in RULES.items():
                c.do("rule:" + rule)
                check("rule " + rule, until(lambda: c.text("twitch:rule:" + rule) == T("On")) and fake.rules[key] and c.look("twitch:rule:" + rule) == "live")
            check("rules do not touch each other", all(fake.rules.values()))
            until(lambda: not c.text("twitch:rule:slow"))
            c.do("rule:slow")
            check("rule off", until(lambda: c.text("twitch:rule:slow") == T("Off")) and [k for k, v in fake.rules.items() if not v] == ["slow_mode"])
            c.do("rule:clear")
            check("chat cleared", until(lambda: c.text("twitch:rule:clear") == T("Cleared")) and fake.cleared == 1)
            c.do("ad:30")
            check("ad: not live", until(lambda: c.text("twitch:ad:30") == T("Not live")) and not fake.ads)
            check("held", hold("twitch:ad:30") and hold("twitch:rule:clear") and not hold("twitch:rule:slow") and not hold("twitch:clip"))
            fake.drop, fake.stream = False, 37
            fake.partner = False
            until(lambda: not c.text("twitch:ad:30"))
            c.do("ad:30")
            check("ad: not allowed", until(lambda: c.text("twitch:ad:30") == T("Failed")))
            fake.partner = True
            until(lambda: not c.text("twitch:ad:30"))
            c.do("ad:30")
            check("ad", until(lambda: c.text("twitch:ad:30") == T("Started")) and fake.ads == [{"broadcaster_id": "900", "length": 30}])
            until(lambda: not c.text("twitch:ad:30"))
            c.do("ad:30")
            check("ad: too early", until(lambda: c.text("twitch:ad:30") == T("Too early")) and len(fake.ads) == 1)
            c.watch(["", "twitch:viewers"])
            c.do("viewers")
            check("live, viewers", until(lambda: c.text("twitch:viewers") == "37") and c.look("twitch:viewers") == "live" and c.look("twitch:clip") == "")
            for _ in range(3):
                c.do("marker:Boss")
            check("marker", until(lambda: c.text("twitch:marker:Boss") == T("Saved")) and c.look("twitch:marker:Boss") == "live")
            check("a double press counts once", fake.markers == [{"user_id": "900", "description": "Boss"}])
            c.do("marker")
            check("marker without a note", until(lambda: fake.markers[1:] == [{"user_id": "900"}]))
            c.do("clip")
            check("clip is on its way", until(lambda: fake.clips) and c.text("twitch:clip") == "…")
            check("clip is there", until(lambda: c.text("twitch:clip") == T("Saved")) and fake.clips == {"Clip0": -1})
            until(lambda: not c.text("twitch:clip"))
            fake.slow = 99
            c.do("clip")
            check("clip never comes", until(lambda: c.text("twitch:clip") == T("Failed")))
            fake.tokens = set()
            c.do("chat:Again")
            check("token ended: a new one, nothing lost", until(lambda: fake.chat[-1]["message"] == "Again") and load()["token"] == "access-2" == c.settings["token"])
            check("only one takes it", fresh("access-1")["token"] == "access-2")
            save(dict(load(), until=time.time() + 60))
            c.reload()
            check("new token in time", until(lambda: load()["token"] == "access-3") and until(lambda: c.ok))
            fake.down = True
            c.do("chat:Lost")
            check("no network", until(lambda: not c.ok) and until(lambda: c.state == "away"))
            c.do("chat:Lost")
            fake.down = False
            check("comes back, nothing is made up for", until(lambda: c.ok) and not any(m["message"] == "Lost" for m in fake.chat))
            check("the end is not told too early", "expired" not in seen)
            fake.tokens, fake.refreshes = set(), set()
            c.do("viewers")
            check("permission ended", until(lambda: c.state == "again") and not c.ok and seen[-1] == "expired")
            n = len(fake.calls)
            time.sleep(.4)
            check("does not go on trying", len(fake.calls) == n)
            c.reload()
            until(lambda: len(fake.calls) > n and c.state == "again")
            check("told once", seen.count("expired") == 1)
            save(dict(sign_in(good, lambda *a: None), on=True))
            c.reload()
            check("connected again", until(lambda: c.ok and c.state == "ok"))
            check("everything allowed", shared()["less"] is False)
            fake.scopes = SCOPES[:3]             # as if the others came with a newer version
            c.watch(["twitch:shield", "twitch:rule:slow", "twitch:viewers"])
            c.reload()
            check("fewer permissions: still connected, the window knows", until(lambda: c.ok and (shared() or {}).get("less") is True) and c.state == "ok")
            n, end = len(fake.calls), seen.count("expired")
            c.do("chat:Old")
            check("what was allowed goes on", until(lambda: fake.chat[-1]["message"] == "Old") and c.look("twitch:chat:x") == "")
            c.do("shield")
            check("the new ones say why", c.text("twitch:shield") == T("Reconnect") and c.look("twitch:shield") == c.look("twitch:rule:clear") == "gone")
            time.sleep(.2)
            check("and are not tried", not any("moderation" in x[1] or "settings" in x[1] for x in fake.calls[n:]) and seen.count("expired") == end)
            save(dict(sign_in(good, lambda *a: None), on=True))
            c.reload()
            check("allowed again: all of them", until(lambda: c.ok and (shared() or {}).get("less") is False) and until(lambda: c.look("twitch:rule:clear") == ""))
            save(dict(load(), on=False))
            c.reload()
            check("off", until(lambda: c.state == "off"))
            c.stop()
            c.join(3)
            check("ends", not c.is_alive() and shared() is None and not os.path.exists(shared_path()))
            check("nothing private in the log", not any(x in t for t in logs for x in ("access-", "refresh-", "tester", "900", "Hi", "Boss")))
        finally:
            fake.close()
            path, ID_URL, API_URL, RETRY_S, CLIP_S, SAY_S, APP, LOOK_S = real
            os.environ.pop("XDG_RUNTIME_DIR") if run is None else os.environ.__setitem__("XDG_RUNTIME_DIR", run)
    for b in bad:
        print("  twitch: %s FAIL" % b)
    print("  twitch: code, tokens, clip, marker, chat, rules, shield, ad, viewers: %s" % ("OK" if not bad else "FAIL"))
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
