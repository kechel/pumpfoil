import SwiftUI

// Events anlegen, aendern, loeschen und das Eventbild (App-Port, 04.11.2026) — wie web/src/components/TeamEventsVerwalten.tsx.
// Auf der Teamseite (Reiter Events, Leitung und Moderatoren) nur „+ Event anlegen" (seit 01.12.2026, `ohneListe`); auf der Event-Seite das
// Zahnrad (web TeamEventSeite.tsx), das denselben Editor fuer genau dieses Event oeffnet. Vorlagen fuellen Titel, Kennzahl
// und (Wochenende/Monat) das Zeitfenster vor; danach ist alles frei. Zeiten gelten in der Zeitzone des Geraets, die
// mitgespeichert wird, damit „Samstag 0 Uhr" fuer alle derselbe Zeitpunkt bleibt. Zu geht der Editor nur ueber
// Speichern oder Abbrechen (kein Wischen) — sonst waeren halb eingegebene Events weg.

/// Vorlagen wie web lib/teamEvents.ts EVENT_VORLAGEN (Schluessel, Titel, Kennzahl, Zeitfenster Wochenende/Monat).
struct TeamEventVorlage {
    let key: String
    let titelKey: String
    let kennzahl: String
    let monat: Bool
}

let TEAM_EVENT_VORLAGEN: [TeamEventVorlage] = [
    TeamEventVorlage(key: "wochenende_pumps", titelKey: "team.vorlage.wochenende_pumps", kennzahl: "sum_pumps", monat: false),
    TeamEventVorlage(key: "wochenende_laeufe", titelKey: "team.vorlage.wochenende_laeufe", kennzahl: "sum_runs", monat: false),
    TeamEventVorlage(key: "laengster_lauf", titelKey: "team.vorlage.laengster_lauf", kennzahl: "duration", monat: false),
    TeamEventVorlage(key: "weitester_lauf", titelKey: "team.vorlage.weitester_lauf", kennzahl: "distance", monat: false),
    TeamEventVorlage(key: "top_speed", titelKey: "team.vorlage.top_speed", kennzahl: "speed", monat: false),
    TeamEventVorlage(key: "session_pumps", titelKey: "team.vorlage.session_pumps", kennzahl: "session_pumps", monat: false),
    TeamEventVorlage(key: "monat_strecke", titelKey: "team.vorlage.monat_strecke", kennzahl: "sum_distance", monat: true),
]

/// Naechster Samstag 0:00 bis Montag 0:00 (lokal); ist heute Samstag, der naechste.
func teamEventWochenende() -> (Date, Date) {
    let k = Calendar.current
    let heute: Date = k.startOfDay(for: Date())
    let wt: Int = k.component(.weekday, from: heute)   // 1 = Sonntag … 7 = Samstag
    var bis: Int = (7 - wt + 7) % 7
    if bis == 0 { bis = 7 }
    let sa: Date = k.date(byAdding: .day, value: bis, to: heute) ?? heute
    return (sa, k.date(byAdding: .day, value: 2, to: sa) ?? sa)
}

/// Dieser Monat (1. 0:00 bis 1. des naechsten Monats).
func teamEventMonat() -> (Date, Date) {
    let k = Calendar.current
    let a: Date = k.date(from: k.dateComponents([.year, .month], from: Date())) ?? Date()
    return (a, k.date(byAdding: .month, value: 1, to: a) ?? a)
}

/// Bearbeitbarer Stand eines Events (web `Entwurf`).
struct TeamEventEntwurf: Identifiable {
    var eventId: Int?
    var eingefroren = false
    var banner_url: String?
    var banner_fokus: String?
    var ohne_dateien = false
    var teambild_zeigen = true
    var summen: [String] = []
    var summen_sportart = "pumpfoil"
    var summen_accel_only = false
    var titel = ""
    var beschreibung = ""
    var start: Date
    var ende: Date
    var tafeln: [TeamTafelEntwurf] = [TeamTafelEntwurf()]
    var spot_ids: [Int] = []
    var vorlage: String?
    /// Globales Event (06.11.2026, nur im offiziellen Team) und Teamwertung: beste N, 0 = alle.
    var global_event = false
    var team_wertung_n = 5
    /// Als globales Event vorgeschlagen und angenommen (16.11.2026, web 1f3f2f1a): bleibt beim Team, Titel/Zeitraum/Wertung
    /// aendert dann nur noch pumpfoil.org. `vorschlag` = Stand des Vorschlags.
    var promoted = false
    var vorschlag: EventVorschlag?
    /// Events mehrerer Teams (web 2d30a70e): beteiligte Teams samt Status.
    var beteiligt: [EventTeamBeteiligt] = []
    let id = UUID()

