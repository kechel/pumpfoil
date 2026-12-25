import SwiftUI

// Home › Stats › Vergleich (web LaengsteLaeufe.tsx, iOS 25.12.2026): die eigenen besten Laeufe ueber alle Sessions nach
// waehlbarem Kriterium, je Foil filterbar, auf Wunsch gegen andere Fahrer mit demselben Foil. Drei Ansichten derselben
// Laeufe: Tabelle, Puls ueber die Zeit, Lage je Lauf (nur „Handy am Brett"). Markierte stehen ueberall oben, darunter der
// Vergleichskorb; gemeinsam sortiert. Die Auswahl liefert der Server, Puls und Lage laedt die Ansicht je Session nach.

// MARK: - Daten

struct LangerLauf: Decodable, Identifiable {
    let session_id: Int
    let run_idx: Int
    var started_at: String? = nil
    var tz: String? = nil
    var placement: String? = nil
    var duration_s: Double? = nil
    var distance_m: Double? = nil
    var avg_speed_mps: Double? = nil
    var max_speed_mps: Double? = nil
    var pumps: Double? = nil
    var avg_pump_hz: Double? = nil
    var longest_glide_s: Double? = nil
    var max_3s_mps: Double? = nil
    var dist_per_pump_m: Double? = nil
    var sprint_60s_mps: Double? = nil
    var sprint_100m_mps: Double? = nil
    var avg_hr: Double? = nil
    var foil: String? = nil
    /// Nur bei Laeufen anderer Fahrer
    var fahrer: String? = nil
    var id: String { "\(session_id)-\(run_idx)" }
}

struct LaufFoil: Decodable, Identifiable {
    struct Stab: Decodable, Identifiable {
        let stab_id: Int
        let label: String?
        let sessions: Int
        var id: Int { stab_id }
    }
    let foil_id: Int            // 0 = Sessions ohne Foil
    let label: String?
    let area_cm2: Double?
    let sessions: Int
    let stabs: [Stab]
    var id: Int { foil_id }
}

extension Api {
    /// `foil`: "" = alle, „12" = dieses Foil, „a12" = aehnliche (±10 % Flaeche); `stab` nil = alle.
    static func longestRuns(n: Int, nurBrett: Bool, nach: String, foil: String, stab: Int?, andere: Bool) async throws -> [LangerLauf] {
        var q: [String] = ["n=\(n)"]
        if nurBrett { q.append("nur_brett=true") }
        if nach != "dauer" { q.append("nach=" + nach) }
        let aehnlich: Bool = foil.hasPrefix("a")
        if let f = Int(foil.replacingOccurrences(of: "a", with: "")) { q.append("foil_id=\(f)") }
        if aehnlich { q.append("aehnlich=true") }
        if let stab { q.append("stab_id=\(stab)") }
        if andere { q.append("andere=true") }
        return try await request("/api/sessions/longest-runs?" + q.joined(separator: "&"), method: "GET", body: nil, auth: true)
    }

    static func longestRunFoils() async throws -> [LaufFoil] {
        try await request("/api/sessions/longest-runs/foils", method: "GET", body: nil, auth: true)
    }
}

/// Was die Ansicht von einer vollen Session braucht (die Session selbst waere bei 40 Laeufen viel Speicher).
struct LaufSessionDaten {
    let segmente: [Segment]
    let hr: [Int?]
    let started_at: String
    let tz: String?
    let placement: String?
    /// Name nur bei fremden Sessions
    let fahrer: String?

    init(_ s: SessionDetail) {
        segmente = s.analysis?.segments ?? []
        hr = s.analysis?.track_geojson?.properties?.hr ?? []
        started_at = s.started_at
        tz = s.tz
        placement = s.placement
        fahrer = s.owned == false ? (s.owner_name ?? "—") : nil
    }

    /// Puls Start / Ø / Ende eines Laufs
    func puls(_ lauf: Int) -> (start: Int, mittel: Int, ende: Int)? {
        guard segmente.indices.contains(lauf) else { return nil }
        let g: Segment = segmente[lauf]
        let a: Int = max(0, g.i_start)
        let b: Int = min(g.i_end, hr.count - 1)
        guard b >= a else { return nil }
        let w: [Int] = hr[a...b].compactMap { $0 }.filter { $0 > 0 }
        guard let erster = w.first, let letzter = w.last else { return nil }
        let mittel: Double = Double(w.reduce(0, +)) / Double(w.count)
        return (erster, Int(mittel.rounded()), letzter)
    }

