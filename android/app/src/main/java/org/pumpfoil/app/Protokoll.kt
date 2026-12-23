package org.pumpfoil.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

/**
 * Protokoll zur Fehlersuche an der HUAWEI-Strecke Uhr -> Handy -> Server (Jan, 23.12.2026: „ich will genau wissen, ob die
 * Wear Engine irgendwas bekommen hat, ob die Uhr sich da jemals gemeldet hat … uebertragbar sein an unseren Server").
 *
 * GESCHRIEBEN wird nur auf dem Handy ([Ringprotokoll], hoechstens ~2000 Zeilen), ohne E-Mail, Token, Ort oder Inhalt einer
 * Aufnahme. GESCHICKT wird nur von Konten, die eine HUAWEI-Uhr verbinden oder es versucht haben, und von den Store-
 * Testkonten; ohne Anmeldung nur, wenn die eingetippte Adresse ein Store-Testkonto ist. Alle anderen senden nichts.
 * Kein Analytics. Server: server/app/protokoll.py, lesen: scripts/huawei-protokoll.py (das wertet die Zeilenanfaenge aus:
 * „Login:", „Health:", „Berechtigung:", „Dienst:", „Geraete:", „Uhren-App:", „Ping:", „Empfang:", „Uhr meldet sich:",
 * „Konfig an Uhr:", „Upload:" — hier geaendert heisst dort mitgeaendert).
 *
 * Nichts hier darf die App stoeren: eigener Faden, jeder Fehler wird geschluckt, gesendet wird gebuendelt.
 */
object Protokoll {
    private const val TAG = "Protokoll"
    private const val PAKET = 150                    // Zeilen je Anfrage (Server: hoechstens 200)
    private const val P_BIS = "protokoll_bis"
    private const val P_KENNUNG = "protokoll_kennung"
    private const val P_VORAB = "protokoll_vorab"    // Adresse des Store-Testkontos, solange die Anmeldung nicht klappt
    private const val P_AN = "protokoll_an_"
    private val WARTEN_MS = longArrayOf(30_000, 120_000, 600_000, 1_800_000)
    /** Store-Testkonten, wie server/app/protokoll.py. */
    private val TESTKONTO = Regex("^[a-z0-9.]+-tester@(pumpfoil\\.org|kechel\\.de)$")

    private val faden = Executors.newSingleThreadExecutor { r ->
        Thread(r, "protokoll").apply { isDaemon = true; priority = Thread.MIN_PRIORITY }
    }.asCoroutineDispatcher()
    private val scope = CoroutineScope(SupervisorJob() + faden)
    private val netz = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val sendet = Mutex()
    @Volatile private var app: Context? = null
    private var ring: Ringprotokoll? = null          // nur im eigenen Faden
    private val letzter = ConcurrentHashMap<String, String>()
    private var auftrag: Job? = null
    private var auftragUm = Long.MAX_VALUE

    private fun prefs(c: Context) = c.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
    internal fun istTestadresse(mail: String?): Boolean = TESTKONTO.matches(mail.orEmpty().trim().lowercase())

    /** Beim App-Start (mehrfach erlaubt). */
    fun start(ctx: Context) {
        if (app != null) return
        val c = ctx.applicationContext
        app = c
        scope.launch {   // Google-Dienste-Pruefung nicht im Hauptfaden
            val text = runCatching {
                "App: ${BuildConfig.VERSION_NAME}, ${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}, " +
                    "aus ${Dienste.quelle(c)}, Signatur ${signatur(c)}, Google-Dienste ${if (Dienste.google(c)) "ja" else "nein"}"
            }.getOrDefault("App: ${BuildConfig.VERSION_NAME}")
            log(text)
        }
    }

    /** Anfang des SHA-256 der EIGENEN Signatur: Play, AppGallery und direkte APK sind verschieden signiert, und die Uhr nimmt nur, was sie kennt. */
    private fun signatur(c: Context): String = runCatching {
        val pm = c.packageManager
        val roh = if (Build.VERSION.SDK_INT >= 28)
            pm.getPackageInfo(c.packageName, android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES).signingInfo!!.apkContentsSigners[0]
        else @Suppress("DEPRECATION", "PackageManagerGetSignatures")
            pm.getPackageInfo(c.packageName, android.content.pm.PackageManager.GET_SIGNATURES).signatures!![0]
        java.security.MessageDigest.getInstance("SHA-256").digest(roh.toByteArray()).take(4).joinToString("") { "%02X".format(it) }
    }.getOrDefault("unbekannt")

    fun log(text: String) = zeile("handy", System.currentTimeMillis(), text)

    /** Nur protokollieren, wenn sich der Text zu diesem Schluessel geaendert hat (Zustaende, die oft abgefragt werden). */
    fun wechsel(schluessel: String, text: String) { if (letzter.put(schluessel, text) != text) log(text) }

