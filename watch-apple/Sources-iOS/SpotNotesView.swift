import PhotosUI
import SwiftUI

// Spot-Beschreibungen (Paritaet zur PWA): je Nutzer EIN Textblock + Fotos pro Spot, alle
// untereinander, mit Herzchen bewertbar. Sitzt wie im Web zwischen Spot-Wetter und Session-Liste.
//
// Schreiben darf nur, wer eine eigene Session an dem Spot hat — das entscheidet der Server
// (`can_write`); ohne das erscheint kein Bearbeiten-Knopf. Fremde Beitraege sind unantastbar,
// jeder pflegt nur seinen eigenen Abschnitt.
struct SpotNotesView: View {
    let spotId: Int
    let lang: String

    @State private var data: SpotNotesOut?
    @State private var fehler = false
    @State private var editing = false
    @State private var draft = ""
    @State private var busy = false
    @State private var pickerItem: PhotosPickerItem?
    // Darstellung des Bilderwaehlers EXPLIZIT, s. Kommentar an `aktionen`.
    @State private var zeigeWaehler = false
    @State private var gross: Bild?
    // Auswahl aus den EIGENEN Session-Fotos dieses Spots (nil = zu). Warum das trotz
    // System-Bildwaehler wichtig ist (Jan, 25.08.): auf dem Telefon liegen tausende Fotos,
    // hier stehen genau die, die zu diesem Spot gehoeren.
    @State private var waehler: [MySessionPhoto]?

    var body: some View {
        // Group statt zweier Zweige, DAMIT die Ansicht immer existiert und `.task` laeuft.
        // KORREKTUR vom 07.09.2026: „Ohne Inhalt gibt Group nichts aus" stimmt — aber dann laeuft
        // der Task auch NICHT. Belegt an zwei Ansichten an einem Tag (hier und SpotRecordsView):
        // beide blieben stumm leer, obwohl der Server Daten lieferte, und beide liefen sofort,
        // nachdem sie im Ausgangszustand etwas Sichtbares ausgaben. Der Ladehinweis unten ist
        // also nicht Kosmetik, sondern die Bedingung dafuer, dass ueberhaupt geladen wird.
        Group {
            // Platzhalter, SOLANGE nichts geladen ist. Der Kommentar unten behauptete, eine
            // leere `Group` genuege, damit `.task` laeuft — die Praxis sagt etwas anderes: die
            // Rekord-Ansicht (SpotRecordsView) lud ihre Daten erst, nachdem sie im Ausgangs-
            // zustand etwas Sichtbares ausgab. Ohne diesen Zweig blieben die Beschreibungen
            // stumm leer, obwohl der Server sie lieferte (07.09.2026, an Illmensee belegt:
            // can_write true, eine Beschreibung — angezeigt wurde nichts, nicht einmal ein
            // Fehler).
            if data == nil && !fehler {
                Section { Text(Loc.t("common.loading", lang)).font(.caption).foregroundStyle(.secondary) }
                    header: { Text(Loc.t("spotnote.title", lang)) }
            } else if fehler {
                Section { Text(Loc.t("spotnote.loadFailed", lang)).font(.caption).foregroundStyle(.secondary) }
                    header: { Text(Loc.t("spotnote.title", lang)) }
            } else if let d = data, d.can_write || !d.notes.isEmpty {
                Section {
                    Text(Loc.t("spotnote.disclaimer", lang))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    if d.can_write {
                        ownBlock(d)
                        aktionen(d)   // Textlinks, s. Kommentar dort
                    }
                    ForEach(d.notes.filter { !$0.mine }) { n in noteBlock(n, own: false) }
                    if d.notes.filter({ !$0.mine }).isEmpty && !d.can_write {
                        Text(Loc.t("spotnote.none", lang)).font(.caption).foregroundStyle(.secondary)
                    }
                } header: {
                    Text(Loc.t("spotnote.title", lang))
                }
            }
        }
        .task(id: spotId) { await load() }
        .onChange(of: pickerItem) { item in upload(item) }
        // Bilderwaehler HIER oben neben den Sheets, nicht am Link (s. Kommentar an `aktionen`).
        .photosPicker(isPresented: $zeigeWaehler, selection: $pickerItem, matching: .images)
        .sheet(isPresented: $editing) { editSheet() }
        .sheet(item: $gross) { b in FullBild(url: b.url) }
        .sheet(isPresented: Binding(get: { waehler != nil }, set: { if !$0 { waehler = nil } })) {
            sessionFotoWahl()
        }
    }

