import Foundation
import CryptoKit

/// Ersatz-Server fuer Uploads (docs/ERSATZ-SERVER.md, 01.12.2026). Unsichtbar im Hintergrund: ist der Hauptserver
/// wiederholt nicht erreichbar, der Ersatz aber schon, geht der Upload an den Ersatz; der liefert ihn spaeter nach.
/// Gleiche Datei in `Sources/` (Uhr) und `Sources-iOS/` (iPhone) — die Targets teilen keine Quellen.
///
/// - Die Liste (`fb` in /api/devices/config, nur mit `fb=1` angefragt) gilt je Geraete-Token und wird dauerhaft
///   gemerkt — ist der Hauptserver weg, kommt auch keine neue Konfiguration.
/// - Beginn der laufenden Fehlschlag-Serie dauerhaft gemerkt (Apps sind oft nur kurz offen); jeder Erfolg loescht ihn.
/// - Ausweichen nur, wenn die Serie >= 10 min laeuft, ein Ersatz gerade antwortet UND der Hauptserver nach ~30 s
///   noch einmal scheitert. Ohne Netz antwortet auch der Ersatz nicht -> nichts aendert sich.
/// - Der Ersatz bekommt NIE das Geraete-Token, nur die Kopfzeile aus `fb` (Ausweis).
enum ErsatzServer {
    private static let serieKey = "ersatz_serie_seit"
    private static let minSerie: TimeInterval = 10 * 60
    private static let nochmalNs: UInt64 = 30 * 1_000_000_000
    private static let holenAlle: TimeInterval = 6 * 3600
    // Hat ein Ersatz in diesem App-Lauf schon angenommen: fuer 10 min ohne erneute Pruefung/Wartezeit dorthin (eine
    // lange Session hat viele Teile — sonst je Teil ~50 s). Der Hauptserver wird trotzdem bei jedem Aufruf zuerst
    // versucht. Nur im Speicher; jeder Erfolg beim Hauptserver setzt es zurueck.
    private static let aktivDauer: TimeInterval = 10 * 60
    private static var aktivBis: Date = .distantPast
    private static var aktivIndex: Int = -1
    private static let lock = NSLock()
    private static var geholt: [String: Date] = [:]   // je Token: wann zuletzt /config?fb=1 (nur dieser Lauf)

    private static func schluessel(_ token: String) -> String {
        let d = SHA256.hash(data: Data(token.utf8))
        let hex: [String] = d.prefix(8).map { String(format: "%02x", $0) }
        return "ersatz_fb_" + hex.joined()
    }

    static func erfolg() {
        aktivAus()
        let u = UserDefaults.standard
        if u.object(forKey: serieKey) != nil { u.removeObject(forKey: serieKey) }
    }

    static func fehlschlag() {
        let u = UserDefaults.standard
        if u.object(forKey: serieKey) == nil { u.set(Date().timeIntervalSince1970, forKey: serieKey) }
    }

    private static func serieLangGenug() -> Bool {
        let seit: Double = UserDefaults.standard.double(forKey: serieKey)
        if seit <= 0 { return false }
        return Date().timeIntervalSince1970 - seit >= minSerie
    }

    /// Konfigurations-Antwort des Hauptservers (mit `fb=1` angefragt): `fb` merken bzw. loeschen, wenn es fehlt.
    static func merken(config data: Data, token: String) {
        guard let obj = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
        let k = schluessel(token)
        if let fb = obj["fb"] as? [String: Any], let d = try? JSONSerialization.data(withJSONObject: fb) {
            UserDefaults.standard.set(d, forKey: k)
        } else {
            UserDefaults.standard.removeObject(forKey: k)
        }
    }

    private static func liste(_ token: String) -> [String: Any]? {
        guard let d = UserDefaults.standard.data(forKey: schluessel(token)) else { return nil }
        return (try? JSONSerialization.jsonObject(with: d)) as? [String: Any]
    }

    /// Nach einem Erfolg beim Hauptserver: die Ersatz-Liste dieses Tokens auffrischen (hoechstens alle 6 h).
    static func auffrischen(_ token: String, baseURL: String) {
        let k = schluessel(token)
        let jetzt = Date()
        lock.lock()
        let zuletzt: Date = geholt[k] ?? .distantPast
        let faellig: Bool = jetzt.timeIntervalSince(zuletzt) >= holenAlle
        if faellig { geholt[k] = jetzt }
        lock.unlock()
        if !faellig { return }
        Task {
            guard let url = URL(string: baseURL + "/api/devices/config?fb=1") else { return }
            var req = URLRequest(url: url)
            req.timeoutInterval = 30
            req.setValue(token, forHTTPHeaderField: "X-Device-Token")
            guard let (d, r) = try? await URLSession.shared.data(for: req),
                  (r as? HTTPURLResponse)?.statusCode == 200 else { return }
            merken(config: d, token: token)
        }
    }

    /// Zaehlt ein Fehler ohne HTTP-Status (Netz, Zeitueberschreitung) als Fehlschlag? Abbruch durch die App nicht.
    static func netzfehler(_ e: Error) -> Bool {
        if e is CancellationError { return false }
        if let u = e as? URLError, u.code == .cancelled { return false }
        return true
    }

