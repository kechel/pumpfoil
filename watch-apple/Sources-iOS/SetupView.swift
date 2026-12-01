import SwiftUI

// Detailliertes Setup: Stab, Mastlänge, Shim, Boards — je „meine" markieren + einen Standard,
// pro Session überschreibbar (das passiert in der Session-Detailansicht). Spiegelt
// web/src/pages/Setup.tsx, inklusive der Server-Grenzen: Mast 30–130 cm, Shim −5…+5°.
// Der Standard ist ein Stern (SF Symbol, kein Emoji); nochmal antippen hebt ihn auf.
// Nach jedem Speichern werden die Einstellungen neu gelesen — der Server dedupliziert und
// begrenzt, die Anzeige soll zeigen, was wirklich gespeichert ist.
// Absichtlich viele kleine Teil-Views: große verschachtelte Ausdrücke lassen Xcodes
// Type-Checker beim Archivieren hängen ([[ios-swift-typecheck-hang]]).
// Seit dem App-Port (Phase 7, 04.11.2026) in Teilen als Reiter der Ausruestung (AusruestungView.swift): `teil` =
// "stabs" | "boards" | "mast" | "jeSport" (dazu dort die Sportarten); nil = alles untereinander wie bisher.
struct SetupView: View {
    @AppStorage("appLang") private var lang = "de"
    var teil: String? = nil
    var eingebettet: Bool = false
    private func zeigt(_ t: String) -> Bool { teil == nil || teil == t }

    @State private var stabs: [StabBrief] = []
    @State private var brands: [String] = []
    @State private var boards: [BoardBrief] = []
    @State private var myStabs: [Int] = []
    @State private var stabId: Int?
    @State private var myMasts: [Int] = []
    @State private var mastLen: Int?
    @State private var myShims: [Double] = []
    @State private var shimDeg: Double?
    @State private var boardId: Int?

    @State private var query = ""
    @State private var brand = ""
    @State private var newMast = ""
    @State private var newShim = ""
    @State private var nsBrand = ""
    @State private var nsModel = ""
    @State private var nsSize = ""
    @State private var stabErr = ""
    @State private var nbName = ""
    @State private var nbVol = ""
    @State private var nbLen = ""
    // Board bearbeiten (Alert mit drei Feldern)
    @State private var editBoard: BoardBrief?
    @State private var ebName = ""
    @State private var ebVol = ""
    @State private var ebLen = ""
    @State private var loading = true

    var body: some View {
        Form {
            if teil == nil || teil == "mast" {
                Section { Text(Loc.t("setup.hint", lang)).font(.callout).foregroundStyle(.secondary) }
            }
            if loading {
                Section { HStack { Spacer(); ProgressView(); Spacer() } }
            } else {
                teile
            }
        }
        .navigationTitle(Loc.t(eingebettet ? "gear.title" : "setup.title", lang))
        .task { await load() }
        .alert(Loc.t("setup.boardEdit", lang), isPresented: editBoardOffen) {
            TextField(Loc.t("setup.boardNamePlaceholder", lang), text: $ebName)
            TextField(Loc.t("setup.boardVolPlaceholder", lang), text: $ebVol).keyboardType(.decimalPad)
            TextField(Loc.t("setup.boardLenPlaceholder", lang), text: $ebLen).keyboardType(.decimalPad)
            Button(Loc.t("common.save", lang)) { Task { await updateBoard() } }
            Button(Loc.t("common.cancel", lang), role: .cancel) { editBoard = nil }
        }
    }

    @ViewBuilder private var teile: some View {
        if zeigt("stabs") { stabSections }
        if zeigt("mast") {
            mastSection
            shimSection
        }
        if zeigt("boards") { boardSection }
        if zeigt("jeSport") {
            // Reiter „Sportarten": Standard-Sportart + Sportarten an der Uhr ueber der Ausruestung je Sportart (wie im Web).
            if teil != nil { SportartenSection(lang: lang) }
            // Ausruestung je Sportart (19.10.2026), wie im Web
            EquipmentJeSportSection(stabs: stabs, boards: boards, myStabs: myStabs, myMasts: myMasts, lang: lang)
        }
    }

