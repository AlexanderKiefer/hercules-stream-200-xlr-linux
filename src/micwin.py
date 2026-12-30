"""micwin.py — the window for the microphone (mic.py), opened from the config editor.

Every change is kept in mic.json and sent to the running software, which passes it to the device.
"""
import copy
import math
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from PIL import ImageTk

import audio
import livelink
import mic
import profiles
import xlr_source
from deviceview import Help, _Pen
from i18n import T
from themes import mix

FILTERS = ("Off", "High pass", "Low pass", "Peak", "Low shelf", "High shelf")
TYPES = "Dynamic", "Dynamic with pre-amp (48 V)", "Condenser (48 V)"
PARTS = {"gate": ("Noise gate", (("Threshold", "dB"), ("Attack", "ms"), ("Release", "ms")),
                  "Closes when it is quieter than the threshold. Keeps keyboard and fan noise out while you do not speak. "
                  "Set too high it cuts off your words."),
         "comp": ("Compressor", (("Threshold", "dB"), ("Ratio", ""), ("Attack", "ms"), ("Release", "ms"),
                                 ("Boost", "dB")),
                  "Makes loud words quieter and lifts the rest, so your voice stays even. A lot of it also lifts noise."),
         "limit": ("Limiter", (("Threshold", "dB"), ("Attack", "ms"), ("Release", "ms")),
                   "The voice never gets louder than the threshold, even when you shout.")}
HELP = ("Green: others hear this. Grey: nothing gets through, the noise gate is closed or the microphone is muted. "
        "Push the noise gate up until it stays grey while you type and turns green when you speak.")
CURVE_H, SIDE = 200, 8               # of the equalizer
SEND_MS = 300                                      # the device needs about a quarter of a second for one set
GOOD = -24, -6                                     # dB of the voice that suit most programs
BAR_DB = -85, -20                                  # bottom and top of the bars behind the curve
LOWEST = -80                                       # left end of the level
SILENT = 10 ** (-90 / 20)                          # below it the noise gate is closed: the device then sends (almost) zeros


def hertz(f):
    return "%.1f kHz" % (f / 1000) if f >= 1000 else "%d Hz" % round(f)


class Slider(tk.Canvas):
    """A slider in the look of the theme. change(value) is called while it is moved."""

    def __init__(self, parent, th, low, high, change, step=1, width=150):
        super().__init__(parent, width=width, height=22, background=th.panel, highlightthickness=0, borderwidth=0,
                         takefocus=1, cursor="hand2")
        self.th, self.low, self.high, self.change, self.step, self.w = th, low, high, change, step, width
        self.value, self.shown, self.on = low, None, True
        for event in ("<Button-1>", "<B1-Motion>"):
            self.bind(event, lambda e: (self.focus_set(), self.to(low + (high - low) * (e.x - 9) / (width - 18))))
        for keys, way in ((("<Left>", "<Down>", "<Button-5>"), -1), (("<Right>", "<Up>", "<Button-4>"), 1)):
            for k in keys:
                self.bind(k, lambda e, way=way: self.to(self.value + way * self.step))
        self.bind("<FocusIn>", lambda e: self.draw())
        self.bind("<FocusOut>", lambda e: self.draw())

    def enable(self, on):
        self.on = on
        self.config(cursor="hand2" if on else "", takefocus=int(on))
        self.draw()

    def to(self, v):
        if not self.on:
            return
        v = max(self.low, min(self.high, round(v / self.step) * self.step))
        if v != self.value:
            self.set(v)
            self.change(v)

    def set(self, v):
        self.value = v
        self.draw()

    def draw(self):
        th = self.th
        x = 9 + (self.w - 18) * (self.value - self.low) / (self.high - self.low)
        look = round(x), self.focus_displayof() is self, self.on
        if look == self.shown:
            return
        self.shown = look
        p = _Pen(th, (self.w, 22), th.panel)
        p.capsule((9, 11), (self.w - 9, 11), 4, th.line)
        if self.on:
            p.capsule((9, 11), (x, 11), 4, th.accent)
            p.disc(x, 11, 8, th.accent, th.text if look[1] else None, 2)
        self.image = ImageTk.PhotoImage(p.done(), master=self)
        self.delete("all")
        self.create_image(0, 0, image=self.image, anchor="nw")


