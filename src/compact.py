"""compact.py — the streamer mode as a small bar: per knob its icon inside the volume and the level, and the
button, then Creator, Audience and the speaker button. Behind it is the picture that belongs to the design. Lying or upright, with one page or several at once. What is longer than the
monitor goes on in a second row or column.

The clicks work as in the large picture (deviceview.DeviceView). A knob or button here is numbered through all
pages shown: page in the bar * 4 + number. A field whose knob and button are both empty is left out.
"""
from functools import lru_cache

from PIL import Image, ImageColor, ImageOps, ImageTk

import deviceview as D
import panel
from i18n import T
from themes import mix

EDGE, STEP, BETWEEN = 10, 60, 14                 # margin, one knob, extra room between two pages
RING, LEVEL = 28, 21.5                           # outer edge of the volume and of the level inside it
#        knob, button (middle), half button (along, across), thickness of the bar
LYING = (38, 85.5, (25, 11.5), 104)
UPRIGHT = (38, 97, (24, 15), 132)
TAIL, TAIL_UP = 112, 101                         # what comes after the knobs, lying and upright
DARK, INK = "#08080c", "#e6e6ee"                 # the bar is dark in every design, as the display is


def drawn(th, size, colour, draw, alpha=1.0):
    """A transparent picture of what draw(pen, colour) leaves in this colour; "#000000" cuts out again."""
    p = D._Pen(th, size, "#000000")
    draw(p, "#ffffff")
    im = Image.new("RGB", p.size, colour)
    im.putalpha(p.done().convert("L").point(lambda v: round(v * alpha)))
    return im


def ring(th, percent, muted):
    """The ring around the knob that fills up with the volume."""
    return drawn(th, (60, 60), D.OFF if muted else th.accent,
                 lambda p, ink: percent and p.arc(30, 30, RING, 135, 135 + 2.7 * percent, ink, 4))