    // MARK: - Stabilizer

    private var filteredStabs: [StabBrief] {
        let q = query.trimmingCharacters(in: .whitespaces).lowercased()
        return stabs.filter { st in
            (brand.isEmpty || st.brand == brand)
                && (q.isEmpty || gearMatches("\(st.brand) \(st.model) \(st.size) \(st.aliases ?? "")", q))
        }
    }

    @ViewBuilder private var stabSections: some View {
        Section(Loc.t("setup.stabTitle", lang)) {
            TextField(Loc.t("foils.search", lang), text: $query)
            if !brands.isEmpty {
                Picker(Loc.t("foils.brand", lang), selection: $brand) {
                    Text(Loc.t("sessions.all", lang)).tag("")
                    ForEach(brands, id: \.self) { b in Text(b).tag(b) }
                }
            }
        }
        let mineList = filteredStabs.filter { myStabs.contains($0.id) }
        let restList = filteredStabs.filter { !myStabs.contains($0.id) }
        if !mineList.isEmpty {
            Section(Loc.t("setup.myStabs", lang)) { ForEach(mineList) { stabRow($0, isMine: true) } }
        }
        // Katalog nur ueber die Suche (Jan, 04.11.2026): ohne Suchbegriff stehen nur die eigenen da; „selbst anlegen"
        // erst unter den Treffern — wer seinen Stab sucht, soll ihn zuerst im Katalog finden.
        if stabSucht {
            Section(mineList.isEmpty ? Loc.t("foils.catalog", lang) : Loc.t("foils.more", lang)) {
                ForEach(restList) { stabRow($0, isMine: false) }
                if restList.isEmpty { Text(Loc.t("gear.noHits", lang)).foregroundStyle(.secondary) }
            }
            stabAnlegen
        } else {
            Section { Text(Loc.t("gear.searchHint", lang)).foregroundStyle(.secondary) }
        }
    }

    private var stabSucht: Bool { !query.trimmingCharacters(in: .whitespaces).isEmpty || !brand.isEmpty }

    @ViewBuilder private var stabAnlegen: some View {
        Section {
            Text(Loc.t("setup.stabAddHint", lang)).font(.callout).foregroundStyle(.secondary)
            TextField(Loc.t("setup.stabBrandPlaceholder", lang), text: $nsBrand)
            TextField(Loc.t("setup.stabModelPlaceholder", lang), text: $nsModel)
            TextField(Loc.t("setup.stabSizePlaceholder", lang), text: $nsSize)
            Button(Loc.t("foils.add", lang)) { Task { await addStab() } }
                .disabled(nsBrand.trimmingCharacters(in: .whitespaces).isEmpty
                          || nsModel.trimmingCharacters(in: .whitespaces).isEmpty)
            if !stabErr.isEmpty { Text(stabErr).foregroundStyle(.red) }
        }
        Section { MissingHintRow(question: Loc.t("setup.missingStab", lang), lang: lang,
                                 vorlage: Loc.t("setup.missingStabPrefill", lang)) }
    }

    @ViewBuilder private func stabRow(_ st: StabBrief, isMine: Bool) -> some View {
        HStack {
            Button {
                Task { await toggleStabDefault(st) }
            } label: {
                Image(systemName: stabId == st.id ? "star.fill" : "star")
                    .foregroundStyle(stabId == st.id ? Color.accentColor : Color.secondary)
            }
            .buttonStyle(.plain)
            VStack(alignment: .leading, spacing: 1) {
                Text("\(st.brand) \(st.model) \(st.size)".trimmingCharacters(in: .whitespaces))
                    .fontWeight(stabId == st.id ? .semibold : .regular)
                if let specs = stabSpecs(st) {
                    Text(specs).font(.caption).foregroundStyle(.secondary)
                }
            }
            Spacer()
            Button {
                Task { await toggleStabMine(st, isMine: isMine) }
            } label: {
                Image(systemName: isMine ? "xmark" : "plus")
                    .foregroundStyle(isMine ? Color.secondary : Color.accentColor)
            }
            .buttonStyle(.plain)
            if st.is_own == true {
                Button(role: .destructive) {
                    Task { await deleteStab(st) }
                } label: { Image(systemName: "trash") }
                    .buttonStyle(.plain)
            }
        }
    }

