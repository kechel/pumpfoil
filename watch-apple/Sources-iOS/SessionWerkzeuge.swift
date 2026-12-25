import SwiftUI

// Werkzeuge an der eigenen Session, wie im Web (iOS 25.12.2026): Session trennen (SplitPanel), einen einzelnen Lauf kuerzen
// (LaufKuerzen.tsx) und die Skizze der ganzen Spur dazu (ZeitSkizze.tsx). Rechnung der Trennstellen: TrennPlan.swift.

// MARK: - API

extension Api {
    struct SplitAntwort: Decodable { let ids: [Int] }
    /// Session an mehreren Stellen (Session-ms) trennen; die Teile wertet der Server im Hintergrund aus.
    static func splitSession(_ id: Int, cutsMs: [Int], sports: [String]) async throws -> [Int] {
        let r: SplitAntwort = try await request("/api/sessions/\(id)/split", method: "POST",
                                                body: ["cuts": cutsMs, "sports": sports], auth: true)
        return r.ids
    }

    struct UnsplitAntwort: Decodable { let id: Int }
    static func unsplitSession(_ id: Int) async throws -> Int {
        let r: UnsplitAntwort = try await request("/api/sessions/\(id)/unsplit", method: "POST", body: nil, auth: true)
        return r.id
    }

    struct RohSpur: Decodable { let punkte: [[Double]] }
    /// Ganze Spur ohne Zuschnitt, ausgeduennt: [Session-ms, lat, lon] (nur Besitzer).
    static func rawTrack(_ id: Int) async throws -> [[Double]] {
        let r: RohSpur = try await request("/api/sessions/\(id)/raw-track", method: "GET", body: nil, auth: true)
        return r.punkte
    }
}

// MARK: - Skizze der ganzen Spur

struct ZeitSkizze: View {
    let sessionId: Int
    /// Farbe je Zeitpunkt (Session-ms)
    let farbe: (Double) -> Color
    /// Reglerstellungen (Session-ms)
    let marken: [Double]
    @State private var punkte: [[Double]] = []

    var body: some View {
        Canvas { (ctx: inout GraphicsContext, size: CGSize) in zeichnen(&ctx, size) }
            .frame(height: 170)
            .background(Color.secondary.opacity(0.08), in: RoundedRectangle(cornerRadius: 10))
            .task(id: sessionId) { punkte = (try? await Api.rawTrack(sessionId)) ?? [] }
            .accessibilityHidden(true)
    }

    private func zeichnen(_ ctx: inout GraphicsContext, _ size: CGSize) {
        let p: [[Double]] = punkte.filter { $0.count >= 3 }
        guard p.count >= 2 else { return }
        let rand: Double = 8
        let lat0: Double = p.reduce(0.0) { $0 + $1[1] } / Double(p.count)
        let k: Double = cos(lat0 * Double.pi / 180)
        let xs: [Double] = p.map { $0[2] * k }
        let ys: [Double] = p.map { -$0[1] }
        let x0: Double = xs.min() ?? 0, x1: Double = xs.max() ?? 0
        let y0: Double = ys.min() ?? 0, y1: Double = ys.max() ?? 0
        let w: Double = Double(size.width), h: Double = Double(size.height)
        let sx: Double = (w - 2 * rand) / max(1e-9, x1 - x0)
        let sy: Double = (h - 2 * rand) / max(1e-9, y1 - y0)
        let s: Double = min(sx, sy)
        let ox: Double = (w - (x1 - x0) * s) / 2, oy: Double = (h - (y1 - y0) * s) / 2
        let xy: [CGPoint] = p.indices.map { (i: Int) -> CGPoint in
            CGPoint(x: ox + (xs[i] - x0) * s, y: oy + (ys[i] - y0) * s)
        }
        for i in 1..<xy.count {
            var weg = Path()
            weg.move(to: xy[i - 1])
            weg.addLine(to: xy[i])
            ctx.stroke(weg, with: .color(farbe(p[i][0])), lineWidth: 2)
        }
        for m in marken {
            var best: Int = 0
            for i in p.indices where abs(p[i][0] - m) < abs(p[best][0] - m) { best = i }
            let kreis = Path(ellipseIn: CGRect(x: xy[best].x - 6, y: xy[best].y - 6, width: 12, height: 12))
            ctx.fill(kreis, with: .color(.white))
            ctx.stroke(kreis, with: .color(.black), lineWidth: 2)
        }
    }
}

// MARK: - Session trennen

struct SessionTrennenSheet: View {
    let session: SessionDetail
    let lang: String
    /// IDs der neuen Sessions
    let fertig: ([Int]) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var plan: TrennPlan
    @State private var frage = false
    @State private var busy = false
    @State private var fehler: String?

