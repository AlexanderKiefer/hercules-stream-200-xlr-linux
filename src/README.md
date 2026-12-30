# `src/` module map

Plain Python in one flat package. Device details: [../docs/STREAM200.md](../docs/STREAM200.md), packaging
and runtime: [../docs/RUNTIME.md](../docs/RUNTIME.md).

| Module | Role |
|---|---|
| `ui.py` | Entry point: checks, config, single instance, tray start. |
| `stream200.py` | USB transport, telemetry, control map, daemon, stream routing, console status. |
| `xlr_source.py` | Microphone source, audience mix as an input and one output per device track. |
| `monitors.py` | On which monitor the window is, so that it stays on it. |
| `mic.py` | Settings of the microphone: templates, frames for the device, `mic.json`. |
| `micwin.py` | Its page in the editor. |
| `obs.py` | Connection to OBS (obs-websocket): scenes, recording, stream, sources, filters, media, volumes, `obs.json`. |
| `obswin.py` | Its settings in the editor. |
| `discord.py` | Connection to Discord (local RPC): sign-in, mute, channels, members, volumes, `discord.json`. |
| `discordwin.py` | Its settings in the editor. |
| `twitch.py` | Connection to Twitch (Helix): sign-in with a code, clip, marker, chat and its rules, viewers, ads, `twitch.json`. |
| `twitchwin.py` | Its settings in the editor. |
| `audio.py` | `pactl` backend: streams, volume, mute, button actions. |
| `panel.py` | Draws the display: background, icons, labels, bar colours. |
| `mutes.py` | Mute switches and button LEDs inside the device. |
| `sm200.py` | Splits display data into USB frames. |
| `render.py` | Icons and labels as pixels, colour names (display and editor). |
| `configui.py` | Config editor (Tkinter). |
| `welcome.py` | Window at the start: sound devices to select, link to the quick guide (Tkinter). |
| `tray.py` | Tray icon, autostart, updates (separate process). |
| `updates.py`, `updatewin.py` | Update search and download; update window (Tkinter). |
| `firstrun.py` | Checks at start: tools, udev rule, config. |
| `features.py` | Settings baked into a build. |
| `devices.py` / `usbdev.py` | Supported USB IDs / device lookup with the bundled libusb. |
| `daemonctl.py` | Find and restart the running daemon. |
| `i18n.py` | Language of the visible texts, German table. |
| `profiles.py` | Named configurations: list, switch, create, delete, reset. |
| `runlog.py` / `paths.py` | Log files / all file locations. |
