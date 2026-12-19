import SwiftUI

// Federation — die EINE Zustimmung (web NetzweitWahl.tsx, transparenz.tsx FreigabeBilder/NetzweitText,
// FedNetzweitBeenden.tsx, FedGlobalAbfrage.tsx, FedPerformanceTor.tsx). Genau drei Wahlen: nicht teilnehmen / Stufe 1 /
// Stufe 2, dazu Ort, Startzeit, Puls und Bild der Fahrt (Memory federation-drei-wahlen). Dieselbe Ansicht an allen
// Stellen: Dialog beim Login (nur mit `abfrage`), Performance-Tor, Einstellungen › Federation › Zustimmung.
// Nach der ersten Entscheidung nur noch Stand + Weg in die Einstellungen (NetzweitKurz); aendern im Popup, beenden wie
// eine Loeschung mit den Folgen (Memories consent-smooth-ein-klick, netzweit-widerruf-offen).

/// Rueckfrage vor einer sofort wirksamen Aenderung (web window.confirm).
struct FedFrage: Identifiable {
    let id = UUID()
    let text: String
    let aktion: @MainActor () async -> Void
}

extension View {
    /// Alert zu einer `FedFrage` — „Titel?\n\nText" wie im Web, Abbrechen / OK.
    func fedFrageAlert(_ frage: Binding<FedFrage?>, lang: String) -> some View {
        let titel: String = frage.wrappedValue.map { Fed.frageTeile($0.text).titel } ?? ""
        let offen = Binding<Bool>(get: { frage.wrappedValue != nil }, set: { if !$0 { frage.wrappedValue = nil } })
        return alert(titel, isPresented: offen, presenting: frage.wrappedValue) { f in
            Button(Loc.t("common.cancel", lang), role: .cancel) {}
            Button("OK") { Task { @MainActor in await f.aktion() } }
        } message: { f in
            Text(Fed.frageTeile(f.text).text)
        }
    }
}

/// Entwurf (Login-Dialog, Bearbeiten-Popup): Haken und Auswahl wirken erst beim Speichern (web NetzEntwurf).
struct FedNetzEntwurf {
    var ja: Binding<Bool>
    var umfang: Binding<Int>
    var felder: Binding<FedFelder>?
}

// MARK: - NetzweitWahl

struct FedNetzweitWahl: View {
    let stand: FedNetzStand
    let lang: String
    var entwurf: FedNetzEntwurf? = nil
    var imKonto: Bool = false
    var fehlerVonAussen: String? = nil
    /// Weg „Einstellungen › Federation › Zustimmung" als Link (nicht, wenn man schon dort ist)
    var mitLink: Bool = true
    /// Stufe 1/2 und die Felder auch ohne Haken waehlbar (FedNetzweitErstwahl, 07.12.2026)
    var frei: Bool = false
    var onGeaendert: () async -> Void = {}

    @State private var fehler: String?
    @State private var felderLokal: FedFelder = .vorgabe
    @State private var empfaenger: String?
    @State private var frage: FedFrage?

    private var dabei: Bool { entwurf?.ja.wrappedValue ?? stand.dabei }
    /// Felder nur beim Zustimmen (noch nicht dabei); danach stehen sie unter „Privatsphaere im Netz"
    private var felderZeigen: Bool {
        if let e = entwurf { return stand.fed_global != true && e.felder != nil }
        return stand.fed_global != true
    }
    private var umfang: Int { entwurf?.umfang.wrappedValue ?? stand.umfang }
    private var felderBinding: Binding<FedFelder> { entwurf?.felder ?? $felderLokal }

