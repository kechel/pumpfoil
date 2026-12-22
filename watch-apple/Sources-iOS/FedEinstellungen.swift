import SwiftUI
import WebKit

// Einstellungen › Federation fuer Fahrer (web FedEinstellungen.tsx, 07.12.2026 in die App): Reiter Netz · Plattformen ·
// Zustimmung · Meine Daten · Privatsphaere · Verlauf · Stufen. Kein Admin-Bereich. Gaeste anderer Knoten sehen nur den
// Hinweis auf ihre Heimat (und, auf einem Verteiler, die Weiterleitung).

struct FedEinstellungenView: View {
    let lang: String
    /// Reiter beim Oeffnen (z. B. „zustimmung" vom Performance-Board); nil = zuletzt gewaehlter
    var start: String? = nil
    /// true: unter der Reiterzeile der Einstellungen; false: eigene Seite (aus dem Performance-Board geschoben)
    var eingebettet: Bool = true

    @State private var daten: FedFreigaben?
    @State private var fehler: String?
    @State private var ftab: String = ""
    /// Netz-Stand fuer den Kasten „Netz ruht" (web NetzRuhtHinweis, 22.12.2026); nil = unbekannt -> kein Kasten
    @State private var stand: FedNetzStand?

    private static let reiterIds: [String] = ["netz", "plattformen", "zustimmung", "daten", "privat", "verlauf", "stufen"]

    private var reiter: [ReiterDef] {
        FedEinstellungenView.reiterIds.map { ReiterDef(id: $0, label: Fed.t("einstellungen.reiter.\($0)", lang)) }
    }

    private var tabBinding: Binding<String> {
        Binding(get: { ftab.isEmpty ? ReiterSpeicher.von("fed", "netz") : ftab },
                set: { ftab = $0; ReiterSpeicher.setze("fed", $0) })
    }

    // „Federation" ist ein Name (im Web ebenso unuebersetzt: Reiter „Federation")
    @ViewBuilder var body: some View {
        if eingebettet {
            seite.task { await laden() }
        } else {
            seite
                .navigationTitle("Federation")
                .navigationBarTitleDisplayMode(.inline)
                .task { await laden() }
        }
    }

    @ViewBuilder private var seite: some View {
        if let d = daten {
            if let g = d.gast {
                ScrollView { gastKarte(g).padding() }
            } else {
                VStack(spacing: 0) {
                    Reiterleiste(reiter: reiter, aktiv: tabBinding, stufe: 2)
                        .padding(.horizontal).padding(.top, 6)
                    ScrollView {
                        VStack(spacing: 12) {
                            if let st = stand, st.performance_tor == false { netzRuht(dabei: st.dabei) }
                            inhalt
                        }.padding()
                    }
                }
            }
        } else {
            ScrollView { FedLaden(fehler: fehler).padding() }
        }
    }

    @ViewBuilder private var inhalt: some View {
        switch tabBinding.wrappedValue {
        case "plattformen": FedSchaufensterAnsicht(lang: lang)
        case "zustimmung": FedZustimmungReiter(lang: lang)
        case "daten": FedKarte { FedMeineDatenAnsicht(lang: lang) }
        case "privat": FedKarte { FedNetzPrivatAnsicht(lang: lang) }
        case "verlauf": FedKarte { FedZustimmungenAnsicht(lang: lang) }
        case "stufen": FedStufenAnsicht(lang: lang)
        default: FedMeshAnsicht(lang: lang)
        }
    }

    /// Netz ruht (web federation/NetzRuhtHinweis.tsx, wo="einstellungen"): solange der Server das Performance-Board ohne
    /// Zustimmung oeffnet. Reiter bleiben bedienbar; Link auf Nerd-Analysen Teil 7 (was die Federation ist).
    private func netzRuht(dabei: Bool) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(Fed.t("ruht.titel", lang)).font(.headline)
            Text(Fed.t("ruht.text", lang)).font(.subheadline)
            if dabei { Text(Fed.t("ruht.dabei", lang)).font(.subheadline) }
            if let u = URL(string: Api.baseURL + "/nerd-analysen-7") {
                Link(Fed.t("ruht.linkFed", lang), destination: u).font(.subheadline.weight(.semibold))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.orange.opacity(0.4), lineWidth: 1))
    }

    private func gastKarte(_ g: FedGastHeimat) -> some View {
        FedKarte {
            FedWeiterleitungSchalter(lang: lang)
            Text(Fed.t("fed.gast", lang, ["heimat": g.heimat])).font(.subheadline.weight(.semibold))
            if let u = fedLinkUrl(g.heimat_url + "/federation/einstellungen") {
                Link(g.heimat + " ↗", destination: u)
            }
        }
    }

    private func laden() async {
        if ftab.isEmpty, let s = start { ftab = s; ReiterSpeicher.setze("fed", s) }
        do { daten = try await Api.fedFreigaben() } catch { fehler = Fed.fehlerText(error, lang) }
        stand = try? await Api.fedGlobal()
    }
}

