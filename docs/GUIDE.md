# Quick guide

[Deutsch](ANLEITUNG.md)

The Hercules mixes the sound itself. The software gives it its settings, sends your programs to the right
track and draws the display. Everything here describes the **Default** profile: the state after the first
start or after **Reset to default**.

## First start

1. Connect the Hercules and start the software. If something is missing, it offers to set it up.
2. In the Linux sound settings, select **Hercules_System** as output and **Hercules_XLR_Pure** as input. On
   its own, Linux often uses "Hercules Stream 200 XLR Multichannel" as input. That carries the stream mix,
   so games and system sound too, not only your microphone. A window at the start shows whether both
   are right. The tick box in it switches it off.
3. In Discord, select **Hercules_XLR_Pure** as microphone and leave the output on "Default".

After plugging in it takes about 8 seconds until the display shows your page. Without a Hercules the
software waits. The tray menu shows whether it is connected.

## Two mixes

| Mix | Who hears it | Bars on the display |
|---|---|---|
| **Creator** | you | left pair |
| **Audience** | your stream | right pair |

The **Creator / Audience** button selects the mix. The knobs change only this mix, and the headphones play
it. That way you can check what your stream hears. Switch back to Creator afterwards.

## Page 1: Main

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Knob** | Microphone | System | Discord | Games |
| **Button** | Mute XLR | Mute System | Mute Discord | Mute Game |

- **Turn a knob:** volume in the selected mix.
- **Press a knob:** mute, in the selected mix only. The bars of this mix lose their colour.
- **Press a button:** mute in both mixes. Icon and name turn grey.
- **Knob 1** sets how loud you hear yourself. Discord gets your microphone even at 0.
- **Mute XLR** switches the microphone off for everyone, Discord included. The button is red while it is on.

Discord and games go to their own track when they start. Everything else runs through System.

## Page 2: Media

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Knob** | Spotify | Browser | VLC / mpv | Default output |
| **Button** | Mute Spotify | Mute Browser | free | next page |

Here the software sets the volume of the programs in Linux. That is why there is only one pair of bars, and
turning and pressing affect both mixes. A program appears once it plays sound.

## Buttons on the right

| Button | Function |
|---|---|
| Speaker | mutes all tracks in the device, press again to undo |
| Page | next page |
| Creator / Audience | selects the mix |
| Link | function of the device, the software does not change it |

**Careful:** it is not tested whether others in Discord still hear you while the speaker button is on. Use
**Mute XLR** to mute yourself safely.

Set the brightness with the button on the back (three steps).

## Changing settings

![Settings](images/settings.png)

Click the tray icon, then **Configure…**.

- Changes appear on the device at once. **Save** keeps them, **Revert** goes back to the saved state.
- **Match:** `hw:…` is a track in the device. A program name such as `spotify`, `browser` or `default` is
  controlled in Linux. Separate several names with `|`.
- **Pages:** **+** adds one. A double click on the name renames it, so does the menu **⋯** beside it. There you can delete
  it, too.
- **Theme** (top right) changes the look of the window.
- **Background:** a colour, one of the 12 supplied pictures or your own, ideally 480 × 272 pixels.
- **Profiles:** **New…** makes a copy. A profile is in use as soon as you select it.
- **Reset to default** exists only for the Default profile. The previous state stays as `config.toml.bak`.

### Backup and sharing

Under **Settings**, row **Backup**:

- **Back up…** puts everything into one file: profiles, pictures, sounds, own themes and the microphone. Best keep a copy
  outside the PC, too.
- **Restore…** brings it all back, on another PC, too.
- **Automatic backup:** the software makes one by itself and replaces it when something has changed. There is only ever
  this one, you find it under **Restore…**. After restoring it holds your state before.
- **Share profile…** is at the top in the menu **⋯** beside the profile. It is for giving away and holds only the profile you see. Commands, websites and files on buttons and
  channels and members of Discord are left out. For the other person it is added as a new profile.

The sign-in to OBS, Discord and Twitch is never in the file, connect them again on a new PC. Volumes are not in it either. If a
file starts something on your PC, the software shows you what before. With files from others, choose **No** when in doubt.

Whether the software starts at login and looks for updates is chosen in the window at the first start, under **Settings** or in
the tray menu.

