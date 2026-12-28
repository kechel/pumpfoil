import SwiftUI
import PhotosUI
import MapKit
import CoreLocation
import UIKit

// Session-Detail: Kopf + Track auf MapKit-Karte (nur Foiling-Segmente, speed-gefärbt) +
// Kennzahlen. Spiegelt web/src/pages/SessionDetail.tsx.
struct SessionDetailView: View {
    let id: Int
    var dataVersion: Int? = nil   // aus der Liste: erlaubt Cache-Treffer ohne Netz (nil -> immer laden)
    /// Aus einer Bestenliste (web `?run=`, 713147c3): diesen Lauf (Index in den Segmenten) einmal vorauswaehlen.
    var vorwahlLauf: Int? = nil
    /// Aus einer Sprint-Bestenliste (web `?sprint=`, f8927f95): Kennzahl wie "sprint_100m". Der Lauf wird dann ueber die
    /// ZEIT des besten Fensters bestimmt (web 587a99d7) und das Fenster hervorgehoben, solange er ausgewaehlt ist.
    var sprintKz: String? = nil
    // Welche Session gerade GEZEIGT wird. „Älter"/„Neuer" TAUSCHEN sie hier aus, statt eine weitere
    // Detailansicht auf den Navigations-Stack zu legen. Vorher tat genau das der NavigationLink im
    // neighborNav -- mit der Folge, dass der Zurueck-Button oben links durch die Kette der
    // durchgeblaetterten Sessions lief statt eine Ebene hoeher (Jans Befund: Rekord antippen, zurueck,
    // und man steht in einer voellig anderen Session). Der Zurueck-Button gehoert der Ebene; zum
    // Blaettern gibt es „Älter"/„Neuer".
    @State private var shownId: Int?
    private var sid: Int { shownId ?? id }
    // Anzeige-Profil (19.10.2026): ohne Profil oder bei Pumpfoil alles wie bisher.
    private var pumpzahlen: Bool { session?.sport_profil?.pumpzahlen != false }
    private var karteGanzMoeglich: Bool { session?.sport_profil?.karte == "ganz" }
    private var hauptGesamt: Bool { session?.sport_profil?.hauptzahl == "gesamt" }
    // Sportart ohne On-Foil-Fahren (25.10.2026, wie PWA): keine „on foil"-Begriffe, kein Foil-Anteil.
    private var ohneFoil: Bool { session?.sport_profil?.foil == false }
    /// Ski/Snowboard alpin (Gruppe schnee, 05.12.2026, wie web istSchnee): Schwuenge, Abfahrten, Lift und Last statt
    /// Foil-/Pump-Zahlen in Kacheln, Lauf-Tabelle und Carve-Legende. Ohne Profil (alte Antwort) aus der Sportarten-Liste.
    private var istSchnee: Bool {
        let g: String = session?.sport_profil?.gruppe ?? Sportarten.gruppe(session?.sport_class)
        return g == "schnee"
    }
    private var istTour: Bool { session?.sport_class == "ski_touring" }
    /// Seilspringen (web istSeil, 26.12.2026): auf der Stelle — Serien mit Spruengen statt Karte, Strecke, Tempo, Abspielen.
    private var istSeil: Bool { session?.sport_class == "jump_rope" }
    /// Tempo-Faerbung (km/h): bisher fest 8-25, Wind 10-40 aus dem Profil.
    private var tempoSkala: (Double, Double) {
        let t: [Double] = session?.sport_profil?.tempo_skala ?? []
        return t.count == 2 && t[1] > t[0] ? (t[0], t[1]) : (8, 25)
    }
    @EnvironmentObject private var store: SessionStore
    @AppStorage("appLang") private var lang = "de"
    // Beobachtet die Anzeige-Einheit der Pump-Kadenz -> Umschalten wirkt sofort (PumpUnit.swift).
    @AppStorage(PumpUnit.storeKey) private var pumpUnit = "hz"
    @State private var session: SessionDetail?
    @State private var loading = true
    @State private var error: String?
    // Setup-Kataloge fuer die Auswahlfelder je Session. Mast und Shim sind reine Werte aus den
    // Einstellungen des Nutzers -- ohne eigene Werte kein Feld, genau wie FoilSelect.tsx.
    @State private var allStabs: [StabBrief] = []
    @State private var myStabIds: Set<Int> = []
    @State private var myMasts: [Int] = []
    @State private var myShims: [Double] = []
    @State private var myBoards: [BoardBrief] = []
    // Sportart-Klassifikation (docs/sport-classification.md). Der Melde-Zustand
    // („nicht Pumpfoil") liegt in SessionReportRow — die zeigt nur fremde Sessions.
    @State private var appealOpen = false
    @State private var appealDraft = ""
    @State private var classErr: String?
    @State private var liked = false
    @State private var likeCount = 0
    @State private var kommentareOffen = false   // Kommentar-Thread (ChatRoomView, scope "session:<id>")
    @State private var photos: [SessionPhoto] = []
    @State private var gesperrteMedien: Int = 0   // Hinweis „Gesperrte Medien: n" (12.11.2026, wie Web)
    @State private var videos: [SessionVideo] = []
    @State private var videoDialog = false
    @State private var videoUrl = ""
    @State private var videoErr = false
    @State private var lightbox: SessionPhoto?     // angetipptes Foto -> Vollbild
    // Vollbild-Karte (PWA-Paritaet: dort Knopf „⛶ Vollbild" ueber der Karte bzw. Taste F).
    // Hier als Knopf IN der Kartenecke — dasselbe Muster wie die Vergleichskarte dieser App.
    @State private var mapFull = false
    @State private var pickerItem: PhotosPickerItem?
    // Gemerkte Ansicht (wie PWA `sessionViewPrefs.ts` und Android `SessionViewPrefs.kt`):
    // Farbmodus, Glaettung, Pump-Marker und Startversuche gelten UEBER Sessions hinweg — wer die
    // Karte nach Puls einfaerbt, will das beim naechsten Oeffnen wieder so. Bewusst lokal
    // (UserDefaults) wie Sprache/Theme/Kartenebene, nicht im Profil. Nicht gemerkt wird die
    // Skala — die haengt an der einzelnen Session.
    @AppStorage("sd_color_mode") private var colorMode: TrackColorMode = .speed
    @State private var carve: CarveData?   // Carve-Bögen + Zähler (GET /carves)
    // Echte Session-ms je Track-Punkt (GET /track-times) — nur fuer den Pulsabfall in der
    // Lauftabelle. nil = nicht geholt oder Fehler; dann entfallen die Spalten.
    @State private var trackZeiten: [Int]?
    @AppStorage("sd_smooth_win") private var win = 3
    @AppStorage("sd_show_pumps") private var showPumps = false   // Pump-Marker default aus
    // Gleitphasen einblenden (wie PWA seit 03.10.2026), Daten aus `seg.glides`; default aus.
    /// Alter Gleit-Schalter (bis 12.11.2026): wird einmal in die Faerbung `.glides` uebernommen, dann false (web ad4dbfe3).
    @AppStorage("sd_show_glides") private var altGleitSchalter = false
    /// Gleitphasen sind seit 12.11.2026 eine eigene Faerbung wie Carves (Jan: „entweder puls oder carves oder glides").
    private var showGlides: Bool { colorMode == .glides }
    // Startversuche standardmaessig AN (Jans Vorgabe): sie erklaeren die Luecken zwischen den
    // Laeufen, und der Schalter erscheint ohnehin nur, wenn es misslungene Versuche gibt.
    @AppStorage("sd_show_attempts") private var showAttempts = true
    @State private var attempts: [AttemptLine]?   // nil = noch nicht geholt
    @State private var selectedRun: Int?     // ausgewählter Lauf -> nur dieser farbig, Karte zoomt
    @State private var vorwahlErledigt = false   // vorwahlLauf/sprintKz nur EINMAL anwenden (web appliedRunRef)
    /// Event-Kategorie (16.11.2026, web 980d71a4/67651cf0): anklickbares Kennzeichen hebt je Lauf das zaehlende Stueck hervor.
    /// nil = nie angefasst (dann gilt `sprintKz` aus der Bestenliste), "" = bewusst keine Kategorie.
    @State private var eventKat: String?
    /// Sprint-Ebene „1 min" / „100 m" (17.11.2026, web 982f492c/cae0d4c8): "" = aus, sonst "sprint_60s"/"sprint_100m".
    /// Bewusst NICHT gemerkt (wie im Web).
    @State private var sprintEbene: String = ""
    /// Punkte im Performance-Board, nur eigene Sessions (web PerfSessionPunkte, 24.12.2026); `perfWahl` = angetippte Kategorie.
    @State private var perfPunkte: PerfSessionAntwort?
    @State private var perfWahl: String?
    @State private var perfScroll: Int = 0   // hochzaehlen = Karte ins Bild rollen
    /// Tempo-Skala (web speed_auto/speed_min/speed_max, im Profil): Auto folgt Session bzw. Lauf.
    @State private var skalaAuto: Bool = true
    @State private var skalaVon: Int = 8
    @State private var skalaBis: Int = 25
    /// Angetippte Gleitphase / angetippter Carve (Band + Zoom auf der Karte)
    @State private var hervor: KartenHervorhebung?
    /// Wiedergabe — absichtlich @State statt @StateObject, s. Abspieler
    @State private var abspieler = Abspieler()
    /// Datenquelle: eigene Aufnahme statt Garmin Connect (web ?quelle=app). Nie in den Cache.
    @State private var quelleBusy = false
    @State private var trennen = false
    @State private var trennungFrage = false
    @State private var trennungBusy = false
    @State private var werkzeugFehler: String?
    @State private var kuerzen: LaufKuerzenSheet.Ziel?
    // Wind-Sportarten (Profil karte="ganz"): ganze Fahrt grau unter den Laeufen, umschaltbar auf
    // „nur on-foil". Bewusst NICHT gemerkt (wie im Web) — jede Session startet mit der ganzen Fahrt.
    @State private var ganzeFahrt = true
    // Wind am Spot + Wenden/Halsen (nur Wind-Sportarten, 19.10.2026).
    @State private var windInfo: SessionWindInfo?
    @State private var windVergleich: WindVergleich?
    @State private var windHinweisWeg = false
    @State private var manoever: ManoeverAntwort?
    @State private var paddel: PaddelAntwort?
    @State private var wellePumpen: WellePumpen?
    /// Surffoil (Welle, 28.11.2026, web 6e92ddd1/b98a2783): erkannte Wellen + Kurven; `geladen` trennt „noch nicht da" von „keine".
    @State private var welleOzean: WelleOzean?
    @State private var welleOzeanGeladen = false
    // Ebenen ein/aus wie die Pumps, gemerkt wie die uebrigen Kartenschalter (web faf3261c, sessionViewPrefs showWellen/
    // showKurven/showManoever), Standard AN: Wellen-Band, Kurven auf der Welle, Wenden/Halsen.
    @AppStorage("sd_show_wellen") private var showWellen = true
    @AppStorage("sd_show_kurven") private var showKurven = true
    @AppStorage("sd_show_manoever") private var showManoever = true
    // SUP: Paddle-up-Versuche auf der Karte ein/aus (web 6922bdea7, Nutzermeldung: das Orange verdeckte die Tempo-Faerbung)
    @AppStorage("sd_show_paddel") private var showPaddel = true
    @State private var allFoils: [Foil] = []
    @State private var mineIds: Set<Int> = []
    @State private var showTrim = false
    @State private var showShare = false
    // Datei-Export (GPX/FIT): laufende Anfrage + fertige Datei fuers System-Share-Sheet.
    @State private var exportBusy = false
    @State private var exportURL: ExportItem?
    @State private var exportFehler = false
    @State private var showLink = false        // Teilen-Link-Sheet (Besitzer)
    @State private var shareUrl: String?
    @State private var linkCopied = false
    @State private var trimStart = 0.0
    @State private var trimEnd = 0.0
    @State private var weightKg = 0.0
    @State private var showSetupEdit = false
    // Lauf/Zeitbereich aussortieren (POST /runs/exclude, umkehrbar): Bestätigung, Sperre während
    // des Serverlaufs (der rechnet die Session neu) und Fehlertext direkt bei der Lauf-Tabelle.
    @State private var pendingExcludeRun = -1
    @State private var confirmExcludeRun = false
    @State private var confirmExcludeRange = false
    @State private var excludeBusy = false
    @State private var sepOffen = false
    @State private var excludeErr: String?
    @State private var confirmDelete = false
    @State private var caption = ""
    @State private var neighbors: Api.Neighbors?
    @Environment(\.dismiss) private var dismiss
    @Environment(\.colorScheme) private var scheme

    // Warnfarbe des Hinweises „N Läufe aussortiert" — dieselben Werte wie SessionReportRow/Android
    // (92400E hell / FDE68A dunkel), damit der Text in BEIDEN Modi lesbar bleibt.
    private var amber: Color {
        scheme == .dark ? Color(red: 0.992, green: 0.902, blue: 0.541) : Color(red: 0.573, green: 0.251, blue: 0.055)
    }

    // Hinweisfarbe des Fremdkraft-Kastens — sky-700 hell / sky-300 dunkel, wie die PWA
    // (Kasten dort sky statt amber: Vorschlag der Erkennung, keine Warnung). Beide Modi lesbar.
    private var sky: Color {
        scheme == .dark ? Color(red: 0.490, green: 0.827, blue: 0.988) : Color(red: 0.012, green: 0.412, blue: 0.631)
    }

    // Der Body war EIN Ausdruck von 88 Zeilen (Toolbar mit vier Zweigen, zwei Dialoge mit Aktionen,
    // Poll-Task, drei Sheets) und stand mit >500 ms im Build-Log — Swifts Type-Checker loest einen
    // ViewBuilder als einen einzigen Ausdruck auf. Jeder Teil unten ist eigenstaendig typisiert;
    // alle Ablauflogik steckt in Methoden statt in Closures.
    var body: some View {
        rollbarerInhalt
            .navigationTitle(Loc.t("sd.title", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { toolbarItems }
            .feedbackToolbar("/sessions/\(sid)")
            .confirmationDialog(Loc.t("sd.deleteTitle", lang), isPresented: $confirmDelete, titleVisibility: .visible) {
                deleteDialogActions
            }
            .confirmationDialog(Loc.t("sd.excludeRun", lang), isPresented: $confirmExcludeRun, titleVisibility: .visible) {
                excludeRunDialogActions
            } message: {
                Text(Loc.t("sd.excludeConfirm", lang))
            }
            .task(id: sid) { await load() }
            .task(id: "\(sid)-\(session?.sport_profil?.gruppe ?? "")") { await ladeWind() }
            .task(id: "\(sid)-\(session?.sport_class ?? "")") { await ladePaddel() }
            // Versuche erst holen, wenn sie gebraucht werden — der Server rechnet sie frisch.
            .task(id: "\(sid)-\(showAttempts)") { await ladeVersuche() }
            .task(id: session?.status) { await pollWhileLive() }
            .navigationDestination(isPresented: $kommentareOffen) { kommentarThread }
            .sheet(isPresented: $showSetupEdit) { setupSheet }
            .sheet(isPresented: $showLink) { linkSheet }
            .sheet(isPresented: $showTrim) { trimSheet }
            .sheet(isPresented: $showShare) { shareSheet }
            .sheet(item: $exportURL) { item in ActivityView(items: [item.url]) }
            .alert(Loc.t("sd.exportFail", lang), isPresented: $exportFehler) { Button("OK", role: .cancel) {} }
            .fullScreenCover(item: $lightbox) { start in
                PhotoLightboxView(photos: photos, startId: start.id) { lightbox = nil }
            }
    }

    private var rollbarerInhalt: some View {
        ScrollViewReader { proxy in
            ScrollView { scrollBody }
                .onChange(of: perfScroll) { _ in withAnimation { proxy.scrollTo(Self.karteAnker, anchor: .center) } }
        }
    }

    private static let karteAnker: String = "sd.karte"

    @ViewBuilder private var scrollBody: some View {
        if loading {
            ProgressView().padding(40)
        } else if let error {
            Text(error).foregroundStyle(.secondary).padding()
        } else if let s = session {
            content(s)
        }
    }

    // Die Melde-Aktionen standen früher hier in einem Menü hinter einem Flaggen-Symbol —
    // praktisch unsichtbar. Sie stehen jetzt sichtbar im Inhalt (SessionReportRow), an
    // derselben Stelle wie die Klassifikations-Felder eigener Sessions (wie in der PWA).
    @ToolbarContentBuilder private var toolbarItems: some ToolbarContent {
        spotChatItem
        spotSessionsItem
        exportItem
        ownerToolbarItems
    }

    // Session als Datei (GPX/FIT) — wie in der PWA, nur eigene Sessions. iOS hat keinen
    // Browser-Download: die Datei landet im temporaeren Verzeichnis und geht ans System-Share-Sheet
    // weiter („In Dateien speichern", Garmin Connect, Mail …). EIN Knopf mit Menue statt zweier:
    // in der Kopfzeile ist kein Platz fuer beide.
    @ToolbarContentBuilder private var exportItem: some ToolbarContent {
        if session?.owned == true {
            ToolbarItem(placement: .topBarTrailing) {
                Menu {
                    // Im Menue ist Platz fuer die ganze Erklaerung — anders als in der PWA, wo
                    // nur „GPX"/„FIT" auf den Knopf passt und der Rest im Tooltip steht.
                    Button(Loc.t("sd.exportGpx", lang)) { exportiere("gpx") }
                    Button(Loc.t("sd.exportFit", lang)) { exportiere("fit") }
                    // Rohdaten und Originaldatei (web 04.10.2026)
                    Button("CSV — " + Loc.t("sd.exportCsv", lang)) { exportiere("zip") }
                    Button(Loc.t("sd.exportOriginalLabel", lang) + " — " + Loc.t("sd.exportOriginal", lang)) { exportiere("original") }
                } label: {
                    Image(systemName: exportBusy ? "hourglass" : "square.and.arrow.down")
                }
                .disabled(exportBusy)
                .accessibilityLabel(Loc.t("sd.exportFile", lang))
            }
        }
    }

    private func exportiere(_ kind: String) {
        guard let sess = session else { return }
        exportBusy = true
        let name = exportDateiname(sess, kind)
        Task {
            let r = try? await Api.exportSession(sess.id, kind: kind)
            // GPX/FIT behalten den eigenen Namen, bei Rohdaten/Original gilt der des Servers (richtige Endung).
            let vomServer: String? = (kind == "zip" || kind == "original") ? r?.name : nil
            exportFertig(r?.daten, vomServer ?? name)
        }
    }

    // Zustand NUR auf dem Main-Actor setzen — dieselbe Trennung wie applyExcludeResult unten:
    // @State aus einem Task heraus zu schreiben ist sonst ein Concurrency-Fehler.
    @MainActor private func exportFertig(_ daten: Data?, _ name: String) {
        exportBusy = false
        guard let daten else { exportFehler = true; return }
        let ziel = FileManager.default.temporaryDirectory.appendingPathComponent(name)
        do { try daten.write(to: ziel); exportURL = ExportItem(url: ziel) } catch { exportFehler = true }
    }

    /// Dateiname wie server/app/export_track.py:dateiname — pumpfoil-<Datum>-<id>.<endung>,
    /// Datum in der Zeitzone der AUFNAHME, wenn die Session eine kennt.
    private func exportDateiname(_ s: SessionDetail, _ kind: String) -> String {
        var tag = "session"
        // started_at ist NICHT optional (Models.swift:748) — kein `if let` darauf, das waere ein
        // Compilerfehler, den `swiftc -parse` nicht sieht.
        if let d = exportDatum(s.started_at) {
            let f = DateFormatter()
            f.dateFormat = "yyyy-MM-dd"
            f.timeZone = (s.tz.flatMap { TimeZone(identifier: $0) }) ?? TimeZone(identifier: "UTC")
            tag = f.string(from: d)
        }
        return "pumpfoil-\(tag)-\(s.id).\(kind)"
    }

    /// ISO-Zeitstempel -> Date, mit und ohne Sekundenbruchteile (der Server liefert beides).
    private func exportDatum(_ iso: String) -> Date? {
        let mit = ISO8601DateFormatter()
        mit.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = mit.date(from: iso) { return d }
        let ohne = ISO8601DateFormatter()
        ohne.formatOptions = [.withInternetDateTime]
        return ohne.date(from: iso)
    }

    // Spot-Chat der Session (scope "spot:<name>") — bei Age-Gate (social_allowed=false) aus.
    @ToolbarContentBuilder private var spotChatItem: some ToolbarContent {
        if let sp = session?.place_name, !sp.isEmpty, store.profile?.social_allowed != false {
            ToolbarItem(placement: .topBarTrailing) {
                NavigationLink { ChatRoomView(scope: "spot:\(sp)", title: sp) } label: {
                    Image(systemName: "bubble.left.and.bubble.right")
                }
            }
        }
    }

    // Zum Spot: Sessions aller Nutzer dort UND die Spot-Beschreibungen (Wunsch Jan, 24.08. —
    // im Web steht der Knopf neben dem Spot-Chat). Kein Age-Gate: das ist keine Unterhaltung.
    @ToolbarContentBuilder private var spotSessionsItem: some ToolbarContent {
        if let sp = session?.place_name, !sp.isEmpty {
            ToolbarItem(placement: .topBarTrailing) {
                NavigationLink { SpotSessionsView(spot: sp, vorgegebeneSpotId: session?.spot_id) } label: {
                    Image(systemName: "mappin.and.ellipse")
                }
            }
        }
    }

    // Trimmen/Löschen sind selten gebraucht -> nicht mehr oben, sondern unten im Body.
    @ToolbarContentBuilder private var ownerToolbarItems: some ToolbarContent {
        if session?.owned == true {
            if session?.analysis?.track_geojson != nil {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showShare = true } label: { Image(systemName: "square.and.arrow.up") }
                }
            }
            // Öffentlicher Teilen-Link (Besitzer): Link-Icon -> Sheet mit Erklärung + Kopieren.
            ToolbarItem(placement: .topBarTrailing) {
                Button { openShareLink() } label: { Image(systemName: "link") }
            }
            // Pump-Label-Ansicht mobil vorerst ausgeblendet (Jan: „machen wir andermal").
            // Code (LabelingView) bleibt bestehen — nur der Toolbar-Button ist deaktiviert.
            if false {
                ToolbarItem(placement: .topBarTrailing) {
                    NavigationLink { LabelingView(id: id) } label: { Image(systemName: "tag") }
                }
            }
        }
    }

    private func openShareLink() {
        showLink = true; linkCopied = false
        if shareUrl == nil { Task { shareUrl = try? await Api.createShareLink(sid) } }
    }

    @ViewBuilder private var deleteDialogActions: some View {
        Button(Loc.t("common.delete", lang), role: .destructive) {
            Task { try? await Api.deleteSession(sid); dismiss() }
        }
        Button(Loc.t("common.cancel", lang), role: .cancel) {}
    }

    @ViewBuilder private var shareSheet: some View {
        if let s = session {
            ShareCardView(session: s, lang: lang, initialHighlight: selectedRun ?? -1)
        }
    }

    // 4a: eigene In-Progress-Session (recording/live) -> still nachpollen. Der GET triggert
    // server-seitig die gps_only-Vorabanalyse; sobald sie/der fertige Upload da ist,
    // aktualisiert sich das Detail (Track/Läufe/Pumps) seamless. Stoppt bei anderem Status.
    private func pollWhileLive() async {
        guard session?.owned == true,
              let st = session?.status, st == "recording" || st == "live" || st == "complete" else { return }
        // „complete“ dazu (25.12.2026, wie Web): getrennte Teile werden im Hintergrund ausgewertet und stehen bis dahin darauf.
        while !Task.isCancelled {
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            guard let fresh = try? await Api.session(sid), !Task.isCancelled else { continue }
            // Nur Neues uebernehmen (wie Web) — sonst setzt sich die Karte alle paar Sekunden zurueck
            let neu: Bool = fresh.data_version == nil || fresh.data_version != session?.data_version || fresh.status != session?.status
            if neu { session = fresh; SessionCache.store(fresh) }
        }
    }


    /// Hat der Katalog-Eintrag echte Herstellermaße? Einträge ohne stehen mit 0 in Fläche und
    /// Spannweite — die Leistungsrechnung teilt durch die Fläche, das ergäbe NaN-Zahlen. Dann
    /// lieber keine Leistungs-Karte als erfundene Werte.
    /// Watt je Lauf - dieselbe Rechnung wie die PWA (powerFor in SessionDetail.tsx): ohne
    /// Pump-Kadenz kommen pauschal 50 W Traegheitsanteil dazu, mit Kadenz der gerechnete.
    /// nil, wenn Foil-Masse oder Fahrergewicht fehlen -> die Spalte entfaellt dann ganz.
    private func wattFuer(_ s: SessionDetail) -> ((Double?, Double?) -> Int?)? {
        guard let foil = s.foil, hasSpecs(foil), weightKg > 0 else { return nil }
        let dims = FoilPhysics.FoilDims(spanCm: foil.span_cm, areaCm2: foil.area_cm2, thicknessMm: foil.thickness_mm ?? 0)
        let rider = FoilPhysics.RiderParams(riderWeight: weightKg)
        let wind: Bool = s.sport_profil?.gruppe == "wind"
        return { mps, hz in
            guard let mps, mps > 0 else { return nil }
            let pump: FoilPhysics.PumpParams? = (hz ?? 0) > 0 ? FoilPhysics.PumpParams(pumpFreqHz: hz!) : nil
            let r = FoilPhysics.computeFoilPowerAtSpeed(foil: dims, speedKmh: mps * 3.6, rider: rider, pump: pump)
            // Wind (18.11.2026, wie Web): nur Foil-Widerstand, ohne die pauschalen 50 W Pump-Grundaufwand.
            let grund: Double = wind ? 0.0 : 50.0
            return Int((r.dragPower + (pump != nil ? r.inertiaPower : grund)).rounded())
        }
    }

    private func hasSpecs(_ f: Foil) -> Bool {
        f.area_cm2 > 0 && f.span_cm > 0 && (f.thickness_mm ?? 0) > 0
    }

    // Laenge der SAMPLE-Achse in Sekunden — die Basis fuer Zuschnitt/Aussortieren, beides laeuft
    // in Session-ms (aktive Zeit). `ended_at - started_at` ist die WANDUHR-Spanne und bei einer
    // pausierten Aufnahme laenger; damit schnitt der Regler daneben (Befund 10.09.2026).
    private var durSec: Double {
        if let ms = session?.duration_ms, ms > 0 { return Double(ms) / 1000.0 }
        guard let a = session?.startedDate, let b = session?.endedDate, b > a else { return 0 }
        let spanne: Double = b.timeIntervalSince(a)
        let pausenS: Double = Clockmap.pauseVersatzMs(session?.pause_windows, .greatestFiniteMagnitude) / 1000.0
        let ohnePause: Double = spanne - pausenS
        return ohnePause > 0 ? ohnePause : 0
    }

