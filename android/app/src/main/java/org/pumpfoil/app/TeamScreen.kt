package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.BorderStroke
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Button
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import kotlinx.coroutines.launch

/*
 * Teamseite (01.11.2026, docs/TEAMS.md „Native-Port"), nativ aus web/src/pages/Team.tsx. Mitglieder sehen Bestenlisten,
 * Teamsummen, Logbuch und Events; Angemeldete ohne Mitgliedschaft den freigegebenen Auftritt und — wenn zugelassen —
 * „Beitreten". Was wer sehen darf, entscheidet der Server (`darf_bestenlisten`, `darf_mitglieder`, `chat_scope`).
 * Leitung und Moderatoren verwalten seit 01.12.2026 direkt in den Reitern (Web 6af56dc6/28c8aa9c/c52dd7d8): Events mit
 * „+ Event anlegen", Mitglieder mit Annehmen/Rollen, unter Teilen die Einladungslinks mit QR, „Settings" (nur Leitung) =
 * Grunddaten. Zahnrad und eigener Verwaltungs-Bildschirm entfallen; „N offene Anfragen" springt in den Reiter Mitglieder.
 */

internal val TEAM_ZEITRAEUME = listOf("today" to "period.today", "yesterday" to "period.yesterday", "10d" to "period.10d", "30d" to "period.30d",
    "365d" to "period.365d", "all" to "period.all")

