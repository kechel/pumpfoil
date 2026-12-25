package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

/**
 * Zustand der Einstellungen — EINMAL geladen und von allen Reitern geteilt (App-Port Phase 6, 04.11.2026): wer im Reiter
 * „Ich" das Gewicht aendert und nach „Fahren" wechselt, verliert die Eingabe nicht. Gespeichert wird wie bisher ueber
 * „Speichern" (Gewicht, Zonen, Homespot, Benachrichtigungen); alles andere speichert sich sofort selbst.
 */
class EinstellungenStand(private val ctx: android.content.Context, private val scope: kotlinx.coroutines.CoroutineScope) {
    var loaded by mutableStateOf(false)
    var saved by mutableStateOf(false)

    var weight by mutableStateOf("0")
    // Puls-Zonen: sechs steigende Grenzen (Z1-unten … Z5-oben). Der Server liefert nie leer —
    // ohne eigene Einstellung kommt ein Vorschlag aus dem hoechsten je gemessenen Puls.
    var zonen by mutableStateOf(listOf(95, 114, 133, 152, 171, 190))
    var zonenVorschlag by mutableStateOf(true)
    var homespot by mutableStateOf("")
    var wrist by mutableStateOf("")
    var stance by mutableStateOf("")
    var spots by mutableStateOf<List<String>>(emptyList())
    val snackHost = SnackbarHostState()
    fun flashSaved() { scope.launch { snackHost.showSnackbar(I18n.t("common.saved")) } }
    var nLike by mutableStateOf(true)
    var nAnalyzed by mutableStateOf(true)
    var nRecord by mutableStateOf(true)
    var nChat by mutableStateOf(true)
    var nFriend by mutableStateOf(true)
    var nComment by mutableStateOf(true)   // Kommentare zu meinen Sessions (Web 6fc0a4f8)
    var nReferee by mutableStateOf(true)   // neue Pruefbitten im Referee Board (Web 46c6b99f4)
    var theme by mutableStateOf(ThemeState.mode)
    var lang by mutableStateOf(I18n.lang)
    var pwCur by mutableStateOf("")
    var pwNew by mutableStateOf("")
    var pwMsg by mutableStateOf<Pair<Boolean, String>?>(null)   // (ok, text)
    var pwBusy by mutableStateOf(false)
    var spZonen by mutableStateOf(listOf(8, 12, 16, 20, 24, 28))
    var spZonenVorschlag by mutableStateOf(true)
    var sensitivity by mutableStateOf("normal")
    var pumpUnit by mutableStateOf(PumpUnit.unit)
    var reanalysis by mutableStateOf<ReanalysisProgress?>(null)

    suspend fun laden() {
        try {
            val s = Api.settings()
            weight = (s["weight_kg"]?.jsonPrimitive?.intOrNull ?: 0).toString()
            homespot = s["homespot"]?.jsonPrimitive?.contentOrNull ?: ""
            wrist = s["watch_wrist"]?.jsonPrimitive?.contentOrNull ?: ""
            stance = s["stance"]?.jsonPrimitive?.contentOrNull ?: ""
            (s["hr_zones"] as? kotlinx.serialization.json.JsonArray)
                ?.mapNotNull { it.jsonPrimitive.intOrNull }
                ?.takeIf { it.size == 6 }?.let { zonen = it }
            zonenVorschlag = s["hr_zones_suggested"]?.jsonPrimitive?.booleanOrNull ?: false
            (s["speed_zones"] as? kotlinx.serialization.json.JsonArray)
                ?.mapNotNull { it.jsonPrimitive.intOrNull }
                ?.takeIf { it.size == 6 }?.let { spZonen = it }
            spZonenVorschlag = s["speed_zones_suggested"]?.jsonPrimitive?.booleanOrNull ?: false
            // Dieselben Zahlen fuer die Layout-Vorschauen UND fuer die Wert-Farbe auf der Uhr.
            LayoutScales.aus(s)
            (s["notify_prefs"] as? kotlinx.serialization.json.JsonObject)?.let { np ->
                nLike = np["like"]?.jsonPrimitive?.booleanOrNull ?: true
                nAnalyzed = np["analyzed"]?.jsonPrimitive?.booleanOrNull ?: true
                nRecord = np["record"]?.jsonPrimitive?.booleanOrNull ?: true
                nChat = np["chat"]?.jsonPrimitive?.booleanOrNull ?: true
                nFriend = np["friend"]?.jsonPrimitive?.booleanOrNull ?: true
                nComment = np["comment"]?.jsonPrimitive?.booleanOrNull ?: true
                nReferee = np["referee"]?.jsonPrimitive?.booleanOrNull ?: true
            }
        } catch (_: Exception) {}
        try {
            val p = Api.me()
            sensitivity = p.foilSensitivity ?: "normal"
            pumpUnit = p.pumpUnit ?: "hz"
            PumpUnit.set(ctx, pumpUnit)
        } catch (_: Exception) {}
        spots = try { Api.spots().all } catch (_: Exception) { emptyList() }
        loaded = true
    }

