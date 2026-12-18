package org.pumpfoil.app

import java.util.Calendar
import java.util.TimeZone

/**
 * Zeitraeume der Bestenlisten und Rekorde (Vorschlag eines Fahrers 18.12.2026, Jan: „direkt so implementieren"): statt
 * „1 Jahr" die Kalenderjahre — dieses und das letzte, beschriftet mit der Jahreszahl (sprachneutral, UTC wie der Server,
 * server/app/api/community.py `_cutoff`). „365d" kennt der Server weiter, fuer aeltere App-Fassungen.
 */
internal val BESTENLISTEN_ZEITRAEUME = listOf("today" to "period.today", "yesterday" to "period.yesterday", "10d" to "period.10d",
    "30d" to "period.30d", "year" to "period.year", "lastyear" to "period.lastyear", "all" to "period.all")

internal fun periodeText(id: String): String {
    val jahr = Calendar.getInstance(TimeZone.getTimeZone("UTC")).get(Calendar.YEAR)
    return when (id) {
        "year" -> jahr.toString()
        "lastyear" -> (jahr - 1).toString()
        "365d" -> I18n.t("period.365d")
        else -> I18n.t(BESTENLISTEN_ZEITRAEUME.firstOrNull { it.first == id }?.second ?: "period.all")
    }
}