    private fun zeile(q: String, t: Long, text: String) {
        val c = app ?: return
        val konto = konto()
        scope.launch {
            runCatching {
                val r = ringVon(c)
                if (q != "uhr" || !r.kennt(t, q, text)) r.dazu(t, konto, q, text)
            }
        }
        anstossen(20_000)
    }

    private fun ringVon(c: Context): Ringprotokoll =
        ring ?: Ringprotokoll(File(c.filesDir, "protokoll/ring.txt")).also { ring = it }

    /** Protokolldatei der Uhr (`l_<Sekunden>.json`): Eintraege „<Unix-Sekunden> <Text>". Was schon dasteht, faellt weg. */
    fun vonDerUhr(eintraege: JSONArray?) {
        for ((t, text) in uhrZeilen(eintraege)) zeile("uhr", t, text)
        anstossen(2_000)
    }

    internal fun uhrZeilen(a: JSONArray?): List<Pair<Long, String>> {
        if (a == null) return emptyList()
        return (maxOf(0, a.length() - 300) until a.length()).mapNotNull { i ->
            val s = a.optString(i).trim()
            val sek = s.substringBefore(' ').toLongOrNull()
            when {
                s.isEmpty() -> null
                sek == null || sek !in 1L..100_000_000_000L -> 0L to s   // ohne lesbare Zeit: der Server setzt seine eigene
                else -> sek * 1000 to s.substringAfter(' ', "").trim()
            }
        }
    }

    // --- Wer sendet ------------------------------------------------------------------------------------------------

    @Volatile private var kontoMerk: Pair<String?, String> = null to ""
    /** Konto-Nummer aus dem Anmelde-Token ("" = nicht angemeldet) — trennt die Zeilen bei einem Kontowechsel. */
    private fun konto(): String {
        val t = Api.token
        kontoMerk.let { if (it.first == t) return it.second }
        return kontoAus(t).also { kontoMerk = t to it }
    }
    internal fun kontoAus(token: String?): String = runCatching {
        JSONObject(String(java.util.Base64.getUrlDecoder().decode(token!!.split('.')[1]), Charsets.UTF_8)).get("sub").toString().take(20)
    }.getOrDefault("")

    /** Dieses Konto benutzt die HUAWEI-Verbindung (oder hat es versucht): ab jetzt darf gesendet werden. */
    fun huaweiBenutzt() {
        val c = app ?: return
        val k = konto()
        if (k.isNotEmpty() && !prefs(c).getBoolean(P_AN + k, false)) prefs(c).edit().putBoolean(P_AN + k, true).apply()
        anstossen(5_000)
    }

    /** Adresse des angemeldeten Kontos bekannt (Profil geladen): Store-Testkonten senden immer. */
    fun angemeldet(mail: String?) {
        testkonto = istTestadresse(mail)
        if (testkonto) huaweiBenutzt()
    }
    @Volatile var testkonto = false; private set

    // --- Anmeldung -------------------------------------------------------------------------------------------------

    /**
     * Eine Anmeldung mit Protokoll und EINEM automatischen zweiten Versuch, wenn die Verbindung abbrach. [mail] entscheidet
     * nur, ob ohne Anmeldung gesendet werden darf; sie steht nie im Protokoll. [nurVorher]: Konto anlegen — nur
     * wiederholen, wenn die Anfrage sicher nicht ankam.
     */
    internal suspend fun <T> anmeldung(art: String, mail: String?, nurVorher: Boolean = false, f: () -> T): T {
        val c = app
        testkonto = istTestadresse(mail)
        if (c != null && testkonto) prefs(c).edit().putString(P_VORAB, mail!!.trim().lowercase()).apply()
        var versuch = 1
        while (true) {
            val seit = System.currentTimeMillis()
            log("Login: beginnt ($art, Versuch $versuch), ${netzArt()}")
            try {
                val r = f()
                log("Login: ok nach ${System.currentTimeMillis() - seit} ms")
                return r
            } catch (e: Exception) {
                val dauer = System.currentTimeMillis() - seit
                val n = Netzfehler.von(e)
                log(when {
                    e is ApiFehler -> "Login: abgelehnt, HTTP ${e.status} nach $dauer ms"
                    n != null -> "Login: Netzfehler in Phase ${n.phase.kurz}${if (n.zeit) " (Zeitueberschreitung)" else ""} nach $dauer ms: ${n.kette}"
                    else -> "Login: Fehler nach $dauer ms: ${Netzfehler.kette(e)}"
                })
                anstossen(3_000)
                if (versuch >= 2 || n == null || !n.abgebrochen || (nurVorher && !n.vorDerAnfrage)) throw e
                versuch++
                delay(1000)
            }
        }
    }