/** Zeitraum-Chip in Teamfarbe (gewaehlt: Flaeche + passende Schrift). */
@Composable
internal fun teamChipFarben(f: TeamFarbe) = FilterChipDefaults.filterChipColors(
    selectedContainerColor = f.flaeche, selectedLabelColor = f.aufFlaeche,
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TeamScreen(
    slug: String,
    onBack: () -> Unit,
    onOpenEvent: (String, Int) -> Unit,
    onOpenSession: (Int) -> Unit,
    onChat: (scope: String, label: String) -> Unit,
    startReiter: String? = null,
    onNeuerSlug: (String) -> Unit = {},
    onGeloescht: () -> Unit = {},
    social: Boolean = true,
) {
    var kopf by remember(slug) { mutableStateOf<TeamInfo?>(null) }
    var fehlt by remember(slug) { mutableStateOf(false) }
    var neuLaden by remember(slug) { mutableIntStateOf(0) }
    var period by remember(slug) { mutableStateOf("30d") }
    var tafeln by remember(slug) { mutableStateOf<List<TeamTafel>?>(null) }
    var stat by remember(slug) { mutableStateOf<TeamStatistik?>(null) }
    var logbuch by remember(slug) { mutableStateOf<List<TeamLogbuchEintrag>?>(null) }
    var events by remember(slug) { mutableStateOf<List<TeamEvent>?>(null) }
    var mitglieder by remember(slug) { mutableStateOf<List<TeamMitglied>?>(null) }
    var dialog by remember { mutableStateOf(false) }
    var austretenFrage by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var meldung by remember(slug) { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current
    val snack = remember { androidx.compose.material3.SnackbarHostState() }
    fun melden(t: String) { scope.launch { snack.currentSnackbarData?.dismiss(); snack.showSnackbar(t) } }
    fun eventsNeu() { scope.launch { events = try { Api.teamEvents(slug) } catch (_: Exception) { events } } }

    LaunchedEffect(slug, neuLaden) {
        try {
            val d = Api.team(slug)
            kopf = d
            mitglieder = if (d.darfMitglieder) try { Api.teamMitglieder(slug) } catch (_: Exception) { null } else null
        } catch (_: Exception) {
            // Erstes Laden, oder nach dem Austreten aus einem nicht oeffentlichen Team: dann ist es nicht mehr sichtbar.
            if (kopf == null || neuLaden > 0) { kopf = null; fehlt = true }
        }
    }
    // Primaeres Team im Kopf (Web e91a9cc8, 11.11.2026): Stand aus „Meine Teams" (primaer/waehlbar kommen von dort).
    var meine by remember(slug) { mutableStateOf<List<TeamKurz>?>(null) }
    LaunchedEffect(slug, neuLaden) { meine = try { Api.teamsMine() } catch (_: Exception) { null } }
    val darf = kopf?.darfBestenlisten == true
    LaunchedEffect(slug, period, darf) {
        if (!darf) { tafeln = null; stat = null; return@LaunchedEffect }
        tafeln = try { Api.teamBestenlisten(slug, period) } catch (_: Exception) { emptyList() }
        stat = try { Api.teamStatistik(slug, period) } catch (_: Exception) { null }
    }
    LaunchedEffect(slug, darf) {
        if (!darf) { logbuch = null; events = null; return@LaunchedEffect }
        logbuch = try { Api.teamLogbuch(slug) } catch (_: Exception) { null }
        events = try { Api.teamEvents(slug) } catch (_: Exception) { null }
    }

    val k = kopf
    val f = teamFarbe(k?.farbe)
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(k?.name ?: I18n.t("team.meine"), maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = {
                    IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = I18n.t("a11y.back")) }
                },
                actions = {
                    // Teamadresse teilen: Mitglieder immer, Fremde nur bei oeffentlichen Bestenlisten (wie Web TeamAdresse).
                    if (k != null && (k.meinStatus == "aktiv" || k.bestenlistenOeffentlich)) {
                        IconButton(onClick = { teilenUrl(ctx, teamWebUrl("/teams/${k.slug}"), k.name) }) {
                            Icon(Icons.Filled.Share, contentDescription = I18n.t("team.teilen"))
                        }
                    }
                    FeedbackKnopf()
                },
            )
        },
        snackbarHost = { androidx.compose.material3.SnackbarHost(snack) },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize()) {
            when {
                fehlt -> Text(I18n.t("team.nichtGefunden"), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
                k == null -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                else -> Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
                    // Reiter wie im Web (Team.tsx, Reihenfolge Jan 01.12.2026): Rekorde, Mitglieder, Events, Settings, Teilen,
                    // Regeln, Logbuch. Mitglieder fuer alle, die sie sehen duerfen, und die Teamleitung; Settings nur Leitung;
                    // Teilen nur fuer aktive Mitglieder. Hier oben, weil „N offene Anfragen" im Kopf den Reiter wechselt.
                    val leiter = k.meineRolle == "leiter"
                    val teamReiter = listOfNotNull(
                        ReiterDef("rekorde", I18n.t("side.records")),
                        if (mitglieder != null || k.verwalter) ReiterDef("mitglieder", I18n.t("team.mitglieder")) else null,
                        ReiterDef("events", I18n.t("tab.events")),
                        if (leiter) ReiterDef("einstellungen", I18n.t("nav.settings")) else null,
                        if (k.meinStatus == "aktiv") ReiterDef("teilen", I18n.t("team.teilen")) else null,
                        ReiterDef("regeln", I18n.t("tab.rules")),
                        ReiterDef("logbuch", I18n.t("tab.logbook")),
                    )
                    var tteil by rememberReiter("team", teamReiter.map { it.id }, "rekorde")
                    // Vorgewaehlter Reiter (nach dem Gruenden bzw. neuer Adresse: Settings), einmal je Aufruf
                    var startGesetzt by remember(slug) { mutableStateOf(false) }
                    if (!startGesetzt) {
                        startGesetzt = true
                        if (startReiter != null && teamReiter.any { it.id == startReiter }) tteil = startReiter
                    }
                    k.bannerUrl?.let { TeamBanner(it, k.bannerFokus, Modifier.padding(bottom = 12.dp)) }

                    // Kopf: Wappen links, Name, darunter Mitglieder · oeffentlich · Sportarten, Beschreibung.
                    Row(verticalAlignment = Alignment.Top) {
                        TeamWappen(k.name, k.logoUrl, k.farbe, 64.dp)
                        Spacer(Modifier.width(14.dp))
                        Column(Modifier.weight(1f)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {   // Name + Herkunft (Web TeamHerkunft)
                                Text(k.name, color = f.akzent, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold,
                                    modifier = Modifier.weight(1f, fill = false))
                                Spacer(Modifier.width(8.dp)); TeamHerkunftZeichen(k.land, gross = true)
                            }
                            Text(
                                listOfNotNull(
                                    I18n.t(if (k.mitgliederAnzahl == 1) "team.mitgliederAnzahl1" else "team.mitgliederAnzahl").replace("{n}", k.mitgliederAnzahl.toString()),
                                    if (k.bestenlistenOeffentlich) I18n.t("team.oeffentlichBadge") else null,
                                    k.sportarten.takeIf { it.isNotEmpty() }?.let { sportartenText(it) },
                                ).joinToString(" · "),
                                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            val ich = meine?.firstOrNull { it.slug == k.slug }
                            if (ich != null && k.meinStatus == "aktiv") {
                                PrimaerTeamMarke(ich, meine.orEmpty().count { it.primaerWaehlbar } > 1, Modifier.padding(top = 6.dp)) {
                                    scope.launch { try { Api.teamPrimaer(k.slug); meine = Api.teamsMine() } catch (_: Exception) {} }
                                }
                            }
                        }
                    }
                    k.beschreibung?.takeIf { it.isNotBlank() }?.let {
                        Text(it, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 8.dp))
                    }
                    if (k.anfragenOffen > 0 || (k.chatScope != null && social)) {
                        FlowRow(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            // Offene Anfragen (nur Leitung/Moderatoren) -> Reiter Mitglieder.
                            if (k.anfragenOffen > 0) {
                                TeamKnopf(
                                    I18n.t(if (k.anfragenOffen == 1) "team.anfragenEins" else "team.anfragenViele")
                                        .replace("{n}", k.anfragenOffen.toString()),
                                    f, onClick = { tteil = "mitglieder" })
                            }
                            // Team-Chat: vorhandener Chatraum nach Scope (nur aktive Mitglieder, nicht unter 13).
                            val cs = k.chatScope
                            if (cs != null && social) {
                                OutlinedButton(onClick = { onChat(cs, I18n.t("team.chatTitel").replace("{name}", k.name)) }) {
                                    Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = null, tint = f.akzent, modifier = Modifier.size(18.dp))
                                    Spacer(Modifier.width(6.dp))
                                    Text(I18n.t("team.chat"))
                                }
                            }
                        }
                    }
                    Box(Modifier.padding(top = 12.dp).fillMaxWidth().height(2.dp).background(f.akzent))

                    Reiterleiste(teamReiter, tteil, { tteil = it }, modifier = Modifier.padding(bottom = 12.dp))

                    if (tteil == "regeln") TeamRegelnInhalt()

                    meldung?.let {
                        Card(Modifier.fillMaxWidth().padding(bottom = 12.dp)) {
                            Text(it, Modifier.padding(12.dp), style = MaterialTheme.typography.bodyMedium)
                        }
                    }

                    if (k.meinStatus == null && k.anmeldungenZulassen) {
                        Box(Modifier.padding(bottom = 12.dp)) { TeamKnopf(I18n.t("team.join.knopf"), f, onClick = { dialog = true }) }
                    }
                    if (k.meinStatus == "angefragt") {
                        Row(Modifier.padding(bottom = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text(I18n.t("team.join.wartet"), style = MaterialTheme.typography.bodyMedium)
                            TextButton(onClick = { austretenFrage = true }) { Text(I18n.t("team.zurueckziehen")) }
                        }
                    }

                    // Einladungen anderer Teams zu ihren Events (Web 2d30a70e): nur offene, Leitung/Moderation nimmt an oder lehnt ab.
                    if (k.verwalter) EventEinladungenKarte(k.slug, onGeaendert = {
                        neuLaden++
                        scope.launch { events = try { Api.teamEvents(slug) } catch (_: Exception) { events } }
                    })
                    // Oben: laufende, kommende und bis eine Woche nach dem Ende auch beendete Events; aeltere darunter mit
                    // derselben Kachel (Jan, 01.11.2026). Reihenfolge oben: laeuft, kommend (naechstes zuerst), dann vorbei.
                    val (oben, unten) = remember(events) { eventsAufteilen(events.orEmpty()) }
                    if (tteil == "events") {
                        // Teamleitung: „+ Event anlegen" oben (Web TeamEventsVerwalten ohneListe)
                        if (k.verwalter) TeamVerwaltungTeil(k.slug, "events", onGeaendert = { eventsNeu() }, melden = { melden(it) })
                        if (oben.isEmpty() && unten.isEmpty()) Text(I18n.t("team.event.nochKeine"),   // listet alle Events (Web 1c6384da)
                            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        oben.forEach { e ->
                            EventKachel(e, k.farbe, onClick = { onOpenEvent(e.teamSlug ?: k.slug, e.id) }, Modifier.padding(bottom = 10.dp), eigenerSlug = k.slug)
                        }
                        if (unten.isNotEmpty()) {
                            Text(I18n.t("team.event.vergangen"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.padding(top = 16.dp, bottom = 8.dp))
                            unten.forEach { e ->
                                EventKachel(e, k.farbe, onClick = { onOpenEvent(e.teamSlug ?: k.slug, e.id) }, Modifier.padding(bottom = 10.dp), eigenerSlug = k.slug)
                            }
                        }
                    }

                    if (tteil == "rekorde" && k.darfBestenlisten) {
                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 4.dp),
                            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            TEAM_ZEITRAEUME.forEach { (id, key) ->
                                FilterChip(selected = period == id, onClick = { period = id }, label = { Text(I18n.t(key)) },
                                    colors = teamChipFarben(f))
                            }
                        }
                        stat?.let { s ->
                            Spacer(Modifier.height(6.dp))
                            TeamZahlRaster(listOf(
                                ganzZahl(s.pumps) to I18n.t("team.stat.pumps"),
                                kennzahlWert("sum_distance", s.distanceM) to I18n.t("team.stat.strecke"),
                                kennzahlWert("sum_time", s.timeS) to I18n.t("team.stat.zeit"),
                                ganzZahl(s.sessions) to I18n.t("team.stat.sessions"),
                                ganzZahl(s.runs) to I18n.t("team.stat.laeufe"),
                                "${s.aktive} / ${s.mitglieder}" to I18n.t("team.stat.aktiv"),
                            ), f, spalten = 3)
                        }
                        Spacer(Modifier.height(10.dp))
                        val tl = tafeln
                        when {
                            tl == null -> CircularProgressIndicator(Modifier.padding(8.dp))
                            tl.isEmpty() -> Text(I18n.t("team.keineTafeln"), style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            else -> Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                val sportZeigen = tl.map { it.sportart }.distinct().size > 1
                                tl.forEach { TeamTafelKarte(it, f, onOpenSession, sportZeigen = sportZeigen) }
                            }
                        }
                    }
                    if (tteil in setOf("rekorde", "logbuch") && !k.darfBestenlisten && k.meinStatus != "angefragt") {
                        Text(I18n.t("team.nurFuerMitglieder"), style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }

                    // Teamleitung: Anfragen annehmen/ablehnen, Rollen, entfernen (TeamVerwaltung.kt); sonst nur die Liste
                    if (tteil == "mitglieder" && k.verwalter) TeamVerwaltungTeil(k.slug, "mitglieder", onGeaendert = { neuLaden++ }, melden = { melden(it) })
                    else if (tteil == "mitglieder") mitglieder?.takeIf { it.isNotEmpty() }?.let { ml -> MitgliederKarte(ml, f) }

                    if (tteil == "einstellungen" && leiter) TeamVerwaltungTeil(k.slug, "einstellungen", onGeaendert = { neuLaden++ },
                        melden = { melden(it) }, onNeuerSlug = onNeuerSlug, onGeloescht = onGeloescht)

                    if (tteil == "logbuch" && k.darfBestenlisten) logbuch?.let { LogbuchKarte(it, onOpenSession) }

                    if (tteil == "teilen" && k.meinStatus == "aktiv") {
                        TeamAdresseKarte(k, f)
                        Card(Modifier.fillMaxWidth().padding(bottom = 12.dp)) {
                            TeamQr(teamWebUrl("/teams/${k.slug}"), k.slug, Modifier.padding(12.dp))
                        }
                        // Einladungslinks der Teamleitung darunter (Web 28c8aa9c: „die invite links koennen mit in das shared-tab")
                        if (k.verwalter) TeamVerwaltungTeil(k.slug, "einladungen", onGeaendert = {}, melden = { melden(it) })
                    }

                    if (k.meinStatus == "aktiv" && k.meineRolle != "leiter") {
                        TextButton(onClick = { austretenFrage = true }, modifier = Modifier.padding(top = 12.dp)) {
                            Text(I18n.t("team.austreten"), color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    // „Auch nur GPS" einmal unten statt an jeder Bestenliste (Jan, 01.11.2026).
                    if (tteil == "rekorde") tafeln?.takeIf { l -> l.any { !it.accelOnly } }?.let { l ->
                        Text(I18n.t(if (l.all { !it.accelOnly }) "team.tafel.gpsAlle" else "team.tafel.gpsEinige"),
                            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(top = 16.dp))
                    }
                    Spacer(Modifier.height(24.dp))
                }
            }
        }
    }

    val kd = kopf
    if (dialog && kd != null) {
        TeamBeitrittDialog(kd.name, kd.oeffentlich, !kd.automatischAkzeptieren, busy, kd.farbe,
            onJa = {
                busy = true
                scope.launch {
                    try {
                        val r = Api.teamBeitreten(kd.slug)
                        meldung = I18n.t(if (r.status == "aktiv") "team.join.erfolg" else "team.join.angefragt")
                        dialog = false
                        neuLaden++
                    } catch (e: Exception) { meldung = teamFehlerText(e); dialog = false }
                    busy = false
                }
            },
            onNein = { dialog = false })
    }
    if (austretenFrage && kd != null) {
        AlertDialog(
            onDismissRequest = { austretenFrage = false },
            text = {
                Text(if (kd.meinStatus == "angefragt") I18n.t("team.zurueckziehenFrage")
                     else I18n.t("team.austretenFrage").replace("{name}", kd.name), style = MaterialTheme.typography.bodyLarge)
            },
            confirmButton = {
                TextButton(onClick = {
                    austretenFrage = false
                    scope.launch {
                        try { Api.teamAustreten(kd.slug); meldung = null; neuLaden++ }
                        catch (e: Exception) { meldung = teamFehlerText(e) }
                    }
                }) { Text(I18n.t(if (kd.meinStatus == "angefragt") "team.zurueckziehen" else "team.austreten")) }
            },
            dismissButton = { TextButton(onClick = { austretenFrage = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
}

/** Events der Teamseite aufteilen: oben laufend/kommend/bis 7 Tage vorbei, unten aeltere (zuletzt beendete zuerst). */
private fun eventsAufteilen(events: List<TeamEvent>): Pair<List<TeamEvent>, List<TeamEvent>> {
    val rang = mapOf("laeuft" to 0, "kommend" to 1, "auswertung" to 2, "beendet" to 3)
    val grenze = System.currentTimeMillis() - 7L * 24 * 3600 * 1000
    val (oben, unten) = events.partition { it.status != "beendet" || (isoInstant(it.ende)?.toEpochMilli() ?: 0L) > grenze }
    val obenSortiert = oben.sortedWith(compareBy<TeamEvent> { rang[it.status] ?: 9 }.thenComparator { a, b ->
        if (a.status == "kommend") a.start.compareTo(b.start) else b.ende.compareTo(a.ende)
    })
    return obenSortiert to unten.sortedByDescending { it.ende }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MitgliederKarte(ml: List<TeamMitglied>, f: TeamFarbe) {
    val oeffne = LocalOpenFoiler.current
    Card(Modifier.fillMaxWidth().padding(top = 16.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("team.mitglieder"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(8.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                ml.forEach { m ->
                    Row(verticalAlignment = Alignment.CenterVertically,
                        modifier = if (oeffne != null) Modifier.clickable { oeffne(m.userId) } else Modifier) {
                        val av = Api.mediaUrl(m.avatarUrl)
                        if (av != null) AsyncImage(model = av, contentDescription = null,
                            contentScale = androidx.compose.ui.layout.ContentScale.Crop,
                            modifier = Modifier.size(28.dp).clip(CircleShape))
                        else Box(Modifier.size(28.dp).clip(CircleShape).background(f.leicht), contentAlignment = Alignment.Center) {
                            Text(teamInitialen(m.name), style = MaterialTheme.typography.labelMedium)
                        }
                        Spacer(Modifier.width(6.dp))
                        Text(m.name, style = MaterialTheme.typography.bodyMedium)
                        if (m.rolle != "mitglied") {
                            Spacer(Modifier.width(4.dp))
                            Text(I18n.t("team.rolle.${m.rolle}"), style = MaterialTheme.typography.labelMedium, color = f.akzent)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun LogbuchKarte(eintraege: List<TeamLogbuchEintrag>, onOpenSession: (Int) -> Unit) {
    Card(Modifier.fillMaxWidth().padding(top = 16.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("team.logbuch"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            Text(I18n.t("team.logbuchHinweis"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(6.dp))
            if (eintraege.isEmpty()) Text(I18n.t("team.logbuchLeer"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            eintraege.forEachIndexed { i, e ->
                if (i > 0) HorizontalDivider()
                val was = kennzahlLabel(e.kennzahl)
                val text = (if (e.vorherWert == null) I18n.t("team.logbuch.start") else I18n.t("team.logbuch.gebrochen"))
                    .replace("{name}", e.name ?: "—").replace("{was}", was).replace("{wert}", kennzahlWert(e.kennzahl, e.wert))
                    .replace("{vorher}", e.vorherName ?: "—")
                    .replace("{vorherWert}", e.vorherWert?.let { kennzahlWert(e.kennzahl, it) } ?: "")
                val sid = e.sessionId
                Row(Modifier.fillMaxWidth().then(if (sid != null) Modifier.clickable { onOpenSession(sid) } else Modifier)
                    .padding(vertical = 8.dp)) {
                    Text(kurzDatum(e.gefahrenAm ?: e.erfasstAm), Modifier.width(84.dp), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(text, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
    }
}

/** Team-Regeln nativ (Web pages/TeamRegeln.tsx, eingebettet als Reiter „Regeln"): Einleitung, dann je Abschnitt Titel + Punkte
 *  (die Punkte stehen in EINEM Text je Abschnitt, getrennt durch Zeilenumbrueche). */
private val REGEL_ABSCHNITTE = listOf("was", "rollen", "beitreten", "oeffentlich", "bestenlisten", "statistik", "logbuch",
    "events", "global", "referee", "chat", "loeschen", "konto", "haftung")   // „global" (9ed3e55c), „referee" (16.11.2026) wie Web TeamRegeln

@Composable
private fun TeamRegelnInhalt() {
    Text(I18n.t("team.regeln.intro"), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(bottom = 12.dp))
    REGEL_ABSCHNITTE.forEach { a ->
        Card(Modifier.fillMaxWidth().padding(bottom = 10.dp)) {
            Column(Modifier.padding(12.dp)) {
                Text(I18n.t("team.regeln.$a.titel"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(bottom = 6.dp))
                I18n.t("team.regeln.$a.text").split("\n").filter { it.isNotBlank() }.forEach { z ->
                    Row(Modifier.padding(bottom = 4.dp)) {
                        Text("•", Modifier.width(14.dp), style = MaterialTheme.typography.bodyMedium)
                        Text(z, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }
    }
}

/** Volle Teamadresse zum Teilen (Web TeamAdresse): Adresse, Kopieren, Teilen, darunter was Gaeste dort gerade sehen. */
@Composable
private fun TeamAdresseKarte(k: TeamInfo, f: TeamFarbe) {
    val ctx = LocalContext.current
    val url = teamWebUrl("/teams/${k.slug}")
    var kopiert by remember { mutableStateOf(false) }
    val zustand = if (k.bestenlistenOeffentlich) "oeffentlich" else if (k.oeffentlich) "wartet" else "intern"
    LaunchedEffect(kopiert) { if (kopiert) { kotlinx.coroutines.delay(2000); kopiert = false } }
    Card(Modifier.fillMaxWidth().padding(bottom = 12.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("team.adresseTeilen.titel"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            androidx.compose.foundation.text.selection.SelectionContainer {
                Text(url, style = MaterialTheme.typography.bodyMedium, fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace,
                    modifier = Modifier.padding(vertical = 8.dp))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TeamKnopf(I18n.t(if (kopiert) "team.kopiert" else "team.kopieren"), f, onClick = {
                    val cm = ctx.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                    cm.setPrimaryClip(android.content.ClipData.newPlainText(k.name, url))
                    kopiert = true
                })
                OutlinedButton(onClick = { teilenUrl(ctx, url, k.name) }) { Text(I18n.t("team.teilen")) }
            }
            Text(I18n.t("team.adresseTeilen.$zustand"), style = MaterialTheme.typography.bodyMedium,
                color = if (zustand == "oeffentlich") MaterialTheme.colorScheme.onSurfaceVariant else androidx.compose.ui.graphics.Color(0xFFD97706),
                modifier = Modifier.padding(top = 8.dp))
        }
    }
}


/** Offene Einladungen dieses Teams zu Events anderer Teams (Web EventEinladungen, 16.11.2026). */
@Composable
private fun EventEinladungenKarte(slug: String, onGeaendert: () -> Unit) {
    var liste by remember(slug) { mutableStateOf<List<EventEinladung>>(emptyList()) }
    var fehler by remember(slug) { mutableStateOf<String?>(null) }
    var laden by remember(slug) { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(slug, laden) { liste = try { Api.teamEventEinladungen(slug) } catch (_: Exception) { emptyList() } }
    val offen = liste.filter { it.status == "eingeladen" }
    if (offen.isEmpty()) return
    val bernstein = Color(0xFFF59E0B)
    Column(Modifier.fillMaxWidth().padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        offen.forEach { x ->
            Card(Modifier.fillMaxWidth(), border = BorderStroke(1.dp, bernstein.copy(alpha = 0.4f)),
                colors = CardDefaults.cardColors(containerColor = bernstein.copy(alpha = 0.10f))) {
                Column(Modifier.padding(12.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        TeamWappen(x.team.name, x.team.logoUrl, x.team.farbe, 32.dp)
                        Spacer(Modifier.width(10.dp))
                        Column(Modifier.weight(1f)) {
                            Text(I18n.t("team.event.einladungText").replace("{team}", x.team.name).replace("{titel}", x.titel),
                                style = MaterialTheme.typography.bodyMedium)
                            Text(kurzDatum(x.start) + " – " + kurzDatum(x.ende), style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End)) {
                        fun antworten(ja: Boolean) = scope.launch {
                            try { Api.teamEventEinladungAntworten(slug, x.eventId, ja); laden++; onGeaendert() }
                            catch (ex: Exception) { fehler = teamFehlerText(ex) }
                        }
                        OutlinedButton(onClick = { antworten(false) }) { Text(I18n.t("team.event.einladungAblehnen")) }
                        Button(onClick = { antworten(true) }) { Text(I18n.t("team.event.einladungAnnehmen")) }
                    }
                }
            }
        }
        fehler?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
    }
}
