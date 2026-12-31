# Rohdaten-Pakete: eine Datei je Aufnahme statt Tausender

**Warum (22.12.2026):** Uhren und Handys schicken eine Aufnahme in kleinen Blöcken, der Server legt jeden Block als eigene Datei
ab. Das waren 5,5 Mio. Dateien (39 % davon enthielten nur eine Uhrzeit, ~7 Byte). Eine ext4-Platte hat eine feste Höchstzahl an
Dateien — der Ersatzserver wäre am ~10.01.2027 voll gewesen, bei 43 GB freiem Platz. Backups und Abgleich gehen jede Datei durch.

**Was:** Ist eine Aufnahme seit 7 Tagen fertig und unverändert, wandern ihre Blöcke (`gps/ accel/ gyro/ mag/ hr/`) Byte für Byte in
`data/<uuid>/roh.zip`. `meta.json`, `original.*` und alles Übrige bleiben einzelne Dateien. Am Upload ändert sich nichts.

- **Format:** gewöhnliches ZIP, Einträge heißen wie die Dateien (`accel/17.bin`, `accel/17.t0`), mit CRC32 je Eintrag und der
  ursprünglichen Änderungszeit (Feld „UT“). `unzip roh.zip` im Ordner stellt den alten Zustand her.
- **Lesen:** `storage.session_dir()` liefert einen `RohPfad` (`server/app/rohpfad.py`). Er verhält sich wie ein `Path`, sieht aber
  auch ins Paket: `session_dir(u) / "accel"`, `.glob("*.bin")`, `.read_bytes()`, `.stat().st_size`, `.exists()` gehen wie immer.
  Wer Rohdaten liest, geht **immer über `storage.session_dir`** und nutzt die Methoden des Pfads, nie `open(str(p))`, `os.listdir`,
  `glob.glob` oder `np.load(p)` — die sehen das Paket nicht.
- **Schreiben:** immer als einzelne Datei. Liegt ein Block einzeln UND im Paket, gilt die einzelne Datei (nachgereichte oder
  korrigierte Blöcke). Der nächste Packlauf nimmt sie auf.
- **Löschen einer Aufnahme** (`shutil.rmtree`) nimmt das Paket mit.

## Ablauf je Aufnahme (`server/app/rohpaket.py`, `scripts/rohdaten-packen.py`)

1. `roh.zip.neu` schreiben, auf die Platte zwingen (fsync).
2. Neu öffnen und **jeden Block Byte für Byte** mit der Datei vergleichen; Zahl und Namen müssen übereinstimmen.
3. Alle Leser (GPS, Beschleunigung, Drehrate, Magnetfeld, Zeitachsen, Blocklängen) einmal aus den Dateien und einmal nur aus dem
   Paket ausführen — beides muss gleich sein. Die Auswertung bekommt damit dieselben Eingaben.
4. Umbenennen in `roh.zip`. Erst dann die einzelnen Dateien löschen, jede nur, wenn sie seit Schritt 1 unverändert ist.

Scheitert irgendetwas, bleibt die Aufnahme, wie sie war, und der Lauf meldet sie.

**Ersatzserver:** löscht beim täglichen Vollvergleich einzelne Blöcke nur, wenn sein eigenes `roh.zip` denselben Inhalt (Größe und
CRC32) enthält; solche Löschungen zählen nicht für den Löschschutz.

**Zurück:** `scripts/rohdaten-packen.py --entpacken <id>` (oder alle). Die Sicherung von vor dem ersten Lauf
(`manuell-20261222-vor-paketen`) ist seit dem 31.12.2026 mit Jans OK gelöscht. Vorher verglichen: alle 5,5 Mio. Dateien der
Aufnahmen stimmen mit den Paketen überein.
