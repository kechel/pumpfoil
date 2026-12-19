package org.pumpfoil.app

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.setValue
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

// Federation — Fahrer-Seite der App (07.12.2026, wie web/src/federation/fed.ts und die dort genutzten Endpunkte).
// Nur Nutzer-Endpunkte; alles unter /api/fed/admin… bleibt draussen. Ohne Federation antwortet der Server mit 404 —
// dann zeigt die App nirgends etwas davon (FedApi.aktiv).

/** GET /api/fed/global. `abfrage` (FED_ABFRAGE): Dialog beim Login nur mit true; `verbunden` leer -> Hinweis ohne Partner. */
@Serializable
data class NetzStand(
    @SerialName("fed_global") val fedGlobal: Boolean? = null,
    @SerialName("global_events_aus") val globalEventsAus: Boolean = false,
    @SerialName("details_netzweit") val detailsNetzweit: Boolean = false,
    val gast: JsonElement? = null,
    val jung: Boolean = false,
    val abfrage: Boolean = false,
    val verbunden: List<String> = emptyList(),
    /** FED_PERFORMANCE_TOR (19.12.2026): false = Performance-Board ohne Zustimmung; fehlt (alter Server) = Tor. */
    @SerialName("performance_tor") val performanceTor: Boolean = true,
) {
    /** Gast eines anderen Knotens (entscheidet bei seiner Heimat) — wie im Web `!!gast`. */
    val istGast: Boolean get() = when (val g = gast) {
        null -> false
        is JsonPrimitive -> g.booleanOrNull ?: (g.contentOrNull?.isNotEmpty() == true && g.contentOrNull != "null")
        is JsonObject -> true
        else -> false
    }
}

@Serializable data class FedGastHeimat(val heimat: String = "", @SerialName("heimat_url") val heimatUrl: String = "")
@Serializable data class FedFreigaben(val instanz: String = "", val gast: FedGastHeimat? = null)

@Serializable data class FedWeiterleitung(val verteiler: Boolean = false, val gast: Boolean = false, val heimat: String? = null,
                                          val weiterleitung: Boolean = false)

@Serializable data class FedFahrtbild(val an: Boolean = false, val eigen: Boolean? = null, val vorgabe: Boolean = true)

@Serializable data class FedEinw(val art: String = "", val wert: String = "", val zeit: String? = null, val textfassung: String = "",
                                 val weg: String = "", val details: JsonObject? = null)
@Serializable data class FedEinwilligungen(val stand: List<FedEinw> = emptyList(), val verlauf: List<FedEinw> = emptyList())

@Serializable data class FedMeinPartner(
    val instanz: String = "", @SerialName("basis_url") val basisUrl: String = "", val stufe: Int = 1,
    @SerialName("stufe2_verbindung") val stufe2Verbindung: Boolean = false,
    @SerialName("gleicher_betreiber") val gleicherBetreiber: Boolean = false, val ersatz: Boolean = false,
    val profil: Boolean = false, val sessions: Int = 0, val details: Int = 0, val zuletzt: String? = null, val wartet: Int = 0,
    @SerialName("quittiert_bis_aktuell") val quittiertBisAktuell: Boolean? = null,
)
@Serializable data class FedMeineDatenAntwort(val gast: Boolean = false, val stufe: Int? = null, val partner: List<FedMeinPartner> = emptyList(),
                                              val weitere: List<String> = emptyList(), val verbunden: List<String> = emptyList())

@Serializable data class FedFenster(val bezeichnung: String? = null, val url: String? = null, val werbung: String? = null,
                                    @SerialName("werbung_breit") val werbungBreit: String? = null,
                                    @SerialName("werbung_alt") val werbungAlt: String? = null)
@Serializable data class FedLand(@SerialName("hosting_land") val hostingLand: String? = null, val rechtsraum: String? = null,
                                 val eu: Boolean = true, val instanz: String? = null)
@Serializable data class FedKnoten(val instanz: String = "", val ich: Boolean = false, val status: String = "ok", val icon: String? = null,
                                   val plattform: FedFenster? = null, val land: FedLand? = null)