    /// Ein Wert je Sekunde ab Laufbeginn; die Zeitachse kommt aus der Laufdauer (Punkt ist nicht immer Sekunde).
    func pulsJeSekunde(_ lauf: Int) -> [Int?] {
        guard segmente.indices.contains(lauf), let d = segmente[lauf].duration_s, d >= 1 else { return [] }
        let a: Int = max(0, segmente[lauf].i_start)
        let b: Int = min(segmente[lauf].i_end, hr.count - 1)
        guard b > a else { return [] }
        let n: Int = max(2, Int(d.rounded()))
        var w: [Int?] = []
        for sek in 0..<n {
            let f: Double = Double(sek) / Double(n - 1)
            let v: Int = hr[a + Int((f * Double(b - a)).rounded())] ?? 0
            w.append(v > 0 ? v : nil)
        }
        return w.contains { $0 != nil } ? w : []
    }

    /// Ganzer Lauf als Listeneintrag (Vergleichskorb); `lauf` nil = der laengste.
    func eintrag(_ sessionId: Int, _ lauf: Int?) -> LangerLauf? {
        guard !segmente.isEmpty else { return nil }
        let laengster: Int = segmente.indices.max { (segmente[$0].duration_s ?? 0) < (segmente[$1].duration_s ?? 0) } ?? 0
        let i: Int = lauf ?? laengster
        guard segmente.indices.contains(i) else { return nil }
        let g: Segment = segmente[i]
        var l = LangerLauf(session_id: sessionId, run_idx: i)
        l.started_at = started_at
        l.tz = tz
        l.placement = placement
        l.duration_s = g.duration_s
        l.distance_m = g.distance_m
        l.avg_speed_mps = g.avg_speed_mps
        l.max_speed_mps = g.max_speed_mps
        l.pumps = g.pumps.map { Double($0) }
        l.avg_pump_hz = g.avg_pump_hz
        l.longest_glide_s = g.longest_glide_s
        l.fahrer = fahrer
        return l
    }
}

/// Auswahlkriterium: Name, Zusatzspalte (nil = die Zahl steht schon in einer festen Spalte), Hinweis.
private struct LaufKriterium: Identifiable {
    let id: String
    let text: String
    var spalte: String? = nil
    var hinweis: String? = nil
}

private let laufKriterien: [LaufKriterium] = [
    LaufKriterium(id: "dauer", text: "longest.byDuration"),
    LaufKriterium(id: "tempo", text: "longest.bySpeed", spalte: "longest.col3s"),
    LaufKriterium(id: "minute", text: "longest.byMinute", spalte: "longest.colMinute"),
    LaufKriterium(id: "m100", text: "longest.by100m", spalte: "longest.col100m"),
    LaufKriterium(id: "effizienz", text: "longest.byEfficiency", spalte: "longest.colEff", hinweis: "longest.effHint"),
    LaufKriterium(id: "ruhig", text: "longest.byCalm", hinweis: "longest.calmHint"),
    LaufKriterium(id: "gleiten", text: "longest.byGlide", hinweis: "longest.glideHint"),
    LaufKriterium(id: "puls", text: "longest.byHr", hinweis: "longest.hrHint"),
    LaufKriterium(id: "foilwechsel", text: "longest.byFoilChange", spalte: "longest.foil", hinweis: "longest.foilChangeHint")]

// MARK: - Ansicht

struct LaeufeVergleichView: View {
    let lang: String
    @ObservedObject private var korb = CompareStore.shared
    @AppStorage(PumpUnit.storeKey) private var pumpUnit = "hz"
    @State private var nach: String = ReiterSpeicher.von("laeufe.k", "dauer")
    @State private var anzahl: Int = Int(ReiterSpeicher.von("laeufe.n", "5")) ?? 5
    @State private var foil: String = ReiterSpeicher.von("laeufe.f", "")
    @State private var stab: Int = -1                    // -1 = alle
    @State private var andereAn = false
    @State private var foils: [LaufFoil] = []
    @State private var laeufe: [LangerLauf]? = nil
    @State private var brett: [LangerLauf] = []
    @State private var fehler = false
    @State private var sessions: [Int: LaufSessionDaten] = [:]
    @State private var lage: [Int: [LageLauf]] = [:]
    /// Reihenfolge = Reihenfolge des Markierens
    @State private var markiert: [String] = []
    @State private var sortKey: String? = nil
    @State private var sortAuf = false
    @State private var korr = true

    // MARK: Auswahl

