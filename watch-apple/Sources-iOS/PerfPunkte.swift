import SwiftUI

// Performance-Board ausserhalb des Boards (24.12.2026, web PerformanceZeile.tsx, PerfSessionPunkte.tsx, lib/perfPunkte.ts und
// `Sperre` in PerformanceBereich.tsx; iOS 25.12.2026): die Zeile auf Home, die Punkte an den eigenen Session-Karten, der Abschnitt
// in den Session-Details und der Hinweis fuer gesperrte Fahrer. Das Board selbst: HomeView.swift `PerformanceBereich`, gezeigt
// unter Community › Performance (CommunityView).

/// Sportart der Punkte wie im Board: Foil-Scoot-Fahrer sehen die Mischung, alle anderen Pumpfoil.
func perfStandardSport() -> String { standardSport == "foil_scoot" ? "pumpfoil+foil_scoot" : "pumpfoil" }

// MARK: - Weg zum Board

extension Notification.Name {
    /// Community › Performance oeffnen (MainTabView schaltet um, FoilerSheet schliesst sich).
    static let performanceZiel = Notification.Name("pumpfoil.performanceZiel")
    /// Auf den Home-Tab schalten (der baut sich neu auf und liest den Reiter aus `ReiterSpeicher`).
    static let homeZiel = Notification.Name("pumpfoil.homeZiel")
}

enum PerformanceZiel {
    static func oeffnen() {
        ReiterSpeicher.setze("community", "performance")
        NotificationCenter.default.post(name: .performanceZiel, object: nil)
    }

    /// Vom Board (Community) zu den verknuepften Konten: Home › Uhren › Garmin Connect.
    static func kontenOeffnen() {
        GarminZiel.oeffnen("gc")
        NotificationCenter.default.post(name: .homeZiel, object: nil)
    }
}

// MARK: - Antworten des Servers

/// GET /api/community/performance/kurz: bester eigener Platz am letzten gewerteten Tag + Saisonstand; `tag` nil = nichts zeigen.
struct PerfKurz: Decodable {
    struct Saison: Decodable {
        let jahr: Int
        let gestartet: Bool
        let punkte: Int
        let tage: Int
        let rang: Int?
        let fahrer: Int
    }
    let tag: String?
    let kategorie: String?
    let platz: Int?
    let feld: Int?
    let wert: Double?
    let dauer_s: Double?     // nur laengster Lauf (Server seit 02.01.2027)
    let vorlaeufig: Bool?
    let saison: Saison?
}

/// GET /api/community/performance/sessions: {session_id: Punkte}, nur eigene Sessions mit mindestens einem Punkt.
struct PerfSessionsAntwort: Decodable {
    let punkte: [String: Int]?
}

struct PerfSessionKat: Decodable, Identifiable {
    let kategorie: String
    let wert: Double
    let dauer_s: Double?     // nur laengster Lauf (Server seit 02.01.2027)
    let platz: Int
    let feld: Int
    let punkte: Int
    var id: String { kategorie }
}

/// GET /api/community/performance/session/{id}: Punkte einer eigenen Session je Kategorie; `tag` nil = nicht gewertet.
struct PerfSessionAntwort: Decodable {
    let tag: String?
    let punkte: Int
    let mitmachen: Int?
    let kategorien: [PerfSessionKat]
    let vorlaeufig: Bool?

    var zeigen: Bool { tag != nil && (!kategorien.isEmpty || punkte > 0) }
}

/// Von einem Admin fuer die Saison aus dem Board genommen; `von` = Admin, dem man schreiben kann.
struct PerfSperreInfo: Codable {
    let jahr: Int
    let grund: String?
    let von: Int?
}

extension Api {
    static func performanceKurz(sport: String) async throws -> PerfKurz {
        try await request("/api/community/performance/kurz?sport=" + queryWert(sport), method: "GET", body: nil, auth: true)
    }

    static func performanceSessions(sport: String) async throws -> PerfSessionsAntwort {
        try await request("/api/community/performance/sessions?sport=" + queryWert(sport), method: "GET", body: nil, auth: true)
    }

    static func performanceSession(_ id: Int, sport: String) async throws -> PerfSessionAntwort {
        try await request("/api/community/performance/session/\(id)?sport=" + queryWert(sport), method: "GET", body: nil, auth: true)
    }
}

// MARK: - Zeile auf Home

