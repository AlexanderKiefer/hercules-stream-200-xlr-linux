"""compact.py — the streamer mode as a small bar: per knob its icon, the knob and the button, then Creator,
Audience and the speaker button. Lying or upright, with one page or several at once. What is longer than the
monitor goes on in a second row or column.

The clicks work as in the large picture (deviceview.DeviceView). A knob or button here is numbered through all
pages shown: page in the bar * 4 + number. A field whose knob and button are both empty is left out.
"""
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw, ImageTk

import deviceview as D
import panel
from i18n import T
from themes import mix

EDGE, STEP, BETWEEN = 10, 62, 14                 # margin, one knob, extra room between two pages
RING, SCALE_R, INNER = 27, 14.5, 19              # volume, level, the disc it is on
#           icon, knob, button (middle), half button (along, across), thickness of the bar
LYING = (24, 70, 121, (25, 15), 146)
UPRIGHT = (26, 74, 134, (24, 17), 168)
TAIL, TAIL_UP = 116, 106                         # what comes after the knobs, lying and upright


def ring(th, percent, muted):
    """The knob: its ring fills up with the volume."""
    p, ground = D._Pen(th, (60, 60), th.device), mix(th.device, "#ffffff", .16)
    p.disc(30, 30, RING - 4, mix(th.device, "#ffffff", .07))
    p.arc(30, 30, RING, 135, 405, ground, 4)
    if percent:
        p.arc(30, 30, RING, 135, 135 + 2.7 * percent, D.OFF if muted else th.accent, 4)
    p.disc(30, 30, INNER, mix(th.device, "#ffffff", .12))
    return p.done()


def half(th, right, level, low, high):
    """Half a circle in the knob that fills from the bottom: left creator, right audience. level 0..20,
    low and high = its colours at the bottom and at the top."""
    n = 2 * INNER
    p = D._Pen(th, (n, n), mix(th.device, "#ffffff", .12))
    a, b = (-80, 80) if right else (100, 260)
    p.arc(INNER, INNER, SCALE_R + 3, a, b, mix(th.device, "#ffffff", .24), 7)
    im = p.done()
    if level:
        q, fill = D._Pen(th, (n, n), "#000000"), Image.new("RGB", (1, n))
        q.arc(INNER, INNER, SCALE_R + 3, *((b - 8 * level, b) if right else (a, a + 8 * level)), "#ffffff", 7)
        r = SCALE_R + 3
        for y in range(n):
            fill.putpixel((0, y), ImageColor.getrgb(mix(low, high, max(0, min(1, (INNER + r - y) / (2 * r))))))
        im.paste(fill.resize((n, n)), (0, 0), q.done().convert("L"))
    mask = Image.new("L", (n * 4, n * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, n * 4 - 1, n * 4 - 1), fill=255)
    im.putalpha(mask.resize((n, n), Image.LANCZOS))
    return im.crop((INNER, 0, n, n) if right else (0, 0, INNER, n))


def tip(th, right, at):
    """The tip of half(), a short line across it. at 1..20"""
    n = 2 * INNER
    p = D._Pen(th, (n, n), "#000000")
    a = 80 - 8 * at if right else 100 + 8 * at
    p.arc(INNER, INNER, SCALE_R + 3, a - 5, a + 5, "#ffffff", 7)
    im = Image.new("RGB", p.size, "#ffffff")
    im.putalpha(p.done().convert("L"))
    return im.crop((INNER, 0, n, n) if right else (0, 0, INNER, n))


