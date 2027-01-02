package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.time.LocalDate
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale

// Performance-Board ausserhalb seines Reiters (Web 24.12.2026): Zeile auf Home, Punkte an den Session-Kacheln, Abschnitt in den
// Session-Details, Hinweis bei einer Sperre. Das Board selbst: PerformanceBereich.kt.

/** Von einem Admin fuer die Saison aus dem Board genommen; `von` = Admin, dem man schreiben kann. */
@Serializable
data class PerfSperre(val jahr: Int = 2027, val grund: String? = null, val von: Int? = null)

/** GET /performance/kurz: bester eigener Platz am letzten gewerteten Tag + Saisonstand; `tag` null = nichts zeigen. */
@Serializable
data class PerfKurz(val tag: String? = null, val kategorie: String? = null, val platz: Int = 0, val feld: Int = 0, val wert: Double = 0.0,
                    @SerialName("dauer_s") val dauerS: Double? = null, val vorlaeufig: Boolean = false, val saison: PerfKurzSaison? = null)

@Serializable
data class PerfKurzSaison(val jahr: Int = 2027, val gestartet: Boolean = false, val punkte: Int = 0, val tage: Int = 0,
                          val rang: Int? = null, val fahrer: Int = 0)

/** GET /performance/sessions: {session_id: punkte}, nur eigene Sessions mit mindestens einem Punkt. */
@Serializable
data class PerfSessions(val punkte: Map<String, Int> = emptyMap())

/** GET /performance/session/{id}: Punkte einer eigenen Session je Kategorie. */
@Serializable
data class PerfSession(val tag: String? = null, val punkte: Int = 0, val mitmachen: Int = 0, val vorlaeufig: Boolean = false,
                       val kategorien: List<PerfSessionKat> = emptyList())

@Serializable
data class PerfSessionKat(val kategorie: String, val wert: Double = 0.0, val platz: Int = 0, val feld: Int = 0, val punkte: Int = 0,
                          @SerialName("dauer_s") val dauerS: Double? = null)

/**
 * Punkte je EIGENER Session fuer die Kacheln (Web lib/perfPunkte.ts). Eine Abfrage fuer alle Kacheln, 10 Minuten gueltig (so lange
 * rechnet auch der Server nicht neu). Fremde Sessions kommen in der Antwort nicht vor — die Kachel braucht keine Unterscheidung.
 */
object PerfPunkte {
    private const val GUELTIG_MS = 10 * 60 * 1000L
    private const val FEHLER_MS = 60 * 1000L      // nach einem Fehler (alter Server, kein Netz) nicht jede Kachel neu fragen lassen
    private var punkte by mutableStateOf<Map<Int, Int>>(emptyMap())
    private val sperre = Mutex()
    @Volatile private var schluessel: Pair<String?, String>? = null
    @Volatile private var bis = 0L

    fun von(sessionId: Int): Int? = punkte[sessionId]

    suspend fun laden() {
        val k = Api.token to standardSport
        if (schluessel == k && System.currentTimeMillis() < bis) return
        sperre.withLock {
            if (schluessel == k && System.currentTimeMillis() < bis) return
            if (schluessel != k) punkte = emptyMap()   // anderes Konto oder andere Sportart: nichts Altes stehen lassen
            schluessel = k
            if (k.first == null) { bis = 0L; return }
            try {
                val neu = Api.performanceSessions(k.second)
                if (Api.token != k.first) { schluessel = null; return }   // inzwischen abgemeldet
                punkte = neu
                bis = System.currentTimeMillis() + GUELTIG_MS
            } catch (e: CancellationException) { schluessel = null; throw e }
            catch (_: Exception) { bis = System.currentTimeMillis() + FEHLER_MS }
        }
    }
}