/// Zwischen den letzten Sessions und den neuen Kommentaren (web PerformanceZeile): Tippen fuehrt zu Community › Performance.
struct PerfHomeZeile: View {
    let d: PerfKurz
    let lang: String

    var body: some View {
        if let tag = d.tag, let k = d.kategorie, let s = d.saison {
            Button { PerformanceZiel.oeffnen() } label: { inhalt(tag, k, s) }
                .buttonStyle(.plain)
        }
    }

    private func inhalt(_ tag: String, _ k: String, _ s: PerfKurz.Saison) -> some View {
        HStack(spacing: 10) {
            perfIcon("PerfPodium", 24)
            VStack(alignment: .leading, spacing: 2) {
                Text(Loc.t("tab.performance", lang)).font(.subheadline.weight(.semibold))
                Text(tagText(tag, k)).font(.subheadline)
                Text(saisonText(s)).font(.subheadline).foregroundStyle(.secondary)
            }
            .multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 4)
            Image(systemName: "chevron.right").font(.caption).foregroundStyle(perfAkzent)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12).fill(perfCyan.opacity(0.10)))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(perfCyan.opacity(0.4), lineWidth: 1))
        .contentShape(Rectangle())
    }

    /// „23. Dez. · 100 m: Platz 4 von 31 (16.9 s · 21.3 km/h)"
    private func tagText(_ tag: String, _ k: String) -> String {
        var t: String = datum(tag)
        if d.vorlaeufig == true { t += " (" + Loc.t("perf.vorlaeufig", lang) + ")" }
        let platz: String = Loc.t("perf.platzVon", lang)
            .replacingOccurrences(of: "{platz}", with: String(d.platz ?? 0))
            .replacingOccurrences(of: "{feld}", with: String(d.feld ?? 0))
        t += " · " + Loc.t("perf.kat." + k, lang) + ": " + platz
        t += " (" + perfBeideText(k, d.wert ?? 0, d.dauer_s) + ")"
        return t
    }

    private func saisonText(_ s: PerfKurz.Saison) -> String {
        let titel: String = Loc.t("perf.saisonTitel", lang).replacingOccurrences(of: "2027", with: String(s.jahr)) + ": "
        if !s.gestartet {
            return titel + Loc.t("perf.saison.startet", lang).replacingOccurrences(of: "{jahr}", with: String(s.jahr))
        }
        guard let r = s.rang else { return titel + Loc.t("perf.saison.nochKeine", lang) }
        let rang: String = Loc.t("perf.saison.rang", lang)
            .replacingOccurrences(of: "{rang}", with: String(r))
            .replacingOccurrences(of: "{fahrer}", with: String(s.fahrer))
            .replacingOccurrences(of: "{tage}", with: String(s.tage))
        return titel + String(s.punkte) + " " + Loc.t("perf.saison.punkte", lang) + " · " + rang
    }

    /// Kalendertag des Servers (UTC), das Jahr nur, wenn es nicht das laufende ist.
    private func datum(_ iso: String) -> String {
        let utc: TimeZone? = TimeZone(identifier: "UTC")
        let ein = DateFormatter()
        ein.locale = Locale(identifier: "en_US_POSIX")
        ein.dateFormat = "yyyy-MM-dd"
        ein.timeZone = utc
        guard let tag = ein.date(from: String(iso.prefix(10))) else { return iso }
        let aus = DateFormatter()
        aus.locale = Locale(identifier: lang == "gsw" ? "de-CH" : lang)
        aus.timeZone = utc
        let diesesJahr: Bool = iso.hasPrefix(String(PerformanceSaisons.jahrUTC))
        aus.setLocalizedDateFormatFromTemplate(diesesJahr ? "dMMM" : "dMMMyyyy")
        return aus.string(from: tag)
    }
}

// MARK: - Punkte an den Session-Karten

/// Punkte je EIGENER Session (web lib/perfPunkte.ts): eine Abfrage fuer alle Karten, 10 Minuten gueltig (so lange rechnet auch
/// der Server nicht neu), getrennt nach Konto und Sportart. Fremde Sessions kommen in der Antwort nicht vor — die Karte
/// braucht darum keine Unterscheidung.
@MainActor
final class PerfPunkteStore: ObservableObject {
    static let shared = PerfPunkteStore()
    private static let gueltigS: TimeInterval = 600
    private static let nachFehlerS: TimeInterval = 60   // nicht bei jeder Karte neu fragen, wenn der Server nicht antwortet

