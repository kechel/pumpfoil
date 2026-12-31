import Foundation
import CoreLocation
import CoreMotion

// „Record on Phone": das iPhone selbst als Recorder (freigegeben, KEIN Beta — nur der
// Schalter „Handy-Recorder" im Profil schaltet ihn sichtbar). GPS (CoreLocation, 1 Hz) + Accel
// (CoreMotion, ~50 Hz, bereits in g) laufen im Hintergrund (Background-Location hält die App am
// Leben, Screen aus / in der Tasche). Rohdaten werden lokal gepuffert (crash-/offline-sicher) und
// über den Raw-Ingest-Contract mit einem geminteten „Phone"-Device-Token hochgeladen. Puffer-/Lauf-/
// Upload-Logik spiegelt den Android-Recorder (Recorder.kt).
@MainActor
final class PhoneRecorder: NSObject, ObservableObject, CLLocationManagerDelegate {
    static let shared = PhoneRecorder()

    // --- veröffentlichter Zustand (UI) ---
    @Published var recording = false
    @Published var elapsedSec = 0
    @Published var speedKmh = 0.0
    @Published var speed3sKmh = 0.0
    @Published var avgSpeedKmh = 0.0
    @Published var maxSpeedKmh = 0.0
    @Published var distanceM = 0.0
    @Published var gpsFix = false
    // GPS waehrend der Aufnahme weg (Garmin-Fall eines Nutzers, 25.10.2026, hier nachgezogen): Tempo und Zeit
    // aenderten sich nur, wenn Positionen KAMEN — ohne GPS blieb beides stehen, ohne Hinweis. `gpsUhr`
    // prueft jede Sekunde; ebenso „GPS bereit" im Ruhebild (nur mit frischem Fix, 10 s).
    @Published var gpsWeg = false
    private var letzteGpsZeit: Date?
    private var letzteGuteGpsZeit: Date?
    private var gpsUhr: Timer?
    @Published var isFoiling = false
    @Published var track: [[Double]] = []   // [lat, lon] fürs Live-Track-Canvas
    @Published var runCount = 0
    @Published var runDurationMs = 0
    @Published var lastRunDurationMs = 0
    @Published var lastRunDistanceM = 0.0
    @Published var runDistanceM = 0.0
    @Published var lastRunAvgSpeedKmh = 0.0
    @Published var lastRunMaxSpeedKmh = 0.0
    // Live geschaetzte Laeufe (fertige, aelteste zuerst) und die Summe aller Laeufe inkl. des laufenden —
    // wie die Uhr-Felder 22/23 (10K-Versuch Fahrer A (Session A), 26.10.2026: die App zeigte nur die Gesamtstrecke, sie hielt (Fall 2026-10-26-p)
    // sie fuer die Foil-Strecke und hoerte zu frueh auf).
    @Published var laeufe: [LiveLauf] = []
    @Published var allRunsDistanceM = 0.0
    @Published var allRunsDurationMs = 0
    @Published var status = ""
    @Published var uploading = false
    @Published var uploadError = ""
    @Published var pendingCount = 0
    // „x von y" fuer die Upload-Leiste. `uploadTotal == 0` heisst „Gesamtzahl unbekannt" — dann
    // zeigt die Leiste nur Text, keinen Balken. Ein unbestimmter Balken, der sich nie fuellt,
    // sieht aus wie „haengt" (dieselbe Entscheidung wie in PhoneUploadBar.kt).
    @Published var uploadSent = 0
    @Published var uploadTotal = 0
    // Start-Screen (idle): Live-GPS-Status + Autostart (wie die Uhr).
    @Published var gpsReady = false
    @Published var autoStart = (UserDefaults.standard.object(forKey: "phone_autostart") as? Bool ?? true) {
        didSet { UserDefaults.standard.set(autoStart, forKey: "phone_autostart"); idleLead = 0; idleStreak = 0 }
    }

    var sessionFoilId: Int?
    private var idleMonitoring = false
    private var idleLead = 0, idleStreak = 0   // Autostart: Vorlauf-Ticks + Speed-Streak

    private let ACCEL_HZ = 50.0
    private let ACCEL_SCALE = 2048.0
    // Drehrate. CoreMotion liefert `rotationRate` in rad/s; 1024 Schritte je rad/s passen mit
    // +/-32 rad/s (rund 1830 Grad/s) bequem in int16. Gleicher Wert wie in der Android-App
    // (`Recorder.GYRO_SCALE`) — ein Format fuer beide Handys.
    private let GYRO_SCALE = 1024.0
    // Magnetfeld. CoreMotion liefert µT; 10 Schritte je µT sind im Vertrag fest (±3276 µT —
    // das Erdfeld hat 25–65 µT, Halterungen mit Magneten einige hundert, s. docs/data-format.md
    // „Magnetfeld-Chunk"). Gleicher Wert wie am Server (MAG_SCALE).
    private let MAG_SCALE = 10.0

    private let loc = CLLocationManager()
    private let motion = CMMotionManager()
    private let motionQ = OperationQueue()
    private let lock = NSLock()

    // Puffer (unter lock)
    private var accelBuf: [Int16] = []
    private var accelT0Ms = 0
    // Kreisel, falls vorhanden. Eigener Puffer und eigener Chunk-Kanal — der Accel hat sein
    // Format mit drei Achsen, und alle vorhandenen Recorder lesen genau das.
    private var gyroBuf: [Int16] = []
    private var gyroT0Ms = 0
    // Magnetometer, falls vorhanden (Jan 27.09.2026): vorn/hinten eines Handys am Brett laesst
    // sich aus der Schwerkraft nicht bestimmen, aus Kompass gegen GPS-Kurs schon
    // (docs/GROUND-TRUTH.md 12d). Eigener Puffer und eigener Kanal, genau wie der Kreisel.
    private var magBuf: [Int16] = []
    private var magT0Ms = 0
    private var gpsBuf: [[Double]] = []