    private var kriterium: LaufKriterium { laufKriterien.first { $0.id == nach } ?? laufKriterien[0] }
    private var foilWirksam: String { nach == "foilwechsel" ? "" : foil }
    /// Gleiches Setup: nur beim genauen Foil, nicht bei „aehnlich"
    private var stabFoil: LaufFoil? {
        guard let id = Int(foilWirksam) else { return nil }
        return foils.first { $0.foil_id == id && $0.stabs.count > 1 }
    }
    private var andereMoeglich: Bool { !foilWirksam.isEmpty && foilWirksam != "0" && nach != "puls" }
    private var abfrage: String { "\(anzahl)|\(nach)|\(foilWirksam)|\(stab)|\(andereMoeglich && andereAn)" }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            auswahl
            anzahlZeile
            Text(Loc.t("longest.markHint", lang)).font(.subheadline).foregroundStyle(.secondary)
            ergebnis
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .task { foils = (try? await Api.longestRunFoils()) ?? [] }
        .task(id: abfrage) { await laden() }
        .task(id: sessionIds) { await sessionsLaden() }
        .task(id: brettIds) { await lageLaden() }
    }

    private var auswahl: some View {
        VStack(alignment: .leading, spacing: 8) {
            Picker(Loc.t("longest.by", lang), selection: kritBindung) {
                ForEach(laufKriterien) { k in Text(Loc.t(k.text, lang)).tag(k.id) }
            }
            .pickerStyle(.menu)
            if foils.count > 1 && nach != "foilwechsel" { foilWahl }
            if let f = stabFoil { stabWahl(f) }
            if andereMoeglich {
                Toggle(Loc.t("longest.withOthers", lang), isOn: $andereAn).font(.subheadline)
                if andereAn { hinweis("longest.othersHint") }
            }
            if let h = kriterium.hinweis { hinweis(h) }
        }
    }

    private func hinweis(_ key: String) -> some View {
        Text(Loc.t(key, lang)).font(.subheadline).foregroundStyle(.secondary)
    }

    // Neue Auswahl -> Grundordnung der Liste
    private var kritBindung: Binding<String> {
        Binding(get: { nach }, set: { (v: String) in nach = v; sortKey = nil; ReiterSpeicher.setze("laeufe.k", v) })
    }
    private var foilBindung: Binding<String> {
        Binding(get: { foil }, set: { (v: String) in foil = v; stab = -1; sortKey = nil; ReiterSpeicher.setze("laeufe.f", v) })
    }

    private func foilName(_ f: LaufFoil) -> String { (f.label ?? Loc.t("longest.noFoil", lang)) + " (\(f.sessions))" }
    private var foilsMitFlaeche: [LaufFoil] { foils.filter { $0.foil_id != 0 && ($0.area_cm2 ?? 0) > 0 } }

    private var foilWahl: some View {
        Picker(Loc.t("longest.foil", lang), selection: foilBindung) {
            Text(Loc.t("longest.allFoils", lang)).tag("")
            ForEach(foils) { f in Text(foilName(f)).tag(String(f.foil_id)) }
            ForEach(foilsMitFlaeche) { f in
                Text(Loc.t("longest.similarFoil", lang).replacingOccurrences(of: "{foil}", with: f.label ?? "")).tag("a" + String(f.foil_id))
            }
        }
        .pickerStyle(.menu)
    }

    private func stabWahl(_ f: LaufFoil) -> some View {
        Picker(Loc.t("longest.stab", lang), selection: $stab) {
            Text(Loc.t("longest.allStabs", lang)).tag(-1)
            ForEach(f.stabs) { x in Text((x.label ?? Loc.t("longest.noStab", lang)) + " (\(x.sessions))").tag(x.stab_id) }
        }
        .pickerStyle(.menu)
    }

    private var anzahlZeile: some View {
        HStack(spacing: 8) {
            Picker("", selection: $anzahl) {
                ForEach([5, 10, 20], id: \.self) { k in
                    Text(Loc.t("longest.top", lang).replacingOccurrences(of: "{n}", with: String(k))).tag(k)
                }
            }
            .pickerStyle(.segmented).labelsHidden()
            .onChange(of: anzahl) { v in ReiterSpeicher.setze("laeufe.n", String(v)) }
            if !markiert.isEmpty {
                Button(Loc.t("longest.unmark", lang).replacingOccurrences(of: "{n}", with: String(markiert.count))) { markiert = [] }
                    .font(.subheadline).buttonStyle(.borderless)
            }
        }
    }

    @ViewBuilder private var ergebnis: some View {
        if fehler {
            Text(Loc.t("profile.error", lang)).foregroundStyle(.red)
        } else if let l = laeufe {
            if l.isEmpty { Text(Loc.t("longest.none", lang)).foregroundStyle(.secondary) } else { ansichten(l) }
        } else {
            ProgressView().frame(maxWidth: .infinity)
        }
    }

    @ViewBuilder private func ansichten(_ l: [LangerLauf]) -> some View {
        let v: [LangerLauf] = vergleich
        let zeilen: [LangerLauf] = anordnen(l, v, nurBrett: false)
        LaufTabelle(zeilen: zeilen, spalten: spalten(l, v), farbe: { (x: LangerLauf) -> Color in zeilenFarbe(x, v) },
                    sortKey: sortKey, sortAuf: sortAuf, onSort: sortieren, onTap: umschalten)
        LaufPulsStreifen(zeilen: pulsZeilen(zeilen, v), bereich: pulsBereich(zeilen), lang: lang, onTap: umschalten)
        if !brett.isEmpty { lageKarte(v) }
    }

    // MARK: Zeilen

    /// Vergleichskorb: ein Lauf im Korb -> dieser, eine ganze Session -> ihr laengster Lauf.
    private var vergleich: [LangerLauf] {
        korb.refs.compactMap { (r: CompareRef) -> LangerLauf? in sessions[r.sessionId]?.eintrag(r.sessionId, r.runIdx) }
    }

    /// Markierte (auch wenn sie hier nicht in den Top x stehen), dann der Korb, dann der Rest; sortiert je Gruppe.
    private func anordnen(_ liste: [LangerLauf], _ v: [LangerLauf], nurBrett: Bool) -> [LangerLauf] {
        let bekannt: [LangerLauf] = (laeufe ?? []) + brett + v
        var alle: [LangerLauf] = []
        var gesehen = Set<String>()
        let zusatz: [LangerLauf] = markiert.compactMap { (k: String) -> LangerLauf? in bekannt.first { $0.id == k } }
        for l in liste + v + zusatz where !nurBrett || l.placement == "board" {
            if gesehen.insert(l.id).inserted { alle.append(l) }
        }
        let vIds = Set<String>(v.map { $0.id })
        let oben: [LangerLauf] = markiert.compactMap { (k: String) -> LangerLauf? in alle.first { $0.id == k } }
        let mitte: [LangerLauf] = alle.filter { vIds.contains($0.id) && !markiert.contains($0.id) }
        let rest: [LangerLauf] = alle.filter { !vIds.contains($0.id) && !markiert.contains($0.id) }
        return sortiert(oben) + sortiert(mitte) + sortiert(rest)
    }

    /// Fehlende Werte stehen immer unten, egal in welche Richtung sortiert wird.
    private func sortiert(_ a: [LangerLauf]) -> [LangerLauf] {
        guard let k = sortKey else { return a }
        let mitWert: [(LangerLauf, Double)] = a.compactMap { (l: LangerLauf) -> (LangerLauf, Double)? in wert(l, k).map { (l, $0) } }
        let ohne: [LangerLauf] = a.filter { wert($0, k) == nil }
        let auf: Bool = sortAuf
        let s: [(LangerLauf, Double)] = mitWert.sorted { auf ? $0.1 < $1.1 : $0.1 > $1.1 }
        return s.map { $0.0 } + ohne
    }

    /// Erster Tipp: groesster Wert zuerst, zweiter dreht um; „#" fuehrt zur Grundordnung zurueck.
    private func sortieren(_ k: String) {
        if k == "#" { sortKey = nil; sortAuf = false }
        else if k == sortKey { sortAuf.toggle() }
        else { sortKey = k; sortAuf = false }
    }

    private func umschalten(_ id: String) {
        if let i = markiert.firstIndex(of: id) { markiert.remove(at: i) } else { markiert.append(id) }
    }

    private func zeilenFarbe(_ l: LangerLauf, _ v: [LangerLauf]) -> Color {
        if markiert.contains(l.id) { return Color.accentColor.opacity(0.18) }
        return v.contains { $0.id == l.id } ? Color.orange.opacity(0.18) : Color.clear
    }

    private func lageVon(_ l: LangerLauf) -> LageLauf? { lage[l.session_id]?.first { $0.lauf == l.run_idx } }

    private func wert(_ l: LangerLauf, _ k: String) -> Double? {
        switch k {
        case "datum": return l.started_at.flatMap { TimeFmt.parseISO($0) }?.timeIntervalSince1970
        case "krit": return kritWert(l)
        case "dauer": return l.duration_s
        case "strecke": return l.distance_m
        case "hrStart": return sessions[l.session_id]?.puls(l.run_idx).map { Double($0.start) }
        case "hrAvg": return sessions[l.session_id]?.puls(l.run_idx).map { Double($0.mittel) }
        case "hrEnd": return sessions[l.session_id]?.puls(l.run_idx).map { Double($0.ende) }
        case "avg": return l.avg_speed_mps
        case "max": return l.max_speed_mps
        case "pumps": return l.pumps
        case "rate": return l.avg_pump_hz
        case "glide": return l.longest_glide_s
        default: return lageSortWert(lageVon(l), k)
        }
    }

    private func kritWert(_ l: LangerLauf) -> Double? {
        switch nach {
        case "tempo": return l.max_3s_mps
        case "minute": return l.sprint_60s_mps
        case "m100": return l.sprint_100m_mps
        case "effizienz": return l.dist_per_pump_m
        default: return nil
        }
    }

    private func kritText(_ l: LangerLauf) -> String {
        if nach == "foilwechsel" { return l.foil ?? "–" }
        guard let v = kritWert(l) else { return "–" }
        return nach == "effizienz" ? String(format: "%.1f m", v) : String(format: "%.1f", v * 3.6)
    }

    // MARK: Tabelle

    private func ganz(_ l: LangerLauf, _ k: String) -> String { wert(l, k).map { String(Int($0.rounded())) } ?? "–" }
    private func kmh(_ v: Double?) -> String { v.map { String(format: "%.1f", $0 * 3.6) } ?? "–" }

    private func spalten(_ l: [LangerLauf], _ v: [LangerLauf]) -> [LaufSpalte] {
        var raenge: [String: String] = [:]
        for x in v { raenge[x.id] = "V" }
        for (i, x) in l.enumerated() { raenge[x.id] = String(i + 1) }
        var r: [LaufSpalte] = [
            LaufSpalte(key: "#", kopf: "#", breite: 26) { raenge[$0.id] ?? "–" },
            LaufSpalte(key: "datum", kopf: Loc.t("longest.session", lang), breite: 128) { datum($0) }]
        if let k = kriterium.spalte {
            r.append(LaufSpalte(key: "krit", kopf: Loc.t(k, lang), breite: nach == "foilwechsel" ? 130 : 76, fett: true) { kritText($0) })
        }
        r.append(LaufSpalte(key: "dauer", kopf: Loc.t("sd.colDuration", lang), breite: 58, fett: nach == "dauer") {
            $0.duration_s.map { fmtLaufDauer($0) } ?? "–" })
        r.append(LaufSpalte(key: "strecke", kopf: Loc.t("sd.colDistance", lang), breite: 64) {
            $0.distance_m.map { "\(Int($0.rounded())) m" } ?? "–" })
        return r + pulsSpalten + tempoSpalten
    }

    private var pulsSpalten: [LaufSpalte] {
        [LaufSpalte(key: "hrStart", kopf: Loc.t("sd.colHrStart", lang), breite: 52) { ganz($0, "hrStart") },
         LaufSpalte(key: "hrAvg", kopf: Loc.t("sd.colHrAvg", lang), breite: 52, fett: true) { ganz($0, "hrAvg") },
         LaufSpalte(key: "hrEnd", kopf: Loc.t("sd.colHrEnd", lang), breite: 52) { ganz($0, "hrEnd") }]
    }

    private var tempoSpalten: [LaufSpalte] {
        let takt: String = Loc.t("sd.colAvgPump", lang).replacingOccurrences(of: "{unit}", with: PumpUnit.unitLabel(lang))
        return [LaufSpalte(key: "avg", kopf: Loc.t("sd.colAvg", lang), breite: 60) { kmh($0.avg_speed_mps) },
                LaufSpalte(key: "max", kopf: Loc.t("longest.max", lang), breite: 60) { kmh($0.max_speed_mps) },
                LaufSpalte(key: "pumps", kopf: Loc.t("sd.colPumps", lang), breite: 52) { ganz($0, "pumps") },
                LaufSpalte(key: "rate", kopf: takt, breite: 70) { PumpUnit.fmtValue($0.avg_pump_hz) },
                LaufSpalte(key: "glide", kopf: Loc.t("sd.colGlide", lang), breite: 64) {
                    $0.longest_glide_s.map { String(format: "%.1f s", $0) } ?? "–" }]
    }

    private func datum(_ l: LangerLauf) -> String {
        (TimeFmt.dateNumeric(l.started_at, l.tz) ?? "–") + " · #\(l.run_idx + 1)"
    }

    // MARK: Puls

    private func pulsZeilen(_ zeilen: [LangerLauf], _ v: [LangerLauf]) -> [LaufPulsStreifen.Zeile] {
        zeilen.compactMap { (l: LangerLauf) -> LaufPulsStreifen.Zeile? in
            guard let w = sessions[l.session_id]?.pulsJeSekunde(l.run_idx), !w.isEmpty else { return nil }
            let name: String = l.fahrer.map { $0 + " · " } ?? ""
            return LaufPulsStreifen.Zeile(id: l.id, label: name + datum(l), werte: w, farbe: zeilenFarbe(l, v))
        }
    }

    /// Wie auf den Karten: Rampe ueber die ganzen Aufnahmen, damit dieselbe Zahl dieselbe Farbe hat.
    private func pulsBereich(_ zeilen: [LangerLauf]) -> (Int, Int) {
        var lo = Int.max, hi = 0
        for id in Set<Int>(zeilen.map { $0.session_id }) {
            for x in sessions[id]?.hr ?? [] {
                guard let p = x, p > 0 else { continue }
                lo = min(lo, p)
                hi = max(hi, p)
            }
        }
        return hi > 0 ? (lo, max(hi, lo + 1)) : (100, 170)
    }

    // MARK: Lage

    private func lageKarte(_ v: [LangerLauf]) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(Loc.t("sd.attitudePerRun", lang).uppercased()).font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                Spacer()
                KorrekturUmschalter(korr: $korr, lang: lang)
            }
            LagePhasenTabelle(vorneSpalten: lageVorne, zeilen: lageZeilen(v), korr: korr, lang: lang,
                              sortKey: sortKey, sortAuf: sortAuf, onSort: sortieren)
            LaufLegende(lang: lang)
        }
        .padding(12)
        .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
    }

    private var lageVorne: [LageSpalte] {
        [LageSpalte(kopf: Loc.t("longest.session", lang), breite: 128, key: "datum"),
         LageSpalte(kopf: Loc.t("sd.colDuration", lang), breite: 54, key: "dauer"),
         LageSpalte(kopf: Loc.t("sd.colDistance", lang), breite: 60, key: "strecke")]
    }

    private func lageZeilen(_ v: [LangerLauf]) -> [LageTabZeile] {
        anordnen(brett, v, nurBrett: true).map { (l: LangerLauf) -> LageTabZeile in
            let dauer: String = l.duration_s.map { fmtLaufDauer($0) } ?? "–"
            let strecke: String = l.distance_m.map { "\(Int($0.rounded())) m" } ?? "–"
            let vorne: [AnyView] = [AnyView(LaufLink(lauf: l, text: datum(l))),
                                    AnyView(Text(dauer).font(.caption.weight(.semibold))),
                                    AnyView(Text(strecke).font(.caption))]
            return LageTabZeile(id: l.id, k: lageVon(l), geladen: lage[l.session_id] != nil, vorne: vorne,
                                markiert: markiert.contains(l.id), onTap: { umschalten(l.id) })
        }
    }

    // MARK: Laden

    private var sessionIds: [Int] {
        let alle: [Int] = korb.refs.map { $0.sessionId } + (laeufe ?? []).map { $0.session_id } + brett.map { $0.session_id }
        var gesehen = Set<Int>()
        return alle.filter { gesehen.insert($0).inserted }
    }

    private var brettIds: [Int] {
        let alle: [LangerLauf] = brett + vergleich.filter { $0.placement == "board" }
        var gesehen = Set<Int>()
        return alle.map { $0.session_id }.filter { gesehen.insert($0).inserted }
    }

    private func laden() async {
        laeufe = nil
        brett = []
        fehler = false
        let st: Int? = stabFoil != nil && stab >= 0 ? stab : nil
        let a: Bool = andereMoeglich && andereAn
        do {
            let l: [LangerLauf] = try await Api.longestRuns(n: anzahl, nurBrett: false, nach: nach, foil: foilWirksam, stab: st, andere: a)
            guard !Task.isCancelled else { return }
            laeufe = l
        } catch {
            if !Task.isCancelled { fehler = true }
            return
        }
        let b: [LangerLauf]? = try? await Api.longestRuns(n: anzahl, nurBrett: true, nach: nach, foil: foilWirksam, stab: st, andere: a)
        guard !Task.isCancelled else { return }
        brett = b ?? []
        await veralteteErneuern()
    }

    /// Seit dem Merken gekuerzt oder neu ausgewertet: die Laufnummern zeigen dann auf andere Laeufe -> neu holen.
    private func veralteteErneuern() async {
        let alle: [LangerLauf] = (laeufe ?? []) + brett
        var weg: Set<Int> = []
        for l in alle {
            guard let x = sessions[l.session_id], let d = l.duration_s else { continue }
            let alt: Double = x.segmente.indices.contains(l.run_idx) ? (x.segmente[l.run_idx].duration_s ?? -1) : -1
            if abs(alt - d) > 0.5 { weg.insert(l.session_id) }
        }
        if weg.isEmpty { return }
        for id in weg { sessions[id] = nil; lage[id] = nil }
        await sessionsLaden()
        await lageLaden()
    }

    private func sessionsLaden() async {
        for id in sessionIds where sessions[id] == nil {
            if Task.isCancelled { return }
            if let s = try? await Api.session(id) { sessions[id] = LaufSessionDaten(s) }
        }
    }

    private func lageLaden() async {
        for id in brettIds where lage[id] == nil {
            if Task.isCancelled { return }
            if let d = try? await Api.boardAttitude(id, nurLaeufe: true) { lage[id] = d.laeufe ?? [] }
            else if !Task.isCancelled { lage[id] = [] }
        }
    }
}

