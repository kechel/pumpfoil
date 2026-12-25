import SwiftUI

// Bedienung rund um die Session-Karte, wie im Web (SessionDetail.tsx; iOS 25.12.2026): Wiedergabe mit Live-Werten, Tempo-Skala
// Auto/von Hand, Gleitphasen- und Carve-Liste zum Antippen, Farbwahl als Knopfreihe. Rechnung der Wiedergabe: AbspielBahn.swift.

// MARK: - Wiedergabe

/// Laufende Wiedergabe. Bewusst NICHT von SessionDetailView beobachtet (dort als @State gehalten): sonst baute sich die ganze Seite
/// 30-mal je Sekunde neu auf. Leiste und Werte beobachten sie selbst, die Karte meldet sich mit `zuhoerer` an.
final class Abspieler: ObservableObject {
    @Published var ms: Double = 0
    @Published var laeuft: Bool = false
    /// Schon einmal gestartet: Punkt, Werte und Bedienung zeigen.
    @Published var aktiv: Bool = false
    @Published var tempo: Double = 1
    /// Live-Werte ueber der Karte zeigen (web showReadout).
    @Published var werte: Bool = true
    @Published private(set) var bahn: AbspielBahn = .leer
    var zuhoerer: [ObjectIdentifier: @MainActor () -> Void] = [:]
    private var lauf: Task<Void, Never>?

    @MainActor func setze(_ neu: AbspielBahn) {
        stopp()
        bahn = neu
    }

    @MainActor func umschalten() {
        if laeuft { laeuft = false; lauf?.cancel(); return }
        guard bahn.spielbar else { return }
        if ms >= bahn.dauerMs { ms = 0 }
        aktiv = true
        laeuft = true
        lauf?.cancel()
        lauf = Task { @MainActor [weak self] in await self?.takt() }
    }

    @MainActor func stopp() {
        lauf?.cancel()
        laeuft = false
        aktiv = false
        ms = 0
        melden()
    }

    @MainActor func springe(_ zu: Double) {
        ms = min(max(zu, 0), bahn.dauerMs)
        aktiv = true
        melden()
    }

    @MainActor private func melden() { for f in zuhoerer.values { f() } }

    /// Echtzeit mal Tempo: die Stelle waechst um die vergangene Uhrzeit, nicht je Bild.
    @MainActor private func takt() async {
        var vorher = Date()
        while laeuft && !Task.isCancelled {
            try? await Task.sleep(nanoseconds: 33_000_000)
            if Task.isCancelled || !laeuft { return }
            let jetzt = Date()
            ms = min(bahn.dauerMs, ms + jetzt.timeIntervalSince(vorher) * 1000 * tempo)
            vorher = jetzt
            melden()
            // Am Ende von vorn wie im Web (Jan 21.09.2026), z. B. fuer eine Bildschirmaufnahme
            if ms >= bahn.dauerMs { ms = 0 }
        }
    }
}

/// Abspielen/Pause, Stopp, Tempo und Schieberegler unter der Karte.
struct AbspielLeiste: View {
    @ObservedObject var a: Abspieler
    let lang: String
    /// „ganze Session" bzw. „nur Lauf"
    let nurLauf: Bool

    var body: some View {
        if a.bahn.spielbar {
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 10) {
                    Button { a.umschalten() } label: {
                        Label(Loc.t(a.laeuft ? "sd.pause" : "sd.play", lang), systemImage: a.laeuft ? "pause.fill" : "play.fill")
                    }
                    .buttonStyle(.borderedProminent).controlSize(.small)
                    if a.aktiv { bedienung }
                    Spacer(minLength: 0)
                    Text(Loc.t(nurLauf ? "sd.playRun" : "sd.playWhole", lang)).font(.caption).foregroundStyle(.secondary)
                }
                if a.aktiv { regler }
            }
        }
    }

    @ViewBuilder private var bedienung: some View {
        Button { a.stopp() } label: { Image(systemName: "stop.fill") }
            .buttonStyle(.bordered).controlSize(.small)
            .accessibilityLabel(Loc.t("sd.stop", lang))
        Picker(Loc.t("sd.playSpeed", lang), selection: $a.tempo) {
            ForEach([1.0, 2.0, 4.0, 8.0, 16.0], id: \.self) { (m: Double) in Text("\(Int(m))×").tag(m) }
        }
        .pickerStyle(.menu).labelsHidden()
        Button { a.werte.toggle() } label: { Image(systemName: "gauge") }
            .buttonStyle(.bordered).controlSize(.small).tint(a.werte ? Color.accentColor : Color.gray)
            .accessibilityLabel(Loc.t("sd.roToggle", lang))
    }

    private var stelle: Binding<Double> {
        Binding(get: { a.ms }, set: { a.springe($0) })
    }

    private var regler: some View {
        HStack(spacing: 8) {
            Slider(value: stelle, in: 0...max(a.bahn.dauerMs, 1))
                .accessibilityLabel(Loc.t("sd.playPos", lang))
            Text(zeitText).font(.caption.monospacedDigit()).foregroundStyle(.secondary)
        }
    }

    private var zeitText: String { fmtLaufDauer(a.ms / 1000) + " / " + fmtLaufDauer(a.bahn.dauerMs / 1000) }
}

