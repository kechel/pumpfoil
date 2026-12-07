import SwiftUI
import Combine

// Einstellungen › Federation › Netz und › Plattformen (web FedMesh.tsx „schlicht" und FedSchaufenster.tsx, 07.12.2026).
// Daten: GET /api/fed/netz-ansicht (ohne Durchsatz und Fehlertexte). Keine Legende (Jan 01.12.2026: „ohne legende oder
// kommentare auch fuer jeden user"). Statt Maus-Hover: Antippen eines Knotens hebt seine Verbindungen hervor und zeigt
// darunter Adresse, Stand und die Saetze zu seinen Verbindungen; hat er ein Schaufenster, geht es auf (wie der Klick im Web).

/// Feste Farbe aus 0xRRGGBB (Mesh-Ringe wie im Web) — typisiert, entlastet den Type-Checker.
func fedFarbe(_ hex: Int) -> Color {
    let r: Double = Double((hex >> 16) & 0xff) / 255
    let g: Double = Double((hex >> 8) & 0xff) / 255
    let b: Double = Double(hex & 0xff) / 255
    return Color(red: r, green: g, blue: b)
}

// MARK: - Mesh

struct FedMeshAnsicht: View {
    let lang: String
    @State private var d: FedNetz?
    @State private var fehler = false
    @State private var gewaehlt: String?
    @State private var schaufenster: FedKnoten?

    private static let breite: CGFloat = 640
    private static let hoehe: CGFloat = 460

    var body: some View {
        Group {
            if let d {
                karte(d)
            } else if !fehler {
                ProgressView().frame(maxWidth: .infinity).padding()
            }
            // Fehler: wie im Web nichts zeigen
        }
        .task { await laden() }
        .onReceive(Timer.publish(every: 60, on: .main, in: .common).autoconnect()) { _ in Task { await laden() } }
        .sheet(item: $schaufenster) { k in FedPlattformSheet(knoten: k, lang: lang) }
    }

    private func laden() async {
        do { d = try await Api.fedNetzAnsicht() } catch { if d == nil { fehler = true } }
    }

    private func karte(_ d: FedNetz) -> some View {
        FedKarte {
            diagramm(d)
                .aspectRatio(FedMeshAnsicht.breite / FedMeshAnsicht.hoehe, contentMode: .fit)
                .accessibilityLabel(Fed.t("mesh.federationMesh", lang))
            if let g = gewaehlt, let k = d.knoten.first(where: { $0.instanz == g }) { auswahl(k, d) }
            drittland(d.drittland ?? [])
        }
    }

    // MARK: Lage

    private func reihe(_ d: FedNetz) -> [FedKnoten] {
        // eigene Instanz oben, die anderen im Uhrzeigersinn
        d.knoten.sorted { x, y in
            if x.ich != y.ich { return x.ich }
            return x.instanz < y.instanz
        }
    }

    private func lagen(_ d: FedNetz) -> [String: CGPoint] {
        let r: [FedKnoten] = reihe(d)
        let cx: CGFloat = FedMeshAnsicht.breite / 2
        let cy: CGFloat = FedMeshAnsicht.hoehe / 2
        let radius: CGFloat = min(FedMeshAnsicht.breite, FedMeshAnsicht.hoehe) / 2 - 64
        var pos: [String: CGPoint] = [:]
        for (i, k) in r.enumerated() {
            let w: Double = -Double.pi / 2 + 2 * Double.pi * Double(i) / Double(max(r.count, 1))
            pos[k.instanz] = CGPoint(x: cx + radius * CGFloat(cos(w)), y: cy + radius * CGFloat(sin(w)))
        }
        return pos
    }

    private func betrifft(_ e: FedKante) -> Bool {
        guard let g = gewaehlt else { return true }
        return e.a == g || e.b == g
    }

    // MARK: Zeichnung

    private func diagramm(_ d: FedNetz) -> some View {
        let pos: [String: CGPoint] = lagen(d)
        return GeometryReader { geo in
            let s: CGFloat = geo.size.width / FedMeshAnsicht.breite
            ZStack(alignment: .topLeading) {
                ForEach(Array(d.kanten.enumerated()), id: \.offset) { _, e in kante(e, pos, s) }
                ForEach(Array(d.kanten.enumerated()), id: \.offset) { _, e in kantenEtiketten(e, pos, s) }
                ForEach(reihe(d)) { k in knoten(k, pos, s) }
            }
        }
    }

