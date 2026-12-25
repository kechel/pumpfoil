import SwiftUI

// Uhren-Statistik (spiegelt web/WatchStats): Community-Aggregat je Uhr-Modell als Cards.
struct WatchStatsView: View {
    @AppStorage("appLang") private var lang = "de"
    // Beobachtet die Anzeige-Einheit der Pump-Kadenz -> Umschalten wirkt sofort (PumpUnit.swift).
    @AppStorage(PumpUnit.storeKey) private var pumpUnit = "hz"
    @State private var rows: [WatchStat] = []
    @State private var quali: WatchQuality?
    @State private var loading = true
    @State private var error: String?
    @State private var sortKey = "sessions"
    @State private var sortAsc = false
    // EIN Suchfeld fuer beide Tabellen (web WatchStats.tsx, 20.09.): bleibt beim Reiterwechsel stehen.
    @State private var suche = ""
    // Sortierung der Uhren-Auswertung (web 7ea40a5b, Jan 21.11.: „spalten … direkt sortierbar").
    @State private var qSortKey = "sessions"
    @State private var qSortAsc = false
    // Welche Haelfte: 0 = Nutzung (was wird womit gefahren), 1 = Aufnahmequalitaet. Vorher standen
    // beide untereinander, die Qualitaet erst nach ~70 Modellen — Jan fand sie nicht (07.10.2026).
    // Seit 05.11.2026 als Reiter mit den Ueberschriften des Webs (WatchStats.tsx), gemerkt wie die anderen Reiter.
    @State private var reiterWahl: String = ReiterSpeicher.von("watchstats", "foiling")
    private var teil: Int { reiterWahl == "qualitaet" ? 1 : 0 }

    private func passt(_ name: String) -> Bool {
        let q: String = suche.trimmingCharacters(in: .whitespaces)
        return q.isEmpty || name.range(of: q, options: [.caseInsensitive, .diacriticInsensitive]) != nil
    }

    private var gefiltert: [WatchStat] { sorted.filter { passt($0.watch) } }

    private var sorted: [WatchStat] {
        if sortKey == "name" {
            let s = rows.sorted { $0.watch.lowercased() < $1.watch.lowercased() }
            return sortAsc ? s : s.reversed()
        }
        return sortStats(rows, asc: sortAsc) { s in
            switch sortKey {
            case "users": return Double(s.users)
            case "km": return s.foiling_km
            case "speed": return s.avg_speed_kmh
            case "bestSpeed": return s.best_speed_kmh
            case "hz": return s.avg_pump_hz
            default: return Double(s.sessions)
            }
        }
    }

    // Ein Abschnitt = eine eigene Teil-View, Strings vorformatiert: der Body war EIN Ausdruck aus
    // Sortier-Chips (7 Tupel), zwei Kennzahl-Zeilen mit je drei .map{}??-Interpolationen und einer
    // Toolbar — das kostete den Type-Checker am meisten. Inhalt/Reihenfolge unverändert.
    var body: some View {
        List {
            teilWahl
            TextField(Loc.t("watchStats.search", lang), text: $suche)
                .textInputAutocapitalization(.never).autocorrectionDisabled()
            if teil == 1 {
                qualiSection
            } else {
                introSection
                statusRows
                statRows
            }
        }
        .overlay { if loading { ProgressView() } }
        .navigationTitle(Loc.t("watchStats.title", lang))
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { otherStatsToolbar }
        .task { await load() }
    }

