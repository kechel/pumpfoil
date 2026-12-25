import Foundation

/// Trennstellen einer Session samt Sportart je Teil (web SplitPanel in SessionDetail.tsx; iOS 25.12.2026) — reine Rechnung.
/// Zeiten in Sekunden Session-Zeit; jeder Teil mindestens eine Minute (server/app/split.py MIN_TEIL_MS).
struct TrennPlan {
    static let minTeil: Double = 60
    static let maxStellen: Int = 20
    let gesamt: Double
    private(set) var stellen: [Double]
    var sportarten: [String]

    init(gesamt: Double, sport: String) {
        self.gesamt = gesamt
        self.stellen = [(gesamt / 2).rounded()]
        self.sportarten = [sport, sport]
    }

    var moeglich: Bool { gesamt > 2 * TrennPlan.minTeil }
    private var grenzen: [Double] { [0] + stellen + [gesamt] }

    /// Teil (0-basiert), in dem die Sekunde liegt
    func teil(_ sek: Double) -> Int { stellen.filter { sek >= $0 }.count }

    /// Erlaubter Bereich der Stelle: zwischen den Nachbarn, je Teil mindestens eine Minute
    func bereich(_ i: Int) -> ClosedRange<Double> {
        let g: [Double] = grenzen
        guard i >= 0, i + 2 < g.count else { return 0...max(gesamt, 1) }
        let lo: Double = g[i] + TrennPlan.minTeil
        return lo...max(lo, g[i + 2] - TrennPlan.minTeil)
    }

    mutating func setze(_ i: Int, _ sek: Double) {
        guard stellen.indices.contains(i) else { return }
        let b: ClosedRange<Double> = bereich(i)
        stellen[i] = min(max(sek.rounded(), b.lowerBound), b.upperBound)
    }

    private var laengster: Int {
        let g: [Double] = grenzen
        var best: Int = 0
        for i in 0..<(g.count - 1) where g[i + 1] - g[i] > g[best + 1] - g[best] { best = i }
        return best
    }

    var kannDazu: Bool {
        let g: [Double] = grenzen
        let k: Int = laengster
        return stellen.count < TrennPlan.maxStellen && g[k + 1] - g[k] >= 2 * TrennPlan.minTeil
    }

    /// Neue Stelle in die Mitte des laengsten Teils; dessen Sportart gilt fuer beide Haelften.
    mutating func dazu() {
        guard kannDazu else { return }
        let g: [Double] = grenzen
        let k: Int = laengster
        stellen.insert(((g[k] + g[k + 1]) / 2).rounded(), at: k)
        sportarten.insert(sportarten[k], at: k + 1)
    }

    /// Stelle entfernen: die beiden Teile werden einer, die Sportart des vorderen bleibt.
    mutating func weg(_ i: Int) {
        guard stellen.count > 1, stellen.indices.contains(i) else { return }
        stellen.remove(at: i)
        sportarten.remove(at: i + 1)
    }
}
