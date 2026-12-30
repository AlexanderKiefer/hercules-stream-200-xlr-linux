"""levels.py — remembers the track levels, because the Stream 200 XLR forgets them without power.

Seen on 2026-12-30: untouched after the PC was switched on, the shown tracks stood at 85 % (creator) and 71 %
(audience). After the next loss of power only the microphone differed from what was saved, so Optical, Music
and Aux start at 0 for the creator. FACTORY means "has just got its power", it is never saved. The last
levels are also put back when the device was connected anew since the last time, because a knob may have
been turned before the software ran. Turned while only the software was closed: then the device is right.
"""
import json
import os
import time

import paths

N = 8
FACTORY = (85, 85, 0, 85, 85, 85, 0, 0), (71,) * N                 # creator, audience
REST_S = 2.0                                   # a level is saved when it has stopped moving
SAME_S = 10                                    # the clock may be corrected while the PC starts


def path():
    return os.path.join(os.path.dirname(paths.default_config()), "levels.json")


def fresh(levels):
    """The device has just got its power."""
    return all(abs(v - f) <= 1 for mix, start in zip(levels, FACTORY) for v, f in zip(mix, start))


def load():
    """((creator, audience), time of the connection), (None, None) without a usable file."""
    try:
        with open(path(), encoding="utf-8") as f:
            d = json.load(f)
        lv = tuple(tuple(d[k]) for k in ("creator", "audience"))
        if all(len(m) == N and all(type(v) is int and 0 <= v <= 100 for v in m) for m in lv) and not fresh(lv):
            return lv, float(d.get("connected") or 0)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None, None


class Memory:
    """follow() is called by the device loop with the levels of every telemetry frame."""

    def __init__(self, mutes, connected_seconds=None, log=lambda *a: None):
        self.mutes, self.log = mutes, log
        self.connected = 0 if connected_seconds is None else round(time.time() - connected_seconds)
        self.saved, self.noted = load()        # noted = the connection in the file
        self.anew = bool(self.saved and self.connected and abs(self.connected - self.noted) > SAME_S)
        self.seen, self.moved, self.busy, self.tries = None, 0, 0, 0

    def follow(self, levels, now=None):
        now = time.monotonic() if now is None else now
        if levels != self.seen:
            self.seen, self.moved = levels, now
        if now < self.busy:                    # what was put back is still on its way
            return
        if self.saved and (self.anew or fresh(levels)):
            if self.tries < 3:                 # a device that does not take them is left alone
                self._back(levels)
            self.anew, self.busy, self.tries = False, now + 4, self.tries + 1
        elif now - self.moved >= REST_S and not fresh(levels):
            self.tries = 0
            if levels != self.saved or self.connected != self.noted:
                self._save(levels)

    def _back(self, levels):
        self.log("LEVELS back to creator %s audience %s", *self.saved)
        for t in range(N):
            want = [s[t] if abs(s[t] - n[t]) > 1 else None for s, n in zip(self.saved, levels)]
            if want != [None, None]:
                self.mutes.level(t, *want)

    def _save(self, levels):
        self.saved, self.noted = levels, self.connected
        try:
            os.makedirs(os.path.dirname(path()), exist_ok=True)
            with open(path() + ".new", "w", encoding="utf-8") as f:
                json.dump({"creator": levels[0], "audience": levels[1], "connected": self.connected}, f)
            os.replace(path() + ".new", path())
        except OSError as e:
            self.log("LEVELS not saved: %s", e)


def selftest():
    import tempfile
    global path
    old, sent = path, []
    factory = FACTORY
    mine = ((0, 85, 85, 90, 60, 70, 85, 85), (80, 71, 71, 71, 50, 71, 71, 71))
    turned = ((0,) + mine[0][1:3] + (40,) + mine[0][4:], mine[1])

    class M:
        def level(self, t, c, a):
            sent.append((t, c, a))
    want = [(t, *(v if v != f else None for v, f in zip(now, start)))
            for t, (now, start) in enumerate(zip(zip(*mine), zip(*FACTORY)))]
    want = [w for w in want if w[1:] != (None, None)]
    with tempfile.TemporaryDirectory() as d:
        path = lambda: os.path.join(d, "levels.json")
        try:
            m = Memory(M(), 100)               # first use: nothing to put back, factory is not saved
            m.follow(factory, 0)
            m.follow(factory, 9)
            ok = not sent and load() == (None, None)
            m.follow(turned, 10)
            m.follow(mine, 11)                 # still moving
            ok = ok and load()[0] is None
            m.follow(mine, 13.1)
            ok = ok and load()[0] == mine and not sent
            same = ((50,) * N,) * 2            # all equal is a choice, too
            m.follow(same, 14)
            m.follow(same, 17)
            ok = ok and load()[0] == same and not sent
            m = Memory(M(), 100)               # software started again: the device is right
            m.follow(turned, 0)
            m.follow(turned, 3)
            ok = ok and not sent and load()[0] == turned
            m.follow(mine, 4)
            m.follow(mine, 7)
            m = Memory(M(), 5)                 # the PC was off, one knob is turned already
            m.follow((factory[0], (72,) + factory[1][1:]), 0)
            ok = ok and sent == want
            m.follow(factory, 1)               # only once, and nothing is saved meanwhile
            ok = ok and sent == want and load()[0] == mine
            m.follow(mine, 5)
            m.follow(mine, 8)
            ok = ok and sent == want and load()[0] == mine
            m.follow(factory, 20)              # power lost while running
            ok = ok and sent == want * 2
            with open(path(), "w") as f:
                f.write('{"creator": [1], "audience": "x"}')
            ok = ok and load() == (None, None)
        finally:
            path = old
    print("  levels: remembered, put back once, factory never saved: %s" % ("OK" if ok else "FAIL"))
    return ok