    static func neu() -> TeamEventEntwurf {
        let (a, b) = teamEventWochenende()
        return TeamEventEntwurf(start: a, ende: b)
    }

    static func aus(_ ev: TeamEvent) -> TeamEventEntwurf {
        var e = TeamEventEntwurf(start: teamDatum(ev.start) ?? Date(), ende: teamDatum(ev.ende) ?? Date())
        e.eventId = ev.id
        e.eingefroren = ev.status == "beendet"
        e.banner_url = ev.banner_url
        e.banner_fokus = ev.banner_fokus
        e.ohne_dateien = ev.ohne_dateien ?? false
        e.teambild_zeigen = ev.teambild_zeigen != false
        e.summen = ev.summen_auswahl ?? []
        e.summen_sportart = ev.summen_sportart ?? "pumpfoil"
        e.summen_accel_only = ev.summen_accel_only ?? false
        e.titel = ev.titel
        e.beschreibung = ev.beschreibung ?? ""
        // Gemischte Bestenlisten (Pumpfoil + Foil Scoot) leitet der Server selbst ab — nicht als eigene Tafel speichern
        // (wie web TeamEventsVerwalten `bearbeiten`).
        e.tafeln = ev.tafeln.filter { !$0.sportart.contains("+") }.map { TeamTafelEntwurf($0) }
        e.spot_ids = ev.spot_ids ?? ev.spots.map { $0.id }
        e.vorlage = ev.vorlage
        e.global_event = ev.istGlobal
        e.team_wertung_n = ev.team_wertung_n ?? 5
        e.promoted = ev.promoted_by != nil
        e.vorschlag = ev.vorschlag
        e.beteiligt = ev.teams_beteiligt ?? []
        return e
    }

    var speicherbar: Bool {
        titel.trimmingCharacters(in: .whitespaces).count >= 2 && (!tafeln.isEmpty || !summen.isEmpty)
    }

    var json: [String: Any] {
        let iso = ISO8601DateFormatter()
        let b: String = beschreibung.trimmingCharacters(in: .whitespacesAndNewlines)
        let beschr: Any = b.isEmpty ? NSNull() as Any : b as Any
        let vorl: Any = vorlage.map { $0 as Any } ?? NSNull() as Any
        return [
            "titel": titel.trimmingCharacters(in: .whitespaces),
            "beschreibung": beschr,
            "start": iso.string(from: start), "ende": iso.string(from: ende),
            "zeitzone": TimeZone.current.identifier,
            "tafeln": tafeln.map { $0.json(mitTeamspots: false) },
            "spot_ids": spot_ids,
            "vorlage": vorl,
            "ohne_dateien": ohne_dateien,
            "teambild_zeigen": teambild_zeigen,
            "summen": summen,
            "summen_sportart": summen_sportart,
            "summen_accel_only": summen_accel_only,
            "global_event": global_event,
            "team_wertung_n": global_event ? team_wertung_n as Any : NSNull() as Any,
        ]
    }
}

// MARK: - Liste in der Verwaltung

struct TeamEventsVerwaltenKarte: View {
    let slug: String
    let farbe: String?
    let auswahl: TeamAuswahl?
    let lang: String
    let melden: (String) -> Void
    /// Offizielles Team (06.11.2026): im Editor der Haken „Globales Event" und die Teamwertung.
    var offiziell: Bool = false
    /// Nur „+ Event anlegen" mit dem Editor, ohne Liste (Reiter Events der Teamseite, web `ohneListe`, 01.12.2026).
    var ohneListe: Bool = false
    /// Nach dem Schliessen des Editors (gespeichert oder geloescht): die Teamseite laedt ihre Events neu.
    var geaendert: () -> Void = {}
    @State private var liste: [TeamEvent] = []
    @State private var offen: TeamEventEntwurf?