    @Published private(set) var punkte: [Int: Int] = [:]
    private var schluessel: String = ""
    private var gueltigBis: Date = .distantPast
    private var laeuft: Bool = false

    /// Aus `onAppear` der Karten: laedt nur, wenn nichts Gueltiges da ist.
    func laden() {
        guard let token = Api.token else { return }
        let sport: String = perfStandardSport()
        let neu: String = token + "|" + sport
        if neu != schluessel {
            leeren()
            schluessel = neu
        }
        if laeuft || Date() < gueltigBis { return }
        laeuft = true
        Task { await holen(neu, sport) }
    }

    private func holen(_ fuer: String, _ sport: String) async {
        let r: PerfSessionsAntwort? = try? await Api.performanceSessions(sport: sport)
        guard fuer == schluessel else { return }   // inzwischen anderes Konto oder andere Sportart
        laeuft = false
        guard let r else {
            gueltigBis = Date().addingTimeInterval(Self.nachFehlerS)
            return
        }
        gueltigBis = Date().addingTimeInterval(Self.gueltigS)
        var m: [Int: Int] = [:]
        for (id, p) in r.punkte ?? [:] {
            if let i = Int(id) { m[i] = p }
        }
        if m != punkte { punkte = m }
    }

    /// Abmelden / anderes Konto: nichts vom vorigen Konto stehen lassen.
    func leeren() {
        schluessel = ""
        gueltigBis = .distantPast
        laeuft = false
        if !punkte.isEmpty { punkte = [:] }
    }
}

/// „+46" an der Session-Karte; ohne Punkte (und an fremden Sessions) gar nichts. Geladen wird aus der Karte (`onAppear`) — eine
/// leere Ansicht bekaeme ihr eigenes `onAppear` nie.
struct PerfPunkteMarke: View {
    let sessionId: Int
    @ObservedObject private var store = PerfPunkteStore.shared
    @AppStorage("appLang") private var lang = "de"

    var body: some View {
        if let n = store.punkte[sessionId], n > 0 { marke(n) }
    }

    private func marke(_ n: Int) -> some View {
        HStack(spacing: 3) {
            perfIcon("PerfPodium", 13)
            Text("+" + String(n)).font(.caption.weight(.semibold)).monospacedDigit().foregroundStyle(perfAkzent)
        }
        .padding(.horizontal, 5).padding(.vertical, 2)
        .background(RoundedRectangle(cornerRadius: 5).fill(perfCyan.opacity(0.15)))
        .fixedSize()
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(Loc.t("tab.performance", lang) + ": " + String(n) + " " + Loc.t("perf.saison.punkte", lang)))
    }
}

// MARK: - Abschnitt in den Session-Details

