package org.pumpfoil.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.roundToInt

// Werkzeuge der eigenen Session aus dem Web (SessionDetail.tsx SplitPanel, components/ZeitSkizze.tsx, components/LaufKuerzen.tsx, Umschalter
// Garmin Connect / eigene Aufnahme).

private val TEIL_FARBEN = listOf(Color(0xFF22D3EE), Color(0xFFF59E0B), Color(0xFFA3E635), Color(0xFFF472B6), Color(0xFF818CF8), Color(0xFFFB7185),
    Color(0xFF34D399), Color(0xFFFBBF24))

/** Skizze der GANZEN Spur (ohne Zuschnitt), gefaerbt je Zeitpunkt, mit den Stellen, die gerade an einem Regler stehen. */
@Composable
fun ZeitSkizze(sessionId: Int, farbe: (Long) -> Color, marken: List<Pair<Long, Color>>, modifier: Modifier = Modifier) {
    var punkte by remember(sessionId) { mutableStateOf<List<List<Double>>?>(null) }
    LaunchedEffect(sessionId) { punkte = try { Api.rawTrack(sessionId) } catch (_: Exception) { emptyList() } }
    val p = punkte?.filter { it.size >= 3 } ?: return
    if (p.size < 2) return
    class Pt(val t: Long, val x: Double, val y: Double)
    val xy = remember(p) { val k = cos(Math.toRadians(p.sumOf { it[1] } / p.size)); p.map { Pt(it[0].toLong(), it[2] * k, -it[1]) } }
    val x0 = xy.minOf { it.x }; val x1 = xy.maxOf { it.x }; val y0 = xy.minOf { it.y }; val y1 = xy.maxOf { it.y }
    val form = RoundedCornerShape(10.dp)
    Canvas(modifier.fillMaxWidth().height(170.dp).clip(form).background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))
        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, form)) {
        val r = 10.dp.toPx()
        val s = minOf((size.width - 2 * r) / maxOf(1e-9, x1 - x0), (size.height - 2 * r) / maxOf(1e-9, y1 - y0))
        val ox = (size.width - (x1 - x0) * s) / 2; val oy = (size.height - (y1 - y0) * s) / 2
        fun o(q: Pt) = Offset((ox + (q.x - x0) * s).toFloat(), (oy + (q.y - y0) * s).toFloat())
        for (i in 1 until xy.size) drawLine(farbe(xy[i].t), o(xy[i - 1]), o(xy[i]), 2.dp.toPx(), StrokeCap.Round)
        marken.forEach { (t, f) ->
            val q = o(xy.minBy { abs(it.t - t) })
            drawCircle(Color(0xFF0F172A), 7.dp.toPx(), q); drawCircle(f, 5.dp.toPx(), q)
        }
    }
}

private fun mmss(sec: Int) = "%d:%02d".format(sec / 60, sec % 60)

