import Foundation
import Network

// Erreichbarkeit: meldet, ob überhaupt eine Netzverbindung besteht, damit wir
// den Sync überspringen können statt in einen Timeout zu laufen.
final class Reachability {
    static let shared = Reachability()
    private let monitor = NWPathMonitor()
    private(set) var isOnline = true
    private init() {
        monitor.pathUpdateHandler = { [weak self] path in
            self?.isOnline = (path.status == .satisfied)
        }
        monitor.start(queue: DispatchQueue(label: "org.pumpfoil.net"))
    }
}

// Server-Anbindung: Pairing + Raw-Ingest-Contract (docs/ingest-contract.md).
enum Api {
    // HTTP-Fehler mit Status -> Aufrufer kann 401 (ungültiges Token) gezielt behandeln.
    struct ApiError: LocalizedError {
        let status: Int
        let body: String
        var errorDescription: String? { "HTTP \(status)" + (body.isEmpty ? "" : ": \(body)") }
    }
    // Default Produktion; für lokale Tests in den Einstellungen überschreibbar.
    static var baseURL: String {
        UserDefaults.standard.string(forKey: "baseURL") ?? "https://pumpfoil.org"
    }
    static var deviceToken: String? {
        get { UserDefaults.standard.string(forKey: "deviceToken") }
        set { UserDefaults.standard.setValue(newValue, forKey: "deviceToken") }
    }
    /// Eigene App-Version (CFBundleShortVersionString aus dem Bundle) — EINE Quelle für
    /// Config-Abruf (v=) und Session-Start (app_version). Leer, falls im Bundle nicht gesetzt.
    static let appVersion: String = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""

    struct PairResponse: Decodable { let device_token: String; let user_id: Int }
    struct StartResponse: Decodable { let session_id: Int; let received_chunks: [Int] }
    struct Ack: Decodable {}   // ignoriert Felder wie {"ok":true,...}

    // Reverse-Pairing: die Uhr erzeugt einen Code, der Nutzer trägt ihn auf der
    // Web-App ein (Code an der Uhr tippen wäre umständlich).
    struct PairInitResponse: Decodable { let code: String; let claim_token: String }
    struct PairPollResponse: Decodable { let device_token: String? }

    static func pairInit() async throws -> PairInitResponse {
        // Schon verbunden (Konto-Wechsel per Code)? Bisheriges Token mitschicken — der Server
        // widerruft es, sobald diese Uhr das neue abholt (wie Garmin 1.0.93, 14.10.2026).
        var body: [String: Any] = [:]
        if let t = deviceToken, !t.isEmpty { body["old_token"] = t }
        return try await post("/api/devices/pair-init", body, auth: false)
    }

