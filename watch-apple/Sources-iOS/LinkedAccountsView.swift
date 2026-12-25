import SwiftUI
import SafariServices
import AuthenticationServices

// Verknüpfte Konten (Polar/COROS/Suunto): OAuth im In-App-Safari, Import/Trennen.
// Spiegelt die Web-Seite „Verknüpfte Konten".
//
// ZWEI SACHEN WAREN HIER FALSCH (gefunden am 07.09.2026):
//  * COROS zeigte auf `/api/integrations/coros/…` — das ist der PARTNER-Weg, für den uns der
//    Vertrag fehlt; der Endpunkt meldet `available: false`. COROS war aus der App also nie
//    verbindbar, obwohl es im Web längst läuft. Der funktionierende Weg ist `coros/mcp`.
//  * Die Notiz sagte „COROS ist push-basiert (kein manueller Import)" — genau umgekehrt: der
//    MCP-Weg kann NICHT pushen (nur abholen), während Polar seit 07.09. wirklich pusht.
struct LinkedAccountsView: View {
    @AppStorage("appLang") private var lang = "de"
    /// Als Reiter in Home › Uhren / Einstellungen › Uhren (App-Port, 04.11.2026): ohne eigene Kopfleiste.
    var eingebettet: Bool = false
    /// Nur EIN Anbieter (Reiter in Uhr & Konten wie web LinkedAccounts.tsx, 04.11.2026): "polar" | "coros" | "suunto" |
    /// "xiaomi". nil = alle untereinander wie bisher. ("mcp" bis 22.11.2026, jetzt Einstellungen › Konto.)
    var nur: String? = nil

    // `id` ist der Anzeige-/Zustandsschlüssel, `apiPath` der Pfad beim Server — die beiden
    // unterscheiden sich nur bei COROS (s. Kommentar oben).
    private struct Provider {
        let id: String
        let label: String
        let canSync: Bool
        var apiPath: String? = nil
        var logo: String? = nil
        var pfad: String { apiPath ?? id }
    }
    private let providers = [
        // Garmin Connect (05.11.2026, server api/garmin.py): Aktivitaeten kommen per Push, kein Import-Knopf. Garmins
        // Markenvorgabe: beim Verknuepfen der volle Name „Garmin Connect" mit dem App-Symbol.
        Provider(id: "garmin", label: "Garmin Connect™", canSync: false, logo: "GarminConnectApp"),
        Provider(id: "polar", label: "Polar", canSync: true, logo: "PolarLogo"),
        Provider(id: "coros", label: "COROS", canSync: true, apiPath: "coros/mcp"),
        Provider(id: "suunto", label: "Suunto", canSync: true, logo: "SuuntoLogo"),
    ]

    @State private var status: [String: Api.IntegrationStatus] = [:]
    @State private var busy: String?
    @State private var safariURL: IdentifiedURL?
    @State private var syncMsg: String?
    @State private var meldung: String?   // Ergebnis des Verknuepfens (KontoVerbinden)
    // Stand des laufenden Imports (nur einer zur Zeit, `busy` sagt welcher).
    @State private var stand: Api.SyncStand?
    // Zaehlt fertige Importe. Die Sportart-Liste haengt daran und holt sich neu — sonst
    // erschiene ein beim Import NEU entdeckter Modus erst nach einem Neustart der App.
    @State private var fertigZaehler = 0

    /// Die Anbieter dieser Ansicht — bei `nur` hoechstens einer (Xiaomi ist kein `Provider`).
    private var sichtbar: [Provider] { providers.filter { nur == nil || $0.id == nur } }
    private func zeigt(_ id: String) -> Bool { nur == nil || nur == id }

