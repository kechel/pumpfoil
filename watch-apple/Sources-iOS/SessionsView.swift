import SwiftUI
import UniformTypeIdentifiers

// friends (Jan, 15.10.2026): meine + die meiner Freunde in EINER Liste (wie die PWA).
private enum SessionScope { case mine, spot, all, friends, team }

// Sessions-Liste mit Scope-Umschalter (Meine / Homespot / Alle) + Spot-Suche.
struct SessionsView: View {
    @EnvironmentObject var sync: SyncManager
    @AppStorage("appLang") private var lang = "de"
    @State private var own: [SessionSummary] = []
    @State private var confirmDeleteAll = false
    @State private var feed: [CommunityItem] = []
    @State private var groups: [CommunityGroup] = []   // Community/Spot: Tages-Gruppen
    @State private var scope: SessionScope = .mine
    @State private var homespot = ""
    @State private var spot = ""          // aktiver Spot (für .spot)
    // Reiter „Team" (web Sessions.tsx, 02.11.2026): nur mit eigenen (aktiven) Teams; „alle" oder Team-ID (web TeamWahl).
    @State private var meineTeams: [TeamKurz] = []
    @State private var teamWahl = "alle"
    @State private var spotIds: [String: Int] = [:]   // Name -> spot_id (Spot-Beschreibungen)
    // Lage je Spot und Zustand der Panels „Heatmap & Routen" (ausserhalb der Listenzeile)
    @State private var spotOrte: [String: (Double, Double)] = [:]
    @State private var heatZustaende = SpotPanelSpeicher()
    @State private var spotLabels: [String: String] = [:]   // Name -> Gewaesser bzw. Steg/Ortslage
    @State private var loading = false
    // Zaehler je Abruf, s. `load()` — eine spaete Antwort eines alten Abrufs wird verworfen.
    @State private var ladeGeneration = 0
    // Seitenweise wie die PWA (Sessions.tsx PAGE = 20, 06.11.2026): vorher holte „Meine" die GANZE Liste (Jan: 329 Sessions,
    // 1,4 MB) und „Alle" nur die ersten 20 Gruppen, ohne je mehr zu laden. Neu laden holt so viele, wie schon da sind.
    private let seite = 20
    @State private var hatMehr = true
    @State private var mehrLaedt = false
    @State private var error: String?
    @State private var suggestions: [MergeSuggestion] = []
    @State private var incoming: [Transfer] = []
    // accel|alle-Umschalter wie die PWA (useAccelDefault): seit 31.08. startet die Liste IMMER
    // mit „alle", auch wenn der Nutzer selbst Accel-Läufe hat (s. AccelDefault.swift).
    // Startwert deshalb direkt `false` — stand hier hart auf `true`, was beim ersten Aufbau kurz
    // „nur präzise" gezeigt und einmal umsonst geladen hätte.
    @State private var accelOnly = false
    // „POB" (phone on board, wie PWA + Android): nur Aufnahmen mit dem Handy am Brett. Schliesst
    // „nur Accel" aus — Brett-Sessions sollen alle erscheinen.
    @State private var brett = false
    @State private var accelTouched = false        // Nutzer hat selbst umgeschaltet -> Automatik aus
    @State private var accelAutoSpot: String?      // Spot, für den schon nachgefragt wurde (1×)
    // pump | other (nur eigene). `startFilter` erlaubt der Startseite, direkt in die
    // Aussortiert-Ansicht zu springen (Hinweis "eine Aufnahme wurde nicht gezaehlt").
    var startFilter: String = "pump"
    @State private var filter = "pump"         // pump | other (nur eigene)
    @State private var month = ""              // "YYYY-MM" | "" (nur eigene)
    @State private var months: [MonthCount] = []
    // Sportart-Filter (Nutzerwunsch 27.09.2026: „filter sessions … for Wakethief", PWA eb1286b5).
    // Default „all", anders als auf der Community-Seite (dort Pumpfoil) — die Liste ist die
    // Uebersicht (Jan). Bleibt beim Wechsel Meine/Homespot/Alle/Spot stehen.
    @State private var sport = "all"
    /// Foil-Filter (Filter-Knopf, Web 18.11.2026) — Meine/Freunde/Team/Alle, bleibt beim Reiterwechsel stehen.
    @State private var foilFilter: Int?
    /// Sortierung (Filter-Knopf, nur Meine, web 18a2299b1): neu | alt | lauf_m | lauf_s | foil_m | foil_s | tempo.
    /// Ein Abruf ersetzt die Liste ganz — neue Sessions werden nie oben eingeschoben, die Reihenfolge stimmt also auch sortiert.
    @State private var sortWahl = "neu"
    @State private var sports: [CommunitySport] = []
    // Sportarten des gewaehlten Spots fuer die Filter-Knoepfe (28.10.2026) und daraus die Sportart von
    // Rekorden und Heatmap (= der Filter, „Alle" zaehlt seit web 1eec9e07 alle Sportarten zusammen).
    @State private var spotSports: [String] = []
    private var rekordSport: String? { rekordSportFuer(sport, spotSports) }
    @State private var weather: SpotWeather?
    // Datei-Import (FIT/TCX/GPX, auch ZIP) — in der PWA sitzt der Knopf seit dem 07.09.2026 in
    // „Meine Sessions" unter den Filtern. In den Apps fehlte der Import ganz (s. ImportFileButton
    // auf Android und `Api.uploadFit`).
    @State private var zeigeWaehler = false
    @State private var importLaeuft = false
    @State private var importFortschritt = ""
    @State private var importMeldung: String?
    @State private var importierteId: Int?
    @State private var oeffneImport = false
    @StateObject private var ersetzenFrage = ErsetzenFrage()

    // Der Body war EIN Ausdruck (List mit 7 Kindern + 15 Modifier mit Closures) und stand mit
    // >500 ms im Build-Log. Listeninhalt, Toolbar und Startladen sind jetzt eigene typisierte Teile.
    var body: some View {
        NavigationStack {
            List { listContent }
                .listStyle(.plain)   // .insetGrouped hatte großen Top-Inset -> zu viel Padding oben
                .navigationTitle(title)
                .brandToolbar(title, feedbackUrl: "/sessions")
                .toolbar {
                    // Spot-Chat, wenn ein Spot gefiltert ist (scope "spot:<name>", wie PWA/SpotSessions).
                    if scope == .spot, !spot.isEmpty { spotChatItem }
                    ToolbarItem(placement: .topBarTrailing) { SyncButton() }
                }
                .overlay { if loading && isEmpty { ProgressView() } }
                .refreshable { await reloadIncoming(); await load() }
                .task { await initialLoad() }
                // Bei jedem Betreten neu laden (neue Sessions sofort sichtbar, wie PWA) — leert
                // die Liste nicht, aktualisiert nur im Hintergrund.
                .onAppear { Task { await load() } }
                // Filterwechsel: die ALTE Liste sofort weg (PWA 8f9cc725), nicht erst mit der neuen.
                .onChange(of: scope) { _ in listeLeeren(); Task { await load() } }
                .onChange(of: teamWahl) { _ in listeLeeren(); Task { await load() } }
                // Eigene Teams fuer den Reiter „Team" (nur aktive, wie web useMeineTeams).
                .task { meineTeams = ((try? await Api.teamsMine()) ?? []).filter { $0.status == "aktiv" } }
                // Spot gewechselt/verlassen: eine vorherige Automatik („Spot ohne Accel-Sessions")
                // verwerfen -> es gilt wieder der Default aus der eigenen Uhr. Nichts wird gemerkt.
                .onChange(of: spot) { _ in resetAccelAuto(); listeLeeren(); Task { await loadWeather(); await load() } }
                .onChange(of: accelOnly) { _ in listeLeeren(); Task { await load() } }
                .onChange(of: brett) { _ in listeLeeren(); Task { await load() } }
                .onChange(of: filter) { _ in listeLeeren(); Task { await loadMonths(); await load() } }
                .onChange(of: month) { _ in listeLeeren(); Task { await load() } }
                .onChange(of: sport) { _ in listeLeeren(); Task { await loadMonths(); await load() } }
                .onChange(of: foilFilter) { _ in listeLeeren(); Task { await load() } }
                .onChange(of: sortWahl) { _ in listeLeeren(); Task { await load() } }
                .onChange(of: sync.tick) { _ in Task { await load() } }
                .task { await loadMonths() }
                // Laeuft eine eigene Aufnahme noch (status recording/live), die Liste alle 4 s
                // nachladen — wie die PWA und wie die Detailansicht (pollWhileLive) es tun.
                // Ohne das aenderte sich in der Liste nichts, waehrend eine Session hochlaedt;
                // seit die Garmin schon IN DER PAUSE sendet, ist genau das der Moment, in dem
                // man aufs Handy schaut (Befund 11.09.2026). Endet, sobald keine
                // Zwischen-Session mehr in der Liste steht.
                .task(id: laeuftNoch) { await pollWhileLive() }
                // Sportarten des gewaehlten Spots fuer die Filter-Knoepfe (28.10.2026).
                .task(id: scope == .spot ? spot : "") {
                    spotSports = []
                    guard scope == .spot, !spot.isEmpty else { return }
                    spotSports = ((try? await Api.communitySports(spot: spot)) ?? []).map { $0.sport }
                }
                // Dateiauswahl: `.data` statt einer engeren Liste — .fit hat auf iOS keinen
                // eigenen Typ, eine Filterung wuerde genau die Dateien ausgrauen, die gemeint
                // sind. Geprueft wird serverseitig. Das deckt auch gepackte Dateien ab
                // (`.gpx.gz`/`.tcx.gz`/`.fit.gz`, seit 30.09.2026): der Server erkennt sie am
                // Gzip-Kopf und entpackt selbst (8550b18c) — hier ist dafuer nichts zu tun.
                .fileImporter(isPresented: $zeigeWaehler, allowedContentTypes: [.data],
                              allowsMultipleSelection: true) { ergebnis in
                    if case .success(let urls) = ergebnis { importiere(urls) }
                }
                .alert(Loc.t("import.title", lang), isPresented: importMeldungBinding) {
                    Button(Loc.t("common.close", lang)) {
                        importMeldung = nil
                        if importierteId != nil { oeffneImport = true }
                    }
                } message: {
                    Text(importMeldung ?? "")
                }
                .navigationDestination(isPresented: $oeffneImport) { importZiel }
                .ersetzenFrageAlert(ersetzenFrage, lang: lang)
        }
    }

    @ViewBuilder private var listContent: some View {
        uploadCardSection
        if scope == .mine { transfersAndSuggestions }
        filterSection
        aussortiertErklaerung
        spotRecordsSection
        spotHeatmapSection
        spotWeatherSection
        spotNotesSection
        if let error { Text(error).foregroundStyle(.secondary) }
        sessionRows
        emptyHint
    }

    // Live-Upload-Karte ganz oben (Parität zur PWA); NICHT in Community.
    private var uploadCardSection: some View {
        Section {
            UploadProgressCard()
                .listRowInsets(EdgeInsets(top: 4, leading: 12, bottom: 4, trailing: 12))
                .listRowSeparator(.hidden)
                .listRowBackground(Color.clear)
        }
    }

    // Rekorde dieses Spots ganz oben — Reihenfolge wie in der PWA: Rekorde, Wetter,
    // Beschreibungen, dann die Sessions (Jan, 07.09.: „die 3 muessen nach oben wie in der pwa").
    @ViewBuilder private var spotRecordsSection: some View {
        if scope == .spot, !spot.isEmpty {
            // Anfahrt (web f58a83fc): nur mit bekannter Lage des Spots.
            if let ort = spotOrte[spot] { SpotAnfahrtMenu(lat: ort.0, lon: ort.1, lang: lang) }
            // Rekorde folgen dem Sportarten-Filter; bei „alle" ein Kasten je Sportart (PWA a9725cb9).
            if let rs = rekordSport {
                SpotRecordsView(spot: spot, lang: lang, accelOnly: accelOnly, sport: rs, sports: [rs])
            }
        }
    }

    // Heatmap & Routen zwischen Rekorden und Wetter (wie die PWA)
    @ViewBuilder private var spotHeatmapSection: some View {
        if scope == .spot, let sid = spotIds[spot], let ort = spotOrte[spot] {
            Section { SpotHeatmapPanel(z: heatZustaende.zustand(sid), lat: ort.0, lon: ort.1,
                                              sport: sport != "all" ? sport : (rekordSport ?? "all"), lang: lang) }
        }
    }

