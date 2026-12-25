package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Laeufe vergleichen (Web pages/LaengsteLaeufe.tsx, Home › Stats › Vergleich): die laengsten, schnellsten, effizientesten … eigenen Laeufe
// ueber alle Sessions in drei Ansichten (Tabelle, Puls-Streifen, Lage am Brett), auf Wunsch gegen andere Fahrer mit demselben Foil.

/** GET /api/sessions/longest-runs */
@Serializable
data class LangLauf(
    @SerialName("session_id") val sessionId: Int = 0,
    @SerialName("run_idx") val runIdx: Int = 0,
    @SerialName("started_at") val startedAt: String? = null,
    val tz: String? = null,
    val placement: String? = null,
    @SerialName("duration_s") val durationS: Double? = null,
    @SerialName("distance_m") val distanceM: Double? = null,
    @SerialName("avg_speed_mps") val avgSpeedMps: Double? = null,
    @SerialName("max_speed_mps") val maxSpeedMps: Double? = null,
    val pumps: Int? = null,
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
    @SerialName("longest_glide_s") val longestGlideS: Double? = null,
    @SerialName("max_3s_mps") val max3sMps: Double? = null,
    @SerialName("dist_per_pump_m") val distPerPumpM: Double? = null,
    @SerialName("sprint_60s_mps") val sprint60s: Double? = null,
    @SerialName("sprint_100m_mps") val sprint100m: Double? = null,
    @SerialName("avg_hr") val avgHr: Double? = null,
    val foil: String? = null,
    val fahrer: String? = null,   // nur bei Laeufen anderer
) { val key: String get() = "$sessionId-$runIdx" }

@Serializable
data class LangLaufStab(@SerialName("stab_id") val stabId: Int = 0, val label: String? = null, val sessions: Int = 0)

/** GET /api/sessions/longest-runs/foils; foil_id 0 = ohne Foil. */
@Serializable
data class LangLaufFoil(@SerialName("foil_id") val foilId: Int = 0, val label: String? = null, @SerialName("area_cm2") val areaCm2: Double? = null,
                        val sessions: Int = 0, val stabs: List<LangLaufStab> = emptyList())

private val AUSWAHL = listOf("dauer" to "longest.byDuration", "tempo" to "longest.bySpeed", "minute" to "longest.byMinute", "m100" to "longest.by100m",
    "effizienz" to "longest.byEfficiency", "ruhig" to "longest.byCalm", "gleiten" to "longest.byGlide", "puls" to "longest.byHr",
    "foilwechsel" to "longest.byFoilChange")
/** Zusatzspalte je Auswahl; fehlt sie, steht die Zahl schon in einer festen Spalte. */
private val KRIT_KOPF = mapOf("tempo" to "longest.col3s", "minute" to "longest.colMinute", "m100" to "longest.col100m", "effizienz" to "longest.colEff",
    "foilwechsel" to "longest.foil")
private val HINWEIS = mapOf("effizienz" to "longest.effHint", "ruhig" to "longest.calmHint", "gleiten" to "longest.glideHint", "puls" to "longest.hrHint",
    "foilwechsel" to "longest.foilChangeHint")

/** Was die Seite je Session braucht (Puls und Laeufe, ohne die Spur) — fuer die App-Sitzung behalten, damit der Rueckweg aus einer Session
 *  nicht alles neu laedt. */
private class LaufSession(val s: SessionDetail, val segs: List<Segment>, val hr: List<Int?>)
private val sessionsGeladen = mutableStateMapOf<Int, LaufSession>()
private val lageGeladen = mutableStateMapOf<Int, List<LageLauf>>()

private suspend fun ladeSession(id: Int) {
    if (id in sessionsGeladen) return
    try {
        val s = Api.session(id)
        val hr = s.analysis?.trackGeojson?.let { parseTrack(it).hr }.orEmpty()
        if (sessionsGeladen.size > 60) sessionsGeladen.clear()
        sessionsGeladen[id] = LaufSession(s.copy(analysis = null), s.analysis?.segments.orEmpty(), hr)
    } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
}
private suspend fun ladeLage(id: Int) {
    if (id in lageGeladen) return
    lageGeladen[id] = try { Api.boardAttitude(id, nurLaeufe = true).laeufe } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { emptyList() }
}

