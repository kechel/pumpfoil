# Emulator der Huawei-Lite-Uhren (GT / Fit / D)

Die offene Engine der Lite-Uhren (OpenHarmony `arkui_ace_engine_lite`, `arkui_ui_lite`, JerryScript, freetype) als
Kommandozeilen-Programm für Linux. Es lädt unser gebautes Bündel und wird per Skript bedient: Krone, Finger, GPS, Sensoren,
Handy. Alles läuft an einer virtuellen Uhr, derselbe Ablauf ergibt immer dasselbe Ergebnis (23.12.2026, weil wir keine
echte Uhr haben).

    ./holen.sh
    ./bauen.sh
    ~/huawei-lite-engine/bau32/lite-emu ../lite/entry/build/default/intermediates/loader_out_lite/default/js/MainAbility --bc --skript skripte/rundgang.txt

`holen.sh` legt die Quellen (feste Stände, ~180 MB) nach `~/huawei-lite-engine/`, `bauen.sh` baut 32 Bit wie die Uhr
(`BITS=64` geht auch). Das Bündel entsteht mit `../build-all.sh`. Rückgabewert 1 = ein `pruefe` ist gescheitert,
10 = JS-Heap voll.

Schalter: `--schirm 466x466` `--rund|--eckig` (Fit: `408x480`, schmal `280x456`) · `--bc` lädt die Snapshots wie die Uhr
(ohne: `.js`) · `--heap 256` JS-Heap in KB · `--daten ordner` = `internal://app` (bleibt liegen, löschen = frische App) ·
`--sprache de-DE` · `--modell "GT 6"` · `--ohne-accel` · `--bildtakt 16` · `--zeit <unix-s>` · `--laut` Engine-Meldungen.

| Befehl | |
|---|---|
| `warte ms` | Zeit vergehen lassen |
| `krone n [einheiten=20] [abfragen=3] [pause]` | n Rasten, Vorzeichen = Drehsinn, durch den echten Verteiler der Bibliothek |
| `tipp x y`, `halte x y ms`, `zieh x1 y1 x2 y2 ms`, `wisch hoch\|runter\|links\|rechts [ms]` | Finger |
| `bild datei.png` | Bildschirmfoto (rund: außerhalb des Glases grau) |
| `beobachte` / `beobachte aus` | jede Bildänderung mit Zeit und Laufrichtung des Inhalts melden |
| `js ausdruck` | auswerten; `vm` = laufende Seite, `getApp().data.R` = Recorder |
| `pruefe ausdruck == text` | wie `js`, Abweichung = Fehler |
| `gps lat lon [genau]`, `fahrt lat lon kurs kmh s`, `pumpen hz [hub]\|aus`, `puls bpm` | Sensoren |
| `handy 207\|206\|stumm [ms]`, `vonhandy text` | Antwort der Wear Engine, Nachricht an die Uhr |
| `handy signatur B1D61D8B` | die Handy-App ist so signiert; erwartet die Uhr eine andere, gibt es 206 |
| `verdeckt`, `sichtbar`, `fokus`, `heap` | App in den Hintergrund/zurück, Kronenfokus, Speicher |

## Was stimmt und was nicht

Original: Zeichnen, Layout, Seitenwechsel, `setTimeout`, Berührungs- und Kronenverteilung, `@system.router/app`,
`@system.file` (samt 4096-Byte-Grenze beim Lesen). Nachgebaut (`src/module.cpp`): device, sensor, geolocation, vibrator,
brightness, wearengine (Dienst 401, die SDK-Datei darüber ist die echte).

Nicht wie die Uhr:
- **Rechenzeit:** Code kostet 0 ms. Gemessene Wartezeiten sind Animationen und Zeitgeber, nicht die Trägheit der CPU.
- **Krone:** Welches Vorzeichen welche Drehrichtung der Hand ist und wie viele Einheiten eine Raste hat, steht nicht im
  offenen Quelltext (es kommt aus dem Treiber der Uhr). Sicher ist nur, wohin Systemkomponenten beim selben Vorzeichen laufen.
- **Stand der Engine:** OpenHarmony vom Oktober 2026, die Firmware einer Uhr ist älter und angepasst. Schrift: Source Han Sans.
- **Heap:** wie viel JS-Heap die Uhren geben, ist unbekannt; 48 KB (Vorgabe der offenen Engine) reichen für keine unserer Fassungen.
- Wear Engine, GPS und Sensoren liefern, was das Skript sagt; Display aus, Handgelenk senken und das Beenden durch das System fehlen.
