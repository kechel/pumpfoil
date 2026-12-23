package org.pumpfoil.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Dateinamen von der Huawei-Uhr: nur das erwartete Muster, nie ein Weg aus dem eigenen Ordner. */
class HuaweiBrueckeTest {
    @Test fun gueltigeNamen() {
        assertEquals("hw-abc-1" to "meta.json", HuaweiBruecke.zielName("m_hw-abc-1.json"))
        assertEquals("hw-abc-1" to "complete.json", HuaweiBruecke.zielName("e_hw-abc-1.json"))
        assertEquals("hw-abc-1" to "chunk-000042.json", HuaweiBruecke.zielName("c_hw-abc-1_000042.json"))
        // Wear Engine liefert teils den vollen Pfad der Uhr mit
        assertEquals("hw-x" to "meta.json", HuaweiBruecke.zielName("internal://app/m_hw-x.json"))
    }

    @Test fun boeseNamenAbgelehnt() {
        assertNull(HuaweiBruecke.zielName("m_../../evil.json"))
        assertNull(HuaweiBruecke.zielName("c_hw-x_..json"))
        assertNull(HuaweiBruecke.zielName("m_hw x.json"))
        assertNull(HuaweiBruecke.zielName("plan.json"))
        assertNull(HuaweiBruecke.zielName("e_hw-x.json.exe"))
        assertNull(HuaweiBruecke.zielName("c_hw-x_1234567.json"))
    }

    /** Nachrichten-Teile von der Uhr (`PF1|datei|nr|anzahl|rest|inhalt`): `|` im Inhalt bleibt erhalten. */
    @Test fun teileLesen() {
        val t = HuaweiBruecke.teilLesen("PF1|c_hw-x_000003.json|2|5|17|{\"a\":\"b|c\"")!!
        assertEquals("c_hw-x_000003.json", t.datei); assertEquals(2, t.nr); assertEquals(5, t.anzahl)
        assertEquals(17, t.rest)
        assertEquals("{\"a\":\"b|c\"", t.inhalt)
        assertNull(HuaweiBruecke.teilLesen("PF1|../x.json|0|1|1|{}"))
        assertNull(HuaweiBruecke.teilLesen("PF1|m_hw-x.json|1|1|1|{}"))      // Nummer ausserhalb
        assertNull(HuaweiBruecke.teilLesen("PF1|m_hw-x.json|0|0|1|{}"))
        assertNull(HuaweiBruecke.teilLesen("PF1|m_hw-x.json|0|1|0|{}"))      // rest mindestens 1
        assertNull(HuaweiBruecke.teilLesen("PF1|m_hw-x.json|0|1|{}"))        // altes Format ohne rest
        assertNull(HuaweiBruecke.teilLesen("XX1|m_hw-x.json|0|1|1|{}"))
        assertNull(HuaweiBruecke.teilLesen("PF1|m_hw-x.json|0|1|1|" + "x".repeat(1001)))
    }

    /** Protokoll der Uhr: angenommen, aber keine Aufnahme-Datei; sein Text nennt nie die Session-Kennung. */
    @Test fun protokollDerUhr() {
        val t = HuaweiBruecke.teilLesen("PF1|l_1766480000.json|0|2|3|{\"log\":")!!
        assertEquals(true, HuaweiBruecke.istUhrLog(t.datei)); assertNull(HuaweiBruecke.zielName(t.datei))
        assertNull(HuaweiBruecke.teilLesen("PF1|l_12.json|0|1|1|{}"))
        assertNull(HuaweiBruecke.teilLesen("PF1|l_1766480000x.json|0|1|1|{}"))
        assertEquals("Protokoll" to "Protokoll der Uhr Teil 1/2, noch 3 Dateien auf der Uhr", HuaweiBruecke.teilText(t))
        assertEquals("Aufnahme" to "Block Teil 1/1, noch 9 Dateien auf der Uhr",
            HuaweiBruecke.teilText(HuaweiBruecke.teilLesen("PF1|c_hw-geheim_3.json|0|1|9|{}")!!))
    }

    /** Kandidaten vom Server: nur die beiden bekannten Formen, sonst faende Unsinn seinen Weg in jede Uebertragung. */
    @Test fun fingerabdrueckeVomServer() {
        val a = "org.pumpfoil.gt_" + "A1b/".repeat(22) + "="; val b = "AB".repeat(32)
        assertEquals(listOf(a, b), HuaweiBruecke.fpGueltig(listOf(" $a ", b, b, "org.fremd_" + "A".repeat(60), "kurz", "$a|x", "")))
    }

    /** Balken Uhr -> Handy: zaehlt Dateien je Ladung, Teile fuellen anteilig, neue Ladung faengt bei 0 an. */
    @Test fun empfangFortschritt() {
        val e = HuaweiBruecke.Empfang()
        assertEquals(0, e.gesamt); assertEquals(0f, e.anteil())
        e.teil(0, 2, 3, dateiFertig = false, jetzt = 1)          // Datei 1 von 3, Teil 1 von 2
        assertEquals(0, e.fertig); assertEquals(3, e.gesamt); assertEquals(0.5f / 3, e.anteil(), 1e-6f)
        e.teil(1, 2, 3, dateiFertig = true, jetzt = 2)           // Datei 1 komplett
        assertEquals(1, e.fertig); assertEquals(3, e.gesamt)
        e.teil(1, 2, 3, dateiFertig = false, jetzt = 3)          // doppelt geschickter Teil: kein Rueckschritt im Zaehler
        assertEquals(1, e.fertig)
        e.teil(0, 1, 2, dateiFertig = true, jetzt = 4)
        e.teil(0, 1, 1, dateiFertig = true, jetzt = 5)           // letzte Datei
        assertEquals(3, e.fertig); assertEquals(3, e.gesamt); assertEquals(1f, e.anteil())
        e.teil(0, 1, 4, dateiFertig = false, jetzt = 6)          // naechste Ladung
        assertEquals(0, e.fertig); assertEquals(4, e.gesamt); assertEquals(6L, e.letzteMs)
    }