/// Aufklappbar, nur eigene Sessions (web PerfSessionPunkte): Punkte je Kategorie. Tippen hebt das gewertete Stueck auf der Karte
/// hervor (`onZeigen`), nochmal Tippen nimmt es zurueck; die Tagessumme hat kein Stueck.
struct PerfSessionPunkte: View {
    let d: PerfSessionAntwort
    let lang: String
    let aktiv: String?
    let zeigbar: (String) -> Bool
    let onZeigen: (String?) -> Void
    @State private var offen: Bool = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button { withAnimation { offen.toggle() } } label: { kopf }
                .buttonStyle(.plain)
            if offen { liste }
        }
    }

    private var kopf: some View {
        HStack(spacing: 8) {
            Image(systemName: offen ? "chevron.down" : "chevron.right").font(.caption).foregroundStyle(.secondary).frame(width: 14)
            perfIcon("PerfPodium", 20)
            Text(Loc.t("tab.performance", lang)).font(.headline)
            Text("+" + String(d.punkte) + " " + Loc.t("perf.saison.punkte", lang))
                .font(.subheadline.weight(.semibold)).monospacedDigit().foregroundStyle(perfAkzent)
            if d.vorlaeufig == true {
                Text(Loc.t("perf.vorlaeufig", lang)).font(.caption)
                    .padding(.horizontal, 6).padding(.vertical, 2)
                    .background(RoundedRectangle(cornerRadius: 5).fill(perfVorlGelb.opacity(0.35)))
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
    }

    private var liste: some View {
        VStack(spacing: 0) {
            ForEach(d.kategorien) { k in
                zeile(k)
                Divider()
            }
            if let m = d.mitmachen, m > 0 {
                mitmachZeile(m)
                Divider()
            }
            Button { PerformanceZiel.oeffnen() } label: { boardLink }
                .buttonStyle(.plain)
        }
        .background(Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 12))
    }

    private var boardLink: some View {
        Text(Loc.t("home.community", lang) + " › " + Loc.t("tab.performance", lang) + " →")
            .font(.subheadline).foregroundStyle(perfAkzent)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12).padding(.vertical, 10)
            .contentShape(Rectangle())
    }

    @ViewBuilder private func zeile(_ k: PerfSessionKat) -> some View {
        let an: Bool = aktiv == k.kategorie
        if zeigbar(k.kategorie) {
            Button { onZeigen(an ? nil : k.kategorie) } label: {
                zeilenInhalt(k).background(an ? perfCyan.opacity(0.2) : Color.clear)
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(an ? .isSelected : [])
        } else {
            zeilenInhalt(k)
        }
    }

    private func zeilenInhalt(_ k: PerfSessionKat) -> some View {
        HStack(spacing: 8) {
            perfIcon(perfKatIcon[k.kategorie] ?? "", 20)
            VStack(alignment: .leading, spacing: 1) {
                Text(Loc.t("perf.kat." + k.kategorie, lang)).font(.subheadline.weight(.semibold))
                Text(perfBeideText(k.kategorie, k.wert, k.dauer_s)).font(.caption).monospacedDigit().foregroundStyle(.secondary)
            }
            Spacer(minLength: 4)
            Text(platzText(k)).font(.caption).foregroundStyle(.secondary)
            punkteText(k.punkte)
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
        .contentShape(Rectangle())
    }

    private func platzText(_ k: PerfSessionKat) -> String {
        Loc.t("perf.platzVon", lang)
            .replacingOccurrences(of: "{platz}", with: String(k.platz))
            .replacingOccurrences(of: "{feld}", with: String(k.feld))
    }

    private func mitmachZeile(_ m: Int) -> some View {
        HStack(spacing: 8) {
            Text(Loc.t("perf.rangliste.dabei", lang)).font(.subheadline).foregroundStyle(.secondary)
                .padding(.leading, 28)
            Spacer(minLength: 4)
            punkteText(m)
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
    }

    private func punkteText(_ n: Int) -> some View {
        Text("+" + String(n)).font(.subheadline.weight(.bold)).monospacedDigit().frame(minWidth: 36, alignment: .trailing)
    }
}

// MARK: - Aus dem Board genommen

/// Hinweis samt Grund fuer Fahrer, die ein Admin fuer die Saison herausgenommen hat (web `Sperre`), mit Weg in den Chat.
struct PerfSperreKarte: View {
    let s: PerfSperreInfo
    let lang: String
    @State private var chat: DmOpen?
    @State private var chatOffen: Bool = false
    @State private var laedt: Bool = false
    @State private var fehler: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(Loc.t("perf.sperre.titel", lang).replacingOccurrences(of: "{jahr}", with: String(s.jahr))).font(.headline)
            Text(Loc.t("perf.sperre.text", lang)).font(.subheadline)
            if let g = s.grund, !g.isEmpty {
                Text(Loc.t("perf.sperre.grund", lang).replacingOccurrences(of: "{grund}", with: g)).font(.subheadline.weight(.semibold))
            }
            if let von = s.von { schreibKnopf(von) }
            if let fehler { Text(fehler).font(.caption).foregroundStyle(.red) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(Color.orange.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.orange.opacity(0.5), lineWidth: 1))
        .navigationDestination(isPresented: $chatOffen) { chatRaum }
    }

    @ViewBuilder private var chatRaum: some View {
        if let c = chat { ChatRoomView(scope: c.scope, title: c.other.name ?? "", otherId: c.other.id) }
    }

    private func schreibKnopf(_ von: Int) -> some View {
        Button(Loc.t("perf.sperre.schreiben", lang)) { schreiben(von) }
            .buttonStyle(.borderedProminent)
            .disabled(laedt)
    }

    /// Derselbe Weg wie die Personensuche im Chat (`ChatView.openDmWith`).
    private func schreiben(_ von: Int) {
        laedt = true
        fehler = nil
        Task {
            do {
                chat = try await Api.chatDmOpen(userId: von)
                chatOffen = true
            } catch {
                fehler = error.localizedDescription
            }
            laedt = false
        }
    }
}
