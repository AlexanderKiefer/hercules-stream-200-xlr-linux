"""choices.py — sound sources and button actions with their names and icons (config editor).

suggest() gives the name and icon that fit an action or a source; the editor uses them for the
display as long as the user has not written something else.
"""
import os
import re

import i18n
import obs
from i18n import T

# (value, name, icon); "app" stands for a program of the PC, "" for nothing
SOURCES = [("hw:mic", "XLR", "mic"), ("hw:system", "System", "volume"), ("hw:game", "Game", "game"),
           ("hw:chat", "Chat", "voice"), ("hw:music", "Music", "music"), ("hw:aux", "Aux", "cable"),
           ("hw:linein", "Line In", "cable"), ("hw:optical", "Optical", "optical"),
           ("app", "Program", "apps"), ("", "Empty", "none")]
ACTIONS = [("mute", "Mute", "volume-mute"), ("hold", "Hold", "hold"), ("solo", "Solo", "star"),
           ("vol", "Volume", "volume-up"), ("mix", "Levels", "sliders"),
           ("media", "Media", "play-pause"), ("sound", "Sound", "bell"), ("open", "Website", "browser"),
           ("file", "File", "file"), ("app", "Program", "apps"),
           ("key", "Shortcut", "keyboard"), ("page", "Page", "pages"), ("profile", "Profile", "profile"),
           ("cmd", "Command", "terminal"), ("none", "Nothing", "none")]
MEDIA = [("playpause", "Play / Pause", "play-pause"), ("next", "Next track", "next"),
         ("prev", "Previous track", "previous"), ("stop", "Stop", "stop")]
OBS = [("obs:scene", "Scene", "monitor"), ("obs:record", "Recording", "record"), ("obs:stream", "Stream", "stream"),
       ("obs:source", "Source", "eye"), ("obs:filter", "Filter", "filter"), ("obs:media", "Audio file", "music"),
       ("obs:profile", "Profile", "profile"), ("obs:collection", "Collection", "pages")]
OBS_SOURCES = [("obs:desktop", "Desktop", "volume"), ("obs:mic", "Mic/Aux", "mic"), ("obs:input", "Other", "sliders")]
DISCORD = [("discord:mute", "Mic off", "mic-mute"), ("discord:deaf", "Sound off", "volume-mute"),
           ("discord:channel", "Channel", "voice"), ("discord:leave", "Hang up", "stop"),
           ("discord:mode", "Talk mode", "chat"), ("discord:user", "Member", "profile"),
           ("discord:uservol", "Volume", "volume-up")]
DISCORD_SOURCES = [("discord:output", "Output", "volume"), ("discord:input", "Mic", "mic"), ("discord:user", "Member", "profile")]
TWITCH = [("twitch:clip", "Clip", "video"), ("twitch:marker", "Marker", "star"), ("twitch:chat", "Message", "chat"),
          ("twitch:viewers", "Viewers", "eye"), ("twitch:announce", "Announce", "megaphone"),
          ("twitch:shield", "Shield", "shield"), ("twitch:rule", "Chat", "filter"), ("twitch:ad", "Ad", "monitor")]
RULES = [("followers", "Followers only"), ("subscribers", "Subscribers only"), ("emotes", "Emotes only"),
         ("slow", "Slow mode"), ("clear", "Clear chat")]
SCHEMES = [a[0] for a in ACTIONS] + ["obs", "discord", "twitch"]
PAGES = [("next", "Next page", "arrow-right"), ("prev", "Previous page", "arrow-left")]
PC = [("default", "Standard output"), ("mic", "Standard microphone"), ("browser", "Browser"),
      ("game", "Games (programs)")]
SHORT = {"default": "Output", "master": "Output", "mic": "Microphone", "browser": "Browser", "game": "Games"}
STEPS = ["+2", "+5", "+10", "-2", "-5", "-10", "100", "75", "50", "25", "0"]
MIXES = [("creator", "Creator mix"), ("audience", "Audience mix")]
START = {"mute": "hw:mic", "hold": "hw:mic", "solo": "hw:mic", "vol": "default:+5", "media": "playpause", "page": "next",
         "twitch:ad": "30"}
# names in the supplied configuration that say the same as a suggestion
SUPPLIED = {"Discord", "Mute Discord", "Master", "Browser", "Video", "Spotify"}


def split(action):
    """'scheme:argument' -> both, ("none", "") if there is no action."""
    scheme, _, arg = (action or "").strip().partition(":")
    return (scheme, arg.strip()) if scheme in SCHEMES and arg.strip() else ("none", "")


def tile(action):
    """The field an action belongs to: a file is opened like a website, OBS has one for each action."""
    scheme, arg = split(action)
    if scheme in ("obs", "discord", "twitch"):
        return scheme + ":" + arg.partition(":")[0]
    return "file" if scheme == "open" and arg[:1] in "/~" else scheme


