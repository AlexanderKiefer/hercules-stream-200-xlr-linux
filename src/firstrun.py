"""First-run / every-start preflight for the daemon (shipping task 4, NATIVE-UI-PLAN.md).

Runs before ui.py touches the device. Instead of dying on a missing config or an
unreadable USB node it explains and fixes interactively:

  - what needs root is asked for in ONE question and ONE password dialog (pkexec): the package with
    `pactl`/`parec` (pacman/apt-get/dnf/zypper detected, manual hint otherwise) and the udev rule.
  - device: "not plugged in" is no problem (the daemon waits in the tray); "no permission on the USB
    node" needs the rule, then a replug prompt when the rule alone doesn't take.
  - config: created from config.example.toml without a question.

Dialog backends, picked at runtime: kdialog or zenity when a display session exists, console
prompts on a TTY, and a non-interactive fallback otherwise (auto-create the config, print
instructions, exit on hard blockers) — so a login-autostart run self-heals what it can and
fails loud on what it can't.

pkexec detail: the helper script and the rule are copied to a private world-readable temp
dir before pkexec runs — root cannot read inside the AppImage's FUSE mount (squashfuse
mounts are owner-only), so the privileged half must never execute from $APPDIR.

This module never builds protocol bytes and never touches audio state: the device probe is
a read-only get_active_configuration(), disposed immediately.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from i18n import T
import paths                                               # noqa: E402
from paths import ROOT

TEMPLATE = os.path.join(ROOT, "config.example.toml")

RULES = "/etc/udev/rules.d"
RULE_NAME = "70-hercules-stream.rules"           # below 73-seat-late.rules, which is what acts on TAG+="uaccess"
KEYS_RULE = "70-hercules-stream-keys.rules"      # the shortcuts of the buttons, only when the user wants them
OLD_RULE = "99-hercules-stream.rules"            # up to 1.7.4: too late for uaccess, only the group plugdev worked
RULE_DST = os.path.join(RULES, RULE_NAME)
TITLE = "Hercules Stream"

# The half that runs as root: $1 = folder with the rules to install, the rest = a command that installs a
# package. Mirrors setup.sh step 3, incl. the SteamOS readonly dance; the EXIT trap re-locks the rootfs
# even when a step fails. Fresh systems have no package lists yet, hence the second try for apt-get.
HELPER = """#!/bin/sh
set -e
dir=$1
shift
if ls "$dir"/*.rules >/dev/null 2>&1; then
  ro=0
  command -v steamos-readonly >/dev/null 2>&1 && ro=1
  [ "$ro" = 1 ] && steamos-readonly disable
  trap '[ "$ro" = 1 ] && steamos-readonly enable || true' EXIT
  mkdir -p %(rules)s
  for f in "$dir"/*.rules; do
    cp "$f" %(rules)s/
    chmod 644 "%(rules)s/${f##*/}"
  done
  if [ -e "$dir/%(rule)s" ]; then rm -f %(rules)s/%(old)s; fi
  if [ -e "$dir/%(keys)s" ]; then modprobe uinput 2>/dev/null || true; fi
  udevadm control --reload-rules
  udevadm trigger
