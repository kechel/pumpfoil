import Foundation
import SwiftUI

// Federation — Fahrer-Seite der App (07.12.2026, Jan: „die nutzerseite der federation in die ios-app, genau so wie im
// web, kein admin-bereich"). Vorlage: web/src/federation/fed.ts und die Fahrer-Komponenten (FedGlobalAbfrage,
// FedPerformanceTor, FedEinstellungen mit allen Reitern). Endpunkte genau die des Webs; Server unveraendert.
// Antwortet GET /api/fed/global mit 404 (Server ohne Federation), zeigt die App nirgends etwas Federation-Bezogenes.
// Texte: LocFed.swift (erzeugt aus web/src/federation/i18n/<sprache>.ts, watch-apple/scripts/gen-loc-fed-ios.py).

// MARK: - Texte

enum Fed {
    /// Text in der App-Sprache wie web `ft(key, vars)`: {name}-Platzhalter; fehlt der Schluessel in der ganzen Kette,
    /// der Schluessel selbst (faellt auf).
    static func t(_ key: String, _ lang: String, _ vars: [String: String] = [:]) -> String {
        var s: String = LocFed.t(key, lang) ?? key
        for (k, v) in vars { s = s.replacingOccurrences(of: "{" + k + "}", with: v) }
        return s
    }

    /// Text mit **fett** markierten Stellen (web FtFett) — reiner Text, kein Markdown sonst.
    static func fett(_ s: String) -> Text {
        let teile: [String] = s.components(separatedBy: "**")
        var ergebnis = Text("")
        for (i, teil) in teile.enumerated() {
            let stueck: Text = i % 2 == 1 ? Text(teil).bold() : Text(teil)
            ergebnis = ergebnis + stueck
        }
        return ergebnis
    }

    /// Sprache fuer Datumsformate der Federation-Texte (web fedLocale): Deutsch de-DE, Englisch en-GB, sonst die Sprache.
    static func locale(_ lang: String) -> Locale {
        if lang.hasPrefix("de") || lang == "gsw" { return Locale(identifier: "de-DE") }
        if lang == "en" { return Locale(identifier: "en-GB") }
        return Locale(identifier: lang)
    }

    /// Zustimmungstexte gelten deutsch (+ englisch); andere Sprachen sind Lesehilfen (web UebersetzungHinweis).
    static func uebersetzungHinweisNoetig(_ lang: String) -> Bool {
        !(lang.hasPrefix("de") || lang == "gsw" || lang == "en")
    }

    /// „Titel?\n\nText" (window.confirm im Web) -> Titel und Text fuer einen Alert.
    static func frageTeile(_ s: String) -> (titel: String, text: String) {
        guard let r = s.range(of: "\n\n") else { return (s, "") }
        return (String(s[..<r.lowerBound]), String(s[r.upperBound...]))
    }

    /// ISO-Zeit des Servers (mit/ohne Sekundenbruchteile beliebiger Laenge, mit/ohne Zone) -> Date.
    static func datum(_ iso: String?) -> Date? {
        guard let iso, !iso.isEmpty else { return nil }
        var s: String = iso
        if let r = s.range(of: #"\.\d+"#, options: .regularExpression) { s.removeSubrange(r) }
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        if let d = f.date(from: s) { return d }
        // ohne Zone: wie JS `new Date()` als Ortszeit
        let g = DateFormatter()
        g.locale = Locale(identifier: "en_US_POSIX")
        g.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return g.date(from: s)
    }

    /// Datum + Uhrzeit (web toLocaleString(locale, {dateStyle: "medium", timeStyle: "short"})).
    static func zeitText(_ iso: String?, _ lang: String) -> String {
        guard let d = datum(iso) else { return "" }
        let f = DateFormatter()
        f.locale = locale(lang)
        f.dateStyle = .medium
        f.timeStyle = .short
        return f.string(from: d)
    }

    /// Fehlertext wie web NetzweitWahl: Sperre nach einem Widerruf (`erneut_ab:<ISO>`) -> Uhrzeit, sonst der Text.
    static func fehlerText(_ e: Error, _ lang: String, speichern: Bool = false) -> String {
        let m: String = (e as? FedFehler)?.text ?? e.localizedDescription
        guard m.hasPrefix("erneut_ab:") else { return m }
        let iso: String = String(m.dropFirst("erneut_ab:".count))
        var z: String = iso
        if let d = datum(iso) {
            let f = DateFormatter()
            f.locale = locale(lang)
            f.dateStyle = .none
            f.timeStyle = .short
            z = f.string(from: d)
        }
        let satz: String = t("netzweit.sperre", lang, ["z": z])
        return speichern ? satz + " " + t("netzweit.sperreSpeichern", lang) : satz
    }
}

// MARK: - Fehler

/// Fehler einer Federation-Anfrage mit dem `detail` des Servers (web fehlerText: Text oder {text: …}).
struct FedFehler: LocalizedError {
    let code: Int
    let text: String
    var errorDescription: String? { text }
}

// MARK: - Modelle

/// GET /api/fed/global (web NetzStand). `fed_global` nil = nie gefragt.
struct FedNetzStand: Decodable {
    let fed_global: Bool?
    let global_events_aus: Bool?
    let details_netzweit: Bool?
    let gast: Bool?
    let jung: Bool?
    /// FED_ABFRAGE am Server: Dialog beim Login nur mit true (fehlt das Feld: nie ein Dialog)
    let abfrage: Bool?
    /// direkt verbundene Server anderer Betreiber; leer -> Hinweis „noch kein Server verbunden"
    let verbunden: [String]?
    /// FED_PERFORMANCE_TOR (19.12.2026): false = Performance-Board ohne Zustimmung; fehlt (alter Server) = Tor
    let performance_tor: Bool?