    // Teilen-Link-Sheet (Besitzer): Erklärung + Link + Kopieren + Deaktivieren.
    private var linkSheet: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: 16) {
                Text(Loc.t("share.linkExplain", lang)).font(.callout).foregroundStyle(.secondary)
                Text(shareUrl ?? Loc.t("common.loading", lang))
                    .font(.footnote).foregroundStyle(Color.accentColor)
                    .textSelection(.enabled)
                    .padding(10).frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.12)))
                Button {
                    if let u = shareUrl { UIPasteboard.general.string = u; linkCopied = true }
                } label: {
                    Label(linkCopied ? Loc.t("share.copied", lang) : Loc.t("share.copy", lang), systemImage: "doc.on.doc")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent).controlSize(.large).disabled(shareUrl == nil)
                Button(role: .destructive) {
                    Task { try? await Api.revokeShareLink(sid) }
                    shareUrl = nil; showLink = false
                } label: { Text(Loc.t("share.revoke", lang)) }
                Spacer()
            }
            .padding(20)
            .navigationTitle(Loc.t("share.linkTitle", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) {
                Button(Loc.t("common.close", lang)) { showLink = false }
            } }
        }
    }

    private var trimSheet: some View {
        NavigationStack {
            Form {
                Section(trimLabel("common.start", trimStart)) { Slider(value: $trimStart, in: 0...max(durSec, 1)) }
                Section(trimLabel("common.end", trimEnd)) { Slider(value: $trimEnd, in: 0...max(durSec, 1)) }
                Section {
                    Button(Loc.t("sd.apply", lang)) {
                        let a = min(trimStart, trimEnd), b = max(trimStart, trimEnd)
                        showTrim = false
                        Task { try? await Api.setTrim(sid, startMs: Int(a * 1000), endMs: Int(b * 1000)); await load() }
                    }
                    Button(Loc.t("sd.trimReset", lang), role: .destructive) {
                        showTrim = false
                        Task { try? await Api.setTrim(sid, startMs: nil, endMs: nil); await load() }
                    }
                }
                excludeRangeSection
            }
            .navigationTitle(Loc.t("sd.trim", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button(Loc.t("common.cancel", lang)) { showTrim = false } } }
            .confirmationDialog(Loc.t("sd.excludeRange", lang), isPresented: $confirmExcludeRange, titleVisibility: .visible) {
                excludeRangeDialogActions
            } message: {
                Text(excludeRangeConfirmText)
            }
        }
    }

    // Nutzerbefund: „Beim Trimmen fehlt ein Feedback, bis wohin getrimmt wird — bei den Läufen
    // steht die Ortszeit, beim Trimmen die Zeit ab Sessionbeginn." Deshalb beides nebeneinander:
    // Sekunden ab Start UND die Uhrzeit in der Ortszeit des Spots (wie die Lauf-Zeilen).
    private func trimLabel(_ key: String, _ sec: Double) -> String {
        let base: String = Loc.t(key, lang) + ": " + mmss(sec)
        guard let clock = clockAt(sec) else { return base }
        return base + " · " + clock
    }

    /// Uhrzeit (Spot-Ortszeit) an Sekunde `sec` ab Sessionbeginn; nil, solange nichts geladen ist.
    private func clockAt(_ sec: Double) -> String? {
        guard let s = session, let start = s.startedDate else { return nil }
        // Der Regler steht in Session-Sekunden (aktive Zeit), daneben soll eine UHRZEIT stehen.
        let wanduhr: Double = Clockmap.wanduhrMs(s.pause_windows, sec * 1000.0)
        return hhmmss(start.addingTimeInterval(wanduhr / 1000.0), s.tz)
    }

    // Denselben Bereich AUSSORTIEREN statt zuschneiden (wie TrimPanel in der PWA): nötig, wenn der
    // Störteil mitten in der Aufnahme liegt — der Zuschnitt kann nur Anfang/Ende wegnehmen.
    @ViewBuilder private var excludeRangeSection: some View {
        Section {
            Button(Loc.t("sd.excludeRange", lang)) { confirmExcludeRange = true }
                .disabled(excludeBusy)
            Text(Loc.t("sd.excludeRangeHint", lang)).font(.body).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private var excludeRangeDialogActions: some View {
        Button(Loc.t("sd.excludeRange", lang), role: .destructive) { excludeRangeConfirmed() }
        Button(Loc.t("common.cancel", lang), role: .cancel) {}
    }

    private var excludeRangeConfirmText: String {
        let a: Double = min(trimStart, trimEnd)
        let b: Double = max(trimStart, trimEnd)
        let raw: String = Loc.t("sd.excludeRangeConfirm", lang)
        // Uhrzeiten statt mm:ss — „3:41 bis 7:12" sagt einem im Zweifelsfall gar nichts (wie PWA).
        let from: String = clockAt(a) ?? mmss(a)
        let to: String = clockAt(b) ?? mmss(b)
        return raw
            .replacingOccurrences(of: "{from}", with: from)
            .replacingOccurrences(of: "{to}", with: to)
    }

    private func excludeRangeConfirmed() {
        let a: Double = min(trimStart, trimEnd)
        let b: Double = max(trimStart, trimEnd)
        guard b - a >= 1 else { return }   // Server verlangt >= 1 s
        showTrim = false
        excludeBusy = true
        let startMs: Int = Int(a * 1000)
        let endMs: Int = Int(b * 1000)
        Task {
            do {
                let fresh = try await Api.excludeRange(sid, startMs: startMs, endMs: endMs)
                await applyExcludeResult(fresh)
            } catch {
                await showExcludeError(error)
            }
        }
    }

    private func askExcludeRun(_ i: Int) {
        pendingExcludeRun = i
        confirmExcludeRun = true
    }

    @ViewBuilder private var excludeRunDialogActions: some View {
        Button(Loc.t("sd.excludeRun", lang), role: .destructive) { excludeRunConfirmed() }
        Button(Loc.t("common.cancel", lang), role: .cancel) {}
    }

    private func excludeRunConfirmed() {
        let idx: Int = pendingExcludeRun
        guard idx >= 0 else { return }
        excludeBusy = true
        Task {
            do {
                let fresh = try await Api.excludeRun(sid, runIndex: idx)
                await applyExcludeResult(fresh)
            } catch {
                await showExcludeError(error)
            }
        }
    }

    private func includeExcludedRange(_ i: Int) {
        excludeBusy = true
        Task {
            do {
                let fresh = try await Api.includeRange(sid, rangeIndex: i)
                await applyExcludeResult(fresh)
            } catch {
                await showExcludeError(error)
            }
        }
    }

    /// Antwort der Exclude/Include-Aufrufe ist die KOMPLETTE Session mit frischer Analyse ->
    /// direkt übernehmen (kein zweiter Fetch). Die Lauf-Auswahl passt danach nicht mehr.
    @MainActor private func applyExcludeResult(_ fresh: SessionDetail) {
        session = fresh
        SessionCache.store(fresh)
        selectedRun = nil
        excludeErr = nil
        excludeBusy = false
    }

    @MainActor private func showExcludeError(_ e: Error) {
        excludeErr = Loc.t("sd.excludeFail", lang) + e.localizedDescription
        excludeBusy = false
    }

    private func mmss(_ s: Double) -> String { fmtLaufDauer(s) }

    // In kleine, je einzeln type-gecheckte Helfer zerlegt (früher ein ~200-Zeilen-@ViewBuilder mit
    // >10 direkten Kindern -> Swift-Type-Checker/Archive lief exponentiell/„ewig"; vgl. CompareView).
    // Melden ganz unten, UNTER den Lauf-Statistiken (Jan, 29.07.): erst die Session ansehen, dann
    // urteilen — oben stand es im Weg. Nur bei FREMDEN Sessions; sich selbst zu melden ist sinnlos.
    @ViewBuilder private func reportSection(_ s: SessionDetail) -> some View {
        Divider()
        if s.owned == true {
            classificationPickers(s)
        } else if store.profile?.social_allowed != false {
            // Melden ist eine SOZIALE Funktion und haengt damit am Age-Gate — genauso wie der
            // Spot-Chat weiter oben in dieser Datei. Fuer Konten unter 13 (social_allowed = false)
            // weist der Server den Vote mit 403 ab; die Knoepfe waeren also nicht nur unerlaubt,
            // sondern auch kaputt. Die Klassifikation der EIGENEN Session bleibt erlaubt, die ist
            // nicht sozial.
            SessionReportRow(sessionId: s.id, lang: lang)
        }
    }

    @ViewBuilder private func content(_ s: SessionDetail) -> some View {
        VStack(alignment: .leading, spacing: 16) {
            // Eigene Session laedt noch hoch -> dieselbe Karte wie in Home/Sessions (Jan, 01.09.).
            if s.owned == true, s.status == "recording" || s.status == "live" {
                SessionUploadCard(id: s.id) { await load() }
            }
            nurGpsHinweis(s)
            // Teilen-Link nach dem Zusammenfuehren (PWA 03b0b7da) — ueber der Brett-Frage, weil er
            // sich auf die eben ausgeloeste Aktion bezieht. Keine Warnung: es ist nichts kaputt.
            MergeLinkHinweisView(sessionId: s.id, lang: lang)
            // Handy am Brett? — nur wenn die Erkennung anschlaegt (s. LageAnsicht.swift).
            BrettFrageView(session: s, lang: lang) { await frischLaden() }
            neighborNav
            headerRow(s)
            // Foil + Setup + Gewicht als EINE kompakte Zeile, Aendern im Popup (Jan, 07.10.2026;
            // SetupBearbeiten.swift). Ersetzt foilPicker/setupPickers, die viel Platz brauchten.
            SetupZeile(session: s, lang: lang, kannBearbeiten: s.owned == true) { showSetupEdit = true }
            // Eigene Session: Klassifikation bleibt oben (man ordnet die eigene Fahrt gleich ein).
            // Fremde Session: der MELDE-Knopf steht ganz unten, s. reportSection.
            if s.owned == true { classificationNotice(s) }
            // Zu spaet fuers Performance-Board eingegangen (web PerfFristHinweis, 22.12.2026) — nur Besitzer, ohne Admin-Knopf
            if s.owned == true, s.perf_frist == "zu_spaet" {
                FedHinweis(text: Loc.t("sd.perfZuSpaet", lang).replacingOccurrences(of: "{n}", with: "14"))
            }
            if s.owned == true, let v = s.wind_vorschlag, !windHinweisWeg {
                WindHinweisKasten(vorschlag: v, lang: lang, nimm: { sp in
                    Task { try? await Api.setClassification(sid, sport: sp); await load() }
                }, weg: {
                    windHinweisWeg = true
                    Task { try? await Api.windHinweisWeg(sid) }
                })
            }
            mediaSection(s)
            trackSection(s)
            // Theoretische Leistung rechnet die Pump-Physik — nur, wo gepumpt wird (Profil, 19.10.2026).
            if pumpzahlen, let a = s.analysis, let foil = s.foil, hasSpecs(foil), weightKg > 0 {
                PowerCard(analysis: a, foil: foil, weightKg: weightKg, lang: lang)
            }
            // Lage des Bretts (Handy am Brett) — Zeichnung, Kurven, Kennzahlen; folgt dem Lauf.
            if s.placement == "board" { LageAnsichtView(session: s, run: selectedRun, lang: lang) }
            statsSection(s)
            // Lage je Lauf — eigene kleine Tabelle unter der grossen (wie PWA).
            LageJeLaufTabelle(session: s, lang: lang, ausgewaehlt: $selectedRun)
            // Kommentare (PWA SessionKommentare, 02.11.2026) — vor den Werkzeugen und Melde-Knoepfen.
            if kommentareSichtbar { kommentareKarte(s) }
            teileZeilen(s)
            bottomActions(s)
            reportSection(s)
            // Ganz unten: aus welchen Aufnahmen die Fahrt besteht (web 576e3861a, iOS 19.12.2026).
            aufnahmenHinweis(s)
        }
        .padding()
    }

    /// Datenquelle, Trennung und Zusammenfuehrung untereinander (eigener Baustein: hoechstens zehn Kinder je Builder).
    @ViewBuilder private func teileZeilen(_ s: SessionDetail) -> some View {
        quelleZeile(s)
        trennungZeile(s)
        unmergeRow(s)
        if let f = werkzeugFehler { Text(f).font(.callout).foregroundStyle(.red) }
    }

    /// Garmin Connect | Pumpfoil-App (web gv.*, 09.12.2026), nur wenn sich die Auswertungen unterscheiden.
    @ViewBuilder private func quelleZeile(_ s: SessionDetail) -> some View {
        if let g = s.garmin_varianten, g.unterschied == true || g.aktiv == "app" {
            VStack(alignment: .leading, spacing: 6) {
                Text(Loc.t("gv.title", lang)).font(.subheadline)
                Picker(Loc.t("gv.title", lang), selection: quelleBindung(g)) {
                    Text(Loc.t("gv.garmin", lang)).tag("garmin")
                    Text(Loc.t("gv.app", lang)).tag("app")
                }
                .pickerStyle(.segmented).disabled(quelleBusy)
                if g.netz == "app" {
                    Text(Loc.t("gv.hint", lang)).font(.caption).foregroundStyle(.secondary)
                    if let u = URL(string: Api.baseURL + "/nerd-analysen-9") { Link(Loc.t("gv.why", lang), destination: u).font(.caption) }
                }
            }
            .padding(12)
            .background(Color.secondary.opacity(0.08), in: RoundedRectangle(cornerRadius: 12))
        }
    }

    /// Gezeigt wird die eigene Aufnahme statt der Garmin-Session: ihre Zeitachse ist eine andere als die der Session, an der
    /// Zuschneiden, Trennen, Kuerzen und Aussortieren arbeiten — die gibt es deshalb nur in der Garmin-Fassung.
    private func fremdeZeitachse(_ s: SessionDetail) -> Bool { s.garmin_varianten?.aktiv == "app" }

    private func quelleBindung(_ g: GarminVarianten) -> Binding<String> {
        Binding(get: { g.aktiv ?? "garmin" }, set: { (neu: String) in quelleWechseln(neu == "app") })
    }

    private func quelleWechseln(_ app: Bool) {
        quelleBusy = true
        Task {
            if let frisch = try? await Api.session(sid, quelleApp: app), frisch.id == sid {
                selectedRun = nil
                hervor = nil
                session = frisch
                // Carves und Punktzeiten gehoeren zur Spur der Garmin-Fassung
                carve = nil
                trackZeiten = nil
                if !app {
                    SessionCache.store(frisch)
                    carve = try? await Api.sessionCarves(sid)
                    trackZeiten = try? await Api.sessionTrackTimes(sid)
                }
            }
            quelleBusy = false
        }
    }

    /// „Teil einer getrennten Aufnahme: Teil 1 · Teil 2" mit Links und „Trennung aufheben" (web split.*).
    @ViewBuilder private func trennungZeile(_ s: SessionDetail) -> some View {
        if s.owned == true, s.split_from != nil {
            VStack(alignment: .leading, spacing: 6) {
                Text(Loc.t("split.info", lang)).font(.caption).foregroundStyle(.secondary)
                FoilerFliessReihe(abstand: 8) {
                    ForEach(Array((s.split_teile ?? []).enumerated()), id: \.offset) { i, pid in teilKnopf(i, pid, s.id) }
                }
                Button(Loc.t(trennungBusy ? "common.loading" : "split.undo", lang), role: .destructive) { trennungFrage = true }
                    .font(.caption).buttonStyle(.borderless).disabled(trennungBusy)
            }
            .confirmationDialog(Loc.t("split.undoConfirm", lang), isPresented: $trennungFrage, titleVisibility: .visible) {
                Button(Loc.t("split.undo", lang), role: .destructive) { trennungAufheben() }
                Button(Loc.t("common.cancel", lang), role: .cancel) {}
            }
        }
    }

    private func teilKnopf(_ i: Int, _ pid: Int, _ hier: Int) -> some View {
        Button(Loc.t("split.part", lang).replacingOccurrences(of: "{n}", with: String(i + 1))) { showSession(pid) }
            .buttonStyle(.bordered).controlSize(.small).disabled(pid == hier)
    }

    private func trennungAufheben() {
        trennungBusy = true
        werkzeugFehler = nil
        Task {
            do {
                let neu: Int = try await Api.unsplitSession(sid)
                trennungBusy = false
                showSession(neu)
            } catch {
                werkzeugFehler = error.localizedDescription
                trennungBusy = false
            }
        }
    }

    // MARK: Einen Lauf kuerzen (web LaufKuerzen.tsx)

    private func kuerzenOeffnen(_ i: Int) {
        guard let segs = session?.analysis?.segments, segs.indices.contains(i),
              let a = segs[i].t_start_session_ms, let b = segs[i].t_end_session_ms, b > a else { return }
        kuerzen = LaufKuerzenSheet.Ziel(id: i, vonMs: a, bisMs: b)
    }

    @ViewBuilder private func kuerzenSheet(_ z: LaufKuerzenSheet.Ziel) -> some View {
        if let s = session, let t = s.analysis?.track_geojson {
            LaufKuerzenSheet(sessionId: s.id, ziel: z, zeiten: punktZeiten(s, t.geometry.coordinates.count),
                             tempo: t.properties?.speeds_mps ?? [], puls: t.properties?.hr ?? [], lang: lang) { frisch in
                applyExcludeResult(frisch)
            }
        }
    }

    // Aufnahmen dieser Fahrt (web 576e3861a, iOS 19.12.2026): welche es gibt, welche angezeigt wird und welche im Netz
    // zaehlt — nur bei mehr als einer. Umgeschaltet wird oben in `quelleZeile`.
    @ViewBuilder private func aufnahmenHinweis(_ s: SessionDetail) -> some View {
        if let liste = s.aufnahmen, liste.count > 1 {
            VStack(alignment: .leading, spacing: 6) {
                Divider()
                Text(aufnahmenText(liste))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    // Satz vorab als String (nicht im ViewBuilder verketten): „Aufnahmen dieser Fahrt: A · B (angezeigt, zaehlt im Netz)".
    private func aufnahmenText(_ liste: [SessionAufnahme]) -> String {
        let teile: [String] = liste.map { aufnahmeTeil($0) }
        var satz: String = Loc.t("au.title", lang) + " " + teile.joined(separator: " · ")
        let keineImNetz: Bool = !liste.contains { $0.netz == true }
        if keineImNetz { satz += " — " + Loc.t("au.nichtNetz", lang) }
        return satz
    }

    private func aufnahmeTeil(_ a: SessionAufnahme) -> String {
        let art: String = a.art ?? "app"
        // Kontoverknuepfung: der Dienst steht schon als Name in `quelle` (Suunto, Polar, …), kein Text dafuer.
        var name: String = art == "verknuepfung" ? (a.quelle ?? "") : Loc.t("au.\(art)", lang)
        if let g = a.geraet, !g.isEmpty { name += " · " + g }
        var zusatz: [String] = []
        if a.angezeigt == true { zusatz.append(Loc.t("au.shown", lang)) }
        if a.netz == true { zusatz.append(Loc.t("au.netz", lang)) }
        if !zusatz.isEmpty { name += " (" + zusatz.joined(separator: ", ") + ")" }
        return name
    }

    // Nur-GPS-Auswertung: OHNE diesen Satz sucht man die fehlenden Pumps in der Erkennung,
    // obwohl gar keine (brauchbaren) Beschleunigungsdaten in der Aufnahme sind. Stand bisher nur
    // in der PWA. Zwei Faelle: gar kein Accel — oder zu niedrig getaktet (FR55 & Co.).
    @ViewBuilder private func nurGpsHinweis(_ s: SessionDetail) -> some View {
        // Die eingefrorene Ortung trifft auch Aufnahmen MIT Accel (detection == "model") —
        // deshalb hier zusaetzlich zum Nur-GPS-Fall pruefen, sonst bliebe genau der gemeldete
        // Fall vom 03.09. stumm.
        // Der Satz zur eingefrorenen Ortung behauptet „no distance, no speed and no runs" — er
        // gilt deshalb nur ohne erkannte Laeufe (18.09.2026, gemeldet von einem Fahrer mit
        // 15 Laeufen in der Session). `gps_frozen_share` rechnet ueber die GANZE Aufnahme samt
        // Pausen; wer viel steht, reisst die Schwelle, obwohl die Ortung waehrend der Fahrt
        // sauber misst.
        let ohneLaeufe = (s.analysis?.segments ?? []).isEmpty
        if let m = s.analysis?.metrics,
           // Am Brett KEIN Nur-GPS-Hinweis (Jan, 03.10.2026) — dort ist die GPS-Erkennung gewollt.
           (m.detection == "gps_only" && !istSeil && m.model_skipped != "board") || (m.gps_frozen == true && ohneLaeufe),
           s.status != "live" {
            Text(nurGpsText(m, ohneLaeufe: ohneLaeufe))
                .font(.subheadline)
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.orange.opacity(0.12))
                .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }

    private func nurGpsText(_ m: Metrics, ohneLaeufe: Bool) -> String {
        // Eingefrorene Ortung zuerst: sie erklaert „keine Strecke, keine Laeufe" viel genauer
        // als der allgemeine Nur-GPS-Hinweis (Fall vom 03.09.) — aber nur, wenn wirklich keine
        // Laeufe herauskamen; sonst behauptet der Satz etwas, das man daneben widerlegt sieht.
        if m.gps_frozen == true && ohneLaeufe { return Loc.t("sd.gpsFrozen", lang) }
        // Sensor pausiert (Rate ok, aber zu wenig Foil-Zeit abgedeckt) — wie PWA lowCoverageWarning.
        if let hz = m.accel_abdeckung?.hz, let anteil = m.accel_abdeckung?.anteil, anteil < 0.9 {
            return Loc.t("sd.lowCoverageWarning", lang)
                .replacingOccurrences(of: "{hz}", with: String(Int(hz.rounded())))
                .replacingOccurrences(of: "{pct}", with: String(Int((anteil * 100).rounded())))
        }
        if let hz = m.accel_hz_effective, hz > 0 {
            return Loc.t("sd.lowRateWarning", lang)
                .replacingOccurrences(of: "{hz}", with: String(Int(hz.rounded())))
        }
        return Loc.t("sd.gpsWarning", lang)
    }

    // Selten gebrauchte Aktionen ganz unten (wie PWA): Übertragen · Trimmen · Löschen.
    // Regler auf den gespeicherten Zuschnitt setzen (wie die PWA), sonst auf die volle Dauer.
    private func presetTrimSliders(_ s: SessionDetail) {
        let a: Double = Double(s.trim_start_ms ?? 0) / 1000.0
        let b: Double = Double(s.trim_end_ms ?? Int(durSec * 1000)) / 1000.0
        trimStart = min(max(a, 0), durSec)
        trimEnd = min(max(b, 0), durSec)
    }

    @ViewBuilder private func bottomActions(_ s: SessionDetail) -> some View {
        if s.owned == true {
            VStack(alignment: .leading, spacing: 10) {
                Divider()
                TransferPickerView(sessionId: s.id)
                // „Ort verbergen" fuer DIESE Aufnahme — eine Entscheidung ueber die Aufnahme, keine
                // Anzeige-Einstellung. Danach frisch laden: die Karte springt nach Point Nemo,
                // auch fuer einen selbst (Jan, 25.09.2026).
                OrtSchalterView(session: s, lang: lang) { await frischLaden() }
                BrettSchalterView(session: s, lang: lang) { await frischLaden() }
                HStack(spacing: 10) {
                    if durSec > 1 && !fremdeZeitachse(s) {
                        Button { presetTrimSliders(s); showTrim = true } label: {
                            Label(Loc.t("sd.trim", lang), systemImage: "scissors")
                        }.buttonStyle(.bordered)
                        Button { trennen = true } label: {
                            Label(Loc.t("split.button", lang), systemImage: "rectangle.split.2x1")
                        }.buttonStyle(.bordered)
                    }
                    Spacer(minLength: 0)
                    Button(role: .destructive) { confirmDelete = true } label: {
                        Label(Loc.t("common.delete", lang), systemImage: "trash")
                    }.buttonStyle(.bordered).tint(.red)
                }
            }
            .sheet(isPresented: $trennen) {
                SessionTrennenSheet(session: s, dauerS: durSec, lang: lang) { ids in
                    if let erste = ids.first { showSession(erste) }
                }
            }
            .sheet(item: $kuerzen) { z in kuerzenSheet(z) }
        }
    }

    // Vor/Zurück zu Nachbar-Sessions (wie Web).
    @ViewBuilder private var neighborNav: some View {
        if let nb = neighbors, nb.older != nil || nb.newer != nil {
            HStack {
                neighborButton(Loc.t("sd.older", lang), target: nb.older)
                Spacer()
                neighborButton(Loc.t("sd.newer", lang), target: nb.newer)
            }
            .font(.subheadline)
        }
    }

    @ViewBuilder private func neighborButton(_ title: String, target: Int?) -> some View {
        if let target {
            Button(title) { showSession(target) }
        } else {
            Text(title).foregroundStyle(.tertiary)
        }
    }

    /// Angezeigte Session austauschen (kein Push!). Der Zustand der alten muss weg, sonst blitzt sie
    /// in der neuen kurz auf; `.task(id: sid)` laedt anschliessend neu.
    private func showSession(_ newId: Int) {
        session = nil; carve = nil; trackZeiten = nil; neighbors = nil; attempts = nil
        photos = []; videos = []
        selectedRun = nil; lightbox = nil
        perfPunkte = nil
        hervor = nil
        werkzeugFehler = nil
        if perfWahl != nil { perfWahl = nil; eventKat = "" }
        shareUrl = nil; linkCopied = false; showLink = false
        appealOpen = false; appealDraft = ""; classErr = nil
        error = nil; loading = true
        shownId = newId
    }

    // Kopf PLATZSPAREND (Jan, 07.10.2026): neben dem Profilbild nur Datum, Besitzer, Spot; darunter
    // ueber die VOLLE Breite (ab ganz links) Zeit + Dauer + Uhr in einer Zeile, solange es passt, und
    // der Bildtext fett in einer eigenen Zeile — nur wenn es einen gibt. „Bildtext bearbeiten" ist in
    // das Setup-Popup gewandert (SetupBearbeiten.swift).
    private func headerRow(_ s: SessionDetail) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .top, spacing: 10) {
                AvatarView(name: s.owner_name, url: Api.mediaURL(s.owner_avatar_url), size: 44, userId: s.owner_id)
                headerMeta(s)
                Spacer()
                likeSpalte(s)
            }
            zeitUndUhr(s)
            if !caption.isEmpty { Text(caption).font(.body).bold() }
        }
    }

    // Jede Kopfzeile ein eigener kleiner Ausdruck: acht Optional-Zweige in EINEM VStack waren der
    // zweitteuerste Ausdruck der Ansicht.
    private func headerMeta(_ s: SessionDetail) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(dateText(s)).font(.title2).bold()
            ownerLine(s)
            sportBadge(s)
            placeLine(s)
            waterLine(s)
        }
    }

    // Zeit/Dauer und Uhr nebeneinander, solange es passt; sonst untereinander.
    private func zeitUndUhr(_ s: SessionDetail) -> some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 8) { timeLine(s); deviceLine(s) }
            VStack(alignment: .leading, spacing: 4) { timeLine(s); deviceLine(s) }
        }
    }

    @ViewBuilder private func ownerLine(_ s: SessionDetail) -> some View {
        if s.owned != true, let on = s.owner_name, !on.isEmpty {
            Text(on).font(.body).foregroundStyle(Color.accentColor)
        }
    }

    // Sportart-Badge ganz oben, fuer alle (Jan, 20.10.2026: „auch den owner dann halt doppelt"),
    // orange wie in der PWA; nur wenn die Session nicht Pumpfoil ist oder offen.
    @ViewBuilder private func sportBadge(_ s: SessionDetail) -> some View {
        let text: String? = s.needs_classification == true ? Loc.t("cls.needsBadge", lang)
            : isClassified(sportClass: s.sport_class, dataQuality: s.data_quality)
                ? Loc.t(classLabelKey(sportClass: s.sport_class, dataQuality: s.data_quality), lang) : nil
        if let text {
            Text(text).font(.subheadline)
                .padding(.horizontal, 8).padding(.vertical, 2)
                .background(Color.orange.opacity(0.2)).foregroundStyle(.orange)
                .clipShape(RoundedRectangle(cornerRadius: 4))
        }
    }

    @ViewBuilder private func placeLine(_ s: SessionDetail) -> some View {
        if let p = s.place_name, !p.isEmpty {
            Label(p, systemImage: "mappin.and.ellipse").font(.body).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private func waterLine(_ s: SessionDetail) -> some View {
        if let w = s.place_water, !w.isEmpty, w != s.place_name {
            Text(w).font(.body).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private func timeLine(_ s: SessionDetail) -> some View {
        if let tr = timeRangeText(s) {
            Text(tr).font(.body).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder private func deviceLine(_ s: SessionDetail) -> some View {
        if let dl = s.device_label, !dl.isEmpty {
            // Am Brett sagt das Abzeichen es mit — wie die PWA (lib/deviceLabel.ts).
            let amBrett: Bool = s.placement == "board"
            // Dasselbe Abzeichen wie auf den Karten (SessionsView.geraeteAbzeichen).
            geraeteAbzeichen(amBrett ? "\(dl) · \(Loc.t("session.onBoard", lang))" : dl, amBrett: amBrett, schrift: .body)
        }
    }

    // Herz: auf der EIGENEN Session zeigt es, wer geliked hat, statt sich selbst zu liken (web 689317cdf, iOS 19.12.2026 —
    // vorher eigener „Wer hat geliked"-Knopf darunter, entfaellt). Fremde Sessions: Herz = liken, nur die Zahl.
    // Daneben die Zahl der Kommentare; ein Tipp oeffnet den Thread (im Web: Sprung zum Abschnitt).
    private func likeSpalte(_ s: SessionDetail) -> some View {
        HStack(spacing: 6) {
            if kommentareSichtbar && s.comments_off != true { kommentarZahlKnopf(s) }
            herzKnopf(s)
        }
    }

    @ViewBuilder private func herzKnopf(_ s: SessionDetail) -> some View {
        if s.owned == true {
            WerHatGeliktKnopf(sessionId: s.id, anzahl: likeCount, liked: liked)
        } else {
            likeButton(s)
        }
    }

    // Kommentare sind sozial: unter 13 (social_allowed = false) gar nicht, und nicht auf geteilten Links ohne Anmeldung.
    private var kommentareSichtbar: Bool { store.profile?.social_allowed != false && store.isLoggedIn }

    private func kommentarZahlKnopf(_ s: SessionDetail) -> some View {
        Button { kommentareOffen = true } label: {
            Label("\(s.comment_count ?? 0)", systemImage: "bubble.left")
        }
        .buttonStyle(.bordered)
        .accessibilityLabel(Loc.t("comments.title", lang))
    }

    private func kommentareKarte(_ s: SessionDetail) -> some View {
        SessionKommentareKarte(sessionId: s.id, owned: s.owned == true, aus: s.comments_off == true,
                               anzahlServer: s.comment_count ?? 0, threadOffen: $kommentareOffen)
    }

    private var kommentarThread: some View {
        ChatRoomView(scope: SessionKommentareKarte.scope(sid), title: Loc.t("comments.title", lang),
                     kommentare: true, inhaber: session?.owned == true)
    }

    private func likeButton(_ s: SessionDetail) -> some View {
        Button { toggleLike(s.id) } label: {
            Label("\(likeCount)", systemImage: liked ? "heart.fill" : "heart")
                .foregroundStyle(liked ? .pink : Color.accentColor)
        }
        .buttonStyle(.bordered)
    }

    // Optimistisch wie in der Liste; bei Fehler auf den vorherigen Stand zurueck.
    private func toggleLike(_ sid: Int) {
        let prev: Bool = liked
        liked.toggle(); likeCount += liked ? 1 : -1
        Task {
            do { let st = try await Api.toggleLike(sid); liked = st.liked; likeCount = st.like_count }
            catch { liked = prev; likeCount += liked ? 1 : -1 }
        }
    }

    // Videos laden; Fallback (alter Server ohne /videos): Legacy-Feld als Einzelvideo.
    private func loadVideos(_ s: SessionDetail) async -> [SessionVideo] {
        if let v = try? await Api.sessionVideos(sid) { return v }
        if let url = s.youtube_url, !url.isEmpty { return [SessionVideo(id: 0, youtube_url: url)] }
        return []
    }

    // Medien als EIN 2-Spalten-Grid (Videos zuerst, dann Fotos) — gleich große 16:9-Kacheln, wie PWA/Android.
    @ViewBuilder private func mediaSection(_ s: SessionDetail) -> some View {
        if gesperrteMedien > 0 {
            Text(Loc.t("sd.blockedMedia", lang).replacingOccurrences(of: "{n}", with: String(gesperrteMedien)))
                .font(.body).foregroundStyle(.secondary)
        }
        if !videos.isEmpty || !photos.isEmpty { mediaGrid(s) }
        if s.owned == true { mediaAddRow(s) }
    }

    private func mediaGrid(_ s: SessionDetail) -> some View {
        let cols: [GridItem] = [GridItem(.flexible(), spacing: 10), GridItem(.flexible(), spacing: 10)]
        let owned: Bool = s.owned == true
        return LazyVGrid(columns: cols, spacing: 10) {
            ForEach(videos) { v in videoTile(v, owned: owned) }
            ForEach(photos) { p in photoTile(p, owned: owned) }
        }
    }

    private func photoTile(_ p: SessionPhoto, owned: Bool) -> some View {
        mediaTile {
            NetzBild(url: Api.mediaURL(p.url)) { stand in
                switch stand {
                case .da(let img): img.resizable().scaledToFill()
                default: Color(.secondarySystemBackground)
                }
            }
        }
        .onTapGesture { lightbox = p }
        .overlay(alignment: .topTrailing) { photoRemoveButton(p, owned: owned) }
    }

    @ViewBuilder private func photoRemoveButton(_ p: SessionPhoto, owned: Bool) -> some View {
        if owned {
            Button { removePhoto(p) } label: { removeBadge }
                .buttonStyle(.plain)
        }
    }

    // Gleiches X-Symbol fuer Foto- und Video-Kachel (vorher zweimal derselbe Ausdruck).
    private var removeBadge: some View {
        Image(systemName: "xmark.circle.fill")
            .font(.title3).foregroundStyle(.white, .black.opacity(0.55))
            .padding(6)
    }

    private func removePhoto(_ p: SessionPhoto) {
        Task {
            try? await Api.deleteSessionPhoto(sid, photoId: p.id)
            photos = (try? await Api.sessionPhotos(sid)) ?? []
        }
    }

    private func removeVideo(_ v: SessionVideo) {
        Task {
            try? await Api.deleteSessionVideo(sid, videoId: v.id)
            videos = (try? await Api.sessionVideos(sid)) ?? []
        }
    }

    private func mediaAddRow(_ s: SessionDetail) -> some View {
        HStack(spacing: 16) {
            photoPickerButton
            linkVideoButton
        }
        .alert(Loc.t("meta.linkVideo", lang), isPresented: $videoDialog) { videoAlertActions(s) }
        .alert(Loc.t("meta.errYoutube", lang), isPresented: $videoErr) {
            Button("OK", role: .cancel) {}
        }
    }

    private var photoPickerButton: some View {
        PhotosPicker(selection: $pickerItem, matching: .images) {
            Label(Loc.t("sd.addPhoto", lang), systemImage: "photo.badge.plus")
        }
        .onChange(of: pickerItem) { item in onPhotoPicked(item) }
    }

    private func onPhotoPicked(_ item: PhotosPickerItem?) {
        Task {
            if let data = try? await item?.loadTransferable(type: Data.self) {
                try? await Api.uploadSessionPhoto(sid, data: downscaleJPEG(data))
                photos = (try? await Api.sessionPhotos(sid)) ?? []
            }
        }
    }

    private var linkVideoButton: some View {
        Button {
            videoUrl = ""; videoErr = false; videoDialog = true
        } label: {
            Label(Loc.t("meta.linkVideo", lang), systemImage: "video.badge.plus")
        }
    }

    @ViewBuilder private func videoAlertActions(_ s: SessionDetail) -> some View {
        TextField(Loc.t("meta.youtubePlaceholder", lang), text: $videoUrl)
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
        Button(Loc.t("common.save", lang)) { addVideo(s) }
        Button(Loc.t("common.cancel", lang), role: .cancel) {}
    }

    // 16:9-Video-Kachel: YouTube-Thumb + Play; Besitzer bekommt ein X zum Entfernen.
    @ViewBuilder private func videoTile(_ v: SessionVideo, owned: Bool) -> some View {
        if let ytId = youtubeId(v.youtube_url), let ytUrl = URL(string: v.youtube_url) {
            Link(destination: ytUrl) { videoTileLabel(ytId) }
                .overlay(alignment: .topTrailing) { videoRemoveButton(v, owned: owned) }
        }
    }

    private func videoTileLabel(_ ytId: String) -> some View {
        let thumb: URL? = URL(string: "\(Api.baseURL)/api/public/video-thumb/\(ytId)")
        return mediaTile {
            NetzBild(url: thumb) { stand in
                switch stand {
                case .da(let img): img.resizable().scaledToFill()
                default: Color(.secondarySystemBackground)
                }
            }
        }
        .overlay {
            Image(systemName: "play.circle.fill")
                .font(.system(size: 40)).foregroundStyle(.white.opacity(0.9))
        }
    }

    @ViewBuilder private func videoRemoveButton(_ v: SessionVideo, owned: Bool) -> some View {
        if owned && v.id > 0 {
            Button { removeVideo(v) } label: { removeBadge }
                .buttonStyle(.plain)
        }
    }

    private func addVideo(_ s: SessionDetail) {
        let u = videoUrl.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !u.isEmpty else { return }
        Task {
            do {
                try await Api.addSessionVideo(sid, youtubeUrl: u)
                videos = await loadVideos(s)
            } catch { videoErr = true }
        }
    }

    // 16:9-Kachel fester Größe (Breite = Grid-Spalte); Inhalt füllt + wird beschnitten.
    private func mediaTile<Content: View>(@ViewBuilder _ content: () -> Content) -> some View {
        Color(.secondarySystemBackground)
            .aspectRatio(16.0 / 9.0, contentMode: .fit)
            .overlay { content() }
            .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    // Schwerste Sektion: viele let-Bindungen/Tupel + Ternär. Als non-builder-Funktion mit guard +
    // AnyView -> der Type-Checker sieht die lets als normale Statements (nicht im Result-Builder).
    // Die Werte stecken zusaetzlich in EINEM typisierten Wert, die Zeilen in eigenen Teil-Views.
    private func trackSection(_ s: SessionDetail) -> some View {
        if istSeil { return AnyView(EmptyView()) }   // Seilspringen: keine Karte, die Tabelle reicht
        // Karte auch OHNE erkannte Laeufe: die PWA zeichnet dann die komplette Spur, Android und
        // iOS blendeten sie ganz aus. Wer prueft, ob seine Uhr ueberhaupt ortet, sah damit NICHTS
        // und hielt die App fuer kaputt (Meldung 04.09.: „Karte sehe ich keine noch").
        // Aufnahme OHNE eine einzige Position: sagen, was passiert ist, statt nichts zu zeigen.
        // Am 07.09.2026 nachgezaehlt: 199 solche Sessions bei 82 Nutzern, und 11 Nutzer haben
        // AUSSCHLIESSLICH solche — sechs davon nach einem einzigen Versuch. Fuer die entscheidet
        // genau diese Seite, ob sie es nochmal probieren. Gleiche Anzeige wie in der PWA.
        if s.analysis != nil, (s.analysis?.track_geojson?.geometry.coordinates.count ?? 0) == 0 {
            return AnyView(
                VStack(alignment: .leading, spacing: 6) {
                    Text(Loc.t("sd.noFix.title", lang)).font(.subheadline.weight(.semibold))
                    Text(Loc.t("sd.noFix.text", lang)).font(.caption)
                }
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.orange.opacity(0.12))
                .clipShape(RoundedRectangle(cornerRadius: 12))
            )
        }
        guard let track = s.analysis?.track_geojson, track.geometry.coordinates.count >= 2
        else { return AnyView(EmptyView()) }
        let segs = s.analysis?.segments ?? []
        let v = trackVals(track)
        return AnyView(VStack(alignment: .leading, spacing: 16) {
            modeRow(s, v)
            smoothingRow(s)
            trackMap(track, segs, v, hoehe: KARTE_HOEHE)   // 2/3 Bildschirmhoehe (Jan, 16.11.2026)
                .overlay(alignment: .topTrailing) { mapFullButton }
                .overlay(alignment: .topLeading) { abspielWerte(track) }
                .id(Self.karteAnker)
            AbspielLeiste(a: abspieler, lang: lang, nurLauf: selectedRun != nil)
            legendRow(v)
            if colorMode == .speed || colorMode == .glides { skalaZeile(v.skala) }
            eventKennzeichen(s)
            selectedRunRow
            kartenListen(s, track)
        }
        .task(id: "\(sid)-\(selectedRun ?? -1)-\(trackZeiten?.count ?? 0)-\(track.geometry.coordinates.count)") { bahnSetzen(s, track) }
        .onDisappear { if !mapFull { abspieler.stopp() } }
        // Modifier INNERHALB des AnyView(...) — trackSection gibt ein AnyView zurueck.
        .fullScreenCover(isPresented: $mapFull) { fullscreenTrackMap(track, segs, v) }
        // Der gemerkte Farbmodus kann in DIESER Session fehlen (Puls ohne Gurt, Carves ohne
        // Accel) — dann gibt es weder Auswahlknopf noch Farben, die Karte waere grau. Zurueck
        // auf Speed, und zwar gemerkt: die PWA macht es genauso.
        .task(id: "\(sid)-\(v.hasHr)-\(v.hasPump)-\(v.hasCarves)-\(gleitMoeglich)-\(colorMode.rawValue)-\(welleOzeanGeladen)") {
            if altGleitSchalter { altGleitSchalter = false; colorMode = .glides }
            if (colorMode == .hr && !v.hasHr) || (colorMode == .pump && (!v.hasPump || !pumpzahlen))
                || (colorMode == .turns && !v.hasCarves) || (colorMode == .glides && !gleitMoeglich) { colorMode = .speed }
            if colorMode == .welle && !welleFarbeMoeglich { colorMode = .speed }
            if colorMode == .optimal && !optimalMoeglich { colorMode = .speed }
        })
    }

    // Alle abgeleiteten Track-Werte explizit typisiert an einer Stelle — vorher ein Dutzend
    // let-Bindungen (inkl. Tupel und ??-Ketten) unmittelbar vor dem ViewBuilder.
    private struct TrackVals {
        let speeds: [Double]
        let hr: [Int?]
        let pumpHz: [Double?]
        let hasHr: Bool
        let hasPump: Bool
        let hasCarves: Bool
        let hrRange: (Int, Int)
        let pumpRange: (Double, Double)
        let carveGMax: Double
        let skala: (Double, Double)
    }

    private func trackVals(_ track: TrackGeo) -> TrackVals {
        let speeds3: [Double] = track.properties?.speeds_mps ?? []
        let smoothed: [Double] = track.properties?.speeds?[String(win)] ?? speeds3
        let speeds: [Double] = (colorMode == .speed || colorMode == .optimal) ? smoothed : speeds3
        let hr: [Int?] = track.properties?.hr ?? []
        let pumpHz: [Double?] = track.properties?.pump_hz ?? []
        let hrVals: [Int] = hr.compactMap { $0 }.filter { $0 > 0 }
        let pumpVals: [Double] = pumpHz.compactMap { $0 }
        let gVals: [Double] = carveGValues()
        return TrackVals(speeds: speeds, hr: hr, pumpHz: pumpHz,
                         hasHr: hr.contains { ($0 ?? 0) > 0 },
                         hasPump: pumpHz.contains { $0 != nil },
                         hasCarves: !((carve?.carves.isEmpty) ?? true),
                         hrRange: (hrVals.min() ?? 0, hrVals.max() ?? 1),
                         pumpRange: (pumpVals.min() ?? 0, pumpVals.max() ?? 1),
                         carveGMax: min(max(0.6, gVals.max() ?? 0.6), 1.0),
                         skala: wirksameSkala(smoothed))
    }

    /// Auto: kleinstes bis groesstes Tempo der Laeufe (bzw. des gewaehlten), auf ganze km/h (web computeAutoRange); sonst die eigene
    /// Skala. Ohne Laeufe die feste aus dem Sportart-Profil.
    private func wirksameSkala(_ tempo: [Double]) -> (Double, Double) {
        if !skalaAuto { return (Double(skalaVon), Double(max(skalaBis, skalaVon + 1))) }
        let segs: [Segment] = session?.analysis?.segments ?? []
        var lo: Double = .greatestFiniteMagnitude
        var hi: Double = -1
        for (r, g) in segs.enumerated() where selectedRun == nil ? !g.istAufstieg : selectedRun == r {
            let a: Int = max(0, g.i_start)
            let b: Int = min(g.i_end, tempo.count - 1)
            if a > b { continue }
            for i in a...b {
                let x: Double = tempo[i] * 3.6
                if x < lo { lo = x }
                if x > hi { hi = x }
            }
        }
        guard hi >= 0 else { return tempoSkala }
        let von: Double = max(0, lo.rounded(.down))
        return (von, max(von + 1, min(50, hi.rounded(.up))))
    }

    private func skalaZeile(_ jetzt: (Double, Double)) -> some View {
        TempoSkalaZeile(auto: $skalaAuto, von: $skalaVon, bis: $skalaBis, aktuell: jetzt, lang: lang) { skalaSpeichern() }
    }

    private func skalaSpeichern() {
        let werte: [String: Any] = ["speed_auto": skalaAuto, "speed_min": skalaVon, "speed_max": skalaBis]
        Task { try? await Api.saveSettings(werte) }
    }

    // MARK: Einfaerbung „vs. Optimal" (web optimalKmh)

    private var optimalMoeglich: Bool {
        guard pumpzahlen, let f = session?.foil else { return false }
        return hasSpecs(f)
    }

    /// Optimales Tempo des Foils beim Gewicht des Fahrers; 0 = (noch) nicht bekannt.
    private var optimalKmh: Double {
        guard optimalMoeglich, let f = session?.foil, weightKg > 0 else { return 0 }
        return FoilPhysics.optimalKmh(spanCm: f.span_cm, areaCm2: f.area_cm2, thicknessMm: f.thickness_mm ?? 0, gewicht: weightKg)
    }

    // MARK: Wiedergabe (web playTimeline)

    /// Gewaehlter Lauf, sonst alle Laeufe nacheinander, ohne Laeufe die ganze Spur.
    private func bahnSetzen(_ s: SessionDetail, _ track: TrackGeo) {
        let n: Int = track.geometry.coordinates.count
        let segs: [Segment] = s.analysis?.segments ?? []
        var idx: [Int] = []
        func dazu(_ g: Segment) {
            let a: Int = max(0, g.i_start)
            let b: Int = min(g.i_end, n - 1)
            if a <= b { idx.append(contentsOf: a...b) }
        }
        if let r = selectedRun, segs.indices.contains(r) { dazu(segs[r]) }
        else if !segs.isEmpty {
            segs.zeitfolge().forEach { dazu(segs[$0]) }
            // Aufstieg und Abfahrt teilen sich am Gipfel Punkte: keinen zweimal
            if segs.contains(where: { $0.istAufstieg }) { idx = Array(Set(idx)).sorted() }
        }
        else { idx = Array(0..<n) }
        abspieler.setze(AbspielBahn(idx: idx, zeiten: punktZeiten(s, n), punkte: track.geometry.coordinates))
    }

    private func abspielWerte(_ track: TrackGeo) -> some View {
        AbspielWerte(a: abspieler, tempoMps: track.properties?.speeds_mps ?? [], puls: track.properties?.hr ?? [],
                     schnee: istSchnee ? carve : nil, lang: lang)
    }

    // MARK: Gleitphasen und Carves als Listen (web 03.10./06.12.2026)

    @ViewBuilder private func kartenListen(_ s: SessionDetail, _ track: TrackGeo) -> some View {
        let gleiten: [GleitEintrag] = pumpzahlen ? gleitEintraege(s) : []
        if !gleiten.isEmpty { gleitListe(s, track, gleiten) }
        let boegen: [CarveEintrag] = carveEintraege(s)
        if !boegen.isEmpty { carveListe(boegen) }
    }

    private struct GleitEintrag { let id: String; let lauf: Int; let i0: Int; let i1: Int; let dauer: Double; let t: Double? }
    private struct CarveEintrag { let id: String; let nr: Int; let lauf: Int?; let grad: Double; let links: Bool; let last: Double }

    private func gleitEintraege(_ s: SessionDetail) -> [GleitEintrag] {
        var r: [GleitEintrag] = []
        for (li, seg) in (s.analysis?.segments ?? []).enumerated() where selectedRun == nil || selectedRun == li {
            for (gi, x) in (seg.glides ?? []).enumerated() where x.count >= 3 {
                r.append(GleitEintrag(id: "g\(li)-\(gi)", lauf: li, i0: Int(x[0]), i1: Int(x[1]), dauer: x[2],
                                      t: x.count > 3 ? x[3] : nil))
            }
        }
        return r
    }

    private func gleitText(_ s: SessionDetail, _ g: GleitEintrag) -> KartenListenEintrag {
        var text: String = "#\(g.lauf + 1)"
        if let t = g.t {
            let wand: Double = Clockmap.wanduhrMs(s.pause_windows, t)
            if s.zeitVerborgen { text += " · " + TimeFmt.relativ(wand) }
            else if let start = s.startedDate { text += " · " + TimeFmt.hhmmss(start.addingTimeInterval(wand / 1000), s.tz) }
        }
        return KartenListenEintrag(id: g.id, text: text, wert: String(format: "%.1f s", g.dauer))
    }

    private func gleitListe(_ s: SessionDetail, _ track: TrackGeo, _ alle: [GleitEintrag]) -> some View {
        // gekuerzt: die laengsten, gezeigt in zeitlicher Folge
        let top: Set<String> = Set(alle.sorted { $0.dauer > $1.dauer }.prefix(KartenListe.kurz).map { $0.id })
        let zeilen: [KartenListenEintrag] = alle.map { gleitText(s, $0) }
        return KartenListe(titel: Loc.t("sd.glides", lang), kurzText: Loc.t("sd.glidesTop", lang), alle: zeilen,
                           kurzListe: zeilen.filter { top.contains($0.id) }, aktiv: hervorAktiv?.id, lang: lang) { id in
            guard let g = alle.first(where: { $0.id == id }) else { return }
            let pts: [[Double]] = track.geometry.coordinates
            let a: Int = min(max(g.i0, 0), pts.count - 1)
            let b: Int = min(max(g.i1, a), pts.count - 1)
            let band: [[Double]] = pts[a...b].compactMap { $0.count >= 2 ? [$0[1], $0[0]] : nil }
            hervorheben(KartenHervorhebung(id: g.id, lauf: g.lauf, band: band), .glides)
        }
    }

    private func carveEintraege(_ s: SessionDetail) -> [CarveEintrag] {
        let segs: [Segment] = s.analysis?.segments ?? []
        var r: [CarveEintrag] = []
        for (nr, c) in (carve?.carves ?? []).enumerated() {
            let lauf: Int? = c.i0.flatMap { (i: Int) -> Int? in segs.firstIndex { $0.i_start <= i && i <= $0.i_end } }
            if let sel = selectedRun, sel != lauf { continue }
            let last: Double = c.acc_max ?? c.last_g_max ?? (1 + c.peak_g * c.peak_g).squareRoot()
            r.append(CarveEintrag(id: "c\(nr)", nr: nr, lauf: lauf, grad: abs(c.rot), links: c.dir == "L", last: last))
        }
        return r.sorted { $0.last > $1.last }   // haerteste zuerst
    }

    private func carveListe(_ alle: [CarveEintrag]) -> some View {
        let segs: [Segment] = session?.analysis?.segments ?? []
        let zeilen: [KartenListenEintrag] = alle.map { (c: CarveEintrag) -> KartenListenEintrag in
            let lauf: String = c.lauf.map { "#" + segs.laufNr($0) + " · " } ?? ""
            return KartenListenEintrag(id: c.id, text: lauf + (c.links ? "↺ " : "↻ ") + "\(Int(c.grad.rounded()))°",
                                       wert: String(format: "%.2f g", c.last))
        }
        return KartenListe(titel: carveModusText, kurzText: Loc.t("sd.swTop", lang), alle: zeilen,
                           kurzListe: Array(zeilen.prefix(KartenListe.kurz)), aktiv: hervorAktiv?.id, lang: lang) { id in
            guard let c = alle.first(where: { $0.id == id }), let boegen = carve?.arcs, boegen.indices.contains(c.nr) else { return }
            hervorheben(KartenHervorhebung(id: c.id, lauf: c.lauf, band: boegen[c.nr].filter { $0.count >= 2 }), .turns)
        }
    }

    /// Nochmal tippen nimmt die Auswahl zurueck (der Lauf bleibt gewaehlt, wie im Web).
    private func hervorheben(_ h: KartenHervorhebung, _ farbe: TrackColorMode) {
        if hervorAktiv?.id == h.id { hervor = nil; return }
        colorMode = farbe
        if let l = h.lauf, selectedRun != l { selectedRun = l }
        hervor = h
        perfScroll += 1   // Karte ins Bild rollen
    }

    /// Gilt nur, solange kein anderer Lauf gewaehlt wurde.
    private var hervorAktiv: KartenHervorhebung? {
        guard let h = hervor else { return nil }
        return selectedRun == nil || h.lauf == nil || selectedRun == h.lauf ? h : nil
    }

    private func carveGValues() -> [Double] {
        let base: [Double] = carve?.g ?? []
        let fromArcs: [Double] = carve?.arcs.flatMap { $0 }.compactMap { $0.count > 2 ? $0[2] : nil } ?? []
        return base + fromArcs
    }

    // Farbmodus (Speed/Puls/Pump/Carves) ALLEIN in der ersten Zeile, damit die Beschriftungen
    // lesbar bleiben — vorher teilten sie sich die Zeile mit zwei Schaltern und wurden zu „S… P…"
    // (Jan, 07.10.2026). Die Schalter stehen jetzt rechtsbuendig in der Zeile darunter.
    @ViewBuilder private func modeRow(_ s: SessionDetail, _ v: TrackVals) -> some View {
        if farbWahl(v).count > 4 { FarbKnoepfe(wahl: farbWahl(v), aktiv: $colorMode) }
        else if farbWahl(v).count > 1 { colorModePicker(v) }
        if karteGanzMoeglich {
            Picker("", selection: $ganzeFahrt) {
                Text(Loc.t(ohneFoil ? "sd.rides" : "sd.mapOnFoil", lang)).tag(false)
                Text(Loc.t("sd.mapWhole", lang)).tag(true)
            }
            .pickerStyle(.segmented)
        }
    }

    // Schalter fuer Pump-Marker und Startversuche (rechtsbuendig in der Glaettungs-Zeile).
    /// Gleitmodus nur, wenn die Session Gleitphasen HAT (22.10.2026): `showGlides` ist gemerkt (AppStorage), der
    /// Schalter erscheint aber nur mit Gleitphasen — sonst war die Spur ganz grau und nicht abschaltbar.
    private var hatGleitphasen: Bool {
        let segs: [Segment] = session?.analysis?.segments ?? []
        return segs.contains(where: { !($0.glides ?? []).isEmpty })
    }
    /// SUP: keine Gleitphasen (Pumpfoil-Begriff, Jan 20.10.2026).
    private var gleitMoeglich: Bool { pumpzahlen && session?.sport_class != "sup_paddle" && hatGleitphasen }

    @ViewBuilder private func kartenSchalter(_ s: SessionDetail) -> some View {
        // Nur wenn es wirklich Pumps/Schlaege zu zeichnen gibt (web 44db57d8, 28.11.2026): ohne Bewegungsdaten (GPS only)
        // erkennen wir keine, der Schalter haette nichts geschaltet. SUP: Paddelschlaege statt Pumps (auch ohne Foil).
        if pumpSchalterSinnvoll(s) {
            Toggle(Loc.t(schlagSport ? "sd.strokes" : "sd.markerShort", lang), isOn: $showPumps).font(.caption).fixedSize()
        }
        ebenenSchalter
        // Sprint-Ebene (s. sprintEbene): je Kategorie ein Schalter wie die Pumps, nur einer zugleich, an in Fuchsia.
        ForEach(Self.sprintEbenen, id: \.self) { kz in
            if !sprintJeLauf(s, kz).isEmpty { sprintEbeneSchalter(kz) }
        }
        // Nur zeigen, wenn es etwas zu zeigen gibt: `nil` = noch nicht geholt (dann darf
        // der Schalter stehen, sonst koennte man ihn nie einschalten), leer = keine.
        // Startversuche gibt es nur beim Pumpen — bei Wind (Profil ohne Pump-Zahlen) kein Schalter, wie im Web.
        if pumpzahlen && (attempts == nil || !(attempts?.isEmpty ?? true)) {
            Toggle(Loc.t("sd.showAttempts", lang), isOn: $showAttempts).font(.caption).fixedSize()
        }
    }

    private var schlagSport: Bool { session?.sport_class == "sup_paddle" || session?.sport_class == "sup" }

    private func pumpSchalterSinnvoll(_ s: SessionDetail) -> Bool {
        if schlagSport { return !(paddel?.schlag_pkt ?? []).isEmpty }
        let segs: [Segment] = s.analysis?.segments ?? []
        return pumpzahlen && segs.contains(where: { !($0.pump_idx ?? []).isEmpty })
    }

    // MARK: Surffoil (Welle) + Ebenen-Schalter (web b98a2783, faf3261c, 63fdd188, daa563cf, e958a7b4; 28.11.2026)

    /// Ebenen ein/aus wie die Pumps, jeweils nur, wenn es die Ebene gibt. Das Wellen-Band entfaellt im Farbmodus Welle
    /// (dort ist die Welle schon die Faerbung).
    @ViewBuilder private var ebenenSchalter: some View {
        if wellenEbeneDa && colorMode != .welle {
            Toggle(Loc.t("sd.waves", lang), isOn: $showWellen).font(.caption).fixedSize()
        }
        if !(welleOzean?.kurven_liste ?? []).isEmpty {
            Toggle(Loc.t("sd.waveTurns", lang), isOn: $showKurven).font(.caption).fixedSize()
        }
        if !(manoever?.items ?? []).isEmpty {
            Toggle(manoeverLabel, isOn: $showManoever).font(.caption).fixedSize()
        }
        if !(paddel?.versuche ?? []).isEmpty {
            Toggle(Loc.t("sd.attempts", lang), isOn: $showPaddel).font(.caption).fixedSize()
        }
    }

    private var manoeverLabel: String { Loc.t("sd.tacks", lang) + "/" + Loc.t("sd.jibes", lang) }

    /// Wake thief: Linien vom Server; Surffoil: Linien oder Zeitfenster der erkannten Wellen.
    private var wellenEbeneDa: Bool {
        !(wellePumpen?.linien ?? []).isEmpty || !(welleOzean?.linien ?? []).isEmpty || hatWellenFenster
    }

    /// Zeitfenster [t0, t0 + dauer] der erkannten Wellen in Session-ms.
    private var wellenFenster: [(Double, Double)] {
        let w: [OzeanWelle] = welleOzean?.wellen ?? []
        return w.map { (x: OzeanWelle) -> (Double, Double) in (x.t0_ms, x.t0_ms + x.dauer_s * 1000) }
    }

    private var hatWellenFenster: Bool { !(welleOzean?.wellen ?? []).isEmpty }

    /// Farbmodus Welle nur bei Surffoil; erst wenn feststeht, dass es keine Wellen gibt, zurueck auf Tempo (web faf3261c).
    private var welleFarbeMoeglich: Bool {
        guard session?.sport_class == "surf_wave" else { return false }
        return !welleOzeanGeladen || hatWellenFenster
    }

    /// Spurindex, dessen Zeit `ms` am naechsten liegt (web msZuIdx); `zeiten` aufsteigend.
    private static func msZuIdx(_ ms: Double, _ zeiten: [Double]) -> Int {
        guard !zeiten.isEmpty else { return 0 }
        var lo: Int = 0
        var hi: Int = zeiten.count - 1
        while lo < hi {
            let m: Int = (lo + hi) / 2
            if zeiten[m] < ms { lo = m + 1 } else { hi = m }
        }
        if lo > 0 && ms - zeiten[lo - 1] < zeiten[lo] - ms { return lo - 1 }
        return lo
    }

    /// Zeitfenster des gewaehlten Laufs (Spurzeit am ersten/letzten Punkt), ohne Auswahl alles.
    private func laufZeitfenster(_ s: SessionDetail, _ zeiten: [Double]) -> (Double, Double) {
        let segs: [Segment] = s.analysis?.segments ?? []
        guard let sel = selectedRun, segs.indices.contains(sel), !zeiten.isEmpty else {
            return (-Double.greatestFiniteMagnitude, Double.greatestFiniteMagnitude)
        }
        let a: Int = min(max(segs[sel].i_start, 0), zeiten.count - 1)
        let b: Int = min(max(segs[sel].i_end, 0), zeiten.count - 1)
        return (zeiten[a], zeiten[b])
    }

    /// Wellen-Band [lon,lat] HINTER der Faerbung (web 63fdd188/e958a7b4): Wake thief aus den Linien (ohne Zeit, nur bei
    /// allen Laeufen), Surffoil aus der gezeichneten Spur ueber die Zeitfenster, beim gewaehlten Lauf nur dessen Anteil.
    private func wellenBaender(_ track: TrackGeo) -> [[[Double]]] {
        guard showWellen, colorMode != .welle, let s = session else { return [] }
        let wp: [[[Double]]] = wellePumpen?.linien ?? []
        if !wp.isEmpty {
            guard selectedRun == nil else { return [] }
            return wp.map { (ln: [[Double]]) -> [[Double]] in ln.compactMap { $0.count >= 2 ? [$0[1], $0[0]] : nil } }
        }
        let fenster: [(Double, Double)] = wellenFenster
        let pts: [[Double]] = track.geometry.coordinates
        guard !fenster.isEmpty, !pts.isEmpty else { return [] }
        let zeiten: [Double] = Array(punktZeiten(s, pts.count).prefix(pts.count))
        guard !zeiten.isEmpty else { return [] }
        let lauf: (Double, Double) = laufZeitfenster(s, zeiten)
        var out: [[[Double]]] = []
        for f in fenster {
            let a: Double = max(f.0, lauf.0)
            let b: Double = min(f.1, lauf.1)
            guard b > a else { continue }
            let i0: Int = Self.msZuIdx(a, zeiten)
            let i1: Int = Self.msZuIdx(b, zeiten)
            if i1 > i0 { out.append(Array(pts[i0...i1])) }
        }
        return out
    }

    /// Kurven-Marker auf dem Spurpunkt zur Zeit t_ms (web e958a7b4), beim gewaehlten Lauf nur die in seinem Zeitfenster.
    private func wellenKurvenMarken(_ track: TrackGeo) -> [WellenKurvenMarke] {
        guard showKurven, let s = session else { return [] }
        let liste: [WellenKurve] = welleOzean?.kurven_liste ?? []
        guard !liste.isEmpty else { return [] }
        let pts: [[Double]] = track.geometry.coordinates
        let zeiten: [Double] = Array(punktZeiten(s, pts.count).prefix(pts.count))
        let lauf: (Double, Double) = laufZeitfenster(s, zeiten)
        var out: [WellenKurvenMarke] = []
        for k in liste where k.t_ms >= lauf.0 && k.t_ms <= lauf.1 {
            var lat: Double = k.lat
            var lon: Double = k.lon
            if !zeiten.isEmpty {
                let p: [Double] = pts[Self.msZuIdx(k.t_ms, zeiten)]
                if p.count >= 2 { lon = p[0]; lat = p[1] }
            }
            out.append(WellenKurvenMarke(lat: lat, lon: lon, typ: k.typ, text: kurvenText(k)))
        }
        return out
    }

    /// „Bottom turn · 95°" (web Tooltip).
    private func kurvenText(_ k: WellenKurve) -> String {
        let key: String = k.typ == "bottom" ? "sd.legBottom" : (k.typ == "cutback" ? "sd.legCutback" : "sd.legTurn")
        guard let w = k.winkel else { return Loc.t(key, lang) }
        return Loc.t(key, lang) + " · " + String(Int(w.rounded())) + "°"
    }

    /// Farbmodus Welle: je Spurpunkt auf der Welle (magenta) oder nicht (orange, Rauspumpen). Leer in anderen Modi.
    private func welleMaske(_ track: TrackGeo) -> [Bool] {
        guard colorMode == .welle, let s = session else { return [] }
        let fenster: [(Double, Double)] = wellenFenster
        let n: Int = track.geometry.coordinates.count
        guard !fenster.isEmpty, n > 0 else { return [] }
        let zeiten: [Double] = punktZeiten(s, n)
        return zeiten.map { (ms: Double) -> Bool in fenster.contains(where: { ms >= $0.0 && ms <= $0.1 }) }
    }

    /// Legende Welle / Pumpen samt Kurven-Farben (web b98a2783).
    private var welleLegende: some View {
        FoilerFliessReihe(abstand: 10) {
            welleLegendePunkt(WellenFarben.welle, "sd.legWave")
            welleLegendePunkt(WellenFarben.pumpRaus, "sd.legPumpOut")
            welleLegendePunkt(WellenFarben.bottom, "sd.legBottom")
            welleLegendePunkt(WellenFarben.cutback, "sd.legCutback")
            welleLegendePunkt(WellenFarben.kurve, "sd.legTurn")
        }
    }

    private func welleLegendePunkt(_ farbe: UIColor, _ key: String) -> some View {
        HStack(spacing: 4) {
            Circle().fill(Color(uiColor: farbe)).frame(width: 10, height: 10)
            Text(Loc.t(key, lang)).font(.caption).foregroundStyle(.secondary)
        }
    }

    private static let sprintEbenen: [String] = ["sprint_60s", "sprint_100m"]

    /// Beschriftung ohne Uebersetzung (Zahl + Einheit): „1 min" bzw. „100 m"; leer fuer keine Kategorie.
    private static func sprintEbeneLabel(_ kz: String) -> String {
        switch kz {
        case "sprint_60s": return "1 min"
        case "sprint_100m": return "100 m"
        default: return ""
        }
    }

    /// Eigene Bindung: an = diese Kategorie, aus = keine (die andere geht damit automatisch aus).
    private func sprintEbeneSchalter(_ kz: String) -> some View {
        let an: Binding<Bool> = Binding(get: { sprintEbene == kz }, set: { sprintEbene = $0 ? kz : "" })
        return Toggle(Self.sprintEbeneLabel(kz), isOn: an).font(.caption).fixedSize().tint(Self.eventRand)
    }

    private func farbWahl(_ v: TrackVals) -> [(TrackColorMode, String)] {
        var r: [(TrackColorMode, String)] = [(.speed, Loc.t("sd.colorSpeed", lang))]
        if optimalMoeglich { r.append((.optimal, Loc.t("sd.colorOptimal", lang))) }
        if v.hasHr { r.append((.hr, Loc.t("sd.colorPuls", lang))) }
        if v.hasPump && pumpzahlen { r.append((.pump, Loc.t("sd.colorPump", lang))) }
        if v.hasCarves { r.append((.turns, carveModusText)) }
        if gleitMoeglich { r.append((.glides, Loc.t("sd.glides", lang))) }
        if hatWellenFenster { r.append((.welle, Loc.t("sd.colorWave", lang))) }
        return r
    }

    // Die .tag()-Aufrufe bleiben ABSICHTLICH direkte Kinder des Pickers.
    private func colorModePicker(_ v: TrackVals) -> some View {
        Picker(Loc.t("sd.coloring", lang), selection: $colorMode) {
            Text(Loc.t("sd.colorSpeed", lang)).tag(TrackColorMode.speed)
            if optimalMoeglich { Text(Loc.t("sd.colorOptimal", lang)).tag(TrackColorMode.optimal) }
            if v.hasHr { Text(Loc.t("sd.colorPuls", lang)).tag(TrackColorMode.hr) }
            if v.hasPump && pumpzahlen { Text(Loc.t("sd.colorPump", lang)).tag(TrackColorMode.pump) }
            if v.hasCarves { Text(carveModusText).tag(TrackColorMode.turns) }
            if gleitMoeglich { Text(Loc.t("sd.glides", lang)).tag(TrackColorMode.glides) }
            if hatWellenFenster { Text(Loc.t("sd.colorWave", lang)).tag(TrackColorMode.welle) }
        }
        .pickerStyle(.segmented)
    }

    // Zweite Zeile: links die Glaettung (nur bei Speed), rechts die Schalter.
    private func smoothingRow(_ s: SessionDetail) -> some View {
        HStack(spacing: 12) {
            if colorMode == .speed || colorMode == .glides {
                Picker("", selection: $win) {
                    Text("1s").tag(1); Text("3s").tag(3); Text("5s").tag(5)
                }
                .pickerStyle(.segmented).frame(maxWidth: 160)
            }
            Spacer(minLength: 0)
            // Passen die Schalter nicht nebeneinander, untereinander (Nutzermeldung 01.11.2026, Apple Watch SE-Fahrer
            // mit iPhone): mit drei `.fixedSize()`-Schaltern (Marker, Gleiten, Startversuche) war die Zeile breiter als
            // der Bildschirm, und SwiftUI verbreiterte damit die GANZE Seite — Kopf und Legenden liefen links und
            // rechts ueber den Rand.
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 12) { kartenSchalter(s) }
                VStack(alignment: .trailing, spacing: 6) { kartenSchalter(s) }
            }
        }
    }

    /// Karte einmal typisiert bauen; Normal- und Vollbild-Ansicht teilen alle Parameter und
    /// unterscheiden sich nur in der Hoehe (nil = fuellt den verfuegbaren Platz).
    private func trackMap(_ track: TrackGeo, _ segs: [Segment], _ v: TrackVals, hoehe: CGFloat?) -> some View {
        let arcs: [[[Double]]] = colorMode == .turns ? (carve?.arcs ?? []) : []
        let band: [[Double]] = sprintBand(track)
        let schild: String = sprintSchildText
        let ebene: [[[Double]]] = sprintEbeneBaender(track)
        let ebeneSchild: String = sprintEbeneSchild
        let wellenBand: [[[Double]]] = wellenBaender(track)
        let kurven: [WellenKurvenMarke] = wellenKurvenMarken(track)
        let maske: [Bool] = welleMaske(track)
        let mv: [Manoever] = showManoever ? (manoever?.items ?? []) : []
        return TrackMap(points: track.geometry.coordinates, speedsMps: v.speeds, hr: v.hr, pumpHz: v.pumpHz,
                        segments: segs, mode: colorMode, hrRange: v.hrRange, pumpRange: v.pumpRange,
                        showPumps: showPumps && (pumpzahlen || session?.sport_class == "sup"), showGlides: showGlides && gleitMoeglich, selectedRun: selectedRun,
                        onSelectRun: { selectedRun = (selectedRun == $0) ? nil : $0 },
                        attempts: showAttempts && pumpzahlen ? (attempts ?? []) : [],
                        carveArcs: arcs, carveGMax: v.carveGMax,
                        ganzeFahrt: karteGanzMoeglich && ganzeFahrt, tempoSkala: v.skala,
                        manoever: mv,
                        sprints: showPaddel ? (paddel?.versuche ?? []).map { $0.linie ?? [] } : [],
                        // Nur in den gezeigten Abschnitten: ganze Fahrt alle, „nur Foil" nur die Sprintschlaege (20.10.2026).
                        schlaege: (karteGanzMoeglich && ganzeFahrt) ? (paddel?.schlag_pkt ?? []) : (paddel?.versuche ?? []).flatMap { $0.schlag_pkt ?? [] },
                        wellen: wellenBand,
                        sprintBand: band, sprintSchild: schild,
                        ebeneBaender: ebene, ebeneSchild: ebeneSchild,
                        welleMaske: maske, wellenKurven: kurven,
                        optimalKmh: optimalKmh, hervorBand: hervorAktiv?.band ?? [], abspieler: abspieler)
            .frame(height: hoehe).frame(maxWidth: .infinity)
            .clipShape(RoundedRectangle(cornerRadius: hoehe == nil ? 0 : 12))
            .mitKartenUmschalter()
            .schutzgebietSteuerung(lang: lang)
    }

    /// Knopf in der Kartenecke: oeffnet die Karte im Vollbild.
    private var mapFullButton: some View {
        Button { mapFull = true } label: {
            Image(systemName: "arrow.up.left.and.arrow.down.right")
                .font(.footnote).padding(7)
                .background(.black.opacity(0.45), in: Circle())
                .foregroundStyle(.white)
        }
        .buttonStyle(.borderless)
        .padding(8)
        .accessibilityLabel(Loc.t("sd.fullscreen", lang))
    }

    /// Vollbild: die Karte bleibt vollstaendig bedienbar (Lauf antippen, Farb-Modus wirkt weiter),
    /// nur ohne den uebrigen Seiteninhalt. Schliessen ueber das Kreuz oben rechts.
    private func fullscreenTrackMap(_ track: TrackGeo, _ segs: [Segment], _ v: TrackVals) -> some View {
        ZStack(alignment: .topTrailing) {
            trackMap(track, segs, v, hoehe: nil)
                .ignoresSafeArea()
                .overlay(alignment: .topLeading) { abspielWerte(track) }
                .overlay(alignment: .bottom) {
                    AbspielLeiste(a: abspieler, lang: lang, nurLauf: selectedRun != nil)
                        .padding(10).background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12)).padding(12)
                }
            Button { mapFull = false } label: {
                Image(systemName: "xmark.circle.fill").font(.title).foregroundStyle(.white, .black.opacity(0.5))
            }
            .padding()
            .accessibilityLabel(Loc.t("sd.close", lang))
        }
    }

    /// Ski/Snowboard: „Schwuenge" statt „Carves" (web sd.swTurns).
    private var carveModusText: String { istSchnee ? Loc.t("schnee.schwuenge", lang) : "Carves" }

    @ViewBuilder private func legendRow(_ v: TrackVals) -> some View {
        if colorMode == .turns && istSchnee { schwungLegend(gMax: v.carveGMax) }
        else if colorMode == .turns { carveLegend(counts: carve?.counts, gMax: v.carveGMax) }
        else if colorMode == .welle { welleLegende }
        // Glides: Gleitphasen in der Tempo-Farbe -> Tempo-Legende.
        else if colorMode == .optimal { optimalLegende }
        else { colorLegend(mode: colorMode == .glides ? .speed : colorMode, hrRange: v.hrRange, pumpRange: v.pumpRange, skala: v.skala) }
    }

    @ViewBuilder private var selectedRunRow: some View {
        if let sel = selectedRun {
            // Der Wert des gewerteten Sprint-Fensters steht im aktiven Event-Kennzeichen (web 67651cf0), nicht mehr hier.
            FoilerFliessReihe(abstand: 8) {
                Text(runLabel(sel)).font(.subheadline).foregroundStyle(Color.accentColor)
                Button(Loc.t("sd.clearSelection", lang)) { selectedRun = nil }.font(.caption).buttonStyle(.borderless)
            }
        }
    }

    // MARK: Vorauswahl aus Bestenlisten + Sprint-Hervorhebung (web 713147c3, f8927f95, 587a99d7, 5d1f97df, 35833cc5)

    /// Lauf einmal vorauswaehlen: bei einer Sprint-Kennzahl der Lauf, in dem das beste Fenster liegt, sonst `vorwahlLauf`.
    /// Nur fuer die Session, mit der die Ansicht geoeffnet wurde (nicht nach „Älter"/„Neuer").
    private func vorwahlAnwenden(_ s: SessionDetail) {
        guard !vorwahlErledigt, s.id == id else { return }
        let segs: [Segment] = s.analysis?.segments ?? []
        guard !segs.isEmpty else { return }
        vorwahlErledigt = true
        // Aus einer Sprint-Bestenliste: Glides-Faerbung aus (web ad4dbfe3) — sonst ist der Track grau und vom gewerteten
        // Abschnitt bleibt nur der Rand. Einmal; danach darf man zurueckschalten.
        if sprintLauf(s) != nil && colorMode == .glides { colorMode = .speed }
        let ziel: Int? = sprintLauf(s)?.i ?? vorwahlLauf
        if let i = ziel, segs.indices.contains(i) { selectedRun = i }
    }

    struct SprintLauf {
        let kz: String
        let i: Int
        let a: Double
        let b: Double
        let wert: Double
    }

    /// Lauf ueber die ZEIT: Mitte des Fensters in [t_start_session_ms, t_end_session_ms] — die Laufnummern unterscheiden
    /// sich zwischen den normalen Laeufen und einem Empfindlichkeits-Preset des Besitzers (web 587a99d7).
    /// Wirksame Kategorie: die im Kennzeichen gewaehlte, sonst die aus der Bestenliste (nur fuer die geoeffnete Session).
    private var aktivKz: String? {
        if let k = eventKat { return k.isEmpty ? nil : k }
        return sid == id ? sprintKz : nil
    }

    private func sprintLauf(_ s: SessionDetail) -> SprintLauf? {
        guard let kz = aktivKz, let f = s.analysis?.sprints?.fenster?[kz], f.count >= 2 else { return nil }
        let mitte: Double = (f[0] + f[1]) / 2
        let segs: [Segment] = s.analysis?.segments ?? []
        let treffer: Int? = segs.firstIndex { (g: Segment) -> Bool in
            guard let a = g.t_start_session_ms, let b = g.t_end_session_ms else { return false }
            return a <= mitte && mitte <= b
        }
        guard let i = treffer else { return nil }
        let wert: Double = s.analysis?.sprints?.best?[kz] ?? 0
        return SprintLauf(kz: kz, i: i, a: f[0], b: f[1], wert: wert)
    }

    /// Hervorhebung fuer den GEWAEHLTEN Lauf (web sprintHL): sein eigenes Fenster der Kategorie (laeufe_fenster, Zuordnung
    /// ueber die Zeit), sonst — alte Auswertung ohne Fenster je Lauf — nur das beste Fenster, wenn es in diesem Lauf liegt.
    private var sprintHL: SprintLauf? {
        guard let s = session, let kz = aktivKz, let sel = selectedRun else { return nil }
        if let hl = laufFenster(s, kz, sel) { return hl }
        guard let sl = sprintLauf(s), sel == sl.i else { return nil }
        return sl
    }

    private func laufZurZeit(_ s: SessionDetail, _ mitte: Double) -> Int? {
        let segs: [Segment] = s.analysis?.segments ?? []
        return segs.firstIndex { (g: Segment) -> Bool in
            guard let a = g.t_start_session_ms, let b = g.t_end_session_ms else { return false }
            return a <= mitte && mitte <= b
        }
    }

    private func laufFenster(_ s: SessionDetail, _ kz: String, _ sel: Int) -> SprintLauf? {
        let lf: [[String: [Double]]?] = s.analysis?.sprints?.laeufe_fenster ?? []
        let werte: [[String: Double]?] = s.analysis?.sprints?.laeufe ?? []
        for j in 0..<lf.count {
            guard let f = lf[j]?[kz], f.count >= 2 else { continue }
            guard laufZurZeit(s, (f[0] + f[1]) / 2) == sel else { continue }
            let w: Double = (j < werte.count ? werte[j]?[kz] : nil) ?? 0
            return SprintLauf(kz: kz, i: sel, a: f[0], b: f[1], wert: w)
        }
        return nil
    }

    // MARK: Sprint-Ebene „1 min" / „100 m" (17.11.2026, web 982f492c/cae0d4c8, Wunsch aus der Community)
    // Ein/aus wie die Pumps, unabhaengig von der Faerbung. Je Lauf das beste Fenster der Kategorie (weisses Band unter der
    // Spur + Endpunkte), mit gewaehltem Lauf nur dessen Fenster samt Schild mit dem Wert. Daten aus sprints.laeufe /
    // laeufe_fenster, Zuordnung zum Lauf ueber die Zeit wie beim Event-Sprint. Die Event-Kennzeichen bleiben unberuehrt.

    /// Lauf-Index -> Fenster + Wert (m/s) der Kategorie; leer ohne Werte je Lauf.
    private func sprintJeLauf(_ s: SessionDetail, _ kz: String) -> [Int: SprintLauf] {
        // Nur Pumpfoil und Foil Scoot (web, 17.11.2026; ohne Sportart = Pumpfoil) — sonst keine Schalter, nichts gezeichnet.
        let sport: String = s.sport_class ?? "pumpfoil"
        guard sport == "pumpfoil" || sport == "foil_scoot" else { return [:] }
        let lf: [[String: [Double]]?] = s.analysis?.sprints?.laeufe_fenster ?? []
        let werte: [[String: Double]?] = s.analysis?.sprints?.laeufe ?? []
        var out: [Int: SprintLauf] = [:]
        for j in 0..<lf.count {
            guard let f = lf[j]?[kz], f.count >= 2 else { continue }
            let w: Double = (j < werte.count ? werte[j]?[kz] : nil) ?? 0
            guard w > 0, let i = laufZurZeit(s, (f[0] + f[1]) / 2) else { continue }
            out[i] = SprintLauf(kz: kz, i: i, a: f[0], b: f[1], wert: w)
        }
        return out
    }

    /// Daten der eingeschalteten Kategorie (leer = aus).
    private var sprintEbeneDaten: [Int: SprintLauf] {
        guard !sprintEbene.isEmpty, let s = session else { return [:] }
        return sprintJeLauf(s, sprintEbene)
    }

    /// „14.1 s · 25.5 km/h" bzw. „23.6 km/h · 393 m" — wie in der Event-Wertung (teamKennzahl).
    private func sprintEbeneText(_ wert: Double) -> String {
        teamKennzahl(sprintEbene).fmt(wert, lang)
    }

    /// Spaltenkopf der Sprint-Ebene, mit Rechenfassung („100 m · V7", 18.11.2026), leer = Ebene aus.
    private func sprintKopfText(_ s: SessionDetail) -> String {
        let label: String = Self.sprintEbeneLabel(sprintEbene)
        guard !label.isEmpty, !sprintEbeneDaten.isEmpty, let v = s.analysis?.sprints?.v else { return label }
        return label + " · V" + String(v)
    }

    /// Lauf-Index -> Wert als Text, fuer die Lauf-Tabelle.
    private var sprintEbeneTexte: [Int: String] {
        var out: [Int: String] = [:]
        for (i, sl) in sprintEbeneDaten { out[i] = sprintEbeneText(sl.wert) }
        return out
    }

    /// Spurpunkte [lon,lat] je Fenster (±0,5 s), mit gewaehltem Lauf nur dessen; Fenster mit < 2 Punkten fallen weg.
    private func sprintEbeneBaender(_ track: TrackGeo) -> [[[Double]]] {
        let daten: [Int: SprintLauf] = sprintEbeneDaten
        guard !daten.isEmpty, let s = session else { return [] }
        let pts: [[Double]] = track.geometry.coordinates
        let zeiten: [Double] = punktZeiten(s, pts.count)
        let n: Int = min(pts.count, zeiten.count)
        var out: [[[Double]]] = []
        for i in daten.keys.sorted() {
            if let sel = selectedRun, sel != i { continue }
            guard let f = daten[i] else { continue }
            var band: [[Double]] = []
            for k in 0..<n where zeiten[k] >= f.a - 500 && zeiten[k] <= f.b + 500 { band.append(pts[k]) }
            if band.count >= 2 { out.append(band) }
        }
        return out
    }

    /// Schild mit dem Wert, nur mit gewaehltem Lauf.
    private var sprintEbeneSchild: String {
        guard let sel = selectedRun, let f = sprintEbeneDaten[sel] else { return "" }
        return sprintEbeneText(f.wert)
    }

    // MARK: Events, fuer die die Session zaehlt (16.11.2026, web 980d71a4, 62429a12, 5ed1728e, 67651cf0, 8d008d2f)

    /// Je laufbezogener Kategorie mit Wert ein anklickbares Kennzeichen (an/aus hebt das Stueck des gewaehlten Laufs hervor),
    /// ohne solche Kategorie ein Kennzeichen „Zaehlt fuer … · n Laeufe"; dahinter der Weg zum Event.
    @ViewBuilder private func eventKennzeichen(_ s: SessionDetail) -> some View {
        let evs: [SessionEvent] = s.events ?? []
        if !evs.isEmpty {
            FoilerFliessReihe(abstand: 6) {
                ForEach(evs) { ev in eventTeile(s, ev) }
            }
        }
    }

    private static let eventFarbe: Color = Color(UIColor { t in
        t.userInterfaceStyle == .dark ? UIColor(red: 0.941, green: 0.671, blue: 0.988, alpha: 1)   // fuchsia-300
                                      : UIColor(red: 0.635, green: 0.110, blue: 0.686, alpha: 1)   // fuchsia-700
    })
    private static let eventRand: Color = Color(red: 0.851, green: 0.275, blue: 0.937)              // fuchsia-500

    private func eventKurz(_ ev: SessionEvent) -> String {
        ev.titel.count > 24 ? String(ev.titel.prefix(23)).trimmingCharacters(in: .whitespaces) + "…" : ev.titel
    }

    private func mitWert(_ s: SessionDetail, _ ev: SessionEvent) -> [String] {
        let best: [String: Double] = s.analysis?.sprints?.best ?? [:]
        return (ev.kategorien ?? []).filter { (best[$0] ?? 0) > 0 }
    }

    @ViewBuilder private func eventTeile(_ s: SessionDetail, _ ev: SessionEvent) -> some View {
        let kats: [String] = mitWert(s, ev)
        if kats.isEmpty {
            NavigationLink { TeamEventView(slug: ev.team_slug, eventId: ev.id) } label: {
                Text(eventZaehltText(ev)).font(.caption.weight(.semibold)).foregroundStyle(Self.eventFarbe)
                    .padding(.horizontal, 8).padding(.vertical, 4)
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(Self.eventRand, lineWidth: 2))
            }
            .buttonStyle(.plain)
        } else {
            ForEach(kats, id: \.self) { k in eventKnopf(ev, k) }
            NavigationLink { TeamEventView(slug: ev.team_slug, eventId: ev.id) } label: {
                Image(systemName: "link").font(.caption.weight(.semibold)).foregroundStyle(Self.eventFarbe).padding(4)
            }
            .buttonStyle(.plain)
            .accessibilityLabel(ev.titel)
        }
    }

    private func eventZaehltText(_ ev: SessionEvent) -> String {
        Loc.t("sd.eventZaehlt", lang).replacingOccurrences(of: "{titel}", with: eventKurz(ev))
            .replacingOccurrences(of: "{n}", with: String((ev.laeufe_ms ?? []).count))
    }

    private func eventKnopfText(_ ev: SessionEvent, _ k: String) -> String {
        var t: String = eventKurz(ev) + " · " + Loc.t(teamKennzahl(k).labelKey, lang)
        if let r = (ev.plaetze ?? []).first(where: { $0.kennzahl == k })?.rang { t += " · #" + String(r) }
        // Aktiv: Wert und Lage im gewaehlten Lauf direkt im Kennzeichen (web 67651cf0, kein zweites Kennzeichen).
        if aktivKz == k, let hl = sprintHL, hl.kz == k { t += " · " + sprintWertText(hl) }
        return t
    }

    private func eventKnopf(_ ev: SessionEvent, _ k: String) -> some View {
        let an: Bool = aktivKz == k
        return Button { eventKatUmschalten(k, an: an) } label: {
            Text(eventKnopfText(ev, k)).font(.caption.weight(.semibold))
                .foregroundStyle(an ? Color.black : Self.eventFarbe)
                .padding(.horizontal, 8).padding(.vertical, 4)
                .background(an ? Self.eventRand : Color.clear, in: RoundedRectangle(cornerRadius: 8))
                .overlay(RoundedRectangle(cornerRadius: 8).stroke(Self.eventRand, lineWidth: 2))
        }
        .buttonStyle(.plain)
        .accessibilityHint(Loc.t("sd.eventKategorieHinweis", lang))
    }

    /// An: Kategorie setzen und — ohne gewaehlten Lauf — den Lauf mit dem besten Stueck vorauswaehlen; aus: alles zuruecksetzen.
    private func eventKatUmschalten(_ k: String, an: Bool) {
        if an {
            eventKat = ""
            selectedRun = nil
            return
        }
        eventKat = k
        if colorMode == .glides { colorMode = .speed }
        if selectedRun == nil, let s = session, let sl = sprintLauf(s) { selectedRun = sl.i }
    }

    /// „12.3 s · 29.3 km/h · +1:05" — Wert wie in der Bestenliste, dahinter die Lage im Lauf (Teil des aktiven Kennzeichens).
    private func sprintWertText(_ hl: SprintLauf) -> String {
        let k: TeamKennzahl = teamKennzahl(hl.kz)
        var text: String = k.fmt(hl.wert, lang)
        let segs: [Segment] = session?.analysis?.segments ?? []
        let start: Double = segs.indices.contains(hl.i) ? (segs[hl.i].t_start_session_ms ?? hl.a) : hl.a
        let ab: Double = hl.a - start
        if ab > 0 {
            let minuten: Int = Int((ab / 60000).rounded(.down))
            let sek: Int = Int((ab / 1000).rounded()) % 60
            text += " · +" + String(minuten) + ":" + String(format: "%02d", sek)
        }
        return text
    }

    /// Schild in der Mitte des Bands: „100 m" bzw. „60 s".
    private var sprintSchildText: String {
        guard let kz = sprintHL?.kz else { return "" }
        if kz == "sprint_60s" { return "60 s" }
        return kz.replacingOccurrences(of: "sprint_", with: "").replacingOccurrences(of: "m", with: "") + " m"
    }

    /// Spurpunkte im Fenster (±0,5 s) — leer ohne Hervorhebung.
    private func sprintBand(_ track: TrackGeo) -> [[Double]] {
        guard let hl = sprintHL, let s = session else { return [] }
        let pts: [[Double]] = track.geometry.coordinates
        let zeiten: [Double] = punktZeiten(s, pts.count)
        var out: [[Double]] = []
        for i in 0..<min(pts.count, zeiten.count) {
            let tm: Double = zeiten[i]
            if tm >= hl.a - 500 && tm <= hl.b + 500 { out.append(pts[i]) }
        }
        return out
    }

    /// Session-ms je Spurpunkt (web indexZuSessionMs): die echten Zeiten vom Server, wenn sie Punkt fuer Punkt passen;
    /// sonst zwischen den Laufgrenzen (i_start/i_end mit ihrer Session-Zeit) linear, ausserhalb 1 s je Punkt.
    private func punktZeiten(_ s: SessionDetail, _ n: Int) -> [Double] {
        if let z = passendeZeiten(s) { return z.map { Double($0) } }
        var anker: [(i: Int, t: Double)] = []
        for g in s.analysis?.segments ?? [] {
            if let a = g.t_start_session_ms { anker.append((i: g.i_start, t: a)) }
            if let b = g.t_end_session_ms { anker.append((i: g.i_end, t: b)) }
        }
        anker.sort { $0.i < $1.i }
        let off: Double = Double(s.trim_start_ms ?? 0)
        var out: [Double] = []
        out.reserveCapacity(n)
        for idx in 0..<max(n, 0) { out.append(SessionDetailView.zeitAusAnkern(idx, anker, off)) }
        return out
    }

    private static func zeitAusAnkern(_ idx: Int, _ anker: [(i: Int, t: Double)], _ off: Double) -> Double {
        guard let erster = anker.first, let letzter = anker.last else { return off + Double(idx) * 1000 }
        if idx <= erster.i { return erster.t - Double(erster.i - idx) * 1000 }
        if idx >= letzter.i { return letzter.t + Double(idx - letzter.i) * 1000 }
        for k in 0..<(anker.count - 1) {
            let a = anker[k], b = anker[k + 1]
            if idx >= a.i && idx <= b.i {
                if b.i == a.i { return a.t }
                let anteil: Double = Double(idx - a.i) / Double(b.i - a.i)
                return a.t + anteil * (b.t - a.t)
            }
        }
        return off + Double(idx) * 1000
    }

    private func runLabel(_ idx: Int) -> String {
        Loc.t("home.runs", lang) + " #" + (session?.analysis?.segments ?? []).laufNr(idx)
    }

    // Farb-Legende (min→max Verlauf) für den gewählten Modus — wie PWA/Android.
    private func legendLabels(mode: TrackColorMode, hrRange: (Int, Int), pumpRange: (Double, Double),
                              skala: (Double, Double)) -> (String, String) {
        switch mode {
        case .speed: return ("\(Int(skala.0)) km/h", "\(Int(skala.1)) km/h")
        case .hr: return ("\(hrRange.0)", "\(hrRange.1) bpm")
        case .pump: return (PumpUnit.fmtLegend(pumpRange.0, lang, withUnit: false),
                            PumpUnit.fmtLegend(pumpRange.1, lang, withUnit: true))
        case .turns, .glides, .welle, .optimal: return ("", "")   // eigene Legenden (carveLegend, Glides-Zeile, welleLegende)
        }
    }

    /// Blau = zu langsam, gruen = Optimum, rot = zu schnell (web OPTIMAL_SPAN ±20 %).
    private var optimalLegende: some View {
        let o: Double = optimalKmh
        let farben: [Color] = [0.8, 0.9, 1.0, 1.1, 1.2].map { Color(uiColor: optimalFarbe($0, 1)) }
        return VStack(spacing: 2) {
            LinearGradient(colors: farben, startPoint: .leading, endPoint: .trailing).frame(height: 10).clipShape(Capsule())
            HStack {
                Text("\(Int((o * 0.8).rounded())) km/h")
                Spacer()
                Text(Loc.t("sd.optimalLegend", lang).replacingOccurrences(of: "{v}", with: String(Int(o.rounded()))))
                Spacer()
                Text("\(Int((o * 1.2).rounded())) km/h")
            }
            .font(.caption2).foregroundStyle(.secondary)
        }
    }

    private func colorLegend(mode: TrackColorMode, hrRange: (Int, Int), pumpRange: (Double, Double), skala: (Double, Double)) -> some View {
        let (lo, hi) = legendLabels(mode: mode, hrRange: hrRange, pumpRange: pumpRange, skala: skala)
        return VStack(spacing: 2) {
            LinearGradient(colors: [.blue, .cyan, .green, .yellow, .orange, .red], startPoint: .leading, endPoint: .trailing)
                .frame(height: 10).clipShape(Capsule())
            HStack { Text(lo); Spacer(); Text(hi) }.font(.caption2).foregroundStyle(.secondary)
        }
    }

    // Carve-Legende: Kurvenlage-Verlauf (grün→rot, oberhalb 0,6 g magenta→weiß bis Lauf-Max) +
    // Carve-Zähler nach Drehung (fett wenn >0). Nur Anzeige, NICHT Rekorde/Stats.
    /// Quer-g -> Last inkl. Grund-g als Text „1,08" (06.12.2026).
    private func lastText(_ g: Double) -> String {
        String(format: "%.2f", (1.0 + g * g).squareRoot()).replacingOccurrences(of: ".", with: ",")
    }
    private func carveLegend(counts: CarveCounts?, gMax: Double) -> some View {
        let c = counts ?? CarveCounts()
        let step = max((gMax - 0.1) / 8.0, 0.02)
        let stops: [Color] = stride(from: 0.1, through: gMax, by: step).map { Color(uiColor: carveColor($0, gMax)) }
        // Last inkl. Grund-g (Jan 06.12.2026): Farbe nach Quer-g, Zahlen als sqrt(1 + g^2)
        let maxLabel = lastText(gMax <= 0.6 ? 0.6 : gMax)
        return VStack(alignment: .leading, spacing: 4) {
            LinearGradient(colors: stops.count >= 2 ? stops : [.green, .red], startPoint: .leading, endPoint: .trailing)
                .frame(height: 10).clipShape(Capsule())
            HStack { Text(lastText(0.1) + " g"); Spacer(); Text("\(maxLabel) g") }.font(.caption2).foregroundStyle(.secondary)
            HStack(spacing: 12) { carveCount("90–180°", c.s); carveCount("180–360°", c.m); carveCount(">360°", c.l) }
        }
    }
    /// Ski/Snowboard (web 42f0b6281): Grad-Buckets sagen bei Schwuengen (40–120°) nichts — Schwuenge je Seite + hoechste g.
    private func schwungLegend(gMax: Double) -> some View {
        let cs: [Carve] = carve?.carves ?? []
        let nl: Int = cs.filter { $0.dir == "L" }.count
        let nr: Int = cs.count - nl
        // Last mit Schwerkraft wie Kachel/Tabelle (Jan 05.12.2026): sqrt(1 + g_quer^2), nicht das waagrechte g allein
        let gQuer: Double = cs.map { $0.peak_g }.max() ?? 0
        let gTop: Double = (1.0 + gQuer * gQuer).squareRoot()
        let step: Double = max((gMax - 0.1) / 8.0, 0.02)
        let stops: [Color] = stride(from: 0.1, through: gMax, by: step).map { Color(uiColor: carveColor($0, gMax)) }
        let maxLabel: String = lastText(gMax <= 0.6 ? 0.6 : gMax)
        let links: String = Loc.t("schnee.links", lang).replacingOccurrences(of: "{n}", with: String(nl))
        let rechts: String = Loc.t("schnee.rechts", lang).replacingOccurrences(of: "{n}", with: String(nr))
        let gText: String = Loc.t("schnee.lastMax", lang) + ": " + String(format: "%.2f g", gTop)
        return VStack(alignment: .leading, spacing: 4) {
            LinearGradient(colors: stops.count >= 2 ? stops : [.green, .red], startPoint: .leading, endPoint: .trailing)
                .frame(height: 10).clipShape(Capsule())
            HStack { Text(lastText(0.1) + " g"); Spacer(); Text(maxLabel + " g") }.font(.caption2).foregroundStyle(.secondary)
            HStack(spacing: 12) {
                schwungZahl(links, nl > 0)
                schwungZahl(rechts, nr > 0)
                if gTop > 0 { schwungZahl(gText, true) }
            }
        }
    }
    private func schwungZahl(_ text: String, _ fett: Bool) -> some View {
        Text(text).font(.caption).fontWeight(fett ? .bold : .regular)
            .foregroundStyle(fett ? Color.primary : Color.secondary)
    }
    @ViewBuilder private func carveCount(_ label: String, _ n: Int) -> some View {
        Text("\(label): \(n)").font(.caption).fontWeight(n > 0 ? .bold : .regular)
            .foregroundStyle(n > 0 ? Color.primary : Color.secondary)
    }

    // Sportart-Klassifikation, Besitzer-Sicht (docs/sport-classification.md). Aufbau wie in der PWA
    // (ClassificationPanel): amber Kasten, solange eine Bitte offen ist ODER die Maschine geurteilt
    // hat (sport_auto) — der Nutzer soll wissen, dass eine Maschine das war und dass er sie mit
    // einem Tipp überstimmen kann. Zurueck auf "Pumpfoil" geht bei menschlichen Meldungen NUR ueber
    // den Widerspruch -- der Server lehnt das direkte Zuruecksetzen mit 409 ab; beim reinen
    // Maschinen-Urteil laesst der Server die direkte Wahl zu (kein Widerspruch noetig).
    // Bewusst in kleine Teil-Views zerlegt ([[ios-swift-typecheck-hang]]).
    // Nur der HINWEIS „bitte einordnen" (samt Widerspruch) bleibt oben — als Aufforderung waere er
    // unten wirkungslos.
    @ViewBuilder private func classificationNotice(_ s: SessionDetail) -> some View {
        if s.needs_classification == true || s.sport_auto != nil {
            appealBox(s).padding(.vertical, 4)
        }
    }

    // Kopfzeile des Kastens: Maschinen-Urteil erklaeren (offen -> Bitte, sonst „eingeordnet als X"),
    // ohne Maschinen-Urteil die allgemeine Besitzer-Bitte. Vorab gebauter String (Type-Checker).
    private func classNoticeText(_ s: SessionDetail) -> String {
        guard s.sport_auto != nil else { return Loc.t("cls.ownerAsk", lang) }
        if s.needs_classification == true { return Loc.t("cls.autoAsk", lang) }
        let sport: String = Loc.t("cls.sport.\(s.sport_class ?? "other")", lang)
        return Loc.t("cls.autoSetAs", lang).replacingOccurrences(of: "{sport}", with: sport)
    }

    // Begruendungszeile aus den MESSWERTEN, lokalisiert IN DER APP gebaut — das Server-Feld `grund`
    // ist deutscher Admin-Klartext und wird nie angezeigt (deshalb auch nicht dekodiert, Models.swift).
    private func classWhyText(_ s: SessionDetail) -> String? {
        guard let m = s.sport_auto?.merkmale else { return nil }
        let dur: String = String(Int((m.laengster_lauf_s ?? 0).rounded()))
        let kmh: String = String(format: "%.1f", m.tempo_median_kmh ?? 0)
        if let hr = m.puls_antwort_bpm {
            let hrTxt: String = (hr > 0 ? "+" : "") + String(Int(hr.rounded()))
            return Loc.t("cls.autoWhyPulse", lang)
                .replacingOccurrences(of: "{dur}", with: dur)
                .replacingOccurrences(of: "{kmh}", with: kmh)
                .replacingOccurrences(of: "{hr}", with: hrTxt)
        }
        return Loc.t("cls.autoWhy", lang)
            .replacingOccurrences(of: "{dur}", with: dur)
            .replacingOccurrences(of: "{kmh}", with: kmh)
    }

    // Die beiden ANPASSUNGEN (Sportart, Datenqualitaet) sitzen ganz unten: selten gebraucht, und das
    // Label darueber nahm nur Platz (Jan, 29.07.). Ohne Label, umbrechend wie die Setup-Zeile.
    @ViewBuilder private func classificationPickers(_ s: SessionDetail) -> some View {
        let cols = [GridItem(.adaptive(minimum: 130), spacing: 12, alignment: .leading)]
        LazyVGrid(columns: cols, alignment: .leading, spacing: 6) {
            classPicker(current: s.sport_class ?? "pumpfoil", options: sortiereSports(SPORTS, lang: lang), prefix: "cls.sport.") { v in
                Task { await applyClass(sport: v) }
            }
            classPicker(current: s.data_quality ?? "ok", options: DATA_QUALITY, prefix: "cls.dq.") { v in
                Task { await applyClass(dq: v) }
            }
        }
        if let e = classErr { Text(e).font(.callout).foregroundStyle(.red) }
    }

    @ViewBuilder private func appealBox(_ s: SessionDetail) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(classNoticeText(s)).font(.callout)
            if let why = classWhyText(s) {
                Text(why).font(.callout).foregroundStyle(.secondary)
            }
            // Zum Umstellen dieselben Auswahlfelder wie unten in der Aktionszeile (wie die PWA,
            // die den Picker ebenfalls im Kasten UND unten zeigt).
            classificationPickers(s)
            appealControls(s)
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.orange.opacity(0.12))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    // Widerspruch geht an den Admin und ist NUR noetig, wenn ein MENSCH gemeldet hat. Beim reinen
    // Maschinen-Urteil (sport_auto ohne flag_count) waehlt der Besitzer einfach „Pumpfoil" — der
    // Server laesst das direkt zu; der Umweg wuerde nur Jans Warteschlange fuellen (wie PWA).
    @ViewBuilder private func appealControls(_ s: SessionDetail) -> some View {
        if s.sport_auto == nil || (s.flag_count ?? 0) > 0 {
            if s.appeal_text != nil {
                Text(Loc.t("cls.appealPending", lang)).font(.callout).fontWeight(.semibold)
            } else if appealOpen {
                TextField(Loc.t("cls.appealPlaceholder", lang), text: $appealDraft, axis: .vertical)
                    .textFieldStyle(.roundedBorder)
                Button(Loc.t("cls.appealSend", lang)) {
                    Task {
                        do {
                            try await Api.appealClassification(sid, text: appealDraft)
                            appealOpen = false
                            await load()
                        } catch { classErr = Loc.t("cls.pickErr", lang) }
                    }
                }
                .buttonStyle(.borderedProminent)
            } else {
                Button(Loc.t("cls.wasPumpfoil", lang)) { appealOpen = true }
            }
        }
    }

    @ViewBuilder private func classPicker(
        current: String, options: [String], prefix: String, onPick: @escaping (String) -> Void
    ) -> some View {
        Menu {
            ForEach(options, id: \.self) { o in
                Button(Loc.t(prefix + o, lang)) { onPick(o) }
            }
        } label: {
            HStack(spacing: 4) {
                Text(Loc.t(prefix + current, lang)).lineLimit(1)
                Image(systemName: "chevron.down").font(.caption2)
            }
            .padding(.horizontal, 10).padding(.vertical, 6)
            .background(Color.secondary.opacity(0.15))
            .clipShape(RoundedRectangle(cornerRadius: 8))
        }
    }

    private func applyClass(sport: String? = nil, dq: String? = nil) async {
        do {
            try await Api.setClassification(sid, sport: sport, dataQuality: dq)
            classErr = nil
            await load()
        } catch { classErr = Loc.t("cls.pickErr", lang) }
    }

    // Popup „Setup dieser Session" (SetupBearbeiten.swift). Nur mit geladener Session.
    @ViewBuilder private var setupSheet: some View {
        if let s = session {
            SetupBearbeitenSheet(session: s, lang: lang, foils: allFoils, meineFoils: mineIds,
                                 stabs: allStabs, meineStabs: myStabIds, masten: myMasts,
                                 shims: myShims, boards: myBoards, caption: caption) { await load() }
        }
    }

    @ViewBuilder private func statsRaster(_ a: Analysis, _ s: SessionDetail) -> some View {
        welleOhneRichtungHinweis(a, s)
        if istSeil && s.status != "live" && a.metrics?.seil == nil {
            Text(Loc.t("sd.seilNoData", lang)).font(.subheadline).foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading).padding(12)
                .background(RoundedRectangle(cornerRadius: 12).fill(Color.secondary.opacity(0.1)))
        }
        let stats = buildStats(a, s)
        LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 12) {
            ForEach(stats) { st in
                StatTile(item: st, selected: st.runIdx != nil && st.runIdx == selectedRun) {
                    if let r = st.runIdx { selectedRun = (selectedRun == r) ? nil : r }
                }
            }
            // „Rate this analysis" (22.10.2026, wie Web): nur auf eigenen Sessions
            if s.owned == true { BewertungKachel(sessionId: s.id, lang: lang) }
        }
    }

    /// Surffoil ohne erkennbare Wellenrichtung (web 9d94fa8e6, 28.11.2026): server/app/welle_ozean.py fand keine Wellen in
    /// den Laeufen -> jeder Lauf zaehlt als eine Welle. Der Besitzer bekommt dazu den Tipp, die Sportart zu aendern.
    @ViewBuilder private func welleOhneRichtungHinweis(_ a: Analysis, _ s: SessionDetail) -> some View {
        if s.sport_class == "surf_wave", let w = a.sport_zahlen?.wellen, w.quelle != "wellen" {
            Text(welleOhneRichtungText(s))
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 12).fill(Color.secondary.opacity(0.1)))
                .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.secondary.opacity(0.3), lineWidth: 1))
        }
    }

    private func welleOhneRichtungText(_ s: SessionDetail) -> String {
        let satz: String = Loc.t("sd.waveNoDirection", lang)
        guard s.owned == true else { return satz }
        return satz + " " + Loc.t("sd.waveNoDirectionOwner", lang)
    }

    @ViewBuilder private func statsSection(_ s: SessionDetail) -> some View {
        if let a = s.analysis {
            // Hinweis + Kachelraster in einem Helfer: dieser Builder hat schon zehn Kinder.
            statsRaster(a, s)
            if let f = a.sport_zahlen?.fahrten, !f.isEmpty { FahrtenKarte(fahrten: f, jeFahrt: manoever?.fahrten ?? [], sport: session?.sport_class, ohneFoil: ohneFoil, lang: lang) }
            if let p = paddel { PaddelKarte(p: p, sport: session?.sport_class, lang: lang) }
            if let w = wellePumpen { WelleKarte(w: w, sport: session?.sport_class, lang: lang) }
            if let w = windInfo?.mittel { WindKarte(w: w, z: manoever?.zahlen, h: manoever?.hoehe, vorhersage: windInfo?.vorhersage ?? false, vg: windVergleich, ohneFoil: ohneFoil, lang: lang) }
            excludedSection(s)
            excludeErrorRow
            if let segs = a.segments, !segs.isEmpty {
                perfAbschnitt(s)
                runsTable(segs, s)
                // Tempo-Verteilung dieser Session bzw. des gewaehlten Laufs (web bc91dd51, 24.11.2026) — wie im Web nur bei
                // Sportarten mit On-Foil-Fahren. Im selben Block wie die Tabelle: der Builder hier hat schon zehn Kinder.
                if !ohneFoil { sessionTempo(segs, s) }
            }
            // Unter der Laufliste, zugeklappt als eine blaue Zeile (Web, Jan 18.11.2026).
            poweredSection(s)
            if let segs = a.segments, !segs.isEmpty {
                // Puls je Lauf (web CompareHrStrips, TODO 12.11.): zeigt sich nur mit Puls.
                PulsStreifenKarte(segments: segs, hr: s.analysis?.track_geojson?.properties?.hr ?? [], lang: lang, zugeklappt: true)
            }
        } else {
            Text(Loc.t("sd.analyzing", lang)).foregroundStyle(.secondary)
        }
    }

    private func sessionTempo(_ segs: [Segment], _ s: SessionDetail) -> some View {
        let props: TrackGeo.Properties? = s.analysis?.track_geojson?.properties
        let speeds1: [Double] = props?.speeds?["1"] ?? props?.speeds_mps ?? []
        let foilLabel: String? = s.foil.map { f in [f.brand, f.model, f.size].filter { !$0.isEmpty }.joined(separator: " ") }
        return SessionTempoKarte(sessionId: s.id, segments: segs, speeds1: speeds1, selectedRun: selectedRun,
                                 foilId: s.foil?.id, foilLabel: foilLabel, eigene: s.owned == true,
                                 sport: s.sport_class ?? "pumpfoil", lang: lang)
    }

    // MARK: Punkte im Performance-Board (web SessionDetail.tsx perfLauf/perfKat, 24.12.2026)

    @ViewBuilder private func perfAbschnitt(_ s: SessionDetail) -> some View {
        if s.owned == true, let d = perfPunkte, d.zeigen {
            PerfSessionPunkte(d: d, lang: lang, aktiv: perfAktiv(s),
                              zeigbar: { (k: String) -> Bool in perfLauf(s, k) != nil },
                              onZeigen: { (k: String?) -> Void in perfZeigen(s, k) })
        }
    }

    /// Lauf, in dem das gewertete Stueck einer Kategorie liegt; nil = nichts zu zeigen (z. B. Tagessumme).
    private func perfLauf(_ s: SessionDetail, _ k: String) -> Int? {
        if k.hasPrefix("sprint_") {
            guard let f = s.analysis?.sprints?.fenster?[k], f.count >= 2 else { return nil }
            return laufZurZeit(s, (f[0] + f[1]) / 2)
        }
        guard k == "run_distance" else { return nil }
        let segs: [Segment] = s.analysis?.segments ?? []
        var bester: Int? = nil
        var weit: Double = 0
        for (i, g) in segs.enumerated() {
            guard let m = g.distance_m, bester == nil || m > weit else { continue }
            bester = i
            weit = m
        }
        return bester
    }

    /// Waehlt man danach von Hand einen anderen Lauf, gilt die Kategorie nicht mehr als gezeigt.
    private func perfAktiv(_ s: SessionDetail) -> String? {
        guard let k = perfWahl, let sel = selectedRun, sel == perfLauf(s, k) else { return nil }
        return k
    }

    /// Sprints ueber dieselbe Hervorhebung wie die Event-Kennzeichen, der laengste Lauf ueber die Lauf-Auswahl; nil = zuruecknehmen.
    private func perfZeigen(_ s: SessionDetail, _ k: String?) {
        let lauf: Int? = k.flatMap { (x: String) -> Int? in perfLauf(s, x) }
        perfWahl = k
        if let x = k, x.hasPrefix("sprint_") {
            eventKat = x
            if colorMode == .glides { colorMode = .speed }   // sonst bleibt vom gewerteten Abschnitt nur der Rand (web ad4dbfe3)
        } else {
            eventKat = ""
        }
        selectedRun = lauf
        if lauf != nil { perfScroll += 1 }
    }

    private func runsTable(_ segs: [Segment], _ s: SessionDetail) -> some View {
        // Puls JE TRACKPUNKT: gleiche Reihenfolge/Laenge wie die Koordinaten, und i_start/i_end
        // eines Laufs sind Indizes darauf. Damit rechnet die Tabelle den Hoechstpuls je Lauf selbst
        // (wie die PWA). `puls_antwort_bpm` im Segment ist der MITTELWERT, nicht das Maximum.
        RunsTable(segments: segs, selected: selectedRun, lang: lang,
                  hr: s.analysis?.track_geojson?.properties?.hr ?? [],
                  zeiten: passendeZeiten(s),
                  sessionId: s.id,
                  win: win,
                  sessionStart: TimeFmt.parseISO(s.started_at), tz: s.tz, zeitVerborgen: s.zeitVerborgen,
                  trimStartMs: s.trim_start_ms, pausen: s.pause_windows,
                  wattFuer: wattFuer(s),
                  canEdit: s.owned == true && !fremdeZeitachse(s), busy: excludeBusy,
                  onExclude: { askExcludeRun($0) },
                  onKuerzen: { kuerzenOeffnen($0) },
                  zugeklappt: s.sport_profil?.gruppe == "wind" && !ohneFoil,
                  schnee: istSchnee,
                  seil: istSeil,
                  // Sprint-Fassung (Jan 18.11.2026, wie Web/Android): „100 m · V7" im Spaltenkopf, nur bei aktiver Ebene.
                  sprintKopf: sprintKopfText(s),
                  sprintTexte: sprintEbeneTexte,
                  onSelect: { selectedRun = (selectedRun == $0) ? nil : $0 })
    }

    /// Track-Zeiten nur, wenn sie Punkt fuer Punkt zur Spur passen (PWA: Laenge == Koordinaten).
    /// Sonst stimmen die Indizes nicht, und der Pulsabfall laege an der falschen Stelle.
    private func passendeZeiten(_ s: SessionDetail) -> [Int]? {
        guard let z = trackZeiten, let n = s.analysis?.track_geojson?.geometry.coordinates.count,
              z.count == n else { return nil }
        return z
    }

    @ViewBuilder private var excludeErrorRow: some View {
        if let e = excludeErr {
            Text(e).font(.body).foregroundStyle(.red)
        }
    }

    // Aussortierte Zeitfenster (excluded_ranges): Hinweis + je Fenster „wieder aufnehmen".
    // Auch bei 0 Läufen zeigen (es können alle aussortiert sein) — genau wie in der PWA.
    @ViewBuilder private func excludedSection(_ s: SessionDetail) -> some View {
        let wins: [[Int]] = s.excluded_ranges ?? []
        if !wins.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                excludedHeader(wins.count)
                Text(Loc.t("sd.excludedHint", lang)).font(.body).foregroundStyle(.secondary)
                ForEach(Array(wins.enumerated()), id: \.offset) { i, w in
                    excludedRow(s, index: i, window: w)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
            .background(Color.orange.opacity(0.14))
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }

    private func excludedHeader(_ n: Int) -> some View {
        HStack(spacing: 6) {
            Image(systemName: "nosign").foregroundStyle(amber)
            Text(excludedTitleText(n)).font(.body).bold().foregroundStyle(amber)
        }
    }

    private func excludedTitleText(_ n: Int) -> String {
        if n == 1 { return Loc.t("sd.excludedTitleOne", lang) }
        return Loc.t("sd.excludedTitle", lang).replacingOccurrences(of: "{n}", with: "\(n)")
    }

    @ViewBuilder private func excludedRow(_ s: SessionDetail, index: Int, window: [Int]) -> some View {
        HStack(spacing: 10) {
            Text(excludedRangeText(s, window)).font(.body).monospacedDigit()
            Spacer()
            if s.owned == true {
                Button(Loc.t("sd.includeRun", lang)) { includeExcludedRange(index) }
                    .font(.body)
                    .buttonStyle(.bordered)
                    .disabled(excludeBusy)
            }
        }
    }

    /// „09:42:31 · 1:20" — Uhrzeit des Fenster-Starts (Spot-Ortszeit) + Länge des Fensters.
    private func excludedRangeText(_ s: SessionDetail, _ w: [Int]) -> String {
        guard w.count >= 2, let start = s.startedDate else { return "–" }
        let from: Double = Double(w[0]) / 1000.0
        let to: Double = Double(w[1]) / 1000.0
        let wanduhr: Double = Clockmap.wanduhrMs(s.pause_windows, Double(w[0]))
        let clock: String = s.zeitVerborgen ? TimeFmt.relativ(wanduhr) : hhmmss(start.addingTimeInterval(wanduhr / 1000.0), s.tz)
        let len: String = mmss(max(0, to - from))
        return "\(clock) · \(len)"
    }

    private func hhmmss(_ d: Date, _ tz: String?) -> String {
        let f = DateFormatter()
        f.dateFormat = "HH:mm:ss"
        f.timeZone = TimeFmt.zone(tz)
        return f.string(from: d)
    }

    // Fremdkraft-Vorschläge der Erkennung v2: abgetrennte Läufe (Boot/Auto/Motor-Verdacht) mit
    // Grund und Ein-Tipp-Rückholung — Vorschlag, keine stille Löschung. Für ALLE sichtbar
    // (Transparenz, warum die Zahlen so sind), Knöpfe nur beim Besitzer. Wie PWA (RunsTable).
    @ViewBuilder private func poweredSection(_ s: SessionDetail) -> some View {
        let runs: [PoweredRun] = s.analysis?.metrics?.fremdkraft_laeufe ?? []
        let kept: [[Int]] = s.fremdkraft_keep ?? []
        if !runs.isEmpty || !kept.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                Button { sepOffen.toggle() } label: { poweredHeader(runs.count + kept.count) }
                    .buttonStyle(.plain)
                if sepOffen && !runs.isEmpty {
                    Text(Loc.t("v2.sepIntro", lang)).font(.body).foregroundStyle(.secondary)
                }
                if sepOffen {
                    ForEach(Array(runs.enumerated()), id: \.offset) { _, r in
                        poweredRow(s, run: r)
                    }
                    ForEach(Array(kept.enumerated()), id: \.offset) { _, w in
                        keptRow(s, window: w)
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
            .background(Color.blue.opacity(0.12))
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }

    private func poweredHeader(_ n: Int) -> some View {
        HStack(spacing: 6) {
            Text(sepOffen ? "▾" : "▸").foregroundStyle(sky)
            Image(systemName: "nosign").foregroundStyle(sky)
            Text(Loc.t("v2.sepTitle", lang) + " (\(n))").font(.body).bold().foregroundStyle(sky)
        }
    }

    // Ein Vorschlag: Uhrzeit (Spot-Ortszeit) + lokalisierte Begründung, darunter der Rückhol-Knopf.
    @ViewBuilder private func poweredRow(_ s: SessionDetail, run r: PoweredRun) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(poweredRowText(s, r)).font(.body)
            if s.owned == true {
                Button(Loc.t("v2.keep", lang)) {
                    keepPoweredRun(startMs: r.t_start_ms ?? 0, endMs: r.t_end_ms ?? 0, keep: true)
                }
                .font(.body)
                .buttonStyle(.borderedProminent)
                .disabled(excludeBusy)
            }
        }
    }

    private func poweredRowText(_ s: SessionDetail, _ r: PoweredRun) -> String {
        let clock: String = poweredClock(s, r.t_start_ms)
        let why: String = poweredWhyText(r)
        return clock + " · " + why
    }

    private func poweredClock(_ s: SessionDetail, _ ms: Int?) -> String {
        guard let ms, let start = s.startedDate else { return "–" }
        // `ms` ist Session-Zeit (aktive Zeit) -> Pausen dazu, sonst zu frueh.
        let wanduhr: Double = Clockmap.wanduhrMs(s.pause_windows, Double(ms))
        if s.zeitVerborgen { return TimeFmt.relativ(wanduhr) }
        return hhmmss(start.addingTimeInterval(wanduhr / 1000.0), s.tz)
    }

    // Grund fuer vom Erkennungsmodell aussortierte Laeufe (quelle "v3", 30.09.2026), Wortlaut aus der
    // PWA (v3.sepWhy). BEWUSST ein eigenes kleines Woerterbuch statt eines weiteren Eintrags in den
    // grossen Loc-Tabellen: die sind je Teil auf <= 50 Eintraege begrenzt, sonst haengt der Type-Checker.
    private static let v3Warum: [String: String] = [
        "de": "{dur} s bei Ø {kmh} km/h — das Erkennungsmodell sieht hier kein Foilen",
        "gsw": "{dur} s bi Ø {kmh} km/h — s Erkännigsmodäll gseht da kei Foile",
        "de-AT": "{dur} s bei Ø {kmh} km/h — das Erkennungsmodell sieht da kein Foilen",
        "en": "{dur} s at {kmh} km/h average — the detection model sees no foiling here",
        "fr": "{dur} s à {kmh} km/h de moyenne — le modèle de détection ne voit pas de foil ici",
        "it": "{dur} s a {kmh} km/h di media — il modello di rilevamento qui non vede foil",
        "es": "{dur} s a {kmh} km/h de media: el modelo de detección no ve foil aquí",
        "fi": "{dur} s keskinopeudella {kmh} km/h — tunnistusmalli ei näe tässä foilausta",
        "nl": "{dur} s bij gem. {kmh} km/h — het detectiemodel ziet hier geen foilen",
        "cs": "{dur} s při průměru {kmh} km/h — model rozpoznávání tu nevidí foilování",
        "pl": "{dur} s przy średnio {kmh} km/h — model rozpoznawania nie widzi tu foilowania",
        "pt": "{dur} s a {kmh} km/h de média — o modelo de detecção não vê foil aqui",
        "pt-PT": "{dur} s a {kmh} km/h de média — o modelo de deteção não vê foil aqui",
        "ja": "{dur}秒・平均{kmh} km/h — 検出モデルはここでフォイルを認識していません",
        "zh": "{dur} 秒，平均 {kmh} km/h——检测模型在这里没有看到上翼",
        "ru": "{dur} с при средней {kmh} км/ч — модель распознавания не видит здесь фойлинга",
        "id": "{dur} dtk rata-rata {kmh} km/j — model deteksi tidak melihat foiling di sini",
        "nb": "{dur} s med snitt {kmh} km/t — gjenkjenningsmodellen ser ingen foiling her",
        "hr": "{dur} s uz prosječno {kmh} km/h — model prepoznavanja ovdje ne vidi foilanje",
        "da": "{dur} s med {kmh} km/h i gennemsnit — genkendelsesmodellen ser ingen foiling her",
        "sv": "{dur} s i {kmh} km/h snitt — detekteringsmodellen ser ingen foiling här",
        "hu": "{dur} s, átlagosan {kmh} km/h – a felismerő modell itt nem lát foilozást",
    ]

    // Autofahrt (quelle "fahrt", 04.10.2026) und zu schnell fuer die Sportart (quelle "tempo", 25.10.2026), Wortlaut aus
    // der PWA (fahrt.sepWhy / tempo.sepWhy) — eigene kleine Woerterbuecher wie v3Warum (Loc-Tabellen <= 50 Eintraege).
    private static let fahrtWarum: [String: String] = [
        "de": "Autofahrt — {min} min, bis {kmh} km/h",
        "gsw": "Autofahrt — {min} min, bis {kmh} km/h",
        "de-AT": "Autofahrt — {min} min, bis {kmh} km/h",
        "en": "Car drive — {min} min, up to {kmh} km/h",
        "fr": "Trajet en voiture — {min} min, jusqu'à {kmh} km/h",
        "it": "Tragitto in auto — {min} min, fino a {kmh} km/h",
        "es": "Trayecto en coche — {min} min, hasta {kmh} km/h",
        "fi": "Automatka — {min} min, jopa {kmh} km/h",
        "nl": "Autorit — {min} min, tot {kmh} km/u",
        "cs": "Jízda autem — {min} min, až {kmh} km/h",
        "pl": "Jazda samochodem — {min} min, do {kmh} km/h",
        "pt": "Trajeto de carro — {min} min, até {kmh} km/h",
        "pt-PT": "Viagem de carro — {min} min, até {kmh} km/h",
        "ja": "車での移動 — {min}分、最高{kmh} km/h",
        "zh": "开车 — {min} 分钟，最高 {kmh} km/h",
        "ru": "Поездка на машине — {min} мин, до {kmh} км/ч",
        "id": "Perjalanan mobil — {min} mnt, hingga {kmh} km/j",
        "nb": "Biltur — {min} min, opptil {kmh} km/t",
        "hr": "Vožnja autom — {min} min, do {kmh} km/h",
        "da": "Biltur — {min} min, op til {kmh} km/h",
        "sv": "Bilfärd — {min} min, upp till {kmh} km/h",
        "hu": "Autóút – {min} perc, legfeljebb {kmh} km/h",
    ]

    private static let tempoWarum: [String: String] = [
        "de": "Zu schnell für diese Sportart — bis {kmh} km/h, Grenze {grenze} km/h",
        "gsw": "Z schnäll für die Sportart — bis {kmh} km/h, Gränze {grenze} km/h",
        "de-AT": "Zu schnell für diese Sportart — bis {kmh} km/h, Grenze {grenze} km/h",
        "en": "Too fast for this sport — up to {kmh} km/h, limit {grenze} km/h",
        "fr": "Trop rapide pour ce sport — jusqu'à {kmh} km/h, limite {grenze} km/h",
        "it": "Troppo veloce per questo sport — fino a {kmh} km/h, limite {grenze} km/h",
        "es": "Demasiado rápido para este deporte — hasta {kmh} km/h, límite {grenze} km/h",
        "fi": "Liian nopea tähän lajiin — jopa {kmh} km/h, raja {grenze} km/h",
        "nl": "Te snel voor deze sport — tot {kmh} km/h, grens {grenze} km/h",
        "cs": "Na tento sport příliš rychlé — až {kmh} km/h, limit {grenze} km/h",
        "pl": "Za szybko jak na ten sport — do {kmh} km/h, limit {grenze} km/h",
        "pt": "Rápido demais para este esporte — até {kmh} km/h, limite {grenze} km/h",
        "pt-PT": "Demasiado rápido para este desporto — até {kmh} km/h, limite {grenze} km/h",
        "ja": "このスポーツには速すぎます — 最高 {kmh} km/h、上限 {grenze} km/h",
        "zh": "对此运动来说太快 — 最高 {kmh} km/h，上限 {grenze} km/h",
        "ru": "Слишком быстро для этого вида спорта — до {kmh} км/ч, предел {grenze} км/ч",
        "id": "Terlalu cepat untuk olahraga ini — hingga {kmh} km/h, batas {grenze} km/h",
        "nb": "For raskt for denne sporten — opptil {kmh} km/t, grense {grenze} km/t",
        "hr": "Prebrzo za ovaj sport — do {kmh} km/h, granica {grenze} km/h",
        "da": "For hurtigt til denne sport — op til {kmh} km/h, grænse {grenze} km/h",
        "sv": "För snabbt för den här sporten — upp till {kmh} km/h, gräns {grenze} km/h",
        "hu": "Túl gyors ehhez a sporthoz – legfeljebb {kmh} km/h, határ {grenze} km/h",
    ]

    // Begründung lokalisiert aus den MESSWERTEN gebaut — metrics.grund ist deutscher Admin-Klartext
    // und wird nie angezeigt (wie PWA poweredWhy).
    private func poweredWhyText(_ r: PoweredRun) -> String {
        let dur: String = String(Int((r.dauer_s ?? 0).rounded()))
        let kmh: String = String(format: "%.1f", r.kmh ?? 0)
        if r.quelle == "v3" {
            let vorlage: String = Self.v3Warum[lang] ?? Self.v3Warum["en"] ?? ""
            return vorlage
                .replacingOccurrences(of: "{dur}", with: dur)
                .replacingOccurrences(of: "{kmh}", with: kmh)
        }
        if r.quelle == "fahrt" {
            let vorlage: String = Self.fahrtWarum[lang] ?? Self.fahrtWarum["en"] ?? ""
            let min: Int = max(1, Int(((r.dauer_s ?? 0) / 60.0).rounded()))
            return vorlage
                .replacingOccurrences(of: "{kmh}", with: String(Int((r.kmh ?? 0).rounded())))
                .replacingOccurrences(of: "{min}", with: String(min))
        }
        if r.quelle == "tempo" {
            let vorlage: String = Self.tempoWarum[lang] ?? Self.tempoWarum["en"] ?? ""
            return vorlage
                .replacingOccurrences(of: "{kmh}", with: String(Int((r.kmh ?? 0).rounded())))
                .replacingOccurrences(of: "{grenze}", with: String(Int((r.grenze_kmh ?? 0).rounded())))
        }
        if let hr = r.puls_antwort_bpm {
            let hrTxt: String = (hr > 0 ? "+" : "") + String(Int(hr.rounded()))
            return Loc.t("v2.sepWhyPulse", lang)
                .replacingOccurrences(of: "{dur}", with: dur)
                .replacingOccurrences(of: "{kmh}", with: kmh)
                .replacingOccurrences(of: "{hr}", with: hrTxt)
        }
        return Loc.t("v2.sepWhy", lang)
            .replacingOccurrences(of: "{dur}", with: dur)
            .replacingOccurrences(of: "{kmh}", with: kmh)
    }

    // Zurückgeholtes Fenster: Uhrzeit + Länge + Label, daneben „wieder abtrennen" (nur Besitzer).
    @ViewBuilder private func keptRow(_ s: SessionDetail, window w: [Int]) -> some View {
        HStack(spacing: 10) {
            Text(keptRowText(s, w)).font(.body).monospacedDigit()
            Spacer()
            if s.owned == true, w.count >= 2 {
                Button(Loc.t("v2.unkeep", lang)) {
                    keepPoweredRun(startMs: w[0], endMs: w[1], keep: false)
                }
                .font(.body)
                .buttonStyle(.bordered)
                .disabled(excludeBusy)
            }
        }
    }

    private func keptRowText(_ s: SessionDetail, _ w: [Int]) -> String {
        // excludedRangeText liefert dasselbe Format „09:42:31 · 1:20" — gleiche Fenster-Basis.
        excludedRangeText(s, w) + " · " + Loc.t("v2.keptLabel", lang)
    }

    // Zurückholen/wieder abtrennen: Antwort ist wie bei exclude/include die KOMPLETTE Session mit
    // frischer Analyse -> direkt übernehmen (applyExcludeResult), gleiche Sperre/Fehleranzeige.
    private func keepPoweredRun(startMs: Int, endMs: Int, keep: Bool) {
        guard endMs > startMs else { return }
        excludeBusy = true
        Task {
            do {
                let fresh = try await Api.keepPoweredRun(sid, startMs: startMs, endMs: endMs, keep: keep)
                await applyExcludeResult(fresh)
            } catch {
                await showExcludeError(error)
            }
        }
    }

    // Zusammenführung wieder auflösen (nur Besitzer, ganz am Ende).
    @ViewBuilder private func unmergeRow(_ s: SessionDetail) -> some View {
        if s.owned == true, (s.merged_count ?? 0) > 0 {
            HStack {
                Text(Loc.t("merge.mergedFrom", lang)).font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button(Loc.t("merge.unmerge", lang), role: .destructive) {
                    Task {
                        // Die zusammengefuehrte Session gibt es danach nicht mehr -> erste Aufnahme zeigen (wie Web)
                        let ids: [Int] = (try? await Api.unmergeSession(sid)) ?? []
                        if let erste = ids.first { showSession(erste) } else { await load() }
                    }
                }.font(.caption)
            }
        }
    }

    private func dateText(_ s: SessionDetail) -> String {
        // „Uhrzeit verbergen" des Besitzers: nur der Tag (die Zeiten stehen auf 12:00 Ortszeit).
        if s.zeitVerborgen { return TimeFmt.dateOnly(s.started_at, s.tz) ?? s.started_at }
        return TimeFmt.dateTime(s.started_at, s.tz) ?? s.started_at
    }

    // Start–End-Zeit ("08:13 – 09:45 Uhr · Dauer 1:32"); Endzeit ggf. serverseitig aus GPS.
    // Uhrzeiten in Spot-Ortszeit (s.tz); die Dauer ist eine Differenz und bleibt tz-frei.
    private func timeRangeText(_ s: SessionDetail) -> String? {
        guard let a = s.startedDate else { return nil }
        let f = DateFormatter(); f.dateFormat = "HH:mm"; f.timeZone = TimeFmt.zone(s.tz)
        let oc = Loc.t("sessions.oclock", lang)
        let ocSuffix = oc.isEmpty ? "" : " \(oc)"
        if let b = s.endedDate, b > a {
            let dur = Int(b.timeIntervalSince(a))
            let durS = dur >= 3600
                ? String(format: "%d:%02d:%02d", dur / 3600, (dur % 3600) / 60, dur % 60)
                : String(format: "%d:%02d", dur / 60, dur % 60)
            // „Uhrzeit verbergen" des Besitzers (17.11.2026): nur die Dauer, keine Uhrzeiten.
            if s.zeitVerborgen { return "\(Loc.t("sd.duration", lang)) \(durS)" }
            return "\(f.string(from: a)) – \(f.string(from: b))\(ocSuffix) · \(Loc.t("sd.duration", lang)) \(durS)"
        }
        if s.zeitVerborgen { return nil }
        return "\(f.string(from: a))\(ocSuffix)"
    }

    private func buildStats(_ a: Analysis, _ s: SessionDetail) -> [StatItem] {
        if istSeil { return seilStats(a, s) }
        if istSchnee { return schneeStats(a, s) }
        let segs = a.segments ?? []
        let m = a.metrics
        func dist(_ x: Double) -> String { x < 1000 ? "\(Int(x)) m" : String(format: "%.2f km", x / 1000) }
        func mmssD(_ x: Double) -> String { fmtLaufDauer(x) }
        // Rekord-Läufe -> anklickbare Kacheln (Lauf auswählen).
        let bestSpeedIdx = segs.indices.max { (segs[$0].max_speed_mps ?? 0) < (segs[$1].max_speed_mps ?? 0) }
        let longestRunIdx = segs.indices.max { (segs[$0].duration_s ?? 0) < (segs[$1].duration_s ?? 0) }
        let farthestRunIdx = segs.indices.max { (segs[$0].distance_m ?? 0) < (segs[$1].distance_m ?? 0) }
        let bestGlideIdx = segs.indices.max { (segs[$0].longest_glide_s ?? 0) < (segs[$1].longest_glide_s ?? 0) }

        var out: [StatItem] = []
        if let v = a.total_distance_m { out.append(StatItem(Loc.t("compare.distance", lang), dist(v))) }
        // Wind (Profil hauptzahl="gesamt"): Dauer der ganzen Fahrt direkt nach der Gesamtstrecke.
        // Aktive Zeit im Zuschnitt (duration_ms), nie ended_at - started_at (Pausen).
        if hauptGesamt, let d = s.duration_ms {
            let ms: Int = (s.trim_end_ms ?? d) - (s.trim_start_ms ?? 0)
            out.append(StatItem(Loc.t("sd.duration", lang), mmssD(Double(ms) / 1000)))
        }
        // Zusatzzahlen je Sportart (19.10.2026): Fahrten, Fahrzeit, Tempo ganze Fahrt, On-Foil-Anteil.
        if let z = a.sport_zahlen {
            if let f = z.fahrten { out.append(StatItem(Loc.t("sd.rides", lang), "\(f.count)")) }
            if let v = z.fahrzeit_s { out.append(StatItem(Loc.t("sd.movingTime", lang), mmssD(v))) }
            if let v = z.tempo_kmh { out.append(StatItem(Loc.t("sd.avgSpeedRide", lang), String(format: "%.1f km/h", v))) }
            if let v = z.tempo_max_kmh { out.append(StatItem(Loc.t("sd.maxSpeedRide", lang), String(format: "%.1f km/h", v))) }
            if let v = z.foil_anteil, !ohneFoil { out.append(StatItem(Loc.t("sd.foilShare", lang), "\(Int((v * 100).rounded())) %")) }
            // Downwind (12.12.2026, wie im Web): schnellster Kilometer / schnellste 10 km der Session
            if let b = z.schnellste?["1000"] { out.append(StatItem(Loc.t("rec.dwKm1", lang), mmssD(b.s) + String(format: " · %.1f km/h", b.kmh))) }
            if let b = z.schnellste?["10000"] { out.append(StatItem(Loc.t("rec.dwKm10", lang), mmssD(b.s) + String(format: " · %.1f km/h", b.kmh))) }
            // Wave (19.10.2026, wie im Web): Wellen, laengste Welle, Rauspaddeln.
            if let w = z.wellen {
                out.append(StatItem(Loc.t("sd.waves", lang), "\(w.anzahl)"))
                out.append(StatItem(Loc.t("sd.longestWave", lang), mmssD(w.laengste_s) + " · \(Int(w.laengste_m)) m"))
                if let p = w.paddeln_s { out.append(StatItem(Loc.t("sd.paddleTime", lang), mmssD(p))) }
                if w.quelle == "wellen" { out += wellenStats(w) }
            }
        }
        // Ohne Foil keine On-Foil-Strecke/-Zeit (04.11.2026, wie PWA); Strecke, Fahrzeit und Tempo stehen oben.
        if !ohneFoil {
            if let v = a.foiling_distance_m { out.append(StatItem(Loc.t("home.foiling", lang), dist(v))) }
            if let v = a.foiling_time_s { out.append(StatItem(Loc.t("compare.foilTime", lang), mmssD(v))) }
        }
        // Laeufe/Starts (Jan, 01.09.): links die Laeufe, rechts die Startversuche — sonst sieht
        // „2 Laeufe" nach faulem Abend aus, wenn es 15 Anlaeufe waren. Zwei Zahlen aus ZWEI
        // Detektoren (Laeufe = Bewegungsmodell, Versuche = reines GPS), darum: ohne Versuchsdaten
        // oder wenn mehr Laeufe als Versuche herauskommen (im Bestand 15 von 2265 Sessions) nur
        // die Laufzahl statt eines unsinnigen „12/9".
        if !segs.isEmpty {
            if let ver = a.start_attempts, ver > 0, ver >= segs.count {
                out.append(StatItem(Loc.t("stat.runsStarts", lang), "\(segs.count)/\(ver)",
                                    info: Loc.t("stat.runsStartsTip", lang)))
            } else {
                out.append(StatItem(Loc.t("home.runs", lang), "\(segs.count)"))
            }
        }
        if let v = m?.avg_speed_mps { out.append(StatItem(Loc.t("sd.avgSpeed", lang), String(format: "%.1f km/h", v * 3.6))) }
        if let v = a.max_speed_mps { out.append(StatItem(Loc.t("home.topSpeed", lang), String(format: "%.1f km/h", v * 3.6), runIdx: bestSpeedIdx)) }
        // Wake thief: nur die Pumps im gepumpten Teil (20.10.2026). Surffoil: nur beim Rauspumpen (web 6e92ddd1); die
        // Strecke je Pump rechnet das Web weiter mit der Pumpzahl der Analyse.
        if pumpzahlen, let pc = wellePumpen?.pumps ?? a.pump_count {
            let anzeige: Int = wellePumpen?.pumps ?? a.sport_zahlen?.wellen?.pumps_raus ?? pc
            out.append(StatItem(Loc.t("home.pumps", lang), "\(anzeige)"))
            if pc > 0, let fd = a.foiling_distance_m { out.append(StatItem(Loc.t("sd.avgDistPerPump", lang), String(format: "%.1f m", fd / Double(pc)))) }
        }
        if pumpzahlen, let v = m?.avg_pump_hz ?? a.avg_cadence_hz { out.append(StatItem(Loc.t("sd.avgPump", lang), PumpUnit.fmt(v, lang))) }
        // Takt laut Uhr (Suunto/SuuntoPlus, web 6b7055ae): nur ohne eigenen Pump-Takt — die Angabe der Uhr, keine eigene
        // Erkennung; dieselbe Einheit wie die Pumpfrequenz.
        else if let tm = m?.uhr_takt_min, tm > 0 { out.append(StatItem(Loc.t("sd.taktUhr", lang), PumpUnit.fmt(tm / 60, lang))) }
        // Ø Puls auf dem Foil als Hauptzahl, der Gesamtwert (mit Pausen am Ufer) klein darunter — wie die PWA
        // (01.11.2026). Ohne Laeufe gibt es keinen Foil-Wert, dann wie bisher der Gesamtwert.
        // Tippen wechselt zwischen Ø auf dem Foil und Ø gesamt; das Kaestchen oben rechts zeigt den jeweils ANDEREN Wert
        // (web PulsStat, 04.11.2026). Bewusst nicht gemerkt — jede Session startet On-Foil.
        if let hf = m?.avg_hr_foil, hf > 0 {
            let gesamt: (String, String)? = m?.avg_hr.map { (Loc.t("sd.avgHrTotal", lang), String(format: "%.0f", $0)) }
            out.append(StatItem(Loc.t("sd.avgHrFoil", lang), String(format: "%.0f", hf), wechsel: gesamt))
        } else if let v = m?.avg_hr, v > 0 { out.append(StatItem(Loc.t("sd.avgHr", lang), String(format: "%.0f", v))) }
        if let v = m?.max_hr, v > 0 { out.append(StatItem(Loc.t("sd.maxHr", lang), String(format: "%.0f", v))) }
        if let i = longestRunIdx, let v = segs[i].duration_s { out.append(StatItem(Loc.t("home.longestRun", lang), mmssD(v), runIdx: i)) }
        if let i = farthestRunIdx, let v = segs[i].distance_m { out.append(StatItem(Loc.t("home.farthestRun", lang), dist(v), runIdx: i)) }
        if pumpzahlen, let i = bestGlideIdx, let v = segs[i].longest_glide_s, v > 0 { out.append(StatItem(Loc.t("home.longestGlide", lang), String(format: "%.1f s", v), runIdx: i)) }
        return out
    }

    /// Ski/Snowboard alpin (05.12.2026, wie web): keine On-Foil-, Pump-, Kadenz-, Watt- und Gleitkacheln. Strecke, Dauer,
    /// Abfahrten (ohne Liftfahrten), Lift, Schwuenge mit links/rechts, hoechste Last (Beschleunigung vor GPS), Tempo, Puls
    /// „auf den Abfahrten", laengste/weiteste Abfahrt.
    private func schneeStats(_ a: Analysis, _ s: SessionDetail) -> [StatItem] {
        let segs: [Segment] = a.segments ?? []
        let m: Metrics? = a.metrics
        var out: [StatItem] = []
        // Ski/Snowboard alpin (web, 07.12.2026): zuerst die Strecke auf Ski/Board ohne Lifte, dann die Gesamtstrecke MIT Lift
        if !istTour, let v = a.foiling_distance_m {
            out.append(StatItem(Loc.t(s.sport_class == "ski_alpin" ? "sd.snowDistSki" : "sd.snowDistBoard", lang), schneeDist(v)))
        }
        if let v = a.total_distance_m { out.append(StatItem(Loc.t(istTour ? "compare.distance" : "sd.totalDistanceLift", lang), schneeDist(v))) }
        if let d = sessionDauer(s) { out.append(StatItem(Loc.t("sd.duration", lang), d)) }
        if istTour { out += tourKacheln(a, m) }
        let erkannt: [Int] = segs.erkannt      // laengste/weiteste/schnellste = Abfahrten
        let abf: Int = m?.abfahrten ?? erkannt.count
        out.append(StatItem(Loc.t("schnee.abfahrten", lang), String(abf)))
        if let lf = m?.lifte, !lf.isEmpty { out.append(StatItem(Loc.t("schnee.lift", lang), liftText(lf))) }
        out += schwungKacheln(m?.schwuenge)
        out += hoehenKacheln(m?.hoehe)
        if let v = m?.avg_speed_mps { out.append(StatItem(Loc.t("sd.avgSpeed", lang), String(format: "%.1f km/h", v * 3.6))) }
        let bestSpeedIdx: Int? = erkannt.max { (segs[$0].max_speed_mps ?? 0) < (segs[$1].max_speed_mps ?? 0) }
        if let v = a.max_speed_mps { out.append(StatItem(Loc.t("home.topSpeed", lang), String(format: "%.1f km/h", v * 3.6), runIdx: bestSpeedIdx)) }
        if let hf = m?.avg_hr_foil, hf > 0 {
            let gesamt: (String, String)? = m?.avg_hr.map { (Loc.t("sd.avgHrTotal", lang), String(format: "%.0f", $0)) }
            out.append(StatItem(Loc.t("schnee.pulsFahrten", lang), String(format: "%.0f", hf), wechsel: gesamt))
        } else if let v = m?.avg_hr, v > 0 { out.append(StatItem(Loc.t("sd.avgHr", lang), String(format: "%.0f", v))) }
        if let v = m?.max_hr, v > 0 { out.append(StatItem(Loc.t("sd.maxHr", lang), String(format: "%.0f", v))) }
        let longestIdx: Int? = erkannt.max { (segs[$0].duration_s ?? 0) < (segs[$1].duration_s ?? 0) }
        let farthestIdx: Int? = erkannt.max { (segs[$0].distance_m ?? 0) < (segs[$1].distance_m ?? 0) }
        if let i = longestIdx, let v = segs[i].duration_s { out.append(StatItem(Loc.t("home.longestRun", lang), fmtLaufDauer(v), runIdx: i)) }
        if let i = farthestIdx, let v = segs[i].distance_m { out.append(StatItem(Loc.t("home.farthestRun", lang), schneeDist(v), runIdx: i)) }
        return out
    }

    /// Aktive Zeit im Zuschnitt (duration_ms), nie ended_at - started_at.
    private func sessionDauer(_ s: SessionDetail) -> String? {
        guard let d = s.duration_ms else { return nil }
        let ms: Int = (s.trim_end_ms ?? d) - (s.trim_start_ms ?? 0)
        return fmtLaufDauer(Double(ms) / 1000)
    }

    /// Skitour (web, 25.12.2026): Aufstieg ohne Pausen, dann Hoehenmeter bergab und Strecke der Abfahrten.
    private func tourKacheln(_ a: Analysis, _ m: Metrics?) -> [StatItem] {
        var out: [StatItem] = []
        if let w = m?.aufstieg {
            if let v = w.hm { out.append(StatItem(Loc.t("sd.elevUphill", lang), String(Int(v.rounded())) + " m")) }
            if let v = w.zeit_s, v > 0 { out.append(StatItem(Loc.t("sd.climbTime", lang), fmtLaufDauer(v))) }
            if let v = w.hm_h { out.append(StatItem(Loc.t("sd.climbRate", lang), String(Int(v.rounded())) + " m/h")) }
        }
        if let v = m?.hoehe?.ab { out.append(StatItem(Loc.t("sd.elevDownhill", lang), String(v) + " m")) }
        if let v = a.foiling_distance_m { out.append(StatItem(Loc.t("sd.descentDist", lang), schneeDist(v))) }
        return out
    }

    /// Seilspringen (web, 26.12.2026): Spruenge und Serien statt Strecke und Tempo.
    private func seilStats(_ a: Analysis, _ s: SessionDetail) -> [StatItem] {
        let segs: [Segment] = a.segments ?? []
        let m: Metrics? = a.metrics
        var out: [StatItem] = []
        if let w = m?.seil {
            let beste: Int? = w.max_lauf.flatMap { segs.indices.contains($0) ? $0 : nil }
            out.append(StatItem(Loc.t("sd.seilLongest", lang), w.max_spruenge.map { String($0) } ?? "–", runIdx: beste,
                                sub: Loc.t("sd.seilJumps", lang)))
            let laengste: Int? = segs.indices.max { (segs[$0].duration_s ?? 0) < (segs[$1].duration_s ?? 0) }
            if let i = laengste, let v = segs[i].duration_s {
                out.append(StatItem(Loc.t("sd.seilLongestTime", lang), fmtLaufDauer(v), runIdx: i))
            }
            out.append(StatItem(Loc.t("sd.seilJumps", lang), String(w.spruenge ?? 0)))
            out.append(StatItem(Loc.t("sd.seilStreaks", lang), String(w.serien ?? 0)))
            out.append(StatItem(Loc.t("sd.seilAttempts", lang), String(w.versuche ?? 0)))
            out.append(StatItem(Loc.t("sd.swRhythm", lang), w.takt_min.map { String(Int($0.rounded())) + " /min" } ?? "–"))
            if let z = w.zeit_s { out.append(StatItem(Loc.t("sd.seilTime", lang), fmtLaufDauer(z))) }
        }
        if let d = sessionDauer(s) { out.append(StatItem(Loc.t("sd.duration", lang), d)) }
        if let v = m?.avg_hr, v > 0 { out.append(StatItem(Loc.t("sd.avgHr", lang), String(format: "%.0f", v))) }
        if let v = m?.max_hr, v > 0 { out.append(StatItem(Loc.t("sd.maxHr", lang), String(format: "%.0f", v))) }
        return out
    }

    private func schneeDist(_ x: Double) -> String { x < 1000 ? "\(Int(x)) m" : String(format: "%.2f km", x / 1000) }

    /// „3 · 12:34" — Zahl der Liftfahrten und ihre Gesamtdauer.
    private func liftText(_ lf: [Liftfahrt]) -> String {
        let summe: Double = lf.reduce(0.0) { (acc: Double, l: Liftfahrt) -> Double in acc + (l.dauer_s ?? 0) }
        return String(lf.count) + " · " + fmtLaufDauer(summe)
    }

    /// Hoehenmeter bergab (Summe der Abfahrten) und hoechster/tiefster Punkt — nur wenn die Datei Hoehe trug (05.12.2026).
    private func hoehenKacheln(_ h: HoehenZahlen?) -> [StatItem] {
        guard let h = h else { return [] }
        var out: [StatItem] = []
        if !istTour, let ab = h.ab {
            out.append(StatItem(Loc.t("schnee.hm", lang), String(ab) + " m", sub: Loc.t("schnee.bergab", lang)))
        }
        if let hi = h.max, let lo = h.min {
            let wert: String = String(hi) + " / " + String(lo) + " m"
            out.append(StatItem(Loc.t("schnee.hoehe", lang), wert, sub: Loc.t("schnee.maxMin", lang)))
        }
        return out
    }

    /// Schwuenge (Anzahl, darunter links/rechts) und hoechste Last in g — nur wenn erkannt.
    private func schwungKacheln(_ sw: SchwungZahlen?) -> [StatItem] {
        guard let sw = sw, let n = sw.n, n > 0 else { return [] }
        var out: [StatItem] = []
        var sub: String? = nil
        if let l = sw.l, let r = sw.r {
            sub = Loc.t("schnee.lr", lang).replacingOccurrences(of: "{l}", with: String(l)).replacingOccurrences(of: "{r}", with: String(r))
        }
        out.append(StatItem(Loc.t("schnee.schwuenge", lang), String(n), sub: sub))
        if let last = sw.acc_max ?? sw.last_max { out.append(StatItem(Loc.t("schnee.lastMax", lang), String(format: "%.2f g", last))) }
        return out
    }

    /// Surffoil (Welle, 28.11.2026, web 6e92ddd1): Wellen innerhalb der Laeufe — Wellentempo, Hoechsttempo auf der Welle,
    /// Wellen am Stueck (ab 2), Zeit auf Wellen (mit Anteil), Rauspumpen, Kurven (Beta) mit Bottom-Turns/Cutbacks.
    private func wellenStats(_ w: Wellen) -> [StatItem] {
        var out: [StatItem] = []
        if let v = w.wellentempo_kmh { out.append(StatItem(Loc.t("sd.waveSpeed", lang), String(format: "%.1f km/h", v))) }
        if let v = w.vmax_kmh { out.append(StatItem(Loc.t("sd.waveMaxSpeed", lang), String(format: "%.1f km/h", v))) }
        if let n = w.verbunden_max, n > 1 { out.append(StatItem(Loc.t("sd.wavesInRow", lang), String(n))) }
        var zeit: String = fmtLaufDauer(w.reiten_s)
        if let an = w.anteil { zeit += " · " + String(Int((an * 100).rounded())) + " %" }
        out.append(StatItem(Loc.t("sd.waveTime", lang), zeit))
        if let r = w.rauspumpen_s { out.append(StatItem(Loc.t("sd.pumpOutTime", lang), fmtLaufDauer(r))) }
        if let k = w.kurven, k > 0 {
            let sub: String = Loc.t("sd.waveTurnsSub", lang)
                .replacingOccurrences(of: "{b}", with: String(w.bottom_turns ?? 0))
                .replacingOccurrences(of: "{c}", with: String(w.cutbacks ?? 0))
            out.append(StatItem(Loc.t("sd.waveTurns", lang), String(k), sub: sub))
        }
        return out
    }

    /// Paddelschlaege + Paddle-up-Versuche (SUP, 20.10.2026).
    private func ladePaddel() async {
        paddel = nil; wellePumpen = nil; welleOzean = nil; welleOzeanGeladen = false
        if session?.sport_class == "wakethief" { wellePumpen = (try? await Api.sessionWellePumpen(sid)) ?? nil }
        if session?.sport_class == "surf_wave" {
            welleOzean = (try? await Api.sessionWelleOzean(sid)) ?? nil
            welleOzeanGeladen = true
        }
        guard session?.sport_class == "sup_paddle" || session?.sport_class == "sup" else { return }
        paddel = (try? await Api.sessionPaddel(sid)) ?? nil
    }

    /// Wind am Spot + Wenden/Halsen holen — nur fuer Wind-Sportarten (Profil gruppe=wind).
    private func ladeWind() async {
        windInfo = nil; manoever = nil; windHinweisWeg = false
        // Seit 13.11.2026 auch Pumpfoil: nur der Wind (Fairness-Kontext), keine Wenden/Halsen.
        let istWind = session?.sport_profil?.gruppe == "wind"
        let istPump = (session?.sport_class ?? "pumpfoil") == "pumpfoil"
        guard istWind || istPump else { return }
        let wa = try? await Api.sessionWind(sid)
        windInfo = wa?.wind; windVergleich = wa?.vergleich
        if istWind { manoever = try? await Api.sessionManoever(sid) }
    }

    /// Misslungene Startversuche fuer die Karte. Nur einmal je Session, und nur wenn der
    /// Schalter an ist; `attempts == []` heisst „geholt, es gibt keine" und blendet ihn aus.
    private func ladeVersuche() async {
        guard showAttempts, attempts == nil else { return }
        attempts = (try? await Api.sessionAttempts(sid)) ?? []
    }

    /// Nach einer Aenderung, die der Server in der Antwort spiegelt (Ort verbergen): ohne Cache holen.
    private func frischLaden() async {
        if let fresh = try? await Api.session(sid) { session = fresh; SessionCache.store(fresh) }
    }

    private func load() async {
        loading = true; defer { loading = false }
        // Cache-Treffer (data_version stimmt) -> Detail aus dem Disk-Cache, kein Netz-Fetch.
        let cached = session == nil ? SessionCache.load(id: sid, expectedVersion: shownId == nil ? dataVersion : nil) : nil
        do {
            let s: SessionDetail
            if let cached {
                s = cached
                // Trotzdem kurz nachfragen (07.10.2026): data_version kennt nur die Session selbst, nicht
                // Profil-Standards wie das geerbte Gewicht. Der Server antwortet bei „unveraendert" mit 304
                // (ETag, URLCache prueft nach) — das kostet fast nichts.
                Task {
                    if let fresh = try? await Api.session(sid) {
                        if fresh.id == sid { session = fresh; SessionCache.store(fresh) } else { showSession(fresh.id) }
                    }
                }
            } else {
                s = try await Api.session(sid)
                // Zusammengefuehrt (Garmin, 05.11.2026): der Server leitet die alte ID per 307 auf die neue Session weiter,
                // URLSession folgt selbst -> auf die neue ID umsteigen (wie die PWA die Adresse umstellt), sonst holen
                // Nachbarn, Kurven, Likes die alte. `.task(id: sid)` laedt dann neu.
                if s.id != sid { showSession(s.id); return }
                SessionCache.store(s)
            }
            session = s
            vorwahlAnwenden(s)
            carve = try? await Api.sessionCarves(sid)   // Carve-Bögen (nur Anzeige)
            // Fehlt die Antwort, fehlen nur die zwei Pulsabfall-Spalten — nichts sonst haengt daran.
            trackZeiten = try? await Api.sessionTrackTimes(sid)
            neighbors = try? await Api.sessionNeighbors(sid, query: NachbarFilter.aktuell.query)
            liked = s.liked ?? false
            likeCount = s.like_count ?? 0
            if s.owned == true { perfPunkte = try? await Api.performanceSession(sid, sport: perfStandardSport()) }
            caption = s.caption ?? ""
            photos = (try? await Api.sessionPhotos(sid)) ?? []
            videos = await loadVideos(s)
            gesperrteMedien = (try? await Api.sessionSozial(sid))?.blocked_media ?? 0
            let settings = (try? await Api.settings()) ?? [:]
            // Fahrergewicht fuer die Leistungsrechnung: das des BESITZERS hat Vorrang. Sonst
            // rechnet man die Session eines anderen mit seinem eigenen Gewicht — die Leistung
            // haengt quadratisch davon ab und war damit falsch (Meldung 27.08.). Erst danach das
            // eigene Profil (alter Server ohne das Feld, oder Besitzer ohne Gewichtsangabe).
            weightKg = FoilPhysics.gewichtFuer(s, eigenes: (settings["weight_kg"] as? Int).map(Double.init) ?? 0)
            skalaAuto = (settings["speed_auto"] as? Bool) ?? true
            if let a = (settings["speed_min"] as? NSNumber)?.intValue, let b = (settings["speed_max"] as? NSNumber)?.intValue, b > a {
                skalaVon = a
                skalaBis = b
            }
            if s.owned == true {
                mineIds = Set((settings["my_foils"] as? [Any])?.compactMap { $0 as? Int } ?? [])
                allFoils = (try? await Api.foils()) ?? []
                myStabIds = Set((settings["my_stabs"] as? [Any])?.compactMap { $0 as? Int } ?? [])
                myMasts = (settings["my_masts"] as? [Any])?.compactMap { $0 as? Int } ?? []
                myShims = (settings["my_shims"] as? [Any])?.compactMap { v -> Double? in
                    if let d = v as? Double { return d }
                    if let i = v as? Int { return Double(i) }
                    return nil
                } ?? []
                allStabs = (try? await Api.stabs()) ?? []
                myBoards = (try? await Api.boards()) ?? []
            }
            error = nil
        } catch { self.error = error.localizedDescription }
    }
}