    /** Nach dem Speichern des Tokens: war es ein Store-Testkonto, darf dieses Konto ab jetzt senden. */
    fun nachAnmeldung() {
        val c = app ?: return
        prefs(c).edit().remove(P_VORAB).apply()
        if (testkonto) huaweiBenutzt() else anstossen(5_000)
    }

    private fun netzArt(): String = runCatching {
        val cm = app!!.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val k = cm.getNetworkCapabilities(cm.activeNetwork ?: return "kein Netz") ?: return "kein Netz"
        listOfNotNull(
            when {
                k.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "WLAN"
                k.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Mobilfunk"
                else -> "anderes Netz"
            },
            "VPN".takeIf { k.hasTransport(NetworkCapabilities.TRANSPORT_VPN) },
            "Internet laut Android ungeprueft".takeIf { !k.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) },
            "WLAN-Anmeldeseite offen".takeIf { k.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL) },
        ).joinToString(", ")
    }.getOrDefault("Netz unbekannt")

    // --- Senden ----------------------------------------------------------------------------------------------------

    /** In [ms] senden; ein frueherer Termin gewinnt, ein spaeterer aendert nichts. */
    @Synchronized private fun anstossen(ms: Long) {
        if (app == null) return
        val um = System.currentTimeMillis() + ms
        if (auftrag?.isActive == true && auftragUm <= um) return
        auftrag?.cancel()
        auftragUm = um
        auftrag = netz.launch {
            delay(ms)
            netz.launch { mitWiederholung() }   // eigenstaendig: ein neuer Termin bricht ein laufendes Senden nicht ab
        }
    }

    private suspend fun mitWiederholung() {
        if (!sendet.tryLock()) return   // laeuft schon; allesSenden nimmt Neues mit
        try {
            for (warten in longArrayOf(0) + WARTEN_MS) {
                delay(warten)
                if (runCatching { allesSenden() }.getOrDefault(false)) return
            }
        } finally { sendet.unlock() }   // aufgegeben bis zum naechsten Eintrag oder App-Start; die Zeilen liegen im Ring
    }

    /** true = fertig (oder nichts zu tun), false = spaeter noch einmal. */
    private suspend fun allesSenden(): Boolean {
        val c = app ?: return true
        val p = prefs(c)
        while (true) {
            val konto = konto()
            val token = Api.token
            val vorab = p.getString(P_VORAB, null)?.takeIf { konto.isEmpty() && istTestadresse(it) }
            if (konto.isEmpty() && vorab == null) return true
            if (konto.isNotEmpty() && !p.getBoolean(P_AN + konto, false)) return true
            val paket = withContext(faden) { ringVon(c).offen(konto, p.getLong(P_BIS, 0), PAKET) }
            if (paket.isEmpty()) return true
            val body = JSONObject().put("kennung", kennung(c)).put("app", BuildConfig.VERSION_NAME)
                .put("zeilen", JSONArray(paket.map { JSONObject().put("n", it.n).put("t", it.t).put("q", it.q).put("x", it.text) }))
            if (vorab != null) body.put("email", vorab)
            val code = post(if (vorab != null) "/api/protokoll/vorab" else "/api/protokoll", body.toString(), token.takeIf { vorab == null })
            // 401/404/429/5xx: spaeter. Andere 4xx: dieses Paket nimmt der Server nie — ueberspringen.
            if (code == 401 || code == 404 || code == 429 || code >= 500) return false
            p.edit().putLong(P_BIS, paket.last().n).apply()
        }
    }

    /** Zufaellig je Installation, nur um doppelt Geschicktes zu erkennen. */
    private fun kennung(c: Context): String = prefs(c).getString(P_KENNUNG, null)
        ?: java.util.UUID.randomUUID().toString().replace("-", "").take(16).also { prefs(c).edit().putString(P_KENNUNG, it).apply() }

    /** Bewusst nicht ueber Api.http: ein 401 hier darf niemanden abmelden, ein Fehler nicht auf die lesende Kopie umschalten. */
    private fun post(pfad: String, body: String, token: String?): Int {
        val conn = URL(Api.BASE + pfad).openConnection() as HttpURLConnection
        return try {
            conn.requestMethod = "POST"; conn.connectTimeout = 15000; conn.readTimeout = 30000; conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            conn.setRequestProperty("X-Pumpfoil-Client", Api.CLIENT_ID)
            conn.setRequestProperty("X-Foil-Sichtbar", "0")
            token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
            conn.outputStream.use { it.write(body.toByteArray()) }
            conn.responseCode
        } catch (e: Exception) { Log.i(TAG, "senden: ${e.javaClass.simpleName}"); throw e } finally { conn.disconnect() }
    }
}
