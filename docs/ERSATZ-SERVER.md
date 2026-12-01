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

- Die Endungen bleiben gleich: `/session`, `/session/<uuid>/chunk`, `/session/<uuid>/chunks`, `/session/<uuid>/complete`.
  Der Ersatz antwortet wie der Hauptserver (gleiche Quittungen), die App darf danach wie gewohnt löschen.
- `fb` bei jedem Abruf der Konfiguration neu übernehmen (Liste kann sich ändern oder wegfallen); ohne `fb` sofort
  vergessen. Höchstens 3 Einträge.
- Nicht anzeigen, nicht einstellbar, keine Meldung an den Nutzer.

## Wann ausgewichen wird

Nur wenn **beides** gilt:
1. Der Hauptserver war bei **mindestens 3 aufeinanderfolgenden Versuchen über mindestens 10 Minuten** nicht erreichbar
   (Netzfehler, Zeitüberschreitung oder HTTP 5xx — **nicht** 4xx: die beantwortet der Hauptserver, er lebt).
2. Ein Ersatz antwortet **gerade jetzt** auf `c` mit 200.

Antwortet weder Hauptserver noch Ersatz, fehlt das Netz: **nicht** umschalten, weiter wie heute warten.

- Eine angefangene Aufnahme bleibt beim Server, bei dem ihr Start (`/session`) quittiert wurde; Ausweichen gilt
  nur für Aufnahmen, deren Start beim Hauptserver nicht durchkam, oder für den Rest, wenn der Hauptserver auch nach
  dem Start wiederholt ausfällt (dann ab `/session` beim Ersatz neu — der Ersatz liefert sie dem Hauptserver nach,
  doppelte Chunks sind dort harmlos).
- Zurück: bei jedem neuen Upload zuerst wieder den Hauptserver versuchen. Nichts merken über den App-Start hinaus.
- Die Konfiguration selbst (`/api/devices/config`), Kopplung und alles andere gehen NUR an den Hauptserver.

## Wo es gebaut werden muss

| Upload läuft über | Code | Bemerkung |
|---|---|---|
| Garmin-Uhr | `watch/source/Uploader.mc` | Garmin-Minimal (96 KB, `min=1`) bekommt `fb` nie — dort weglassen |
| Wear-OS-Uhr | `android/wear/…/Api.kt` | |
| Apple Watch / iPhone | `watch-apple/Sources/Api.swift`, `Sources-iOS/PhoneStore.swift` | |
| Android-Handy (Recorder + Brücken Huawei Lite, Suunto) | `android/app/…/Ingest.kt` | deckt Huawei GT/Fit/D ohne Änderung an der Uhr ab |
| iPhone-Brücken (Huawei, Suunto) | `watch-apple/Sources-iOS/HuaweiBruecke.swift`, `SuuntoBruecke.swift` | |
| Amazfit (Zepp) | `watch-zepp/app-side/index.js` (Handy-Seite) | |
| Huawei Watch 5 (ArkTS) | `watch-huawei/arkts/…/Kern.ets`, `Recorder.ets` | |

Huawei Lite auf der Uhr selbst: nichts (lädt über die Handy-App). Suunto-Kompakt-Konfiguration: kein `fb`.

## Testen

pumpfoil.org schickt `fb` nie. Getestet wird mit einer Uhr, die an einem Testknoten gekoppelt ist, der einen passenden
Ersatz hat: Hauptserver anhalten, Aufnahme beenden, nach 10 min muss sie beim Ersatz landen und später beim
Hauptserver ankommen; mit Flugmodus darf nie umgeschaltet werden.