// Melde-Knopf für FREMDE Sessions — an derselben Stelle, an der bei eigenen Sessions die Klassifikations-Felder stehen (wie
// web/src/pages/SessionDetail.tsx). Nur noch „nicht Pumpfoil" (Jan, 24.12.2026): „Melden" entfiel — wirklich Anstoessiges kommt
// per Chat; Fotos, Videos, Kommentare und Spot-Texte haben ihr eigenes Melden.
private struct SessionReportRow: View {
    let sessionId: Int
    let lang: String
    @State private var flagDone = false
    @State private var askNotPumpfoil = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) { zeile }
            .padding(.vertical, 4)
            .confirmationDialog(Loc.t("cls.notPumpfoil", lang), isPresented: $askNotPumpfoil, titleVisibility: .visible) {
                Button(Loc.t("sd.report", lang)) { sendNotPumpfoil() }
                Button(Loc.t("common.cancel", lang), role: .cancel) {}
            } message: { Text(Loc.t("cls.confirmFlag", lang)) }
    }

    // „nicht Pumpfoil" bzw. nach dem Melden nur noch der Dank.
    @ViewBuilder private var zeile: some View {
        if flagDone {
            Text(Loc.t("cls.thanks", lang)).font(.subheadline).foregroundStyle(.secondary)
        } else {
            Button { askNotPumpfoil = true } label: { knopf }
                .buttonStyle(.plain)
        }
    }

    private var knopf: some View {
        HStack(spacing: 5) {
            Image(systemName: "questionmark.circle").font(.caption).foregroundStyle(Color.accentColor)
            Text(Loc.t("cls.notPumpfoil", lang))
        }
        .font(.subheadline)
        .foregroundStyle(Color.secondary)
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(Color.secondary.opacity(0.15))
        .clipShape(RoundedRectangle(cornerRadius: 8))
    }

    // Bewusst OHNE Rückmeldung, ob die Meldung „gezählt" hat (wie PWA): sonst wird das Nachzählen
    // zum Spiel. Der Knopf weicht einfach dem Dank.
    private func sendNotPumpfoil() {
        flagDone = true
        Task { try? await Api.flagNotPumpfoil(sessionId) }
    }
}

