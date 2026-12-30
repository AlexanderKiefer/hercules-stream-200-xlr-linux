"""obswin.py — the OBS part of the config editor: address and password under Plugins, and what a button does.

Both ask OBS themselves (obs.ask in a thread), so it works without the device, too.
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
last = {"state": "off", "scenes": []}            # what OBS said last, for all fields


def ask(widget, settings, done):
    """Ask OBS without blocking the window, then done() if the widget still exists."""
    got = []
    threading.Thread(target=lambda: got.append(obs.ask(settings)), daemon=True).start()

    def look():
        if not got:
            widget.after(60, look)
            return
        last["state"], scenes = got[0]
        if last["state"] == "ok":
            last["scenes"] = scenes
        done()
    widget.after(60, look)


def tell():
    """The running software reads obs.json again."""
    link = livelink.Client()
    link.poll()                                  # connects
    link.send("obs", "changed")
    link.close()


class Settings(ttk.Frame):
    """Address, port, password and one button. changed() is called when it was switched on or off."""

    def __init__(self, parent, th, row, changed=lambda: None):
        super().__init__(parent)
        self.th, self.turn, self.changed = th, 0, changed
        s = obs.load()
        here = s["host"] in ("127.0.0.1", "localhost")
        self.host, self.port = tk.StringVar(value="" if here else s["host"]), tk.StringVar(value=str(s["port"]))
        self.password = tk.StringVar(value=s["password"])

        def where(p):
            self.place = ttk.Combobox(p, values=[T(x) for x in PLACES], state="readonly", width=26)
            self.place.current(0 if here else 1)
            self.place.bind("<<ComboboxSelected>>", lambda e: self._place())
            return self.place
        row(self, "Where does OBS run?", where, HELP).pack(anchor="w", pady=(0, 10))
        self.line = ttk.Frame(self)
        self.line.pack(anchor="w", pady=(0, 10))
        self.address = row(self.line, "Address", lambda p: ttk.Entry(p, textvariable=self.host, width=20))
        self.port_row = row(self.line, "Port", lambda p: ttk.Entry(p, textvariable=self.port, width=7))
        self.port_row.pack(side="left")
        row(self, "Password", lambda p: ttk.Entry(p, textvariable=self.password, width=28, show="•")).pack(
            anchor="w", pady=(0, 12))
        self.button = ttk.Button(self, command=self.press)
        self.button.pack(anchor="w")
        self.dot = ttk.Label(self, text="●")
        self.dot.pack(side="left", pady=(8, 0), padx=(0, 6))
        self.words = ttk.Label(self, wraplength=300, justify="left")
        self.words.pack(side="left", pady=(8, 0))
        self._place()
        self.on = s["on"]
        self.show(last["state"] if self.on else "off")

    def _place(self):
        if self.place.current():
            self.address.pack(side="left", padx=(0, 14), before=self.port_row)
        else:
            self.address.pack_forget()

    def show(self, state, text=None):
        words, colour = SHOWN[state]
        words = T(words)
        if state == "ok":
            words += ", " + T("scenes: %d") % len(last["scenes"])
        colour = getattr(self.th, colour)
        self.dot.config(foreground=colour)
        self.words.config(text=text or words, foreground=self.th.text if state == "ok" else colour)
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
        self.changed()
        if self.on:
            self.check()
        else:
            self.turn += 1                       # an answer on its way does not count any more
            last["state"] = "off"
            self.show("off")

    def check(self):
        """Is it there? Called when the tab is opened, too."""
        if not self.on:
            return
        self.turn += 1
        turn = self.turn
        self.show("asking")
        ask(self, obs.load(), lambda: turn == self.turn and self.after_check())

    def after_check(self):
        if last["state"] == "password":          # to type another one
            self.on = False
        self.show(last["state"])


def note(parent, ui, text=None):
    """What to know about an action, and whether OBS is set up at all."""
    fr = ttk.Frame(parent)
    for t, colour in ((text, ui.th.muted), (None if obs.load()["on"] else T("Connect OBS under Plugins first."), ui.th.warn)):
        if t:
            ttk.Label(fr, text=t, foreground=colour, wraplength=330, justify="left").pack(anchor="w", pady=(0, 6))
    return fr


def scene_field(parent, ui, name, put):
    """The scenes OBS has right now; another name can be typed."""
    fr, scene, settings = ttk.Frame(parent), tk.StringVar(value=name), obs.load()
    fr.scene, fr.list = scene, ttk.Combobox(fr, textvariable=scene, values=last["scenes"], width=28)
    fr.list.pack(anchor="w", pady=(0, 8))
    scene.trace_add("write", lambda *_: put(scene.get().strip()))
    if settings["on"]:
        ask(fr.list, settings, lambda: fr.list.config(values=last["scenes"]))
    note(fr, ui).pack(anchor="w")
    return fr