    @ViewBuilder private var spotWeatherSection: some View {
        if scope == .spot, let sw = weather {
            Section { HomeWeatherCard(sw: sw, lang: lang, titelKey: "spot.weatherTitle") }
        }
    }

    // Spot-Beschreibungen wie im Web zwischen Wetter und Session-Liste. Nur bei einem echten Spot
    // (numerische id) — Namens-Gruppen aus dem Altbestand haben keine Spot-Zeile.
    @ViewBuilder private var spotNotesSection: some View {
        // ACHTUNG: `spot` ist der NAME (die Auswahl arbeitet namensbasiert), die Beschreibungen
        // haengen an der spot_id — deshalb ueber die Karte aufloesen. Ohne Spot-Zeile (Altbestand
        // mit place_name allein) gibt es nichts anzuzeigen.
        if scope == .spot, let sid = spotIds[spot] {
            SpotNotesView(spotId: sid, lang: lang)
        }
    }

    @ViewBuilder private var emptyHint: some View {
        if isEmpty && !loading && error == nil {
            if startHilfeZeigen { StartHilfe(lang: lang) { await load() } }
            else { Text(emptyText).foregroundStyle(.secondary) }
        }
    }

    /// Nur ohne jeden Filter ist „leer" der Erstnutzer-Fall (web Sessions.tsx, 17.08.: ein leerer FILTER ist kein leeres Konto).
    private var startHilfeZeigen: Bool {
        scope == .mine && filter == "pump" && month.isEmpty && sport == "all" && foilFilter == nil && !accelOnly && !brett
    }

    // Ternaer aus dem ViewBuilder heraus in einen typisierten String.
    private var emptyText: String {
        if scope == .mine && !month.isEmpty { return Loc.t("sessions.noneMonth", lang) }
        return Loc.t("sessions.empty", lang)
    }

    /// Spot fuer die Heute-Zeile: als ID, wenn bekannt — nur dann liefert der Server
    /// `pumping_here`. Sonst der Name (Altbestand ohne Spot-Zeile), die Zahl stimmt sowieso.
    private var heuteSpot: String? {
        guard scope == .spot, !spot.isEmpty else { return nil }
        if let id = spotIds[spot] { return String(id) }
        return spot
    }

    private var spotChatItem: some ToolbarContent {
        ToolbarItem(placement: .topBarTrailing) {
            NavigationLink { ChatRoomView(scope: "spot:\(spot)", title: spot) } label: {
                Image(systemName: "bubble.left.and.bubble.right")
            }
        }
    }

    // Erstes Laden als Methode statt als .task-Closure im Body (Ablauflogik im ViewBuilder).
    private func initialLoad() async {
        // Startfilter von aussen (Startseiten-Hinweis "aussortiert") — nur beim ersten Aufbau.
        if startFilter != "pump", filter == "pump" { filter = startFilter }
        if homespot.isEmpty {
            // `homespot_effective`: bei leerem Profilwert leitet der Server ihn aus der letzten
            // Session ab (s. settings.py). Ohne das fehlte der Knopf „📍Spot" zwischen „Meine"
            // und „Alle" bei 97 % der Konten — gesehen hat ihn also fast niemand.
            let s = try? await Api.settings()
            homespot = (s?["homespot_effective"] as? String)
                ?? (s?["homespot"] as? String) ?? ""
        }
        suggestions = (try? await Api.mergeSuggestions()) ?? []
        sports = (try? await Api.communitySports()) ?? []
        // Einmal die Karte holen, nur fuer die Zuordnung Name -> spot_id (ein Aufruf; ein
        // eigener Endpunkt fuer denselben Zusammenhang waere Ballast).
        if let karte = try? await Api.spotMap(accelOnly: false) {
            spotIds = Dictionary(karte.compactMap { m in m.spot_id.map { (m.spot, $0) } },
                                 uniquingKeysWith: { a, _ in a })
            spotOrte = Dictionary(karte.filter { $0.lat != 0 || $0.lon != 0 }.map { ($0.spot, ($0.lat, $0.lon)) },
                                  uniquingKeysWith: { a, _ in a })
            spotLabels = Dictionary(karte.compactMap { m -> (String, String)? in
                guard let w = m.water, !w.isEmpty,
                      w.lowercased() != m.spot.lowercased() else { return nil }
                return (m.spot, w)
            }, uniquingKeysWith: { a, _ in a })
        }
        await applyAccelDefault()
        await reloadIncoming()
        await load()
    }

    // In typisierte Teil-Views zerlegt, damit der Swift-Type-Checker den body nicht als einen
    // Riesen-Ausdruck lösen muss (Archive-Hänger) — [[ios-swift-typecheck-hang]].
    @ViewBuilder private var transfersAndSuggestions: some View {
        ForEach(incoming) { tr in
            IncomingTransferRow(tr: tr, lang: lang) { await reloadIncoming() }
                .listRowBackground(Color.accentColor.opacity(0.12))
        }
        ForEach(suggestions) { sug in
            NavigationLink { CompareView(preselect: sug.ids.map { CompareRef(sessionId: $0, runIdx: nil) }) } label: {
                VStack(alignment: .leading, spacing: 2) {
                    Text(Loc.t("merge.suggestTitle", lang)).font(.subheadline).bold()
                    Text([sug.place, sug.date, "\(sug.count)×"].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            .listRowBackground(Color.accentColor.opacity(0.12))
        }
    }

    // Aussortiert-Ansicht: WARUM eine Aufnahme hier liegt und was man tun kann. Stand bisher nur
    // in der PWA — dort ausdruecklich, weil ein Nutzer erst durch Nachfragen erfuhr, wo seine
    // Session steckt und dass er sie selbst einordnen darf.
    @ViewBuilder private var aussortiertErklaerung: some View {
        if scope == .mine, filter == "other" {
            Section {
                VStack(alignment: .leading, spacing: 6) {
                    Text(Loc.t("sessions.otherWhy", lang)).font(.subheadline)
                    Text(Loc.t("sessions.otherAssign", lang)).font(.subheadline)
                    Text(Loc.t("sessions.otherDefault", lang)).font(.subheadline)
                }
            }
        }
    }

    @ViewBuilder private var filterSection: some View {
        Section {
            // Alle Filter in EINER List-Row (VStack) — sonst erzeugt jede Zeile den großen
            // Default-Zeilenabstand der List zwischen sich.
            VStack(alignment: .leading, spacing: 8) {
                // „N neue Sessions heute" ganz oben, direkt unter dem Titel (PWA 9131874f: neben die
                // Ueberschrift). Auf dem iPhone ist neben dem grossen Titel kein Platz.
                if scope != .team {
                    HeuteNeu(mine: scope == .mine, spot: heuteSpot,
                             accelOnly: accelOnly && !brett, sport: sport, board: brett,
                             freunde: scope == .friends, lang: lang)
                }
                // Meine | Freunde | Alle als Reiter wie ueberall (App-Port Phase 9, 04.11.2026, wie das Web). In der
                // Spot-Ansicht keine — dort waere keiner aktiv.
                if scope != .spot { scopeChips }
                if scope == .team { teamWahlZeile }
                HStack {
                    // Kurz „accel" und „POB" in allen Sprachen (Jan, 13.10.2026): passt so auch auf
                    // schmalen Displays in eine Zeile.
                    chip("accel", accelOnly && !brett) { brett = false; chooseAccel(true) }
                    chip(Loc.t("side.all", lang), !accelOnly && !brett) { brett = false; chooseAccel(false) }
                    chip("POB", brett) { brett = true }
                    Spacer(minLength: 4)
                    // Kein Spot-Menue mehr (Jan, 28.10.2026, wie PWA/Android): Spots ueber die Spot-Karte mit
                    // Suche, den Homespot-Chip oder den Spot-Link einer Session. An seiner Stelle Sportart
                    // und Kacheln/Zeilen — eine Zeile weniger (Jan, 28.10.2026).
                    sportUndAnsicht
                }
                // Spot-Ansicht: Sportart-Knoepfe als Filter der Seite, in der Kopf-Sektion (Jan, 28.10.2026).
                if scope == .spot {
                    SpotSportKnoepfe(spotSports: spotSports, sport: sport, lang: lang) { neu in month = ""; sport = neu }
                }
                if scope == .mine { monthFilterRow }
            }
            .listRowInsets(EdgeInsets(top: 8, leading: 16, bottom: 8, trailing: 16))
        }
    }

    /// Sportart-Filter (Monat faellt beim Wechsel weg, wie die PWA) und rechts der Umschalter Kacheln /
    /// eine Zeile je Session (PWA 9160c6a2) — rechts in der Zeile von accel/all/POB. Das Sportart-Menue
    /// ist hier schmaler (110 pt), damit alles in eine Zeile passt. In der Spot-Ansicht kein Menue: dort
    /// filtern die Knoepfe im Rekord-Kasten (Jan, 28.10.2026).
    @ViewBuilder private var sportUndAnsicht: some View {
        if scope != .spot, SportFilterMenu.zeigen(sport: sport, sports: sports) {
            SportFilterMenu(sport: sport, sports: sports, lang: lang, maxBreite: 110) { neu in month = ""; sport = neu }
        }
        if scope == .mine {
            SessionFilterKnopf(foil: $foilFilter, lang: lang, sort: $sortWahl)
        } else if scope != .spot {
            SessionFilterKnopf(foil: $foilFilter, lang: lang)
        }
        ListenAnsichtUmschalter(lang: lang)
    }

    @ViewBuilder private var monthFilterRow: some View {
        HStack(spacing: 8) {
            chip(Loc.t("sessions.filterValid", lang), filter == "pump") { filter = "pump"; month = "" }
            chip(Loc.t("sessions.filterOther", lang), filter == "other") { filter = "other"; month = "" }
            Menu {
                Button(Loc.t("sessions.allMonths", lang)) { month = "" }
                ForEach(months) { mc in
                    Button("\(monthLabel(mc.month)) (\(mc.count))") { month = mc.month }
                }
            } label: {
                HStack(spacing: 4) {
                    Text(monthMenuLabel).font(.subheadline)
                    Image(systemName: "chevron.down").font(.caption2)
                }
            }
            // Alle Aussortierten löschen — Server erzwingt owner+other; hier nur Komfort + Confirm.
            if filter == "other" && !own.isEmpty {
                Spacer()
                Button(Loc.t("sessions.deleteAllOther", lang), role: .destructive) { confirmDeleteAll = true }
                    .font(.caption)
            }
        }
        .alert(Loc.t("sessions.deleteAllOther", lang), isPresented: $confirmDeleteAll) {
            Button(Loc.t("common.delete", lang), role: .destructive) { deleteAllOther() }
            Button(Loc.t("common.cancel", lang), role: .cancel) {}
        } message: {
            Text(Loc.t("sessions.deleteAllOtherConfirm", lang))
        }
    }

    private var importMeldungBinding: Binding<Bool> {
        Binding(get: { importMeldung != nil }, set: { if !$0 { importMeldung = nil } })
    }

    @ViewBuilder private var importZiel: some View {
        if let id = importierteId { SessionDetailView(id: id) } else { EmptyView() }
    }

    /// Dateien hochladen und danach dasselbe sagen wie die PWA. Uebersprungen ist KEIN Fehler:
    /// der Garmin-Gesamtexport enthaelt Aktivitaeten und Tagesaufzeichnungen gemischt (am
    /// Dateinamen nicht unterscheidbar) — wer den Ordner hochlaedt, soll „12 importiert,
    /// 87 uebersprungen" lesen und nicht „87 fehlgeschlagen".
    private func importiere(_ urls: [URL]) {
        guard !urls.isEmpty else { return }
        importLaeuft = true
        // Auf dem Main-Actor: Fortschritt und Ergebnis setzen @State.
        Task { @MainActor in
            let (text, letzte) = await dateienImportieren(urls, lang: lang, fortschritt: { importFortschritt = $0 },
                                                          frage: { await ersetzenFrage.fragen($0) })
            importFortschritt = ""
            importLaeuft = false
            importierteId = letzte
            await load()
            if let text {
                importMeldung = text
            } else if letzte != nil {
                oeffneImport = true
            }
        }
    }

    private var monthMenuLabel: String {
        month.isEmpty ? Loc.t("sessions.allMonths", lang) : monthLabel(month)
    }

    private func deleteAllOther() {
        Task {
            _ = try? await Api.deleteAllOtherSessions()
            await load()
        }
    }

    @ViewBuilder private var sessionRows: some View {
        if scope == .mine {
            ForEach(own) { s in
                NavigationLink { SessionDetailView(id: s.id, dataVersion: s.data_version) } label: { SessionRow(session: s) }
            }
            if !own.isEmpty && hatMehr { mehrZeile(own.count) }
            if !own.isEmpty && !hatMehr {
                Text(Loc.t("sessions.listEnd", lang)).font(.caption2).foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .center)
            }
        } else {
            ForEach(groups) { g in
                if g.count <= 1, let c = g.sessions.first {
                    NavigationLink { SessionDetailView(id: c.id) } label: { CommunityRow(item: c) }
                } else {
                    GroupCardView(group: g)
                }
            }
            if !groups.isEmpty && hatMehr { mehrZeile(groups.count) }
        }
    }

    /// Listenende: erscheint es (List baut Zeilen erst beim Sichtbarwerden), kommt die naechste Seite. `.task(id:)` statt
    /// `.onAppear`: bleibt das Ende nach dem Nachladen im Bild (kurze Seite), geht es mit der neuen Anzahl gleich weiter.
    private func mehrZeile(_ anzahl: Int) -> some View {
        ProgressView().frame(maxWidth: .infinity)
            .task(id: anzahl) { await mehr() }
    }

    /// Naechste Seite anhaengen; Doppelte (eine neue Session verschiebt die Seiten) fallen raus.
    private func mehr() async {
        guard hatMehr, !mehrLaedt, !loading else { return }
        let meine: Int = ladeGeneration
        mehrLaedt = true; defer { mehrLaedt = false }
        do {
            if scope == .mine {
                let r = try await Api.sessions(month: month.isEmpty ? nil : month, filter: filter, accelOnly: accelOnly && !brett,
                                               sport: sport, board: brett, limit: seite, offset: own.count, foilId: foilFilter,
                                               sort: sortWahl)
                guard meine == ladeGeneration else { return }
                let da = Set(own.map { $0.id })
                own += r.filter { !da.contains($0.id) }; hatMehr = r.count >= seite
            } else {
                let r = try await Api.communitySessionsGrouped(spot: scope == .spot ? spot : nil, limit: seite, offset: groups.count,
                                                               accelOnly: accelOnly && !brett, sport: sport, board: brett,
                                                               freunde: scope == .friends, team: scope == .team ? teamWahl : nil,
                                                               foilId: scope == .spot ? nil : foilFilter)
                guard meine == ladeGeneration else { return }
                let da = Set(groups.map { $0.id })
                groups += r.filter { !da.contains($0.id) }; hatMehr = r.count >= seite
            }
        } catch { /* naechster Versuch beim naechsten Erscheinen des Listenendes */ }
    }

    private func listeLeeren() { own = []; groups = [] }

    private func reloadIncoming() async { incoming = (try? await Api.transfersIncoming()) ?? [] }
    private func loadMonths() async { months = (try? await Api.sessionMonths(filter: filter, sport: sport)) ?? [] }
    private func loadWeather() async {
        weather = spot.isEmpty ? nil : (try? await Api.spotWeather(spot))
    }
    private func monthLabel(_ m: String) -> String {
        let f = DateFormatter(); f.dateFormat = "yyyy-MM"
        guard let d = f.date(from: m) else { return m }
        let out = DateFormatter(); out.locale = teamLocale(lang); out.dateFormat = "LLLL yyyy"
        return out.string(from: d).capitalized
    }

    private var title: String {
        switch scope {
        case .mine: return "\(Loc.t("nav.sessions", lang)) · \(Loc.t("sessions.mine", lang))"
        case .all: return "\(Loc.t("nav.sessions", lang)) · \(Loc.t("sessions.all", lang))"
        case .friends: return "\(Loc.t("nav.sessions", lang)) · \(Loc.t("friends.title", lang))"
        case .team: return "\(Loc.t("nav.sessions", lang)) · \(Loc.t("tab.team", lang))"
        // Zusatz mit in den Titel (wie im Web): „Berlin 3" allein sagt nicht, welcher der
        // drei Berliner Spots gemeint ist.
        case .spot:
            let zusatz = spotLabels[spot].map { " · \($0)" } ?? ""
            return "\(Loc.t("nav.sessions", lang)) · 📍\(spot)\(zusatz)"
        }
    }

    private var isEmpty: Bool { scope == .mine ? own.isEmpty : groups.isEmpty }

    // Der Homespot-Knopf ist seit dem App-Port ein Reiter auf Home (Home › Spots, docs/UX-IA.md), wie im Web.
    // „Team" zwischen Freunde und Alle, nur mit eigenen Teams (web Sessions.tsx).
    private var scopeReiter: [ReiterDef] {
        var r: [ReiterDef] = [ReiterDef(id: "mine", label: Loc.t("sessions.mine", lang)),
                              ReiterDef(id: "friends", label: Loc.t("friends.title", lang))]
        if !meineTeams.isEmpty { r.append(ReiterDef(id: "team", label: Loc.t("tab.team", lang))) }
        r.append(ReiterDef(id: "all", label: Loc.t("sessions.all", lang)))
        return r
    }

    private var scopeBindung: Binding<String> {
        Binding(get: { scopeId },
                set: { neu in
                    spot = ""
                    switch neu {
                    case "friends": scope = .friends
                    case "team": scope = .team
                    case "all": scope = .all
                    default: scope = .mine
                    }
                })
    }

    private var scopeId: String {
        switch scope {
        case .friends: return "friends"
        case .team: return "team"
        case .all: return "all"
        default: return "mine"
        }
    }

    /// Team-Auswahl (web TeamWahl): ab zwei Teams „Alle meine Teams" + je Team ein Knopf; darunter der Hinweis auf
    /// die 30 Tage.
    @ViewBuilder private var teamWahlZeile: some View {
        if meineTeams.count > 1 {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 6) {
                    teamKnopf("alle", Loc.t("team.alleMeine", lang), nil)
                    ForEach(meineTeams) { tm in teamKnopf(String(tm.id), tm.name, tm) }
                }
            }
        }
        Text(Loc.t("team.feed30", lang)).font(.caption).foregroundStyle(.secondary)
    }