    var body: some View {
        Group {
            if ohneListe { neuKnopf } else { karte }
        }
        .sheet(item: $offen) { e in
            TeamEventEditor(slug: slug, farbe: farbe, entwurf: e, auswahl: auswahl, lang: lang, offiziell: offiziell) { gespeichert in
                offen = nil
                if !ohneListe { Task { await laden() } }
                geaendert()
                if gespeichert { melden(Loc.t("team.gespeichert", lang)) }
            }
        }
    }

    private var neuKnopf: some View {
        TeamKnopf(titel: "+ " + Loc.t("team.event.neu", lang), farbe: farbe) { offen = TeamEventEntwurf.neu() }
    }

    private var karte: some View {
        TeamKarte {
            Text(Loc.t("team.events", lang)).font(.headline)
            ForEach(Array(liste.enumerated()), id: \.element.id) { i, ev in
                if i > 0 { Divider() }
                zeile(ev)
            }
            neuKnopf.padding(.top, 4)
        }
        .task { await laden() }
    }

    private func zeile(_ ev: TeamEvent) -> some View {
        HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                Text(ev.titel).font(.subheadline.weight(.medium)).lineLimit(1)
                Text(Loc.t("team.event.status." + ev.status, lang) + " · " + eventZeitraum(ev.start, ev.ende, ev.zeitzone, lang))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer(minLength: 4)
            // Loeschen nur im Editor (wie im Web); eingefrorene Events sind weder aenderbar noch loeschbar (09.11.2026),
            // der Editor zeigt dann nur den Hinweis.
            Button(Loc.t("team.event.bearbeiten", lang)) { offen = TeamEventEntwurf.aus(ev) }
                .font(.subheadline).buttonStyle(.bordered)
        }
        .padding(.vertical, 2)
    }

    private func laden() async {
        if let l = try? await Api.teamEvents(slug) { liste = l }
    }
}

// MARK: - Editor

struct TeamEventEditor: View {
    let slug: String
    let farbe: String?
    @State var entwurf: TeamEventEntwurf
    @State var auswahl: TeamAuswahl?
    let lang: String
    /// Offizielles Team: Haken „Globales Event" + Teamwertung (web 5a5db913). Sonst wird nie global gespeichert.
    var offiziell: Bool = false
    /// `true` = gespeichert, `false` = abgebrochen oder geloescht.
    let fertig: (Bool) -> Void
    var geloescht: (() -> Void)? = nil
    @State private var fehler: String?
    @State private var busy = false
    @State private var loeschenFragen = false
    @State private var istAdmin = false
    @State private var einladen = ""
    @State private var teamVorschlaege: [TeamListenEintrag] = []

    /// Angenommener Vorschlag: ausser Beschreibung und Bild nichts mehr aenderbar (Admins ausgenommen, web fieldset).
    private var gesperrt: Bool { entwurf.promoted && !istAdmin }

    private var kopf: String {
        guard entwurf.eventId != nil else { return Loc.t("team.event.neu", lang) }
        return Loc.t("team.event.bearbeiten", lang) + ": " + entwurf.titel
    }