class CompactView(D.DeviceView):
    BAR_END = -1                                 # no page bar to scroll

    def __init__(self, parent, th, icon, upright):
        """icon(name) -> RGBA picture of 32 x 32 or more"""
        super().__init__(parent, th, *[None] * 5)
        self.upright, self.icon, self.pages, self.dims = upright, icon, [], (1, 1)
        self.fields, self.end, self.rows, self.long = {}, EDGE, 1, 0       # see _lay
        self.room = 10 ** 6                      # how long the bar may be
        self.hint = None                         # shows a text beside the pointer, see _over
        photo = lambda im: ImageTk.PhotoImage(im, master=self)
        self.ring = lru_cache(maxsize=256)(lambda *a: photo(ring(th, *a)))
        self.half = lru_cache(maxsize=1024)(lambda *a: photo(half(th, *a)))
        self.tip = lru_cache(maxsize=64)(lambda *a: photo(tip(th, *a)))
        self.small_phones = photo(D.phones(th).resize((16, 16), Image.LANCZOS))
        self.picture = lru_cache(maxsize=256)(self._picture)

    def _picture(self, name, look):
        im = self.icon(name)
        im = im.resize((28, 28), Image.LANCZOS)
        return ImageTk.PhotoImage(panel.coloured(im, look), master=self)

    def wrap(self, send):
        """The numbers of this view -> the number on the page and the page."""
        def go(kind, what, *more):
            if kind == "button" and what.startswith("act"):
                n = int(what[3:]) - 1
                return send(kind, "act%d" % (n % 4 + 1), *more, self.pages[n // 4][0])
            if kind in ("push", "set"):
                return send(kind, what % 4, *more, self.pages[what // 4][0])
            return send(kind, what, *more)
        return go

    # ---- where things are

    def _xy(self, along, across):
        return (across, along) if self.upright else (along, across)

    @property
    def thick(self):
        """Of one row or column."""
        return (UPRIGHT if self.upright else LYING)[4]

    def _along(self, n):
        return self.fields[n][0]

    def _spot(self, n, across):
        """A place of field n in the window."""
        at, row = self.fields[n]
        return self._xy(at, across + row * self.thick)

    def _rows(self, limit):
        """The pages, one after the other, and a new row when the next one goes beyond the limit:
        {number: (middle, row)} of the fields that are used, [(place, row)] of the lines after a page, [end of each row]."""
        fields, lines, ends = {}, [], [EDGE]
        for i, (_number, page) in enumerate(self.pages):
            used = [c for c in range(4) if page["lanes"][c].strip() or page["buttons"][c] not in ("", "none")]
            if not used:
                continue
            if ends[-1] > EDGE and ends[-1] + STEP * len(used) + BETWEEN > limit:
                ends.append(EDGE)
            for c in used:
                fields[4 * i + c] = ends[-1] + STEP // 2, len(ends) - 1
                ends[-1] += STEP
            ends[-1] += BETWEEN
            lines.append((ends[-1] - BETWEEN / 2 - 1, len(ends) - 1))
        return fields, lines, ends

    def _lay(self):
        """As few rows as possible, and these about equally long. The last one also has what comes after the knobs."""
        limit = self.room - (TAIL_UP if self.upright else TAIL)
        got = self._rows(limit)
        while len(got[2]) > 1:
            less = self._rows(max(got[2]) - 1)
            if len(less[2]) > len(got[2]) or max(less[2]) >= max(got[2]):
                break
            got = less
        return got

    def _box(self, n):
        """The button below knob n."""
        _, _, across, (a, b), _ = UPRIGHT if self.upright else LYING
        x, y = self._spot(n, across)
        return x - a, y - b, x + a, y + b

    def _places(self):
        """What comes after the knobs: {name: box}, and the size of the bar."""
        e, o = self.end, (self.rows - 1) * self.thick
        if self.upright:
            return {"creator": (o + 12, e, o + 81, e + 48), "audience": (o + 87, e, o + 156, e + 48),
                    "mute": (o + 12, e + 54, o + 105, e + 96), "lock": (o + 108, e + 60, o + 134, e + 90),
                    "form": (o + 134, e + 60, o + 160, e + 90)}, (o + 168, max(self.long, e + TAIL_UP))
        return {"creator": (e, o + 12, e + 48, o + 70), "audience": (e, o + 76, e + 48, o + 134),
                "mute": (e + 54, o + 12, e + 106, o + 98), "lock": (e + 54, o + 106, e + 80, o + 134),
                "form": (e + 80, o + 106, e + 106, o + 134)}, (max(self.long, e + TAIL), o + 146)

    def _at(self, x, y):
        for name, (x0, y0, x1, y1) in self._places()[0].items() if self.pages else ():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return (name, 0) if name in ("lock", "form") else ("side", "mute" if name == "mute" else "creator")
        knob = (UPRIGHT if self.upright else LYING)[1]
        for n in self.fields:
            a, b = self._spot(n, knob)
            if (x - a) ** 2 + (y - b) ** 2 <= (RING + 3) ** 2:
                return "knob", n
            x0, y0, x1, y1 = self._box(n)
            if x0 <= x <= x1 and y0 <= y <= y1:
                return "button", n
        return None

    def _audience(self, e):
        x0, y0, x1, y1 = self._places()[0]["audience"]
        return x0 <= e.x <= x1 and y0 <= e.y <= y1

    # ---- texts are only shown beside the pointer

    def _over(self, hit, e=None):
        text = ""
        if hit:
            kind, n = hit
            if kind in ("knob", "button"):
                page = self.pages[n // 4][1]
                text = (page["labels"][n % 4] or page["lanes"][n % 4] if kind == "knob" else page["button_labels"][n % 4])
            elif kind == "side":
                text = T("Mute everything") if n == "mute" else "Audience" if e and self._audience(e) else "Creator"
            else:
                text = T("Back to the settings") if kind == "lock" else T("Other view: large, lying, upright")
        if (hit, text) != self.over:
            self.over = hit, text
            if self.hint:
                self.hint(self.text or text)

    def _line(self):
        self.itemconfigure("gone", state="normal" if self.text else "hidden")

    # ---- drawing

    def show(self, pages):
        """pages = [(number, page)], in this order"""
        th, self.pages = self.th, pages
        self.fields, lines, ends = self._lay()
        self.end, self.rows, self.long = ends[-1], len(ends), max(ends) - BETWEEN + EDGE
        places, self.dims = self._places()
        w, h = self.dims
        self.now = (self.now + [None] * 4 * len(pages))[:4 * len(pages)]
        self.set = {k: v for k, v in self.set.items() if k < len(self.now)}
        self.tips = D.Tips()                     # perhaps other pages
        p = D._Pen(th, (w, h), th.window)
        edge, face, ink = mix(th.device, "#ffffff", .16), mix(th.device, "#ffffff", .07), "#d8d8e0"
        p.box((2, 2, w - 2, h - 2), 14, th.device, mix(th.window, th.text, .22), 1.5)
        for a, row in lines:                     # a line after each page, but not at the end of a row
            if a + BETWEEN / 2 + 1 < ends[row] or row == len(ends) - 1:
                p.line([self._xy(a, row * self.thick + 14), self._xy(a, (row + 1) * self.thick - 14)], edge, 1.5)
        for row in range(1, len(ends)):
            p.line([self._xy(14, row * self.thick), self._xy((h if self.upright else w) - 14, row * self.thick)], edge, 1.5)
        for n in self.fields:
            used = pages[n // 4][1]["buttons"][n % 4] not in ("", "none")
            p.box(self._box(n), 7, face if used else th.device, edge if used else face, 1.5)
        for name in ("creator", "audience", "mute"):
            p.box(places[name], 9, face, edge, 1.5)
        mid = lambda name: ((places[name][0] + places[name][2]) / 2, (places[name][1] + places[name][3]) / 2)
        up, side = (9, 6) if self.upright else (17, 0)       # room for the headphones
        x, y = mid("creator")
        D.one_person(p, x - side / 2, y - up, ink)
        x, y = mid("audience")
        D.group(p, x - side, y - up, ink, face)
        D.speaker(p, *mid("mute"), ink, th.accent)
        D.padlock(p, *mid("lock"), th.accent)
        D.shapes(p, *mid("form"), ink)
        self.image = ImageTk.PhotoImage(p.done(), master=self)
        self.configure(width=w, height=h, background=th.window)
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self.image)
        x0, y0, x1, y1 = places["lock"]
        self.create_oval(x1 - 7, y0, x1 + 1, y0 + 8, fill=th.bad, outline="", tags="gone")
        self._line()

    def live(self, state, _=None):
        self.delete("live")
        self.last = state, None
        s = state or {"mix": None, "all": False, "page": None}
        if s["mix"] != self.heard:
            self.heard = self.mix = s["mix"]
        icon, knob, *_ = UPRIGHT if self.upright else LYING
        put = lambda xy, im, **kw: self.create_image(*xy, image=im, tags="live", **kw)
        for n in self.fields:
            number, page = self.pages[n // 4]
            c = n % 4
            here = s if number == s["page"] else (s.get("more") or {}).get(str(number)) or {}
            vol, off = (here.get("vol") or [None] * 4)[c], (here.get("muted") or [0] * 4)[c]
            bars, red, dark = (here.get("bars") or [None] * 4)[c], *((here.get(k) or 0) >> c & 1 for k in ("red", "dark"))
            lane = page["lanes"][c].strip()
            self.now[n] = vol
            if lane:
                mine = 1 if vol and len(vol) > 1 and self.mix else 0
                turned = self._turned(n, vol)
                vol = turned or vol
                x, y = self._spot(n, knob)
                put((x, y), self.ring(vol[mine] if vol else 0, bool(off == 3 or off >> mine & 1)))
                if turned:
                    self.create_text(x, y, text=str(vol[mine]), fill="#ffffff", font=self.th.font(11, "bold"),
                                     tags=("live", "value"))
                else:
                    colours = D.colours_of(page["colors"][c])
                    for k in (0, 1):             # a program has one level, it is on both sides
                        v = bars[min(k, len(bars) - 1)] if bars else 0
                        mute = off == 3 or len(vol or ()) > 1 and off >> k & 1
                        side, high = {"anchor": "w" if k else "e"}, round(self.tips.now((n, k), 0 if mute else v) / 5)
                        put((x, y), self.half(bool(k), 20 if mute else round(v / 5), *((D.OFF,) * 2 if mute else colours)), **side)
                        if high and not mute:
                            put((x, y), self.tip(bool(k), high), **side)
                if page["icons"][c]:
                    put(self._spot(n, icon), self.picture(page["icons"][c], "gone" if off == 3 else ""))
            if page["buttons"][c] not in ("", "none"):
                x0, y0, x1, y1 = self._box(n)
                x, y = (x0 + x1) / 2, (y0 + y1) / 2
                said = (here.get("texts") or [""] * 4)[c]
                if said.isdigit():               # how many are watching
                    self.create_text(x, y, text=said, font=self.th.font(9, "bold"), fill="#46dc6e", tags="live")
                elif page["button_icons"][c]:
                    put((x, y), self.picture(page["button_icons"][c], (here.get("looks") or [""] * 4)[c]))
                else:
                    self.create_text(x, y, text=str(c + 1), font=self.th.font(11, "bold"),
                                     fill="#5c5c66" if dark else "#d8d8e0", tags="live")
                if red:
                    self._mark((x0, y0, x1, y1), D.RED, 7)
        places = self._places()[0]
        if self.heard is not None:
            x0, y0, x1, y1 = places[("creator", "audience")[self.heard]]
            put((x1 - 12, y0 + 12) if self.upright else ((x0 + x1) / 2, y1 - 11), self.small_phones)
        if self.mix is not None:
            self._mark(places[("creator", "audience")[self.mix]], self.th.accent)
        if s["all"]:
            self._mark(places["mute"], D.RED)
