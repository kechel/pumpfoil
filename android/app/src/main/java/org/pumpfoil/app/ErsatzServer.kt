package org.pumpfoil.app

import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Ersatz-Server fuer Uploads (docs/ERSATZ-SERVER.md, 01.12.2026). Unsichtbar im Hintergrund: ist der Hauptserver
 * wiederholt nicht erreichbar, der Ersatz aber schon, geht der Upload an den Ersatz; der liefert ihn spaeter nach.
 *
 * - Die Liste (`fb` in /api/devices/config, nur mit `fb=1` angefragt) gilt je Geraete-Token (Handy, jede Huawei-Uhr,
 *   Suunto) und wird dauerhaft gemerkt — ist der Hauptserver weg, kommt auch keine neue Konfiguration.
 * - Beginn der laufenden Fehlschlag-Serie dauerhaft gemerkt (Apps sind oft nur kurz offen); jeder Erfolg loescht ihn.
 * - Ausweichen nur, wenn die Serie >= 10 min laeuft, der Hauptserver gleich noch einmal (nach ~30 s) scheitert UND
 *   ein Ersatz gerade antwortet. Ohne Netz antwortet auch der Ersatz nicht -> nichts aendert sich.
 * - Der Ersatz bekommt NIE das Geraete-Token, nur die Kopfzeile aus `fb` (Ausweis).
 */
object ErsatzServer {
    private const val TAG = "ErsatzServer"
    private const val SERIE = "ersatz_serie_seit"
    private const val MIN_SERIE_MS = 10 * 60 * 1000L
    private const val NOCHMAL_MS = 30 * 1000L
    private const val AKTIV_MS = 10 * 60 * 1000L
    // Hat ein Ersatz in diesem App-Lauf schon angenommen: fuer 10 min ohne erneute Pruefung/Wartezeit dorthin (eine lange
    // Session hat viele Teile — sonst je Teil ~50 s). Der Hauptserver wird trotzdem bei jedem Aufruf zuerst versucht.
    @Volatile private var aktivBis = 0L
    @Volatile private var aktivIndex = -1
    private const val HOLEN_ALLE_MS = 6 * 3600 * 1000L
    private val geholt = HashMap<String, Long>()          // je Token: wann zuletzt /config?fb=1 (nur dieser Prozess)

    private fun prefs(ctx: Context) = ctx.getSharedPreferences("pumpfoil_ersatz", Context.MODE_PRIVATE)
    private fun schluessel(token: String): String =
        "fb_" + MessageDigest.getInstance("SHA-256").digest(token.toByteArray()).take(8).joinToString("") { "%02x".format(it) }

    /** Fehler, bei dem der Hauptserver als nicht erreichbar gilt (Netz, Zeitueberschreitung, 5xx — nicht 4xx). */
    fun zaehlt(e: Exception): Boolean = e !is IngestException || e.status >= 500

    fun erfolg(ctx: Context) {
        aktivBis = 0L
        if (prefs(ctx).contains(SERIE)) prefs(ctx).edit().remove(SERIE).apply()
    }

    fun fehlschlag(ctx: Context) {
        if (!prefs(ctx).contains(SERIE)) prefs(ctx).edit().putLong(SERIE, System.currentTimeMillis()).apply()
    }

    private fun serieLangGenug(ctx: Context): Boolean {
        val seit = prefs(ctx).getLong(SERIE, 0L)
        return seit > 0 && System.currentTimeMillis() - seit >= MIN_SERIE_MS
    }

    private fun liste(ctx: Context, token: String): JSONObject? =
        prefs(ctx).getString(schluessel(token), null)?.let { runCatching { JSONObject(it) }.getOrNull() }