    var dabei: Bool { fed_global == true }
    var istGast: Bool { gast == true }
    /// Stufe der Wahl: 2 als Vorgabe, 1 nur wer schon Ja ohne Details hat (web)
    var umfang: Int { dabei && details_netzweit != true ? 1 : 2 }
    var ohnePartner: Bool { (verbunden ?? []).isEmpty }
}

/// Ort/Spot, genaue Startzeit, Puls im Netz + „Bild der Fahrt" (web NetzFelder).
struct FedFelder: Equatable {
    var ort: Bool
    var uhrzeit: Bool
    var puls: Bool
    var fahrtbild: Bool?

    /// Vorbelegung im Zustimmungsdialog: Puls NICHT vorausgewaehlt (Art. 9 DSGVO), Ort und Startzeit an (web FELDER_VORGABE)
    static let vorgabe = FedFelder(ort: true, uhrzeit: true, puls: false, fahrtbild: nil)

    func wert(_ feld: String) -> Bool {
        switch feld {
        case "ort": return ort
        case "uhrzeit": return uhrzeit
        default: return puls
        }
    }

    mutating func setze(_ feld: String, _ an: Bool) {
        switch feld {
        case "ort": ort = an
        case "uhrzeit": uhrzeit = an
        default: puls = an
        }
    }
}

/// Was dieser Knoten ins Netz laesst (GET /api/fed/netz-privat/knoten; Vorgabe alles erlaubt).
struct FedKnotenFelder: Decodable {
    let ort: Bool?
    let uhrzeit: Bool?
    let puls: Bool?

    static let alle = FedKnotenFelder(ort: true, uhrzeit: true, puls: true)

    func frei(_ feld: String) -> Bool {
        switch feld {
        case "ort": return ort != false
        case "uhrzeit": return uhrzeit != false
        default: return puls != false
        }
    }
}

/// GET/PUT /api/fed/netz-privat: eigene Wahl + `knoten`.
struct FedNetzPrivat: Decodable {
    let ort: Bool?
    let uhrzeit: Bool?
    let puls: Bool?
    let knoten: FedKnotenFelder?

    func wert(_ feld: String) -> Bool {
        switch feld {
        case "ort": return ort == true
        case "uhrzeit": return uhrzeit == true
        default: return puls == true
        }
    }
}

/// GET/PUT /api/fed/fahrtbild: {an, eigen, vorgabe}
struct FedFahrtbild: Decodable {
    let an: Bool
    let eigen: Bool?
    let vorgabe: Bool?
}

/// GET /api/fed/empfaenger (nur `instanz` wird gebraucht: Einwilligungstext)
struct FedEmpfaenger: Decodable {
    let instanz: String?
}

struct FedGastHeimat: Decodable {
    let heimat: String
    let heimat_url: String
}

/// GET /api/fed/freigaben — hier nur, ob man Gast eines anderen Knotens ist.
struct FedFreigaben: Decodable {
    let instanz: String?
    let gast: FedGastHeimat?
}

/// GET/PUT /api/fed/weiterleitung (Verteiler, nur Gaeste)
struct FedWeiterleitung: Decodable {
    let verteiler: Bool
    let gast: Bool
    let heimat: String?
    let weiterleitung: Bool
}

/// PUT /api/fed/global — beim Beenden die Folgen.
struct FedGlobalAntwort: Decodable {
    let abgemeldet_events: Int?
    let ausgetreten_teams: Int?
}

/// Eintrag im Einwilligungs-Register (GET /api/fed/einwilligungen). Von `details` braucht die Ansicht nur `stufe`.
struct FedEinwilligung: Decodable {
    let art: String
    let wert: String
    let zeit: String?
    let textfassung: String
    let weg: String?
    let stufe: Int?

