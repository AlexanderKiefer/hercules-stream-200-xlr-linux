# Status

What was verified on hardware (SteamOS). Update it after every device test.

| Function | State |
|---|---|
| Start-up configuration, telemetry, knobs 1–4 | verified 2026-12-25 |
| `hw:` lanes for microphone, system, Discord, game; creator and audience mix | verified 2026-12-25 |
| `Hercules_XLR_Pure` in Discord, independent of knob 1 | verified 2026-12-25 |
| Automatic routing of Discord and games | verified 2026-12-25 |
| Restart keeps levels and an edited config | verified 2026-12-25 |
| Display after plugging in while running (waits 8 s) | verified 2026-12-25 |
| Unplug and replug while running, tray process | verified 2026-12-25 (the device forgets its levels without power) |
| Start without device | not verified |
| Mute by action button: microphone, system | verified 2026-12-25 |
| Mute by knob push, inside the device, selected mix only | verified 2026-12-25 (knobs 2 and 4 in both mixes, 3 in creator) |
| Display shows a mute per mix | verified 2026-12-25 |
| Line in, music and aux as knob lanes | not verified |
| Creator / audience button in the telemetry | verified 2026-12-25 |
| Page and speaker button, button LEDs, microphone mute inside the device | verified 2026-12-25 |
| Display: background, icons, labels, bar colours of page 1 | verified 2026-12-25 |
| Page change with tracks and display | verified 2026-12-25 |
| Display: picture as background, order of the two bar colours | not verified |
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
| OBS on the same computer under SteamOS: connection | verified 2026-12-31 |
| Twitch: clip, marker, viewers, ad while live, end of the permission | simulated only |
| Twitch: shield mode | simulated only |
| Other distributions | not verified |