    /** Nach einem Erfolg beim Hauptserver: die Ersatz-Liste dieses Tokens auffrischen (hoechstens alle 6 h). */
    fun auffrischen(ctx: Context, token: String) {
        val k = schluessel(token)
        val jetzt = System.currentTimeMillis()
        synchronized(geholt) {
            if (jetzt - (geholt[k] ?: 0L) < HOLEN_ALLE_MS) return
            geholt[k] = jetzt
        }
        Thread {
            try {
                val cfg = JSONObject(Ingest.get("/api/devices/config?fb=1", token))
                val fb = cfg.optJSONObject("fb")
                if (fb != null) prefs(ctx).edit().putString(k, fb.toString()).apply()
                else prefs(ctx).edit().remove(k).apply()
            } catch (e: Exception) {
                Log.d(TAG, "Liste nicht geholt: ${e.message}")
            }
        }.start()
    }

    /**
     * Nach einem zaehlenden Fehlschlag beim Hauptserver: ausweichen, wenn alle Bedingungen erfuellt sind.
     * `nochmal` wiederholt den Aufruf beim Hauptserver. Rueckgabe: Antwort (vom Hauptserver oder Ersatz) oder null.
     */
    fun versuchen(ctx: Context, token: String, path: String, body: String, nochmal: () -> String): String? {
        if (!path.startsWith("/api/ingest/")) return null
        val fb = liste(ctx, token) ?: return null
        if (!serieLangGenug(ctx)) return null
        val u = fb.optJSONArray("u") ?: return null
        val c = fb.optJSONArray("c")
        val k = fb.optString("k", "")
        val v = fb.optString("v", "")
        // Erst pruefen, ob ein Ersatz antwortet (kurz) — ohne Netz antwortet keiner, dann sofort zurueck wie heute,
        // ohne die 30 s zu warten. Nur wenn einer antwortet: Hauptserver nach ~30 s noch einmal, dann ausweichen.
        val ai = aktivIndex
        if (System.currentTimeMillis() < aktivBis && ai in 0 until minOf(u.length(), 3)) {
            if (path.endsWith("/analyze")) return "{}"
            try {
                return senden(u.getString(ai) + path.removePrefix("/api/ingest"), body, k, v)
                    .also { aktivBis = System.currentTimeMillis() + AKTIV_MS }
            } catch (e: Exception) {
                Log.w(TAG, "Ersatz ${ai + 1} antwortet nicht mehr: ${e.message}")
                aktivBis = 0L
            }
        }
        val erreichbar = (0 until minOf(u.length(), 3)).filter { i ->
            val pruef = c?.optString(i, "") ?: ""
            pruef.isEmpty() || erreichbar(pruef)
        }
        if (erreichbar.isEmpty()) return null
        Thread.sleep(NOCHMAL_MS)
        try {
            return nochmal().also { erfolg(ctx) }
        } catch (e: Exception) {
            if (!zaehlt(e)) throw e
        }
        if (path.endsWith("/analyze")) return "{}"           // Zwischenanalyse gibt es beim Ersatz nicht
        for (i in erreichbar) {
            try {
                val r = senden(u.getString(i) + path.removePrefix("/api/ingest"), body, k, v)
                Log.i(TAG, "Upload ueber Ersatz ${i + 1} ($path)")
                aktivIndex = i; aktivBis = System.currentTimeMillis() + AKTIV_MS
                return r
            } catch (e: Exception) {
                Log.w(TAG, "Ersatz ${i + 1} gescheitert: ${e.message}")
            }
        }
        return null
    }

    private fun erreichbar(url: String): Boolean = try {
        val c = URL(url).openConnection() as HttpURLConnection
        try { c.connectTimeout = 5000; c.readTimeout = 5000; c.responseCode == 200 } finally { c.disconnect() }
    } catch (_: Exception) { false }

    private fun senden(url: String, body: String, k: String, v: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.requestMethod = "POST"
            c.connectTimeout = 15000; c.readTimeout = 30000
            c.setRequestProperty("Content-Type", "application/json")
            if (k.isNotEmpty()) c.setRequestProperty(k, v)
            c.doOutput = true
            c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val code = c.responseCode
            if (code !in 200..299) throw IngestException(code, "Ersatz $code")
            return c.inputStream.bufferedReader().use { it.readText() }
        } finally { c.disconnect() }
    }
}
