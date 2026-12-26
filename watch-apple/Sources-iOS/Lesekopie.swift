import Foundation
import SwiftUI

/// Lesende Kopie (docs/ERSATZ-SERVER.md, „Lesende Kopie (Web und Handy-Apps)", 01.12.2026).
///
/// Ist der Hauptserver weg, eine lesende Kopie `<r>` (gleiche Pfade, Nur-Lese-Modus) aber erreichbar, holt die App
/// alles von dort: `<r>` + derselbe Pfad, dieselbe Anmeldung. Schreibendes geht auch dorthin und bekommt 503
/// `{"nur_lesen": true}` — das zeigt die App als kurzen Hinweis statt als Fehler.
///
/// - Liste: `GET /api/ersatz-lesen` beim App-Start und dann hoechstens alle 6 h, solange der Hauptserver antwortet;
///   dauerhaft in UserDefaults (`lesekopie_liste`), bei leerer Liste vergessen. Leere Liste = alles wie bisher.
/// - Umschalten: zwei Fehlschlaege des Hauptservers im Abstand von mindestens 10 s (Netzfehler, Zeitueberschreitung,
///   HTTP 5xx — nicht 4xx), der Hauptserver antwortet auch auf `/api/health?db=1` nicht UND `<r>/api/health` antwortet in ~5 s mit 200. Antwortet keine Kopie, fehlt das Netz:
///   nichts umschalten.
/// - Zurueck: jede Minute `GET <Hauptserver>/api/health?db=1`; 200 -> sofort zurueck.
/// - Modus nur im Speicher (jeder App-Start beginnt beim Hauptserver).
/// - Uploads der Uhren/Recorder (ErsatzServer.swift, PhoneStore, Bruecken) laufen NICHT hierueber.
enum Lesekopie {
    private static let listeKey = "lesekopie_liste"
    private static let holenAlle: TimeInterval = 6 * 3600
    private static let abstand: TimeInterval = 10
    private static let rueckAlleNs: UInt64 = 60 * 1_000_000_000
    /// Hauptserver samt Datenbank (503, wenn sie weg ist).
    private static let hauptProbe: String = "/api/health?db=1"

    private static let lock = NSLock()
    private static var erstesScheitern: Date?
    private static var kopie: String?              // aktive Kopie (Basisadresse) oder nil = Hauptserver
    private static var zuletztGeholt: Date = .distantPast
    private static var letztePruefung: Date = .distantPast
    private static var pruefungLaeuft = false
    private static var rueckLaeuft = false

    // MARK: Liste

    /// Gemerkte Kopien (hoechstens 3, nur https, ohne Schraegstrich am Ende).
    static func liste() -> [String] {
        UserDefaults.standard.stringArray(forKey: listeKey) ?? []
    }

    /// Beim App-Start: Liste holen (unabhaengig von der 6-h-Frist).
    static func start() {
        lock.lock()
        zuletztGeholt = Date()
        lock.unlock()
        Task { await holen() }
    }

    private static func holen() async {
        guard let url = URL(string: Api.baseURL + "/api/ersatz-lesen") else { return }
        var req = URLRequest(url: url)
        req.timeoutInterval = 15
        guard let (d, r) = try? await URLSession.shared.data(for: req) else { return }
        if (r as? HTTPURLResponse)?.statusCode != 200 { return }
        merken(d)
    }

    /// Antwort von /api/ersatz-lesen auswerten; leer oder nichts Brauchbares -> vergessen.
    static func merken(_ daten: Data) {
        guard let obj = (try? JSONSerialization.jsonObject(with: daten)) as? [String: Any] else { return }
        let roh: [Any] = (obj["lesen"] as? [Any]) ?? []
        var gut: [String] = []
        for e in roh {
            guard var s = e as? String, s.hasPrefix("https://") else { continue }
            while s.hasSuffix("/") { s.removeLast() }
            if !s.isEmpty && !gut.contains(s) { gut.append(s) }
            if gut.count >= 3 { break }
        }
        if gut.isEmpty {
            UserDefaults.standard.removeObject(forKey: listeKey)
        } else {
            UserDefaults.standard.set(gut, forKey: listeKey)
        }
    }

    // MARK: Zustand

    /// Basisadresse der aktiven Kopie, nil = Hauptserver.
    static var aktiveKopie: String? {
        lock.lock()
        defer { lock.unlock() }
        return kopie
    }

    static var imKopieModus: Bool { aktiveKopie != nil }

