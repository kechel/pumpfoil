package org.pumpfoil.app

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*

/*
 * Die drei Privatsphaere-Karten der Einstellungen, portiert aus der PWA (Settings.tsx,
 * PublicProfileCard.tsx) am 25.09.2026 — bis dahin gab es keine davon in der App:
 *
 *  - OEFFENTLICHE FOILER-SEITE: Hauptschalter + Einzelschalter. Der SERVER entscheidet, was auf
 *    der Seite landet (community.foiler_profil liest genau diese Werte); die Karte schreibt sie
 *    nur und filtert nicht selbst, sonst gaebe es zwei Wahrheiten. Die Seite selbst gibt es seit
 *    01.10.2026 auch nativ (FoilerScreen.kt); der Link oeffnet sie dort.
 *  - ORT ANZEIGEN (bis 17.11.2026 „Ort verbergen“) als Voreinstellung fuer ALLE eigenen Aufnahmen, rueckwirkend.
 *
 * Haken = Einwilligung, mehr zu zeigen (Jan, 17.11.2026, wie Spot-Karte und Online-Punkt). Die Server-Schluessel
 * bleiben die Opt-outs (`hide_location`, `hide_time`, `global_events_aus`), die Karten zeigen und speichern sie umgekehrt.
 *  - GETEILTE AUFNAHMEN: jede Aufnahme mit aktivem Teilen-Link, Knopf zum Zuruecknehmen. Die
 *    Karte erscheint nicht, wenn nichts geteilt ist. Wann ein Link erzeugt oder ob er je geoeffnet
 *    wurde, wissen wir nicht — dafuer braeuchte es ein Zugriffsprotokoll, und das waere Tracking.
 */

private val PUBPROF_FELDER = listOf(
    "join", "watch", "foil", "homespot", "records", "media", "spots", "sessions", "titles", "channel",
)

@Composable
fun OeffentlicheSeiteKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current
    val oeffneProfil = LocalOpenFoiler.current
    var werte by remember { mutableStateOf<Map<String, Boolean>?>(null) }
    var eigeneId by remember { mutableStateOf(0) }
    LaunchedEffect(Unit) {
        try {
            val p = Api.settings()["public_profile"] as? JsonObject
            // Fehlt ein Wert, gilt er als an — dieselbe Vorgabe wie settings.DEFAULTS.
            werte = (listOf("enabled") + PUBPROF_FELDER).associateWith { k ->
                p?.get(k)?.jsonPrimitive?.booleanOrNull != false
            }
        } catch (_: Exception) {}
        eigeneId = try { Api.me().id } catch (_: Exception) { 0 }
    }
    val w = werte ?: return
    fun setzen(k: String, v: Boolean) {
        val alt = w
        val neu = w + (k to v)
        werte = neu                              // sofort sichtbar, der Server bestaetigt danach
        scope.launch {
            try {
                Api.saveSettings(buildJsonObject {
                    put("public_profile", buildJsonObject { neu.forEach { (a, b) -> put(a, b) } })
                })
                onSaved()
            } catch (_: Exception) { werte = alt }
        }
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("pubprof.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("pubprof.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("pubprof.enabled"), w["enabled"] == true) { setzen("enabled", it) }
            // Die Einzelschalter nur, wenn die Seite ueberhaupt an ist.
            if (w["enabled"] == true) {
                HorizontalDivider(Modifier.padding(vertical = 8.dp))
                Text(I18n.t("pubprof.fields"), style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                PUBPROF_FELDER.forEach { k ->
                    Haken(I18n.t("pubprof.$k"), w[k] == true) { setzen(k, it) }
                }
                if (eigeneId > 0) {
                    // Seit 01.10.2026 gibt es die Seite nativ (FoilerScreen) — dorthin statt in den
                    // Browser, wo man erst angemeldet sein muesste. Ohne Navigation (sollte nicht
                    // vorkommen) bleibt der Browser-Weg.
                    TextButton(onClick = {
                        oeffneProfil?.invoke(eigeneId)
                            ?: ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("${Api.BASE}/foiler/$eigeneId")))
                    }) { Text(I18n.t("pubprof.view")) }
                }
            }
        }
    }
}

