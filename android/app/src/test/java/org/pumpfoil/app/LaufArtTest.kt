package org.pumpfoil.app

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/** Skitour und Seilspringen: Laeufe aus den Metriken (LaufArt.kt, Web lib/laufArt.ts). */
class LaufArtTest {
    private val json = Json { ignoreUnknownKeys = true; coerceInputValues = true }
    private fun lies(analyse: String): SessionDetail =
        json.decodeFromString(SessionDetail.serializer(), """{"id":1,"started_at":"2026-12-25T10:00:00Z","analysis":$analyse}""")

    @Test fun skitour() {
        val s = lies("""{"segments":[{"i_start":50,"i_end":60,"t_start_ms":5000},{"i_start":90,"i_end":99,"t_start_ms":9000}],
            "metrics":{"aufstieg":{"hm":184,"zeit_s":2872,"weg_m":2968,"hm_h":null,"liste":[
              {"art":"auf","i_start":0,"i_end":49,"t_start_ms":0,"hm":34,"hm_h":320,"steigung_pct":9.0},
              {"art":"auf","i_start":null,"i_end":null,"t_start_ms":100,"hm":9},
              {"art":"auf","i_start":61,"i_end":89,"t_start_ms":6100,"hm":21}]}}}""").mitAufstiegen()
        val segs = s.analysis!!.segments.orEmpty()
        assertEquals(4, segs.size)                                        // Aufstieg ohne Spurindex bleibt weg
        assertEquals(listOf(false, false, true, true), segs.map { it.istAufstieg })
        assertEquals(listOf(2, 0, 3, 1), segs.zeitfolge())
        assertEquals(listOf("↑1", "↓1", "↑2", "↓2"), segs.zeitfolge().map { segs.laufNr(it) })
        assertEquals(34.0, segs[2].hm!!, 0.0)
        assertEquals(4, s.mitAufstiegen().analysis!!.segments!!.size)     // zweimal schadet nicht
    }

    @Test fun seilspringenOhneSpur() {
        val s = lies("""{"segments":[],"metrics":{"seil":{"serien":2,"versuche":1,"spruenge":49,"zeit_s":20.5,"takt_min":123.6,"max_spruenge":42,
            "max_lauf":1,"liste":[{"art":"seil","i_start":null,"i_end":null,"t_start_ms":0,"duration_s":2.9,"spruenge":7,"takt_min":136.4,"hr_avg":null},
            {"art":"seil","t_start_ms":7415,"duration_s":17.6,"spruenge":42,"takt_min":121.0,"hr_avg":131.5}]}}}""").mitAufstiegen()
        val segs = s.analysis!!.segments.orEmpty()
        assertEquals(listOf(7, 42), segs.map { it.spruenge })
        assertEquals(listOf("1", "2"), segs.indices.map { segs.laufNr(it) })
        assertEquals(131.5, segs[1].hrAvg!!, 0.0)
        assertTrue(sessionStatsTeile(s.analysis!!, s.analysis!!.metrics).first().startsWith("49 "))
    }

    @Test fun andereSportartenUnveraendert() {
        val s = lies("""{"segments":[{"i_start":1,"i_end":9,"t_start_ms":1000}],"metrics":{"num_segments":1}}""")
        assertSame(s, s.mitAufstiegen())
        assertEquals("1", s.analysis!!.segments!!.laufNr(0))
    }
}
