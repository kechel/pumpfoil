package org.pumpfoil.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Lesende Kopie (docs/ERSATZ-SERVER.md, 01.12.2026): reine Umschaltregel aus LesendeKopie.kt. */
class KopieRegelTest {
    @Test fun einFehlschlagSchaltetNicht() {
        val r = KopieRegel()
        assertFalse(r.fehler(1_000))
    }

    @Test fun zweiFehlschlaegeUnter10sSchaltenNicht() {
        val r = KopieRegel()
        assertFalse(r.fehler(0))
        assertFalse(r.fehler(9_999))
        assertTrue(r.fehler(10_000))          // dritter, jetzt >= 10 s nach dem ersten
    }

    @Test fun zweiFehlschlaegeAb10sPruefen() {
        val r = KopieRegel()
        assertFalse(r.fehler(5_000))
        assertTrue(r.fehler(15_000))
        assertTrue(r.fehler(20_000))          // Serie laeuft weiter, jeder weitere darf pruefen
    }

    @Test fun erfolgBeendetDieSerie() {
        val r = KopieRegel()
        assertFalse(r.fehler(0))
        r.erfolg()
        assertFalse(r.fehler(20_000))         // neue Serie
        assertTrue(r.fehler(30_000))
    }

    @Test fun nur5xxUndNetzfehlerZaehlen() {
        assertTrue(KopieRegel.zaehlt(null))
        assertTrue(KopieRegel.zaehlt(500))
        assertTrue(KopieRegel.zaehlt(503))
        assertFalse(KopieRegel.zaehlt(404))
        assertFalse(KopieRegel.zaehlt(401))
        assertFalse(KopieRegel.zaehlt(200))
    }

    @Test fun listeNurHttpsHoechstensDrei() {
        assertEquals(emptyList<String>(), KopieRegel.liste("""{"lesen": []}"""))
        assertEquals(emptyList<String>(), KopieRegel.liste("kaputt"))
        assertEquals(emptyList<String>(), KopieRegel.liste("""{"anders": 1}"""))
        assertEquals(listOf("https://a.example/x", "https://b.example", "https://c.example"),
            KopieRegel.liste("""{"lesen": ["https://a.example/x/", "http://unsicher.example", "https://b.example", "https://c.example", "https://d.example"]}"""))
    }

    @Test fun minutenAusDemStand() {
        val jetzt = java.time.OffsetDateTime.parse("2026-12-01T10:30:00+00:00").toInstant().toEpochMilli()
        assertEquals(12L, KopieRegel.minuten("2026-12-01T10:18:00+00:00", jetzt))
        assertEquals(11L, KopieRegel.minuten("2026-12-01T10:18:00.123456+00:00", jetzt))   // abgerundet
        assertEquals(30L, KopieRegel.minuten("2026-12-01T11:00:00+01:00", jetzt))
        assertEquals(5L, KopieRegel.minuten("2026-12-01T10:25:00", jetzt))       // ohne Zone = UTC
        assertEquals(0L, KopieRegel.minuten("2026-12-01T10:31:00+00:00", jetzt)) // Uhr vorgehend: nie negativ
        assertNull(KopieRegel.minuten("1", jetzt))                               // Stand unbekannt
        assertNull(KopieRegel.minuten(null, jetzt))
    }

    @Test fun umschreibenNurDenHauptserver() {
        val h = "https://pumpfoil.org"
        val k = "https://kopie.example/lesen"
        assertEquals("$k/media/a.jpg", KopieRegel.umschreiben("$h/media/a.jpg", h, k))
        assertEquals("$k/api/public/video-thumb/x", KopieRegel.umschreiben("$h/api/public/video-thumb/x", h, k))
        assertEquals("https://img.youtube.com/x.jpg", KopieRegel.umschreiben("https://img.youtube.com/x.jpg", h, k))
        assertEquals("https://pumpfoil.organic/x", KopieRegel.umschreiben("https://pumpfoil.organic/x", h, k))
        assertEquals("$h/media/a.jpg", KopieRegel.umschreiben("$h/media/a.jpg", h, null))
    }

    @Test fun hostDesHauptservers() {
        assertEquals("pumpfoil.org", KopieRegel.host("https://pumpfoil.org"))
        assertEquals("10.0.2.2", KopieRegel.host("http://10.0.2.2:8090"))
    }
}
