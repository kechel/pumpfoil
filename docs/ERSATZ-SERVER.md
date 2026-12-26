# Ersatz-Server für Uploads (Uhren und Handy-Brücken)

Stand 01.12.2026 — Vorgabe, noch in keiner App gebaut. Jan: „per config dynamisch, aber 100 % transparent auf den
Uhren, einfach nur im Hintergrund, und vielleicht auch erst wenn der Hauptserver wirklich nicht erreichbar ist mehrmals
und gleichzeitig der Ausweichserver schon erreichbar ist, also nicht aus Versehen umschalten nur weil Internet gar nicht
geht". Erste echte Funktionsänderung in den Live-Uhren-Releases seit der Regel „Uhren-Apps nicht ausbauen".

## Wie die App davon erfährt

Die App fragt die Konfiguration wie bisher ab und hängt **`fb=1`** an (`/api/devices/config?…&fb=1`) — nach dem Muster
von `sp=1`. Nur dann kann der Server ein Feld `fb` mitschicken; ältere Fassungen fragen nie danach und bekommen nichts
Neues. Fehlt `fb` in der Antwort, verhält sich die App genau wie heute.

```json
"fb": {
  "u": ["https://ersatz.example/api/…"],       // Basisadressen, ersetzen ".../api/ingest" beim Upload
  "c": ["https://ersatz.example/api/health"],  // je Ersatz: Erreichbarkeit pruefen (GET, 200 = erreichbar)
  "k": "X-…",                                   // Name einer Kopfzeile …
  "v": "…"                                      // … und ihr Wert; bei JEDEM Aufruf an einen Ersatz mitschicken
}
```

- Die Endungen bleiben gleich: `/session/<uuid>/status`, `/session`, `/session/<uuid>/chunk`, `/session/<uuid>/chunks`,
  `/session/<uuid>/complete`.
  Der Ersatz antwortet wie der Hauptserver (gleiche Quittungen), die App darf danach wie gewohnt löschen.
- `fb` **dauerhaft speichern** (über App-Starts hinweg) — ist der Hauptserver weg, kommt auch keine neue
  Konfiguration. Ersetzt bzw. gelöscht wird es erst, wenn der Hauptserver wieder eine Konfiguration liefert (mit bzw.
  ohne `fb`). Höchstens 3 Einträge.
- Nicht anzeigen, nicht einstellbar, keine Meldung an den Nutzer.

## Wann ausgewichen wird

Als Fehlschlag zählt: Netzfehler, Zeitüberschreitung oder HTTP 5xx — **nicht** 4xx (die beantwortet der Hauptserver,
er lebt). Die App speichert den **Zeitpunkt des ersten Fehlschlags der laufenden Serie** dauerhaft; jeder Erfolg beim
Hauptserver löscht ihn. Uhren-Apps sind oft nur kurz offen — die 10 Minuten zählen deshalb über App-Starts hinweg.

Ausgewichen wird nur, wenn **alles** gilt, in dieser Reihenfolge geprüft:
1. Die Fehlschlag-Serie läuft seit **mindestens 10 Minuten** (auch aus einem früheren App-Lauf).
2. Ein Ersatz antwortet **gerade jetzt** auf `c` mit 200 (kurze Wartezeit, ~5 s) — antwortet keiner, fehlt meist das
   Netz: sofort aufhören wie heute, ohne zu warten.
3. Der Hauptserver scheitert **nach etwa 30 Sekunden noch einmal**.

Beispiel: Uhr nach 1 h wieder geöffnet, Hauptserver noch weg → zwei Versuche (~30 s), Ersatz antwortet → Upload dort,
nach etwa einer Minute. Hauptserver erst seit 2 min weg → kein Ausweichen, weiter wie heute.

Antwortet weder Hauptserver noch Ersatz, fehlt das Netz: **nicht** umschalten, weiter wie heute warten.

- **Angefangene Uploads fangen beim Ersatz von vorn an** (Jan, 01.12.2026): Stand abfragen (`/status` — beim Ersatz
  `none`), Start (`/session` mit denselben Daten), dann **alle Teile, die die App noch hat**, dann `/complete`. Was der
  Hauptserver schon quittiert hat und die App deshalb gelöscht hat, fehlt nicht: der Ersatz liefert seine Teile dem
  Hauptserver nach, der fügt beides zusammen (Teile idempotent je Index, doppelte sind harmlos). So arbeitet der
  Garmin-Uploader ohnehin (Stand -> Start -> Fehlendes).
