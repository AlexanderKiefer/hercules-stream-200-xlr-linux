# Kurzanleitung

[English](GUIDE.md)

Das Hercules mischt den Ton selbst. Die Software gibt ihm seine Einstellungen, schickt deine Programme
auf die richtige Spur und zeichnet das Display. Alles hier gilt für das Profil **Default**, also für den
Zustand nach dem ersten Start oder nach **Auf Standard zurücksetzen**.

## Erster Start

1. Hercules anschließen und die Software starten. Fehlt etwas, bietet sie die Einrichtung an.
2. In den Toneinstellungen von Linux **Hercules_System** als Ausgabe und **Hercules_XLR_Pure** als Eingabe
   wählen. Von allein nimmt Linux als Eingabe oft „Hercules Stream 200 XLR Multichannel“ (Mehrkanal). Darin
   steckt der Stream-Mix, also auch Spiele und System, nicht nur dein Mikrofon. Beim Start zeigt ein
   Fenster, ob beides stimmt. Der Haken darin schaltet es ab.
3. In Discord als Mikrofon **Hercules_XLR_Pure** wählen, als Ausgabe „Default“ lassen.

Nach dem Einstecken dauert es rund 8 Sekunden, bis das Display deine Seite zeigt. Ohne Hercules wartet
die Software. Im Tray-Menü steht, ob es verbunden ist.

## Zwei Mixe

| Mix | Wer hört ihn | Balken am Display |
|---|---|---|
| **Creator** | du | linkes Paar |
| **Audience** | dein Stream | rechtes Paar |

Mit der Taste **Creator / Audience** wählst du den Mix. Die Regler ändern nur diesen Mix, und die Kopfhörer
spielen ihn ab. So prüfst du, was dein Stream hört. Stell danach wieder auf Creator.

## Seite 1: Main

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Regler** | Mikrofon | System | Discord | Spiele |
| **Taste** | Mute XLR | Mute System | Mute Discord | Mute Game |

- **Regler drehen:** Lautstärke im gewählten Mix.
- **Regler drücken:** stumm, nur im gewählten Mix. Das Balkenpaar dieses Mixes verliert seine Farbe.
- **Taste drücken:** stumm in beiden Mixen. Symbol und Name werden grau.
- **Regler 1** bestimmt, wie laut du dich selbst hörst. Discord bekommt dein Mikrofon auch bei 0.
- **Mute XLR** schaltet das Mikrofon für alle ab, auch für Discord. Die Taste ist rot, solange es aus ist.

Discord und Spiele landen beim Start automatisch auf ihrer Spur. Alles andere läuft über System.

## Seite 2: Media

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Regler** | Spotify | Browser | VLC / mpv | Standardausgabe |
| **Taste** | Mute Spotify | Mute Browser | frei | nächste Seite |

Hier regelt die Software die Lautstärke der Programme unter Linux. Deshalb gibt es nur ein Balkenpaar, und
Drehen und Drücken wirken auf beide Mixe. Ein Programm erscheint erst, wenn es Ton abspielt.

## Tasten rechts

| Taste | Funktion |
|---|---|
| Lautsprecher | alle Spuren im Gerät stumm, nochmal drücken hebt es auf |
| Seite | nächste Seite |
| Creator / Audience | Mix wählen |
| Kette | Funktion des Geräts, die Software ändert daran nichts |

**Achtung:** Ob dich andere in Discord bei gedrückter Lautsprechertaste noch hören, ist nicht getestet. Zum
sicheren Stummschalten nimm **Mute XLR**.

Die Helligkeit stellst du mit der Taste auf der Rückseite ein (drei Stufen).

## Einstellungen ändern

![Einstellungen](images/settings-de.png)

Klick auf das Symbol im Tray, dann **Einstellungen…**.

- Änderungen erscheinen sofort am Gerät. **Speichern** behält sie, **Verwerfen** holt den gespeicherten Stand zurück.
- **Quelle:** `hw:…` ist eine Spur im Gerät. Ein Programmname wie `spotify`, `browser` oder `default` wird unter
  Linux geregelt. Mehrere Namen trennst du mit `|`.
- **Seiten:** **+** legt eine an. Ein Doppelklick auf den Namen benennt sie um, ebenso das Menü **⋯** daneben. Dort lässt sie sich
  auch löschen.
