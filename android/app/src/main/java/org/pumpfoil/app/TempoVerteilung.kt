package org.pumpfoil.app

import android.content.Context
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.launch
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.material.icons.filled.StarBorder
import kotlinx.serialization.SerialName
import kotlinx.serialization.json.add
import kotlinx.serialization.json.put
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.doubleOrNull
import java.util.Locale

/*
 * Tempo-Verteilung (Web 7cbc6abf6 + bc91dd51d, Jan 24.11.2026, docs/TEMPO-VERTEILUNG.md): Anteil der Zeit auf dem Foil je
 * km/h-Stufe. Port von web TempoVerteilung.tsx (Diagramm), TempoBereich.tsx (Home › Stats › Tempo), SessionTempo.tsx +
 * lib/tempoHist.ts (Session-Details, im Geraet aus den schon geladenen Daten gerechnet).
 *
 * * Balken = Hauptreihe; unten dunkler der Anteil in ERKANNTEN Gleitphasen (pg-1, findet etwa die Haelfte — der Hinweis
 *   darunter sagt das). Hochgerechnet je Stufe ueber die Laeufe, fuer die Gleiten bekannt ist (`g_basis`).
 * * Stufenlinien = Vergleiche (anderes Foil, Community, ganze Session) — im Stats-Reiter beliebig viele (Web 5476d6b86,
 *   Jan 04.12.2026: „mit einem + icon beliebig viele weitere foils hinzufuegen … jeweils in einer weiteren farbe"), Farbe je
 *   Reihe fest (`farbe`).
 * * Band oben: 10./50./90. Perzentil — der „nutzbare Bereich".
 * Nur Anteile, keine Sekunden-Achse: so lassen sich Reihen mit ganz verschiedener Fahrzeit vergleichen.
 */

@Serializable
data class TempoAuswahl(val id: Int, val label: String = "", val s: Double = 0.0)

/** GET /api/tempo/eigen — Sekunden je Stufe (`breite_kmh`), dazu die Foils/Spots mit Fahrzeit im Zeitraum. */
@Serializable
data class TempoEigen(
    @SerialName("breite_kmh") val breiteKmh: Double = TEMPO_BREITE_KMH,
    val a: List<Double> = emptyList(),
    val g: List<Double>? = null,
    @SerialName("g_basis") val gBasis: List<Double>? = null,
    val sessions: Int = 0,
    val unvollstaendig: Int = 0,
    val foils: List<TempoAuswahl> = emptyList(),
    val spots: List<TempoAuswahl> = emptyList(),
    // eigene Sportarten mit Sessions (01.12.2026) — fuer den Sportart-Filter; fehlt bei aelteren Servern
    val sportarten: List<String> = emptyList(),
    // "fahrt" = ganze Fahrt in Bewegung (Sportarten mit Gesamtzahl vorn, Web 6922bdea7); dann kein Vergleich mit allen Fahrern
    val art: String = "foil",
)

/** GET /api/tempo/foils — Foil mit Community-Vergleich (Name + Fahrerzahl), fuer die Suche „Alle Fahrer auf …". */
@Serializable
data class TempoFoilEintrag(val id: Int, val label: String = "", val fahrer: Int = 0)

/**
 * Markierte Vergleichs-Foils (Web c0911883, 01.12.2026; Wunsch eines Nutzers): Stern je Foil in der Suche, markierte stehen
 * direkt im Vergleichsmenue als „Alle Fahrer auf …". Gespeichert in den Einstellungen (`tempo_merk_foils`, max 20), damit
 * sie auf allen Geraeten gelten; ein gemeinsamer Stand fuer Home › Stats › Tempo und Session-Tempo.
 */
internal object TempoMerk {
    var stand by mutableStateOf<List<Int>?>(null)
        private set