/// Einstellungen › Privatsphaere: Weg zu Zustimmung, Freigaben und „Meine Daten" (web Settings.tsx, settings.fedLink).
/// Ohne Federation am Server (404) oder solange unbekannt: nichts.
struct FedLinkSection: View {
    let lang: String
    let aktion: () -> Void
    @ObservedObject private var fed = FedZustand.shared

    var body: some View {
        if fed.aktiv == true {
            Section {
                Button(action: aktion) {
                    (Text("Federation: ").bold() + Text(Fed.t("settings.fedLink", lang)))
                        .font(.subheadline)
                        .foregroundStyle(.primary)
                }
            }
        }
    }
}

/// Nur http(s) aus Fremddaten (web linkUrl).
func fedLinkUrl(_ s: String?) -> URL? {
    guard let s, s.hasPrefix("https://") || s.hasPrefix("http://") else { return nil }
    return URL(string: s)
}

// MARK: - Reiter Zustimmung

/// Beim ersten Mal (fed_global nil) die volle Wahl, danach zusammengeklappt: Stand, Bearbeiten (Popup), Beenden mit den
/// Folgen (web NetzweitSchalter + NetzweitKonto oben); darunter Hinweis unter 16 und Ausweich-Uploads.
struct FedZustimmungReiter: View {
    let lang: String
    @State private var stand: FedNetzStand?
    @State private var fehler: String?

    var body: some View {
        FedKarte {
            schalter
            if stand?.jung == true { FedHinweis(text: Fed.t("einstellungen.jung", lang)) }
            Fed.fett(Fed.t("einstellungen.ausfall", lang))
                .font(.subheadline).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
                .padding(10)
                .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color(.separator), lineWidth: 1))
        }
        .task { await laden() }
    }

    @ViewBuilder private var schalter: some View {
        if let s = stand {
            if !s.istGast {
                if s.fed_global == nil {
                    FedNetzweitErstwahl(stand: s, lang: lang, onGeaendert: { await laden() })
                } else {
                    FedNetzweitKonto(stand: s, lang: lang, onGeaendert: { await laden() })
                }
            }
        } else {
            FedLaden(fehler: fehler)
        }
    }

    private func laden() async {
        do {
            stand = try await Api.fedGlobal()
        } catch {
            fehler = Fed.fehlerText(error, lang)
        }
        await FedZustand.shared.laden()
    }
}

/// Verteiler (web WeiterleitungSchalter): Gast eines anderen Knotens koppelt Uhr/Konten hier, Aufnahmen gehen an die Heimat.
struct FedWeiterleitungSchalter: View {
    let lang: String
    @State private var w: FedWeiterleitung?
    @State private var frage: FedFrage?
    @State private var geladen = false

    var body: some View {
        Group {
            if let w, w.gast, w.verteiler {
                VStack(alignment: .leading, spacing: 6) {
                    Toggle(isOn: Binding(get: { w.weiterleitung }, set: { setzen($0) })) {
                        Text(Fed.t("einstellungen.weiterHaken", lang, ["h": w.heimat ?? ""])).font(.subheadline.weight(.semibold))
                    }
                    Text(Fed.t("consent.weiterleitung", lang)).font(.caption).foregroundStyle(.secondary)
                }
            } else if !geladen {
                ProgressView()
            }
        }
        .task { await laden() }
        .fedFrageAlert($frage, lang: lang)
    }

    private func laden() async {
        do { w = try await Api.fedWeiterleitung() } catch { /* wie im Web: dann kein Schalter */ }
        geladen = true
    }

