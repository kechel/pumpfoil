package org.pumpfoil.watch

import android.Manifest
import android.content.Context
import android.content.Intent
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.wear.ambient.AmbientLifecycleObserver
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.clickable
import androidx.compose.foundation.verticalScroll
import androidx.wear.compose.foundation.SwipeToDismissValue
import androidx.wear.compose.foundation.rememberSwipeToDismissBoxState
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.Canvas
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.wear.compose.foundation.CurvedLayout
import androidx.wear.compose.foundation.curvedComposable
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.lifecycleScope
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.isSpecified
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.material.*
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.ScalingLazyColumnDefaults
import androidx.wear.compose.foundation.ExperimentalWearFoundationApi
import androidx.wear.compose.foundation.LocalReduceMotion
import androidx.wear.compose.foundation.ReduceMotion
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.compose.ui.res.painterResource
import android.os.Looper
import kotlin.math.sqrt
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONObject

class MainActivity : ComponentActivity(), AmbientLifecycleObserver.AmbientLifecycleCallback {
    private val perms = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()) {}

    /**
     * Always-on: der Beobachter wird in `onCreate` angemeldet — so verlangt es die AndroidX-Doku,
     * und offenbar nur so wirkt er.
     *
     * **Warum das hier steht:** bis 04.09. haengten wir ihn erst WAEHREND der Aufnahme aus einem
     * Compose-`DisposableEffect` ein, damit die App im Leerlauf nicht dauerhaft gedimmt stehen
     * bleibt. Ein Wear-Entwickler hat gemeldet, dass Always-on bei ihm gar nicht griff und die
     * App nach rund zwei Minuten zuging — mitten in der Aufnahme, wo man die Werte gerade sehen
     * will. Jetzt: immer angemeldet, und im Leerlauf treten wir in `onEnterAmbient` freiwillig
     * zurueck, damit das Watchface wieder erscheint. Das ist derselbe Effekt wie vorher, nur an
     * der Stelle entschieden, an der er auch funktioniert.
     */
    private val ambient by lazy { AmbientLifecycleObserver(this, this) }

    // App verlassen (Wischen/Zurueck beendet die Activity) ohne laufende Aufnahme -> dem Server
    // sagen, damit er die Uhr nicht weiter als „gerade am Pumpen" zaehlt (wie Garmin 1.0.93).
    // Nur bei isFinishing: Display aus oder Wechsel in eine andere App beendet nichts.
    override fun onDestroy() {
        if (isFinishing && !Recorder.state.value.recording && !Api.deviceToken.isNullOrBlank()) {
            kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO + kotlinx.coroutines.SupervisorJob())
                .launch { try { Api.appClosed() } catch (_: Exception) {} }
        }
        super.onDestroy()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        lifecycle.addObserver(ambient)
        Api.load(applicationContext)
        Api.positionNeu()               // Spot-Meldung beim ersten GPS-Fix, einmal je App-Start
        I18n.load(applicationContext)   // gecachte Profil-Sprache (offline-tauglich)
        // Kann Health Services hier Ortung fuer Uebungen? Ergebnis cachen, der Aufnahme-Dienst liest
        // es beim Start (GPS nach Doku, Wear 1.2.40; s. RecorderService.hsOrtMoeglich).
        RecorderService.pruefeHsOrt(applicationContext)
        requestPerms()
        setContent { AppUi() }
        // Display anlassen, wenn der Recorder es verlangt (Uhr pausiert den Sensor bei Display aus,
        // s. RecorderService.displayAnlassen) — nur bei laufender, nicht pausierter Aufnahme.
        lifecycleScope.launch {
            kotlinx.coroutines.flow.combine(Recorder.state, Recorder.displayAn) { st, an ->
                an && st.recording && !st.paused
            }.collect { an ->
                if (an) window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                else window.clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
        }
    }

    override fun onEnterAmbient(details: AmbientLifecycleObserver.AmbientDetails) {
        // Die App bleibt auf dem Schirm, solange sie laeuft — ohne Ausnahme und ohne Frist.
        //
        // Bis 19.09.2026 stand hier ein `moveTaskToBack(true)`, sobald gerade nicht aufgezeichnet
        // wurde. Gemeldet von Fahrer A (Galaxy Watch Ultra): „the app always goes into the background, (Fall 2026-09-19-a)
        // so I only see the watch face instead of the app."
        //
        // Jan dazu, und das ist die Regel: „die uhr muss waehrend der gesamten zeit in der die app
        // laeuft on screen bleiben, im start-screen ist das noch am aller unwichtigsten, wenn die
        // dann waehrend des on-foils verschwindet ist natuerlich am schlimmsten." Mit nassen
        // Haenden auf dem Board laesst sich eine Uhr nicht bedienen — verschwindet die Anzeige,
        // sieht man weder Tempo noch Laufzeit und findet auch nicht zurueck. Wer die App zumacht,
        // macht sie zu; das ist die einzige Art, sie loszuwerden.
        AmbientState.aktiv.value = true
        AmbientState.einbrennschutz.value = details.burnInProtectionRequired
        Recorder.ambientRein()
        // RUECKFALL „wecken" (Wear 1.2.55, Server displayAn = "wecken"): Uhren mit Zweit-Prozessor (OPPO Watch X2)
        // pausieren den Accel im Ambient, FLAG_KEEP_SCREEN_ON verhindert das Ambient nicht (Feldtest 18.12.2026).
        // Dann den Bildschirm sofort wieder wecken — nur waehrend der Aufnahme mit normalem Accel (Recorder.displayAn;
        // seit 1.2.57 ab dem Start gesetzt, vorher erst nach dem ersten Waechter-Eingriff). Nicht dokumentiert, kostet Akku: nur per Server-Schalter.
        val st = Recorder.state.value
        val modus = getSharedPreferences("pumpfoil", MODE_PRIVATE).getString("display_an", "auto")
        if (modus == "wecken" && Recorder.displayAn.value && st.recording && !st.paused) {
            try {
                @Suppress("DEPRECATION")
                val wl = (getSystemService(POWER_SERVICE) as android.os.PowerManager).newWakeLock(
                    android.os.PowerManager.SCREEN_BRIGHT_WAKE_LOCK or android.os.PowerManager.ACQUIRE_CAUSES_WAKEUP,
                    "pumpfoil:wecken")
                wl.acquire(1_000L)
                Recorder.messwegGeweckt++
            } catch (_: RuntimeException) { /* Uhr erlaubt es nicht — dann eben Ambient */ }
        }
    }

    /** Systemtakt (~1/min): nur dann darf im Ambient neu gezeichnet werden. */
    override fun onUpdateAmbient() { AmbientState.takt.value += 1 }

    override fun onExitAmbient() { AmbientState.aktiv.value = false; Recorder.ambientRaus() }

    /**
     * Wassersperre („Wet Mode"): sperrt die Bedienung, bis man die Krone drueckt.
     *
     * Beim Pumpen schlaegt dauernd Wasser aufs Display und loest Aktionen aus — genau das hat ein
     * Nutzer am 04.09. gemeldet, samt Weg dorthin. Der Broadcast ist von Google nicht
     * dokumentiert, auf Wear OS aber der uebliche; `relaunch_component_name` sorgt dafuer, dass
     * nach dem Entsperren WIEDER UNSERE Aufnahme vorn steht und nicht das Watchface.
     */
    fun wassersperre() {
        try {
            sendBroadcast(Intent("com.google.android.wearable.action.ENABLE_WET_MODE")
                .putExtra("relaunch_component_name", componentName.flattenToString()))
        } catch (t: Throwable) {
            android.util.Log.w("Pumpfoil", "Wassersperre nicht verfuegbar", t)
        }
    }

    // Ortung systemweit aus? Dann ist die Berechtigung da, es kommen aber trotzdem nie Fixes.
    // Im Zweifel (Exception) true zurueckgeben — lieber nicht warnen als falsch warnen.
    private fun locationEnabled(ctx: Context): Boolean =
        try { (ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager).isLocationEnabled }
        catch (_: Exception) { true }

    private fun requestPerms() {
        val p = mutableListOf(
            Manifest.permission.ACCESS_FINE_LOCATION,
            pulsRecht(),
            // Fuer das Tempo aus Health Services (GPS nach Doku, 1.2.40) — s. RecorderService.hsOrtMoeglich.
            Manifest.permission.ACTIVITY_RECOGNITION,
        )
        if (Build.VERSION.SDK_INT >= 33) p.add(Manifest.permission.POST_NOTIFICATIONS)
        // Merken, dass der Standort schon einmal abgefragt wurde: sagt shouldShowRequestPermission-
        // Rationale spaeter „nein", ist es ein endgueltiges Ablehnen -> direkt in die Einstellungen
        // fuehren statt einen Dialog zu starten, der sofort wieder mit „denied" zurueckkommt.
        getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
            .edit().putBoolean("locAsked", true).apply()
        perms.launch(p.toTypedArray())
    }

    @Composable
    private fun AppUi() {
        // Pairing ist optional: ohne Token kann man trotzdem aufnehmen (lokal) und
        // später verbinden -> die Sessions werden dann automatisch nachgesynct.
        var paired by remember { mutableStateOf(Api.deviceToken != null) }
        var skipped by remember { mutableStateOf(false) }
        var forcePair by remember { mutableStateOf(false) }   // „Neu verbinden" trotz (ungültigem) Token
        MaterialTheme {
            if (forcePair || (!paired && !skipped))
                PairScreen(onPaired = { paired = true; forcePair = false; skipped = false },
                           onSkip = { skipped = true; forcePair = false })
            else RecordScreen(onWantPair = { forcePair = true })
        }
    }

    // Reverse-Pairing: die Uhr erzeugt einen Code, der Nutzer trägt ihn auf
    // pumpfoil.org (Account) ein. Tippen auf der Uhr wäre umständlich -> stattdessen
    // pollt die Uhr, bis der Code eingelöst ist, und holt sich dann das Token.
    @Composable
    private fun PairScreen(onPaired: () -> Unit, onSkip: () -> Unit) {
        val scope = rememberCoroutineScope()
        var code by remember { mutableStateOf("") }
        var claimToken by remember { mutableStateOf("") }
        var error by remember { mutableStateOf("") }
        var busy by remember { mutableStateOf(false) }

        // Solange ein Code da ist: alle 3 s pollen, ob er eingelöst wurde.
        LaunchedEffect(claimToken) {
            if (claimToken.isEmpty()) return@LaunchedEffect
            while (true) {
                kotlinx.coroutines.delay(3000)
                val token = try { Api.pairPoll(claimToken) } catch (_: Exception) { null }
                if (token != null) { Api.saveToken(applicationContext, token); onPaired(); break }
            }
        }

        // Scrollbar + großzügiger Rand: bei großer System-Schrift darf nichts am runden Rand
        // abgeschnitten werden (Wear-Qualitätsrichtlinie Schriftgröße). Scaffold + PositionIndicator
        // zeigt die von Wear geforderte Scroll-Anzeige.
        val scroll = rememberScrollState()
        Scaffold(positionIndicator = { PositionIndicator(scrollState = scroll) }) {
        Column(
            Modifier.fillMaxSize().verticalScroll(scroll)
                .padding(horizontal = 16.dp, vertical = 28.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(I18n.t("pair.title"), style = MaterialTheme.typography.title3, textAlign = TextAlign.Center)
            Spacer(Modifier.height(6.dp))
            if (code.isEmpty()) {
                Text(I18n.t("pair.howto"),
                    style = MaterialTheme.typography.caption2, textAlign = TextAlign.Center)
                Spacer(Modifier.height(8.dp))
                // Chip statt (rundem) Button: der lange Text „Pairing-Code erzeugen" passt
                // sonst nicht in den Kreis und bricht um.
                CompactChip(enabled = !busy, onClick = {
                    busy = true; error = ""
                    scope.launch {
                        try { val (c, t) = Api.pairInit(); code = c; claimToken = t }
                        catch (e: Exception) { error = e.message ?: I18n.t("common.error") }
                        busy = false
                    }
                }, label = { Text(if (busy) "…" else I18n.t("pair.gen"), style = MaterialTheme.typography.caption2) })
            } else {
                Text(I18n.t("pair.enterOn"),
                    style = MaterialTheme.typography.caption2, textAlign = TextAlign.Center)
                Spacer(Modifier.height(4.dp))
                Text(code, style = MaterialTheme.typography.display2, color = Color(0xFF22D3EE))
                Spacer(Modifier.height(6.dp))
                Row(verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp)
                    Text(I18n.t("pair.waiting"),
                        style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8))
                }
            }
            if (error.isNotEmpty()) Text(error, style = MaterialTheme.typography.caption2)
            Spacer(Modifier.height(8.dp))
            // Ohne Pairing aufnehmen — Sessions werden lokal gespeichert, später gesynct.
            CompactChip(onClick = onSkip,
                label = { Text(I18n.t("pair.later"), style = MaterialTheme.typography.caption2) })
        }
        }
    }

    @OptIn(ExperimentalFoundationApi::class)
    @Composable
    private fun RecordScreen(onWantPair: () -> Unit = {}) {
        val sRoh by Recorder.state.collectAsState()
        // GPS WEG waehrend der Aufnahme (Garmin-Fall eines Nutzers, 25.10.2026): sekuendlich aus dem Alter der
        // letzten Position abgeleitet — der Zustand selbst aendert sich nur, wenn Positionen KOMMEN. Ist
        // GPS weg, gilt es fuer die ganze Ansicht als schlecht: Tempo „--" statt 0, Balken „GPS suchen".
        var jetzt by remember { mutableStateOf(SystemClock.elapsedRealtime()) }
        LaunchedEffect(sRoh.recording) {
            while (sRoh.recording) { delay(1000); jetzt = SystemClock.elapsedRealtime() }
        }
        val gpsWegJetzt = gpsWeg(sRoh, jetzt)
        val s0 = if (sRoh.recording) sRoh.copy(elapsedSec = (Recorder.elapsedMs() / 1000).toLong().coerceAtLeast(sRoh.elapsedSec)) else sRoh
        val s = if (gpsWegJetzt && !s0.gpsPoor) s0.copy(gpsPoor = true, speedKmh = 0.0, speed3sKmh = 0.0) else s0
        val ctx = LocalContext.current
        val scope = rememberCoroutineScope()
        // Konfigurierte Ansichten von der Web-App laden (Felder je Seite + Farbe/Alarm).
        // Default = sinnvolles Mehr-Seiten-Layout, bis die Account-Config gesynct ist.
        var views by remember { mutableStateOf(DEFAULT_VIEWS) }
        var colorBy by remember { mutableStateOf(false) }
        var alarm by remember { mutableStateOf(WatchAlarm()) }
        var syncing by remember { mutableStateOf(false) }
        var configJob by remember { mutableStateOf<Job?>(null) }
        var manualAlarm by remember { mutableStateOf(false) }
        var alarmDefault by remember { mutableStateOf("foil") }   // Vorwahl: "foil" | "fixed"
        var foils by remember { mutableStateOf<List<FoilOpt>>(emptyList()) }
        var showSaved by remember { mutableStateOf(false) }   // Post-Stop-Screen (wie Garmin)
        // Nach VERWERFEN gehoert kein „Gespeichert"-Screen (und schon gar kein Hinweis ueber die
        // gespeicherte Aufnahme) — beides kommt sonst, weil Verwerfen genauso recording=false setzt.
        var verworfen by remember { mutableStateOf(false) }
        var wasRecording by remember { mutableStateOf(false) }
        var showFoilPicker by remember { mutableStateOf(false) }
        // Sportart-Wahl (19.10.2026): Liste vom Server (Standard zuerst); null = nicht gewaehlt.
        var sports by remember { mutableStateOf<List<SportOpt>>(emptyList()) }
        var sessionSport by remember { mutableStateOf<SportOpt?>(null) }
        var foilLabel by remember { mutableStateOf("") }        // gewählte Foil (Anzeige "Foil: <name>")
        var sessionFoilId by remember { mutableStateOf<Int?>(null) }   // Foil = Metadaten (+ Auto-Schwellen)
        var alarmSource by remember { mutableStateOf("foil") }         // "foil" | "manual" (Schwellen-Quelle)
        var offFoil by remember { mutableStateOf(listOf(12, 17, 16)) }   // Lauf-Ende-Screen (kurz nach Lauf-Ende)
        // Pausen-Screen (Dümpeln zwischen den Läufen): Default Uhrzeit · Läufe · Puls, per
        // Account-Config überschreibbar (pauseView). Fehlt der Key -> Default bleibt.
        var pauseView by remember { mutableStateOf(listOf(12, 20, 2)) }
        var autoStart by remember { mutableStateOf(false) }              // GPS-Auto-Start (Config)
        // Profil-Einstellung: "hold" (Default) = 2 s halten, "press" = ein Druck genuegt.
        // Gilt fuer alle Uhren des Nutzers (kein Geraete-Override) — s. /api/devices/config.
        var stopMode by remember { mutableStateOf("hold") }
        // Wassersperre aus dem Profil: "auto" = anbieten, aber NICHT von selbst einschalten
        // (Default, aendert fuer bestehende Nutzer nichts) | "on" = beim Start sperren | "off".
        var wasserSperrModus by remember { mutableStateOf("auto") }
        // Ist der Touch gerade gesperrt? Wie auf Zepp: ein Schild ueber der Oberflaeche schluckt
        // die Tropfen, 2 s Halten gibt wieder frei.
        var touchGesperrt by remember { mutableStateOf(false) }
        var sperrHinweis by remember { mutableStateOf(false) }
        // Haltebeginn (0 = kein Finger) und „die 2 s sind voll". Letzteres schaltet das Symbol
        // um, WAEHREND noch gehalten wird — sonst weiss man nicht, wann man loslassen darf
        // (Jan, 18.09.2026: „das waere das richtige feedback wann ich endlich loslassen darf").
        var haltenSeit by remember { mutableStateOf(0L) }
        val freigabeReif = remember { mutableStateOf(false) }
        LaunchedEffect(haltenSeit) {
            freigabeReif.value = false
            if (haltenSeit == 0L) return@LaunchedEffect
            kotlinx.coroutines.delay(SPERRE_HALTEN_MS)
            freigabeReif.value = true
        }
        // Eigene Layouts (F2/F3). `pages`/`offFoilPages` sind gemischte Saetze: ein Eintrag ist
        // entweder eine 3-Feld-Seite oder eine Layout-ID. `layoutsOn` ist nur die VOREINSTELLUNG
        // des Schalters beim App-Start — danach entscheidet der Nutzer am Handgelenk (wie Garmin).
        var onFoilPages by remember { mutableStateOf<List<WatchPageRef>>(emptyList()) }
        var offFoilPages by remember { mutableStateOf<List<WatchPageRef>>(emptyList()) }
        // Pausen-Seiten (F3), wie Garmin `_setFor(:paused)`: eigener Satz fuer die manuelle Pause.
        // null = keiner geliefert -> die klassische Pausen-Ansicht (pauseView) als einzige Seite.
        var pausePages by remember { mutableStateOf<List<WatchPageRef>?>(null) }
        // „Auch die uebrigen Seiten" (Profil, Standard an): in der Pause nach den Pausen-Seiten
        // auch die Datenseiten erreichbar — wie Garmin `_ring()`.
        var browseAll by remember { mutableStateOf(true) }
        var layoutsPref by remember { mutableStateOf(LocalStore.layoutsPref(ctx)) }   // null = automatisch
        var layoutsServerDefault by remember { mutableStateOf(false) }
        // Neueste im Store freigegebene Version (Server: appmeta._APP_META["wear"]). Leer = kein
        // Hinweis. Bis 2026-07-30 fragte die Wear-App das Feld gar nicht ab, obwohl der Server es
        // mitschickt — der Nutzer erfuhr also nie von einem Update.
        var storeVersion by remember { mutableStateOf("") }
        // Handy-Recorder desselben Kontos (wie Garmin 1.0.93): 0 = nichts zeigen, 1 = nimmt auf,
        // 2 = laeuft, aber seit phoneRecAgo min keine Daten. Aus /config und alle 90 s /live-status.
        var phoneRec by remember { mutableStateOf(0) }
        var phoneRecAgo by remember { mutableStateOf(0) }
        fun lesePhoneRec(o: JSONObject?) {
            phoneRec = o?.optInt("state", 0) ?: 0
            phoneRecAgo = o?.optInt("ago_min", 0) ?: 0
        }

        fun applyConfig(c: JSONObject) {
            if (c.has("language")) I18n.set(ctx, c.optString("language", "de"))
            storeVersion = c.optString("latestVersion", "")
            if (c.has("phone_rec")) lesePhoneRec(c.optJSONObject("phone_rec"))
            val vs = c.optJSONArray("views")
            if (vs != null && vs.length() > 0) {
                views = (0 until vs.length()).map { i ->
                    val row = vs.getJSONArray(i)
                    (0 until row.length()).map { row.getInt(it) }
                }
            }
            // Layout-Paket. Die Seiten tragen ihre Layout-Definition INLINE (Tag-Byte, s. WatchLayout.kt);
            // fehlt das Paket, bleiben die klassischen 3-Feld-Seiten unveraendert stehen.
            layoutsServerDefault = c.optBoolean("layoutsOn", false)
            onFoilPages = parsePageRefs(c.optJSONArray("pages")) ?: pagesFromViews(views)
            pausePages = parsePageRefs(c.optJSONArray("pausePages"))?.ifEmpty { null }
            browseAll = c.optBoolean("browseAll", true)
            offFoilPages = parsePageRefs(c.optJSONArray("offFoilPages"))
                ?: listOf(WatchPageRef.Classic(c.optJSONArray("offFoilView").let { a ->
                    if (a == null) offFoil else (0 until a.length()).map { a.getInt(it) }
                }))
            colorBy = c.optBoolean("colorByValue", false)
            // Wert-Skalen der Layout-Grafiken. Puls-Zonen kommen aus dem Profil (Wear OS hat
            // keine Zonen-API) — fehlt der Key (alter Server), bleibt der bisherige Wert.
            c.optJSONArray("hrZones")?.let { z ->
                if (z.length() == 6) LayoutScales.hrZones = (0 until 6).map { z.getInt(it) }
            }
            c.optJSONArray("speedZones")?.let { z ->
                if (z.length() == 6) LayoutScales.speedZones = (0 until 6).map { z.getInt(it) }
            }
            autoStart = c.optBoolean("autoStart", false)
            stopMode = c.optString("stopMode", "hold")
            wasserSperrModus = c.optString("waterLock", "auto")
            manualAlarm = c.optBoolean("alarmEnabled", false)
            alarmDefault = c.optString("alarmDefault", "foil")
            alarm = WatchAlarm(
                c.optBoolean("alarmEnabled", false),
                c.optInt("speedHigh", 0), c.optInt("speedLow", 0),
                c.optString("alarmPatternHigh", "short2"),
                c.optString("alarmPatternLow", "long2"),
                c.optString("alarmRepeat", "once"),
                c.optInt("alarmRepeatS", 5),
                c.optInt("hrHigh", 0),
                c.optString("alarmPatternHr", "short1"),
                c.optInt("runDistM", 0),
                c.optString("runDistMode", "once"),
                c.optString("alarmPatternDist", "short1"),
                c.optInt("runTimeS", 0),
                c.optString("runTimeMode", "once"),
                c.optString("alarmPatternTime", "short2"))
            val sa = c.optJSONArray("sports")
            if (sa != null) {
                sports = (0 until sa.length()).map { i -> sa.getJSONObject(i).let { SportOpt(it.optString("id"), it.optString("name")) } }
                    .filter { it.id.isNotEmpty() }
                // Vorauswahl = Standard-Sportart (erste), solange der Nutzer nichts anderes gewaehlt hat.
                if (sessionSport == null || sports.none { it.id == sessionSport?.id }) sessionSport = sports.firstOrNull()
            }
            val fa = c.optJSONArray("foils")
            if (fa != null) {
                foils = (0 until fa.length()).map { i ->
                    val o = fa.getJSONObject(i)
                    FoilOpt(o.optInt("id"), o.optString("label"), o.optInt("min"), o.optInt("max"))
                }
            }
            // Default-Auswahl (bis der Nutzer wechselt) — entkoppelt wie Garmin: Alarm-An/Aus vom
            // Web-Master, Foil separat (Metadaten + Auto-Schwellen). alarm.high/low = feste Web-Werte.
            // ZWEI GETRENNTE DINGE, die hier bis 18.09.2026 verkoppelt waren — derselbe Fehler,
            // der auf Garmin am 10.09. behoben wurde (SessionRecorder.initAlarmSelection):
            //   1. WELCHE Foil man fährt — reine Metadaten der Session.
            //   2. WOHER die Alarm-Schwellen kommen (Foil-Geometrie oder feste Website-Werte).
            // Wer im Profil feste Schwellen wählt („alarmDefault = fixed"), bekam vorher
            // `sessionFoilId = null`, auf dem Start-Screen „Foil: —" und in den Einstellungen
            // „kein Foil" angehakt — obwohl er natürlich trotzdem auf seiner Foil steht. Beim
            // Upload setzte der Server dann den Profil-Standard ein (ingest.py: fehlt `foil_id`,
            // greift `settings.foil_id`), die Uhr zeigte also etwas anderes an, als hinterher in
            // der Session stand (Jan, 18.09.2026, Wear-Emulator).
            // Jetzt: die Foil wird IMMER vorgewählt — der Server sortiert den Profil-Standard
            // nach vorne (`_foil_alarm_list`) — und nur die Schwellen-QUELLE hängt an
            // `alarmDefault`. Master-Schalter für den Alarm selbst bleibt der Website-Alarm.
            if (foilLabel.isEmpty()) {
                alarm = alarm.copy(enabled = manualAlarm)
                if (foils.isNotEmpty()) {
                    sessionFoilId = foils[0].id; foilLabel = foils[0].label
                } else {
                    sessionFoilId = null; foilLabel = "—"
                }
                alarmSource = if (alarmDefault == "foil" && foils.isNotEmpty()) "foil" else "manual"
            }
            val ofa = c.optJSONArray("offFoilView")
            if (ofa != null && ofa.length() > 0) {
                offFoil = (0 until ofa.length()).map { ofa.getInt(it) }
            }
            val pva = c.optJSONArray("pauseView")
            if (pva != null && pva.length() > 0) {
                pauseView = (0 until pva.length()).map { pva.getInt(it) }
            }
            // Aufzeichnungsmodus (full/lite/gps) persistieren -> Recorder liest beim Start (offline-tauglich).
            // Ebenso der Wake-up-Sensor-Schalter: der Dienst liest ihn beim Registrieren der
            // Sensoren, auch ohne Handy in der Naehe (s. RecorderService.accelSensor). Ein
            // unbekannter Wert wird nicht gespeichert, dann bleibt der letzte gueltige stehen.
            val rm = c.optString("recordMode", "full")
            Recorder.recordMode = rm
            // Ab 1.2.40 (Messweg nach Doku) zwei eigene Notschalter: `accelBatch` (Wake-up-Sensor MIT
            // Hardware-Batching) und `gpsHs` (GPS aus Health Services). Standard an; der alte Schalter
            // `accelWakeup` gilt nicht mehr — er stand fuer die Wake-up-Variante OHNE Batching, die das
            // GPS abwuergen konnte (07.10.2026). Unbekannte Werte werden nicht gespeichert.
            val ab = c.optString("accelBatch", "")
            val gh = c.optString("gpsHs", "")
            ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE).edit().apply {
                putString("record_mode", rm)
                if (ab == "on" || ab == "off") putString("accel_batch", ab)
                if (gh == "on" || gh == "off") putString("gps_hs", gh)
                val da = c.optString("displayAn", "")
                if (da == "auto" || da == "on" || da == "off" || da == "wecken") putString("display_an", da)
                apply()
            }
        }
        fun skipSync() { configJob?.cancel(); syncing = false }

        // PROFIL NACH EINEM FERTIGEN UPLOAD NACHZIEHEN (Jan, 23.09.2026). Der Zaehler kommt aus
        // dem Recorder; jeder neue Wert ist genau eine vollstaendig hochgeladene Session. Beim
        // ersten Zusammenbau steht er auf 0 — dann passiert hier nichts, den Start deckt der
        // LaunchedEffect(Unit) darunter ab.
        val fertig = s.uploadsFertig
        LaunchedEffect(fertig) {
            if (fertig > 0 && Api.isOnline(ctx)) {
                try {
                    val c = Api.deviceConfig(appVersion(ctx), wantLayouts = layoutsPref != false)
                    applyConfig(c)
                    Api.cacheConfig(ctx, c)
                } catch (e: Exception) {
                    // Ein Fehlschlag aendert nichts: der zwischengespeicherte Stand gilt weiter.
                }
            }
        }

        LaunchedEffect(Unit) {
            Recorder.refreshPending(ctx)            // wie viele Sessions warten lokal?
            Recorder.drain(ctx)                     // gepairt + online -> jetzt hochladen
            // Sofort letzte bekannte Config anwenden (offline-tauglich), dann ggf. online aktualisieren.
            Api.cachedConfig(ctx)?.let { applyConfig(it) }
            if (Api.isOnline(ctx)) {
                syncing = true
                configJob = scope.launch {
                    try {
                        // Lauf-Marke JETZT auslesen: lag sie noch, ist die App in der letzten
                        // Aufnahme gestorben. Der Aufruf loescht sie, es wird also genau einmal
                        // gemeldet (s. LocalStore.holeUndLoescheLaufMarke).
                        //
                        // NUR wenn gerade NICHT aufgenommen wird: waehrend einer laufenden
                        // Aufnahme liegt die Marke voellig zu Recht da. Kehrt der Nutzer in die
                        // App zurueck, waehrend er faehrt, wuerde sie sonst als Absturz gemeldet
                        // UND geloescht — der echte Absturz danach bliebe unbemerkt. Die
                        // Kurzschluss-Auswertung sorgt dafuer, dass sie dann gar nicht erst
                        // angefasst wird.
                        val abgebrochen = !Recorder.state.value.recording &&
                            LocalStore.holeUndLoescheLaufMarke(ctx)
                        val c = Api.deviceConfig(appVersion(ctx), wantLayouts = layoutsPref != false,
                                                 laufAbgebrochen = abgebrochen)
                        applyConfig(c)
                        Api.cacheConfig(ctx, c)
                    } catch (e: ApiException) {
                        // 401 = Token serverseitig ungueltig. Auch HIER ein frisches vom Phone
                        // anfordern, nicht nur bei fehlgeschlagenem Upload: seit die Uhr fremde
                        // Pushes nicht mehr blind uebernimmt (WearPairingService), waere ein
                        // ungueltiges Token sonst erst beim naechsten Upload-Versuch geheilt
                        // worden — wer nie aufnimmt, haette dauerhaft eine stille Fehlanzeige.
                        if (e.status == 401) WearLink.requestToken(ctx)
                    } catch (_: Exception) {}
                    syncing = false
                }
            }
        }
        // Startseite: alle 90 s nachfragen, ob der Handy-Recorder laeuft — sonst saehe man einen erst
        // nach der Uhr-App gestarteten Recorder nicht (Jan). Waehrend der Aufnahme nicht.
        LaunchedEffect(s.recording) {
            if (s.recording) return@LaunchedEffect
            while (true) {
                kotlinx.coroutines.delay(90_000)
                if (Api.deviceToken.isNullOrBlank() || !Api.isOnline(ctx)) continue
                // Nicht neben einem laufenden Upload (wie Garmin 1.0.93): der hat Vorrang.
                if (Recorder.state.value.uploading) continue
                try { lesePhoneRec(Api.liveStatus().optJSONObject("phone_rec")) } catch (_: Exception) {}
            }
        }
        // Token serverseitig ungültig -> automatisch ein frisches vom Phone anfordern
        // (Companion-Pairing). „Neu verbinden" bleibt als Code-Fallback bestehen.
        LaunchedEffect(s.uploadError) {
            if (s.uploadError == "auth") WearLink.requestToken(ctx)
        }
        // Auto-Resume: solange lokal etwas wartet, alle 5 s erneut versuchen (drain prüft
        // online/busy selbst). So lädt es von allein weiter, sobald die Verbindung zurück ist.
        LaunchedEffect(s.pendingCount > 0) {
            while (s.pendingCount > 0) {
                kotlinx.coroutines.delay(5000)
                Recorder.drain(ctx)
            }
        }
        // Vibrationsalarm bei Speed-Grenzen. Effektive Schwellen: bei "foil" aus der gewählten
        // Foil, sonst die manuellen (alarm.high/low). alarm.enabled = An/Aus (unabhängig).
        val effAlarm = if (alarmSource == "foil" && sessionFoilId != null)
            (foils.firstOrNull { it.id == sessionFoilId }?.let { alarm.copy(high = it.max, low = it.min) } ?: alarm)
        else alarm
        AlarmEffect(s.speedKmh, s.hr, effAlarm)
        // Die Marken wertet der Recorder aus: nur dort ist bekannt, wo ein Lauf ANFAENGT und
        // wann ein Touchdown nur eine Fortsetzung ist (sonst kaeme die 100-m-Marke doppelt).
        LaunchedEffect(alarm.enabled, alarm.runDistM, alarm.runDistMode, alarm.patDist,
                       alarm.runTimeS, alarm.runTimeMode, alarm.patTime) {
            Recorder.setzeMarken(alarm.enabled, alarm.runDistM, alarm.runDistMode, alarm.patDist,
                                 alarm.runTimeS, alarm.runTimeMode, alarm.patTime)
        }
        // Gewählte Foil an den Recorder durchreichen (wird als foil_id ins Meta geschrieben).
        LaunchedEffect(sessionFoilId) { Recorder.sessionFoilId = sessionFoilId }
        // Gewaehlte Sportart ebenso (nur wenn es eine Auswahl gibt; sonst entscheidet der Server).
        LaunchedEffect(sessionSport, sports) { Recorder.sessionSportClass = if (sports.size > 1) sessionSport?.id else null }
        // Post-Stop-Screen einblenden, sobald die Aufnahme endet (Flanke recording true->false).
        // Verhindert, dass man direkt versehentlich wieder auf Start tippt (wie Garmin).
        LaunchedEffect(s.recording) {
            if (wasRecording && !s.recording) { showSaved = !verworfen; verworfen = false }
            wasRecording = s.recording
        }

        // Puls-Berechtigung (BODY_SENSORS): wurde der Erst-Dialog beim allerersten App-Start
        // weggewischt, blieb der Puls bisher STILL leer (Xiaomi-Feldbefund 03.08., Session mit
        // 9447 GPS-Punkten und 0 Puls-Werten). Jetzt: Zustand beobachten, vor dem Start erneut
        // fragen, und solange sie fehlt einen sichtbaren Hinweis zeigen.
        var hrMissing by remember {
            mutableStateOf(ContextCompat.checkSelfPermission(ctx, pulsRecht())
                != PackageManager.PERMISSION_GRANTED)
        }
        // Standort-Berechtigung (ACCESS_FINE_LOCATION): OHNE sie zeichnet die Uhr keine Strecke
        // auf — requestLocationUpdates wirft dann nur eine SecurityException. Feldbefund 05.08.:
        // vier Sessions ueber Stunden, 1000+ Accel-Chunks, 0 GPS-Punkte; der Nutzer hielt seine
        // Uhr fuer zu alt und kaufte eine neue. Deshalb hier HARTE Voraussetzung statt Hinweis:
        // ohne Standort wird nicht gestartet. Wichtig ist FINE: erlaubt der Nutzer auf Android 12+
        // nur „ungefaehr" (COARSE), liefert Fused grobe Netz-Fixes ohne Geschwindigkeit — fuer
        // Pumpfoil unbrauchbar. Die FINE-Pruefung faengt genau diesen Fall mit.
        var locMissing by remember {
            mutableStateOf(ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_FINE_LOCATION)
                != PackageManager.PERMISSION_GRANTED)
        }
        var startNachLocFrage by remember { mutableStateOf(false) }
        // Zweiter Fall: Berechtigung erteilt, aber Ortung systemweit aus -> es kommen nie Fixes.
        // Hier nur WARNEN (Start bleibt erlaubt): anders als die fehlende Berechtigung ist das
        // kein sicheres Scheitern, und wer trotzdem aufnehmen will, soll nicht ausgesperrt sein.
        var locOff by remember { mutableStateOf(!locationEnabled(ctx)) }
        // DRITTER Fall, und der schlimmste: die Uhr hat gar keinen eigenen GNSS-Empfaenger.
        // Es gibt solche Wear-OS-Modelle — sie holen die Position vom gekoppelten Handy. Fuer
        // uns ist das wertlos: dann steht in der Spur, wo das HANDY lag, nicht wo gefahren wurde
        // (Vorgabe Jan, 08.09.2026: „IMMER wenn statt der Uhr das GPS des Handys genommen wird,
        // ist das ein FAIL von uns"). Deshalb nimmt der Recorder in diesem Fall gar keine
        // Position auf — und das muss VOR der Aufnahme dastehen, nicht erst mittendrin. Wer eine
        // Stunde pumpt und danach erfaehrt, dass keine Strecke aufgezeichnet wurde, ist zu Recht
        // sauer.
        //
        // GEPRUEFT WIRD DER PROVIDER, NICHT DAS FEATURE. Erster Versuch war
        // `packageManager.hasSystemFeature(FEATURE_LOCATION_GPS)` — das ist die falsche Quelle:
        // die Deklaration kommt aus dem System-Image und kann fehlen, obwohl der `gps`-Provider
        // da ist. Belegt am 08.09.2026 an zwei Wear-Emulatoren: auf Jans meldete die App „diese
        // Uhr hat kein eigenes GPS", obwohl der Provider existiert; auf dem hier wird das Feature
        // sogar dann noch gemeldet, wenn man `hw.gps = no` in die AVD-Konfiguration schreibt.
        // Eine falsche Warnung waere schlimmer als der Fehler, den sie verhindern soll — sie
        // wuerde uns die Strecke auf Uhren wegnehmen, die eine haben.
        val keinGnss = remember {
            try {
                val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
                LocationManager.GPS_PROVIDER !in lm.allProviders
            } catch (_: Exception) { false }   // im Zweifel NICHT warnen
        }
        // Beim Zurueckkommen (z. B. aus den System-Einstellungen, wo die Berechtigung erteilt
        // wurde) neu pruefen — sonst bliebe der Hinweis bis zum App-Neustart stehen.
        val lifecycleOwner = LocalLifecycleOwner.current
        DisposableEffect(lifecycleOwner) {
            val obs = LifecycleEventObserver { _, event ->
                if (event == Lifecycle.Event.ON_RESUME) {
                    hrMissing = ContextCompat.checkSelfPermission(
                        ctx, pulsRecht()) != PackageManager.PERMISSION_GRANTED
                    locMissing = ContextCompat.checkSelfPermission(
                        ctx, Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED
                    locOff = !locationEnabled(ctx)
                }
            }
            lifecycleOwner.lifecycle.addObserver(obs)
            onDispose { lifecycleOwner.lifecycle.removeObserver(obs) }
        }
        // Puls ist ein ZUSATZ, kein Startkriterium. Deshalb wartet die Aufnahme NICHT mehr auf
        // diesen Dialog (Jans Befund 02.09.: auf dem Wear-Emulator stirbt der Prozess, waehrend
        // der Berechtigungsdialog oben ist — und mit ihm der nur im Speicher gemerkte
        // Startwunsch; ein Druck auf Start tat dann gar nichts). Jetzt laeuft die Aufnahme schon,
        // und wird der Puls nachtraeglich erlaubt, haengt der Dienst ihn an.
        // WELCHE Puls-Berechtigung: bis Android 14 `BODY_SENSORS`, ab 15 `health.READ_HEART_RATE`
        // (BODY_SENSORS ist dort abgekuendigt und zaehlt auch nicht mehr als Voraussetzung fuer
        // den Vordergrund-Dienst vom Typ `health`, s. RecorderService.starteVordergrund).
        val hrPermLauncher = rememberLauncherForActivityResult(
            ActivityResultContracts.RequestPermission()) { granted ->
            hrMissing = !granted
            if (granted) RecorderService.enableHeartRate(ctx.applicationContext)
        }
        // Standort: nur bei Erteilung starten. Beim endgueltigen „Nein" NICHT starten — ein
        // Mitschnitt ohne Position ist fuer die Auswertung wertlos; der Hinweis bleibt stehen.
        val locPermLauncher = rememberLauncherForActivityResult(
            ActivityResultContracts.RequestPermission()) { granted ->
            locMissing = !granted
            if (startNachLocFrage) {
                startNachLocFrage = false
                if (granted) {
                    // Standort da -> SOFORT aufnehmen. Fehlt der Puls, fragen wir danach: die
                    // Aufnahme laeuft dann schon, der Dialog kann sie nicht mehr verhindern.
                    RecorderService.start(ctx.applicationContext)
                    if (hrMissing) hrPermLauncher.launch(pulsRecht())
                }
            }
        }
        // Nach zweimaligem Ablehnen zeigt Android keinen Dialog mehr (der Launcher kommt sofort
        // mit „denied" zurueck) -> dann in die System-Einstellungen der App fuehren.
        fun askLocation(startDanach: Boolean) {
            startNachLocFrage = startDanach
            val p = ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
            if (shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_FINE_LOCATION) ||
                !p.getBoolean("locAsked", false)) {
                p.edit().putBoolean("locAsked", true).apply()
                locPermLauncher.launch(Manifest.permission.ACCESS_FINE_LOCATION)
            } else {
                startNachLocFrage = false
                try {
                    startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.fromParts("package", packageName, null)))
                } catch (_: Exception) {
                    locPermLauncher.launch(Manifest.permission.ACCESS_FINE_LOCATION)
                }
            }
        }
        // Wisch nach rechts = BACK: waehrend der Aufnahme verschlucken. Auf nassem Schirm passiert
        // das schnell, und der Nutzer stand dann vor dem Watchface, waehrend die Aufnahme im
        // Foreground-Service weiterlief. Der Handy-Recorder macht das schon (RecordScreen.kt:108),
        // Garmin auch (RecordDelegate.onBack) — auf Wear fehlte es. Beenden geht ueber die
        // Stop-Seite des Pagers, nicht ueber die Zurueck-Geste.
        BackHandler(enabled = s.recording) { /* bewusst ignoriert */ }
        // Always-on: ohne Ambient-Unterstuetzung zeigt Wear OS mitten im Lauf das Watchface statt
        // unserer Zahlen. Garmin braucht das nicht (MIP/Systemverhalten), die Apple Watch bleibt in
        // der HKWorkoutSession vorn — Wear war die einzige Plattform, die herausfiel.
        //
        // Der Ambient-Beobachter haengt seit 04.09. an `MainActivity.onCreate` — dort verlangt
        // ihn die AndroidX-Doku, und nur dort wirkt er (Begruendung samt Nutzer-Meldung steht an
        // `MainActivity.ambient`). Hier bleibt nur die Anzeige-Entscheidung.
        if (s.recording && AmbientState.aktiv.value) {
            AmbientRecordingScreen(s)
        } else if (s.recording) {
            // Pager: Aktion(0) | Stop(1) | Datenseiten 2..lastData | Stop | Aktion.
            // AKTIONSSEITEN ganz außen: oben Pausieren/Fortsetzen, darunter Verwerfen (Jan,
            // 25.09.2026: „mach pause lieber mit auf den screen wo auch verwerfen ist, halten
            // wieder die eigene seite wie vorher" — dieselbe Aufteilung wie auf Zepp seit 24.09.).
            //
            // WELCHE Datenseiten, haengt am Zustand — genau wie Garmin (`RecordView._state/_ring`):
            //   im Lauf          -> die On-Foil-Seiten
            //   zwischen Laeufen -> die Off-Foil-Seiten, bei „alle Seiten" dahinter On-Foil + Pause
            //   pausiert         -> die Pausen-Seiten, bei „alle Seiten" dahinter On-Foil + Off-Foil
            // Bis 25.09. blieb in der Pause alles wie beim Fahren (Jan am Emulator). Bis 26.09.
            // gab es statt des Off-Foil-Satzes eine „Übersicht" hinter den Datenseiten, die nur die
            // ERSTE Off-Foil-Seite zeigte und nach 8 s auf die Pausen-Ansicht umsprang — die
            // weiteren Off-Foil-Seiten aus dem Profil kamen nie auf den Schirm.
            val onRefs = if (onFoilPages.isNotEmpty()) onFoilPages else pagesFromViews(views)
            val onSet: List<Pair<WatchPageRef?, List<Int>>> =
                onRefs.mapIndexed { i, r -> r to (views.getOrNull(i) ?: listOf(1)) }
                    .ifEmpty { listOf(null to listOf(1)) }
            val offSet: List<Pair<WatchPageRef?, List<Int>>> =
                offFoilPages.ifEmpty { listOf(WatchPageRef.Classic(offFoil)) }.map { it to offFoil }
            val pauseSet: List<Pair<WatchPageRef?, List<Int>>> =
                (pausePages ?: listOf(WatchPageRef.Classic(pauseView))).map { it to pauseView }
            // Jede Datenseite traegt ihre Rueckfall-Felder mit: ist der Layout-Schalter aus, zeigt
            // eine Layout-Seite stattdessen diese klassischen Felder.
            // Garmin `_ring`: der Satz des Zustands, bei „alle Seiten" die anderen in fester Folge.
            fun ringFuer(paused: Boolean, foiling: Boolean) = when {
                paused -> pauseSet + (if (browseAll) onSet + offSet else emptyList())
                foiling -> onSet
                else -> offSet + (if (browseAll) onSet + pauseSet else emptyList())
            }
            val ring = ringFuer(s.paused, s.isFoiling)
            val dataCount = ring.size
            val firstData = 2
            val lastData = dataCount + 1
            val stopBack = dataCount + 2
            val pageCount = stopBack + 2
            val pager = rememberPagerState(initialPage = firstData, pageCount = { pageCount })
            var prevFoil by remember { mutableStateOf(s.isFoiling) }
            // Die Seiten sind DURCHNUMMERIERT: wechselt der Satz die Laenge, zeigt dieselbe Nummer
            // auf eine andere Seite. Wer gerade hinten auf Stop/Aktion steht (Stop halten, waehrend
            // der Lauf ausklingt), soll dort bleiben. Dafuer braucht es die Lage VOR dem Wechsel:
            // `vorigeStop` wird erst nach jeder Komposition nachgezogen, `seiteJetzt` ist in dieser
            // Komposition noch die alte Seite (der Pager misst erst danach neu).
            val vorigeStop = remember { intArrayOf(-1) }
            val altStop = if (vorigeStop[0] < 0) stopBack else vorigeStop[0]
            val seiteJetzt = pager.currentPage
            SideEffect { vorigeStop[0] = stopBack }
            // Die grosse GPS-Warnung laesst sich wegtippen; sie kommt wieder, sobald die Ortung
            // erneut einfriert.
            var staleWeggetippt by remember { mutableStateOf(false) }
            LaunchedEffect(s.gpsStale) {
                if (!s.gpsStale) { staleWeggetippt = false; return@LaunchedEffect }
                // Auf dem Wasser sieht man den Bildschirm nicht — also fuehlbar. Einmal deutlich,
                // danach alle zwei Minuten kurz, solange die Ortung eingefroren bleibt.
                vibratePattern(ctx, "long2")
                while (true) {
                    kotlinx.coroutines.delay(120_000)
                    if (!Recorder.state.value.gpsStale) break
                    vibratePattern(ctx, "short2")
                }
            }
            // Zustandswechsel Pause <-> Aufnahme: vorne anfangen und kurz vibrieren, wie Garmin
            // (`RecordView.onUpdate`: screenIdx = 0 + _vibeSwitch). Sonst stuende man nach dem
            // Pausieren weiter auf der Aktionsseite und saehe von den Pausen-Seiten nichts.
            var prevPaused by remember { mutableStateOf(s.paused) }
            LaunchedEffect(s.paused) {
                if (s.paused == prevPaused) return@LaunchedEffect
                prevPaused = s.paused
                pager.scrollToPage(firstData)
                vibrate(ctx, 200)
            }
            // Pause wieder 10 min alt (PauseMahnung, vibriert selbst): auf die Aktionsseite mit „Fortsetzen".
            LaunchedEffect(s.pauseMahnung) {
                if (s.pauseMahnung > 0 && s.paused) pager.scrollToPage(0)
            }
            // Lauf beginnt / endet: anderer Satz -> vorne anfangen und vibrieren, wie Garmin. Aber
            // NUR, wer gerade Daten ansieht: auf Garmin ist das Aktionsmenue eine eigene Ansicht,
            // die ein Lauf-Wechsel nicht anfasst. In der Pause haengt der Satz nicht am Lauf.
            LaunchedEffect(s.isFoiling) {
                if (s.isFoiling == prevFoil) return@LaunchedEffect
                prevFoil = s.isFoiling
                if (s.paused) return@LaunchedEffect
                when {
                    seiteJetzt >= altStop -> pager.scrollToPage(stopBack + (seiteJetzt - altStop))
                    seiteJetzt >= firstData -> { pager.scrollToPage(firstData); vibrate(ctx, 200) }
                    else -> pager.scrollToPage(seiteJetzt)
                }
            }
            // Beim Start automatisch sperren — NUR bei "on". "auto" bietet den Knopf bloss an;
            // wer die Sperre nie wollte, findet nichts vor, was seine Uhr ungefragt stilllegt.
            LaunchedEffect(s.recording) {
                if (s.recording && wasserSperrModus == "on") touchGesperrt = true
            }
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.BottomCenter) {
                HorizontalPager(state = pager, modifier = Modifier.fillMaxSize()) { page ->
                    // Eigene Layouts nur, wenn der Schalter an ist (null = Server-Vorgabe).
                    val useLayouts = layoutsPref ?: layoutsServerDefault
                    val pageLayout = if (!useLayouts) null else when {
                        page in firstData..lastData ->
                            (ring.getOrNull(page - firstData)?.first as? WatchPageRef.Layout)?.def
                        else -> null
                    }
                    Column(
                        // Layout-Seiten zeichnen RANDLOS über das ganze Display — genau wie Garmin
                        // (dc.getWidth/getHeight). Die 8.dp gelten nur für die klassischen Feldseiten,
                        // wo Text sonst am Rand klebt. Mit Rand war die Zeichenfläche 420 statt 454 px
                        // breit (am Emulator nachgemessen): alles 7 % zu klein UND nach innen versetzt,
                        // obwohl die Promille-Koordinaten sich auf das ganze Display beziehen.
                        // Aktionsseite (Pause + Verwerfen nebeneinander) ebenfalls ohne Rand: die beiden Ringe brauchen die volle Breite
                        // der runden Uhr auf halber Hoehe (bei 192 dp und Schrift 1,15 rund 183 dp).
                        Modifier.fillMaxSize().then(if (pageLayout != null || (page !in firstData..lastData && page != 1 && page != stopBack)) Modifier else Modifier.padding(8.dp)),
                        verticalArrangement = Arrangement.Center,
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        when {
                            page in firstData..lastData -> {
                                val (ref, rueckfall) = ring.getOrNull(page - firstData) ?: (null to listOf(1))
                                val def = pageLayout
                                if (def != null) {
                                    LayoutPageView(
                                        page = def, pageIndex = page - firstData, pageCount = dataCount,
                                        recording = true, pausedText = I18n.t("rec.paused"),
                                        // Der Pflicht-Hinweis (Typ 7) erscheint nur, wenn WIRKLICH
                                        // pausiert ist — blaettert man bei „alle Seiten" durch die
                                        // Pausen-Layouts, waehrend aufgezeichnet wird, bleibt er weg.
                                        // Bis 25.09. stand hier hart `false` aus der Zeit vor der Pause.
                                        paused = s.paused,
                                        fieldValue = { fid -> fieldValue(fid, s).first },
                                        fieldLabel = { fid -> fieldValue(fid, s).second },
                                        fieldColor = { fid -> fieldColor(fid, s).takeIf { c -> c != Color.Unspecified } },
                                        fieldNumber = { fid -> fieldNumber(fid, s) },
                                        modifier = Modifier.fillMaxSize(),
                                    )
                                } else {
                                    val classic = (ref as? WatchPageRef.Classic)?.fields ?: rueckfall
                                    val fields = classic.filter { it != 0 }.ifEmpty { listOf(1) }
                                    fields.forEach { fid -> FieldView(fid, s, colorBy, fields.size) }
                                }
                            }
                            page == 1 || page == stopBack -> {  // Stop-Seiten: 2 s halten -> stoppen (speichert + lädt hoch)
                                HoldButton(
                                    if (stopMode == "press") I18n.t("rec.stop") else I18n.t("rec.stopHold"),
                                    // klein: der grosse Ring lag oben unter dem GPS-/Pause-Balken (runder Emulator, 08.12.2026)
                                    Color(0xFFB91C1C), Color(0xFFF87171), press = stopMode == "press", klein = true,
                                ) {
                                    RecorderService.stop(applicationContext)
                                }
                                if (s.status.isNotEmpty()) {
                                    Spacer(Modifier.height(6.dp))
                                    Text(s.status, style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8))
                                }
                            }
                            else -> {  // Aktionsseiten (ganz außen): oben Pause, darunter Verwerfen
                                // PAUSE — 2 s halten wie Stopp und Verwerfen (Jan, 30.09.2026, nach
                                // einer Nutzermeldung von der Apple Watch: Aermel und Wasser blaettern
                                // die Seiten weiter, ein einfacher Druck pausierte mitten im Lauf).
                                // Bis dahin genuegte ein Druck, weil Pausieren umkehrbar ist — aber
                                // eine unbemerkte Pause kostet die Laeufe danach. Die Profil-
                                // Einstellung „ein Druck statt halten" gilt auch hier. In der Pause
                                // laedt die Uhr schon hoch, was sie hat (s. Recorder.teilUpload).
                                // Pause und Verwerfen NEBENEINANDER (Play-Ablehnung 08.12.2026, „Watch shapes"): uebereinander ragte der
                                // untere Knopf auf der runden Uhr ueber den Rand; auf halber Hoehe ist die Uhr am breitesten.
                                Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
                                HoldButton(
                                    if (s.paused) I18n.t("rec.resume") else I18n.t("rec.pause"),
                                    Color(0xFF0E7490), Color(0xFF22D3EE), press = stopMode == "press", klein = true,
                                ) {
                                    if (s.paused) RecorderService.resume(applicationContext)
                                    else RecorderService.pause(applicationContext)
                                }

                                // Verwerfen: 2 s halten -> Aufnahme löschen (kein Upload).
                                // Verwerfen im press-Modus mit ZWEITEM Druck bestaetigen: das Halten
                                // war hier der einzige Schutz davor, eine Aufnahme mit einem
                                // Fehlgriff zu loeschen. Ein Druck + „Sicher?" kostet eine Geste
                                // und rettet die Daten.
                                HoldButton(
                                    // `rec.discardHold` ist auf Wear schon der blanke Wortlaut
                                    // („Verwerfen"), taugt also fuer beide Wege. Die Rueckfrage
                                    // haengt nur ein Fragezeichen an — das braucht keinen neuen
                                    // Schluessel und liest sich in jeder Sprache richtig.
                                    I18n.t("rec.discardHold"),
                                    Color(0xFF92400E), Color(0xFFFBBF24), press = stopMode == "press", klein = true,
                                    bestaetigen = stopMode == "press",
                                    bestaetigenLabel = I18n.t("rec.discardHold") + "?",
                                ) {
                                    verworfen = true
                                    RecorderService.discard(applicationContext)
                                }
                                }
                            }
                        }
                    }
                }
                // Zeigt die aktuelle Seite ein eigenes Layout? (fuer die Punkte-Unterdrueckung unten)
                val currentIsLayoutPage = (layoutsPref ?: layoutsServerDefault) && when {
                    pager.currentPage in firstData until (firstData + dataCount) ->
                        ring.getOrNull(pager.currentPage - firstData)?.first is WatchPageRef.Layout
                    else -> false
                }
                // „PAUSIERT" auf JEDER Seite, solange pausiert ist — wie Garmin
                // (`_drawPausedChrome`): eine eigene Layout-Seite mit dem Pflicht-Hinweis (Typ 7)
                // zeichnet ihn selbst, sonst blendet die Uhr ihn ein. Ohne das sitzt man in einer
                // pausierten Aufnahme und haelt die Zahlen fuer live (Jan, 25.09.2026: „keinen
                // hinweis auf eine pause in den anderen screens").
                val layoutZeigtPause = currentIsLayoutPage &&
                    ((ring.getOrNull(pager.currentPage - firstData)?.first as? WatchPageRef.Layout)
                        ?.def?.elements?.any { it.typ == 7 } == true)
                val pausiertZeigen = s.paused && !layoutZeigtPause
                // Seiten-Punkte unten — NICHT auf einer eigenen Layout-Seite. Dort bringt das Layout
                // seinen eigenen Punkte-Indikator mit (Element typ 6), und Garmin macht es genauso:
                // _drawLayoutPage kehrt vor _drawPageDots zurueck (RecordView.mc:98-115). Ohne das
                // standen zwei Punktreihen mit verschiedener Anzahl uebereinander (am Emulator
                // gesehen: 3 Punkte aus dem Layout, 8 aus dem Ring).
                // Hoechstens 5 Punkte (Fenster um die aktuelle Seite) und 8 dp Abstand zum Rand: Google Play
                // lehnte 1.2.52 (Code 1063, 08.12.2026, „Watch shapes") ab — bei 10+ Seiten war die gerade
                // Punktreihe breiter als die Sehne der runden Uhr an dieser Hoehe und links/rechts abgeschnitten.
                if (!currentIsLayoutPage) {
                    val sicht = minOf(5, pageCount)
                    val erster = (pager.currentPage - sicht / 2).coerceIn(0, pageCount - sicht)
                    Row(Modifier.padding(bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        for (i in erster until erster + sicht) {
                            Box(Modifier.size(5.dp).background(
                                if (i == pager.currentPage) Color(0xFF22D3EE) else Color(0xFF475569),
                                CircleShape))
                        }
                    }
                }
                // Eingefrorene Ortung: die Uhr bekommt nur noch alte Fixes vorgesetzt (s.
                // Recorder.gpsStale). Das MUSS auffallen — sonst pumpt jemand eine Stunde und
                // hat hinterher nur seinen Puls (Meldung eines Nutzers am 03.09., zwei weitere
                // Konten mit demselben Muster). Deshalb ein Balken quer ueber die Seite statt
                // eines Symbols: er liegt ueber jeder Datenseite und jedem eigenen Layout.
                // Uhr OHNE eigenen GNSS-Empfaenger: dann gibt es gar keine Position, und das
                // muss man VOR der Fahrt wissen. Wir nehmen bewusst nicht die des Handys — sonst
                // stuende in der Spur, wo das Handy lag (Vorgabe Jan, 08.09.2026). Derselbe
                // Balken wie bei der eingefrorenen Ortung, nur mit eigenem Text.
                if (s.gpsStale) {
                    // GROSS und nicht zu uebersehen (Jan, 03.09.): ein „--" im Tempo-Feld liest
                    // sich wie „ich stehe ja noch am Steg". Deshalb eine ganze Seite, die den
                    // Rest ueberdeckt — die Zahlen darunter sind ohnehin wertlos, solange die
                    // Uhr nur eine gespeicherte Position wiederholt. Antippen legt sie weg;
                    // danach bleibt der schmale Balken, damit man es nicht vergisst.
                    if (!staleWeggetippt) {
                        Column(
                            Modifier.fillMaxSize().background(Color(0xFFB91C1C))
                                .clickable { staleWeggetippt = true }
                                .padding(horizontal = 14.dp),
                            verticalArrangement = Arrangement.Center,
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            Text("GPS", color = Color.White, fontSize = 26.sp,
                                fontWeight = FontWeight.Black)
                            Spacer(Modifier.height(6.dp))
                            Text(I18n.t("rec.gpsStale"), color = Color.White, fontSize = 15.sp,
                                fontWeight = FontWeight.Bold, textAlign = TextAlign.Center,
                                lineHeight = 18.sp)
                            Spacer(Modifier.height(8.dp))
                            Text(I18n.t("rec.gpsStaleTap"), color = Color(0xFFFECACA),
                                fontSize = 12.sp, textAlign = TextAlign.Center)
                        }
                    }
                }
                // Alles Kleine oben sitzt in EINEM mittigen Band, nicht in den Ecken.
                //
                // Warum: auf einer runden Uhr schneidet die Fassung die Ecken komplett weg.
                // Bei 227 dp Durchmesser sind 2 dp unter dem Scheitel nur 42 dp Breite
                // sichtbar, 8 dp darunter 84 dp — in den Ecken selbst nichts. „Puls passiv"
                // stand auf Alignment.TopEnd und lag damit fast vollstaendig hinter dem Rand;
                // Google hat Version 1037 genau deswegen abgelehnt (Wear font size: „ensure
                // that text and controls are not cut off by screen edges").
                //
                // Mittig ist es sichtbar, und weil die Breite auf die Sehne begrenzt ist, bleibt
                // es das auch bei grosser System-Schrift: der Text bricht dann um, statt ueber den
                // Rand zu laufen.
                //
                // Im Band steht nur noch, was NICHT anklickbar ist — Puls-Hinweis und
                // Upload-Ring. Ein Knopf hier oben wuerde bei grosser Schrift den ersten Wert
                // ueberdecken (nachgemessen, s. unten), und genau daran ist der Wasser-Knopf
                // ausgeschieden.
                val bandOben = 8.dp
                // Warnbalken und Band liegen in DERSELBEN Spalte, damit sie sich nicht
                // ueberlagern: der Balken nimmt die volle Breite, das Band darunter nur die
                // Sehne. Vorher waren es zwei getrennte TopCenter-Overlays, und amberner Text
                // auf amberner Flaeche war nicht zu lesen.
                Column(
                    Modifier.align(Alignment.TopCenter).fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                  // Uhr OHNE eigenen GNSS-Empfaenger: dann gibt es gar keine Position, und das
                  // muss man VOR der Fahrt wissen. Wir nehmen bewusst nicht die des Handys —
                  // sonst stuende in der Spur, wo das Handy lag (Vorgabe Jan, 08.09.2026).
                  // Derselbe Balken wie bei der eingefrorenen Ortung, nur mit eigenem Text.
                  if (s.gpsOhneHardware) {
                    // Farbflaeche ueber die ganze Breite (die Fassung darf sie beschneiden,
                    // das ist nur Farbe), der TEXT aber nur so breit wie die Sehne an dieser
                    // Hoehe — sonst steht er hinter dem Rand. Siehe sichereBreite().
                    Box(
                        Modifier.fillMaxWidth()
                            .background(Color(0xFFB91C1C)).padding(top = 14.dp, bottom = 5.dp),
                        contentAlignment = Alignment.TopCenter,
                    ) {
                        Text(
                            I18n.t("rec.gpsNoHardware"),
                            color = Color.White,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            textAlign = TextAlign.Center,
                            lineHeight = 14.sp,
                            modifier = Modifier.width(sichereBreite(14.dp)),
                        )
                    }
                  }
                  // GPS weg/schlecht (s. gpsWeg): schmaler Balken, solange es fehlt — auch vor dem ersten Fix.
                  if (gpsWegJetzt && !s.gpsStale) {
                    Box(
                        Modifier.fillMaxWidth()
                            .background(Color(0xFFFBBF24)).padding(top = 14.dp, bottom = 5.dp),
                        contentAlignment = Alignment.TopCenter,
                    ) {
                        Text(
                            I18n.t("gps.searching"),
                            color = Color(0xFF0F172A),
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            textAlign = TextAlign.Center,
                            lineHeight = 14.sp,
                            modifier = Modifier.width(sichereBreite(14.dp)),
                        )
                    }
                  }
                  // Eingefrorene Ortung, nachdem die ganzseitige Meldung weggetippt wurde:
                  // der schmale Balken bleibt, damit man es nicht vergisst.
                  if (s.gpsStale && staleWeggetippt) {
                    Box(
                        Modifier.fillMaxWidth()
                            .background(Color(0xFFFBBF24)).padding(top = 14.dp, bottom = 5.dp),
                        contentAlignment = Alignment.TopCenter,
                    ) {
                        Text(
                            I18n.t("rec.gpsStale"),
                            color = Color(0xFF0F172A),
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            textAlign = TextAlign.Center,
                            lineHeight = 14.sp,
                            modifier = Modifier.width(sichereBreite(14.dp)),
                        )
                    }
                  }
                  Column(
                    Modifier.padding(top = bandOben).width(sichereBreite(bandOben)),
                    horizontalAlignment = Alignment.CenterHorizontally,
                  ) {
                    // KEIN Wassersperre-Knopf mehr auf der Aufnahme-Seite (Entscheidung Jan,
                    // 10.09.2026). Er kam am 04.09. dazu (`fb3d8e9c`, Punkt 4 aus der Rueckmeldung
                    // eines Nutzers) und sae\u00DFe hier im Band \u2014 im Emulator dieser VM nachgemessen
                    // (192 dp, Standard-Ansicht ohne eigene Layouts): bei Schriftfaktor 1,24
                    // endete der Chip bei 26,5 dp, die erste Ziffernzeile begann bei 19,5 dp, also
                    // 7 dp Ueberlappung auf dem ersten Wert. Bei Faktor 1,0 waren es +1,0 dp, es
                    // ging also nur knapp gut. Nachschieben half nicht: bei 1,24 reicht der Inhalt
                    // bis 168 dp und die Seiten-Punkte sitzen bei 176 dp.
                    //
                    // Herausnehmen kostet NICHTS: der Knopf hat nie einen Nutzer erreicht. Er
                    // entstand am 04.09., das ausgelieferte 1.2.25-Bundle wurde am 02.09. gebaut \u2014
                    // er fuhr also nur in 1.2.26 (nie erschienen), 1.2.27 (abgelehnt) und 1.2.28.
                    // In `device_tokens` gibt es draussen nichts ueber 1.2.25. Und bis zum Fix vom
                    // 10.09. war er ohnehin nicht tippbar: er sass auf `Alignment.TopStart` mit
                    // 6/2 dp, also hinter der Fassung.
                    //
                    // `MainActivity.wassersperre()` BLEIBT \u2014 der Wet-Mode-Broadcast ist der
                    // funktionierende Weg und soll spaeter an einer Stelle zurueckkommen, die auf
                    // einer runden Uhr traegt und bei grosser Schrift nichts ueberdeckt
                    // (eigene Pager-Seite oder Langdruck). Steht in docs/TODO.md.
                    // Upload-Indikator, wenn gerade Chunks hochgeladen werden.
                    if (s.uploading) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(12.dp), strokeWidth = 2.dp)
                    }
                    // Der Puls-Hinweis stand hier und lag bei grosser System-Schrift auf dem
                    // ersten Messwert. Er steht jetzt ANSTELLE von „bpm" am Puls-Feld selbst,
                    // s. fieldValue(2). Im Band bleibt damit nur der Upload-Ring — er ist klein,
                    // rund und ueberdeckt nichts.
                  }
                }
                // WASSERSPERRE — der Knopf ist zurueck, aber GEKRUEMMT am Rand.
                //
                // Warum dort: er sass bis zum 10.09. im oberen Band und ragte bei Schriftfaktor
                // 1,24 sieben dp in die erste Ziffernzeile; nachschieben ging nicht, weil der
                // Inhalt bis 168 dp reicht und die Seiten-Punkte bei 176 dp sitzen. Deshalb kam
                // er raus — und das gemeldete Problem blieb ungeloest. Ein `CurvedLayout` liegt
                // gar nicht im rechteckigen Inhaltsfluss, die Kollision kann also nicht
                // entstehen. Die Idee stammt von einem Beitragenden (PR #5); uebernommen haben wir sie,
                // nicht seinen Code.
                //
                // Kein Emoji als Beschriftung (Projektregel) — ein gezeichneter Tropfen.
                // Der Tropfen bleibt WAEHREND der Sperre stehen — gedimmt und ohne Funktion,
                // nur als Zustandsanzeige. Vorher verschwand er beim Sperren, und damit die
                // einzige sichtbare Spur des Zustands: wer die Uhr ansah, sah nichts und erfuhr
                // es erst beim Beruehren (Jan, 18.09.2026: „soll der nicht anzeigen wenn die
                // wassersperre an ist? ich glaube das ist gerade genau umgekehrt"). Die Apple
                // Watch macht mit ihrem Tropfen beides: im Control Center schaltet er ein, und
                // waehrend der Sperre bleibt er oben als Anzeige stehen. Genau das hier.
                //
                // Gesperrt steht dort ein SCHLOSS, entsperrt der Tropfen. Warum nicht einfach
                // derselbe Tropfen blasser: „Symbol vorhanden = an" ist Apples Loesung, bei uns
                // aber nicht nutzbar, weil der Tropfen ZUGLEICH der Einschaltknopf ist —
                // Anwesenheit kann also nicht den Zustand bedeuten. Etablierte Zwei-Zustands-
                // Symbole gibt es nicht; Garmin nimmt fuer genau diesen Zustand ein
                // Vorhaengeschloss, und das ist unmissverstaendlich (Jan, 18.09.2026: „gibt es
                // ggf. etablierte unterschiedliche icons fuer wassersperre aktiviert / nicht
                // aktiviert?").
                //
                // Antippen macht der Tropfen nur im ENTSPERRTEN Zustand. Gesperrt liegt das
                // Schild darueber und faengt den Tipp ohnehin ab (und zeigt die Freigabe-Geste);
                // das Schloss ist reine Anzeige und deshalb ohne `clickable`.
                // „Pausiert" sitzt GEKRUEMMT oben am Rand, in derselben Zeile wie der Tropfen —
                // aus demselben Grund wie der Tropfen dort sitzt: ein gerader Text im oberen Band
                // laege bei grosser Schrift auf dem ersten Wert (nachgemessen am 10.09., s. oben).
                if (wasserSperrModus != "off" || pausiertZeigen) {
                    CurvedLayout(anchor = 270f, modifier = Modifier.fillMaxSize()) {
                      if (pausiertZeigen) {
                        curvedText(I18n.t("rec.paused"), color = Color(0xFF22D3EE),
                            fontSize = 13.sp, fontWeight = FontWeight.Bold)
                      }
                      if (wasserSperrModus != "off") {
                        curvedComposable {
                            Box(
                                Modifier
                                    .clip(CircleShape)
                                    .background(Color(if (touchGesperrt) 0x1AFFFFFF else 0x33FFFFFF))
                                    .then(
                                        if (touchGesperrt) Modifier
                                        else Modifier.clickable {
                                            touchGesperrt = true
                                            // Zusaetzlich Apples Gegenstueck auf Wear versuchen:
                                            // greift der System-Broadcast, sperrt er das GANZE
                                            // System und ist damit besser als unser Schild.
                                            // Greift er nicht (die Berechtigung wird Dritt-Apps
                                            // offenbar nicht erteilt, s. `wassersperre()`),
                                            // bleibt unser Schild.
                                            wassersperre()
                                        }
                                    )
                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                                contentAlignment = Alignment.Center,
                            ) {
                                if (touchGesperrt) {
                                    // Offenes Schloss = „du darfst loslassen". Geschlossen =
                                    // gesperrt, weiter halten.
                                    Schloss(Modifier.size(14.dp).alpha(0.85f), offen = freigabeReif.value)
                                } else WasserTropfen(Modifier.size(14.dp))
                            }
                        }
                      }
                    }
                }
                // Das Schild: schluckt jede Beruehrung, bis 2 s gehalten wird. Dieselbe Geste und
                // dieselben Texte wie auf der Zepp-Uhr, damit beide gleich zu bedienen sind.
                if (touchGesperrt) {
                    Box(
                        Modifier
                            .fillMaxSize()
                            .pointerInput(Unit) {
                                awaitEachGesture {
                                    awaitFirstDown(requireUnconsumed = false)
                                    // Ab hier laeuft der Timer oben (LaunchedEffect) und schaltet
                                    // nach SPERRE_HALTEN_MS das Symbol auf „offen" um. Vorher wurde
                                    // die Haltedauer aus den Pointer-Events gerechnet — die kommen
                                    // bei einem STILL liegenden Finger aber gar nicht, das Umschalten
                                    // waere also ausgerechnet im Normalfall ausgeblieben.
                                    haltenSeit = System.currentTimeMillis()
                                    while (true) {
                                        val e = awaitPointerEvent()
                                        if (e.changes.none { it.pressed }) break
                                    }
                                    val reif = freigabeReif.value
                                    haltenSeit = 0L
                                    if (reif) { touchGesperrt = false; sperrHinweis = false }
                                    else sperrHinweis = true
                                }
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        // Kurzer Tipper zeigt, was los ist UND wie man rauskommt — ein Schloss
                        // allein beantwortet die zweite Frage nicht.
                        if (sperrHinweis) {
                            LaunchedEffect(Unit) {
                                kotlinx.coroutines.delay(1500)
                                sperrHinweis = false
                            }
                            Column(
                                Modifier.background(Color(0xE6000000), CircleShape)
                                    .padding(horizontal = 14.dp, vertical = 10.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                Text(I18n.t("rec.touchLock"), color = Color.White,
                                     fontSize = 13.sp, fontWeight = FontWeight.Bold)
                                Text(I18n.t("rec.holdFree"), color = Color(0xFFCBD5E1),
                                     fontSize = 11.sp, textAlign = TextAlign.Center)
                            }
                        }
                    }
                }
            }
        } else if (showSaved) {
            SavedScreen(s) { showSaved = false }
        } else if (showFoilPicker) {
            // Wear-Konvention: Wischen von links nach rechts schließt den Screen (statt bis
            // ganz unten zum „Zurück"-Chip zu scrollen). SwipeToDismissBox liefert die Geste.
            val dismiss = rememberSwipeToDismissBoxState()
            LaunchedEffect(dismiss.currentValue) {
                if (dismiss.currentValue == SwipeToDismissValue.Dismissed) {
                    showFoilPicker = false
                    dismiss.snapTo(SwipeToDismissValue.Default)
                }
            }
            SwipeToDismissBox(state = dismiss) { isBackground ->
                if (isBackground) {
                    Box(Modifier.fillMaxSize().background(Color.Black))
                } else {
                    FoilPicker(
                        foils = foils,
                        alarmOn = alarm.enabled,
                        source = alarmSource,
                        autoStart = autoStart,
                        manualLow = alarm.low,
                        manualHigh = alarm.high,
                        selectedFoilId = sessionFoilId,
                        sports = sports,
                        selectedSport = sessionSport?.id,
                        onPickSport = { sp -> sessionSport = sp },
                        onToggleAlarm = { alarm = alarm.copy(enabled = !alarm.enabled) },
                        onToggleSource = { alarmSource = if (alarmSource == "foil") "manual" else "foil" },
                        onToggleAutoStart = { autoStart = !autoStart },
                        layoutsPref = layoutsPref,
                        layoutsEffective = layoutsPref ?: layoutsServerDefault,
                        layoutsPageCount = onFoilPages.count { it is WatchPageRef.Layout },
                        onCycleLayouts = {
                            // Automatisch -> An -> Aus -> Automatisch (wie Garmin)
                            val next = when (layoutsPref) { null -> true; true -> false; false -> null }
                            layoutsPref = next
                            LocalStore.setLayoutsPref(ctx, next)
                        },
                        onManualLow = { v -> alarm = alarm.copy(low = v) },
                        onManualHigh = { v -> alarm = alarm.copy(high = v) },
                        onPick = { f -> sessionFoilId = f.id; foilLabel = f.label; showFoilPicker = false },
                        onNone = { sessionFoilId = null; foilLabel = "—"; showFoilPicker = false },
                        onBack = { showFoilPicker = false },
                    )
                }
            }
        } else if (s.uploading) {
            // Nach dem Stop direkt online -> drain läuft -> hier prominent der Upload-Fortschritt
            // (kehrt automatisch zum Idle-Screen zurück, sobald fertig).
            UploadScreen(s)
        } else {
            // Auto-Start: 10 s Vorlauf ab Betreten des Start-Screens, erst dann scharf. Dieser
            // else-Zweig wird bei jedem Betreten des Start-Screens neu gemountet (auch nach
            // Session-Ende) -> das remember-State setzt sich zurück, der Countdown startet neu.
            var autoCountdown by remember { mutableStateOf(10) }
            var autoArmed by remember { mutableStateOf(false) }
            // Bereit = brauchbarer, frischer Fix in den letzten 10 s. Blieb bis 25.10.2026 stehen, wenn
            // keine Positionen mehr kamen (wie Garmins `_hasGpsFix`, dort derselbe Fehler: die Uhr meldete
            // „bereit", der Nutzer fuhr los, GPS war weg). 10 s halten kurze Aussetzer aus, ohne zu flackern.
            var gpsBereit by remember { mutableStateOf(false) }
            var gpsBereitMs by remember { mutableStateOf(0L) }
            LaunchedEffect(Unit) {
                while (true) {
                    delay(1000)
                    if (gpsBereit && SystemClock.elapsedRealtime() - gpsBereitMs > 10_000) gpsBereit = false
                }
            }
            if (autoStart && !s.starting) {
                LaunchedEffect(Unit) {
                    autoCountdown = 10; autoArmed = false
                    while (autoCountdown > 0) { delay(1000); autoCountdown-- }
                    autoArmed = true
                }
            }
            // GPS läuft schon im Ruhebild — NICHT erst mit dem Druck auf Start.
            //
            // Grund (31.08.): ein Kaltstart braucht im Freien gut zwei Minuten bis zum ersten
            // brauchbaren Fix. In einem gemessenen Fall kamen in den ersten 132 s der Aufnahme
            // nur 15 Positionen (eine alle 8,8 s), und der Lauf in diesem Fenster ist weder auf
            // der Uhr noch auf dem Server zu retten. Die Garmin-Fassung hält den Empfänger
            // deshalb seit jeher warm; Wear tat das bisher nur bei aktivem Auto-Start.
            //
            // Derselbe Callback erledigt beides: Bereitschaftsanzeige (immer) und die
            // Auto-Start-Überwachung (nur wenn scharf). Zwei getrennte Anforderungen wären
            // derselbe Fix und derselbe Stromverbrauch, nur doppelt verwaltet.
            val autoScharf = rememberUpdatedState(autoStart && !s.starting && autoArmed)
            // AUCH HIER der Plattform-Provider `gps`, nicht Fused — derselbe Grund wie im
            // Recorder (s. RecorderService.startLocation), aber lange uebersehen:
            //
            // Dieser Callback treibt die Bereitschaftsanzeige und den Auto-Start. Kam die
            // Position vom Handy, leuchtete „GPS bereit" gruen, und die Aufnahme bekam danach
            // trotzdem nichts Eigenes — die Anzeige haette also genau das Gegenteil von dem
            // gesagt, was sie soll. Aufgefallen am 08.09.2026 in Jans Emulator-Log: der
            // `gps provider` lief zwar, aber als Zuhoerer stand dort
            // `com.google.android.gms[fused_location_provider]` mit unserer WorkSource — die
            // Anfrage lief also weiter ueber Fused, obwohl der Recorder schon umgestellt war.
            DisposableEffect(Unit) {
                val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
                var streak = 0
                // Dieselbe Platzhalter-Erkennung wie in der Aufnahme (s. `Genauigkeit`): meldet die
                // Uhr immer denselben Wert, ist „bereit" allein eine Frage der Frische.
                val genau = Genauigkeit()
                // `l` ist hier NICHT nullbar (anders als `LocationResult.lastLocation` vorher),
                // deshalb kein `?.` und kein `return` — ein Lambda kehrt nicht so zurueck.
                val cb = LocationListener { l ->
                    // Brauchbar = dieselbe Schwelle wie das Qualitaets-Gate der Aufnahme
                    // (Recorder.kt, hAcc > 20 m -> gpsPoor), damit „bereit" und „Anzeige zeigt
                    // Tempo" nicht auseinanderlaufen.
                    // „Bereit" heisst: genau UND frisch. Ein zwischengespeicherter Fix meldet
                    // beste Genauigkeit und wuerde die Uhr sonst gruen melden, obwohl sie gar
                    // nicht ortet (Fall vom 03.09.). Hier faellt es auf, solange man noch am
                    // Steg steht — auf dem Wasser schaut niemand hin.
                    val frisch =
                        (SystemClock.elapsedRealtimeNanos() - l.elapsedRealtimeNanos) < 5_000_000_000L
                    if (l.hasAccuracy()) genau.sehen(l.accuracy.toDouble())
                    gpsBereit = l.hasAccuracy() && !genau.zuUngenau(l.accuracy.toDouble()) && frisch
                    if (gpsBereit) gpsBereitMs = SystemClock.elapsedRealtime()
                    // Startbildschirm, erster brauchbarer Fix -> Spot-Meldung an den Server (Api).
                    if (gpsBereit && !Recorder.state.value.recording) Api.meldePosition(l.latitude, l.longitude)
                    if (!autoScharf.value) {
                        streak = 0
                    } else {
                        val sp = if (l.hasSpeed()) l.speed else 0f
                        if (sp * 3.6f >= 10f) {
                            streak++
                            if (streak >= 4) RecorderService.start(ctx.applicationContext)
                        } else {
                            streak = 0
                        }
                    }
                }
                try {
                    lm.requestLocationUpdates(
                        LocationManager.GPS_PROVIDER, 1000L, 0f, cb, Looper.getMainLooper())
                } catch (_: SecurityException) {
                } catch (_: IllegalArgumentException) {
                    // Kein `gps`-Provider: dann bleibt die Bereitschaftsanzeige aus, statt mit
                    // einer fremden Position gruen zu leuchten. Der rote Hinweis oben sagt es.
                }
                onDispose { try { lm.removeUpdates(cb) } catch (_: SecurityException) {} }
            }
            // Scrollbar + Rand: bei großer System-Schrift darf unten nichts abgeschnitten werden
            // (Wear-Schriftgrößen-Regel). Scaffold+PositionIndicator zeigt die geforderte Scroll-
            // Anzeige; bei normaler Schrift passt alles ohne Scrollen.
            val startScroll = rememberScrollState()
            Scaffold(positionIndicator = { PositionIndicator(scrollState = startScroll) }) {
            Column(Modifier.fillMaxSize().verticalScroll(startScroll)
                    .padding(horizontal = 12.dp, vertical = 22.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally) {
                // Kopf (Titel + Version + Auto-Start-Zeile) = ein Tap-Bereich -> Einstellungen (wie iOS).
                Column(
                    Modifier.clickable { showFoilPicker = true },
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("Pumpfoil", style = MaterialTheme.typography.title3)
                    // Update-Hinweis sprachneutral wie bei Zepp: "v1.2.17 → 1.2.18" in Cyan.
                    // Kein eigener Text, also auch keine 15 Uebersetzungen.
                    val neuer = istNeuer(storeVersion, appVersion(ctx))
                    Text(
                        if (neuer) "v" + appVersion(ctx) + " → " + storeVersion else "v" + appVersion(ctx),
                        style = MaterialTheme.typography.caption2,
                        color = if (neuer) Color(0xFF22D3EE) else Color(0xFF94A3B8),
                    )
                    // Vorlauf: grau + Countdown, damit man Zeit hat, in die Einstellungen zu wechseln.
                    // Erst wenn scharf -> cyan „Auto-Start aktiv".
                    if (autoStart && !s.starting) {
                        if (autoArmed) Text(I18n.t("rec.autoStart"),
                            style = MaterialTheme.typography.caption2, color = Color(0xFF22D3EE))
                        else Text("${I18n.t("rec.autoStartIn")} ${autoCountdown}s",
                            style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8))
                    }
                }
                Spacer(Modifier.height(4.dp))   // wenig Luft über dem Start-Button
                // GPS-Bereitschaft VOR dem Start. Wer vorher losläuft, verliert den ersten Lauf.
                // Der Start bleibt trotzdem möglich: unter Bäumen oder in der Halle kommt nie
                // ein Fix, und dann wäre ein gesperrter Knopf schlimmer als eine Aufnahme ohne
                // die ersten Meter. Bei fehlender Freigabe / abgeschaltetem Standort sagen das
                // schon die roten Hinweise unter dem Knopf — dann hier nichts doppeln.
                if (!s.starting && !locMissing && !locOff && !keinGnss) {
                    Text(I18n.t(if (gpsBereit) "gps.ready" else "gps.searching"),
                        style = MaterialTheme.typography.caption2,
                        color = if (gpsBereit) Color(0xFF34C759) else Color(0xFFF59E0B),
                        textAlign = TextAlign.Center)
                    Spacer(Modifier.height(4.dp))
                }
                // Handy-Recorder laeuft: NUR dann eine Zeile (fast alle fahren ohne Handy-Aufnahme).
                if (!s.starting && phoneRec > 0) {
                    Text(if (phoneRec == 1) I18n.t("phone.rec")
                         else I18n.t("phone.recStale").replace("{n}", phoneRecAgo.toString()),
                        style = MaterialTheme.typography.caption2,
                        color = if (phoneRec == 1) Color(0xFFEF4444) else Color(0xFFF59E0B),
                        textAlign = TextAlign.Center)
                    Spacer(Modifier.height(4.dp))
                }
                if (s.starting) {
                    // Startphase (GPS/Session): kein Start-Button, nur Spinner + Status.
                    CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.height(6.dp))
                    Text(if (s.status.isNotEmpty()) s.status else I18n.t("rec.starting"),
                        style = MaterialTheme.typography.caption2,
                        color = Color(0xFF94A3B8), textAlign = TextAlign.Center)
                } else {
                // Start-Button OBEN, prominent (grün wie iOS, breit). Nimmt direkt mit der
                // aktuellen Auswahl auf — KEINE Foil-Abfrage erzwingen.
                Button(
                    onClick = {
                        skipSync()
                        if (locMissing) {
                            // Standort fehlt: fragen und NUR bei Erteilung starten — eine
                            // Aufnahme ohne Position ist fuer die Auswertung wertlos.
                            askLocation(startDanach = true)
                        } else {
                            // Standort da -> IMMER sofort aufnehmen. Fehlt die Puls-Berechtigung,
                            // fragen wir DANACH (der Dienst haengt den Puls dann an, s.
                            // hrPermLauncher). Vorher hing der Start am Dialog: stirbt der Prozess
                            // waehrend er oben ist — auf dem Wear-Emulator reproduzierbar —, war
                            // der Startwunsch weg und ein Druck auf Start tat gar nichts.
                            RecorderService.start(applicationContext)
                            if (hrMissing) hrPermLauncher.launch(pulsRecht())
                        }
                    },
                    colors = ButtonDefaults.buttonColors(
                        backgroundColor = Color(0xFF34C759), contentColor = Color.White),
                    // defaultMinSize statt height: bei grosser System-Schrift muss der Knopf
                    // MITWACHSEN, sonst schneidet er seine eigene Beschriftung ab — dieselbe
                    // Anforderung, an der Version 1037 gescheitert ist.
                    modifier = Modifier.fillMaxWidth(0.72f).defaultMinSize(minHeight = 42.dp),
                ) { Text(I18n.t("rec.start"), textAlign = TextAlign.Center) }
                // Kein Standort = keine Strecke: das ist kein Nebenaspekt, sondern verhindert die
                // Aufnahme. Deshalb zuerst und in Rot (der Puls-Hinweis darunter bleibt amber).
                if (keinGnss) {
                    // Zuerst, weil es der einzige Fall ist, den der Nutzer NICHT beheben kann.
                    Spacer(Modifier.height(6.dp))
                    Text(I18n.t("rec.gpsNoHardware"),
                        style = MaterialTheme.typography.caption2,
                        color = Color(0xFFEF4444), textAlign = TextAlign.Center)
                } else if (locMissing) {
                    Spacer(Modifier.height(6.dp))
                    Text(I18n.t("rec.locPerm"),
                        style = MaterialTheme.typography.caption2,
                        color = Color(0xFFEF4444), textAlign = TextAlign.Center,
                        modifier = Modifier.clickable { askLocation(startDanach = false) })
                } else if (locOff) {
                    Spacer(Modifier.height(6.dp))
                    Text(I18n.t("rec.locOff"),
                        style = MaterialTheme.typography.caption2,
                        color = Color(0xFFEF4444), textAlign = TextAlign.Center,
                        modifier = Modifier.clickable {
                            try { startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)) }
                            catch (_: Exception) {}
                        })
                }
                // Kein Puls moeglich: sichtbar sagen statt still ohne aufzuzeichnen (der
                // Sensor liefert ohne BODY_SENSORS kommentarlos nichts). Tipp = nochmal fragen.
                if (hrMissing) {
                    Spacer(Modifier.height(6.dp))
                    Text(I18n.t("rec.hrPerm"),
                        style = MaterialTheme.typography.caption2,
                        color = Color(0xFFF59E0B), textAlign = TextAlign.Center,
                        modifier = Modifier.clickable {
                            hrPermLauncher.launch(pulsRecht())
                        })
                }
                // Foil DARUNTER: sitzt so mittig auf der breitesten Stelle der runden Uhr
                // (Platz für lange Namen). Tap -> Einstellungen (wie „Foil wählen").
                if (foilLabel.isNotEmpty()) {
                    Spacer(Modifier.height(8.dp))   // etwas Luft nach dem Start-Button
                    Row(Modifier.clickable { showFoilPicker = true },
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        // Zwei Zeilen, ohne „Foil:"-Vorsatz (Jan, 19.10.2026, wie Apple Watch): oben die
                        // Sportart (nur bei Auswahl), darunter das Foil.
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            if (sports.size > 1 && sessionSport != null) {
                                Text(sessionSport!!.name, style = MaterialTheme.typography.caption2, color = Color(0xFF22D3EE))
                            }
                            Text(foilLabel, style = MaterialTheme.typography.caption2, color = Color(0xFF22D3EE))
                        }
                        if (alarm.enabled) Text("🔔", style = MaterialTheme.typography.caption2)
                    }
                }
                // Sekundär-Aktionen (per vertikalem Scrollen erreichbar): Foil ändern + manuell syncen.
                // Sync-Chip nur, wenn es auch etwas hochzuladen gibt (gepairt + pending > 0).
                val canSync = Api.deviceToken != null && s.pendingCount > 0
                if (foils.isNotEmpty() || canSync) {
                    Spacer(Modifier.height(3.dp))   // wenig Luft über „Foil wählen"
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        // Stift + „Foil" bzw. „Foil / Sportart", sobald es eine Sportart-Wahl gibt (Jan, 19.10.2026:
                        // „bitte ersetzen durch set foil / sport oder ein Stift-icon"). Oeffnet dieselben Einstellungen.
                        if (foils.isNotEmpty()) CompactChip(
                            onClick = { showFoilPicker = true },
                            icon = { Icon(painterResource(R.drawable.ic_stift), contentDescription = null,
                                modifier = Modifier.size(ChipDefaults.SmallIconSize)) },
                            label = { Text(if (sports.size > 1) "Foil / ${I18n.t("sport.choose")}" else "Foil",
                                style = MaterialTheme.typography.caption2) })
                        if (canSync) CompactChip(
                            onClick = { Recorder.drain(ctx) },
                            label = { Text(I18n.t("rec.syncNow"), style = MaterialTheme.typography.caption2) })
                    }
                }
                // Sync-Banner: nur online; „Jetzt nicht" überspringt sofort und gibt den Start frei.
                if (syncing) {
                    Spacer(Modifier.height(8.dp))
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp)
                        Text(I18n.t("rec.sync"), style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8))
                    }
                    Spacer(Modifier.height(4.dp))
                    CompactChip(onClick = { skipSync() },
                        label = { Text(I18n.t("rec.notNow"), style = MaterialTheme.typography.caption2) })
                } else if (s.status.isNotEmpty()) {
                    Spacer(Modifier.height(6.dp))
                    Text(s.status, style = MaterialTheme.typography.caption2,
                        color = Color(0xFF94A3B8), textAlign = TextAlign.Center)
                }
                // Nicht verbunden: Hinweis + Verbinden-Chip (Aufnahme geht trotzdem, lokal).
                if (Api.deviceToken == null) {
                    Spacer(Modifier.height(8.dp))
                    Text(I18n.t("rec.notLinked"),
                        style = MaterialTheme.typography.caption2,
                        color = Color(0xFFF59E0B), textAlign = TextAlign.Center)
                    Spacer(Modifier.height(4.dp))
                    CompactChip(onClick = onWantPair,
                        label = { Text(I18n.t("rec.connect"), style = MaterialTheme.typography.caption2) })
                }
                // Lokal wartende Sessions: Fortschritt + Verbindungsstatus, statt nur „X warten".
                if (s.pendingCount > 0) {
                    Spacer(Modifier.height(8.dp))
                    if (s.uploading) {
                        Row(verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp)
                            val prog = if (s.uploadTotal > 0) " ${s.uploadSent}/${s.uploadTotal}" else ""
                            Text(I18n.t("rec.uploading") + prog,
                                style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8))
                        }
                        // Der Upload laeuft im App-Prozess: verlaesst der Nutzer die App, pausiert
                        // er bis zum naechsten Oeffnen. Drei Support-Faelle ("Session fehlt", kam
                        // Stunden spaeter) hatten genau diese Wissensluecke -> deutlich sagen.
                        Text(I18n.t("rec.keepOpen"),
                            style = MaterialTheme.typography.caption2,
                            color = Color(0xFFF59E0B), textAlign = TextAlign.Center)
                    } else if (s.uploadError == "offline" || !Api.isOnline(ctx)) {
                        Text(I18n.t("rec.waitConn"),
                            style = MaterialTheme.typography.caption2,
                            color = Color(0xFFF59E0B), textAlign = TextAlign.Center)
                        Text("${s.pendingCount} " + I18n.t("rec.pendingUpload") + " — " + I18n.t("rec.willResume"),
                            style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8),
                            textAlign = TextAlign.Center)
                    } else if (s.uploadError == "auth") {
                        // Token ungültig/abgelaufen -> neu pairen (Aufnahmen bleiben lokal).
                        Text(I18n.t("rec.authErr"),
                            style = MaterialTheme.typography.caption2,
                            color = Color(0xFFF59E0B), textAlign = TextAlign.Center)
                        Spacer(Modifier.height(4.dp))
                        CompactChip(onClick = onWantPair,
                            label = { Text(I18n.t("rec.repair"), style = MaterialTheme.typography.caption2) })
                    } else if (s.uploadError == "server") {
                        Text(I18n.t("rec.serverErr"),
                            style = MaterialTheme.typography.caption2,
                            color = Color(0xFFF59E0B), textAlign = TextAlign.Center)
                    } else {
                        Text("${s.pendingCount} " + I18n.t("rec.pendingUpload"),
                            style = MaterialTheme.typography.caption2, color = Color(0xFF94A3B8))
                    }
                    if (Api.deviceToken != null && !s.uploading) {
                        Spacer(Modifier.height(4.dp))
                        CompactChip(onClick = { Recorder.drain(ctx) },
                            label = { Text(I18n.t("rec.uploadNow"), style = MaterialTheme.typography.caption2) })
                    }
                }
                // Verbunden: jederzeit neu verbinden / Konto wechseln (überschreibt das Pairing
                // erst bei erfolgreichem Neu-Pairing). Bei "auth" zeigt der Block oben schon „Neu verbinden".
                if (Api.deviceToken != null && s.uploadError != "auth") {
                    // Kein Spacer + negativer Offset: CompactChips reservieren 48dp Tap-Fläche,
                    // wodurch trotz 0-Abstand eine sichtbare Lücke bleibt. Offset holt „Konto
                    // wechseln" näher an „Foil wählen" heran.
                    CompactChip(onClick = onWantPair,
                        modifier = Modifier.offset(y = (-8).dp),
                        label = { Text(I18n.t("rec.switch"), style = MaterialTheme.typography.caption2) })
                }
                }
            }
            }
        }
    }

    @Composable
    private fun UploadScreen(s: Recorder.State) {
        Column(
            Modifier.fillMaxSize().padding(12.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            CircularProgressIndicator(modifier = Modifier.size(44.dp), strokeWidth = 3.dp)
            Spacer(Modifier.height(10.dp))
            Text(I18n.t("rec.uploading"), style = MaterialTheme.typography.title3)
            if (s.uploadTotal > 0) {
                Spacer(Modifier.height(4.dp))
                Text("${s.uploadSent}/${s.uploadTotal}",
                    style = MaterialTheme.typography.caption1, color = Color(0xFF94A3B8))
            }
        }
    }

    // Post-Stop-Screen wie Garmin: erst „lädt hoch…", danach „Upload fertig" (gepairt +
    // online + nichts offen) ODER „Gespeichert" (offline/ungepairt). Explizites „Fertig" bzw.
    // Wischen nach rechts kehrt zum Start-Screen zurück — so tippt man nicht versehentlich Start.
    @Composable
    private fun SavedScreen(s: Recorder.State, onDone: () -> Unit) {
        // Fehlt die Berechtigung, sagt das schon der Hinweis auf dem Start-Screen (rec.hrPerm) —
        // dann hier nicht ein zweites Mal mit anderer Begruendung nachlegen.
        val hrPermGranted = ContextCompat.checkSelfPermission(
            LocalContext.current, Manifest.permission.BODY_SENSORS) == PackageManager.PERMISSION_GRANTED
        val dismiss = rememberSwipeToDismissBoxState()
        LaunchedEffect(dismiss.currentValue) {
            if (dismiss.currentValue == SwipeToDismissValue.Dismissed) {
                onDone(); dismiss.snapTo(SwipeToDismissValue.Default)
            }
        }
        SwipeToDismissBox(state = dismiss) { isBackground ->
            if (isBackground) {
                Box(Modifier.fillMaxSize().background(Color.Black))
            } else {
                val savedScroll = rememberScrollState()
                Scaffold(positionIndicator = { PositionIndicator(scrollState = savedScroll) }) {
                Column(
                    Modifier.fillMaxSize().verticalScroll(savedScroll)
                        .padding(horizontal = 16.dp, vertical = 24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    if (s.uploading) {
                        CircularProgressIndicator(modifier = Modifier.size(36.dp), strokeWidth = 3.dp)
                        Spacer(Modifier.height(10.dp))
                        Text(I18n.t("saved.uploading"), style = MaterialTheme.typography.title3)
                        if (s.uploadTotal > 0) {
                            Spacer(Modifier.height(4.dp))
                            Text("${s.uploadSent}/${s.uploadTotal}",
                                style = MaterialTheme.typography.caption1, color = Color(0xFF94A3B8))
                        }
                    } else {
                        val uploaded = Api.deviceToken != null && s.pendingCount == 0 && s.uploadError.isEmpty()
                        if (uploaded) {
                            Text("✓", style = MaterialTheme.typography.display2, color = Color(0xFF34C759))
                            Spacer(Modifier.height(2.dp))
                            Text(I18n.t("saved.uploadDone"), style = MaterialTheme.typography.title3)
                        } else {
                            Text(I18n.t("saved.title"), style = MaterialTheme.typography.title3)
                            Spacer(Modifier.height(4.dp))
                            Text(I18n.t("saved.upload"), style = MaterialTheme.typography.caption2,
                                color = Color(0xFF94A3B8), textAlign = TextAlign.Center)
                        }
                        // Ohne eine einzige Position ist der Mitschnitt nicht auswertbar (keine
                        // Strecke, keine Laeufe). Das gehoert hierhin gesagt, nicht erst wenn der
                        // Nutzer sich Tage spaeter wundert, warum die Session leer aussieht.
                        if (s.gpsFixes == 0) {
                            Spacer(Modifier.height(6.dp))
                            Text(I18n.t("rec.noGpsSaved"), style = MaterialTheme.typography.caption2,
                                color = Color(0xFFEF4444), textAlign = TextAlign.Center)
                        }
                        // Dasselbe fuer den Puls: kein einziger Wert in der ganzen Aufnahme.
                        // Feldbefund 15.08. (Xiaomi Watch 2 Pro): 11 Sessions ohne Puls, (Fall 2026-08-15-a)
                        // Berechtigung erteilt — der Sensor schwieg, und die Uhr sagte nichts.
                        // Der Berechtigungs-Hinweis oben deckt diesen Fall NICHT ab; amber statt
                        // rot, weil eine Session ohne Puls auswertbar bleibt (anders als ohne GPS).
                        // 15.09.2026: NICHT mehr pauschal „Uhr fester tragen". Dieser Satz
                        // schob dem Nutzer die Schuld zu, auch wenn die Uhr die Messung nie
                        // gestartet hat — ein Nutzer las ihn eine Woche lang nach jeder
                        // Session, waehrend die Ursache eine Plattform-Regression auf seiner
                        // Xiaomi war (Wear OS 5). `pulsMessung` sagt, ob Health Services
                        // ueberhaupt eine Uebung gehalten hat: nur DANN ist das Armband eine
                        // plausible Erklaerung, und dann steht es als FRAGE da, nicht als Vorwurf.
                        if (s.hrSamples == 0 && hrPermGranted) {
                            Spacer(Modifier.height(6.dp))
                            Text(I18n.t(if (s.pulsMessung) "rec.hrNone" else "rec.hrNoneOff"),
                                style = MaterialTheme.typography.caption2,
                                color = Color(0xFFF59E0B), textAlign = TextAlign.Center)
                        }
                        Spacer(Modifier.height(12.dp))
                        CompactChip(onClick = onDone,
                            label = { Text(I18n.t("common.done")) })
                    }
                }
                }
            }
        }
    }

    @Composable
    private fun FieldView(fid: Int, s: Recorder.State, colorBy: Boolean, count: Int = 3) {
        val (value, label) = fieldValue(fid, s)
        val color = if (colorBy) fieldColor(fid, s) else Color.Unspecified
        // Weniger Felder pro Seite -> größere Schrift (1 Feld = riesig, z. B. Speed beim Pumpen).
        val valueStyle = when (count) {
            1 -> MaterialTheme.typography.display1.copy(fontSize = 60.sp, lineHeight = 62.sp)   // ein Feld: maximal groß
            2 -> MaterialTheme.typography.display2
            else -> MaterialTheme.typography.display3
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(vertical = 2.dp)) {
            // Breite begrenzen (86 %): auf einem RUNDEN Display ist oben und unten nur die Sehne
            // nutzbar, nicht der Durchmesser — und genau dort steht bei drei Feldern das erste
            // und das dritte.
            AutoFitText(value, valueStyle, color, Modifier.fillMaxWidth(0.86f))
            // Der Puls-Hinweis (steht anstelle von „bpm") wird amber hervorgehoben, alle anderen
            // Beschriftungen bleiben grau.
            val istHinweis = fid == 2 && pulsLabelWarnt(s)
            AutoFitText(label,
                if (count == 1) MaterialTheme.typography.caption1 else MaterialTheme.typography.caption2,
                if (istHinweis) Color(0xFFFBBF24) else Color(0xFF94A3B8),
                Modifier.fillMaxWidth(0.92f))
        }
    }

    /** Wie breit darf etwas sein, das `abstandOben` unter dem obersten Bildpunkt sitzt?
     *
     *  Auf einer RUNDEN Uhr ist das nicht die Displaybreite, sondern die Sehne des Kreises
     *  auf dieser Hoehe — und die ist oben sehr kurz. Bei 227 dp Durchmesser (454 px bei
     *  Faktor 2) sind 2 dp unter dem Scheitel 42 dp sichtbar, bei 8 dp sind es 84 dp, bei
     *  24 dp erst 140 dp. Wer oben mit der vollen Breite rechnet, schreibt hinter die
     *  Fassung; genau daran ist Version 1037 bei Google gescheitert.
     *
     *  Bewusst konservativ: gemessen wird an der OBERKANTE des Elements. Weiter unten waere
     *  mehr Platz, aber ein mehrzeiliger Text soll auch in der ersten Zeile passen. Eckige
     *  Displays (`isScreenRound == false`) bekommen die volle Breite. */
    @Composable
    private fun sichereBreite(abstandOben: Dp): Dp {
        val conf = LocalConfiguration.current
        val breite = conf.screenWidthDp.toFloat()
        if (!conf.isScreenRound) return breite.dp
        val r = breite / 2f
        val mitteAbstand = r - abstandOben.value
        val halb = sqrt((r * r - mitteAbstand * mitteAbstand).coerceAtLeast(0f))
        return (2f * halb).dp
    }

    // Text, der sich verkleinert, bis er in EINE Zeile passt. Die Schriftgroessen oben sind fest
    // (60.sp usw.) und tragen deshalb nicht ueber alle Wear-Displays: ein langer Wert wie "12:34"
    // oder eine lange Beschriftung lief auf kleinen Uhren ueber den Rand bzw. brach um. Statt einer
    // Tabelle pro Groesse misst Compose selbst und schrumpft in 8-%-Schritten — Untergrenze 55 %,
    // damit nichts unleserlich klein wird. `remember(text, groesse)` setzt den Faktor zurueck,
    // sobald sich der Text aendert, sonst bliebe die Schrift nach einem langen Wert klein.
    @Composable
    private fun AutoFitText(text: String, basis: TextStyle, color: Color, modifier: Modifier) {
        var faktor by remember(text, basis.fontSize) { mutableStateOf(1f) }
        Text(
            text,
            modifier = modifier,
            style = basis.copy(
                fontSize = basis.fontSize * faktor,
                lineHeight = if (basis.lineHeight.isSpecified) basis.lineHeight * faktor else basis.lineHeight,
            ),
            color = color,
            maxLines = 1,
            softWrap = false,
            textAlign = TextAlign.Center,
            onTextLayout = { r -> if (r.didOverflowWidth && faktor > 0.55f) { faktor *= 0.92f } },
        )
    }

    // 2 s halten zum Stoppen (wie Garmin Stop-Halten-Ring) — verhindert versehentliches Stoppen.
    @OptIn(ExperimentalFoundationApi::class)
    @Composable
    // Generischer „2 s halten"-Button (Stop = rot, Verwerfen = amber). onHeld feuert erst nach
    // 2 s ohne Loslassen (bewusste, versehentlich schwer auszulösende Geste).
    private fun HoldButton(
        label: String, fill: Color, ring: Color,
        /** Profil-Einstellung „ein Druck statt 2 s halten" (stopMode = press). */
        press: Boolean = false,
        /** Nur im press-Modus: erst der ZWEITE Druck loest aus (Schutz beim Verwerfen). */
        bestaetigen: Boolean = false,
        bestaetigenLabel: String = "",
        /** Zwei Knoepfe uebereinander (Aktionsseite): kleiner, damit beide auf die runde Uhr passen. */
        klein: Boolean = false,
        onHeld: () -> Unit,
    ) {
        var progress by remember { mutableStateOf(0f) }
        var scharf by remember { mutableStateOf(false) }   // erster Druck im Bestaetigen-Modus
        // Nach 4 s ohne zweiten Druck wieder entschaerfen — sonst loest ein spaeterer Fehlgriff aus.
        LaunchedEffect(scharf) {
            if (scharf) { kotlinx.coroutines.delay(4000); scharf = false }
        }
        // Der Knopf WAECHST mit der System-Schrift, statt seine Beschriftung abzuschneiden — dieselbe
        // Anforderung, an der 1.2.27 (Code 1037) gescheitert ist, nur an der anderen Stelle: dort war
        // es ein `height(42.dp)` am Start-Knopf, hier ein `size(76.dp)` um den Stopp-Knopf.
        //
        // Nachgemessen, warum das noetig ist: die laengste Beschriftung ist das UNTRENNBARE Wort
        // „Vasthouden" (nl, 10 Zeichen; „Verwerfen?" im Bestaetigen-Modus ebenso). In `caption2`
        // (12 sp) braucht es bei Faktor 1,0 rund 62 dp und passt in die 76 dp. Bei Faktor 1,24 sind
        // es rund 77 dp — und weil es EIN Wort ist, kann es nicht umbrechen, wird also beschnitten.
        // Deshalb keine Loesung ueber AutoFitText: Text zu schrumpfen ist das Gegenteil von „conform
        // to the font size set by the user".
        //
        // `size()` bleibt (kein `defaultMinSize`): Scheibe und Ring MUESSEN rund bleiben und
        // zueinander passen — ein Kreishintergrund auf einer nicht-quadratischen Box wird zur
        // Ellipse. Deshalb beide Durchmesser mit demselben Faktor. Deckel bei 1,3, damit der Ring
        // auf der kleinsten runden Uhr (192 dp) mit 125 dp nicht an den Rand stoesst.
        val schriftSkala = LocalDensity.current.fontScale.coerceIn(1f, if (klein) 1.15f else 1.3f)
        // klein (Aktionsseite, Play-Ablehnung 08.12.2026): Ring 78 / Scheibe 64 dp — zwei davon plus GPS-Balken passen in
        // 192 dp; „Vasthouden" (62 dp bei Faktor 1,0) passt noch in die Scheibe.
        val ringDp = if (klein) 78 else 96
        val scheibeDp = if (klein) 64 else 76
        Box(contentAlignment = Alignment.Center) {
            CircularProgressIndicator(
                progress = progress.coerceAtLeast(0.001f),   // immer sichtbarer Ring (zeigt „halten")
                modifier = Modifier.size((ringDp * schriftSkala).dp), strokeWidth = 4.dp,
                indicatorColor = ring)
            // Plain Box (KEIN Material-Button) -> dessen clickable würde sonst die Press-
            // Geste schlucken und onPress nie feuern.
            Box(
                modifier = Modifier
                    .size((scheibeDp * schriftSkala).dp)
                    .background(fill, CircleShape)
                    .pointerInput(press, bestaetigen) {
                        // Ein Druck genuegt (Profil-Einstellung): sofort ausloesen, ohne Ring.
                        if (press) {
                            detectTapGestures(onTap = {
                                if (bestaetigen && !scharf) { scharf = true }
                                else { scharf = false; onHeld() }
                            })
                            return@pointerInput
                        }
                        detectTapGestures(onPress = {
                            progress = 0.0001f
                            val held = coroutineScope {
                                val timer = launch {
                                    val start = System.currentTimeMillis()
                                    while (isActive) {
                                        progress = ((System.currentTimeMillis() - start) / 2000f).coerceIn(0f, 1f)
                                        kotlinx.coroutines.delay(30)
                                    }
                                }
                                val released = withTimeoutOrNull(2000) { tryAwaitRelease() }
                                timer.cancel()
                                released == null   // null => 2 s ohne Loslassen => auslösen
                            }
                            progress = 0f
                            if (held) onHeld()
                        })
                    },
                contentAlignment = Alignment.Center,
            ) {
                Text(if (scharf && bestaetigenLabel.isNotEmpty()) bestaetigenLabel else label,
                    textAlign = TextAlign.Center,
                    style = MaterialTheme.typography.caption2, color = Color.White)
            }
        }
    }
}

// Eingebauter Default, bis die Account-Config gesynct ist: drei sinnvolle Seiten
// statt einer einzelnen. Nach erstem Sync wird die Web-App-Config gecacht + genutzt.
private val DEFAULT_VIEWS = listOf(
    listOf(1, 2),   // 3-s-Speed + Puls
    listOf(6, 7),   // Ø + max Speed
    listOf(4, 3),   // Distanz + Zeit
)

// Feld-IDs identisch mit web/src/lib/fields.ts + Garmin Config.mc (alle 24 Felder, 0..23).
/** Beschriftung des LIVE-Puls-Felds: normalerweise „bpm", sonst wie alt der Wert ist.
 *
 *  Vorschlag Jan (10.09.2026): statt „Puls passiv" — ein Begriff, den niemand versteht — die
 *  nachpruefbare Tatsache „vor 45 s". Der Text steht unter der Puls-ZAHL, also braucht er das
 *  Wort „Puls" nicht: der Bezug ist da, und kurz bleibt er auch in jeder Sprache.
 *
 *  Wann er erscheint: `pulsMessung` sagt nur, ob Health Services eine Uebung haelt — das ist
 *  unsere Vermutung ueber die URSACHE. Das ALTER ist die Beobachtung, und die deckt auch den Fall
 *  ab, in dem die Uebung nominell laeuft, aber keine Werte kommen. Schwelle 10 s: aktiv gemessen
 *  kommt jede Sekunde ein Wert, „vor 3 s" waere also nur Zappeln.
 *
 *  Drei Zustaende, damit nichts still bleibt (der Fehler, den ein Nutzer am 04.09. gemeldet hat —
 *  81 Minuten Aufnahme mit Luecken von 29, 28 und 9 Minuten, und die Uhr sagte nichts):
 *    - noch nie ein Wert  -> „kein Puls"
 *    - letzter Wert alt   -> „vor 45 s" / „vor 3 min"
 *    - frisch             -> „bpm"
 */
private fun pulsLabel(s: Recorder.State): String {
    if (s.hrSamples == 0) return I18n.t("f.bpmKein")
    val alt = s.hrAlterS
    if (alt < PULS_ALT_ANZEIGE_S) return I18n.t("f.bpm")
    val dauer = if (alt < 60) "$alt s" else "${alt / 60} min"
    return I18n.t("f.bpmVor").replace("{0}", dauer)
}

/** Ab diesem Alter zeigt das Puls-Feld, wie alt der Wert ist, statt „bpm". */
private const val PULS_ALT_ANZEIGE_S = 10

/** Steht im Puls-Feld gerade eine Warnung (statt „bpm")? Dann wird die Beschriftung amber. */
private fun pulsLabelWarnt(s: Recorder.State): Boolean =
    s.hrSamples == 0 || s.hrAlterS >= PULS_ALT_ANZEIGE_S

private fun fieldValue(id: Int, s: Recorder.State): Pair<String, String> = when (id) {
    // Schlechtes GPS -> "--" statt Phantom-Tempo (100 km/h am Steg, Nutzer-Video 05.08.).
    1 -> (if (s.gpsPoor) "--" else String.format("%.1f", s.speed3sKmh)) to I18n.t("f.kmh3s")
    5 -> (if (s.gpsPoor) "--" else String.format("%.1f", s.speedKmh)) to I18n.t("f.kmh")
    6 -> String.format("%.1f", s.avgSpeedKmh) to I18n.t("f.kmhAvg")
    7 -> String.format("%.1f", s.maxSpeedKmh) to I18n.t("f.kmhMax")
    // Puls wird NICHT aktiv gemessen -> der Hinweis steht ANSTELLE von "bpm", nicht als Band
    // oben (Entscheidung Jan, 10.09.2026: „warum zeigen wir das dann nicht anstelle des
    // pulswertes an, die geschwindigkeit ist doch unabhaengig davon und kann trotzdem sichtbar
    // bleiben"). Genau richtig: der Hinweis gehoert zu diesem Wert, und der Wert ist ohnehin
    // leer. Oben im Band hat er bei grosser System-Schrift auf der Geschwindigkeit gelegen
    // (gemessen: 19,5 dp Ueberlappung bei Faktor 1,24, 7,5 dp schon bei 1,0).
    //
    // Hier passt er einzeilig: das Label darf 92 % der Spaltenbreite nutzen und sitzt in der
    // Bildschirmmitte, wo die Sehne breit ist — „Syke passiivinen" (laengste Uebersetzung)
    // braucht bei Faktor 1,24 rund 128 dp von 176 dp. Oben im Band standen nur 77 dp zur
    // Verfuegung, deshalb brach er dort zweizeilig um.
    //
    // Nur das LIVE-Feld (2), nicht Durchschnitt/Maximum (8/9): die sind aus dem Aufgezeichneten
    // gerechnet und bleiben richtig, auch wenn gerade passiv gemessen wird.
    // Gilt zugleich fuer eigene Layouts: LayoutPageView holt seine Beschriftungen ueber
    // dieselbe Funktion.
    2 -> (if (s.hr > 0) s.hr.toString() else "–") to pulsLabel(s)
    8 -> (if (s.avgHr > 0) s.avgHr.toString() else "–") to I18n.t("f.bpmAvg")
    9 -> (if (s.maxHr > 0) s.maxHr.toString() else "–") to I18n.t("f.bpmMax")
    3 -> msStr(s.elapsedSec * 1000) to I18n.t("f.time")
    4 -> if (s.distanceM < 1000) String.format("%.0f", s.distanceM) to "m"
         else String.format("%.2f", s.distanceM / 1000.0) to "km"
    10 -> "–" to I18n.t("f.alt")        // ohne Baro/Höhen-Erfassung (noch) nicht verfügbar
    11 -> "–" to I18n.t("f.temp")       // kein Temperatursensor
    12 -> clockStr() to I18n.t("f.clock")
    13 -> "–" to I18n.t("f.ascent")
    14 -> msStr(s.runDurationMs) to I18n.t("f.runTime")
    15 -> distVal(s.runDistanceM) to (distUnit(s.runDistanceM) + " " + I18n.t("f.runDist"))
    16 -> msStr(s.lastRunDurationMs) to I18n.t("f.lastRunTime")
    17 -> distVal(s.lastRunDistanceM) to (distUnit(s.lastRunDistanceM) + " " + I18n.t("f.lastRunDist"))
    18 -> String.format("%.1f", s.lastRunAvgSpeedKmh) to I18n.t("f.lastRunAvg")
    19 -> String.format("%.1f", s.lastRunMaxSpeedKmh) to I18n.t("f.lastRunMax")
    20 -> s.runCount.toString() to I18n.t("f.runs")
    21 -> (if (s.lastRunMaxHr > 0) s.lastRunMaxHr.toString() else "–") to I18n.t("f.lastRunMaxHr")
    // Summe aller gewerteten Laeufe inkl. des laufenden (Wunsch 28.09.2026: Feld 4 zaehlt Steg,
    // Zurueckschwimmen und Fehlstarts mit). Format wie 17 bzw. 16.
    22 -> distVal(s.allRunsDistanceM) to (distUnit(s.allRunsDistanceM) + " " + I18n.t("f.allRunsDist"))
    23 -> msStr(s.allRunsDurationMs) to I18n.t("f.allRunsTime")
    else -> "—" to ""
}

// Rohwert der skalierbaren Felder fuer die Wert-Grafiken (km/h bzw. bpm). null = kein Messwert:
// dann bleibt die Grafik leer, statt 0 zu zeigen (0 hiesse "ganz unten in Zone 1", ein Messwert).
private fun fieldNumber(id: Int, s: Recorder.State): Float? = when (id) {
    1 -> if (s.gpsPoor) null else s.speed3sKmh.toFloat()
    5 -> if (s.gpsPoor) null else s.speedKmh.toFloat()
    6 -> s.avgSpeedKmh.toFloat()
    7 -> s.maxSpeedKmh.toFloat()
    18 -> s.lastRunAvgSpeedKmh.toFloat()
    19 -> s.lastRunMaxSpeedKmh.toFloat()
    2 -> if (s.hr > 0) s.hr.toFloat() else null
    8 -> if (s.avgHr > 0) s.avgHr.toFloat() else null
    9 -> if (s.maxHr > 0) s.maxHr.toFloat() else null
    21 -> if (s.lastRunMaxHr > 0) s.lastRunMaxHr.toFloat() else null
    else -> null
}

private fun msStr(ms: Long): String { val sec = ms / 1000; return String.format("%d:%02d", sec / 60, sec % 60) }
// Distanz wie bei Garmin (RecordView._distVal/_distUnit): die EINHEIT GEHOERT INS LABEL, nicht in
// den Wert. Vorher stand sie hier im Wert ("12 m") und das Label trug nur "Lauf-Dist" — dann sieht
// ein Layout, das Wert und Label nebeneinander stellt, doppelt oder widerspruechlich aus, und die
// PWA-Vorschau (MOCK_VALUE ohne Einheit) zeigte etwas anderes als die Uhr.
private fun distVal(m: Double): String =
    if (m < 1000) String.format("%.0f", m) else String.format("%.2f", m / 1000.0)
private fun distUnit(m: Double): String = if (m < 1000) "m" else "km"
private fun clockStr(): String =
    java.text.SimpleDateFormat("HH:mm", java.util.Locale.getDefault()).format(java.util.Date())

private fun fieldColor(id: Int, s: Recorder.State): Color = when (id) {
    1, 5, 6, 7 -> speedColor(when (id) { 1 -> s.speed3sKmh; 6 -> s.avgSpeedKmh; 7 -> s.maxSpeedKmh; else -> s.speedKmh })
    18 -> speedColor(s.lastRunAvgSpeedKmh)
    19 -> speedColor(s.lastRunMaxSpeedKmh)
    2, 8, 9, 21 -> hrColor(when (id) { 8 -> s.avgHr; 9 -> s.maxHr; 21 -> s.lastRunMaxHr; else -> s.hr })
    else -> Color.Unspecified
}
// Wert-Farben aus den PROFIL-ZONEN — derselben Skala, die auch die Wert-Grafiken färbt
// (LayoutScales, docs/COLOR-ZONES.md). Vorher standen hier feste Stufen (120/150/170 bpm bzw.
// 12/16/20 km/h), während die Grafik daneben nach Profil färbte: dieselbe Geschwindigkeit
// konnte grüne Zahl und gelben Ring bedeuten.
private fun hrColor(bpm: Int): Color =
    if (bpm <= 0) Color.Unspecified
    else ZONE_COLORS[LayoutScales.zoneOf(bpm.toFloat(), LayoutScales.hrZones)]
// Geschwindigkeitsfarbe aus den PROFIL-ZONEN (LayoutScales.speedZones) — fünf Stufen, dieselbe
// Skala wie die Wert-Grafiken und wie Garmin/Apple/Zepp/PWA. Historie: erst ein stufenloser
// HSV-Verlauf 8…25 km/h (sah überall anders aus), dann feste Stufen 12/16/20 (stimmten nicht mit
// der Grafik daneben zusammen), jetzt EINE einstellbare Quelle. Doku: docs/COLOR-ZONES.md.
private fun speedColor(kmh: Double): Color =
    ZONE_COLORS[LayoutScales.zoneOf(kmh.toFloat(), LayoutScales.speedZones)]

data class WatchAlarm(
    val enabled: Boolean = false,
    val high: Int = 0,
    val low: Int = 0,
    val patHigh: String = "short2",
    val patLow: String = "long2",
    val repeat: String = "once",   // "once" = einmalig | "continuous" = dauerhaft
    val repeatS: Int = 5,          // bei "continuous": Abstand der Wiederholungen in Sekunden
    val hrHigh: Int = 0,           // Puls-Obergrenze in bpm (0 = aus)
    val patHr: String = "short1",  // Muster beim Ueberschreiten der Puls-Grenze
    // Marken IM LAUF: Punkte, die man ERREICHT (Strecke/Zeit koennen nicht weniger werden) —
    // eigener Modus je Marke ("once" = nur bei N | "every" = jedes Vielfache), KEIN repeat/repeatS.
    val runDistM: Int = 0,         // Marke alle/bei N Metern im Lauf (0 = aus)
    val runDistMode: String = "once",
    val patDist: String = "short1",
    val runTimeS: Int = 0,         // Marke alle/bei N Sekunden im Lauf (0 = aus)
    val runTimeMode: String = "once",
    val patTime: String = "short2",
)

// Foil-Option für die Start-Auswahl (Auto-Alarm-Korridor min–max km/h).
data class FoilOpt(val id: Int, val label: String, val min: Int, val max: Int)
/** Sportart zur Wahl auf der Uhr (Server-Config `sports`, 19.10.2026). */
data class SportOpt(val id: String, val name: String)

// „Foil & Alarm" — drei unabhängige Achsen: Alarm An/Aus, Schwellen-Quelle (Auto aus Foil /
// Manuell mit Min/Max direkt auf der Uhr), Foil-Auswahl (Metadaten). Muster/Auslösen: in den Apps.
@OptIn(ExperimentalWearFoundationApi::class)
@Composable
fun FoilPicker(
    foils: List<FoilOpt>,
    alarmOn: Boolean,
    source: String,
    autoStart: Boolean,
    manualLow: Int,
    manualHigh: Int,
    selectedFoilId: Int?,
    sports: List<SportOpt> = emptyList(),
    selectedSport: String? = null,
    onPickSport: (SportOpt) -> Unit = {},
    onToggleAlarm: () -> Unit,
    onToggleSource: () -> Unit,
    onToggleAutoStart: () -> Unit,
    layoutsPref: Boolean?,          // null = automatisch (Server-Voreinstellung)
    layoutsEffective: Boolean,      // was gerade wirklich gilt -> Anzeige bei "Automatisch"
    layoutsPageCount: Int,          // 0 = es gibt gar keine Layout-Seiten -> Hinweis wie bei Garmin
    onCycleLayouts: () -> Unit,
    onManualLow: (Int) -> Unit,
    onManualHigh: (Int) -> Unit,
    onPick: (FoilOpt) -> Unit,
    onNone: () -> Unit,
    onBack: () -> Unit,
) {
    // Kleiner grauer Hinweistext unter einem Chip (Ersatz für die Section-Footer der Apple-Uhr).
    @Composable fun Help(text: String) = Text(
        text,
        style = MaterialTheme.typography.caption2,
        color = Color(0xFF94A3B8),
        textAlign = TextAlign.Center,
        modifier = Modifier.padding(horizontal = 6.dp, vertical = 0.dp),
    )
    // ScalingLazyColumn statt Column+verticalScroll (02.12.2026, Play-Ablehnung „Watch shapes", Version 1061): Chips ueber
    // die volle Breite ragten auf runden Uhren oben/unten ueber den Rand. Die Liste verkleinert Eintraege zum Rand hin.
    val liste = rememberScalingLazyListState()
    // Wear-Compose 1.3 liest fuer LocalReduceMotion die Systemeinstellung „reduce_motion" — bei targetSdk > 34 eine
    // SecurityException (Absturz im runden Emulator, 02.12.2026). Selbst vorgeben, dann wird nichts gelesen.
    CompositionLocalProvider(LocalReduceMotion provides KeineReduzierteBewegung) {
    Scaffold(positionIndicator = { PositionIndicator(scalingLazyListState = liste) }) {
    ScalingLazyColumn(
        modifier = Modifier.fillMaxSize(),
        state = liste,
        // Staerker als die Vorgabe (edgeScale 0.7, Uebergang 35–55 %): Jan 02.12.2026 im Emulator — Eintraege reichten oben/
        // unten noch an den Rand. Frueher anfangen, am Rand auf knapp die Haelfte schrumpfen und deutlicher ausblenden.
        scalingParams = ScalingLazyColumnDefaults.scalingParams(
            edgeScale = 0.45f, edgeAlpha = 0.35f, minTransitionArea = 0.5f, maxTransitionArea = 0.7f),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 24.dp),   // ~5,2 % Rand wie Googles Vorgabe
    ) {
        // Sportart (19.10.2026) — nur, wenn es mehr als eine zur Wahl gibt. Ganz oben: sie bestimmt,
        // wie die Session ausgewertet wird, und ihr Standard-Foil setzt der Server.
        if (sports.size > 1) {
            item { Text(I18n.t("sport.choose"), style = MaterialTheme.typography.title3) }
            items(sports.size) { i ->
                val sp = sports[i]
                Chip(
                    onClick = { onPickSport(sp) },
                    label = { Text((if (sp.id == selectedSport) "✓ " else "") + sp.name, maxLines = 1) },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        }
        item { Text(I18n.t("foil.choose"), style = MaterialTheme.typography.title3) }
        // Auto-Start An/Aus (auf der Uhr umschaltbar) + Hinweis
        item {
            Chip(
                onClick = onToggleAutoStart,
                label = { Text(I18n.t("rec.autoStartToggle")) },
                secondaryLabel = { Text(if (autoStart) I18n.t("common.on") else I18n.t("common.off")) },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item { Help(I18n.t("rec.autoStartHelp")) }
        // Eigene Layouts: Automatisch / An / Aus — derselbe Dreiklang wie im Garmin-Menue
        // (RecordDelegate._layoutState). Der Server-Wert ist nur die Vorbelegung.
        item {
            Chip(
                onClick = onCycleLayouts,
                label = { Text(I18n.t("menu.layouts")) },
                secondaryLabel = {
                    Text(
                        when (layoutsPref) {
                            null -> I18n.t("common.auto") + " (" +
                                (if (layoutsEffective) I18n.t("common.on") else I18n.t("common.off")) + ")"
                            true -> if (layoutsPageCount == 0)
                                I18n.t("common.on") + " (" + I18n.t("lay.none") + ")" else I18n.t("common.on")
                            false -> I18n.t("common.off")
                        }
                    )
                },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        // Alarm An/Aus + Hinweis
        item {
            Chip(
                onClick = onToggleAlarm,
                label = { Text(I18n.t("foil.alarm")) },
                secondaryLabel = { Text(if (alarmOn) I18n.t("common.on") else I18n.t("common.off")) },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item { Help(I18n.t("foil.alarmHelp")) }
        // Schwellen-Quelle
        item {
            Chip(
                onClick = onToggleSource,
                label = { Text(I18n.t("foil.thresholds")) },
                secondaryLabel = { Text(if (source == "foil") I18n.t("foil.auto") else I18n.t("foil.manual")) },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        // Manuell: Min/Max direkt auf der Uhr
        if (source == "manual") {
            item { StepperRow(I18n.t("foil.min"), manualLow, onManualLow) }
            item { StepperRow(I18n.t("foil.max"), manualHigh, onManualHigh) }
        }
        // Foil-Auswahl (Metadaten + Auto-Schwellen)
        item { Help(I18n.t("foil.chooseHelp")) }
        items(foils.size) { i ->
            val f = foils[i]
            Chip(
                onClick = { onPick(f) },
                label = { Text((if (f.id == selectedFoilId) "✓ " else "") + f.label, maxLines = 1) },
                secondaryLabel = { Text("${f.min}–${f.max} km/h") },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item {
            CompactChip(onClick = onNone,
                label = { Text((if (selectedFoilId == null) "✓ " else "") + I18n.t("foil.noFoil")) })
        }
        item { CompactChip(onClick = onBack, label = { Text(I18n.t("common.back")) }) }
    }
    }
    }
}

@OptIn(ExperimentalWearFoundationApi::class)
private object KeineReduzierteBewegung : ReduceMotion {
    @Composable override fun enabled(): Boolean = false
}

// Min/Max-Stepper (−/Wert/+), 0..80 km/h.
@Composable
private fun StepperRow(label: String, value: Int, onChange: (Int) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(label, style = MaterialTheme.typography.caption2)
        CompactChip(onClick = { onChange((value - 1).coerceAtLeast(0)) }, label = { Text("−") })
        Text("$value", style = MaterialTheme.typography.title3)
        CompactChip(onClick = { onChange((value + 1).coerceAtMost(80)) }, label = { Text("+") })
    }
}

// Vibrationsalarm bei Über-/Unterschreiten der Speed-Grenzen UND über der Puls-Grenze. Die
// Flanke löst sofort aus; im Modus "continuous" wird wiederholt, solange die Schwelle noch
// über-/unterschritten ist — im Abstand `alarm.repeatS` (Profil, Default 5 s).
// Der Min-Alarm warnt nur im schmalen Fenster [min-2, min) (Abfall knapp unter Min, nicht
// dauerhaft beim Stehen) — identisch zur Garmin-Logik.
//
// Der Abstand wird über die UHRZEIT gemessen, nicht über Ticks: dieser Effect läuft, wenn sich
// Speed oder Puls ÄNDERN, und das ist kein Sekundenraster. Vorher zählte er drei Durchläufe und
// hieß „alle ~3 Ticks" — mit einem einstellbaren Sekundenwert im Profil wäre das schlicht falsch.
//
// Puls hat seinen EIGENEN Zustand und Zeitstempel: sonst verschluckt ein gleichzeitiger
// Speed-Alarm ihn (Jan, 10.09.2026 — nur eine OBERE Grenze, „zu langsam" merkt man selbst).
private fun repeatMs(alarm: WatchAlarm): Long = (alarm.repeatS.coerceAtLeast(2)) * 1000L

@Composable
fun AlarmEffect(speedKmh: Double, hr: Int, alarm: WatchAlarm) {
    val ctx = LocalContext.current
    var wasHigh by remember { mutableStateOf(false) }
    var wasLow by remember { mutableStateOf(false) }
    var wasHrHigh by remember { mutableStateOf(false) }
    var letzteVibeMs by remember { mutableStateOf(0L) }
    var letzteHrVibeMs by remember { mutableStateOf(0L) }
    LaunchedEffect(speedKmh, hr, alarm) {
        if (!alarm.enabled) {
            wasHigh = false; wasLow = false; wasHrHigh = false
            return@LaunchedEffect
        }
        val jetzt = System.currentTimeMillis()
        val over = alarm.high > 0 && speedKmh >= alarm.high
        val under = alarm.low > 0 && speedKmh < alarm.low && speedKmh >= alarm.low - 2
        if (over && !wasHigh) { vibratePattern(ctx, alarm.patHigh); letzteVibeMs = jetzt }
        if (under && !wasLow) { vibratePattern(ctx, alarm.patLow); letzteVibeMs = jetzt }
        val tripped = over || under
        if (tripped && alarm.repeat == "continuous" && (wasHigh || wasLow)) {
            if (jetzt - letzteVibeMs >= repeatMs(alarm)) {
                letzteVibeMs = jetzt
                vibratePattern(ctx, if (over) alarm.patHigh else alarm.patLow)
            }
        }
        wasHigh = over; wasLow = under

        // Puls: ohne Messwert (kein Sensor/kein Kontakt) passiert nichts.
        val hrOver = alarm.hrHigh > 0 && hr > 0 && hr > alarm.hrHigh
        if (hrOver && !wasHrHigh) {
            vibratePattern(ctx, alarm.patHr); letzteHrVibeMs = jetzt
        } else if (hrOver && alarm.repeat == "continuous") {
            if (jetzt - letzteHrVibeMs >= repeatMs(alarm)) {
                letzteHrVibeMs = jetzt
                vibratePattern(ctx, alarm.patHr)
            }
        }
        wasHrHigh = hrOver
    }
}

private fun vibrator(ctx: Context): android.os.Vibrator =
    if (Build.VERSION.SDK_INT >= 31)
        (ctx.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as android.os.VibratorManager).defaultVibrator
    else @Suppress("DEPRECATION") (ctx.getSystemService(Context.VIBRATOR_SERVICE) as android.os.Vibrator)

// Ist `store` echt neuer als `lokal`? Zahlenweise, damit ein Entwicklungs-Build (hoehere Version
// als der Store) keinen Rueckschritt anzeigt — Zepp vergleicht nur auf Ungleichheit.
private fun istNeuer(store: String, lokal: String): Boolean {
    if (store.isBlank() || lokal.isBlank()) return false
    val a = store.split(".").mapNotNull { it.toIntOrNull() }
    val b = lokal.split(".").mapNotNull { it.toIntOrNull() }
    for (i in 0 until maxOf(a.size, b.size)) {
        val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
        if (x != y) return x > y
    }
    return false
}

// internal (nicht private): auch der Recorder braucht die Version fürs Session-Meta.
// Einzige Quelle bleibt versionName aus dem Manifest/Gradle — nie hart schreiben.
internal fun appVersion(ctx: Context): String =
    try { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "" } catch (_: Exception) { "" }

private fun vibrate(ctx: Context, ms: Long) {
    vibrator(ctx).vibrate(android.os.VibrationEffect.createOneShot(ms, android.os.VibrationEffect.DEFAULT_AMPLITUDE))
}

// Muster-ID -> Waveform (off/on-Dauern in ms, beginnend mit off). IDs identisch mit
// Web + Garmin (short1/short2/long2/lsl).
internal fun vibratePattern(ctx: Context, pattern: String) {
    val timings = when (pattern) {
        "short1" -> longArrayOf(0, 150)
        "long2" -> longArrayOf(0, 500, 150, 500)
        "lsl" -> longArrayOf(0, 500, 120, 150, 120, 500)
        else -> longArrayOf(0, 150, 120, 150)   // short2 (Default)
    }
    vibrator(ctx).vibrate(android.os.VibrationEffect.createWaveform(timings, -1))
}


/**
 * Zustand des Ambient-Modus (Always-on). Bewusst global und nicht im Compose-Baum: der
 * Beobachter haengt an der ACTIVITY (Lifecycle), nicht an einer Composable, und die Ansicht
 * braucht ihn an zwei Stellen.
 */
object AmbientState {
    val aktiv = mutableStateOf(false)
    /** Uhr verlangt Einbrenn-Schutz (AMOLED): Inhalt darf nicht dauerhaft an derselben Stelle stehen. */
    val einbrennschutz = mutableStateOf(false)
    /** Takt des Systems, etwa einmal pro Minute — nur dann darf im Ambient neu gezeichnet werden. */
    val takt = mutableStateOf(0)
}

/**
 * Ambient-Ansicht waehrend der Aufnahme: schwarz, nur helle Schrift, keine Flaechen und keine
 * Farben. Das ist keine Design-Laune, sondern die Vorgabe fuer Always-on — gefuellte Flaechen
 * brennen ein und kosten auf AMOLED spuerbar Strom.
 *
 * Inhalt bewusst auf drei Zahlen begrenzt: Tempo (3-s-Mittel, dieselbe Zahl, auf der die
 * Lauf-Erkennung entscheidet), Dauer des laufenden Laufs und Distanz. Alles andere kann man
 * sehen, indem man das Handgelenk dreht — dann ist der Bildschirm ohnehin wieder voll da.
 */
@Composable
fun AmbientRecordingScreen(s: Recorder.State) {
    // Einbrenn-Schutz: den Inhalt im Minutentakt um wenige Pixel verschieben.
    val versatz = if (AmbientState.einbrennschutz.value) ((AmbientState.takt.value % 4) - 2) * 2 else 0
    Box(Modifier.fillMaxSize().background(Color.Black), contentAlignment = Alignment.Center) {
        Column(
            modifier = Modifier.offset(x = versatz.dp, y = versatz.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            // Auch im Dämmerbild erkennbar, dass pausiert ist — sonst liest man stehende Zahlen
            // als laufende Aufnahme. Grau statt Cyan: im Ambient-Modus keine Farbflächen.
            if (s.paused) {
                Text(I18n.t("rec.paused"), color = Color(0xFF9AA4B2), fontSize = 14.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(4.dp))
            }
            Text(
                String.format("%.1f", s.speed3sKmh),
                color = Color.White, fontSize = 44.sp, fontWeight = FontWeight.Light,
            )
            Text("km/h", color = Color(0xFF9AA4B2), fontSize = 12.sp)
            Spacer(Modifier.height(6.dp))
            Text(
                ambientZeit(if (s.runDurationMs > 0) s.runDurationMs / 1000 else s.elapsedSec),
                color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Light,
            )
            Text(
                if (s.distanceM < 1000) String.format("%.0f m", s.distanceM)
                else String.format("%.2f km", s.distanceM / 1000.0),
                color = Color(0xFF9AA4B2), fontSize = 14.sp,
            )
        }
    }
}

/** Wassertropfen fuer den Sperr-Knopf. Gezeichnet statt Emoji: System-Emojis rendern je
 *  Hersteller anders gross, und die Projektregel verbietet sie in der Oberflaeche. */
@Composable
private fun WasserTropfen(modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val b = size.minDimension
        val pfad = Path().apply {
            moveTo(b * 0.5f, 0f)                                     // Spitze oben
            cubicTo(b * 0.5f, b * 0.35f, b * 0.95f, b * 0.5f, b * 0.95f, b * 0.68f)
            cubicTo(b * 0.95f, b * 0.93f, b * 0.05f, b * 0.93f, b * 0.05f, b * 0.68f)
            cubicTo(b * 0.05f, b * 0.5f, b * 0.5f, b * 0.35f, b * 0.5f, 0f)
            close()
        }
        drawPath(pfad, Color.White)
    }
}

/** Vorhaengeschloss fuer den GESPERRTEN Zustand. Gezeichnet wie der Tropfen daneben: keine
 *  Standard-Emojis in der Oberflaeche (Projektregel), und das Wear-Modul zieht keine
 *  Material-Icons herein. Buegel als Strich-Bogen, Korpus als gefuelltes Rechteck. */
@Composable
private fun Schloss(modifier: Modifier = Modifier, offen: Boolean = false) {
    Canvas(modifier) {
        val b = size.minDimension
        val korpusOben = b * 0.45f
        // Buegel: Halbkreis oben, so breit wie die halbe Figur. „Offen" heisst: der Buegel sitzt
        // nach rechts versetzt und hoeher, sein linkes Bein trifft den Korpus also nicht mehr —
        // dieselbe Bildsprache wie `lock_open` in Material Symbols.
        drawArc(
            color = Color.White,
            startAngle = 180f, sweepAngle = 180f, useCenter = false,
            topLeft = Offset(b * (if (offen) 0.43f else 0.27f), b * (if (offen) 0.06f else 0.14f)),
            size = Size(b * 0.46f, b * 0.46f),
            style = Stroke(width = b * 0.12f),
        )
        // Korpus.
        drawRoundRect(
            color = Color.White,
            topLeft = Offset(b * 0.16f, korpusOben),
            size = Size(b * 0.68f, b * 0.48f),
            cornerRadius = CornerRadius(b * 0.1f, b * 0.1f),
        )
    }
}

/** Halten zum Freigeben der Touch-Sperre. Eine Zahl fuer Timer UND Geste. */
private const val SPERRE_HALTEN_MS = 2000L

private fun ambientZeit(sek: Long): String = String.format("%d:%02d", sek / 60, sek % 60)

/**
 * WELCHE Puls-Berechtigung die Uhr braucht — eine Wahrheit fuer Abfrage, Pruefung und Hinweis.
 *
 * Bis Android 14: `BODY_SENSORS`. Ab Android 15: `health.READ_HEART_RATE`; BODY_SENSORS ist dort
 * abgekuendigt und zaehlt vor allem NICHT mehr als Voraussetzung fuer einen Vordergrund-Dienst vom
 * Typ `health` — genau daran starb die App beim Aufnahmestart, nachdem wir am 30.08. auf
 * targetSdk 36 gegangen sind (Jans Wear-Emulator mit Android 16, 02.09.).
 */
internal fun pulsRecht(): String =
    if (Build.VERSION.SDK_INT >= 35) "android.permission.health.READ_HEART_RATE"
    else Manifest.permission.BODY_SENSORS

/** GPS waehrend der Aufnahme weg: noch kein Fix, seit 10 s keine Position, oder seit 3 s nur schlechte.
 *  10 s statt weniger: Health Services liefert bei dunklem Display gebuendelt (s. RecorderService). */
fun gpsWeg(s: Recorder.State, jetzt: Long): Boolean =
    s.recording && !s.paused && !s.gpsOhneHardware && !s.gpsDenied &&
        (s.gpsFixes == 0 || jetzt - s.gpsLetzteMs > 10_000 || (s.gpsPoor && jetzt - s.gpsGutMs > 3_000))
