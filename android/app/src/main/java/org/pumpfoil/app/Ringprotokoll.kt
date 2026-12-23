package org.pumpfoil.app

import java.io.File

/** Eine Zeile: laufende Nummer, Zeit (ms), Konto beim Schreiben ("" = nicht angemeldet), Quelle (handy|uhr), Text. */
internal data class ProtokollZeile(val n: Long, val t: Long, val konto: String, val q: String, val text: String)

/**
 * Lokales Ringprotokoll in einer Datei (23.12.2026, HUAWEI-Fehlersuche): begrenzt, ueberlebt den Neustart. Ohne Android,
 * damit testbar; [Protokoll] ruft es von genau einem Hintergrund-Faden auf.
 */
internal class Ringprotokoll(private val datei: File, private val max: Int = 2000) {
    private val zeilen = ArrayDeque<ProtokollZeile>()
    private var naechste = 1L

    init {
        runCatching { if (datei.exists()) datei.readLines().mapNotNull(::lesen).forEach { zeilen.addLast(it) } }
        zeilen.lastOrNull()?.let { naechste = it.n + 1 }
    }

    @Synchronized fun dazu(t: Long, konto: String, q: String, text: String): ProtokollZeile {
        val z = ProtokollZeile(naechste++, t, konto, q, sauber(text))
        zeilen.addLast(z)
        // Nicht bei jeder Zeile neu schreiben: erst ein Fuenftel ueber der Grenze wird gekuerzt.
        if (zeilen.size > max + max / 5) {
            while (zeilen.size > max) zeilen.removeFirst()
            runCatching {
                val neu = File(datei.path + ".neu")
                neu.writeText(zeilen.joinToString("") { schreiben(it) })
                if (!neu.renameTo(datei)) { datei.delete(); neu.renameTo(datei) }
            }
        } else runCatching { datei.parentFile?.mkdirs(); datei.appendText(schreiben(z)) }
        return z
    }

    /** Was von diesem Konto (und davor, ohne Anmeldung) noch nicht beim Server ist. */
    @Synchronized fun offen(konto: String, bis: Long, anzahl: Int): List<ProtokollZeile> =
        zeilen.filter { it.n > bis && (it.konto == konto || it.konto.isEmpty()) }.take(anzahl)

    /** Steht diese Zeile der Uhr schon da? Protokolldateien der Uhr koennen doppelt ankommen und sich ueberlappen. */
    @Synchronized fun kennt(t: Long, q: String, text: String): Boolean {
        val s = sauber(text)
        return zeilen.any { it.t == t && it.q == q && it.text == s }
    }

    private fun schreiben(z: ProtokollZeile) = "${z.n}\t${z.t}\t${z.konto}\t${z.q}\t${z.text}\n"
    private fun lesen(s: String): ProtokollZeile? {
        val f = s.split('\t', limit = 5)
        if (f.size < 5) return null   // halb geschriebene letzte Zeile (App mitten im Schreiben beendet)
        return ProtokollZeile(f[0].toLongOrNull() ?: return null, f[1].toLongOrNull() ?: return null, f[2], f[3], f[4])
    }

    companion object {
        private val STEUER = Regex("[\\u0000-\\u001f\\u007f]+")
        private val MAIL = Regex("[^\\s@<>\"']+@[^\\s@<>\"']+\\.[A-Za-z]{2,}")   // „Address@1f2e" (Java-Objekt) ist keine
        private val GEHEIM = Regex("(?=[A-Za-z0-9_+/=-]*\\d)[A-Za-z0-9_+/=-]{24,}")

        /** Nie eine E-Mail, ein Token oder ein Fingerabdruck — auch nicht aus einem fremden Fehlertext. Server: app/protokoll.py. */
        fun sauber(text: String): String =
            GEHEIM.replace(MAIL.replace(STEUER.replace(text, " "), "[mail]"), "[…]").trim().take(400)
    }
}

/**
 * Eingegangene Nachrichten der Uhr fuers Protokoll zusammenfassen: die erste einer Reihe sofort, dann nur noch zaehlen.
 * Eine Aufnahme sind Hunderte Teile; einzeln waere das Protokoll nach einer Fahrt voll.
 */
internal class Nachrichtenreihe {
    private var art = ""
    private var teile = 0
    private var dateien = 0
    private var bytes = 0L
    private var seit = 0L
    private var zuletzt = 0L

    /** [sorte] = Hallo | Protokoll | Aufnahme | Datei | unlesbar. Liefert die Zeilen, die jetzt ins Protokoll gehoeren. */
    @Synchronized fun dazu(sorte: String, was: String, laenge: Int, dateiFertig: Boolean, jetzt: Long): List<String> {
        val aus = ArrayList<String>()
        if (sorte != art || jetzt - zuletzt > PAUSE_MS) {
            schluss()?.let { aus.add(it) }
            art = sorte; seit = jetzt
            aus.add("Empfang: $sorte, $was, $laenge Zeichen")
        }
        teile++; bytes += laenge; if (dateiFertig) dateien++
        zuletzt = jetzt
        if (teile >= 300) { schluss()?.let { aus.add(it) }; art = sorte; seit = jetzt }
        return aus
    }

    /** Reihe beenden; null, wenn es nur die eine schon genannte Nachricht war. */
    @Synchronized fun schluss(): String? {
        val z = if (teile > 1) "Empfang: $art, zusammen $teile Teile, $dateien Dateien vollstaendig, " +
            "${(bytes + 512) / 1024} kB in ${(zuletzt - seit) / 1000} s" else null
        art = ""; teile = 0; dateien = 0; bytes = 0
        return z
    }

    @Synchronized fun ruht(jetzt: Long): Boolean = teile > 0 && jetzt - zuletzt >= PAUSE_MS

    companion object { const val PAUSE_MS = 15_000L }
}
