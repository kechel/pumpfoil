# Garmin-Regeln fuer das Teilen im Netz (Stufe 1 / Stufe 2)

Stand 09.12.2026. Anlass: Ein Plattform-Partner wies darauf hin, dass Garmin fuer Daten aus der eigenen Uhren-App andere
Regeln hat als fuer Daten aus Garmin Connect. Hier stehen beide Regelwerke getrennt, dazu die Bewertung je Stufe und die
offenen Fragen an Garmin. **Keine Rechtsberatung** — eine Sammlung der Vertragstexte mit unserer Lesart; wo der Text
mehrdeutig ist, steht das dabei.

## Quellen

| Kuerzel | Dokument | Gilt fuer |
|---|---|---|
| **CIQ** | Connect IQ SDK License Agreement, Exhibit A „Application Requirements" (online „Updated August 6, 2024", https://developer.garmin.com/downloads/connect-iq/sdks/agreement.html; im SDK 9.3.0 liegt die Fassung vom 08.05.2017 mit gleichem Wortlaut der Datenklauseln) | unsere Uhren-App (`watch/`, `watch-dance/`) und alles, was sie selbst aufzeichnet und hochlaedt |
| **CIQ-RG** | Connect IQ App Review Guidelines (Stand 13.10.2021, SDK-Doku) | dito |
| **GCDP** | Garmin Connect Developer Program Agreement Rev H mit Affidavit (`~/garmin-doku/`, nicht im Repo) | Daten aus der Kontoverknuepfung Garmin Connect (Activity API, Push der FIT-Datei) |
| **BRAND** | Garmin API Brand Guidelines V 6.30.2025 (`~/garmin-doku/branding/`) | laut eigenem Satz „all developers"; formal an die API-Lizenzen gebunden |

## A. Daten aus unserer eigenen Uhren-App (Connect IQ)

Die App zeichnet GPS, Beschleunigung und Puls selbst auf und laedt sie ueber die Handy-Bruecke direkt zu uns. Im Bestand
sind das alle Sessions mit `herkunft = app` von Garmin-Uhren.

| Regel | Fundstelle | Was sie verlangt | Stand bei uns |
|---|---|---|---|
| Datenschutzerklaerung | CIQ I.a | welche Daten, wie gesammelt, genutzt, gespeichert und **weitergegeben**, wie lange, wie man widerspricht; Daten gehen an uns, nicht an Garmin | Abschnitt Federation in der Datenschutzerklaerung (`federation/datenschutz.py`) — Weitergabe an andere Knoten beschrieben |
| Aufbewahrung | CIQ I.b | nicht laenger als fuer den Betrieb noetig, sonst ausdrueckliche Zustimmung | Konto-Lebensdauer, Loeschung absolut |
| Standort | CIQ I.c | Standort nur nach Opt-in | GPS erst mit der Aufnahme, Hinweis im Assistenten |
| Zustimmung und Zweckbindung | CIQ I.d Satz 1 | Information „from Garmin" ueber Nutzer/Aktivitaeten nur mit **ausdruecklicher vorheriger Zustimmung**, nur fuer den zugestimmten Zweck | Netz-Zustimmung je Fahrer (ein Satz, ein Klick), getrennt fuer Stufe 1 / Stufe 2 / netzweit |
| Widerruf | CIQ I.d (ii) | nach Widerruf oder Loeschwunsch nichts mehr behalten | Widerruf wie Loeschung, Loeschmarken ins Netz (`netzweit_folgen`) |
| **Kein Verkauf/Weitergabe** | CIQ I.d (iii) | „sell, rent, or transfer (directly or indirectly) any data concerning a user or the user's activities **you receive from Garmin**" | **mehrdeutig, s. unten** |
| Datensparsamkeit | CIQ-RG 3.c | so wenig wie moeglich sammeln und behalten | Stufen-Modell, Ort/Startzeit/Puls getrennt abschaltbar |
| Kennzeichnung „Garmin [Geraet]" | BRAND (falls anwendbar) | sichtbar beim Titel jeder Anzeige, auch in Listen; bei Weitergabe ueber Schnittstellen muss der Empfaenger sie erhalten, „in a partner sublicense" geregelt | `geraet` in Stufe 1; Empfaenger zeigt es **nur in den Session-Details, nie in Listen** |

