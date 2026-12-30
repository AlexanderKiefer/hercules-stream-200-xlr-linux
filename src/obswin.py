"""obswin.py — the OBS part of the config editor: address and password under Plugins, and what a button does.

The window has a connection to OBS of its own, so it works without the device, too.
"""
import threading
import tkinter as tk
from tkinter import ttk

import livelink
import obs
from i18n import T

SHOWN = {"off": ("Not switched on", "muted"), "asking": ("Connecting …", "muted"), "ok": ("Connected", "ok"),
         "password": ("OBS does not accept the password", "bad"),
         "away": ("OBS cannot be reached. Is it running?", "bad")}
PLACES = "This computer", "Another computer at home"
HELP = ("In OBS open Tools, WebSocket Server Settings, and enable the server. \"Show Connect Info\" there shows the "
        "password. If OBS runs on another computer, its firewall may ask once.\n\nThe password is kept in a file only "
        "you can read, not in a profile. The connection is not encrypted, so use it only in your home network.")
last = {"state": "off", **obs.NOTHING}           # what OBS said last, for all fields
ears = []                                        # (widget, what to call when `last` has changed)
CAPTIONS = {"items": ("Scene", "Source"), "filters": ("Source", "Filter"), "media": ("Scene", "Media source")}
EMPTY = {"scenes": "No scene", "items": "No source", "filters": "No filter", "media": "No media", "audio": "No audio source", "profiles": "No profile", "collections": "No collection"}


def listen(widget, call):
    ears.append((widget, call))
    call()


def _there(widget):
    try:
        return widget.winfo_exists()
    except tk.TclError:                          # its whole window is closed
        return False


def tell_all():
    ears[:] = [e for e in ears if _there(e[0])]
    for _, call in list(ears):
        call()


def tell(what="obs", news="changed"):
    """The running software reads obs.json (or discord.json) again."""
    link = livelink.Client()
    link.poll()                                  # connects
    link.send(what, news)
    link.close()


class Fold(ttk.Frame):
    """The state in words, and the settings of a plugin folded behind `toggle`; `dot` shows the state, too."""

    def __init__(self, parent, th, dot, toggle):
        super().__init__(parent)
        self.th, self.dot, self.toggle = th, dot, toggle
        self.words = ttk.Label(self, wraplength=380, justify="left")
        self.words.pack(anchor="w")
        self.body = ttk.Frame(self)
        toggle.config(command=lambda: self.fold(self.body.winfo_manager() == "pack"))

    def say(self, text, colour):
        good, colour = colour == "ok", getattr(self.th, colour)
        self.dot.config(foreground=colour)
        self.words.config(text=text, foreground=self.th.muted if good else colour)

    def fold(self, away):
        if away:
            self.body.pack_forget()
        else:
            for f in self.master.winfo_children():       # only one is open, else they do not fit
                if isinstance(f, Fold) and f is not self:
                    f.fold(True)
            self.body.pack(anchor="w", pady=(10, 0))
        self.toggle.config(text=T("Settings") + (" \u25be" if away else " \u25b4"))


