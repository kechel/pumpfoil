package org.pumpfoil.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.border
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.ui.draw.scale
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.Button
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.lifecycle.Lifecycle
import kotlinx.coroutines.delay
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerialName
import java.time.LocalDate

/**
 * Community › Performance (bis 24.12.2026 Home › Performance; Web PerformanceBereich.tsx, 18.11.2026; Idee eines Fahrers). Je Kalendertag (UTC) die EIGENE
 * Platzierung in vier Kategorien gegen alle Fahrer weltweit (Server /api/community/performance). Foil Scoot nur
 * zusammen mit Pumpfoil (Jan 18.11.: zu wenige Scooter fuer ein eigenes Feld).
 * 18.11. abends wie Web: Unterreiter Uebersicht | Verlauf, Kategorie-Tabelle, Bestleistungen, Platz je Tag je Kategorie,
 * Zeitraum „letzte 25 Tage mit Wertung".
 */
@Serializable
data class PerfZeile(val tag: String, val wert: Double, val platz: Int, val feld: Int, val perzentil: Double,
                     @SerialName("session_id") val sessionId: Int,
                     // Lauf in der Session (Server seit 20.11.2026, nur Einzel-Lauf-Kategorien) -> direkt dorthin
                     @SerialName("run_idx") val runIdx: Int? = null,
                     // laufender Tag (UTC): noch vorlaeufig, Server rechnet alle ~10 min neu -> gelb hinterlegt (20.11.2026)
                     val vorlaeufig: Boolean = false,
                     // nur laengster Lauf: Dauer desselben Laufs (Server seit 02.01.2027)
                     @SerialName("dauer_s") val dauerS: Double? = null)

@Serializable
data class PerfRegel(val platz: List<Int> = emptyList(), val mitmachen: Int = 1, @SerialName("min_feld") val minFeld: Int = 5,
                     val kategorien: List<String> = emptyList(), @SerialName("max_tag") val maxTag: Int = 101,
                     // Ø je Tag gewertet ab so vielen Tagen (Server seit 05.12.2026; fehlt bei aelteren -> kein Ø)
                     @SerialName("min_tage") val minTage: Int? = null,
                     // Einreichfrist (Server perf_frist, 22.12.2026; fehlt bei aelteren -> kein Satz)
                     @SerialName("frist_tage") val fristTage: Int? = null)

/** Zeile der Saison-Rangliste (Server community._saison_rangliste, 04.12.2026). `rank` ist nur in der Ø-Liste null
 *  (noch zu wenige Tage); `kats` = Platzpunkte je Kategorie, `schnitt` = Punkte je Tag (aeltere Server ohne). */
@Serializable
data class SaisonZeile(@SerialName("user_id") val userId: Int = 0, val name: String = "—",
                       @SerialName("avatar_url") val avatarUrl: String? = null, val land: String? = null,
                       val punkte: Int = 0, val platzpunkte: Int = 0, val tage: Int = 0, val rank: Int? = null,
                       val kats: Map<String, Int>? = null, val schnitt: Double? = null)

/** Ø-je-Tag-Fassung der Rangliste (Server seit 05.12.2026): sortiert nach Punkten je Tag, Rang ab `minTage` Tagen. */
@Serializable
data class SaisonSchnittListe(val top: List<SaisonZeile> = emptyList(), val ich: SaisonZeile? = null,
                              val freunde: List<SaisonZeile> = emptyList(), @SerialName("min_tage") val minTage: Int = 10)

/** Top 10, eigene Zeile und Freunde mit echtem Rang; vor dem ersten Saisonstart ein Probelauf ab `probeAb`. */
@Serializable
data class SaisonRangliste(val top: List<SaisonZeile> = emptyList(), val ich: SaisonZeile? = null,
                           val freunde: List<SaisonZeile> = emptyList(), @SerialName("probe_ab") val probeAb: String? = null,
                           val schnitt: SaisonSchnittListe? = null)

// Saison mit Punkten ab 1.1.2027 (Jan 20.11.2026), Server community._saison; fehlt bei aelteren Servern
@Serializable
data class PerfSaison(val jahr: Int = 2027, val gestartet: Boolean = false, val punkte: Int = 0, val tage: Int = 0,
                      val rang: Int? = null, val fahrer: Int = 0, val regel: PerfRegel = PerfRegel(),
                      // Punkte je Tag (Server seit 05.12.2026): eigener Schnitt, Rang erst ab regel.min_tage Tagen
                      val schnitt: Double? = null, @SerialName("schnitt_rang") val schnittRang: Int? = null,
                      @SerialName("schnitt_fahrer") val schnittFahrer: Int = 0,
                      // Saison-Rangliste (Server seit 04.12.2026)
                      val rangliste: SaisonRangliste? = null)

@Serializable
data class PerfAntwort(val sport: String = "pumpfoil", @SerialName("min_feld") val minFeld: Int = 5, val ab: String = "",
                       val kategorien: Map<String, List<PerfZeile>> = emptyMap(), val saison: PerfSaison? = null,
                       // begonnene Saisons -> Zeitraum „Seit 1.1.<jahr>" (Web 21.11.2026)
                       @SerialName("saison_jahre") val saisonJahre: List<Int> = emptyList(),
                       // von einem Admin fuer die Saison herausgenommen (Server seit 24.12.2026), sonst null
                       val sperre: PerfSperre? = null)

// Zwei Tempo-, zwei Ausdauer-Kategorien (Vorschlag eines Fahrers 19.11.2026, Jan 20.11.): Zeit auf dem Foil am Tag statt
// laengster Laufzeit (die war dem laengsten Lauf zu aehnlich). Der Server liefert `run_time` fuer aeltere Apps weiter.
internal val KATS = listOf("sprint_100m", "sprint_60s", "run_distance", "foil_time_day")
internal val PerfCyan = Color(0xFF22D3EE)   // Markenfarbe (brand-design)
private val BandGruen = Color(0xFF10B981)
private val BandGelb = Color(0xFFF59E0B)
private val VorlGelb = Color(0xFFFCD34D)   // Hinterlegung des laufenden (vorlaeufigen) Tags, wie Web amber-300