    @Test fun mehrereFingerabdruecke() {
        assertEquals(listOf("A"), HuaweiBruecke.fingerabdruecke("A"))
        assertEquals(listOf("A", "B"), HuaweiBruecke.fingerabdruecke(" A , B,A,"))
    }

    @Test
    fun fingerabdruckReihenfolgeMerktGutUndAbgelehnt() {
        val alle = listOf("A", "B", "C", "D")
        // nichts bekannt: wie eingetragen
        assertEquals(alle, HuaweiBruecke.reihenfolge(alle, null, emptyList()))
        // A abgelehnt: naechste Verbindung beginnt mit B, A ganz hinten
        assertEquals(listOf("B", "C", "D", "A"), HuaweiBruecke.reihenfolge(alle, null, listOf("A")))
        // A, dann B abgelehnt: C zuerst, der zuletzt abgelehnte (B) ganz hinten
        assertEquals(listOf("C", "D", "A", "B"), HuaweiBruecke.reihenfolge(alle, null, listOf("A", "B")))
        // C hat funktioniert: immer zuerst
        assertEquals(listOf("C", "D", "A", "B"), HuaweiBruecke.reihenfolge(alle, "C", listOf("A", "B")))
        assertEquals(listOf("C", "A", "B", "D"), HuaweiBruecke.reihenfolge(alle, "C", emptyList()))
        // gemerkter Wert, der nicht mehr eingetragen ist (neuer Build), zaehlt nicht
        assertEquals(alle, HuaweiBruecke.reihenfolge(alle, "X", listOf("Y")))
    }

    /** Antwort an die Uhr: nur die Seiten-Schluessel, Teile im Uhren-Format, Nicht-ASCII maskiert. */
    @Test fun konfigFuerDieUhr() {
        val roh = """{"views":[[1,2,0]],"pages":[[1,4,[[3,500,500,2,0,0,"Läufe"]]]],"latestVersion":"9","foils":[1,2]}"""
        val k = HuaweiBruecke.konfigFuerUhr(roh)
        // foils gehen seit 08.10.2026 mit (Foil-Auswahl + Alarm auf der Uhr), latestVersion weiter nicht
        assertEquals(false, k.contains("latestVersion")); assertEquals(true, k.contains("foils"))
        // Ablauf-Einstellungen kommen mit (Zepp-Ablauf auf Huawei, 08.10.2026)
        val kj = org.json.JSONObject(HuaweiBruecke.konfigFuerUhr(
            """{"views":[[1,2,0]],"stopMode":"press","autoStart":true,"waterLock":"on","recordMode":"full"}"""))
        assertEquals("press", kj.getString("stopMode")); assertEquals(true, kj.getBoolean("autoStart"))
        assertEquals("on", kj.getString("waterLock")); assertEquals(false, kj.has("recordMode"))
        val ka = org.json.JSONObject(HuaweiBruecke.konfigFuerUhr(
            """{"foils":[{"id":7,"label":"A","min":12,"max":20}],"alarmEnabled":true,"hrHigh":150,"runDistM":100,"language":"de"}"""))
        assertEquals(7, ka.getJSONArray("foils").getJSONObject(0).getInt("id")); assertEquals(true, ka.getBoolean("alarmEnabled"))
        assertEquals(150, ka.getInt("hrHigh")); assertEquals(100, ka.getInt("runDistM")); assertEquals(false, ka.has("language"))
        val teile = HuaweiBruecke.konfigTeile(k, 20)
        assertEquals(true, teile.all { it.startsWith("PF1|k_konfig.json|") && it.all { c -> c.code < 128 } })
        val n = teile.size
        val ganz = teile.mapIndexed { i, t ->
            val f = t.split('|', limit = 6); assertEquals("$i", f[2]); assertEquals("$n", f[3]); f[5]
        }.joinToString("")
        assertEquals("Läufe", org.json.JSONObject(ganz).getJSONArray("pages").getJSONArray(0).getJSONArray(2).getJSONArray(0).getString(6))
        assertEquals(true, HuaweiBruecke.teilLesen("PF1|h_hallo.json|0|1|1|{}") != null)
    }

    /** Bis 1.1.56 stand hier der Schluessel von Huaweis Stammzertifikat (P-384, 97 Byte): die Uhr passte nie. */
    @Test fun fingerabdrueckeSindUnserP256Schluessel() {
        val alle = HuaweiBruecke.fingerabdruecke()
        assertEquals(2, alle.size)
        for (fp in alle) {
            assertEquals(true, fp.startsWith("org.pumpfoil.gt_") && fp.length <= 127)   // Grenze der Lite-Uhren
            val roh = java.util.Base64.getDecoder().decode(fp.removePrefix("org.pumpfoil.gt_"))
            assertEquals(65, roh.size); assertEquals(4, roh[0].toInt())   // unkomprimierter Punkt auf P-256
        }
        assertEquals(alle, HuaweiBruecke.fpGueltig(alle))
    }
}
