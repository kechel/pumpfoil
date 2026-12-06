# watch-fed — Federation-Fork der Garmin-App (20.11.2026)

**EINGEFROREN (Jan, 20.11.2026):** Prototyp fuer den Emulator. Keine weitere Arbeit, keine Uebernahmen aus watch/, kein
Store — erst wenn ein Kunde Uhren-Branding bestellt. Bis dahin bleiben die Uhren-Apps im pumpfoil.org-Design.

Kopie von `watch/` (Stand in `PUMPFOIL_STAND`), damit die Store-App unberuehrt bleibt. **Nicht im Store, nicht in
`watch/bin`** (Live-Auslieferung). Code fliesst nur `watch/` -> `watch-fed/` (`pumpfoil-uebernehmen.sh`), nie zurueck.

Jan, 20.11.2026: „die uhren-apps sollten … nach start _immer_ nur den pairing code in einer neutralen farbe anzeigen und
die gesamte funktionalitaet erst _nach_ dem pairing freigeschaltet werden … dafuer waere es 'verkaufbar'".

Server-Gegenstueck: `server/app/federation/uhr_kopplung.py` (Ablauf im Modulkopf), KONZEPT Abschnitt I.

## Unterschiede zu watch/ (im Code mit `FED` markiert)
- eigene App-ID, Name „Foil" (neutral), Version `1.0.104-fed`
- `FedKnoten.mc` ERZEUGT aus `server/app/federation/uhr_knoten.json`
  (`python3 scripts/federation/uhr_knoten_bauen.py --warten 1`): [Kennziffer, Instanz, Adresse]; zuerst wartet die Uhr
  bei `--warten`, bei Fehlern beim naechsten Eintrag
- `Fed.mc`: Heimat (Application.Storage), Warteknoten, Geheimnis + SHA-256, `FedKopplung` (Abholen, Auftritt —
  eigene Klasse wegen der 253-Member-Grenze von SessionRecorder)
- `FedStart.mc`: ungekoppelt NUR Code + Kennziffer, weiss/grau; kein GPS, keine Aufnahme, keine Einstellungen.
  ENTER = neuer Code, abgelaufener Code wird automatisch erneuert. Gekoppelt -> RecordView
- `SessionRecorder`: Kopplung ueber `/api/fed/uhr/init|poll`, Abholen bei der Heimat; `isPaired` = Token + Heimat;
  `start()`/Auto-Start nur gekoppelt; Vorwaerts-Kopplung (Code in den App-Einstellungen) aus
- `Config.baseUrl()` = Heimat (vorher Warteknoten); Titel Startbild/Menue = Name der Heimat, Farbe = ihr Akzent
  (nur Farb-Displays)

## Bauen / testen
    ./build.sh fenix7xpro          -> bin/foil-fed-fenix7xpro.prg (bin/ ist nicht im Repo)
Im Simulator: Code `XXXXXX-1` erscheint (wartet bei node1). Einloesen auf node1 (gleicher Knoten) oder auf einem
anderen Knoten (z. B. node2, Konto › Uhr verbinden) -> die Uhr holt ihr Token bei der Heimat und zeigt deren Namen.
Simulierte Uhren ohne Simulator: `scripts/federation/uhr_kopplung_sim.py`.

## Offen
Ausweichen bei Ausfall der Heimat (Zwilling > Backup > andere; Server-Teil `ausweich.py` steht), Logo der Heimat,
signierte Listen-Updates auf der Uhr, Event-Anzeige; uebrige Plattformen.
