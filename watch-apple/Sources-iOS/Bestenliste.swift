import SwiftUI

// Bestenlisten der Fahrer (web Home.tsx Leaderboards/LEADER_KINDS) — die Kennzahlen, ihre Werte und das Teilen-Bild an
// EINER Stelle: die Community (CommunityView) und die Spot-Seite (SpotBestenliste unten, web 0fc2eba8, /leaders?spot=)
// zeigen dieselben Listen.

enum Bestenliste {
    /// Reihenfolge wie web LEADER_KINDS (Vorschlag eines Team-Kapitaens, 02.11.2026): zuerst die Laufdauer, dann die
    /// Summen, zuletzt der weiteste Lauf. Bei Wind/Paddeln vorne die ganze Fahrt; dort keine Pumps/Laeufe, bei Motor
    /// keine Pumps. Fliegende Sprints (web 17.11.2026) nur bei Pumpfoil/Foil Scoot und nur, wenn die Antwort sie enthaelt.
    static func arten(_ lang: String, wind: Bool, motor: Bool, sport: String = "", lb: Leaders? = nil) -> [(String, String)] {
        let alle: [(String, String)] = [("ride_total", Loc.t("rec.sessionTotal", lang)), ("run_time", Loc.t("rec.longestRun", lang)),
         ("distance", Loc.t("leader.totalDistance", lang)), ("time", Loc.t("leader.totalTime", lang)),
         ("runs", Loc.t("leader.mostRuns", lang)), ("pumps", Loc.t("leader.mostPumps", lang)),
         ("sessions", Loc.t("leader.mostSessions", lang)), ("spots", Loc.t("leader.mostSpots", lang)),
         ("run_distance", Loc.t("rec.farthestRun", lang)),
         ("sprint_100m", Loc.t("team.k.sprint_100m", lang)), ("sprint_60s", Loc.t("team.k.sprint_60s", lang))]
        let sprintSport: Bool = sport != "all"   // Sprints bei allen Sportarten (web, 02.12.2026)
        return alle.filter { a in
            let k: String = a.0
            if wind && (k == "pumps" || k == "runs") { return false }
            if motor && k == "pumps" { return false }
            if k == "sprint_100m" { return sprintSport && (lb == nil || lb?.sprint_100m != nil) }
            if k == "sprint_60s" { return sprintSport && (lb == nil || lb?.sprint_60s != nil) }
            return k != "ride_total" || wind
        }
    }

    /// Unter Platz 10: die eigene Stelle (Wunsch eines Nutzers, 01.11.2026) und die der Freunde (Idee Jan, 04.12.2026, web
    /// LeaderList), nach Rang — bei Gleichstand die eigene zuerst. Der Server liefert nur, wer nicht schon oben steht.
    static func unten(_ lb: Leaders, _ key: String) -> [(e: LeaderEntry, rang: Int, ich: Bool)] {
        var z: [(e: LeaderEntry, rang: Int, ich: Bool)] = []
        if let ich = lb.me?[key] ?? nil, let r = ich.rank { z.append((e: ich, rang: r, ich: true)) }
        for f in lb.freunde?[key] ?? [] { if let r = f.rank { z.append((e: f, rang: r, ich: false)) } }
        return z.sorted { a, b in a.rang != b.rang ? a.rang < b.rang : (a.ich && !b.ich) }
    }

    static func liste(_ lb: Leaders, _ key: String) -> [LeaderEntry] {
        switch key {
        case "runs": return lb.runs ?? []
        case "pumps": return lb.pumps ?? []
        case "spots": return lb.spots ?? []
        case "distance": return lb.distance ?? []
        case "time": return lb.time ?? []
        case "run_distance": return lb.run_distance ?? []
        case "run_time": return lb.run_time ?? []
        case "ride_total": return lb.ride_total ?? []
        case "sprint_100m": return lb.sprint_100m ?? []
        case "sprint_60s": return lb.sprint_60s ?? []
        default: return lb.sessions ?? []
        }
    }