    var body: some View {
        List {
            // Der Hinweis ueber den Konten-Karten (web `linked.hint`, gleicher Sinn).
            Section { Text(Loc.t("accounts.sub", lang)).font(.footnote).foregroundStyle(.secondary) }
            ForEach(sichtbar, id: \.id) { p in
                if let st = status[p.id], !(p.id == "garmin" && !st.available && !st.linked) {
                    if !st.available && !st.linked {
                        row(p.label, sub: Loc.t("accounts.notAvailable", lang), connected: false, logo: p.logo) { EmptyView() }
                    } else {
                        let abgelaufen = st.linked && (st.expired ?? false)
                        row(p.label,
                            sub: abgelaufen ? Loc.t("settings.coros.expiredHint", lang)
                               : st.linked ? Loc.t(p.id == "coros" ? "accounts.corosNote"
                                                    : (p.id == "polar" ? "accounts.polarNote"
                                                       : (p.id == "garmin" ? "settings.garmin.connected" : "accounts.connected")), lang)
                                           : Loc.t(p.id == "garmin" ? "settings.garmin.hint" : "accounts.sub", lang),
                            connected: st.linked && !abgelaufen, logo: p.logo) {
                            // Garmin: zwei Schritte, bis Uhr-Kopplung UND Garmin Connect stehen (Web GarminCard, 05.11.2026).
                            if p.id == "garmin" { GarminBeidesHinweis(zu: "code", wann: "nichtBeide") }
                            // Verbindungslimit bei Garmin (web 23.12.2026), Schalter am Server; der Knopf bleibt.
                            if p.id == "garmin", !st.linked, st.limit == true { GarminLimitHinweis(lang: lang) }
                            // COROS hat die Erneuerung abgelehnt (19.10.2026, wie im Web): ehrlich sagen und
                            // neu verbinden lassen statt „Verbunden“. Neu verbinden ersetzt die Tokens am Link.
                            if abgelaufen {
                                Text(Loc.t("settings.coros.expired", lang))
                                    .font(.subheadline.weight(.semibold)).foregroundStyle(.orange)
                            }
                            HStack {
                                if !st.linked || abgelaufen {
                                    Button(Loc.t(abgelaufen ? "settings.coros.reconnect" : "accounts.connect", lang)) { connect(p) }
                                        .buttonStyle(.borderedProminent).controlSize(.small).disabled(busy != nil)
                                } else {
                                    if p.canSync {
                                        Button(Loc.t("accounts.import", lang)) { sync(p) }
                                            .buttonStyle(.bordered).controlSize(.small).disabled(busy != nil)
                                    }
                                    Button(Loc.t("accounts.disconnect", lang), role: .destructive) { unlink(p) }
                                        .buttonStyle(.bordered).controlSize(.small).disabled(busy != nil)
                                }
                            }
                        }
                        if busy == p.id, let stand, stand.laeuft { balken(stand) }
                        // Nur COROS: welchen Modus man auf der Uhr waehlt, und was der Export
                        // NICHT liefert. Pumpfoil gibt es auf keiner COROS-Uhr als Sportart.
                        // Suunto: welchen Modus man waehlt (Web seit 17.10.2026) — die Sportart bestimmen wir selbst.
                        if p.id == "suunto" {
                            Text(Loc.t("settings.suunto.activity", lang))
                                .font(.caption).foregroundStyle(.secondary)
                                .padding(.top, 6)
                        }
                        if p.id == "garmin" { GarminHinweise(lang: lang, keinExport: st.linked && st.activity_export == false) }
                        if p.id == "coros" && st.linked {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(Loc.t("accounts.coros.best", lang))
                                Text(Loc.t("accounts.coros.limit", lang))
                            }
                            .font(.caption).foregroundStyle(.secondary)
                            .padding(.top, 6)
                        }
                        if st.linked {
                            SportAuswahl(pfad: p.pfad, lang: lang, neuLaden: fertigZaehler)
                            ModusZuordnung(pfad: p.pfad, anbieter: p.id, lang: lang, neuLaden: fertigZaehler)
                        }
                    }
                }
            }
            if zeigt("xiaomi") { XiaomiHinweis(lang: lang) }
            // KI-Zugang (MCP) steht seit 22.11.2026 unter Einstellungen › Konto (SettingsView.kontoTeil, web 3139830a).
        }
        .brandToolbarWenn(!eingebettet, Loc.t("accounts.title", lang))
        .navigationBarTitleDisplayMode(.inline)
        .task { await refresh() }
        .alert(meldung ?? "", isPresented: Binding(get: { meldung != nil }, set: { if !$0 { meldung = nil } })) {
            Button("OK", role: .cancel) { meldung = nil }
        }
        .sheet(item: $safariURL) { item in SafariView(url: item.url).ignoresSafeArea() .onDisappear { Task { await refresh() } } }
        .alert(Loc.t("accounts.import", lang), isPresented: Binding(get: { syncMsg != nil }, set: { if !$0 { syncMsg = nil } })) {
            Button("OK", role: .cancel) { syncMsg = nil }
        } message: { Text(syncMsg ?? "") }
    }

    @ViewBuilder private func row(_ title: String, sub: String, connected: Bool, logo: String? = nil, @ViewBuilder actions: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                if let logo { Image(logo).resizable().scaledToFit().frame(height: 20) }
                Text(title).font(.headline)
                if connected { Image(systemName: "checkmark.circle.fill").foregroundStyle(Color.accentColor) }
            }
            Text(sub).font(.caption).foregroundStyle(.secondary)
            actions()
        }
        .padding(.vertical, 2)
    }

    private func refresh() async {
        for p in sichtbar { status[p.id] = try? await Api.integrationStatus(p.pfad) }
    }
    private func connect(_ p: Provider) {
        busy = p.id
        Task {
            await KontoVerbinden.starten(p.pfad) { satz in
                if !satz.isEmpty { meldung = satz }
                Task { await refresh() }
            }
            busy = nil
        }
    }
    /// Balken samt „x von y Trainings" — dasselbe Bild wie in der PWA.
    @ViewBuilder private func balken(_ st: Api.SyncStand) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            if st.gesamt > 0 {
                ProgressView(value: Double(st.fertig), total: Double(st.gesamt))
                Text(Loc.t("accounts.sync.progress", lang)
                        .replacingOccurrences(of: "{fertig}", with: String(st.fertig))
                        .replacingOccurrences(of: "{gesamt}", with: String(st.gesamt)))
                    .font(.caption).foregroundStyle(.secondary)
            } else {
                ProgressView()
                if let s = st.schritt, !s.isEmpty {
                    Text(s).font(.caption).foregroundStyle(.secondary)
                }
            }
        }
        .padding(.top, 6)
    }

    /// Der Import laeuft serverseitig im Hintergrund weiter, nachdem `POST /sync` zurueckkam
    /// (sonst laeuft der Proxy in den Timeout — im Web gab es dafuer am 07.09.2026 einen
    /// „502 Proxy Error", waehrend der Import in Ruhe durchlief). Der Aufruf stoesst also nur an;
    /// hier wird der Stand abgefragt, bis er fertig ist.
    private func sync(_ p: Provider) {
        busy = p.id
        stand = Api.SyncStand(laeuft: true, gesamt: 0, fertig: 0, schritt: nil, daten: nil)
        Task {
            do {
                _ = try await Api.integrationSync(p.pfad)
                var letzter: Api.SyncStand?
                while true {
                    let st = try await Api.syncProgress(p.pfad)
                    letzter = st
                    if !st.laeuft { break }
                    stand = st
                    try await Task.sleep(nanoseconds: 1_500_000_000)
                }
                syncMsg = ergebnisText(letzter)
            } catch {
                syncMsg = Loc.t("accounts.importError", lang)
            }
            stand = nil
            fertigZaehler += 1
            await refresh(); busy = nil
        }
    }

    /// Der Schlusssatz. Vorher zeigte die App die ROHE englische Servermeldung
    /// („no new exercises") — genau das hat Jan am 07.09.2026 im Web gemeldet.
    /// Codes stammen aus `suunto._grund_code`; unbekannte werden weggelassen statt roh gezeigt.
    private func ergebnisText(_ st: Api.SyncStand?) -> String {
        let d = st?.daten
        // Zaehlt der Server die Gruende mit (Suunto), sind sie aussagekraeftiger als eine nackte
        // „uebersprungen"-Zahl: „3 zu kurz" sagt, was zu tun ist, „3 uebersprungen" nicht.
        // Codes aus `suunto._grund_code`; unbekannte werden weggelassen statt roh gezeigt.
        let bekannt = [("kein_gps", "noGps"), ("doppelt", "dupe"), ("zu_kurz", "tooShort"),
                       ("gefiltert", "filtered"), ("spaeter", "later"), ("fehler", "error")]
        let gruende = bekannt.compactMap { code, key -> String? in
            guard let n = d?.reasons?[code], n > 0 else { return nil }
            return Loc.t("accounts.sync.why." + key, lang)
                .replacingOccurrences(of: "{n}", with: String(n))
        }
        if !gruende.isEmpty {
            var teile: [String] = []
            if let n = d?.imported, n > 0 {
                teile.append(Loc.t("accounts.sync.imported", lang)
                                .replacingOccurrences(of: "{n}", with: String(n)))
            }
            teile.append(contentsOf: gruende)
            return teile.joined(separator: " \u{00b7} ")
        }
        // Ohne Gruende beide Zahlen nennen — bei COROS sind die uebersprungenen die schon
        // vorhandenen Trainings, und „9 importiert" allein liesse offen, was mit den anderen war.
        let imp = d?.imported ?? 0, skip = d?.skipped ?? 0
        if imp > 0 || skip > 0 {
            return Loc.t("accounts.importResult", lang)
                .replacingOccurrences(of: "{imported}", with: String(imp))
                .replacingOccurrences(of: "{skipped}", with: String(skip))
        }
        return Loc.t("accounts.sync.nothingNew", lang)
    }
    private func unlink(_ p: Provider) {
        busy = p.id
        Task { try? await Api.integrationUnlink(p.pfad); await refresh(); busy = nil }
    }
}