**Die entscheidende Frage: Ist das, was unsere App aufzeichnet, „received from Garmin"?**

- **Lesart 1 (unsere):** Nein. CIQ I.a sagt selbst, dass Daten, die der App uebergeben werden, „to you and not to Garmin"
  gehen. „From Garmin" meint Daten, die Garmin liefert (z. B. Profil, Verlauf, Garmin Connect). Dann gilt fuer unsere
  Aufnahmen nur Zustimmung, Zweck, Widerruf und Datenschutzerklaerung — **Stufe 1 und Stufe 2 waeren mit der
  Netz-Zustimmung erlaubt.**
- **Lesart 2 (streng):** Ja, weil die Messwerte aus Garmins Sensor- und Positions-Schnittstellen der Uhr kommen. Dann waere
  jede Weitergabe an einen anderen Betreiber ein „transfer" — auch mit Zustimmung, auch abgeleitete Kennzahlen (Stufe 1).
- Garmin hat diese Frage nirgends beantwortet. Im Connect-IQ-Forum fragte ein anderer Entwickler im Dezember 2026 genau
  das (I.d (iii) fuer selbst aufgezeichnete GPS-Daten, Unterschied Uhr vs. Garmin Connect); die Frage blieb ohne Antwort von
  Garmin. Nur schriftlich bei Garmin klaerbar.

## B. Daten aus der Kontoverknuepfung Garmin Connect (GCDP)

Garmin schickt per Push die FIT-Datei der Aktivitaet (bei Aufnahmen unserer App samt Beschleunigung). Im Bestand: 545
Sessions mit `session_uuid` `garmin…` (`herkunft = verknuepfung`). Im GCDP heisst alles, was ueber die API kommt, „Garmin
Device Sourced Data" (GDSD) — auch wenn es eine Aufnahme unserer eigenen App ist.

| Regel | Fundstelle | Was sie verlangt |
|---|---|---|
| Lizenzumfang | GCDP 4.1 | Daten nur nutzen, „to format, display, and use such data in Licensee Applications", im Rahmen der Zustimmung |
| **Keine Umleitung zu Dritten** | GCDP 4.1 letzter Satz | Garmin darf den Zugang sperren, wenn GDSD „to a third-party application, website, or endpoint" umgeleitet werden |
| **Keine eigene Schnittstelle fuer Dritte** | GCDP 5.2 (o) | verboten: „developing a Licensee application programming interface to provide End User Data to third-party websites, software applications, platforms, services, or products that have not been approved by Garmin in writing" |
| Nur die genehmigte Anwendung | GCDP 5.1 (m) | API nur fuer die beantragte Anwendung, nicht fuer „materially different functionality or use case" |
| Meldepflicht bei Aenderungen | GCDP 5.1 (n) | schriftliche Mitteilung bei jeder wesentlichen Aenderung, „including … infrastructure that may result in a third-party having access to Garmin Device Sourced Data" |
| Dienstleister offenlegen | GCDP Affidavit Nr. 7 | jeden Hoster und Dienstleister der Integration nennen |
| Kennzeichnung | GCDP 6.4 + BRAND | „Garmin [Geraet]" bei jeder Anzeige; bei Weitergabe ueber APIs muss der Empfaenger sie erhalten, vertraglich geregelt; auch fuer **abgeleitete** Werte (Analysen, Kennzahlen): „Garmin" als Quelle nennen |
| Neue Anzeigeformen ankuendigen | GCDP 6.6 | 30 Tage vorher an connect-support@developer.garmin.com, mit Beispielen |
| Zustimmung, Widerruf, Betroffenenrechte | GCDP 15.4 | Datenschutzerklaerung vorher, Zustimmung mit einfachem Widerruf, Auskunft/Loeschung/Export |
| Kein Verkauf | GCDP 15.5 | nicht ohne Zustimmung |
| KI | GCDP 15.10 / 15.11 | KI-Verarbeitung nur mit Transparenzhinweis in der Datenschutzerklaerung und ausdruecklicher Zustimmung; nie KI-Training, -Bewertung oder -Wissensbasis aus GDSD **oder daraus abgeleiteten Daten**; nichts, was mit Garmin konkurriert |
| Personenbezug abgeleiteter Daten | GCDP Def. „Personal Data" | „includes information derived from these or other data" |