    static func wert(_ e: LeaderEntry, _ key: String) -> String {
        switch key {
        case "runs": return "\(e.runs ?? 0)"
        case "pumps": return "\(e.pumps ?? 0)"
        case "spots": return "\(e.spots ?? 0)"
        case "distance": return String(format: "%.1f", (e.distance_m ?? 0) / 1000)
        case "time": return dauer(e.time_s ?? 0)
        case "run_distance": return String(format: "%.2f", (e.run_distance_m ?? 0) / 1000)
        case "run_time": return dauer(e.run_time_s ?? 0)
        case "ride_total": return String(format: "%.1f", (e.ride_total_m ?? 0) / 1000)
        // wie in der Event-Wertung: „14.1 s · 25.5 km/h" bzw. „23.6 km/h · 393 m", ohne Einheit dahinter
        case "sprint_100m": return teamKennzahl("sprint_100m").fmt(e.sprint_100m_mps ?? 0, "")
        case "sprint_60s": return teamKennzahl("sprint_60s").fmt(e.sprint_60s_mps ?? 0, "")
        default: return "\(e.sessions ?? 0)"
        }
    }

    static func einheit(_ e: LeaderEntry, _ key: String, _ lang: String) -> String {
        switch key {
        case "runs": return Loc.t("unit.runs", lang)
        case "pumps": return Loc.t("unit.pumps", lang)
        case "spots": return Loc.t("unit.spots", lang)
        case "distance", "run_distance", "ride_total": return "km"
        case "time": return (e.time_s ?? 0) >= 3600 ? "h" : "min"
        case "run_time": return (e.run_time_s ?? 0) >= 3600 ? "h" : "min"
        case "sprint_100m", "sprint_60s": return ""
        default: return Loc.t("unit.sessions", lang)
        }
    }

    /// Zeit auf dem Foil wie im Web: h:mm, unter einer Stunde m:ss.
    static func dauer(_ s: Double) -> String {
        let t = Int(s), h = t / 3600, m = (t % 3600) / 60
        return h > 0 ? String(format: "%d:%02d", h, m) : String(format: "%d:%02d", m, t % 60)
    }

    /// Als Bild teilen (web BestenlisteBildDialog): derselbe Dialog wie bei den Team-Bestenlisten. Titel = die Liste,
    /// `unter` = Sportart · Zeitraum · (Foil-Band) — das Datum kommt hier dazu. Die ersten 10, die eigene Stelle darunter.
    static func bildZeigen(_ lb: Leaders, key: String, titel: String, unter: [String], lang: String) {
        let df = DateFormatter()
        df.locale = Locale(identifier: lang == "gsw" ? "de-CH" : lang)
        df.dateStyle = .medium
        df.timeStyle = .none
        let unterzeile: String = (unter + [df.string(from: Date())]).joined(separator: " · ")
        var bz: [TeamBildZeile] = []
        for (i, e) in liste(lb, key).prefix(10).enumerated() { bz.append(bildZeile(e, i + 1, key, lang, ich: false)) }
        var ende: TeamBildZeile? = nil
        if let ich = lb.me?[key] ?? nil, let r = ich.rank { ende = bildZeile(ich, r, key, lang, ich: true) }
        let eigene: TeamBildZeile? = ende
        let zeilen: [TeamBildZeile] = bz
        Task { @MainActor in
            var flaggen: [String: UIImage] = [:]
            for z in zeilen + (eigene.map { [$0] } ?? []) {
                if let l = z.land, flaggen[l] == nil, let b = TeamFlaggenBild.bild(l) { flaggen[l] = b }
            }
            let daten = TeamBildDaten(titel: titel, unterzeile: unterzeile, zeilen: zeilen, eigene: eigene,
                                      logos: [:], flaggen: flaggen, quelle: quellenText(lb.quellen, lang: lang))
            TeamBildDialog.zeigen(daten, lang: lang)
        }
    }

    private static func bildZeile(_ e: LeaderEntry, _ rang: Int, _ key: String, _ lang: String, ich: Bool) -> TeamBildZeile {
        let u: String = einheit(e, key, lang)
        let w: String = u.isEmpty ? wert(e, key) : wert(e, key) + " " + u
        return TeamBildZeile(rang: rang, name: e.name ?? "—", wert: w, ich: ich, logo: nil, farbe: nil, land: e.land)
    }
}

/// Bestenlisten an einem Spot (web SpotRecordsSport + Leaderboards spot=, 02.11.2026) unter den Rekord-Kacheln,
/// Zeitraum wie die Kacheln darueber. Eine Liste sichtbar, umschaltbar; Einzellauf-Listen oeffnen die Session.
struct SpotBestenliste: View {
    let spot: String
    let sport: String
    let period: String
    let accelOnly: Bool
    let lang: String
    @State private var lb: Leaders?
    @State private var wahl = "run_time"