    private var hakenBinding: Binding<Bool> {
        Binding(get: { dabei }, set: { neu in jaSetzen(neu) })
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Toggle(isOn: hakenBinding) {
                Text(Fed.t("consent.netzweit.haken", lang)).font(.headline)
            }
            .disabled(entwurf == nil && stand.dabei)
            erklaerung
            if stand.ohnePartner { FedHinweis(text: Fed.t("consent.netzweit.ohnePartner", lang)) }
            FedFreigabeBilder(lang: lang, wahl: umfang, gesperrt: !frei && !dabei, instanz: empfaenger,
                              onWahl: { umfangSetzen($0) }, zwischen: zwischen)
            if Fed.uebersetzungHinweisNoetig(lang) {
                Text(Fed.t("consent.uebersetzungHinweis", lang)).font(.caption).foregroundStyle(.secondary)
            }
            if let f = fehlerVonAussen ?? fehler {
                Text(f).font(.subheadline.weight(.semibold)).foregroundStyle(.red)
            }
        }
        .task { await empfaengerLaden() }
        .fedFrageAlert($frage, lang: lang)
    }

    @ViewBuilder private var erklaerung: some View {
        Text(dabei ? Fed.t("netzweit.sichtbar", lang) : Fed.t("consent.netzweit.ohne", lang))
            .font(.subheadline).foregroundStyle(.secondary)
        if entwurf == nil && !imKonto && stand.dabei {
            FedZustimmungLink(lang: lang, vorText: Fed.t("netzweit.toEndItSee", lang), mitLink: mitLink)
        }
    }

    private var zwischen: AnyView? {
        guard felderZeigen else { return nil }
        return AnyView(FedFelderWahl(lang: lang, felder: felderBinding, gesperrt: !frei && !dabei))
    }

    private func empfaengerLaden() async {
        do { empfaenger = try await Api.fedEmpfaenger().instanz } catch { /* Rueckfall „dieser Server" wie im Web */ }
    }

    private func jaSetzen(_ an: Bool) {
        if let e = entwurf { e.ja.wrappedValue = an; return }
        // Einschalten nimmt die Vorgabe Stufe 2 gleich mit (Details), Umstellen auf Stufe 1 danach jederzeit
        let text: String = an ? Fed.t("netzweit.rein", lang) + "\n\n" + Fed.t("netzweit.reinDetails", lang) : Fed.t("netzweit.raus", lang)
        let felder: FedFelder = felderLokal
        let details: Bool = stand.details_netzweit == true
        frage = FedFrage(text: text) {
            fehler = nil
            do {
                try await Api.fedGlobalSetzen(an)
                if an && !details { try await Api.fedDetailsNetzweit(true) }
                if an { try await Api.fedFelderSpeichern(felder) }
            } catch {
                fehler = Fed.fehlerText(error, lang)
            }
            await onGeaendert()
        }
    }

    private func umfangSetzen(_ n: Int) {
        if let e = entwurf { e.umfang.wrappedValue = n; return }
        let an: Bool = n == 2
        if an == (stand.details_netzweit == true) { return }
        frage = FedFrage(text: an ? Fed.t("netzweit.detailsRein", lang) : Fed.t("netzweit.detailsRaus", lang)) {
            fehler = nil
            do {
                try await Api.fedDetailsNetzweit(an)
                await onGeaendert()
            } catch {
                fehler = Fed.fehlerText(error, lang)
            }
        }
    }
}

/// „Ändern unter / Beenden geht unter" + Einstellungen › Federation › Zustimmung (web Link auf ?ftab=zustimmung).
struct FedZustimmungLink: View {
    let lang: String
    let vorText: String
    var mitLink: Bool = true

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(vorText).font(.subheadline).foregroundStyle(.secondary)
            if mitLink {
                NavigationLink {
                    FedEinstellungenView(lang: lang, start: "zustimmung", eingebettet: false)
                } label: {
                    Text(Fed.t("netzweit.settingsFederationConsent", lang)).font(.subheadline.weight(.semibold))
                }
            } else {
                Text(Fed.t("netzweit.settingsFederationConsent", lang)).font(.subheadline.weight(.semibold))
            }
        }
    }
}

// MARK: - Felder Ort / Startzeit / Puls / Bild der Fahrt

struct FedFelderWahl: View {
    let lang: String
    @Binding var felder: FedFelder
    let gesperrt: Bool

    @State private var knoten: FedKnotenFelder = .alle
    @State private var fahrtbildVorgabe: Bool = true