    private func kante(_ e: FedKante, _ pos: [String: CGPoint], _ s: CGFloat) -> some View {
        let p: CGPoint = pos[e.a] ?? .zero
        let q: CGPoint = pos[e.b] ?? .zero
        let farbe: Color = e.eigen ? fedFarbe(0x22d3ee) : fedFarbe(0x94a3b8)
        let stil = StrokeStyle(lineWidth: e.eigen ? 2.5 : 1.5, dash: e.aktiv ? [] : [6, 5])
        return Path { pfad in
            pfad.move(to: CGPoint(x: p.x * s, y: p.y * s))
            pfad.addLine(to: CGPoint(x: q.x * s, y: q.y * s))
        }
        .stroke(farbe, style: stil)
        .opacity(pos[e.a] == nil || pos[e.b] == nil ? 0 : (betrifft(e) ? 1 : 0.15))
    }

    /// S1–S4 nahe der Seite, die die Stufe vergibt; gleich: eine Zahl in der Mitte; Stufe 5: „S5 Hot Swap".
    @ViewBuilder private func kantenEtiketten(_ e: FedKante, _ pos: [String: CGPoint], _ s: CGFloat) -> some View {
        if let p = pos[e.a], let q = pos[e.b] {
            let sa: Int? = e.stufe[e.a] ?? nil
            let sb: Int? = e.stufe[e.b] ?? nil
            Group {
                if e.stufe5 {
                    etikett(Fed.t("mesh.s5HotSwap", lang), anteil(p, q, 0.5), s)
                } else if let a = sa, sa == sb {
                    etikett("S\(a)", anteil(p, q, 0.5), s)
                } else {
                    if let a = sa { etikett("S\(a)", anteil(p, q, 0.27), s) }
                    if let b = sb { etikett("S\(b)", anteil(p, q, 0.73), s) }
                }
            }
            .opacity(betrifft(e) ? 1 : 0.15)
        }
    }

    private func anteil(_ p: CGPoint, _ q: CGPoint, _ t: CGFloat) -> CGPoint {
        CGPoint(x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t)
    }

    private func etikett(_ text: String, _ at: CGPoint, _ s: CGFloat) -> some View {
        Text(text)
            .font(.system(size: 10, weight: .semibold))
            .padding(.horizontal, 3)
            .background(Color(.systemBackground).opacity(0.85), in: RoundedRectangle(cornerRadius: 3))
            .position(x: at.x * s, y: at.y * s)
    }

    private func ringFarbe(_ k: FedKnoten) -> Color {
        if k.ich { return fedFarbe(0x22d3ee) }
        switch k.status {
        case "ok": return fedFarbe(0x10b981)
        case "fehler": return fedFarbe(0xef4444)
        case "aus": return fedFarbe(0x64748b)
        case "absage": return fedFarbe(0x8b5cf6)
        case "gesperrt": return fedFarbe(0xb91c1c)
        case "relay": return fedFarbe(0xcbd5e1)
        default: return fedFarbe(0x94a3b8)
        }
    }

    private func knotenName(_ k: FedKnoten) -> String {
        guard let l = k.land, l.eu != true, let h = l.hosting_land, !h.isEmpty else { return k.instanz }
        return k.instanz + " (" + h + ")"
    }

    private func knoten(_ k: FedKnoten, _ pos: [String: CGPoint], _ s: CGFloat) -> some View {
        let p: CGPoint = pos[k.instanz] ?? .zero
        let r: CGFloat = k.ich ? 26 : 20
        return VStack(spacing: 2) {
            knotenKreis(k, r)
            Text(knotenName(k))
                .font(.system(size: 10, weight: .semibold))
                .lineLimit(1)
                .fixedSize()
                .padding(.horizontal, 3)
                .background(Color(.systemBackground).opacity(0.85), in: RoundedRectangle(cornerRadius: 3))
        }
        .contentShape(Rectangle())
        // Geste und Bedienhilfe VOR .position: danach fuellt die Ansicht die ganze Flaeche
        .onTapGesture { antippen(k) }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(knotenTitel(k))
        .accessibilityAddTraits(.isButton)
        .position(x: p.x * s, y: p.y * s + 8)
    }

    private func knotenKreis(_ k: FedKnoten, _ r: CGFloat) -> some View {
        ZStack {
            Circle().fill(fedFarbe(0x0f172a))
            if let u = Api.mediaURL(k.icon) {
                AsyncImage(url: u) { img in img.resizable().scaledToFill() } placeholder: { Color.clear }
                    .frame(width: 2 * (r - 3), height: 2 * (r - 3))
                    .clipShape(Circle())
            }
            Circle().stroke(ringFarbe(k), lineWidth: k.ich ? 4 : 3)
        }
        .frame(width: 2 * r, height: 2 * r)
        .shadow(color: gewaehlt == k.instanz ? ringFarbe(k) : .clear, radius: 6)
    }