- **Aussehen** (oben rechts) ändert das Fenster.
- **Hintergrund:** Farbe, eines der 12 mitgelieferten Bilder oder ein eigenes, am besten 480 × 272 Pixel.
- **Profile:** **Neu…** legt eine Kopie an. Ein Profil gilt, sobald du es auswählst.
- **Auf Standard zurücksetzen** gibt es nur beim Profil Default. Der alte Stand bleibt als `config.toml.bak`.

### Backup und Weitergeben

Unter **Einstellungen**, Zeile **Backup**:

- **Sichern…** legt alles in eine Datei: Profile, Bilder, Töne, eigene Themes und das Mikrofon. Heb sie am besten auch
  außerhalb des PCs auf.
- **Wiederherstellen…** holt alles zurück, auch auf einem anderen PC.
- **Automatisches Backup:** Die Software macht selbst eins und ersetzt es, sobald sich etwas geändert hat. Es gibt immer nur
  das eine, du findest es unter **Wiederherstellen…**. Nach dem Wiederherstellen steckt darin dein Stand davor.
- **Profil teilen…** steht oben im Menü **⋯** neben dem Profil. Es ist zum Weitergeben und enthält nur das angezeigte Profil. Befehle, Webseiten und Dateien auf Tasten,
  Discord-Kanäle und -Mitglieder bleiben weg. Beim Empfänger kommt es als neues Profil dazu.

Die Anmeldung bei OBS, Discord und Twitch ist nie in der Datei, auf einem neuen PC verbindest du alles neu. Lautstärken gehören
auch nicht dazu. Startet eine Datei etwas auf deinem PC, zeigt die Software es dir vorher. Bei fremden Dateien im
Zweifel **Nein** wählen.

Ob die Software beim Anmelden startet und nach Updates sucht, wählst du im Fenster beim ersten Start, unter **Einstellungen**
oder im Tray-Menü.

## Aktionen für Tasten

