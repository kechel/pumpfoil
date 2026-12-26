# Watch-App (Connect IQ, Monkey C)

Pump-Foil-Recorder für Fenix 7X Pro Solar (+ 7 Pro / 7). Zeichnet GPS + rohe
Beschleunigung auf, zeigt 1–3 konfigurierbare Datenfelder, Vibrationsalarm bei
Speed-Schwellen, und lädt die Roh-Daten gechunkt auf den Server.

> **Status: kompiliert sauber** mit SDK 9.2.0 für fenix7xpro (warnungsfrei, gradual
> typecheck) → `bin/foil-fenix7xpro.prg`. Noch **nicht auf echter Hardware** getestet.
> Auf dem Gerät zu validieren: Speicher/RAM bei 25 Hz, reale Accel-Sample-Rate, Akku,
> Chunkgröße vs. BLE-Limit, und das tatsächliche Aufzeichnungs-/Upload-Verhalten.

## Toolchain-Setup

**SDK + Developer-Key (automatisiert):**
```bash
./setup-sdk.sh        # lädt aktuelles Linux-SDK direkt von Garmin + erzeugt Dev-Key
```
Das SDK (`monkeyc`/`monkeydo`, Java 21 nötig) ist öffentlich ladbar — kein Login nötig.

**Device-Files (einmalig, MANUELL — Garmin-Login erforderlich):**
Die geräte­spezifischen Compiler-Files (fenix 7X Pro etc.) liegen hinter Garmin-Auth
(`api.gcs.garmin.com` → 401; `monkeynet.garmin.com` nicht öffentlich auflösbar) und sind
**nicht headless ladbar**. Einmalig auf einem Rechner mit Display:
1. SDK-Manager starten (`connectiq-sdk-manager-linux.zip`; braucht `libsecret-1`),
2. mit Garmin-Account einloggen,
3. Gerät **„fenix 7X Pro"** herunterladen.
Die Files landen in `~/.Garmin/ConnectIQ/Devices/` und werden vom CLI-`monkeyc` gefunden.
(Alternativ den ganzen Ordner `~/.Garmin/ConnectIQ/Devices/fenix7xpro/` von einem
eingerichteten Rechner herüberkopieren.)

## Bauen & testen
```bash
./build.sh fenix7xpro   # -> bin/foil-fenix7xpro.prg (SDK ~/connectiq-sdk, Key ~/.connectiq)
~/connectiq-sdk/bin/monkeydo bin/foil-fenix7xpro.prg fenix7xpro  # Simulator
```

## Auf die echte Uhr (Sideload, ohne Store)
```bash
# Uhr per USB anschließen, dann:
cp bin/foil-fenix7xpro.prg /run/media/$USER/GARMIN/GARMIN/APPS/
```
App erscheint danach in der Aktivitätsliste der Uhr.

## Verknüpfung mit dem Account
1. Auf der Website einloggen → „Uhr verbinden" → Pairing-Code erzeugen.
2. Garmin-Connect-Phone-App → diese App → Einstellungen → Code eintragen.
3. Nach der Session: Menü → „Upload (WLAN)“. Beim ersten Upload löst die App den
   Code ein und speichert den Device-Token dauerhaft.

## Dateien
- `source/FoilApp.mc` — App-Einstieg, Settings, Background-Service.
- `source/SessionRecorder.mc` — Recording (FIT + Roh-Puffer GPS/Accel), Live-Stats, Alarm.
- `source/RecordView.mc` / `RecordDelegate.mc` — UI (Datenfelder) + Steuerung.
- `source/Uploader.mc` — Pairing + gechunkter Upload (+ Background-Service).
- `resources/settings/` — konfigurierbare Datenfelder, Alarm-Schwellen, Pairing-Code.

## Welche Garmin-Geraete wir unterstuetzen — und welche bewusst nicht