/// Xiaomi/Redmi haben keine eigene Schnittstelle fuer uns (Xiaomis Health-Cloud ist nur fuer
/// Partner offen, und eine App auf der Uhr laesst Xiaomi nicht zu). Der Umweg ist aber offiziell:
/// Xiaomi und Suunto haben ihre Apps 2024 miteinander verbunden, weltweit ausser China. Deshalb
/// steht hier eine Anleitung und keine Xiaomi-Verknuepfung — Spiegel der PWA (`db914137`).
/// Garmin nimmt gerade vermutlich keine neuen Verknuepfungen an (web GarminCard, 23.12.2026).
private struct GarminLimitHinweis: View {
    let lang: String
    var body: some View {
        Text(Loc.t("garmin.limit", lang)).font(.subheadline)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12).padding(.vertical, 8)
            .background(Color.orange.opacity(0.10)).clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.orange.opacity(0.4), lineWidth: 1))
    }
}

/// Garmin Connect: Hinweis bei ausgeschaltetem Teilen und die vier Punkte wie im Web (LinkedAccounts.tsx GarminCard).
private struct GarminHinweise: View {
    let lang: String
    let keinExport: Bool
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            if keinExport {
                Text(Loc.t("settings.garmin.noExport", lang)).font(.subheadline.weight(.semibold)).foregroundStyle(.orange)
            }
            ForEach(Array(["settings.garmin.help1", "settings.garmin.help2", "settings.garmin.help3",
                           "settings.garmin.help4"].enumerated()), id: \.offset) { i, k in
                Text("\(i + 1). " + Loc.t(k, lang)).font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(.top, 6)
    }
}

