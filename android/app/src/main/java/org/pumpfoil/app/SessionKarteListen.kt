package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.sqrt

// Unter der Session-Karte (Web SessionDetail.tsx): Farbskala des Tempos, Faerbung „vs. Optimal", Gleitphasen und Carves als Listen.

private const val KURZ = 10   // so viele Eintraege ohne „alle anzeigen" (Web GLIDES_KURZ)

/** Optimales Tempo (km/h) des Foils beim Gewicht des Fahrers, ≈ 1,75 × Stall; null ohne Foil-Masse. */
fun optimalKmh(foil: Foil?, gewichtKg: Double): Double? {
    if (foil == null || !foil.hasSpecs || foil.thicknessMm <= 0) return null
    val rider = FoilPhysics.RiderParams(riderWeight = if (gewichtKg > 0) gewichtKg else FoilPhysics.DEFAULT_RIDER.riderWeight)
    val cl = FoilPhysics.calculateCLmax(FoilPhysics.calculateAR(foil.spanCm, foil.areaCm2), foil.thicknessMm, foil.areaCm2, 15.0)
    return FoilPhysics.calculateOptimalSpeed(FoilPhysics.calculateStallSpeed(foil.areaCm2, cl, rider)).takeIf { it.isFinite() && it > 0 }
}

private const val OPTIMAL_SPANNE = 0.2
/** Blau = langsamer, gruen = genau, rot = schneller als optimal; Spanne ±20 % (Web trackColors.optimalColor). */
fun optimalColor(kmh: Double, opt: Double?): Color {
    if (opt == null || opt <= 0) return Color(0xFF64748B)
    val r = kmh / opt
    val hue = if (r <= 1) 220 - ((r - (1 - OPTIMAL_SPANNE)) / OPTIMAL_SPANNE).coerceIn(0.0, 1.0) * 80
              else 140 - ((r - 1) / OPTIMAL_SPANNE).coerceIn(0.0, 1.0) * 140
    return Color.hsl(hue.toFloat(), 0.8f, 0.48f)
}

@Composable
fun OptimalLegende(opt: Double, modifier: Modifier = Modifier) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    Column(modifier.fillMaxWidth().padding(top = 2.dp)) {
        Box(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(5.dp)).background(Brush.horizontalGradient(
            listOf(Color.hsl(220f, 0.8f, 0.48f), Color.hsl(140f, 0.8f, 0.48f), Color.hsl(0f, 0.8f, 0.48f)))))
        Row(Modifier.fillMaxWidth().padding(top = 2.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            listOf(1 - OPTIMAL_SPANNE, 1.0, 1 + OPTIMAL_SPANNE).forEach { f ->
                Text("${Math.round(opt * f)} km/h", style = MaterialTheme.typography.labelSmall, color = grau)
            }
        }
        Text(I18n.t("sd.optimalLegend").replace("{v}", "${Math.round(opt)}"), style = MaterialTheme.typography.bodySmall, color = grau)
    }
}

/** Auto-Skala: kleinstes bis groesstes Tempo der Laeufe bzw. des gewaehlten Laufs (Web computeAutoRange); null ohne Laeufe. */
internal fun autoTempoSkala(track: Track, segs: List<Segment>, lauf: Int?, win: Int): Pair<Double, Double>? {
    val sp = track.speedsFor(win)
    val bereiche = lauf?.let { segs.getOrNull(it) }?.let { listOf(it) } ?: segs.filterNot { it.istAufstieg }
    var lo = Double.MAX_VALUE; var hi = -1.0
    for (g in bereiche) for (i in g.iStart..g.iEnd) { val v = (sp.getOrNull(i) ?: continue) * 3.6; if (v < lo) lo = v; if (v > hi) hi = v }
    if (hi < 0) return null
    val a = maxOf(0.0, floor(lo)); val b = minOf(50.0, ceil(hi))
    return if (b > a) a to b else a to a + 1
}