class Settings(Fold):
    """Address, port, password and one button, see Fold.
    changed() is called when it was switched on or off. While the window exists it keeps `last` up to date."""

    def __init__(self, parent, th, row, changed, dot, toggle):
        super().__init__(parent, th, dot, toggle)
        self.changed = changed
        s = obs.load()
        here = s["host"] in ("127.0.0.1", "localhost")
        self.host, self.port = tk.StringVar(value="" if here else s["host"]), tk.StringVar(value=str(s["port"]))
        self.password = tk.StringVar(value=s["password"])

        def where(p):
            self.place = ttk.Combobox(p, values=[T(x) for x in PLACES], state="readonly", width=26)
            self.place.current(0 if here else 1)
            self.place.bind("<<ComboboxSelected>>", lambda e: self._place())
            return self.place
        row(self.body, "Where does OBS run?", where, HELP).pack(anchor="w", pady=(0, 10))
        self.line = ttk.Frame(self.body)
        self.line.pack(anchor="w", pady=(0, 10))
        self.address = row(self.line, "Address", lambda p: ttk.Entry(p, textvariable=self.host, width=20))
        self.port_row = row(self.line, "Port", lambda p: ttk.Entry(p, textvariable=self.port, width=7))
        self.port_row.pack(side="left")
        row(self.body, "Password", lambda p: ttk.Entry(p, textvariable=self.password, width=28, show="•")).pack(
            anchor="w", pady=(0, 12))
        self.button = ttk.Button(self.body, command=self.press)
        self.button.pack(anchor="w")
        self._place()
        self.on = s["on"]
        self.fold(self.on)
        self.client = obs.Client()               # only to notice when OBS comes and goes
        self.client.start()
        self.seen, self.got, self.later = None, None, 0
        last.update(obs.NOTHING, state="asking" if self.on else "off")
        listen(self, self.show)
        self._follow()

    def destroy(self):
        if getattr(self, "timer", None):
            self.after_cancel(self.timer)
            self.timer = None
            self.client.stop()
        super().destroy()

    def _follow(self):
        """Has anything changed? What OBS has is read by a thread of its own, so the window never waits."""
        self.timer = self.after(250, self._follow)
        now = self.client.state, self.client.changes
        if self.got:                             # an answer is there
            (state, found), self.got = self.got[0], None
            if self.client.state != "ok":
                pass
            elif state == "ok":
                last.update(found, state="ok")
                tell_all()
            else:                                # it changes its scenes just now
                self.seen, self.later = None, 4
        self.later = max(0, self.later - 1)
        if now == self.seen or self.later or self.asking():
            return
        self.seen = now
        if now[0] == "ok":
            self.got, settings = [], obs.load()
            threading.Thread(target=lambda box=self.got: box.append(obs.ask(settings)), daemon=True).start()
        elif now[0] != last["state"]:
            if now[0] == "password":             # to type another one
                self.on = False
            last.update(obs.NOTHING, state=now[0])
            tell_all()

    def asking(self):
        return self.got is not None and not self.got

    def _place(self):
        if self.place.current():
            self.address.pack(side="left", padx=(0, 14), before=self.port_row)
        else:
            self.address.pack_forget()

    def show(self, state=None, text=None):
        state = state or last["state"]
        words, colour = SHOWN[state]
        words = T(words)
        if state == "ok":
            words += ", " + T("scenes: %d") % len(last["scenes"])
        self.say(text or words, colour)
        self.button.config(text=T("Disconnect") if self.on else T("Connect"))

    def fields(self):
        return {"on": self.on, "host": self.host.get() if self.place.current() else "127.0.0.1",
                "port": self.port.get(), "password": self.password.get()}

    def press(self):
        """Connect with what is in the fields, or switch it off."""
        self.on = not self.on
        try:
            obs.save(self.fields())
        except ValueError as e:
            self.on = False
            self.show("away", T("Please check the address.") if str(e) == "host" else T("Please check the port."))
            return
        except OSError as e:
            self.on = not self.on
            self.show("away", str(e))
            return
        tell()
        last.update(obs.NOTHING, state="asking" if self.on else "off")
        self.seen, self.got = None, None         # an answer on its way does not count any more
        self.client.reload()
        self.changed()
        tell_all()


def note(parent, ui, text=None):
    """What to know about an action, and whether OBS is set up at all."""
    fr = ttk.Frame(parent)
    for t, colour in ((text, ui.th.muted), (None if obs.load()["on"] else T("Connect OBS under Plugins first."), ui.th.warn)):
        if t:
            ttk.Label(fr, text=t, foreground=colour, wraplength=330, justify="left").pack(anchor="w", pady=(0, 6))
    return fr


def knob_note(parent, ui, lane):
    """Desktop and microphone: a source of the audio settings, which can be switched off there."""
    name = {"obs:mic": "Mic/Aux"}.get(lane, "Desktop Audio")
    fr = note(parent, ui, T("The source \"%s\" from the audio settings of OBS. Push the knob to mute it.") % name)
    none = ttk.Label(fr, text=T("\"%s\" is disabled in OBS. Choose a device for it there under Settings, Audio.") % name,
                     foreground=ui.th.warn, wraplength=330, justify="left")

    def look():
        if last["state"] == "ok" and not last["special"].get(obs.SPECIAL[lane]):
            none.pack(anchor="w")
        else:
            none.pack_forget()
    listen(fr, look)
    return fr


