package org.pumpfoil.app

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Point
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameMillis
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.Projection
import org.osmdroid.views.overlay.Overlay
import java.util.Collections
import java.util.WeakHashMap

// Session abspielen (Web SessionDetail.tsx „3. Abspielen"): die Spur waechst in Echtzeit (1x–16x) ueber die Karte, dazu Tempo, Strecke,
// Puls und bei Ski/Snowboard Radius + Last. Mit gewaehltem Lauf nur dieser, sonst alle Laeufe nacheinander, ohne Laeufe die ganze Spur.

/** Stand der Wiedergabe. `liste` = Indizes der Spurpunkte in Abspielreihenfolge, `zeiten` = ihre Session-ms. */
@Stable
class Wiedergabe(val liste: IntArray, private val zeiten: DoubleArray, val punkte: List<GeoPoint>) {
    var aktiv by mutableStateOf(false)
    var laeuft by mutableStateOf(false)
    var tempo by mutableIntStateOf(1)
    var werte by mutableStateOf(true)
    /** Abspielzeit in ms (0 … dauer). */
    var e by mutableDoubleStateOf(0.0)

    /** Zwischen Laeufen springt die Liste: hoechstens 2 s warten; innerhalb Echtzeit, auch ueber GPS-Ausfaelle (Web 02.12.2026). */
    val spielT: DoubleArray = DoubleArray(liste.size).also { t ->
        for (k in 1 until liste.size) {
            val d = (zeiten[k] - zeiten[k - 1]).coerceAtLeast(0.0)
            t[k] = t[k - 1] + if (liste[k] == liste[k - 1] + 1) d else minOf(d, 2000.0)
        }
    }
    val dauer: Double = spielT.lastOrNull()?.takeIf { it > 0 } ?: 1.0

    /** k und k+1 sind Nachbarn auf der Spur (kein Sprung ueber 30 m bzw. zwischen Laeufen). */
    private val nachbar: BooleanArray
    private val strecke: DoubleArray
    init {
        val nb = BooleanArray(liste.size); val st = DoubleArray(liste.size)
        for (k in 0 until liste.size - 1) {
            val a = liste[k]; val b = liste[k + 1]
            val m = if (b == a + 1) punkte[a].distanceToAsDouble(punkte[b]) else Double.MAX_VALUE
            nb[k] = m <= 30.0
            st[k + 1] = st[k] + if (nb[k]) m else 0.0
        }
        nachbar = nb; strecke = st
    }
    fun istNachbar(k: Int) = nachbar.getOrElse(k) { false }

    /** Abspielzeit -> Kommazahl-Index in der Liste. */
    fun kopf(): Double {
        val last = liste.size - 1
        if (e <= 0) return 0.0
        if (e >= dauer) return last.toDouble()
        var lo = 0; var hi = last
        while (lo < hi) { val m = (lo + hi) ushr 1; if (spielT[m] <= e) lo = m + 1 else hi = m }
        val k = maxOf(0, lo - 1)
        val w = spielT[k + 1] - spielT[k]
        return k + if (w > 0) (e - spielT[k]) / w else 0.0
    }
    fun streckeBei(h: Double): Double {
        val k = h.toInt().coerceIn(0, liste.size - 1)
        return strecke[k] + if (k < liste.size - 1) (strecke[k + 1] - strecke[k]) * (h - k) else 0.0
    }

    /** Karten, die gerade mitlaufen (normale Ansicht und Vollbild): neu zeichnen, ohne die Overlays neu aufzubauen. */
    val karten: MutableSet<MapView> = Collections.newSetFromMap(WeakHashMap())
    fun zeichnen() { karten.forEach { it.invalidate() } }
    fun setze(ms: Double) { e = ms.coerceIn(0.0, dauer); zeichnen() }
    fun start() { if (e >= dauer) e = 0.0; aktiv = true; laeuft = true }
    fun stopp() { laeuft = false; aktiv = false; e = 0.0 }
}

