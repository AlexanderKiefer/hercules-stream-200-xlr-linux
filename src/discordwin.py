"""discordwin.py — the Discord part of the config editor: sign in under Plugins, and the note at a button."""
import sys
import threading
import tkinter as tk
from tkinter import ttk

import choices
import discord
import obs
import obswin
from i18n import T

SHOWN = {"off": ("Not switched on", "muted"), "asking": ("Connecting …", "muted"), "ok": ("Connected", "ok"),
         "allow": ("Please press \"Authorize\" in Discord. It may take a minute until it asks.", "warn"),
         "wait": ("Set up. Connects as soon as the software and the device are running.", "muted"),
         "away": ("Discord cannot be reached. Is it running?", "bad"),
         "id": ("Discord does not know this application ID.", "bad"),
         "secret": ("Discord also wants the client secret of the application.", "bad"),
         "redirect": ("Discord does not know the address yet. Add it there under \"OAuth2\" at \"Redirects\" and save.", "bad"),
         "public": ("Please switch on \"Public Client\" at Discord under \"OAuth2\" and save.", "bad"),
         "again": ("The permission has ended. Please connect again.", "bad"),
         "refused": ("Discord has refused it.", "bad")}
HELP = ("Discord allows this only with an application of your own. It is free and made once:\n\n"
        "1. Open the page and press \"New Application\", any name will do.\n"
        "2. Under \"OAuth2\" switch on \"Public Client\", add this address under \"Redirects\" and save:\n%s\n"
        "3. Copy the \"Client ID\" from there into the field here.\n\nThe permission is kept in a file only you can read, "
        "not in a profile.")
last = {"state": "off", "channels": {}, "members": {}}      # what Discord said last, for all fields
WARNING = "Discord undoes this when the software ends: your microphone is open again then."


class Settings(obswin.Fold):
    """Application ID and one button. changed() is called when it was switched on or off."""

    def __init__(self, parent, th, row, changed, dot, toggle, link):
        super().__init__(parent, th, dot, toggle)
        self.changed, self.turn, self.got = changed, 0, None
        s = discord.load()
        self.number, self.secret = tk.StringVar(value=s["id"]), tk.StringVar(value=s["secret"])
        ttk.Button(self.body, text=T("Open the page of Discord"), command=lambda: link(discord.PORTAL)).pack(
            anchor="w", pady=(0, 10))

        def address(p):
            e = ttk.Entry(p, width=28)
            e.insert(0, discord.REDIRECT)
            e.config(state="readonly")
            return e
        row(self.body, "Address for \"Redirects\"", address).pack(anchor="w", pady=(0, 10))
        row(self.body, "Client ID", lambda p: ttk.Entry(p, textvariable=self.number, width=28), T(HELP) % discord.REDIRECT).pack(
            anchor="w", pady=(0, 10))
        self.secret_row = row(self.body, "Client secret", lambda p: ttk.Entry(p, textvariable=self.secret, width=28, show="•"))
        self.button = ttk.Button(self.body, command=self.press)
        self.button.pack(anchor="w")
        if s["secret"]:
            self._ask_secret()
        self.on = s["on"]
        self.fold(True)
        self.seen = self.known = None            # what the running software writes down, see discord.shared
        self.mark = s["mark"]
        last.update(state="off", channels={}, members={})
        self.show("asking" if self.on else "off")
        self._follow()

    def _ask_secret(self):
        self.secret_row.pack(anchor="w", pady=(0, 10), before=self.button)

    def destroy(self):
        if getattr(self, "timer", None):
            self.after_cancel(self.timer)
            self.timer = None
            self.turn += 1
        super().destroy()

    def show(self, state, text=None):
        words, colour = SHOWN[state]
        self.state = state
        self.say(T(words) + (" (%s)" % text[:80] if text and state == "refused" else ""), colour)
        self.button.config(text=T("Disconnect") if self.on else T("Cancel") if state == "allow" else T("Connect"))

    def _follow(self):
        self.timer = self.after(250, self._follow)
        if self.got:                             # the sign-in has ended
            (state, new, text), self.got = self.got[0], None
            if state == "ok":
                self.on, self.mark = True, new["mark"]
                discord.save(new)
                self._news("asking")
                self.fold(True)
            else:
                if state == "secret":
                    self._ask_secret()
                self.show(state, text)
        now = (discord.shared() or {"state": "wait"}) if self.on else {"state": "off"}
        if now.get("mark", self.mark) != self.mark or self.on and now["state"] == "off":
            now = {"state": "asking"}            # it has not read the new settings yet
        if now != self.known:
            self.known = now
            last.update(state=now["state"], channels=now.get("channels", {}), members=now.get("members", {}))
            obswin.tell_all()
        if self.on and now["state"] != self.seen:
            self.seen = now["state"]
            if self.seen in ("again", "id", "secret"):       # the button connects again
                self.on = False
            self.show(self.seen)

    def _news(self, state):
        """The settings were changed: tell the running software."""
        obswin.tell("discord")
        self.seen = None
        self.show(state)
        self.changed()

    def press(self):
        self.turn += 1                           # what is on its way does not count any more
        turn, self.got = self.turn, None
        if self.state == "allow":
            self.show("off")
            return
        if self.on:                              # the permission is forgotten, too
            self.on = False
            discord.save(dict(discord.load(), on=False, token="", refresh="", until=0))
            self._news("off")
            return
        try:
            s = discord.clean({"id": self.number.get(), "secret": self.secret.get()})
            if not s["id"]:
                raise ValueError("id")
            discord.save(s)
        except ValueError:
            self.show("id")
            return
        except OSError as e:
            self.show("refused", str(e))
            return
        self.show("allow")

        def work():
            try:
                got = "ok", dict(discord.sign_in(s, lambda: turn != self.turn), on=True), None
            except discord.Refused as e:
                got = "refused" if e.what == "again" else e.what, None, e.text
            except OSError:
                got = "away", None, None
            if got[0] != "ok":
                print("DISCORD sign-in:", got[0], got[2] or "", file=sys.stderr, flush=True)
            if turn == self.turn:
                self.got = [got]
        threading.Thread(target=work, daemon=True).start()


