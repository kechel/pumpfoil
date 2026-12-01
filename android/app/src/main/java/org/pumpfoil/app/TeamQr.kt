package org.pumpfoil.app

import android.content.Intent
import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import com.google.zxing.BarcodeFormat
import com.google.zxing.EncodeHintType
import com.google.zxing.qrcode.QRCodeWriter
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel
import java.io.File

/*
 * QR-Code zu einer Team-Adresse bzw. einem Einladungslink (App-Port 01.12.2026, Web components/TeamQr.tsx): im Handy
 * erzeugt (ZXing core), kein Dritt-Dienst sieht den Link. Immer schwarz auf weiss, auch im dunklen Modus — nur so lesen
 * ihn alle Kameras sicher. Teilen als PNG ueber das Teilen-Menue des Systems (dort steht auch „Speichern").
 */

private const val ZELLE = 8
private const val RAND = 4   // Ruhezone in Modulen (Norm: 4)

/** QR-Bild als Bitmap (null bei leerem/ungueltigem Inhalt). */
internal fun qrBitmap(inhalt: String): Bitmap? = try {
    val m = QRCodeWriter().encode(inhalt, BarcodeFormat.QR_CODE, 0, 0,
        mapOf(EncodeHintType.ERROR_CORRECTION to ErrorCorrectionLevel.M, EncodeHintType.MARGIN to 0))
    val n = m.width
    val px = (n + 2 * RAND) * ZELLE
    val pixel = IntArray(px * px) { 0xFFFFFFFF.toInt() }
    for (y in 0 until n) for (x in 0 until n) {
        if (!m.get(x, y)) continue
        for (dy in 0 until ZELLE) {
            val zeile = ((y + RAND) * ZELLE + dy) * px
            for (dx in 0 until ZELLE) pixel[zeile + (x + RAND) * ZELLE + dx] = 0xFF000000.toInt()
        }
    }
    Bitmap.createBitmap(pixel, px, px, Bitmap.Config.ARGB_8888)
} catch (_: Exception) { null }

/** QR-Code mit Knopf „QR-Code teilen". `dateiname` ohne Endung (wie im Web: Team-Adresse bzw. „<team>-join"). */
@Composable
internal fun TeamQr(url: String, dateiname: String, modifier: Modifier = Modifier) {
    val ctx = LocalContext.current
    val bmp = remember(url) { qrBitmap(url) } ?: return
    Column(modifier) {
        Image(bmp.asImageBitmap(), contentDescription = I18n.t("team.qr"), filterQuality = FilterQuality.None,
            modifier = Modifier.size(160.dp).clip(RoundedCornerShape(8.dp)))
        Spacer(Modifier.height(6.dp))
        OutlinedButton(onClick = {
            runCatching {
                val dir = File(ctx.cacheDir, "shared").apply { mkdirs() }
                val f = File(dir, "${dateiname.filter { it.isLetterOrDigit() || it == '-' || it == '_' }.ifEmpty { "team" }}.png")
                f.outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.fileprovider", f)
                // Nur die Datei, ohne Text: sonst routen Messenger das Bild teils falsch (wie Web TeamQr).
                val send = Intent(Intent.ACTION_SEND).apply {
                    type = "image/png"
                    putExtra(Intent.EXTRA_STREAM, uri)
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
                ctx.startActivity(Intent.createChooser(send, I18n.t("team.qrTeilen")))
            }
        }) { Text(I18n.t("team.qrTeilen")) }
    }
}
