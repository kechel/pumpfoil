using Toybox.ActivityRecording;
using Toybox.Position;
using Toybox.Sensor;
using Toybox.SensorLogging;
using Toybox.Activity;
using Toybox.System;
using Toybox.Application.Storage;
using Toybox.Lang;
using Toybox.Time;
using Toybox.Math;
using Toybox.Attention;
using Toybox.Communications;
using Toybox.WatchUi;
using Toybox.PersistedContent;

// Kern der Aufzeichnung: FIT-Session (mit SensorLogger -> synct zu Garmin Connect)
// PLUS eigener Roh-Puffer (GPS 1 Hz + Accel ~25 Hz als int16), der gechunkt und
// persistent in Storage abgelegt wird, bis er vom Server bestätigt ist.
//
// Skelett: Konstanten/Frequenzen unten ggf. on-device anpassen (Max-Sample-Rate,
// Chunkgröße vs. BLE-Limit, Akku).
class SessionRecorder {

    // --- Konstanten ---
    // Phasen des Lauf-Canary (s. _runCanaryRead). Bewusst grob: sie sollen sagen, WO gesucht
    // werden muss. Die Zahlen gehen so an den Server und stehen dort in `crash_phase`.
    const PHASE_BOOT = 1;      // App-Start: Config/Layout/Sync — die gefaehrlichste Phase
    const PHASE_IDLE = 2;      // Start-Screen steht, nichts laeuft
    const PHASE_RECORD = 3;    // Aufnahme
    const PHASE_UPLOAD = 4;    // Upload im Vordergrund

    const ACCEL_HZ = 25;
    const ACCEL_HZ_LITE = 10;   // sparsamer Modus für speicherarme Uhren (z. B. Forerunner 55)
    const ACCEL_SCALE = 2048;        // int16 pro 1 g
    // Größere Chunks = weniger BLE-Round-Trips = schnellerer Upload (Garmin lädt sequenziell
    // über die Handy-Bridge). 60 s Accel -> ~12 KB base64/Chunk. TEST: falls makeWebRequest die
    // größere Payload auf echten Uhren zuverlässig schluckt, hier bleiben; sonst zurück auf 750.
    // Bestehende Retries/Reconnect (3/10/30 s) fangen BT-Aussetzer weiterhin ab.
    const ACCEL_CHUNK_SAMPLES = 1500; // 60 s -> ~12 KB base64
    const GPS_CHUNK_SAMPLES = 120;    // 120 s (klein, halbiert die GPS-Round-Trips)
    const GPS_CHUNK_SAMPLES_LOWMEM = 30;   // ~1,2 KB statt ~5 KB am Stueck — s. _gpsChunkTarget()
    const SPEED_AVG_SAMPLES = 3;     // 3-s-Geschwindigkeit

    hidden var _fitSession;
    hidden var _sensorLogger;
    hidden var _recording = false;
    hidden var _paused = false;            // Aufnahme pausiert (Sensoren aus, FIT-Timer angehalten)
    hidden var _pausedMs = 0;              // aufsummierte Pausendauer -> _elapsedMs bleibt lückenlos
    hidden var _pauseStartedMs = 0;        // System.getTimer() beim Pausenbeginn
    hidden var _pauseBeiMs = 0;            // Session-ms (aktive Zeit) beim Pausenbeginn
    // Die Pausen dieser Aufnahme als [[session_ms, dauer_ms], …] — geht im /complete an den
    // Server. WOZU: unsere Zeitachse ist AKTIVE Zeit (_elapsedMs zieht _pausedMs ab, damit der
    // Stream lückenlos bleibt). Der Server kann daraus ohne diese Liste keine UHRZEIT machen und
    // zeigte Läufe nach einer Pause um die gesamte Pausendauer zu früh an (Nutzermeldung
    // 10.09.2026: ein Lauf um 10:00 stand als 09:08 in der Tabelle).
    hidden var _pauseListe = [];

    hidden var _sessionUuid;
    hidden var _startedAt;
    hidden var _chunkIndex = 0;      // fortlaufender Chunk-Index (gps & accel getrennt gezählt)
    hidden var _burstRing = new [15];   // BURST_WIN; Rohwerte der letzten 15 s (Max-Saeuberung)
    hidden var _burstPos = 0;
    // Die gesaeuberten Werte der letzten 3 Ticks [0..2] und ihr Median [3]. Wichtig: _maxKandidat() darf pro Tick
    // nur EINMAL laufen — jeder Aufruf schiebt in den 15-s-Ring, zwei Aufrufe halbieren also das Fenster.
    // V-max wie der Server (Jan 10.11.2026): Maximum der 3-s-Median-Kurve, nur in Laeufen (gps.py _seg_fields). Bis
    // 1.0.x stand hier der hoechste 1-s-Wert der ganzen Aufnahme — Garmin im Median 1,7 km/h ueber dem Server, 28 %
    // der Sessions mehr als 3 km/h (2311 Sessions seit 01.08., scripts/uhr-vmax-messen.py). Ein Array statt neuer
    // Felder: SessionRecorder steht an der Grenze von 253 Membern (128-KB-Builds).
    hidden var _spdMaxClean as Lang.Array<Lang.Float> = [0.0, 0.0, 0.0, 0.0];
    hidden var _minSpeedSeitEnde = 99.0;   // kleinster Speed seit dem letzten Lauf-Ende
    hidden var _runIstFortsetzung = false; // laufender Lauf setzt den vorigen fort -> nicht zaehlen
    hidden var _lastRunStartMs = 0;        // Start des zuletzt beendeten Laufs (fuer Fortsetzungen)
    hidden var _lastRunStartDist = 0.0;
    hidden var _accelChunkIndex = 0;
    // Startzeit je Accel-Chunk (Index -> ms seit Session-Start, gleiche Basis wie GPS-t_ms).
    // Grundlage der EXAKTEN Accel-Zeitachse am Server (timebase.py, "exact_chunks") — bisher
    // musste er die Rate schaetzen, bei abweichender Realrate driftete die Achse um Minuten
    // (Session A: 6 min bei 5,7 % Abweichung). EIN Woerterbuch im state_-Dict, KEIN Extra-Key je (Fall 2026-08-01-y)
    // Chunk (Object-Store auf 96-KB-Uhren ist knapp). Deckel s. _flushAccel.
    hidden var _accelT0 = {};
    hidden var _accelBufT0 = null;   // ms-Zeit des ERSTEN Samples im aktuellen Puffer
    hidden var _gpsChunkIndex = 0;

    // Roh-Puffer
    hidden var _accelBuf;            // ByteArray (int16 LE, interleaved x,y,z)
    hidden var _accelCount = 0;
    hidden var _accelOn = false;     // Roh-Accel zur Laufzeit aktiv? (sonst GPS-only)
    hidden var _gpsBuf;              // Array von [t_ms, lat, lon, speed, hr, hacc]
    // Speicher-Sparen (_gpsPunkt, onAccel), EIN Feld: die Klasse liegt an der Grenze
    // von 253 Mitgliedern (monkeyc, Instinct 2). [Vorlauf-Punkte, letzte 3 Tempi, haelt (0/1), ein,
    // aus, nach, an (Schalter je Uhr aus /config, beim Start aus dem Cache gelesen),
    // Luecke gemeldet (meta accel_luecken), Accel-Vorlauf [[t0_ms, ByteArray, Samples], …],
    // gespeicherte Accel-Samples der Session (fuer Uploader.pendingKb, s. _saveState),
    // Chunk-Index -> Ende in ms (t1_ms, Ankunft des letzten Pakets; der Server erkennt daran die Luecken),
    // Zaehler fuers Ausduennen 25 -> 10 Hz (s. onAccel),
    // System.getTimer() der letzten Position (12), seit wann GPS schlecht ist (13, 0 = gut) — s. gpsPoor()]
    hidden var _gZ = [[], [], 0, 0, 0, 0, true, false, [], 0, {}, 0, 0, 0, 0];

    // Live-Stats
    hidden var _speedRing as Lang.Array<Lang.Float or Null> = new [SPEED_AVG_SAMPLES];
    hidden var _speedRingPos as Lang.Number = 0;
    hidden var _currentHr as Lang.Number or Null = null;
    hidden var _hasGpsFix = false;          // erst Ansichten zeigen, wenn GPS-Fix da ist
    // Live-GPS-Qualitaet (Position.QUALITY_*). Nutzer-Video 05.08.: Uhr zeigt 100,1 km/h (3s)
    // im STEHEN am Steg — Cold-Start-/Multipath-Doppler. Unter QUALITY_USABLE gelten Speeds
    // als unglaubwuerdig: Anzeige "--", Lauf-Erkennung/Alarm bekommen 0. Die ROHDATEN bleiben
    // ungefiltert (der Server hat eigene, gemessene Glitch-Filter — hAcc wird ja mitgesendet).
    hidden var _gpsQuality = 0;
    hidden var _gnssStufe = -1;             // aktive GNSS-Stufe (s. enableGps)
    hidden var _gnssBei = 0;                // Timer-ms beim Einschalten einer Stufe
    hidden var _gnssOk = false;             // schon ein Positions-Event bekommen?
    hidden var _maxSpdSeen = 0.0;           // eigener Max ueber die GEGATETEN Werte — Garmins
                                            // act.maxSpeed behielte den 100er-Glitch die ganze Session
    hidden var _syncTickCounter = 0;        // periodischer Live-Sync während der Aufnahme
    const SYNC_INTERVAL_S = 120;            // alle 2 min versuchen (wenn WLAN da)

    // Config (aus Settings)
    // Mehrere konfigurierbare Ansichten (Screens), je bis zu 3 Felder. Während der
    // Aufzeichnung mit UP/DOWN umschaltbar. Leere Screens (alle Felder aus) entfallen.
    var screens = [[Config.FIELD_SPEED3S, Config.FIELD_HR, Config.FIELD_NONE]];
    var colorByValue = false;   // Speed/Puls je nach Wert einfärben
    var autoStart = true;       // Aufnahme automatisch starten, wenn man losfährt (GPS)
    // "hold" (Default) = 2 s halten, "press" = ein kurzer Druck genuegt. Kommt aus dem PROFIL
    // (gilt fuer alle Uhren des Nutzers), nicht je Geraet. Anlass: auf manchen Garmin-Uhren ist
    // der lange Druck auf START mit „Mann ueber Bord" belegt — dort war unser Menue unerreichbar.
    var stopMode = "hold";
    // Aufzeichnungsmodus: "full" = Accel 25 Hz | "lite" = Accel 10 Hz (sparsam) |
    // "gps" = nur GPS (kein Roh-Accel) — für speicherarme Uhren (z. B. Forerunner 55).
    var recordMode = "full";
    // GNSS-Stufe (best|l1|two|gps), vom Server je Uhr gesetzt — s. enableGps. Voreinstellung
    // "best" = Verhalten seit 1.0.75; die Abstufungen darunter sparen Akku.
    var gnssMode = "best";
    // Aktivitätstyp der FIT-Session (Garmin-Connect-Kategorie): "surfing" = Surfen |
    // "openwater" = Freiwasserschwimmen. Von der Website konfigurierbar (via /config).
    var activityType = "surfing";
    // Update-Hinweis: Server meldet die neueste im IQ-Store freigegebene Version.
    var updateAvailable = false;     // neuere App-Version im Store verfügbar (aus /config)
    var updateHintUntilMs = 0;       // System.getTimer()-Zeit, bis der Hinweis eingeblendet wird
    hidden var _accelHz = ACCEL_HZ;  // tatsächlich genutzte Rate (für Meta/Server)
    hidden var _lowMem = null;       // Speicherarme Uhr (~96 KB)? null=noch nicht geprüft
    hidden var _accelTgt = null;     // Accel-Chunk-Zielgröße (kleiner auf ≤128-KB-Uhren)
    hidden var _gpsTgt = null;   // s. _gpsChunkTarget()
    hidden var _idleSpeed = 0.0; // letzte GPS-Geschwindigkeit im Idle (für Auto-Start)
    hidden var _autoStreak = 0;  // aufeinanderfolgende schnelle Idle-Ticks
    hidden var _idleTicks = 0;   // 1-Hz-Ticks auf dem Start-Screen (Auto-Start-Vorlauf)
    // Start-Screen vorne? Liegt ein Menue/eine Rueckfrage darueber (RecordView.onHide), startet Auto-Start NICHT
    // (Jan, 17.11.2026: „auto-start muss auch hier deaktiviert sein, ueberall im menue"). Vorher lief der Vorlauf
    // im Menue weiter — wer dort zu lange stand und losging, bekam eine Aufnahme unter dem Menue.
    var startVorne = false;
    // Web-Presets (Alarm An/Aus, Schwellen, Auto-Start) nur beim ERSTEN Config des App-Laufs in
    // die Live-Werte übernehmen; danach behält die Uhr die on-watch gemachten Änderungen (bis
    // App-Neustart). Der Cache wird immer mit dem Web-Wert aktualisiert -> Neustart = Preset.
    hidden var _presetsApplied = false;
    hidden var _foilChosen = false;   // Nutzer hat on-watch selbst eine Foil gewählt -> Default nie mehr setzen
    var alarmEnabled = false;
    var speedHighKmh = 0;
    var speedLowKmh = 0;
    var alarmPatternHigh = "short2";  // Muster beim Überschreiten der Max-Speed
    var alarmPatternLow = "long2";    // Muster beim Unterschreiten der Min-Speed
    var alarmRepeat = "once";         // "once" = einmalig | "continuous" = dauerhaft
    var alarmRepeatS = 5;             // bei "continuous": Abstand der Wiederholungen in s
    var alarmHrHigh = 0;              // Puls-Obergrenze in bpm (0 = aus)
    var alarmPatternHr = "short1";    // Muster beim Überschreiten der Puls-Grenze
    // Marken IM LAUF (Strecke/Zeit). Keine Grenzwerte, die man über- oder unterschreitet,
    // sondern Punkte, die man ERREICHT — Strecke und Zeit können nicht weniger werden.
    // Darum je ein eigener Modus ("once" = nur bei N | "every" = bei jedem Vielfachen) und
    // KEIN alarmRepeat/alarmRepeatS (Jan, 19.09.2026).
    var runDistM = 0;                 // Marke alle/bei N Metern im Lauf (0 = aus)
    var runDistMode = "once";
    var alarmPatternDist = "short1";
    var runTimeS = 0;                 // Marke alle/bei N Sekunden im Lauf (0 = aus)
    var runTimeMode = "once";
    var alarmPatternTime = "short2";
    var alarmDefault = "foil";        // Website-Vorwahl für die Uhr: "foil" = Standard-Foil | "fixed" = feste Werte
    var manualAlarm = false;          // true = Vibrationsalarm auf der Website aktiviert (Master-Schalter)
    var foils = [];                   // [{id,label,min,max}] für Foil-Auswahl beim Start
    var sessionFoilId = null;         // auf der Uhr gewähltes Foil (Server-ID) -> Metadaten + Auto-Schwellen; null = keine
    var activeAlarmLabel = "";        // angezeigter Foil-Name auf dem Start-Screen ("Foil: <name>")
    // Drei unabhängige Achsen: Foil (Metadaten, oben), alarmEnabled (An/Aus), alarmSource (Schwellen-Quelle).
    var alarmSource = "foil";         // "foil" = Schwellen aus gewählter Foil | "manual" = feste Min/Max (speedLow/HighKmh)
    // Off-Foil-Screen (Auto-Umschaltung, wenn gerade nicht gefoilt wird): Default
    // Lauf-Ende-Ansicht: kurz nach Lauf-Ende eingeblendet — Uhrzeit + letzter Lauf
    // (Distanz/Dauer). Per Website konfigurierbar.
    var offFoilView = [Config.FIELD_CLOCK, Config.FIELD_LAST_RUN_DISTANCE, Config.FIELD_LAST_RUN_DURATION];
    // Pausen-Ansicht: Standard, solange nicht on-foil (nach der kurzen Lauf-Ende-Ansicht).
    // Uhrzeit + Läufe der aktuellen Session + Puls. REC-Symbol bleibt dabei sichtbar.
    var pauseView = [Config.FIELD_CLOCK, Config.FIELD_RUN_COUNT, Config.FIELD_HR];
    // Wert-Skalen: je SECHS Grenzen = fuenf Zonen (Z1-unten … Z5-oben). Sie faerben BEIDES —
    // die Zahl (Schalter „Werte farbig", _speedColor/_hrColor) und die Grafiken in freien
    // Layouts. Bis 1.0.80 waren das zwei verschiedene Skalen: fest verdrahtete Stufen 12/16/20
    // km/h fuer die Zahl und die Alarmspanne fuer die Grafik — dieselbe Geschwindigkeit konnte
    // gruene Zahl und gelben Ring bedeuten. Doku: docs/COLOR-ZONES.md.
    //
    // Beide Zonen kommen aus dem PROFIL, nicht aus UserProfile.getHeartRateZones(): Wear OS und
    // watchOS haben keine Zonen-API, die Zahl muesste also ohnehin vom Server kommen — dann soll
    // sie auf ALLEN Plattformen aus derselben Quelle stammen.
    // NOTNAGEL fuer den allerersten Start ohne Config-Sync. Er folgt dem Profil-Vorschlag des
    // Servers ABSICHTLICH NICHT: sonst braeuchte jede Aenderung an einer Voreinstellung ein
    // Uhr-Release. Sobald /config einmal kam, gilt ohnehin die Zahl aus dem Profil.
    var hrZones = [95, 114, 133, 152, 171, 190];
    var speedZones = [8, 12, 16, 20, 24, 28];

    // Wie viel unser Puffer im Object Store fasst, in KB — vom Server (`/config`), 0 = unbekannt.
    // Connect IQ sagt es NICHT: `System.getSystemStats()` liefert RAM, ein `freeStorage` gibt es
    // nicht. Die Zahl ist deshalb GEMESSEN: laeuft der Store voll, schickt die Uhr ihr
    // Puffervolumen mit (`sf`/`kb`), der Server merkt es sich je Geraet und Modell und gibt es
    // hier zurueck. Geschlossener Kreis — die eigene Messung ist fuer dieses Geraet die Wahrheit.
    // Belegte Spanne der Flotte: 148…431 KB, quer ueber alle RAM-Klassen. Doku:
    // docs/WATCH-STORAGE.md.
    var storageBudgetKb = 0;

    // --- Dynamische Layouts (frei gestaltete Seiten, s. docs/setup-and-watch-layouts.md) ---
    // layoutsOn kommt vom Server (Gating: Gerät >= 512 KB, Modell unauffällig, Nutzer nicht
    // abgeschaltet) — aber nur als Voreinstellung; der On-Watch-Schalter sticht sie. pages ist die
    // Seitenliste: Eintrag = [0,a,b,c] (klassische 3-Feld-Seite) oder [1,bg,[elemente]].
    // Alles in EINEM Storage-Key (`layouts_config`), damit der Object Store nicht zerfasert.
    var layoutsOn = false;
    var pages = [];
    // F3: je Zustand ein SATZ Seiten (nicht mehr einer). offFoilPages gilt, solange die Aufnahme
    // läuft und gerade kein Lauf ist (inkl. Dümpeln); pausePages nur bei MANUELL pausierter
    // Aufnahme. Leer = die Uhr nimmt ihre klassische Einzel-Ansicht (offFoilView/pauseView).
    var offFoilPages = [];
    var pausePages = [];
    // Darf man in off_foil/pause auch durch die übrigen Seiten blättern? Server-Default AN, damit
    // niemand Seiten verliert, die er heute erreicht (Einwand Jan).
    var browseAll = true;
    // Dreizustand des On-Watch-Schalters (Storage „layouts_pref"): null = nie angefasst -> es gilt
    // `serverDefault`; true/false = Wille des Nutzers und sticht den Server.
    var layoutsPref = null;
    var serverDefault = false;        // Voreinstellung aus /config (`layoutsOn`)
    // Canary (Selbstheilung): beim Aufnahme-Start setzen, beim sauberen Ende löschen. Liegt das
    // Flag beim App-Start noch da, ist die letzte Aufnahme mit dynamischem Layout NICHT sauber
    // beendet worden -> diese Sitzung fährt statisch, der Start-Screen sagt es kurz, und der
    // nächste Config-Abruf meldet es dem Server (der zählt je Modell und schaltet es dort ab).
    var layoutCrash = false;          // letzte Session ist abgestürzt -> jetzt statisch
    var canaryPending = false;        // dem Server noch zu melden (?canary=1)
    var layoutHintUntilMs = 0;        // Start-Screen-Hinweis bis zu dieser Timer-Zeit
    // ZWEITE Marke, für den APP-START. Der Canary oben wird erst beim Aufnahme-Start scharf
    // gemacht — stirbt die App schon beim Start (Layout aus dem Cache anwenden oder erstes Bild
    // zeichnen), konnte sich das nie melden: die Uhr kam nie dazu, etwas zu setzen, und der
    // Server lieferte unbeirrt dasselbe Layout weiter. Für den Nutzer heißt das „IQ!" beim
    // Öffnen, und Löschen samt Neuinstallation hilft nicht, weil die Konfiguration vom Server
    // kommt. Diese Marke liegt vom Anwenden bis zum ersten fertigen Bild.
    var bootCanaryOpen = false;

    var stopped = false;              // true nach Stopp&Speichern -> Erfolgs-Screen
    // Wann der Erfolgs-Screen erschienen ist. Er blieb bisher stehen, bis der Nutzer BACK drueckte
    // oder eine neue Aufnahme startete — auf einer Uhr, die man beim Rausgehen aus dem Wasser
    // wegsteckt, ist das der falsche Endzustand. Nach STOPPED_AUTO_BACK_MS geht die App von
    // selbst auf den Start-Screen zurueck (dort stehen GPS-Status, wartende Uploads, Menue).
    var stoppedAtMs = 0;
    const STOPPED_AUTO_BACK_MS = 10000;
    var storageFull = false;          // true, wenn eine Storage-Schreiboperation scheiterte (Object-Store voll)
    // Verworfene ROHDATEN-Chunks dieser Aufnahme. Bis 1.0.75 passierte das STUMM: bei vollem
    // Store wirft _flushGps/_flushAccel den Puffer weg, damit der Speicher nicht ueberlaeuft —
    // der Nutzer sah davon nichts und hatte hinterher eine Session mit einem einzigen Lauf
    // (belegt 13.08. bei zwei Instinct-2-Nutzern: 54-min-Session, ein Chunk mit 74 s uebrig).
    // Jetzt sichtbar im Aufnahme-Screen, damit man noch reagieren kann.
    var storageDropped = 0;
    // Dem Server noch zu melden: Store war voll, bei diesem gepufferten Volumen. Wird beim
    // App-Start aus dem Storage gelesen (der Fehlschlag passiert NACH dem Config-Abruf, also erst
    // beim naechsten Start meldbar) und erst nach bestaetigter Antwort geloescht.
    var storageFullPending = false;
    var storageFullKb = 0;
    // Lauf-Canary (s. _runCanaryRead): in welcher Phase der letzte Lauf gestorben ist, und ob
    // das dem Server noch zu melden ist. Phasen bewusst grob — sie sollen sagen, WO man suchen
    // muss, nicht was genau passiert ist.
    var crashPending = false;
    var crashPhase = 0;
    hidden var _runPhase = 0;
    hidden var _sfNoted = false;      // in diesem App-Lauf schon gemeldet (Bremse, s. _noteStorageFull)

