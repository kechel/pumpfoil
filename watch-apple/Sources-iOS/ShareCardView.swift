import SwiftUI
import UIKit
import PhotosUI

// Konfig-Sheet vor dem Teilen einer Session-Card. Spiegelt web/components/ShareDialog.tsx:
// Track-Farbmodus, Titel, Stats-Auswahl, Hell/Dunkel-Blau. Card kommt server-generiert (PNG);
// color/stats/track/shade werden als Profil-Default (settings.share) gespeichert.
// (Foto-Hintergrund mit Pinch/Pan folgt separat — hier zunaechst bg=navy.)
struct ShareCardView: View {
    let session: SessionDetail
    let lang: String
    var initialHighlight: Int = -1   // in der Detailansicht gewählter Lauf als Vorauswahl (#37)
    @Environment(\.dismiss) private var dismiss

    // Reihenfolge wie in der PWA (`web/components/ShareDialog.tsx`, STAT_ORDER) — „avgspeed"
    // fehlte hier ganz, die Kachel war auf iOS also nicht waehlbar (gemeldet 18.09.2026).
    private static let statOrder = ["foiling", "runs", "pumps", "avgspeed", "speed", "time", "longest", "distance", "pumprate"]

    @State private var color = "cyan"
    @State private var sel: Set<String> = []
    @State private var track = true
    @State private var shade = "light"
    @State private var title = ""
    @State private var dim = 0.55
    @State private var highlight = -1   // -1 = alle Läufe, sonst 0-basiert (Vorauswahl via .onAppear)
    @State private var loaded = false

    // Hintergrund statt Foto: "" = einfarbig (navy) | "karte" | "satellit". PWA hat das seit dem
    // 16.09.2026, den Apps fehlte es (Jan, 18.09.). Ein gewaehltes Foto gewinnt.
    @State private var karte = ""
    /// Fuer welche Ebene der Server den Schleier schon gemessen hat — sonst messe er bei jedem
    /// Reglerzug neu und der Regler zappelte.
    @State private var autoFuer: String?

    // Foto-Hintergrund (optional, wie die PWA): darunter komponiert, Card kommt dann transparent.
    @State private var photo: UIImage?
    @State private var photoItem: PhotosPickerItem?
    @State private var photoVersion = 0          // bump -> Card neu holen (bg transparent/navy)
    @State private var scale: CGFloat = 1         // relativ zur Cover-Fit-Basis
    @State private var baseScale: CGFloat = 1
    @State private var offset: CGSize = .zero     // in 1080-Einheiten
    @State private var baseOffset: CGSize = .zero
    @State private var previewSide: CGFloat = 1

    @State private var cardImage: UIImage?        // server-Card (navy o. transparent)
    @State private var composited: UIImage?       // was angezeigt/geteilt wird
    @State private var loading = true
    @State private var shareURL: ShareItem?

    private var avail: [String] {
        guard let a = session.analysis else { return [] }
        // Bedingungen wie in der PWA. „runs"/„longest" standen hier fest auf false, weil das
        // Analysis-Objekt die beiden Zahlen nicht enthielt — seit 18.09.2026 schickt der Server
        // sie mit (AnalysisOut), also sind sie jetzt waehlbar.
        let ok: [String: Bool] = [
            "foiling": (a.foiling_distance_m ?? 0) > 0,
            "runs": (a.num_runs ?? 0) > 0,
            "pumps": (a.pump_count ?? 0) > 0,
            // Schnitt = Foiling-Strecke / Foil-Zeit; ohne eines von beiden gibt es ihn nicht.
            "avgspeed": (a.foiling_time_s ?? 0) > 0 && (a.foiling_distance_m ?? 0) > 0,
            "speed": (a.max_speed_mps ?? 0) > 0,
            "time": (a.foiling_time_s ?? 0) > 0,
            "longest": (a.best_distance_m ?? 0) > 0,
            "distance": (a.total_distance_m ?? 0) > 0,
            "pumprate": (a.foiling_time_s ?? 0) > 0 && (a.pump_count ?? 0) > 0,
        ]
        return Self.statOrder.filter { ok[$0] == true }
    }
    private var hasHr: Bool {
        guard let m = session.analysis?.metrics else { return false }
        return m.avg_hr != nil || m.max_hr != nil
    }
    // Schluessel vorab aus typisierten Teilen zusammensetzen — eine achtteilige Interpolation mit
    // Bool-Ausdruck darin ist fuer den Type-Checker teuer. Ergebnis-String unveraendert.
    private var configKey: String {
        let stats: String = sel.sorted().joined(separator: ",")
        let withPhoto: Bool = photoVersion > 0 && photo != nil
        // `dim` NUR bei Karten-Hintergrund im Schluessel: dort kommt der Schleier serverseitig
        // ins Bild, der Regler muss also ein neues Bild holen. Beim Foto zeichnet ihn
        // `updatePreview()` lokal — dann waere ein Neuladen je Reglerzug pure Verschwendung.
        let kartenDim: String = (!karte.isEmpty && photo == nil) ? String(dim) : "-"
        return "\(color)|\(stats)|\(track)|\(shade)|\(title)|\(withPhoto)|\(highlight)|\(loaded)|\(karte)|\(kartenDim)"
    }
    private var saveKey: String {
        let stats: String = sel.sorted().joined(separator: ",")
        return "\(color)|\(stats)|\(track)|\(shade)|\(dim)|\(karte)|\(loaded)"
    }

