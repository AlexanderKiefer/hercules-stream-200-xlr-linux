"""Language of the visible texts: English in the code, other languages from the tables below.

The choice is one word in the file `language` next to config.toml, so it is the same for all
profiles. Without the file it is the one of the system. Log lines and command output for developers stay English.
"""
import ast
import os
import re

import paths

try:
    import tomllib
except ImportError:                              # Python 3.10
    import tomli as tomllib

LANGUAGES = {"en": "English", "de": "Deutsch", "fr": "Français", "es": "Español", "pt_BR": "Português (BR)",
             "it": "Italiano", "pl": "Polski"}
_lang = None
_tables = {}


def _file():
    return os.path.join(os.path.dirname(paths.default_config()), "language")


def language():
    global _lang
    if _lang is None:
        try:
            with open(_file(), encoding="utf-8") as fh:
                _lang = fh.read().strip()
        except (OSError, UnicodeDecodeError):
            _lang = ""
        if _lang not in LANGUAGES:
            _lang = of_system()
    return _lang


def of_system(env=os.environ):
    """Nothing chosen yet: the language of the desktop, English if there is no translation."""
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        for word in env.get(name, "").split(":") if name == "LANGUAGE" else [env.get(name, "")]:
            word = re.split(r"[.@]", word)[0]
            for code in (word, word.partition("_")[0], {"pt": "pt_BR"}.get(word.partition("_")[0])):
                if code in LANGUAGES:
                    return code
        if env.get(name) and name != "LANGUAGE":       # the first one that is set counts
            break
    return "en"


def set_language(code):
    global _lang
    if code not in LANGUAGES:
        raise ValueError(code)
    os.makedirs(os.path.dirname(_file()), exist_ok=True)
    with open(_file(), "w", encoding="utf-8") as fh:
        fh.write(code + "\n")
    _lang = code


def T(text):
    """The text in the chosen language; a text without a translation stays English."""
    return table(language()).get(text, text)


def table(code):
    """{English: translation}. German is below, the others are in languages/<code>.toml."""
    if code == "de":
        return DE
    if code not in _tables:
        _tables[code] = {}
        if code != "en":
            try:
                with open(os.path.join(paths.ROOT, "languages", code + ".toml"), "rb") as fh:
                    _tables[code] = tomllib.load(fh)
            except (OSError, ValueError) as e:             # stays English
                print("language %s: %s" % (code, e))
    return _tables[code]


