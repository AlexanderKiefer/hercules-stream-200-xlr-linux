<div align="center">

<img src="docs/images/icon.svg" width="96" alt="">

# Hercules Stream 200 XLR Linux Integration

**Your Stream 200 XLR on Linux: mixer, display, buttons and two mixes, set up with the mouse.**

[![Release](https://img.shields.io/github/v/release/AlexanderKiefer/hercules-stream-200-xlr-linux?label=version&color=8b5cf6)](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest)
[![CI](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/actions/workflows/ci.yml/badge.svg)](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/actions/workflows/ci.yml)
![Tested on SteamOS, Ubuntu, Linux Mint, Fedora, CachyOS and Bazzite](https://img.shields.io/badge/tested%20on-SteamOS%20%7C%20Ubuntu%20%7C%20Mint%20%7C%20Fedora%20%7C%20CachyOS%20%7C%20Bazzite-1a9fff)
[![License](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)](LICENSE)

[**Download**](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest) · [Quick guide](docs/GUIDE.md) · [Kurzanleitung (Deutsch)](docs/ANLEITUNG.md)

<img src="docs/images/streamer-mode.png" width="672" alt="Streamer mode: the device in the window with live levels">

*Streamer mode: the device as a live picture you can operate with the mouse*

</div>

Use the **Hercules Stream 200 XLR** audio mixer on **Linux and SteamOS** without Windows. The software sets up the
mixer, the display and the buttons, sends Discord and games to their own knobs and keeps two separate mixes:
one for your headphones, one for your stream. In **streamer mode** the window shows the device live, and you
operate it with the mouse.

## Features

| Feature | What it does for you |
|:--|:--|
| **Two&nbsp;mixes** | *Creator* is what you hear, *Audience* is what your stream gets, each with its own levels and mutes. |
| **Automatic&nbsp;routing** | Discord and games find their own knob when they start. Your default output stays as it is. |
| **Clean&nbsp;inputs** | `Hercules_XLR_Pure` is only your microphone, `Hercules_Audience` the finished stream mix, for example for OBS. |
| **Microphone** | Gain, 48 V, noise gate, compressor, limiter and equalizer, with templates. The device does the work. |
| **Streamer&nbsp;mode** | The device live in the window, to watch and to operate. Also as a small bar. |
| **Button&nbsp;actions** | Mute, push to talk, solo, levels, media, sounds, websites, programs, commands, shortcuts, pages and profiles. |
| **OBS** | Scenes, recording, stream, sources and filters on the buttons, volumes on the knobs. Also with OBS on another computer. |
| **Discord** | Mute, sound off, channels and talk mode on the buttons, volumes on the knobs. The [guide](docs/GUIDE.md) shows the setup. |
| **Twitch** | Clip, marker, chat message, announcement, viewers, shield mode, chat rules and ads on the buttons. Connected with one click. |
| **Easy&nbsp;setup** | Click a knob or button in the picture, choose, done. Changes appear on the device at once. |
| **Your&nbsp;look** | 8 themes, 12 backgrounds, or your own picture, icons, names and bar colours. |
| **Pages&nbsp;and&nbsp;profiles** | As many pages as you need, and a profile for each occasion. A profile can be shared as a file. |
| **Backup** | Everything in one file and back again. One is made automatically. |
| **Levels&nbsp;are&nbsp;kept** | The device forgets its levels without power, the software puts them back. |
| **Seven&nbsp;languages** | English, German, French, Spanish, Brazilian Portuguese, Italian and Polish. [Corrections are welcome](languages/README.md). |
| **Updates** | One file, no installation. New versions are offered in the program and checked before use. |

### Streamer mode

![Streamer mode with a page for the stream: the active scene is green, the running recording and the muted microphone are red](docs/images/streamer-mode-2.png)

Click the padlock and all settings disappear. What stays is your Stream 200 XLR as a live picture, and it works like
the real one:

- **See everything at a glance.** Levels, volumes and mutes move live. What is muted or recording is red, the active
  scene is green. So you notice before your viewers do that your microphone is off.
- **Operate it with the mouse.** Press buttons, turn knobs with the wheel or by dragging, change pages. The device
  follows at once, and what you do on the device shows in the window.
- **Set the stream mix without hearing it.** Choose *Audience* in the window and change what your stream gets, while your
  headphones stay on your own mix.
- **Two pages at the same time.** Pin the page on the device and use another one in the window. That is like having
  four more knobs and buttons.
- **Always in sight.** Put it on the second monitor, or keep it in front of the other windows.

### The same as a small bar

![Compact view with two pages: the icons are inside the knobs, volume and live levels are rings around them](docs/images/compact.png)

No room for the large picture? The symbol beside the padlock makes it a small bar, lying or upright, with one page or
several. The outer ring is the volume, the two halves of the inner one are the live levels: left for you, right for your stream. Fields
without a function take no room.

### Microphone

![Microphone window: template, gain, level, noise gate, compressor, limiter and equalizer](docs/images/microphone.png)

Choose a template and set the gain, that is enough for a good voice. The green dot shows whether others hear you.

### Themes

![Six of the eight themes: Synthwave, Ocean, Pixel, Round, Light and Contrast](docs/images/themes.png)

A theme is a small text file, so [making your own](themes/README.md) is easy.

### Settings

![Settings: click a knob or button in the picture to set it up](docs/images/settings.png)

### OBS, Discord and Twitch

![The Twitch actions for a button: clip, marker, message, viewers, announce, shield, chat and ad](docs/images/twitch.png)

Drag an action onto a button. The button shows on the device what is going on: the active scene is green, a running
recording is red, a clip says whether it has worked. What cannot be undone, like ending the stream or clearing the chat,
needs a press of a second. The sign-in stays on your computer and is never part of a profile or a backup. Clip, marker,
viewers and ads are new and have not been tried in a real stream yet: [reports are welcome](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/issues/new/choose).

## Install

1. Download the AppImage from [Releases](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest).
2. Double-click it and confirm the question. On SteamOS that is all. If nothing happens, allow it to run first: leave it
   in **Downloads**, right-click → **Properties**, switch on **Executable as Program** (Ubuntu) or allow running it under
   **Permissions** (Linux Mint, KDE), then double-click it again.
   In a terminal: `chmod +x Hercules-Stream-200-XLR-Linux-x86_64.AppImage`

3. In the sound settings, select **Hercules_System** as output and **Hercules_XLR_Pure** as input. Use
   Hercules_XLR_Pure as microphone in Discord too. The *Multichannel* input that Linux may choose by itself
   carries the stream mix, not only the microphone.

The first start asks once for what is missing: the permission to use the device (a udev rule) and, on some systems, a
small package for the sound (`pactl`/`parec`). On SteamOS the rule needs a password for `sudo` and can be
lost with a large system update; start the program again to reinstall it.

<details>
<summary><b>The outputs do not appear</b></summary>

Select the *Multichannel* or *Pro Audio* profile for the Hercules in the sound settings and restart the program.

</details>

<details>
<summary><b>Run from source</b></summary>

Python 3.9+, `libusb-1.0`, PipeWire with `pactl`/`parec`, and `rsvg-convert` for the icons.

```sh
./setup.sh     # Python environment, udev rule, config.toml
./start.sh
```

</details>

## The knobs at the start

| Knob | *Creator* chosen: what you hear | *Audience* chosen: what your stream hears |
|---|---|---|
| 1 | Your own microphone. Discord keeps receiving it, even at 0. | Your microphone |
| 2 | System sound | System sound |
| 3 | How loud the people in Discord are for you | Whether and how loud the stream hears them |
| 4 | Games (Wine/Proton, Steam, gamescope) | Games |

You can change all of them. Everything in the config file is described in [Configuration](docs/CONFIGURATION.md).

## Good to know

- Tested on SteamOS, Ubuntu 26.04, Linux Mint 27, Fedora 45 (KDE), CachyOS (KDE) and Bazzite (KDE), each on a real PC with the device plugged in, not in a virtual machine. [What was tested, and what was not](docs/STATUS.md). Other distributions with PipeWire should work, reports are welcome.
- The brightness of the display is set with the button on the back of the device, not by the software.
- **Problems or ideas?** Use **Report a problem…** and **Suggest an idea…** in the settings. The report shows you everything
  that is in it and leaves out names and passwords. Or go straight to the [forms](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/issues/new/choose).

## Why this project exists

I used to stream with two PCs: my gaming PC runs SteamOS, and a second PC was there for OBS, Discord and the
Hercules, because there was no Linux software for the Stream 200 XLR.

But I did not always want to run both PCs. Whenever I just wanted to play, I had to change the cabling first.
On top of that came ground noise on the AUX connection, problems with TOSLINK, a switch for keyboard and mouse,
and so on. So I wanted a Linux version of my own: one PC, one device, no cables to change.

While researching I found [hercules-stream-linux](https://github.com/cont1nuity/hercules-stream-linux) by
cont1nuity. It did not fully support the Stream 200 XLR, but it was a very good base to build on. Thank you!

## Credits and license

Unofficial project, not affiliated with Hercules or Guillemot.

Based on [hercules-stream-linux](https://github.com/cont1nuity/hercules-stream-linux) by cont1nuity,
which supports the **Hercules Stream 100**. If you have that device, use the original project.

GPL-3.0-or-later, see [LICENSE](LICENSE). The Noto Sans fonts are under the SIL Open Font License 1.1
([fonts/OFL.txt](fonts/OFL.txt)). Hercules is a trademark of Guillemot Corporation S.A.
