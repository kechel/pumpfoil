package org.pumpfoil.app

import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.EOFException
import java.io.File
import java.io.IOException
import java.net.ConnectException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLHandshakeException

/** Protokoll der HUAWEI-Strecke: Ring, Zusammenfassung der Nachrichten, wer sendet, Netzfehler der Anmeldung. */
class ProtokollTest {
    @get:Rule val tmp = TemporaryFolder()

    @Test fun ringUeberlebtNeustartUndBleibtBegrenzt() {
        val f = File(tmp.root, "p/ring.txt")
        val r = Ringprotokoll(f, max = 10)
        repeat(12) { r.dazu(it.toLong(), "", "handy", "z$it") }
        r.dazu(99, "7", "uhr", "nach dem Kuerzen")
        val neu = Ringprotokoll(f, max = 10)
        val alle = neu.offen("7", 0, 100)
        assertEquals(10, alle.size); assertEquals("nach dem Kuerzen", alle.last().text); assertEquals(13L, alle.last().n)
        assertEquals(14L, neu.dazu(100, "7", "handy", "x").n)       // Nummern laufen nach dem Neustart weiter
        f.appendText("15\t1")                                       // halb geschriebene Zeile
        assertEquals(11, Ringprotokoll(f, max = 10).offen("7", 0, 100).size)
    }

    @Test fun ringTrenntKonten() {
        val r = Ringprotokoll(File(tmp.root, "r.txt"))
        r.dazu(1, "", "handy", "vor der Anmeldung"); r.dazu(2, "7", "handy", "a"); r.dazu(3, "8", "handy", "b")
        assertEquals(listOf("vor der Anmeldung", "a"), r.offen("7", 0, 9).map { it.text })
        assertEquals(listOf("b"), r.offen("8", 1, 9).map { it.text })
        assertEquals(listOf("vor der Anmeldung"), r.offen("", 0, 9).map { it.text })
    }

    @Test fun nieAdressenOderSchluessel() {
        val s = Ringprotokoll.sauber("Fehler bei jemand@example.org mit " + "A1b2C3d4".repeat(5) + "\tEnde\n")
        assertFalse(s.contains("example")); assertFalse(s.contains("A1b2")); assertFalse(s.contains("\t")); assertTrue(s.contains("Ende"))
        assertEquals("end of stream on com.android.okhttp.Address@1f2e3d", Ringprotokoll.sauber("end of stream on com.android.okhttp.Address@1f2e3d"))
        assertEquals("SSLPeerUnverifiedException: x", Ringprotokoll.sauber("SSLPeerUnverifiedException: x"))
    }

    @Test fun nachrichtenZusammengefasst() {
        val n = Nachrichtenreihe()
        assertEquals(listOf("Empfang: Hallo, Hallo Teil 1/1, 90 Zeichen"), n.dazu("Hallo", "Hallo Teil 1/1", 90, true, 1000))
        assertEquals(1, n.dazu("Aufnahme", "Beginn Teil 1/1", 1024, true, 2000).size)
        repeat(99) { assertEquals(0, n.dazu("Aufnahme", "Block", 1024, it % 3 == 0, 3000L + it * 100).size) }
        assertFalse(n.ruht(13_000)); assertTrue(n.ruht(40_000))
        assertEquals("Empfang: Aufnahme, zusammen 100 Teile, 34 Dateien vollstaendig, 100 kB in 10 s", n.schluss())
        assertNull(n.schluss())
        assertEquals(1, n.dazu("Hallo", "x", 1, true, 50_000).size)
        assertNull(n.schluss())                                      // einzelne Nachricht steht schon da
    }

    @Test fun zeilenDerUhr() {
        val a = JSONArray(listOf("1766480000 init 1.0.12", "ohne Zeit", "", "1766480005 Senden: Code 206"))
        assertEquals(listOf(1766480000000L to "init 1.0.12", 0L to "ohne Zeit", 1766480005000L to "Senden: Code 206"), Protokoll.uhrZeilen(a))
        assertEquals(emptyList<Any>(), Protokoll.uhrZeilen(null))
    }

