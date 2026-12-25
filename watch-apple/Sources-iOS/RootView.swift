import SwiftUI

// Auth-Gate: eingeloggt -> Tab-Navigation, sonst Login.
struct RootView: View {
    @EnvironmentObject var session: SessionStore
    @AppStorage("themeMode") private var themeMode = "auto"   // "auto" | "light" | "dark"
    @AppStorage("foil_fontscale") private var schriftStufe = "100"   // "100" | "120" | "150" (Einstellungen › Darstellung)
    @Environment(\.scenePhase) private var scenePhase
    @State private var showSplash = true
    @State private var wasBackground = false
    // Team-Einladungslink (TeamEinladung.swift): offen als Sheet; kam er vor der Anmeldung, wartet er im Merker.
    @State private var einladung: TeamEinladungLink?
    @AppStorage(TeamEinladungLink.merkerKey) private var einladungGemerkt = ""
    var body: some View {
        content
            .preferredColorScheme(preferredScheme)
            .schriftStufe(schriftStufe)
            .ageGate(session: session)   // Declared Age Range (iOS 26+) -> social_allowed ans Backend
            .task { await session.bootstrap() }
            // Liegengebliebene Aufnahme des HANDY-Recorders beim App-Start weiterschicken.
            // Bis 1.1.36 stiess das NUR `RecordView` an: wer nach der Fahrt gleich auf
            // „Verlauf" ging, dessen Aufnahme blieb liegen, bis er den Aufnahme-Bildschirm
            // wieder oeffnete. `drain()` steigt sofort aus, wenn nichts offen ist.
            .task { await PhoneRecorder.shared.drain() }
            // Nur echte Rückkehr aus dem Hintergrund (nicht der Start — den macht bootstrap()).
            .onChange(of: scenePhase) { phase in handleScenePhase(phase) }
            .onOpenURL { url in einladungEmpfangen(url) }
            .onChange(of: session.isLoggedIn) { _ in gemerkteEinladungOeffnen() }
            .onAppear { gemerkteEinladungOeffnen() }
            .sheet(item: $einladung) { e in TeamEinladungSheet(link: e) }
            .overlay { splashOverlay }
    }

    // Lesende Kopie (Lesekopie.swift): Leiste oben, solange Antworten X-Nur-Lesen tragen; Hinweis unten nach einem
    // gesperrten Schreibversuch. Beide sind ohne Kopie unsichtbar und nehmen keinen Platz ein.
    private var content: some View {
        VStack(spacing: 0) {
            LesekopieLeiste()
            hauptInhalt
        }
        .overlay(alignment: .bottom) { LesekopieHinweis() }
    }

    private var hauptInhalt: some View {
        Group {
            if session.isLoggedIn {
                MainTabView()
            } else {
                LoginView()
            }
        }
    }

    // War ein verschachteltes Ternary direkt im Modifier — das ist teuer, weil der Type-Checker
    // dafuer alle ColorScheme-Ueberladungen durchgeht. "auto" = nil, also System-Einstellung.
    private var preferredScheme: ColorScheme? {
        if themeMode == "light" { return .light }
        if themeMode == "dark" { return .dark }
        return nil
    }

    // Inhaltlich unveraendert (frischer Fix): nur die echte Rueckkehr aus dem Hintergrund laedt
    // die Anzeige-Einstellungen neu — den Kaltstart macht bootstrap(). Als Methode statt als
    // onChange-Closure: Ablauflogik kostet den Type-Checker im ViewBuilder unnoetig viel.
    private func handleScenePhase(_ phase: ScenePhase) {
        // Online-Punkt: nur im Vordergrund fragen, und im Hintergrund nicht als online gelten
        // (OnlinePunkt.swift). Bei JEDEM Wechsel, auch .inactive (Kontrollzentrum, App-Umschalter).
        OnlineStore.shared.szenenWechsel(phase)
        if session.isLoggedIn && session.profile?.social_allowed != false { ChatUngelesen.shared.szenenWechsel(phase) }
        if phase == .background {
            wasBackground = true
        } else if phase == .active, wasBackground {
            wasBackground = false
            Task { await session.refreshDisplayPrefs() }
            Task { await PhoneRecorder.shared.drain() }
        }
    }