private struct XiaomiHinweis: View {
    let lang: String
    var body: some View {
        Section {
            VStack(alignment: .leading, spacing: 6) {
                Text(Loc.t("accounts.xiaomi.hint", lang)).font(.footnote)
                // Ein Parameter statt `{ i, key in }` — beides ist gueltig (mit `-typecheck`
                // nachgeprueft, Swift zerlegt ein Tupel-Argument durchaus in zwei Parameter,
                // wie es `FeedbackView.anhangBereich` seit dem Release auch tut).
                ForEach(Array(["accounts.xiaomi.step1", "accounts.xiaomi.step2",
                               "accounts.xiaomi.step3"].enumerated()), id: \.offset) { schritt in
                    HStack(alignment: .top, spacing: 6) {
                        Text("\(schritt.offset + 1).").font(.footnote.weight(.semibold))
                        Text(Loc.t(schritt.element, lang)).font(.footnote)
                    }
                }
                Text(Loc.t("accounts.xiaomi.note", lang)).font(.caption).foregroundStyle(.secondary)
            }
            .padding(.vertical, 2)
        } header: {
            Text(Loc.t("accounts.xiaomi.title", lang))
        }
    }
}

// Kein retroaktives URL: Identifiable (Warnung/Fehler bei importiertem Typ) — eigener Wrapper.
struct IdentifiedURL: Identifiable { let url: URL; var id: String { url.absoluteString } }

// SFSafariViewController-Brücke für den OAuth-Flow.
struct SafariView: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> SFSafariViewController { SFSafariViewController(url: url) }
    func updateUIViewController(_ vc: SFSafariViewController, context: Context) {}
}


/// Welche Sportart-Modi eines verknüpften Kontos importiert werden.
///
/// Für Pumpfoil gibt es auf keiner Uhr einen eigenen Modus, also stellen die Leute irgendetwas
/// ein — an unseren eigenen Daten nachgezählt kamen acht Suunto-Sessions als „cycling" herein
/// und waren echtes Pumpfoilen. Eine feste Liste erlaubter Sportarten wäre deshalb ein
/// Verlustgeschäft. Der Server merkt sich, was das Konto tatsächlich liefert; hier kann man
/// abwählen. Neu Auftauchendes ist immer ausgewählt, bis der Nutzer etwas anderes sagt.
///
/// Angezeigt werden nur Modi mit Ortung — ein Hallenmodus wäre hier eine Zeile ohne Sinn.
private struct SportAuswahl: View {
    let pfad: String
    let lang: String
    /// Wird nach jedem fertigen Import hochgezaehlt; die Liste holt sich dann neu, damit ein
    /// dabei NEU entdeckter Modus sofort erscheint.
    let neuLaden: Int
    @State private var sports: [Api.ImportSport] = []
    @State private var geladen = false

    var body: some View {
        Group {
            // ACHTUNG: der Ladehinweis ist keine Kosmetik. Eine View, die im Ausgangszustand
            // NICHTS ausgibt, fuehrt ihren `.task` nicht aus — am 07.09.2026 an zwei Ansichten
            // belegt (SpotRecordsView, SpotNotesView). Ohne diesen Zweig lud die Liste nie.
            if !geladen {
                Text(Loc.t("common.loading", lang)).font(.caption).foregroundStyle(.secondary)
            } else {
                VStack(alignment: .leading, spacing: 4) {
                    Text(Loc.t("accounts.sports.title", lang)).font(.subheadline.weight(.semibold))
                    Text(Loc.t("accounts.sports.hint", lang)).font(.caption).foregroundStyle(.secondary)
                    if sports.isEmpty {
                        Text(Loc.t("accounts.sports.none", lang)).font(.caption).foregroundStyle(.secondary)
                    } else {
                        // Die Schalter brauchen Luft: bei vier Zeilen ohne Abstand beruehren sich
                        // die Schalter-Kapseln fast und die Liste liest sich als ein Block
                        // (Jan, 07.09.2026, mit Screenshot). `spacing` allein reicht nicht — ein
                        // Schalter ist hoeher als seine Textzeile, also zusaetzlich Polster je
                        // Zeile und ein Trenner, damit man Zeile und Schalter zusammen liest.
                        VStack(alignment: .leading, spacing: 0) {
                            ForEach(Array(sports.enumerated()), id: \.element.sport_key) { eintrag in
                                if eintrag.offset > 0 { Divider() }
                                Toggle(isOn: Binding(
                                    get: { eintrag.element.importieren },
                                    set: { neu in umschalten(eintrag.element.sport_key, neu) }
                                )) {
                                    HStack(spacing: 6) {
                                        Text(eintrag.element.label)
                                        Text("(\(eintrag.element.gesehen)×)").foregroundStyle(.secondary)
                                    }
                                    .font(.callout)
                                }
                                .toggleStyle(.switch)
                                .padding(.vertical, 7)
                            }
                        }
                        .padding(.top, 4)
                    }
                }
                .padding(.vertical, 8)
            }
        }
        .task(id: neuLaden) {
            sports = (try? await Api.importSports(pfad)) ?? []
            geladen = true
        }
    }