    // Uhren-Auswertung: was die Geraete wirklich abliefern. Bewusst OHNE Urteil -- das
    // entscheiden Nutzer selbst (Jan, 05.09.); dafuer stehen die Zahlen da. Einzelne
    // Teil-Views und vorformatierte Strings, damit der Type-Checker nicht ausufert
    // (dieselbe Vorsicht wie oben im Body).
    @ViewBuilder private var qualiSection: some View {
        if let q = quali, !q.modelle.isEmpty {
            Section(Loc.t("watchQuality.title", lang)) {
                Text(qualiLead(q)).font(.subheadline).foregroundStyle(.secondary)
                Text(Loc.t("watchQuality.new", lang)).font(.subheadline)
                StatSortBar(options: qSortOptions, sortKey: $qSortKey, sortAsc: $qSortAsc)
            }
            // Je Modell eine Section mit beiden Wegen (App, Garmin Connect; 15.11.2026, wie WatchStats.tsx).
            if qualiGruppen(q).isEmpty { Text(Loc.t("watchStats.noMatch", lang)).foregroundStyle(.secondary) }
            ForEach(qualiGruppen(q), id: \.modell) { g in
                Section(g.modell) {
                    ForEach(g.zeilen) { m in qualiRows(m, wegZeigen: g.zeilen.count > 1 || m.weg == "gc") }
                }
            }
            Section {
                Text(Loc.t("watchQuality.note", lang)).font(.footnote).foregroundStyle(.secondary)
                if !(q.modelle_konto ?? []).isEmpty {
                    Text(Loc.t("watchQuality.noteWays", lang)).font(.footnote).foregroundStyle(.secondary)
                }
            }
        }
    }

    private struct QualiGruppe { let modell: String; let zeilen: [WatchQualityModel] }

    private func qualiGruppen(_ q: WatchQuality) -> [QualiGruppe] {
        let alle: [WatchQualityModel] = (q.modelle + (q.modelle_konto ?? [])).filter { passt($0.modell) }
        let nach: [String: [WatchQualityModel]] = Dictionary(grouping: alle, by: { $0.modell })
        let gruppen: [QualiGruppe] = nach.map { (k, v) in
            QualiGruppe(modell: k, zeilen: v.sorted { ($0.weg == "gc" ? 1 : 0) < ($1.weg == "gc" ? 1 : 0) })
        }
        if qSortKey == "name" {
            let n: [QualiGruppe] = gruppen.sorted { $0.modell.lowercased() < $1.modell.lowercased() }
            return qSortAsc ? n : n.reversed()
        }
        let asc: Bool = qSortAsc
        return gruppen.sorted { a, b in
            let av: Double? = qWert(a.zeilen)
            let bv: Double? = qWert(b.zeilen)
            guard let x = av else { return bv == nil ? a.modell < b.modell : false }   // leere immer unten
            guard let y = bv else { return true }
            if x == y { return a.modell < b.modell }                               // Gleichstand: Name
            return asc ? x < y : x > y
        }
    }

    /// Sortierwert je Modell: bei zwei Wegen (App, Garmin Connect) zaehlt der bessere Wert (wie WatchStats.tsx QUALI_SORT).
    private func qWert(_ rs: [WatchQualityModel]) -> Double? {
        func best(_ w: [Double?]) -> Double? { w.compactMap { $0 }.max() }
        switch qSortKey {
        case "users": return Double(rs.map { $0.nutzer }.max() ?? 0)
        case "pump": return best(rs.map { $0.accel_hz })
        case "gps": return best(rs.map { $0.guete_gut })   // Garmin-Guete; Meter sind nicht vergleichbar -> unten
        case "puls": return best(rs.map { $0.puls_wechsel })
        case "komplett": return best(rs.map { $0.vollstaendig })
        case "laengste": return best(rs.map { $0.laengste_accel_s })
        default: return Double(rs.reduce(0) { $0 + $1.sessions })
        }
    }

    private var qSortOptions: [(key: String, label: String)] {
        [("name", Loc.t("nav.watch", lang)),
         ("users", Loc.t("watchStats.users", lang)),
         ("sessions", Loc.t("nav.sessions", lang)),
         ("pump", Loc.t("watchQuality.colPump", lang)),
         ("gps", Loc.t("watchQuality.colGps", lang)),
         ("puls", Loc.t("watchQuality.colHr", lang)),
         ("komplett", Loc.t("watchQuality.colComplete", lang)),
         ("laengste", Loc.t("watchQuality.colLongest", lang))]
    }

