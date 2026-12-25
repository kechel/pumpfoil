import Foundation

/// Reine Rechnung der Session-Wiedergabe (web SessionDetail.tsx playTimeline/spielT, 25.12.2026) — ohne SwiftUI, damit sie sich
/// allein pruefen laesst. Eine Folge von Spurpunkten samt Wiedergabezeit: innerhalb eines Laufs Echtzeit (auch ueber
/// GPS-Ausfaelle), zwischen zwei Laeufen hoechstens 2 s.
struct AbspielBahn {
    /// Spurpunkt-Indizes in Abspielreihenfolge
    let idx: [Int]
    /// Wiedergabezeit je Eintrag in ms, beginnt bei 0
    let t: [Double]
    /// aufgelaufene Strecke je Eintrag in m
    let weg: [Double]

    static let leer = AbspielBahn(idx: [], zeiten: [], punkte: [])
    private static let sprungMaxMs: Double = 2000

    /// `zeiten` = Session-ms je Spurpunkt, `punkte` = [lon, lat] je Spurpunkt.
    init(idx: [Int], zeiten: [Double], punkte: [[Double]]) {
        let gut: [Int] = idx.filter { $0 >= 0 && $0 < zeiten.count && $0 < punkte.count && punkte[$0].count >= 2 }
        var ts: [Double] = []
        var ws: [Double] = []
        ts.reserveCapacity(gut.count)
        ws.reserveCapacity(gut.count)
        for k in gut.indices {
            if k == 0 { ts.append(0); ws.append(0); continue }
            let a: Int = gut[k - 1]
            let b: Int = gut[k]
            let folge: Bool = b == a + 1
            let dt: Double = max(zeiten[b] - zeiten[a], 0)
            ts.append(ts[k - 1] + (folge ? dt : min(dt, AbspielBahn.sprungMaxMs)))
            ws.append(ws[k - 1] + (folge ? AbspielBahn.meter(punkte[a], punkte[b]) : 0))
        }
        self.idx = gut
        self.t = ts
        self.weg = ws
    }

    var dauerMs: Double { t.last ?? 0 }
    var spielbar: Bool { idx.count >= 2 && dauerMs > 0 }

    /// Stelle zur Wiedergabezeit: Spurpunkt davor (`i`), danach (`j`, gleich `i` an einem Sprung) und Anteil dazwischen.
    struct Kopf {
        let i: Int
        let j: Int
        let f: Double
        let weg: Double
    }

    func kopf(_ ms: Double) -> Kopf? {
        guard let letzter = idx.last, !t.isEmpty else { return nil }
        if ms >= dauerMs { return Kopf(i: letzter, j: letzter, f: 0, weg: weg.last ?? 0) }
        var lo: Int = 0
        var hi: Int = t.count - 1
        while lo < hi {
            let m: Int = (lo + hi) / 2
            if t[m] <= ms { lo = m + 1 } else { hi = m }
        }
        let k: Int = max(0, lo - 1)
        let n: Int = min(k + 1, idx.count - 1)
        let spanne: Double = t[n] - t[k]
        let f: Double = spanne > 0 ? min(max((ms - t[k]) / spanne, 0), 1) : 0
        let w: Double = weg[k] + (weg[n] - weg[k]) * f
        let folge: Bool = idx[n] == idx[k] + 1
        return Kopf(i: idx[k], j: folge ? idx[n] : idx[k], f: folge ? f : 0, weg: w)
    }

    /// Entfernung zweier Punkte [lon, lat] in Metern (kleine Abstaende, ebene Naeherung).
    static func meter(_ a: [Double], _ b: [Double]) -> Double {
        let r: Double = 6_371_000
        let lat: Double = (a[1] + b[1]) / 2 * Double.pi / 180
        let dx: Double = (b[0] - a[0]) * Double.pi / 180 * cos(lat) * r
        let dy: Double = (b[1] - a[1]) * Double.pi / 180 * r
        return (dx * dx + dy * dy).squareRoot()
    }

    /// Zwischen zwei Spurpunkten gerechneter Wert; fehlt einer, zaehlt der naehere.
    static func dazwischen(_ a: Double?, _ b: Double?, _ f: Double) -> Double? {
        if let a, let b { return a + (b - a) * f }
        return f < 0.5 ? a : b
    }
}