    private func teamKnopf(_ id: String, _ text: String, _ tm: TeamKurz?) -> some View {
        let an: Bool = teamWahl == id
        return Button { teamWahl = id } label: {
            HStack(spacing: 5) {
                if let t = tm { TeamWappen(name: t.name, logo: t.logo_url, farbe: t.farbe, size: 16) }
                Text(text).font(.subheadline).lineLimit(1)
            }
            .padding(.horizontal, 10).padding(.vertical, 5)
            .foregroundStyle(an ? Color.black : Color.primary)
            .background(Capsule().fill(an ? Color.accentColor : Color(.secondarySystemBackground)))
        }
        .buttonStyle(.borderless)
    }

    @ViewBuilder private var scopeChips: some View {
        HStack(spacing: 8) {
            Reiterleiste(reiter: scopeReiter, aktiv: scopeBindung)
            // Datei-Import RECHTS in derselben Zeile, schmal (Jan, 18.09.2026: „auf ios kann der
            // import fit button auch nur icon + fit und nach oben rechtsbuendig neben
            // mine|spot|all"). Vorher stand „Import FIT/TCX/GPX" in einer eigenen, fast
            // bildbreiten Zeile unter den Filtern — viel Platz fuer etwas, das die meisten nie
            // brauchen. Dieselbe Loesung wie in der Android-App.
            if scope == .mine {
                Spacer()
                importKnopf
            }
        }
    }

    /// Schmaler Import-Knopf: Symbol + „FIT". Nur in „Meine" — ein Import erzeugt immer eine
    /// EIGENE Session, in der Community-Ansicht waere er irrefuehrend (wie im Web).
    ///
    /// „FIT" bleibt unuebersetzt (Dateiformat, kein Wort); die vollstaendige, uebersetzte
    /// Beschriftung steht als `accessibilityLabel` dahinter, damit VoiceOver weiter
    /// „FIT/TCX/GPX importieren" vorliest. Waehrend des Imports zeigt der Knopf die
    /// Fortschrittszahl statt „importiere 3/12 …", sonst waere er wieder so breit wie vorher.
    @ViewBuilder private var importKnopf: some View {
        Button { zeigeWaehler = true } label: {
            Label(importLaeuft ? (importFortschritt.isEmpty ? "…" : importFortschritt) : "FIT",
                  systemImage: "square.and.arrow.down")
                .font(.subheadline)
        }
        .buttonStyle(.bordered)
        .disabled(importLaeuft)
        .accessibilityLabel(Loc.t("sessions.uploadFitZip", lang))
    }

    private func chip(_ label: String, _ active: Bool, _ action: @escaping () -> Void) -> some View {
        Button(action: action) { Text(label).font(.subheadline) }
            .buttonStyle(.bordered)
            .tint(active ? .accentColor : .secondary)
    }

    // Die drei Setzer der PWA-Hook (useAccelDefault), hier als kleine typisierte Helfer:
    // chooseAccel = Nutzer-Wahl (hat Vorrang, Automatik danach aus), setAccelAuto = die Ansicht
    // schaltet selbst um (NICHT als Wahl gemerkt), resetAccelAuto = Default wiederherstellen.
    private func chooseAccel(_ v: Bool) { accelTouched = true; accelOnly = v }
    private func setAccelAuto(_ v: Bool) { if !accelTouched { accelOnly = v } }
    private func resetAccelAuto() { if !accelTouched { accelOnly = AccelDefault.cached } }

    private func applyAccelDefault() async {
        let v = await AccelDefault.preferred()
        setAccelAuto(v)
    }

    // Spot, an dem der Filter „nur präzise" mehr verbirgt als er zeigt: EINMAL mit
    // accel_only=false nachfragen und auf „alle" umschalten, wenn dort mehr steht.
    // Nur einmal je Spot (accelAutoSpot), sonst hagelt es Anfragen.
    //
    // Frueher griff das NUR bei einer komplett leeren Liste, und genau daran ist am 29.08. ein
    // Nutzer haengen geblieben: die Spot-Karte sagte „Meerkerk · 14“, nach dem Klick standen dort
    // seine eigenen drei. Die anderen elf sind ohne verwertbare Beschleunigungsdaten aufgenommen
    // (`detection = gps_only`) — die Karte zaehlt mit accel_only=false, die Liste filterte mit true.
    // Die Liste war also nicht leer, nur kuerzer als das Etikett versprach; auf 0 zu pruefen reicht
    // nicht. Verglichen wird jetzt die erste Seite gegen „alle“.
    private func maybeShowAllForSpot() async {
        guard !spot.isEmpty, accelOnly, !accelTouched, accelAutoSpot != spot else { return }
        accelAutoSpot = spot
        let probe = (try? await Api.communitySessionsGrouped(spot: spot, accelOnly: false, sport: sport)) ?? []
        if probe.count > groups.count { setAccelAuto(false) }   // onChange(of: accelOnly) lädt neu
    }

    // Steht eine eigene Aufnahme in der Liste, die noch laeuft? `own` sind nur eigene Sessions.
    private var laeuftNoch: Bool {
        own.contains { $0.status == "recording" || $0.status == "live" }
    }

    private func pollWhileLive() async {
        guard laeuftNoch else { return }
        while !Task.isCancelled, laeuftNoch {
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            await load()
        }
    }