/// Tempo gegen das optimale des Foils: blau = langsamer, gruen = passt, rot = schneller; ±20 % ist die Skala (web optimalColor).
func optimalFarbe(_ kmh: Double, _ opt: Double) -> UIColor {
    guard opt > 0 else { return .systemGray }
    let r: Double = kmh / opt
    let spanne: Double = 0.2
    let grad: Double
    if r <= 1 {
        let t: Double = min(max((r - (1 - spanne)) / spanne, 0), 1)
        grad = 220 - t * 80
    } else {
        let t: Double = min(max((r - 1) / spanne, 0), 1)
        grad = 140 - t * 140
    }
    return UIColor(hue: grad / 360, saturation: 0.89, brightness: 0.86, alpha: 1)
}

enum TrackColorMode: String { case speed, optimal, hr, pump, turns, glides, welle }   // welle: Surffoil (28.11.2026)

// Kurvenlage-g -> Farbe (wie Web/turns.ts). Untere Hälfte fix (grün 0,1 → gelb 0,35 → rot 0,6),
// darüber bis gMax (gedeckelt 1,0) rot → magenta → weiß. g<=0.02 = kein Carve (grau).
func carveColor(_ g: Double, _ gMax: Double) -> UIColor {
    if g <= 0.02 { return .systemGray }
    let top = max(0.6, gMax)
    let gc = min(max(g, 0.1), top)
    func lerp(_ a: (Double, Double, Double), _ b: (Double, Double, Double), _ t: Double) -> UIColor {
        let tt = CGFloat(min(max(t, 0), 1))
        return UIColor(red: CGFloat(a.0) + (CGFloat(b.0) - CGFloat(a.0)) * tt,
                       green: CGFloat(a.1) + (CGFloat(b.1) - CGFloat(a.1)) * tt,
                       blue: CGFloat(a.2) + (CGFloat(b.2) - CGFloat(a.2)) * tt, alpha: 1)
    }
    let green = (0.133, 0.773, 0.369), yellow = (0.918, 0.702, 0.031), red = (0.863, 0.149, 0.149)
    let magenta = (0.851, 0.275, 0.937), white = (1.0, 1.0, 1.0)
    if gc <= 0.35 { return lerp(green, yellow, (gc - 0.1) / 0.25) }
    if gc <= 0.6 { return lerp(yellow, red, (gc - 0.35) / 0.25) }
    let f = (gc - 0.6) / (top - 0.6)
    return f <= 0.5 ? lerp(red, magenta, f / 0.5) : lerp(magenta, white, (f - 0.5) / 0.5)
}