## Button actions

| Action | What happens |
|---|---|
| Mute source / Hold | switch a source, or only while you press (with a muted source: push to talk) |
| Solo | mutes all other tracks of the device, the next press brings them back |
| Volume / Set levels | one source louder, quieter or fixed / several tracks at once |
| Media, Sound | play / pause, change the track, play a sound file |
| Website, File, Program, Command | open or start |
| Shortcut | presses keys like a keyboard (on some systems press **Allow…** once first) |
| Page, Profile | change |
| Discord | microphone, sound, voice channel and more, see [Discord](#discord-on-buttons-and-knobs) |
| OBS | scenes, recording, stream, sources, filters and more, see [OBS](#obs-on-buttons-and-knobs) |

**Knobs / Buttons** at the top shows the fields for one or the other. Drag in the picture to swap two knobs or two buttons, also onto another page; with **Ctrl** it is copied. Sources
and actions can be dragged from the right onto the picture.

Own icons: best a square PNG with a transparent background, shown with 32 x 32 pixels.

## Streamer mode

![Streamer mode: the device with live levels](images/streamer-mode.png)

The **padlock** at the bottom left of the picture switches the streamer mode on: all settings are hidden. The picture then shows levels, volumes and mutes live,
and clicks operate the device: press buttons, click a knob (mutes it in the selected mix), turn a knob with the wheel or
by dragging (up or right = louder). The ring around the knob shows the volume in the selected mix; the device takes it over
when you let go. Grey bars are muted. The headphone dial only works on the device.

**Creator/Audience and Link** in the window only choose what its knobs change: one mix or, with Link, both together. A small
headphone symbol marks the mix you hear; that one, the lights and the knobs of the device are only switched on the device.
Pressing Creator/Audience there switches the window too.

There is no level for Optical. A second click on the padlock brings the settings back.

**Keep the page:** with the pin at the bottom left the device stays on its page when you choose another one in the window.
Knobs and buttons in the window then belong to the page shown there. The page on the device is outlined at the top. A
second click releases it, and so does the page button of the device.

**Compact:** the symbol beside the padlock changes the view: large, lying bar, upright bar. In the bar the outer ring of a knob is
its volume, the two halves of the inner one are the levels (left Creator, right Audience). Names appear when you point at something.
Under **Settings**, **Compact view** chooses which pages the bar shows, several at once if you like.
A field whose knob and button are both empty is left out.

If it does not fit on the monitor in one row, it goes on in the next. The **right mouse button** on the bar or on the
picture of the device is always another way back: **Back to the settings**.

![Compact view with two pages](images/compact.png)

**Levels after switching on:** the device forgets its levels without power. The software remembers them and puts them back
after the device was switched on. Mutes stay as they are.

The window opens when the software starts, in streamer mode or not, as you last used it. Closing it leaves the software in the tray.
Under **Settings** you can keep the window always in front.

## Setting up the microphone

![Microphone window](images/microphone.png)

**Microphone** shows its settings in place of the picture of the device. Everything works at once and is kept, **Save** is not needed.
The Hercules does the work itself, it costs the PC nothing.

1. Choose the **type**. The Hercules pre-amp and condenser microphones need 48 V: choose a type with "48 V" **and** press in
   the 48 V button on the back of the device. Never switch on 48 V for a ribbon microphone.
2. Set the **gain** so that the level shows "good" while you speak normally.
3. Choose a **template**, for example "Radio, bright". Type and gain stay as they are.

| Part | What it does |
|---|---|
| Noise gate | Closes while you do not speak: less keyboard and fan noise. |
| Compressor | Makes loud words quieter and lifts the rest. |
| Limiter | The voice never gets louder than the threshold. |
| Equalizer | Sound of the voice. Double-click into the free space for a new point, double-click on a point to remove it, drag to move it. The bars show live which tones arrive. |

The dot at the level shows whether something gets through: green is sent, grey is not. Push the **noise gate** up until it
stays grey while you type and turns green when you speak.

**All values** shows every single value. **Save as…** keeps an own template, the built-in ones never change.

## Audience mix in OBS

The input **Hercules_Audience** carries exactly what your stream should hear: all tracks as loud as you set them in the
audience mix.

1. Add an **Audio Input Capture** in OBS and select **Hercules_Audience**.
2. Switch desktop audio and the microphone off in OBS. Both are in the mix already, else you hear everything twice.

Do not use it as microphone in Discord, or the others hear themselves.

## OBS on buttons and knobs

Tested with OBS 33.0.3 (64-bit) on Windows.

1. In OBS open **Tools → WebSocket Server Settings**, enable the server and look up the password under
   **Show Connect Info**.
2. In the software open **Plugins**, choose where OBS runs, enter the password (and the address of the other computer)
   and press **Connect**. The circle beside OBS is green when it is connected, red when OBS cannot be reached, and grey
   when nothing is set up. It follows OBS by itself.
3. Under **Device** choose **Buttons**, then **Actions from: OBS**, and drag a field onto a button. Below you choose
   the scene, for example.

| Field | What happens |
|---|---|
| Scene | switches to this scene |
| Recording, Stream | start and stop |
| Source | shows and hides a source or group in a scene |
| Filter | switches the filter of a source on and off |
| Audio file | plays a media source from the start, the next press stops it |
| Profile, Collection | switches the profile or the scene collection of OBS |

**Audio file:** in OBS add the file to the scene with **Sources → + → Media Source**. For the button you then
choose the scene and the file. The button does not switch the scene: the file can only be heard while a scene with it is on.

**Knobs:** under **Knobs**, **Sources from: OBS** has the volume of **Desktop** (Desktop Audio in OBS), **Mic/Aux** and every
other audio source. Pushing the knob mutes it in OBS. 100 % is 0 dB in OBS.
If nothing happens with **Desktop** or **Mic/Aux**, the source is disabled in OBS: choose a device for it there under
**Settings → Audio**.

The buttons follow OBS, also when you change something there: a scene button is lit while its scene is on, a
source while it is visible, a filter while it is on. Recording and stream blink while they run. On the display green is
what is active, a running recording or stream is red. Without a
connection they are grey and the buttons are dark. **The stream starts and stops only when you
hold the button for a second.** If you let go too early, the streamer mode says so. If you
rename something in OBS, choose it again.

Address and password are in `~/.config/hercules-stream/obs.json`, readable only by you and not part of a profile. The
password is stored as it is, so use one you use nowhere else, like the one OBS makes. The connection is not encrypted:
use it only at home.

## Discord on buttons and knobs

Buttons and knobs work in Discord itself, so the others see it, too, when you are muted. Discord allows this only with an application
of your own. It is free and made once:

1. In the software open **Plugins**, press **Settings** beside Discord and then **Open the page of Discord**.
2. Press **New Application** there, any name will do.
3. Choose **OAuth2** on the left, switch on **Public Client**, add only `http://127.0.0.1` under **Redirects** and
   save at the bottom.
4. Copy the **Client ID** from there into the software and press **Connect**.
5. Discord asks you: press **Authorize**.

Then drag a field under **Device → Buttons**, **Actions from: Discord**, onto a button:

| Field | What the button does |
|---|---|
| Mic off | mutes you, red while you are muted |
| Sound off | you hear nothing, red while the sound is off |
| Channel | moves you to this voice channel, the next press leaves it; green while you are there |
| Hang up | leaves the voice channel |
| Talk mode | switches between voice activity and push to talk (green) |
| Member | mutes somebody, only for you |
| Volume | makes a member louder or quieter, only for you |

**Knobs:** under **Knobs**, **Sources from: Discord** has the volume of Discord (**Output**), of your microphone there (**Mic**)
and of a **Member**. Pushing the knob mutes. The knobs go up to 100 %, even though Discord itself allows more.

Members can be chosen while they are in the same voice channel as you. When somebody is not there, the button is grey.
Buttons and knobs also follow when you change something in Discord.

**Careful:** when the software ends, Discord undoes all it has set there: volumes, and your microphone is open again, too.

The permission is in `~/.config/hercules-stream/discord.json`, readable only by you and not part of a profile. **Disconnect**
deletes it there. The names of the channels and members you chose are in the profile, though.

## Twitch on buttons

1. In the software open **Plugins** and press **Settings** beside Twitch.
2. Press **Connect**. Your browser opens Twitch, the software shows a code.
3. Check that Twitch shows the same code and allow it there. Done.

Then drag a field under **Device → Buttons**, **Actions from: Twitch**, onto a button:

| Field | What the button does |
|---|---|
| Clip | makes a clip of the last seconds, only while you are live |
| Marker | sets a marker in the recording, with a note if you like, only while you are live |
| Message | writes your text into your chat at once |
| Viewers | shows how many are watching, new every minute; a press asks at once |
| Announce | writes an announcement into your chat, in the colour you choose |
| Shield | switches the shield mode, with the rules you have set for it at Twitch; green while it is on |
| Chat | followers only, subscribers only, emotes only or slow mode: switches it, green while it is on |
| Chat: Clear chat | deletes all messages for everybody, **hold it for a second** |
| Ad | starts an ad of 30 to 180 seconds, **hold it for a second**; only live and only for affiliates and partners |

The button says for a moment whether it has worked, for example "Saved" or "Not live". A clip can take up to a minute.

**Connect again after 30 days?** Normally not: the software renews the permission by itself. Only if you do not use it for 30
days or change your password at Twitch, the permission ends. Then the buttons are grey and a message tells you. Press
**Connect** once under **Plugins → Twitch**, your buttons stay as they are. If a new version brings new Twitch buttons, only
those need **Connect** there once, the others go on.

The permission is in `~/.config/hercules-stream/twitch.json`, readable only by you and not part of a profile. **Disconnect**
deletes it there. Messages and announcements are in the profile, they are left out when you share it.

## If something does not work

| Problem | Solution |
|---|---|
| KDE does not list `Hercules_System` in its volume menu | Restart the PC once after an update from 1.7.4 or older. If it is still missing: click the speaker in the panel and turn on **Show virtual devices** in the menu **☰** at the top |
| `Hercules_System` is missing | Select the "Multichannel" or "Pro Audio" profile for the Hercules in the sound settings, restart the software |
| No sound from a program | Set its output to "Default" or `Hercules_System`, check level and mute |
| Browser, Spotify or video player are quiet or silent although their knob is up | Turn up the **System** knob on page 1. Their sound runs through it, both knobs work together. For full volume both have to be up, and the headphone dial too |
| Ubuntu: a double-click on the downloaded file does nothing | Leave it in **Downloads**, right-click → **Properties** → switch on **Executable as Program**, then double-click it there. On the desktop the double-click does not work |
| Others hear your games or themselves | Select **Hercules_XLR_Pure** as microphone instead of "Multichannel" |
| Still nobody hears you, the XLR bar stays empty in streamer mode | Open `alsamixer`, choose the Hercules with F6, press F4 and switch on every muted capture channel (space or M) |
| The Twitch buttons are grey | Clip and marker only work while you are live. Else look under **Plugins → Twitch**: if the permission has ended, press **Connect** once |
| Nobody hears you | Check **Mute XLR** and the microphone selected in Discord |
| The display shows the factory picture | Wait 8 seconds, otherwise restart the software |
| Volumes differ after unplugging | Wait about 10 seconds, the software puts them back. The headphone dial is not included |

### Report a problem

If that does not help, tell us. You need a free account at GitHub.

1. **Settings → Report a problem…** shows a report: version, Linux system, device and the last run logs.
2. **Copy and go to GitHub** opens a form in the browser.
3. Say what you did and what happened, click into the field **Report**, press Ctrl+V and send it.

Nothing is sent by itself. Passwords, sign-ins and names of people, programs, scenes and channels are not in the report.
Please do not attach the files from `~/.local/state/hercules-stream/`, they can contain names. If the software does not
start, [open the form here](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/issues/new/choose) and write down your Linux system.

**Suggest an idea…** beside it is for wishes. A thumbs up for an idea that is already there helps, too.

## Not tested yet

- Twitch: clip, marker, viewers and ad during a real stream, shield mode (only checked against a copy)
- Distributions other than SteamOS, Ubuntu 26.04, Linux Mint 27, Fedora 45 (KDE), CachyOS (KDE) and Bazzite (KDE), and shortcuts on Ubuntu
- Line in, optical, music and aux on a knob
- The input **Hercules_Audience** in OBS (checked on the device with a test tone)