    private static let farben: [Color] = [
        Color(red: 0.13, green: 0.83, blue: 0.93), Color(red: 0.96, green: 0.62, blue: 0.04), Color(red: 0.64, green: 0.90, blue: 0.21),
        Color(red: 0.96, green: 0.45, blue: 0.71), Color(red: 0.51, green: 0.55, blue: 0.97), Color(red: 0.98, green: 0.44, blue: 0.52),
        Color(red: 0.20, green: 0.83, blue: 0.60), Color(red: 0.98, green: 0.75, blue: 0.14)]

    init(session: SessionDetail, dauerS: Double, lang: String, fertig: @escaping ([Int]) -> Void) {
        self.session = session
        self.lang = lang
        self.fertig = fertig
        _plan = State(initialValue: TrennPlan(gesamt: dauerS.rounded(), sport: session.sport_class ?? "pumpfoil"))
    }

    private func farbe(_ teil: Int) -> Color { Self.farben[teil % Self.farben.count] }

    /// Uhrzeit der Stelle (Pausen eingerechnet); bei verborgener Uhrzeit relativ zum Start.
    private func uhr(_ sek: Double) -> String {
        let wand: Double = Clockmap.wanduhrMs(session.pause_windows, sek * 1000)
        if session.zeitVerborgen { return TimeFmt.relativ(wand) }
        guard let start = session.startedDate else { return fmtLaufDauer(sek) }
        return TimeFmt.hhmmss(start.addingTimeInterval(wand / 1000), session.tz)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section { Text(Loc.t("split.hint", lang)).font(.subheadline).foregroundStyle(.secondary) }
                if plan.moeglich { stellenSection; teileSection; knopfSection }
                else { Section { Text(Loc.t("split.tooShort", lang)).foregroundStyle(.orange) } }
            }
            .navigationTitle(Loc.t("split.button", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button(Loc.t("common.cancel", lang)) { dismiss() }.disabled(busy) }
            }
            .alert(frageText, isPresented: $frage) {
                Button(Loc.t("split.do", lang), role: .destructive) { trennen() }
                Button(Loc.t("common.cancel", lang), role: .cancel) {}
            }
        }
        .interactiveDismissDisabled(busy)
    }

    private var frageText: String {
        let zeiten: String = plan.stellen.map { uhr($0) }.joined(separator: ", ")
        return Loc.t("split.confirm", lang).replacingOccurrences(of: "{at}", with: zeiten)
    }

    private var stellenSection: some View {
        Section {
            ForEach(plan.stellen.indices, id: \.self) { i in stelleZeile(i) }
            ZeitSkizze(sessionId: session.id, farbe: { (ms: Double) -> Color in farbe(plan.teil(ms / 1000)) },
                       marken: plan.stellen.map { $0 * 1000 })
            if plan.kannDazu {
                Button("+ " + Loc.t("split.addCut", lang)) { plan.dazu() }.buttonStyle(.borderless).disabled(busy)
            }
        }
    }

    @ViewBuilder private func stelleZeile(_ i: Int) -> some View {
        // Beim Entfernen zeichnet SwiftUI die Zeile noch einmal mit dem alten Index
        if plan.stellen.indices.contains(i) {
            let b: ClosedRange<Double> = plan.bereich(i)
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Text(Loc.t("split.at", lang) + " " + fmtLaufDauer(plan.stellen[i]) + " · " + uhr(plan.stellen[i]))
                        .font(.subheadline.monospacedDigit())
                    Spacer(minLength: 4)
                    if plan.stellen.count > 1 {
                        Button { plan.weg(i) } label: { Image(systemName: "xmark.circle") }
                            .buttonStyle(.borderless).disabled(busy)
                            .accessibilityLabel(Loc.t("split.removeCut", lang))
                    }
                }
                Slider(value: stelle(i), in: b.lowerBound...max(b.upperBound, b.lowerBound + 1)).disabled(busy)
            }
        }
    }

    private func stelle(_ i: Int) -> Binding<Double> {
        Binding(get: { plan.stellen.indices.contains(i) ? plan.stellen[i] : 0 }, set: { plan.setze(i, $0) })
    }

    private var teileSection: some View {
        Section {
            ForEach(plan.sportarten.indices, id: \.self) { i in teilZeile(i) }
        }
    }

    private func teilZeile(_ i: Int) -> some View {
        Picker(selection: sportart(i)) {
            ForEach(sortiereSports(SPORTS, lang: lang), id: \.self) { sp in Text(Loc.t("cls.sport." + sp, lang)).tag(sp) }
        } label: {
            HStack(spacing: 8) {
                Circle().fill(farbe(i)).frame(width: 10, height: 10)
                Text(Loc.t("split.part", lang).replacingOccurrences(of: "{n}", with: String(i + 1)))
            }
        }
        .disabled(busy)
    }

    private func sportart(_ i: Int) -> Binding<String> {
        Binding(get: { plan.sportarten.indices.contains(i) ? plan.sportarten[i] : "pumpfoil" },
                set: { if plan.sportarten.indices.contains(i) { plan.sportarten[i] = $0 } })
    }

    private var knopfSection: some View {
        Section {
            Button(Loc.t(busy ? "split.busy" : "split.do", lang)) { frage = true }.disabled(busy)
            if let fehler { Text(fehler).font(.callout).foregroundStyle(.red) }
        }
    }

    private func trennen() {
        busy = true
        fehler = nil
        Task {
            do {
                let ids: [Int] = try await Api.splitSession(session.id, cutsMs: plan.stellen.map { Int($0 * 1000) }, sports: plan.sportarten)
                busy = false
                dismiss()
                fertig(ids)
            } catch {
                fehler = Loc.t("split.fail", lang).replacingOccurrences(of: "{err}", with: error.localizedDescription)
                busy = false
            }
        }
    }
}

