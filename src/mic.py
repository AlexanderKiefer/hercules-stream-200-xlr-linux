"""mic.py — the settings of the XLR microphone: gain, type, noise gate, compressor, limiter, equalizer.

The device works on the voice by itself, the PC only tells it how: 12 op-0x03 frames, one per band of the
equalizer, and one op-0x04 frame. Offsets and ranges were read from the Windows software while each control
was moved (2026-12-30). It forgets them without power, so the software sends them at every start.

mic.json: "now" = what the device has, "template" = where that came from, "own" = saved by the user.
"""
import cmath
import copy
import json
import math
import os
import struct

import paths

RANGES = {"gate": ((-100, -32), (1, 250), (1, 250)),                          # threshold dB, attack, release ms
          "comp": ((-40, 0), (1, 10), (1, 250), (1, 250), (0, 18)),           # threshold, ratio, attack, release, bias
          "limit": ((-30, 0), (1, 250), (1, 250))}
OFFSETS = {"gate": (20, 24, 28), "comp": (32, 36, 44, 48, 52), "limit": (76, 80, 84)}
GAIN = 0, 24                                   # dB, whole numbers
BANDS = 12
FREQ, Q, BOOST = (20, 20000), (.1, 10), (-15, 15)
OFF, HIGH_PASS, LOW_PASS, PEAK, LOW_SHELF, HIGH_SHELF = range(6)
IDLE = 31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 12000, 16000, 20000     # frequency of an unused band
COMMIT = bytes.fromhex("28000000010400000000000001000000000300000000000000000000" + "00" * 12)

# type 0 = dynamic, 1 = dynamic with the Hercules pre-amp, 2 = condenser. The device only gets "48 V or not"; the
# button on the back must be pressed, too
STANDARD = {"type": 1, "gain": 0, "gate": [-66, 1, 100], "comp": [-12, 4, 1, 100, 5], "limit": [-6, 1, 60],
            "eq": [[HIGH_PASS, 30, .8, -.2], [LOW_PASS, 12988, .8, -2.9]]}
SOUND = "gate", "comp", "limit", "eq"          # a template never changes type and gain
TEMPLATES = {
    "Standard": {k: STANDARD[k] for k in SOUND},
    "Radio, bright": {"gate": [-52, 5, 100], "comp": [-32, 7, 5, 100, 14], "limit": [-15, 1, 60],
                      "eq": [[HIGH_PASS, 70, .8, 0], [PEAK, 320, 1, -2], [HIGH_SHELF, 6000, .8, 3]]},
    "Radio, dark": {"gate": [-52, 3, 100], "comp": [-32, 7, 5, 100, 14], "limit": [-15, 1, 60],
                    "eq": [[HIGH_PASS, 50, .8, 0], [LOW_SHELF, 160, .8, 3], [PEAK, 350, 1, -2]]},
    "Natural, bright": {"gate": [-56, 3, 100], "comp": [-15, 4, 1, 100, 5], "limit": [-6, 1, 60],
                        "eq": [[HIGH_PASS, 70, .8, 0], [PEAK, 4000, 1, 2]]},
    "Natural, dark": {"gate": [-66, 1, 100], "comp": [-10, 3, 1, 100, 5], "limit": [-6, 1, 140],
                      "eq": [[HIGH_PASS, 50, .8, 0], [LOW_SHELF, 180, .8, 2]]},
    "fifine AM8T (30 cm)": {"gate": [-42, 1, 100], "comp": [-24, 4, 1, 100, 11], "limit": [-6, 1, 60],
                            "eq": STANDARD["eq"]},
    "No effects": {"gate": [-100, 1, 1], "comp": [0, 1, 1, 100, 0], "limit": [0, 1, 60], "eq": []}}


def path():
    return os.path.join(os.path.dirname(paths.default_config()), "mic.json")


def _number(v, low, high):
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ValueError("not a number: %r" % (v,))
    return max(low, min(high, v))


def clean(d, keys=("type", "gain") + SOUND):
    """The same settings with every value in its range. ValueError if they are not settings."""
    try:
        out = {}
        for k in keys:
            if k == "type":
                out[k] = round(_number(d[k], 0, 2))
            elif k == "gain":
                out[k] = round(_number(d[k], *GAIN))
            elif k == "eq":
                out[k] = [[int(_number(b[0], OFF, HIGH_SHELF)), _number(b[1], *FREQ), _number(b[2], *Q),
                           _number(b[3], *BOOST)] for b in d[k][:BANDS]]
            else:
                if len(d[k]) != len(RANGES[k]):
                    raise ValueError(k)
                out[k] = [round(_number(v, *r)) for v, r in zip(d[k], RANGES[k])]
        return out
    except (KeyError, IndexError, TypeError) as e:
        raise ValueError("no microphone settings: %r" % e) from e