    /// Host des Hauptservers fuer die Texte ({host}); den Namen der Kopie nennen wir nie.
    static var hauptHost: String { URL(string: Api.baseURL)?.host ?? "pumpfoil.org" }

    private static func istHaupt(_ url: URL) -> Bool {
        let s: String = url.absoluteString
        return s == Api.baseURL || s.hasPrefix(Api.baseURL + "/")
    }

    /// Adresse beim Hauptserver -> dieselbe bei der Kopie (nur im Kopie-Modus, sonst unveraendert).
    static func umleiten(_ url: URL) -> URL {
        guard let r = aktiveKopie, istHaupt(url) else { return url }
        return aufKopie(url, r) ?? url
    }

    private static func aufKopie(_ url: URL, _ r: String) -> URL? {
        let rest: String = String(url.absoluteString.dropFirst(Api.baseURL.count))
        return URL(string: r + rest)
    }

    // MARK: Anfragen

    /// Ersatz fuer `URLSession.shared.data(for:)` bei Aufrufen an den Hauptserver.
    static func daten(for req: URLRequest) async throws -> (Data, URLResponse) {
        try await ausfuehren(req) { r in try await URLSession.shared.data(for: r) }
    }

    /// Ersatz fuer `URLSession.shared.data(from:)` (Bilder, /media).
    static func daten(from url: URL) async throws -> (Data, URLResponse) {
        try await daten(for: URLRequest(url: url))
    }

    /// Ersatz fuer `URLSession.shared.upload(for:from:)` (Fotos, Avatare, FIT-Import — keine Uhren-Uploads).
    static func hochladen(for req: URLRequest, from body: Data) async throws -> (Data, URLResponse) {
        try await ausfuehren(req) { r in try await URLSession.shared.upload(for: r, from: body) }
    }

    /// Ersatz fuer `URLSession.shared.download(for:)` (Datenexport, GET): im Kopie-Modus nur umgeleitet.
    static func laden(for req: URLRequest) async throws -> (URL, URLResponse) {
        var r2 = req
        if let u = req.url { r2.url = umleiten(u) }
        let (datei, resp) = try await URLSession.shared.download(for: r2)
        beobachten(resp)
        return (datei, resp)
    }

    private typealias Senden = (URLRequest) async throws -> (Data, URLResponse)

    private static func ausfuehren(_ req: URLRequest, _ senden: Senden) async throws -> (Data, URLResponse) {
        guard let url = req.url, istHaupt(url) else { return try await senden(req) }
        if let r = aktiveKopie {
            return try await ueberKopie(req, r, senden)
        }
        let antwort: (Data, URLResponse)
        do {
            antwort = try await senden(req)
        } catch {
            if !ErsatzServer.netzfehler(error) { throw error }
            if let ersatz = try await nachScheitern(req, senden) { return ersatz }
            throw error
        }
        beobachten(antwort.1)
        let code: Int = (antwort.1 as? HTTPURLResponse)?.statusCode ?? 0
        if code >= 500 {
            if let ersatz = try await nachScheitern(req, senden) { return ersatz }
            return antwort
        }
        hauptAntwortet()
        return antwort
    }

    private static func ueberKopie(_ req: URLRequest, _ r: String, _ senden: Senden) async throws -> (Data, URLResponse) {
        var r2 = req
        if let u = req.url, let neu = aufKopie(u, r) { r2.url = neu }
        let antwort = try await senden(r2)
        beobachten(antwort.1)
        let code: Int = (antwort.1 as? HTTPURLResponse)?.statusCode ?? 0
        let methode: String = req.httpMethod ?? "GET"
        if code == 503 && methode != "GET" && istNurLesen(antwort.0) {
            Task { @MainActor in LesekopieAnzeige.shared.gesperrt() }
        }
        return antwort
    }

    static func istNurLesen(_ daten: Data) -> Bool {
        guard let obj = (try? JSONSerialization.jsonObject(with: daten)) as? [String: Any] else { return false }
        return (obj["nur_lesen"] as? Bool) == true
    }

    /// Der Hauptserver hat geantwortet (2xx-4xx): Fehlschlag-Serie vergessen, Liste ggf. auffrischen.
    private static func hauptAntwortet() {
        let jetzt = Date()
        lock.lock()
        erstesScheitern = nil
        let faellig: Bool = jetzt.timeIntervalSince(zuletztGeholt) >= holenAlle
        if faellig { zuletztGeholt = jetzt }
        lock.unlock()
        if faellig { Task { await holen() } }
    }

