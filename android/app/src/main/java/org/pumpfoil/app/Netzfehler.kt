package org.pumpfoil.app

import java.io.EOFException
import java.io.IOException
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/**
 * Woran eine Anfrage scheiterte (23.12.2026: ein Pruefer meldete nur „connection closed" — der rohe Ausnahmetext stand auf
 * der Anmeldeseite, und niemand wusste, ob DNS, Verbindungsaufbau, Verschluesselung oder die Antwort gemeint war).
 */
internal data class Netzfehler(val phase: Phase, val zeit: Boolean, val kette: String) {
    enum class Phase(val kurz: String) { DNS("DNS"), VERBINDUNG("connect"), TLS("TLS"), ANTWORT("response") }

    /** Kam die Anfrage sicher nicht beim Server an? Dann darf auch das Anlegen eines Kontos wiederholt werden. */
    val vorDerAnfrage: Boolean get() = phase != Phase.ANTWORT

    /** Abgebrochen (nicht: kein DNS, nicht: dauerte zu lange) — ein zweiter Versuch lohnt sofort. */
    val abgebrochen: Boolean get() = !zeit && phase != Phase.DNS

    companion object {
        private val HANDSCHLAG = listOf("handshake", "connecttls", "upgradetotls")

        /** null = kein Netzfehler (z. B. eine HTTP-Antwort oder ein Fehler in der App). */
        fun von(e: Throwable): Netzfehler? {
            val alle = generateSequence(e) { it.cause.takeIf { c -> c !== it } }.take(6).toList()
            if (alle.none { it is IOException }) return null
            val methoden = alle.flatMap { it.stackTrace.asList() }.map { it.methodName.lowercase(Locale.ROOT) }
            fun text(t: Throwable) = t.message.orEmpty().lowercase(Locale.ROOT)
            val zeit = alle.any { it is SocketTimeoutException || (it is ConnectException && "timed out" in text(it)) }
            val phase = when {
                alle.any { it is UnknownHostException } -> Phase.DNS
                alle.any { it.javaClass.simpleName.startsWith("SSLHandshake") } ||
                    methoden.any { m -> HANDSCHLAG.any { it in m } } -> Phase.TLS
                alle.any { it is ConnectException || it is NoRouteToHostException } -> Phase.VERBINDUNG
                alle.any { it is SocketTimeoutException && (text(it).startsWith("failed to connect") || text(it).startsWith("connect timed")) } -> Phase.VERBINDUNG
                else -> Phase.ANTWORT
            }
            return Netzfehler(phase, zeit, kette(e))
        }

        /** „SSLHandshakeException: connection closed < EOFException" — Klasse + Text, Ursachen dahinter, ohne Adressen. */
        fun kette(e: Throwable): String = generateSequence(e) { it.cause.takeIf { c -> c !== it } }.take(4).joinToString(" < ") {
            val name = it.javaClass.name.substringAfterLast('.').substringAfterLast('$')
            val text = Ringprotokoll.sauber(it.message.orEmpty()).take(90)
            if (text.isEmpty()) name else "$name: $text"
        }
    }
}

/** Fehler der Anmeldeseite: ein Satz, den man versteht, und eine technische Zeile, die auf einem Screenshot alles sagt. */
internal object AnmeldeText {
    fun von(e: Throwable, jetzt: Long = System.currentTimeMillis(), version: String = BuildConfig.VERSION_NAME,
            t: (String) -> String = { I18n.t(it) }): String? {
        if (e is ApiFehler) return when {
            e.status == 422 -> t("login.errEmail")
            e.status == 429 -> t("login.errTooMany")
            // Alles andere mit eigenem Text (401 falsche Zugangsdaten, 503 lesende Kopie) bleibt, wie es ist.
            e.message?.startsWith("Serverfehler") == true -> satz(t("login.errServer"), "HTTP ${e.status}", jetzt, version)
            else -> e.message
        }
        val n = Netzfehler.von(e) ?: return e.message
        val text = when {
            n.phase == Netzfehler.Phase.DNS -> t("login.errNoNet")
            n.zeit -> t("login.errSlow")
            n.phase == Netzfehler.Phase.VERBINDUNG -> t("login.errNoNet")
            else -> t("login.errAborted")
        }
        return satz(text, "${n.phase.kurz}${if (n.zeit) " timeout" else ""} · ${n.kette.take(140)}", jetzt, version)
    }

    private fun satz(text: String, technik: String, jetzt: Long, version: String): String {
        val f = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ROOT).apply { timeZone = TimeZone.getTimeZone("UTC") }
        return "$text\n[$technik · App $version · ${f.format(Date(jetzt))} UTC]"
    }
}