    @Test fun nurTestkontenVorDerAnmeldung() {
        assertTrue(Protokoll.istTestadresse(" Muster-Tester@pumpfoil.org "))
        for (m in listOf(null, "", "jemand@pumpfoil.org", "a-tester@example.org", "a-tester@pumpfoil.org.evil.com")) assertFalse(Protokoll.istTestadresse(m))
        val b = java.util.Base64.getUrlEncoder().withoutPadding()
        assertEquals("42", Protokoll.kontoAus("x." + b.encodeToString("{\"sub\":\"42\"}".toByteArray()) + ".y"))
        assertEquals("", Protokoll.kontoAus("quatsch")); assertEquals("", Protokoll.kontoAus(null))
    }

    private fun phase(e: Throwable) = Netzfehler.von(e)!!.let { it.phase.kurz to it.zeit }

    @Test fun phasen() {
        assertEquals("DNS" to false, phase(UnknownHostException("Unable to resolve host")))
        assertEquals("connect" to false, phase(ConnectException("Connection refused")))
        assertEquals("connect" to true, phase(SocketTimeoutException("failed to connect to x after 15000ms")))
        assertEquals("TLS" to false, phase(SSLHandshakeException("connection closed").apply { initCause(EOFException()) }))
        assertEquals("response" to false, phase(IOException("unexpected end of stream", EOFException())))
        assertEquals("response" to true, phase(SocketTimeoutException("timeout")))
        assertNull(Netzfehler.von(IllegalStateException("x")))
        assertNull(Netzfehler.von(ApiFehler(401, null, "x")))
        assertFalse(Netzfehler.von(UnknownHostException("x"))!!.abgebrochen)
    }

    @Test fun anmeldefehlerLesbar() {
        val t = { k: String -> k }
        val s = AnmeldeText.von(SSLHandshakeException("connection closed"), 1766480000000L, "1.1.57", t)
        assertEquals("login.errAborted\n[TLS · SSLHandshakeException: connection closed · App 1.1.57 · 2025-12-23 08:53 UTC]", s)
        assertEquals("login.errEmail", AnmeldeText.von(ApiFehler(422, null, "Serverfehler (422)"), 0, "", t))
        assertEquals("falsch", AnmeldeText.von(ApiFehler(401, null, "falsch"), 0, "", t))
        assertTrue(AnmeldeText.von(ApiFehler(502, null, "Serverfehler (502)"), 0, "1", t)!!.startsWith("login.errServer\n[HTTP 502"))
        assertTrue(AnmeldeText.von(SocketTimeoutException("timeout"), 0, "1", t)!!.startsWith("login.errSlow\n[response timeout"))
    }

    @Test fun zweiterVersuchNurBeiAbbruch() = runBlocking {
        var n = 0
        assertEquals("ok", Protokoll.anmeldung("E-Mail", null) { if (++n == 1) throw SocketException("Connection reset") else "ok" })
        assertEquals(2, n)
        n = 0; assertThrows(IOException::class.java) { runBlocking { Protokoll.anmeldung("E-Mail", null) { n++; throw SSLHandshakeException("connection closed") } } }
        assertEquals(2, n)                                            // genau ein zweiter Versuch
        n = 0; assertThrows(ApiFehler::class.java) { runBlocking { Protokoll.anmeldung("E-Mail", null) { n++; throw ApiFehler(401, null, "x") } } }
        assertEquals(1, n)                                            // falsches Passwort nie wiederholen
        n = 0; assertThrows(IOException::class.java) { runBlocking { Protokoll.anmeldung("neues Konto", null, nurVorher = true) { n++; throw EOFException() } } }
        assertEquals(1, n)                                            // Konto evtl. schon angelegt
    }

    @Test fun texteVollstaendig() {
        for ((k, m) in NEU3) {
            assertEquals(k, I18n.LANGS.toSet(), m.keys)
            for ((l, x) in m) { assertTrue("$k $l", x.isNotBlank()); assertEquals("$k $l", m["en"]!!.contains("{t}"), x.contains("{t}")) }
        }
    }
}
