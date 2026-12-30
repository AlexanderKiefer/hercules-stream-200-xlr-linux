"""twitchwin.py — the Twitch part of the config editor: sign in under Plugins, and the fields at a button."""
import sys
import threading
import tkinter as tk
from tkinter import ttk

import choices
import obswin
import twitch
from i18n import T

SHOWN = {"off": ("Not switched on", "muted"), "asking": ("Connecting …", "muted"), "ok": ("Connected", "ok"),
         "allow": ("Your browser opens Twitch. Allow it there. The code is %s", "warn"),
         "wait": ("Set up. Connects as soon as the software and the device are running.", "muted"),
         "away": ("Twitch cannot be reached. Is there a connection to the internet?", "bad"),
         "id": ("Twitch does not know this application ID.", "bad"),
         "public": ("Please choose \"Public\" as client type of the application at Twitch.", "bad"),
         "late": ("The code was not used in time or it was refused. Please connect again.", "bad"),
         "again": ("The permission has ended. That happens after 30 days without this software or after a new password at Twitch. "
                   "Press \"Connect\" once, your buttons stay as they are.", "bad"),
         "more": ("Connected. Some buttons are new and need your permission: press \"Connect\" once under Settings. All others go on.", "warn"),
         "refused": ("Twitch has refused it.", "bad")}
DAYS = ("Good to know: The software renews the permission by itself. If you do not use it for 30 days, Twitch ends it. "
        "Then just press \"Connect\" again.")
HELP = ("Make an application at Twitch once, it is free:\n\n1. Open the page and press \"Register Your Application\".\n"
        "2. Any name, as address http://localhost, as client type \"Public\".\n3. Copy the \"Client ID\" into the field here.")
LIVE = "This only works while you are live."


AD = "Only while you are live, and only for affiliates and partners of Twitch. Hold the button for a second."
HELD = "All messages disappear for everybody. Hold the button for a second."
RULE = "The next press switches it off again. The button is green while it is on."
COLOURS = [("primary", "Primary (standard)"), ("blue", "Blue"), ("green", "Green"), ("orange", "Orange"), ("purple", "Purple")]


class Settings(obswin.Fold):
    """One button. changed() is called when it was switched on or off."""

    def __init__(self, parent, th, row, changed, dot, toggle, link):
        super().__init__(parent, th, dot, toggle)
        self.changed, self.link, self.turn, self.got, self.code = changed, link, 0, None, None
        s = twitch.load()
        self.number = tk.StringVar(value=s["id"])
        if not twitch.APP:                       # this build has no application of its own
            ttk.Button(self.body, text=T("Open the page of Twitch"), command=lambda: link(twitch.PORTAL)).pack(anchor="w", pady=(0, 10))
            row(self.body, "Client ID from Twitch", lambda p: ttk.Entry(p, textvariable=self.number, width=36), HELP).pack(anchor="w", pady=(0, 10))
        self.button = ttk.Button(self.body, command=self.press)
        self.button.pack(anchor="w")
        self.days = ttk.Label(self.body, text=T(DAYS), foreground=th.muted, wraplength=380, justify="left")
        self.on, self.mark, self.login, self.seen = s["on"], s["mark"], s["login"], None
        self.less = False                        # it is on, but not everything is allowed
        self.fold(True)
        self.show("asking" if self.on else "off")
        self._follow()

    def destroy(self):
        if getattr(self, "timer", None):
            self.after_cancel(self.timer)
            self.timer = None
            self.turn += 1
        super().destroy()

    def show(self, state, text=None):
        words, colour = SHOWN[state]
        self.state, words = state, T(words)
        if state == "allow":
            words = words % (self.code or "…")
        elif state == "ok" and self.login:
            words += " (%s)" % self.login
        elif state == "refused" and text:
            words += " (%s)" % text[:80]
        self.say(words, colour)
        if state in ("off", "wait", "asking", "ok", "allow"):
            self.days.pack(anchor="w", pady=(8, 0))
        else:                                    # there is something more important to read
            self.days.pack_forget()
        self.button.config(text=T("Cancel") if state == "allow" else T("Disconnect") if self.on and not self.less else T("Connect"))

    def _follow(self):
        self.timer = self.after(250, self._follow)
        if self.state == "allow" and self.code and self.code not in self.words.cget("text"):
            self.show("allow")
        if self.got:                             # the sign-in has ended
            (state, new, text), self.got = self.got[0], None
            if state == "ok":
                self.on, self.less, self.mark, self.login = True, False, new["mark"], new["login"]
                twitch.save(new)
                self._news("asking")
                self.fold(True)
            else:
                self.show(state, text)
        if self.on:
            now = twitch.shared() or {"state": "wait"}
            state = now["state"]
            if now.get("mark", self.mark) != self.mark or state == "off":
                state = "asking"                 # it has not read the new settings yet
            self.less = state == "ok" and now.get("less") is True
            if self.less:
                state = "more"
            if state != self.seen and (self.state != "allow" or not self.less):
                self.seen = state
                if state in ("again", "id", "public", "refused"):    # the button connects again
                    self.on = False
                    self.fold(False)
                self.show(state)

    def _news(self, state):
        """The settings were changed: tell the running software."""
        obswin.tell("twitch")
        self.seen = None
        self.show(state)
        self.changed()

    def press(self):
        self.turn += 1                           # what is on its way does not count any more
        turn, self.got, self.code = self.turn, None, None
        if self.state == "allow":
            self.seen = None
            self.show("asking" if self.on else "off")
            return
        if self.on and not self.less:            # the permission is forgotten, too
            self.on = False
            twitch.save(dict(twitch.load(), on=False, token="", refresh="", until=0, user="", login=""))
            self._news("off")
            return
        try:
            s = twitch.clean({"id": self.number.get()})
            if not twitch.app(s):
                raise ValueError("id")
        except ValueError:
            self.show("id")
            return
        self.show("allow")

        def code(shown, page):                   # called in the thread
            if turn == self.turn:
                self.code = shown
                self.link(page)

        def work():
            try:
                got = "ok", dict(twitch.sign_in(s, code, lambda: turn != self.turn), on=True), None
            except twitch.Refused as e:
                got = "refused" if e.what == "again" else e.what, None, e.text
            except OSError:
                got = "away", None, None
            if turn == self.turn:
                if got[0] != "ok":
                    print("TWITCH sign-in:", got[0], file=sys.stderr, flush=True)
                self.got = [got]
        threading.Thread(target=work, daemon=True).start()