    private func setzen(_ an: Bool) {
        guard let alt = w else { return }
        let los: @MainActor () async -> Void = {
            do {
                let neu: Bool = try await Api.fedWeiterleitungSetzen(an)
                w = FedWeiterleitung(verteiler: alt.verteiler, gast: alt.gast, heimat: alt.heimat, weiterleitung: neu)
            } catch { }
        }
        if an {
            let text: String = Fed.t("einstellungen.weiterFrage", lang, ["h": alt.heimat ?? ""]) + "\n\n" + Fed.t("consent.weiterleitung", lang)
            frage = FedFrage(text: text, aktion: los)
        } else {
            Task { @MainActor in await los() }
        }
    }
}

// MARK: - Reiter Privatsphaere

/// Was im Netz zu sehen ist, getrennt von „auf diesem Server" (web NetzPrivat): nur Anzeige, Aendern im Popup, erst
/// „Speichern" schickt ab.
struct FedNetzPrivatAnsicht: View {
    let lang: String
    @State private var n: FedNetzPrivat?
    @State private var fb: FedFahrtbild?
    @State private var ladeFehler: String?
    @State private var bearbeiten = false
    @State private var entwurf: [String: Bool] = [:]
    @State private var fbEntwurf: Bool?
    @State private var busy = false
    @State private var fehler: String?

    private static let felder: [String] = ["ort", "uhrzeit", "puls"]

    var body: some View {
        Group {
            if let n { anzeige(n) } else { FedLaden(fehler: ladeFehler) }
        }
        .task { await laden() }
        .sheet(isPresented: $bearbeiten) { popup }
    }

    private func frei(_ feld: String) -> Bool { n?.knoten?.frei(feld) ?? true }

    private func zeile(_ feld: String, _ an: Bool) -> String {
        let aus: String = Fed.t("consent.netz.\(feld).netzAus", lang)
        if !frei(feld) { return aus + " — " + Fed.t("einstellungen.knotenSperrt", lang) }
        if !an { return aus }
        return feld == "puls" ? Fed.t("consent.netz.puls.netzAn", lang) : Fed.t("einstellungen.gezeigt", lang)
    }

    private func fbText(_ an: Bool) -> String {
        an ? Fed.t("einstellungen.fahrtbildAn", lang) : Fed.t("einstellungen.fahrtbildAus", lang)
    }

    /// Ohne eigene Wahl gilt die Vorgabe des Servers — dann mit Zusatz „Vorgabe dieses Servers"
    private func fahrtbildNetz(_ fb: FedFahrtbild) -> String {
        let zusatz: String = fb.eigen == nil ? Fed.t("einstellungen.thisServerSDefault", lang) : ""
        return fbText(fb.an) + zusatz
    }

