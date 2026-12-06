# Accel je Lauf und Sensor-Pausen — Regression (06.12.2026)

Änderung mit Jans OK vom 06.12.2026: Uhren, die die volle Rate liefern, den Beschleunigungssensor aber minutenlang
pausieren (Anlass: eine Wear-OS-Uhr, 25–26 Hz je Block, Schnitt ~5 Hz), bekommen eine Zeitachse mit Lücken statt einer
verschmierten, und die Beschleunigung wird **je Lauf** statt je Session benutzt. Technik: `docs/DATA-PIPELINE.md` §9.3
(Achse) und §6.1a (je Lauf). Alles hier wurde **nur gerechnet** (`analysis/schatten.rechnen`: eigene Verbindung, äußere
Transaktion zurückgerollt) — in der Produktion ist nichts neu ausgewertet.

## Verfahren

- Alter Stand = Code vor der Änderung (git-worktree von `b527494b9`), neuer Stand = Arbeitskopie; beide mit der
  vollen `server/.env` (DETECTOR_V2/V3), dieselbe Datenbank, dieselben Rohdaten, je Session `run_analysis` im
  Nur-Rechnen-Modus. Verglichen: Erkennungsweg, Laufzahl, Lauf-Grenzen, Pumps/Gleiten je Lauf, Foil-Zeit/-Strecke,
  Höchsttempo, längste Gleitphase, Pumpfoil-Einstufung, Sportart.
- Falle beim ersten Durchgang: `data/heatmap/zellen.pkl` liegt relativ zum Code, nicht unter `DATA_DIR` — im
  worktree fehlte sie, die Revier-Prüfung der Fremdkraft fiel dort aus (eine Kontroll-Session wich ab). Mit verlinktem
  `server/data` neu gerechnet; alle Zahlen unten aus dem zweiten Durchgang.

## Betroffene Menge

Alle 4862 nicht gelöschten Sessions mit Block-Startzeiten durchsucht: **227** bekommen eine Pausen-Achse (Wear 87,
Garmin 88, ohne Gerät/Import 29, Apple 17, iOS 4, sonstige 2; Pumpfoil 215, Wingfoil 6, Foil Scoot 5, Parawing 1).
Davon hatten 201 schon eine Block-Achse (mit über die Pausen gedehnten Blöcken), 26 fielen auf die
Durchschnittsrate (`measured_rate`/`uncertain`) zurück. Bei allen anderen ist die Achse **bitgleich** (geprüft über
alle Kandidaten: keine Achse ändert sich ohne Pausen-Achse).

## Ist Zusammenschieben richtig? (Achse)

Dominante Frequenz der Blöcke vor einer Pause, die in eine Fahrt fallen (GPS-Median > 2 m/s), einmal mit der Rate
„wenn er läuft", einmal mit der alten gedehnten Rate (331 Blöcke aus 58 Sessions):

| | Blöcke | gedehnt (alt): Median | im Pumpband 0,8–2,2 Hz | Ref-Rate (neu): Median | im Pumpband |
|---|---|---|---|---|---|
| Wear | 297 | 0,44 Hz | 11 % | 1,41 Hz | 73 % |
| Garmin | 28 | 0,37 Hz | 0 % | 1,55 Hz | 75 % |
| alle | 331 | 0,43 Hz | 10 % | 1,41 Hz | 73 % |

Die Proben dieser Blöcke wurden also mit voller Rate aufgenommen — gedehnt landete die Pumpbewegung bei 0,4 Hz.
Zwei schwächere Maße (Korrelation Aktivität ↔ GPS-Tempo, Kontrast Aktivität in Fahrt / im Stand) sind über alle
Sessions gemischt und verrauscht; eindeutig sind sie bei den 26 Sessions, die vorher auf die Durchschnittsrate fielen
(Kontrast 1,14 → 2,29, 23 von 24 besser). Ein Garmin-Fall (volle 1500er-Blöcke, einer über 150 s) passte gedehnt
besser — deshalb bleiben volle Blöcke fester Größe gedehnt (`PAUSE_FEST_ANTEIL`).

## Kontrolle: 80 normale Sessions

Geschichtet: Garmin 18, ohne Gerät/Import (Suunto/Polar/Coros/Strava/FIT) 11, Apple 9, Wear 8, Garmin-FIT 5, Zepp 5,
iOS-Handy 5, Zusammenführungen 2, sonstige 1; Pumpfoil 44, Wingfoil/Kitefoil/Parawing/Windsurf/Kitesurf 11, eFoil 2,
Foil Scoot 3, SUP 2, Snowboard 2; dazu 16 Sessions mit Brett-Wahrheit (Handy am Brett + Uhr, `data/ml/v3/paare.json`).

**Ergebnis: 79 von 79 gerechneten identisch** (alle Felder, alle Läufe mit Grenzen, Pumps, Gleiten). Eine Session
liefert in beiden Ständen kein Ergebnis (`rechnen` → None: festgehalten bzw. ohne Rohdaten).

## Betroffene: alt gegen neu (224 gerechnet, 3 ohne Ergebnis)

