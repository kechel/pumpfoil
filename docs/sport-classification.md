# Sessions klassifizieren: „nicht Pumpfoil" — Design

Wunsch Jan (2026-07-27): Sessions als „nicht Pumpfoil" markieren können — eigene **und fremde**. Der
Besitzer kann **Einspruch** einlegen, Einsprüche landen bei Jan im Admin-Bereich zur endgültigen
Entscheidung. Markierte Sessions zählen nicht mehr für Community-Rekorde/Stats, bis Jan ggf. „doch
Pumpfoil" festlegt. Eigene Sessions darf man selbst kategorisieren, fremde nur melden („not pumpfoil,
please classify").

## Zwei Achsen, nicht eine

Jans erste Liste („false data, wakethief, paddle-up, wingfoil, foildrive …") mischt zwei Dinge, die
sich unterschiedlich verhalten müssen:

| Achse | Werte | Bedeutung | Wirkung |
|---|---|---|---|
| **`sport`** | `pumpfoil` (Default), `wingfoil`, `kitefoil`, `parawing`, `surf_downwind`, `surf_wave`, `sup_paddle`, `wakethief`, `towed`, `efoil`, `foildrive`, `other` | **echte Daten einer anderen Sportart** | raus aus den Pumpfoil-Rekorden, aber **eigene Rekorde/Stats/Spots je Sportart** möglich (Jans Wunsch: „stats und rekorde fuer die anderen kategorien anzeigbar machen", „spots dann auch je nach kategorie") |

**Parawing: viele Namen, EINE Kategorie** (13.09.2026). Ein Tuchfluegel ohne Gestaenge, an
KURZEN Leinen geflogen (naeher am Kite als am Wing), mit dem angeschoben wird und der danach
weggepackt wird — ab da ist es reines, ungetriebenes Foilen. Die Szene nennt dasselbe Geraet
*parawing, pocketwing, lowkite, para-tow kite, D-wing* (Foiling Magazine, „New Sensation:
Exploring the Birth of the Parawing"). Mehrere Kategorien fuer eine Sache haetten die Auswertung
zersplittert, ohne etwas zu unterscheiden — daher der eine Wert `parawing`.

Bei der Wahl des Labels sind zwei Dinge zu beachten, die 13.09.2026 recherchiert wurden:
- **„Lowkite" ist Gongs eigener Produktname** (gong-galaxy.com/collections/lowkite), kein
  neutrales Wort. Es steht im Label, weil viele ihr Geraet so nennen — aber nicht an erster Stelle.
- **Gong hat im Maerz 2025 eine EU-Wortmarke auf „Parawing" angemeldet**, obwohl sie ihre eigenen
  Schirme Lowkites nennen; die Anmeldung laeuft beim EUIPO und wird als Griff nach einem
  generischen Begriff kritisiert. Falls sie durchgeht, ist das Label neu zu bewerten.
- **„Pocketwing"** geht auf Sam Reynolds zurueck, einen der Vorlaeufer, und ist markenfrei.
  Deshalb steht es zuerst: „Parawing (Pocketwing / Lowkite)".

Historie: Vorlaeufer waren Sam Reynolds' Pocket Wing und Cynbads Modellraketen-Fallschirm-
Downwinder; breit wurde es im Sommer 2024 mit Greg Drexlers Maliko Parawing.

**Fremde Wellenkraft: drei Kategorien statt einer** (05.08.2026). Bis dahin gab es das Sammelbecken
`wake` („Wake / Boot"). Beim Pumpen sind das aber verschiedene Dinge, und genau die Unterscheidung
ist für die Vergleichbarkeit wichtig:

| Kategorie | Was | Eigenleistung |
|---|---|---|
| `wakethief` | Die Welle eines **fremden** Boots mitnehmen — Fähre, Motorboot, Sportboot. Man pumpt selbst raus, schließt an und pumpt zwischen den Wellen. | teilweise |
| `towed` | Am **Seil** hinter einem Boot geschleppt. | keine |
| `surf_wave` | **Ozeanwelle** am Strand, wie beim Surfen. | teilweise (Welle trägt) |

Auslöser war ein Nutzer, dessen Session die Fremdkraft-Prüfung aussortierte — er hatte die Welle
eines Ausflugsschiffs mitgenommen und **wollte den Lauf selbst nicht in der Pumpfoil-Wertung**
haben („feel bad to share it in pumpfoiling because then the comparison is not correct"), aber
teilen können. Genau dafür sind die Kategorien da: die Läufe zählen in ihrer eigenen Kategorie und
bleiben aus den Pumpfoil-Rekorden heraus.

`wake` ist damit **nicht mehr auswählbar**, behält aber sein Label („alte Kategorie"), damit
Altbestände beschriftet bleiben; Umsortieren ist eine Einzelfall-Entscheidung. Die Liste steht an
vier Orten synchron: `server/app/api/sessions.py` (`SPORTS`), `web/src/lib/sportClass.ts`,
`android/…/SportClass.kt`, `watch-apple/Sources-iOS/SportClass.swift`. **Neu dabei:** alle drei
Plattformen bilden den Label-Key dynamisch (`cls.sport.<wert>`) und fallen für UNBEKANNTE Werte
jetzt auf „andere Sportart" zurück, statt einen rohen Key anzuzeigen — der Server darf damit
Kategorien ergänzen, bevor die Apps ihr Update haben.
| **`data_quality`** | `ok` (Default), `false_data`, `duplicate`, `test` | **Müll oder Dopplung** | zählt NIRGENDS — auch nicht in einer anderen Kategorie, auch nicht für Spots |

**`betreiber` (02.12.2026):** „eigene Messung des Betreibers" — per REST nur mit Kennzahlen
angelegt (`POST /api/fed/rest/v1/fahrer/{id}/messungen`, `server/app/federation/rest_messung.py`), ohne Rohdaten und ohne
unsere Auswertung. Zählt wie die anderen Nicht-`ok`-Werte nirgends (auch nicht im Netz), steht aber beim Fahrer in der
normalen Liste und auf der Foiler-Seite (Etikett `cls.dq.betreiber`). Nicht in `DATA_QUALITY`: weder setzbar noch
wegnehmbar (409 `eigene_messung`); `auswertung_fest` schützt die Kennzahlen vor Neuauswertungen.

Warum die Trennung wichtig ist: eine Wingfoil-Session ist **gültige Messung** einer anderen Sportart
und darf eine Wingfoil-Bestzeit begründen. Eine Session mit GPS-Sprüngen (Doppler-Artefakte, s.
[[gps-only-doppler-fix]]) ist kaputt und darf gar nichts begründen. Mit einer einzigen Enum-Spalte
würde man beides gleich behandeln und käme später nicht mehr auseinander.

`wakethief` (Wellenreiten am Boot) ist in der Praxis eine Unterform von `wake` — als eigener Wert
brauchbar, wenn es die Community so benennt; technisch dasselbe Verhalten.
Motorisiert bewusst **zwei** Werte: `efoil` (Motor im Board) und `foildrive` (Propeller am Mast,
Jans Ergänzung) — für den Detektor sind das verschiedene Signaturen.

## Was NICHT angefasst werden darf

- **`Session.is_pumpfoil` gehört dem Detektor.** Die Analyse schreibt es, und **jede Reanalyse
  überschreibt es**. Menschliche Urteile gehören in eigene Spalten, sonst löscht der nächste
  Detektor-Lauf still Jans Admin-Entscheidung. (Gilt auch für `detection`, `num_runs` usw.)
- **`Session.flagged` ist die Moderation für unangemessene Inhalte** (Admin, blendet aus der
  Community aus). Die neue Klassifikation ist eine dritte Achse; verschmelzen würde „falsche
  Sportart" und „unangemessen" unentscheidbar machen.
  **Seit 24.12.2026 (Jan) setzt nur noch der Admin `flagged`:** der Fahrer-Knopf „Melden" ist weg bzw. macht in aelteren Apps
  genau dasselbe wie „sieht nicht nach Pumpfoil aus" (Umleitung in `community.toggle_vote`, `sozial_netz.unangemessen_umschalten`).
  Anlass: jede Meldung musste von Hand freigegeben werden, ohne dass je etwas Anstoessiges dabei war.

Gut: Community und Rekorde werden **live** gefiltert (`api/community.py:_community()`), der Ausschluss
wirkt also sofort ohne Neuberechnung. Nur `record_snapshot.py` (täglicher Snapshot für die
Push-Meldungen) hat Historie, die rückblickend falsch bleibt — beim Umsetzen entscheiden, ob alte
Snapshots korrigiert werden.

## Entschiedenes Verhalten (Jan, 2026-07-27)

1. **EINE Meldung genügt** (geändert 2026-07-27, Jan: „mach mal das bereits eine meldung 'nicht
   pumpfoil' ausreicht zum melden, ausblenden und im admin-bereich mir anzeigen, wenn dann jemand
   stoert sperren wir dem die funktion"). `FLAGS_TO_HIDE = 1`.
   Der Griefing-Schutz ist damit nicht weg, sondern **verlagert**: jede Meldung ist im Admin-Bereich
   MIT Melder und Gesamtzahl seiner Meldungen sichtbar (`GET /api/admin/session-flags`), und wer
   stört, verliert die Funktion (`User.flag_blocked`, `POST /api/admin/users/{id}/flag-block`).
   Das ist die bessere Reihenfolge: es hilft dem Normalfall (eine ehrliche Meldung wirkt sofort) und
   bestraft nur den Ausnahmefall. Gesperrte Melder bekommen 403 mit klarer Meldung, nicht stilles
   Ignorieren. Bestehende Meldungen bleiben beim Sperren stehen — sie können berechtigt gewesen sein.
   (Vorher galt: erst zwei unabhängige Melder.)
2. **Eigene Zahlen bleiben.** Die Session verschwindet aus der Community, bleibt aber in der eigenen
   Historie und den persönlichen Zahlen.
3. **Spots je Kategorie.** Eine Wingfoil-Session darf keinen „Pumpfoil-Spot" erzeugen; Spots und
   Spot-Rekorde bekommen die Sportart-Dimension.

## Ton: eine Bitte, kein Vorwurf (Jan, 2026-07-27)

„es sollte ‚freundlich' formuliert sein, sowas wie ‚ich glaube das ist nicht pumpfoil, bitte richtig
klassifizieren', und die klassifizierung ueberlassen wir dann dem ersteller der session selber."

Daraus folgt mehr als eine Textfrage: **eine Fremdmeldung setzt keine Kategorie.** Sie sagt nur „das
sieht nicht nach Pumpfoil aus" und bittet den Ersteller, es richtig zuzuordnen. Nur **Besitzer** und
**Admin** dürfen die Kategorie setzen — beide gleichberechtigt.

**Solange nicht zugeordnet ist, erscheint die Session in KEINER Kategorie** (Jan). Also nicht nur raus
aus den Pumpfoil-Rekorden, sondern auch nicht in Wingfoil-, Foildrive- oder sonstigen Auswertungen —
sie ist schlicht unklassifiziert. Das ist die richtige Voreinstellung: sie belohnt keine Seite und
schafft einen sanften Anreiz, die Frage zu beantworten. In der eigenen Historie bleibt sie sichtbar.

### Textentwürfe (DE/EN, noch nicht in i18n eingetragen)

**Knopf an fremden Sessions:** „Sieht nicht nach Pumpfoil aus" / „Doesn't look like pumpfoil"
(nicht „melden" — das klingt nach Anzeige).

**Bestätigungsdialog beim Melden:**
> Du glaubst, das ist keine Pumpfoil-Session? Dann bekommt <Name> eine freundliche Bitte, sie richtig
> zuzuordnen — zum Beispiel als Wingfoil oder Foildrive. Du bleibst dabei anonym, und niemandem wird
> etwas vorgeworfen: es geht nur darum, dass die Rekorde vergleichbar bleiben.

> You think this isn't a pumpfoil session? <Name> will get a friendly request to classify it properly
> — as wingfoil or foildrive, for example. You stay anonymous, and nobody is being accused of
> anything: it's only about keeping the records comparable.

**Was der Besitzer sieht (Benachrichtigung + Badge an der Session):**
> Ein anderer Foiler glaubt, dass diese Session kein Pumpfoiling ist. Magst du sie kurz richtig
> zuordnen? Bis dahin erscheint sie in keiner Auswertung. Wenn es doch Pumpfoiling war, sag es uns —
> dann schaut jemand von uns drauf.

> Another foiler thinks this session isn't pumpfoiling. Could you classify it? Until then it won't
> appear in any of the stats. If it really was pumpfoiling, just tell us and we'll take a look.

**Nach der Zuordnung durch den Besitzer:** kein weiterer Schritt, keine Bestätigung durch den Melder —
die Sache ist erledigt. Nur bei **Widerspruch** („war doch Pumpfoiling") geht es in Jans Warteschlange.

## Zustände

| Zustand | wie man hinkommt | zählt für |
|---|---|---|
| `classified` (Default `pumpfoil`) | Analyse, niemand widerspricht | seine Kategorie |
| `needs_classification` | **2 unabhängige Melder** — oder der Besitzer markiert selbst ohne Kategorie | **nichts** (keine Kategorie, keine Spots, keine Rekorde) |
| `classified` durch Besitzer/Admin | Besitzer oder Admin wählt `sport`/`data_quality` | seine Kategorie (bzw. nichts bei `data_quality != ok`) |
| `appealed` | Besitzer widerspricht („war doch Pumpfoiling") | nichts, bis Jan entscheidet |
| `admin_locked` | Jans „doch Pumpfoil" | Pumpfoil — weitere Meldungen wirken nicht mehr |

Eine **einzelne** Meldung ändert nichts außer einem Eintrag in Jans Warteschlange (Griefing-Schutz,
s. oben).

## Pflichten gegenüber dem Betroffenen

- **KEIN Push beim Melden** (Jan, 2026-07-27: „eigentlich braucht es garkeinen push bei sowas finde
  ich, der hinweis reicht"). Stattdessen der Hinweis auf der Startseite + das Badge an der Karte —
  beide bleiben stehen, bis zugeordnet ist, verschwinden also nicht wie eine Benachrichtigung.
  Inhaltlich ist das auch angenehmer: ein Push kommt unaufgefordert und klingt nach Vorwurf.
  Ein Push bleibt nur bei der **Admin-Entscheidung** nach einem Widerspruch — dort verschwindet der
  Hinweis ja, und ohne Push erfährt der Nutzer das Ergebnis seines Widerspruchs nie.
- **Badge an der Session** + Einspruchsknopf mit Freitext.
- **Der Melder bleibt für den Besitzer unsichtbar**, nur der Admin sieht ihn. Sonst entstehen
  Privatfehden aus einer Klassifikationsfrage.
- Nach Jans Entscheidung: Besitzer benachrichtigen (bestätigt / „doch Pumpfoil").
- Sprache neutral halten: es ist eine **Zuordnung**, kein Vorwurf. Kein „Betrüger"-Vokabular in der UI.

## Datenmodell (Skizze)

```
session_flags        id, session_id, user_id, sport|null, data_quality|null, note,
                     created_at, unique(session_id, user_id)      # 1 Meldung je Nutzer
Session  + sport               VARCHAR default 'pumpfoil'   # WIRKSAMER Wert (Mensch)
         + data_quality        VARCHAR default 'ok'
         + sport_source        'default'|'owner'|'community'|'admin'
         + appeal_text, appeal_at
         + admin_locked        BOOLEAN   # „doch Pumpfoil": weitere Meldungen wirken nicht mehr
```

- `admin_locked` ist wichtig: ohne die Sperre würden nach Jans „doch Pumpfoil" zwei neue Melder die
  Session erneut aus den Rekorden werfen.
- Abgeleitetes Feld (oder Index-Bedingung) für „zählt für Pumpfoil-Rekorde", damit die Query einfach
  bleibt: `sport = 'pumpfoil' AND data_quality = 'ok' AND is_pumpfoil AND …`.

## Kleinkram, der später weh tut

- **Zusammengeführte Sessions** (`merge.py` prüft `is_pumpfoil`) — Klassifikation muss mitwandern.
- **Übertragene Sessions** ([[session-transfer]]): Einspruch darf der **aktuelle** Besitzer.
- **Konto-Löschung**: Flags müssen mit weg (Löschung ist absolut, [[dsgvo-deletion-absolute]]).
- **Rate-Limit** gegen Melde-Spam; **blockierte Nutzer** ([[direct-messages]] `UserBlock`) sollen sich
  nicht gegenseitig melden können.
- **Kategorien in 15 Sprachen** — die Enum-Keys bleiben englisch, die Labels werden übersetzt.
- **Teil-Sessions**: erst Wingfoil, dann gepumpt. Session-Ebene reicht vorerst; falls es real vorkommt,
  ist die Erweiterung eine Klassifikation je **Lauf**, nicht je Session.
- **Detektor-Nutzen:** genau diese Labels fehlen uns bisher als **Negativbeispiele**
  ([[detector-negative-examples]]) — sie gehören in die Label-Ablage, nicht nur in die DB.
  Eine Meldung darf aber **keine Reanalyse** auslösen.

## Stufe 1b — die Maschine als vierte Quelle (`sport_source = "auto"`, 2026-08-01)

Jans Wunsch: „direkt beim Import generell eine Art Auto-Erkennung der Sportart mit einführen … und
wenn es unsicher ist, dann halt nicht klassifizieren, sondern nur ‚nicht Pumpfoil' zuordnen."

Umgesetzt in `server/app/analysis/sportauto.py`, aufgerufen am Ende von `run_analysis` — **nur bei
`final=True` und nur, solange `sport_source == "default"`**. Die Maschine ist die **schwächste**
Quelle: sie urteilt nie über einen Menschen, und der Besitzer überstimmt sie **ohne Admin-Umweg**
(die 409-Sperre in `set_classification` greift jetzt nur noch, wenn es echte Meldungen gibt —
vorher hätte ein Maschinen-Irrtum den Nutzer in Jans Warteschlange geschickt).

Drei Ausgänge: **Pumpfoil** (nichts passiert) · **`efoil`** (einzige Klasse, die die Maschine
behauptet — die Signatur ist eindeutig belegt) · **unklassifiziert** (`needs_classification`,
erscheint in keiner Auswertung, bis der Besitzer zuordnet). Die Begründung samt Messwerten steht in
`Session.sport_auto_json` und geht als `sport_auto` an Besitzer und Admin.

**Grundlage der Grenzwerte:** die 32 menschlich beurteilten Sessions gegen eine Kontrollgruppe
unbeurteilter Sessions **derselben Nutzer** (wer seine Wing-Session markiert hat, dessen Rest ist
glaubwürdig Pumpfoil). Zwei Gruppen mussten heraus, beide eigene Befunde: **Fahrer A** (die (Fall 2026-08-01-k)
Kontrolle war mit genau dem verseucht, wonach gesucht wird) und **41 iOS-Simulator-Sessions** im
Raum Cupertino. Ergebnis: **17 von 28** belegten Nicht-Pumpfoil-Sessions erkannt bei **1 Fehlalarm
unter 526** (0,19 %); die 4 bestätigten Pumpfoil-Sessions bleiben unberührt. Die schärfere Variante
(Dauer allein ab 300 s) hätte 93 % erkannt, aber 2,1 % Fehlalarm — bewusst verworfen: eine falsch
markierte echte Rekordfahrt ärgert mehr, als eine übersehene Wing-Session schadet.

Trockenlauf über den Bestand: **39 von 827** unbeurteilten Sessions (4,7 %) würden markiert,
davon 30 bei Fahrer A. Alle Zahlen und ihre Herkunft stehen im Modul-Kopf von `sportauto.py`. (Fall 2026-08-01-l)

**Offen:** der Hinweistext in PWA und Apps (Schlüssel `auto.motor` / `auto.unklar`) und die
rückwirkende Anwendung auf die 39 Sessions — beides wartet auf Jans Freigabe.

## Stufe 1c — die Datei als fünfte Quelle (2026-09-05)

Ausloeser: eine Session stand als Pumpfoil da, war aber Segeln. In der Datei stand es die ganze
Zeit — `session.sport = sailing`. Gelesen wurde sie nicht: `fitimport.parse_fit_bytes` kannte nur
eine eigenstaendige `sport`-Nachricht, und **Suunto schreibt die Sportart ausschliesslich in die
`session`-Nachricht**. Behoben.

Seitdem gilt beim Datei-Import (`sessions.import_parsed_session`) eine Dreiteilung:

| Was die Datei sagt | Was passiert |
|---|---|
| Laufen, Radfahren, Wandern, Fussball, Skifahren, Schwimmen, Rudern, Paddeln … (`KEIN_FOILEN`) | `sport_class = other`. Kann kein Foilen sein. |
| `surfing`, `open_water`, `generic` | **unveraendert** — genau das schreibt unsere EIGENE Garmin-App in ihre Dateien |
| SUP, Kitesurfen, Segeln, Windsurfen, Wakeboard, Wasserski (`UNKLAR_WASSER`) | `needs_classification` — der Besitzer wird gefragt |

**Warum `surfing` nicht mitzaehlt, ist gemessen und nicht geraten.** Die 184 Importe mit
`surfing` sehen aus wie unsere eigene Flotte: 7,7 Laeufe, laengster 57 s, max 16,0 km/h gegen
8,1 / 93 s / 18,9 km/h bei den App-Aufnahmen. Bei `open_water` haben 83 von 101 gezaehlte Pumps.
Wer dort nachfragt, nervt die halbe Community wegen nichts.

**Und Dauer taugt NICHT als Kriterium** (Jan, 05.09.): „es gibt durchaus Pumpfoiler, die 1–2
Stunden pumpen koennen“. Ein erster Entwurf wollte lange, ununterbrochene Fahrten aussortieren —
die Daten widerlegen ihn: die laengsten Laeufe unserer eigenen Aufnahmen tragen echte
Pumpsignaturen (2161 Pumps bei 1,75 Hz ueber 20 Minuten). Verworfen.

**Der Text auf der Session-Seite ist ein eigener** (`cls.fileAsk`). Ohne ihn haette der Besitzer
den Text fuer GEMELDETE Sessions gelesen („ein anderer Foiler glaubt …“), obwohl niemand etwas
gemeldet hat — und der Widerspruchsweg zum Admin ist fuer diesen Fall abgeschaltet: hier waehlt
man einfach die richtige Sportart.

Einmal-Korrektur des Bestands: `scripts/import-sportart-korrigieren.py` (Trockenlauf per
Vorgabe). Gelaufen am 05.09.2026: 130 umgestuft, 242 Sportarten nachgetragen, 42 zur Klaerung
vorgelegt.

## Gemischte Ranglisten (08.11.2026)

Anlass: Diskussion Pumpfoil gegen Foil Scoot im Community-Chat (07./08.11.2026). Ein Scooter-Fahrer wollte nicht in
eine Sonderwertung, andere wollen „nur freies Pumpfoilen" sehen. Jans Entscheidung: getrennte Listen bleiben, dazu eine
**gemischte Ansicht „Pumpfoil + Foil Scoot"**, in der jede Zeile ein Abzeichen ihrer Sportart traegt.

- Schluessel `pumpfoil+foil_scoot` (`server/app/sportmix.py`). Er geht ueberall durch, wo eine Sportart steht;
  `community._community` filtert auf alle Teile (Pumpfoil samt NULL-Altbestand). Unkodiert wird „+" in der Adresse
  zum Leerzeichen — beides gilt. Rechnung generisch fuer jede Kombination, angeboten nur die Paare in `MIXE`.
- Abzeichen (`sportarten` je Zeile) NUR in gemischten Ansichten: beste Session -> deren Sportart, Summen -> alle
  gefahrenen. Teams (Team-Vergleich, Team-Wertung im Event) tragen die Sportarten ihrer gezaehlten Fahrer.
- `GET /api/community/sports?mix=1` haengt die Mischung an, wenn beide Sportarten Laeufe haben — ohne `mix` nichts
  Neues (aeltere Apps kennen den Schluessel nicht).
- Events: gibt es dieselbe Bestenliste (Kennzahl + Filter) fuer Pumpfoil UND Foil Scoot, kommt die gemischte direkt
  dahinter dazu (`teams.event_tafeln_mit_mix`, nicht gespeichert, wird mit eingefroren). Summen bleiben bei der ersten
  echten Bestenliste. Ausgeliefert nur mit `?mix=1` (Web); ohne bleibt die Antwort fuer die Apps wie
  vorher. Der Event-Editor uebernimmt sie nicht als eigene Tafel.
- Profil: `rangliste_sport` ("" = Pumpfoil, Sportart oder Mischung) — Standard der Community-Auswahl, des
  Team-Vergleichs und Vorauswahl in Events. Web: Einstellungen › Sportarten. Native Apps: noch nicht.

## Vorgeschlagene Reihenfolge

- **Stufe 1 (Kern):** Spalten + `session_flags`, Melden (fremd: nur die freundliche Bitte, KEINE
  Kategorie · Besitzer und Admin: Kategorie setzen), 2-Melder-Regel, Zustand
  `needs_classification` = erscheint in KEINER Kategorie, Widerspruch, Admin-Warteschlange mit
  Entscheidung + `admin_locked`, Benachrichtigungen, Badge, freundliche Texte in 15 Sprachen.
- **Stufe 2 (Ausbau):** Rekorde/Stats **je Sportart** in der Community, Spots je Sportart, Labels in
  die Detektor-Ablage, Korrektur alter Rekord-Snapshots.

Stufe 1 ist für sich nützlich; Stufe 2 ist der Teil, der aus dem Ausschluss ein Feature macht.
