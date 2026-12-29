package org.pumpfoil.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.coroutines.launch
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.BoundingBox
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Polyline

private enum class Mode { CUMULATIVE, W7, W30 }
private enum class Kind { MAX, SUM, COUNT, AVG, RATIO }
private const val DAY_MS = 24L * 3600 * 1000

private class Pt(val t: Long, val v: Double)

// Eine Verlauf-Kennzahl: wie über die Zeit aggregiert wird + Formatierung/Farbe.
private class HMetric(
    val labelKey: String,
    val color: Color,
    val kind: Kind,
    val value: (HistoryPoint) -> Double?,
    val num: ((HistoryPoint) -> Double?)? = null,
    val den: ((HistoryPoint) -> Double?)? = null,
    val fmt: (Double) -> String,
)

private fun mmssMin(s: Double) = fmtLaufDauerEinheit(s)

// Best-pro-Session-Metriken (kumuliert = laufender Bestwert, Fenster = Max im Fenster).
private val METRICS = listOf(
    HMetric("home.farthestRun", Color(0xFF22D3EE), Kind.MAX, { it.distance }, fmt = { "%.0f m".format(it) }),
    HMetric("home.longestRun", Color(0xFF34D399), Kind.MAX, { it.duration }, fmt = { mmssMin(it) }),
    HMetric("home.longestGlide", Color(0xFFA78BFA), Kind.MAX, { it.glide }, fmt = { "%.1f s".format(it) }),
    HMetric("verlauf.foilingPerSession", Color(0xFF60A5FA), Kind.MAX, { it.foilingKm }, fmt = { "%.1f km".format(it) }),
    HMetric("sd.avgSpeed", Color(0xFFF59E0B), Kind.MAX, { it.avgSpeed?.let { v -> v * 3.6 } }, fmt = { "%.1f km/h".format(it) }),
    HMetric("sd.avgPump", Color(0xFFF472B6), Kind.MAX, { it.avgPumpHz }, fmt = { PumpUnit.fmt(it) }),
    HMetric("verlauf.pumpsPerSession", Color(0xFFFB7185), Kind.RATIO, { null },
        num = { it.pumps.toDouble() }, den = { 1.0 }, fmt = { "%.0f".format(it) }),
    // Ø Laufzeit (Nutzerwunsch 20.11.2026): Σ Laufzeit / Σ Laeufe im Fenster
    HMetric("verlauf.avgRunTime", Color(0xFFCA8A04), Kind.RATIO, { null },
        num = { it.runS }, den = { it.runN?.toDouble() }, fmt = { mmssMin(it) }),
    HMetric("sd.avgDistPerPump", Color(0xFF2DD4BF), Kind.RATIO, { null },
        num = { it.foilingKm }, den = { it.pumps.toDouble() }, fmt = { "%.1f m".format(it * 1000) }),
)

// Summen über das Fenster bzw. kumuliert.
private val METRICS_SUM = listOf(
    HMetric("nav.sessions", Color(0xFF60A5FA), Kind.COUNT, { 1.0 }, fmt = { "%.0f".format(it) }),
    HMetric("home.runs", Color(0xFF34D399), Kind.SUM, { it.runs.toDouble() }, fmt = { "%.0f".format(it) }),
    HMetric("verlauf.kmFoiling", Color(0xFF22D3EE), Kind.SUM, { it.foilingKm }, fmt = { "%.1f km".format(it) }),
    HMetric("home.pumps", Color(0xFFA78BFA), Kind.SUM, { it.pumps.toDouble() }, fmt = { "%.0f".format(it) }),
)

private fun winMs(mode: Mode) = (if (mode == Mode.W7) 7L else 30L) * DAY_MS

// Zeitreihe für eine Metrik (kumuliert oder gleitendes Fenster über das Tagesraster).
private fun series(data: List<Pair<Long, HistoryPoint>>, m: HMetric, mode: Mode, domain: Pair<Long, Long>): List<Pt> {
    if (m.kind == Kind.RATIO) {
        val valid = data.mapNotNull { (t, h) ->
            val n = m.num!!(h); val d = m.den!!(h)
            if (n != null && d != null && n.isFinite() && d.isFinite() && n > 0 && d > 0) Triple(t, n, d) else null
        }
        if (valid.size < 2) return emptyList()
        if (mode == Mode.CUMULATIVE) {
            var sn = 0.0; var sd = 0.0
            return valid.map { (t, n, d) -> sn += n; sd += d; Pt(t, if (sd > 0) sn / sd else 0.0) }
        }
        val w = winMs(mode)
        fun at(tt: Long): Pt {
            var sn = 0.0; var sd = 0.0
            for ((t, n, d) in valid) if (t > tt - w && t <= tt) { sn += n; sd += d }
            return Pt(tt, if (sd > 0) sn / sd else 0.0)
        }
        val out = ArrayList<Pt>()
        var tt = domain.first; while (tt < domain.second) { out.add(at(tt)); tt += DAY_MS }
        out.add(at(domain.second)); return out
    }
    val valid = data.mapNotNull { (t, h) -> m.value(h)?.let { v -> if (v.isFinite()) t to v else null } }
    if (valid.size < 2) return emptyList()
    if (mode == Mode.CUMULATIVE) {
        var sum = 0.0; var n = 0; var mx = 0.0
        return valid.map { (t, v) ->
            sum += v; n++; if (v > mx) mx = v
            Pt(t, when (m.kind) { Kind.AVG -> sum / n; Kind.COUNT -> n.toDouble(); Kind.MAX -> mx; else -> sum })
        }
    }
    val w = winMs(mode)
    fun at(tt: Long): Pt {
        var sum = 0.0; var n = 0; var mx = 0.0
        for ((t, v) in valid) if (t > tt - w && t <= tt) { sum += v; n++; if (v > mx) mx = v }
        return Pt(tt, when (m.kind) { Kind.AVG -> if (n > 0) sum / n else 0.0; Kind.COUNT -> n.toDouble(); Kind.MAX -> mx; else -> sum })
    }
    val out = ArrayList<Pt>()
    var tt = domain.first; while (tt < domain.second) { out.add(at(tt)); tt += DAY_MS }
    out.add(at(domain.second)); return out
}