- Schickt eine App doch nur einen einzelnen Teil oder den Abschluss an den Ersatz (ohne Start), nimmt der Ersatz ihn
  als Fortsetzung an — Sicherheitsnetz, nicht der Normalweg.
- Zurück: bei jedem neuen Upload zuerst wieder den Hauptserver versuchen; sein erster Erfolg beendet die Serie.
- Hat ein Ersatz in diesem App-Lauf schon angenommen (nur im Speicher), gehen die folgenden Aufrufe 10 min lang ohne
  erneute Prüfung und ohne die 30-s-Wartezeit direkt dorthin — nach dem üblichen ersten Versuch beim Hauptserver. Eine
  lange Session hat viele Teile, sonst kostete jeder ~50 s. Antwortet der Ersatz nicht mehr: Abkürzung aus.
- Die Konfiguration selbst (`/api/devices/config`), Kopplung und alles andere gehen NUR an den Hauptserver.

## Wo es gebaut werden muss

| Upload läuft über | Code | Bemerkung |
|---|---|---|
| Garmin-Uhr | `watch/source/Uploader.mc`, `Ersatz.mc`, `SessionRecorder.mc` | **gebaut 01.12.2026** (nur VOLL/ENG, kompiliert; +2,1–2,5 KB Code; Garmin-Minimal byte-gleich). Nicht im Simulator getestet. Die ~30 s liefert der vorhandene RetryWatch (3/10/30 s) |
| Wear-OS-Uhr | `android/wear/…/Api.kt`, `ErsatzServer.kt` | **gebaut 01.12.2026** (kompiliert, Tests grün, nicht auf Gerät getestet) |
| Apple Watch / iPhone | `watch-apple/Sources/Api.swift`, `Sources-iOS/PhoneStore.swift`, je `ErsatzServer.swift` | **gebaut 01.12.2026** (nur `swiftc -parse` + Typecheck des Helfers auf Linux; Xcode-Build steht aus) |
| Android-Handy (Recorder + Brücken Huawei Lite, Suunto) | `android/app/…/Ingest.kt`, `ErsatzServer.kt` | **gebaut 01.12.2026** (kompiliert, nicht auf Geräten getestet); deckt Huawei GT/Fit/D ohne Änderung an der Uhr ab |
| iPhone-Brücken (Huawei, Suunto) | `watch-apple/Sources-iOS/HuaweiBruecke.swift`, `SuuntoBruecke.swift` | **gebaut 01.12.2026** (wie oben) |
| Amazfit (Zepp) | `watch-zepp/app-side/index.js`, `ersatz.js` (Handy-Seite) | **gebaut 01.12.2026** (Node-Tests grün; `zeus build` nur auf Jans Mac — erster relativer Import auf der Handy-Seite) |
| Huawei Watch 5 (ArkTS) | `watch-huawei/arkts/…/Recorder.ets`, `Direkt.ets`, `Ersatz.ets` | **gebaut 01.12.2026** (Build + 84 Tests grün, nicht auf Uhr getestet). Mit `fb` blockiert eine gescheiterte Konfiguration den Upload nicht mehr (neuer Versuch in 5 min) |

Huawei Lite auf der Uhr selbst: nichts (lädt über die Handy-App). Suunto-Kompakt-Konfiguration: kein `fb`.

## Testen

pumpfoil.org schickt `fb` nie. Getestet wird mit einer Uhr, die an einem Testknoten gekoppelt ist, der einen passenden
Ersatz hat: Hauptserver anhalten, Aufnahme beenden, nach 10 min muss sie beim Ersatz landen und später beim
Hauptserver ankommen; mit Flugmodus darf nie umgeschaltet werden.

## Lesende Kopie (Web und Handy-Apps) — Vorgabe 01.12.2026

Jan: „Logins gehen, aber halt keinerlei Änderungen mit dem Read-only-Hinweis, also auch keine Likes, Kommentare,
Chats" — „der Loadbalancer soll davon nichts wissen, die PWA soll einfach genauso funktionieren".

