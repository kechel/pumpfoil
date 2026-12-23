package org.pumpfoil.app

import android.app.Activity
import android.content.Context
import android.util.Log
import com.huawei.wearengine.HiWear
import com.huawei.wearengine.WearEngineException
import com.huawei.wearengine.client.ServiceConnectionListener
import com.huawei.wearengine.client.WearEngineClient
import com.huawei.wearengine.auth.AuthCallback
import com.huawei.wearengine.auth.Permission
import com.huawei.wearengine.device.Device
import com.huawei.wearengine.p2p.Message
import com.huawei.wearengine.p2p.PingCallback
import com.huawei.wearengine.p2p.Receiver
import com.huawei.wearengine.p2p.SendCallback
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Bruecke fuer HUAWEI-Uhren (07.10.2026, watch-huawei/, docs/HUAWEI.md).
 *
 * Die Uhren haben fuer Fremd-Apps kein eigenes Netz. Die Uhren-App schreibt ihre Aufnahme als
 * Dateien im normalen Upload-Format (docs/ingest-contract.md) und schickt sie per Wear Engine
 * hierher; wir legen sie ab und laden sie mit einem EIGENEN Geraete-Token je Uhr hoch — so
 * erscheint die Session unter der Uhr, nicht unter „Phone".
 *
 * Dateien von der Uhr (watch-huawei/common/kern.js):
 *   m_<id>.json      Session-Meta     -> meta.json
 *   c_<id>_<n>.json  ein Chunk        -> chunk-<n>.json
 *   e_<id>.json      Abschluss        -> complete.json (kommt als letztes)
 *   l_<Sekunden>.json  Protokoll der Uhr (ab 1.0.12), keine Aufnahme -> Protokoll.vonDerUhr
 * Eigene Ablage (filesDir/huawei-sessions/), NICHT die des Handy-Recorders: der schliesst
 * „unterbrochene" Sessions selbst ab — eine Uhr mitten in der Uebertragung waere das auch.
 *
 * Bekannte Grenzen (Wear-Engine-FAQ): ohne Huawei Health auf dem Handy geht nichts; der
 * Empfaenger lebt nur, solange unsere App laeuft — die Uhr versucht es mit steigender
 * Wartezeit erneut und sagt dem Fahrer „Pumpfoil am Handy oeffnen".
 *
 * Jeder Schritt steht im [Protokoll] (23.12.2026): ob die Wear Engine je etwas empfangen hat und wo es sonst haengt, war
 * nach vier AppGallery-Ablehnungen nicht nachzusehen.
 */
object HuaweiBruecke {
    private const val TAG = "HuaweiBruecke"
    private const val PREF_AN = "huawei_an"
    private const val PREF_FP_GUT = "huawei_fp_gut"
    private const val PREF_FP_ABGELEHNT = "huawei_fp_abgelehnt"
    private const val HEALTH = "com.huawei.health"
    private const val HMS = "com.huawei.hwid"   // HMS Core; sichtbar durch <queries> im Manifest
    private const val MAX_DATEI = 5L * 1024 * 1024
    private val ID = Regex("^[A-Za-z0-9_-]{1,80}$")
    private val CHUNK = Regex("^c_([A-Za-z0-9_-]{1,80})_(\\d{1,6})\\.json$")
    private val META = Regex("^m_([A-Za-z0-9_-]{1,80})\\.json$")
    private val ENDE = Regex("^e_([A-Za-z0-9_-]{1,80})\\.json$")
    /** Protokoll der Uhr: {"device_model","app_version","log":["<Unix-Sekunden> <Text>", …]}, kommt nach dem Hallo. */
    private val UHRLOG = Regex("^l_(\\d{9,11})\\.json$")
    private const val PREF_FP_SERVER = "huawei_fp_server"
    private const val PREF_ERSTE = "huawei_erste_meldung"
    private const val PREF_LETZTE = "huawei_letzte_meldung"
    private const val PREF_MODELLE = "huawei_modelle"

    data class Stand(
        val konfiguriert: Boolean = false,
        val healthDa: Boolean = false,
        val verbunden: Boolean = false,
        val uhren: List<String> = emptyList(),
        val empfangen: Int = 0,
        val offen: Int = 0,
        val laedt: Boolean = false,
        val fehler: String = "",
        // Fortschritt Uhr -> Handy (in Dateien, je ~5 s Aufnahme) und Handy -> Server (in Chunks).
        // Beide laufen unabhaengig, auch gleichzeitig.
        val empfFertig: Int = 0,
        val empfGesamt: Int = 0,
        val empfAnteil: Float = 0f,
        val empfLetzteMs: Long = 0L,
        val hochFertig: Int = 0,
        val hochGesamt: Int = 0,
        // Woran es haengt, Schritt fuer Schritt sichtbar auf der Karte (23.12.2026). null = noch nicht festgestellt.
        val berechtigt: Boolean? = null,
        val hmsFehlt: Boolean = false,         // fremdes Handy ohne HMS Core: Huawei kann nicht nach der Erlaubnis fragen
        val dialogOffen: Boolean = false,      // Erlaubnis angefragt, Huawei Health hat noch nicht geantwortet
        val uhrVerbunden: Boolean = false,
        val uhrenApp: Boolean? = null,
        val uhrenAppLaeuft: Boolean? = null,
        /** Letzte Nachricht der Uhr-App ueberhaupt (ueberlebt den Neustart), 0 = noch nie. */
        val letzteMeldungMs: Long = 0L,
    )
    private val _stand = MutableStateFlow(Stand())
    val stand: StateFlow<Stand> = _stand

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val ablage = Mutex()
    private val empfang = Empfang()
    private var empfaenger: Receiver? = null
    @Volatile private var geraete: List<Device> = emptyList()
    /** Die Uhr meldet sich mit diesem Dateinamen (watch-huawei/common/recorder.js `senden`). */
    internal const val HALLO = "h_hallo.json"
    /** Die Antwort: Seiten-Konfiguration fuer die Uhr, in Teilen wie die Uhr-Dateien. */
    internal const val KONFIG = "k_konfig.json"
    /** Nur diese Schluessel braucht die Uhr fuer ihre Datenseiten (common/seiten.js `Konfig`). */
    // Datenseiten + Ablauf wie die anderen Uhren (Halten/Tippen, Auto-Start, Touch-Sperre), 08.10.2026.
    private val KONFIG_SCHLUESSEL = listOf("views", "offFoilView", "pauseView", "pages", "offFoilPages",
        "pausePages", "browseAll", "layoutsOn", "colorByValue", "hrZones", "speedZones",
        "stopMode", "autoStart", "waterLock",
        // Foils + Alarme (Einstellungsseite und Vibrationsalarm auf der Uhr, 08.10.2026)
        "foils", "alarmEnabled", "alarmDefault", "speedLow", "speedHigh", "hrHigh", "alarmPatternHigh",
        "alarmPatternLow", "alarmPatternHr", "alarmRepeat", "alarmRepeatS", "runDistM", "runDistMode",
        "alarmPatternDist", "runTimeS", "runTimeMode", "alarmPatternTime",
        // Sportart-Wahl vor dem Start (04.11.2026, wie Watch 5; nur mit ?sp=1)
        "sports")
    @Volatile private var hochladen = false