    private enum K: String, CodingKey { case art, wert, zeit, textfassung, weg, details }
    private enum D: String, CodingKey { case stufe }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: K.self)
        art = try c.decode(String.self, forKey: .art)
        wert = try c.decode(String.self, forKey: .wert)
        zeit = try c.decodeIfPresent(String.self, forKey: .zeit)
        textfassung = (try? c.decode(String.self, forKey: .textfassung)) ?? ""
        weg = try? c.decodeIfPresent(String.self, forKey: .weg)
        let d = try? c.nestedContainer(keyedBy: D.self, forKey: .details)
        stufe = (try? d?.decodeIfPresent(Int.self, forKey: .stufe)) ?? nil
    }
}

struct FedEinwilligungen: Decodable {
    let stand: [FedEinwilligung]
    let verlauf: [FedEinwilligung]
}

/// GET /api/fed/meine-daten (Review C 11 „Wo liegen meine Daten")
struct FedMeineDatenPartner: Decodable {
    let instanz: String
    let basis_url: String
    let stufe: Int
    let stufe2_verbindung: Bool
    let gleicher_betreiber: Bool
    let ersatz: Bool
    let profil: Bool
    let sessions: Int
    let details: Int
    let zuletzt: String?
    let wartet: Int
    let quittiert_bis_aktuell: Bool?
}

struct FedMeineDaten: Decodable {
    let gast: Bool
    let stufe: Int?
    let partner: [FedMeineDatenPartner]
    let weitere: [String]
    let verbunden: [String]
}

/// GET /api/fed/netz-ansicht (Mesh fuer jeden Fahrer, ohne Durchsatz und Fehlertexte)
struct FedPlattform: Decodable {
    let bezeichnung: String?
    let url: String?
    let werbung: String?
    let werbung_breit: String?
    let werbung_alt: String?
}

struct FedLand: Decodable {
    let hosting_land: String?
    let rechtsraum: String?
    let eu: Bool?
}

struct FedKnoten: Decodable, Identifiable {
    let instanz: String
    let ich: Bool
    let status: String
    let icon: String?
    let plattform: FedPlattform?
    let land: FedLand?
    var id: String { instanz }
}

struct FedKante: Decodable {
    let a: String
    let b: String
    let eigen: Bool
    let aktiv: Bool
    let stufe: [String: Int?]
    let stufe5: Bool
}

struct FedDrittland: Decodable {
    let instanz: String
    let hosting_land: String?
    let rechtsraum: String?
    let eu: Bool?
    var land: FedLand { FedLand(hosting_land: hosting_land, rechtsraum: rechtsraum, eu: eu) }
}

struct FedNetz: Decodable {
    let ich: String?
    let knoten: [FedKnoten]
    let kanten: [FedKante]
    let drittland: [FedDrittland]?
}

// MARK: - Aufrufe (Endpunkte wie web/src/federation/*)

extension Api {
    /// Wie `request`, aber mit dem `detail` des Servers als Fehlertext (z. B. `erneut_ab:<ISO>`).
    static func fed<T: Decodable>(_ pfad: String, _ method: String = "GET", _ body: [String: Any]? = nil) async throws -> T {
        do {
            return try await request(pfad, method: method, body: body, auth: true)
        } catch ApiError.http(let code, let rumpf) {
            let standard: String = ApiError.http(code, rumpf).errorDescription ?? "HTTP \(code)"
            throw FedFehler(code: code, text: fedDetail(rumpf) ?? standard)
        }
    }

    /// `detail` als Text oder {text: …} (signierte Absage), nie ein Objekt roh.
    static func fedDetail(_ rumpf: String) -> String? {
        guard let data = rumpf.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        if let s = obj["detail"] as? String, !s.isEmpty { return s }
        if let d = obj["detail"] as? [String: Any], let s = d["text"] as? String, !s.isEmpty { return s }
        return nil
    }

    static func fedGlobal() async throws -> FedNetzStand { try await fed("/api/fed/global") }

    @discardableResult
    static func fedGlobalSetzen(_ ja: Bool) async throws -> FedGlobalAntwort {
        try await fed("/api/fed/global", "PUT", ["fed_global": ja])
    }

    static func fedDetailsNetzweit(_ an: Bool) async throws {
        struct Egal: Decodable {}
        let _: Egal = try await fed("/api/fed/details-netzweit", "PUT", ["an": an])
    }