    suspend fun laden() {
        if (stand != null) return
        stand = try {
            (Api.settings()["tempo_merk_foils"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.content?.toIntOrNull() } ?: emptyList()
        } catch (_: Exception) { null }
    }

    /** Umschalten und speichern; schlaegt das Speichern fehl, gilt wieder der alte Stand. */
    fun umschalten(scope: kotlinx.coroutines.CoroutineScope, id: Int) {
        val alt = stand.orEmpty()
        val neu = if (id in alt) alt - id else (alt + id).take(20)
        stand = neu
        scope.launch {
            try {
                Api.saveSettings(kotlinx.serialization.json.buildJsonObject {
                    put("tempo_merk_foils", kotlinx.serialization.json.buildJsonArray { neu.forEach { add(JsonPrimitive(it)) } })
                })
            } catch (_: Exception) { stand = alt }
        }
    }
}

/** Markierte Foils, fuer die es in dieser Sportart den Vergleich gibt (/api/tempo/foils). */
@Composable
internal fun rememberTempoMerkFoils(sport: String): List<TempoFoilEintrag> {
    LaunchedEffect(Unit) { TempoMerk.laden() }
    val merk = TempoMerk.stand.orEmpty()
    var liste by remember { mutableStateOf<List<TempoFoilEintrag>>(emptyList()) }
    LaunchedEffect(sport, merk.isNotEmpty()) {
        liste = if (merk.isEmpty()) emptyList() else try { Api.tempoFoils(sport) } catch (_: Exception) { emptyList() }
    }
    return liste.filter { it.id in merk }
}

/**
 * Knopf „Anderes Foil suchen" (web TempoFoilSuche.tsx, 01.12.2026): Suche im Popup ueber die Foils mit genug Fahrern in der
 * Sportart, Wortstellung egal (gearMatches). Das Popup schliesst erst mit der Wahl oder mit Abbrechen.
 */
@Composable
internal fun TempoFoilSuche(sport: String, ohne: Int?, onWahl: (TempoFoilEintrag) -> Unit) {
    var offen by remember { mutableStateOf(false) }
    var liste by remember { mutableStateOf<List<TempoFoilEintrag>?>(null) }
    var q by remember { mutableStateOf("") }
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    LaunchedEffect(Unit) { TempoMerk.laden() }
    val merk = TempoMerk.stand.orEmpty()
    LaunchedEffect(sport, offen) {
        if (!offen) return@LaunchedEffect
        liste = null
        liste = try { Api.tempoFoils(sport) } catch (_: Exception) { emptyList() }
    }
    androidx.compose.material3.OutlinedButton(onClick = { q = ""; offen = true }) { Text(I18n.t("tempo.searchOther")) }
    if (!offen) return
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    androidx.compose.material3.AlertDialog(
        onDismissRequest = { offen = false },
        properties = androidx.compose.ui.window.DialogProperties(dismissOnClickOutside = false),
        title = { Text(I18n.t("tempo.searchOther")) },
        text = {
            Column {
                androidx.compose.material3.OutlinedTextField(value = q, onValueChange = { q = it }, singleLine = true,
                    placeholder = { Text(I18n.t("tempo.searchFoil")) }, modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(autoCorrect = false))
                Spacer(Modifier.height(8.dp))
                val l = liste
                val passend = l.orEmpty().filter { it.id != ohne && gearMatches(it.label, q) }
                when {
                    l == null -> Text("…", style = MaterialTheme.typography.bodySmall, color = grau)
                    passend.isEmpty() -> Text(I18n.t("tempo.noFoilMatch"), style = MaterialTheme.typography.bodySmall, color = grau)
                    else -> androidx.compose.foundation.lazy.LazyColumn(Modifier.heightIn(max = 360.dp)) {
                        items(passend.take(50).size) { i ->
                            val f = passend[i]
                            Row(Modifier.fillMaxWidth().clickable { onWahl(f); offen = false }.padding(vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically) {
                                Text(f.label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, maxLines = 1,
                                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                                Spacer(Modifier.width(8.dp))
                                Text(I18n.t("tempo.riders").replace("{n}", "${f.fahrer}"), style = MaterialTheme.typography.bodySmall, color = grau)
                                val an = f.id in merk
                                androidx.compose.material3.IconButton(onClick = { TempoMerk.umschalten(scope, f.id) },
                                    modifier = Modifier.size(36.dp)) {
                                    androidx.compose.material3.Icon(
                                        if (an) androidx.compose.material.icons.Icons.Filled.Star else androidx.compose.material.icons.Icons.Filled.StarBorder,
                                        contentDescription = I18n.t(if (an) "tempo.unstar" else "tempo.star"),
                                        tint = if (an) Color(0xFFF59E0B) else grau, modifier = Modifier.size(20.dp))
                                }
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(onClick = { offen = false }) { Text(I18n.t("common.close")) } },
    )
}

/** GET /api/tempo/foil/{id} — alle Fahrer auf einem Foil, Promille, erst ab `min_fahrer` (`genug`). */
@Serializable
data class TempoFoil(
    @SerialName("breite_kmh") val breiteKmh: Double = TEMPO_BREITE_KMH,
    val fahrer: Int = 0,
    val sessions: Int = 0,
    @SerialName("min_fahrer") val minFahrer: Int = 3,
    val genug: Boolean = false,
    val a: List<Double>? = null,
    val g: List<Double>? = null,
    @SerialName("g_basis") val gBasis: List<Double>? = null,
)

/** Eine Reihe fuers Diagramm (Sekunden oder Anteile — gezeigt werden immer Anteile); `farbe` nur bei Vergleichen. */
data class TempoReihe(val a: List<Double>, val g: List<Double>? = null, val gBasis: List<Double>? = null, val label: String = "",
                      val farbe: Color? = null)

const val TEMPO_BREITE_KMH = 0.5
const val TEMPO_STUFEN = 80

private val FARBE = Color(0xFF22D3EE)        // Marke (cyan-400)
private val FARBE_GLEIT = Color(0xFF0891B2)  // cyan-600: Teil des Ganzen, gleicher Farbton dunkler
/** Vergleichsfarben in fester Reihenfolge (nie Cyan, das ist die Hauptreihe); ab der siebten gestrichelt (Web VGL_FARBEN). */
internal val VGL_FARBEN = listOf(Color(0xFFF59E0B), Color(0xFFA78BFA), Color(0xFFFB7185), Color(0xFFA3E635), Color(0xFFE879F9),
    Color(0xFFE2E8F0))
private fun gestrichelt(i: Int) = (i / VGL_FARBEN.size) % 2 == 1

private fun stufe(v: Double) = Math.floor(v * 3.6 / TEMPO_BREITE_KMH).toInt().coerceIn(0, TEMPO_STUFEN - 1)

/**
 * Tempo-Verteilung aus Laeufen und 1-s-Tempo — DIESELBE Regel wie server analysis/tempo_hist.py (und web lib/tempoHist.ts),
 * damit Session und Stats-Reiter dieselben Zahlen zeigen: nur Punkte innerhalb der Laeufe, halboffen [i_start, i_end);
 * jeder Punkt zaehlt duration_s / (i_end - i_start) Sekunden (GPS hat Loecher, Index ist nicht Sekunde); Gleiten nur aus
 * pg-1 (`pg_glides`, wo `pg_pumps` gesetzt ist).
 */
fun tempoHistLokal(segments: List<Segment>, speeds1: List<Double?>): TempoReihe {
    val a = DoubleArray(TEMPO_STUFEN)
    val g = DoubleArray(TEMPO_STUFEN)
    val gb = DoubleArray(TEMPO_STUFEN)
    var mitGleiten = false
    val n = speeds1.size
    for (sg in segments) {
        val i = sg.iStart
        val j0 = sg.iEnd
        if (j0 <= i || i >= n || i < 0) continue
        val j = minOf(j0, n - 1)
        if (j <= i) continue
        val w = sg.durationS / (j - i)
        val glidesRoh = sg.pgGlides as? JsonArray
        val pg = sg.pgPumps != null && glidesRoh != null
        val gleit = HashSet<Int>()
        if (pg) {
            mitGleiten = true
            glidesRoh!!.forEach { gl ->
                val arr = gl as? JsonArray ?: return@forEach
                val x = (arr.getOrNull(0) as? JsonPrimitive)?.doubleOrNull
                val y = (arr.getOrNull(1) as? JsonPrimitive)?.doubleOrNull
                if (x != null && y != null && x.isFinite() && y.isFinite()) {
                    var k = x
                    while (k < y) { gleit.add(k.toInt()); k += 1.0 }
                }
            }
        }
        for (k in i until j) {
            val v = speeds1[k] ?: continue
            val b = stufe(v)
            a[b] += w
            if (pg) gb[b] += w
            if (k in gleit) g[b] += w
        }
    }
    return TempoReihe(a.toList(), if (mitGleiten) g.toList() else null, if (mitGleiten) gb.toList() else null)
}

/** 1-s-Tempo aus dem Track (properties.speeds["1"], sonst speeds_mps) MIT Luecken — parseTrack macht daraus 0,0. */
internal fun speeds1MitLuecken(trackGeojson: JsonElement?): List<Double?> = try {
    val props = (trackGeojson as? JsonObject)?.get("properties") as? JsonObject
    val arr = ((props?.get("speeds") as? JsonObject)?.get("1") as? JsonArray) ?: (props?.get("speeds_mps") as? JsonArray)
    arr?.map { if (it is JsonNull) null else (it as? JsonPrimitive)?.doubleOrNull } ?: emptyList()
} catch (_: Exception) { emptyList() }

/** Stufen auf `faktor` zusammenfassen (0,5 -> 1 km/h). */
private fun buendeln(xs: List<Double>?, faktor: Int): List<Double> = xs?.chunked(faktor) { it.sum() } ?: emptyList()

private fun perzentil(anteile: List<Double>, p: Double, breite: Double): Double {
    var s = 0.0
    for (k in anteile.indices) {
        if (s + anteile[k] >= p) return (k + (if (anteile[k] > 0) (p - s) / anteile[k] else 0.0)) * breite
        s += anteile[k]
    }
    return anteile.size * breite
}

private fun fmtMin(s: Double) = when {
    s >= 3600 -> String.format(Locale.ROOT, "%.1f h", s / 3600)
    s >= 60 -> "${Math.round(s / 60)} min"
    else -> "${Math.round(s)} s"
}
private fun kmhText(v: Double) = if (v == Math.floor(v)) "${v.toLong()}" else String.format(Locale.ROOT, "%.1f", v)
private fun pct(v: Double) = String.format(Locale.ROOT, if (v < 0.1) "%.1f %%" else "%.0f %%", v * 100)

/** Eine Vergleichsreihe, fertig gerechnet: Anteile je Stufe, Farbe, gestrichelt ab der siebten. */
private class VglReihe(val label: String, val farbe: Color, val an: List<Double>, val strich: Boolean)

private class TempoDaten(val br: Double, val ah: List<Double>, val anH: List<Double>, val vgls: List<VglReihe>, val anG: List<Double>?,
                         val lo: Int, val hi: Int, val yMax: Double, val sumH: Double, val p: List<Double>)

private fun rechnen(haupt: TempoReihe, vergleiche: List<TempoReihe>, breiteKmh: Double, sekunden: Boolean): TempoDaten {
    val sumH = haupt.a.sum()
    val mitVgl = vergleiche.filter { it.a.isNotEmpty() }
    // Feiner (0,5 km/h) erst ab 2 h Fahrzeit und ohne Vergleich, sonst wird die Kurve zackig und zwei Reihen lassen
    // sich schlecht nebeneinander lesen. Anteile statt Sekunden ab hier.
    val faktor = if (sekunden && sumH >= 7200 && mitVgl.isEmpty()) 1 else maxOf(1, Math.round(1 / breiteKmh).toInt())
    val br = breiteKmh * faktor
    val ah = buendeln(haupt.a, faktor)
    val gh = buendeln(haupt.g, faktor)
    val gb = buendeln(haupt.gBasis, faktor)
    val anH = ah.map { if (sumH > 0) it / sumH else 0.0 }
    // Farbe folgt der Reihe (gesetzt vom Aufrufer), sonst nach Stelle; leere Reihen fallen weg
    val vgls = mitVgl.mapIndexed { i, v ->
        val av = buendeln(v.a, faktor); val sv = av.sum()
        VglReihe(v.label, v.farbe ?: VGL_FARBEN[i % VGL_FARBEN.size], av.map { if (sv > 0) it / sv else 0.0 }, gestrichelt(i))
    }.filter { r -> r.an.any { it > 0 } }
    // Gleit-Anteil je Stufe: Verhaeltnis aus den Laeufen mit pg-1, auf die ganze Stufe hochgerechnet.
    val anG = if (gh.isNotEmpty() && gb.any { it > 0 })
        anH.mapIndexed { k, x -> val b = gb.getOrElse(k) { 0.0 }; if (b > 0) x * minOf(gh.getOrElse(k) { 0.0 } / b, 1.0) else 0.0 } else null
    // Bereich: Ausreisser (GPS-Spruenge) abschneiden — 0,2 % an jedem Ende, ueber alle Reihen.
    fun grenze(an: List<Double>): Pair<Int, Int> {
        var s = 0.0; var lo = 0; var hi = an.size - 1
        for (k in an.indices) { s += an[k]; if (s > 0.002) { lo = k; break } }
        s = 0.0
        for (k in an.indices.reversed()) { s += an[k]; if (s > 0.002) { hi = k; break } }
        return lo to hi
    }
    val gs = listOf(grenze(anH)) + vgls.map { grenze(it.an) }
    val lo = maxOf(0, gs.minOf { it.first } - 1)
    val hi = minOf(anH.size - 1, gs.maxOf { it.second } + 1)
    val ausschnitt = (lo..hi).flatMap { k -> listOfNotNull(anH.getOrNull(k)) + vgls.mapNotNull { it.an.getOrNull(k) } }
    val yMax = maxOf(ausschnitt.maxOrNull() ?: 0.0, 0.001)
    return TempoDaten(br, ah, anH, vgls, anG, lo, hi, yMax, sumH, listOf(0.1, 0.5, 0.9).map { perzentil(anH, it, br) })
}

/** Das Diagramm (web TempoVerteilung.tsx): Legende, Balken, Tipp zeigt die Stufe, Bereich, Tabelle zum Aufklappen. */
@Composable
fun TempoVerteilung(haupt: TempoReihe, vergleiche: List<TempoReihe>, breiteKmh: Double, sekunden: Boolean = true) {
    val d = remember(haupt, vergleiche, breiteKmh, sekunden) { rechnen(haupt, vergleiche, breiteKmh, sekunden) }
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    var hover by remember(d) { mutableStateOf<Int?>(null) }
    var tabelle by rememberSaveable { mutableStateOf(false) }
    if (d.sumH <= 0 || d.hi < d.lo) {
        Text(I18n.t("tempo.empty"), style = MaterialTheme.typography.bodySmall, color = grau)
        return
    }
    Column {
        // Legende nur, wenn es mehr als eine Farbe gibt
        if (d.anG != null || d.vgls.isNotEmpty()) {
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(bottom = 4.dp),
                verticalAlignment = Alignment.CenterVertically) {
                LegendeEintrag(FARBE, haupt.label, balken = true)
                if (d.anG != null) LegendeEintrag(FARBE_GLEIT, I18n.t("tempo.glideShare"), balken = true)
                d.vgls.forEach { LegendeEintrag(it.farbe, it.label, balken = false) }
            }
        }
        val messer = rememberTextMeasurer()
        val linie = MaterialTheme.colorScheme.outlineVariant
        val achse = MaterialTheme.colorScheme.outline
        val band = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.45f)
        val median = MaterialTheme.colorScheme.onSurface
        val hoverFarbe = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.10f)
        val schrift = TextStyle(fontSize = 10.sp, color = grau)
        val n = d.hi - d.lo + 1
        // y-Achse: glatter Hoechstwert in Prozent
        val schritt = listOf(1, 2, 5, 10, 20, 25, 50).firstOrNull { d.yMax * 100 / it <= 5 } ?: 50
        val yTop = Math.ceil(d.yMax * 100 / schritt) * schritt / 100
        val xSchritt = if (n * d.br > 24) 5 else if (n * d.br > 10) 2 else 1
        val aria = I18n.t("tempo.aria").replace("{p10}", kmhText(d.p[0])).replace("{p50}", kmhText(d.p[1])).replace("{p90}", kmhText(d.p[2]))
        Canvas(Modifier.fillMaxWidth().height(200.dp).semantics { contentDescription = aria }
            .pointerInput(d) {
                detectTapGestures { pos ->
                    val l = 34.dp.toPx(); val r = 8.dp.toPx()
                    val bw = (size.width - l - r) / n
                    val i = Math.floor(((pos.x - l) / bw).toDouble()).toInt()
                    hover = if (i in 0 until n) (if (hover == d.lo + i) null else d.lo + i) else null
                }
            }) {
            val L = 34.dp.toPx(); val R = 8.dp.toPx(); val T = 26.dp.toPx(); val B = 22.dp.toPx()
            val W = size.width; val H = size.height
            val bw = (W - L - R) / n
            fun x(kmh: Double) = (L + ((kmh / d.br) - d.lo) * bw).toFloat()
            fun y(v: Double) = (H - B - (v / yTop) * (H - T - B)).toFloat()
            // Gitter + y-Beschriftung (Prozent)
            var v = 0.0
            while (v <= yTop + 1e-9) {
                drawLine(linie, Offset(L, y(v)), Offset(W - R, y(v)), 1f)
                val t = messer.measure("${Math.round(v * 100)}", schrift)
                drawText(t, topLeft = Offset(L - 4.dp.toPx() - t.size.width, y(v) - t.size.height / 2f))
                v += schritt / 100.0
            }
            val prozent = messer.measure("%", schrift)
            drawText(prozent, topLeft = Offset(L - 4.dp.toPx() - prozent.size.width, T - 10.dp.toPx() - prozent.size.height))
            // Nutzbarer Bereich: 10.–90. Perzentil als Band oben, Median als Strich
            drawRoundRect(band, Offset(x(d.p[0]), T - 16.dp.toPx()), Size(maxOf(x(d.p[2]) - x(d.p[0]), 1f), 4.dp.toPx()),
                CornerRadius(2.dp.toPx()))
            drawLine(median, Offset(x(d.p[1]), T - 19.dp.toPx()), Offset(x(d.p[1]), T - 9.dp.toPx()), 2.dp.toPx())
            // Tipp: Stufe hinterlegen statt die anderen abzudunkeln — abgedunkeltes Cyan saehe aus wie der Gleit-Anteil.
            hover?.let { hk -> drawRect(hoverFarbe, Offset(L + (hk - d.lo) * bw, T), Size(bw, H - T - B)) }
            val luecke = if (bw > 4f) 1.dp.toPx().coerceAtMost(bw / 4) else 0f
            for (k in d.lo..d.hi) {
                val vk = d.anH.getOrElse(k) { 0.0 }
                val x0 = L + (k - d.lo) * bw + luecke
                val w = maxOf(bw - 2 * luecke, 1f)
                if (vk > 0) {
                    val r = minOf(3.dp.toPx(), w / 2)
                    val pfad = Path().apply {
                        addRoundRect(RoundRect(Rect(x0, y(vk), x0 + w, y(0.0)), topLeft = CornerRadius(r), topRight = CornerRadius(r)))
                    }
                    drawPath(pfad, FARBE)
                }
                val gk = d.anG?.getOrElse(k) { 0.0 } ?: 0.0
                if (gk > 0) {
                    val oben = y(gk) + (if (vk - gk > 0.0005) 1f else 0f)
                    drawRect(FARBE_GLEIT, Offset(x0, oben), Size(w, maxOf(y(0.0) - oben, 0f)))
                }
            }
            // Vergleiche als Stufenlinien ueber den Balken (ab der siebten gestrichelt)
            d.vgls.forEach { r ->
                val pfad = Path()
                for (k in d.lo..d.hi) {
                    val x0 = L + (k - d.lo) * bw
                    val yy = y(r.an.getOrElse(k) { 0.0 })
                    if (k == d.lo) pfad.moveTo(x0, yy) else pfad.lineTo(x0, yy)
                    pfad.lineTo(x0 + bw, yy)
                }
                drawPath(pfad, r.farbe, style = Stroke(width = 2.dp.toPx(), join = StrokeJoin.Round,
                    pathEffect = if (r.strich) PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())) else null))
            }
            drawLine(achse, Offset(L, y(0.0)), Offset(W - R, y(0.0)), 1f)
            // x-Beschriftung (km/h)
            var tv = Math.ceil(d.lo * d.br / xSchritt) * xSchritt
            while (tv <= (d.hi + 1) * d.br + 1e-9) {
                val t = messer.measure(kmhText(tv), schrift)
                drawText(t, topLeft = Offset(x(tv) - t.size.width / 2f, H - B + 3.dp.toPx()))
                tv += xSchritt
            }
            val einheit = messer.measure("km/h", schrift)
            drawText(einheit, topLeft = Offset(W - R - einheit.size.width, H - einheit.size.height))
        }
        // Angetippte Stufe (statt der schwebenden Box im Web)
        hover?.let { hk ->
            Column(Modifier.fillMaxWidth().padding(top = 4.dp).clip(RoundedCornerShape(8.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 8.dp, vertical = 4.dp)) {
                Text("${kmhText(hk * d.br)}–${kmhText((hk + 1) * d.br)} km/h", style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold)
                Text("${haupt.label}: ${pct(d.anH[hk])}" + (if (sekunden) " · ${fmtMin(d.ah[hk])}" else ""),
                    style = MaterialTheme.typography.labelSmall)
                d.anG?.let { Text("${I18n.t("tempo.glideShare")}: ${pct(it[hk])}", style = MaterialTheme.typography.labelSmall) }
                d.vgls.forEach { r ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(width = 12.dp, height = 2.dp).background(r.farbe))
                        Spacer(Modifier.width(4.dp))
                        Text("${r.label}: ${pct(r.an.getOrElse(hk) { 0.0 })}", style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(I18n.t("tempo.range").replace("{p10}", kmhText(d.p[0])).replace("{p50}", kmhText(d.p[1]))
                .replace("{p90}", kmhText(d.p[2])) + (if (sekunden) " · ${fmtMin(d.sumH)}" else ""),
                style = MaterialTheme.typography.bodySmall, color = grau, modifier = Modifier.weight(1f))
            TextButton(onClick = { tabelle = !tabelle }) {
                Text(I18n.t(if (tabelle) "tempo.hideTable" else "tempo.showTable"), style = MaterialTheme.typography.bodySmall)
            }
        }
        if (tabelle) {
            val kopf = MaterialTheme.typography.labelSmall
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f)).padding(horizontal = 8.dp, vertical = 4.dp)) {
                Row(Modifier.fillMaxWidth()) {
                    Text("km/h", style = kopf, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
                    Text(haupt.label, style = kopf, fontWeight = FontWeight.Medium, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
                    if (d.anG != null) Text(I18n.t("tempo.glideShare"), style = kopf, fontWeight = FontWeight.Medium,
                        textAlign = TextAlign.End, modifier = Modifier.weight(1f))
                    d.vgls.forEach { r -> Text(r.label, style = kopf, fontWeight = FontWeight.Medium, textAlign = TextAlign.End,
                        modifier = Modifier.weight(1f), maxLines = 2, color = r.farbe) }
                }
                for (k in d.lo..d.hi) {
                    Row(Modifier.fillMaxWidth().padding(vertical = 1.dp)) {
                        Text("${kmhText(k * d.br)}–${kmhText((k + 1) * d.br)}", style = kopf, color = grau, modifier = Modifier.weight(1f))
                        Text(pct(d.anH[k]), style = kopf, textAlign = TextAlign.End, modifier = Modifier.weight(1f))
                        d.anG?.let { Text(pct(it[k]), style = kopf, textAlign = TextAlign.End, modifier = Modifier.weight(1f)) }
                        d.vgls.forEach { r -> Text(pct(r.an.getOrElse(k) { 0.0 }), style = kopf, textAlign = TextAlign.End, modifier = Modifier.weight(1f)) }
                    }
                }
            }
        }
        if (d.anG != null) Text(I18n.t("tempo.glideHint"), style = MaterialTheme.typography.bodySmall, color = grau,
            modifier = Modifier.padding(top = 4.dp))
    }
}

@Composable
private fun LegendeEintrag(farbe: Color, text: String, balken: Boolean) {
    Row(Modifier.padding(end = 14.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(width = if (balken) 12.dp else 16.dp, height = if (balken) 12.dp else 2.dp)
            .clip(RoundedCornerShape(2.dp)).background(farbe))
        Spacer(Modifier.width(6.dp))
        Text(text, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
    }
}

// Zeitraeume wie web PERIODS (pages/Home.tsx)
private val TEMPO_ZEITRAEUME = listOf(
    "today" to "period.today", "yesterday" to "period.yesterday", "10d" to "period.10d", "30d" to "period.30d",
    "365d" to "period.365d", "all" to "period.all")

/** Kleine Beschriftung ueber einem Auswahlfeld (das Web hat sie nur als aria-label; hier sieht man sonst nicht, was es ist). */
@Composable
private fun Feld(label: String, modifier: Modifier, inhalt: @Composable () -> Unit) {
    Column(modifier) {
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        inhalt()
    }
}

/** Eine Vergleichszeile im Stats-Reiter (Web 5476d6b86): `farbe` = Index in VGL_FARBEN, bleibt bei der Zeile. */
private data class TempoSlot(val id: Int, val farbe: Int, val vgl: String = "", val andereId: Int? = null, val andereLabel: String = "")

// Vergleichszeilen ueber Drehen/Prozesswechsel retten (wie vorher der eine Vergleich per rememberSaveable)
private val TempoSlotsSaver = listSaver<androidx.compose.runtime.snapshots.SnapshotStateList<TempoSlot>, Any>(
    save = { l -> l.flatMap { listOf(it.id, it.farbe, it.vgl, it.andereId ?: -1, it.andereLabel) } },
    restore = { flach -> mutableStateListOf<TempoSlot>().apply {
        flach.chunked(5).forEach { (id, f, v, a, l) -> add(TempoSlot(id as Int, f as Int, v as String, (a as Int).takeIf { it >= 0 }, l as String)) }
    } })

/**
 * Eine Vergleichszeile (Web VergleichZeile, Jan 04.12.2026: „mit einem + icon beliebig viele weitere foils hinzufuegen …
 * jeweils in einer weiteren farbe"): Farbstrich, Auswahl, Suche, ggf. Entfernen; holt ihre Reihe selbst und meldet sie nach
 * oben (`onReihe`, null = keine).
 */
@Composable
private fun TempoVergleichZeile(slot: TempoSlot, sport: String, period: String, spotId: Int?, foilId: Int?, d: TempoEigen?,
                                merkFoils: List<TempoFoilEintrag>, onAendern: (TempoSlot) -> Unit,
                                onReihe: (Int, TempoReihe?) -> Unit, onEntfernen: (() -> Unit)?) {
    var vInfo by remember(slot.id) { mutableStateOf<TempoFoil?>(null) }
    val fahrt = d?.art == "fahrt"   // Werte aller Fahrer sind On-Foil-Sekunden -> nicht vergleichbar
    val farbe = VGL_FARBEN[slot.farbe % VGL_FARBEN.size]
    val (vgl, andereId, andereLabel) = Triple(slot.vgl, slot.andereId, slot.andereLabel)
    LaunchedEffect(vgl, period, spotId, foilId, sport, andereId, d?.foils?.size) {
        onReihe(slot.id, null); vInfo = null
        fun setze(a: List<Double>, label: String) = onReihe(slot.id, TempoReihe(a, label = label, farbe = farbe))
        if (vgl.startsWith("foil:")) {
            val id = vgl.drop(5).toIntOrNull() ?: return@LaunchedEffect
            val label = d?.foils?.firstOrNull { it.id == id }?.label ?: ""
            try { setze(Api.tempoEigen(period = period, foilId = id, spotId = spotId, sport = sport).a, label) } catch (_: Exception) {}
        } else if (vgl == "community" && foilId != null) {
            try {
                val r = Api.tempoFoil(foilId, sport)
                vInfo = r
                if (r.genug && r.a != null) setze(r.a, I18n.t("tempo.community").replace("{n}", "${r.fahrer}"))
            } catch (_: Exception) {}
        } else if (vgl == "andere" && andereId != null) {
            try {
                val r = Api.tempoFoil(andereId, sport)
                vInfo = r
                if (r.genug && r.a != null) setze(r.a, I18n.t("tempo.communityOn").replace("{foil}", andereLabel).replace("{n}", "${r.fahrer}"))
            } catch (_: Exception) {}
        }
    }
    // Vergleich mit dem gerade gewaehlten Foil selbst ergibt nichts -> zuruecksetzen
    LaunchedEffect(foilId, vgl) { if (vgl == "foil:$foilId" || (vgl == "community" && foilId == null)) onAendern(slot.copy(vgl = "")) }

    Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(width = 16.dp, height = 3.dp).background(farbe))
        Box(Modifier.weight(1f)) {
            Dropdown(listOf("" to "—") +
                (if (foilId != null && !fahrt) listOf("community" to I18n.t("tempo.compareCommunity")) else emptyList()) +
                (if (andereId != null && !fahrt) listOf("andere" to I18n.t("tempo.communityOnKurz").replace("{foil}", andereLabel)) else emptyList()) +
                merkFoils.filter { !fahrt && it.id != foilId && it.id != andereId }
                    .map { "merk:${it.id}" to "★ " + I18n.t("tempo.communityOnKurz").replace("{foil}", it.label) } +
                d?.foils.orEmpty().filter { it.id != foilId }.map { "foil:${it.id}" to it.label },
                vgl, { v ->
                    val m = if (v.startsWith("merk:")) merkFoils.firstOrNull { "merk:${it.id}" == v } else null
                    onAendern(if (m != null) slot.copy(andereId = m.id, andereLabel = m.label, vgl = "andere") else slot.copy(vgl = v))
                })
        }
        if (!fahrt) TempoFoilSuche(sport, foilId) { f -> onAendern(slot.copy(andereId = f.id, andereLabel = f.label, vgl = "andere")) }
        if (onEntfernen != null) IconButton(onClick = onEntfernen, modifier = Modifier.size(36.dp)) {
            Icon(Icons.Filled.Close, contentDescription = I18n.t("tempo.removeCompare"), modifier = Modifier.size(18.dp))
        }
    }
    if ((vgl == "community" || vgl == "andere") && vInfo != null && !vInfo!!.genug) {
        Text(I18n.t("tempo.communityTooFew").replace("{n}", "${vInfo!!.minFahrer}").replace("{m}", "${vInfo!!.fahrer}"),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(start = 24.dp, bottom = 6.dp))
    }
}

/**
 * Home › Stats › Tempo (web TempoBereich.tsx): die eigene Tempo-Verteilung, gefiltert nach Zeitraum, Foil und Spot; Vergleich
 * mit einem anderen eigenen Foil oder mit allen Fahrern auf dem gewaehlten Foil. 01.12.2026 (Web 8b559faa/29f8f6a7/412495d0):
 * Sportart-Filter (Vorgabe die eigene Standard-Sportart), Vergleich „Alle Fahrer auf …" mit jedem Foil mit genug Fahrern
 * (Suche), Vergleich in eigener Zeile unter den eigenen Filtern. 05.12.2026 (Web 5476d6b86): beliebig viele Vergleiche
 * per „+", je Vergleich eine eigene Farbe, die beim Entfernen anderer bleibt.
 */
@Composable
fun TempoBereich() {
    var sport by rememberSaveable { mutableStateOf(standardSport) }
    var period by rememberSaveable { mutableStateOf("all") }
    var foilId by rememberSaveable { mutableStateOf<Int?>(null) }
    var spotId by rememberSaveable { mutableStateOf<Int?>(null) }
    val slots = rememberSaveable(saver = TempoSlotsSaver) { mutableStateListOf(TempoSlot(1, 0)) }
    val reihen = remember { mutableStateMapOf<Int, TempoReihe?>() }
    val merkFoils = rememberTempoMerkFoils(sport)
    var d by remember { mutableStateOf<TempoEigen?>(null) }
    var fehler by remember { mutableStateOf(false) }
    val grau = MaterialTheme.colorScheme.onSurfaceVariant

    // Vorgabe = eigene Standard-Sportart. `standardSport` setzt Home beim Laden der Einstellungen; ist das beim ersten Zeigen
    // noch nicht passiert, hier einmal nachfragen (nur solange niemand die Sportart selbst gewaehlt hat).
    var sportGewaehlt by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        if (sportGewaehlt) return@LaunchedEffect
        val def = try { (Api.settings()["default_sport_class"] as? JsonPrimitive)?.content?.takeIf { it.isNotBlank() } } catch (_: Exception) { null }
        if (def != null && !sportGewaehlt && def != sport) sport = def
    }
    LaunchedEffect(period, foilId, spotId, sport) {
        fehler = false
        try { d = Api.tempoEigen(period = period, foilId = foilId, spotId = spotId, sport = sport) } catch (_: Exception) { fehler = true }
    }
    fun aendern(sl: TempoSlot) { val i = slots.indexOfFirst { it.id == sl.id }; if (i >= 0) slots[i] = sl }
    // Neue Zeile: naechste freie Farbe (die Farbe folgt der Zeile, Entfernen faerbt die uebrigen nicht um)
    fun dazu() {
        val belegt = slots.map { it.farbe }.toSet()
        val frei = VGL_FARBEN.indices.firstOrNull { it !in belegt } ?: (slots.size % VGL_FARBEN.size)
        slots.add(TempoSlot((slots.maxOfOrNull { it.id } ?: 0) + 1, frei))
    }

    val fLabel = foilId?.let { id -> d?.foils?.firstOrNull { it.id == id }?.label }
    val label = fLabel ?: I18n.t("tempo.mine")
    val vergleiche = slots.mapNotNull { reihen[it.id] }

    Column(Modifier.fillMaxWidth()) {
        Text(I18n.t("tempo.title"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Text(I18n.t(if (d?.art == "fahrt") "tempo.introRide" else "tempo.intro"), style = MaterialTheme.typography.bodySmall, color = grau, modifier = Modifier.padding(top = 2.dp, bottom = 8.dp))
        val sportarten = d?.sportarten.orEmpty()
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (sportarten.size > 1) Feld(I18n.t("tempo.sport"), Modifier.weight(1f)) {
                Dropdown((listOf(sport) + sportarten).distinct().map { it to I18n.t("cls.sport.$it") }, sport, {
                    if (it != sport) {
                        sport = it; sportGewaehlt = true; foilId = null; spotId = null
                        // „Alle Fahrer auf …" gilt je Sportart -> in allen Zeilen zuruecksetzen
                        slots.toList().forEach { sl -> aendern(if (sl.vgl == "andere") sl.copy(vgl = "", andereId = null, andereLabel = "")
                            else sl.copy(andereId = null, andereLabel = "")) }
                    }
                })
            }
            Feld(I18n.t("tempo.period"), Modifier.weight(1f)) {
                Dropdown(TEMPO_ZEITRAEUME.map { (k, l) -> k to I18n.t(l) }, period, { period = it })
            }
        }
        Spacer(Modifier.height(6.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Feld(I18n.t("tempo.foil"), Modifier.weight(1f)) {
                Dropdown(listOf("" to I18n.t("tempo.allFoils")) + d?.foils.orEmpty().map { "${it.id}" to it.label },
                    foilId?.toString() ?: "", { foilId = it.toIntOrNull() })
            }
            Feld(I18n.t("tempo.spot"), Modifier.weight(1f)) {
                Dropdown(listOf("" to I18n.t("tempo.allSpots")) + d?.spots.orEmpty().map { "${it.id}" to it.label },
                    spotId?.toString() ?: "", { spotId = it.toIntOrNull() })
            }
        }
        // Vergleiche in eigenen Zeilen, getrennt von den eigenen Filtern (Web 412495d0); „+" fuer weitere (Web 5476d6b86)
        Spacer(Modifier.height(10.dp))
        Text(I18n.t("tempo.compare"), style = MaterialTheme.typography.labelSmall, color = grau, modifier = Modifier.padding(bottom = 2.dp))
        slots.toList().forEach { sl ->
            key(sl.id) {
                TempoVergleichZeile(sl, sport, period, spotId, foilId, d, merkFoils, onAendern = { aendern(it) },
                    onReihe = { id, r -> reihen[id] = r },
                    onEntfernen = if (slots.size > 1) ({ slots.removeAll { it.id == sl.id }; reihen.remove(sl.id) }) else null)
            }
        }
        TextButton(onClick = { dazu() }) {
            Icon(Icons.Filled.Add, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(4.dp))
            Text(I18n.t("tempo.addCompare"))
        }
        Spacer(Modifier.height(6.dp))
        if (fehler) Text(I18n.t("tempo.error"), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        d?.let { e ->
            TempoVerteilung(TempoReihe(e.a, e.g, e.gBasis, label), vergleiche, e.breiteKmh)
            if (e.unvollstaendig > 0) Text(I18n.t("tempo.incomplete").replace("{n}", "${e.unvollstaendig}"),
                style = MaterialTheme.typography.bodySmall, color = grau, modifier = Modifier.padding(top = 4.dp))
        }
    }
}

private const val TEMPO_OFFEN = "pumpfoil_session_tempo_offen"

/**
 * Session-Details › Tempo-Verteilung (web SessionTempo.tsx): aufklappbar unter der Lauftabelle. Ganze Session, oder — ist ein
 * Lauf gewaehlt — dieser Lauf mit der Session als Vergleichslinie. Der Besitzer kann stattdessen mit seinen uebrigen Sessions
 * auf demselben Foil vergleichen (nur er: das verraet etwas ueber seine anderen Sessions). Auf-/Zugeklappt wird gemerkt.
 * 01.12.2026 (Web 8b559faa): fuer alle auch „Alle Fahrer auf diesem Foil" und „Alle Fahrer auf …" (Suche), je in der
 * Sportart der Session.
 */
@Composable
fun SessionTempo(sessionId: Int, segments: List<Segment>, trackGeojson: JsonElement?, selectedRun: Int?,
                 foilId: Int?, foilLabel: String?, eigene: Boolean, sport: String = "pumpfoil") {
    val ctx = LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE) }
    var offen by remember { mutableStateOf(prefs.getBoolean(TEMPO_OFFEN, false)) }
    var vgl by remember(sessionId) { mutableStateOf("auto") }       // auto | keiner | foil | community | andere
    var andere by remember(sessionId) { mutableStateOf<TempoFoilEintrag?>(null) }
    val merkFoils = rememberTempoMerkFoils(sport)
    var commReihe by remember(sessionId) { mutableStateOf<TempoReihe?>(null) }
    var commZuWenig by remember(sessionId) { mutableStateOf<Pair<Int, Int>?>(null) }
    var foilReihe by remember(sessionId) { mutableStateOf<TempoReihe?>(null) }
    var foilLeer by remember(sessionId) { mutableStateOf(false) }
    val speeds1 = remember(trackGeojson) { speeds1MitLuecken(trackGeojson) }
    val lauf = selectedRun?.takeIf { it in segments.indices }
    val session = remember(segments, speeds1) { tempoHistLokal(segments, speeds1) }
    val einLauf = remember(segments, speeds1, lauf) { lauf?.let { tempoHistLokal(listOf(segments[it]), speeds1) } }
    val sessionsAndere = I18n.t("tempo.sessionOthers").replace("{foil}", foilLabel ?: "")
    // „keiner" gibt es nur mit gewaehltem Lauf
    LaunchedEffect(lauf) { if (lauf == null && vgl == "keiner") vgl = "auto" }

    LaunchedEffect(offen, vgl, foilId, sessionId) {
        if (!offen || vgl != "foil" || foilId == null || foilReihe != null) return@LaunchedEffect
        try {
            val r = Api.tempoEigen(foilId = foilId, ohneSession = sessionId, period = "all")
            if (r.a.any { it > 0 }) foilReihe = TempoReihe(r.a, label = sessionsAndere) else foilLeer = true
        } catch (_: Exception) { foilLeer = true }
    }
    // Alle Fahrer auf diesem bzw. einem gesuchten Foil (Promille, Mittel ueber die Fahrer)
    val commId = if (vgl == "community") foilId else if (vgl == "andere") andere?.id else null
    val commLabel = if (vgl == "community") foilLabel ?: "" else andere?.label ?: ""
    LaunchedEffect(offen, commId, sport) {
        commReihe = null; commZuWenig = null
        if (!offen || commId == null) return@LaunchedEffect
        try {
            val r = Api.tempoFoil(commId, sport)
            if (r.genug && r.a != null) commReihe = TempoReihe(r.a, label = I18n.t("tempo.communityOn")
                .replace("{foil}", commLabel).replace("{n}", "${r.fahrer}"))
            else commZuWenig = r.minFahrer to r.fahrer
        } catch (_: Exception) {}
    }
    if (session.a.none { it > 0 }) return

    val laufText = lauf?.let { I18n.t("tempo.run").replace("{n}", "${it + 1}") }
    val haupt = if (einLauf != null) einLauf.copy(label = laufText ?: "") else session.copy(label = I18n.t("tempo.thisSession"))
    val vergleich = when {
        vgl == "foil" -> foilReihe
        vgl == "community" || vgl == "andere" -> commReihe
        vgl == "auto" && einLauf != null -> TempoReihe(session.a, label = I18n.t("tempo.thisSession"))
        else -> null
    }
    Card(Modifier.fillMaxWidth().padding(top = 12.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text((if (offen) "▾ " else "▸ ") + I18n.t("tempo.title") + (laufText?.let { " · $it" } ?: ""),
                style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold,
                modifier = Modifier.fillMaxWidth().clickable {
                    offen = !offen
                    prefs.edit().putBoolean(TEMPO_OFFEN, offen).apply()
                })
            if (!offen) return@Column
            Spacer(Modifier.height(8.dp))
            Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.Bottom) {
                Feld(I18n.t("tempo.compare"), Modifier.weight(1f)) {
                    Dropdown(buildList {
                        add("auto" to (if (einLauf != null) I18n.t("tempo.wholeSession") else "—"))
                        if (einLauf != null) add("keiner" to "—")
                        if (eigene && foilId != null) add("foil" to sessionsAndere)
                        if (foilId != null) add("community" to I18n.t("tempo.compareCommunity"))
                        andere?.let { add("andere" to I18n.t("tempo.communityOnKurz").replace("{foil}", it.label)) }
                        merkFoils.filter { it.id != foilId && it.id != andere?.id }
                            .forEach { add("merk:${it.id}" to "★ " + I18n.t("tempo.communityOnKurz").replace("{foil}", it.label)) }
                    }, vgl, { v ->
                        val m = if (v.startsWith("merk:")) merkFoils.firstOrNull { "merk:${it.id}" == v } else null
                        if (m != null) { andere = m; vgl = "andere" } else vgl = v
                    })
                }
                TempoFoilSuche(sport, foilId) { f -> andere = f; vgl = "andere" }
            }
            TempoVerteilung(haupt, listOfNotNull(vergleich), TEMPO_BREITE_KMH)
            if (vgl == "foil" && foilLeer) Text(I18n.t("tempo.sessionOthersNone"), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
            commZuWenig?.let { (n, m) ->
                if (vgl == "community" || vgl == "andere") Text(I18n.t("tempo.communityTooFew").replace("{n}", "$n").replace("{m}", "$m"),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 4.dp))
            }
        }
    }
}