    var body: some View {
        NavigationStack {
            Form {
                if entwurf.eingefroren {
                    Section {
                        Text(entwurf.titel).font(.headline)
                        Text(Loc.t("team.err.event_eingefroren", lang)).font(.subheadline).foregroundStyle(.secondary)
                    }
                } else {
                    if offiziell { globalSection }
                    vorschlagSection
                    mehrteamSection
                    grundSection
                    Group {
                        tafelnSection
                        summenSection
                        spotsSection
                        Section { Toggle(Loc.t("team.event.ohneDateien", lang), isOn: $entwurf.ohne_dateien).font(.subheadline) }
                    }
                    .disabled(gesperrt)
                }
                if let f = fehler { Section { Text(f).foregroundStyle(.red) } }
                if entwurf.eventId != nil && !entwurf.eingefroren && !gesperrt { loeschenSection }
            }
            .navigationTitle(kopf)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { leiste }
            .alert(teamText("team.event.loeschenFrage", lang, ["titel": entwurf.titel]), isPresented: $loeschenFragen) {
                Button(Loc.t("common.cancel", lang), role: .cancel) { }
                Button(Loc.t("common.delete", lang), role: .destructive) { Task { await loeschen() } }
            }
        }
        .interactiveDismissDisabled(true)
        .task { if auswahl == nil { auswahl = await TeamAuswahl.laden(lang) } }
        .task { await nebenLaden() }
    }

    private func nebenLaden() async {
        if let p = try? await Api.getProfile() { istAdmin = p.is_admin ?? false }
        if entwurf.eventId != nil && !offiziell, let l = try? await Api.teamsListe() {
            teamVorschlaege = l.filter { $0.slug != slug }
        }
    }

    // MARK: Als globales Event vorschlagen (16.11.2026, web 1f3f2f1a)

    @ViewBuilder private var vorschlagSection: some View {
        if let id = entwurf.eventId, !offiziell {
            Section {
                if entwurf.promoted {
                    Text(Loc.t("team.event.vorschlag.angenommen", lang)).font(.subheadline)
                    if let n = entwurf.vorschlag?.notiz, !n.isEmpty { Text("„" + n + "“").font(.caption).foregroundStyle(.secondary) }
                    if !istAdmin { Text(Loc.t("team.event.vorschlag.gesperrt", lang)).font(.caption).foregroundStyle(.secondary) }
                } else if entwurf.vorschlag?.status == "vorgeschlagen" {
                    HStack(spacing: 10) {
                        Text(Loc.t("team.event.vorschlag.wirdGeprueft", lang)).font(.caption.weight(.semibold)).foregroundStyle(teamAmberText)
                        Spacer(minLength: 4)
                        Button(Loc.t("team.event.vorschlag.zurueckziehen", lang)) { Task { await vorschlagZurueck(id) } }
                            .buttonStyle(.bordered).disabled(busy)
                    }
                } else {
                    Text(Loc.t("team.event.vorschlag.hinweis", lang)).font(.caption).foregroundStyle(.secondary)
                    if entwurf.vorschlag?.status == "abgelehnt" { Text(abgelehntText).font(.subheadline) }
                    Button(Loc.t("team.event.vorschlag.knopf", lang)) { Task { await vorschlagen(id) } }
                        .buttonStyle(.bordered).disabled(busy)
                }
            } header: {
                Text(Loc.t("team.event.vorschlag.titel", lang))
            }
        }
    }

    private var abgelehntText: String {
        var t: String = Loc.t("team.event.vorschlag.abgelehnt", lang)
        if let n = entwurf.vorschlag?.notiz, !n.isEmpty { t += " „" + n + "“" }
        return t
    }

    private func vorschlagen(_ id: Int) async {
        busy = true
        defer { busy = false }
        do { entwurf.vorschlag = try await Api.teamEventVorschlagen(slug, id: id); fehler = nil }
        catch { fehler = Api.teamFehlerText(error, lang) }
    }

    private func vorschlagZurueck(_ id: Int) async {
        busy = true
        defer { busy = false }
        do { try await Api.teamEventVorschlagZurueck(slug, id: id); entwurf.vorschlag = nil; fehler = nil }
        catch { fehler = Api.teamFehlerText(error, lang) }
    }

    // MARK: Mit anderen Teams austragen (16.11.2026, web 2d30a70e) — erst bei gespeicherten Events