class Choice(ttk.Combobox):
    """A list with a hint in it while nothing is chosen. When there is nothing to choose it says why."""

    def __init__(self, parent, th, var, width):
        super().__init__(parent, textvariable=var, width=width)
        self.var, self.why = var, None
        self.hint = ttk.Label(self, foreground=th.muted, background=th.field)
        self.hint.bind("<Button-1>", lambda e: (self.focus_set(), self.event_generate("<Down>")))
        self.bind("<<ComboboxSelected>>", lambda e: self.name() or var.set(""))
        var.trace_add("write", self._look)

    def name(self):
        """What is chosen; the hint is no name."""
        return "" if self.var.get() == self.why else self.var.get().strip()

    def offer(self, names, empty):
        self.why = None if names else empty
        self.config(values=names or [empty])
        self.hint.config(text=T("Choose…") if names else empty)
        self._look()

    def _look(self, *_):
        if self.var.get():
            self.hint.place_forget()
        else:
            self.hint.place(x=9, rely=.5, anchor="w", relwidth=1, width=-36)       # not over the arrow


def _nothing(what):
    return T({"ok": EMPTY[what], "asking": "Connecting …"}.get(last["state"], "Not connected"))


def one_field(parent, ui, name, put, what, text=None):
    """One name out of last[what], as OBS has them right now; another one can be typed."""
    fr, var = ttk.Frame(parent), tk.StringVar(value=name)
    fr.name, fr.list = var, Choice(fr, ui.th, var, 28)
    fr.list.pack(anchor="w", pady=(0, 8))
    listen(fr.list, lambda: fr.list.offer(last[what], _nothing(what)))
    var.trace_add("write", lambda *_: put(fr.list.name()))
    note(fr, ui, text).pack(anchor="w")
    return fr


def _inside(what):
    """{first: [second]} for the two lists of two_field."""
    if what == "filters":
        return last["filters"]
    order = [*last["scenes"], *(k for k in last["items"] if k not in last["scenes"])]         # groups at the end
    return {k: [n for n in last["items"].get(k, []) if what == "items" or n in last["media"]] for k in order}


def two_field(parent, ui, arg, put, what, text=None):
    """A scene or source, and what is in it. put("") until both are there. For a media source the scene only
    helps to find it: OBS plays the source, so only its name is kept."""
    media = what == "media"
    fr, row = ttk.Frame(parent), None
    a, b = (tk.StringVar(value=n) for n in (("", arg) if media else obs.unpair(arg)))
    row = ttk.Frame(fr)
    row.pack(anchor="w", pady=(0, 8))
    fr.names, fr.lists = (a, b), []
    for title, var in zip(CAPTIONS[what], fr.names):
        ui._row(row, title, lambda p, var=var: fr.lists.append(Choice(p, ui.th, var, 19)) or fr.lists[-1]).pack(
            side="left", padx=(0, 6))
    one, two = fr.lists

    def fill():
        found = _inside(what)
        if media and b.get() and not a.get():    # the scene it is in
            a.set(next((k for k, v in found.items() if b.get() in v), ""))
        one.offer(list(found), _nothing("scenes" if what != "filters" else what))
        two.offer(found.get(one.name()) or [], _nothing(what) if one.name() or not found
                  else "\u2190 " + T(CAPTIONS[what][0]))

    def first(*_):
        found = _inside(what).get(one.name())
        if found is not None and b.get() not in found:       # the second one belongs to another first one
            b.set("")
        fill()
        send()

    def send(*_):
        x, y = one.name(), two.name()
        put(y if media else obs.pair(x, y) if x and y else "")
    listen(fr, fill)
    a.trace_add("write", first)
    b.trace_add("write", send)
    note(fr, ui, text).pack(anchor="w")
    return fr
