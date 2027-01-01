"""livelink.py — connects the locked editor window with the running software.

A unix socket in $XDG_RUNTIME_DIR, one JSON value per line. The software sends its state about 20
times a second (Server.state plus measured levels), the window sends what was clicked. Nothing is
measured while no window is connected. The device loop only sets `state` and empties `q`.
"""
import json
import math
import os
import queue
import select
import socket
import threading
import time

RATE = 0.05
STAYS = 0.2          # a window that only leaves a message is gone by then: nothing is measured for it


def path():
    """None without a private runtime folder: then there is no link."""
    rt = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(rt, "hercules-stream.sock") if rt else None


def bar(peak, percent=100):
    """Peak 0..1 behind a volume -> bar 0..100 for -60..0 dB. The device takes 40.28 * log10 as dB."""
    if not peak or peak <= 0 or percent <= 0:
        return 0
    db = 20 * math.log10(peak) + 40.28 * math.log10(min(100, percent) / 100)
    return max(0, min(100, round((db + 60) / 0.6)))


class Server(threading.Thread):
    def __init__(self, meter, log=lambda *a: None):
        """meter() starts measuring: an object with peaks() -> 4 values 0..1 or None, and stop()."""
        super().__init__(daemon=True)
        self.meter, self.log = meter, log
        self.q = queue.Queue()                   # lists from the window, see _Daemon.remote
        self.state = None                        # dict: page, vol, muted, red, all, mix, head
        self.wanted = False                      # is a window connected?
        self.page = None                         # [page, number of pages], for windows that only follow it
        self.pages = ()                          # more pages than the one on the device, ["show", [0, 2]]
        self.end = threading.Event()
        self.sock = None
        try:
            if path():
                try:
                    os.unlink(path())            # left over; only one software runs at a time
                except FileNotFoundError:
                    pass
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.bind(path())
                os.chmod(path(), 0o600)
                self.sock.listen(4)
        except OSError as e:
            log("LINK not available: %r", e)
            self.sock = None

    def _read(self, conn, client):
        """False when the window is gone."""
        try:
            data = conn.recv(4096)
        except OSError:
            return False
        client["rest"] += data
        *lines, client["rest"] = client["rest"].split(b"\n")
        for line in lines:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, list) and len(msg) >= 2:
                if msg[0] == "show":
                    if isinstance(msg[1], list):
                        self.pages = tuple(p for p in msg[1][:16] if type(p) is int and p >= 0)
                    continue
                if msg[0] == "follow":           # the settings: no levels, only {"page", "pages"}
                    client["told"] = None, 0
                    continue
                if msg[0] == "button" and len(msg) > 2:
                    key = str(msg[1]), msg[3] if len(msg) > 3 and type(msg[3]) is int else None
                    (client["held"].add if msg[2] == "press" else client["held"].discard)(key)
                self.q.put(msg)
        return bool(data) and len(client["rest"]) < 4096

    def message(self, peaks):
        """peaks(page) with None = the page on the device."""
        def bars(s, page):
            return [None if not v else [bar(p, x) if not m >> k & 1 else 0 for k, x in enumerate(v)]
                    for p, v, m in zip(peaks(page), s["vol"], s["muted"])]
        s = dict(self.state)
        s["bars"] = bars(s, None)
        s["more"] = {str(p): dict(m, bars=bars(m, p)) for p, m in (s.get("more") or {}).items()}
        return json.dumps(s, separators=(",", ":")).encode() + b"\n"

    def run(self):
        if not self.sock:
            return
        clients, meter, due = {}, None, 0
        try:
            while not self.end.is_set():
                ready, _, _ = select.select([self.sock] + list(clients), [], [], RATE)
                gone = []
                for s in ready:
                    if s is self.sock:
                        conn, _ = s.accept()
                        conn.setblocking(False)
                        clients[conn] = {"rest": b"", "held": set(), "since": time.monotonic()}
                    elif not self._read(s, clients[s]):
                        gone.append(s)
                for c, v in clients.items():
                    if "told" in v and self.page and (v["told"][0] != self.page or time.monotonic() - v["told"][1] > 1):
                        v["told"] = list(self.page), time.monotonic()
                        try:
                            c.send(json.dumps(dict(zip(("page", "pages"), self.page))).encode() + b"\n")
                        except BlockingIOError:
                            pass
                        except OSError:
                            gone.append(c)
                here = [c for c in clients if "told" not in clients[c] and time.monotonic() - clients[c]["since"] > STAYS]
                self.wanted = bool(here)
                if self.wanted and meter is None:
                    meter = self.meter()
                if meter and self.state and time.monotonic() >= due:
                    due = time.monotonic() + RATE
                    text = self.message(meter.peaks)
                    for c in here:               # sending to one that has just left would lose its message
                        try:
                            if c.send(text) != len(text):
                                gone.append(c)
                        except BlockingIOError:  # the window is busy: it gets the next one
                            pass
                        except OSError:
                            gone.append(c)
                for c in set(gone):
                    for name, page in clients.pop(c)["held"]:      # closed with a button held down
                        self.q.put(["button", name, "release"] + ([] if page is None else [page]))
                    c.close()
                if meter and all("told" in v for v in clients.values()):
                    self.pages = ()
                    meter.stop()
                    meter = None
        except Exception as e:                   # never costs the sound
            self.log("LINK ended: %r", e)
        finally:
            self.wanted = False
            if meter:
                meter.stop()
            for c in clients:
                c.close()
            self.sock.close()
            try:
                os.unlink(path())
            except OSError:
                pass

    def stop(self):
        self.end.set()