    /// GENERATION je Abruf: die Antwort eines ALTEN Abrufs, die spaeter ankommt als die des neuen
    /// (schneller Spot-Wechsel, `.onAppear` parallel), darf die Liste nicht mehr ueberschreiben —
    /// sonst stand die alte Liste unter der neuen Ueberschrift (PWA, 24.09.2026).
    private func load() async {
        ladeGeneration += 1
        let meine: Int = ladeGeneration
        loading = true; defer { if meine == ladeGeneration { loading = false } }
        do {
            switch scope {
            case .mine:
                let n = max(seite, own.count)
                let r = try await Api.sessions(month: month.isEmpty ? nil : month, filter: filter,
                                               accelOnly: accelOnly && !brett, sport: sport, board: brett, limit: n, foilId: foilFilter,
                                               sort: sortWahl)
                guard meine == ladeGeneration else { return }
                own = r; hatMehr = r.count >= n
            // sport: Default "all" — diese Liste ist das „was ist neu" und soll ALLE Sportarten
            // zeigen (ohne den Parameter greift der Endpunkt-Default "pumpfoil"). Die Karte
            // kennzeichnet alles, was kein Pumpfoilen ist. Seit 27.09.2026 waehlbar (Sportart-Filter).
            case .all, .friends:
                let n = max(seite, groups.count)
                let r = try await Api.communitySessionsGrouped(limit: n, accelOnly: accelOnly && !brett, sport: sport, board: brett,
                                                               freunde: scope == .friends, foilId: foilFilter)
                guard meine == ladeGeneration else { return }
                groups = r; hatMehr = r.count >= n
            case .team:
                let n = max(seite, groups.count)
                let r = try await Api.communitySessionsGrouped(limit: n, accelOnly: accelOnly && !brett, sport: sport, board: brett,
                                                               team: teamWahl, foilId: foilFilter)
                guard meine == ladeGeneration else { return }
                groups = r; hatMehr = r.count >= n
            case .spot:
                let n = max(seite, groups.count)
                let r = spot.isEmpty ? [] : (try await Api.communitySessionsGrouped(spot: spot, limit: n, accelOnly: accelOnly && !brett, sport: sport, board: brett))
                guard meine == ladeGeneration else { return }
                groups = r; hatMehr = r.count >= n
                await maybeShowAllForSpot()
            }
            // Denselben Filter merken: „älter/neuer" im Detail navigiert damit innerhalb GENAU
            // dieser Liste statt immer durch die eigenen Sessions (Jan, 17.09.2026).
            switch scope {
            case .mine:
                // "all" gar nicht erst mitschicken — der Server schraenkt dann nicht ein.
                NachbarFilter.aktuell = NachbarFilter(scope: "mine", sport: sport == "all" ? nil : sport,
                                                      accelOnly: accelOnly,
                                                      filter: filter, month: month.isEmpty ? nil : month)
            case .all, .team:
                // „älter/neuer" kennt keine Team-Liste -> durch alle (wie das Web).
                NachbarFilter.aktuell = NachbarFilter(scope: "all", sport: sport, accelOnly: accelOnly)
            case .friends:
                NachbarFilter.aktuell = NachbarFilter(scope: "friends", sport: sport, accelOnly: accelOnly)
            case .spot:
                NachbarFilter.aktuell = NachbarFilter(scope: "all", spot: spot.isEmpty ? nil : spot,
                                                      sport: sport, accelOnly: accelOnly)
            }
            error = nil
        } catch { self.error = error.localizedDescription }
    }
}

/// Auswahl der Sportart fuer Sessions-Liste und Spot-Karte (PWA Sessions.tsx/Spots.tsx, 27.09.2026).
/// „Alle Sportarten" steht immer OBEN und bleibt waehlbar, auch wenn gerade z. B. Wingfoil aktiv
/// ist (Jan). Eine aktive Sportart, die in `sports` fehlt (keine Laeufe mehr), steht trotzdem
/// drin — sonst stuende die Auswahl auf einem Wert, den es nicht gibt.
struct SportFilterMenu: View {
    let sport: String
    let sports: [CommunitySport]
    let lang: String
    var maxBreite: CGFloat = 150
    let onSelect: (String) -> Void

    /// Nur zeigen, wenn es mehr als eine Sportart gibt oder schon eine gewaehlt ist.
    static func zeigen(sport: String, sports: [CommunitySport]) -> Bool {
        sports.count > 1 || sport != "all"
    }

    private func label(_ s: String) -> String {
        s == "all" ? Loc.t("all.allSports", lang) : Loc.t("cls.sport.\(s)", lang)
    }

    private var fehltInListe: Bool {
        sport != "all" && !sports.contains { $0.sport == sport }
    }

    var body: some View {
        Menu {
            Button(label("all")) { onSelect("all") }
            if fehltInListe {
                Button(label(sport)) { onSelect(sport) }
            }
            ForEach(sports) { s in
                Button(label(s.sport)) { onSelect(s.sport) }
            }
        } label: {
            // Hoechstens 150 pt wie die PWA (d3fc32ba) — lange Sportnamen schneiden ab statt die
            // Zeile zu sprengen. Rahmen um Text UND Pfeil, sonst klafft dazwischen eine Luecke.
            HStack(spacing: 4) {
                Text(label(sport)).font(.subheadline).lineLimit(1).truncationMode(.tail)
                Image(systemName: "chevron.down").font(.caption2)
            }
            .frame(maxWidth: maxBreite, alignment: .leading)
        }
    }
}

struct SessionRow: View {
    let session: SessionSummary
    var showOwner: Bool = false
    // Online-Punkt + Tipp aufs Profilbild — nur wo der Besitzer ein ANDERER sein kann (Foiler-Seite).
    // Die eigene Liste reicht nichts durch: dort ist es das eigene Bild (PWA genauso).
    var avatarUserId: Int? = nil
    @ObservedObject private var compare = CompareStore.shared
    @AppStorage("appLang") private var lang = "de"
    // Beobachtet die Anzeige-Einheit der Pump-Kadenz -> Umschalten wirkt sofort (PumpUnit.swift).
    @AppStorage(PumpUnit.storeKey) private var pumpUnit = "hz"
    // Kacheln oder EINE Zeile je Session — ein Merker fuer alle Listen (KompakteListe).
    @AppStorage(KompakteListe.key) private var kompakt = false

    var body: some View {
        zeile
            .onAppear { PerfPunkteStore.shared.laden() }
            .contextMenu {
                Button {
                    compare.toggle(session.id)
                } label: {
                    Label(compare.contains(session.id) ? Loc.t("compare.remove", lang) : Loc.t("compare.add", lang),
                          systemImage: "arrow.left.arrow.right")
                }
            }
            .overlay(alignment: .leading) {
                if compare.contains(session.id) {
                    RoundedRectangle(cornerRadius: 3).fill(Color.accentColor).frame(width: 3)
                }
            }
    }

    @ViewBuilder private var zeile: some View {
        if kompakt { kompaktZeile } else { content }
    }

    // Zeilen-Ansicht wie die PWA mobil (SessionCard kompakt): oben Datum, Uhrzeit, Spot; unten
    // Kennzahlen, Status und Herz. Ohne Bilder, Setup, Geraet und Vergleichen-Knopf (Vergleichen
    // bleibt im Kontextmenue). Der Name nur, wo die Karte ihn auch zeigt (showOwner).
    private var kompaktZeile: some View {
        KompaktZeile(avatarName: session.owner_name, avatarURL: Api.mediaURL(session.owner_avatar_url),
                     avatarUserId: avatarUserId,
                     datum: TimeFmt.kurzDatum(session.started_at, session.tz) ?? "",
                     zeit: session.zeitVerborgen ? "" : (TimeFmt.timeOnly(session.started_at, session.tz) ?? ""),
                     name: showOwner ? session.owner_name : nil, spot: session.place_name, abzeichen: sportLabel,
                     status: kompaktStatus, kennzahlen: statsText ?? "",
                     likeId: session.id, liked: session.liked ?? false, likeCount: session.like_count ?? 0,
                     kommentare: session.comment_count ?? 0)
    }

    // Wie `EigeneAbzeichen` der PWA: erst „wird uebertragen", sonst der Verarbeitungsstand.
    private var kompaktStatus: String? {
        if session.neu_bewerten == true { return Loc.t("rate.recheckTile", lang) }
        if session.transfer_to != nil { return Loc.t("transfer.badge", lang) }
        if session.status != "analyzed" { return statusLabel(session.status, lang) }
        return nil
    }

    /// „Vergleichen" als sichtbarer Knopf bei den Zahlen (PWA SessionCard.tsx, 24.09.2026). Das
    /// Kontextmenue bleibt, ist aber unsichtbar. `.borderless`, sonst loest der Tipp in der
    /// Listenzeile auch die Navigation aus (Memory swiftui-listenzeile-mehrere-knoepfe).
    private var vergleichKnopf: some View {
        let an: Bool = compare.contains(session.id)
        return Button { compare.toggle(session.id) } label: {
            Label(Loc.t("compare.short", lang), systemImage: "arrow.left.arrow.right")
                .font(.subheadline.weight(an ? .semibold : .regular))
                .foregroundStyle(an ? Color.accentColor : Color.secondary)
        }
        .buttonStyle(.borderless)
    }

    // War ein 58-Zeilen-Ausdruck mit vier verschachtelten Stacks und mehreren Badge-Zweigen ->
    // in typisierte Teile zerlegt, damit jeder unter der Type-Checker-Schwelle bleibt.
    private var content: some View {
        VStack(alignment: .leading, spacing: 6) {
            headRow
            media   // Foto/Video als eigene Zeile DARUNTER
            statsLine
            HStack(spacing: 12) {
                PerfPunkteMarke(sessionId: session.id)   // Punkte im Performance-Board (24.12.2026)
                vergleichKnopf
            }
            bottomRow
        }
        .padding(.vertical, 4)
    }

    // Kopf: Avatar + Titel/Chips (Titel OBEN, volle Breite — nicht neben die Medien quetschen).
    private var headRow: some View {
        HStack(alignment: .top, spacing: 12) {
            leading
            titleColumn
            Spacer(minLength: 8)
            trackPreview
        }
    }