@Composable
fun OrtVerbergenKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var an by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        // Haken = Ort anzeigen; in der DB bleibt `hide_location`.
        an = try { Api.settings()["hide_location"]?.jsonPrimitive?.booleanOrNull != true } catch (_: Exception) { true }
    }
    val wert = an ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("hideloc.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("hideloc.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("hideloc.switch"), wert, aktiv = !busy) { neu ->
                busy = true
                scope.launch {
                    try {
                        Api.saveSettings(buildJsonObject { put("hide_location", !neu) })
                        an = neu; onSaved()
                    } catch (_: Exception) {}
                    busy = false
                }
            }
            // Ausdruecklich, was NICHT verborgen wird — ein Schalter, bei dem man raten muss, wie
            // weit er reicht, ist schlimmer als keiner.
            Text(I18n.t("hideloc.scope"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
            Text(I18n.t("hideloc.single"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp))
        }
    }
}

/**
 * „Uhrzeit anzeigen“ (Web UhrzeitCard in Settings.tsx, 17.11.2026; server/app/zeitverbergen.py): ohne Haken sehen andere
 * von den eigenen Sessions nur den Tag. Standard an; in der DB das Opt-out `hide_time`. Direkt unter „Ort anzeigen“.
 */
@Composable
fun UhrzeitKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var an by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        an = try { Api.settings()["hide_time"]?.jsonPrimitive?.booleanOrNull != true } catch (_: Exception) { true }
    }
    val wert = an ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("hidetime.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("hidetime.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("hidetime.switch"), wert, aktiv = !busy) { neu ->
                busy = true
                scope.launch {
                    try {
                        Api.saveSettings(buildJsonObject { put("hide_time", !neu) })
                        an = neu; onSaved()
                    } catch (_: Exception) {}
                    busy = false
                }
            }
            Text(I18n.t("hidetime.scope"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
        }
    }
}

/**
 * Opt-out globale Events (Web GlobaleEventsCard in Settings.tsx; Jan, 06.11.2026): wer nicht automatisch in den
 * Bestenlisten, der Team-Wertung und den Summen globaler Events stehen will (`global_events_aus`). Direkt unter
 * „Ort verbergen", wie in der PWA.
 */
@Composable
fun GlobaleEventsKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var an by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        // Haken = teilnehmen; in der DB bleibt das Opt-out `global_events_aus`.
        an = try { Api.settings()["global_events_aus"]?.jsonPrimitive?.booleanOrNull != true } catch (_: Exception) { true }
    }
    val wert = an ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("globalev.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("globalev.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("globalev.switch"), wert, aktiv = !busy) { neu ->
                busy = true
                scope.launch {
                    try {
                        Api.saveSettings(buildJsonObject { put("global_events_aus", !neu) })
                        an = neu; onSaved()
                    } catch (_: Exception) {}
                    busy = false
                }
            }
        }
    }
}

/**
 * Opt-out „auf der Spot-Karte als gerade aktiv zaehlen" (Web: AktivAufKarteCard in Settings.tsx;
 * Jan, 14.10.2026). Wirkt nur auf die gruenen Spots; im Gesamtzaehler „N gerade am Pumpen" zaehlt
 * man weiter mit (verraet niemanden). Fehlt der Wert, gilt er als an — wie settings.DEFAULTS.
 * Direkt unter „Ort verbergen", wie in der PWA.
 */
@Composable
fun AktivAufKarteKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var an by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        an = try { Api.settings()["show_active_spot"]?.jsonPrimitive?.booleanOrNull != false } catch (_: Exception) { true }
    }
    val wert = an ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("activespot.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("activespot.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("activespot.switch"), wert, aktiv = !busy) { neu ->
                busy = true
                scope.launch {
                    try {
                        Api.saveSettings(buildJsonObject { put("show_active_spot", neu) })
                        an = neu; onSaved()
                    } catch (_: Exception) {}
                    busy = false
                }
            }
        }
    }
}