**Server:** Eine lesende Instanz im Nur-Lese-Modus (`server/app/nurlesen.py`, `FOIL_NUR_LESEN=1`) liegt unter einer
Basisadresse `<r>` mit denselben Pfaden: `<r>/api/…`, `<r>/media/…`. Jede Antwort trägt `X-Nur-Lesen: <ISO-Zeit des
Datenstands>`; schreibende Aufrufe bekommen 503 mit `{"nur_lesen": true, "detail": …}` — nur `POST /api/auth/login`
(E-Mail + Passwort) geht. Anmelden über Google/Facebook/Apple geht dort nicht. CORS erlaubt die Herkunft des
Hauptservers. Die Anmeldung (Bearer-Token) des Hauptservers gilt dort weiter.

**Woher `<r>` kommt:** `GET /api/ersatz-lesen` am Hauptserver (ohne Anmeldung) → `{"lesen": ["https://…", …]}`
(höchstens 3, nur https; leer = nichts zu tun). Abrufen beim App-Start und dann höchstens alle 6 h, solange der
Hauptserver antwortet; dauerhaft merken; bei leerer Liste vergessen.

**Wann auf die Kopie geschaltet wird** (lockerer als beim Upload, weil Lesen nichts kaputt machen kann):
- Der Hauptserver scheitert bei **zwei Anfragen im Abstand von mindestens 10 s** (Netzfehler, Zeitüberschreitung,
  HTTP 5xx — nicht 4xx), er antwortet **auch auf die Gegenprobe** `GET /api/health?db=1` nicht mit 200 (seit
  26.12.2026: nach einer Pause im Hintergrund scheitern eingefrorene Anfragen des Handys, obwohl er läuft; `db=1` prüft
  die Datenbank mit, ohne den Parameter antwortet der Endpunkt immer 200) UND die Kopie antwortet auf `<r>/api/health` mit 200 (~5 s Wartezeit). Antwortet auch die
  Kopie nicht, fehlt das Netz: nichts umschalten.
- Auf der Kopie: alle Lese-Anfragen (`/api/…` GET, `/media/…`) gehen an `<r>` + derselbe Pfad, mit derselben
  Anmeldung. Uploads der Uhren/Recorder laufen weiter nach den Upload-Regeln oben.
- Zurück: jede Minute `GET <Hauptserver>/api/health?db=1`; antwortet er mit 200, sofort zurück auf den Hauptserver.

**Was der Nutzer sieht:**
- Solange Antworten `X-Nur-Lesen` tragen: schmale Leiste oben, Text (alle Sprachen, Mundarten mit):
  „{host} ist gerade nicht erreichbar. Du siehst eine Kopie (Stand vor {min} Min.). Aufnahmen werden weiter
  hochgeladen; Liken, Kommentieren und Einstellungen gehen wieder, sobald {host} zurück ist." (`{host}` = Name des
  Hauptservers, z. B. pumpfoil.org; den Namen der Kopie nicht nennen.)
- Ein gesperrter Schreibversuch (503 mit `nur_lesen`): kurzer Hinweis „Gerade nur lesend — das geht wieder, sobald
  {host} zurück ist." statt einer Fehlermeldung. Schreibende Knöpfe dürfen sichtbar bleiben.
- Anmeldeseite auf der Kopie: Google/Facebook/Apple ausblenden, Hinweis „Anmelden mit Google, Facebook oder Apple geht
  gerade nicht — bitte mit E-Mail und Passwort."

**Web (PWA):** Die Umschaltung sitzt im Service Worker (eigenes Skript per `importScripts`, wie `push-sw.js`):
- **Nur im Kopie-Modus antwortet er selbst:** Er beantwortet dann die gleichen Herkunfts-Anfragen `/api/…` und
  `/media/…`, indem er bei `<r>` holt. Schreibende Anfragen beantwortet er dann lokal mit 503 `{"nur_lesen": true}`.
- **Sonst lässt er Workbox in Ruhe** (Caching wie bisher).
- **Fehlschläge** meldet die Seite dem Service Worker (`postMessage`), und den Modus meldet er den Seiten zurück.
- **Zustand:** `<r>` und der Modus liegen in der Cache Storage, weil `localStorage` im Service Worker fehlt.
- **CSP:** Der Server nimmt die Herkunft von `<r>` in `connect-src` auf (`nurlesen.csp_herkuenfte`); das gilt auch für
  `sw.js`.
- **CSP des Service Workers:** Er behält die CSP seiner Installation. Damit neue Kopie-Adressen ankommen, hängt der
  Server an `sw.js` einen Kommentar `// lesende-kopien:<Kennung der Adressen>` (nur bei nicht-leerer Liste) — ändert
  sich die Liste, ändert sich `sw.js`, und der Browser installiert ihn beim nächsten Update-Check neu, ohne Versionssprung.