    /** HUAWEI_WATCH_FP, durch Komma getrennt (app/build.gradle.kts). */
    internal fun fingerabdruecke(roh: String = BuildConfig.HUAWEI_WATCH_FP): List<String> =
        roh.split(',').map { it.trim() }.filter { it.isNotEmpty() }.distinct()

    /** Zusaetzliche Kandidaten vom Server: genau diese beiden Formen, sonst nichts. */
    private val FP_FORM = Regex("^" + Regex.escape(BuildConfig.HUAWEI_WATCH_PKG) + "_[A-Za-z0-9+/]{40,200}={0,2}$|^[0-9A-Fa-f]{64}$")
    internal fun fpGueltig(liste: List<String>): List<String> = liste.map { it.trim() }.filter { FP_FORM.matches(it) }.distinct().take(5)

    private fun vomServer(app: Context): List<String> =
        fpGueltig(prefs(app).getString(PREF_FP_SERVER, "").orEmpty().split('\n'))

    /** Eingebaute und vom Server nachgereichte Kandidaten; die vom Server zuerst — die gibt es nur, wenn die eingebauten nicht passen. */
    private fun alleFp(app: Context): List<String> = (vomServer(app) + fingerabdruecke()).distinct()

    /** Fuers Protokoll: Nummer und Laenge (Huawei: hoechstens 127 auf Lite-Uhren), nie der Wert. */
    private fun fpName(app: Context, fp: String): String {
        val i = fingerabdruecke().indexOf(fp)
        return (if (i >= 0) "Fingerabdruck ${i + 1}" else "Fingerabdruck S${vomServer(app).indexOf(fp) + 1} (vom Server)") + ", ${fp.length} Zeichen"
    }

    @Volatile private var fpGeholt = 0L
    /**
     * Kandidaten nachladen (GET /api/app/latest?platform=huawei-gt, Feld `fp`), hoechstens alle 6 h: bekommt die Uhren-App ein
     * neues Zertifikat, braucht es dafuer keine neue Android-Fassung. Fehlt das Feld oder das Netz, bleibt der letzte Stand.
     */
    private fun fpHolen(app: Context, danach: () -> Unit) {
        val jetzt = System.currentTimeMillis()
        if (jetzt - fpGeholt < 6 * 3600_000L) return
        fpGeholt = jetzt
        scope.launch {
            try {
                val neu = fpGueltig(Api.huaweiFp() ?: return@launch)
                if (neu != vomServer(app)) {
                    prefs(app).edit().putString(PREF_FP_SERVER, neu.joinToString("\n")).apply()
                    Protokoll.log("Fingerabdruecke vom Server: ${neu.size}, Laengen ${neu.joinToString { it.length.toString() }}")
                    danach()
                }
            } catch (e: Exception) { fpGeholt = 0L; Protokoll.wechsel("fpholen", "Fingerabdruecke vom Server: Fehler ${Netzfehler.kette(e)}") }
        }
    }

    /**
     * Reihenfolge der Fingerabdruck-Kandidaten (13.11.2026, Jan: „moeglichst mehrere probieren, und wenn es abgelehnt
     * wurde merken und bei einer neuen verbindung dann mit dem 2ten anfangen"): zuerst der, der zuletzt FUNKTIONIERT hat,
     * dann die noch nicht abgelehnten in der Reihenfolge aus build.gradle.kts, zuletzt die abgelehnten — der zuletzt
     * abgelehnte ganz hinten. Reine Funktion, damit testbar.
     */
    internal fun reihenfolge(alle: List<String>, gut: String?, abgelehnt: List<String>): List<String> {
        val vorn = listOfNotNull(gut?.takeIf { it in alle })
        val offen = alle.filter { it !in vorn && it !in abgelehnt }
        val hinten = abgelehnt.filter { it in alle && it !in vorn }
        return vorn + offen + hinten
    }

    private fun kandidaten(app: Context): List<String> {
        val p = prefs(app)
        return reihenfolge(alleFp(app), p.getString(PREF_FP_GUT, null),
            p.getString(PREF_FP_ABGELEHNT, "").orEmpty().split('\n').filter { it.isNotEmpty() })
    }

    private fun merkeGut(app: Context, fp: String) {
        val p = prefs(app)
        val ab = p.getString(PREF_FP_ABGELEHNT, "").orEmpty().split('\n').filter { it.isNotEmpty() && it != fp }
        p.edit().putString(PREF_FP_GUT, fp).putString(PREF_FP_ABGELEHNT, ab.joinToString("\n")).apply()
    }

    private fun merkeAbgelehnt(app: Context, fp: String) {
        val p = prefs(app)
        val ab = p.getString(PREF_FP_ABGELEHNT, "").orEmpty().split('\n').filter { it.isNotEmpty() && it != fp } + fp
        val e = p.edit().putString(PREF_FP_ABGELEHNT, ab.joinToString("\n"))
        if (p.getString(PREF_FP_GUT, null) == fp) e.remove(PREF_FP_GUT)
        e.apply()
    }

    /** Kennungen aus AppGallery Connect eingetragen? (app/build.gradle.kts) */
    fun konfiguriert(): Boolean = !BuildConfig.HUAWEI_WATCH_FP.contains("EINTRAGEN")