    // Wie die PWA: ohne Anmeldung wird der Link gemerkt (kein Cookie, nur lokal) und nach dem Login geoeffnet.
    private func einladungEmpfangen(_ url: URL) {
        guard let e = TeamEinladungLink.aus(url) else { return }
        if session.isLoggedIn { einladung = e } else { einladungGemerkt = url.absoluteString }
    }

    private func gemerkteEinladungOeffnen() {
        guard session.isLoggedIn, !einladungGemerkt.isEmpty else { return }
        let gemerkt: String = einladungGemerkt
        einladungGemerkt = ""
        if let u = URL(string: gemerkt), let e = TeamEinladungLink.aus(u) { einladung = e }
    }

    @ViewBuilder private var splashOverlay: some View {
        if showSplash {
            SplashView()
                .transition(.opacity)
                .task { await hideSplash() }
        }
    }

    private func hideSplash() async {
        try? await Task.sleep(nanoseconds: 1_100_000_000)
        withAnimation(.easeOut(duration: 0.4)) { showSplash = false }
    }
}

// Eigener 7-Button-Tab-Bar (statt System-TabView, das ab >5 Tabs ein „…"-Mehr-Menü zeigt).
// Alle Ziele direkt erreichbar; erneutes Tippen auf den aktiven Tab setzt ihn auf die Wurzel
// zurück (Remount via .id). Views bleiben pro Tab am Leben (ZStack + opacity) → Zustand erhalten.
struct MainTabView: View {
    // Nicht gewaehlte Tabs: dunkler als `.secondary` (Jan, 07.10.2026: zu wenig Kontrast auf der grauen
    // Leiste). Hell slate-600, dunkel slate-300 — dieselben Stufen wie im Web.
    static let inaktiv = Color(UIColor { t in
        t.userInterfaceStyle == .dark
            ? UIColor(red: 0xCB / 255.0, green: 0xD5 / 255.0, blue: 0xE1 / 255.0, alpha: 1)
            : UIColor(red: 0x47 / 255.0, green: 0x55 / 255.0, blue: 0x69 / 255.0, alpha: 1)
    })

    @AppStorage("appLang") private var lang = "de"
    @EnvironmentObject private var session: SessionStore
    @ObservedObject private var compare = CompareStore.shared
    @ObservedObject private var ungelesen = ChatUngelesen.shared
    @State private var showCompare = false
    @State private var tab = 0
    @State private var resetTokens = Array(repeating: 0, count: 7)
    // Schon geoeffnete Tabs. Sie bleiben danach im ZStack liegen (unveraendert) — aber ein Tab,
    // den der Nutzer noch nie angetippt hat, wird gar nicht erst gebaut. Siehe tabPages.
    @State private var besucht: Set<Int> = [0]
    private var socialOK: Bool { session.profile?.social_allowed != false }
    // Sichtbare Tab-IDs — Reihenfolge wie Android/Web: Home, Foilers(2), Sessions(1), Verlauf,
    // Spots, Chat, Profil. Age-Gate blendet NUR den Chat (5) aus; Foilers (2) darf man ansehen.
    @State private var zeigeOnboarding = false
    // Federation (07.12.2026, web FedGlobalAbfrage): Einwilligungsdialog beim Login — nur wenn der Server es verlangt
    // (`abfrage`), nie fuer Gaeste, nur solange nie entschieden (fed_global nil); 404 = Server ohne Federation.
    @ObservedObject private var fed = FedZustand.shared
    @State private var zeigeFedAbfrage = false