    // Spannweite und Fläche unter dem Namen — nur, wenn im Katalog gepflegt (der Server schickt
    // 0 als null, damit „nicht gepflegt" und „0 cm²" unterscheidbar bleiben). Wie web Setup.tsx;
    // gerechnet wird damit nichts.
    private func stabSpecs(_ st: StabBrief) -> String? {
        guard let span = st.span_cm, let area = st.area_cm2, span > 0, area > 0 else { return nil }
        let base: String = "\(fmtNum(span)) cm · \(fmtNum(area)) cm²"
        guard st.specs_estimated == true else { return base }
        return base + " · " + Loc.t("foils.specsEst", lang)
    }

    // MARK: - Werte-Abschnitte (Mast, Shim)

    @ViewBuilder private var mastSection: some View {
        Section(Loc.t("setup.mastTitle", lang)) {
            Text(Loc.t("setup.mastDesc", lang)).font(.callout).foregroundStyle(.secondary)
            if myMasts.isEmpty { Text(Loc.t("setup.emptyList", lang)).foregroundStyle(.secondary) }
            ForEach(myMasts, id: \.self) { m in
                valueRow(label: "\(m) cm", isDefault: mastLen == m,
                         onPick: { Task { await save(["mast_len_cm": mastLen == m ? NSNull() : m]) } },
                         onRemove: { Task { await removeMast(m) } })
            }
            HStack {
                TextField(Loc.t("setup.mastPlaceholder", lang), text: $newMast)
                    .keyboardType(.numberPad)
                Button(Loc.t("setup.addValue", lang)) { Task { await addMast() } }
            }
        }
    }

    @ViewBuilder private var shimSection: some View {
        Section(Loc.t("setup.shimTitle", lang)) {
            Text(Loc.t("setup.shimDesc", lang)).font(.callout).foregroundStyle(.secondary)
            if myShims.isEmpty { Text(Loc.t("setup.emptyList", lang)).foregroundStyle(.secondary) }
            ForEach(myShims, id: \.self) { v in
                valueRow(label: fmtShimValue(v), isDefault: shimDeg == v,
                         onPick: { Task { await save(["shim_deg": shimDeg == v ? NSNull() : v]) } },
                         onRemove: { Task { await removeShim(v) } })
            }
            HStack {
                TextField(Loc.t("setup.shimPlaceholder", lang), text: $newShim)
                Button(Loc.t("setup.addValue", lang)) { Task { await addShim() } }
            }
        }
    }

    @ViewBuilder private func valueRow(
        label: String, isDefault: Bool, onPick: @escaping () -> Void, onRemove: @escaping () -> Void
    ) -> some View {
        HStack {
            Button(action: onPick) {
                Image(systemName: isDefault ? "star.fill" : "star")
                    .foregroundStyle(isDefault ? Color.accentColor : Color.secondary)
            }
            .buttonStyle(.plain)
            Text(label).fontWeight(isDefault ? .semibold : .regular)
            Spacer()
            Button(action: onRemove) { Image(systemName: "xmark").foregroundStyle(.secondary) }
                .buttonStyle(.plain)
        }
    }

    // MARK: - Boards

    @ViewBuilder private var boardSection: some View {
        Section(Loc.t("setup.boardTitle", lang)) {
            Text(Loc.t("setup.boardDesc", lang)).font(.callout).foregroundStyle(.secondary)
            if boards.isEmpty { Text(Loc.t("setup.emptyList", lang)).foregroundStyle(.secondary) }
            ForEach(boards) { b in boardRow(b) }
            TextField(Loc.t("setup.boardNamePlaceholder", lang), text: $nbName)
            HStack {
                TextField(Loc.t("setup.boardVolPlaceholder", lang), text: $nbVol)
                TextField(Loc.t("setup.boardLenPlaceholder", lang), text: $nbLen)
            }
            Button(Loc.t("foils.add", lang)) { Task { await addBoard() } }
                .disabled(nbName.trimmingCharacters(in: .whitespaces).isEmpty)
        }
    }

