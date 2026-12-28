import Foundation

// Spiegelt die API-Schemas (snake_case wie vom Server geliefert).
struct Profile: Codable {
    // Eigene Nutzer-ID — fuer den Link auf die eigene Foiler-Seite (/foiler/<id>).
    let id: Int?
    let email: String
    let display_name: String?
    let avatar_url: String?
    let is_admin: Bool?
    // Darf Bilder im Chat anhaengen (Server-Schalter CHAT_PHOTOS_ALL, Admins immer); nil = alter Server.
    let chat_photos: Bool?
    let language: String?
    let foil_sensitivity: String?
    let pump_unit: String?      // hz|ppm — Anzeige-Einheit der Pump-Kadenz (nur Darstellung, PumpUnit.swift)
    let social_allowed: Bool?   // false = unter 13, Social-Features (UGC/Feed/Chat) gesperrt
    // Soll dieses Konto einmalig zum Einrichtungs-Assistenten geleitet werden? Die Regel liegt
    // KOMPLETT im Server (api/settings.onboarding_faellig: Stichtag + Konto danach angelegt +
    // Assistent nie beendet) — hier nur gehorchen, nicht nachbauen.
    let onboarding_due: Bool?
    let beta: Bool?             // Beta-Konto (BETA_USER_IDS) -> experimentelle Features sichtbar
    // Offene Sportart-Zuordnungen (Server: auth.py:_needs_classification) — Hinweis auf der
    // Startseite; bei genau einer Session verlinkt die ID direkt dorthin.
    let needs_classification: Int?
    let needs_classification_id: Int?
    // Aussortierte eigene Aufnahmen (nicht als Pumpfoilen gezaehlt): Gesamtzahl, und wie viele
    // davon FRISCH sind (letzte 7 Tage). Nur die frischen loesen den Hinweis aus — er verfaellt
    // damit von selbst, es gibt nichts wegzuklicken.
    let sorted_out: Int?
    let sorted_out_new: Int?
    // Gruener Online-Punkt fuer andere sichtbar (Profil-Schalter, Standard an; PATCH /api/auth/me).
    // nil = alter Server -> wie an behandeln.
    let show_online: Bool?
}

// Fortschritt der Reanalyse nach Empfindlichkeits-Wechsel (GET /api/auth/me/reanalysis).
struct ReanalysisProgress: Codable {
    let running: Bool
    let done: Int
    let total: Int
}

// Gepairte Uhr/Gerät (GET /api/devices/list). record_mode je Uhr getrennt.
struct PairedDevice: Codable, Identifiable {
    let id: Int
    let label: String?
    let last_seen_at: String?
    let revoked_at: String?
    let app_version: String?
    let platform: String?
    let model: String?
    let model_id: String?
    let update_available: Bool?
    let latest_version: String?
    let record_mode: String?   // full | lite | gps
    // GNSS-Stufe je Uhr (best|l1|two|gps) — NUR Garmin, ab Uhr 1.0.77. nil = keine eigene
    // Wahl, die Uhr faehrt die Voreinstellung "best" (alle Systeme, bestes Band).
    let gnss_mode: String?
    // Wassersperre je Uhr (auto|on|off) — nicht Garmin. Wirksamer Wert wie in /config.
    let water_lock: String?
    // Wake-up-Sensor je Uhr (nur Wear OS): Override (nil = Standard) und was ohne ihn gilt.
    let accel_wakeup: String?
    let accel_wakeup_standard: String?
    // Was die Uhr von den Datenseiten zeigen kann: "layouts" | "klassik" | "lite" (nur Garmin).
    let seiten_klasse: String?
    let low_accel: Bool?       // FR55 & Co. → bei "full" autom. "lite"
    // Wie viele Sessions an dem Eintrag haengen. 0 = fehlgeschlagener Pairing-Versuch, den man
    // gefahrlos entfernen darf; sonst nur ausblenden (sonst verliert die Session ihr Geraet).
    let sessions: Int?
    let hidden_at: String?
    // Zahl der AUSGEBLENDETEN Eintraege desselben Nutzers — steht in jeder Antwort, damit die
    // Oberflaeche "N ausgeblendete anzeigen" anbieten kann, ohne ein zweites Mal zu fragen.
    let hidden_total: Int?
    // Speicher sparen (Garmin ab 1.0.92): GPS + Accel nur um bewegte Abschnitte. Wert der Uhr (nil =
    // Server-Voreinstellung nach gemessener Ablage), ob die Uhr es kann, gemessene Speichergrenze (KB, 0 =
    // nicht gemessen) — wie die PWA (Account.tsx, 09.10.2026).
    let gps_sparen: Bool?
    let gps_sparen_moeglich: Bool?
    let speicher_kb: Int?
    // Bewegungsdaten in Garmins eigener Aktivitaetsdatei (auto|on|off, web 0ec632c7, Uhr ab 1.0.100), getrennt vom
    // Aufzeichnungsmodus. fit_accel_jetzt = was gerade gilt (bei auto nach der Regel).
    let fit_accel: String?
    let fit_accel_moeglich: Bool?
    let fit_accel_alt: Bool?
    let fit_accel_jetzt: Bool?
    // Geraetebild der verknuepften Uhr (/media/uhrbilder/<id>.webp), nur Garmin, sonst nil.
    let bild_url: String?
    // Eigene Layouts auf DIESER Uhr (web Account.tsx): kann sie sie, warum (nicht), gemeldete Abstuerze damit.
    var layout_capable: Bool? = nil
    var layout_state: String? = nil
    var layout_canary_count: Int? = nil
}

// Eigene Session im Zwischenzustand (recording/live) — Live-Upload-Karte (Home + Sessions).
// upload_total ist nil, bis die Clients expected_chunks senden -> UI zeigt dann unbestimmt.
struct InProgressSession: Decodable, Identifiable {
    let id: Int
    let session_uuid: String
    let started_at: String
    let tz: String?
    let status: String
    let device_label: String?
    let upload_received: Int
    let upload_total: Int?
    let gps_received: Int
    let accel_received: Int
    let has_gps: Bool
    let last_received_at: String?
    /// danach ist eine neuere Session vollstaendig angekommen -> von der Uhr nicht mehr holbar
    let ueberholt: Bool?
    /// "phone" + status "live" = Handy-Recorder nimmt gerade auf (Live-Upload, seit 14.10.2026)
    let placement: String?
}

struct SessionSummary: Codable, Identifiable {
    let id: Int
    let sport: String
    let started_at: String
    let ended_at: String?
    let status: String
    let data_version: Int?   // „zuletzt geändert" (epoch) — Cache-Schlüssel fürs Detail
    let place_name: String?
    let caption: String?
    let owner_name: String?
    let owner_avatar_url: String?
    let thumb_url: String?
    let like_count: Int?
    var comment_count: Int? = nil   // sichtbare Kommentare (02.11.2026) — Zaehler auf der Karte wie PWA SessionRow
    let foil_id: Int?
    let photo_count: Int?
    let liked: Bool?
    let track_preview: String?
    let foil: FoilBrief?       // aufgelöstes Foil (Marke/Modell/Größe) für die Anzeige
    let analysis: Analysis?    // slim: Kennzahlen für die Listenkarte
    let device_label: String?  // Aufzeichnungs-Uhr (Kurzform) für das Badge
    let placement: String?     // "board" = Handy war am Brett -> Abzeichen hervorgehoben
    let youtube_url: String?   // verlinktes Video → Vorschau-Thumb
    let transfer_to: String?   // offene Übertragung → Badge
    let neu_bewerten: Bool?    // Rueckfrage an der eigenen Bewertung → Badge „Bitte neu bewerten“
    // Sportart-Klassifikation durch Menschen (docs/sport-classification.md) — NICHT `sport`,
    // das ist der Aktivitätstyp aus der Aufnahmedatei.
    let sport_class: String?
    let data_quality: String?
    let needs_classification: Bool?
    // Anzeige-Profil der Sportart, auch in den Listen (04.11.2026): ohne Foil keine On-Foil-Zahlen, ohne Pump-Zahlen
    // keine Pumps in der Karte — wie PWA SessionStats.
    var sport_profil: SportProfil? = nil
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
    // Restliches Setup (Stab/Mastlänge/Board) — der Server löst es für die Liste im Batch auf
    // (sessions.py). Je Teil optional; fehlt eines, zeigt die Karte den Chip gar nicht.
    let setup: SessionSetup?
    // „Uhrzeit verbergen" des Besitzers (17.11.2026, server/app/zeitverbergen.py): started_at/ended_at stehen dann auf
    // 12:00 Ortszeit des Tages (Dauer unveraendert) -> nur das Datum zeigen, Laufzeiten relativ zum Start. Alte Server: nil.
    var zeit_verborgen: Bool? = nil
    var zeitVerborgen: Bool { zeit_verborgen == true }

    // ISO-8601-Startzeit als Date (für native Formatierung).
    var startedDate: Date? {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: started_at) { return d }
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: started_at)
    }
}

// Community-/Spot-Feed liefert eine andere Shape als /api/sessions: session_id, name,
// spot, avatar_url, foiling_km, runs … (siehe server community._brief/_attach_social).
struct CommunityItem: Codable, Identifiable {
    let session_id: Int
    let started_at: String
    let ended_at: String?
    let name: String?
    let avatar_url: String?
    let spot: String?
    let caption: String?
    let foiling_km: Double?
    let runs: Int?
    let max_speed_mps: Double?
    let track_preview: String?
    let thumb_url: String?
    let photo_count: Int?      // Fotos der Session (Zaehler-Badge in der Tages-Gruppe)
    let youtube_url: String?   // verlinktes Video → Vorschau-Thumb
    let like_count: Int?
    var comment_count: Int? = nil   // sichtbare Kommentare (02.11.2026)
    let liked: Bool?
    let device_label: String?  // Aufzeichnungs-Uhr (Kurzform) für das Badge
    let placement: String?     // "board" = Handy war am Brett -> Abzeichen hervorgehoben
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
    // Menschliche Sportart-Klassifikation (docs/sport-classification.md): null/"pumpfoil" =
    // Pumpfoilen, sonst kennzeichnet die Karte es — die allgemeine Liste zeigt alle Sportarten.
    let sport_class: String?
    // Restliches Setup (Stab/Mastlänge/Board), vom Server im Batch aufgelöst (community.py).
    let setup: SessionSetup?
    // Aufgelöstes Foil (Marke/Modell/Größe) — der Brief liefert es seit je, die App zeigte es in
    // den Community-Zeilen bisher nicht (die PWA-Karte tut es).
    let foil: FoilBrief?
    // Besitzer — fuer Online-Punkt und Tipp aufs Profilbild (Server additiv seit 01.10.2026).
    let user_id: Int?
    var id: Int { session_id }
    // „Uhrzeit verbergen" des Besitzers (17.11.2026, server/app/zeitverbergen.py): started_at/ended_at stehen dann auf
    // 12:00 Ortszeit des Tages (Dauer unveraendert) -> nur das Datum zeigen, Laufzeiten relativ zum Start. Alte Server: nil.
    var zeit_verborgen: Bool? = nil
    var zeitVerborgen: Bool { zeit_verborgen == true }

    var startedDate: Date? {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: started_at) { return d }
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: started_at)
    }
}

// Gesamt-Statistik + persönliche Rekorde (GET /api/sessions/stats).
struct RecordEntry: Codable {
    let session_id: Int?
    let value: Double?
    let started_at: String?
    let run_idx: Int?
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
}

struct OverallRecords: Codable {
    let distance: RecordEntry?
    let duration: RecordEntry?
    let speed: RecordEntry?
    let runs: RecordEntry?
    let glide: RecordEntry?
}

struct OverallStats: Codable {
    let count: Int?
    let foiling_km: Double?
    let foiling_min: Double?
    let pumps: Int?
    let runs_total: Int?
    let records: OverallRecords?
    // Sportart, auf die sich diese Antwort bezieht, plus die Auswahlliste (haeufigste zuerst).
    // Der Server liefert beides in EINEM Aufruf, damit die Startseite nicht zweimal fragen muss;
    // Voreinstellung ist die Sportart mit den meisten Sessions (Jan, 17.08.).
    let sport: String?
    let sports: [SportCount]?
}

// Eine Sportart des Nutzers mit Session-Zahl (Auswahlfeld der eigenen Rekorde).
struct SportCount: Codable, Identifiable {
    let sport: String
    let sessions: Int
    var id: String { sport }
}

// Eine Sportart mit Laufzahl (GET /api/community/sports) — Auswahl des Sportart-Filters.
struct CommunitySport: Codable, Identifiable {
    let sport: String
    let runs: Int
    var id: String { sport }
}

// Ein Video im Community-Feed (GET /api/social/feed). Alle freigegebenen Kanaele zusammen,
// neueste zuerst — nicht nach Kanal gruppiert und nicht nach Beliebtheit, das ist der Punkt.
struct SocialItem: Codable, Identifiable {
    let id: Int
    let platform: String?
    let external_id: String
    let url: String
    let title: String?
    let thumb_url: String?
    let published_at: String?
    let user_id: Int?
    let user_name: String?
    let user_avatar: String?
    let channel_url: String?
}