    // Seit dem App-Port (docs/UX-IA.md, Phase 2, 04.11.2026) wie im Web: Home · Community · Sessions · Spots · Chat ·
    // Zahnrad. „Verlauf" (frueher Tab 3) ist ein Teil von Home › Stats (HomeView) und kein Tab mehr; die Nummer 3 bleibt frei.
    private var visibleTabs: [Int] { socialOK ? [0, 2, 1, 4, 5, 6] : [0, 2, 1, 4, 6] }

    // Seiten-Stapel, Tab-Leiste und Vergleichs-Balken sind je ein eigener, explizit typisierter
    // Ausdruck: Swifts Type-Checker loest einen ViewBuilder als EINEN Ausdruck auf, und dieser Body
    // war ~58 Zeilen mit zwei ForEach + Button-Closure darin. Layout und Reihenfolge unveraendert.
    var body: some View {
        VStack(spacing: 0) {
            tabPagesMitFed
            // Upload-Leiste des Handy-Recorders DIREKT ueber der Tab-Leiste: so ist sie auf
            // jedem Bildschirm dieselbe und sitzt dort, wo man ohnehin hinsieht. Sie zeigt
            // sich nur, wenn wirklich etwas offen ist (gleiche Stelle wie MainActivity.kt).
            PhoneUploadBar()
            Divider()
            tabBar
        }
        .overlay(alignment: .bottom) { compareOverlay }
        // Abzeichen am Chat-Reiter: Takt laeuft, solange man angemeldet ist (ChatView.swift ChatUngelesen).
        .onAppear { if socialOK { ChatUngelesen.shared.starten() } }
        .onDisappear { ChatUngelesen.shared.stoppen() }
        // Event-Hinweis auf Home: Community › Teams & Events (TeamsListen.swift EventsZiel, 06.11.2026). selectTab baut
        // den Tab neu auf, der liest dabei den Reiter aus ReiterSpeicher.
        .onReceive(NotificationCenter.default.publisher(for: .eventsZiel)) { _ in selectTab(2) }
        .sheet(isPresented: $showCompare) {
            NavigationStack { CompareView(preselect: compare.refs) }
        }
        // Weiche zum Einrichtungs-Assistenten. Die BEDINGUNG kommt komplett vom Server
        // (`onboarding_due` = Stichtag gesetzt + Konto danach angelegt + Assistent nie beendet) —
        // hier wird sie nicht nachgebaut. Nur EINMAL je App-Lauf: „Spaeter fortsetzen" setzt den
        // Merker am Konto absichtlich nicht, ohne die Sperre kaeme der Assistent sofort wieder.
        .onChange(of: session.profile?.onboarding_due) { faellig in
            if faellig == true && !OnbState.angeboten {
                OnbState.angeboten = true
                zeigeOnboarding = true
            }
        }
        .sheet(isPresented: $zeigeOnboarding) {
            NavigationStack { OnboardingView(onFertig: { zeigeOnboarding = false }) }
        }
    }