    fun healthInstalliert(ctx: Context): Boolean = try {
        ctx.packageManager.getPackageInfo(HEALTH, 0); true
    } catch (_: Exception) { false }

    private fun prefs(ctx: Context) = ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
    private fun wurzel(ctx: Context) = File(ctx.filesDir, "huawei-sessions").apply { mkdirs() }

    private fun setze(f: (Stand) -> Stand) {
        val alt = _stand.value.fehler
        val neu = f(_stand.value).also { _stand.value = it }.fehler
        if (neu != alt) Protokoll.wechsel("anzeige", if (neu.isEmpty()) "Anzeige: Fehler weg" else "Anzeige: Fehler „$neu“")
    }

    /** Fehler der Wear Engine mit Nummer (WearEngineErrorCode), z. B. „8 Scope unauthorized". */
    private fun wie(e: Exception): String =
        if (e is WearEngineException) "${e.errorCode} ${e.message.orEmpty()}".trim() else Netzfehler.kette(e)

    /** Fuer die Karte: Code 8 (Scope unauthorized) hat einen eigenen Hinweis, alles andere bleibt der Text des SDK. */
    private fun anzeige(wo: String, e: Exception): String =
        if (e is WearEngineException && e.errorCode == 8) "scope" else "$wo: ${e.message ?: e.javaClass.simpleName}".take(120)

    private fun fassung(app: Context, pkg: String): String? =
        runCatching { app.packageManager.getPackageInfo(pkg, 0).versionName ?: "?" }.getOrNull()

    private fun healthProtokoll(app: Context) {
        val v = fassung(app, HEALTH)
        val hms = fassung(app, HMS)
        Protokoll.wechsel("health", (if (v != null) "Health: installiert, Version $v" else "Health: nicht installiert") +
            ", HMS Core ${hms ?: "fehlt"}")
        val marke = android.os.Build.MANUFACTURER.lowercase()
        setze { it.copy(hmsFehlt = hms == null && marke != "huawei" && marke != "honor") }
    }

    /** Beim App-Start: nur wenn der Nutzer die Uhr schon einmal verbunden hat (kein Dialog). */
    fun start(ctx: Context) {
        val app = ctx.applicationContext
        setze { it.copy(konfiguriert = konfiguriert(), healthDa = healthInstalliert(app), offen = offen(app),
            letzteMeldungMs = prefs(app).getLong(PREF_LETZTE, 0L)) }
        healthProtokoll(app)
        teileAufraeumen(app)
        if (prefs(app).getBoolean(PREF_AN, false)) {
            Protokoll.huaweiBenutzt()
            empfangen(app)
        }
        hochladen(app)
    }

    /** Knopf „Verbindung pruefen": alles neu abfragen und Pumpfoil auf der Uhr oeffnen (Ping). */
    fun pruefen(ctx: Context) {
        val app = ctx.applicationContext
        Protokoll.log("Knopf „Verbindung pruefen“ gedrueckt")
        healthProtokoll(app)
        empfangen(app, mitPing = true)
    }

    /**
     * Karte zeigen? Mit Huawei Health oder schon verbunden wie bisher; dazu auf Handys, wo man sie erwartet (HUAWEI/HONOR, aus
     * der AppGallery, Store-Testkonto) — dort sagt sie jetzt, dass Huawei Health fehlt, statt gar nicht dazusein.
     */
    fun karteZeigen(ctx: Context, st: Stand): Boolean = st.healthDa || st.verbunden || Protokoll.testkonto ||
        android.os.Build.MANUFACTURER.lowercase() in setOf("huawei", "honor") || Dienste.quelle(ctx) == "appgallery"

    /** Knopf „HUAWEI-Uhr verbinden": Huawei fragt den Nutzer (Health-Dialog), dann empfangen. */
    fun verbinden(activity: Activity) {
        val app = activity.applicationContext
        Protokoll.log("Knopf „HUAWEI-Uhr verbinden“ gedrueckt")
        Protokoll.huaweiBenutzt()
        healthProtokoll(app)
        setze { it.copy(konfiguriert = konfiguriert(), healthDa = healthInstalliert(app), fehler = "") }
        if (!konfiguriert()) { setze { it.copy(fehler = "config") }; return }
        if (!healthInstalliert(app)) { setze { it.copy(fehler = "health") }; return }
        runCatching {   // nur fuers Protokoll, darf die Anfrage darunter nie verhindern
            HiWear.getDeviceClient(app).hasAvailableDevices()
                .addOnSuccessListener { da -> Protokoll.log("Health meldet eine nutzbare Uhr: ${if (da == true) "ja" else "nein"}") }
                .addOnFailureListener { e -> Protokoll.log("Health, nutzbare Uhr: Fehler ${wie(e)}") }
        }
        try {
            Protokoll.log("Berechtigung: Dialog angefragt")
            setze { it.copy(dialogOffen = true) }
            HiWear.getAuthClient(activity).requestPermission(object : AuthCallback {
                override fun onOk(permissions: Array<out Permission>?) {
                    Protokoll.log("Berechtigung: erteilt")
                    prefs(app).edit().putBoolean(PREF_AN, true).apply()
                    setze { it.copy(berechtigt = true, dialogOffen = false) }
                    empfangen(app, mitPing = true)
                }
                override fun onCancel() {
                    Protokoll.log("Berechtigung: im Dialog abgebrochen oder abgelehnt")
                    setze { it.copy(fehler = "abgelehnt", berechtigt = false, dialogOffen = false) }
                }
            }, Permission.DEVICE_MANAGER).addOnFailureListener { e ->
                Log.e(TAG, "Berechtigung", e)
                Protokoll.log("Berechtigung: Fehler ${wie(e)}")
                setze { it.copy(fehler = anzeige("auth", e), dialogOffen = false) }
            }
        } catch (e: Exception) {
            Log.e(TAG, "verbinden", e)
            Protokoll.log("Berechtigung: Fehler ${wie(e)}")
            setze { it.copy(fehler = anzeige("auth", e), dialogOffen = false) }
        }
    }