    private var titleColumn: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(headline).font(.footnote).fontWeight(.semibold)
                .lineLimit(1).minimumScaleFactor(0.75)
            captionLine
            chipRow
        }
    }

    @ViewBuilder private var chipRow: some View {
        let lines: [[SessionChipItem]] = sessionChipLines(chipItems)
        if !lines.isEmpty {
            VStack(alignment: .leading, spacing: 3) {
                ForEach(lines.indices, id: \.self) { i in sessionChipLine(lines[i]) }
            }
        }
    }

    @ViewBuilder private var captionLine: some View {
        if !showOwner, let cap = session.caption, !cap.isEmpty {
            // Titel direkt unter dem Datum und fett (Jan, 02.09.) — unter den Chips ging er unter.
            Text(cap).font(.subheadline).fontWeight(.semibold)
                .foregroundStyle(Color.accentColor).lineLimit(1)
        }
    }

    // Track-Vorschau bleibt rechts im Kopf.
    @ViewBuilder private var trackPreview: some View {
        if let tp = session.track_preview {
            TrackPreviewView(data: tp).frame(width: 74, height: 42)
                .clipShape(RoundedRectangle(cornerRadius: 8))
        }
    }

    @ViewBuilder private var statsLine: some View {
        if let stats = statsText {
            Text(stats).font(.caption).lineLimit(1)
        }
    }

    private var bottomRow: some View {
        HStack(spacing: 8) {
            classBadge
            neuBewertenBadge
            transferBadge
            statusText
            Spacer()
            LikeButton(sessionId: session.id, liked: session.liked ?? false, count: session.like_count ?? 0)
            KommentarZahl(n: session.comment_count ?? 0)
        }
    }

    // Sportart/Datenqualitaet, sobald sie von Pumpfoil abweicht -- so sieht man auf der
    // Karte, warum die Session in keiner Auswertung auftaucht. "Bitte zuordnen" hat
    // Vorrang: da ist noch nichts entschieden.
    @ViewBuilder private var classBadge: some View {
        if session.needs_classification == true {
            Text(Loc.t("cls.needsBadge", lang)).font(.caption2)
                .padding(.horizontal, 6).padding(.vertical, 2)
                .background(Color.orange.opacity(0.2)).foregroundStyle(sportMarkeFarbe)
                .clipShape(RoundedRectangle(cornerRadius: 4))
        } else if let dq = session.data_quality, dq != "ok" {
            // Sportart steht als gelber Chip oben (Wunsch Fahrer A, 26.10.2026) — grau nur Datenqualitaet. (Fall 2026-10-26-s)
            Text(Loc.t(classLabelKey(sportClass: session.sport_class, dataQuality: session.data_quality), lang))
                .font(.caption2)
                .padding(.horizontal, 6).padding(.vertical, 2)
                .background(Color.secondary.opacity(0.18)).foregroundStyle(.secondary)
                .clipShape(RoundedRectangle(cornerRadius: 4))
        }
    }

    @ViewBuilder private var neuBewertenBadge: some View {
        if session.neu_bewerten == true {
            Text(Loc.t("rate.recheckTile", lang)).font(.caption2)
                .padding(.horizontal, 6).padding(.vertical, 2)
                .background(Color.orange.opacity(0.2)).foregroundStyle(sportMarkeFarbe)
                .clipShape(RoundedRectangle(cornerRadius: 4))
        }
    }

    @ViewBuilder private var transferBadge: some View {
        if session.transfer_to != nil {
            Text(Loc.t("transfer.badge", lang)).font(.caption2)
                .padding(.horizontal, 6).padding(.vertical, 2)
                .background(Color.orange.opacity(0.2)).foregroundStyle(sportMarkeFarbe)
                .clipShape(RoundedRectangle(cornerRadius: 4))
        }
    }

    @ViewBuilder private var statusText: some View {
        if session.status != "analyzed" {
            Text(statusLabel(session.status, lang)).font(.caption2).foregroundStyle(.orange)
        }
    }

    // Profilbild des Besitzers, sonst farbiger Kreis mit Initiale (wie PWA). owner_* liefert der
    // Server jetzt für alle Sessions (auch eigene).
    private var leading: some View {
        AvatarView(name: session.owner_name, url: Api.mediaURL(session.owner_avatar_url), size: 40,
                   userId: avatarUserId)
    }

    // Foto/Video als eigene Zeile unter dem Titel — gleich große Kacheln (Track bleibt im Kopf).
    @ViewBuilder private var media: some View {
        let thumb: URL? = Api.mediaURL(session.thumb_url)
        let vid: String? = youtubeId(session.youtube_url)
        if thumb != nil || vid != nil {
            HStack(spacing: 8) {
                if let url = thumb { photoThumb(url) }
                if let vid { videoThumb(vid) }
                Spacer(minLength: 0)
            }
        }
    }

    private func photoThumb(_ url: URL) -> some View {
        NetzBild(url: url) { stand in
            switch stand {
            case .da(let img): img.resizable().scaledToFill()
            default: Color.secondary.opacity(0.15)
            }
        }
        .frame(width: 74, height: 42).clipShape(RoundedRectangle(cornerRadius: 8))
    }

    private func videoThumb(_ vid: String) -> some View {
        let url: URL? = URL(string: "\(Api.baseURL)/api/public/video-thumb/\(vid)")
        return ZStack {
            NetzBild(url: url) { stand in
                switch stand {
                case .da(let img): img.resizable().scaledToFill()
                default: Color.secondary.opacity(0.15)
                }
            }
            .frame(width: 74, height: 42).clipShape(RoundedRectangle(cornerRadius: 8))
            Image(systemName: "play.circle.fill").foregroundStyle(.white).font(.title3)
        }
    }

    private var headline: String {
        if showOwner, let owner = session.owner_name, !owner.isEmpty { return owner }
        return dateText
    }

    // Sportart (gelb, nur wenn kein Pumpfoil, wie in „Alle") · Spot · Foil · Stab · Mastlänge ·
    // Board · Uhr — je Teil nur, wenn hinterlegt.
    private var chipItems: [SessionChipItem] {
        sessionChipItems(sport: sportLabel, spot: session.place_name, foil: foilChipText,
                         setup: session.setup, device: session.device_label, placement: session.placement,
                         ohneFoil: !Sportarten.foil(session.sport_class))
    }

    private var foilChipText: String {
        guard let f = session.foil else { return "" }
        return foilLabel(f.brand, f.model, f.size, f.aspect_ratio)
    }

    private var sportLabel: String? {
        guard let sc = session.sport_class, !sc.isEmpty, sc != "pumpfoil" else { return nil }
        return Loc.t(classLabelKey(sportClass: sc, dataQuality: nil), lang)
    }

    /// Seilspringen (web SessionStats): Spruenge, laengste Serie, Zeit und Takt statt Strecke und Tempo.
    private func seilText(_ w: SeilZahlen, _ m: Metrics?) -> String {
        var t: [String] = [String(w.spruenge ?? 0) + " " + Loc.t("sd.seilJumps", lang)]
        if let x = w.max_spruenge { t.append(Loc.t("sd.seilLongest", lang) + " " + String(x)) }
        if let z = w.zeit_s { t.append(fmtDur(z)) }
        if let k = w.takt_min { t.append("Ø " + String(Int(k.rounded())) + "/min") }
        if let hr = m?.avg_hr, hr > 0 { t.append(String(Int(hr.rounded())) + " bpm") }
        return t.joined(separator: " · ")
    }

    private var statsText: String? {
        guard let a = session.analysis else { return nil }
        let m = a.metrics
        if let w = m?.seil { return seilText(w, m) }
        var parts: [String] = []
        // Wie PWA SessionStats (04.11.2026): bei „gesamt" (Wind, Paddeln) die Gesamtstrecke zuerst; ohne Foil keine
        // On-Foil-Strecke/-Zeit; ohne Pump-Zahlen keine Pumps. Wind MIT Foil behaelt On-Foil.
        let p = session.sport_profil
        if p?.hauptzahl == "gesamt", let d = a.total_distance_m { parts.append(String(format: "%.2f km", d / 1000)) }
        if p?.foil != false {
            if let d = a.foiling_distance_m { parts.append(String(format: "%.2f km", d / 1000)) }
            if let t = a.foiling_time_s { parts.append(fmtDur(t)) }
        }
        if let n = m?.num_segments, n > 0 { parts.append("\(n) " + Loc.t(n == 1 ? "unit.run" : "unit.runs", lang)) }
        if let s = m?.avg_speed_mps { parts.append(String(format: "Ø %.1f km/h", s * 3.6)) }
        if p?.pumpzahlen != false, let pc = a.pump_count {
            var s = "↕ \(pc)"
            if let hz = m?.avg_pump_hz { s += " · " + PumpUnit.fmt(hz, lang) }
            parts.append(s)
        }
        // Ø Puls auf dem Foil, sonst der Gesamtwert (PWA Sessions.tsx, 01.11.2026).
        if let hr = m?.avg_hr_foil ?? m?.avg_hr, hr > 0 {
            var s = "\(Int(hr.rounded()))"
            if let mx = m?.max_hr { s += "/\(Int(mx.rounded()))" }
            parts.append(s + " bpm")
        }
        return parts.isEmpty ? nil : parts.joined(separator: "  ·  ")
    }

    private var showBottom: Bool {
        session.status != "analyzed" || (session.like_count ?? 0) > 0
    }

    private var dateText: String {
        sessionDateTime(session.started_at, session.ended_at, session.tz, zeitVerborgen: session.zeitVerborgen)
    }
}

// Tappbarer Like-Button in Listenkarten (optimistisch, wie Web): rosa wenn geliked.
struct LikeButton: View {
    let sessionId: Int
    @State var liked: Bool
    @State var count: Int
    var body: some View {
        Button {
            let prev = liked; liked.toggle(); count += liked ? 1 : -1
            Task {
                do { let st = try await Api.toggleLike(sessionId); liked = st.liked; count = st.like_count }
                catch { liked = prev; count += liked ? 1 : -1 }
            }
        } label: {
            Label(count > 0 ? "\(count)" : "", systemImage: liked ? "heart.fill" : "heart")
                .labelStyle(.titleAndIcon).font(.caption2)
                .foregroundStyle(liked ? .pink : .secondary)
        }
        .buttonStyle(.plain)
    }
}

// Mini-Track-Vorschau als Canvas-Polylinie (normalisierte Linien aus der Analyse).
// Tages-Gruppe (≥2 Sessions eines Nutzers am Tag): Kopf mit Tages-Summen + Kombi-Minimap;
// aufklappen -> Einzel-Sessions je mit Detail-Link. Wie PWA/Android.
struct GroupCardView: View {
    let group: CommunityGroup
    @State private var open = false
    @AppStorage("appLang") private var lang = "de"
    @AppStorage(KompakteListe.key) private var kompakt = false

    private var dateLabel: String {
        let p = group.date.split(separator: "-")
        return p.count == 3 ? "\(p[2]).\(p[1]).\(p[0])" : group.date
    }
    private var statsText: String {
        var parts: [String] = ["\(group.count) " + Loc.t("unit.sessions", lang)]
        if group.foiling_km > 0 { parts.append(String(format: "%.1f km", group.foiling_km)) }
        if group.foiling_time_s > 0 { parts.append(fmtLaufDauer(group.foiling_time_s)) }
        if group.pump_count > 0 { parts.append("↕ \(group.pump_count)") }
        if let sp = group.max_speed_mps { parts.append(String(format: "max %.1f km/h", sp * 3.6)) }
        return parts.joined(separator: "  ·  ")
    }
    // Medien des Tages. Eingeklappt waren Fotos/Videos bisher gar nicht zu sehen — und gruppiert
    // wird oft (jeder Nutzer, jeder Tag ab 2 Sessions), also blieben viele Bilder ungesehen, weil
    // niemand jede Gruppe aufklappt. Je Session das neueste Foto (mehr liefert thumb_url nicht),
    // maximal drei, plus die Gesamtzahl aller Fotos der Gruppe; dazu der erste Video-Thumb.
    // Platz wie in der Einzel-Zeile: rechts neben dem Text, vor der Minimap.
    private var thumbURLs: [URL] {
        Array(group.sessions.compactMap { Api.mediaURL($0.thumb_url) }.prefix(3))
    }
    private var restPhotos: Int {
        group.sessions.reduce(0) { $0 + ($1.photo_count ?? 0) } - thumbURLs.count
    }
    private var firstVideoId: String? {
        group.sessions.compactMap { youtubeId($0.youtube_url) }.first
    }
    @ViewBuilder private var media: some View {
        let thumbs = thumbURLs
        let rest = restPhotos
        let vid = firstVideoId
        if !thumbs.isEmpty || vid != nil {
            HStack(spacing: 6) {
                ForEach(Array(thumbs.enumerated()), id: \.offset) { idx, url in
                    ZStack(alignment: .topTrailing) {
                        groupPhoto(url)
                        if idx == thumbs.count - 1 && rest > 0 { restBadge(rest) }
                    }
                }
                if let vid { groupVideo(vid) }
            }
        }
    }
    private func groupPhoto(_ url: URL) -> some View {
        NetzBild(url: url) { stand in
            switch stand {
            case .da(let img): img.resizable().scaledToFill()
            default: Color.secondary.opacity(0.15)
            }
        }
        .frame(width: 44, height: 44).clipShape(RoundedRectangle(cornerRadius: 8))
    }
    private func restBadge(_ n: Int) -> some View {
        Text("+\(n)")
            .font(.caption2).foregroundStyle(.white)
            .padding(.horizontal, 3)
            .background(Color.black.opacity(0.6), in: RoundedRectangle(cornerRadius: 6))
            .offset(x: 3, y: -3)
    }
    private func groupVideo(_ vid: String) -> some View {
        let url: URL? = URL(string: "\(Api.baseURL)/api/public/video-thumb/\(vid)")
        return ZStack {
            NetzBild(url: url) { stand in
                switch stand {
                case .da(let img): img.resizable().scaledToFill()
                default: Color.secondary.opacity(0.15)
                }
            }
            .frame(width: 58, height: 44).clipShape(RoundedRectangle(cornerRadius: 8))
            Image(systemName: "play.circle.fill").foregroundStyle(.white).font(.title3)
        }
    }
    // Kopf als EINE Zeile (PWA DayGroupCard kompakt): dasselbe Datumsformat wie die Einzelzeilen,
    // Uhrzeit leer, unten die Tagessummen; der Pfeil klappt auf wie bei der Kachel.
    private var kompaktKopf: some View {
        KompaktZeile(avatarName: group.name, avatarURL: Api.mediaURL(group.avatar_url),
                     avatarUserId: group.user_id,
                     datum: TimeFmt.kurzDatum("\(group.date)T12:00:00Z", "UTC") ?? dateLabel,
                     zeit: "", name: group.name, spot: group.spot,
                     kennzahlen: statsText, aufgeklappt: open)
    }

