# Status

What was tested, and what was not. Every test was done by hand with the device plugged into a real PC, not in a virtual
machine. Update this page after every device test.

## Linux systems

The same list of steps was gone through on each system, on 2027-01-01 and 2027-01-02. SteamOS is the system the software
is developed on; it was not gone through with this list, see [Functions](#functions).

| | Ubuntu | Linux Mint | Fedora | CachyOS | Bazzite |
|---|:-:|:-:|:-:|:-:|:-:|
| Version | 26.04.1 | 27 | 45.1.4 | 261123 | 45.20261228 |
| Desktop | GNOME | Cinnamon | KDE | KDE | KDE |
| Version of this software | 1.7.4 | 1.7.5-beta.3 | 1.7.5-beta.5 | 1.7.5-beta.7 | 1.7.5-beta.8 |
| Start and setup | yes | yes | yes | yes | yes |
| Display, and the window in German | yes | yes | yes | yes | yes |
| Both sound devices, two minutes without dropouts | yes | yes | yes | yes | yes |
| Microphone: only the voice is in the recording | yes | yes | yes | yes | yes |
| Knobs, mute, creator and audience mix, page button | yes | yes | yes | yes | yes |
| Changes in the window appear on the device | yes | yes | yes | yes | yes |
| Streamer mode and compact view | yes | yes | yes | yes | yes |
| Unplugged and plugged in again while running | yes | yes | yes | yes | yes |
| Starts at login, keeps its settings after a restart | yes (1.7.5-beta.2) | yes | yes | yes | yes |
| Tray icon | yes | yes | yes | yes | yes |
| Microphone templates | yes | yes | yes | yes | yes |
| Button opens a website | yes | yes | yes | yes | yes |
| Button presses a shortcut | no | yes | yes | yes | yes |
| Themes and backgrounds | yes | yes | yes | yes | yes |
| Discord and games move to their knobs by themselves | – | – | – | – | – |
| Button plays a sound | – | – | – | – | – |
| Restoring a backup | – | – | – | – | – |
| Update search | – | – | – | – | – |

– = not tested there.

What came up:

- **Ubuntu, Linux Mint, Fedora:** the downloaded file has to be allowed to run first. On Ubuntu, it does not start from the
  desktop folder, but it does from Downloads.
- **Ubuntu:** the shortcut field was missing in 1.7.4. Fixed since, but not tried again on Ubuntu.
- **Linux Mint:** a hum from the XLR input on the test PC. It is not there on the SteamOS PC with the same device.
- **Fedora:** the access rule was rejected up to 1.7.5-beta.4, fixed in beta.5.
- **Ubuntu** ran on a weak PC and felt a little slow. Changing the page took 0.05 to 0.65 seconds there.

## Functions

Tested on SteamOS, unless it says otherwise.

| Function | State |
|---|---|
| Start-up configuration, telemetry, knobs 1–4 | verified 2026-12-25 |
| `hw:` lanes for microphone, system, Discord, game; creator and audience mix | verified 2026-12-25 |
| `Hercules_XLR_Pure` in Discord, independent of knob 1 | verified 2026-12-25 |
| Automatic routing of Discord and games | verified 2026-12-25 |
| Restart keeps levels and an edited config | verified 2026-12-25 |
| Display after plugging in while running (waits 8 s) | verified 2026-12-25 |
| Unplug and replug while running, tray process | verified 2026-12-25 (the device forgets its levels without power) |
| Start without device, plugged in later | verified 2027-01-02 |
| Mute by action button: microphone, system | verified 2026-12-25 |
| Mute by knob push, inside the device, selected mix only | verified 2026-12-25 (knobs 2 and 4 in both mixes, 3 in creator) |
| Display shows a mute per mix | verified 2026-12-25 |
| Line in, music and aux as knob lanes | not verified |
| Creator / audience button in the telemetry | verified 2026-12-25 |
| Page and speaker button, button LEDs, microphone mute inside the device | verified 2026-12-25 |
| Display: background, icons, labels, bar colours of page 1 | verified 2026-12-25 |
| Page change with tracks and display | verified 2026-12-25 |
| Display: order of the two bar colours | not verified |
| Display: icons, labels and level bars of programs (page 2) | verified 2026-12-25 |
| Display: muted knob turns grey | verified 2026-12-25 |
| Editor: profiles, reset, language, About, restart in the same process | verified on SteamOS |
| Editor: changes appear on the device at once | verified 2026-12-25, background picture included |
| AppImage 1.3.0-beta.3: first start without any settings, knobs, buttons, editor, replug, restart | verified 2026-12-25 |
| Window at the start (sound devices, guide, tick box) | verified 2026-12-26 |
| Update from a beta to the finished version, update window, editor changes to the new version | verified 2026-12-26 |
| Update search 3 s after the start | simulated only |
| OBS: connection, scenes, recording, button lights and colours on the display | on the device, with OBS 33.0.3 (64-bit) on a Windows computer at home |
| Pin: the device keeps its page | on the device |
| OBS: sources, filters, media, profiles, collections, volume on the knobs | works (OBS 33.0.3 on Windows) |
| OBS: a running stream | simulated only |
| Discord: sign-in, muting yourself, sound off, channels, hanging up, talk mode, volumes of output and microphone on the knobs | on the device, with Discord as Flatpak on SteamOS |
| Discord: muting members and their volume | simulated only |
| Discord: renewing the permission after days | simulated only |
| Twitch: sign-in, chat message, announcement, rules of the chat | verified 2026-12-31 |
| OBS on the same computer under SteamOS: connection, scene by button | verified 2027-01-02 |
| `Hercules_Audience` as an input in OBS | not verified in OBS, only with a test tone |
| Twitch: clip, marker, viewers, ad while live, end of the permission | simulated only |
| Twitch: shield mode | simulated only |
| Report a problem, suggest an idea: the buttons | verified 2027-01-02 with 1.7.6-beta.1 |
| Other distributions | not tested, reports are welcome |
