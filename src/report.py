"""report.py — the text a user can add to a problem on GitHub.

It is public, so it is put together from what is known to be harmless and never by taking things out: a line of
the run log gets in only if it looks exactly like one of LINES, and of an error only its kind and number. Names
of programs, scenes, channels and people, messages, paths and addresses fit none of them. Nothing is sent from
here; the user sees the text, copies it and pastes it into the form.
"""
import builtins
import glob
import os
import platform
import re
import time

import paths

N = r"-?\d+(?:\.\d+)?"
LIST = r"[\[(][\d, ]*[\])]"
LINES = [re.compile(p) for p in (
    r"tray spawned pid \d+", r"waiting for a device", r"device found, waiting %s s until it has started" % N,
    r"WELCOME (?:window|message|None)", r"LIVE new configuration, page \d+", r"TRACKS " + LIST,
    r"STREAM200 daemon start pid=[0-9a-f]{4} pages=\d+ mapped_btn=\d+ mapped_dial=\d+ poll_hz=\d+",
    r"(?:STREAM200 daemon stop|STATS) polls=\d+ telemetry=\d+ events=\d+",
    r"PANEL background sent", r"PANEL page \d+ sent(?: in %s ms(?:, \d+ transfers %s ms, slowest %s ms)?)?" % (N, N, N),
    r"PANEL muted \[(?:'\d(?: creator| audience)?'(?:, )?)*\]",
    r"PANEL off in (?:begin|show|paint|mark): op[0-9a-f]{2} seq\d+ not acknowledged",
    r"DEVICE mute [0-9a-f]{4} (?:on|off)", r"DEVICE level track \d creator (?:\d+|None) audience (?:\d+|None)",
    r"DEVICE op[0-9a-f]{2} not acknowledged", r"LEVELS back to creator %s audience %s" % (LIST, LIST),
    r"(?:OBS|DISCORD|TWITCH) connected", r"OBS does not accept the password")]
ROUTE = re.compile(r"ROUTE #\d+ .* -> (Hercules_(?:System|Game|Chat|Music|Aux))(?: \(was on .*\))?")
ERROR = re.compile(r"(session ended|open failed|WELCOME failed|LINK ended|LINK not available|LINK click ignored"
                   r"|LIVE change ignored|PANEL unavailable|(?:LEVEL|MUTE|ROUTE) error|(?:MUTE|ROUTE) subscribe failed"
                   r"|LEVELS not saved|(?:OBS|DISCORD|TWITCH) not connected): (.*)")
KINDS = {n for n, v in vars(builtins).items() if isinstance(v, type) and issubclass(v, BaseException)} | {
    "USBError", "USBTimeoutError", "NoBackendError", "PanelError", "TclError", "TimeoutExpired", "CalledProcessError", "URLError",
    "HTTPError", "JSONDecodeError", "TOMLDecodeError", "SSLError", "gaierror", "UnidentifiedImageError", "Empty", "Closed", "Gone"}
KIND = "(?:%s)" % "|".join(sorted(KINDS, key=len, reverse=True))
FATAL = ("Aborted", "Bus error", "Floating-point exception", "Illegal instruction", "Segmentation fault")
DESKTOPS = ("KDE", "GNOME", "X-Cinnamon", "XFCE", "MATE", "LXQt", "COSMIC", "Hyprland", "sway", "gamescope", "Budgie", "Unity", "Pantheon")
SYSTEMS = ("steamos", "ubuntu", "linuxmint", "fedora", "cachyos", "bazzite", "arch", "debian", "nobara", "pop", "manjaro", "endeavouros",
           "opensuse-tumbleweed", "opensuse-leap", "nixos", "garuda", "zorin", "elementary", "kubuntu", "neon", "tuxedo", "gentoo", "void")
FIRST, LAST = 12, 60                             # lines kept of each run log


def kind(text):
    """Of an error only what Python and the system call it."""
    name, number = re.match(KIND + r"\b", text), re.search(r"\[Errno (\d{1,4})\]|^\w+\((\d{1,4})[,)]", text)
    return " ".join(([name[0]] if name else []) + (["number " + (number[1] or number[2])] if number else [])) or "…"


def line(text):
    """What of one line of a run log may go out, None for nothing."""
    m = re.fullmatch(r" {0,12}(\d{1,9}\.\d{3}) (.*)", text.rstrip("\n"))
    if not m:
        return None
    what = m[2]
    if any(p.fullmatch(what) for p in LINES):
        return "%s %s" % m.groups()
    if r := ROUTE.fullmatch(what):
        return "%s ROUTE a program -> %s" % (m[1], r[1])
    if r := ERROR.fullmatch(what):
        return "%s %s: %s" % (m[1], r[1], kind(r[2]))
    return None