/**
 * Verlauf. `eingebettet` (Home › Stats › Verlauf, wie Web `<History eingebettet />`, 04.11.2026): ohne eigene Titelzeile,
 * ohne eigenes Scrollen und ohne Ziehen-zum-Aktualisieren — die Startseite scrollt selbst.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VerlaufScreen(onOpen: (Int) -> Unit, eingebettet: Boolean = false) {
    var items by remember { mutableStateOf<List<HistoryPoint>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var mode by remember { mutableStateOf(Mode.W7) }
    // Je Sportart getrennt (Web bcee22b1e, 19.12.2026): Voreinstellung die Sportart mit den meisten Sessions,
    // die Wahl bleibt gemerkt (Web: localStorage "historySport").
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE) }
    var sportWahl by remember { mutableStateOf(prefs.getString("historySport", null)) }

    suspend fun load() {
        loading = true
        try { items = Api.history(); error = null }
        catch (e: Exception) { error = e.message }
        loading = false
    }
    LaunchedEffect(Unit) { load() }

    // Sportarten nach Zahl der Sessions, haeufigste zuerst (fehlt das Feld: pumpfoil)
    val sportarten = remember(items) {
        items.groupingBy { it.sport ?: "pumpfoil" }.eachCount().entries
            .sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key }).map { it.key }
    }
    val sport = sportWahl?.takeIf { it in sportarten } ?: sportarten.firstOrNull() ?: "pumpfoil"

    // Gemeinsame Zeitachse (epoch ms), chronologisch — nur die gewaehlte Sportart.
    val data = remember(items, sport) {
        items.filter { (it.sport ?: "pumpfoil") == sport }
            .mapNotNull { hp -> epochMsIso(hp.startedAt)?.let { it to hp } }.sortedBy { it.first }
    }
    val domain = remember(data) {
        if (data.isEmpty()) 0L to 1L else data.first().first to data.last().first
    }

    @Composable
    fun Umschalter(mod: Modifier = Modifier) {
        // Sportart-Auswahl ueber den Kurven, nur wenn es mehr als eine gibt (wie Web)
        if (sportarten.size > 1) {
            Row(mod.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                sportarten.forEach { sp ->
                    FilterChip(selected = sp == sport, onClick = {
                        sportWahl = sp
                        prefs.edit().putString("historySport", sp).apply()
                    }, label = { Text(I18n.t("cls.sport.$sp")) }, colors = cyanChipColors())
                }
            }
        }
        Row(if (sportarten.size > 1) Modifier else mod, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = mode == Mode.CUMULATIVE, onClick = { mode = Mode.CUMULATIVE }, label = { Text(I18n.t("verlauf.cumulative")) }, colors = cyanChipColors())
            FilterChip(selected = mode == Mode.W7, onClick = { mode = Mode.W7 }, label = { Text("7 ${I18n.t("verlauf.daysAbbr")}") }, colors = cyanChipColors())
            FilterChip(selected = mode == Mode.W30, onClick = { mode = Mode.W30 }, label = { Text("30 ${I18n.t("verlauf.daysAbbr")}") }, colors = cyanChipColors())
        }
    }

    // Wer (fast) nur Wind/SUP/Wake faehrt, hat keine Pumpfoil-Kurven — den Erfolg auf dem Foil trotzdem zeigen
    // (20.10.2026).
    @Composable
    fun Leer() {
        Text(I18n.t("verlauf.empty"), Modifier.padding(vertical = 16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
        Umschalter()
        SportErfolgKarten(mode)
    }

    @Composable
    fun Kurven() {
        Umschalter(Modifier.padding(top = 8.dp))
        METRICS.forEach { m -> MetricChartCard(data, m, mode, domain) }
        run {
            val suffix = when (mode) {
                Mode.W7 -> " · 7 ${I18n.t("verlauf.daysAbbr")}"
                Mode.W30 -> " · 30 ${I18n.t("verlauf.daysAbbr")}"
                else -> ""
            }
            Text(I18n.t("verlauf.aggTitle") + suffix, style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.padding(top = 6.dp))
        }
        METRICS_SUM.forEach { m -> MetricChartCard(data, m, mode, domain) }
        SportErfolgKarten(mode)
        // Trainingskurve: eigene Abfrage (hr-progress), deshalb eine eigene
        // Karte mit eigenem Ladezustand — sie haengt nicht am History-Zeitraum.
        HrProgressCard(sport)
        SpotProgression()
        Box(Modifier.height(8.dp))
    }

    if (eingebettet) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            when {
                loading && items.isEmpty() -> Box(Modifier.fillMaxWidth().padding(24.dp)) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
                data.size < 2 -> Leer()
                else -> Kurven()
            }
        }
        return
    }

    Scaffold(topBar = { PumpfoilTopBar(I18n.t("nav.history")) }) { pad ->
        val scope = rememberCoroutineScope()
        Box(Modifier.padding(pad)) {
            Refreshable(refreshing = loading, onRefresh = { scope.launch { load() } }) {
                if (loading && items.isEmpty()) {
                    CircularProgressIndicator(Modifier.align(Alignment.Center))
                } else if (data.size < 2) {
                    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Leer()
                    }
                } else {
                    // Bewusst KEINE LazyColumn, sondern eine scrollende Column.
                    //
                    // Grund (02.09.): der Abschnitt „Spot-Verlauf" enthaelt eine osmdroid-Karte,
                    // und die vertraegt das faule Bauen nicht. Als Listeneintrag wird sie beim
                    // Rausscrollen aus der Hierarchie genommen; osmdroid raeumt dabei seinen
                    // Kachel-Anbieter SELBST ab, und zurueckgescrollt bleibt nur ein graues
                    // Raster. Wird sie stattdessen neu gebaut, legt sie ihren Kachel-Cache samt
                    // SQLite-Datei auf dem Hauptthread an — auf der Spots-Seite hat das ein ANR
                    // ausgeloest („waited 5000ms for MotionEvent").
                    //
                    // Die Seite hat eine FESTE, kleine Menge Inhalte: 12 Diagramme plus vier
                    // Abschnitte. Alles auf einmal zu bauen ist hier billiger als die Folgen des
                    // Verwerfens. (Die Spots-Seite geht den anderen Weg — dort steht die Karte
                    // fest ueber einer echten, wachsenden Liste.)
                    Column(
                        Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                            .padding(horizontal = 12.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Kurven()
                    }
                }
            }
        }
    }
}

@Composable
private fun MetricChartCard(data: List<Pair<Long, HistoryPoint>>, metric: HMetric, mode: Mode, domain: Pair<Long, Long>) {
    val pts = remember(data, metric, mode, domain) { series(data, metric, mode, domain) }
    val cur = pts.lastOrNull()?.v ?: 0.0
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(I18n.t(metric.labelKey), style = MaterialTheme.typography.titleSmall)
                Text(if (cur > 0) metric.fmt(cur) else "–", style = MaterialTheme.typography.titleSmall, color = metric.color)
            }
            LineChart(pts, metric.color, domain, Modifier.fillMaxWidth().height(110.dp).padding(top = 6.dp))
            if (pts.size >= 2) {
                // Kurze Zeitspanne -> Tag+Monat (wie Web), sonst Monat+Jahr.
                val shortSpan = (domain.second - domain.first) <= 120L * DAY_MS
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(histDate(domain.first, shortSpan), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(histDate(domain.second, shortSpan), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

// Erfolg auf dem Foil je Sportart (20.10.2026, wie PWA History.tsx SportErfolgSection): Quote je Fenster =
// Summe Erfolge / Summe Versuche. Sessions ohne Erfolg zaehlen mit (0 von n), Tage ohne Session behalten im
// Fenster den letzten Wert statt auf 0 % zu fallen. Ein Block je Sportart mit eigener Zeitachse.
private class Quote(val labelKey: String, val color: Color, val num: String, val den: String)

private val SPORT_ERFOLG: Map<String, List<Quote>> = run {
    val wind = listOf(Quote("history.jibesOnFoil", Color(0xFFF97316), "halse_durch", "halse"),
                      Quote("history.tacksOnFoil", Color(0xFFA855F7), "wende_durch", "wende"))
    mapOf("wingfoil" to wind, "kitefoil" to wind, "parawing" to wind,
          "sup_paddle" to listOf(Quote("history.paddleUps", Color(0xFFF59E0B), "paddle_durch", "paddle")),
          "wakethief" to listOf(Quote("history.onWake", Color(0xFFE879F9), "welle_s", "lauf_s")))
}

private fun quoteSerie(daten: List<Triple<Long, Double, Double>>, mode: Mode, domain: Pair<Long, Long>): List<Pt> {
    if (daten.size < 2) return emptyList()
    if (mode == Mode.CUMULATIVE) {
        var sn = 0.0; var sd = 0.0
        return daten.map { (t, n, d) -> sn += n; sd += d; Pt(t, if (sd > 0) sn / sd else 0.0) }
    }
    val w = winMs(mode)
    var letzter = 0.0
    fun at(tt: Long): Pt {
        var sn = 0.0; var sd = 0.0
        for ((t, n, d) in daten) if (t > tt - w && t <= tt) { sn += n; sd += d }
        val v = if (sd > 0) sn / sd else letzter
        letzter = v
        return Pt(tt, v)
    }
    val out = ArrayList<Pt>()
    var tt = domain.first; while (tt < domain.second) { out.add(at(tt)); tt += DAY_MS }
    out.add(at(domain.second)); return out
}

@Composable
private fun SportErfolgKarten(mode: Mode) {
    var roh by remember { mutableStateOf<List<kotlinx.serialization.json.JsonObject>>(emptyList()) }
    LaunchedEffect(Unit) { roh = try { Api.sportVerlauf() } catch (_: Exception) { emptyList() } }
    fun zahl(o: kotlinx.serialization.json.JsonObject, k: String): Double? =
        (o[k] as? kotlinx.serialization.json.JsonPrimitive)?.content?.toDoubleOrNull()
    val je = remember(roh) {
        roh.mapNotNull { o ->
            val sp = (o["sport"] as? kotlinx.serialization.json.JsonPrimitive)?.content ?: return@mapNotNull null
            val t = (o["started_at"] as? kotlinx.serialization.json.JsonPrimitive)?.content?.let { epochMsIso(it) } ?: return@mapNotNull null
            Triple(sp, t, o)
        }.sortedBy { it.second }.groupBy { it.first }.filter { (sp, l) -> SPORT_ERFOLG.containsKey(sp) && l.size >= 2 }
    }
    if (je.isEmpty()) return
    val suffix = when (mode) {
        Mode.W7 -> " · 7 ${I18n.t("verlauf.daysAbbr")}"
        Mode.W30 -> " · 30 ${I18n.t("verlauf.daysAbbr")}"
        else -> ""
    }
    Text(I18n.t("history.foilSuccess") + suffix, style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(top = 6.dp))
    je.forEach { (sp, liste) ->
        val domain = liste.first().second to liste.last().second
        Surface(color = Color(0xFFF59E0B).copy(alpha = 0.18f), shape = androidx.compose.foundation.shape.RoundedCornerShape(4.dp)) {
            Text(I18n.t("cls.sport.$sp"), Modifier.padding(horizontal = 8.dp, vertical = 2.dp), color = Color(0xFFD97706))
        }
        SPORT_ERFOLG[sp].orEmpty().forEach { q ->
            val daten = liste.mapNotNull { (_, t, o) ->
                val d = zahl(o, q.den) ?: return@mapNotNull null
                val n = zahl(o, q.num) ?: 0.0
                if (d > 0) Triple(t, n, d) else null
            }
            if (daten.size < 2) return@forEach
            val pts = remember(daten, mode, domain) { quoteSerie(daten, mode, domain) }
            val cur = pts.lastOrNull()?.v
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp)) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(I18n.t(q.labelKey), style = MaterialTheme.typography.titleSmall)
                        Text(cur?.let { "${(it * 100).roundToInt()} %" } ?: "–", style = MaterialTheme.typography.titleSmall, color = q.color)
                    }
                    LineChart(pts, q.color, domain, Modifier.fillMaxWidth().height(110.dp).padding(top = 6.dp))
                }
            }
        }
    }
}

/**
 * Trainingskurve: je Marke (30 s, 1, 2, 5 min LAUF) eine Kurve ueber die Sessions.
 *
 * Aussage: faellt der Puls bei gleicher Belastung ueber die Wochen, ist der Fahrer fitter
 * geworden. Deshalb steht die Zeile "aus N Laeufen in M Sessions" mit dem Verlauf erst→letzt in
 * NORMALER Schriftgroesse und Lesefarbe — sie ist die eigentliche Aussage, nicht Beiwerk
 * (so auch in der PWA, Jan 17.08.).
 *
 * Die Serie kommt als flaches JSON je Session mit dynamischen Schluesseln (`hr60`, `n60`, …); die
 * gueltigen Marken stehen in `marks`. Gezeigt werden nur Marken, fuer die es ueberhaupt Werte gibt.
 */
