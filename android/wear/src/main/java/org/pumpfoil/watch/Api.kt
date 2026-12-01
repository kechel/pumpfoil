package org.pumpfoil.watch

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

// HTTP-Fehler mit Status -> Aufrufer kann 401 (ungültiges Token) gezielt behandeln.
class ApiException(val status: Int, message: String) : RuntimeException(message)

// Server-Anbindung: Pairing + Raw-Ingest-Contract (docs/ingest-contract.md).
object Api {
    @Volatile var baseUrl = "https://pumpfoil.org"
    @Volatile var deviceToken: String? = null
    // Fuer den Ersatz-Server (Fehlschlag-Serie + Liste in SharedPreferences); gesetzt in load().
    @Volatile private var appCtx: Context? = null

    fun load(ctx: Context) {
        appCtx = ctx.applicationContext
        val p = ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
        deviceToken = p.getString("deviceToken", null)
        baseUrl = p.getString("baseUrl", baseUrl) ?: baseUrl
    }

    fun saveToken(ctx: Context, token: String) {
        appCtx = ctx.applicationContext
        if (token != deviceToken) ErsatzServer.vergessen(ctx)   // Ersatz-Liste gehoerte zur alten Kopplung
        deviceToken = token
        ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
            .edit().putString("deviceToken", token)
            // Ein neu gespeichertes Token beendet die Anforderung ans Phone (WearLink.wantToken).
            // Sonst bliebe das Flag stehen und der naechste Push duerfte ein frisch getipptes
            // Code-Pairing doch wieder ueberschreiben — genau der Fehler, gegen den die Sperre
            // in WearPairingService gebaut ist. Einziger Trichter fuer Token-Wechsel: hier.
            .putBoolean("wantToken", false).apply()
    }

    suspend fun pair(code: String, label: String): String = withContext(Dispatchers.IO) {
        val body = JSONObject().put("code", code).put("label", label)
        val res = post("/api/devices/pair", body, auth = false)
        res.getString("device_token")
    }