    /// Zaehlender Fehlschlag beim Hauptserver. Rueckgabe: Antwort der Kopie (nach dem Umschalten) oder nil.
    private static func nachScheitern(_ req: URLRequest, _ senden: Senden) async throws -> (Data, URLResponse)? {
        let kandidaten: [String] = liste()
        if kandidaten.isEmpty { return nil }   // nichts gemerkt -> alles wie bisher
        if !zaehlen() { return nil }
        // Erst den Hauptserver selbst fragen: nach einer Pause im Hintergrund scheitern eingefrorene Anfragen, obwohl
        // er laeuft (Fehlalarm 26.12.2026). Antwortet er, bleibt alles, wie es ist.
        let hauptDa: Bool = await gesund(Api.baseURL + hauptProbe, 5)
        if hauptDa {
            hauptAntwortet()
            pruefungFertig()
            return nil
        }
        let r: String? = await umschalten(kandidaten)
        pruefungFertig()
        guard let r else { return nil }
        do {
            return try await ueberKopie(req, r, senden)
        } catch {
            return nil
        }
    }

    /// Fehlschlag zaehlen (synchron, wegen des Locks). true = jetzt die Kopien pruefen: zweiter Fehlschlag mindestens
    /// 10 s nach dem ersten. Ohne Netz scheitert jede Anfrage: hoechstens alle 10 s eine Pruefung, nur eine zugleich.
    private static func zaehlen() -> Bool {
        let jetzt = Date()
        lock.lock()
        defer { lock.unlock() }
        guard let erstes = erstesScheitern else {
            erstesScheitern = jetzt
            return false
        }
        let genug: Bool = jetzt.timeIntervalSince(erstes) >= abstand
        let pruefen: Bool = genug && !pruefungLaeuft && jetzt.timeIntervalSince(letztePruefung) >= abstand
        if pruefen {
            pruefungLaeuft = true
            letztePruefung = jetzt
        }
        return pruefen
    }

    private static func pruefungFertig() {
        lock.lock()
        pruefungLaeuft = false
        lock.unlock()
    }

    private static func einschalten(_ r: String) {
        lock.lock()
        kopie = r
        erstesScheitern = nil
        lock.unlock()
    }

    /// Startet die Rueck-Schleife nur, wenn noch keine laeuft.
    private static func rueckBeginnen() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        if rueckLaeuft { return false }
        rueckLaeuft = true
        return true
    }

    private static func rueckEnde() {
        lock.lock()
        rueckLaeuft = false
        lock.unlock()
    }

    /// Erste Kopie, die auf /api/health mit 200 antwortet, einschalten.
    private static func umschalten(_ kandidaten: [String]) async -> String? {
        for r in kandidaten.prefix(3) {
            if await gesund(r + "/api/health", 5) {
                einschalten(r)
                Task { @MainActor in LesekopieAnzeige.shared.setzeModus(true) }
                rueckSchleife()
                return r
            }
        }
        return nil
    }

    private static func gesund(_ adresse: String, _ warten: TimeInterval) async -> Bool {
        guard let url = URL(string: adresse) else { return false }
        var req = URLRequest(url: url)
        req.timeoutInterval = warten
        req.cachePolicy = .reloadIgnoringLocalCacheData
        guard let (_, r) = try? await URLSession.shared.data(for: req) else { return false }
        return (r as? HTTPURLResponse)?.statusCode == 200
    }

    /// Jede Minute beim Hauptserver nachfragen; antwortet er, sofort zurueck.
    private static func rueckSchleife() {
        if !rueckBeginnen() { return }
        Task {
            while aktiveKopie != nil {
                try? await Task.sleep(nanoseconds: rueckAlleNs)
                if await gesund(Api.baseURL + hauptProbe, 10) { zurueck() }
            }
            rueckEnde()
        }
    }

    private static func zurueck() {
        lock.lock()
        kopie = nil
        erstesScheitern = nil
        lock.unlock()
        Task { @MainActor in
            LesekopieAnzeige.shared.setzeModus(false)
            LesekopieAnzeige.shared.setzeStand(nil, gesehen: false)
        }
        hauptAntwortet()
    }

    /// `X-Nur-Lesen` an der Antwort -> Leiste an (mit Datenstand); fehlt die Kopfzeile -> Leiste aus.
    private static func beobachten(_ resp: URLResponse) {
        guard let http = resp as? HTTPURLResponse else { return }
        let wert: String? = http.value(forHTTPHeaderField: "X-Nur-Lesen")
        let stand: Date? = wert.flatMap { standLesen($0) }
        let gesehen: Bool = wert != nil
        Task { @MainActor in LesekopieAnzeige.shared.setzeStand(stand, gesehen: gesehen) }
    }

    /// ISO-Zeit aus Postgres (`2026-12-01T10:23:45.123456+00:00`): Sekundenbruchteile weg, dann ISO 8601.
    /// "1" (Stand unbekannt) oder Unlesbares -> nil.
    static func standLesen(_ roh: String) -> Date? {
        var s: String = roh.trimmingCharacters(in: .whitespaces)
        if let punkt = s.firstIndex(of: ".") {
            var ende = s.index(after: punkt)
            while ende < s.endIndex, s[ende].isNumber { ende = s.index(after: ende) }
            s.removeSubrange(punkt..<ende)
        }
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: s)
    }
}