// Wert -> Farbe (blau niedrig -> rot hoch).
func uiRampColor(_ t: Double) -> UIColor {
    let tt = min(max(t, 0), 1)
    return UIColor(hue: (1 - tt) * 240 / 360, saturation: 0.85, brightness: 0.95, alpha: 1)
}
// Speed -> Farbe (8..25 km/h), wie Web/Wear/Android.
private func uiSpeedColor(_ kmh: Double, _ skala: (Double, Double) = (8, 25)) -> UIColor {
    uiRampColor((kmh - skala.0) / max(skala.1 - skala.0, 1))
}

// Annotation für einen Pump-Stoß (weißer Punkt auf dem Track).
private class PumpDot: NSObject, MKAnnotation { let coordinate: CLLocationCoordinate2D
    init(_ c: CLLocationCoordinate2D) { coordinate = c } }

/// Stelle der Wiedergabe; `coordinate` ist beobachtbar, damit MapKit die Marke verschiebt statt neu anzulegen.
final class AbspielPunkt: NSObject, MKAnnotation {
    @objc dynamic var coordinate: CLLocationCoordinate2D
    init(_ c: CLLocationCoordinate2D) { coordinate = c }
}

/// SUP: Versuchsnummer am Anfang eines Sprints (bernsteinfarbene runde Marke, wie PWA).
private class NummerPunkt: NSObject, MKAnnotation {
    let coordinate: CLLocationCoordinate2D
    let nr: Int
    init(_ c: CLLocationCoordinate2D, nr: Int) { coordinate = c; self.nr = nr }
}

/// Wende oder Halse (nur Wind-Sportarten); `durch` = auf dem Foil durchgefahren (voll gezeichnet).
private class ManoeverPunkt: NSObject, MKAnnotation {
    let coordinate: CLLocationCoordinate2D
    let wende: Bool
    let durch: Bool
    init(_ c: CLLocationCoordinate2D, wende: Bool, durch: Bool) { coordinate = c; self.wende = wende; self.durch = durch }
}

/// Surffoil (Welle, 28.11.2026, web b98a2783): Kurve auf der Welle fuer die Karte, Lage schon auf der Spur.
struct WellenKurvenMarke {
    let lat: Double
    let lon: Double
    let typ: String
    let text: String
}

private class WellenKurvePunkt: NSObject, MKAnnotation {
    let coordinate: CLLocationCoordinate2D
    let typ: String
    let title: String?
    init(_ c: CLLocationCoordinate2D, typ: String, text: String) { coordinate = c; self.typ = typ; title = text }

    /// Liegt der angetippte View in einer Kurven-Marke (oder ihrer Beschriftung)?
    static func getroffen(_ v: UIView) -> Bool {
        var cur: UIView? = v
        while let c = cur {
            if let av = c as? MKAnnotationView, av.annotation is WellenKurvePunkt { return true }
            cur = c.superview
        }
        return false
    }
}

/// Farben wie im Web (SessionDetail.tsx WELLE_FARBE, PUMP_RAUS_FARBE, WELLEN_KURVE_FARBE).
enum WellenFarben {
    static let welle: UIColor = UIColor(red: 0xe8 / 255.0, green: 0x79 / 255.0, blue: 0xf9 / 255.0, alpha: 1)      // #e879f9
    static let pumpRaus: UIColor = UIColor(red: 0xf5 / 255.0, green: 0x9e / 255.0, blue: 0x0b / 255.0, alpha: 1)   // #f59e0b
    static let ausserhalb: UIColor = UIColor(red: 0x33 / 255.0, green: 0x41 / 255.0, blue: 0x55 / 255.0, alpha: 1) // #334155
    static let bottom: UIColor = UIColor(red: 0xa8 / 255.0, green: 0x55 / 255.0, blue: 0xf7 / 255.0, alpha: 1)     // #a855f7
    static let cutback: UIColor = UIColor(red: 0xf4 / 255.0, green: 0x3f / 255.0, blue: 0x5e / 255.0, alpha: 1)    // #f43f5e
    static let kurve: UIColor = UIColor(red: 0x94 / 255.0, green: 0xa3 / 255.0, blue: 0xb8 / 255.0, alpha: 1)      // #94a3b8

    static func kurveFarbe(_ typ: String) -> UIColor {
        switch typ {
        case "bottom": return bottom
        case "cutback": return cutback
        default: return kurve
        }
    }
}

// Fahrten (Wind): eine Zeile je Fahrt — Dauer, Gesamtstrecke, davon auf dem Foil, Laeufe (wie Web).
/// Eine Spalte der Sportart-Tabellen: Sortierwert (nil = nicht sortierbar) und Zelltext je Zeile.
private struct SortSpalte {
    let label: String
    let wert: ((Int) -> Double?)?
    let zelle: (Int) -> String
    var farbe: ((Int) -> Color)? = nil
}

/// Sortierbare Tabelle fuer die Sportart-Tabellen (Fahrten, Paddle-up-Versuche; 20.10.2026, wie PWA SortTabelle):
/// Ueberschrift antippen -> aufsteigend, nochmal -> absteigend, „#" stellt die Reihenfolge wieder her; fehlende
/// Werte immer unten. Die Zeile behaelt ihre Nummer. Breite Tabellen scrollen waagrecht.
private struct SortTabelleView: View {
    let titel: String
    let n: Int
    let spalten: [SortSpalte]
    @State private var sortKey: Int? = nil
    @State private var auf: Bool = true

    private var reihen: [Int] {
        var r: [Int] = Array(0..<n)
        guard let k = sortKey, let f = spalten[k].wert else { return r }
        r.sort { a, b in
            let va: Double? = f(a), vb: Double? = f(b)
            if va == nil && vb == nil { return a < b }
            guard let x = va else { return false }
            guard let y = vb else { return true }
            if x == y { return a < b }
            return auf ? x < y : x > y
        }
        return r
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(titel).font(.subheadline.weight(.semibold)).padding(.top, 8)
            ScrollView(.horizontal, showsIndicators: false) {
                Grid(alignment: .trailing, horizontalSpacing: 12, verticalSpacing: 3) {
                    kopfZeile
                    ForEach(reihen, id: \.self) { i in zeile(i) }
                }
                .padding(10)
            }
            .background(RoundedRectangle(cornerRadius: 12).fill(Color.secondary.opacity(0.1)))
        }
    }

    private var kopfZeile: some View {
        GridRow {
            Button { sortKey = nil; auf = true } label: { Text("#") }.buttonStyle(.plain)
            ForEach(Array(spalten.enumerated()), id: \.offset) { k, sp in kopf(k, sp) }
        }
        .font(.caption).foregroundStyle(.secondary)
    }

    @ViewBuilder private func kopf(_ k: Int, _ sp: SortSpalte) -> some View {
        let aktiv: Bool = sortKey == k
        let text: String = sp.label + (aktiv ? (auf ? " ▲" : " ▼") : "")
        if sp.wert != nil {
            Button { if aktiv { auf.toggle() } else { sortKey = k; auf = true } } label: {
                Text(text).foregroundStyle(aktiv ? Color.accentColor : Color.secondary)
            }.buttonStyle(.plain)
        } else {
            Text(text)
        }
    }

    private func zeile(_ i: Int) -> some View {
        GridRow {
            Text("\(i + 1)").foregroundStyle(.secondary)
            ForEach(Array(spalten.enumerated()), id: \.offset) { _, sp in
                Text(sp.zelle(i)).foregroundStyle(sp.farbe?(i) ?? Color.primary)
            }
        }
        .font(.subheadline.monospacedDigit())
    }
}

