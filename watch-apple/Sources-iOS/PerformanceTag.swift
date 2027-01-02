import SwiftUI

// Tageswertung im Reiter Ranglisten (web PerformanceTag.tsx, Android PerformanceTag.kt; 28.12.2026, Vorschlag eines Fahrers):
// Schalter „Performance" + Kalendertag, dann die vier Kategorien des Boards hintereinander, je Top 10, darunter ich und meine
// Freunde. Eigene Abfrage (/performance/tag) aus denselben Werten wie das Raster im Board; die gemerkten Filter der Rangliste
// bleiben unberuehrt. Eigene ScrollView statt Liste: mehrere Tippziele je Zeile (wie das Board).

struct PerfTagZeile: Decodable {
    let user_id: Int?
    let name: String?
    let avatar_url: String?
    let land: String?
    let wert: Double
    let dauer_s: Double?     // nur laengster Lauf (Server seit 02.01.2027)
    let platz: Int
    let punkte: Int
    let session_id: Int?
    let run_idx: Int?
    let sportarten: [String]?
}

struct PerfTagListe: Decodable {
    let feld: Int
    let gewertet: Bool
    let mitmachen: Int?      // 1 Punkt fuer jede Zeile dieser Liste (nur Zeit auf dem Foil, einmal je Tag)
    let top: [PerfTagZeile]
    let ich: PerfTagZeile?
    let freunde: [PerfTagZeile]

    /// Unter Platz 10: die eigene Zeile und die Freunde nach Platz, bei Gleichstand die eigene zuerst.
    var unten: [(z: PerfTagZeile, ich: Bool)] {
        var u: [(z: PerfTagZeile, ich: Bool)] = []
        if let i = ich { u.append((z: i, ich: true)) }
        for f in freunde { u.append((z: f, ich: false)) }
        return u.sorted { a, b in a.z.platz != b.z.platz ? a.z.platz < b.z.platz : (a.ich && !b.ich) }
    }
}

struct PerfTagAntwort: Decodable {
    let sport: String
    let tag: String
    let vorlaeufig: Bool
    let min_feld: Int
    let quellen: [String]?
    let kategorien: [String: PerfTagListe]
}

extension Api {
    /// Die vier Kategorien eines Kalendertags (UTC, JJJJ-MM-TT).
    static func performanceTag(_ tag: String, sport: String) async throws -> PerfTagAntwort {
        try await request("/api/community/performance/tag?tag=\(tag)&sport=" + queryWert(sport), method: "GET", body: nil, auth: true)
    }
}

/// Kalendertage „JJJJ-MM-TT" nach UTC, wie der Server sie zaehlt.
enum PerfTage {
    static let ab: String = "2026-08-01"      // wie community.PERF_AB
    static let utc: TimeZone = TimeZone(identifier: "UTC") ?? .current
    static let kalender: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = utc
        return c
    }()
    private static let fmt: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.calendar = Calendar(identifier: .gregorian)
        f.timeZone = utc
        f.dateFormat = "yyyy-MM-dd"
        return f
    }()
    static func text(_ d: Date) -> String { fmt.string(from: d) }
    static func datum(_ t: String) -> Date { fmt.date(from: t) ?? Date() }
    static var heute: String { text(Date()) }
    static func plus(_ t: String, _ n: Int) -> String { text(datum(t).addingTimeInterval(Double(n) * 86400)) }
    static func lang(_ t: String, _ sprache: String) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: sprache == "gsw" ? "de-CH" : sprache)
        f.timeZone = utc
        f.dateStyle = .full
        f.timeStyle = .none
        return f.string(from: datum(t))
    }
}

/// Foil Scoot nur zusammen mit Pumpfoil, wie im Board.
func perfSport(_ s: String) -> String { s.contains("foil_scoot") ? "pumpfoil+foil_scoot" : "pumpfoil" }

/// Trichter + „Performance": schaltet die Tageswertung an und aus.
struct PerfFilterKnopf: View {
    let an: Bool
    let lang: String
    let tippen: () -> Void
    var body: some View {
        Button(action: tippen) {
            HStack(spacing: 4) {
                Image(systemName: "line.3.horizontal.decrease.circle" + (an ? ".fill" : ""))
                Text(Loc.t("tab.performance", lang))
            }
            .font(.caption).padding(.horizontal, 12).padding(.vertical, 6)
            .background(an ? Color.accentColor : Color(.tertiarySystemBackground))
            .foregroundStyle(an ? Color.white : Color.primary)
            .clipShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(an ? [.isSelected] : [])
    }
}

struct PerfTagSeite: View {
    let lang: String
    @Binding var tag: String?          // nil = zurueck zur normalen Rangliste
    @Binding var sport: String
    let neu: Int                       // zaehlt beim Herunterziehen hoch -> neu laden
    let oeffnen: (SessionDest) -> Void
    @State private var daten: PerfTagAntwort?
    @State private var fehler: String?

