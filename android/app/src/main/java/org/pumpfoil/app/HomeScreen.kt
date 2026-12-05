package org.pumpfoil.app

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.graphics.lerp
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.HelpOutline
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ShowChart
import androidx.compose.material.icons.outlined.MailOutline
import androidx.compose.material.icons.filled.FiberManualRecord
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Groups
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Scaffold
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.intOrNull

// Prozessweiter App-Start (Uptime): Rating erst nach >2 min in der App (siehe unten).
private object RatingClock { val startMs = android.os.SystemClock.elapsedRealtime() }

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(onOpen: (Int, Long?) -> Unit, onOpenSessions: () -> Unit = {}, onOpenCommunity: () -> Unit = {}, onRecord: () -> Unit = {}, onOpenSortedOut: () -> Unit = {}, onOnboarding: () -> Unit = {}, social: Boolean = true, onOpenSpot: (String) -> Unit = {}, onOpenTeam: (String) -> Unit = {}, onOpenTeams: () -> Unit = {},
               onPrivacy: () -> Unit = {}, onOpenKommentare: (Int) -> Unit = {}, onTeamGegruendet: (String) -> Unit = {},
               onOpenEvent: (String, Int) -> Unit = { _, _ -> }) {
    var profile by remember { mutableStateOf<Profile?>(null) }
    var homespotLink by remember { mutableStateOf<String?>(null) }
    // Home › Spots (04.11.2026): Homespot als Nummer (homespot_effective_id) und alle Spots mit eigenen Sessions.
    var homespotId by remember { mutableStateOf<Int?>(null) }
    var meineSpots by remember { mutableStateOf<List<MeinSpot>?>(null) }
    // Eigene Teams als kleine Links bei „Letzte Sessions" (01.11.2026, wie PersonalHome im Web: nur aktive Mitgliedschaften)
    var meineTeams by remember { mutableStateOf<List<TeamKurz>>(emptyList()) }
    var stats by remember { mutableStateOf<OverallStats?>(null) }
    // Dieselben Kacheln zusaetzlich je Foil (PWA 30.08.). Eigene Abfrage, eigener Fehlerfall:
    // faellt sie aus, fehlt nur der Block — die Startseite bleibt vollstaendig.
    var byFoil by remember { mutableStateOf<List<FoilStatsGroup>>(emptyList()) }
    // Zeitraum der Rekorde UND Gesamtwerte (Paritaet Punkt 8): beides kommt aus derselben
    // Abfrage, "30 Tage" heisst also auch Foiling/Pumps der letzten 30 Tage.
    // Vorgabe seit 30.08. "10 Tage" statt "Allzeit" (wie PWA): die Startseite soll zeigen, wie es
    // GERADE laeuft — und der Block "je Foil" bleibt damit von selbst kurz.
    var zeitraum by remember { mutableStateOf(STANDARD_ZEITRAUM) }
    // true, solange das Fenster nicht von Hand gewaehlt wurde -> Rueckfall auf die naechste
    // Stufe erlaubt, wenn es im gewaehlten Fenster gar keine Session gibt.
    var fensterAuto by remember { mutableStateOf(true) }
    // Sportart der eigenen Rekorde (Paritaet Punkt 7). null = der Server nimmt die haeufigste
    // und sagt in der Antwort, welche es war.
    var sportart by remember { mutableStateOf<String?>(null) }
    var latest by remember { mutableStateOf<List<SessionSummary>>(emptyList()) }
    var latestGeladen by remember { mutableStateOf(false) }   // vorher kein „keine Sessions"
    var weather by remember { mutableStateOf<SpotWeather?>(null) }
    var startSuccess by remember { mutableStateOf<StartSuccess?>(null) }
    var carveStats by remember { mutableStateOf<CarveStats?>(null) }
    var bilanz by remember { mutableStateOf<Jahresbilanz?>(null) }
    var sportRek by remember { mutableStateOf<List<SportRekordeZeile>>(emptyList()) }
    var manVerlauf by remember { mutableStateOf<ManoeverVerlauf?>(null) }
    var loading by remember { mutableStateOf(true) }
    // Rekorde: nur Accel (präzise) oder alle (inkl. GPS-only). Default nur Accel,
    // aber einmalig auf "alle" fallen, wenn der Nutzer gar keine Accel-Läufe hat.
    var accelOnly by remember { mutableStateOf(true) }
    var decidedDefault by remember { mutableStateOf(false) }
    var updateVer by remember { mutableStateOf<String?>(null) }
    var updateUrl by remember { mutableStateOf("") }
    var updateDismissed by remember { mutableStateOf(false) }
    var community by remember { mutableStateOf<Api.CommunityStats?>(null) }
    val ctxTop = androidx.compose.ui.platform.LocalContext.current
    // News-Banner DB-gesteuert (wie PWA): localStorage-Pendant = SharedPref speichert die
    // zuletzt weggeklickte VERSION; angezeigt wenn enabled && version > weggeklickt.
    var news by remember { mutableStateOf<NewsBanner?>(null) }
    var newsVer by remember {
        mutableStateOf(ctxTop.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE).getString("foil_banner_v1", "0")?.toIntOrNull() ?: 0)
    }
    val showBanner = news?.let { it.enabled && it.version > newsVer } ?: false
    var showRating by remember { mutableStateOf(false) }
    var incomingXfer by remember { mutableStateOf(0) }
    val scope = rememberCoroutineScope()
    val tick by WatchSync.tick.collectAsState()

    if (showRating) {
        val prefsR = ctxTop.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
        val snooze14 = { prefsR.edit().putLong("rating_snooze", System.currentTimeMillis() + 14L * 24 * 3600 * 1000).apply() }
        RatingDialog(
            onLater = { snooze14(); showRating = false },
            onRated = { prefsR.edit().putBoolean("rating_done", true).apply(); showRating = false },   // >=4 Sterne -> nie mehr
            // <=3 Sterne + Feedback: wieder, aber nur wenn seither neue Sessions da sind. Degressiv:
            // 1. Mal 14 Tage, ab dem 2. Mal 3 Monate (Rhythmus beibehalten).
            onFeedback = {
                val fc = prefsR.getInt("rating_feedback_count", 0) + 1
                val days = if (fc >= 2) 90L else 14L
                prefsR.edit()
                    .putInt("rating_feedback_count", fc)
                    .putLong("rating_snooze", System.currentTimeMillis() + days * 24 * 3600 * 1000)
                    .putInt("rating_min_count", stats?.count ?: 0)
                    .apply()
                showRating = false
            },
        )
    }
    // App-Rating: erst >2 min in der App; ab 5 gesyncten Sessions; nicht wenn „erledigt" (>=4 Sterne);
    // Snooze abgelaufen; nach Feedback erst wieder, wenn seither neue Sessions dazukamen (count > rating_min_count).
    val maybeShowRating = {
        val c = stats?.count ?: 0
        val p = ctxTop.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
        if (android.os.SystemClock.elapsedRealtime() - RatingClock.startMs >= 120_000L &&
            c >= 5 && !p.getBoolean("rating_done", false) &&
            System.currentTimeMillis() >= p.getLong("rating_snooze", 0L) &&
            c > p.getInt("rating_min_count", 0)
        ) {
            showRating = true
        }
    }
    LaunchedEffect(stats?.count) { maybeShowRating() }
    LaunchedEffect(Unit) {   // auch prüfen, sobald die 2 min voll sind (falls stats früher da waren)
        val waitMs = 120_000L - (android.os.SystemClock.elapsedRealtime() - RatingClock.startMs)
        if (waitMs > 0) delay(waitMs)
        maybeShowRating()
    }

    // Wer von der Startseite aus eine Session oeffnet, kommt aus KEINER gefilterten Liste —
    // dann sollen „aelter/neuer" dort wieder durch die eigenen Sessions gehen und nicht durch
    // den Spot, den man vorhin angeschaut hat (s. NachbarFilter.kt).
    LaunchedEffect(Unit) { NachbarFilter.merken(NachbarFilter.Leer) }
    LaunchedEffect(Unit) { news = runCatching { Api.newsBanner() }.getOrNull() }
    LaunchedEffect(tick) { incomingXfer = try { Api.transfersIncoming().size } catch (_: Exception) { 0 } }
    // In-App-Update-Hinweis: fragt die (manuell gepflegte) neueste Store-Version ab.
    LaunchedEffect(Unit) {
        try {
            val a = Api.appLatest("android")
            if (a.latest.isNotBlank() && versionNewer(a.latest, BuildConfig.VERSION_NAME)) {
                updateVer = a.latest; updateUrl = a.store_url
            }
        } catch (_: Exception) {}
    }

    LaunchedEffect(tick) {
        loading = true
        profile = try { Api.me() } catch (_: Exception) { profile }
        // Weiche zum Einrichtungs-Assistenten. Die BEDINGUNG kommt komplett vom Server
        // (`onboardingDue` = Stichtag gesetzt + Konto danach angelegt + Assistent nie beendet) —
        // hier wird sie nicht nachgebaut. Nur von der Startseite und nur EINMAL je App-Lauf:
        // „Spaeter fortsetzen" setzt den Server-Merker absichtlich nicht, ohne diese Sperre
        // schickte die Weiche den Nutzer sofort wieder hinein.
        if (profile?.onboardingDue == true && !OnbState.angeboten) {
            OnbState.angeboten = true
            onOnboarding()
        }
        // Nur die drei neuesten holen; bei einem Fehler die bisherige Liste behalten (06.11.2026, wie iOS).
        try { latest = Api.sessions(limit = 3).take(3); latestGeladen = true } catch (_: Exception) {}
        community = try { Api.communityStats() } catch (_: Exception) { community }
        startSuccess = try { Api.startSuccess() } catch (_: Exception) { startSuccess }
        carveStats = try { Api.carveStats() } catch (_: Exception) { carveStats }
        bilanz = try { Api.jahresbilanz() } catch (_: Exception) { bilanz }
        sportRek = try { Api.sportRekorde().sportarten } catch (_: Exception) { sportRek }
        manVerlauf = try { Api.manoeverVerlauf() } catch (_: Exception) { manVerlauf }
        val einst = try { Api.settings() } catch (_: Exception) { null }
        val hs = einst?.get("homespot")?.jsonPrimitive?.contentOrNull
        // Link auf den Homespot in der Zeile „Letzte Sessions" (Jan, 16.10.2026): wie die PWA mit
        // homespot_effective — ohne Profilwert der Spot der letzten Session.
        homespotLink = einst?.get("homespot_effective")?.jsonPrimitive?.contentOrNull?.takeIf { it.isNotBlank() } ?: hs
        homespotId = einst?.get("homespot_effective_id")?.jsonPrimitive?.intOrNull
        // Standard-Sportart fuer „weicht ab" in den Spot-Kacheln (SportClass.kt: setzen die Seiten, die die Einstellungen laden).
        einst?.get("default_sport_class")?.jsonPrimitive?.contentOrNull?.takeIf { it.isNotBlank() }?.let { standardSport = it }
        meineSpots = try { Api.mySpotsStats() } catch (_: Exception) { meineSpots ?: emptyList() }
        weather = if (!hs.isNullOrBlank()) try { Api.spotWeather(hs) } catch (_: Exception) { null } else null
        meineTeams = try { Api.teamsMine().filter { it.status == "aktiv" } } catch (_: Exception) { meineTeams }
        loading = false
    }
    // Stats separat: reagiert zusätzlich auf den Accel/alle-Umschalter.
    LaunchedEffect(tick, accelOnly, zeitraum, sportart) {
        val s = try { Api.stats(accelOnly, zeitraum, sportart) } catch (_: Exception) { null }
        if (s != null) {
            // Der Accel-Standard wird NUR beim ersten Laden entschieden, und nur im
            // Standardfenster: in einem kurzen Fenster sind leere Rekorde normal.
            if (!decidedDefault && zeitraum == STANDARD_ZEITRAUM) {
                decidedDefault = true
                val r = s.records
                val noAccel = (r?.distance?.value ?: 0.0) == 0.0 &&
                    (r?.duration?.value ?: 0.0) == 0.0 && (r?.speed?.value ?: 0.0) == 0.0
                if (accelOnly && noAccel) { accelOnly = false; return@LaunchedEffect }
            }
            // Leeres Fenster? Eine Stufe weiter aufmachen statt leere Kacheln zu zeigen
            // (PWA 30.08.: 38 % der Nutzer haben in den letzten 10 Tagen keine Session).
            if (fensterAuto && s.count == 0) {
                val i = RUECKFALL.indexOf(zeitraum)
                if (i >= 0 && i < RUECKFALL.size - 1) { zeitraum = RUECKFALL[i + 1]; return@LaunchedEffect }
            }
            fensterAuto = false        // ab hier steht das Fenster (leer oder nicht)
            stats = s
        }
        byFoil = try { Api.statsByFoil(accelOnly, zeitraum, sportart) } catch (_: Exception) { emptyList() }
    }

    Scaffold(topBar = {
        PumpfoilTopBar(I18n.t("nav.home")) {
            // Feedback: steht jetzt in PumpfoilTopBar selbst, auf jeder Seite (FeedbackKnopf.kt).
            SyncIndicator()
        }
    }) { pad ->
        if (loading && stats == null) {
            Box(Modifier.padding(pad).fillMaxSize()) { CircularProgressIndicator(Modifier.align(Alignment.Center)) }
            return@Scaffold
        }
        val ctx = androidx.compose.ui.platform.LocalContext.current
        val uriHome = androidx.compose.ui.platform.LocalUriHandler.current
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp)) {
            // Live-Upload-Karte ganz oben: eigene Session lädt gerade hoch (Parität zur PWA).
            UploadProgressCard(onOpen = { onOpen(it, null) })
            UhrenLiveStatus()
            val uv = updateVer
            if (uv != null && !updateDismissed) {
                UpdateBanner(
                    version = uv,
                    onUpdate = {
                        // ZUERST market:// -> landet direkt in der Play-App auf der Detailseite (dort
                        // steht "Aktualisieren", wenn Play die neue Version fuer dieses Geraet schon
                        // ausliefert). Die https-Adresse kann im BROWSER aufgehen, und da laesst sich
                        // gar nichts aktualisieren. Gleiche Reihenfolge wie in RatingDialog.kt.
                        // ACHTUNG, bekannte Grenze: dieser Knopf kann ein Update nicht ANSTOSSEN und
                        // nicht wissen, ob Play es ueberhaupt schon anbietet — der Hinweis kommt aus
                        // unserem manuell gepflegten appmeta. Steht die Play-Freigabe noch aus oder
                        // laeuft sie gestaffelt, zeigt Play nur "Oeffnen" (Nutzerbefund 30.07.).
                        // Sauber loest das nur die Play-In-App-Update-API (siehe docs/TODO.md).
                        val pkg = ctx.packageName
                        val web = updateUrl.ifBlank { "https://play.google.com/store/apps/details?id=$pkg" }
                        val go = { u: String ->
                            ctx.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
                                android.net.Uri.parse(u)))
                        }
                        try { go("market://details?id=$pkg") } catch (_: Exception) {
                            try { go(web) } catch (_: Exception) {}
                        }
                    },
                    onDismiss = { updateDismissed = true },
                )
                Spacer(Modifier.height(12.dp))
            }
            if (showBanner) {
                val n = news!!
                WelcomeBanner(
                    newsText = n.texts[I18n.lang] ?: n.texts["de"] ?: "",
                    stats = community,
                    onDismiss = {
                        ctxTop.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE).edit().putString("foil_banner_v1", n.version.toString()).apply()
                        newsVer = n.version
                    },
                )
                Spacer(Modifier.height(10.dp))
            }
            // Garmin: genau eines von beiden verbunden -> Hinweis aufs andere (Web PersonalHome, 05.11.2026).
            GarminBeidesBanner()
            val hello = profile?.displayName?.takeIf { it.isNotBlank() }
                ?.let { I18n.t("phome.hello").replace("{name}", it) } ?: I18n.t("nav.home")
            // „Record on Phone"-Button rechts neben dem Gruß — hängt NUR am lokalen Toggle
            // (Profil), NICHT mehr an profile.beta: das Server-Flag wird für echte private
            // Betas frei (siehe docs/TODO „Feature-Flags systematisch").
            val recEnabled = ctxTop.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
                .getBoolean("phone_rec_enabled", false)
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(hello, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                if (recEnabled) {
                    // Brand-Cyan (Button = primary) statt des fahlen Tonal-Lila.
                    Button(onClick = onRecord) {
                        Icon(Icons.Filled.FiberManualRecord, contentDescription = null,
                            modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(6.dp))
                        Text(I18n.t("home.recordBtn"))
                    }
                }
            }
            // Freunde gerade am Pumpen (15.10.2026) — direkt unter dem Gruss, daneben ist auf dem
            // Handy kein Platz. Unter 13 gibt es keine Freunde.
            if (social) FreundePumpenZeile(onOpenSpot)
            if (social) FreundesAnfragenKarte()
            Spacer(Modifier.height(6.dp))

            // Reiter wie im Web (docs/UX-IA.md, App-Port Phase 3–5, 04.11.2026):
            // Uebersicht · Rekorde · Team · Spots · Stats · Uhren · Profil.
            // „Spots" nur mit Homespot oder eigenen Spots, „Profil" nur mit bekannter eigener ID (wie PersonalHome.tsx).
            // Abzeichen am Reiter „Team" (Web 06.11.2026): LIVE bzw. Zahl der kommenden Events der eigenen Teams.
            val teamEvAbz = rememberEventAbzeichen(meine = true)
            // Reihenfolge wie im Web (Jan 21.11.2026): Overview, Performance, Spots, Team, Records, Stats, Watches, Profile
            val homeReiter = listOfNotNull(
                ReiterDef("uebersicht", I18n.t("tab.overview")),
                ReiterDef("performance", I18n.t("tab.performance")),
                if (homespotId != null || !meineSpots.isNullOrEmpty()) ReiterDef("spots", I18n.t("nav.spots")) else null,
                ReiterDef("team", I18n.t("tab.team"),
                    badge = if (teamEvAbz.live || teamEvAbz.bald > 0) ({ EventAbzeichen(teamEvAbz.live, teamEvAbz.bald) }) else null),
                ReiterDef("rekorde", I18n.t("side.records")),
                ReiterDef("stats", I18n.t("tab.stats")),
                ReiterDef("uhren", I18n.t("ptab.watches")),
                if ((profile?.id ?: 0) > 0) ReiterDef("profil", I18n.t("nav.profile")) else null)
            var tab by rememberReiter("home", homeReiter.map { it.id }, "uebersicht")
            // Spots, Uhren und Performance (Unterreiter seit 05.12.2026, Web 4f5ff5a42) haben eine zweite Zeile darunter ->
            // den aktiven Reiter in ihrer Farbe hinterlegen.
            val mitUnterzeile = tab == "spots" || tab == "uhren" || tab == "performance"
            Reiterleiste(homeReiter, tab, { tab = it }, unter = mitUnterzeile)
            Spacer(Modifier.height(if (mitUnterzeile) 0.dp else 10.dp))

            if (tab == "uebersicht") {

            // Laufendes oder bald beginnendes globales Event (Web EventHinweise, 06.11.2026) — fuehrt in die Community ›
            // Teams & Events. Unter 13 gibt es keine Community-Seite zu entdecken, dann kein Hinweis.
            if (social) GlobaleEventHinweise(onOeffnen = {
                ReiterSpeicher.von("community", "bestenliste").value = "teams"
                onOpenCommunity()
            }, modifier = Modifier.padding(bottom = 10.dp))

            // Hinweis auf eingehende Session-Übertragungen (Details/Annehmen in „Meine Sessions").
            if (incomingXfer > 0) {
                Card(
                    Modifier.fillMaxWidth().clickable { onOpenSessions() },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
                ) {
                    Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.AutoMirrored.Filled.Send, contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Text(I18n.t("transfer.homeHint"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                        Text("→", color = MaterialTheme.colorScheme.primary)
                    }
                }
                Spacer(Modifier.height(10.dp))
            }

            // Offene Sportart-Zuordnung (docs/sport-classification.md): jemand hat gebeten, eine
            // eigene Session einzuordnen. Bewusst KEIN Push (Jan) — dieser Hinweis reicht, und er
            // erklärt in Ruhe, statt unaufgefordert nach Vorwurf zu klingen. Bei genau einer Session
            // direkt dorthin, sonst in die Liste.
            val needsCls = profile?.needsClassification ?: 0
            if (needsCls > 0) {
                val one = needsCls == 1
                val target = profile?.needsClassificationId
                Card(
                    Modifier.fillMaxWidth().clickable {
                        if (one && target != null) onOpen(target, null) else onOpenSessions()
                    },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.tertiaryContainer),
                ) {
                    Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.HelpOutline, contentDescription = null,
                            tint = MaterialTheme.colorScheme.onTertiaryContainer, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Text(
                            if (one) I18n.t("home.needsClassification")
                            else I18n.t("home.needsClassificationN").replace("{n}", needsCls.toString()),
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onTertiaryContainer,
                            modifier = Modifier.weight(1f),
                        )
                        Text("→", color = MaterialTheme.colorScheme.onTertiaryContainer)
                    }
                }
                Spacer(Modifier.height(10.dp))
            }

            // Aussortierte Aufnahmen: nur ein EINZEILER, und nur solange etwas Frisches dabei ist
            // (letzte 7 Tage, Server: sorted_out_new) -> verfaellt von selbst, nichts wegzuklicken.
            // Die Erklaerung steht absichtlich erst in der Aussortiert-Ansicht, nicht hier.
            val frischAussortiert = profile?.sortedOutNew ?: 0
            if (frischAussortiert > 0) {
                Card(
                    Modifier.fillMaxWidth().clickable { onOpenSortedOut() },
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.tertiaryContainer),
                ) {
                    Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            if (frischAussortiert == 1) I18n.t("home.sortedOut")
                            else I18n.t("home.sortedOutN").replace("{n}", frischAussortiert.toString()),
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onTertiaryContainer,
                            modifier = Modifier.weight(1f),
                        )
                        Text("→", color = MaterialTheme.colorScheme.onTertiaryContainer)
                    }
                }
                Spacer(Modifier.height(10.dp))
            }

            // Letzte Sessions zuerst (wie PWA): direkt unter der Begrüßung, vor Rekorden.
            Spacer(Modifier.height(10.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(I18n.t("phome.latest"), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                homespotLink?.let { hs ->
                    Text("📍 $hs", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary,
                        maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                        modifier = Modifier.widthIn(max = 110.dp).clickable { onOpenSpot(hs) }.padding(horizontal = 4.dp, vertical = 6.dp))
                }
                // Kacheln / eine Zeile je Session (ListenAnsicht.kt), wie die PWA-Startseite.
                ListenAnsichtUmschalter()
                TextButton(onClick = onOpenSessions) {
                    Text("${I18n.t("phome.allMine")} →", style = MaterialTheme.typography.labelMedium)
                }
            }
            Spacer(Modifier.height(8.dp))
            if (latest.isEmpty() && !latestGeladen) {
                Box(Modifier.fillMaxWidth().padding(20.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
            } else if (latest.isEmpty()) {
                Card(Modifier.fillMaxWidth()) {
                    Text(I18n.t("sessions.empty"), Modifier.padding(20.dp).fillMaxWidth(),
                        textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            } else {
                latest.forEach { s ->
                    SessionRow(s, Modifier.padding(vertical = ListenAnsicht.abstand)) { onOpen(s.id, s.dataVersion) }
                }
            }

            // Wetter am Homespot direkt unter den letzten Sessions und UEBER den eigenen Rekorden
            // (Jan, 25.09.2026: „weiter nach oben unter die ersten drei sessions") — wer die
            // Startseite oeffnet, will meist wissen, ob es heute geht.
            weather?.let { sw ->
                Spacer(Modifier.height(6.dp))
                WeatherCard(sw)
                Spacer(Modifier.height(10.dp))
            }
            // „Neue Kommentare & Likes" (Web NeuBeiMir) zwischen den eigenen Sessions und dem Community-Link.
            if (social) NeuBeiMir(onOpenSession = { onOpen(it, null) }, onOpenKommentare = onOpenKommentare)
            // Freunde mit ihrer letzten Session (Web PersonalHome FreundeLetzte), darunter der Community-Link.
            if (social) FreundeLetzte(onOpenSession = { onOpen(it, null) })
            // Community-Link (wie PWA) — unter 13 (kein social) ausgeblendet.
            if (social) {
                TextButton(onClick = onOpenCommunity, contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp)) {
                    Icon(Icons.Filled.Groups, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("${I18n.t("home.community")} →", style = MaterialTheme.typography.bodyMedium)
                }
            }
            }   // uebersicht

            if (tab == "rekorde") {
            stats?.let { st ->
                // Rekorde-Kopf + Accel/alle-Umschalter (zuerst, wie PWA).
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(I18n.t("side.records"), style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.width(8.dp))
                    Seg(accelOnly, I18n.t("side.onlyAccel")) { accelOnly = true }
                    Spacer(Modifier.width(4.dp))
                    Seg(!accelOnly, I18n.t("side.all")) { accelOnly = false }
                }
                // Sportart der eigenen Rekorde — nur wenn es ueberhaupt mehr als eine gibt
                // (Paritaet Punkt 7). Sonst ist ein Auswahlfeld mit einem Eintrag nur Ballast.
                if (st.sports.size > 1) {
                    Spacer(Modifier.height(6.dp))
                    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        st.sports.forEach { sc ->
                            val aktiv = (sportart ?: st.sport) == sc.sport
                            Seg(aktiv, "${I18n.t("cls.sport." + sc.sport)} (${sc.sessions})") {
                                sportart = sc.sport
                            }
                        }
                    }
                }
                // Zeitraum: wirkt auf Rekorde UND Gesamtwerte (Paritaet Punkt 8). Waagerecht
                // scrollbar, damit fuenf Knoepfe auch auf schmalen Geraeten alle erreichbar sind.
                Spacer(Modifier.height(6.dp))
                Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    HOME_STAT_WINDOWS.forEach { (k, lbl) ->
                        Seg(zeitraum == k, I18n.t(lbl)) { fensterAuto = false; zeitraum = k }
                    }
                }
                Spacer(Modifier.height(8.dp))

                // EIN Grid: 5 Rekorde (klickbar) + 5 Gesamtwerte — Reihenfolge/Format wie PWA.
                TileGrid(kachelListe(st), { id -> onOpen(id, null) }, columns = 3)

                // Dieselben Kacheln je Foil. Erst ab ZWEI Gruppen — bei einem einzigen Foil
                // waere der Block eine wortgleiche Wiederholung der Zahlen darueber. Welche
                // Foils auftauchen, entscheidet das Zeitfenster (PWA 30.08.).
                if (byFoil.size > 1) {
                    Spacer(Modifier.height(10.dp))
                    Text(I18n.t("phome.byFoil").uppercase(), style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    byFoil.forEach { g ->
                        Spacer(Modifier.height(8.dp))
                        Row(verticalAlignment = Alignment.Bottom) {
                            Text(
                                // brand/model/size sind nur in der Gruppe "ohne Foil" leer.
                                if (g.foilId != null) foilLabel(g.brand, g.model, g.size, g.aspectRatio)
                                else I18n.t("phome.noFoil"),
                                style = MaterialTheme.typography.titleSmall,
                                maxLines = 2, overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f, fill = false))
                            Spacer(Modifier.width(6.dp))
                            Text("${g.sessions} ${I18n.t("side.sessions")}",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Spacer(Modifier.height(4.dp))
                        TileGrid(kachelListe(g.stats), { id -> onOpen(id, null) }, columns = 3)
                    }
                }
            }

            // Eigene Bestwerte je Sportart (20.10.2026), eine Zeile je Sportart.
            if (sportRek.isNotEmpty()) {
                Spacer(Modifier.height(10.dp))
                SportRekordeZeilen(sportRek, I18n.t("phome.sportRec")) { onOpen(it, null) }
            }
            }   // rekorde

            if (tab == "spots") {
                HomeSpotsBereich(homespotId, homespotLink, meineSpots, onOpen = { onOpen(it, null) }, onOpenSpot = onOpenSpot)
            }   // spots

            if (tab == "performance") {
                PerformanceBereich(onOpenSession = { onOpen(it, null) })
            }   // performance

            if (tab == "uhren") {
                UhrenKontenBereich()
            }   // uhren

            if (tab == "profil") {
                profile?.id?.takeIf { it > 0 }?.let { uid ->
                    ProfilVorschau(uid, onOpenSession = { onOpen(it, null) }, onOpenSpot = onOpenSpot, onPrivacy = onPrivacy)
                }
            }   // profil

            if (tab == "team") {
                // Eigene Teams (Web: Home › Team). Ohne eigenes Team gleich die Teamsuche, darunter der Weg zum Gruenden
                // (Web: Einstellungen › Team).
                if (meineTeams.isEmpty()) {
                    Text(I18n.t("team.keineTeams"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(10.dp))
                    TeamSuche(onOpenTeam)
                    // Gruenden gleich hier, nativ (04.11.2026) — danach geht es in die Verwaltung.
                    TeamGruendenKarte(onTeamGegruendet)
                } else {
                    // Primaeres Team (Web a1a19272/c9fcd70b, 11.11.2026): Stern oben rechts, Knopf ab zwei waehlbaren Teams.
                    val mehrereWaehlbar = meineTeams.count { it.primaerWaehlbar } > 1
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(6.dp)) {
                            meineTeams.forEach { tm ->
                                val f = teamFarbe(tm.farbe)
                                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { onOpenTeam(tm.slug) }.padding(8.dp),
                                    verticalAlignment = Alignment.CenterVertically) {
                                    TeamWappen(tm.name, tm.logoUrl, tm.farbe, 40.dp)
                                    Spacer(Modifier.width(10.dp))
                                    Column(Modifier.weight(1f)) {
                                        Row(verticalAlignment = Alignment.CenterVertically) {   // Name + Herkunft (Web TeamHerkunft)
                                            Text(tm.name, color = f.akzent, style = MaterialTheme.typography.titleSmall,
                                                maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
                                            Spacer(Modifier.width(6.dp)); TeamHerkunftZeichen(tm.land)
                                        }
                                        Text(I18n.t("team.rolle.${tm.rolle}"), style = MaterialTheme.typography.labelMedium,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                    PrimaerTeamMarke(tm, mehrereWaehlbar, Modifier.align(Alignment.Top).padding(start = 6.dp)) {
                                        scope.launch {
                                            try { Api.teamPrimaer(tm.slug); meineTeams = Api.teamsMine().filter { it.status == "aktiv" } } catch (_: Exception) {}
                                        }
                                    }
                                    if (tm.anfragen > 0) Text(tm.anfragen.toString(), style = MaterialTheme.typography.labelMedium,
                                        fontWeight = androidx.compose.ui.text.font.FontWeight.Bold, color = MaterialTheme.colorScheme.onPrimary,
                                        modifier = Modifier.clip(androidx.compose.foundation.shape.CircleShape)
                                            .background(MaterialTheme.colorScheme.primary).padding(horizontal = 7.dp))
                                }
                            }
                        }
                    }
                    if (mehrereWaehlbar) Box(Modifier.padding(top = 6.dp)) { PrimaerHinweis() }
                    // Events der eigenen Teams als Kacheln (Web TeamEventsListe, 06.11.2026), laufende zuerst.
                    TeamEventsListe(onOpenEvent, Modifier.padding(top = 12.dp))
                    // Die letzten Sessions der Teammitglieder unter der Teamliste (Web PersonalHome TeamLetzteMitWahl).
                    TeamLetzte(meineTeams, onOpenSession = { onOpen(it, null) })
                }
                Spacer(Modifier.height(6.dp))
                TextButton(onClick = onOpenTeams, contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp)) {
                    Text("${I18n.t("team.alle")} →", style = MaterialTheme.typography.bodyMedium)
                }
            }   // team

            if (tab == "stats") {
            // Zweite Reiterzeile wie Web PersonalHome `StatsBereich` (04.11.2026): Verlauf (eingebettet) · Kennzahlen
            // (Jahresbilanz, Start-Erfolgsquote, Carves, Wenden & Halsen untereinander) · Lage des Bretts.
            val statsReiter = listOf(ReiterDef("verlauf", I18n.t("nav.history")), ReiterDef("kennzahlen", I18n.t("tab.insights")),
                ReiterDef("brett", I18n.t("home.boardAttitude")),
                // Tempo-Verteilung (Web 7cbc6abf6, 24.11.2026, docs/TEMPO-VERTEILUNG.md)
                ReiterDef("tempo", I18n.t("tempo.tab")))
            var sub by rememberReiter("homestats", statsReiter.map { it.id }, "verlauf")
            Reiterleiste(statsReiter, sub, { sub = it }, stufe = 2, modifier = Modifier.padding(bottom = 10.dp))
            when (sub) {
                "verlauf" -> VerlaufScreen(onOpen = { onOpen(it, null) }, eingebettet = true)
                "kennzahlen" -> {
                    var etwas = false
                    bilanz?.takeIf { it.jahre.isNotEmpty() }?.let { b ->
                        etwas = true
                        JahresbilanzSection(b)
                        Spacer(Modifier.height(10.dp))
                    }
                    startSuccess?.let { ss ->
                        etwas = true
                        StartSuccessSection(ss)
                        Spacer(Modifier.height(10.dp))
                    }
                    carveStats?.let { cs ->
                        if (cs.windows.values.any { it.s + it.m + it.l > 0 }) {
                            etwas = true
                            CarveStatsSection(cs)
                            Spacer(Modifier.height(10.dp))
                        }
                    }
                    manVerlauf?.monate?.filter { it.wende + it.halse > 0 }?.takeIf { it.isNotEmpty() }?.let { m ->
                        etwas = true
                        ManoeverVerlaufSection(m.takeLast(12).reversed())
                    }
                    if (!etwas) Text(I18n.t("tab.noData"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                // Lage des Bretts je Lauflaenge; ohne Brett-Aufnahmen eine Erklaerung (Web BrettErklaerung).
                "brett" -> BrettLageStartseite(ohneDaten = { BrettErklaerung(onNerd = { runCatching { uriHome.openUri(teamWebUrl("/nerd-analysen-4")) } }) })
                "tempo" -> TempoBereich()
            }
            }   // stats
            Spacer(Modifier.height(8.dp))
        }
    }
}

/** Ein Segment-Knopf der Umschalter (Accel/alle, Sportart, Zeitraum). Lag urspruenglich lokal im
 *  Row-Block der Rekorde; hochgezogen, damit die drei Umschalter gleich aussehen. */
@Composable
private fun Seg(active: Boolean, label: String, onClick: () -> Unit) {
    Surface(
        onClick = onClick, shape = MaterialTheme.shapes.small,
        color = if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
    ) {
        Text(label, style = MaterialTheme.typography.labelMedium,
            color = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
    }
}

/**
 * Die zehn Kacheln der Startseite: 5 Rekorde (klickbar) + 5 Gesamtwerte.
 *
 * EINE Quelle fuer die Gesamtansicht UND jeden Foil-Block darunter — sonst driften
 * Reihenfolge und Formatierung auseinander (`recTilesOf`/`statTilesOf` in PersonalHome.tsx).
 */
private fun kachelListe(st: OverallStats): List<RecTile> {
    val r = st.records
    fun rt(label: String, rec: RecordEntry?, fmt: (Double) -> String): RecTile {
        val v = rec?.value ?: 0.0
        return if (v > 0) RecTile(label, fmt(v), rec?.sessionId, shortDateFull(rec?.startedAt, rec?.tz))
               else RecTile(label, "–", null, null)
    }
    return listOf(
        rt(I18n.t("rec.farthestRun"), r?.distance) { "%.0f m".format(it) },
        rt(I18n.t("rec.longestRun"), r?.duration) { fmtDur(it) },
        rt(I18n.t("rec.topSpeed"), r?.speed) { "%.1f km/h".format(it * 3.6) },
        rt(I18n.t("rec.longestGlide"), r?.glide) { "%.1f s".format(it) },
        rt(I18n.t("rec.mostRuns"), r?.runs) { "%.0f".format(it) },
        RecTile(I18n.t("side.sessions"), st.count.toString(), null, null),
        RecTile(I18n.t("stat.runs"), st.runsTotal.toString(), null, null),
        RecTile(I18n.t("side.foiling"), "%.1f km".format(st.foilingKm), null, null),
        RecTile(I18n.t("side.foilingTime"), fmtMin(st.foilingMin), null, null),
        RecTile(I18n.t("side.pumps"), "%,d".format(st.pumps), null, null),
    )
}

/**
 * „Neu bei deinen Sessions" (Web PersonalHome NeuBeiMir, Nutzer/Jan 03.11.2026): die letzten Kommentare und Likes anderer an
 * den eigenen Sessions, hoechstens 5 aus 14 Tagen (Server), Likes je Session zusammengefasst. Leer -> gar nicht da.
 * Profilbild -> Profil, der Rest der Zeile -> Session bzw. bei Kommentaren gleich der Kommentar-Faden (Web #kommentare).
 */
/** Die letzten Sessions der eigenen Teams (Web PersonalHome `TeamLetzteMitWahl`, Jan 02.11.2026): Standard alle Teams
 *  zusammen, ab zwei Teams eingrenzbar (Web TeamWahl, wie Sessions › Team). Je Mitglied hoechstens drei (Server). */
@Composable
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
private fun TeamLetzte(teams: List<TeamKurz>, onOpenSession: (Int) -> Unit) {
    var wahl by remember { mutableStateOf("alle") }
    var liste by remember { mutableStateOf<List<CommunityItem>?>(null) }
    LaunchedEffect(wahl) { liste = null; liste = try { Api.teamLatest(wahl) } catch (_: Exception) { emptyList() } }
    Spacer(Modifier.height(16.dp))
    Text(I18n.t("phome.latest").uppercase(), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.onSurfaceVariant)
    Spacer(Modifier.height(6.dp))
    if (teams.size > 1) {
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(selected = wahl == "alle", onClick = { wahl = "alle" }, label = { Text(I18n.t("team.alleMeine")) },
                colors = cyanChipColors())
            teams.forEach { tm ->
                FilterChip(selected = wahl == tm.id.toString(), onClick = { wahl = tm.id.toString() },
                    leadingIcon = { TeamWappen(tm.name, tm.logoUrl, tm.farbe, 16.dp) },
                    label = { Text(tm.name, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 160.dp)) },
                    colors = cyanChipColors())
            }
        }
    }
    val l = liste
    when {
        l == null -> CircularProgressIndicator(Modifier.padding(12.dp).size(24.dp))
        l.isEmpty() -> Text("—", color = MaterialTheme.colorScheme.onSurfaceVariant)
        else -> l.forEach { c -> CommunityItemRow(c, Modifier.padding(vertical = ListenAnsicht.abstand)) { onOpenSession(c.id) } }
    }
}

/** Freunde mit ihrer letzten Session als Session-Kachel (Web PersonalHome `FreundeLetzte`, Jan 02.11.2026): je Freund genau
 *  eine, zuletzt aktive zuerst, hoechstens 10 (Server). Ohne Freunde gar nicht da. */
@Composable
private fun FreundeLetzte(onOpenSession: (Int) -> Unit) {
    var liste by remember { mutableStateOf<List<CommunityItem>?>(null) }
    LaunchedEffect(Unit) { liste = try { Api.friendsLatest() } catch (_: Exception) { emptyList() } }
    val l = liste
    if (l.isNullOrEmpty()) return
    Spacer(Modifier.height(16.dp))
    Text(I18n.t("friends.title").uppercase(), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.onSurfaceVariant)
    Spacer(Modifier.height(6.dp))
    l.forEach { c -> CommunityItemRow(c, Modifier.padding(vertical = ListenAnsicht.abstand)) { onOpenSession(c.id) } }
    Spacer(Modifier.height(10.dp))
}

@Composable
private fun NeuBeiMir(onOpenSession: (Int) -> Unit, onOpenKommentare: (Int) -> Unit) {
    var liste by remember { mutableStateOf<List<Api.Aktivitaet>?>(null) }
    LaunchedEffect(Unit) { liste = try { Api.myActivity() } catch (_: Exception) { emptyList() } }
    val l = liste
    if (l.isNullOrEmpty()) return
    val wannFmt = remember { java.time.format.DateTimeFormatter.ofPattern("dd.MM. HH:mm") }
    fun wann(iso: String) = runCatching {
        java.time.OffsetDateTime.parse(iso).atZoneSameInstant(java.time.ZoneId.systemDefault()).format(wannFmt)
    }.getOrElse { runCatching { java.time.LocalDateTime.parse(iso.take(19)).atZone(java.time.ZoneOffset.UTC)
        .withZoneSameInstant(java.time.ZoneId.systemDefault()).format(wannFmt) }.getOrDefault("") }
    Spacer(Modifier.height(10.dp))
    Text(I18n.t("act.title").uppercase(), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.onSurfaceVariant)
    Spacer(Modifier.height(6.dp))
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        l.forEach { e ->
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))
                .clickable { if (e.typ == "comment") onOpenKommentare(e.session_id) else onOpenSession(e.session_id) }
                .padding(horizontal = 10.dp, vertical = 8.dp), verticalAlignment = Alignment.Top) {
                AvatarCircle(name = e.user.name, avatarUrl = e.user.avatar_url, size = 32.dp, userId = e.user.id)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.Top) {
                        if (e.typ == "comment") Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 2.dp).size(16.dp))
                        else Icon(Icons.Filled.Favorite, contentDescription = null, tint = Color(0xFFF43F5E),
                            modifier = Modifier.padding(top = 2.dp).size(16.dp))
                        Spacer(Modifier.width(6.dp))
                        val was = if (e.typ == "comment") I18n.t("act.comment")
                            else if ((e.anzahl ?: 1) > 1) I18n.t("act.likeMany").replace("{n}", ((e.anzahl ?: 1) - 1).toString())
                            else I18n.t("act.like")
                        Text(androidx.compose.ui.text.buildAnnotatedString {
                            pushStyle(androidx.compose.ui.text.SpanStyle(fontWeight = FontWeight.SemiBold)); append(e.user.name); pop()
                            append(" "); append(was)
                        }, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                        Text(wann(e.at), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(start = 6.dp, top = 2.dp))
                    }
                    if (e.typ == "comment" && !e.text.isNullOrBlank()) Text(e.text, style = MaterialTheme.typography.bodyMedium,
                        fontStyle = androidx.compose.ui.text.font.FontStyle.Italic, maxLines = 2,
                        overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis, modifier = Modifier.padding(top = 2.dp))
                    val session = listOfNotNull(
                        e.started_at?.let { shortDateFull(it) }?.let { I18n.t("act.session").replace("{d}", it) }, e.spot,
                    ).joinToString(" · ")
                    if (session.isNotEmpty()) Text(session, style = MaterialTheme.typography.labelSmall, maxLines = 1,
                        overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp))
                }
            }
        }
    }
    Spacer(Modifier.height(6.dp))
}

