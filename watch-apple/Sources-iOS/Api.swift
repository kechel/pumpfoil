import Foundation

// REST-Client zur Pumpfoil-API (JWT Bearer). Spiegelt web/src/lib/api.ts.
enum Api {
    static let baseURL = "https://pumpfoil.org"

    static var token: String? {
        get { UserDefaults.standard.string(forKey: "authToken") }
        set { UserDefaults.standard.setValue(newValue, forKey: "authToken") }
    }

    // Wird bei abgelaufener/ungültiger Session (401 auf authentifizierten Request) aufgerufen
    // -> die UI schickt zum Login. Von SessionStore gesetzt.
    static var onUnauthorized: (() -> Void)?

    private struct TokenResponse: Decodable { let access_token: String }

    static func login(email: String, password: String) async throws -> String {
        let r: TokenResponse = try await request(
            "/api/auth/login", method: "POST",
            body: ["email": email, "password": password], auth: false)
        return r.access_token
    }

    // Aktuell gewählte UI-Sprache der App -> Profilsprache bei NEUEM Konto.
    // Geht als Profilsprache mit, wenn hier ein Konto ENTSTEHT — deshalb darf der Rueckfall
    // nicht Deutsch sein: sonst traegt ein franzoesisches Geraet Deutsch ins Konto ein und die
    // PWA zeigt es spaeter auch auf Deutsch. PumpfoilApp.init() setzt den Schluessel beim ersten
    // Start, der Rueckfall hier ist nur der Guertel zum Hosentraeger.
    // NICHT `private`: `ApiError` unten ist ein eigener Typ auf oberster Ebene und braucht
    // die Sprache fuer seine Fehlertexte (seit 14.09.2026 uebersetzt statt fest deutsch).
    static var uiLang: String { UserDefaults.standard.string(forKey: "appLang") ?? Loc.systemLang() }

    static func register(email: String, password: String, name: String) async throws -> String {
        var body: [String: Any] = ["email": email, "password": password, "language": uiLang]
        if !name.isEmpty { body["display_name"] = name }
        let r: TokenResponse = try await request("/api/auth/register", method: "POST", body: body, auth: false)
        return r.access_token
    }

    static func nativeApple(idToken: String, name: String) async throws -> String {
        var body: [String: Any] = ["id_token": idToken, "language": uiLang]
        if !name.isEmpty { body["name"] = name }
        let r: TokenResponse = try await request("/api/auth/oauth/native/apple", method: "POST", body: body, auth: false)
        return r.access_token
    }

    /// Feedback senden -> id der Meldung. Die Anhaenge haengen danach an GENAU dieser Meldung
    /// (und nur innerhalb der Serverfrist von 30 Minuten).
    @discardableResult
    static func submitFeedback(_ text: String, url: String = "ios-app") async throws -> Int {
        struct Ok: Decodable { let ok: Bool?; let id: Int? }
        let r: Ok = try await request("/api/feedback", method: "POST", body: ["text": text, "url": url], auth: true)
        await OnlineStore.shared.supporterNeu()
        return r.id ?? 0
    }