def plugin(value):
    """Whose fields a source or an action is among."""
    who, colon, _ = value.partition(":")
    return {"obs": "OBS", "discord": "Discord", "twitch": "Twitch"}.get(who if colon else "", "Default")


def source_tile(lane):
    """The field of a knob, "app" for programs."""
    if lane.startswith(("obs:", "discord:")):
        return ":".join(lane.split(":")[:2])
    return lane if _name(lane, SOURCES) else "app"


def _name(value, table):
    return next((row for row in table if row[0] == value), None)


def suggest_source(lane, tr=T):
    """(name, icon) for a knob."""
    row = _name(lane, SOURCES) or _name(lane, OBS_SOURCES)
    if lane.startswith("discord:"):
        name = obs.unpair(lane.partition(":")[2].partition(":")[2])[1]
        return ("Discord", "voice") if lane == "discord:output" else (name[:12] or tr("Mic"), "profile" if name else "mic")
    if lane.startswith("obs:input:"):
        return lane[10:][:12], "sliders"
    if not lane:
        return "", ""
    if row:
        return tr(row[1]), row[2]
    return ((tr(SHORT[lane]) if lane in SHORT else lane.split("|")[0].capitalize()[:12]),
            {"mic": "mic", "browser": "browser", "game": "game", "default": "volume", "master": "volume"}.get(lane, "apps"))


def suggest_action(action, apps=None, pages=(), tr=T):
    """(name, icon) for a button."""
    scheme, arg = split(action)
    if scheme == "none":
        return "", ""
    if scheme in ("mute", "hold"):
        icon = "hold" if scheme == "hold" else "mic-mute" if arg in ("hw:mic", "mic") else "volume-mute"
        name = "" if arg == "all" else dict(MIXES).get(arg)
        name = tr("Mute all") if name == "" else tr("Mute %s") % (name[:-4] if name else suggest_source(arg, tr)[0])
        return name, icon
    if scheme == "solo":
        return tr("Only %s") % suggest_source(arg, tr)[0], "star"
    if scheme == "mix":
        return tr("Set levels"), "sliders"
    if scheme == "key":
        return arg.partition("=")[0][:16], "keyboard"
    if scheme == "vol":
        step = arg.rpartition(":")[2]
        if step.isdigit():
            return step + " %", "volume"
        up = step[:1] != "-"
        return tr("Louder" if up else "Quieter"), "volume-up" if up else "volume-down"
    if scheme in ("media", "page"):
        row = _name(arg, MEDIA if scheme == "media" else PAGES)
        if row:
            return tr(row[1]), row[2]
        return (pages[int(arg)][:16] if arg.isdigit() and int(arg) < len(pages) else tr("Page")), "pages"
    if scheme == "app":
        name = (apps or {}).get(arg, arg)
        return name[:16], {"obs": "record", "discord": "voice", "steam": "game"}.get(name.lower().split()[0], "apps")
    if scheme == "open":
        host = re.sub(r"^[a-z]+://(www\.)?", "", arg).split("/")
        return ((os.path.basename(arg.rstrip("/")), "file") if arg[0] in "/~" else (host[0][:16], "browser"))
    if scheme == "sound":
        return os.path.splitext(os.path.basename(arg))[0][:16], "bell"
    if scheme == "profile":
        return arg[:16], "profile"
    if scheme == "discord":
        row = _name(tile(action), DISCORD) or DISCORD[0]
        arg, icon = arg.partition(":")[2], row[2]
        if row[0] == "discord:uservol":
            step, _, arg = arg.partition(":")
            icon = {"+": "volume-up", "-": "volume-down"}.get(step[:1], "volume")
        return obs.unpair(arg)[1][:16] or tr(row[1]), icon
    if scheme == "twitch":
        row = _name(tile(action), TWITCH) or TWITCH[0]
        arg = arg.partition(":")[2].strip()
        if row[0] == "twitch:rule":
            return tr(dict(RULES).get(arg, row[1]))[:16], "stop" if arg == "clear" else row[2]
        if row[0] == "twitch:announce":          # the colour is in front of the text
            arg = arg.partition(":")[2].strip()
        return (arg[:16] if row[0] != "twitch:ad" else "") or tr(row[1]), row[2]
    if scheme == "obs":
        row = _name(tile(action), OBS) or OBS[0]
        name = arg.partition(":")[2]
        if row[0] in ("obs:source", "obs:filter"):
            name = obs.unpair(name)[1]
        return name[:16] or tr(row[1]), row[2]
    return tr("Command"), "terminal"


def is_suggested(text, suggest, *args):
    """Is `text` empty or what suggest() gives in any language, so that it may be replaced?"""
    return not text.strip() or text in SUPPLIED or any(
        text == suggest(*args, tr=lambda t, w=i18n.table(code): w.get(t, t))[0] for code in i18n.LANGUAGES)
