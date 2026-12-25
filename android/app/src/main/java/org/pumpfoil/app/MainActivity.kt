package org.pumpfoil.app

import android.net.Uri
import kotlinx.coroutines.flow.MutableStateFlow
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import kotlinx.coroutines.launch
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.CompareArrows
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Groups
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.ShowChart
import androidx.compose.material.icons.filled.Settings
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Surface
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavController
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()   // Marken-Splash (Logo auf Navy) vor dem ersten Frame
        // Edge-to-edge: Inhalt zeichnet HINTER die Statusleiste -> die cyan Kopfleiste (PumpfoilTopBar)
        // füllt auch den Statusleisten-Bereich (wie iOS). Transparente Bar, dunkle Icons (helles Cyan).
        // window.statusBarColor wird ab Android 15/API 35 ignoriert -> deshalb edge-to-edge statt Farbe.
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        Api.load(applicationContext)
        Protokoll.start(applicationContext)   // Fehlersuche HUAWEI-Strecke; sendet nur bei HUAWEI-Nutzung/Store-Testkonto
        // Bilder: auf der lesenden Kopie vom gleichen Pfad dort holen (LesendeKopie.BildUmleitung); sonst wie bisher.
        val bildKontext = applicationContext
        coil.Coil.setImageLoader { coil.ImageLoader.Builder(bildKontext).components { add(LesendeKopie.BildUmleitung) }.build() }
        SessionCache.init(applicationContext)   // Detail-Disk-Cache + Eviction (>90 T)
        ThemeState.load(applicationContext)
        ThemeState.ladeSchrift(applicationContext)
        I18n.load(applicationContext)
        Sportarten.laden(applicationContext)   // Sportarten vom Server (gemerkt + frisch), 25.10.2026
        PumpUnit.load(applicationContext)   // Pump-Kadenz als Hz oder Pumps/min (Profil-Einstellung)
        ListenAnsicht.load(applicationContext)   // Session-Listen als Kacheln oder Zeilen
        WatchSync.pushPairing(applicationContext)   // eingeloggt -> Wear-Uhr (Data Layer) verknüpfen
        OAuthRuecksprung.verarbeite(applicationContext, intent?.data)   // Kaltstart aus dem Browser
        KontoRuecksprung.verarbeite(applicationContext, intent?.data)
        TeamEinladungLink.verarbeite(intent?.data)   // Team-Einladungslink (TeamEinladung.kt)
        setContent { PumpfoilTheme { App() } }
    }

    /** Ruecksprung aus dem Systembrowser, waehrend die App schon laeuft (der Normalfall:
     *  `singleTask` liefert das Ergebnis hierher statt in eine zweite Activity). */
    override fun onNewIntent(intent: android.content.Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        OAuthRuecksprung.verarbeite(applicationContext, intent.data)
        KontoRuecksprung.verarbeite(applicationContext, intent.data)
        TeamEinladungLink.verarbeite(intent.data)
    }
}

/**
 * Anbieter-Anmeldung ueber den Systembrowser (Facebook & Co.).
 *
 * Warum Browser und nicht Metas SDK: das SDK meldet App-Ereignisse an Meta — Installationen,
 * Sitzungen, Nutzung. So etwas laeuft bei uns nirgends, und im Impressum steht ausdruecklich,
 * dass es kein Facebook-Skript und keinen Pixel gibt. Der Browser-Weg braucht nichts davon.
 *
 * Ablauf: Knopf oeffnet `…/oauth/<anbieter>/start?app=1` im Browser · dort meldet sich der
 * Mensch an · unser Callback leitet auf `pumpfoil://auth#token=…` · das Manifest faengt das ab
 * und landet hier. Das Ziel steht FEST im Server (`APP_SCHEMA`), ist also kein Parameter, den
 * jemand umbiegen koennte.
 */
object OAuthRuecksprung {
    /** Wurde gerade ein Token uebernommen? Die Login-Maske beobachtet das und geht weiter. */
    val angemeldet = MutableStateFlow(0)

    fun verarbeite(ctx: android.content.Context, uri: Uri?) {
        if (uri == null || uri.scheme != "pumpfoil" || uri.host != "auth") return
        // Das Token steht im FRAGMENT (…#token=…), nicht in der Query — genau wie im Web.
        // Im Fragment landet es nicht in Server-Logs und nicht im Verlauf des Browsers.
        val frag = uri.fragment ?: return
        val token = frag.split("&").firstOrNull { it.startsWith("token=") }
            ?.removePrefix("token=")?.let { Uri.decode(it) } ?: return
        if (token.isBlank()) return
        Api.saveToken(ctx, token)
        WatchSync.pushPairing(ctx)
        angemeldet.value = angemeldet.value + 1
    }
}