// Stand des EIGENEN Kanals (GET/PUT/DELETE /api/social/mine).
// status: none | pending | approved | rejected | blocked
struct SocialChannelState: Codable {
    let url: String?
    let pending_url: String?
    let status: String
    let blocked: Bool
    let rejected_reason: String?
    var approved_at: String? = nil
}

// Dieselben Kennzahlen wie `OverallStats`, aber je Foil (GET /api/sessions/stats-by-foil).
// Der Server liefert nur Foils, die im gewaehlten Zeitfenster vorkommen, sortiert nach dem
// LAENGSTEN Lauf; `foil_id == nil` ist die Gruppe "kein Foil eingetragen".
struct FoilStatsGroup: Codable, Identifiable {
    let foil_id: Int?
    let brand: String?
    let model: String?
    let size: String?
    let aspect_ratio: Double?
    let sessions: Int
    let stats: OverallStats
    // Die Gruppe ohne Foil hat keine id — "keins" ist dafuer ein stabiler Schluessel.
    var id: String { foil_id.map(String.init) ?? "keins" }
}

// Trainingskurve (GET /api/sessions/hr-progress): je Session der Hoechstpuls nach 30 s, 1, 2 und
// 5 Minuten LAUF (Median ueber die Laeufe), aelteste zuerst. Faellt der Wert ueber die Wochen, ist
// der Fahrer fitter geworden.
struct HrProgress: Codable {
    let sport: String?
    let sports: [SportCount]?
    let marks: [Int]?
    let series: [HrSeriesPoint]?
    // Mit `grid=1`: das Raster (5-s-Schritte bis 5 min); je Punkt dann `raster`/`rasterAnstieg`
    // entlang dieses Rasters — der Regler rechnet ohne Nachladen.
    let grid: [Int]?
}

// Ein Punkt der Serie. Der Server liefert DYNAMISCHE Schluessel je Marke (`hr60`, `n60`, …), die
// gueltigen Marken stehen in `marks`. Deshalb ein eigener Decoder statt fester Felder: aendert der
// Server die Marken, bricht die App nicht.
struct HrSeriesPoint: Codable, Identifiable {
    let session_id: Int?
    let started_at: String?
    /// Marke (Sekunden) -> Median-Puls.
    let werte: [Int: Double]
    /// Marke (Sekunden) -> Anzahl beteiligter Laeufe.
    let laeufe: [Int: Int]
    /// Marke (Sekunden) -> ANSTIEG gegenueber dem Puls zu Beginn desselben Laufs (`d<marke>`).
    /// Fehlt, wenn kein Lauf einen Start-Puls hatte — dann zeigt die Umschaltung dort nichts.
    let anstieg: [Int: Double]
    /// Mit `grid=1`: Puls bzw. Anstieg je Rasterstelle (`g`, `dg`), nil = kein Lauf so lang.
    let raster: [Double?]
    let rasterAnstieg: [Double?]

    var id: Int { session_id ?? 0 }

    private struct AnyKey: CodingKey {
        let stringValue: String
        var intValue: Int? { nil }
        init?(stringValue: String) { self.stringValue = stringValue }
        init?(intValue: Int) { return nil }
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: AnyKey.self)
        var sid: Int? = nil
        var ts: String? = nil
        var v: [Int: Double] = [:]
        var n: [Int: Int] = [:]
        var a: [Int: Double] = [:]
        var g: [Double?] = []
        var dg: [Double?] = []
        for k in c.allKeys {
            let name: String = k.stringValue
            if name == "session_id" { sid = try? c.decode(Int.self, forKey: k); continue }
            // Raster-Listen zuerst: "dg" finge sonst die Pruefung auf "d<marke>" ein (Int("g") ist
            // nil, es passierte also nichts — aber so steht es ausdruecklich da).
            if name == "g" { g = (try? c.decode([Double?].self, forKey: k)) ?? []; continue }
            if name == "dg" { dg = (try? c.decode([Double?].self, forKey: k)) ?? []; continue }
            if name == "gn" { continue }
            if name == "started_at" { ts = try? c.decode(String.self, forKey: k); continue }
            if name.hasPrefix("hr"), let m = Int(name.dropFirst(2)) {
                v[m] = try? c.decode(Double.self, forKey: k)
            } else if name.hasPrefix("n"), let m = Int(name.dropFirst(1)) {
                n[m] = try? c.decode(Int.self, forKey: k)
            } else if name.hasPrefix("d"), let m = Int(name.dropFirst(1)) {
                // `d<marke>` = Anstieg. Die Pruefung auf "n" steht davor und faengt "n60" ab;
                // "d60" kann damit nicht verwechselt werden.
                a[m] = try? c.decode(Double.self, forKey: k)
            }
        }
        session_id = sid
        started_at = ts
        // `v[m] = nil` entfernt den Schluessel bereits — die Dictionaries enthalten also nur
        // wirklich gelieferte Werte, kein compactMapValues noetig.
        werte = v
        laeufe = n
        anstieg = a
        raster = g
        rasterAnstieg = dg
    }

    func encode(to encoder: Encoder) throws {
        // Wird nie gesendet — die Kurve ist rein lesend.
        var c = encoder.container(keyedBy: AnyKey.self)
        if let s = session_id, let k = AnyKey(stringValue: "session_id") { try c.encode(s, forKey: k) }
    }
}

struct SpotsList: Codable { let mine: [String]?; let all: [String]? }

// Community-Rekorde (GET /api/community/records): {period -> {distance/duration/speed/glide/runs}}.
struct CommunityRecordEntry: Codable {
    let session_id: Int?
    let value: Double?
    let name: String?
    let avatar_url: String?
    let spot: String?
    let started_at: String?
    let run_idx: Int?
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
    // Mini-Track-Vorschau der Rekord-Session (dieselbe Form wie in den Session-Karten).
    // Fehlt bei Sessions ohne Vorschau in der Analyse -> dann wird nichts gezeichnet.
    let track_preview: String?
    // Rekordhalter — fuer Online-Punkt und Tipp aufs Profilbild (Server additiv seit 01.10.2026).
    let user_id: Int?
    // Quoten-Rekorde: Anzahl Manoever/Versuche („100 % von 146", 20.10.2026).
    var anzahl: Int? = nil
}

struct PeriodRecords: Codable {
    var quellen: [String]? = nil   // Quellen der gezeigten Rekorde (server community.quellen), 05.11.2026
    let distance: CommunityRecordEntry?
    let duration: CommunityRecordEntry?
    let speed: CommunityRecordEntry?
    let glide: CommunityRecordEntry?
    let runs: CommunityRecordEntry?
    // Fun-Rekorde (Session-bezogen), additiv seit 2026-07-18.
    let session_distance: CommunityRecordEntry?
    let session_time: CommunityRecordEntry?
    let session_pumps: CommunityRecordEntry?
    var session_total: CommunityRecordEntry? = nil   // nur Wind-Sportarten (19.10.2026)
    // Rekorde je Sportart (20.10.2026, server/app/sportrekorde.py): nur bei der jeweiligen Sportart gefuellt.
    var jibe_quote: CommunityRecordEntry? = nil
    var tack_quote: CommunityRecordEntry? = nil
    var vmg_best: CommunityRecordEntry? = nil
    var upwind_m: CommunityRecordEntry? = nil
    var jibes_foil: CommunityRecordEntry? = nil
    var ride_longest: CommunityRecordEntry? = nil
    var ride_farthest: CommunityRecordEntry? = nil
    var paddle_success: CommunityRecordEntry? = nil
    var paddle_quote: CommunityRecordEntry? = nil
    var paddle_foil_longest: CommunityRecordEntry? = nil
    var paddle_attempts: CommunityRecordEntry? = nil   // meiste Versuche (16.12.2026)
    var wake_longest: CommunityRecordEntry? = nil
    var wake_time: CommunityRecordEntry? = nil
    var dw_ab: CommunityRecordEntry? = nil
    var dw_ab_speed: CommunityRecordEntry? = nil
    // Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km (Wert = Schnitt km/h, Anzeige als Zeit)
    var dw_km1: CommunityRecordEntry? = nil
    var dw_km10: CommunityRecordEntry? = nil
    var waves: CommunityRecordEntry? = nil
    var wave_longest: CommunityRecordEntry? = nil
    // Surffoil (Welle, 28.11.2026, web 6e92ddd1): aus den erkannten Wellen.
    var wave_farthest: CommunityRecordEntry? = nil
    var wave_top_speed: CommunityRecordEntry? = nil
    var waves_in_row: CommunityRecordEntry? = nil
    // Fliegende Sprints (17.11.2026): Wert in m/s, nur bei Pumpfoil/Foil Scoot gefuellt.
    var sprint_100m: CommunityRecordEntry? = nil
    var sprint_60s: CommunityRecordEntry? = nil

    let max_hr: CommunityRecordEntry?
    let early_bird: CommunityRecordEntry?   // Wert = s seit Mitternacht (Spot-Ortszeit)
    let night_owl: CommunityRecordEntry?    // >24h möglich -> mod 24h anzeigen
    // EINZIGER Rekord, der einem NUTZER gehoert statt einer Session: Summe der Carves > 180°
    // im Zeitraum. `session_id` ist deshalb nil — die Kachel darf nicht verlinken und zeigt
    // weder Datum noch Spot (server/app/api/community.py:_carve_record).
    let carves180: CommunityRecordEntry?
}

// Rekordhalter einer Spot-Kennzahl (von EINER Session/EINEM Lauf gewonnen).
struct SpotRecHolder: Codable {
    let value: Double
    let session_id: Int?
    let run_idx: Int?
    let name: String?
    let started_at: String?
    let tz: String?
}

// Kennzahlen JE SPOT fuer den Spot-Vergleich (GET /api/community/spot-compare).
// Aggregate + zwei Einzel-Rekorde; Auswahl und Wortlaut wie SpotCompare.tsx in der PWA.
struct SpotAgg: Codable, Identifiable {
    let spot: String
    let spot_id: Int?
    let sessions: Int
    let runs: Int
    let pumps: Int
    let foilers: Int
    let foiling_km: Double
    let onfoil_s: Int
    let longest_run: SpotRecHolder?
    let top_speed: SpotRecHolder?

    var id: String { spot }
}

struct SpotMapItem: Codable, Identifiable {
    let spot: String
    let spot_id: Int?   // additiv (neue Clients); Nav bleibt namensbasiert
    // Zweite Zeile zum Spot: Gewaesser, sonst Steg/Ortslage (Server: water_name bzw. area_name).
    // Unterscheidet die Zaehler-Namen — „Berlin 3" und „Berlin 4" sehen sonst gleich aus.
    let water: String?
    let lat: Double
    let lon: Double
    let sessions: Int
    // Zahl der sichtbaren Spot-Beschreibungen. Der Server liefert sie seit jeher mit; hier kam sie
    // erst am 16.09.2026 an, fuer den Filter „nur mit Beschreibung" (bis dahin nur Web).
    let notes: Int?
    var id: String { spot }
}

struct HistoryPoint: Codable, Identifiable {
    let session_id: Int
    let started_at: String
    let foiling_km: Double
    let runs: Int
    let pumps: Int
    let speed: Double            // beste Lauf-Geschwindigkeit (m/s)
    let distance: Double?        // bester Lauf: Distanz (m)
    let duration: Double?        // bester Lauf: Dauer (s)
    let glide: Double?           // längster Gleit (s)
    let avg_speed: Double?       // Ø-Speed der Session (m/s)
    let avg_pump_hz: Double?
    let run_s: Double?           // Summe der Laufzeiten (s), fuer die Ø Laufzeit (20.11.2026)
    let run_n: Int?              // Zahl der Laeufe mit Dauer
    // Sportart der Session (web bcee22b1e, iOS 19.12.2026): der Verlauf trennt danach. Fehlt bei aelteren Servern -> pumpfoil.
    var sport: String? = nil
    var id: Int { session_id }
}

// Verlauf: „Entwicklung am Spot" — Spots des Nutzers + Bulk-Tracks je Spot.
struct SpotCount: Codable, Identifiable { let spot: String; let count: Int; var id: String { spot } }

/// Ein Foil-Band fuer Community-Rekorde und Bestenlisten (GET /api/community/foil-bands).
///
/// `art`: "alle" | "eigenes" | "flaeche" | "ar". Bei "eigenes" kommen `foil` (Name des
/// Referenz-Fluegels) und `ar_von`/`ar_bis` mit — das Fenster ist ±15 % Flaeche und ±2 AR um das
/// eigene Foil. Flaeche und AR sind nachweislich unabhaengig (r = −0,12), deshalb beides.
/// `sessions`/`fahrer` sind die echten Zahlen; die Oberflaeche blendet damit zu duenne Gruppen aus
/// (ein Rekord aus zwei Fahrern ist keiner).
struct FoilBand: Codable, Identifiable {
    let key: String
    let art: String
    let sessions: Int
    let fahrer: Int
    let von: Double?
    let bis: Double?
    let foil: String?
    let ar_von: Double?
    let ar_bis: Double?
    var id: String { key }
}