/** „Auto" + zwei Grenzen (km/h); gespeichert in den Einstellungen (speed_auto, speed_min, speed_max) wie im Web. */
@Composable
fun TempoSkalaZeile(auto: Boolean, skala: Pair<Double, Double>, onAuto: (Boolean) -> Unit, onSkala: (Int, Int) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(Modifier.clickable { onAuto(!auto) }, verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = auto, onCheckedChange = onAuto)
            Text(I18n.t("sd.auto"), style = MaterialTheme.typography.bodyMedium)
        }
        if (auto) Text("${I18n.t("sd.scale")} ${skala.first.toInt()}–${skala.second.toInt()} km/h", style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        else {
            Text(I18n.t("sd.scale"), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            ZahlFeld(skala.first.toInt()) { onSkala(it, skala.second.toInt()) }
            Text("–")
            ZahlFeld(skala.second.toInt()) { onSkala(skala.first.toInt(), it) }
            Text("km/h", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun ZahlFeld(wert: Int, onWert: (Int) -> Unit) {
    var text by remember(wert) { mutableStateOf("$wert") }
    OutlinedTextField(value = text, singleLine = true, modifier = Modifier.width(72.dp),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), textStyle = MaterialTheme.typography.bodyMedium,
        onValueChange = { t -> text = t.filter { it.isDigit() }.take(2); text.toIntOrNull()?.takeIf { it in 0..50 && it != wert }?.let(onWert) })
}

@Composable
private fun Knopf(an: Boolean, onClick: () -> Unit, vorn: String, fett: String) {
    val farbe = if (an) Color(0xFFD946EF) else MaterialTheme.colorScheme.surfaceVariant
    Row(Modifier.clip(RoundedCornerShape(8.dp)).background(farbe).clickable { onClick() }.padding(horizontal = 10.dp, vertical = 8.dp)) {
        val text = if (an) Color(0xFF0F172A) else MaterialTheme.colorScheme.onSurface
        Text(vorn, style = MaterialTheme.typography.bodySmall, color = text)
        Text(fett, style = MaterialTheme.typography.bodySmall, color = text, fontWeight = FontWeight.SemiBold)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Liste(titel: String, zahl: Int, alle: Boolean, oben: String, onAlle: () -> Unit, inhalt: @Composable () -> Unit) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    Column(Modifier.fillMaxWidth()) {
        Text("$titel ($zahl)" + if (zahl > KURZ && !alle) " · $oben" else "", style = MaterialTheme.typography.bodySmall, color = grau)
        FlowRow(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            inhalt()
            if (zahl > KURZ) Text(if (alle) oben else I18n.t("sd.glidesAll").replace("{n}", "$zahl"), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary, modifier = Modifier.clickable { onAlle() }.padding(horizontal = 6.dp, vertical = 8.dp))
        }
    }
}

/** Gleitphasen mit Uhrzeit und Dauer (Web 03.10.2026); Tippen waehlt den Lauf und faerbt nach Gleitphasen. */
@Composable
internal fun GleitListe(s: SessionDetail, segs: List<Segment>, lauf: Int?, onWahl: (Int) -> Unit) {
    class G(val lauf: Int, val d: Double, val t: Double?)
    val alle = remember(segs) { segs.flatMapIndexed { ri, g -> g.glides.filter { it.size > 2 }.map { G(ri, it[2], it.getOrNull(3)) } } }
    if (alle.isEmpty()) return
    val liste = if (lauf != null) alle.filter { it.lauf == lauf } else alle
    if (liste.isEmpty()) return
    var auf by remember(s.id) { mutableStateOf(false) }
    // die laengsten, in zeitlicher Reihenfolge
    val gezeigt = if (liste.size > KURZ && !auf) liste.sortedByDescending { it.d }.take(KURZ).toSet().let { top -> liste.filter { it in top } } else liste
    Liste(I18n.t("sd.glides"), liste.size, auf, I18n.t("sd.glidesTop"), { auf = !auf }) {
        gezeigt.forEach { g ->
            val uhr = g.t?.let { Clockmap.wanduhrMs(s.pauseWindows, it.toLong()) }?.let { w ->
                if (s.zeitVerborgen) relZeit(w) else hhmmssOffset(s.startedAt, s.tz, w / 1000) }
            Knopf(false, { onWahl(g.lauf) }, "#${g.lauf + 1}" + (uhr?.let { " · $it" } ?: "") + " · ", "%.1f s".format(g.d))
        }
    }
}

/** Carves/Schwuenge, haerteste zuerst (Web 06.12.2026); Tippen legt ein Lila-Band unter den Bogen und zoomt hin, nochmal hebt auf. */
@Composable
fun CarveListe(carve: CarveData, segs: List<Segment>, lauf: Int?, gewaehlt: Int?, schnee: Boolean, onWahl: (Int?, Int?) -> Unit) {
    class C(val ci: Int, val lauf: Int, val rot: Double, val links: Boolean, val last: Double)
    val alle = remember(carve, segs) { carve.carves.mapIndexed { ci, c -> C(ci, segs.indexOfFirst { c.i0 in it.iStart..it.iEnd }, abs(c.rot), c.dir == "L",
        c.accMax ?: c.lastGMax ?: sqrt(1 + c.peakG * c.peakG)) }.sortedByDescending { it.last } }
    val liste = if (lauf != null) alle.filter { it.lauf == lauf } else alle
    if (liste.isEmpty()) return
    var auf by remember(carve) { mutableStateOf(false) }
    Liste(if (schnee) I18n.t("sd.swTurns") else "Carves", liste.size, auf, I18n.t("sd.swTop"), { auf = !auf }) {
        (if (auf) liste else liste.take(KURZ)).forEach { c ->
            val an = gewaehlt == c.ci
            Knopf(an, { if (an) onWahl(null, null) else onWahl(c.ci, c.lauf.takeIf { it >= 0 }) },
                (if (c.lauf >= 0) "#${segs.laufNr(c.lauf)} · " else "") + (if (c.links) "↺" else "↻") + " ${Math.round(c.rot)}° · ", "%.2f g".format(c.last))
        }
    }
}

/** Startversuche als eigene Knoepfe (Web versuchWahl): keine Laeufe, darum Bernstein und eigene Zeile. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VersuchWahl(versuche: List<AttemptLine>, gewaehlt: Int?, onWahl: (Int) -> Unit) {
    FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(I18n.t("sd.attemptsLabel"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.align(Alignment.CenterVertically))
        versuche.forEachIndexed { i, v ->
            val an = gewaehlt == i
            Text("${i + 1} · ${Math.round(v.distanceM)} m", style = MaterialTheme.typography.bodySmall,
                fontWeight = if (an) FontWeight.SemiBold else FontWeight.Normal,
                color = if (an) Color(0xFF0F172A) else MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(if (an) ATTEMPT_COLOR else MaterialTheme.colorScheme.surfaceVariant)
                    .clickable { onWahl(i) }.padding(horizontal = 10.dp, vertical = 8.dp))
        }
    }
}

/** Alles unter der Farb-Legende: Skala, Wiedergabe, Gleitphasen, Carves. */
@Composable
internal fun KartenZusatz(
    s: SessionDetail, segs: List<Segment>, modus: ColorMode, skalaAuto: Boolean, skala: Pair<Double, Double>, carve: CarveData?, carveSel: Int?,
    lauf: Int?, wiedergabe: Wiedergabe, gleiten: Boolean, schnee: Boolean, onAuto: (Boolean) -> Unit, onSkala: (Int, Int) -> Unit,
    onGleit: (Int) -> Unit, onCarve: (Int?, Int?) -> Unit,
) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (modus == ColorMode.SPEED || modus == ColorMode.GLIDES) TempoSkalaZeile(skalaAuto, skala, onAuto, onSkala)
        if (wiedergabe.liste.size >= 2) WiedergabeLeiste(wiedergabe, lauf != null)
        if (gleiten) GleitListe(s, segs, lauf, onGleit)
        if (carve != null && carve.carves.isNotEmpty()) CarveListe(carve, segs, lauf, carveSel, schnee, onCarve)
    }
}