    @ViewBuilder private var mehrteamSection: some View {
        if let id = entwurf.eventId, !entwurf.global_event {
            Section {
                Text(Loc.t("team.event.mehrteamHinweis", lang)).font(.caption).foregroundStyle(.secondary)
                HStack(spacing: 8) {
                    TextField(Loc.t("team.event.mehrteamFeld", lang), text: $einladen)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    Button(Loc.t("team.event.mehrteamEinladen", lang)) { Task { await teamEinladen(id) } }
                        .buttonStyle(.bordered)
                        .disabled(einladen.trimmingCharacters(in: .whitespaces).isEmpty || busy)
                }
                ForEach(passendeTeams) { x in
                    Button { einladen = x.slug } label: {
                        HStack(spacing: 8) {
                            TeamWappen(name: x.name, logo: x.logo_url, farbe: x.farbe, size: 20)
                            Text(x.name).font(.subheadline)
                            Text(x.slug).font(.caption).foregroundStyle(.secondary)
                        }
                    }
                    .buttonStyle(.plain)
                }
                ForEach(entwurf.beteiligt.filter { $0.status != "ausrichtend" }) { x in beteiligtZeile(id, x) }
            } header: {
                Text(Loc.t("team.event.mehrteam", lang))
            }
            .disabled(gesperrt)
        }
    }

    /// Vorschlaege beim Tippen (web datalist): Name oder Adresse enthaelt den Suchtext, hoechstens fuenf.
    private var passendeTeams: [TeamListenEintrag] {
        let q: String = einladen.trimmingCharacters(in: .whitespaces).lowercased()
        guard q.count >= 2 else { return [] }
        let schon: Set<String> = Set(entwurf.beteiligt.map { $0.slug })
        let treffer: [TeamListenEintrag] = teamVorschlaege.filter { x in
            !schon.contains(x.slug) && x.slug != q && (x.name.lowercased().contains(q) || x.slug.contains(q))
        }
        return Array(treffer.prefix(5))
    }

    private func statusFarbe(_ st: String) -> Color {
        if st == "angenommen" { return TeamFarbe(nil).akzent }
        if st == "abgelehnt" { return Color.secondary }
        return teamAmberText
    }

    private func beteiligtZeile(_ id: Int, _ x: EventTeamBeteiligt) -> some View {
        HStack(spacing: 8) {
            Text(x.name).font(.subheadline).lineLimit(1)
            Spacer(minLength: 4)
            Text(Loc.t("team.event.einladung." + x.status, lang)).font(.caption.weight(.semibold)).foregroundStyle(statusFarbe(x.status))
            Button(Loc.t("team.event.mehrteamEntfernen", lang)) { Task { await teamEntfernen(id, x.slug) } }
                .font(.caption).buttonStyle(.borderless)
        }
    }

    private func teamEinladen(_ id: Int) async {
        busy = true
        defer { busy = false }
        do {
            entwurf.beteiligt = try await Api.teamEventEinladen(slug, id: id, team: einladen.trimmingCharacters(in: .whitespaces))
            einladen = ""
            fehler = nil
        } catch { fehler = Api.teamFehlerText(error, lang) }
    }

    private func teamEntfernen(_ id: Int, _ team: String) async {
        busy = true
        defer { busy = false }
        do { entwurf.beteiligt = try await Api.teamEventTeamEntfernen(slug, id: id, team: team); fehler = nil }
        catch { fehler = Api.teamFehlerText(error, lang) }
    }

    @ToolbarContentBuilder private var leiste: some ToolbarContent {
        ToolbarItem(placement: .cancellationAction) { Button(Loc.t("common.cancel", lang)) { fertig(false) } }
        if !entwurf.eingefroren {
            ToolbarItem(placement: .confirmationAction) {
                Button(entwurf.eventId != nil ? Loc.t("common.save", lang) : Loc.t("team.event.anlegen", lang)) { Task { await speichern() } }
                    .disabled(!entwurf.speicherbar || busy)
            }
        }
    }

    // MARK: Abschnitte

    private var vorlageWahl: Binding<String> {
        Binding(get: { entwurf.vorlage ?? "" }, set: { k in vorlageSetzen(k) })
    }