/**
 * Ruecksprung nach dem Verknuepfen von Polar, Suunto oder COROS (29.10.2026).
 *
 * Die App startet mit `…/connect?app=1`; der Server leitet den Hersteller-Rueckweg dann auf
 * `pumpfoil://konten?verknuepfen=<anbieter>&code=…&state=…`. Hier schliessen wir mit UNSEREM Token ab
 * (`…/abschliessen`) — der Server prueft, dass der Verbinden-Link von diesem Konto stammt (S-014).
 * `fertig` zaehlt hoch, damit die Kontenseite neu laedt.
 */
object KontoRuecksprung {
    val fertig = MutableStateFlow(0)
    private val PFADE = mapOf("polar" to "polar", "suunto" to "suunto", "strava" to "strava",
                              "coros" to "coros", "coros-mcp" to "coros/mcp", "garmin" to "garmin")

    fun verarbeite(ctx: android.content.Context, uri: Uri?) {
        if (uri == null || uri.scheme != "pumpfoil" || uri.host != "konten") return
        val pfad = PFADE[uri.getQueryParameter("verknuepfen") ?: ""] ?: return
        val app = ctx.applicationContext
        kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.Main).launch {
            val text = try {
                val r = Api.verknuepfungAbschliessen(pfad, uri.getQueryParameter("code"),
                    uri.getQueryParameter("state"), uri.getQueryParameter("error"))
                val w = r.weiter ?: ""
                when {
                    w.contains("=connected") -> I18n.t("kontolink.ok")
                    w.contains("=cancelled") -> I18n.t("kontolink.abgebrochen")
                    else -> listOfNotNull(r.titel, r.text).joinToString(" — ").ifBlank { I18n.t("kontolink.fehler") }
                }
            } catch (e: Exception) {
                if (e.message?.contains("403") == true) I18n.t("kontolink.fremd") else I18n.t("kontolink.fehler")
            }
            android.widget.Toast.makeText(app, text, android.widget.Toast.LENGTH_LONG).show()
            fertig.value = fertig.value + 1
        }
    }
}

// Auth-Gate: eingeloggt -> Tab-Navigation, sonst Login.
@Composable
fun App() {
    var token by remember { mutableStateOf(Api.token) }
    // Abgelaufene Session (401 auf authentifizierten Request): Api hat schon abgemeldet,
    // hier nur die UI zum Login zurückschicken (auf dem Main-Thread).
    androidx.compose.runtime.DisposableEffect(Unit) {
        Api.onUnauthorized = {
            android.os.Handler(android.os.Looper.getMainLooper()).post { token = null }
        }
        onDispose { Api.onUnauthorized = null }
    }
    // Lesende Kopie (LesendeKopie.kt): schmale Leiste ganz oben, solange Antworten `X-Nur-Lesen` tragen. Sie nimmt
    // die Statusleiste mit; darunter zeichnen die Kopfleisten dann nicht noch einmal hinter die Statusleiste.
    val leiste = LesendeKopie.stand != null
    Column(Modifier.fillMaxSize()) {
        NurLesenLeiste()
        androidx.compose.foundation.layout.Box(Modifier.weight(1f).then(
            if (leiste) Modifier.consumeWindowInsets(WindowInsets.statusBars) else Modifier)) {
            if (token == null) {
                LoginScreen(onLoggedIn = { token = Api.token })
            } else {
                MainScaffold(onLogout = { token = null })
            }
        }
    }
}

private val TOP_LEVEL = setOf("home", "community", "sessions", "spots", "chat", "profile")