    private func umschalten(_ key: String, _ an: Bool) {
        // Erst anzeigen, dann speichern — ein Schalter soll sofort reagieren.
        if let i = sports.firstIndex(where: { $0.sport_key == key }) {
            let alt = sports[i]
            sports[i] = Api.ImportSport(sport_key: alt.sport_key, label: alt.label,
                                        importieren: an, gesehen: alt.gesehen)
        }
        Task {
            if let neu = try? await Api.setImportSports(pfad, [key: an]) { sports = neu }
        }
    }
}


/// Modus -> Sportart (19.10.2026, Suunto, Polar, COROS; wie im Web): Pumpfoil gibt es auf keiner
/// Uhr als Modus, hier sagt der Nutzer, was er in welchem Modus faehrt
/// (server: importsports.sport_fuer_modus, settings.<anbieter>_sport_je_modus).
///
/// Bewusst NICHT in SportAuswahl: dort liegen alle Schalter in EINER List-Zeile, ein Menue dazu
/// teilte sich die Tippflaeche mit ihnen. Hier bekommt jeder Modus eine eigene Zeile.
private struct ModusZuordnung: View {
    let pfad: String
    let anbieter: String
    let lang: String
    let neuLaden: Int
    @State private var modi: [Api.ImportSport] = []
    @State private var zuordnung: [String: String] = [:]
    @State private var geladen = false

    var body: some View {
        Group {
            // Ladehinweis wie in SportAuswahl: ohne Ausgabe liefe der `.task` nie.
            if !geladen {
                Text(Loc.t("common.loading", lang)).font(.caption).foregroundStyle(.secondary)
            } else {
                ForEach(modi, id: \.sport_key) { m in
                    Menu {
                        Button(Loc.t("settings.sports.countsDefault", lang)) { zuordnen(m.sport_key, nil) }
                        ForEach(sortiereSports(SPORTS.filter { $0 != "other" }, lang: lang), id: \.self) { k in
                            Button(Loc.t("cls.sport.\(k)", lang)) { zuordnen(m.sport_key, k) }
                        }
                    } label: {
                        HStack {
                            Text("\(m.label) · \(Loc.t("settings.sports.countsAs", lang))")
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text(zuordnung[m.sport_key].map { Loc.t("cls.sport.\($0)", lang) }
                                 ?? Loc.t("settings.sports.countsDefault", lang))
                        }
                        .font(.callout)
                    }
                }
            }
        }
        .task(id: neuLaden) {
            let alle = (try? await Api.importSports(pfad)) ?? []
            modi = alle.filter { $0.importieren }
            if let s = try? await Api.settings() {
                zuordnung = (s["\(anbieter)_sport_je_modus"] as? [String: String]) ?? [:]
            }
            geladen = true
        }
    }

    private func zuordnen(_ key: String, _ sport: String?) {
        var neu = zuordnung
        if let sport { neu[key] = sport } else { neu.removeValue(forKey: key) }
        zuordnung = neu
        Task { try? await Api.saveSettings(["\(anbieter)_sport_je_modus": neu]) }
    }
}

/// KI-Zugang (MCP) — Adresse zum Eintragen und wer gerade Zugriff hat (PWA LinkedAccounts.tsx
/// McpCard). Die Liste ist der wichtigere Teil: man kann nur zumachen, was man sieht. Ein schon
/// ausgegebenes Token laeuft nur ab — das sagt der Hinweis, statt „sofort gesperrt" zu behaupten.
/// Seit 22.11.2026 unter Einstellungen › Konto (SettingsView), nicht mehr als Reiter unter Uhr & Konten.
struct McpSection: View {
    let lang: String
    @State private var st: Api.McpStatus? = nil
    @State private var kopiert = false

    var body: some View {
        Section {
            if let s = st {
                inhalt(s)
            } else {
                ProgressView()
            }
        } header: {
            Text(Loc.t("mcp.cardTitle", lang))
        } footer: {
            Text(Loc.t("mcp.cardHint", lang))
        }
        .task { await laden() }
    }