    // Dieser Body war 121 Zeilen und der teuerste Ausdruck der App (>500 ms im Build-Log): zehn
    // Geschwister, drei Picker, Gesten mit CGFloat-Rechnung und mehrere Ternaries in einem einzigen
    // ViewBuilder — dessen Pruefaufwand waechst ueberproportional. Jetzt ein eigener, explizit
    // typisierter Ausdruck pro Abschnitt; der VStack flacht die TupleViews genauso ab, also bleiben
    // Reihenfolge, Abstaende und Bildmasse Punkt fuer Punkt gleich.
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    previewBlock
                    titleAndTrack
                    photoAndRunRow
                    shadeAndStats
                    shareButton
                }
                .padding()
            }
            .navigationTitle(Loc.t("sd.share", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { cancelToolbar }
        }
        .task { await loadDefaults() }
        .task(id: configKey) { await refresh() }
        .task(id: saveKey) { await saveDefault() }
        .onChange(of: photoItem) { item in loadPickedPhoto(item) }
        .sheet(item: $shareURL) { item in ActivityView(items: [item.url]) }
    }

    @ToolbarContentBuilder private var cancelToolbar: some ToolbarContent {
        ToolbarItem(placement: .cancellationAction) { Button(Loc.t("common.cancel", lang)) { dismiss() } }
    }

    @ViewBuilder private var previewBlock: some View {
        preview
        photoHint
    }

    // Vorschau (quadratisch); mit Foto: ziehen zum Verschieben, kneifen zum Zoomen.
    private var preview: some View {
        previewStack
            .aspectRatio(1, contentMode: .fit)
            .contentShape(Rectangle())
            .background(previewSizeReader)
            .gesture(photoGesture, including: gestureMask)
    }

    private var previewStack: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 14).fill(Color(.secondarySystemBackground))
            previewImage
            if loading { ProgressView() }
        }
    }

    @ViewBuilder private var previewImage: some View {
        if let composited {
            Image(uiImage: composited).resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 14))
        }
    }

    private var previewSizeReader: some View {
        GeometryReader { g in
            Color.clear
                .onAppear { previewSide = g.size.width }
                .onChange(of: g.size) { s in previewSide = s.width }
        }
    }

    // Gesten getrennt vom Layout; die Umrechnung Vorschau -> 1080er-Einheiten steckt in den Methoden
    // unten (gemischte CGFloat-Arithmetik im ViewBuilder war einer der Kostentreiber).
    private var photoGesture: some Gesture {
        SimultaneousGesture(
            DragGesture()
                .onChanged { v in onPhotoDrag(v.translation) }
                .onEnded { _ in baseOffset = offset },
            MagnificationGesture()
                .onChanged { m in onPhotoMagnify(m) }
                .onEnded { _ in baseScale = scale }
        )
    }

    private var gestureMask: GestureMask { photo == nil ? .subviews : .all }

    private func onPhotoDrag(_ t: CGSize) {
        let k: CGFloat = 1080 / max(previewSide, 1)
        offset = CGSize(width: baseOffset.width + t.width * k,
                        height: baseOffset.height + t.height * k)
        updatePreview()
    }

    private func onPhotoMagnify(_ m: CGFloat) {
        scale = max(0.5, baseScale * m)
        updatePreview()
    }

    @ViewBuilder private var photoHint: some View {
        if photo != nil {
            Text(Loc.t("share.photoHint", lang)).font(.caption2).foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .center)
        }
    }

    @ViewBuilder private var titleAndTrack: some View {
        TextField(Loc.t("share.cardTitlePlaceholder", lang), text: $title)
            .textFieldStyle(.roundedBorder)
            .onChange(of: title) { newVal in clampTitle(newVal) }
        Toggle(Loc.t("share.showTrack", lang), isOn: $track)
        colorPicker
    }

    // Track-Farbe (Labels weggelassen — selbsterklärend). Die .tag()-Aufrufe bleiben direkte Kinder
    // des Pickers, sonst findet die Auswahl ihre Eintraege nicht.
    @ViewBuilder private var colorPicker: some View {
        if track {
            Picker("", selection: $color) {
                Text(Loc.t("share.color.cyan", lang)).tag("cyan")
                Text(Loc.t("share.color.speed", lang)).tag("speed")
                if hasHr { Text(Loc.t("share.color.hr", lang)).tag("hr") }
            }.pickerStyle(.segmented)
        }
    }

    @ViewBuilder private var photoAndRunRow: some View {
        // Foto-Hintergrund links + Lauf-Auswahl rechts in einer Zeile.
        HStack {
            photoPickerButton
            removePhotoButton
            Spacer()
            runPicker
        }
        hintergrundPicker
        dimSlider
    }

    private var photoPickerButton: some View {
        PhotosPicker(selection: $photoItem, matching: .images) {
            Label(photoButtonLabel, systemImage: "photo")
        }.buttonStyle(.bordered)
    }

    @ViewBuilder private var removePhotoButton: some View {
        if photo != nil {
            Button(Loc.t("share.noPhoto", lang), role: .destructive) {
                removePhoto()
            }.buttonStyle(.bordered)
        }
    }

    @ViewBuilder private var runPicker: some View {
        if track && segs.count >= 2 {
            Picker("", selection: $highlight) {
                Text(Loc.t("share.allRuns", lang)).tag(-1)
                ForEach(Array(segs.enumerated()), id: \.offset) { i, seg in
                    Text(runLabel(i, seg)).tag(i)
                }
            }.pickerStyle(.menu)
        }
    }

    /// Hintergrund: einfarbig | Karte | Satellit. Ein Foto gewinnt und blendet die Zeile aus —
    /// zwei Hintergruende gleichzeitig gibt es nicht (wie PWA und Android).
    @ViewBuilder private var hintergrundPicker: some View {
        if photo == nil {
            Picker("", selection: $karte) {
                Text(Loc.t("share.noPhoto", lang)).tag("")
                Text(Loc.t("map.street", lang)).tag("karte")
                Text(Loc.t("map.satellite", lang)).tag("satellit")
            }
            .pickerStyle(.segmented)
            .onChange(of: karte) { _ in autoFuer = nil }
        }
    }

    @ViewBuilder private var dimSlider: some View {
        if photo != nil || !karte.isEmpty {
            // `updatePreview()` zeichnet den Schleier nur UNTER einem Foto; bei der Karte
            // steckt er schon im Serverbild, der Regler loest dort ueber `refreshKey` ein
            // Neuladen aus.
            Slider(value: $dim, in: 0...0.85) { _ in } .onChange(of: dim) { _ in updatePreview() }
        }
    }

    @ViewBuilder private var shadeAndStats: some View {
        Picker("", selection: $shade) {
            Text(Loc.t("theme.light", lang)).tag("light")
            Text(Loc.t("theme.dark", lang)).tag("dark")
        }.pickerStyle(.segmented)
        statChips
    }

    @ViewBuilder private var statChips: some View {
        if !avail.isEmpty {
            FlowChips(items: avail, selected: sel) { k in
                toggleStat(k)
            } label: { Loc.t("share.stat.\($0)", lang) }
        }
    }

    private var shareButton: some View {
        Button {
            writeAndShare()
        } label: {
            Label(Loc.t("sd.share", lang), systemImage: "square.and.arrow.up")
                .frame(maxWidth: .infinity)
        }
        .buttonStyle(.borderedProminent)
        .disabled(composited == nil)
    }

    /// Bild kommt vom Server: nur Abfahrten, keine Aufstiege (LaufArt.swift)
    private var segs: [Segment] { (session.analysis?.segments ?? []).filter { !$0.istAufstieg } }

    // Texte vorab typisiert: Ternary, Verkettung und Interpolation sind im ViewBuilder die teuersten
    // Konstrukte (jede + -Ueberladung muss geprueft werden). Ergebnis-Strings unveraendert.
    private var photoButtonLabel: String {
        photo == nil ? Loc.t("share.addPhoto", lang) : Loc.t("share.changePhoto", lang)
    }

    private func runLabel(_ i: Int, _ seg: Segment) -> String {
        let m: Double = seg.distance_m ?? 0
        let km: String = m >= 1000 ? String(format: "%.1f km", m / 1000) : "\(Int(m)) m"
        let name: String = Loc.t("share.runLabel", lang).replacingOccurrences(of: "{n}", with: "\(i + 1)")
        return name + " · " + km
    }

    // Ablauflogik als Methoden statt als Closures im ViewBuilder.
    private func clampTitle(_ newVal: String) {
        if newVal.count > 40 { title = String(newVal.prefix(40)) }
    }

    private func toggleStat(_ k: String) {
        if sel.contains(k) { sel.remove(k) } else { sel.insert(k) }
    }

    private func removePhoto() {
        photo = nil; photoVersion += 1; updatePreview()
    }

    private func loadPickedPhoto(_ item: PhotosPickerItem?) {
        guard let item else { return }
        Task {
            if let data = try? await item.loadTransferable(type: Data.self), let img = UIImage(data: data) {
                photo = img; scale = 1; baseScale = 1; offset = .zero; baseOffset = .zero
                photoVersion += 1; updatePreview()
            }
        }
    }

    private func loadDefaults() async {
        sel = Set(avail)
        if let all = try? await Api.settings(), let sh = all["share"] as? [String: Any] {
            if let c = sh["color"] as? String, c == "cyan" || c == "speed" || (c == "hr" && hasHr) { color = c }
            if let st = sh["stats"] as? [String] {
                let keep = st.filter { avail.contains($0) }
                if !keep.isEmpty { sel = Set(keep) }
            }
            if let tr = sh["track"] as? Bool { track = tr }
            if let s = sh["shade"] as? String, s == "light" || s == "dark" { shade = s }
            if let d = sh["dim"] as? Double { dim = d }
            if let k = sh["karte"] as? String, k == "karte" || k == "satellit" { karte = k }
        }
        highlight = initialHighlight   // #37: gewählter Lauf aus der Detailansicht
        // Default-Hintergrund: erstes Foto der Session (wie PWA). /media ist öffentlich.
        if photo == nil,
           let first = (try? await Api.sessionPhotos(session.id))?.first?.url,
           let url = Api.mediaURL(first),
           let (data, _) = try? await Lesekopie.daten(from: url),
           let img = UIImage(data: data) {
            photo = img; photoVersion += 1; updatePreview()
        }
        loaded = true
    }

    private func refresh() async {
        guard loaded else { return }
        loading = true
        try? await Task.sleep(nanoseconds: 220_000_000)
        if Task.isCancelled { return }
        let chosen = Self.statOrder.filter { sel.contains($0) }
        let bg = photo != nil ? "transparent" : (karte.isEmpty ? "navy" : karte)
        let kartenBg = !karte.isEmpty && photo == nil
        // Erstes Bild einer Ebene: messen lassen (-1), danach den festen Wert schicken.
        let brauchtAuto = kartenBg && autoFuer != karte
        let werte = try? await Api.shareCardMitDim(
            session.id, color: color, stats: chosen, track: track, title: title, shade: shade,
            bg: bg, highlight: highlight,
            dim: !kartenBg ? nil : (brauchtAuto ? -1 : dim))
        if let (data, gemessen) = werte {
            cardImage = UIImage(data: data)
            updatePreview()
            if brauchtAuto {
                autoFuer = karte
                // Kostet EIN zusaetzliches Rendern (der neue Reglerwert loest refresh erneut aus,
                // diesmal mit festem dim) — dafuer steht der Regler an der gemessenen Stelle, und
                // die Kacheln liegen dann im Plattencache des Servers.
                if let g = gemessen, abs(g - dim) > 0.001 { dim = g }
            }
        }
        loading = false
    }

    private func saveDefault() async {
        guard loaded else { return }
        try? await Task.sleep(nanoseconds: 500_000_000)
        if Task.isCancelled { return }
        let chosen = Self.statOrder.filter { sel.contains($0) }
        try? await Api.saveSettings(["share": ["color": color, "stats": chosen, "track": track, "shade": shade, "dim": dim, "karte": karte]])
    }

    // Foto (Cover-Fit + Zoom/Pan) + Scrim (dim) + server-Card zusammensetzen — wie das Canvas
    // der PWA. Ohne Foto = nur die Card auf 1080er-Fläche.
    private func compose() -> UIImage? {
        guard let card = cardImage else { return nil }
        let n: CGFloat = 1080
        let renderer = UIGraphicsImageRenderer(size: CGSize(width: n, height: n))
        return renderer.image { ctx in
            if let p = photo {
                // Alle Zwischenwerte explizit CGFloat: gemischte Int/Double-Arithmetik zwingt den
                // Type-Checker durch die Zahl-Ueberladungen. Gerechnet wird exakt dasselbe.
                let base: CGFloat = max(n / p.size.width, n / p.size.height)   // Cover-Fit
                let w: CGFloat = p.size.width * base * scale
                let h: CGFloat = p.size.height * base * scale
                let x: CGFloat = (n - w) / 2 + offset.width
                let y: CGFloat = (n - h) / 2 + offset.height
                p.draw(in: CGRect(x: x, y: y, width: w, height: h))
                // Scrim MUSS mit .normal blenden — ctx.fill nutzt sonst .copy und LÖSCHT das Foto.
                UIColor(red: 2.0/255.0, green: 6.0/255.0, blue: 23.0/255.0, alpha: CGFloat(dim)).setFill()
                ctx.fill(CGRect(x: 0, y: 0, width: n, height: n), blendMode: .normal)
            }
            card.draw(in: CGRect(x: 0, y: 0, width: n, height: n))
        }
    }

    private func updatePreview() { composited = compose() }

    private func writeAndShare() {
        guard let img = compose(), let data = img.pngData() else { return }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("pumpfoil-\(session.id).png")
        do { try data.write(to: url); shareURL = ShareItem(url: url) } catch {}
    }
}