    /// Laeuft der Handy-Recorder desselben Kontos? state 0 = nichts zeigen, 1 = nimmt auf,
    /// 2 = laeuft, aber seit ago_min Minuten keine Daten.
    struct PhoneRec: Codable { let state: Int; let ago_min: Int }
    struct LiveStatus: Decodable { let phone_rec: PhoneRec? }
    static func liveStatus() async throws -> PhoneRec? {
        guard let url = URL(string: baseURL + "/api/devices/live-status") else { throw err("Bad URL") }
        var req = URLRequest(url: url)
        req.timeoutInterval = 10
        if let t = deviceToken { req.setValue(t, forHTTPHeaderField: "X-Device-Token") }
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError(status: code, body: "") }
        return try JSONDecoder().decode(LiveStatus.self, from: data).phone_rec
    }

    // Erster brauchbarer GPS-Fix im Startbildschirm -> einmal je App-Start an den Server (Jan,
    // 15.10.2026). Der Server merkt sich NUR den Spot im Umkreis von 1 km, nicht die Position; ohne
    // Spot in der Naehe zaehlt man nicht als „gerade am Pumpen". 0 = offen, 1 = unterwegs, 2 = erledigt.
    @MainActor private static var posStand = 0
    @MainActor private static var posVersuche = 0

    @MainActor static func meldePosition(lat: Double, lon: Double) {
        guard posStand == 0, posVersuche < 3, let t = deviceToken, !t.isEmpty else { return }
        posStand = 1
        posVersuche += 1
        Task { @MainActor in
            do {
                let _: Ack = try await post("/api/devices/position", ["lat": lat, "lon": lon])
                posStand = 2
            } catch let e as ApiError {
                posStand = (400..<500).contains(e.status) ? 2 : 0   // Token weg/abgelehnt: nicht wiederholen
            } catch {
                posStand = 0                                        // Netz: beim naechsten Fix nochmal
            }
        }
    }

    // Pollt, ob der Code in der Web-App eingelöst wurde -> dann kommt das Device-Token.
    static func pairPoll(claimToken: String) async throws -> PairPollResponse {
        guard let url = URL(string: baseURL + "/api/devices/pair-poll?claim_token=" + claimToken)
        else { throw err("Bad URL") }
        var req = URLRequest(url: url)
        req.timeoutInterval = 10
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError(status: code, body: "") }
        return try JSONDecoder().decode(PairPollResponse.self, from: data)
    }

    /// Sportart zur Wahl auf der Uhr (Server-Config `sports`, 19.10.2026).
    struct SportOpt: Codable, Identifiable, Equatable {
        let id: String
        let name: String
    }

    struct FoilOpt: Codable, Identifiable, Equatable {
        let id: Int
        let label: String
        let min: Int
        let max: Int
    }

    struct DeviceConfig: Codable {
        let views: [[Int]]
        let colorByValue: Bool
        let alarmEnabled: Bool
        let speedHigh: Int
        let speedLow: Int
        let alarmPatternHigh: String?   // Vibrationsmuster Max-Alarm (optional/abwärtskompatibel)
        let alarmPatternLow: String?    // Vibrationsmuster Min-Alarm
        let alarmRepeat: String?        // "once" | "continuous"
        let alarmRepeatS: Int?          // bei "continuous": Abstand der Wiederholungen in Sekunden
        let hrHigh: Int?                // Puls-Obergrenze in bpm (0/nil = aus)
        let alarmPatternHr: String?     // Vibrationsmuster Puls-Alarm
        // Marken IM LAUF: Punkte, die man ERREICHT (Strecke/Zeit koennen nicht weniger werden) —
        // je ein eigener Modus ("once" = nur bei N | "every" = jedes Vielfache), KEIN alarmRepeat.
        let runDistM: Int?              // Marke alle/bei N Metern im Lauf (0/nil = aus)
        let runDistMode: String?        // "once" | "every"
        let alarmPatternDist: String?
        let runTimeS: Int?              // Marke alle/bei N Sekunden im Lauf (0/nil = aus)
        let runTimeMode: String?
        let alarmPatternTime: String?
        let alarmDefault: String?       // Uhr-Vorwahl: "foil" | "fixed"
        let foils: [FoilOpt]?   // Auto-Alarm je Foil (optional/abwärtskompatibel zum Cache)
        let sports: [SportOpt]? // Sportart-Wahl (19.10.2026, nur mit sp=1; Standard zuerst)
        let offFoilView: [Int]? // Screen für off-foil (Auto-Umschaltung)
        let pauseView: [Int]?   // Pausen-Screen (Dümpeln zwischen den Läufen), optional
        let language: String?   // Profil-Sprache (de/gsw/de-AT/en/fr/it/es) für On-Device-Texte
        let recordMode: String? // Aufzeichnungsmodus: full | lite | gps (für speicherarme Uhren)
        let autoStart: Bool?    // GPS-Auto-Start (optional/abwärtskompatibel zum Cache)
        // Profil-Einstellung: "hold" (Default) = 2 s halten, "press" = ein Tipp genuegt.
        // Gilt fuer alle Uhren des Nutzers; nil = alte Antwort/Cache -> halten wie bisher.
        let stopMode: String?
        // Wassersperre: "auto" (Default) | "on" | "off". "auto" heisst hier ANBIETEN, aber nicht
        // von selbst einschalten — bestehende Nutzer sollen nichts Neues vorfinden, was ihre Uhr
        // ungefragt sperrt. "on" sperrt beim Start der Aufnahme. nil = alte Antwort/Cache -> auto.
        let waterLock: String?
        // Eigene Layouts (F2/F3). `pages`/`offFoilPages`/`pausePages` sind GEMISCHT: ein Eintrag ist
        // entweder eine 3-Feld-Seite ([Int]) oder eine Layout-ID (Int) -- deshalb LayoutPrimOrList
        // statt [[Int]]. `layouts` bildet Layout-ID -> Definition ab. `layoutsOn` ist nur die
        // VOREINSTELLUNG des Schalters auf der Uhr, kein Veto (wie bei Garmin).
        let layoutsOn: Bool?
        let pages: [LayoutPrimOrList]?
        let offFoilPages: [LayoutPrimOrList]?
        let pausePages: [LayoutPrimOrList]?
        let browseAll: Bool?
        let latestVersion: String?   // Update-Hinweis (leer = keiner); seit a08e67d plattform-generisch
        // Wert-Skalen der Layout-Grafiken: Puls-Zonen aus dem PROFIL (watchOS hat keine
        // Zonen-API) und die Geschwindigkeitsspanne. Optional -> alter Server/Cache bleibt lesbar.
        let hrZones: [Int]?
        let speedZones: [Int]?
        // Handy-Recorder desselben Kontos (seit 14.10.2026); alter Server/Cache -> nil.
        let phone_rec: PhoneRec?
    }

    // Letzte erfolgreich geladene Config — damit die Uhr offline mit den zuletzt
    // bekannten Einstellungen sofort startklar ist.
    static func cachedConfig() -> DeviceConfig? {
        guard let d = UserDefaults.standard.data(forKey: "deviceConfigCache") else { return nil }
        return try? JSONDecoder().decode(DeviceConfig.self, from: d)
    }
    static func cacheConfig(_ c: DeviceConfig) {
        if let d = try? JSONEncoder().encode(c) {
            UserDefaults.standard.set(d, forKey: "deviceConfigCache")
        }
    }

    /// wantLayouts: der Nutzer hat eigene Layouts nicht abgeschaltet -> `lay=1` anfordern
    /// (derselbe Parameter wie bei Garmin; auf watchOS gibt es keine Speichergrenze).
    static func deviceConfig(wantLayouts: Bool = true) async throws -> DeviceConfig {
        // Version + Plattform melden -> Update-Hinweis im Web.
        let v: String = appVersion
        let lay = wantLayouts ? "&lay=1" : ""
        let q = (v.isEmpty ? "?p=apple"
            : "?v=\(v.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? v)&p=apple") + lay
            + "&sp=1"   // diese Uhr kann eine Sportart waehlen -> Liste `sports` (19.10.2026)
            + "&fb=1"   // Ersatz-Server fuer Uploads -> Feld `fb` (ErsatzServer, 01.12.2026)
        guard let url = URL(string: baseURL + "/api/devices/config" + q) else { throw err("Bad URL") }
        var req = URLRequest(url: url)
        req.timeoutInterval = 10   // nicht ewig warten — der Nutzer kann „Jetzt nicht" tippen
        if let t = deviceToken { req.setValue(t, forHTTPHeaderField: "X-Device-Token") }
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError(status: code, body: "") }
        let c = try JSONDecoder().decode(DeviceConfig.self, from: data)
        cacheConfig(c)
        if let t = deviceToken { ErsatzServer.merken(config: data, token: t) }
        return c
    }

    static func startSession(_ body: [String: Any]) async throws -> StartResponse {
        // App-Version DIESER Aufnahme mitschicken. Neue Aufnahmen haben sie schon in meta.json
        // (Version zum Aufnahmezeitpunkt); für Aufnahmen aus älteren Builds hier nachgezogen.
        var b: [String: Any] = body
        if b["app_version"] == nil, !appVersion.isEmpty {
            b["app_version"] = appVersion
        }
        return try await post("/api/ingest/session", b)
    }

    static func uploadChunk(_ uuid: String, _ body: [String: Any]) async throws {
        let _: Ack = try await post("/api/ingest/session/\(uuid)/chunk", body)
    }

    /// Chunks je Sammel-Anfrage. Der Server nimmt bis 30 (`MAX_SAMMEL_CHUNKS`); 20 sind gut
    /// drei Minuten Aufnahme, bei 50 Hz rund 70 KB — klein genug fuer den Weg ueber das iPhone.
    static let sammelGroesse = 20

    struct ChunksAck: Decodable { let ok: Bool; let received: [Int] }

    /// Mehrere Chunks in EINER Anfrage (Server seit 29.09.2026). Die Chunkgroesse stammt aus dem
    /// Garmin-BLE-Limit, das die Apple Watch nicht hat: Session A brauchte 1848 Einzel-Anfragen fuer (Fall 2026-09-29-ac)
    /// 2,2 MB und drei Tage. Liefert die Indizes, die der Server GESPEICHERT hat — nur die zaehlen.
    static func uploadChunks(_ uuid: String, _ chunks: [[String: Any]]) async throws -> [Int] {
        let a: ChunksAck = try await post("/api/ingest/session/\(uuid)/chunks", ["chunks": chunks])
        return a.received
    }

    static func complete(_ uuid: String, endedAt: String, totalChunks: Int,
                         pauses: [[Int]]? = nil) async throws {
        var body: [String: Any] = ["ended_at": endedAt, "total_chunks": totalChunks]
        // Pausenfenster nur mitschicken, wenn es welche gibt — ein leeres Feld wuerde auf dem
        // Server `pause_windows` loeschen, falls ein Wiederholungsversuch ohne sie ankommt.
        if let p = pauses, !p.isEmpty { body["pauses"] = p }
        let _: Ack = try await post("/api/ingest/session/\(uuid)/complete", body)
    }

    /// Teil-Analyse waehrend die Aufnahme laeuft (Pause). Schliesst die Session NICHT ab.
    static func analyze(_ uuid: String) async throws {
        let _: Ack = try await post("/api/ingest/session/\(uuid)/analyze", [:])
    }

    /// Ist der Hauptserver wiederholt nicht erreichbar, geht ein Upload unsichtbar an einen Ersatz-Server
    /// (ErsatzServer, docs/ERSATZ-SERVER.md) — nur wenn der Server einen genannt hat.
    private static func post<T: Decodable>(_ path: String, _ body: [String: Any], auth: Bool = true) async throws -> T {
        guard let url = URL(string: baseURL + path) else { throw err("Bad URL") }
        let daten: Data = try JSONSerialization.data(withJSONObject: body)
        let token: String? = auth ? deviceToken : nil
        let data: Data = try await ErsatzServer.post(path, daten, token: token, baseURL: baseURL,
                                                     zaehlt: zaehlt, direkt: { try await postDirekt(url, daten, token) })
        return try JSONDecoder().decode(T.self, from: data)
    }

    /// Netzfehler, Zeitueberschreitung oder 5xx — nicht 4xx (der Hauptserver lebt).
    private static func zaehlt(_ e: Error) -> Bool {
        if let a = e as? ApiError { return a.status >= 500 }
        return ErsatzServer.netzfehler(e)
    }

    private static func postDirekt(_ url: URL, _ daten: Data, _ token: String?) async throws -> Data {
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue(t, forHTTPHeaderField: "X-Device-Token") }
        req.httpBody = daten
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else {
            throw ApiError(status: code, body: String(data: data, encoding: .utf8) ?? "")
        }
        return data
    }

    private static func err(_ msg: String) -> NSError {
        NSError(domain: "Pumpfoil", code: 0, userInfo: [NSLocalizedDescriptionKey: msg])
    }
}

// ISO-8601 mit "Z" (UTC) — passt zum Server-Contract.
extension Date {
    var iso8601Z: String {
        let f = ISO8601DateFormatter()
        f.timeZone = TimeZone(identifier: "UTC")
        return f.string(from: self)
    }
}
