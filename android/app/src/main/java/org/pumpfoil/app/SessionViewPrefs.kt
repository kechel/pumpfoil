package org.pumpfoil.app

import android.content.Context

// Gemerkte Einstellungen der Session-Karte (wie in der PWA, `web/src/lib/sessionViewPrefs.ts`):
// Farbmodus, Glaettung, Pump-Marker und Startversuche gelten ueber Sessions hinweg — wer die
// Karte nach Puls einfaerbt, will das beim naechsten Oeffnen wieder so.
//
// Bewusst LOKAL (SharedPreferences) und nicht im Profil: es ist eine Ansichts-Wahl dieses
// Geraets, wie Sprache, Theme und Kartenebene. Nicht gemerkt wird die Skala — die haengt an der
// einzelnen Session.
internal object SessionViewPrefs {
    private const val DATEI = "pumpfoil"
    private const val K_MODUS = "sd_color_mode"
    private const val K_GLAETTUNG = "sd_smooth_win"
    private const val K_PUMPS = "sd_show_pumps"
    private const val K_VERSUCHE = "sd_show_attempts"
    private const val K_GLEIT = "sd_show_glides"
    // Ebenen ein/aus wie die Pumps (Web faf3261c, 28.11.2026): Wellen-Band, Kurven auf der Welle, Wenden/Halsen — Standard AN.
    private const val K_WELLEN = "sd_show_wellen"
    private const val K_KURVEN = "sd_show_kurven"
    private const val K_MANOEVER = "sd_show_manoever"
    private const val K_PADDEL = "sd_paddel"   // SUP: Paddle-up-Versuche auf der Karte (09.12.2026)

    private fun p(ctx: Context) = ctx.getSharedPreferences(DATEI, Context.MODE_PRIVATE)

    /** Faerbung. Alter Schalter „Gleitphasen an" (bis 12.11.2026) -> Faerbung GLIDES (wie Web sessionViewPrefs). */
    internal fun modus(ctx: Context): ColorMode =
        if (p(ctx).getBoolean(K_GLEIT, false)) ColorMode.GLIDES
        else runCatching { ColorMode.valueOf(p(ctx).getString(K_MODUS, null) ?: "SPEED") }
            .getOrDefault(ColorMode.SPEED)

    /** Glaettungsfenster in Sekunden (1|3|5). */
    fun glaettung(ctx: Context): Int = p(ctx).getInt(K_GLAETTUNG, 3).let { if (it in listOf(1, 3, 5)) it else 3 }

    /** Pump-Marker standardmaessig AUS — wie PWA (`SESSION_VIEW_DEFAULT`) und iOS. Hier stand
     *  bis 03.09. `true`, das war ein Ausrutscher gegen die anderen beiden Plattformen. */
    fun zeigePumps(ctx: Context): Boolean = p(ctx).getBoolean(K_PUMPS, false)

    /** Startversuche: standardmaessig AN (wie im Web, Jans Vorgabe). */
    fun zeigeVersuche(ctx: Context): Boolean = p(ctx).getBoolean(K_VERSUCHE, true)

    fun zeigeWellen(ctx: Context): Boolean = p(ctx).getBoolean(K_WELLEN, true)
    fun zeigeKurven(ctx: Context): Boolean = p(ctx).getBoolean(K_KURVEN, true)
    fun zeigeManoever(ctx: Context): Boolean = p(ctx).getBoolean(K_MANOEVER, true)
    fun zeigePaddel(ctx: Context): Boolean = p(ctx).getBoolean(K_PADDEL, true)
    internal fun merkePaddel(ctx: Context, an: Boolean) { p(ctx).edit().putBoolean(K_PADDEL, an).apply() }

    internal fun merkeEbenen(ctx: Context, wellen: Boolean, kurven: Boolean, manoever: Boolean) {
        p(ctx).edit().putBoolean(K_WELLEN, wellen).putBoolean(K_KURVEN, kurven).putBoolean(K_MANOEVER, manoever).apply()
    }

    internal fun merke(ctx: Context, modus: ColorMode, glaettung: Int, pumps: Boolean, versuche: Boolean) {
        p(ctx).edit()
            .putBoolean(K_GLEIT, false)   // veraltet, s. modus()
            .putString(K_MODUS, modus.name)
            .putInt(K_GLAETTUNG, glaettung)
            .putBoolean(K_PUMPS, pumps)
            .putBoolean(K_VERSUCHE, versuche)
            .apply()
    }
}
