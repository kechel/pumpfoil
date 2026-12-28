import Foundation

// Lokaler Disk-Cache fürs Session-Detail (die schwere Payload: Track/Segmente/Accel).
// Schlüssel = Session-ID; gültig, solange data_version (server-seitiges „zuletzt geändert")
// übereinstimmt. So lädt die App ein altes Detail nur nach, wenn es sich wirklich geändert hat.
// Automatische Eviction: Einträge, die >90 Tage nicht genutzt wurden (mtime), werden verworfen.
enum SessionCache {
    private static let ttlDays = 90.0

    private static let dir: URL = {
        let base = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
        let d = base.appendingPathComponent("session-detail", isDirectory: true)
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }()

    private static func file(_ id: Int) -> URL { dir.appendingPathComponent("\(id).json") }

    // `schema`: Stand des App-Datenmodells. Aendert sich SessionDetail (neues Feld wie das Gewicht je
    // Session, 07.10.2026), gelten alte Eintraege nicht mehr — sie wurden OHNE das Feld gespeichert und
    // wuerden es sonst verschweigen, bis sich die Session selbst aendert.
    private struct Entry: Codable { let version: Int; let detail: SessionDetail; let schema: Int? }
    private static let schema = 26   // 26: Metrics.aufstieg/seil + Segment.art/hm/spruenge (Skitour, Seilspringen, 28.12.2026) · 25: SessionDetail.split_from/split_teile/garmin_varianten (25.12.2026) · 24: SessionDetail.perf_frist (Performance-Board-Frist, 22.12.2026) · 23: SessionDetail.aufnahmen (Aufnahmen dieser Fahrt, 19.12.2026) · 22: Metrics.accel_abdeckung (Sensor pausiert, 06.12.2026) · 21: Segment.sw_hm_ab/sw_gefaelle_pct/sw_hoehe_*, Metrics.hoehe (Hoehenmeter Ski/Snowboard, 05.12.2026) · 20: Segment.sw_*/v2_hr_bpm, Metrics.abfahrten/lifte/schwuenge (Ski/Snowboard, 05.12.2026) · 19: SessionSetup.ausruestung (Wing, Kite & mehr, 01.12.2026) · 18: Segment.pg_pumps/pg_glides (Tempo-Verteilung, 25.11.2026) · 17: SessionSprints.v (18.11.2026) · 16: SessionDetail.zeit_verborgen (17.11.2026) · 15: SessionDetail.events + Sprints je Lauf, Metrics/Segment.uhr_takt_min (16.11.2026) · 14: Analysis.sprints (11.11.2026) · 13: comment_count/comments_off (04.11.2026) · 12: Metrics.avg_hr_foil (01.11.2026) · 11: PoweredRun.grenze_kmh (25.10.2026) · 10: Fahrt.t_start_ms (20.10.2026) · 3: Metrics.model_skipped (07.10.2026) · 4: Segment.glides (13.10.2026) · 5: placement_quelle (15.10.2026) · 6: sport_profil (19.10.2026) · 7: sport_zahlen (19.10.2026) · 8: wellen + Fahrt.ab_* (19.10.2026) · 9: wind_vorschlag (19.10.2026)

    // Cache-Treffer nur, wenn version == erwarteter data_version (aus der Liste). Aktualisiert
    // die mtime (LRU) und gibt das gecachte Detail zurück; sonst nil (-> laden).
    static func load(id: Int, expectedVersion: Int?) -> SessionDetail? {
        guard let expectedVersion,
              let raw = try? Data(contentsOf: file(id)),
              let entry = try? JSONDecoder().decode(Entry.self, from: raw),
              entry.version == expectedVersion, entry.schema == schema else { return nil }
        try? FileManager.default.setAttributes([.modificationDate: Date()], ofItemAtPath: file(id).path)
        return entry.detail
    }

    static func store(_ detail: SessionDetail) {
        guard let version = detail.data_version else { return }
        let entry = Entry(version: version, detail: detail, schema: schema)
        if let data = try? JSONEncoder().encode(entry) {
            try? data.write(to: file(detail.id), options: .atomic)
        }
    }

    // Beim App-Start: alte Einträge (>90 Tage ungenutzt) löschen.
    static func evictOld() {
        let cutoff = Date().addingTimeInterval(-ttlDays * 86_400)
        let keys: Set<URLResourceKey> = [.contentModificationDateKey]
        let files = (try? FileManager.default.contentsOfDirectory(
            at: dir, includingPropertiesForKeys: Array(keys))) ?? []
        for f in files {
            let m = (try? f.resourceValues(forKeys: keys))?.contentModificationDate
            if let m, m < cutoff { try? FileManager.default.removeItem(at: f) }
        }
    }
}