/** Legende fuer den gelb hinterlegten laufenden Tag (wie Web, Jan 20.11.2026: „Preliminary Results"). */
@Composable
internal fun VorlHinweis() {
    Row(Modifier.padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(width = 18.dp, height = 10.dp).clip(RoundedCornerShape(3.dp)).background(VorlGelb.copy(alpha = 0.6f)))
        Spacer(Modifier.width(6.dp))
        Text(I18n.t("perf.vorlaeufigLegende"), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
private val BUCKETS: List<Pair<String, (Int) -> Boolean>> = listOf(
    "1" to { p -> p == 1 }, "2" to { p -> p == 2 }, "3" to { p -> p == 3 },
    "4–5" to { p -> p in 4..5 }, "6–10" to { p -> p in 6..10 },
    // Weitere Stufen (Jan 18.11.2026): die Felder haben 15 bis 80 Fahrer, „11+" sagte zu wenig.
    "11–20" to { p -> p in 11..20 }, "21–30" to { p -> p in 21..30 }, "31–50" to { p -> p in 31..50 }, "51+" to { p -> p > 50 })

/** Hauptwert (fett): 100 m -> Zeit, Minute -> Strecke, laengster Lauf -> Strecke (Web wertText, Jan 02.01.2027). */
internal fun perfWertText(k: String, v: Double): String = when (k) {
    "sprint_100m" -> if (v > 0) "%.1f s".format(100 / v) else "–"
    "sprint_60s" -> "${Math.round(v * 60)} m"
    "run_distance" -> if (v >= 1000) String.format(java.util.Locale.ROOT, "%.2f km", v / 1000) else "${Math.round(v)} m"   // ab 1000 m in km, zwei Stellen (Web 02.01.2027)
    else -> perfDauerText(v)
}

private fun perfDauerText(v: Double): String { val s = Math.round(v).toInt()
    return if (s >= 3600) "%d:%02d:%02d h".format(s / 3600, (s % 3600) / 60, s % 60) else "%d:%02d min".format(s / 60, s % 60) }

/** Zweiter Wert zu [perfWertText] (Web zweitText, Jan 02.01.2027): Sprints -> km/h, laengster Lauf -> Dauer
 *  desselben Laufs; Zeit auf dem Foil hat keinen. */
internal fun perfZweitText(k: String, v: Double, dauerS: Double?): String? = when (k) {
    "sprint_100m", "sprint_60s" -> "%.1f km/h".format(v * 3.6)
    "run_distance" -> dauerS?.takeIf { it > 0 }?.let { perfDauerText(it) }
    else -> null
}

/** Beide Werte in einem Satzteil: „18.0 s · 20.0 km/h". */
internal fun perfBeideText(k: String, v: Double, dauerS: Double?): String =
    listOfNotNull(perfWertText(k, v), perfZweitText(k, v, dauerS)).joinToString(" · ")

private fun tagKurz(tag: String) = tag.substring(8, 10).trimStart('0') + "." + tag.substring(5, 7).trimStart('0') + "."
private fun schnitt(xs: List<Double>) = if (xs.isEmpty()) 0.0 else xs.sum() / xs.size

// Eigene Icons wie im Web (scripts/perf-icons/bauen.py erzeugt die Drawables aus web Icons.tsx, Jan 20.11.2026)
private val KAT_ICON = mapOf("sprint_100m" to R.drawable.perf_sprint100, "sprint_60s" to R.drawable.perf_sprint_minute,
    "run_distance" to R.drawable.perf_longest_run, "foil_time_day" to R.drawable.perf_foil_time)

internal fun perfKatIcon(k: String): Int? = KAT_ICON[k]

/** Akzent wie Web text-brand-700 / dark:text-brand-400 */
@Composable
internal fun perfAkzent(): Color = if (teamDunkel()) Color(0xFF22D3EE) else Color(0xFF0E7490)

@Composable
internal fun PerfIcon(res: Int, groesse: androidx.compose.ui.unit.Dp) =
    Icon(painterResource(res), contentDescription = null, tint = perfAkzent(), modifier = Modifier.size(groesse))

/** Verweis auf einen einzelnen Lauf: direkt der Lauf, bei Sprints mit Sprint-Anzeige (wie die Bestenlisten). */
@Composable
private fun rememberOeffnen(onOpenSession: (Int) -> Unit): (String, PerfZeile) -> Unit {
    val lauf = LocalOpenSessionLauf.current
    return { k, z ->
        if (z.runIdx != null && lauf != null) lauf(z.sessionId, z.runIdx, k.takeIf { it.startsWith("sprint_") })
        else onOpenSession(z.sessionId)
    }
}

/** Kennzahl-Kachel wie im Web: Icon ueber die ganze Hoehe links, Wert und Label mittig daneben. */
@Composable
private fun KennzahlKachel(icon: Int, wert: String, label: String, modifier: Modifier = Modifier, hervor: Boolean = false,
                           labelFarbe: Color? = null, onClick: (() -> Unit)? = null, oben: (@Composable () -> Unit)? = null) {
    Card(modifier.then(if (onClick != null) Modifier.clickable { onClick() } else Modifier),
        colors = if (hervor) androidx.compose.material3.CardDefaults.cardColors(containerColor = PerfCyan.copy(alpha = 0.12f))
                 else androidx.compose.material3.CardDefaults.cardColors()) {
        Box(Modifier.fillMaxWidth()) {
            Row(Modifier.padding(horizontal = 8.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                PerfIcon(icon, 32.dp)
                Spacer(Modifier.width(6.dp))
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(wert, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold, maxLines = 1)
                    Text(label, style = MaterialTheme.typography.labelSmall, textAlign = TextAlign.Center, maxLines = 2,
                        color = labelFarbe ?: MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = if (labelFarbe != null) FontWeight.SemiBold else null)
                }
            }
            if (oben != null) Box(Modifier.align(Alignment.TopEnd).padding(4.dp)) { oben() }
        }
    }
}

// Eine Farbe, Deckkraft nach Perzentil; die Platzzahl steht immer in der Zelle.
private fun zellFarbe(perz: Double): Color = PerfCyan.copy(alpha = (0.12 + 0.78 * (perz / 100).coerceIn(0.0, 1.0)).toFloat())

// Federation (07.12.2026, web FedPerformanceTor): ohne „Ja … weltweite Ranglisten" steht statt des Boards die Beitrittsanfrage;
// ohne Federation (404) bleibt alles wie bisher.
@Composable
fun PerformanceBereich(onOpenSession: (Int) -> Unit, rand: androidx.compose.ui.unit.Dp = 0.dp) {
    FedPerformanceTor { PerformanceInhalt(onOpenSession, rand) }
}

@Composable
private fun PerformanceInhalt(onOpenSession: (Int) -> Unit, rand: androidx.compose.ui.unit.Dp) {
    // Vorgabe nach der eigenen Standard-Sportart (Web 21.11.2026): Foil-Scoot-Fahrer sehen die Mischung
    var sport by rememberSaveable { mutableStateOf(if (standardSport == "foil_scoot") "pumpfoil+foil_scoot" else "pumpfoil") }
    // s<Jahr> | 30 | 25; Vorgabe die Saison des laufenden Jahres (Jan 18.12.2026: „Season 2026 und Season 2027 und standard halt
    // das aktuelle jahr", wie Web)
    var zeitraum by rememberSaveable { mutableStateOf("s${java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("UTC")).get(java.util.Calendar.YEAR)}") }
    var daten by remember { mutableStateOf<PerfAntwort?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val lebenszyklus = LocalLifecycleOwner.current.lifecycle
    // Die gewaehlte Saison steuert auch die Saison-Rangliste (Server ?jahr=, Web rangJahr; Jan 19.12.2026: Auswahl fehlte dort)
    val rangJahr = if (zeitraum.startsWith("s")) zeitraum.drop(1).toIntOrNull() else null
    LaunchedEffect(sport, rangJahr) {
        daten = null; fehler = null
        try { daten = Api.performance(sport, rangJahr) } catch (e: Exception) { fehler = e.message ?: "?" }
        // Der laufende Tag ist vorlaeufig (Server rechnet alle ~10 min neu): offen und sichtbar alle 5 min still nachladen
        while (true) {
            delay(5 * 60 * 1000L)
            if (lebenszyklus.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
                try { Api.performance(sport, rangJahr).let { daten = it } } catch (_: Exception) {}
            }
        }
    }
    val saisonJahr = if (zeitraum.startsWith("s")) zeitraum.drop(1).toIntOrNull() else null
    val bis = if (saisonJahr != null) "$saisonJahr-12-31" else "9999-12-31"
    val grenze = if (saisonJahr != null) "$saisonJahr-01-01" else when (zeitraum) {
        "30" -> LocalDate.now().minusDays(30).toString()
        "25" -> KATS.flatMap { k -> daten?.kategorien?.get(k)?.map { it.tag } ?: emptyList() }.distinct().sortedDescending().getOrNull(24) ?: ""
        else -> ""
    }
    val je = KATS.associateWith { k -> (daten?.kategorien?.get(k) ?: emptyList()).filter { it.tag >= grenze && it.tag <= bis } }
    val alle = KATS.flatMap { je[it] ?: emptyList() }
    val tage = alle.map { it.tag }.distinct().sortedDescending()
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    // Unterreiter Tageswertung | Saison-Rangliste (Web 4f5ff5a42, Jan 05.12.2026: „vielleicht probieren wir es doch als
    // unter-tabs unter performance"); dritter Unterreiter „Punkte" mit den Saison-Regeln statt (i)-Fenster (Web, Jan 07.12.2026)
    var unter by rememberReiter("performance", listOf("tage", "saison", "punkte"), "tage")
    // Gesamtpunkte oder Punkte je Tag (Jan 05.12.2026: „einmal totals und einmal avg/day umschaltbar") — gemerkt wie im Web
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE) }
    var nachSchnitt by remember { mutableStateOf(prefs.getBoolean(PERF_SCHNITT, false)) }
    val schnittSetzen = { an: Boolean -> nachSchnitt = an; prefs.edit().putBoolean(PERF_SCHNITT, an).apply() }

    Column(Modifier.fillMaxWidth()) {
        Reiterleiste(listOf(ReiterDef("tage", I18n.t("perf.tab.tage")), ReiterDef("saison", I18n.t("perf.rangliste.titel"))) +
            (if (daten?.saison != null || unter == "punkte") listOf(ReiterDef("punkte", I18n.t("perf.punkteTag"))) else emptyList()),
            unter, { unter = it }, stufe = 2, modifier = Modifier.padding(bottom = 10.dp))
        Column(Modifier.fillMaxWidth().padding(horizontal = rand)) {
        // Saison-Auswahl fuer Tageswertung UND Saison-Rangliste (wie Web); nur die Regeln („Punkte") brauchen keine
        if (unter == "tage" || unter == "saison") {
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            // Saisons statt „Seit 1.8.2026" (Web, 18.12.2026): 2026 = Daten seit Beginn, ab 2027 je Kalenderjahr, neueste zuerst
            val bisJahr = maxOf(java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("UTC")).get(java.util.Calendar.YEAR), 2027)
            // nur noch die Saisons (Jan 18.12.2026: „die last 25/30 days brauchen wir garnicht mehr")
            (bisJahr downTo 2026).map { j -> "s$j" to I18n.t("perf.saisonTitel").replace("2027", "$j") }.forEach { (id, label) ->
                FilterChip(selected = zeitraum == id, onClick = { zeitraum = id }, colors = cyanChipColors(), label = { Text(label) })
            }
        }
        Spacer(Modifier.height(8.dp))
        }

        val d = daten
        d?.sperre?.let { SperreHinweis(it) }
        when {
            fehler != null -> Text(fehler!!, color = MaterialTheme.colorScheme.error)
            d == null -> Box(Modifier.fillMaxWidth().padding(24.dp)) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
            unter == "punkte" -> {
                val sz = d.saison
                if (System.currentTimeMillis() < EINLADUNG_BIS) SaisonEinladung(onOpenSession)
                if (sz != null) SaisonRegelnTeil(sz)
                else Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
                    Text(I18n.t("perf.rangliste.leer"), Modifier.fillMaxWidth().padding(16.dp), textAlign = TextAlign.Center)
                }
            }
            unter == "saison" -> {
                val sz = d.saison
                if (sz?.rangliste != null) SaisonRanglisteTeil(sz, sz.rangliste, nachSchnitt, schnittSetzen)
                else Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
                    Text(I18n.t("perf.rangliste.leer"), Modifier.fillMaxWidth().padding(16.dp), textAlign = TextAlign.Center)
                }
            }
            else -> {
                // Ohne gewertete Tage dasselbe Layout mit „–" bzw. 0 (Web, Jan 07.12.2026); der Satz bleibt als Hinweis darueber
                if (alle.isEmpty() && d.sperre == null) Text(I18n.t("perf.leer"), style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp).clip(RoundedCornerShape(8.dp))
                        .background(PerfCyan.copy(alpha = 0.10f)).padding(horizontal = 12.dp, vertical = 8.dp))
                // Tipp auf die Saison-Kachel schaltet Gesamtpunkte / Ø je Tag um (Web, Jan 07.12.2026). Aeltere Server ohne Ø:
                // wie bisher Saison-Rangliste, Saison als Zeitraum bzw. die Regeln (jetzt Unterreiter „Punkte").
                UebersichtTeil(je, alle, tage, d.saison, onOpenSession, nachSchnitt, schnittSetzen,
                    onSaison = d.saison?.takeIf { it.gestartet && zeitraum != "s${it.jahr}" }?.let { sz -> { zeitraum = "s${sz.jahr}" } },
                    onRangliste = if (d.saison?.rangliste != null) ({ unter = "saison" }) else null,
                    onRegeln = { unter = "punkte" })
                VerlaufTeil(je, alle, tage, onOpenSession, d.saison?.regel, sport)
                Text(I18n.t("perf.hinweis"), style = MaterialTheme.typography.bodySmall, color = grau, modifier = Modifier.padding(bottom = 12.dp))
            }
        }
        // Sportart-Umschalter ganz unten (Web 21.11.2026)
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("pumpfoil", "pumpfoil+foil_scoot").forEach { s ->
                FilterChip(selected = sport == s, onClick = { sport = s }, colors = cyanChipColors(),
                    label = { Text(s.split("+").joinToString(" + ") { I18n.t("cls.sport.$it") }) })
            }
        }
        // Einleitung klein ganz unten (Jan 20.11.2026: „den hinweis weg oder ganz nach unten")
        Text(I18n.t("perf.intro").replace("{n}", "${daten?.minFeld ?: 5}"), style = MaterialTheme.typography.bodySmall,
            color = grau, modifier = Modifier.padding(bottom = 12.dp))
        }
    }
}