    // Live-Kennzahlen
    private var uuid = ""
    private var startMs: Double = 0
    private var chunkIndex = 0
    /// Standschwelle fuer die LIVE-Distanz. Ohne sie summiert jeder GPS-Fix seinen Abstand zum
    /// Vorgaenger auf — auch wenn die Uhr am Steg liegt und nur der Empfang zittert. Gemessen an
    /// 400 echten Sessions (26.08.): die ungefilterte Punkt-zu-Punkt-Summe liegt bis zu 53 % ueber
    /// der ausgewerteten Distanz. Betroffen war nur die ANZEIGE (und die daraus abgeleitete
    /// Lauf-Distanz) — die Rohdaten gehen unveraendert zum Server, der rechnet selbst.
    /// Entschieden wird auf `loc.speed` (Doppler), nicht auf dem Abstand: der ist unabhaengig vom
    /// Positions-Zittern. `speed < 0` heisst „unbekannt" -> Rueckfall auf eine Mindest-Verschiebung.
    private static let standMps: Double = 0.5        // darunter gilt: wir stehen (1,8 km/h)
    private static let standSchrittM: Double = 1.5   // Rueckfall ohne Doppler

    private var prevLat = Double.nan
    private var prevLon = Double.nan
    private var prevT = 0.0
    private var distM = 0.0
    private var maxMps = 0.0
    private var spWin: [[Double]] = []   // [tMs, mps] für 3-s-Fenster
    private var flushTimer: Timer?

    // Lauf-Erkennung (wie Garmin/Wear)
    private let RUN_ENTER_DWELL = 4, RUN_EXIT_DWELL = 3
    private let RUN_REARM_COOLDOWN_MS = 25000.0
    private var runEndedMs = -100000.0
    private var foilEnter = 0, foilExit = 0, foiling = false
    private var runStartMs = 0.0, runStartDist = 0.0, runMaxMps = 0.0
    private var runCnt = 0
    /// Max-Speed saeubern — dieselben zwei Regeln wie der Server (analysis/gps.py): BURST (mehr als
    /// 5 m/s ueber dem 15-s-Median UND absolut ueber 28 km/h -> Median) und DECKEL (ueber 32 km/h
    /// ist es kein Pumpfoil mehr). An 119 echten Sessions gemessen: Maxwert im Mittel 9,4 km/h zu
    /// hoch, schlimmster Fall 164; mit den Regeln +3,1 bzw. +17,4.
    private var burstRing = [Double](repeating: -1, count: 15)
    private var burstPos = 0
    /// maxKandidat() pro Fix nur EINMAL — sonst halbiert sich das 15-s-Fenster.
    private var spdMaxClean = 0.0
    /// V-max wie der Server (Jan 10.11.2026): Maximum der 3-s-Median-Kurve, nur in Laeufen (gps.py _seg_fields); bisher
    /// hoechster 1-s-Wert der ganzen Aufnahme. Median der gesaeuberten Werte der letzten 3 s, Session-Max aus gewerteten Laeufen.
    private var maxGlattWin: [[Double]] = []
    private var spdMaxGlatt = 0.0
    private var minSpeedSeitEnde = 99.0
    private var luecke = LaufLuecke()   // GPS-Luecke am Lauf-Ende (s. LaufLuecke unten)
    private var lastRunStartMs = 0.0, lastRunStartDist = 0.0   // Start des zuletzt beendeten Laufs
    private let MAX_PLAUSIBLE_MPS = 32.0 / 3.6   // darueber ist es kein Pumpfoil
    private let SPRUNG_MPS = 80.0 / 3.6          // Live-Strecke: schneller = GPS-Sprung, fuer jede Sportart
    private let MIN_RUN_MS = 5000.0        // kuerzer = kein Lauf (Server: MIN_SEGMENT_S)
    private let MIN_RUN_AVG_MPS = 2.0      // langsamer = kein Lauf (Server: MOVE_FLOOR_MPS)
    private var runIstFortsetzung = false

    private func maxKandidat(_ v: Double) -> Double {
        burstRing[burstPos] = v
        burstPos = (burstPos + 1) % burstRing.count
        let vals = burstRing.filter { $0 >= 0 }.sorted()
        let med = vals.isEmpty ? 0 : vals[vals.count / 2]
        var w = v
        if w > med + 5.0, w > 28.0 / 3.6 { w = med }
        return w > 32.0 / 3.6 ? 0 : w
    }
    private var lastRunDurMs = 0.0, lastRunDistM = 0.0, lastRunMaxMps = 0.0
    private var laeufeListe: [LiveLauf] = []
    /// Kilometerstand der letzten Sekunden: der Laufbeginn wird um RUN_ENTER_DWELL zurueckdatiert —
    /// die Zeit war es schon immer, die Strecke nicht (in der Session A 0,4 km auf 27 Laeufe). (Fall 2026-10-26-q)
    private var distVerlauf: [(t: Double, d: Double)] = []

    override init() {
        super.init()
        loc.delegate = self
        // Hoechste Stufe von CoreLocation (s. Recorder.swift, 13.08.): fehlende Position ist der
        // Hauptgrund fuer "mir fehlen Laeufe". Akku ist bewusst kein Kriterium.
        loc.desiredAccuracy = kCLLocationAccuracyBestForNavigation
        loc.activityType = .fitness
        loc.allowsBackgroundLocationUpdates = true
        loc.pausesLocationUpdatesAutomatically = false
        motionQ.maxConcurrentOperationCount = 1
    }

    // MARK: Start / Stop

    /// Erster brauchbarer GPS-Fix der Aufnahme -> POST /devices/position (wie die Uhren). Unabhaengig vom
    /// Live-Upload: ist der abgeschaltet, ist das das einzige Signal waehrend der Aufnahme (Jan, 04.11.2026).
    /// Hoechstens 3 Versuche, Fehler werden geschluckt.
    private var posGemeldet = false
    private func positionMelden(_ lat: Double, _ lon: Double) {
        Task {
            for _ in 0..<3 {
                if await PhoneIngest.ensureToken() != nil, (try? await PhoneIngest.position(lat: lat, lon: lon)) != nil { return }
                try? await Task.sleep(nanoseconds: 30_000_000_000)
            }
        }
    }