    private func anzeige(_ n: FedNetzPrivat) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(Fed.t("einstellungen.privTitel", lang)).font(.headline)
                Spacer()
                Button(Fed.t("einstellungen.bearbeiten", lang)) { oeffnen() }.buttonStyle(.bordered)
            }
            ForEach(FedNetzPrivatAnsicht.felder, id: \.self) { f in
                feldZeile(was: Fed.t("consent.netz.\(f).was", lang), lokal: Fed.t("consent.netz.\(f).lokal", lang),
                          netz: zeile(f, n.wert(f)), hervor: n.wert(f) && frei(f))
            }
            if let fb {
                feldZeile(was: Fed.t("einstellungen.pictureOfTheRide", lang), lokal: Fed.t("einstellungen.mapWithTrack", lang),
                          netz: fahrtbildNetz(fb), hervor: fb.an)
            }
            Text(Fed.t("einstellungen.privHinweis", lang)).font(.caption).foregroundStyle(.secondary)
        }
    }

    private func feldZeile(was: String, lokal: String, netz: String, hervor: Bool) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Divider()
            Text(was).font(.subheadline.weight(.semibold))
            Text(Fed.t("einstellungen.privHier", lang) + ": " + lokal).font(.caption).foregroundStyle(.secondary)
            Text(Fed.t("einstellungen.privNetz", lang) + ": " + netz)
                .font(hervor ? .caption.weight(.semibold) : .caption)
                .foregroundStyle(hervor ? Color.primary : Color.secondary)
        }
    }

    private var geaendert: Bool {
        guard let n else { return false }
        let felderAnders: Bool = FedNetzPrivatAnsicht.felder.contains { (entwurf[$0] ?? false) != n.wert($0) }
        let fbAnders: Bool = fb != nil && fbEntwurf != nil && fbEntwurf != fb?.an
        return felderAnders || fbAnders
    }

    private func oeffnen() {
        guard let n else { return }
        var e: [String: Bool] = [:]
        for f in FedNetzPrivatAnsicht.felder { e[f] = n.wert(f) }
        entwurf = e
        fbEntwurf = fb?.an
        fehler = nil
        bearbeiten = true
    }

    private var popup: some View {
        NavigationStack {
            Form {
                Section {
                    ForEach(FedNetzPrivatAnsicht.felder, id: \.self) { f in popupZeile(f) }
                    if fb != nil, fbEntwurf != nil { fahrtbildZeile }
                } footer: {
                    Text(Fed.t("einstellungen.privHinweis", lang))
                }
                if let fehler {
                    Section { Text(fehler).foregroundStyle(.red) }
                }
            }
            .navigationTitle(Fed.t("einstellungen.privTitel", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(Fed.t("einstellungen.abbrechen", lang)) { bearbeiten = false }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(Fed.t("einstellungen.speichern", lang)) { Task { await speichern() } }
                        .disabled(busy || !geaendert)
                }
            }
        }
    }

    private func popupZeile(_ f: String) -> some View {
        let an: Bool = frei(f) && (entwurf[f] ?? false)
        return Toggle(isOn: Binding(get: { frei(f) && (entwurf[f] ?? false) }, set: { entwurf[f] = $0 })) {
            VStack(alignment: .leading, spacing: 2) {
                Text(Fed.t("consent.netz.\(f).was", lang))
                Text(Fed.t("einstellungen.privNetz", lang) + ": " + zeile(f, an)).font(.caption).foregroundStyle(.secondary)
            }
        }
        .disabled(!frei(f))
    }

    private var fahrtbildZeile: some View {
        Toggle(isOn: Binding(get: { fbEntwurf ?? false }, set: { fbEntwurf = $0 })) {
            VStack(alignment: .leading, spacing: 2) {
                Text(Fed.t("einstellungen.pictureOfTheRide", lang))
                Text(Fed.t("einstellungen.privNetz", lang) + ": " + fbText(fbEntwurf ?? false)).font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private func laden() async {
        do { n = try await Api.fedNetzPrivat() } catch { ladeFehler = Fed.fehlerText(error, lang) }
        do { fb = try await Api.fedFahrtbild() } catch { fb = nil }
    }

    private func speichern() async {
        busy = true
        fehler = nil
        do {
            if let alt = fb, let neu = fbEntwurf, neu != alt.an { fb = try await Api.fedFahrtbildSetzen(neu) }
            n = try await Api.fedNetzPrivatSetzen(ort: entwurf["ort"] ?? false, uhrzeit: entwurf["uhrzeit"] ?? false,
                                                  puls: entwurf["puls"] ?? false)
            bearbeiten = false
        } catch {
            fehler = Fed.fehlerText(error, lang)
        }
        busy = false
    }
}

// MARK: - Reiter Verlauf

/// Was der Fahrer wann in welcher Textfassung zugestimmt oder widerrufen hat (web MeineZustimmungen).
struct FedZustimmungenAnsicht: View {
    let lang: String
    @State private var d: FedEinwilligungen?
    @State private var fehler: String?
    @State private var offen = false

    var body: some View {
        Group {
            if let d { inhalt(d) } else { FedLaden(fehler: fehler) }
        }
        .task { await laden() }
    }

    private func laden() async {
        do { d = try await Api.fedEinwilligungen() } catch { fehler = Fed.fehlerText(error, lang) }
    }

    private func inhalt(_ d: FedEinwilligungen) -> some View {
        DisclosureGroup(isExpanded: $offen) {
            VStack(alignment: .leading, spacing: 8) {
                standListe(d.stand)
                Text(Fed.t("einstellungen.verlauf", lang)).font(.subheadline.weight(.semibold)).padding(.top, 6)
                ForEach(Array(d.verlauf.enumerated()), id: \.offset) { _, x in
                    Text(verlaufZeile(x)).font(.caption).foregroundStyle(.secondary)
                }
                Text(Fed.t("einstellungen.anhaengen", lang)).font(.caption2).foregroundStyle(.secondary).padding(.top, 4)
            }
            .padding(.top, 6)
        } label: {
            Text(Fed.t("einstellungen.meine", lang, ["n": String(d.stand.count)])).font(.subheadline.weight(.semibold))
        }
    }

    @ViewBuilder private func standListe(_ stand: [FedEinwilligung]) -> some View {
        if stand.isEmpty {
            Text(Fed.t("einstellungen.keine", lang)).font(.subheadline)
        } else {
            ForEach(stand, id: \.art) { x in
                Text("• " + standZeile(x)).font(.subheadline)
            }
        }
    }

    private func artText(_ a: String) -> String {
        let teile: [String] = a.components(separatedBy: ":")
        let f: String = teile.first ?? ""
        let r: [String] = Array(teile.dropFirst())
        switch f {
        case "netzweit": return Fed.t("einstellungen.art.netzweit", lang)
        case "details_netzweit": return Fed.t("einstellungen.art.details", lang)
        case "stufe": return Fed.t("einstellungen.art.stufe", lang, ["z": r.joined(separator: ":")])
        case "live": return Fed.t("einstellungen.art.live", lang, ["f": r.count > 1 ? r[1] : "", "z": r.first ?? ""])
        case "event": return Fed.t("einstellungen.art.event", lang, ["e": r.count > 1 ? r[1] : "", "g": r.first ?? ""])
        case "team": return Fed.t("einstellungen.art.team", lang, ["t": r.first ?? ""])
        default: return a
        }
    }

    private func det(_ x: FedEinwilligung) -> String {
        guard let s = x.stufe else { return "" }
        return " · " + Fed.t("einstellungen.stufeKurz", lang) + " " + String(s)
    }

    private func standZeile(_ x: FedEinwilligung) -> String {
        let zeit: String = Fed.zeitText(x.zeit, lang)
        let fassung: String = "(" + Fed.t("einstellungen.fassung", lang) + " " + x.textfassung + ")"
        return artText(x.art) + det(x) + " — " + Fed.t("einstellungen.seit", lang) + " " + zeit + " " + fassung
    }

    private func verlaufZeile(_ x: FedEinwilligung) -> String {
        var zusatz: String = ""
        if x.weg == "bestand" { zusatz = Fed.t("einstellungen.bestand", lang) }
        if x.weg == "umstellung" { zusatz = Fed.t("einstellungen.umstellung", lang) }
        let teile: [String] = [Fed.zeitText(x.zeit, lang), artText(x.art) + det(x), x.wert,
                               Fed.t("einstellungen.fassungKurz", lang) + " " + x.textfassung + zusatz]
        return teile.joined(separator: " · ")
    }
}

// MARK: - Reiter Meine Daten

/// „Wo liegen meine Daten": je verbundenem Server, was von mir dort liegt und wann zuletzt etwas von mir dorthin ging
/// (web FedMeineDaten).
struct FedMeineDatenAnsicht: View {
    let lang: String
    @State private var d: FedMeineDaten?
    @State private var fehler: String?

    var body: some View {
        Group {
            if let d { inhalt(d) } else { FedLaden(fehler: fehler) }
        }
        .task { await laden() }
    }

    private func laden() async {
        do { d = try await Api.fedMeineDaten() } catch { fehler = Fed.fehlerText(error, lang) }
    }

    @ViewBuilder private func inhalt(_ d: FedMeineDaten) -> some View {
        if d.gast {
            Text(Fed.t("meineDaten.gast", lang)).font(.subheadline)
        } else {
            VStack(alignment: .leading, spacing: 10) {
                Text(Fed.t("meineDaten.titel", lang)).font(.headline)
                Text(Fed.t("meineDaten.intro", lang)).font(.subheadline).foregroundStyle(.secondary)
                Text(Fed.t("meineDaten.wahl.\(min(max(d.stufe ?? 0, 0), 2))", lang)).font(.subheadline)
                if d.verbunden.isEmpty { FedHinweis(text: Fed.t("consent.netzweit.ohnePartner", lang)) }
                partnerListe(d.partner)
                if !d.weitere.isEmpty {
                    Text(Fed.t("meineDaten.weitere", lang) + " " + d.weitere.joined(separator: ", "))
                        .font(.subheadline).foregroundStyle(.secondary)
                }
            }
        }
    }

    @ViewBuilder private func partnerListe(_ partner: [FedMeineDatenPartner]) -> some View {
        if partner.isEmpty {
            Text(Fed.t("meineDaten.keinPartner", lang)).font(.subheadline).foregroundStyle(.secondary)
        } else {
            ForEach(partner, id: \.instanz) { p in partnerKarte(p) }
        }
    }

    private func ohneSchema(_ u: String) -> String {
        u.replacingOccurrences(of: "https://", with: "").replacingOccurrences(of: "http://", with: "")
    }

    private func partnerKarte(_ p: FedMeineDatenPartner) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            if let u = fedLinkUrl(p.basis_url) {
                Link(ohneSchema(p.basis_url), destination: u).font(.subheadline.weight(.semibold))
            } else {
                Text(ohneSchema(p.basis_url)).font(.subheadline.weight(.semibold))
            }
            if p.ersatz {
                Text(Fed.t("meineDaten.ersatz", lang)).font(.subheadline).foregroundStyle(.secondary)
            } else {
                partnerDetails(p)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color(.separator), lineWidth: 1))
    }

    private func verbindungText(_ p: FedMeineDatenPartner) -> String {
        let gleich: String = p.gleicher_betreiber ? Fed.t("meineDaten.gleich", lang) + " " : ""
        let key: String = p.stufe2_verbindung ? "meineDaten.verbindung" : "meineDaten.verbindungOhneS2"
        return gleich + Fed.t(key, lang, ["n": String(p.stufe)])
    }

    @ViewBuilder private func partnerDetails(_ p: FedMeineDatenPartner) -> some View {
        Text(verbindungText(p)).font(.caption).foregroundStyle(.secondary)
        datenZeile(Fed.t("meineDaten.profil", lang), p.profil ? Fed.t("meineDaten.ja", lang) : Fed.t("meineDaten.nein", lang))
        datenZeile(Fed.t("meineDaten.sessions", lang), String(p.sessions))
        if p.stufe2_verbindung { datenZeile(Fed.t("meineDaten.details", lang), String(p.details)) }
        datenZeile(Fed.t("meineDaten.zuletzt", lang), p.zuletzt == nil ? Fed.t("meineDaten.nie", lang) : Fed.zeitText(p.zuletzt, lang))
        if p.zuletzt != nil, let q = p.quittiert_bis_aktuell {
            Text(q ? Fed.t("meineDaten.quittiert", lang) : Fed.t("meineDaten.unbestaetigt", lang)).font(.caption).foregroundStyle(.secondary)
        }
        if p.wartet > 0 {
            Text(Fed.t(p.wartet == 1 ? "meineDaten.wartet1" : "meineDaten.wartetN", lang, ["n": String(p.wartet)]))
                .font(.caption.weight(.semibold)).foregroundStyle(.orange)
        }
    }

    private func datenZeile(_ was: String, _ wert: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(was).foregroundStyle(.secondary)
            Spacer(minLength: 8)
            Text(wert).fontWeight(.semibold).multilineTextAlignment(.trailing)
        }
        .font(.subheadline)
    }
}