    // Ein Bild als identifizierbares Element — `sheet(item:)` braucht Identifiable.
    private struct Bild: Identifiable { let url: String; var id: String { url } }

    private struct FullBild: View {
        let url: String
        var body: some View {
            NetzBild(url: Api.mediaURL(url)) { stand in
                switch stand {
                case .da(let img): img.resizable().scaledToFit()
                default:           ProgressView()
                }
            }
        }
    }

    @ViewBuilder private func ownBlock(_ d: SpotNotesOut) -> some View {
        let meine = d.notes.first(where: { $0.mine })
        VStack(alignment: .leading, spacing: 6) {
            if let m = meine {
                noteBlock(m, own: true)
            } else {
                Text(Loc.t("spotnote.invite", lang)).font(.footnote)
            }
        }
    }

    /// Die drei Aktionen als TEXTLINKS in einer Zeile (Jan, 19.10.2026: „als layouteten text …
    /// anstelle dieser iOS Buttons die irgendwas mit sich bringen was wir nicht wollen? so wie die
    /// älter / neuer links"). Davor (18./19.10.) drei `.bordered`-Knoepfe: der erste reagierte erst
    /// beim zweiten Tipp, der mittlere gar nicht.
    ///
    /// Darum hier KEIN `Button`, sondern Text + `.onTapGesture`: ein `Button` in einer Listenzeile macht
    /// die ganze Zeile zur Tippflaeche (Memory swiftui-listenzeile-mehrere-knoepfe, 07.09.), eine
    /// Geste gilt nur fuer ihren eigenen Text. Der Bilderwaehler haengt NICHT mehr am Link, sondern
    /// oben an der Ansicht neben den `.sheet` (die dort nachweislich funktionieren) — am Knopf in
    /// der Zeile kam seine Darstellung nicht durch. Passt die Zeile nicht, stehen die Links untereinander.
    @ViewBuilder private func aktionen(_ d: SpotNotesOut) -> some View {
        let meine = d.notes.first(where: { $0.mine })
        let fotos: Bool = (meine?.photos.count ?? 0) < d.max_photos
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 18) { aktionsLinks(meine, fotos: fotos) ; Spacer(minLength: 0) }
            VStack(alignment: .leading, spacing: 10) { aktionsLinks(meine, fotos: fotos) }
        }
        .font(.subheadline)
        .padding(.vertical, 2)
        .opacity(busy ? 0.5 : 1)
    }

    @ViewBuilder private func aktionsLinks(_ meine: SpotNote?, fotos: Bool) -> some View {
        aktionsLink(meine == nil ? Loc.t("spotnote.write", lang) : Loc.t("spotnote.edit", lang),
                    symbol: "square.and.pencil") {
            draft = meine?.text ?? ""
            editing = true
        }
        if fotos {
            aktionsLink(Loc.t("spotnote.addPhoto", lang), symbol: "photo.badge.plus") {
                zeigeWaehler = true
            }
            aktionsLink(Loc.t("spotnote.fromSession", lang), symbol: "photo.on.rectangle") {
                Task {
                    busy = true
                    waehler = (try? await Api.mySpotSessionPhotos(spotId)) ?? []
                    busy = false
                }
            }
        }
    }

    /// Ein Textlink: Symbol + Wort in Akzentfarbe, Tipp nur auf genau diesem Element.
    private func aktionsLink(_ titel: String, symbol: String, _ aktion: @escaping () -> Void) -> some View {
        HStack(spacing: 5) {
            Image(systemName: symbol)
            Text(titel).lineLimit(1)
        }
        .foregroundStyle(Color.accentColor)
        .contentShape(Rectangle())
        .onTapGesture { if !busy { aktion() } }
        .accessibilityAddTraits(.isButton)
    }

    @ViewBuilder private func noteBlock(_ n: SpotNote, own: Bool) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                AvatarView(name: n.name, url: Api.mediaURL(n.avatar_url), size: 28, userId: n.user_id)
                VStack(alignment: .leading, spacing: 0) {
                    Text(n.name ?? "—").font(.subheadline.weight(.semibold))
                    if let u = n.updated_at {
                        Text("\(Loc.t("spotnote.updated", lang)) \(String(u.prefix(10)))")
                            .font(.caption2).foregroundStyle(.secondary)
                    }
                }
                Spacer()
                Button {
                    Task { _ = try? await Api.likeSpotNote(n.id); await load() }
                } label: {
                    HStack(spacing: 3) {
                        Image(systemName: n.liked ? "heart.fill" : "heart")
                            .foregroundStyle(n.liked ? .red : .secondary)
                        if n.like_count > 0 { Text("\(n.like_count)").font(.caption) }
                    }
                }
                .buttonStyle(.plain)
                if !own {
                    Button {
                        Task { try? await Api.reportSpotNote(n.id); await load() }
                    } label: {
                        Image(systemName: "flag")
                            .foregroundStyle(n.my_report ? .red : .secondary)
                    }
                    .buttonStyle(.plain)
                }
            }
            if !n.text.isEmpty {
                Text(n.text).font(.body)
            }
            if !n.photos.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(n.photos) { p in
                            ZStack(alignment: .topTrailing) {
                                NetzBild(url: Api.mediaURL(p.thumb_url ?? p.url)) { stand in
                                    switch stand {
                                    case .da(let img): img.resizable().scaledToFill()
                                    default:           Color.gray.opacity(0.2)
                                    }
                                }
                                .frame(width: 88, height: 88)
                                .clipShape(RoundedRectangle(cornerRadius: 10))
                                .onTapGesture { gross = Bild(url: p.url) }
                                if own {
                                    Button {
                                        Task {
                                            busy = true
                                            try? await Api.deleteSpotNotePhoto(spotId, photoId: p.id)
                                            await load()
                                            busy = false
                                        }
                                    } label: {
                                        Image(systemName: "xmark.circle.fill").foregroundStyle(.red)
                                    }
                                    .buttonStyle(.plain)
                                    .padding(2)
                                }
                            }
                            // Eigene Fotos umsortieren (web SpotNotes.tsx): Pfeile unten im Bild
                            .overlay(alignment: .bottomLeading) { if own && n.photos.count > 1 { schiebePfeile(n.photos, p.id) } }
                        }
                    }
                }
            }
        }
        .padding(.vertical, 2)
    }

    private func schiebePfeile(_ fotos: [SpotNotePhoto], _ id: Int) -> some View {
        let i: Int = fotos.firstIndex { $0.id == id } ?? 0
        return HStack(spacing: 4) {
            schiebePfeil("chevron.left", "spotnote.moveLeft", aus: i == 0) { schieben(fotos, i, -1) }
            schiebePfeil("chevron.right", "spotnote.moveRight", aus: i == fotos.count - 1) { schieben(fotos, i, 1) }
        }
        .padding(4)
    }

    private func schiebePfeil(_ symbol: String, _ text: String, aus: Bool, _ aktion: @escaping () -> Void) -> some View {
        Button { aktion() } label: {
            Image(systemName: symbol).font(.caption.weight(.bold)).foregroundStyle(.white)
                .frame(width: 26, height: 24)
                .background(Color.black.opacity(0.6), in: RoundedRectangle(cornerRadius: 6))
        }
        .buttonStyle(.plain)
        .opacity(aus ? 0.35 : 1)
        .disabled(aus || busy)
        .accessibilityLabel(Loc.t(text, lang))
    }

    private func schieben(_ fotos: [SpotNotePhoto], _ i: Int, _ um: Int) {
        var ids: [Int] = fotos.map { $0.id }
        let j: Int = i + um
        guard j >= 0, j < ids.count else { return }
        ids.swapAt(i, j)
        busy = true
        Task {
            try? await Api.sortSpotNotePhotos(spotId, ids: ids)
            await load()
            busy = false
        }
    }

    // Bearbeiten als Sheet: der Abschnitt sitzt in einer scrollenden Liste, ein Textfeld darin
    // verschwindet beim Tippen unter der Tastatur.
    @ViewBuilder private func editSheet() -> some View {
        // `data` ist optional; hier zaehlen nur zwei Werte daraus, also gleich entpacken
        // (ein `if let` um ein ganzes Form herum macht den Ausdruck fuer den Type-Checker teuer —
        // genau das hat frueher schon einmal den Xcode-Build haengen lassen).
        let maxText = data?.max_text ?? 2000
        let hatEigene = data?.notes.contains(where: { $0.mine }) ?? false
        NavigationStack {
            Form {
                Section {
                    TextEditor(text: $draft)
                        .frame(minHeight: 160)
                        .onChange(of: draft) { v in
                            if v.count > maxText { draft = String(v.prefix(maxText)) }
                        }
                    Text("\(draft.count)/\(maxText)").font(.caption2).foregroundStyle(.secondary)
                } header: {
                    Text(Loc.t("spotnote.placeholder", lang))
                }
                if hatEigene {
                    Section {
                        Button(role: .destructive) {
                            Task {
                                busy = true
                                try? await Api.deleteSpotNote(spotId)
                                editing = false
                                await load()
                                busy = false
                            }
                        } label: {
                            Text(Loc.t("common.delete", lang))
                        }
                    }
                }
            }
            .navigationTitle(Loc.t("spotnote.write", lang))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(Loc.t("common.cancel", lang)) { editing = false }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(Loc.t("common.save", lang)) {
                        Task {
                            busy = true
                            try? await Api.saveSpotNote(spotId, text: draft)
                            editing = false
                            await load()
                            busy = false
                        }
                    }
                }
            }
        }
    }

    // Gitter der eigenen Session-Fotos; Tippen uebernimmt das Bild in die Beschreibung.
    @ViewBuilder private func sessionFotoWahl() -> some View {
        let liste = waehler ?? []
        NavigationStack {
            Group {
                if liste.isEmpty {
                    Text(Loc.t("spotnote.noSessionPhotos", lang)).foregroundStyle(.secondary).padding()
                } else {
                    ScrollView {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 88), spacing: 6)], spacing: 6) {
                            ForEach(liste) { p in
                                NetzBild(url: Api.mediaURL(p.thumb_url ?? p.url)) { stand in
                                    switch stand {
                                    case .da(let img): img.resizable().scaledToFill()
                                    default:           Color.gray.opacity(0.2)
                                    }
                                }
                                .frame(width: 88, height: 88)
                                .clipShape(RoundedRectangle(cornerRadius: 10))
                                .onTapGesture {
                                    Task {
                                        busy = true
                                        try? await Api.adoptSpotNotePhoto(spotId, photoId: p.id)
                                        waehler = nil
                                        await load()
                                        busy = false
                                    }
                                }
                            }
                        }
                        .padding()
                    }
                }
            }
            .navigationTitle(Loc.t("spotnote.fromSession", lang))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(Loc.t("common.close", lang)) { waehler = nil }
                }
            }
        }
    }

    private func load() async {
        // Scheitert der Abruf, blieb `data` nil und die ganze Ansicht gab NICHTS aus — von
        // „dieser Spot hat keine Beschreibung" nicht zu unterscheiden. Genau daran haben wir am
        // 07.09.2026 gesucht, waehrend der Server die Beschreibung nachweislich lieferte.
        // Der Grund landet jetzt wenigstens im Log.
        do {
            data = try await Api.spotNotes(spotId)
        } catch {
            print("SpotNotes \(spotId) nicht geladen: \(error)")
            fehler = true
        }
    }

    private func upload(_ item: PhotosPickerItem?) {
        guard let item else { return }
        Task {
            busy = true
            if let raw = try? await item.loadTransferable(type: Data.self) {
                try? await Api.uploadSpotNotePhoto(spotId, data: downscaleJPEG(raw))
                await load()
            }
            pickerItem = nil
            busy = false
        }
    }
}