    @ViewBuilder private func inhalt(_ s: Api.McpStatus) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(Loc.t("mcp.cardUrlLabel", lang)).font(.caption).foregroundStyle(.secondary)
            Text(s.url).font(.callout.monospaced()).textSelection(.enabled)
            Button(Loc.t(kopiert ? "mcp.copied" : "mcp.copy", lang)) {
                UIPasteboard.general.string = s.url
                kopiert = true
            }
            .font(.callout).buttonStyle(.borderless)
        }
        Text(Loc.t("mcp.cardScope", lang)).font(.callout).foregroundStyle(.secondary)
        if s.verbunden.isEmpty {
            Text(Loc.t("mcp.none", lang)).font(.callout).foregroundStyle(.secondary)
        } else {
            ForEach(s.verbunden) { v in zeile(v) }
            Text(Loc.t("mcp.revokeNote", lang)).font(.caption).foregroundStyle(.secondary)
        }
    }

    private func zeile(_ v: Api.McpVerbindung) -> some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text(v.name).fontWeight(.medium)
                Text(datumsZeile(v)).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Button(Loc.t("mcp.revoke", lang)) { schliessen(v.client_id) }.buttonStyle(.borderless)
        }
    }

    private func datumsZeile(_ v: Api.McpVerbindung) -> String {
        let seit: String = Loc.t("mcp.since", lang).replacingOccurrences(of: "{d}", with: TimeFmt.shortDate(v.seit, nil) ?? v.seit)
        guard let z = v.zuletzt else { return seit }
        return seit + " · " + Loc.t("mcp.last", lang).replacingOccurrences(of: "{d}", with: TimeFmt.shortDate(z, nil) ?? z)
    }

    private func schliessen(_ id: String) {
        Task {
            try? await Api.mcpVerbindungSchliessen(id)
            await laden()
        }
    }

    private func laden() async { st = (try? await Api.mcpStatus()) ?? st }
}


/// Polar, Suunto, COROS verknuepfen mit Rueckweg IN die App (29.10.2026).
///
/// Vorher oeffnete die App den Hersteller im SFSafariViewController; der Rueckweg landete auf
/// pumpfoil.org, wo niemand angemeldet ist, und seit S-014 (Security-Review) zeigt der Server dort
/// eine Bestaetigungsseite. Jetzt wie die Anmeldung: `ASWebAuthenticationSession` mit unserem Schema,
/// der Server leitet bei `connect?app=1` auf `pumpfoil://konten?verknuepfen=…&code=…&state=…`, und die
/// App schliesst mit IHREM Token ab (`…/abschliessen`, fremder Link -> 403).
@MainActor
enum KontoVerbinden {
    private static var sitzung: ASWebAuthenticationSession?
    private static let anker = AuthAnker()
    private static let pfade = ["polar": "polar", "suunto": "suunto", "strava": "strava",
                                "coros": "coros", "coros-mcp": "coros/mcp", "garmin": "garmin"]
    private static let texte: [String: [String: String]] = [
        "ok": ["de": "Konto verbunden ✓", "gsw": "Konto verbunde ✓", "de-AT": "Konto verbunden ✓", "en": "Account connected ✓", "fr": "Compte connecté ✓", "it": "Account collegato ✓", "es": "Cuenta conectada ✓", "fi": "Tili yhdistetty ✓", "nl": "Account gekoppeld ✓", "cs": "Účet propojen ✓", "pl": "Konto połączone ✓", "pt": "Conta conectada ✓", "pt-PT": "Conta ligada ✓", "ja": "アカウントを連携しました ✓", "zh": "账户已关联 ✓", "ru": "Аккаунт подключён ✓", "id": "Akun terhubung ✓", "nb": "Konto koblet til ✓", "hr": "Račun povezan ✓", "da": "Konto forbundet ✓", "sv": "Konto anslutet ✓", "hu": "Fiók csatlakoztatva ✓"],
        "abgebrochen": ["de": "Verbinden abgebrochen.", "gsw": "Verbinde abbroche.", "de-AT": "Verbinden abgebrochen.", "en": "Connecting cancelled.", "fr": "Connexion annulée.", "it": "Collegamento annullato.", "es": "Conexión cancelada.", "fi": "Yhdistäminen peruttu.", "nl": "Koppelen geannuleerd.", "cs": "Propojení zrušeno.", "pl": "Łączenie anulowane.", "pt": "Conexão cancelada.", "pt-PT": "Ligação cancelada.", "ja": "連携をキャンセルしました。", "zh": "已取消关联。", "ru": "Подключение отменено.", "id": "Penghubungan dibatalkan.", "nb": "Tilkobling avbrutt.", "hr": "Povezivanje otkazano.", "da": "Forbindelse annulleret.", "sv": "Anslutningen avbröts.", "hu": "Csatlakozás megszakítva."],
        "fremd": ["de": "Dieser Verbinden-Link stammt von einem anderen Konto — es wurde nichts verknüpft.", "gsw": "Dä Verbinde-Link isch vomene andere Konto — es isch nüt verchnüpft worde.", "de-AT": "Dieser Verbinden-Link is von an anderen Konto — es is nix verknüpft worden.", "en": "This connect link came from a different account — nothing was linked.", "fr": "Ce lien de connexion vient d'un autre compte — rien n'a été associé.", "it": "Questo link di collegamento proviene da un altro account — non è stato collegato nulla.", "es": "Este enlace de conexión viene de otra cuenta; no se ha vinculado nada.", "fi": "Tämä yhdistämislinkki tuli toiselta tililtä — mitään ei yhdistetty.", "nl": "Deze koppellink komt van een ander account — er is niets gekoppeld.", "cs": "Tento odkaz k propojení pochází z jiného účtu — nic nebylo propojeno.", "pl": "Ten link do połączenia pochodzi z innego konta — nic nie zostało połączone.", "pt": "Este link de conexão veio de outra conta — nada foi vinculado.", "pt-PT": "Esta ligação de associação veio de outra conta — nada foi associado.", "ja": "この連携リンクは別のアカウントのものです。何も連携されていません。", "zh": "此关联链接来自另一个账户，没有进行任何关联。", "ru": "Эта ссылка для подключения от другого аккаунта — ничего не связано.", "id": "Tautan penghubung ini dari akun lain — tidak ada yang dihubungkan.", "nb": "Denne tilkoblingslenken kom fra en annen konto — ingenting ble koblet.", "hr": "Ova poveznica za povezivanje potječe s drugog računa — ništa nije povezano.", "da": "Dette forbindelseslink kom fra en anden konto — intet blev tilknyttet.", "sv": "Den här anslutningslänken kom från ett annat konto — inget kopplades.", "hu": "Ez a csatlakozási link egy másik fiókból származik — semmi sem lett összekapcsolva."],
        "fehler": ["de": "Verbinden fehlgeschlagen — bitte erneut versuchen.", "gsw": "Verbinde fehlgschlage — bitte nomol probiere.", "de-AT": "Verbinden ist schiefgegangen — bitte nomal probieren.", "en": "Connection failed — please try again.", "fr": "Échec de la connexion — réessaie.", "it": "Collegamento non riuscito — riprova.", "es": "La conexión falló; inténtalo de nuevo.", "fi": "Yhdistäminen epäonnistui — yritä uudelleen.", "nl": "Koppelen mislukt — probeer het opnieuw.", "cs": "Propojení selhalo — zkus to prosím znovu.", "pl": "Połączenie nie udało się — spróbuj ponownie.", "pt": "Falha na conexão — tente novamente.", "pt-PT": "Falha na ligação — tenta novamente.", "ja": "連携に失敗しました。もう一度お試しください。", "zh": "关联失败，请重试。", "ru": "Не удалось подключить — попробуй ещё раз.", "id": "Koneksi gagal — silakan coba lagi.", "nb": "Tilkobling mislyktes — prøv igjen.", "hr": "Povezivanje nije uspjelo — pokušaj ponovno.", "da": "Forbindelsen mislykkedes — prøv venligst igen.", "sv": "Anslutningen misslyckades — försök igen.", "hu": "A csatlakozás sikertelen — kérlek, próbáld újra."],
    ]