struct SpotTrack: Codable, Identifiable {
    let session_id: Int
    let started_at: String?
    let foiling_km: Double
    let track: [[Double?]]        // [[lat, lon, speed_mps?]] — GANZE Aufnahme
    // JE LAUF eine eigene Linie (Server seit 31.08.). `track` bleibt daneben stehen, weil
    // draussen App-Versionen laufen, die nur das kennen. Wer `runs` hat, nimmt `runs`: zwischen
    // zwei Laeufen wird sonst quer ueber den See verbunden (s. VerlaufView).
    let runs: [[[Double?]]]?
    var id: Int { session_id }
}

// Spot-Wetter (GET /api/community/spot/weather) — aktuell + Tagesvorschau (Wind in Knoten).
struct MonthCount: Codable, Identifiable { let month: String; let count: Int; var id: String { month } }

// Spot-Beschreibungen (je Nutzer ein Textblock + Fotos pro Spot; Paritaet zur PWA).
struct SpotNotePhoto: Codable, Identifiable {
    let id: Int
    let url: String
    let thumb_url: String?
}

struct SpotNote: Codable, Identifiable {
    let id: Int
    let user_id: Int
    let name: String?
    let avatar_url: String?
    let text: String
    let photos: [SpotNotePhoto]
    let like_count: Int
    let liked: Bool
    let my_report: Bool
    let updated_at: String?
    let mine: Bool
}

struct SpotNotesOut: Codable {
    let spot_id: Int
    let notes: [SpotNote]
    let can_write: Bool
    let max_photos: Int
    let max_text: Int
}

struct MySessionPhoto: Codable, Identifiable {
    let id: Int
    let url: String
    let thumb_url: String?
    let started_at: String?
}

struct SpotNoteLike: Codable { let liked: Bool; let like_count: Int }

// Pegelstand (PEGELONLINE) und Wassertemperatur kamen bis 08.09.2026 nur in der PWA an — die
// Apps warfen sie beim Dekodieren weg und zeigten trotzdem den Titel „Wetter & Pegel".
struct SpotWeather: Codable {
    let weather: WeatherBlock?
    let pegel: Pegel?
    let water: WaterTemp?
}
/// Pegelstand einer Messstelle: Wert + Einheit, Trend (>0 steigend), Gewaesser/Station/km.
struct Pegel: Codable {
    let station: String?; let water: String?; let value: Double?
    let unit: String?; let timestamp: String?; let trend: Double?; let km: Double?
}
/// Wassertemperatur (Tageswerte einer Messstelle) samt Quellenangabe.
struct WaterTemp: Codable {
    let current: Double?; let min: Double?; let max: Double?
    let avg: Double?; let at: String?; let source: String?
}
struct WeatherBlock: Codable {
    let current: WxCurrent?
    let days: [WxDay]?
}
struct WxCurrent: Codable { let temp: Double?; let wind: Double?; let dir: Double?; let code: Int? }
struct WxDay: Codable {
    let date: String?; let code: Int?; let tmax: Double?; let tmin: Double?
    let wind_max: Double?; let dir: Double?
    // Boen und Niederschlag zeigt die PWA je Tag mit an; hier fehlten sie im Modell.
    let gust_max: Double?; let precip: Double?
}

// Bestenliste (GET /api/community/leaders) — je Metrik eine Rangliste.
struct LeaderEntry: Codable, Identifiable {
    let name: String?; let avatar_url: String?
    let sessions: Int?; let runs: Int?; let spots: Int?; let pumps: Int?
    let user_id: Int?   // Online-Punkt + Tipp aufs Profilbild (Server additiv seit 01.10.2026)
    var distance_m: Double? = nil; var time_s: Double? = nil   // On-Foil-Strecke/-Zeit (Server additiv seit 01.11.2026)
    var run_distance_m: Double? = nil; var run_time_s: Double? = nil   // bester einzelner Lauf
    var session_id: Int? = nil   // nur bei Einzellauf-Listen: Session des besten Laufs (Tippen oeffnet sie)
    var ride_total_m: Double? = nil   // ganze Fahrt (Wind/Paddeln, „Session gesamt")
    var sprint_100m_mps: Double? = nil; var sprint_60s_mps: Double? = nil   // fliegende 100 m / Minute, nur Pumpfoil/Foil Scoot (17.11.2026)
    var rank: Int? = nil   // nur in `me`: die eigene Stelle, wenn sie nicht unter den ersten 10 ist (01.11.2026)
    var land: String? = nil   // Nationalitaet (Flagge), nur wer sie selbst eingestellt hat (Server seit 02.11.2026)
    var id: String { (name ?? "") + (avatar_url ?? "") }
}
struct Leaders: Codable {
    var quellen: [String]? = nil   // Quellen der gezeigten Daten (server community.quellen), 05.11.2026
    let sessions: [LeaderEntry]?; let runs: [LeaderEntry]?; let spots: [LeaderEntry]?; let pumps: [LeaderEntry]?
    var distance: [LeaderEntry]? = nil; var time: [LeaderEntry]? = nil
    var run_distance: [LeaderEntry]? = nil; var run_time: [LeaderEntry]? = nil
    var ride_total: [LeaderEntry]? = nil   // nur Wind/Paddeln vorne (web LEADER_KINDS)
    var sprint_100m: [LeaderEntry]? = nil; var sprint_60s: [LeaderEntry]? = nil   // nur Pumpfoil/Foil Scoot (Server 17.11.2026)
    var me: [String: LeaderEntry?]? = nil   // eigene Zeile unter Platz 10 je Liste (Server additiv seit 01.11.2026)
    // Freunde unter Platz 10 je Liste, mit echtem Rang (Server additiv seit 04.12.2026, web 2fda0748a; aeltere Server ohne)
    var freunde: [String: [LeaderEntry]]? = nil
}

// Neueste Medien (GET /api/community/latest-photos) — Fotos + YouTube je Session.
struct MediaItem: Codable, Identifiable {
    let kind: String?
    let url: String?
    let youtube_url: String?
    let session_id: Int
    let name: String?
    let avatar_url: String?
    let spot: String?
    let caption: String?
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
    let user_id: Int?          // Besitzer (Server additiv seit 01.10.2026); die Kachel zeigt kein Profilbild
    let photo_id: Int?         // „Medium melden" (12.11.2026)
    let video_id: Int?
    var id: String {
        // Schrittweise und explizit typisiert: die Kombination aus ??-Kette, "+"-Verkettung und
        // Interpolation in EINEM Ausdruck ist der Fall, an dem der Swift-Solver exponentiell wird.
        let k: String = kind ?? ""
        let sid: String = String(session_id)
        let u: String = url ?? youtube_url ?? ""
        return k + sid + u
    }
}

struct ChatRoom: Codable, Identifiable {
    let scope: String
    let label: String
    let unread: Int
    let last_text: String
    var kind: String? = nil          // spot | dm | session
    var push: Bool? = nil            // abonniert (Push) → Glocke
    var other: DmOther? = nil        // nur bei dm
    // Letzte Nachricht hat Bilder -> Vorschau zeigt ein Kamera-Symbol (Server chat.py, 30.09.2026).
    // Bei einer Nachricht NUR aus Bildern ist `last_text` leer.
    var last_photo: Bool? = nil
    var id: String { scope }
}

struct DmOther: Codable {
    let id: Int
    let name: String?
    let avatar_url: String?
}

struct DmUser: Codable, Identifiable {
    let id: Int
    let display_name: String?
    let avatar_url: String?
}

struct TransferSessionBrief: Codable {
    let id: Int
    let place: String?
    let water: String?
    let started_at: String?
    let sport: String
    let foiling_time_s: Double?
}

// Session-Übertragung an einen anderen Nutzer (role: sender|recipient in for-session).
struct Transfer: Codable, Identifiable {
    let id: Int
    let status: String
    let created_at: String?
    let other: DmUser?
    let session: TransferSessionBrief?
    var role: String? = nil
}

// Ein Spot-Chat aus /api/chat/all-spots (zum Stöbern; jeder darf reinschauen).
struct SpotChat: Codable, Identifiable {
    let scope: String
    let label: String
    let messages: Int
    var id: String { scope }
}

struct DmOpen: Codable, Identifiable {
    let scope: String
    let other: DmOther
    let blocked: Bool
    var id: String { scope }
}

struct NewsBanner: Codable {
    let version: Int
    let enabled: Bool
    let texts: [String: String]
}

// Native Changelog-Seite (ChangelogView in ProfileView.swift, 12.10.2026, Nutzer-Meldung): dieselben
// zwei oeffentlichen Abrufe wie web/src/pages/Changelog.tsx. ALLES optional — der Server schickt
// z. B. `art`, `plattformen`, `rejected` nur, wenn es etwas gibt; ein Pflichtfeld liesse dann den
// ganzen Abruf scheitern.
struct ReleaseZeile: Codable {
    let name: String?
    let version: String?
    let note: String?
    let store_url: String?
    let items: [String]?
}

struct BekanntesProblem: Codable {
    let titel: String?
    let text: String?
    let note: String?
}

// Security-Reviews (29.10.2026) — GET /api/app/security-reviews, Quelle server/app/data/security_reviews.json.
// Nur was geaendert wurde (wie im Web, Changelog.tsx `SecurityReviews`). Alles optional.
struct SecurityReviews: Codable { let reviews: [SecurityReview]? }
struct SecurityReview: Codable {
    let datum: String
    let titel: String?
    let text: String?
    let punkte: [SecurityPunkt]?
}
struct SecurityPunkt: Codable { let bereich: String; let text: String? }

// Stand je Sportart (19.10.2026) — GET /api/app/sport-status, Quelle server/app/data/sportarten_stand.json.
struct SportStand: Codable {
    let stand: String?
    let status: [String: String]?
    let merkmale: [SportMerkmalName]?
    let sportarten: [SportStandSport]?
    // Fuer alle Sportarten gleich (19.10.2026): eigener Abschnitt ueber den Sportarten.
    let allgemein_titel: String?
    let allgemein: [SportStandMerkmal]?
}
struct SportMerkmalName: Codable { let id: String; let name: String? }
struct SportStandSport: Codable {
    let id: String
    let name: String?
    let gruppe: String?
    let merkmale: [SportStandMerkmal]?
}
struct SportStandMerkmal: Codable {
    let id: String
    let status: String?
    let text: String?
    let seit: String?
    var name: String? = nil   // nur im Abschnitt „All sports"
}

struct ReleaseStand: Codable {
    let live: [ReleaseZeile]?
    let review: [ReleaseZeile]?
    let rejected: [ReleaseZeile]?
    let next: [ReleaseZeile]?
    let ideen: [String]?
    let probleme: [BekanntesProblem]?
}

struct ChangelogPlattform: Codable {
    let name: String?
    let version: String?
}

struct ChangelogPunkt: Codable {
    let text: String?
    let img: String?
    let img_alt: String?
    let art: String?                 // "ereignis" = Schritt im Store-Lauf
    let plattformen: [ChangelogPlattform]?
}

struct ChangelogTag: Codable, Identifiable {
    let date: String
    let items: [ChangelogPunkt]?
    var id: String { date }
}

struct ChangelogAntwort: Codable {
    let days: [ChangelogTag]?
    let latest: String?
}

struct ChatMsg: Codable, Identifiable {
    let id: Int
    let user_id: Int
    let name: String?
    let avatar_url: String?
    let text: String
    let created_at: String?
    let mine: Bool
    let hidden: Bool
    // Daumen-hoch je Nachricht (Server: chat.py:_msg_out + POST /api/chat/{id}/like).
    let like_count: Int?
    let liked: Bool?
    // Angehaengte Bilder (30.09.2026; senden koennen vorerst nur Admins, sehen alle). `var` mit
    // Vorgabe, damit der Memberwise-Init ohne das Feld weiter geht und Decodable es liest.
    var photos: [ChatPhoto]? = nil
    // Antwort auf eine andere Nachricht (Server seit 13.10.2026, chat.py `_zitate`): kurzes Zitat des
    // Originals; `missing` = geloescht/ausgeblendet. Aeltere Server liefern das Feld nicht.
    var reply_to: ChatQuote? = nil
}

struct ChatQuote: Codable, Hashable {
    let id: Int
    let missing: Bool?
    let user_id: Int?
    let name: String?
    let text: String?
    let photo: Bool?
}

/// Ein Bild an einer Chat-Nachricht (Server chat.py `_photos_for`): `url` = volles Bild,
/// `thumb_url` = Vorschaubild fuer den Stapel in der Nachricht.
struct ChatPhoto: Codable, Identifiable, Hashable {
    let id: Int
    let url: String
    let thumb_url: String?
}

struct Foil: Codable, Identifiable {
    let id: Int
    let brand: String
    let model: String
    let size: String
    let span_cm: Double
    let area_cm2: Double
    // Optional: die Profildicke darf serverseitig eine Luecke sein (die meisten Hersteller
    // veroeffentlichen sie nicht). Aktuell liefert der Server dafuer 0, aber ein nicht-optionales
    // Double wuerde bei einem spaeteren `null` die GANZE Katalog-Antwort unlesbar machen.
    let thickness_mm: Double?
    let thickness_estimated: Bool?
    // Fläche/Spannweite sind ABGELEITET, nicht vom Hersteller abgeschrieben (Katalog-Kennzeichen).
    // Wiegt schwerer als die geschätzte Dicke: an beiden hängt die ganze Leistungsrechnung.
    let specs_estimated: Bool?
    let aspect_ratio: Double?
    // Zweitbezeichnungen („|"-getrennt), NUR fuer die Suche, nicht zum Anzeigen (wie im Web).
    var aliases: String? = nil
}