/// „Anderen Namen vorschlagen" (PWA SpotRenameRequest.tsx). BEWUSST NUR EIN VORSCHLAG (Jan,
/// 12.09.2026: „sonst wird das ne witz-runde") — geht als Feedback ein, entschieden wird von Hand.
/// Der Meldetext ist ENGLISCH und fest aufgebaut. Nur fuer die, die hier selbst gefahren sind.
struct SpotNamensVorschlag: View {
    let spotId: Int
    let spotName: String
    let lang: String
    @State private var meiner = false
    @State private var offen = false

    var body: some View {
        Group {
            if meiner {
                Section {
                    Button(Loc.t("spotRename.cta", lang)) { offen = true }
                }
            } else {
                Color.clear.frame(height: 0).listRowBackground(Color.clear)
            }
        }
        .task(id: spotId) { meiner = (try? await Api.spotMine(spotId)) ?? false }
        .sheet(isPresented: $offen) { SpotNamensDialog(spotId: spotId, spotName: spotName, lang: lang) }
    }
}

private struct SpotNamensDialog: View {
    let spotId: Int
    let spotName: String
    let lang: String
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var grund = ""
    @State private var busy = false
    @State private var fertig = false
    @State private var fehler: String? = nil

    private var vorschlag: String { name.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var kannSenden: Bool {
        vorschlag.count >= 2 && vorschlag != spotName.trimmingCharacters(in: .whitespaces) && !busy
    }

    var body: some View {
        NavigationStack {
            Form {
                if fertig {
                    Text(Loc.t("spotRename.sent", lang))
                } else {
                    Section { Text(Loc.t("spotRename.hint", lang)).font(.callout) }
                    Section(Loc.t("spotRename.current", lang)) { Text(spotName) }
                    Section(Loc.t("spotRename.proposed", lang)) {
                        TextField("", text: $name).onChange(of: name) { v in if v.count > 60 { name = String(v.prefix(60)) } }
                    }
                    Section(Loc.t("spotRename.reason", lang)) {
                        TextField("", text: $grund, axis: .vertical).lineLimit(2...4)
                            .onChange(of: grund) { v in if v.count > 200 { grund = String(v.prefix(200)) } }
                    }
                    if let f = fehler { Text(f).foregroundStyle(.red) }
                }
            }
            .navigationTitle(Loc.t("spotRename.title", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { knoepfe }
        }
    }

    @ToolbarContentBuilder private var knoepfe: some ToolbarContent {
        ToolbarItem(placement: .cancellationAction) {
            Button(Loc.t(fertig ? "common.close" : "common.cancel", lang)) { dismiss() }
        }
        if !fertig {
            ToolbarItem(placement: .confirmationAction) {
                Button(Loc.t("spotRename.send", lang)) { senden() }.disabled(!kannSenden)
            }
        }
    }

    private func senden() {
        busy = true
        fehler = nil
        let kopf: String = "Spot name change requested\nSpot: \(spotName) (#\(spotId))\nProposed: \(vorschlag)"
        let g: String = grund.trimmingCharacters(in: .whitespacesAndNewlines)
        let text: String = g.isEmpty ? kopf : "\(kopf)\nReason: \(g)"
        Task {
            do {
                _ = try await Api.submitFeedback(String(text.prefix(500)), url: "/sessions?spot=\(spotId)")
                fertig = true
            } catch { fehler = error.localizedDescription }
            busy = false
        }
    }
}