    // Ein Tab entsteht ERST beim ersten Oeffnen. Vorher baute der ZStack beim Kaltstart alle
    // sieben Bildschirme auf einmal — samt Spots-Karte mit ueber 200 MapKit-Pins und samt der
    // `.task`-Ladevorgaenge jedes Tabs. Belegt durch ein Crash-Log eines Nutzers (20.08., 1.1.24):
    // FRONTBOARD 0x8BADF00D, „scene-update watchdog transgression: exhausted real (wall clock)
    // time allowance of 10.00 seconds", Hauptthread in LazyLayoutViewCache.updatePrefetchPhases —
    // iOS schiesst die App ab, wenn EIN Layout-Durchgang zehn Sekunden braucht. Am Verhalten
    // aendert das nichts: selectTab() zaehlt resetTokens hoch, ein Tab wurde also ohnehin bei
    // jedem Antippen neu gebaut.
    private var tabPages: some View {
        ZStack {
            ForEach(visibleTabs, id: \.self) { i in
                if besucht.contains(i) {
                tabContent(i)
                    // Verdeckte Tabs bleiben unsichtbar liegen und feuern kein onDisappear —
                    // Chat-Lesestand und Online-Punkt muessen wissen, ob ihr Tab vorne ist.
                    .environment(\.tabSichtbar, tab == i)
                    .id("tab\(i)-\(resetTokens[i])")
                    .opacity(tab == i ? 1 : 0)
                    .allowsHitTesting(tab == i)
                    .zIndex(tab == i ? 1 : 0)
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    /// Seiten-Stapel mit dem Federation-Dialog (eigenes Sheet an einer anderen Ansicht als das des Assistenten).
    private var tabPagesMitFed: some View {
        tabPages
            // Performance-Board (PerfPunkte.swift): Home-Zeile und Session-Details fuehren nach Community › Performance, der
            // Konten-Knopf im Board zurueck nach Home › Uhren. selectTab baut den Tab neu auf, er liest den Reiter aus ReiterSpeicher.
            .onReceive(NotificationCenter.default.publisher(for: .performanceZiel)) { _ in selectTab(2) }
            .onReceive(NotificationCenter.default.publisher(for: .homeZiel)) { _ in selectTab(0) }
            .task {
                fed.vergessen()
                await fed.laden()
                fedAbfragePruefen()
            }
            .onChange(of: zeigeOnboarding) { offen in if !offen { fedAbfragePruefen() } }
            .onChange(of: session.profile?.id) { _ in fedAbfragePruefen() }
            .sheet(isPresented: $zeigeFedAbfrage) {
                FedNetzweitDialog(lang: lang) { _ in
                    zeigeFedAbfrage = false
                    Task { await fed.laden() }
                }
            }
    }

    private func fedAbfragePruefen() {
        guard fed.aktiv == true, let s = fed.stand, !zeigeOnboarding, session.profile != nil else { return }
        // Der Einrichtungs-Assistent kommt gleich (oder ist offen): erst danach fragen, nie zwei Sheets zugleich
        if session.profile?.onboarding_due == true && !OnbState.angeboten { return }
        if !s.istGast && s.fed_global == nil && s.abfrage == true { zeigeFedAbfrage = true }
    }

    private var tabBar: some View {
        HStack(alignment: .top, spacing: 0) {
            ForEach(visibleTabs, id: \.self) { i in tabButton(i) }
        }
        .padding(.top, 6)
        .background(.bar)
    }

    private func tabButton(_ i: Int) -> some View {
        Button { selectTab(i) } label: { tabButtonLabel(i) }
            .buttonStyle(.plain)
    }

    private func tabButtonLabel(_ i: Int) -> some View {
        VStack(spacing: 2) {
            // Feste Icon-Höhe -> alle Labels auf identischer Höhe (SF-Symbole sind
            // unterschiedlich hoch, z. B. mappin höher als house).
            if i == 6 {
                // Einstellungen nur als Zahnrad (wie Web und Android), Text fuer VoiceOver.
                Image(systemName: tabIcon(i)).font(.system(size: 22))
                    .frame(height: 32)
                    .accessibilityLabel(tabLabel(i))
            } else {
                Image(systemName: tabIcon(i)).font(.system(size: 17))
                    .frame(height: 20)
                    .overlay(alignment: .topTrailing) { chatAbzeichen(i) }
                Text(tabLabel(i)).font(.system(size: 9)).lineLimit(1)
            }
        }
        .frame(maxWidth: .infinity)
        .foregroundStyle(tab == i ? Color.accentColor : MainTabView.inaktiv)
        .contentShape(Rectangle())
    }

    // Rotes Abzeichen mit der Zahl ungelesener Nachrichten, nur am Chat-Reiter (wie Web DmWidget.tsx).
    @ViewBuilder private func chatAbzeichen(_ i: Int) -> some View {
        if i == 5 && ungelesen.summe > 0 {
            Text(abzeichenText(ungelesen.summe))
                .font(.system(size: 10, weight: .bold))
                .foregroundStyle(.white)
                .padding(.horizontal, 4)
                .frame(minWidth: 16, minHeight: 16)
                .background(Color.red, in: Capsule())
                .offset(x: 10, y: -6)
                .accessibilityLabel(Text(String(ungelesen.summe)))
        }
    }

    private func abzeichenText(_ n: Int) -> String { n > 99 ? "99+" : String(n) }

    // Ein Tipp im Menue fuehrt IMMER zur Uebersicht des Bereichs — bei JEDEM Tab, nicht nur bei
    // Sessions. Die Ansichten bleiben pro Tab am Leben, also bleibt auch ihr NavigationStack stehen:
    // eine zuvor geoeffnete Session lag sonst noch darunter. Zum Blaettern zwischen Sessions gibt es
    // „Aelter"/„Neuer". Preis: die Scroll-Position eines Tabs geht beim Wechsel verloren.
    private func selectTab(_ i: Int) {
        besucht.insert(i)
        resetTokens[i] += 1
        if tab != i { tab = i }
    }

    @ViewBuilder private var compareOverlay: some View {
        if !compare.refs.isEmpty {
            Button { showCompare = true } label: {
                Label(compareBarText, systemImage: "arrow.left.arrow.right")
                    .font(.subheadline.weight(.semibold))
                    .padding(.horizontal, 18).padding(.vertical, 12)
                    .background(Color.accentColor, in: Capsule())
                    .foregroundStyle(.black)
                    .shadow(color: .black.opacity(0.3), radius: 8, y: 2)
            }
            .padding(.bottom, 72)
        }
    }

    private var compareBarText: String {
        Loc.t("compare.bar", lang).replacingOccurrences(of: "{n}", with: String(compare.refs.count))
    }

    @ViewBuilder private func tabContent(_ i: Int) -> some View {
        switch i {
        case 0: HomeView()
        case 1: SessionsView()
        case 2: CommunityView()
        case 4: SpotsView()
        case 5: ChatView()
        default: ProfileView()
        }
    }

    private func tabIcon(_ i: Int) -> String {
        switch i {
        case 0: return "house"
        case 1: return "list.bullet"
        case 2: return "person.2"
        case 4: return "mappin.and.ellipse"
        case 5: return "bubble.left.and.bubble.right"
        default: return "gearshape"
        }
    }

    private func tabLabel(_ i: Int) -> String {
        switch i {
        case 0: return Loc.t("nav.home", lang)
        case 1: return Loc.t("nav.sessions", lang)
        case 2: return Loc.t("home.community", lang)
        case 4: return Loc.t("nav.spots", lang)
        case 5: return Loc.t("nav.chat", lang)
        default: return Loc.t("nav.settings", lang)
        }
    }
}

extension View {
    /// Schriftgroesse der App wie im Web (100 / 120 / 150 %, web lib/fontscale.ts). Das Web skaliert die Root-Schrift;
    /// hier die naechsten Dynamic-Type-Stufen (Fliesstext 17 pt -> 21 pt = 124 %, -> 23 pt = 135 %) als UNTERGRENZE —
    /// wer am System schon groesser eingestellt hat, behaelt das. 100 % = genau die System-Einstellung. Schriften mit fester
    /// Punktgroesse (Kacheln, Teilen-Bilder) wachsen nicht mit.
    @ViewBuilder func schriftStufe(_ stufe: String) -> some View {
        switch stufe {
        case "120": self.dynamicTypeSize(DynamicTypeSize.xxLarge...DynamicTypeSize.accessibility5)
        case "150": self.dynamicTypeSize(DynamicTypeSize.xxxLarge...DynamicTypeSize.accessibility5)
        default: self
        }
    }
}