    private static let reihe: [String] = ["ort", "uhrzeit", "puls"]

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(Fed.t("consent.netz.titel", lang)).font(.subheadline).foregroundStyle(.secondary)
            ForEach(FedFelderWahl.reihe, id: \.self) { feld in feldZeile(feld) }
            Toggle(isOn: fahrtbildBinding) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(Fed.t("netzweit.pictureOfTheRide", lang)).font(.subheadline)
                    Text(Fed.t("netzweit.onlyTheShapeOfYour", lang)).font(.caption).foregroundStyle(.secondary)
                }
            }
            .disabled(gesperrt)
        }
        .opacity(gesperrt ? 0.5 : 1)
        .task { await laden() }
    }

    private func feldZeile(_ feld: String) -> some View {
        let frei: Bool = knoten.frei(feld)
        return Toggle(isOn: feldBinding(feld, frei: frei)) {
            VStack(alignment: .leading, spacing: 2) {
                Text(Fed.t("consent.netz.\(feld).was", lang)).font(.subheadline)
                if !frei {
                    Text("(" + Fed.t("netzweit.knotenSperrtKurz", lang) + ")").font(.caption).foregroundStyle(.secondary)
                }
            }
        }
        .disabled(gesperrt || !frei)
    }

    private func feldBinding(_ feld: String, frei: Bool) -> Binding<Bool> {
        Binding(get: { frei && felder.wert(feld) }, set: { felder.setze(feld, $0) })
    }

    private var fahrtbildBinding: Binding<Bool> {
        Binding(get: { felder.fahrtbild ?? fahrtbildVorgabe }, set: { felder.fahrtbild = $0 })
    }

    private func laden() async {
        // Wie im Web: ohne Antwort gelten die Vorgaben (alles frei, Bild der Fahrt an)
        do { knoten = try await Api.fedKnotenFelder() } catch { }
        do { fahrtbildVorgabe = try await Api.fedFahrtbild().vorgabe != false } catch { }
    }
}

// MARK: - Bilder Stufe 1/2 mit Auswahl

/// Auswahl Stufe 1 / Stufe 2, darunter aufklappbar die Beispielbilder, „Was es dir bringt" und die genauen Angaben
/// (web FreigabeBilder). `gesperrt`: ohne Haken ansehbar, aber nicht waehlbar.
struct FedFreigabeBilder: View {
    let lang: String
    let wahl: Int
    let gesperrt: Bool
    let instanz: String?
    let onWahl: (Int) -> Void
    let zwischen: AnyView?

    @State private var offen = false

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            stufe(1)
            stufe(2)
            if let zwischen { zwischen }
            Button { offen.toggle() } label: {
                Text(offen ? Fed.t("transparenz.showLess", lang) : Fed.t("transparenz.showExamplesAndDetails", lang))
                    .font(.subheadline.weight(.semibold))
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
        }
    }

    private func stufe(_ n: Int) -> some View {
        let aktiv: Bool = !gesperrt && wahl == n
        return VStack(alignment: .leading, spacing: 8) {
            Button { onWahl(n) } label: {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: aktiv ? "largecircle.fill.circle" : "circle")
                        .foregroundStyle(aktiv ? Color.accentColor : Color.secondary)
                    Text(Fed.t("consent.wahl\(n)", lang)).font(.subheadline.weight(.semibold))
                        .multilineTextAlignment(.leading)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .padding(10)
                .background(aktiv ? Color.accentColor.opacity(0.15) : Color(.tertiarySystemFill), in: RoundedRectangle(cornerRadius: 10))
            }
            .buttonStyle(.plain)
            .disabled(gesperrt)
            .opacity(gesperrt ? 0.6 : 1)
            if offen { FedStufeBilder(lang: lang, n: n, instanz: instanz) }
        }
        .padding(6)
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(aktiv ? Color.accentColor : Color(.separator), lineWidth: 2))
    }
}

/// Beispielbild, „Was es dir bringt" und die genauen Angaben einer Stufe.
struct FedStufeBilder: View {
    let lang: String
    let n: Int
    let instanz: String?