def load():
    """(settings, name of the template, {name: own template}). Always usable."""
    now, name, own = copy.deepcopy(STANDARD), "Standard", {}
    try:
        with open(path(), encoding="utf-8") as f:
            d = json.load(f)
        for k, v in (d.get("own") or {}).items():
            try:
                own[k] = clean(v, SOUND)
            except ValueError:
                pass
        now = clean(d["now"])
        name = d.get("template") if d.get("template") in {**TEMPLATES, **own} else "Standard"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return now, name, own


def save(now, name, own):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path() + ".new", "w", encoding="utf-8") as f:
        json.dump({"now": now, "template": name, "own": own}, f, indent=1)
    os.replace(path() + ".new", path())


def frames(s):
    """The 13 frames for the device, byte 6 (the running number) is left 0."""
    points = s["eq"] + [[OFF, f, s["eq"][-1][2] if s["eq"] else 1.414, 0] for f in IDLE[len(s["eq"]):]]
    out = []
    for n, (kind, freq, q, boost) in enumerate(points):
        b = bytearray(88)
        struct.pack_into("<I2B", b, 0, 88, 1, 3)
        struct.pack_into("<2I", b, 12, 0x400 if n else 0x7fff, s["gain"])     # which fields count
        for k, at in OFFSETS.items():
            for o, v in zip(at, s[k]):
                struct.pack_into("<f", b, o, v)
        struct.pack_into("<I", b, 40, 1)
        b[56], b[58] = n, kind
        struct.pack_into("<3f", b, 60, freq, q, boost)
        struct.pack_into("<I", b, 72, 1 if s["type"] else 0)
        out.append(bytes(b))
    return out + [COMMIT]


# ---- one knob instead of all values, as in the Windows software

def strength(kind, v):
    """0-100 % for the values of the gate, compressor or limiter."""
    low, high = RANGES[kind][0]
    part = (v[0] - low) / (high - low)
    return round(100 * (part if kind == "gate" else 1 - part))


def set_strength(kind, v, percent):
    low, high = RANGES[kind][0]
    v[0] = round(low + (high - low) * (percent if kind == "gate" else 100 - percent) / 100)
    if kind == "comp":
        v[4] = round(.18 * percent)


# ---- the curve of the equalizer

def curve(points, freqs, rate=48000):
    """dB at each frequency, from the usual filter formulas (Audio EQ Cookbook)."""
    total = [0.0] * len(freqs)
    waves = [(math.cos(w), math.sin(w), math.cos(2 * w), math.sin(2 * w))
             for w in (2 * math.pi * f / rate for f in freqs)]
    for kind, f0, q, boost in points:
        if kind == OFF:
            continue
        w = 2 * math.pi * f0 / rate
        c, al, A = math.cos(w), math.sin(w) / (2 * q), 10 ** (boost / 40)
        if kind == PEAK:
            num, den = (1 + al * A, -2 * c, 1 - al * A), (1 + al / A, -2 * c, 1 - al / A)
        elif kind in (HIGH_PASS, LOW_PASS):
            s = 1 if kind == HIGH_PASS else -1
            num, den = ((1 + s * c) / 2, -s - c if s > 0 else 1 - c, (1 + s * c) / 2), (1 + al, -2 * c, 1 - al)
        else:
            s, r = (1 if kind == LOW_SHELF else -1), 2 * math.sqrt(A) * al
            num = (A * (A + 1 - s * (A - 1) * c + r), s * 2 * A * (A - 1 - s * (A + 1) * c),
                   A * (A + 1 - s * (A - 1) * c - r))
            den = (A + 1 + s * (A - 1) * c + r, -s * 2 * (A - 1 + s * (A + 1) * c), A + 1 + s * (A - 1) * c - r)
        for i, (c1, s1, c2, s2) in enumerate(waves):
            n, d = (((v[0] + v[1] * c1 + v[2] * c2) ** 2 + (v[1] * s1 + v[2] * s2) ** 2) for v in (num, den))
            total[i] += 10 * math.log10(max(n, 1e-12) / max(d, 1e-12))
    return total


# ---- which tones arrive, for the bars behind the curve

