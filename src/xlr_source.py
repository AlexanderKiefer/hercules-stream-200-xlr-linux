"""Create the inputs and outputs for the Stream 200 XLR: the microphone alone (AUX4/AUX5), the audience mix
(AUX0/AUX1) and one output per device track.

Only invoked by the Stream 200 daemon. Never changes default source, USB state,
other modules or existing sources. Repeated starts are safe.
"""
import os
import subprocess
import time

SOURCE_NAME = "Hercules_XLR_Pure"
AUDIENCE_NAME = "Hercules_Audience"            # what the stream hears, for OBS
USB_ID = ("06f8", "e054")
CHANNELS = 10
HINT = ("select the 'Multichannel' or 'Pro Audio' profile for the Hercules Stream 200 XLR "
        "in the system's sound settings, then restart")


# KDE hides virtual devices in its volume menu until "Show virtual devices" is on. These stand for sockets and tracks of
# a real device, so they say so; PipeWire would mark them as virtual by itself.
PROPS = '"device.description=%s node.virtual=false"'


def _run(*args):
    # untranslated output, whatever the desktop language is
    env = dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="")
    return subprocess.run(args, capture_output=True, text=True, timeout=8, env=env)


def find_masters(listing):
    """Hercules 10-channel nodes in `pactl list sources|sinks` output: [(name, channel map)].

    Matched by USB ID (or the device name in the node name), because the prefix and suffix differ:
    SteamOS "alsa_loopback_device.alsa_input.usb-...multichannel-input", elsewhere
    "alsa_input.usb-...multichannel-input" or "...pro-input-0". If the same capture device shows
    up both directly and through a loopback, only the loopback is returned."""
    nodes, cur = [], None
    for raw in listing.splitlines():
        line = raw.strip()
        if raw.startswith(("Source #", "Sink #")):
            cur = {"name": "", "map": [], "vid": "", "pid": "", "class": ""}
            nodes.append(cur)
        elif cur is None:
            continue
        elif line.startswith("Name:"):
            cur["name"] = line.split(":", 1)[1].strip()
        elif line.startswith("Channel Map:"):
            cur["map"] = [c.strip() for c in line.split(":", 1)[1].split(",")]
        else:
            for key, prop in (("vid", "device.vendor.id"), ("pid", "device.product.id"),
                              ("class", "device.class")):
                if line.startswith(prop + " ="):
                    cur[key] = line.split("=", 1)[1].strip().strip('"').lower().replace("0x", "")
    hits = [n for n in nodes
            if ((n["vid"], n["pid"]) == USB_ID or "Hercules_Stream_200_XLR" in n["name"])
            and len(n["map"]) == CHANNELS
            and n["class"] != "monitor" and not n["name"].endswith(".monitor")]
    loop = "alsa_loopback_device."
    behind = {n["name"][len(loop):] for n in hits if n["name"].startswith(loop)}
    return [(n["name"], n["map"]) for n in hits if n["name"] not in behind]


def wait_ready(timeout=8.0):
    """Wait until PipeWire shows the device: after a replug its nodes appear a moment later."""
    end = time.monotonic() + timeout
    while True:
        try:
            if all(find_masters(_run("pactl", "list", k).stdout) for k in ("sources", "sinks")):
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
        if time.monotonic() >= end:
            return False
        time.sleep(0.5)


def _pair(chmap, first):
    """Device channel names of the stereo pair starting at channel `first` (0-based)."""
    return ",".join(chmap[first:first + 2])


def ensure_xlr_pure():
    return _ensure_source(SOURCE_NAME, 4, "aux4,aux5")


def ensure_audience():
    """Not a microphone, others would hear themselves. Linux does not choose it by itself: created inputs
    have no priority there, the input of the device has one (seen with pw-dump on SteamOS)."""
    return _ensure_source(AUDIENCE_NAME, 0, "front-left,front-right")


def _ensure_source(name, first, channel_map):
    """A stereo input from the capture channels first and first + 1 of the device (0-based)."""
    try:
        r = _run("pactl", "list", "short", "sources")
        full = _run("pactl", "list", "sources")
        if r.returncode or full.returncode:
            print(name + ": pactl unavailable: " + (r.stderr or full.stderr).strip())
            return False
        sources = [parts[1] for line in r.stdout.splitlines()
                   if len(parts := line.split("\t")) >= 2]
        masters = find_masters(full.stdout)
        if len(masters) != 1:
            print("%s: expected one Hercules multichannel source, got %d; skipped" % (name, len(masters)))
            if not masters:
                print("  " + HINT)
            return False
        master, chmap = masters[0]
        pair = _pair(chmap, first)
        # Do not replace a user's existing source or risk creating a duplicate.
        if name in sources:
            # Confirm its module arguments before treating it as ours.
            modules = _run("pactl", "list", "modules", "short")
            expected = ("master_channel_map=" + pair, " channel_map=" + channel_map, "remix=no")
            good = (modules.returncode == 0 and any(
                "module-remap-source" in ln and "source_name=" + name + " " in ln
                and "master="+master in ln and all(k in ln for k in expected)
                for ln in modules.stdout.splitlines()))
            if not good:
                print(name + ": existing source has unverified mapping; leaving it untouched")
            return good
        args = ["pactl", "load-module", "module-remap-source",
                "master=" + master,
                "source_name=" + name,
                "channels=2", "master_channel_map=" + pair,
                "channel_map=" + channel_map, "remix=no",
                "source_properties=" + PROPS % name]
        r = _run(*args)
        if r.returncode:
            print(name + ": failed to create source: " + r.stderr.strip())
            return False
        print("%s: created (%s, module %s)" % (name, pair, r.stdout.strip()))
        return True
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(name + ": " + str(exc))
        return False