def note(parent, ui, text=None):
    """What to know about the button or knob, and whether Discord is set up at all."""
    fr = ttk.Frame(parent)
    for t, colour in ((text, ui.th.muted), (None if discord.load()["on"] else "Connect Discord under Plugins first.", ui.th.warn)):
        if t:
            ttk.Label(fr, text=T(t), foreground=colour, wraplength=330, justify="left").pack(anchor="w", pady=(0, 6))
    return fr


def _nothing(empty):
    return T({"ok": empty, "asking": "Connecting …"}.get(last["state"], "Not connected"))


def _list(parent, ui, var, width):
    c = obswin.Choice(parent, ui.th, var, width)
    c.config(state="readonly")                   # a name alone is of no use, Discord wants the number
    return c


def channel_field(parent, ui, arg, put):
    """A server, and a voice channel of it."""
    fr = ttk.Frame(parent)
    ident, name = obs.unpair(arg)
    fr.names = a, b = tk.StringVar(), tk.StringVar(value=name)
    row, fr.lists = ttk.Frame(fr), []
    row.pack(anchor="w", pady=(0, 8))
    for title, var in (("Server", a), ("Voice channel", b)):
        ui._row(row, title, lambda p, var=var: fr.lists.append(_list(p, ui, var, 19)) or fr.lists[-1]).pack(
            side="left", padx=(0, 6))
    one, two = fr.lists

    def fill():
        found = last["channels"]
        if not a.get() and ident and b.get():    # the server it is in
            a.set(next((k for k, v in found.items() if ident in v.values()), ""))
        one.offer(list(found), _nothing("No server"))
        two.offer(list(found.get(one.name(), {})), _nothing("No voice channel") if one.name() or not found else "\u2190 " + T("Server"))

    def first(_):
        b.set("")
        put("")
        fill()

    def second(_):
        new = last["channels"].get(one.name(), {}).get(two.name())
        put(obs.pair(new, two.name()) if new else "")
    one.bind("<<ComboboxSelected>>", first, add="+")
    two.bind("<<ComboboxSelected>>", second, add="+")
    obswin.tell("discord", "look")               # there may be new ones
    obswin.listen(fr, fill)
    note(fr, ui, "This moves you, also out of another voice channel. The next press leaves it.").pack(anchor="w")
    return fr


def member_field(parent, ui, arg, put, text, steps=False):
    """Somebody who is in your voice channel now. steps: and how much louder, "<step>:<id>/<name>"."""
    now = arg.partition(":")[::2] if steps else ("", arg)
    now = [now[0] or "+10", now[1]]
    fr, var = ttk.Frame(parent), tk.StringVar(value=obs.unpair(now[1])[1])
    row = ttk.Frame(fr)
    row.pack(anchor="w", pady=(0, 8))
    fr.name, fr.list = var, _list(row, ui, var, 28)
    fr.list.pack(side="left")

    def send(i, value):
        now[i] = value
        put(":".join(now) if steps and now[1] else now[1])
    if steps:
        fr.step = ui._choice(row, now[0], lambda v: send(0, v), [
            (n, n.replace("-", "\u2212") + " %") for n in choices.STEPS], width=6)
        fr.step.pack(side="left", padx=(6, 0))
    obswin.listen(fr.list, lambda: fr.list.offer(list(last["members"]), _nothing("Nobody else in your voice channel")))

    def chosen(_):
        new = last["members"].get(fr.list.name())
        send(1, obs.pair(new, fr.list.name()) if new else "")
    fr.list.bind("<<ComboboxSelected>>", chosen, add="+")
    note(fr, ui, text).pack(anchor="w")
    return fr
