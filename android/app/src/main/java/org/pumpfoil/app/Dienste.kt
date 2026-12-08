package org.pumpfoil.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import com.google.android.gms.common.ConnectionResult
import com.google.android.gms.common.GoogleApiAvailability

/**
 * Ein Code fuer Google Play UND Huawei AppGallery (Jan, 07.12.2026: „wie machen wir das so, dass wir auch weiterhin
 * schnell android erweitern koennen" -> keine Build-Varianten, sondern Laufzeit-Weichen). Neuere Huawei-Handys haben
 * keine Google-Dienste; dort fallen genau diese Stellen weg bzw. zeigen auf die AppGallery:
 *   - „Mit Google anmelden" (LoginScreen)       -> nur mit Google-Diensten
 *   - Bewerten (RatingDialog)                    -> Play-Overlay nur aus Play, sonst Store-Seite der Quelle
 *   - Update-Hinweis (HomeScreen)                -> Store der Quelle
 *   - Wear-OS-Kopplung (WatchSync, PhonePairing) -> nur mit Google-Diensten (sonst meldet sich GMS evtl. selbst)
 * REGEL fuer neue Abhaengigkeiten von Google (Play-Dienste, Firebase …): vorher pruefen, dass sie ohne Google-Dienste
 * still ausfallen, und hier eine Weiche dazuschreiben (docs/ANDROID-STORES.md).
 */
object Dienste {
    @Volatile private var googleMerk: Boolean? = null

    /** Google-Dienste vorhanden und nutzbar? Einmal je App-Lauf geprueft. */
    fun google(ctx: Context): Boolean = googleMerk ?: runCatching {
        GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(ctx.applicationContext) == ConnectionResult.SUCCESS
    }.getOrDefault(false).also { googleMerk = it }

    /** Woher installiert: "play" | "appgallery" | "andere" (APK direkt, adb, anderer Store). */
    fun quelle(ctx: Context): String = when (installer(ctx)) {
        "com.android.vending" -> "play"
        "com.huawei.appmarket" -> "appgallery"
        else -> "andere"
    }

    private fun installer(ctx: Context): String? = runCatching {
        val pm = ctx.packageManager
        if (Build.VERSION.SDK_INT >= 30) pm.getInstallSourceInfo(ctx.packageName).installingPackageName
        else @Suppress("DEPRECATION") pm.getInstallerPackageName(ctx.packageName)
    }.getOrNull()

    /** Store, in dem die App aktualisiert/bewertet wird: aus Play -> Play, aus der AppGallery oder ohne Google -> AppGallery. */
    fun appGallery(ctx: Context): Boolean = when (quelle(ctx)) {
        "play" -> false
        "appgallery" -> true
        else -> !google(ctx)
    }

    /** Detailseite der App im passenden Store oeffnen (zuerst die Store-App, dann die Webseite). */
    fun storeOeffnen(ctx: Context, webErsatz: String? = null) {
        val pkg = ctx.packageName
        val (app, web) = if (appGallery(ctx))
            "appmarket://details?id=$pkg" to "https://appgallery.huawei.com/app/detail?id=$pkg"
        else
            "market://details?id=$pkg" to (webErsatz?.takeIf { it.isNotBlank() } ?: "https://play.google.com/store/apps/details?id=$pkg")
        fun geh(u: String) = ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        try { geh(app) } catch (_: Exception) { try { geh(web) } catch (_: Exception) {} }
    }
}