// MARK: - Einen Lauf am Anfang/Ende kuerzen

/// Kein neues Datenmodell: der abgeschnittene Rand wird ein aussortierter Bereich und laesst sich dort wieder aufnehmen.
struct LaufKuerzenSheet: View {
    struct Ziel: Identifiable {
        let id: Int                 // Lauf-Index
        let vonMs: Double           // erkannte Grenzen in Session-ms
        let bisMs: Double
    }
    let sessionId: Int
    let ziel: Ziel
    /// Session-ms, m/s und bpm je Spurpunkt
    let zeiten: [Double]
    let tempo: [Double]
    let puls: [Int?]
    let lang: String
    let fertig: (SessionDetail) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var von: Double
    @State private var bis: Double
    @State private var busy = false
    @State private var fehler = false
    private static let randMs: Double = 30_000
    private static let minMs: Double = 5_000

    init(sessionId: Int, ziel: Ziel, zeiten: [Double], tempo: [Double], puls: [Int?], lang: String, fertig: @escaping (SessionDetail) -> Void) {
        self.sessionId = sessionId
        self.ziel = ziel
        self.zeiten = zeiten
        self.tempo = tempo
        self.puls = puls
        self.lang = lang
        self.fertig = fertig
        _von = State(initialValue: ziel.vonMs)
        _bis = State(initialValue: ziel.bisMs)
    }

