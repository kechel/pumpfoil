import SwiftUI

// Gruener Online-Punkt am Profilbild + Tipp aufs Profilbild -> Foiler-Seite.
// Portiert aus der PWA (web/src/lib/online.ts, Avatar in web/src/components/ui.tsx; c27b7aa5 +
// 5272d67a). Jan, 01.10.2026: „ueberall wo das profilbild angezeigt wird", „egal ob app oder web",
// „das profilbild ueberall als link zur jeweiligen profil-seite".
//
// Warum EIN Speicher fuer alle Profilbilder: jedes sichtbare Profilbild meldet hier seine User-ID
// an, und EIN Aufruf (GET /api/chat/online?ids=…) fragt alle gemeinsam ab — gebuendelt ~400 ms
// nach neuen IDs, danach minuetlich, und nur solange die App im Vordergrund ist. So bekommt keine
// der vielen Listen-Antworten ein eigenes Feld, und eine Liste mit 30 Profilbildern kostet einen
// Aufruf statt dreissig. Wen der Server NICHT meldet (Punkt abgeschaltet, unter 13, Testkonten,
// Blockierte, KI-Account), entscheidet allein der Server.

/// Ob die App gerade im Vordergrund ist. Liest `Api.request` (nicht an den MainActor gebunden),
/// um im Hintergrund `X-Foil-Sichtbar: 0` mitzuschicken — dieselbe Regel wie die PWA bei
/// verstecktem Tab (server/app/api/deps.py): eine Hintergrund-Anfrage (z. B. ein Upload von der
/// Uhr) soll niemanden als „online" markieren. Ein einfaches Bool; geschrieben nur vom MainActor.
enum Vordergrund {
    static var aktiv = true
}

@MainActor
final class OnlineStore: ObservableObject {
    static let shared = OnlineStore()

    /// IDs, die der letzte Abruf als online gemeldet hat.
    @Published private(set) var online: Set<Int> = []
    /// Supporter-Stufe 1-3 (Web lib/supporter.ts, Jan 29.12.2026): eine bekannte Stufe steht sofort da, auch nach einem Neustart.
    /// Andere Fahrer werden nach 6 h neu gefragt, die eigene Stufe bei jedem Start, nach dem Absenden von Feedback und alle 10 min.
    @Published private(set) var stufen: [Int: Int] = [:]
    /// id -> [Stufe 0-3, zuletzt gefragt (Sekunden seit 1970)]; auch „kein Badge" (0) ist gemerkt.
    private var gemerkt: [Int: [Double]] = [:]
    private var eigeneAb: Double = Date().timeIntervalSince1970
    private static let merkSchluessel = "supporterStufen"
    private static let eigeneS: Double = 599
    private static let frischS: Double = 6 * 3600
    private static let vergessenS: Double = 7 * 24 * 3600   // aelter: lieber kein Badge als ein laengst abgelaufenes

    private init() {
        let jetzt: Double = Date().timeIntervalSince1970
        let roh: [String: [Double]] = (UserDefaults.standard.dictionary(forKey: Self.merkSchluessel) as? [String: [Double]]) ?? [:]
        for (k, v) in roh {
            guard let id = Int(k), v.count == 2, v[1] <= jetzt, jetzt - v[1] < Self.vergessenS else { continue }
            gemerkt[id] = v
        }
        stufen = Self.mitBadge(gemerkt)
    }

    private static func mitBadge(_ g: [Int: [Double]]) -> [Int: Int] {
        var out: [Int: Int] = [:]
        for (id, v) in g where v[0] > 0 { out[id] = Int(v[0]) }
        return out
    }

    private func faellig(_ id: Int, _ ich: Int?, _ jetzt: Double) -> Bool {
        guard let g = gemerkt[id] else { return true }
        if id == ich { return g[1] < eigeneAb || jetzt - g[1] >= Self.eigeneS }
        return jetzt - g[1] >= Self.frischS
    }

    /// Nach Feedback oder Bewertung: die eigene Stufe gleich neu holen.
    func supporterNeu() {
        eigeneAb = Date().timeIntervalSince1970
        planen(sofort: false)
    }