    @ViewBuilder private func boardRow(_ b: BoardBrief) -> some View {
        HStack {
            Button {
                Task { await save(["board_id": boardId == b.id ? NSNull() : b.id]) }
            } label: {
                Image(systemName: boardId == b.id ? "star.fill" : "star")
                    .foregroundStyle(boardId == b.id ? Color.accentColor : Color.secondary)
            }
            .buttonStyle(.plain)
            VStack(alignment: .leading, spacing: 1) {
                Text(b.name).fontWeight(boardId == b.id ? .semibold : .regular)
                Text(boardSpecs(b)).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Button {
                ebName = b.name
                ebVol = b.volume_l.map { fmtNum($0) } ?? ""
                ebLen = b.length_cm.map { fmtNum($0) } ?? ""
                editBoard = b
            } label: { Image(systemName: "pencil").foregroundStyle(Color.secondary) }
                .buttonStyle(.plain)
                .accessibilityLabel(Loc.t("setup.boardEdit", lang))
                .padding(.trailing, 8)
            Button(role: .destructive) {
                Task { await deleteBoard(b) }
            } label: { Image(systemName: "trash") }
                .buttonStyle(.plain)
        }
    }

    private func boardSpecs(_ b: BoardBrief) -> String {
        var parts: [String] = []
        if let v = b.volume_l { parts.append("\(fmtNum(v)) l") }
        if let l = b.length_cm { parts.append("\(fmtNum(l)) cm") }
        return parts.isEmpty ? Loc.t("setup.noSpecs", lang) : parts.joined(separator: " · ")
    }

    // MARK: - Laden und Speichern

    private func load() async {
        loading = true
        defer { loading = false }
        stabs = (try? await Api.stabs()) ?? []
        brands = (try? await Api.stabBrands()) ?? []
        boards = (try? await Api.boards()) ?? []
        await refreshSettings()
    }

    private func refreshSettings() async {
        guard let s = try? await Api.settings() else { return }
        myStabs = (s["my_stabs"] as? [Any])?.compactMap { $0 as? Int } ?? []
        stabId = s["stab_id"] as? Int
        myMasts = (s["my_masts"] as? [Any])?.compactMap { $0 as? Int } ?? []
        mastLen = s["mast_len_cm"] as? Int
        myShims = (s["my_shims"] as? [Any])?.compactMap { v -> Double? in
            if let d = v as? Double { return d }
            if let i = v as? Int { return Double(i) }
            return nil
        } ?? []
        shimDeg = s["shim_deg"] as? Double ?? (s["shim_deg"] as? Int).map(Double.init)
        boardId = s["board_id"] as? Int
    }

    private func save(_ patch: [String: Any]) async {
        try? await Api.saveSettings(patch)
        await refreshSettings()
    }

    private func toggleStabDefault(_ st: StabBrief) async {
        let mine = myStabs.contains(st.id) ? myStabs : myStabs + [st.id]
        await save(["my_stabs": mine, "stab_id": stabId == st.id ? NSNull() : st.id])
    }

    private func toggleStabMine(_ st: StabBrief, isMine: Bool) async {
        if isMine {
            var patch: [String: Any] = ["my_stabs": myStabs.filter { $0 != st.id }]
            if stabId == st.id { patch["stab_id"] = NSNull() }
            await save(patch)
        } else {
            await save(["my_stabs": myStabs + [st.id]])
        }
    }

    private func addStab() async {
        let b = nsBrand.trimmingCharacters(in: .whitespaces)
        let m = nsModel.trimmingCharacters(in: .whitespaces)
        guard !b.isEmpty, !m.isEmpty else { return }
        do {
            let created = try await Api.stabCreate(brand: b, model: m, size: nsSize.trimmingCharacters(in: .whitespaces))
            if !stabs.contains(where: { $0.id == created.id }) { stabs.append(created) }
            if !brands.contains(created.brand) { brands = (brands + [created.brand]).sorted() }
            nsBrand = ""; nsModel = ""; nsSize = ""; stabErr = ""
            await save(["my_stabs": myStabs.contains(created.id) ? myStabs : myStabs + [created.id]])
        } catch { stabErr = Loc.t("setup.stabAddErr", lang) }
    }

    private func deleteStab(_ st: StabBrief) async {
        try? await Api.stabDelete(st.id)
        stabs = stabs.filter { $0.id != st.id }
        await refreshSettings()
    }

    private func addMast() async {
        guard let v = Int(newMast.replacingOccurrences(of: ",", with: ".").split(separator: ".").first.map(String.init) ?? ""),
              v >= 30, v <= 130 else { return }
        newMast = ""
        await save(["my_masts": myMasts + [v]])
    }

    private func removeMast(_ m: Int) async {
        var patch: [String: Any] = ["my_masts": myMasts.filter { $0 != m }]
        if mastLen == m { patch["mast_len_cm"] = NSNull() }
        await save(patch)
    }

    private func addShim() async {
        guard let v = Double(newShim.replacingOccurrences(of: ",", with: ".")), v >= -5, v <= 5 else { return }
        newShim = ""
        await save(["my_shims": myShims + [v]])
    }

    private func removeShim(_ v: Double) async {
        var patch: [String: Any] = ["my_shims": myShims.filter { $0 != v }]
        if shimDeg == v { patch["shim_deg"] = NSNull() }
        await save(patch)
    }

    private func addBoard() async {
        let n = nbName.trimmingCharacters(in: .whitespaces)
        guard !n.isEmpty else { return }
        let vol = Double(nbVol.replacingOccurrences(of: ",", with: "."))
        let len = Double(nbLen.replacingOccurrences(of: ",", with: "."))
        if let created = try? await Api.boardCreate(name: n, volumeL: vol, lengthCm: len) {
            boards.append(created)
            nbName = ""; nbVol = ""; nbLen = ""
        }
    }

    private var editBoardOffen: Binding<Bool> {
        Binding(get: { editBoard != nil }, set: { if !$0 { editBoard = nil } })
    }

    private func updateBoard() async {
        guard let b = editBoard else { return }
        let n = ebName.trimmingCharacters(in: .whitespaces)
        guard !n.isEmpty else { editBoard = nil; return }
        let vol = Double(ebVol.replacingOccurrences(of: ",", with: "."))
        let len = Double(ebLen.replacingOccurrences(of: ",", with: "."))
        if let neu = try? await Api.boardUpdate(b.id, name: n, volumeL: vol, lengthCm: len) {
            boards = boards.map { $0.id == neu.id ? neu : $0 }
        }
        editBoard = nil
    }

    private func deleteBoard(_ b: BoardBrief) async {
        try? await Api.boardDelete(b.id)
        boards = boards.filter { $0.id != b.id }
        await refreshSettings()
    }
}

/// Shim-Anzeige: 0 bleibt „0°", positive Werte mit Vorzeichen, Dezimale nur wenn nötig.
func fmtShimValue(_ v: Double) -> String {
    let txt = v == v.rounded() ? String(Int(v)) : String(v)
    return (v > 0 ? "+" + txt : txt) + "°"
}

func fmtNum(_ v: Double) -> String {
    v == v.rounded() ? String(Int(v)) : String(v)
}


// Ausruestung je Sportart (19.10.2026, wie web/src/components/EquipmentJeSport.tsx): je Sportart ein
// eigener Standard fuer Foil, Board, Stab und Mast. „—" = kein eigener Wert, es gilt der allgemeine
// Standard (Stern). Der Server setzt ihn beim Anlegen und beim Umstellen der Sportart ein, aber nur
// fuer Felder, die niemand von Hand gewaehlt hat (server/app/equipment_sport.py).
struct EquipmentJeSportSection: View {
    let stabs: [StabBrief]
    let boards: [BoardBrief]
    let myStabs: [Int]
    let myMasts: [Int]
    let lang: String