    func start() {
        guard !recording else { return }
        idleMonitoring = false   // Idle-Monitor übergibt an die Aufnahme
        uuid = UUID().uuidString
        startMs = Date().timeIntervalSince1970 * 1000
        chunkIndex = 0
        uploadSent = 0; uploadTotal = 0
        lock.lock(); accelBuf.removeAll(); gyroBuf.removeAll(); magBuf.removeAll(); gpsBuf.removeAll(); spWin.removeAll(); lock.unlock()
        prevLat = .nan; prevLon = .nan; distM = 0; maxMps = 0; maxGlattWin = []; spdMaxGlatt = 0
        posGemeldet = false
        foiling = false; foilEnter = 0; foilExit = 0; runEndedMs = -100000
        runCnt = 0; runStartMs = 0; runStartDist = 0; runMaxMps = 0
        lastRunDurMs = 0; lastRunDistM = 0; lastRunMaxMps = 0
        lastRunStartMs = 0; lastRunStartDist = 0; minSpeedSeitEnde = 99.0; runIstFortsetzung = false
        luecke = LaufLuecke()
        laeufeListe = []; distVerlauf = []
        var meta: [String: Any] = [
            "session_uuid": uuid, "started_at": Self.nowIso(), "sport": "pumpfoil",
            "gps_hz": 1, "accel_hz": Int(ACCEL_HZ), "accel_scale": Int(ACCEL_SCALE),
            "placement": "phone",
            "device_model": Self.deviceModel(),
        ]
        if let f = sessionFoilId { meta["foil_id"] = f }
        // Version, mit der aufgenommen wurde (bleibt an der Session, auch wenn der Upload erst
        // nach einem App-Update läuft). Leerer Wert würde die Server-Validierung verletzen.
        if !Api.appVersion.isEmpty { meta["app_version"] = Api.appVersion }
        Store.writeMeta(uuid, meta)
        recording = true; status = "recording"; pendingCount = Store.pendingCount()
        elapsedSec = 0; speedKmh = 0; distanceM = 0; runCount = 0; isFoiling = false; track = []
        runDistanceM = 0; lastRunDistanceM = 0; lastRunDurationMs = 0; lastRunAvgSpeedKmh = 0; lastRunMaxSpeedKmh = 0
        laeufe = []; allRunsDistanceM = 0; allRunsDurationMs = 0

        loc.requestWhenInUseAuthorization()   // + Background-Mode „location" => Hintergrund-Track (blauer Balken)
        loc.startUpdatingLocation()
        if motion.isAccelerometerAvailable {
            motion.accelerometerUpdateInterval = 1.0 / ACCEL_HZ
            motion.startAccelerometerUpdates(to: motionQ) { [weak self] data, _ in
                guard let self, let a = data?.acceleration else { return }
                self.addAccel(a.x, a.y, a.z)
            }
        }
        // Kreisel NUR, wenn das Geraet einen hat. Dieselbe Rate wie der Accel, damit beide
        // Kanaele zeitlich zusammenpassen.
        if motion.isGyroAvailable {
            motion.gyroUpdateInterval = 1.0 / ACCEL_HZ
            motion.startGyroUpdates(to: motionQ) { [weak self] data, _ in
                guard let self, let r = data?.rotationRate else { return }
                self.addGyro(r.x, r.y, r.z)
            }
        }
        // Magnetfeld NUR, wenn das Geraet ein Magnetometer hat UND der Referenzrahmen mit
        // Kompass verfuegbar ist. Ueber deviceMotion statt startMagnetometerUpdates: nur dort
        // liefert CoreMotion das KALIBRIERTE Feld (Harte-Eisen-Abzug des Geraets eingerechnet),
        // und das verlangt der Vertrag. `magneticField` ist nur mit einem Rahmen gefuellt, der
        // das Magnetometer nutzt — `.xArbitraryCorrectedZVertical` ist der schwaechste davon
        // (braucht kein „wahres Nord", nur den Kompass). Accel und Kreisel laufen UNVERAENDERT
        // ueber ihre Roh-Updates weiter; deviceMotion kommt nur fuer diesen einen Kanal dazu.
        // Dieselbe Rate wie Accel/Kreisel.
        if motion.isMagnetometerAvailable, motion.isDeviceMotionAvailable,
           CMMotionManager.availableAttitudeReferenceFrames().contains(.xArbitraryCorrectedZVertical) {
            motion.deviceMotionUpdateInterval = 1.0 / ACCEL_HZ
            motion.startDeviceMotionUpdates(using: .xArbitraryCorrectedZVertical, to: motionQ) { [weak self] data, _ in
                guard let self, let m = data?.magneticField else { return }
                self.addMag(m.field.x, m.field.y, m.field.z)
            }
        }
        flushTimer = Timer.scheduledTimer(withTimeInterval: 10, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.flushAll() }
        }
        gpsUhrStarten()
        liveTask?.cancel()
        let sid = uuid
        liveTask = Task { [weak self] in await self?.liveLoop(sid) }
    }

    // MARK: Live-Upload waehrend der Aufnahme (wie Recorder.liveLoop auf Android, 14.10.2026)
    // Solange Netz da ist, gehen die fertig geschriebenen Chunks schon waehrend der Aufnahme raus,
    // alle 2 min rechnet der Server zwischendurch (`/analyze` -> Status `live`). Fehler werden
    // geschluckt; die Dateien bleiben liegen, der Upload nach dem Stopp schickt ueber
    // `received_chunks` nur den Rest. Abschaltbar im Profil (`phone_live_upload`, Standard an).
    private var liveTask: Task<Void, Never>?
    private static let liveIntervalSek: UInt64 = 30
    private static let liveAnalyseSek: Double = 120

    private func liveLoop(_ sid: String) async {
        var gesendet = Set<Int>()
        var angemeldet = false
        var letzteAnalyse: Double = 0
        while !Task.isCancelled {
            try? await Task.sleep(nanoseconds: Self.liveIntervalSek * 1_000_000_000)
            if Task.isCancelled || !recording || uuid != sid { break }
            if UserDefaults.standard.object(forKey: "phone_live_upload") as? Bool == false { continue }
            guard await PhoneIngest.ensureToken() != nil else { continue }
            let dir = Store.dir(sid)
            do {
                if !angemeldet {
                    guard let meta = Store.readJson(dir.appendingPathComponent("meta.json")) else { continue }
                    let res = try await PhoneIngest.startSession(meta)   // ohne expected_chunks
                    for i in (res["received_chunks"] as? [Int]) ?? [] { gesendet.insert(i) }
                    angemeldet = true
                }
                // Nur Chunks unter dem aktuellen Zaehler: writeChunk schreibt die Datei VOR dem
                // Hochzaehlen (beides auf dem MainActor), alles darunter ist vollstaendig.
                let bis = chunkIndex
                var neu = 0
                for f in Store.chunkFiles(dir) {
                    if Task.isCancelled || !recording || uuid != sid { break }
                    let teile = f.lastPathComponent.split(separator: "-")
                    guard teile.count >= 2, let idx = Int(teile[1]) else { continue }
                    if idx >= bis || gesendet.contains(idx) { continue }
                    guard let chunk = Store.readJson(f) else { continue }
                    try await PhoneIngest.uploadChunk(sid, chunk)
                    gesendet.insert(idx); neu += 1
                }
                let jetzt = Date().timeIntervalSince1970
                if neu > 0, recording, jetzt - letzteAnalyse >= Self.liveAnalyseSek {
                    try await PhoneIngest.analyze(sid)
                    letzteAnalyse = jetzt
                }
            } catch {
                // offline/Server weg: naechste Runde nochmal; 401 klaert der Upload nach dem Stopp
            }
        }
    }

    func stop() {
        guard recording else { return }
        recording = false
        loc.stopUpdatingLocation()
        motion.stopAccelerometerUpdates()
        motion.stopGyroUpdates()
        motion.stopDeviceMotionUpdates()
        flushTimer?.invalidate(); flushTimer = nil
        liveTask?.cancel(); liveTask = nil
        status = "saving"
        flushAll()
        Store.writeComplete(uuid, ["ended_at": Self.nowIso(), "total_chunks": chunkIndex])
        status = "saved"; pendingCount = Store.pendingCount()
        Task { await drain() }
    }

    func refreshPending() { pendingCount = Store.pendingCount() }

    // MARK: Idle-Monitor (Start-Screen) — GPS beziehen für „GPS bereit" + Autostart, ohne Aufnahme.
    func startIdleMonitor() {
        guard !recording else { return }
        idleMonitoring = true; idleLead = 0; idleStreak = 0
        loc.requestWhenInUseAuthorization()
        loc.startUpdatingLocation()
        gpsUhrStarten()
    }
    private func gpsUhrStarten() {
        guard gpsUhr == nil else { return }
        gpsUhr = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.gpsFrischePruefen() }
        }
    }
    /// Ruhebild: „bereit" nur mit gutem Fix der letzten 10 s. Aufnahme: GPS weg ohne Position seit 5 s oder
    /// ohne gute (<= 20 m) seit 3 s -> Tempo „--" und Hinweis; die Zeit laeuft auch ohne GPS weiter.
    private func gpsFrischePruefen() {
        let jetzt = Date()
        let gutAlter = letzteGuteGpsZeit.map { jetzt.timeIntervalSince($0) } ?? .infinity
        if gpsReady && gutAlter > 10 { gpsReady = false }
        guard recording else { if gpsWeg { gpsWeg = false }; return }
        elapsedSec = max(elapsedSec, elapsedMs() / 1000)
        let alter = letzteGpsZeit.map { jetzt.timeIntervalSince($0) } ?? .infinity
        let weg = alter > 5 || gutAlter > 3
        if weg != gpsWeg { gpsWeg = weg }
        if weg { speedKmh = 0; speed3sKmh = 0 }
    }
    func stopIdleMonitor() {
        idleMonitoring = false
        if !recording { loc.stopUpdatingLocation(); gpsReady = false; gpsUhr?.invalidate(); gpsUhr = nil }
    }

    private func elapsedMs() -> Int { Int(Date().timeIntervalSince1970 * 1000 - startMs) }
    private static func nowIso() -> String {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd'T'HH:mm:ss'Z'"; f.timeZone = TimeZone(identifier: "UTC")
        return f.string(from: Date())
    }
    // Aufnahme-Gerät: "iPhone15,2 · iOS 17.5" (Fehlersuche). Modell-Identifier via uname,
    // OS-Version über ProcessInfo (kein UIKit nötig).
    private static func deviceModel() -> String {
        var sys = utsname(); uname(&sys)
        let machine = withUnsafeBytes(of: &sys.machine) { raw -> String in
            let ptr = raw.bindMemory(to: CChar.self).baseAddress!
            return String(cString: ptr)
        }
        let v = ProcessInfo.processInfo.operatingSystemVersion
        // Im Simulator gibt `utsname.machine` die Architektur des MACS zurueck („arm64"), nicht
        // die Modellkennung („iPhone15,2"). Ungefiltert landet „arm64" als Geraet in unserer
        // Uhren-Auswertung — am 07.09.2026 im Bestand: neun Sessions trugen es schon. ECHTE
        // Handy-Aufnahmen sind davon nicht betroffen und gehoeren ausdruecklich in die
        // Auswertung (Jan: „auch wenn das handy hier als Uhr missbraucht wird").
        let echtesGeraet = !["arm64", "x86_64", "i386", ""].contains(machine)
        let model = echtesGeraet ? machine : "Simulator"
        return String("\(model) · iOS \(v.majorVersion).\(v.minorVersion)".prefix(80))
    }
    private func toI16(_ v: Double) -> Int16 { Int16(max(-32768, min(32767, (v).rounded()))) }

    // MARK: Sensor-Eingang

    // CoreMotion liefert Beschleunigung bereits in g -> direkt * SCALE (kein /G wie Android).
    nonisolated func addAccel(_ x: Double, _ y: Double, _ z: Double) {
        Task { @MainActor in
            guard self.recording else { return }
            self.lock.lock()
            if self.accelBuf.isEmpty { self.accelT0Ms = self.elapsedMs() }
            self.accelBuf.append(self.toI16(x * self.ACCEL_SCALE))
            self.accelBuf.append(self.toI16(y * self.ACCEL_SCALE))
            self.accelBuf.append(self.toI16(z * self.ACCEL_SCALE))
            self.lock.unlock()
        }
    }

    /// Drehrate in rad/s (CMGyroData.rotationRate).
    nonisolated func addGyro(_ x: Double, _ y: Double, _ z: Double) {
        Task { @MainActor in
            guard self.recording else { return }
            self.lock.lock()
            if self.gyroBuf.isEmpty { self.gyroT0Ms = self.elapsedMs() }
            self.gyroBuf.append(self.toI16(x * self.GYRO_SCALE))
            self.gyroBuf.append(self.toI16(y * self.GYRO_SCALE))
            self.gyroBuf.append(self.toI16(z * self.GYRO_SCALE))
            self.lock.unlock()
        }
    }

    /// Kalibriertes Magnetfeld in µT (CMDeviceMotion.magneticField.field), Geraeteachsen wie
    /// Accel/Kreisel. Auch Samples mit `accuracy == .uncalibrated` werden BEWUSST behalten:
    /// Samples tragen keinen eigenen Zeitstempel, die Achse entsteht aus `t0_ms` + Anzahl je
    /// Chunk — ein ausgelassenes Sample verschiebt alle folgenden. Die Genauigkeit reist nicht
    /// mit (der Vertrag kennt sie nicht); ein unbrauchbarer Abschnitt ist am Server an der
    /// Feldstaerke erkennbar (Erdfeld 25–65 µT), ein weggeworfener waere nur still weg.
    nonisolated func addMag(_ x: Double, _ y: Double, _ z: Double) {
        Task { @MainActor in
            guard self.recording else { return }
            self.lock.lock()
            if self.magBuf.isEmpty { self.magT0Ms = self.elapsedMs() }
            self.magBuf.append(self.toI16(x * self.MAG_SCALE))
            self.magBuf.append(self.toI16(y * self.MAG_SCALE))
            self.magBuf.append(self.toI16(z * self.MAG_SCALE))
            self.lock.unlock()
        }
    }

    func locationManager(_ m: CLLocationManager, didUpdateLocations locs: [CLLocation]) {
        // Idle (Start-Screen): nur GPS-Status + Autostart-Logik, keine Aufnahme.
        if let l = locs.last {
            letzteGpsZeit = Date()
            if l.horizontalAccuracy >= 0 && l.horizontalAccuracy <= 20 { letzteGuteGpsZeit = Date() }
        }
        if !recording {
            guard idleMonitoring, let l = locs.last else { return }
            gpsReady = l.horizontalAccuracy >= 0 && l.horizontalAccuracy <= 25
            let sp = max(0, l.speed)   // m/s
            if autoStart && gpsReady {
                if idleLead < 10 { idleLead += 1; idleStreak = 0 }        // 10 s Vorlauf
                else if sp >= 2.8 { idleStreak += 1; if idleStreak >= 4 { start() } }  // 2,8 m/s, 4 s
                else { idleStreak = 0 }
            } else { idleStreak = 0 }
            return
        }
        guard let l = locs.last else { return }
        if !posGemeldet && l.horizontalAccuracy >= 0 && l.horizontalAccuracy <= 50 {
            posGemeldet = true; positionMelden(l.coordinate.latitude, l.coordinate.longitude)
        }
        let tMs = elapsedMs()
        let sp = max(0, l.speed)   // m/s (-1 = ungültig -> 0)
        lock.lock()
        // Felder 7-9 (seit 1.1.41, 29.09.2026): Genauigkeit des Tempos, Kurs und dessen Genauigkeit,
        // so wie CoreLocation sie meldet (-1 = ungueltig). Anlass #10874: iOS meldete 20 s lang
        // ~6,7 km/h, der Pixel in derselben Tasche 14; ob iOS dem Wert selbst misstraute, war nicht
        // zu sehen. Hinten angehaengt, damit Feld 1-6 fuer jede Auswertung gleich bleiben.
        gpsBuf.append([Double(tMs), l.coordinate.latitude, l.coordinate.longitude, sp, 0, l.horizontalAccuracy,
                       l.speedAccuracy, l.course, l.courseAccuracy])
        // Distanz nur, wenn wir uns wirklich bewegen (s. standMps). Der Handy-Recorder hat kein
        // eigenes Qualitaets-Gate fuer die Anzeige, deshalb steht die Genauigkeitsgrenze hier —
        // mit demselben Wert (20 m) wie auf Uhr und Server.
        if !prevLat.isNaN {
            let schritt = Self.haversine(prevLat, prevLon, l.coordinate.latitude, l.coordinate.longitude)
            let bewegt = l.speed >= 0 ? l.speed > Self.standMps : schritt >= Self.standSchrittM
            // GPS-Sprung (schneller als 80 km/h zwischen zwei Fixes) zaehlt nicht — seit die Foil-Strecke
            // die Hauptzahl ist (26.10.2026; im Simulator 6 km in 2:21 statt 1 km). Bewusst NICHT die
            // 32 km/h des Max-Tempos: der Recorder nimmt auch Wing/Kite auf.
            let plausibel = schritt / max(1.0, (Double(tMs) - prevT) / 1000.0) <= SPRUNG_MPS
            if l.horizontalAccuracy <= 20, bewegt, plausibel { distM += schritt }
        }
        prevLat = l.coordinate.latitude; prevLon = l.coordinate.longitude; prevT = Double(tMs)
        spdMaxClean = maxKandidat(sp)
        maxGlattWin.append([Double(tMs), spdMaxClean])
        while let f = maxGlattWin.first, Double(tMs) - f[0] > 3000 { maxGlattWin.removeFirst() }
        let gs = maxGlattWin.map { $0[1] }.sorted()
        spdMaxGlatt = gs.isEmpty ? 0 : gs[gs.count / 2]
        spWin.append([Double(tMs), sp])
        while let f = spWin.first, Double(tMs) - f[0] > 3000 { spWin.removeFirst() }
        lock.unlock()
        let sec = max(1.0, Double(tMs) / 1000.0)
        // MEDIAN statt Mittel — wie Garmin, Zepp und der Server (_running_median).
        let sortiert = spWin.map { $0[1] }.sorted()
        let sp3 = sortiert.isEmpty ? sp : sortiert[sortiert.count / 2]
        distVerlauf.append((t: Double(tMs), d: distM))
        while distVerlauf.count > 1, let f = distVerlauf.first, Double(tMs) - f.t > 8000 { distVerlauf.removeFirst() }
        luecke.fix(t: tMs, d: distM, lat: l.coordinate.latitude, lon: l.coordinate.longitude, spd: sp,
                   gut: l.horizontalAccuracy >= 0 && l.horizontalAccuracy <= 20, hr: 0, laeuft: foiling)
        let nowFoiling = updateFoilingRun(sp3 * 3.6, Double(tMs), distM, sp)
        gpsFix = true
        speedKmh = sp * 3.6; speed3sKmh = sp3 * 3.6
        // gewertete Laeufe, dazu der laufende, sobald er die Mindestdauer hat
        maxSpeedKmh = (nowFoiling && Double(tMs) - runStartMs >= MIN_RUN_MS ? max(maxMps, runMaxMps) : maxMps) * 3.6
        distanceM = distM; avgSpeedKmh = distM / sec * 3.6; elapsedSec = tMs / 1000
        isFoiling = nowFoiling; runCount = runCnt
        runDurationMs = Int(nowFoiling ? max(0, Double(tMs) - runStartMs) : lastRunDurMs)
        lastRunDurationMs = Int(lastRunDurMs); lastRunDistanceM = lastRunDistM
        let runDist: Double = nowFoiling ? max(0, distM - runStartDist) : lastRunDistM
        runDistanceM = runDist
        lastRunAvgSpeedKmh = lastRunDurMs > 0 ? lastRunDistM / (lastRunDurMs / 1000) * 3.6 : 0
        lastRunMaxSpeedKmh = lastRunMaxMps * 3.6
        // Eine Fortsetzung steckt schon im laufenden Lauf -> der letzte fertige zaehlt dann nicht extra.
        let fertig: [LiveLauf] = (nowFoiling && runIstFortsetzung) ? Array(laeufeListe.dropLast()) : laeufeListe
        allRunsDistanceM = fertig.reduce(0) { $0 + $1.distM } + (nowFoiling ? runDist : 0)
        allRunsDurationMs = fertig.reduce(0) { $0 + $1.durMs } + (nowFoiling ? runDurationMs : 0)
        if laeufe.count != laeufeListe.count || laeufe.last?.durMs != laeufeListe.last?.durMs { laeufe = laeufeListe }
        // Track fürs Canvas; bei >3000 Punkten jeden zweiten verwerfen (Form bleibt).
        track.append([l.coordinate.latitude, l.coordinate.longitude])
        if track.count > 3000 { track = track.enumerated().filter { $0.offset % 2 == 0 }.map { $0.element } }
    }

    private func updateFoilingRun(_ sp3Kmh: Double, _ tMs: Double, _ dist: Double, _ spMps: Double) -> Bool {
        if !foiling {
            luecke.trennen = false   // nur im Lauf von Bedeutung
            // Minimum IMMER mitfuehren (auch im Cooldown) — dort zeigt sich ein echter Stopp.
            if spMps < minSpeedSeitEnde { minSpeedSeitEnde = spMps }
            // Cooldown nur nach echtem Stopp; sonst Fortsetzung desselben Laufs.
            let gesperrt = tMs - runEndedMs < RUN_REARM_COOLDOWN_MS && minSpeedSeitEnde < 1.5
            if gesperrt { foilEnter = 0 }
            else {
                foilEnter = sp3Kmh >= 10 ? foilEnter + 1 : 0
                if foilEnter >= RUN_ENTER_DWELL {
                    foiling = true; foilExit = 0
                    // Kein echter Stopp seit dem letzten Lauf-Ende -> derselbe Lauf.
                    runIstFortsetzung = runCnt > 0 && minSpeedSeitEnde >= 1.5
                    // Sprung im Kilometerzaehler ist keine Fortsetzung (s. Apple-Watch-Recorder).
                    if runIstFortsetzung {
                        let luecke = tMs - lastRunStartMs
                        let strecke = dist - lastRunStartDist
                        if luecke <= 0 || strecke < 0 || strecke / (luecke / 1000.0) > MAX_PLAUSIBLE_MPS {
                            runIstFortsetzung = false
                        }
                    }
                    minSpeedSeitEnde = 99.0
                    if runIstFortsetzung {
                        runStartMs = lastRunStartMs; runStartDist = lastRunStartDist
                        if lastRunMaxMps > runMaxMps { runMaxMps = lastRunMaxMps }
                    } else {
                        runStartMs = tMs - Double(RUN_ENTER_DWELL) * 1000
                        runStartDist = distVerlauf.last(where: { $0.t <= runStartMs + 500 })?.d ?? distVerlauf.first?.d ?? dist
                        runMaxMps = spdMaxGlatt
                    }
                }
            }
        } else {
            if spdMaxGlatt > runMaxMps { runMaxMps = spdMaxGlatt }
            foilExit = sp3Kmh < 9 ? foilExit + 1 : 0
            let trennen = luecke.trennen
            luecke.trennen = false
            if foilExit >= RUN_EXIT_DWELL || trennen {
                foiling = false; foilEnter = 0
                var durMs = max(0, tMs - Double(RUN_EXIT_DWELL) * 1000 - runStartMs)
                var distM = max(0, dist - runStartDist)
                minSpeedSeitEnde = 99.0
                runEndedMs = tMs
                // GPS-Luecke direkt vor dem Ende, ueber die nicht weitergefahren wurde: Lauf endet am letzten guten
                // Fix davor (wie Garmin LaufLuecke.mc, 12.11.2026). Ohne das zaehlte hier die GANZE Luecke mit, weil
                // die Erkennung nur bei eintreffenden Fixen laeuft.
                if let sn = luecke.schnitt(jetzt: Int(tMs), start: Int(runStartMs)) {
                    durMs = max(0, Double(sn.t) - runStartMs)
                    distM = max(0, sn.d - runStartDist)
                    minSpeedSeitEnde = 0      // echter Stopp -> Neustart ist keine Fortsetzung
                    if trennen { runEndedMs = tMs - RUN_REARM_COOLDOWN_MS }
                }
                // Zu kurz/zu langsam = kein Lauf (dieselbe Regel wie am Server).
                let schnellGenug = durMs > 0 && distM / (durMs / 1000.0) >= MIN_RUN_AVG_MPS
                if runIstFortsetzung || (durMs >= MIN_RUN_MS && schnellGenug) {
                    lastRunStartMs = runStartMs; lastRunStartDist = runStartDist
                    lastRunDurMs = durMs
                    lastRunDistM = distM; lastRunMaxMps = runMaxMps
                    if runMaxMps > maxMps { maxMps = runMaxMps }   // Session-V-max nur aus gewerteten Laeufen
                    let lauf = LiveLauf(startSek: Int(runStartMs / 1000), durMs: Int(durMs), distM: distM,
                                        avgKmh: durMs > 0 ? distM / (durMs / 1000) * 3.6 : 0, maxKmh: runMaxMps * 3.6)
                    if runIstFortsetzung, !laeufeListe.isEmpty { laeufeListe[laeufeListe.count - 1] = lauf }
                    else { laeufeListe.append(lauf) }
                    if !runIstFortsetzung { runCnt += 1 }
                }
                runIstFortsetzung = false
            }
        }
        return foiling
    }

    private static func haversine(_ la1: Double, _ lo1: Double, _ la2: Double, _ lo2: Double) -> Double {
        let r = 6371000.0, p1 = la1 * .pi / 180, p2 = la2 * .pi / 180
        let dp = (la2 - la1) * .pi / 180, dl = (lo2 - lo1) * .pi / 180
        let a = sin(dp/2) * sin(dp/2) + cos(p1) * cos(p2) * sin(dl/2) * sin(dl/2)
        return 2 * r * asin(min(1, sqrt(a)))
    }

    // MARK: Flush (lokal persistieren)

    private func flushAll() { flushAccel(); flushGyro(); flushMag(); flushGps() }

    private func flushAccel() {
        lock.lock()
        if accelBuf.isEmpty { lock.unlock(); return }
        let buf = accelBuf; let t0 = accelT0Ms; accelBuf.removeAll()
        lock.unlock()
        var data = Data(capacity: buf.count * 2)
        for s in buf { var le = s.littleEndian; withUnsafeBytes(of: &le) { data.append(contentsOf: $0) } }
        Store.writeChunk(uuid, chunkIndex, [
            "index": chunkIndex, "kind": "accel", "encoding": "int16-b64",
            "t0_ms": t0, "count": buf.count / 3, "data": data.base64EncodedString(),
        ])
        chunkIndex += 1
    }

    // Wie flushAccel, nur anderer Kanal. Ohne Kreisel bleibt der Puffer leer und es entsteht
    // kein einziger Chunk — alte Aufnahmen und die Uhren aendern sich nicht.
    private func flushGyro() {
        lock.lock()
        if gyroBuf.isEmpty { lock.unlock(); return }
        let buf = gyroBuf; let t0 = gyroT0Ms; gyroBuf.removeAll()
        lock.unlock()
        var data = Data(capacity: buf.count * 2)
        for s in buf { var le = s.littleEndian; withUnsafeBytes(of: &le) { data.append(contentsOf: $0) } }
        Store.writeChunk(uuid, chunkIndex, [
            "index": chunkIndex, "kind": "gyro", "encoding": "int16-b64",
            "t0_ms": t0, "count": buf.count / 3, "data": data.base64EncodedString(),
        ])
        chunkIndex += 1
    }

    // Wie flushGyro. Ohne Magnetometer bleibt der Puffer leer und es entsteht kein Chunk. Der
    // Chunk bekommt einen Index aus dem gemeinsamen Zaehler und zaehlt damit in `total_chunks`
    // (stop()) und im Upload-Fortschritt (Store.chunkFiles) mit, wie Gyro.
    private func flushMag() {
        lock.lock()
        if magBuf.isEmpty { lock.unlock(); return }
        let buf = magBuf; let t0 = magT0Ms; magBuf.removeAll()
        lock.unlock()
        var data = Data(capacity: buf.count * 2)
        for s in buf { var le = s.littleEndian; withUnsafeBytes(of: &le) { data.append(contentsOf: $0) } }
        Store.writeChunk(uuid, chunkIndex, [
            "index": chunkIndex, "kind": "mag", "encoding": "int16-b64",
            "t0_ms": t0, "count": buf.count / 3, "data": data.base64EncodedString(),
        ])
        chunkIndex += 1
    }

    private func flushGps() {
        lock.lock()
        if gpsBuf.isEmpty { lock.unlock(); return }
        let buf = gpsBuf; gpsBuf.removeAll()
        lock.unlock()
        Store.writeChunk(uuid, chunkIndex, [
            "index": chunkIndex, "kind": "gps", "encoding": "json",
            "t0_ms": Int(buf.first![0]), "count": buf.count, "data": buf,
        ])
        chunkIndex += 1
    }

    // MARK: Upload

    // Nachfassen, solange etwas offen ist (Jan, 07.10.2026: WLAN aus, Aufnahme, WLAN wieder an —
    // der Upload lief erst nach einem Neustart). Angestossen wurde `drain()` nur beim Stoppen, beim
    // App-Start, beim Zurueckkommen aus dem HINTERGRUND und per Tipp auf die Leiste; WLAN ueber das
    // Kontrollzentrum zaehlt nicht als Hintergrund. Bewusst ein schlichter Takt statt NWPathMonitor
    // (der lieferte auf der Uhr falsche „kein Netz"-Meldungen, [[apple-watch-upload-reachability]]).
    // EIN Task fuer die ganze App — die Leiste steht oft zweimal (Tab-Leiste + Aufnahme-Bildschirm),
    // zwei Takte duerften nie gleichzeitig hochladen. Im Hintergrund schlaeft er mit der App.
    private var nachfassTask: Task<Void, Never>?
    private static let nachfassSek: UInt64 = 60

    func nachfassen() {
        guard nachfassTask == nil, pendingCount > 0 else { return }
        nachfassTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: PhoneRecorder.nachfassSek * 1_000_000_000)
                guard let self else { return }
                if self.pendingCount == 0 { break }
                if !self.uploading && !self.recording { await self.drain() }
            }
            self?.nachfassTask = nil
        }
    }

    /// Offene Aufnahmen hochladen. Angestossen von mehreren Stellen (App-Start, Rueckkehr, Aufnahme-Bildschirm, Leiste,
    /// Stopp, Takt) — geladen wird trotzdem nur EINMAL: laeuft schon ein Upload, haengt sich der Aufrufer an.
    /// Bis 1.1.76 fehlte das; ein iPhone schickte eine Aufnahme fuenffach (30.12.2026).
    /// Eigener Task statt im Aufrufer: `.task` einer Ansicht wird abgebrochen, wenn sie verschwindet — das haette sonst
    /// den einzigen Upload mitgerissen (frueher ueberdeckten das die doppelten).
    private var drainTask: Task<Void, Never>?

    func drain() async {
        if let laufend = drainTask { await laufend.value; return }
        let neu = Task { [weak self] in
            guard let self else { return }
            await self.drainLauf()
            self.drainTask = nil
        }
        drainTask = neu
        await neu.value
    }

    private func drainLauf() async {
        Store.recoverInterrupted(active: recording ? uuid : nil)
        pendingCount = Store.pendingCount()
        guard pendingCount > 0 else { return }
        guard let _ = await PhoneIngest.ensureToken() else { uploadError = "offline"; nachfassen(); return }
        await PhoneIngest.reportVersion()   // Version/Plattform am Device-Token melden (einmal pro Lauf)
        uploadError = ""
        // Jede Aufnahme einmal je Durchgang. Die Liste wird nach jeder neu gelesen: eine Aufnahme, die waehrend des
        // Uploads gestoppt wurde, kommt so noch dran (ihr eigener Anstoss haengt sich nur an).
        var versucht = Set<String>()
        while let dir = Store.completedSessions().first(where: { !versucht.contains($0.lastPathComponent) }) {
            versucht.insert(dir.lastPathComponent)
            do { try await uploadSession(dir) }
            catch let e as PhoneIngest.IngestError where e.status == 401 {
                PhoneIngest.clearToken(); uploadError = "auth"; break
            }
            catch { uploadError = "server" }
        }
        uploading = false; status = ""; uploadSent = 0; uploadTotal = 0
        pendingCount = Store.pendingCount()
        if pendingCount > 0 { nachfassen() }
    }

    private func uploadSession(_ dir: URL) async throws {
        guard let meta = Store.readJson(dir.appendingPathComponent("meta.json")),
              let sid = meta["session_uuid"] as? String else { return }
        // expected_chunks -> `upload_total` (sessions.py:199): „x von y" statt unbestimmtem
        // Balken. Die Chunk-Dateien liegen bereits vollstaendig im Verzeichnis, die Zahl ist also
        // exakt; waehrend einer laufenden Aufnahme duerfte sie nicht gesendet werden.
        var startMeta = meta
        let _cf = Store.chunkFiles(dir)
        startMeta["expected_chunks"] = _cf.count
        let res = try await PhoneIngest.startSession(startMeta)
        let received = Set((res["received_chunks"] as? [Int]) ?? [])
        let gesamt = _cf.count
        uploading = true; status = "lade hoch…"
        // Was der Server schon hat, zaehlt als erledigt — sonst faengt die Anzeige nach einem
        // abgebrochenen Upload wieder bei null an, obwohl nur der Rest gesendet wird.
        uploadTotal = gesamt
        uploadSent = min(received.count, gesamt)
        // Handy hat echtes Netz -> Chunks PARALLEL hochladen (Pool 6). Server nimmt sie in
        // beliebiger Reihenfolge (je Index eigene Datei/Zeile) -> kollisionsfrei. Jeder Task
        // liest seine Datei selbst (nur Sendable-Werte gefangen: URL, Set, String).
        // GPS-first: GPS-Chunks zuerst in den Pool (kind aus dem Dateinamen). Bei abgebrochenem
        // Upload ist die GPS-Spur zuerst vollständig -> Session als gps_only analysierbar statt
        // hängend. Parität zu Server/Web; Reihenfolge je Gruppe bleibt erhalten.
        var it = (_cf.filter { Store.chunkKind($0) == "gps" } + _cf.filter { Store.chunkKind($0) != "gps" }).makeIterator()
        try await withThrowingTaskGroup(of: Bool.self) { group in
            func addNext() -> Bool {
                guard let cf = it.next() else { return false }
                group.addTask {
                    guard let chunk = Store.readJson(cf) else { return false }
                    if let idx = chunk["index"] as? Int, received.contains(idx) { return false }
                    try await PhoneIngest.uploadChunk(sid, chunk)
                    return true
                }
                return true
            }
            var running = 0
            for _ in 0..<6 { if addNext() { running += 1 } }
            while running > 0 {
                let geschickt = try await group.next() ?? false
                running -= 1
                if geschickt { uploadSent = min(uploadSent + 1, gesamt) }
                if addNext() { running += 1 }
            }
        }
        let comp = Store.readJson(dir.appendingPathComponent("complete.json"))
        try await PhoneIngest.complete(sid, endedAt: (comp?["ended_at"] as? String) ?? Self.nowIso(),
                                       totalChunks: (comp?["total_chunks"] as? Int) ?? chunkIndex)
        Store.delete(sid)
    }
}