/**
 * Gruener Online-Punkt am Profilbild abschaltbar (Web: OnlinePunktCard in Settings.tsx; Jan,
 * 01.10.2026: „bau das mit ins profil ein zum ausstellen, aber erstmal default an fuer alle").
 * Dieselbe Art Entscheidung wie „Ort verbergen" — was sehen andere von mir —, deshalb direkt
 * darunter. Ohne diese Karte koennten Nutzer, die nur die App benutzen, den Punkt nie abschalten.
 * Gespeichert wird sofort (PATCH /api/auth/me), nicht ueber „Speichern".
 */
@Composable
fun OnlinePunktKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var an by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        // Fehlt der Wert (alter Server) oder scheitert der Abruf, gilt der Standard: an.
        an = try { Api.me().showOnline != false } catch (_: Exception) { true }
    }
    val wert = an ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("online.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("online.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("online.switch"), wert, aktiv = !busy) { neu ->
                busy = true
                scope.launch {
                    try {
                        // Den Wert aus der Antwort uebernehmen, nicht den gewuenschten: so steht da,
                        // was der Server wirklich gespeichert hat.
                        an = Api.updateShowOnline(neu).showOnline ?: neu
                        onSaved()
                    } catch (_: Exception) {}
                    busy = false
                }
            }
        }
    }
}

/** Kommentare unter den eigenen Sessions an/aus (Web KommentareCard, 02.11.2026). Aus = fuer alle ausgeblendet. */
@Composable
fun KommentareKarte(onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var an by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        an = try { Api.settings()["comments_off"]?.jsonPrimitive?.booleanOrNull != true } catch (_: Exception) { true }
    }
    val wert = an ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("comments.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("comments.settingHint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            Haken(I18n.t("comments.settingSwitch"), wert, aktiv = !busy) { neu ->
                busy = true
                scope.launch {
                    try {
                        Api.saveSettings(kotlinx.serialization.json.buildJsonObject { put("comments_off", !neu) })
                        an = neu
                        onSaved()
                    } catch (_: Exception) {}
                    busy = false
                }
            }
        }
    }
}

@Composable
fun GeteilteAufnahmenKarte(onOpenSession: ((Int) -> Unit)? = null) {
    val scope = rememberCoroutineScope()
    var zeilen by remember { mutableStateOf<List<GeteilterLink>?>(null) }
    var busy by remember { mutableStateOf<Int?>(null) }
    LaunchedEffect(Unit) { zeilen = try { Api.geteilteLinks() } catch (_: Exception) { emptyList() } }
    val liste = zeilen ?: return
    if (liste.isEmpty()) return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("shared.title"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("shared.hint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
            liste.forEach { z ->
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f).then(
                        if (onOpenSession != null) Modifier.clickable { onOpenSession(z.id) } else Modifier)) {
                        Text(z.startedAt?.let { prettyDate(it, z.tz) } ?: "#${z.id}", fontWeight = FontWeight.Medium)
                        z.placeName?.let {
                            Text(it, style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    OutlinedButton(enabled = busy != z.id, onClick = {
                        busy = z.id
                        scope.launch {
                            try {
                                Api.revokeShareLink(z.id)
                                // Ohne Nachladen: die Zeile verschwindet sofort, das ist die Rueckmeldung.
                                zeilen = zeilen?.filter { it.id != z.id }
                            } catch (_: Exception) {}
                            busy = null
                        }
                    }) { Text(I18n.t("shared.revoke")) }
                }
            }
        }
    }
}

@Composable
private fun Haken(text: String, wert: Boolean, aktiv: Boolean = true, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(enabled = aktiv) { onChange(!wert) },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Checkbox(checked = wert, onCheckedChange = { onChange(it) }, enabled = aktiv)
        Text(text, style = MaterialTheme.typography.bodyMedium)
    }
}


/**
 * Unter dem Gewichtsfeld (Web GewichtExtras in Settings.tsx, 06.10.2026): „vor anderen verbergen" (`weight_hidden`, speichert sofort)
 * und der Verlauf aus den eigenen Sessions.
 */
