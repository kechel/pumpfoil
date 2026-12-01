import SwiftUI

// Reiter „Wing, Kite & mehr" der Ausruestung (App-Port 01.12.2026, wie web/src/components/AusruestungListe.tsx): die eigene
// Liste pflegen. Feste Typen vom Server (GET /api/ausruestung, server/app/api/ausruestung.py), Name frei, Groesse in m² nur
// bei Typen mit Einheit. Kein Katalog, keine Vorschlaege (wie die Boards).
// iOS-Bedienung statt der Web-Zeile mit zwei Knoepfen: Zeile antippen = Bearbeiten (Popup mit Loeschen), Wischen = Loeschen;
// je Zeile genau ein tippbares Element (s. [[swiftui-listenzeile-mehrere-knoepfe]]). Auch aus dem Setup-Popup einer Session
// erreichbar („Liste bearbeiten …"), dann meldet `geaendert` jede neue Liste zurueck.

/// Bearbeitbarer Stand eines Eintrags (neu: `eintragId == nil`).
struct AusruestungForm: Identifiable {
    var eintragId: Int?
    var typ: String = "wing"
    var name: String = ""
    var groesse: String = ""
    let id = UUID()

    static func aus(_ a: AusruestungEintrag) -> AusruestungForm {
        AusruestungForm(eintragId: a.id, typ: a.typ, name: a.name, groesse: a.groesse.map { fmtNum($0) } ?? "")
    }

    var nameSauber: String { name.trimmingCharacters(in: .whitespaces) }
    var groesseZahl: Double? {
        let s: String = groesse.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
        return s.isEmpty ? nil : Double(s)
    }
}

/// Typen mit eigenem Reiter unter Ausruestung (web EIGENER_REITER, 02a3fb243): im Reiter „Wing, Kite & mehr" weder waehlbar
/// noch gelistet. In der Session-Auswahl und beim Standard je Sportart bleiben sie dabei.
let AUSRUESTUNG_EIGENER_REITER: [String] = ["rumpf"]

/// Typen mit Einheit; ohne Server-Antwort die Reihenfolge aus dem Web (Wing/Kite/Parawing/Segel in m²).
func ausruestungTypenOderRueckfall(_ t: [AusruestungTyp]) -> [AusruestungTyp] {
    if !t.isEmpty { return t }
    let mitM2: Set<String> = ["wing", "kite", "parawing", "segel"]
    return AUSRUESTUNG_TYP_REIHE.map { AusruestungTyp(id: $0, einheit: mitM2.contains($0) ? "m2" : nil) }
}

/// Typ-Auswahl, Name, Groesse (nur mit Einheit) — gemeinsam fuer „neu" und das Bearbeiten-Popup.
struct AusruestungFelder: View {
    @Binding var form: AusruestungForm
    let typen: [AusruestungTyp]
    let lang: String
    /// Eigener Reiter (z. B. Rumpf & Heck): Typ fest, keine Auswahl.
    var typFest: Bool = false

    private var mitGroesse: Bool { typen.first { $0.id == form.typ }?.einheit != nil }

    var body: some View {
        if !typFest {
            Picker(Loc.t("ausr.typ", lang), selection: $form.typ) {
                ForEach(typen, id: \.id) { t in Text(Loc.t("ausr.typ." + t.id, lang)).tag(t.id) }
            }
        }
        TextField(Loc.t("ausr.namePlaceholder", lang), text: $form.name)
        if mitGroesse {
            TextField(Loc.t("ausr.groessePlaceholder", lang), text: $form.groesse)
                .keyboardType(.decimalPad)
        }
    }
}

struct AusruestungListeView: View {
    @AppStorage("appLang") private var lang = "de"
    /// In der Ausruestung als Reiter (Titel bleibt „Ausruestung"); aus der Session heraus eigener Titel.
    var eingebettet: Bool = true
    /// Nur dieser Typ (eigener Reiter, web `nur`, z. B. "rumpf"); nil = alle ausser AUSRUESTUNG_EIGENER_REITER.
    var nur: String? = nil
    /// Nach jeder Aenderung die ganze Liste (alle Typen, auch die hier nicht gezeigten).
    var geaendert: ([AusruestungEintrag]) -> Void = { _ in }