/**
 * Session trennen (Web SplitPanel, 25.10./05.11.2026): eine oder mehrere Stellen, je Teil eine Sportart. Der Server legt neue Sessions an und
 * archiviert das Original; in jedem Teil laesst sich die Trennung aufheben.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SplitDialog(s: SessionDetail, gesamtSek: Int, onClose: () -> Unit, onDone: (List<Int>) -> Unit) {
    val min = 60   // jeder Teil mindestens 1 min (server/app/split.py MIN_TEIL_MS)
    val scope = rememberCoroutineScope()
    var cuts by remember { mutableStateOf(listOf(gesamtSek / 2)) }
    val eigen = s.sportClass?.takeIf { it.isNotBlank() } ?: "pumpfoil"
    var sports by remember { mutableStateOf(listOf(eigen, eigen)) }
    var busy by remember { mutableStateOf(false) }
    var fragen by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val moeglich = gesamtSek > 2 * min
    val grenzen = listOf(0) + cuts + gesamtSek
    fun uhr(sec: Int) = hhmmssOffset(s.startedAt, s.tz, Clockmap.wanduhrMs(s.pauseWindows, sec * 1000L) / 1000) ?: mmss(sec)
    fun farbe(i: Int) = TEIL_FARBEN[i % TEIL_FARBEN.size]
    if (fragen) {
        AlertDialog(onDismissRequest = { fragen = false }, text = { Text(I18n.t("split.confirm").replace("{at}", cuts.joinToString(", ") { uhr(it) })) },
            confirmButton = { TextButton(onClick = {
                fragen = false; busy = true; fehler = null
                scope.launch {
                    try { onDone(Api.splitSession(s.id, cuts.map { it * 1000L }, sports)) }
                    catch (e: Exception) { fehler = I18n.t("split.fail").replace("{err}", e.message ?: "?") }
                    busy = false
                }
            }) { Text(I18n.t("split.do")) } },
            dismissButton = { TextButton(onClick = { fragen = false }) { Text(I18n.t("common.cancel")) } })
    }
    AlertDialog(
        onDismissRequest = { if (!busy) onClose() },
        title = { Text(I18n.t("split.button")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(I18n.t("split.hint"), style = MaterialTheme.typography.bodyMedium)
                if (!moeglich) { Text(I18n.t("split.tooShort"), color = MaterialTheme.colorScheme.tertiary); return@Column }
                cuts.forEachIndexed { i, c ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text("${I18n.t("split.at")} ${mmss(c)} · ${uhr(c)}", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        if (cuts.size > 1) TextButton(enabled = !busy, onClick = {   // Teil i und i+1 werden einer
                            cuts = cuts.filterIndexed { k, _ -> k != i }; sports = sports.filterIndexed { k, _ -> k != i + 1 }
                        }) { Text(I18n.t("split.removeCut")) }
                    }
                    Slider(value = c.toFloat(), valueRange = min.toFloat()..(gesamtSek - min).toFloat(), enabled = !busy, onValueChange = { v ->
                        val lo = (if (i == 0) 0 else cuts[i - 1]) + min; val hi = (cuts.getOrNull(i + 1) ?: gesamtSek) - min
                        if (hi >= lo) cuts = cuts.mapIndexed { k, x -> if (k == i) v.roundToInt().coerceIn(lo, hi) else x }
                    })
                }
                ZeitSkizze(s.id, { t -> farbe(cuts.count { t / 1000 >= it }) }, cuts.map { it * 1000L to Color(0xFFF8FAFC) })
                sports.forEachIndexed { i, sp ->
                    var offen by remember { mutableStateOf(false) }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(12.dp).background(farbe(i), CircleShape))
                        Spacer(Modifier.width(8.dp))
                        Text(I18n.t("split.part").replace("{n}", "${i + 1}"), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        Box {
                            OutlinedButton(enabled = !busy, onClick = { offen = true }) { Text(I18n.t("cls.sport.$sp"), maxLines = 1) }
                            DropdownMenu(expanded = offen, onDismissRequest = { offen = false }) {
                                sortiereSports(SPORTS).forEach { x -> DropdownMenuItem(text = { Text(I18n.t("cls.sport.$x")) },
                                    onClick = { offen = false; sports = sports.mapIndexed { k, y -> if (k == i) x else y } }) }
                            }
                        }
                    }
                }
                // Neue Stelle in die Mitte des laengsten Teils; dessen Sportart wird kopiert
                val best = (0 until grenzen.size - 1).maxBy { grenzen[it + 1] - grenzen[it] }
                if (grenzen[best + 1] - grenzen[best] >= 2 * min && cuts.size < 20) OutlinedButton(enabled = !busy, onClick = {
                    cuts = (cuts + (grenzen[best] + grenzen[best + 1]) / 2).sorted()
                    sports = sports.take(best + 1) + sports[best] + sports.drop(best + 1)
                }) { Text("+ " + I18n.t("split.addCut")) }
                fehler?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
            }
        },
        confirmButton = { TextButton(enabled = moeglich && !busy, onClick = { fragen = true }) { Text(I18n.t(if (busy) "split.busy" else "split.do")) } },
        dismissButton = { TextButton(enabled = !busy, onClick = onClose) { Text(I18n.t("common.cancel")) } },
    )
}

/** Teil einer getrennten Session: Weg zu den anderen Teilen und Trennung aufheben. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SplitInfo(s: SessionDetail, onOpen: (Int) -> Unit, onErsetzt: (Int) -> Unit) {
    if (!s.owned || s.splitFrom == null) return
    val scope = rememberCoroutineScope()
    var fragen by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    if (fragen) AlertDialog(onDismissRequest = { fragen = false }, text = { Text(I18n.t("split.undoConfirm")) },
        confirmButton = { TextButton(onClick = {
            fragen = false; busy = true
            scope.launch {
                try { val id = Api.unsplitSession(s.id); WatchSync.tick.value++; onErsetzt(id) } catch (e: Exception) { fehler = e.message }
                busy = false
            }
        }) { Text(I18n.t("split.undo")) } },
        dismissButton = { TextButton(onClick = { fragen = false }) { Text(I18n.t("common.cancel")) } })
    Column(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Text(I18n.t("split.info"), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            s.splitTeile.forEachIndexed { i, id ->
                val hier = id == s.id
                Text(I18n.t("split.part").replace("{n}", "${i + 1}"), style = MaterialTheme.typography.bodyMedium,
                    fontWeight = if (hier) FontWeight.SemiBold else FontWeight.Normal,
                    color = if (hier) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.primary,
                    modifier = Modifier.align(Alignment.CenterVertically).then(if (hier) Modifier else Modifier.clickable { onOpen(id) }).padding(vertical = 8.dp))
            }
            OutlinedButton(enabled = !busy, onClick = { fragen = true }) { Text(if (busy) "…" else I18n.t("split.undo")) }
        }
        fehler?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

/** Garmin Connect und eigene Aufnahme derselben Fahrt: welche Auswertung angezeigt wird (Web gv.*, 09.12.2026). */
@Composable
fun GarminVarianten(v: GarminVarianten?, onWahl: (Boolean) -> Unit) {
    if (v == null || !(v.unterschied || v.aktiv == "app")) return
    val uri = LocalUriHandler.current
    Column(Modifier.fillMaxWidth().padding(top = 8.dp).border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(12.dp)).padding(12.dp)) {
        Text(I18n.t("gv.title"), style = MaterialTheme.typography.bodyMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = v.aktiv != "app", onClick = { onWahl(false) }, label = { Text(I18n.t("gv.garmin")) }, colors = cyanChipColors())
            FilterChip(selected = v.aktiv == "app", onClick = { onWahl(true) }, label = { Text(I18n.t("gv.app")) }, colors = cyanChipColors())
        }
        if (v.netz == "app") {
            Text(I18n.t("gv.hint"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(I18n.t("gv.why"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary,
                modifier = Modifier.clickable { runCatching { uri.openUri("https://pumpfoil.org/nerd-analysen-9") } }.padding(vertical = 4.dp))
        }
    }
}

/**
 * Anfang/Ende EINES Laufs kuerzen (Web LaufKuerzen.tsx): der abgeschnittene Rand wird ein aussortierter Bereich und laesst sich im Kasten
 * ueber der Lauf-Tabelle wieder aufnehmen. Verlaengern geht bewusst nicht.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LaufKuerzenDialog(sessionId: Int, nr: Int, vonMs: Long, bisMs: Long, zeiten: List<Long>, speeds: List<Double>, hr: List<Int?>,
                      onClose: () -> Unit, onSaved: (SessionDetail) -> Unit) {
    val rand = 30_000L
    val scope = rememberCoroutineScope()
    var start by remember { mutableStateOf(vonMs) }
    var ende by remember { mutableStateOf(bisMs) }
    var busy by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf(false) }
    val geaendert = start > vonMs || ende < bisMs
    val idx = remember(zeiten) { zeiten.indices.filter { zeiten[it] in (vonMs - rand)..(bisMs + rand) } }
    val vMax = maxOf(5.0, idx.maxOfOrNull { (speeds.getOrNull(it) ?: 0.0) * 3.6 } ?: 5.0)
    val puls = idx.mapNotNull { i -> hr.getOrNull(i)?.takeIf { it > 0 } }
    fun rel(ms: Long): String { val x = ((ms - vonMs) / 1000.0).roundToInt(); return (if (x < 0) "−" else if (x > 0) "+" else "") + mmss(abs(x)) }
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    AlertDialog(
        onDismissRequest = { if (!busy) onClose() },
        title = { Text(I18n.t("sd.trimRunTitle").replace("{n}", "$nr")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Text(I18n.t("sd.trimRunHint"), style = MaterialTheme.typography.bodyMedium)
                Canvas(Modifier.fillMaxWidth().padding(top = 8.dp).height(110.dp).clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))) {
                    val t0 = vonMs - rand; val t1 = bisMs + rand
                    fun x(t: Long) = ((t - t0).toFloat() / (t1 - t0)) * size.width
                    drawRect(Color(0x66475569), Offset.Zero, androidx.compose.ui.geometry.Size(x(start), size.height))
                    drawRect(Color(0x66475569), Offset(x(ende), 0f), androidx.compose.ui.geometry.Size(size.width - x(ende), size.height))
                    listOf(vonMs, bisMs).forEach { drawLine(grau, Offset(x(it), 0f), Offset(x(it), size.height), 1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 8f))) }
                    // Luecken unterbrechen die Linie (keine Null zeichnen, wo nichts gemessen ist)
                    fun linie(farbe: Color, breite: Float, y: (Int) -> Float?) {
                        val pfad = Path(); var offen = false; var letzt = Long.MIN_VALUE / 2
                        for (i in idx) {
                            val v = y(i)
                            if (v == null || zeiten[i] - letzt > 5000) offen = false
                            if (v != null) { if (offen) pfad.lineTo(x(zeiten[i]), v) else pfad.moveTo(x(zeiten[i]), v); offen = true }
                            letzt = zeiten[i]
                        }
                        drawPath(pfad, farbe, style = Stroke(breite))
                    }
                    val h = size.height; val u = 4.dp.toPx()
                    if (puls.isNotEmpty()) { val lo = puls.min() - 5; val hi = puls.max() + 5
                        linie(Color(0xFFF43F5E), 1.2.dp.toPx()) { i -> hr.getOrNull(i)?.takeIf { it > 0 }?.let { h - (it - lo).toFloat() / (hi - lo) * (h - 2 * u) - u } } }
                    linie(Color(0xFF22D3EE), 1.8.dp.toPx()) { i -> speeds.getOrNull(i)?.takeIf { it.isFinite() }?.let { h - (it * 3.6 / vMax).toFloat() * (h - 2 * u) - u } }
                    listOf(start, ende).forEach { drawLine(Color(0xFFF59E0B), Offset(x(it), 0f), Offset(x(it), h), 2.dp.toPx()) }
                }
                Text("━ km/h (max ${vMax.roundToInt()})  " + (if (puls.isNotEmpty()) "━ bpm" else I18n.t("sd.trimRunNoHr")) + "  " + I18n.t("sd.trimRunContext"),
                    style = MaterialTheme.typography.bodySmall, color = grau, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
                @Composable
                fun Regler(titel: String, wert: Long, setz: (Long) -> Unit) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("$titel: ${rel(wert)}", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                        TextButton(onClick = { setz(wert - 1000) }) { Text("−1 s") }
                        TextButton(onClick = { setz(wert + 1000) }) { Text("+1 s") }
                    }
                    Slider(value = (wert - vonMs).toFloat(), valueRange = 0f..(bisMs - vonMs).coerceAtLeast(1L).toFloat(),
                        onValueChange = { setz(vonMs + (it / 1000f).roundToInt() * 1000L) })
                }
                Regler(I18n.t("sd.trimRunStart"), start) { start = it.coerceIn(vonMs, maxOf(vonMs, ende - 5000)) }
                Regler(I18n.t("sd.trimRunEnd"), ende) { ende = it.coerceIn(minOf(bisMs, start + 5000), bisMs) }
                if (geaendert) TextButton(onClick = { start = vonMs; ende = bisMs }) { Text(I18n.t("sd.trimRunReset")) }
                if (fehler) Text(I18n.t("sd.excludeFail"), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
            }
        },
        confirmButton = { TextButton(enabled = geaendert && !busy, onClick = {
            busy = true; fehler = false
            scope.launch {
                try {
                    var neu: SessionDetail? = null
                    if (start > vonMs) neu = Api.excludeRange(sessionId, vonMs, start)
                    if (ende < bisMs) neu = Api.excludeRange(sessionId, ende, bisMs)
                    onClose(); neu?.let(onSaved)
                } catch (_: Exception) { fehler = true }
                busy = false
            }
        }) { Text(I18n.t("sd.trimRunApply")) } },
        dismissButton = { TextButton(enabled = !busy, onClick = onClose) { Text(I18n.t("common.cancel")) } },
    )
}
