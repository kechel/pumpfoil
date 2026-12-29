package org.pumpfoil.app

/**
 * Gemerkte Supporter-Stufen (Web lib/supporter.ts, Jan 29.12.2026): eine bekannte Stufe steht sofort da, auch nach einem Neustart.
 * Andere Fahrer werden nach 6 h neu gefragt, die eigene Stufe bei jedem Start, nach dem Absenden von Feedback und alle 10 min.
 * Gemerkt wird auch „kein Badge" (0), sonst fragte jede Liste wieder nach allen. Ohne Android-Klassen, damit es pruefbar bleibt.
 */
class SupporterMerker(start: Long) {
    private data class Eintrag(val stufe: Int, val zeit: Long)
    private val gemerkt = HashMap<Int, Eintrag>()
    private var eigeneAb = start

    fun faellig(id: Int, ich: Int?, jetzt: Long): Boolean {
        val g = gemerkt[id] ?: return true
        return if (id == ich) g.zeit < eigeneAb || jetzt - g.zeit >= EIGENE_MS else jetzt - g.zeit >= FRISCH_MS
    }

    /** `gefragt` = Zeitpunkt VOR dem Aufruf: Feedback waehrenddessen fragt noch einmal. */
    fun uebernehmen(ids: Collection<Int>, stufen: Map<Int, Int>, gefragt: Long) {
        for (id in ids) gemerkt[id] = Eintrag(stufen[id] ?: 0, gefragt)
    }

    fun eigeneNeu(jetzt: Long) { eigeneAb = jetzt }
    fun stufen(): Map<Int, Int> = gemerkt.filterValues { it.stufe > 0 }.mapValues { it.value.stufe }

    /** Zeilen „id,stufe,zeit". */
    fun alsText(): String = gemerkt.entries.joinToString("\n") { (id, e) -> "$id,${e.stufe},${e.zeit}" }

    fun lesen(text: String?, jetzt: Long) {
        text?.lineSequence()?.forEach { z ->
            val t = z.split(",")
            val id = t.getOrNull(0)?.toIntOrNull(); val stufe = t.getOrNull(1)?.toIntOrNull(); val zeit = t.getOrNull(2)?.toLongOrNull()
            if (t.size == 3 && id != null && stufe != null && zeit != null && zeit <= jetzt && jetzt - zeit < VERGESSEN_MS) gemerkt[id] = Eintrag(stufe, zeit)
        }
    }

    companion object {
        const val EIGENE_MS = 10 * 60_000L - 1000
        const val FRISCH_MS = 6 * 3600_000L
        const val VERGESSEN_MS = 7 * 24 * 3600_000L   // aelter: lieber kein Badge als ein laengst abgelaufenes

        /** Eigene User-ID aus dem Anmelde-Token (Feld `sub`), null ohne oder mit unlesbarem Token. */
        fun idAusToken(token: String?): Int? = try {
            val teil = String(java.util.Base64.getUrlDecoder().decode(token!!.split(".")[1]))
            Regex("\"sub\"\\s*:\\s*\"?(\\d+)").find(teil)?.groupValues?.get(1)?.toIntOrNull()
        } catch (_: Exception) { null }
    }
}