    /// POST an den Hauptserver ueber `direkt`; scheitert er zaehlend (`zaehlt`), ggf. ausweichen.
    /// `direkt` wirft bei HTTP-Fehlern den eigenen Fehlertyp des Aufrufers — der bleibt erhalten.
    static func post(_ path: String, _ body: Data, token: String?, baseURL: String,
                     zaehlt: (Error) -> Bool, direkt: () async throws -> Data) async throws -> Data {
        do {
            let d = try await direkt()
            erfolg()
            if let t = token, path.hasPrefix("/api/ingest/") { auffrischen(t, baseURL: baseURL) }
            return d
        } catch {
            guard let t = token, zaehlt(error) else { throw error }
            fehlschlag()
            if let d = try await versuchen(t, path, body, zaehlt: zaehlt, nochmal: direkt) { return d }
            throw error
        }
    }

    /// Nach einem zaehlenden Fehlschlag: ausweichen, wenn alle Bedingungen erfuellt sind (in dieser Reihenfolge).
    /// Rueckgabe: Antwort (vom Hauptserver oder Ersatz) oder nil = weiter wie heute.
    private static func versuchen(_ token: String, _ path: String, _ body: Data,
                                  zaehlt: (Error) -> Bool, nochmal: () async throws -> Data) async throws -> Data? {
        if !path.hasPrefix("/api/ingest/") { return nil }
        guard let fb = liste(token) else { return nil }
        if !serieLangGenug() { return nil }
        guard let u = fb["u"] as? [String], !u.isEmpty else { return nil }
        let c: [String] = (fb["c"] as? [String]) ?? []
        let k: String = (fb["k"] as? String) ?? ""
        let v: String = (fb["v"] as? String) ?? ""
        // Abkuerzung: derselbe Ersatz hat vor kurzem angenommen -> direkt dorthin, ohne Pruefung und Wartezeit.
        let ai: Int = aktiverErsatz(min(u.count, 3))
        if ai >= 0 {
            if path.hasSuffix("/analyze") { return Data("{}".utf8) }
            let rest0: String = String(path.dropFirst("/api/ingest".count))
            if let d = await senden(u[ai] + rest0, body, k, v) {
                setzeAktiv(ai)
                return d
            }
            aktivAus()   // antwortet nicht mehr -> normaler Ablauf
        }
        // Erst pruefen, ob ein Ersatz antwortet (kurz) — ohne Netz antwortet keiner, dann sofort zurueck wie heute,
        // ohne die 30 s zu warten. Nur wenn einer antwortet: Hauptserver nach ~30 s noch einmal, dann ausweichen.
        var bereit: [Int] = []
        for i in 0..<min(u.count, 3) {
            let pruef: String = i < c.count ? c[i] : ""
            if pruef.isEmpty {
                bereit.append(i)
            } else if await erreichbar(pruef) {
                bereit.append(i)
            }
        }
        if bereit.isEmpty { return nil }
        try? await Task.sleep(nanoseconds: nochmalNs)
        do {
            let d = try await nochmal()
            erfolg()
            return d
        } catch {
            if !zaehlt(error) { throw error }
        }
        if path.hasSuffix("/analyze") { return Data("{}".utf8) }   // Zwischenanalyse gibt es beim Ersatz nicht
        let rest: String = String(path.dropFirst("/api/ingest".count))
        for i in bereit {
            if let d = await senden(u[i] + rest, body, k, v) {
                setzeAktiv(i)
                return d
            }
        }
        return nil
    }

    /// Index des Ersatzes, der vor weniger als 10 min angenommen hat, sonst -1.
    private static func aktiverErsatz(_ anzahl: Int) -> Int {
        lock.lock()
        defer { lock.unlock() }
        if Date() >= aktivBis || aktivIndex < 0 || aktivIndex >= anzahl { return -1 }
        return aktivIndex
    }

    private static func aktivAus() {
        lock.lock()
        aktivBis = .distantPast
        lock.unlock()
    }

    private static func setzeAktiv(_ i: Int) {
        lock.lock()
        aktivIndex = i
        aktivBis = Date().addingTimeInterval(aktivDauer)
        lock.unlock()
    }

    private static func erreichbar(_ adresse: String) async -> Bool {
        guard let url = URL(string: adresse) else { return false }
        var req = URLRequest(url: url)
        req.timeoutInterval = 5
        guard let (_, r) = try? await URLSession.shared.data(for: req) else { return false }
        return (r as? HTTPURLResponse)?.statusCode == 200
    }

    /// POST an einen Ersatz: gleicher Inhalt, nur die Kopfzeile aus `fb` — kein Geraete-Token.
    private static func senden(_ adresse: String, _ body: Data, _ k: String, _ v: String) async -> Data? {
        guard let url = URL(string: adresse) else { return nil }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 30
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !k.isEmpty { req.setValue(v, forHTTPHeaderField: k) }
        req.httpBody = body
        guard let (d, r) = try? await URLSession.shared.data(for: req) else { return nil }
        let code: Int = (r as? HTTPURLResponse)?.statusCode ?? 0
        if !(200...299).contains(code) { return nil }
        return d
    }
}