    /// Globales Event (06.11.2026): jeder mit passenden Sessions nimmt teil, dazu eine Team-Rangliste aus den besten N
    /// Mitgliedern jedes Teams. Nur im offiziellen Team.
    @ViewBuilder private var globalSection: some View {
        Section {
            Toggle(isOn: $entwurf.global_event) {
                Text(Loc.t("team.event.globalHaken", lang)).font(.subheadline.weight(.semibold))
            }
            if entwurf.global_event {
                Picker(Loc.t("team.event.wertung", lang), selection: $entwurf.team_wertung_n) {
                    ForEach([3, 5, 10], id: \.self) { n in
                        Text(teamText("team.event.wertungBeste", lang, ["n": String(n)])).tag(n)
                    }
                    Text(Loc.t("team.event.wertungAlle", lang)).tag(0)
                }
                .font(.subheadline)
            }
        }
        .listRowBackground(TeamFarbe(nil).flaeche.opacity(0.10))
    }

    @ViewBuilder private var grundSection: some View {
        Section {
            if entwurf.eventId == nil {
                Picker(Loc.t("team.event.vorlage", lang), selection: vorlageWahl) {
                    Text(Loc.t("team.event.ohneVorlage", lang)).tag("")
                    ForEach(TEAM_EVENT_VORLAGEN, id: \.key) { v in Text(Loc.t(v.titelKey, lang)).tag(v.key) }
                }
            }
            // Eventbild erst bei einem gespeicherten Event — der Upload braucht dessen id.
            if let id = entwurf.eventId { eventBild(id) }
            if entwurf.banner_url == nil {
                Toggle(Loc.t("team.event.teambildZeigen", lang), isOn: $entwurf.teambild_zeigen).font(.subheadline)
            }
            TextField(Loc.t("team.event.titel", lang), text: $entwurf.titel)
                .onChange(of: entwurf.titel) { t in if t.count > 80 { entwurf.titel = String(t.prefix(80)) } }
                .disabled(gesperrt)
            DatePicker(Loc.t("team.event.start", lang), selection: $entwurf.start).disabled(gesperrt)
            DatePicker(Loc.t("team.event.ende", lang), selection: $entwurf.ende).disabled(gesperrt)
            TextField(Loc.t("team.beschreibung", lang), text: $entwurf.beschreibung, axis: .vertical)
                .lineLimit(2...6)
                .onChange(of: entwurf.beschreibung) { t in if t.count > 1000 { entwurf.beschreibung = String(t.prefix(1000)) } }
        }
    }

    private func eventBild(_ id: Int) -> some View {
        TeamBildBearbeiten(url: entwurf.banner_url, fokus: entwurf.banner_fokus, event: true, lang: lang,
                           hochladen: { b in
                               let r = try await Api.teamEventBanner(slug, id: id, bild: b)
                               entwurf.banner_url = r.banner_url; entwurf.banner_fokus = r.banner_fokus
                           },
                           fokusSetzen: { f in
                               let r = try await Api.teamEventBannerFokus(slug, id: id, fokus: f)
                               entwurf.banner_fokus = r.banner_fokus ?? f
                           },
                           entfernen: { try await Api.teamEventBannerEntfernen(slug, id: id); entwurf.banner_url = nil },
                           fehler: { fehler = Api.teamFehlerText($0, lang) })
    }

    // Auch die letzte Bestenliste darf weg, wenn Gesamtsummen gewaehlt sind (Event nur mit Summen).
    @ViewBuilder private var tafelnSection: some View {
        Section(Loc.t("team.bestenlisten", lang)) {
            ForEach($entwurf.tafeln) { $tf in
                VStack(alignment: .leading, spacing: 4) {
                    TeamTafelEditor(tf: $tf, auswahl: auswahl, lang: lang, mitTeamspots: false, gruppiert: false)
                    if entwurf.tafeln.count > 1 || !entwurf.summen.isEmpty {
                        Button(role: .destructive) { tafelWeg(tf.id) } label: {
                            Label(Loc.t("common.delete", lang), systemImage: "trash").font(.subheadline)
                        }
                        .buttonStyle(.borderless)
                    }
                }
            }
            if entwurf.tafeln.count < 10 {
                Button("+ " + Loc.t("team.tafel.neu", lang)) { entwurf.tafeln.append(TeamTafelEntwurf()) }
            }
        }
    }