struct SessionPhoto: Codable, Identifiable {
    let id: Int
    let url: String
}

// Mehrere YouTube-Videos pro Session (wie Fotos); sessions.youtube_url = nur noch erstes Video.
struct SessionVideo: Codable, Identifiable {
    let id: Int
    let youtube_url: String
}

struct SessionLabel: Codable, Identifiable {
    let id: Int
    let t_start_ms: Int
    let t_end_ms: Int
    let label: String   // pump | glide | not_foiling
}

// Die Kennzahlen einer Foil-Stats-Zeile — gleich fuer Pumpfoil und die Scooter-Zweitzeile (18.11.2026).
protocol FoilKennzahlen {
    var sessions: Int { get }
    var users: Int { get }
    var avg_speed_kmh: Double? { get }
    var meters_per_pump: Double? { get }
    var best_distance_m: Double? { get }
    var best_duration_s: Double? { get }
    var avg_pump_hz: Double? { get }
    var laeufe: Int? { get }
}

struct FoilStatScoot: Codable, FoilKennzahlen {
    let sessions: Int
    let users: Int
    let avg_speed_kmh: Double?
    let meters_per_pump: Double?
    let best_distance_m: Double?
    let best_duration_s: Double?
    let avg_pump_hz: Double?
    var laeufe: Int? = nil
}

struct FoilStat: Codable, Identifiable, FoilKennzahlen {
    let foil_id: Int
    let brand: String
    let model: String
    let size: String
    let aspect_ratio: Double?
    var sessions: Int
    let users: Int
    let avg_speed_kmh: Double?
    let meters_per_pump: Double?
    let best_distance_m: Double?
    let best_duration_s: Double?   // laengster Einzellauf auf diesem Foil (Server ab 30.08.)
    let avg_pump_hz: Double?
    var laeufe: Int? = nil   // nur mit Lauf-Filter (18.11.2026): so viele Laeufe stecken in den Zahlen
    var scoot: FoilStatScoot? = nil   // nur mit mitScoot: Kennzahlen aus Foil-Scoot-Sessions (18.11.2026)
    // Low End (web colLowEnd): langsamstes Tempo, aus dem man wieder herauskommt; nil = zu wenige Daten (dann Fahrer/Laeufe zeigen)
    var low_end_kmh: Double? = nil
    var low_end_fahrer: Int? = nil
    var low_end_laeufe: Int? = nil
    var id: Int { foil_id }
}

// Uhren-Statistik (GET /api/community/watch-stats) — Community-Aggregat je Uhr-Modell.
// Uhren-Auswertung (Server: appmeta.watch_quality, Snapshot aus scripts/uhren-qualitaet.py):
// was die Geraete bei uns wirklich abliefern. Oeffentlich, kein Token noetig.
// `stand` ist das Datum des Snapshots -- die Ansicht zeigt es an, weil neu gerechnet wird
// nur alle paar Wochen.
struct WatchQualityModel: Codable, Identifiable {
    let plattform: String
    let modell: String
    let sessions: Int
    let nutzer: Int
    let accel_hz: Double?
    let gps_only: Double?
    let guete_gut: Double?      // nur Garmin: Anteil "GOOD"
    let hacc_m: Double?         // nur Apple/Wear/Handy: Meter
    let puls_wechsel: Double?
    let ortung_steht: Double?   // % eingefrorene Punkte in Fahrt
    // 15.11.2026: Weg ("app" | "gc" = Garmin-Connect-Import), % ganz angekommener Sessions, % mit Beschleunigung >= 15 Hz.
    let weg: String?
    let vollstaendig: Double?
    let mit_accel: Double?
    let laengste_accel_s: Double?   // 21.11.2026: laengste vollstaendige Session mit Bewegungsdaten (web 7ea40a5b)
    var id: String { plattform + modell + (weg ?? "app") }
}

struct WatchQuality: Codable {
    let stand: String
    let sessions: Int?
    let stunden: Int?
    let modelle: [WatchQualityModel]
    let modelle_konto: [WatchQualityModel]?   // Garmin-Connect-Importe getrennt (alte Apps lesen nur `modelle`)
}

struct WatchStat: Codable, Identifiable {
    let watch: String
    let sessions: Int
    let users: Int
    let foiling_km: Double?
    let avg_speed_kmh: Double?
    let best_distance_m: Double?
    let best_speed_kmh: Double?
    let avg_pump_hz: Double?
    var id: String { watch }
}

// GeoJSON-Feature des Tracks: LineString-Koordinaten [lon,lat] + 3-s-Speed je Punkt.
struct TrackGeo: Codable {
    struct Geometry: Codable { let coordinates: [[Double]] }
    struct Properties: Codable {
        let speeds_mps: [Double]?
        let speeds: [String: [Double]]?   // Glättungsfenster {"1","3","5"}
        let hr: [Int?]?
        let pump_hz: [Double?]?
    }
    let geometry: Geometry
    let properties: Properties?
}

// Foiling-Lauf: Index-Bereich in track_geojson.coordinates + Lauf-Kennzahlen.
struct Segment: Codable {
    let i_start: Int
    let i_end: Int
    let distance_m: Double?
    let duration_s: Double?
    let avg_speed_mps: Double?
    let max_speed_mps: Double?
    let pumps: Int?
    let pump_idx: [Int]?
    // Gleitphasen [Start-Index, End-Index, Dauer s, Start-ms] (Server seit 03.10.2026) — die Karte
    // kann sie einblenden wie die PWA.
    var glides: [[Double]]? = nil
    // pg-1 je Lauf (Server: `pg_*` neben den alten Werten, s. server app/pumpgleit_anzeige.py) — nur fuer die
    // Tempo-Verteilung in den Session-Details (web lib/tempoHist.ts): Gleiten zaehlt nur aus pg-1, gleiches Format wie `glides`.
    var pg_pumps: Double? = nil
    var pg_glides: [[Double]]? = nil
    let avg_pump_hz: Double?
    let longest_glide_s: Double?
    // Ab hier: Felder, die der Server schon immer liefert, die iOS aber nicht gelesen hat —
    // deshalb fehlten sieben der dreizehn Spalten der PWA-Lauf-Tabelle (Jans Meldung 18.08.).
    let min_speed_mps: Double?
    let max_pump_hz: Double?
    let min_pump_hz: Double?
    // Startzeit des Laufs, ms ab Session-Start (docs/DATA-PIPELINE.md: auf den Trim re-based).
    let t_start_ms: Double?
    // ECHTE Session-Zeit des Laufs (ohne Trim-Rebase) — nur damit laesst sich aus einem Lauf eine
    // UHRZEIT machen: `started_at + t_start_session_ms`. `t_start_ms` kann das NICHT, es ist auf
    // den Trim verschoben. Das synchrone Abspielen haengt daran (s. SyncPlayback.swift).
    let t_start_session_ms: Double?
    let t_end_session_ms: Double?
    /// Takt laut Uhr in 1/min (Suunto/SuuntoPlus `cadence`, 16.11.2026) — Angabe der Uhr, keine eigene Erkennung.
    var uhr_takt_min: Double? = nil
    // FERTIGE Uhrzeit des Laufs: ms ab `started_at` in WANDUHR-Zeit, Trim UND Pausen sind darin
    // schon verrechnet (der Server rechnet das, s. server/app/clockmap.py). Damit hoert das
    // Selbstrechnen auf — `t_start_ms` dafuer zu nehmen war falsch (Befund 10.09.2026).
    let t_start_clock_ms: Double?
    let t_end_clock_ms: Double?
    // Geglaettete Spitzen/Tiefstwerte je Fenster (1/3/5 s) — dieselbe Quelle wie der
    // Fenster-Umschalter der Detailansicht.
    let max_1s: Double?
    let max_3s: Double?
    let max_5s: Double?
    let min_1s: Double?
    let min_3s: Double?
    let min_5s: Double?
    // Ski/Snowboard alpin (Gruppe schnee, server analysis/schwung.py, 02./05.12.2026): Schwuenge je Fahrt — Anzahl gesamt/links/
    // rechts, Quer-g (GPS), Radius, Rhythmus und LAST in g MIT Schwerkraft (>= 1); `sw_acc_*` aus der Beschleunigung, wenn die Uhr
    // sie lieferte (dann bevorzugt). Fehlen bei allen anderen Sportarten.
    var sw_n: Int? = nil
    var sw_l: Int? = nil
    var sw_r: Int? = nil
    var sw_g_max: Double? = nil
    var sw_g_mittel: Double? = nil
    var sw_radius_m: Double? = nil
    var sw_dauer_s: Double? = nil
    var sw_pro_min: Double? = nil
    var sw_last_max: Double? = nil
    var sw_last_mittel: Double? = nil
    var sw_acc_max: Double? = nil
    var sw_acc_mittel: Double? = nil
    /// Mittlerer Puls der Erkennung je Lauf — Rueckfall, wenn die Spur keinen Puls je Punkt traegt (web hrAvgSchnee).
    var v2_hr_bpm: Double? = nil
    /// Hoehenmeter je Abfahrt (Baustein schwung_003, 05.12.2026): bergab in m, Gefaelle in % (hm_ab / Laufstrecke), hoechster
    /// und tiefster Punkt. Nur wenn die Datei Hoehe traegt.
    var sw_hm_ab: Int? = nil
    var sw_gefaelle_pct: Double? = nil
    var sw_hoehe_oben: Int? = nil
    var sw_hoehe_unten: Int? = nil
    /// Art des Laufs (LaufArt.swift): "auf" = Aufstieg einer Skitour, "seil" = Serie beim Seilspringen, sonst nil.
    var art: String? = nil
    var hm: Double? = nil              // Aufstieg: Hoehenmeter, je Stunde, Steigung in %
    var hm_h: Double? = nil
    var steigung_pct: Double? = nil
    var spruenge: Int? = nil           // Serie: Spruenge, Takt (1/min), Puls
    var takt_min: Double? = nil
    var hr_avg: Double? = nil
    var hr_max: Double? = nil

    /// Last je Fahrt: Beschleunigung vor GPS (web/Server-Vorgabe 05.12.2026).
    var swLastMax: Double? { sw_acc_max ?? sw_last_max }
    var swLastMittel: Double? { sw_acc_mittel ?? sw_last_mittel }

    /// Wert je Fenster mit Rueckfall auf den ungeglaetteten Wert — genau wie `val()` in der PWA.
    func fenster(_ win: Int, _ art: String) -> Double? {
        let w: Double?
        switch (art, win) {
        case ("max", 1): w = max_1s
        case ("max", 3): w = max_3s
        case ("max", 5): w = max_5s
        case ("min", 1): w = min_1s
        case ("min", 3): w = min_3s
        case ("min", 5): w = min_5s
        default: w = nil
        }
        return w ?? (art == "max" ? max_speed_mps : min_speed_mps)
    }
}

// Tages-Gruppe (ein Nutzer, ein Tag) aus /api/community/sessions-grouped. count==1 -> normale
// Karte; count>=2 -> Akkordeon. Stats = Tages-Summen (Speed = Maximum).
struct CommunityGroup: Codable, Identifiable {
    let user_id: Int
    let name: String?
    let avatar_url: String?
    let date: String
    let spot: String?
    let tz: String?
    let count: Int
    let foiling_km: Double
    let foiling_time_s: Double
    let pump_count: Int
    let max_speed_mps: Double?
    let track_previews: [String]?
    let sessions: [CommunityItem]
    var id: String { "\(user_id)-\(date)" }
}

// Oeffentliche Foiler-Seite EINES Nutzers (GET /api/community/foiler/{id}, PWA Foiler.tsx).
// Welche Bloecke da sind, entscheidet der SERVER anhand der Schalter des Nutzers — fehlt ein Feld,
// wird es nicht gezeigt. Darum ist hier fast alles optional.
/// Team auf der Profilseite (05.11.2026): nur freigegebene, mit dem freigegebenen Namen.
struct FoilerTeam: Decodable {
    let slug: String
    let name: String
    let logo_url: String?
    let farbe: String?
    let land: String?
}

/// Event-Abzeichen (Server teams.abzeichen): ein Platz 1–3 in einer Event-Bestenliste. `sportart` seit 09.11.2026,
/// gemischte Listen als "pumpfoil+foilscoot".
struct TeamAbzeichen: Decodable {
    let rang: Int
    let event: String
    let team: String
    let team_slug: String
    let farbe: String?
    let kennzahl: String
    let wert: Double?
    let datum: String
    var global: Bool? = nil
    var event_id: Int? = nil
    var sportart: String? = nil
}

struct FoilerSupporter: Decodable {
    let stufe: Int
    let tage_jahr: Int?
}