    private func antippen(_ k: FedKnoten) {
        gewaehlt = gewaehlt == k.instanz ? nil : k.instanz
        if k.plattform != nil { schaufenster = k }
    }

    // MARK: Texte

    /// „Server in US, außerhalb der EU" (Review C17); Rechtsraum dazu, wenn er vom Hosting-Land abweicht.
    private func landText(_ l: FedLand) -> String {
        let h: String = (l.hosting_land?.isEmpty == false ? l.hosting_land : nil) ?? "?"
        var r: String = ""
        if let rr = l.rechtsraum, !rr.isEmpty, rr != h { r = Fed.t("mesh.operatorUnderTheLawOf", lang, ["rechtsraum": rr]) }
        return Fed.t(l.eu == true ? "mesh.serverInEuEea" : "mesh.serverInOutsideTheEu", lang, ["h": h, "r": r])
    }

    private func knotenTitel(_ k: FedKnoten) -> String {
        let stand: String = k.ich ? Fed.t("mesh.thisInstance", lang) : Fed.t("mesh.status." + k.status, lang)
        var t: String = k.instanz + " — " + stand
        if let l = k.land, l.hosting_land?.isEmpty == false { t += " · " + landText(l) }
        return t
    }

    private func kantenSatz(_ e: FedKante) -> String {
        let sa: Int? = e.stufe[e.a] ?? nil
        let sb: Int? = e.stufe[e.b] ?? nil
        var teile: [String] = []
        if e.stufe5 { teile.append(Fed.t("mesh.satz.stufe5", lang, ["a": e.a, "b": e.b])) }
        teile.append(sa.map { Fed.t("mesh.satz.erlaubt", lang, ["a": e.a, "b": e.b, "n": String($0)]) }
                     ?? Fed.t("mesh.satz.unbekannt", lang, ["a": e.a]))
        teile.append(sb.map { Fed.t("mesh.satz.erlaubt", lang, ["a": e.b, "b": e.a, "n": String($0)]) }
                     ?? Fed.t("mesh.satz.unbekannt", lang, ["a": e.b]))
        if !e.aktiv { teile.append(Fed.t("mesh.satz.aus", lang)) }
        return teile.joined(separator: " ")
    }

    private func auswahl(_ k: FedKnoten, _ d: FedNetz) -> some View {
        let kanten: [FedKante] = d.kanten.filter { $0.a == k.instanz || $0.b == k.instanz }
        return VStack(alignment: .leading, spacing: 4) {
            Text(knotenTitel(k)).font(.subheadline.weight(.semibold))
            ForEach(Array(kanten.enumerated()), id: \.offset) { _, e in
                Text(kantenSatz(e)).font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    /// Server ausserhalb von EU/EWR (Review C17)
    @ViewBuilder private func drittland(_ liste: [FedDrittland]) -> some View {
        if !liste.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                ForEach(liste, id: \.instanz) { x in
                    (Text(x.instanz).bold() + Text(": " + landText(x.land))).font(.subheadline).foregroundStyle(.orange)
                }
                Text(Fed.t("mesh.theseServersAreOutsideThe", lang)).font(.caption).foregroundStyle(.secondary)
            }
            .padding(10)
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.orange.opacity(0.5), lineWidth: 1))
        }
    }
}

// MARK: - Schaufenster eines Betreibers

/// Werbebild eines Betreibers (hochkant am Handy, quer auf breiten Schirmen; fehlt eins, gilt das andere) und darunter
/// seine Adresse neutral verlinkt (web Mesh-Popup / FedSchaufenster). Grund mittleres Grau, feste Farben.
struct FedPlattformBild: View {
    let plattform: FedPlattform
    let instanz: String
    @Environment(\.horizontalSizeClass) private var breite

    private var pfad: String? {
        let hoch: String? = plattform.werbung ?? plattform.werbung_breit
        let quer: String? = plattform.werbung_breit ?? plattform.werbung
        return breite == .regular ? quer : hoch
    }

    private func ohneSchema(_ u: String) -> String {
        var s: String = u.replacingOccurrences(of: "https://", with: "").replacingOccurrences(of: "http://", with: "")
        if s.hasSuffix("/") { s.removeLast() }
        return s
    }

