"""backup.py — all settings in one file (.tar.gz), and a single profile to give away.

  backup.json        what kind it is, language, theme, microphone, streamer mode
  profiles/*.toml    the configurations
  files/*            pictures and sounds the profiles use, named after their content
  backgrounds/*, themes/*   the user's own ones

The sign-ins (obs.json, discord.json, twitch.json) are never read here, and what is in the file is a list of known things, not
the folder. A shared profile also loses what is personal: see _share().

A file from somebody else is untrusted: it is unpacked in memory with a limit, only known names are used, and
buttons that start something are shown before anything is written.
"""
import gzip
import hashlib
import io
import json
import os
import re
import tarfile
import threading
import time

import i18n
import paths
import profiles
from i18n import T

APP, FORMAT = "hercules-stream-200-xlr", 1
BIGGEST, TOTAL, COUNT = 50 << 20, 200 << 20, 400
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg")
SOUNDS = (".wav", ".ogg", ".oga", ".opus", ".mp3", ".flac", ".m4a", ".aac")
REF = "backup:"                                  # a picture or sound that is in the archive
STARTS = re.compile(r"\s*(cmd|open|app|key|sound|twitch:(chat|announce|ad))\s*:|\s*twitch:rule:clear", re.I)  # does something on the PC or in your chat
PERSONAL = re.compile(r"\s*(cmd|open|profile|twitch:(chat|announce))\s*:|.*discord:(user|uservol|channel):|.*(alsa|bluez)_(in|out)put\b", re.I | re.S)
KNOWN = re.compile(r"(profiles/[^/]+\.toml|files/(picture|sound)-[0-9a-f]{16}\.[a-z0-9]{2,5}"
                   r"|(backgrounds|themes)/[^/\\\0]{1,120})")
_one = threading.Lock()


def _dir(*more):
    return os.path.join(os.path.dirname(paths.default_config()), *more)


def _dump(cfg):
    from configui import toml_dump
    return toml_dump(cfg)


def _load(data):
    """TOML that survives being written again: no line break or odd key can turn into something else."""
    from audio import toml
    cfg = toml.loads(data.decode("utf-8"))
    if toml.loads(_dump(cfg)) != cfg or not isinstance(cfg.get("pages"), list) or not all(
            isinstance(p, dict) for p in cfg["pages"]) or not isinstance(cfg.get("ui", {}), dict):
        raise ValueError("not a profile")
    return cfg


def _strict(cfg):
    """ValueError for a profile the window or the device loop could stumble over. Only for restoring: what the
    user has is backed up as it is."""
    import render

    def texts(v):
        return isinstance(v, list) and len(v) <= 4 and all(isinstance(x, str) and len(x) <= 4000 for x in v)
    good = len(cfg["pages"]) <= 60
    for pg in cfg["pages"]:
        good = good and isinstance(pg.get("name", ""), str) and all(
            texts(pg.get(k, [])) for k in ("lanes", "buttons", "icons", "labels", "button_icons", "button_labels"))
        colours = pg.get("colors", [])
        good = good and isinstance(colours, list) and len(colours) <= 4
        for c in colours if good else ():
            for one in c if isinstance(c, list) else [c or "blue"]:
                render.parse_rgb(one)
    ui, s2, more = cfg.get("ui", {}), cfg.get("stream200", {}), cfg.get("settings", {})
    good = good and isinstance(ui.get("background", ""), str) and isinstance(s2, dict) and isinstance(more, dict)
    for k in ("vu_cap_color", "vu_bg_color"):
        render.parse_rgb(ui.get(k, "red"))
    for where, k, high in ((more, "volume_step", 100), (more, "counts_per_step", 1000), (s2, "poll_hz", 200),
                           (s2, "counts_per_step", 1000), (s2, "dial_step", 1e6)):
        good = good and type(where.get(k, 1)) in (int, float) and 0 < where.get(k, 1) <= high
    routes = s2.get("routes", {}) if good else {}
    if not good or not isinstance(routes, dict) or not all(isinstance(v, str) for v in routes.values()):
        raise ValueError("not a profile")
    import stream200
    stream200.ControlMap.from_config(cfg)
    return cfg