    /// Eigene User-ID aus dem Anmelde-Token (Feld `sub`).
    private static func eigeneId() -> Int? {
        guard let teile = Api.token?.split(separator: "."), teile.count == 3 else { return nil }
        var b: String = teile[1].replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        while b.count % 4 != 0 { b += "=" }
        guard let d = Data(base64Encoded: b),
              let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any] else { return nil }
        if let s = o["sub"] as? String { return Int(s) }
        return o["sub"] as? Int
    }

    private var angemeldet: [Int: Int] = [:]   // id -> Zahl der sichtbaren Profilbilder
    private var gefragt: Set<Int> = []          // was der letzte Abruf schon enthielt
    private var bald: Task<Void, Never>?
    private var takt: Task<Void, Never>?
    private var aktiv = true

    private static let taktNs: UInt64 = 60_000_000_000
    private static let buendelNs: UInt64 = 400_000_000

    func stufe(_ id: Int?) -> Int {
        guard let id, id > 0 else { return 0 }
        return stufen[id] ?? 0
    }

    func istOnline(_ id: Int?) -> Bool {
        guard let id, id > 0 else { return false }
        return online.contains(id)
    }

    func anmelden(_ id: Int) {
        angemeldet[id, default: 0] += 1
        // Neue ID -> bald fragen; eine schon bekannte wartet auf den naechsten Takt.
        if !gefragt.contains(id) || faellig(id, nil, Date().timeIntervalSince1970) { planen(sofort: false) }
    }

    func abmelden(_ id: Int) {
        let n: Int = (angemeldet[id] ?? 1) - 1
        if n <= 0 { angemeldet[id] = nil } else { angemeldet[id] = n }
    }

    /// Von RootView bei jedem Wechsel der scenePhase. Nur `.active` fragt; im Hintergrund steht
    /// der Takt, und die Rueckkehr fragt sofort (die Punkte sind dann bis zu Minuten alt).
    func szenenWechsel(_ phase: ScenePhase) {
        aktiv = phase == .active
        Vordergrund.aktiv = aktiv
        if aktiv {
            planen(sofort: true)
        } else {
            bald?.cancel(); bald = nil
            takt?.cancel(); takt = nil
        }
    }

    private func planen(sofort: Bool) {
        guard aktiv else { return }
        bald?.cancel()
        let warte: UInt64 = sofort ? 0 : Self.buendelNs
        bald = Task { [weak self] in
            if warte > 0 { try? await Task.sleep(nanoseconds: warte) }
            if Task.isCancelled { return }
            await self?.abfragen()
        }
        taktStarten()
    }

    private func taktStarten() {
        guard aktiv, takt == nil else { return }
        takt = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: Self.taktNs)
                if Task.isCancelled { break }
                await self?.abfragen()
            }
        }
    }

    private func abfragen() async {
        guard aktiv, Api.token != nil, !angemeldet.isEmpty else { return }
        let ids: [Int] = Array(angemeldet.keys.sorted().prefix(200))   // Server nimmt hoechstens 200
        do {
            let r: [Int] = try await Api.chatOnline(ids: ids)
            gefragt = Set(ids)
            let neu = Set(r)
            if neu != online { online = neu }
        } catch {
            // Netz weg oder abgemeldet: die Punkte bleiben, wie sie sind (wie die PWA). Der naechste
            // Takt fragt wieder — ein fehlender gruener Punkt ist kein Datenverlust.
        }
        let jetzt: Double = Date().timeIntervalSince1970   // Stand vor dem Aufruf: Feedback waehrenddessen fragt noch einmal
        let ich: Int? = Self.eigeneId()
        let offen: [Int] = Array(angemeldet.keys.filter { faellig($0, ich, jetzt) }.prefix(200))
        if !offen.isEmpty, let s: [Int: Int] = try? await Api.supporterStufen(ids: offen) {
            for id in offen { gemerkt[id] = [Double(s[id] ?? 0), jetzt] }
            let neu: [Int: Int] = Self.mitBadge(gemerkt)
            if neu != stufen { stufen = neu }
            var roh: [String: [Double]] = [:]
            for (id, v) in gemerkt { roh[String(id)] = v }
            UserDefaults.standard.set(roh, forKey: Self.merkSchluessel)
        }
    }
}

// MARK: - Sichtbarkeit des Tabs

/// Ist der Tab, in dem diese Ansicht liegt, gerade der sichtbare? MainTabView laesst besuchte Tabs
/// unsichtbar im ZStack liegen (opacity 0) — dort feuert kein onDisappear. Ohne diesen Wert
/// zaehlte ein Chat in einem verdeckten Tab als „gelesen" und Profilbilder dort als sichtbar.
/// Vorgabe `true`: ausserhalb der Tab-Leiste (Sheets, Login) ist eine Ansicht sichtbar.
private struct TabSichtbarKey: EnvironmentKey {
    static let defaultValue: Bool = true
}

/// Die User-ID der Foiler-Seite, auf der man gerade steht — dort fuehrt ihr Profilbild nicht noch
/// einmal auf dieselbe Seite (PWA: `pathname !== ziel`).
private struct FoilerSeiteKey: EnvironmentKey {
    static let defaultValue: Int? = nil
}

extension EnvironmentValues {
    var tabSichtbar: Bool {
        get { self[TabSichtbarKey.self] }
        set { self[TabSichtbarKey.self] = newValue }
    }

    var foilerSeite: Int? {
        get { self[FoilerSeiteKey.self] }
        set { self[FoilerSeiteKey.self] = newValue }
    }
}

// MARK: - Punkt + Tipp am Profilbild

extension View {
    /// Online-Punkt und Tipp auf die Foiler-Seite fuer ein beliebiges Profilbild der Groesse `size`.
    /// Ohne `userId` geschieht beides nicht. `link: false` dort, wo der Tipp schon etwas anderes
    /// tut (Empfaenger-Auswahl beim Uebertragen, DM-Liste, Personensuche — die oeffnen den Chat).
    func profilbild(userId: Int?, size: CGFloat, link: Bool = true) -> some View {
        modifier(ProfilbildExtras(userId: userId, size: size, link: link))
    }
}