    @ViewBuilder private var kopf: some View {
        if kompakt { kompaktKopf } else { kachelKopf }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button { withAnimation { open.toggle() } } label: { kopf }
            .buttonStyle(.plain)
            if open {
                Divider().padding(.top, kompakt ? 4 : 10)
                VStack(spacing: kompakt ? 8 : 14) {
                    ForEach(group.sessions) { c in
                        NavigationLink { SessionDetailView(id: c.id) } label: { CommunityRow(item: c) }
                    }
                }
                .padding(.top, kompakt ? 6 : 12)
                .padding(.leading, 8)
            }
        }
    }

    private var kachelKopf: some View {
        HStack(alignment: .top, spacing: 12) {
            AvatarView(name: group.name, url: Api.mediaURL(group.avatar_url), size: 40, userId: group.user_id)
            VStack(alignment: .leading, spacing: 3) {
                Text(dateLabel + (group.name.map { " · \($0)" } ?? "")).font(.headline)
                if let sp = group.spot, !sp.isEmpty { sessionPill(sp) }
                Text(statsText).font(.caption).foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            media
            if let tp = group.track_previews?.first { TrackPreviewView(data: tp).frame(width: 58, height: 42) }
            Image(systemName: open ? "chevron.up" : "chevron.down").foregroundStyle(.secondary)
        }
    }
}

// MARK: - Kacheln oder eine Zeile je Session (PWA 9160c6a2 / 320a4e61, Feedback #156/#158)

/// EIN Merker fuer ALLE Session-Listen (Startseite, Meine/Alle, Spot, Tagesgruppen) — wer kompakt
/// will, will es ueberall (PWA lib/kompakteListe.ts). @AppStorage: jede Liste und jeder Umschalter
/// hoert auf denselben Schluessel, alle stellen sich gleichzeitig um. Gemerkt je Geraet.
enum KompakteListe {
    static let key = "foil_list_compact"
}

/// Umschalter Kacheln / Zeilen ueber den Session-Listen. Zwei Symbole statt Worten, damit er in
/// jede Kopfzeile passt; was sie tun, sagt VoiceOver in der Sprache des Nutzers (list.cards /
/// list.compact). EIN segmentiertes Steuerelement — zwei lose Knoepfe in einer List-Zeile
/// loesten beide zugleich aus (Memory swiftui-listenzeile-mehrere-knoepfe).
struct ListenAnsichtUmschalter: View {
    let lang: String
    @AppStorage(KompakteListe.key) private var kompakt = false

    var body: some View {
        Picker(Loc.t("list.compact", lang), selection: $kompakt) {
            Image(systemName: "rectangle.grid.1x2")
                .accessibilityLabel(Loc.t("list.cards", lang))
                .tag(false)
            Image(systemName: "list.bullet")
                .accessibilityLabel(Loc.t("list.compact", lang))
                .tag(true)
        }
        .pickerStyle(.segmented)
        .fixedSize()
    }
}

/// Eine Session (oder Tagesgruppe) als Zeile — auf dem Handy HOECHSTENS ZWEI Zeilen (Jan,
/// 30.09.2026: „mobile nicht mehr als 2 zeilen max je session"), was nicht passt, wird mit „…"
/// abgeschnitten statt umzubrechen. Oben Datum, Uhrzeit, Name, Spot — der Name hat Vorrang vor dem
/// Spot; unten Sportart, Kennzahlen, Status und Herz (bzw. der Aufklapp-Pfeil einer Gruppe).
struct KompaktZeile: View {
    let avatarName: String?
    let avatarURL: URL?
    var avatarUserId: Int? = nil   // Online-Punkt + Tipp aufs Profilbild (OnlinePunkt.swift)
    let datum: String
    let zeit: String
    var name: String? = nil
    var spot: String? = nil
    var abzeichen: String? = nil
    var status: String? = nil
    let kennzahlen: String
    var likeId: Int? = nil
    var liked: Bool = false
    var likeCount: Int = 0
    var kommentare: Int = 0          // Kommentar-Zaehler neben dem Herz (PWA SessionRow, 02.11.2026)
    /// nur bei Tagesgruppen: Pfeil statt Herz, zeigt auf/zu
    var aufgeklappt: Bool? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            obereZeile
            untereZeile
        }
        .padding(.vertical, 2)
    }

    private var obereZeile: some View {
        HStack(spacing: 6) {
            AvatarView(name: avatarName, url: avatarURL, size: 20, userId: avatarUserId)
            Text(datum).font(.footnote.weight(.semibold)).monospacedDigit().fixedSize()
            if !zeit.isEmpty {
                Text(zeit).font(.footnote).monospacedDigit().foregroundStyle(.secondary).fixedSize()
            }
            nameText
            spotText
            Spacer(minLength: 0)
        }
        .lineLimit(1)
    }

    @ViewBuilder private var nameText: some View {
        if let n = name, !n.isEmpty {
            Text(n).font(.footnote).foregroundStyle(Color.accentColor).layoutPriority(1)
        }
    }

    @ViewBuilder private var spotText: some View {
        if let sp = spot, !sp.isEmpty {
            HStack(spacing: 2) {
                Image(systemName: "mappin.and.ellipse").font(.caption2)
                Text(sp)
            }
            .font(.footnote).foregroundStyle(.secondary)
        }
    }

    private var untereZeile: some View {
        HStack(spacing: 6) {
            abzeichenText
            Text(kennzahlen).font(.caption).foregroundStyle(.secondary)
            Spacer(minLength: 4)
            statusText
            rechts
        }
        .lineLimit(1)
    }

    @ViewBuilder private var abzeichenText: some View {
        if let a = abzeichen, !a.isEmpty { sportClassPill(a).fixedSize() }
    }

    @ViewBuilder private var statusText: some View {
        if let st = status, !st.isEmpty {
            Text(st).font(.caption2).foregroundStyle(.orange).fixedSize()
        }
    }

    @ViewBuilder private var rechts: some View {
        if let offen = aufgeklappt {
            Image(systemName: offen ? "chevron.up" : "chevron.down")
                .font(.caption).foregroundStyle(.secondary)
        } else if let id = likeId {
            HStack(spacing: 6) {
                PerfPunkteMarke(sessionId: id)
                LikeButton(sessionId: id, liked: liked, count: likeCount).fixedSize()
                KommentarZahl(n: kommentare)
            }
        }
    }
}

/// Sprechblase mit der Zahl der Kommentare — nur, wenn es welche gibt (PWA SessionRow).
struct KommentarZahl: View {
    let n: Int

    var body: some View {
        if n > 0 {
            Label("\(n)", systemImage: "bubble.left")
                .labelStyle(.titleAndIcon).font(.caption2)
                .foregroundStyle(.secondary)
                .fixedSize()
        }
    }
}