class Client:
    """The side of the window. No call waits."""

    def __init__(self):
        self.sock, self.rest, self.tried, self.last = None, b"", 0, 0

    def poll(self):
        """The newest state, None = nothing new. `connected` tells whether there is a connection."""
        if self.sock is None:
            if time.monotonic() - self.tried < 1 or not path():
                return None
            self.tried = time.monotonic()
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.setblocking(False)
            try:
                s.connect(path())
            except OSError:
                s.close()
                return None
            self.sock, self.rest, self.last = s, b"", time.monotonic()
        try:
            while True:
                data = self.sock.recv(65536)
                if not data:
                    self.close()
                    return None
                self.rest += data
        except BlockingIOError:
            pass
        except OSError:
            self.close()
            return None
        *lines, self.rest = self.rest.split(b"\n")
        if not lines:
            return None
        self.last = time.monotonic()
        try:
            return json.loads(lines[-1])
        except ValueError:
            return None

    @property
    def connected(self):
        return self.sock is not None and time.monotonic() - self.last < 2

    def send(self, *msg):
        if self.sock:
            try:
                self.sock.send(json.dumps(msg).encode() + b"\n")
            except BlockingIOError:
                pass
            except OSError:
                self.close()

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None


def selftest():
    """Offline: both sides over a real socket in a temporary folder."""
    import tempfile
    old = os.environ.get("XDG_RUNTIME_DIR")
    log = []

    class Meter:
        def peaks(self, page): return [1.0, 0.1, None, 1.0] if page is None else [0.1] * 4
        def stop(self): log.append("stop")

    def until(what):
        end = time.monotonic() + 3
        while time.monotonic() < end:
            got = what()
            if got:
                return got
            time.sleep(.01)
    with tempfile.TemporaryDirectory() as d:
        os.environ["XDG_RUNTIME_DIR"] = d
        try:
            s = Server(lambda: log.append("start") or Meter())
            s.state = {"page": 1, "vol": [[100, 0], [100], None, [100, 100]], "muted": [0, 0, 0, 2],
                       "more": {0: {"vol": [None, None, None, [100]], "muted": [0] * 4}}}
            s.start()
            time.sleep(.1)
            ok = not log and os.stat(path()).st_mode & 0o777 == 0o600
            c = Client()                         # only a message: nothing is measured
            c.poll()
            c.send("page", 3)
            c.close()
            ok = ok and s.q.get(timeout=3) == ["page", 3]
            f = Client()                         # the settings follow the page: nothing is measured either
            f.poll()
            f.send("follow", 1)
            s.page = [0, 2]
            ok = ok and until(f.poll) == {"page": 0, "pages": 2}
            s.page = [1, 2]
            ok = ok and until(f.poll) == {"page": 1, "pages": 2}
            f.send("page", 0)
            ok = ok and s.q.get(timeout=3) == ["page", 0]
            time.sleep(STAYS * 2)
            ok = ok and not log and not s.wanted
            c = Client()
            m = until(c.poll)
            ok = ok and m and m["page"] == 1 and m["bars"] == [[100, 0], [67], None, [100, 0]] and c.connected
            ok = ok and m["more"]["0"]["bars"] == [None, None, None, [67]]
            c.send("show", [0, 2, "x", -1])
            ok = ok and until(lambda: s.pages == (0, 2))
            c.send("button", "act1", "press")
            ok = ok and s.q.get(timeout=3) == ["button", "act1", "press"]
            c.send("button", "act2", "press", 2)
            ok = ok and s.q.get(timeout=3) == ["button", "act2", "press", 2]
            c.close()                            # with the buttons held: they are let go; the other one stays
            ok = ok and sorted((s.q.get(timeout=3) for _ in range(2)), key=str) == [
                ["button", "act1", "release"], ["button", "act2", "release", 2]]
            ok = ok and until(lambda: log == ["start", "stop"] and not s.wanted)
            for i in range(5):                   # there is a state now, messages still arrive
                c = Client()
                c.poll()
                c.send("obs", i)
                c.close()
                ok = ok and s.q.get(timeout=3) == ["obs", i]
            ok = ok and until(f.poll) == {"page": 1, "pages": 2}
            f.close()
            s.stop()
            s.join(3)
            ok = ok and not os.path.exists(path()) and Client().poll() is None
        except (OSError, queue.Empty) as e:
            print("  link: %r" % e)
            ok = False
        finally:
            os.environ.pop("XDG_RUNTIME_DIR")
            if old is not None:
                os.environ["XDG_RUNTIME_DIR"] = old
    ok = bool(ok) and bar(1, 50) == 80 and bar(0) == 0
    print("  link: state, clicks, held button, end: %s" % ("OK" if ok else "FAIL"))
    return ok
