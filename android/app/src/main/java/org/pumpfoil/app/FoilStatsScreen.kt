package org.pumpfoil.app

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt

// Foil-Statistik (spiegelt web/FoilStats): Community-Vergleich je Foil — welche Werte
// werden mit welchem Material gefahren. Mobil als Cards statt breiter Tabelle;
// Sortierung über Chips (wie die sortierbaren Web-Spalten), leere Werte immer unten.
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FoilStatsScreen(onBack: () -> Unit, onWatchStats: () -> Unit = {},
                    onFoil: (FoilStat) -> Unit = {}) {
    var rows by remember { mutableStateOf<List<FoilStat>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var sortKey by remember { mutableStateOf("sessions") }
    var sortAsc by remember { mutableStateOf(false) }

    // „Nur mit Handy am Brett" — wie die PWA (FoilStats.tsx, Jan 22.09.), direkt ueber der Liste.
    var nurBrett by remember { mutableStateOf(false) }
    var minLauf by remember { mutableStateOf(0) }   // Minuten; 0 = alle Laeufe (Web 18.11.2026)
    LaunchedEffect(nurBrett, minLauf) {
        rows = null
        try { rows = Api.foilStats(nurBrett, minLauf * 60, mitScoot = true) } catch (e: Exception) { error = e.message; rows = emptyList() }
    }

    Scaffold(topBar = {
        TopAppBar(
            title = { Text(I18n.t("profile.stats")) },
            navigationIcon = {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = I18n.t("a11y.back"))
                }
            },
            actions = {
                // Wie im Web: oben rechts zur jeweils anderen Statistik.
                TextButton(onClick = onWatchStats) { Text(I18n.t("watchStats.title")) }
                FeedbackKnopf()   // ganz rechts, wie auf den Haupt-Tabs
            },
        )
    }) { pad ->
        val list = rows
        if (list == null) {
            Box(Modifier.padding(pad).fillMaxSize()) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
            return@Scaffold
        }
        val sorted = remember(list, sortKey, sortAsc) {
            sortStats(list, sortAsc, nameKey = if (sortKey == "name") ({ f: FoilStat -> "${f.brand} ${f.model} ${f.size}".lowercase() }) else null) {
                when (sortKey) {
                    "sessions" -> it.sessions.toDouble()
                    "users" -> it.users.toDouble()
                    "speed" -> it.avgSpeedKmh
                    "mpp" -> it.metersPerPump
                    "best" -> it.bestDistanceM
                    "dur" -> it.bestDurationS
                    "hz" -> it.avgPumpHz
                    "low" -> it.lowEndKmh
                    else -> it.sessions.toDouble()
                }
            }
        }
        fun sel(k: String) { if (sortKey == k) sortAsc = !sortAsc else { sortKey = k; sortAsc = (k == "name") } }
        LazyColumn(Modifier.padding(pad).fillMaxSize().padding(horizontal = 12.dp)) {
            item {
                Row(Modifier.fillMaxWidth().clickable { nurBrett = !nurBrett }.padding(top = 4.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(checked = nurBrett, onCheckedChange = { nurBrett = it })
                    Text(I18n.t("foilStats.onlyBoard"), style = MaterialTheme.typography.bodyMedium)
                }
            }
            item {
                androidx.compose.foundation.layout.Row(
                    Modifier.fillMaxWidth().horizontalScroll(androidx.compose.foundation.rememberScrollState()),
                    horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(6.dp)) {
                    listOf(0, 1, 3, 5, 10, 30).forEach { m ->
                        androidx.compose.material3.FilterChip(selected = minLauf == m, onClick = { minLauf = m },
                            label = { Text(if (m == 0) I18n.t("foilStats.minRunAll") else I18n.t("foilStats.minRunAb").replace("{min}", "$m")) },
                            colors = cyanChipColors())
                    }
                }
                if (minLauf > 0) Text(I18n.t("foilStats.minRunHint").replace("{min}", "$minLauf"),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            item {
                Text(I18n.t("foilStats.hint"),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 8.dp))
                // Low End (Web 01.11.2026): was der Wert misst
                Text(I18n.t("foilStats.lowEndHint"),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 4.dp))
                Text(I18n.t("foilStats.scootHint"),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
            }
            item {
                Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(bottom = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    sortChip("Foil", "name", sortKey, sortAsc, ::sel)
                    sortChip(I18n.t("nav.sessions"), "sessions", sortKey, sortAsc, ::sel)
                    sortChip(I18n.t("foilstats.riders"), "users", sortKey, sortAsc, ::sel)
                    sortChip("Ø km/h", "speed", sortKey, sortAsc, ::sel)
                    sortChip("m/Pump", "mpp", sortKey, sortAsc, ::sel)
                    sortChip(I18n.t("foilstats.bestKm"), "best", sortKey, sortAsc, ::sel)
                    sortChip(I18n.t("rec.longestRun"), "dur", sortKey, sortAsc, ::sel)
                    sortChip("Ø ${PumpUnit.unitLabel()}", "hz", sortKey, sortAsc, ::sel)
                    sortChip(I18n.t("foilStats.colLowEnd"), "low", sortKey, sortAsc, ::sel)
                }
            }
            error?.let { e -> item { Text(e, color = MaterialTheme.colorScheme.error) } }
            if (list.isEmpty() && error == null) {
                item { Text(I18n.t("common.noData"), color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(8.dp)) }
            }
            items(sorted, key = { it.foilId }) { s -> statCard(s, onFoil) }
        }
    }
}

// Sortier-Chip: ausgewählt = gefüllt + Richtungspfeil; erneutes Tippen dreht die Richtung.
@Composable
fun sortChip(label: String, key: String, sortKey: String, sortAsc: Boolean, onSelect: (String) -> Unit) {
    FilterChip(selected = sortKey == key, onClick = { onSelect(key) },
        label = { Text(if (sortKey == key) "$label ${if (sortAsc) "↑" else "↓"}" else label) },
        colors = cyanChipColors())
}

// Nach Kennzahl sortieren; Einträge ohne Wert immer unten (wie web/SortableTable).
fun <T> sortStats(list: List<T>, asc: Boolean, nameKey: ((T) -> String)? = null, key: (T) -> Double?): List<T> {
    if (nameKey != null) {
        val s = list.sortedBy(nameKey)
        return if (asc) s else s.reversed()
    }
    val (has, none) = list.partition { key(it) != null }
    val s = has.sortedBy { key(it)!! }
    return (if (asc) s else s.reversed()) + none
}

@Composable
private fun statCard(s: FoilStat, onFoil: (FoilStat) -> Unit = {}) {
    // Nutzer-Vorschlag (04.09.): das Foil anklickbar machen und dahinter alle Sessions
    // damit zeigen. In der PWA seit dem 04.09., in den Apps bis 07.09. vergessen.
    Card(Modifier.fillMaxWidth().padding(bottom = 10.dp).clickable { onFoil(s) }) {
        Column(Modifier.padding(12.dp)) {
            Text("${s.brand} ${s.model} ${s.size}", fontWeight = FontWeight.SemiBold)
            kennzahlen(s.sessions, s.laeufe, s.users, s.avgSpeedKmh, s.metersPerPump, s.avgPumpHz, s.bestDistanceM, s.bestDurationS)
            Column(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                metric(s.lowEndKmh?.let { "%.1f km/h".format(it) } ?: "–", I18n.t("foilStats.colLowEnd"))
                if (s.lowEndKmh == null) Text(I18n.t("foilStats.lowEndWenig").replace("{fahrer}", "${s.lowEndFahrer}").replace("{laeufe}", "${s.lowEndLaeufe}"),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            }
            // Zweiter Block: dasselbe Foil am Foil Scooter (Web: zweite Tabellenzeile, Jan 18.11.2026).
            s.scoot?.let { c ->
                HorizontalDivider(Modifier.padding(top = 12.dp))
                Text("↳ ${I18n.t("cls.sport.foil_scoot")}", style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp))
                kennzahlen(c.sessions, c.laeufe, c.users, c.avgSpeedKmh, c.metersPerPump, c.avgPumpHz, c.bestDistanceM, c.bestDurationS)
            }
        }
    }
}

@Composable
private fun kennzahlen(sessions: Int, laeufe: Int?, users: Int, speed: Double?, mpp: Double?, hz: Double?,
                       best: Double?, dur: Double?) {
    Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        metric("$sessions" + (laeufe?.let { " · ${I18n.t("foilStats.runsN").replace("{n}", "$it")}" } ?: ""), I18n.t("nav.sessions"))
        metric("$users", I18n.t("foilstats.riders"))
        metric(speed?.let { "%.1f".format(it) } ?: "–", "Ø km/h")
    }
    Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        metric(mpp?.let { "%.1f".format(it) } ?: "–", "m/Pump", Modifier.weight(1f))
        metric(PumpUnit.fmtValue(hz), "Ø ${PumpUnit.unitLabel()}", Modifier.weight(1f))
    }
    // Die beiden Bestwerte eines Laufs als Paar (Nutzerwunsch 30.08.: "best time and
    // distance for each different foil") — Strecke und Zeit gehoeren zusammen.
    Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        metric(best?.let { "%.2f".format(it / 1000) } ?: "–", I18n.t("foilstats.bestKm"), Modifier.weight(1f))
        metric(dur?.let { fmtRunDur(it) } ?: "–", I18n.t("rec.longestRun"), Modifier.weight(1f))
    }
}

// m:ss wie in den Rekord-Kacheln der Startseite.
private fun fmtRunDur(sec: Double): String = fmtLaufDauer(sec)

@Composable
private fun metric(value: String, label: String, modifier: Modifier = Modifier) {
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        Text(value, fontWeight = FontWeight.Medium, color = MaterialTheme.colorScheme.primary)
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Suppress("unused")
private fun roundKm(m: Double) = (m / 1000).roundToInt()