def _each(v, change):
    """The same structure with change(text) for every text that can be an action: all but names and pictures."""
    if isinstance(v, dict):
        return {k: x if k in ("name", "lanes", "icons", "labels", "colors", "button_icons", "button_labels")
                else _each(x, change) for k, x in v.items()}
    if isinstance(v, list):
        return [_each(x, change) for x in v]
    return change(v) if isinstance(v, str) else v


def _media(cfg, change):
    """change(text, is a sound) for every place where a picture or sound can be."""
    ui = cfg.get("ui", {})
    if isinstance(ui.get("background"), str):
        ui["background"] = change(ui["background"], False)
    for pg in cfg["pages"]:
        for k in ("icons", "button_icons"):
            if isinstance(pg.get(k), list):
                pg[k] = [change(x, False) if isinstance(x, str) else x for x in pg[k]]
        if isinstance(pg.get("buttons"), list):
            for i, x in enumerate(pg["buttons"]):
                if isinstance(x, str) and x.startswith("sound:"):
                    new = change(x[6:], True)
                    pg["buttons"][i] = "sound:" + new if new else "none"


def _picture(data, name):
    """ValueError unless this is a picture of a sane size."""
    if name.lower().endswith(".svg"):
        if b"<svg" not in data[:4096] or len(data) > 4 << 20:
            raise ValueError(name)
        return
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "GIF", "BMP", "WEBP")) as im:
            if im.width * im.height > 50_000_000:
                raise ValueError(name)
            im.verify()
    except Exception as e:
        raise ValueError(name) from e


def _bare(path):
    """A picture as PNG without anything a camera or program wrote into it (place, name, date)."""
    from PIL import Image
    if path.lower().endswith(".svg"):
        import render
        im = render.Renderer(4).icon_rgba(path)
        if not im.getbbox():
            raise ValueError(path)
    else:
        with Image.open(path) as f:
            im = f.convert("RGBA")
        im.thumbnail((1920, 1920))
    clean, out = Image.new("RGBA", im.size), io.BytesIO()
    clean.paste(im)
    clean.save(out, "PNG")
    return out.getvalue()


def _share(cfg):
    """(only what the pages look like and do, [what was left out]). Commands, addresses, chat messages, people and channels of
    Discord and names of sound devices stay here."""
    out = {"config_version": cfg.get("config_version", 1), "pages": []}
    out["ui"] = {k: v for k, v in cfg.get("ui", {}).items() if k in ("background", "vu_cap_color", "vu_bg_color")}
    gone = []
    for n, pg in enumerate(cfg["pages"]):
        new = {k: list(v) if isinstance(v, list) else v for k, v in pg.items() if k in (
            "name", "lanes", "buttons", "icons", "labels", "colors", "button_icons", "button_labels")}
        for key, empty, looks in (("lanes", "", ("icons", "labels")), ("buttons", "none", ("button_icons", "button_labels"))):
            for i, x in enumerate(new.get(key) or []):
                if isinstance(x, str) and PERSONAL.match(x):
                    new[key][i] = empty
                    label = ""
                    for k in looks:
                        if i < len(new.get(k) or []):
                            label, new[k][i] = new[k][i], ""
                    gone.append("%s: %s" % (new.get("name") or n + 1, label or i + 1))
        out["pages"].append(new)
    return out, gone