    private func summeAn(_ key: String) -> Binding<Bool> {
        Binding(get: { entwurf.summen.contains(key) }, set: { an in
            if an { if !entwurf.summen.contains(key) { entwurf.summen.append(key) } }
            else { entwurf.summen.removeAll { $0 == key } }
        })
    }

    // Gesamtsummen ueber alle Teilnehmer, einzeln anklickbar. Die letzte bleibt, solange es keine Bestenliste gibt.
    @ViewBuilder private var summenSection: some View {
        Section {
            ForEach(EVENT_SUMMEN, id: \.key) { k in
                Toggle(Loc.t(k.labelKey, lang), isOn: summeAn(k.key)).font(.subheadline)
                    .disabled(entwurf.tafeln.isEmpty && entwurf.summen == [k.key])
            }
            if entwurf.tafeln.isEmpty {
                Picker("", selection: $entwurf.summen_sportart) {
                    ForEach(auswahl?.sports ?? ["pumpfoil"], id: \.self) { s in Text(Loc.t("cls.sport." + s, lang)).tag(s) }
                }
                Toggle(Loc.t("team.tafel.nurBewegung", lang), isOn: $entwurf.summen_accel_only).font(.subheadline)
            }
        } header: {
            Text(Loc.t("team.event.summen", lang))
        } footer: {
            Text(Loc.t("team.event.summenHinweis", lang))
        }
    }

    @ViewBuilder private var spotsSection: some View {
        Section(Loc.t("team.event.spots", lang)) {
            if entwurf.spot_ids.isEmpty {
                Text(Loc.t("team.event.alleSpots", lang)).font(.subheadline).foregroundStyle(.secondary)
            } else {
                FoilerFliessReihe(abstand: 6) {
                    ForEach(entwurf.spot_ids, id: \.self) { id in
                        TeamSpotPille(name: auswahl?.spotName(id) ?? "#\(id)", farbe: farbe) {
                            entwurf.spot_ids.removeAll { $0 == id }
                        }
                    }
                }
            }
            TeamSpotHinzu(spots: auswahl?.spots ?? [], ausgeschlossen: entwurf.spot_ids, lang: lang) { neu in
                entwurf.spot_ids.append(neu)
            }
        }
    }

    private var loeschenSection: some View {
        Section {
            Button(role: .destructive) { loeschenFragen = true } label: {
                Label(Loc.t("common.delete", lang), systemImage: "trash")
            }
        }
    }

    // MARK: Ablauf

    private func tafelWeg(_ id: UUID) {
        entwurf.tafeln.removeAll { $0.id == id }
    }

    private func vorlageSetzen(_ key: String) {
        guard let v = TEAM_EVENT_VORLAGEN.first(where: { $0.key == key }) else { entwurf.vorlage = nil; return }
        let (a, b) = v.monat ? teamEventMonat() : teamEventWochenende()
        entwurf.vorlage = v.key
        entwurf.titel = Loc.t(v.titelKey, lang)
        entwurf.tafeln = [TeamTafelEntwurf(kennzahl: v.kennzahl)]
        entwurf.start = a
        entwurf.ende = b
    }

    private func speichern() async {
        busy = true
        fehler = nil
        defer { busy = false }
        // Global nur im offiziellen Team (der Server lehnt es sonst ab: nur_offiziell).
        if !offiziell && !entwurf.promoted { entwurf.global_event = false }
        do {
            if let id = entwurf.eventId {
                _ = try await Api.teamEventAendern(slug, id: id, entwurf.json)
            } else {
                _ = try await Api.teamEventAnlegen(slug, entwurf.json)
            }
            fertig(true)
        } catch {
            // Fehler IM Editor zeigen (web: die Seite dahinter ist verdeckt).
            fehler = Api.teamFehlerText(error, lang)
        }
    }

    private func loeschen() async {
        guard let id = entwurf.eventId else { return }
        do {
            try await Api.teamEventLoeschen(slug, id: id)
            fertig(false)
            geloescht?()
        } catch {
            fehler = Api.teamFehlerText(error, lang)
        }
    }
}