/** Von einem Admin fuer die Saison aus dem Board genommen (Web Sperre, 24.12.2026): Grund + Weg zum Admin. Einen eigenen Austritt
 *  gibt es bewusst nicht. */
@Composable
private fun SperreHinweis(s: PerfSperre) {
    val dm = LocalOpenDm.current
    val form = RoundedCornerShape(12.dp)
    Column(Modifier.fillMaxWidth().padding(bottom = 10.dp).clip(form).background(BandGelb.copy(alpha = 0.10f))
        .border(1.dp, BandGelb.copy(alpha = 0.5f), form).padding(14.dp)) {
        Text(I18n.t("perf.sperre.titel").replace("{jahr}", "${s.jahr}"), fontWeight = FontWeight.SemiBold)
        Text(I18n.t("perf.sperre.text"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
        s.grund?.takeIf { it.isNotBlank() }?.let {
            Text(I18n.t("perf.sperre.grund").replace("{grund}", it), style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.Medium, modifier = Modifier.padding(top = 8.dp))
        }
        if (s.von != null && dm != null) Button(onClick = { dm(s.von) }, modifier = Modifier.padding(top = 10.dp)) { Text(I18n.t("perf.sperre.schreiben")) }
    }
}

@Composable
private fun UebersichtTeil(je: Map<String, List<PerfZeile>>, alle: List<PerfZeile>, tage: List<String>, saison: PerfSaison?,
                           onOpenSession: (Int) -> Unit, nachSchnitt: Boolean, onSchnitt: (Boolean) -> Unit,
                           onSaison: (() -> Unit)? = null, onRangliste: (() -> Unit)? = null, onRegeln: () -> Unit = {}) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val oeffnen = rememberOeffnen(onOpenSession)
    // geschuetztes Leerzeichen vor %, damit die Prozente nicht umbrechen (Web e7e902263)
    fun quote(n: Int) = if (alle.isEmpty()) "–" else "${Math.round(100.0 * n / alle.size)}\u00a0%"
    // Kennzahlen + Saison als sechste Kachel (wie Web 20.11.2026): 2 Reihen zu 3. Die Saison-Kachel zeigt wahlweise Gesamtpunkte
    // oder Ø je Tag (Jan 07.12.2026: „in die gleiche kachel und schalten bei klick die ansicht um"), nur mit neuerem Server
    // (erkennbar an regel.min_tage); derselbe gemerkte Schalter wie in der Saison-Rangliste
    val schnittDa = saison?.regel?.minTage != null
    val jeTag = nachSchnitt && schnittDa
    data class Kachel(val icon: Int, val wert: String, val label: String, val art: String = "")
    val kacheln = listOf(
        Kachel(R.drawable.perf_calendar_check, "${tage.size}", I18n.t("perf.tage")),
        Kachel(R.drawable.perf_beat, if (alle.isEmpty()) "–" else "${Math.round(schnitt(alle.map { it.perzentil }))}\u00a0%", I18n.t("perf.besserAls")),
        Kachel(R.drawable.perf_trophy, "${alle.count { it.platz == 1 }}", I18n.t("perf.siege")),
        Kachel(R.drawable.perf_podium, quote(alle.count { it.platz <= 3 }), I18n.t("perf.podium")),
        Kachel(R.drawable.perf_medal, quote(alle.count { it.platz <= 10 }), I18n.t("perf.top10")),
    ) + listOfNotNull(saison?.let {
        if (jeTag) Kachel(R.drawable.perf_daily_average, zahl1(it.schnitt), I18n.t("perf.rangliste.schnitt"), art = "saison")
        else Kachel(R.drawable.perf_season_cup, "${it.punkte}", I18n.t("perf.saisonTitel"), art = "saison") })
    kacheln.chunked(3).forEach { reihe ->
        Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            reihe.forEach { k ->
                when (k.art) {
                    // Tipp schaltet um, das Umschalt-Symbol oben rechts zeigt es an; kein (i) mehr — die Regeln stehen im
                    // Unterreiter „Punkte" (Web SaisonKarte)
                    "saison" -> KennzahlKachel(k.icon, k.wert, k.label, Modifier.weight(1f), hervor = true, labelFarbe = perfAkzent(),
                        onClick = { when { schnittDa -> onSchnitt(!nachSchnitt); onRangliste != null -> onRangliste(); onSaison != null -> onSaison(); else -> onRegeln() } },
                        oben = if (schnittDa) ({ Icon(Icons.Outlined.SwapHoriz, contentDescription = null, tint = grau,
                            modifier = Modifier.padding(2.dp).size(14.dp)) }) else null)
                    else -> KennzahlKachel(k.icon, k.wert, k.label, Modifier.weight(1f))
                }
            }
            repeat(3 - reihe.size) { Spacer(Modifier.weight(1f)) }
        }
    }

    // Kategorie-Tabelle: Ø Platz immer mit Ø Feld, sonst sagt die Zahl nichts
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("perf.tabelle"), fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 6.dp))
            KATS.forEachIndexed { i, k ->
                val z = je[k] ?: emptyList()
                if (i > 0) HorizontalDivider(Modifier.padding(vertical = 6.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    PerfIcon(KAT_ICON.getValue(k), 18.dp); Spacer(Modifier.width(6.dp))
                    Text(I18n.t("perf.kat.$k"), fontWeight = FontWeight.Medium)
                }
                if (z.isEmpty()) {
                    // gleiche Spalten wie mit Daten: Zaehler 0, sonst „–"
                    Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                        tabZelle(I18n.t("perf.tage"), "0")
                        tabZelle(I18n.t("perf.spSchnitt"), "–")
                        tabZelle(I18n.t("perf.spBester"), "–")
                        tabZelle(I18n.t("perf.spTop3"), "–")
                        tabZelle(I18n.t("perf.spTop20"), "–")
                        tabZelle(I18n.t("perf.siege"), "0")
                    }
                } else {
                    Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                        tabZelle(I18n.t("perf.tage"), "${z.size}")
                        tabZelle(I18n.t("perf.spSchnitt"), I18n.t("perf.schnittVon")
                            .replace("{platz}", "%.1f".format(schnitt(z.map { it.platz.toDouble() })))
                            .replace("{feld}", "${Math.round(schnitt(z.map { it.feld.toDouble() }))}"))
                        // bester Platz / genau ein Sieg = ein einzelner Lauf -> antippen fuehrt hin (bei Gleichstand der neueste)
                        val best = z.minWith(compareBy<PerfZeile> { it.platz }.thenByDescending { it.tag })
                        tabZelle(I18n.t("perf.spBester"), "${best.platz}") { oeffnen(k, best) }
                        tabZelle(I18n.t("perf.spTop3"), "${Math.round(100.0 * z.count { it.platz <= 3 } / z.size)}\u00a0%")
                        // Anteil der Tage unter den ersten 20 (Web 6b37c730e)
                        tabZelle(I18n.t("perf.spTop20"), "${Math.round(100.0 * z.count { it.platz <= 20 } / z.size)}\u00a0%")
                        val siege = z.filter { it.platz == 1 }
                        tabZelle(I18n.t("perf.siege"), "${siege.size}", if (siege.size == 1) ({ oeffnen(k, siege[0]) }) else null)
                    }
                }
            }
        }
    }

    // Bestleistungen: bester eigener Wert je Kategorie im Zeitraum, Tippen oeffnet die Session
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("perf.bestleistungen"), fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(bottom = 6.dp))
            KATS.chunked(2).forEach { paar ->
                Row(Modifier.fillMaxWidth().padding(bottom = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    paar.forEach { k ->
                        val b = je[k]?.maxByOrNull { it.wert }
                        // wie die Kennzahl-Kacheln: Icon ueber die ganze Hoehe, Wert und Label mittig (Web 20.11.2026)
                        Row(Modifier.weight(1f).clip(RoundedCornerShape(8.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
                            .then(if (b != null) Modifier.clickable { oeffnen(k, b) } else Modifier)
                            .padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                            PerfIcon(KAT_ICON.getValue(k), 32.dp)
                            Spacer(Modifier.width(6.dp))
                            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                                Text(b?.let { perfWertText(k, it.wert) } ?: "–", style = MaterialTheme.typography.titleMedium,
                                    fontWeight = FontWeight.SemiBold, maxLines = 1)
                                b?.let { perfZweitText(k, it.wert, it.dauerS) }?.let { Text(it, style = MaterialTheme.typography.bodyMedium, maxLines = 1) }
                                Text(I18n.t("perf.kat.$k"), style = MaterialTheme.typography.labelSmall, color = grau, maxLines = 1,
                                    overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
                                if (b != null) Text(tagKurz(b.tag) + " · " + I18n.t("perf.platzVon").replace("{platz}", "${b.platz}")
                                    .replace("{feld}", "${b.feld}"), style = MaterialTheme.typography.labelSmall, color = grau,
                                    textAlign = TextAlign.Center)
                            }
                        }
                    }
                }
            }
        }
    }

    // Je Kategorie: Haeufigkeit der Plaetze
    KATS.forEach { k ->
        val z = je[k] ?: emptyList()
        Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
            Column(Modifier.padding(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    PerfIcon(KAT_ICON.getValue(k), 20.dp); Spacer(Modifier.width(6.dp))
                    Text(I18n.t("perf.kat.$k"), fontWeight = FontWeight.SemiBold)
                }
                run {
                    Text(if (z.isEmpty()) I18n.t("perf.keineTage") else I18n.t("perf.katZeile").replace("{n}", "${z.size}")
                        .replace("{perz}", "${Math.round(schnitt(z.map { it.perzentil }))}"),
                        style = MaterialTheme.typography.bodySmall, color = grau)
                    val max = maxOf(1, BUCKETS.maxOf { (_, f) -> z.count { f(it.platz) } })
                    BUCKETS.forEach { (label, f) ->
                        val n = z.count { f(it.platz) }
                        Row(Modifier.fillMaxWidth().padding(top = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(label, Modifier.width(44.dp), style = MaterialTheme.typography.labelSmall, color = grau, textAlign = TextAlign.End)
                            Spacer(Modifier.width(6.dp))
                            Box(Modifier.weight(1f).height(10.dp).clip(RoundedCornerShape(3.dp))
                                .background(MaterialTheme.colorScheme.surfaceVariant)) {
                                if (n > 0) Box(Modifier.fillMaxWidth(n.toFloat() / max).height(10.dp)
                                    .clip(RoundedCornerShape(3.dp)).background(PerfCyan))
                            }
                            Text("$n", Modifier.width(28.dp), style = MaterialTheme.typography.labelSmall, textAlign = TextAlign.End)
                        }
                    }
                }
            }
        }
    }
}