@Serializable data class FedKante(val a: String = "", val b: String = "", val eigen: Boolean = false, val aktiv: Boolean = true,
                                  val stufe: Map<String, Int?> = emptyMap(), val stufe5: Boolean = false)
@Serializable data class FedNetz(val ich: String? = null, val knoten: List<FedKnoten> = emptyList(), val kanten: List<FedKante> = emptyList(),
                                 val drittland: List<FedLand> = emptyList())

@Serializable data class FedEmpfaenger(val instanz: String = "", val direkt: List<String> = emptyList(),
                                       val zwillinge: List<String> = emptyList(), val netz: List<String> = emptyList())

/** Ort/Spot, genaue Startzeit, Puls im Netz + „Bild der Fahrt" (null = Vorgabe des Knotens). Wie web NetzFelder. */
data class NetzFelder(val ort: Boolean, val uhrzeit: Boolean, val puls: Boolean, val fahrtbild: Boolean? = null) {
    operator fun get(feld: String): Boolean = when (feld) { "ort" -> ort; "uhrzeit" -> uhrzeit; "puls" -> puls; else -> false }
    fun mit(feld: String, an: Boolean) = when (feld) { "ort" -> copy(ort = an); "uhrzeit" -> copy(uhrzeit = an); "puls" -> copy(puls = an); else -> this }
    companion object {
        /** Vorgabe des KNOTENS (der gibt nur frei). */
        val AN = NetzFelder(ort = true, uhrzeit = true, puls = true)
        /** Vorbelegung der Fahrer-Wahl (01.12.2026): Puls NICHT vorausgewaehlt (Art. 9 DSGVO), wie web FELDER_VORGABE. */
        val VORGABE = NetzFelder(ort = true, uhrzeit = true, puls = false)
    }
}

/** Eigene Netz-Privatsphaere (GET/PUT /api/fed/netz-privat) mit dem, was der Knoten erlaubt. */
data class FedNetzPrivat(val felder: Map<String, Boolean>, val knoten: Map<String, Boolean>)