    private var freigabePfad: String { "/federation/freigabe-stufe\(n).webp?v=" + FedSchaubild.bildStand }
    private var nutzenPfad: String { "/federation/nutzen-s\(n).webp?v=" + FedSchaubild.bildStand }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(Fed.t("transparenz.bild\(n).titel", lang)).font(.subheadline.weight(.semibold))
            FedGrossBild(pfad: freigabePfad, alt: Fed.t("transparenz.bild\(n).titel", lang), lang: lang)
            Text(Fed.t("transparenz.bild\(n).unter", lang)).font(.caption).foregroundStyle(.secondary)
            Divider()
            Text(Fed.t("transparenz.nutzen\(n).titel", lang)).font(.subheadline.weight(.semibold))
            FedGrossBild(pfad: nutzenPfad, alt: Fed.t("transparenz.nutzen\(n).titel", lang), lang: lang)
            Text(Fed.t("transparenz.nutzen\(n).unter", lang)).font(.caption).foregroundStyle(.secondary)
            Divider()
            genau
        }
    }

    @ViewBuilder private var genau: some View {
        if n == 1 {
            FedNetzweitText(lang: lang, instanz: instanz)
        } else {
            Text(Fed.t("consent.detailsNetzweit", lang)).font(.subheadline).foregroundStyle(.secondary)
        }
    }
}

/// Was „netzweit in den Bestenlisten stehen" bedeutet (web NetzweitText, consent.netzweit.genau1–5).
struct FedNetzweitText: View {
    let lang: String
    let instanz: String?

    private var vars: [String: String] {
        ["instanz": instanz ?? Fed.t("transparenz.dieserServer", lang),
         "instanzDativ": instanz ?? Fed.t("transparenz.diesemServer", lang)]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(1...5, id: \.self) { i in
                Fed.fett(Fed.t("consent.netzweit.genau\(i)", lang, vars))
                    .font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

/// Vorschaubild, das gross aufgeht (web GrossBild: Popup statt neuem Tab).
struct FedGrossBild: View {
    let pfad: String
    let alt: String
    let lang: String
    @State private var offen = false

    var body: some View {
        Button { offen = true } label: { bild }
            .buttonStyle(.plain)
            .accessibilityLabel(alt)
            .accessibilityHint(Fed.t("transparenz.viewLarge", lang))
            .sheet(isPresented: $offen) { gross }
    }

    private var bild: some View {
        AsyncImage(url: Api.mediaURL(pfad)) { phase in
            if let img = phase.image {
                img.resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 8))
            } else if phase.error != nil {
                Image(systemName: "photo").foregroundStyle(.secondary).frame(maxWidth: .infinity, minHeight: 80)
            } else {
                ProgressView().frame(maxWidth: .infinity, minHeight: 80)
            }
        }
    }

    private var gross: some View {
        NavigationStack {
            ScrollView { bild.padding() }
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button(Fed.t("transparenz.close", lang)) { offen = false }
                    }
                }
        }
    }
}

// MARK: - Dialog beim Login

/// Einmal beim Login, solange `fed_global` nil ist — nur wenn der Server `abfrage: true` meldet und nicht fuer Gaeste
/// (web FedGlobalAbfrage + NetzweitDialog). Auswahl ist ein Entwurf, gespeichert wird beim Schliessen. Wer ohne Haken
/// schliesst, hat entschieden (fed_global = false) — dann kommt der Dialog nicht wieder.
struct FedNetzweitDialog: View {
    let lang: String
    let onFertig: (Bool) -> Void

    @State private var stand: FedNetzStand?
    @State private var ladeFehler: String?
    @State private var ja: Bool?
    @State private var umfang: Int?
    @State private var felder: FedFelder = .vorgabe
    @State private var busy = false
    @State private var fehler: String?

    var body: some View {
        NavigationStack {
            ScrollView {
                inhalt.padding()
            }
            .navigationTitle(Fed.t("consent.netzweit.titel", lang))
            .navigationBarTitleDisplayMode(.inline)
        }
        .interactiveDismissDisabled()
        .task { await laden() }
    }

    @ViewBuilder private var inhalt: some View {
        if let s = stand {
            wahl(s)
        } else {
            VStack(spacing: 12) {
                FedLaden(fehler: ladeFehler)
                if ladeFehler != nil {
                    Button(Fed.t("netzweit.spaeter", lang)) { onFertig(false) }.buttonStyle(.bordered)
                }
            }
        }
    }