DE = {
    # backup
    "Automatic backup, %s": "Automatisches Backup, %s",
    "Restored. The state before is in the automatic backup now.": "Wiederhergestellt. Der Stand davor ist jetzt im automatischen Backup.",
    "Choose a file…": "Datei wählen…",
    "Backup:":
        "Backup:",
    "Backup":
        "Backup",
    "Back up…":
        "Sichern…",
    "Restore…":
        "Wiederherstellen…",
    "Restore":
        "Wiederherstellen",
    "Share profile…":
        "Profil teilen…",
    "Share profile":
        "Profil teilen",
    "All files":
        "Alle Dateien",
    "Everything in one file: profiles, pictures, sounds, own themes and the microphone. The sign-in to OBS, Discord and Twitch is never in it.\n\nThe software also makes one by itself and renews it when something has changed.\n\nTo give a profile away, use Share profile in the menu beside its name.":
        "Alles in einer Datei: Profile, Bilder, Töne, eigene Themes und das Mikrofon. Die Anmeldung bei OBS, Discord und Twitch ist nie dabei.\n\nDie Software macht auch selbst eins und erneuert es, wenn sich etwas geändert hat.\n\nZum Weitergeben eines Profils nimm „Profil teilen“ im Menü neben seinem Namen.",
    "The backup was not made: %s":
        "Das Backup wurde nicht erstellt: %s",
    "Saved: %s":
        "Gespeichert: %s",
    "Profiles: %d, pictures and sounds: %d":
        "Profile: %d, Bilder und Töne: %d",
    "Names of pages, buttons, programs and OBS scenes are in the file.":
        "Namen von Seiten, Tasten, Programmen und OBS-Szenen stehen in der Datei.",
    "Left out because it is personal:":
        "Weggelassen, weil es persönlich ist:",
    "Not found or not usable:":
        "Nicht gefunden oder nicht verwendbar:",
    "Add the profile '%s'? Your own profiles stay as they are.":
        "Das Profil '%s' hinzufügen? Deine eigenen Profile bleiben, wie sie sind.",
    "Backup of %s, profiles: %s\n\nThey replace your profiles of the same name, and language, theme and microphone become as in the backup. Your present state is kept as a backup.":
        "Backup vom %s, Profile: %s\n\nSie ersetzen deine gleichnamigen Profile, auch Sprache, Aussehen und Mikrofon werden wie im Backup. Dein jetziger Stand wird vorher als Backup gesichert.",
    "Buttons in this file start something on your PC:\n\n%s\n\nKeep them? Choose No if the file is not from you and you do not know what they do.":
        "Tasten in dieser Datei starten etwas auf deinem PC:\n\n%s\n\nBehalten? Wähle Nein, wenn die Datei nicht von dir ist und du nicht weißt, was sie tun.",
    "Nothing was restored: %s":
        "Es wurde nichts wiederhergestellt: %s",
    "This is not a backup of this software, or it is damaged.":
        "Das ist kein Backup dieser Software, oder es ist beschädigt.",
    "This backup was made by a newer version. Update the software first.":
        "Dieses Backup stammt aus einer neueren Version. Aktualisiere zuerst die Software.",
    # editor
    "Profile": "Profil",
    "Reset to default": "Auf Standard zurücksetzen",
    "New profile": "Neues Profil", "Delete profile": "Profil löschen",
    "Name (starts as a copy of what you see now):": "Name (beginnt als Kopie der jetzigen Ansicht):",
    "Save the changes to '%s' first?": "Änderungen an '%s' vorher speichern?",
    "Delete profile '%s'?": "Profil '%s' löschen?",
    "Replace the Default profile with the original settings?\n\n"
    "Your current version is kept as config.toml.bak.":
        "Das Profil Default durch die ursprünglichen Einstellungen ersetzen?\n\n"
        "Deine jetzige Version bleibt als config.toml.bak erhalten.",
    "Cannot load '%s': %s": "'%s' lässt sich nicht laden: %s",
    "Delete page": "Seite löschen", "Delete page '%s'?": "Seite '%s' löschen?",
    "Keep at least one page.": "Mindestens eine Seite muss bleiben.",
    "Added a page (unsaved).": "Seite hinzugefügt (nicht gespeichert).",
    "Deleted a page (unsaved).": "Seite gelöscht (nicht gespeichert).",
    "Page name": "Seitenname",
    "Icon": "Symbol", "Label": "Name",
    "Which audio this encoder controls: an app-name substring (case-insensitive), or a special "
    "token — default / master (the output sink), mic (the input source), browser, game — or a|b "
    "for alternatives.":
        "Was dieser Regler steuert: ein Teil des Programmnamens (Groß/Klein egal) oder ein festes "
        "Wort – default / master (Ausgabe), mic (Aufnahme), browser, game – oder a|b für mehrere.",
    "Choose a custom icon image": "Eigenes Symbol wählen", "Pick a colour": "Farbe wählen",
    "Picture…": "Bild…", "Choose a background picture": "Hintergrundbild wählen",
    "Display": "Anzeige",
    "Show the start message": "Startmeldung anzeigen",
    "The window with the sound settings to choose. \"Do not show this again\" there switches it off here too.":
        "Das Fenster mit den Toneinstellungen, die du wählen solltest. „Nicht mehr anzeigen“ dort schaltet es auch hier aus.",
    "Check for updates on startup": "Beim Start nach Updates suchen",
    "Background": "Hintergrund", "Bar background": "Balken-Hintergrund",
    "Bar marker": "Balken-Markierung",
    # themes, device view
    "Theme": "Aussehen", "Device": "Gerät", "Knob %d": "Regler %d", "Button %d": "Taste %d",
    "What the knob controls. The tracks from XLR to Optical are mixed inside the device, with their own "
    "level for you (creator) and for your stream (audience). A program is controlled on the PC.":
        "Was der Regler steuert. Die Spuren von XLR bis Optisch mischt das Gerät selbst, mit eigenem Pegel für "
        "dich (Creator) und für deinen Stream (Audience). Ein Programm wird am PC geregelt.",
    "What a press does. Name and icon follow your choice until you set your own.":
        "Was ein Druck auslöst. Name und Symbol richten sich nach deiner Wahl, bis du eigene einstellst.",
    "Shown with 32 x 32 pixels. Your own picture is best a square PNG with a transparent background. JPG, BMP, "
    "GIF (no animation) and SVG work too. Large pictures are made smaller, small ones stay small.":
        "Angezeigt mit 32 x 32 Pixeln. Am besten ist ein quadratisches PNG mit transparentem Hintergrund. JPG, "
        "BMP, GIF (ohne Animation) und SVG gehen auch. Große Bilder werden verkleinert, kleine bleiben klein.",
    "Game": "Spiel", "Chat": "Chat", "Music": "Musik", "Aux": "Aux", "XLR": "XLR", "Empty": "Leer",
    "Volume": "Lautstärke", "Media": "Medien", "Sound": "Klang", "Website": "Webseite",
    "Command": "Befehl", "Nothing": "Nichts", "Play / Pause": "Play / Pause", "Next track": "Nächster Titel",
    "Previous track": "Voriger Titel", "Stop": "Stopp", "Previous page": "Vorige Seite",
    "Standard output": "Standardausgabe", "Standard microphone": "Standardmikrofon", "Browser": "Browser",
    "Games (programs)": "Spiele (Programme)", "Mute all": "Alles stumm", "Mute %s": "%s stumm",
    "Louder": "Lauter", "Quieter": "Leiser", "Everything": "Alles", "File…": "Datei…", "Choose a file": "Datei wählen",
    "Which program?": "Welches Programm?", "Which source?": "Welche Quelle?",
    "Which source, how much?": "Welche Quelle, wie viel?", "What should happen?": "Was soll passieren?",
    "Which sound?": "Welcher Klang?", "Address": "Adresse", "File or folder": "Datei oder Ordner",
    "Page": "Seite", "Levels": "Pegel", "Output": "Ausgabe", "Microphone": "Mikrofon", "Games": "Spiele",
    "Drag it in the picture onto another one to swap them, with Ctrl to copy it. The fields here can be "
    "dragged onto the picture too.":
        "Im Bild auf einen anderen Platz ziehen tauscht die beiden, mit Strg wird kopiert. Auch die Felder hier "
        "lassen sich auf das Bild ziehen.",
    "Hold": "Halten", "Solo": "Allein", "Set levels": "Pegel setzen", "File": "Datei", "Shortcut": "Kürzel",
    "Creator mix": "Creator-Mix", "Audience mix": "Audience-Mix", "Only %s": "Nur %s",
    "Mute which source while pressed?": "Welche Quelle beim Drücken stumm?",
    "If the source is already muted, it is open while you hold the button (push to talk).":
        "Ist die Quelle schon stumm, ist sie offen, solange du die Taste hältst (Push-to-Talk).",
    "Which source stays?": "Welche Quelle bleibt?",
    "Mutes all other tracks of the device. The next press brings them back.":
        "Schaltet alle anderen Spuren des Geräts stumm. Der nächste Druck holt sie zurück.",
    "Levels in percent": "Pegel in Prozent", "Which keys?": "Welche Tasten?",
    "Click into the field and press the shortcut. The button then presses these keys. Keys the "
    "desktop uses itself, like Super+D, may not arrive in this field.":
        "Ins Feld klicken und das Kürzel drücken. Die Taste am Gerät drückt dann genau diese Tasten. Kürzel, die "
        "der Desktop selbst belegt, etwa Super+D, kommen hier eventuell nicht an.",
    "Click here and press the keys": "Hier klicken, dann drücken",
    "Plugins": "Plugins", "Settings": "Einstellungen",
    "Scenes, recording and stream": "Szenen, Aufnahme und Stream", "Mute and deafen": "Mikrofon und Ton stumm",
    "planned": "geplant",
    "Which page?": "Welche Seite?", "Which profile?": "Welches Profil?", "Which command?": "Welcher Befehl?",
    "Sound source": "Tonquelle", "Colour": "Farbe", "Program": "Programm", "Headphone dial": "Kopfhörerregler",
    "Own picture": "Eigenes Bild", "Own picture…": "Eigenes Bild…", "Own colour": "Eigene Farbe",
    "Own colour…": "Eigene Farbe…", "Gradient to": "Verlauf nach", "Rename page…": "Seite umbenennen…",
    "The look of this window. The display gets the matching background, unless it shows your own picture or colour.":
        "Das Aussehen dieses Fensters. Die Anzeige bekommt den passenden Hintergrund, außer sie zeigt dein "
        "eigenes Bild oder deine eigene Farbe.",
    "mute:all switches every track in the device. The link and creator/audience buttons also keep their "
    "built-in function.":
        "mute:all schaltet alle Spuren im Gerät stumm. Link und Creator/Audience behalten zusätzlich ihre "
        "feste Funktion.",
    "Background picture: 480 x 272 pixels fits exactly. Other sizes are scaled to fill the display "
    "and cut at the edges. PNG, JPG, WebP, BMP or GIF (no animation). It is shown with 256 colours, "
    "so soft gradients can show steps. Dark, calm pictures keep names and icons readable; the "
    "buttons cover the bottom.":
        "Hintergrundbild: 480 x 272 Pixel passen genau. Andere Größen füllen die Anzeige und werden "
        "am Rand beschnitten. PNG, JPG, WebP, BMP oder GIF (ohne Animation). Angezeigt werden 256 "
        "Farben, weiche Verläufe können daher Stufen zeigen. Auf dunklen, ruhigen Bildern bleiben "
        "Namen und Symbole gut lesbar, unten liegen die Tasten darüber.",
    "Brightness is set with the button on the back of the device.":
        "Die Helligkeit stellst du mit der Taste auf der Geräterückseite ein.",
    "Invert": "Umkehren",
    "Speaker": "Lautsprecher", "Mute": "Stumm", "Link": "Link", "Next page": "Nächste Seite",
    "Creator / Audience": "Creator / Audience", "Headset": "Kopfhörer",
    "Hercules connected": "Hercules verbunden", "Hercules not connected": "Hercules nicht angeschlossen",
    "Software is not running": "Software läuft nicht",
    "preview error: %s": "Fehler in der Vorschau: %s",
    "Revert": "Verwerfen", "Close": "Schließen",
    "Save": "Speichern",
    "Shown on the device. Save to keep it.": "Am Gerät sichtbar. Zum Behalten speichern.",
    "Saved %s.": "%s gespeichert.",
    "Saved %s. It takes effect with the next start.": "%s gespeichert. Gilt ab dem nächsten Start.",
    "Profile '%s' is in use now.": "Profil '%s' wird jetzt benutzt.",
    "Profile '%s' created, it is in use now.": "Profil '%s' angelegt, es wird jetzt benutzt.",
    "Profile '%s' deleted. Default is in use now.":
        "Profil '%s' gelöscht. Jetzt wird Default benutzt.",
    "Default profile reset.": "Profil Default zurückgesetzt.",
    "Discard edits and reload from disk?": "Änderungen verwerfen und Datei neu laden?",
    "Reverted to on-disk config.": "Gespeicherter Stand geladen.",
    "Save failed": "Speichern fehlgeschlagen",
    "Language": "Sprache",
    "About": "Über", "Version %s": "Version %s",
    "Linux software for the Hercules Stream 200 XLR. Unofficial project, not affiliated with "
    "Hercules or Guillemot.":
        "Linux-Software für das Hercules Stream 200 XLR. Inoffizielles Projekt, keine Verbindung "
        "zu Hercules oder Guillemot.",
    "Quick guide": "Kurzanleitung", "GUIDE.md": "ANLEITUNG.md",
    "Project page on GitHub": "Projektseite auf GitHub", "Report a problem": "Problem melden",
    "Based on hercules-stream-linux by cont1nuity, made for the Hercules Stream 100.":
        "Basiert auf hercules-stream-linux von cont1nuity für das Hercules Stream 100.",
    "Original project": "Ursprüngliches Projekt",
    "Free software under the GNU General Public License, version 3 or later. Font: Noto Sans (SIL "
    "Open Font License 1.1).":
        "Freie Software unter der GNU General Public License, Version 3 oder neuer. Schrift: Noto "
        "Sans (SIL Open Font License 1.1).",
    # first start
    "Sound settings": "Toneinstellungen", "Your Hercules is ready": "Dein Hercules ist bereit",
    "Please select these two devices in the sound settings of Linux:":
        "Bitte wähle in den Toneinstellungen von Linux diese beiden Geräte:",
    "Input": "Eingabe", "selected": "gewählt", "please select": "bitte wählen",
    "In Discord, select %s as microphone too.": "Wähle auch in Discord %s als Mikrofon.",
    "The input \"Multichannel\" is not only your microphone: it also carries games and system sound.":
        "Die Eingabe „Multichannel“ (Mehrkanal) ist nicht nur dein Mikrofon: Darin stecken auch Spiele "
        "und Systemton.",
    "This program does not change these settings itself.":
        "Dieses Programm ändert diese Einstellungen nicht selbst.",
    "Do not show this again": "Beim nächsten Start nicht mehr anzeigen",
    "Open the quick guide": "Kurzanleitung öffnen",
    "Setup": "Einrichtung",
    "This is still needed before the first start:\n\n%s\n\nSet it up now? You will be asked for your password once.":
        "Vor dem ersten Start fehlt noch:\n\n%s\n\nJetzt einrichten? Dein Passwort wird einmal abgefragt.",
    "Permission to use the %s": "Die Erlaubnis, das %s zu benutzen",
    "A small extra package for the sound (%s)": "Ein kleines Zusatzpaket für den Ton (%s)",
    "Without this the software cannot work. Start it again when you want to set it up.":
        "Ohne das kann die Software nicht arbeiten. Starte sie einfach noch einmal, wenn du es einrichten möchtest.",
    "The sound needs one more package. Please install it, then start the software again:\n\n%s":
        "Für den Ton fehlt noch ein Paket. Bitte installiere es und starte die Software dann noch einmal:\n\n%s",
    "The %s still does not let the software in. Please restart the PC and start the software again. If that does not help, tell us on the project page.":
        "Das %s lässt die Software noch nicht zu. Bitte starte den PC neu und danach die Software. Hilft das nicht, melde es uns auf der Projektseite.",
    "Almost done. Please unplug the %s, plug it in again and then choose Yes.":
        "Fast fertig. Bitte zieh das %s ab, steck es wieder an und wähle dann Ja.",
    "The device keeps its page while you turn pages here":
        "Gerät bleibt beim Blättern im Fenster auf seiner Seite",
    "Linux does not let this software press keys yet.":
        "Linux erlaubt dieser Software noch nicht, Tasten zu drücken.",
    "Allow…": "Erlauben…",
    "Asks for your password once. Other programs you start may then press keys, too.":
        "Fragt einmal nach deinem Passwort. Andere Programme, die du startest, dürfen dann ebenfalls Tasten drücken.",
    "Setup error": "Fehler bei der Einrichtung",
    "Authorization": "Berechtigung",
    "Authorization was cancelled — nothing was changed.": "Abgebrochen – es wurde nichts geändert.",
    "pkexec (polkit) not found — run manually:\n%s":
        "pkexec (polkit) nicht gefunden – bitte von Hand ausführen:\n%s",
    "Failed (exit %d) — run manually:\n%s":
        "Fehlgeschlagen (Code %d) – bitte von Hand ausführen:\n%s",
    # tray
    "%s — version %s": "%s – Version %s", "Configure…": "Einstellungen…",
    "Edit config file: %s": "Datei bearbeiten: %s", "Start at login": "Beim Anmelden starten",
    "Check for updates automatically": "Automatisch nach Updates suchen",
    "Check for updates…": "Nach Updates suchen…",
    "Update available: %s — install now": "Update verfügbar: %s – jetzt installieren",
    "Update available: %s — open the tray to install":
        "Update verfügbar: %s – zum Installieren das Tray-Menü öffnen",
    # update window
    "Searching for updates…": "Suche nach Updates…", "Installed: %s": "Installiert: %s",
    "The search failed": "Die Suche ist fehlgeschlagen", "Is the computer online?": "Ist der Rechner online?",
    "Open the download page": "Download-Seite öffnen", "No update available": "Kein Update verfügbar",
    "Installed: %s. Latest version: %s.": "Installiert: %s. Neueste Version: %s.",
    "Update available: %s": "Update verfügbar: %s",
    "Installed: %s. Your settings are kept.": "Installiert: %s. Deine Einstellungen bleiben erhalten.",
    "Update now": "Jetzt aktualisieren", "Not now": "Nicht jetzt", "Skip this version": "Version überspringen",
    "What is new?": "Was ist neu?", "Loading %s…": "%s wird geladen…",
    "The Hercules keeps working meanwhile.": "Das Hercules läuft währenddessen weiter.",
    "The update failed": "Das Update ist fehlgeschlagen",
    "Nothing was changed. You can try again or load the file yourself.":
        "Es wurde nichts geändert. Du kannst es noch einmal versuchen oder die Datei selbst laden.",
    "Try again": "Noch einmal", "%s is installed": "%s ist installiert",
    "It is used after a restart. The sound stops for a moment.":
        "Sie gilt nach einem Neustart der Software. Der Ton setzt dabei kurz aus.",
    "Restart now": "Jetzt neu starten", "Later": "Später", "Update to %s…": "Update auf %s…",
    "Restart %s": "%s neu starten", "Quit %s": "%s beenden",
    # terminal
    "XLR microphone": "XLR-Mikrofon", "Line In": "Line In", "Optical": "Optisch",
    "System": "System",
    "Hercules Stream 200 XLR   Page: %s (%d/%d)": "Hercules Stream 200 XLR   Seite: %s (%d/%d)",
    "Knob             Volume                    Level":
        "Regler           Lautstärke                Pegel",
    " %d   (not used)": " %d   (nicht belegt)",
    "hear  %4s  stream %4s": "hören %4s  Stream %4s", "off": "aus",
    "unknown track": "unbekannte Spur", "MUTED": "STUMM", "not running": "läuft gerade nicht",
    "Buttons: ": "Tasten: ", "Last input: ": "Letzte Eingabe: ", "no input yet": "noch keine Eingabe",
    "Knob %s turned (%+d)": "Regler %s gedreht (%+d)", "Knob %s pressed": "Regler %s gedrückt",
    "Headphone dial %s%%": "Kopfhörerregler %s%%", "Button %s pressed": "Taste %s gedrückt",
    "Right-side button pressed: %s": "Taste rechts gedrückt: %s",
    "Read error: %s": "Fehler beim Lesen: %s",
    "Status display not available: %s\n": "Statusanzeige nicht verfügbar: %s\n",
    "The display stays off: %s": "Display bleibt aus: %s",
    "Display switched off: %s (sound and knobs keep working)":
        "Display abgeschaltet: %s (Ton und Regler laufen weiter)",
    "Hercules Stream 200 XLR not connected. Waiting for it ...":
        "Hercules Stream 200 XLR nicht angeschlossen. Warte auf das Einstecken ...",
    "Hercules found. It is still starting, a few seconds ...":
        "Hercules gefunden. Es startet noch, einen Moment ...",
    "Device not ready yet: %s": "Gerät noch nicht bereit: %s",
    "\nConnection to the Hercules lost (%s).": "\nVerbindung zum Hercules verloren (%s).",
    "\nLoading the new settings ...": "\nNeue Einstellungen werden geladen ...",
    "\nstopping.": "\nWird beendet.",
    # streamer mode (locked window)
    "Streamer mode: use the device from here": "Streamer-Modus: das Gerät von hier bedienen",
    "Back to the settings": "Zurück zu den Einstellungen",
    "Headphone symbol: the mix you hear": "Kopfhörersymbol: der Mix, den du hörst",
    "Always keep this window in front": "Dieses Fenster immer im Vordergrund",
    # compact view of the streamer mode
    "Mute everything": "Alles stummschalten",
    "Change pages on the device again": "Seite am Gerät wieder mitwechseln",
    "Other view: large, lying, upright": "Andere Ansicht: groß, liegend, stehend",
    "Compact view:": "Kompakte Ansicht:",
    "Page on the device": "Seite am Gerät",
    "Which pages the small view of the streamer mode shows, several at once if you like. The symbol beside the padlock changes the view.": "Welche Seiten die kleine Ansicht im Streamer-Modus zeigt, auf Wunsch mehrere zugleich. Das Symbol neben dem Schloss wechselt die Ansicht.",
    # microphone window
    "is sent": "wird übertragen",
    "nothing is sent": "nichts geht raus",
    "Green: others hear this. Grey: nothing gets through, the noise gate is closed or the microphone is muted. Push the noise gate up until it stays grey while you type and turns green when you speak.": "Grün: Das hören andere. Grau: Es kommt nichts durch, das Noise Gate ist zu oder das Mikrofon stumm. Schieb das Noise Gate hoch, bis es beim Tippen grau bleibt und beim Sprechen grün wird.",
    "Use 1 to 30 letters, digits, spaces, - or _.": "1 bis 30 Buchstaben, Ziffern, Leerzeichen, - oder _ verwenden.",
    "Template": "Vorlage",
    "Undo changes": "Änderungen verwerfen",
    "Save as…": "Speichern als…",
    "Delete": "Löschen",
    "All values": "Alle Werte",
    "Type": "Typ",
    "Gain": "Gain",
    "Level": "Pegel",
    "Threshold": "Schwelle",
    "Attack": "Attack",
    "Release": "Release",
    "Ratio": "Ratio",
    "Boost": "Anhebung",
    "Noise gate": "Noise Gate",
    "Compressor": "Kompressor",
    "Limiter": "Limiter",
    "Equalizer": "Equalizer",
    "Frequency": "Frequenz",
    "Off": "Aus",
    "High pass": "Hochpass",
    "Low pass": "Tiefpass",
    "Peak": "Peak",
    "Low shelf": "Low Shelf",
    "High shelf": "High Shelf",
    "Dynamic with pre-amp (48 V)": "Dynamisch mit Pre-Amp (48 V)",
    "Condenser (48 V)": "Kondensator (48 V)",
    "Dynamic": "Dynamisch",
    "Standard": "Standard",
    "Radio, bright": "Radio, hell",
    "Radio, dark": "Radio, dunkel",
    "Natural, bright": "Natürlich, hell",
    "Natural, dark": "Natürlich, dunkel",
    "No effects": "Ohne Effekte",
    "Closes when it is quieter than the threshold. Keeps keyboard and fan noise out while you do not speak. Set too high it cuts off your words.": "Schließt, wenn es leiser ist als die Schwelle. Hält Tastatur und Lüfter fern, solange du nicht sprichst. Zu hoch eingestellt schneidet es Wörter ab.",
    "Makes loud words quieter and lifts the rest, so your voice stays even. A lot of it also lifts noise.": "Macht laute Wörter leiser und hebt den Rest an, so bleibt die Stimme gleichmäßig. Viel davon hebt auch Geräusche an.",
    "The voice never gets louder than the threshold, even when you shout.": "Die Stimme wird nie lauter als die Schwelle, auch wenn du schreist.",
    "Dynamic microphones need no 48 V. The Hercules pre-amp and condenser microphones do. Never switch it on for a ribbon microphone.": "Dynamische Mikrofone brauchen keine 48 V. Der Hercules-Pre-Amp und Kondensatormikrofone schon. Für ein Bändchenmikrofon nie einschalten.",
    "Double-click into the free space for a new point, double-click on a point to remove it. Drag the points to change the sound. The bars show which tones arrive right now.": "Doppelklick in den freien Raum legt einen Punkt an, Doppelklick auf einen Punkt entfernt ihn. Zieh die Punkte, um den Klang zu ändern. Die Balken zeigen, welche Töne gerade ankommen.",
    "%d of %d points": "%d von %d Punkten",
    "quiet": "still",
    "low": "leise",
    "good": "gut",
    "too loud": "zu laut",
    "Changes work at once and are kept.": "Änderungen wirken sofort und bleiben erhalten.",
    "Hercules not connected. Changes are used when it is.": "Hercules nicht verbunden. Änderungen gelten, sobald es da ist.",
    "The 48 V button on the back of the device must be pressed in, too.": "Der 48-V-Knopf hinten am Gerät muss auch eingedrückt sein.",
    "48 V is off: the pre-amp and condenser microphones stay silent.": "48 V sind aus: Pre-Amp und Kondensatormikrofone bleiben stumm.",
    "Name of your template:": "Name deiner Vorlage:",
    "This name belongs to a template that cannot be changed.": "Dieser Name gehört zu einer festen Vorlage.",
    "Replace '%s'?": "'%s' ersetzen?",
    "Connections to other programs. Then choose their actions for the buttons.": "Verbindungen zu anderen Programmen. Danach bei den Tasten deren Aktionen wählen.",
    "Please press \"Authorize\" in Discord. It may take a minute until it asks.": "Bitte in Discord auf „Autorisieren“ drücken. Die Nachfrage kann eine Minute dauern.",
    "Set up. Connects as soon as the software and the device are running.": "Eingerichtet. Verbindet sich, sobald Software und Gerät laufen.",
    "Discord cannot be reached. Is it running?": "Discord ist nicht erreichbar. Läuft es?",
    "Discord does not know this application ID.": "Discord kennt diese Client ID nicht.",
    "Discord also wants the client secret of the application.": "Discord verlangt auch das Client Secret der App.",
    "Discord does not know the address yet. Add it there under \"OAuth2\" at \"Redirects\" and save.": "Discord kennt die Adresse noch nicht. Trage sie dort unter „OAuth2“ bei „Redirects“ ein und speichere.",
    "Please switch on \"Public Client\" at Discord under \"OAuth2\" and save.": "Bitte bei Discord unter „OAuth2“ den Schalter „Public Client“ einschalten und speichern.",
    "The permission has ended. Please connect again.": "Die Erlaubnis ist abgelaufen. Bitte neu verbinden.",
    "Discord has refused it.": "Discord hat abgelehnt.",
    "Connected. Some buttons are new and need your permission: press \"Connect\" once under Settings. All others go on.": "Verbunden. Einige Tasten sind neu und brauchen deine Erlaubnis: unter „Einstellungen“ einmal „Verbinden“ drücken. Alle anderen laufen weiter.",
    "Reconnect": "Neu verbinden",
    "Clips, chat, viewers and more": "Clips, Chat, Zuschauer und mehr",
    "Announce": "Ansage",
    "Shield": "Abwehr",
    "Ad": "Werbung",
    "Followers only": "Nur Follower",
    "Subscribers only": "Nur Abonnenten",
    "Emotes only": "Nur Emotes",
    "Slow mode": "Slow-Modus",
    "Clear chat": "Chat löschen",
    "Not selected": "Nicht ausgewählt",
    "Announce what in your chat?": "Was im Chat ankündigen?",
    "An announcement stands out in the chat, in the colour you choose.": "Eine Ankündigung fällt im Chat auf, in der Farbe, die du wählst.",
    "Switch the shield mode": "Abwehrmodus umschalten",
    "Protects your chat from attacks with the rules you have set for it at Twitch. The button is green while it is on.": "Schützt deinen Chat bei Angriffen mit den Regeln, die du dafür bei Twitch eingestellt hast. Die Taste ist grün, solange er an ist.",
    "What should happen in the chat?": "Was soll im Chat passieren?",
    "How long should the ad be?": "Wie lang soll die Werbung sein?",
    "%d seconds": "%d Sekunden",
    "Only while you are live, and only for affiliates and partners of Twitch. Hold the button for a second.": "Nur während du live bist und nur für Affiliates und Partner von Twitch. Taste eine Sekunde halten.",
    "All messages disappear for everybody. Hold the button for a second.": "Alle Nachrichten verschwinden für alle. Taste eine Sekunde halten.",
    "The next press switches it off again. The button is green while it is on.": "Der nächste Druck schaltet es wieder aus. Die Taste ist grün, solange es an ist.",
    "Primary (standard)": "Primär (Standard)",
    "Blue": "Blau",
    "Green": "Grün",
    "Orange": "Orange",
    "Purple": "Violett",
    "On": "An",
    "Cleared": "Gelöscht",
    "Started": "Gestartet",
    "Too early": "Zu früh",
    "Make a clip of the last seconds": "Clip der letzten Sekunden erstellen",
    "Set a marker, with which note?": "Marker setzen, mit welcher Notiz?",
    "You find markers in Twitch in the recording of the stream. The note may stay empty.": "Marker findest du bei Twitch in der Aufzeichnung des Streams. Die Notiz darf leer bleiben.",
    "Write what into your chat?": "Was in deinen Chat schreiben?",
    "One press sends it at once, in your name.": "Ein Druck sendet sie sofort, in deinem Namen.",
    "Show how many are watching": "Zeigen, wie viele zuschauen",
    "The number is under the symbol and is renewed every minute. A press renews it at once.": "Die Zahl steht unter dem Symbol und wird jede Minute erneuert. Ein Druck erneuert sie sofort.",
    "This only works while you are live.": "Das geht nur, während du live bist.",
    "Your browser opens Twitch. Allow it there. The code is %s": "Dein Browser öffnet Twitch. Erlaube es dort. Der Code ist %s",
    "Twitch cannot be reached. Is there a connection to the internet?": "Twitch ist nicht erreichbar. Besteht eine Internetverbindung?",
    "Twitch does not know this application ID.": "Twitch kennt diese Client-ID nicht.",
    "Please choose \"Public\" as client type of the application at Twitch.": "Bitte bei Twitch für die App den Client-Typ „Öffentlich“ (Public) wählen.",
    "The code was not used in time or it was refused. Please connect again.": "Der Code wurde nicht rechtzeitig benutzt oder abgelehnt. Bitte neu verbinden.",
    "The permission has ended. That happens after 30 days without this software or after a new password at Twitch. Press \"Connect\" once, your buttons stay as they are.": "Die Erlaubnis ist abgelaufen. Das passiert nach 30 Tagen ohne diese Software oder nach einem neuen Passwort bei Twitch. Drücke einmal „Verbinden“, deine Tasten bleiben, wie sie sind.",
    "Twitch has refused it.": "Twitch hat abgelehnt.",
    "Good to know: The software renews the permission by itself. If you do not use it for 30 days, Twitch ends it. Then just press \"Connect\" again.": "Gut zu wissen: Die Software erneuert die Erlaubnis von selbst. Nutzt du sie 30 Tage lang nicht, beendet Twitch sie. Dann einfach noch einmal „Verbinden“ drücken.",
    "Make an application at Twitch once, it is free:\n\n1. Open the page and press \"Register Your Application\".\n2. Any name, as address http://localhost, as client type \"Public\".\n3. Copy the \"Client ID\" into the field here.": "Einmal eine App bei Twitch anlegen, sie ist kostenlos:\n\n1. Die Seite öffnen und „Deine Anwendung registrieren“ drücken.\n2. Name beliebig, als Adresse http://localhost, als Client-Typ „Öffentlich“ (Public).\n3. Die „Client-ID“ kopieren und hier in das Feld einfügen.",
    "Client ID from Twitch": "Client-ID von Twitch",
    "Open the page of Twitch": "Twitch-Seite öffnen",
    "Connect Twitch under Plugins first.": "Verbinde Twitch zuerst unter Plugins.",
    "Please connect again: in the settings under Plugins. Twitch ends the permission after 30 days without use.": "Bitte neu verbinden: in den Einstellungen unter Plugins. Twitch beendet die Erlaubnis nach 30 Tagen ohne Nutzung.",
    "Clip": "Clip",
    "Marker": "Marker",
    "Message": "Nachricht",
    "Viewers": "Zuschauer",
    "Offline": "Offline",
    "Saved": "Gespeichert",
    "Sent": "Gesendet",
    "Failed": "Fehler",
    "Not live": "Nicht live",
    "Discord allows this only with an application of your own. It is free and made once:\n\n1. Open the page and press \"New Application\", any name will do.\n2. Under \"OAuth2\" switch on \"Public Client\", add this address under \"Redirects\" and save:\n%s\n3. Copy the \"Client ID\" from there into the field here.\n\nThe permission is kept in a file only you can read, not in a profile.": "Discord erlaubt das nur mit einer eigenen App. Sie ist kostenlos und einmal angelegt:\n\n1. Die Seite öffnen und „App erstellen“ drücken (eine Infoseite davor überspringen), der Name ist egal.\n2. Unter „OAuth2“ „Public Client“ einschalten, bei „Redirects“ diese Adresse eintragen und speichern:\n%s\n3. Die „Anwendungs-ID“ (auch „Client ID“) kopieren und hier in das Feld einfügen.\n\nDie Erlaubnis steht in einer Datei, die nur du lesen kannst, nicht in einem Profil.",
    "Discord undoes this when the software ends: your microphone is open again then.": "Discord nimmt das zurück, wenn die Software endet: Dein Mikrofon ist dann wieder offen.",
    "Open the page of Discord": "Discord-Seite öffnen",
    "Address for \"Redirects\"": "Adresse für „Redirects“",
    "Client ID": "Anwendungs-ID",
    "Client secret": "Client Secret",
    "Cancel": "Abbrechen",
    "Connect Discord under Plugins first.": "Verbinde Discord zuerst unter Plugins.",
    "Mic off": "Mikro aus",
    "Mute or unmute yourself in Discord": "In Discord stumm schalten oder wieder sprechen",
    "Sound off": "Ton aus",
    "Channel": "Kanal",
    "Hang up": "Auflegen",
    "Talk mode": "Modus",
    "Member": "Mitglied",
    "Mic": "Mikro",
    "Microphone, channels, volume": "Mikrofon, Kanäle, Lautstärke",
    "Hear nothing in Discord, or hear again": "In Discord nichts hören oder wieder hören",
    "Leave the voice channel": "Den Sprachkanal verlassen",
    "Switch between voice activity and push to talk": "Zwischen Sprachaktivierung und Push-to-Talk wechseln",
    "Join which voice channel?": "Welchem Sprachkanal beitreten?",
    "Mute which member?": "Welches Mitglied stumm schalten?",
    "Which member?": "Welches Mitglied?",
    "Only for you, the others still hear them.": "Nur für dich, die anderen hören das Mitglied weiter.",
    "How loud you hear this member. Push the knob to mute them for yourself.": "Wie laut du dieses Mitglied hörst. Drücken schaltet es nur für dich stumm.",
    "The volume of Discord. Push the knob to hear nothing.": "Die Lautstärke von Discord. Drücken schaltet den Ton dort aus.",
    "How loud Discord takes your microphone. Push the knob to mute yourself.": "Wie laut Discord dein Mikrofon übernimmt. Drücken schaltet dich stumm.",
    "This moves you, also out of another voice channel. The next press leaves it.": "Du wechselst dorthin, auch aus einem anderen Sprachkanal. Der nächste Druck verlässt ihn.",
    "Which member, how much?": "Welches Mitglied, wie viel?",
    "How loud you hear this member, only for you.": "Wie laut du dieses Mitglied hörst, nur für dich.",
    "Server": "Server",
    "Voice channel": "Sprachkanal",
    "No server": "Kein Server",
    "No voice channel": "Kein Sprachkanal",
    "Nobody else in your voice channel": "Niemand sonst im Sprachkanal",
    "Source": "Quelle",
    "Filter": "Filter",
    "Audio file": "Audiodatei",
    "Collection": "Sammlung",
    "Desktop": "Desktop",
    "Mic/Aux": "Mikro/Aux",
    "Other": "Andere",
    "Sources from": "Quellen von",
    "Show or hide which source?": "Welche Quelle ein- und ausblenden?",
    "First the scene or the group, then the source in it.": "Zuerst die Szene oder Gruppe, dann die Quelle darin.",
    "Switch which filter?": "Welchen Filter schalten?",
    "First the source, then its filter.": "Zuerst die Quelle, dann ihr Filter.",
    "Play what?": "Was abspielen?",
    "Add the file in OBS as a media source to the scene. The next press stops it.": "Füge die Datei in OBS als Medienquelle zur Szene hinzu. Der nächste Druck stoppt sie.",
    "Which scene collection?": "Welche Szenensammlung?",
    "Not connected": "Nicht verbunden",
    "Choose…": "Auswählen…",
    "No scene": "Keine Szene",
    "No source": "Keine Quelle",
    "No filter": "Kein Filter",
    "No media": "Keine Medien",
    "No audio source": "Keine Tonquelle",
    "No profile": "Kein Profil",
    "No collection": "Keine Sammlung",
    "Media source": "Medienquelle",
    "\"%s\" is disabled in OBS. Choose a device for it there under Settings, Audio.": "„%s“ ist in OBS deaktiviert. Wähle dort unter Einstellungen, Audio ein Gerät dafür aus.",
    "The source \"%s\" from the audio settings of OBS. Push the knob to mute it.": "Die Quelle „%s“ aus den Audio-Einstellungen von OBS. Regler drücken schaltet sie stumm.",
    "Knobs": "Regler",
    "Buttons": "Tasten",
    "Actions from": "Aktionen von",
    "Report a problem…": "Problem melden…",
    "Suggest an idea…": "Idee vorschlagen…",
    "This goes with your report": "Das geht mit deiner Meldung mit",
    "Included": "Dabei",
    "Never included": "Nie dabei",
    "Version of the software": "Version der Software",
    "Linux and desktop": "Linux und Oberfläche",
    "Is the device found?": "Wird das Gerät gefunden?",
    "Last run logs, without names": "Letzte Protokolle, ohne Namen",
    "Passwords and sign-ins": "Passwörter und Anmeldungen",
    "Your name and the name of the PC": "Dein Name und der Name des PCs",
    "Names from Discord, Twitch and OBS": "Namen aus Discord, Twitch und OBS",
    "Network addresses": "Netzwerkadressen",
    "On GitHub everybody can see your report. You need an account there. Nothing is sent before you press the button on that page.":
        "Auf GitHub kann jeder deine Meldung sehen. Du brauchst dort ein Konto. Abgeschickt wird erst, wenn du auf der Seite selbst auf Senden klickst.",
    "Copy and go to GitHub": "Kopieren und weiter zu GitHub",
    "Save as file…": "Als Datei speichern…",
    "Copied. Click into the field Report on the page and press Ctrl+V. Leave this window open until then.":
        "Kopiert. Klick auf der Seite in das Feld Bericht und drück Strg+V. Lass dieses Fenster bis dahin offen.",
    "The file could not be saved.": "Die Datei ließ sich nicht speichern.",
    "Saved.": "Gespeichert.",
    "Which scene?": "Welche Szene?",
    "Not switched on": "Nicht eingeschaltet",
    "Connecting …": "Verbinde …",
    "Connected": "Verbunden",
    "scenes: %d": "Szenen: %d",
    "OBS does not accept the password": "OBS nimmt das Passwort nicht an",
    "OBS cannot be reached. Is it running?": "OBS ist nicht erreichbar. Läuft es?",
    "This computer": "Dieser Rechner",
    "Another computer at home": "Anderer Rechner im Heimnetz",
    "Where does OBS run?": "Wo läuft OBS?",
    "Port": "Port",
    "Password": "Passwort",
    "Connect": "Verbinden",
    "Disconnect": "Trennen",
    "Please check the address.": "Bitte die Adresse prüfen.",
    "Please check the port.": "Bitte den Port prüfen.",
    "Start / stop recording": "Aufnahme starten / stoppen",
    "Start / stop stream": "Stream starten / stoppen",
    "Recording": "Aufnahme",
    "Stream": "Stream",
    "Scene": "Szene",
    "Hold the button for a second": "Taste eine Sekunde halten",
    "Hold the button for a second, so nobody goes live by accident.": "Taste eine Sekunde halten, damit niemand aus Versehen live geht.",
    "Connect OBS under Plugins first.": "Verbinde OBS zuerst unter Plugins.",
    "In OBS open Tools, WebSocket Server Settings, and enable the server. \"Show Connect Info\" there shows the password. If OBS runs on another computer, its firewall may ask once.\n\nThe password is kept in a file only you can read, not in a profile. The connection is not encrypted, so use it only in your home network.": "In OBS unter Werkzeuge, WebSocket-Servereinstellungen den Server aktivieren. „Verbindungsinformationen anzeigen“ zeigt dort das Passwort. Läuft OBS auf einem anderen Rechner, fragt dessen Firewall eventuell einmal nach.\n\nDas Passwort liegt in einer Datei, die nur du lesen kannst, nicht in einem Profil. Die Verbindung ist nicht verschlüsselt, nutze sie also nur im Heimnetz.",
    "Delete '%s'? 'Standard' is used then.": "'%s' löschen? Danach gilt „Standard“.",
}


