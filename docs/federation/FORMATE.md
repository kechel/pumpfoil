# Formate Stufe 1 — Fassung k1 (verbindlich, 12.11.2026)

Teil der Konformitätsprüfung. Code: `server/app/federation/konform.py` (Prüfung), `kanon.py` (Serialisierung),
`reihenfolge.py` (Reihenfolge). Prüfvektoren: `docs/federation/konformitaet/vektoren-k1.json`, Werkzeug:
`scripts/federation/konform.py`. Massgeblich ist der Code samt dieser Beschreibung und `server/app/federation/rest_doku.md`.

**Grundsatz:** Senden streng, Empfangen tolerant. Ein Formatverstoß führt zu einem Fehlercode in der Prüfung
(Verwarnung), der Empfang nimmt weiterhin an, was er sicher deuten kann. Unbekannte Felder werden ignoriert, nie
abgelehnt (Erweiterbarkeit).

## Hülle
- `/fed/v1/changes` und `/fed/v1/relay` antworten mit `protokoll` (Ganzzahl, Pflicht, derzeit **8**; 5 = Empfaenger im signierten Text, 6 = Netz-Kennung statt session_uuid, 7 = Bestandslisten, 8 = Kennung an Heimat gebunden + Belege fuer alle Arten, VERTRAG.md) und `format`
  (`"k1"`). Fehlt `protokoll`: `E_PROTOKOLL_FEHLT`.
- Antworten sind signiert (`Fed-Antwort-Signatur` über Methode/Pfad/Nonce/Body, seit Protokoll 3).
- Ein Eintrag (Session, Nutzer) ist höchstens **16 KB** groß (`E_ZU_GROSS`).

## Zeit
- **Immer UTC mit `Z`**, ISO 8601: `2026-11-12T09:00:53Z`. Session-Start auf Sekunden; `signiert` in Belegen mit
  Mikrosekunden (`2026-11-12T11:59:00.123456Z`).
- Ohne Zone `E_ZEIT_OHNE_ZONE`; mit Versatz ≠ 0 (auch `+01:00`, Sommerzeit) `E_ZEIT_NICHT_UTC`; anderes Format oder
  Zahl `E_ZEIT_FORMAT`/`E_TYP`; mehr als 10 min in der Zukunft `E_ZEIT_ZUKUNFT`.
- Empfang: jede ISO-Zeit mit Zone wird verstanden (Altbestand bis 12.11.2026 kam mit Ortsversatz).

## Zahlen
- JSON-Zahlen, nie Text (`E_ZAHL_ALS_TEXT`, mit Komma `E_DEZIMALKOMMA`), nie Wahrheitswerte (`E_TYP`), endlich
  (`E_NICHT_ENDLICH` für NaN/Infinity), nicht negativ (`E_NEGATIV`).
- Einheit steht im Feldnamen: `_m` Meter, `_s` Sekunden, `_mps` Meter je Sekunde; Zählwerte (`num_runs`,
  `pump_count`, `like_count` …) sind Ganzzahlen (`E_KEINE_GANZZAHL`).
- Gleitkomma ist in k1 erlaubt (bestehende Kennzahlen wie `foiling_distance_m: 1229.6`); signiert wird es in der
  kanonischen Form von RFC 8785 (kürzeste Darstellung wie JavaScript). **Neue Felder:** Ganzzahlen in Grundeinheit.

## Texte und Namen
- UTF-8, Namen in **Unicode-NFC** (`E_NAME_NFC`), ohne Leerzeichen am Rand (`E_NAME_RAND`), ohne Steuerzeichen
  (`E_NAME_STEUERZEICHEN`), 1–80 Zeichen (`E_NAME_LAENGE`). Umlaute, Emojis erlaubt.
- Land: ISO 3166-1 alpha-2 groß (`DE`), sonst `E_LAND`. Kennungen (`session_uuid`, `nutzer`, `id`):
  `[A-Za-z0-9._:-]{1,80}` (`E_KENNUNG`).
