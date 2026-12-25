import SwiftUI

// Prominente Live-Upload-Karte (Home + Sessions): eigene Sessions im Zwischenzustand
// (recording/live), sobald Chunks am Server ankommen — inkl. „GPS da"-Anzeige, Stall-Hinweis
// (>5 min kein Chunk) und Tap -> Detailseite (dort triggert der Server die gps_only-Analyse).
// Pollt schnell (4 s) solange etwas läuft, sonst träge (20 s). Rendert nichts, wenn leer.
// Parität zur PWA/Android. NICHT in Community einbauen.
struct UploadProgressCard: View {
    @State private var rows: [InProgressSession] = []

    var body: some View {
        Group {
            if !rows.isEmpty {
                VStack(alignment: .leading, spacing: 8) {
                    // UEBERHOLTE Aufnahmen (die Uhr hat ihren Puffer weitergedreht, es kommt
                    // nichts mehr) stehen NICHT als grosse Karte ueber allem — dort saesse sonst
                    // dauerhaft ein langer Hinweis, obwohl nichts laeuft und nichts zu tun ist,
                    // solange man nicht hineingeht (Jan, 11.09.2026; in der PWA seit demselben
                    // Tag so). Ganz verschwinden duerfen sie auch nicht: eine `live`-Session
                    // steht in der Liste nur unter „Aussortiert", und genau daran lag der Befund
                    // vom 03.09. — 30 haengende Uploads sahen ihre Besitzer NIRGENDS. Deshalb
                    // eine schmale Zeile mit dem Weg zur Session; entschieden wird dort.
                    ForEach(rows.filter { $0.ueberholt != true }) { s in
                        NavigationLink { SessionDetailView(id: s.id) } label: {
                            // Handy-Recorder mit Live-Upload: laufende AUFNAHME, kein haengender
                            // Upload (wie PWA/Android, 14.10.2026).
                            if s.placement == "phone" && s.status == "live" { HandyLiveZeile(s: s) }
                            else { UploadCardRow(s: s) }
                        }
                            .buttonStyle(.plain)
                    }
                    ForEach(rows.filter { $0.ueberholt == true }) { s in
                        NavigationLink { SessionDetailView(id: s.id) } label: { SchmaleZeile() }
                            .buttonStyle(.plain)
                    }
                }
            }
        }
        .task { await poll() }
    }

    private func poll() async {
        while !Task.isCancelled {
            if let r = try? await Api.inProgress() { rows = r }
            let secs: UInt64 = rows.isEmpty ? 20 : 4
            try? await Task.sleep(nanoseconds: secs * 1_000_000_000)
        }
    }
}

/// Eine ueberholte Aufnahme in der Uebersicht: eine Zeile, kein Block. Gegenstueck zu
/// `SchmaleZeile` in der PWA und in der Android-App.
private struct SchmaleZeile: View {
    @AppStorage("appLang") private var lang = "de"

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "info.circle").foregroundStyle(.secondary)
            Text(Loc.t("upload.supersededShort", lang))
                .font(.callout).foregroundStyle(.secondary)
                .lineLimit(1).truncationMode(.tail)
            Spacer(minLength: 4)
            Image(systemName: "chevron.right").font(.footnote).foregroundStyle(.tertiary)
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 10))
    }
}

// Eine Upload-Zeile — von der Liste (Home/Sessions) und von der Detailseite derselben Session
// benutzt, damit beide waehrend eines Uploads genau dasselbe zeigen (Jan, 01.09.).
struct UploadCardRow: View {
    let s: InProgressSession
    /// Nur auf der Detailseite derselben Session: „Als abgeschlossen markieren" (web UploadRow `eigeneSeite`). In der Uebersicht
    /// ist die Karte ein Link, dort gehoert kein Knopf hinein.
    var abschliessen: (() -> Void)? = nil
    var busy: Bool = false
    var fehler: Bool = false
    @AppStorage("appLang") private var lang = "de"