def note(parent, ui, text=None):
    """What to know about the button, and whether Twitch is set up at all."""
    fr = ttk.Frame(parent)
    for t, colour in ((text, ui.th.muted), (None if twitch.load()["on"] else "Connect Twitch under Plugins first.", ui.th.warn)):
        if t:
            ttk.Label(fr, text=T(t), foreground=colour, wraplength=330, justify="left").pack(anchor="w", pady=(0, 6))
    return fr


def words(parent, ui, arg, put, most, text):
    """A field for a text of at most so many characters."""
    fr = ttk.Frame(parent)
    fr.var = tk.StringVar(value=arg)

    def changed(*_):
        now = fr.var.get()
        if len(now) > most:                      # Tk does not call this again for a change made in here
            now = now[:most]
            fr.var.set(now)
        put(now)
    fr.var.trace_add("write", changed)
    fr.field = ttk.Entry(fr, textvariable=fr.var, width=38)
    fr.field.pack(anchor="w", pady=(0, 8))
    note(fr, ui, text).pack(anchor="w")
    return fr


def choice(parent, ui, arg, put, pairs, text=None):
    """A list to choose from."""
    fr = ttk.Frame(parent)
    fr.list = ui._choice(fr, arg, put, pairs)
    fr.list.pack(anchor="w", pady=(0, 8))
    fr.note = note(fr, ui, text)
    fr.note.pack(anchor="w")
    return fr


def rule(parent, ui, arg, put):
    """What a button does with the chat; nothing until something is chosen."""
    def chosen(value):
        put(value)
        fr.note.destroy()
        fr.note = note(fr, ui, HELD if value == "clear" else RULE if value else None)
        fr.note.pack(anchor="w")
    fr = choice(parent, ui, arg, chosen, [("", T("Not selected"))] + [(v, T(n)) for v, n in choices.RULES],
                HELD if arg == "clear" else RULE if arg else None)
    return fr


def announcement(parent, ui, arg, put):
    """The text and its colour: "colour:text"."""
    colour, _, text = arg.partition(":")
    now = {"colour": colour if colour in twitch.COLOURS else twitch.COLOURS[0], "text": text}

    def changed(**new):
        now.update(new)
        put(now["colour"] + ":" + now["text"] if now["text"].strip() else "")
    fr = ttk.Frame(parent)
    ui._row(fr, "Colour", lambda p: setattr(fr, "list", ui._choice(
        p, now["colour"], lambda v: changed(colour=v), [(c, T(n)) for c, n in COLOURS])) or fr.list).pack(side="bottom", anchor="w")
    fr.text = words(fr, ui, text, lambda t: changed(text=t), twitch.CHAT, "One press sends it at once, in your name.")
    fr.text.pack(anchor="w")
    return fr