def half(th, right, level, low, high):
    """Half a circle inside the ring that fills from the bottom: left creator, right audience. level 0..20,
    low and high = its colours at the bottom and at the top."""
    n, r = 50, LEVEL
    turn = (75 - 7.5 * level, 75) if right else (105, 105 + 7.5 * level)
    im = drawn(th, (n, n), "#ffffff", lambda p, ink: level and p.arc(n / 2, n / 2, r, *turn, ink, 4.5))
    fill = Image.new("RGB", (1, n))
    for y in range(n):
        fill.putpixel((0, y), ImageColor.getrgb(mix(low, high, max(0, min(1, (n / 2 + r - y) / (2 * r))))))
    fill = fill.resize((n, n))
    fill.putalpha(im.getchannel("A"))
    return fill.crop((n // 2, 0, n, n) if right else (0, 0, n // 2, n))


def tip(th, right, at):
    """The tip of half(), a short line across it. at 1..20"""
    n, a = 50, 75 - 7.5 * at if right else 105 + 7.5 * at
    im = drawn(th, (n, n), "#ffffff", lambda p, ink: p.arc(n / 2, n / 2, LEVEL + .5, a - 4, a + 4, ink, 5.5))
    return im.crop((n // 2, 0, n, n) if right else (0, 0, n // 2, n))


def phones(p, ink):
    """Small headphones: this mix is the one you hear."""
    p.arc(7, 7, 5, 180, 0, ink, 1.5)
    for x in (2.8, 11.2):
        p.line([(x, 7), (x, 11.5)], ink, 2.6)


class CompactView(D.DeviceView):
    BAR_END = -1                                 # no page bar to scroll

    def __init__(self, parent, th, icon, upright, back=None):
        """icon(name) -> RGBA picture of 32 x 32 or more, back = the picture behind the bar"""
        super().__init__(parent, th, *[None] * 5)
        self.upright, self.icon, self.back, self.pages, self.dims = upright, icon, back, [], (1, 1)
        self.fields, self.end, self.rows, self.long = {}, EDGE, 1, 0       # see _lay
        self.room = 10 ** 6                      # how long the bar may be
        self.hint = None                         # shows a text beside the pointer, see _over
        photo = lambda im: ImageTk.PhotoImage(im, master=self)
        self.ring = lru_cache(maxsize=256)(lambda *a: photo(ring(th, *a)))
        self.half = lru_cache(maxsize=1024)(lambda *a: photo(half(th, *a)))
        self.tip = lru_cache(maxsize=64)(lambda *a: photo(tip(th, *a)))
        self.small_phones = photo(drawn(th, (14, 14), INK, phones))
        self.picture = lru_cache(maxsize=256)(self._picture)

    def _picture(self, name, look, size):
        im = self.icon(name).resize((size, size), Image.LANCZOS)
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
        return (UPRIGHT if self.upright else LYING)[3]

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
        _, across, (a, b), _ = UPRIGHT if self.upright else LYING
        x, y = self._spot(n, across)
        return x - a, y - b, x + a, y + b

    def _places(self):
        """What comes after the knobs: {name: box}, and the size of the bar."""
        e, o = self.end, (self.rows - 1) * self.thick
        if self.upright:
            return {"creator": (o + 10, e, o + 63, e + 44), "audience": (o + 69, e, o + 122, e + 44),
                    "mute": (o + 10, e + 50, o + 70, e + 91), "lock": (o + 74, e + 57, o + 98, e + 84),
                    "form": (o + 98, e + 57, o + 122, e + 84)}, (o + self.thick, max(self.long, e + TAIL_UP))
        return {"creator": (e, o + 9, e + 46, o + 49), "audience": (e, o + 55, e + 46, o + 95),
                "mute": (e + 51, o + 9, e + 102, o + 64), "lock": (e + 51, o + 69, e + 76, o + 95),
                "form": (e + 77, o + 69, e + 102, o + 95)}, (max(self.long, e + TAIL), o + self.thick)

    def _at(self, x, y):
        for name, (x0, y0, x1, y1) in self._places()[0].items() if self.pages else ():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return (name, 0) if name in ("lock", "form") else ("side", "mute" if name == "mute" else "creator")
        knob = (UPRIGHT if self.upright else LYING)[0]
        for n in self.fields:
            a, b = self._spot(n, knob)
            if (x - a) ** 2 + (y - b) ** 2 <= (RING + 2) ** 2:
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

    def _ground(self, w, h):
        """The picture of the design, a little darker, in the shape of the bar."""
        th = self.th
        im = Image.new("RGB", (w, h), th.device)
        if self.back:
            im = Image.blend(ImageOps.fit(self.back, (w, h), Image.LANCZOS, centering=(.5, .45)),
                             Image.new("RGB", (w, h), DARK), .3)
        bar = Image.new("RGB", (w, h), th.window)
        bar.paste(im, (0, 0), drawn(th, (w, h), DARK, lambda p, ink: p.box((1, 1, w - 1, h - 1), 14, ink)))
        edge = drawn(th, (w, h), mix(th.window, th.text, .3), lambda p, ink: p.box((1, 1, w - 1, h - 1), 14, None, ink, 1.5))
        bar.paste(edge, (0, 0), edge)
        return bar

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
        im = self._ground(w, h)
        cut = lambda a, row: a + BETWEEN / 2 + 1 < ends[row] or row == len(ends) - 1     # not at the end of a row
        seams = [[self._xy(a, row * self.thick + 14), self._xy(a, (row + 1) * self.thick - 14)]
                 for a, row in lines if cut(a, row)]
        seams += [[self._xy(14, row * self.thick), self._xy((h if self.upright else w) - 14, row * self.thick)]
                  for row in range(1, len(ends))]
        knobs = [self._spot(n, (UPRIGHT if self.upright else LYING)[0])
                 for n in self.fields if pages[n // 4][1]["lanes"][n % 4].strip()]
        boxes = [(self._box(n), 7) for n in self.fields if pages[n // 4][1]["buttons"][n % 4] not in ("", "none")]
        boxes += [(places[name], 9) for name in ("creator", "audience", "mute")]

        def lay(colour, alpha, draw):
            one = drawn(th, (w, h), colour, draw, alpha)
            im.paste(one, (0, 0), one)
        lay(DARK, .6, lambda p, ink: [p.disc(x, y, RING, ink) for x, y in knobs] + [p.box(b, r, ink) for b, r in boxes])
        lay("#ffffff", .22, lambda p, ink: [p.box(b, r, None, ink, 1.5) for b, r in boxes]
            + [p.line(line, ink, 1.5) for line in seams] + [(
                p.arc(x, y, RING, 135, 405, ink, 4), p.arc(x, y, LEVEL, 105, 255, ink, 4.5),
                p.arc(x, y, LEVEL, -75, 75, ink, 4.5)) for x, y in knobs])
        mid = lambda name: ((places[name][0] + places[name][2]) / 2, (places[name][1] + places[name][3]) / 2)

        def symbol(name, colour, draw, size=1.0, left=0):
            one, (x, y) = drawn(th, (54, 54), colour, draw), mid(name)
            n = round(54 * size)
            one = one.resize((n, n), Image.NEAREST if th.shape == "pixel" else Image.LANCZOS)
            im.paste(one, (round(x - n / 2 - left), round(y - n / 2)), one)
        symbol("creator", INK, lambda p, ink: D.one_person(p, 27, 20, ink), .7, 4)
        symbol("audience", INK, lambda p, ink: D.group(p, 27, 20, ink, "#000000"), .66, 3)
        symbol("mute", INK, lambda p, ink: D.speaker(p, 27, 27, ink, "#000000"), .9)
        symbol("mute", th.accent, lambda p, ink: p.line([(11, 41), (43, 13)], ink, 3), .9)
        symbol("lock", th.accent, lambda p, ink: D.padlock(p, 27, 25, ink))
        symbol("form", INK, lambda p, ink: D.shapes(p, 27, 27, ink), .9)
        self.image = ImageTk.PhotoImage(im, master=self)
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
        knob = (UPRIGHT if self.upright else LYING)[0]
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
                        put((x, y), self.picture(page["icons"][c], "gone" if off == 3 else "", 24))
            if page["buttons"][c] not in ("", "none"):
                x0, y0, x1, y1 = self._box(n)
                x, y = (x0 + x1) / 2, (y0 + y1) / 2
                said = (here.get("texts") or [""] * 4)[c]
                if said.isdigit():               # how many are watching
                    self.create_text(x, y, text=said, font=self.th.font(9, "bold"), fill="#46dc6e", tags="live")
                elif page["button_icons"][c]:
                    put((x, y), self.picture(page["button_icons"][c], (here.get("looks") or [""] * 4)[c], 20))
                else:
                    self.create_text(x, y, text=str(c + 1), font=self.th.font(11, "bold"),
                                     fill="#5c5c66" if dark else "#d8d8e0", tags="live")
                if red:
                    self._mark((x0, y0, x1, y1), D.RED, 7)
        places = self._places()[0]
        if self.heard is not None:
            x0, y0, x1, y1 = places[("creator", "audience")[self.heard]]
            put((x1 - 10, y0 + 11), self.small_phones)
        if self.mix is not None:
            self._mark(places[("creator", "audience")[self.mix]], self.th.accent)
        if s["all"]:
            self._mark(places["mute"], D.RED)
