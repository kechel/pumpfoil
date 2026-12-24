# server/media/promo/ — oeffentliche Werbe-Grafiken

Was hier liegt, ist unter **`https://pumpfoil.org/promo/<datei>`** ohne Login erreichbar
(Route `promo_datei` in `server/app/main.py`). Gedacht zum Verlinken in Foren und Chats —
nirgends auf der Seite verlinkt, wie die Play-Belege unter `/demo/` auch.

**Dieser Ordner ist die Ausnahme in `server/media/`.** Alles andere dort ist Nutzerinhalt und
gehoert nicht ins Repo; diese paar Dateien schon, damit ein `git pull` auf der VM reicht —
`MEDIA_DIR` zeigt dort auf `server/media/`.

**Nur Standbilder** (`.png`, `.jpg`, `.webp`, `.svg`). Was hier landet, steht fuer immer in
der Git-Historie: ein Werbevideo gehoert deshalb von Hand auf die VM, nicht hier hinein.

**Die Endcards kommen aus `brand/master/`** und liegen als Original in `brand/social/`.
Wer sie dort neu erzeugt, muss sie hierher kopieren — es sind bewusst Kopien und keine
Symlinks: die Route loest den Pfad auf und weist alles ab, was aus dem Ordner hinauszeigt.

    cp brand/social/shorts-endcard-{dark,light}-1080x1920.png server/media/promo/

Die Adresse liefert `Cache-Control: max-age=86400` — eine ersetzte Datei ist also nach
spaetestens einem Tag ueberall neu, nicht erst nach den 90 Tagen des `/media`-Mounts.

## Was hier liegt

| Datei | Groesse | wofuer |
|---|---|---|
| `shorts-endcard-dark-1080x1920.png` | 1080 × 1920 | volle Aufloesung, Shorts-Format |
| `shorts-endcard-light-1080x1920.png` | 1080 × 1920 | dieselbe, helle Fassung |
| `shorts-endcard-dark-400x711.png` | 400 × 711 | fuers Forum: laedt sofort, passt in einen Beitrag |
| `shorts-endcard-light-400x711.png` | 400 × 711 | dieselbe, helle Fassung |

Die kleinen Fassungen sind aus den grossen herunterskaliert (Lanczos, `optimize=True`), also
rund 110 KB statt 375 KB bei gleichem Seitenverhaeltnis. Wer eine andere Breite braucht: aus der
1080er Fassung neu rechnen, nicht aus der 400er — zweimal skalieren kostet sichtbar Schaerfe.

### Kampagne „Performance board 2027“ (24.12.2026)

16 Motive in drei Groessen, im Admin-Bereich (Promo-Links) ein eigener Abschnitt — alles mit dem Anfang `performance-2027-` landet dort:

- `performance-2027-<nr>-<motiv>.png` — eng zugeschnitten, zum Verlinken in Foren und Chats
- `performance-2027-<nr>-<motiv>-300.png` — 300 px breit mit Schattenrand, fuer Forumsbeitraege (Lanczos aus der zugeschnittenen)
- `performance-2027-<nr>-<motiv>-1080x1920.png` — volle Shorts-Flaeche, transparent

Nummern wie in der Quelle: 01 bis 12 = Reihenfolge im Short, 14 und 15 = die Regeln (Kategorien, Fristen); der Countdown (13)
liegt nur im privaten Repo (Jan 24.12.). Es sind Kopien, die Quelle (mit
Bauskript) liegt im privaten Repo; wird dort neu gebaut, hierher neu kopieren.

**Nicht umbenennen oder loeschen:** Die `-300.png`-Fassungen von 02, 06, 10, 14 und 15 sind seit 24.12.2026 in einem Forumsbeitrag
eingebunden.