/// Ein live erkannter Lauf des Handy-Recorders (GPS-Naeherung; der Server rechnet hinterher genauer).
struct LiveLauf: Equatable {
    let startSek: Int
    let durMs: Int
    let distM: Double
    let avgKmh: Double
    let maxKmh: Double
}

/// GPS-Luecke am Lauf-Ende (12.11.2026, Vorlage Garmin `watch/source/LaufLuecke.mc`, Regel in docs/PARITY-AUDIT.md
/// Punkt 9). Waehrend des Laufs wird bis 15 s nie unterbrochen; endet der Lauf und lag direkt davor eine Luecke (> 3 s
/// ohne guten Fix, danach nicht laenger als 3 s schnell) oder laeuft sie noch, entscheidet die Luftlinie ueber die
/// Luecke: ab 2,5 m/s durchgefahren, sonst endet der Lauf am guten Fix davor. Luecke > 15 s im Lauf trennt (Server
/// GAP_SPLIT_S). Zeiten in ms der Aufnahme-Achse (elapsedMs), Strecke = distAccum.
private struct LaufLuecke {
    static let lueckeMs = 3000
    static let trennMs = 15000
    static let fahrMps = 2.5            // = Ende-Schwelle 9 km/h

    var gT = -1, gD = 0.0, gHr = 0      // letzter guter Fix (gut + Tempo >= 2,5 m/s)
    var fT = -1, fLat = 0.0, fLon = 0.0 // letzter guter Fix ueberhaupt
    var aT = -1, bT = -1, aV = 0.0      // letzte geschlossene Luecke: Beginn, Ende, Tempo ueber die Luftlinie
    var pT = -1, pD = 0.0, pHr = 0      // guter Fix VOR dieser Luecke
    var trennen = false