    /// Anhang an die eben abgeschickte Meldung (Screenshot oder Log), multipart wie
    /// `uploadSessionPhoto`. Die verbindliche Pruefung macht der Server: Weissliste der
    /// Endungen, hoechstens 3 Dateien, Bilder werden neu kodiert.
    static func feedbackAttachment(_ feedbackId: Int, data: Data, filename: String, mime: String) async throws {
        guard let url = URL(string: baseURL + "/api/feedback/\(feedbackId)/attachment") else { throw ApiError.badURL }
        let boundary = "----pumpfoil\(Int(Date().timeIntervalSince1970 * 1000))"
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(mime)\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 60
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (respData, resp) = try await Lesekopie.hochladen(for: req, from: body)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, String(data: respData, encoding: .utf8) ?? "") }
    }

    static func forgotPassword(_ email: String) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/auth/forgot-password", method: "POST", body: ["email": email], auth: false)
    }

    static func getProfile() async throws -> Profile {
        try await request("/api/auth/me", method: "GET", body: nil, auth: true)
    }

    /// Gruener Online-Punkt am eigenen Profilbild fuer andere sichtbar (Profil-Schalter, Standard an).
    @discardableResult
    static func setShowOnline(_ an: Bool) async throws -> Profile {
        try await request("/api/auth/me", method: "PATCH", body: ["show_online": an], auth: true)
    }

    /// Oeffentliche Foiler-Seite eines Nutzers. 404 = nicht verfuegbar (abgeschaltet, gesperrt,
    /// unter 13) — der Server verraet bewusst nicht, welcher Grund es ist.
    /// `als` = Vorschau der EIGENEN Seite (Home › Profil, 04.11.2026): "freunde" | "alle" — so, wie sie diese sehen.
    static func foilerProfil(_ id: Int, als: String? = nil) async throws -> FoilerProfil {
        let q: String = als.map { "?als=" + $0 } ?? ""
        return try await request("/api/community/foiler/\(id)" + q, method: "GET", body: nil, auth: true)
    }

    // Freunde (15.10.2026, PWA Friends.tsx). Regeln und was eine Freundschaft freigibt: server
    // app/freunde.py — die App entscheidet nichts, sie zeigt nur den Stand.
    static func friends() async throws -> FreundeListe {
        try await request("/api/friends", method: "GET", body: nil, auth: true)
    }
    struct FreundeAnzahl: Decodable { let incoming: Int }
    /// Nur „wer von meinen Freunden pumpt gerade wo" — Startseite (FreundePumpenZeile).
    static func friendsActive() async throws -> [FreundKurz] {
        try await request("/api/friends/active", method: "GET", body: nil, auth: true)
    }
    static func friendsCount() async throws -> Int {
        let r: FreundeAnzahl = try await request("/api/friends/count", method: "GET", body: nil, auth: true)
        return r.incoming
    }
    /// Neuer Stand aus MEINER Sicht: "freund" | "angefragt" | nil.
    struct FreundStatus: Decodable { let status: String? }
    static func friendRequest(_ id: Int) async throws -> String? {
        let r: FreundStatus = try await request("/api/friends/\(id)/request", method: "POST", body: nil, auth: true)
        return r.status
    }
    static func friendAccept(_ id: Int) async throws -> String? {
        let r: FreundStatus = try await request("/api/friends/\(id)/accept", method: "POST", body: nil, auth: true)
        return r.status
    }
    static func friendDecline(_ id: Int) async throws -> String? {
        let r: FreundStatus = try await request("/api/friends/\(id)/decline", method: "POST", body: nil, auth: true)
        return r.status
    }
    static func friendRemove(_ id: Int) async throws -> String? {
        let r: FreundStatus = try await request("/api/friends/\(id)", method: "DELETE", body: nil, auth: true)
        return r.status
    }

    static func updateDisplayName(_ name: String) async throws -> Profile {
        try await request("/api/auth/me", method: "PUT", body: ["display_name": name], auth: true)
    }

    // DSGVO: eigenes Konto + ALLE Daten unwiderruflich löschen (App-Store-Pflicht 5.1.1(v)).
    static func deleteAccount() async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/auth/me", method: "DELETE", body: nil, auth: true)
    }

    // `sport`: "all" (Default) schraenkt nicht ein und wird gar nicht erst mitgeschickt — wie die
    // PWA (api.ts). Der Server liest es fuer eigene Sessions wie der Community-Feed (27.09.2026).
    static func sessions(month: String? = nil, filter: String = "pump", accelOnly: Bool = false,
                         sport: String = "all", board: Bool = false, limit: Int? = nil, offset: Int = 0,
                         foilId: Int? = nil, sort: String = "neu") async throws -> [SessionSummary] {
        var qs = "?filter=\(filter)"
        // Seitenweise (Home: die drei neuesten; Meine: 20 je Seite beim Scrollen). Ohne limit die ganze Liste (bei Jan 1,4 MB).
        if let limit { qs += "&limit=\(limit)" }
        if offset > 0 { qs += "&offset=\(offset)" }
        if let month, !month.isEmpty { qs += "&month=\(month)" }
        if accelOnly { qs += "&accel_only=true" }
        if board { qs += "&board=true" }   // nur Handy am Brett (POB)
        if let foilId { qs += "&foil_id=\(foilId)" }   // Filter-Knopf (18.11.2026)
        // Sortierung (Filter-Knopf, nur Meine, web 18a2299b1): neu | alt | lauf_m | lauf_s | foil_m | foil_s | tempo.
        if !sort.isEmpty, sort != "neu" { qs += "&sort=" + queryWert(sort) }
        qs += sportQuery(sport)
        return try await request("/api/sessions\(qs)", method: "GET", body: nil, auth: true)
    }

    static func sessionMonths(filter: String = "pump", sport: String = "all") async throws -> [MonthCount] {
        try await request("/api/sessions/months?filter=\(filter)\(sportQuery(sport))", method: "GET", body: nil, auth: true)
    }

    /// "&sport=<x>" fuer eine echte Sportart, leer fuer "all"/leer.
    private static func sportQuery(_ sport: String) -> String {
        guard !sport.isEmpty, sport != "all" else { return "" }
        return "&sport=" + queryWert(sport)
    }

    /// Wert fuer einen Query-Parameter. `.urlQueryAllowed` laesst `&=+?#` roh stehen — ein rohes „+"
    /// liest der Server als Leerzeichen, und aus „pumpfoil+foil_scoot" (Pumpfoil + Foil Scoot) wird
    /// eine unbekannte Sportart (web dfea31118). Fuer JEDES `sport=` (und andere freie Werte) diesen nehmen.
    static func queryWert(_ s: String) -> String {
        var erlaubt = CharacterSet.urlQueryAllowed
        erlaubt.remove(charactersIn: "&=+?#")
        return s.addingPercentEncoding(withAllowedCharacters: erlaubt) ?? s
    }

    // Sportarten mit mindestens einem Lauf (all time, Community-Filter) — Auswahl des
    // Sportart-Filters in Sessions-Liste und Spot-Karte (PWA api.communitySports).
    /// `spot`: nur die Sportarten dieses Spots (Sessions statt Laeufe; Filter-Knoepfe der Spot-Seite, 28.10.2026).
    static func communitySports(spot: String? = nil) async throws -> [CommunitySport] {
        var pfad = "/api/community/sports"
        if let spot, !spot.isEmpty { pfad += "?spot=" + (spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot) }
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    /// Eigene Uhren, die vermutlich gerade aufnehmen (wie die PWA-Startseite).
    struct LiveWatch: Decodable, Identifiable { let device_id: Int; let device: String; let last_seen_age_s: Int; let state: String
        var id: Int { device_id } }
    struct LiveStatus: Decodable { let watches: [LiveWatch] }
    static func liveStatus() async throws -> LiveStatus {
        try await request("/api/devices/live", method: "GET", body: nil, auth: true)
    }

    /// Neue Sessions seit Mitternacht (lokal) — „X new sessions today" wie die PWA.
    /// `pumping_here` (seit 14.10.2026) kommt nur bei einem Spot als ID und nicht „Meine": ja/nein
    /// nach der Regel der gruenen Spots, entschieden auf dem Server (kleine Spots nie `true`).
    /// `friends_here` (15.10.2026): FREUNDE, die gerade an diesem Spot pumpen, mit Namen — der
    /// Server liefert sie nur an deren Freunde (server app/freunde.py).
    struct FreundHier: Decodable { let user_id: Int; let name: String? }
    struct TodayCount: Decodable { let n: Int; var pumping_here: Bool? = nil; var friends_here: [FreundHier]? = nil }
    static func sessionsToday(mine: Bool, spot: String?, accelOnly: Bool, sport: String, board: Bool,
                              freunde: Bool = false) async throws -> TodayCount {
        let mitternacht = Int(Calendar.current.startOfDay(for: Date()).timeIntervalSince1970 * 1000)
        var q = "since_ms=\(mitternacht)&accel_only=\(accelOnly)&mine=\(mine)"
        q += "&sport=" + queryWert(sport)
        if let spot, !spot.isEmpty { q += "&spot=" + (spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot) }
        if board { q += "&board=true" }
        if freunde { q += "&friends=1" }
        return try await request("/api/community/sessions-today?" + q, method: "GET", body: nil, auth: true)
    }

    static func inProgress() async throws -> [InProgressSession] {
        try await request("/api/sessions/in-progress", method: "GET", body: nil, auth: true)
    }

    // Nachbar-Sessions (älter/neuer) für die Vor/Zurück-Navigation im Detail. Mit dem Filter der
    // Liste, aus der man kam (s. NachbarFilter.swift) — ohne Angaben antwortet der Server wie
    // bisher: eigene Sessions, gleiche Art wie die aktuelle.
    struct Neighbors: Decodable { let older: Int?; let newer: Int? }
    static func sessionNeighbors(_ id: Int, query: String = "") async throws -> Neighbors {
        try await request("/api/sessions/\(id)/neighbors\(query)", method: "GET", body: nil, auth: true)
    }

    // Eigenes Passwort ändern (PUT-Alias; funktioniert auch für iOS).
    static func changePassword(current: String, newPw: String) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/auth/me/password", method: "PUT",
                                      body: ["current_password": current, "new_password": newPw], auth: true)
    }

    /// `quelleApp`: bei einer Garmin-Connect-Session die Auswertung der eigenen Aufnahme derselben Fahrt (web ?quelle=app).
    static func session(_ id: Int, quelleApp: Bool = false) async throws -> SessionDetail {
        try await request("/api/sessions/\(id)" + (quelleApp ? "?quelle=app" : ""), method: "GET", body: nil, auth: true)
    }

    // Carve-Erkennung (nur Anzeige): Grad-Buckets + geglättete 25-Hz-Bögen mit Kurvenlage-g.
    // Startversuche einer Session (nur die MISSLUNGENEN — die geglueckten sind die Laeufe).
    // Wird serverseitig frisch gerechnet, deshalb erst beim Einschalten des Schalters holen.
    static func sessionAttempts(_ id: Int) async throws -> [AttemptLine] {
        let r: AttemptsAntwort = try await request("/api/sessions/\(id)/attempts", method: "GET",
                                                   body: nil, auth: true)
        return r.attempts
    }

    /// Wind am Spot + Wenden/Halsen (nur Wind-Sportarten), 19.10.2026.
    static func sessionWind(_ id: Int) async throws -> SessionWindAntwort {
        try await request("/api/sessions/\(id)/wind", method: "GET", body: nil, auth: true)
    }
    static func sessionManoever(_ id: Int) async throws -> ManoeverAntwort {
        try await request("/api/sessions/\(id)/manoever", method: "GET", body: nil, auth: true)
    }

    static func sportVerlauf() async throws -> [SportVerlaufPunkt] {
        try await request("/api/sessions/sport-verlauf", method: "GET", body: nil, auth: true)
    }

    static func sportRekorde(period: String = "all") async throws -> SportRekordeAntwort {
        try await request("/api/sessions/sport-rekorde?period=\(period)", method: "GET", body: nil, auth: true)
    }

    static func sessionWellePumpen(_ id: Int) async throws -> WellePumpen? {
        try await request("/api/sessions/\(id)/welle-pumpen", method: "GET", body: nil, auth: true)
    }

    /// Surffoil (Welle, nur surf_wave, 28.11.2026): erkannte Wellen + Kurven fuer die Karte; nil = nichts erkannt.
    static func sessionWelleOzean(_ id: Int) async throws -> WelleOzean? {
        try await request("/api/sessions/\(id)/welle-ozean", method: "GET", body: nil, auth: true)
    }

    /// nil = nichts auszuwerten (keine SUP-Session oder kein Accel; der Server antwortet `null`).
    static func sessionPaddel(_ id: Int) async throws -> PaddelAntwort? {
        try await request("/api/sessions/\(id)/paddel", method: "GET", body: nil, auth: true)
    }

    static func sessionCarves(_ id: Int) async throws -> CarveData {
        try await request("/api/sessions/\(id)/carves", method: "GET", body: nil, auth: true)
    }

    // Echte Zeit je Track-Punkt (Session-ms). Leeres Array, wenn der Server keine GPS-Daten hat.
    static func sessionTrackTimes(_ id: Int) async throws -> [Int] {
        let r: TrackTimes = try await request("/api/sessions/\(id)/track-times", method: "GET",
                                              body: nil, auth: true)
        return r.t_ms
    }

    // Persönliche Home-Stats: Start-Erfolgsquote + Carve-Anzahl je Zeitfenster.
    static func startSuccess() async throws -> StartSuccess {
        try await request("/api/community/start-success", method: "GET", body: nil, auth: true)
    }
    static func carveStats() async throws -> CarveStats {
        try await request("/api/community/carve-stats", method: "GET", body: nil, auth: true)
    }
    static func manoeverVerlauf() async throws -> ManoeverVerlauf {
        try await request("/api/sessions/manoever-verlauf", method: "GET", body: nil, auth: true)
    }
    static func jahresbilanz() async throws -> Jahresbilanz {
        try await request("/api/sessions/jahresbilanz", method: "GET", body: nil, auth: true)
    }

    struct ShareLinkResp: Decodable { let token: String; let path: String }
    // Öffentlichen Teilen-Link erzeugen (idempotent) -> volle öffentliche URL (pumpfoil.org/s/<token>).
    static func createShareLink(_ id: Int) async throws -> String {
        let r: ShareLinkResp = try await request("/api/sessions/\(id)/share", method: "POST", body: nil, auth: true)
        return "https://pumpfoil.org" + r.path
    }
    // Alle eigenen Aufnahmen mit aktivem Teilen-Link (Profil -> „Geteilte Aufnahmen").
    struct GeteilterLink: Decodable, Identifiable {
        let id: Int
        let started_at: String?
        let tz: String?
        let place_name: String?
    }
    static func geteilteLinks() async throws -> [GeteilterLink] {
        try await request("/api/sessions/geteilte", method: "GET", body: nil, auth: true)
    }

    // „Sass das Handy am Brett?" — der Server entscheidet, ob gefragt wird.
    struct BoardHint: Decodable { let verdacht: Bool? }
    static func boardHint(_ id: Int) async throws -> Bool {
        let r: BoardHint = try await request("/api/sessions/\(id)/board-hint", method: "GET", body: nil, auth: true)
        return r.verdacht ?? false
    }

    // Lage des Bretts. `run` = ein Lauf, sonst die ganze Aufnahme; `jeLauf` liefert die Kennzahlen
    // je Lauf mit (ein Abruf fuer die ganze Tabelle); `hz` regelt nur die Aufloesung der Kurven.
    // `nurLaeufe` = NUR die Kennzahlen je Lauf, serverseitig gespeichert (lage_cache.py) — sofort
    // statt 5-14 s, fuer die Lauf-Tabellen (13.10.2026).
    static func boardAttitude(_ id: Int, run: Int? = nil, jeLauf: Bool = false, hz: Int? = nil,
                              yawWindowS: Double? = nil, nurLaeufe: Bool = false,
                              vonMs: Double? = nil, bisMs: Double? = nil) async throws -> BoardAttitude {
        var q: [String] = []
        if let run { q.append("run=\(run)") }
        if jeLauf { q.append("je_lauf=1") }
        if nurLaeufe { q.append("nur_laeufe=1") }
        if let hz { q.append("hz=\(hz)") }
        if let yawWindowS { q.append("yaw_window_s=\(yawWindowS)") }
        // Zeitfenster eines Startversuchs in Session-ms (statt eines Laufs)
        if let vonMs, let bisMs { q.append("from_ms=\(Int(vonMs))"); q.append("to_ms=\(Int(bisMs))") }
        let pfad = "/api/sessions/\(id)/attitude" + (q.isEmpty ? "" : "?" + q.joined(separator: "&"))
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    // Lage-Zahlen aus Aufnahmen mit dem Handy am Brett, je Lauflaenge (Startseite).
    static func boardAttitudeStats() async throws -> BoardAttitudeStats {
        try await request("/api/community/board-attitude", method: "GET", body: nil, auth: true)
    }

    // Hat man an DIESEM Spot selbst schon aufgenommen? (Knopf „Anderen Namen vorschlagen")
    struct SpotMine: Decodable { let mine: Bool? }
    static func spotMine(_ spotId: Int) async throws -> Bool {
        let r: SpotMine = try await request("/api/sessions/spot-mine?spot_id=\(spotId)", method: "GET", body: nil, auth: true)
        return r.mine ?? false
    }

    // KI-Zugang (MCP): Adresse + verbundene Programme; Schliessen widerruft deren Zugang.
    struct McpVerbindung: Decodable, Identifiable {
        let client_id: String
        let name: String
        let seit: String
        let zuletzt: String?
        var id: String { client_id }
    }
    struct McpStatus: Decodable { let url: String; let verbunden: [McpVerbindung] }
    static func mcpStatus() async throws -> McpStatus {
        try await request("/api/mcp/status", method: "GET", body: nil, auth: true)
    }
    static func mcpVerbindungSchliessen(_ clientId: String) async throws {
        let c = clientId.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? clientId
        try await sendVoid("/api/mcp/verbindungen/\(c)", method: "DELETE")
    }

    // Montage: "board" | "phone" | "" — nur bei Handy-Aufnahmen (Server prueft).
    static func setPlacement(_ id: Int, _ wert: String) async throws {
        try await sendVoid("/api/sessions/\(id)/meta", method: "PUT", body: ["placement": wert])
    }

    // „Ort verbergen" fuer EINE Aufnahme: "" = wie im Profil, "show", "hide".
    static func setOrtSichtbarkeit(_ id: Int, _ wert: String) async throws {
        try await sendVoid("/api/sessions/\(id)/meta", method: "PUT", body: ["ort_sichtbarkeit": wert])
    }

    static func revokeShareLink(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/sessions/\(id)/share", method: "DELETE", body: nil, auth: true)
    }

    static func sessionPhotos(_ id: Int) async throws -> [SessionPhoto] {
        try await request("/api/sessions/\(id)/photos", method: "GET", body: nil, auth: true)
    }

    static func deleteSessionPhoto(_ sessionId: Int, photoId: Int) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(sessionId)/photos/\(photoId)") else { throw ApiError.badURL }
        var req = URLRequest(url: url); req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    // Mehrere YouTube-Videos pro Session (wie Fotos).
    static func sessionVideos(_ id: Int) async throws -> [SessionVideo] {
        try await request("/api/sessions/\(id)/videos", method: "GET", body: nil, auth: true)
    }

    static func addSessionVideo(_ id: Int, youtubeUrl: String) async throws {
        let _: SessionVideo = try await request("/api/sessions/\(id)/videos", method: "POST",
                                                body: ["youtube_url": youtubeUrl], auth: true)
    }

    // Alle eigenen AUSSORTIERTEN Sessions löschen (Server erzwingt owner+other). -> Anzahl.
    static func deleteAllOtherSessions() async throws -> Int {
        struct Resp: Decodable { let deleted: Int }
        let r: Resp = try await request("/api/sessions/other/all", method: "DELETE", body: nil, auth: true)
        return r.deleted
    }

    static func deleteSessionVideo(_ sessionId: Int, videoId: Int) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(sessionId)/videos/\(videoId)") else { throw ApiError.badURL }
        var req = URLRequest(url: url); req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    // Foto-Upload (multipart/form-data, Feldname "file") an den Besitzer-Endpoint.
    static func uploadAvatar(data: Data, filename: String = "avatar.jpg", mime: String = "image/jpeg") async throws {
        guard let url = URL(string: baseURL + "/api/auth/me/avatar") else { throw ApiError.badURL }
        let boundary = "----pumpfoil\(Int(Date().timeIntervalSince1970 * 1000))"
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(mime)\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 60
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (respData, resp) = try await Lesekopie.hochladen(for: req, from: body)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, String(data: respData, encoding: .utf8) ?? "") }
    }

    /// Profilbild entfernen (DELETE, wiederholbar) -> Profil wie nach dem Hochladen, avatar_url = nil.
    static func deleteAvatar() async throws -> Profile {
        try await request("/api/auth/me/avatar", method: "DELETE", body: nil, auth: true)
    }

    /// Ergebnis eines Datei-Imports: entweder eine angelegte Session (`sessionId`) oder ein
    /// Grund, warum die Datei uebersprungen wurde (`skipped` + `detail` im Klartext vom Server).
    struct FitUpload: Decodable {
        let id: Int?
        let skipped: String?
        let detail: String?
        /// skipped == "exists_different" (nur mit `rueckfrage`): dieselbe Fahrt liegt schon da, mit anderer Datei.
        var existing_id: Int? = nil
    }

    /// Aufgezeichnete Aktivitaet importieren (FIT/TCX/GPX, auch als ZIP oder gepackt als `.gz` —
    /// der Server entpackt am Gzip-Kopf, die Bytes gehen unveraendert hoch) — derselbe Endpunkt,
    /// den die PWA benutzt. Uebersprungen ist KEIN Fehler (der Garmin-Gesamtexport enthaelt
    /// Aktivitaeten und Tagesaufzeichnungen gemischt), deshalb kommt das Ergebnis zurueck,
    /// statt zu werfen. `timeoutInterval` hoch: der Server parst UND wertet gleich aus.
    /// `rueckfrage`: bei derselben Fahrt mit ANDERER Datei nicht still ueberspringen, sondern `exists_different` +
    /// `existing_id` melden; `ersetzen`: diese Session loeschen und durch die Datei ersetzen (web uploadFit, 03.11.2026).
    static func uploadFit(data: Data, filename: String, rueckfrage: Bool = false, ersetzen: Int? = nil) async throws -> FitUpload {
        var q: [String] = []
        if rueckfrage { q.append("rueckfrage=1") }
        if let e = ersetzen { q.append("ersetzen=\(e)") }
        let pfad: String = "/api/sessions/upload-fit" + (q.isEmpty ? "" : "?" + q.joined(separator: "&"))
        guard let url = URL(string: baseURL + pfad) else { throw ApiError.badURL }
        let boundary = "----pumpfoil\(Int(Date().timeIntervalSince1970 * 1000))"
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: application/octet-stream\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 300
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (respData, resp) = try await Lesekopie.hochladen(for: req, from: body)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, String(data: respData, encoding: .utf8) ?? "") }
        return try JSONDecoder().decode(FitUpload.self, from: respData)
    }

    static func uploadSessionPhoto(_ id: Int, data: Data, filename: String = "photo.jpg", mime: String = "image/jpeg") async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(id)/photos") else { throw ApiError.badURL }
        let boundary = "----pumpfoil\(Int(Date().timeIntervalSince1970 * 1000))"
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(mime)\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 60
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (respData, resp) = try await Lesekopie.hochladen(for: req, from: body)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, String(data: respData, encoding: .utf8) ?? "") }
    }

    struct MintResponse: Decodable { let device_token: String; let user_id: Int }

    // Companion-Pairing: eingeloggte iPhone-App mintet ein Device-Token für die Uhr.
    static func mintDeviceToken(label: String = "Apple Watch") async throws -> String {
        let l = label.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? label
        let r: MintResponse = try await request("/api/devices/mint?label=\(l)", method: "POST", body: nil, auth: true)
        return r.device_token
    }

    // Garmin Reverse-Pairing: der auf der Uhr angezeigte Code wird hier eingelöst.
    /// `device_id`: zum Warten auf die Uhr (pairConfirmed); `already`: war schon verbunden.
    struct ClaimResponse: Decodable { let ok: Bool; let already: Bool?; let device_id: Int? }
    struct PairConfirmed: Decodable { let confirmed: Bool }
    /// `label` = die Marke, die der Nutzer im Assistenten gewaehlt hat. Stand hier bis 11.09.2026
    /// fest auf "Garmin" — dadurch trugen 20 Apple Watches, 5 Amazfit und eine Wear-Uhr den Namen
    /// "Garmin" in der Geraeteliste und unter jeder ihrer Aufnahmen im Feed. Der Server korrigiert
    /// das seit 12.09. anhand der vom Geraet gemeldeten Plattform (`naming.geraete_label`); hier
    /// steht die Wurzel, damit das Label von vornherein stimmt.
    /// Ein Anmelde-Anbieter aus `GET /api/auth/oauth/providers`.
    /// `note` = befristeter Hinweis ueber dem Knopf (Server: `OAUTH_<P>_NOTE`).
    struct OAuthProvider: Decodable, Identifiable {
        let id: String
        let label: String
        let note: String?
    }

    /// Anbieter, die der Server fuer den Browser-Login freigegeben hat. Ist einer ausgeblendet
    /// (`OAUTH_<P>_HIDDEN`), fehlt er hier — die Freischaltung braucht kein App-Release.
    /// Faellt der Aufruf aus, kommt eine leere Liste: dann fehlt nur ein Knopf.
    static func oauthProviders() async -> [OAuthProvider] {
        (try? await request("/api/auth/oauth/providers", method: "GET", body: nil, auth: false)) ?? []
    }

    @discardableResult
    static func pairClaim(code: String, label: String = "Garmin") async throws -> ClaimResponse {
        do {
            return try await request(
                "/api/devices/pair-claim", method: "POST",
                body: ["code": code.trimmingCharacters(in: .whitespaces).uppercased(), "label": label], auth: true)
        } catch ApiError.http(400, _) {
            // Code falsch oder abgelaufen: lesbar sagen statt roher Serverantwort (wie PWA account.claimBad).
            throw ClaimFehler(text: Loc.t("account.claimBad", Api.uiLang))
        }
    }

    /// Hat die Uhr das Token abgeholt? Erst dann gilt sie als verbunden (wie PWA PairWarten, 14.10.2026).
    static func pairConfirmed(_ deviceId: Int) async throws -> Bool {
        let r: PairConfirmed = try await request("/api/devices/pair-confirmed/\(deviceId)", method: "GET", body: nil, auth: true)
        return r.confirmed
    }

    struct ClaimFehler: LocalizedError {
        let text: String
        var errorDescription: String? { text }
    }

    /// Anzeigename zur im Assistenten gewaehlten Marke (gleiche Tabelle wie server-seitig).
    static func markeLabel(_ wahl: String?) -> String {
        switch wahl {
        case "apple": return "Apple Watch"
        case "wear": return "Wear OS"
        case "amazfit": return "Amazfit"
        default: return "Garmin"
        }
    }

    // Garmin Forward-Pairing: Code erzeugen -> in Garmin-Connect-App eintragen.
    struct PairingCodeResponse: Decodable { let code: String; let expires_at: String }
    static func generatePairingCode() async throws -> PairingCodeResponse {
        try await request("/api/devices/pairing-code", method: "POST", body: nil, auth: true)
    }

    /// Community-Sessions. `foilId` filtert auf GENAU EIN Foil — das braucht die
    /// Foil-Detailseite, und zwar ueber ALLE Fahrer, nicht nur die eigenen.
    static func communitySessions(limit: Int = 30, offset: Int = 0, accelOnly: Bool = true,
                                  foilId: Int? = nil, sport: String? = nil) async throws -> [CommunityItem] {
        var qs = "?limit=\(limit)&offset=\(offset)" + (accelOnly ? "" : "&accel_only=false")
        if let foilId { qs += "&foil_id=\(foilId)" }
        if let sport { qs += "&sport=" + queryWert(sport) }
        return try await request("/api/community/sessions\(qs)", method: "GET", body: nil, auth: true)
    }

    // `sport` nil = Endpunkt-Default ("pumpfoil"), sonst genau diese Sportart bzw. "all".
    static func spotSessions(_ spot: String, accelOnly: Bool = true, limit: Int = 50,
                             sport: String? = nil, offset: Int = 0) async throws -> [CommunityItem] {
        let s = spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot
        let sp = sport.map { "&sport=" + queryWert($0) } ?? ""
        return try await request("/api/community/spot-sessions?spot=\(s)&accel_only=\(accelOnly)&limit=\(limit)&offset=\(offset)\(sp)", method: "GET", body: nil, auth: true)
    }

    // Tages-Gruppierung (Community/Spot): ein Nutzer+Tag = eine Gruppe (server-seitig).
    // sport: "all" = alle Sportarten (die allgemeine Sessions-Liste „was ist neu"), sonst genau
    // eine. Der Endpunkt-Default ist "pumpfoil"; Rekorde/Bestenlisten bleiben dabei.
    static func communitySessionsGrouped(spot: String? = nil, limit: Int = 20, offset: Int = 0,
                                         accelOnly: Bool = true, sport: String = "pumpfoil", board: Bool = false,
                                         freunde: Bool = false, team: String? = nil, foilId: Int? = nil) async throws -> [CommunityGroup] {
        let sp = (spot?.isEmpty == false) ? "&spot=\(spot!.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot!)" : ""
        let b = board ? "&board=true" : ""
        // Sessions › Team (02.11.2026): „alle" oder Team-ID, der Server liefert die letzten 30 Tage der Mitglieder.
        let tm: String = (team.map { "&team=" + $0 } ?? "") + (foilId.map { "&foil_id=\($0)" } ?? "")   // + Filter-Knopf (18.11.2026)
        return try await request("/api/community/sessions-grouped?limit=\(limit)&offset=\(offset)&accel_only=\(accelOnly)&sport=\(queryWert(sport))\(sp)\(b)\(freunde ? "&friends=1" : "")\(tm)", method: "GET", body: nil, auth: true)
    }

    // `period` (today|10d|30d|365d|all) wirkt auf Rekorde UND Gesamtwerte — beides kommt aus
    // derselben Abfrage. `sport` nil = der Server nimmt die haeufigste Sportart und sagt in der
    // Antwort, welche es war (plus die Auswahlliste).
    // Trainingskurve. `sport` nil = der Server nimmt die haeufigste Sportart des Nutzers.
    static func hrProgress(sport: String? = nil, grid: Bool = false) async throws -> HrProgress {
        var teile: [String] = []
        if let s = sport, !s.isEmpty {
            let enc: String = queryWert(s)
            teile.append("sport=\(enc)")
        }
        if grid { teile.append("grid=1") }
        let pfad = "/api/sessions/hr-progress" + (teile.isEmpty ? "" : "?" + teile.joined(separator: "&"))
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    static func stats(accelOnly: Bool = true, period: String = "all",
                      sport: String? = nil) async throws -> OverallStats {
        var pfad = "/api/sessions/stats?accel_only=\(accelOnly)&period=\(period)"
        if let s = sport, !s.isEmpty {
            let enc: String = queryWert(s)
            pfad += "&sport=\(enc)"
        }
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    // --- Community-Social-Feed ------------------------------------------------------------

    /// Der gemeinsame Feed aller freigegebenen Kanaele, seitenweise.
    static func socialFeed(limit: Int = 24, offset: Int = 0) async throws -> [SocialItem] {
        try await request("/api/social/feed?limit=\(limit)&offset=\(offset)", method: "GET", body: nil, auth: true)
    }

    /// Video als themenfremd melden. Der Zaehler geht hoch, sichtbar bleibt es — die
    /// Entscheidung trifft der Admin (bewusst kein Auto-Ausblenden ab N Meldungen).
    static func socialReport(_ itemId: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/social/item/\(itemId)/report", method: "POST", body: nil, auth: true)
    }

    static func socialMine() async throws -> SocialChannelState {
        try await request("/api/social/mine", method: "GET", body: nil, auth: true)
    }

    /// Kanal eintragen oder aendern. Landet IMMER erst als `pending_url` — ein schon
    /// freigegebener Kanal bleibt live, bis die Aenderung genehmigt ist.
    static func socialSetChannel(_ url: String) async throws -> SocialChannelState {
        try await request("/api/social/mine", method: "PUT", body: ["url": url], auth: true)
    }

    static func socialRemoveChannel() async throws -> SocialChannelState {
        try await request("/api/social/mine", method: "DELETE", body: nil, auth: true)
    }

    /// Dieselben Kennzahlen je Foil (Startseite, Block unter den Kacheln).
    static func statsByFoil(accelOnly: Bool = true, period: String = "all",
                            sport: String? = nil) async throws -> [FoilStatsGroup] {
        var pfad = "/api/sessions/stats-by-foil?accel_only=\(accelOnly)&period=\(period)"
        if let s = sport, !s.isEmpty {
            let enc: String = queryWert(s)
            pfad += "&sport=\(enc)"
        }
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    // Hat der Nutzer mind. einen Lauf mit Beschleunigungsdaten? -> Default des
    // „nur Accel | alle"-Umschalters (siehe AccelDefault.swift / web useAccelDefault.ts).
    struct HasAccelResponse: Decodable { let has_accel: Bool }
    static func hasAccel() async throws -> Bool {
        let r: HasAccelResponse = try await request("/api/sessions/has-accel", method: "GET", body: nil, auth: true)
        return r.has_accel
    }

    static func spots(accelOnly: Bool = true, freunde: Bool = false) async throws -> SpotsList {
        try await request("/api/community/spots?accel_only=\(accelOnly)\(freunde ? "&friends=1" : "")", method: "GET", body: nil, auth: true)
    }

    /// Community-Rekorde. Mit `spot` nur die dieses Spots — dann kommen ALLE Zeitfenster in
    /// einem Aufruf, was der Ruckfall „10 Tage, sonst 30, sonst ein Jahr, sonst alles" braucht
    /// (`/community/spot-records` liefert immer nur EIN Fenster).
    /// `sport`: nil = Endpunkt-Default (pumpfoil), wie bisher. Die Spot-Rekorde fragen seit dem
    /// 29.09.2026 je Sportart einzeln (PWA a9725cb9), s. SpotRecordsView.
    static func communityRecords(accelOnly: Bool = true, foilBand: String = "all",
                                 spot: String? = nil, sport: String? = nil, freunde: Bool = false,
                                 region: String = "all") async throws -> [String: PeriodRecords] {
        var pfad = "/api/community/records?accel_only=\(accelOnly)&foil_band=\(foilBand)\(freunde ? "&friends=1" : "")"
        pfad += regionParam(region)
        if let sport, !sport.isEmpty { pfad += "&sport=" + queryWert(sport) }
        if let spot, !spot.isEmpty {
            let s = spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot
            pfad += "&spot=\(s)"
        }
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    /// Die Foil-Baender fuer die Auswahl „vergleichbare Foils" — mit Session- und Fahrerzahl.
    static func foilBands(accelOnly: Bool = true, freunde: Bool = false) async throws -> [FoilBand] {
        try await request("/api/community/foil-bands?accel_only=\(accelOnly)\(freunde ? "&friends=1" : "")", method: "GET", body: nil, auth: true)
    }

    static func updateLanguage(_ lang: String) async throws -> Profile {
        try await request("/api/auth/me", method: "PUT", body: ["language": lang], auth: true)
    }

    static func updateFoilSensitivity(_ v: String) async throws -> Profile {
        try await request("/api/auth/me", method: "PUT", body: ["foil_sensitivity": v], auth: true)
    }

    // Anzeige-Einheit der Pump-Kadenz (hz|ppm) — reine Darstellung, nichts wird neu analysiert.
    static func updatePumpUnit(_ v: String) async throws -> Profile {
        try await request("/api/auth/me", method: "PUT", body: ["pump_unit": v], auth: true)
    }

    // Ergebnis der Declared Age Range API ans Profil melden (sperrt Social für unter 13).
    static func setAgeRange(socialAllowed: Bool, ageBracket: String) async throws -> Profile {
        try await request("/api/auth/me/age-range", method: "PUT",
                          body: ["social_allowed": socialAllowed, "age_bracket": ageBracket], auth: true)
    }

    static func reanalysisProgress() async throws -> ReanalysisProgress {
        try await request("/api/auth/me/reanalysis", method: "GET", body: nil, auth: true)
    }

    /// `spot`: Bestenlisten nur an diesem Spot (Spot-Seite, Server seit 02.11.2026).
    static func leaders(period: String = "all", accelOnly: Bool = true, foilBand: String = "all", freunde: Bool = false,
                        sport: String = "pumpfoil", spot: String? = nil, region: String = "all") async throws -> Leaders {
        var pfad: String = "/api/community/leaders?period=\(period)&accel_only=\(accelOnly)&foil_band=\(foilBand)&sport=\(queryWert(sport))"
        if freunde { pfad += "&friends=1" }
        pfad += regionParam(region)
        if let s = spot, !s.isEmpty {
            // Spotnamen koennen „&" oder „+" enthalten — die duerfen im Wert nicht roh stehen.
            var erlaubt: CharacterSet = .urlQueryAllowed
            erlaubt.remove(charactersIn: "&+=?#")
            pfad += "&spot=" + (s.addingPercentEncoding(withAllowedCharacters: erlaubt) ?? s)
        }
        return try await request(pfad, method: "GET", body: nil, auth: true)
    }

    /// Region nach Nationalitaet (05.11.2026, server app/regionen.py): "all" | "k:eu" … | "PL". Leer bei "all".
    static func regionParam(_ region: String) -> String {
        guard region != "all", !region.isEmpty else { return "" }
        var erlaubt: CharacterSet = .urlQueryAllowed
        erlaubt.remove(charactersIn: "&+=?#:")
        return "&region=" + (region.addingPercentEncoding(withAllowedCharacters: erlaubt) ?? region)
    }

    struct RegionWahl: Decodable { let key: String; let fahrer: Int; let teams: Int }
    struct Regionen: Decodable { let regionen: [RegionWahl]; let ich: String? }
    /// Waehlbare Regionen der Rangliste (Server rechnet immer ueber Allzeit) und die eigene Nationalitaet.
    static func communityRegionen(sport: String) async throws -> Regionen {
        let s: String = queryWert(sport)
        return try await request("/api/community/regionen?period=all&sport=\(s)", method: "GET", body: nil, auth: true)
    }

    static func latestPhotos(limit: Int = 8, freunde: Bool = false) async throws -> [MediaItem] {
        try await request("/api/community/latest-photos?limit=\(limit)\(freunde ? "&friends=1" : "")", method: "GET", body: nil, auth: true)
    }

    static func topLiked(period: String = "all", limit: Int = 5, freunde: Bool = false) async throws -> [CommunityItem] {
        try await request("/api/community/top-liked?period=\(period)&limit=\(limit)\(freunde ? "&friends=1" : "")", method: "GET", body: nil, auth: true)
    }

    /// Meist kommentiert (PWA api.topCommented): Zeitraum gilt fuer die Kommentare, nicht fuers Fahrtdatum.
    static func topCommented(period: String = "all", limit: Int = 5, freunde: Bool = false) async throws -> [CommunityItem] {
        try await request("/api/community/top-commented?period=\(period)&limit=\(limit)\(freunde ? "&friends=1" : "")", method: "GET", body: nil, auth: true)
    }

    static func spotRecords(_ spot: String, period: String = "all", accelOnly: Bool = true, freunde: Bool = false) async throws -> PeriodRecords {
        let s = spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot
        return try await request("/api/community/spot-records?spot=\(s)&period=\(period)&accel_only=\(accelOnly)\(freunde ? "&friends=1" : "")", method: "GET", body: nil, auth: true)
    }

    static func spotWeather(_ spot: String) async throws -> SpotWeather {
        let s = spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot
        return try await request("/api/community/spot/weather?spot=\(s)", method: "GET", body: nil, auth: true)
    }

    static func deleteSession(_ id: Int) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(id)") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
    }

    // Sportart-Klassifikation (docs/sport-classification.md). flagNotPumpfoil = FREMDE Session
    // melden (Server lehnt eigene mit 400 ab); setClassification = Besitzer/Admin ordnet zu (409,
    // wenn der Besitzer nach einer Meldung zurueck auf pumpfoil/ok will); appeal = Widerspruch.
    /// Daumen-hoch auf eine Chat-Nachricht umschalten -> neuer Zustand + Anzahl.
    /// ACHTUNG: das vorhandene toggleLike() sind SESSION-Likes, nicht Chat.
    static func chatLike(_ messageId: Int) async throws -> ChatLikeResult {
        try await request("/api/chat/\(messageId)/like", method: "POST", body: nil, auth: true)
    }

    // --- Setup-Kataloge und Session-Overrides (docs/sport-classification.md ist hier nicht gemeint;
    // Vertrag: settings.py:66-80 fuer die Standards, sessions.py:1420ff fuer die Overrides) ---
    static func stabs() async throws -> [StabBrief] {
        try await request("/api/stabs", method: "GET", body: nil, auth: true)
    }

    static func stabBrands() async throws -> [String] {
        try await request("/api/stabs/brands", method: "GET", body: nil, auth: true)
    }

    static func stabCreate(brand: String, model: String, size: String) async throws -> StabBrief {
        try await request("/api/stabs", method: "POST", body: ["brand": brand, "model": model, "size": size], auth: true)
    }

    static func stabDelete(_ id: Int) async throws {
        try await sendVoid("/api/stabs/\(id)", method: "DELETE")
    }

    static func boards() async throws -> [BoardBrief] {
        try await request("/api/boards", method: "GET", body: nil, auth: true)
    }

    static func boardCreate(name: String, volumeL: Double?, lengthCm: Double?) async throws -> BoardBrief {
        let body: [String: Any] = [
            "name": name,
            "volume_l": volumeL.map { $0 as Any } ?? NSNull(),
            "length_cm": lengthCm.map { $0 as Any } ?? NSNull(),
        ]
        return try await request("/api/boards", method: "POST", body: body, auth: true)
    }

    /// Board nachtraeglich bearbeiten (Nutzer-Feedback 16.10.2026: zwei gleich benannte Boards).
    static func boardUpdate(_ id: Int, name: String, volumeL: Double?, lengthCm: Double?) async throws -> BoardBrief {
        let body: [String: Any] = [
            "name": name,
            "volume_l": volumeL.map { $0 as Any } ?? NSNull(),
            "length_cm": lengthCm.map { $0 as Any } ?? NSNull(),
        ]
        return try await request("/api/boards/\(id)", method: "PUT", body: body, auth: true)
    }

    static func boardDelete(_ id: Int) async throws {
        try await sendVoid("/api/boards/\(id)", method: "DELETE")
    }

    // Wing, Kite & mehr (28.11.2026, server/app/api/ausruestung.py): eigene Liste, kein Katalog. `groesse` nur bei Typen
    // mit Einheit, der Server verwirft sie sonst.
    static func ausruestung() async throws -> AusruestungAntwort {
        try await request("/api/ausruestung", method: "GET", body: nil, auth: true)
    }

    private static func ausruestungBody(typ: String, name: String, groesse: Double?) -> [String: Any] {
        ["typ": typ, "name": name, "groesse": groesse.map { $0 as Any } ?? NSNull()]
    }

    static func ausruestungAnlegen(typ: String, name: String, groesse: Double?) async throws -> AusruestungEintrag {
        try await request("/api/ausruestung", method: "POST", body: ausruestungBody(typ: typ, name: name, groesse: groesse), auth: true)
    }

    static func ausruestungAendern(_ id: Int, typ: String, name: String, groesse: Double?) async throws -> AusruestungEintrag {
        try await request("/api/ausruestung/\(id)", method: "PUT", body: ausruestungBody(typ: typ, name: name, groesse: groesse), auth: true)
    }

    static func ausruestungLoeschen(_ id: Int) async throws {
        try await sendVoid("/api/ausruestung/\(id)", method: "DELETE")
    }

    /// Eigene Uhr-Layouts (nur lesen; gestaltet wird in der PWA).
    static func watchLayouts() async throws -> [WatchLayoutBrief] {
        try await request("/api/layouts", method: "GET", body: nil, auth: true)
    }

    // Community-Galerie: veroeffentlichte Layouts anderer (+ eigene). Der Server sortiert nach
    // TATSAECHLICHER Nutzung (sort=used, Standard) — wie in der PWA, die auch keine Auswahl hat.
    static func communityLayouts() async throws -> [WatchLayoutBrief] {
        try await request("/api/layouts/community?limit=60", method: "GET", body: nil, auth: true)
    }

    // Fremdes Layout in die eigenen kopieren. Ausdruecklich OHNE Groessen-/Form-Schranke:
    // die Koordinaten sind relativ, jedes Layout passt auf jede Uhr.
    static func copyLayout(_ id: Int) async throws -> WatchLayoutBrief {
        try await request("/api/layouts/\(id)/copy", method: "POST", body: nil, auth: true)
    }

    /// Setup-Teil je Session setzen. WICHTIG: der Server unterscheidet "Feld nicht geschickt" von
    /// "null geschickt" (model_fields_set) -- ein Override laesst sich nur mit explizit
    /// mitgesendetem null loeschen. Deshalb die set*-Flags statt bloss optionaler Werte.
    static func setSessionSetup(
        _ id: Int,
        stabId: Int? = nil, setStab: Bool = false,
        mastLenCm: Int? = nil, setMast: Bool = false,
        shimDeg: Double? = nil, setShim: Bool = false,
        boardId: Int? = nil, setBoard: Bool = false
    ) async throws {
        var body: [String: Any] = [:]
        if setStab { body["stab_id"] = stabId.map { $0 as Any } ?? NSNull() }
        if setMast { body["mast_len_cm"] = mastLenCm.map { $0 as Any } ?? NSNull() }
        if setShim { body["shim_deg"] = shimDeg.map { $0 as Any } ?? NSNull() }
        if setBoard { body["board_id"] = boardId.map { $0 as Any } ?? NSNull() }
        try await sendVoid("/api/sessions/\(id)/meta", method: "PUT", body: body)
    }

    /// Mehrere Felder einer Session auf einmal setzen (Setup-Popup, 07.10.2026). `body` enthaelt
    /// nur, was sich geaendert hat; NSNull heisst „zurueck auf den Standard des Profils".
    static func setSessionMeta(_ id: Int, _ body: [String: Any]) async throws {
        guard !body.isEmpty else { return }
        try await sendVoid("/api/sessions/\(id)/meta", method: "PUT", body: body)
    }

    static func flagNotPumpfoil(_ id: Int, note: String? = nil) async throws {
        var body: [String: Any] = [:]
        if let n = note, !n.isEmpty { body["note"] = n }
        try await sendVoid("/api/sessions/\(id)/not-pumpfoil", method: "POST", body: body)
    }

    static func windHinweisWeg(_ id: Int) async throws {
        let _: [String: Bool] = try await request("/api/sessions/\(id)/wind-hinweis-weg", method: "POST", body: nil, auth: true)
    }
    static func setClassification(_ id: Int, sport: String? = nil, dataQuality: String? = nil) async throws {
        var body: [String: Any] = [:]
        if let s = sport { body["sport"] = s }
        if let q = dataQuality { body["data_quality"] = q }
        try await sendVoid("/api/sessions/\(id)/classification", method: "PUT", body: body)
    }

    static func appealClassification(_ id: Int, text: String) async throws {
        try await sendVoid("/api/sessions/\(id)/appeal", method: "POST", body: ["text": text])
    }

    // GET .../social — die App braucht nur noch die gesperrten Medien (das Melden der Session entfiel am 24.12.2026).
    struct SessionSozial: Decodable {
        let blocked_media: Int?    // gesperrte Fotos + Videos (12.11.2026)
    }

    // Medium melden (12.11.2026, Web Home.tsx): das Foto/Video, nicht die Session. Ab 3 Meldungen gesperrt.
    struct MedienMeldung: Decodable { let hidden: Bool? }
    static func reportMedia(art: String, id: Int) async throws -> Bool {
        let r: MedienMeldung = try await request("/api/community/media/\(art)/\(id)/report", method: "POST", body: nil, auth: true)
        return r.hidden ?? false
    }

    static func sessionSozial(_ id: Int) async throws -> SessionSozial {
        try await request("/api/community/sessions/\(id)/social", method: "GET", body: nil, auth: true)
    }

    // --- Spot-Beschreibungen ---
    static func spotNotes(_ spotId: Int) async throws -> SpotNotesOut {
        try await request("/api/community/spot/\(spotId)/notes", method: "GET", body: nil, auth: true)
    }

    static func saveSpotNote(_ spotId: Int, text: String) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/community/spot/\(spotId)/note", method: "PUT",
                                      body: ["text": text], auth: true)
    }

    static func deleteSpotNote(_ spotId: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/community/spot/\(spotId)/note", method: "DELETE",
                                      body: nil, auth: true)
    }

    @discardableResult
    static func likeSpotNote(_ noteId: Int) async throws -> SpotNoteLike {
        try await request("/api/community/spot/notes/\(noteId)/like", method: "POST", body: nil, auth: true)
    }

    static func reportSpotNote(_ noteId: Int) async throws {
        struct Rep: Decodable { let reported: Bool?; let hidden: Bool? }
        let _: Rep = try await request("/api/community/spot/notes/\(noteId)/report", method: "POST",
                                       body: nil, auth: true)
    }

    // Eigene Session-Fotos DIESES Spots — Auswahlliste fuer „aus meinen Session-Fotos".
    // Der Systemwaehler zeigt tausende Bilder, hier stehen genau die zum Spot gehoerenden.
    static func mySpotSessionPhotos(_ spotId: Int) async throws -> [MySessionPhoto] {
        try await request("/api/community/spot/\(spotId)/my-session-photos", method: "GET",
                          body: nil, auth: true)
    }

    // Uebernahme: der Server KOPIERT die Datei (ein Verweis wuerde beim Loeschen des
    // Session-Fotos das Spot-Bild mitreissen).
    static func adoptSpotNotePhoto(_ spotId: Int, photoId: Int) async throws {
        struct Foto: Decodable { let id: Int? }
        let _: Foto = try await request(
            "/api/community/spot/\(spotId)/note/photos/from-session?photo_id=\(photoId)",
            method: "POST", body: nil, auth: true)
    }

    /// Reihenfolge der eigenen Spot-Fotos (web sortSpotNotePhotos): alle IDs in der neuen Folge.
    static func sortSpotNotePhotos(_ spotId: Int, ids: [Int]) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/community/spot/\(spotId)/note/photos/order", method: "PUT",
                                      body: ["photo_ids": ids], auth: true)
    }

    static func deleteSpotNotePhoto(_ spotId: Int, photoId: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/community/spot/\(spotId)/note/photos/\(photoId)",
                                      method: "DELETE", body: nil, auth: true)
    }

    // Foto zur eigenen Spot-Beschreibung — gleiche multipart-Form wie uploadSessionPhoto.
    static func uploadSpotNotePhoto(_ spotId: Int, data: Data, filename: String = "photo.jpg",
                                    mime: String = "image/jpeg") async throws {
        guard let url = URL(string: baseURL + "/api/community/spot/\(spotId)/note/photos") else { throw ApiError.badURL }
        let boundary = "----pumpfoil\(Int(Date().timeIntervalSince1970 * 1000))"
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(mime)\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 60
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (respData, resp) = try await Lesekopie.hochladen(for: req, from: body)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, String(data: respData, encoding: .utf8) ?? "") }
    }

    static func labels(_ id: Int) async throws -> [SessionLabel] {
        try await request("/api/sessions/\(id)/labels", method: "GET", body: nil, auth: true)
    }

    static func addLabel(_ id: Int, startMs: Int, endMs: Int, label: String) async throws {
        let _: SessionLabel = try await request("/api/sessions/\(id)/labels", method: "POST",
            body: ["t_start_ms": startMs, "t_end_ms": endMs, "label": label], auth: true)
    }

    static func deleteLabel(_ id: Int, labelId: Int) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(id)/labels/\(labelId)") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    static func setTrim(_ id: Int, startMs: Int?, endMs: Int?) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(id)/trim") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "PUT"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let body: [String: Any] = ["trim_start_ms": startMs ?? NSNull(), "trim_end_ms": endMs ?? NSNull()]
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    // Einen Lauf aus der Auswertung nehmen. runIndex = Position in der Lauf-Tabelle, die DIESER
    // Nutzer sieht (der Server rechnet sie in ein Zeitfenster um). Antwort = frische Session mit
    // neuer Analyse; Rohdaten bleiben, umkehrbar.
    static func excludeRun(_ id: Int, runIndex: Int) async throws -> SessionDetail {
        try await request("/api/sessions/\(id)/runs/exclude", method: "POST",
                          body: ["run_index": runIndex], auth: true)
    }

    // Freies Zeitfenster aussortieren (ms ab Session-Start, gleiche Basis wie trim_*) — für
    // Störteile mitten in der Aufnahme, die der Zuschnitt nicht wegschneiden kann.
    static func excludeRange(_ id: Int, startMs: Int, endMs: Int) async throws -> SessionDetail {
        try await request("/api/sessions/\(id)/runs/exclude", method: "POST",
                          body: ["start_ms": startMs, "end_ms": endMs], auth: true)
    }

    // Aussortiertes Fenster wieder aufnehmen. rangeIndex = Position in excluded_ranges.
    static func includeRange(_ id: Int, rangeIndex: Int) async throws -> SessionDetail {
        try await request("/api/sessions/\(id)/runs/include", method: "POST",
                          body: ["range_index": rangeIndex], auth: true)
    }

    // Fremdkraft-Lauf (Erkennung v2) zurückholen bzw. wieder abtrennen. Zeiten in Session-ms,
    // genau wie sie in analysis.metrics["fremdkraft_laeufe"] stehen. Antwort = frische Session
    // mit neuer Analyse (wie exclude/include) — direkt übernehmen, kein zweiter Fetch.
    static func keepPoweredRun(_ id: Int, startMs: Int, endMs: Int, keep: Bool) async throws -> SessionDetail {
        try await request("/api/sessions/\(id)/powered-runs/keep", method: "POST",
                          body: ["start_ms": startMs, "end_ms": endMs, "keep": keep], auth: true)
    }

    // foilId nil -> Standard-Foil (foil_id: null), sonst konkretes Foil.
    static func setSessionFoil(_ id: Int, foilId: Int?) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(id)/meta") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "PUT"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let foilValue: Any = foilId.map { $0 as Any } ?? NSNull()   // nil -> JSON null (Standard-Foil)
        req.httpBody = try JSONSerialization.data(withJSONObject: ["foil_id": foilValue])
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    static func setCaption(_ id: Int, caption: String) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(id)/meta") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "PUT"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: ["caption": caption])
        let (_, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
    }

    static func history() async throws -> [HistoryPoint] {
        try await request("/api/sessions/history", method: "GET", body: nil, auth: true)
    }

    static func mySpots() async throws -> [SpotCount] {
        try await request("/api/sessions/my-spots", method: "GET", body: nil, auth: true)
    }

    static func spotTracks(_ spot: String) async throws -> [SpotTrack] {
        let s = spot.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? spot
        return try await request("/api/sessions/spot-tracks?spot=\(s)", method: "GET", body: nil, auth: true)
    }

    // accelOnly=false wie die PWA — sonst fehlen GPS-only-Spots (z. B. Frankreich).
    // `sport` (Default "all" = Serverdefault): die Zahl je Spot zaehlt dann nur diese Sportart.
    static func spotMap(accelOnly: Bool = false, sport: String = "all") async throws -> [SpotMapItem] {
        let sp: String = queryWert(sport)
        return try await request("/api/community/spot-map?accel_only=\(accelOnly)&sport=\(sp)", method: "GET", body: nil, auth: true)
    }

    /// Heatmap (app/heatmap.py): Zellen im Ausschnitt, fuer alle gleich. `art` foil = auf dem Foil,
    /// start = Startpunkte; `sport` all oder eine Sportart (seit 16.10. alle Sportarten mit Laeufen).
    static func heatmap(period: String, z: Int, w: Double, s: Double, e: Double, n: Double,
                        art: String = "foil", sport: String = "all") async throws -> HeatAntwort {
        let sp: String = queryWert(sport)
        return try await request("/api/community/heatmap?period=\(period)&z=\(z)&w=\(w)&s=\(s)&e=\(e)&n=\(n)&art=\(art)&sport=\(sp)",
                                 method: "GET", body: nil, auth: true)
    }

    // --- Routen planen (PWA SpotHeatmap.tsx, 16.10.2026) ------------------------------------------
    /// Verlaessliche Startplaetze eines Spots; mit `umkreisKm` > 0 auch die der Spots im Umkreis.
    static func spotStartpositionen(_ spotId: Int, minStarts: Int, minFahrer: Int, sport: String, umkreisKm: Int) async throws -> [Startposition] {
        struct A: Decodable { let positionen: [Startposition] }
        let sp: String = queryWert(sport)
        let a: A = try await request("/api/community/spot/\(spotId)/startpositionen?min_starts=\(minStarts)&min_fahrer=\(minFahrer)&sport=\(sp)&umkreis_km=\(umkreisKm)",
                                     method: "GET", body: nil, auth: true)
        return a.positionen
    }

    /// Wo man selbst an diesem Spot schon gestartet ist (nur eigene Sessions) — gruen in der Planung.
    static func spotMeineStarts(_ spotId: Int, sport: String) async throws -> [[Double]] {
        struct A: Decodable { let starts: [[Double]] }
        let sp: String = queryWert(sport)
        let a: A = try await request("/api/community/spot/\(spotId)/meine_starts?sport=\(sp)", method: "GET", body: nil, auth: true)
        return a.starts
    }

    /// Gemerkte Routen eines Spots — oeffentlich, nur Datum; `eigeneId` nur bei den eigenen.
    static func spotRouten(_ spotId: Int) async throws -> [GemerkteRoute] {
        try await request("/api/community/spot/\(spotId)/routen", method: "GET", body: nil, auth: true)
    }

    /// Alle gemerkten Routen aller Spots (Community), mit Spotname.
    static func alleRouten() async throws -> [GemerkteRoute] {
        try await request("/api/community/routen", method: "GET", body: nil, auth: true)
    }

    /// Route merken; wirft ApiError.http(409, …), wenn an diesem Spot schon 20 gemerkt sind.
    static func spotRouteMerken(_ spotId: Int, punkte: [[Double]], einstellungen: [String: Any]) async throws {
        struct A: Decodable { let id: Int? }
        let _: A = try await request("/api/community/spot/\(spotId)/routen", method: "POST",
                                     body: ["punkte": punkte, "einstellungen": einstellungen], auth: true)
    }

    static func spotRouteVergessen(_ spotId: Int, id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/community/spot/\(spotId)/routen/\(id)", method: "DELETE", body: nil, auth: true)
    }

    /// Naturschutz-/FFH-Gebiete und Bade-/Fahrverbote im Ausschnitt (Server holt sie aus OSM).
    static func schutzgebiete(w: Double, s: Double, e: Double, n: Double) async throws -> SchutzAntwort {
        try await request("/api/community/schutzgebiete?w=\(w)&s=\(s)&e=\(e)&n=\(n)", method: "GET", body: nil, auth: true)
    }

    // Gruene Spots „gerade aktiv" (PWA spotActive, 14.10.2026; Regeln: server devices.aktive_spots).
    // `spots` = darf selbst gruen werden, `area` = kleiner Spot in einer aktiven Kachel: faerbt nur
    // ein BUENDEL, nie den Spot allein.
    // `friends` (15.10.2026): Freunde, die gerade pumpen, mit Spot — deren Spots werden auch unter
    // der Schwelle gruen. Der Server liefert sie nur an bestaetigte Freunde.
    struct SpotActive: Decodable {
        var spots: [Int] = []; var area: [Int] = []; var friends: [FreundKurz]? = nil
        /// Spots, die EINZELN gruen werden: die der Regel plus die, an denen ein Freund pumpt.
        var einzeln: Set<Int> { Set(spots).union((friends ?? []).compactMap { $0.spot_id }) }
    }
    static func spotActive() async throws -> SpotActive {
        try await request("/api/community/spot-active", method: "GET", body: nil, auth: true)
    }

    // Spot-Vergleich (wie SpotCompare.tsx): accelOnly=false wie bei der Spot-Karte, sonst fallen
    // GPS-only-Spots aus dem Vergleich heraus.
    private struct SpotCompareAntwort: Codable { let spots: [SpotAgg] }
    static func spotCompare(period: String = "10d", accelOnly: Bool = false) async throws -> [SpotAgg] {
        let r: SpotCompareAntwort = try await request(
            "/api/community/spot-compare?period=\(period)&accel_only=\(accelOnly)", method: "GET", body: nil, auth: true)
        return r.spots
    }

    static func chatRooms() async throws -> [ChatRoom] {
        try await request("/api/chat/rooms", method: "GET", body: nil, auth: true)
    }

    static func chatLatest(scope: String, limit: Int = 30) async throws -> [ChatMsg] {
        let s = scope.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? scope
        return try await request("/api/chat?scope=\(s)&limit=\(limit)", method: "GET", body: nil, auth: true)
    }

    /// `photoIds`: vorher hochgeladene Bilder (`uploadChatPhoto`); die Nachricht darf auch NUR
    /// aus Bildern bestehen (Server chat.py, 30.09.2026).
    static func chatPost(scope: String, text: String, photoIds: [Int] = [], replyTo: Int? = nil) async throws -> ChatMsg {
        let s = scope.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? scope
        var body: [String: Any] = ["text": text, "photo_ids": photoIds]
        if let replyTo { body["reply_to"] = replyTo }
        return try await request("/api/chat?scope=\(s)", method: "POST", body: body, auth: true)
    }

    /// Ein Bild fuer eine Chat-Nachricht hochladen — VOR dem Senden, damit die Vorschau im
    /// Eingabefeld steht (PWA api.uploadChatPhoto). Vorerst nur Admins, der Server antwortet
    /// sonst 403. Gleiche multipart-Form wie uploadSessionPhoto.
    static func uploadChatPhoto(data: Data, filename: String = "photo.jpg", mime: String = "image/jpeg") async throws -> ChatPhoto {
        guard let url = URL(string: baseURL + "/api/chat/photos") else { throw ApiError.badURL }
        let boundary = "----pumpfoil\(Int(Date().timeIntervalSince1970 * 1000))"
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(mime)\r\n\r\n".data(using: .utf8)!)
        body.append(data)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 60
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (respData, resp) = try await Lesekopie.hochladen(for: req, from: body)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, String(data: respData, encoding: .utf8) ?? "") }
        return try JSONDecoder().decode(ChatPhoto.self, from: respData)
    }

    // Alle Nachrichten von `fromId` bis vor `before`, aufsteigend (max. 500) — fuer den Sprung zu einem
    // zitierten Original, das noch nicht geladen ist (Server seit 13.10.2026).
    static func chatRange(scope: String, fromId: Int, before: Int) async throws -> [ChatMsg] {
        let s = scope.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? scope
        return try await request("/api/chat?scope=\(s)&from_id=\(fromId)&before=\(before)", method: "GET", body: nil, auth: true)
    }

    // Neue Nachrichten seit `after` (Live-Polling).
    static func chatSince(scope: String, after: Int) async throws -> [ChatMsg] {
        let s = scope.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? scope
        return try await request("/api/chat?scope=\(s)&after=\(after)", method: "GET", body: nil, auth: true)
    }

    // `weiter_an`: 1:1 mit dem Bot-Account (Jan, 01.10.2026) -> der Mensch, an den Antworten gehen
    // sollen; dann statt Eingabefeld „Antworten bitte direkt an {name}". Aeltere Server: fehlt.
    // `gelesen_bis`: nur im 1:1 — bis zu welcher Nachricht das GEGENUEBER gelesen hat (✓✓,
    // Server seit 01.10.2026); in Spot-/Community-Raeumen nil.
    struct ChatState: Decodable {
        let push: Bool; let left: Bool?; let last_read_id: Int?; let weiter_an: DmOther?
        let gelesen_bis: Int?
    }
    static func chatRoomState(scope: String) async throws -> ChatState {
        let s = scope.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? scope
        return try await request("/api/chat/state?scope=\(s)", method: "GET", body: nil, auth: true)
    }
    @discardableResult static func chatSubscribe(scope: String, on: Bool) async throws -> Bool {
        struct R: Decodable { let push: Bool? }
        let r: R = try await request("/api/chat/subscribe", method: "POST", body: ["scope": scope, "on": on], auth: true)
        return r.push ?? on
    }
    static func chatLeave(scope: String) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let s = scope.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? scope
        let _: Ok = try await request("/api/chat/leave?scope=\(s)", method: "POST", body: nil, auth: true)
    }
    static func chatReport(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/chat/\(id)/report", method: "POST", body: nil, auth: true)
    }
    static func chatHide(_ id: Int, hidden: Bool) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/chat/\(id)/hide", method: "POST", body: ["hidden": hidden], auth: true)
    }
    static func chatSetReadonly(userId: Int, readonly: Bool) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/chat/moderation/readonly", method: "POST", body: ["user_id": userId, "readonly": readonly], auth: true)
    }
    static func chatMarkRead(scope: String, upTo: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/chat/read", method: "POST", body: ["scope": scope, "up_to": upTo], auth: true)
    }

    // --- 1:1-Direktnachrichten + Blockieren ---
    /// Welche dieser Nutzer sind gerade online? (gruener Punkt am Profilbild, OnlinePunkt.swift).
    /// Der Server nimmt hoechstens 200 IDs und laesst weg, wer den Punkt abgeschaltet hat.
    /// Supporter-Badge (23.10.2026): Stufe 1-3 je sichtbarem Supporter unter diesen IDs.
    static func supporterStufen(ids: [Int]) async throws -> [Int: Int] {
        struct R: Decodable { let stufen: [String: Int] }
        let q: String = ids.map { String($0) }.joined(separator: ",")
        let r: R = try await request("/api/supporter?ids=\(q)", method: "GET", body: nil, auth: true)
        var out: [Int: Int] = [:]
        for (k, v) in r.stufen { if let i = Int(k) { out[i] = v } }
        return out
    }

    static func chatOnline(ids: [Int]) async throws -> [Int] {
        struct R: Decodable { let online: [Int] }
        let q: String = ids.map { String($0) }.joined(separator: ",")
        let r: R = try await request("/api/chat/online?ids=\(q)", method: "GET", body: nil, auth: true)
        return r.online
    }

    static func chatDmOpen(userId: Int) async throws -> DmOpen {
        try await request("/api/chat/dm?user_id=\(userId)", method: "GET", body: nil, auth: true)
    }
    static func chatSearchUsers(_ q: String) async throws -> [DmUser] {
        let s = q.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? q
        return try await request("/api/chat/users?q=\(s)", method: "GET", body: nil, auth: true)
    }
    static func chatAllSpots() async throws -> [SpotChat] {
        try await request("/api/chat/all-spots", method: "GET", body: nil, auth: true)
    }

    // Session-Übertragung an einen anderen Nutzer.
    static func transferInitiate(sessionId: Int, toUserId: Int) async throws -> Transfer {
        try await request("/api/transfers", method: "POST",
                          body: ["session_id": sessionId, "to_user_id": toUserId], auth: true)
    }
    static func transfersIncoming() async throws -> [Transfer] {
        try await request("/api/transfers/incoming", method: "GET", body: nil, auth: true)
    }
    static func transferForSession(_ sessionId: Int) async throws -> Transfer? {
        // Server liefert {} wenn keine → Decode schlägt fehl → nil.
        try? await request("/api/transfers/for-session/\(sessionId)", method: "GET", body: nil, auth: true)
    }
    static func transferAccept(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/transfers/\(id)/accept", method: "POST", body: nil, auth: true)
    }
    static func transferDecline(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/transfers/\(id)/decline", method: "POST", body: nil, auth: true)
    }
    static func transferCancel(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/transfers/\(id)", method: "DELETE", body: nil, auth: true)
    }
    static func transferFriends() async throws -> [DmUser] {
        try await request("/api/transfers/friends", method: "GET", body: nil, auth: true)
    }
    static func chatBlock(userId: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/chat/block", method: "POST", body: ["user_id": userId], auth: true)
    }
    static func chatUnblock(userId: Int) async throws {
        guard let url = URL(string: baseURL + "/api/chat/block/\(userId)") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }
    static func chatBlocks() async throws -> [DmUser] {
        try await request("/api/chat/blocks", method: "GET", body: nil, auth: true)
    }

    // Öffentlicher News-Banner (DB-gesteuert, kein Auth nötig).
    // Sportarten-Liste (oeffentlich, server/app/data/sportarten.json) — SportClass.swift `Sportarten`, 25.10.2026.
    static func appSports() async throws -> SportListe {
        try await request("/api/app/sports", method: "GET", body: nil, auth: false)
    }

    static func newsBanner() async throws -> NewsBanner {
        try await request("/api/app/news", method: "GET", body: nil, auth: false)
    }

    // Changelog + Release-Stand (oeffentlich, wie web Changelog.tsx) — ChangelogView, 12.10.2026.
    static func changelog() async throws -> ChangelogAntwort {
        try await request("/api/app/changelog", method: "GET", body: nil, auth: false)
    }

    static func releaseStand() async throws -> ReleaseStand {
        // ohne_sport=1: den Sportarten-Stand zeigt die App als eigenen Abschnitt (sportStand()).
        try await request("/api/app/releases?ohne_sport=1", method: "GET", body: nil, auth: false)
    }

    /// Security-Reviews fuer die Changelog-Seite (29.10.2026) — nur Erledigtes.
    static func securityReviews() async throws -> SecurityReviews {
        try await request("/api/app/security-reviews", method: "GET", body: nil, auth: false)
    }

    /// Stand der Auswertung je Sportart fuer die Changelog-Seite (19.10.2026).
    static func sportStand() async throws -> SportStand {
        try await request("/api/app/sport-status", method: "GET", body: nil, auth: false)
    }

    // Teilbare Session-Card (server-gerendertes PNG). Params spiegeln web/ShareDialog.
    /// Teilen-Bild vom Server. `bg`: "navy" | "transparent" (Foto legt die App drueber) |
    /// "karte" | "satellit".
    ///
    /// `dim` NUR bei Karten-Hintergrund mitgeben — dort legt der SERVER den Schleier ins Bild
    /// (beim Foto zeichnet ihn die App selbst). `dim = -1` heisst „messen": der Server sucht die
    /// passende Staerke und meldet sie in `X-Card-Dim`, damit der Regler an der gemessenen statt
    /// an einer geratenen Stelle steht (wie PWA und Android).
    ///
    /// Rueckgabe: Bild + gemessener Schleier (nil, wenn der Server keinen gemeldet hat).
    static func shareCardMitDim(_ id: Int, color: String, stats: [String], track: Bool, title: String, shade: String, bg: String = "navy", highlight: Int = -1, dim: Double? = nil) async throws -> (Data, Double?) {
        guard var comps = URLComponents(string: baseURL + "/api/sessions/\(id)/share.png") else { throw ApiError.badURL }
        var q = [
            URLQueryItem(name: "color", value: color),
            URLQueryItem(name: "bg", value: bg),
            URLQueryItem(name: "track", value: track ? "1" : "0"),
            URLQueryItem(name: "shade", value: shade),
        ]
        q.append(URLQueryItem(name: "stats", value: stats.isEmpty ? "none" : stats.joined(separator: ",")))
        let tt = title.trimmingCharacters(in: .whitespaces)
        if !tt.isEmpty { q.append(URLQueryItem(name: "title", value: tt)) }
        if track && highlight >= 0 { q.append(URLQueryItem(name: "highlight", value: String(highlight))) }
        if let dim { q.append(URLQueryItem(name: "dim", value: String(dim))) }
        // Sprache der Beschriftung: was der Mensch gerade SIEHT, nicht was im Profil steht.
        q.append(URLQueryItem(name: "lang", value: UserDefaults.standard.string(forKey: "appLang") ?? "de"))
        comps.queryItems = q
        guard let url = comps.url else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (data, resp) = try await Lesekopie.daten(for: req)
        let http = resp as? HTTPURLResponse
        let code = http?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        let gemessen = http?.value(forHTTPHeaderField: "X-Card-Dim").flatMap(Double.init)
        return (data, gemessen)
    }

    static func shareCard(_ id: Int, color: String, stats: [String], track: Bool, title: String, shade: String, bg: String = "navy", highlight: Int = -1) async throws -> Data {
        guard var comps = URLComponents(string: baseURL + "/api/sessions/\(id)/share.png") else { throw ApiError.badURL }
        var q = [
            URLQueryItem(name: "color", value: color),
            URLQueryItem(name: "bg", value: bg),
            URLQueryItem(name: "track", value: track ? "1" : "0"),
            URLQueryItem(name: "shade", value: shade),
        ]
        // "none" = explizit KEINE Stats (sonst interpretiert der Server "leer" als Default=alle) — #36.
        q.append(URLQueryItem(name: "stats", value: stats.isEmpty ? "none" : stats.joined(separator: ",")))
        let tt = title.trimmingCharacters(in: .whitespaces)
        if !tt.isEmpty { q.append(URLQueryItem(name: "title", value: tt)) }
        if track && highlight >= 0 { q.append(URLQueryItem(name: "highlight", value: String(highlight))) }
        comps.queryItems = q
        guard let url = comps.url else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (data, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        return data
    }

    /// Eigene Session als Datei: kind = "gpx" | "fit". Nur der Besitzer, der Server prueft das.
    // DSGVO-Gegenstueck zur Loeschung: alle eigenen Daten als JSON (Datenuebertragbarkeit).
    //
    // LAEDT IN EINE DATEI, nicht in den Speicher. Grund (Android-Absturz bei Jan, 02.09.): der
    // Export traegt je Session die komplette GPS-Spur — bei 657 Sessions ~134 MB. Ein `Data`
    // dieser Groesse ist auf einem Telefon nicht vertretbar; `URLSession.download` schreibt
    // stattdessen in eine temporaere Datei, die wir ans Teilen-Blatt geben.
    static func exportMyDataToFile() async throws -> URL {
        guard let url = URL(string: baseURL + "/api/auth/me/export") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.timeoutInterval = 180        // grosser Export darf dauern
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (temp, resp) = try await Lesekopie.laden(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        // Die Temp-Datei von URLSession heisst CFNetworkDownload_xyz.tmp — umbenennen, damit im
        // Teilen-Blatt „pumpfoil-export.json" steht und die Zielapp den Typ erkennt.
        let ziel = FileManager.default.temporaryDirectory.appendingPathComponent("pumpfoil-export.json")
        try? FileManager.default.removeItem(at: ziel)
        try FileManager.default.moveItem(at: temp, to: ziel)
        return ziel
    }

    /// kind: gpx | fit | zip (alle Rohdaten als CSV) | original (Originaldaten unveraendert, web sessionExport).
    static func exportSession(_ id: Int, kind: String) async throws -> (daten: Data, name: String?) {
        let pfad: String = kind == "original" ? "/api/sessions/\(id)/export-original" : "/api/sessions/\(id)/export.\(kind)"
        guard let url = URL(string: baseURL + pfad) else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.timeoutInterval = 60
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (data, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        // Dateiname vom Server (Content-Disposition) — bei „original" weiss nur er die Endung.
        return (daten: data, name: resp.suggestedFilename)
    }

    /// Haengenden Upload mit dem Vorhandenen abschliessen (web finalizeSession = /reanalyze).
    static func finalizeSession(_ id: Int) async throws {
        struct Ok: Decodable { let id: Int? }
        let _: Ok = try await request("/api/sessions/\(id)/reanalyze", method: "POST", body: nil, auth: true)
    }

    /// Absturz-Zaehler eigener Layouts dieser Uhr zuruecksetzen (web resetLayoutCanary).
    static func resetLayoutCanary(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/devices/\(id)/layout-canary/reset", method: "POST", body: nil, auth: true)
    }

    struct IntegrationStatus: Decodable {
        let available: Bool; let linked: Bool; let last_sync_at: String?
        /// COROS (19.10.2026): Erneuerung abgelehnt -> „Verbindung abgelaufen“ + Neu verbinden. Aeltere Server: fehlt.
        let expired: Bool?
        /// Garmin (05.11.2026): Teilen in Garmin Connect ausgeschaltet -> false. Andere Anbieter: fehlt.
        var activity_export: Bool? = nil
        /// Garmin (23.12.2026): Garmin nimmt gerade vermutlich keine neuen Verknuepfungen an -> Hinweis auf der Karte. Aeltere Server: fehlt.
        var limit: Bool? = nil
    }
    private struct ConnectResp: Decodable { let authorize_url: String }

    // Fremdkonten (Polar/COROS/Suunto). provider = "polar"|"coros"|"suunto".
    static func integrationStatus(_ provider: String) async throws -> IntegrationStatus {
        try await request("/api/integrations/\(provider)/status", method: "GET", body: nil, auth: true)
    }
    /// app=1: der Hersteller-Rueckweg kommt als `pumpfoil://konten?…` in die App (KontoVerbinden).
    static func integrationAuthorizeURL(_ provider: String) async throws -> String {
        let r: ConnectResp = try await request("/api/integrations/\(provider)/connect?app=1", method: "GET", body: nil, auth: true)
        return r.authorize_url
    }
    struct AbschlussResp: Decodable { let weiter: String?; let titel: String?; let text: String? }
    static func verknuepfungAbschliessen(_ provider: String, code: String?, state: String?,
                                         error: String?) async throws -> AbschlussResp {
        let body: [String: Any] = ["code": code ?? NSNull(), "state": state ?? NSNull(), "error": error ?? NSNull()]
        return try await request("/api/integrations/\(provider)/abschliessen", method: "POST", body: body, auth: true)
    }
    struct SyncResp: Decodable { let imported: Int?; let skipped: Int?; let message: String? }

    /// Stand eines im Hintergrund laufenden Konto-Imports (`GET .../sync-progress`).
    ///
    /// Der Import laeuft serverseitig weiter, nachdem `POST /sync` zurueckkam — sonst laeuft der
    /// Proxy in den Timeout. Ohne diese Abfrage zeigte die App darum die Zahlen des ersten
    /// Augenblicks („0 importiert"), obwohl gerade 25 Trainings geholt wurden.
    struct SyncStand: Decodable {
        let laeuft: Bool
        let gesamt: Int
        let fertig: Int
        let schritt: String?
        let daten: SyncDaten?
    }
    struct SyncDaten: Decodable {
        let imported: Int?
        let skipped: Int?
        let failed: Int?
        let reasons: [String: Int]?
    }
    static func syncProgress(_ provider: String) async throws -> SyncStand {
        try await request("/api/integrations/\(provider)/sync-progress",
                          method: "GET", body: nil, auth: true)
    }

    // Sportart-Modi eines verknuepften Kontos: welche das Konto tatsaechlich geliefert hat und
    // welche davon importiert werden sollen. Serverseitig fuer alle drei Anbieter derselbe
    // Vertrag (server/app/importsports.py).
    struct ImportSport: Decodable, Identifiable {
        let sport_key: String
        let label: String
        let importieren: Bool
        let gesehen: Int
        var id: String { sport_key }
    }
    private struct SportsResp: Decodable { let sports: [ImportSport] }

    static func importSports(_ provider: String) async throws -> [ImportSport] {
        let r: SportsResp = try await request("/api/integrations/\(provider)/sports",
                                              method: "GET", body: nil, auth: true)
        return r.sports
    }
    static func setImportSports(_ provider: String, _ wahl: [String: Bool]) async throws -> [ImportSport] {
        let r: SportsResp = try await request("/api/integrations/\(provider)/sports",
                                              method: "PUT", body: wahl as [String: Any],
                                              auth: true)
        return r.sports
    }
    static func integrationSync(_ provider: String) async throws -> SyncResp {
        try await request("/api/integrations/\(provider)/sync", method: "POST", body: nil, auth: true)
    }
    static func integrationUnlink(_ provider: String) async throws {
        guard let url = URL(string: baseURL + "/api/integrations/\(provider)") else { throw ApiError.badURL }
        var req = URLRequest(url: url); req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    // `geteilte_links`: wie viele der Quellen per Link geteilt waren — der Link ist mit der Quelle
    // weg (PWA 25.09.). Optional, damit eine aeltere Server-Antwort weiter dekodiert.
    struct MergeResp: Decodable { let id: Int; let geteilte_links: Int? }

    // Mehrere eigene Sessions zusammenführen -> neue Session-ID. Server prüft same-spot/on-foil.
    static func mergeSessions(_ ids: [Int]) async throws -> Int {
        let r: MergeResp = try await request("/api/sessions/merge", method: "POST", body: ["session_ids": ids], auth: true)
        if let n = r.geteilte_links, n > 0 { MergeHinweis.merken(r.id, n) }
        return r.id
    }

    // Zusammenführung wieder auflösen -> IDs der wiederhergestellten Aufnahmen.
    static func unmergeSession(_ id: Int) async throws -> [Int] {
        struct Ok: Decodable { let ids: [Int]? }
        let r: Ok = try await request("/api/sessions/\(id)/unmerge", method: "POST", body: nil, auth: true)
        return r.ids ?? []
    }

    // Vorschläge für heutige zusammengehörige eigene Sessions.
    static func mergeSuggestions() async throws -> [MergeSuggestion] {
        try await request("/api/sessions/merge-suggestions", method: "GET", body: nil, auth: true)
    }

    struct CommunityStats: Decodable {
        let foilers: Int; let spots: Int; let sessions: Int; let pumps: Int
        /// „N gerade am Pumpen" (Server devices.gerade_aktiv, seit 14.10.2026); nil/0 = Zusatz weglassen
        let pumping_now: Int?
    }

    // Community-Kennzahlen (Willkommens-Banner + Stats-Leiste).
    static func communityStats() async throws -> CommunityStats {
        try await request("/api/community/stats", method: "GET", body: nil, auth: true)
    }

    struct AppLatest: Decodable { let latest: String; let min_supported: String; let store_url: String }

    // Neueste Store-Version (server-seitig manuell gepflegt) — fuer den In-App-Update-Hinweis.
    static func appLatest(platform: String = "ios") async throws -> AppLatest {
        try await request("/api/app/latest?platform=\(platform)", method: "GET", body: nil, auth: false)
    }

    // Eigene Chat-Nachricht bearbeiten (nur < 1 h).
    /// `photoIds`: die KOMPLETTE neue Bildliste in Reihenfolge (PWA bd988744) — nil laesst die
    /// Bilder unangetastet (so wie bisher). Zurueck kommen die Bilder nach dem Speichern.
    struct ChatEditResult: Decodable { let ok: Bool?; let photos: [ChatPhoto]? }
    @discardableResult
    static func chatEdit(_ messageId: Int, text: String, photoIds: [Int]? = nil) async throws -> ChatEditResult {
        var body: [String: Any] = ["text": text]
        if let photoIds { body["photo_ids"] = photoIds }
        return try await request("/api/chat/\(messageId)", method: "PATCH", body: body, auth: true)
    }

    // Eigene Chat-Nachricht löschen (nur < 1 h).
    static func chatDelete(_ messageId: Int) async throws {
        guard let url = URL(string: baseURL + "/api/chat/\(messageId)") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "DELETE"
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (_, resp) = try await Lesekopie.daten(for: req)
        guard (200..<300).contains((resp as? HTTPURLResponse)?.statusCode ?? -1) else { throw ApiError.http(-1, "") }
    }

    static func foils() async throws -> [Foil] {
        try await request("/api/foils", method: "GET", body: nil, auth: true)
    }

    static func foilBrands() async throws -> [String] {
        try await request("/api/foils/brands", method: "GET", body: nil, auth: true)
    }

    // `nurBrett`: nur Aufnahmen mit dem Handy am Brett (genauere Zahlen).
    /// `minLaufS` > 0: Zahlen nur aus Laeufen ab dieser Dauer (Web 18.11.2026).
    /// mitScoot: je Foil zusaetzlich `scoot` (Foil-Scoot-Sessions), reine Scooter-Foils mit sessions 0 (18.11.2026).
    static func foilStats(nurBrett: Bool = false, minLaufS: Int = 0, mitScoot: Bool = false) async throws -> [FoilStat] {
        let q: String = "?only_board=\(nurBrett ? 1 : 0)" + (minLaufS > 0 ? "&min_run_s=\(minLaufS)" : "") + (mitScoot ? "&mit_scoot=1" : "")
        return try await request("/api/community/foil-stats" + q, method: "GET", body: nil, auth: true)
    }

    /// Community › Performance: eigene Tagesplatzierungen; sport "pumpfoil" oder "pumpfoil+foil_scoot" (18.11.2026).
    /// `jahr` (18.12.2026): Saison der Rangliste (web api.performance); nil = laufende Saison wie bisher.
    static func performance(sport: String, jahr: Int? = nil) async throws -> PerfAntwort {
        let s: String = queryWert(sport)
        let j: String = jahr.map { "&jahr=\($0)" } ?? ""
        return try await request("/api/community/performance?sport=" + s + j, method: "GET", body: nil, auth: true)
    }

    static func watchStats() async throws -> [WatchStat] {
        try await request("/api/community/watch-stats", method: "GET", body: nil, auth: true)
    }

    // Uhren-Auswertung: oeffentlich, ohne Token (wie /api/app/news). Der Server liefert
    // einen fertigen Snapshot; live rechnen ginge nicht, das Skript dahinter liest je
    // Session die Rohpunkte.
    static func watchQuality() async throws -> WatchQuality {
        try await request("/api/app/watch-quality", method: "GET", body: nil, auth: false)
    }

    struct LikeState: Decodable { let like_count: Int; let liked: Bool }

    static func toggleLike(_ id: Int) async throws -> LikeState {
        try await request("/api/community/sessions/\(id)/like", method: "POST", body: nil, auth: true)
    }

    // Teil-Update der Settings (my_foils, foil_id) -> PUT, Antwort ignoriert.
    static func saveSettings(_ patch: [String: Any]) async throws {
        guard let url = URL(string: baseURL + "/api/settings") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "PUT"
        req.timeoutInterval = 20
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: patch)
        let (_, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
    }

    // „Rate this analysis" (22.10.2026, wie Web): nur Besitzer. Antwort {bewertung: {...}|null, laeufe_jetzt}.
    static func bewertung(_ sessionId: Int) async throws -> [String: Any] {
        guard let url = URL(string: baseURL + "/api/sessions/\(sessionId)/bewertung") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.timeoutInterval = 20
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (data, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        return (try? JSONSerialization.jsonObject(with: data) as? [String: Any]) ?? [:]
    }

    static func bewertungSpeichern(_ sessionId: Int, antworten: [String: Any], kommentar: String) async throws {
        guard let url = URL(string: baseURL + "/api/sessions/\(sessionId)/bewertung") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = "PUT"
        req.timeoutInterval = 20
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let body: [String: Any] = ["antworten": antworten, "kommentar": kommentar]
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (_, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        await OnlineStore.shared.supporterNeu()
    }

    // Settings sind freies Key/Value -> als Dictionary; der Aufrufer pickt weight_kg / my_foils.
    /// Gewicht ueber die Zeit aus den eigenen Sessions (web api.weightHistory, 06.10.2026): nur Wechsel, `ab`/`bis` ISO.
    struct GewichtStand: Decodable { let ab: String; let bis: String; let kg: Double }
    static func weightHistory() async throws -> [GewichtStand] {
        try await request("/api/settings/weight-history", method: "GET", body: nil, auth: true)
    }

    static func settings() async throws -> [String: Any] {
        guard let url = URL(string: baseURL + "/api/settings") else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.timeoutInterval = 20
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let (data, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
        return (try? JSONSerialization.jsonObject(with: data) as? [String: Any]) ?? [:]
    }

    // Absolute URL zu einem /media-Pfad (Avatare, Thumbnails).
    static func mediaURL(_ path: String?) -> URL? {
        guard let path, !path.isEmpty else { return nil }
        return URL(string: path.hasPrefix("http") ? path : baseURL + path)
    }

    private static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        return d
    }()

    // Gepairte Uhren/Geräte (mit record_mode je Uhr).
    // Ausblenden (reversibel, rein kosmetisch — die Uhr laedt weiter hoch), Entfernen (nur
    // Eintraege ohne Session) und Widerrufen (Token ungueltig, Sessions bleiben). Wie in der PWA.
    static func hideDevice(_ id: Int, hidden: Bool = true) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/devices/\(id)/hide?hidden=\(hidden)", method: "POST", body: nil, auth: true)
    }

    static func forgetDevice(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/devices/\(id)/forget", method: "POST", body: nil, auth: true)
    }

    static func revokeDevice(_ id: Int) async throws {
        struct Ok: Decodable { let ok: Bool? }
        let _: Ok = try await request("/api/devices/\(id)", method: "DELETE", body: nil, auth: true)
    }

    // includeHidden=true holt auch die ausgeblendeten dazu ("N ausgeblendete anzeigen").
    static func myDevices(includeHidden: Bool = false) async throws -> [PairedDevice] {
        try await request("/api/devices/list?include_hidden=\(includeHidden)", method: "GET", body: nil, auth: true)
    }
    struct RecordModeResp: Decodable { let record_mode: String? }
    static func setDeviceRecordMode(_ id: Int, mode: String) async throws {
        let _: RecordModeResp = try await request("/api/devices/\(id)/record-mode", method: "PUT", body: ["record_mode": mode], auth: true)
    }

    // GNSS-Stufe je Uhr setzen (best|l1|two|gps). Nur Garmin; der Server prueft den Wert selbst
    // (devices.py set_device_gnss_mode). Aufbau exakt wie setDeviceRecordMode darueber.
    struct GnssModeResp: Decodable { let gnss_mode: String? }
    static func setDeviceGnssMode(_ id: Int, mode: String) async throws {
        let _: GnssModeResp = try await request("/api/devices/\(id)/gnss-mode", method: "PUT", body: ["gnss_mode": mode], auth: true)
    }

    // Bewegungsdaten in Garmins Aktivitaetsdatei je Uhr (auto|on|off), Garmin ab 1.0.100 (web 0ec632c7).
    // Gibt zurueck, was danach gilt, damit „Automatisch (gerade: an/aus)" stimmt.
    struct FitAccelResp: Decodable { let fit_accel: String?; let fit_accel_jetzt: Bool? }
    static func setDeviceFitAccel(_ id: Int, wahl: String) async throws -> Bool? {
        let r: FitAccelResp = try await request("/api/devices/\(id)/fit-accel", method: "PUT", body: ["fit_accel": wahl], auth: true)
        return r.fit_accel_jetzt
    }

    // Speicher sparen je Uhr (Garmin ab 1.0.92), wie die PWA.
    struct GpsSparenResp: Decodable { let gps_sparen: Bool? }
    static func setDeviceGpsSparen(_ id: Int, an: Bool) async throws {
        let _: GpsSparenResp = try await request("/api/devices/\(id)/gps-sparen", method: "PUT", body: ["gps_sparen": an], auth: true)
    }

    // Wassersperre je Uhr (auto|on|off). Nicht Garmin — dort hat der Aufnahme-Bildschirm gar
    // keine Tipp-Behandlung.
    struct WaterLockResp: Decodable { let water_lock: String? }
    static func setDeviceWaterLock(_ id: Int, mode: String) async throws {
        let _: WaterLockResp = try await request("/api/devices/\(id)/water-lock", method: "PUT", body: ["water_lock": mode], auth: true)
    }

    // Wake-up-Sensor je Uhr (on|off|default). Nur Wear OS; "default" entfernt den Override.
    struct AccelWakeupResp: Decodable { let accel_wakeup: String? }
    static func setDeviceAccelWakeup(_ id: Int, mode: String) async throws {
        let _: AccelWakeupResp = try await request("/api/devices/\(id)/accel-wakeup", method: "PUT", body: ["accel_wakeup": mode], auth: true)
    }

    // Client-Kennung: Plattform/Version -> Server gated Video-Plattformen (IG/TikTok erst ab
    // App-Version mit Anzeige; bis dahin nur YouTube). Siehe server/app/videos.py.
    /// Eigene App-Version (CFBundleShortVersionString aus dem Bundle) — EINE Quelle für
    /// Client-Kennung, Session-Start (app_version) und Versions-Meldung am Device-Token.
    static let appVersion: String = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? ""
    static let clientId: String = "ios/" + (appVersion.isEmpty ? "0" : appVersion)

    /// Aufruf ohne Rueckgabewert (JSON-Body optional). Die Datei baut solche Requests bisher
    /// jedes Mal von Hand -- dieser Helfer fasst das zusammen, damit neue Aufrufe kurz bleiben.
    private static func sendVoid(_ path: String, method: String, body: [String: Any]? = nil) async throws {
        guard let url = URL(string: baseURL + path) else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = method
        req.timeoutInterval = 20
        req.setValue(clientId, forHTTPHeaderField: "X-Pumpfoil-Client")
        if let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONSerialization.data(withJSONObject: body)
        }
        let (_, resp) = try await Lesekopie.daten(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? -1
        guard (200..<300).contains(code) else { throw ApiError.http(code, "") }
    }

    // Nicht `private`: die Team-Aufrufe stehen als `extension Api` in TeamsApi.swift (01.11.2026),
    // und `private` reicht nur bis zum Dateiende.
    static func request<T: Decodable>(
        _ path: String, method: String, body: [String: Any]?, auth: Bool
    ) async throws -> T {
        guard let url = URL(string: baseURL + path) else { throw ApiError.badURL }
        var req = URLRequest(url: url)
        req.httpMethod = method
        req.timeoutInterval = 20
        req.setValue(clientId, forHTTPHeaderField: "X-Pumpfoil-Client")
        if auth, let t = token { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        // App im Hintergrund: der Server soll uns dann NICHT als online fuehren (gruener Punkt am
        // Profilbild, server/app/api/deps.py) — dieselbe Regel wie die PWA bei verstecktem Tab.
        if !Vordergrund.aktiv { req.setValue("0", forHTTPHeaderField: "X-Foil-Sichtbar") }
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONSerialization.data(withJSONObject: body)
        }
        let (data, resp) = try await Lesekopie.daten(for: req)
        let http = resp as? HTTPURLResponse
        // Sliding-Refresh: bei knapper Restlaufzeit schickt der Server ein frisches Token mit.
        if let rt = http?.value(forHTTPHeaderField: "X-Refresh-Token"), !rt.isEmpty { token = rt }
        let code = http?.statusCode ?? -1
        guard (200..<300).contains(code) else {
            // 401 auf einen authentifizierten Request = Session abgelaufen/ungültig -> abmelden + Login.
            if code == 401 && auth {
                token = nil
                let cb = onUnauthorized
                Task { @MainActor in cb?() }
            }
            throw ApiError.http(code, String(data: data, encoding: .utf8) ?? "")
        }
        let antwort: T = try decoder.decode(T.self, from: data)
        // JEDE Session-Antwort: Aufstiege und Seil-Serien werden zu Laeufen (LaufArt.swift)
        if let s = antwort as? SessionDetail, let neu = s.mitAufstiegen() as? T { return neu }
        return antwort
    }
}

enum ApiError: LocalizedError {
    case badURL
    case http(Int, String)
    var errorDescription: String? {
        switch self {
        case .badURL: return Loc.t("err.badUrl", Api.uiLang)
        case .http(let code, let body):
            // Lesende Kopie: gesperrter Schreibversuch (503 nur_lesen) ist kein Fehler, nur ein Hinweis.
            if code == 503 && (Lesekopie.imKopieModus || body.contains("nur_lesen")) {
                return Loc.t("nurlesen.gesperrt", Api.uiLang).replacingOccurrences(of: "{host}", with: Lesekopie.hauptHost)
            }
            return code == 401
                ? Loc.t("login.badCreds", Api.uiLang)
                : Loc.t("err.server", Api.uiLang).replacingOccurrences(of: "{code}", with: "\(code)")
        }
    }
}