| | alt | neu |
|---|---|---|
| Ergebnis identisch | | 105 Sessions |
| Erkennungsweg | | model→model 202, gps_only→model 12, gps_only→gps_only 7, model→gps_only 3 |
| Läufe | 2101 | 2149 (gleich 204 Sessions, mehr 17, weniger 3) |
| Läufe mit Pumps | 1907 | 1846 |
| Läufe mit Beschleunigung (≥ 80 %) / ohne | — | 1832 / 303 |
| Pumps | 185 264 | 179 515 (−3,1 %) |
| Foil-Zeit | 37,38 h | 37,50 h |
| Pumpfoil-Einstufung geändert | | 1 (jetzt Pumpfoil, Fall 2026-12-06-c) |

Je Lauf:

- **37 Läufe in 15 Sessions bekommen erstmals Pumps** (vorher gps_only): Kadenz Median 1,19 Hz (p10 1,01, p90 1,57),
  100 % im Band 0,7–2,2 Hz. Pumps nur an Stellen mit echten Messwerten (wie seit 30.09.).
- **95 Läufe in 25 Sessions verlieren ihre Pumps** (→ None, `accel_fehlt`): Abdeckung im Median 38 %, zusammen 7954
  Pumps, die vorher teils aus über Pausen gedehnten Proben gezählt wurden. Wer hier lieber teilweise Pumps sähe,
  müsste `LAUF_ACCEL_MIN` senken — dann stimmen Pumpzahl und Kadenz des Laufs nicht (nur ein Teil gezählt).
- 1809 Läufe mit Pumps vorher und nachher, 258 mit geänderter Zahl: Median +0,5 %, Kadenz 1,36 → 1,37 Hz.
- Laufzahl ändert sich in 20 Sessions; die größten bei früheren gps_only-Sessions (Session A: 8 → 27, Session B:
  8 → 14). (Fall 2026-12-06-a)
  Grund: dort kamen die Läufe bisher aus dem Handgelenk-Modell auf der **verschmierten** 5-Hz-Achse (v2 nimmt das Modell,
  sobald Accel da ist, auch wenn `detection` gps_only sagt); jetzt in den Pausen aus der GPS-Heuristik wie bei jeder
  GPS-only-Aufnahme, in den Messfenstern aus dem Modell auf der richtigen Achse. Bitte Stichprobe ansehen:
  Session A — die zusätzlichen Läufe sind 8–21 s lang, 3–4,6 m/s.
- model → gps_only (drei Wear-Sessions, Fall 2026-12-06-b): kein Lauf hat ≥ 80 % Messwerte; Pumps (150/522/616) entfallen, Läufe gleich.

## Fahrer mit der Wear-Uhr (Anlass, Fall 2026-12-06-d)

| Session | Sportart | Achse alt → neu | detection | Läufe | Läufe mit Pumps | mit/ohne Accel | Pumps | Kadenz neu |
|---|---|---|---|---|---|---|---|---|
| A | wingfoil | exact_chunks 26,07 → exact_chunks 26,27 Hz | model → model | 26 → 26 | 26 → 5 | 5/21 | 2420 → 376 | 1,40 Hz |
| B | wingfoil | measured_rate 5,05 → exact_chunks 25,58 Hz | gps_only → gps_only | 33 → 33 | 0 → 0 | 0/33 | – | – |
| C | wingfoil | measured_rate 4,27 → exact_chunks 25,49 Hz | gps_only → gps_only | 38 → 38 | 0 → 0 | 0/38 | – | – |
| D | pumpfoil | exact_chunks 15,38 → exact_chunks 25,99 Hz | model → model | 12 → 13 | 12 → 3 | 3/10 | 465 → 90 | 1,23 Hz |
| E | pumpfoil | measured_rate 5,07 → exact_chunks 25,68 Hz | gps_only → gps_only | 11 → 11 | 0 → 0 | 0/11 | – | – |

Seine zwei Zusammenführungen sind aus der alten, verschmierten Achse geschrieben (500er-Blöcke ohne
Pausen) und ändern sich nicht; sie bekämen die Lücken erst durch erneutes Zusammenführen der Teile. Bei ihm fallen die
Sensor-Pausen auffällig oft genau in die Läufe (E: Abdeckung je Lauf 0–62 %) — die Uhr misst gerade beim Fahren
nicht durchgehend.

## Reanalyse (wartet auf Jans OK)

Nur die 119 Sessions, deren Ergebnis sich ändert (Liste nur lokal: `lokal/reanalyse-accel-je-lauf.txt`). Vorher sichern, dann:

    cd server && pg_dump -t analysis_results -Fc -f /home/jan/foil-analysis-backups/analysis_results-vor-accel-je-lauf.dump "$(sed -n 's/^DATABASE_URL=//p' .env | sed 's/+psycopg//')"

    cd server && .venv/bin/python ../scripts/reanalyse-alle.py --session-datei ../lokal/reanalyse-accel-je-lauf.txt --log /home/jan/foil-analysis-backups/reanalyse-accel-je-lauf.jsonl