    fun trennen(ctx: Context) {
        Protokoll.log("Knopf „Trennen“ gedrueckt")
        prefs(ctx).edit().putBoolean(PREF_AN, false).apply()
        try { empfaenger?.let { HiWear.getP2pClient(ctx).unregisterReceiver(it) } } catch (_: Exception) {}
        empfaenger = null
        setze { it.copy(verbunden = false, uhren = emptyList()) }
    }

    /** Dienst, Berechtigung: nur feststellen und festhalten, aendert nichts am Ablauf. */
    private var dienst: WearEngineClient? = null
    private fun dienstBeobachten(app: Context) {
        if (dienst == null) runCatching {
            dienst = HiWear.getWearEngineClient(app, object : ServiceConnectionListener {
                override fun onServiceConnect() { Protokoll.log("Dienst: verbunden") }
                override fun onServiceDisconnect() { Protokoll.log("Dienst: getrennt") }
            }).also { c ->
                c.registerServiceConnectionListener().addOnFailureListener { e -> Protokoll.wechsel("dienst", "Dienst: Fehler ${wie(e)}") }
                c.serviceApiLevel
                    .addOnSuccessListener { n -> Protokoll.wechsel("dienst", "Dienst: verbunden, Wear-Engine-Stufe $n") }
                    .addOnFailureListener { e -> Protokoll.wechsel("dienst", "Dienst: Fehler ${wie(e)}") }
            }
        }.onFailure { Protokoll.wechsel("dienst", "Dienst: Fehler ${Netzfehler.kette(it)}") }
        runCatching {
            HiWear.getAuthClient(app).checkPermission(Permission.DEVICE_MANAGER)
                .addOnSuccessListener { ok ->
                    Protokoll.wechsel("recht", if (ok == true) "Berechtigung: erteilt" else "Berechtigung: fehlt (in Huawei Health entzogen?)")
                    setze { it.copy(berechtigt = ok == true) }
                }
                .addOnFailureListener { e -> Protokoll.wechsel("recht", "Berechtigung: Fehler ${wie(e)}") }
        }
    }

    /** Empfaenger fuer jede gekoppelte Uhr anmelden. [mitPing]: der Mensch schaut gerade zu, dann auch die Uhren-App anrufen. */
    private fun empfangen(app: Context, mitPing: Boolean = false) {
        if (!konfiguriert()) { setze { it.copy(fehler = "config") }; return }
        dienstBeobachten(app)
        fpHolen(app) { empfangen(app) }
        try {
            val p2p = HiWear.getP2pClient(app)
            p2p.setPeerPkgName(BuildConfig.HUAWEI_WATCH_PKG)
            val r = empfaenger ?: Receiver { msg -> nachricht(app, msg) }.also { empfaenger = it }
            HiWear.getDeviceClient(app).bondedDevices
                .addOnSuccessListener { liste: List<Device>? ->
                    val uhren = liste.orEmpty()
                    geraete = uhren
                    Protokoll.wechsel("geraete", "Geraete: ${uhren.size}" + uhren.joinToString("") { d ->
                        " — ${d.name ?: "?"} (${if (d.isConnected) "verbunden" else "nicht verbunden"}, Firmware ${runCatching { d.softwareVersion }.getOrNull() ?: "?"})" })
                    // Je Fingerabdruck einmal anmelden (Lite/JS-FA und ArkTS koennen verschieden
                    // signiert sein). UNGEPRUEFT, ob das SDK den Fingerabdruck bei registerReceiver
                    // uebernimmt — bei EINEM Eintrag aendert sich gegenueber vorher nichts.
                    // Bevorzugter Kandidat ZULETZT: falls das SDK nur die letzte Anmeldung behaelt, gilt der bewaehrte.
                    for (fp in kandidaten(app).reversed()) {
                        p2p.setPeerFingerPrint(fp)
                        val nr = fpName(app, fp)
                        for (d in uhren) {
                            val was = "Empfaenger fuer ${d.name ?: "?"}, $nr:"
                            p2p.registerReceiver(d, r)
                                .addOnSuccessListener { Protokoll.wechsel("empf${d.uuid}$nr", "$was angemeldet") }
                                .addOnFailureListener { e ->
                                    Log.e(TAG, "registerReceiver ${d.name}", e)
                                    Protokoll.wechsel("empf${d.uuid}$nr", "$was Fehler ${wie(e)}")
                                    setze { it.copy(fehler = anzeige("empfang", e)) }
                                }
                        }
                    }
                    setze { it.copy(verbunden = true, uhren = uhren.map { d -> d.name ?: "?" },
                        uhrVerbunden = uhren.any { d -> d.isConnected },
                        fehler = if (uhren.isEmpty()) "keine-uhr" else "") }
                    for (d in uhren) if (d.isConnected) uhrenAppPruefen(app, d, mitPing)
                }
                .addOnFailureListener { e ->
                    Log.e(TAG, "bondedDevices", e)
                    Protokoll.wechsel("geraete", "Geraete: Fehler ${wie(e)}")
                    setze { it.copy(fehler = anzeige("geraete", e)) }
                }
        } catch (e: Exception) {
            Log.e(TAG, "empfangen", e)
            Protokoll.wechsel("geraete", "Geraete: Fehler ${wie(e)}")
            setze { it.copy(fehler = anzeige("empfang", e)) }
        }
    }