/** Puls Start / Ø / Ende eines Laufs. */
private fun puls(l: LangLauf): Triple<Int?, Int?, Int?> {
    val x = sessionsGeladen[l.sessionId]; val g = x?.segs?.getOrNull(l.runIdx) ?: return Triple(null, null, null)
    val w = (g.iStart..g.iEnd).mapNotNull { i -> x.hr.getOrNull(i)?.takeIf { it > 0 } }
    return if (w.isEmpty()) Triple(null, null, null) else Triple(w.first(), Math.round(w.average()).toInt(), w.last())
}

@Composable
private fun Wahl(optionen: List<Pair<String, String>>, wert: String, onWahl: (String) -> Unit, modifier: Modifier = Modifier) {
    var offen by remember { mutableStateOf(false) }
    Box(modifier) {
        OutlinedButton(onClick = { offen = true }) {
            Text(optionen.firstOrNull { it.first == wert }?.second ?: optionen.firstOrNull()?.second.orEmpty(), Modifier.weight(1f, fill = false), maxLines = 1, overflow = TextOverflow.Ellipsis)
            Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
        }
        DropdownMenu(expanded = offen, onDismissRequest = { offen = false }) {
            optionen.forEach { (k, v) -> DropdownMenuItem(text = { Text(v) }, onClick = { offen = false; onWahl(k) }) }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LaeufeVergleich(onOpenSession: (Int) -> Unit) {
    var n by rememberSaveable { mutableStateOf(5) }
    var nach by rememberSaveable { mutableStateOf("dauer") }
    var foil by rememberSaveable { mutableStateOf("") }        // "" | "<id>" | "a<id>" (aehnliche Foils, ±10 % Flaeche)
    var stab by rememberSaveable { mutableStateOf("") }
    var andereAn by rememberSaveable { mutableStateOf(false) }
    var markiertText by rememberSaveable { mutableStateOf("") }
    var sort by rememberSaveable { mutableStateOf("") }        // "" = wie geliefert
    var auf by rememberSaveable { mutableStateOf(false) }
    val markiert = markiertText.split(",").filter { it.isNotBlank() }
    val aehnlich = foil.startsWith("a"); val foilId = foil.removePrefix("a").toIntOrNull()
    // Gegen andere nur mit gewaehltem Foil, nicht bei Puls/Foilwechsel
    val andereMoeglich = (foilId ?: 0) > 0 && nach != "puls" && nach != "foilwechsel"
    val andere = andereMoeglich && andereAn
    var foils by remember { mutableStateOf<List<LangLaufFoil>>(emptyList()) }
    var laeufe by remember { mutableStateOf<List<LangLauf>?>(null) }
    var brett by remember { mutableStateOf<List<LangLauf>>(emptyList()) }
    var fehler by remember { mutableStateOf(false) }
    var korr by remember { mutableStateOf(true) }
    val lauf = LocalOpenSessionLauf.current
    val korb by CompareStore.refs.collectAsState()
    val grau = MaterialTheme.colorScheme.onSurfaceVariant

    LaunchedEffect(Unit) { foils = try { Api.longestRunFoils() } catch (_: Exception) { emptyList() } }
    LaunchedEffect(n, nach, foil, stab, andere) {
        laeufe = null; brett = emptyList(); fehler = false
        val f = if (nach == "foilwechsel") null else foilId
        val st = if (nach == "foilwechsel" || aehnlich) null else stab.toIntOrNull()
        try { laeufe = Api.longestRuns(n, false, nach, f, st, aehnlich, andere) }
        catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { fehler = true }
        try { brett = Api.longestRuns(n, true, nach, f, st, aehnlich, andere) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
    }
    LaunchedEffect(laeufe, brett, korb) {
        // Seit dem Merken gekuerzt oder neu ausgewertet: die Laufnummern zeigen dann auf andere Laeufe -> neu holen
        (laeufe.orEmpty() + brett).filter { l -> val x = sessionsGeladen[l.sessionId]; val d = l.durationS
            x != null && d != null && kotlin.math.abs((x.segs.getOrNull(l.runIdx)?.durationS ?: -1.0) - d) > 0.5
        }.forEach { sessionsGeladen.remove(it.sessionId); lageGeladen.remove(it.sessionId) }
        (laeufe.orEmpty() + brett).map { it.sessionId }.plus(korb.map { it.sessionId }).distinct().forEach { ladeSession(it) }
        val brettIds = brett.map { it.sessionId } + korb.map { it.sessionId }.filter { sessionsGeladen[it]?.s?.placement == "board" }
        brettIds.distinct().forEach { ladeLage(it) }
    }

    // Vergleichskorb: ein Lauf -> genau dieser, eine ganze Session -> ihr laengster Lauf; auch von anderen Fahrern
    val vergleich = korb.mapNotNull { r ->
        val x = sessionsGeladen[r.sessionId] ?: return@mapNotNull null
        val ri = r.runIdx ?: x.segs.indices.maxByOrNull { x.segs[it].durationS } ?: return@mapNotNull null
        val g = x.segs.getOrNull(ri) ?: return@mapNotNull null
        LangLauf(r.sessionId, ri, x.s.startedAt, x.s.tz, x.s.placement, g.durationS, g.distanceM, g.avgSpeedMps, g.maxSpeedMps, g.pumps, g.avgPumpHz, g.longestGlideS,
            fahrer = if (x.s.owned) null else x.s.ownerName ?: "—")
    }
    val vgl = vergleich.map { it.key }.toSet()
    fun krit(l: LangLauf): Double? = when (nach) { "tempo" -> l.max3sMps; "minute" -> l.sprint60s; "m100" -> l.sprint100m; "effizienz" -> l.distPerPumpM; "puls" -> l.avgHr; else -> null }
    fun lageVon(l: LangLauf) = lageGeladen[l.sessionId]?.firstOrNull { it.lauf == l.runIdx }?.takeIf { it.ok }
    fun wert(l: LangLauf, k: String): Double? = when (k) {
        "datum" -> l.startedAt?.let { runCatching { java.time.OffsetDateTime.parse(it).toEpochSecond().toDouble() }.getOrNull() }
        "krit" -> krit(l); "dauer" -> l.durationS; "strecke" -> l.distanceM
        "hrStart" -> puls(l).first?.toDouble(); "hrAvg" -> puls(l).second?.toDouble(); "hrEnd" -> puls(l).third?.toDouble()
        "avg" -> l.avgSpeedMps; "max" -> l.maxSpeedMps; "pumps" -> l.pumps?.toDouble(); "rate" -> l.avgPumpHz; "glide" -> l.longestGlideS
        else -> lageSortWert(lageVon(l), k)
    }
    fun sortiert(a: List<LangLauf>): List<LangLauf> = if (sort.isEmpty()) a else a.sortedWith { x, y ->
        val p = wert(x, sort); val q = wert(y, sort)
        when { p == null && q == null -> 0; p == null -> 1; q == null -> -1; auf -> p.compareTo(q); else -> q.compareTo(p) }
    }
    // Reihenfolge in jeder Ansicht: markierte, Vergleichskorb, Rest. Markierte erscheinen ueberall, auch wenn sie dort nicht in den Top n stehen.
    fun anordnen(a: List<LangLauf>, mit: List<LangLauf>, nurBrett: Boolean = false): List<LangLauf> {
        val zusatz = markiert.mapNotNull { k -> (laeufe.orEmpty() + brett + vergleich).firstOrNull { it.key == k } }.filter { !nurBrett || it.placement == "board" }
        val alle = (a + mit + zusatz).distinctBy { it.key }
        return sortiert(markiert.mapNotNull { k -> alle.firstOrNull { it.key == k } }) +
            sortiert(alle.filter { it.key in vgl && it.key !in markiert }) + sortiert(alle.filter { it.key !in vgl && it.key !in markiert })
    }
    val umschalten = { k: String -> markiertText = (if (k in markiert) markiert - k else markiert + k).joinToString(",") }
    val sortieren = { k: String? -> if (k == null) { sort = ""; auf = false } else if (k == sort) auf = !auf else { sort = k; auf = false } }
    val oeffnen = { l: LangLauf -> if (lauf != null) lauf(l.sessionId, l.runIdx, null) else onOpenSession(l.sessionId) }
    val hinterlegt = { l: LangLauf -> when (l.key) { in markiert -> Color(0xFF22D3EE).copy(alpha = 0.2f); in vgl -> Color(0xFFF59E0B).copy(alpha = 0.2f); else -> Color.Transparent } }
    fun datum(l: LangLauf) = shortDate(l.startedAt, l.tz) ?: "–"

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Wahl(AUSWAHL.map { (k, t) -> k to I18n.t(t) }, nach, { nach = it; sort = "" })
            if (foils.size > 1 && nach != "foilwechsel") Wahl(listOf("" to I18n.t("longest.allFoils")) +
                foils.map { "${it.foilId}" to "${it.label ?: I18n.t("longest.noFoil")} (${it.sessions})" } +
                foils.filter { it.foilId > 0 && it.areaCm2 != null }.map { "a${it.foilId}" to I18n.t("longest.similarFoil").replace("{foil}", it.label.orEmpty()) },
                foil, { foil = it; stab = ""; sort = "" })
            val f = foils.firstOrNull { !aehnlich && nach != "foilwechsel" && it.foilId == foilId }
            if (f != null && f.stabs.size > 1) Wahl(listOf("" to I18n.t("longest.allStabs")) + f.stabs.map { "${it.stabId}" to "${it.label ?: I18n.t("longest.noStab")} (${it.sessions})" },
                stab, { stab = it; sort = "" })
        }
        if (andereMoeglich) Row(Modifier.clickable { andereAn = !andereAn }, verticalAlignment = Alignment.CenterVertically) {
            Checkbox(checked = andereAn, onCheckedChange = { andereAn = it })
            Text(I18n.t("longest.withOthers"), style = MaterialTheme.typography.bodyMedium)
        }
        if (andere) Text(I18n.t("longest.othersHint"), style = MaterialTheme.typography.bodyMedium, color = grau)
        HINWEIS[nach]?.let { Text(I18n.t(it), style = MaterialTheme.typography.bodyMedium, color = grau) }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf(5, 10, 20).forEach { k -> FilterChip(selected = n == k, onClick = { n = k }, label = { Text(I18n.t("longest.top").replace("{n}", "$k")) }, colors = cyanChipColors()) }
            if (markiert.isNotEmpty()) TextButton(onClick = { markiertText = "" }) { Text(I18n.t("longest.unmark").replace("{n}", "${markiert.size}")) }
        }
        Text(I18n.t("longest.markHint"), style = MaterialTheme.typography.bodyMedium, color = grau)

        val liste = laeufe
        if (fehler) Text(I18n.t("profile.error"), color = MaterialTheme.colorScheme.error)
        else if (liste == null) Box(Modifier.fillMaxWidth().padding(24.dp)) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
        else if (liste.isEmpty()) Text(I18n.t("longest.none"), color = grau)
        else {
            val reihe = anordnen(liste, vergleich)
            LaufTabelle(reihe, liste, vgl, nach, ::krit, sort, auf, sortieren, umschalten, oeffnen, hinterlegt, ::datum)
            HrStreifenLaeufe(reihe.mapNotNull { l -> sessionsGeladen[l.sessionId]?.let { x -> x.segs.getOrNull(l.runIdx)?.let { g ->
                HrEintrag(l.key, (l.fahrer?.let { "$it · " } ?: "") + datum(l) + " #${l.runIdx + 1}", x.hr, g, hinterlegt(l)) } } }, umschalten)
            if (brett.isNotEmpty()) Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(vertical = 10.dp)) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(I18n.t("sd.attitudePerRun").uppercase(), style = MaterialTheme.typography.labelMedium, color = grau, modifier = Modifier.weight(1f))
                        KorrekturUmschalter(korr) { korr = it }
                    }
                    LagePhasenTabelle(
                        vorneSpalten = listOf(LageSpalte(I18n.t("longest.session"), 120, "datum"), LageSpalte(I18n.t("sd.colDuration"), 60, "dauer"),
                            LageSpalte(I18n.t("sd.colDistance"), 64, "strecke")),
                        korr = korr, sortKey = sort.ifEmpty { null }, sortAuf = auf, onSort = { sortieren(it) },
                        zeilen = anordnen(brett, vergleich.filter { it.placement == "board" }, true).map { l ->
                            LageTabZeile(key = l.key, k = lageGeladen[l.sessionId]?.firstOrNull { it.lauf == l.runIdx }, geladen = l.sessionId in lageGeladen,
                                vorne = listOf(
                                    { Text("${datum(l)} · #${l.runIdx + 1}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary,
                                        modifier = Modifier.clickable { oeffnen(l) }) },
                                    { Text(l.durationS?.let { fmtLaufDauer(it) } ?: "–", style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold) },
                                    { Text(l.distanceM?.let { "${Math.round(it)} m" } ?: "–", style = MaterialTheme.typography.bodySmall) }),
                                markiert = l.key in markiert, onClick = { umschalten(l.key) })
                        })
                    LaufLegende()
                }
            }
        }
    }
}