def write(target, share=None, cfg=None, unless=None):
    """Everything into `target`, or with share = name only the profile `cfg`. Nothing if the state is `unless`.
    -> {"profiles", "files": how many, "missing", "gone": [text]}"""
    from ui import VERSION
    files, origin, missing, gone, size = {}, {}, [], [], 0

    def put(name, data):
        nonlocal size
        if name in files:
            return True
        if len(data) > BIGGEST or size + len(data) > TOTAL - (8 << 20) or len(files) >= COUNT - 50:
            return False
        files[name] = data
        size += len(data)
        return True

    def take(spec, sound):
        import panel
        import render
        path = os.path.expanduser(os.path.expandvars(spec))
        if not sound and os.path.sep not in spec:
            path = panel.backgrounds().get(spec) if share is not None else None        # by name: the folder comes along
        elif not sound and not os.path.isabs(path):
            return spec                                                                # one of the supplied ones
        if not path or os.path.realpath(path).startswith(os.path.realpath(render.ROOT) + os.sep):
            return spec
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext not in (SOUNDS if sound else PICTURES) or not os.path.isfile(path) or os.path.getsize(path) > BIGGEST:
                raise ValueError(path)
            if share is not None and not sound:
                data, ext = _bare(path), ".png"
            else:
                with open(path, "rb") as f:
                    data = f.read()
                if not sound:
                    _picture(data, path)
            name = "files/%s-%s%s" % ("sound" if sound else "picture", hashlib.sha256(data).hexdigest()[:16], ext)
            if not put(name, data):
                raise ValueError(path)
        except Exception:                        # one bad picture must not stop the backup
            missing.append(os.path.basename(path))
            return "" if share is not None else spec
        origin[name] = path
        return REF + name

    about = {"app": APP, "format": FORMAT, "version": VERSION, "made": time.strftime("%Y-%m-%d"),
             "kind": "all" if share is None else "profile"}
    todo = {}
    if share is not None:
        todo[share], gone = _share(cfg)
        about["active"] = share
    else:
        import mic
        import themes
        from configui import load_streamer
        for name in profiles.names():
            try:
                with open(profiles.path(name), "rb") as f:
                    todo[name] = _load(f.read())
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError):
                missing.append(name + ".toml")
        now, template, own = mic.load()
        about.update(active=profiles.active(), language=i18n.language(), theme=themes.current().key,
                     streamer=load_streamer(), mic={"now": now, "template": template, "own": own})
        for folder, kinds in (("backgrounds", PICTURES[:-1] + (".toml",)), ("themes", (".toml",))):
            for f in sorted(os.listdir(_dir(folder))) if os.path.isdir(_dir(folder)) else ():
                path = _dir(folder, f)
                if os.path.splitext(f)[1].lower() in kinds and os.path.isfile(path):
                    try:
                        if os.path.getsize(path) > BIGGEST:
                            raise ValueError(f)
                        with open(path, "rb") as fh:
                            data = fh.read()
                        if not f.lower().endswith(".toml"):
                            _picture(data, f)
                        if not put(folder + "/" + f, data):
                            raise ValueError(f)
                    except (OSError, ValueError):
                        missing.append(f)
    media = {}
    for name, c in todo.items():
        _media(c, take)
        media["profiles/%s.toml" % name] = _dump(c).encode("utf-8")
    if share is None:
        about["paths"] = origin
        known = hashlib.sha256(json.dumps({k: v for k, v in about.items() if k not in ("made", "version")}).encode())
        for name, data in sorted({**media, **files}.items()):
            known.update(b"%s %d " % (name.encode(), len(data)) + data)
        about["state"] = known.hexdigest()
        if about["state"] == unless:
            return None
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w", format=tarfile.PAX_FORMAT) as t:
        for name, data in {"backup.json": json.dumps(about, indent=1).encode(), **media, **files}.items():
            info = tarfile.TarInfo(name)         # no user name, no dates
            info.size, info.mode = len(data), 0o600
            t.addfile(info, io.BytesIO(data))
    _put(target, gzip.compress(tar.getvalue(), 6, mtime=0))
    return {"profiles": len(todo), "files": len(files), "missing": sorted(set(missing)), "gone": gone}


def own():
    """The one the software makes by itself, there is never more than one: (path, "2026-12-30 21:05") or None."""
    path = _dir("backup.tar.gz")
    try:
        return path, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(path)))
    except OSError:
        return None