    @Volatile private var gepingt = 0L
    /**
     * Ist unsere App auf der Uhr, in welcher Version, laeuft sie? Der Ping OEFFNET die Uhren-App (Huawei: „Launching the App on
     * the Wearable by Calling the Ping Method") — deshalb nur auf Knopfdruck (Verbinden, Pruefen), nie im Hintergrund.
     */
    private fun uhrenAppPruefen(app: Context, d: Device, mitPing: Boolean) {
        val pkg = BuildConfig.HUAWEI_WATCH_PKG
        val p2p = HiWear.getP2pClient(app)
        runCatching {
            p2p.isAppInstalled(d, pkg).addOnSuccessListener { da ->
                setze { it.copy(uhrenApp = da == true) }
                if (da != true) Protokoll.wechsel("app${d.uuid}", "Uhren-App: nicht installiert auf ${d.name ?: "?"}")
                else p2p.getAppVersion(d, pkg)
                    .addOnSuccessListener { v -> Protokoll.wechsel("app${d.uuid}", "Uhren-App: installiert auf ${d.name ?: "?"}, Version $v") }
                    .addOnFailureListener { e -> Protokoll.wechsel("app${d.uuid}", "Uhren-App: installiert auf ${d.name ?: "?"}, Version unbekannt (${wie(e)})") }
            }.addOnFailureListener { e -> Protokoll.wechsel("app${d.uuid}", "Uhren-App: Fehler ${wie(e)}") }
        }.onFailure { Protokoll.wechsel("app${d.uuid}", "Uhren-App: Fehler ${Netzfehler.kette(it)}") }
        if (!mitPing || System.currentTimeMillis() - gepingt < 5_000) return
        gepingt = System.currentTimeMillis()
        runCatching {
            p2p.ping(d, PingCallback { code ->
                Protokoll.log("Ping: $code ${pingText(code)}")
                setze { it.copy(uhrenAppLaeuft = when (code) { 202, 207 -> true; 200, 201 -> false; else -> null }) }
            }).addOnFailureListener { e -> Protokoll.log("Ping: Fehler ${wie(e)}") }
        }.onFailure { Protokoll.log("Ping: Fehler ${Netzfehler.kette(it)}") }
    }

    internal fun pingText(code: Int): String = when (code) {
        200 -> "Uhren-App nicht vorhanden"
        201 -> "Uhren-App laeuft nicht"
        202 -> "Uhren-App laeuft"
        206 -> "Verbindung zur Uhr gescheitert"
        207 -> "Uhr hat geantwortet"
        else -> "(Bedeutung s. WearEngineErrorCode)"
    }

    // --- Was von der Uhr ankommt ---
    private val reihe = Nachrichtenreihe()
    @Volatile private var reiheWacht = false

    /** Jede Nachricht zaehlt als Lebenszeichen, auch eine unlesbare; ins Protokoll kommt sie zusammengefasst. */
    private fun eingang(app: Context, sorte: String, was: String, laenge: Int, dateiFertig: Boolean) {
        val jetzt = System.currentTimeMillis()
        val p = prefs(app)
        if (p.getLong(PREF_ERSTE, 0L) == 0L) {
            p.edit().putLong(PREF_ERSTE, jetzt).apply()
            Protokoll.log("Empfang: ALLERERSTE Nachricht einer Uhr auf diesem Handy")
        }
        if (jetzt - p.getLong(PREF_LETZTE, 0L) > 5_000) p.edit().putLong(PREF_LETZTE, jetzt).apply()
        setze { it.copy(letzteMeldungMs = jetzt) }
        reihe.dazu(sorte, was, laenge, dateiFertig, jetzt).forEach { Protokoll.log(it) }
        if (!reiheWacht) {
            reiheWacht = true
            scope.launch {
                do { delay(5_000) } while (!reihe.ruht(System.currentTimeMillis()))
                reiheWacht = false
                reihe.schluss()?.let { Protokoll.log(it) }
            }
        }
    }

    /** „Uhr meldet sich" + erste/letzte Meldung je Modell. */
    private fun uhrGemeldet(app: Context, modell: String, version: String) {
        val p = prefs(app)
        val alle = runCatching { JSONObject(p.getString(PREF_MODELLE, null) ?: "{}") }.getOrDefault(JSONObject())
        val jetzt = System.currentTimeMillis()
        val m = alle.optJSONObject(modell)
        val vorher = if (m == null) "zum ersten Mal" else "zuletzt vor ${(jetzt - m.optLong("letzte")) / 60_000} min"
        alle.put(modell, (m ?: JSONObject().put("erste", jetzt)).put("letzte", jetzt).put("version", version))
        p.edit().putString(PREF_MODELLE, alle.toString()).apply()
        Protokoll.log("Uhr meldet sich: $modell, App ${version.ifBlank { "?" }} ($vorher)")
    }

    /** Sorte und Bezeichnung eines Teils fuers Protokoll — ohne die Session-Kennung. */
    internal fun teilText(t: Teil): Pair<String, String> {
        val (sorte, art) = when {
            t.datei == HALLO -> "Hallo" to "Hallo"
            UHRLOG.matches(t.datei) -> "Protokoll" to "Protokoll der Uhr"
            t.datei.startsWith("m_") -> "Aufnahme" to "Beginn"
            t.datei.startsWith("e_") -> "Aufnahme" to "Ende"
            else -> "Aufnahme" to "Block"
        }
        return sorte to "$art Teil ${t.nr + 1}/${t.anzahl}, noch ${t.rest} Dateien auf der Uhr"
    }

    /**
     * Die Uhr schickt NACHRICHTEN in Teilen (watch-huawei/common/kern.js `teile`): das iOS-SDK
     * von Wear Engine kann keine Dateien, und so ist es fuer beide Handys derselbe Weg. Eine
     * Datei (Wear-Engine-Dateiversand) wird trotzdem angenommen.
     */
    private fun nachricht(app: Context, msg: Message) {
        scope.launch {
            val fertig = try {
                when (msg.type) {
                    Message.MESSAGE_TYPE_DATA -> teilAnnehmen(app, String(msg.data ?: return@launch, Charsets.UTF_8))
                    Message.MESSAGE_TYPE_FILE -> msg.file?.let { f ->
                        eingang(app, "Datei", "als Datei", f.length().toInt(), true)
                        if (f.length() in 1..MAX_DATEI) ablegen(app, f.name, f.readText()) else false
                    } ?: false
                    else -> { eingang(app, "unlesbar", "Nachrichtenart ${msg.type}", 0, false); false }
                }
            } catch (e: Exception) {
                Log.e(TAG, "nachricht", e)
                Protokoll.log("Empfang: Fehler beim Ablegen, ${Netzfehler.kette(e)}")
                setze { it.copy(fehler = "datei: ${e.message ?: ""}".take(120)) }
                false
            }
            setze { it.copy(empfangen = it.empfangen + 1, offen = offen(app)) }
            if (fertig) hochladen(app)
        }
    }

    /** Ein Teil `PF1|<datei>|<nr>|<anzahl>|<rest>|<inhalt>` (rest: s. watch-huawei/common/kern.js `teile`). */
    internal data class Teil(val datei: String, val nr: Int, val anzahl: Int, val rest: Int, val inhalt: String)

