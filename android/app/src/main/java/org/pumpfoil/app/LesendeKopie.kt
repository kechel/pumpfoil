package org.pumpfoil.app

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.net.HttpURLConnection
import java.net.URL

/**
 * Reine Umschaltregel der lesenden Kopie (docs/ERSATZ-SERVER.md, „Lesende Kopie", 01.12.2026) — ohne Android,
 * getestet in KopieRegelTest.
 *
 * Der Hauptserver gilt als weg, wenn er bei **zwei Anfragen im Abstand von mindestens 10 s** scheitert (Netzfehler,
 * Zeitueberschreitung, 5xx — nicht 4xx). Jeder Erfolg beim Hauptserver beendet die Serie.
 */
class KopieRegel(private val abstandMs: Long = 10_000L) {
    private var ersterFehler: Long? = null     // null = keine laufende Fehlschlag-Serie

    /** Ein zaehlender Fehlschlag beim Hauptserver; true = jetzt pruefen, ob eine Kopie antwortet. */
    @Synchronized fun fehler(jetzt: Long): Boolean {
        val erster = ersterFehler ?: run { ersterFehler = jetzt; return false }
        return jetzt - erster >= abstandMs
    }

    @Synchronized fun erfolg() { ersterFehler = null }

    companion object {
        /** Zaehlt eine Antwort als Fehlschlag? `status` null = Netzfehler/Zeitueberschreitung. */
        fun zaehlt(status: Int?): Boolean = status == null || status >= 500

        /** Antwort von /api/ersatz-lesen → hoechstens 3 https-Adressen ohne Schraegstrich am Ende; kaputt = leer. */
        fun liste(antwort: String): List<String> = try {
            Json.parseToJsonElement(antwort).jsonObject["lesen"]?.jsonArray
                ?.mapNotNull { runCatching { it.jsonPrimitive.content }.getOrNull() }
                ?.filter { it.startsWith("https://") }?.map { it.trimEnd('/') }?.take(3) ?: emptyList()
        } catch (_: Exception) { emptyList() }

        /** Minuten seit dem Datenstand aus `X-Nur-Lesen` (ISO mit oder ohne Zone, ohne = UTC); unbekannt (z. B. "1") = null. */
        fun minuten(stand: String?, jetztMs: Long): Long? {
            if (stand.isNullOrBlank()) return null
            val ms = runCatching { java.time.OffsetDateTime.parse(stand).toInstant().toEpochMilli() }.getOrNull()
                ?: runCatching { java.time.LocalDateTime.parse(stand).toInstant(java.time.ZoneOffset.UTC).toEpochMilli() }.getOrNull()
                ?: return null
            return maxOf(0L, (jetztMs - ms) / 60_000L)
        }

        /** Adresse des Hauptservers auf die Kopie umschreiben (fremde Adressen bleiben, wie sie sind). */
        fun umschreiben(url: String, haupt: String, kopie: String?): String {
            if (kopie == null) return url
            val h = haupt.trimEnd('/')
            return if (url == h || url.startsWith("$h/")) kopie.trimEnd('/') + url.removePrefix(h) else url
        }

        /** Name des Hauptservers fuer die Texte (`{host}`), z. B. pumpfoil.org. */
        fun host(basis: String): String = runCatching { URL(basis).host }.getOrNull()?.takeIf { it.isNotEmpty() } ?: basis
    }
}

/**
 * Lesende Kopie in der App: Ist der Hauptserver weg und antwortet eine Kopie, gehen alle Aufrufe der App-Oberflaeche
 * (Api.kt) und die Bilder (Coil, [BildUmleitung]) an `<r>` + denselben Pfad, mit derselben Anmeldung. Schreibendes
 * geht ebenfalls dorthin und bekommt 503 `nur_lesen` → kurzer Hinweis statt Fehler. Uploads der Uhren/Recorder
 * (Ingest.kt, ErsatzServer.kt) sind davon NICHT betroffen, die nehmen weiter fest `Api.BASE`.
 *
 * Zustand: die Liste dauerhaft in den SharedPreferences "pumpfoil" (`lesende_kopien`, Zeilen), der Modus nur im
 * Speicher (nach einem Neustart greift die Regel erneut). Leere Liste = nichts passiert, wie heute.
 */