struct FoilerProfil: Decodable {
    let id: Int
    let name: String?
    let avatar_url: String?
    let ich: Bool
    let aus: Bool                 // Seite abgeschaltet — liefert der Server nur dem Besitzer
    let zeigt: FoilerZeigt
    let seit: String?             // "YYYY-MM-DD"
    let homespot: String?
    let homespot_id: Int?
    let uhren: [String]?
    let land: String?             // Nationalitaet (ISO-Code), 05.11.2026
    let teams: [FoilerTeam]?      // Teams mit freigegebenem Auftritt, 05.11.2026
    var team_abzeichen: [TeamAbzeichen]? = nil   // Event-Abzeichen, Plaetze 1–3 (web Foiler.tsx, 09.11.2026)
    let supporter: FoilerSupporter?   // Supporter-Badge (23.10.2026), nur wenn gerade sichtbar
    let kanal: String?            // freigegebener YouTube-Kanal
    let foils: [FoilerFoil]?
    let rekorde: OverallStats?    // eigene Rekorde + Summen, fest 12 Monate
    var sport_rekorde: [SportRekordeZeile]? = nil   // Bestwerte je Sportart (20.10.2026), gleiches Zeitfenster
    let medien: [FoilerMedium]?
    let spot_notizen: [FoilerSpotNotiz]?
    let titel: [FoilerTitel]?
    let spot_titel: [FoilerSpotTitel]?
    let sessions: [SessionSummary]?   // die letzten FUENF (Grenze zieht der Server)
    // Freunde (15.10.2026): mein Stand zu ihm ("freund" | "angefragt" | "eingehend" | nil), ob eine
    // Anfrage ueberhaupt geht, und das Gewicht — das liefert der Server nur Freunden und mir selbst.
    var freundschaft: String? = nil
    var freundschaft_moeglich: Bool? = nil
    var gewicht_kg: Double? = nil
    // Vorschau „alle" der eigenen, abgeschalteten Seite (als=alle): andere bekaemen ein 404, der Server sagt es nur.
    var vorschau_ausgeblendet: Bool? = nil
}

// Freunde-Liste (GET /api/friends). `seit` nur bei Freunden, `am` nur bei Anfragen, `spot_id`/
// `spot` nur bei „gerade am Pumpen".
struct FreundKurz: Decodable, Identifiable {
    let user_id: Int
    let name: String?
    let avatar_url: String?
    var seit: String? = nil
    var am: String? = nil
    var spot_id: Int? = nil
    var spot: String? = nil
    var id: Int { user_id }
}

struct FreundeListe: Decodable {
    var freunde: [FreundKurz] = []
    var eingehend: [FreundKurz] = []
    var ausgehend: [FreundKurz] = []
    var aktiv: [FreundKurz] = []
}

struct FoilerZeigt: Decodable {
    let join: Bool?; let watch: Bool?; let foil: Bool?; let homespot: Bool?; let records: Bool?
    let media: Bool?; let spots: Bool?; let sessions: Bool?; let titles: Bool?; let channel: Bool?
}

struct FoilerFoil: Decodable {
    let brand: String?
    let model: String?
    let size: String?
}

struct FoilerMedium: Decodable {
    let kind: String              // photo | video
    let url: String?
    let thumb_url: String?
    let youtube_url: String?
    let session_id: Int
    let started_at: String?
}

struct FoilerSpotNotiz: Decodable {
    let spot_id: Int
    let name: String
    let area_name: String?
}

// Ein Rekord, den er AKTUELL community-weit haelt. basis: "accel" = unter Aufnahmen MIT
// Bewegungssensor, "gps" = unter denen ohne — zwei Zeilen, jede vergleicht Gleiches mit Gleichem.
struct FoilerTitel: Decodable {
    let metric: String
    let value: Double
    let basis: String
    let started_at: String?
    let spot: String?
    let session_id: Int?
}

struct FoilerSpotTitel: Decodable {
    let metric: String
    let value: Double
    let spot_id: Int
    let spot: String?
    let started_at: String?
    let session_id: Int?
    let allein: Bool?             // einziger Fahrer am Spot -> haelt zwangslaeufig alles
}

// Home-Stats (persönlich): Start-Erfolgsquote + Carve-Anzahl je Zeitfenster.
struct StartSuccess: Codable {
    let threshold_m: Int
    let windows: [String: SSWindow]
}
struct SSWindow: Codable { let total: Int; let success: Int; let failed: Int; let rate: Int? }
struct CarveStats: Codable { let windows: [String: CarveWin] }

/// Jahresbilanz je Sportart (19.10.2026, GET /api/sessions/jahresbilanz)
struct BilanzSport: Codable { let sport: String; let sessions: Int; let stunden: Double; let km: Double; let foil_km: Double }
struct BilanzJahr: Codable { let jahr: Int; let sportarten: [BilanzSport] }
struct Jahresbilanz: Codable { let jahre: [BilanzJahr] }
/// Wenden/Halsen auf dem Foil je Monat (19.10.2026, GET /api/sessions/manoever-verlauf)
struct ManoeverMonat: Codable { let monat: String; let sessions: Int; let wende_durch: Int; let wende: Int; let halse_durch: Int; let halse: Int }
struct ManoeverVerlauf: Codable { let monate: [ManoeverMonat] }
struct CarveWin: Codable { let s: Int; let m: Int; let l: Int }

// Carve-Erkennung (GET /api/sessions/:id/carves) — nur Anzeige, nicht in Rekorde/Stats.
// Ein Startversuch fuer die Karte (GET /api/sessions/{id}/attempts): fertige Punkte statt
// Indizes — Versuche VOR dem Zuschnitt haben im getrimmten Track gar keinen Index, und
// aussortierte Bereiche verschieben ihn. `outside_trim` = liegt ausserhalb des ausgewerteten
// Bereichs, zaehlt also in keiner Statistik der Session mit.
struct AttemptLine: Decodable {
    var points: [[Double]] = []          // [[lat, lon], …]
    var t_start_ms: Double = 0
    var distance_m: Double = 0
    var duration_s: Double = 0
    var avg_speed_mps: Double = 0
    var outside_trim: Bool = false
}
struct AttemptsAntwort: Decodable { var attempts: [AttemptLine] = [] }

// GET /api/sessions/{id}/track-times: ECHTE Session-ms je Punkt der Kartenspur (nur mit Konto).
// Quelle fuer den Pulsabfall nach dem Lauf; nur brauchbar, wenn gleich lang wie die Koordinaten.
struct TrackTimes: Decodable { var t_ms: [Int] = [] }

// Wind am Spot (GET /api/sessions/{id}/wind, Open-Meteo-Modell) und Wenden/Halsen
// (GET /api/sessions/{id}/manoever, nur Anzeige) — 19.10.2026, nur Wind-Sportarten.
struct WindMittel: Codable {
    let kmh_min: Double
    let kmh_max: Double
    let kmh_mittel: Double?
    let richtung: Int
    let boeen_max_kmh: Double?
}
struct SessionWindInfo: Codable { let quelle: String?; let mittel: WindMittel?; let vorhersage: Bool? }   // vorhersage: teils noch Vorhersage (19.10.2026)
/// Tempo je Windstaerke (19.10.2026): derselbe Fahrer bei aehnlichem Wind
struct WindVergleich: Codable { let wind_von: Int; let wind_bis: Int; let sessions: Int; let foil_kmh_mittel: Double; let foil_kmh: Double }
struct SessionWindAntwort: Codable { let wind: SessionWindInfo?; let vergleich: WindVergleich? }
struct Manoever: Codable { let i: Int; let typ: String; let durch: Bool }
struct ManoeverZahl: Codable { let durch: Int; let ab: Int }
struct ManoeverZahlen: Codable { let wende: ManoeverZahl; let halse: ManoeverZahl; var max_je_lauf: Int? = nil }
/// Hoehe laufen (19.10.2026): VMG zum Wind aus Spur + Modellwind (server app/manoever.hoehe).
struct Hoehe: Codable {
    let vmg_max_kmh: Double
    let vmg_mittel_kmh: Double?
    let am_wind_anteil: Double?
    let hoehe_m: Int
    let winkel_med: Int?
}
// Wake thief: Welle gegen gepumpt (GET /api/sessions/{id}/welle-pumpen, 20.10.2026; server/app/welle_pumpen.py).
struct WellePumpen: Codable {
    let welle_s: Int
    let welle_m: Int
    let gepumpt_s: Int
    let gepumpt_m: Int
    let pumps: Int
    let pumps_pro_min: Int?
    let laengste_welle_s: Int
    let linien: [[[Double]]]?
}

// Surffoil (Welle): erkannte Wellen + Kurven fuer die Karte (GET /api/sessions/{id}/welle-ozean, nur surf_wave, 28.11.2026;
// server/app/welle_ozean.py). Zeiten in Session-ms wie die Spur-Zeiten; `linien` [[lat,lon],…] (Roh-GPS).
struct WelleOzean: Codable {
    var linien: [[[Double]]]? = nil
    var wellen: [OzeanWelle]? = nil
    var kurven_liste: [WellenKurve]? = nil
}
struct OzeanWelle: Codable {
    let lauf: Int?
    let t0_ms: Double
    let dauer_s: Double
}
/// typ: "bottom" | "cutback" | "kurve"; winkel in Grad.
struct WellenKurve: Codable {
    let typ: String
    let lat: Double
    let lon: Double
    let t_ms: Double
    let winkel: Double?
}

// Paddelschlaege + Paddle-up-Versuche (SUP, GET /api/sessions/{id}/paddel, 20.10.2026; server/app/paddel.py).
struct PaddelVersuch: Codable {
    let t_ms: Int
    let sprint_s: Double?
    let schlaege: Int
    let ergebnis: String
    let foil_s: Double?
    let linie: [[Double]]?
    let schlag_pkt: [[Double]]?
}
struct PaddelAntwort: Codable {
    let schlaege: Int
    let schlaege_pro_min: Int?
    let auf_foil: Int
    let kurz: Int
    let versuche: [PaddelVersuch]
    let schlag_pkt: [[Double]]?
    let m_pro_schlag: Double?   // Strecke pro Schlag in m (SUP ohne Foil, 25.10.2026)
}

struct ManoeverAntwort: Codable { let items: [Manoever]?; let zahlen: ManoeverZahlen?; let hoehe: Hoehe?; let fahrten: [ManoeverFahrt]? }
/// Je Fahrt (20.10.2026), zugeordnet ueber t_start_ms wie in sport_zahlen.fahrten.
struct ManoeverFahrt: Codable {
    let t_start_ms: Int
    let wende_durch: Int; let wende: Int; let halse_durch: Int; let halse: Int
    let hoehe_m: Double?; let vmg_max_kmh: Double?; let wind_kmh: Double?
}

struct CarveData: Codable {
    var g: [Double] = []                 // Kurvenlage-g je Track-Punkt (grobe Färbung)
    var carves: [Carve] = []
    var arcs: [[[Double]]] = []          // je Carve eine 25-Hz-Polylinie: Punkte [lat,lon,g]
    var counts: CarveCounts = CarveCounts()
    var last: [Double]? = nil            // nur Schnee: Last in g je Track-Punkt (0 ausserhalb der Laeufe)
}
struct Carve: Codable {
    var peak_g: Double = 0; var rot: Double = 0; var dir: String = ""; var bucket: String = ""
    var i0: Int? = nil; var i1: Int? = nil                      // Track-Indizes
    var radius_m: Double? = nil                                  // nur Schnee
    var acc_max: Double? = nil; var last_g_max: Double? = nil    // Last inkl. Schwerkraft, wenn der Server sie kennt
}
struct CarveCounts: Codable { var s: Int = 0; var m: Int = 0; var l: Int = 0 }

struct Analysis: Codable {
    let total_distance_m: Double?
    let foiling_distance_m: Double?
    let foiling_time_s: Double?
    let max_speed_mps: Double?
    let pump_count: Int?
    let avg_cadence_hz: Double?
    let metrics: Metrics?
    let track_geojson: TrackGeo?
    var segments: [Segment]?     // var: Aufstiege/Serien kommen beim Laden dazu (LaufArt.swift)
    // Zahl der Startversuche (attempts-Preset, reines GPS: >= 2 s ueber ~8 km/h). nil = keine
    // Daten -> die Kachel zeigt dann wie frueher nur die Laufzahl.
    let start_attempts: Int?
    // Laeufe + laengster Lauf: NUR fuer die Kachel-Auswahl im Teilen-Dialog. Der Server schickt
    // sie seit 18.09.2026 mit (AnalysisOut) — vorher konnte KEIN Client die beiden anbieten.
    let num_runs: Int?
    let best_distance_m: Double?
    // Zusatzzahlen je Sportart (19.10.2026, server/app/sportzahlen.py), nur Wind/Motor.
    var sport_zahlen: SportZahlen? = nil
    // Fliegende Sprints (11.11.2026, server _sprints_out): je Kennzahl bester Wert, Lauf und Lage des Fensters —
    // fuer die Hervorhebung, wenn man aus einer Sprint-Bestenliste kommt. Nur Detailansicht.
    var sprints: SessionSprints? = nil
}