    static func text(_ key: String) -> String {
        let l = Api.uiLang
        return texte[key]?[l] ?? texte[key]?["en"] ?? key
    }

    /// Oeffnet den Hersteller und meldet das Ergebnis als Satz (leer = Fenster ohne Ergebnis geschlossen).
    static func starten(_ provider: String, fertig: @escaping @MainActor (String) -> Void) async {
        guard let s = try? await Api.integrationAuthorizeURL(provider), let url = URL(string: s) else {
            fertig(text("fehler")); return
        }
        let sz = ASWebAuthenticationSession(url: url, callbackURLScheme: "pumpfoil") { rueck, _ in
            Task { @MainActor in
                guard let rueck, let q = URLComponents(url: rueck, resolvingAgainstBaseURL: false)?.queryItems
                else { fertig(""); return }
                func wert(_ n: String) -> String? { q.first { $0.name == n }?.value }
                let pfad = pfade[wert("verknuepfen") ?? ""] ?? provider
                fertig(await abschliessen(pfad, code: wert("code"), state: wert("state"), error: wert("error")))
            }
        }
        sz.presentationContextProvider = anker
        sz.start()
        sitzung = sz
    }

    private static func abschliessen(_ pfad: String, code: String?, state: String?, error: String?) async -> String {
        do {
            let r = try await Api.verknuepfungAbschliessen(pfad, code: code, state: state, error: error)
            let w = r.weiter ?? ""
            if w.contains("=connected") { return text("ok") }
            if w.contains("=cancelled") { return text("abgebrochen") }
            let teile = [r.titel, r.text].compactMap { $0 }.filter { !$0.isEmpty }
            return teile.isEmpty ? text("fehler") : teile.joined(separator: " — ")
        } catch ApiError.http(let status, _) where status == 403 {
            return text("fremd")
        } catch {
            return text("fehler")
        }
    }
}

// MARK: - Garmin: beides verbinden

// Garmin: BEIDES verbinden (Web GarminBeides.tsx, 05.11.2026; App-Port 06.11.). Garmin Connect bringt die vollstaendige
// Aufnahme, nur die Kopplung per Code bringt Einstellungen, Foils und Layouts auf die Uhr. Kurz halten (Jan: „der hinweis
// ist viiiiiil zu lang"). Hier statt in einer eigenen Datei, damit kein xcodegen-Lauf noetig ist.
// Die Ziele sind Reiter: Garmin Connect = Uhren › Garmin Connect, Code = Uhren › Uhr › Anleitung › Garmin. `ReiterSpeicher`
// wird nur beim Erscheinen gelesen -> fuer schon sichtbare Reiter zusaetzlich eine Benachrichtigung (`garminZiel`).
extension Notification.Name {
    static let garminZiel = Notification.Name("pumpfoil.garminZiel")
}