/** Zeichnet die Spur bis zum Abspielkopf. Liest den Stand beim Zeichnen — die Animation braucht nur ein `invalidate`. */
class WiedergabeOverlay(private val w: Wiedergabe, private val farbe: (Int) -> Int, private val pumps: Set<Int>, private val dens: Float) : Overlay() {
    private val strich = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 5f * dens; strokeCap = Paint.Cap.ROUND }
    private val flaeche = Paint(Paint.ANTI_ALIAS_FLAG)
    private val a = Point(); private val b = Point()
    private fun punkt(c: Canvas, x: Float, y: Float, r: Float, innen: Int) {
        flaeche.color = 0xFF0F172A.toInt(); c.drawCircle(x, y, (r + 2f) * dens, flaeche)
        flaeche.color = innen; c.drawCircle(x, y, r * dens, flaeche)
    }
    override fun draw(c: Canvas, pj: Projection) {
        if (w.liste.size < 2) return
        val h = w.kopf(); val k0 = h.toInt().coerceIn(0, w.liste.size - 1)
        pj.toPixels(w.punkte[w.liste[0]], a)
        punkt(c, a.x.toFloat(), a.y.toFloat(), 4f, 0xFF22C55E.toInt())
        for (k in 0 until k0) {
            pj.toPixels(w.punkte[w.liste[k + 1]], b)
            if (w.istNachbar(k)) {
                pj.toPixels(w.punkte[w.liste[k]], a)
                strich.color = farbe(w.liste[k + 1])
                c.drawLine(a.x.toFloat(), a.y.toFloat(), b.x.toFloat(), b.y.toFloat(), strich)
            }
        }
        for (k in 1..k0) if (w.liste[k] in pumps) {
            pj.toPixels(w.punkte[w.liste[k]], b)
            punkt(c, b.x.toFloat(), b.y.toFloat(), 2f, 0xFFF8FAFC.toInt())
        }
        // Spitze zwischen zwei GPS-Punkten interpoliert, damit sie fliesst; ueber Luecken springt sie
        pj.toPixels(w.punkte[w.liste[k0]], a)
        var x = a.x.toFloat(); var y = a.y.toFloat()
        if (k0 < w.liste.size - 1 && w.istNachbar(k0)) {
            pj.toPixels(w.punkte[w.liste[k0 + 1]], b)
            val f = (h - k0).toFloat()
            x += (b.x - a.x) * f; y += (b.y - a.y) * f
            strich.color = farbe(w.liste[k0 + 1])
            c.drawLine(a.x.toFloat(), a.y.toFloat(), x, y, strich)
        }
        punkt(c, x, y, 6f, 0xFF22D3EE.toInt())
    }
}

/** Uhrwerk: 1x = 1 s Aufnahme je Sekunde; am Ende von vorn. */
@Composable
fun WiedergabeTakt(w: Wiedergabe) {
    LaunchedEffect(w, w.laeuft) {
        if (!w.laeuft) return@LaunchedEffect
        var vorher = withFrameMillis { it }
        while (w.laeuft) {
            val jetzt = withFrameMillis { it }
            val neu = w.e + (jetzt - vorher) * w.tempo
            vorher = jetzt
            w.setze(if (neu >= w.dauer) 0.0 else neu)
        }
    }
}

private fun mmss(ms: Double): String { val s = (ms / 1000).toInt(); return "%d:%02d".format(s / 60, s % 60) }

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun WiedergabeLeiste(w: Wiedergabe, laufGewaehlt: Boolean, modifier: Modifier = Modifier) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val eng = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
    Column(modifier.fillMaxWidth()) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Button(onClick = { if (w.laeuft) w.laeuft = false else w.start() }, contentPadding = eng) {
                Icon(if (w.laeuft) Icons.Filled.Pause else Icons.Filled.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(4.dp))
                Text(I18n.t(if (w.laeuft) "sd.pause" else "sd.play"))
            }
            if (w.aktiv) {
                OutlinedButton(onClick = { w.stopp() }, contentPadding = eng) {
                    Icon(Icons.Filled.Stop, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(4.dp))
                    Text(I18n.t("sd.stop"))
                }
                listOf(1, 2, 4, 8, 16).forEach { m ->
                    FilterChip(selected = w.tempo == m, onClick = { w.tempo = m }, label = { Text("$m×") }, colors = cyanChipColors())
                }
                FilterChip(selected = w.werte, onClick = { w.werte = !w.werte }, label = { Text(I18n.t("sd.roToggle")) }, colors = cyanChipColors())
            }
        }
        if (w.aktiv) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                val titel = I18n.t("sd.playPos")
                Slider(value = (w.e / w.dauer).toFloat().coerceIn(0f, 1f), onValueChange = { w.setze(it * w.dauer) },
                    modifier = Modifier.weight(1f).semantics { contentDescription = titel })
                Spacer(Modifier.width(8.dp))
                Text("${mmss(w.e)} / ${mmss(w.dauer)}", style = MaterialTheme.typography.bodySmall, color = grau)
            }
            Text(I18n.t(if (laufGewaehlt) "sd.playRun" else "sd.playWhole"), style = MaterialTheme.typography.bodySmall, color = grau)
        }
    }
}