    var body: some View {
        VStack(spacing: 12) {
            bild
            if let u = plattform.url, let url = fedLinkUrl(u) {
                Link(destination: url) {
                    Text(ohneSchema(u)).font(.subheadline.weight(.semibold)).lineLimit(1)
                        .foregroundStyle(.white)
                        .padding(.horizontal, 16).padding(.vertical, 8)
                        .background(Color.black.opacity(0.2), in: RoundedRectangle(cornerRadius: 12))
                        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.white.opacity(0.4), lineWidth: 1))
                }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity)
        .background(fedFarbe(0x6b7280), in: RoundedRectangle(cornerRadius: 16))
    }

    @ViewBuilder private var bild: some View {
        if let p = pfad, let u = Api.mediaURL(p) {
            AsyncImage(url: u) { phase in
                if let img = phase.image {
                    img.resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 12))
                        .accessibilityLabel(plattform.werbung_alt ?? plattform.bezeichnung ?? instanz)
                } else if phase.error != nil {
                    Text(plattform.bezeichnung ?? instanz).font(.headline).foregroundStyle(.white).padding()
                } else {
                    ProgressView().tint(.white).frame(minHeight: 200)
                }
            }
        } else {
            Text(plattform.bezeichnung ?? instanz).font(.headline).foregroundStyle(.white).padding(.vertical, 24)
        }
    }
}

/// Popup beim Antippen eines Knotens mit Schaufenster (web: keine Titelzeile, X zum Schliessen).
struct FedPlattformSheet: View {
    let knoten: FedKnoten
    let lang: String
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                if let p = knoten.plattform { FedPlattformBild(plattform: p, instanz: knoten.instanz).padding() }
            }
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark.circle.fill") }
                        .accessibilityLabel(Fed.t("mesh.close", lang))
                }
            }
        }
    }
}

// MARK: - Plattformen (Karussell)

/// Zufalls-Karussell der angebundenen Betreiber mit ihren Werbebildern (web FedSchaufenster): je Betreiber ein Eintrag,
/// Reihenfolge bei jedem Laden zufaellig, weiter alle 8 s, bis jemand selbst blaettert.
struct FedSchaufensterAnsicht: View {
    let lang: String
    @State private var liste: [FedKnoten]?
    @State private var fehler: String?
    @State private var i: Int = 0
    @State private var pause = false
    @State private var automatisch = false

    var body: some View {
        FedKarte { inhalt }
            .task { await laden() }
            .onReceive(Timer.publish(every: 8, on: .main, in: .common).autoconnect()) { _ in weiter() }
            .onChange(of: i) { _ in
                if automatisch { automatisch = false } else { pause = true }
            }
    }

    @ViewBuilder private var inhalt: some View {
        if let l = liste {
            if l.isEmpty {
                Text(Fed.t("schaufenster.noConnectedOperatorPresentsItself", lang)).font(.subheadline).foregroundStyle(.secondary)
            } else {
                Text(Fed.t("schaufenster.theOperatorsAcrossTheNetwork", lang)).font(.subheadline).foregroundStyle(.secondary)
                karussell(l)
            }
        } else {
            FedLaden(fehler: fehler)
        }
    }

    private func karussell(_ l: [FedKnoten]) -> some View {
        TabView(selection: $i) {
            ForEach(Array(l.enumerated()), id: \.offset) { j, k in
                ScrollView {
                    if let p = k.plattform { FedPlattformBild(plattform: p, instanz: k.instanz) }
                }
                .tag(j)
            }
        }
        .tabViewStyle(.page(indexDisplayMode: l.count > 1 ? .always : .never))
        .indexViewStyle(.page(backgroundDisplayMode: .always))
        .frame(height: 520)
    }

    private func weiter() {
        guard let l = liste, l.count > 1, !pause else { return }
        automatisch = true
        withAnimation { i = (i + 1) % l.count }
    }

    private func laden() async {
        do {
            let d: FedNetz = try await Api.fedNetzAnsicht()
            var gesehen: Set<String> = []
            var aus: [FedKnoten] = []
            for k in d.knoten {
                guard let p = k.plattform, p.werbung != nil || p.werbung_breit != nil else { continue }
                let schluessel: String = p.url ?? p.bezeichnung ?? p.werbung ?? p.werbung_breit ?? k.instanz
                if gesehen.contains(schluessel) { continue }
                gesehen.insert(schluessel)
                aus.append(k)
            }
            liste = aus.shuffled()
        } catch {
            fehler = Fed.fehlerText(error, lang)
        }
    }
}
