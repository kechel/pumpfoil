package org.pumpfoil.app

import android.content.Context
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.MapSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put
import java.net.HttpURLConnection
import java.net.URL

/**
 * Ergebnis eines Datei-Imports: entweder eine angelegte Session (`sessionId`) oder ein Grund,
 * warum die Datei uebersprungen wurde (`skipped` + `detail` im Klartext vom Server).
 */
data class FitUpload(val sessionId: Int?, val skipped: String?, val detail: String?, val existingId: Int? = null)

// REST-Client zur Pumpfoil-API (JWT Bearer). Spiegelt web/src/lib/api.ts.
object Api {
    // Aus BuildConfig: Release + Debug-Default = Produktion (pumpfoil.org). Nur lokal per
    // local.properties (apiBase=…) für Emulator/eigenen Server überschreibbar. Siehe build.gradle.kts.
    val BASE = BuildConfig.API_BASE
    // coerceInputValues: ein explizites JSON `null` in einem nicht-optionalen Feld wird zum
    // Default statt zu einer Exception. Sonst reisst EIN null-Wert die ganze Antwort ab —
    // konkret drohte das bei foils.thickness_mm, das serverseitig eine Luecke haben darf.
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }

    @Volatile var token: String? = null
    @Volatile private var appContext: Context? = null
    /** Fuer Hintergrund-Helfer ohne eigenen Kontext (ErsatzServer); null, solange die App nicht geladen hat. */
    fun kontext(): Context? = appContext
    // Wird bei abgelaufener/ungültiger Session (401 auf authentifizierten Request) aufgerufen
    // -> die UI schickt zum Login. Von MainActivity gesetzt.
    @Volatile var onUnauthorized: (() -> Unit)? = null

    fun load(ctx: Context) {
        appContext = ctx.applicationContext
        token = prefs(ctx).getString("token", null)
        LesendeKopie.laden(ctx)   // Liste lesender Kopien (gemerkt + frisch), docs/ERSATZ-SERVER.md
    }
    fun saveToken(ctx: Context, t: String) {
        token = t
        prefs(ctx).edit().putString("token", t).apply()
        Protokoll.nachAnmeldung()
    }
    fun logout(ctx: Context) {
        // „Schon angeboten" ist eine Sperre je APP-LAUF; ohne das Zuruecksetzen waere die
        // Zusage „beim naechsten Login nochmal" in Wahrheit „beim naechsten App-Start
        // nochmal" — wer sich ohne Neustart neu anmeldet, saehe den Assistenten nicht.
        OnbState.angeboten = false
        token = null
        // mintedWearToken mitlöschen: nach Account-Wechsel darf nicht der alte Token
        // an die Uhr geschoben werden (sonst lädt die Uhr ins falsche Konto hoch).
        prefs(ctx).edit().remove("token").remove("mintedWearToken").apply()
    }
    private fun prefs(ctx: Context) =
        ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)

    // Auf der lesenden Kopie kommen auch Bilder/Medien von dort (LesendeKopie.kt); sonst unveraendert.
    fun mediaUrl(path: String?): String? =
        if (path.isNullOrEmpty()) null else if (path.startsWith("http")) LesendeKopie.lesbar(path) else LesendeKopie.basis() + path

    /** Verbindung fuer einen Aufruf der App-Oberflaeche: Hauptserver oder — umgeschaltet — die lesende Kopie. */
    private fun verbindung(path: String): HttpURLConnection =
        URL(LesendeKopie.basis() + path).openConnection() as HttpURLConnection

    // Automatische Schreibaufrufe (gelesen markieren, Push-Abo, Uhr-Token) und die Anbieterliste der Anmeldeseite:
    // auf der Kopie ohne Hinweis scheitern — der Hinweis gilt nur fuer das, was der Mensch selbst angestossen hat.
    private val LEISE = listOf("/api/chat/read", "/api/chat/subscribe", "/api/devices/mint", "/api/auth/oauth/")

    /**
     * Statuscode lesen und der Umschaltung melden (LesendeKopie): Netzfehler/5xx beim Hauptserver zaehlen, die
     * Kopfzeile `X-Nur-Lesen` steuert die Leiste. Ein gesperrter Schreibversuch auf der Kopie (503 + `X-Nur-Lesen`)
     * wird zu einem kurzen Hinweis und einem ApiFehler mit eben diesem Text statt „Serverfehler (503)".
     */
    private fun antwort(conn: HttpURLConnection): Int {
        val code = try { conn.responseCode } catch (e: java.io.IOException) { LesendeKopie.netzfehler(conn.url); throw e }
        LesendeKopie.antwort(conn, code)
        if (code == 503 && conn.getHeaderField("X-Nur-Lesen") != null) {
            val u = conn.url.toString()
            val text = if (LEISE.any { it in u }) I18n.t("nurlesen.gesperrt").replace("{host}", LesendeKopie.host())
                       else LesendeKopie.hinweisGesperrt()
            throw ApiFehler(503, null, text)
        }
        return code
    }

    suspend fun login(email: String, password: String): String = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("email", email); put("password", password) }.toString()
        val resp = Protokoll.anmeldung("E-Mail", email) { http("POST", "/api/auth/login", body, auth = false) }
        json.decodeFromString(TokenResp.serializer(), resp).access_token
    }

    suspend fun nativeGoogle(idToken: String): String = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("id_token", idToken); put("language", I18n.lang) }.toString()
        val resp = Protokoll.anmeldung("Google", null) { http("POST", "/api/auth/oauth/native/google", body, auth = false) }
        json.decodeFromString(TokenResp.serializer(), resp).access_token
    }

    suspend fun register(email: String, password: String, displayName: String): String = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            put("email", email); put("password", password); put("language", I18n.lang)
            if (displayName.isNotBlank()) put("display_name", displayName)
        }.toString()
        val resp = Protokoll.anmeldung("neues Konto", email, nurVorher = true) { http("POST", "/api/auth/register", body, auth = false) }
        json.decodeFromString(TokenResp.serializer(), resp).access_token
    }

    // Feedback senden (POST /api/feedback {text, url}) -> id der Meldung, denn die Anhaenge
    // haengen danach an GENAU dieser Meldung (und nur innerhalb der Serverfrist von 30 min).
    suspend fun submitFeedback(text: String, url: String = "android-app"): Int = withContext(Dispatchers.IO) {
        val r = http("POST", "/api/feedback", buildJsonObject { put("text", text); put("url", url) }.toString(), auth = true)
        OnlineStatus.supporterNeu()
        json.parseToJsonElement(r).jsonObject["id"]?.jsonPrimitive?.intOrNull ?: 0
    }

    // Anhang an die eben abgeschickte Meldung (Screenshot oder Log), multipart wie
    // uploadSessionPhoto. Die verbindliche Pruefung macht der Server: Weissliste der Endungen,
    // hoechstens 3 Dateien, Bilder werden neu kodiert.
    suspend fun feedbackAttachment(feedbackId: Int, bytes: ByteArray, filename: String, mime: String): Unit =
        withContext(Dispatchers.IO) {
            val boundary = "----pumpfoil${System.nanoTime()}"
            val conn = verbindung("/api/feedback/$feedbackId/attachment").apply {
                requestMethod = "POST"
                doOutput = true
                setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                token?.let { setRequestProperty("Authorization", "Bearer $it") }
                connectTimeout = 15000; readTimeout = 60000
            }
            conn.outputStream.use { out ->
                out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                    "Content-Type: $mime\r\n\r\n").toByteArray())
                out.write(bytes)
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val code = antwort(conn)
            if (code !in 200..299) {
                val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
                throw RuntimeException(I18n.t("err.attachFailed").replace("{code}", code.toString()) + ": $err")
            }
        }

    // Passwort-Reset anstoßen (Server verschickt Mail; Antwort ignorieren).
    suspend fun forgotPassword(email: String): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/auth/forgot-password", buildJsonObject { put("email", email) }.toString(), auth = false)
    }

    // Eigenes Passwort ändern (PUT-Alias, da HttpURLConnection kein PATCH kann).
    suspend fun changePassword(current: String, newPw: String): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("current_password", current); put("new_password", newPw) }.toString()
        http("PUT", "/api/auth/me/password", body, auth = true)
    }

    suspend fun me(): Profile = withContext(Dispatchers.IO) {
        json.decodeFromString(Profile.serializer(), http("GET", "/api/auth/me", null, auth = true))
    }

    // Profil-Sprache setzen (synct zu Web/Uhr über die User-Sprache).
    suspend fun updateLanguage(lang: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/auth/me", "{\"language\":\"$lang\"}", auth = true)
    }

    // Persönliche Erkennungs-Empfindlichkeit (normal|light|attempts); Server reanalysiert eigene Sessions.
    suspend fun updateFoilSensitivity(v: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/auth/me", "{\"foil_sensitivity\":\"$v\"}", auth = true)
    }

    // Anzeige-Einheit der Pump-Kadenz (hz|ppm) — reine Darstellung, keine Reanalyse.
    // PUT-Alias, da HttpURLConnection kein PATCH kann; ungültige Werte fängt der Server auf "hz".
    suspend fun updatePumpUnit(v: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/auth/me", "{\"pump_unit\":\"$v\"}", auth = true)
    }

    // Gruener Online-Punkt am Profilbild fuer andere sichtbar (Profil-Schalter, Standard an).
    // PUT-Alias, da HttpURLConnection kein PATCH kann.
    suspend fun updateShowOnline(an: Boolean): Profile = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("show_online", an) }.toString()
        json.decodeFromString(Profile.serializer(), http("PUT", "/api/auth/me", body, auth = true))
    }

    // Age-Gate (Apple Declared Age Range): social_allowed + age_bracket setzen. Auf Android v. a.
    // für den Debug-Toggle (Verifikation der Feed/Chat-Sperre).
    suspend fun setAgeRange(socialAllowed: Boolean, ageBracket: String): Profile = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("social_allowed", socialAllowed); put("age_bracket", ageBracket) }.toString()
        json.decodeFromString(Profile.serializer(), http("PUT", "/api/auth/me/age-range", body, auth = true))
    }

    suspend fun reanalysisProgress(): ReanalysisProgress = withContext(Dispatchers.IO) {
        json.decodeFromString(ReanalysisProgress.serializer(), http("GET", "/api/auth/me/reanalysis", null, auth = true))
    }

    // Anzeigename ändern (PUT-Alias, da HttpURLConnection kein PATCH kann).
    suspend fun updateDisplayName(name: String): Profile = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("display_name", name) }.toString()
        json.decodeFromString(Profile.serializer(), http("PUT", "/api/auth/me", body, auth = true))
    }

    // DSGVO-Gegenstueck zur Loeschung: alle eigenen Daten als JSON (Datenuebertragbarkeit).
    //
    // STREAMT in eine Datei, statt die Antwort in einen String zu lesen. Grund (Absturz bei Jan,
    // 02.09.): der Export enthaelt je Session die komplette GPS-Spur, bei 657 Sessions sind das
    // ~134 MB. `readText()` legt daraus einen java.lang.String an — das sind zwei Kopien im
    // Speicher (Bytes + UTF-16) und endete in `OutOfMemoryError: Failed to allocate a 134250504
    // byte allocation`. Eine App darf an einer Nutzeraktion nicht sterben; hier wandern die
    // Bytes deshalb in 64-KB-Haeppchen direkt auf die Platte.
    suspend fun exportMyDataToFile(ziel: java.io.File): Unit = withContext(Dispatchers.IO) {
        val conn = verbindung("/api/auth/me/export").apply {
            requestMethod = "GET"
            connectTimeout = 15000
            readTimeout = 120000        // grosser Export darf dauern
            setRequestProperty("X-Pumpfoil-Client", CLIENT_ID)
            setRequestProperty("Accept-Encoding", "gzip")   // spart Funk; unten wieder auspacken
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
        }
        val code = antwort(conn)
        if (code == 401) {
            appContext?.let { logout(it) }
            onUnauthorized?.invoke()
            throw RuntimeException("401")
        }
        if (code !in 200..299) throw RuntimeException("HTTP $code")
        val roh = conn.inputStream
        val strom = if (conn.contentEncoding?.contains("gzip", ignoreCase = true) == true) {
            java.util.zip.GZIPInputStream(roh)
        } else roh
        strom.use { ein -> ziel.outputStream().use { aus -> ein.copyTo(aus, 64 * 1024) } }
    }

    // DSGVO: Konto + ALLE Daten unwiderruflich löschen (Google-Play-Pflicht).
    suspend fun deleteAccount(): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/auth/me", null, auth = true)
    }

    // Öffentlichen Teilen-Link erzeugen (idempotent) -> volle öffentliche URL (pumpfoil.org/s/<token>).
    suspend fun createShareLink(id: Int): String = withContext(Dispatchers.IO) {
        val resp = http("POST", "/api/sessions/$id/share", null, auth = true)
        val path = json.parseToJsonElement(resp).jsonObject["path"]?.jsonPrimitive?.content ?: ""
        "https://pumpfoil.org$path"
    }
    // Alle eigenen Aufnahmen mit aktivem Teilen-Link (Profil -> „Geteilte Aufnahmen").
    suspend fun geteilteLinks(): List<GeteilterLink> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(GeteilterLink.serializer()), http("GET", "/api/sessions/geteilte", null, auth = true))
    }

    suspend fun revokeShareLink(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/sessions/$id/share", null, auth = true); Unit
    }

    /** Eigene Uhren, die vermutlich gerade aufnehmen (wie die PWA-Startseite). */
    suspend fun liveStatus(): LiveStatusResponse = withContext(Dispatchers.IO) {
        json.decodeFromString(LiveStatusResponse.serializer(), http("GET", "/api/devices/live", null, auth = true))
    }

    /**
     * Neue Sessions seit Mitternacht (lokal), wie /sessions in der PWA („X new sessions today").
     * `pumpingHere` (14.10.2026): an einem Spot entscheidet der Server nach der Regel der gruenen
     * Spots, ob dort gerade jemand pumpt — nur ja/nein, und nur wenn `spot` eine spot_id ist
     * (kleine Spots liefern nie `true`).
     */
    // `freundeHier` (15.10.2026): Namen der FREUNDE, die gerade an diesem Spot pumpen — der Server
    // liefert sie nur an deren Freunde (server app/freunde.py).
    data class HeuteNeu(val n: Int, val pumpingHere: Boolean, val freundeHier: List<String> = emptyList())
    suspend fun sessionsToday(mine: Boolean, spot: String?, accelOnly: Boolean, sport: String, board: Boolean,
                              freunde: Boolean = false): HeuteNeu = withContext(Dispatchers.IO) {
        val mitternacht = java.util.Calendar.getInstance().apply {
            set(java.util.Calendar.HOUR_OF_DAY, 0); set(java.util.Calendar.MINUTE, 0)
            set(java.util.Calendar.SECOND, 0); set(java.util.Calendar.MILLISECOND, 0)
        }.timeInMillis
        val q = StringBuilder("since_ms=$mitternacht&accel_only=$accelOnly&sport=${java.net.URLEncoder.encode(sport, "UTF-8")}&mine=$mine")
        if (!spot.isNullOrBlank()) q.append("&spot=").append(java.net.URLEncoder.encode(spot, "UTF-8"))
        if (board) q.append("&board=true")
        if (freunde) q.append("&friends=1")
        val o = org.json.JSONObject(http("GET", "/api/community/sessions-today?$q", null, auth = true))
        val fh = o.optJSONArray("friends_here")
        val namen = if (fh == null) emptyList() else (0 until fh.length()).map { fh.getJSONObject(it).optString("name").ifBlank { "—" } }
        HeuteNeu(o.optInt("n", 0), o.optBoolean("pumping_here", false) || namen.isNotEmpty(), namen)
    }

    suspend fun inProgress(): List<InProgressSession> = withContext(Dispatchers.IO) {
        json.decodeFromString(
            ListSerializer(InProgressSession.serializer()),
            http("GET", "/api/sessions/in-progress", null, auth = true),
        )
    }

    // `sport`: null/"all" = alle Sportarten (Serverdefault), sonst genau diese — wie `api.sessions`
    // in der PWA (Nutzerwunsch 27.09.2026, Filter nach Sportart).
    suspend fun sessions(month: String? = null, filter: String = "pump", accelOnly: Boolean = false,
                         sport: String? = null, board: Boolean = false, limit: Int? = null, offset: Int = 0,
                         foilId: Int? = null, sort: String? = null): List<SessionSummary> = withContext(Dispatchers.IO) {
        val qs = buildString {
            append("?filter=$filter")
            // Seitenweise (Home: die drei neuesten; Meine: 20 je Seite beim Scrollen). Ohne limit die ganze Liste.
            if (limit != null) append("&limit=$limit")
            if (offset > 0) append("&offset=$offset")
            if (!month.isNullOrBlank()) append("&month=$month")
            if (accelOnly) append("&accel_only=true")
            if (board) append("&board=true")   // nur Handy am Brett (POB)
            if (foilId != null) append("&foil_id=$foilId")   // Filter-Knopf (18.11.2026)
            if (!sport.isNullOrBlank() && sport != "all") append("&sport=" + java.net.URLEncoder.encode(sport, "UTF-8"))
            // Sortierung (Filter-Knopf, nur Meine; Web 18a2299b1): neu|alt|lauf_m|lauf_s|foil_m|foil_s|tempo, „neu" = Serverdefault
            if (!sort.isNullOrBlank() && sort != "neu") append("&sort=" + java.net.URLEncoder.encode(sort, "UTF-8"))
        }
        json.decodeFromString(
            ListSerializer(SessionSummary.serializer()),
            http("GET", "/api/sessions$qs", null, auth = true),
        )
    }

    suspend fun sessionMonths(filter: String = "pump", sport: String? = null): List<MonthCount> = withContext(Dispatchers.IO) {
        val sp = if (!sport.isNullOrBlank() && sport != "all") "&sport=" + java.net.URLEncoder.encode(sport, "UTF-8") else ""
        json.decodeFromString(
            ListSerializer(MonthCount.serializer()),
            http("GET", "/api/sessions/months?filter=$filter$sp", null, auth = true),
        )
    }

    /** JEDE Session-Antwort geht hier durch: Aufstiege und Seil-Serien werden zu Laeufen (LaufArt.kt). */
    private fun sessionLesen(text: String): SessionDetail = json.decodeFromString(SessionDetail.serializer(), text).mitAufstiegen()

    suspend fun session(id: Int): SessionDetail = sessionPruefen(id, null).first
        ?: throw RuntimeException("Serverfehler (304)")

    /** Session-Detail mit ETag (07.10.2026): mit `etag` fragt die App nur nach, ob sich etwas
     *  geaendert hat — der Server antwortet dann 304 ohne Inhalt (Rueckgabe `null to etag`). Der ETag
     *  deckt auch aufgeloestes Foil/Setup ab (Profil-Standards wie das Gewicht), `data_version` nicht. */
    suspend fun sessionPruefen(id: Int, etag: String?): Pair<SessionDetail?, String?> = withContext(Dispatchers.IO) {
        val conn = verbindung("/api/sessions/$id").apply {
            requestMethod = "GET"; connectTimeout = 15000; readTimeout = 30000
            useCaches = false
            setRequestProperty("X-Pumpfoil-Client", CLIENT_ID)
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
            if (!OnlineStatus.vordergrund) setRequestProperty("X-Foil-Sichtbar", "0")
            if (!etag.isNullOrBlank()) setRequestProperty("If-None-Match", etag)
        }
        val code = antwort(conn)
        if (code == 304) return@withContext null to etag
        if (code !in 200..299) {
            conn.disconnect()
            // Fehler/401 wie gewohnt ueber den normalen Weg (Abmelden usw.).
            return@withContext sessionLesen(
                http("GET", "/api/sessions/$id", null, auth = true)) to null
        }
        conn.getHeaderField("X-Refresh-Token")?.takeIf { it.isNotBlank() }?.let { rt ->
            token = rt
            appContext?.let { c -> prefs(c).edit().putString("token", rt).apply() }
        }
        val text = conn.inputStream.bufferedReader().readText()
        sessionLesen( text) to conn.getHeaderField("ETag")
    }

    /**
     * ECHTE Session-ms je Punkt der Kartenspur (GET /api/sessions/{id}/track-times, wie
     * `api.sessionTrackTimes` in der PWA). Gleich lang wie die Koordinaten der Spur — der Aufrufer
     * prueft die Laenge und nimmt die Zeiten sonst nicht (dann keine Pulsabfall-Spalten).
     */
    suspend fun sessionTrackTimes(id: Int): List<Long> = withContext(Dispatchers.IO) {
        val a = org.json.JSONObject(http("GET", "/api/sessions/$id/track-times", null, auth = true))
            .optJSONArray("t_ms") ?: return@withContext emptyList()
        List(a.length()) { a.getLong(it) }
    }

    // Carve-Erkennung (nur Anzeige): Grad-Buckets + geglättete 25-Hz-Bögen mit Kurvenlage-g.
    // Startversuche einer Session (nur die MISSLUNGENEN — die geglueckten sind die Laeufe).
    // Wird serverseitig frisch gerechnet, deshalb erst beim Einschalten des Schalters holen.
    suspend fun sessionAttempts(id: Int): List<AttemptLine> = withContext(Dispatchers.IO) {
        val o = json.parseToJsonElement(http("GET", "/api/sessions/$id/attempts", null, auth = true))
            .jsonObject["attempts"] ?: return@withContext emptyList()
        json.decodeFromJsonElement(ListSerializer(AttemptLine.serializer()), o)
    }

    // Wind am Spot + Wenden/Halsen (nur Wind-Sportarten), 19.10.2026.
    suspend fun sessionWind(id: Int): SessionWindAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(SessionWindAntwort.serializer(), http("GET", "/api/sessions/$id/wind", null, auth = true))
    }
    suspend fun sessionManoever(id: Int): ManoeverAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(ManoeverAntwort.serializer(), http("GET", "/api/sessions/$id/manoever", null, auth = true))
    }

    suspend fun sessionWellePumpen(id: Int): WellePumpen? = withContext(Dispatchers.IO) {
        val roh = http("GET", "/api/sessions/$id/welle-pumpen", null, auth = true).trim()
        if (roh == "null" || roh.isEmpty()) null else json.decodeFromString(WellePumpen.serializer(), roh)
    }

    // Surffoil (Welle, 28.11.2026): null = keine surf_wave-Session bzw. nichts erkannt.
    suspend fun sessionWelleOzean(id: Int): WelleOzean? = withContext(Dispatchers.IO) {
        val roh = http("GET", "/api/sessions/$id/welle-ozean", null, auth = true).trim()
        if (roh == "null" || roh.isEmpty()) null else json.decodeFromString(WelleOzean.serializer(), roh)
    }

    // null = nichts auszuwerten (keine SUP-Session oder kein Accel); der Server antwortet dann mit `null`.
    suspend fun sessionPaddel(id: Int): PaddelAntwort? = withContext(Dispatchers.IO) {
        val roh = http("GET", "/api/sessions/$id/paddel", null, auth = true).trim()
        if (roh == "null" || roh.isEmpty()) null else json.decodeFromString(PaddelAntwort.serializer(), roh)
    }

    suspend fun sessionCarves(id: Int): CarveData = withContext(Dispatchers.IO) {
        json.decodeFromString(CarveData.serializer(), http("GET", "/api/sessions/$id/carves", null, auth = true))
    }

    // Persönliche Home-Stats: Start-Erfolgsquote + Carve-Anzahl je Zeitfenster.
    suspend fun startSuccess(): StartSuccess = withContext(Dispatchers.IO) {
        json.decodeFromString(StartSuccess.serializer(), http("GET", "/api/community/start-success", null, auth = true))
    }
    suspend fun carveStats(): CarveStats = withContext(Dispatchers.IO) {
        json.decodeFromString(CarveStats.serializer(), http("GET", "/api/community/carve-stats", null, auth = true))
    }
    suspend fun manoeverVerlauf(): ManoeverVerlauf = withContext(Dispatchers.IO) {
        json.decodeFromString(ManoeverVerlauf.serializer(), http("GET", "/api/sessions/manoever-verlauf", null, auth = true))
    }
    suspend fun jahresbilanz(): Jahresbilanz = withContext(Dispatchers.IO) {
        json.decodeFromString(Jahresbilanz.serializer(), http("GET", "/api/sessions/jahresbilanz", null, auth = true))
    }

    // Nachbar-Sessions (älter/neuer) für die Vor/Zurück-Navigation im Detail. Mit dem Filter der
    // Liste, aus der man kam (s. NachbarFilter) — ohne Angaben antwortet der Server wie bisher:
    // eigene Sessions, gleiche Art wie die aktuelle.
    suspend fun sessionNeighbors(id: Int, f: NachbarFilter = NachbarFilter.Leer): Neighbors = withContext(Dispatchers.IO) {
        val q = StringBuilder()
        fun add(k: String, v: String) {
            q.append(if (q.isEmpty()) "?" else "&").append(k).append('=')
                .append(java.net.URLEncoder.encode(v, "UTF-8"))
        }
        if (f.scope == "all" || f.scope == "friends") add("scope", f.scope)
        f.spot?.takeIf { it.isNotBlank() }?.let { add("spot", it) }
        f.sport?.takeIf { it.isNotBlank() }?.let { add("sport", it) }
        if (f.accelOnly) add("accel_only", "true")
        if (f.filter == "other") add("filter", "other")
        f.month?.takeIf { it.isNotBlank() }?.let { add("month", it) }
        json.decodeFromString(Neighbors.serializer(), http("GET", "/api/sessions/$id/neighbors$q", null, auth = true))
    }

    suspend fun sessionPhotos(id: Int): List<SessionPhoto> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(SessionPhoto.serializer()), http("GET", "/api/sessions/$id/photos", null, auth = true))
    }

    suspend fun deleteSessionPhoto(id: Int, photoId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/sessions/$id/photos/$photoId", null, auth = true)
    }

    // Mehrere YouTube-Videos pro Session (wie Fotos); sessions.youtube_url = nur noch erstes Video.
    suspend fun sessionVideos(id: Int): List<SessionVideo> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(SessionVideo.serializer()), http("GET", "/api/sessions/$id/videos", null, auth = true))
    }

    suspend fun addSessionVideo(id: Int, url: String): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/sessions/$id/videos", buildJsonObject { put("youtube_url", url) }.toString(), auth = true)
    }

    suspend fun deleteSessionVideo(id: Int, videoId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/sessions/$id/videos/$videoId", null, auth = true)
    }

    // Foto-Upload (multipart/form-data, Feldname "file") an den Besitzer-Endpoint.
    suspend fun uploadSessionPhoto(id: Int, bytes: ByteArray, filename: String = "photo.jpg", mime: String = "image/jpeg"): Unit =
        withContext(Dispatchers.IO) {
            val boundary = "----pumpfoil${System.nanoTime()}"
            val conn = verbindung("/api/sessions/$id/photos").apply {
                requestMethod = "POST"
                doOutput = true
                setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                token?.let { setRequestProperty("Authorization", "Bearer $it") }
                connectTimeout = 15000; readTimeout = 60000
            }
            conn.outputStream.use { out ->
                out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                    "Content-Type: $mime\r\n\r\n").toByteArray())
                out.write(bytes)
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val code = antwort(conn)
            if (code !in 200..299) {
                val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
                throw RuntimeException(I18n.t("err.uploadFailed").replace("{code}", code.toString()) + ": $err")
            }
        }

    /**
     * Aufgezeichnete Aktivitaet importieren (FIT/TCX/GPX, auch als ZIP) — derselbe Endpunkt, den
     * die PWA benutzt (`POST /api/sessions/upload-fit`, Feldname "file", multipart wie oben).
     *
     * Die Antwort ist ENTWEDER eine angelegte Session (dann steht `id` drin) ODER
     * `{"skipped": grund, "detail": text}`. Uebersprungen ist KEIN Fehler: der Garmin-Gesamtexport
     * enthaelt Aktivitaeten und Tagesaufzeichnungen gemischt, am Dateinamen nicht unterscheidbar.
     * Deshalb gibt diese Funktion beides zurueck, statt bei "skipped" zu werfen.
     *
     * readTimeout absichtlich hoch: der Server parst die Datei und wertet sie gleich mit aus.
     */
    // rueckfrage: Server meldet „andere Datei zu vorhandener Fahrt" (skipped exists_different + existing_id) statt sie still
    // zu ignorieren; ersetzen: diese Session-ID loeschen und die Datei neu anlegen (Web api.ts uploadFit, 01.11.2026).
    suspend fun uploadFit(bytes: ByteArray, filename: String, rueckfrage: Boolean = false, ersetzen: Int? = null): FitUpload =
        withContext(Dispatchers.IO) {
            val boundary = "----pumpfoil${System.nanoTime()}"
            val qs = listOfNotNull(if (rueckfrage) "rueckfrage=1" else null, ersetzen?.let { "ersetzen=$it" }).joinToString("&")
            val conn = verbindung("/api/sessions/upload-fit" + (if (qs.isNotEmpty()) "?$qs" else "")).apply {
                requestMethod = "POST"
                doOutput = true
                setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                token?.let { setRequestProperty("Authorization", "Bearer $it") }
                connectTimeout = 15000; readTimeout = 300000
            }
            conn.outputStream.use { out ->
                out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                    "Content-Type: application/octet-stream\r\n\r\n").toByteArray())
                out.write(bytes)
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val code = antwort(conn)
            if (code !in 200..299) {
                val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
                throw RuntimeException(I18n.t("err.importFailed").replace("{code}", code.toString()) + ": $err")
            }
            val body = conn.inputStream.bufferedReader().readText()
            val o = json.parseToJsonElement(body).jsonObject
            FitUpload(
                sessionId = o["id"]?.jsonPrimitive?.intOrNull,
                skipped = o["skipped"]?.jsonPrimitive?.contentOrNull,
                detail = o["detail"]?.jsonPrimitive?.contentOrNull,
                existingId = o["existing_id"]?.jsonPrimitive?.intOrNull,
            )
        }

    suspend fun uploadAvatar(bytes: ByteArray, filename: String = "avatar.jpg", mime: String = "image/jpeg"): Unit =
        withContext(Dispatchers.IO) {
            val boundary = "----pumpfoil${System.nanoTime()}"
            val conn = verbindung("/api/auth/me/avatar").apply {
                requestMethod = "POST"
                doOutput = true
                setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                token?.let { setRequestProperty("Authorization", "Bearer $it") }
                connectTimeout = 15000; readTimeout = 60000
            }
            conn.outputStream.use { out ->
                out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                    "Content-Type: $mime\r\n\r\n").toByteArray())
                out.write(bytes)
                out.write("\r\n--$boundary--\r\n".toByteArray())
            }
            val code = antwort(conn)
            if (code !in 200..299) {
                val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
                throw RuntimeException(I18n.t("err.avatarFailed").replace("{code}", code.toString()) + ": $err")
            }
        }

    // Profilbild entfernen (DELETE, wiederholbar) -> Profil wie nach dem Hochladen, avatar_url = null.
    suspend fun deleteAvatar(): Profile = withContext(Dispatchers.IO) {
        json.decodeFromString(Profile.serializer(), http("DELETE", "/api/auth/me/avatar", null, auth = true))
    }

    // sport: der Endpunkt filtert per Default auf "pumpfoil". "all" hebt AUSSCHLIESSLICH die
    // Sport-Bedingung auf (alle anderen Filter bleiben) — das braucht die Liste „was ist neu",
    // damit dort auch eFoil/Wake/… auftauchen. Sportgetrennte Ansichten (Community-Seite,
    // Bestenlisten, Rekorde) fragen weiterhin genau EINE Sportart ab.
    /**
     * Community-Sessions. `foilId` filtert auf GENAU EIN Foil — das braucht die Foil-Detailseite,
     * und zwar ueber ALLE Fahrer, nicht nur die eigenen.
     */
    suspend fun communitySessions(limit: Int = 20, offset: Int = 0, accelOnly: Boolean = true,
                                  sport: String? = null,
                                  foilId: Int? = null): List<CommunityItem> = withContext(Dispatchers.IO) {
        val qs = "?limit=$limit&offset=$offset" + (if (!accelOnly) "&accel_only=false" else "") +
            (if (sport != null) "&sport=" + java.net.URLEncoder.encode(sport, "UTF-8") else "") +
            (if (foilId != null) "&foil_id=$foilId" else "")
        json.decodeFromString(
            ListSerializer(CommunityItem.serializer()),
            http("GET", "/api/community/sessions$qs", null, auth = true),
        )
    }

    /** Freunde mit ihrer letzten Session, je Freund genau eine, zuletzt aktive zuerst, hoechstens 10 (Web api.friendsLatest). */
    suspend fun friendsLatest(): List<CommunityItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(CommunityItem.serializer()), http("GET", "/api/community/friends-latest", null, auth = true))
    }

    /** Die letzten Sessions der Teammitglieder (Home › Team, Web api.teamLatest); `team` = "alle" oder eine Team-ID. */
    suspend fun teamLatest(team: String): List<CommunityItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(CommunityItem.serializer()),
            http("GET", "/api/community/team-latest?team=" + java.net.URLEncoder.encode(team, "UTF-8"), null, auth = true))
    }

    // Tages-Gruppierung (Community/Spot): ein Nutzer+Tag = eine Gruppe (server-seitig).
    suspend fun communitySessionsGrouped(spot: String? = null, limit: Int = 20, offset: Int = 0,
                                         accelOnly: Boolean = true, sport: String? = null,
                                         board: Boolean = false, freunde: Boolean = false,
                                         team: String? = null, foilId: Int? = null): List<CommunityGroup> = withContext(Dispatchers.IO) {
        val sp = if (!spot.isNullOrBlank()) "&spot=" + java.net.URLEncoder.encode(spot, "UTF-8") else ""
        val qs = "?limit=$limit&offset=$offset&accel_only=$accelOnly$sp" + (if (sport != null) "&sport=" + java.net.URLEncoder.encode(sport, "UTF-8") else "") +
            (if (board) "&board=true" else "") + (if (freunde) "&friends=1" else "") +
            // Sessions › Team (Web 02.11.2026): „alle" oder Team-ID, letzte 30 Tage, nur fuer Mitglieder
            (if (team != null) "&team=" + java.net.URLEncoder.encode(team, "UTF-8") else "") +
            (if (foilId != null) "&foil_id=$foilId" else "")   // Filter-Knopf (18.11.2026)
        json.decodeFromString(
            ListSerializer(CommunityGroup.serializer()),
            http("GET", "/api/community/sessions-grouped$qs", null, auth = true),
        )
    }

    // `sport` null = Serverdefault (dort "pumpfoil"); "all" = alle Sportarten.
    suspend fun spotSessions(spot: String, accelOnly: Boolean = true, limit: Int = 50,
                             sport: String? = null, offset: Int = 0): List<CommunityItem> = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(spot, "UTF-8")
        val sp = sport?.let { "&sport=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: ""
        json.decodeFromString(
            ListSerializer(CommunityItem.serializer()),
            http("GET", "/api/community/spot-sessions?spot=$s&accel_only=$accelOnly&limit=$limit&offset=$offset$sp", null, auth = true),
        )
    }

    suspend fun history(): List<HistoryPoint> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(HistoryPoint.serializer()), http("GET", "/api/sessions/history", null, auth = true))
    }

    /** Alle Spots mit eigenen Sessions samt Zahlen (Home › Spots, „Alle"-Kacheln, 04.11.2026). */
    suspend fun mySpotsStats(): List<MeinSpot> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(MeinSpot.serializer()), http("GET", "/api/sessions/my-spots-stats", null, auth = true))
    }

    suspend fun mySpots(): List<SpotCount> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(SpotCount.serializer()), http("GET", "/api/sessions/my-spots", null, auth = true))
    }

    suspend fun spotTracks(spot: String): List<SpotTrack> = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(spot, "UTF-8")
        json.decodeFromString(ListSerializer(SpotTrack.serializer()), http("GET", "/api/sessions/spot-tracks?spot=$s", null, auth = true))
    }

    // `period` (today|10d|30d|365d|all) wirkt auf Rekorde UND Gesamtwerte — beides kommt aus
    // derselben Abfrage, "30 Tage" heisst also auch Foiling/Pumps der letzten 30 Tage.
    // `sport` leer = der Server nimmt die haeufigste Sportart des Nutzers und sagt in der Antwort,
    // welche es war (plus die Auswahlliste).
    suspend fun stats(accelOnly: Boolean = true, period: String = "all", sport: String? = null): OverallStats = withContext(Dispatchers.IO) {
        val s = sport?.let { "&sport=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: ""
        json.decodeFromString(OverallStats.serializer(),
            http("GET", "/api/sessions/stats?accel_only=$accelOnly&period=$period$s", null, auth = true))
    }

    // --- Community-Social-Feed ------------------------------------------------------------
    // Der gemeinsame Feed aller freigegebenen Kanaele. Seitenweise (`offset`), damit die
    // Community-Seite nicht Hunderte Kacheln auf einmal laedt.
    suspend fun socialFeed(limit: Int = 24, offset: Int = 0): List<SocialItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(SocialItem.serializer()),
            http("GET", "/api/social/feed?limit=$limit&offset=$offset", null, auth = true))
    }

    // Video als themenfremd melden. Der Zaehler geht hoch, sichtbar bleibt es — die
    // Entscheidung trifft der Admin (bewusst kein Auto-Ausblenden ab N Meldungen).
    suspend fun socialReport(itemId: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/social/item/$itemId/report", null, auth = true); Unit
    }

    suspend fun socialMine(): SocialChannelState = withContext(Dispatchers.IO) {
        json.decodeFromString(SocialChannelState.serializer(), http("GET", "/api/social/mine", null, auth = true))
    }

    // Kanal eintragen oder aendern. Landet IMMER erst als `pendingUrl` — ein schon
    // freigegebener Kanal bleibt live, bis die Aenderung genehmigt ist.
    suspend fun socialSetChannel(url: String): SocialChannelState = withContext(Dispatchers.IO) {
        json.decodeFromString(SocialChannelState.serializer(),
            http("PUT", "/api/social/mine", buildJsonObject { put("url", url) }.toString(), auth = true))
    }

    suspend fun socialRemoveChannel(): SocialChannelState = withContext(Dispatchers.IO) {
        json.decodeFromString(SocialChannelState.serializer(), http("DELETE", "/api/social/mine", null, auth = true))
    }

    // Dieselben Kennzahlen je Foil (Startseite, Block unter den Kacheln). Fehlt die Antwort,
    // bleibt der Block einfach leer — er ist eine Ergaenzung, kein Pflichtteil der Startseite.
    suspend fun statsByFoil(accelOnly: Boolean = true, period: String = "all", sport: String? = null): List<FoilStatsGroup> = withContext(Dispatchers.IO) {
        val s = sport?.let { "&sport=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: ""
        json.decodeFromString(ListSerializer(FoilStatsGroup.serializer()),
            http("GET", "/api/sessions/stats-by-foil?accel_only=$accelOnly&period=$period$s", null, auth = true))
    }

    // Trainingskurve. `sport` leer = der Server nimmt die haeufigste Sportart des Nutzers.
    suspend fun hrProgress(sport: String? = null, grid: Boolean = false): HrProgress = withContext(Dispatchers.IO) {
        val teile = buildList {
            sport?.let { add("sport=" + java.net.URLEncoder.encode(it, "UTF-8")) }
            if (grid) add("grid=1")
        }
        val s = if (teile.isEmpty()) "" else "?" + teile.joinToString("&")
        json.decodeFromString(HrProgress.serializer(),
            http("GET", "/api/sessions/hr-progress$s", null, auth = true))
    }

    // Hat der Nutzer mind. einen Lauf mit Beschleunigungsdaten? -> Default des
    // „nur Accel | alle"-Umschalters (siehe AccelDefault.kt / web useAccelDefault.ts).
    suspend fun hasAccel(): Boolean = withContext(Dispatchers.IO) {
        val r = json.parseToJsonElement(http("GET", "/api/sessions/has-accel", null, auth = true))
        r.jsonObject["has_accel"]?.jsonPrimitive?.booleanOrNull ?: false
    }

    // Alle eigenen AUSSORTIERTEN Sessions löschen (Server erzwingt owner+other). -> Anzahl.
    suspend fun deleteAllOtherSessions(): Int = withContext(Dispatchers.IO) {
        val r = json.parseToJsonElement(http("DELETE", "/api/sessions/other/all", null, auth = true))
        r.jsonObject["deleted"]?.jsonPrimitive?.intOrNull ?: 0
    }

    suspend fun deleteSession(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/sessions/$id", null, auth = true)
    }

    // Daumen-hoch auf eine Chat-Nachricht umschalten -> neuer Zustand + Anzahl.
    suspend fun chatLike(messageId: Int): Pair<Boolean, Int> = withContext(Dispatchers.IO) {
        val r = json.parseToJsonElement(http("POST", "/api/chat/$messageId/like", null, auth = true)).jsonObject
        Pair(r["liked"]?.jsonPrimitive?.booleanOrNull ?: false, r["like_count"]?.jsonPrimitive?.intOrNull ?: 0)
    }

    // Melde-Zaehler + eigene Stimmen einer Session. Beide Endpunkte (GET social, POST vote) liefern
    // dieselben Felder, deshalb ein gemeinsamer Rueckgabetyp; unbekannte Felder ignoriert der Parser.
    @kotlinx.serialization.Serializable
    data class VoteState(
        val fake_count: Int = 0, val my_fake: Boolean = false,
        val inappropriate_count: Int = 0, val my_inappropriate: Boolean = false,
        val blocked_media: Int = 0,   // gesperrte Fotos + Videos (Hinweis, 12.11.2026; nur GET social)
    )

    // Medium melden (12.11.2026, Web Home.tsx): das Foto/Video, nicht die Session. Ab 3 Meldungen gesperrt.
    // Rueckgabe: ist es jetzt ausgeblendet?
    suspend fun reportMedia(art: String, id: Int): Boolean = withContext(Dispatchers.IO) {
        val r = json.parseToJsonElement(http("POST", "/api/community/media/$art/$id/report", null, auth = true)).jsonObject
        r["hidden"]?.jsonPrimitive?.booleanOrNull ?: false
    }

    suspend fun sessionVotes(id: Int): VoteState = withContext(Dispatchers.IO) {
        json.decodeFromString(VoteState.serializer(), http("GET", "/api/community/sessions/$id/social", null, auth = true))
    }

    // Sportart-Klassifikation (docs/sport-classification.md). Drei getrennte Rollen:
    // flagNotPumpfoil = FREMDE Session melden (Server lehnt eigene mit 400 ab),
    // setClassification = Besitzer/Admin ordnet zu (409, wenn der Besitzer nach einer Meldung
    // zurück auf pumpfoil/ok will — dafür ist der Widerspruch da), appeal = Widerspruch.
    suspend fun flagNotPumpfoil(id: Int, note: String? = null): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject { if (!note.isNullOrBlank()) put("note", note) }
        http("POST", "/api/sessions/$id/not-pumpfoil", body.toString(), auth = true)
    }

    suspend fun windHinweisWeg(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/sessions/$id/wind-hinweis-weg", "{}", auth = true); Unit
    }
    suspend fun setClassification(id: Int, sport: String? = null, dataQuality: String? = null): Unit =
        withContext(Dispatchers.IO) {
            val body = buildJsonObject {
                if (sport != null) put("sport", sport)
                if (dataQuality != null) put("data_quality", dataQuality)
            }
            http("PUT", "/api/sessions/$id/classification", body.toString(), auth = true)
        }

    suspend fun appealClassification(id: Int, text: String): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/sessions/$id/appeal", buildJsonObject { put("text", text) }.toString(), auth = true)
    }

    suspend fun setCaption(id: Int, caption: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/sessions/$id/meta", buildJsonObject { put("caption", caption) }.toString(), auth = true)
    }

    // Stab-Katalog (sichtbar = oeffentliche Eintraege + eigene) und eigene Boards.
    // Eigene Uhr-Layouts (gestaltet wird in der PWA; die App zeigt/waehlt sie nur).
    suspend fun watchLayouts(): List<WatchLayoutBrief> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(WatchLayoutBrief.serializer()), http("GET", "/api/layouts", null, auth = true))
    }

    // Community-Galerie: veroeffentlichte Layouts anderer (+ eigene). sort=used rankt nach
    // TATSAECHLICHER Nutzung, nicht nach Kopien — damit steht oben, was sich bewaehrt hat.
    suspend fun communityLayouts(sort: String = "used"): List<WatchLayoutBrief> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(WatchLayoutBrief.serializer()),
            http("GET", "/api/layouts/community?sort=$sort&limit=60", null, auth = true))
    }

    // Fremdes Layout in die eigenen kopieren. Ausdruecklich OHNE Groessen-/Form-Schranke: die
    // Koordinaten sind relativ, jedes Layout passt auf jede Uhr.
    suspend fun copyLayout(id: Int): WatchLayoutBrief = withContext(Dispatchers.IO) {
        json.decodeFromString(http("POST", "/api/layouts/$id/copy", "{}", auth = true))
    }

    suspend fun stabBrands(): List<String> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(String.serializer()), http("GET", "/api/stabs/brands", null, auth = true))
    }

    suspend fun stabCreate(brand: String, model: String, size: String): StabBrief = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("brand", brand); put("model", model); put("size", size) }
        json.decodeFromString(StabBrief.serializer(), http("POST", "/api/stabs", body.toString(), auth = true))
    }

    suspend fun stabDelete(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/stabs/$id", null, auth = true); Unit
    }

    suspend fun boardCreate(name: String, volumeL: Double?, lengthCm: Double?): BoardBrief = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            put("name", name)
            if (volumeL == null) put("volume_l", JsonNull) else put("volume_l", volumeL)
            if (lengthCm == null) put("length_cm", JsonNull) else put("length_cm", lengthCm)
        }
        json.decodeFromString(BoardBrief.serializer(), http("POST", "/api/boards", body.toString(), auth = true))
    }

    /** Board nachtraeglich bearbeiten (Nutzer-Feedback 16.10.2026: zwei gleich benannte Boards). */
    suspend fun boardUpdate(id: Int, name: String, volumeL: Double?, lengthCm: Double?): BoardBrief = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            put("name", name)
            if (volumeL == null) put("volume_l", JsonNull) else put("volume_l", volumeL)
            if (lengthCm == null) put("length_cm", JsonNull) else put("length_cm", lengthCm)
        }
        json.decodeFromString(BoardBrief.serializer(), http("PUT", "/api/boards/$id", body.toString(), auth = true))
    }

    suspend fun boardDelete(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/boards/$id", null, auth = true); Unit
    }

    // Wing, Kite & mehr (28.11.2026, server api/ausruestung.py): eigene Liste ohne Katalog; `groesse` nur bei Typen mit Einheit.
    suspend fun ausruestung(): AusruestungDaten = withContext(Dispatchers.IO) {
        json.decodeFromString(AusruestungDaten.serializer(), http("GET", "/api/ausruestung", null, auth = true))
    }

    private fun ausruestungKoerper(typ: String, name: String, groesse: Double?) = buildJsonObject {
        put("typ", typ); put("name", name)
        if (groesse == null) put("groesse", JsonNull) else put("groesse", groesse)
    }

    suspend fun ausruestungAnlegen(typ: String, name: String, groesse: Double?): AusruestungEintrag = withContext(Dispatchers.IO) {
        json.decodeFromString(AusruestungEintrag.serializer(),
            http("POST", "/api/ausruestung", ausruestungKoerper(typ, name, groesse).toString(), auth = true))
    }

    suspend fun ausruestungAendern(id: Int, typ: String, name: String, groesse: Double?): AusruestungEintrag = withContext(Dispatchers.IO) {
        json.decodeFromString(AusruestungEintrag.serializer(),
            http("PUT", "/api/ausruestung/$id", ausruestungKoerper(typ, name, groesse).toString(), auth = true))
    }

    suspend fun ausruestungLoeschen(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/ausruestung/$id", null, auth = true); Unit
    }

    suspend fun stabs(): List<StabBrief> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(StabBrief.serializer()), http("GET", "/api/stabs", null, auth = true))
    }

    suspend fun boards(): List<BoardBrief> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(BoardBrief.serializer()), http("GET", "/api/boards", null, auth = true))
    }

    /** Setup-Teil je Session setzen; null = zurueck auf den Standard des Nutzers.
     *  Nur die uebergebenen Felder werden geaendert (Server prueft model_fields_set). */
    suspend fun setSessionSetup(
        id: Int, stabId: Int? = null, setStab: Boolean = false,
        mastLenCm: Int? = null, setMast: Boolean = false,
        shimDeg: Double? = null, setShim: Boolean = false,
        boardId: Int? = null, setBoard: Boolean = false,
    ): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            if (setStab) { if (stabId == null) put("stab_id", JsonNull) else put("stab_id", stabId) }
            if (setMast) { if (mastLenCm == null) put("mast_len_cm", JsonNull) else put("mast_len_cm", mastLenCm) }
            if (setShim) { if (shimDeg == null) put("shim_deg", JsonNull) else put("shim_deg", shimDeg) }
            if (setBoard) { if (boardId == null) put("board_id", JsonNull) else put("board_id", boardId) }
        }
        http("PUT", "/api/sessions/$id/meta", body.toString(), auth = true)
    }

    // Mehrere Felder einer Session auf einmal (Setup-Popup, 07.10.2026). `body` enthaelt nur, was sich
    // geaendert hat; JsonNull heisst „zurueck auf den Standard des Profils".
    suspend fun setSessionMeta(id: Int, body: JsonObject): Unit = withContext(Dispatchers.IO) {
        if (body.isEmpty()) return@withContext
        http("PUT", "/api/sessions/$id/meta", body.toString(), auth = true)
    }

    // „Sass das Handy am Brett?" — der Server entscheidet, ob gefragt wird.
    suspend fun boardHint(id: Int): BoardHint = withContext(Dispatchers.IO) {
        json.decodeFromString(BoardHint.serializer(), http("GET", "/api/sessions/$id/board-hint", null, auth = true))
    }

    // Lage des Bretts (Nicken/Rollen/Gieren/Hub). `run` = ein Lauf, sonst die ganze Aufnahme;
    // `jeLauf` liefert die Kennzahlen je Lauf mit (ein Abruf fuer die ganze Tabelle), `hz` regelt
    // nur die Aufloesung der Kurven herunter — die Kennzahlen rechnet der Server mit voller Rate.
    // `nurLaeufe` = NUR die Kennzahlen je Lauf, serverseitig gespeichert (lage_cache.py) — sofort statt
    // 5-14 s, fuer die Lauf-Tabellen (13.10.2026). Aeltere Server ignorieren den Parameter nicht: er
    // ist seit 91eb8278 da, und die App spricht nur mit pumpfoil.org.
    suspend fun boardAttitude(id: Int, run: Int? = null, jeLauf: Boolean = false, hz: Int? = null,
                              yawWindowS: Double? = null, nurLaeufe: Boolean = false,
                              vonMs: Long? = null, bisMs: Long? = null): BoardAttitude =
        withContext(Dispatchers.IO) {
            val q = buildList {
                if (run != null) add("run=$run")
                if (jeLauf) add("je_lauf=1")
                if (nurLaeufe) add("nur_laeufe=1")
                if (hz != null) add("hz=$hz")
                if (yawWindowS != null) add("yaw_window_s=$yawWindowS")
                // Freies Fenster in Session-ms — fuer Startversuche, die keine Lauf-Nummer haben
                if (run == null && vonMs != null && bisMs != null) { add("from_ms=$vonMs"); add("to_ms=$bisMs") }
            }.joinToString("&")
            json.decodeFromString(BoardAttitude.serializer(),
                http("GET", "/api/sessions/$id/attitude" + (if (q.isNotEmpty()) "?$q" else ""), null, auth = true))
        }

    // Lage-Zahlen aus Aufnahmen MIT DEM HANDY AM BRETT, je Lauflaenge. Leere `gesamt` = keine
    // solche Aufnahme — die Startseite zeigt den Abschnitt dann nicht.
    suspend fun boardAttitudeStats(): BoardAttitudeStats = withContext(Dispatchers.IO) {
        json.decodeFromString(BoardAttitudeStats.serializer(), http("GET", "/api/community/board-attitude", null, auth = true))
    }

    // KI-Zugang (MCP): Adresse + verbundene Programme; Schliessen widerruft deren Zugang.
    suspend fun mcpStatus(): McpStatus = withContext(Dispatchers.IO) {
        json.decodeFromString(McpStatus.serializer(), http("GET", "/api/mcp/status", null, auth = true))
    }
    suspend fun mcpVerbindungSchliessen(clientId: String): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/mcp/verbindungen/" + java.net.URLEncoder.encode(clientId, "UTF-8"), null, auth = true)
        Unit
    }

    // Montage der Aufnahme: "board" | "phone" | "" — nur bei Handy-Aufnahmen (Server prueft).
    suspend fun setPlacement(id: Int, wert: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/sessions/$id/meta", buildJsonObject { put("placement", wert) }.toString(), auth = true)
        Unit
    }

    // „Ort verbergen" fuer EINE Aufnahme: "" = wie im Profil, "show", "hide".
    suspend fun setOrtSichtbarkeit(id: Int, wert: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/sessions/$id/meta", buildJsonObject { put("ort_sichtbarkeit", wert) }.toString(), auth = true)
        Unit
    }

    suspend fun setSessionFoil(id: Int, foilId: Int?): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject { if (foilId == null) put("foil_id", JsonNull) else put("foil_id", foilId) }
        http("PUT", "/api/sessions/$id/meta", body.toString(), auth = true)
    }

    suspend fun labels(id: Int): List<Label> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(Label.serializer()), http("GET", "/api/sessions/$id/labels", null, auth = true))
    }

    suspend fun addLabel(id: Int, startMs: Long, endMs: Long, label: String): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("t_start_ms", startMs); put("t_end_ms", endMs); put("label", label) }.toString()
        http("POST", "/api/sessions/$id/labels", body, auth = true)
    }

    suspend fun deleteLabel(id: Int, labelId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/sessions/$id/labels/$labelId", null, auth = true)
    }

    suspend fun setTrim(id: Int, startMs: Long?, endMs: Long?): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            if (startMs == null) put("trim_start_ms", JsonNull) else put("trim_start_ms", startMs)
            if (endMs == null) put("trim_end_ms", JsonNull) else put("trim_end_ms", endMs)
        }.toString()
        http("PUT", "/api/sessions/$id/trim", body, auth = true)
    }

    // ---- Lauf / Zeitbereich aussortieren (Besitzer oder Admin) -------------------------------
    // Der Server speichert das ZEITFENSTER (nicht den Index) und rechnet die Session danach neu;
    // die Antwort ist die komplette, frische Session (wie GET /api/sessions/{id}). Rohdaten
    // bleiben liegen, alles umkehrbar (includeRange).

    /** Einen Lauf aus der Auswertung nehmen. runIndex = 0-basierte Zeile der Lauf-Tabelle,
     *  die DIESER Nutzer sieht. */
    suspend fun excludeRun(id: Int, runIndex: Int): SessionDetail = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("run_index", runIndex) }.toString()
        sessionLesen(
            http("POST", "/api/sessions/$id/runs/exclude", body, auth = true))
    }

    /** Freies Zeitfenster aussortieren; startMs/endMs sind ms ab Session-Start (wie trim_*). */
    suspend fun excludeRange(id: Int, startMs: Long, endMs: Long): SessionDetail = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("start_ms", startMs); put("end_ms", endMs) }.toString()
        sessionLesen(
            http("POST", "/api/sessions/$id/runs/exclude", body, auth = true))
    }

    /** Aussortiertes Fenster wieder aufnehmen; rangeIndex = Position in excluded_ranges. */
    suspend fun includeRange(id: Int, rangeIndex: Int): SessionDetail = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("range_index", rangeIndex) }.toString()
        sessionLesen(
            http("POST", "/api/sessions/$id/runs/include", body, auth = true))
    }

    /** Fremdkraft-Lauf (Erkennung v2) zurückholen bzw. wieder abtrennen. Zeiten in Session-ms,
     *  genau wie sie in analysis.metrics.fremdkraft_laeufe stehen; Antwort = frische Session. */
    suspend fun keepPoweredRun(id: Int, startMs: Long, endMs: Long, keep: Boolean): SessionDetail =
        withContext(Dispatchers.IO) {
            val body = buildJsonObject { put("start_ms", startMs); put("end_ms", endMs); put("keep", keep) }.toString()
            sessionLesen(
                http("POST", "/api/sessions/$id/powered-runs/keep", body, auth = true))
        }

    suspend fun spots(accelOnly: Boolean = true, freunde: Boolean = false): SpotsList = withContext(Dispatchers.IO) {
        json.decodeFromString(SpotsList.serializer(), http("GET", "/api/community/spots?accel_only=$accelOnly" + (if (freunde) "&friends=1" else ""), null, auth = true))
    }

    /**
     * Community-Rekorde. Mit `spot` nur die dieses Spots — dann kommen ALLE Zeitfenster in einem
     * Aufruf, was der Rueckfall "10 Tage, sonst 30, sonst ein Jahr, sonst alles" braucht
     * (`/community/spot-records` liefert immer nur EIN Fenster).
     */
    suspend fun communityRecords(
        accelOnly: Boolean = true,
        foilBand: String = "all",
        spot: String? = null,
        // Sportart der Rekorde; null = Serverdefault „pumpfoil" (Community-Seite, Foil-Detail).
        sport: String? = null,
        freunde: Boolean = false,
        // Region nach Nationalitaet (05.11.2026, server app/regionen.py): "all" | "k:eu" … | "PL".
        region: String = "all",
    ): Map<String, PeriodRecords> = withContext(Dispatchers.IO) {
        json.decodeFromString(
            MapSerializer(String.serializer(), PeriodRecords.serializer()),
            http("GET", buildString {
            append("/api/community/records?accel_only=$accelOnly&foil_band=$foilBand")
            if (!spot.isNullOrBlank()) append("&spot=" + java.net.URLEncoder.encode(spot, "UTF-8"))
            if (!sport.isNullOrBlank()) append("&sport=" + java.net.URLEncoder.encode(sport, "UTF-8"))
            if (freunde) append("&friends=1")
            if (region != "all") append("&region=" + java.net.URLEncoder.encode(region, "UTF-8"))
        }, null, auth = true),
        )
    }

    @kotlinx.serialization.Serializable
    data class RegionWahl(val key: String = "", val fahrer: Int = 0, val teams: Int = 0)
    @kotlinx.serialization.Serializable
    data class Regionen(val regionen: List<RegionWahl> = emptyList(), val ich: String? = null)
    /** Waehlbare Regionen der Rangliste (ab 3 Fahrern bzw. 2 Teams) und die eigene Nationalitaet. */
    suspend fun communityRegionen(period: String, sport: String): Regionen = withContext(Dispatchers.IO) {
        json.decodeFromString(Regionen.serializer(), http("GET",
            "/api/community/regionen?period=$period&sport=" + java.net.URLEncoder.encode(sport, "UTF-8"), null, auth = true))
    }

    /** Die Foil-Baender fuer die Auswahl „vergleichbare Foils" — mit Session- und Fahrerzahl. */
    suspend fun foilBands(accelOnly: Boolean = true, freunde: Boolean = false): List<FoilBand> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(FoilBand.serializer()),
            http("GET", "/api/community/foil-bands?accel_only=$accelOnly" + (if (freunde) "&friends=1" else ""), null, auth = true))
    }

    // accelOnly=false wie die PWA (Spots.tsx) — sonst fehlen GPS-only-Spots (z. B. Frankreich).
    // `sport` wie in der PWA (Spots.tsx, 27.09.2026): die Zahl je Spot zaehlt dann nur diese
    // Sportart; "all" ist auch der Serverdefault.
    /**
     * Gruene Spots „gerade aktiv" (PWA `api.spotActive`, 14.10.2026; Regeln: server
     * devices.aktive_spots). `first` = spot_ids, die EINZELN gruen werden duerfen; `second` = kleine
     * Spots in einer aktiven Gegend — die faerben nur ein Buendel, nie den Spot selbst.
     * Spots, an denen gerade ein FREUND pumpt (15.10.2026), stehen mit in `first`: die werden auch
     * unter der Schwelle gruen — der Server liefert `friends` nur an bestaetigte Freunde.
     */
    suspend fun spotActive(): Pair<Set<Int>, Set<Int>> = withContext(Dispatchers.IO) {
        val o = org.json.JSONObject(http("GET", "/api/community/spot-active", null, auth = true))
        fun ids(k: String): Set<Int> = o.optJSONArray(k)?.let { a -> (0 until a.length()).map { a.getInt(it) }.toSet() } ?: emptySet()
        val fr = o.optJSONArray("friends")
        val freundSpots = if (fr == null) emptySet() else (0 until fr.length()).mapNotNull {
            fr.getJSONObject(it).let { f -> if (f.isNull("spot_id")) null else f.getInt("spot_id") }
        }.toSet()
        (ids("spots") + freundSpots) to ids("area")
    }

    /** Heatmap (app/heatmap.py): Zellen im Ausschnitt, fuer alle gleich. `art` foil = auf dem Foil,
     *  start = Startpunkte; `sport` all oder eine Sportart (seit 16.10. alle Sportarten mit Laeufen). */
    suspend fun heatmap(period: String, z: Int, w: Double, s: Double, e: Double, n: Double,
                        art: String = "foil", sport: String = "all"): HeatAntwort = withContext(Dispatchers.IO) {
        val sp = java.net.URLEncoder.encode(sport, "UTF-8")
        json.decodeFromString(HeatAntwort.serializer(),
            http("GET", "/api/community/heatmap?period=$period&z=$z&w=$w&s=$s&e=$e&n=$n&art=$art&sport=$sp", null, auth = true))
    }

    // --- Routen planen (PWA SpotHeatmap.tsx, 16.10.2026) ---------------------------------------
    /** Verlaessliche Startplaetze eines Spots; mit `umkreisKm` > 0 auch die der Spots im Umkreis. */
    suspend fun spotStartpositionen(spotId: Int, minStarts: Int, minFahrer: Int, sport: String, umkreisKm: Int): List<Startposition> =
        withContext(Dispatchers.IO) {
            val sp = java.net.URLEncoder.encode(sport, "UTF-8")
            val o = json.parseToJsonElement(http("GET",
                "/api/community/spot/$spotId/startpositionen?min_starts=$minStarts&min_fahrer=$minFahrer&sport=$sp&umkreis_km=$umkreisKm",
                null, auth = true)).jsonObject
            json.decodeFromJsonElement(ListSerializer(Startposition.serializer()), o["positionen"] ?: JsonArray(emptyList()))
        }

    /** Wo man selbst an diesem Spot schon gestartet ist (nur eigene Sessions) — gruen in der Planung. */
    suspend fun spotMeineStarts(spotId: Int, sport: String): List<List<Double>> = withContext(Dispatchers.IO) {
        val sp = java.net.URLEncoder.encode(sport, "UTF-8")
        val o = json.parseToJsonElement(http("GET", "/api/community/spot/$spotId/meine_starts?sport=$sp", null, auth = true)).jsonObject
        json.decodeFromJsonElement(ListSerializer(ListSerializer(Double.serializer())), o["starts"] ?: JsonArray(emptyList()))
    }

    /** Gemerkte Routen eines Spots — oeffentlich, nur Datum; `eigeneId` nur bei den eigenen. */
    suspend fun spotRouten(spotId: Int): List<GemerkteRoute> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(GemerkteRoute.serializer()), http("GET", "/api/community/spot/$spotId/routen", null, auth = true))
    }

    /** Alle gemerkten Routen aller Spots (Community), mit Spotname. */
    suspend fun alleRouten(): List<GemerkteRoute> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(GemerkteRoute.serializer()), http("GET", "/api/community/routen", null, auth = true))
    }

    /** Route merken; wirft bei 409 (schon 20 an diesem Spot) eine Exception mit „409" im Text. */
    suspend fun spotRouteMerken(spotId: Int, punkte: List<List<Double>>, einstellungen: JsonObject) = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            put("punkte", JsonArray(punkte.map { p -> JsonArray(p.map { JsonPrimitive(it) }) }))
            put("einstellungen", einstellungen)
        }
        http("POST", "/api/community/spot/$spotId/routen", body.toString(), auth = true)
    }

    suspend fun spotRouteVergessen(spotId: Int, id: Int) = withContext(Dispatchers.IO) {
        http("DELETE", "/api/community/spot/$spotId/routen/$id", null, auth = true)
    }

    /** Naturschutz-/FFH-Gebiete und Bade-/Fahrverbote im Ausschnitt (Server holt sie aus OSM). */
    suspend fun schutzgebiete(w: Double, s: Double, e: Double, n: Double): SchutzAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(SchutzAntwort.serializer(), http("GET", "/api/community/schutzgebiete?w=$w&s=$s&e=$e&n=$n", null, auth = true))
    }

    /** Windfenster eines Spots (Web api.spotWindfenster, 19.10.2026): Windrichtung der Wind-Sessions in 8 Sektoren. */
    suspend fun spotWindfenster(spotId: Int): SpotWindfenster = withContext(Dispatchers.IO) {
        json.decodeFromString(SpotWindfenster.serializer(), http("GET", "/api/community/spot/$spotId/windfenster", null, auth = true))
    }

    suspend fun spotMap(accelOnly: Boolean = false, sport: String = "all"): List<SpotMapItem> = withContext(Dispatchers.IO) {
        val sp = java.net.URLEncoder.encode(sport, "UTF-8")
        json.decodeFromString(ListSerializer(SpotMapItem.serializer()), http("GET", "/api/community/spot-map?accel_only=$accelOnly&sport=$sp", null, auth = true))
    }

    // Sportarten mit mindestens einem sichtbaren Lauf (all time) — fuer die Sportart-Auswahl der
    // Sessions-Liste und der Spot-Karte (wie `api.communitySports` in der PWA).
    // `spot`: nur die Sportarten dieses Spots (Sessions statt Laeufe; Filter-Knoepfe der Spot-Seite, 28.10.2026).
    suspend fun communitySports(spot: String? = null): List<SportRuns> = withContext(Dispatchers.IO) {
        val q = spot?.let { "?spot=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: ""
        json.decodeFromString(ListSerializer(SportRuns.serializer()), http("GET", "/api/community/sports$q", null, auth = true))
    }

    // Spot-Vergleich (wie SpotCompare.tsx): accelOnly=false, damit GPS-only-Spots mitzaehlen —
    // dieselbe Wahl wie bei der Spot-Karte, sonst verschwinden ganze Regionen aus dem Vergleich.
    suspend fun spotCompare(period: String = "10d", accelOnly: Boolean = false): List<SpotAgg> = withContext(Dispatchers.IO) {
        val o = json.parseToJsonElement(
            http("GET", "/api/community/spot-compare?period=$period&accel_only=$accelOnly", null, auth = true)
        ).jsonObject["spots"] ?: return@withContext emptyList()
        json.decodeFromJsonElement(ListSerializer(SpotAgg.serializer()), o)
    }

    suspend fun chatRooms(): List<ChatRoom> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(ChatRoom.serializer()), http("GET", "/api/chat/rooms", null, auth = true))
    }

    suspend fun leaders(period: String = "all", accelOnly: Boolean = true, foilBand: String = "all", freunde: Boolean = false,
                        sport: String = "pumpfoil", spot: String? = null, region: String = "all"): Leaders = withContext(Dispatchers.IO) {
        // spot: dieselben Bestenlisten nur an einem Spot (Spot-Seite, Web 0fc2eba8)
        json.decodeFromString(Leaders.serializer(), http("GET", "/api/community/leaders?period=$period&accel_only=$accelOnly&foil_band=$foilBand" +
            "&sport=" + java.net.URLEncoder.encode(sport, "UTF-8") + (if (freunde) "&friends=1" else "") +
            (spot?.let { "&spot=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: "") +
            (if (region != "all") "&region=" + java.net.URLEncoder.encode(region, "UTF-8") else ""), null, auth = true))
    }

    suspend fun latestPhotos(limit: Int = 8, freunde: Boolean = false): List<MediaItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(MediaItem.serializer()), http("GET", "/api/community/latest-photos?limit=$limit" + (if (freunde) "&friends=1" else ""), null, auth = true))
    }

    suspend fun topLiked(period: String = "all", limit: Int = 5, freunde: Boolean = false): List<CommunityItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(CommunityItem.serializer()), http("GET", "/api/community/top-liked?period=$period&limit=$limit" + (if (freunde) "&friends=1" else ""), null, auth = true))
    }

    /** Meist kommentiert (Web api.topCommented): Zeitraum gilt fuer die Kommentare, nicht fuers Fahrtdatum. */
    suspend fun topCommented(period: String = "all", limit: Int = 5, freunde: Boolean = false): List<CommunityItem> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(CommunityItem.serializer()), http("GET", "/api/community/top-commented?period=$period&limit=$limit" + (if (freunde) "&friends=1" else ""), null, auth = true))
    }

    suspend fun spotRecords(spot: String, period: String = "all", accelOnly: Boolean = true, freunde: Boolean = false): PeriodRecords = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(spot, "UTF-8")
        json.decodeFromString(PeriodRecords.serializer(), http("GET", "/api/community/spot-records?spot=$s&period=$period&accel_only=$accelOnly" + (if (freunde) "&friends=1" else ""), null, auth = true))
    }

    suspend fun spotWeather(spot: String): SpotWeather = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(spot, "UTF-8")
        json.decodeFromString(SpotWeather.serializer(), http("GET", "/api/community/spot/weather?spot=$s", null, auth = true))
    }

    suspend fun chatLatest(scope: String, limit: Int = 30): List<ChatMsg> = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(scope, "UTF-8")
        json.decodeFromString(ListSerializer(ChatMsg.serializer()), http("GET", "/api/chat?scope=$s&limit=$limit", null, auth = true))
    }

    // `photoIds`: vorher per uploadChatPhoto hochgeladene Bilder (vorerst nur Admins); die
    // Nachricht darf dann auch ganz ohne Text sein.
    suspend fun chatPost(scope: String, text: String, photoIds: List<Int> = emptyList(), replyTo: Int? = null): ChatMsg = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(scope, "UTF-8")
        val body = buildJsonObject {
            put("text", text)
            if (replyTo != null) put("reply_to", replyTo)
            if (photoIds.isNotEmpty()) put("photo_ids", kotlinx.serialization.json.JsonArray(photoIds.map { kotlinx.serialization.json.JsonPrimitive(it) }))
        }.toString()
        json.decodeFromString(ChatMsg.serializer(), http("POST", "/api/chat?scope=$s", body, auth = true))
    }

    // Neue Nachrichten seit `after` (für Live-Polling).
    // Alle Nachrichten von `fromId` bis vor `before`, aufsteigend (max. 500) — fuer den Sprung zu einem
    // zitierten Original, das noch nicht geladen ist (Server seit 13.10.2026).
    suspend fun chatRange(scope: String, fromId: Int, before: Int): List<ChatMsg> = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(scope, "UTF-8")
        json.decodeFromString(ListSerializer(ChatMsg.serializer()), http("GET", "/api/chat?scope=$s&from_id=$fromId&before=$before", null, auth = true))
    }

    suspend fun chatSince(scope: String, after: Int): List<ChatMsg> = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(scope, "UTF-8")
        json.decodeFromString(ListSerializer(ChatMsg.serializer()), http("GET", "/api/chat?scope=$s&after=$after", null, auth = true))
    }

    // Fremde Nachricht melden.
    suspend fun chatReport(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/chat/$id/report", null, auth = true)
    }

    // Admin: Nachricht aus-/einblenden.
    suspend fun chatHide(id: Int, hidden: Boolean): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/chat/$id/hide", buildJsonObject { put("hidden", hidden) }.toString(), auth = true)
    }

    // Admin: Nutzer für Chats stummschalten (readonly).
    suspend fun chatSetReadonly(userId: Int, readonly: Boolean): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/chat/moderation/readonly", buildJsonObject { put("user_id", userId); put("readonly", readonly) }.toString(), auth = true)
    }

    // Raum abonnieren/abbestellen (Push); gibt den neuen push-Zustand zurück.
    suspend fun chatSubscribe(scope: String, on: Boolean): Boolean = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("scope", scope); put("on", on) }.toString()
        val resp = http("POST", "/api/chat/subscribe", body, auth = true)
        json.parseToJsonElement(resp).jsonObject["push"]?.jsonPrimitive?.booleanOrNull ?: on
    }

    suspend fun chatLeave(scope: String): Unit = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(scope, "UTF-8")
        http("POST", "/api/chat/leave?scope=$s", null, auth = true)
    }

    // Raum-Zustand (push abonniert? verlassen? letzte gelesene id).
    suspend fun chatRoomState(scope: String): ChatState = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(scope, "UTF-8")
        json.decodeFromString(ChatState.serializer(), http("GET", "/api/chat/state?scope=$s", null, auth = true))
    }

    // Lesestand setzen (für Unread auf der Startseite).
    suspend fun chatMarkRead(scope: String, upTo: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/chat/read", buildJsonObject { put("scope", scope); put("up_to", upTo) }.toString(), auth = true)
    }

    // --- 1:1-Direktnachrichten + Blockieren ---
    // Gruener Online-Punkt (OnlineStatus in Online.kt): welche dieser Nutzer sind gerade online?
    // Hoechstens 200 IDs je Aufruf (Server-Grenze). Blockierte, Abgeschaltete, unter 13 meldet er nie.
    // Supporter-Badge (23.10.2026): Stufe 1-3 je sichtbarem Supporter unter diesen IDs.
    suspend fun supporterStufen(ids: List<Int>): Map<Int, Int> = withContext(Dispatchers.IO) {
        val r = json.parseToJsonElement(http("GET", "/api/supporter?ids=${ids.joinToString(",")}", null, auth = true)).jsonObject
        r["stufen"]?.jsonObject?.mapNotNull { (k, v) -> k.toIntOrNull()?.let { it to (v.jsonPrimitive.intOrNull ?: 0) } }?.toMap() ?: emptyMap()
    }

    suspend fun chatOnline(ids: List<Int>): List<Int> = withContext(Dispatchers.IO) {
        val r = json.parseToJsonElement(http("GET", "/api/chat/online?ids=${ids.joinToString(",")}", null, auth = true)).jsonObject
        r["online"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull } ?: emptyList()
    }

    // Oeffentliche Foiler-Seite EINES Nutzers. Was drinsteht, entscheidet der Server anhand der
    // Schalter des Nutzers (`zeigt`); die App filtert nichts nach.
    // Erfolg auf dem Foil im Verlauf (20.10.2026): Zaehler je Session, flaches JSON (Schluessel je Sportart).
    suspend fun sportVerlauf(): List<kotlinx.serialization.json.JsonObject> = withContext(Dispatchers.IO) {
        json.decodeFromString(kotlinx.serialization.builtins.ListSerializer(kotlinx.serialization.json.JsonObject.serializer()),
            http("GET", "/api/sessions/sport-verlauf", null, auth = true))
    }

    suspend fun sportRekorde(period: String = "all"): SportRekordeAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(SportRekordeAntwort.serializer(), http("GET", "/api/sessions/sport-rekorde?period=$period", null, auth = true))
    }

    // `als` nur auf der EIGENEN Seite (Home › Profil, 04.11.2026): "freunde" | "alle" = Vorschau, wie andere sie sehen.
    suspend fun foilerProfil(userId: Int, als: String? = null): FoilerProfil = withContext(Dispatchers.IO) {
        json.decodeFromString(FoilerProfil.serializer(),
            http("GET", "/api/community/foiler/$userId" + (als?.let { "?als=$it" } ?: ""), null, auth = true))
    }

    // Freunde (15.10.2026, PWA Friends.tsx). Regeln und was eine Freundschaft freigibt: server
    // app/freunde.py — die App entscheidet nichts, sie zeigt nur den Stand.
    suspend fun friends(): FreundeListe = withContext(Dispatchers.IO) {
        json.decodeFromString(FreundeListe.serializer(), http("GET", "/api/friends", null, auth = true))
    }
    /** Nur „wer von meinen Freunden pumpt gerade wo" — Startseite (FreundePumpenZeile). */
    suspend fun friendsActive(): List<FreundKurz> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(FreundKurz.serializer()), http("GET", "/api/friends/active", null, auth = true))
    }
    suspend fun friendsCount(): Int = withContext(Dispatchers.IO) {
        org.json.JSONObject(http("GET", "/api/friends/count", null, auth = true)).optInt("incoming", 0)
    }
    /** Neuer Stand aus MEINER Sicht: "freund" | "angefragt" | null. */
    private fun freundStatus(text: String): String? =
        org.json.JSONObject(text).let { if (it.isNull("status")) null else it.optString("status") }
    suspend fun friendRequest(userId: Int): String? = withContext(Dispatchers.IO) {
        freundStatus(http("POST", "/api/friends/$userId/request", null, auth = true))
    }
    suspend fun friendAccept(userId: Int): String? = withContext(Dispatchers.IO) {
        freundStatus(http("POST", "/api/friends/$userId/accept", null, auth = true))
    }
    suspend fun friendDecline(userId: Int): String? = withContext(Dispatchers.IO) {
        freundStatus(http("POST", "/api/friends/$userId/decline", null, auth = true))
    }
    suspend fun friendRemove(userId: Int): String? = withContext(Dispatchers.IO) {
        freundStatus(http("DELETE", "/api/friends/$userId", null, auth = true))
    }

    suspend fun chatDmOpen(userId: Int): DmOpen = withContext(Dispatchers.IO) {
        json.decodeFromString(DmOpen.serializer(), http("GET", "/api/chat/dm?user_id=$userId", null, auth = true))
    }
    suspend fun chatSearchUsers(q: String): List<DmUser> = withContext(Dispatchers.IO) {
        val s = java.net.URLEncoder.encode(q, "UTF-8")
        json.decodeFromString(ListSerializer(DmUser.serializer()), http("GET", "/api/chat/users?q=$s", null, auth = true))
    }
    suspend fun chatAllSpots(): List<SpotChat> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(SpotChat.serializer()), http("GET", "/api/chat/all-spots", null, auth = true))
    }
    suspend fun chatBlock(userId: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/chat/block", buildJsonObject { put("user_id", userId) }.toString(), auth = true)
    }
    suspend fun chatUnblock(userId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/chat/block/$userId", null, auth = true)
    }
    suspend fun chatBlocks(): List<DmUser> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(DmUser.serializer()), http("GET", "/api/chat/blocks", null, auth = true))
    }

    // Session-Übertragung an einen anderen Nutzer.
    suspend fun transferInitiate(sessionId: Int, toUserId: Int): Transfer = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("session_id", sessionId); put("to_user_id", toUserId) }.toString()
        json.decodeFromString(Transfer.serializer(), http("POST", "/api/transfers", body, auth = true))
    }
    suspend fun transfersIncoming(): List<Transfer> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(Transfer.serializer()), http("GET", "/api/transfers/incoming", null, auth = true))
    }
    suspend fun transferForSession(sessionId: Int): Transfer? = withContext(Dispatchers.IO) {
        val r = http("GET", "/api/transfers/for-session/$sessionId", null, auth = true)
        val obj = json.parseToJsonElement(r).jsonObject
        if (obj["id"] == null) null else json.decodeFromString(Transfer.serializer(), r)
    }
    suspend fun transferAccept(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/transfers/$id/accept", null, auth = true)
    }
    suspend fun transferDecline(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/transfers/$id/decline", null, auth = true)
    }
    suspend fun transferCancel(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/transfers/$id", null, auth = true)
    }
    suspend fun transferFriends(): List<DmUser> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(DmUser.serializer()), http("GET", "/api/transfers/friends", null, auth = true))
    }

    // Öffentlicher News-Banner (DB-gesteuert, kein Auth nötig).
    // Sportarten-Liste (oeffentlich, server/app/data/sportarten.json) — roh, Sportarten.kt parst und merkt sie.
    suspend fun appSportsRoh(): String = withContext(Dispatchers.IO) { http("GET", "/api/app/sports", null, auth = false) }

    suspend fun newsBanner(): NewsBanner = withContext(Dispatchers.IO) {
        json.decodeFromString(NewsBanner.serializer(), http("GET", "/api/app/news", null, auth = false))
    }

    // Changelog + Release-Stand (oeffentlich, wie web Changelog.tsx) — ChangelogScreen.kt, 12.10.2026.
    suspend fun changelog(): ChangelogAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(ChangelogAntwort.serializer(), http("GET", "/api/app/changelog", null, auth = false))
    }

    suspend fun releaseStand(): ReleaseStand = withContext(Dispatchers.IO) {
        // ohne_sport=1: den Sportarten-Stand zeigt die App als eigenen Abschnitt (sportStand()).
        json.decodeFromString(ReleaseStand.serializer(), http("GET", "/api/app/releases?ohne_sport=1", null, auth = false))
    }

    // Stand der Auswertung je Sportart fuer die Changelog-Seite (19.10.2026).
    suspend fun securityReviews(): SecurityReviews = withContext(Dispatchers.IO) {
        json.decodeFromString(SecurityReviews.serializer(), http("GET", "/api/app/security-reviews", null, auth = false))
    }

    suspend fun sportStand(): SportStand = withContext(Dispatchers.IO) {
        json.decodeFromString(SportStand.serializer(), http("GET", "/api/app/sport-status", null, auth = false))
    }

    // Teilbare Session-Card (server-gerendertes PNG). Params spiegeln web/ShareDialog:
    // color=cyan|speed|hr, stats=komma-Keys, bg=navy, track=0|1, title, shade=light|dark.
    /**
     * Teilen-Bild vom Server. `bg`: "navy" | "transparent" (Foto kommt lokal drueber) |
     * "karte" | "satellit".
     *
     * `dim` NUR bei Karten-Hintergrund mitgeben — dort legt der SERVER den Schleier ins Bild
     * (beim Foto zeichnet ihn die App selbst, s. `composeCard`). `dim = -1` heisst „messen":
     * der Server sucht die passende Staerke und meldet sie in `X-Card-Dim` zurueck, damit der
     * Regler an der gemessenen statt an einer geratenen Stelle steht (wie die PWA).
     *
     * Rueckgabe: Bild + gemessener Schleier (null, wenn der Server keinen gemeldet hat).
     */
    suspend fun shareCard(
        id: Int, color: String, stats: List<String>, track: Boolean, title: String, shade: String,
        bg: String = "navy", highlight: Int = -1, dim: Float? = null,
    ): Pair<ByteArray, Float?> = withContext(Dispatchers.IO) {
        val q = StringBuilder("?color=$color&bg=$bg&track=${if (track) 1 else 0}&shade=$shade")
        // "none" = explizit KEINE Stats (sonst interpretiert der Server "leer" als Default=alle) — #36.
        q.append("&stats=").append(java.net.URLEncoder.encode(if (stats.isEmpty()) "none" else stats.joinToString(","), "UTF-8"))
        if (title.isNotBlank()) q.append("&title=").append(java.net.URLEncoder.encode(title.trim(), "UTF-8"))
        if (track && highlight >= 0) q.append("&highlight=$highlight")
        dim?.let { q.append("&dim=").append(it) }
        // Sprache der Beschriftung: was der Mensch gerade SIEHT, nicht was im Profil steht.
        q.append("&lang=").append(java.net.URLEncoder.encode(I18n.lang, "UTF-8"))
        val (bytes, kopf) = httpBytesMitHeader("/api/sessions/$id/share.png$q", "X-Card-Dim")
        bytes to kopf?.toFloatOrNull()
    }

    /** Eigene Session als Datei: kind = "gpx" | "fit" | "zip" (alle Rohdaten als CSV) | "original" (unveraenderte Quelldatei).
     *  Nur der Besitzer, der Server prueft das. Zweiter Wert = Dateiname vom Server. */
    suspend fun exportSession(id: Int, kind: String): Pair<ByteArray, String?> = withContext(Dispatchers.IO) {
        val (b, cd) = httpBytesMitHeader(if (kind == "original") "/api/sessions/$id/export-original" else "/api/sessions/$id/export.$kind",
            "Content-Disposition")
        b to cd?.let { Regex("filename=\"([^\"]+)\"").find(it)?.groupValues?.get(1) }
    }

    /** Haengengebliebene Aufnahme mit dem abschliessen, was da ist (Web api.finalizeSession). */
    suspend fun finalizeSession(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/sessions/$id/reanalyze", null, auth = true); Unit
    }

    @kotlinx.serialization.Serializable
    data class IntegrationStatus(val available: Boolean = false, val linked: Boolean = false, val last_sync_at: String? = null,
                                 // COROS (19.10.2026): Erneuerung abgelehnt -> „Verbindung abgelaufen“ + Neu verbinden.
                                 val expired: Boolean = false,
                                 // Garmin (05.11.2026): Teilen in Garmin Connect ausgeschaltet -> false.
                                 val activity_export: Boolean = true,
                                 // Garmin (23.12.2026): Garmin nimmt gerade vermutlich keine neuen Verknuepfungen an -> Hinweis auf der Karte.
                                 val limit: Boolean = false)

    @kotlinx.serialization.Serializable
    private data class ConnectResp(val authorize_url: String = "")

    @kotlinx.serialization.Serializable
    data class SyncResp(val imported: Int = 0, val skipped: Int = 0, val message: String? = null, val ok: Boolean = true)

    /**
     * Stand eines im Hintergrund laufenden Konto-Imports (`GET .../sync-progress`).
     *
     * Der Import läuft serverseitig weiter, nachdem `POST /sync` zurückkam — sonst läuft der
     * Proxy in den Timeout. Ohne diese Abfrage zeigte die App darum die Zahlen des ersten
     * Augenblicks („0 importiert"), obwohl gerade 25 Trainings geholt wurden.
     */
    @kotlinx.serialization.Serializable
    data class SyncDaten(
        val imported: Int = 0,
        val skipped: Int = 0,
        val failed: Int = 0,
        val reasons: Map<String, Int> = emptyMap(),
    )

    @kotlinx.serialization.Serializable
    data class SyncStand(
        val laeuft: Boolean = false,
        val gesamt: Int = 0,
        val fertig: Int = 0,
        val schritt: String? = null,
        val daten: SyncDaten? = null,
    )

    suspend fun syncProgress(provider: String): SyncStand = withContext(Dispatchers.IO) {
        json.decodeFromString(SyncStand.serializer(),
            http("GET", "/api/integrations/$provider/sync-progress", null, auth = true))
    }

    /**
     * Sportart-Modi eines verknüpften Kontos: welche das Konto tatsächlich geliefert hat und
     * welche davon importiert werden sollen. Für alle drei Anbieter derselbe Vertrag
     * (server/app/importsports.py).
     */
    @kotlinx.serialization.Serializable
    data class ImportSport(
        val sport_key: String = "",
        val label: String = "",
        val importieren: Boolean = true,
        val gesehen: Int = 0,
    )

    @kotlinx.serialization.Serializable
    private data class SportsResp(val sports: List<ImportSport> = emptyList())

    suspend fun importSports(provider: String): List<ImportSport> = withContext(Dispatchers.IO) {
        json.decodeFromString(SportsResp.serializer(),
            http("GET", "/api/integrations/$provider/sports", null, auth = true)).sports
    }

    suspend fun setImportSports(provider: String, wahl: Map<String, Boolean>): List<ImportSport> =
        withContext(Dispatchers.IO) {
            val body = buildJsonObject { wahl.forEach { (k, v) -> put(k, JsonPrimitive(v)) } }
            json.decodeFromString(SportsResp.serializer(),
                http("PUT", "/api/integrations/$provider/sports", body.toString(), auth = true)).sports
        }

    // Fremdkonten (Polar/COROS/Suunto) verknüpfen/importieren. provider = "polar"|"coros"|"suunto".
    suspend fun integrationStatus(provider: String): IntegrationStatus = withContext(Dispatchers.IO) {
        json.decodeFromString(IntegrationStatus.serializer(), http("GET", "/api/integrations/$provider/status", null, auth = true))
    }
    // app=1: der Rueckweg kommt als `pumpfoil://konten?…` in die App zurueck (KontoRuecksprung), die mit
    // ihrem Token abschliesst — ohne Bestaetigungsseite im Browser (29.10.2026, server verknuepfung.py).
    suspend fun integrationAuthorizeUrl(provider: String): String = withContext(Dispatchers.IO) {
        json.decodeFromString(ConnectResp.serializer(), http("GET", "/api/integrations/$provider/connect?app=1", null, auth = true)).authorize_url
    }
    @kotlinx.serialization.Serializable
    data class AbschlussResp(val weiter: String? = null, val titel: String? = null, val text: String? = null)
    suspend fun verknuepfungAbschliessen(provider: String, code: String?, state: String?, error: String?): AbschlussResp =
        withContext(Dispatchers.IO) {
            val body = buildJsonObject {
                put("code", code); put("state", state); put("error", error)
            }.toString()
            json.decodeFromString(AbschlussResp.serializer(), http("POST", "/api/integrations/$provider/abschliessen", body, auth = true))
        }
    suspend fun integrationSync(provider: String): SyncResp = withContext(Dispatchers.IO) {
        json.decodeFromString(SyncResp.serializer(), http("POST", "/api/integrations/$provider/sync", null, auth = true))
    }
    suspend fun integrationUnlink(provider: String): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/integrations/$provider", null, auth = true)
    }

    @kotlinx.serialization.Serializable
    private data class MergeResp(
        val id: Int,
        // Wie viele der Quellen per Link geteilt waren — der Link ist mit der Quelle weg (PWA 25.09.).
        @kotlinx.serialization.SerialName("geteilte_links") val geteilteLinks: Int = 0,
    )

    // Mehrere eigene Sessions zusammenführen -> neue Session-ID. Server prüft same-spot/on-foil.
    suspend fun mergeSessions(ids: List<Int>): Int = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("session_ids", buildJsonArray { ids.forEach { add(it) } }) }.toString()
        val r = json.decodeFromString(MergeResp.serializer(), http("POST", "/api/sessions/merge", body, auth = true))
        if (r.geteilteLinks > 0) MergeHinweis.merken(r.id, r.geteilteLinks)
        r.id
    }

    /** Eigene Laeufe ueber alle Sessions nach Auswahl (Web api.longestRuns); `foilId` 0 = ohne Foil, `andere` = auch andere Fahrer mit dem Foil. */
    suspend fun longestRuns(n: Int, nurBrett: Boolean, nach: String, foilId: Int?, stabId: Int?, aehnlich: Boolean, andere: Boolean): List<LangLauf> =
        withContext(Dispatchers.IO) {
            val q = "n=$n" + (if (nurBrett) "&nur_brett=true" else "") + (if (nach != "dauer") "&nach=$nach" else "") + (foilId?.let { "&foil_id=$it" } ?: "") +
                (stabId?.let { "&stab_id=$it" } ?: "") + (if (aehnlich) "&aehnlich=true" else "") + (if (andere) "&andere=true" else "")
            json.decodeFromString(ListSerializer(LangLauf.serializer()), http("GET", "/api/sessions/longest-runs?$q", null, auth = true))
        }
    suspend fun longestRunFoils(): List<LangLaufFoil> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(LangLaufFoil.serializer()), http("GET", "/api/sessions/longest-runs/foils", null, auth = true))
    }

    /** Session an einer oder mehreren Stellen (Session-ms) trennen, je Teil eine Sportart -> IDs der Teile (Web api.splitSession). */
    suspend fun splitSession(id: Int, cuts: List<Long>, sports: List<String>): List<Int> = withContext(Dispatchers.IO) {
        val body = org.json.JSONObject().put("cuts", org.json.JSONArray(cuts)).put("sports", org.json.JSONArray(sports)).toString()
        val a = org.json.JSONObject(http("POST", "/api/sessions/$id/split", body, auth = true)).getJSONArray("ids")
        List(a.length()) { a.getInt(it) }
    }
    /** Trennung aufheben -> ID des wiederhergestellten Originals. */
    suspend fun unsplitSession(id: Int): Int = withContext(Dispatchers.IO) {
        org.json.JSONObject(http("POST", "/api/sessions/$id/unsplit", null, auth = true)).getInt("id")
    }
    /** Ganze Spur ohne Zuschnitt, ausgeduennt: [[t_ms, lat, lon], …] (nur Besitzer). */
    suspend fun rawTrack(id: Int): List<List<Double>> = withContext(Dispatchers.IO) {
        val a = org.json.JSONObject(http("GET", "/api/sessions/$id/raw-track", null, auth = true)).optJSONArray("punkte") ?: return@withContext emptyList()
        List(a.length()) { i -> val z = a.getJSONArray(i); List(z.length()) { z.getDouble(it) } }
    }
    /** Garmin-Connect-Session mit der Auswertung der eigenen Aufnahme derselben Fahrt (Web ?quelle=app). */
    suspend fun sessionQuelleApp(id: Int): SessionDetail = withContext(Dispatchers.IO) {
        sessionLesen( http("GET", "/api/sessions/$id?quelle=app", null, auth = true))
    }

    // Zusammenführung wieder auflösen.
    /** -> IDs der wiederhergestellten Aufnahmen */
    suspend fun unmergeSession(id: Int): List<Int> = withContext(Dispatchers.IO) {
        val a = org.json.JSONObject(http("POST", "/api/sessions/$id/unmerge", null, auth = true)).optJSONArray("ids")
        List(a?.length() ?: 0) { a!!.getInt(it) }
    }

    // Vorschläge für heutige zusammengehörige eigene Sessions.
    suspend fun mergeSuggestions(): List<MergeSuggestion> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(MergeSuggestion.serializer()), http("GET", "/api/sessions/merge-suggestions", null, auth = true))
    }

    @kotlinx.serialization.Serializable
    data class CommunityStats(val foilers: Int = 0, val spots: Int = 0, val sessions: Int = 0, val pumps: Int = 0,
                              // „N gerade am Pumpen" (Server devices.gerade_aktiv); 0 = Zusatz weglassen
                              @kotlinx.serialization.SerialName("pumping_now") val pumpingNow: Int = 0)

    // Community-Kennzahlen (Willkommens-Banner + Stats-Leiste).
    suspend fun communityStats(): CommunityStats = withContext(Dispatchers.IO) {
        json.decodeFromString(CommunityStats.serializer(), http("GET", "/api/community/stats", null, auth = true))
    }

    @kotlinx.serialization.Serializable
    data class AppLatest(val latest: String = "", val min_supported: String = "", val store_url: String = "")

    /** Zusaetzliche Signatur-Fingerabdruecke der HUAWEI-Uhren-App (HuaweiBruecke.fpHolen); null = Server kennt das Feld nicht. */
    suspend fun huaweiFp(): List<String>? = withContext(Dispatchers.IO) {
        json.parseToJsonElement(http("GET", "/api/app/latest?platform=huawei-gt", null, auth = false)).jsonObject["fp"]
            ?.jsonArray?.mapNotNull { it.jsonPrimitive.contentOrNull }
    }

    // Neueste Store-Version (server-seitig manuell gepflegt) — fuer den In-App-Update-Hinweis.
    suspend fun appLatest(platform: String = "android"): AppLatest = withContext(Dispatchers.IO) {
        json.decodeFromString(AppLatest.serializer(), http("GET", "/api/app/latest?platform=$platform", null, auth = false))
    }

    // Eigene Chat-Nachricht bearbeiten (nur < 1 h). PUT-Alias, da HttpURLConnection kein PATCH kann.
    // `photoIds` = die KOMPLETTE neue Bildliste in Reihenfolge; null = Bilder unveraendert lassen
    // (so schicken es auch alte Clients, s. chat.py:EditIn).
    suspend fun chatEdit(messageId: Int, text: String, photoIds: List<Int>? = null): Unit = withContext(Dispatchers.IO) {
        val body = buildJsonObject {
            put("text", text)
            if (photoIds != null) put("photo_ids", kotlinx.serialization.json.JsonArray(photoIds.map { kotlinx.serialization.json.JsonPrimitive(it) }))
        }.toString()
        http("PUT", "/api/chat/$messageId", body, auth = true)
    }

    // Eigene Chat-Nachricht löschen (nur < 1 h).
    suspend fun chatDelete(messageId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/chat/$messageId", null, auth = true)
    }

    suspend fun foils(): List<Foil> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(Foil.serializer()), http("GET", "/api/foils", null, auth = true))
    }

    suspend fun foilBrands(): List<String> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(String.serializer()), http("GET", "/api/foils/brands", null, auth = true))
    }

    @kotlinx.serialization.Serializable
    data class LikeState(val like_count: Int = 0, val liked: Boolean = false)

    suspend fun toggleLike(id: Int): LikeState = withContext(Dispatchers.IO) {
        json.decodeFromString(LikeState.serializer(), http("POST", "/api/community/sessions/$id/like", null, auth = true))
    }

    // „Neu bei deinen Sessions" (Web PersonalHome NeuBeiMir, 03.11.2026): letzte Kommentare/Likes anderer, max. 5 aus 14 Tagen.
    @kotlinx.serialization.Serializable
    data class AktivitaetNutzer(val id: Int = 0, val name: String = "", val avatar_url: String? = null)
    @kotlinx.serialization.Serializable
    data class Aktivitaet(
        val typ: String = "", val at: String = "", val session_id: Int = 0, val started_at: String? = null,
        val spot: String? = null, val user: AktivitaetNutzer = AktivitaetNutzer(),
        val anzahl: Int? = null, val message_id: Int? = null, val text: String? = null,
    )

    suspend fun myActivity(): List<Aktivitaet> = withContext(Dispatchers.IO) {
        json.decodeFromString(kotlinx.serialization.builtins.ListSerializer(Aktivitaet.serializer()),
            http("GET", "/api/community/my-activity", null, auth = true))
    }

    // Wer die eigene Session geliked hat (Server liefert nur dem Inhaber; web api.ts sessionLikers).
    @kotlinx.serialization.Serializable
    data class Liker(val user_id: Int, val name: String? = null, val avatar_url: String? = null, val am: String? = null)

    suspend fun sessionLikers(id: Int): List<Liker> = withContext(Dispatchers.IO) {
        json.decodeFromString(kotlinx.serialization.builtins.ListSerializer(Liker.serializer()),
            http("GET", "/api/community/sessions/$id/likes", null, auth = true))
    }

    // --- Spot-Beschreibungen (je Nutzer ein Textblock + Fotos pro Spot) ---
    // Hat man an DIESEM Spot selbst schon aufgenommen? (Knopf „Anderen Namen vorschlagen")
    suspend fun spotMine(spotId: Int): Boolean = withContext(Dispatchers.IO) {
        val r = http("GET", "/api/sessions/spot-mine?spot_id=$spotId", null, auth = true)
        json.parseToJsonElement(r).jsonObject["mine"]?.jsonPrimitive?.booleanOrNull ?: false
    }

    suspend fun spotNotes(spotId: Int): SpotNotesOut = withContext(Dispatchers.IO) {
        json.decodeFromString(SpotNotesOut.serializer(),
            http("GET", "/api/community/spot/$spotId/notes", null, auth = true))
    }

    suspend fun saveSpotNote(spotId: Int, text: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/community/spot/$spotId/note",
            buildJsonObject { put("text", text) }.toString(), auth = true)
        Unit
    }

    suspend fun deleteSpotNote(spotId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/community/spot/$spotId/note", null, auth = true); Unit
    }

    suspend fun likeSpotNote(noteId: Int): SpotNoteLike = withContext(Dispatchers.IO) {
        json.decodeFromString(SpotNoteLike.serializer(),
            http("POST", "/api/community/spot/notes/$noteId/like", null, auth = true))
    }

    suspend fun reportSpotNote(noteId: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/community/spot/notes/$noteId/report", null, auth = true); Unit
    }

    // Eigene Session-Fotos DIESES Spots — die Auswahlliste fuer „aus meinen Session-Fotos".
    // Der Systemwaehler zeigt tausende Bilder; hier stehen genau die, die zu diesem Spot gehoeren.
    suspend fun mySpotSessionPhotos(spotId: Int): List<MySessionPhoto> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(MySessionPhoto.serializer()),
            http("GET", "/api/community/spot/$spotId/my-session-photos", null, auth = true))
    }

    // Uebernahme: der Server KOPIERT die Datei (ein Verweis wuerde beim Loeschen des
    // Session-Fotos das Spot-Bild mitreissen).
    suspend fun adoptSpotNotePhoto(spotId: Int, photoId: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/community/spot/$spotId/note/photos/from-session?photo_id=$photoId",
             null, auth = true)
        Unit
    }

    suspend fun sortSpotNotePhotos(spotId: Int, ids: List<Int>): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/community/spot/$spotId/note/photos/order",
            buildJsonObject { put("photo_ids", buildJsonArray { ids.forEach { add(kotlinx.serialization.json.JsonPrimitive(it)) } }) }.toString(), auth = true); Unit
    }

    suspend fun deleteSpotNotePhoto(spotId: Int, photoId: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/community/spot/$spotId/note/photos/$photoId", null, auth = true); Unit
    }

    // Bild fuer eine Chat-Nachricht, hochgeladen VOR dem Senden (Vorschau im Eingabefeld) — vorerst
    // nur Admins (Server: POST /api/chat/photos, 403 sonst). Die zurueckgegebene id geht beim Senden
    // bzw. Bearbeiten als `photo_ids` mit. Dieselbe multipart-Form wie uploadSessionPhoto.
    suspend fun uploadChatPhoto(bytes: ByteArray, filename: String = "photo.jpg",
                                mime: String = "image/jpeg"): ChatPhoto = withContext(Dispatchers.IO) {
        val boundary = "----pumpfoil${System.nanoTime()}"
        val conn = verbindung("/api/chat/photos").apply {
            requestMethod = "POST"
            doOutput = true
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
            connectTimeout = 15000; readTimeout = 60000
        }
        conn.outputStream.use { out ->
            out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                "Content-Type: $mime\r\n\r\n").toByteArray())
            out.write(bytes)
            out.write("\r\n--$boundary--\r\n".toByteArray())
        }
        val code = antwort(conn)
        if (code !in 200..299) {
            val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
            throw RuntimeException(I18n.t("err.uploadFailed").replace("{code}", code.toString()) + ": $err")
        }
        json.decodeFromString(ChatPhoto.serializer(), conn.inputStream.bufferedReader().readText())
    }

    // Foto zur eigenen Spot-Beschreibung — dieselbe multipart-Form wie uploadSessionPhoto.
    suspend fun uploadSpotNotePhoto(spotId: Int, bytes: ByteArray, filename: String = "photo.jpg",
                                    mime: String = "image/jpeg"): Unit = withContext(Dispatchers.IO) {
        val boundary = "----pumpfoil${System.nanoTime()}"
        val conn = verbindung("/api/community/spot/$spotId/note/photos").apply {
            requestMethod = "POST"
            doOutput = true
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
            connectTimeout = 15000; readTimeout = 60000
        }
        conn.outputStream.use { out ->
            out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                "Content-Type: $mime\r\n\r\n").toByteArray())
            out.write(bytes)
            out.write("\r\n--$boundary--\r\n".toByteArray())
        }
        val code = antwort(conn)
        if (code !in 200..299) {
            val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
            throw RuntimeException(I18n.t("err.uploadFailed").replace("{code}", code.toString()) + ": $err")
        }
    }

    // `nurBrett`: nur Aufnahmen mit dem Handy am Brett — genauere Zahlen (fest montiert, schneller
    // getaktet, mit Kreisel).
    // minLaufS > 0: Zahlen nur aus Laeufen ab dieser Dauer (Web 18.11.2026).
    // mitScoot: je Foil zusaetzlich `scoot` (Foil-Scoot-Sessions), reine Scooter-Foils mit sessions 0 (18.11.2026).
    suspend fun foilStats(nurBrett: Boolean = false, minLaufS: Int = 0, mitScoot: Boolean = false): List<FoilStat> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(FoilStat.serializer()),
            http("GET", "/api/community/foil-stats?only_board=${if (nurBrett) 1 else 0}" +
                (if (minLaufS > 0) "&min_run_s=$minLaufS" else "") + (if (mitScoot) "&mit_scoot=1" else ""), null, auth = true))
    }

    // Community › Performance: eigene Tagesplatzierungen (sport: "pumpfoil" oder "pumpfoil+foil_scoot", 18.11.2026).
    /** Tempo-Verteilung der eigenen Sessions (Web api.tempoEigen, 24.11.2026): Sekunden auf dem Foil je 0,5 km/h, Gleiten
     *  getrennt. `ohneSession`: diese Session auslassen (Session-Details: „meine uebrigen Sessions mit diesem Foil"). */
    suspend fun tempoEigen(period: String = "all", foilId: Int? = null, spotId: Int? = null, sport: String? = null,
                           ohneSession: Int? = null): TempoEigen = withContext(Dispatchers.IO) {
        val qs = buildString {
            append("?period=" + java.net.URLEncoder.encode(period, "UTF-8"))
            if (!sport.isNullOrBlank()) append("&sport=" + java.net.URLEncoder.encode(sport, "UTF-8"))
            if (foilId != null) append("&foil_id=$foilId")
            if (spotId != null) append("&spot_id=$spotId")
            if (ohneSession != null) append("&ohne_session=$ohneSession")
        }
        json.decodeFromString(TempoEigen.serializer(), http("GET", "/api/tempo/eigen$qs", null, auth = true))
    }

    /** Alle Fahrer auf einem Foil: Anteile in Promille (Mittel ueber die Fahrer), erst ab `min_fahrer` (`genug`). */
    suspend fun tempoFoil(foilId: Int, sport: String = "pumpfoil"): TempoFoil = withContext(Dispatchers.IO) {
        json.decodeFromString(TempoFoil.serializer(),
            http("GET", "/api/tempo/foil/$foilId?sport=" + java.net.URLEncoder.encode(sport, "UTF-8"), null, auth = true))
    }

    /** Foils mit Community-Vergleich in der Sportart (ab min_fahrer Fahrern), fuer die Suche „Alle Fahrer auf …" (01.12.2026). */
    suspend fun tempoFoils(sport: String = "pumpfoil"): List<TempoFoilEintrag> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TempoFoilEintrag.serializer()),
            http("GET", "/api/tempo/foils?sport=" + java.net.URLEncoder.encode(sport, "UTF-8"), null, auth = true))
    }

    /** `jahr` (18.12.2026): Saison der Rangliste (Web api.performance); null = laufende Saison wie bisher. */
    suspend fun performance(sport: String, jahr: Int? = null): PerfAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(PerfAntwort.serializer(),
            http("GET", "/api/community/performance?sport=" + java.net.URLEncoder.encode(sport, "UTF-8") +
                (if (jahr != null) "&jahr=$jahr" else ""), null, auth = true))
    }

    // Performance ausserhalb des Reiters (Web 24.12.2026, PerfPunkte.kt): Zeile auf Home, Punkte je eigener Session.
    private fun perfGet(pfad: String, sport: String, dazu: String = ""): String =
        http("GET", "/api/community/performance/$pfad?sport=" + java.net.URLEncoder.encode(sport, "UTF-8") + dazu, null, auth = true)
    /** Tageswertung (28.12.2026, PerformanceTag.kt): die vier Kategorien eines Kalendertags (UTC, JJJJ-MM-TT). */
    suspend fun performanceTag(tag: String, sport: String): PerfTagAntwort = withContext(Dispatchers.IO) {
        json.decodeFromString(PerfTagAntwort.serializer(), perfGet("tag", sport, "&tag=$tag"))
    }
    suspend fun performanceKurz(sport: String): PerfKurz = withContext(Dispatchers.IO) {
        json.decodeFromString(PerfKurz.serializer(), perfGet("kurz", sport))
    }
    suspend fun performanceSessions(sport: String): Map<Int, Int> = withContext(Dispatchers.IO) {
        json.decodeFromString(PerfSessions.serializer(), perfGet("sessions", sport)).punkte
            .mapNotNull { (k, v) -> k.toIntOrNull()?.let { it to v } }.toMap()
    }
    suspend fun performanceSession(id: Int, sport: String): PerfSession = withContext(Dispatchers.IO) {
        json.decodeFromString(PerfSession.serializer(), perfGet("session/$id", sport))
    }

    suspend fun watchStats(): List<WatchStat> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(WatchStat.serializer()), http("GET", "/api/community/watch-stats", null, auth = true))
    }

    // Uhren-Auswertung: oeffentlich, ohne Token (wie /api/app/news und /api/app/latest).
    // Der Server liefert einen fertigen Snapshot; live rechnen ginge nicht, das Skript
    // dahinter liest je Session die Rohpunkte.
    suspend fun watchQuality(): WatchQuality = withContext(Dispatchers.IO) {
        json.decodeFromString(WatchQuality.serializer(), http("GET", "/api/app/watch-quality", null, auth = false))
    }

    // „Rate this analysis" (22.10.2026, wie Web): nur Besitzer. Antwort {bewertung: {...}|null, laeufe_jetzt}.
    suspend fun bewertung(sessionId: Int): JsonObject = withContext(Dispatchers.IO) {
        json.parseToJsonElement(http("GET", "/api/sessions/$sessionId/bewertung", null, auth = true)).jsonObject
    }

    suspend fun bewertungSpeichern(sessionId: Int, antworten: JsonObject, kommentar: String): JsonObject = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("antworten", antworten); put("kommentar", kommentar) }
        json.parseToJsonElement(http("PUT", "/api/sessions/$sessionId/bewertung", body.toString(), auth = true)).jsonObject.also { OnlineStatus.supporterNeu() }
    }

    // Settings sind ein freies Key/Value-Objekt -> als JsonObject zurückgeben, der
    // Aufrufer pickt my_foils / weight_kg heraus.
    suspend fun settings(): JsonObject = withContext(Dispatchers.IO) {
        json.parseToJsonElement(http("GET", "/api/settings", null, auth = true)).jsonObject.also { s ->
            (s["rangliste_sport"] as? kotlinx.serialization.json.JsonPrimitive)?.contentOrNull?.let { v -> appContext?.let { c -> RanglistenSport.setze(c, v) } }
        }
    }

    /** Gewicht ueber die Zeit aus den eigenen Sessions (Web api.weightHistory, 06.10.2026): nur Wechsel, `ab`/`bis` ISO. */
    @kotlinx.serialization.Serializable
    data class GewichtStand(val ab: String, val bis: String, val kg: Double)
    suspend fun weightHistory(): List<GewichtStand> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(GewichtStand.serializer()), http("GET", "/api/settings/weight-history", null, auth = true))
    }

    // Teil-Update der Settings (z. B. my_foils, foil_id) -> PUT.
    suspend fun saveSettings(patch: JsonObject): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/settings", patch.toString(), auth = true)
    }

    // Gepairte Uhren/Geräte des Kontos (mit record_mode je Uhr).
    // Ausblenden (reversibel, rein kosmetisch — die Uhr laedt weiter hoch), Entfernen (nur
    // Eintraege ohne Session) und Widerrufen (Token ungueltig, Sessions bleiben). Wie in der PWA.
    suspend fun hideDevice(id: Int, hidden: Boolean = true): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/devices/$id/hide?hidden=$hidden", null, auth = true)
    }

    /** Absturz-Zaehler dieser Uhr zuruecksetzen -> sie bekommt wieder eigene Layouts (Web resetLayoutCanary). */
    suspend fun resetLayoutCanary(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/devices/$id/layout-canary/reset", null, auth = true); Unit
    }

    suspend fun forgetDevice(id: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/devices/$id/forget", null, auth = true)
    }

    suspend fun revokeDevice(id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/devices/$id", null, auth = true)
    }

    // includeHidden=true holt auch die ausgeblendeten dazu ("N ausgeblendete anzeigen").
    suspend fun myDevices(includeHidden: Boolean = false): List<PairedDevice> = withContext(Dispatchers.IO) {
        json.decodeFromString(http("GET", "/api/devices/list?include_hidden=$includeHidden", null, auth = true))
    }

    // Aufzeichnungsmodus einer einzelnen Uhr setzen (full|lite|gps).
    suspend fun setDeviceRecordMode(id: Int, mode: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/devices/$id/record-mode", buildJsonObject { put("record_mode", mode) }.toString(), auth = true)
    }

    // Bewegungsdaten in Garmins Aktivitaetsdatei je Uhr (auto|on|off) — nur Garmin ab 1.0.100 (devices.py, web 0ec632c7).
    // Gibt zurueck, was danach gilt (`fit_accel_jetzt`), damit „Automatisch (derzeit: an/aus)" stimmt.
    suspend fun setDeviceFitAccel(id: Int, wahl: String): Boolean? = withContext(Dispatchers.IO) {
        val r = http("PUT", "/api/devices/$id/fit-accel", buildJsonObject { put("fit_accel", wahl) }.toString(), auth = true)
        runCatching { json.parseToJsonElement(r).jsonObject["fit_accel_jetzt"]?.jsonPrimitive?.booleanOrNull }.getOrNull()
    }

    // Speicher sparen je Uhr (an/aus) — nur Garmin, wirkt ab Uhr 1.0.92 (devices.py set_device_gps_sparen).
    suspend fun setDeviceGpsSparen(id: Int, an: Boolean): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/devices/$id/gps-sparen", buildJsonObject { put("gps_sparen", an) }.toString(), auth = true)
        Unit
    }

    // GNSS-Stufe je Uhr setzen (best|l1|two|gps). Nur Garmin liefert das aus; der Server
    // prueft den Wert selbst (devices.py set_device_gnss_mode).
    suspend fun setDeviceGnssMode(id: Int, mode: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/devices/$id/gnss-mode", buildJsonObject { put("gnss_mode", mode) }.toString(), auth = true)
        Unit
    }

    // Wassersperre je Uhr (auto|on|off). Nicht fuer Garmin — dort hat der Aufnahme-Bildschirm
    // gar keine Tipp-Behandlung.
    suspend fun setDeviceWaterLock(id: Int, mode: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/devices/$id/water-lock", buildJsonObject { put("water_lock", mode) }.toString(), auth = true)
        Unit
    }

    // Wake-up-Sensor je Uhr (on|off|default). Nur Wear OS; "default" entfernt den Override.
    suspend fun setDeviceAccelWakeup(id: Int, mode: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", "/api/devices/$id/accel-wakeup", buildJsonObject { put("accel_wakeup", mode) }.toString(), auth = true)
        Unit
    }

    // Companion-Pairing: eingeloggte Phone-App mintet ein Device-Token für die Wear-Uhr.
    suspend fun mintDeviceToken(label: String = "Wear OS"): String = withContext(Dispatchers.IO) {
        val l = java.net.URLEncoder.encode(label, "UTF-8")
        json.decodeFromString(MintResp.serializer(),
            http("POST", "/api/devices/mint?label=$l", null, auth = true)).device_token
    }

    /** Anbieter, die der Server fuer den BROWSER-Login freigegeben hat (Facebook & Co.).
     *  Google und Apple stehen dort auch drin, haben in den Apps aber ihren eigenen nativen
     *  Weg — die filtert die Anmeldemaske heraus. Ist ein Anbieter serverseitig ausgeblendet
     *  (OAUTH_<P>_HIDDEN), fehlt er hier und der Knopf erscheint gar nicht erst: die
     *  Freischaltung nach Metas Freigabe braucht damit KEIN neues App-Release. */
    suspend fun oauthProviders(): List<OAuthProvider> = withContext(Dispatchers.IO) {
        try { json.decodeFromString(http("GET", "/api/auth/oauth/providers", null, auth = false)) }
        catch (_: Exception) { emptyList() }
    }

    /** Adresse, die der Knopf im Systembrowser oeffnet. `app=1` sagt dem Server, dass der
     *  Rueckweg auf `pumpfoil://auth` gehen soll statt auf die Website. */
    fun oauthStartUrl(id: String, lang: String): String =
        "$BASE/api/auth/oauth/$id/start?app=1&lang=" + Uri.encode(lang)

    // ---- Teams & Events (01.11.2026, docs/TEAMS.md „Native-Port"; Server: server/app/api/teams.py) ----
    // Die App zeigt nur, was der Server liefert — Regeln (wer was sieht, Einfrieren, Teilnehmer) rechnet sie nicht nach.
    // Fehler kommen als ApiFehler mit `detail` (z. B. anmeldungen_aus), Text dazu: teamFehlerText (Teams.kt).
    private fun slugPfad(slug: String) = "/api/teams/" + Uri.encode(slug)

    /** Eigene Teams (aktiv + angefragt) mit offenen Anfragen fuer Leitung/Moderatoren. */
    suspend fun teamsMine(): List<TeamKurz> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamKurz.serializer()), http("GET", "/api/teams/mine", null, auth = true))
    }
    /** Alle freigegebenen Teams (Seite „Alle Teams"). */
    suspend fun teamsListe(): List<TeamListenEintrag> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamListenEintrag.serializer()), http("GET", "/api/teams/liste", null, auth = true))
    }
    /** Team-Bestenlisten (Community › Teams & Events, 04.11.2026): je Team die Summe der besten `top` Fahrer. */
    // `sport` seit 05.11.2026: es wird immer nur dieselbe Sportart verglichen (Web Home.tsx, server api/teams.py vergleich).
    suspend fun teamsVergleich(period: String, top: Int, sport: String = "pumpfoil", region: String = "all"): TeamVergleich = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamVergleich.serializer(), http("GET",
            "/api/teams/liste/vergleich?period=$period&top=$top&sport=${android.net.Uri.encode(sport)}" +
                (if (region != "all") "&region=${android.net.Uri.encode(region)}" else ""), null, auth = true))
    }
    /** Laufende und in den naechsten Tagen beginnende Events (Community-Abschnitt). */
    suspend fun teamsEventsAktuell(): List<TeamEventKurz> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamEventKurz.serializer()), http("GET", "/api/teams/liste/events", null, auth = true))
    }
    /** Team-Events der eigenen Teams (laufend, kommend, letzte 7 Tage) — Community unter den globalen, Home › Team (06.11.2026). */
    suspend fun teamsEventsMeine(): List<TeamEventKurz> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamEventKurz.serializer()), http("GET", "/api/teams/liste/events/meine", null, auth = true))
    }
    /** Alle sichtbaren Events seitenweise: laufend, kommend, vergangen (n hoechstens 50, prueft der Server). */
    suspend fun teamsEventsAlle(offset: Int, n: Int): List<TeamEventKurz> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamEventKurz.serializer()),
            http("GET", "/api/teams/liste/events/alle?offset=$offset&n=$n", null, auth = true))
    }
    suspend fun team(slug: String): TeamInfo = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamInfo.serializer(), http("GET", slugPfad(slug), null, auth = true))
    }
    // `sprint=1` (17.11.2026): Sprint-Bestenlisten mitliefern/annehmen (Web teamBestenlisten/teamTafelnSetzen); ohne den
    // Schalter laesst der Server sie weg und haelt sie beim Speichern fest.
    suspend fun teamBestenlisten(slug: String, period: String): List<TeamTafel> = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamBestenlisten.serializer(),
            http("GET", slugPfad(slug) + "/bestenlisten?period=$period&sprint=1", null, auth = true)).tafeln
    }
    suspend fun teamStatistik(slug: String, period: String): TeamStatistik = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamStatistik.serializer(), http("GET", slugPfad(slug) + "/statistik?period=$period", null, auth = true))
    }
    suspend fun teamLogbuch(slug: String): List<TeamLogbuchEintrag> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamLogbuchEintrag.serializer()), http("GET", slugPfad(slug) + "/logbuch", null, auth = true))
    }
    /** Mitgliederliste — nur wenn `darf_mitglieder` (sonst 403). */
    suspend fun teamMitglieder(slug: String): List<TeamMitglied> = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamMitgliederAntwort.serializer(), http("GET", slugPfad(slug) + "/mitglieder", null, auth = true)).mitglieder
    }
    // `mix=1` (08.11.2026): gemischte Event-Bestenlisten („Pumpfoil + Foil Scoot") mitliefern, `sprint=1` (09.11.2026) die
    // Sprint-Bestenlisten (fliegende 100/200/300 m, Minute) — wie Web lib/api.ts; ohne die Schalter laesst der Server beide weg.
    suspend fun teamEvents(slug: String): List<TeamEvent> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(TeamEvent.serializer()), http("GET", slugPfad(slug) + "/events?mix=1&sprint=1", null, auth = true))
    }
    /** `klasse` (10.11.2026): Wertungsklasse w/m/nb — nur die Zeilen dieser Klasse, `rang` in der Klasse; null/leer = alle. */
    suspend fun teamEvent(slug: String, id: Int, klasse: String? = null): TeamEvent = withContext(Dispatchers.IO) {
        val k = klasse?.takeIf { it.isNotEmpty() }?.let { "&klasse=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: ""
        json.decodeFromString(TeamEvent.serializer(), http("GET", slugPfad(slug) + "/events/$id?mix=1&sprint=1$k", null, auth = true))
    }
    // ---- GPS-Kunst-Event (18.11.2026, Web lib/api.ts kunst*, Server app/api/kunst.py) ----
    // Fehlercodes kommen als ApiFehler.detail, Text unter kunst.err.<code> (kunstFehlerText in KunstBereich.kt).
    // Testmodus und Moderation (entfernen/zurueckholen) bleiben im Web.
    suspend fun kunst(eventId: Int): KunstEvent = withContext(Dispatchers.IO) {
        json.decodeFromString(KunstEvent.serializer(), http("GET", "/api/kunst/$eventId", null, auth = true))
    }
    /** Eigene Sessions, die fuer die Runde in Frage kommen, mit grober Vorschau-Linie. */
    suspend fun kunstKandidaten(eventId: Int, runde: Int): List<KunstKandidat> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(KunstKandidat.serializer()),
            http("GET", "/api/kunst/$eventId/kandidaten?runde=$runde", null, auth = true))
    }
    /** Ganze eigene Session fuers Zuschneiden: [[t_ms, x_m, y_m]] und die Laeufe [[von_ms, bis_ms]]. */
    suspend fun kunstSpur(eventId: Int, sessionId: Int): KunstSpur = withContext(Dispatchers.IO) {
        json.decodeFromString(KunstSpur.serializer(), http("GET", "/api/kunst/$eventId/spur/$sessionId", null, auth = true))
    }
    suspend fun kunstEinreichen(eventId: Int, runde: Int, sessionId: Int, vonMs: Long, bisMs: Long, drehung: Int): Unit =
        withContext(Dispatchers.IO) {
            val body = buildJsonObject {
                put("runde", runde); put("session_id", sessionId); put("von_ms", vonMs); put("bis_ms", bisMs); put("drehung", drehung)
            }
            http("POST", "/api/kunst/$eventId/bild", body.toString(), auth = true)
            Unit
        }
    suspend fun kunstZurueckziehen(eventId: Int, runde: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", "/api/kunst/$eventId/bild?runde=$runde", null, auth = true)
        Unit
    }
    /** Herz setzen bzw. wegnehmen (Umschalter). */
    suspend fun kunstHerz(bildId: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/kunst/bild/$bildId/herz", null, auth = true)
        Unit
    }
    suspend fun kunstMelden(bildId: Int, grund: String): Unit = withContext(Dispatchers.IO) {
        http("POST", "/api/kunst/bild/$bildId/melden", buildJsonObject { put("grund", grund) }.toString(), auth = true)
        Unit
    }
    /** Echter Track als fertiges PNG (19.11.2026, Web kunstKartenBild): Satellit, Norden oben, Nennung eingebrannt —
     *  ersetzt die interaktive Karte im Event (der JSON-Endpunkt /karte bleibt fuer alte App-Fassungen). */
    suspend fun kunstKartenBild(bildId: Int): ByteArray = withContext(Dispatchers.IO) {
        httpBytes("/api/kunst/bild/$bildId/karte.png")
    }

    /** Primaeres Team setzen (10.11.2026, ab 11.11. jedes aktive Team ausser dem offiziellen; 409 team_nicht_waehlbar). */
    suspend fun teamPrimaer(slug: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", slugPfad(slug) + "/primaer", null, auth = true); Unit
    }
    /** Teamwahl fuer EIN globales Event (10.11.2026); `teamId` null = wieder das primaere. */
    suspend fun teamEventMeinTeam(slug: String, id: Int, teamId: Int?): EventMeinTeam = withContext(Dispatchers.IO) {
        val body = if (teamId == null) "{\"team_id\":null}" else "{\"team_id\":$teamId}"
        json.decodeFromString(EventMeinTeam.serializer(), http("PUT", slugPfad(slug) + "/events/$id/mein-team", body, auth = true))
    }
    /** Lauf eines anderen Fahrers zur Pruefung melden (Referee Board, 16.11.2026) → aktualisierte gemeldet/gesperrt-Paare. */
    suspend fun teamEventMelden(slug: String, id: Int, sessionId: Int, runIdx: Int, grund: String, text: String): EventMelden =
        withContext(Dispatchers.IO) {
            val body = buildJsonObject {
                put("session_id", sessionId); put("run_idx", runIdx); put("grund", grund)
                if (text.isNotEmpty()) put("text", text)
            }
            json.decodeFromString(EventMelden.serializer(), http("POST", slugPfad(slug) + "/events/$id/melden", body.toString(), auth = true))
        }
    /** Events mehrerer Teams (16.11.2026): anderes Team einladen bzw. entfernen → beteiligte Teams. */
    suspend fun teamEventTeamEinladen(slug: String, id: Int, team: String): List<EventTeamBeteiligt> = withContext(Dispatchers.IO) {
        json.decodeFromString(EventTeamsAntwort.serializer(),
            http("POST", slugPfad(slug) + "/events/$id/teams", buildJsonObject { put("team", team) }.toString(), auth = true)).teamsBeteiligt
    }
    suspend fun teamEventTeamEntfernen(slug: String, id: Int, teamSlug: String): List<EventTeamBeteiligt> = withContext(Dispatchers.IO) {
        json.decodeFromString(EventTeamsAntwort.serializer(),
            http("DELETE", slugPfad(slug) + "/events/$id/teams/" + java.net.URLEncoder.encode(teamSlug, "UTF-8"), null, auth = true)).teamsBeteiligt
    }
    /** Einladungen dieses Teams zu Events anderer Teams (nur Leitung/Moderation). */
    suspend fun teamEventEinladungen(slug: String): List<EventEinladung> = withContext(Dispatchers.IO) {
        json.decodeFromString(ListSerializer(EventEinladung.serializer()), http("GET", slugPfad(slug) + "/event-einladungen", null, auth = true))
    }
    suspend fun teamEventEinladungAntworten(slug: String, eventId: Int, annehmen: Boolean): Unit = withContext(Dispatchers.IO) {
        http("POST", slugPfad(slug) + "/event-einladungen/$eventId", buildJsonObject { put("annehmen", annehmen) }.toString(), auth = true); Unit
    }
    /** Als globales Event vorschlagen bzw. Vorschlag zurueckziehen (16.11.2026). */
    suspend fun teamEventVorschlagen(slug: String, id: Int): EventVorschlag? = withContext(Dispatchers.IO) {
        json.decodeFromString(EventVorschlagAntwort.serializer(), http("POST", slugPfad(slug) + "/events/$id/vorschlag", null, auth = true)).vorschlag
    }
    suspend fun teamEventVorschlagZurueck(slug: String, id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", slugPfad(slug) + "/events/$id/vorschlag", null, auth = true); Unit
    }
    /** Beitreten → `status` aktiv | angefragt (entscheidet „automatisch akzeptieren" am Server). */
    suspend fun teamBeitreten(slug: String): TeamBeitritt = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamBeitritt.serializer(), http("POST", slugPfad(slug) + "/beitreten", null, auth = true))
    }
    /** Austreten bzw. Anfrage zurueckziehen (Leitung: 409 leiter_erst_uebergeben). */
    suspend fun teamAustreten(slug: String): Unit = withContext(Dispatchers.IO) {
        http("POST", slugPfad(slug) + "/austreten", null, auth = true); Unit
    }
    /** Einladungslink ansehen (Pfad /teams/<slug>/join-<token> bzw. apply-<token>). */
    suspend fun teamEinladungAnsehen(token: String): TeamEinladungInfo = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamEinladungInfo.serializer(), http("GET", "/api/teams/einladung/" + Uri.encode(token), null, auth = true))
    }
    suspend fun teamEinladungAnnehmen(token: String): TeamBeitritt = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamBeitritt.serializer(), http("POST", "/api/teams/einladung/" + Uri.encode(token), null, auth = true))
    }

    // ---- Team-Verwaltung (04.11.2026, nativ statt Browser; Web lib/api.ts team*, Server api/teams.py) ----
    // Rechte prueft der Server (Leitung: alles, Moderatoren: Mitglieder, Einladungslinks, Events).

    /** Adressvorschlag aus dem Namen (`name`) bzw. Pruefung einer Wunschadresse (`slug`). */
    suspend fun teamSlug(name: String? = null, slug: String? = null): TeamSlugAntwort = withContext(Dispatchers.IO) {
        val q = if (slug != null) "slug=" + Uri.encode(slug) else "name=" + Uri.encode(name ?: "")
        json.decodeFromString(TeamSlugAntwort.serializer(), http("GET", "/api/teams/slug?$q", null, auth = true))
    }
    /** Team gruenden → slug des neuen Teams (Fehler: name_belegt, slug_belegt, name_laenge …). */
    suspend fun teamAnlegen(name: String, slug: String?): String = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("name", name); if (slug.isNullOrBlank()) put("slug", JsonNull) else put("slug", slug) }.toString()
        json.parseToJsonElement(http("POST", "/api/teams", body, auth = true)).jsonObject["slug"]?.jsonPrimitive?.contentOrNull ?: ""
    }
    /** Mitglieder UND offene Anfragen (Verwaltung; Anfragen mit Profil fuer Leitung/Moderatoren). */
    suspend fun teamMitgliederVerwalten(slug: String): TeamMitgliederVoll = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamMitgliederVoll.serializer(), http("GET", slugPfad(slug) + "/mitglieder", null, auth = true))
    }
    suspend fun teamAnnehmen(slug: String, uid: Int): Unit = withContext(Dispatchers.IO) {
        http("POST", slugPfad(slug) + "/mitglieder/$uid/annehmen", null, auth = true); Unit
    }
    /** Mitglied entfernen bzw. Anfrage ablehnen. */
    suspend fun teamEntfernen(slug: String, uid: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", slugPfad(slug) + "/mitglieder/$uid", null, auth = true); Unit
    }
    /** Rolle setzen: mitglied | moderator | leiter (= Leitung uebergeben). */
    suspend fun teamRolle(slug: String, uid: Int, rolle: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", slugPfad(slug) + "/mitglieder/$uid/rolle", buildJsonObject { put("rolle", rolle) }.toString(), auth = true); Unit
    }
    /** Einstellungen aendern (nur gesetzte Felder) → neue TeamInfo (slug kann sich geaendert haben). */
    suspend fun teamEinstellen(slug: String, body: JsonObject): TeamInfo = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamInfo.serializer(), http("PUT", slugPfad(slug), body.toString(), auth = true))
    }
    suspend fun teamLogo(slug: String, bytes: ByteArray, mime: String): Unit = withContext(Dispatchers.IO) {
        httpDatei(slugPfad(slug) + "/logo", bytes, "logo." + mime.substringAfter('/', "jpg"), mime); Unit
    }
    suspend fun teamBanner(slug: String, bytes: ByteArray, mime: String): Unit = withContext(Dispatchers.IO) {
        httpDatei(slugPfad(slug) + "/banner", bytes, "banner." + mime.substringAfter('/', "jpg"), mime); Unit
    }
    suspend fun teamBannerEntfernen(slug: String): Unit = withContext(Dispatchers.IO) {
        http("DELETE", slugPfad(slug) + "/banner", null, auth = true); Unit
    }
    suspend fun teamFreigabe(slug: String): Unit = withContext(Dispatchers.IO) {
        http("POST", slugPfad(slug) + "/freigabe", null, auth = true); Unit
    }
    suspend fun teamTafelnSetzen(slug: String, tafeln: List<TeamTafel>): List<TeamTafel> = withContext(Dispatchers.IO) {
        val body = buildJsonArray {
            tafeln.forEach { t ->
                add(buildJsonObject {
                    put("kennzahl", t.kennzahl); put("sportart", t.sportart); put("accel_only", t.accelOnly)
                    put("nur_brett", t.nurBrett); put("foil_band", t.foilBand); put("nur_teamspots", t.nurTeamspots)
                })
            }
        }.toString()
        json.decodeFromString(TeamBestenlisten.serializer(), http("PUT", slugPfad(slug) + "/tafeln?sprint=1", body, auth = true)).tafeln
    }
    suspend fun teamSpotsSetzen(slug: String, ids: List<Int>): Unit = withContext(Dispatchers.IO) {
        http("PUT", slugPfad(slug) + "/spots", buildJsonArray { ids.forEach { add(it) } }.toString(), auth = true); Unit
    }
    /** Einladungs-Tokens: `join` (direkt Mitglied) und `apply` (Anfrage). */
    suspend fun teamEinladungen(slug: String): Map<String, String> = withContext(Dispatchers.IO) {
        json.decodeFromString(MapSerializer(String.serializer(), String.serializer()), http("GET", slugPfad(slug) + "/einladungen", null, auth = true))
    }
    /** Neuen Link erzeugen (der alte gilt dann nicht mehr), nur Leitung. */
    suspend fun teamEinladungNeu(slug: String, art: String): Map<String, String> = withContext(Dispatchers.IO) {
        json.decodeFromString(MapSerializer(String.serializer(), String.serializer()),
            http("POST", slugPfad(slug) + "/einladungen/$art/neu", null, auth = true))
    }
    suspend fun teamLoeschen(slug: String, name: String): Unit = withContext(Dispatchers.IO) {
        http("POST", slugPfad(slug) + "/loeschen", buildJsonObject { put("name", name) }.toString(), auth = true); Unit
    }
    // `sprint=1`: der Editor kennt die Sprint-Kennzahlen (wie Web teamEventAnlegen/-Aendern).
    suspend fun teamEventAnlegen(slug: String, body: JsonObject): TeamEvent = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamEvent.serializer(), http("POST", slugPfad(slug) + "/events?sprint=1", body.toString(), auth = true))
    }
    suspend fun teamEventAendern(slug: String, id: Int, body: JsonObject): TeamEvent = withContext(Dispatchers.IO) {
        json.decodeFromString(TeamEvent.serializer(), http("PUT", slugPfad(slug) + "/events/$id?sprint=1", body.toString(), auth = true))
    }
    suspend fun teamEventLoeschen(slug: String, id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", slugPfad(slug) + "/events/$id", null, auth = true); Unit
    }
    /** Eventbild hochladen → (banner_url, banner_fokus). */
    suspend fun teamEventBanner(slug: String, id: Int, bytes: ByteArray, mime: String): Pair<String?, String?> = withContext(Dispatchers.IO) {
        val o = json.parseToJsonElement(httpDatei(slugPfad(slug) + "/events/$id/banner", bytes, "event." + mime.substringAfter('/', "jpg"), mime)).jsonObject
        o["banner_url"]?.jsonPrimitive?.contentOrNull to o["banner_fokus"]?.jsonPrimitive?.contentOrNull
    }
    suspend fun teamEventBannerFokus(slug: String, id: Int, fokus: String): Unit = withContext(Dispatchers.IO) {
        http("PUT", slugPfad(slug) + "/events/$id/banner", buildJsonObject { put("fokus", fokus) }.toString(), auth = true); Unit
    }
    suspend fun teamEventBannerEntfernen(slug: String, id: Int): Unit = withContext(Dispatchers.IO) {
        http("DELETE", slugPfad(slug) + "/events/$id/banner", null, auth = true); Unit
    }

    /** Datei-Upload (multipart, Feldname "file") mit denselben Fehlern wie `http` (ApiFehler mit `detail`). */
    private fun httpDatei(path: String, bytes: ByteArray, filename: String, mime: String): String {
        val boundary = "----pumpfoil${System.nanoTime()}"
        val conn = verbindung(path).apply {
            requestMethod = "POST"
            doOutput = true
            setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            setRequestProperty("X-Pumpfoil-Client", CLIENT_ID)
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
            connectTimeout = 15000; readTimeout = 60000
        }
        conn.outputStream.use { out ->
            out.write(("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"$filename\"\r\n" +
                "Content-Type: $mime\r\n\r\n").toByteArray())
            out.write(bytes)
            out.write("\r\n--$boundary--\r\n".toByteArray())
        }
        val code = antwort(conn)
        val text = (if (code in 200..299) conn.inputStream else conn.errorStream)?.bufferedReader()?.readText() ?: ""
        if (code !in 200..299) {
            if (code == 401) { appContext?.let { logout(it) }; onUnauthorized?.invoke() }
            val detail = runCatching { json.parseToJsonElement(text).jsonObject["detail"]?.jsonPrimitive?.contentOrNull }.getOrNull()
            throw ApiFehler(code, detail, if (code == 401) I18n.t("err.sessionExpired") else "Serverfehler ($code)")
        }
        return text
    }

    // Garmin Reverse-Pairing: der auf der Uhr angezeigte Code wird hier eingelöst.
    // `label` = die im Assistenten gewaehlte Marke. Stand bis 11.09.2026 fest auf "Garmin" —
    // dadurch trugen fremde Uhren den Namen "Garmin" in der Geraeteliste und unter jeder ihrer
    // Aufnahmen im Feed (dieselbe Zeile gab es in der iOS-App). Der Server korrigiert das seit
    // dem 12.09. anhand der gemeldeten Plattform (naming.geraete_label); hier steht die Wurzel.
    /** Antwort auf pair-claim: `deviceId` zum Warten auf die Uhr (pairConfirmed), `already` = war schon verbunden. */
    data class Claim(val deviceId: Int?, val already: Boolean)

    suspend fun pairClaim(code: String, label: String = "Garmin"): Claim = withContext(Dispatchers.IO) {
        val body = buildJsonObject { put("code", code.trim().uppercase()); put("label", label) }.toString()
        // 400 = Code falsch oder abgelaufen: lesbar sagen statt „Serverfehler (400)" (wie PWA account.claimBad).
        val text = try { http("POST", "/api/devices/pair-claim", body, auth = true) }
        catch (e: RuntimeException) { if (e.message?.contains("(400)") == true) throw RuntimeException(I18n.t("account.claimBad")) else throw e }
        val o = try { json.parseToJsonElement(text).jsonObject } catch (_: Exception) { null }
        Claim(o?.get("device_id")?.jsonPrimitive?.intOrNull, o?.get("already")?.jsonPrimitive?.booleanOrNull ?: false)
    }

    /** Hat die Uhr das Token abgeholt? Erst dann gilt sie als verbunden (wie PWA PairWarten, 14.10.2026). */
    suspend fun pairConfirmed(deviceId: Int): Boolean = withContext(Dispatchers.IO) {
        val o = json.parseToJsonElement(http("GET", "/api/devices/pair-confirmed/$deviceId", null, auth = true)).jsonObject
        o["confirmed"]?.jsonPrimitive?.booleanOrNull ?: false
    }

    // Anzeigename zur gewaehlten Marke (gleiche Tabelle wie server-seitig).
    fun markeLabel(wahl: String?): String = when (wahl) {
        "apple" -> "Apple Watch"
        "wear" -> "Wear OS"
        "amazfit" -> "Amazfit"
        else -> "Garmin"
    }

    // Garmin Forward-Pairing: Code erzeugen -> in die Garmin-Connect-App-Einstellungen eintragen.
    @kotlinx.serialization.Serializable
    data class PairingCode(val code: String, val expires_at: String)
    suspend fun generatePairingCode(): PairingCode = withContext(Dispatchers.IO) {
        json.decodeFromString(PairingCode.serializer(), http("POST", "/api/devices/pairing-code", null, auth = true))
    }

    @kotlinx.serialization.Serializable
    private data class TokenResp(val access_token: String)

    @kotlinx.serialization.Serializable
    private data class MintResp(val device_token: String)

    // Authentifizierter GET, der rohe Bytes zurückgibt (z. B. share.png).
    /** Wie `httpBytes`, gibt zusaetzlich einen Antwort-Header zurueck (fuer `X-Card-Dim`). */
    private fun httpBytesMitHeader(path: String, header: String): Pair<ByteArray, String?> {
        val conn = verbindung(path).apply {
            requestMethod = "GET"; connectTimeout = 15000; readTimeout = 30000
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
        }
        val code = antwort(conn)
        conn.getHeaderField("X-Refresh-Token")?.takeIf { it.isNotBlank() }?.let { rt ->
            token = rt; appContext?.let { c -> prefs(c).edit().putString("token", rt).apply() }
        }
        if (code !in 200..299) {
            if (code == 401) { appContext?.let { logout(it) }; onUnauthorized?.invoke() }
            throw RuntimeException(if (code == 401) I18n.t("err.sessionExpired") else "Serverfehler ($code)")
        }
        val wert = conn.getHeaderField(header)
        return conn.inputStream.use { it.readBytes() } to wert
    }

    private fun httpBytes(path: String): ByteArray {
        val conn = verbindung(path).apply {
            requestMethod = "GET"; connectTimeout = 15000; readTimeout = 30000
            token?.let { setRequestProperty("Authorization", "Bearer $it") }
        }
        val code = antwort(conn)
        conn.getHeaderField("X-Refresh-Token")?.takeIf { it.isNotBlank() }?.let { rt ->
            token = rt; appContext?.let { c -> prefs(c).edit().putString("token", rt).apply() }
        }
        if (code !in 200..299) {
            if (code == 401) { appContext?.let { logout(it) }; onUnauthorized?.invoke() }
            // ApiFehler mit `detail` (z. B. GPS-Kunst kunst.err.<code>); Meldung wie bisher.
            val detail = runCatching {
                json.parseToJsonElement(conn.errorStream?.bufferedReader()?.readText() ?: "").jsonObject["detail"]?.jsonPrimitive?.contentOrNull
            }.getOrNull()
            throw ApiFehler(code, detail, if (code == 401) I18n.t("err.sessionExpired") else "Serverfehler ($code)")
        }
        return conn.inputStream.use { it.readBytes() }
    }

    // Client-Kennung: Plattform/Version -> Server gated video-Plattformen (IG/TikTok erst ab
    // App-Version mit Anzeige; bis dahin bekommt die App nur YouTube). Siehe server/app/videos.py.
    internal val CLIENT_ID = "android/" + BuildConfig.VERSION_NAME

    /** Federation-Fahrerseite (FedApi.kt): derselbe Aufruf mit Token wie ueberall, Antwort als Text. */
    internal fun fedHttp(method: String, path: String, body: String? = null): String = http(method, path, body, auth = true)

    private fun http(method: String, path: String, body: String?, auth: Boolean): String {
        val conn = verbindung(path).apply {
            requestMethod = method
            connectTimeout = 15000
            readTimeout = 30000
            setRequestProperty("X-Pumpfoil-Client", CLIENT_ID)
            if (auth) token?.let { setRequestProperty("Authorization", "Bearer $it") }
            // App im Hintergrund (Upload-Worker, Recorder): der Server soll uns dann NICHT als
            // online fuehren (gruener Punkt, server/app/api/deps.py) — sonst gaelte als online,
            // wer gerade nur eine Aufnahme hochlaedt, waehrend das Handy in der Tasche steckt.
            if (auth && !OnlineStatus.vordergrund) setRequestProperty("X-Foil-Sichtbar", "0")
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
            }
        }
        if (body != null) {
            try { conn.outputStream.use { it.write(body.toByteArray()) } }
            catch (e: java.io.IOException) { LesendeKopie.netzfehler(conn.url); throw e }
        }
        val code = antwort(conn)
        // Sliding-Refresh: bei knapper Restlaufzeit schickt der Server ein frisches Token mit.
        conn.getHeaderField("X-Refresh-Token")?.takeIf { it.isNotBlank() }?.let { rt ->
            token = rt
            appContext?.let { c -> prefs(c).edit().putString("token", rt).apply() }
        }
        val text = (if (code in 200..299) conn.inputStream else conn.errorStream)
            ?.bufferedReader()?.readText() ?: ""
        if (code !in 200..299) {
            // 401 auf einen authentifizierten Request = Session abgelaufen/ungültig -> abmelden + Login.
            // (Bei auth=false, z. B. Login, bleibt 401 = falsche Zugangsdaten.)
            if (code == 401 && auth) {
                appContext?.let { logout(it) }
                onUnauthorized?.invoke()
            }
            // `detail` mitgeben (Teams: Fehlercodes wie `anmeldungen_aus`, Texte unter team.err.<code>). Die Meldung
            // bleibt dieselbe wie vorher — wer nur `message` liest (pairClaim prueft „(400)"), merkt nichts.
            val detail = runCatching { json.parseToJsonElement(text).jsonObject["detail"]?.jsonPrimitive?.contentOrNull }.getOrNull()
            throw ApiFehler(code, detail,
                when {
                    code == 401 && auth -> I18n.t("err.sessionExpired")
                    code == 401 -> I18n.t("login.badCreds")
                    else -> "Serverfehler ($code)"
                }
            )
        }
        return text
    }
}

/** Fehlerantwort der API: Meldung wie bisher, dazu HTTP-Status und der `detail`-Code des Servers (falls Text). */
class ApiFehler(val status: Int, val detail: String?, meldung: String) : RuntimeException(meldung)