enum GarminZiel {
    /// zu: "gc" oder "code".
    static func oeffnen(_ zu: String) {
        ReiterSpeicher.setze("home", "uhren")
        if zu == "gc" {
            ReiterSpeicher.setze("uhren", "garmin")
        } else {
            ReiterSpeicher.setze("uhren", "uhr")
            ReiterSpeicher.setze("uhrteil", "guide")
            ReiterSpeicher.setze("uhrguide", "garmin")
        }
        NotificationCenter.default.post(name: .garminZiel, object: zu)
    }
}

struct GarminStand {
    let uhr: Bool; let gc: Bool; let da: Bool
    /// Regel je Ort (Web GarminBeidesHinweis): "immer", "nichtBeide" oder "genauEins".
    static func zeigen(_ s: GarminStand?, wann: String) -> Bool {
        if wann == "immer" { return true }
        guard let s, !(s.uhr && s.gc) else { return false }
        return wann != "genauEins" || s.uhr || s.gc
    }
}

func garminStandLaden() async -> GarminStand? {
    guard let st = try? await Api.integrationStatus("garmin"), let ds = try? await Api.myDevices() else { return nil }
    return GarminStand(uhr: ds.contains { $0.platform == "garmin" && $0.revoked_at == nil }, gc: st.linked, da: st.available)
}

private struct GarminKasten<Inhalt: View>: View {
    @ViewBuilder let inhalt: Inhalt
    var body: some View {
        inhalt
            .font(.subheadline)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12).padding(.vertical, 8)
            .background(Color.accentColor.opacity(0.10), in: RoundedRectangle(cornerRadius: 12))
            .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.accentColor.opacity(0.30), lineWidth: 1))
    }
}

private struct GarminZielKnopf: View {
    let zu: String
    let lang: String
    var body: some View {
        Button { GarminZiel.oeffnen(zu) } label: {
            Text(Loc.t(zu == "gc" ? "garmin.beides.zuGc" : "garmin.beides.zuCode", lang) + " →").fontWeight(.semibold)
        }
        .buttonStyle(.borderless)
    }
}

/// Zwei Schritte fuer Anleitung, Garmin-Karte und „Meine Uhr(en)". `wann`: "immer" (Garmin-Anleitung), "nichtBeide"
/// (Garmin-Connect-Karte), sonst "genauEins" — nur wer eines von beiden schon hat, bekommt den Hinweis aufs andere.
/// Der Kasten selbst, ohne eigenes Laden — in Listen laedt die Liste den Stand (eine leere Zeile saehe man dort).
struct GarminBeidesKasten: View {
    @AppStorage("appLang") private var lang = "de"
    var zu: String? = nil
    var body: some View {
        GarminKasten {
            VStack(alignment: .leading, spacing: 2) {
                Text("1. " + Loc.t("garmin.beides.schritt1", lang))
                Text("2. " + Loc.t("garmin.beides.schritt2", lang))
                if let zu { GarminZielKnopf(zu: zu, lang: lang).padding(.top, 2) }
            }
        }
    }
}

/// Mit eigenem Laden, fuer Stapel (VStack/ScrollView). Leere Group laedt nicht (Memory swiftui-leere-group-laedt-nicht)
/// -> solange nichts zu zeigen ist, ein unsichtbarer Platzhalter, an dem `.task` haengt.
struct GarminBeidesHinweis: View {
    var zu: String? = nil
    var wann: String = "genauEins"
    @State private var stand: GarminStand?

    var body: some View {
        Group {
            if GarminStand.zeigen(stand, wann: wann) { GarminBeidesKasten(zu: zu) } else { Color.clear.frame(height: 0) }
        }
        .task { if wann != "immer" { stand = await garminStandLaden() } }
    }
}

/// Home: nur wenn genau EINES von beiden verbunden ist, wegklickbar je Fall (Merker wie im Web `foil_garmin_beides`).
struct GarminBeidesBanner: View {
    @AppStorage("appLang") private var lang = "de"
    @AppStorage("foil_garmin_beides") private var weg = ""
    @State private var stand: GarminStand?

    private var fehlt: String? {
        guard let s = stand, s.da else { return nil }
        if s.uhr && !s.gc { return "gc" }
        if s.gc && !s.uhr { return "code" }
        return nil
    }

    var body: some View {
        Group {
            if let f = fehlt, weg != f {
                GarminKasten {
                    HStack(alignment: .top) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(Loc.t(f == "gc" ? "garmin.fehltGc" : "garmin.fehltCode", lang))
                            GarminZielKnopf(zu: f, lang: lang)
                        }
                        Spacer(minLength: 8)
                        Button { weg = f } label: { Image(systemName: "xmark").foregroundStyle(.secondary) }
                            .buttonStyle(.borderless)
                            .accessibilityLabel(Loc.t("banner.dismiss", lang))
                    }
                }
            } else {
                Color.clear.frame(height: 0)
            }
        }
        .task { stand = await garminStandLaden() }
    }
}