- **Fahrer-Kennung (Protokoll 9, 04.12.2026):** jede Angabe, die einen Fahrer der Heimat bezeichnet (`nutzer` in
  session/spotnotiz/teilnahme/team_mitglied/kommentar_in/like_in/event_*, `id` in nutzer/team-Mitgliedern, Schluessel von
  nutzer/name/konto, `autor.id`, DM `von`/`an`/`eigener`, Freundschaft und Live-Spot, `betrachter` beim Foiler-Abruf,
  `/fed/v1/foiler/<kennung>`), ist die Netz-Kennung `f` + base32(AES-256(Knotengeheimnis, `pff1`+4 Nullbytes+Konto-Nr.
  als 8 Byte)) + 6 Zeichen Heimat-Teil (33 Zeichen, `kennung.fahrer`) — nie die Konto-Nummer. Empfaenger behandeln sie
  als undurchsichtige Zeichenkette. Die echte Nummer bleibt nur wie die Session-uuid in Stufe 3/4, Ausweichen/
  Weiterleitung und unter Zwillingen/Hot Swap desselben Betreibers. Uebergang: eine reine Ziffernfolge wird beim Empfang
  weiter als eigene Konto-Nr. verstanden, aber nie mehr gesendet. `nutzer.url` ist seit Protokoll 9 immer null.
  Bis 31.12.2026 tragen `nutzer` und `konto` zusaetzlich `alt` (bisherige Nummer): der Empfaenger stellt seine
  vorhandene Zeile samt Gast-Konto auf die Kennung um (`stufe1._umschluesseln`), statt eine zweite anzulegen.