struct TrackPreviewView: View {
    let data: String
    var body: some View {
        Canvas { ctx, size in
            guard let tp = TrackPreviewData.parse(data), !tp.lines.isEmpty, tp.w > 0, tp.h > 0 else { return }
            let sc = min(size.width / tp.w, size.height / tp.h)
            let ox = (size.width - tp.w * sc) / 2
            let oy = (size.height - tp.h * sc) / 2
            for line in tp.lines where line.count >= 2 {
                var path = Path()
                for (i, pt) in line.enumerated() where pt.count >= 2 {
                    let x = ox + pt[0] * sc
                    let y = oy + pt[1] * sc
                    if i == 0 { path.move(to: CGPoint(x: x, y: y)) } else { path.addLine(to: CGPoint(x: x, y: y)) }
                }
                ctx.stroke(path, with: .color(.accentColor), style: StrokeStyle(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
            }
        }
    }
}

// Wiederverwendbarer Chip (Spot/Foil/Setup) — auch von CommunityRow genutzt. highlight = in
// Marken-Cyan (Akzentfarbe passt sich beiden Farbmodi an), sonst grau wie bisher.
@ViewBuilder func sessionPill(_ text: String, highlight: Bool = false) -> some View {
    let fg: Color = highlight ? Color.accentColor : Color.primary
    let bg: Color = highlight ? Color.accentColor.opacity(0.18) : Color.secondary.opacity(0.15)
    let weight: Font.Weight = highlight ? .semibold : .regular
    Text(text).font(.caption2).fontWeight(weight).lineLimit(1)
        .foregroundStyle(fg)
        .padding(.horizontal, 6).padding(.vertical, 2)
        .background(bg, in: Capsule())
}

// Sportart-Kennzeichen: nur wenn die Session KEIN Pumpfoilen ist (die allgemeine Sessions-Liste
// zeigt alle Sportarten). Amber in beiden Farbmodi — Color.orange ist eine dynamische Systemfarbe.
/// Schrift der Sportart-Marken: hell ein dunkles Orange wie die PWA (text-orange-700 auf orange-100), dunkel das helle
/// System-Orange — Orange auf blassem Orange war im hellen Modus kaum lesbar (Jan, 04.11.2026).
let sportMarkeFarbe = Color(UIColor { t in
    t.userInterfaceStyle == .dark ? UIColor.systemOrange : UIColor(red: 0.76, green: 0.25, blue: 0.05, alpha: 1)
})

@ViewBuilder func sportClassPill(_ text: String) -> some View {
    Text(text).font(.caption2).lineLimit(1)
        .foregroundStyle(sportMarkeFarbe)
        .padding(.horizontal, 6).padding(.vertical, 2)
        .background(Color.orange.opacity(0.18), in: Capsule())
}

// Ein Chip einer Listenkarte: fertiger Text plus Darstellung.
// plain = grau (Spot/Foil/Setup/Uhr) · brand = Marken-Cyan · sport = amber (Sportart-Kennzeichen).
enum SessionChipStyle { case plain, brand, sport, geraet, geraetBrett }

struct SessionChipItem: Identifiable {
    let id: Int
    let text: String
    let style: SessionChipStyle
}

@ViewBuilder func sessionChipView(_ c: SessionChipItem) -> some View {
    switch c.style {
    case .plain: sessionPill(c.text)
    case .brand: sessionPill(c.text, highlight: true)
    case .sport: sportClassPill(c.text)
    case .geraet: geraeteAbzeichen(c.text, amBrett: false)
    case .geraetBrett: geraeteAbzeichen(c.text, amBrett: true)
    }
}

/// Geraete-Abzeichen: Uhr-Symbol + Bezeichnung, „Handy am Brett" in Marken-Cyan — dasselbe Bild wie
/// die PWA (SessionCard.tsx), auf ALLEN Karten und in den Details (Jan, 25.09.2026: „diesen badge
/// meinte ich ueberall"). `text` traegt den Zusatz „· am Brett" schon.
func geraeteAbzeichen(_ text: String, amBrett: Bool, schrift: Font = .caption2) -> some View {
    let fg: Color = amBrett ? Color.accentColor : Color.secondary
    let bg: Color = amBrett ? Color.accentColor.opacity(0.18) : Color.secondary.opacity(0.15)
    return Label(text, systemImage: "applewatch")
        .font(schrift.weight(amBrett ? .semibold : .regular))
        .labelStyle(.titleAndIcon)
        .lineLimit(1)
        .foregroundStyle(fg)
        .padding(.horizontal, 6).padding(.vertical, 2)
        .background(bg, in: Capsule())
}

/// Chips einer Listenkarte in fester Reihenfolge: Sportart · Spot · Foil · Stab · Mastlänge ·
/// Board · Uhr. Je Teil nur, wenn hinterlegt — fehlt eines, fällt es weg (wie SessionCard.tsx).
/// Das Board „Skateboard" wird hervorgehoben: Pumpen auf dem Skateboard ist kein Tippfehler,
/// sondern Trockentraining, und das darf auffallen.
/// `ohneFoil` (26.10.2026, wie die PWA): Sportart ohne Foil (Kiten, Windsurfen, SUP …) -> kein Foil,
/// Stab, Mast; Board und Uhr bleiben.
func sessionChipItems(sport: String? = nil, spot: String?, foil: String? = nil,
                      setup: SessionSetup?, device: String?, placement: String? = nil,
                      ohneFoil: Bool = false) -> [SessionChipItem] {
    var out: [SessionChipItem] = []
    func add(_ raw: String, _ style: SessionChipStyle = .plain) {
        let t: String = raw.trimmingCharacters(in: .whitespaces)
        if t.isEmpty { return }
        out.append(SessionChipItem(id: out.count, text: t, style: style))
    }
    add(sport ?? "", .sport)
    add(spot ?? "")
    if !ohneFoil { add(foil ?? "") }
    if let s = setup {
        if !ohneFoil {
            add(stabChipText(s.stab))
            if let m = s.mast_len_cm, m > 0 { add("\(m) cm") }
        }
        if let b = s.board { add(b.name, isDrylandBoard(b.name) ? .brand : .plain) }
    }
    // „Handy am Brett" soll man auf den ersten Blick sehen — wie das Skateboard in Marken-Cyan
    // und mit dem Zusatz (PWA SessionCard.tsx / lib/deviceLabel.ts).
    if placement == "board", let d = device, !d.isEmpty {
        let lang: String = UserDefaults.standard.string(forKey: "appLang") ?? "de"
        add("\(d) · \(Loc.t("session.onBoard", lang))", .geraetBrett)
    } else {
        add(device ?? "", .geraet)
    }
    return out
}

/// Chips auf Zeilen à 3 verteilen. Mit Setup sind es bis zu sieben Stück — in EINER HStack
/// quetscht die schmale Karte sie zu Auslassungspunkten zusammen. Die PWA lässt sie umbrechen,
/// hier tut es die feste Dreiergruppe. Bewusst kein horizontales Scrollen: das verschluckt in
/// einem NavigationLink die Tipp-Geste.
func sessionChipLines(_ chips: [SessionChipItem]) -> [[SessionChipItem]] {
    stride(from: 0, to: chips.count, by: 3).map { i in
        Array(chips[i..<min(i + 3, chips.count)])
    }
}

/// Eine Zeile Chips (Zeilen kommen aus sessionChipLines).
func sessionChipLine(_ line: [SessionChipItem]) -> some View {
    HStack(spacing: 6) { ForEach(line) { c in sessionChipView(c) } }
}

/// Stab-Bezeichnung für die Chips („Gong Stab Trail L"); leer, wenn kein Stab hinterlegt ist.
func stabChipText(_ st: StabBrief?) -> String {
    guard let st else { return "" }
    let raw: String = "\(st.brand) \(st.model) \(st.size)"
    return raw.trimmingCharacters(in: .whitespaces)
}

/// Trockentraining an Land (Groß-/Kleinschreibung egal) — bekommt den Marken-Cyan-Chip.
func isDrylandBoard(_ name: String) -> Bool {
    name.range(of: "skateboard", options: .caseInsensitive) != nil
}

func fmtDur(_ s: Double) -> String { fmtLaufDauer(s) }

/// Laufdauer wie die PWA (web/src/lib/dauer.ts, 09.10.2026): m:ss, ab einer Stunde h:mm:ss. Vorher stand
/// ueberall `Int(s) / 60` — ein 6-h-Lauf erschien als „361:09". Zuerst auf ganze Sekunden runden, sonst
/// wurde aus 59,6 s „0:60".
func fmtLaufDauer(_ s: Double) -> String {
    guard s.isFinite else { return "–" }
    let t: Int = Int(s.rounded())
    let h: Int = t / 3600
    let m: Int = (t % 3600) / 60
    let sek: Int = t % 60
    return h > 0 ? String(format: "%d:%02d:%02d", h, m, sek) : String(format: "%d:%02d", m, sek)
}

/// Mit Einheit: „6:01:09 h" bzw. „4:12 min".
func fmtLaufDauerEinheit(_ s: Double) -> String {
    guard s.isFinite else { return "–" }
    return fmtLaufDauer(s) + (Int(s.rounded()) >= 3600 ? " h" : " min")
}

// Datum + Start[–Ende] + „Uhr" (nur wo üblich, via sessions.oclock) für die Listen-Zeilen.
// tz = IANA-Zeitzone des Spots (Server) — Anzeige in Ortszeit, Fallback Geräte-Zeit.
// zeitVerborgen („Uhrzeit verbergen" des Besitzers, 17.11.2026): nur Datum + Dauer, die Zeiten stehen auf 12:00.
func sessionDateTime(_ startISO: String, _ endISO: String?, _ tz: String? = nil, zeitVerborgen: Bool = false) -> String {
    if zeitVerborgen { return sessionDatumDauer(startISO, endISO, tz) }
    guard let start = TimeFmt.dateTime(startISO, tz) else { return startISO }
    let lang = UserDefaults.standard.string(forKey: "appLang") ?? "de"
    let oc = Loc.t("sessions.oclock", lang)
    let ocSuffix = oc.isEmpty ? "" : " " + oc
    if let endISO, let end = TimeFmt.timeOnly(endISO, tz) {
        // Drei Verkettungen in einem Ausdruck -> zwei typisierte Schritte.
        let spanne: String = start + " – " + end
        return spanne + ocSuffix
    }
    return start + ocSuffix
}

// Nur Datum, dahinter die Dauer („17. Nov. 2026 · 1:02:05 h") — fuer `zeit_verborgen`.
func sessionDatumDauer(_ startISO: String, _ endISO: String?, _ tz: String?) -> String {
    let datum: String = TimeFmt.dateOnly(startISO, tz) ?? startISO
    guard let endISO, let a = TimeFmt.parseISO(startISO), let b = TimeFmt.parseISO(endISO), b > a else { return datum }
    let dauer: String = fmtLaufDauerEinheit(b.timeIntervalSince(a))
    return datum + " · " + dauer
}

// Uebersetzt, nicht hartcodiert (s. Android SessionsScreen.statusLabel): hier stand deutsches
// „laeuft" bzw. „verarbeite…", egal welche Sprache der Nutzer eingestellt hatte. Dieselben
// Schluessel wie die PWA (status.*).
private func statusLabel(_ s: String, _ lang: String) -> String {
    switch s {
    case "live", "recording", "analyzed", "complete": return Loc.t("status.\(s)", lang)
    case "uploaded", "processing", "analyzing": return Loc.t("status.complete", lang)
    default: return s
    }
}

// Eingehende Session-Übertragung an mich: ansehen / annehmen / ablehnen (spiegelt web/IncomingTransfers).
struct IncomingTransferRow: View {
    let tr: Transfer
    let lang: String
    let onDone: () async -> Void
    @State private var busy = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("\(Loc.t("transfer.incomingTitle", lang)) · \(Loc.t("transfer.from", lang).replacingOccurrences(of: "{name}", with: tr.other?.display_name ?? "?"))")
                .font(.subheadline).bold()
            if let s = tr.session {
                let sub = [s.place, s.started_at.map(prettyDay)].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
                if !sub.isEmpty { Text(sub).font(.caption).foregroundStyle(.secondary) }
            }
            HStack {
                if let sid = tr.session?.id {
                    NavigationLink(Loc.t("transfer.view", lang)) { SessionDetailView(id: sid) }
                        .buttonStyle(.bordered).font(.caption)
                }
                Spacer()
                Button(Loc.t("transfer.decline", lang)) {
                    busy = true; Task { try? await Api.transferDecline(tr.id); await onDone(); busy = false }
                }.buttonStyle(.bordered).font(.caption).disabled(busy)
                Button(Loc.t("transfer.accept", lang)) {
                    busy = true; Task { try? await Api.transferAccept(tr.id); await onDone(); busy = false }
                }.buttonStyle(.borderedProminent).font(.caption).disabled(busy)
            }
        }
        .padding(.vertical, 2)
    }

    private func prettyDay(_ iso: String) -> String {
        let f = ISO8601DateFormatter(); f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let d = f.date(from: iso) ?? { f.formatOptions = [.withInternetDateTime]; return f.date(from: iso) }()
        guard let d else { return "" }
        return d.formatted(Date.FormatStyle(date: .abbreviated, time: .shortened, locale: TimeFmt.sprache))
    }
}


/// „X new sessions today · N currently pumping — Have fun, keep pumping!" wie die PWA
/// (Sessions.tsx HeuteNeu). „Gerade am Pumpen" gilt fuer ALLE, deshalb nur in „Alle" ohne Spot.
/// An einem Spot stattdessen „someone currently pumping" (`pumping_here`, 14.10.2026) — nur
/// ja/nein, vom Server nach der Regel der gruenen Spots entschieden.
///
/// Formatiert wie die Community-Statistikzeile (PWA 6df817f6, Jan: „zu viel Blau"): Fliesstext
/// ruhig, nur die Zahlen fett/cyan, die §-Teile von „gerade am Pumpen" pulsieren (dasselbe Mischen
/// wie CommunityStatsText), dahinter das Motto fett/cyan.
private struct HeuteNeu: View {
    let mine: Bool
    // Spot als ID (wenn bekannt) — nur damit liefert der Server `pumping_here`.
    let spot: String?
    let accelOnly: Bool
    let sport: String
    let board: Bool
    var freunde: Bool = false
    let lang: String
    @Environment(\.colorScheme) private var schema
    @State private var n = 0
    @State private var pumpt = 0
    @State private var hier = false
    // Freunde gerade an diesem Spot, mit Namen (15.10.2026) — der Server liefert sie nur an Freunde.
    @State private var freundeHier: [String] = []

    // Der Gesamtzaehler gilt fuer ALLE — nicht in „Meine", am Spot oder in „Freunde".
    private var global: Bool { !mine && (spot ?? "").isEmpty && !freunde }
    private var pulst: Bool { pumpt > 0 || hier }

    var body: some View {
        Group {
            if n > 0 || pulst {
                TimelineView(.animation(minimumInterval: 0.1, paused: !pulst)) { zeit in
                    // Ein voller Atemzug in 2,4 s — derselbe Takt wie im Web und in der Statistikzeile.
                    let t = zeit.date.timeIntervalSinceReferenceDate
                    let takt = (sin(t * 2 * .pi / 2.4) + 1) / 2
                    satz(takt: takt)
                }
            } else {
                Color.clear.frame(height: 0)
            }
        }
        .task(id: "\(mine)|\(spot ?? "")|\(accelOnly)|\(sport)|\(board)|\(freunde)") { await laden() }
    }

    private func laden() async {
        if let r = try? await Api.sessionsToday(mine: mine, spot: spot, accelOnly: accelOnly, sport: sport, board: board,
                                                freunde: freunde) {
            n = r.n
            freundeHier = (r.friends_here ?? []).map { $0.name ?? "—" }
            hier = (r.pumping_here ?? false) || !freundeHier.isEmpty
        } else {
            n = 0
            hier = false
            freundeHier = []
        }
        pumpt = global ? ((try? await Api.communityStats())?.pumping_now ?? 0) : 0
    }

    /// Text mit §-markierten Teilen: die markierten fett/cyan, bei `puls` zusaetzlich pulsierend.
    private func teil(_ txt: String, puls: Bool, takt: Double) -> Text {
        let ziel: Color = schema == .dark ? .white : .black
        let anteil: Double = (schema == .dark ? 0.30 : 0.22) * takt
        let farbe: Color = puls ? Color.accentColor.mischen(mit: ziel, anteil: anteil) : Color.accentColor
        var out = Text("")
        for (i, p) in txt.components(separatedBy: "§").enumerated() {
            out = out + (i % 2 == 1 ? Text(p).bold().foregroundColor(farbe) : Text(p))
        }
        return out
    }

    /// „todayOne" traegt die 1 als Ziffer im Text (kein Platzhalter) — die erste 1 hervorheben.
    private var heuteText: String {
        if n == 1 {
            let roh = Loc.t("sessions.todayOne", lang)
            guard let r = roh.range(of: "1") else { return roh }
            return roh.replacingCharacters(in: r, with: "§1§")
        }
        return Loc.t("sessions.todayN", lang).replacingOccurrences(of: "{n}", with: "§\(n)§")
    }

    private func satz(takt: Double) -> some View {
        var out = Text("")
        var leer = true
        if n > 0 {
            out = out + teil(heuteText, puls: false, takt: takt)
            leer = false
        }
        if pumpt > 0 {
            if !leer { out = out + Text(" · ") }
            let p: String = Loc.t("sessions.pumpingNow", lang).replacingOccurrences(of: "{n}", with: "\(pumpt)")
            out = out + teil(p, puls: true, takt: takt)
            leer = false
        }
        if hier {
            if !leer { out = out + Text(" · ") }
            // Mit Namen, wenn es Freunde sind — sonst nur „jemand" (die Regel der gruenen Spots).
            let hierText: String = freundeHier.isEmpty ? Loc.t("sessions.pumpingHere", lang)
                : Loc.t("friends.hereNow", lang).replacingOccurrences(of: "{names}", with: "§" + freundeHier.joined(separator: ", ") + "§")
            out = out + teil(hierText, puls: true, takt: takt)
        }
        out = out + Text(" — ") + Text("Have fun, keep pumping!").bold().foregroundColor(.accentColor)
        return out.font(.footnote).foregroundColor(.secondary)
    }
}


