package org.pumpfoil.app

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Federation-Fahrerseite: Rueckfall der Texte wie im Web (fedKette) und Lesen von GET /api/fed/global. */
class FedTexteTest {
    @Test fun rueckfallWieImWeb() {
        val k = "consent.netzweit.haken"
        val de = fedText(k, "de"); val en = fedText(k, "en")
        assertNotNull(de); assertNotNull(en); assertNotEquals(de, en)
        assertEquals(de, fedText(k, "de-AT"))          // Mundart ohne eigenen Eintrag -> Deutsch
        assertEquals(en, fedText(k, "xx"))             // unbekannte Sprache -> Englisch
        assertNotEquals(en, fedText(k, "fr"))          // eigene Uebersetzung
        assertNull(fedText("gibt.es.nicht", "de"))
        assertNull(fedText("eventAdmin.x", "de"))      // Admin-Schluessel sind nicht in der App
    }

    @Test fun platzhalterBleibenErhalten() {
        assertTrue(fedText("fed.gast", "de")!!.contains("{heimat}"))
    }

    @Test fun globalLesen() {
        val j = Json { ignoreUnknownKeys = true; coerceInputValues = true }
        val s = j.decodeFromString(NetzStand.serializer(),
            """{"fed_global":null,"global_events_aus":false,"details_netzweit":false,"gast":false,"gast_ja":null,"jung":false,"abfrage":false,"verbunden":[]}""")
        assertNull(s.fedGlobal); assertFalse(s.istGast); assertFalse(s.abfrage)
        val g = j.decodeFromString(NetzStand.serializer(), """{"fed_global":true,"gast":true,"abfrage":true,"verbunden":["a"]}""")
        assertEquals(true, g.fedGlobal); assertTrue(g.istGast); assertTrue(g.abfrage)
        // aeltere Server ohne `abfrage`: nie ein Dialog
        assertFalse(j.decodeFromString(NetzStand.serializer(), """{"fed_global":null}""").abfrage)
    }
}