/// `analysis.sprints` (web f8927f95): `best` m/s, `lauf` Index der normalen Laeufe, `fenster` [Start-ms, Ende-ms] in
/// Session-ms (wie `t_start_session_ms` der Segmente). Je Kennzahl ("sprint_100m" …); fehlende Teile = leer.
struct SessionSprints: Codable {
    var best: [String: Double]? = nil
    var lauf: [String: Int]? = nil
    var fenster: [String: [Double]]? = nil
    /// Je Lauf (Index wie die Segmente, sprint-VERSION 5, 16.11.2026): Werte und Fenster je Kennzahl; null je Lauf ohne.
    var laeufe: [[String: Double]?]? = nil
    var laeufe_fenster: [[String: [Double]]?]? = nil
    /// Rechenfassung (18.11.2026): 7 = Mischstrecke ab 18.11. 07:00 UTC, 6 und aelter = nur Uhr-Tempo.
    var v: Int? = nil
}

/// Event, fuer das diese Session zaehlt (server teams.session_events, 16.11.2026): laufbezogene Kategorien des Events,
/// Laufstarts der zaehlenden Laeufe und die Plaetze dieser Session.
struct SessionEvent: Codable, Identifiable {
    struct Platz: Codable {
        let kennzahl: String
        var sportart: String? = nil
        let rang: Int
        var run_idx: Int? = nil
    }
    let id: Int
    let titel: String
    let team_slug: String
    var global: Bool? = nil
    var status: String? = nil
    var kategorien: [String]? = nil
    var laeufe_ms: [Double]? = nil
    var plaetze: [Platz]? = nil
}

struct Fahrt: Codable {
    let laeufe: Int; let dauer_s: Double; let strecke_m: Double; let foil_m: Double
    // nur Downwind (19.10.2026): Luftlinie A->B, Tempo darauf, Anteil auf dem Foil
    let ab_m: Double?; let ab_kmh: Double?; let foil_anteil: Double?
    let t_start_ms: Int?
    // nur Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km der Fahrt
    var schnellste_1000: DwBest? = nil
    var schnellste_10000: DwBest? = nil
}
/// Downwind (12.12.2026, server/app/sportzahlen.py `_schnellste`): bestes Fenster ueber eine feste Strecke.
struct DwBest: Codable {
    let s: Double; let kmh: Double
}
/// nur Wave (19.10.2026): jeder Lauf ist eine Welle
struct Wellen: Codable {
    let anzahl: Int; let laengste_s: Double; let laengste_m: Double; let reiten_s: Double; let paddeln_s: Double?
    // Surffoil (Welle, 28.11.2026, server/app/welle_ozean.py, web 6e92ddd1): Wellen innerhalb der Laeufe, nur mit
    // quelle == "wellen". Alles optional — aeltere Auswertungen liefern nur die fuenf Felder oben.
    var quelle: String? = nil
    var verbunden_max: Int? = nil
    var vmax_kmh: Double? = nil
    var wellentempo_kmh: Double? = nil
    var rauspumpen_s: Double? = nil
    var anteil: Double? = nil
    var pumps_raus: Int? = nil
    var kurven: Int? = nil
    var bottom_turns: Int? = nil
    var cutbacks: Int? = nil
}
struct SportZahlen: Codable {
    let fahrzeit_s: Double?
    let tempo_kmh: Double?
    var tempo_max_kmh: Double? = nil   // SUP: Hoechsttempo der ganzen Fahrt (08.12.2026)
    let foil_anteil: Double?
    let fahrten: [Fahrt]?
    let wellen: Wellen?
    var schnellste: [String: DwBest]? = nil   // Downwind (12.12.2026): "1000" / "10000"
}

// Session-weite Kennzahlen (metrics_json) — Basis für den Stats-Block in der Liste.
// Numerische Felder bewusst Double? (toleriert Int/Float aus dem JSON, kein Decode-Bruch).
struct AccelAbdeckung: Codable {
    let hz: Double?
    let anteil: Double?
}

struct Metrics: Codable {
    let num_segments: Int?
    let avg_speed_mps: Double?
    let max_speed_mps: Double?
    let avg_pump_hz: Double?
    let avg_hr: Double?
    /// Ø Puls nur ueber die Laeufe (Server-Cache hr_foil_json, 01.11.2026) — Hauptzahl in Detail und Liste,
    /// `avg_hr` (mit den Pausen am Ufer) steht daneben klein als „gesamt". Fehlt ohne Laeufe/Puls.
    var avg_hr_foil: Double? = nil
    /// Takt laut Uhr in 1/min (Suunto/SuuntoPlus, 16.11.2026); nur Foil-Sportarten, nur wenn die Uhr ihn aufzeichnet.
    var uhr_takt_min: Double? = nil
    let max_hr: Double?
    let farthest_segment_m: Double?
    let longest_segment_s: Double?
    // Fremdkraft-Vorschläge der Erkennung v2 (Server: detect_v2._fremdkraft_laeufe) — abgetrennte
    // Läufe mit Boot/Auto/Motor-Verdacht. Optional, damit alte Antworten weiter dekodieren.
    let fremdkraft_laeufe: [PoweredRun]?
    // Woher die Laeufe kommen: "model" = aus den Beschleunigungsdaten, "gps_only" = nur GPS
    // (dann gibt es keine Pumps und keine Kadenz). accel_hz_effective = die WIRKLICH gemessene
    // Rate; bei FR55 & Co. liegt sie unter der angeforderten und reicht dem Modell nicht.
    let detection: String?
    let accel_hz_effective: Double?
    /// Nur bei verdaechtig niedriger Durchschnittsrate (Server seit 06.12.2026): hz = Rate, solange der
    /// Sensor lief; anteil = 0..1 der Foil-Zeit mit Daten. anteil < 0.9 -> Uhr hat den Sensor pausiert.
    var accel_abdeckung: AccelAbdeckung? = nil
    /// "board" = Handy am Brett: Laeufe absichtlich per GPS, Pumps trotzdem aus dem Accel — dann ist
    /// „gps_only" KEIN Mangel und der Nur-GPS-Hinweis falsch (PWA seit 03.10.2026).
    let model_skipped: String?
    /// Das Geraet hat immer wieder dieselbe gespeicherte Position gemeldet statt neu zu messen.
    let gps_frozen: Bool?
    // Ski/Snowboard alpin (Schnee-Fassung 002, 05.12.2026): Abfahrten ohne Liftfahrten, die erkannten Liftfahrten und die
    // Schwuenge der ganzen Session. Fehlen bei allen anderen Sportarten.
    var abfahrten: Int? = nil
    var lifte: [Liftfahrt]? = nil
    var schwuenge: SchwungZahlen? = nil
    /// Hoehenmeter der Session (metrics.hoehe, schwung_003) — fehlt ganz, wenn die Datei keine Hoehe traegt.
    var hoehe: HoehenZahlen? = nil
    /// Skitour (25.12.2026) und Seilspringen (26.12.2026), s. LaufArt.swift
    var aufstieg: AufstiegZahlen? = nil
    var seil: SeilZahlen? = nil
}

/// metrics.hoehe: `ab` = Hoehenmeter bergab auf den Abfahrten, `ab_gesamt` = bergab insgesamt, `auf` = bergauf (Lift),
/// `max`/`min` = hoechster/tiefster Punkt in m, `quelle` z. B. "datei".
struct HoehenZahlen: Codable {
    var ab: Int? = nil
    var ab_gesamt: Int? = nil
    var auf: Int? = nil
    var max: Int? = nil
    var min: Int? = nil
    var quelle: String? = nil
}

/// Eine erkannte Liftfahrt (metrics.lifte) — zaehlt nicht als Abfahrt.
struct Liftfahrt: Codable {
    var t_start_ms: Double? = nil
    var t_end_ms: Double? = nil
    var dauer_s: Double? = nil
    var distanz_m: Double? = nil
    var kmh: Double? = nil
}

/// Schwuenge der Session (metrics.schwuenge, analysis/schwung.py). Last = Kraft in g MIT Schwerkraft (>= 1);
/// `acc_*` aus der Beschleunigung, wenn vorhanden, sonst `last_*` aus dem GPS.
struct SchwungZahlen: Codable {
    var n: Int? = nil
    var l: Int? = nil
    var r: Int? = nil
    var g_max: Double? = nil
    var g_mittel: Double? = nil
    var radius_m: Double? = nil
    var pro_min: Double? = nil
    var last_max: Double? = nil
    var last_mittel: Double? = nil
    var acc_max: Double? = nil
    var acc_mittel: Double? = nil
}

// Ein Fremdkraft-Vorschlag (analysis.metrics["fremdkraft_laeufe"]): langer Lauf ohne Puls-Antwort.
// Das Server-Feld `grund` (deutscher Admin-Klartext) wird bewusst NICHT dekodiert — der
// Anzeigetext wird lokalisiert aus den Messwerten gebaut (v2.sepWhy*), genau wie in der PWA.
struct PoweredRun: Codable {
    let t_start_ms: Int?
    let t_end_ms: Int?
    let dauer_s: Double?
    let kmh: Double?
    let puls_antwort_bpm: Double?
    // "v3" = vom Erkennungsmodell aussortiert (Erkennung v3, 30.09.2026) statt Fremdkraft-Verdacht;
    // "fahrt" = Autofahrt; "tempo" = zu schnell fuer die Sportart (25.10.2026, Grenze in grenze_kmh).
    let quelle: String?
    let grenze_kmh: Double?
}

// Begründung der automatischen Sportart-Erkennung (Server: sessions._sport_auto, nur Besitzer und
// nur solange sport_source == "auto" gilt). `grund` ist deutscher Admin-Klartext und wird deshalb
// gar nicht erst dekodiert — der Warum-Text entsteht IN DER APP aus den Merkmalen (cls.autoWhy*).
struct SportAuto: Codable {
    let hinweis: String?           // auto.motor | auto.unklar
    let merkmale: SportAutoMerkmale?
}

struct SportAutoMerkmale: Codable {
    let laengster_lauf_s: Double?
    let tempo_median_kmh: Double?
    let spitze_kmh: Double?
    let puls_antwort_bpm: Double?
    let laeufe: Int?
}

// Kompakte Foil-Info (Server liefert ein dict mit u.a. brand/model/size) — alles optional,
// damit das Decoding der Liste nicht an fehlenden Foil-Maßen scheitert.
struct FoilBrief: Codable {
    let brand: String?
    let model: String?
    let size: String?
    // Streckung fuer die Badges (Server liefert sie in Listen und Session-Details mit).
    let aspect_ratio: Double?
}

// Foil als Badge-Text — mit Streckung (AR), wo wir sie kennen. Warum die AR mit dran (Jan,
// 25.08., auf Nutzerwunsch): sie sagt mehr ueber den Charakter eines Fluegels als der Name und
// entscheidet, ob eine fremde Session mit dem eigenen Material vergleichbar ist. Ohne
// belastbaren Wert bleibt sie weg — eine erfundene Zahl waere schlechter als keine.
func foilLabel(_ brand: String?, _ model: String?, _ size: String?, _ ar: Double?) -> String {
    let name = [brand, model, size].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " ")
    if let ar, ar > 0 { return name + " · AR " + String(format: "%.1f", ar) }
    return name
}

// Mini-Track-Vorschau (normalisierte Polylinien) wie web TrackPreview: {"w","h","lines":[[[x,y],...],...]}.
struct TrackPreviewData: Codable {
    let w: Double
    let h: Double
    let lines: [[[Double]]]
    static func parse(_ s: String) -> TrackPreviewData? {
        guard let d = s.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode(TrackPreviewData.self, from: d)
    }
}

struct MergeSuggestion: Codable, Identifiable {
    let ids: [Int]
    let count: Int
    let place: String?
    let date: String
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
    var id: String { ids.map(String.init).joined(separator: "-") }
}

// Anzeige-Profil der Sportart (server/app/sportprofil.py, 19.10.2026). Fehlt es, gilt das bisherige
// Verhalten (= Pumpfoil): nur Laeufe auf der Karte, On-Foil-Zahlen, Pump-Zahlen sichtbar.
struct SportProfil: Codable {
    let gruppe: String?
    let karte: String?        // "laeufe" | "ganz"
    let hauptzahl: String?    // "foil" | "gesamt"
    let pumpzahlen: Bool?
    let tempo_skala: [Double]?   // km/h der Tempo-Faerbung, fehlt = 8-25
    let foil: Bool?              // false = Sportart ohne On-Foil-Fahren (25.10.2026); fehlt = true
}