def auto():
    """Replace it if something has changed. Not in the thread of the window: pictures and sounds can be large.
    A good one is never replaced by a damaged profile or by untouched standard settings. -> True if written"""
    with _one:
        try:
            last = None
            if own():
                from firstrun import TEMPLATE
                have = []
                for name in profiles.names():
                    with open(profiles.path(name), "rb") as f:
                        have.append(f.read())
                    _load(have[-1])
                with open(TEMPLATE, "rb") as f:
                    if have == [f.read()]:
                        return False
                try:
                    with tarfile.open(own()[0], "r:gz") as t:
                        last = json.loads(t.extractfile("backup.json").read()).get("state")
                except (OSError, EOFError, ValueError, KeyError, AttributeError, tarfile.TarError, gzip.zlib.error):
                    pass
            return write(_dir("backup.tar.gz"), unless=last) is not None
        except Exception as e:                   # the settings work without it
            print("backup: %s" % type(e).__name__, flush=True)
            return False


def _put(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(path + ".new", path)


class Backup:
    """A checked archive. Nothing is written before restore()."""

    def __init__(self, path):
        try:
            if os.path.getsize(path) > TOTAL:
                raise ValueError("size")
            with gzip.open(path) as f:           # a small file can unpack to a huge one
                raw = f.read(TOTAL + 1)
            if len(raw) > TOTAL:
                raise ValueError("size")
            files = {}
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as t:
                for n, m in enumerate(t):
                    if n > COUNT or m.name in files:
                        raise ValueError("members")
                    if m.isreg() and (m.name == "backup.json" or KNOWN.fullmatch(m.name)):
                        if m.size > BIGGEST:
                            raise ValueError("size")
                        files[m.name] = t.extractfile(m).read()
            about = json.loads(files.pop("backup.json"))
            if about["app"] != APP or about["kind"] not in ("all", "profile"):
                raise ValueError("app")
        except (OSError, EOFError, ValueError, KeyError, TypeError, RecursionError, tarfile.TarError, gzip.zlib.error) as e:
            raise ValueError(T("This is not a backup of this software, or it is damaged.")) from e
        if type(about.get("format")) is not int or about["format"] > FORMAT:
            raise ValueError(T("This backup was made by a newer version. Update the software first."))
        try:
            self._check(files, about)
        except Exception as e:                   # whatever is wrong in there, nothing has been written yet
            raise ValueError(T("This is not a backup of this software, or it is damaged.")) from e

    def _check(self, files, about):
        import mic
        self.kind, self.made = about["kind"], str(about.get("made"))[:10]
        self.cfgs = {}
        for name in [n for n in files if n.startswith("profiles/")]:
            own = name[9:-5]
            if not profiles.valid(own) or own.lower() in [n.lower() for n in self.cfgs]:
                raise ValueError(name)
            cfg = _strict(_load(files.pop(name)))
            self.cfgs[own] = cfg if self.kind == "all" else _share(cfg)[0]         # not more than we would share
        if not self.cfgs or self.kind == "profile" and len(self.cfgs) != 1:
            raise ValueError("profiles")
        self.files = files if self.kind == "all" else {n: d for n, d in files.items() if n.startswith("files/")}
        for name, data in self.files.items():
            ext = os.path.splitext(name)[1].lower()
            if name.startswith("files/sound"):
                good = ext in SOUNDS
            elif ext == ".toml" and not name.startswith("files/"):
                from audio import toml
                toml.loads(data.decode("utf-8"))
                good = True
            else:
                good = ext in PICTURES and not name.startswith("themes/")
                _picture(data, name)
            if not good or os.path.basename(name).startswith("."):
                raise ValueError(name)
        self.active = about.get("active") if about.get("active") in self.cfgs else next(iter(self.cfgs))
        self.paths = {n: p for n, p in (about.get("paths") or {}).items() if isinstance(p, str) and os.path.isabs(p)}
        self.language = about.get("language") if about.get("language") in i18n.LANGUAGES else None
        self.theme = about.get("theme") if re.fullmatch(r"[\w-]{1,40}", str(about.get("theme"))) else None
        self.streamer = about.get("streamer") if isinstance(about.get("streamer"), dict) else None
        m = about.get("mic")
        self.mic = m and (mic.clean(m["now"]), str(m.get("template"))[:60],
                          {str(k)[:60]: mic.clean(v, mic.SOUND) for k, v in list((m.get("own") or {}).items())[:200]})

    def starts(self):
        """What buttons in here would start on this PC."""
        out = []

        def look(text):
            if STARTS.match(text):
                out.append(text)
            return text
        _each(self.cfgs, look)
        return list(dict.fromkeys(out))

    def harmless(self):
        """Take these buttons away."""
        for name, cfg in self.cfgs.items():
            self.cfgs[name] = _each(cfg, lambda s: "none" if STARTS.match(s) else s)

    def _place(self, spec):
        """Where a file of the archive is from now on: where it was if it is still there."""
        name = spec[len(REF):]
        if not spec.startswith(REF):
            return spec
        if name not in self.files:
            return ""
        try:
            with open(self.paths[name], "rb") as f:
                if f.read(BIGGEST + 1) == self.files[name]:
                    return self.paths[name]
        except (KeyError, OSError, ValueError):
            pass
        return _dir(*name.split("/"))

    def restore(self, current=None):
        """Write it. -> (name of the profile to use, the copy of the state before or None).
        A shared profile is added under a free name, with the device settings of `current`."""
        for cfg in self.cfgs.values():
            _media(cfg, lambda s, sound: self._place(s))
        out = {_dir(*n.split("/")): d for n, d in self.files.items()}
        if self.kind == "profile":
            from configui import blank_page
            new = self.cfgs[self.active]
            new["pages"] = new["pages"] or [blank_page(1)]
            cfg = {k: v for k, v in (current or {}).items() if k not in ("pages", "ui", "config_version")}
            cfg = {"config_version": 1, **cfg, "ui": {**(current or {}).get("ui", {}), **new["ui"]}, "pages": new["pages"]}
            name, taken, n = self.active, [x.lower() for x in profiles.names()], 1
            base = name = "Shared" if name == profiles.DEFAULT else name
            while name.lower() in taken:
                n += 1
                name = "%s %d" % (base[:26].strip(), n)
            out[profiles.path(name)] = _dump(cfg).encode("utf-8")
            _all_or_nothing(out)
            return name, None
        before = _dir("backup.tar.gz")
        with _one:
            write(before)                        # what is there now, so that this can be undone
        for name, cfg in self.cfgs.items():
            have = next((n for n in profiles.names() if n.lower() == name.lower()), name)
            out[profiles.path(have)] = _dump(cfg).encode("utf-8")
            if name == self.active:
                active = have
        for f, v in (("language", self.language), ("theme", self.theme), ("active_profile", active)):
            if v:
                out[_dir(f)] = (v + "\n").encode()
        if self.streamer:
            out[_dir("streamer.json")] = json.dumps(self.streamer).encode()
        if self.mic:
            now, template, own = self.mic
            out[_dir("mic.json")] = json.dumps({"now": now, "template": template, "own": own}, indent=1).encode()
        _all_or_nothing(out)
        return active, before


def _all_or_nothing(out):
    """{path: bytes}. The files that were there stay as .bak if they are profiles, and come back if one write fails."""
    had = {}
    try:
        for path, data in out.items():
            try:
                with open(path, "rb") as f:
                    had[path] = f.read()
            except FileNotFoundError:
                had[path] = None
            if had[path] is not None and had[path] != data and path.endswith(".toml"):
                _put(path + ".bak", had[path])
            if had[path] != data:
                _put(path, data)
    except OSError:
        for path, data in had.items():
            try:
                os.unlink(path) if data is None else _put(path, data)
            except OSError:
                pass
        raise


def selftest():
    import tempfile
    from PIL import Image
    saved, ok = (paths.default_config, i18n._lang), []

    def check(name, good):
        ok.append(bool(good))
        if not good:
            print("  backup: %s: FAIL" % name)

    def home(d, name):
        os.makedirs(os.path.join(d, name), exist_ok=True)
        paths.default_config = lambda: os.path.join(d, name, "config.toml")

    def pack(path, members, kind="all"):
        about = {"app": APP, "format": FORMAT, "kind": kind, "active": "Default"}
        with tarfile.open(path, "w:gz") as t:
            for n, data in [("backup.json", json.dumps(about).encode())] + members:
                info = n if isinstance(n, tarfile.TarInfo) else tarfile.TarInfo(n)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))

    def refused(path):
        try:
            Backup(path)
        except ValueError:
            return True
    with tempfile.TemporaryDirectory() as d:
        try:
            i18n._lang = "en"
            home(d, "a")
            pic, snd, arc = os.path.join(d, "SECRET-user.jpg"), os.path.join(d, "horn.wav"), os.path.join(d, "x.tar.gz")
            exif = Image.Exif()
            exif[0x010E] = "SECRET-place"
            Image.new("RGB", (40, 30), "red").save(pic, exif=exif)
            with open(snd, "wb") as f:
                f.write(b"RIFF1234")
            page = {"name": "One", "lanes": ["hw:mic", "discord:user:901/SECRET-Kim", "default", ""],
                    "buttons": ["cmd:echo SECRET-cmd", "sound:" + snd, "discord:channel:11/SECRET-room", "obs:scene:Game"],
                    "icons": [pic, "mic", "", ""], "labels": ["Mic", "SECRET-Kim", "PC", ""], "colors": [["red", "orange"], "blue"],
                    "button_icons": ["mic", "", "", ""], "button_labels": ["Do", "Horn", "SECRET-room", "Game"]}
            cfg = {"config_version": 1, "settings": {"volume_step": 2}, "ui": {"background": pic}, "pages": [page],
                   "stream200": {"poll_hz": 50, "routes": {"chat": "SECRET-app"}}}
            for name in ("config.toml", "profiles/Work.toml"):
                _put(_dir(*name.split("/")), _dump(cfg).encode())
            for name in ("obs.json", "discord.json", "twitch.json"):
                _put(_dir(name), b'{"password": "SECRET-login"}')
            _put(_dir("language"), b"de\n")
            i18n._lang = None
            r = write(arc)
            raw = gzip.open(arc).read()
            check("complete", r["profiles"] == 2 and r["files"] == 2 and not r["missing"])
            check("no sign-in in the file", b"SECRET-login" not in raw and b"obs.json" not in raw and b"discord.json" not in raw and b"twitch.json" not in raw)
            check("readable by the user only", os.name == "nt" or os.stat(arc).st_mode & 0o77 == 0)
            b = Backup(arc)
            check("commands are found", b.starts()[:1] == ["cmd:echo SECRET-cmd"] and len(b.starts()) == 2)
            check("chat messages: personal, and shown before", all(r.match("twitch:chat:x") and r.match("twitch:announce:blue:x") and not r.match("twitch:clip") for r in (PERSONAL, STARTS))
                  and STARTS.match("twitch:ad:30") and STARTS.match("twitch:rule:clear") and not STARTS.match("twitch:rule:slow"))
            os.unlink(pic)
            home(d, "b")
            _put(_dir("discord.json"), b"mine")
            _put(_dir("config.toml"), _dump({"pages": []}).encode())
            i18n._lang = None
            name, before = b.restore()
            with open(_dir("config.toml"), "rb") as f:
                got = _load(f.read())
            icon = got["pages"][0]["icons"][0]
            check("restored", name == "Default" and profiles.names() == ["Default", "Work"] and got["settings"] == cfg["settings"]
                  and got["pages"][0]["buttons"] == page["buttons"] and icon.startswith(_dir("files")) and os.path.isfile(icon))
            with open(_dir("discord.json"), "rb") as f:
                check("sign-in stays", f.read() == b"mine")
            i18n._lang = None
            check("language, state before", i18n.language() == "de" and Backup(before).cfgs == {"Default": {"pages": []}})
            check("automatic", auto() and Backup(own()[0]).cfgs.keys() == {"Default", "Work"})
            check("automatic: only after a change", not auto())
            good = _dir("config.toml")
            with open(good, "rb") as f:
                text = f.read()
            from firstrun import TEMPLATE
            with open(TEMPLATE, "rb") as f:
                plain = f.read()
            os.rename(_dir("profiles"), _dir("away"))
            for bad in (b"[[", plain):
                _put(good, bad)
                check("automatic: a good one stays", not auto() and len(Backup(own()[0]).cfgs) == 2)
            os.rename(_dir("away"), _dir("profiles"))
            _put(good, text.replace(b"volume_step = 2", b"volume_step = 3"))
            check("automatic: replaced, only one", auto() and Backup(own()[0]).cfgs["Default"]["settings"] == {"volume_step": 3}
                  and [f for f in os.listdir(_dir()) if "backup" in f] == ["backup.tar.gz"])
            Image.new("RGB", (40, 30), "red").save(pic, exif=exif)
            r = write(arc, "Mine", cfg)
            raw = gzip.open(arc).read()
            check("shared: nothing personal", b"SECRET" not in raw and len(r["gone"]) == 3 and r["files"] == 2)
            for want in ("Mine", "Mine 2"):
                name, before = Backup(arc).restore({"settings": {"volume_step": 5}})
                with open(profiles.path(name), "rb") as f:
                    got = _load(f.read())
                check("shared: added", name == want and before is None and got["settings"] == {"volume_step": 5}
                      and got["pages"][0]["buttons"][0] == "none" and got["pages"][0]["buttons"][3] == "obs:scene:Game"
                      and os.path.isfile(got["ui"]["background"]))
            good = ("profiles/Default.toml", _dump(cfg).encode())
            link = tarfile.TarInfo("files/picture-0123456789abcdef.png")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            pack(arc, [good, ("../evil", b"x"), ("/tmp/evil", b"x"), ("obs.json", b"x"), ("files/../../x.png", b"x"), (link, b"")])
            check("other names are ignored", not Backup(arc).files)
            b = Backup(arc)
            b.harmless()
            check("commands taken away", not b.starts() and b.cfgs["Default"]["pages"][0]["buttons"][3] == "obs:scene:Game")
            for what, members in (
                    ("no picture", [good, ("files/picture-0123456789abcdef.png", b"#!/bin/sh")]),
                    ("program as a sound", [good, ("files/sound-0123456789abcdef.sh", b"x")]),
                    ("line break in a text", [("profiles/Default.toml", b'pages = [{name = "a\\nbuttons = 1"}]')]),
                    ("wrong kind of value", [("profiles/Default.toml", b"pages = [{lanes = 5}]")]),
                    ("no colour", [("profiles/Default.toml", b'pages = [{colors = ["nope"]}]')]),
                    ("odd key", [("profiles/Default.toml", b'pages = []\n"a b" = 1')]),
                    ("name of a profile", [("profiles/..x.toml", good[1])]), ("twice", [good, good]), ("empty", [])):
                pack(arc, members)
                check(what, refused(arc))
            with gzip.open(arc, "wb", 1) as f:
                for _ in range((TOTAL >> 20) + 1):
                    f.write(bytes(1 << 20))
            check("bomb", refused(arc))
            with open(arc, "wb") as f:
                f.write(b"no archive")
            check("another file", refused(arc))
        finally:
            paths.default_config, i18n._lang = saved
    print("  backup: write, restore, share, bad files: %s" % ("OK" if all(ok) else "FAIL"))
    return all(ok)