    var body: some View { rowView(s) }

    private func stalled(_ s: InProgressSession) -> Bool {
        guard let str = s.last_received_at else { return false }
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let d = f.date(from: str) ?? {
            let g = ISO8601DateFormatter(); g.formatOptions = [.withInternetDateTime]; return g.date(from: str)
        }()
        guard let d else { return false }
        return Date().timeIntervalSince(d) > 300
    }

    private func ueberholtText(_ s: InProgressSession) -> String {
        if !s.has_gps { return Loc.t("upload.supersededEmpty", lang) }
        return Loc.t(abschliessen != nil ? "upload.supersededOwn" : "upload.supersededHint", lang)
    }

    @ViewBuilder private func ueberholtHinweis(_ s: InProgressSession) -> some View {
        Label(ueberholtText(s), systemImage: "info.circle")
            .font(.subheadline).foregroundColor(.orange)
        if let abschliessen, s.has_gps {
            Button(Loc.t(busy ? "common.loading" : "upload.markFinished", lang)) { abschliessen() }
                .buttonStyle(.borderedProminent).disabled(busy)
            if fehler { Text(Loc.t("profile.error", lang)).font(.subheadline).foregroundColor(.red) }
        }
    }

    @ViewBuilder private func rowView(_ s: InProgressSession) -> some View {
        let pct: Double? = (s.upload_total ?? 0) > 0
            ? min(1.0, Double(s.upload_received) / Double(s.upload_total!)) : nil
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Image(systemName: "icloud.and.arrow.up").foregroundColor(.cyan)
                Text(Loc.t("upload.title", lang)).font(.subheadline).bold()
                if let dev = s.device_label, !dev.isEmpty {
                    Text(dev).font(.caption).foregroundColor(.secondary)
                }
                Spacer()
            }
            HStack(spacing: 10) {
                if s.has_gps {
                    HStack(spacing: 3) {
                        Image(systemName: "location.fill").font(.caption)
                        Text(Loc.t("upload.gpsReady", lang))
                        Image(systemName: "checkmark").font(.caption)
                    }.foregroundColor(.cyan).font(.subheadline)
                } else {
                    Text(Loc.t("upload.waiting", lang)).font(.subheadline).foregroundColor(.secondary)
                }
                Text(pct != nil
                     ? "\(Int(pct! * 100)) % · \(s.upload_received)/\(s.upload_total!)"
                     : Loc.t("upload.chunks", lang).replacingOccurrences(of: "{n}", with: "\(s.upload_received)"))
                    .font(.subheadline)
            }
            if let pct { ProgressView(value: pct).tint(.cyan) }
            else { ProgressView().progressViewStyle(.linear).tint(.cyan) }
            // „Ueberholt": seither ist eine neuere Session komplett angekommen, die Uhr hat ihren
            // Puffer also weitergedreht — „App auf der Uhr oeffnen" waere ein falscher Rat.
            if s.ueberholt == true {
                ueberholtHinweis(s)
            } else if stalled(s) {
                Label(Loc.t("upload.stalledHint", lang), systemImage: "info.circle")
                    .font(.subheadline).foregroundColor(.orange)
            } else {
                Text(Loc.t("upload.hint", lang)).font(.subheadline).foregroundColor(.secondary)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.cyan.opacity(0.10))
        .clipShape(RoundedRectangle(cornerRadius: 14))
    }
}

// Dieselbe Karte auf der Detailseite EINER Session — ohne Tap-Ziel (sie wuerde auf sich selbst
// fuehren). Verschwindet von selbst, sobald der Upload durch ist: dann steht die Session nicht
// mehr in /in-progress und nur noch die Analyse laeuft.
struct SessionUploadCard: View {
    let id: Int
    /// Nach „Als abgeschlossen markieren": die Detailseite laedt neu.
    var nachher: (() async -> Void)? = nil
    @State private var row: InProgressSession? = nil
    @State private var busy = false
    @State private var fehler = false