**Bewertung:** Fuer Garmin-Connect-Daten ist die Lage eindeutiger als bei der App — und strenger. Ein Federation-Knoten
eines anderen Betreibers ist ein „third-party … platform", und `/fed/v1` ist genau die Schnittstelle, die 5.2 (o) ohne
schriftliche Genehmigung verbietet. Das gilt fuer **Stufe 2** (Spur, Laeufe, Puls) sicher und nach dem Wortlaut auch fuer
**Stufe 1**: die Kennzahlen sind aus der Garmin-Datei abgeleitet und bleiben „End User Data" bzw. „Personal Data". Die
Zustimmung des Fahrers ersetzt die Genehmigung durch Garmin nicht.

## C0. Was genau das Netz bekommt (Stand Code 09.12.2026)

Arten: **M** = Metadaten (Profil, Zeit, Sportart, Ausruestung, Ortsname) · **A** = eigene Auswertung (Zahlen, die unser
Algorithmus rechnet) · **G** = echte Positionen aus der GPS-Spur · **R** = Messreihen je Punkt bzw. Rohdateien.
Beschleunigung (Accel/Gyro/Magnetfeld) und die Rohdateien gehen in Stufe 1 und 2 **nie** raus.

**Stufe 1** (`stufe1.py`, Erlaubt-Liste `ERLAUBT`) — an jeden Partner, mit Netz-Zustimmung