@Composable
fun MainScaffold(onLogout: () -> Unit) {
    val nav = rememberNavController()
    // NUR IM DEBUG-BUILD: `adb shell am start -n org.pumpfoil.app/.MainActivity --ei debug_session <id>`
    // oeffnet eine Session direkt. Fuer Emulator-Tests einer bestimmten Aufnahme (z. B. einer mit
    // dem Handy am Brett), ohne sich durch Listen zu tippen. Im Release gibt es den Weg nicht.
    val debugCtx = androidx.compose.ui.platform.LocalContext.current
    androidx.compose.runtime.LaunchedEffect(Unit) {
        if (!BuildConfig.DEBUG) return@LaunchedEffect
        val id = (debugCtx as? android.app.Activity)?.intent?.getIntExtra("debug_session", 0) ?: 0
        if (id > 0) nav.navigate("session/$id")
        // Ebenso `--es debug_compare 15099,15004`: diese Sessions in den Vergleich und ihn oeffnen.
        val cmp = (debugCtx as? android.app.Activity)?.intent?.getStringExtra("debug_compare")
            ?.split(",")?.mapNotNull { it.trim().toIntOrNull() }.orEmpty()
        if (cmp.isNotEmpty()) { cmp.forEach { CompareStore.toggle(it) }; nav.navigate("compare") }
        // Und `--es debug_chat global:main`: diesen Chatraum oeffnen.
        (debugCtx as? android.app.Activity)?.intent?.getStringExtra("debug_chat")?.let { sc ->
            nav.navigate("chatroom/${Uri.encode(sc)}?label=${Uri.encode(sc)}")
        }
    }
    // Das in der Foil-Liste angetippte Foil, fuer die Detailseite. Als Merker statt in der
    // Route: die Detailseite braucht Name, AR und die Zaehler, und die stehen in der Liste
    // schon — ein zweiter Abruf nur fuer drei Textfelder waere Verschwendung.
    var gewaehltesFoil by remember { mutableStateOf<FoilStat?>(null) }
    val backEntry by nav.currentBackStackEntryAsState()
    val route = backEntry?.destination?.route
    // Wartender Team-Einladungslink (TeamEinladung.kt): erst hier, also nach der Anmeldung, oeffnen und dann vergessen.
    val einladung by TeamEinladungLink.offen.collectAsState()
    androidx.compose.runtime.LaunchedEffect(einladung) {
        val e = einladung ?: return@LaunchedEffect
        TeamEinladungLink.offen.value = null
        val (sl, teil) = e.split("/", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
        nav.navigate("teameinladung/${Uri.encode(sl)}/${Uri.encode(teil)}")
    }
    val ctx = androidx.compose.ui.platform.LocalContext.current
    // Social-Freigabe (UGC/Feed/Chat) — für unter 13 gesperrt (Apple-Vorgabe); Server erzwingt es.
    var social by remember { mutableStateOf(true) }
    // Profil (Sprache + Social-Freigabe) bei jedem App-Resume frisch holen — so wirkt eine
    // Age-Gate-Änderung sofort (Chat/Community-Tab + Home-Social-Bereiche aus), nicht erst nach Neustart.
    val scope = rememberCoroutineScope()
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val obs = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                // OFFENE UPLOADS ANSTOSSEN — bei jedem App-Start und jeder Rueckkehr in den
                // Vordergrund (Jan, 22.09.2026: „startet beim App-Start automatisch, wenn noch
                // nicht abgeschlossene Aufnahmen vorliegen"). Bisher passierte das NUR im
                // Aufnahme-Bildschirm: wer nach der Fahrt direkt auf „Verlauf" ging, dessen
                // Aufnahme blieb liegen, bis er zufaellig wieder auf „Aufnehmen" tippte.
                // `drain` haelt sich selbst ab, wenn schon einer laeuft, und ist ohne offene
                // Aufnahme in wenigen Zeilen wieder draussen — der Aufruf kostet also nichts.
                Recorder.refreshPending(ctx)
                Recorder.drain(ctx)
                // HUAWEI-Uhren: Empfaenger anmelden (nur wenn schon einmal verbunden) und
                // vollstaendig angekommene Sessions hochladen.
                HuaweiBruecke.start(ctx)
                scope.launch {
                    try {
                        val p = Api.me()
                        Protokoll.angemeldet(p.email)
                        p.language?.let { I18n.set(ctx, it) }
                        PumpUnit.set(ctx, p.pumpUnit ?: "hz")   // auf anderem Gerät geändert -> hier übernehmen
                        social = p.socialAllowed != false
                    }
                    catch (_: Exception) {}
                }
            }
        }
        lifecycleOwner.lifecycle.addObserver(obs)
        onDispose { lifecycleOwner.lifecycle.removeObserver(obs) }
    }
    // Online-Punkt (Online.kt): Abfragen nur, solange die App sichtbar ist. ON_START/ON_STOP der
    // Activity statt RESUME/PAUSE: ein Dialog oder der geteilte Bildschirm pausiert, die Punkte
    // sind dann aber weiter zu sehen. Beim Abmelden/Verlassen gilt die App als Hintergrund.
    DisposableEffect(lifecycleOwner) {
        val obs = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> OnlineStatus.setVordergrund(true)
                Lifecycle.Event.ON_STOP -> OnlineStatus.setVordergrund(false)
                else -> {}
            }
        }
        lifecycleOwner.lifecycle.addObserver(obs)
        onDispose { lifecycleOwner.lifecycle.removeObserver(obs); OnlineStatus.setVordergrund(false) }
    }

    // Rotes Abzeichen am Reiter „Chat" wie im Web (DmWidget): Summe `unread` aller Raeume. Abfrage beim Start, bei jeder
    // Rueckkehr in den Vordergrund, alle 60 s und beim Wechsel der Route (nach dem Lesen eines Raums faellt die Zahl).
    var chatUnread by remember { mutableStateOf(0) }
    var resumeZaehler by remember { mutableStateOf(0) }
    DisposableEffect(lifecycleOwner) {
        val obs = LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_RESUME) resumeZaehler++ }
        lifecycleOwner.lifecycle.addObserver(obs)
        onDispose { lifecycleOwner.lifecycle.removeObserver(obs) }
    }
    androidx.compose.runtime.LaunchedEffect(social, resumeZaehler, route) {
        if (!social) { chatUnread = 0; return@LaunchedEffect }
        while (true) {
            try { chatUnread = Api.chatRooms().sumOf { it.unread } } catch (_: Exception) {}
            kotlinx.coroutines.delay(60_000)
        }
    }

    val compareIds by CompareStore.refs.collectAsState()
    val recSt by Recorder.state.collectAsState()
    Scaffold(
        // Kein Status-Bar-Inset auf den Content legen — die inneren Screen-Topbars (PumpfoilTopBar)
        // zeichnen selbst hinter die Statusleiste (edge-to-edge, cyan bis ganz oben). Bottom-Bar
        // handhabt ihren Nav-Bar-Inset selbst (navigationBarsPadding).
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        // Bottom-Nav mobil IMMER sichtbar (wie die PWA: fixed bottom-0 auf allen Routen) —
        // auch in Detail-/Unterscreens wie Session-Detail. Highlight nur auf Top-Level-Tabs.
        bottomBar = {
            // Während der Aufnahme Nav-Bar ausblenden (fokussierter Recording-Modus).
            if (!recSt.recording) {
                Column {
                    // Upload-Leiste des Handy-Recorders DIREKT ueber der Navigationsleiste: so
                    // ist sie auf jedem Bildschirm dieselbe und sitzt dort, wo man ohnehin
                    // hinsieht. Sie zeigt sich nur, wenn wirklich etwas offen ist.
                    PhoneUploadBar()
                    PumpfoilBottomBar(route, social, chatUnread) { nav.switchTab(it) }
                }
            }
        },
        // Schwebender Vergleichs-Button (wie Web-CompareBar): sichtbar, sobald per Long-Press
        // Sessions markiert sind. Nicht auf dem Compare-Screen selbst.
        floatingActionButton = {
            if (compareIds.isNotEmpty() && route in TOP_LEVEL) {
                ExtendedFloatingActionButton(
                    onClick = { nav.navigate("compare") },
                    icon = { Icon(Icons.AutoMirrored.Filled.CompareArrows, contentDescription = null) },
                    text = { Text(I18n.t("compare.bar").replace("{n}", compareIds.size.toString())) },
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary,
                )
            }
        },
    ) { pad ->
        // Tipp auf ein Profilbild -> Profilseite (Online.kt, LocalOpenFoiler). Einmal hier gesetzt,
        // gilt es fuer jede Karte, Zeile und Chat-Nachricht darunter.
        androidx.compose.runtime.CompositionLocalProvider(LocalOpenFoiler provides { uid: Int -> nav.navigate("foiler/$uid") },
            LocalOpenTeam provides { sl: String -> nav.navigate("team/${Uri.encode(sl)}") },
            LocalOpenTeamEvent provides { sl: String, id: Int -> nav.navigate("teamevent/${Uri.encode(sl)}/$id") },
            // Federation: „Einstellungen › Federation › Zustimmung" (NetzweitKurz/Performance-Tor, FedEinwilligung.kt)
            LocalOpenFedZustimmung provides {
                ReiterSpeicher.von("federation", "netz").value = "zustimmung"
                nav.zuEinstellungen("federation")
            },
            LocalOpenPerformance provides {
                ReiterSpeicher.von("community", "bestenliste").value = "performance"
                nav.switchTab("community")
            },
            LocalOpenAnleitung provides { nav.navigate("guide") },
            LocalOpenDm provides (if (social) ({ uid: Int -> nav.navigate("dm/$uid") }) else null),
            LocalOpenSessionLauf provides { sid: Int, lauf: Int?, sprint: String? ->
                nav.navigate("session/$sid" + listOfNotNull(lauf?.let { "run=$it" }, sprint?.let { "sprint=${Uri.encode(it)}" })
                    .takeIf { it.isNotEmpty() }?.joinToString("&", prefix = "?").orEmpty())
            }) {
        androidx.compose.runtime.CompositionLocalProvider(LocalFeedbackUrl provides feedbackUrl(backEntry)) {
        // Federation: Einwilligung beim Login — nur wenn der Server sie verlangt (abfrage, FED_ABFRAGE) und noch nie gefragt
        FedGlobalAbfrage()
        NavHost(nav, startDestination = "home", modifier = Modifier.padding(pad)) {
            composable("home") { HomeScreen(onOpen = { id, v -> nav.navigate("session/$id" + (v?.let { "?v=$it" } ?: "")) }, onOpenSessions = { nav.switchTab("sessions") }, onOpenCommunity = { nav.switchTab("community") }, onRecord = { nav.navigate("record") }, onOpenSortedOut = { SessionsWunsch.setzeFilter("other"); nav.switchTab("sessions") }, onOnboarding = { nav.navigate("onboarding") }, social = social,
                                                onOpenSpot = { s -> nav.navigate("spot/${Uri.encode(s)}") },
                                                onOpenTeam = { sl -> nav.navigate("team/${Uri.encode(sl)}") },
                                                onOpenTeams = { nav.navigate("teams") },
                                                // Zahnrad der Profil-Vorschau -> Einstellungen › Privatsphaere; „Team gruenden" -> Einstellungen › Team.
                                                onPrivacy = { nav.zuEinstellungen("privat") },
                                                onOpenKommentare = { sid -> nav.navigate("kommentare/$sid?inhaber=true") },
                                                onTeamGegruendet = { sl -> nav.navigate("team/${Uri.encode(sl)}?tab=einstellungen") },
                                                onOpenEvent = { sl, id -> nav.navigate("teamevent/${Uri.encode(sl)}/$id") }) }
            composable("sessions") { SessionsScreen(onOpen = { id, v -> nav.navigate("session/$id" + (v?.let { "?v=$it" } ?: "")) }, onCompare = { nav.navigate("compare") }) }
            composable("community") { CommunityScreen(onOpen = { id -> nav.navigate("session/$id") }, onFoilStats = { nav.navigate("foilstats") }, onWatchStats = { nav.navigate("watchstats") }, onLayouts = { nav.navigate("layoutgallery") },
                onOpenRoute = { s, id -> nav.navigate("spot/${Uri.encode(s)}?route=$id") },
                onOpenEvent = { sl, id -> nav.navigate("teamevent/${Uri.encode(sl)}/$id") },
                onAlleEvents = { nav.navigate("events") }, onAlleTeams = { nav.navigate("teams") },
                onOpenTeam = { sl -> nav.navigate("team/${Uri.encode(sl)}") },
                onProfilLand = { nav.zuEinstellungen("ich") }) }
            // Marker/Treffer auf der Spot-Karte reichen die dort gewaehlte Sportart mit (wie die PWA).
            composable("spots") { SpotsScreen(onOpenSpot = { nav.navigate("spot/${Uri.encode(it)}") }, onOpenSession = { id -> nav.navigate("session/$id") },
                                              onOpenSpotSport = { s, sp -> nav.navigate("spot/${Uri.encode(s)}?sport=${Uri.encode(sp)}") },
                                              onOpenRoute = { s, id -> nav.navigate("spot/${Uri.encode(s)}?route=$id") }) }
            composable(
                "spot/{name}?sport={sport}&route={route}",
                arguments = listOf(navArgument("name") { type = NavType.StringType },
                                   navArgument("sport") { type = NavType.StringType; defaultValue = "all" },
                                   // gemerkte Route aus der Community-Liste: dort direkt aufrufen
                                   navArgument("route") { type = NavType.IntType; defaultValue = -1 }),
            ) { entry ->
                SpotSessionsScreen(
                    spot = entry.arguments?.getString("name").orEmpty(),
                    sport0 = entry.arguments?.getString("sport") ?: "all",
                    routeId = entry.arguments?.getInt("route")?.takeIf { it > 0 },
                    onBack = { nav.popBackStack() },
                    onOpen = { id -> nav.navigate("session/$id") },
                    onSpotChat = { s -> nav.navigate("chatroom/${Uri.encode("spot:" + s)}?label=${Uri.encode(s)}") },
                    social = social,
                )
            }
            composable("chat") { ChatScreen() }
            // Generische Chatraum-Route (nach scope) für alle Direkt-Links — Spot-Buttons & Home-Chats.
            composable(
                "chatroom/{scope}?label={label}",
                arguments = listOf(
                    navArgument("scope") { type = NavType.StringType },
                    navArgument("label") { type = NavType.StringType; defaultValue = "" },
                ),
            ) { entry ->
                ChatRoomByScope(
                    scope = entry.arguments?.getString("scope").orEmpty(),
                    label = entry.arguments?.getString("label").orEmpty(),
                    onBack = { nav.popBackStack() },
                )
            }
            composable("profile") {
                ProfileScreen(
                    onLogout = onLogout,
                    onFoilCalc = { nav.navigate("foilcalc") },
                    onFoilStats = { nav.navigate("foilstats") },
                    onCompare = { nav.navigate("compare") },
                    onImprint = { nav.navigate("impressum") },
                    onOnboarding = { nav.navigate("onboarding") },
                    onChangelog = { nav.navigate("changelog") },
                    onOpenFoiler = { uid -> nav.navigate("foiler/$uid") },
                    onOpenSpot = { s -> nav.navigate("spot/${Uri.encode(s)}") },
                    onOpenTeam = { sl -> nav.navigate("team/${Uri.encode(sl)}") },
                    onAlleTeams = { nav.navigate("teams") },
                    onTeamGegruendet = { sl -> nav.navigate("team/${Uri.encode(sl)}?tab=einstellungen") },
                    onOpenSession = { sid -> nav.navigate("session/$sid") },
                )
            }
            composable("foilcalc") { FoilCalculatorScreen(onBack = { nav.popBackStack() }) }
            composable("foilstats") {
                FoilStatsScreen(
                    onBack = { nav.popBackStack() },
                    onWatchStats = { nav.navigate("watchstats") },
                    // Das gewaehlte Foil wandert ueber einen Merker, nicht durch die Route: die
                    // Detailseite braucht Name, AR und die Zaehler, und die stehen in der Liste
                    // schon — ein zweiter Abruf nur fuer drei Textfelder waere Verschwendung.
                    onFoil = { f -> gewaehltesFoil = f; nav.navigate("foildetail") },
                )
            }
            composable("foildetail") {
                gewaehltesFoil?.let { f ->
                    FoilDetailScreen(foil = f, onBack = { nav.popBackStack() },
                                     onOpen = { id -> nav.navigate("session/$id") })
                }
            }
            composable("watchstats") { WatchStatsScreen(onBack = { nav.popBackStack() }, onFoilStats = { nav.navigate("foilstats") }) }
            composable("alarm") { AlarmScreen(onBack = { nav.popBackStack() }) }
            // Einrichtungs-Assistent (portiert aus der PWA). Erreichbar ueber das Profil und
            // ueber die Weiche fuer neue Konten (s. `onboardingDue`).
            composable("onboarding") { OnboardingScreen(onFertig = { nav.popBackStack() }) }
            composable("datafields") {
                DataFieldsScreen(onBack = { nav.popBackStack() },
                    onGallery = { nav.navigate("layoutgallery") })
            }
            composable("layoutgallery") { LayoutGalleryScreen(onBack = { nav.popBackStack() }) }
            composable("record") { RecordScreen(onBack = { nav.popBackStack() }) }
            composable("compare") { CompareScreen(onBack = { nav.popBackStack() }, onOpen = { id -> nav.navigate("session/$id") }) }
            composable("garminpair") { GarminPairScreen(onBack = { nav.popBackStack() }) }
            composable("guide") { GuideScreen(onBack = { nav.popBackStack() }) }
            composable("impressum") { ImpressumScreen(onBack = { nav.popBackStack() }) }
            composable("changelog") { ChangelogScreen(onBack = { nav.popBackStack() }) }
            composable(
                // `run`/`sprint` (11.11.2026, Bestenlisten): Lauf vorauswaehlen bzw. den gewerteten Sprint-Abschnitt hervorheben.
                "session/{id}?v={v}&run={run}&sprint={sprint}",
                arguments = listOf(
                    navArgument("id") { type = NavType.IntType },
                    navArgument("v") { type = NavType.StringType; nullable = true; defaultValue = null },
                    navArgument("run") { type = NavType.StringType; nullable = true; defaultValue = null },
                    navArgument("sprint") { type = NavType.StringType; nullable = true; defaultValue = null },
                ),
            ) { entry ->
                SessionDetailScreen(
                    id = entry.arguments?.getInt("id") ?: 0,
                    dataVersion = entry.arguments?.getString("v")?.toLongOrNull(),
                    startLauf = entry.arguments?.getString("run")?.toIntOrNull(),
                    sprintKennzahl = entry.arguments?.getString("sprint")?.takeIf { it.startsWith("sprint_") },
                    onBack = { nav.popBackStack() },
                    onLabel = { sid -> nav.navigate("labeling/$sid") },
                    onOpenSession = { sid -> nav.navigate("session/$sid") },
                    onSpotChat = { s -> nav.navigate("chatroom/${Uri.encode("spot:" + s)}?label=${Uri.encode(s)}") },
                    onSpotSessions = { s -> nav.navigate("spot/${Uri.encode(s)}") },
                    social = social,
                    onKommentare = { sid, inhaber -> nav.navigate("kommentare/$sid?inhaber=$inhaber") },
                    onKommentareEinschalten = { nav.zuEinstellungen("privat") },
                    // Alte ID einer zusammengefuehrten Session: durch die neue ersetzen (kein Zurueck auf die alte).
                    onWeitergeleitet = { neu -> nav.navigate("session/$neu") { popUpTo("session/{id}?v={v}&run={run}&sprint={sprint}") { inclusive = true } } },
                    // Getrennt / wieder zusammengefuehrt: die offenen Session-Seiten gibt es nicht mehr — alle vom Stapel, sonst fuehrt
                    // „Zurueck“ auf „Serverfehler (404)“ (Befund 25.12.2026).
                    onErsetzt = { neu ->
                        while (nav.currentDestination?.route?.startsWith("session/{id}") == true && nav.popBackStack()) { /* weiter */ }
                        nav.navigate("session/$neu")
                    },
                )
            }
            // Kommentare einer Session (Chat-Raum session:<id>, ChatScreen.kt SessionKommentareRaum).
            composable(
                "kommentare/{id}?inhaber={inhaber}",
                arguments = listOf(navArgument("id") { type = NavType.IntType },
                    navArgument("inhaber") { type = NavType.BoolType; defaultValue = false }),
            ) { entry ->
                SessionKommentareRaum(sessionId = entry.arguments?.getInt("id") ?: 0,
                    inhaber = entry.arguments?.getBoolean("inhaber") ?: false, onBack = { nav.popBackStack() })
            }
            composable(
                "labeling/{id}",
                arguments = listOf(navArgument("id") { type = NavType.IntType }),
            ) { entry ->
                LabelingScreen(id = entry.arguments?.getInt("id") ?: 0, onBack = { nav.popBackStack() })
            }
            // Native Profilseite eines Nutzers (Web: /foiler/<id>, Foiler.tsx).
            composable(
                "foiler/{id}",
                arguments = listOf(navArgument("id") { type = NavType.IntType }),
            ) { entry ->
                FoilerScreen(
                    userId = entry.arguments?.getInt("id") ?: 0,
                    onBack = { nav.popBackStack() },
                    onOpenSession = { sid -> nav.navigate("session/$sid") },
                    onOpenSpot = { s -> nav.navigate("spot/${Uri.encode(s)}") },
                    onChat = { uid -> nav.navigate("dm/$uid") },
                    // „Profilseite ist abgeschaltet" -> dort schaltet man sie wieder an: Einstellungen › Privatsphaere.
                    onSettings = { nav.zuEinstellungen("privat") },
                    social = social,
                )
            }
            // Teams & Events (01.11.2026, docs/TEAMS.md „Native-Port"): Teamseite, Event-Seite, Alle Teams, Alle Events.
            // Teamverwaltung seit 01.12.2026 als Reiter der Teamseite (Web 6af56dc6): Zahnrad und eigener Bildschirm entfallen;
            // `tab` waehlt einen Reiter vor (nach dem Gruenden: „einstellungen").
            composable(
                "team/{slug}?tab={tab}",
                arguments = listOf(navArgument("slug") { type = NavType.StringType },
                    navArgument("tab") { type = NavType.StringType; nullable = true; defaultValue = null }),
            ) { entry ->
                TeamScreen(
                    slug = entry.arguments?.getString("slug").orEmpty(),
                    startReiter = entry.arguments?.getString("tab"),
                    onBack = { nav.popBackStack() },
                    onOpenEvent = { sl, id -> nav.navigate("teamevent/${Uri.encode(sl)}/$id") },
                    onOpenSession = { sid -> nav.navigate("session/$sid") },
                    onChat = { sc, lb -> nav.navigate("chatroom/${Uri.encode(sc)}?label=${Uri.encode(lb)}") },
                    // Neue Teamadresse: die Seite durch die neue ersetzen (die alte Adresse gibt es nicht mehr).
                    onNeuerSlug = { neu ->
                        nav.popBackStack()
                        nav.navigate("team/${Uri.encode(neu)}?tab=einstellungen")
                    },
                    onGeloescht = { nav.popBackStack() },
                    social = social,
                )
            }
            composable(
                "teamevent/{slug}/{id}",
                arguments = listOf(navArgument("slug") { type = NavType.StringType }, navArgument("id") { type = NavType.IntType }),
            ) { entry ->
                val sl = entry.arguments?.getString("slug").orEmpty()
                TeamEventScreen(
                    slug = sl,
                    eventId = entry.arguments?.getInt("id") ?: 0,
                    onBack = { nav.popBackStack() },
                    // Kam man von der Teamseite, fuehrt der Teamname dorthin zurueck statt eine zweite Teamseite zu stapeln.
                    onOpenTeam = { s ->
                        val vorher = nav.previousBackStackEntry
                        if (vorher?.destination?.route == "team/{slug}?tab={tab}" && vorher.arguments?.getString("slug") == s) nav.popBackStack()
                        else nav.navigate("team/${Uri.encode(s)}")
                    },
                    onOpenSession = { sid -> nav.navigate("session/$sid") },
                    // Hinweis auf das Opt-out globaler Events -> Einstellungen › Privatsphaere (Web 06.11.2026).
                    onPrivacy = { nav.zuEinstellungen("privat") },
                )
            }
            // Einladungslink eines Teams (TeamEinladung.kt); danach ersetzt die Teamseite die Einladung.
            composable(
                "teameinladung/{slug}/{teil}",
                arguments = listOf(navArgument("slug") { type = NavType.StringType }, navArgument("teil") { type = NavType.StringType }),
            ) { entry ->
                TeamEinladungScreen(
                    slug = entry.arguments?.getString("slug").orEmpty(),
                    teil = entry.arguments?.getString("teil").orEmpty(),
                    onBack = { nav.popBackStack() },
                    onOpenTeam = { sl -> nav.popBackStack(); nav.navigate("team/${Uri.encode(sl)}") },
                )
            }
            composable("meineteams") {
                MeineTeamsScreen(onBack = { nav.popBackStack() }, onOpenTeam = { sl -> nav.navigate("team/${Uri.encode(sl)}") },
                    onAlleTeams = { nav.navigate("teams") },
                    onTeamGegruendet = { sl -> nav.navigate("team/${Uri.encode(sl)}?tab=einstellungen") })
            }
            composable("teams") { TeamsAlleScreen(onBack = { nav.popBackStack() }, onOpenTeam = { sl -> nav.navigate("team/${Uri.encode(sl)}") },
                onGruenden = { nav.navigate("meineteams") }) }
            composable("events") {
                EventsAlleScreen(onBack = { nav.popBackStack() }, onOpenEvent = { sl, id -> nav.navigate("teamevent/${Uri.encode(sl)}/$id") })
            }
            // 1:1-Chat ueber die User-ID (Knopf „Nachricht" auf der Profilseite).
            composable(
                "dm/{id}",
                arguments = listOf(navArgument("id") { type = NavType.IntType }),
            ) { entry ->
                ChatRoomByUser(userId = entry.arguments?.getInt("id") ?: 0, onBack = { nav.popBackStack() })
            }
        }
        }
        }
    }
}