private const val RASTER_LEER = 7   // leere Rahmen-Spalten im Raster ohne gewertete Tage (Web)

@Composable
private fun tabZelle(label: String, wert: String, onClick: (() -> Unit)? = null) {
    Column(Modifier.then(if (onClick != null) Modifier.clip(RoundedCornerShape(4.dp)).clickable { onClick() } else Modifier),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Text(wert, fontWeight = if (onClick != null) FontWeight.Bold else FontWeight.Medium,
            color = if (onClick != null) perfAkzent() else MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.bodyMedium)
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** Punkte eines Tages nach der Saisonregel (server community._saison_tabelle, Web tagesPunkte): Platzpunkte je Kategorie ab
 *  `minFeld` Fahrern plus Mitmach-Punkt. Fuer JEDEN Tag, auch vor dem ersten Saisonstart (nur zur Orientierung). */
private fun tagesPunkte(je: Map<String, List<PerfZeile>>, tag: String, r: PerfRegel): Int? {
    var p = 0
    var da = false
    for (k in KATS) {
        val z = je[k]?.firstOrNull { it.tag == tag } ?: continue
        da = true
        if (k in r.kategorien && z.feld >= r.minFeld && z.platz >= 1 && z.platz <= r.platz.size) p += r.platz[z.platz - 1]
    }
    return if (da) p + r.mitmachen else null
}

@Composable
private fun VerlaufTeil(je: Map<String, List<PerfZeile>>, alle: List<PerfZeile>, tage: List<String>, onOpenSession: (Int) -> Unit,
                        regel: PerfRegel? = null, sport: String = "pumpfoil") {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    var kat by rememberSaveable { mutableStateOf("sprint_100m") }
    val oeffnen = rememberOeffnen(onOpenSession)
    val reihe = (je[kat] ?: emptyList()).sortedBy { it.tag }

    // Platz je Tag in EINER Kategorie: Hoehe = Anteil geschlagener Fahrer, Zahl = Platz; Baender ab 80 % / 50 %
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                PerfIcon(R.drawable.perf_place_line, 20.dp); Spacer(Modifier.width(6.dp))
                Text(I18n.t("perf.platzverlauf"), fontWeight = FontWeight.SemiBold)
            }
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                KATS.forEach { k ->
                    FilterChip(selected = kat == k, onClick = { kat = k }, colors = cyanChipColors(),
                        leadingIcon = { Icon(painterResource(KAT_ICON.getValue(k)), null, Modifier.size(16.dp)) },
                        label = { Text(I18n.t("perf.kat.$k")) })
                }
            }
            if (reihe.isEmpty()) {
                // leerer Rahmen (Baender + Linien) wie mit Daten, darunter der Hinweis
                val linie = MaterialTheme.colorScheme.outlineVariant
                Box(Modifier.fillMaxWidth().height(160.dp).padding(top = 12.dp)) {
                    Canvas(Modifier.fillMaxWidth().height(148.dp)) {
                        fun y(p: Double) = (size.height * (100 - p) / 100).toFloat()
                        drawRect(BandGruen.copy(alpha = 0.15f), Offset(0f, y(100.0)), Size(size.width, y(80.0) - y(100.0)))
                        drawRect(BandGelb.copy(alpha = 0.10f), Offset(0f, y(80.0)), Size(size.width, y(50.0) - y(80.0)))
                        listOf(0.0, 50.0, 80.0, 100.0).forEach { p -> drawLine(linie, Offset(0f, y(p)), Offset(size.width, y(p)), 1f) }
                    }
                }
                Text(I18n.t("perf.keineTage"), style = MaterialTheme.typography.bodySmall, color = grau)
            } else {
                val linie = MaterialTheme.colorScheme.outlineVariant
                val n = reihe.size
                val jeder = if (n > 20) (n + 19) / 20 else 1   // nicht jede Zahl, sonst ueberlappen sie
                Box(Modifier.fillMaxWidth().height(160.dp).padding(top = 12.dp)) {
                    Canvas(Modifier.fillMaxWidth().height(148.dp)) {
                        fun x(i: Int) = if (n == 1) size.width / 2 else size.width * i / (n - 1)
                        fun y(p: Double) = (size.height * (100 - p) / 100).toFloat()
                        drawRect(BandGruen.copy(alpha = 0.15f), Offset(0f, y(100.0)), Size(size.width, y(80.0) - y(100.0)))
                        drawRect(BandGelb.copy(alpha = 0.10f), Offset(0f, y(80.0)), Size(size.width, y(50.0) - y(80.0)))
                        listOf(0.0, 50.0, 80.0, 100.0).forEach { p -> drawLine(linie, Offset(0f, y(p)), Offset(size.width, y(p)), 1f) }
                        reihe.forEachIndexed { i, z ->
                            if (z.vorlaeufig) drawRect(VorlGelb.copy(alpha = 0.35f), Offset(x(i) - 22f, 0f), Size(44f, size.height))
                        }
                        for (i in 1 until n) drawLine(PerfCyan, Offset(x(i - 1), y(reihe[i - 1].perzentil)), Offset(x(i), y(reihe[i].perzentil)), 4f)
                        reihe.forEachIndexed { i, z -> drawCircle(if (z.vorlaeufig) BandGelb else PerfCyan, 7f, Offset(x(i), y(z.perzentil))) }
                    }
                }
                // Plaetze als Zahlenreihe darunter (Canvas kann hier keinen Text ohne TextMeasurer; so bleibt es lesbar)
                val zahlenRoll = rememberScrollState()
                LaunchedEffect(zahlenRoll.maxValue) { zahlenRoll.scrollTo(zahlenRoll.maxValue) }   // neueste Tage zuerst sichtbar
                Row(Modifier.fillMaxWidth().horizontalScroll(zahlenRoll), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    reihe.forEachIndexed { i, z ->
                        if (i % jeder == 0 || z.vorlaeufig) Column(Modifier.clip(RoundedCornerShape(4.dp))
                            .background(if (z.vorlaeufig) VorlGelb.copy(alpha = 0.35f) else Color.Transparent)
                            .clickable { oeffnen(kat, z) }.padding(horizontal = 2.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                            Text("${z.platz}", fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
                            Text(tagKurz(z.tag), fontSize = 9.sp, color = grau)
                        }
                    }
                }
            }
            if (reihe.any { it.vorlaeufig }) VorlHinweis()
            Text(I18n.t("perf.platzverlaufHint"), style = MaterialTheme.typography.bodySmall, color = grau, modifier = Modifier.padding(top = 6.dp))
        }
    }

    // Raster Kategorie x Tag: Zahl = Platz, Farbe = Anteil geschlagener Fahrer, Tippen oeffnet die Session
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Row(Modifier.padding(bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                PerfIcon(R.drawable.perf_placing_grid, 20.dp); Spacer(Modifier.width(6.dp))
                Text(I18n.t("perf.raster"), fontWeight = FontWeight.SemiBold)
            }
            // Punkte je Tag + bester Tag (Web 67f4fee28, Vorschlag eines Fahrers 21.11.2026): Punkte-Zeile unter dem Raster,
            // feste Spalte „best" rechts. Bester Tag bei Gleichstand: der fruehere (wer zuerst).
            val punkte = if (regel == null) emptyMap() else tage.mapNotNull { d -> tagesPunkte(je, d, regel)?.let { d to it } }.toMap()
            val best = punkte.entries.sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key }).firstOrNull()?.key
            val akzent = perfAkzent()
            val zeileTrenner = MaterialTheme.colorScheme.outlineVariant
            // Eine Spalte (Kopf, vier Zellen, Punkte) — fuer die Tage und fuer die feste „best"-Spalte
            @Composable
            fun Spalte(tag: String, kopf: @Composable () -> Unit, vorl: Boolean, punkteFarbe: Color) {
                Column(Modifier.clip(RoundedCornerShape(4.dp)).background(if (vorl) VorlGelb.copy(alpha = 0.35f) else Color.Transparent),
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    // Datum und Tagespunkte oeffnen die Tageswertung im Reiter Ranglisten (Web 28.12.2026)
                    val zumTag = if (tag.startsWith("leer")) Modifier else Modifier.clickable { PerfTagWahl.vomRaster(tag, sport) }
                    Box(Modifier.height(if (best != null) 30.dp else 26.dp).then(zumTag), contentAlignment = Alignment.BottomCenter) { kopf() }
                    KATS.forEach { k ->
                        val z = je[k]?.firstOrNull { it.tag == tag }
                        Box(Modifier.padding(2.dp).size(width = 30.dp, height = 28.dp).clip(RoundedCornerShape(4.dp))
                            .background(if (z != null) zellFarbe(z.perzentil) else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))
                            .then(if (z != null) Modifier.clickable { oeffnen(k, z) } else Modifier),
                            contentAlignment = Alignment.Center) {
                            if (z != null) Text("${z.platz}", fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
                        }
                    }
                    if (punkte.isNotEmpty()) Box(Modifier.width(34.dp).height(26.dp).then(zumTag).padding(top = 4.dp), contentAlignment = Alignment.Center) {
                        Text(punkte[tag]?.toString() ?: "", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = punkteFarbe)
                    }
                }
            }
            Row {
                Column {
                    Spacer(Modifier.height(if (best != null) 30.dp else 26.dp))
                    KATS.forEach { k ->
                        Row(Modifier.height(32.dp).widthIn(max = 120.dp), verticalAlignment = Alignment.CenterVertically) {
                            PerfIcon(KAT_ICON.getValue(k), 16.dp); Spacer(Modifier.width(4.dp))
                            Text(I18n.t("perf.kat.$k"), style = MaterialTheme.typography.labelSmall, maxLines = 2)
                        }
                    }
                    if (punkte.isNotEmpty()) Row(Modifier.height(26.dp).widthIn(max = 120.dp).padding(top = 4.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text("Σ", color = akzent, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center, modifier = Modifier.width(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text(I18n.t("perf.punkteTag"), style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.SemiBold, maxLines = 1)
                    }
                }
                Spacer(Modifier.width(6.dp))
                // Zeit von links nach rechts wie in den anderen Darstellungen (Hinweis eines Fahrers, 19.11.2026)
                val rasterRoll = rememberScrollState()
                // beim Oeffnen ganz rechts (neueste Tage, heute) — wie Web
                LaunchedEffect(rasterRoll.maxValue) { rasterRoll.scrollTo(rasterRoll.maxValue) }
                Box(Modifier.weight(1f, fill = false)) {
                    Row(Modifier.horizontalScroll(rasterRoll)) {
                        tage.reversed().forEach { tag ->
                            Spalte(tag, {
                                Text(tagKurz(tag), style = MaterialTheme.typography.labelSmall, color = akzent, fontSize = 10.sp,
                                    textDecoration = androidx.compose.ui.text.style.TextDecoration.Underline, maxLines = 1, softWrap = false)
                            }, alle.any { it.tag == tag && it.vorlaeufig }, MaterialTheme.colorScheme.onSurface)
                        }
                        // ohne gewertete Tage leere Zellen als Rahmen (Web RASTER_LEER)
                        if (tage.isEmpty()) repeat(RASTER_LEER) { i ->
                            Spalte("leer$i", { Text("–", style = MaterialTheme.typography.labelSmall, color = grau, fontSize = 10.sp) },
                                false, MaterialTheme.colorScheme.onSurface)
                        }
                    }
                    // Trennlinie ueber der Punkte-Zeile
                    if (punkte.isNotEmpty()) Box(Modifier.matchParentSize()) {
                        Box(Modifier.align(Alignment.BottomStart).padding(bottom = 26.dp).fillMaxWidth().height(2.dp).background(zeileTrenner))
                    }
                }
                // feste Spalte „best" (Web: sticky rechts mit Markenlinie links)
                if (best != null) {
                    Row(Modifier.height(androidx.compose.foundation.layout.IntrinsicSize.Min)) {
                        Spacer(Modifier.width(2.dp))
                        Box(Modifier.width(2.dp).fillMaxHeight().background(PerfCyan))
                        Spacer(Modifier.width(4.dp))
                        Spalte(best, {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text(I18n.t("perf.best").uppercase(), fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = akzent,
                                    lineHeight = 10.sp)
                                Text(tagKurz(best), style = MaterialTheme.typography.labelSmall, color = akzent, fontSize = 10.sp,
                                    textDecoration = androidx.compose.ui.text.style.TextDecoration.Underline, maxLines = 1, softWrap = false)
                            }
                        }, false, akzent)
                    }
                }
            }
            if (tage.isNotEmpty()) Text(I18n.t("perf.tagHint"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 6.dp))
            if (punkte.isNotEmpty()) Text(I18n.t("perf.punkteHint"), style = MaterialTheme.typography.bodySmall, color = grau,
                modifier = Modifier.padding(top = 4.dp))
            Row(Modifier.padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(I18n.t("perf.legende"), style = MaterialTheme.typography.labelSmall, color = grau)
                listOf(10, 50, 90).forEach { p ->
                    Spacer(Modifier.width(6.dp))
                    Box(Modifier.size(width = 18.dp, height = 10.dp).clip(RoundedCornerShape(3.dp)).background(zellFarbe(p.toDouble())))
                    Text(" $p %", style = MaterialTheme.typography.labelSmall, color = grau)
                }
            }
            if (alle.any { it.vorlaeufig }) VorlHinweis()
        }
    }

    // Verlauf: Ø Perzentil je Tag ueber alle Kategorien
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                PerfIcon(R.drawable.perf_daily_average, 20.dp); Spacer(Modifier.width(6.dp))
                Text(I18n.t("perf.verlauf"), fontWeight = FontWeight.SemiBold)
            }
            val punkte = tage.reversed().map { tag -> schnitt(alle.filter { it.tag == tag }.map { it.perzentil }) }
            val vorlTage = tage.reversed().map { tag -> alle.any { it.tag == tag && it.vorlaeufig } }
            if (punkte.size < 2) {
                // leerer Rahmen wie mit Daten, darunter der Hinweis
                val linie = MaterialTheme.colorScheme.outlineVariant
                Canvas(Modifier.fillMaxWidth().height(140.dp).padding(top = 8.dp)) {
                    fun y(p: Double) = (size.height * (100 - p) / 100).toFloat()
                    listOf(0.0, 50.0, 100.0).forEach { p -> drawLine(linie, Offset(0f, y(p)), Offset(size.width, y(p)), 1f) }
                }
                Text(I18n.t("perf.zuWenig"), style = MaterialTheme.typography.bodySmall, color = grau)
            } else {
                val linie = MaterialTheme.colorScheme.outlineVariant
                Canvas(Modifier.fillMaxWidth().height(140.dp).padding(top = 8.dp)) {
                    fun x(i: Int) = size.width * i / (punkte.size - 1)
                    fun y(p: Double) = (size.height * (100 - p) / 100).toFloat()
                    listOf(0.0, 50.0, 100.0).forEach { p -> drawLine(linie, Offset(0f, y(p)), Offset(size.width, y(p)), 1f) }
                    vorlTage.forEachIndexed { i, v -> if (v) drawRect(VorlGelb.copy(alpha = 0.35f), Offset(x(i) - 22f, 0f), Size(44f, size.height)) }
                    for (i in 1 until punkte.size) drawLine(PerfCyan, Offset(x(i - 1), y(punkte[i - 1])), Offset(x(i), y(punkte[i])), 4f)
                    punkte.forEachIndexed { i, p -> drawCircle(if (vorlTage[i]) BandGelb else PerfCyan, 7f, Offset(x(i), y(p))) }
                }
                Row(Modifier.fillMaxWidth()) {
                    Text(tage.last(), style = MaterialTheme.typography.labelSmall, color = grau)
                    Spacer(Modifier.weight(1f))
                    Text(tage.first(), style = MaterialTheme.typography.labelSmall, color = grau)
                }
                if (vorlTage.any { it }) VorlHinweis()
            }
        }
    }
}