// MARK: - Reiter Stufen

/// Was je Stufe uebertragen, beim Partner gespeichert oder NICHT weitergegeben wird (web FedStufen). Die Zahl der Punkte
/// je Kasten ergibt sich aus den Schluesseln stufen.k.<nr>.<teil>.<n> im Woerterbuch.
struct FedStufenAnsicht: View {
    let lang: String
    @State private var offen = true
    @State private var schaubildOffen = false

    private static let nummern: [String] = ["immer", "1", "2", "3", "4", "5", "relay"]
    private struct Teil: Hashable {
        let teil: String
        let titel: String
    }
    private static let teile: [Teil] = [Teil(teil: "uebertragen", titel: "stufen.transferred"),
        Teil(teil: "gespeichert", titel: "stufen.storedAtThePartner"), Teil(teil: "nicht", titel: "stufen.notIncluded"),
        Teil(teil: "weiter", titel: "stufen.rulesAndProcess")]

    var body: some View {
        FedKarte {
            Button { offen.toggle() } label: {
                HStack {
                    Text(Fed.t("stufen.whatIsExchangedAtEach", lang)).font(.headline).foregroundStyle(.primary)
                    Spacer()
                    Text(offen ? Fed.t("stufen.hide", lang) : Fed.t("stufen.show", lang)).font(.subheadline).foregroundStyle(.secondary)
                }
            }
            .buttonStyle(.plain)
            if offen { inhalt }
        }
        .sheet(isPresented: $schaubildOffen) { schaubildGross }
    }