object LesendeKopie {
    private const val TAG = "LesendeKopie"
    private const val PREF = "lesende_kopien"
    private const val HOLEN_ALLE_MS = 6 * 3600 * 1000L
    private const val ZURUECK_MS = 60 * 1000L
    private const val PRUEF_ABSTAND_MS = 10 * 1000L
    /** Hauptserver samt Datenbank (503, wenn sie weg ist). */
    private const val HAUPT_PROBE = "/api/health?db=1"

    private val regel = KopieRegel()
    @Volatile private var ctx: Context? = null
    @Volatile private var liste: List<String> = emptyList()
    @Volatile private var geholt = 0L
    @Volatile private var pruefungSeit = 0L
    @Volatile private var pruefungLaeuft = false
    @Volatile private var letzterHinweis = 0L

    /** Basisadresse der Kopie, solange umgeschaltet ist; sonst null. */
    @Volatile var aktiv: String? = null
        private set

    /** Fuer die Oberflaeche: umgeschaltet (Anmeldeseite blendet Google/Facebook/Apple aus). */
    var kopieModus by mutableStateOf(false)
        private set
    /** `X-Nur-Lesen` der letzten Antwort (Datenstand der Kopie); null = Antwort ohne die Kopfzeile → keine Leiste. */
    var stand by mutableStateOf<String?>(null)
        private set