// MARK: - Bausteine

/// Datum + Laufnummer als Link in die Session, Lauf vorausgewaehlt.
private struct LaufLink: View {
    let lauf: LangerLauf
    let text: String
    var body: some View {
        NavigationLink(value: SessionDest(id: lauf.session_id, vorwahlLauf: lauf.run_idx)) {
            VStack(alignment: .leading, spacing: 1) {
                Text(text).font(.caption).foregroundStyle(Color.accentColor).lineLimit(1)
                if let f = lauf.fahrer { Text(f).font(.caption2.weight(.semibold)).foregroundStyle(.orange).lineLimit(1) }
            }
        }
        .buttonStyle(.plain)
    }
}

private struct LaufSpalte: Identifiable {
    let key: String
    let kopf: String
    let breite: CGFloat
    let fett: Bool
    let text: (LangerLauf) -> String
    var id: String { key }

    init(key: String, kopf: String, breite: CGFloat, fett: Bool = false, _ text: @escaping (LangerLauf) -> String) {
        self.key = key
        self.kopf = kopf
        self.breite = breite
        self.fett = fett
        self.text = text
    }
}

private struct LaufTabelle: View {
    let zeilen: [LangerLauf]
    let spalten: [LaufSpalte]
    let farbe: (LangerLauf) -> Color
    let sortKey: String?
    let sortAuf: Bool
    let onSort: (String) -> Void
    let onTap: (String) -> Void

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .bottom, spacing: 6) { ForEach(spalten) { sp in kopf(sp) } }
                    .padding(.vertical, 6)
                Divider()
                ForEach(zeilen) { l in
                    zeile(l)
                    Divider()
                }
            }
            .padding(.horizontal, 10)
        }
        .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
    }

    private func links(_ sp: LaufSpalte) -> Bool { sp.key == "#" || sp.key == "datum" }

    private func kopf(_ sp: LaufSpalte) -> some View {
        let aktiv: Bool = sp.key == sortKey
        let text: String = aktiv ? sp.kopf + (sortAuf ? " ▲" : " ▼") : sp.kopf
        return Button { onSort(sp.key) } label: {
            Text(text).font(.caption2).lineLimit(2).multilineTextAlignment(links(sp) ? .leading : .trailing)
                .foregroundStyle(aktiv ? Color.primary : Color.secondary)
                .frame(width: sp.breite, alignment: links(sp) ? .leading : .trailing)
        }
        .buttonStyle(.plain)
    }

    private func zeile(_ l: LangerLauf) -> some View {
        HStack(spacing: 6) {
            ForEach(spalten) { sp in zelle(sp, l) }
        }
        .padding(.vertical, 6)
        .background(farbe(l))
        .contentShape(Rectangle())
        .onTapGesture { onTap(l.id) }
    }

    @ViewBuilder private func zelle(_ sp: LaufSpalte, _ l: LangerLauf) -> some View {
        if sp.key == "datum" {
            LaufLink(lauf: l, text: sp.text(l)).frame(width: sp.breite, alignment: .leading)
        } else {
            Text(sp.text(l)).font(.caption).monospacedDigit().fontWeight(sp.fett ? .semibold : .regular).lineLimit(1)
                .frame(width: sp.breite, alignment: links(sp) ? .leading : .trailing)
        }
    }
}