    private func qualiLead(_ q: WatchQuality) -> String {
        Loc.t("watchQuality.lead", lang)
            .replacingOccurrences(of: "{sessions}", with: String(q.sessions ?? 0))
            .replacingOccurrences(of: "{hours}", with: String(q.stunden ?? 0))
            .replacingOccurrences(of: "{date}", with: q.stand)
    }

    @ViewBuilder private func qualiRows(_ m: WatchQualityModel, wegZeigen: Bool) -> some View {
        // Garmin meldet eine Guete-Stufe, die anderen Meter -- nie in EINE Zahl mischen.
        let gps: String = {
            if let g = m.guete_gut {
                return Loc.t("watchQuality.gpsGood", lang)
                    .replacingOccurrences(of: "{pct}", with: String(Int(g.rounded())))
            }
            if let h = m.hacc_m { return String(format: "%.1f m", h) }
            // ohne Guete/Meter (Garmin-Connect-Datei): Anteil eingefrorener Punkte, sonst saehe es nach „kein GPS" aus
            if let o = m.ortung_steht {
                return Loc.t("watchQuality.gpsStale", lang).replacingOccurrences(of: "{pct}", with: String(format: "%.1f", o))
            }
            return "–"
        }()
        let puls: String = m.puls_wechsel.map {
            Loc.t("watchQuality.hrRate", lang)
                .replacingOccurrences(of: "{n}", with: String(Int($0.rounded())))
        } ?? "–"
        // Rate UND Anteil der Sessions mit brauchbarer Beschleunigung (ueber Garmin Connect oft nur ein Teil).
        let anteil: Double = m.mit_accel ?? max(0, 100 - (m.gps_only ?? 0))
        // Garmin Connect zaehlt nur Dateien MIT Beschleunigung — der Anteil waere dort immer 100 %.
        let accel: String = m.accel_hz.map { m.weg == "gc" ? String(format: "%.0f Hz", $0)
                                                           : String(format: "%.0f Hz · %.0f %%", $0, anteil) }
            ?? Loc.t("watchQuality.gpsOnly", lang)
        let voll: String = m.vollstaendig.map { String(format: "%.0f %%", $0) } ?? "–"
        let laengste: String = m.laengste_accel_s.map { (s: Double) -> String in
            let min: Int = Int((s / 60).rounded())
            return String(format: "%d:%02d h", min / 60, min % 60)
        } ?? "–"
        if wegZeigen {
            Text(m.weg == "gc" ? Loc.t("watchQuality.viaGc", lang) : Loc.t("watchQuality.viaApp", lang))
                .font(.footnote).foregroundStyle(.secondary)
        }
        // Aufbau wie die Kennzahl-Zeilen darueber: `metric` statt eigener Zeilenart.
        HStack {
            metric(String(m.nutzer), Loc.t("watchStats.users", lang))
            Spacer(); metric(String(m.sessions), Loc.t("nav.sessions", lang))
            Spacer(); metric(accel, Loc.t("watchQuality.colPump", lang))
        }
        HStack {
            metric(gps, Loc.t("watchQuality.colGps", lang))
            Spacer(); metric(puls, Loc.t("watchQuality.colHr", lang))
            Spacer(); metric(voll, Loc.t("watchQuality.colComplete", lang))
        }
        HStack {
            metric(laengste, Loc.t("watchQuality.colLongest", lang))
            Spacer()
        }
        if m.nutzer <= 3 {
            Text(Loc.t("watchQuality.few", lang)).font(.footnote).foregroundStyle(.orange)
        }
    }