    private var geaendert: Bool { von > ziel.vonMs || bis < ziel.bisMs }
    private var hatPuls: Bool { ausschnitt.contains { puls.indices.contains($0) && (puls[$0] ?? 0) > 0 } }
    /// Spurpunkte vom Lauf samt 30 s davor und danach
    private var ausschnitt: [Int] {
        zeiten.indices.filter { zeiten[$0] >= ziel.vonMs - Self.randMs && zeiten[$0] <= ziel.bisMs + Self.randMs }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text(Loc.t("sd.trimRunHint", lang)).font(.subheadline).foregroundStyle(.secondary)
                    kurve
                    Text(legende).font(.caption).foregroundStyle(.secondary)
                }
                Section { regler("sd.trimRunStart", $von, anfang: true) }
                Section { regler("sd.trimRunEnd", $bis, anfang: false) }
                Section {
                    Button(Loc.t(busy ? "common.loading" : "sd.trimRunApply", lang)) { uebernehmen() }.disabled(!geaendert || busy)
                    Button(Loc.t("sd.trimRunReset", lang)) { von = ziel.vonMs; bis = ziel.bisMs }.disabled(!geaendert || busy)
                    if fehler { Text(Loc.t("sd.excludeFail", lang)).foregroundStyle(.red) }
                }
            }
            .navigationTitle(Loc.t("sd.trimRunTitle", lang).replacingOccurrences(of: "{n}", with: String(ziel.id + 1)))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button(Loc.t("common.cancel", lang)) { dismiss() }.disabled(busy) }
            }
        }
    }

    private var legende: String {
        let p: String = hatPuls ? "bpm" : Loc.t("sd.trimRunNoHr", lang)
        return "km/h · " + p + " · " + Loc.t("sd.trimRunContext", lang)
    }

    /// Abstand zum erkannten Anfang, „+0:07"
    private func abstand(_ ms: Double) -> String {
        let s: Int = Int(((ms - ziel.vonMs) / 1000).rounded())
        let v: String = s < 0 ? "−" : (s > 0 ? "+" : "")
        return v + String(format: "%d:%02d", abs(s) / 60, abs(s) % 60)
    }

    private func begrenzt(_ x: Double, anfang: Bool) -> Double {
        anfang ? min(max(x, ziel.vonMs), max(bis - Self.minMs, ziel.vonMs)) : max(min(x, ziel.bisMs), min(von + Self.minMs, ziel.bisMs))
    }

    private func regler(_ key: String, _ wert: Binding<Double>, anfang: Bool) -> some View {
        let b: Binding<Double> = Binding(get: { wert.wrappedValue }, set: { wert.wrappedValue = begrenzt($0.rounded(), anfang: anfang) })
        return VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(Loc.t(key, lang) + ": " + abstand(wert.wrappedValue)).font(.subheadline.monospacedDigit())
                Spacer(minLength: 4)
                Button("−1 s") { b.wrappedValue = wert.wrappedValue - 1000 }.buttonStyle(.bordered).controlSize(.small)
                Button("+1 s") { b.wrappedValue = wert.wrappedValue + 1000 }.buttonStyle(.bordered).controlSize(.small)
            }
            Slider(value: b, in: ziel.vonMs...max(ziel.bisMs, ziel.vonMs + 1))
        }
    }

    private var kurve: some View {
        Canvas { (ctx: inout GraphicsContext, size: CGSize) in zeichnen(&ctx, size) }
            .frame(height: 110)
            .background(Color.secondary.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
            .accessibilityHidden(true)
    }

    private func zeichnen(_ ctx: inout GraphicsContext, _ size: CGSize) {
        let t0: Double = ziel.vonMs - Self.randMs
        let t1: Double = ziel.bisMs + Self.randMs
        let w: Double = Double(size.width), h: Double = Double(size.height)
        func x(_ t: Double) -> Double { (t - t0) / (t1 - t0) * w }
        let grau: Color = Color.gray.opacity(0.25)
        ctx.fill(Path(CGRect(x: 0, y: 0, width: x(von), height: h)), with: .color(grau))
        ctx.fill(Path(CGRect(x: x(bis), y: 0, width: w - x(bis), height: h)), with: .color(grau))
        let idx: [Int] = ausschnitt
        let v: [(Double, Double)] = idx.compactMap { (i: Int) -> (Double, Double)? in
            tempo.indices.contains(i) ? (zeiten[i], tempo[i] * 3.6) : nil
        }
        let p: [(Double, Double)] = idx.compactMap { (i: Int) -> (Double, Double)? in
            guard puls.indices.contains(i), let q = puls[i], q > 0 else { return nil }
            return (zeiten[i], Double(q))
        }
        let vMax: Double = max(5, v.map { $0.1 }.max() ?? 5)
        let pLo: Double = (p.map { $0.1 }.min() ?? 0) - 5, pHi: Double = (p.map { $0.1 }.max() ?? 1) + 5
        ctx.stroke(linie(p, x) { h - ($0 - pLo) / max(pHi - pLo, 1) * (h - 6) - 3 }, with: .color(.pink), lineWidth: 1.2)
        ctx.stroke(linie(v, x) { h - $0 / vMax * (h - 6) - 3 }, with: .color(.cyan), lineWidth: 1.8)
        for g in [von, bis] {
            var s = Path()
            s.move(to: CGPoint(x: x(g), y: 0))
            s.addLine(to: CGPoint(x: x(g), y: h))
            ctx.stroke(s, with: .color(.orange), lineWidth: 2)
        }
    }

    /// Luecken ueber 5 s unterbrechen die Linie.
    private func linie(_ pts: [(Double, Double)], _ x: (Double) -> Double, _ y: (Double) -> Double) -> Path {
        var weg = Path()
        var letzte: Double = -.greatestFiniteMagnitude
        for q in pts {
            let c = CGPoint(x: x(q.0), y: y(q.1))
            if q.0 - letzte > 5000 { weg.move(to: c) } else { weg.addLine(to: c) }
            letzte = q.0
        }
        return weg
    }

    private func uebernehmen() {
        busy = true
        fehler = false
        let a: Double = von, b: Double = bis
        Task {
            do {
                var frisch: SessionDetail?
                if a > ziel.vonMs { frisch = try await Api.excludeRange(sessionId, startMs: Int(ziel.vonMs), endMs: Int(a)) }
                if b < ziel.bisMs { frisch = try await Api.excludeRange(sessionId, startMs: Int(b), endMs: Int(ziel.bisMs)) }
                busy = false
                dismiss()
                if let frisch { fertig(frisch) }
            } catch {
                fehler = true
                busy = false
            }
        }
    }
}