// Tab-Wechsel mit Zustands-Erhalt (Standard-Compose-Navigationsmuster).
private fun NavController.switchTab(route: String) {
    // Ein Tipp im Menue fuehrt IMMER zur Uebersicht des Bereichs. Mit restoreState kam der
    // gespeicherte Zustand zurueck — alte Scroll-Position bzw. die zuletzt geoeffnete Session, die
    // dann weiter im Stack lag. Gleiche Regel wie in der PWA und in der iOS-App; zum Blaettern
    // zwischen Sessions gibt es „Aelter"/„Neuer". Preis: die Scroll-Position geht beim Wechsel weg.
    navigate(route) {
        popUpTo(graph.findStartDestination().id) { saveState = false }
        launchSingleTop = true
        restoreState = false
    }
}

// Einstellungen (Route "profile") auf einem bestimmten Reiter oeffnen — wie im Web `/einstellungen?tab=…`.
private fun NavController.zuEinstellungen(reiter: String) {
    ReiterSpeicher.von("einstellungen", "uebersicht").value = reiter
    switchTab("profile")
}

// Eigene Bottom-Nav: Markierung umschließt Icon UND Label, enger Icon<->Label-Abstand.
@Composable
private fun PumpfoilBottomBar(route: String?, social: Boolean = true, chatUnread: Int = 0, onSelect: (String) -> Unit) {
    // Wie im Web (docs/UX-IA.md, App-Port Phase 2, 04.11.2026): Home · Community · Sessions · Spots · Chat · Zahnrad.
    // „Verlauf" ist ein Teil von Home › Stats, die Einstellungen (Route "profile") nur als Zahnrad ohne Text.
    data class Tab(val route: String, val label: String, val icon: ImageVector, val nurIcon: Boolean = false)
    val tabs = listOfNotNull(
        Tab("home", I18n.t("nav.home"), Icons.Filled.Home),
        Tab("community", I18n.t("home.community"), Icons.Filled.Groups),   // Ansehen ok auch <13 (nur Chat/Schreiben aus)
        Tab("sessions", I18n.t("nav.sessions"), Icons.AutoMirrored.Filled.List),
        Tab("spots", I18n.t("nav.spots"), Icons.Filled.Place),
        if (social) Tab("chat", I18n.t("nav.chat"), Icons.Filled.Forum) else null,   // unter 13: nur Chat aus
        Tab("profile", I18n.t("nav.settings"), Icons.Filled.Settings, nurIcon = true),
    )
    Surface(tonalElevation = 3.dp, color = MaterialTheme.colorScheme.surface) {
        Row(
            Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 4.dp, vertical = 6.dp).height(IntrinsicSize.Min),
        ) {
            tabs.forEach { t ->
                val sel = route == t.route
                // Nicht gewaehlt: mehr Kontrast als onSurfaceVariant (Jan, 07.10.2026) — hell slate-600,
                // dunkel slate-300, wie Web und iOS.
                val dunkel = MaterialTheme.colorScheme.background.luminance() < 0.5f
                val c = if (sel) MaterialTheme.colorScheme.primary
                        else if (dunkel) Color(0xFFCBD5E1) else Color(0xFF475569)
                Column(
                    Modifier.weight(1f).fillMaxHeight()
                        .clip(RoundedCornerShape(14.dp))
                        .clickable { onSelect(t.route) }
                        .then(if (sel) Modifier.background(MaterialTheme.colorScheme.primary.copy(alpha = 0.14f)) else Modifier)
                        .padding(vertical = 5.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    if (t.nurIcon) {
                        Icon(t.icon, contentDescription = t.label, tint = c, modifier = Modifier.size(26.dp))
                    } else {
                        androidx.compose.foundation.layout.Box {
                            Icon(t.icon, contentDescription = null, tint = c, modifier = Modifier.size(22.dp))
                            if (t.route == "chat" && chatUnread > 0) ChatAbzeichen(chatUnread, Modifier.align(Alignment.TopEnd).offset(x = 9.dp, y = (-5).dp))
                        }
                        Spacer(Modifier.height(1.dp))
                        Text(t.label, color = c, maxLines = 1, softWrap = false, fontSize = 10.sp)
                    }
                }
            }
        }
    }
}


/** Rotes Zaehler-Abzeichen wie im Web (bg-red-500, weisse fette Zahl), ab 100 „99+". */
@Composable
fun ChatAbzeichen(n: Int, modifier: Modifier = Modifier) {
    Text(if (n > 99) "99+" else n.toString(), color = Color.White, fontSize = 10.sp,
        fontWeight = androidx.compose.ui.text.font.FontWeight.Bold, maxLines = 1,
        modifier = modifier.background(Color(0xFFEF4444), RoundedCornerShape(50))
            .defaultMinSize(minWidth = 18.dp).padding(horizontal = 4.dp, vertical = 1.dp),
        textAlign = androidx.compose.ui.text.style.TextAlign.Center)
}