    // Umschalter oben — nur, wenn es Qualitaets-Zahlen gibt (sonst gaebe es nur eine Haelfte).
    @ViewBuilder private var teilWahl: some View {
        if let q = quali, !q.modelle.isEmpty {
            Reiterleiste(reiter: [ReiterDef(id: "foiling", label: Loc.t("watchStats.sectionFoiling", lang)),
                                  ReiterDef(id: "qualitaet", label: Loc.t("watchQuality.title", lang))],
                         aktiv: Binding(get: { reiterWahl }, set: { reiterWahl = $0; ReiterSpeicher.setze("watchstats", $0) }))
                .listRowInsets(EdgeInsets(top: 0, leading: 12, bottom: 0, trailing: 12))
                .listRowSeparator(.hidden)
        }
    }

    private var introSection: some View {
        Section {
            Text(Loc.t("watchStats.hint", lang))
                .font(.subheadline).foregroundStyle(.secondary)
            StatSortBar(options: sortOptions, sortKey: $sortKey, sortAsc: $sortAsc)
        }
    }

    // Sortier-Chips: vorab typisiert statt als Literal-Array im ViewBuilder.
    private var sortOptions: [(key: String, label: String)] {
        [("name", Loc.t("nav.watch", lang)),
         ("sessions", Loc.t("nav.sessions", lang)),
         ("users", Loc.t("watchStats.users", lang)),
         ("km", Loc.t("watchStats.km", lang)),
         ("speed", "Ø km/h"),
         ("bestSpeed", Loc.t("watchStats.bestSpeed", lang)),
         ("hz", avgPumpLabel)]
    }

    @ViewBuilder private var statusRows: some View {
        if let error { Text(error).foregroundStyle(.secondary) }
        if !loading && rows.isEmpty && error == nil {
            Text(Loc.t("common.noData", lang)).foregroundStyle(.secondary)
        } else if !rows.isEmpty && gefiltert.isEmpty {
            Text(Loc.t("watchStats.noMatch", lang)).foregroundStyle(.secondary)
        }
    }

    private var statRows: some View {
        ForEach(gefiltert) { s in
            Section(s.watch) {
                topRow(s)
                speedRow(s)
            }
        }
    }

    private func topRow(_ s: WatchStat) -> some View {
        HStack {
            metric("\(s.sessions)", Loc.t("nav.sessions", lang))
            Spacer(); metric("\(s.users)", Loc.t("watchStats.users", lang))
            Spacer(); metric(dec1(s.foiling_km), Loc.t("watchStats.km", lang))
        }
    }

    private func speedRow(_ s: WatchStat) -> some View {
        HStack {
            metric(dec1(s.avg_speed_kmh), "Ø km/h")
            Spacer(); metric(dec1(s.best_speed_kmh), Loc.t("watchStats.bestSpeed", lang))
            Spacer(); metric(PumpUnit.fmtValue(s.avg_pump_hz), avgPumpLabel)
        }
    }

    // Wie im Web: oben rechts zur jeweils anderen Statistik.
    @ToolbarContentBuilder private var otherStatsToolbar: some ToolbarContent {
        ToolbarItem(placement: .topBarTrailing) {
            NavigationLink(Loc.t("profile.stats", lang)) { FoilStatsView() }
        }
    }

    // Explizit typisierte Helfer statt Verkettung/`.map{}??` direkt im ViewBuilder.
    private var avgPumpLabel: String { "Ø " + PumpUnit.unitLabel(lang) }
    private func dec1(_ v: Double?) -> String {
        guard let v else { return "–" }
        return String(format: "%.1f", v)
    }

    private func metric(_ value: String, _ label: String) -> some View {
        VStack(spacing: 2) {
            Text(value).fontWeight(.medium).foregroundStyle(Color.accentColor)
            Text(label).font(.caption2).foregroundStyle(.secondary)
        }
    }

    private func load() async {
        loading = true; defer { loading = false }
        do { rows = try await Api.watchStats(); error = nil }
        catch { self.error = error.localizedDescription }
        // Zweiter, unabhaengiger Abruf: schlaegt er fehl, fehlt nur dieser Abschnitt.
        quali = try? await Api.watchQuality()
    }
}
