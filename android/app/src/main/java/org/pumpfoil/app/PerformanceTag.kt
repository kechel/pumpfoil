package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.time.LocalDate
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/**
 * Tageswertung im Reiter Ranglisten (Web PerformanceTag.tsx, 28.12.2026; Vorschlag eines Fahrers): Schalter „Performance" +
 * Kalendertag, dann die vier Kategorien des Boards hintereinander, je Top 10, darunter ich und meine Freunde. Eigene Abfrage
 * (/performance/tag) aus denselben Werten wie das Raster im Board; die gemerkten Filter der Rangliste bleiben unberuehrt.
 */
@Serializable
data class PerfTagZeile(@SerialName("user_id") val userId: Int? = null, val name: String = "—",
                        @SerialName("avatar_url") val avatarUrl: String? = null, val land: String? = null,
                        val wert: Double = 0.0, val platz: Int = 0, val punkte: Int = 0,
                        @SerialName("session_id") val sessionId: Int? = null, @SerialName("run_idx") val runIdx: Int? = null,
                        val sportarten: List<String>? = null, @SerialName("dauer_s") val dauerS: Double? = null)

/** `mitmachen`: 1 Punkt fuer jede Zeile dieser Liste (nur Zeit auf dem Foil, einmal je Tag). */
@Serializable
data class PerfTagListe(val feld: Int = 0, val gewertet: Boolean = true, val mitmachen: Int = 0,
                        val top: List<PerfTagZeile> = emptyList(), val ich: PerfTagZeile? = null,
                        val freunde: List<PerfTagZeile> = emptyList())

@Serializable
data class PerfTagAntwort(val sport: String = "pumpfoil", val tag: String = "", val vorlaeufig: Boolean = false,
                          @SerialName("min_feld") val minFeld: Int = 5, val quellen: List<String> = emptyList(),
                          val kategorien: Map<String, PerfTagListe> = emptyMap())

/** Gewaehlter Tag (null = normale Rangliste). Lebt wie ReiterSpeicher fuer die App-Sitzung, damit er beim Zurueckkommen aus einer
 *  Session noch steht. `vomBoard`: aus dem Raster geoeffnet — die Zurueck-Taste fuehrt dann wieder ins Board. */
object PerfTagWahl {
    val AB: LocalDate = LocalDate.of(2026, 8, 1)              // wie community.PERF_AB
    val tag = mutableStateOf<LocalDate?>(null)
    val sport = mutableStateOf("pumpfoil")
    val vomBoard = mutableStateOf(false)
    fun heute(): LocalDate = LocalDate.now(ZoneOffset.UTC)    // Tage zaehlen wie im Board nach UTC
    fun begrenzt(d: LocalDate): LocalDate = maxOf(AB, minOf(d, heute()))
    /** Aus dem Board (Datum oder Tagespunkte im Raster): Reiter Ranglisten an diesem Tag, gleiche Sportart. */
    fun vomRaster(iso: String, sportart: String) {
        tag.value = runCatching { begrenzt(LocalDate.parse(iso)) }.getOrNull() ?: return
        sport.value = perfSport(sportart); vomBoard.value = true
        ReiterSpeicher.von("community", "bestenliste").value = "bestenliste"
    }
}

/** Foil Scoot nur zusammen mit Pumpfoil, wie im Board. */
internal fun perfSport(s: String) = if ("foil_scoot" in s) "pumpfoil+foil_scoot" else "pumpfoil"
internal fun perfSportWahl() = listOf("pumpfoil", "pumpfoil+foil_scoot")
    .map { s -> s to s.split("+").joinToString(" + ") { I18n.t("cls.sport.$it") } }

private fun tagLocale() = java.util.Locale.forLanguageTag(if (I18n.lang == "gsw") "de-CH" else I18n.lang)