/// Puls ueber die Zeit ab Laufbeginn, je Lauf eine Zeile (web CompareHrStrips). Rechts ohne Zeiger der Ø-Puls bzw. der
/// Anstieg am Ende, beim Ziehen die Werte an der Zeitposition. Laeufe ohne Puls fehlen.
private struct LaufPulsStreifen: View {
    struct Zeile: Identifiable {
        let id: String
        let label: String
        let werte: [Int?]
        let farbe: Color
    }
    let zeilen: [Zeile]
    let bereich: (Int, Int)
    let lang: String
    let onTap: (String) -> Void
    @AppStorage("hrRise") private var anstieg = false
    @State private var zeiger: Int? = nil

    private var maxLen: Int { max(1, zeilen.map { $0.werte.count }.max() ?? 1) }

    private func reihe(_ z: Zeile) -> [Int?] {
        guard anstieg, let erster = z.werte.compactMap({ $0 }).first else { return z.werte }
        return z.werte.map { (v: Int?) -> Int? in v.map { $0 - erster } }
    }

    private var skala: (Int, Int) {
        guard anstieg else { return bereich }
        let alle: [Int] = zeilen.flatMap { reihe($0).compactMap { $0 } }
        let lo: Int = min(alle.min() ?? 0, 0)
        return (lo, max(alle.max() ?? 0, lo + 10))
    }

