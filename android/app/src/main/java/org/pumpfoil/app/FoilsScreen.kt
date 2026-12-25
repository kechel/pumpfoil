package org.pumpfoil.app

import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.OutlinedButton
import kotlinx.serialization.json.contentOrNull
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.RadioButtonUnchecked
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlin.math.roundToInt

// Foil-Katalog (spiegelt web/Foils): durchsuchen, „meine" merken (Haken), eines als
// Standard (Stern). Persistiert via PUT /api/settings (my_foils, foil_id).
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FoilsScreen(onBack: () -> Unit = {}, onSetup: () -> Unit = {},
                // Ausruestung (App-Port Phase 7, 04.11.2026): "foils" = nur der Foil-Teil (Katalog nur ueber die Suche),
                // "sport" = Standard-Sportart, Sportarten an der Uhr und Ausruestung je Sportart; "alle" = die alte Seite.
                teil: String = "alle", eingebettet: Boolean = false) {
    var foils by remember { mutableStateOf<List<Foil>?>(null) }
    var brands by remember { mutableStateOf<List<String>>(emptyList()) }
    var brand by remember { mutableStateOf("") }
    var query by remember { mutableStateOf("") }
    var mine by remember { mutableStateOf<Set<Int>>(emptySet()) }
    var def by remember { mutableStateOf<Int?>(null) }
    // Standard-Sportart neuer Sessions (docs/sport-classification.md). Sitzt hier und nicht in den
    // Einstellungen, weil die PWA es auch hier hat (Foils.tsx) — gleiche Stelle, gleiche Erwartung.
    var defSport by remember { mutableStateOf("pumpfoil") }
    // Sportarten an der Uhr (19.10.2026): Standard immer dabei, die uebrigen hier anwaehlen.
    var mySports by remember { mutableStateOf<List<String>>(emptyList()) }
    var rangSport by remember { mutableStateOf("") }
    val ctxRang = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    // Nur fuer den Teil „Sportarten": die Ausruestung je Sportart braucht Stabs, Boards und Mastlaengen.
    var stabs by remember { mutableStateOf<List<StabBrief>?>(null) }
    var boards by remember { mutableStateOf<List<BoardBrief>>(emptyList()) }
    var myStabs by remember { mutableStateOf<List<Int>>(emptyList()) }
    var myMasts by remember { mutableStateOf<List<Int>>(emptyList()) }

    LaunchedEffect(Unit) {
        try {
            foils = Api.foils()
            brands = try { Api.foilBrands() } catch (_: Exception) { emptyList() }
            val s = Api.settings()
            mine = (s["my_foils"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull } ?: emptyList()).toSet()
            def = s["foil_id"]?.jsonPrimitive?.intOrNull
            defSport = s["default_sport_class"]?.jsonPrimitive?.contentOrNull ?: "pumpfoil"
            standardSport = defSport
            rangSport = s["rangliste_sport"]?.jsonPrimitive?.contentOrNull ?: ""
            mySports = s["my_sports"]?.jsonArray?.mapNotNull { it.jsonPrimitive.contentOrNull } ?: emptyList()
            if (teil == "sport") {
                myStabs = s["my_stabs"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull } ?: emptyList()
                myMasts = s["my_masts"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull } ?: emptyList()
                stabs = try { Api.stabs() } catch (_: Exception) { emptyList() }
                boards = try { Api.boards() } catch (_: Exception) { emptyList() }
            }
        } catch (_: Exception) { foils = emptyList() }
    }

    fun persist(newMine: Set<Int>, newDef: Int?) {
        mine = newMine; def = newDef
        scope.launch {
            try {
                Api.saveSettings(buildJsonObject {
                    put("my_foils", buildJsonArray { newMine.sorted().forEach { add(it) } })
                    if (newDef == null) put("foil_id", JsonNull) else put("foil_id", newDef)
                })
            } catch (_: Exception) {}
        }
    }

    val inhalt: @Composable (androidx.compose.foundation.layout.PaddingValues) -> Unit = inhalt@{ pad ->
        val list = foils
        if (list == null) {
            Box(Modifier.padding(pad).fillMaxSize()) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
            return@inhalt
        }
        val filtered = list.filter { f ->
            (brand.isEmpty() || f.brand == brand) &&
                (query.isBlank() || gearMatches("${f.brand} ${f.model} ${f.size} ${f.aliases ?: ""}", query))
        }
        val mineList = filtered.filter { mine.contains(it.id) }.sortedByDescending { it.id == def }
        val restList = filtered.filter { !mine.contains(it.id) }
        // Katalog nur ueber die Suche (Jan, 04.11.2026, wie Foils.tsx): ohne Suchbegriff/Marke stehen nur die eigenen da.
        val sucht = query.isNotBlank() || brand.isNotEmpty()

        LazyColumn(Modifier.padding(pad).fillMaxSize().padding(horizontal = 12.dp)) {
            if (teil == "alle") {
                item {
                    // Wie in der PWA (Foils.tsx:100): von hier geht es ins detaillierte Setup.
                    TextButton(onClick = onSetup, modifier = Modifier.padding(top = 8.dp)) {
                        Text("${I18n.t("foils.toSetup")} \u2192")
                    }
                }
            }
            // Standard-Sportart und Sportarten an der Uhr: gelten fuer die naechste Aufnahme und gehoeren damit zur
            // Ausruestungs-Vorbereitung (wie in der PWA). Im neuen Aufbau ein eigener Reiter „Sportarten".
            if (teil == "alle" || teil == "sport") {
            item {
                Column(Modifier.padding(top = 8.dp)) {
                    Text(I18n.t("foils.defaultSport"), style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(4.dp))
                    var openSport by remember { mutableStateOf(false) }
                    Box {
                        OutlinedButton(onClick = { openSport = true }) {
                            Text(I18n.t("cls.sport.$defSport"), maxLines = 1)
                            Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
                        }
                        DropdownMenu(expanded = openSport, onDismissRequest = { openSport = false }) {
                            sortiereSports(SPORTS).forEach { sp ->
                                DropdownMenuItem(text = { Text(I18n.t("cls.sport.$sp")) }, onClick = {
                                    openSport = false
                                    defSport = sp
                                    scope.launch {
                                        try { Api.saveSettings(buildJsonObject { put("default_sport_class", sp) }) }
                                        catch (_: Exception) {}
                                    }
                                })
                            }
                        }
                    }
                    Text(I18n.t("foils.defaultSportHint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                    // Standard-Ansicht der Ranglisten (Web 08.11.2026): Pumpfoil, Foil Scoot oder beides gemischt.
                    Text(I18n.t("foils.rangSport"), style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                    var openRang by remember { mutableStateOf(false) }
                    Box {
                        OutlinedButton(onClick = { openRang = true }) {
                            Text(I18n.t("cls.sport.${rangSport.ifBlank { "pumpfoil" }}"), maxLines = 1)
                            Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
                        }
                        DropdownMenu(expanded = openRang, onDismissRequest = { openRang = false }) {
                            listOf("pumpfoil", "foil_scoot", "pumpfoil+foil_scoot").forEach { sp ->
                                DropdownMenuItem(text = { Text(I18n.t("cls.sport.$sp")) }, onClick = {
                                    openRang = false
                                    val v = if (sp == "pumpfoil") "" else sp
                                    rangSport = v
                                    scope.launch {
                                        try { Api.saveSettings(buildJsonObject { put("rangliste_sport", v) }); RanglistenSport.setze(ctxRang, v) }
                                        catch (_: Exception) {}
                                    }
                                })
                            }
                        }
                    }
                    Text(I18n.t("foils.rangSportHint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                    // Sportarten an der Uhr (19.10.2026, wie das Web).
                    Text(I18n.t("foils.mySports"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 12.dp))
                    @OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
                    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        sortiereSports(SPORTS.filter { it != "other" }).forEach { sp ->
                            FilterChip(
                                selected = sp == defSport || sp in mySports,
                                enabled = sp != defSport,
                                onClick = {
                                    val neu = if (sp in mySports) mySports - sp else mySports + sp
                                    mySports = neu
                                    scope.launch {
                                        try { Api.saveSettings(buildJsonObject { put("my_sports", kotlinx.serialization.json.buildJsonArray { neu.forEach { add(kotlinx.serialization.json.JsonPrimitive(it)) } }) }) }
                                        catch (_: Exception) {}
                                    }
                                },
                                label = { Text(I18n.t("cls.sport.$sp")) },
                            )
                        }
                    }
                    Text(I18n.t("foils.mySportsHint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                }
            }
            }
            if (teil == "sport") {
                // Ausruestung je Sportart (19.10.2026) — bei Sportarten ohne Foil nur das Board (EquipmentJeSport.kt).
                item { EquipmentJeSportKarte(stabs, boards, myStabs, myMasts) }
                item { Spacer(Modifier.height(24.dp)) }
                return@LazyColumn
            }
            item {
                // Hinweis oben im Foils-Teil wie im Web (Foils.tsx `foils.hint`).
                Text(I18n.t("foils.hint"), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 10.dp))
                OutlinedTextField(value = query, onValueChange = { query = it },
                    label = { Text(I18n.t("foils.search")) }, singleLine = true,
                    modifier = Modifier.fillMaxWidth().padding(top = 8.dp))
                if (brands.isNotEmpty()) {
                    Row(Modifier.horizontalScroll(rememberScrollState()).padding(vertical = 8.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilterChip(selected = brand.isEmpty(), onClick = { brand = "" }, label = { Text(I18n.t("sessions.all")) })
                        brands.forEach { b -> FilterChip(selected = brand == b, onClick = { brand = b }, label = { Text(b) }) }
                    }
                }
            }
            if (mineList.isNotEmpty()) {
                item { sectionHeader(I18n.t("foils.mine")) }
                items(mineList, key = { "m${it.id}" }) { f ->
                    foilRow(f, isMine = true, isDefault = f.id == def,
                        onToggleMine = { persist(mine - f.id, if (def == f.id) null else def) },
                        onSetDefault = { persist(if (mine.contains(f.id)) mine else mine + f.id, if (def == f.id) null else f.id) })
                }
            }
            if (teil == "alle" || sucht) {
                item { sectionHeader(if (mineList.isEmpty()) I18n.t("foils.all") else I18n.t("foils.more")) }
                items(restList, key = { "r${it.id}" }) { f ->
                    foilRow(f, isMine = false, isDefault = false,
                        onToggleMine = { persist(mine + f.id, def) },
                        onSetDefault = { persist(mine + f.id, f.id) })
                }
                if (restList.isEmpty()) item {
                    Text(I18n.t("gear.noHits"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 6.dp))
                }
                // „Marke/Größe fehlt?" -> Feedback mit vorbelegtem Text (wie PWA, unter der Liste).
                item { MissingHint(I18n.t("foils.missingFoil"), I18n.t("foils.missingPrefill")) }
            } else {
                item {
                    Text(I18n.t("gear.searchHint"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 8.dp))
                }
            }
            item { Spacer(Modifier.height(24.dp)) }
        }
    }
    if (eingebettet) { inhalt(androidx.compose.foundation.layout.PaddingValues(0.dp)); return }
    Scaffold(topBar = {
        TopAppBar(
            title = { Text(I18n.t("profile.foils")) },
            navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = I18n.t("a11y.back")) } },
            actions = { FeedbackKnopf() },
        )
    }) { pad -> inhalt(pad) }
}

@Composable
private fun sectionHeader(text: String) {
    Text(text, style = MaterialTheme.typography.labelMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
}

@Composable
private fun foilRow(
    f: Foil, isMine: Boolean, isDefault: Boolean,
    onToggleMine: () -> Unit, onSetDefault: () -> Unit,
) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("${f.brand} ${f.model} ${f.size}", style = MaterialTheme.typography.bodyMedium)
            // Neu erschienene Modelle stehen mit 0 im Katalog, solange der Hersteller keine Maße
            // veröffentlicht hat — auswählbar, aber „0 cm² · AR –" wäre eine Falschaussage (wie PWA).
            Text(
                if (!f.hasSpecs) I18n.t("foils.noSpecs")
                else "${f.areaCm2.roundToInt()} cm²  ·  AR ${f.aspectRatio?.let { "%.1f".format(it) } ?: "–"}",
                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            // Zwei Katalog-Kennzeichen: „Dicke geschätzt" (harmloser) und „Maße abgeleitet"
            // (Fläche/Spannweite nicht vollständig veröffentlicht — daran hängt die ganze
            // Leistungsrechnung). Antippen erklärt es; in der PWA ist das der Tooltip.
            if (f.thicknessEstimated || f.specsEstimated) {
                Row(Modifier.padding(top = 2.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (f.thicknessEstimated) EstimateBadge(I18n.t("foils.estimated"), I18n.t("foils.estimatedHint"))
                    if (f.specsEstimated) EstimateBadge(I18n.t("foils.specsEst"), I18n.t("foils.specsEstHint"), specs = true)
                }
            }
        }
        IconButton(onClick = onSetDefault) {
            Icon(if (isDefault) Icons.Filled.Star else Icons.Filled.StarBorder,
                contentDescription = I18n.t("foils.default"),
                tint = if (isDefault) Color(0xFFF59E0B) else MaterialTheme.colorScheme.onSurfaceVariant)
        }
        IconButton(onClick = onToggleMine) {
            Icon(if (isMine) Icons.Filled.CheckCircle else Icons.Filled.RadioButtonUnchecked,
                contentDescription = I18n.t("sessions.mine"),
                tint = if (isMine) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