    mutating func fix(t: Int, d: Double, lat: Double, lon: Double, spd: Double, gut: Bool, hr: Int, laeuft: Bool) {
        guard gut else { return }       // schlechter Fix zaehlt als Luecke
        if fT >= 0 && t - fT > Self.lueckeMs {
            let dla = (lat - fLat) * .pi / 180
            let dlo = (lon - fLon) * .pi / 180 * cos((lat + fLat) / 2 * .pi / 180)
            let m = 6371000 * (dla * dla + dlo * dlo).squareRoot()
            aT = fT; bT = t; aV = m / (Double(t - fT) / 1000)
            pT = gT; pD = gD; pHr = gHr
            if laeuft && t - fT > Self.trennMs { trennen = true }
        }
        fT = t; fLat = lat; fLon = lon
        if spd >= Self.fahrMps { gT = t; gD = d; gHr = hr }
    }

    func schnitt(jetzt: Int, start: Int) -> (t: Int, d: Double, hr: Int)? {
        if fT >= 0 && jetzt - fT > Self.lueckeMs {
            return gT >= 0 && gT >= start ? (gT, gD, gHr) : nil
        }
        if aT < 0 || gT > bT + Self.lueckeMs || pT < 0 || pT < start { return nil }
        if bT - aT <= Self.trennMs && aV >= Self.fahrMps { return nil }
        return (pT, pD, pHr)
    }
}