    /** Nur das erwartete Format, nur bekannte Dateinamen, vernuenftige Groessen — sonst null. */
    internal fun teilLesen(text: String): Teil? {
        if (!text.startsWith("PF1|")) return null
        val f = text.split('|', limit = 6)
        if (f.size < 6) return null
        val nr = f[2].toIntOrNull() ?: return null
        val n = f[3].toIntOrNull() ?: return null
        val rest = f[4].toIntOrNull() ?: return null
        if (n !in 1..20000 || nr !in 0 until n || rest !in 1..1_000_000 || f[5].length > 1000) return null
        if (zielName(f[1]) == null && f[1] != HALLO && !UHRLOG.matches(f[1])) return null
        return Teil(f[1], nr, n, rest, f[5])
    }

    /**
     * Fortschritt Uhr -> Handy aus dem `rest` der Teile. Eine „Ladung" beginnt, wenn nach einer
     * leeren Uhr wieder etwas kommt, und endet, wenn die letzte Datei (rest 1) vollstaendig ist.
     * Waehrend einer Aufnahme kommen die Chunks einzeln; dann zeigt der Balken kurz 0/1 -> 1/1.
     */
    internal class Empfang {
        var fertig = 0; private set
        var rest = 0; private set
        private var teilAnteil = 0.0
        var letzteMs = 0L; private set
        val gesamt: Int get() = fertig + rest
        fun teil(nr: Int, anzahl: Int, restUhr: Int, dateiFertig: Boolean, jetzt: Long) {
            if (rest == 0) fertig = 0   // neue Ladung
            letzteMs = jetzt
            if (dateiFertig) { fertig++; rest = restUhr - 1; teilAnteil = 0.0 }
            else { rest = restUhr; teilAnteil = (nr + 1).toDouble() / anzahl }
        }
        fun anteil(): Float = if (gesamt == 0) 0f else ((fertig + teilAnteil) / gesamt).toFloat().coerceIn(0f, 1f)
    }

    internal fun istUhrLog(datei: String): Boolean = UHRLOG.matches(datei)

    private suspend fun teilAnnehmen(app: Context, text: String): Boolean {
        val t = teilLesen(text)
        if (t == null) { eingang(app, "unlesbar", "beginnt mit „${text.take(4)}“", text.length, false); return false }
        val ganz: String? = ablage.withLock { teilSpeichern(File(app.filesDir, "huawei-teile"), t) }
        teilText(t).let { (sorte, was) -> eingang(app, sorte, was, t.inhalt.length, ganz != null) }
        if (t.datei == HALLO) {   // kein Aufnahme-Teil: zaehlt nicht im Balken, wird beantwortet
            if (ganz != null) hallo(app, ganz)
            return false
        }
        if (istUhrLog(t.datei)) {   // Protokoll der Uhr: ebenso kein Aufnahme-Teil
            if (ganz != null) Protokoll.vonDerUhr(JSONObject(ganz).optJSONArray("log"))
            return false
        }
        synchronized(empfang) {
            empfang.teil(t.nr, t.anzahl, t.rest, ganz != null, System.currentTimeMillis())
            setze { it.copy(empfFertig = empfang.fertig, empfGesamt = empfang.gesamt,
                empfAnteil = empfang.anteil(), empfLetzteMs = empfang.letzteMs) }
        }
        return ganz != null && ablegen(app, t.datei, ganz)
    }

    /**
     * Die Uhr hat sich gemeldet (Modell + Version): mit IHREM Token (dasselbe wie fuer ihre Uploads,
     * Label = Modell) die Konfiguration holen und die Datenseiten zurueckschicken. Nebenbei landet so
     * die App-Version der Uhr am Server (`/devices/config?v=`), wie bei den anderen Uhren.
     */
    /**
     * Einen Teil ablegen; sind alle Teile der Datei da, die ganze Datei zurueck (und die Teile weg).
     * Doppelt geschickte Teile ueberschreiben nur. Ohne Context, damit der Ende-zu-Ende-Test
     * (HuaweiBrueckeE2ETest) genau diesen Code mit einem Testordner faehrt.
     */
    internal fun teilSpeichern(basis: File, t: Teil): String? {
        val dir = File(basis.apply { mkdirs() }, t.datei).apply { mkdirs() }
        File(dir, t.nr.toString()).writeText(t.inhalt)   // doppelt geschickt -> ueberschreibt nur
        if ((dir.listFiles()?.size ?: 0) < t.anzahl) return null
        return (0 until t.anzahl).joinToString("") { File(dir, it.toString()).readText() }
            .also { dir.deleteRecursively() }
    }

    private suspend fun hallo(app: Context, text: String) {
        try {
            val h = JSONObject(text)
            val label = h.optString("device_model", "HUAWEI").ifBlank { "HUAWEI" }
            uhrGemeldet(app, label, h.optString("app_version", ""))
            val tok = token(app, label)
            if (tok == null) { Protokoll.log("Konfig an Uhr: Fehler, kein Geraete-Token (nicht angemeldet oder Server nicht erreicht)"); return }
            val v = java.net.URLEncoder.encode(h.optString("app_version", ""), "UTF-8")
            val c = URL(Api.BASE + "/api/devices/config?p=huawei&sp=1&v=" + v).openConnection() as HttpURLConnection
            val roh = try {
                c.connectTimeout = 15000; c.readTimeout = 30000
                c.setRequestProperty("X-Device-Token", tok)
                if (c.responseCode !in 200..299) {
                    Protokoll.log("Konfig an Uhr: Fehler, Server antwortet HTTP ${c.responseCode}")
                    setze { it.copy(fehler = "konfig ${c.responseCode}") }; return
                }
                c.inputStream.bufferedReader().use { it.readText() }
            } finally { c.disconnect() }
            konfigSenden(app, konfigTeile(konfigFuerUhr(roh)))
        } catch (e: Exception) {
            Log.e(TAG, "hallo", e)
            Protokoll.log("Konfig an Uhr: Fehler ${Netzfehler.kette(e)}")
            setze { it.copy(fehler = "konfig: ${e.message ?: e.javaClass.simpleName}".take(120)) }
        }
    }