    var body: some View {
        if !zeilen.isEmpty {
            let b: (Int, Int) = skala
            VStack(alignment: .leading, spacing: 8) {
                kopf(b)
                ForEach(zeilen) { z in zeile(z, b) }
                Text(zeiger.map { Self.uhr($0) } ?? "0:00 – " + Self.uhr(maxLen))
                    .font(.caption).monospacedDigit().foregroundStyle(.secondary)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
        }
    }

    private func kopf(_ b: (Int, Int)) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(Loc.t("field.2", lang)).font(.subheadline.weight(.semibold))
            HStack(spacing: 8) {
                Picker("", selection: $anstieg) {
                    Text(Loc.t("hr.viewPeak", lang)).tag(false)
                    Text(Loc.t("hr.viewRise", lang)).tag(true)
                }
                .pickerStyle(.segmented).labelsHidden().frame(maxWidth: 200)
                Spacer(minLength: 4)
                Text(vorzeichen(b.0) + "–" + vorzeichen(b.1) + " bpm").font(.caption2).monospacedDigit().foregroundStyle(.secondary)
            }
        }
    }

    private func vorzeichen(_ v: Int) -> String { anstieg && v > 0 ? "+" + String(v) : String(v) }

    private func zeile(_ z: Zeile, _ b: (Int, Int)) -> some View {
        let r: [Int?] = reihe(z)
        return VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(z.label).font(.caption).lineLimit(1)
                Spacer(minLength: 4)
                Text(wertText(r)).font(.caption.weight(.semibold)).monospacedDigit()
            }
            streifen(r, b)
        }
        .padding(4)
        .background(z.farbe, in: RoundedRectangle(cornerRadius: 6))
        .contentShape(Rectangle())
        .onTapGesture { onTap(z.id) }
    }

    private func wertText(_ r: [Int?]) -> String {
        if let i = zeiger {
            guard i < r.count, let v = r[i] else { return "–" }
            return vorzeichen(v)
        }
        let w: [Int] = r.compactMap { $0 }
        guard let letzter = w.last else { return "–" }
        if anstieg { return vorzeichen(letzter) }
        let mittel: Double = Double(w.reduce(0, +)) / Double(w.count)
        return "Ø " + String(Int(mittel.rounded()))
    }

    private func streifen(_ r: [Int?], _ b: (Int, Int)) -> some View {
        let n: Int = maxLen
        let z0: Int? = zeiger
        return GeometryReader { geo in
            Canvas { (ctx: inout GraphicsContext, size: CGSize) in
                let breite: CGFloat = size.width / CGFloat(n)
                for (i, v) in r.enumerated() {
                    guard let x = v else { continue }
                    let t: Double = Double(x - b.0) / Double(max(b.1 - b.0, 1))
                    let rect = CGRect(x: CGFloat(i) * breite, y: 0, width: breite + 0.5, height: size.height)
                    ctx.fill(Path(rect), with: .color(Color(uiColor: uiRampColor(min(max(t, 0), 1)))))
                }
                if let i = z0 {
                    let x: CGFloat = (CGFloat(i) + 0.5) * breite
                    ctx.fill(Path(CGRect(x: x, y: 0, width: 1.5, height: size.height)), with: .color(.primary))
                }
            }
            .background(Color.secondary.opacity(0.15))
            .contentShape(Rectangle())
            // gleichzeitig mit dem Scrollen der Seite; erst ab 8 Punkten, damit ein Tipp die Zeile markiert
            .simultaneousGesture(DragGesture(minimumDistance: 8)
                .onChanged { g in
                    let f: CGFloat = g.location.x / max(geo.size.width, 1)
                    zeiger = max(0, min(n - 1, Int(f * CGFloat(n))))
                }
                .onEnded { _ in zeiger = nil })
        }
        .frame(height: 14)
    }

    private static func uhr(_ n: Int) -> String { String(n / 60) + ":" + String(format: "%02d", n % 60) }
}
