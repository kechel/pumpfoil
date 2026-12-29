import SwiftUI
import MapKit
import CoreLocation

// Verlauf: Trend-Charts je Kennzahl (kumuliert / 7-Tage- / 30-Tage-Fenster) — spiegelt web + Android.
struct VerlaufView: View {
    /// Als Reiter unter Home › Stats (App-Port, 04.11.2026): ohne eigenen NavigationStack, ohne Kopfleiste und ohne
    /// eigenes ScrollView — die Home-Seite scrollt schon.
    var eingebettet: Bool = false
    @AppStorage("appLang") private var lang = "de"
    // Beobachtet die Anzeige-Einheit der Pump-Kadenz -> Umschalten wirkt sofort (PumpUnit.swift).
    @AppStorage(PumpUnit.storeKey) private var pumpUnit = "hz"
    @State private var items: [HistoryPoint] = []
    @State private var loading = false
    @State private var error: String?
    @State private var mode: VMode = .w7
    // Trainingskurve: HIER geladen, nicht in der Karte selbst. Grund: die Karte zeichnet
    // nichts, solange keine Daten da sind — ein Element ohne Inhalt legt ein LazyVStack
    // unter Umstaenden gar nicht an, dann feuert dessen `.task` nie und die Karte bleibt
    // fuer immer leer (Jans Screenshot vom 18.08.: Karte fehlte zwischen "Pumps" und der
    // Spot-Entwicklung). Diese Ansicht wird immer gerendert, also laedt sie zuverlaessig.
    @State private var hrDaten: HrProgress?
    // Erfolg auf dem Foil je Sportart (20.10.2026), hier geladen aus demselben Grund wie hrDaten.
    @State private var sportVerlauf: [SportVerlaufPunkt] = []
    // Je Sportart getrennt (web bcee22b1e, iOS 19.12.2026 — Jan: „schmeisst alle sportarten durcheinander"). Voreinstellung:
    // die Sportart mit den meisten Sessions; die Wahl bleibt gemerkt (gleicher Schluessel wie im Web). "" = noch nichts gewaehlt.
    @AppStorage("historySport") private var sportWahl: String = ""
    // Fuer welche Sportart die Pulskurve geladen ist bzw. gerade laedt — verhindert doppeltes Laden beim Wechsel.
    @State private var hrFuer: String = ""

    /// Sportarten nach Zahl der Sessions, haeufigste zuerst (Gleichstand: alphabetisch, wie Web).
    private var sportarten: [String] {
        var n: [String: Int] = [:]
        for hp in items { n[hp.sport ?? "pumpfoil", default: 0] += 1 }
        let paare: [(key: String, value: Int)] = n.sorted { a, b in a.value != b.value ? a.value > b.value : a.key < b.key }
        return paare.map { $0.key }
    }

    /// Angezeigte Sportart: die gemerkte, wenn es sie in den Daten gibt, sonst die haeufigste.
    private var aktSport: String {
        let liste: [String] = sportarten
        if !sportWahl.isEmpty && liste.contains(sportWahl) { return sportWahl }
        return liste.first ?? "pumpfoil"
    }

    // Gemeinsame Zeitachse (epoch s), chronologisch alt→neu — nur die gewaehlte Sportart.
    private var data: [(t: Double, h: HistoryPoint)] {
        let sp: String = aktSport
        let gefiltert: [HistoryPoint] = items.filter { ($0.sport ?? "pumpfoil") == sp }
        return gefiltert.compactMap { hp in epochS(hp.started_at).map { (t: $0, h: hp) } }
            .sorted { $0.t < $1.t }
    }
    private var domain: (Double, Double) {
        guard let f = data.first?.t, let l = data.last?.t else { return (0, 1) }
        return (f, l)
    }

    // Inhalt in typisierte Teile zerlegt: Ladezustände, Chip-Zeile und zwei Karten-Listen standen
    // als EIN ViewBuilder-Ausdruck da (samt String-Verkettung im Zwischentitel).
    var body: some View {
        if eingebettet {
            eingebettetInhalt
                .task { if items.isEmpty { await load() } }
                .onChange(of: aktSport) { _ in Task { await ladePuls() } }
        } else {
            eigeneSeite
                .onChange(of: aktSport) { _ in Task { await ladePuls() } }
        }
    }

    @ViewBuilder private var eingebettetInhalt: some View {
        if loading && items.isEmpty {
            ProgressView().frame(maxWidth: .infinity).padding()
        } else if let error {
            Text(error).foregroundStyle(.secondary)
        } else if data.count < 2 {
            VStack(alignment: .leading, spacing: 10) {
                sportChips
                Text(Loc.t("verlauf.empty", lang)).foregroundStyle(.secondary).padding(.vertical)
                modeChips
                SportErfolgView(punkte: sportVerlauf, mode: mode, lang: lang)
            }
        } else {
            VStack(alignment: .leading, spacing: 10) { chartsInhalt }
        }
    }