    private func wahl(_ s: FedNetzStand) -> some View {
        let jaE: Bool = ja ?? s.dabei
        let e = FedNetzEntwurf(ja: Binding(get: { ja ?? s.dabei }, set: { ja = $0 }),
                               umfang: Binding(get: { umfang ?? s.umfang }, set: { umfang = $0 }),
                               felder: $felder)
        return VStack(alignment: .leading, spacing: 12) {
            Text(Fed.t("consent.netzweit.text", lang)).font(.subheadline)
            FedNetzweitWahl(stand: s, lang: lang, entwurf: e, fehlerVonAussen: fehler, mitLink: false)
            Text(Fed.t("netzweit.jederzeit", lang)).font(.caption).foregroundStyle(.secondary)
            fertigKnopf(jaE)
        }
    }

    @ViewBuilder private func fertigKnopf(_ jaE: Bool) -> some View {
        // Grau „Jetzt nicht, vielleicht später"; erst mit Haken farbig „Zustimmen" (web, Jan 01.12.2026)
        if jaE {
            Button { Task { await fertig() } } label: {
                Text(Fed.t("netzweit.zustimmen", lang)).font(.headline).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .disabled(busy)
        } else {
            Button { Task { await fertig() } } label: {
                Text(Fed.t("netzweit.spaeter", lang)).frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .disabled(busy)
        }
    }

    private func laden() async {
        do { stand = try await Api.fedGlobal() } catch { ladeFehler = Fed.fehlerText(error, lang) }
    }

    private func fertig() async {
        guard let s = stand else { return }
        busy = true
        fehler = nil
        defer { busy = false }
        let jaE: Bool = ja ?? s.dabei
        let umfangE: Int = umfang ?? s.umfang
        do {
            // erst jetzt speichern, und nur, was sich gegenueber dem Server-Stand aendert
            let neuDabei: Bool = jaE && !s.dabei
            if jaE != s.dabei { try await Api.fedGlobalSetzen(jaE) }
            if neuDabei { try await Api.fedFelderSpeichern(felder) }
            if jaE && (umfangE == 2) != (s.details_netzweit == true) { try await Api.fedDetailsNetzweit(umfangE == 2) }
            // ohne Haken geschlossen: entschieden (fed_global = false), der Dialog kommt nicht wieder
            if !jaE && s.fed_global == nil {
                do { try await Api.fedGlobalSetzen(false) } catch { }
            }
            onFertig(jaE)
        } catch {
            fehler = Fed.fehlerText(error, lang, speichern: true)
            await laden()
        }
    }
}

// MARK: - Vor der ersten Entscheidung

/// Volle Wahl vor der ersten Entscheidung (Einstellungen › Federation › Zustimmung, Performance-Tor; web NetzweitErstwahl) —
/// Jan 07.12.2026: erst waehlen (Haken, Stufe 1/2, Felder), dann EINMAL „Zustimmen"; vorher speicherte schon der Haken.
/// Entwurf in eigener Ansicht mit eigenem @State (keine Bindings ueber Sheet-/View-Grenzen), gespeichert erst mit dem Knopf.
struct FedNetzweitErstwahl: View {
    let stand: FedNetzStand
    let lang: String
    var onGeaendert: () async -> Void = {}

    @State private var ja: Bool = false
    @State private var umfang: Int = 2
    @State private var felder: FedFelder = .vorgabe
    @State private var busy = false
    @State private var fehler: String?

    var body: some View {
        let e = FedNetzEntwurf(ja: $ja, umfang: $umfang, felder: $felder)
        return VStack(alignment: .leading, spacing: 12) {
            FedNetzweitWahl(stand: stand, lang: lang, entwurf: e, fehlerVonAussen: fehler, mitLink: false, frei: true)
            Button { Task { await zustimmen() } } label: {
                Text(Fed.t("netzweit.zustimmen", lang)).font(.headline).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .disabled(busy || !ja)
        }
    }

    private func zustimmen() async {
        busy = true
        fehler = nil
        let details: Bool = umfang == 2
        do {
            try await Api.fedGlobalSetzen(true)
            try await Api.fedFelderSpeichern(felder)
            if details != (stand.details_netzweit == true) { try await Api.fedDetailsNetzweit(details) }
        } catch {
            fehler = Fed.fehlerText(error, lang, speichern: true)
        }
        busy = false
        await onGeaendert()
    }
}

// MARK: - Nach der ersten Entscheidung

/// Nur noch eine Zeile mit dem Stand und dem Weg zu Einstellungen › Federation › Zustimmung (web NetzweitKurz).
struct FedNetzweitKurz: View {
    let stand: FedNetzStand
    let lang: String

    private var standText: String {
        if stand.dabei {
            return stand.details_netzweit == true ? Fed.t("netzweit.kurzStufe2", lang) : Fed.t("netzweit.kurzStufe1", lang)
        }
        return Fed.t("netzweit.youDontTakePartIn", lang)
    }

    var body: some View {
        FedZustimmungLink(lang: lang, vorText: standText + " " + Fed.t("netzweit.changeItUnder", lang))
    }
}

/// Stand als Anzeige, Aendern im Popup (erst „Speichern & anwenden" schickt ab), darunter „Netzweite Teilnahme beenden"
/// mit den Folgen (web NetzweitKonto + NetzweitBeenden).
struct FedNetzweitKonto: View {
    let stand: FedNetzStand
    let lang: String
    let onGeaendert: () async -> Void

    @State private var offen = false

    private var dabei: Bool { stand.dabei }
    private var standText: String {
        if dabei {
            return stand.details_netzweit == true ? Fed.t("netzweit.kurzStufe2", lang) : Fed.t("netzweit.kurzStufe1", lang)
        }
        return Fed.t("netzweitBeenden.youDontTakePartIn", lang)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(standText).font(.subheadline)
            Button(Fed.t("netzweitBeenden.edit", lang)) { offen = true }
                .buttonStyle(.bordered)
            // solange kein Server eines anderen Betreibers verbunden ist, wirkt das Ja noch nicht
            if dabei && stand.ohnePartner { FedHinweis(text: Fed.t("consent.netzweit.ohnePartner", lang)) }
            FedNetzweitBeenden(stand: stand, lang: lang, onGeaendert: onGeaendert)
        }
        // Eigene Ansicht mit eigenem Zustand (07.12.2026): mit Bindings auf den Zustand dieser Ansicht zeichnete SwiftUI
        // die Stufen-Auswahl im Sheet nicht neu — Stufe 1/2 standen ausgegraut und ohne Auswahl, obwohl Stufe 2 galt.
        .sheet(isPresented: $offen) {
            FedBearbeitenSheet(stand: stand, lang: lang, onFertig: { offen = false }, onGeaendert: onGeaendert)
        }
    }
}

/// Bearbeiten-Popup (web NetzweitBearbeiten): Entwurf mit eigenem Zustand, wirkt erst mit „Speichern & anwenden".
struct FedBearbeitenSheet: View {
    let stand: FedNetzStand
    let lang: String
    let onFertig: () -> Void
    let onGeaendert: () async -> Void

    @State private var ja: Bool
    @State private var umfang: Int
    @State private var felder: FedFelder = .vorgabe
    @State private var busy = false
    @State private var fehler: String?

    init(stand: FedNetzStand, lang: String, onFertig: @escaping () -> Void, onGeaendert: @escaping () async -> Void) {
        self.stand = stand
        self.lang = lang
        self.onFertig = onFertig
        self.onGeaendert = onGeaendert
        _ja = State(initialValue: stand.dabei)
        _umfang = State(initialValue: stand.umfang)
    }

    private var dabei: Bool { stand.dabei }
    private var geaendert: Bool { ja != dabei || (ja && umfang != stand.umfang) }

    var body: some View {
        // Ja einmal gesetzt laesst sich hier nicht abwaehlen — Beenden ist der eigene Weg mit den Folgen
        let jaBinding: Binding<Bool> = Binding(get: { ja }, set: { v in ja = dabei ? true : v })
        let e = FedNetzEntwurf(ja: jaBinding, umfang: $umfang, felder: $felder)
        return NavigationStack {
            ScrollView {
                FedNetzweitWahl(stand: stand, lang: lang, entwurf: e, imKonto: true, fehlerVonAussen: fehler, mitLink: false)
                    .padding()
            }
            .navigationTitle(Fed.t("consent.netzweit.titel", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(Fed.t("netzweitBeenden.cancel", lang)) { onFertig() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(Fed.t("netzweitBeenden.saveApply", lang)) { Task { await speichern() } }
                        .disabled(busy || !geaendert)
                }
            }
        }
    }

    private func speichern() async {
        busy = true
        fehler = nil
        do {
            if ja && !dabei {
                try await Api.fedGlobalSetzen(true)
                try await Api.fedFelderSpeichern(felder)
            }
            if ja && (umfang == 2) != (stand.details_netzweit == true) { try await Api.fedDetailsNetzweit(umfang == 2) }
            busy = false
            onFertig()
        } catch {
            fehler = Fed.fehlerText(error, lang, speichern: true)
            busy = false
        }
        await onGeaendert()
    }
}

/// „Netzweite Teilnahme beenden" — wie eine Loeschung, nicht prominent, mit allen Folgen (web NetzweitBeenden).
struct FedNetzweitBeenden: View {
    let stand: FedNetzStand
    let lang: String
    let onGeaendert: () async -> Void

    @State private var offen = false
    @State private var busy = false
    @State private var fertig: String?

    private static let folgen: [String] = ["folge1", "folge2", "folge3", "folge4", "folge5"]

    var body: some View {
        if let fertig {
            Text(fertig).font(.subheadline).foregroundStyle(.secondary)
        } else if stand.dabei {
            VStack(alignment: .leading, spacing: 8) {
                Divider()
                Text(Fed.t("netzweitBeenden.endNetworkWideParticipation", lang)).font(.subheadline.weight(.semibold))
                if offen { folgenListe } else {
                    Button(Fed.t("netzweitBeenden.whatHappensThen", lang)) { offen = true }
                        .font(.subheadline)
                }
            }
        }
    }

    private var folgenListe: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(FedNetzweitBeenden.folgen, id: \.self) { k in
                HStack(alignment: .top, spacing: 6) {
                    Text("•")
                    Text(Fed.t("netzweitBeenden.\(k)", lang)).fixedSize(horizontal: false, vertical: true)
                }
                .font(.subheadline).foregroundStyle(.secondary)
            }
            Button(role: .destructive) { Task { await beenden() } } label: {
                Text(Fed.t("netzweitBeenden.endNetworkWideParticipation", lang)).frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
            .disabled(busy)
            Button(Fed.t("netzweitBeenden.cancel", lang)) { offen = false }
                .font(.subheadline)
        }
    }

    private func beenden() async {
        busy = true
        do {
            let r: FedGlobalAntwort = try await Api.fedGlobalSetzen(false)
            fertig = Fed.t("netzweitBeenden.endedLeftEventSAnd", lang,
                           ["wert": String(r.abgemeldet_events ?? 0), "wert2": String(r.ausgetreten_teams ?? 0)])
            offen = false
            await onGeaendert()
        } catch {
            fertig = Fed.fehlerText(error, lang)
        }
        busy = false
    }
}

// MARK: - Performance-Tor

/// Performance-Board nur mit „Ja … weltweite Ranglisten" (web FedPerformanceTor): ohne Ja statt des Boards die
/// Beitrittsanfrage — beim ersten Mal die volle Wahl, danach nur Stand + Weg. Ohne Federation (404) oder fuer Gaeste
/// anderer Knoten bleibt das Board wie es ist. Haengt NICHT an `abfrage` (der steuert nur den Login-Dialog).
struct FedPerformanceTor<Inhalt: View>: View {
    let lang: String
    @ViewBuilder let inhalt: () -> Inhalt
    @ObservedObject private var fed = FedZustand.shared

    var body: some View {
        Group {
            if fed.aktiv == true, let s = fed.stand, !(s.istGast || s.dabei || s.performance_tor == false) {
                tor(s)
            } else {
                inhalt()
            }
        }
        .task { await fed.laden() }
    }

    private func tor(_ s: FedNetzStand) -> some View {
        FedKarte {
            Text(Fed.t("perfTor.performanceAcrossTheNetwork", lang)).font(.headline)
            Text(Fed.t("perfTor.thePerformanceBoardComparesYour", lang)).font(.subheadline).foregroundStyle(.secondary)
            Text(Fed.t("perfTor.whyOnlyWithConsentDaily", lang)).font(.subheadline).foregroundStyle(.secondary)
            if s.fed_global == nil {
                FedNetzweitErstwahl(stand: s, lang: lang, onGeaendert: { await fed.laden() })
            } else {
                FedNetzweitKurz(stand: s, lang: lang)
            }
        }
    }
}