def selftest():
    """Every literal T("...") has a translation, and translations keep the placeholders in order."""
    bad = []
    here = os.path.dirname(os.path.abspath(__file__))
    for name in sorted(os.listdir(here)):
        if name.endswith(".py"):
            with open(os.path.join(here, name), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if (isinstance(n, ast.Call) and getattr(n.func, "id", "") == "T" and n.args
                        and isinstance(n.args[0], ast.Constant) and n.args[0].value not in DE):
                    bad.append("%s: %r" % (name, n.args[0].value))
    fields = re.compile(r"%[+0-9.]*[a-z%]")
    bad += ["placeholders: %r" % k for k, v in DE.items() if fields.findall(k) != fields.findall(v)]
    for code in LANGUAGES:
        if code not in ("en", "de"):
            words = table(code)
            bad += ["%s: missing %r" % (code, k) for k in DE if k not in words and k != "GUIDE.md"]
            bad += ["%s: unknown %r" % (code, k) for k in words if k not in DE]
            bad += ["%s: placeholders: %r" % (code, k) for k, v in words.items()
                    if fields.findall(k) != fields.findall(v)]
    bad += ["system: %r" % (env,) for env, code in (
        ({}, "en"), ({"LANG": "C.UTF-8"}, "en"), ({"LANG": "de_AT.UTF-8"}, "de"), ({"LANG": "pt_PT.UTF-8"}, "pt_BR"),
        ({"LANG": "de_DE.UTF-8", "LC_MESSAGES": "en_US.UTF-8"}, "en"), ({"LANG": "nl_NL.UTF-8"}, "en"),
        ({"LANG": "en_GB.UTF-8", "LANGUAGE": "nl:fr:en"}, "fr")) if of_system(env) != code]
    for b in bad:
        print("  i18n " + b)
    print("  i18n: %d texts in %d languages: %s" % (len(DE), len(LANGUAGES), "OK" if not bad else "FAIL"))
    return not bad