/// Was die Oberflaeche von der lesenden Kopie zeigt (Leiste oben, Hinweis bei gesperrtem Schreiben, Anmeldeseite).
@MainActor
final class LesekopieAnzeige: ObservableObject {
    static let shared = LesekopieAnzeige()

    /// Antworten tragen gerade `X-Nur-Lesen` -> Leiste zeigen.
    @Published private(set) var leiste = false
    /// Datenstand der Kopie (nil = unbekannt).
    @Published private(set) var stand: Date?
    @Published private(set) var kopieModus = false
    /// Kurzer Hinweis nach einem gesperrten Schreibversuch.
    @Published private(set) var hinweis = false
    private var hinweisNr = 0

    /// Anmeldeseite: Google/Facebook/Apple ausblenden.
    var aufKopie: Bool { kopieModus || leiste }

    func setzeModus(_ an: Bool) {
        if kopieModus != an { kopieModus = an }
    }

    func setzeStand(_ s: Date?, gesehen: Bool) {
        if leiste != gesehen { leiste = gesehen }
        if !gesehen {
            if stand != nil { stand = nil }
            return
        }
        if let s, stand != s { stand = s }
    }

    func gesperrt() {
        hinweisNr += 1
        let nr: Int = hinweisNr
        hinweis = true
        Task { @MainActor in
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            if self.hinweisNr == nr { self.hinweis = false }
        }
    }

    /// Minuten seit dem Datenstand als Text; unbekannt -> "?".
    func minutenText(_ jetzt: Date) -> String {
        guard let stand else { return "?" }
        let sek: Double = jetzt.timeIntervalSince(stand)
        let min: Int = max(0, Int(sek / 60))
        return String(min)
    }
}

/// Schmale Leiste oben, solange Antworten `X-Nur-Lesen` tragen.
struct LesekopieLeiste: View {
    @ObservedObject private var anzeige = LesekopieAnzeige.shared
    @AppStorage("appLang") private var lang = "de"

    var body: some View {
        if anzeige.leiste {
            TimelineView(.periodic(from: Date(), by: 30)) { ctx in
                leistenText(ctx.date)
            }
        }
    }

    private func leistenText(_ jetzt: Date) -> some View {
        let host: String = Lesekopie.hauptHost
        let roh: String = Loc.t("nurlesen.leiste", lang)
        let text: String = roh.replacingOccurrences(of: "{host}", with: host)
            .replacingOccurrences(of: "{min}", with: anzeige.minutenText(jetzt))
        return Text(text)
            .font(.footnote)
            .foregroundStyle(Color.black)
            .multilineTextAlignment(.leading)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(Color(red: 0.99, green: 0.83, blue: 0.30))
    }
}

/// Kurzer Hinweis unten nach einem gesperrten Schreibversuch (503 `nur_lesen`).
struct LesekopieHinweis: View {
    @ObservedObject private var anzeige = LesekopieAnzeige.shared
    @AppStorage("appLang") private var lang = "de"

    var body: some View {
        if anzeige.hinweis {
            hinweisText
                .transition(.opacity)
        }
    }

    private var hinweisText: some View {
        let text: String = Loc.t("nurlesen.gesperrt", lang).replacingOccurrences(of: "{host}", with: Lesekopie.hauptHost)
        return Text(text)
            .font(.subheadline)
            .foregroundStyle(Color.white)
            .multilineTextAlignment(.center)
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(Color.black.opacity(0.85), in: RoundedRectangle(cornerRadius: 12))
            .padding(.horizontal, 24)
            .padding(.bottom, 90)
    }
}
