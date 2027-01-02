#!/usr/bin/env python3
"""Tkinter config editor — PROTOTYPE / look-and-feel pass.

Standalone GUI for editing config.toml: per-page lanes (match / icon / label / VU
colour) and action buttons, plus the [ui] display knobs, with a LIVE 480x272 panel
preview on the right. The preview reuses the daemon's own render path — real icon &
label bitmaps (render.Renderer) and the real named-colour palette
(render.parse_color) — so icons/labels/colours match the device exactly.

Caveat: there are NO host-side screen-position constants (the firmware hardcodes where
each element lands on the 480x272 panel), so the *arrangement* below is an approximation
of the device layout, not pixel-exact. Icons, labels and colours are exact. Level bars are
drawn at sample levels.

Run:  .venv/bin/python src/configui.py [--config PATH]
This prototype does not touch the running daemon — it only reads/writes the TOML.
Saving rewrites the file from values (drops comments). Profiles: see profiles.py.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser, simpledialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import tomllib as _toml
except ImportError:                                        # <3.11 source installs
    try:
        import tomli as _toml
    except ImportError:                                    # pragma: no cover
        _toml = None

from PIL import Image, ImageDraw, ImageTk                  # noqa: E402
import actions                                              # noqa: E402
import backup                                               # noqa: E402
import choices                                              # noqa: E402
import daemonctl                                            # noqa: E402
import updates
import i18n                                                 # noqa: E402
from i18n import T                                          # noqa: E402
from render import Renderer, parse_rgb                       # noqa: E402
import panel                                                # noqa: E402
import themes                                               # noqa: E402
import compact                                              # noqa: E402
import monitors                                             # noqa: E402
import deviceview                                          # noqa: E402
import discord                                             # noqa: E402
import discordwin                                          # noqa: E402
import twitch                                              # noqa: E402
import twitchwin                                           # noqa: E402
import obs                                                 # noqa: E402
import obswin                                              # noqa: E402
from deviceview import DeviceView, Dropdown, Help, Picker, Tiles                   # noqa: E402
import profiles                                             # noqa: E402
from firstrun import TEMPLATE                               # noqa: E402
from paths import ROOT                                      # noqa: E402
from paths import config_path, default_config                               # noqa: E402

PANEL_W, PANEL_H = 480, 272
DRAW = 4                                                   # drawn larger, then reduced smoothly
COLW = PANEL_W // 4
PROJECT_URL = "https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux"
FORM = PROJECT_URL + "/issues/new?template=%s.yml"
ORIGINAL_URL = "https://github.com/cont1nuity/hercules-stream-linux"

COLOR_NAMES = ["red", "orange", "amber", "yellow", "lime", "green", "teal", "cyan",
               "blue", "purple", "violet", "magenta", "pink", "discord", "white", "grey"]
SPECIAL_MATCHES = ["hw:mic", "hw:system", "hw:chat", "hw:game", "hw:music", "hw:aux", "hw:linein", "hw:optical",
                   "default", "master", "mic", "browser", "game"]
ACTION_SCHEMES = choices.SCHEMES

# The 200 XLR's MAIN area (4 dials + 4 action buttons) is configured per page in the page tabs,
# like the panel shows them. Only the RIGHT-SIDE additions are configured here: 5 buttons + the
# headphone dial. They are fixed, labelled controls, so the editor shows them by name and you set
# only what each DOES (a button -> an action, the headset -> an audio lane). The telemetry
# byte/bit/offset is a hardware fact baked into src/stream200.py (BUTTON_BITS/DIAL_FIELDS), never
# edited here. (Layout confirmed by the maintainer, 2026-06-18. The buttons + headphone ring have
# status LEDs; driving those is future work — the op-0x08 LED output format is still undecoded.)
S200_BUTTONS = [("mute", "Speaker"), ("link", "Link"), ("page", "Next page"),
                ("creator", "Creator / Audience")]
S200_DIALS = [("headset", "Headset")]
# preview: sample (level, volume) per knob
DEMO = [(0.55, 0.80), (0.70, 1.00), (0.35, 0.60), (0.45, 0.75)]

MATCH_TIP = ("Which audio this encoder controls: an app-name substring "
             "(case-insensitive), or a special token — default / master (the output sink), "
             "mic (the input source), browser, game — or a|b for alternatives.")
PICTURE_TIP = ("Background picture: 480 x 272 pixels fits exactly. Other sizes are scaled to fill "
               "the display and cut at the edges. PNG, JPG, WebP, BMP or GIF (no animation). "
               "It is shown with 256 colours, so soft gradients can show steps. Dark, calm "
               "pictures keep names and icons readable; the buttons cover the bottom.")
BRIGHTNESS_TIP = "Brightness is set with the button on the back of the device."
MODIFIERS = {29: "Ctrl", 97: "Ctrl", 42: "Shift", 54: "Shift", 56: "Alt", 100: "AltGr", 125: "Super", 126: "Super"}
SIDE_W = 340                                               # width of the settings beside the device
DRAG_TIP = ("Drag it in the picture onto another one to swap them, with Ctrl to copy it. The fields here can be "
            "dragged onto the picture too.")
SOURCE_TIP = ("What the knob controls. The tracks from XLR to Optical are mixed inside the device, with their own "
              "level for you (creator) and for your stream (audience). A program is controlled on the PC.")
ACTION_TIP = "What a press does. Name and icon follow your choice until you set your own."
ICON_TIP = ("Shown with 32 x 32 pixels. Your own picture is best a square PNG with a transparent background. JPG, BMP, "
            "GIF (no animation) and SVG work too. Large pictures are made smaller, small ones stay small.")
THEME_TIP = ("The look of this window. The display gets the matching background, unless it shows your own picture "
             "or colour.")
SIDE_TIP = ("mute:all switches every track in the device. The link and creator/audience buttons also keep "
            "their built-in function.")


# ---------------------------------------------------------------- small widgets


def guide_url():
    return PROJECT_URL + "/blob/master/docs/" + T("GUIDE.md")


class Tooltip:
    """Hover tooltip — pure Tk, no dependency."""

    def __init__(self, widget, text, delay=450, pointer=False):
        """pointer = below the mouse pointer instead of below the widget"""
        self.w, self.text, self.delay, self.pointer = widget, text, delay, pointer
        self.tip = self.after_id = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _=None):
        self._cancel()
        self.after_id = self.w.after(self.delay, self._show)

    def _show(self):
        if self.tip or not self.text:
            return
        x, top, y = (self.w.winfo_rootx() + 18, self.w.winfo_rooty(),
                     self.w.winfo_rooty() + self.w.winfo_height() + 4)
        if self.pointer:
            x, top = self.w.winfo_pointerxy()
            x, y = x + 4, top + 22                  # free of the arrow
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry("+%d+%d" % (x, y))
        tk.Label(self.tip, text=self.text, justify="left", background="#ffffe0", foreground="#000000",
                 relief="solid", borderwidth=1, wraplength=320, padx=6, pady=4,
                 font=("TkDefaultFont", 9)).pack()
        self.tip.update_idletasks()              # stay on the screen
        x = min(x, self.w.winfo_screenwidth() - self.tip.winfo_reqwidth() - 8)
        if y + self.tip.winfo_reqheight() > self.w.winfo_screenheight() - 8:
            y = top - self.tip.winfo_reqheight() - 4
        self.tip.wm_geometry("+%d+%d" % (x, y))

    def _leave(self, _=None):
        self._cancel()
        if self.tip:
            self.tip.destroy()
            self.tip = None

    def _cancel(self):
        if self.after_id:
            self.w.after_cancel(self.after_id)
            self.after_id = None


def tip(widget, text):
    if text:
        Tooltip(widget, text, 80 if isinstance(widget, Help) else 450)


# ---------------------------------------------------------------- discovery


def scan_icons():
    out, seen = [], set()
    try:
        for f in sorted(os.listdir(os.path.join(ROOT, "icons"))):
            stem, ext = os.path.splitext(f)
            if ext.lower() in (".svg", ".png", ".jpg", ".jpeg", ".gif", ".bmp") and stem not in seen:
                seen.add(stem)
                out.append(stem)
    except Exception:
        pass
    return out


def match_candidates():
    vals = list(SPECIAL_MATCHES)
    low = {v for v in vals}
    try:
        import audio
        for si in audio.sink_inputs():
            for k in ("app", "binary"):
                v = (si.get(k) or "").strip()
                if v and v.lower() not in low:
                    low.add(v.lower())
                    vals.append(v)
    except Exception:
        pass
    return vals


# ---------------------------------------------------------------- render helpers


def rgb_of(spec):
    try:
        return parse_rgb(spec)
    except Exception:
        return parse_rgb("grey")


def hex_of(spec):
    return "#%02x%02x%02x" % rgb_of(spec)


def lerp_stops(stops, t):
    if t <= 0 or len(stops) == 1:
        return stops[0]
    if t >= 1:
        return stops[-1]
    seg = t * (len(stops) - 1)
    i = int(seg)
    f = seg - i
    a, b = stops[i], stops[min(i + 1, len(stops) - 1)]
    return tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))


def spec_from_text(text):
    """What is in the field -> a colour or [first, last]. A list is one already."""
    if isinstance(text, list):
        return text or "grey"
    parts = [p.strip() for p in str(text).split(",") if p.strip()]
    if len(parts) <= 1:
        return parts[0] if parts else "grey"
    return parts


def text_from_spec(spec):
    return ", ".join(spec) if isinstance(spec, list) else str(spec or "")


def is_noop(action):
    return (action or "").strip().lower() in ("", "none")


def parse_action(s):
    """'scheme:arg' / 'none' / '' -> (scheme, arg)."""
    s = (s or "").strip()
    if ":" in s:
        sch, arg = s.split(":", 1)
        sch = sch.strip().lower()
        if sch in ACTION_SCHEMES:
            return sch, arg.strip()
    return "none", ""


def compose_action(scheme, arg):
    scheme = (scheme or "none").strip().lower()
    arg = (arg or "").strip()
    if scheme in ("", "none") or not arg:     # incomplete ≡ none
        return "none"
    return "%s:%s" % (scheme, arg)


# ---------------------------------------------------------------- TOML writer


def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, str):
        return '"%s"' % v.replace("\\", "\\\\").replace('"', '\\"')
    if isinstance(v, list):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    raise TypeError("unserialisable: %r" % (v,))


def _is_aot(v):
    return isinstance(v, list) and bool(v) and isinstance(v[0], dict)


def _scalar_items(d):
    """(key, value) pairs that are scalars or scalar-lists — not nested tables/array-of-tables."""
    return [(k, v) for k, v in d.items() if not isinstance(v, dict) and not _is_aot(v)]


def _aot_items(d):
    """(key, value) pairs whose value is an array-of-tables (e.g. stream200 -> buttons/dials)."""
    return [(k, v) for k, v in d.items() if _is_aot(v)]


def _emit_aot_item(name, item):
    """A single [[name]] block (scalar keys only)."""
    return ["", "[[%s]]" % name] + ["%s = %s" % (k, _fmt(v)) for k, v in _scalar_items(item)]


def toml_dump(d):
    """Serialise the whole dict from scratch (drops comments). Used for a brand-new file,
    and as the guaranteed value-correct fallback when a comment-preserving merge can't be
    verified. Handles nested array-of-tables, e.g. [stream200] with [[stream200.buttons]]."""
    lines = ["%s = %s" % (k, _fmt(v)) for k, v in _scalar_items(d)]
    for k, v in d.items():
        if isinstance(v, dict):
            lines += _emit_table(k, v)
        elif _is_aot(v):
            for item in v:
                lines += _emit_aot_item(k, item)
    return "\n".join(lines).lstrip("\n") + "\n"


def _emit_table(name, d, aot=False):
    """A [name] table (scalar keys) followed by its nested [[name.key]] AOT blocks. aot=True
    emits a single [[name]] item instead (the pages-append path)."""
    if aot:
        return _emit_aot_item(name, d)
    out = ["", "[%s]" % name] + ["%s = %s" % (k, _fmt(v)) for k, v in _scalar_items(d)]
    for k, v in _aot_items(d):
        for item in v:
            out += _emit_aot_item("%s.%s" % (name, k), item)
    for k, v in d.items():                   # nested tables, e.g. [stream200.routes]
        if isinstance(v, dict):
            out += _emit_table("%s.%s" % (name, k), v)
    return out


# ---------------------------------------------------------------- config load


def load_cfg(path):
    with open(path, "rb") as f:
        return _toml.load(f)


def L4(seq, fill=""):
    seq = list(seq or [])
    return (seq + [fill] * 4)[:4]


def blank_page(n):
    return {"name": "Page %d" % n,
            "lanes": ["", "", "", ""], "buttons": ["none"] * 4,
            "icons": ["", "", "", ""], "labels": ["", "", "", ""],
            "colors": ["grey"] * 4,
            "button_icons": [""] * 4, "button_labels": [""] * 4}


# ---------------------------------------------------------------- the app


def app_icon(size):
    """icons/hercules.svg on a dark tile, drawn at any size (the AppImage only has it in 32 px)."""
    from PIL import Image, ImageDraw
    n = size * 4
    k = n / 32                                   # the drawing is 24 units wide, plus a margin of 4
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=6 * k, fill="#1d2230")
    for x0, y0, x1, y1 in ((9.2, 3, 9.2, 10), (14.8, 3, 14.8, 10), (9.2, 6.5, 14.8, 6.5)):
        d.rounded_rectangle(((x0 + 2.9) * k, (y0 + 2.9) * k, (x1 + 5.1) * k, (y1 + 5.1) * k),
                            radius=1.1 * k, fill="#ffffff")
    for x in (3, 8.5, 14):
        d.polygon([((x + 4) * k, 24.5 * k), ((x + 11) * k, 24.5 * k), ((x + 7.5) * k, 17 * k)],
                  fill="#ffffff")
    return im.resize((size, size), Image.LANCZOS)


class ConfigUI:
    def __init__(self, root, cfg, path):
        self.root = root
        self.cfg = cfg
        self.path = path
        self.cfg.setdefault("ui", {})
        self.cfg.setdefault("pages", [])
        self._rend = None
        self._icons = {}                         # name -> drawn icon
        self._pending = None
        self._live_job = None
        self.lock = getattr(self, "lock", None)   # see daemonctl.only_window(); kept when built again
        self._program, self._stay = os.readlink("/proc/self/exe"), None
        self.last_page = 0                       # the page the preview tracks (sticky on Display)
        self._turn = None                        # a page was chosen, the device does not know yet
        self._dev_page = self._state_page = None         # the page the device shows, see _follow_page
        self._typed = self._turned = 0           # when a key was pressed here, when a page was chosen here
        if not hasattr(self, "_watch"):          # once, not for every theme; for "all", as the window has its own
            self._watch, self._held = None, 0            # livelink.Client; since when is the mouse button down?
            root.bind_all("<Key>", lambda e: setattr(self, "_typed", time.monotonic()), add="+")
            root.bind_all("<Button-1>", lambda e: setattr(self, "_held", time.monotonic()), add="+")
            root.bind_all("<ButtonRelease-1>", lambda e: setattr(self, "_held", 0), add="+")
        self.icon_values = scan_icons()
        self.match_values = match_candidates()

        root.title("Hercules Stream 200 XLR")
        try:
            from PIL import ImageTk
            self._app_icons = [ImageTk.PhotoImage(app_icon(n)) for n in (64, 32, 16)]
            root.iconphoto(True, *self._app_icons)
        except Exception:                        # a missing picture must not keep the editor closed
            self._app_icons = []
        self.th = themes.use(root)
        self.link = getattr(self, "link", None)          # livelink.Client while the window is locked
        self._live_key = None
        self._raised = time.monotonic() + 1
        self.place = getattr(self, "place", ("knob", 0))         # the control chosen on the device
        import firstrun
        self.welcome_var = tk.BooleanVar(value=firstrun.welcome_on())
        try:
            import tray
        except ImportError:                      # run from source without dbus-next
            tray = None
        self._updates_on = bool(tray and tray.read_check_updates(path))         # as in the file
        self.tray, self.login_var = tray, tk.BooleanVar(value=bool(tray and tray.autostart_enabled()))
        if not hasattr(self, "front_var"):       # one for all themes
            self.front_var = tk.BooleanVar(value=os.path.exists(front_marker()))
        self.page_vars = []
        main = ttk.Frame(root, padding=14)
        main.pack(fill="both", expand=True)
        root.geometry("")
        self._layout_device(main)

        self.nb.bind("<<NotebookTabChanged>>", self._on_tab)   # bind AFTER build
        self.nb.select(0)
        self._show_place()
        self._mark_nav()
        self.refresh_preview()
        self._loaded()
        self._sent = getattr(self, "_sent", None) or self._clean     # what the device shows
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.update_idletasks()
        root.minsize(1, 1)                       # that of the theme before would keep the window larger
        root.geometry("%dx%d" % (root.winfo_reqwidth(), root.winfo_reqheight()))     # one size, whatever is shown
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())      # nothing scrolls

    # ------------------------------------------------------------ the layout

    def _layout_device(self, main):
        """The device as a picture; a click on a control shows its settings beside it."""
        self.main, self.top = main, ttk.Frame(main)
        top = self.top
        top.pack(fill="x", pady=(0, 10))
        self._build_profile_bar(top)

        left = ttk.Frame(main)
        left.pack(side="left", fill="y")
        right = ttk.Frame(main, padding=(16, 0, 0, 0))
        right.pack(side="left", fill="both", expand=True)

        self.canvas = DeviceView(left, self.th, self.choose_place, self.show_page, self.add_page, self.page_menu,
                                 self.drop_place)
        self.canvas.pack()
        self.canvas.toggle, self.canvas.rename = self.toggle_lock, self.rename_page
        self.report_window = None
        self.view = self.canvas                  # in the streamer mode perhaps a compact.CompactView
        self.streamer = load_streamer()
        self.canvas.pin, self.canvas.pinned = self.toggle_pin, self.streamer["pin"]
        self.right, self.footer = right, ttk.Frame(left)
        self.footer.pack(fill="x")
        self._build_footer(self.footer)

        nav = self.nav_row = ttk.Frame(main)     # not in `right`, so that it can stay above the microphone
        nav.pack(in_=right, fill="x", pady=(0, 10))
        self.mic_page = None
        self.nav = [ttk.Button(nav, text=T(t), command=c if t == "Microphone" else lambda c=c: (self.close_mic(), c()))
                    for t, c in
                    (("Device", lambda: self.choose_place(self.place)),
                     ("Display", lambda: self.nb.select(len(self.page_vars))),
                     ("Microphone", self.open_mic),
                     ("Plugins", lambda: self.nb.select(len(self.page_vars) + 3)),
                     ("Settings", lambda: self.nb.select(len(self.page_vars) + 2)))]
        for b in self.nav:
            b.pack(side="left", padx=(0, 8))
        self._build_device_state(top, right)
        self.nb = ttk.Notebook(right, style="Bare.TNotebook")
        self.nb.pack(fill="both", expand=True)
        self._build_tabs()

    # ------------------------------------------------------------ locked: the picture is the device

    def toggle_lock(self):
        """Only the picture stays, and clicks operate the device. The second time everything is back."""
        if self.link:
            self.root.after_cancel(self._link_job)
            self.link.close()
            self.link = self.canvas.locked = self._dev_page = None
            self._no_compact()
            self.canvas.release()
            self.canvas.say(None)
            self.main.configure(padding=14)
            self.canvas.master.pack_forget()
            self.top.pack(fill="x", pady=(0, 10))
            self.canvas.master.pack(side="left", fill="y")
            self.right.pack(side="left", fill="both", expand=True)
            self.footer.pack(fill="x")
            size = self._full
        else:
            if self._live_job:                   # the device uses what the picture shows
                self.root.after_cancel(self._live_job)
                self._live_push()
            import livelink
            if self._watch:                      # the link with the levels tells the page, too
                self._watch.close()
            self._watch = self._dev_page = None
            self._full = tuple(max(v) for v in ((self.root.winfo_width(), self.root.winfo_reqwidth()),
                                                (self.root.winfo_height(), self.root.winfo_reqheight())))
            self.link = livelink.Client()
            self._live_state, self._live_key, self._asked, self._told = None, None, 0, None
            for w in (self.top, self.right, self.footer):
                w.pack_forget()
            self.main.configure(padding=0)
            self._streamer_view()
        if self.link:
            self._follow_device()
        else:
            self._resize(size)
        self.refresh_preview()
        mark(locked_marker(), self.link)         # the next start opens the window the same way

    def _resize(self, size):
        """And never beyond the edge of the monitor: the padlock has to stay in reach."""
        root, place = self.root, ""
        if root.winfo_viewable() and tuple(size) != (root.winfo_width(), root.winfo_height()):
            x, y, top = root.winfo_rootx(), root.winfo_rooty(), root.winfo_rooty() - root.winfo_y()
            to = monitors.inside(monitors.around(root), x, y, *size, top)
            if to != (x, y):
                place = "+%d+%d" % (to[0] - (x - root.winfo_x()), to[1] - top)
        root.minsize(1, 1)
        root.geometry("%dx%d%s" % (*size, place))
        root.minsize(*size)

    def _locked_menu(self, e):
        """The right button of the mouse, anywhere on the picture: another way out."""
        if self.link:
            self._menu(e.x_root, e.y_root, [(T("Back to the settings"), self.toggle_lock),
                                            (T("Other view: large, lying, upright"), self.next_form)])

    def _no_compact(self):
        """The large picture again."""
        if self.view is not self.canvas:
            self.hint.text = ""
            self.hint._leave()
            self.view.destroy()
            self.view = self.canvas
            self.canvas.pack()

    def _streamer_view(self):
        """The streamer mode in the chosen form."""
        self._no_compact()
        if self.streamer["form"] != "large":
            self.canvas.pack_forget()
            self.view = view = compact.CompactView(self.canvas.master, self.th, self.rend.icon_rgba,
                                                   self.streamer["form"] == "upright", self.th.background and
                                                   panel.background_image(self.rend, self.th.background))
            view.toggle, self.hint = self.toggle_lock, Tooltip(view, "", 900, pointer=True)
            view.hint = self._hint
            view.pack()
        self.view.bind("<Button-3>", self._locked_menu)
        self.view.form, self.view.locked = self.next_form, self.view.wrap(self._operate)
        self._live_key = None
        if self.view is self.canvas:
            self._resize((deviceview.W, deviceview.H))

    def _hint(self, text):
        """The bar has no texts: they appear when the pointer rests on something."""
        self.hint.text = text
        self.hint._leave()
        if text:
            self.hint._enter()

    def _say_hold(self, on):
        """The stream button was let go too early."""
        text = T("Hold the button for a second")
        if self.view is self.canvas:
            if on != (self.view.text == text):
                self.view.say(text if on else None)
        elif on != (self.hint.text == text):
            self._hint(text if on else "")
            self.view.over = None                # the name comes back with the next movement
            self.hint._show()

    def next_form(self):
        """Large, lying, upright, large ..."""
        self.streamer["form"] = FORMS[(FORMS.index(self.streamer["form"]) + 1) % len(FORMS)]
        self._streamer_view()
        self.refresh_preview()
        self._keep_streamer()

    def _keep_streamer(self):
        try:
            with open(streamer_file(), "w", encoding="utf-8") as f:
                json.dump(self.streamer, f)
        except OSError:
            pass

    def _compact_pages(self):
        """Numbers of the pages in the compact view: the chosen ones, else the page on the device."""
        found = [p for p in self.streamer["pages"] if p < len(self.page_vars)]
        return found or [min(self.last_page, len(self.page_vars) - 1)]

    def _operate(self, *what):
        """A click on the locked picture."""
        if not self.link.connected:
            return
        if self._pinned():
            kind, name = what[:2]
            if kind == "page":
                return self._look_at(name)
            if kind in ("push", "set") or kind == "button":
                here = self._page_dict(self.last_page)["buttons"]
                act = kind == "button" and name[:3] == "act"
                action = here[int(name[3:]) - 1] if act else next(
                    (b["action"].get() for b in self.s200_vars["buttons"] if b["name"] == name), "") if kind == "button" else ""
                scheme, _, arg = action.strip().partition(":")
                if scheme == "page":
                    n = {"next": self.last_page + 1, "prev": self.last_page - 1}.get(arg, int(arg) if arg.isdigit() else None)
                    return self._look_at(n % len(self.page_vars)) if n is not None and what[2] == "press" else None
                if act or kind != "button":
                    what = (*what, self.last_page)
        elif what[0] == "page":
            self._asked = time.monotonic()
        self.link.send(*what)

    def _allow_keys(self, button, then):
        """The password dialog runs beside the window; `then` builds the field again without the hint."""
        import firstrun
        done = []
        button.config(state="disabled")
        threading.Thread(target=lambda: done.append(firstrun.allow_keys()), daemon=True).start()
        end = []

        def look():
            if not button.winfo_exists():
                return
            if done and not end:                 # the system needs a moment to set the permission
                end.append(time.monotonic() + (5 if done[0] else 0))
            if os.access(actions.UINPUT, os.W_OK):
                then()
            elif end and time.monotonic() > end[0]:
                button.config(state="normal")
            else:
                self.root.after(200, look)
        look()

    def _pinned(self):
        """The device keeps its page, the large picture has its own."""
        return self.streamer["pin"] and self.view is self.canvas

    def _look_at(self, page):
        self.last_page = page
        self.nb.select(page)
        self._show_live()

    def toggle_pin(self):
        self.streamer["pin"] = self.canvas.pinned = not self.streamer["pin"]
        self._live_key = None
        self._keep_streamer()
        state = self._live_state                 # without the pin the picture goes back to the page of the device
        self._look_at(state["page"] if state and state["page"] < len(self.page_vars) else self.last_page)

    def _follow_device(self):
        """Bars, volumes, mutes and page, as the software reports them."""
        self._link_job = self.root.after(40, self._follow_device)
        new, state = self.link.poll(), self._live_state
        if new:
            state = self._live_state = new
        elif not self.link.connected:
            self._live_state = self._dev_page = None
            if state or self._live_key is None:
                self._show_live()
            if not self.view.text:
                self.view.say(T("Hercules not connected"))
            return
        else:
            return
        if self.view.text == T("Hercules not connected"):
            self.view.say(None)
        self._say_hold(bool(state.get("hold")))
        first = self._told is None
        turned, self._dev_page = self._dev_page not in (None, state["page"]), state["page"]
        if turned and self._pinned():            # the page button of the device: what the pin promises is over
            self.toggle_pin()
        if state["pages"] == len(self.page_vars) and state["page"] != self.last_page and (first or not self._pinned()):
            self.last_page = state["page"]
            self.nb.select(self.last_page)       # draws it
        want = [self.last_page] if self._pinned() else [] if self.view is self.canvas else [p for p in self.streamer["pages"] if p < len(self.page_vars)]
        if self._told != (self.link.sock, want):     # once per connection and change
            self._told = self.link.sock, want
            self.link.send("show", want)
        self._show_live()

    def _follow_page(self):
        """The settings: another page on the device is shown here, too, but not while the user is busy."""
        self._page_job = self.root.after(60, self._follow_page)
        if self.link or not self.profile:        # the other link does it; some other file has its own pages
            return
        if self._watch is None:
            import livelink
            self._watch = livelink.Client()
        new, had = self._watch.sock is None, self._dev_page
        state = self._watch.poll()
        if new and self._watch.sock:
            self._watch.send("follow", 1)
        if not self._watch.connected:
            if self._watch.sock:                 # silent for two seconds
                self._watch.close()
            self._dev_page = None
        elif state:
            self._state_page = state
        state = self._state_page if self._watch.connected else None
        i, now = self._raw_tab_index(), time.monotonic()
        if (not state or state["page"] == had or now < self._typed + 2 or now < self._turned + 1
                or now < self._held + 5 or str(self.root.tk.call("grab", "current"))):
            return                               # had stays: done as soon as the user has finished
        self._dev_page = page = state["page"]
        if state["pages"] != len(self.page_vars) or page == self.last_page:
            return
        self.last_page = page
        if i is not None and i < len(self.page_vars):          # not away from the microphone or the settings
            self.choose_place(self.place)

    def _show_live(self):
        """The picture is drawn again only when more than the bars has changed."""
        i, state = min(self.last_page, len(self.page_vars) - 1), self._live_state
        home = state["page"] if state and self._pinned() else None
        if home not in (None, i):                # a page that is not on the device
            state = {**state, "bars": [None] * 4, "vol": [None] * 4, "muted": [0] * 4, "red": 0, "dark": 0,
                     "looks": None, "texts": None, **((state.get("more") or {}).get(str(i)) or {})}
        if self.view is not self.canvas:
            pages = [(n, self._page_dict(n)) for n in self._compact_pages()]
            if str(pages) != self._live_key:
                self._live_key = str(pages)
                _, _, w, h = monitors.around(self.root)          # less a title bar and the bar of the desktop
                self.view.room = h - 100 if self.view.upright else w - 40
                self.view.show(pages)
                self._resize(self.view.dims)
            self.view.live(state)
            return
        grey = tuple(m == 3 for m in state["muted"]) if state else (False,) * 4
        page, ui = self._page_dict(i), self._ui_dict()
        looks = tuple(state and state.get("looks") or ("",) * 4)
        texts = tuple(state and state.get("texts") or ("",) * 4)
        key = (i, grey, looks, texts, home, str(page), str(ui))
        if key != self._live_key:
            self._live_key = key
            self.canvas.track = "#%02x%02x%02x" % rgb_of(ui.get("vu_bg_color", "#20a820"))
            self.canvas.cap = "#%02x%02x%02x" % rgb_of(ui.get("vu_cap_color", "#ffffff"))
            self.canvas.home = home
            self.canvas.show(self.render_preview(page, ui, 1, grey, looks, texts),
                             [v["name"].get() or "Page" for v in self.page_vars], i, None)
        self.canvas.live(state, [not m.startswith("hw:") if m else None for m in (x.strip() for x in page["lanes"])])

    def _build_tabs(self):
        for pg in self.cfg["pages"]:
            self._build_page_tab(pg)
        self._name_tabs()
        self._build_display_tab()
        self._build_stream200_tab()
        self._build_about_tab()
        self._build_plugin_tab()

    def _build_plugin_tab(self):
        """Connections to other programs."""
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=T("Plugins"))
        self._heading(f, T("Plugins"), T("Connections to other programs. Then choose their actions for the buttons.")).pack(
            anchor="w", pady=(0, 12))
        for icon, name, what in (("record", "OBS", "Scenes, recording and stream"),
                                 ("voice", "Discord", "Microphone, channels, volume"),
                                 ("video", "Twitch", "Clips, chat, viewers and more")):
            row = ttk.Frame(f)
            row.pack(anchor="w", pady=(0, 6))
            pic = self._icons.setdefault("plugin:" + icon, ImageTk.PhotoImage(
                self._tile_picture(icon), master=self.root))
            ttk.Label(row, image=pic).pack(side="left", padx=(0, 12))
            fold = ttk.Button(row)
            fold.pack(side="right", padx=(16, 0))
            head = ttk.Frame(row)
            head.pack(anchor="w")
            ttk.Label(head, text=name, font=self.th.font(11, "bold")).pack(side="left")
            dot = ttk.Label(head, text="●", font=self.th.font(14), foreground=self.th.muted)      # grey: not set up
            dot.pack(side="left", padx=(8, 0))
            ttk.Label(row, text=T(what), foreground=self.th.muted).pack(anchor="w")
            if name == "OBS":
                self.obs = obswin.Settings(f, self.th, self._row, self._new_plugins, dot, fold)
                self.obs.pack(anchor="w", pady=(0, 18))
            elif name == "Twitch":
                self.twitch = twitchwin.Settings(f, self.th, self._row, self._new_plugins, dot, fold, self._open_url)
                self.twitch.pack(anchor="w")
            else:
                self.discord = discordwin.Settings(f, self.th, self._row, self._new_plugins, dot, fold, self._open_url)
                self.discord.pack(anchor="w", pady=(0, 18))

    def _tile_picture(self, icon):
        im = self.rend.icon_rgba(icon).resize((28, 28), Image.LANCZOS)
        return Image.composite(Image.new("RGB", im.size, self.th.text), Image.new("RGB", im.size, self.th.panel),
                               im.getchannel("A"))

    def _language_box(self, parent):
        box = ttk.Combobox(parent, values=list(i18n.LANGUAGES.values()), state="readonly", width=14)
        box.set(i18n.LANGUAGES[i18n.language()])
        box.bind("<<ComboboxSelected>>", lambda e: self.root.after_idle(self.set_language, box.current()))
        return box

    def _theme_box(self, parent):
        self.themes = themes.available()
        box = ttk.Combobox(parent, values=[t.name for t in self.themes.values()], state="readonly", width=11)
        box.set(self.th.name)
        box.bind("<<ComboboxSelected>>", lambda e: self.root.after_idle(self.set_theme, box.current()))
        return box

    def _menu(self, x, y, entries):
        m = tk.Menu(self.root, tearoff=0, borderwidth=1, activeborderwidth=0)
        for text, do in entries:
            m.add_command(label=text, command=do)
        m.tk_popup(int(x), int(y))

    def page_menu(self, x, y):
        self._menu(x, y, [(T("Rename page…"), self.rename_page), (T("Delete page"), self.delete_page)])

    def rename_page(self):
        var = self.page_vars[self.last_page]["name"]
        name = simpledialog.askstring(T("Rename page…"), T("Page name"), initialvalue=var.get(), parent=self.root)
        if name and name.strip():
            var.set(name.strip())
            self.schedule()

    def open_mic(self):
        """Gain, noise gate and so on, in place of the picture and its settings."""
        if self.mic_page:
            return
        import micwin
        self.mic_page = w = micwin.Microphone(self.main, self.th, tip, self.nav_row.winfo_height())
        y = self.nav_row.winfo_y() - self.top.winfo_y()      # place() counts from inside the padding
        w.place(y=y, relwidth=1, relheight=1, height=-y)
        self.nav_row.lift()
        self._mark_nav()

    def close_mic(self):
        if self.mic_page:
            self.mic_page.close()
            self.mic_page = None
            self._mark_nav()

    def choose_place(self, place):
        """Show the settings of a control of the device."""
        self.place = place
        self._show_place()
        self.nb.select(len(self.page_vars) + 1 if place[0] == "side" else
                       min(self.last_page, len(self.page_vars) - 1))
        self.schedule()

    def _switch(self, f, kind):
        """Knobs or buttons: their fields can be reached, and dragged, without a click on the device."""
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 8))
        for k, name in (("knob", "Knobs"), ("button", "Buttons")):
            ttk.Button(row, text=T(name), width=14, style="On.TButton" if k == kind else "TButton", command=lambda k=k: (
                k != self.place[0] and self.choose_place((k, self.place[1] if self.place[0] != "side" else 0)))).pack(
                    side="left", padx=(0, 6))

    def _new_plugins(self):
        """A plugin was switched on or off: the fields of the buttons are built again."""
        for v in (self.s200_vars, *self.page_vars):
            for w in v["places"].values():
                w.destroy()
            v["places"].clear()
        self._show_place()

    def drop_tile(self, kind, value, x, y, done):
        """A source or an action is dragged over the picture; done = let go there."""
        view = self.canvas
        x, y = x - view.winfo_rootx(), y - view.winfo_rooty()
        to = view._at(x, y) if 0 <= x < view.winfo_width() and 0 <= y < view.winfo_height() else None
        if not to or to[0] != kind and (kind == "knob" or to[0] != "side" or to[1] == "headset"):
            to = None
        view.outline(None if done else to)
        if not (done and to):
            return
        if to[0] == "side":
            v = self.s200_vars
            next(b for b in v["buttons"] if b["name"] == to[1])["action"].set("none")
        else:                                              # starts empty, so that name and icon come with it
            v, i = self.page_vars[min(self.last_page, len(self.page_vars) - 1)], to[1]
            v["lanes" if kind == "knob" else "buttons"][i].set("" if kind == "knob" else "none")
            for key in ("labels", "icons") if kind == "knob" else ("button_labels", "button_icons"):
                v[key][i].set("")
        if to in v["places"]:
            v["places"].pop(to).destroy()
        self.group = choices.plugin(value)       # the empty place shows the fields it came from
        self.choose_place(to)
        tiles = v["places"][to].tiles
        tiles.choose(value)
        tiles.pick(value)

    def drop_place(self, source, target, copy):
        """Swap two knobs or two buttons, with Ctrl copy the first over the second."""
        keys = (("lanes", "icons", "labels", "colors") if source[1][0] == "knob" else
                ("buttons", "button_icons", "button_labels"))
        a, b = self.page_vars[source[0]], self.page_vars[target[0]]
        i, j = source[1][1], target[1][1]
        for key in keys:
            old, new = a[key][i].get(), b[key][j].get()
            b[key][j].set(old)
            if not copy:
                a[key][i].set(new)
        for v, place in ((a, source[1]), (b, target[1])):  # their fields are built again with the new values
            if place in v["places"]:
                v["places"].pop(place).destroy()
        self.choose_place(target[1])

    def show_page(self, i):
        if self.place[0] == "side":
            self.place = ("knob", 0)
        self.last_page = self._turn = i          # the device turns to it, too: at once if it has this page
        self._turned = time.monotonic()
        if self._watch and self._watch.connected and self._state_page and i < self._state_page["pages"] == len(self.page_vars):
            self._watch.send("page", i)
            self._dev_page, self._turn = i, None
        self.choose_place(self.place)

    @property
    def rend(self):
        if self._rend is None:
            self._rend = Renderer(DRAW)
        return self._rend

    # ------------------------------------------------------------ field widgets

    def _entry(self, parent, var, width=14):
        e = ttk.Entry(parent, textvariable=var, width=width)
        var.trace_add("write", self.schedule)
        return e

    def _browse_icon(self, var):
        p = filedialog.askopenfilename(
            title=T("Choose a custom icon image"),
            filetypes=[("Images", "*.png *.svg *.jpg *.jpeg *.gif *.bmp"), ("All files", "*.*")])
        if p:
            var.set(p)

    def _browse_background(self, var):
        import subprocess
        start = os.path.dirname(os.path.expanduser(var.get()))       # next to the current picture
        if not start or not os.path.isdir(start):
            try:
                start = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True,
                                       timeout=2).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                start = ""
        p = filedialog.askopenfilename(
            initialdir=start if os.path.isdir(start) else os.path.expanduser("~"),
            title=T("Choose a background picture"),
            filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*.*")])
        if p:
            var.set(p)

    # ------------------------------------------------------------ tab builders

    def _name_tabs(self):
        """Names of the page tabs, short enough that many pages do not make the window wider."""
        room = 44 // len(self.page_vars)
        for i, v in enumerate(self.page_vars):
            name = v["name"].get() or "Page"
            self.nb.tab(i, text=name if len(name) <= max(3, room) else name[:room - 1].rstrip() + "…" if room > 3
                        else str(i + 1))

    def _build_page_tab(self, pg):
        v = {
            "name": tk.StringVar(value=pg.get("name", "Page")),
            "lanes": [tk.StringVar(value=x) for x in L4(pg.get("lanes"))],
            "icons": [tk.StringVar(value=x) for x in L4(pg.get("icons"))],
            "labels": [tk.StringVar(value=x) for x in L4(pg.get("labels"))],
            "colors": [tk.StringVar(value=text_from_spec(x)) for x in L4(pg.get("colors", []))],
            "buttons": [tk.StringVar(value=x) for x in L4(pg.get("buttons"))],
            "button_icons": [tk.StringVar(value=x) for x in L4(pg.get("button_icons"))],
            "button_labels": [tk.StringVar(value=x) for x in L4(pg.get("button_labels"))],
        }
        self.page_vars.append(v)

        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=pg.get("name", "Page"))

        v["frame"], v["places"] = f, {}          # filled when they are first shown

    # ---- the settings of one control

    def _show_place(self):
        """The chosen control, built when it is first shown."""
        if not self.page_vars:
            return
        v = (self.s200_vars if self.place[0] == "side" else
             self.page_vars[min(self.last_page, len(self.page_vars) - 1)])
        for w in v["places"].values():
            w.pack_forget()
        if self.place not in v["places"]:
            v["places"][self.place] = self._build_place(v["frame"], v, *self.place)
        elif hasattr(getattr(v["places"][self.place], "tiles", None), "again"):
            v["places"][self.place].tiles.again()
        v["places"][self.place].pack(fill="both", expand=True)

    def _heading(self, parent, text, info=None, size=14):
        """Heading, with a question mark that shows `info`."""
        fr = ttk.Frame(parent)
        ttk.Label(fr, text=text, font=self.th.font(size, "bold")).pack(side="left")
        if info:
            tip(Help(fr, self.th).at("left"), info)
        return fr

    def _row(self, parent, title, build, info=None):
        """A name with a field below it: build(frame) makes the field."""
        fr = ttk.Frame(parent)
        head = ttk.Frame(fr)
        head.pack(anchor="w", pady=(0, 4))
        ttk.Label(head, text=T(title), foreground=self.th.muted).pack(side="left")
        if info:
            tip(Help(head, self.th).at("left"), T(info))
        build(fr).pack(anchor="w")
        return fr

    def _build_place(self, parent, v, kind, n):
        f = ttk.Frame(parent)
        if kind == "side":
            self._build_side(f, v, n)
            return f
        self._switch(f, kind)
        knob = kind == "knob"
        label, icon = v["labels" if knob else "button_labels"][n], v["icons" if knob else "button_icons"][n]

        def follow(suggest, old, new):
            """Name and symbol change with the choice, unless the user has set their own."""
            if choices.is_suggested(label.get(), suggest, *old):
                label.set(suggest(*new)[0])
            if icon.get().strip() in ("", suggest(*old)[1]):
                icon.set(suggest(*new)[1])
        tiles = (self._source_tiles(f, v["lanes"][n], follow) if knob else
                 self._action_tiles(f, v["buttons"][n], follow))
        f.tiles = tiles
        self._heading(f, T("Knob %d" if knob else "Button %d") % (n + 1), T(SOURCE_TIP if knob else ACTION_TIP) + "\n\n" + T(DRAG_TIP),
                      12).pack(anchor="w", before=tiles.box, pady=(9, 0))
        looks = ttk.Frame(f)
        looks.pack(anchor="w", before=tiles.box, pady=(6, 0))
        self._row(looks, "Label", lambda p: self._entry(p, label, 17)).pack(side="left", padx=(0, 14), anchor="n")
        self._row(looks, "Icon", lambda p: self._icon_drop(p, icon), ICON_TIP).pack(side="left", padx=(0, 14), anchor="n")
        if knob:
            self._row(looks, "Colour", lambda p: self._colour_drop(p, v["colors"][n], True)).pack(side="left", anchor="n")
        return f

    def _build_side(self, f, v, name):
        """A button on the right or the headphone dial."""
        if name == "headset":
            rv = v["dials"][0]
            self._switch(f, None)
            self._heading(f, T("Headphone dial"), T(SOURCE_TIP)).pack(anchor="w", pady=(0, 12))
            self._row(f, "Sound source", lambda p: self._choice(p, rv["lane"].get(), rv["lane"].set, self._pc_sources(
                [("", T("Empty"))]), free=True)).pack(anchor="w", pady=(0, 18))
            rv["lane"].trace_add("write", self.schedule)
            ttk.Checkbutton(f, text=T("Invert"), variable=rv["invert"], command=self.schedule).pack(anchor="w")
            return
        rv = next(b for b in v["buttons"] if b["name"] == name)
        self._switch(f, "button")
        f.tiles = self._action_tiles(f, rv["action"])
        self._heading(f, T(dict(S200_BUTTONS)[name]), T(ACTION_TIP) + "\n\n" + T(SIDE_TIP), 12).pack(
            anchor="w", before=f.tiles.box, pady=(9, 0))

    # ---- what a knob or button does

    def _tile_items(self, table):
        out = []
        for value, name, icon in table:
            key = "tile:" + icon
            if key not in self._icons:
                self._icons[key] = self.rend.icon_rgba(icon).resize((28, 28), Image.LANCZOS)
            out.append((value, T(name), self._icons[key]))
        return out

    def _detail(self, parent, height=78):
        """Place for the second choice; always as high, so that nothing below it moves."""
        f = ttk.Frame(parent, height=height, width=SIDE_W)
        f.pack(anchor="w", pady=(10, 0))
        f.pack_propagate(False)
        return f

    def _choice(self, parent, value, put, pairs, free=False, width=28):
        """List with readable names: pairs = [(value, name)]; `free` = something else can be typed."""
        names = dict(pairs)
        shown = tk.StringVar(value=names.get(value, value))
        back = {n: v for v, n in pairs}
        box = ttk.Combobox(parent, textvariable=shown, values=list(names.values()), width=width,
                           state="normal" if free else "readonly")
        box.shown = shown
        shown.trace_add("write", lambda *_: put(back.get(shown.get(), shown.get().strip())))
        return box

    def _pc_sources(self, first=()):
        """Programs and outputs of the PC."""
        known = [(v, T(n)) for v, n in choices.PC]
        skip = {v for v, _ in choices.PC} | {"master"}
        return list(first) + known + [(m, m) for m in self.match_values if not m.startswith("hw:") and m not in skip]

    def _grouped(self, f, title, tables, chosen, empty, pick, kind):
        """The fields, and above them the choice whose fields are shown, when a plugin has some.
        tables = {name: rows of choices}, chosen() = the field in use, `empty` = the one for nothing."""
        def show(name):
            self.group = name
            tiles.fill(self._tile_items(tables[name]))

        def home():                              # an empty place keeps the choice, to go on with it
            now = chosen()
            now = getattr(self, "group", "Default") if now == empty else choices.plugin(now)
            return now if now in tables else "Default"

        def again():
            """The place is chosen again: show the fields it belongs to."""
            if len(tables) > 1 and f.group.get() != home():
                f.group.set(home())
                show(home())
        now = home()
        if len(tables) > 1:
            row = ttk.Frame(f)
            row.pack(anchor="w", pady=(0, 7))
            ttk.Label(row, text=T(title), foreground=self.th.muted).pack(side="left", padx=(0, 10))
            f.group = ttk.Combobox(row, values=list(tables), state="readonly", width=18)
            f.group.set(now)
            f.group.bind("<<ComboboxSelected>>", lambda e: show(f.group.get()))
            f.group.pack(side="left")
        tiles = Tiles(f, self.th, self._tile_items(tables[now]), chosen(), pick,
                      lambda *a: self.drop_tile(kind, *a))
        tiles.pack(anchor="w")
        tiles.again = again
        return tiles

    def _source_tiles(self, f, var, follow):

        def put(new):
            old = var.get().strip()
            var.set(new)
            follow(choices.suggest_source, (old,), (new,))

        def detail():
            for w in box.winfo_children():
                w.destroy()
            what, lane = tiles.chosen, var.get().strip()
            if what == "obs:input":
                self._row(box, "Which source?", lambda p: obswin.one_field(
                    p, self, lane[10:], lambda n: put(n and "obs:input:" + n), "audio")).pack(anchor="w")
            elif what == "discord:user":
                self._row(box, "Which member?", lambda p: discordwin.member_field(
                    p, self, lane[13:], lambda n: put(n and "discord:user:" + n),
                    "How loud you hear this member. Push the knob to mute them for yourself.")).pack(anchor="w")
            elif what[:8] == "discord:":
                discordwin.note(box, self, "The volume of Discord. Push the knob to hear nothing." if what == "discord:output" else
                                "How loud Discord takes your microphone. Push the knob to mute yourself.").pack(anchor="w")
            elif what[:4] == "obs:":
                obswin.knob_note(box, self, what).pack(anchor="w")
            if what == "app":
                self._row(box, "Which program?", lambda p: self._choice(
                    p, var.get(), put, self._pc_sources(), free=True), MATCH_TIP).pack(anchor="w")

        def pick(value):
            if value != chosen():
                put({"app": "default", "obs:input": "", "discord:user": ""}.get(value, value))
            detail()

        def chosen():
            return choices.source_tile(var.get().strip())
        tables = {"Default": choices.SOURCES}
        if obs.load()["on"] or obs.is_obs(var.get()):
            tables["OBS"] = choices.OBS_SOURCES
        if discord.load()["on"] or choices.plugin(var.get().strip()) == "Discord":
            tables["Discord"] = choices.DISCORD_SOURCES
        tiles = self._grouped(f, "Sources from", tables, chosen, "", pick, "knob")
        box = tiles.box = self._detail(f, 110)
        var.trace_add("write", self.schedule)
        detail()
        return tiles

    def _action_tiles(self, f, var, follow=None):
        def suggest(action, tr=T):
            pages = [v["name"].get() for v in self.page_vars]
            return choices.suggest_action(action, self._apps if action.startswith("app:") else None, pages, tr)

        def put(arg):
            scheme = "open" if tiles.chosen == "file" else tiles.chosen
            if scheme.startswith("obs:"):                  # a scene without a name is no action yet
                kind = scheme[4:]
                scheme, arg = "obs", kind if kind in ("record", "stream") else arg and kind + ":" + arg
            elif scheme.startswith("discord:"):
                kind = scheme[8:]
                scheme, arg = "discord", arg and kind + ":" + arg if kind in ("channel", "user", "uservol") else kind
            elif scheme.startswith("twitch:"):             # a message without words is no action yet
                kind = scheme[7:]
                scheme, arg = "twitch", (kind + ":" + arg if arg.strip() else "" if kind in ("chat", "announce", "rule", "ad") else kind)
            old, new = var.get(), compose_action(scheme, arg)
            var.set(new)
            if follow:
                follow(suggest, (old,), (new,))

        def file_button(p, entry, title, types):
            def browse():
                path = filedialog.askopenfilename(title=title, initialdir=os.path.expanduser("~"), filetypes=types)
                if path:
                    entry.set(path)
            return ttk.Button(p, text=T("File…"), command=browse)

        def text(p, arg, types=None):
            fr, entry = ttk.Frame(p), tk.StringVar(value=arg)
            ttk.Entry(fr, textvariable=entry, width=24 if types else 38).pack(side="left")
            entry.trace_add("write", lambda *_: put(entry.get()))
            fr.entry = entry
            if types:
                file_button(fr, entry, T("Choose a file"), types).pack(side="left", padx=(6, 0))
            return fr

        def volume(p, arg, sources):
            fr, now = ttk.Frame(p), list(arg.rpartition(":")[::2])

            def part(i, value):
                now[i] = value.replace("−", "-").replace("%", "").strip() if i else value
                put(":".join(now))
            self._choice(fr, now[0], lambda v: part(0, v), sources, free=True).pack(side="left")
            self._choice(fr, now[1], lambda v: part(1, v), [(n, n.replace("-", "−") + " %") for n in choices.STEPS],
                         width=6).pack(side="left", padx=(6, 0))
            return fr

        def levels(p, arg):
            """Table: which tracks, how loud for you and for the stream."""
            fr = ttk.Frame(p)
            now = {k.strip(): v.split("/") for k, _, v in (x.partition("=") for x in arg.split(",")) if v}
            rows = []

            def changed(*_):
                put(",".join("%s=%s/%s" % (key, a.get().strip() or 0, b.get().strip() or 0)
                             for key, on, a, b in rows if on.get()))
            for i, (lane, name, _) in enumerate(choices.SOURCES[:8]):
                key, col, line = lane[3:], i // 4 * 4, i % 4 + 1
                old = now.get(key)
                on = tk.BooleanVar(value=bool(old))
                a, b = tk.StringVar(value=old[0] if old else "100"), tk.StringVar(value=old[-1] if old else "100")
                rows.append((key, on, a, b))
                ttk.Checkbutton(fr, text=T(name), variable=on, command=changed).grid(
                    row=line, column=col, sticky="w", padx=(8 if col else 0, 3), pady=1)
                for n, v in enumerate((a, b)):
                    ttk.Entry(fr, textvariable=v, width=3, justify="right").grid(
                        row=line, column=col + 1 + n, padx=(0, 3), pady=1)
                    v.trace_add("write", changed)
            fr.vars = rows
            for col in (0, 4):
                for n, head in enumerate(("Creator", "Audience")):
                    ttk.Label(fr, text=head, foreground=self.th.muted, font=self.th.font(7)).grid(
                        row=0, column=col + 1 + n, sticky="w")
            return fr

        def shortcut(p, arg):
            """Records the next keys. The codes are those of the keyboard, so every layout works."""
            fr = ttk.Frame(p)
            shown = tk.StringVar(value=arg.partition("=")[0] or T("Click here and press the keys"))
            field = ttk.Entry(fr, textvariable=shown, width=32, state="readonly")
            field.pack(anchor="w")
            held = {}

            def press(e):
                code = e.keycode - 8                       # X11 counts from 8
                if not 0 < code < 248:
                    return "break"
                name = MODIFIERS.get(code)
                if name:
                    held[code] = name
                    shown.set("+".join(held.values()) + "+…")
                else:
                    key = {"space": "Space", "plus": "Plus", "comma": ","}.get(
                        e.keysym, e.keysym.upper() if len(e.keysym) == 1 else e.keysym.replace("_", " "))
                    combo = [(c, n) for c, n in held.items()] + [(code, key.replace("=", "Equal"))]
                    text = "+".join(n for _, n in combo)
                    shown.set(text)
                    put("%s=%s" % (text, "+".join(str(c) for c, _ in combo)))
                return "break"

            def release(e):
                held.pop(e.keycode - 8, None)
                return "break"
            field.bind("<KeyPress>", press)
            field.bind("<KeyRelease>", release)
            field.bind("<FocusIn>", lambda e: held.clear())
            fr.field = field
            if not os.access(actions.UINPUT, os.W_OK):
                ttk.Label(fr, text=T("Linux does not let this software press keys yet."), foreground=self.th.bad,
                          wraplength=330, justify="left").pack(anchor="w", pady=(6, 4))
                allow = ttk.Button(fr, text=T("Allow…"), command=lambda: self._allow_keys(allow, detail))
                allow.pack(anchor="w")
                tip(allow, T("Asks for your password once. Other programs you start may then press keys, too."))
            return fr

        def detail():
            for w in box.winfo_children():
                w.destroy()
            scheme, arg = tiles.chosen, parse_action(var.get())[1]
            tracks = [(v, T(n)) for v, n, _ in choices.SOURCES[:8]]
            pc = lambda first=(): self._pc_sources([*first, *(          # noqa: E731
                [(v, "OBS " + T(n)) for v, n, _ in choices.OBS_SOURCES[:2]] if obs.load()["on"] else [])])
            name = arg.partition(":")[2]
            sources = [("all", T("Everything"))] + [(v, T(n)) for v, n in choices.MIXES] + tracks
            pages = [(v, T(n)) for v, n, _ in choices.PAGES] + [
                (str(i), v["name"].get()) for i, v in enumerate(self.page_vars)]
            fields = {
                "mute": ("Which source?", lambda p: self._choice(p, arg, put, pc(sources), free=True)),
                "hold": ("Mute which source while pressed?", lambda p: self._choice(
                    p, arg, put, pc(sources), free=True),
                    "If the source is already muted, it is open while you hold the button (push to talk)."),
                "solo": ("Which source stays?", lambda p: self._choice(p, arg, put, tracks),
                         "Mutes all other tracks of the device. The next press brings them back."),
                "mix": ("Levels in percent", None),
                "key": ("Which keys?", lambda p: shortcut(p, arg),
                        "Click into the field and press the shortcut. The button then presses these keys. Keys the "
                        "desktop uses itself, like Super+D, may not arrive in this field."),
                "vol": ("Which source, how much?", lambda p: volume(p, arg, pc())),
                "media": ("What should happen?", lambda p: self._choice(p, arg, put, [(v, T(n)) for v, n, _ in choices.MEDIA])),
                "sound": ("Which sound?", lambda p: text(p, arg, [("Audio", "*.wav *.ogg *.oga *.flac *.mp3 *.opus"),
                                                                 ("All files", "*.*")])),
                "open": ("Address", lambda p: text(p, arg)),
                "file": ("File or folder", lambda p: text(p, arg, [("All files", "*.*")])),
                "app": ("Which program?", lambda p: self._choice(p, arg, put, list(self._apps.items()))),
                "page": ("Which page?", lambda p: self._choice(p, arg, put, pages)),
                "profile": ("Which profile?", lambda p: self._choice(p, arg, put, [(n, n) for n in profiles.names()])),
                "discord:mute": ("Mute or unmute yourself in Discord", lambda p: discordwin.note(p, self, discordwin.WARNING)),
                "discord:deaf": ("Hear nothing in Discord, or hear again", lambda p: discordwin.note(p, self)),
                "discord:leave": ("Leave the voice channel", lambda p: discordwin.note(p, self)),
                "discord:mode": ("Switch between voice activity and push to talk", lambda p: discordwin.note(p, self)),
                "discord:channel": ("Join which voice channel?", lambda p: discordwin.channel_field(p, self, name, put)),
                "discord:user": ("Mute which member?", lambda p: discordwin.member_field(
                    p, self, name, put, "Only for you, the others still hear them.")),
                "discord:uservol": ("Which member, how much?", lambda p: discordwin.member_field(
                    p, self, name, put, "How loud you hear this member, only for you.", steps=True)),
                "twitch:clip": ("Make a clip of the last seconds", lambda p: twitchwin.note(p, self, twitchwin.LIVE)),
                "twitch:marker": ("Set a marker, with which note?", lambda p: twitchwin.words(
                    p, self, name, put, twitch.NOTE, twitchwin.LIVE),
                    "You find markers in Twitch in the recording of the stream. The note may stay empty."),
                "twitch:chat": ("Write what into your chat?", lambda p: twitchwin.words(
                    p, self, name, put, twitch.CHAT, "One press sends it at once, in your name.")),
                "twitch:viewers": ("Show how many are watching", lambda p: twitchwin.note(
                    p, self, "The number is under the symbol and is renewed every minute. A press renews it at once.")),
                "twitch:announce": ("Announce what in your chat?", lambda p: twitchwin.announcement(p, self, name, put),
                                    "An announcement stands out in the chat, in the colour you choose."),
                "twitch:shield": ("Switch the shield mode", lambda p: twitchwin.note(
                    p, self, "Protects your chat from attacks with the rules you have set for it at Twitch. The button is green while it is on.")),
                "twitch:rule": ("What should happen in the chat?", lambda p: twitchwin.rule(p, self, name, put)),
                "twitch:ad": ("How long should the ad be?", lambda p: twitchwin.choice(
                    p, self, name, put, [(str(s), T("%d seconds") % s) for s in twitch.ADS], twitchwin.AD)),
                "obs:scene": ("Which scene?", lambda p: obswin.one_field(p, self, name, put, "scenes")),
                "obs:source": ("Show or hide which source?", lambda p: obswin.two_field(p, self, name, put, "items"),
                               "First the scene or the group, then the source in it."),
                "obs:filter": ("Switch which filter?", lambda p: obswin.two_field(p, self, name, put, "filters"),
                               "First the source, then its filter."),
                "obs:media": ("Play what?", lambda p: obswin.two_field(p, self, name, put, "media", T(
                    "Add the file in OBS as a media source to the scene. The next press stops it."))),
                "obs:profile": ("Which profile?", lambda p: obswin.one_field(p, self, name, put, "profiles")),
                "obs:collection": ("Which scene collection?", lambda p: obswin.one_field(p, self, name, put, "collections")),
                "obs:record": ("Start / stop recording", lambda p: obswin.note(p, self)),
                "obs:stream": ("Start / stop stream", lambda p: obswin.note(
                    p, self, T("Hold the button for a second, so nobody goes live by accident."))),
                "cmd": ("Which command?", lambda p: text(p, arg))}
            if scheme in fields:
                title, build, *info = fields[scheme]
                if scheme == "mix":
                    build = lambda p: levels(p, arg)       # noqa: E731
                self._row(box, title, build, *info).pack(anchor="w")

        def pick(scheme):
            if scheme != choices.tile(var.get()):
                put(choices.START.get(scheme, ""))
            detail()
        groups = {"Default": choices.ACTIONS}
        if obs.load()["on"] or choices.tile(var.get())[:4] == "obs:":
            groups["OBS"] = choices.OBS
        if discord.load()["on"] or choices.tile(var.get())[:8] == "discord:":
            groups["Discord"] = choices.DISCORD
        if twitch.load()["on"] or choices.tile(var.get())[:7] == "twitch:":
            groups["Twitch"] = choices.TWITCH

        tiles = self._grouped(f, "Actions from", groups, lambda: choices.tile(var.get()), "none", pick, "button")
        box = tiles.box = self._detail(f, 166)
        var.trace_add("write", self.schedule)
        detail()
        return tiles

    @property
    def _apps(self):
        """Installed programs, read when they are needed."""
        if not hasattr(self, "_app_names"):
            self._app_names = actions.apps(i18n.language())
        return self._app_names

    # ---- fields that show a picture instead of a name

    def _icon_drop(self, parent, var):
        def look():
            im = Image.new("RGB", (36, 36), self.th.device)
            try:
                icon = self.rend.icon_rgba(var.get().strip()).resize((28, 28), Image.LANCZOS)
                im.paste(icon, (4, 4), icon)
            except Exception:                              # none, or cannot be drawn
                ImageDraw.Draw(im).line((12, 18, 24, 18), fill="#8a8a96", width=2)
            return im

        def fill(popup):
            Picker(popup, self.th, var, [("", None)] + [(k, self._small_icon(k)) for k in self.icon_values],
                   (32, 32), 6, self.th.device, pick=popup.take(var)).pack()
            ttk.Button(popup, text=T("Own picture…"),
                       command=popup.then(lambda: self._browse_icon(var))).pack(fill="x", pady=(8, 0))
        var.trace_add("write", self.schedule)
        return Dropdown(parent, self.th, var, look, fill)

    def _colour_drop(self, parent, var, gradient=False):
        def look():
            im, spec = Image.new("RGB", (36, 36), self.th.device), spec_from_text(var.get())
            try:
                stops = [parse_rgb(c) for c in (spec if isinstance(spec, list) else [spec])]
            except ValueError:                             # the background is a picture
                ImageDraw.Draw(im).line((12, 18, 24, 18), fill="#8a8a96", width=2)
                return im
            for x in range(36):
                im.paste(lerp_stops(stops, x / 35), (x, 0, x + 1, 36))
            return im

        def fill(popup):
            colours = [(c, hex_of(c)) for c in COLOR_NAMES if c != "violet"]      # the same as purple
            parts = [p.strip() for p in var.get().split(",") if p.strip()] or ["grey"]
            first = tk.StringVar(value=parts[0])
            last = tk.StringVar(value=parts[-1] if len(parts) > 1 else "")

            def put(a, b):                                 # the field stays open for the second colour
                first.set(a)
                last.set(b)
                var.set(", ".join([a] + ([b] if b else [])))

            def own():
                c = colorchooser.askcolor(color=hex_of(first.get()), title=T("Pick a colour"))
                if c and c[1]:
                    var.set(", ".join([c[1]] + ([last.get()] if last.get() else [])))
            Picker(popup, self.th, first, colours, (24, 24), 8, self.th.panel,
                   pick=lambda c: put(c, last.get())).pack(anchor="w")
            if gradient:
                ttk.Label(popup, text=T("Gradient to"), foreground=self.th.muted).pack(anchor="w", pady=(8, 2))
                Picker(popup, self.th, last, [("", None)] + colours, (24, 24), 8, self.th.panel,
                       pick=lambda c: put(first.get(), c)).pack(anchor="w")
            ttk.Button(popup, text=T("Own colour…"), command=popup.then(own)).pack(fill="x", pady=(8, 0))
        var.trace_add("write", self.schedule)
        return Dropdown(parent, self.th, var, look, fill)

    def _small_icon(self, name):
        key = "small:" + name
        if key not in self._icons:
            try:
                self._icons[key] = ImageTk.PhotoImage(self.rend.icon_rgba(name).resize((32, 32), Image.LANCZOS))
            except Exception:                              # cannot be drawn: still selectable
                self._icons[key] = None
        return self._icons[key]

    def _background_picker(self, parent):
        found = panel.backgrounds()                        # with own pictures there: smaller, as high as before
        size, cols = ((104, 58), 3) if len(found) <= 12 else ((77, 43), 4) if len(found) <= 20 else ((60, 34), 5)
        if not hasattr(self, "_thumbs"):
            self._thumbs = []
            for name, path in found.items():
                try:
                    im = Image.open(path).convert("RGB").resize(size, Image.LANCZOS)
                    self._thumbs.append((name, ImageTk.PhotoImage(im)))
                except Exception as e:
                    print("background %s: %s" % (name, e), file=sys.stderr)
        return Picker(parent, self.th, self.ui_vars["background"], self._thumbs, size, cols, self.th.panel, True,
                      self.use_background)

    def use_background(self, name):
        """A supplied picture for the display, with the bar colours that go with it."""
        self.ui_vars["background"].set(name)
        look = panel.bar_colours().get(name)
        if not look:
            return
        self.ui_vars["vu_bg_color"].set(look["background"])
        self.ui_vars["vu_cap_color"].set(look["marker"])
        for v in self.page_vars:
            for var, colour in zip(v["colors"], look["bars"]):
                var.set(colour)

    def _build_display_tab(self):
        ui = self.cfg["ui"]
        self.ui_vars = {}
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=T("Display"))
        for key, dflt in (("background", "#101018"), ("vu_bg_color", "#20a820"), ("vu_cap_color", "#ffffff")):
            self.ui_vars[key] = tk.StringVar(value=str(ui.get(key, dflt)))
        self.ui_vars["check_updates"] = tk.BooleanVar(value=bool(ui.get("check_updates", True)))
        self._heading(f, T("Background"), T(PICTURE_TIP) + "\n\n" + T(BRIGHTNESS_TIP)).pack(anchor="w", pady=(0, 12))
        self._background_picker(f).pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(16, 0))
        back = self.ui_vars["background"]
        self._row(row, "Own picture", lambda p: ttk.Button(
            p, text=T("Picture…"), command=lambda: self._browse_background(back))).grid(row=0, column=0, sticky="nw", padx=(0, 40), pady=(0, 10))
        for n, (title, key) in enumerate((("Own colour", "background"), ("Bar background", "vu_bg_color"),
                                          ("Bar marker", "vu_cap_color")), 1):
            self._row(row, title, lambda p, k=key: self._colour_drop(p, self.ui_vars[k])).grid(
                row=n // 2, column=n % 2, sticky="nw", padx=(0, 40), pady=(0, 10))

    def _build_stream200_tab(self):
        """The Stream 200 XLR tab — only the RIGHT-SIDE additions live here: the 5 fixed buttons (set an
        action each) and the headphone dial (set an audio lane). The 4 main dials + 4 action
        buttons are configured per page in the page tabs. The
        telemetry byte/bit/offset is a hardware fact in src/stream200.py, not edited here."""
        s = self.cfg.get("stream200") or {}
        by_b = {b.get("name"): b for b in (s.get("buttons") or []) if isinstance(b, dict)}
        by_d = {d.get("name"): d for d in (s.get("dials") or []) if isinstance(d, dict)}
        self.s200_vars = {"poll_hz": tk.StringVar(value=str(s.get("poll_hz", 50))),
                          "buttons": [], "dials": []}
        for name, _ in S200_BUTTONS:                 # fixed: the names on the hardware, not editable
            default = {"page": "page:next", "mute": "mute:all"}.get(name, "none")
            self.s200_vars["buttons"].append(
                {"name": name, "action": tk.StringVar(value=by_b.get(name, {}).get("action", default))})
        for name, _ in S200_DIALS:
            d = by_d.get(name, {})
            self.s200_vars["dials"].append({"name": name, "lane": tk.StringVar(value=d.get("lane", "")),
                                            "invert": tk.BooleanVar(value=bool(d.get("invert", False)))})
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="200 XLR")
        self.s200_vars.update(frame=f, places={})          # see _show_place()

    def _build_about_tab(self):
        from ui import VERSION
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text=T("About"))
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 14))
        self._row(row, "Theme", self._theme_box, THEME_TIP).pack(side="left", padx=(0, 24))
        self._row(row, "Language", self._language_box).pack(side="left")
        ttk.Checkbutton(f, text=T("Check for updates on startup"), variable=self.ui_vars["check_updates"],
                        command=self.schedule).pack(anchor="w", pady=(0, 2))
        import firstrun
        if self.tray:
            ttk.Checkbutton(f, text=T("Start at login"), variable=self.login_var, command=lambda: (
                self.tray.autostart_enable if self.login_var.get() else self.tray.autostart_disable)()).pack(
                    anchor="w", pady=(0, 2))
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 2))
        ttk.Checkbutton(row, text=T("Show the start message"), variable=self.welcome_var, command=lambda: (
            firstrun.welcome_again if self.welcome_var.get() else firstrun.welcome_seen)()).pack(side="left")
        tip(Help(row, self.th).at("left"), T("The window with the sound settings to choose. \"Do not show this again\" "
                                             "there switches it off here too."))
        ttk.Checkbutton(f, text=T("Always keep this window in front"), variable=self.front_var, command=lambda: (
            mark(front_marker(), self.front_var.get()),
            self._keep_front())).pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 14))
        ttk.Label(row, text=T("Compact view:")).pack(side="left", padx=(0, 8))
        self.pages_button = ttk.Button(row, command=self.choose_pages)
        self.pages_button.pack(side="left")
        tip(Help(row, self.th).at("left"), T("Which pages the small view of the streamer mode shows, several at once if "
                                             "you like. The symbol beside the padlock changes the view."))
        self._name_pages()
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 14))
        ttk.Label(row, text=T("Backup:")).pack(side="left", padx=(0, 8))
        ttk.Button(row, text=T("Back up…"), command=self.back_up).pack(side="left", padx=(0, 6))
        back = ttk.Button(row, text=T("Restore…"), command=lambda: self.choose_backup(back))
        back.pack(side="left", padx=(0, 6))
        tip(Help(row, self.th).at("left"), T("Everything in one file: profiles, pictures, sounds, own themes and the microphone. "
                                             "The sign-in to OBS, Discord and Twitch is never in it.\n\nThe software also makes one by itself and "
                                             "renews it when something has changed.\n\nTo give a profile "
                                             "away, use Share profile in the menu beside its name."))

        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 14))
        ttk.Button(row, text=T("Report a problem…"), command=self.report_problem).pack(side="left", padx=(0, 6))
        ttk.Button(row, text=T("Suggest an idea…"), command=lambda: self._open_url(FORM % "idea")).pack(side="left")

        def line(text, pady=(0, 4), **kw):
            ttk.Label(f, text=text, wraplength=SIDE_W, justify="left", **kw).pack(anchor="w", pady=pady)

        def link(text, url, row=None):
            lab = ttk.Label(row or f, text=text, foreground=self.th.link, cursor="hand2",
                            font=("TkDefaultFont", 10, "underline"))
            lab.bind("<Button-1>", lambda e: self._open_url(url))
            lab.pack(**{"side": "left", "padx": (0, 18)} if row else {"anchor": "w", "pady": 2})
            tip(lab, url)

        line("Hercules Stream 200 XLR Linux Integration", font=("TkDefaultFont", 11, "bold"))
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=(0, 8))
        ttk.Label(row, text=T("Version %s") % VERSION).pack(side="left", padx=(0, 12))
        ttk.Button(row, text=T("Check for updates…"), command=self.open_update).pack(side="left")
        line(T("Linux software for the Hercules Stream 200 XLR. Unofficial project, not affiliated "
               "with Hercules or Guillemot."), pady=(0, 10))
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=2)
        link(T("Quick guide"), guide_url(), row)
        line(T("Based on hercules-stream-linux by cont1nuity, made for the Hercules Stream 100."),
             pady=(8, 2))
        row = ttk.Frame(f)
        row.pack(anchor="w", pady=2)
        link(T("Original project"), ORIGINAL_URL, row)
        link(T("Project page on GitHub"), PROJECT_URL, row)
        line(T("Free software under the GNU General Public License, version 3 or later. "
               "Font: Noto Sans (SIL Open Font License 1.1)."), pady=(8, 0), foreground=self.th.muted)

    def report_problem(self):
        """Shows what goes with it, then the form on GitHub."""
        import reportwin
        if self.report_window and self.report_window.winfo_exists():
            return self.report_window.lift()
        self.report_window = reportwin.ReportWindow(self.root, self.th, len(self.page_vars), FORM % "problem", self._open_url)

    def _name_pages(self):
        names = [v["name"].get() or "Page" for v in self.page_vars]
        text = ", ".join(names[p] for p in self.streamer["pages"] if p < len(names)) or T("Page on the device")
        self.pages_button.config(text=text if len(text) <= 26 else text[:25].rstrip(", ") + "…")

    def choose_pages(self):
        """Which pages the compact view shows, none = the one on the device."""
        b = self.pages_button
        m = tk.Menu(self.root, tearoff=0, borderwidth=1, activeborderwidth=0, selectcolor=self.th.text)

        def flip(p):
            pages = self.streamer["pages"]
            self.streamer["pages"] = pages = sorted(set(pages) ^ {p}) if p is not None else []
            for q, on in zip([None, *range(len(self.page_vars))], self._ticks):
                on.set(q in pages if q is not None else not pages)
            self._name_pages()
            self._keep_streamer()
        self._ticks = []                         # Tk does not keep them
        for p, name in [(None, T("Page on the device"))] + [(i, v["name"].get() or "Page") for i, v in enumerate(self.page_vars)]:
            on = tk.BooleanVar(value=p in self.streamer["pages"] if p is not None else not self.streamer["pages"])
            self._ticks.append(on)
            m.add_checkbutton(label=name, variable=on, command=lambda p=p: flip(p))

        def stay(e):
            """Tk closes a menu after every choice; here several pages are chosen one after the other."""
            if 0 <= e.x < m.winfo_width() and 0 <= e.y < m.winfo_height():
                m.invoke("@%d" % e.y)
                return "break"
        m.bind("<ButtonRelease-1>", stay)
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + 2)

    def _open_url(self, url):
        import subprocess
        try:
            subprocess.Popen(["xdg-open", url], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.status.config(text=url, foreground=self.th.muted)      # to copy by hand

    def set_language(self, index):
        """Rebuild the window in the other language; edits that are not saved yet are kept."""
        code = list(i18n.LANGUAGES)[index]
        if code == i18n.language():
            return
        try:
            i18n.set_language(code)
        except OSError as e:
            messagebox.showerror(T("Language"), str(e))
            return
        self._build_again()
        if daemonctl.restart_daemon():           # for the tray menu and the terminal
            self._sent = self._clean             # it starts with what is saved
            self._live_soon(4000)

    def set_theme(self, index):
        """Another look. The display gets the matching background, unless it shows an own picture or colour."""
        th = list(self.themes.values())[index]
        if th.key == self.th.key:
            return
        try:
            themes.choose(th.key)
        except OSError as e:
            messagebox.showerror(T("Theme"), str(e))
            return
        now = self.ui_vars["background"]
        if th.background and (now.get() in panel.backgrounds() or now.get().lower() == panel.BACKGROUND):
            self.use_background(th.background)
        self._build_again()
        self._live_soon()

    def _build_again(self):
        """New widgets for the same settings; edits that are not saved yet are kept."""
        self._sync_all()
        clean, tab, page = self._clean, self._raw_tab_index(), self.last_page
        for job in (self._pending, self._device_job, self._live_job, self._page_job):
            if job:
                self.root.after_cancel(job)
        for w in self.root.winfo_children():
            w.destroy()
        self.__init__(self.root, self.cfg, self.path)
        self._clean, self.last_page = clean, min(page, len(self.page_vars) - 1)
        self.nb.select(tab)
        self._show_place()

    def _build_device_state(self, parent, corner):
        """Is the device connected? A dot in `corner` with the text as its tooltip."""
        self.device_label = ttk.Label(corner, text="●", font=self.th.font(14))
        self.device_label.pack(side="bottom", anchor="e")
        self.device_tip = Tooltip(self.device_label, "", 80)
        self.update_button = ttk.Button(parent, command=self.open_update)
        self._update_win = None
        self._show_device()
        self._follow_page()

    def _build_footer(self, parent):
        """Save and close, below the preview."""
        b = ttk.Frame(parent)
        b.pack(fill="x", pady=(10, 0))
        ttk.Button(b, text=T("Revert"), command=self.revert).pack(side="left")
        ttk.Button(b, text=T("Close"), command=self.close).pack(side="right", padx=(8, 0))
        ttk.Button(b, text=T("Save"), command=self.apply,
                   style="Main.TButton").pack(side="right")
        self.status = ttk.Label(parent, text="", foreground=self.th.ok,
                                wraplength=PANEL_W + 140, justify="left")
        self.status.pack(anchor="w", pady=4)

    def _show_device(self):
        """Is the device connected? Refreshed every second."""
        text, colour = {"active": (T("Hercules connected"), self.th.ok),
                        "idle": (T("Hercules not connected"), self.th.bad)}.get(
            daemonctl.device_state(), (T("Software is not running"), self.th.warn))
        self.device_tip.text = text
        self.device_label.config(foreground=colour)
        if self._follow_update():
            return
        from ui import VERSION
        new = updates.wanted(VERSION)            # found by the search in the tray
        if new:
            self.update_button.config(text=T("Update to %s…") % new)
            self.update_button.pack(side="right", padx=(0, 12))
        else:
            self.update_button.pack_forget()
        if self.profile and hasattr(self, "_clean") and profiles.active() != self.profile and not self._dirty():
            self._load(profiles.active())        # a button on the device switched it
            self._sent = self._clean
        import firstrun
        if self.tray and self.login_var.get() != self.tray.autostart_enabled():      # switched in the tray menu
            self.login_var.set(self.tray.autostart_enabled())
        if self.welcome_var.get() != firstrun.welcome_on():          # switched off in its own window
            self.welcome_var.set(firstrun.welcome_on())
        if self.tray and self.profile and hasattr(self, "ui_vars"):     # the tray menu or the start message has written the file
            on, var = self.tray.read_check_updates(self.path), self.ui_vars["check_updates"]
            if on != self._updates_on and on != var.get():
                clean = not self._dirty()
                var.set(on)
                if clean:
                    self._sync_all()
                    self._clean = self._sent = toml_dump(self.cfg)
            self._updates_on = on
        if time.monotonic() > self._raised:      # bring_up() has let go
            self._keep_front()
        self._device_job = self.root.after(1000, self._show_device)

    def in_front(self):
        """Above all other windows? Not while the start message or the update window would be behind it."""
        return self.front_var.get() and not any(map(daemonctl.is_open, ("welcome", "update")))

    def _keep_front(self):
        if bool(self.root.attributes("-topmost")) != self.in_front():
            self.root.attributes("-topmost", self.in_front())

    def _follow_update(self):
        """The software was started again from another file, as after an update: this window still is
        the old program. Close it and open the editor of the new one. True if this one is closed."""
        # asked in Tcl: tkinter's grab_current() fails while the list of a combobox is open
        if not hasattr(self, "_clean"):          # still being built
            return False
        if not os.environ.get("APPIMAGE") or str(self.root.tk.call("grab", "current", self.root)):
            return False
        new = daemonctl.daemon_program()
        if not new or new[0] in (self._program, self._stay):
            return False
        self._stay = new[0]                      # ask only once if the user cancels
        if not self.close():
            return False
        if self.lock:
            self.lock.close()
        exe, src, env = new
        held = daemonctl.mount_of(daemonctl.daemon_pid() or 0)
        subprocess.Popen([exe, os.path.join(src, "configui.py")], env=env, start_new_session=True, pass_fds=held)
        return True

    def open_update(self):
        """The update window; it searches if no newer version is known."""
        from ui import VERSION
        self._update_win = updates.open_window(VERSION, updates.wanted(VERSION))

    # ------------------------------------------------------------ preview render

    def _short(self, p):
        h = os.path.expanduser("~")
        return p.replace(h, "~", 1) if p.startswith(h) else p

    def _paste_icon(self, img, name, x, y, look=""):
        name = (name or "").strip()
        if name and name not in self._icons:
            try:
                self._icons[name] = self.rend.icon_rgba(name)
            except Exception:
                return                           # tried again on the next change
        if name:
            im = panel.coloured(self._icons[name], look)
            img.paste(im, (x * DRAW, y * DRAW), im)

    def _paste_label(self, img, text, x, y, look=""):
        img.paste(panel.ink(look), (x * DRAW, y * DRAW), self.rend.label_mask(text or ""))

    @staticmethod
    def _box(d, x0, y0, x1, y1, fill):
        """Filled box in panel pixels, right and bottom edge excluded."""
        d.rectangle([x0 * DRAW, y0 * DRAW, x1 * DRAW - 1, y1 * DRAW - 1], fill=fill)

    def _draw_bar(self, d, x, spec, ui, level, volume=None):
        """One level bar like on the device: two 8 px halves, `x` = left edge of the gap."""
        top, bottom = 78, 198
        h = bottom - top
        track = rgb_of(ui.get("vu_bg_color", "#20a820"))
        cap = rgb_of(ui.get("vu_cap_color", "#ffffff"))
        stops = [rgb_of(s) for s in (spec if isinstance(spec, list) else [spec])] or [(128, 128, 128)]
        halves = ((x - 8, x), (x + 2, x + 10))
        for a, b in halves:
            self._box(d, a, top, b, bottom, track)
            for r in range(int(level * h)):
                self._box(d, a, bottom - r - 1, b, bottom - r, lerp_stops(stops, r / float(h)))
            y = bottom - int(level * h)
            if volume is not None:
                self._box(d, a, y - 1, b, y, cap)
        if volume is None:
            return
        y = bottom - int(volume * h)
        self._box(d, x + 12, y, x + 13, bottom, (255, 255, 255))
        self._box(d, x + 10, y, x + 13, y + 1, (255, 255, 255))

    def render_preview(self, page, ui, scale=1, live=None, looks=("",) * 4, texts=("",) * 4):
        """live = per knob whether it is muted: bars at full height, the view covers them (DeviceView.live).
        looks = per button, see panel.LOOKS; texts = what it says in place of its label."""
        img = panel.background_image(self.rend, str(ui.get("background") or ""))
        img = img.resize((PANEL_W * DRAW, PANEL_H * DRAW), Image.BICUBIC)
        d = ImageDraw.Draw(img)
        self._box(d, 0, 202, PANEL_W, 203, (40, 40, 48))

        for c in range(4):
            left, cx = c * COLW, c * COLW + COLW // 2
            grey = "gone" if live and live[c] else ""
            self._paste_icon(img, page["icons"][c], cx - 16, 12, grey)
            self._paste_label(img, page["labels"][c] or page["lanes"][c], left + 5, 50, grey)
            lane, spec = page["lanes"][c].strip(), spec_from_text(page["colors"][c])
            level, volume = DEMO[c]
            if live:
                for x in ((44, 73) if lane.startswith("hw:") else (59,) if lane else ()):
                    self._draw_bar(d, left + x, spec, ui, 1.0)
            elif lane.startswith("hw:"):         # mixed in the device: creator and audience
                self._draw_bar(d, left + 44, spec, ui, level * volume, volume)
                self._draw_bar(d, left + 73, spec, ui, level, 1.0)
            elif lane:                           # a program: one pair
                self._draw_bar(d, cx - 1, spec, ui, level, volume)

            empty = is_noop(page["buttons"][c])
            d.rounded_rectangle([v * DRAW for v in (left + 8, 206, left + COLW - 8, 262)],
                                radius=6 * DRAW, fill=(30, 30, 36) if empty else (44, 44, 54),
                                outline=(70, 70, 84), width=DRAW)
            if not empty:
                self._paste_icon(img, page["button_icons"][c], cx - 16, 210, looks[c])
                self._paste_label(img, texts[c] or page["button_labels"][c], left + 5, 242, looks[c])

        return img.resize((int(PANEL_W * scale), int(PANEL_H * scale)), Image.LANCZOS)

    # ------------------------------------------------------------ state sync

    def _page_dict(self, i):
        v = self.page_vars[i]
        return {
            "name": v["name"].get(),
            "lanes": [x.get() for x in v["lanes"]],
            "icons": [x.get() for x in v["icons"]],
            "labels": [x.get() for x in v["labels"]],
            "colors": [spec_from_text(x.get()) for x in v["colors"]],
            "buttons": [("none" if is_noop(x.get()) else x.get().strip()) for x in v["buttons"]],
            "button_icons": [x.get() for x in v["button_icons"]],
            "button_labels": [x.get() for x in v["button_labels"]],
        }

    def _ui_dict(self):
        out = {}
        for k, var in self.ui_vars.items():
            val = var.get()
            out[k] = val
        return out

    @staticmethod
    def _int_or(s, default=None):
        s = (s or "").strip()
        return int(s) if s.lstrip("-").isdigit() else default

    def _s200_dict(self):
        """Collect the Stream 200 tab into a [stream200] section dict — the RIGHT-SIDE additions
        only. Control names are FIXED (S200_BUTTONS/S200_DIALS). A button is written when it has
        a real action; the headphone dial when it has a lane. (byte/bit/offset are not here —
        that hardware map lives in src/stream200.py.)"""
        out = {k: v for k, v in (self.cfg.get("stream200") or {}).items()
               if k not in ("buttons", "dials")}        # keep what this tab does not show (routes)
        out["poll_hz"] = self._int_or(self.s200_vars["poll_hz"].get(), 50)
        buttons = []
        for rv in self.s200_vars["buttons"]:
            act = rv["action"].get().strip()
            if not is_noop(act):
                buttons.append({"name": rv["name"], "action": act})
        if buttons:
            out["buttons"] = buttons
        dials = []
        for rv in self.s200_vars["dials"]:
            lane = rv["lane"].get().strip()
            if lane:
                d = {"name": rv["name"], "lane": lane}
                if rv["invert"].get():
                    d["invert"] = True
                dials.append(d)
        if dials:
            out["dials"] = dials
        return out

    def _raw_tab_index(self):
        try:
            return self.nb.index(self.nb.select())
        except Exception:
            return None

    def _sync_all(self):
        for i in range(len(self.page_vars)):
            self.cfg["pages"][i].clear()
            self.cfg["pages"][i].update(self._page_dict(i))
        self.cfg["ui"].update(self._ui_dict())
        self.cfg["stream200"] = self._s200_dict()

    def schedule(self, *_):
        if self._pending:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(120, self.refresh_preview)

    def refresh_preview(self):
        self._pending = None
        if not self.page_vars:
            self.canvas.delete("all")
            return
        if self.link:
            self._show_live()
            return
        i = min(self.last_page, len(self.page_vars) - 1)    # sticky: Display keeps last page
        try:
            img = self.render_preview(self._page_dict(i), self._ui_dict(), 1)
        except Exception as e:
            self.status.config(text=T("preview error: %s") % e, foreground=self.th.bad)
            return
        self.canvas.show(img, [v["name"].get() or "Page" for v in self.page_vars], i, self.place)
        self._name_tabs()
        self._live_soon()

    # ------------------------------------------------------------ changes go to the device at once

    def _live_soon(self, ms=400):
        if self._live_job:
            self.root.after_cancel(self._live_job)
        self._live_job = self.root.after(ms, self._live_push)

    def _live_push(self):
        """Show the current values on the device. Nothing is saved."""
        self._live_job = None
        turn, self._turn = self._turn, None
        if self.link:                            # locked: the page on the device is not ours to choose
            return
        if not self.profile:                     # some other file: the daemon may not even use it
            return
        self._sync_all()
        text = toml_dump(self.cfg)
        if text == self._sent:
            if turn is not None and turn < len(self.page_vars):
                obswin.tell("page", turn)
            return
        if not daemonctl.apply_live(text, min(self.last_page, len(self.page_vars) - 1)):
            return
        self._sent = text
        if text != self._clean:
            self.status.config(text=T("Shown on the device. Save to keep it."), foreground=self.th.muted)

    def quit(self):
        """The software was ended. With a list or a question open, the window stays."""
        if not str(self.root.tk.call("grab", "current", self.root)):
            self.root.deiconify()
            self.root.lift()
            self.close()

    def close(self):
        if self._dirty():
            keep = messagebox.askyesnocancel(T("Close"), T("Save the changes to '%s' first?")
                                             % (self.profile or self._short(self.path)))
            if keep is None or (keep and not self._save()):
                return False
        if self.profile and self._clean != self._sent:       # back to what is saved
            daemonctl.apply_live(self._clean, 0)
        self.close_mic()
        self.root.destroy()
        return True

    # ------------------------------------------------------------ tabs / page state

    def _on_tab(self, *_):
        i = self._raw_tab_index()
        if i is not None and i < len(self.page_vars):       # a page tab → remember it
            self.last_page = i
        self._mark_nav()
        self.schedule()

    def _mark_nav(self):
        i = self._raw_tab_index()
        n = len(self.page_vars)
        if i is not None:
            here = 2 if self.mic_page else 1 if i == n else 4 if i == n + 2 else 3 if i == n + 3 else 0
            for k, b in enumerate(self.nav):
                b.configure(style="On.TButton" if k == here else "TButton")

    def _rebuild(self, sel=0):
        for w in self.nb.winfo_children():
            w.destroy()
        self.page_vars = []
        self._build_tabs()
        if self.cfg["pages"]:
            sel = min(sel, len(self.cfg["pages"]) - 1)
            self.last_page = sel
            if self.place[0] == "side":
                self.place = ("knob", 0)
            self._show_place()
            self.nb.select(sel)
        self._mark_nav()
        self.refresh_preview()

    def add_page(self):
        self._sync_all()
        self.cfg["pages"].append(blank_page(len(self.cfg["pages"]) + 1))
        self._rebuild(len(self.cfg["pages"]) - 1)
        self.status.config(text=T("Added a page (unsaved)."), foreground=self.th.muted)

    def delete_page(self):
        if len(self.cfg["pages"]) <= 1:
            messagebox.showinfo(T("Delete page"), T("Keep at least one page."))
            return
        cur = min(self.last_page, len(self.page_vars) - 1)
        if not messagebox.askyesno(T("Delete page"),
                                   T("Delete page '%s'?") % self.page_vars[cur]["name"].get()):
            return
        self._sync_all()
        del self.cfg["pages"][cur]
        self._rebuild(cur)
        self.status.config(text=T("Deleted a page (unsaved)."), foreground=self.th.muted)

    # ------------------------------------------------------------ profiles

    def _build_profile_bar(self, parent):
        """Hidden for a file that is not a profile (--config other.toml)."""
        self.profile = profiles.of(self.path)
        bar = ttk.Frame(parent)
        self.profile_var = tk.StringVar()
        ttk.Label(bar, text=T("Profile")).pack(side="left")
        self.profile_box = ttk.Combobox(bar, textvariable=self.profile_var, state="readonly", width=22)
        self.profile_box.pack(side="left", padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", self._profile_chosen)
        more = ttk.Button(bar, text="⋯", width=2, style="Small.TButton", command=lambda: self._menu(
            more.winfo_rootx(), more.winfo_rooty() + more.winfo_height() + 2,
            [(T("New profile") + "…", self.new_profile), (T("Share profile…"), self.share),
             (T("Reset to default"), self.reset_profile) if self.profile == profiles.DEFAULT else
             (T("Delete profile"), self.delete_profile)]))
        more.pack(side="left")
        if self.profile:
            bar.pack(fill="x")

    def _loaded(self):
        """The widgets now show what is on disk."""
        self._sync_all()
        self._clean = toml_dump(self.cfg)
        self.profile_box.config(values=profiles.names())
        self.profile_var.set(self.profile or "")

    def _dirty(self):
        self._sync_all()
        return toml_dump(self.cfg) != self._clean

    def _load(self, name=None):
        """Show profile `name` (default: the current file again)."""
        path = profiles.path(name) if name else self.path
        cfg = load_cfg(path)
        self.path, self.profile = path, name or self.profile
        self.cfg = cfg
        self.cfg.setdefault("ui", {})
        self.cfg.setdefault("pages", [])
        self._rebuild(0)
        self._loaded()

    def _profile_chosen(self, _=None):
        name = self.profile_var.get()
        self.profile_box.selection_clear()
        if name == self.profile:
            return
        if self._dirty():
            keep = messagebox.askyesnocancel(T("Profile"), T("Save the changes to '%s' first?") % self.profile)
            if keep is None or (keep and not self._write()):
                self.profile_var.set(self.profile)
                return
        try:
            self._load(name)
            profiles.activate(name)
        except Exception as e:
            self.profile_var.set(self.profile)
            messagebox.showerror(T("Profile"), T("Cannot load '%s': %s") % (name, e))
            return
        self.status.config(text=T("Profile '%s' is in use now.") % name,
                           foreground=self.th.muted)

    def new_profile(self):
        name = simpledialog.askstring(T("New profile"), T("Name (starts as a copy of what you see now):"),
                                      parent=self.root)
        if name is None:
            return
        name = name.strip()
        self._sync_all()
        try:
            profiles.create(name, toml_dump(self.cfg))
            self._load(name)
            profiles.activate(name)
        except (ValueError, OSError) as e:
            messagebox.showerror(T("New profile"), str(e))
            return
        self.status.config(text=T("Profile '%s' created, it is in use now.") % name,
                           foreground=self.th.ok)

    def delete_profile(self):
        name = self.profile
        if not messagebox.askyesno(T("Delete profile"), T("Delete profile '%s'?") % name):
            return
        try:
            profiles.delete(name)
            self._load(profiles.DEFAULT)
        except (ValueError, OSError) as e:
            messagebox.showerror(T("Delete profile"), str(e))
            return
        self.status.config(text=T("Profile '%s' deleted. Default is in use now.") % name, foreground=self.th.muted)

    def reset_profile(self):
        if not messagebox.askyesno(T("Reset to default"), T("Replace the Default profile with the original "
                                   "settings?\n\nYour current version is kept as config.toml.bak.")):
            return
        try:
            profiles.reset(TEMPLATE)
            self._load(profiles.DEFAULT)
        except OSError as e:
            messagebox.showerror(T("Reset to default"), str(e))
            return
        self.status.config(text=T("Default profile reset."),
                           foreground=self.th.ok)

    # ------------------------------------------------------------ backup

    def _saved_first(self, title):
        """The file gets what is on disk: save the edits before? False = stop."""
        if not self._dirty():
            return True
        keep = messagebox.askyesnocancel(title, T("Save the changes to '%s' first?") % (self.profile or self._short(self.path)))
        return keep is not None and (not keep or self._write())

    def _backup_file(self, title, name):
        kinds = [(T("Backup"), "*.tar.gz"), (T("All files"), "*")]
        documents = os.path.expanduser("~/Documents")
        try:
            documents = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=2).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
        start = documents if os.path.isdir(documents) else os.path.expanduser("~")
        if name is None:
            return filedialog.askopenfilename(parent=self.root, title=title, initialdir=start, filetypes=kinds)
        path = filedialog.asksaveasfilename(parent=self.root, title=title, initialdir=start, initialfile=name, filetypes=kinds)
        return path + ".tar.gz" if path and not path.endswith((".gz", ".tgz")) else path

    def _back_up(self, title, name, *what):
        path = self._backup_file(title, name)
        if not path:
            return
        try:
            done = backup.write(path, *what)
        except (OSError, ValueError, TypeError) as e:
            messagebox.showerror(title, T("The backup was not made: %s") % e)
            return
        text = [T("Saved: %s") % self._short(path), T("Profiles: %d, pictures and sounds: %d") % (done["profiles"], done["files"])]
        if what:
            text.append(T("Names of pages, buttons, programs and OBS scenes are in the file."))
        for head, names in ((T("Left out because it is personal:"), done["gone"]), (T("Not found or not usable:"), done["missing"])):
            if names:
                text.append(head + "\n" + "\n".join(names[:12]) + ("\n…" if len(names) > 12 else ""))
        messagebox.showinfo(title, "\n\n".join(text))

    def back_up(self):
        title = T("Backup")
        if self._saved_first(title):
            self._back_up(title, "hercules-backup-%s.tar.gz" % time.strftime("%Y-%m-%d"))

    def share(self):
        self._sync_all()
        name = self.profile or "Shared"
        self._back_up(T("Share profile"), "hercules-%s.tar.gz" % name.replace(" ", "-"), name, self.cfg)

    def _auto_backup(self):
        """What is saved, if it has changed. The thread never touches the window."""
        if self.profile:
            threading.Thread(target=backup.auto, daemon=True).start()

    def choose_backup(self, button):
        """The one the software made by itself or a file."""
        own = backup.own()
        if not own:
            return self.restore()
        self._menu(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height() + 2,
                   [(T("Automatic backup, %s") % own[1], lambda: self.restore(own[0])), (T("Choose a file…"), self.restore)])

    def restore(self, path=None):
        title = T("Restore")
        path = path or self._backup_file(title, None)
        if not path:
            return
        try:
            b = backup.Backup(path)              # before saving, that renews the automatic one
        except ValueError as e:
            messagebox.showerror(title, str(e))
            return
        if not self._saved_first(title):
            return
        if not messagebox.askokcancel(title, T("Add the profile '%s'? Your own profiles stay as they are.") % b.active
                                      if b.kind == "profile" else
                                      T("Backup of %s, profiles: %s\n\nThey replace your profiles of the same name, and language, "
                                        "theme and microphone become as in the backup. Your present state is kept as a backup.")
                                      % (b.made, ", ".join(b.cfgs))):
            return
        starts = b.starts()
        if starts:
            shown = "\n".join(s if len(s) < 90 else s[:89] + "…" for s in starts[:12]) + ("\n…" if len(starts) > 12 else "")
            keep = messagebox.askyesnocancel(title, T("Buttons in this file start something on your PC:\n\n%s\n\nKeep them? "
                                                      "Choose No if the file is not from you and you do not know what they do.") % shown,
                                             icon="warning", default="no")
            if keep is None:
                return
            if not keep:
                b.harmless()
        try:
            name, before = b.restore(self.cfg)
        except Exception as e:                   # the files are as before
            messagebox.showerror(title, T("Nothing was restored: %s") % e)
            return
        try:
            profiles.activate(name)
            i18n.set_language(b.language or i18n.language())
            self._load(name)
        except Exception as e:
            messagebox.showerror(title, T("Cannot load '%s': %s") % (name, e))
            return
        self._build_again()
        if daemonctl.restart_daemon():           # it sends the microphone settings, too
            self._sent = self._clean
            self._live_soon(4000)
        self.status.config(text=T("Restored. The state before is in the automatic backup now.") if before else
                           T("Profile '%s' created, it is in use now.") % name, foreground=self.th.ok)

    # ------------------------------------------------------------ save / revert

    def _save(self):
        """Write the file and make its profile the one the daemon uses."""
        if not self._write():
            return False
        try:
            if self.profile:
                profiles.activate(self.profile)
            return True
        except OSError as e:
            messagebox.showerror(T("Save failed"), str(e))
            return False

    def _write(self):
        """Write the config from values (rewritten from scratch; comments are not kept). An
        unchanged file is left alone. Returns True on success."""
        if not self._dirty() and os.path.exists(self.path):
            return True
        try:
            if os.path.exists(self.path):
                import shutil
                shutil.copy2(self.path, self.path + ".bak")   # keep the previous file
            self._clean = toml_dump(self.cfg)
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(self._clean)
            self._auto_backup()
            return True
        except Exception as e:
            messagebox.showerror(T("Save failed"), str(e))
            return False

    def apply(self):
        if not self._save():
            return
        self._live_push()
        self.status.config(text=T("Saved %s.") % self._short(self.path) if self._sent == self._clean else
                           T("Saved %s. It takes effect with the next start.") % self._short(self.path),
                           foreground=self.th.ok)

    def revert(self):
        if not messagebox.askyesno(T("Revert"), T("Discard edits and reload from disk?")):
            return
        self._load()
        self.status.config(text=T("Reverted to on-disk config."), foreground=self.th.muted)


def locked_marker():
    return os.path.join(os.path.dirname(default_config()), "window_locked")


FORMS = ("large", "lying", "upright")            # the streamer mode


def streamer_file():
    return os.path.join(os.path.dirname(default_config()), "streamer.json")


def load_streamer():
    """{"form": one of FORMS, "pages": numbers of the pages in the compact view,
    "pin": the device keeps its page when another one is chosen in the large picture}"""
    try:
        with open(streamer_file(), encoding="utf-8") as f:
            d = json.load(f)
        return {"form": d["form"] if d["form"] in FORMS else "large",
                "pages": sorted({p for p in d["pages"] if type(p) is int and p >= 0}),
                "pin": d.get("pin") is True}
    except (OSError, ValueError, KeyError, TypeError):
        return {"form": "large", "pages": [], "pin": False}


def front_marker():
    return os.path.join(os.path.dirname(default_config()), "window_in_front")


def mark(path, on):
    try:
        open(path, "w").close() if on else os.unlink(path)
    except OSError:
        pass


def main():
    ap = argparse.ArgumentParser(description="Hercules Stream config editor (prototype)")
    ap.add_argument("--config", help="path to config.toml")
    args = ap.parse_args()
    if _toml is None:
        sys.exit("needs Python 3.11+ (tomllib)")
    path = args.config or config_path()
    if profiles.of(path):                    # the tray may still know the previous profile
        path = config_path()
    if not os.path.exists(path):
        sys.exit("config not found: %s" % path)
    lock = daemonctl.only_window("editor")
    if lock is None:                         # already open
        return
    cfg = load_cfg(path)
    root = tk.Tk(className="hercules-stream")        # the desktop finds name and symbol with it, see tray.menu_entry
    root.withdraw()                          # bring_up() shows it: not half built for a moment
    ui = ConfigUI(root, cfg, path)
    ui.lock = lock
    root.after(5000, ui._auto_backup)        # new after a change of the microphone or of the file by hand
    if os.path.exists(locked_marker()):
        ui.toggle_lock()
    daemonctl.bring_up(root, ui.in_front)
    signal.signal(signal.SIGUSR2, lambda *_: root.after_idle(ui.quit))       # Quit in the tray menu
    root.mainloop()


if __name__ == "__main__":
    main()
