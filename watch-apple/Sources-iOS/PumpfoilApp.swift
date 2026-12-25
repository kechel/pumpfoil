import SwiftUI
import UIKit

@main
struct PumpfoilApp: App {
    @StateObject private var session = SessionStore()
    @StateObject private var sync = SyncManager.shared

    init() {
        // Vor der ersten eigenen Wahl gilt die GERAETESPRACHE, nicht Deutsch. Die ~33
        // `@AppStorage("appLang")` in den Views tragen alle den Standard "de" — der greift nur,
        // solange der Schluessel fehlt, also genuegt es, ihn hier EINMAL zu setzen, statt 33
        // Stellen anzufassen. Unbekannte Geraetesprache -> Englisch (Vorgabe Jan, 12.09.2026).
        // Dieselbe Luecke wie in der Android-App, dort am selben Tag gemeldet und behoben.
        if UserDefaults.standard.string(forKey: "appLang") == nil {
            UserDefaults.standard.set(Loc.systemLang(), forKey: "appLang")
        }
        // Sportarten-Liste vom Server holen (gemerkter Stand gilt sofort, 25.10.2026, SportClass.swift).
        Task { @MainActor in await Sportarten.laden() }
        // Adressen lesender Kopien holen (docs/ERSATZ-SERVER.md, Lesekopie.swift); leer = nichts aendert sich.
        Lesekopie.start()

        // Nav-Bar + Statusleisten-Bereich global in Marken-Cyan (dunkle Titel/Inhalte), einmalig
        // über die UIKit-Appearance — stabil, kein per-View toolbarBackground (das löste in
        // NavigationStacks einen SwiftUI-Update-Zyklus/Hang aus, z. B. beim Zurück aus dem Chat).
        let cyan = UIColor(red: 0x22 / 255, green: 0xD3 / 255, blue: 0xEE / 255, alpha: 1)
        let a = UINavigationBarAppearance()
        a.configureWithOpaqueBackground()
        a.backgroundColor = cyan
        a.shadowColor = .clear
        // Feste dunkle Bar-Inhalte (Brand-Navy) — auf Cyan in Light UND Dark gut lesbar.
        let navy = UIColor(red: 0x02 / 255, green: 0x06 / 255, blue: 0x17 / 255, alpha: 1)
        let dark: [NSAttributedString.Key: Any] = [.foregroundColor: navy]
        a.titleTextAttributes = dark
        a.largeTitleTextAttributes = dark
        UINavigationBar.appearance().standardAppearance = a
        UINavigationBar.appearance().compactAppearance = a
        UINavigationBar.appearance().scrollEdgeAppearance = a
        UINavigationBar.appearance().tintColor = navy

        // Bild-Cache großzügig: Fotos/Avatare kommen mit Cache-Control (90 T) vom Server ->
        // AsyncImage/URLSession legt sie auf Platte, statt bei jedem Anzeigen neu zu laden.
        URLCache.shared = URLCache(memoryCapacity: 50 * 1024 * 1024, diskCapacity: 300 * 1024 * 1024)
        SessionCache.evictOld()   // alten Session-Detail-Cache (>90 T ungenutzt) räumen
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(session)
                .environmentObject(sync)
                // Rueckkehr aus Huawei Health nach der Wear-Engine-Freigabe (HUAWEI-Uhren, 07.10.2026).
                // Fremde URLs (pumpfoil://auth …) laesst die Bruecke unberuehrt; die bestehenden
                // onOpenURL-Stellen bekommen jede URL weiterhin.
                .onOpenURL { url in _ = HuaweiBruecke.shared.urlEmpfangen(url) }
        }
    }
}

// Hält Auth-Zustand (JWT-Token + Profil) für die ganze App.
@MainActor
final class SessionStore: ObservableObject {
    @Published var token: String? = Api.token
    @Published var profile: Profile? {
        didSet {
            // Kein Profil (abgemeldet) -> Geraetesprache, nicht hart Deutsch.
            UserDefaults.standard.set(profile?.language ?? Loc.systemLang(), forKey: "appLang")
            // Anzeige-Einheit der Pump-Kadenz spiegeln (nur wenn bekannt — beim Abmelden nicht
            // die lokale Wahl wegwerfen).
            if let u = profile?.pump_unit { PumpUnit.store(u) }
        }
    }
    var isLoggedIn: Bool { token != nil }

    init() {
        // Abgelaufene Session (401): Api hat schon abgemeldet, hier nur die UI zum Login.
        Api.onUnauthorized = { [weak self] in
            Task { @MainActor in self?.logout() }
        }
    }

    func bootstrap() async {
        guard token != nil else { return }
        if let p = try? await Api.getProfile() {
            profile = p
            SyncManager.shared.pushPairingToWatch()   // gekoppelte Uhr automatisch verknüpfen
            // Age-Gate läuft jetzt als View-Modifier in RootView (.ageGate) — braucht die
            // SwiftUI-Environment-Action requestAgeRange, daher nicht mehr hier im Store.
        } else { logout() }   // Token ungültig -> abmelden
    }

    // Rückkehr aus dem Hintergrund: nur die Anzeige-Einstellungen frisch holen, damit eine
    // Änderung im Web (z. B. Pump-Kadenz auf Pumps/min) hier ankommt. Kein Logout bei Fehler —
    // das entscheidet ausschliesslich bootstrap()/der 401-Pfad.
    func refreshDisplayPrefs() async {
        guard token != nil, let p = try? await Api.getProfile() else { return }
        profile = p
    }

    func login(email: String, password: String) async throws {
        let t = try await Api.login(email: email, password: password)
        await finishAuth(t)
    }

    func register(email: String, password: String, name: String) async throws {
        let t = try await Api.register(email: email, password: password, name: name)
        await finishAuth(t)
    }

    func appleNative(idToken: String, name: String) async throws {
        let t = try await Api.nativeApple(idToken: idToken, name: name)
        await finishAuth(t)
    }

    /// Anmeldung ueber den Systembrowser (Facebook & Co.): das Token kommt fertig aus dem
    /// Ruecksprung `pumpfoil://auth#token=...` und muss nur noch uebernommen werden — derselbe
    /// Abschluss wie bei allen anderen Wegen, damit Profil und Uhr-Verknuepfung mitlaufen.
    func browserAuth(token t: String) async {
        await finishAuth(t)
    }

    private func finishAuth(_ t: String) async {
        Api.token = t
        token = t
        profile = try? await Api.getProfile()
        SyncManager.shared.pushPairingToWatch()       // nach Login die Uhr verknüpfen
        // Age-Gate: siehe RootView .ageGate (View-Modifier).
    }

    func logout() {
        // „Schon angeboten" ist eine Sperre je APP-LAUF; ohne das Zuruecksetzen waere die Zusage
        // „beim naechsten Login nochmal" in Wahrheit „beim naechsten App-Start nochmal".
        OnbState.angeboten = false
        PerfPunkteStore.shared.leeren()
        Api.token = nil
        token = nil
        profile = nil
        UserDefaults.standard.removeObject(forKey: "mintedWatchToken")
    }
}