## Felder
| Art | Pflicht | weitere (alle optional) |
|---|---|---|
| `session` | `session_uuid`, `nutzer`, `start`, `sport` | `ort`, `spot`, `url`, `caption`, `netzweit`, `am_brett` (true = Handy am Brett), `foil` ({marke, modell, groesse, flaeche_cm2, spannweite_cm}), `ausruestung` ({stab, mast_cm, board}, seit 02.12.2026; vorher in den Stufe-2-Details), `kommentare_aus` (true = Inhaber hat Kommentare abgeschaltet, seit 02.12.2026; der Partner schliesst den Kommentar-Kasten), `detection`, `num_runs`, `foiling_distance_m`, `foiling_time_s`, `max_speed_mps`, `best_distance_m`, `best_duration_s`, `best_speed_mps`, `best_glide_s`, `pump_count`, `pg_pump_count`, `sprint_100m_mps`, `sprint_200m_mps`, `sprint_300m_mps`, `sprint_60s_mps`, `total_distance_m`, `like_count`, `comment_count`, `quelle` (App/Plattform, die aufgenommen hat, z. B. eines REST-Anbieters; hoechstens 40 Zeichen, ohne Links — nur per REST gesetzt, 03.12.2026), `geraet` (Geraet, hoechstens 40 Zeichen, ohne Links: per REST gesetzt, sonst das Uhr-Abzeichen der Session-Seite, bei Garmin-Connect-Importen „Garmin [Geraet]“; der Empfaenger zeigt beides nur in den Session-Details als festen Satz „Aufgenommen mit … auf …“, 03.12.2026), `pumps_quelle` (nur wenn unsere Auswertung keine Pump-Zahl hat und die Plattform eigene liefert: `pump_count` ist dann die Summe ihrer Zaehlung, `pumps_quelle` ihr Name — Anzeige „laut …", fremdpumps.py, 03.12.2026), `bilder` ({`form`, `sprint_100m`, `sprint_60s`, `carves`, `mini` (Kachel-Minibild, 160 px, nur Laeufe): Adresse bei der Heimat} — Bild der Fahrtform als WebP, nur Linie ohne Karte/Koordinaten/Zeiten, bei verborgenem Ort nur die Laeufe; FEHLT bei einer Ersatzzeichnung mit gps=false (dann ist auch die Form der Spur tabu); Ebenen nur, wenn es sie gibt; der Empfaenger holt lokale Kopien wie Fotos; formbild.py, 03.12.2026), `ersatzbild` (Adresse der Ersatzzeichnung bei der Heimat, WebP; der Empfaenger holt eine verkleinerte lokale Kopie wie Fotos; seit 03.12.2026 in Stufe 1, vorher nur in den Details), `herkunft` (`app` eigene Aufnahme-App · `datei` hochgeladene Datei · `verknuepfung` verknuepftes Konto · `zusammengefuehrt` · `rest` ueber einen REST-Anbieter), `erkennung` (Version der Auswertung), `auswertung` (Fingerabdruck des Auswertungsstands, mit dem die Session gerechnet wurde, 16 Hex; zaehlt in gemeinsamen Wertungen nur, wenn er zu einer gueltigen Fassung der Serverliste gehoert — app/federation/netzprofil.py, 27.11.2026), `rangliste` (nur `false`: Fahrer ohne „Ja … weltweite Ranglisten“, der NUR diesem Knoten ausdruecklich eine Stufe gibt — Eintrag kommt mit `partner_id` nur an ihn, zaehlt dort nie in Bestenlisten, Performance oder Events; 21.11.2026) |
| `nutzer` | `id`, `name` | `land`, `avatar`, `url`, `global_aus`, `netzweit`, `supporter` (Ganzzahl), `anbieter` (Name des REST-Anbieters, ueber den der Fahrer kommt — Anzeige „ueber <Anbieter>"), `rangliste` (wie bei `session`) `alt` (nur bis 31.12.2026: bisherige Konto-Nummer zum Umschluesseln, Protokoll 9) |
| `team` | `name` | `logo`, `farbe`, `land`, `mitglieder` (je Mitglied id, primaer, seit) — seit AUFTRAG-2 nur Teams mit angenommenen Team-Bedingungen und nur Mitglieder, die an einem laufenden/anstehenden federationsweiten Event mitmachen. **Team im Netz (27.11.2026, Bedingungen Fassung 2):** zusaetzlich `netz` (true), `beschreibung` (freigegebene Fassung, ≤ 2000 Zeichen), je Mitglied `name` und `rolle` (leiter/moderator/mitglied); Mitglieder = alle aktiven, die dieser Mitgliedschaft zugestimmt haben (Text `team-netz-2`) oder „netzweit" erteilt haben, unabhaengig von Events; `id` = dieselbe Fahrer-Kennung wie `nutzer` in den Sessions; nie Testfahrer (hidden) **Beitritt ueber Knotengrenzen (27.11.2026):** `beitritt` (offen = sofort Mitglied, anfrage = die Leitung entscheidet, zu); Mitglieder, die von einem anderen Knoten beigetreten sind, tragen zusaetzlich heimat (deren Knoten) und ihre Kennung dort als id |
| `team_mitglied` (27.11.2026, teams_beitritt.py; Schluessel `tm` + sha256(`<team_heimat>|<team>|<nutzer>`)[:40]) | `team_heimat`, `team`, `nutzer` | `name`, `land`, `avatar`, `seit` (Zeitpunkt des Beitritts beim Fahrer), `netzweit` (true). Beitritt eines Fahrers zu einem Team eines ANDEREN Knotens, erklaert bei seiner Heimat mit dem Pflichttext TEAM_NETZ_TEXT; Beleg der Heimat des Fahrers (art `team_mitglied`). Reist an direkte Partner und ueber das Relay; wirksam nur bei der Heimat des Teams (Schatten-Konto + TeamMitglied, Anfrage oder sofort je nach `beitritt`). Austritt = `loeschung_team_mitglied` mit Beleg. Nicht `heimat`: das Feld traegt im Beleg die Heimat des Unterzeichners |
| `event_nutzer` / `event_session` (Relay-Log, 20.11.2026, `event_daten.py`; Schluessel `ev` + sha256(`<gastgeber>|<event>|n<nutzer>` bzw. `…|<session_uuid>`)[:40]) | `gastgeber`, `event`, `siegel`, `fp`, `netzweit: true` | `siegel` = `x25519-hkdf-sha256-aesgcm-1` an den Schluessel `versiegelung` aus dem signierten Paket des Gastgebers; Klartext `event_nutzer`: `profil` (name, land, avatar, supporter, anbieter), `wertungsklasse`, `seit`, `paket_hash`; `event_session`: `block` (Stufe-1-Block wie im Netz) + `beleg` (stufe1.beleg), `extra` (start/ende minutengenau, spot, spot_name, spot_lage, ort_verborgen, foil, am_brett, detection, accel_hz, trim, segmente, sprints_laeufe; seit 01.12.2026 nach Netz-Privatsphaere: Ort aus/verborgen -> spot/spot_name/spot_lage null, Spur versetzt, bei Spot-Events gar nicht; Startzeit aus -> `start` volle Stunde, `ende` null, `zeit_grob: true`, `zaehlt` = zaehlende Laufindizes der Heimat, nur Sessions ganz im Zeitraum), `details` (Stufe 2 ohne Puls). Aussen Beleg der Heimat (art = Eintragsart) ueber gastgeber, event, `siegel_hash`. Nur ueber Stufe-2-Verbindungen; Loeschmarken `loeschung_event_*` mit Beleg. Event-Paket: neu `versiegelung` {alg, schluessel}; Bedingungen-Baustein `daten`, `veroeffentlicht.karte`, `empfaenger.s2` |
| `teilnahme` (AUFTRAG-2, Schluessel `<gastgeber>:<event_id>:<nutzer>`) | `gastgeber`, `event`, `nutzer` | `seit`, `paket_hash` (Hash der angenommenen Teilnahmebedingungen), `netzweit`; Beleg der Heimat wie `nutzer` (art `teilnahme`); Abmelden = `loeschung_teilnahme` mit Beleg |
| `spot` | `lat`, `lon` | `name`, `zusatz`, `sessions` — Breite −90…90, Länge −180…180 (`E_KOORD_BEREICH`, offensichtlich vertauscht `E_KOORD_VERTAUSCHT`) |
| `name` (Schluessel = Konto-ID) | `h` | seit AUFTRAG-5 E1 nur `h` = SHA-256 von „pumpfoil-namen-v1:“ + Anzeigename (NFC, getrimmt, casefold); kein Klartext, kein Anlagedatum. Aeltere Knoten schicken noch Klartext |
| `konto` (Schluessel = Fahrer-Kennung, Protokoll 9) | — | sonst keine Felder; nur, damit ihr Verschwinden als `loeschung_konto` ankommt; bis 31.12.2026 `alt` (bisherige Konto-Nummer, Umschluesseln) |
| `spotnotiz` (Schluessel `<spot>:<nutzer>`) | `lat`, `lon`, `text` | `nutzer`, `name`, `avatar`, `spot`, `likes`, `aktualisiert` |
| `kommentar_in` (02.12.2026, sozial_netz.py; Schluessel `<session>:<nachrichten-id beim Verfasser>`) | `session`, `nutzer`, `text` | `name`, `avatar`, `antwort_auf` (Schluessel eines `kommentar` derselben Session), `zeit`. Kommentar eines eigenen Fahrers an einer Session eines ANDEREN Knotens; nur mit netzweitem Ja des Verfassers, nie unter 16. Wirksam nur bei der Heimat der Session (Gast-Kommentar, deren Regeln: Kommentare aus, Sperren, gesperrtes Konto, Session nicht im Netz -> nicht uebernommen). Bearbeiten = neuer Eintrag, Loeschen/Widerruf = `loeschung_kommentar_in` |
| `like_in` (02.12.2026; Schluessel `<session>:<konto-id>` mit Ja bzw. `<session>:<pseudonym>` ohne Ja) | `session` | mit Ja `nutzer`, `name`, `avatar`; ohne Ja nur `anonym` (true) — keine Konto-ID, kein Name, kein Bild, Pseudonym = HMAC je Knoten (wie bei „sieht nicht nach Pumpfoil aus"). Die Heimat zaehlt den anonymen Like ueber ein verborgenes technisches Konto ohne Namen (nie in „Wer hat geliked"). Nie unter 16. Zuruecknehmen = `loeschung_like_in` |
| `kommentar` (02.12.2026; Schluessel `<session>:<nachrichten-id bei der Heimat>`) | `session`, `autor`, `text` | `autor` = {heimat, id, name, avatar} (lokale Verfasser der Heimat nur mit Ja; Gaeste aus `kommentar_in`), `antwort_auf` (Schluessel eines anderen `kommentar`), `zeit`, `ursprung` = {heimat, schluessel} des `kommentar_in`, aus dem er kam. Die Kommentare an den eigenen Sessions, wie die Heimat sie zeigt (nur Sessions im Netz, nicht ausgeblendet, Kommentare nicht abgeschaltet) — faellt einer heraus (Hausrecht, Loeschung, Widerruf), geht `loeschung_kommentar`. Empfaenger zeigen sie im Chat-Raum `fed:<session>` |
| `meldung_in` (02.12.2026; Schluessel `<session>:np:<pseudonym>`, `<session>:un:<pseudonym>` bzw. `<session>:k<nachrichten-id bei der Heimat>:<pseudonym>`) | `session`, `art` | `art` = nicht_pumpfoil / unangemessen / kommentar, `kommentar` (Schluessel des `kommentar` bei der Heimat, nur bei art kommentar), `note` (nur nicht_pumpfoil, hoechstens 500 Zeichen). Seit 24.12.2026 wirkt `unangemessen` bei der Heimat wie `nicht_pumpfoil`; neue Meldungen gehen nur noch als `np` hinaus. Meldung eines eigenen Fahrers an einer Session eines ANDEREN Knotens bzw. einem Kommentar dort, IMMER pseudonym (HMAC je Knoten, kein Name, keine Konto-ID), auch ohne Ja, nicht mit Melde-Sperre, nie unter 16. Die Heimat wendet sie an wie eine lokale Meldung ueber ein verborgenes technisches Konto je Pseudonym (auch an Sessions, die schon wegen einer Meldung ausgeblendet sind); der Partner-Schalter „Likes & Kommentare" sperrt Meldungen nicht. Zuruecknehmen = `loeschung_meldung_in` |
| `details` (Stufe 2, nur an Partner mit Freigabe >= 2) | `session_uuid` | `laeufe` (je Lauf start_s, dauer_s, strecke_m, max_mps, avg_mps, pumps), `dauer_s`, `geraet`, `kadenz_hz`, `spur` (ausgeduennt; bei verborgenem Ort — lokal ODER Netz-Feld `ort` aus, Fahrer oder Knoten, seit 01.12.2026 — weit versetzt), `lauf_spuren`, `lauf_tempo` (je Lauf Punkte `p` = [lon, lat, Tempo], parallel dazu `pump` = Pump-Takt Hz und `hr` = Puls — `hr` NUR wenn Fahrer UND Knoten Puls erlauben (Feld `puls` der Netz-Privatsphaere, seit 01.12.2026; bis dahin Haken je Partner, AUFTRAG-5 E4) — dann ueberall, wohin die Details gehen, auch „Stufe 2 netzweit“ (Jan: „einfach federation weit oder eben nicht“); nie in Event-Daten; ein Knoten mit `puls` aus entfernt `hr` auch beim Empfang —, Stellen der erkannten Pumps und `sprints` = alle Sprint-Fenster des Laufs als Punktfolge mit Wert, fuer die Karte mit Pump-Markern, faerbbar nach Tempo/Puls/Pump-Takt; bei verborgenem Ort versetzt wie `spur`, 20.11.2026; `kurven` bis 20.11.2026, entfallen), `vorschau`, `ersatzbild` (wie in Stufe 1, fuer aeltere Empfaenger), `ohne_gps` (true = Plattform teilt statt der Spur nur die Zeichnung: `spur`, `lauf_spuren`, `lauf_tempo`, `vorschau` fehlen), `ort_verborgen`, `fotos` (Adressen), `videos` (Links), `netzweit` (Fahrer hat „Stufe 2 netzweit“ zugestimmt). Nur im Transport: `netzweit_beleg` = Beleg der Heimat (art `details` bzw. `loeschung_details`) ueber die Details OHNE Puls — der Empfaenger reicht ihn ueber seine Stufe-2-Verbindungen weiter (Relay-Log, Arten `details`/`loeschung_details`, 20.11.2026) |
Fehlt ein Pflichtfeld: `E_PFLICHT_FEHLT`.

**Federationsweit ueber das Relay (27.11.2026).** „Federationsweit" heisst das ganze Netz, auch Knoten, die nur ueber
Dritte verbunden sind. Deshalb reisen neben Nutzern, Sessions, Teilnahmen, Kontoloeschungen, Details und Event-Daten
auch diese Eintraege im Relay-Log, jeweils mit dem Beleg ihrer Heimat (unveraendert weitergereicht):
- Team im Netz: art team (Felder wie oben, mit netz) und loeschung_team. Einmal gelaufen, gehen auch spaetere Fassungen
  ohne netz hinterher, damit Empfaenger das Team wieder ausblenden. Familie team in den Bestandslisten.
- Plattform-Kennung: art plattform, Schluessel plattform, Inhalt wie GET /fed/v1/plattform (bezeichnung, url, logo
  und icon je mit pfad und sha256, stand), Rueckzug loeschung_plattform. Ein Beleg je Stand; /fed/v1/plattform liefert
  ihn mit (Feld beleg), damit direkte Partner genau diesen weiterreichen. Familie plattform in den Bestandslisten.
  Seit 01.12.2026 optional `werbung` (pfad + sha256, WebP, laengste Kante <= 1600 px, <= 1 MB) und `werbung_alt`
  (Text <= 200 Zeichen, nur zusammen mit werbung): Schaufenster des Knotens, Popup in der Mesh-Ansicht. Empfaenger
  pruefen dieselben Grenzen (bis 2 MB Rohdaten angenommen, neu kodiert). Aeltere Knoten ignorieren beide Felder.
  Empfaenger holen die Bilder bei der Heimat (https, /media/inst/…) und pruefen den Hash.
- Beitritt zu Teams anderer Knoten: art team_mitglied / loeschung_team_mitglied (Tabelle oben). Familie team_mitglied.
- Namen (nur Hash), Spots und Spot-Beschreibungen: art name/spot/spotnotiz samt Loeschmarken, Familien name, spot,
  spotnotiz. Spot-Beschreibungen gehen seit 27.11.2026 nur noch hinaus, wenn der Verfasser „netzweit" zugestimmt hat.
- Meldungen (02.12.2026): art meldung_in (pseudonym, Familie meldung_in) ersetzt den Live-Weg /fed/v1/sozial (vote,
  nicht_pumpfoil) — auch Sessions, die nur ueber Relay kamen, lassen sich melden.
- Likes und Kommentare (02.12.2026): art kommentar_in/like_in (Knoten des Verfassers) und kommentar (Heimat der
  Session) samt Loeschmarken, Familien kommentar_in, like_in, kommentar (Tabelle oben). Vorher holte jeder Knoten sie
  live bei der Heimat (/fed/v1/sozial/<uuid>/lesen|like|kommentar…, entfallen); live bleiben nur vote und nicht_pumpfoil.
- Heatmap (kein Relay-Log, zu gross): die Heimat signiert ihre Datei (Beleg art heatmap, Schluessel = Instanz, Inhalt
  sha256 + stand) und schickt ihn im Kopf Fed-Heatmap-Beleg. GET /fed/v1/heatmaps = Verzeichnis {herkunft: stand} der
  Dateien mit Beleg, die ein Knoten ausliefert; GET /fed/v1/heatmap?herkunft=<instanz> = eine davon samt Beleg.
  Empfaenger pruefen Signatur (Schluessel der Heimat), Hash und Alter (hoechstens 4 Tage).
- Gerade gruene Spots: Feld gruen ([lat, lon] auf 4 Stellen) im signierten Netz-Zahlen-Paket (/fed/v1/zahlen).
- Globale Events: neben denen des offiziellen Teams reisen auch angenommene Vorschlaege anderer Teams („promoted by")
  und koennen federationsweit geschaltet werden.
- Freigegebene Knoten-Pakete: eigenes Dokument (seit 02.12.2026) {inhalt, sigs: [{key, sig}]}, Inhalt jcs1 {art: pakete,
  v, ausgestellt, kanon: jcs1, pakete: [{datei, sha256, groesse, commit, datum, url}]} (die letzten 10), signiert von
  einem Arbeitsschluessel (s. u.). Oeffentlich: GET /fed/v1/pakete = {instanz, pakete} (ohne Anmeldung). Pruefen:
  scripts/federation/paket-pruefen.py gegen die selbst hinterlegten Wurzelschluessel (Serverliste) und die
  Arbeitsschluessel daraus. Bis zum Livegang zusaetzlich (alter Weg) als Feld `pakete` in der Serverliste, Wurzel-
  signiert; bei gleichem Inhalt liefert /fed/v1/pakete beide Signaturen in einem Objekt (`sigs` + `sig`).
- Fassungen der gemeinsamen Auswertung: eigenes Dokument {inhalt, sigs}, Inhalt jcs1 {art: fassungen, v, ausgestellt,
  kanon: jcs1, auswertung: [{fassung, fingerabdruck, angekuendigt, gilt_ab, commit?}]}. Oeffentlich: GET /fed/v1/fassungen
  = {instanz, fassungen} (null, wenn keins gilt). Bis zum Livegang zusaetzlich das alte Feld `auswertung` der Serverliste.
- Wurzel 2-von-3 (02.12.2026): die Serverliste traegt `sigs: [{key, sig}]`; gueltig mit mindestens zwei verschiedenen
  der drei Wurzelschluessel aus dem Code (`serverliste.WURZELN`). Bis zum Livegang zusaetzlich `sig` (alte
  Einzelsignatur gegen FED_WURZEL). Testnetz (06.12.2026): Knoten mit FED_TESTNETZ=1 nehmen die drei Schluessel
  immer aus FED_WURZELN (.env) statt aus dem Code — auch nach dem Livegang; ohne FED_TESTNETZ gilt FED_WURZELN nur
  bis zum Livegang.
- Arbeitsschluessel (02.12.2026): Feld `arbeit` der (Wurzel-signierten) Serverliste = [{key (Ed25519 b64), zweck:
  ["pakete", "fassungen"], gueltig_bis? (ISO, UTC), name?}]. Ein Dokument der Art X gilt mit der Signatur (in `sigs`)
  eines Arbeitsschluessels mit Zweck X, der in der AKTUELLEN Liste steht und nicht abgelaufen ist — oder mit 2-von-3
  Wurzel (Notfall). Nur hoehere `v` je Art ersetzt; gilt das gespeicherte nicht mehr (Schluessel entzogen/abgelaufen),
  zaehlt es nicht und faellt weg (keine Paketliste, keine Fassungen), bis ein gueltiger Schluessel neu signiert.
  Verteilung: Knoten holen /fed/v1/serverliste, /fed/v1/pakete, /fed/v1/fassungen bei ihren Partnern (alle 10 min);
  eingespielt wird auf einem Knoten mit `fed.py serverliste-einspielen <datei>` (erkennt die Art).
- Betreiber-Manifest: GET /fed/v1/manifest (oeffentlich) = {inhalt, sig} mit dem Knotenschluessel, Inhalt jcs1
  {art: manifest, format: 1, instanz, schluessel, ausgestellt, betreiber {name, kontakt_datenschutz}, rechtsraum,
  hosting_land, eu_ewr, drittland, stufen, avv_bereit, vereinbarung {fassung, sha256, angenommen}}; /fed/v1/info `manifest`
  = sha256 des Inhalts. Laender ISO 3166-1 alpha-2 (Grossbuchstaben); ausserhalb EU/EWR ist drittland.grundlage Pflicht.
Bestandslisten aelterer Fassungen ohne eine Familie loeschen in dieser Familie nichts.

## Kanonische Serialisierung und Beleg
- Standard statt Eigenbau: **RFC 8785 (JCS)** — Schlüssel nach UTF-16-Codeeinheiten sortiert, keine Leerzeichen,
  minimales Escaping, Zahlen wie ECMAScript. Signierte Inhalte tragen `"kanon": "jcs1"`; dann muss der signierte
  Text genau die kanonische Form seines Inhalts sein (`E_NICHT_KANONISCH`). Ohne Marke: `E_KANON_MARKE_FEHLT`
  (Protokoll 3, wird beim Empfang noch angenommen).
- Prinzip „signiere den Text, schicke den Text": Empfänger prüfen die Signatur über die mitgeschickten Bytes und
  lesen danach den Inhalt daraus — sie serialisieren nie selbst nach. JCS macht die Bytes zusätzlich für fremde
  Implementierungen nachbildbar (Rundlauf-Prüfung).
- Jede Session und jeder Nutzer trägt `beleg = {inhalt, sig}` (Ed25519 der Heimat). `inhalt` = alle Felder +
  `heimat`, `kanon`, `signiert` und bei Sessions `session_uuid`, sonst `art` + `schluessel`. Prüfungen:
  Signatur gegen den Schlüssel der Heimat (`E_SIGNATUR`), Heimat = Absender bzw. Relay-Herkunft (`E_FREMDE_HEIMAT`),
  Bindung an Schlüssel/Art (`E_BELEG_BINDUNG`), mitgeschickte Felder = signierte Felder (`E_BELEG_ABWEICHUNG`),
  `signiert` vorhanden (`E_SIGNIERT_FEHLT`). Fehlt der Beleg ganz: `E_BELEG_FEHLT`. Es gilt immer das Signierte.
- Löschmarken (`loeschung_session`, `loeschung_nutzer`) tragen ebenfalls einen Beleg.

## Reihenfolge (Wiedereinspielen)
Je (Heimat, Familie session|nutzer, Schlüssel) gilt der Beleg mit der neuesten `signiert`-Zeit. Älter oder gleich →
ohne Wirkung (derselbe Eintrag zweimal ist harmlos); eine Löschmarke zählt mit, ein danach wieder eingespielter
alter Beleg belebt nichts wieder. Belege ohne Zeit (Protokoll 3): vom direkten Partner angenommen, weitergereicht nur,
solange nichts Datiertes bekannt ist.

## Plausibilität (nur Warnungen, Grenzen in `konform.GRENZEN`)
`W_TEMPO_EINHEIT` (> 12 m/s, km/h?), `W_DAUER_EINHEIT` (Foil-Zeit > 6 h, ms?), `W_STRECKE_EINHEIT` (< 20 m je
Foil-Minute, km?), `W_SCHNITT_UEBER_MAX`, `W_BEST_UEBER_GESAMT`. Nie Ablehnung.

## Werkzeug
- `konform.py vektoren` — eigene Prüfung gegen alle Vektoren (läuft auch in `tests/test_federation.py`).
- `konform.py partner <instanz>` (auf einem Knoten) — **Ausgeben**: holt das Änderungs-Log des Partners, prüft jeden
  Eintrag Feld für Feld + Beleg + **Rundlauf** (kanonische Bytes).
- Offen: Richtung **Einspielen** gegen einen Kandidaten (Vektoren schicken, Annahme/Fehlercode vergleichen) braucht
  einen Prüf-Endpunkt beim Kandidaten (`POST /fed/v1/konform/pruefen`, gibt nur Befunde zurück, speichert nichts) —
  Entwurf, sobald der erste fremde Knoten ansteht.

## Relay-Art `s2_erreichbar` traegt den Stand (01.12.2026)

Das signierte Stufe-2-Signal eines Knotens (`relay2.s2_signal`, Beleg `beleg_art("s2_erreichbar", <instanz>, …)`) enthaelt
seit 01.12.2026 zusaetzlich `stand_bis` (ISO, = `stand_bis` seines Feeds). Neu ausgegeben alle 6 h, bei weitergerueckten
Stand alle 10 min. Empfaenger setzen damit `FedPartner.stand_bis` ihrer Relay-Herkunft (nur vorwaerts). Anlass: ein
Gastgeber wartete fuer ein federationsweites Event endlos auf einen nur ueber das Relay bekannten Knoten
(`fedweit.wartet_auf`), weil dessen Stand nur im direkten Feed stand. Aeltere Knoten ohne das Feld: wie bisher (wartet,
bis der Veranstalter ohne sie abschliesst).