def run_log(path):
    """The start and the end of a run log."""
    with open(path, encoding="utf-8", errors="replace") as f:
        every = [line(x[:2000]) for x in f]
    out = [x for x in every if x]
    if len(out) > FIRST + LAST:
        out[FIRST:-LAST] = ["… %d more lines" % (len(out) - FIRST - LAST)]
    return out + (["(%d lines left out, they can contain names)" % every.count(None)] if None in every else [])


def trace(path, most=25):
    """Where the software crashed: our files, line numbers, kinds of errors."""
    ours, out = {os.path.basename(p) for p in glob.glob(os.path.join(paths.SRC, "*.py"))}, []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for x in f:
                x = x.strip()[:2000]
                if m := re.match(r'File "([^"]*)", line (\d+)(?:,)? in ([A-Za-z_]\w*|<\w+>)$', x):
                    name = os.path.basename(m[1])
                    out.append("  %s:%s %s" % (name, m[2], m[3]) if name in ours else "  (library)")
                elif m := re.fullmatch(r"Fatal Python error: (.*)", x):
                    out.append("crash: " + (m[1] if m[1] in FATAL else "…"))
                elif m := re.match(r"(%s)(?::|$)" % KIND, x):
                    out.append("error: " + kind(x))
    except OSError:
        pass
    return [x for i, x in enumerate(out) if x != "  (library)" or not i or out[i - 1] != x][-most:]


def _release(path="/etc/os-release"):
    got = {}
    try:
        with open(path, encoding="utf-8") as f:
            for x in f:
                k, _, v = x.strip().partition("=")
                got[k] = v.strip("\"'")
    except (OSError, ValueError):
        pass
    name, version = got.get("ID", ""), re.match(r"\d[\d.]{0,15}", got.get("VERSION_ID") or got.get("BUILD_ID") or "")
    return (name if name in SYSTEMS else "other") + (" " + version[0] if version else "")


def _plugged(root="/sys/bus/usb/devices"):
    """The product numbers of the Hercules devices at this PC."""
    out = []
    for d in sorted(glob.glob(os.path.join(root, "*"))):
        try:
            got = [open(os.path.join(d, n), encoding="ascii").read().strip() for n in ("idVendor", "idProduct", "bcdDevice")]
        except (OSError, ValueError):
            continue
        if got[0] == "06f8" and all(re.fullmatch(r"[0-9a-f]{4}", x) for x in got):
            out.append("06f8:%s, version %s" % tuple(got[1:]))
    return out


def facts(pages=0):
    """[(name, value)] about the software and the PC."""
    import actions
    import audio
    import daemonctl
    import discord
    import i18n
    import obs
    import twitch
    from ui import VERSION
    try:
        sound = re.search(r"PipeWire (\d+[\d.]*)", audio._pactl("info"))
    except Exception:                            # no sound server: that is worth knowing, too
        sound = None
    desk = [d for d in DESKTOPS if d.lower() in os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")]
    session = os.environ.get("XDG_SESSION_TYPE", "")
    kernel = re.match(r"\d+\.\d+(?:\.\d+)?", platform.release())
    plugins = [n for n, m in (("OBS", obs), ("Discord", discord), ("Twitch", twitch)) if m.load().get("on")]
    state = {"active": "running with the device", "idle": "running, no device"}.get(daemonctl.device_state(), "not running")
    return [("Version", VERSION if re.fullmatch(r"dev|\d+\.\d+\.\d+(-beta\.\d+)?", VERSION) else "other"),
            ("System", _release()),
            ("Desktop", " ".join(desk + [session if session in ("wayland", "x11") else ""]).strip() or "other"),
            ("Kernel", kernel[0] if kernel else "?"), ("PipeWire", sound[1] if sound else "not found"),
            ("Device", "; ".join(_plugged()) or "not plugged in"), ("Software", state),
            ("AppImage", "yes" if os.environ.get("APPIMAGE") else "no"), ("Language", i18n.language() if hasattr(i18n, "language") else "?"),
            ("Pages", str(int(pages))), ("Plugins", ", ".join(plugins) or "none"),
            ("May press keys", "yes" if os.access(actions.UINPUT, os.W_OK) else "no")]


def text(pages=0, logs=None):
    """The whole report."""
    logs = logs or paths.LOGS
    out = ["%s: %s" % f for f in facts(pages)]
    runs = sorted(glob.glob(os.path.join(logs, "ui-[0-9]*.log")))[-2:]
    for title, path in zip(("Log", "Log of the run before"), reversed(runs)):
        try:
            out += ["", title, *run_log(path)]
        except OSError:
            pass
    for name in ("crash.log", "configui.err", "tray.err", "welcome.err"):
        got = trace(os.path.join(logs, name))
        if got:
            when = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(os.path.join(logs, name))))
            out += ["", "%s, last changed %s" % (name, when), *got]
    return "\n".join(out) + "\n"