    @State private var typenRoh: [AusruestungTyp] = []
    @State private var liste: [AusruestungEintrag] = []
    @State private var laedt = true
    @State private var ladeFehler: String?
    @State private var fehler: String?
    @State private var neu = AusruestungForm()
    @State private var bearbeiten: AusruestungForm?
    @State private var loeschenFrage: AusruestungEintrag?

    private func passt(_ typ: String) -> Bool {
        if let n = nur { return typ == n }
        return !AUSRUESTUNG_EIGENER_REITER.contains(typ)
    }
    /// Alle Typen (fuer Einheit und Reihenfolge) bzw. nur die dieses Reiters (Auswahl und Liste).
    private var alleTypen: [AusruestungTyp] { ausruestungTypenOderRueckfall(typenRoh) }
    private var typen: [AusruestungTyp] { alleTypen.filter { passt($0.id) } }
    private var reihe: [String] { alleTypen.map { $0.id } }
    private var gezeigt: [AusruestungEintrag] { liste.filter { passt($0.typ) } }
    private var ueberschrift: String { nur.map { Loc.t("ausr.typ." + $0, lang) } ?? Loc.t("ausr.titel", lang) }
    private var beschreibung: String { nur.map { Loc.t("ausr.desc." + $0, lang) } ?? Loc.t("ausr.desc", lang) }
    private var titel: String { Loc.t(eingebettet ? "gear.title" : "ausr.titel", lang) }

    var body: some View {
        Form {
            Section {
                Text(beschreibung).font(.callout).foregroundStyle(.secondary)
            }
            listenAbschnitt
            if !laedt && ladeFehler == nil { neuAbschnitt }
        }
        .navigationTitle(titel)
        .task { await laden() }
        .refreshable { await laden() }
        .sheet(item: $bearbeiten) { f in
            AusruestungBearbeitenSheet(form: f, typen: typen, lang: lang, typFest: nur != nil,
                                       speichern: { g in await aendern(g) },
                                       loeschen: { id in await loeschen(id) })
        }
        .alert(Loc.t("ausr.delConfirm", lang), isPresented: loeschenAktiv) { loeschenKnoepfe }
    }

    // Drei Zustaende (laedt / Fehler / Liste), s. [[swiftui-leere-group-laedt-nicht]].
    @ViewBuilder private var listenAbschnitt: some View {
        Section(ueberschrift) {
            if laedt {
                HStack { Spacer(); ProgressView(); Spacer() }
            } else if let f = ladeFehler {
                // Kein eigener Knopf: Neu laden per Herunterziehen (refreshable), wie in den anderen Listen.
                Text(f).foregroundStyle(.red)
            } else if gezeigt.isEmpty {
                Text(Loc.t("setup.emptyList", lang)).foregroundStyle(.secondary)
            } else {
                ForEach(ausruestungSortiert(gezeigt, reihe: reihe)) { a in zeile(a) }
            }
        }
    }