    // --- Reverse-Pairing (Uhr zeigt Code -> auf pumpfoil.org eingeben) ---
    var pairCode = "";                // auf der Uhr angezeigter Code
    var pairStatus = "";              // Status-Text auf dem Verbinden-Screen
    var pairing = false;              // Re-Pair-Versuch läuft -> PairView zeigt Status/Fehler (auch wenn noch gepairt)
    hidden var _claimToken = "";
    hidden var _pairPollCtr = 0;

    // --- On-Watch-Lauferkennung (Live-Näherung, GPS-Speed) ---
    // Bewusst simpel: Hysterese + Dwell auf dem 3-s-Speed. Der Server bleibt mit
    // Accel-ML die Wahrheit für die Auswertung; das hier dient dem Live-Feedback.
    const RUN_ENTER_MPS = 2.8;   // ~10 km/h: Lauf-Start
    const RUN_EXIT_MPS = 2.5;    // ~9 km/h: darunter -> Lauf-Ende (Hysterese)
    const RUN_ENTER_DWELL = 4;   // s anhaltend -> foilend (bewusst träge: Waten/Steg-Gang
                                 // soll keinen Phantom-Lauf samt Datenansicht auslösen)
    const RUN_EXIT_DWELL = 3;    // s anhaltend langsam -> Lauf-Ende
    // Nach einem Lauf-Ende Sperre, bevor ein neuer Lauf starten darf. Fängt das
    // Zurückschwimmen/Waten/zum-Steg-Laufen direkt nach dem Absteigen ab (GPS-Speed-Spikes
    // der nassen Uhr sollen keinen Phantom-Lauf samt Übersichts-Screen auslösen).
    const RUN_REARM_COOLDOWN_MS = 25000;
    // Auto-Start: auf dem Start-Screen die GPS-Geschwindigkeit überwachen und die
    // Aufnahme automatisch starten, sobald man losfährt (~10 km/h, 4 s anhaltend).
    // Max-Speed saeubern — dieselben zwei Regeln wie der Server (analysis/gps.py):
    //   1) BURST: liegt ein Wert mehr als BURST_MARGIN ueber dem 15-s-Median UND absolut ueber
    //      BURST_ABS (28 km/h), ist es ein mehrsekuendiger Doppler-Burst -> Median statt Wert.
    //   2) DECKEL: ueber MAX_PLAUSIBLE (32 km/h) ist es kein Pumpfoil mehr (Glitch/Boot) -> gar
    //      nicht als Hoechstwert zaehlen.
    // Warum das noetig ist: an 119 echten Sessions gemessen (26.08.) lag der Uhr-Maxwert im Mittel
    // 9,4 km/h ueber dem ausgewerteten, im schlimmsten Fall 164 km/h (Session A zeigte 103 km/h (Fall 2026-08-26-f)
    // bei ausgewerteten 15). Mit den zwei Regeln: Mittel +3,1 km/h, schlimmster Fall +17,4.
    // Kosten: 15 Zahlen und ein Median ohne Sortieren — laeuft auch auf den 96-KB-Uhren.
    const BURST_WIN = 15;                  // 1 Tick = 1 s -> 15-s-Fenster wie beim Server
    const BURST_MARGIN_MPS = 5.0;
    const BURST_ABS_MIN_MPS = 7.78;        // 28 km/h
    const MAX_PLAUSIBLE_MPS = 8.89;        // 32 km/h (RUN_MAX_PLAUSIBLE_KMH)
    // Ein neuer Lauf zaehlt nur, wenn es dazwischen einen ECHTEN Stopp gab (Speed unter
    // NOSTOP_MPS). Der Server fuehrt Laeufe ohne Stopp zusammen (_merge_no_stop, ohne
    // Zeitfenster) — ohne diese Regel zaehlt die Uhr Bruchstuecke einzeln.
    const NOSTOP_MPS = 1.5;
    // Zu kurz oder zu langsam = kein Lauf. Dieselbe Regel wie am Server (MIN_SEGMENT_S = 5 s,
    // Positions-Floor 2,0 m/s): sonst steht ein 7-Meter-Zappler als "letzter Lauf" auf dem
    // Display. 2,0 statt der Server-2,8, damit langsame Fahrer nicht rausfallen (belegt an
    // einem echten 140-m-Lauf mit Ø 2,75 m/s, den 2,8 verworfen haette).
    const MIN_RUN_MS = 5000;
    const MIN_RUN_AVG_MPS = 2.0;
    const AUTO_START_MPS = 2.8;
    const AUTO_START_DWELL = 4;
    const AUTO_START_LEAD = 10;   // s Vorlauf ab Betreten des Start-Screens, bis Auto-Start scharf
    hidden var _foiling = false;
    hidden var _enterStreak = 0;
    hidden var _exitStreak = 0;
    hidden var _runEndedMs = -100000;   // tMs des letzten Lauf-Endes (für Re-Arm-Cooldown)
    hidden var _runStartMs = 0;
    hidden var _runStartDist = 0.0;
    hidden var _runMaxSpeed = 0.0;
    hidden var _runCount = 0;
    hidden var _lastRunDurMs = 0;
    hidden var _lastRunDistM = 0.0;
    hidden var _lastRunMaxSpeed = 0.0;
    // Hoechstpuls IM LAUF (Feld 21). Der Session-Hoechstpuls (Feld 9) kommt von Activity.Info —
    // je Lauf fuehrt den niemand, also selbst mitschreiben, genau wie beim Lauf-Hoechsttempo.
    hidden var _runMaxHr = 0;
    hidden var _lastRunMaxHr = 0;
    hidden var _lastRunAvgSpeed = 0.0;
    // Summe ALLER abgeschlossenen Laeufe (Felder 22/23, Wunsch 28.09.2026: Feld 4 zaehlt auch
    // Steg, Zurueckschwimmen und Fehlstarts). Der laufende Lauf kommt erst in den Gettern dazu.
    // Fortsetzung: der weitergefuehrte Lauf beginnt wieder beim Start des vorigen, also wird
    // dessen Anteil beim Wiederaufnehmen aus der Summe genommen (sonst doppelt gezaehlt).
    hidden var _sumRunDurMs = 0;
    hidden var _sumRunDistM = 0.0;

    // Stop erfordert Halten (gegen versehentliches Beenden beim Foilen) — seit 2026-07-27 ZWEI
    // Sekunden statt drei (Jan): seit es das Menue Speichern/Pausieren/Verwerfen gibt, beendet das
    // Halten die Aufnahme nicht mehr selbst, sondern oeffnet nur die Auswahl. Ein Fehlgriff ist damit
    // harmlos, und 3 s fuehlten sich am Wasser unnoetig lang an. Dieselbe Aenderung ist fuer Wear OS,
    // Apple Watch und den Handy-Recorder vorgemerkt (docs/TODO.md).
    const STOP_HOLD_MS = 2000;      // Phase 1: halten bis hier -> Menue (Lite: direkt speichern)
    // Phase 2 (weiter halten = verwerfen) stammt aus der Zeit VOR dem Menue und hat keinen Aufrufer
    // mehr (discardHoldProgress). Bleibt vorerst stehen; beim naechsten Aufraeumen kann beides weg.
    const DISCARD_HOLD_MS = 6000;
    var stopHoldStartMs as Lang.Number or Null = null;

    // Genuegt ein kurzer Druck fuer die Halte-Aktionen? (Profil-Einstellung, s. stopMode)
    function pressStatt2s() as Lang.Boolean {
        return stopMode.equals("press");
    }

    // Fortschritt 0..1 des Stop-Haltens Phase 1 (Ring 1, 0..3 s). >=1.0 = „Speichern scharf".
    function stopHoldProgress() as Lang.Float {
        if (stopHoldStartMs == null) { return 0.0; }
        var e = System.getTimer() - stopHoldStartMs;
        var p = e.toFloat() / STOP_HOLD_MS;
        return p > 1.0 ? 1.0 : p;
    }

    // Fortschritt 0..1 des Verwerfen-Haltens Phase 2 (Ring 2, 3..6 s). 0 solange < 3 s.
    (:full) function discardHoldProgress() as Lang.Float {
        if (stopHoldStartMs == null) { return 0.0; }
        var e = System.getTimer() - stopHoldStartMs;
        if (e <= STOP_HOLD_MS) { return 0.0; }
        var p = (e - STOP_HOLD_MS).toFloat() / (DISCARD_HOLD_MS - STOP_HOLD_MS);
        return p > 1.0 ? 1.0 : p;
    }

    function initialize() {
        reloadConfig();
        _accelBuf = new [0]b;
        _gpsBuf = [];
        _runCanaryRead();
        runMark(PHASE_BOOT);
    }

    // --- Lauf-Canary: JEDER Absturz meldet sich, nicht nur der mit dynamischem Layout -------
    //
    // Anlass (16.08.): einem Nutzer ist die Forerunner 55 mit „IQ!" abgestuerzt. Bei uns kam
    // davon NICHTS an — `layout_canary_count` und `storage_full_count` stehen bei seiner Uhr auf
    // 0, und zwar bei ALLEN zwoelf FR55 im Bestand. Die beiden bestehenden Marken decken nur
    // zwei enge Faelle ab (Layout anwenden, Layout waehrend der Aufnahme) und sind ausserdem
    // `(:full)` — im Lite-Build der speicherarmen Uhren, also genau dort, wo Abstuerze am
    // wahrscheinlichsten sind, gab es gar keine.
    //
    // Diese Marke liegt vom App-Start bis zum sauberen Ende und traegt die PHASE mit. Kommt die
    // App reguler durch `onStop`, wird sie geloescht; stirbt sie vorher, liegt sie beim naechsten
    // Start noch da und geht mit dem naechsten /config-Abruf raus. Geschrieben wird nur beim
    // PHASENWECHSEL — vier Storage-Writes pro Lauf, nicht einer pro Frame.
    //
    // Bewusst NUR Diagnose: anders als der Layout-Canary schaltet das nichts ab. Ein Geraet, das
    // `onStop` nicht zuverlaessig ruft, wuerde sonst seine eigenen Funktionen abklemmen.
    //
    // Die Meldung liegt bis zur Bestaetigung des Servers in "crash_pend" (25.10.2026): bis dahin wurde
    // die Marke schon beim Start geloescht und die Phase nur im RAM gehalten. Kam beim Neustart am See
    // kein /config durch und wurde die App danach beendet, war der Absturz verloren — eine FR965 stand
    // so trotz belegtem Absturz (Session A) auf 0. Ein neuerer Absturz ueberschreibt die Phase. (Fall 2026-08-16-g)
    hidden function _runCanaryRead() {
        var rc = Storage.getValue("run_canary");
        var pend = Storage.getValue("crash_pend");
        if (rc instanceof Lang.Number && rc > 0) {
            pend = rc;
            _store("crash_pend", rc);
            try { Storage.deleteValue("run_canary"); } catch (e) { }
        }
        if (pend instanceof Lang.Number && pend > 0) {
            crashPending = true;
            crashPhase = pend;
        }
    }

    function runMark(phase) {
        if (_runPhase == phase) { return; }   // nur bei Wechsel schreiben
        _runPhase = phase;
        _store("run_canary", phase);
    }

    // Sauberes Ende — aus FoilApp.onStop. Danach ist der Lauf als geglueckt verbucht.
    function runClear() {
        _runPhase = 0;
        try { Storage.deleteValue("run_canary"); } catch (e) { }
    }

    // LITE (96 KB, Instinct-2-Klasse) = MINIMAL-RECORDER (Jan, 27.10.2026: „lass uns auf den
    // minimalversionen alles ueberfluessige rausnehmen … ein minimaler recorder, mit fix programmierten
    // default-datenseiten die sinn ergeben"). Anlass: ab 1.0.94 kamen dort 5 von 7 Aufnahmen leer oder
    // unvollstaendig an, bei nur ~7 KB Heap-Luft (Messung 14.10.). Was die Lite-Stufe noch kann:
    // koppeln, aufnehmen (GPS, Speicher sparen), Lauferkennung fuer die festen Seiten (RecordView),
    // hochladen, Auto-Start, Absturz- und Speicher-Meldung. NICHT mehr: Sprache, eigene Datenseiten,
    // Werte-Farben, Alarme und Marken, Foil-Wahl, Spot-Meldung, Abmelden beim Verlassen, Pause.
    // Der Server schickt dieser Stufe nur noch die paar Schluessel, die sie liest (`min=1`).
    // Alte Caches der Vollfassung belegen hier nur Ablage, die der Aufnahme-Puffer braucht.
    (:lite) function reloadConfig() {
        var alt = ["views_config", "alarm_config", "foils_config", "offfoil_config", "pause_config",
                   "hrzones_config", "speedzones_config", "colorByValue", "lang", "record_mode",
                   "klassik_config", "layouts_config", "sports_config"];
        for (var i = 0; i < alt.size(); i++) { try { Storage.deleteValue(alt[i]); } catch (e) { } }
        var sfkb = Storage.getValue("storage_full_kb");
        if (sfkb instanceof Lang.Number && sfkb >= 0) {
            storageFullPending = true;
            storageFullKb = sfkb;
        }
        var asv = Storage.getValue("auto_start");
        autoStart = (asv == null) ? true : asv;
        var sm = Storage.getValue("stop_mode");
        stopMode = (sm instanceof Lang.String) ? sm : "hold";
        var gm = Storage.getValue("gnss_mode");
        gnssMode = (gm instanceof Lang.String) ? gm : "best";
        var at = Storage.getValue("activity_type");
        activityType = (at != null) ? at : "surfing";
        var bk = Storage.getValue("storagebudget_kb");
        if (bk instanceof Lang.Number && bk > 0) { storageBudgetKb = bk; }
    }

    (:full) function reloadConfig() {
        // Profil-Sprache (vom Server gecacht) anwenden — auch offline verfügbar.
        Strings.setLang(Storage.getValue("lang"));
        // Offene Speicher-Meldung? Der Fehlschlag passiert NACH dem Config-Abruf (syncAll laeuft
        // erst danach), also ist er immer erst beim naechsten Start meldbar. Der Hinweis im
        // Start-Screen kommt hier gleich mit, damit der Nutzer den Grund sieht und nicht nur
        // „hängt".
        var sfkb = Storage.getValue("storage_full_kb");
        if (sfkb instanceof Lang.Number && sfkb >= 0) {
            storageFullPending = true;
            storageFullKb = sfkb;
            // NICHT mehr `storageFull = true` (bis 1.0.91): die rote Meldung blieb dann stehen, bis die
            // naechste Aufnahme begann — auch nachdem der Server die Meldung quittiert hatte und der
            // Puffer laengst hochgeladen war. Ist der Store wirklich noch voll, scheitert gleich der
            // naechste Schreibversuch (Boot-Marke) und setzt die Meldung neu.
        }
        // Bevorzugt die zuletzt von der Website geladene Konfiguration (Cache),
        // sonst die nativen Garmin-App-Settings (Offline-Fallback).
        var cached = Storage.getValue("views_config");
        if (cached instanceof Lang.Array && cached.size() > 0) {
            screens = _buildScreens(cached);
        } else {
            screens = _buildScreens([
                [Config.getNumber("field1", Config.FIELD_SPEED3S),
                 Config.getNumber("field2", Config.FIELD_HR),
                 Config.getNumber("field3", Config.FIELD_NONE)],
                [Config.getNumber("field4", Config.FIELD_NONE),
                 Config.getNumber("field5", Config.FIELD_NONE),
                 Config.getNumber("field6", Config.FIELD_NONE)]]);
        }
        // Bevorzugt der von der Website gecachte Wert (Storage), sonst native Property (Fallback).
        var cbv = Storage.getValue("colorByValue");
        colorByValue = (cbv != null) ? cbv : Config.getBool("colorByValue", false);
        // Auto-Start aus dem (vom Server gecachten) Storage; Default an. Bewusst NICHT
        // über Application.Properties (undeklarierte Keys werfen -> Crash-Klasse).
        var asv = Storage.getValue("auto_start");
        autoStart = (asv == null) ? true : asv;
        var rm = Storage.getValue("record_mode");
        recordMode = (rm != null) ? rm : "full";
        var sm = Storage.getValue("stop_mode");
        stopMode = (sm instanceof Lang.String) ? sm : "hold";
        var gm = Storage.getValue("gnss_mode");
        gnssMode = (gm instanceof Lang.String) ? gm : "best";
        var at = Storage.getValue("activity_type");
        activityType = (at != null) ? at : "surfing";
        alarmEnabled = Config.getBool("alarmEnabled", false);
        speedHighKmh = Config.getNumber("speedHigh", 0);
        speedLowKmh = Config.getNumber("speedLow", 0);
        // Vibrationsmuster/-Modus kommen nur von der Website (Cache); Properties haben sie nicht.
        var ac = Storage.getValue("alarm_config");
        if (ac instanceof Lang.Dictionary) {
            if (ac.hasKey("enabled")) { alarmEnabled = ac["enabled"]; manualAlarm = ac["enabled"]; }
            if (ac.hasKey("high")) { speedHighKmh = ac["high"]; }
            if (ac.hasKey("low")) { speedLowKmh = ac["low"]; }
            if (ac.hasKey("ph")) { alarmPatternHigh = ac["ph"]; }
            if (ac.hasKey("pl")) { alarmPatternLow = ac["pl"]; }
            if (ac.hasKey("rep")) { alarmRepeat = ac["rep"]; }
            if (ac.hasKey("reps")) { alarmRepeatS = ac["reps"]; }
            if (ac.hasKey("hrh")) { alarmHrHigh = ac["hrh"]; }
            if (ac.hasKey("phr")) { alarmPatternHr = ac["phr"]; }
            if (ac.hasKey("def")) { alarmDefault = ac["def"]; }
            if (ac.hasKey("rd")) { runDistM = ac["rd"]; }
            if (ac.hasKey("rdm")) { runDistMode = ac["rdm"]; }
            if (ac.hasKey("pd")) { alarmPatternDist = ac["pd"]; }
            if (ac.hasKey("rt")) { runTimeS = ac["rt"]; }
            if (ac.hasKey("rtm")) { runTimeMode = ac["rtm"]; }
            if (ac.hasKey("pt")) { alarmPatternTime = ac["pt"]; }
        }
        // Gecachte Foil-Liste (Auto-Alarm je Foil) offline verfügbar machen.
        var fc = Storage.getValue("foils_config");
        if (fc instanceof Lang.Array) { foils = fc; }
        // Gecachter Off-Foil-Screen.
        var of = Storage.getValue("offfoil_config");
        if (of instanceof Lang.Array && of.size() == 3) { offFoilView = of; }
        // Gecachte Pausen-Ansicht (Dümpeln zwischen den Läufen). Fehlt der Cache, bleibt der
        // hartcodierte Default — genau wie bei Uhren, die noch nie einen Config-Sync hatten.
        var pv = Storage.getValue("pause_config");
        if (pv instanceof Lang.Array && pv.size() == 3) { pauseView = pv; }
        // Gecachte Wert-Skalen (Puls-Zonen + Geschwindigkeitsspanne) — offline verfuegbar.
        _scalesFromCache();
        // Dynamische Layouts aus dem Cache (offline verfügbar) + On-Watch-Not-Aus.
        _layoutsFromCache();
        initAlarmSelection();   // Default-Foil/Website (offline aus Cache)
    }

    // Gecachtes/geliefertes Layout-Paket übernehmen. Defensiv: alles, was nicht wie erwartet
    // aussieht, wird verworfen -> die Uhr fährt statisch weiter statt zu crashen.
    // (:layouts): die sparsamen Stufen (LITE 96 KB + ENG 128 KB) bekommen vom Server ohnehin keine
    // Layouts (Gating >= 512 KB), also braucht ihr Build weder Parser noch Umschalter — jedes Byte
    // zaehlt dort. Genau daran war die 128-KB-Klasse erstickt (docs/TODO.md, 17.08.).
    (:layouts) hidden function _applyLayouts(lay) {
        var on = (lay instanceof Lang.Dictionary && lay.hasKey("on") && lay["on"] == true);
        var pg = (lay instanceof Lang.Dictionary && lay.hasKey("pages")) ? lay["pages"] : null;
        pages = (pg instanceof Lang.Array) ? pg : [];
        // Seiten-SÄTZE (F3). Ein Cache aus 1.0.66 kennt nur die Einzel-Einträge „off"/„pause" —
        // daraus wird hier eine Liste mit einem Element, damit ein App-Update ohne frisches
        // /config nicht plötzlich ohne Off-Foil-/Pausen-Screen dasteht.
        offFoilPages = _pageSet(lay, "offPages", "off");
        pausePages = _pageSet(lay, "pausePages", "pause");
        browseAll = !(lay instanceof Lang.Dictionary && lay.hasKey("browseAll")
                      && lay["browseAll"] == false);
        // WER ENTSCHEIDET: der Schalter auf der Uhr, sobald ihn jemand angefasst hat. Der
        // Server-Wert ist nur die VOREINSTELLUNG für den Fall, dass das noch nie passiert ist
        // (Jan: „egal was der server sagt, an der uhr will ich es umstellen koennen, nur bei
        // app-start soll es auf den wert des servers einmal vorinitialisiert werden").
        // layoutCrash bleibt davon unberührt: es sperrt nur die Sitzung nach einem Absturz
        // (Selbstheilung) und wird durch bewusstes Einschalten sofort aufgehoben.
        serverDefault = on;
        var want = (layoutsPref == null) ? on : (layoutsPref == true);
        layoutsOn = (want && !layoutCrash && pages.size() > 0);
    }

    // Einen Seiten-Satz aus dem Paket lesen: erst der F3-Schlüssel (Liste), sonst der alte
    // Einzel-Eintrag als Liste mit einem Element. Alles, was nicht wie erwartet aussieht, wird
    // verworfen — lieber statisch weiterfahren als crashen.
    (:layouts) hidden function _pageSet(lay, key, legacyKey) {
        if (!(lay instanceof Lang.Dictionary)) { return []; }
        if (lay.hasKey(key) && lay[key] instanceof Lang.Array && lay[key].size() > 0) {
            var out = [];
            var src = lay[key];
            for (var i = 0; i < src.size(); i++) {
                if (src[i] instanceof Lang.Array && src[i].size() > 0) { out.add(src[i]); }
            }
            return out;
        }
        if (lay.hasKey(legacyKey) && lay[legacyKey] instanceof Lang.Array) { return [lay[legacyKey]]; }
        return [];
    }