/** Kalendertag mit Pfeilen; das Datum oeffnet den Kalender des Systems. */
@Composable
internal fun PerfTagLeiste(tag: LocalDate, onTag: (LocalDate) -> Unit, modifier: Modifier = Modifier) {
    val ctx = LocalContext.current
    val heute = PerfTagWahl.heute()
    val fmt = remember(I18n.lang) { DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM).withLocale(tagLocale()) }
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        FilledTonalIconButton(onClick = { onTag(tag.minusDays(1)) }, enabled = tag > PerfTagWahl.AB) {
            Icon(Icons.Filled.ChevronLeft, contentDescription = I18n.t("land.prev"))
        }
        OutlinedButton(modifier = Modifier.weight(1f), onClick = {
            fun ms(d: LocalDate) = d.atTime(12, 0).atZone(java.time.ZoneId.systemDefault()).toInstant().toEpochMilli()
            android.app.DatePickerDialog(ctx, { _, y, m, d -> onTag(PerfTagWahl.begrenzt(LocalDate.of(y, m + 1, d))) },
                tag.year, tag.monthValue - 1, tag.dayOfMonth).apply {
                datePicker.minDate = ms(PerfTagWahl.AB); datePicker.maxDate = ms(heute)
            }.show()
        }) {
            Icon(Icons.Filled.CalendarMonth, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text(tag.format(fmt), maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        FilledTonalIconButton(onClick = { onTag(tag.plusDays(1)) }, enabled = tag < heute) {
            Icon(Icons.Filled.ChevronRight, contentDescription = I18n.t("land.next"))
        }
    }
}

/** `neu`: zaehlt beim Herunterziehen hoch -> neu laden. */
@Composable
internal fun PerformanceTag(tag: LocalDate, sport: String, neu: Int, onOpenSession: (Int) -> Unit, modifier: Modifier = Modifier) {
    FedPerformanceTor { Inhalt(tag, sport, neu, onOpenSession, modifier) }
}

@Composable
private fun Inhalt(tag: LocalDate, sport: String, neu: Int, onOpenSession: (Int) -> Unit, modifier: Modifier) {
    var d by remember { mutableStateOf<PerfTagAntwort?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val lebenszyklus = LocalLifecycleOwner.current.lifecycle
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    LaunchedEffect(tag, sport, neu) {
        fehler = null
        try { d = Api.performanceTag(tag.toString(), sport) } catch (e: CancellationException) { throw e } catch (e: Exception) { fehler = e.message ?: "?" }
        // laufender Tag: offen und sichtbar alle 5 min still nachladen wie das Board (der Server rechnet alle ~10 min neu)
        while (tag >= PerfTagWahl.heute()) {
            delay(5 * 60 * 1000L)
            if (lebenszyklus.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
                try { Api.performanceTag(tag.toString(), sport).let { d = it } } catch (e: CancellationException) { throw e } catch (_: Exception) {}
            }
        }
    }
    Column(modifier.fillMaxWidth()) {
        fehler?.let { Text(it, color = MaterialTheme.colorScheme.error); return@Column }
        val x = d
        if (x == null) {
            Box(Modifier.fillMaxWidth().padding(24.dp)) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
            return@Column
        }
        // Beim Blaettern bleibt der alte Tag blass stehen, bis der neue da ist — die Seite springt nicht
        val alt = x.tag != tag.toString() || x.sport != sport
        Column(Modifier.fillMaxWidth().alpha(if (alt) 0.5f else 1f)) {
            val lang = remember(I18n.lang) { DateTimeFormatter.ofLocalizedDate(FormatStyle.FULL).withLocale(tagLocale()) }
            Text(runCatching { LocalDate.parse(x.tag).format(lang) }.getOrDefault(x.tag), style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold)
            Text(I18n.t("perf.tagInfo"), style = MaterialTheme.typography.bodyMedium, color = grau)
            if (x.vorlaeufig) VorlHinweis()
            KATS.forEach { k ->
                val l = x.kategorien[k] ?: PerfTagListe()
                Row(Modifier.fillMaxWidth().padding(top = 18.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    perfKatIcon(k)?.let { PerfIcon(it, 20.dp); Spacer(Modifier.width(8.dp)) }
                    Text(I18n.t("perf.kat.$k"), Modifier.weight(1f), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold,
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                    if (l.feld > 0) Text(I18n.t("tempo.riders").replace("{n}", "${l.feld}"), style = MaterialTheme.typography.bodySmall, color = grau)
                }
                if (l.top.isEmpty()) Text("—", color = grau)
                l.top.forEach { z -> Reihe(z, k, l.mitmachen, false, onOpenSession) }
                // Unter Platz 10: die eigene Zeile und die Freunde nach Platz, bei Gleichstand die eigene zuerst
                val unten = (listOfNotNull(l.ich?.let { it to true }) + l.freunde.map { it to false })
                    .sortedWith(compareBy<Pair<PerfTagZeile, Boolean>> { it.first.platz }.thenBy { !it.second })
                if (unten.isNotEmpty()) Text("⋮", Modifier.fillMaxWidth(), textAlign = TextAlign.Center, color = grau)
                unten.forEach { (z, ich) -> Reihe(z, k, l.mitmachen, ich, onOpenSession) }
                if (l.top.isNotEmpty() && !l.gewertet) Text(I18n.t("perf.tagZuWenig").replace("{n}", "${x.minFeld}"),
                    style = MaterialTheme.typography.bodySmall, color = grau)
                if (l.top.isNotEmpty() && l.mitmachen > 0) Text(I18n.t("perf.saison.mitmachen").replace("{n}", "${l.mitmachen}"),
                    style = MaterialTheme.typography.bodySmall, color = grau)
            }
            Spacer(Modifier.height(10.dp))
            QuellenZeile(x.quellen)
        }
    }
}

@Composable
private fun Reihe(z: PerfTagZeile, kat: String, plus: Int, ich: Boolean, onOpenSession: (Int) -> Unit) {
    val lauf = LocalOpenSessionLauf.current
    val sid = z.sessionId
    Row(Modifier.fillMaxWidth().padding(bottom = 6.dp).clip(RoundedCornerShape(8.dp))
        .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
        .then(if (ich) Modifier.border(1.dp, PerfCyan.copy(alpha = 0.6f), RoundedCornerShape(8.dp)) else Modifier)
        .then(if (sid == null) Modifier else Modifier.clickable {
            // direkt der Lauf, bei Sprints mit Sprint-Anzeige (wie im Raster); die Tagessumme hat keinen
            if (z.runIdx != null && lauf != null) lauf(sid, z.runIdx, kat.takeIf { it.startsWith("sprint_") }) else onOpenSession(sid)
        })
        .padding(horizontal = 8.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("${z.platz}", Modifier.width(28.dp), style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center, maxLines = 1, softWrap = false)
        AvatarCircle(z.name, z.avatarUrl, 30.dp, userId = z.userId)
        Spacer(Modifier.width(8.dp))
        LandFlagge(z.land)
        Spacer(Modifier.width(6.dp))
        Text(z.name, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (!z.sportarten.isNullOrEmpty()) { SportAbzeichen(z.sportarten); Spacer(Modifier.width(4.dp)) }
        // beide Werte untereinander, damit der Name Platz behaelt (Web 02.01.2027)
        Column(horizontalAlignment = Alignment.End) {
            Text(perfWertText(kat, z.wert), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium, maxLines = 1, softWrap = false)
            perfZweitText(kat, z.wert, z.dauerS)?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, softWrap = false)
            }
        }
        // feste Breite, damit die Werte untereinander stehen; ohne Punkte bleibt die Stelle leer
        Text(if (z.punkte > 0) "+${z.punkte}" else "", Modifier.width(36.dp), textAlign = TextAlign.End, color = perfAkzent(),
            fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium, maxLines = 1, softWrap = false)
        if (plus > 0) Text("+$plus", Modifier.padding(start = 6.dp), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, softWrap = false)
    }
}