    static func fedKnotenFelder() async throws -> FedKnotenFelder { try await fed("/api/fed/netz-privat/knoten") }

    static func fedNetzPrivat() async throws -> FedNetzPrivat { try await fed("/api/fed/netz-privat") }

    static func fedNetzPrivatSetzen(ort: Bool, uhrzeit: Bool, puls: Bool) async throws -> FedNetzPrivat {
        try await fed("/api/fed/netz-privat", "PUT", ["ort": ort, "uhrzeit": uhrzeit, "puls": puls])
    }

    /// Beim Ja (Review A7): der Server speichert JEDES Feld ausdruecklich und traegt es ins Register ein (web felderSpeichern).
    static func fedFelderSpeichern(_ f: FedFelder) async throws {
        var body: [String: Any] = ["ort": f.ort, "uhrzeit": f.uhrzeit, "puls": f.puls, "beim_ja": true]
        if let fb = f.fahrtbild { body["fahrtbild"] = fb }
        let _: FedNetzPrivat = try await fed("/api/fed/netz-privat", "PUT", body)
    }

    static func fedFahrtbild() async throws -> FedFahrtbild { try await fed("/api/fed/fahrtbild") }

    static func fedFahrtbildSetzen(_ an: Bool) async throws -> FedFahrtbild {
        try await fed("/api/fed/fahrtbild", "PUT", ["an": an])
    }

    static func fedEmpfaenger() async throws -> FedEmpfaenger { try await fed("/api/fed/empfaenger") }

    static func fedFreigaben() async throws -> FedFreigaben { try await fed("/api/fed/freigaben") }

    static func fedWeiterleitung() async throws -> FedWeiterleitung { try await fed("/api/fed/weiterleitung") }

    static func fedWeiterleitungSetzen(_ an: Bool) async throws -> Bool {
        struct W: Decodable { let weiterleitung: Bool }
        let r: W = try await fed("/api/fed/weiterleitung", "PUT", ["an": an])
        return r.weiterleitung
    }

    static func fedEinwilligungen() async throws -> FedEinwilligungen { try await fed("/api/fed/einwilligungen") }

    static func fedMeineDaten() async throws -> FedMeineDaten { try await fed("/api/fed/meine-daten") }

    static func fedNetzAnsicht() async throws -> FedNetz { try await fed("/api/fed/netz-ansicht") }
}

// MARK: - Stand der Federation fuer die ganze App

/// Ist die Federation an (GET /api/fed/global nicht 404) und wie steht die eigene Zustimmung? Einmal je Anmeldung
/// gefragt (MainTabView), danach von den Ansichten nach jeder Aenderung neu.
@MainActor
final class FedZustand: ObservableObject {
    static let shared = FedZustand()

    /// nil = noch unbekannt (z. B. offline), false = Server ohne Federation (404), true = an
    @Published var aktiv: Bool?
    @Published var stand: FedNetzStand?

    func laden() async {
        do {
            let s: FedNetzStand = try await Api.fedGlobal()
            stand = s
            aktiv = true
        } catch let f as FedFehler where f.code == 404 {
            aktiv = false
            stand = nil
        } catch {
            // unbekannt lassen: ohne sicheren Stand nichts Federation-Bezogenes zeigen bzw. sperren
        }
    }

    /// Abmelden / anderes Konto: nichts vom vorigen Konto stehen lassen.
    func vergessen() {
        aktiv = nil
        stand = nil
    }
}

// MARK: - Gemeinsame Bausteine

/// Karte wie die uebrigen Home-Karten (secondarySystemBackground, Radius 12).
struct FedKarte<Inhalt: View>: View {
    @ViewBuilder let inhalt: () -> Inhalt

    var body: some View {
        VStack(alignment: .leading, spacing: 10) { inhalt() }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(14)
            .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12))
    }
}

/// Gelber Hinweiskasten (web „border-amber-500/40 bg-amber-500/10").
struct FedHinweis: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.subheadline)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(10)
            .background(Color.orange.opacity(0.12), in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.orange.opacity(0.4), lineWidth: 1))
    }
}

/// Ladezustand / Fehler / Inhalt — nie eine leere Ansicht, sonst laeuft `.task` nicht (Memory swiftui-leere-group-laedt-nicht).
struct FedLaden: View {
    let fehler: String?

    var body: some View {
        if let fehler {
            Text(fehler).font(.subheadline.weight(.semibold)).foregroundStyle(.red)
                .frame(maxWidth: .infinity, alignment: .leading)
        } else {
            ProgressView().frame(maxWidth: .infinity).padding()
        }
    }
}