/// Live-Werte ueber der Karte: Tempo, Strecke, Puls; bei Ski/Snowboard Schwungradius und Last inkl. Schwerkraft.
struct AbspielWerte: View {
    @ObservedObject var a: Abspieler
    let tempoMps: [Double]
    let puls: [Int?]
    /// nur Ski/Snowboard, sonst nil
    let schnee: CarveData?
    let lang: String

    var body: some View {
        if a.aktiv, a.werte, let k = a.bahn.kopf(a.ms) {
            VStack(alignment: .leading, spacing: 6) {
                feld(Loc.t("sd.roSpeed", lang), tempoText(k), .white)
                feld(Loc.t("sd.roDist", lang), wegText(k.weg), .white)
                if let p = pulsWert(k) { feld(Loc.t("field.2", lang), "\(p) bpm", .white) }
                if let s = schnee { schneeFelder(s, k) }
            }
            .padding(8)
            .allowsHitTesting(false)
        }
    }

    private func feld(_ titel: String, _ wert: String, _ farbe: Color) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(titel).font(.caption2).foregroundStyle(Color.white.opacity(0.8))
            Text(wert).font(.headline.monospacedDigit()).foregroundStyle(farbe)
        }
        .padding(.horizontal, 8).padding(.vertical, 4)
        .background(Color.black.opacity(0.6), in: RoundedRectangle(cornerRadius: 8))
    }

    private func tempoText(_ k: AbspielBahn.Kopf) -> String {
        let x: Double? = tempoMps.indices.contains(k.i) ? tempoMps[k.i] : nil
        let y: Double? = tempoMps.indices.contains(k.j) ? tempoMps[k.j] : nil
        return String(format: "%.1f km/h", (AbspielBahn.dazwischen(x, y, k.f) ?? 0) * 3.6)
    }

    private func wegText(_ m: Double) -> String {
        m < 1000 ? "\(Int(m.rounded())) m" : String(format: "%.2f km", m / 1000)
    }

    private func pulsWert(_ k: AbspielBahn.Kopf) -> Int? {
        guard puls.indices.contains(k.i), let p = puls[k.i], p > 0 else { return nil }
        return p
    }

    /// Last je Spurpunkt vom Server; aeltere Antwort ohne `last`: aus der Quer-g. 0 = ausserhalb der Laeufe.
    private func lastAn(_ s: CarveData, _ i: Int) -> Double? {
        if let l = s.last { return l.indices.contains(i) && l[i] > 0 ? l[i] : nil }
        guard s.g.indices.contains(i), s.g[i] > 0 else { return nil }
        return (1 + s.g[i] * s.g[i]).squareRoot()
    }

    private func radius(_ s: CarveData, _ k: AbspielBahn.Kopf) -> Double? {
        let n: Int = k.f < 0.5 ? k.i : k.j
        for c in s.carves {
            guard let von = c.i0, let bis = c.i1 else { continue }
            if von <= n && n <= bis { return c.radius_m }
        }
        return nil
    }

    private func lastFarbe(_ l: Double?) -> Color {
        guard let l else { return .white }
        if l >= 2.0 { return .red }
        if l >= 1.6 { return .orange }
        return l >= 1.3 ? .yellow : .white
    }

    @ViewBuilder private func schneeFelder(_ s: CarveData, _ k: AbspielBahn.Kopf) -> some View {
        let last: Double? = AbspielBahn.dazwischen(lastAn(s, k.i), lastAn(s, k.j), k.f)
        let r: Double? = radius(s, k)
        feld(Loc.t("sd.roRadius", lang), r.map { "\(Int($0.rounded())) m" } ?? "–", r == nil ? .white : lastFarbe(last))
        if let last { feld(Loc.t("sd.roLoad", lang), String(format: "%.2f g", last), lastFarbe(last)) }
    }
}

// MARK: - Tempo-Skala