/** Unterreiter „Punkte" (Web SaisonRegeln, Jan 07.12.2026; vorher das (i)-Fenster): Status (startet am … / Rang),
 *  Punktetabelle und Regeln als normale Seite. */
@Composable
private fun SaisonRegelnTeil(s: PerfSaison) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val status = when {
        !s.gestartet -> I18n.t("perf.saison.startet").replace("{jahr}", "${s.jahr}")
        s.rang != null -> I18n.t("perf.saison.rang").replace("{rang}", "${s.rang}").replace("{fahrer}", "${s.fahrer}")
            .replace("{tage}", "${s.tage}")
        else -> I18n.t("perf.saison.nochKeine")
    }
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                PerfIcon(R.drawable.perf_season_cup, 20.dp)
                Spacer(Modifier.width(8.dp))
                Text(I18n.t("perf.saisonTitel"), fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(8.dp))
            Text(I18n.t("perf.saison.infoIntro"), style = MaterialTheme.typography.bodyMedium)
            Spacer(Modifier.height(8.dp))
            Text(status, fontWeight = FontWeight.Medium,
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(PerfCyan.copy(alpha = 0.12f)).padding(8.dp))
            Spacer(Modifier.height(8.dp))
            Row(Modifier.fillMaxWidth()) {
                Text(I18n.t("perf.saison.platz"), style = MaterialTheme.typography.labelSmall, color = grau, modifier = Modifier.weight(1f))
                Text(I18n.t("perf.saison.punkte"), style = MaterialTheme.typography.labelSmall, color = grau)
            }
            s.regel.platz.forEachIndexed { i, p ->
                Row(Modifier.fillMaxWidth().padding(vertical = 1.dp)) {
                    Text("${i + 1}.", modifier = Modifier.weight(1f))
                    Text("$p", fontWeight = FontWeight.SemiBold)
                }
            }
            Spacer(Modifier.height(8.dp))
            Text(I18n.t("perf.saison.mitmachen").replace("{n}", "${s.regel.mitmachen}"),
                modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(PerfCyan.copy(alpha = 0.12f)).padding(8.dp))
            Spacer(Modifier.height(8.dp))
            Text(I18n.t("perf.saison.kategorien").replace("{kats}", s.regel.kategorien.joinToString(" · ") { I18n.t("perf.kat.$it") }),
                style = MaterialTheme.typography.bodySmall)
            s.regel.fristTage?.let { n ->
                Spacer(Modifier.height(6.dp))
                Text(I18n.t("perf.frist.regel").replace("{n}", "$n"), style = MaterialTheme.typography.bodySmall)
            }
            Spacer(Modifier.height(6.dp))
            Text(I18n.t("perf.saison.regeln").replace("{n}", "${s.regel.minFeld}").replace("{max}", "${s.regel.maxTag}")
                .replace("{jahr}", "${s.jahr}"), style = MaterialTheme.typography.bodySmall, color = grau)
            s.regel.minTage?.let { n ->
                Spacer(Modifier.height(6.dp))
                Text(I18n.t("perf.rangliste.schnittInfo").replace("{n}", "$n"), style = MaterialTheme.typography.bodySmall, color = grau)
            }
        }
    }
}