/** Punkte an der Session-Kachel: „+46" (Web PerfPunkteMarke). Ohne Punkte zeichnet sie nichts. */
@Composable
fun PerfPunkteMarke(sessionId: Int, modifier: Modifier = Modifier) {
    LaunchedEffect(sessionId) { PerfPunkte.laden() }
    val n = PerfPunkte.von(sessionId) ?: return
    if (n <= 0) return
    val text = "${I18n.t("tab.performance")}: $n ${I18n.t("perf.saison.punkte")}"
    Row(modifier.clip(RoundedCornerShape(4.dp)).background(PerfCyan.copy(alpha = 0.15f)).padding(horizontal = 6.dp, vertical = 2.dp)
        .clearAndSetSemantics { contentDescription = text }, verticalAlignment = Alignment.CenterVertically) {
        PerfIcon(R.drawable.perf_podium, 15.dp)
        Spacer(Modifier.width(3.dp))
        Text("+$n", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold, color = perfAkzent(), maxLines = 1, softWrap = false)
    }
}

private fun tagText(tag: String): String = runCatching {
    val d = LocalDate.parse(tag)
    val loc = Locale.forLanguageTag(if (I18n.lang == "gsw") "de-CH" else I18n.lang)
    // Jahr nur, wenn es nicht das laufende ist (Web PerformanceZeile)
    val muster = android.text.format.DateFormat.getBestDateTimePattern(loc, if (d.year == LocalDate.now(ZoneOffset.UTC).year) "dMMM" else "dMMMy")
    d.format(DateTimeFormatter.ofPattern(muster, loc))
}.getOrDefault(tag)

/**
 * Zeile auf Home zwischen den letzten Sessions und den neuen Kommentaren (Web PerformanceZeile.tsx): bester eigener Platz am letzten
 * gewerteten Tag + Saisonstand, Tippen fuehrt zum Board in der Community. Ohne gewerteten Tag erscheint nichts.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PerformanceZeile(tick: Int, sport: String, modifier: Modifier = Modifier) {
    var d by remember { mutableStateOf<PerfKurz?>(null) }
    LaunchedEffect(tick, sport) {
        try { d = Api.performanceKurz(sport) } catch (e: CancellationException) { throw e } catch (_: Exception) {}
    }
    val zeile = d ?: return
    val tag = zeile.tag ?: return
    val kat = zeile.kategorie ?: return
    val s = zeile.saison ?: return
    val oeffnen = LocalOpenPerformance.current
    val fett = SpanStyle(fontWeight = FontWeight.Bold)
    Row(modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(PerfCyan.copy(alpha = 0.10f))
        .border(1.dp, PerfCyan.copy(alpha = 0.4f), RoundedCornerShape(12.dp))
        .then(if (oeffnen != null) Modifier.clickable { oeffnen() } else Modifier)
        .padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        PerfIcon(R.drawable.perf_podium, 24.dp)
        Spacer(Modifier.width(12.dp))
        FlowRow(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(I18n.t("tab.performance"), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
            Text(buildAnnotatedString {
                append(tagText(tag))
                if (zeile.vorlaeufig) append(" (${I18n.t("perf.vorlaeufig")})")
                append(" · ${I18n.t("perf.kat.$kat")}: ")
                withStyle(fett) { append(I18n.t("perf.platzVon").replace("{platz}", "${zeile.platz}").replace("{feld}", "${zeile.feld}")) }
                append(" (${perfBeideText(kat, zeile.wert, zeile.dauerS)})")
            }, style = MaterialTheme.typography.bodyMedium)
            Text(buildAnnotatedString {
                append(I18n.t("perf.saisonTitel").replace("2027", "${s.jahr}") + ": ")
                if (!s.gestartet) append(I18n.t("perf.saison.startet").replace("{jahr}", "${s.jahr}"))
                else if (s.rang == null) append(I18n.t("perf.saison.nochKeine"))
                else {
                    withStyle(fett) { append("${s.punkte} ${I18n.t("perf.saison.punkte")}") }
                    append(" · " + I18n.t("perf.saison.rang").replace("{rang}", "${s.rang}").replace("{fahrer}", "${s.fahrer}").replace("{tage}", "${s.tage}"))
                }
            }, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Spacer(Modifier.width(8.dp))
        Text("→", color = perfAkzent())
    }
}

/**
 * Aufklappbarer Abschnitt in den Session-Details, nur bei eigenen Sessions (Web PerfSessionPunkte.tsx): Punkte je Kategorie. Tippen
 * auf eine Kategorie hebt ihr Stueck auf der Karte hervor (`onZeigen`), nochmal Tippen nimmt es zurueck; die Tagessumme hat keins.
 */