struct SessionDetail: Codable, Identifiable {
    let id: Int
    let sport: String
    var sport_profil: SportProfil? = nil
    let setup: SessionSetup?   // Stab/Mast/Shim/Board (geerbt oder je Session gesetzt)
    // Sportart-Klassifikation; appeal_text gesetzt = Widerspruch läuft (docs/sport-classification.md).
    let sport_class: String?
    let data_quality: String?
    let needs_classification: Bool?
    let appeal_text: String?
    // Woher die Klassifikation stammt: default | auto | owner | admin. "auto" = die Maschine hat
    // geurteilt — dann erklärt sport_auto warum (nur Besitzer, nur solange das Urteil gilt).
    let sport_source: String?
    let sport_auto: SportAuto?
    /// Hinweis „sieht nach Wind aus" (19.10.2026): nur Besitzer; wegklickbar ohne Aenderung.
    let wind_vorschlag: WindVorschlag?
    /// Performance-Board-Frist (Server perf_frist, 22.12.2026): "zu_spaet" | "ausnahme" | nil; aeltere Server: nil
    let perf_frist: String?
    // Anzahl menschlicher „nicht Pumpfoil"-Meldungen (nur Besitzer; Melder bleiben anonym).
    // 0 + sport_auto = reines Maschinen-Urteil -> Widerspruch unnötig (einfach Sportart wählen).
    let flag_count: Int?
    let started_at: String
    let ended_at: String?
    let status: String
    let data_version: Int?   // „zuletzt geändert" (epoch) — Cache-Schlüssel
    let place_name: String?
    let caption: String?
    let owner_name: String?
    let owner_avatar_url: String?
    let like_count: Int?
    let liked: Bool?
    // Kommentare (02.11.2026): sichtbare Anzahl; `comments_off` = Inhaber hat sie abgeschaltet (nur Detailansicht).
    var comment_count: Int? = nil
    var comments_off: Bool? = nil
    let owned: Bool?
    let youtube_url: String?
    let place_water: String?   // Gewässer als Zusatz-Label
    let spot_id: Int?          // additiv; Nav bleibt namensbasiert
    let foil: Foil?        // aufgelöstes Foil (Maße) für die Leistungsberechnung
    // Fahrergewicht des BESITZERS (kg). Die theoretische Leistung haengt quadratisch davon ab,
    // also muss SEIN Gewicht gelten — auch wenn jemand anderes zuschaut. Bisher rechneten wir
    // immer mit dem Gewicht des eingeloggten Nutzers; bei fremden Sessions war die Zahl damit
    // falsch (Meldung 27.08.). Optional: alte Server liefern das Feld nicht.
    let owner_weight_kg: Int?
    // Besitzer-ID: Online-Punkt am Profilbild + Tipp auf seine Foiler-Seite (Server seit 08.09.;
    // nil bei geteilten Links ohne Anmeldung).
    let owner_id: Int?
    var analysis: Analysis?
    let merged_count: Int?   // >0 -> aus mehreren Sessions zusammengeführt
    let device_label: String?  // Aufzeichnungs-Uhr (Kurzform) für das Badge
    let tz: String?            // IANA-Zeitzone des Spots — Uhrzeiten in Ortszeit anzeigen
    // „Ort verbergen": `ort_verborgen` = der Server hat Ort und Spur nach Point Nemo versetzt (auch
    // fuer den Besitzer); `ort_sichtbarkeit` ist die EIGENE Wahl: nil/"" = wie im Profil, show, hide.
    let ort_sichtbarkeit: String?
    let ort_verborgen: Bool?
    // „Uhrzeit verbergen" des Besitzers (17.11.2026, server/app/zeitverbergen.py): started_at/ended_at stehen dann auf
    // 12:00 Ortszeit des Tages (Dauer unveraendert) -> nur das Datum zeigen, Laufzeiten relativ zum Start. Alte Server: nil.
    var zeit_verborgen: Bool? = nil
    var zeitVerborgen: Bool { zeit_verborgen == true }
    // Wo sass das Geraet: "board" (Handy am Brett) | "phone" (Tasche/Huefte) | nil (Uhr). Nur
    // "board" macht Nicken/Rollen zu einer Aussage ueber das BRETT (s. analysis/lage.py).
    let placement: String?
    // Wer "board" gesetzt hat: "auto" (Brett-Automatik der Analyse, seit 15.10.2026) | "nutzer" | nil.
    let placement_quelle: String?
    // Kreiseldaten vorhanden — liefern allein die Handy-Recorder. Ohne sie gibt es keine Lage.
    let has_gyro: Bool?
    // Aussortierte Zeitfenster [[start_ms, end_ms], …] (ms ab Session-Start, gleiche Basis wie
    // trim_*). Optional, damit ältere Server-Antworten ohne das Feld weiter dekodieren.
    let excluded_ranges: [[Int]]?
    // Zurückgeholte Fremdkraft-Läufe („zählt doch"), Zeitfenster in Session-ms. Die noch offenen
    // VORSCHLÄGE stehen in analysis.metrics.fremdkraft_laeufe.
    let fremdkraft_keep: [[Int]]?
    // Aktueller Zuschnitt (ms ab Session-Start), null = kein Zuschnitt. Nötig, damit die Regler im
    // Zuschnitt-Blatt den gespeicherten Bereich zeigen statt immer 0…Dauer — sonst schlägt
    // "Bereich aussortieren" ungezogen die GANZE Session vor.
    let trim_start_ms: Int?
    let trim_end_ms: Int?
    // Laenge der SAMPLE-Achse in Session-ms (aktive Zeit) — NICHT `ended_at - started_at` dafuer
    // rechnen: das ist die Wanduhr-Spanne und bei einer pausierten Aufnahme laenger. Der
    // Zuschnitt laeuft in Session-ms und schneidet sonst daneben.
    let duration_ms: Int?
    // Pausen der Aufnahme als [[session_ms, dauer_ms], …]. Damit wird aus einer Session-Zeit eine
    // UHRZEIT — s. Clockmap.swift.
    let pause_windows: [[Int]]?
    /// Events, fuer die die Session zaehlt (16.11.2026, web 980d71a4); fehlt bei alten Servern und Fremd-Sessions ohne Event.
    var events: [SessionEvent]? = nil
    /// Alle Aufnahmen dieser Fahrt (web 576e3861a, iOS 19.12.2026): die sichtbare und die darin aufgegangenen
    /// (merged_into) — nur bei mehr als einer, sonst nil. Fehlt bei alten Servern.
    var aufnahmen: [SessionAufnahme]? = nil
    /// Teil einer getrennten Session (aufloesbar) samt aller Teile in zeitlicher Folge (web split_from/split_teile).
    var split_from: Int? = nil
    var split_teile: [Int]? = nil
    /// Garmin Connect und eigene Aufnahme derselben Fahrt (web garmin_varianten, 09.12.2026).
    var garmin_varianten: GarminVarianten? = nil

    var startedDate: Date? { Self.parseDate(started_at) }
    var endedDate: Date? { ended_at.flatMap(Self.parseDate) }

    static func parseDate(_ s: String) -> Date? {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: s) { return d }
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: s)
    }
}

/// Eine Aufnahme einer Fahrt (server sessions.py `_aufnahmen`, 09.12.2026). `art`: garmin | app | datei | verknuepfung
/// (Dienst in `quelle`, z. B. "Suunto") | zusammengefuehrt | geteilt. `geraet` = Geraete-Abzeichen. `angezeigt` = diese
/// Fassung ist gerade zu sehen, `netz` = diese zaehlt im Netz. Alles ausser `id` optional (alte Server, iOS 19.12.2026).
struct GarminVarianten: Codable {
    let netz: String?          // "app" | "garmin": welche Aufnahme im Pumpfoil-Netz zaehlt
    let aktiv: String?         // gerade gezeigt
    let unterschied: Bool?     // nur dann lohnt der Umschalter
}

struct SessionAufnahme: Codable, Identifiable {
    let id: Int
    let art: String?
    let quelle: String?
    let geraet: String?
    let angezeigt: Bool?
    let netz: Bool?
}

// Antwort von POST /api/chat/{id}/like.
struct ChatLikeResult: Codable {
    let liked: Bool
    let like_count: Int
}

// Restliches Setup einer Session (Server: sessions.py:_resolve_setup). Jedes Teil hat ein
// `*_is_default`: true = vom Nutzer-Standard geerbt, false = fuer DIESE Session gesetzt.
struct StabBrief: Codable, Identifiable {
    let id: Int
    let brand: String
    let model: String
    let size: String
    let is_default: Bool?
    let is_own: Bool?
    // Maße, sofern gepflegt (null = Katalog/Hersteller liefert keine). Es wird nichts damit
    // gerechnet — reine Anzeige unter dem Namen, wie web/src/pages/Setup.tsx.
    let span_cm: Double?
    let area_cm2: Double?
    let specs_estimated: Bool?
    // Zweitbezeichnungen („SDW/360"), nur fuer die Suche (22.10.2026: Nutzer fand „SDW-360" nicht).
    var aliases: String? = nil
}

struct BoardBrief: Codable, Identifiable {
    let id: Int
    let name: String
    let volume_l: Double?
    let length_cm: Double?
    let is_default: Bool?
}

/// Eigene weitere Ausruestung (Wing, Kite, Parawing, Segel, Paddel, Rumpf & Heck, Sonstiges — server/app/api/ausruestung.py,
/// 28.11.2026). Kein Katalog wie bei den Boards: Name frei, Groesse in m² nur bei Typen mit Einheit (sonst null).
struct AusruestungEintrag: Codable, Identifiable, Equatable {
    let id: Int
    let typ: String
    let name: String
    let groesse: Double?
}

/// Typ samt Einheit der Groesse ("m2" oder null), Reihenfolge = Anzeige-Reihenfolge des Servers.
struct AusruestungTyp: Codable {
    let id: String
    let einheit: String?
}

/// `GET /api/ausruestung`
struct AusruestungAntwort: Codable {
    let typen: [AusruestungTyp]
    let eintraege: [AusruestungEintrag]
}

/// Typ-Reihenfolge wie web AusruestungWahl.tsx TYP_REIHE (Rueckfall, falls der Server keine Typen liefert).
let AUSRUESTUNG_TYP_REIHE: [String] = ["wing", "kite", "parawing", "segel", "paddel", "rumpf", "sonstiges"]

/// „Duotone Unit · 5 m²" — Groesse nur bei Typen mit Einheit (wie web ausruestungLabel, dort mit Komma).
func ausruestungLabel(_ a: AusruestungEintrag) -> String {
    guard let g = a.groesse else { return a.name }
    let zahl: String = (g == g.rounded() ? String(Int(g)) : String(g)).replacingOccurrences(of: ".", with: ",")
    return a.name + " · " + zahl + " m²"
}

/// Nach Typ-Reihenfolge, dann Name (wie web AusruestungListe `sortiert`).
func ausruestungSortiert(_ l: [AusruestungEintrag], reihe: [String] = AUSRUESTUNG_TYP_REIHE) -> [AusruestungEintrag] {
    l.sorted { (a: AusruestungEintrag, b: AusruestungEintrag) -> Bool in
        let ra: Int = reihe.firstIndex(of: a.typ) ?? 99
        let rb: Int = reihe.firstIndex(of: b.typ) ?? 99
        if ra != rb { return ra < rb }
        return a.name.localizedCompare(b.name) == .orderedAscending
    }
}

struct SessionSetup: Codable {
    let stab: StabBrief?
    let mast_len_cm: Int?
    let mast_is_default: Bool?
    let shim_deg: Double?
    let shim_is_default: Bool?
    let board: BoardBrief?
    /// Wing, Kite & mehr dieser Session (server api/ausruestung.py fuer_session, 28.11.2026) — fuer alle sichtbar wie im Web;
    /// fehlt bei aelteren Servern und ohne Eintraege.
    var ausruestung: [AusruestungEintrag]? = nil
    // Fahrergewicht dieser Session (kg) — Schnappschuss/je Session gesetzt; fehlt bei fremden
    // Sessions, wenn der Besitzer es verbirgt (Server, 06.10.2026).
    let weight_kg: Int?
    let weight_is_default: Bool?
}

// Kopf eines eigenen Uhr-Layouts (layouts.py:_out) — gestaltet wird nur in der PWA.
struct WatchLayoutBrief: Codable, Identifiable {
    let id: Int
    let name: String
    let category: String?
    // Zeichendaten fuer WatchLayoutPreview (LayoutRender.swift). GESTALTET wird nur in der PWA
    // (Entscheidung Jan 2026-08-17), ANGEZEIGT auch hier — man soll einen Screen an seinem BILD
    // wiedererkennen, nicht am Namen: eine Community-Kopie behaelt den Originalnamen, mehrere
    // Kopien heissen dann gleich. Der Server liefert das alles schon (layouts.py:_out).
    // `elements` ist eine Liste gemischter Werte (Zahlen, bei Freitext ein String) -> AnyCodable.
    let elements: [[LayoutValue]]?
    let bg_color: Int?
    let shape: String?
    // Auflösung, FUER DIE das Layout gebaut wurde — Seitenverhaeltnis der Vorschau.
    let authored_w: Int?
    let authored_h: Int?
    // Nur in der Community-Galerie gefuellt (GET /api/layouts/community): wer es gebaut hat, wie oft
    // es kopiert wurde und von wie vielen Nutzern es WIRKLICH auf der Uhr liegt. `used_by` ist die
    // ehrlichere Zahl — eine bloss gespeicherte Kopie zaehlt dort nicht mit.
    let author: String?
    let copies: Int?
    let used_by: Int?
    let has_freetext: Bool?
    let published: Bool?
    // Standard-Seite aus der Community (negative ID, server/app/standard_layouts.py, 09.10.2026). Wer nie
    // eigene Seiten eingestellt hat, sieht diese; speichert er sie zurueck, legt der Server Kopien an.
    let standard: Bool?
}