object FedApi {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }

    private suspend fun get(pfad: String): String = withContext(Dispatchers.IO) { Api.fedHttp("GET", pfad) }
    private suspend fun put(pfad: String, body: JsonObject): String = withContext(Dispatchers.IO) { Api.fedHttp("PUT", pfad, body.toString()) }

    /** Ist auf diesem Server die Federation an? Einmal je App-Lauf gefragt (404 = aus). Netzfehler: noch unbekannt. */
    var aktivStand by mutableStateOf<Boolean?>(null)
        private set

    suspend fun aktiv(): Boolean {
        aktivStand?.let { return it }
        return try {
            get("/api/fed/ich"); aktivStand = true; true
        } catch (e: ApiFehler) {
            // 404: Server ohne Federation. Andere Fehler (401, 5xx) nicht merken — wie im Web gilt dann „aus".
            if (e.status == 404) aktivStand = false
            false
        } catch (_: Exception) { false }
    }

    suspend fun global(): NetzStand = json.decodeFromString(NetzStand.serializer(), get("/api/fed/global"))

    /** PUT /api/fed/global — Antwort beim Beenden: Zahl der abgemeldeten Events und verlassenen Teams. */
    suspend fun globalSetzen(an: Boolean): Pair<Int, Int> {
        val r = json.parseToJsonElement(put("/api/fed/global", buildJsonObject { put("fed_global", an) })).jsonObject
        return (r["abgemeldet_events"]?.jsonPrimitive?.intOrNull ?: 0) to (r["ausgetreten_teams"]?.jsonPrimitive?.intOrNull ?: 0)
    }

    suspend fun detailsSetzen(an: Boolean) { put("/api/fed/details-netzweit", buildJsonObject { put("an", an) }) }

    /** Beim Ja (Review A7): jedes Feld ausdruecklich speichern (`beim_ja`), wie web felderSpeichern. */
    suspend fun felderSpeichern(f: NetzFelder) {
        put("/api/fed/netz-privat", buildJsonObject {
            put("ort", f.ort); put("uhrzeit", f.uhrzeit); put("puls", f.puls)
            f.fahrtbild?.let { put("fahrtbild", it) }
            put("beim_ja", true)
        })
    }

    suspend fun knotenPrivat(): NetzFelder {
        val o = json.parseToJsonElement(get("/api/fed/netz-privat/knoten")).jsonObject
        fun b(k: String) = o[k]?.jsonPrimitive?.booleanOrNull ?: true
        return NetzFelder(b("ort"), b("uhrzeit"), b("puls"))
    }

    private fun netzPrivatAus(text: String): FedNetzPrivat {
        val o = json.parseToJsonElement(text).jsonObject
        val felder = o.filterKeys { it != "knoten" }.mapNotNull { (k, v) -> (v as? JsonPrimitive)?.booleanOrNull?.let { k to it } }.toMap()
        val kn = (o["knoten"] as? JsonObject)?.mapNotNull { (k, v) -> (v as? JsonPrimitive)?.booleanOrNull?.let { k to it } }?.toMap() ?: emptyMap()
        return FedNetzPrivat(felder, kn)
    }

    suspend fun netzPrivat(): FedNetzPrivat = netzPrivatAus(get("/api/fed/netz-privat"))
    suspend fun netzPrivatSetzen(felder: Map<String, Boolean>): FedNetzPrivat =
        netzPrivatAus(put("/api/fed/netz-privat", buildJsonObject { felder.forEach { (k, v) -> put(k, v) } }))

    suspend fun fahrtbild(): FedFahrtbild = json.decodeFromString(FedFahrtbild.serializer(), get("/api/fed/fahrtbild"))
    suspend fun fahrtbildSetzen(an: Boolean): FedFahrtbild =
        json.decodeFromString(FedFahrtbild.serializer(), put("/api/fed/fahrtbild", buildJsonObject { put("an", an) }))

    suspend fun freigaben(): FedFreigaben = json.decodeFromString(FedFreigaben.serializer(), get("/api/fed/freigaben"))
    suspend fun einwilligungen(): FedEinwilligungen = json.decodeFromString(FedEinwilligungen.serializer(), get("/api/fed/einwilligungen"))
    suspend fun meineDaten(): FedMeineDatenAntwort = json.decodeFromString(FedMeineDatenAntwort.serializer(), get("/api/fed/meine-daten"))
    suspend fun netzAnsicht(): FedNetz = json.decodeFromString(FedNetz.serializer(), get("/api/fed/netz-ansicht"))
    suspend fun empfaenger(): FedEmpfaenger = json.decodeFromString(FedEmpfaenger.serializer(), get("/api/fed/empfaenger"))

    suspend fun weiterleitung(): FedWeiterleitung = json.decodeFromString(FedWeiterleitung.serializer(), get("/api/fed/weiterleitung"))
    suspend fun weiterleitungSetzen(an: Boolean): Boolean =
        json.parseToJsonElement(put("/api/fed/weiterleitung", buildJsonObject { put("an", an) })).jsonObject["weiterleitung"]
            ?.jsonPrimitive?.booleanOrNull ?: an
}

/** Fehlertext einer Federation-Antwort: `detail` des Servers (Text), sonst die Meldung — wie web fehlerText. */
fun fedFehlerRoh(e: Throwable): String = (e as? ApiFehler)?.detail?.takeIf { it.isNotBlank() } ?: (e.message ?: e.toString())

/** Federation an? null solange unbekannt (wird beim ersten Aufruf gefragt). */
@Composable
fun rememberFedAktiv(): Boolean? {
    val stand = FedApi.aktivStand
    var gefragt by androidx.compose.runtime.remember { mutableStateOf(stand != null) }
    LaunchedEffect(Unit) { if (FedApi.aktivStand == null) FedApi.aktiv(); gefragt = true }
    return FedApi.aktivStand ?: if (gefragt) false else null
}

/** Einmal geladener Wert (null bei Fehler oder solange er laedt) — fuer die reinen Anzeigen. */
@Composable
fun <T> rememberFedLaden(vararg schluessel: Any?, laden: suspend () -> T): T? {
    val w by produceState<T?>(null, *schluessel) { value = try { laden() } catch (_: Exception) { null } }
    return w
}