    /** Nur die Schluessel der Datenseiten — der volle Config-Block waere ein Vielfaches an Teilen. */
    internal fun konfigFuerUhr(roh: String): String {
        val voll = JSONObject(roh)
        val aus = JSONObject()
        for (k in KONFIG_SCHLUESSEL) if (voll.has(k)) aus.put(k, voll.get(k))
        return aus.toString()
    }

    /** Wie watch-huawei/common/kern.js `teile`: Nicht-ASCII als \uXXXX, <= 800 Zeichen je Teil. */
    internal fun konfigTeile(text: String, max: Int = 800): List<String> {
        val t = buildString { for (ch in text) if (ch.code < 128) append(ch) else append("\\u%04x".format(ch.code)) }
        val n = maxOf(1, (t.length + max - 1) / max)
        return (0 until n).map { i -> "PF1|$KONFIG|$i|$n|1|" + t.substring(i * max, minOf(t.length, (i + 1) * max)) }
    }

    /** Ein Teil senden; Ergebnis-Code (207 = zugestellt), -1 = Fehler, null = Zeitueberschreitung. */
    private suspend fun teilSenden(p2p: com.huawei.wearengine.p2p.P2pClient, uhr: Device, teil: String): Int? {
        val msg = Message.Builder().setPayload(teil.toByteArray(Charsets.US_ASCII)).build()
        return withTimeoutOrNull(30_000) {
            suspendCancellableCoroutine<Int> { weiter ->
                p2p.send(uhr, msg, object : SendCallback {
                    override fun onSendResult(resultCode: Int) { if (weiter.isActive) weiter.resume(resultCode) }
                    override fun onSendProgress(progress: Long) {}
                }).addOnFailureListener { if (weiter.isActive) weiter.resume(-1) }
            }
        }
    }

    private suspend fun geraeteFragen(app: Context): List<Device>? = withTimeoutOrNull(10_000) {
        suspendCancellableCoroutine<List<Device>?> { weiter ->
            HiWear.getDeviceClient(app).bondedDevices
                .addOnSuccessListener { l: List<Device>? -> if (weiter.isActive) weiter.resume(l) }
                .addOnFailureListener { if (weiter.isActive) weiter.resume(null) }
        }
    }

    /**
     * Teile nacheinander an die Uhr. Der ERSTE Teil prueft den Fingerabdruck: wird er nicht zugestellt, kommt der naechste
     * Kandidat dran — jeweils mit FRISCHEM P2P-Client (falls ein Fehlversuch den alten „beschaedigt"). Was geht, wird
     * gemerkt und kuenftig zuerst genommen; was scheitert, rutscht nach hinten. Bricht ein spaeterer Teil ab: Ende (die
     * Uhr fragt halbstuendlich neu).
     */
    private suspend fun konfigSenden(app: Context, teile: List<String>) {
        // Die gemerkte Liste ist von der letzten Rueckkehr in die App; war die Uhr da noch nicht verbunden, neu fragen —
        // sie hat sich ja gerade gemeldet. Vorher blieb die Antwort in dem Fall stumm aus.
        if (geraete.none { it.isConnected }) geraeteFragen(app)?.let { geraete = it }
        val uhr = geraete.firstOrNull { it.isConnected }
        if (uhr == null) { Protokoll.log("Konfig an Uhr: Fehler, Health meldet keine verbundene Uhr"); return }
        if (teile.isEmpty()) return
        val liste = kandidaten(app)
        for ((nr, fp) in liste.withIndex()) {
            val p2p = HiWear.getP2pClient(app)
            p2p.setPeerPkgName(BuildConfig.HUAWEI_WATCH_PKG)
            p2p.setPeerFingerPrint(fp)
            val code = teilSenden(p2p, uhr, teile[0])
            if (code != 207) {
                Log.w(TAG, "Fingerabdruck-Kandidat ${fingerabdruecke().indexOf(fp) + 1} abgelehnt: ${code ?: "timeout"}")
                Protokoll.log("Konfig an Uhr: Fehler ${code ?: "Zeitueberschreitung"} mit ${fpName(app, fp)}")
                merkeAbgelehnt(app, fp)
                setze { it.copy(fehler = "konfig senden ${code ?: "timeout"} (fp ${nr + 1}/${liste.size})") }
                continue
            }
            merkeGut(app, fp)
            Log.i(TAG, "Fingerabdruck-Kandidat ${fingerabdruecke().indexOf(fp) + 1} angenommen")
            for (teil in teile.drop(1)) {
                val c = teilSenden(p2p, uhr, teil)
                if (c != 207) {
                    Protokoll.log("Konfig an Uhr: Fehler ${c ?: "Zeitueberschreitung"} mitten in ${teile.size} Teilen")
                    setze { it.copy(fehler = "konfig senden ${c ?: "timeout"}") }
                    return
                }
            }
            Protokoll.log("Konfig an Uhr: 207 zugestellt, ${teile.size} Teile, ${fpName(app, fp)}")
            setze { it.copy(fehler = "") }
            return
        }
    }

    /**
     * Reste unvollstaendiger Dateien wegraeumen. Geht die Quittung eines LETZTEN Teils verloren,
     * schickt die Uhr ihn noch einmal — die Datei ist dann laengst zusammengesetzt, und der
     * einzelne Teil bliebe sonst fuer immer liegen. Eine Woche Ruhe reicht als Beleg.
     */
    private fun teileAufraeumen(app: Context) {
        val grenze = System.currentTimeMillis() - 7L * 24 * 3600 * 1000
        File(app.filesDir, "huawei-teile").listFiles()?.forEach { d ->
            if (d.isDirectory && d.lastModified() < grenze) d.deleteRecursively()
        }
    }

    /**
     * Eine Datei der Uhr ablegen. Rein nach Namen und Inhalt geprueft — nichts von der Uhr darf
     * ausserhalb des eigenen Ordners schreiben. true = eine Session ist vollstaendig.
     */
    internal suspend fun ablegen(app: Context, name: String, text: String): Boolean =
        ablage.withLock { ablegenIn(wurzel(app), name, text) }