    @State private var je: [String: [String: Int]] = [:]
    /// Wing, Kite & mehr je Sportart (`equipment_je_sport[sp].ausruestung`, Liste von IDs, 28.11.2026, web EquipmentJeSport).
    /// Getrennt von den Zahl-Feldern gehalten und beim Speichern wieder zusammengefuehrt — vorher fiel die Liste beim
    /// Speichern aus der App still weg.
    @State private var ausrJe: [String: [Int]] = [:]
    @State private var ausr: [AusruestungEintrag] = []
    @State private var myFoils: [Int] = []
    @State private var foilNamen: [Int: String] = [:]
    private static let felder: [String] = ["foil_id", "board_id", "stab_id", "mast_len_cm"]
    // Alle Sportarten (Server-Liste, SportClass.swift `Sportarten`); bei Sportarten ohne Foil (`foil: false`) nur das Board
    // (App-Port Phase 7, 04.11.2026, wie web EquipmentJeSport) — vorher fehlten sie hier ganz.
    private static var sportarten: [String] { Sportarten.ids().filter { $0 != "other" } }

    private func felderFuer(_ sp: String) -> [String] { Sportarten.foil(sp) ? Self.felder : ["board_id"] }

    var body: some View {
        Section {
            ForEach(je.keys.sorted(), id: \.self) { sp in
                sportBlock(sp)
            }
            neuMenu
        } header: {
            Text(Loc.t("setup.perSportTitle", lang))
        } footer: {
            Text(Loc.t("setup.perSportHint", lang))
        }
        .task { await laden() }
    }