BARS, BLOCK, RATE = 40, 4096, 48000            # bars from 20 Hz to 20 kHz, samples for one look
_window = [.5 - .5 * math.cos(2 * math.pi * i / BLOCK) for i in range(BLOCK)]
_turns = [cmath.exp(-2j * math.pi * i / BLOCK) for i in range(BLOCK // 2)]
_edges = [round(20 * 1000 ** (i / BARS) * BLOCK / RATE) for i in range(BARS + 1)]


def _fft(a):
    n = len(a)
    if n == 1:
        return a
    even = _fft(a[::2])
    odd = [t * v for t, v in zip(_turns[::BLOCK // n], _fft(a[1::2]))]
    return [u + v for u, v in zip(even, odd)] + [u - v for u, v in zip(even, odd)]


def spectrum(samples):
    """dB per bar for BLOCK samples of -1..1; a full sine wave is 0 dB."""
    v = [s * w for s, w in zip(samples, _window)]
    half = BLOCK // 2                              # two real values in one complex number: half the work
    z = _fft([complex(a, b) for a, b in zip(v[::2], v[1::2])])
    power = []
    for k in range(half):
        a, b = z[k], z[-k].conjugate()
        power.append(abs((a + b) / 2 - 1j * (a - b) / 2 * _turns[k]) ** 2)
    scale = 1 / (1.5 * (BLOCK / 4) ** 2)
    return [10 * math.log10(sum(power[a:max(b, a + 1)]) * scale + 1e-12) for a, b in zip(_edges, _edges[1:])]


def selftest():
    import tempfile
    from stream200 import MIC_INIT_PACKETS
    global path
    old, ok = path, True
    captured = [bytearray.fromhex(p) for p in MIC_INIT_PACKETS[:13]]
    for p in captured:
        p[6] = 0
    ok = [bytes(p) for p in captured] == frames(clean(STANDARD)) and ok       # as recorded, byte by byte
    ok = all(clean(t, SOUND) == t for t in TEMPLATES.values()) and ok
    # recorded on 2026-12-30: 1 = -52 dB ... at 80 % the compressor has -32 dB and 14 dB
    v = [0, 1, 1, 100, 0]
    set_strength("comp", v, 80)
    ok = v == [-32, 1, 1, 100, 14] and strength("comp", v) == 80 and ok
    g, li = [0, 1, 100], [0, 1, 60]
    set_strength("gate", g, 50)
    set_strength("limit", li, 20)
    ok = g[0] == -66 and li[0] == -6 and strength("gate", g) == 50 and strength("limit", li) == 20 and ok
    wild = dict(STANDARD, gain=99, gate=[-500, 0, 9999], eq=[[9, 1, 99, -99]] * 20)
    c = clean(wild)
    ok = c["gain"] == 24 and c["gate"] == [-100, 1, 250] and c["eq"] == [[5, 20, 10, -15]] * 12 and ok
    for bad in ({}, dict(STANDARD, gate=[1]), dict(STANDARD, eq=[[1]]), dict(STANDARD, gain=float("nan")), [], None):
        try:
            clean(bad)
            ok = False
        except ValueError:
            pass
    volts = [frames(dict(STANDARD, type=t)) for t in (0, 1, 2)]
    ok = volts[1] == volts[2] != volts[0] and ok
    d = [round(x, 1) for x in curve([[PEAK, 1000, 1, 6]], (20, 1000, 20000))]
    ok = d[1] == 6 and abs(d[0]) < .1 and abs(d[2]) < .1 and ok
    ok = abs(curve([[HIGH_PASS, 100, .7071, 0]], (100,))[0] + 3) < .1 and ok
    ok = abs(curve([[LOW_PASS, 1000, .7071, 0]], (1000,))[0] + 3) < .1 and ok
    lo, hi = curve([[LOW_SHELF, 500, .8, 5]], (20, 20000)), curve([[HIGH_SHELF, 2000, .8, -5]], (20, 20000))
    ok = [round(x) for x in lo + hi] == [5, 0, 0, -5] and ok
    for f, amp, want in ((1000, 1, 0), (100, .1, -20), (12000, .01, -40)):
        bars = spectrum([amp * math.sin(2 * math.pi * f * i / RATE) for i in range(BLOCK)])
        top = bars.index(max(bars))
        ok = 20 * 1000 ** ((top - .3) / BARS) < f < 20 * 1000 ** ((top + 1.3) / BARS) and abs(max(bars) - want) < 1.5 and ok
    with tempfile.TemporaryDirectory() as folder:
        path = lambda: os.path.join(folder, "mic.json")
        try:
            ok = load() == (STANDARD, "Standard", {}) and ok
            mine = clean(dict(STANDARD, gain=7, type=0))
            save(mine, "Voice", {"Voice": {k: mine[k] for k in SOUND}})
            ok = load() == (mine, "Voice", {"Voice": {k: mine[k] for k in SOUND}}) and ok
            with open(path(), "w") as f:
                f.write('{"now": {"gain": "x"}, "own": {"a": 1}, "template": "gone"}')
            ok = load() == (STANDARD, "Standard", {}) and ok
        finally:
            path = old
    print("  microphone: frames as recorded, ranges, curve, tones, file: %s" % ("OK" if ok else "FAIL"))
    return ok