@Composable
fun GewichtExtras() {
    val scope = rememberCoroutineScope()
    var versteckt by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    var verlauf by remember { mutableStateOf<List<Api.GewichtStand>>(emptyList()) }
    LaunchedEffect(Unit) {
        // Nicht lesbar = Schalter weglassen statt „aus" zu behaupten
        versteckt = try { Api.settings()["weight_hidden"]?.jsonPrimitive?.booleanOrNull == true } catch (_: Exception) { null }
        verlauf = try { Api.weightHistory() } catch (_: Exception) { emptyList() }
    }
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    Text(I18n.t("profile.weightHint"), style = MaterialTheme.typography.bodyMedium, color = grau, modifier = Modifier.padding(top = 6.dp))
    versteckt?.let { an ->
        Haken(I18n.t("profile.weightHide"), an, aktiv = !busy) { neu ->
            busy = true
            scope.launch {
                try { Api.saveSettings(buildJsonObject { put("weight_hidden", neu) }); versteckt = neu } catch (_: Exception) {}
                busy = false
            }
        }
    }
    if (verlauf.isNotEmpty()) {
        val text = verlauf.joinToString(" → ") { p ->
            val kg = if (p.kg % 1.0 == 0.0) "${p.kg.toInt()}" else "${p.kg}"
            val ab = shortDate(p.ab).orEmpty(); val bis = shortDate(p.bis).orEmpty()
            "$kg\u00a0kg (" + (if (bis.isNotEmpty() && bis != ab) "$ab–$bis" else ab) + ")"
        }
        Text("${I18n.t("profile.weightHistory")} $text", style = MaterialTheme.typography.bodyMedium, color = grau, modifier = Modifier.padding(top = 4.dp))
    }
}

/**
 * KI-Zugang (MCP) — die Adresse zum Eintragen und wer gerade Zugriff hat. Portiert aus der PWA
 * (LinkedAccounts.tsx McpCard). Die Liste ist der wichtigere Teil: man kann nur zumachen, was man
 * sieht. Ein schon ausgegebenes Token laesst sich nicht zurueckholen, es laeuft nur ab — das sagt
 * der Hinweis, statt „sofort gesperrt" zu behaupten.
 */
@Composable
fun McpKarte() {
    val scope = rememberCoroutineScope()
    val clipboard = androidx.compose.ui.platform.LocalClipboardManager.current
    var st by remember { mutableStateOf<McpStatus?>(null) }
    var busy by remember { mutableStateOf<String?>(null) }
    var kopiert by remember { mutableStateOf(false) }
    suspend fun laden() { st = try { Api.mcpStatus() } catch (_: Exception) { st } }
    LaunchedEffect(Unit) { laden() }
    val s = st ?: return
    Spacer(Modifier.height(12.dp))
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("mcp.cardTitle"), style = MaterialTheme.typography.titleMedium)
            Text(I18n.t("mcp.cardHint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
            Text(I18n.t("mcp.cardUrlLabel"), style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(s.url, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium,
                    fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace)
                TextButton(onClick = {
                    clipboard.setText(androidx.compose.ui.text.AnnotatedString(s.url)); kopiert = true
                }) { Text(I18n.t(if (kopiert) "mcp.copied" else "mcp.copy")) }
            }
            Text(I18n.t("mcp.cardScope"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 6.dp))
            if (s.verbunden.isEmpty()) {
                Text(I18n.t("mcp.none"), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                Text(I18n.t("mcp.connectedTitle"), style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                s.verbunden.forEach { v ->
                    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(v.name, fontWeight = FontWeight.Medium)
                            val seit = I18n.t("mcp.since").replace("{d}", shortDateFull(v.seit) ?: v.seit)
                            val zuletzt = v.zuletzt?.let { " · " + I18n.t("mcp.last").replace("{d}", shortDateFull(it) ?: it) } ?: ""
                            Text(seit + zuletzt, style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        OutlinedButton(enabled = busy != v.clientId, onClick = {
                            busy = v.clientId
                            scope.launch {
                                try { Api.mcpVerbindungSchliessen(v.clientId); laden() } catch (_: Exception) {}
                                busy = null
                            }
                        }) { Text(I18n.t("mcp.revoke")) }
                    }
                }
                Text(I18n.t("mcp.revokeNote"), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
            }
        }
    }
}