    // Layout-Paket aus dem Server-Config ziehen und in EINEN Storage-Key cachen. Liefert der
    // Server layoutsOn=false (oder den Key gar nicht), fällt die Uhr auf die statische Logik
    // zurück — ohne App-Update.
    (:layouts) hidden function _layoutsFromConfig(data) {
        // Sportarten VOR dem Layout-Ausstieg unten: sie haengen nicht an `layoutsOn`. Fehlt der
        // Key (alter Server), bleibt der Cache.
        if (data.hasKey("sports")) {
            var vorher = Sensoren.ohneGps();
            var sl = Sport.setze(data["sports"]);
            if (sl != null) { _store("sports_config", sl); }
            if (!_recording && Sensoren.ohneGps() != vorher) { startGps(); }
        }
        if (!data.hasKey("layoutsOn")) { return; }
        var lay = {
            "on" => (data["layoutsOn"] == true),
            "pages" => (data.hasKey("pages") ? data["pages"] : []),
            "off" => (data.hasKey("offFoil") ? data["offFoil"] : null),
            "pause" => (data.hasKey("pause") ? data["pause"] : null),
            // F3-Sätze; ältere Server liefern sie nicht -> dann bleibt es bei „off"/„pause".
            "offPages" => (data.hasKey("offFoilPages") ? data["offFoilPages"] : null),
            "pausePages" => (data.hasKey("pausePages") ? data["pausePages"] : null),
            "browseAll" => !(data.hasKey("browseAll") && data["browseAll"] == false)};
        _applyLayouts(lay);
        _store("layouts_config", lay);
    }

    (:layouts) hidden function _layoutsFromCache() {
        Sport.setze(Storage.getValue("sports_config"));   // offline: gecachte Sportarten (Sport.mc)
        // Dreizustand: null = nie angefasst (dann gilt der Server-Wert), true/false = Wille des
        // Nutzers. Altbestand aus 1.0.66 (`layouts_off` = reiner Not-Aus) einmal übernehmen.
        layoutsPref = Storage.getValue("layouts_pref");
        if (layoutsPref == null && Storage.getValue("layouts_off") == true) { layoutsPref = false; }
        // Canary noch gesetzt? Dann ist die letzte Aufnahme abgestürzt. NICHT dauerhaft
        // abschalten (das entscheidet der Server je Modell) — nur diese Sitzung statisch fahren,
        // Hinweis zeigen und die Meldung fürs nächste /config vormerken. Flag danach löschen,
        // damit ein einzelner Absturz nicht ewig nachhallt.
        // Beide Marken prüfen: die Aufnahme-Marke (letzte Fahrt) UND die Start-Marke (letzter
        // App-Start). Bei der Start-Marke ist das Anwenden selbst der Verdächtige, deshalb wird
        // das Layout diesmal gar nicht erst angewendet — sonst stürzt die App genauso wieder ab.
        var recCrash = (Storage.getValue("layout_canary") == true);
        var bootCrash = (Storage.getValue("layout_boot_canary") == true);
        if (recCrash || bootCrash) {
            layoutCrash = true;
            canaryPending = true;
            layoutHintUntilMs = System.getTimer() + 6000;
            if (recCrash) { _store("layout_canary", false); }
            if (bootCrash) { _store("layout_boot_canary", false); }
        }
        var lc = Storage.getValue("layouts_config");
        if (lc instanceof Lang.Dictionary && !layoutCrash) {
            // Ab hier gilt der Start als „offen": bleibt die Marke liegen, war es ein Absturz.
            bootCanaryOpen = true;
            _store("layout_boot_canary", true);
            _applyLayouts(lc);
        }
    }

    // Start als geglückt verbuchen — gerufen, sobald das erste Bild nachweislich stand
    // (RecordView.onUpdate ein zweites Mal). Ein Storage-Write pro App-Start, nicht pro Frame.
    (:layouts) function bootCanaryClear() {
        if (bootCanaryOpen) {
            bootCanaryOpen = false;
            if (Storage.getValue("layout_boot_canary") == true) { _store("layout_boot_canary", false); }
        }
    }
    (:nolayouts) function bootCanaryClear() { }

    // LITE (96 KB): gibt es hier nicht — ihr reloadConfig/onConfig fragt gar nicht nach Seiten (s. dort).

    // MITTELKLASSE (128 KB, voller Build ohne Layout-Renderer, z. B. Instinct 3 Solar): die
    // KLASSISCHEN Seiten-Saetze und „alle Seiten" uebernehmen. Bis 25.09.2026 kamen beide hier nie
    // an — die Uhr zeigte zwischen den Laeufen nur EINE Seite und blaetterte immer durch alle
    // Zustaende, egal was eingestellt war (die Meldung des Nutzers). RecordView._setFor nimmt (Fall 2026-09-25-h)
    // `offFoilPages`/`pausePages` schon, sobald sie gefuellt sind; `[0,a,b,c]` zeichnet es klassisch.
    // Eigene Layouts (`[1,…]`) filtert schon der Server heraus, hier zur Sicherheit noch einmal.
    // Eigene Annotation `(:klassik)` statt einer Kombination: wie Monkey C zwei Annotationen an
    // einem Block auswertet, sagt die SDK-Doku nicht — so gibt es in jeder Stufe genau eine Fassung.
    (:klassik) hidden function _layoutsFromConfig(data) {
        if (!data.hasKey("offFoilPages") && !data.hasKey("browseAll")) { return; }
        var k = {
            "off" => _nurKlassisch(data.hasKey("offFoilPages") ? data["offFoilPages"] : null),
            "pause" => _nurKlassisch(data.hasKey("pausePages") ? data["pausePages"] : null),
            "all" => !(data.hasKey("browseAll") && data["browseAll"] == false)};
        _applyKlassik(k);
        _store("klassik_config", k);
    }
    (:klassik) hidden function _layoutsFromCache() {
        var k = Storage.getValue("klassik_config");
        if (k instanceof Lang.Dictionary) { _applyKlassik(k); }
    }
    (:klassik) hidden function _applyKlassik(k) {
        var o = k.hasKey("off") ? k["off"] : null;
        var p = k.hasKey("pause") ? k["pause"] : null;
        offFoilPages = (o instanceof Lang.Array) ? o : [];
        pausePages = (p instanceof Lang.Array) ? p : [];
        browseAll = !(k.hasKey("all") && k["all"] == false);
    }
    (:klassik) hidden function _nurKlassisch(src) {
        var out = [];
        if (!(src instanceof Lang.Array)) { return out; }
        for (var i = 0; i < src.size(); i++) {
            var e = src[i];
            if (e instanceof Lang.Array && e.size() >= 4 && e[0] == 0) { out.add(e); }
        }
        return out;
    }

    // Canary scharf machen — NUR wenn diese Aufnahme wirklich mit dynamischem Layout läuft.
    // Ein Storage-Write pro Session-Start, nicht pro Frame.
    (:layouts) hidden function _armCanary() {
        if (layoutsOn) { _store("layout_canary", true); }
    }
    (:layouts) hidden function _clearCanary() {
        if (Storage.getValue("layout_canary") == true) { _store("layout_canary", false); }
    }
    (:nolayouts) hidden function _armCanary() { }
    (:nolayouts) hidden function _clearCanary() { }

    // Lite-Build: keine Layouts, also nichts zu übernehmen (Felder bleiben auf ihren Defaults).
    (:nolayouts) hidden function _applyLayouts(lay) { layoutsOn = false; }

    // Wert-Skalen aus dem Profil. BEWUSST in JEDEM Build, auch im LITE- (96 KB) und im
    // ENG-Build (128 KB): die zeichnen zwar keine Layouts, faerben aber die ZAHL nach Wert —
    // und die Farbe muss derselben Skala folgen wie ueberall sonst. Vorher hing das an
    // (:layouts), also haetten genau die kleinen Uhren weiter feste Stufen benutzt, waehrend das
    // Profil etwas anderes anzeigt. Die zwei Arrays und das Parsen kosten wenige hundert Byte.
    (:full) hidden function _applyScales(data) {
        if (data.hasKey("hrZones") && data["hrZones"] instanceof Lang.Array
                && data["hrZones"].size() == 6) {
            hrZones = data["hrZones"];
            _store("hrzones_config", hrZones);
        }
        if (data.hasKey("speedZones") && data["speedZones"] instanceof Lang.Array
                && data["speedZones"].size() == 6) {
            speedZones = data["speedZones"];
            _store("speedzones_config", speedZones);
        }
    }

    // Puffer-Budget uebernehmen. Eigene Messung schlaegt Servervorgabe nicht — der Server
    // LIEFERT bereits die eigene Messung, wenn er eine hat (s. _storage_budget_kb).
    //
    // Eine 0 heisst "unbekannt" und muss den CACHE LEEREN. Vorher hat diese Funktion nur Werte
    // > 0 uebernommen, und genau daran waere der Fix vom 31.08. gescheitert: der Server schickt
    // seither 0, wenn er die Grenze dieser Uhr nicht gemessen hat — die Uhr hat aber ihren alten
    // gecachten Wert behalten und weiter einen falschen Countdown gezeigt (Jans Meldung vom See:
    // "noch 2 Minuten, noch 1, noch 0", nach zehn Minuten Session). Serverseitig allein ist das
    // also nicht zu heilen; eine Uhr braucht diese Fassung.
    hidden function _applyStorageBudget(data) {
        if (!data.hasKey("storageBudgetKb") || !(data["storageBudgetKb"] instanceof Lang.Number)) {
            return;                     // Schluessel fehlt (alter Server) -> nichts anfassen
        }
        var kb = data["storageBudgetKb"];
        if (kb > 0) {
            storageBudgetKb = kb;
            _store("storagebudget_kb", kb);
        } else {
            storageBudgetKb = 0;        // -> storageMinutesLeft() gibt -1, es wird nichts gezeigt
            try { Storage.deleteValue("storagebudget_kb"); } catch (e) { }
        }
    }

    // KB pro Minute im aktuellen Aufzeichnungsmodus — aus der Chunk-Geometrie, mit der auch
    // Uploader.pendingKb() rechnet (9 KB je Accel-Chunk = 1500 Samples x 3 Achsen x 2 B,
    // 5 KB je GPS-Chunk = 120 Samples bei 1 Hz):
    //   25 Hz -> 11,5 KB/min · 10 Hz -> 6,1 KB/min · nur GPS -> 2,5 KB/min
    // LITE: immer nur GPS in 30er-Bloecken (s. _gpsChunkTarget).
    (:lite) function kbPerMin() {
        return (60.0 / GPS_CHUNK_SAMPLES_LOWMEM) * Uploader.KB_PER_GPS_CHUNK_LOWMEM;
    }

    (:full) function kbPerMin() {
        // waehrend der Aufnahme zaehlt, was WIRKLICH laeuft: nach dem Umschalten auf nur GPS (unter
        // 100 KB frei, s. _gpsPunkt) rechnet die Restzeit mit GPS allein
        var gpsOnly = ((recordMode.equals("gps") || _isLowMem()) && !Sensoren.eigen()) || (_recording && !_accelOn);
        var hz = gpsOnly ? 0 : ((recordMode.equals("lite") && !Sensoren.eigen()) ? ACCEL_HZ_LITE : ACCEL_HZ);
        var accel = (hz * 60.0 / ACCEL_CHUNK_SAMPLES) * Uploader.KB_PER_ACCEL_CHUNK;
        if (Sensoren.gyro()) { accel = accel * 2; }
        // Chunk-ZIEL, nicht die Konstante: auf kleinen Uhren sind es 30 Samples, also mehr
        // Chunks je Minute bei entsprechend kleinerem Chunk — die KB/min bleiben gleich, aber
        // die Rechnung muss zur tatsaechlichen Geometrie passen (s. Uploader.pendingKb()).
        var gps = (60.0 / _gpsChunkTarget()) * Uploader.kbProGpsChunk();
        return accel + gps;
    }

    // Geschaetzte Restzeit in Minuten, bis der Puffer voll ist. -1 = unbekannt (kein Budget) —
    // dann zeigt die Uhr NICHTS an, statt eine Zahl zu erfinden. 10 % Sicherheitsabstand, weil
    // pendingKb() selbst nur eine Schaetzung ist (~±30 %, s. dort).
    function storageMinutesLeft() {
        if (storageBudgetKb <= 0) { return -1; }
        var frei = storageBudgetKb * 0.9 - Uploader.pendingKbCached();
        if (frei < 0) { frei = 0; }
        var rate = kbPerMin();
        if (rate <= 0) { return -1; }
        return (frei / rate).toNumber();
    }

    // Ab wie vielen Restminuten gewarnt wird. NICHT einfach 15: bei kleinem Budget und 25 Hz
    // reicht der Puffer INSGESAMT nur ~12 min (158 KB gemessen) — eine 15-min-Schwelle stuende
    // dann ab der ersten Sekunde und waere reines Gepiepse. Deshalb hoechstens 60 % der
    // Gesamtreichweite, aber immer mindestens 3 Minuten Vorwarnung.
    //   158 KB / 25 Hz (12 min gesamt) -> ab  7 min ·  158 KB / GPS (57 min) -> ab 15 min
    //   431 KB / 25 Hz (34 min gesamt) -> ab 15 min
    function storageWarnMinutes() {
        var rate = kbPerMin();
        if (storageBudgetKb <= 0 || rate <= 0) { return -1; }
        var gesamt = (storageBudgetKb * 0.9) / rate;
        var grenze = 15.0;
        if (grenze > gesamt * 0.6) { grenze = gesamt * 0.6; }
        if (grenze < 3.0) { grenze = 3.0; }
        return grenze.toNumber();
    }

    (:full) hidden function _scalesFromCache() {
        var bk = Storage.getValue("storagebudget_kb");
        if (bk instanceof Lang.Number && bk > 0) { storageBudgetKb = bk; }
        var hz = Storage.getValue("hrzones_config");
        if (hz instanceof Lang.Array && hz.size() == 6) { hrZones = hz; }
        var sz = Storage.getValue("speedzones_config");
        if (sz instanceof Lang.Array && sz.size() == 6) { speedZones = sz; }
    }
    (:nolayouts) hidden function _pageSet(lay, key, legacyKey) { return []; }

    // On-Watch-Not-Aus umschalten (Menüpunkt). Wirkt sofort und überlebt den Neustart.
    //
    // Einschalten heißt „ich will es JETZT wieder probieren" (ausdrücklich Jan: „selbst dann darf
    // ein user das gerne aktivieren und testen"). Also hebt es beides auf, was sonst noch sperrt:
    //   * `layoutCrash` (Selbstheilung nach Absturz) gilt nur bis zum nächsten Start — eine
    //     bewusste Nutzer-Entscheidung sticht das sofort. `canaryPending` bleibt: der Server soll
    //     den Absturz trotzdem erfahren, das ist Statistik und keine Sperre.
    //   * Ein `layoutsOn:false` im Cache, das aus einem früheren Start stammt (z. B. das Flag war
    //     serverseitig noch gesetzt und ist inzwischen zurückgesetzt) — dafür frisch nachfragen.
    //     Während einer laufenden Aufnahme blockt Garmin das Netz; dann greift weiter der Cache.
    // Der Schalter hat DREI Zustände, weil es drei Wünsche gibt: „an", „aus" und „entscheide du"
    // (= Voreinstellung vom Server übernehmen). Der dritte war vorher nur der interne Anfangswert
    // und damit nicht wieder erreichbar — Jan zu Recht: „ob die initialisierung vom server geklappt
    // hat beim ersten aufruf … kann ich ja nie wieder testen oder?".
    // Reihenfolge: Automatisch -> An -> Aus -> Automatisch.
    (:layouts) function toggleLayouts() {
        if (layoutsPref == null) {
            layoutsPref = true;
        } else if (layoutsPref == true) {
            layoutsPref = false;
        } else {
            layoutsPref = null;
        }
        _store("layouts_pref", layoutsPref);
        if (layoutsPref == true) {
            layoutCrash = false;          // bewusste Entscheidung sticht die Selbstheilung
            layoutHintUntilMs = 0;
        }
        var lc = Storage.getValue("layouts_config");
        if (lc instanceof Lang.Dictionary) { _applyLayouts(lc); } else { layoutsOn = false; }
        if (layoutsPref == true) {
            try { fetchConfig(); } catch (e) {}   // ggf. frische Seiten holen (im Rennen blockt Garmin das Netz)
        }
    }
    // Was der Menüpunkt anzeigen soll: der wirksame Wunsch, nicht das Ergebnis.
    (:layouts) function layoutsWanted() {
        return (layoutsPref == null) ? serverDefault : (layoutsPref == true);
    }
    // null = „Automatisch" (Server entscheidet), sonst die feste Wahl des Nutzers.
    (:layouts) function layoutsAuto() { return layoutsPref == null; }
    // Nur ein AUSDRÜCKLICHES „an" auf der Uhr fordert Layouts an (nicht „Automatisch"): sonst
    // bekäme jede knappe Uhr das Paket, obwohl niemand danach gefragt hat.
    (:layouts) hidden function _layoutsRequested() { return layoutsPref == true; }
    (:nolayouts) hidden function _layoutsRequested() { return false; }

    // View auf genau 3 Felder normalisieren (fehlende -> FIELD_NONE).
    (:full) hidden function _normView(v) {
        return [
            v.size() > 0 ? v[0] : Config.FIELD_NONE,
            v.size() > 1 ? v[1] : Config.FIELD_NONE,
            v.size() > 2 ? v[2] : Config.FIELD_NONE];
    }

    // --- Reverse-Pairing ---
    function isPaired() {
        var t = Config.getString("deviceToken");
        return t != null && !t.equals("");
    }

    // Pairing lokal aufheben: der Server hat den Device-Token eindeutig verworfen
    // (HTTP 401 trotz erreichbarem Server -> Verknüpfung auf pumpfoil.org gelöscht/
    // widerrufen). Danach gilt die Uhr als nicht verbunden und kann neu gekoppelt
    // werden. Gepufferte Sessions bleiben erhalten und gehen nach erneutem Pairing raus.
    function unpair() {
        Config.setString("deviceToken", "");
        Wege.vergessen();
        pairCode = "";
        pairStatus = "";
        _claimToken = "";
        _pairPollCtr = 0;
    }