private val HOME_STAT_WINDOWS = listOf(
    "today" to "period.today", "yesterday" to "period.yesterday", "10d" to "period.10d", "30d" to "period.30d", "365d" to "period.365d", "all" to "period.all")

// Vorgabefenster der Startseite und die Kette, auf die zurueckgefallen wird, solange der
// Nutzer nicht selbst gewaehlt hat: 10 Tage -> 30 Tage -> 1 Jahr -> Allzeit (PWA 30.08.).
private const val STANDARD_ZEITRAUM = "10d"
private val RUECKFALL = listOf("10d", "30d", "365d", "all")

@Composable
private fun statTileModifier() = Modifier
    .clip(RoundedCornerShape(10.dp))
    .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))
    .padding(8.dp)
    .widthIn(min = 64.dp)

@Composable
private fun StartSuccessSection(ss: StartSuccess) {
    // KEIN Schwellen-Dropdown mehr: die Quote ist versuchsbasiert (attempts gegen echte Laeufe),
    // die Distanz-Schwelle ist wirkungslos — der Server liefert threshold_m nur noch als
    // Kompat-Konstante 0. Das Dropdown sprang deshalb immer auf 0 zurueck (PWA-Bug 02.08.).
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(I18n.t("home.startSuccess"), style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.weight(1f))
    }
    Spacer(Modifier.height(6.dp))
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        HOME_STAT_WINDOWS.forEach { (k, lbl) ->
            val w = ss.windows[k]
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = statTileModifier()) {
                Text(w?.rate?.let { "$it%" } ?: "–", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text(I18n.t(lbl), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text("${w?.success ?: 0}/${w?.total ?: 0}", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun CarveStatsSection(cs: CarveStats) {
    Text("Carves", style = MaterialTheme.typography.titleMedium)
    Spacer(Modifier.height(6.dp))
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        HOME_STAT_WINDOWS.forEach { (k, lbl) ->
            val w = cs.windows[k]
            Column(modifier = statTileModifier()) {
                Text(I18n.t(lbl), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text("90–180°: ${w?.s ?: 0}", style = MaterialTheme.typography.bodySmall)
                Text("180–360°: ${w?.m ?: 0}", style = MaterialTheme.typography.bodySmall)
                Text(">360°: ${w?.l ?: 0}", style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

// Wenden/Halsen auf dem Foil je Monat (19.10.2026, wie im Web), neueste oben.
@Composable
private fun ManoeverVerlaufSection(monate: List<ManoeverMonat>) {
    fun zelle(d: Int, n: Int) = if (n > 0) "$d / $n (${Math.round(100.0 * d / n)} %)" else "–"
    Text(I18n.t("phome.manTitle"), style = MaterialTheme.typography.titleMedium)
    Spacer(Modifier.height(6.dp))
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            monate.forEach { m ->
                Text(m.monat, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                Text("${I18n.t("sd.jibes")} ${zelle(m.halseDurch, m.halse)} · ${I18n.t("sd.tacks")} ${zelle(m.wendeDurch, m.wende)}",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

// Jahresbilanz je Sportart (19.10.2026, wie im Web): Jahr waehlen, je Sportart eine Zeile.
@Composable
private fun JahresbilanzSection(b: Jahresbilanz) {
    var jahr by remember(b) { mutableStateOf(b.jahre.first().jahr) }
    val zeile = b.jahre.firstOrNull { it.jahr == jahr } ?: b.jahre.first()
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
        modifier = Modifier.horizontalScroll(rememberScrollState())) {
        Text(I18n.t("phome.ybTitle"), style = MaterialTheme.typography.titleMedium)
        b.jahre.take(5).forEach { j ->
            val an = j.jahr == zeile.jahr
            Text("${j.jahr}", style = MaterialTheme.typography.labelMedium,
                color = if (an) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.background(if (an) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
                    RoundedCornerShape(50)).clickable { jahr = j.jahr }.padding(horizontal = 10.dp, vertical = 4.dp))
        }
    }
    Spacer(Modifier.height(6.dp))
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            zeile.sportarten.forEach { x ->
                Text(I18n.t("cls.sport.${x.sport}"), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                Text("${x.sessions} ${I18n.t("phome.ybSessions")} · %.1f h · %.1f km · ".format(x.stunden, x.km) +
                    "%.1f km ${I18n.t("home.foiling")}".format(x.foilKm),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
/**
 * Wetterkarte wie in der PWA (`web/src/components/SpotWeather.tsx`): aktuell, drei Tage mit
 * Boen und Niederschlag, darunter Pegelstand und Wassertemperatur samt Quellen.
 *
 * Nimmt das GANZE `SpotWeather`, nicht nur den Wetterblock: Pegel und Wassertemperatur haengen
 * daneben und werden auch gezeigt, wenn die Vorhersage fehlt (so macht es die PWA auch). Bis zum
 * 08.09.2026 hiess die Karte auf der Spot-Seite „Wetter & Pegel" und zeigte keinen Pegel.
 */
internal fun WeatherCard(sw: SpotWeather, titelKey: String = "home.weather") {
    val wb = sw.weather
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t(titelKey), style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(4.dp))
            wb?.current?.let { c ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(wxIcon(c.code), style = MaterialTheme.typography.headlineSmall)
                    c.temp?.let { Text("%.0f°".format(it), style = MaterialTheme.typography.titleLarge) }
                    c.wind?.let {
                        Text("%.0f kn %s".format(it, dirLabel(c.dir)), style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Text(I18n.t("wx.now"), style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (wb != null && wb.days.isNotEmpty()) {
                Spacer(Modifier.height(8.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    wb.days.take(3).forEachIndexed { i, d ->
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(dayLabel(i, d.date), style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Text(wxIcon(d.code))
                            Text("${d.tmax?.roundToInt() ?: "–"}°", style = MaterialTheme.typography.bodySmall)
                            d.windMax?.let {
                                Text("%.0f kn".format(it), style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            d.gustMax?.let {
                                Text("(${I18n.t("wx.gust")} %.0f)".format(it),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                            d.precip?.takeIf { it > 0 }?.let {
                                Text("☔ %.1f mm".format(it), style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
            // Pegelstand: Wert + Trendpfeil + Gewaesser/Station (km), wie in der PWA.
            sw.pegel?.takeIf { it.value != null }?.let { pg ->
                Spacer(Modifier.height(6.dp))
                Text(
                    I18n.t("wx.level") + ": %.0f %s".format(pg.value, pg.unit) +
                        (pg.trend?.let { if (it > 0) " ↗" else if (it < 0) " ↘" else " →" } ?: "") +
                        "  " + listOfNotNull(
                            pg.water?.takeIf { it.isNotBlank() }
                                ?.let { it.substring(0, 1) + it.substring(1).lowercase() },
                            pg.station.takeIf { it.isNotBlank() },
                        ).joinToString(" · ") +
                        (pg.km?.let { " (%.0f km)".format(it) } ?: ""),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            // Wassertemperatur: aktuell, Tagesspanne, Mittel.
            sw.water?.takeIf { it.current != null }?.let { w ->
                Spacer(Modifier.height(4.dp))
                Text(
                    "🌊 " + I18n.t("wx.water") + ": %.1f °C".format(w.current) +
                        (if (w.min != null && w.max != null)
                            "   " + I18n.t("wx.today") + " %.1f–%.1f °C".format(w.min, w.max) else "") +
                        (w.avg?.let { "   ⌀ %.1f °C".format(it) } ?: ""),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            // Quellenangabe — dieselben drei Quellen wie im Web (Open-Meteo immer, die anderen
            // nur, wenn ihr Block auch Daten geliefert hat).
            Spacer(Modifier.height(4.dp))
            Text(
                I18n.t("wx.source") + ": Open-Meteo.com" +
                    (if (sw.pegel != null) " · PEGELONLINE" else "") +
                    (sw.water?.source?.takeIf { it.isNotBlank() }?.let { " · $it" } ?: ""),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

// WMO-Wettercode -> Emoji (grobe Klassen, wie web/SpotWeather).
private fun wxIcon(code: Int?): String = when {
    code == null -> "•"
    code == 0 -> "☀️"
    code <= 2 -> "🌤️"
    code == 3 -> "☁️"
    code <= 48 -> "🌫️"
    code <= 57 -> "🌦️"
    code <= 67 -> "🌧️"
    code <= 77 -> "🌨️"
    code <= 82 -> "🌦️"
    code <= 86 -> "🌨️"
    else -> "⛈️"
}

// Himmelsrichtungen in der Sprache der App (map.compass, wie die PWA seit 16.10.2026)
private fun dirLabel(deg: Double?): String {
    if (deg == null) return ""
    val r = I18n.t("map.compass").split(",").takeIf { it.size == 8 } ?: listOf("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    return r[(Math.round(deg / 45) % 8).toInt()]
}

private fun dayLabel(i: Int, date: String): String = when (i) {
    0 -> I18n.t("wx.today")
    1 -> I18n.t("wx.tomorrow")
    else -> try {
        java.time.LocalDate.parse(date).format(java.time.format.DateTimeFormatter.ofPattern("EE"))
    } catch (_: Exception) { "" }
}

private data class RecTile(val label: String, val value: String, val sessionId: Int?, val date: String?)

@Composable
private fun TileGrid(tiles: List<RecTile>, onOpen: (Int) -> Unit, columns: Int = 3) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        tiles.chunked(columns).forEach { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { tile ->
                    Card(
                        Modifier.weight(1f).then(
                            if (tile.sessionId != null) Modifier.clickable { onOpen(tile.sessionId) } else Modifier
                        )
                    ) {
                        Column(Modifier.padding(10.dp)) {
                            Text(tile.value, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.primary, maxLines = 1)
                            Text(tile.label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2)
                            tile.date?.let {
                                Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
                // Restspalten auffüllen, damit die letzte Reihe gleich breite Kacheln behält.
                repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}

internal fun fmtDist(m: Double): String = if (m < 1000) "%.0f m".format(m) else "%.2f km".format(m / 1000)
private fun fmtDur(s: Double): String = fmtLaufDauer(s)
// Foiling-Zeit aus Minuten, Format wie Web-fmtDur: "X h Y min" bzw. "Y min".
private fun fmtMin(min: Double): String {
    val h = (min / 60).toInt(); val m = (min % 60).roundToInt()
    return if (h > 0) "$h h $m min" else "$m min"
}

// Kurzdatum dd.MM.yyyy jetzt zentral in TimeFmt.shortDateFull (Spot-Ortszeit via tz).

// Community-Stats-Satz mit fett/cyan hervorgehobenen Zahlen (§-markiert, wie im Web).
//
// MEILENSTEIN-PULS (Jan, 24.09.2026, „bau diese funktion direkt mal in ios und android nach"):
// erreicht eine Zahl ihre Stufe, atmet sie zehn Prozent lang. Die Regel steht in `Meilenstein`.
//
// NUR HELLIGKEIT, keine Groesse: einen einzelnen Abschnitt eines `AnnotatedString` kann man
// nicht skalieren — er gehoert zu EINEM Text-Widget, und `scale` traefe den ganzen Satz. Im Web
// ist der Groessenanteil ohnehin der kleinere (3,5 %), die Helligkeit macht den Effekt.
//
// Hell gegen dunkel wie im Web: auf dunklem Grund wird die Zahl HELLER, auf hellem SATTER.
// Aufhellen auf Weiss zoege sie Richtung Hintergrund, und der Hoehepunkt des Pulses waere
// genau der Moment, in dem sie am schlechtesten zu lesen ist.
/**
 * Die pulsierende Marken-Farbe (Helligkeit, s. oben) — gemeinsam fuer die Statistikzeile hier und
 * die Kopfzeile der Sessions-Liste („gerade am Pumpen", 14.10.2026), damit beide gleich atmen.
 * Den Takt nur laufen lassen, wenn ueberhaupt etwas pulst — eine Endlos-Animation kostet sonst
 * jeden Frame Arbeit fuer nichts.
 */
@Composable
internal fun pumpPulsFarbe(laeuft: Boolean): Color {
    val primary = MaterialTheme.colorScheme.primary
    val dunkel = isSystemInDarkTheme()
    val takt = if (!laeuft) 0f else {
        val t = rememberInfiniteTransition(label = "meilenstein")
        t.animateFloat(
            initialValue = 0f, targetValue = 1f,
            animationSpec = infiniteRepeatable(
                animation = tween(1200, easing = FastOutSlowInEasing),
                repeatMode = RepeatMode.Reverse),
            label = "puls").value
    }
    return if (dunkel) lerp(primary, Color.White, 0.30f * takt)
           else lerp(primary, Color.Black, 0.22f * takt)
}

@Composable
internal fun bannerStatsAnnotated(s: Api.CommunityStats): AnnotatedString {
    val primary = MaterialTheme.colorScheme.primary
    val pulsend = buildList {
        if (Meilenstein.imFenster(s.pumps.toLong(), Meilenstein.PUMPS, Meilenstein.FENSTER_PUMPS)) add("%,d".format(s.pumps))
        if (Meilenstein.imFenster(s.foilers.toLong(), Meilenstein.LEUTE)) add(s.foilers.toString())
        if (Meilenstein.imFenster(s.spots.toLong(), Meilenstein.LEUTE)) add(s.spots.toString())
        // „N gerade am Pumpen" pulsiert immer, solange die Zahl da ist (Jan, 14.10.2026, wie die PWA)
        if (s.pumpingNow > 0) add(s.pumpingNow.toString())
    }
    val pulsFarbe = pumpPulsFarbe(pulsend.isNotEmpty())

    val grund = I18n.t("banner.stats")
        .replace("{foilers}", s.foilers.toString())
        .replace("{spots}", s.spots.toString())
        .replace("{sessions}", s.sessions.toString())
        .replace("{pumps}", "%,d".format(s.pumps))
    // Zusatz nur bei N > 0; der Satzpunkt des Grundsatzes faellt weg, der Zusatz bringt seinen mit.
    val raw = if (s.pumpingNow > 0)
        grund.replace(Regex("[.。]\\s*$"), "") + I18n.t("banner.pumpingNow").replace("{n}", s.pumpingNow.toString())
    else grund
    return buildAnnotatedString {
        raw.split("§").forEachIndexed { i, p ->
            if (i % 2 == 1) {
                // Erkannt am WERT, nicht an der Position: die Wortstellung ist je Sprache anders.
                val farbe = if (p in pulsend) pulsFarbe else primary
                withStyle(SpanStyle(color = farbe, fontWeight = FontWeight.Bold)) { append(p) }
            } else append(p)
        }
    }
}

// Willkommens-/Community-Banner oben auf Home (schließbar). Spiegelt web WelcomeBanner.
@Composable
private fun WelcomeBanner(newsText: String, stats: Api.CommunityStats?, onDismiss: () -> Unit) {
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.35f))) {
        Row(Modifier.fillMaxWidth().padding(start = 14.dp, top = 10.dp, bottom = 12.dp, end = 4.dp)) {
            Column(Modifier.weight(1f)) {
                if (newsText.isNotBlank()) {
                    Text(newsText, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.height(6.dp))
                }
                Text("👋 Pumpfoil.org ${I18n.t("banner.msg")}", style = MaterialTheme.typography.bodyMedium)
                stats?.let {
                    Spacer(Modifier.height(6.dp))
                    Text(bannerStatsAnnotated(it), style = MaterialTheme.typography.bodySmall)
                }
            }
            IconButton(onClick = onDismiss) {
                Icon(Icons.Filled.Close, contentDescription = I18n.t("banner.dismiss"), tint = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

// Nicht-blockierender Update-Hinweis (wie das PWA-Update-Banner).
@Composable
private fun UpdateBanner(version: String, onUpdate: () -> Unit, onDismiss: () -> Unit) {
    Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)) {
        Row(Modifier.fillMaxWidth().padding(start = 14.dp, top = 6.dp, bottom = 6.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(I18n.t("update.available"), style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onPrimaryContainer)
                Text("Version $version", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onPrimaryContainer)
            }
            Button(onClick = onUpdate) { Text(I18n.t("update.action")) }
            IconButton(onClick = onDismiss) {
                Icon(Icons.Filled.Close, contentDescription = I18n.t("common.cancel"), tint = MaterialTheme.colorScheme.onPrimaryContainer)
            }
        }
    }
}

// Semantischer Versionsvergleich "1.1.8" > "1.1.5". Nicht-numerische Teile -> 0.
private fun versionNewer(latest: String, current: String): Boolean {
    fun parts(v: String) = v.trim().split(".").map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
    val a = parts(latest); val b = parts(current)
    for (i in 0 until maxOf(a.size, b.size)) {
        val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
        if (x != y) return x > y
    }
    return false
}

// Feedback-Dialog (wie das PWA-Feedback-Widget): kurzer Text an POST /api/feedback.
// `prefill` belegt das Feld vor — genutzt von MissingHint („fehlt im Katalog?"), damit der Nutzer
// nicht selbst formulieren muss. In der PWA macht das das Event „open-feedback" mit detail-Text.
// internal, weil der Dialog von den Katalog-Listen (Foils/Setup) aus geöffnet wird.
@Composable
internal fun FeedbackDialog(onDismiss: () -> Unit, prefill: String = "", url: String = "android-app") {
    val scope = rememberCoroutineScope()
    val ctx = androidx.compose.ui.platform.LocalContext.current
    var text by remember { mutableStateOf(prefill) }
    // Vorlage aus „fehlt etwas?" (Web 8b7904760): unveraendert abgeschickt kam sie leer an — Senden erst,
    // wenn etwas dazugeschrieben wurde.
    val vorlage = prefill.trim()
    val nurVorlage = vorlage.isNotEmpty() && text.trim() == vorlage
    var busy by remember { mutableStateOf(false) }
    var sent by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf("") }
    // Angehaengte Dateien: Anzeigename + Inhalts-URI. Gelesen wird erst beim Senden — so
    // liegen keine Megabytes im Dialog-Zustand, wenn der Nutzer doch abbricht.
    var dateien by remember { mutableStateOf<List<Pair<String, android.net.Uri>>>(emptyList()) }
    val waehlen = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        val neu = uris.map { u -> (dateiName(ctx, u) ?: "datei") to u }
        dateien = (dateien + neu).take(MAX_FEEDBACK_DATEIEN)
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(I18n.t("feedback.title")) },
        text = {
            if (sent) {
                Text(I18n.t("feedback.sent"), color = MaterialTheme.colorScheme.primary)
            } else {
                Column {
                    Text(I18n.t("feedback.intro"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(
                        // Server nimmt hoechstens 2000 Zeichen (api/feedback.py MAX_LEN). Eingefuegter
                        // laengerer Text wird gekappt statt verworfen; der Zaehler zeigt die Grenze.
                        value = text, onValueChange = { text = it.take(MAX_FEEDBACK_ZEICHEN) },
                        placeholder = { Text(I18n.t("feedback.placeholder")) },
                        minLines = 3, modifier = Modifier.fillMaxWidth(),
                    )
                    Text("${text.length}/$MAX_FEEDBACK_ZEICHEN", style = MaterialTheme.typography.bodySmall,
                        color = if (text.length >= MAX_FEEDBACK_ZEICHEN) Color(0xFFF59E0B) else MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.End, modifier = Modifier.fillMaxWidth().padding(top = 2.dp))
                    // Anhaenge: Bilder oder Logs. Die Auswahl filtert vor, die verbindliche
                    // Pruefung macht ohnehin der Server (Weissliste, 3 Dateien, Neukodierung).
                    Spacer(Modifier.height(8.dp))
                    TextButton(
                        onClick = { waehlen.launch(FEEDBACK_MIMES) },
                        enabled = dateien.size < MAX_FEEDBACK_DATEIEN,
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                    ) { Text(I18n.t("feedback.attach"), style = MaterialTheme.typography.bodySmall) }
                    dateien.forEachIndexed { i, (name, _) ->
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                            Text(name, style = MaterialTheme.typography.labelSmall, maxLines = 1,
                                overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            TextButton(onClick = { dateien = dateien.filterIndexed { j, _ -> j != i } },
                                contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp)) { Text("×") }
                        }
                    }
                    if (nurVorlage) {
                        Text(I18n.t("feedback.fillTemplate"), style = MaterialTheme.typography.bodyMedium,
                            color = if (MaterialTheme.colorScheme.background.luminance() < 0.5f) Color(0xFFFCD34D) else Color(0xFFB45309),   // amber-300 / amber-700
                            modifier = Modifier.padding(top = 6.dp))
                    }
                    if (fehler.isNotEmpty()) {
                        Text(fehler, style = MaterialTheme.typography.bodySmall,
                             color = MaterialTheme.colorScheme.error)
                    }
                }
            }
        },
        confirmButton = {
            if (sent) {
                TextButton(onClick = onDismiss) { Text("OK") }
            } else {
                TextButton(
                    enabled = !busy && text.isNotBlank() && !nurVorlage,
                    onClick = {
                        busy = true; fehler = ""
                        scope.launch {
                            try {
                                val id = Api.submitFeedback(text.trim(), url)
                                // Ein fehlgeschlagener Anhang darf die Meldung selbst nicht
                                // entwerten — die ist dann schon beim Server. Nur melden.
                                for ((name, uri) in dateien) {
                                    try {
                                        val bytes = ctx.contentResolver.openInputStream(uri)?.use { strom -> strom.readBytes() }
                                        val mime = ctx.contentResolver.getType(uri) ?: "application/octet-stream"
                                        if (bytes != null && id > 0) Api.feedbackAttachment(id, bytes, name, mime)
                                    } catch (e: Exception) {
                                        fehler = I18n.t("feedback.attachFailed")
                                    }
                                }
                                sent = true
                            } catch (_: Exception) { fehler = I18n.t("feedback.failed") }
                            busy = false
                        }
                    },
                ) { Text(I18n.t("feedback.send")) }
            }
        },
        dismissButton = { if (!sent) TextButton(onClick = onDismiss) { Text(I18n.t("common.cancel")) } },
    )
}

// Hoechstens drei Anhaenge — dieselbe Grenze wie im Server (MAX_ANHAENGE) und in der PWA.
private const val MAX_FEEDBACK_DATEIEN = 3
// Hoechstens 2000 Zeichen — dieselbe Grenze wie im Server (MAX_LEN) und in der PWA.
private const val MAX_FEEDBACK_ZEICHEN = 2000

// Vorfilter der Dateiauswahl. Deckungsgleich mit der Server-Weissliste; `text/*` faengt
// .log/.csv/.ips mit ab, die je nach Geraet keinen eigenen MIME-Typ haben.
private val FEEDBACK_MIMES = arrayOf("image/*", "text/*", "application/json", "application/xml")

/** Anzeigename einer Inhalts-URI (Spalte DISPLAY_NAME), sonst das letzte Pfadstueck. */
private fun dateiName(ctx: android.content.Context, uri: android.net.Uri): String? {
    ctx.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)
        ?.use { c -> if (c.moveToFirst() && !c.isNull(0)) return c.getString(0) }
    return uri.lastPathSegment?.substringAfterLast('/')
}