    @ViewBuilder private func sportBlock(_ sp: String) -> some View {
        HStack {
            Text(Loc.t("cls.sport.\(sp)", lang)).font(.subheadline.weight(.semibold))
            Spacer()
            Button(role: .destructive) { var n = je; n[sp] = nil; ausrJe[sp] = nil; Task { await speichern(n) } } label: {
                Image(systemName: "xmark.circle")
            }
            .buttonStyle(.borderless)
        }
        ForEach(felderFuer(sp), id: \.self) { f in
            Picker(titel(f), selection: bindung(sp, f)) {
                Text("— " + Loc.t("setup.perSportGeneral", lang)).tag(Int?.none)
                ForEach(optionen(f), id: \.0) { o in Text(o.1).tag(Int?.some(o.0)) }
            }
        }
        ausrBlock(sp)
    }

    // MARK: Wing, Kite & mehr je Sportart

    /// Nur Eintraege der Typen, die die Sportart anbietet, plus schon gewaehlte (nichts verschwindet still) — wie web
    /// AusruestungChips. Je Eintrag eine Zeile mit Haken (iOS-Mehrfachauswahl statt Chips).
    private func ausrZeigen(_ sp: String) -> [AusruestungEintrag] {
        let typen: [String] = Sportarten.ausruestung(sp)
        let gewaehlt: [Int] = ausrJe[sp] ?? []
        return ausruestungSortiert(ausr.filter { typen.contains($0.typ) || gewaehlt.contains($0.id) })
    }

    private func ausrUeberschrift() -> String {
        Loc.t("ausr.titel", lang) + " — " + Loc.t("ausr.jeSportHint", lang)
    }

    @ViewBuilder private func ausrBlock(_ sp: String) -> some View {
        let zeigen: [AusruestungEintrag] = ausrZeigen(sp)
        if !zeigen.isEmpty {
            Text(ausrUeberschrift()).font(.caption).foregroundStyle(.secondary)
            ForEach(zeigen) { a in ausrZeile(sp, a) }
        }
    }

    private func ausrZeile(_ sp: String, _ a: AusruestungEintrag) -> some View {
        let an: Bool = (ausrJe[sp] ?? []).contains(a.id)
        return Button { ausrUmschalten(sp, a.id) } label: {
            HStack {
                Text(ausruestungLabel(a)).foregroundStyle(Color.primary)
                Spacer(minLength: 4)
                if an { Image(systemName: "checkmark").foregroundStyle(Color.accentColor) }
            }
        }
        .accessibilityAddTraits(an ? .isSelected : [])
    }

