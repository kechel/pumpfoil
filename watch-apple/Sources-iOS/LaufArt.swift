import Foundation

// Laeufe besonderer Art (web lib/laufArt.ts, Android LaufArt.kt; 25./26.12.2026).
//
// Skitour: der Server liefert die Aufstiege in Lauf-Form unter metrics.aufstieg.liste. Hier werden sie HINTER die Abfahrten in
// analysis.segments gehaengt — damit stehen sie in Lauf-Tabelle, Puls, Karte, Abspielen und Vergleich. Hinten und nicht
// einsortiert: die Nummern der Abfahrten bleiben die des Servers (Aussortieren, Kuerzen, Rekorde). Zeitlich geordnet wird erst in
// der Anzeige (`zeitfolge`). Seilspringen ohne Spur (drinnen): die Serien kommen aus metrics.seil.liste.

/// Skitour (metrics.aufstieg): Aufstieg ohne Pausen und Lifte; `hm_h` erst ab 5 min Gehzeit.
struct AufstiegZahlen: Codable {
    var hm: Double? = nil
    var zeit_s: Double? = nil
    var weg_m: Double? = nil
    var hm_h: Double? = nil
    var liste: [LaufEintrag]? = nil
}

/// Seilspringen (metrics.seil): `versuche` = Serien unter 3 Spruengen, `max_lauf` = Index der Serie mit den meisten Spruengen.
struct SeilZahlen: Codable {
    var serien: Int? = nil
    var versuche: Int? = nil
    var spruenge: Int? = nil
    var zeit_s: Double? = nil
    var takt_min: Double? = nil
    var max_spruenge: Int? = nil
    var max_lauf: Int? = nil
    var liste: [LaufEintrag]? = nil
}

/// Ein Eintrag dieser Listen: nur die Felder, die es dort gibt, alle freiwillig (ohne Spur fehlen die Spurindizes).
struct LaufEintrag: Codable {
    var art: String? = nil
    var i_start: Int? = nil
    var i_end: Int? = nil
    var t_start_ms: Double? = nil
    var t_start_session_ms: Double? = nil
    var t_end_session_ms: Double? = nil
    var t_start_clock_ms: Double? = nil
    var t_end_clock_ms: Double? = nil
    var duration_s: Double? = nil
    var distance_m: Double? = nil
    var avg_speed_mps: Double? = nil
    var max_speed_mps: Double? = nil
    var max_1s: Double? = nil
    var max_3s: Double? = nil
    var max_5s: Double? = nil
    var hm: Double? = nil
    var hm_h: Double? = nil
    var steigung_pct: Double? = nil
    var spruenge: Int? = nil
    var takt_min: Double? = nil
    var hr_avg: Double? = nil
    var hr_max: Double? = nil

    func alsLauf() -> Segment {
        var g = Segment(i_start: i_start ?? 0, i_end: i_end ?? 0, distance_m: distance_m, duration_s: duration_s,
                        avg_speed_mps: avg_speed_mps, max_speed_mps: max_speed_mps, pumps: nil, pump_idx: nil,
                        avg_pump_hz: nil, longest_glide_s: nil, min_speed_mps: nil, max_pump_hz: nil, min_pump_hz: nil,
                        t_start_ms: t_start_ms, t_start_session_ms: t_start_session_ms, t_end_session_ms: t_end_session_ms,
                        t_start_clock_ms: t_start_clock_ms, t_end_clock_ms: t_end_clock_ms,
                        max_1s: max_1s, max_3s: max_3s, max_5s: max_5s, min_1s: nil, min_3s: nil, min_5s: nil)
        g.art = art
        g.hm = hm
        g.hm_h = hm_h
        g.steigung_pct = steigung_pct
        g.spruenge = spruenge
        g.takt_min = takt_min
        g.hr_avg = hr_avg
        g.hr_max = hr_max
        return g
    }
}

extension Segment {
    var istAufstieg: Bool { art == "auf" }
}

extension Array where Element == Segment {
    /// Indizes der Laeufe in zeitlicher Folge; ohne Aufstiege die Reihenfolge des Servers.
    func zeitfolge() -> [Int] {
        let alle: [Int] = Array<Int>(indices)
        guard contains(where: { $0.istAufstieg }) else { return alle }
        return alle.sorted { (a: Int, b: Int) -> Bool in
            let x: Double = self[a].t_start_ms ?? 0
            let y: Double = self[b].t_start_ms ?? 0
            return x == y ? a < b : x < y
        }
    }

    /// Laufnummer zur Anzeige: „3", bei Touren „↓3" (Abfahrt) bzw. „↑2" (Aufstieg).
    func laufNr(_ i: Int) -> String {
        guard contains(where: { $0.istAufstieg }) else { return String(i + 1) }
        guard indices.contains(i), self[i].istAufstieg else { return "↓" + String(i + 1) }
        return "↑" + String(prefix(i + 1).filter { $0.istAufstieg }.count)
    }

    /// Laeufe, die die Erkennung gefunden hat (laengster, weitester, schnellster: Abfahrten, keine Aufstiege).
    var erkannt: [Int] { indices.filter { !self[$0].istAufstieg } }
}

extension SessionDetail {
    /// Antwort anpassen; mehrfach aufrufen schadet nicht. Alle anderen Sportarten kommen unveraendert zurueck.
    func mitAufstiegen() -> SessionDetail {
        guard let a = analysis else { return self }
        let segs: [Segment] = a.segments ?? []
        if let liste = a.metrics?.aufstieg?.liste, !segs.contains(where: { $0.istAufstieg }) {
            // ohne Spurindex gehoert ein Aufstieg nicht auf die Karte
            let neu: [Segment] = liste.filter { $0.i_start != nil && $0.i_end != nil }.map { $0.alsLauf() }
            return neu.isEmpty ? self : mitLaeufen(segs + neu)
        }
        if let liste = a.metrics?.seil?.liste, segs.isEmpty, !liste.isEmpty { return mitLaeufen(liste.map { $0.alsLauf() }) }
        return self
    }

    private func mitLaeufen(_ s: [Segment]) -> SessionDetail {
        var d = self
        d.analysis?.segments = s
        return d
    }
}