/** Einladung zur Saison 2027 (Web SaisonEinladung, 22.12.2026): bis 1.7.2027 zaehlt alles ab 1.1. auch nachtraeglich, danach
 *  Eingang innerhalb von 14 Tagen (server/app/perf_frist.py). Garmin Connect und Polar liefern nur ab der Verknuepfung -> vorher
 *  verknuepfen oder Dateien importieren. Verschwindet am 1.7.2027 von selbst. */
private const val EINLADUNG_BIS = 1814400000000L   // 2027-07-01T00:00:00Z

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun SaisonEinladung(onOpenSession: (Int) -> Unit) {
    val uri = androidx.compose.ui.platform.LocalUriHandler.current
    val gelb = Color(0xFFF59E0B)
    Card(Modifier.fillMaxWidth().padding(bottom = 8.dp).border(1.dp, PerfCyan.copy(alpha = 0.5f), RoundedCornerShape(12.dp))) {
        Column(Modifier.padding(16.dp)) {
            Text(I18n.t("perf.einladung.titel"), fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(6.dp))
            Text(I18n.t("perf.einladung.text"), style = MaterialTheme.typography.bodyMedium)
            Spacer(Modifier.height(8.dp))
            Text(I18n.t("perf.einladung.konto"), style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(gelb.copy(alpha = 0.10f))
                    .border(1.dp, gelb.copy(alpha = 0.4f), RoundedCornerShape(8.dp)).padding(8.dp))
            Spacer(Modifier.height(8.dp))
            Text(I18n.t("perf.einladung.datei"), style = MaterialTheme.typography.bodyMedium)
            Spacer(Modifier.height(8.dp))
            androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                // Konten: Home › Uhren › Garmin Connect (wie web /konten?tab=garmin), derselbe Weg wie GarminBeides.garminZiel
                Button(onClick = {
                    ReiterSpeicher.von("konten", "uhr").value = "garmin"
                    ReiterSpeicher.von("home", "uebersicht").value = "uhren"
                }) { Text(I18n.t("linked.title")) }
                ImportFileButton({ neueId -> if (neueId != null) onOpenSession(neueId) }, knopf = { start, busy, fortschritt ->
                    OutlinedButton(onClick = start, enabled = !busy) {
                        Text(if (busy) fortschritt.ifEmpty { "…" } else I18n.t("import.title"))
                    }
                })
                TextButton(onClick = { runCatching { uri.openUri(teamWebUrl("/nerd-analysen-10")) } }) {
                    Text("${I18n.t("perf.einladung.mehr")} →")
                }
            }
        }
    }
}