    private func zeile(_ a: AusruestungEintrag) -> some View {
        Button { bearbeiten = AusruestungForm.aus(a) } label: {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(ausruestungLabel(a)).foregroundStyle(Color.primary)
                    if nur == nil { Text(Loc.t("ausr.typ." + a.typ, lang)).font(.caption).foregroundStyle(.secondary) }
                }
                Spacer(minLength: 4)
                Image(systemName: "pencil").foregroundStyle(.secondary)
            }
        }
        .accessibilityHint(Loc.t("ausr.edit", lang))
        .swipeActions(edge: .trailing) {
            // Ohne role: .destructive — die Rueckfrage kommt erst, die Zeile darf nicht vorher verschwinden.
            Button { loeschenFrage = a } label: { Label(Loc.t("common.delete", lang), systemImage: "trash") }
                .tint(.red)
        }
    }

    @ViewBuilder private var neuAbschnitt: some View {
        Section {
            AusruestungFelder(form: $neu, typen: typen, lang: lang, typFest: nur != nil)
            Button(Loc.t("setup.addValue", lang)) { Task { await anlegen() } }
                .disabled(neu.nameSauber.isEmpty)
            if let f = fehler { Text(f).foregroundStyle(.red) }
        }
    }

    private var loeschenAktiv: Binding<Bool> {
        Binding(get: { loeschenFrage != nil }, set: { if !$0 { loeschenFrage = nil } })
    }

    @ViewBuilder private var loeschenKnoepfe: some View {
        Button(Loc.t("common.cancel", lang), role: .cancel) { loeschenFrage = nil }
        if let a = loeschenFrage {
            Button(Loc.t("common.delete", lang), role: .destructive) { Task { await loeschen(a.id) } }
        }
    }

    // MARK: Laden und Speichern

    private func laden() async {
        laedt = true
        defer { laedt = false }
        do {
            let d = try await Api.ausruestung()
            typenRoh = d.typen
            liste = d.eintraege
            ladeFehler = nil
            if !typen.contains(where: { $0.id == neu.typ }), let erster = typen.first { neu.typ = erster.id }
        } catch {
            ladeFehler = error.localizedDescription
        }
    }

    private func mitGroesse(_ typ: String) -> Bool { alleTypen.first { $0.id == typ }?.einheit != nil }

    private func anlegen() async {
        let n: String = neu.nameSauber
        guard !n.isEmpty else { return }
        do {
            let a = try await Api.ausruestungAnlegen(typ: neu.typ, name: n, groesse: mitGroesse(neu.typ) ? neu.groesseZahl : nil)
            liste.append(a)
            neu = AusruestungForm(typ: neu.typ)
            fehler = nil
            geaendert(liste)
        } catch {
            fehler = error.localizedDescription
        }
    }

    /// `nil` = gespeichert, sonst die Fehlermeldung fuers Popup.
    private func aendern(_ f: AusruestungForm) async -> String? {
        guard let id = f.eintragId, !f.nameSauber.isEmpty else { return nil }
        do {
            let a = try await Api.ausruestungAendern(id, typ: f.typ, name: f.nameSauber, groesse: mitGroesse(f.typ) ? f.groesseZahl : nil)
            liste = liste.map { $0.id == a.id ? a : $0 }
            geaendert(liste)
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    @discardableResult private func loeschen(_ id: Int) async -> String? {
        loeschenFrage = nil
        do {
            try await Api.ausruestungLoeschen(id)
            liste = liste.filter { $0.id != id }
            geaendert(liste)
            return nil
        } catch {
            fehler = error.localizedDescription
            return error.localizedDescription
        }
    }
}

/// Popup „Bearbeiten": dieselben Felder, Speichern/Abbrechen oben, Loeschen (mit Rueckfrage) unten.
struct AusruestungBearbeitenSheet: View {
    @State var form: AusruestungForm
    let typen: [AusruestungTyp]
    let lang: String
    var typFest: Bool = false
    let speichern: (AusruestungForm) async -> String?
    let loeschen: (Int) async -> String?

    @Environment(\.dismiss) private var dismiss
    @State private var busy = false
    @State private var fehler: String?
    @State private var frage = false

    var body: some View {
        NavigationStack {
            Form {
                Section { AusruestungFelder(form: $form, typen: typen, lang: lang, typFest: typFest) }
                if let f = fehler { Section { Text(f).foregroundStyle(.red) } }
                Section {
                    Button(Loc.t("common.delete", lang), role: .destructive) { frage = true }
                }
            }
            .navigationTitle(Loc.t("ausr.edit", lang))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { leiste }
            .alert(Loc.t("ausr.delConfirm", lang), isPresented: $frage) {
                Button(Loc.t("common.cancel", lang), role: .cancel) { }
                Button(Loc.t("common.delete", lang), role: .destructive) { Task { await weg() } }
            }
        }
    }

    @ToolbarContentBuilder private var leiste: some ToolbarContent {
        ToolbarItem(placement: .cancellationAction) {
            Button(Loc.t("common.cancel", lang)) { dismiss() }
        }
        ToolbarItem(placement: .confirmationAction) {
            Button(Loc.t("common.save", lang)) { Task { await sichern() } }
                .disabled(busy || form.nameSauber.isEmpty)
        }
    }

    private func sichern() async {
        busy = true
        defer { busy = false }
        if let f = await speichern(form) { fehler = f } else { dismiss() }
    }

    private func weg() async {
        guard let id = form.eintragId else { return }
        busy = true
        defer { busy = false }
        if let f = await loeschen(id) { fehler = f } else { dismiss() }
    }
}