    var body: some View {
        Group {
            if let row { UploadCardRow(s: row, abschliessen: { markieren() }, busy: busy, fehler: fehler) }
        }
        .task { await poll() }
    }

    /// Es kommt nichts mehr nach: der Server rechnet mit dem Vorhandenen final durch (web finalizeSession), danach faellt die
    /// Karte von selbst weg.
    private func markieren() {
        guard !busy else { return }
        busy = true
        fehler = false
        Task {
            if (try? await Api.finalizeSession(id)) != nil {
                row = nil
                await nachher?()
            } else { fehler = true }
            busy = false
        }
    }

    private func poll() async {
        while !Task.isCancelled {
            if let r = try? await Api.inProgress() { row = r.first { $0.id == id } }
            let secs: UInt64 = row == nil ? 20 : 4
            try? await Task.sleep(nanoseconds: secs * 1_000_000_000)
        }
    }
}


private func minutenSeit(_ iso: String?) -> Int {
    guard let iso else { return 0 }
    let f = ISO8601DateFormatter()
    f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    let d = f.date(from: iso) ?? {
        let g = ISO8601DateFormatter(); g.formatOptions = [.withInternetDateTime]; return g.date(from: iso)
    }()
    guard let d else { return 0 }
    return max(0, Int(Date().timeIntervalSince(d) / 60))
}

/// „Dein Handy nimmt auf – seit X min" (roter Punkt) bzw. „letzte Daten vor X min" (orange).
private struct HandyLiveZeile: View {
    let s: InProgressSession
    @AppStorage("appLang") private var lang = "de"
    @State private var an = false

    var body: some View {
        let ago = minutenSeit(s.last_received_at)
        let frisch = ago <= 3
        HStack(spacing: 10) {
            Circle().fill(frisch ? Color.red : Color.orange).frame(width: 12, height: 12)
                .opacity(frisch && an ? 0.35 : 1)
                .animation(frisch ? .easeInOut(duration: 0.9).repeatForever(autoreverses: true) : .default, value: an)
            Text(frisch ? Loc.t("live.phoneActive", lang).replacingOccurrences(of: "{min}", with: "\(minutenSeit(s.started_at))")
                        : Loc.t("live.phoneStale", lang).replacingOccurrences(of: "{ago}", with: "\(ago)"))
                .font(.callout.weight(.medium))
            Spacer(minLength: 4)
            Image(systemName: "chevron.right").font(.footnote).foregroundStyle(.tertiary)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.accentColor.opacity(0.4)))
        .onAppear { an = true }
    }
}

/// Eigene Uhren, die sich in der letzten Stunde gemeldet und seitdem nichts hochgeladen haben:
/// „… nimmt vermutlich auf" (wie die PWA-Startseite, 14.10.2026). Fragt einmal pro Minute.
struct UhrenLiveStatus: View {
    @AppStorage("appLang") private var lang = "de"
    @State private var uhren: [Api.LiveWatch] = []

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(uhren) { w in
                HStack(spacing: 8) {
                    Image(systemName: "applewatch").foregroundStyle(Color.accentColor)
                    Text(Loc.t("live.watchProbably", lang)
                        .replacingOccurrences(of: "{device}", with: w.device)
                        .replacingOccurrences(of: "{ago}", with: "\(w.last_seen_age_s / 60)"))
                        .font(.callout)
                }
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color(.separator)))
            }
            // nie ganz leer: eine leere VStack laedt ihre .task nicht zuverlaessig (s. Memory
            // swiftui-leere-group-laedt-nicht)
            Color.clear.frame(height: 0)
        }
        .task {
            while !Task.isCancelled {
                if let r = try? await Api.liveStatus() { uhren = r.watches.filter { $0.state == "probably_recording" } }
                try? await Task.sleep(nanoseconds: 60 * 1_000_000_000)
            }
        }
    }
}
