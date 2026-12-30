<div align="center">

<img src="docs/images/icon.svg" width="96" alt="">

# Hercules Stream 200 XLR Linux Integration

**Your Stream 200 XLR on Linux: mixer, display, buttons and two mixes, set up with the mouse.**

[![Release](https://img.shields.io/github/v/release/AlexanderKiefer/hercules-stream-200-xlr-linux?label=version&color=8b5cf6)](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest)
[![CI](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/actions/workflows/ci.yml/badge.svg)](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/actions/workflows/ci.yml)
![Tested on SteamOS](https://img.shields.io/badge/tested%20on-SteamOS-1a9fff)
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

| | |
|---|---|
| 🎚️ **Two mixes** | *Creator* is what you hear, *Audience* is what your stream gets. Level and mute for each one, mixed in the device. |
| 🔀 **Automatic routing** | Discord and games go to their own output when they start. Your default output is never changed. |
| 🎙️ **Clean inputs** | `Hercules_XLR_Pure` carries only the XLR microphone, `Hercules_Audience` the complete stream mix, for example for OBS. |
| 🔴 **OBS** | Scenes, recording, stream, sources, filters and media on the buttons, volumes on the knobs. OBS can run on another computer at home. |
| 💬 **Discord** | Mute yourself, sound off, join and leave channels and talk mode on the buttons, volumes on the knobs. It needs a free application of your own at Discord, the [guide](docs/GUIDE.md) shows how. |
| 🎛️ **Microphone settings** | Gain, 48 V, noise gate, compressor, limiter and equalizer, with templates. The device does the work. |
| 📺 **Streamer mode** | Only the device in the window: live levels, turn knobs, press buttons, always in front if you like. |
| 📏 **Compact view** | The streamer mode as a small bar, lying or upright, with several pages at once. |
| 💾 **Levels are kept** | The device forgets its levels without power, the software puts them back. |
| 🖱️ **Editor with a picture** | Click a knob or button to set it up. Drag to swap, Ctrl and drag to copy. Changes appear on the device at once. |
| ⌨️ **Button actions** | Mute, push to talk, solo, levels, media keys, sounds, websites, programs, commands, keyboard shortcuts, pages and profiles. |
| 🎨 **Themes and display** | 8 themes, 12 backgrounds, or your own picture, icons, names and bar colours. |
| 🗂️ **Pages and profiles** | As many pages as you need, and a profile for each occasion. |
| 🌍 **Seven languages** | The program speaks English, German, French, Spanish, Brazilian Portuguese, Italian and Polish; the guides are in English and German. [Corrections are welcome](languages/README.md). |
| ⬆️ **Updates** | One file, no installation. New versions are offered in the program and checked before use. |

### Compact view

![Compact view with two pages: icon, knob and button, live levels inside the knobs](docs/images/compact.png)

The ring is the volume, the two halves inside are the live levels: left for you, right for your stream.

### Microphone

![Microphone window: template, gain, level, noise gate, compressor, limiter and equalizer](docs/images/microphone.png)

Choose a template and set the gain, that is enough for a good voice. The green dot shows whether others hear you.

### Themes

![Six of the eight themes: Synthwave, Ocean, Pixel, Round, Light and Contrast](docs/images/themes.png)

A theme is a small text file, so [making your own](themes/README.md) is easy.

### Settings

![Settings: click a knob or button in the picture to set it up](docs/images/settings.png)

## Install

1. Download the AppImage from [Releases](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/releases/latest).
2. Double-click it and confirm the question. On SteamOS that is all. If nothing happens on your system, make it
   executable first: `chmod +x Hercules-Stream-200-XLR-Linux-x86_64.AppImage`

3. In the sound settings, select **Hercules_System** as output and **Hercules_XLR_Pure** as input. Use
   Hercules_XLR_Pure as microphone in Discord too. The *Multichannel* input that Linux may choose by itself
   carries the stream mix, not only the microphone.

The first start offers to install what is missing: `pactl`/`parec`, a config file and the udev rule
that lets your user access the device. On SteamOS the rule needs a password for `sudo` and can be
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

- Tested on SteamOS only. Other distributions with PipeWire should work, reports are welcome.
- The brightness of the display is set with the button on the back of the device, not by the software.
- **Planned:** a backup of profiles.
- **Problems?** Start with `--debug` and add the newest log from `~/.local/state/hercules-stream/` (source checkout:
  `logs/`) to your [issue](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/issues).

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