    private val haupt = Handler(Looper.getMainLooper())
    private fun prefs(c: Context) = c.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)

    /** Beim App-Start: gemerkte Liste laden und frisch holen. */
    fun laden(c: Context) {
        ctx = c.applicationContext
        liste = prefs(c).getString(PREF, null)?.lines()?.filter { it.startsWith("https://") }?.take(3) ?: emptyList()
        holen()
    }

    /** Wohin Aufrufe der App gehen: die Kopie, solange umgeschaltet, sonst der Hauptserver. */
    fun basis(): String = aktiv ?: Api.BASE

    /** Adresse (Bild, Medien) des Hauptservers ggf. auf die Kopie umschreiben. */
    fun lesbar(url: String): String = KopieRegel.umschreiben(url, Api.BASE, aktiv)

    fun host(): String = KopieRegel.host(Api.BASE)

    private fun vomHauptserver(url: URL): Boolean = KopieRegel.umschreiben(url.toString(), Api.BASE, "x") != url.toString()

    /** Nach jeder Antwort (Api.kt): Kopfzeile merken, beim Hauptserver Erfolg/Fehlschlag zaehlen. */
    fun antwort(conn: HttpURLConnection, code: Int) {
        val s = conn.getHeaderField("X-Nur-Lesen")?.takeIf { it.isNotBlank() }
        if (s != stand) haupt.post { stand = s }
        if (!vomHauptserver(conn.url)) return
        if (KopieRegel.zaehlt(code)) fehlschlag() else erfolg()
    }

    /** Netzfehler/Zeitueberschreitung bei einer Anfrage an `url` (Api.kt). */
    fun netzfehler(url: URL) { if (vomHauptserver(url)) fehlschlag() }

    private fun erfolg() {
        regel.erfolg()
        if (System.currentTimeMillis() - geholt >= HOLEN_ALLE_MS) holen()
    }

    private fun fehlschlag() {
        if (aktiv != null || liste.isEmpty()) return
        val jetzt = System.currentTimeMillis()
        if (!regel.fehler(jetzt)) return
        synchronized(this) {
            if (pruefungLaeuft || jetzt - pruefungSeit < PRUEF_ABSTAND_MS) return
            pruefungLaeuft = true; pruefungSeit = jetzt
        }
        Thread {
            try {
                // Erst den Hauptserver selbst fragen: nach einer Pause im Hintergrund scheitern eingefrorene Anfragen,
                // obwohl er laeuft (Fehlalarm 26.12.2026). Antwortet er, bleibt alles, wie es ist.
                if (gesund(Api.BASE + HAUPT_PROBE)) { regel.erfolg(); return@Thread }
                // Antwortet auch keine Kopie, fehlt das Netz: nichts umschalten.
                liste.firstOrNull { gesund("$it/api/health") }?.let { umschalten(it) }
            } finally { pruefungLaeuft = false }
        }.start()
    }

    private fun umschalten(r: String) {
        synchronized(this) { if (aktiv != null) return; aktiv = r }
        Log.i(TAG, "Hauptserver weg, lese von der Kopie")
        haupt.post { kopieModus = true }
        Thread {
            // Zurueck: jede Minute GET <Hauptserver>/api/health; 200 → sofort zurueck.
            while (aktiv != null) {
                try { Thread.sleep(ZURUECK_MS) } catch (_: InterruptedException) { return@Thread }
                if (gesund(Api.BASE + HAUPT_PROBE)) {
                    aktiv = null
                    regel.erfolg()
                    Log.i(TAG, "Hauptserver wieder da")
                    haupt.post { kopieModus = false; stand = null }
                    holen()
                }
            }
        }.start()
    }

    /** GET /api/ersatz-lesen am Hauptserver (ohne Anmeldung); leere Liste = vergessen. Fehler: Liste behalten. */
    private fun holen() {
        geholt = System.currentTimeMillis()
        Thread {
            val c = ctx ?: return@Thread
            try {
                val conn = URL(Api.BASE + "/api/ersatz-lesen").openConnection() as HttpURLConnection
                try {
                    conn.connectTimeout = 10_000; conn.readTimeout = 10_000
                    if (conn.responseCode != 200) return@Thread
                    val neu = KopieRegel.liste(conn.inputStream.bufferedReader().use { it.readText() })
                    liste = neu
                    if (neu.isEmpty()) prefs(c).edit().remove(PREF).apply()
                    else prefs(c).edit().putString(PREF, neu.joinToString("\n")).apply()
                } finally { conn.disconnect() }
            } catch (e: Exception) {
                Log.d(TAG, "Liste nicht geholt: ${e.message}")
            }
        }.start()
    }

    private fun gesund(url: String): Boolean = try {
        val c = URL(url).openConnection() as HttpURLConnection
        try { c.connectTimeout = 5000; c.readTimeout = 5000; c.responseCode == 200 } finally { c.disconnect() }
    } catch (_: Exception) { false }

    /** Gesperrter Schreibversuch (503 `nur_lesen`): kurzer Hinweis, hoechstens alle 3 s einer. */
    fun hinweisGesperrt(): String {
        val text = I18n.t("nurlesen.gesperrt").replace("{host}", host())
        val jetzt = System.currentTimeMillis()
        if (jetzt - letzterHinweis >= 3000) {
            letzterHinweis = jetzt
            ctx?.let { c -> haupt.post { Toast.makeText(c, text, Toast.LENGTH_SHORT).show() } }
        }
        return text
    }

    /** Coil: Bilder vom Hauptserver auf der Kopie holen, solange umgeschaltet. */
    object BildUmleitung : coil.intercept.Interceptor {
        override suspend fun intercept(chain: coil.intercept.Interceptor.Chain): coil.request.ImageResult {
            val r = aktiv ?: return chain.proceed(chain.request)
            val neu = when (val d = chain.request.data) {
                is String -> KopieRegel.umschreiben(d, Api.BASE, r).takeIf { it != d }
                is android.net.Uri -> d.toString().let { s -> KopieRegel.umschreiben(s, Api.BASE, r).takeIf { it != s } }
                else -> null
            } ?: return chain.proceed(chain.request)
            return chain.proceed(chain.request.newBuilder().data(neu).build())
        }
    }
}

/** Schmale Leiste oben, solange Antworten `X-Nur-Lesen` tragen (Text aus der Vorgabe, Name der Kopie nie genannt). */
@Composable
fun NurLesenLeiste(modifier: Modifier = Modifier) {
    val stand = LesendeKopie.stand ?: return
    var jetzt by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(stand) {
        while (true) { jetzt = System.currentTimeMillis(); kotlinx.coroutines.delay(30_000) }
    }
    val min = KopieRegel.minuten(stand, jetzt)?.toString() ?: "?"
    Text(
        I18n.t("nurlesen.leiste").replace("{host}", LesendeKopie.host()).replace("{min}", min),
        // Normale Schriftgroesse: wichtige Hinweise nie kleiner setzen.
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onTertiaryContainer,
        modifier = modifier.fillMaxWidth().background(MaterialTheme.colorScheme.tertiaryContainer)
            .statusBarsPadding().padding(horizontal = 12.dp, vertical = 6.dp),
    )
}