    @ViewBuilder private var inhalt: some View {
        Text(Fed.t("stufen.intro", lang)).font(.subheadline).foregroundStyle(.secondary)
        Button { schaubildOffen = true } label: { schaubildVorschau }
            .buttonStyle(.plain)
            .accessibilityLabel(Fed.t("stufen.whatIsExchangedAtEach", lang))
            .accessibilityHint(Fed.t("transparenz.viewLarge", lang))
        Text(Fed.t("stufen.moreDiagramsInSeparateTabs", lang)).font(.subheadline).foregroundStyle(.secondary)
        ForEach(FedStufenAnsicht.nummern, id: \.self) { nr in kasten(nr) }
    }

    /// Oberer Teil des Schaubilds als Vorschau; antippen oeffnet es gross (zoombar).
    private var schaubildVorschau: some View {
        FedSvgAnsicht(svg: FedSchaubild.svg, zoombar: false)
            .frame(height: 260)
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .overlay(alignment: .bottomTrailing) {
                Label(Fed.t("transparenz.viewLarge", lang), systemImage: "arrow.up.left.and.arrow.down.right")
                    .font(.caption.weight(.semibold))
                    .padding(6)
                    .background(.ultraThinMaterial, in: Capsule())
                    .padding(8)
            }
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color(.separator), lineWidth: 1))
    }

    private var schaubildGross: some View {
        NavigationStack {
            FedSvgAnsicht(svg: FedSchaubild.svg, zoombar: true)
                .ignoresSafeArea(edges: .bottom)
                .navigationTitle(Fed.t("stufen.whatIsExchangedAtEach", lang))
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button(Fed.t("transparenz.close", lang)) { schaubildOffen = false }
                    }
                }
        }
    }

    private func k(_ s: String) -> String { Fed.t("stufen.k." + s, lang) }

    /// Punkte eines Teils: stufen.k.<nr>.<teil>.1, .2, … solange es den Schluessel gibt (Quelle de, wie im Web)
    private func punkte(_ nr: String, _ teil: String) -> [String] {
        var aus: [String] = []
        var i = 1
        while LocFed.sprachen["de"]?["stufen.k.\(nr).\(teil).\(i)"] != nil {
            aus.append(k("\(nr).\(teil).\(i)"))
            i += 1
        }
        return aus
    }

    private func marke(_ nr: String) -> String {
        nr == "relay" ? "Relay" : Fed.t("stufen.level", lang, ["nr": nr])
    }

    private func kasten(_ nr: String) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                if nr != "immer" {
                    Text(marke(nr)).font(.caption.weight(.bold)).foregroundStyle(.black)
                        .padding(.horizontal, 8).padding(.vertical, 2)
                        .background(Color.accentColor, in: RoundedRectangle(cornerRadius: 6))
                }
                Text(k("\(nr).titel")).font(.subheadline.weight(.bold))
            }
            Text(k("\(nr).wer")).font(.subheadline).foregroundStyle(.secondary)
            ForEach(FedStufenAnsicht.teile, id: \.teil) { t in liste(Fed.t(t.titel, lang), punkte(nr, t.teil)) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color(.separator), lineWidth: 1))
    }

    @ViewBuilder private func liste(_ titel: String, _ p: [String]) -> some View {
        if !p.isEmpty {
            VStack(alignment: .leading, spacing: 3) {
                Text(titel.uppercased()).font(.caption2.weight(.semibold)).foregroundStyle(.secondary)
                ForEach(Array(p.enumerated()), id: \.offset) { _, t in
                    HStack(alignment: .top, spacing: 6) {
                        Text("•")
                        Text(t).fixedSize(horizontal: false, vertical: true)
                    }
                    .font(.caption)
                }
            }
        }
    }
}

/// Festes, eigenes SVG (kein Nutzerinhalt) auf weissem Grund. `zoombar`: ganze Breite, mit zwei Fingern vergroessern;
/// sonst Vorschau ohne Bedienung.
struct FedSvgAnsicht: UIViewRepresentable {
    let svg: String
    let zoombar: Bool

    func makeUIView(context: Context) -> WKWebView {
        let w = WKWebView(frame: .zero)
        w.isOpaque = false
        w.backgroundColor = .white
        w.scrollView.backgroundColor = .white
        w.isUserInteractionEnabled = zoombar
        w.scrollView.isScrollEnabled = zoombar
        let breite: String = zoombar ? "1400" : "device-width"
        let html: String = "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width="
            + breite + ", user-scalable=yes, maximum-scale=6\"><style>html,body{margin:0;background:#fff}"
            + "svg{display:block;width:100%;height:auto}</style></head><body>" + svg + "</body></html>"
        w.loadHTMLString(html, baseURL: nil)
        return w
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