class Level(threading.Thread):
    """Peak and tones of the microphone, read from its own input. Nothing in the window waits for it."""

    def __init__(self):
        super().__init__(daemon=True)
        self.peak, self.proc, self.end = 0.0, None, False
        self.bars = [-99.0] * mic.BARS             # dB
        self.data = self.sound = -9.0              # when something was read, and when it was more than silence

    def run(self):
        import array
        while not self.end:
            try:
                self.proc = subprocess.Popen(
                    ["parec", "--raw", "--format=float32le", "--rate=%d" % mic.RATE, "--channels=1", "--latency-msec=40",
                     "-d", xlr_source.SOURCE_NAME], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    env=audio.PACTL_ENV)
                last, turn = array.array("f", bytes(4 * mic.BLOCK)), 0
                while not self.end:
                    data = self.proc.stdout.read(7680)          # 40 ms
                    if len(data) < 7680:
                        break
                    new = array.array("f", data)
                    last, turn = last[len(new):] + new, turn + 1
                    top = max(map(abs, new))
                    self.peak, self.data = max(top, self.peak * .8), time.monotonic()
                    if top > SILENT:
                        self.sound = self.data
                    if turn % 2 == 0:
                        tones = mic.spectrum(last) if self.data - self.sound < .1 else [-99] * mic.BARS
                        self.bars = [max(n, b - 5, -99) for n, b in zip(tones, self.bars)]
                self.proc.kill()
                self.proc.wait()
            except OSError:
                pass
            self.peak, self.bars = 0.0, [-99.0] * mic.BARS
            time.sleep(1)                          # the device comes and goes

    def db(self):
        return 20 * math.log10(self.peak) if self.peak > 0 else -99

    def sent(self):
        """Does something get through? None = not known, the microphone is not there."""
        now = time.monotonic()
        return None if now - self.data > 1 else now - self.sound < .25

    def stop(self):
        self.end = True
        if self.proc:
            try:
                self.proc.kill()
            except OSError:
                pass