/// „Auto" bzw. eigene Grenzen der Tempo-Faerbung (web speed_auto/speed_min/speed_max, im Profil gespeichert).
struct TempoSkalaZeile: View {
    @Binding var auto: Bool
    @Binding var von: Int
    @Binding var bis: Int
    /// gerade gezeigte Skala: beim Ausschalten von Auto wird sie zur eigenen (wie im Web)
    let aktuell: (Double, Double)
    let lang: String
    /// nach jeder eigenen Aenderung speichern
    let speichern: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Toggle(Loc.t("sd.scale", lang) + " · " + Loc.t("sd.auto", lang), isOn: autoBindung)
                .font(.caption).accessibilityHint(Loc.t("sd.autoScaleTitle", lang))
            if !auto {
                HStack(spacing: 14) {
                    Stepper("\(von) km/h", value: vonBindung, in: 0...49)
                    Stepper("\(bis) km/h", value: bisBindung, in: 1...50)
                }
                .font(.caption.monospacedDigit())
            }
        }
    }

    private var autoBindung: Binding<Bool> {
        Binding(get: { auto }, set: { (an: Bool) in
            if !an { von = Int(aktuell.0); bis = max(Int(aktuell.1), Int(aktuell.0) + 1) }
            auto = an
            speichern()
        })
    }
    private var vonBindung: Binding<Int> {
        Binding(get: { von }, set: { von = $0; if bis <= $0 { bis = $0 + 1 }; speichern() })
    }
    private var bisBindung: Binding<Int> {
        Binding(get: { bis }, set: { bis = $0; if von >= $0 { von = $0 - 1 }; speichern() })
    }
}

// MARK: - Listen unter der Karte

/// Angetippter Bogen bzw. angetippte Gleitphase: lila Band unter der Spur, die Karte zoomt hin.
struct KartenHervorhebung: Equatable {
    let id: String
    let lauf: Int?
    /// [lat, lon]
    let band: [[Double]]
}

struct KartenListenEintrag: Identifiable {
    let id: String
    let text: String
    let wert: String
}

/// Knopfreihe mit Ueberschrift; mehr als zehn: nur die staerksten, der Rest auf Knopfdruck (web GLIDES_KURZ).
struct KartenListe: View {
    static let kurz: Int = 10
    let titel: String
    let kurzText: String
    /// schon in Anzeigereihenfolge; `kurzListe` = die gekuerzte Auswahl
    let alle: [KartenListenEintrag]
    let kurzListe: [KartenListenEintrag]
    let aktiv: String?
    let lang: String
    let tippen: (String) -> Void
    @State private var offen = false

    private var gekuerzt: Bool { alle.count > KartenListe.kurz && !offen }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(titel + " (\(alle.count))" + (gekuerzt ? " · " + kurzText : "")).font(.caption).foregroundStyle(.secondary)
            FoilerFliessReihe(abstand: 6) {
                ForEach(gekuerzt ? kurzListe : alle) { (e: KartenListenEintrag) in knopf(e) }
            }
            if alle.count > KartenListe.kurz {
                Button(offen ? kurzText : Loc.t("sd.glidesAll", lang).replacingOccurrences(of: "{n}", with: String(alle.count))) {
                    offen.toggle()
                }
                .font(.caption).buttonStyle(.borderless)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func knopf(_ e: KartenListenEintrag) -> some View {
        let an: Bool = aktiv == e.id
        let lila = Color(red: 0.85, green: 0.27, blue: 0.94)
        return Button { tippen(e.id) } label: {
            (Text(e.text + " · ") + Text(e.wert).fontWeight(.semibold))
                .font(.caption.monospacedDigit())
                .foregroundStyle(an ? Color.black : Color.primary)
                .padding(.horizontal, 9).padding(.vertical, 5)
                .background(an ? lila : Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 8))
        }
        .buttonStyle(.plain)
    }
}

// MARK: - Farbwahl

/// Farbmodi als wischbare Knopfreihe — ab fuenf Modi passen sie nicht mehr lesbar in einen geteilten Umschalter.
struct FarbKnoepfe<T: Hashable>: View {
    let wahl: [(T, String)]
    @Binding var aktiv: T

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 6) {
                ForEach(wahl, id: \.0) { (w: (T, String)) in knopf(w.0, w.1) }
            }
        }
    }

    private func knopf(_ t: T, _ text: String) -> some View {
        let an: Bool = aktiv == t
        return Button { aktiv = t } label: {
            Text(text).font(.subheadline).fontWeight(an ? .semibold : .regular)
                .padding(.horizontal, 12).padding(.vertical, 6)
                .background(an ? Color.accentColor.opacity(0.25) : Color(.secondarySystemBackground), in: Capsule())
        }
        .buttonStyle(.plain)
    }
}