@Composable
private fun LaufTabelle(reihe: List<LangLauf>, liste: List<LangLauf>, vgl: Set<String>, nach: String, krit: (LangLauf) -> Double?, sort: String, auf: Boolean,
                        onSort: (String?) -> Unit, onMarkieren: (String) -> Unit, onOeffnen: (LangLauf) -> Unit, farbe: (LangLauf) -> Color, datum: (LangLauf) -> String) {
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    class Sp(val key: String, val kopf: String, val breite: Int, val text: (LangLauf) -> String)
    fun kmh(v: Double?) = v?.let { "%.1f".format(it * 3.6) } ?: "–"
    val spalten = buildList {
        KRIT_KOPF[nach]?.let { k -> add(Sp("krit", I18n.t(k), if (nach == "foilwechsel") 150 else 72) { l ->
            if (nach == "foilwechsel") l.foil ?: "–" else krit(l)?.let { v -> if (nach == "effizienz") "%.1f m".format(v) else kmh(v) } ?: "–" }) }
        add(Sp("dauer", I18n.t("sd.colDuration"), 60) { l -> l.durationS?.let { fmtLaufDauer(it) } ?: "–" })
        add(Sp("strecke", I18n.t("sd.colDistance"), 68) { l -> l.distanceM?.let { "${Math.round(it)} m" } ?: "–" })
        add(Sp("hrStart", I18n.t("sd.colHrStart"), 60) { l -> puls(l).first?.toString() ?: "–" })
        add(Sp("hrAvg", I18n.t("sd.colHrAvg"), 60) { l -> puls(l).second?.toString() ?: "–" })
        add(Sp("hrEnd", I18n.t("sd.colHrEnd"), 60) { l -> puls(l).third?.toString() ?: "–" })
        add(Sp("avg", I18n.t("sd.colAvg"), 64) { l -> kmh(l.avgSpeedMps) })
        add(Sp("max", I18n.t("longest.max"), 64) { l -> kmh(l.maxSpeedMps) })
        add(Sp("pumps", I18n.t("sd.colPumps"), 60) { l -> l.pumps?.toString() ?: "–" })
        add(Sp("rate", "Ø ${PumpUnit.unitLabel()}", 72) { l -> PumpUnit.fmtValue(l.avgPumpHz) })
        add(Sp("glide", I18n.t("sd.colGlide"), 72) { l -> l.longestGlideS?.let { "%.1f s".format(it) } ?: "–" })
    }
    val stil = MaterialTheme.typography.bodySmall
    @Composable fun Kopf(key: String?, text: String, breite: Int) {
        val an = key != null && key == sort
        Text(text + if (an) (if (auf) " ▲" else " ▼") else "", Modifier.width(breite.dp).clickable { onSort(key) }.padding(horizontal = 4.dp, vertical = 6.dp),
            style = MaterialTheme.typography.labelSmall, maxLines = 2, color = if (an) MaterialTheme.colorScheme.primary else grau)
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.horizontalScroll(rememberScrollState()).padding(8.dp)) {
            Row(verticalAlignment = Alignment.Bottom) {
                Kopf(null, "#", 28); Kopf("datum", I18n.t("longest.session"), 130)
                spalten.forEach { Kopf(it.key, it.kopf, it.breite) }
            }
            reihe.forEach { l ->
                HorizontalDivider()
                Row(Modifier.background(farbe(l)).clickable { onMarkieren(l.key) }.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    // Rang in der gelieferten Liste, bleibt beim Hochschieben stehen; Laeufe aus dem Vergleichskorb: „V"
                    val rang = liste.indexOfFirst { it.key == l.key }
                    Text(if (rang >= 0) "${rang + 1}" else if (l.key in vgl) "V" else "–", Modifier.width(28.dp).padding(horizontal = 4.dp), style = stil, color = grau)
                    Column(Modifier.width(130.dp).clickable { onOeffnen(l) }.padding(horizontal = 4.dp)) {
                        Text("${datum(l)} · #${l.runIdx + 1}", style = stil, color = MaterialTheme.colorScheme.primary, maxLines = 1)
                        l.fahrer?.let { Text(it, style = stil, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis,
                            color = if (teamDunkel()) Color(0xFFFCD34D) else Color(0xFFB45309)) }
                    }
                    spalten.forEach { sp -> Text(sp.text(l), Modifier.width(sp.breite.dp).padding(horizontal = 4.dp), style = stil, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        fontWeight = if (sp.key == "krit" || sp.key == "hrAvg" || (nach == "dauer" && sp.key == "dauer")) FontWeight.SemiBold else FontWeight.Normal) }
                }
            }
        }
    }
}