    private var gewaehlt: String { tag ?? PerfTage.heute }
    private var alt: Bool { daten.map { $0.tag != gewaehlt || $0.sport != sport } ?? false }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                PerfFilterKnopf(an: true, lang: lang) { tag = nil }
                Spacer(minLength: 4)
                sportWahl
            }
            tagLeiste
            if let f = fehler {
                Text(f).font(.subheadline).foregroundStyle(.red)
            } else if let d = daten {
                // Beim Blaettern bleibt der alte Tag blass stehen, bis der neue da ist — die Seite springt nicht
                inhalt(d).opacity(alt ? 0.5 : 1)
            } else {
                ProgressView().frame(maxWidth: .infinity).padding(24)
            }
        }
        .task(id: "\(gewaehlt)|\(sport)|\(neu)") { await laden() }
    }

    private func laden() async {
        let t: String = gewaehlt
        let sp: String = sport
        do {
            let d: PerfTagAntwort = try await Api.performanceTag(t, sport: sp)
            if Task.isCancelled { return }
            daten = d
            fehler = nil
        } catch {
            if Task.isCancelled { return }
            fehler = error.localizedDescription
        }
        // laufender Tag: solange offen alle 5 min still nachladen wie das Board (der Server rechnet alle ~10 min neu)
        while t >= PerfTage.heute && !Task.isCancelled {
            try? await Task.sleep(nanoseconds: 300 * 1_000_000_000)
            if Task.isCancelled { return }
            if let d = try? await Api.performanceTag(t, sport: sp), !Task.isCancelled { daten = d; fehler = nil }
        }
    }

    private func sportName(_ s: String) -> String {
        s.split(separator: "+").map { Loc.t("cls.sport." + String($0), lang) }.joined(separator: " + ")
    }

    private var sportWahl: some View {
        Picker(Loc.t("sport.choose", lang), selection: $sport) {
            Text(sportName("pumpfoil")).tag("pumpfoil")
            Text(sportName("pumpfoil+foil_scoot")).tag("pumpfoil+foil_scoot")
        }
        .pickerStyle(.menu).labelsHidden()
    }

    // MARK: Kalendertag

    private var datumWahl: Binding<Date> {
        Binding(get: { PerfTage.datum(gewaehlt) }, set: { tag = PerfTage.text($0) })
    }

    private var tagLeiste: some View {
        // max: eine falsch gehende Uhr (vor August 2026) darf den Bereich nicht umdrehen, das waere ein Absturz
        let bereich: ClosedRange<Date> = PerfTage.datum(PerfTage.ab)...PerfTage.datum(max(PerfTage.ab, PerfTage.heute))
        return HStack(spacing: 8) {
            pfeil("chevron.left", Loc.t("land.prev", lang), aus: gewaehlt <= PerfTage.ab) { tag = PerfTage.plus(gewaehlt, -1) }
            DatePicker("", selection: datumWahl, in: bereich, displayedComponents: .date)
                .labelsHidden()
                .environment(\.timeZone, PerfTage.utc)
                .environment(\.calendar, PerfTage.kalender)
                .environment(\.locale, Locale(identifier: lang == "gsw" ? "de-CH" : lang))
            pfeil("chevron.right", Loc.t("land.next", lang), aus: gewaehlt >= PerfTage.heute) { tag = PerfTage.plus(gewaehlt, 1) }
            Spacer(minLength: 0)
        }
    }

    private func pfeil(_ bild: String, _ name: String, aus: Bool, _ tippen: @escaping () -> Void) -> some View {
        Button(action: tippen) {
            Image(systemName: bild).frame(width: 40, height: 36)
                .background(Color(.secondarySystemBackground)).clipShape(RoundedRectangle(cornerRadius: 8))
        }
        .buttonStyle(.plain).disabled(aus).opacity(aus ? 0.4 : 1).accessibilityLabel(name)
    }

    // MARK: Listen

    private func inhalt(_ d: PerfTagAntwort) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            VStack(alignment: .leading, spacing: 4) {
                Text(PerfTage.lang(d.tag, lang)).font(.headline)
                Text(Loc.t("perf.tagInfo", lang)).font(.subheadline).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                if d.vorlaeufig { PerfVorlHinweis(lang: lang) }
            }
            ForEach(perfKats, id: \.self) { k in liste(k, d.kategorien[k], minFeld: d.min_feld) }
            QuellenZeile(quellen: d.quellen, lang: lang)
        }
    }

    private func kopf(_ k: String, _ feld: Int) -> some View {
        HStack(spacing: 8) {
            perfIcon(perfKatIcon[k] ?? "", 20)
            Text(Loc.t("perf.kat." + k, lang)).fontWeight(.semibold).lineLimit(1)
            Spacer(minLength: 4)
            if feld > 0 {
                Text(Loc.t("tempo.riders", lang).replacingOccurrences(of: "{n}", with: String(feld)))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private func liste(_ k: String, _ l: PerfTagListe?, minFeld: Int) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            kopf(k, l?.feld ?? 0)
            if let l, !l.top.isEmpty {
                let plus: Int = l.mitmachen ?? 0
                let unten: [(z: PerfTagZeile, ich: Bool)] = l.unten
                ForEach(Array(l.top.enumerated()), id: \.offset) { _, z in zeile(k, z, plus: plus, ich: false) }
                if !unten.isEmpty {
                    Text("⋮").frame(maxWidth: .infinity).foregroundStyle(.secondary)
                    ForEach(Array(unten.enumerated()), id: \.offset) { _, u in zeile(k, u.z, plus: plus, ich: u.ich) }
                }
                if !l.gewertet { fussnote("perf.tagZuWenig", minFeld) }
                if plus > 0 { fussnote("perf.saison.mitmachen", plus) }
            } else {
                Text("—").foregroundStyle(.secondary)
            }
        }
    }

    private func fussnote(_ schluessel: String, _ n: Int) -> some View {
        Text(Loc.t(schluessel, lang).replacingOccurrences(of: "{n}", with: String(n)))
            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }

    /// Das Profilbild bleibt ein eigener Link aufs Profil, der Rest der Zeile oeffnet den Lauf (bei Sprints mit Sprint-Anzeige);
    /// die Tagessumme hat keinen einzelnen Lauf.
    private func zeile(_ k: String, _ z: PerfTagZeile, plus: Int, ich: Bool) -> some View {
        HStack(spacing: 8) {
            Text(String(z.platz)).font(.subheadline).bold().monospacedDigit().foregroundStyle(Color.accentColor)
                .lineLimit(1).minimumScaleFactor(0.6).frame(width: 28, alignment: .leading)
            AvatarView(name: z.name, url: Api.mediaURL(z.avatar_url), size: 28, userId: z.user_id)
            if let sid = z.session_id {
                Button {
                    let kz: String? = z.run_idx != nil && k.hasPrefix("sprint_") ? k : nil
                    oeffnen(SessionDest(id: sid, vorwahlLauf: z.run_idx, sprintKz: kz))
                } label: { werte(k, z, plus: plus).contentShape(Rectangle()) }
                .buttonStyle(.plain)
            } else {
                werte(k, z, plus: plus)
            }
        }
        .padding(.horizontal, 8).padding(.vertical, 6)
        .background(Color(.secondarySystemBackground)).clipShape(RoundedRectangle(cornerRadius: 8))
        .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.accentColor.opacity(ich ? 0.6 : 0), lineWidth: 1))
    }

    private func werte(_ k: String, _ z: PerfTagZeile, plus: Int) -> some View {
        HStack(spacing: 6) {
            LandFlagge(land: z.land)
            Text(z.name ?? "—").font(.subheadline).lineLimit(1)
            Spacer(minLength: 4)
            SportAbzeichen(sportarten: z.sportarten, lang: lang)
            // beide Werte untereinander, damit der Name Platz behaelt (web 02.01.2027)
            VStack(alignment: .trailing, spacing: 0) {
                Text(perfWertText(k, z.wert)).font(.subheadline).fontWeight(.semibold)
                if let zweiter = perfZweitText(k, z.wert, z.dauer_s) {
                    Text(zweiter).font(.caption).foregroundStyle(.secondary)
                }
            }.monospacedDigit().lineLimit(1).fixedSize()
            // feste Breite, damit die Werte untereinander stehen; ohne Punkte bleibt die Stelle leer
            Text(z.punkte > 0 ? "+\(z.punkte)" : "").font(.subheadline).fontWeight(.semibold).monospacedDigit()
                .foregroundStyle(perfAkzent).frame(width: 32, alignment: .trailing)
            if plus > 0 { Text("+\(plus)").font(.caption).monospacedDigit().foregroundStyle(.secondary) }
        }
    }
}

/// Legende fuer den laufenden Tag (Board und Tageswertung).
struct PerfVorlHinweis: View {
    let lang: String
    var body: some View {
        HStack(spacing: 6) {
            RoundedRectangle(cornerRadius: 3).fill(perfVorlGelb.opacity(0.6)).frame(width: 18, height: 10)
            Text(Loc.t("perf.vorlaeufigLegende", lang)).font(.caption2).foregroundStyle(.secondary)
        }
    }
}