// Wake thief (20.10.2026): auf der Welle gegen gepumpt, zwei buendige Zeilen wie im Web.
private struct WelleKarte: View {
    let w: WellePumpen
    var sport: String? = nil
    let lang: String

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(Loc.t("cls.sport.\(sport ?? "wakethief")", lang)).font(.subheadline.weight(.semibold)).padding(.top, 8)
            tabelle
        }
    }

    private var tabelle: some View {
        Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 4) {
            GridRow {
                HStack(spacing: 6) {
                    RoundedRectangle(cornerRadius: 2).fill(Color(red: 0.91, green: 0.47, blue: 0.98).opacity(0.7)).frame(width: 16, height: 8)
                    Text(Loc.t("sd.onWake", lang)).font(.subheadline.weight(.semibold))
                }
                Text(mmss(w.welle_s)).gridColumnAlignment(.trailing)
                Text(String(format: "%.1f km", Double(w.welle_m) / 1000)).gridColumnAlignment(.trailing)
                Text(w.laengste_welle_s > 0 ? Loc.t("sd.longestT", lang).replacingOccurrences(of: "{t}", with: mmss(w.laengste_welle_s)) : "")
                    .foregroundStyle(.secondary)
            }
            GridRow {
                Text(Loc.t("sd.pumpedPart", lang)).font(.subheadline.weight(.semibold)).padding(.leading, 22)
                Text(mmss(w.gepumpt_s))
                Text(String(format: "%.1f km", Double(w.gepumpt_m) / 1000))
                Text(pumpText).foregroundStyle(.secondary)
            }
        }
        .font(.subheadline.monospacedDigit())
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12).fill(Color.secondary.opacity(0.1)))
    }

    private var pumpText: String {
        var t = "\(w.pumps) " + Loc.t("home.pumps", lang)
        if let r = w.pumps_pro_min { t += " · " + Loc.t("sd.perMin", lang).replacingOccurrences(of: "{n}", with: String(r)) }
        return t
    }

    private func mmss(_ s: Int) -> String { String(format: "%d:%02d", s / 60, s % 60) }
}

// Paddelschlaege + Paddle-up-Versuche (SUP, 20.10.2026) — wie die Tabelle im Web, Spalten buendig.
private struct PaddelKarte: View {
    let p: PaddelAntwort
    var sport: String? = nil
    let lang: String

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            kasten
            // Versuche als sortierbare Tabelle (20.10.2026, wie PWA).
            if !p.versuche.isEmpty {
                SortTabelleView(titel: Loc.t("cls.sport.\(sport ?? "sup_paddle")", lang) + " · " + Loc.t("sd.attempts", lang),
                                n: p.versuche.count, spalten: versuchSpalten)
            }
        }
    }

    private var versuchSpalten: [SortSpalte] {
        let v = p.versuche
        return [
            SortSpalte(label: Loc.t("sd.sprintStrokes", lang), wert: { Double(v[$0].schlaege) }, zelle: { "\(v[$0].schlaege)" }),
            SortSpalte(label: Loc.t("sd.attempts", lang), wert: { v[$0].ergebnis == "foil" ? 2 : (v[$0].ergebnis == "kurz" ? 1 : 0) },
                       zelle: { ergebnis(v[$0]) }, farbe: { farbe(v[$0]) }),
            SortSpalte(label: "Foil", wert: { v[$0].ergebnis == "foil" ? (v[$0].foil_s ?? 0) : nil },
                       zelle: { v[$0].ergebnis == "foil" ? dauer(v[$0].foil_s ?? 0) : "" }),
        ]
    }

    private var kasten: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 8) {
                Text(Loc.t("sd.strokes", lang)).font(.subheadline.weight(.semibold))
                Text(kopf).font(.subheadline)
            }
            if !p.versuche.isEmpty {
                HStack(spacing: 8) {
                    Text(Loc.t("sd.attempts", lang)).font(.subheadline.weight(.semibold))
                    Text(versuchKopf).font(.subheadline)
                }.padding(.top, 4)
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12).fill(Color.secondary.opacity(0.1)))
    }

    private var kopf: String {
        var t = "\(p.schlaege)"
        if let r = p.schlaege_pro_min { t += " · " + Loc.t("sd.perMin", lang).replacingOccurrences(of: "{n}", with: String(r)) }
        // Strecke pro Schlag nur bei SUP ohne Foil (25.10.2026, wie PWA)
        if sport == "sup", let m = p.m_pro_schlag {
            t += " · " + Loc.t("sd.perStroke", lang).replacingOccurrences(of: "{m}", with: String(format: "%.1f", m))
        }
        return t
    }

    private var versuchKopf: String {
        var t = "\(p.versuche.count) · " + Loc.t("sd.attOnFoil", lang).replacingOccurrences(of: "{n}", with: String(p.auf_foil))
        if p.kurz > 0 { t += " · " + Loc.t("sd.attBrief", lang).replacingOccurrences(of: "{n}", with: String(p.kurz)) }
        return t
    }

    private func ergebnis(_ v: PaddelVersuch) -> String {
        switch v.ergebnis {
        case "foil": return Loc.t("sd.onFoil", lang)
        case "kurz": return Loc.t("sd.attShort", lang)
        default: return Loc.t("sd.attNot", lang)
        }
    }

    private func farbe(_ v: PaddelVersuch) -> Color {
        switch v.ergebnis {
        case "foil": return Color.accentColor
        case "kurz": return .orange
        default: return .secondary
        }
    }

    private func dauer(_ s: Double) -> String {
        let n = Int(s)
        return String(format: "%d:%02d", n / 60, n % 60)
    }
}

private struct FahrtenKarte: View {
    let fahrten: [Fahrt]
    var jeFahrt: [ManoeverFahrt] = []
    var sport: String? = nil
    var ohneFoil: Bool = false   // Sportart ohne On-Foil-Fahren (25.10.2026): keine Foil-Spalten, nur Anzahl Wenden/Halsen
    let lang: String

    // Sortierbare Tabelle unter der Karte (20.10.2026, wie PWA): Downwind mit A->B, Wind mit den Kennzahlen je Fahrt.
    var body: some View {
        SortTabelleView(titel: Loc.t("cls.sport.\(sport ?? "other")", lang) + " · " + Loc.t("sd.rides", lang),
                        n: fahrten.count, spalten: spalten)
    }

    private func m(_ i: Int) -> ManoeverFahrt? { jeFahrt.first(where: { $0.t_start_ms == fahrten[i].t_start_ms }) }
    private func km(_ v: Double?) -> String { v.map { String(format: "%.1f", $0 / 1000.0) } ?? "–" }

    private var spalten: [SortSpalte] {
        var sp: [SortSpalte] = [
            SortSpalte(label: Loc.t("sd.colDuration", lang), wert: { fahrten[$0].dauer_s }, zelle: { fmtLaufDauer(fahrten[$0].dauer_s) }),
            SortSpalte(label: Loc.t("sd.colDistance", lang) + " km", wert: { fahrten[$0].strecke_m }, zelle: { km(fahrten[$0].strecke_m) }),
            SortSpalte(label: Loc.t("stat.runs", lang), wert: { Double(fahrten[$0].laeufe) }, zelle: { "\(fahrten[$0].laeufe)" }),
        ]
        if !ohneFoil {
            sp.insert(SortSpalte(label: "Foil km", wert: { fahrten[$0].foil_m }, zelle: { km(fahrten[$0].foil_m) }), at: 2)
        }
        if fahrten.contains(where: { $0.ab_m != nil }) {
            sp.append(SortSpalte(label: "A→B km", wert: { fahrten[$0].ab_m }, zelle: { km(fahrten[$0].ab_m) }))
            sp.append(SortSpalte(label: "A→B km/h", wert: { fahrten[$0].ab_kmh }, zelle: { fahrten[$0].ab_kmh.map { String(format: "%.1f", $0) } ?? "–" }))
            if !ohneFoil {
                sp.append(SortSpalte(label: "Foil %", wert: { fahrten[$0].foil_anteil }, zelle: { fahrten[$0].foil_anteil.map { "\(Int(($0 * 100).rounded())) %" } ?? "–" }))
            }
        }
        // Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km je Fahrt
        if fahrten.contains(where: { $0.schnellste_1000 != nil }) {
            sp.append(SortSpalte(label: "1 km", wert: { fahrten[$0].schnellste_1000?.s }, zelle: { fahrten[$0].schnellste_1000.map { fmtLaufDauer($0.s) } ?? "–" }))
            if fahrten.contains(where: { $0.schnellste_10000 != nil }) {
                sp.append(SortSpalte(label: "10 km", wert: { fahrten[$0].schnellste_10000?.s }, zelle: { fahrten[$0].schnellste_10000.map { fmtLaufDauer($0.s) } ?? "–" }))
            }
        }
        if !jeFahrt.isEmpty {
            if ohneFoil {
                sp.append(SortSpalte(label: Loc.t("sd.tacks", lang), wert: { m($0).map { Double($0.wende) } }, zelle: { i in
                    guard let x = m(i), x.wende > 0 else { return "–" }; return "\(x.wende)" }))
                sp.append(SortSpalte(label: Loc.t("sd.jibes", lang), wert: { m($0).map { Double($0.halse) } }, zelle: { i in
                    guard let x = m(i), x.halse > 0 else { return "–" }; return "\(x.halse)" }))
            } else {
                sp.append(SortSpalte(label: Loc.t("sd.tacks", lang), wert: { m($0).map { Double($0.wende_durch) } }, zelle: { i in
                    guard let x = m(i), x.wende > 0 else { return "–" }; return "\(x.wende_durch) / \(x.wende)" }))
                sp.append(SortSpalte(label: Loc.t("sd.jibes", lang), wert: { m($0).map { Double($0.halse_durch) } }, zelle: { i in
                    guard let x = m(i), x.halse > 0 else { return "–" }; return "\(x.halse_durch) / \(x.halse)" }))
            }
            sp.append(SortSpalte(label: Loc.t("sd.colHeight", lang), wert: { m($0)?.hoehe_m }, zelle: { km(m($0)?.hoehe_m) }))
            sp.append(SortSpalte(label: Loc.t("sd.colVmg", lang) + " km/h", wert: { m($0)?.vmg_max_kmh }, zelle: { m($0)?.vmg_max_kmh.map { String(format: "%.1f", $0) } ?? "–" }))
            sp.append(SortSpalte(label: Loc.t("sd.wind", lang) + " km/h", wert: { m($0)?.wind_kmh }, zelle: { m($0)?.wind_kmh.map { String(format: "%.0f", $0) } ?? "–" }))
        }
        return sp
    }
}

// Wind am Spot (Modellwert, keine Messung am Wasser) + Wenden/Halsen — wie die Wind-Box im Web.
private struct WindKarte: View {
    let w: WindMittel
    let z: ManoeverZahlen?
    var h: Hoehe? = nil
    var vorhersage: Bool = false
    var vg: WindVergleich? = nil
    var ohneFoil: Bool = false   // Sportart ohne On-Foil-Fahren (25.10.2026): nur Anzahl Wenden/Halsen
    let lang: String

    private var pfeil: String {
        let pfeile = ["↑", "↗", "→", "↘", "↓", "↙", "←", "↖"]
        let wohin = (w.richtung + 180) % 360
        return pfeile[((wohin + 22) % 360) / 45]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 8) {
                Text(Loc.t("sd.wind", lang)).font(.subheadline.weight(.semibold))
                Text(String(format: "%.0f–%.0f km/h (%.0f–%.0f kn)", w.kmh_min, w.kmh_max, w.kmh_min / 1.852, w.kmh_max / 1.852))
                    .font(.subheadline)
            }
            Text(boeenZeile).font(.subheadline)
            if vorhersage { Text(Loc.t("sd.windForecast", lang)).font(.footnote).foregroundStyle(.orange) }
            if let vg { Text(vergleichText(vg)).font(.footnote) }
            if let z { zahlen(z) }
            if let h { hoeheZeilen(h) }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12).fill(Color.secondary.opacity(0.1)))
    }

    private func vergleichText(_ v: WindVergleich) -> String {
        Loc.t("sd.windCompare", lang)
            .replacingOccurrences(of: "{a}", with: String(v.wind_von))
            .replacingOccurrences(of: "{b}", with: String(v.wind_bis))
            .replacingOccurrences(of: "{m}", with: String(format: "%.1f", v.foil_kmh_mittel))
            .replacingOccurrences(of: "{n}", with: String(v.sessions))
            .replacingOccurrences(of: "{e}", with: String(format: "%.1f", v.foil_kmh))
    }

    private var boeenZeile: String {
        var t = ""
        if let b = w.boeen_max_kmh { t += Loc.t("sd.windGusts", lang) + String(format: " %.0f km/h · ", b) }
        return t + Loc.t("sd.windFrom", lang) + " \(w.richtung)° " + pfeil
    }

    @ViewBuilder private func zahlen(_ z: ManoeverZahlen) -> some View {
        let wende: String = ohneFoil ? "\(Loc.t("sd.tacks", lang)) \(z.wende.durch + z.wende.ab)"
            : "\(Loc.t("sd.tacks", lang)) \(z.wende.durch) / \(z.wende.durch + z.wende.ab) \(Loc.t("sd.onFoil", lang))"
        let halse: String = ohneFoil ? "\(Loc.t("sd.jibes", lang)) \(z.halse.durch + z.halse.ab)"
            : "\(Loc.t("sd.jibes", lang)) \(z.halse.durch) / \(z.halse.durch + z.halse.ab) \(Loc.t("sd.onFoil", lang))"
        HStack(spacing: 6) { Circle().fill(Color(red: 0.66, green: 0.33, blue: 0.97)).frame(width: 9, height: 9); Text(wende).font(.subheadline) }
            .padding(.top, 4)
        HStack(spacing: 6) { Circle().fill(Color(red: 0.98, green: 0.45, blue: 0.09)).frame(width: 9, height: 9); Text(halse).font(.subheadline) }
        // Drehungen am Stueck (web sd.maxTurnsRun, 26.10.2026)
        if !ohneFoil, let n = z.max_je_lauf, n > 1 {
            Text(Loc.t("sd.maxTurnsRun", lang).replacingOccurrences(of: "{n}", with: String(n))).font(.subheadline)
        }
    }

    // Hoehe laufen (19.10.2026, wie im Web): VMG zum Wind, nur Anzeige.
    @ViewBuilder private func hoeheZeilen(_ h: Hoehe) -> some View {
        Text(Loc.t("sd.upwind", lang)).font(.subheadline.weight(.semibold)).padding(.top, 4)
        Text(hoeheText(h)).font(.subheadline)
    }

    private func hoeheText(_ h: Hoehe) -> String {
        var teile: [String] = []
        teile.append(Loc.t("sd.vmgBest", lang).replacingOccurrences(of: "{v}", with: String(format: "%.1f", h.vmg_max_kmh)))
        if let m = h.vmg_mittel_kmh {
            teile.append(Loc.t("sd.vmgAvg", lang).replacingOccurrences(of: "{v}", with: String(format: "%.1f", m)))
        }
        if let a = h.am_wind_anteil {
            teile.append(Loc.t("sd.upwindShare", lang).replacingOccurrences(of: "{p}", with: String(Int((a * 100).rounded()))))
        }
        teile.append(Loc.t("sd.heightGained", lang).replacingOccurrences(of: "{km}", with: String(format: "%.1f", Double(h.hoehe_m) / 1000.0)))
        if let w = h.winkel_med {
            teile.append(Loc.t("sd.angleToWind", lang).replacingOccurrences(of: "{a}", with: String(w)))
        }
        return teile.joined(separator: " · ")
    }
}

/// Start- bzw. Endpunkt der Spur — nur, wenn keine Laeufe erkannt wurden (dann gibt es keine
/// andere Orientierung auf der Karte).
/// Sprint-Fenster: Start/Ende (`schild` nil) bzw. das Schild „100 m" in der Mitte (web 5d1f97df).
private class SprintMarke: NSObject, MKAnnotation {
    let coordinate: CLLocationCoordinate2D
    let schild: String?
    init(_ c: CLLocationCoordinate2D, schild: String?) { coordinate = c; self.schild = schild }
}

private class EndPunkt: NSObject, MKAnnotation {
    let coordinate: CLLocationCoordinate2D
    let start: Bool
    init(_ c: CLLocationCoordinate2D, start: Bool) { coordinate = c; self.start = start }
}

// Track auf MapKit-Karte: nur die Foiling-Läufe (segments[].i_start..i_end), je Punktpaar
// nach Modus (Speed/Puls/Pump) gefärbt; Nicht-Foiling unsichtbar; optional weiße Pump-Marker.
// iOS-16-tauglich über MKMapView (neue SwiftUI-Map-Polyline-API erst ab iOS 17).
/// Ein Linienzug gleicher Farbe und Breite (TrackMap). Farben gelten als gleich, wenn sich kein
/// Kanal um mehr als 0,04 unterscheidet — fuer das Auge derselbe Ton, fuer MapKit ein Overlay
/// statt Hunderten.
/// GPS-Luecke innerhalb eines Laufs als weiche Kurve — wie web/src/lib/kurve.ts (Jan, 16.10.2026:
/// „wenn es schon als ein Lauf erkannt wurde, dann sollte der gps-track auch durchgehend gezeichnet
/// werden"). Abschnitt i -> i+1, `pts` sind [lon, lat]; ab 12 m Catmull-Rom durch die Nachbarpunkte
/// aus [lo, hi], darunter die Gerade. In Grad gerechnet — auf Dutzenden Metern bedeutungslos verzerrt.
func laufAbschnitt(_ pts: [[Double]], _ i: Int, _ lo: Int, _ hi: Int) -> [CLLocationCoordinate2D] {
    let a = pts[i], b = pts[i + 1]
    let ca = CLLocationCoordinate2D(latitude: a[1], longitude: a[0])
    let cb = CLLocationCoordinate2D(latitude: b[1], longitude: b[0])
    let abstand: Double = CLLocation(latitude: ca.latitude, longitude: ca.longitude)
        .distance(from: CLLocation(latitude: cb.latitude, longitude: cb.longitude))
    if abstand < 12 { return [ca, cb] }
    let v: [Double] = i - 1 >= lo ? pts[i - 1] : a
    let n: [Double] = i + 2 <= hi ? pts[i + 2] : b
    var out: [CLLocationCoordinate2D] = []
    for k in 0...12 {
        let t: Double = Double(k) / 12
        out.append(CLLocationCoordinate2D(latitude: catmullRom(v[1], a[1], b[1], n[1], t),
                                          longitude: catmullRom(v[0], a[0], b[0], n[0], t)))
    }
    return out
}

private func catmullRom(_ p0: Double, _ p1: Double, _ p2: Double, _ p3: Double, _ t: Double) -> Double {
    let t2: Double = t * t
    let t3: Double = t2 * t
    let lin: Double = (-p0 + p2) * t
    let quad: Double = (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
    let kub: Double = (-p0 + 3 * p1 - 3 * p2 + p3) * t3
    return 0.5 * (2 * p1 + lin + quad + kub)
}

struct Strich {
    var coords: [CLLocationCoordinate2D]
    var farbe: UIColor
    var breite: CGFloat

    static func anfuegen(_ liste: inout [Strich], _ a: CLLocationCoordinate2D, _ b: CLLocationCoordinate2D,
                         _ farbe: UIColor, _ breite: CGFloat) {
        if let n = liste.indices.last, liste[n].breite == breite, aehnlich(liste[n].farbe, farbe),
           let ende = liste[n].coords.last, ende.latitude == a.latitude, ende.longitude == a.longitude {
            liste[n].coords.append(b)
            return
        }
        liste.append(Strich(coords: [a, b], farbe: farbe, breite: breite))
    }

    private static func aehnlich(_ x: UIColor, _ y: UIColor) -> Bool {
        var r1: CGFloat = 0, g1: CGFloat = 0, b1: CGFloat = 0, a1: CGFloat = 0
        var r2: CGFloat = 0, g2: CGFloat = 0, b2: CGFloat = 0, a2: CGFloat = 0
        guard x.getRed(&r1, green: &g1, blue: &b1, alpha: &a1), y.getRed(&r2, green: &g2, blue: &b2, alpha: &a2) else {
            return x == y
        }
        let d: CGFloat = 0.04
        return abs(r1 - r2) <= d && abs(g1 - g2) <= d && abs(b1 - b2) <= d && abs(a1 - a2) <= d
    }
}

struct TrackMap: UIViewRepresentable {
    // Karten-Ebene appweit (s. MapTiles.swift). Aenderung loest updateUIView aus.
    @AppStorage(MapTiles.schluessel) private var ebene = MapTiles.karte
    let points: [[Double]]      // [lon,lat]
    let speedsMps: [Double]
    let hr: [Int?]
    let pumpHz: [Double?]
    let segments: [Segment]
    let mode: TrackColorMode
    let hrRange: (Int, Int)
    let pumpRange: (Double, Double)
    let showPumps: Bool
    var showGlides: Bool = false
    let selectedRun: Int?
    let onSelectRun: (Int) -> Void
    /// Misslungene Startversuche als fertige Linien; leer = nicht anzeigen.
    var attempts: [AttemptLine] = []
    var carveArcs: [[[Double]]] = []   // je Carve Punkte [lat,lon,g] — nur im TURNS-Modus
    var carveGMax: Double = 0.6
    /// Wind (Profil karte="ganz"): die ganze Fahrt grau unter den Laeufen (19.10.2026).
    var ganzeFahrt: Bool = false
    /// Tempo-Faerbung in km/h (Profil `tempo_skala`, Standard 8-25 wie bisher).
    var tempoSkala: (Double, Double) = (8, 25)
    /// Wenden (violett) / Halsen (orange); voll = auf dem Foil durchgefahren.
    var manoever: [Manoever] = []
    /// SUP (20.10.2026, wie PWA): Sprints je Versuch [[lat,lon],…]; Paddelschlaege [lat,lon] (ersetzen die Pump-Marker).
    var sprints: [[[Double]]] = []
    var schlaege: [[Double]] = []
    /// Wellen-Band [lon,lat] (Wake thief: Wellenstuecke; Surffoil: erkannte Wellen), breit und halbtransparent magenta
    /// HINTER der farbigen Spur (web 63fdd188, 28.11.2026).
    var wellen: [[[Double]]] = []
    /// Gewertetes Sprint-Fenster (web 5d1f97df/7cc47a32/35833cc5): Spurpunkte [lon,lat] als weisses, halbtransparentes Band
    /// UNTER der farbigen Spur, Start/Ende als magenta Punkte, `sprintSchild` („100 m") in der Mitte. Leer = nichts.
    var sprintBand: [[Double]] = []
    var sprintSchild: String = ""
    /// Sprint-Ebene „1 min"/„100 m" (17.11.2026): je Lauf ein Fenster [lon,lat], gleich gezeichnet wie `sprintBand`;
    /// `ebeneSchild` (Wert) nur mit gewaehltem Lauf, dann gibt es genau ein Fenster.
    var ebeneBaender: [[[Double]]] = []
    var ebeneSchild: String = ""
    /// Farbmodus Welle (Surffoil): je Spurpunkt auf der Welle (magenta) oder Rauspumpen (orange); ausserhalb der Laeufe grau.
    var welleMaske: [Bool] = []
    /// Kurven auf der Welle (Bottom-Turn, Cutback, sonstige) als Marken.
    var wellenKurven: [WellenKurvenMarke] = []
    /// Farbmodus „vs. Optimal": optimales Tempo in km/h, 0 = unbekannt (grau)
    var optimalKmh: Double = 0
    /// Angetippte Gleitphase / Carve [lat,lon]: lila Band unter der Spur, die Karte zoomt darauf
    var hervorBand: [[Double]] = []
    /// Wiedergabe: der Punkt laeuft ueber den Coordinator, ohne dass die Karte neu gebaut wird
    var abspieler: Abspieler? = nil

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> MKMapView {
        let map = MKMapView()
        map.showsScale = true   // dezente Maßstabsleiste (erscheint beim Zoomen), wie Web-Karte (#15)
        map.delegate = context.coordinator
        context.coordinator.schutz = SchutzLader(map: map)   // Schutzgebiete (Schutzgebiete.swift)
        map.isRotateEnabled = false
        map.isPitchEnabled = false
        let tap = UITapGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.handleTap(_:)))
        map.addGestureRecognizer(tap)
        return map
    }

    private func colorAt(_ i: Int) -> UIColor {
        switch mode {
        case .speed:
            return uiSpeedColor((speedsMps.indices.contains(i) ? speedsMps[i] : 0) * 3.6, tempoSkala)
        case .optimal:
            return optimalFarbe((speedsMps.indices.contains(i) ? speedsMps[i] : 0) * 3.6, optimalKmh)
        case .hr:
            // WEISS = hier wurde kein Puls gemessen (wie PWA und Android). Stehengebliebene
            // Werte nimmt die Analyse heraus, sie kommen also als nil an.
            guard let v = (hr.indices.contains(i) ? hr[i] : nil), v > 0 else { return .white }
            return uiRampColor(Double(v - hrRange.0) / Double(max(hrRange.1 - hrRange.0, 1)))
        case .pump:
            guard let v = (pumpHz.indices.contains(i) ? pumpHz[i] : nil) else { return .systemGray }
            return uiRampColor((v - pumpRange.0) / max(pumpRange.1 - pumpRange.0, 1e-6))
        case .turns, .glides:
            return .systemGray   // Basis-Track grau; Carve-Bögen bzw. Gleitphasen kommen farbig darüber
        case .welle:
            return (welleMaske.indices.contains(i) && welleMaske[i]) ? WellenFarben.welle : WellenFarben.pumpRaus
        }
    }

    /// Was die Karte bestimmt. Gleich wie beim letzten Mal -> nichts neu bauen: TrackMap hat eine
    /// Closure-Eigenschaft, SwiftUI ruft updateUIView deshalb bei JEDER Neuzeichnung der Seite auf
    /// (Versuche geladen, Cache-Auffrischung, Farbmodus …). Bei Nicolas_Is 6-h-Lauf (21.766 Punkte,
    /// 08.10.2026) fror die App dabei ein.
    private func signatur() -> String {
        let segs: String = segments.map { "\($0.i_start)-\($0.i_end)-\(($0.pump_idx ?? []).count)" }.joined(separator: ",")
        let a: [Double] = points.first ?? [], b: [Double] = points.last ?? []
        // In typisierte Teile zerlegt (Type-Checker, s. Memory ios-swift-typecheck-hang): eine +-Kette aus
        // Interpolations-Literalen ist EIN Ausdruck fuer den Solver.
        let t1: String = "\(ebene)|\(points.count)|\(a)|\(b)|\(segs)|\(mode)|\(hrRange.0)-\(hrRange.1)|\(pumpRange.0)-\(pumpRange.1)|"
        let t2: String = "\(showPumps)|\(showGlides)|\(ganzeFahrt)|\(tempoSkala.0)-\(tempoSkala.1)|\(manoever.count)|\(sprints.count)|\(schlaege.count)|\(wellen.count)|\(selectedRun ?? -1)|\(attempts.count)|\(carveArcs.count)|\(carveGMax)|\(speedsMps.count)|\(hr.count)|\(pumpHz.count)"
        let t3: String = "|\(sprintBand.count)|\(sprintSchild)|\(ebeneBaender.map { $0.count })|\(ebeneBaender.first?.first ?? [])|\(ebeneSchild)"
        let wb: [Int] = wellen.map { $0.count }
        let aufWelle: Int = welleMaske.filter { $0 }.count
        let t4: String = "|\(wb)|\(welleMaske.count)-\(aufWelle)|\(wellenKurven.count)"
        // Glaettung (1/3/5 s) aendert nur die Werte, nicht die Anzahl -> Summe mit hinein; Optimum und Hervorhebung ebenso.
        let summe: Int = Int((speedsMps.reduce(0, +) * 10).rounded())
        let t5: String = "|\(summe)|\(Int(optimalKmh))|\(hervorBand.count)|\(hervorBand.first ?? [])|\(hervorBand.last ?? [])"
        return t1 + t2 + t3 + t4 + t5
    }

    /// Wellen-Band vor den Laeufen auf die Karte = darunter, nur der Rand schaut hervor (web 63fdd188).
    private func zeichneWellenBand(_ map: MKMapView, _ co: Coordinator) {
        let farbe: UIColor = WellenFarben.welle.withAlphaComponent(0.6)
        for ln in wellen {
            let cs: [CLLocationCoordinate2D] = ln.compactMap { $0.count >= 2 ? CLLocationCoordinate2D(latitude: $0[1], longitude: $0[0]) : nil }
            if cs.count < 2 { continue }
            let pl = MKPolyline(coordinates: cs, count: cs.count)
            co.colors[ObjectIdentifier(pl)] = farbe
            co.widths[ObjectIdentifier(pl)] = 12
            map.addOverlay(pl)
        }
    }

    /// Sprint-Band vor den Laeufen auf die Karte = darunter (die gewaehlte Faerbung bleibt sichtbar).
    /// Event-Sprint und Sprint-Ebene sehen gleich aus.
    private func zeichneSprintBand(_ map: MKMapView, _ co: Coordinator) {
        for band in [sprintBand] + ebeneBaender { zeichneEinBand(map, co, band) }
    }

    private func zeichneEinBand(_ map: MKMapView, _ co: Coordinator, _ band: [[Double]]) {
        let cs: [CLLocationCoordinate2D] = band.compactMap { $0.count >= 2 ? CLLocationCoordinate2D(latitude: $0[1], longitude: $0[0]) : nil }
        guard cs.count >= 2 else { return }
        let pl = MKPolyline(coordinates: cs, count: cs.count)
        co.colors[ObjectIdentifier(pl)] = UIColor(white: 1, alpha: 0.85)
        co.widths[ObjectIdentifier(pl)] = 11
        map.addOverlay(pl)
    }

    /// Start/Ende und Schild ueber der Spur (Annotationen liegen immer ueber den Linien).
    private func zeichneSprintMarken(_ map: MKMapView) {
        zeichneEineMarke(map, sprintBand, sprintSchild)
        for band in ebeneBaender { zeichneEineMarke(map, band, ebeneSchild) }
    }

    private func zeichneEineMarke(_ map: MKMapView, _ band: [[Double]], _ schild: String) {
        let cs: [CLLocationCoordinate2D] = band.compactMap { $0.count >= 2 ? CLLocationCoordinate2D(latitude: $0[1], longitude: $0[0]) : nil }
        guard let erste = cs.first, let letzte = cs.last, cs.count >= 2 else { return }
        map.addAnnotation(SprintMarke(erste, schild: nil))
        map.addAnnotation(SprintMarke(letzte, schild: nil))
        if !schild.isEmpty { map.addAnnotation(SprintMarke(cs[cs.count / 2], schild: schild)) }
    }

    /// Gleitphasen ueber den Laeufen, nur fuer nicht gedimmte Laeufe (wie PWA) — in der TEMPO-Farbe (web 12.11.2026,
    /// Jan: „dann sieht man wie man langsamer wird im glide, und nicht fix blau").
    private func zeichneGleiten(_ map: MKMapView, _ co: Coordinator) {
        guard showGlides, !points.isEmpty else { return }
        let n: Int = points.count
        for (runIdx, seg) in segments.enumerated() {
            if selectedRun != nil && runIdx != selectedRun { continue }
            for g in seg.glides ?? [] where g.count >= 2 {
                let i0: Int = min(max(Int(g[0]), 0), n - 1)
                let i1: Int = min(max(Int(g[1]), i0 + 1), n - 1)
                guard i1 > i0 else { continue }
                for i in i0..<i1 {
                    let cs: [CLLocationCoordinate2D] = [
                        CLLocationCoordinate2D(latitude: points[i][1], longitude: points[i][0]),
                        CLLocationCoordinate2D(latitude: points[i + 1][1], longitude: points[i + 1][0])]
                    let pl = MKPolyline(coordinates: cs, count: 2)
                    let v: Double = speedsMps.indices.contains(i + 1) ? speedsMps[i + 1] : 0
                    co.colors[ObjectIdentifier(pl)] = uiSpeedColor(v * 3.6, tempoSkala)
                    co.widths[ObjectIdentifier(pl)] = 6
                    map.addOverlay(pl)
                }
            }
        }
    }

    /// SUP-Sprints mit Nummer und Paddelschlaege (20.10.2026, wie PWA/Android); das Wellen-Band zeichnet zeichneWellenBand.
    /// Nur ohne ausgewaehlten Lauf. Sprints bernsteinfarben bei ganzer Fahrt, sonst in der gewaehlten
    /// Faerbung (Farbe vom naechsten Track-Punkt).
    private func zeichneSportMarken(_ map: MKMapView, _ co: Coordinator) {
        guard selectedRun == nil else { return }
        let bernstein = UIColor(red: 0.96, green: 0.62, blue: 0.04, alpha: 0.9)
        for (nr, ln) in sprints.enumerated() {
            let cs: [CLLocationCoordinate2D] = ln.compactMap { $0.count >= 2 ? CLLocationCoordinate2D(latitude: $0[0], longitude: $0[1]) : nil }
            guard let erste = cs.first else { continue }
            if cs.count >= 2 {
                for k in 0..<(cs.count - 1) {
                    let farbe: UIColor = (ganzeFahrt || points.isEmpty) ? bernstein : colorAt(naechsterPunkt(cs[k + 1]))
                    let pl = MKPolyline(coordinates: [cs[k], cs[k + 1]], count: 2)
                    co.colors[ObjectIdentifier(pl)] = farbe
                    co.widths[ObjectIdentifier(pl)] = 6
                    map.addOverlay(pl)
                }
            }
            map.addAnnotation(NummerPunkt(erste, nr: nr + 1))
        }
        if showPumps {
            for p in schlaege where p.count >= 2 {
                map.addAnnotation(PumpDot(CLLocationCoordinate2D(latitude: p[0], longitude: p[1])))
            }
        }
    }

    private func naechsterPunkt(_ c: CLLocationCoordinate2D) -> Int {
        var best: Int = 0
        var bd: Double = .greatestFiniteMagnitude
        for (j, p) in points.enumerated() where p.count >= 2 {
            let dla: Double = p[1] - c.latitude
            let dlo: Double = p[0] - c.longitude
            let d: Double = dla * dla + dlo * dlo
            if d < bd { bd = d; best = j }
        }
        return best
    }

    func updateUIView(_ map: MKMapView, context: Context) {
        let co = context.coordinator
        co.onSelectRun = onSelectRun
        co.abspieler = abspieler
        if let a = abspieler {
            a.zuhoerer[ObjectIdentifier(co)] = { [weak co, weak map] in
                guard let co, let map else { return }
                co.punktSetzen(map)
            }
        }
        let sig: String = signatur()
        if sig == co.signatur { return }
        co.signatur = sig
        co.punkt = nil   // faellt gleich mit allen Marken weg und wird am Ende neu gesetzt
        map.mapType = MapTiles.typ(ebene)
        map.removeOverlays(map.overlays.filter { !($0 is SchutzPolygon) })
        map.removeAnnotations(map.annotations)
        co.colors.removeAll(); co.widths.removeAll(); co.dashes.removeAll()
        co.points = points; co.segments = segments
        var all: [CLLocationCoordinate2D] = []
        var sel: [CLLocationCoordinate2D] = []
        // Benachbarte Punktpaare mit (fast) gleicher Farbe und Breite werden EINE Linie, und alle
        // Linien gehen in einem Rutsch auf die Karte. Vorher: eine MKPolyline je Punktpaar.
        var striche: [Strich] = []
        // Ohne erkannte Laeufe (GPS-only, grobes FIT-GPS, oder der Detektor fand nichts): die
        // KOMPLETTE Spur zeichnen, damit man die Fahrt trotzdem sieht — wie die PWA. Groessere
        // Lueckenschwelle, weil grobe Trackpunkte weiter auseinanderliegen.
        if segments.isEmpty {
            var i = 0
            while i < points.count - 1 {
                let a = points[i], b = points[i + 1]
                let ca = CLLocationCoordinate2D(latitude: a[1], longitude: a[0])
                let cb = CLLocationCoordinate2D(latitude: b[1], longitude: b[0])
                let gap = CLLocation(latitude: ca.latitude, longitude: ca.longitude)
                    .distance(from: CLLocation(latitude: cb.latitude, longitude: cb.longitude))
                if gap <= 200 {
                    Strich.anfuegen(&striche, ca, cb, colorAt(i + 1), 5)
                    all.append(ca); all.append(cb)
                }
                i += 1
            }
            // Start gruen, Ende rot — dieselben Marken wie im Web.
            if let erste = points.first, let letzte = points.last, erste.count >= 2, letzte.count >= 2 {
                map.addAnnotation(EndPunkt(CLLocationCoordinate2D(latitude: erste[1], longitude: erste[0]), start: true))
                map.addAnnotation(EndPunkt(CLLocationCoordinate2D(latitude: letzte[1], longitude: letzte[0]), start: false))
            }
        }
        // Wind-Sportarten („Ganze Fahrt"): auch die Stuecke AUSSERHALB der Laeufe, gefaerbt wie die
        // Laeufe — langsame Stuecke erscheinen blau statt als Luecke (Jan, 19.10.2026; vorher grau
        // darunter, auf dem Satellitenbild kaum zu sehen). Mit ausgewaehltem Lauf gedimmt.
        // Eigene Liste, die NACH den Laeufen angehaengt wird -> liegt obendrauf (die langsamen Stuecke
        // sind fast alle an Lauf-Anfang/-Ende, darunter waren sie nicht zu sehen).
        var basis: [Strich] = []
        if ganzeFahrt && !segments.isEmpty {
            var imLauf = [Bool](repeating: false, count: points.count)
            for g in segments {
                let lo = max(0, g.i_start), hi = min(points.count - 1, g.i_end)
                if lo <= hi { for k in lo...hi { imLauf[k] = true } }
            }
            let grau = UIColor.systemGray.withAlphaComponent(0.5)
            var i = 0
            while i < points.count - 1 {
                if !(imLauf[i] && imLauf[i + 1]) {
                    let a = points[i], b = points[i + 1]
                    let ca = CLLocationCoordinate2D(latitude: a[1], longitude: a[0])
                    let cb = CLLocationCoordinate2D(latitude: b[1], longitude: b[0])
                    let gap = CLLocation(latitude: ca.latitude, longitude: ca.longitude)
                        .distance(from: CLLocation(latitude: cb.latitude, longitude: cb.longitude))
                    if gap <= 200 {
                        let f: UIColor = selectedRun != nil ? grau : (mode == .welle ? WellenFarben.ausserhalb : colorAt(i + 1))
                        Strich.anfuegen(&basis, ca, cb, f, 4)
                        all.append(ca); all.append(cb)
                    }
                }
                i += 1
            }
        }
        for (runIdx, seg) in segments.enumerated() {
            let dim = selectedRun != nil && runIdx != selectedRun   // anderer Lauf -> ausgegraut
            let lo = max(0, min(seg.i_start, points.count - 1))
            let hi = max(0, min(seg.i_end, points.count - 1))
            var i = lo
            while i < hi {
                // Im Lauf IMMER durchgehend, GPS-Luecken als Kurve (laufAbschnitt)
                let linie = laufAbschnitt(points, i, lo, hi)
                let farbe: UIColor = dim ? UIColor.systemGray.withAlphaComponent(0.5) : colorAt(i + 1)
                for k in 0..<(linie.count - 1) {
                    Strich.anfuegen(&striche, linie[k], linie[k + 1], farbe, dim ? 2.5 : 5)
                }
                all.append(linie[0]); all.append(linie[linie.count - 1])
                if !dim { sel.append(linie[0]); sel.append(linie[linie.count - 1]) }
                i += 1
            }
            // Pump-Marker nur für den (ggf. ausgewählten) Lauf, nicht für gedimmte. Bei SUP stattdessen
            // die Paddelschlaege (zeichneSportMarken), nicht die Pumps der Pump-Erkennung.
            if showPumps && !dim && schlaege.isEmpty {
                for idx in (seg.pump_idx ?? []) where points.indices.contains(idx) {
                    let p = points[idx]
                    map.addAnnotation(PumpDot(CLLocationCoordinate2D(latitude: p[1], longitude: p[0])))
                }
            }
        }
        striche += basis   // ganze Fahrt obendrauf, s. oben
        let hervorPunkte: [CLLocationCoordinate2D] = hervorBand.compactMap {
            $0.count >= 2 ? CLLocationCoordinate2D(latitude: $0[0], longitude: $0[1]) : nil
        }
        zeichneHervorhebung(map, co, hervorPunkte)   // vor den Laeufen = darunter
        zeichneWellenBand(map, co)   // vor den Laeufen = darunter
        zeichneSprintBand(map, co)   // vor den Laeufen = darunter
        zeichneSprintMarken(map)
        // Wenden/Halsen als Marken (nur ohne ausgewaehlten Lauf).
        if selectedRun == nil {
            for mv in manoever where points.indices.contains(mv.i) {
                let p = points[mv.i]
                map.addAnnotation(ManoeverPunkt(CLLocationCoordinate2D(latitude: p[1], longitude: p[0]),
                                                wende: mv.typ == "wende", durch: mv.durch))
            }
        }
        // Kurven auf der Welle (Surffoil) — schon nach dem gewaehlten Lauf gefiltert (SessionDetailView.wellenKurvenMarken).
        for k in wellenKurven {
            map.addAnnotation(WellenKurvePunkt(CLLocationCoordinate2D(latitude: k.lat, longitude: k.lon), typ: k.typ, text: k.text))
        }
        var linien: [MKPolyline] = []
        for st in striche {
            let pl = MKPolyline(coordinates: st.coords, count: st.coords.count)
            co.colors[ObjectIdentifier(pl)] = st.farbe
            co.widths[ObjectIdentifier(pl)] = st.breite
            linien.append(pl)
        }
        map.addOverlays(linien)
        striche.removeAll()
        zeichneGleiten(map, co)
        zeichneSportMarken(map, co)
        // Startversuche NACH den Laeufen, damit sie darueber liegen: ihre Linien sind duenner,
        // ein Lauf wuerde sie sonst verdecken. Gestrichelt und bernsteinfarben wie in PWA und
        // Android; ausserhalb des ausgewerteten Bereichs feiner gestrichelt und blasser.
        for v in attempts where v.points.count >= 2 {
            let coords: [CLLocationCoordinate2D] = v.points.compactMap {
                $0.count >= 2 ? CLLocationCoordinate2D(latitude: $0[0], longitude: $0[1]) : nil
            }
            if coords.count < 2 { continue }
            let pl = MKPolyline(coordinates: coords, count: coords.count)
            co.colors[ObjectIdentifier(pl)] = UIColor(red: 0.96, green: 0.62, blue: 0.04,
                                                      alpha: v.outside_trim ? 0.6 : 0.85)
            co.widths[ObjectIdentifier(pl)] = 3
            co.dashes[ObjectIdentifier(pl)] = v.outside_trim ? [2, 6] : [5, 5]
            map.addOverlay(pl)
            // Bewusst NICHT in `all`: der Ausschnitt richtet sich nach den Laeufen (wie Android
            // und PWA), sonst zoomt ein Anlauf am Steg die Karte auf.
        }
        // Carve-Bögen (feine 25-Hz-Polylinie je Carve) über dem grauen Basis-Track, je Segment
        // nach Kurvenlage-g gefärbt (wie PWA). Nur im TURNS-Modus.
        if mode == .turns {
            for arc in carveArcs {
                var k = 0
                while k < arc.count - 1 {
                    let p0 = arc[k], p1 = arc[k + 1]
                    if p0.count >= 3 && p1.count >= 3 {
                        let c0 = CLLocationCoordinate2D(latitude: p0[0], longitude: p0[1])   // [lat,lon,g]
                        let c1 = CLLocationCoordinate2D(latitude: p1[0], longitude: p1[1])
                        Strich.anfuegen(&striche, c0, c1, carveColor(p1[2], carveGMax), 6)
                        all.append(c0); all.append(c1)
                    }
                    k += 1
                }
            }
        }
        if !striche.isEmpty {
            var boegen: [MKPolyline] = []
            for st in striche {
                let pl = MKPolyline(coordinates: st.coords, count: st.coords.count)
                co.colors[ObjectIdentifier(pl)] = st.farbe
                co.widths[ObjectIdentifier(pl)] = st.breite
                boegen.append(pl)
            }
            map.addOverlays(boegen)
        }
        // Auf den ausgewählten Lauf zoomen, sonst auf alle Foiling-Läufe.
        let fit = (selectedRun != nil && !sel.isEmpty) ? sel : all
        if hervorPunkte.count >= 2 { map.setRegion(region(fitting: hervorPunkte, mindestens: 0.0005), animated: false) }
        else if !fit.isEmpty { map.setRegion(region(fitting: fit), animated: false) }
        co.punktSetzen(map)
    }

    private func zeichneHervorhebung(_ map: MKMapView, _ co: Coordinator, _ cs: [CLLocationCoordinate2D]) {
        guard cs.count >= 2 else { return }
        let pl = MKPolyline(coordinates: cs, count: cs.count)
        co.colors[ObjectIdentifier(pl)] = UIColor(red: 0.85, green: 0.27, blue: 0.94, alpha: 0.75)
        co.widths[ObjectIdentifier(pl)] = 15
        map.addOverlay(pl)
    }

    // Ausschnitt um die Punkte (13 % Rand, Mindest-Span). Als eigene Methode mit explizit
    // typisierten Zwischenwerten: die Literal-Arithmetik war der teuerste Teil von updateUIView.
    private func region(fitting fit: [CLLocationCoordinate2D], mindestens: Double = 0.002) -> MKCoordinateRegion {
        let lats: [CLLocationDegrees] = fit.map { $0.latitude }
        let lons: [CLLocationDegrees] = fit.map { $0.longitude }
        let latMin: CLLocationDegrees = lats.min() ?? 0, latMax: CLLocationDegrees = lats.max() ?? 0
        let lonMin: CLLocationDegrees = lons.min() ?? 0, lonMax: CLLocationDegrees = lons.max() ?? 0
        let center = CLLocationCoordinate2D(latitude: (latMin + latMax) / 2, longitude: (lonMin + lonMax) / 2)
        let span = MKCoordinateSpan(latitudeDelta: max((latMax - latMin) * 1.3, mindestens),
                                    longitudeDelta: max((lonMax - lonMin) * 1.3, mindestens))
        return sichereRegion(center, span)   // Kappt zu grosse Spannen, s. SpotsView.swift
    }

    @MainActor final class Coordinator: NSObject, MKMapViewDelegate {

        var schutz: SchutzLader?

        func mapView(_ mapView: MKMapView, regionDidChangeAnimated animated: Bool) { schutz?.ausschnittGeaendert() }
        var colors: [ObjectIdentifier: UIColor] = [:]
        var widths: [ObjectIdentifier: CGFloat] = [:]
        var dashes: [ObjectIdentifier: [NSNumber]] = [:]   // gestrichelt (Startversuche)
        var signatur: String = ""   // s. TrackMap.signatur
        var points: [[Double]] = []
        var segments: [Segment] = []
        var onSelectRun: ((Int) -> Void)?
        weak var abspieler: Abspieler?
        var punkt: AbspielPunkt?

        /// Punkt der Wiedergabe an die aktuelle Stelle setzen (oder wegnehmen) — nur diese eine Marke, nichts sonst.
        func punktSetzen(_ map: MKMapView) {
            guard let a = abspieler, a.aktiv, let k = a.bahn.kopf(a.ms), points.indices.contains(k.i), points.indices.contains(k.j),
                  points[k.i].count >= 2, points[k.j].count >= 2 else {
                if let p = punkt { map.removeAnnotation(p); punkt = nil }
                return
            }
            let x: [Double] = points[k.i]
            let y: [Double] = points[k.j]
            let c = CLLocationCoordinate2D(latitude: x[1] + (y[1] - x[1]) * k.f, longitude: x[0] + (y[0] - x[0]) * k.f)
            if let p = punkt { p.coordinate = c; return }
            let p = AbspielPunkt(c)
            punkt = p
            map.addAnnotation(p)
        }

        func mapView(_ mapView: MKMapView, rendererFor overlay: MKOverlay) -> MKOverlayRenderer {

            if let r = schutz?.renderer(for: overlay) { return r }
            guard let pl = overlay as? MKPolyline else { return MKOverlayRenderer(overlay: overlay) }
            let r = MKPolylineRenderer(polyline: pl)
            r.strokeColor = colors[ObjectIdentifier(pl)] ?? .systemBlue
            r.lineWidth = widths[ObjectIdentifier(pl)] ?? 4
            r.lineDashPattern = dashes[ObjectIdentifier(pl)]
            return r
        }
        func mapView(_ mapView: MKMapView, viewFor annotation: MKAnnotation) -> MKAnnotationView? {
            if annotation is AbspielPunkt {
                let id = "abspiel"
                let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                    ?? MKAnnotationView(annotation: annotation, reuseIdentifier: id)
                v.annotation = annotation
                v.frame = CGRect(x: 0, y: 0, width: 20, height: 20)
                v.backgroundColor = UIColor(red: 0.13, green: 0.83, blue: 0.93, alpha: 1)
                v.layer.cornerRadius = 10
                v.layer.borderColor = UIColor.white.cgColor
                v.layer.borderWidth = 3
                v.isEnabled = false
                v.displayPriority = .required
                v.layer.zPosition = 10
                return v
            }
            if let e = annotation as? EndPunkt {
                let id = "ende"
                let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                    ?? MKAnnotationView(annotation: annotation, reuseIdentifier: id)
                v.annotation = annotation
                v.frame = CGRect(x: 0, y: 0, width: 12, height: 12)
                v.backgroundColor = e.start ? UIColor(red: 0.13, green: 0.77, blue: 0.37, alpha: 1)
                                            : UIColor(red: 0.94, green: 0.27, blue: 0.27, alpha: 1)
                v.layer.cornerRadius = 6
                v.layer.borderColor = UIColor.white.cgColor
                v.layer.borderWidth = 1.5
                v.isEnabled = false
                return v
            }
            if let m = annotation as? ManoeverPunkt {
                let id = "manoever"
                let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                    ?? MKAnnotationView(annotation: annotation, reuseIdentifier: id)
                v.annotation = annotation
                let farbe: UIColor = m.wende ? UIColor(red: 0.66, green: 0.33, blue: 0.97, alpha: 1)
                                             : UIColor(red: 0.98, green: 0.45, blue: 0.09, alpha: 1)
                v.frame = CGRect(x: 0, y: 0, width: 10, height: 10)
                v.backgroundColor = m.durch ? farbe : .clear
                v.layer.cornerRadius = 5
                v.layer.borderColor = farbe.cgColor
                v.layer.borderWidth = 2
                v.isEnabled = false
                return v
            }
            if let k = annotation as? WellenKurvePunkt { return kurveAnsicht(mapView, k) }
            if let m = annotation as? SprintMarke { return sprintAnsicht(mapView, m) }
            if let n = annotation as? NummerPunkt {
                let id = "nummer"
                let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                    ?? MKAnnotationView(annotation: annotation, reuseIdentifier: id)
                v.annotation = annotation
                v.subviews.forEach { $0.removeFromSuperview() }
                v.frame = CGRect(x: 0, y: 0, width: 18, height: 18)
                v.backgroundColor = UIColor(red: 0.96, green: 0.62, blue: 0.04, alpha: 1)
                v.layer.cornerRadius = 9
                let l = UILabel(frame: v.bounds)
                l.text = "\(n.nr)"
                l.textAlignment = .center
                l.font = .systemFont(ofSize: 11, weight: .semibold)
                l.textColor = UIColor(red: 0.06, green: 0.09, blue: 0.16, alpha: 1)
                v.addSubview(l)
                v.isEnabled = false
                return v
            }
            guard annotation is PumpDot else { return nil }
            let id = "pump"
            let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                ?? MKAnnotationView(annotation: annotation, reuseIdentifier: id)
            v.annotation = annotation
            v.frame = CGRect(x: 0, y: 0, width: 9, height: 9)   // sichtbar, aber dezent
            v.backgroundColor = .white
            v.layer.cornerRadius = 4.5
            v.layer.borderColor = UIColor(white: 0.06, alpha: 1).cgColor
            v.layer.borderWidth = 1.5
            v.isEnabled = false
            return v
        }

        /// Sprint-Start/-Ende: kleiner magenta Punkt mit weissem Rand; Schild: weisse Schrift auf magenta, ueber dem Punkt.
        /// Kurve auf der Welle: gefuellter Punkt in der Typ-Farbe; Antippen zeigt Art und Winkel (web Tooltip).
        private func kurveAnsicht(_ mapView: MKMapView, _ k: WellenKurvePunkt) -> MKAnnotationView {
            let id = "wellenKurve"
            let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                ?? MKAnnotationView(annotation: k, reuseIdentifier: id)
            v.annotation = k
            let farbe: UIColor = WellenFarben.kurveFarbe(k.typ)
            v.frame = CGRect(x: 0, y: 0, width: 10, height: 10)
            v.backgroundColor = farbe.withAlphaComponent(0.95)
            v.layer.cornerRadius = 5
            v.layer.borderColor = farbe.cgColor
            v.layer.borderWidth = 2
            v.canShowCallout = true
            v.isEnabled = true
            v.accessibilityLabel = k.title
            return v
        }

        private func sprintAnsicht(_ mapView: MKMapView, _ m: SprintMarke) -> MKAnnotationView {
            let id: String = m.schild == nil ? "sprintPunkt" : "sprintSchild"
            let v = mapView.dequeueReusableAnnotationView(withIdentifier: id)
                ?? MKAnnotationView(annotation: m, reuseIdentifier: id)
            v.annotation = m
            v.subviews.forEach { $0.removeFromSuperview() }
            v.layer.borderColor = UIColor.white.cgColor
            v.isEnabled = false
            v.displayPriority = .required
            if let text = m.schild {
                let l = UILabel()
                l.text = text
                l.font = .systemFont(ofSize: 12, weight: .bold)
                l.textColor = .white
                l.textAlignment = .center
                let g: CGSize = l.intrinsicContentSize
                let w: CGFloat = g.width + 12
                let h: CGFloat = g.height + 4
                v.frame = CGRect(x: 0, y: 0, width: w, height: h)
                l.frame = v.bounds
                v.addSubview(l)
                v.backgroundColor = UIColor(red: 0xa2 / 255.0, green: 0x1c / 255.0, blue: 0xaf / 255.0, alpha: 1)
                v.layer.cornerRadius = 6
                v.layer.borderWidth = 2
                v.centerOffset = CGPoint(x: 0, y: -(h / 2 + 8))
            } else {
                v.frame = CGRect(x: 0, y: 0, width: 10, height: 10)
                v.backgroundColor = UIColor(red: 0xc0 / 255.0, green: 0x26 / 255.0, blue: 0xd3 / 255.0, alpha: 1)
                v.layer.cornerRadius = 5
                v.layer.borderWidth = 2
                v.centerOffset = .zero
            }
            return v
        }

        // Tipp auf die Karte -> nächstgelegenen Foiling-Lauf auswählen (≤ ~40 m am Bildschirm).
        @objc func handleTap(_ g: UITapGestureRecognizer) {
            guard let map = g.view as? MKMapView, let onSel = onSelectRun else { return }
            let pt = g.location(in: map)
            // Kurven-Marke angetippt: deren Beschriftung zeigen, keinen Lauf waehlen (die Auswahl zeichnet die Karte neu).
            if let hit = map.hitTest(pt, with: nil), WellenKurvePunkt.getroffen(hit) { return }
            let coord = map.convert(pt, toCoordinateFrom: map)
            let tapLoc = CLLocation(latitude: coord.latitude, longitude: coord.longitude)
            var best: (run: Int, d: CLLocationDistance)?
            for (runIdx, seg) in segments.enumerated() {
                let lo = max(0, min(seg.i_start, points.count - 1))
                let hi = max(0, min(seg.i_end, points.count - 1))
                guard lo <= hi else { continue }
                for i in lo...hi where points.indices.contains(i) {
                    let p = points[i]
                    let d = tapLoc.distance(from: CLLocation(latitude: p[1], longitude: p[0]))
                    if best == nil || d < best!.d { best = (runIdx, d) }
                }
            }
            // Schwelle relativ zur Zoomstufe: 5 % der sichtbaren Breite.
            let span = map.region.span.longitudeDelta
            let threshM = max(40.0, span * 111_000 * 0.05)
            if let b = best, b.d <= threshM { onSel(b.run) }
        }
    }
}