SECRETS = ("Kim", "SECRET", "192.168", "fe80", "hunter2", "/home", "@", "Wow", "Café")


def selftest():
    import tempfile
    bad = ["ROUTE #7 Kim's SECRET game -> Hercules_Game", "ROUTE #7 Kim again -> Hercules_Chat (was on alsa_SECRET)",
           "ROUTE #7 Kim -> SECRET_sink", "session ended: USBError(19, 'SECRET /home/Kim')", "open failed: [Errno 13] /home/Kim",
           "OBS has no scene:Kim SECRET", "OBS Kim's Café", "OBS connected to 192.168.0.2", "DISCORD hunter2", "DISCORD Kim connected",
           "TWITCH refused: Kim@example.com", "OBS not connected: SECRETError", "LINK ended: KimSECRET('/home/Kim')",
           "WELCOME Kim", "PANEL page 0 sent in 3 ms Kim", "TRACKS ['Kim']", "PANEL muted ['Kim']", "Kim", "LEVEL error: Kim: [Errno 2] '/home/Kim'",
           "WORKER mute ('Kim',) done in 3ms", "MUTE error: hunter2(12)", "STATS SECRET=3", "DEVICE mute 0101 on\u2028Kim"]
    good = ["STREAM200 daemon start pid=e054 pages=2 mapped_btn=12 mapped_dial=5 poll_hz=50", "TRACKS [0, 3, 5, 4]",
            "PANEL page 0 sent in 238 ms, 32 transfers 236 ms, slowest 53 ms", "PANEL muted ['1 audience', '2']", "DEVICE mute 0101 off",
            "LEVELS back to creator (78, 85, 0) audience (71, 71)", "DEVICE level track 3 creator 82 audience None", "WELCOME None"]
    ok = all(line("   12.345 " + g) == "12.345 " + g for g in good)
    ok = ok and line("1.000 " + bad[3]) == "1.000 session ended: USBError number 19" and line("1.000 " + bad[4]).endswith("failed: number 13")
    ok = ok and line("1.000 " + bad[0]) == "1.000 ROUTE a program -> Hercules_Game" and line("Kim") is None
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "ui-20270102-000000.log"), "w", encoding="utf-8") as f:
            f.writelines("    1.000 %s\n" % x for x in bad + good * 20)
        with open(os.path.join(d, "crash.log"), "w", encoding="utf-8") as f:
            f.write('Fatal Python error: Bus error\n\nCurrent thread 0x1 (most recent call first):\n  File "/home/Kim/ui.py", line 7 in main\n'
                    '  File "/home/Kim/SECRET.py", line 8 in Kim\nFatal Python error: Kim\nKimError: hunter2\nOSError: [Errno 5] /home/Kim\nSECRET\n')
        os.environ["APPIMAGE"], old = "/home/Kim/SECRET.AppImage", os.environ.get("APPIMAGE")
        try:
            got = text(2, d)
        finally:
            os.environ.pop("APPIMAGE") if old is None else os.environ.update(APPIMAGE=old)
        found = [s for s in SECRETS if s in got]
        ok = ok and not found and "crash: Bus error" in got and "ui.py:7 main" in got and "error: OSError number 5" in got
        ok = ok and "lines left out" in got and "more lines" in got and len(got) < 20000
        with open(os.path.join(d, "os"), "w") as f:
            f.write('ID=kim\nNAME="SECRET"\nVERSION_ID="27 Kim"\n')
        ok = ok and _release(os.path.join(d, "os")) == "other 27" and not _plugged(d)
    print("  report: only what is known to be harmless: %s%s" % ("OK" if ok else "FAIL", " " + repr(found) if found else ""))
    return ok


if __name__ == "__main__":
    import sys
    print(text()) if sys.argv[1:] != ["--selftest"] else sys.exit(not selftest())