`watch/manifest.xml` fuehrt **121** Geraete, installiert sind (SDK-Manager) **165**. Die Differenz
ist Absicht, stand aber bis zum 01.09.2026 nirgends geschrieben:

| Gruppe | Warum nicht |
|---|---|
| Radcomputer (`edge*`) und Handgeraete (`gpsmap*`, `montana*`, `oregon*`, `rino*`, `etrextouch`) | Sitzen nicht am Handgelenk — kein Handgelenk-Accel, kein Puls. Unsere Erkennung hat dort keine Datengrundlage. |
| Golf/Aviatik-Altgeraete (`approachs60`, `d2bravo*`, `d2charlie`) | Dieselbe Generation wie die alten fēnix: zu wenig Speicher, zu alte API. |
| Alte Uhren (`fenix3*`, `epix` Gen 1, `fr230/235/45/630/735xt/920xt`, `vivoactive` Gen 1, `garminswim2`) | Unter unserer API-/Speicher-Untergrenze. |
| `vivoactive_hr` | Speicher (128 KB) und API (2.4.1) reichen; der Bau scheitert nur an Byte-Arrays (`new [0]b`, Accel-Puffer in `SessionRecorder.mc`), die das Geraet nicht kennt (Probebau 26.12.2026). Machbar als Minimal-Fassung, s. docs/TODO.md „vivoactive HR". |

**Neue Geraete mitbekommen** — dafuer gibt es `scripts/garmin-devices-check.py` (rein lesend). Es
vergleicht die installierten Geraetedateien mit dem Manifest und kennt die Ausnahmen oben, meldet
also nur **echte** Neuzugaenge, samt der fertigen `iq:product`-Zeile.

**Wichtig, wie neue Geraetedateien hereinkommen:** nur ueber den **Connect IQ SDK Manager auf Jans
Mac**. Der Manager ist ein GUI-Programm **ohne CLI** (WebKit-basiert; auf der VM startet das Binary
nicht einmal, `libwebkit2gtk-4.0.so.37` fehlt), und die Geraeteliste kommt aus Garmins
**angemeldetem** Dienst (`api.gcs.garmin.com` + Account-Services stecken im Binary). Es gibt also
keinen anonymen Download-Weg — **ohne Garmin-Konto kein Geraet.** Ablauf: Jan haakt die neuen
Geraete im Manager an, bringt den Ordner `~/.Garmin/ConnectIQ/Devices/` her (oder gibt einen
Tarball), danach ist alles andere automatisierbar: Skript laufen lassen, `iq:product` ergaenzen,
`build-all.sh`, Store-Release.

**Erledigt am 01.09.2026:** Jan hat die Geraetedateien vom Mac herbergebracht (173 statt 165
Ordner), das Pruefskript nannte **8** fehlende Geraete, alle sind im Manifest — **121 → 129**:

| neu im Manifest | Anmerkung |
|---|---|
| `fenix943mm`, `fenix947mm` | fēnix 9 |
| `fenix9pro43mm`, `fenix9pro47mm`, `fenix9pro51mm` | fēnix 9 Pro |
| `fenix9prosolar47mm`, `fenix9prosolar51mm` | fēnix 9 Pro Solar |
| **`fenix843mm`** | **fēnix 8 in 43 mm — fehlte uns schon vorher**, ohne dass es jemand gemerkt hat. Genau dafuer ist das Skript da. |

Alle acht haben **768 KB** watchApp-Speicher, fallen also in den VOLLEN Build — `monkey.jungle`
ordnet Sonderstufen namentlich zu, an der Datei war deshalb nichts zu aendern. Probebau (Release,
in den Scratchpad, `watch/bin` unangetastet): `fenix947mm` **105 852 B**, `fenix843mm`
**103 132 B** — genau in der Groessenordnung der fēnix 847 mm und weit unter der Grenze.
**Ausgeliefert wird das erst mit dem naechsten Store-Release** (`build-all.sh` schreibt in das LIVE
verzeichnis `watch/bin`).