    fun save() {
        scope.launch {
            try {
                Api.saveSettings(buildJsonObject {
                    put("weight_kg", weight.toIntOrNull() ?: 0)
                    put("hr_zones", kotlinx.serialization.json.buildJsonArray {
                        zonen.forEach { add(kotlinx.serialization.json.JsonPrimitive(it)) }
                    })
                    put("speed_zones", kotlinx.serialization.json.buildJsonArray {
                        spZonen.forEach { add(kotlinx.serialization.json.JsonPrimitive(it)) }
                    })
                    put("homespot", homespot)
                    put("notify_prefs", buildJsonObject {
                        // "chat" MUSS mit: notify_prefs wird als Ganzes ersetzt, ein Speichern
                        // von hier hat die im Web gesetzte Chat-Einstellung also still geloescht.
                        put("like", nLike); put("analyzed", nAnalyzed); put("record", nRecord)
                        put("chat", nChat); put("friend", nFriend); put("comment", nComment); put("referee", nReferee)
                    })
                })
                saved = true
                flashSaved()
            } catch (_: Exception) {}
        }
    }
}

@Composable
fun rememberEinstellungenStand(): EinstellungenStand {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val z = remember { EinstellungenStand(ctx, scope) }
    LaunchedEffect(Unit) { z.laden() }
    return z
}

/**
 * Eine Gruppe der Einstellungen — gegliedert wie die Reiter im Web (Settings.tsx): „sprache" (steht in der Uebersicht),
 * „ich", „fahren", „privat", „darstellung", „konto". `mitSpeichern`: der Knopf „Speichern" unter den Gruppen, die
 * Felder dafuer haben.
 */