# --- playback: one stereo output per device track -------------------------------------------
# Measured on hardware 2026-12-25 (test tones per pair, read back from the creator mix):
# AUX0/1 = track 3 (System), AUX2/3 = 4, AUX4/5 = 5, AUX6/7 = 6, AUX8/9 = 7 (Aux).
# track -> (output name, first device channel of its stereo pair)
SINKS = {"system": ("Hercules_System", 0),
         "game":   ("Hercules_Game", 2),
         "chat":   ("Hercules_Chat", 4),
         "music":  ("Hercules_Music", 6),
         "aux":    ("Hercules_Aux", 8)}


def ensure_sinks():
    """Create the missing track outputs. Never changes the default sink or an existing sink.
    Returns the names of the Hercules outputs that exist afterwards."""
    have = set()
    try:
        r = _run("pactl", "list", "short", "sinks")
        full = _run("pactl", "list", "sinks")
        if r.returncode or full.returncode:
            print("Hercules outputs: pactl unavailable: " + (r.stderr or full.stderr).strip())
            return have
        names = [parts[1] for line in r.stdout.splitlines() if len(parts := line.split("\t")) >= 2]
        masters = find_masters(full.stdout)
        if len(masters) != 1:
            print("Hercules outputs: expected one multichannel sink, got %d; skipped" % len(masters))
            if not masters:
                print("  " + HINT)
            return have
        master, chmap = masters[0]
        for name, first in SINKS.values():
            pair = _pair(chmap, first)
            if name in names:
                have.add(name)
                continue
            r = _run("pactl", "load-module", "module-remap-sink", "master=" + master,
                     "sink_name=" + name, "channels=2", "master_channel_map=" + pair,
                     "channel_map=front-left,front-right", "remix=no",
                     "sink_properties=" + PROPS % name)
            if r.returncode:
                print("Hercules outputs: failed to create %s: %s" % (name, r.stderr.strip()))
            else:
                have.add(name)
                print("Hercules outputs: created %s (%s, module %s)" % (name, pair, r.stdout.strip()))
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("Hercules outputs: " + str(exc))
    return have


def selftest():
    """Offline: the node lookup on differently named systems (no pactl, no device)."""
    def node(kind, name, vid="0x06f8", pid="0xe054", chans=CHANNELS, cls="sound", first="aux"):
        return ('%s #7\n\tName: %s\n\tChannel Map: %s\n\t\tdevice.class = "%s"\n'
                '\t\tdevice.vendor.id = "%s"\n\t\tdevice.product.id = "%s"\n'
                % (kind, name, ",".join("%s%d" % (first, i) for i in range(chans)), cls, vid, pid))
    dev = "usb-Hercules_Hercules_Stream_200_XLR_1-00."
    raw = "alsa_input." + dev + "multichannel-input"
    other = node("Source", "alsa_input.usb-Other.multichannel-input", vid="0x1234")
    noise = other + node("Source", "alsa_output." + dev + "multichannel-output.monitor", cls="monitor")
    def names(text):
        return [n for n, _m in find_masters(text)]
    ok = (names(noise + node("Source", raw)) == [raw]                                 # plain PipeWire
          and names(noise + node("Source", "alsa_input." + dev + "pro-input-0"))
          == ["alsa_input." + dev + "pro-input-0"]                                    # Pro Audio
          and names(node("Source", raw, vid="06f8", pid="e054")) == [raw]             # PulseAudio IDs
          and names(node("Source", raw) + node("Source", "alsa_loopback_device." + raw))
          == ["alsa_loopback_device." + raw]                                          # SteamOS
          and names(noise + node("Source", raw, chans=2)) == []                       # stereo profile
          and _pair(find_masters(node("Sink", "x", first="ch"))[0][1], 4) == "ch4,ch5")
    global _run
    real, calls = _run, []

    class R:
        returncode, stderr = 0, ""

        def __init__(self, out):
            self.stdout = out

    def fake(*args):
        calls.append(args)
        return R({("pactl", "list", "sources"): node("Source", raw),
                  ("pactl", "list", "short", "sources"): "1\t%s\tx\n2\t%s\tx\n" % (raw, SOURCE_NAME),
                  ("pactl", "list", "modules", "short"): "9\tmodule-remap-source\tmaster=%s source_name=%s channels=2 "
                  "master_channel_map=aux4,aux5 channel_map=aux4,aux5 remix=no\n" % (raw, SOURCE_NAME)}.get(args, "7"))
    _run = fake
    try:
        ok = ensure_xlr_pure() and not [c for c in calls if "load-module" in c] and ok        # is there already
        ok = ensure_audience() and ok
        load = [c for c in calls if "load-module" in c]
        ok = ok and len(load) == 1 and {"source_name=Hercules_Audience", "master=" + raw, "master_channel_map=aux0,aux1",
                                        "remix=no"} <= set(load[0])
    finally:
        _run = real
    print("  xlr source lookup: %s" % ("OK" if ok else "FAIL"))
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
