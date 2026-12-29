package org.pumpfoil.app

import org.junit.Assert.*
import org.junit.Test

class SupporterMerkerTest {
    private val std = 3600_000L
    private val t0 = 1_800_000_000_000L

    @Test fun andereNachSechsStundenEigeneNachStartUndZehnMinuten() {
        val alt = SupporterMerker(t0)
        assertTrue(alt.faellig(5, 1, t0))
        alt.uebernehmen(listOf(1, 5, 6), mapOf(1 to 1, 5 to 3), t0 + 1)
        assertEquals(mapOf(1 to 1, 5 to 3), alt.stufen())
        assertFalse(alt.faellig(6, 1, t0 + 5 * std))                       // „kein Badge" ist auch gemerkt
        assertTrue(alt.faellig(5, 1, t0 + 6 * std + 1))
        assertFalse(alt.faellig(1, 1, t0 + 60_000)); assertTrue(alt.faellig(1, 1, t0 + 600_001))

        val neu = SupporterMerker(t0 + std)                                  // Neustart eine Stunde spaeter
        neu.lesen(alt.alsText() + "\nkaputt\n7,2", t0 + std)
        assertEquals(alt.stufen(), neu.stufen())
        assertFalse(neu.faellig(5, 1, t0 + std)); assertTrue(neu.faellig(1, 1, t0 + std))
        SupporterMerker(t0).also { it.lesen(alt.alsText(), t0 + 8 * 24 * std); assertTrue(it.stufen().isEmpty()) }
    }

    @Test fun nachFeedbackEigeneSofort() {
        val m = SupporterMerker(t0); m.uebernehmen(listOf(1), emptyMap(), t0)
        m.eigeneNeu(t0 + 5)
        assertTrue(m.faellig(1, 1, t0 + 5)); assertFalse(m.faellig(1, 2, t0 + 5))
    }

    @Test fun eigeneIdAusToken() {
        val b = java.util.Base64.getUrlEncoder().withoutPadding().encodeToString("{\"sub\": \"42\", \"iat\": 1}".toByteArray())
        assertEquals(42, SupporterMerker.idAusToken("x.$b.y")); assertNull(SupporterMerker.idAusToken(null)); assertNull(SupporterMerker.idAusToken("kaputt"))
    }
}