// Schalter der Saison-Rangliste, gemerkt wie im Web (localStorage pf.saison.schnitt / pf.saison.verteilung)
private const val PERF_SCHNITT = "perf_saison_schnitt"
private const val PERF_VERTEILUNG = "perf_saison_verteilung"

/** Zahl mit einer Nachkommastelle im Format der App-Sprache, „—" ohne Wert (Web zahl1). */
private fun zahl1(v: Double?): String =
    if (v == null) "—" else String.format(java.util.Locale.forLanguageTag(I18n.lang), "%.1f", v)

/** Punkteverteilung (Skizze eines Fahrers 04.12.2026, zweite Skizze 05.12.2026, Web e79484065): nur zwei Farbtoene — Gold
 *  fuer Strecke/Zeit, Blau fuer Tempo, je dunkel/hell —, feste Reihenfolge, dazu grau die Mitmach-Punkte. */
private val VERTEILUNG: List<Pair<String, Color>> = listOf(
    "run_distance" to Color(0xFFD97706),                    // amber-600
    "foil_time_day" to Color(0xFFFBBF24).copy(alpha = 0.8f), // amber-400/80
    "sprint_60s" to Color(0xFF0284C7),                      // sky-600
    "sprint_100m" to Color(0xFF38BDF8).copy(alpha = 0.8f),   // sky-400/80
)
private val DabeiGrau = Color(0xFF64748B)   // slate-500: Mitmach-Punkte

/** Duenner Balken unter einer Ranglisten-Zeile, ohne Zahlen (Anteile stehen in der Bedienhilfe). */
@Composable
private fun Verteilung(z: SaisonZeile, modifier: Modifier = Modifier) {
    val kats = z.kats ?: return
    if (z.punkte <= 0) return
    val teile = (VERTEILUNG.map { (k, f) -> Triple(I18n.t("perf.kat.$k"), f, kats[k] ?: 0) } +
        Triple(I18n.t("perf.rangliste.dabei"), DabeiGrau, z.punkte - z.platzpunkte)).filter { it.third > 0 }
    if (teile.isEmpty()) return
    val beschreibung = teile.joinToString(", ") { "${it.first} ${Math.round(100.0 * it.third / z.punkte)} %" }
    Row(modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(50))
        .semantics { contentDescription = beschreibung }, horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        teile.forEach { (_, farbe, p) ->
            Box(Modifier.weight(p.toFloat()).widthIn(min = 3.dp).fillMaxHeight().background(farbe))
        }
    }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun VerteilungLegende() {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    @Composable
    fun Eintrag(farbe: Color, text: String, icon: Int?) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(10.dp).clip(RoundedCornerShape(2.dp)).background(farbe))
            Spacer(Modifier.width(4.dp))
            if (icon != null) { PerfIcon(icon, 14.dp); Spacer(Modifier.width(2.dp)) }
            Text(text, style = MaterialTheme.typography.labelSmall, color = grau)
        }
    }
    androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        VERTEILUNG.forEach { (k, f) -> Eintrag(f, I18n.t("perf.kat.$k"), KAT_ICON[k]) }
        Eintrag(DabeiGrau, I18n.t("perf.rangliste.dabei"), null)
    }
}

