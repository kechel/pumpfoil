package org.pumpfoil.app

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject

/**
 * Laeufe besonderer Art (Web lib/laufArt.ts, 25./26.12.2026).
 *
 * Skitour: der Server liefert die Aufstiege in Lauf-Form unter metrics.aufstieg.liste. Hier werden sie HINTER die Abfahrten in
 * analysis.segments gehaengt — damit stehen sie in Lauf-Tabelle, Puls, Karte, Abspielen und Vergleich. Hinten und nicht
 * einsortiert: die Nummern der Abfahrten bleiben die des Servers (Aussortieren, Kuerzen, Rekorde). Zeitlich geordnet wird erst in
 * der Anzeige (`zeitfolge`). Seilspringen ohne Spur (drinnen): die Serien kommen aus metrics.seil.liste.
 */
val Segment.istAufstieg: Boolean get() = art == "auf"

private val laufJson = Json { ignoreUnknownKeys = true; coerceInputValues = true }

private fun laeufeAus(liste: JsonArray?, nurMitSpur: Boolean): List<Segment> = liste.orEmpty().mapNotNull { x: JsonElement ->
    val o = x as? JsonObject ?: return@mapNotNull null
    // ohne Spurindex gehoert ein Aufstieg nicht auf die Karte (das Datenmodell kennt nur 0 statt „fehlt")
    if (nurMitSpur && (o["i_start"] == null || o["i_start"] is JsonNull)) return@mapNotNull null
    runCatching { laufJson.decodeFromJsonElement(Segment.serializer(), o) }.getOrNull()
}

/** Antwort mit `analysis` anpassen; mehrfach aufrufen schadet nicht. Alle anderen Sportarten kommen unveraendert zurueck. */
fun SessionDetail.mitAufstiegen(): SessionDetail {
    val a = analysis ?: return this
    val segs = a.segments.orEmpty()
    val auf = a.metrics?.aufstieg?.liste
    if (auf != null && segs.none { it.istAufstieg }) {
        val neu = laeufeAus(auf, nurMitSpur = true)
        return if (neu.isEmpty()) this else copy(analysis = a.copy(segments = segs + neu))
    }
    val serien = a.metrics?.seil?.liste
    if (serien != null && segs.isEmpty()) {
        val neu = laeufeAus(serien, nurMitSpur = false)
        return if (neu.isEmpty()) this else copy(analysis = a.copy(segments = neu))
    }
    return this
}

/** Indizes der Laeufe in zeitlicher Folge; ohne Aufstiege die Reihenfolge des Servers. */
fun List<Segment>.zeitfolge(): List<Int> =
    if (any { it.istAufstieg }) indices.sortedBy { this[it].tStartMs ?: 0.0 } else indices.toList()

/** Laufnummer zur Anzeige: „3", bei Touren „↓3" (Abfahrt) bzw. „↑2" (Aufstieg). */
fun List<Segment>.laufNr(i: Int): String = when {
    none { it.istAufstieg } -> "${i + 1}"
    getOrNull(i)?.istAufstieg != true -> "↓${i + 1}"
    else -> "↑${take(i + 1).count { it.istAufstieg }}"
}