struct ProfilbildExtras: ViewModifier {
    let userId: Int?
    let size: CGFloat
    let link: Bool

    @ObservedObject private var store = OnlineStore.shared
    @Environment(\.tabSichtbar) private var tabSichtbar
    @Environment(\.foilerSeite) private var foilerSeite
    @AppStorage("appLang") private var lang = "de"
    @State private var erschienen = false
    @State private var gemeldet: Int?          // die ID, die gerade beim Speicher angemeldet ist
    @State private var zeigeProfil = false

    init(userId: Int?, size: CGFloat, link: Bool) {
        self.userId = userId
        self.size = size
        self.link = link
    }

    private var id: Int? {
        guard let u = userId, u > 0 else { return nil }
        return u
    }

    private var verlinkt: Bool { link && id != nil && id != foilerSeite }

    // Web: Math.max(8, round(size * 0.28)).
    private var punktGroesse: CGFloat { max(8, (size * 0.28).rounded()) }

    func body(content: Content) -> some View {
        mitLink(content.overlay(alignment: .bottomTrailing) { punkt }.overlay(alignment: .bottomLeading) { supporter })
            .onAppear { erschienen = true; abgleichen() }
            .onDisappear { erschienen = false; abgleichen() }
            .onChange(of: userId) { _ in abgleichen() }
            .onChange(of: tabSichtbar) { _ in abgleichen() }
    }

    // Gruen mit Rand in Hintergrundfarbe (Web: bg-emerald-500 + ring-2 in Seitenfarbe). Der Rand
    // liegt AUSSERHALB des Punkts, damit ein 8-pt-Punkt nicht zu einem 4-pt-Kruemel schrumpft.
    @ViewBuilder private var punkt: some View {
        if store.istOnline(id) {
            let p: CGFloat = punktGroesse
            Circle()
                .fill(Color(red: 0x10 / 255, green: 0xb9 / 255, blue: 0x81 / 255))
                .frame(width: p, height: p)
                .padding(2)
                .background(Circle().fill(Color(.systemBackground)))
                .offset(x: 2, y: 2)
                .accessibilityElement()
                .accessibilityLabel(Loc.t("presence.online", lang))
                .allowsHitTesting(false)
        }
    }

    // Supporter-Badge unten LINKS (rechts der Online-Punkt), 40 % des Bildes, Ring in Hintergrundfarbe.
    // Bilder: Assets Supporter1-3 (brand/badges/supporter.svg in drei Farben).
    @ViewBuilder private var supporter: some View {
        let st: Int = store.stufe(id)
        if st > 0 {
            let b: CGFloat = max(11, (size * 0.4).rounded())
            Image("Supporter\(st)")
                .resizable()
                .frame(width: b, height: b)
                .padding(1)
                .background(Circle().fill(Color(.systemBackground)))
                .offset(x: -2, y: 2)
                .accessibilityElement()
                .accessibilityLabel(supText(st))
                .allowsHitTesting(false)
        }
    }

    private func supText(_ st: Int) -> String {
        let basis: String = Loc.t("sup.badge", lang)
        if st >= 3 { return basis + " · " + Loc.t("sup.level3", lang) }
        if st == 2 { return basis + " · " + Loc.t("sup.level2", lang) }
        return basis
    }

    // Als Sheet mit eigenem NavigationStack statt als Push: Profilbilder sitzen in Listenzeilen,
    // die selbst schon eine Session oeffnen, in Sheets (Spot-Beschreibungen) und in Stapeln ohne
    // Wert-Navigation. Ein Sheet funktioniert an jeder dieser Stellen gleich, ohne dass jeder der
    // sieben Tab-Stapel ein Ziel registrieren muss. `.borderless`, damit der Tipp in einer
    // Listenzeile nur das Profilbild trifft und nicht die Zeile (Memory
    // swiftui-listenzeile-mehrere-knoepfe).
    @ViewBuilder private func mitLink<V: View>(_ v: V) -> some View {
        if verlinkt, let id {
            Button { zeigeProfil = true } label: { v }
                .buttonStyle(.borderless)
                .sheet(isPresented: $zeigeProfil) { FoilerSheet(userId: id) }
        } else {
            v
        }
    }

    /// Anmeldung beim Speicher genau dann, wenn das Bild erschienen ist UND sein Tab sichtbar ist.
    /// Merkt sich die angemeldete ID, damit ein wiederverwendetes Listenelement mit neuer ID die
    /// alte sauber abmeldet.
    private func abgleichen() {
        let soll: Int? = (erschienen && tabSichtbar) ? id : nil
        if soll == gemeldet { return }
        if let alt = gemeldet { store.abmelden(alt) }
        if let neu = soll { store.anmelden(neu) }
        gemeldet = soll
    }
}