/** Kleiner Schalter mit Beschriftung (Web `Schalter`): Material-Switch, verkleinert, die ganze Zeile tippbar. */
@Composable
private fun RanglistenSchalter(an: Boolean, label: String, onWechsel: (Boolean) -> Unit) {
    Row(Modifier.clip(RoundedCornerShape(8.dp)).toggleable(value = an, role = Role.Switch, onValueChange = onWechsel)
        .padding(end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Switch(checked = an, onCheckedChange = null, modifier = Modifier.scale(0.7f),
            colors = SwitchDefaults.colors(checkedTrackColor = PerfCyan, checkedThumbColor = Color.White))
        Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/**
 * Saison-Rangliste (entschieden 18.11.2026, Wunsch eines Fahrers 04.12.2026; Web SaisonRangliste): Top 10 nach Punkten,
 * darunter die eigene Zeile und die der Freunde mit echtem Rang — wie die Bestenlisten. Ohne eigene Box (Jan 05.12.2026),
 * oben der eigene Rang und die Schalter „Ø je Tag" und „Punkteverteilung". Vor dem ersten Saisonstart ein Probelauf.
 */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun SaisonRanglisteTeil(s: PerfSaison, rl: SaisonRangliste, nachSchnitt: Boolean, onSchnitt: (Boolean) -> Unit) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val oeffneFoiler = LocalOpenFoiler.current
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE) }
    var verteilungAn by remember { mutableStateOf(prefs.getBoolean(PERF_VERTEILUNG, false)) }   // Vorgabe aus (Web e79484065)
    // Ø je Tag nur mit neuerem Server (rangliste.schnitt); sonst Gesamtpunkte
    val sl = rl.schnitt
    val jeTag = nachSchnitt && sl != null
    val top = if (jeTag) sl!!.top else rl.top
    val ich = if (jeTag) sl!!.ich else rl.ich
    val freunde = if (jeTag) sl!!.freunde else rl.freunde
    val minTage = sl?.minTage ?: s.regel.minTage ?: 10
    val hatVerteilung = (top + listOfNotNull(ich) + freunde).any { it.kats != null }
    val mitVerteilung = hatVerteilung && verteilungAn
    // Unter Platz 10 nach Rang (ohne Rang ans Ende), bei Gleichstand die eigene Zeile zuerst
    val unten = (listOfNotNull(ich?.let { it to true }) + freunde.map { it to false })
        .sortedWith(compareBy<Pair<SaisonZeile, Boolean>> { it.first.rank ?: Int.MAX_VALUE }.thenBy { !it.second })
    val status = when {
        !s.gestartet -> null
        jeTag -> s.schnittRang?.let { I18n.t("perf.saison.rang").replace("{rang}", "$it").replace("{fahrer}", "${s.schnittFahrer}")
            .replace("{tage}", "${s.tage}") }
        s.rang != null -> I18n.t("perf.saison.rang").replace("{rang}", "${s.rang}").replace("{fahrer}", "${s.fahrer}")
            .replace("{tage}", "${s.tage}")
        else -> I18n.t("perf.saison.nochKeine")
    }

    @Composable
    fun Zeile(z: SaisonZeile, eigene: Boolean) {
        Column(Modifier.fillMaxWidth().padding(bottom = 6.dp).clip(RoundedCornerShape(8.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
            .then(if (eigene) Modifier.border(1.dp, PerfCyan.copy(alpha = 0.6f), RoundedCornerShape(8.dp)) else Modifier)
            .then(if (oeffneFoiler != null && z.userId > 0) Modifier.clickable { oeffneFoiler(z.userId) } else Modifier)
            .padding(horizontal = 8.dp, vertical = 6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(z.rank?.toString() ?: "–", Modifier.width(30.dp), style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold, color = grau, textAlign = TextAlign.Center, maxLines = 1, softWrap = false)
                AvatarCircle(z.name, z.avatarUrl, 30.dp, userId = z.userId.takeIf { it > 0 })
                Spacer(Modifier.width(8.dp))
                LandFlagge(z.land)
                Spacer(Modifier.width(6.dp))
                Column(Modifier.weight(1f)) {
                    Text(z.name, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    if (jeTag && z.rank == null) Text(I18n.t("perf.rangliste.nochTage").replace("{n}", "${maxOf(1, minTage - z.tage)}"),
                        style = MaterialTheme.typography.labelSmall, color = grau, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Text(I18n.t("perf.rangliste.tage").replace("{n}", "${z.tage}"), style = MaterialTheme.typography.labelSmall,
                    color = grau, maxLines = 1, softWrap = false)
                Spacer(Modifier.width(8.dp))
                Text(if (jeTag) zahl1(z.schnitt) else "${z.punkte}", fontWeight = FontWeight.SemiBold, maxLines = 1, softWrap = false)
                Spacer(Modifier.width(4.dp))
                Text((if (jeTag) I18n.t("perf.rangliste.proTag") else I18n.t("perf.saison.punkte")).uppercase(),
                    fontSize = 10.sp, color = grau, maxLines = 1, softWrap = false)
            }
            if (mitVerteilung) Verteilung(z, Modifier.padding(start = 30.dp, top = 4.dp))
        }
    }

    Column(Modifier.fillMaxWidth().padding(bottom = 8.dp)) {
        // eigener Rang links, Schalter rechts; auf schmalen Schirmen bricht die Zeile um (Web flex-wrap)
        androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(bottom = 6.dp),
            horizontalArrangement = Arrangement.SpaceBetween, verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (status != null) Text(status, style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.align(Alignment.CenterVertically).padding(end = 12.dp))
            else Spacer(Modifier.width(1.dp))
            Row(Modifier.align(Alignment.CenterVertically)) {
                if (sl != null) RanglistenSchalter(nachSchnitt, I18n.t("perf.rangliste.schnitt"), onSchnitt)
                if (hatVerteilung) RanglistenSchalter(verteilungAn, I18n.t("perf.rangliste.verteilung")) {
                    verteilungAn = it; prefs.edit().putBoolean(PERF_VERTEILUNG, it).apply()
                }
            }
        }
        rl.probeAb?.let { ab ->
            val datum = try {
                LocalDate.parse(ab).format(java.time.format.DateTimeFormatter.ofLocalizedDate(java.time.format.FormatStyle.MEDIUM)
                    .withLocale(java.util.Locale.forLanguageTag(I18n.lang)))
            } catch (_: Exception) { ab }
            val dunkel = teamDunkel()
            Text(I18n.t("perf.rangliste.probe").replace("{ab}", datum).replace("{jahr}", "${s.jahr}"),
                style = MaterialTheme.typography.bodySmall,
                color = if (dunkel) Color(0xFFFDE68A) else Color(0xFF78350F),   // amber-200 / amber-900
                modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp).clip(RoundedCornerShape(8.dp))
                    .background(if (dunkel) Color(0xFFFBBF24).copy(alpha = 0.15f) else VorlGelb.copy(alpha = 0.4f))
                    .padding(horizontal = 12.dp, vertical = 6.dp))
        }
        if (jeTag) Text(I18n.t("perf.rangliste.schnittInfo").replace("{n}", "$minTage"), style = MaterialTheme.typography.bodySmall,
            color = grau, modifier = Modifier.padding(bottom = 8.dp))
        if (top.isEmpty() && ich == null) {
            Text(I18n.t("perf.rangliste.leer"), style = MaterialTheme.typography.bodyMedium, color = grau)
        } else {
            top.forEach { z -> Zeile(z, z.userId == ich?.userId) }
            if (unten.isNotEmpty()) {
                if (top.isNotEmpty()) Text("⋮", Modifier.fillMaxWidth().padding(bottom = 4.dp), textAlign = TextAlign.Center, color = grau)
                unten.forEach { (z, eigene) -> Zeile(z, eigene) }
            }
            if (mitVerteilung) VerteilungLegende()
        }
    }
}