// Leistungs-Karte: theoretische Pump-Leistung (W) bei Ø- und Top-Speed.
private struct PowerCard: View {
    let analysis: Analysis
    let foil: Foil
    let weightKg: Double
    let lang: String
    /// „Dicke geschaetzt" wie im Web (FoilPower.tsx)
    private var geschaetzt: String { foil.thickness_estimated == true ? " · " + Loc.t("power.estimated", lang) : "" }

    var body: some View {
        let dims = FoilPhysics.FoilDims(spanCm: foil.span_cm, areaCm2: foil.area_cm2, thicknessMm: foil.thickness_mm ?? 0)
        let rider = FoilPhysics.RiderParams(riderWeight: weightKg)
        let pump = analysis.avg_cadence_hz.map { FoilPhysics.PumpParams(pumpFreqHz: $0) }
        let avgKmh: Double? = (analysis.foiling_time_s ?? 0) > 0 && analysis.foiling_distance_m != nil
            ? analysis.foiling_distance_m! / analysis.foiling_time_s! * 3.6 : nil
        let topKmh = analysis.max_speed_mps.map { $0 * 3.6 }
        // Tempo 0 (Session ohne Laeufe, max_speed_mps = 0.0) ergibt in der Physik ∞·0 = NaN, und
        // Int(NaN) beendet die App — so stuerzte jede aussortierte Session ab, sobald Gewicht und
        // Foil-Masse bekannt waren (Peter3, 07.10.2026). Deshalb nur positive, endliche Werte.
        func watt(_ kmh: Double?) -> String {
            guard let kmh, kmh > 0 else { return "–" }
            let p: Double = FoilPhysics.computeFoilPowerAtSpeed(foil: dims, speedKmh: kmh, rider: rider, pump: pump).power
            guard p.isFinite else { return "–" }
            return "\(Int(p.rounded())) W"
        }
        return VStack(alignment: .leading, spacing: 6) {
            Text("\(Loc.t("sd.power", lang)) (\(foil.brand) \(foil.model) \(foil.size))" + geschaetzt)
                .font(.caption).foregroundStyle(.secondary)
            HStack(spacing: 24) {
                VStack(alignment: .leading) {
                    Text(watt(avgKmh)).font(.title3).bold().foregroundStyle(Color.accentColor)
                    Text(Loc.t("sd.atAvg", lang)).font(.caption2).foregroundStyle(.secondary)
                }
                VStack(alignment: .leading) {
                    Text(watt(topKmh)).font(.title3).bold().foregroundStyle(Color.accentColor)
                    Text(Loc.t("sd.atTop", lang)).font(.caption2).foregroundStyle(.secondary)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }
}

// Läufe-Tabelle: je Foiling-Lauf Distanz/Dauer/Ø-/Top-Speed/Pumps. Zeile antippen -> Lauf auswählen
// (Karte zeigt dann nur diesen farbig); ausgewählte Zeile ist hervorgehoben.
private struct RunsTable: View {
    let segments: [Segment]
    let selected: Int?
    let lang: String
    // Puls je Trackpunkt - Quelle fuer den Hoechstpuls je Lauf (s. runsTable).
    var hr: [Int?] = []
    // Echte Session-ms je Track-Punkt, gleich lang wie `hr` (s. passendeZeiten). Ohne sie keine
    // Pulsabfall-Spalten: Auto-Pausen lassen Punkte aus, „Index + 60" ist dann nicht 60 s.
    var zeiten: [Int]? = nil
    // Session-Id fuer die Vergleichs-Spalte (ein Korb-Eintrag ist sessionId + Lauf-Index).
    var sessionId: Int = 0
    // Glaettungsfenster der Detailansicht (1/3/5 s) - dieselbe Wahl wie im Geschwindigkeitsdiagramm,
    // damit die Spalten Max/Min dasselbe zeigen wie die Kurve darueber.
    var win: Int = 3
    // Session-Start + Spot-Zeitzone -> Startuhrzeit des Laufs (PWA: runClock).
    var sessionStart: Date? = nil
    var tz: String? = nil
    // „Uhrzeit verbergen" des Besitzers (17.11.2026): Laufzeiten relativ zum Start („+12:30") statt Uhrzeit.
    var zeitVerborgen: Bool = false
    // Zuschnitt-Beginn und Pausen der Aufnahme — beides braucht es, um aus einer Session-Zeit
    // eine UHRZEIT zu machen (s. Clockmap.swift).
    var trimStartMs: Int? = nil
    var pausen: [[Int]]? = nil
    // Watt je Lauf; nil, wenn Foil-Masse oder Fahrergewicht fehlen - dann entfaellt die Spalte.
    var wattFuer: ((Double?, Double?) -> Int?)? = nil
    // Eigene Session -> je Zeile ein Knopf Lauf aussortieren (wie in der PWA-Lauf-Tabelle).
    var canEdit: Bool = false
    var busy: Bool = false
    var onExclude: ((Int) -> Void)? = nil
    /// „Anfang/Ende kuerzen" (web LaufKuerzen.tsx) — im selben Menue wie das Aussortieren
    var onKuerzen: ((Int) -> Void)? = nil
    /// Wind mit Foil (Web 18.11.2026): „On-foil segments", zugeklappt, Watt-Spalte heisst „Foil drag".
    var zugeklappt: Bool = false
    /// Ski/Snowboard alpin (05.12.2026, web RunsTable `schnee`): Schwung-Spalten statt Min-Tempo, Pump-, Takt-, Watt-, Puls-
    /// verlaufs- und Gleitspalten.
    var schnee: Bool = false
    /// Seilspringen (26.12.2026): Spruenge und Takt statt Strecke und Tempo.
    var seil: Bool = false
    @State private var offenGesetzt: Bool? = nil
    /// Sprint-Ebene (17.11.2026, web cae0d4c8): Kopf „1 min"/„100 m" und Wert je Lauf; leer = Spalte aus.
    var sprintKopf: String = ""
    var sprintTexte: [Int: String] = [:]
    let onSelect: (Int) -> Void

    // Damit ein Wechsel Hz <-> Pumps/min sofort durchschlaegt (s. PumpUnit.swift).
    @AppStorage(PumpUnit.storeKey) private var pumpUnitRaw = "hz"
    // Vergleichskorb: die erste Spalte legt EINZELNE LAEUFE hinein (wie die PWA-Lauf-Tabelle).
    @ObservedObject private var compare = CompareStore.shared
    // Sortieren per Tipp auf die Spaltenueberschrift, wie die PWA (Wunsch eines Fahrers,
    // 10.10.2026): erster Tipp aufsteigend, zweiter absteigend; "#" stellt die Laufreihenfolge
    // wieder her. Fehlende Werte stehen immer unten, Gleichstand bleibt in Laufreihenfolge. Die
    // Zeilen behalten ihren Lauf-Index — Auswahl, Vergleich und Aussortieren haengen am Lauf,
    // nicht an der Position. Nur Bildschirm-Zustand, nichts wird gespeichert.
    @State private var sortKey: String? = nil
    @State private var sortAsc: Bool = true

    /// Eine Spalte: Sortier-Schluessel, Kopf, feste Breite (Kopf und Zellen muessen beim
    /// Waagerecht-Scrollen deckungsgleich bleiben), Sortierwert (die rohe Zahl, nicht der
    /// formatierte Text; nil = fehlt, steht immer unten) und die Zellwert-Funktion.
    private struct Spalte {
        let key: String
        let kopf: String
        let breite: CGFloat
        let sort: (Segment) -> Double?
        let wert: (Int, Segment) -> String
    }

    /// Lauf-Indizes in Anzeige-Reihenfolge (PWA `order`). Ohne Sortierung die Laufreihenfolge.
    private func reihenfolge(_ sp: [Spalte]) -> [Int] {
        let alle: [Int] = segments.zeitfolge()
        guard let key = sortKey, let spalte = sp.first(where: { $0.key == key }) else { return alle }
        let werte: [Double?] = segments.map { spalte.sort($0) }
        let auf = sortAsc
        return alle.sorted { a, b in Self.vorher(a, b, werte, auf) }
    }

    /// true, wenn Lauf a vor Lauf b steht. Fehlende Werte immer unten, Gleichstand nach Index.
    private static func vorher(_ a: Int, _ b: Int, _ werte: [Double?], _ auf: Bool) -> Bool {
        let va = werte[a]
        let vb = werte[b]
        guard let x = va else { return vb == nil && a < b }
        guard let y = vb else { return true }
        if x == y { return a < b }
        return auf ? x < y : x > y
    }

    private func sortBy(_ k: String?) {
        guard let k = k else { sortKey = nil; sortAsc = true; return }
        if sortKey == k { sortAsc.toggle() } else { sortKey = k; sortAsc = true }
    }

    /// Hoechstpuls im Lauf. Identische Logik wie die PWA: ueber i_start..i_end laufen,
    /// nil und 0 ignorieren.
    private func maxHr(_ seg: Segment) -> Int? {
        // i_start/i_end sind hier NICHT optional (Models.swift) - kein guard-let darauf.
        guard !hr.isEmpty else { return nil }
        var m = 0
        var i = max(0, seg.i_start)
        while i <= min(seg.i_end, hr.count - 1) {
            if let v = hr[i], v > m { m = v }
            i += 1
        }
        return m > 0 ? m : nil
    }

    /// Alle gemessenen Pulswerte im Lauf, in Reihenfolge (PWA `hrWerte`, 26.09.2026). Quelle fuer
    /// Start-, Durchschnitts- und Endpuls. Start/Ende = erster/letzter GEMESSENE Wert, nicht
    /// hr[i_start]: am Laufanfang fehlt der Puls oft ein paar Sekunden.
    private func hrWerte(_ seg: Segment) -> [Int] {
        guard !hr.isEmpty else { return [] }
        var out: [Int] = []
        var i = max(0, seg.i_start)
        while i <= min(seg.i_end, hr.count - 1) {
            if let v = hr[i], v > 0 { out.append(v) }
            i += 1
        }
        return out
    }

    private static func bpm(_ v: Int?) -> String { v.map { "\($0) bpm" } ?? "–" }

    /// Pulsabfall nach dem Lauf (Heart Rate Recovery, PWA `hrDrop`, 14.10.2026): Hoechstpuls des
    /// Laufs minus Puls `sek` Sekunden nach Laufende. nil, wenn dort kein Messwert liegt (±5 s:
    /// Auto-Pause, Uhr nicht am Arm, Aufnahme zu Ende) oder der naechste Lauf vorher beginnt —
    /// dann steigt der Puls schon wieder.
    private func hrDrop(_ seg: Segment, _ sek: Int) -> Int? {
        guard let z = zeiten, !hr.isEmpty, seg.i_end >= 0, seg.i_end < z.count else { return nil }
        let ziel: Int = z[seg.i_end] + sek * 1000
        // Naechster Lauf in Zeitfolge = kleinster i_start hinter diesem Laufende.
        let spaeter: [Int] = segments.map { $0.i_start }.filter { $0 > seg.i_end }
        if let n = spaeter.min(), n < z.count, z[n] <= ziel { return nil }
        var best: Int? = nil
        var abst: Int = 5001
        var i = seg.i_end + 1
        while i < z.count && i < hr.count && z[i] <= ziel + 5000 {
            let d: Int = abs(z[i] - ziel)
            if d < abst, let v = hr[i], v > 0 { abst = d; best = v }
            i += 1
        }
        guard let b = best, let top = maxHr(seg) else { return nil }
        return top - b
    }

    /// "−23 bpm" fuer einen Abfall, "+8 bpm" fuer einen Anstieg (PWA `drop`).
    private static func dropText(_ v: Int?) -> String {
        guard let v = v else { return "–" }
        let zeichen: String = v > 0 ? "−" : (v < 0 ? "+" : "")
        return "\(zeichen)\(abs(v)) bpm"
    }

    private func hrMittel(_ seg: Segment) -> Int? {
        let w = hrWerte(seg)
        guard !w.isEmpty else { return nil }
        let summe: Int = w.reduce(0, +)
        return Int((Double(summe) / Double(w.count)).rounded())
    }

    /// Ungerundeter Durchschnittspuls - Sortierwert der Spalte (PWA sortiert ebenfalls ungerundet).
    private func hrMittelRoh(_ seg: Segment) -> Double? {
        let w = hrWerte(seg)
        guard !w.isEmpty else { return nil }
        let summe: Int = w.reduce(0, +)
        return Double(summe) / Double(w.count)
    }

    // Spalten nur zeigen, wenn wenigstens EIN Lauf sie fuellt - sonst stehen dort nur Striche und
    // nehmen Platz weg. Dieselben drei Bedingungen wie die PWA (hasPump / hasHr / showPower).
    private var hatPump: Bool { segments.contains { $0.avg_pump_hz != nil && ($0.pumps ?? 0) > 0 } }
    /// Takt laut Uhr (Suunto, web 6b7055ae): Spalte nur ohne eigenen Pump-Takt.
    private var hatUhrTakt: Bool { !hatPump && segments.contains { $0.uhr_takt_min != nil } }
    private var zeigeMaxHr: Bool { segments.contains { maxHr($0) != nil } }
    private var zeigeDrop: Bool {
        guard zeigeMaxHr, zeiten != nil else { return false }
        return segments.contains { hrDrop($0, 60) != nil || hrDrop($0, 120) != nil }
    }
    private var zeigeWatt: Bool {
        guard let f = wattFuer else { return false }
        return segments.contains { f($0.avg_speed_mps, $0.avg_pump_hz) != nil }
    }

    // Sortierwerte, die mehr als einen Feldzugriff brauchen - eigene Funktionen, damit die
    // Closures in `spalten` klein bleiben (Type-Checker).
    private func wattSort(_ seg: Segment) -> Double? {
        guard let w = wattFuer?(seg.avg_speed_mps, seg.avg_pump_hz) else { return nil }
        return Double(w)
    }

    private static func distProPump(_ seg: Segment) -> Double? {
        guard let d = seg.distance_m, let n = seg.pumps, n > 0 else { return nil }
        return d / Double(n)
    }

    // MARK: Ski/Snowboard-Spalten (web 42f0b6281 + Schnee-Fassung 002)

    /// Ø Puls je Fahrt aus der Spur, sonst der Mittelwert der Erkennung (web hrAvgSchnee).
    private func hrSchnee(_ seg: Segment) -> Double? { hrMittelRoh(seg) ?? seg.v2_hr_bpm }

    /// „13 (5 L / 8 R)".
    private func schwungText(_ seg: Segment) -> String {
        guard let n = seg.sw_n else { return "–" }
        guard let l = seg.sw_l, let r = seg.sw_r else { return String(n) }
        let lr: String = Loc.t("schnee.lr", lang)
            .replacingOccurrences(of: "{l}", with: String(l))
            .replacingOccurrences(of: "{r}", with: String(r))
        return String(n) + " (" + lr + ")"
    }

    private static func gText(_ v: Double?) -> String { v.map { String(format: "%.2f g", $0) } ?? "–" }

    // Skitour mit Vorzeichen: bergauf +, bergab − (web tour)
    private static func tourHm(_ g: Segment) -> Double? { g.hm ?? g.sw_hm_ab.map { -Double($0) } }
    private static func tourPct(_ g: Segment) -> Double? { g.steigung_pct ?? g.sw_gefaelle_pct.map { -$0 } }
    private static func vzText(_ v: Double?) -> String {
        guard let v = v else { return "–" }
        let r: Int = Int(v.rounded())
        let z: String = r > 0 ? "+" : (r < 0 ? "−" : "")
        return z + String(abs(r))
    }

    private func tourSpalten() -> [Spalte] {
        var s: [Spalte] = []
        s.append(Spalte(key: "swHm", kopf: Loc.t("sd.colElev", lang) + " (m)", breite: 66, sort: { Self.tourHm($0) }) { _, seg in
            Self.vzText(Self.tourHm(seg))
        })
        s.append(Spalte(key: "swGef", kopf: Loc.t("sd.colGrade", lang) + " (%)", breite: 66, sort: { Self.tourPct($0) }) { _, seg in
            Self.vzText(Self.tourPct(seg))
        })
        s.append(Spalte(key: "hmh", kopf: "m/h", breite: 50, sort: { $0.hm_h }) { _, seg in
            seg.hm_h.map { String(Int($0.rounded())) } ?? "–"
        })
        return s
    }

    private func seilSpalten() -> [Spalte] {
        var s: [Spalte] = []
        s.append(Spalte(key: "start", kopf: Loc.t("sd.colStart", lang), breite: 66, sort: { $0.t_start_ms }) { _, seg in self.startUhr(seg) })
        s.append(Spalte(key: "spruenge", kopf: Loc.t("sd.seilJumps", lang), breite: 64,
                          sort: { seg in seg.spruenge.map { Double($0) } }) { _, seg in seg.spruenge.map { String($0) } ?? "–" })
        s.append(Spalte(key: "duration", kopf: Loc.t("sd.colDuration", lang), breite: 58, sort: { $0.duration_s }) { _, seg in
            seg.duration_s.map { Self.mmss($0) } ?? "–"
        })
        s.append(Spalte(key: "takt", kopf: Loc.t("sd.swRhythm", lang) + " (/min)", breite: 72, sort: { $0.takt_min }) { _, seg in
            seg.takt_min.map { String(Int($0.rounded())) } ?? "–"
        })
        s.append(Spalte(key: "seilHr", kopf: Loc.t("sd.colHrAvg", lang), breite: 64, sort: { $0.hr_avg }) { _, seg in
            Self.bpm(seg.hr_avg.map { Int($0.rounded()) })
        })
        s.append(Spalte(key: "seilHrMax", kopf: Loc.t("sd.colMaxHr", lang), breite: 64, sort: { $0.hr_max }) { _, seg in
            Self.bpm(seg.hr_max.map { Int($0.rounded()) })
        })
        return s
    }

    private func schneeSpalten() -> [Spalte] {
        func k(_ key: String) -> String { Loc.t(key, lang).replacingOccurrences(of: "{win}", with: "\(win)") }
        var s: [Spalte] = []
        s.append(Spalte(key: "start", kopf: k("sd.colStart"), breite: 66, sort: { $0.t_start_ms }) { _, seg in self.startUhr(seg) })
        s.append(Spalte(key: "distance", kopf: k("sd.colDistance"), breite: 64, sort: { $0.distance_m }) { _, seg in
            seg.distance_m.map { "\(Int($0.rounded())) m" } ?? "–"
        })
        s.append(Spalte(key: "duration", kopf: k("sd.colDuration"), breite: 58, sort: { $0.duration_s }) { _, seg in
            seg.duration_s.map { Self.mmss($0) } ?? "–"
        })
        s.append(Spalte(key: "avg", kopf: k("sd.colAvg"), breite: 58, sort: { $0.avg_speed_mps }) { _, seg in
            Self.eine(seg.avg_speed_mps.map { $0 * 3.6 })
        })
        s.append(Spalte(key: "max", kopf: k("sd.colMax"), breite: 64,
                          sort: { seg in seg.fenster(self.win, "max") }) { _, seg in
            Self.eine(seg.fenster(self.win, "max").map { $0 * 3.6 })
        })
        if segments.contains(where: { $0.sw_n != nil }) {
            s.append(Spalte(key: "swN", kopf: k("schnee.schwuenge"), breite: 104,
                              sort: { seg in seg.sw_n.map { Double($0) } }) { _, seg in self.schwungText(seg) })
        }
        if segments.contains(where: { $0.sw_radius_m != nil }) {
            s.append(Spalte(key: "swR", kopf: k("schnee.radius") + " (m)", breite: 64, sort: { $0.sw_radius_m }) { _, seg in
                seg.sw_radius_m.map { String(Int($0.rounded())) } ?? "–"
            })
        }
        if segments.contains(where: { $0.swLastMax != nil }) {
            s.append(Spalte(key: "swLastMax", kopf: k("schnee.lastMax"), breite: 64, sort: { $0.swLastMax }) { _, seg in
                Self.gText(seg.swLastMax)
            })
        }
        if segments.contains(where: { $0.swLastMittel != nil }) {
            s.append(Spalte(key: "swLastMittel", kopf: k("schnee.lastMittel"), breite: 64, sort: { $0.swLastMittel }) { _, seg in
                Self.gText(seg.swLastMittel)
            })
        }
        if segments.contains(where: { $0.sw_pro_min != nil }) {
            s.append(Spalte(key: "swPm", kopf: k("schnee.proMin"), breite: 70, sort: { $0.sw_pro_min }) { _, seg in
                seg.sw_pro_min.map { String(format: "%.1f", $0) } ?? "–"
            })
        }
        if segments.contains(where: { $0.istAufstieg }) {
            s += tourSpalten()
        } else if segments.contains(where: { $0.sw_hm_ab != nil }) {
            s.append(Spalte(key: "swHm", kopf: k("schnee.hmSpalte"), breite: 58,
                              sort: { seg in seg.sw_hm_ab.map { Double($0) } }) { _, seg in
                seg.sw_hm_ab.map { String($0) } ?? "–"
            })
            s.append(Spalte(key: "swGef", kopf: k("schnee.gefaelle"), breite: 70, sort: { $0.sw_gefaelle_pct }) { _, seg in
                seg.sw_gefaelle_pct.map { String(format: "%.1f", $0) } ?? "–"
            })
        }
        if segments.contains(where: { self.hrSchnee($0) != nil }) {
            s.append(Spalte(key: "hrAvg", kopf: k("sd.colHrAvg"), breite: 64, sort: { seg in self.hrSchnee(seg) }) { _, seg in
                Self.bpm(self.hrSchnee(seg).map { Int($0.rounded()) })
            })
        }
        return s
    }

    /// „Läufe (4)" bzw. bei Ski/Snowboard „Abfahrten (4)".
    private var titelText: String {
        let auf: Int = segments.filter { $0.istAufstieg }.count
        if auf > 0 {
            let ab: String = Loc.t("schnee.abfahrten", lang) + " (" + String(segments.count - auf) + ")"
            return ab + " · " + Loc.t("sd.climbs", lang) + " (" + String(auf) + ")"
        }
        let key: String = seil ? "sd.seilStreaks" : (schnee ? "schnee.abfahrten" : "home.runs")
        return Loc.t(key, lang) + " (" + String(segments.count) + ")"
    }

    private var spalten: [Spalte] {
        if seil { return seilSpalten() }
        if schnee { return schneeSpalten() }
        let einheit = PumpUnit.unitLabel(lang)
        // Die PWA-Keys tragen Platzhalter ({win}, {unit}); Loc.t kennt keine Interpolation.
        func k(_ key: String) -> String {
            Loc.t(key, lang)
                .replacingOccurrences(of: "{win}", with: "\(win)")
                .replacingOccurrences(of: "{unit}", with: einheit)
        }
        var s: [Spalte] = []
        s.append(Spalte(key: "start", kopf: k("sd.colStart"), breite: 66, sort: { $0.t_start_ms }) { _, seg in self.startUhr(seg) })
        // Distanz in Metern, auch oberhalb von 1000 - wie die PWA (Math.round + " m").
        s.append(Spalte(key: "distance", kopf: k("sd.colDistance"), breite: 64, sort: { $0.distance_m }) { _, seg in
            seg.distance_m.map { "\(Int($0.rounded())) m" } ?? "–"
        })
        s.append(Spalte(key: "duration", kopf: k("sd.colDuration"), breite: 58, sort: { $0.duration_s }) { _, seg in
            seg.duration_s.map { Self.mmss($0) } ?? "–"
        })
        s.append(Spalte(key: "avg", kopf: k("sd.colAvg"), breite: 58, sort: { $0.avg_speed_mps }) { _, seg in
            Self.eine(seg.avg_speed_mps.map { $0 * 3.6 })
        })
        s.append(Spalte(key: "max", kopf: k("sd.colMax"), breite: 64,
                          sort: { seg in seg.fenster(self.win, "max") }) { _, seg in
            Self.eine(seg.fenster(self.win, "max").map { $0 * 3.6 })
        })
        s.append(Spalte(key: "min", kopf: k("sd.colMin"), breite: 64,
                          sort: { seg in seg.fenster(self.win, "min") }) { _, seg in
            Self.eine(seg.fenster(self.win, "min").map { $0 * 3.6 })
        })
        if zeigeWatt {
            s.append(Spalte(key: "power", kopf: zugeklappt ? k("sd.colFoilDrag") : k("sd.colPower"), breite: 60,
                              sort: { seg in self.wattSort(seg) }) { _, seg in
                guard let w = self.wattFuer?(seg.avg_speed_mps, seg.avg_pump_hz) else { return "–" }
                return "\(w) W"
            })
        }
        s.append(Spalte(key: "pumps", kopf: k("sd.colPumps"), breite: 54,
                          sort: { seg in seg.pumps.map { Double($0) } }) { _, seg in
            (seg.pumps ?? 0) > 0 ? "\(seg.pumps!)" : "–"
        })
        if hatPump {
            s.append(Spalte(key: "distPerPump", kopf: k("sd.colDistPerPump"), breite: 70,
                              sort: { seg in Self.distProPump(seg) }) { _, seg in
                guard let d = seg.distance_m, let n = seg.pumps, n > 0 else { return "–" }
                return String(format: "%.1f m", d / Double(n))
            })
            s.append(Spalte(key: "avgPump", kopf: k("sd.colAvgPump"), breite: 64,
                              sort: { $0.avg_pump_hz }) { _, seg in
                PumpUnit.fmtValue(seg.avg_pump_hz)
            })
            s.append(Spalte(key: "pumpMax", kopf: k("sd.colPumpMaxMin"), breite: 84,
                              sort: { $0.max_pump_hz }) { _, seg in
                PumpUnit.fmtValue(seg.max_pump_hz) + " / " + PumpUnit.fmtValue(seg.min_pump_hz)
            })
        }
        if hatUhrTakt {
            s.append(Spalte(key: "uhrTakt", kopf: Loc.t("sd.taktUhr", lang) + " (" + einheit + ")", breite: 70,
                              sort: { $0.uhr_takt_min }) { _, seg in
                PumpUnit.fmtValue(seg.uhr_takt_min.map { $0 / 60 })
            })
        }
        // Puls: Start, Durchschnitt, Max, Ende — Reihenfolge wie in der PWA (26.09.2026).
        if zeigeMaxHr {
            s.append(Spalte(key: "hrStart", kopf: k("sd.colHrStart"), breite: 64,
                              sort: { seg in self.hrWerte(seg).first.map { Double($0) } }) { _, seg in
                Self.bpm(self.hrWerte(seg).first)
            })
            s.append(Spalte(key: "hrAvg", kopf: k("sd.colHrAvg"), breite: 64,
                              sort: { seg in self.hrMittelRoh(seg) }) { _, seg in
                Self.bpm(self.hrMittel(seg))
            })
            s.append(Spalte(key: "hrMax", kopf: k("sd.colMaxHr"), breite: 64,
                              sort: { seg in self.maxHr(seg).map { Double($0) } }) { _, seg in
                guard let v = self.maxHr(seg) else { return "–" }
                return "\(v) bpm"
            })
            s.append(Spalte(key: "hrEnd", kopf: k("sd.colHrEnd"), breite: 64,
                              sort: { seg in self.hrWerte(seg).last.map { Double($0) } }) { _, seg in
                Self.bpm(self.hrWerte(seg).last)
            })
        }
        if zeigeDrop {
            for sek in [60, 120] {
                let kopf: String = Loc.t("sd.colHrDrop", lang).replacingOccurrences(of: "{s}", with: "\(sek)")
                s.append(Spalte(key: "hrDrop\(sek)", kopf: kopf, breite: 70,
                                  sort: { seg in self.hrDrop(seg, sek).map { Double($0) } }) { _, seg in
                    Self.dropText(self.hrDrop(seg, sek))
                })
            }
        }
        s.append(Spalte(key: "glide", kopf: k("sd.colGlide"), breite: 70, sort: { $0.longest_glide_s }) { _, seg in
            seg.longest_glide_s.map { String(format: "%.1f s", $0) } ?? "–"
        })
        return s
    }

    var body: some View {
        // Spalten EINMAL bauen und weitergeben: sonst rechnet jede Zeile sie neu, und der
        // Swift-Type-Checker bekommt einen Ausdruck, der ihn minutenlang beschaeftigt.
        let sp = spalten
        let offen: Bool = offenGesetzt ?? !zugeklappt
        return VStack(alignment: .leading, spacing: 4) {
            if zugeklappt {
                Button {
                    offenGesetzt = !offen
                } label: {
                    Text((offen ? "▾ " : "▸ ") + Loc.t("sd.foilSegmentsTitle", lang).replacingOccurrences(of: "{count}", with: String(segments.count)))
                        .font(.caption).foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
            } else {
                Text(titelText)
                    .font(.caption).foregroundStyle(.secondary)
            }
            // WAAGERECHT SCROLLBAR: dreizehn Spalten passen auf kein Handy-Display. Vorher gab es
            // keinen Scroll und nur sechs Spalten, sieben fehlten ganz (Jans Meldung 18.08.).
            if offen { ScrollView(.horizontal, showsIndicators: true) {
                VStack(alignment: .leading, spacing: 0) {
                    kopfZeile(sp)
                    zeilen(sp)
                }
            } }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    private func kopfZeile(_ sp: [Spalte]) -> some View {
        HStack(spacing: 8) {
            // Kopf der Vergleichs-Spalte: nur ein Symbol, wie in der PWA.
            Image(systemName: "arrow.left.arrow.right").font(.caption2)
                .foregroundStyle(.secondary).frame(width: 24)
            // "#" bekommt eine feste, schmale Spalte.
            // Tipp auf "#" stellt die Laufreihenfolge wieder her.
            Button { sortBy(nil) } label: {
                Text("#").font(.caption2).foregroundStyle(.secondary)
                    .frame(width: 28, alignment: .leading)
            }
            .buttonStyle(.borderless)
            if !sprintKopf.isEmpty {
                Text(sprintKopf).font(.caption2).foregroundStyle(Self.sprintFarbe)
                    .frame(width: Self.sprintBreite, alignment: .leading)
            }
            ForEach(Array(sp.enumerated()), id: \.offset) { _, s in
                kopfZelle(s)
            }
            if canEdit { Spacer().frame(width: 30) }
        }
        .padding(.bottom, 3)
    }

    /// Ein Spaltenkopf als Knopf: aktiv in Akzentfarbe mit Pfeil (aufsteigend/absteigend).
    private func kopfZelle(_ s: Spalte) -> some View {
        let aktiv = sortKey == s.key
        let pfeil = aktiv ? (sortAsc ? " ▲" : " ▼") : ""
        let farbe: Color = aktiv ? Color.accentColor : Color.secondary
        return Button { sortBy(s.key) } label: {
            Text(s.kopf + pfeil)
                .font(.caption2).foregroundStyle(farbe)
                .lineLimit(2).minimumScaleFactor(0.75)
                .fixedSize(horizontal: false, vertical: true)
                .frame(width: s.breite, alignment: .leading)
        }
        .buttonStyle(.borderless)
    }

    // `i` ist der Lauf-Index (nicht die Zeilenposition) — alles in der Zeile haengt daran.
    @ViewBuilder private func zeilen(_ sp: [Spalte]) -> some View {
        let order = reihenfolge(sp)
        ForEach(order, id: \.self) { i in
            zeile(i, segments[i], sp)
        }
    }

    private func zeile(_ i: Int, _ seg: Segment, _ sp: [Spalte]) -> some View {
        let sel = selected == i
        return HStack(spacing: 8) {
            compareButton(i)
            Text(segments.laufNr(i)).font(.caption).monospacedDigit().lineLimit(1).fixedSize()
                .foregroundStyle(sel ? Color.accentColor : Color.primary)
                .frame(width: 28, alignment: .leading)
            if !sprintKopf.isEmpty { sprintZelle(i, sel) }
            ForEach(Array(sp.enumerated()), id: \.offset) { _, s in
                Text(s.wert(i, seg))
                    .font(.caption).monospacedDigit()
                    .foregroundStyle(sel ? Color.accentColor : Color.primary)
                    .frame(width: s.breite, alignment: .leading)
            }
            excludeButton(i)
        }
        .padding(.vertical, 5).padding(.horizontal, 4)
        .background(sel ? Color.accentColor.opacity(0.16) : Color.clear)
        .clipShape(RoundedRectangle(cornerRadius: 6))
        .contentShape(Rectangle())
        .onTapGesture { onSelect(i) }
    }

    private static let sprintBreite: CGFloat = 120
    // Sprint-Farbe wie die Event-Kennzeichen: fuchsia-700 hell, fuchsia-300 dunkel.
    private static let sprintFarbe: Color = Color(UIColor { t in
        t.userInterfaceStyle == .dark ? UIColor(red: 0.941, green: 0.671, blue: 0.988, alpha: 1)
                                      : UIColor(red: 0.635, green: 0.110, blue: 0.686, alpha: 1)
    })

    /// Wert der Sprint-Ebene im Lauf; im gewaehlten Lauf in der Akzentfarbe wie der Rest der Zeile (web: dort ohne Fuchsia).
    private func sprintZelle(_ i: Int, _ sel: Bool) -> some View {
        let farbe: Color = sel ? Color.accentColor : Self.sprintFarbe
        return Text(sprintTexte[i] ?? "–")
            .font(.caption.weight(.semibold)).monospacedDigit()
            .foregroundStyle(farbe)
            .frame(width: Self.sprintBreite, alignment: .leading)
    }

    /// Diesen EINEN Lauf in den Vergleichskorb legen bzw. herausnehmen. Eigene Zelle, damit der
    /// Tap nicht die Zeilen-Auswahl umschaltet. Gleiche Bedeutung wie die erste Spalte der
    /// PWA-Lauf-Tabelle: ein Korb-Eintrag ist (sessionId, runIdx).
    private func compareButton(_ i: Int) -> some View {
        let ref = CompareRef(sessionId: sessionId, runIdx: i)
        let drin = compare.contains(ref)
        return Button { compare.toggle(ref) } label: {
            Image(systemName: "arrow.left.arrow.right").font(.caption)
                .foregroundStyle(drin ? Color.accentColor : Color.secondary)
        }
        .buttonStyle(.borderless)
        .frame(width: 24)
        .accessibilityLabel(Loc.t(drin ? "compare.remove" : "compare.add", lang))
    }

    // Eigene Zelle statt Zeilen-Tap: der Knopf schluckt den Tap, die Zeilen-Auswahl bleibt.
    @ViewBuilder private func excludeButton(_ i: Int) -> some View {
        if canEdit && segments.indices.contains(i) && segments[i].istAufstieg {
            Spacer().frame(width: 30)   // Aufstiege sind gerechnet, nicht erkannt: kein Aussortieren/Kuerzen (web)
        } else if canEdit {
            Menu {
                if segments.indices.contains(i), segments[i].t_start_session_ms != nil {
                    Button { onKuerzen?(i) } label: { Label(Loc.t("sd.trimRun", lang), systemImage: "scissors") }
                }
                Button(role: .destructive) { onExclude?(i) } label: { Label(Loc.t("sd.excludeRun", lang), systemImage: "nosign") }
            } label: {
                Image(systemName: "ellipsis.circle").font(.footnote).foregroundStyle(.secondary)
            }
            .tint(.secondary)   // inaktiv grau (nicht cyan) - der Knopf ist eine Nebenaktion
            .disabled(busy)
            .frame(width: 30)
            .accessibilityLabel(Loc.t("sd.excludeRun", lang))
        }
    }

    /// Startuhrzeit des Laufs in Spot-Ortszeit. Zuschnitt UND Pausen sind darin verrechnet —
    /// `t_start_ms` allein taugt dafuer NICHT (s. Clockmap.swift).
    private func startUhr(_ seg: Segment) -> String {
        guard let start = sessionStart else { return "–" }
        guard let ms = Clockmap.laufUhrzeitMs(seg, trimStartMs, pausen) else { return "–" }
        if zeitVerborgen { return TimeFmt.relativ(ms) }
        let f = DateFormatter()
        f.dateFormat = "HH:mm:ss"
        f.timeZone = TimeFmt.zone(tz)
        return f.string(from: start.addingTimeInterval(ms / 1000.0))
    }

    private static func mmss(_ s: Double) -> String { fmtLaufDauer(s) }
    private static func eine(_ v: Double?) -> String { v.map { String(format: "%.1f", $0) } ?? "–" }
}

// Eine Kennzahl-Kachel; runIdx != nil => an einen Lauf gebunden (antippen -> Lauf auswählen).
struct StatItem: Identifiable {
    let label: String
    let value: String
    let runIdx: Int?
    // Stabil, nicht UUID(): buildStats() laeuft im Body, mit UUID() bekaeme jede Kachel bei jedem
    // Neuzeichnen eine neue Identitaet (dasselbe Muster wie RecRow in CommunityView). Labels sind
    // innerhalb einer Session eindeutig.
    /// Erklaertext hinter einem (i) — z. B. was als Startversuch zaehlt.
    let info: String?
    /// Kleine Zusatzzeile unter dem Label.
    let sub: String?
    /// Zweite Ansicht derselben Kachel (Beschriftung, Wert), umgeschaltet per Tipp — Ø Puls auf dem Foil / gesamt.
    let wechsel: (String, String)?
    var id: String { label }
    init(_ label: String, _ value: String, runIdx: Int? = nil, info: String? = nil, sub: String? = nil,
         wechsel: (String, String)? = nil) {
        self.label = label; self.value = value; self.runIdx = runIdx; self.info = info; self.sub = sub
        self.wechsel = wechsel
    }
}

private struct StatTile: View {
    let item: StatItem
    let selected: Bool
    let onTap: () -> Void
    @AppStorage("appLang") private var lang = "de"
    @State private var zeigeInfo = false
    @State private var andere = false   // zweite Ansicht (StatItem.wechsel) gezeigt

    private var wert: String { andere ? (item.wechsel?.1 ?? item.value) : item.value }
    private var beschriftung: String { andere ? (item.wechsel?.0 ?? item.label) : item.label }
    /// Kaestchen oben rechts: der jeweils andere Wert — zeigt, dass man hier tippen kann.
    private var anderer: String? {
        guard let w = item.wechsel else { return nil }
        return andere ? item.value : w.1
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(alignment: .top, spacing: 4) {
                Text(wert).font(.title3).bold().foregroundStyle(Color.accentColor)
                Spacer(minLength: 0)
                if let a = anderer {
                    Text(a).font(.caption2.weight(.medium)).foregroundStyle(.secondary)
                        .padding(.horizontal, 4).padding(.vertical, 1)
                        .background(RoundedRectangle(cornerRadius: 4).fill(Color(.tertiarySystemBackground)))
                }
                if item.info != nil {
                    Button { zeigeInfo = true } label: {
                        Image(systemName: "info.circle").font(.caption).foregroundStyle(.secondary)
                    }
                    .buttonStyle(.plain)
                }
            }
            Text(beschriftung).font(.caption).foregroundStyle(.secondary)
            if let sub = item.sub {
                Text(sub).font(.caption2).foregroundStyle(.secondary)
            }
        }
        .alert(Loc.t("stat.runsStartsInfo", lang), isPresented: $zeigeInfo) {
            Button(Loc.t("common.close", lang), role: .cancel) { }
        } message: {
            Text(item.info ?? "")
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(selected ? Color.accentColor.opacity(0.18) : Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(item.runIdx != nil ? Color.accentColor.opacity(0.35) : .clear, lineWidth: 1))
        .contentShape(Rectangle())
        .onTapGesture {
            if item.wechsel != nil { andere.toggle() } else if item.runIdx != nil { onTap() }
        }
    }
}

// YouTube-Video-ID aus watch?v=, youtu.be/, shorts/, embed/ ziehen (wie web/Android).
func youtubeId(_ url: String?) -> String? {
    guard let url = url, !url.isEmpty else { return nil }
    let patterns = ["[?&]v=([\\w-]{11})", "youtu\\.be/([\\w-]{11})", "shorts/([\\w-]{11})", "embed/([\\w-]{11})"]
    for p in patterns {
        if let r = url.range(of: p, options: .regularExpression) {
            let match = String(url[r])
            if let idr = match.range(of: "[\\w-]{11}$", options: .regularExpression) {
                return String(match[idr])
            }
        }
    }
    return nil
}

// Vollbild-Foto-Ansicht: tippen schließt, bei mehreren Fotos horizontal wischen.
private struct PhotoLightboxView: View {
    let photos: [SessionPhoto]
    let startId: Int
    let onClose: () -> Void
    @State private var sel: Int = 0

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            TabView(selection: $sel) {
                ForEach(photos) { p in
                    NetzBild(url: Api.mediaURL(p.url)) { stand in
                        switch stand {
                        case .da(let img): img.resizable().scaledToFit()
                        default: ProgressView()
                        }
                    }
                    .tag(p.id)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: photos.count > 1 ? .automatic : .never))
        }
        // Sichtbares Schließen-Steuerelement (X oben rechts) — Tap aufs Bild schliesst zusätzlich.
        .overlay(alignment: .topTrailing) {
            Button { onClose() } label: {
                Image(systemName: "xmark.circle.fill")
                    .font(.title)
                    .foregroundStyle(.white.opacity(0.9))
                    .padding(12)
                    .shadow(radius: 4)
            }
        }
        .onTapGesture { onClose() }
        .onAppear { sel = startId }
    }
}


/// Fertige Export-Datei fuers Share-Sheet (`.sheet(item:)` braucht Identifiable).
private struct ExportItem: Identifiable { let id = UUID(); let url: URL }


/// „Ort verbergen" fuer EINE Aufnahme — drei Zustaende, wie die PWA (SessionDetail.tsx OrtSchalter).
struct OrtSchalterView: View {
    let session: SessionDetail
    let lang: String
    let nachher: () async -> Void
    @State private var busy = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Picker(Loc.t("sd.ortLabel", lang), selection: auswahl) {
                Text(Loc.t("sd.ortProfil", lang)).tag("")
                Text(Loc.t("sd.ortZeigen", lang)).tag("show")
                Text(Loc.t("sd.ortVerbergen", lang)).tag("hide")
            }
            .disabled(busy)
            if session.ort_verborgen == true {
                Text(Loc.t("sd.ortAktiv", lang)).font(.callout.weight(.semibold)).foregroundStyle(Color.accentColor)
                // Im Web der Tooltip am Auswahlfeld; seit 18.11.2026 sehen Freunde den echten Ort.
                Text(Loc.t("sd.ortTitle", lang)).font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private var auswahl: Binding<String> {
        Binding(get: { session.ort_sichtbarkeit ?? "" }, set: { neu in setzen(neu) })
    }

    private func setzen(_ neu: String) {
        guard !busy, neu != (session.ort_sichtbarkeit ?? "") else { return }
        busy = true
        Task {
            try? await Api.setOrtSichtbarkeit(session.id, neu)
            await nachher()
            busy = false
        }
    }
}

/// Nach dem Zusammenfuehren: wie viele der Quellen per Link geteilt waren. Die Detailansicht der
/// neuen Session holt die Zahl GENAU EINMAL ab — wie der Navigations-Zustand der PWA (03b0b7da),
/// ein erneutes Oeffnen bringt den Hinweis nicht zurueck.
enum MergeHinweis {
    private static var offen: [Int: Int] = [:]
    private static let lock = NSLock()
    static func merken(_ id: Int, _ n: Int) { lock.lock(); offen[id] = n; lock.unlock() }
    static func abholen(_ id: Int) -> Int {
        lock.lock(); defer { lock.unlock() }
        return offen.removeValue(forKey: id) ?? 0
    }
}

/// Einmaliger, wegklickbarer Hinweis nach dem Zusammenfuehren, s. `MergeHinweis`.
struct MergeLinkHinweisView: View {
    let sessionId: Int
    let lang: String
    @State private var anzahl = 0
    @State private var geholt = false

    var body: some View {
        Group {
            if anzahl > 0 {
                HStack(spacing: 10) {
                    Text(text).font(.subheadline)
                    Spacer(minLength: 4)
                    Button(Loc.t("sd.mergeShareGoneOk", lang)) { anzahl = 0 }
                        .buttonStyle(.borderedProminent)
                }
                .padding(12)
                .background(Color.accentColor.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
            } else {
                // Ohne sichtbaren Inhalt liefe `.onAppear` nicht zuverlaessig
                // (Memory swiftui-leere-group-laedt-nicht).
                Color.clear.frame(height: 0)
            }
        }
        .onAppear {
            guard !geholt else { return }
            geholt = true
            anzahl = MergeHinweis.abholen(sessionId)
        }
    }

    private var text: String {
        anzahl == 1 ? Loc.t("sd.mergeShareGone", lang)
            : Loc.t("sd.mergeShareGoneN", lang).replacingOccurrences(of: "{n}", with: String(anzahl))
    }
}


/// Hinweis „sieht nach einer Wind-Session aus" (19.10.2026, wie im Web): Knopf je Wind-Sportart oder
/// „Nein, passt so" — blendet ihn fuer diese Session auf allen Geraeten aus, ohne etwas zu aendern.
private struct WindHinweisKasten: View {
    let vorschlag: WindVorschlag
    let lang: String
    let nimm: (String) -> Void
    let weg: () -> Void

    private var warum: String {
        let r = vorschlag.regel
        return Loc.t("cls.ruleWhyWind", lang)
            .replacingOccurrences(of: "{dur}", with: String(Int((r?.dauer_med ?? 0).rounded())))
            .replacingOccurrences(of: "{kmh}", with: String(format: "%.1f", r?.tempo_med ?? 0))
            .replacingOccurrences(of: "{foil}", with: String(Int(((r?.anteil_foil ?? 0) * 100).rounded())))
            .replacingOccurrences(of: "{fl}", with: String(format: "%.1f", r?.flaeche_km ?? 0))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(Loc.t("cls.windHint", lang)).font(.subheadline.weight(.semibold)).foregroundStyle(.orange)
            Text(warum).font(.footnote).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                ForEach(vorschlag.sportarten, id: \.self) { sp in
                    Button(Loc.t("cls.sport.\(sp)", lang)) { nimm(sp) }.buttonStyle(.borderedProminent).controlSize(.small)
                }
            }
            Button(Loc.t("cls.windHintNo", lang)) { weg() }.buttonStyle(.bordered).controlSize(.small)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12).fill(Color.orange.opacity(0.1)))
    }
}


// MARK: - Puls-Streifen je Lauf (web CompareHrStrips.tsx, TODO 12.11.2026)

/// Eine Zeile = ein Lauf; waagerecht die Zeit AB LAUFBEGINN, alle Zeilen auf derselben Achse bis zum laengsten Lauf,
/// eingefaerbt nach Puls (absolut) bzw. nach dem Anstieg gegenueber dem ersten gemessenen Puls des Laufs. Die Zeitachse
/// kommt aus der Laufdauer (`duration_s`), NICHT Punkt = Sekunde: Uhren mit intelligenter Aufzeichnung speichern nur etwa
/// alle 2 s (web a707ccb2). Laeufe ohne Puls fehlen ganz. Ziehen zeigt die Werte an der Zeitposition.
struct PulsStreifenKarte: View {
    let segments: [Segment]
    let hr: [Int?]
    let lang: String
    /// Session-Detail (Web 18.11.2026): zugeklappt starten, Tipp auf den Titel klappt auf.
    var zugeklappt: Bool = false
    @AppStorage("hrRise") private var anstieg = false
    @State private var zeiger: Int?
    @State private var offenGesetzt: Bool? = nil
    private var offen: Bool { offenGesetzt ?? !zugeklappt }

    private struct Zeile: Identifiable {
        let id: Int        // Laufindex
        let werte: [Int?]  // ein Wert je Sekunde ab Laufbeginn
        let delta: [Int?]
    }

    private static let zeileH: CGFloat = 13
    private static let luecke: CGFloat = 8

    private var zeilen: [Zeile] {
        var out: [Zeile] = []
        for k in segments.zeitfolge() {
            let g: Segment = segments[k]
            if g.art == "seil" && g.hr_avg == nil { continue }   // Serie vor der ersten Position: die Spur hat dafuer keinen Puls
            if let z = zeile(k, g) { out.append(z) }
        }
        return out
    }

    private func zeile(_ k: Int, _ g: Segment) -> Zeile? {
        guard !hr.isEmpty, g.i_end > g.i_start, let d = g.duration_s, d >= 1 else { return nil }
        let a: Int = max(0, g.i_start)
        let b: Int = min(g.i_end, hr.count - 1)
        guard b > a else { return nil }
        let n: Int = max(1, Int(d.rounded()))
        var w: [Int?] = []
        w.reserveCapacity(n)
        for sek in 0..<n {
            let f: Double = n > 1 ? Double(sek) / Double(n - 1) : 0
            let i: Int = a + Int((f * Double(b - a)).rounded())
            let v: Int? = hr[i]
            w.append((v ?? 0) > 0 ? v : nil)
        }
        guard let erster = w.first(where: { $0 != nil }) ?? nil else { return nil }
        let delta: [Int?] = w.map { v in v.map { $0 - erster } }
        return Zeile(id: k, werte: w, delta: delta)
    }

    var body: some View {
        let zs: [Zeile] = zeilen
        if !zs.isEmpty {
            if offen {
                karte(zs)
            } else {
                Button { offenGesetzt = true } label: {
                    Text("▸ " + titel(zs.count)).font(.subheadline.weight(.semibold))
                }
                .buttonStyle(.plain)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    private func bereich(_ zs: [Zeile]) -> (Int, Int) {
        let alle: [Int] = zs.flatMap { (anstieg ? $0.delta : $0.werte).compactMap { $0 } }
        return (alle.min() ?? 0, max((alle.max() ?? 1), (alle.min() ?? 0) + 1))
    }

    private func karte(_ zs: [Zeile]) -> some View {
        let maxLen: Int = zs.map { $0.werte.count }.max() ?? 1
        let b: (Int, Int) = bereich(zs)
        return VStack(alignment: .leading, spacing: 8) {
            kopf(zs.count, b)
            HStack(alignment: .top, spacing: 6) {
                VStack(alignment: .trailing, spacing: Self.luecke) {
                    ForEach(zs) { z in
                        Text("#" + segments.laufNr(z.id)).font(.caption2).monospacedDigit().foregroundStyle(.secondary)
                            .frame(height: Self.zeileH)
                    }
                }
                VStack(spacing: 2) {
                    streifen(zs, maxLen, b)
                    HStack {
                        Text(Self.dauer(zeiger ?? 0)).fontWeight(zeiger == nil ? .regular : .semibold)
                        Spacer()
                        Text(Self.dauer(maxLen))
                    }
                    .font(.caption2).monospacedDigit().foregroundStyle(.secondary)
                }
                VStack(alignment: .trailing, spacing: Self.luecke) {
                    ForEach(zs) { z in
                        Text(wertText(z)).font(.caption2).monospacedDigit()
                            .frame(width: 40, height: Self.zeileH, alignment: .trailing)
                    }
                }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
    }

    private func titel(_ n: Int) -> String {
        Loc.t("field.2", lang) + " · " + Loc.t("compare.runsTitle", lang).replacingOccurrences(of: "{count}", with: String(n))
    }

    private func kopf(_ n: Int, _ b: (Int, Int)) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            if zugeklappt {
                Button { offenGesetzt = false } label: {
                    Text("▾ " + titel(n)).font(.subheadline.weight(.semibold))
                }
                .buttonStyle(.plain)
            } else {
                Text(titel(n)).font(.subheadline.weight(.semibold))
            }
            HStack(spacing: 8) {
                Picker("", selection: $anstieg) {
                    Text(Loc.t("hr.viewPeak", lang)).tag(false)
                    Text(Loc.t("hr.viewRise", lang)).tag(true)
                }
                .pickerStyle(.segmented)
                .frame(maxWidth: 200)
                Spacer(minLength: 4)
                Text(legendeLinks(b)).font(.caption2).monospacedDigit().foregroundStyle(.secondary)
                LinearGradient(colors: [.blue, .cyan, .green, .yellow, .orange, .red], startPoint: .leading, endPoint: .trailing)
                    .frame(width: 60, height: 8).clipShape(Capsule())
                Text(legendeRechts(b)).font(.caption2).monospacedDigit().foregroundStyle(.secondary)
            }
        }
    }

    private func legendeLinks(_ b: (Int, Int)) -> String {
        guard anstieg else { return String(b.0) }
        return b.0 > 0 ? "+" + String(b.0) : String(b.0)
    }

    private func legendeRechts(_ b: (Int, Int)) -> String {
        (anstieg ? "+" + String(b.1) : String(b.1)) + " bpm"
    }

    private func wertText(_ z: Zeile) -> String {
        guard let i = zeiger, i < z.werte.count else { return "" }
        let v: Int? = anstieg ? z.delta[i] : z.werte[i]
        guard let x = v else { return "–" }
        return anstieg && x > 0 ? "+" + String(x) : String(x)
    }

    private func streifen(_ zs: [Zeile], _ maxLen: Int, _ b: (Int, Int)) -> some View {
        let hoehe: CGFloat = CGFloat(zs.count) * (Self.zeileH + Self.luecke) - Self.luecke
        let rise: Bool = anstieg
        let z0: Int? = zeiger
        return GeometryReader { geo in
            Canvas { ctx, size in
                let breite: CGFloat = size.width / CGFloat(max(maxLen, 1))
                for (r, z) in zs.enumerated() {
                    let y: CGFloat = CGFloat(r) * (Self.zeileH + Self.luecke)
                    let werte: [Int?] = rise ? z.delta : z.werte
                    for (i, v) in werte.enumerated() {
                        guard let x = v else { continue }
                        let t: Double = Double(x - b.0) / Double(max(b.1 - b.0, 1))
                        let rect = CGRect(x: CGFloat(i) * breite, y: y, width: breite + 0.5, height: Self.zeileH)
                        ctx.fill(Path(rect), with: .color(Color(uiColor: pulsRampe(t))))
                    }
                }
                if let i = z0 {
                    let x: CGFloat = (CGFloat(i) + 0.5) * breite
                    ctx.fill(Path(CGRect(x: x, y: 0, width: 1, height: size.height)), with: .color(.primary.opacity(0.7)))
                }
            }
            .contentShape(Rectangle())
            // gleichzeitig mit dem Scrollen der Seite (sonst blockiert der Streifen das Wischen)
            .simultaneousGesture(DragGesture(minimumDistance: 0)
                .onChanged { g in
                    let f: CGFloat = g.location.x / max(geo.size.width, 1)
                    zeiger = max(0, min(maxLen - 1, Int(f * CGFloat(maxLen))))
                }
                .onEnded { _ in zeiger = nil })
        }
        .frame(height: max(hoehe, Self.zeileH))
    }

    private static func dauer(_ n: Int) -> String { String(n / 60) + ":" + String(format: "%02d", n % 60) }
}

/// Puls-Rampe der Streifen: dieselbe wie die Kartenfaerbung (blau niedrig -> rot hoch).
private func pulsRampe(_ t: Double) -> UIColor { uiRampColor(t) }


/// Session-Details › Tempo-Verteilung (web SessionTempo.tsx, 24.11.2026, docs/TEMPO-VERTEILUNG.md Schritt 2): aufklappbar
/// unter der Lauftabelle. Ganze Session, oder — ist ein Lauf gewaehlt — dieser Lauf mit der Session als Vergleichslinie.
/// Der Besitzer kann stattdessen mit seinen uebrigen Sessions auf demselben Foil vergleichen (nur er: das verraet etwas
/// ueber seine anderen Sessions). Gerechnet im Geraet aus den schon geladenen Daten (`tempoHist`, HomeView.swift).
/// Seit 01.12.2026 (web 8b559faa7) fuer ALLE auch „Alle Fahrer auf diesem Foil" und „Alle Fahrer auf …" (Suche), je in der
/// Sportart der Session.
struct SessionTempoKarte: View {
    let sessionId: Int
    let segments: [Segment]
    let speeds1: [Double]
    let selectedRun: Int?
    let foilId: Int?
    let foilLabel: String?
    let eigene: Bool
    let sport: String
    let lang: String
    /// Auf/zu bleibt ueber Sessions hinweg gemerkt (web localStorage `pumpfoil_session_tempo_offen`).
    @AppStorage("sessionTempoOffen") private var offen: Bool = false
    @State private var vgl: String = "auto"          // auto | keiner | foil | community | andere
    @State private var foilReihe: TempoReihe? = nil
    @State private var foilLeer: Bool = false
    @State private var andere: TempoFoilEintrag? = nil
    @State private var suche: Bool = false
    @ObservedObject private var merk = TempoMerk.shared
    /// Alle Fahrer auf diesem bzw. dem gesuchten Foil: Reihe oder „zu wenige" (min_fahrer, fahrer).
    @State private var commReihe: TempoReihe? = nil
    @State private var commZuWenig: (n: Int, m: Int)? = nil

    private var lauf: Int? {
        guard let r = selectedRun, segments.indices.contains(r) else { return nil }
        return r
    }
    private var laufText: String {
        Loc.t("tempo.run", lang).replacingOccurrences(of: "{n}", with: String((lauf ?? 0) + 1))
    }
    private var anderenText: String {
        Loc.t("tempo.sessionOthers", lang).replacingOccurrences(of: "{foil}", with: foilLabel ?? "")
    }
    private var titel: String {
        lauf != nil ? Loc.t("tempo.title", lang) + " · " + laufText : Loc.t("tempo.title", lang)
    }

    var body: some View {
        let ses: (a: [Double], g: [Double]?, g_basis: [Double]?) = tempoHist(segments, speeds1)
        if ses.a.contains(where: { $0 > 0 }) {
            VStack(alignment: .leading, spacing: 8) {
                kopf
                if offen { inhalt(ses) }
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
            .task(id: "\(offen)|\(vgl)") { await foilLaden() }
            .task(id: commSchluessel) { await commLaden() }
            .task(id: "\(offen)|\(sport)|\(merk.ids.count)") {
                if offen { await merk.ladenWennNoetig(); await merk.listeLaden(sport) }
            }
            .sheet(isPresented: $suche) {
                TempoFoilSucheSheet(sport: sport, ohne: foilId, lang: lang) { f in
                    andere = f
                    vgl = "andere"
                }
            }
        }
    }

    private var commId: Int? {
        if vgl == "community" { return foilId }
        if vgl == "andere" { return andere?.id }
        return nil
    }
    private var commLabel: String { vgl == "community" ? (foilLabel ?? "") : (andere?.label ?? "") }
    private var commSchluessel: String { "\(offen)|\(commId ?? -1)|\(sport)" }

    private var kopf: some View {
        Button { offen.toggle() } label: {
            HStack {
                Text(titel).font(.subheadline.weight(.semibold))
                Spacer()
                Image(systemName: "chevron.right").font(.caption).foregroundStyle(.secondary)
                    .rotationEffect(.degrees(offen ? 90 : 0))
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    private func haupt(_ ses: (a: [Double], g: [Double]?, g_basis: [Double]?)) -> TempoReihe {
        if let l = lauf {
            let e: (a: [Double], g: [Double]?, g_basis: [Double]?) = tempoHist([segments[l]], speeds1)
            return TempoReihe(a: e.a, g: e.g, g_basis: e.g_basis, label: laufText)
        }
        return TempoReihe(a: ses.a, g: ses.g, g_basis: ses.g_basis, label: Loc.t("tempo.thisSession", lang))
    }

    private func vergleich(_ ses: (a: [Double], g: [Double]?, g_basis: [Double]?)) -> TempoReihe? {
        if vgl == "foil" { return foilReihe }
        if vgl == "community" || vgl == "andere" { return commReihe }
        if vgl == "auto" && lauf != nil { return TempoReihe(a: ses.a, label: Loc.t("tempo.thisSession", lang)) }
        return nil
    }

    @ViewBuilder private func inhalt(_ ses: (a: [Double], g: [Double]?, g_basis: [Double]?)) -> some View {
        vglWahl
        TempoSucheKnopf(lang: lang) { suche = true }
        TempoVerteilungView(haupt: haupt(ses), vergleich: vergleich(ses), breiteKmh: TEMPO_BREITE_KMH, lang: lang)
        if vgl == "foil" && foilLeer {
            Text(Loc.t("tempo.sessionOthersNone", lang)).font(.caption).foregroundStyle(.secondary)
        }
        if vgl == "community" || vgl == "andere", let z = commZuWenig {
            Text(zuWenigText(z.n, z.m)).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func zuWenigText(_ n: Int, _ m: Int) -> String {
        Loc.t("tempo.communityTooFew", lang).replacingOccurrences(of: "{n}", with: String(n))
            .replacingOccurrences(of: "{m}", with: String(m))
    }

    private var vglWahl: some View {
        HStack(spacing: 4) {
            Text(Loc.t("tempo.compare", lang)).font(.subheadline).foregroundStyle(.secondary)
            Picker(Loc.t("tempo.compare", lang), selection: vglBindung) {
                Text(lauf != nil ? Loc.t("tempo.wholeSession", lang) : "—").tag("auto")
                if lauf != nil { Text("—").tag("keiner") }
                if eigene && foilId != nil { Text(anderenText).tag("foil") }
                if foilId != nil { Text(Loc.t("tempo.compareCommunity", lang)).tag("community") }
                if let a = andere { Text(tempoCommunityOnKurz(a.label, lang)).tag("andere") }
                ForEach(merkFoils) { f in Text(tempoMerkText(f.label, lang)).tag("merk:\(f.id)") }
            }
            .pickerStyle(.menu)
        }
    }

    /// Markierte Vergleichs-Foils (web c09118837) ausser dem Foil der Session und dem schon gesuchten.
    private var merkFoils: [TempoFoilEintrag] { merk.foils(sport).filter { $0.id != foilId && $0.id != andere?.id } }

    /// „merk:<id>" setzt den Vergleich „Alle Fahrer auf …" mit diesem Foil.
    private var vglBindung: Binding<String> {
        Binding(get: { vgl }, set: { v in
            if v.hasPrefix("merk:"), let f = merk.foils(sport).first(where: { "merk:\($0.id)" == v }) {
                andere = f
                vgl = "andere"
            } else {
                vgl = v
            }
        })
    }

    private func commLaden() async {
        commReihe = nil
        commZuWenig = nil
        guard offen, let id = commId else { return }
        let label: String = commLabel
        do {
            let r: TempoFoil = try await Api.tempoFoil(id, sport: sport)
            if r.genug, let a = r.a {
                commReihe = TempoReihe(a: a, label: tempoCommunityOn(label, r.fahrer, lang))
            } else {
                commZuWenig = (r.min_fahrer, r.fahrer)
            }
        } catch {
            // Fehler oder abgebrochener Abruf: keine Vergleichslinie (wie im Web).
        }
    }

    private func foilLaden() async {
        guard offen, vgl == "foil", let f = foilId, foilReihe == nil, !foilLeer else { return }
        do {
            let r: TempoEigen = try await Api.tempoEigen(period: "all", foilId: f, ohneSession: sessionId)
            if r.a.contains(where: { $0 > 0 }) { foilReihe = TempoReihe(a: r.a, label: anderenText) } else { foilLeer = true }
        } catch {
            if !(error is CancellationError) { foilLeer = true }
        }
    }
}