    // Holt einen Pairing-Code vom Server (zum Eintippen auf pumpfoil.org). Bewusst OHNE
    // isPaired-Guard: ein bestehendes Pairing soll jederzeit überschreibbar sein. Der alte
    // Token bleibt aktiv, bis ein neues Pairing tatsächlich durchläuft (onPairPoll) — back-out
    // ohne Eingabe lässt die bestehende Verknüpfung also unangetastet.
    function startPairing() {
        pairing = true;
        pairCode = "";
        _claimToken = "";
        _pairPollCtr = 0;
        // Ohne Telefon-/Netz-Verbindung kann kein Code erzeugt werden -> sofort klar melden
        // (sonst „passiert nichts": makeWebRequest liefert nur still einen negativen Code).
        if (!System.getDeviceSettings().phoneConnected) {
            pairStatus = Strings.s("pair.noConn");
            return;
        }
        pairStatus = Strings.s("pair.fetching");
        // Schon verbunden (Konto-Wechsel)? Dann das bisherige Token mitschicken: der Server widerruft
        // es, sobald diese Uhr das neue abholt — im alten Konto bleibt keine Karteileiche stehen und
        // niemand muss die Uhr dort erst entfernen (Jan, 14.10.2026). Leer = Erst-Verbindung.
        var alt = Config.getString("deviceToken");
        var body = (alt != null && !alt.equals("")) ? { "old_token" => alt } : {};
        Communications.makeWebRequest(
            Config.baseUrl() + "/api/devices/pair-init",
            body,
            {
                :method => Communications.HTTP_REQUEST_METHOD_POST,
                :headers => { "Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON },
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onPairInit));
    }

    function onPairInit(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        if (responseCode == 200 && data instanceof Lang.Dictionary && data.hasKey("code")) {
            pairCode = data["code"];
            _claimToken = data["claim_token"];
            pairStatus = "pumpfoil.org";
        } else {
            pairStatus = Strings.s("common.error") + " (" + responseCode + ")";
        }
    }

    // Pollt, ob der Code auf der Website eingelöst wurde (vom 1-Hz-Tick alle 3 s).
    hidden function _pollPairing() {
        Communications.makeWebRequest(
            Config.baseUrl() + "/api/devices/pair-poll",
            { "claim_token" => _claimToken },
            {
                :method => Communications.HTTP_REQUEST_METHOD_GET,
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onPairPoll));
    }

    function onPairPoll(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        if (responseCode == 200 && data instanceof Lang.Dictionary
                && data["device_token"] != null) {
            Config.setString("deviceToken", data["device_token"]);
            _claimToken = "";
            pairCode = "";
            pairing = false;
            pairStatus = Strings.s("pair.done");
            fetchConfig();      // Website-Einstellungen jetzt laden
            Uploader.syncAll(); // ggf. vor dem Pairing aufgenommene Sessions nachschicken
        }
    }

    // Forward-Pairing: Code aus dem App-Settings-Feld (Garmin Connect am Handy /
    // on-device) einlösen -> Device-Token holen. Wird beim App-Start und nach
    // jeder Settings-Änderung versucht.
    function claimPairingCode() {
        if (isPaired()) { return; }
        var code = Config.getString("pairingCode");
        if (code == null || code.equals("")) { return; }
        Communications.makeWebRequest(
            Config.baseUrl() + "/api/devices/pair",
            { "code" => code, "label" => "Garmin" },
            {
                :method => Communications.HTTP_REQUEST_METHOD_POST,
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onPairClaim));
    }

    function onPairClaim(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        if (responseCode == 200 && data instanceof Lang.Dictionary && data["device_token"] != null) {
            Config.setString("deviceToken", data["device_token"]);
            pairStatus = Strings.s("pair.done");
            fetchConfig();
            Uploader.syncAll();
        }
    }

    // Beim App-Start die auf der Website konfigurierten Ansichten laden (falls online).
    // Komplett abgesichert: ein Fehler hier (z. B. makeWebRequest) darf den App-Start
    // nicht crashen — die Aufnahme funktioniert auch ohne frische Config (Cache/Default).
    // LITE: `min=1` -> der Server schickt nur, was onConfig unten liest. Die volle Antwort (~40
    // Schluessel mit Alarmen, Foils und Seiten) lag beim Parsen komplett im Heap, gerade auf dem
    // Startbildschirm, wo die 96-KB-Uhren abstuerzten (Phase 2). Ohne Canary/Layout/Sportart.
    (:lite) function fetchConfig() {
        try {
            var token = Config.getString("deviceToken");
            if (token == null || token.equals("")) { return; }
            var pn = "";
            var ds = System.getDeviceSettings();
            if (ds != null && ds.partNumber != null) { pn = ds.partNumber; }
            var params = { "v" => Config.VERSION, "p" => "garmin", "pn" => pn, "min" => "1" };
            if (storageFullPending) {
                params["sf"] = "1";
                params["kb"] = storageFullKb.toString();
            }
            if (crashPending) { params["crash"] = crashPhase.toString(); }
            Mem.param(params);
            Communications.makeWebRequest(
                Config.baseUrl() + "/api/devices/config",
                params,
                {
                    :method => Communications.HTTP_REQUEST_METHOD_GET,
                    :headers => { "X-Device-Token" => token },
                    :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
                },
                method(:onConfig));
        } catch (e) {
        }
    }

    (:lite) function onConfig(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        Mem.messen();
        if (responseCode == 401) {
            unpair();
            WatchUi.requestUpdate();
            return;
        }
        if (responseCode == 200 && data instanceof Lang.Dictionary) {
          try {
            var v = data["autoStart"];
            if (v instanceof Lang.Boolean) {
                if (!_presetsApplied) { autoStart = v; }
                _store("auto_start", v);
            }
            v = data["gpsSparen"];
            if (v instanceof Lang.Boolean) { _store("gps_sparen", v); }
            v = data["gnssMode"];
            if (v instanceof Lang.String && !v.equals(gnssMode)) {
                gnssMode = v;
                _store("gnss_mode", v);
                try { enableGps(); } catch (eg) { }
            }
            v = data["stopMode"];
            if (v instanceof Lang.String) { stopMode = v; _store("stop_mode", v); }
            v = data["activityType"];
            if (v instanceof Lang.String) { activityType = v; _store("activity_type", v); }
            _applyStorageBudget(data);
            Wege.merken(data);
            if (crashPending) {
                crashPending = false;
                try { Storage.deleteValue("crash_pend"); } catch (e4) { }
            }
            if (storageFullPending) {
                storageFullPending = false;
                try { Storage.deleteValue("storage_full_kb"); } catch (e3) { }
            }
            if (_versionNewer(data["latestVersion"], Config.VERSION)) {
                updateAvailable = true;
                updateHintUntilMs = System.getTimer() + 5000;
            }
            _presetsApplied = true;
            WatchUi.requestUpdate();
          } catch (e) {
          }
        }
    }

    (:full) function fetchConfig() {
        try {
            var token = Config.getString("deviceToken");
            if (token == null || token.equals("")) { return; }
            // Geräte-Part-Number melden -> Server kann später das Modell zuordnen
            // (für den Update-Hinweis/Download). Null-sicher.
            var pn = "";
            var ds = System.getDeviceSettings();
            if (ds != null && ds.partNumber != null) { pn = ds.partNumber; }
            // Steht eine Canary-Meldung aus (letzte Aufnahme mit dynamischem Layout ist
            // abgestürzt), geht sie hier mit: der Server zählt sie je Uhrenmodell und schaltet
            // Layouts dort ab, sobald zwei verschiedene Uhren desselben Modells gemeldet haben.
            var params = { "v" => Config.VERSION, "p" => "garmin", "pn" => pn };
            if (canaryPending) { params["canary"] = "1"; }
            // Voller Object Store: mit dem gepufferten VOLUMEN melden. Der Server lernt daraus,
            // wieviel eine Uhr dieses Modells wirklich puffern kann — eine Warnschwelle nach
            // Anzahl waere unbrauchbar (20 Sessions à 2 min = 0,7 MB, 3 à 5 h = 10 MB), und
            // Connect IQ verrät den freien Store nicht.
            if (storageFullPending) {
                params["sf"] = "1";
                params["kb"] = storageFullKb.toString();
            }
            // Der letzte Lauf ist nicht sauber zu Ende gekommen -> mit der PHASE melden
            // (s. _runCanaryRead). Reine Diagnose, der Server schaltet daraufhin nichts ab.
            if (crashPending) { params["crash"] = crashPhase.toString(); }
            // Hat der Nutzer eigene Layouts am Handgelenk EINGESCHALTET, das mitsagen: bei knappen
            // Uhren (128-KB-Klasse, z. B. fēnix 5) liefert der Server sie nur auf Anfrage aus.
            // Ohne das zeigte die fēnix 5 trotz Umschalten nichts — das Paket kam nie an.
            if (_layoutsRequested()) { params["lay"] = "1"; }
            Sport.param(params);   // `sp=1` -> Sportarten-Liste; nur VOLL-Build, sonst No-Op (Sport.mc)
            Mem.param(params);     // Speicher-Spitze (mem/memtot), reine Diagnose (Mem.mc)
            Ersatz.param(params);  // `fb=1` -> Ersatz-Server fuer Uploads (Ersatz.mc); LITE fragt nie danach
            Communications.makeWebRequest(
                Config.baseUrl() + "/api/devices/config",
                params,   // Version+Plattform+PartNo (+ Canary-Meldung)
                {
                    :method => Communications.HTTP_REQUEST_METHOD_GET,
                    :headers => { "X-Device-Token" => token },
                    :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
                },
                method(:onConfig));
        } catch (e) {
            // Offline/Fehler -> mit gecachter/Default-Config weiterarbeiten.
        }
    }

    (:full) function onConfig(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        Mem.messen();
        if (responseCode == 401) {
            // Server erreichbar, hat den Device-Token aber eindeutig verworfen (Verknüpfung
            // auf pumpfoil.org gelöscht/widerrufen) -> Pairing lokal zurücksetzen, damit die
            // Uhr neu gekoppelt werden kann (statt fälschlich „Verbunden" zu zeigen).
            unpair();
            WatchUi.requestUpdate();
            return;
        }
        if (responseCode == 200 && data instanceof Lang.Dictionary) {
          // Komplette Verarbeitung abgesichert: eine unerwartete/kaputte Server-Antwort
          // darf die App nicht crashen (die Aufnahme-Fähigkeit hängt nicht hieran).
          try {
            // Profil-Sprache übernehmen + cachen (für Offline-Anzeige).
            if (data.hasKey("language") && data["language"] != null) {
                _store("lang", data["language"]);
                Strings.setLang(data["language"]);
            }
            if (data.hasKey("views")) { setScreensFromConfig(data["views"]); }
            if (data.hasKey("phone_rec")) { PhoneRec.lesen(data["phone_rec"]); }
            if (data.hasKey("colorByValue") && data["colorByValue"] != null) {
                colorByValue = data["colorByValue"];
                _store("colorByValue", colorByValue);  // cachen -> ueberlebt reloadConfig/Neustart
            }
            if (data.hasKey("autoStart") && data["autoStart"] != null) {
                if (!_presetsApplied) { autoStart = data["autoStart"]; }   // live nur beim 1. Config
                _store("auto_start", data["autoStart"]);                    // Cache = Web-Preset (Neustart)
            }
            // GPS nur um bewegte Abschnitte (GPS-Sparer, je Uhr in „Meine Uhren"): nur cachen, wirkt ab
            // der naechsten Aufnahme (start liest den Cache) — kein eigenes Feld, s. _gZ.
            if (data.hasKey("gpsSparen") && data["gpsSparen"] instanceof Lang.Boolean) {
                _store("gps_sparen", data["gpsSparen"]);
            }
            if (data.hasKey("gnssMode") && data["gnssMode"] instanceof Lang.String) {
                var gmNeu = data["gnssMode"];
                if (!gmNeu.equals(gnssMode)) {
                    gnssMode = gmNeu;
                    _store("gnss_mode", gnssMode);
                    // Sofort wirksam machen: GPS laeuft seit App-Start: neu anfordern, sonst
                    // greift die Aenderung erst beim naechsten Start.
                    try { startGps(); } catch (eg) { }
                }
            }
            if (data.hasKey("recordMode") && data["recordMode"] != null) {
                recordMode = data["recordMode"];
                _store("record_mode", recordMode);
            }
            // Halten oder Druecken — sofort wirksam (anders als autoStart KEIN _presetsApplied-
            // Vorbehalt: es gibt keine On-Watch-Einstellung dafuer, die man ueberschreiben koennte).
            if (data.hasKey("stopMode") && data["stopMode"] instanceof Lang.String) {
                stopMode = data["stopMode"];
                _store("stop_mode", stopMode);
            }
            if (data.hasKey("activityType") && data["activityType"] != null) {
                activityType = data["activityType"];
                _store("activity_type", activityType);
            }
            // Vibrationsalarm von der Website übernehmen + cachen (offline verfügbar).
            // Live-Werte (Alarm An/Aus, Schwellen) nur beim ERSTEN Config übernehmen — danach behält
            // die Uhr die on-watch gemachten Änderungen (bis App-Neustart). Cache immer = Web-Wert.
            if (data.hasKey("alarmEnabled")) {
                manualAlarm = data["alarmEnabled"];   // Web-Master (steuert nur den initAlarmSelection-Default)
                var webHigh = (data.hasKey("speedHigh") && data["speedHigh"] != null) ? data["speedHigh"] : speedHighKmh;
                var webLow = (data.hasKey("speedLow") && data["speedLow"] != null) ? data["speedLow"] : speedLowKmh;
                if (!_presetsApplied) {
                    alarmEnabled = data["alarmEnabled"];
                    speedHighKmh = webHigh;
                    speedLowKmh = webLow;
                    if (data.hasKey("alarmPatternHigh") && data["alarmPatternHigh"] != null) { alarmPatternHigh = data["alarmPatternHigh"]; }
                    if (data.hasKey("alarmPatternLow") && data["alarmPatternLow"] != null) { alarmPatternLow = data["alarmPatternLow"]; }
                    if (data.hasKey("alarmRepeat") && data["alarmRepeat"] != null) { alarmRepeat = data["alarmRepeat"]; }
                    if (data.hasKey("alarmRepeatS") && data["alarmRepeatS"] != null) { alarmRepeatS = data["alarmRepeatS"]; }
                    if (data.hasKey("alarmPatternHr") && data["alarmPatternHr"] != null) { alarmPatternHr = data["alarmPatternHr"]; }
                }
                // Puls-Grenze IMMER uebernehmen (auch nach _presetsApplied): sie hat keine
                // On-Watch-Entsprechung, die man ueberschreiben koennte — anders als Speed,
                // wo die Foil-Auswahl auf der Uhr die Schwellen setzt.
                if (data.hasKey("hrHigh") && data["hrHigh"] != null) { alarmHrHigh = data["hrHigh"]; }
                if (data.hasKey("alarmDefault") && data["alarmDefault"] != null) { alarmDefault = data["alarmDefault"]; }
                // Marken: wie die Puls-Grenze IMMER vom Web übernehmen — es gibt kein
                // On-Watch-Gegenstück, das man damit überschreiben könnte.
                if (data.hasKey("runDistM") && data["runDistM"] != null) { runDistM = data["runDistM"]; }
                if (data.hasKey("runDistMode") && data["runDistMode"] != null) { runDistMode = data["runDistMode"]; }
                if (data.hasKey("alarmPatternDist") && data["alarmPatternDist"] != null) { alarmPatternDist = data["alarmPatternDist"]; }
                if (data.hasKey("runTimeS") && data["runTimeS"] != null) { runTimeS = data["runTimeS"]; }
                if (data.hasKey("runTimeMode") && data["runTimeMode"] != null) { runTimeMode = data["runTimeMode"]; }
                if (data.hasKey("alarmPatternTime") && data["alarmPatternTime"] != null) { alarmPatternTime = data["alarmPatternTime"]; }
                _store("alarm_config", {
                    "enabled" => data["alarmEnabled"], "high" => webHigh, "low" => webLow,
                    "ph" => alarmPatternHigh, "pl" => alarmPatternLow, "rep" => alarmRepeat,
                    "reps" => alarmRepeatS, "hrh" => alarmHrHigh, "phr" => alarmPatternHr,
                    "def" => alarmDefault,
                    "rd" => runDistM, "rdm" => runDistMode, "pd" => alarmPatternDist,
                    "rt" => runTimeS, "rtm" => runTimeMode, "pt" => alarmPatternTime });
            }
            // Foil-Liste (Auto-Alarm je Foil) übernehmen + cachen.
            if (data.hasKey("foils") && data["foils"] instanceof Lang.Array) {
                foils = data["foils"];
                _store("foils_config", foils);
            }
            // Off-Foil-Screen (Auto-Umschaltung) übernehmen + cachen.
            if (data.hasKey("offFoilView") && data["offFoilView"] instanceof Lang.Array
                    && data["offFoilView"].size() > 0) {
                offFoilView = _normView(data["offFoilView"]);
                _store("offfoil_config", offFoilView);
            }
            // Pausen-Ansicht (zwischen den Läufen) übernehmen + cachen. Fehlt der Key (alter
            // Server), bleibt der bisherige Wert — also der hartcodierte Default.
            if (data.hasKey("pauseView") && data["pauseView"] instanceof Lang.Array
                    && data["pauseView"].size() > 0) {
                pauseView = _normView(data["pauseView"]);
                _store("pause_config", pauseView);
            }
            // Wert-Skalen der Layout-Grafiken (nur (:layouts)-Builds; in LITE/ENG ein No-Op).
            _applyScales(data);
            _applyStorageBudget(data);
            Wege.merken(data);
            Ersatz.merken(data);   // Ersatz-Server-Liste speichern bzw. loeschen (Ersatz.mc)
            // Dynamische Layouts (nur (:layouts)-Builds; in LITE/ENG ist das ein No-Op).
            _layoutsFromConfig(data);
            // Canary-Meldung ist beim Server angekommen (wir sind im Erfolgspfad) -> erledigt.
            canaryPending = false;
            if (crashPending) {
                crashPending = false;
                try { Storage.deleteValue("crash_pend"); } catch (e4) { }
            }
            // Dasselbe fuer die Speicher-Meldung. deleteValue braucht keinen Platz, geht also
            // auch bei vollem Store; trotzdem in try, damit ein Fehlschlag nichts beendet.
            if (storageFullPending) {
                storageFullPending = false;
                try { Storage.deleteValue("storage_full_kb"); } catch (e3) { }
            }
            // Update-Hinweis: neuere im IQ-Store freigegebene Version als unsere? -> kurz einblenden.
            if (data.hasKey("latestVersion") && data["latestVersion"] != null) {
                if (_versionNewer(data["latestVersion"], Config.VERSION)) {
                    updateAvailable = true;
                    updateHintUntilMs = System.getTimer() + 5000;   // ~5 s einblenden
                }
            }
            initAlarmSelection();   // Default-Foil/Website vorauswählen (Start-Screen)
            _presetsApplied = true; // ab jetzt behalten on-watch-Änderungen Vorrang (bis App-Neustart)
            WatchUi.requestUpdate();
          } catch (e) {
            // Teil-Config evtl. übernommen; Rest ignorieren — kein Crash.
          }
        }
    }

    // Versionsvergleich "x.y.z": true, wenn a NEUER als b ist. Null-/Format-sicher.
    hidden function _versionNewer(a, b) as Lang.Boolean {
        if (!(a instanceof Lang.String) || !(b instanceof Lang.String)) { return false; }
        var pa = _parseVer(a);
        var pb = _parseVer(b);
        for (var i = 0; i < 3; i++) {
            if (pa[i] != pb[i]) { return pa[i] > pb[i]; }
        }
        return false;
    }

    hidden function _parseVer(s as Lang.String) as Lang.Array {
        var parts = [0, 0, 0];
        var seg = 0;
        var cur = 0;
        for (var i = 0; i < s.length(); i++) {
            var ch = s.substring(i, i + 1);
            if (ch.equals(".")) {
                if (seg < 2) { parts[seg] = cur; seg++; cur = 0; }
            } else {
                var d = ch.toNumber();
                if (d != null) { cur = cur * 10 + d; }
            }
        }
        parts[seg] = cur;
        return parts;
    }

    // Auto-Alarm eines gewählten Foils für die Session setzen (min/max in km/h).
    // alarmRepeat bleibt unangetastet (Website-Default; auf der Uhr pro Session umstellbar).
    // Manuelle Schwellen setzen (Alarm-Quelle "manual"). Ändert alarmEnabled NICHT (entkoppelt).
    (:full) function setManualThresholds(lo, hi) {
        speedLowKmh = lo;
        speedHighKmh = hi;
    }

    // Effektive Alarm-Schwellen: bei "foil" aus der gewählten Foil, sonst die manuellen Werte.
    // Rückgabe [lo, hi]. Fällt auf die manuellen/Website-Werte zurück, wenn keine Foil passt.
    (:full) function effThresholds() {
        if (alarmSource.equals("foil") && sessionFoilId != null) {
            for (var i = 0; i < foils.size(); i++) {
                if (foils[i]["id"] == sessionFoilId) {
                    return [foils[i]["min"], foils[i]["max"]];
                }
            }
        }
        return [speedLowKmh, speedHighKmh];
    }

    // Default-Auswahl für den Start-Screen setzen (nur wenn noch nichts gewählt).
    // ZWEI GETRENNTE DINGE, die hier bis 10.09.2026 verkoppelt waren:
    //   1. WELCHE FOIL man fährt — reine Metadaten der Session.
    //   2. WOHER die Alarm-Schwellen kommen (aus der Foil-Geometrie oder feste Website-Werte).
    // Wer im Profil feste Schwellen wählt („alarmDefault = fixed"), bekam vorher `sessionFoilId
    // = null` und auf dem Start-Screen „Foil: -" — obwohl er natürlich trotzdem auf einer Foil
    // steht. Der Server setzte beim Upload dann seinen Profil-Standard ein, die Uhr zeigte also
    // etwas anderes an als hinterher in der Session stand (Jan, 10.09.2026, Emulator).
    // Jetzt: die Foil wird IMMER vorgewählt (der Server sortiert den Profil-Standard nach vorne,
    // s. `_foil_alarm_list`), und nur die Alarm-QUELLE hängt an `alarmDefault`.
    // Master-Schalter für den Alarm selbst bleibt der Website-Alarm (manualAlarm).
    (:full) function initAlarmSelection() {
        // Default (Foil/Alarm) nur bis zum ersten erfolgreichen CONFIG setzen — so wird nach dem
        // Pairing der Default-Foil noch gesetzt (auch wenn beim ungepairten Start mangels Foils "-"
        // stand), aber eine eigene on-watch-Auswahl (_foilChosen) NIE überschrieben.
        if (_presetsApplied || _foilChosen) { return; }
        alarmEnabled = manualAlarm;                        // Web-Master = Alarm-Default an/aus
        if (foils.size() >= 1) {
            sessionFoilId = foils[0]["id"];                // Standard-Foil vorwählen (Metadaten)
            activeAlarmLabel = foils[0]["label"];
        } else {
            sessionFoilId = null;
            activeAlarmLabel = "-";
        }
        // Schwellen aus der Foil-Geometrie nur, wenn das Profil es so will — sonst die festen
        // Website-Werte (speedLowKmh/speedHighKmh), s. effThresholds().
        alarmSource = (alarmDefault.equals("foil") && foils.size() >= 1) ? "foil" : "manual";
    }

    // Nutzer hat on-watch selbst eine Foil (oder „keine") gewählt -> Default nie mehr überschreiben.
    (:full) function markFoilChosen() { _foilChosen = true; }

    // Von der Website geladene Ansichten übernehmen + cachen.
    (:full) function setScreensFromConfig(views) {
        if (!(views instanceof Lang.Array) || views.size() == 0) { return; }
        _store("views_config", views);
        screens = _buildScreens(views);
    }

    // views: Array von Ansichten (je Array von Feld-IDs). Leere Ansichten entfallen.
    (:full) hidden function _buildScreens(views) {
        var sc = [];
        for (var i = 0; i < views.size(); i++) {
            var v = views[i];
            if (!(v instanceof Lang.Array)) { continue; }
            var f = [
                v.size() > 0 ? v[0] : Config.FIELD_NONE,
                v.size() > 1 ? v[1] : Config.FIELD_NONE,
                v.size() > 2 ? v[2] : Config.FIELD_NONE];
            if (f[0] != Config.FIELD_NONE || f[1] != Config.FIELD_NONE || f[2] != Config.FIELD_NONE) {
                sc.add(f);
            }
        }
        if (sc.size() == 0) { sc.add([Config.FIELD_SPEED3S, Config.FIELD_HR, Config.FIELD_NONE]); }
        return sc;
    }

    function isRecording() { return _recording; }
    (:full) function sessionUuid() { return _sessionUuid; }

    // --- Start / Stop ---
    // LITE (Minimal-Recorder): nur GPS + FIT-Session — kein SensorLogger, kein Accel-Stream, keine Pause,
    // kein Layout-Canary. Zeitachse, Meta und Chunks genau wie unten, der Server sieht keinen Unterschied
    // zu einer GPS-only-Aufnahme der Vollfassung.
    (:lite) function start() {
        if (_recording) { return; }
        stopped = false;
        storageFull = false;
        _sessionUuid = _genUuid();
        _startedAt = Time.now();
        storageDropped = 0;
        _gpsChunkIndex = 0;
        _gpsBuf = [];
        var gsp = Storage.getValue("gps_sparen");
        _gZ = [[], [], 0, 0, 0, 0, (gsp instanceof Lang.Boolean) && gsp, false, [], 0, {}, 0, 0, 0, System.getTimer()];
        Wege.beiStart();
        _registerSession();
        _saveState(false);
        // Voller Object-Store: trotzdem aufnehmen (1.0.101), s. Vollfassung unten.
        runMark(PHASE_RECORD);
        _foiling = false; _enterStreak = 0; _exitStreak = 0; _runCount = 0;
        _runEndedMs = -100000;
        _runStartMs = 0; _runStartDist = 0.0; _runMaxSpeed = 0.0;
        _lastRunDurMs = 0; _lastRunDistM = 0.0; _lastRunMaxSpeed = 0.0; _lastRunAvgSpeed = 0.0;
        _lastRunStartMs = 0; _lastRunStartDist = 0.0; _minSpeedSeitEnde = 99.0; _runIstFortsetzung = false;
        _runMaxHr = 0; _lastRunMaxHr = 0;
        _sumRunDurMs = 0; _sumRunDistM = 0.0;
        // Aktivitaetstyp wie unten (Symbole per `has` pruefen, s. dort).
        var sessOpts = { :name => "Pumpfoil" };
        var owSub = (Activity has :SUB_SPORT_OPEN_WATER) ? Activity.SUB_SPORT_OPEN_WATER : null;
        if (activityType.equals("pumpfoil")) {
            sessOpts[:sport] = (Activity has :SPORT_GENERIC) ? Activity.SPORT_GENERIC : 0;
            if (owSub != null) { sessOpts[:subSport] = owSub; }
        } else if (activityType.equals("openwater")) {
            if (Activity has :SPORT_SWIMMING) { sessOpts[:sport] = Activity.SPORT_SWIMMING; }
            if (owSub != null) { sessOpts[:subSport] = owSub; }
        } else {
            if (Activity has :SPORT_SURFING) { sessOpts[:sport] = Activity.SPORT_SURFING; }
        }
        // Beschleunigung nur in die FIT, wenn der Server es schaltet (Garmin-Verknuepfung, Wege.mc) — der Lite-Build
        // selbst puffert weiter keinen Accel.
        _sensorLogger = null;
        if (Wege.fitAccel(false) && Toybox has :SensorLogging) {
            try { _sensorLogger = new SensorLogging.SensorLogger({:accelerometer => {:enabled => true}}); } catch (e) { _sensorLogger = null; }
            if (_sensorLogger != null) { sessOpts[:sensorLogger] = _sensorLogger; }
        }
        _fitSession = null;
        try {
            _fitSession = ActivityRecording.createSession(sessOpts);
        } catch (e) {
            _fitSession = null;
        }
        enableGps();
        _persistMeta();
        if (_fitSession != null) {
            try { _fitSession.start(); } catch (e) { _fitSession = null; }
        }
        _recording = true;
        Uploader.setRecording(true);
        Uploader.setActiveSession(_sessionUuid);
    }

    (:lite) function stop() {
        if (!_recording) { return; }
        Mem.messen(); Mem.sichern();
        // Rohdaten zuerst sicher schreiben (Vorlauf von Speicher sparen inklusive), FIT zuletzt — s. unten.
        try { Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:onPosition)); } catch (e) {}
        var vl = _gZ[0];
        for (var k = 0; k < vl.size(); k++) { _gpsBufAdd(vl[k]); }
        _gZ[0] = [];
        _flushGps(true);
        _recording = false;
        Uploader.setRecording(false);
        Uploader.setActiveSession(null);
        stopped = true;
        stoppedAtMs = System.getTimer();
        _saveState(true);
        if (_fitSession != null) {
            try { _fitSession.stop(); _fitSession.save(); } catch (e) {}
            _fitSession = null;
        }
        Wege.beiStop();
    }

    (:full) function start() {
        if (_recording) { return; }
        Sensoren.beiStart();   // GPS/Kreisel dieser Sportart fuer die ganze Aufnahme festhalten (Sensoren.mc)
        stopped = false;
        storageFull = false;
        _paused = false; _pausedMs = 0; _pauseStartedMs = 0; _pauseBeiMs = 0; _pauseListe = [];
        _sessionUuid = _genUuid();
        _startedAt = Time.now();
        _accelChunkIndex = 0;
        storageDropped = 0;
        _maxSpdSeen = 0.0;
        _spdMaxClean = [0.0, 0.0, 0.0, 0.0];
        _accelT0 = {};
        _accelBufT0 = null;
        _gpsChunkIndex = 0;
        _accelBuf = new [0]b;
        _accelCount = 0;
        _gpsBuf = [];
        // je Uhr in „Meine Uhren"; der Server schickt die Voreinstellung nach der gemessenen Ablage.
        // FEHLT sie (frisch installiert, Aufnahme vor dem ersten Config-Abruf) -> AUS, wie bis 1.0.91.
        // Bis zum S62-Test am 09.10.2026 hiess es „fehlt -> an": eine frische App auf einer Uhr mit viel
        // Speicher (S62, Server-Standard aus) sparte dann trotzdem, und unter 6 km/h kam eine LEERE
        // Session an (#14076).
        var gsp = Storage.getValue("gps_sparen");
        // Zeit der letzten Position (12) mitnehmen: GPS laeuft seit App-Start, sie gilt weiter.
        // (14) System.getTimer() beim Start = Nullpunkt der ms-Zeitachse (s. _elapsedMs).
        _gZ = [[], [], 0, 0, 0, 0, (gsp instanceof Lang.Boolean) && gsp && !Sensoren.eigen(), false, [], 0, {}, 0, _gZ[12], 0, System.getTimer()];
        // _hasGpsFix NICHT zurücksetzen: GPS läuft seit App-Start vorgewärmt weiter. Ob er noch
        // FRISCH ist, sagt hasGpsFix() (s. gpsPoor) — sonst „GPS suchen" mitten in der Aufnahme.
        _syncTickCounter = 0;
        Wege.beiStart();
        Sensoren.wege(_sessionUuid);
        _registerSession();
        _saveState(false);
        // Object-Store voll: trotzdem aufnehmen, mit und ohne Garmin-Verknuepfung (1.0.101, Jan 06.11.2026). Bis 1.0.100
        // startete die Aufnahme ohne Verknuepfung gar nicht — dann gab es auch keine FIT-Datei. Die FIT-Session liegt in
        // Garmins eigenem Aktivitaetsspeicher: mit Verknuepfung kommt sie ueber Garmin Connect, ohne bleibt der FIT-Import.
        // Und die Uhr bekommt `gc` nur ueber das Handy — wer ohne Handy faehrt (Sync per Garmin Express), haette nie
        // davon profitiert. Unsere Roh-Chunks scheitern still in `_store` (StorageFullException, seit 1.0.92) — genau wie
        // schon immer, wenn der Puffer MITTEN in einer Aufnahme vollaeuft. Der rote Hinweis bleibt stehen.
        _armCanary();
        runMark(PHASE_RECORD);
        // Lauferkennung zurücksetzen.
        _foiling = false; _enterStreak = 0; _exitStreak = 0; _runCount = 0;
        _runEndedMs = -100000;
        LaufLuecke.reset();
        LaufRand.reset();
        _runStartMs = 0; _runStartDist = 0.0; _runMaxSpeed = 0.0;
        _lastRunDurMs = 0; _lastRunDistM = 0.0; _lastRunMaxSpeed = 0.0; _lastRunAvgSpeed = 0.0;
        _lastRunStartMs = 0; _lastRunStartDist = 0.0; _minSpeedSeitEnde = 99.0; _runIstFortsetzung = false;
        _runMaxHr = 0; _lastRunMaxHr = 0;
        _sumRunDurMs = 0; _sumRunDistM = 0.0;
        resetMarks();

        // Roh-Accel ist OPTIONAL: ältere/abweichende Geräte ohne SensorLogging bzw.
        // ohne Roh-Beschleunigungs-Stream zeichnen GPS-only auf (Server -> gps_only).
        // Im "gps"-Modus (speicherarme Uhren) bewusst KEIN Accel -> minimaler Speicher.
        _accelOn = false;
        var gpsOnly = (recordMode.equals("gps") || _isLowMem()) && !Sensoren.eigen();
        _accelHz = (recordMode.equals("lite") && !Sensoren.eigen()) ? ACCEL_HZ_LITE : ACCEL_HZ;
        var logger = null;
        // Beschleunigung in die FIT: bisher nur ohne gpsOnly; jetzt entscheidet der Server (Wege.fitAccel), Standard
        // wie bisher. Speicherarme Uhren mit Garmin-Verknuepfung bekommen sie so ueber Garmin Connect (05.11.2026).
        if (Wege.fitAccel(!gpsOnly) && Toybox has :SensorLogging) {
            try {
                logger = Sensoren.logger();   // mit Kreisel, wenn die Sportart ihn will
                if (logger == null) { logger = new SensorLogging.SensorLogger({:accelerometer => {:enabled => true}}); }
            } catch (e) {
                logger = null;
            }
        }
        _sensorLogger = logger;

        // SensorLogger nur mitgeben, wenn vorhanden (sonst normale FIT-Session).
        // FIT-Session ist für Garmin Connect + Live-Stats; schlägt sie fehl, zeichnen
        // wir trotzdem unsere Rohdaten-Chunks (GPS/Accel) auf — Priorität: nichts verlieren.
        // Aktivitätstyp wählbar:
        //  - "pumpfoil": generic + Freiwasser-SubSport + Name "Pumpfoil" -> Garmin Connect zeigt
        //    "Pumpfoil" als Aktivitätstyp (wie andere Pumpfoil-Apps), behält aber die Wasser-Kategorie.
        //  - "openwater": Freiwasserschwimmen.
        //  - sonst: Surfen.
        // WICHTIG: Sport-/SubSport-Konstanten per `has` PRÜFEN, bevor wir sie referenzieren —
        // alte Geräte (z. B. fēnix 5) kennen SPORT_GENERIC/SUB_SPORT_OPEN_WATER u. U. nicht;
        // ein direkter Zugriff wirft "Symbol Not Found" schon BEIM AUFBAU des Literals (nicht per
        // try/catch fangbar). Fehlt ein Symbol -> Feld weglassen (createSession nimmt Default).
        // So generisch für ALLE Geräte, ohne Pro-Gerät-Sportartenliste.
        var sessOpts = { :name => "Pumpfoil" };
        var owSub = (Activity has :SUB_SPORT_OPEN_WATER) ? Activity.SUB_SPORT_OPEN_WATER : null;
        if (activityType.equals("pumpfoil")) {
            // SPORT_GENERIC == 0 (FIT-Standard); fehlt das Symbol, den Zahlenwert nehmen.
            sessOpts[:sport] = (Activity has :SPORT_GENERIC) ? Activity.SPORT_GENERIC : 0;
            if (owSub != null) { sessOpts[:subSport] = owSub; }
        } else if (activityType.equals("openwater")) {
            if (Activity has :SPORT_SWIMMING) { sessOpts[:sport] = Activity.SPORT_SWIMMING; }
            if (owSub != null) { sessOpts[:subSport] = owSub; }
        } else {
            if (Activity has :SPORT_SURFING) { sessOpts[:sport] = Activity.SPORT_SURFING; }
        }
        var ohneFoil = Sensoren.aktivitaet();   // Sportart ohne GPS: eigener Name und Typ (Sensoren.mc)
        if (ohneFoil != null) { sessOpts = ohneFoil; }
        if (logger != null) { sessOpts[:sensorLogger] = logger; }
        _fitSession = null;
        try {
            _fitSession = ActivityRecording.createSession(sessOpts);
        } catch (e) {
            _fitSession = null;
        }
        if (ohneFoil == null) { FitFelder.anlegen(_fitSession); }   // eigene Felder in Garmin Connect (nur VOLL-Build, s. FitFelder.mc)

        // GPS kontinuierlich. Ohne GPS ist es seit der Wahl der Sportart aus — hier nichts mehr anfassen.
        if (!Sensoren.ohneGps()) { startGps(); }

        // Roh-Accel-Stream (falls das Gerät es bietet + nicht GPS-only). period<=4 s.
        // Rate je Modus (full=25, lite=10). Kann ein Gerät es nicht, bleibt es GPS-only.
        if (!gpsOnly && Sensor has :registerSensorDataListener) {
            try {
                if (!Sensoren.abonnieren(method(:onAccel), ACCEL_HZ)) {
                    Sensor.registerSensorDataListener(method(:onAccel), {
                        :period => 1,
                        :accelerometer => { :enabled => true, :sampleRate => ACCEL_HZ }
                    });
                }
                _accelOn = true;
            } catch (e) {
                _accelOn = false;
            }
        }

        _persistMeta();
        // Die auf der Uhr gewählte Foil BLEIBT über Sessions hinweg erhalten (Meta ist schon
        // persistiert). Erst ein kompletter App-Neustart setzt via initAlarmSelection wieder den
        // Default — kein Reset pro Session (sonst fiele die nächste Session ungewollt auf Default).
        if (_fitSession != null) {
            try { _fitSession.start(); } catch (e) { _fitSession = null; }
        }
        _recording = true;
        Uploader.setRecording(true);   // Auto-Retry pausieren: kein Sync während der Aufnahme
        Uploader.setActiveSession(_sessionUuid);   // diese eine Session bleibt beim Sync draussen
    }

    (:full) function stop() {
        if (!_recording) { return; }
        Mem.messen(); Mem.sichern();
        // Aus der Pause heraus gestoppt: das offene Fenster noch schliessen, sonst endet die
        // Session am Server um diese Pause zu frueh.
        if (_paused) {
            var offen = System.getTimer() - _pauseStartedMs;
            if (offen > 0) { _pausedMs += offen; _pauseListe.add([_pauseBeiMs, offen]); }
        }
        // Reihenfolge so, dass die Rohdaten SICHER geschrieben werden, bevor irgendeine
        // FIT-Operation fehlschlagen könnte — kein Crash darf die letzten Chunks kosten.
        try { Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:onPosition)); } catch (e) {}
        if (_accelOn) {
            try { Sensor.unregisterSensorDataListener(); } catch (e) {}
            _flushAccel(true);
        }
        Sensoren.stopp(_sessionUuid, _elapsedMs());
        // Speicher sparen: den GPS-Vorlauf (bis 33 s) zum Schluss immer mitnehmen — sonst endet eine
        // Aufnahme, in der man nie 3 s ueber 6 km/h war, ganz ohne Daten (kein Ort, keine Endzeit).
        var vl = _gZ[0];
        for (var k = 0; k < vl.size(); k++) { _gpsBufAdd(vl[k]); }
        _gZ[0] = [];
        _flushGps(true);
        _recording = false;
        Uploader.setPauseSync(false);   // ab hier ist der REGULAERE Abschluss zustaendig
        _clearCanary();                 // sauber beendet -> kein Absturz-Verdacht
        Uploader.setRecording(false);   // Aufnahme vorbei -> Auto-Retry wieder erlaubt
        Uploader.setActiveSession(null);
        stopped = true;   // -> Erfolgs-/Upload-Screen
        stoppedAtMs = System.getTimer();
        // Session als abgeschlossen markieren und SICHER in Storage persistieren.
        // Bleibt im sessions-Index, bis vollständig hochgeladen+bestätigt.
        _saveState(true);
        // FIT-Session zuletzt schließen — schlägt das fehl, sind unsere Chunks längst sicher.
        if (_fitSession != null) {
            // Laeuft beim Stopp noch ein Lauf, zaehlt er ganz oder gar nicht (Anzahl, Summen, laengster) — wie am Server ab der
            // Mindestdauer. Bis 27.12.2026 steckte er in den Summen, aber nicht in der Anzahl und nicht im laengsten Lauf.
            var gilt = _foiling && (_runIstFortsetzung || runDurationMs() >= MIN_RUN_MS);
            var offen = !gilt ? 0 : (_runIstFortsetzung ? _runCount : _runCount + 1);
            FitFelder.abschluss(gilt ? offen : _runCount, gilt ? allRunsDistanceM() : _sumRunDistM,
                gilt ? allRunsDurationMs() : _sumRunDurMs, maxSpeed(), offen, gilt ? runDistanceM() : 0.0);
            try { _fitSession.stop(); _fitSession.save(); } catch (e) {}
            FitFelder.weg();   // erst jetzt, s. FitFelder.abschluss
            _fitSession = null;
        }
        // BEWUSST KEIN Upload direkt beim Stopp: ein makeWebRequest im Stopp-Moment
        // könnte fehlschlagen/abstürzen -> Risiko für die gerade aufgenommene Session.
        // Daten liegen sicher in Storage; hochgeladen wird erst beim nächsten App-Start
        // bzw. manuell über Einstellungen -> Upload/Sync.
        Wege.beiStop();
        Sensoren.beiStop();
    }

    // Aufnahme VERWERFEN (Phase-2-Halten, 6 s): stoppen OHNE zu speichern/hochladen und
    // alle bereits geschriebenen Rohdaten der laufenden Session löschen. Kein Erfolgs-Screen.
    (:full) function discard() {
        if (!_recording) { return; }
        try { Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:onPosition)); } catch (e) {}
        if (_accelOn) { try { Sensor.unregisterSensorDataListener(); } catch (e) {} }
        _recording = false;
        _clearCanary();                 // bewusst verworfen ist auch „sauber beendet"
        Uploader.setRecording(false);
        Uploader.setActiveSession(null);
        _purgeCurrent();
        FitFelder.weg();
        // FIT verwerfen statt speichern (fällt bei fehlendem discard auf save+ignorieren zurück).
        if (_fitSession != null) {
            try {
                if (_fitSession has :discard) { _fitSession.discard(); } else { _fitSession.stop(); _fitSession.save(); }
            } catch (e) {}
            _fitSession = null;
        }
        stopped = false;   // kein „Gespeichert"-Screen -> zurück zum Start-Screen
        Wege.beiStop();
        Sensoren.beiStop();
    }

    function isPaused() { return _paused; }

    // Aufnahme PAUSIEREN: Sensoren aus + FIT-Timer anhalten, Session/Puffer offen lassen.
    // Bereits gepufferte Rohdaten werden geflusht; die Zeitbasis läuft über _pausedMs lückenlos
    // weiter (kein Loch im Accel-Stream). Fortsetzen mit resume().
    (:full) function pause() {
        if (!_recording || _paused) { return; }
        _paused = true;
        _pauseStartedMs = System.getTimer();
        _pauseBeiMs = _elapsedMs();   // Position der Pause auf der Sample-Achse (s. _pauseListe)
        TanzWeg.pause();
        try { Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:onPosition)); } catch (e) {}
        if (_accelOn) {
            try { Sensor.unregisterSensorDataListener(); } catch (e) {}
            _flushAccel(true);
        }
        _flushGps(true);
        if (_fitSession != null) { try { _fitSession.stop(); } catch (e) {} }
        _saveState(false);
        // PAUSE = Gelegenheit zum Hochladen. Der FIT-Timer ist gestoppt, aus Garmins Sicht laeuft
        // keine Aktivitaet mehr — die Uebertragung ist hier also moeglicherweise erlaubt (waehrend
        // der Aufnahme lehnt die Uhr sie ab). Wenn nicht, scheitert der Versuch still und der
        // Backoff greift; nichts geht kaputt.
        // WARUM das wichtig ist (13.08., zwei Instinct-2-Nutzer): der Uhr-Speicher ist bei ~158 KB
        // voll. Liegt eine alte Session noch drauf, verwirft _flushGps die Puffer der NEUEN und der
        // Nutzer verliert die Session bis auf den letzten Chunk. Wer am Steg pausiert, verschafft
        // sich damit selbst Platz. Die LAUFENDE Session bleibt ausgeschlossen (setActiveSession).
        Uploader.setRecording(false);
        // Die laufende Session DARF in der Pause mitgehen — als TEIL-Upload (Jan, 10.09.2026:
        // „waere doch schoen wenn man dann schonmal auf dem Handy die Laeufe bis dahin anschauen
        // koennte"). Der Server rechnet schon von sich aus weiter, sobald Chunks nachkommen
        // (`_nachrechnen_faellig`), und haelt die Session auf `status = live` — die Uhr darf ihre
        // Daten also NICHT wegwerfen. Genau das stellt `Uploader.setPauseSync` sicher: die
        // laufende Session wird nie mit /complete abgeschlossen und nie lokal aufgeraeumt.
        Uploader.setPauseSync(true);
        try {
            Uploader.watch().reset();
            Uploader.syncAll();
        } catch (e) { }
    }

    // Aufnahme FORTSETZEN: Pausendauer aufaddieren (Stream bleibt lückenlos), Sensoren + FIT-Timer
    // wieder scharf.
    (:full) function resume() {
        if (!_recording || !_paused) { return; }
        var dauer = System.getTimer() - _pauseStartedMs;
        _pausedMs += dauer;
        if (dauer > 0) { _pauseListe.add([_pauseBeiMs, dauer]); }
        _paused = false;
        LaufLuecke.reset();            // eine Luecke ueber die Pause hinweg ist keine (s. LaufLuecke.mc)
        LaufRand.leeren();
        Uploader.setPauseSync(false);  // Teil-Upload der laufenden Session beenden
        Uploader.setRecording(true);   // Aufnahme laeuft wieder -> kein Sync (s. pause())
        startGps();
        if (_accelOn) {
            try {
                if (!Sensoren.abonnieren(method(:onAccel), ACCEL_HZ)) {
                    Sensor.registerSensorDataListener(method(:onAccel), {
                        :period => 1,
                        :accelerometer => { :enabled => true, :sampleRate => ACCEL_HZ }
                    });
                }
            } catch (e) { _accelOn = false; }
        }
        if (_fitSession != null) { try { _fitSession.start(); } catch (e) {} }
    }

    // Alle Storage-Keys der LAUFENDEN Session löschen + aus dem sessions-Index nehmen.
    (:full) hidden function _purgeCurrent() as Void {
        if (_sessionUuid == null) { return; }
        for (var i = 0; i <= _accelChunkIndex; i++) { Storage.deleteValue("ca_" + _sessionUuid + "_" + i); Sensoren.loeschen(_sessionUuid, i); }
        Sensoren.allesWeg(_sessionUuid);
        for (var i = 0; i <= _gpsChunkIndex; i++) { Storage.deleteValue("cg_" + _sessionUuid + "_" + i); }
        Storage.deleteValue("state_" + _sessionUuid);
        Storage.deleteValue("meta_" + _sessionUuid);
        Storage.deleteValue("sa_" + _sessionUuid);
        Storage.deleteValue("sg_" + _sessionUuid);
        var arr = Storage.getValue("sessions");
        if (arr instanceof Lang.Array) {
            var j = arr.indexOf(_sessionUuid);
            if (j >= 0) { arr.remove(_sessionUuid); _store("sessions", arr); }
        }
    }

    // --- Persistenter Multi-Session-Zustand (für robusten Sync) ---
    // Storage-Schreibzugriff mit Schutz: ist der App-Object-Store voll, wirft setValue
    // eine Exception -> wir fangen sie ab (kein „IQ!"-Crash), merken storageFull und melden
    // es der UI. So gehen schlimmstenfalls die jüngsten Sekunden verloren statt der App.
    hidden function _store(key, value) {
        // GPS-/Accel-Bloecke vom Server abgeschaltet (Wege.mc): so tun, als waere geschrieben — die Aufnahme laeuft
        // weiter, Meta und Zustand werden gespeichert (Zuordnung der Garmin-FIT am Server).
        if (Wege.blockiert(key)) { return true; }
        try {
            Storage.setValue(key, value);
            return true;
        } catch (e instanceof Lang.StorageFullException) {
            storageFull = true;
            _noteStorageFull();
            return false;
        } catch (e) {
            // Kein voller Speicher (falscher Typ, Wert ueber 32 KB …): bis 1.0.91 galt JEDER Fehler als
            // „voll" — rote Meldung ohne Grund, und die Meldung an den Server drueckte die gemessene
            // Speichergrenze dieses Modells. Jetzt nur den Schreibversuch verwerfen.
            return false;
        }
    }

    // Speicher ist voll — das dem Server melden, obwohl wir gerade nicht schreiben koennen.
    //
    // Der Knackpunkt: der ERSTE Schreibzugriff beim Start ist die Boot-Marke selbst
    // (`layout_boot_canary`). Ist der Store voll, scheitert schon die, und eine Diagnose-Notiz
    // liesse sich genauso wenig ablegen — die Meldung waere nie zustande gekommen. Deshalb zwei
    // Wege, in dieser Reihenfolge:
    //   1. PLATZ SCHAFFEN und notieren. `layouts_config` ist ein reiner Cache und kommt beim
    //      naechsten Config-Abruf wieder — den opfern wir fuer die Diagnose. Danach passt die
    //      kleine Zahl fast sicher.
    //   2. SOFORT senden, wenn das Telefon dran ist. Ohne Verbindung bleibt es bei 1, und die
    //      Meldung geht beim naechsten Start mit dem Config-Abruf raus (sie bleibt dank
    //      `storage_full_kb` liegen, bis der Server sie bestaetigt hat).
    hidden function _noteStorageFull() {
        var kb = 0;
        try { kb = Uploader.pendingKb(); } catch (e) { }
        storageFullKb = kb;
        storageFullPending = true;
        // NUR EINMAL pro App-Start melden. Ist der Store wirklich voll, scheitert JEDER Write —
        // beim Aufnehmen im Sekundentakt. Ohne diese Bremse schickt die Uhr pro Fehlschlag einen
        // Config-Abruf; im Test mit fuenf erzwungenen Fehlschlaegen kamen prompt fuenf Meldungen
        // beim Server an. Gezaehlt werden soll das Ereignis „Store war voll", nicht jeder Write.
        if (_sfNoted) { return; }
        _sfNoted = true;
        try { Storage.setValue("storage_full_kb", kb); } catch (e) {
            try { Storage.deleteValue("layouts_config"); } catch (e2) { }
            try { Storage.setValue("storage_full_kb", kb); } catch (e3) { }
        }
        // Sofortversuch nur, wenn eine Verbindung besteht und keine Aufnahme laeuft (Garmin
        // blockt das Netz waehrend der Aktivitaet ohnehin).
        try {
            if (!isRecording() && System.getDeviceSettings().phoneConnected) { fetchConfig(); }
        } catch (e) { }
    }

    hidden function _registerSession() {
        var arr = Storage.getValue("sessions");
        if (!(arr instanceof Lang.Array)) { arr = []; }
        if (arr.indexOf(_sessionUuid) < 0) {
            arr.add(_sessionUuid);
            _store("sessions", arr);
        }
    }

    hidden function _saveState(completed) {
        _store("state_" + _sessionUuid, {
            "uuid" => _sessionUuid,
            "started_at" => _startedAt.value(),
            "accel_chunks" => _accelChunkIndex,
            "accel_t0" => _accelT0,
            "gps_chunks" => _gpsChunkIndex,
            // Samples statt nur Chunks: mit Speicher-Sparen endet an jeder Luecke ein ANGEFANGENER
            // Chunk. Pauschal 9 KB je Chunk gerechnet, haette eine Session mit 20 Laeufen ~90 KB zu viel
            // gezeigt -> Warnung und Umschalten auf nur GPS viel zu frueh (Uploader.pendingKb).
            "accel_n" => _gZ[9],
            "accel_t1" => _gZ[10],
            "completed" => completed,
            // Wanduhr-Ende: ohne GPS-Bloecke (Datenwege aus) kann der Server es sonst nicht berechnen.
            "ended_at" => completed ? Time.now().value() : null,
            "pauses" => _pauseListe
        });
    }

    // 1-Hz-Tick (vom Delegate): Live-Anzeige aus Activity.Info speisen. Das ist die
    // zuverlässige Quelle (auch bei FIT-Wiedergabe im Simulator), unabhängig davon, ob
    // Positions-Callbacks feuern.
    function tick() as Void {
        // Komplett abgesichert: ein Fehler im 1-Hz-Tick darf weder die laufende
        // Aufnahme noch die App beenden (Aufzeichnung läuft im Hintergrund weiter).
        try {
            _gnssWachhund();
            // Reverse-Pairing pollt auch im Idle (alle ~3 s), solange ein Code aktiv ist — auch wenn
            // die Uhr schon verbunden ist: das Ueberschreiben einer bestehenden Verknuepfung
            // (startPairing) holte sonst nie den neuen Token ab, der Code blieb ewig stehen
            // (FR55, 14.10.2026; seit dem Ueberschreiben-Feature vom 29.06. so).
            if (!_claimToken.equals("")) {
                _pairPollCtr++;
                if (_pairPollCtr >= 3) { _pairPollCtr = 0; _pollPairing(); }
            }
            if (!_recording) { PhoneRec.tickIdle(); _maybeAutoStart(); return; }
            if (_paused) { return; }   // pausiert: keine Lauf-Erkennung/Alarm, nur Anzeige
            var act = Activity.getActivityInfo();
            if (act == null) { return; }
            var spd = _saneSpeed(act.currentSpeed);
            if (gpsPoor()) { spd = 0.0; }   // s. _gpsQuality: kein Vertrauen -> keine Phantom-Laeufe
            var mk = _spdMaxClean as Lang.Array<Lang.Float>;
            mk[_burstPos % 3] = _maxKandidat(spd);   // _burstPos zaehlt modulo 15, also auch modulo 3 lueckenlos
            var mlo = mk[0] < mk[1] ? mk[0] : mk[1];
            var mhi = mk[0] < mk[1] ? mk[1] : mk[0];
            mk[3] = mk[2] < mlo ? mlo : (mk[2] > mhi ? mhi : mk[2]);   // Median aus drei
            _currentHr = act.currentHeartRate;
            _speedRing[_speedRingPos] = spd;
            _speedRingPos = (_speedRingPos + 1) % SPEED_AVG_SAMPLES;
            _checkAlarm(speed3s());
            var distJetzt = distanceM();
            var tJetzt = elapsedTimeMs();
            _updateRun(speed3sMed(), spd, distJetzt, tJetzt);
            FitFelder.sekunde(_foiling);
            if (_foiling) { _checkMarks(distJetzt, tJetzt); }
            // KEIN Live-Upload während der Aktivität: Garmin meldet sonst „Übertragung
            // während der Aktivität nicht möglich". Chunks landen laufend in Storage
            // (onAccel/onPosition); hochgeladen wird erst nach Stopp bzw. auf der
            // Upload-Seite (Idle).
        } catch (e) {
            // Live-Anzeige/Alarm-Fehler ignorieren — die Rohdaten-Erfassung in den
            // Sensor-Callbacks läuft unabhängig davon weiter.
        }
    }

    // Auto-Start: im Idle bei anhaltender Fahrt-Geschwindigkeit die Aufnahme starten.
    // Nicht direkt nach einem Stopp (stopped) und nur mit GPS-Fix; kurze Vibration als
    // Bestätigung, damit man weiß, dass jetzt aufgezeichnet wird.
    hidden function _maybeAutoStart() as Void {
        if (!autoStartOn() || stopped || !startVorne || !hasGpsFix()) { _autoStreak = 0; _idleTicks = 0; return; }
        // Vorlauf: erst nach AUTO_START_LEAD s auf dem Start-Screen scharf schalten (Zeit, um
        // z.B. ins Einstellungs-Menü zu wechseln). Zähler wird bei Aufnahme/Stopp/GPS-Verlust
        // zurückgesetzt -> startet nach Session-Ende erneut.
        if (_idleTicks < AUTO_START_LEAD) { _idleTicks++; _autoStreak = 0; return; }
        if (_idleSpeed >= AUTO_START_MPS) {
            _autoStreak++;
            if (_autoStreak >= AUTO_START_DWELL) {
                _autoStreak = 0;
                if (Attention has :vibrate) {
                    Attention.vibrate([new Attention.VibeProfile(75, 200), new Attention.VibeProfile(0, 100), new Attention.VibeProfile(75, 200)]);
                }
                start();
            }
        } else {
            _autoStreak = 0;
        }
    }

    // Kurzlabel des Aufzeichnungsmodus für den Start-Screen (zeigt, ob die Config geladen wurde):
    // "25 Hz" (full) | "10 Hz" (lite/sparsam) | "GPS" (nur GPS, ohne Hz-Zahl).
    (:full) function recordRateLabel() {
        if (Sensoren.gyro()) { return ACCEL_HZ.format("%d") + " Hz + Gyro"; }
        if (recordMode.equals("gps") || _isLowMem()) { return "GPS"; }
        var hz = recordMode.equals("lite") ? ACCEL_HZ_LITE : ACCEL_HZ;
        return hz.format("%d") + " Hz";
    }

    // Speicherarme Uhr? watchApp-Budget ~96 KB (z. B. Instinct 2): der Roh-Accel-Stream +
    // FIT-Accel-Puffer sprengen beim Session-Start das Budget ("IQ!"-OOM) -> auf solchen
    // Geräten GPS-only erzwingen (Server wertet als gps_only, kein Pump — wie FR55).
    // Einmal geprüft + gecacht. Schwelle knapp über 96 KB (98304).
    (:lite) hidden function _isLowMem() { return true; }
    (:full) hidden function _isLowMem() {
        if (_lowMem == null) {
            _lowMem = false;
            try {
                var st = System.getSystemStats();
                if (st != null && (st has :totalMemory) && st.totalMemory != null
                        && st.totalMemory <= 100000) {
                    _lowMem = true;
                }
            } catch (e) {
                _lowMem = false;
            }
        }
        return _lowMem;
    }

    // Accel-Chunk-Zielgröße. Auf speicherknappen Uhren (≤128 KB, z. B. fenix5/6, fr55/245/645/935)
    // kleiner: senkt den RAM-Peak beim Aufnehmen (_accelBuf) UND beim Upload (base64+JSON+HTTP je
    // Chunk) → keine OOM-Crashes über lange Sessions / große Uploads (Feld-Feedback, fenix 5).
    // Große Uhren behalten 1500 (volle Payload, weniger Round-Trips). Einmal geprüft + gecacht.
    // GPS-Chunk-Zielgroesse — dasselbe Muster wie `_accelChunkTarget()` darunter, und aus einem
    // Grund, der am 17.09.2026 im Emulator belegt wurde.
    //
    // BEFUND: die Instinct-2-Klasse (96 KB) stirbt waehrend der Aufnahme mit „IQ!". Der
    // aufgeloeste Stack zeigt genau hierhin:
    //     onPosition -> _flushGps -> _store -> Storage.setValue
    // Ein GPS-Chunk sind 120 Samples a ~40 B JSON ≈ 5 KB, die beim Schreiben AM STUECK
    // serialisiert werden muessen. `_store` faengt zwar die „Object Store voll"-Ausnahme ab —
    // ein Out-of-Memory ist in Monkey C aber NICHT abfangbar.
    //
    // Warum die Groesse der EINZELANFORDERUNG der Hebel ist und nicht der freie Speicher
    // insgesamt: im Emulator kippte 1.0.86 bei 85,6 von 91,8 kB (6,2 kB frei), 1.0.80 bei 77,5
    // (14,3 kB FREI). Beide nach rund 12 kB Zuwachs, also nach zwei bis drei geschriebenen
    // Bloecken — vier bis sechs Minuten Aufnahme. Genau dort liegen die Sessions der Betroffenen
    // (Fahrer C: 0,1 bis 8 Minuten, zusammen 0,25 Foil-km). Mit 14,3 kB frei scheitert (Fall 2026-09-17-i)
    // keine 5-KB-Anforderung an Platzmangel — sie scheitert an FRAGMENTIERUNG. Dagegen hilft
    // nur, kleiner anzufordern.
    //
    // WAS NICHT HALF, gepruefte Sackgasse: Code einsparen. Zwischen 1.0.80 und 1.0.86 ist die
    // App um 8.208 B gewachsen, 1.0.80 startet entsprechend 7,3 kB tiefer — und stuerzt trotzdem
    // nach derselben Datenmenge ab. Der Sockel verschiebt sich, die Reichweite nicht.
    //
    // Preis: viermal so viele GPS-Round-Trips beim Upload auf diesen Uhren. Das ist der Tausch,
    // den wir eingehen — ein Round-Trip mehr kostet Sekunden, ein Absturz die ganze Session.
    (:lite) hidden function _gpsChunkTarget() { return GPS_CHUNK_SAMPLES_LOWMEM; }
    (:full) hidden function _gpsChunkTarget() {
        if (_gpsTgt == null) {
            _gpsTgt = GPS_CHUNK_SAMPLES;
            try {
                var st = System.getSystemStats();
                if (st != null && (st has :totalMemory) && st.totalMemory != null
                        && st.totalMemory <= 131072) {
                    _gpsTgt = GPS_CHUNK_SAMPLES_LOWMEM;
                }
            } catch (e) {
            }
        }
        return _gpsTgt;
    }

    (:full) hidden function _accelChunkTarget() {
        if (_accelTgt == null) {
            _accelTgt = ACCEL_CHUNK_SAMPLES;   // Default 1500
            try {
                var st = System.getSystemStats();
                if (st != null && (st has :totalMemory) && st.totalMemory != null
                        && st.totalMemory <= 131072) {
                    _accelTgt = 750;           // ~6 KB base64 statt ~12 KB
                }
            } catch (e) {
            }
        }
        return _accelTgt;
    }

    // Für den Start-Screen: ist Auto-Start aktiv (zum Einblenden des Hinweises)?
    (:layouts) function autoStartOn() { return autoStart && !Sensoren.ohneGps(); }   // haengt am GPS-Tempo
    (:nolayouts) function autoStartOn() { return autoStart; }
    // Auto-Start scharf (Vorlauf-Countdown durch)?
    function autoArmed() { return hasGpsFix() && _idleTicks >= AUTO_START_LEAD; }
    // Verbleibende Vorlauf-Sekunden für die Countdown-Anzeige (0 = scharf).
    function autoLead() { var r = AUTO_START_LEAD - _idleTicks; return (r < 0) ? 0 : r; }
    // Auto-Start auf der Uhr umschalten (Einstellungs-Menü) + persistieren.
    // On-Watch-Toggle nur live (kein _store) -> bleibt bis App-Neustart, dann wieder Web-Preset (Cache).
    function toggleAutoStart() { autoStart = !autoStart; _idleTicks = 0; }
    // Vorlauf-Countdown zurücksetzen — beim (Wieder-)Betreten des Start-Screens aufrufen
    // (z.B. Rückkehr aus dem Menü), damit die 10 s neu laufen.
    function resetAutoLead() { _idleTicks = 0; }

    // GPS-State-Machine für die Live-Lauferkennung (1-Hz-Tick).
    // Gibt true zurück, wenn gerade ein Lauf zu Ende ging.
    hidden function _updateRun(v3, vInst, dist, tMs) {
        LaufRand.tick(tMs, dist, v3);
        if (!_foiling) {
            LaufLuecke.trennen = false;   // nur im Lauf von Bedeutung (s. LaufLuecke.mc)
            // Kleinsten Wert seit dem Lauf-Ende IMMER mitfuehren — auch waehrend des Cooldowns.
            // Genau dort zeigt sich ein echter Stopp (absinken/stehen), und genau dort hat die
            // Uhr bisher weggeschaut.
            if (vInst < _minSpeedSeitEnde) { _minSpeedSeitEnde = vInst; }
            // Re-Arm-Cooldown gegen Phantom-Laeufe beim Zurueckschwimmen — aber NUR, wenn
            // wirklich gestoppt wurde. Ohne Stopp ist das die Fortsetzung desselben Laufs
            // (Touchdown zwischen zwei Pumps); die blinde 25-s-Sperre hat dabei den halben Lauf
            // verschluckt (belegt an den Fotos einer Nutzerin vom 30.08.: Uhr 66 m/20 s, Server 144 m/41 s
            // — die Sperre begann genau beim Einbruch und endete 27 s spaeter).
            var gesperrt = (tMs - _runEndedMs < RUN_REARM_COOLDOWN_MS) && (_minSpeedSeitEnde < NOSTOP_MPS);
            if (gesperrt) {
                _enterStreak = 0;
            } else {
                _enterStreak = (v3 >= RUN_ENTER_MPS) ? _enterStreak + 1 : 0;
                if (_enterStreak >= RUN_ENTER_DWELL) {
                    _foiling = true;
                    _exitStreak = 0;
                    // Gab es seit dem letzten Lauf-Ende KEINEN echten Stopp, ist das derselbe
                    // Lauf — der Server fuehrt ihn zusammen, also zaehlt die Uhr ihn nicht neu.
                    _runIstFortsetzung = (_runCount > 0 && _minSpeedSeitEnde >= NOSTOP_MPS);
                    _minSpeedSeitEnde = 99.0;
                    // Sprung im Kilometerzaehler (GPS-Glitch, im Simulator ein Teleport) darf
                    // NICHT als Fortsetzung durchgehen — sonst erbt der Lauf die ganze Luecke.
                    // Grenze wie beim Max-Speed: ueber 32 km/h ist es kein Pumpfoil mehr.
                    if (_runIstFortsetzung) {
                        var luecke = tMs - _lastRunStartMs;
                        var strecke = dist - _lastRunStartDist;
                        if (luecke <= 0 || strecke < 0.0
                            || (strecke / (luecke / 1000.0)) > MAX_PLAUSIBLE_MPS) {
                            _runIstFortsetzung = false;
                        }
                    }
                    FitFelder.runde(0, 0.0);   // Garmin-Runde: die Pause davor endet hier
                    if (_runIstFortsetzung) {
                        // Denselben Lauf WEITERFUEHREN: Start bleibt der urspruengliche, damit
                        // Dauer und Distanz am Ende den GANZEN Lauf zeigen — nicht nur das letzte
                        // Bruchstueck. Genau das fehlte bisher: 1.0.80 verschmolz nur den Zaehler.
                        _runStartMs = _lastRunStartMs;
                        _runStartDist = _lastRunStartDist;
                        // Der vorige Lauf steckt ab jetzt im laufenden -> aus der Summe nehmen.
                        _sumRunDurMs -= _lastRunDurMs;
                        _sumRunDistM -= _lastRunDistM;
                        if (_lastRunMaxSpeed > _runMaxSpeed) { _runMaxSpeed = _lastRunMaxSpeed; }
                        if (_lastRunMaxHr > _runMaxHr) { _runMaxHr = _lastRunMaxHr; }
                    } else {
                        // Start zurueckdatieren wie der Server: erste schnelle Sekunde bzw. Losfahren (LaufRand.mc).
                        var an = LaufRand.anfang(tMs - RUN_ENTER_DWELL * 1000, dist);
                        _runStartMs = an[0];
                        _runStartDist = an[1];
                        _runMaxSpeed = _spdMaxClean[3];
                        _runMaxHr = (_currentHr != null && _currentHr > 0) ? _currentHr : 0;
                        resetMarks();   // neuer Lauf -> Marken von vorn (Fortsetzung nicht)
                    }
                }
            }
        } else {
            // Lauf-Maximum aus dem 3-s-Median der gesaeuberten Werte (schon in diesem Tick berechnet, s. _spdMaxClean).
            if (_spdMaxClean[3] > _runMaxSpeed) { _runMaxSpeed = _spdMaxClean[3]; }
            if (_currentHr != null && _currentHr > _runMaxHr) { _runMaxHr = _currentHr; }
            _exitStreak = (v3 < RUN_EXIT_MPS) ? _exitStreak + 1 : 0;
            // GPS-Luecke > 15 s mitten im Lauf (Uhr unter Wasser): Lauf endet am letzten guten Fix davor,
            // wie auf dem Server (LaufLuecke.mc). Geht es danach schnell weiter, ist das ein neuer Lauf.
            var trennen = LaufLuecke.trennen;
            LaufLuecke.trennen = false;
            if (_exitStreak >= RUN_EXIT_DWELL || trennen) {
                _foiling = false;
                _enterStreak = 0;
                _minSpeedSeitEnde = 99.0;
                _runEndedMs = tMs;   // Re-Arm-Cooldown starten
                // Ende zurueckdatieren, samt GPS-Luecke davor: [Zeit, Strecke, Kernzeit ms, Kernstrecke m, Max-Puls bei Sturz] (LaufRand.mc)
                var en = LaufRand.abschluss(tMs - RUN_EXIT_DWELL * 1000, dist, tMs, trennen, _runStartMs, _runStartDist);
                var durMs = en[0] - _runStartMs;
                var distM = en[1] - _runStartDist;
                if (en[4] != null) {
                    if (en[4] > 0) { _runMaxHr = en[4]; }
                    _minSpeedSeitEnde = 0.0;   // echter Stopp -> ein Neustart ist keine Fortsetzung
                    // Getrennt, aber es geht schnell weiter: kein Cooldown gegen den neuen Lauf.
                    if (trennen) { _runEndedMs = tMs - RUN_REARM_COOLDOWN_MS; }
                }
                if (durMs < 0) { durMs = 0; }
                if (distM < 0.0) { distM = 0.0; }
                // Zu kurz oder zu langsam -> war kein Lauf: weder zaehlen noch anzeigen.
                // Eine Fortsetzung ist ausgenommen (sie verlaengert einen schon gueltigen Lauf).
                var schnellGenug = (en[2] > 0) && ((en[3] / (en[2] / 1000.0)) >= MIN_RUN_AVG_MPS);
                if (!_runIstFortsetzung && (en[2] < MIN_RUN_MS || !schnellGenug)) {
                    _runMaxHr = 0;
                    return false;
                }
                _lastRunStartMs = _runStartMs;
                _lastRunStartDist = _runStartDist;
                _lastRunDurMs = durMs;
                _lastRunDistM = distM;
                _lastRunMaxSpeed = _runMaxSpeed;
                if (_runMaxSpeed > _maxSpdSeen) { _maxSpdSeen = _runMaxSpeed; }   // Session-V-max nur aus gewerteten Laeufen
                _lastRunMaxHr = _runMaxHr;
                _runMaxHr = 0;
                _lastRunAvgSpeed = (durMs > 0) ? _lastRunDistM / (durMs / 1000.0) : 0.0;
                _sumRunDurMs += durMs;
                _sumRunDistM += distM;
                if (!_runIstFortsetzung) { _runCount++; }
                _runIstFortsetzung = false;
                FitFelder.runde(_runCount, distM);   // Garmin-Runde = dieser Lauf
                return true;   // Lauf gerade beendet -> Live-Sync anstoßen
            }
        }
        return false;
    }

    // --- Lauf-Getter (für die View-Felder) ---
    function isFoiling() { return _foiling; }
    function runCount() { return _runCount; }
    // Aktueller Lauf (live), sonst der letzte abgeschlossene.
    (:full) function runDurationMs() {
        return _foiling ? (elapsedTimeMs() - _runStartMs) : _lastRunDurMs;
    }
    function runDistanceM() {
        return _foiling ? (distanceM() - _runStartDist) : _lastRunDistM;
    }
    function lastRunDurationMs() { return _lastRunDurMs; }
    function lastRunDistanceM() { return _lastRunDistM; }
    (:full) function lastRunAvgSpeed() { return _lastRunAvgSpeed; }
    (:full) function lastRunMaxSpeed() { return _lastRunMaxSpeed; }
    (:full) function lastRunMaxHr() { return _lastRunMaxHr; }
    // Alle Laeufe dieser Aufnahme, der laufende eingeschlossen (Felder 22/23).
    (:full) function allRunsDurationMs() {
        return _foiling ? _sumRunDurMs + (elapsedTimeMs() - _runStartMs) : _sumRunDurMs;
    }
    (:full) function allRunsDistanceM() {
        return _foiling ? _sumRunDistM + (distanceM() - _runStartDist) : _sumRunDistM;
    }

    // --- Sensor-Callbacks --- (nur Roh-Datenerfassung für die spätere Auswertung)
    // GPS schon beim App-Start vorwärmen (nicht-blockierend) -> beim Drücken von
    // START ist der Fix meist schon da. Im Idle wird NICHT gepuffert (s. onPosition).
    // Auch nach einem Wechsel der Sportart: ohne GPS (Sensoren.mc) aus, und alte Werte nicht stehen lassen — sonst „bereit" oder
    // ein Auto-Start aus dem letzten Tempo, sobald wieder eine Sportart mit GPS gewaehlt ist.
    (:layouts) function startGps() as Void {
        if (!Sensoren.ohneGps()) { enableGps(); return; }
        try { Position.enableLocationEvents(Position.LOCATION_DISABLE, method(:onPosition)); } catch (e) {}
        _gpsQuality = 0; _hasGpsFix = false; _idleSpeed = 0.0; _gnssStufe = 0; _gnssBei = 0;
    }
    (:nolayouts) function startGps() as Void {
        enableGps();
    }

    // Beste vom Gerät unterstützte GNSS-Stufe anfordern.
    //
    // WARUM: ohne die Option `:configuration` nimmt Connect IQ laut SDK `CONSTELLATION_GPS` —
    // also GPS ALLEIN, single-band, obwohl fast jede aktuelle Uhr alle Systeme und teils zwei
    // Bänder kann. Belegt am 13.08. an zwei unabhängigen Nutzermeldungen "mir fehlen Läufe":
    // die Läufe fehlten nicht wegen der Erkennung, sondern weil keine Position da war. Im ganzen
    // Bestand haben 271 von 1090 aufgezeichneten Stunden (25 %) keine Position; Garmin liegt im
    // Median bei 79 % Abdeckung, eine Apple Watch am selben Handgelenk bei 93 %. In einer
    // 64-min-Session fehlten 16 min in 17 Aussetzern (12–216 s) — jeder eingerahmt von
    // Qualität "brauchbar" statt "gut", während der Accel lückenlos weiterlief. Genau das
    // Bild, das zu wenig sichtbaren Satelliten erzeugt: Handgelenk im Wasser, Körper dazwischen.
    //
    // Reihenfolge = beste Abdeckung zuerst. SAT_IQ steht bewusst NICHT in der Liste: das ist
    // Garmins automatisch umschaltender Sparmodus, nicht eine feste Stufe.
    //
    // AKKU (Jan, 16.08.): alle Systeme gleichzeitig kosten spürbar mehr Strom. Am 13.08. galt
    // noch "auf jeden Fall die best mögliche GPS-Erkennung" — das bleibt der Standard, ist aber
    // jetzt JE UHR einstellbar wie die Aufzeichnungsrate, weil die Abwägung vom Gerät und vom
    // Fahrer abhängt (eine Instinct mit 20 h Laufzeit ist etwas anderes als eine fēnix 8).
    // `gnssMode` kommt aus /config:
    //   best = ganze Kette (Voreinstellung, Verhalten seit 1.0.75)
    //   l1   = ohne das zweite Frequenzband L5 — der größte Einzelposten beim Verbrauch
    //   two  = GPS + EIN weiteres System
    //   gps  = GPS allein (SDK-Standard, sparsamste Stufe)
    // Die Kette bleibt in jedem Fall erhalten: lehnt das Gerät die gewünschte Stufe ab, geht es
    // nach unten weiter bis zum überall gültigen Standardaufruf. Eingestellt wird also ein
    // OBERES LIMIT, keine Garantie.
    //
    // Rückfallkette, weil wir bis minApiLevel 2.4.0 bauen: das Options-Wörterbuch gibt es erst
    // ab CIQ 3.2.0, `:configuration` erst ab 3.3.6, und eine nicht unterstützte Kombination
    // wirft InvalidValueException. Am Ende steht immer der alte, überall gültige Aufruf.
    function enableGps() as Void {
        if (Position has :hasConfigurationSupport && !gnssMode.equals("gps")) {
            var alleSysteme = gnssMode.equals("best") || gnssMode.equals("l1");
            var stufen = [];
            if (gnssMode.equals("best") && (Position has :CONFIGURATION_GPS_GLONASS_GALILEO_BEIDOU_L1_L5)) {
                stufen.add(Position.CONFIGURATION_GPS_GLONASS_GALILEO_BEIDOU_L1_L5);
            }
            if (alleSysteme && (Position has :CONFIGURATION_GPS_GLONASS_GALILEO_BEIDOU_L1)) {
                stufen.add(Position.CONFIGURATION_GPS_GLONASS_GALILEO_BEIDOU_L1);
            }
            if (Position has :CONFIGURATION_GPS_GALILEO) { stufen.add(Position.CONFIGURATION_GPS_GALILEO); }
            if (Position has :CONFIGURATION_GPS_GLONASS) { stufen.add(Position.CONFIGURATION_GPS_GLONASS); }
            if (Position has :CONFIGURATION_GPS_BEIDOU) { stufen.add(Position.CONFIGURATION_GPS_BEIDOU); }
            for (var i = 0; i < stufen.size(); i++) {
                try {
                    if (!Position.hasConfigurationSupport(stufen[i])) { continue; }
                    Position.enableLocationEvents(
                        { :acquisitionType => Position.LOCATION_CONTINUOUS, :configuration => stufen[i] },
                        method(:onPosition));
                    _gnssStufe = i + 1;
                    _gnssBei = System.getTimer();
                    return;
                } catch (e) {
                    // Stufe vom Gerät abgelehnt -> nächste probieren.
                }
            }
        } else if ((Position has :CONSTELLATION_GLONASS) && !gnssMode.equals("gps")) {
            // Ältere Uhren ohne hasConfigurationSupport: wenigstens ein zweites System dazu.
            try {
                Position.enableLocationEvents(
                    { :acquisitionType => Position.LOCATION_CONTINUOUS,
                      :constellations => [Position.CONSTELLATION_GPS, Position.CONSTELLATION_GLONASS] },
                    method(:onPosition));
                _gnssStufe = 90;
                _gnssBei = System.getTimer();
                return;
            } catch (e) {
                // Kombination nicht unterstützt -> unten der Standardweg.
            }
        }
        Position.enableLocationEvents(Position.LOCATION_CONTINUOUS, method(:onPosition));
        _gnssStufe = 0;
    }

    // Welche Stufe tatsächlich aktiv wurde (0 = Geräte-Standard/GPS allein). Nur zur Diagnose
    // im Simulator/Feldtest — die Wirkung messen wir serverseitig an der GPS-Abdeckung.
    (:full) function gnssStufe() { return _gnssStufe; }

    // Sicherheitsnetz: nimmt ein Gerät eine Konfiguration ENTGEGEN, liefert danach aber keine
    // Positions-Events (kein Fehler, nur Stille), stünde der Nutzer ohne GPS da — schlimmer als
    // der alte Zustand. Kommt binnen 2 min nach dem Einschalten kein einziges Event, fallen wir
    // auf den überall funktionierenden Standardaufruf zurück. 2 min sind bewusst großzügig: ein
    // echter Cold-Start darf so lange dauern, ohne dass wir ihn für einen Defekt halten.
    hidden function _gnssWachhund() as Void {
        if (_gnssStufe <= 0 || _gnssOk || _gnssBei == 0) { return; }
        var seit = System.getTimer() - _gnssBei;
        if (seit < 0) { _gnssBei = System.getTimer(); return; }   // Timer-Überlauf
        if (seit < 120000) { return; }
        try {
            Position.enableLocationEvents(Position.LOCATION_CONTINUOUS, method(:onPosition));
        } catch (e) {}
        _gnssStufe = 0;
        _gnssBei = 0;
    }

    // LITE: ohne Spot-Meldung und ohne die Ausfall-Uhr der Vollfassung (60 s ohne Position, s. gpsPoor):
    // der Fix bleibt nach dem ersten brauchbaren Punkt stehen. Ein Event OHNE Position setzt die
    // Qualitaet aber auch hier auf 0 — sonst speicherte Speicher sparen bei Ausfall nicht mehr alles.
    (:lite) function onPosition(info as Position.Info) as Void {
        try {
            _gnssOk = true;
            if (info == null || info.position == null) { _gpsQuality = 0; return; }
            if (info.accuracy != null && info.accuracy >= Position.QUALITY_USABLE) { _hasGpsFix = true; }
            _gpsQuality = info.accuracy == null ? 0 : info.accuracy;
            _idleSpeed = info.speed == null ? 0.0 : info.speed;
            if (!_recording) { return; }
            var deg = info.position.toDegrees();
            _gpsPunkt([_elapsedMs(), deg[0], deg[1], _idleSpeed, _currentHr, info.accuracy], _idleSpeed);
        } catch (e) {
        }
    }

    (:full) function onPosition(info as Position.Info) as Void {
        // Abgesichert: ein fehlerhafter Positions-Callback darf die Aufnahme nicht beenden.
        try {
            _gnssOk = true;          // Events kommen an -> Wachhund entwarnen
            if (Sensoren.ohneGps()) { return; }   // Nachzuegler nach dem Abschalten
            // Ein Event OHNE Position heisst „kein GPS" — die Qualitaet blieb sonst auf dem letzten
            // guten Wert stehen, und die Uhr zeigte REC mit 0 km/h statt „GPS suchen" (ein Nutzer, 25.10.2026).
            if (info == null || info.position == null) { _gpsQuality = 0; return; }
            _gZ[12] = System.getTimer();
            // Erst ab brauchbarer Genauigkeit gilt GPS als "da" (Cold-Start abwarten).
            if (info.accuracy != null && info.accuracy >= Position.QUALITY_USABLE) {
                _hasGpsFix = true;
            }
            _gpsQuality = info.accuracy == null ? 0 : info.accuracy;
            // Aktuelle GPS-Geschwindigkeit immer merken (auch im Idle) -> Auto-Start.
            _idleSpeed = info.speed == null ? 0.0 : info.speed;
            // Im Idle nur den Fix vorwärmen/anzeigen, aber nichts in die Session puffern.
            // Pausiert: ebenfalls nichts puffern (Sicherung; LocationEvents sind eh aus).
            if (!_recording || _paused) {
                // Startbildschirm: erster brauchbarer Fix -> Spot-Meldung an den Server (PhoneRec).
                if (!_recording && _hasGpsFix) { PhoneRec.meldePosition(info.position.toDegrees()); }
                return;
            }
            var deg = info.position.toDegrees();
            var spd = info.speed == null ? 0.0 : info.speed;
            _gpsPunkt([_elapsedMs(), deg[0], deg[1], spd, _currentHr, info.accuracy], spd);
            LaufLuecke.fix(elapsedTimeMs(), distanceM(), deg[0], deg[1], spd, info.accuracy, _runMaxHr, _foiling);
        } catch (e) {
            // Einzelnen Punkt verwerfen, Aufnahme läuft weiter.
        }
    }

    // ALLE Garmin-Uhren, ob es greift entscheidet der Schalter je Uhr (gpsSparen aus /config; der Server
    // setzt die Voreinstellung nach der gemessenen Ablage — die fenix 5X hat 1,25 MB RAM, lief aber bei
    // 180 KB voll und verlor jede Session nach ~11 min, Befund 09.10.2026). GPS UND Accel nur um bewegte
    // Abschnitte herum speichern (Jan, 09.10.2026:
    // „nimm ruhig 6 km/h als schwelle fuer speichern, wichtig ist das genug puffer davor und danach
    // mitgespeichert wird, ruhig 30 sekunden"). Der Server braucht Vorlauf vor dem Lauf zum Entscheiden,
    // und seine GPS-Erkennung haengt hinterher — deshalb 33 Punkte davor (Erkennung + 30 s) und 30 danach.
    //
    // NACHGERECHNET vor dem Bau, auf echten Daten (Server-Laeufe als Wahrheit, nur lesend):
    //   1994 Garmin-Sessions / 15.841 Laeufe: 99,99 % der Laeufe vollstaendig im Gespeicherten
    //   (1 Lauf von 2 s/8 m fehlt), gespeichert ~41 % der GPS-Punkte.
    //   487 Sessions / 4709 Laeufe durch die Server-Erkennung (v2 GPS-only) auf voll vs. gekuerzt:
    //   4709 identisch in Start, Ende und Strecke, 1 fehlt (28 m), 2 neu.
    // Die Schwelle ist bewusst NIEDRIGER als die Lauferkennung der Uhr (10 km/h): mit der lagen
    // langsame Laeufe um 8-10 km/h nie im Gespeicherten (309 von 15.841, der laengste 3:14 min).
    // Schwellen (als Zahlen, nicht als const — s. Mitglieder-Grenze oben): rein ab 6 km/h (1,667 m/s)
    // fuer 3 s (Median aus 3), raus unter 5 km/h (1,389 m/s) fuer 3 s; Vorlauf 33 s (~30 s vor dem
    // Beginn), Nachlauf 30 s (beides in Sekunden, nicht Punkten — s. unten).
    //
    // ACCEL (Jan, 09.10.2026: „lass uns direkt das mit accel auch genauso einbauen, das waere ja der
    // eigentliche gewinn"): dieselben Fenster. Waehrend nicht gespeichert wird, sammelt onAccel die
    // Pakete (je ~1 s) in einem Vorlauf-Ring von 33 Paketen; beginnt ein Abschnitt, gehen sie zuerst in
    // den Puffer. Endet der Nachlauf, wird der angefangene Chunk abgeschlossen — der Server sieht so an
    // jeder Luecke einen neuen Chunk mit eigener t0 und dehnt nichts ueber die Luecke, SOFERN die Session
    // `accel_luecken` traegt (meta, gesetzt bei der ersten Luecke; Server: analysis/timebase.py).
    // Offline durch den echten Server-Weg (v2 + v3 + Pumps), 141 Garmin-Sessions voll gegen gekuerzt:
    // Foil-Zeit −0,08 %, Pumps −0,2 %, 1365 von 1414 Laeufen gleich (der Rest Grenzfaelle 3–11 s).
    // Gespeichert ~49 % der Accel-Daten.
    // LITE: Speicher sparen nur fuer GPS (Accel gibt es hier nicht) und ohne das Umschalten bei knappem
    // Puffer. Dieselben Schwellen wie unten: rein ab 6 km/h fuer 3 s, raus unter 5 km/h fuer 3 s, 33 s
    // Vorlauf (hoechstens 40 Punkte), 30 s Nachlauf. Ohne brauchbares GPS jeden Punkt speichern.
    (:lite) hidden function _gpsPunkt(p, spd) {
        var z = _gZ;
        if (!z[6] || gpsPoor()) {
            var vg = z[0];
            for (var i0 = 0; i0 < vg.size(); i0++) { _gpsBufAdd(vg[i0]); }
            z[0] = [];
            _gpsBufAdd(p);
            return;
        }
        var v = z[1];
        v.add(spd);
        if (v.size() > 3) { v = v.slice(1, null); z[1] = v; }
        var a = v[0], b = (v.size() > 1) ? v[1] : a, c = (v.size() > 2) ? v[2] : b;
        var v3 = (a > b) ? ((b > c) ? b : ((a > c) ? c : a)) : ((a > c) ? a : ((b > c) ? c : b));
        z[3] = (v3 >= 1.667) ? z[3] + 1 : 0;
        if (z[2] == 0 && z[3] >= 3) {
            z[2] = 1;
            z[4] = 0;
            z[5] = 0;
            var vor = z[0];
            for (var i = 0; i < vor.size(); i++) { _gpsBufAdd(vor[i]); }
            z[0] = [];
        }
        if (z[2] == 1) {
            _gpsBufAdd(p);
            z[4] = (v3 < 1.389) ? z[4] + 1 : 0;
            if (z[4] >= 3) { z[2] = 0; z[5] = p[0] + 30000; }
        } else if (z[5] > 0 && p[0] <= z[5]) {
            _gpsBufAdd(p);
        } else {
            z[5] = 0;
            var vl = z[0];
            vl.add(p);
            var weg = 0;
            while (weg < vl.size() - 1 && (vl[weg][0] < p[0] - 33000 || vl.size() - weg > 40)) { weg++; }
            if (weg > 0) { z[0] = vl.slice(weg, null); }
        }
    }

    (:full) hidden function _gpsPunkt(p, spd) {
        var z = _gZ;
        // Der Puffer wird knapp (Jan, 09.10.2026: „automatisches aktivieren wenn der verbleibende freie
        // speicher unter 100kb gesunken ist waehrend der aufnahme"): ab hier fuer den Rest der Aufnahme
        // sparen UND auf nur GPS umschalten — lieber ohne Pumps weiter als eine abgebrochene Aufnahme.
        // Dieselbe Schaetzung wie die Restzeit-Anzeige (storageMinutesLeft).
        // Reserve (Jan, 13.10.2026: „bei grösseren uhren … wuerde mehr als 100kb Puffer durchaus sinn
        // machen … ja gerne auch 2h Reserve"): so viel, dass GPS + Puls danach noch 2 h laufen
        // (7200 Punkte bei 1 Hz, in der Chunk-Geometrie von Uploader.pendingKb), hoechstens die Haelfte
        // des nutzbaren Puffers, mindestens die bisherigen 100 KB. FR55/Instinct 2 (158 KB) bleiben so
        // bei 100, eine Venu Sq (431 KB) haelt 194 KB zurueck. Inline statt eigener Funktion: die Klasse
        // steht an der Mitglieder-Grenze (s. _gZ).
        var nutz = storageBudgetKb * 0.9;
        var res = 7200.0 / _gpsChunkTarget() * Uploader.kbProGpsChunk();
        if (res > nutz / 2) { res = nutz / 2; }
        if (res < 100) { res = 100; }
        if (storageBudgetKb > 0 && nutz - Uploader.pendingKbCached() < res) {
            z[6] = true;
            if (_accelOn) {
                try { Sensor.unregisterSensorDataListener(); } catch (e) { }
                _accelOn = false;
                _flushAccel(true);
                z[8] = [];
            }
        }
        // Abgeschaltet ODER GPS schlecht: jeden Punkt speichern. Speicher sparen entscheidet am GPS-Tempo —
        // ohne brauchbares GPS gilt man als stehend, und ein Lauf vor dem ersten guten Fix war komplett weg,
        // samt Accel (ein Nutzer, Session A, 25.10.2026). Lieber zu viel speichern; den Vorlauf zuerst. (Fall 2026-10-25-p)
        if (!z[6] || gpsPoor()) {
            var vg = z[0];
            for (var i0 = 0; i0 < vg.size(); i0++) { _gpsBufAdd(vg[i0]); }
            z[0] = [];
            _gpsBufAdd(p);
            return;
        }
        var v = z[1];
        v.add(spd);
        if (v.size() > 3) { v = v.slice(1, null); z[1] = v; }
        var a = v[0], b = (v.size() > 1) ? v[1] : a, c = (v.size() > 2) ? v[2] : b;
        var v3 = (a > b) ? ((b > c) ? b : ((a > c) ? c : a)) : ((a > c) ? a : ((b > c) ? c : b));
        z[3] = (v3 >= 1.667) ? z[3] + 1 : 0;
        if (z[2] == 0 && z[3] >= 3) {
            z[2] = 1;
            z[4] = 0;
            z[5] = 0;   // ein laufender Nachlauf geht nahtlos in den neuen Abschnitt ueber
            var vor = z[0];
            for (var i = 0; i < vor.size(); i++) { _gpsBufAdd(vor[i]); }   // Vorlauf zuerst
            z[0] = [];
            // Accel-Vorlauf in den Puffer, paketweise mit eigener Startzeit (ein Chunk, der mitten im
            // Ring voll wird, bekommt fuer den naechsten die Zeit SEINES ersten Pakets).
            var ar = z[8];
            for (var k = 0; k < ar.size(); k++) {
                if (_accelCount == 0) { _accelBufT0 = ar[k][0]; }
                _accelBuf.addAll(ar[k][1]);
                _accelCount += ar[k][2];
                var bis = ar[k][0] + ar[k][2] * 1000 / _accelHz;   // Ende DIESES Pakets; _flushAccel stempelt sonst „jetzt"
                ar[k] = null;   // gleich freigeben: addAll braucht kurz alten UND neuen Puffer am Stueck (FR245: OOM bei 9 KB frei, 27.12.2026)
                if (_accelCount >= _accelChunkTarget() || (_accelTgt == 750 && _accelCount >= 375)) {
                    var ci = _accelChunkIndex;
                    _flushAccel(true);
                    if (_gZ[10].hasKey(ci)) { _gZ[10][ci] = bis; }
                }
            }
            z[8] = [];
        }
        if (z[2] == 1) {
            _gpsBufAdd(p);
            z[4] = (v3 < 1.389) ? z[4] + 1 : 0;
            // Nachlauf: 30 SEKUNDEN (z[5] = Ende in ms), nicht 30 Punkte — die FR55 schickt im Stehen GPS
            // nur alle paar Sekunden bis 50 s (#14085), mit einer Punktzahl dauerte der Nachlauf Minuten.
            if (z[4] >= 3) { z[2] = 0; z[5] = p[0] + 30000; }
        } else if (z[5] > 0 && p[0] <= z[5]) {
            _gpsBufAdd(p);
        } else {
            if (z[5] > 0) {
                // Nachlauf vorbei -> hier beginnt eine Luecke: angefangenen Accel-Chunk abschliessen und
                // einmal je Session in meta vermerken, dass die Luecken Absicht sind (Uploader schickt meta
                // bei /ingest/session mit, auch beim Fortsetzen). Dasselbe in onAccel, falls kein GPS kommt.
                z[5] = 0;
                if (_accelOn) {
                    _flushAccel(true);
                    if (!z[7]) {
                        z[7] = true;
                        var m = Storage.getValue("meta_" + _sessionUuid);
                        if (m instanceof Lang.Dictionary) {
                            m["accel_luecken"] = true;
                            _store("meta_" + _sessionUuid, m);
                        }
                    }
                }
            }
            var vl = z[0];
            vl.add(p);   // noch nicht speichern — nur fuer den Vorlauf aufheben
            // 33 SEKUNDEN statt 33 Punkte (s. Nachlauf), Deckel 40 Punkte fuer den RAM (Instinct 2: 96 KB)
            var weg = 0;
            while (weg < vl.size() - 1 && (vl[weg][0] < p[0] - 33000 || vl.size() - weg > 40)) { weg++; }
            if (weg > 0) { z[0] = vl.slice(weg, null); }
        }
    }
    hidden function _gpsBufAdd(p) {
        if (!Wege.gpsBehalten(p)) { return; }   // GPS-Bloecke vom Server aus: nur ein Punkt alle 10 min (Wege.mc)
        _gpsBuf.add(p);
        if (_gpsBuf.size() >= _gpsChunkTarget()) { _flushGps(false); }
    }

    // GPS „da" = einmal brauchbar gewesen UND jetzt nicht schlecht — laenger als 3 s schlecht zeigt die
    // Aufnahme wieder „GPS suchen" und der Start-Screen nicht mehr „GPS bereit" (ein Nutzer, 25.10.2026: der
    // Fix blieb fuer immer gesetzt, die Uhr zeigte REC mit Nullen, der Lauf ging verloren). Die 3 s
    // halten kurze Aussetzer aus, ohne dass die Ansicht flackert.
    (:lite) function hasGpsFix() { return _hasGpsFix; }
    (:full) function hasGpsFix() {
        if (Sensoren.ohneGps()) { return true; }   // nicht auf GPS warten
        return _hasGpsFix && !(gpsPoor() && System.getTimer() - _gZ[13] >= 3000);
    }

    // Fuer die Warnung im Start-Screen: auf speicherarmen Uhren (~96 KB, z. B. Instinct 2)
    // reicht schon EINE wartende Session, um die naechste Aufnahme zu beschaedigen.
    (:full) function isLowMemWatch() { return _isLowMem(); }

    (:full) function onAccel(sensorData as Sensor.SensorData) as Void {
        // Abgesichert: ein fehlerhaftes Accel-Paket darf die Aufnahme nicht beenden.
        try {
            if (_paused) { return; }   // pausiert: keine Rohdaten sammeln (Sicherung; Listener ist eh ab)
            Sensoren.ankunft(sensorData);
            if (sensorData == null || sensorData.accelerometerData == null) { return; }
            var a = sensorData.accelerometerData;
            var roh = a.x.size();
            var z = _gZ;
            // 10 Hz („Sparsam"): der Sensor laeuft IMMER mit 25 Hz, ausgeduennt wird hier — 10 of 25 Werten,
            // gleichmaessig verteilt. Grund (09.10.2026): die FR55 kennt 10 Hz nicht und lieferte bei
            // angeforderten 10 nur ~2,5 Hz (alle FR55-Sessions seit Juli, nie Pumps); bei 25 liefert sie 25.
            // Jan: „mach es das es halt funktioniert mit der Profileinstellung egal was wir der Uhr dafuer
            // tatsaechlich 'vorgeben' muessen".
            var teil = _accelHz < ACCEL_HZ;
            // Nachlauf abgelaufen, aber kein GPS-Punkt gekommen (im Stehen liefert die FR55 GPS nur selten):
            // dann beendet ihn der Sensor — sonst liefe der Accel bis zum naechsten GPS-Punkt weiter mit.
            if (z[2] == 0 && z[5] > 0 && _elapsedMs() > z[5] + 2000) {
                z[5] = 0;
                _flushAccel(true);
                if (!z[7]) {
                    z[7] = true;
                    var m2 = Storage.getValue("meta_" + _sessionUuid);
                    if (m2 instanceof Lang.Dictionary) {
                        m2["accel_luecken"] = true;
                        _store("meta_" + _sessionUuid, m2);
                    }
                }
            }
            // Speicher-Sparen: ausserhalb eines Abschnitts nur in den Vorlauf-Ring (s. _gpsPunkt). Dafuer
            // kurz in einen eigenen ByteArray schreiben — _appendI16 schreibt immer in _accelBuf.
            var n = 0;
            // Startzeit des ERSTEN Samples: der Rueckruf kommt erst, wenn die Proben der ganzen Periode da sind (SDK),
            // das Paket beginnt also `roh` Sensor-Takte (immer ACCEL_HZ, auch bei 10 Hz) vor jetzt. Bis 1.0.105 galt
            // die Rueckrufzeit (FR55 mit ~3-s-Paketen: 3 s zu spaet). Inline statt Helfer: Member-Grenze 253.
            var jetzt = _elapsedMs();
            var t0p = jetzt - (roh * 1000) / ACCEL_HZ;
            if (t0p < 0) { t0p = 0; }
            // Ohne brauchbares GPS NICHT in den Ring, sondern speichern (s. _gpsPunkt, Meldung 25.10.2026).
            if (z[6] && z[2] == 0 && z[5] == 0 && !gpsPoor()) {
                // GPS wieder gut, aber kein Abschnitt: den beim schlechten GPS angefangenen Chunk
                // abschliessen — sonst dehnte der Server ihn ueber die folgende Luecke.
                if (_accelCount > 0) {
                    _flushAccel(true);
                    if (!z[7]) {
                        z[7] = true;
                        var m3 = Storage.getValue("meta_" + _sessionUuid);
                        if (m3 instanceof Lang.Dictionary) {
                            m3["accel_luecken"] = true;
                            _store("meta_" + _sessionUuid, m3);
                        }
                    }
                }
                var buf = _accelBuf;
                _accelBuf = new [0]b;
                for (var j = 0; j < roh; j++) {
                    if (teil) {
                        var c = z[11]; z[11] = c + 1;
                        if (((c + 1) * _accelHz) / ACCEL_HZ == (c * _accelHz) / ACCEL_HZ) { continue; }
                    }
                    _appendI16(a.x[j]); _appendI16(a.y[j]); _appendI16(a.z[j]);
                    n++;
                }
                var ring = z[8];
                ring.add([t0p, _accelBuf, n]);
                // 33 SEKUNDEN, nicht 33 Pakete: die FR55 liefert ein Paket nur alle ~3 s — mit einer
                // Paketzahl wurden daraus ~96 s Vorlauf (#14075, 09.10.2026). Deckel 40 fuer den RAM.
                var weg = 0;
                while (weg < ring.size() - 1 && (ring[weg][0] < jetzt - 33000 || ring.size() - weg > 40)) { weg++; }
                if (weg > 0) { z[8] = ring.slice(weg, null); }
                _accelBuf = buf;
                return;
            }
            // Kommt der Accel aus dem Ring (Speicher sparen, GPS gerade schlecht geworden): dessen
            // Vorlauf zuerst, paketweise mit eigener Startzeit — wie beim Abschnittsbeginn in _gpsPunkt.
            var ar = z[8];
            if (ar.size() > 0) {
                for (var k = 0; k < ar.size(); k++) {
                    if (_accelCount == 0) { _accelBufT0 = ar[k][0]; }
                    _accelBuf.addAll(ar[k][1]);
                    _accelCount += ar[k][2];
                    var bis = ar[k][0] + ar[k][2] * 1000 / _accelHz;   // Ende DIESES Pakets; _flushAccel stempelt sonst „jetzt"
                    ar[k] = null;   // gleich freigeben: addAll braucht kurz alten UND neuen Puffer am Stueck (FR245: OOM bei 9 KB frei, 27.12.2026)
                    if (_accelCount >= _accelChunkTarget() || (_accelTgt == 750 && _accelCount >= 375)) {
                        var ci = _accelChunkIndex;
                        _flushAccel(true);
                        if (_gZ[10].hasKey(ci)) { _gZ[10][ci] = bis; }
                    }
                }
                z[8] = [];
            }
            if (_accelCount == 0 && roh > 0) { _accelBufT0 = t0p; }
            Sensoren.paket(sensorData, roh, jetzt);       // Kreisel im selben Takt (nur Sportarten, die ihn wollen)
            var zl = Sensoren.zeile(jetzt);        // ohne GPS: Puls & Co. als eigene Zeile in den GPS-Bloecken
            if (zl != null) { _gpsBuf.add(zl); _flushGps(false); }
            for (var i = 0; i < roh; i++) {
                if (teil) {
                    var c2 = z[11]; z[11] = c2 + 1;
                    if (((c2 + 1) * _accelHz) / ACCEL_HZ == (c2 * _accelHz) / ACCEL_HZ) { continue; }
                }
                _appendI16(a.x[i]);
                _appendI16(a.y[i]);
                _appendI16(a.z[i]);
                _accelCount++;
            }
            if (_accelCount >= _accelChunkTarget()) { _flushAccel(false); }
        } catch (e) {
            // Dieses Paket verwerfen, Aufnahme läuft weiter.
            Sensoren.fehler(e);
        }
    }

    // --- Live-Stats ---
    function speed3s() {
        var sum = 0.0; var cnt = 0;
        for (var i = 0; i < SPEED_AVG_SAMPLES; i++) {
            if (_speedRing[i] != null) { sum += _speedRing[i]; cnt++; }
        }
        return cnt == 0 ? 0.0 : sum / cnt;
    }

    // Median der bis zu 3 Speed-Samples — für die Lauferkennung. Ein einzelner GPS-
    // Spike (nasse Uhr beim Schwimmen) bleibt sonst 3 Ticks im Mittelwert hängen und
    // hält ihn über die Enter-Schwelle (Ring == Dwell). Der Median wirft ihn raus.
    // Anzeige/Alarm nutzen weiter speed3s() (Mittelwert) -> unverändert.
    function speed3sMed() {
        var vals = [];
        for (var i = 0; i < SPEED_AVG_SAMPLES; i++) {
            if (_speedRing[i] != null) { vals.add(_speedRing[i]); }
        }
        var n = vals.size();
        if (n == 0) { return 0.0; }
        // Insertion-Sort (max. 3 Elemente).
        for (var i = 1; i < n; i++) {
            var key = vals[i]; var j = i - 1;
            while (j >= 0 && vals[j] > key) { vals[j + 1] = vals[j]; j--; }
            vals[j + 1] = key;
        }
        // Untere Mitte: n=3 -> Index 1 (echter Median); n=2 -> Index 0 (konservativ).
        return vals[(n - 1) / 2];
    }

    (:full) function currentHr() { return _currentHr; }

    function distanceM() {
        var act = Activity.getActivityInfo();
        return (act != null && act.elapsedDistance != null) ? act.elapsedDistance : 0.0;
    }

    function elapsedTimeMs() {
        var act = Activity.getActivityInfo();
        return (act != null && act.timerTime != null) ? act.timerTime : 0;
    }

    // Speed-Sanity: null/negativ/absurd -> 0. Der Simulator liefert bei FIT-Wiedergabe
    // gelegentlich Müllwerte (z. B. 9.6e8 m/s), die die Anzeige sprengen. Kein Wassersport
    // erreicht > 100 m/s (360 km/h) -> alles darüber ist Unsinn und wird verworfen.
    // Median der 15 gepufferten Werte OHNE Sortieren: der Wert, der genauso viele kleinere wie
    // groessere ueber sich hat. 15x15 Vergleiche pro Sekunde sind nichts, sparen aber den
    // Scratch-Array (auf den kleinen Uhren zaehlt jede Allokation).
    (:full) hidden function _burstMedian() {
        var n = 0;
        for (var i = 0; i < BURST_WIN; i++) { if (_burstRing[i] != null) { n++; } }
        if (n == 0) { return 0.0; }
        var ziel = n / 2;
        for (var i = 0; i < BURST_WIN; i++) {
            var v = _burstRing[i];
            if (v == null) { continue; }
            var kleiner = 0;
            var gleich = 0;
            for (var j = 0; j < BURST_WIN; j++) {
                var w = _burstRing[j];
                if (w == null) { continue; }
                if (w < v) { kleiner++; } else if (w == v) { gleich++; }
            }
            if (kleiner <= ziel && ziel < kleiner + gleich) { return v; }
        }
        return 0.0;
    }

    // Wert fuer den HOECHSTWERT saeubern (s. Konstanten oben). Die Anzeige des Momentanwerts
    // bleibt unangetastet — dort ist ein Ausreisser eine Sekunde lang zu sehen und wieder weg,
    // im Maximum bliebe er die ganze Session stehen.
    // LITE zeigt keinen Hoechstwert (feste Seiten), also nichts zu saeubern.
    (:lite) hidden function _maxKandidat(v) { return v; }
    (:full) hidden function _maxKandidat(v) {
        _burstRing[_burstPos] = v;
        _burstPos = (_burstPos + 1) % BURST_WIN;
        var med = _burstMedian();
        if (v > med + BURST_MARGIN_MPS && v > BURST_ABS_MIN_MPS) { v = med; }
        if (v > MAX_PLAUSIBLE_MPS) { return 0.0; }
        return v;
    }

    hidden function _saneSpeed(v) {
        if (v == null || v < 0.0 || v > 100.0) { return 0.0; }
        return v;
    }

    // Weitere Live-Felder aus Activity.Info (alle null-sicher + Speed-Sanity).
    // Schlecht = Qualitaet unter brauchbar ODER seit 60 s keine Position (manche Uhren melden bei Ausfall
    // gar nichts mehr; 60 s statt weniger, weil die FR55 im Stehen nur alle paar Sekunden bis 50 s liefert,
    // #14085). Merkt sich in _gZ[13], seit wann (fuer hasGpsFix).
    (:lite) function gpsPoor() { return _gpsQuality < Position.QUALITY_USABLE; }
    (:full) function gpsPoor() {
        if (Sensoren.ohneGps()) { return true; }   // kein Tempo, keine Laeufe
        var z = _gZ;
        var t = System.getTimer();
        var p = _gpsQuality < Position.QUALITY_USABLE || z[12] == 0 || t - z[12] > 60000;
        if (!p) { z[13] = 0; } else if (z[13] == 0) { z[13] = t; }
        return p;
    }
    function currentSpeed() {
        if (gpsPoor()) { return 0.0; }
        var act = Activity.getActivityInfo();
        return _saneSpeed(act != null ? act.currentSpeed : null);
    }
    (:full) function avgSpeed() {
        var act = Activity.getActivityInfo();
        return _saneSpeed(act != null ? act.averageSpeed : null);
    }
    (:full) function maxSpeed() {
        // Eigener Hoechstwert — act.maxSpeed wuerde einen einzigen Cold-Start-Glitch (100 km/h am Steg) die ganze
        // Session lang anzeigen. Gewertete Laeufe, dazu der laufende, sobald er die Mindestdauer hat.
        var m = _maxSpdSeen;
        if (_foiling && elapsedTimeMs() - _runStartMs >= MIN_RUN_MS && _runMaxSpeed > m) { m = _runMaxSpeed; }
        return m;
    }
    (:full) function avgHr() {
        var act = Activity.getActivityInfo();
        return (act != null) ? act.averageHeartRate : null;
    }
    (:full) function maxHr() {
        var act = Activity.getActivityInfo();
        return (act != null) ? act.maxHeartRate : null;
    }
    (:full) function altitudeM() {
        var act = Activity.getActivityInfo();
        return (act != null && act.altitude != null) ? act.altitude : null;
    }
    (:full) function ascentM() {
        var act = Activity.getActivityInfo();
        return (act != null && act.totalAscent != null) ? act.totalAscent : null;
    }
    (:full) function temperatureC() {
        // Activity.Info hat kein temperature-Feld; ohne dedizierten Sensor null.
        return null;
    }

    // --- Vibrationsalarm ---
    hidden var _alarmActive = false;   // aktuell über/unter Schwelle?
    hidden var _alarmTick = 0;         // s seit letztem Vibrieren (für "continuous")
    // Puls-Alarm hat seinen EIGENEN Zustand: sonst würde ein gleichzeitiger Speed-Alarm ihn
    // verschlucken (beide teilen sich sonst _alarmActive und es vibriert nur einmal).
    hidden var _hrAlarmActive = false;
    hidden var _hrAlarmTick = 0;
    const ALARM_REPEAT_S_FALLBACK = 5; // wenn der Server keinen Wert liefert
    const LOW_ALARM_WINDOW_KMH = 2.0;  // Min-Alarm nur im Fenster [min-2, min)

    // Muster-ID -> Folge von VibeProfiles (Vibration mit Pausen via Intensität 0).
    (:full) hidden function _vibe(pattern) {
        if (!(Toybox has :Attention)) { return; }
        var A = Toybox.Attention;
        var seq;
        if (pattern.equals("short1")) {
            seq = [new A.VibeProfile(75, 200)];
        } else if (pattern.equals("long2")) {
            seq = [new A.VibeProfile(75, 500), new A.VibeProfile(0, 150), new A.VibeProfile(75, 500)];
        } else if (pattern.equals("lsl")) {
            seq = [new A.VibeProfile(75, 500), new A.VibeProfile(0, 120),
                   new A.VibeProfile(75, 150), new A.VibeProfile(0, 120), new A.VibeProfile(75, 500)];
        } else { // "short2" (Default)
            seq = [new A.VibeProfile(75, 150), new A.VibeProfile(0, 120), new A.VibeProfile(75, 150)];
        }
        A.vibrate(seq);
    }

    // LITE: keine Alarme und keine Marken (Minimal-Recorder, s. reloadConfig).
    (:lite) function _checkAlarm(speedMps) { }
    (:lite) hidden function _checkMarks(dist, tMs) { }
    (:lite) function resetMarks() { }
    (:full) function _checkAlarm(speedMps) {
        if (!alarmEnabled) { return; }
        var eff = effThresholds();
        var effLow = eff[0];
        var effHigh = eff[1];
        var kmh = speedMps * 3.6;
        var over = (effHigh > 0 && kmh > effHigh);
        // Min-Alarm nur in einem schmalen Fenster knapp UNTER min ([min-2, min)).
        // So warnt es genau beim Abfallen unter min (wahrscheinlich noch am Foilen),
        // aber nicht dauerhaft beim Stehen/Gehen weit darunter (kein On-Foil-Status).
        var under = (effLow > 0 && kmh < effLow && kmh >= effLow - LOW_ALARM_WINDOW_KMH);
        var trip = over || under;
        if (trip && !_alarmActive) {
            _alarmActive = true;
            _alarmTick = 0;
            _vibe(over ? alarmPatternHigh : alarmPatternLow);
        } else if (trip && alarmRepeat.equals("continuous")) {
            _alarmTick++;
            if (_alarmTick >= _wiederholAbstandS()) {
                _alarmTick = 0;
                _vibe(over ? alarmPatternHigh : alarmPatternLow);
            }
        } else if (!trip) {
            _alarmActive = false;
            _alarmTick = 0;
        }
        _checkHrAlarm();
    }

    // --- Marken im Lauf (Strecke/Zeit) ---
    // Wie viele Marken in DIESEM Lauf schon vibriert haben. Bei "once" bleibt es bei 1, bei
    // "every" zählt es hoch — die nächste Marke liegt immer bei (Zähler+1) × Abstand.
    hidden var _markDistN = 0;
    hidden var _markTimeN = 0;

    // Zählerstand eines Laufs zurücksetzen. NICHT bei einer Fortsetzung (Touchdown zwischen zwei
    // Pumps): das ist derselbe Lauf, sonst käme die 100-m-Marke ein zweites Mal.
    (:full) function resetMarks() {
        _markDistN = 0;
        _markTimeN = 0;
    }

    // Einmal je Tick, solange _foiling. Strecke und Zeit zählen ab Lauf-Start und können nur
    // wachsen — deshalb reicht der Vergleich mit der nächsten Marke, ohne Hysterese.
    (:full) hidden function _checkMarks(dist, tMs) {
        if (!alarmEnabled) { return; }
        if (runDistM instanceof Lang.Number && runDistM > 0) {
            if (_markDistN == 0 || runDistMode.equals("every")) {
                var imLauf = dist - _runStartDist;
                if (imLauf >= (_markDistN + 1) * runDistM) {
                    _markDistN++;
                    _vibe(alarmPatternDist);
                }
            }
        }
        if (runTimeS instanceof Lang.Number && runTimeS > 0) {
            if (_markTimeN == 0 || runTimeMode.equals("every")) {
                var sekImLauf = (tMs - _runStartMs) / 1000;
                if (sekImLauf >= (_markTimeN + 1) * runTimeS) {
                    _markTimeN++;
                    _vibe(alarmPatternTime);
                }
            }
        }
    }

    // Wiederholabstand für "continuous" — aus dem Profil, mit Untergrenze 2 s (kürzer wäre ein
    // Dauerbrummen, das man nicht mehr zuordnen kann; der Server begrenzt genauso).
    (:full) hidden function _wiederholAbstandS() {
        var v = (alarmRepeatS instanceof Lang.Number) ? alarmRepeatS : ALARM_REPEAT_S_FALLBACK;
        if (v < 2) { v = 2; }
        return v;
    }

    // Puls-Alarm: eigene Schwelle, eigenes Muster, eigener Zustand. Nur eine OBERE Grenze —
    // „zu langsam" merkt man selbst, „zu hoch im Puls" nicht (Jan, 10.09.2026). Ohne Puls-Wert
    // (kein Sensor, kein Kontakt) passiert nichts: `_currentHr` ist dann null oder 0.
    (:full) hidden function _checkHrAlarm() {
        if (alarmHrHigh == null || alarmHrHigh <= 0) { _hrAlarmActive = false; _hrAlarmTick = 0; return; }
        var hr = _currentHr;
        if (hr == null || hr <= 0) { _hrAlarmActive = false; _hrAlarmTick = 0; return; }
        if (hr > alarmHrHigh) {
            if (!_hrAlarmActive) {
                _hrAlarmActive = true;
                _hrAlarmTick = 0;
                _vibe(alarmPatternHr);
            } else if (alarmRepeat.equals("continuous")) {
                _hrAlarmTick++;
                if (_hrAlarmTick >= _wiederholAbstandS()) {
                    _hrAlarmTick = 0;
                    _vibe(alarmPatternHr);
                }
            }
        } else {
            _hrAlarmActive = false;
            _hrAlarmTick = 0;
        }
    }

    // --- Puffer -> Storage ---
    (:full) function _appendI16(value) {
        var v = (value).toNumber();
        if (v > 32767) { v = 32767; } if (v < -32768) { v = -32768; }
        if (v < 0) { v += 65536; }
        _accelBuf.add(v & 0xFF);
        _accelBuf.add((v >> 8) & 0xFF);
    }

    (:full) function _flushAccel(force) {
        if (_accelCount == 0) { return; }
        if (!force && _accelCount < _accelChunkTarget()) { return; }
        if (!_store("ca_" + _sessionUuid + "_" + _accelChunkIndex, _accelBuf)) {
            // Object-Store voll: diesen Chunk VERWERFEN statt den Puffer unbegrenzt wachsen
            // zu lassen. Sonst hängt onAccel weiter dran -> RAM läuft voll (Crash-Gefahr auf
            // speicherschwachen Uhren wie FR55) UND jeder weitere Flush scheitert dauerhaft.
            // Die Roh-Accel steckt ohnehin im FIT (SensorLogging); klappt Storage später
            // wieder frei (nach Sync), läuft die Aufnahme normal weiter.
            _accelBuf = new [0]b;
            _accelCount = 0;
            Sensoren.verwerfen();
            storageDropped++;
            return;
        }
        Sensoren.sichern(_sessionUuid, _accelChunkIndex);
        // Startzeit des Chunks festhalten. Deckel 600 Eintraege (~10 h bei 60-s-Chunks):
        // laeuft eine Session laenger, fehlen den spaeten Chunks die Zeiten und der Server
        // faellt fuer sie auf die gemessene Rate zurueck — besser als ein wachsendes Dict,
        // das auf 96-KB-Uhren den Object-Store sprengt.
        if (_accelBufT0 != null && _accelT0.size() < 600) {
            _accelT0[_accelChunkIndex] = _accelBufT0;
            // Ende dazu (Ankunft des letzten Pakets = jetzt): erst damit sieht der Server, ob nach dem
            // Chunk eine Luecke kommt. Erste Fassung ohne t1 scheiterte an der FR55 (#14075, s. timebase).
            _gZ[10][_accelChunkIndex] = _elapsedMs();
        }
        _accelBufT0 = null;
        _accelChunkIndex++;
        _gZ[9] = _gZ[9] + (Sensoren.gyro() ? 2 * _accelCount : _accelCount);   // nur fuer den Platz (pendingKb): Kreisel ist gleich gross
        _accelBuf = new [0]b;
        _accelCount = 0;
        _saveState(false);
    }

    function _flushGps(force) {
        if (_gpsBuf.size() == 0) { return; }
        if (!force && _gpsBuf.size() < _gpsChunkTarget()) { return; }
        if (!_store("cg_" + _sessionUuid + "_" + _gpsChunkIndex, _gpsBuf)) {
            _gpsBuf = [];   // Store voll: Chunk verwerfen (kein unbegrenztes Wachsen), s. _flushAccel
            storageDropped++;
            return;
        }
        _gpsChunkIndex++;
        _gpsBuf = [];
        _saveState(false);
    }

    function _persistMeta() {
        var m = {
            "session_uuid" => _sessionUuid,
            "started_at" => _startedAt.value(),
            "gps_hz" => 1,
            "accel_hz" => _accelHz,
            "accel_scale" => ACCEL_SCALE,
            "foil_id" => sessionFoilId,
            "zeit_v" => 2   // ms-Zeitachse, Accel-t0 = erste Probe (s. _elapsedMs); fehlt = Sekunden, t0 ~1,5 s spaet
        };
        Sport.meta(m);   // + "sport_class" (nur VOLL-Build mit Sportart-Wahl, Sport.mc)
        Wege.meta(m);    // + "duenn", wenn eigene Bloecke absichtlich fehlen (Garmin-FIT wird Datenquelle)
        _store("meta_" + _sessionUuid, m);
    }

    function _elapsedMs() {
        // Pausendauer abziehen -> GPS/Accel-Zeitbasis bleibt lückenlos (Server sieht keine Lücke).
        // In ms ueber System.getTimer() (Nullpunkt _gZ[14] beim Start). Bis 1.0.105 aus Time.now() in GANZEN
        // Sekunden: GPS und Accel sekundengenau, der Accel dazu ~1,5 s zu spaet gegen das GPS (Messung 28.11.2026
        // gegen Garmins FIT derselben Fahrt, docs/DATA-PIPELINE.md). Differenz statt Absolutwert: der Timer-
        // Ueberlauf hebt sich auf. Meta `zeit_v` = 2 sagt dem Server, dass diese Achse stimmt.
        return (System.getTimer() - _gZ[14]) - _pausedMs;
    }


    // Einfache UUID aus Zeit + Zufall (für Idempotenz/Resume ausreichend).
    function _genUuid() {
        var t = Time.now().value();
        var r = Math.rand();
        return t.toString() + "-" + r.toString();
    }
}