private struct ShareItem: Identifiable { let id = UUID(); let url: URL }

// Einfache Chip-Reihe (umbrechend) fuer die Stats-Auswahl.
private struct FlowChips: View {
    let items: [String]
    let selected: Set<String>
    let onToggle: (String) -> Void
    let label: (String) -> String

    var body: some View {
        // ViewThatFits-freie, simple umbrechende Anordnung via Wrap.
        Wrap(items, spacing: 8) { k in
            Button { onToggle(k) } label: {
                Text(label(k))
                    .font(.subheadline)
                    .padding(.horizontal, 12).padding(.vertical, 6)
                    .background(selected.contains(k) ? Color.accentColor.opacity(0.25) : Color(.tertiarySystemFill))
                    .foregroundStyle(selected.contains(k) ? Color.accentColor : Color.primary)
                    .clipShape(Capsule())
            }
            .buttonStyle(.plain)
        }
    }
}

// Minimaler Wrap-Container (HStack mit Umbruch) fuer wenige Chips.
private struct Wrap<Data: RandomAccessCollection, Content: View>: View where Data.Element: Hashable {
    let data: Data
    let spacing: CGFloat
    let content: (Data.Element) -> Content
    init(_ data: Data, spacing: CGFloat, @ViewBuilder content: @escaping (Data.Element) -> Content) {
        self.data = data; self.spacing = spacing; self.content = content
    }
    // Grobe Aufteilung in Reihen zu je 3 — reicht fuer bis zu 8 Stats. Die stride/map/Slice-Generik
    // steht als typisierte Property ausserhalb des ViewBuilder.
    private var rows: [[Data.Element]] {
        let perRow: Int = 3
        let elems: [Data.Element] = Array(data)
        return stride(from: 0, to: elems.count, by: perRow).map { start in
            Array(elems[start..<min(start + perRow, elems.count)])
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: spacing) {
            ForEach(Array(rows.enumerated()), id: \.offset) { _, row in
                HStack(spacing: spacing) { ForEach(row, id: \.self) { content($0) } }
            }
        }
    }
}

// UIActivityViewController-Bruecke fuers System-Share-Sheet.
struct ActivityView: UIViewControllerRepresentable {
    let items: [Any]
    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }
    func updateUIViewController(_ vc: UIActivityViewController, context: Context) {}
}