- **Grenze:** Wer die App nie geöffnet hat, kommt nicht hin.

**Gebaut 01.12.2026** (ohne echte Kopie für pumpfoil.org; Ende-zu-Ende nur Server im Testnetz geprüft):
- Web: `web/public/kopie-sw.js`, `src/lib/lesendeKopie.ts`, `src/components/KopieHinweise.tsx`, Login; Test
  `npm run test:kopie`. Kaltstart: bis der SW seinen Zustand gelesen hat, fängt er nur Anfragen mit `X-Foil-Kopie: 1`
  ab (setzt die Seite im Kopie-Modus). GET ohne Antwort nach 20 s zählt als Fehlschlag.
- Android: `LesendeKopie.kt` (Regel + Coil-Umleitung der Bilder), `Api.kt`, Leiste in `MainActivity`; `KopieRegelTest`.
- iOS: `Sources-iOS/Lesekopie.swift`, `LocLesekopie.swift`, alle Aufrufe in `Api.swift` u. a.; Xcode-Build steht aus.
- Offen: Stand unbekannt (`X-Nur-Lesen: 1`) zeigt „?" Minuten; Übersetzungen der Apps nicht gegengelesen.

## Reiner Ersatzserver: Live-Kopie mit einem Schalter (22.12.2026)

Ein Ersatzserver ist kein Federation-Partner mehr: keine eigene Datenbank, kein Abgleich der Stufen 1/2. Er ist unter
seiner eigenen Adresse die **nur lesende Live-Kopie** des Originals (Postgres-Standby per WAL, Dateien im 30-s-Takt).
Schreibendes ist gesperrt, neu anmelden können sich nur Admins (E-Mail + Passwort); wer beim Original schon angemeldet
ist, liest bei dessen Ausfall über die gemerkte Adresse `<Ersatz>/ersatz-lesen` weiter. `/fed/…` antwortet 404, weil die
Kopie die Identität des Originals trägt. Uhren-Uploads nimmt sie nicht an — die Uhren behalten ihre Aufnahmen und laden
hoch, sobald das Original (oder der umgeschaltete Ersatz) wieder da ist.

- **Original, `server/.env`:** `FED_HOTSWAP_ERSATZ=<instanz>|https://<adresse>|<öffentlicher Schlüssel des Ersatzes>`
- **Ersatz, `server/.env`:** `FED_HOTSWAP_ORIGINAL=<instanz>|https://<adresse>|<öffentlicher Schlüssel des Originals>` und
  `HOTSWAP_MODUS=kopie`; einmalig `hotswap-helfer.sh modus-einrichten`.

**Umschalten im Ernstfall:**
1. Original anhalten (`foil-server`, und dort `foil-fed-abgleich.timer`, `foil-hotswap.timer`, `foil-account-sync.timer` aus).
2. Auf dem Ersatz `HOTSWAP_MODUS=original` setzen und `systemctl restart foil-node`. Das befördert die Datenbank, startet
   die App schreibend mit der Umgebung des Originals und schaltet die Zeitgeber ein. Antwortet das Original noch, wird
   verweigert und die Kopie bleibt (`journalctl -u foil-node`).
3. DNS umstellen.

**Zurück:** Nach dem Befördern ist der Ersatz das Original, seine Datenbank wird nie mehr überschrieben (Datei
`befoerdert` im Ersatz-Verzeichnis). Soll er wieder Kopie werden, müssen die inzwischen neuen Daten erst zum anderen
Server; danach `HOTSWAP_MODUS=kopie`, die Datei `befoerdert` löschen, in `stand.json` den Eintrag `basis_eingespielt`
entfernen — dann holt er eine neue Grundkopie.

**Programmstand (22.12.2026):** `deploy/ersatz-code-abgleich.sh` (Zeitgeber `foil-ersatz-code`, alle 5 min) spiegelt Web,
Garmin-Dateien, Skripte, Server-Code und die Python-Pakete in denselben Versionen; Server-Code immer nur in dem Stand, mit dem
`foil-server` gerade läuft. Ziel: `ERSATZ_SSH` in `server/.env`. `node-deploy.sh` verweigert reine Ersatzserver.

**Noch nicht geprobt:** das Umschalten selbst. Auf dem Ersatz gibt es keine Backups.