@Composable
fun PerfSessionAbschnitt(sessionId: Int, aktiv: String?, zeigbar: (String) -> Boolean, onZeigen: (String?) -> Unit) {
    var d by remember(sessionId) { mutableStateOf<PerfSession?>(null) }
    var offen by rememberSaveable(sessionId) { mutableStateOf(false) }
    LaunchedEffect(sessionId) {
        try { d = Api.performanceSession(sessionId, standardSport) } catch (e: CancellationException) { throw e } catch (_: Exception) {}
    }
    val p = d ?: return
    if (p.tag == null || (p.kategorien.isEmpty() && p.punkte == 0)) return
    val oeffnen = LocalOpenPerformance.current
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val zahl = Modifier.width(44.dp)
    Column(Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable { offen = !offen }.padding(vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Icon(if (offen) Icons.Filled.KeyboardArrowDown else Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = grau)
            Spacer(Modifier.width(4.dp))
            PerfIcon(R.drawable.perf_podium, 20.dp)
            Spacer(Modifier.width(8.dp))
            Text(I18n.t("tab.performance"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            Spacer(Modifier.width(8.dp))
            Text("+${p.punkte} ${I18n.t("perf.saison.punkte")}", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, color = perfAkzent())
            if (p.vorlaeufig) {
                Spacer(Modifier.width(8.dp))
                Text(I18n.t("perf.vorlaeufig"), style = MaterialTheme.typography.bodySmall, color = if (teamDunkel()) AmberOnDark else AmberOnLight,
                    modifier = Modifier.clip(RoundedCornerShape(4.dp)).background(Color(0xFFF59E0B).copy(alpha = 0.15f)).padding(horizontal = 6.dp, vertical = 2.dp))
            }
        }
        if (offen) Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(12.dp))) {
            p.kategorien.forEach { k ->
                val an = aktiv == k.kategorie
                Row(Modifier.fillMaxWidth()
                    .then(if (zeigbar(k.kategorie)) Modifier.clickable { onZeigen(if (an) null else k.kategorie) } else Modifier)
                    .background(if (an) PerfCyan.copy(alpha = 0.2f) else Color.Transparent)
                    .padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    perfKatIcon(k.kategorie)?.let { PerfIcon(it, 20.dp) } ?: Spacer(Modifier.size(20.dp))
                    Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(I18n.t("perf.kat.${k.kategorie}"), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                        Text(perfBeideText(k.kategorie, k.wert, k.dauerS) + " · " +
                            I18n.t("perf.platzVon").replace("{platz}", "${k.platz}").replace("{feld}", "${k.feld}"),
                            style = MaterialTheme.typography.bodySmall, color = grau)
                    }
                    Text("+${k.punkte}", zahl, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Bold,
                        textAlign = androidx.compose.ui.text.style.TextAlign.End)
                }
                HorizontalDivider()
            }
            if (p.mitmachen > 0) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(I18n.t("perf.rangliste.dabei"), Modifier.weight(1f).padding(start = 28.dp), style = MaterialTheme.typography.bodyMedium, color = grau)
                    Text("+${p.mitmachen}", zahl, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Bold,
                        textAlign = androidx.compose.ui.text.style.TextAlign.End)
                }
                HorizontalDivider()
            }
            if (oeffnen != null) Text("${I18n.t("home.community")} › ${I18n.t("tab.performance")} →", style = MaterialTheme.typography.bodyMedium,
                color = perfAkzent(), modifier = Modifier.fillMaxWidth().clickable { oeffnen() }.padding(horizontal = 12.dp, vertical = 10.dp))
        }
    }
}

/** Lauf, in dem das gewertete Stueck einer Kategorie liegt (Web perfLauf); null = nichts zu zeigen, z. B. Tagessumme. */
internal fun perfLauf(s: SessionDetail, kategorie: String): Int? {
    if (kategorie.startsWith("sprint_")) return sprintLaufFuer(s, kategorie)?.lauf
    if (kategorie != "run_distance") return null
    val segs = s.analysis?.segments.orEmpty()
    return segs.indices.maxByOrNull { segs[it].distanceM }
}