| Feld | Art | Bemerkung |
|---|---|---|
| Fahrer: Anzeigename, Land, Profilbild, Supporter, Abmeldung von Events | M | Kennung statt Konto-Nummer |
| Start | M | UTC sekundengenau; ohne Freigabe „Uhrzeit" nur volle Stunde |
| Sportart, Foil (Marke/Modell/Groesse/Flaeche/Spannweite), Stab, Mast, Brett, `am_brett` | M | |
| Ortsname, Spot-Kennung, Spot-Aggregat (Name, Mittelpunkt, Zahl der Sessions) | M | ohne Freigabe „Ort" bzw. bei verborgenem Ort leer |
| Bildunterschrift, Likes/Kommentare-Zahl, `kommentare_aus` | M | |
| `geraet` („Garmin fēnix 8"), `quelle`, `herkunft` (app/datei/verknuepfung/…) | M | |
| Zahl der Laeufe, Strecke und Zeit auf dem Foil, Gesamtstrecke, Hoechsttempo, bester Lauf (Strecke/Dauer/Tempo/Gleiten), Pumps (2 Zaehlungen), fliegende Sprints 100/200/300 m und 1 min, `detection`, Fassung der Auswertung | A | je Session eine Zahl; aus GPS-Tempo und Accel gerechnet |
| `bilder`: Form der Fahrt als Bild (Linie ohne Karte, ohne Koordinaten, ohne Zeiten; bei verborgenem Ort nur die Laeufe) | aus G abgeleitet | Fahrer/Knoten kann es abschalten |
| `ersatzbild`: Zeichnung der Plattform statt Spur | — | nur bei REST-Anbietern |

**Stufe 2** (`stufe2.py`, `_details`) — nur an Partner, denen der Fahrer Stufe 2 gibt

| Feld | Art | Bemerkung |
|---|---|---|
| Laeufe einzeln: Startsekunde, Dauer, Strecke, Hoechst-/Schnitt-/Mindesttempo (1/3/5 s), Pumps, Pump-Takt, laengstes Gleiten | A | |
| Dauer der Session, Kadenz, Geraetemodell | M/A | |
| `spur`: Spur der Session, ausgeduennt auf hoechstens 600 Punkte | **G** | aus unserer aufbereiteten Spur (geglaettet, zugeschnitten), nicht die Rohdatei; bei verborgenem Ort formtreu versetzt |
| `lauf_spuren` / `lauf_tempo`: je Lauf bis 400 Punkte [Laenge, Breite, Tempo] | **G + R** | Tempo je Punkt = Uhr-Tempo (Doppler), geglaettet |
| `pump` je Punkt (Pump-Takt) und Stellen der erkannten Pumps | A auf G | |
| `hr` je Punkt (Puls) | **R** | nur wenn Fahrer UND Knoten Puls erlauben |
| Sprint-Fenster als Punktfolge mit Wert | A auf G | |
| `vorschau` (kleine Laufform), Foto-Adressen, Video-Links | — | Fotos holt der Partner als verkleinerte Kopie |

**Events** (`event_daten.py`, an den Gastgeber, nur ueber Stufe-2-Verbindungen): Stufe-1-Block + Start/Ende minutengenau,
Spot, Zuschnitt, Laufgrenzen, Sprintwerte je Lauf + Stufe-2-Details **ohne Puls**.

**Was mehr als Stufe 2 an einen anderen Betreiber gibt (alles Fahrer-Wahl):**
- **Stufe 4 „Spiegel"** (`stufe4.py`): alles unverschluesselt inkl. **Rohdateien (GPS, Accel, Puls)**, Fotos, Passwort-Hash —
  nur wenn der Fahrer es fuer diesen Partner waehlt UND der Betreiber Stufe 4 erlaubt (Auftragsverarbeitung).
- **Weiterleitung** (`weiterleitung.py`): wer bei einem anderen Knoten zuhause ist, bekommt seine Aufnahmen samt Rohdaten
  an die Heimat weitergeleitet.
- **Umzug / Zwilling**: der Fahrer nimmt sein Konto samt Rohdaten zu einem anderen Betreiber mit.
- **Stufe 5** (eigener Ersatz): alles, aber derselbe Betreiber.

**Kurz fuer die Garmin-Anfrage:** Stufe 1 = Metadaten + Zahlen unserer eigenen Auswertung + ein Formbild ohne Koordinaten.
Stufe 2 = zusaetzlich ausgeduennte GPS-Positionen mit Tempo je Punkt und (optional) Puls je Punkt. Rohdaten der Sensoren
(Beschleunigung) nur in Stufe 4, bei Weiterleitung und beim Umzug — immer auf ausdrueckliche Wahl des Fahrers.

## C. Ergebnis je Stufe

| | eigene Uhren-App (CIQ) | Garmin Connect (GCDP) |
|---|---|---|
| **Stufe 1** (Profil, Kennzahlen, Formbild) | erlaubt nach Lesart 1, mit Netz-Zustimmung; unklar nach Lesart 2 | **nicht ohne schriftliche Genehmigung von Garmin** (5.2 o, 4.1) |
| **Stufe 2** (Spur, Laeufe, Puls) | wie Stufe 1; Puls ist Gesundheitsdatum → zusaetzlich eigene Zustimmung (haben wir) | **nicht ohne schriftliche Genehmigung** |
| **Stufe 5** (Ersatz desselben Betreibers) | kein Dritter → unproblematisch | kein Dritter; node3 liegt beim selben Hoster wie pumpfoil.org (Hetzner) — der muss Garmin ohnehin genannt sein (Affidavit 7) |
| Kennzeichnung im Netz | „Garmin [Geraet]" sichtbar beim Titel und in Listen (BRAND), falls BRAND fuer CIQ gilt | Pflicht (6.4), auch fuer abgeleitete Werte und beim Empfaenger |

## D. Diskrepanzen zum heutigen Stand

1. **Garmin-Connect-Importe gehen heute in Stufe 1/2.** `stufe1.py` kennt `herkunft = verknuepfung` und schliesst sie
   nicht aus. Solange alle Partner eigene Knoten sind (heute node3, node5 — beide derselbe Betreiber), ist das kein Dritter.
   **Vor dem ersten Knoten eines anderen Betreibers** muessen Sessions aus Garmin Connect aus allem heraus, was an fremde
   Betreiber geht (Stufe 1, Stufe 2, Event-Daten, Relay), bis Garmin schriftlich zustimmt.
2. **Umgekehrt:** Partner mit eigener Garmin-Connect-Lizenz duerfen uns ihre Garmin-Connect-Daten aus demselben Grund
   nicht schicken. Das gehoert in die Netzvereinbarung (Pflicht des Absenders, `herkunft` ehrlich zu setzen; Empfaenger
   lehnt `verknuepfung` mit `geraet` „Garmin …" ab).
3. **Kennzeichnung:** Das Geraet steht bei uns und beim Empfaenger nur in den Session-Details, in Listen (Bestenlisten,
   Feed) bewusst nicht. BRAND verlangt „Garmin [Geraet]" auch in Uebersichten und Listen (pro Eintrag oder als Kopfzeile)
   und dass ein Empfaenger sie erhalten muss. Fuer Garmin-Connect-Daten ist das Vertragspflicht (6.4), fuer App-Daten je nach
   Antwort von Garmin. Das betrifft auch unsere eigenen Listen, nicht nur das Netz.
4. **Bestenlisten, Formbilder, Teilen-Bilder** aus Garmin-Daten: BRAND „Visual and social media" verlangt die Kennzeichnung
   in jedem Bild; die Formbilder (`formbild.py`) tragen heute keine.
5. **KI:** Der MCP-Zugang (Claude-Connector) gibt einer KI die eigenen Sessions des Fahrers — auch Garmin-Connect-Importe.
   GCDP 15.10 verlangt dafuer einen KI-Transparenzhinweis in der Datenschutzerklaerung und eine ausdrueckliche, widerrufbare
   Zustimmung. Pruefen, ob der heutige MCP-Freigabe-Dialog und die Datenschutzerklaerung das abdecken. (Fremd-Fahrerdaten
   aus dem Netz gehen ohnehin nie an KI, Memory `fed-daten-nie-an-ki`.)
6. **Unsere eigene Datenschutzerklaerung** verspricht beides schon: `imp.garmin3` sagt, Garmin-Daten gehen mit
   Netz-Zustimmung „auch an dessen Server" — das widerspricht GCDP 5.2 (o), solange Garmin nicht zugestimmt hat.
   `imp.garmin4` sagt, eine einzelne Garmin-Session sieht die KI-Unterstuetzung nur an, wenn der Fahrer selbst darum bittet.
   Am 09.12.2026 hat die KI-Unterstuetzung fuer eine Frage des Betreibers zur Sprint-Anzeige eine aus Garmin Connect
   importierte Session (und ihre beiden Teile nach dem Teilen) ausgewertet, ohne Bitte des Fahrers. Kuenftig: bei
   `session_uuid` `garmin-…` (und daraus geteilten/zusammengefuehrten Sessions) erst nachfragen bzw. nur die Kennzahlen
   ohne Rohdaten ansehen, oder `imp.garmin4` an die tatsaechliche Praxis anpassen (dann mit Zustimmung nach GCDP 15.10).
7. **Meldung an Garmin:** Die Federation selbst ist eine wesentliche Aenderung im Sinn von GCDP 5.1 (n) (Infrastruktur, durch
   die Dritte Zugriff bekommen koennten) und bringt neue Anzeigeformen (6.6, 30 Tage Vorlauf). Beides ist bisher nicht
   gemeldet.

## E00. Antwort von Garmin (09.12.2026, Ticket N56274-3PWP7)

Standardantwort des Supports: Starter Access ist Selbstbedienung, ohne technische Unterstuetzung, Pruefungen oder
Einschaetzungen einzelner Integrationen; der Lizenznehmer ist selbst fuer die Einhaltung verantwortlich. Woertlich: „If your
inquiry relates to Sections 6.6, 15.10, 15.11, you may proceed with the planned implementation. Garmin may follow up if
additional information or review is needed." Dazu: die Absenderadresse ist nicht als verifizierter Entwickler der Firma
hinterlegt (Developer Portal > Firma > Members); fuer Pruefungen Enterprise Access.

Lesart:
- **6.6 (neue Anzeigeformen):** Meldung ist erfolgt, wir duerfen weitermachen — Kennzeichnung wie beschrieben.
- **5.2(o) (Weitergabe an Plattformen Dritter):** NICHT genehmigt (die Antwort nennt 5.2 nicht). Schalter
  `FED_GARMIN_NUR_EIGENE` bleibt AN.
- **5.1(n):** Meldung ist erfolgt (Ticket), keine Rueckfrage.
- **Connect IQ I.d(iii):** nicht beantwortet (anderes Programm). Es bleibt bei Lesart 1 (eigene App-Aufnahmen mit
  Zustimmung teilen).

**Nachfrage und zweite Antwort (09.12.2026):** Rueckfrage 09:28, ob eine Genehmigung nach 5.2(o) mit Starter Access
ueberhaupt moeglich ist oder nur mit Enterprise Access (und Zusage: bis auf Weiteres gehen API-Aktivitaeten an keinen
anderen Betreiber). Antwort des Supports 23:17, woertlich: „Unfortunately, your case is not approved under 5.2(o)."
Die Frage Starter/Enterprise blieb unbeantwortet.
- **5.2(o) ist damit ausdruecklich abgelehnt**, nicht nur offen. `FED_GARMIN_NUR_EIGENE` bleibt dauerhaft AN; ein
  Ausschalten braucht eine neue schriftliche Genehmigung.
- Die Datenschutzerklaerung `imp.garmin3` sagt noch, Garmin-Daten gingen mit Netz-Zustimmung „auch an dessen Server" —
  das widerspricht der Ablehnung (Punkt 6 oben).

**Nachhaken und dritte Antwort (10.12.2026):** Bitte um Pruefung und Freigabe Betreiber fuer Betreiber (beginnend mit dem
ersten Partner). Antwort 16:13: derselbe Textbaustein wie die erste Antwort (Starter Access = Selbstbedienung,
„you may proceed" nur fuer 6.6/15.10/15.11, sonst Enterprise Access). Eine Einzelpruefung nach 5.2(o) gibt es mit Starter
Access damit offenbar nicht. Stand unveraendert: Schalter AN.

**Zwei weitere Garmin-Mails (21.12.2026), noch nicht eingeordnet:**
- **Ticket Y20LLE-WKERK:** wieder der Standard-Textbaustein (Starter Access = Selbstbedienung, „you may proceed" fuer
  6.6/15.10/15.11, Absender nicht als verifizierter Entwickler der Firma hinterlegt, sonst Enterprise Access). Unklar, auf
  welche Anfrage er antwortet — eine neue Anfrage seit dem 10.12. ist nicht protokolliert. Am Stand aendert er nichts.
- **„Application has hit the threshold and is ready to change its consumer type from BASIC to BASIC_PLUS":** steht in
  keiner unserer Garmin-Unterlagen. Vermutung: die Stufe des Client-IDs im Developer Portal; Start Guide 2.0: Starter
  Access bis 1.000 verbundene Nutzer, „new user connections may be limited until this review is complete". Stand 21.12.:
  99 Eintraege in `garmin_links` (seit 05.11.). Offen: was BASIC_PLUS aendert (Rate-Limit? Pruefung durch Garmin?) und ob
  wir etwas tun muessen — im Developer Portal nachsehen.

**Garmin-Mail (gemeldet 23.12.2026): Verbindungslimit erreicht.** „Your app, "Pumpfoil", has reached its new user connection
limit while it is being reviewed … We will notify you of any changes to your connected user limit." Stand 23.12.: genau
100 Eintraege in `garmin_links`, letzte Verknuepfung 22.12. 20:44. Passt zum Start Guide 2.0 (Starter Access bis 1.000, „new
user connections may be limited until this review is complete") und erklaert wohl die BASIC/BASIC_PLUS-Mail vom 21.12.
Folge: neue Verknuepfungen vermutlich gesperrt, bis Garmin die Pruefung abschliesst; dass bestehende weiterlaufen, sagt die
Mail nicht ausdruecklich. Nicht betroffen: Uhr-App (Connect IQ) und FIT-Upload. Offen: Hinweis auf der Garmin-Karte und in
der Saison-Einladung, Werbung „Link your account".

**Datenschutzerklaerung berichtigt (23.12.2026, Jans OK):** `imp.garmin3` sagt jetzt in 22 Sprachen, dass Garmin-Daten nicht an
andere Betreiber gehen, auch nicht mit Netz-Zustimmung (Punkt 6 oben erledigt); `imp.fedRuht` stellt dem Netz-Abschnitt voran, dass
das Netz abgeschaltet ist. Im Developer Portal ist genau diese Seite als Datenschutz-Link hinterlegt (App „Approved", Produkt
Starter). Die Apps sagten schon vorher „niemand ausser uns" (`I18nEvents.kt`, `LocTeams.swift`) — dort nichts zu tun.

## E0. Gebaut (09.12.2026) — Schalter `FED_GARMIN_NUR_EIGENE=1`, auf pumpfoil.org AN seit 09.12.2026 ~08:00

`server/app/garmin_teilbar.py` (Jan 09.12.: „auf die schlechtere aufnahme umschalten … beides rechnen und speichern …
lokale leaderboards mit der besseren aufnahme, fed-weites performance-board und events nur mit der version die geteilt
werden darf … per globalem umschalter, easy ausschaltbar ohne neue app-releases"):

- **Aus Garmin Connect** = `session_uuid` `garmin-…`, daraus geteilt (`split_from`) oder zusammengefuehrt. FIT-Uploads
  (`fit-…`) zaehlen nicht dazu (eigene Datei des Fahrers, Jan 09.12.).
- **Teilbare Fassung** = die eigene Aufnahme, die beim Verknuepfen in der Garmin-Session aufgegangen ist. Ohne sie geht
  die Session nicht ins Netz (Loeschmarke, falls schon weitergegeben).
- Wirkt in: Stufe 1 (Zahlen, Geraet, Herkunft, Formbild), Stufe 2 (Laeufe, Spur), Event-Daten an Gastgeber,
  `stufe1.sichtbar` (Partner-Likes/Kommentare), Bestenlisten globaler Events (`teams._event_zeilen`). Lokale
  Bestenlisten/Rekorde: weiter die bessere Aufnahme.
- **Performance-Board seit 18.12.2026 OHNE diese Regel** (Jan: „der garmin connect filter darf jetzt schon ganz raus“): das
  Board laeuft nur auf pumpfoil.org, Garmin-Connect-Fahrten zaehlen wie lokal. Vorher (09.–18.12.) nahm
  `community._perf_tageswerte` sie per `garmin_teilbar.netzweit_ersetzen` heraus. **Wird das Board wieder netzweit, muss
  dieser Filter zurueck** (Fassung vor dem Commit „Performance-Board: Garmin-Connect-Filter raus“).
  **Noch nicht:** Event-Summen (Zahl der Sessions/Laeufe im Event-Kopf) und der alte Weg ohne Wertung je Lauf.
- **Beides gerechnet:** `run_analysis` einer Garmin-Session rechnet die eigene Aufnahme mit (Einstellungen von Hand,
  Sportart, Ausruestung, Ort-Sichtbarkeit werden vorher uebernommen); `federation/nachrechnen.py` nimmt die eigenen
  Aufnahmen mit auf; `formbild.py` rendert ihr Formbild.
- **Session-Details:** `garmin_varianten` in GET /api/sessions/{id}, `?quelle=app` liefert die Auswertung der eigenen
  Aufnahme; Web-Umschalter „Garmin Connect / Pumpfoil-App" (nur bei Unterschied), Hinweis auf Nerd Teil 9.
- Stand 09.12.: 545 Garmin-Connect-Sessions, 138 mit eigener Aufnahme darin; in Stufe 1 (nur Fahrer mit Netz-Ja)
  60 betroffen: 19 gehen mit App-Daten, 41 fallen weg.

## E. Vorschlag

1. **Sofort, technisch (vor dem ersten fremden Betreiber):** Sessions aus Garmin Connect bleiben beim eigenen Betreiber
   (Stufe 5 ja, Stufe 1/2/Events/Relay an Fremde nein). Empfangsseitig `verknuepfung` mit Garmin-Geraet ablehnen.
2. **Kennzeichnung:** „Garmin [Geraet]" beim Empfaenger in Listen und Session-Kopf statt nur in den Details; in die
   Formbilder ein kleiner Schriftzug. Netzvereinbarung: Empfaenger muss die Kennzeichnung erhalten.
3. **Schriftlich bei Garmin anfragen** (Connect IQ: Developer-Kontaktformular; GCDP: connect-support@developer.garmin.com):
   - CIQ: Ist von unserer App selbst aufgezeichnetes GPS/Sensor-Material „data you receive from Garmin" im Sinn von
     I.d (iii)? Darf es mit ausdruecklicher Zustimmung des Fahrers an andere Betreiber eines offenen Netzes gehen?
   - GCDP: Antrag auf schriftliche Genehmigung nach 5.2 (o) fuer die Weitergabe an Netz-Knoten mit Zustimmung, Kennzeichnung
     und Loeschweitergabe; gleichzeitig Meldung nach 5.1 (n) und 6.6 sowie Nennung von node3 als Ersatz-Server.
4. Bis zur Antwort: App-Aufnahmen nach Lesart 1 weiter teilen (mit Zustimmung und Kennzeichnung), Garmin-Connect-Importe
   nicht.

## F. Was Garmin ueberhaupt verbieten kann (Ueberlegung 11.12.2026, keine Rechtsberatung)

**Woher das Verbot kommt:** nur aus dem Vertrag (GCDP), nicht aus einem Recht an den Daten. GCDP 4.3 beansprucht Eigentum an
API und Marken, nicht an End User Data; an Fakten (Startzeit, Strecke, Tempo) gibt es kein Urheberrecht. Der Vertrag bindet
nur uns als Lizenznehmer, nicht den Fahrer. Folge eines Verstosses: Vertrag endet automatisch (9.5), Schluessel weg — fuer
**alle** Fahrer endet der Garmin-Connect-Import; dazu Anwaltskosten/Unterlassung (16.11, Schiedsort New York, New Yorker
Recht 16.12).

**Wie weit der Wortlaut reicht:**
- 4.1(b): Daten aus der API nur „to format, display, and use such data in Licensee Applications" — Licensee Applications
  sind nur Anwendungen, die wir entwickeln **und besitzen**. Ein fremder Knoten ist das nicht, auch mit unserem Code.
- 5.2(o): Gegenstand ist „the API or any features or functionality of the API"; als Beispiel eine eigene Schnittstelle, die
  End User Data an nicht genehmigte Dritte liefert. End User Data = was zum/vom Garmin-Connect-Konto uebertragen wird.
  Eine enge Lesart (eigene Kennzahlen sind keine weitergereichte API-Funktion) waere vertretbar, aber Garmin hat am
  09.12. fuer genau unsere Beschreibung (Stufe 1 und 2) „not approved under 5.2(o)" geantwortet, und die Definition
  „Personal Data" nimmt abgeleitete Werte ausdruecklich mit.
- Nicht erfasst: Felder, die gar nicht aus Garmin kommen (Anzeigename, Land, Bild, Ausruestung, Bildunterschrift, Likes).

**Grenzen durch Gesetz:**
- **DSGVO Art. 20 / eigener Export:** Laedt der Fahrer seine FIT-Datei selbst hoch, kam sie nicht ueber die API — der
  Vertrag greift nicht (so schon E0: `fit-…` zaehlt nicht als Garmin Connect).
- **Data Act (VO 2023/2854), Art. 4/5:** Der Fahrer kann von Garmin als Dateninhaber verlangen, Produktdaten der Uhr an
  einen Dritten seiner Wahl zu geben. Fuer so erhaltene Daten gilt nicht die GCDP, sondern Art. 6 — und Art. 6(2)(c)
  erlaubt die Weitergabe an weitere Dritte „on the basis of a contract with the user" (plus Geschaeftsgeheimnis-Schutz,
  nie an Gatekeeper, nicht fuer ein Konkurrenzprodukt zur Uhr). Ein federationsweites Teilen mit Zustimmung des Fahrers
  passt dazu. Praktisch bietet Garmin dafuer bisher keinen bekannten Weg an; ein Plattform-Anbieter klagt seit 11/2026 in
  Kalifornien u. a. mit dieser Begruendung gegen Garmin (eigene Darstellung des Klaegers, offen).
- **Data Act Art. 13 (unfaire Klauseln B2B):** einseitig gestellte Datenklauseln sind unverbindlich, wenn sie „grossly
  deviate from good commercial practice". Die Vermutungsliste (Abs. 5 c) betrifft Daten, die die belastete Partei selbst
  bereitstellt oder erzeugt — passt auf API-Daten von Garmin kaum. Ungeprueft: Uebergangsregeln, Durchsetzbarkeit gegen
  New Yorker Recht/Schiedsklausel.

**Ergebnis:** Fuer Daten aus der API kann Garmin die Weitergabe vertraglich verbieten und hat es getan; ein Bruch kostet den
Import fuer alle. Nicht verbieten kann Garmin: Daten aus unserer Uhren-App (CIQ, Lesart 1, eigene Frage), Dateien, die der
Fahrer selbst hochlaedt, Felder ohne Garmin-Herkunft, und (rechtlich) Daten, die ueber den Data-Act-Weg kommen.