    /** Wie [ablegen], ohne Context (Ende-zu-Ende-Test). */
    internal fun ablegenIn(wurzel: File, name: String, text: String): Boolean {
        if (text.isEmpty() || text.length > MAX_DATEI) return false
        JSONObject(text)   // muss gueltiges JSON sein, sonst Exception
        val (id, ziel) = zielName(name) ?: return false
        File(File(wurzel, id).apply { mkdirs() }, ziel).writeText(text)
        return ziel == "complete.json"
    }

    /** Dateiname der Uhr -> (Session-ID, Name in der Ablage), sonst null. */
    internal fun zielName(name: String): Pair<String, String>? {
        val basis = name.substringAfterLast('/')
        META.matchEntire(basis)?.let { return it.groupValues[1] to "meta.json" }
        ENDE.matchEntire(basis)?.let { return it.groupValues[1] to "complete.json" }
        CHUNK.matchEntire(basis)?.let {
            return it.groupValues[1] to "chunk-%06d.json".format(it.groupValues[2].toInt())
        }
        return null
    }

    private fun offen(app: Context): Int =
        wurzel(app).listFiles()?.count { it.isDirectory && File(it, "complete.json").exists() } ?: 0

    /** Ein Token je Uhr (Label = Modell), einmal gemintet und gemerkt. */
    private suspend fun token(app: Context, label: String): String? {
        val key = "huawei_token_" + label.hashCode()
        prefs(app).getString(key, null)?.let { return it }
        return try {
            Api.mintDeviceToken(label.take(60)).also { prefs(app).edit().putString(key, it).apply() }
        } catch (e: Exception) { Log.e(TAG, "mint", e); Protokoll.log("Geraete-Token holen: Fehler ${Netzfehler.kette(e)}"); null }
    }

    /** Vollstaendige Sessions hochladen (Sammel-Upload, 30 Chunks je Anfrage). */
    fun hochladen(ctx: Context) {
        val app = ctx.applicationContext
        if (hochladen) return
        hochladen = true
        scope.launch {
            try {
                val dirs = wurzel(app).listFiles()?.filter {
                    it.isDirectory && ID.matches(it.name) &&
                        File(it, "meta.json").exists() && File(it, "complete.json").exists()
                }.orEmpty()
                val gesamt = dirs.sumOf { d -> d.listFiles()?.count { it.name.startsWith("chunk-") } ?: 0 }
                setze { it.copy(laedt = dirs.isNotEmpty(), hochFertig = 0, hochGesamt = gesamt,
                    fehler = if (it.fehler.startsWith("upload")) "" else it.fehler) }
                if (dirs.isNotEmpty()) Protokoll.log("Upload: ${dirs.size} Aufnahmen mit $gesamt Bloecken")
                for (dir in dirs) {
                    try { session(app, dir); if (!dir.exists()) Protokoll.log("Upload: Aufnahme vollstaendig beim Server") } catch (e: IngestException) {
                        Log.e(TAG, "upload ${dir.name}: ${e.status}", e)
                        if (e.status == 401) {   // Token serverseitig ungueltig -> beim naechsten Mal neu minten
                            val alt = prefs(app).all.keys.filter { it.startsWith("huawei_token_") }
                            prefs(app).edit().apply { alt.forEach { remove(it) } }.apply()
                        }
                        Protokoll.log("Upload: Fehler HTTP ${e.status}")
                        setze { it.copy(fehler = "upload ${e.status}") }
                    } catch (e: Exception) {
                        Protokoll.log("Upload: Fehler ${Netzfehler.kette(e)}")
                        Log.e(TAG, "upload ${dir.name}", e)
                        setze { it.copy(fehler = "upload") }
                    }
                }
            } finally {
                hochladen = false
                setze { it.copy(laedt = false, offen = offen(app)) }
            }
        }
    }

    /** Was eine abgelegte Session hochladen wuerde: Meta (mit expected_chunks), Chunks, Ende. */
    internal data class Upload(val meta: JSONObject, val chunks: List<JSONObject>, val complete: JSONObject)

    internal fun uploadVon(dir: File): Upload {
        val meta = JSONObject(File(dir, "meta.json").readText())
        val chunks = dir.listFiles()?.filter { it.name.startsWith("chunk-") }?.sortedBy { it.name }.orEmpty()
            .map { JSONObject(it.readText()) }
        meta.put("expected_chunks", chunks.size)
        return Upload(meta, chunks, JSONObject(File(dir, "complete.json").readText()))
    }

    /** Reihenfolge der Chunk-Uploads: GPS zuerst (wie der Handy-Recorder) — bricht der Upload ab, ist die Spur schon vollstaendig. */
    internal fun uploadReihenfolge(chunks: List<JSONObject>, schonDa: Set<Int>): List<JSONObject> =
        chunks.filter { it.optInt("index", -1) !in schonDa }.sortedBy { if (it.optString("kind") == "gps") 0 else 1 }

    private suspend fun session(app: Context, dir: File) {
        val up = uploadVon(dir)
        val meta = up.meta
        val id = meta.optString("session_uuid")
        if (id != dir.name) { dir.deleteRecursively(); return }   // passt nicht zusammen -> nie hochladen
        val tok = token(app, meta.optString("device_model", "HUAWEI").ifBlank { "HUAWEI" }) ?: return
        val chunks = up.chunks
        val res = JSONObject(Ingest.post("/api/ingest/session", meta.toString(), tok))
        val da = HashSet<Int>()
        res.optJSONArray("received_chunks")?.let { a -> for (i in 0 until a.length()) da.add(a.getInt(i)) }
        val offen = uploadReihenfolge(chunks, da)
        // Was der Server schon hat (abgebrochener Upload), zaehlt gleich als erledigt.
        setze { it.copy(hochFertig = it.hochFertig + (chunks.size - offen.size)) }
        for (paket in offen.chunked(30)) {
            val body = JSONObject().put("chunks", JSONArray(paket)).toString()
            val r = JSONObject(Ingest.post("/api/ingest/session/$id/chunks", body, tok))
            val ok = r.optJSONArray("received")
            val n = ok?.length() ?: 0
            if (n < paket.size) throw IngestException(500, "nur $n von ${paket.size} quittiert")
            setze { it.copy(hochFertig = it.hochFertig + paket.size) }
        }
        Ingest.post("/api/ingest/session/$id/complete", up.complete.toString(), tok)
        dir.deleteRecursively()   // erst NACH /complete
    }
}