    private var arten: [(String, String)] {
        Bestenliste.arten(lang, wind: Sportarten.windArtig(sport), motor: Sportarten.motor(sport), sport: sport, lb: lb)
    }
    /// Gewaehlte Liste, sonst die erste angebotene (web: arten[0]).
    private var key: String { arten.contains { $0.0 == wahl } ? wahl : (arten.first?.0 ?? "sessions") }
    private var periodLabel: String { Loc.t("period." + period, lang) }

    var body: some View {
        Section {
            if let d = lb { inhalt(d) } else { ProgressView().frame(maxWidth: .infinity) }
        } header: {
            Text(Loc.t("community.leaderboard", lang) + " · " + periodLabel)
        }
        .task(id: "\(spot)|\(sport)|\(period)|\(accelOnly)") { await laden() }
    }

    @ViewBuilder private func inhalt(_ d: Leaders) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 6) {
                ForEach(arten, id: \.0) { a in chip(a.1, a.0 == key) { wahl = a.0 } }
            }
        }
        let liste: [LeaderEntry] = Array(Bestenliste.liste(d, key).prefix(10))
        if liste.isEmpty {
            Text("—").font(.caption).foregroundStyle(.secondary)
        } else {
            ForEach(Array(liste.enumerated()), id: \.offset) { i, e in zeileTap(i + 1, e, ich: false) }
            let unten: [(e: LeaderEntry, rang: Int, ich: Bool)] = Bestenliste.unten(d, key)
            if !unten.isEmpty {
                Text("⋮").frame(maxWidth: .infinity).foregroundStyle(.secondary)
                ForEach(Array(unten.enumerated()), id: \.offset) { _, u in zeileTap(u.rang, u.e, ich: u.ich) }
            }
            Button { bild(d) } label: {
                Label(Loc.t("team.bild.titel", lang), systemImage: "square.and.arrow.up").font(.subheadline)
            }
            .buttonStyle(.borderless)
        }
    }

    @ViewBuilder private func zeileTap(_ platz: Int, _ e: LeaderEntry, ich: Bool) -> some View {
        if let sid = e.session_id {
            // Sprint-Listen mit der Kennzahl (web ?sprint=): die Session waehlt den Lauf mit dem besten Fenster selbst.
            let kz: String? = key.hasPrefix("sprint_") ? key : nil
            NavigationLink { SessionDetailView(id: sid, sprintKz: kz) } label: { zeile(platz, e, link: false, ich: ich) }
        } else {
            zeile(platz, e, link: true, ich: ich)
        }
    }

    private func zeile(_ platz: Int, _ e: LeaderEntry, link: Bool, ich: Bool) -> some View {
        HStack(spacing: 8) {
            Text("\(platz)").font(.subheadline).bold().foregroundStyle(Color.accentColor).frame(minWidth: 20)
            AvatarView(name: e.name, url: Api.mediaURL(e.avatar_url), size: 28, userId: e.user_id, link: link)
            LandFlagge(land: e.land)
            Text(e.name ?? "—").lineLimit(1)
            Spacer()
            Text(Bestenliste.wert(e, key)).fontWeight(.semibold)
            let u: String = Bestenliste.einheit(e, key, lang)
            if !u.isEmpty { Text(u).font(.caption2).foregroundStyle(.secondary) }
        }
        .padding(.horizontal, ich ? 4 : 0)
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.accentColor.opacity(ich ? 0.6 : 0), lineWidth: 1))
    }

    private func chip(_ label: String, _ an: Bool, _ tap: @escaping () -> Void) -> some View {
        Button(action: tap) {
            Text(label).font(.caption).padding(.horizontal, 12).padding(.vertical, 6)
                .background(an ? Color.accentColor : Color(.tertiarySystemBackground))
                .foregroundStyle(an ? Color.white : Color.primary)
                .clipShape(Capsule())
        }
        .buttonStyle(.borderless)
    }

    private func bild(_ d: Leaders) {
        let titel: String = arten.first { $0.0 == key }?.1 ?? ""
        Bestenliste.bildZeigen(d, key: key, titel: titel, unter: [spot, Loc.t("cls.sport." + sport, lang), periodLabel], lang: lang)
    }

    private func laden() async {
        let p: String = period
        let neu: Leaders? = try? await Api.leaders(period: p, accelOnly: accelOnly, sport: sport, spot: spot)
        if p == period { lb = neu ?? Leaders(sessions: [], runs: [], spots: [], pumps: []) }
    }
}