@Composable
private fun HrProgressCard(sport: String? = null) {
    var daten by remember { mutableStateOf<HrProgress?>(null) }
    var geladen by remember { mutableStateOf(false) }
    // Absoluter Puls oder ANSTIEG gegenueber dem Puls zu Beginn desselben Laufs. Der Server
    // liefert den Anstieg als `d<marke>` neben `hr<marke>` mit; fehlt er (kein Lauf hatte einen
    // Start-Puls), bleibt die Umschaltung fuer diese Marke leer. Gleiche Umschaltung wie in der
    // PWA, dort gemerkt in localStorage "hrRise" — hier je Sitzung, das reicht fuer einen Blick.
    var anstieg by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(sport) {
        daten = try { Api.hrProgress(sport = sport, grid = true) } catch (_: Exception) { null }
        geladen = true
    }
    val d = daten
    if (!geladen || d == null || d.series.isEmpty()) return

    // Je Marke die Punkte einsammeln; Marken ohne einen einzigen Wert fallen weg.
    val proMarke = remember(d, anstieg) {
        d.marks.mapNotNull { m ->
            val pts = d.series.mapNotNull { s ->
                val t = s["started_at"]?.jsonPrimitive?.contentOrNull?.let { epochMsIso(it) }
                val v = s[if (anstieg) "d$m" else "hr$m"]?.jsonPrimitive?.doubleOrNull
                // "> 0" gilt NUR fuer den absoluten Puls, wo 0 kein Messwert ist. Ein Anstieg
                // von 0 oder darunter ist ein echter Wert (Puls blieb gleich oder fiel).
                if (t != null && v != null && (anstieg || v > 0)) Pt(t, v) else null
            }.sortedBy { it.t }
            val laeufe = d.series.sumOf { s -> s["n$m"]?.jsonPrimitive?.intOrNull ?: 0 }
            if (pts.size >= 2) Triple(m, pts, laeufe) else null
        }
    }

    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("hr.progressTitle"), style = MaterialTheme.typography.titleSmall)
            Text(I18n.t("hr.progressHint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(top = 2.dp, bottom = 8.dp))
            // Zwei Segmente im hauseigenen Muster (wie AccelSeg in CommunityScreen) statt
            // SegmentedButton: der ist in Material3 noch experimentell und bricht den Build.
            Row(verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.padding(bottom = 8.dp)) {
                @Composable
                fun seg(aktiv: Boolean, text: String, onClick: () -> Unit) {
                    Surface(onClick = onClick, shape = MaterialTheme.shapes.small,
                        color = if (aktiv) MaterialTheme.colorScheme.primary
                                else MaterialTheme.colorScheme.surfaceVariant) {
                        Text(text, style = MaterialTheme.typography.labelMedium, maxLines = 1,
                            color = if (aktiv) MaterialTheme.colorScheme.onPrimary
                                    else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
                    }
                }
                seg(!anstieg, I18n.t("hr.viewPeak")) { anstieg = false }
                Spacer(Modifier.width(4.dp))
                seg(anstieg, I18n.t("hr.viewRise")) { anstieg = true }
            }
            if (anstieg) {
                Text(I18n.t("hr.viewRiseHint"), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(bottom = 8.dp))
            }
            if (proMarke.isEmpty()) {
                // Kein Lauf mit Start-Puls -> in dieser Ansicht gibt es nichts zu zeigen.
                Text(I18n.t("hr.pickNone"), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            proMarke.forEach { (marke, pts, laeufe) ->
                val bereich = Pair(pts.first().t, pts.last().t)
                // y-Achse NICHT bei 0: der interessante Bereich liegt zwischen ~110 und ~175 bpm.
                // Im Anstiegs-Modus darf sie unter 0 gehen — ein gefallener Puls ist ein Ergebnis.
                val vmin = if (anstieg) pts.minOf { it.v } - 4
                           else (pts.minOf { it.v } - 8).coerceAtLeast(0.0)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(
                        if (marke < 60) I18n.t("hr.afterSeconds").replace("{sec}", "$marke")
                        else I18n.t("hr.afterMinutes").replace("{min}", "${marke / 60}"),
                        style = MaterialTheme.typography.labelLarge)
                    Text(bpmText(pts.last().v, anstieg), style = MaterialTheme.typography.labelLarge,
                        color = HR_FARBE)
                }
                Text(
                    I18n.t("hr.fromRuns").replace("{runs}", "$laeufe")
                        .replace("{sessions}", "${pts.size}") +
                        "  ${bpmText(pts.first().v, anstieg)} → ${bpmText(pts.last().v, anstieg)}",
                    style = MaterialTheme.typography.bodyMedium)
                LineChart(pts, HR_FARBE, bereich,
                    Modifier.fillMaxWidth().height(110.dp).padding(top = 4.dp, bottom = 10.dp),
                    vmin = vmin)
            }
            EigenerZeitpunkt(d, anstieg)
            Text(I18n.t("hr.axisHint"), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/**
 * Frei waehlbarer Zeitpunkt (Jan, 05.09.2026: „mich wuerde z. B. nach 45 Sekunden interessieren"),
 * wie die PWA (HrProgress.tsx EigenerZeitpunkt). Der Regler laeuft OHNE Nachladen: der Server
 * schickt je Session das ganze Raster, hier wird nur ausgewaehlt. Die Wahl bleibt gemerkt.
 * Wie viele Sessions einen Wert haben, steht sichtbar dabei — je weiter rechts, desto weniger
 * Laeufe waren so lang.
 */
@Composable
private fun EigenerZeitpunkt(d: HrProgress, anstieg: Boolean) {
    val raster = d.grid
    if (raster.size < 2) return
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE) }
    var sek by remember { mutableStateOf(prefs.getInt("hrMark", 45).takeIf { it in raster } ?: raster[raster.size / 6]) }
    val i = raster.indexOf(sek).coerceAtLeast(0)
    fun wert(s: kotlinx.serialization.json.JsonObject): Double? =
        (s[if (anstieg) "dg" else "g"] as? kotlinx.serialization.json.JsonArray)
            ?.getOrNull(i)?.jsonPrimitive?.doubleOrNull
    val pts = remember(d, anstieg, i) {
        d.series.mapNotNull { s ->
            val t = s["started_at"]?.jsonPrimitive?.contentOrNull?.let { epochMsIso(it) }
            val v = wert(s)
            if (t != null && v != null && (anstieg || v > 0)) Pt(t, v) else null
        }.sortedBy { it.t }
    }
    androidx.compose.material3.HorizontalDivider(Modifier.padding(vertical = 8.dp))
    Text(I18n.t("hr.pickTitle"), style = MaterialTheme.typography.titleSmall)
    Text(I18n.t("hr.pickHint"), style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp, bottom = 4.dp))
    Row(verticalAlignment = Alignment.CenterVertically) {
        Slider(
            value = i.toFloat(), onValueChange = { f ->
                val neu = raster[f.roundToInt().coerceIn(0, raster.size - 1)]
                if (neu != sek) { sek = neu; prefs.edit().putInt("hrMark", neu).apply() }
            },
            valueRange = 0f..(raster.size - 1).toFloat(), steps = (raster.size - 2).coerceAtLeast(0),
            colors = androidx.compose.material3.SliderDefaults.colors(thumbColor = HR_FARBE, activeTrackColor = HR_FARBE),
            modifier = Modifier.weight(1f),
        )
        Text("$sek s", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(start = 8.dp))
    }
    Text(I18n.t("hr.pickCount").replace("{n}", "${pts.size}").replace("{total}", "${d.series.size}"),
        style = MaterialTheme.typography.bodyMedium)
    if (pts.size < 2) {
        Text(I18n.t("hr.pickNone"), style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    } else {
        val vmin = if (anstieg) pts.minOf { it.v } - 4 else (pts.minOf { it.v } - 8).coerceAtLeast(0.0)
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(I18n.t("hr.afterSecondsExact").replace("{sec}", "$sek"), style = MaterialTheme.typography.labelLarge)
            Text(bpmText(pts.last().v, anstieg), style = MaterialTheme.typography.labelLarge, color = HR_FARBE)
        }
        LineChart(pts, HR_FARBE, Pair(pts.first().t, pts.last().t),
            Modifier.fillMaxWidth().height(110.dp).padding(top = 4.dp, bottom = 10.dp), vmin = vmin)
    }
}

/** Pulswert beschriften. Im Anstiegs-Modus MIT Vorzeichen: "+18 bpm" liest sich als Zunahme,
 *  "18 bpm" waere von einem absoluten Wert nicht zu unterscheiden. */
private fun bpmText(v: Double, anstieg: Boolean): String {
    val n = v.roundToInt()
    return if (anstieg && n > 0) "+$n bpm" else "$n bpm"
}

/** Rose wie in der PWA (#f43f5e) — Puls hat dort durchgehend diese Farbe. */
private val HR_FARBE = Color(0xFFF43F5E)

/** @param vmin Nullpunkt der y-Achse. Standard 0 (alle bisherigen Diagramme). Die Trainingskurve
 *  gibt einen hoeheren Wert mit: Puls bewegt sich zwischen ~110 und ~175 bpm, bei 0 beginnend
 *  waere die Kurve ein flacher Strich und der Verlauf unsichtbar (genauso macht es die PWA). */
@Composable
private fun LineChart(pts: List<Pt>, color: Color, domain: Pair<Long, Long>, modifier: Modifier,
                      vmin: Double = 0.0) {
    if (pts.size < 2) {
        Box(modifier) { Text(I18n.t("verlauf.empty"), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        return
    }
    val tmin = domain.first.toDouble()
    val tmax = domain.second.toDouble().coerceAtLeast(tmin + 1)
    val vmax = (pts.maxOf { it.v } * 1.05).coerceAtLeast(vmin + 1e-6)
    Canvas(modifier) {
        val w = size.width; val h = size.height; val padB = 6f
        fun px(t: Long) = (((t - tmin) / (tmax - tmin)) * w).toFloat()
        fun py(v: Double) = (h - padB - ((v - vmin) / (vmax - vmin)) * (h - padB)).toFloat()
        val line = Path(); val area = Path()
        pts.forEachIndexed { i, p ->
            val x = px(p.t); val y = py(p.v)
            if (i == 0) { line.moveTo(x, y); area.moveTo(x, h - padB); area.lineTo(x, y) }
            else { line.lineTo(x, y); area.lineTo(x, y) }
        }
        area.lineTo(px(pts.last().t), h - padB); area.close()
        drawPath(area, color = color, alpha = 0.13f)
        drawPath(line, color = color, style = Stroke(width = 3f, cap = StrokeCap.Round))
        drawLine(Color(0xFF334155), Offset(0f, h - padB), Offset(w, h - padB), strokeWidth = 1f)
    }
}

private fun epochMsIso(iso: String): Long? = try {
    java.time.OffsetDateTime.parse(iso).toInstant().toEpochMilli()
} catch (_: Exception) {
    try { java.time.LocalDateTime.parse(iso).toInstant(java.time.ZoneOffset.UTC).toEpochMilli() } catch (_: Exception) { null }
}

private fun histDate(ms: Long, shortSpan: Boolean): String =
    java.time.Instant.ofEpochMilli(ms).atZone(java.time.ZoneId.systemDefault())
        .format(java.time.format.DateTimeFormatter.ofPattern(if (shortSpan) "dd. MMM" else "MMM yy", sprachLocale()))

private fun spotDate(iso: String?): String = iso?.let { epochMsIso(it) }?.let {
    java.time.Instant.ofEpochMilli(it).atZone(java.time.ZoneId.systemDefault())
        .format(java.time.format.DateTimeFormatter.ofPattern("dd.MM.yyyy"))
} ?: ""

// „Entwicklung am Spot": alle eigenen Sessions eines Spots chronologisch durchschalten,
// auf FIXEM Ausschnitt (Union aller Spuren). Farbe = Speed. Wie PWA/SpotProgression.tsx.
@Composable
fun SpotProgression() {
    var spots by remember { mutableStateOf<List<SpotCount>>(emptyList()) }
    var spot by remember { mutableStateOf("") }
    var open by remember { mutableStateOf(false) }
    var tracks by remember { mutableStateOf<List<SpotTrack>?>(null) }
    var idx by remember { mutableStateOf(0) }
    var playing by remember { mutableStateOf(false) }
    var mul by remember { mutableStateOf(1) }

    LaunchedEffect(Unit) {
        try { spots = Api.mySpots(); if (spot.isEmpty()) spots.firstOrNull()?.let { spot = it.spot } } catch (_: Exception) {}
    }
    LaunchedEffect(spot) {
        if (spot.isEmpty()) return@LaunchedEffect
        tracks = null; idx = 0; playing = false
        tracks = try { Api.spotTracks(spot) } catch (_: Exception) { emptyList() }
    }
    // Autoplay: eine Session pro Tick.
    LaunchedEffect(playing, tracks, mul) {
        val tr = tracks ?: return@LaunchedEffect
        while (playing && tr.isNotEmpty()) {
            delay((1100L / mul).coerceAtLeast(120L))
            if (idx >= tr.size - 1) { playing = false; break }
            idx += 1
        }
    }

    // Globale Speed-Skala (km/h) über ALLE Spuren des Spots -> eine Skala für alle.
    val (lo, hi) = remember(tracks) {
        var mn = Double.POSITIVE_INFINITY; var mx = Double.NEGATIVE_INFINITY
        tracks?.forEach { tr -> tr.track.forEach { p -> p.getOrNull(2)?.let { val k = it * 3.6; if (k < mn) mn = k; if (k > mx) mx = k } } }
        if (!mn.isFinite() || !mx.isFinite()) 8.0 to 25.0
        else Math.floor(mn) to Math.max(Math.ceil(mx), Math.floor(mn) + 1)
    }

    Card(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("hist.spotAnim"), style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(8.dp))
            Box {
                OutlinedButton(onClick = { open = true }, enabled = spots.isNotEmpty()) {
                    val c = spots.firstOrNull { it.spot == spot }
                    Text(if (c != null) "${c.spot} (${c.count})" else if (spots.isEmpty()) "–" else spot)
                }
                DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                    spots.forEach { s ->
                        DropdownMenuItem(text = { Text("${s.spot} (${s.count})") }, onClick = { open = false; if (s.spot != spot) spot = s.spot })
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
            val trs = tracks
            when {
                spot.isEmpty() -> Text(I18n.t("hist.spotAnimHint"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                trs == null -> Box(Modifier.fillMaxWidth().height(60.dp), Alignment.Center) { CircularProgressIndicator() }
                trs.isEmpty() -> Text(I18n.t("sessions.none"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                else -> {
                    val safeIdx = idx.coerceIn(0, trs.size - 1)
                    var fitted by remember(spot) { mutableStateOf(false) }
                    MapTiles.MitUmschalter(Modifier.fillMaxWidth().height(300.dp).clip(RoundedCornerShape(12.dp))) { ebene ->
                        AndroidView(
                            modifier = Modifier.fillMaxSize(),
                            // osmdroid raeumt NICHT von selbst auf: eine MapView haelt Kachel-Threads und
                            // einen Kachel-Cache, und beides bleibt liegen, wenn Compose die View verwirft.
                            // In einer scrollenden Liste heisst das: jedes Rein- und Rausscrollen legt eine neue
                            // Karte an, die alte bleibt im Speicher. Jan: „die Spots-Ansicht crasht beim
                            // Scrollen" (02.09.). `onDetach()` ist der von osmdroid dafuer vorgesehene Weg.
                            onRelease = { it.onDetach() },
                            factory = { c ->
                                Configuration.getInstance().userAgentValue = c.packageName
                                MapView(c).apply { MapTiles.anwenden(this, ebene); setMultiTouchControls(true) }
                            },
                            update = { map ->
                                MapTiles.anwenden(map, ebene)
                                val dens = map.context.resources.displayMetrics.density
                                if (!fitted) {
                                    val all = ArrayList<GeoPoint>()
                                    // Ausschnitt ueber das, was auch GEZEICHNET wird — sonst
                                    // zoomt der Rahmen auf Steg- und Treibstrecken hinaus.
                                    trs.forEach { tr ->
                                        val quelle = if (tr.runs.isNotEmpty()) tr.runs.flatten() else tr.track
                                        quelle.forEach { p -> val la = p.getOrNull(0); val lo2 = p.getOrNull(1); if (la != null && lo2 != null) all.add(GeoPoint(la, lo2)) }
                                    }
                                    if (all.isNotEmpty()) { val bb = BoundingBox.fromGeoPoints(all); map.einpassen(bb.increaseByScale(1.3f), 48) }
                                    fitted = true
                                }
                                map.overlays.clear()
                                Schutzgebiete.anhaengen(map)   // Schutzgebiete wieder einhaengen (Schutzgebiete.kt)
                                val tr = trs[safeIdx]
                                // JE LAUF eine eigene Linie — zwischen zwei Laeufen wird NICHT
                                // verbunden. Vorher lief hier die komplette Aufnahme durch, und
                                // weil zwischen den Laeufen getrieben und gepaddelt wird (bei einer
                                // gemessenen Session 83 % aller Punkte), verband eine Gerade
                                // Stellen, die nach dem Herunterrechnen 14 s auseinanderlagen —
                                // das sah aus wie ein GPS-Glitch (Meldung 31.08.). Gemessen an 25
                                // Sessions faellt die groesste gezeichnete Strecke von 52 m auf
                                // 6 m im Median.
                                //
                                // Ohne erkannte Laeufe die ganze Spur zeichnen (sonst waere die
                                // Karte genau bei GPS-only-Sessions leer) — dann mit derselben
                                // grosszuegigen Schwelle wie im Session-Detail.
                                fun linie(pts: List<List<Double?>>, maxLuecke: Double) {
                                    for (i in 0 until pts.size - 1) {
                                        val a = pts[i]; val b = pts[i + 1]
                                        val la = a.getOrNull(0); val lo2 = a.getOrNull(1); val lb = b.getOrNull(0); val lob = b.getOrNull(1)
                                        if (la == null || lo2 == null || lb == null || lob == null) continue
                                        val pa = GeoPoint(la, lo2); val pb = GeoPoint(lb, lob)
                                        if (maxLuecke > 0 && pa.distanceToAsDouble(pb) > maxLuecke) continue
                                        val col = b.getOrNull(2)?.let { rampColor(((it * 3.6) - lo) / (hi - lo).coerceAtLeast(1e-6)) } ?: GRAY
                                        map.overlays.add(Polyline(map).apply {
                                            setPoints(listOf(pa, pb))
                                            outlinePaint.color = col.toArgb(); outlinePaint.strokeWidth = 4f * dens
                                        })
                                    }
                                }
                                if (tr.runs.isNotEmpty()) tr.runs.forEach { linie(it, 0.0) }
                                else linie(tr.track, 200.0)
                                map.invalidate()
                            },
                        )
                    }
                    Spacer(Modifier.height(8.dp))
                    // Legende (Speed lo..hi km/h).
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("${lo.toInt()}", style = MaterialTheme.typography.labelSmall)
                        Box(Modifier.weight(1f).height(8.dp).background(Brush.horizontalGradient(listOf(rampColor(0.0), rampColor(0.5), rampColor(1.0))), CircleShape))
                        Text("${hi.toInt()}", style = MaterialTheme.typography.labelSmall)
                        Text("km/h", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Spacer(Modifier.height(8.dp))
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        IconButton(onClick = { if (idx >= trs.size - 1) idx = 0; playing = !playing }) {
                            Icon(if (playing) Icons.Filled.Pause else Icons.Filled.PlayArrow, contentDescription = if (playing) I18n.t("sd.pause") else I18n.t("sd.play"))
                        }
                        listOf(1, 2, 4).forEach { m ->
                            FilterChip(selected = mul == m, onClick = { mul = m }, label = { Text("${m}×") }, colors = cyanChipColors())
                        }
                        Slider(value = safeIdx.toFloat(), onValueChange = { playing = false; idx = it.toInt() },
                            valueRange = 0f..(trs.size - 1).coerceAtLeast(1).toFloat(),
                            steps = (trs.size - 2).coerceAtLeast(0), modifier = Modifier.weight(1f))
                    }
                    Text("${spotDate(trs[safeIdx].startedAt)} · %.1f km · ${safeIdx + 1}/${trs.size}".format(trs[safeIdx].foilingKm),
                        style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}