/** Last wie im Web gestuft (1,3 / 1,6 / 2,0 g). */
private fun lastFarbe(last: Double?): Color = when {
    last == null -> Color.White
    last >= 2.0 -> Color(0xFFF87171)
    last >= 1.6 -> Color(0xFFFDBA74)
    last >= 1.3 -> Color(0xFFFDE047)
    else -> Color.White
}

/** Werte unter dem Abspielkopf (oben rechts auf der Karte). */
@Composable
internal fun WiedergabeWerte(w: Wiedergabe, speeds: List<Double>, hr: List<Int?>, carve: CarveData?, schnee: Boolean, modifier: Modifier = Modifier) {
    if (!w.aktiv || !w.werte || w.liste.size < 2) return
    val h = w.kopf(); val k = h.toInt().coerceIn(0, w.liste.size - 1); val f = h - k
    val i = w.liste[k]; val j = w.liste.getOrNull(k + 1)?.takeIf { it == i + 1 } ?: i
    val va = speeds.getOrNull(i) ?: 0.0; val vb = speeds.getOrNull(j) ?: va
    val kmh = maxOf(0.0, (va + (vb - va) * f) * 3.6)
    val m = w.streckeBei(h)
    Column(modifier, horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        WertBlase(I18n.t("sd.roSpeed"), "%.1f".format(kmh), "km/h", Color(0xFF67E8F9))
        WertBlase(I18n.t("sd.roDist"), if (m < 1000) "${Math.round(m)}" else "%.2f".format(m / 1000), if (m < 1000) "m" else "km", Color(0xFF67E8F9))
        // Puls nicht interpolieren: er kommt als ganze Schlaege, ein Zwischenwert waere erfunden
        hr.getOrNull(i)?.takeIf { it > 0 }?.let { WertBlase(I18n.t("sd.colorPuls"), "$it", "bpm", Color(0xFF67E8F9)) }
        if (schnee && carve != null) {
            fun last(x: Int): Double? {
                val g = carve.g.getOrNull(x)
                val l = if (carve.last != null) carve.last.getOrNull(x) else if (g != null && g > 0) kotlin.math.sqrt(1 + g * g) else null
                return l?.takeIf { it > 0 }
            }
            val la = last(i); val lb = if (j != i) last(j) else la
            val l = if (la != null && lb != null) la + (lb - la) * f else if (f < 0.5) la else lb
            val n = if (f < 0.5) i else j
            val r = carve.carves.firstOrNull { n in it.i0..it.i1 }?.radiusM
            WertBlase(I18n.t("sd.roRadius"), r?.let { "${Math.round(it)}" } ?: "–", if (r != null) "m" else "", if (r != null) lastFarbe(l) else Color.White)
            if (l != null) WertBlase(I18n.t("sd.roLoad"), "%.2f".format(l), "g", lastFarbe(l))
        }
    }
}

@Composable
private fun WertBlase(titel: String, wert: String, einheit: String, farbe: Color) {
    Column(Modifier.clip(RoundedCornerShape(10.dp)).background(Color(0xB3020617)).padding(horizontal = 10.dp, vertical = 5.dp), horizontalAlignment = Alignment.End) {
        Text(titel.uppercase(), style = MaterialTheme.typography.labelSmall, color = Color(0xFFCBD5E1))
        Row(verticalAlignment = Alignment.Bottom) {
            Text(wert, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, color = farbe)
            if (einheit.isNotEmpty()) { Spacer(Modifier.width(4.dp)); Text(einheit, style = MaterialTheme.typography.bodySmall, color = Color(0xFFCBD5E1)) }
        }
    }
}