    private func ausrUmschalten(_ sp: String, _ id: Int) {
        var l: [Int] = ausrJe[sp] ?? []
        if l.contains(id) { l.removeAll { $0 == id } } else { l.append(id) }
        var n = ausrJe
        n[sp] = l.isEmpty ? nil : l
        ausrJe = n
        if je[sp] == nil { je[sp] = [:] }
        Task { await speichern(je) }
    }

    private var neuMenu: some View {
        let frei: [String] = sortiereSports(Self.sportarten.filter { je[$0] == nil }, lang: lang)
        return Menu(Loc.t("setup.perSportAdd", lang) + " …") {
            ForEach(frei, id: \.self) { sp in
                Button(Loc.t("cls.sport.\(sp)", lang)) { je[sp] = [:] }
            }
        }
    }

    private func titel(_ f: String) -> String {
        switch f {
        case "foil_id": return Loc.t("setup.colFoil", lang)
        case "board_id": return Loc.t("setup.colBoard", lang)
        case "stab_id": return Loc.t("setup.colStab", lang)
        default: return Loc.t("setup.colMast", lang)
        }
    }

    private func optionen(_ f: String) -> [(Int, String)] {
        switch f {
        case "foil_id": return myFoils.map { ($0, foilNamen[$0] ?? "#\($0)") }
        case "board_id": return boards.map { ($0.id, $0.name) }
        case "stab_id":
            return myStabs.map { id in
                let st: StabBrief? = stabs.first { $0.id == id }
                return (id, st.map { "\($0.brand) \($0.model) \($0.size)" } ?? "#\(id)")
            }
        default: return myMasts.map { ($0, "\($0) cm") }
        }
    }

    private func bindung(_ sp: String, _ f: String) -> Binding<Int?> {
        Binding(get: { je[sp]?[f] }, set: { neu in
            var n = je
            var e: [String: Int] = n[sp] ?? [:]
            e[f] = neu
            n[sp] = e
            Task { await speichern(n) }
        })
    }

    private func laden() async {
        guard let s = try? await Api.settings() else { return }
        uebernehmen(s)
        if let d = try? await Api.ausruestung() { ausr = d.eintraege }
        if let fs = try? await Api.foils() {
            var m: [Int: String] = [:]
            for f in fs { m[f.id] = "\(f.brand) \(f.model) \(f.size)" }
            foilNamen = m
        }
    }

    private func uebernehmen(_ s: [String: Any]) {
        var out: [String: [String: Int]] = [:]
        var listen: [String: [Int]] = [:]
        if let roh = s["equipment_je_sport"] as? [String: Any] {
            for (sp, v) in roh {
                guard let d = v as? [String: Any] else { continue }
                var e: [String: Int] = [:]
                for (k, x) in d { if let i = x as? Int { e[k] = i } }
                out[sp] = e
                if let l = d["ausruestung"] as? [Any] {
                    let ids: [Int] = l.compactMap { $0 as? Int }
                    if !ids.isEmpty { listen[sp] = ids }
                }
            }
        }
        je = out
        ausrJe = listen
        myFoils = (s["my_foils"] as? [Int]) ?? []
    }

    private func speichern(_ n: [String: [String: Int]]) async {
        je = n
        // Zahl-Felder und die Ausruestungs-Liste wieder in EIN Objekt je Sportart (server equipment_sport.bereinigen).
        var voll: [String: [String: Any]] = [:]
        for (sp, e) in n {
            var x: [String: Any] = [:]
            for (k, v) in e { x[k] = v }
            if let l = ausrJe[sp], !l.isEmpty { x["ausruestung"] = l }
            voll[sp] = x
        }
        try? await Api.saveSettings(["equipment_je_sport": voll])
        if let s = try? await Api.settings() { uebernehmen(s) }
    }
}