/// Dateien (FIT/TCX/GPX, auch ZIP/gepackt) nacheinander hochladen — von „Meine Sessions" und der Import-Kachel in
/// Einstellungen › Uebersicht (04.11.2026). Ergebnis: der Satz fuer die Meldung (nil = alles gut) und die id der zuletzt
/// angelegten Session. Uebersprungen ist KEIN Fehler: der Garmin-Gesamtexport enthaelt Aktivitaeten und
/// Tagesaufzeichnungen gemischt (am Dateinamen nicht unterscheidbar) — wer den Ordner hochlaedt, soll „12 importiert,
/// 87 uebersprungen" lesen und nicht „87 fehlgeschlagen".
/// `fortschritt` laeuft auf dem Main-Actor (setzt @State der Ansicht). `frage`: nur bei EINER Datei — liegt dieselbe
/// Fahrt schon mit anderer Datei da, fragt sie, ob ersetzt werden soll (web UploadFitButton); bei einem ganzen Ordner
/// waeren das Dutzende Dialoge, dort bleibt es beim Ueberspringen. Abgelehnt: die vorhandene Session als „letzte".
func dateienImportieren(_ urls: [URL], lang: String, fortschritt: @MainActor (String) -> Void,
                        frage: @MainActor (Int) async -> Bool) async -> (String?, Int?) {
    var fehler = 0
    var uebersprungen = 0
    var grund = ""
    var letzte: Int?
    let einzeln: Bool = urls.count == 1
    for (i, u) in urls.enumerated() {
        if urls.count > 1 { await fortschritt("\(i + 1)/\(urls.count)") }
        let zugriff = u.startAccessingSecurityScopedResource()
        defer { if zugriff { u.stopAccessingSecurityScopedResource() } }
        do {
            let daten = try Data(contentsOf: u)
            var r = try await Api.uploadFit(data: daten, filename: u.lastPathComponent, rueckfrage: einzeln)
            if einzeln, r.skipped == "exists_different", let alt = r.existing_id {
                if await frage(alt) {
                    r = try await Api.uploadFit(data: daten, filename: u.lastPathComponent, rueckfrage: true, ersetzen: alt)
                } else {
                    // Abgelehnt: zur vorhandenen Fahrt (dort kann man zuschneiden), nichts geaendert.
                    return (nil, alt)
                }
            }
            if let s = r.skipped, !s.isEmpty {
                uebersprungen += 1
                if grund.isEmpty, let d = r.detail, !d.isEmpty { grund = d }
            } else if let id = r.id {
                letzte = id
            }
        } catch {
            fehler += 1
        }
    }
    var text: String?
    if fehler > 0 {
        text = Loc.t("sessions.uploadFail", lang)
            .replacingOccurrences(of: "{fail}", with: "\(fehler)")
            .replacingOccurrences(of: "{total}", with: "\(urls.count)")
    } else if uebersprungen > 0 {
        // Bei genau EINER Datei den Grund im Klartext zeigen — sonst raetselt man, warum nichts passiert ist.
        text = (urls.count == 1 && !grund.isEmpty)
            ? Loc.t("sessions.uploadSkippedOne", lang).replacingOccurrences(of: "{reason}", with: grund)
            : Loc.t("sessions.uploadSkipped", lang)
                .replacingOccurrences(of: "{skipped}", with: "\(uebersprungen)")
                .replacingOccurrences(of: "{total}", with: "\(urls.count)")
    }
    return (text, letzte)
}

/// Rueckfrage „Diese Fahrt ist schon da … ersetzen?" beim Import einer EINZELNEN Datei (web UploadFitButton, window.confirm).
/// `fragen` wartet, bis im Dialog entschieden ist; der Dialog haengt per `.ersetzenFrageAlert` an der Ansicht.
@MainActor
final class ErsetzenFrage: ObservableObject {
    @Published var sessionId: Int?
    private var antwort: CheckedContinuation<Bool, Never>?

    func fragen(_ id: Int) async -> Bool {
        await withCheckedContinuation { (c: CheckedContinuation<Bool, Never>) in
            antwort = c
            sessionId = id
        }
    }

    /// Genau einmal fortsetzen — danach ist nichts mehr offen.
    func beantworten(_ ja: Bool) {
        let c = antwort
        antwort = nil
        sessionId = nil
        c?.resume(returning: ja)
    }
}

private struct ErsetzenFrageAlert: ViewModifier {
    @ObservedObject var frage: ErsetzenFrage
    let lang: String

    private var offen: Binding<Bool> {
        Binding(get: { frage.sessionId != nil }, set: { neu in if !neu && frage.sessionId != nil { frage.beantworten(false) } })
    }

    private var text: String {
        Loc.t("sessions.uploadReplaceAsk", lang)
            .replacingOccurrences(of: "{id}", with: String(frage.sessionId ?? 0))
            .replacingOccurrences(of: "{trim}", with: Loc.t("sd.trim", lang))
    }

    func body(content: Content) -> some View {
        content.alert(Loc.t("import.title", lang), isPresented: offen) {
            Button(Loc.t("common.cancel", lang), role: .cancel) { frage.beantworten(false) }
            // Das Web fragt mit window.confirm (OK/Abbrechen) — eine eigene Beschriftung gibt es dort nicht.
            Button("OK", role: .destructive) { frage.beantworten(true) }
        } message: {
            Text(text)
        }
    }
}

extension View {
    func ersetzenFrageAlert(_ frage: ErsetzenFrage, lang: String) -> some View {
        modifier(ErsetzenFrageAlert(frage: frage, lang: lang))
    }
}


/// Filter-Knopf fuer die Sessionlisten (Web SessionFilter.tsx, 18.11.2026; Nutzerwunsch 17.11.: „all runs with brand XXX
/// wing YYY"). Erste Einstellung: genau ein Foil — Suche ueber Marke/Modell/Groesse, Marken-Auswahl, eigene Foils oben,
/// darunter alle Foils, mit denen in der Community gefahren wird (nach Anzahl Sessions).
struct SessionFilterKnopf: View {
    @Binding var foil: Int?
    let lang: String
    /// Nur wenn gesetzt, zeigt das Blatt oben die Sortierung (Meine, web 18a2299b1 — die Community-Listen sind
    /// nach Tagen gruppiert, nach Bestwerten sortiert waeren sie eine Rangliste).
    var sort: Binding<String>? = nil
    @State private var offen = false

    /// Wie der Punkt am Web-Knopf: Foil gewaehlt ODER anders sortiert als „Neueste zuerst".
    private var aktiv: Bool { foil != nil || (sort.map { $0.wrappedValue != "neu" } ?? false) }

    private var titel: String {
        guard let s = sort?.wrappedValue, s != "neu" else { return Loc.t("sfilter.title", lang) }
        return Loc.t("sfilter.title", lang) + " · " + Loc.t("sfilter.sort", lang) + ": " + Loc.t("sfilter.sort." + s, lang)
    }

    var body: some View {
        Button { offen = true } label: {
            Image(systemName: aktiv ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
                .font(.body)
                .foregroundStyle(aktiv ? Color.cyan : Color.secondary)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(titel)
        .sheet(isPresented: $offen) {
            SessionFilterBlatt(foil: $foil, sort: sort, lang: lang) { offen = false }
        }
    }
}

/// Sortierungen der eigenen Liste, Reihenfolge wie web SESSION_SORTS (SessionFilter.tsx).
let sessionSorts: [String] = ["neu", "alt", "lauf_m", "lauf_s", "foil_m", "foil_s", "tempo"]

private struct SessionFilterBlatt: View {
    @Binding var foil: Int?
    let sort: Binding<String>?
    let lang: String
    let schliessen: () -> Void
    @State private var foils: [FoilStat]?
    @State private var meine: [Int] = []
    @State private var suche = ""
    @State private var marke = ""

    private var marken: [String] {
        Array(Set((foils ?? []).map { $0.brand.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }))
            .sorted { $0.localizedCaseInsensitiveCompare($1) == .orderedAscending }
    }
    private var treffer: [FoilStat] {
        let woerter: [String] = suche.lowercased().split(separator: " ").map(String.init)
        return (foils ?? []).filter { f in
            if !marke.isEmpty && f.brand.trimmingCharacters(in: .whitespaces) != marke { return false }
            let text: String = "\(f.brand) \(f.model) \(f.size)".lowercased()
            return woerter.allSatisfy { text.contains($0) }
        }
    }

    var body: some View {
        NavigationView {
            List {
                if let sort { sortSektion(sort) }
                if foils == nil {
                    Text("…").foregroundStyle(.secondary)
                } else {
                    if suche.isEmpty && marke.isEmpty {
                        zeile(Loc.t("sfilter.allFoils", lang), nil, aktiv: foil == nil) { waehle(nil) }
                    }
                    let alle: [FoilStat] = treffer
                    let eigene: [FoilStat] = alle.filter { meine.contains($0.foil_id) }
                    let andere: [FoilStat] = alle.filter { !meine.contains($0.foil_id) }
                    if !eigene.isEmpty {
                        Section(Loc.t("sfilter.myFoils", lang)) {
                            ForEach(eigene) { f in
                                zeile(foilLabel(f.brand, f.model, f.size, f.aspect_ratio), nil, aktiv: f.foil_id == foil) { waehle(f.foil_id) }
                            }
                        }
                    }
                    if !andere.isEmpty {
                        Section(Loc.t("sfilter.otherFoils", lang)) {
                            ForEach(andere) { f in
                                zeile(foilLabel(f.brand, f.model, f.size, f.aspect_ratio), f.sessions, aktiv: f.foil_id == foil) { waehle(f.foil_id) }
                            }
                        }
                    }
                    if alle.isEmpty { Text(Loc.t("sfilter.noHits", lang)).foregroundStyle(.secondary) }
                }
            }
            .searchable(text: $suche, placement: .navigationBarDrawer(displayMode: .always), prompt: Loc.t("sfilter.search", lang))
            .navigationTitle(Loc.t("sfilter.title", lang) + " · " + Loc.t("sfilter.foil", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(Loc.t("common.close", lang)) { schliessen() }
                }
                ToolbarItem(placement: .primaryAction) {
                    Menu {
                        Button(Loc.t("sfilter.allBrands", lang)) { marke = "" }
                        ForEach(marken, id: \.self) { m in Button(m) { marke = m } }
                    } label: {
                        Text(marke.isEmpty ? Loc.t("sfilter.allBrands", lang) : marke).lineLimit(1)
                    }
                }
                if foil != nil {
                    ToolbarItem(placement: .bottomBar) {
                        Button(Loc.t("sfilter.reset", lang)) { waehle(nil) }
                    }
                }
            }
        }
        .task {
            if foils == nil {
                // Mit Scooter-Sessions: der Filter gilt fuer alle Sportarten, auch reine Scooter-Foils gehoeren dazu.
                var l: [FoilStat] = (try? await Api.foilStats(mitScoot: true)) ?? []
                for i in l.indices { l[i].sessions += l[i].scoot?.sessions ?? 0 }
                foils = l.sorted { $0.sessions > $1.sessions }
                let s: [String: Any] = (try? await Api.settings()) ?? [:]
                meine = (s["my_foils"] as? [Any])?.compactMap { ($0 as? NSNumber)?.intValue } ?? []
            }
        }
    }

    private func waehle(_ id: Int?) { foil = id; schliessen() }

    /// Sortierung ganz oben im Blatt (web: Auswahlfeld ueber dem Foil-Teil). Ein Wechsel schliesst das Blatt nicht —
    /// der Foil kann danach noch gewaehlt werden, wie im Web-Popup.
    private func sortSektion(_ sort: Binding<String>) -> some View {
        Section {
            Picker(Loc.t("sfilter.sort", lang), selection: sort) {
                ForEach(sessionSorts, id: \.self) { k in
                    Text(Loc.t("sfilter.sort." + k, lang)).tag(k)
                }
            }
            .pickerStyle(.menu)
        }
    }

    @ViewBuilder private func zeile(_ text: String, _ zahl: Int?, aktiv: Bool, _ tap: @escaping () -> Void) -> some View {
        Button(action: tap) {
            HStack {
                Text(text).fontWeight(aktiv ? .semibold : .regular).lineLimit(1)
                Spacer()
                if let zahl { Text("\(zahl)").font(.caption).foregroundStyle(.secondary) }
                if aktiv { Image(systemName: "checkmark").foregroundStyle(Color.cyan) }
            }
        }
        .foregroundStyle(.primary)
    }
}