    // Reverse-Pairing: die Uhr erzeugt einen Code, der Nutzer trägt ihn auf der
    // Web-App ein (Code an der Uhr tippen wäre umständlich). Rückgabe: code + claim_token.
    // label mitschicken (Gerätemodell), sonst setzt der Server das Label beim Claim auf den
    // historischen Default „Garmin" — der Admin zeigt das Label bevorzugt an. platform="wear"
    // ist redundant (GET /config meldet es ohnehin), schadet aber nicht und ist ab Claim korrekt.
    suspend fun pairInit(): Pair<String, String> = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("platform", "wear")
            .put("label", android.os.Build.MODEL?.takeIf { it.isNotBlank() } ?: "Wear OS")
        // Schon verbunden (Konto-Wechsel per Code)? Bisheriges Token mitschicken — der Server
        // widerruft es, sobald diese Uhr das neue abholt (wie Garmin 1.0.93, 14.10.2026).
        deviceToken?.takeIf { it.isNotBlank() }?.let { body.put("old_token", it) }
        val res = post("/api/devices/pair-init", body, auth = false)
        res.getString("code") to res.getString("claim_token")
    }

    // Pollt, ob der Code in der Web-App eingelöst wurde -> dann kommt das Device-Token (sonst null).
    suspend fun pairPoll(claimToken: String): String? = withContext(Dispatchers.IO) {
        val res = get("/api/devices/pair-poll?claim_token=$claimToken")
        if (res.isNull("device_token")) null else res.optString("device_token", "").ifEmpty { null }
    }

    // Besteht überhaupt eine Internetverbindung? Sonst Sync überspringen.
    // Bewusst NUR NET_CAPABILITY_INTERNET prüfen, nicht VALIDATED: Emulatoren (und manche
    // echten Netze) bestehen die Captive-Portal-Probe nicht und würden sonst fälschlich
    // als offline gelten. Bei echtem Offline ist activeNetwork null -> false.
    fun isOnline(ctx: Context): Boolean = try {
        val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
        val net = cm?.activeNetwork
        val caps = net?.let { cm.getNetworkCapabilities(it) }
        caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) ?: false
    } catch (_: Exception) {
        // z. B. fehlende ACCESS_NETWORK_STATE-Permission -> nie crashen, als offline werten.
        false
    }

    // version: gemeldete App-Version (für den Update-Hinweis im Web), p=wear als Plattform.
    // version: gemeldete App-Version (fuer den Update-Hinweis), p=wear als Plattform.
    // lay=1 heisst "diese Uhr will eigene Layouts" — auf Wear ohne Speichergrenze, aber der Server
    // nutzt denselben Parameter wie bei Garmin, also schicken wir ihn, wenn der Schalter an ist.
    // `crash=3` meldet, dass die letzte Aufnahme nicht sauber geendet hat — derselbe Parameter,
    // den die Garmin-App seit 1.0.77 nutzt (`devices.py`, Lauf-Canary). Die 3 ist dort die Phase
    // „waehrend der Aufnahme"; eine andere Phase kennen wir auf Wear nicht, unsere Marke liegt
    // ausschliesslich waehrend einer laufenden Aufnahme.
    suspend fun deviceConfig(version: String = "", wantLayouts: Boolean = false,
                             laufAbgebrochen: Boolean = false): JSONObject = withContext(Dispatchers.IO) {
        val v = if (version.isNotEmpty()) "&v=" + java.net.URLEncoder.encode(version, "UTF-8") else ""
        val lay = if (wantLayouts) "&lay=1" else ""
        val crash = if (laufAbgebrochen) "&crash=3" else ""
        // sp=1: diese Uhr kann eine Sportart waehlen -> der Server liefert die Liste `sports` (19.10.2026).
        // fb=1: diese Uhr kennt den Ersatz-Server fuer Uploads -> ggf. Feld `fb`, dauerhaft gemerkt bzw. geloescht,
        // wenn es fehlt (docs/ERSATZ-SERVER.md). Abgerufen bei jedem App-Start und nach jedem fertigen Upload.
        val cfg = get("/api/devices/config?p=wear$v$lay$crash&sp=1&fb=1")
        appCtx?.let { ErsatzServer.merken(it, cfg) }
        cfg
    }

    /** Laeuft der Handy-Recorder desselben Kontos? -> {"phone_rec": {"state": 0|1|2, "ago_min": n}} */
    suspend fun liveStatus(): JSONObject = withContext(Dispatchers.IO) { get("/api/devices/live-status") }

    /** App ohne laufende Aufnahme verlassen -> der Server zaehlt die Uhr nicht mehr als „am Pumpen". */
    suspend fun appClosed() = withContext(Dispatchers.IO) { post("/api/devices/app-closed", JSONObject()) }

    // Erster brauchbarer GPS-Fix im Startbildschirm -> einmal je App-Start an den Server (Jan,
    // 15.10.2026). Der Server merkt sich NUR den Spot im Umkreis von 1 km, nicht die Position; ohne
    // Spot in der Naehe zaehlt man nicht als „gerade am Pumpen". 0 = offen, 1 = unterwegs, 2 = erledigt.
    @Volatile private var posStand = 0
    @Volatile private var posVersuche = 0

    /** Bei jedem App-Start (MainActivity.onCreate) wieder scharf machen. */
    fun positionNeu() { posStand = 0; posVersuche = 0 }

    fun meldePosition(lat: Double, lon: Double) {
        if (posStand != 0 || posVersuche >= 3 || deviceToken.isNullOrBlank()) return
        posStand = 1
        posVersuche++
        kotlinx.coroutines.CoroutineScope(Dispatchers.IO + kotlinx.coroutines.SupervisorJob()).launch {
            posStand = try {
                post("/api/devices/position", JSONObject().put("lat", lat).put("lon", lon)); 2
            } catch (e: ApiException) {
                if (e.status in 400..499) 2 else 0     // Token weg/abgelehnt: nicht wiederholen
            } catch (_: Exception) {
                0                                      // Netz: beim naechsten Fix nochmal
            }
        }
    }

    // Letzte erfolgreiche Config cachen — damit die Uhr offline mit den zuletzt
    // bekannten Einstellungen sofort startklar ist.
    fun cacheConfig(ctx: Context, json: JSONObject) {
        ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
            .edit().putString("configCache", json.toString()).apply()
    }
    fun cachedConfig(ctx: Context): JSONObject? {
        val s = ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
            .getString("configCache", null) ?: return null
        return try { JSONObject(s) } catch (_: Exception) { null }
    }

    suspend fun startSession(body: JSONObject) = withContext(Dispatchers.IO) {
        ingest("/api/ingest/session", body)
    }

    suspend fun uploadChunk(uuid: String, body: JSONObject) = withContext(Dispatchers.IO) {
        ingest("/api/ingest/session/$uuid/chunk", body)
    }

    /**
     * Mehrere Chunks in EINER Anfrage (Server seit 29.09.2026). Die Chunkgroesse stammt aus dem
     * Garmin-BLE-Limit, das Wear OS nicht hat — mit einem Chunk je Anfrage brauchte eine lange
     * Session tausende Anfragen (Session A, Apple Watch: 1848 fuer 2,2 MB, drei Tage). (Fall 2026-09-29-a)
     * Liefert die Indizes, die der Server GESPEICHERT hat — nur die zaehlen als quittiert.
     */
    suspend fun uploadChunks(uuid: String, chunks: List<JSONObject>): Set<Int> = withContext(Dispatchers.IO) {
        val arr = org.json.JSONArray(); chunks.forEach { arr.put(it) }
        val res = ingest("/api/ingest/session/$uuid/chunks", JSONObject().put("chunks", arr))
        val ok = HashSet<Int>()
        res.optJSONArray("received")?.let { a -> for (i in 0 until a.length()) ok.add(a.getInt(i)) }
        ok
    }

    /** Teil-Analyse waehrend die Aufnahme laeuft (Pause). Schliesst die Session NICHT ab. */
    suspend fun analyze(uuid: String) = withContext(Dispatchers.IO) {
        ingest("/api/ingest/session/$uuid/analyze", JSONObject())
    }

    suspend fun complete(uuid: String, endedAt: String, totalChunks: Int,
                         hrSamples: Int? = null, hrSource: String? = null,
                         pauses: org.json.JSONArray? = null,
                         messweg: JSONObject? = null) = withContext(Dispatchers.IO) {
        val body = JSONObject().put("ended_at", endedAt).put("total_chunks", totalChunks)
        // Pausenfenster nur mitschicken, wenn es welche gibt — ein leeres Feld wuerde auf dem
        // Server `pause_windows` loeschen, falls ein Wiederholungsversuch ohne sie ankommt.
        if (pauses != null && pauses.length() > 0) body.put("pauses", pauses)
        // Puls-Diagnose nur mitschicken, wenn sie vorliegt — ein aelterer Server ignoriert
        // unbekannte Felder ohnehin, aber ein leeres Feld wuerde eine gemeldete Angabe
        // ueberschreiben, wenn /complete ein zweites Mal laeuft (Retry/Watchdog).
        hrSamples?.let { body.put("hr_samples", it) }
        hrSource?.let { body.put("hr_source", it) }
        // Messweg (GPS-Quelle, Neuanforderungen, Accel-Modus) — s. Recorder.messwegGps.
        messweg?.let { body.put("messweg", it) }
        ingest("/api/ingest/session/$uuid/complete", body)
    }

    private fun get(path: String): JSONObject {
        val conn = (URL(baseUrl + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            deviceToken?.let { setRequestProperty("X-Device-Token", it) }
            connectTimeout = 15000; readTimeout = 30000
        }
        val code = conn.responseCode
        val text = (if (code in 200..299) conn.inputStream else conn.errorStream)
            ?.bufferedReader()?.readText() ?: ""
        if (code !in 200..299) throw ApiException(code, "HTTP $code: $text")
        return if (text.isBlank()) JSONObject() else JSONObject(text)
    }

    private fun post(path: String, body: JSONObject, auth: Boolean = true): JSONObject =
        alsJson(postDirekt(path, body.toString(), auth))

    /**
     * Alle Uploads (/api/ingest/...) laufen hierueber. Ist der Hauptserver wiederholt nicht erreichbar, geht der
     * Aufruf unsichtbar an einen Ersatz-Server (ErsatzServer, docs/ERSATZ-SERVER.md) — nur wenn der Server einen
     * genannt hat. Der Hauptserver bleibt erste Wahl; jeder Erfolg dort beendet die Fehlschlag-Serie.
     */
    private suspend fun ingest(path: String, body: JSONObject): JSONObject {
        val text = body.toString()
        val ctx = appCtx
        try {
            val r = postDirekt(path, text, true)
            ctx?.let { ErsatzServer.erfolg(it) }
            return alsJson(r)
        } catch (e: Exception) {
            if (ctx == null || deviceToken == null || !ErsatzServer.zaehlt(e)) throw e
            ErsatzServer.fehlschlag(ctx)
            val r = ErsatzServer.versuchen(ctx, path, text) { postDirekt(path, text, true) } ?: throw e
            return alsJson(r)
        }
    }

    private fun alsJson(text: String): JSONObject = if (text.isBlank()) JSONObject() else JSONObject(text)

    private fun postDirekt(path: String, body: String, auth: Boolean): String {
        val conn = (URL(baseUrl + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            setRequestProperty("Content-Type", "application/json")
            if (auth) deviceToken?.let { setRequestProperty("X-Device-Token", it) }
            connectTimeout = 15000; readTimeout = 30000
        }
        conn.outputStream.use { it.write(body.toByteArray()) }
        val code = conn.responseCode
        val text = (if (code in 200..299) conn.inputStream else conn.errorStream)
            ?.bufferedReader()?.readText() ?: ""
        if (code !in 200..299) throw ApiException(code, "HTTP $code: $text")
        return text
    }
}