| Aktion | Was passiert |
|---|---|
| Stumm / Halten | Quelle umschalten, oder nur solange du drückst (bei stummer Quelle: Push-to-Talk) |
| Allein | alle anderen Spuren des Geräts stumm, nächster Druck holt sie zurück |
| Lautstärke / Pegel setzen | eine Quelle lauter, leiser oder fest / mehrere Spuren auf einmal |
| Medien, Klang | Play / Pause, Titel wechseln, eine Klangdatei abspielen |
| Webseite, Datei, Programm, Befehl | öffnen oder starten |
| Kürzel | drückt Tasten wie eine Tastatur (auf manchen Systemen vorher einmal **Erlauben…** drücken) |
| Seite, Profil | wechseln |
| Discord | Mikrofon, Ton, Sprachkanal und mehr, siehe [Discord](#discord-auf-tasten-und-reglern) |
| OBS | Szenen, Aufnahme, Stream, Quellen, Filter und mehr, siehe [OBS](#obs-auf-tasten-und-reglern) |
| Twitch | Clip, Marker, Chat, Zuschauer und mehr, siehe [Twitch](#twitch-auf-tasten) |

Ziehen im Gerätebild tauscht zwei Regler oder zwei Tasten, auch auf eine andere Seite; mit **Strg** wird kopiert.
Quellen und Aktionen lassen sich von rechts auf das Bild ziehen.

Eigene Symbole: am besten ein quadratisches PNG mit transparentem Hintergrund, angezeigt mit 32 x 32 Pixeln.

## Streamer-Modus

![Streamer-Modus: das Gerät mit Live-Pegeln](images/streamer-mode.png)

Das **Schloss** unten links im Gerätebild schaltet den Streamer-Modus ein: Alle Einstellungen verschwinden. Das Bild zeigt dann live Pegel, Lautstärken und
Stummschaltungen, und Klicks bedienen das Gerät: Tasten drücken, Regler anklicken (stumm im gewählten Mix), Regler
drehen mit Mausrad oder durch Ziehen (nach oben oder rechts = lauter). Der Ring am Regler zeigt die Lautstärke im
gewählten Mix, das Gerät übernimmt sie beim Loslassen. Graue Balken sind stumm. Der Kopfhörerregler geht nur am Gerät.

**Creator/Audience und Link** legen im Fenster nur fest, was dessen Regler ändern: einen Mix oder mit Link beide zusammen.
Ein kleines Kopfhörersymbol zeigt den Mix, den du hörst. Der, die LEDs und die Regler am Gerät lassen sich nur dort
umschalten. Drückst du dort Creator/Audience, wechselt das Fenster mit.

Für „Optisch“ gibt es keinen Pegel. Ein zweiter Klick auf das Schloss holt die Einstellungen zurück.

**Seite festhalten:** Mit der Stecknadel unten links bleibt das Gerät auf seiner Seite, auch wenn du im Fenster eine andere
wählst. Regler und Tasten im Fenster gehören dann zur dort gezeigten Seite. Die Seite am Gerät ist oben umrandet. Ein
zweiter Klick löst sie wieder, die Seitentaste am Gerät auch.

**Kompakt:** Das Symbol neben dem Schloss wechselt die Ansicht: groß, liegende Leiste, stehende Leiste. In der Leiste ist
der äußere Ring am Regler die Lautstärke, die zwei Hälften des inneren sind die Pegel (links Creator, rechts Audience). Namen
erscheinen beim Überfahren. Unter **Einstellungen** wählst du bei **Kompakte Ansicht**, welche Seiten die Leiste zeigt,
auch mehrere zugleich. Ein Feld, bei dem Regler und Taste leer sind, wird weggelassen.

Passt sie nicht in einer Reihe auf den Bildschirm, geht sie in der nächsten weiter. Zurück kommst du immer auch mit der
**rechten Maustaste** auf die Leiste oder das Gerätebild: **Zurück zu den Einstellungen**.

![Kompakte Ansicht mit zwei Seiten](images/compact.png)

**Pegel nach dem Einschalten:** Das Gerät vergisst seine Pegel ohne Strom. Die Software merkt sie sich und stellt sie nach
dem Einschalten wieder her. Stummschaltungen bleiben, wie sie sind.

Beim Start öffnet sich das Fenster so, wie du es zuletzt genutzt hast, im Streamer-Modus oder nicht. Schließt du es, läuft die
Software im Tray weiter. Unter **Einstellungen** lässt sich das Fenster immer im Vordergrund halten.

## Mikrofon einstellen

![Mikrofon-Fenster](images/microphone-de.png)

**Mikrofon** zeigt die Einstellungen anstelle des Gerätebilds. Alles wirkt sofort und bleibt erhalten, **Speichern** ist nicht nötig.
Das Hercules rechnet selbst, der PC wird nicht belastet.

1. **Typ** wählen. Für den Hercules-Pre-Amp und Kondensatormikrofone braucht es 48 V: Typ mit „48 V“ wählen **und** den
   48-V-Knopf hinten am Gerät eindrücken. Für ein Bändchenmikrofon 48 V nie einschalten.
2. **Gain** so einstellen, dass der Pegel beim normalen Sprechen „gut“ zeigt.
3. **Vorlage** wählen, zum Beispiel „Radio, hell“. Typ und Gain bleiben dabei, wie sie sind.

| Teil | Wirkung |
|---|---|
| Noise Gate | Schließt, wenn du nicht sprichst: weniger Tastatur und Lüfter. |
| Kompressor | Macht laute Wörter leiser und hebt den Rest an. |
| Limiter | Die Stimme wird nie lauter als die Schwelle. |
| Equalizer | Klang der Stimme. Doppelklick in den freien Raum legt einen Punkt an, Doppelklick auf einen Punkt entfernt ihn, Ziehen verschiebt ihn. Die Balken zeigen live, welche Töne ankommen. |

Der Punkt beim Pegel zeigt, ob gerade etwas durchkommt: grün wird übertragen, grau nicht. Schieb das **Noise Gate** so weit
hoch, bis er beim Tippen grau bleibt und beim Sprechen grün wird.

**Alle Werte** zeigt jeden Wert einzeln. **Speichern als…** legt eine eigene Vorlage an, die festen Vorlagen ändern sich nie.

## Audience-Mix in OBS

Der Eingang **Hercules_Audience** liefert genau das, was dein Stream hören soll: alle Spuren so laut, wie du sie im
Audience-Mix einstellst.

1. In OBS eine **Audio-Eingabeaufnahme** anlegen und **Hercules_Audience** wählen.
2. Desktop-Audio und Mikrofon in OBS ausschalten. Beide sind schon im Mix, sonst ist alles doppelt.

Nimm den Eingang nicht als Mikrofon in Discord, sonst hören sich die anderen selbst.

## OBS auf Tasten und Reglern

Getestet mit OBS 33.0.3 (64 Bit) unter Windows.

1. In OBS **Werkzeuge → WebSocket-Servereinstellungen** öffnen, den Server aktivieren und unter
   **Verbindungsinformationen anzeigen** das Passwort nachsehen.
2. In der Software **Plugins** öffnen, wählen, wo OBS läuft, das Passwort (und die Adresse des anderen Rechners)
   eintragen und **Verbinden** drücken. Der Kreis neben OBS ist grün, wenn die Verbindung steht, rot, wenn OBS nicht
   erreichbar ist, und grau, wenn nichts eingerichtet ist. Er folgt OBS von selbst.
3. Unter **Gerät** **Tasten** wählen, dann **Aktionen von: OBS**, und ein Feld auf eine Taste ziehen. Darunter wählst
   du zum Beispiel die Szene.

| Feld | Was passiert |
|---|---|
| Szene | wechselt zu dieser Szene |
| Aufnahme, Stream | starten und stoppen |
| Quelle | blendet eine Quelle oder Gruppe in einer Szene ein und aus |
| Filter | schaltet den Filter einer Quelle ein und aus |
| Audiodatei | spielt eine Medienquelle von vorn, der nächste Druck stoppt sie |
| Profil, Sammlung | wechselt das OBS-Profil oder die Szenensammlung |

**Audiodatei:** Füge die Datei in OBS mit **Quellen → + → Medienquelle** zur Szene hinzu. Auf der Taste wählst
du dann die Szene und die Datei. Die Taste wechselt die Szene nicht: Zu hören ist die Datei nur, solange eine Szene mit
ihr aktiv ist.

**Regler:** Unter **Regler** gibt es bei **Quellen von: OBS** die Lautstärke von **Desktop** (Desktop-Audio in OBS),
**Mikro/Aux** und jeder anderen Tonquelle. Drücken schaltet sie in OBS stumm. 100 % sind 0 dB in OBS.
Tut sich bei **Desktop** oder **Mikro/Aux** nichts, ist die Quelle in OBS deaktiviert: dort unter
**Einstellungen → Audio** ein Gerät dafür auswählen.

Die Tasten folgen OBS, auch wenn du dort etwas umstellst: Eine Szenentaste leuchtet, solange ihre Szene aktiv ist,
eine Quelle, solange sie sichtbar ist, ein Filter, solange er an ist. Aufnahme und Stream blinken, solange sie laufen.
Auf dem Display ist grün, was aktiv ist, eine laufende Aufnahme oder ein laufender Stream rot. Ohne Verbindung sind sie grau und die Tasten dunkel. **Der Stream startet und
stoppt erst, wenn du die Taste eine Sekunde hältst.** Lässt du zu früh los, sagt es der Streamer-Modus. Benennst
du in OBS etwas um, wähle es neu aus.

Adresse und Passwort stehen in `~/.config/hercules-stream/obs.json`, nur für dich lesbar und nicht in einem Profil. Das
Passwort steht dort im Klartext, nimm also eins, das du sonst nirgends verwendest, etwa das von OBS erzeugte. Die
Verbindung ist nicht verschlüsselt: nur im Heimnetz verwenden.

## Discord auf Tasten und Reglern

Die Tasten und Regler wirken in Discord selbst, die anderen sehen also auch, wenn du stumm bist. Discord erlaubt das nur mit
einer eigenen App. Sie ist kostenlos und einmal angelegt:

1. In der Software **Plugins** öffnen, bei Discord auf **Einstellungen** und dann **Discord-Seite öffnen** drücken.
2. Eine Infoseite überspringen, dann **App erstellen** drücken. Der Name ist egal.
3. Links **OAuth2** wählen, **Public Client** einschalten, unter **Redirects** nur `http://127.0.0.1` eintragen und
   unten speichern.
4. Die **Anwendungs-ID** (auch „Client ID“) von dort in die Software kopieren und **Verbinden** drücken.
5. In Discord erscheint eine Nachfrage: **Autorisieren**.

Danach unter **Gerät → Tasten** bei **Aktionen von: Discord** ein Feld auf eine Taste ziehen:

| Feld | Was die Taste macht |
|---|---|
| Mikro aus | schaltet dich stumm, rot solange du stumm bist |
| Ton aus | du hörst nichts mehr, rot solange der Ton aus ist |
| Kanal | wechselt in diesen Sprachkanal, der nächste Druck verlässt ihn; grün solange du dort bist |
| Auflegen | verlässt den Sprachkanal |
| Modus | wechselt zwischen Sprachaktivierung und Push-to-Talk (grün) |
| Mitglied | schaltet jemanden stumm, nur für dich |
| Lautstärke | macht ein Mitglied lauter oder leiser, nur für dich |

**Regler:** Unter **Regler** gibt es bei **Quellen von: Discord** die Lautstärke von Discord (**Ausgabe**), deinem Mikrofon dort
(**Mikro**) und einem **Mitglied**. Drücken schaltet stumm. Die Regler gehen bis 100 %, auch wenn Discord selbst mehr erlaubt.

Mitglieder kannst du auswählen, solange sie mit dir im selben Sprachkanal sind. Ist jemand nicht da, ist die Taste grau.
Tasten und Regler folgen auch, wenn du in Discord etwas umstellst.

**Achtung:** Endet die Software, nimmt Discord alles zurück, was sie dort eingestellt hat: Lautstärken, und auch dein Mikrofon
ist wieder offen.

Die Erlaubnis steht in `~/.config/hercules-stream/discord.json`, nur für dich lesbar und nicht in einem Profil. **Trennen**
löscht sie dort. Im Profil stehen aber die Namen der gewählten Kanäle und Mitglieder.

## Twitch auf Tasten

1. In der Software **Plugins** öffnen, bei Twitch auf **Einstellungen** drücken.
2. **Verbinden** drücken. Dein Browser öffnet Twitch, die Software zeigt einen Code.
3. Prüfe, ob bei Twitch derselbe Code steht, und erlaube es dort. Fertig.

Danach unter **Gerät → Tasten** bei **Aktionen von: Twitch** ein Feld auf eine Taste ziehen:

| Feld | Was die Taste macht |
|---|---|
| Clip | erstellt einen Clip der letzten Sekunden, nur während du live bist |
| Marker | setzt einen Marker in der Aufzeichnung, auf Wunsch mit Notiz, nur während du live bist |
| Nachricht | schreibt deinen Text sofort in deinen Chat |
| Zuschauer | zeigt, wie viele zuschauen, jede Minute neu; ein Druck fragt sofort nach |
| Ansage | schreibt eine Ankündigung in deinen Chat, in der Farbe, die du wählst |
| Abwehr | schaltet den Abwehrmodus um, mit den Regeln, die du dafür bei Twitch eingestellt hast; grün, solange er an ist |
| Chat | nur Follower, nur Abonnenten, nur Emotes oder Slow-Modus: schaltet um, grün, solange es an ist |
| Chat: Chat löschen | löscht alle Nachrichten für alle, **eine Sekunde halten** |
| Werbung | startet 30 bis 180 Sekunden Werbung, **eine Sekunde halten**; nur live und nur für Affiliates und Partner |

Die Taste sagt kurz, ob es geklappt hat, zum Beispiel „Gespeichert“ oder „Nicht live“. Ein Clip kann bis zu einer Minute
brauchen.

**Nach 30 Tagen neu verbinden?** Normalerweise nicht: Die Software erneuert die Erlaubnis von selbst. Nur wenn du sie 30 Tage
lang nicht benutzt oder dein Twitch-Passwort änderst, endet die Erlaubnis. Dann sind die Tasten grau, und eine Meldung sagt es
dir. Drücke unter **Plugins → Twitch** einmal **Verbinden**, deine Tasten bleiben, wie sie sind. Bringt eine neue Version neue
Twitch-Tasten mit, brauchen nur diese dort einmal **Verbinden**, die anderen laufen weiter.

Die Erlaubnis steht in `~/.config/hercules-stream/twitch.json`, nur für dich lesbar und nicht in einem Profil. **Trennen**
löscht sie dort. Nachrichten und Ankündigungen stehen im Profil, beim Teilen eines Profils bleiben sie weg.

## Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| KDE zeigt `Hercules_System` nicht im Lautstärke-Menü | Nach einem Update von 1.7.4 oder älter den PC einmal neu starten. Fehlt es dann noch: Lautsprecher in der Leiste anklicken, im Menü **☰** oben im Fenster **Virtuelle Geräte anzeigen** einschalten |
| `Hercules_System` fehlt | In den Toneinstellungen beim Hercules das Profil „Mehrkanal“ oder „Pro Audio“ wählen, Software neu starten |
| Kein Ton aus einem Programm | Ausgabe des Programms auf „Default“ oder `Hercules_System` stellen, Balken und Stummschaltung prüfen |
| Browser, Spotify oder Videoplayer sind leise oder stumm, obwohl ihr Regler oben ist | Auf Seite 1 den Regler **System** aufdrehen. Ihr Ton läuft durch ihn hindurch, beide Regler wirken zusammen. Für volle Lautstärke müssen beide oben sein, dazu der Kopfhörerregler |
| Ubuntu: Ein Doppelklick auf die heruntergeladene Datei tut nichts | Datei in **Downloads** lassen, Rechtsklick → **Eigenschaften** → Ausführen als Programm einschalten, dann dort doppelklicken. Auf dem Schreibtisch klappt der Doppelklick nicht |
| Andere hören deine Spiele oder sich selbst | Als Mikrofon **Hercules_XLR_Pure** statt „Multichannel“ wählen |
| Dich hört trotzdem niemand, der XLR-Balken im Streamer-Modus bleibt leer | `alsamixer` öffnen, mit F6 das Hercules wählen, F4 drücken und jeden stummen Aufnahmekanal einschalten (Leertaste oder M) |
| Die Twitch-Tasten sind grau | Clip und Marker gehen nur, während du live bist. Sonst unter **Plugins → Twitch** nachsehen: Ist die Erlaubnis abgelaufen, einmal **Verbinden** drücken |
| Niemand hört dich | **Mute XLR** und das Mikrofon in Discord prüfen |
| Display zeigt das Herstellerbild | 8 Sekunden warten, sonst Software neu starten |
| Nach dem Ausstecken sind Lautstärken anders | Etwa 10 Sekunden warten, die Software stellt sie wieder her. Der Kopfhörerregler gehört nicht dazu |

### Problem melden

Hilft das nicht, sag uns Bescheid. Du brauchst dafür ein kostenloses Konto bei GitHub.

1. **Einstellungen → Problem melden…** zeigt einen Bericht: Version, Linux-System, Gerät und die letzten Protokolle.
2. **Kopieren und weiter zu GitHub** öffnet ein Formular im Browser.
3. Schreib, was du gemacht hast und was passiert ist, klick in das Feld **Bericht**, drück Strg+V und schick es ab.

Von selbst wird nichts verschickt. Passwörter, Anmeldungen und Namen von Personen, Programmen, Szenen und Kanälen stehen
nicht im Bericht. Häng bitte keine Dateien aus `~/.local/state/hercules-stream/` an, darin können Namen stehen. Startet
die Software nicht, [öffne das Formular hier](https://github.com/AlexanderKiefer/hercules-stream-200-xlr-linux/issues/new/choose)
und schreib dein Linux-System dazu.

**Idee vorschlagen…** daneben ist für Wünsche. Ein Daumen hoch für eine Idee, die es schon gibt, hilft auch.

## Noch nicht getestet

- Twitch: Clip, Marker, Zuschauerzahl und Werbung während eines echten Streams, Abwehrmodus (nur gegen eine Nachbildung
  geprüft)
- Andere Distributionen als SteamOS, Ubuntu 26.04, Linux Mint 27, Fedora 45 (KDE), CachyOS (KDE) und Bazzite (KDE), unter Ubuntu die Kürzel
- Line In, Optisch, Music und Aux als Regler
- Der Eingang **Hercules_Audience** in OBS (am Gerät mit einem Testton geprüft)