@Composable
fun EinstellungenTeil(z: EinstellungenStand, teil: String, mitSpeichern: Boolean = true) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    if (!z.loaded) {
        Box(Modifier.fillMaxWidth().padding(24.dp)) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
        return
    }
    fun flashSaved() = z.flashSaved()
    with(z) {
        Column {
            when (teil) {
                "sprache" -> {
                    Text(I18n.t("settings.language"), style = MaterialTheme.typography.labelLarge)
                    Spacer(Modifier.height(4.dp))
                    Dropdown(
                        options = I18n.LANGS.map { it to (I18n.langName(it)) },
                        selected = lang,
                        onSelect = { l -> lang = l; I18n.set(ctx, l); scope.launch { try { Api.updateLanguage(l) } catch (_: Exception) {} } },
                    )
                    Spacer(Modifier.height(16.dp))
                }
                "ich" -> {
                    // Eigener Kanal direkt bei „wer bin ich hier" (Web: unter dem Anzeigenamen).
                    SocialKanalBlock()
                    Spacer(Modifier.height(20.dp))
                    // Gewicht.
                    Text("${I18n.t("settings.weight")} (kg)", style = MaterialTheme.typography.labelLarge)
                    OutlinedTextField(
                        value = weight, onValueChange = { weight = it.filter { c -> c.isDigit() }.take(3); saved = false },
                        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.width(120.dp),
                    )
                    GewichtExtras()   // Hinweis, „vor anderen verbergen", Verlauf (Web 06.10.2026)
                    Spacer(Modifier.height(16.dp))
                    // Homespot.
                    Text(I18n.t("settings.homespot"), style = MaterialTheme.typography.labelLarge)
                    Spacer(Modifier.height(4.dp))
                    Dropdown(
                        options = listOf("" to I18n.t("settings.auto")) + spots.map { it to it },
                        selected = homespot, onSelect = { homespot = it; saved = false },
                    )
                    Spacer(Modifier.height(16.dp))
                    if (mitSpeichern) SpeichernZeile(z)
                }
                "fahren" -> {
                    // Reihenfolge wie im Web (Jan, 02.11.2026): Erkennungs-Empfindlichkeit, Pump-Kadenz, Hand, Zonen.
                    // Persönliche Erkennungs-Empfindlichkeit (nur eigene Ansicht; Server reanalysiert eigene Sessions).
                    Text(I18n.t("foilsens.label"), style = MaterialTheme.typography.labelLarge)
                    Text(I18n.t("foilsens.hint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp, bottom = 6.dp))
                    Dropdown(
                        options = listOf(
                            "normal" to I18n.t("foilsens.normal"),
                            "light" to I18n.t("foilsens.light"),
                            "attempts" to I18n.t("foilsens.attempts"),
                        ),
                        selected = sensitivity,
                        onSelect = onSelect@{ v ->
                            if (v == sensitivity) return@onSelect
                            sensitivity = v
                            scope.launch {
                                try { Api.updateFoilSensitivity(v) } catch (_: Exception) {}
                                if (v == "normal") { reanalysis = null; return@launch }
                                reanalysis = ReanalysisProgress(running = true, done = 0, total = 0)
                                // Fortschritt pollen bis fertig (gecachte Stufen sind sofort durch).
                                repeat(120) {
                                    kotlinx.coroutines.delay(1000)
                                    val p = try { Api.reanalysisProgress() } catch (_: Exception) { null }
                                    reanalysis = p
                                    if (p == null || !p.running) return@launch
                                }
                            }
                        },
                    )
                    reanalysis?.takeIf { it.running }?.let { p ->
                        Text("${p.done}/${if (p.total > 0) p.total else "…"} · ${I18n.t("foilsens.reanalyzing")}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                        if (p.total > 0) {
                            LinearProgressIndicator(progress = { p.done.toFloat() / p.total },
                                modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
                        }
                    }
                    Spacer(Modifier.height(16.dp))
                    // Pump-Kadenz als Hz oder als Pumps pro Minute (reine Anzeige, wirkt sofort überall).
                    Text(I18n.t("pumpunit.label"), style = MaterialTheme.typography.labelLarge)
                    Text(I18n.t("pumpunit.hint"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp, bottom = 6.dp))
                    Dropdown(
                        options = listOf(
                            "hz" to I18n.t("pumpunit.hz"),
                            "ppm" to I18n.t("pumpunit.ppm"),
                        ),
                        selected = pumpUnit,
                        onSelect = onSelect@{ v ->
                            if (v == pumpUnit) return@onSelect
                            pumpUnit = v
                            PumpUnit.set(ctx, v)   // lokal sofort, danach ans Profil (synct zu Web/anderen Geräten)
                            scope.launch { try { Api.updatePumpUnit(v) } catch (_: Exception) {} }
                        },
                    )
                    Spacer(Modifier.height(16.dp))
                    // Handgelenk + Stance (10.10.2026, docs/GROUND-TRUTH.md §4): zusammen = Uhr an der
                    // vorderen oder hinteren Hand. Privat, aendert nichts; speichert sofort wie im Web.
                    Text(I18n.t("rider.ridingTitle"), style = MaterialTheme.typography.labelLarge)
                    Text(I18n.t("rider.ridingHint"), style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(8.dp))
                    Text(I18n.t("rider.wrist"), style = MaterialTheme.typography.bodyMedium)
                    Dropdown(
                        options = listOf("" to I18n.t("rider.notSet"), "left" to I18n.t("rider.wristLeft"), "right" to I18n.t("rider.wristRight")),
                        selected = wrist,
                        onSelect = { v -> wrist = v; scope.launch { try { Api.saveSettings(buildJsonObject { put("watch_wrist", v) }); flashSaved() } catch (_: Exception) {} } },
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(I18n.t("rider.stance"), style = MaterialTheme.typography.bodyMedium)
                    Dropdown(
                        options = listOf("" to I18n.t("rider.notSet"), "regular" to I18n.t("rider.stanceRegular"), "goofy" to I18n.t("rider.stanceGoofy")),
                        selected = stance,
                        onSelect = { v -> stance = v; scope.launch { try { Api.saveSettings(buildJsonObject { put("stance", v) }); flashSaved() } catch (_: Exception) {} } },
                    )
                    if (wrist.isNotEmpty() && stance.isNotEmpty()) {
                        Spacer(Modifier.height(4.dp))
                        Text(
                            I18n.t(if ((wrist == "left") == (stance == "regular")) "rider.handFront" else "rider.handBack"),
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                    Spacer(Modifier.height(16.dp))
                    // Zonen — EIN Block, zweimal benutzt: Puls und Geschwindigkeit funktionieren
                    // identisch (sechs Grenzen = fuenf Zonen). Sie sind die einzige Quelle fuer alle
                    // Plattformen (nur Garmin und Zepp koennen Zonen selbst lesen, Wear OS und watchOS
                    // haben keine API dafuer) und faerben BEIDES: die Zahl auf der Uhr und die
                    // Wert-Grafiken. Doku: docs/COLOR-ZONES.md.
                    ZonenBlock(
                        praefix = "hrz", einheit = "bpm", min = 60, max = 240,
                        werte = zonen, vorschlag = zonenVorschlag,
                        onChange = { w, i -> zonen = zonenRepariert(w, i, 60, 240); zonenVorschlag = false; saved = false },
                        onReset = {
                            scope.launch {
                                try {
                                    Api.saveSettings(buildJsonObject { put("hr_zones", kotlinx.serialization.json.JsonNull) })
                                    // saveSettings gibt nichts zurueck -> den neuen Vorschlag frisch holen.
                                    val r = Api.settings()
                                    (r["hr_zones"] as? kotlinx.serialization.json.JsonArray)
                                        ?.mapNotNull { it.jsonPrimitive.intOrNull }
                                        ?.takeIf { it.size == 6 }?.let { zonen = it }
                                    zonenVorschlag = true
                                    flashSaved()
                                } catch (_: Exception) {}
                            }
                        },
                    )
                    Spacer(Modifier.height(16.dp))
                    ZonenBlock(
                        praefix = "spz", einheit = "km/h", min = 1, max = 80,
                        werte = spZonen, vorschlag = spZonenVorschlag,
                        onChange = { w, i -> spZonen = zonenRepariert(w, i, 1, 80); spZonenVorschlag = false; saved = false },
                        onReset = {
                            scope.launch {
                                try {
                                    Api.saveSettings(buildJsonObject { put("speed_zones", kotlinx.serialization.json.JsonNull) })
                                    val r = Api.settings()
                                    (r["speed_zones"] as? kotlinx.serialization.json.JsonArray)
                                        ?.mapNotNull { it.jsonPrimitive.intOrNull }
                                        ?.takeIf { it.size == 6 }?.let { spZonen = it }
                                    spZonenVorschlag = true
                                    flashSaved()
                                } catch (_: Exception) {}
                            }
                        },
                    )
                    Spacer(Modifier.height(16.dp))
                    if (mitSpeichern) SpeichernZeile(z)
                }
                "privat" -> {
                    // Was sehen andere von mir — oeffentliche Foiler-Seite und „Ort verbergen" direkt
                    // untereinander, wie in der PWA (Jan, 25.09.2026: „das wuerde unter den block mit
                    // Public profile page passen"). Beide speichern sofort, nicht ueber „Speichern".
                    OeffentlicheSeiteKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    OrtVerbergenKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    UhrzeitKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    GlobaleEventsKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    AktivAufKarteKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    OnlinePunktKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    KommentareKarte(onSaved = { flashSaved() })
                    Spacer(Modifier.height(12.dp))
                    GeteilteAufnahmenKarte()
                    Spacer(Modifier.height(16.dp))
                }
                "darstellung" -> {
                    // Theme (lokal, sofort wirksam).
                    Text(I18n.t("settings.design"), style = MaterialTheme.typography.labelLarge)
                    Spacer(Modifier.height(4.dp))
                    Dropdown(
                        options = listOf("auto" to I18n.t("settings.auto"), "light" to I18n.t("settings.light"), "dark" to I18n.t("settings.dark")),
                        selected = theme, onSelect = { theme = it; ThemeState.set(ctx, it) },
                    )
                    Spacer(Modifier.height(16.dp))
                    // Schriftgroesse (Barrierefreiheit) wie Web/iOS: 100 / 120 / 150 %, nur auf diesem Geraet gemerkt.
                    Text(I18n.t("fontscale.label"), style = MaterialTheme.typography.labelLarge)
                    Spacer(Modifier.height(4.dp))
                    Dropdown(options = listOf("100", "120", "150").map { it to "$it %" },
                        selected = ThemeState.schrift, onSelect = { ThemeState.setSchrift(ctx, it) })
                    Text(I18n.t("fontscale.hint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp))
                    Spacer(Modifier.height(16.dp))
                    // Push-Benachrichtigungen.
                    Text(I18n.t("settings.notifications"), style = MaterialTheme.typography.labelLarge)
                    ToggleRow(I18n.t("settings.nLikes"), nLike) { nLike = it; saved = false }
                    ToggleRow(I18n.t("settings.nAnalyzed"), nAnalyzed) { nAnalyzed = it; saved = false }
                    ToggleRow(I18n.t("settings.nRecord"), nRecord) { nRecord = it; saved = false }
                    ToggleRow(I18n.t("settings.nChat"), nChat) { nChat = it; saved = false }
                    ToggleRow(I18n.t("notif.typeFriend"), nFriend) { nFriend = it; saved = false }
                    ToggleRow(I18n.t("notif.typeComment"), nComment) { nComment = it; saved = false }
                    ToggleRow(I18n.t("notif.typeReferee"), nReferee) { nReferee = it; saved = false }
                    Spacer(Modifier.height(20.dp))
                    if (mitSpeichern) SpeichernZeile(z)
                }
                "konto" -> {
                    // Passwort ändern (wie PWA-Settings).
                    Text(I18n.t("profile.changePw"), style = MaterialTheme.typography.labelLarge)
                    Text(I18n.t("profile.changePwHint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp, bottom = 6.dp))
                    OutlinedTextField(
                        value = pwCur, onValueChange = { pwCur = it; pwMsg = null },
                        singleLine = true, label = { Text(I18n.t("profile.curPw")) },
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(
                        value = pwNew, onValueChange = { pwNew = it; pwMsg = null },
                        singleLine = true, label = { Text(I18n.t("profile.newPw")) },
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    Button(
                        onClick = {
                            pwMsg = null
                            if (pwNew.length < 8) { pwMsg = false to I18n.t("profile.pwMin"); return@Button }
                            pwBusy = true
                            scope.launch {
                                try {
                                    Api.changePassword(pwCur, pwNew)
                                    pwMsg = true to I18n.t("profile.pwChanged"); pwCur = ""; pwNew = ""
                                } catch (e: Exception) {
                                    pwMsg = false to (if ((e.message ?: "").contains("400")) I18n.t("profile.pwWrong") else I18n.t("profile.error"))
                                }
                                pwBusy = false
                            }
                        },
                        enabled = !pwBusy && pwCur.isNotBlank() && pwNew.isNotBlank(),
                    ) { Text(I18n.t("profile.changePw")) }
                    pwMsg?.let { (ok, text) ->
                        Text(text, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp),
                            color = if (ok) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error)
                    }
                    Spacer(Modifier.height(16.dp))
                    // KI-Zugaenge (MCP) unter Konto, kein eigener Reiter mehr unter Uhr & Konten (Web 3139830a2, 22.11.2026).
                    McpKarte()
                    Spacer(Modifier.height(16.dp))
                }
            }
        }
    }
}

/** Knopf „Speichern" fuer die Felder, die nicht sofort speichern (Gewicht, Zonen, Homespot, Benachrichtigungen). */
@Composable
fun SpeichernZeile(z: EinstellungenStand) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp)) {
        Button(onClick = { z.save() }) { Text(I18n.t("common.save")) }
        if (z.saved) { Spacer(Modifier.width(12.dp)); Text(I18n.t("common.saved"), color = MaterialTheme.colorScheme.primary) }
    }
}


@Composable
private fun ToggleRow(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

// internal statt private: die Datenfelder-Seite nutzt dieselbe Auswahl (Aktivitätstyp, seit
// 02.09. dort). Zwei Kopien desselben Dropdowns waeren die schlechtere Wahl.
@Composable
internal fun Dropdown(options: List<Pair<String, String>>, selected: String, onSelect: (String) -> Unit,
                      modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    val label = options.firstOrNull { it.first == selected }?.second ?: selected.ifBlank { "—" }
    Box(modifier) {
        OutlinedButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) {
            Text(label, Modifier.weight(1f), maxLines = 1)
            Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { (id, lbl) ->
                DropdownMenuItem(text = { Text(lbl) }, onClick = { onSelect(id); open = false })
            }
        }
    }
}


/** Zonen-Farben Z1…Z5 (Spiegel von ZONE_COLORS in LayoutRender.kt / watchLayout.ts). */
private val ZONEN_FARBEN = listOf(
    androidx.compose.ui.graphics.Color(0xFF3B82F6), androidx.compose.ui.graphics.Color(0xFF22C55E),
    androidx.compose.ui.graphics.Color(0xFFEAB308), androidx.compose.ui.graphics.Color(0xFFF97316),
    androidx.compose.ui.graphics.Color(0xFFEF4444),
)

/** Grenzen muessen streng steigen. Statt eine Eingabe abzulehnen (und den Nutzer raetseln zu
 *  lassen) die Nachbarn mitschieben — so bleibt jede Zone mindestens 1 bpm breit. Spiegel von
 *  `repariert` in web/src/components/HrZones.tsx. */
// Grenzen muessen streng steigen. Statt eine Eingabe abzulehnen (und den Nutzer raetseln zu
// lassen) die Nachbarn mitschieben — so bleibt jede Zone mindestens 1 breit. Spiegel von
// ZonesCard.tsx und SettingsView.swift.
private fun zonenRepariert(w: List<Int>, i: Int, min: Int, max: Int): List<Int> {
    val out = w.map { it.coerceIn(min, max) }.toMutableList()
    for (k in i + 1 until out.size) out[k] = maxOf(out[k], out[k - 1] + 1)
    for (k in i - 1 downTo 0) out[k] = minOf(out[k], out[k + 1] - 1)
    return out.map { it.coerceIn(min, max) }
}

// Ein Zonen-Block (fuenf Zeilen + Rueckfall-Hinweis/Zuruecksetzen). `praefix` waehlt die
// i18n-Schluessel ("hrz" oder "spz"), damit Puls und Geschwindigkeit dieselbe Oberflaeche haben.
@Composable
private fun ZonenBlock(
    praefix: String, einheit: String, min: Int, max: Int,
    werte: List<Int>, vorschlag: Boolean,
    onChange: (List<Int>, Int) -> Unit, onReset: () -> Unit,
) {
    val stellen = if (max >= 100) 3 else 2
    Text(I18n.t("$praefix.title"), style = MaterialTheme.typography.labelLarge)
    Text(I18n.t("$praefix.hint"), style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(top = 2.dp, bottom = 6.dp))
    ZONEN_FARBEN.forEachIndexed { i, farbe ->
        Row(Modifier.fillMaxWidth().padding(vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(12.dp).clip(CircleShape).background(farbe))
            Spacer(Modifier.width(8.dp))
            Text(I18n.t("$praefix.z${i + 1}"), Modifier.width(120.dp),
                style = MaterialTheme.typography.bodyMedium)
            OutlinedTextField(
                value = werte[i].toString(),
                onValueChange = { v ->
                    val n = v.filter { c -> c.isDigit() }.take(stellen).toIntOrNull() ?: 0
                    onChange(werte.toMutableList().also { it[i] = n }, i)
                },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                modifier = Modifier.width(96.dp),
            )
            Text(" – ", style = MaterialTheme.typography.bodyMedium)
            if (i < 4) {
                Text("${werte[i + 1]}", style = MaterialTheme.typography.bodyMedium)
            } else {
                OutlinedTextField(
                    value = werte[5].toString(),
                    onValueChange = { v ->
                        val n = v.filter { c -> c.isDigit() }.take(stellen).toIntOrNull() ?: 0
                        onChange(werte.toMutableList().also { it[5] = n }, 5)
                    },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    modifier = Modifier.width(96.dp),
                )
            }
            Spacer(Modifier.width(6.dp))
            Text(einheit, style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    if (vorschlag) {
        Text(I18n.t("$praefix.isSuggestion").replace("{max}", "${werte[5]}"),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(top = 4.dp))
    } else {
        OutlinedButton(onClick = onReset, modifier = Modifier.padding(top = 4.dp)) {
            Text(I18n.t("$praefix.reset"))
        }
    }
}


/**
 * Eigener YouTube-Kanal fuer den Community-Feed.
 *
 * Speichert sich SELBST (eigener Endpunkt `/api/social/mine`), nicht ueber den
 * „Speichern"-Knopf der Seite — sonst wuerde eine Kanal-Aenderung stumm mitgehen, wenn jemand
 * nur seine Sprache umstellt.
 *
 * Ein eingetragener Kanal landet immer erst als „wartet auf Freigabe"; ein bereits
 * freigegebener bleibt bis dahin live.
 */
@Composable
private fun SocialKanalBlock() {
    val scope = rememberCoroutineScope()
    var stand by remember { mutableStateOf<SocialChannelState?>(null) }
    var url by remember { mutableStateOf("") }
    var fehler by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { stand = try { Api.socialMine() } catch (_: Exception) { null } }

    Text(I18n.t("social.channelTitle"), style = MaterialTheme.typography.titleMedium)
    Text(I18n.t("social.channelHint"), style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp))

    stand?.let { st ->
        val (text, farbe) = when {
            st.blocked -> I18n.t("social.stateBlocked") to MaterialTheme.colorScheme.error
            st.status == "approved" && st.url != null ->
                "✓ ${I18n.t("social.stateApproved")}: ${st.url}" to MaterialTheme.colorScheme.primary
            st.status == "pending" ->
                "${I18n.t("social.statePending")}: ${st.pendingUrl ?: ""}" to MaterialTheme.colorScheme.tertiary
            st.status == "rejected" && st.rejectedReason != null ->
                "${I18n.t("social.stateRejected")}: ${st.rejectedReason}" to MaterialTheme.colorScheme.error
            else -> "" to MaterialTheme.colorScheme.onSurfaceVariant
        }
        if (text.isNotEmpty()) {
            Text(text, style = MaterialTheme.typography.bodyMedium, color = farbe,
                 modifier = Modifier.padding(top = 6.dp))
        }
    }

    OutlinedTextField(
        value = url, onValueChange = { url = it },
        placeholder = { Text("https://www.youtube.com/@deinkanal") },
        singleLine = true,
        modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
    )
    if (fehler.isNotEmpty()) {
        Text(fehler, style = MaterialTheme.typography.bodyMedium,
             color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 4.dp))
    }
    Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Button(
            enabled = !busy && url.isNotBlank(),
            onClick = {
                busy = true; fehler = ""
                scope.launch {
                    try { stand = Api.socialSetChannel(url.trim()); url = "" }
                    catch (_: Exception) { fehler = I18n.t("social.badUrl") }
                    busy = false
                }
            },
        ) { Text(I18n.t(if (stand?.url != null) "social.submitChange" else "social.submit")) }
        if (stand?.url != null) {
            Spacer(Modifier.width(8.dp))
            OutlinedButton(onClick = {
                scope.launch { stand = try { Api.socialRemoveChannel() } catch (_: Exception) { stand } }
            }) { Text(I18n.t("social.remove")) }
        }
    }
}