// Ein Element-Feld ist entweder eine Zahl oder (bei Freitext) ein String. Swifts Codable braucht
// dafuer einen eigenen Typ; JSONSerialization-Umwege waeren fehleranfaelliger.
enum LayoutValue: Codable {
    case zahl(Double)
    case text(String)

    init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if let d = try? c.decode(Double.self) { self = .zahl(d); return }
        if let s = try? c.decode(String.self) { self = .text(s); return }
        self = .zahl(0)
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .zahl(let d): try c.encode(d)
        case .text(let s): try c.encode(s)
        }
    }

    var alsZahl: Double { if case .zahl(let d) = self { return d }; return 0 }
    var alsInt: Int { Int(alsZahl) }
    var alsText: String { if case .text(let s) = self { return s }; return "" }
}


// Wert-basiertes Navigationsziel fuer Session-Details. Closure-basierte NavigationLinks in
// Lazy-Containern (LazyVGrid der Rekord-Kacheln) koennen in SwiftUI DOPPELT pushen — dann liegt
// dieselbe Session zweimal auf dem Stapel, "Aelter" tauscht nur die oberste aus und der
// Zurueck-Button "geht eine Session zurueck" (Jans Befund 01.08., nur aus Rekorden
// reproduzierbar, Listen-Zeilen waren nie betroffen). Wert-Navigation dedupliziert Pushes.
struct SessionDest: Hashable {
    let id: Int
    var dataVersion: Int? = nil
    /// Aus einer Sprint-Rekordkachel (17.11.2026, web `?run=&sprint=`): Lauf vorauswaehlen, Sprint hervorheben.
    var vorwahlLauf: Int? = nil
    var sprintKz: String? = nil
}

// Ziel der programmatischen Navigation von der Spot-KARTE aus (wert- statt closure-basiert,
// wie SessionDest). Grund steht in SpotsView.annotation: ein NavigationLink in einer
// List-Zeile macht die ganze Zeile zum Knopf.
struct SpotDest: Hashable {
    let spot: String
    /// Die Spot-Zeile, wenn der Einstieg sie schon kennt (Karte, Spot-Liste, Session).
    ///
    /// Warum das mitreist (Jan, 07.09.2026): die Spot-Ansicht hat die id vorher NOCHMAL ueber
    /// die Spot-Karte gesucht (`spotMap().first { $0.spot == name }`) — und wenn das schiefging,
    /// fehlten die Beschreibungen ohne jeden Hinweis. Der Einstieg hat die id ohnehin zur Hand,
    /// also wird sie durchgegeben; die Suche bleibt nur als Rueckfall.
    var spotId: Int? = nil
    /// Sportart-Filter der Spot-Karte (27.09.2026): die Zahl am Pin zaehlt nur diese Sportart,
    /// also zeigt die Liste dahinter DIESELBE Menge. nil = Endpunkt-Default der Spot-Liste.
    var sport: String? = nil
}

// Freitextsuche im Material-Katalog — UNABHAENGIG von der Wortstellung.
//
// Anlass (24.08.): Meldung aus DIESER App, „fehlt im Katalog: Axis png 1300 v2". Der Fluegel stand
// drin, als `AXIS` / `PNG V2` / `1300` — gesucht wurde aber mit EINEM contains() ueber
// „Marke Modell Groesse", und „png 1300 v2" ist darin nicht enthalten. Der Nutzer haette unsere
// Wortstellung erraten muessen, um sein eigenes Material zu finden. Wer sein Teil nicht findet,
// legt einen privaten Eintrag an — die Ursache der Katalog-Dopplungen vom 17.08.
// Server: `server/app/gearsearch.py`, Web: `web/src/lib/gearSearch.ts`, Android: `Models.kt`.
func gearMatches(_ text: String, _ query: String) -> Bool {
    let worte = query.lowercased().split(whereSeparator: { $0.isWhitespace })
    if worte.isEmpty { return true }
    let t = text.lowercased()
    // String($0) statt der Substring: die contains-Ueberladung fuer StringProtocol kommt aus
    // Foundation — mit einem echten String ist es dieselbe Ueberladung, die der bisherige Code
    // schon benutzte (".lowercased().contains(q)"), also garantiert vorhanden.
    return worte.allSatisfy { t.contains(String($0)) }
}


// MARK: - Lage des Bretts (Handy am Brett), s. PWA lib/api.ts BoardAttitude

/// Antwort von /api/sessions/{id}/attitude (Zeiten in Session-ms). Nur die Felder, die die App zeigt.
struct BoardAttitude: Decodable {
    let ok: Bool
    let grund: String?
    let t_ms: [Double]?
    let pitch_deg: [Double]?
    let roll_deg: [Double]?
    let gier_delta_deg: [Double]?
    let hub_cm: [Double]?
    let hub_fenster_s: Double?
    let rot_deg: Double?
    let auswahl_von_ms: Double?
    let auswahl_bis_ms: Double?
    let kennzahlen: LageKennzahlen?
    let laeufe: [LageLauf]?
    let rig: FoilRigMasse?
    // false = vorn/hinten war aus den Daten nicht bestimmbar (keine eindeutige Anfahrt), dann ist
    // das Vorzeichen von Nicken und Rollen NICHT bekannt. Optional: aeltere Server kennen das Feld nicht.
    let richtung_bestimmt: Bool?
}

struct LageKennzahlen: Decodable {
    let pitch_amplitude_deg: Double
    let roll_amplitude_deg: Double
    let gier_rms_deg_s: Double
    let pitch_hz: Double?
    let hub_pp_cm: Double?
    let hub_sicher: Bool?
}

struct LageLauf: Decodable, Identifiable {
    let lauf: Int
    let ok: Bool
    let pitch_amplitude_deg: Double?
    let roll_amplitude_deg: Double?
    let gier_rms_deg_s: Double?
    let pitch_hz: Double?
    let hub_pp_cm: Double?
    let hub_sicher: Bool?
    let rot_deg: Double?
    let rot_eigen: Bool?
    // Technik-Kennzahlen je Phase, mit und ohne Fliehkraft-Korrektur (lage.py, PWA TechnikTabelle.tsx).
    var technik: TechnikPaar? = nil
    var id: Int { lauf }
}

/// Technik-Kennzahlen eines Laufs (lage.py `technik_kennzahlen`).
struct Technik: Decodable {
    var pump_nicken_deg: Double? = nil
    var pump_rollen_deg: Double? = nil
    var wackeln_deg: Double? = nil
    var kurvenlage_deg: Double? = nil
    var hub_cm: Double? = nil
    var takt_hz: Double? = nil
    var gier_deg_s: Double? = nil
    /// Zahl der Laeufe hinter dem Median (Startseite).
    var laeufe: Int? = nil
}

/// Pumpzuege in der Kurve bzw. geradeaus (lage.py `kurve_gerade`).
struct KurveGeradeSeite: Decodable {
    let takt_hz: Double?
    let nicken_deg: Double?
    let hub_cm: Double?
    let rollen_deg: Double?
    let wackeln_deg: Double?
    let kurvenlage_deg: Double?
    let gier_deg_s: Double?
    var alsTechnik: Technik {
        Technik(pump_nicken_deg: nicken_deg, pump_rollen_deg: rollen_deg, wackeln_deg: wackeln_deg,
                kurvenlage_deg: kurvenlage_deg, hub_cm: hub_cm, takt_hz: takt_hz, gier_deg_s: gier_deg_s)
    }
}

struct KurveGerade: Decodable {
    let kurve: KurveGeradeSeite?
    let gerade: KurveGeradeSeite?
}

/// Mit und ohne Fliehkraft-Korrektur; `teil` "mitte" = Lauf ab 30 s, "ganz" = kuerzer.
/// `final class`, weil `ganz` wieder ein TechnikPaar ist (rekursiv).
final class TechnikPaar: Decodable {
    let mit: Technik?
    let ohne: Technik?
    let kurve_gerade: KurveGerade?
    let kurve_gerade_ohne: KurveGerade?
    let teil: String?
    let ganz: TechnikPaar?
}

/// Masse des Foils in cm fuer die Zeichnung (PWA FoilRig.tsx).
struct FoilRigMasse: Decodable {
    let foil_span_cm: Double
    let foil_chord_cm: Double
    let stab_span_cm: Double
    let stab_chord_cm: Double
    let mast_len_cm: Double
    let board_len_cm: Double
    let x_foil_cm: Double
    let x_mast_cm: Double
    let x_stab_cm: Double
}

/// Eine Lauflaengen-Klasse der Brett-Lage-Auswertung (/api/community/board-attitude). MEDIANE.
struct BoardKlasse: Decodable, Identifiable {
    let klasse: String
    let laeufe: Int
    let pitch_deg: Double?
    let roll_deg: Double?
    let takt_hz: Double?
    let hub_cm: Double?
    var id: String { klasse }
}

struct BoardFoilKlassen: Decodable, Identifiable {
    let foil_id: Int
    let foil: String
    let laeufe: Int
    let klassen: [BoardKlasse]
    // Technik je Foil wie fuer alle Laeufe (web PersonalHome BoardAttitudeSection, 08.10.2026)
    var technik: TechnikPaar? = nil
    var kurve_gerade: KurveGerade? = nil
    var kurve_gerade_ohne: KurveGerade? = nil
    var technik_kurz: TechnikPaar? = nil
    var technik_ganz: TechnikPaar? = nil
    var id: Int { foil_id }
}

struct BoardAttitudeStats: Decodable {
    let gesamt: [BoardKlasse]
    let je_foil: [BoardFoilKlassen]
    /// Laeufe ab 30 s (ruhiger Mittelteil), dazu Kurve/gerade und der ganze Lauf; `technik_kurz` = Laeufe unter 30 s.
    var technik: TechnikPaar? = nil
    var kurve_gerade: KurveGerade? = nil
    var kurve_gerade_ohne: KurveGerade? = nil
    var technik_kurz: TechnikPaar? = nil
    var technik_ganz: TechnikPaar? = nil
}

// MARK: - Suche ohne Akzente (01.10.2026)
// Dieselbe Regel wie Server (server/app/suche.py), Web (web/src/lib/suche.ts) und Android (Suche.kt).
// Anlass (Jan): „vivo" fand „vívoactive®" nicht, „zurich" nicht Zürich, „fone" nicht F-One.
// Der Suchtext zerfaellt in WORTE, jedes muss vorkommen; verglichen wird klein, ohne Akzente,
// ohne Bindestriche, Leerzeichen und ®™©.
private let suchMehr: [Character: String] = ["ß": "ss", "æ": "ae", "œ": "oe"]
private let suchExtra: [Character: Character] = ["ł": "l", "đ": "d", "ø": "o", "ı": "i", "ħ": "h", "þ": "t"]
private let suchWeg: Set<Character> = ["-", "‐", "–", "—", "_", "®", "™", "©", "'", "’"]

func suchform(_ s: String?) -> String {
    let klein = (s ?? "").lowercased()   // VOR den Buchstaben unten, sonst bliebe das grosse Ł stehen
    var zwischen = ""
    for c in klein {
        if let m = suchMehr[c] { zwischen += m } else { zwischen.append(suchExtra[c] ?? c) }
    }
    var ohneAkzent = String.UnicodeScalarView()
    for u in zwischen.decomposedStringWithCanonicalMapping.unicodeScalars
    where u.properties.generalCategory != .nonspacingMark {
        ohneAkzent.append(u)
    }
    return String(String(ohneAkzent).filter { !suchWeg.contains($0) && !$0.isWhitespace })
}

func suchworte(_ q: String?) -> [String] {
    (q ?? "").split(whereSeparator: { $0.isWhitespace }).map { suchform(String($0)) }.filter { !$0.isEmpty }
}

/// Kommt jedes Wort der Suche `q` in einem der Texte vor? Leere Suche passt immer.
func passtZu(_ q: String?, _ texte: String?...) -> Bool {
    let ws = suchworte(q)
    if ws.isEmpty { return true }
    let t = texte.map { suchform($0) }.joined(separator: " ")
    return ws.allSatisfy { t.contains($0) }
}

/// Hinweis „sieht nach einer Wind-Session aus" (19.10.2026, SessionOut.wind_vorschlag)
struct WindRegel: Codable { let dauer_med: Double?; let tempo_med: Double?; let anteil_foil: Double?; let flaeche_km: Double? }
struct WindVorschlag: Codable { let sportarten: [String]; let regel: WindRegel? }


/// Eigene Bestwerte je Sportart (GET /api/sessions/sport-rekorde, 20.10.2026): eine Zeile je Sportart.
struct SportRekordeZeile: Codable {
    let sport: String
    let rekorde: [String: CommunityRecordEntry]
}
struct SportRekordeAntwort: Codable { let sportarten: [SportRekordeZeile] }


/// Erfolg auf dem Foil im Verlauf (GET /api/sessions/sport-verlauf, 20.10.2026): Zaehler je Session.
struct SportVerlaufPunkt: Codable {
    let session_id: Int
    let started_at: String
    let sport: String
    var halse_durch: Double? = nil
    var halse: Double? = nil
    var wende_durch: Double? = nil
    var wende: Double? = nil
    var paddle_durch: Double? = nil
    var paddle: Double? = nil
    var welle_s: Double? = nil
    var lauf_s: Double? = nil
}