class MicWindow(tk.Toplevel):
    def __init__(self, root, th, tip):
        """tip(widget, text) puts a tooltip on a widget."""
        super().__init__(root, background=th.panel)
        self.withdraw()
        self.root, self.th, self.tip = root, th, tip
        self.title(T("Microphone"))
        self.transient(root)
        self.resizable(False, False)
        self.attributes("-topmost", bool(root.attributes("-topmost")))
        self.now, self.template, self.own = mic.load()
        self.link, self.level = livelink.Client(), Level()
        self.due, self.job, self.sent, self.chosen, self.grabbed = None, None, None, 0, None
        self.full = tk.BooleanVar(self, value=False)
        self.body = ttk.Frame(self, padding=16)
        self.body.pack()
        self._head()
        self._input()
        self.parts = ttk.Frame(self.body)
        self.parts.pack(fill="x", pady=(14, 0))
        self._parts()
        self._equalizer()
        foot = ttk.Frame(self.body)
        foot.pack(fill="x", pady=(14, 0))
        self.state = ttk.Label(foot, foreground=th.muted)
        self.state.pack(side="left")
        ttk.Button(foot, text=T("Close"), command=self.close).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self._show()
        self.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - self.winfo_reqwidth()) // 2
        self.geometry("+%d+%d" % (max(0, x), max(0, root.winfo_rooty() + 20)))
        self.deiconify()
        self.level.start()
        self._follow()

    # ---- the parts of the window

    def _box(self, parent, values, width, chosen):
        box = ttk.Combobox(parent, values=values, state="readonly", width=width)
        box.bind("<<ComboboxSelected>>", lambda e: (box.selection_clear(), chosen(box.current())))
        return box

    def _slider(self, parent, title, low, high, change, text, step=1, width=150, room=8):
        """Title, slider and value in one row. Returns (row, set)."""
        row = ttk.Frame(parent)
        ttk.Label(row, text=title).pack(side="left", padx=(0, 8))
        value = ttk.Label(row, width=room, anchor="e")
        value.pack(side="right")

        def moved(v):
            value.config(text=text(v))
            change(v)
        s = Slider(row, self.th, low, high, moved, step, width)
        s.pack(side="right")

        def put(v):
            s.set(v)
            value.config(text=text(v))
        row.slider = s
        return row, put

    def _head(self):
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(0, 14))
        ttk.Label(row, text=T("Template")).pack(side="left", padx=(0, 8))
        self.names = self._box(row, (), 24, self._pick)
        self.names.pack(side="left")
        self.back = ttk.Button(row, text=T("Undo changes"), command=lambda: self._pick(self.names.current()))
        self.back.pack(side="left", padx=(8, 0))
        ttk.Button(row, text=T("Save as…"), command=self.keep).pack(side="left", padx=(8, 0))
        self.drop = ttk.Button(row, text=T("Delete"), command=self.delete)
        ttk.Checkbutton(row, text=T("All values"), variable=self.full, command=self._parts).pack(side="right")

    def _input(self):
        row = ttk.Frame(self.body)
        row.pack(fill="x")
        ttk.Label(row, text=T("Type")).pack(side="left", padx=(0, 8))
        self.type = self._box(row, [T(n) for n in TYPES], 28, self._set_type)
        self.type.pack(side="left")
        self.tip(Help(row, self.th).at("left"), T(
            "Dynamic microphones need no 48 V. The Hercules pre-amp and condenser microphones do. Never switch it on for a ribbon microphone."))
        gain, self.put_gain = self._slider(row, T("Gain"), *mic.GAIN, self._set_gain, "%d dB".__mod__, width=180)
        gain.pack(side="right")
        self.hint = ttk.Label(self.body, foreground=self.th.warn)
        self.hint.pack(anchor="w", pady=(6, 8))
        row = ttk.Frame(self.body)
        row.pack(fill="x")
        ttk.Label(row, text=T("Level")).pack(side="left", padx=(0, 8))
        self.words = ttk.Label(row, width=14, anchor="e")
        self.words.pack(side="right")
        self.tip(Help(row, self.th).at("right"), T(HELP))
        self.sent_text = ttk.Label(row, width=16)
        self.sent_text.pack(side="right")
        self.sent_dot = ttk.Label(row, text="\u25cf")
        self.sent_dot.pack(side="right", padx=(10, 4))
        self.meter = tk.Canvas(row, height=12, background=self.th.field, highlightthickness=0, borderwidth=0)
        self.meter.pack(side="left", fill="x", expand=True)
        self.bar = self.meter.create_rectangle(0, 0, 0, 12, width=0)
        self.marks = [self.meter.create_line(0, 0, 0, 12, fill=self.th.muted) for _ in GOOD]

    def _parts(self):
        """Gate, compressor and limiter: one slider each, or all their values."""
        for w in self.parts.winfo_children():
            w.destroy()
        self.put = {}
        for n, (key, (name, values, text)) in enumerate(PARTS.items()):
            f = ttk.Frame(self.parts)
            f.grid(row=0, column=n, sticky="new", padx=(0 if not n else 24, 0))
            self.parts.columnconfigure(n, weight=1, uniform="part")
            row = ttk.Frame(f)
            row.pack(fill="x", pady=(0, 6))
            ttk.Label(row, text=T(name), font=self.th.font(10, "bold")).pack(side="left")
            self.tip(Help(row, self.th).at("left"), T(text))
            percent = ttk.Label(row, foreground=self.th.muted)
            percent.pack(side="right")
            puts = [lambda v, p=percent, k=key: p.config(text="%d %%" % mic.strength(k, v))]
            if self.full.get():
                for i, ((title, unit), (low, high)) in enumerate(zip(values, mic.RANGES[key])):
                    row, put = self._slider(f, T(title), low, high, lambda v, k=key, i=i: self._set_value(k, i, v),
                                            lambda v, u=unit: ("%d " % v + u).strip(), width=92, room=7)
                    row.pack(fill="x", pady=1)
                    puts.append(lambda v, put=put, i=i: put(v[i]))
            else:
                s = Slider(f, self.th, 0, 100, lambda v, k=key: self._set_strength(k, v), width=210)
                s.pack(fill="x")
                puts.append(lambda v, s=s, k=key: s.set(mic.strength(k, v)))
            self.put[key] = puts
        self._show_parts()

    def _equalizer(self):
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(16, 6))
        ttk.Label(row, text=T("Equalizer"), font=self.th.font(10, "bold")).pack(side="left")
        self.tip(Help(row, self.th).at("left"), T(
            "Double-click into the free space for a new point, double-click on a point to remove it. Drag the points to change the sound. "
            "The bars show which tones arrive right now."))
        self.count = ttk.Label(row, foreground=self.th.muted)
        self.count.pack(side="right")
        self.ground_of = None                      # width the background was drawn for
        self.wide = 700                            # until the window knows its own width
        self.plot = tk.Canvas(self.body, width=self.wide, height=CURVE_H, highlightthickness=0, borderwidth=0,
                              background=self.th.panel)
        self.plot.pack(fill="x")
        self.plot.bind("<Configure>", self._wider)
        self.plot.bind("<Button-1>", self._press)
        self.plot.bind("<B1-Motion>", self._move)
        self.plot.bind("<ButtonRelease-1>", lambda e: setattr(self, "grabbed", None))
        self.plot.bind("<Double-Button-1>", self._double)
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(8, 0))
        self.filter = self._box(row, [T(n) for n in FILTERS], 12, lambda i: self._set_point(0, i))
        self.filter.pack(side="left")
        self.put_point, self.point_sliders = [], []
        for title, low, high, step, text, to in (
                (T("Frequency"), 0, 1000, 5, lambda v: hertz(20 * 1000 ** (v / 1000)), lambda v: 20 * 1000 ** (v / 1000)),
                ("Q", -100, 100, 2, lambda v: "%.1f" % 10 ** (v / 100), lambda v: 10 ** (v / 100)),
                (T("Boost"), -15, 15, .5, "%.1f dB".__mod__, float)):
            n = len(self.put_point) + 1
            r, put = self._slider(row, title, low, high, lambda v, n=n, to=to: self._set_point(n, to(v)), text, step,
                                  90, 8 if n != 2 else 4)
            r.pack(side="left", padx=(16, 0))
            self.put_point.append(put)
            self.point_sliders.append(r.slider)

    def _wider(self, e):
        if e.width != self.wide:
            self.wide = e.width
            self._show_points(sliders=False)

    # ---- changes

    def _changed(self):
        """Keep it and tell the device, at most every SEND_MS."""
        self._templates()
        if self.job is None:
            wait = 0 if self.sent is None else max(0, SEND_MS - round(1000 * (time.monotonic() - self.sent)))
            self.job = self.after(wait, self._send)

    def _send(self):
        self.job, self.sent = None, time.monotonic()
        try:
            mic.save(self.now, self.template, self.own)
        except OSError as e:
            self.state.config(text=str(e))
        self.link.poll()                           # connects
        self.link.send("mic", self.now)

    def _set_type(self, i):
        self.now["type"] = i
        self._show_hint()
        self._changed()

    def _set_gain(self, v):
        self.now["gain"] = v
        self._changed()

    def _set_strength(self, key, v):
        mic.set_strength(key, self.now[key], v)
        self._show_parts()
        self._changed()

    def _set_value(self, key, i, v):
        self.now[key][i] = v
        self._show_parts()
        self._changed()

    def _set_point(self, i, v):
        if self.now["eq"]:
            self.now["eq"][self.chosen][i] = v
            self._show_points(sliders=i == 0)
            self._changed()

    # ---- templates

    def _all(self):
        return {**mic.TEMPLATES, **self.own}

    def _pick(self, i):
        self.template = list(self._all())[i]
        self.now.update(copy.deepcopy(self._all()[self.template]))
        self.chosen = 0
        self._show()
        self._changed()

    def keep(self):
        """Save the values as an own template."""
        name = simpledialog.askstring(T("Save as…"), T("Name of your template:"), parent=self,
                                      initialvalue=self.template if self.template in self.own else "")
        if name is None:
            return
        name = name.strip()
        if not profiles.valid(name):
            messagebox.showerror(T("Save as…"), T("Use 1 to 30 letters, digits, spaces, - or _."), parent=self)
        elif name.lower() in [w.lower() for n in mic.TEMPLATES for w in (n, T(n))]:
            messagebox.showerror(T("Save as…"), T("This name belongs to a template that cannot be changed."), parent=self)
        elif name not in self.own or messagebox.askyesno(T("Save as…"), T("Replace '%s'?") % name, parent=self):
            self.own[name] = mic.clean(self.now, mic.SOUND)
            self.template = name
            self._templates()
            self._send()

    def delete(self):
        if self.template in self.own and messagebox.askyesno(T("Delete"), T("Delete '%s'? 'Standard' is used then.")
                                                             % self.template, parent=self):
            del self.own[self.template]
            self._pick(0)                          # Standard, as the list then says

    def _templates(self):
        """The list of templates, and whether something was changed."""
        names = list(self._all())
        self.names.config(values=[n if n in self.own else T(n) for n in names])
        self.names.current(names.index(self.template))
        want = mic.clean(self._all()[self.template], mic.SOUND)
        self.back.state(["disabled" if mic.clean(self.now, mic.SOUND) == want else "!disabled"])
        if self.template in self.own:
            self.drop.pack(side="left", padx=(8, 0))
        else:
            self.drop.pack_forget()

    # ---- what is shown

    def _show(self):
        self._templates()
        self.type.current(self.now["type"])
        self.put_gain(self.now["gain"])
        self._show_hint()
        self._show_parts()
        self._show_points()

    def _show_hint(self):
        self.hint.config(text=T("The 48 V button on the back of the device must be pressed in, too.") if self.now["type"]
                         else T("48 V is off: the pre-amp and condenser microphones stay silent."))

    def _show_parts(self):
        for key, puts in self.put.items():
            for put in puts:
                put(self.now[key])

    def _x(self, f):
        return SIDE + (self.wide - 2 * SIDE) * math.log(f / 20) / math.log(1000)

    @staticmethod
    def _y(db):
        return CURVE_H / 2 - db * (CURVE_H / 2 - SIDE) / 16

    def _at(self, x, y):
        """Frequency and dB at a place of the picture."""
        f = 20 * 1000 ** ((x - SIDE) / (self.wide - 2 * SIDE))
        db = (CURVE_H / 2 - y) * 16 / (CURVE_H / 2 - SIDE)
        return max(20, min(20000, f)), max(-15, min(15, round(db, 1)))

    def _place(self, point):
        """High and low pass have no boost, they sit on the middle line."""
        return self._x(point[1]), self._y(point[3] if point[0] >= mic.PEAK else 0)

    def _show_points(self, sliders=True):
        th, points = self.th, self.now["eq"]
        ground, grid = mix(th.panel, "#000000", .25) if not self._light() else th.field, mix(th.panel, th.text, .16)
        if self.ground_of != self.wide:
            self.ground_of = self.wide
            p = _Pen(th, (self.wide, CURVE_H), th.panel)
            p.box((0, 0, self.wide, CURVE_H), 8, ground)
            for db in (-10, 0, 10):
                p.line([(SIDE, self._y(db)), (self.wide - SIDE, self._y(db))], grid, 1)
            for f in (100, 1000, 10000):
                p.line([(self._x(f), 2), (self._x(f), CURVE_H - 2)], grid, 1)
            self.ground = ImageTk.PhotoImage(p.done(), master=self)
        xs = range(SIDE, self.wide - SIDE + 1, 4)
        line = mic.curve(points, [self._at(x, 0)[0] for x in xs])
        line = [(x, self._y(max(-16, min(16, db)))) for x, db in zip(xs, line)]
        # curve and points are a picture of their own with an alpha channel, the bars are behind it
        p, alpha = _Pen(th, (self.wide, CURVE_H), th.accent), _Pen(th, (self.wide, CURVE_H), "#000000")
        alpha.line(line, "#ffffff", 2.5)
        for i, point in enumerate(points):
            x, y = self._place(point)
            p.disc(x, y, 8, th.text if i == self.chosen else th.field, th.accent, 2)
            alpha.disc(x, y, 8, "#ffffff")
        top = p.done()
        top.putalpha(alpha.done().convert("L"))
        self.image = ImageTk.PhotoImage(top, master=self)
        self.plot.delete("all")
        self.plot.create_image(0, 0, image=self.ground, anchor="nw")
        self.bars = [self.plot.create_rectangle(0, 0, 0, 0, width=0, state="hidden", fill=mix(ground, th.ok, .45))
                     for _ in range(mic.BARS)]
        self._show_bars()
        self.plot.create_image(0, 0, image=self.image, anchor="nw")
        for db in (-10, 0, 10):
            self.plot.create_text(SIDE, self._y(db) - 8, text="%+d dB" % db if db else "0 dB", anchor="w", fill=th.muted,
                                  font=th.font(8))
        for f, t in ((100, "100 Hz"), (1000, "1 kHz"), (10000, "10 kHz")):
            self.plot.create_text(self._x(f) + 4, CURVE_H - 10, text=t, anchor="w", fill=th.muted, font=th.font(8))
        self.count.config(text=T("%d of %d points") % (len(points), mic.BANDS))
        self.filter.state(["!disabled" if points else "disabled"])
        for n, s in enumerate(self.point_sliders):   # high and low pass have no boost
            s.enable(bool(points) and (n < 2 or points[self.chosen][0] >= mic.PEAK))
        if points and sliders:
            kind, f, q, boost = points[self.chosen]
            self.filter.current(kind)
            for put, v in zip(self.put_point, (1000 * math.log(f / 20) / math.log(1000), 100 * math.log10(q), boost)):
                put(v)

    def _show_bars(self):
        """The tones that arrive right now."""
        wide, (low, high) = (self.wide - 2 * SIDE) / mic.BARS, BAR_DB
        for i, (bar, db) in enumerate(zip(self.bars, self.level.bars)):
            tall = round((CURVE_H - SIDE) * min(1, (db - low) / (high - low)))
            if tall > 0:
                self.plot.coords(bar, round(SIDE + i * wide) + 1, CURVE_H - 2 - tall, round(SIDE + (i + 1) * wide) - 1,
                                 CURVE_H - 2)
            self.plot.itemconfig(bar, state="normal" if tall > 0 else "hidden")

    def _light(self):
        from themes import light
        return light(self.th.panel)

    # ---- the mouse on the curve

    def _hit(self, e):
        near = [(math.hypot(e.x - x, e.y - y), i) for i, (x, y) in enumerate(map(self._place, self.now["eq"]))]
        return min(near)[1] if near and min(near)[0] < 14 else None

    def _press(self, e):
        self.grabbed = self._hit(e)
        if self.grabbed is not None:
            self.chosen = self.grabbed
            self._show_points()

    def _move(self, e):
        if self.grabbed is None:
            return
        point = self.now["eq"][self.grabbed]
        point[1], db = self._at(e.x, e.y)
        if point[0] >= mic.PEAK:
            point[3] = db
        self._show_points()
        self._changed()

    def _double(self, e):
        points, i, self.grabbed = self.now["eq"], self._hit(e), None
        if i is not None:
            del points[i]                          # the ones behind it move up, as in the Windows software
            self.chosen = max(0, min(self.chosen, len(points) - 1))
        elif len(points) < mic.BANDS:
            f, db = self._at(e.x, e.y)
            points.append([mic.PEAK, f, 1, db])
            self.chosen = len(points) - 1
        else:
            return
        self._show_points()
        self._changed()

    # ---- level and connection

    def _follow(self):
        self.timer = self.after(60, self._follow)
        self.link.poll()
        db, w = self.level.db(), self.meter.winfo_width()
        at = [w * (1 - v / LOWEST) for v in (max(LOWEST, min(0, db)), *GOOD)]
        if db < -50:
            text, colour = T("quiet"), self.th.muted
        elif db < GOOD[0]:
            text, colour = T("low"), self.th.warn
        elif db <= GOOD[1]:
            text, colour = T("good"), self.th.ok
        else:
            text, colour = T("too loud"), self.th.bad
        self.meter.coords(self.bar, 0, 0, at[0], 12)
        self.meter.itemconfig(self.bar, fill=colour)
        for m, x in zip(self.marks, at[1:]):
            self.meter.coords(m, x, 0, x, 12)
        self._show_bars()
        self.words.config(text=text)
        sent = self.level.sent()
        self.sent_dot.config(foreground=self.th.ok if sent else self.th.line)
        self.sent_text.config(text="" if sent is None else T("is sent") if sent else T("nothing is sent"))
        self.state.config(text=T("Changes work at once and are kept.") if self.link.connected else
                          T("Hercules not connected. Changes are used when it is."))

    def close(self):
        if self.job:
            self.after_cancel(self.job)
            self._send()
        self.destroy()

    def destroy(self):                             # also when the editor builds its window again
        if getattr(self, "timer", None):
            self.after_cancel(self.timer)
            self.timer = None
        self.level.stop()
        self.link.close()
        super().destroy()