    private var eigeneSeite: some View {
        NavigationStack {
            Group {
                if loading && items.isEmpty {
                    ProgressView()
                } else if let error {
                    Text(error).foregroundStyle(.secondary).padding()
                } else if data.count < 2 {
                    // Wer (fast) nur Wind/SUP/Wake faehrt: den Erfolg auf dem Foil trotzdem zeigen (20.10.2026).
                    ScrollView {
                        VStack(alignment: .leading, spacing: 10) {
                            sportChips
                            Text(Loc.t("verlauf.empty", lang)).foregroundStyle(.secondary).padding(.vertical)
                            modeChips
                            SportErfolgView(punkte: sportVerlauf, mode: mode, lang: lang)
                        }
                        .padding(.horizontal, 12)
                    }
                } else {
                    chartsScroll
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .navigationTitle(Loc.t("nav.history", lang))
            .brandToolbar(Loc.t("nav.history", lang))
            .refreshable { await load() }
            .task { if items.isEmpty { await load() } }
        }
    }

    private var chartsScroll: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 10) { chartsInhalt }
                .padding(.horizontal, 12)
                .padding(.bottom, 16)
        }
    }

    @ViewBuilder private var chartsInhalt: some View {
        sportChips
        modeChips
        bestCharts
        Text(aggTitle)
            .font(.title3).fontWeight(.semibold).padding(.top, 6)
        sumCharts
        // Trainingskurve: eigene Abfrage (hr-progress), deshalb eigene Karte mit
        // eigenem Ladezustand — sie haengt nicht am Zeitraum der uebrigen Diagramme.
        SportErfolgView(punkte: sportVerlauf, mode: mode, lang: lang)
        HrProgressCardView(lang: lang, daten: hrDaten)
        SpotProgressionView(lang: lang)
    }

    private var modeChips: some View {
        HStack(spacing: 8) {
            modeChip(.cumulative, Loc.t("verlauf.cumulative", lang))
            modeChip(.w7, "7 \(Loc.t("verlauf.daysAbbr", lang))")
            modeChip(.w30, "30 \(Loc.t("verlauf.daysAbbr", lang))")
        }
        .padding(.top, 8)
    }

    // Sportart-Auswahl ueber den Kurven (web bcee22b1e) — nur, wenn es mehr als eine gibt.
    @ViewBuilder private var sportChips: some View {
        let liste: [String] = sportarten
        if liste.count > 1 {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(liste, id: \.self) { sp in sportChip(sp) }
                }
            }
            .padding(.top, 8)
        }
    }

    private func sportChip(_ sp: String) -> some View {
        let aktiv: Bool = sp == aktSport
        return Button { sportWahl = sp } label: {
            Text(Loc.t("cls.sport.\(sp)", lang))
                .font(.subheadline)
                .padding(.horizontal, 14).padding(.vertical, 7)
                .background(aktiv ? Color.accentColor : Color(.secondarySystemBackground))
                .foregroundStyle(aktiv ? Color.white : Color.primary)
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    private var bestCharts: some View {
        ForEach(VerlaufView.metrics) { m in card(m) }
    }

    private var sumCharts: some View {
        ForEach(VerlaufView.metricsSum) { m in card(m) }
    }

    private func card(_ m: VMetric) -> MetricChartCard {
        MetricChartCard(data: data, metric: m, mode: mode, domain: domain, lang: lang)
    }

    // String-Verkettung vorab, nicht im ViewBuilder.
    private var aggTitle: String { Loc.t("verlauf.aggTitle", lang) + aggSuffix }

    private var aggSuffix: String {
        switch mode {
        case .w7: return " · 7 \(Loc.t("verlauf.daysAbbr", lang))"
        case .w30: return " · 30 \(Loc.t("verlauf.daysAbbr", lang))"
        case .cumulative: return ""
        }
    }

    private func modeChip(_ m: VMode, _ label: String) -> some View {
        Button { mode = m } label: {
            Text(label)
                .font(.subheadline)
                .padding(.horizontal, 14).padding(.vertical, 7)
                .background(mode == m ? Color.accentColor : Color(.secondarySystemBackground))
                .foregroundStyle(mode == m ? Color.white : Color.primary)
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    private func load() async {
        loading = true; defer { loading = false }
        hrFuer = ""   // Pulskurve neu laden (auch beim Herunterziehen) — VOR den Daten, die den Sportart-Wechsel ausloesen koennen
        do { items = try await Api.history(); error = nil }
        catch { self.error = error.localizedDescription }
        sportVerlauf = (try? await Api.sportVerlauf()) ?? sportVerlauf
        // Bewusst NACH den Verlaufsdaten und mit `try?`: schlaegt die Trainingskurve fehl, bleibt
        // der Rest der Ansicht heil — sie ist ein Zusatz, kein Kern.
        await ladePuls()
    }

    // Trainingskurve fuer die gewaehlte Sportart (web bcee22b1e: HrProgress bekommt `sport`). Laeuft beim Laden und bei
    // jedem Sportart-Wechsel; schon geladen bzw. unterwegs fuer diese Sportart -> nichts tun.
    private func ladePuls() async {
        let sp: String = aktSport
        if hrFuer == sp { return }
        hrFuer = sp
        let neu: HrProgress? = try? await Api.hrProgress(sport: sp, grid: true)
        if hrFuer == sp { hrDaten = neu }   // inzwischen gewechselt -> veraltete Antwort verwerfen
    }

    // ISO → epoch seconds; nicht parsbar → nil (Punkt fällt raus).
    private func epochS(_ iso: String) -> Double? {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: iso) { return d.timeIntervalSince1970 }
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: iso)?.timeIntervalSince1970
    }

    // Best-pro-Session-Metriken (kumuliert = laufender Bestwert, Fenster = Max im Fenster).
    static let metrics: [VMetric] = [
        VMetric("home.farthestRun", 0x22D3EE, .max, { $0.distance }, fmt: { String(format: "%.0f m", $0) }),
        VMetric("home.longestRun", 0x34D399, .max, { $0.duration }, fmt: { mmssMin($0) }),
        VMetric("home.longestGlide", 0xA78BFA, .max, { $0.glide }, fmt: { String(format: "%.1f s", $0) }),
        VMetric("verlauf.foilingPerSession", 0x60A5FA, .max, { $0.foiling_km }, fmt: { String(format: "%.1f km", $0) }),
        VMetric("sd.avgSpeed", 0xF59E0B, .max, { $0.avg_speed.map { $0 * 3.6 } }, fmt: { String(format: "%.1f km/h", $0) }),
        // Statische Liste ohne View-Kontext -> Sprache/Einheit kommen aus PumpUnit (UserDefaults).
        VMetric("sd.avgPump", 0xF472B6, .max, { $0.avg_pump_hz }, fmt: { PumpUnit.fmt($0, PumpUnit.curLang) }),
        VMetric("verlauf.pumpsPerSession", 0xFB7185, .ratio, { _ in nil },
                num: { Double($0.pumps) }, den: { _ in 1.0 }, fmt: { String(format: "%.0f", $0) }),
        // Ø Laufzeit (Nutzerwunsch 20.11.2026): Σ Laufzeit / Σ Laeufe im Fenster
        VMetric("verlauf.avgRunTime", 0xCA8A04, .ratio, { _ in nil },
                num: { $0.run_s }, den: { $0.run_n.map(Double.init) }, fmt: { mmssMin($0) }),
        VMetric("sd.avgDistPerPump", 0x2DD4BF, .ratio, { _ in nil },
                num: { $0.foiling_km }, den: { Double($0.pumps) }, fmt: { String(format: "%.1f m", $0 * 1000) }),
    ]

    // Summen über das Fenster bzw. kumuliert.
    static let metricsSum: [VMetric] = [
        VMetric("nav.sessions", 0x60A5FA, .count, { _ in 1.0 }, fmt: { String(format: "%.0f", $0) }),
        VMetric("home.runs", 0x34D399, .sum, { Double($0.runs) }, fmt: { String(format: "%.0f", $0) }),
        VMetric("verlauf.kmFoiling", 0x22D3EE, .sum, { $0.foiling_km }, fmt: { String(format: "%.1f km", $0) }),
        VMetric("home.pumps", 0xA78BFA, .sum, { Double($0.pumps) }, fmt: { String(format: "%.0f", $0) }),
    ]
}

enum VMode { case cumulative, w7, w30 }
enum VKind { case max, sum, count, avg, ratio }

private func mmssMin(_ s: Double) -> String { fmtLaufDauerEinheit(s) }
private func hexColor(_ hex: UInt) -> Color {
    Color(red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255, blue: Double(hex & 0xFF) / 255)
}

// Eine Verlauf-Kennzahl: Aggregationsart + Formatierung/Farbe.
struct VMetric: Identifiable {
    let labelKey: String
    let hex: UInt
    let kind: VKind
    let value: (HistoryPoint) -> Double?
    let num: ((HistoryPoint) -> Double?)?
    let den: ((HistoryPoint) -> Double?)?
    let fmt: (Double) -> String
    var id: String { labelKey }
    var color: Color { hexColor(hex) }

    init(_ labelKey: String, _ hex: UInt, _ kind: VKind,
         _ value: @escaping (HistoryPoint) -> Double?,
         num: ((HistoryPoint) -> Double?)? = nil, den: ((HistoryPoint) -> Double?)? = nil,
         fmt: @escaping (Double) -> String) {
        self.labelKey = labelKey; self.hex = hex; self.kind = kind
        self.value = value; self.num = num; self.den = den; self.fmt = fmt
    }
}

struct VPt { let t: Double; let v: Double }

private let DAY_S: Double = 86400
private func winS(_ mode: VMode) -> Double { (mode == .w7 ? 7 : 30) * DAY_S }

// Zeitreihe für eine Metrik (kumuliert oder gleitendes Fenster über das Tagesraster).
// In benannte Teilschritte zerlegt und durchgängig explizit typisiert: die vorherige Fassung war
// EIN Ausdrucksgeflecht aus compactMap mit unbenannten Tupeln, lokalen at()-Funktionen und
// Switch-Zuweisungen — für den Type-Checker mit Abstand der teuerste Posten der Datei.
// Rechenweg und Ergebnisse sind identisch.
func vSeries(_ data: [(t: Double, h: HistoryPoint)], _ m: VMetric, _ mode: VMode, _ domain: (Double, Double)) -> [VPt] {
    if m.kind == .ratio { return vRatioSeries(data, m, mode, domain) }
    return vValueSeries(data, m, mode, domain)
}

// Tagesraster über die Domain; letzter Punkt liegt exakt auf domain.1 (nur Fenster-Modi).
private func vGrid(_ domain: (Double, Double), _ at: (Double) -> VPt) -> [VPt] {
    var out: [VPt] = []
    var tt: Double = domain.0
    while tt < domain.1 { out.append(at(tt)); tt += DAY_S }
    out.append(at(domain.1))
    return out
}

// MARK: - Verhältnis-Metriken (z. B. m/Pump): Zähler und Nenner getrennt summieren

private func vRatioPairs(_ data: [(t: Double, h: HistoryPoint)], _ m: VMetric) -> [(t: Double, n: Double, d: Double)] {
    data.compactMap { p -> (t: Double, n: Double, d: Double)? in
        guard let n = m.num?(p.h), let d = m.den?(p.h), n.isFinite, d.isFinite, n > 0, d > 0 else { return nil }
        return (t: p.t, n: n, d: d)
    }
}

private func vRatio(_ sn: Double, _ sd: Double) -> Double { sd > 0 ? sn / sd : 0 }

private func vRatioSeries(_ data: [(t: Double, h: HistoryPoint)], _ m: VMetric,
                          _ mode: VMode, _ domain: (Double, Double)) -> [VPt] {
    let valid: [(t: Double, n: Double, d: Double)] = vRatioPairs(data, m)
    if valid.count < 2 { return [] }
    if mode == .cumulative {
        var sn: Double = 0, sd: Double = 0
        return valid.map { p in
            sn += p.n; sd += p.d
            return VPt(t: p.t, v: vRatio(sn, sd))
        }
    }
    let w: Double = winS(mode)
    return vGrid(domain) { tt in
        var sn: Double = 0, sd: Double = 0
        for p in valid where p.t > tt - w && p.t <= tt { sn += p.n; sd += p.d }
        return VPt(t: tt, v: vRatio(sn, sd))
    }
}

// MARK: - Wert-Metriken (max/sum/count/avg)

private func vValues(_ data: [(t: Double, h: HistoryPoint)], _ m: VMetric) -> [(t: Double, v: Double)] {
    data.compactMap { p -> (t: Double, v: Double)? in
        guard let v = m.value(p.h), v.isFinite else { return nil }
        return (t: p.t, v: v)
    }
}

// Aggregat je Art; `.avg` ohne Punkte -> 0 (kumuliert ist n immer >= 1, also gleiches Ergebnis).
private func vAgg(_ kind: VKind, sum: Double, n: Int, mx: Double) -> Double {
    switch kind {
    case .avg: return n > 0 ? sum / Double(n) : 0
    case .count: return Double(n)
    case .max: return mx
    default: return sum
    }
}

private func vValueSeries(_ data: [(t: Double, h: HistoryPoint)], _ m: VMetric,
                          _ mode: VMode, _ domain: (Double, Double)) -> [VPt] {
    let valid: [(t: Double, v: Double)] = vValues(data, m)
    if valid.count < 2 { return [] }
    if mode == .cumulative {
        var sum: Double = 0, mx: Double = 0
        var n: Int = 0
        return valid.map { p in
            sum += p.v; n += 1; if p.v > mx { mx = p.v }
            return VPt(t: p.t, v: vAgg(m.kind, sum: sum, n: n, mx: mx))
        }
    }
    let w: Double = winS(mode)
    return vGrid(domain) { tt in
        var sum: Double = 0, mx: Double = 0
        var n: Int = 0
        for p in valid where p.t > tt - w && p.t <= tt { sum += p.v; n += 1; if p.v > mx { mx = p.v } }
        return VPt(t: tt, v: vAgg(m.kind, sum: sum, n: n, mx: mx))
    }
}

struct MetricChartCard: View {
    let data: [(t: Double, h: HistoryPoint)]
    let metric: VMetric
    let mode: VMode
    let domain: (Double, Double)
    let lang: String

    private var pts: [VPt] { vSeries(data, metric, mode, domain) }

    // Reihe EINMAL berechnen und weitergeben (vorher dreimal `pts` im selben Body) und Kopf-/
    // Achsenzeile als typisierte Teile — der Ternary steckt jetzt in einem String-Helfer.
    var body: some View {
        let series: [VPt] = pts
        return VStack(alignment: .leading, spacing: 6) {
            titleRow(series)
            LineChartView(pts: series, color: metric.color, domain: domain, lang: lang).frame(height: 110)
            axisRow(series)
        }
        .padding(12)
        .background(Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    private func titleRow(_ series: [VPt]) -> some View {
        HStack {
            Text(Loc.t(metric.labelKey, lang)).font(.subheadline).fontWeight(.semibold)
            Spacer()
            Text(valueText(series)).font(.subheadline).fontWeight(.semibold).foregroundStyle(metric.color)
        }
    }

    @ViewBuilder private func axisRow(_ series: [VPt]) -> some View {
        if series.count >= 2 {
            HStack {
                Text(axisDate(domain.0, shortSpan)).font(.caption2).foregroundStyle(.secondary)
                Spacer()
                Text(axisDate(domain.1, shortSpan)).font(.caption2).foregroundStyle(.secondary)
            }
        }
    }

    private func valueText(_ series: [VPt]) -> String {
        let cur: Double = series.last?.v ?? 0
        return cur > 0 ? metric.fmt(cur) : "–"
    }

    // Kurze Zeitspanne -> Tag+Monat (wie Web), sonst Monat+Jahr.
    private var shortSpan: Bool {
        let span: Double = domain.1 - domain.0
        return span <= 120 * 86400
    }

    private func axisDate(_ s: Double, _ shortSpan: Bool) -> String {
        let f = DateFormatter(); f.locale = TimeFmt.sprache; f.dateFormat = shortSpan ? "dd. MMM" : "MMM yy"
        return f.string(from: Date(timeIntervalSince1970: s))
    }
}

struct LineChartView: View {
    let pts: [VPt]
    let color: Color
    let domain: (Double, Double)
    let lang: String
    /// Nullpunkt der y-Achse. Standard 0 (alle bisherigen Diagramme). Die Trainingskurve gibt einen
    /// hoeheren Wert mit: Puls liegt zwischen ~110 und ~175 bpm, bei 0 beginnend waere die Kurve
    /// ein flacher Strich und der Verlauf unsichtbar (genauso macht es die PWA).
    var vmin: Double = 0

    var body: some View {
        if pts.count < 2 {
            Text(Loc.t("verlauf.empty", lang)).font(.caption2).foregroundStyle(.secondary)
        } else {
            Canvas { ctx, size in
                // Diagramm-Arithmetik durchgängig explizit (CGFloat vs. Double) — gemischte
                // Literale in einem Ausdruck sind für den Type-Checker teuer.
                let w: CGFloat = size.width, h: CGFloat = size.height, padB: CGFloat = 6
                let tmin: Double = domain.0, tmax: Double = max(domain.1, tmin + 1)
                let vpeak: Double = pts.map { $0.v }.max() ?? 1
                let vmax: Double = max(vpeak * 1.05, vmin + 1e-6)
                let spanne: Double = vmax - vmin
                func px(_ t: Double) -> CGFloat { CGFloat((t - tmin) / (tmax - tmin)) * w }
                func py(_ v: Double) -> CGFloat { h - padB - CGFloat((v - vmin) / spanne) * (h - padB) }
                var line = Path(), area = Path()
                for (i, p) in pts.enumerated() {
                    let x: CGFloat = px(p.t), y: CGFloat = py(p.v)
                    if i == 0 { line.move(to: CGPoint(x: x, y: y)); area.move(to: CGPoint(x: x, y: h - padB)); area.addLine(to: CGPoint(x: x, y: y)) }
                    else { line.addLine(to: CGPoint(x: x, y: y)); area.addLine(to: CGPoint(x: x, y: y)) }
                }
                area.addLine(to: CGPoint(x: px(pts.last!.t), y: h - padB)); area.closeSubpath()
                ctx.fill(area, with: .color(color.opacity(0.13)))
                ctx.stroke(line, with: .color(color), style: StrokeStyle(lineWidth: 3, lineCap: .round))
                var base = Path(); base.move(to: CGPoint(x: 0, y: h - padB)); base.addLine(to: CGPoint(x: w, y: h - padB))
                ctx.stroke(base, with: .color(Color(red: 0.2, green: 0.255, blue: 0.333)), lineWidth: 1)
            }
        }
    }
}

private func spotRamp(_ t: Double) -> UIColor {
    let tt = min(max(t, 0), 1)
    return UIColor(hue: (1 - tt) * 240 / 360, saturation: 0.85, brightness: 0.95, alpha: 1)
}

// „Entwicklung am Spot": eigene Sessions eines Spots chronologisch durchschalten, FIXER
// Ausschnitt (Union aller Spuren), Farbe = Speed. Spiegelt PWA/SpotProgression.tsx + Android.
struct SpotProgressionView: View {
    let lang: String
    @State private var spots: [SpotCount] = []
    @State private var spot = ""
    @State private var tracks: [SpotTrack]? = nil
    @State private var idx = 0
    @State private var playing = false
    @State private var mul = 1

    // Globale Speed-Skala (km/h) über ALLE Spuren -> eine Skala für alle.
    private var speedRange: (Double, Double) {
        var mn: Double = Double.infinity, mx: Double = -Double.infinity
        for tr in tracks ?? [] {
            for p in tr.track { if p.count > 2, let s = p[2] { let k: Double = s * 3.6; mn = min(mn, k); mx = max(mx, k) } }
        }
        guard mn.isFinite && mx.isFinite else { return (8, 25) }
        let lo: Double = mn.rounded(.down)
        return (lo, max(mx.rounded(.up), lo + 1))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(Loc.t("hist.spotAnim", lang)).font(.title3).fontWeight(.semibold)
            if !spots.isEmpty {
                Picker(Loc.t("hist.spotAnim", lang), selection: $spot) {
                    ForEach(spots) { s in Text("\(s.spot) (\(s.count))").tag(s.spot) }
                }
                .pickerStyle(.menu)
            }
            content
        }
        .padding(12)
        .background(Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 14))
        .task { await loadSpots() }
        .onChange(of: spot) { _ in Task { await loadTracks() } }
        .task(id: "\(playing)-\(mul)") { await autoplay() }
    }

    @ViewBuilder private var content: some View {
        if spot.isEmpty {
            Text(Loc.t("hist.spotAnimHint", lang)).font(.caption).foregroundStyle(.secondary)
        } else if tracks == nil {
            ProgressView().frame(maxWidth: .infinity).padding()
        } else if (tracks?.isEmpty ?? true) {
            Text(Loc.t("sessions.none", lang)).font(.caption).foregroundStyle(.secondary)
        } else {
            let trs: [SpotTrack] = tracks!
            let safe: Int = min(max(idx, 0), trs.count - 1)
            SpotProgressMap(all: trs, current: trs[safe], speedRange: speedRange, regionKey: spot)
                .frame(height: 300).clipShape(RoundedRectangle(cornerRadius: 12))
                .mitKartenUmschalter()
                .schutzgebietSteuerung(lang: lang)
            legend
            playbackControls(trs, safe)
            Text(statusText(trs, safe))
                .font(.caption2).foregroundStyle(.secondary)
        }
    }

    // Abspiel-Leiste: Play/Pause, Tempo, Position. Ternaries und Binding als Helfer heraus.
    private func playbackControls(_ trs: [SpotTrack], _ safe: Int) -> some View {
        HStack(spacing: 8) {
            Button { togglePlay(trs) } label: {
                Image(systemName: playing ? "pause.fill" : "play.fill").font(.title3)
            }
            .buttonStyle(.plain)
            ForEach([1, 2, 4], id: \.self) { m in speedButton(m) }
            Slider(value: idxBinding(safe), in: 0...Double(max(trs.count - 1, 1)), step: 1)
        }
    }

    private func speedButton(_ m: Int) -> some View {
        Button { mul = m } label: {
            Text("\(m)×").font(.caption).fontWeight(.semibold)
                .padding(.horizontal, 10).padding(.vertical, 5)
                .background(mul == m ? Color.accentColor : Color(.tertiarySystemBackground))
                .foregroundStyle(mul == m ? Color.white : Color.primary)
                .clipShape(Capsule())
        }.buttonStyle(.plain)
    }

    private func idxBinding(_ safe: Int) -> Binding<Double> {
        Binding(get: { Double(safe) }, set: { playing = false; idx = Int($0.rounded()) })
    }

    private func togglePlay(_ trs: [SpotTrack]) {
        if idx >= trs.count - 1 { idx = 0 }
        playing.toggle()
    }

    // Vierteilige Interpolation vorab (Datum · km · Position).
    private func statusText(_ trs: [SpotTrack], _ safe: Int) -> String {
        let km: String = String(format: "%.1f", trs[safe].foiling_km)
        return "\(spotDateStr(trs[safe].started_at)) · \(km) km · \(safe + 1)/\(trs.count)"
    }

    private var legend: some View {
        HStack(spacing: 8) {
            Text("\(Int(speedRange.0))").font(.caption2)
            LinearGradient(colors: [Color(spotRamp(0)), Color(spotRamp(0.5)), Color(spotRamp(1))],
                           startPoint: .leading, endPoint: .trailing)
                .frame(height: 8).clipShape(Capsule())
            Text("\(Int(speedRange.1))").font(.caption2)
            Text("km/h").font(.caption2).foregroundStyle(.secondary)
        }
    }

    private func loadSpots() async {
        guard spots.isEmpty else { return }
        if let s = try? await Api.mySpots() { spots = s; if spot.isEmpty, let first = s.first { spot = first.spot } }
    }
    private func loadTracks() async {
        guard !spot.isEmpty else { return }
        tracks = nil; idx = 0; playing = false
        tracks = (try? await Api.spotTracks(spot)) ?? []
    }
    private func autoplay() async {
        guard playing, let trs = tracks, !trs.isEmpty else { return }
        while playing {
            try? await Task.sleep(nanoseconds: UInt64(max(120, 1100 / mul)) * 1_000_000)
            if Task.isCancelled { return }
            if idx >= trs.count - 1 { playing = false; return }
            idx += 1
        }
    }
    private func spotDateStr(_ iso: String?) -> String {
        guard let iso else { return "" }
        let iso8601 = ISO8601DateFormatter()
        iso8601.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let date = iso8601.date(from: iso) ?? {
            iso8601.formatOptions = [.withInternetDateTime]; return iso8601.date(from: iso)
        }()
        guard let date else { return "" }
        let f = DateFormatter(); f.dateFormat = "dd.MM.yyyy"
        return f.string(from: date)
    }
}

// Karte für die Verlaufs-Animation: nur aktuelle Session farbig (Speed), FIXER Ausschnitt
// (Union aller Spuren, nur einmal je Spot gesetzt).
struct SpotProgressMap: UIViewRepresentable {
    // Karten-Ebene appweit (s. MapTiles.swift). Aenderung loest updateUIView aus.
    @AppStorage(MapTiles.schluessel) private var ebene = MapTiles.karte
    let all: [SpotTrack]
    let current: SpotTrack
    let speedRange: (Double, Double)
    let regionKey: String

    func makeUIView(context: Context) -> MKMapView {
        let map = MKMapView(); map.delegate = context.coordinator
        context.coordinator.schutz = SchutzLader(map: map)   // Schutzgebiete (Schutzgebiete.swift)
        map.isRotateEnabled = false; map.isPitchEnabled = false
        return map
    }

    func updateUIView(_ map: MKMapView, context: Context) {
        map.mapType = MapTiles.typ(ebene)
        let co = context.coordinator
        // Fixer Ausschnitt: nur beim Spot-Wechsel neu setzen.
        if co.lastKey != regionKey {
            co.lastKey = regionKey
            var lats: [Double] = [], lons: [Double] = []
            // Ausschnitt ueber das, was auch GEZEICHNET wird — sonst zoomt der Rahmen auf
            // Steg- und Treibstrecken hinaus, die im Bild gar nicht vorkommen.
            for tr in all {
                let quelle = (tr.runs?.isEmpty == false) ? tr.runs!.flatMap { $0 } : tr.track
                for p in quelle where p.count >= 2 { if let la = p[0], let lo = p[1] { lats.append(la); lons.append(lo) } }
            }
            if let laMin = lats.min(), let laMax = lats.max(), let loMin = lons.min(), let loMax = lons.max() {
                let center = CLLocationCoordinate2D(latitude: (laMin + laMax) / 2, longitude: (loMin + loMax) / 2)
                let span = MKCoordinateSpan(latitudeDelta: max((laMax - laMin) * 1.3, 0.002),
                                            longitudeDelta: max((loMax - loMin) * 1.3, 0.002))
                map.setRegion(sichereRegion(center, span), animated: false)   // s. SpotsView.swift
            }
        }
        map.removeOverlays(map.overlays.filter { !($0 is SchutzPolygon) })
        co.colors.removeAll()
        // JE LAUF eine eigene Linie — zwischen zwei Laeufen wird NICHT verbunden.
        //
        // Vorher lief hier die komplette Aufnahme durch, und weil zwischen den Laeufen getrieben
        // und gepaddelt wird (bei einer gemessenen Session 83 % aller Punkte), verband eine Gerade
        // Stellen, die nach dem Herunterrechnen 14 Sekunden auseinanderlagen — das sah aus wie ein
        // GPS-Glitch (Meldung 31.08.). Gemessen an 25 Sessions faellt die groesste gezeichnete
        // Strecke damit von 52 m auf 6 m im Median.
        //
        // Ohne erkannte Laeufe die ganze Spur zeichnen (sonst waere die Karte genau bei
        // GPS-only-Sessions leer) — mit derselben grosszuegigen Schwelle wie im Session-Detail.
        func linie(_ pts: [[Double?]], _ maxLuecke: Double) {
            var i = 0
            while i < pts.count - 1 {
                let a = pts[i], b = pts[i + 1]
                if a.count >= 2, b.count >= 2, let la = a[0], let lo = a[1], let lb = b[0], let lob = b[1] {
                    let ca = CLLocationCoordinate2D(latitude: la, longitude: lo)
                    let cb = CLLocationCoordinate2D(latitude: lb, longitude: lob)
                    let weit = maxLuecke > 0 && CLLocation(latitude: la, longitude: lo)
                        .distance(from: CLLocation(latitude: lb, longitude: lob)) > maxLuecke
                    if !weit {
                        let pl = MKPolyline(coordinates: [ca, cb], count: 2)
                        let col: UIColor = (b.count > 2 ? b[2] : nil).map { spotRamp((($0 * 3.6) - speedRange.0) / max(speedRange.1 - speedRange.0, 1e-6)) } ?? .systemGray
                        co.colors[ObjectIdentifier(pl)] = col
                        map.addOverlay(pl)
                    }
                }
                i += 1
            }
        }
        if let runs = current.runs, !runs.isEmpty { for lauf in runs { linie(lauf, 0) } }
        else { linie(current.track, 200) }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    @MainActor final class Coordinator: NSObject, MKMapViewDelegate {

        var schutz: SchutzLader?

        func mapView(_ mapView: MKMapView, regionDidChangeAnimated animated: Bool) { schutz?.ausschnittGeaendert() }
        var colors: [ObjectIdentifier: UIColor] = [:]
        var lastKey: String = ""
        func mapView(_ mapView: MKMapView, rendererFor overlay: MKOverlay) -> MKOverlayRenderer {
            if let r = schutz?.renderer(for: overlay) { return r }
            guard let pl = overlay as? MKPolyline else { return MKOverlayRenderer(overlay: overlay) }
            let r = MKPolylineRenderer(polyline: pl)
            r.strokeColor = colors[ObjectIdentifier(pl)] ?? .systemBlue
            r.lineWidth = 4
            return r
        }
    }
}


// Erfolg auf dem Foil je Sportart (20.10.2026, wie PWA History.tsx): Quote je Fenster = Summe Erfolge / Summe
// Versuche. Sessions ohne Erfolg zaehlen mit, Tage ohne Session behalten im Fenster den letzten Wert.
private struct ErfolgsQuote: Identifiable {
    let id: String
    let labelKey: String
    let color: Color
    let wert: (SportVerlaufPunkt) -> (Double, Double)?   // (Erfolge, Versuche)
}

private func erfolgsQuoten(_ sport: String) -> [ErfolgsQuote] {
    switch sport {
    case "wingfoil", "kitefoil", "parawing":
        return [
            ErfolgsQuote(id: "halse", labelKey: "history.jibesOnFoil", color: Color(red: 0.98, green: 0.45, blue: 0.09)) { p in
                guard let d = p.halse, d > 0 else { return nil }; return (p.halse_durch ?? 0, d) },
            ErfolgsQuote(id: "wende", labelKey: "history.tacksOnFoil", color: Color(red: 0.66, green: 0.33, blue: 0.97)) { p in
                guard let d = p.wende, d > 0 else { return nil }; return (p.wende_durch ?? 0, d) },
        ]
    case "sup_paddle":
        return [ErfolgsQuote(id: "paddle", labelKey: "history.paddleUps", color: Color(red: 0.96, green: 0.62, blue: 0.04)) { p in
            guard let d = p.paddle, d > 0 else { return nil }; return (p.paddle_durch ?? 0, d) }]
    case "wakethief":
        return [ErfolgsQuote(id: "welle", labelKey: "history.onWake", color: Color(red: 0.91, green: 0.47, blue: 0.98)) { p in
            guard let d = p.lauf_s, d > 0 else { return nil }; return (p.welle_s ?? 0, d) }]
    default:
        return []
    }
}

private func erfolgsSerie(_ daten: [(t: Double, n: Double, d: Double)], _ mode: VMode, _ domain: (Double, Double)) -> [VPt] {
    if daten.count < 2 { return [] }
    if mode == .cumulative {
        var sn: Double = 0, sd: Double = 0
        return daten.map { x in sn += x.n; sd += x.d; return VPt(t: x.t, v: sd > 0 ? sn / sd : 0) }
    }
    let w: Double = (mode == .w7 ? 7 : 30) * 86400
    var letzter: Double = 0
    var out: [VPt] = []
    var tt: Double = domain.0
    while true {
        let ende: Double = min(tt, domain.1)
        var sn: Double = 0, sd: Double = 0
        for x in daten where x.t > ende - w && x.t <= ende { sn += x.n; sd += x.d }
        let v: Double = sd > 0 ? sn / sd : letzter
        letzter = v
        out.append(VPt(t: ende, v: v))
        if tt >= domain.1 { break }
        tt += 86400
    }
    return out
}

struct SportErfolgView: View {
    let punkte: [SportVerlaufPunkt]
    let mode: VMode
    let lang: String

    private var jeSport: [(sport: String, liste: [(t: Double, p: SportVerlaufPunkt)])] {
        // Mit und ohne Sekundenbruchteile (der Server liefert je nach Aufnahme beides).
        let f = ISO8601DateFormatter()
        let fb = ISO8601DateFormatter()
        fb.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        var m: [String: [(t: Double, p: SportVerlaufPunkt)]] = [:]
        for p in punkte {
            guard let d = f.date(from: p.started_at) ?? fb.date(from: p.started_at) else { continue }
            m[p.sport, default: []].append((t: d.timeIntervalSince1970, p: p))
        }
        let sortiert: [(sport: String, liste: [(t: Double, p: SportVerlaufPunkt)])] = m.map { (sport: $0.key, liste: $0.value.sorted { $0.t < $1.t }) }
        return sortiert.filter { !erfolgsQuoten($0.sport).isEmpty && $0.liste.count >= 2 }.sorted { $0.sport < $1.sport }
    }

    var body: some View {
        let gruppen = jeSport
        if !gruppen.isEmpty {
            VStack(alignment: .leading, spacing: 10) {
                Text(Loc.t("history.foilSuccess", lang)).font(.title3).fontWeight(.semibold).padding(.top, 6)
                ForEach(gruppen, id: \.sport) { g in block(g.sport, g.liste) }
            }
        }
    }

    private func block(_ sport: String, _ liste: [(t: Double, p: SportVerlaufPunkt)]) -> some View {
        let domain: (Double, Double) = (liste.first?.t ?? 0, liste.last?.t ?? 1)
        return VStack(alignment: .leading, spacing: 8) {
            Text(Loc.t("cls.sport.\(sport)", lang)).font(.subheadline)
                .padding(.horizontal, 8).padding(.vertical, 2)
                .background(Color.orange.opacity(0.2)).foregroundStyle(sportMarkeFarbe)
                .clipShape(RoundedRectangle(cornerRadius: 4))
            ForEach(erfolgsQuoten(sport)) { q in karte(q, liste, domain) }
        }
    }

    @ViewBuilder private func karte(_ q: ErfolgsQuote, _ liste: [(t: Double, p: SportVerlaufPunkt)], _ domain: (Double, Double)) -> some View {
        let daten: [(t: Double, n: Double, d: Double)] = liste.compactMap { x in q.wert(x.p).map { (t: x.t, n: $0.0, d: $0.1) } }
        let pts: [VPt] = erfolgsSerie(daten, mode, domain)
        if pts.count >= 2 {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text(Loc.t(q.labelKey, lang)).font(.subheadline).fontWeight(.semibold)
                    Spacer()
                    Text("\(Int(((pts.last?.v ?? 0) * 100).rounded())) %").font(.subheadline).fontWeight(.semibold).foregroundStyle(q.color)
                }
                LineChartView(pts: pts, color: q.color, domain: domain, lang: lang).frame(height: 110)
            }
            .padding(12)
            .background(Color(.secondarySystemBackground))
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }
}