fi
if [ $# -gt 0 ]; then
  "$@" || { [ "$1" = apt-get ] && apt-get update && "$@"; }
fi
""" % {"rules": RULES, "rule": RULE_NAME, "keys": KEYS_RULE, "old": OLD_RULE}


# --------------------------------------------------------------------------- dialogs

_BACKEND = None


def _backend():
    """kdialog/zenity in a graphical session, console prompts on a TTY, else 'none'."""
    global _BACKEND
    if _BACKEND is None:
        _BACKEND = "none"
        if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            for cand in ("kdialog", "zenity"):
                if shutil.which(cand):
                    _BACKEND = cand
                    break
        if _BACKEND == "none" and sys.stdin is not None and sys.stdin.isatty():
            _BACKEND = "tty"
    return _BACKEND


def _call(cmd):
    try:
        return subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return 1


def _ask(title, text):
    """Yes/no question. Non-interactive runs answer No (callers then exit with a hint)."""
    be = _backend()
    if be == "kdialog":
        return _call(["kdialog", "--title", "%s — %s" % (TITLE, title), "--yesno", text]) == 0
    if be == "zenity":
        return _call(["zenity", "--question", "--title", "%s — %s" % (TITLE, title),
                      "--text", text]) == 0
    print("\n[%s] %s" % (title, text))
    if be == "tty":
        try:
            return input("Proceed? [y/N] ").strip().lower() in ("y", "yes")
        except EOFError:
            return False
    print("(non-interactive: assuming No)")
    return False


def _info(title, text, error=False):
    be = _backend()
    if be == "kdialog":
        _call(["kdialog", "--title", "%s — %s" % (TITLE, title),
               "--error" if error else "--msgbox", text])
    elif be == "zenity":
        _call(["zenity", "--error" if error else "--info",
               "--title", "%s — %s" % (TITLE, title), "--text", text])
    else:
        print("\n[%s] %s" % (title, text))


# --------------------------------------------------------------------------- checks

def _probe(desc):
    """Probe one supported device descriptor (a devices.Device). True = usable, False =
    present but permission denied, None = not present.

    Read-only: get_active_configuration() forces libusb to open the node, which is exactly the
    call that fails with EACCES when the udev rule is missing."""
    import usb.core
    import usb.util
    import usbdev
    dev = usbdev.find(idVendor=desc.vid, idProduct=desc.pid)
    if dev is None:
        return None
    try:
        dev.get_active_configuration()
        return True
    except usb.core.USBError as e:
        denied = e.errno == 13 or "access" in str(e).lower() or "permission" in str(e).lower()
        return not denied
    except Exception:
        return True                      # odd state — let the daemon's own open report it
    finally:
        try:
            usb.util.dispose_resources(dev)
        except Exception:
            pass


def _scan():
    """Probe every supported device. Returns (usable, denied): the first descriptor that is
    accessible (or None), and the first that is present-but-permission-denied (or None)."""
    import devices
    usable = denied = None
    for desc in devices.SUPPORTED:
        st = _probe(desc)
        if st is True and usable is None:
            usable = desc
        elif st is False and denied is None:
            denied = desc
    return usable, denied


def _wait_access(secs):
    """Poll for any usable supported device (udevadm trigger usually re-grants the uaccess ACL
    without a replug; give it a moment before asking the user to replug). Returns the
    descriptor that became accessible, or None."""
    deadline = time.monotonic() + secs
    while time.monotonic() < deadline:
        usable, _ = _scan()
        if usable:
            return usable
        time.sleep(0.5)
    return None


def _pkexec(argv, manual):
    """Run argv as root via the polkit password dialog (text agent on a TTY). True on
    success; explains a cancelled/failed auth and prints the manual fallback otherwise."""
    if not shutil.which("pkexec"):
        _info(T("Setup error"),
              T("pkexec (polkit) not found — run manually:\n%s") % manual, error=True)
        return False
    rc = subprocess.call(["pkexec"] + list(argv))
    if rc == 0:
        return True
    if rc in (126, 127):                 # dismissed / not authorized
        _info(T("Authorization"), T("Authorization was cancelled — nothing was changed."))
    else:
        _info(T("Setup error"), T("Failed (exit %d) — run manually:\n%s") % (rc, manual),
              error=True)
    return False


def _manual(rules, cmd):
    """The same for the terminal."""
    out = ["sudo cp %s %s/" % (os.path.join(ROOT, r), RULES) for r in rules]
    if rules:
        out.append("sudo udevadm control --reload-rules && sudo udevadm trigger")
    return "\n".join(out + (["sudo " + " ".join(cmd)] if cmd else []))


def _as_root(rules=(), cmd=()):
    """Install udev rules and a package with one password dialog. True on success."""
    tmp = tempfile.mkdtemp(prefix="hercules-stream-setup-")
    try:
        os.chmod(tmp, 0o755)
        for r in rules:
            shutil.copyfile(os.path.join(ROOT, r), os.path.join(tmp, r))
            os.chmod(os.path.join(tmp, r), 0o644)
        helper = os.path.join(tmp, "setup.sh")
        with open(helper, "w") as f:
            f.write(HELPER)
        os.chmod(helper, 0o755)
        return _pkexec([helper, tmp, *cmd], _manual(rules, cmd))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def allow_keys():
    """Let the user press keys through /dev/uinput, for the shortcuts of the buttons. Waits for the dialog."""
    return _as_root([KEYS_RULE])


# --------------------------------------------------------------------------- preflight

# pactl and parec ship in ONE client-tools package everywhere; whichever package manager
# exists picks the distro. SteamOS gets no auto-install attempt — its pacman sits on a
# read-only rootfs with no populated keyring (and SteamOS ships pactl/parec anyway).
PKG_MGRS = (
    ("pacman", ("pacman", "-S", "--noconfirm", "--needed"), "libpulse"),
    ("apt-get", ("apt-get", "install", "-y"), "pulseaudio-utils"),
    ("dnf", ("dnf", "install", "-y"), "pulseaudio-utils"),
    ("zypper", ("zypper", "--non-interactive", "install"), "pulseaudio-utils"),
)


def _missing_tools():
    return [t for t in ("pactl", "parec") if not shutil.which(t)]


def _installer():
    """(command, package) for this distro, (None, None) if unknown."""
    if not shutil.which("steamos-readonly"):
        for name, cmd, pkg in PKG_MGRS:
            if shutil.which(name):
                return [*cmd, pkg], pkg
    return None, None


def _rule_ready():
    """The rule is installed as it is now. An older one may be the reason for the missing access."""
    try:
        with open(RULE_DST, "rb") as a, open(os.path.join(ROOT, RULE_NAME), "rb") as b:
            return a.read() == b.read()
    except OSError:
        return False


def _stop(text, hint):
    """Ends the start: nothing works without it."""
    _info(T("Setup"), text, error=True)
    sys.exit(hint)


def _check_rights():
    """Everything that needs the password, in one question. Returns the accessible device descriptor, or
    None when nothing supported is plugged in: the daemon then idles in the tray and starts the moment a
    device is hotplugged (stream200.run_daemon). sys.exit when something needed is still missing."""
    usable, denied = _scan()
    missing = _missing_tools()
    if not missing and not denied:
        return usable
    cmd, pkg = _installer() if missing else (None, None)
    if missing and not cmd:
        hint = "libpulse / pulseaudio-utils"
        _stop(T("The sound needs one more package. Please install it, then start the software again:\n\n%s") % hint,
              "missing host tools: %s (package: %s)" % (", ".join(missing), hint))
    # with the package, the permission is set up for later, too: the device may not be plugged in yet
    rules = [] if usable or _rule_ready() else [RULE_NAME]
    if cmd or rules:
        import devices
        name = (denied or devices.SUPPORTED[0]).name
        todo = ["• " + T("Permission to use the %s") % name] if rules else []
        todo += ["• " + T("A small extra package for the sound (%s)") % pkg] if cmd else []
        hint = "not set up yet. By hand:\n" + _manual(rules, cmd)
        agreed = _ask(T("Setup"), T("This is still needed before the first start:\n\n%s\n\nSet it up now? "
                                    "You will be asked for your password once.") % "\n".join(todo))
        if agreed and not _as_root(rules, cmd or ()):
            sys.exit(hint)                       # has said why
        if not agreed or _missing_tools():
            _stop(T("Without this the software cannot work. Start it again when you want to set it up."),
                  hint)
        usable = _wait_access(8) if denied else usable
    tries = 0
    while not usable:
        usable, denied = _scan()
        if usable or denied is None:
            break
        blocked = "device present but not accessible (rule %s is installed)" % RULE_DST
        if tries == 2:
            _stop(T("The %s still does not let the software in. "
                    "Please restart the PC and start the software again. "
                    "If that does not help, tell us on the project page.") % denied.name, blocked)
        tries += 1
        if not _ask(T("Setup"), T("Almost done. Please unplug the %s, plug it in again and then choose Yes.")
                    % denied.name):
            sys.exit(blocked)
        usable = _wait_access(5)
    return usable


def refresh_config(cfgpath, template):
    """Update an UNEDITED config to the bundled template; never touch one the user changed.

    `<config>.default` holds the SHA-256 of the default last installed. The config counts as
    unedited only if it still has exactly that content. Returns "current" / "updated" / "kept"."""
    import datetime
    import hashlib
    with open(template, "rb") as f:
        new = f.read()
    with open(cfgpath, "rb") as f:
        old = f.read()
    marker = cfgpath + ".default"
    try:
        with open(marker) as f:
            known = f.read().strip()
    except OSError:
        known = ""
    digest = hashlib.sha256(new).hexdigest()
    if old != new:
        if hashlib.sha256(old).hexdigest() != known:
            print("Own configuration kept: %s (bundled default: %s)" % (cfgpath, template))
            return "kept"
        backup = "%s.%s.bak" % (cfgpath, datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        shutil.copy2(cfgpath, backup)
        with open(cfgpath, "wb") as f:
            f.write(new)
        print("Default configuration updated: %s (previous: %s)"
              % (os.path.basename(template), backup))
    if known != digest:
        try:
            with open(marker, "w") as f:
                f.write(digest + "\n")
        except OSError:
            pass                        # read-only config dir: the config just counts as edited
    return "current" if old == new else "updated"


def _check_config(cfgpath):
    if os.path.exists(cfgpath):
        return
    example = TEMPLATE
    if not os.path.isfile(example):
        sys.exit("missing bundled config template: %s" % example)
    d = os.path.dirname(cfgpath)
    if d:
        os.makedirs(d, exist_ok=True)
    shutil.copyfile(example, cfgpath)
    print("created default config at %s" % cfgpath)


WANT = ("Hercules_System", "Hercules_XLR_Pure")      # output and input to select in Linux


def selected_devices():
    """(output, input) that are the default in Linux now; "" if unknown."""
    import audio
    try:
        return tuple(audio._pactl("get-default-" + k).strip() for k in ("sink", "source"))
    except OSError:
        return "", ""


def _welcome_marker():
    import paths
    return os.path.join(os.path.dirname(paths.default_config()), "welcome_seen")


def welcome_seen():
    try:
        with open(_welcome_marker(), "w"):
            pass
    except OSError:
        pass


def welcome_on():
    return not os.path.exists(_welcome_marker())


def welcome_again():
    """Show it at the next start and the ones after it."""
    try:
        os.unlink(_welcome_marker())
    except OSError:
        pass


def welcome():
    """Called when the outputs exist. Shows the window of welcome.py once per program start until
    the user switches it off there. Without Tk a plain message appears one single time instead.
    Never blocks and changes no sound setting. Returns "window", "message" or None."""
    import importlib.util
    from paths import LOGS, SRC
    if os.environ.get("HERCULES_WELCOME") or os.path.exists(_welcome_marker()):
        return None
    os.environ["HERCULES_WELCOME"] = "1"             # not again after a replug or a restart in place
    graphic = _backend() in ("kdialog", "zenity") or os.environ.get("DISPLAY")
    if graphic and all(importlib.util.find_spec(m) for m in ("tkinter", "PIL")):
        os.makedirs(LOGS, exist_ok=True)
        with open(os.path.join(LOGS, "welcome.err"), "wb") as err:
            subprocess.Popen([sys.executable, os.path.join(SRC, "welcome.py")],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, pass_fds=paths.MOUNT)
        return "window"
    text = T("Please select these two devices in the sound settings of Linux:") + "\n%s\n%s" % WANT
    if graphic:
        import threading
        threading.Thread(target=_info, args=(T("Sound settings"), text), daemon=True).start()
    else:
        _info(T("Sound settings"), text)
    welcome_seen()
    return "message"


def preflight(cfgpath):
    """All startup checks. Returns the accessible device descriptor (devices.Device), or None
    when no device is attached (the daemon idles in the tray until one is hotplugged); sys.exits
    on an unresolved tools/config/permission problem."""
    desc = _check_rights()
    _check_config(cfgpath)
    return desc


def selftest():
    """Offline: what is asked for, and the half that runs as root with a pretended system."""
    import devices
    me, dev, log = globals(), devices.SUPPORTED[0], []
    names = ("_scan", "_missing_tools", "_installer", "_ask", "_as_root", "_info", "_wait_access", "RULE_DST")
    saved = {n: me[n] for n in names}

    def run(scans, missing=(), yes=True, root=True, rule="/nowhere/at/all", mgr=(["apt-get", "install", "-y", "p"], "p")):
        """-> (result, questions, [(rules, command)])"""
        scans, missing, asked, done = list(scans), list(missing), [], []

        def as_root(rules, cmd):
            done.append((list(rules), list(cmd)))
            if root and cmd:
                missing.clear()
            return root
        me.update(_scan=lambda: scans.pop(0) if len(scans) > 1 else scans[0], _missing_tools=lambda: list(missing),
                  _installer=lambda: mgr, _ask=lambda t, x: asked.append(x) or yes, _as_root=as_root,
                  _info=lambda *a, **k: log.append(a), _wait_access=lambda s: scans[0][0],
                  RULE_DST=rule)
        try:
            out = _check_rights()
        except SystemExit:
            out = "exit"
        return out, len(asked), done
    here, no, off = (dev, None), (None, dev), (None, None)
    pkg, rule = ["apt-get", "install", "-y", "p"], os.path.join(ROOT, RULE_NAME)
    try:
        bad = [n for n, (got, want) in {
            "all there": (run([here]), (dev, 0, [])),
            "nothing plugged in": (run([off]), (None, 0, [])),
            "permission": (run([no, here]), (dev, 1, [([RULE_NAME], [])])),
            "both, one question": (run([no, here], ["pactl"]), (dev, 1, [([RULE_NAME], pkg)])),
            "package, device later": (run([off], ["parec"]), (None, 1, [([RULE_NAME], pkg)])),
            "package only": (run([here], ["parec"]), (dev, 1, [([], pkg)])),
            "declined": (run([no], yes=False), ("exit", 1, [])),
            "cancelled": (run([no], root=False), ("exit", 1, [([RULE_NAME], [])])),
            "unknown system": (run([here], ["pactl"], mgr=(None, None)), ("exit", 0, [])),
            "replugged": (run([no, no, here], rule=rule), (dev, 1, [])),
            "no endless questions": (run([no], rule=rule), ("exit", 2, [])),
            "older rule": (run([no, here], rule=__file__), (dev, 1, [([RULE_NAME], [])])),
        }.items() if got != want]
    finally:
        me.update(saved)
    if os.name == "posix":
        with tempfile.TemporaryDirectory() as d:
            etc, tools, rules = (os.path.join(d, n) for n in ("etc", "bin", "rules"))
            for p in (etc, tools, rules):
                os.mkdir(p)
            open(os.path.join(etc, OLD_RULE), "w").close()
            for r in (RULE_NAME, KEYS_RULE):
                shutil.copyfile(os.path.join(ROOT, r), os.path.join(rules, r))
            for name in ("udevadm", "modprobe", "steamos-readonly", "apt-get"):
                with open(os.path.join(tools, name), "w") as f:
                    f.write('#!/bin/sh\necho "%s $*" >> %s/log\n' % (name, d))
                    if name == "apt-get":        # no package lists yet
                        f.write('[ "$1" = update ] && touch %s/lists\n[ -e %s/lists ]\n' % (d, d))
                os.chmod(os.path.join(tools, name), 0o755)
            rc = subprocess.call(["sh", "-c", HELPER.replace(RULES, etc), "x", rules, *pkg],
                                 env=dict(os.environ, PATH=tools + ":" + os.environ["PATH"]))
            with open(os.path.join(d, "log")) as f:
                log = f.read().splitlines()
            if rc or sorted(os.listdir(etc)) != sorted([RULE_NAME, KEYS_RULE]) or log != [
                    "steamos-readonly disable", "modprobe uinput", "udevadm control --reload-rules", "udevadm trigger",
                    "apt-get install -y p", "apt-get update", "apt-get install -y p", "steamos-readonly enable"]:
                bad.append("root half: %s %s %s" % (rc, os.listdir(etc), log))
    if RULE_NAME > "73-seat-late.rules" or KEYS_RULE > "73-seat-late.rules":
        bad.append("rule too late for uaccess")
    with open(rule) as f:
        if any("uaccess" in line and "GROUP" in line for line in f if line[0] != "#"):
            bad.append("an unknown group would switch off uaccess")
    print("  setup: %s" % ("OK" if not bad else "FAIL " + ", ".join(bad)))
    return not bad


if __name__ == "__main__":
    from paths import config_path
    desc = preflight(config_path())
    print("preflight: OK (tools, config, device access) — %s" % (desc.name if desc else "?"))
