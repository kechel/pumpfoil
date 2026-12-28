package org.pumpfoil.app

import android.content.Intent
import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.TextButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.FileProvider
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.io.File

// Konfig-Dialog vor dem Teilen einer Session-Card. Spiegelt web/components/ShareDialog.tsx:
// Track-Farbmodus, Titel, Stats-Auswahl, Hell/Dunkel-Blau. Card kommt server-generiert (PNG);
// Farbe/Stats/Track/Shade werden als Profil-Default (settings.share) gespeichert.
// (Foto-Hintergrund mit Pinch/Pan folgt separat — hier zunaechst bg=navy.)

private const val N = 1080f   // Card-/Composite-Kantenlänge in px (wie die PWA)

// Reihenfolge wie in der PWA (`web/components/ShareDialog.tsx`, STAT_ORDER) — „avgspeed"
// fehlte hier ganz, die Kachel war auf Android also nicht waehlbar (Jan, 18.09.2026).
private val STAT_ORDER = listOf("foiling", "runs", "pumps", "avgspeed", "speed", "time", "longest", "distance", "pumprate")

// Foto-Rechteck in 1080-Einheiten (wie web/xf): Position + Größe des Hintergrundfotos.
private data class Xf(val x: Float, val y: Float, val w: Float, val h: Float)

// Foto laden, aber GEDECKELT (Play-Hinweis „Bitmap-Bildoptimierung", 02.09.): vorher wurde das
// Original per BitmapFactory.decodeStream voll dekodiert — ein 12-MP-Handyfoto sind 48 MB im
// Speicher (ARGB_8888), fuer eine Card, die am Ende 1080x1080 gross ist. Das ist derselbe Fehler
// wie beim Daten-Export: alles in den RAM, statt auf die gebrauchte Groesse zu gehen.
//
// Jetzt laedt Coil (ist ohnehin Abhaengigkeit fuer die Fotos) und skaliert beim Dekodieren auf
// MAX_FOTO herunter. Nebeneffekte, die wir wollen: EXIF-Drehung wird angewandt (der Picker-Pfad
// hat sie vorher IGNORIERT — Hochkant-Fotos lagen quer in der Card), Netz-Fotos landen im
// Coil-Cache, und das Dekodieren laeuft nicht mehr im Picker-Callback auf dem Hauptthread.
//
// `allowHardware(false)` ist Pflicht: `composeCard` zeichnet das Bitmap per Canvas, und aus
// HARDWARE-Bitmaps kann man nicht in ein Software-Canvas zeichnen.
private const val MAX_FOTO = 1920   // lange Kante; ~1,8x der 1080er Card = Reserve fuer Zoom

private suspend fun ladeFoto(ctx: android.content.Context, quelle: Any?, maxKante: Int = MAX_FOTO): android.graphics.Bitmap? {
    quelle ?: return null
    return try {
        val req = coil.request.ImageRequest.Builder(ctx)
            .data(quelle)
            .size(maxKante)
            .allowHardware(false)
            .build()
        (coil.Coil.imageLoader(ctx).execute(req).drawable as? android.graphics.drawable.BitmapDrawable)?.bitmap
    } catch (_: Exception) { null }
}

// Foto (cover-fit + Gesten) + Scrim (dim) + server-Card zusammensetzen — wie das Canvas der PWA.
private fun composeCard(card: android.graphics.Bitmap?, photo: android.graphics.Bitmap?, xf: Xf, dim: Float): android.graphics.Bitmap? {
    card ?: return null
    val out = android.graphics.Bitmap.createBitmap(N.toInt(), N.toInt(), android.graphics.Bitmap.Config.ARGB_8888)
    val c = android.graphics.Canvas(out)
    val paint = android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG)
    if (photo != null) {
        c.drawBitmap(photo, null, android.graphics.RectF(xf.x, xf.y, xf.x + xf.w, xf.y + xf.h), paint)
        c.drawColor(android.graphics.Color.argb((dim * 255).toInt().coerceIn(0, 255), 2, 6, 23))
    }
    c.drawBitmap(card, null, android.graphics.RectF(0f, 0f, N, N), paint)
    return out
}

private fun availableStats(s: SessionDetail): List<String> {
    val a = s.analysis ?: return emptyList()
    // Bedingungen wie in der PWA (web/components/ShareDialog.tsx). „runs" und „longest" standen
    // hier fest auf false, weil das Analysis-Objekt die beiden Zahlen nicht enthielt — seit
    // 18.09.2026 schickt der Server sie mit (AnalysisOut), also sind sie jetzt waehlbar.
    val ok = mapOf(
        "foiling" to ((a.foilingDistanceM ?: 0.0) > 0),
        "runs" to ((a.numRuns ?: 0) > 0),
        "pumps" to ((a.pumpCount ?: 0) > 0),
        // Schnitt = Foiling-Strecke / Foil-Zeit; ohne eines von beiden gibt es ihn nicht
        // (dieselbe Bedingung wie in der PWA).
        "avgspeed" to ((a.foilingTimeS ?: 0.0) > 0 && (a.foilingDistanceM ?: 0.0) > 0),
        "speed" to ((a.maxSpeedMps ?: 0.0) > 0),
        "time" to ((a.foilingTimeS ?: 0.0) > 0),
        "longest" to ((a.bestDistanceM ?: 0.0) > 0),
        "distance" to ((a.totalDistanceM ?: 0.0) > 0),
        "pumprate" to ((a.foilingTimeS ?: 0.0) > 0 && (a.pumpCount ?: 0) > 0),
    )
    return STAT_ORDER.filter { ok[it] == true }
}

@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun ShareDialog(session: SessionDetail, initialHighlight: Int = -1, onDismiss: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val avail = remember(session.id) { availableStats(session) }
    val hasHr = remember(session.id) { session.analysis?.metrics?.let { it.avgHr != null || it.maxHr != null } ?: false }

    var color by remember { mutableStateOf("cyan") }
    var sel by remember { mutableStateOf(avail.toSet()) }
    var track by remember { mutableStateOf(true) }
    var shade by remember { mutableStateOf("light") }
    var title by remember { mutableStateOf("") }
    var dim by remember { mutableStateOf(0.55f) }
    var loaded by remember { mutableStateOf(false) }
    val segments = session.analysis?.segments.orEmpty().filterNot { it.istAufstieg }   // Bild kommt vom Server: nur Abfahrten
    var highlight by remember { mutableStateOf(initialHighlight.takeIf { it < segments.size } ?: -1) }   // -1 = alle Läufe, sonst 0-basiert (#37: Vorauswahl aus Detailansicht)
    var hlOpen by remember { mutableStateOf(false) }

    // Foto-Hintergrund (optional, wie die PWA): darunter komponiert, Card kommt dann transparent.
    var photo by remember { mutableStateOf<android.graphics.Bitmap?>(null) }
    // Hintergrund statt Foto: "" = einfarbig (navy) | "karte" | "satellit". Die PWA hat das seit
    // dem 16.09.2026, den Apps fehlte es (Jan, 18.09.: „es fehlt die moeglichkeit die karte statt
    // eines fotos zu verwenden"). Ein Foto gewinnt, solange eines gewaehlt ist.
    var karte by remember { mutableStateOf("") }
    // Fuer welche Ebene der Server den Schleier schon gemessen hat — ohne das messe er bei jedem
    // Reglerzug neu und der Regler zappelte.
    var autoFuer by remember { mutableStateOf<String?>(null) }
    var card by remember { mutableStateOf<android.graphics.Bitmap?>(null) }   // server-Card (navy o. transparent)
    var xf by remember { mutableStateOf(Xf(0f, 0f, N, N)) }                    // Foto-Rechteck in 1080-Einheiten
    var previewPx by remember { mutableStateOf(1) }
    var composed by remember { mutableStateOf<androidx.compose.ui.graphics.ImageBitmap?>(null) }
    var loading by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }

    // Android 8/9: Datei-Speichern-Dialog (s. doSave). Das Bild wird beim Schreiben NEU gebaut —
    // so passt es auch dann zur Auswahl, wenn sie sich waehrend des Dialogs aenderte.
    val alteSpeichern = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.CreateDocument("image/png"),
    ) { uri ->
        if (uri != null) {
            val bmp = composeCard(card, photo, xf, dim)
            val ok = bmp != null && runCatching {
                ctx.contentResolver.openOutputStream(uri)!!.use { bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
            }.isSuccess
            android.widget.Toast.makeText(ctx, if (ok) I18n.t("share.saved") else I18n.t("profile.error"), android.widget.Toast.LENGTH_SHORT).show()
        }
    }
    val picker = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.GetContent()
    ) { uri ->
        if (uri != null) scope.launch {
            val bmp = ladeFoto(ctx, uri)
            if (bmp != null) {
                photo = bmp
                val s = maxOf(N / bmp.width, N / bmp.height)
                xf = Xf((N - bmp.width * s) / 2f, (N - bmp.height * s) / 2f, bmp.width * s, bmp.height * s)
            }
        }
    }

    // Defaults aus dem Profil laden.
    LaunchedEffect(Unit) {
        try {
            val sh = Api.settings()["share"]?.jsonObject
            sh?.get("color")?.jsonPrimitive?.contentOrNull?.let { if (it == "cyan" || it == "speed" || (it == "hr" && hasHr)) color = it }
            sh?.get("stats")?.jsonArray?.mapNotNull { it.jsonPrimitive.contentOrNull }?.filter { it in avail }?.let { if (it.isNotEmpty()) sel = it.toSet() }
            sh?.get("track")?.jsonPrimitive?.booleanOrNull?.let { track = it }
            sh?.get("shade")?.jsonPrimitive?.contentOrNull?.let { if (it == "light" || it == "dark") shade = it }
            sh?.get("dim")?.jsonPrimitive?.doubleOrNull?.let { dim = it.toFloat() }
            // Gewaehlte Kartenebene merken sich beide Seiten gleich (PWA: `share.karte`).
            sh?.get("karte")?.jsonPrimitive?.contentOrNull?.let { if (it == "karte" || it == "satellit") karte = it }
        } catch (_: Exception) {}
        // Default-Hintergrund: erstes Foto der Session (wie PWA). /media ist öffentlich.
        try {
            val url = Api.mediaUrl(Api.sessionPhotos(session.id).firstOrNull()?.url)
            if (url != null) {
                val bmp = ladeFoto(ctx, url)
                if (bmp != null) {
                    photo = bmp
                    val sc = maxOf(N / bmp.width, N / bmp.height)
                    xf = Xf((N - bmp.width * sc) / 2f, (N - bmp.height * sc) / 2f, bmp.width * sc, bmp.height * sc)
                }
            }
        } catch (_: Exception) {}
        loaded = true
    }

    // Card (server) neu holen bei Aenderung — entprellt. Mit Foto: transparenter Hintergrund.
    // `dim` steht in den Schluesseln, WEIL der Schleier bei der Karte serverseitig ins Bild
    // kommt (beim Foto zeichnet ihn `composeCard` lokal). Nur bei Karte, sonst holte jeder
    // Reglerzug beim Foto ein neues Bild.
    LaunchedEffect(color, sel, track, shade, title, photo != null, highlight, loaded, karte,
                   if (karte.isNotEmpty() && photo == null) dim else 0f) {
        if (!loaded) return@LaunchedEffect
        loading = true
        delay(220)
        try {
            val chosen = STAT_ORDER.filter { sel.contains(it) }
            val bg = if (photo != null) "transparent" else karte.ifEmpty { "navy" }
            val kartenBg = karte.isNotEmpty() && photo == null
            // Erstes Bild einer Ebene: messen lassen (-1), danach den festen Wert schicken.
            val brauchtAuto = kartenBg && autoFuer != karte
            val (b, gemessen) = Api.shareCard(
                session.id, color, chosen, track, title, shade, bg, highlight,
                dim = if (!kartenBg) null else if (brauchtAuto) -1f else dim,
            )
            card = BitmapFactory.decodeByteArray(b, 0, b.size)
            if (brauchtAuto) {
                autoFuer = karte
                // Kostet EIN zusaetzliches Rendern (der neue Reglerwert loest den Effekt erneut
                // aus, diesmal mit festem dim) — dafuer steht der Regler an der gemessenen Stelle.
                // Die Kacheln liegen dann im Plattencache des Servers.
                if (gemessen != null && kotlin.math.abs(gemessen - dim) > 0.001f) dim = gemessen
            }
        } catch (_: Exception) {} finally { loading = false }
    }

    // Vorschau lokal komponieren (Foto + Scrim + Card), reagiert auch auf Gesten/Slider.
    LaunchedEffect(card, photo, xf, dim) {
        composed = composeCard(card, photo, xf, dim)?.asImageBitmap()
    }

    // Default speichern (entprellt).
    LaunchedEffect(color, sel, track, shade, dim, karte, loaded) {
        if (!loaded) return@LaunchedEffect
        delay(500)
        try {
            Api.saveSettings(buildJsonObject {
                put("share", buildJsonObject {
                    put("color", color)
                    put("stats", buildJsonArray { STAT_ORDER.filter { sel.contains(it) }.forEach { add(it) } })
                    put("track", track)
                    put("shade", shade)
                    put("dim", dim.toDouble())
                    put("karte", karte)
                })
            })
        } catch (_: Exception) {}
    }

    // SPEICHERN (Jan, 01.10.2026: „hat die android app im share dialog kein 'speichern'?") — die
    // PWA hat „Teilen" und „Speichern" nebeneinander, iOS bringt „Bild sichern" im System-Blatt
    // mit; der Android-Auswahldialog bietet dagegen keine Galerie als Ziel. Ab Android 10 direkt
    // per MediaStore nach Bilder/Pumpfoil (keine Berechtigung noetig), darunter ueber den
    // Datei-Speichern-Dialog (CreateDocument), der ebenfalls ohne Berechtigung auskommt.
    fun bildBytes(): ByteArray? {
        val bmp = composeCard(card, photo, xf, dim) ?: return null
        return java.io.ByteArrayOutputStream().also { bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    }
    fun meldung(text: String) = android.widget.Toast.makeText(ctx, text, android.widget.Toast.LENGTH_SHORT).show()
    fun doSave() {
        val bytes = bildBytes() ?: return
        if (android.os.Build.VERSION.SDK_INT < 29) { alteSpeichern.launch("pumpfoil-${session.id}.png"); return }
        busy = true
        scope.launch {
            val ok = runCatching {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    val werte = android.content.ContentValues().apply {
                        put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, "pumpfoil-${session.id}-${System.currentTimeMillis() / 1000}.png")
                        put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/png")
                        put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, android.os.Environment.DIRECTORY_PICTURES + "/Pumpfoil")
                    }
                    val uri = ctx.contentResolver.insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, werte)
                        ?: error("kein Ziel")
                    ctx.contentResolver.openOutputStream(uri)!!.use { it.write(bytes) }
                }
            }.isSuccess
            busy = false
            meldung(if (ok) I18n.t("share.saved") else I18n.t("profile.error"))
        }
    }

    fun doShare() {
        val bmp = composeCard(card, photo, xf, dim) ?: return
        busy = true
        scope.launch {
            try {
                val dir = File(ctx.cacheDir, "shared").apply { mkdirs() }
                val f = File(dir, "pumpfoil-${session.id}.png")
                f.outputStream().use { bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
                val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.fileprovider", f)
                val send = Intent(Intent.ACTION_SEND).apply {
                    type = "image/png"
                    putExtra(Intent.EXTRA_STREAM, uri)
                    putExtra(Intent.EXTRA_TEXT, "pumpfoil.org")
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
                ctx.startActivity(Intent.createChooser(send, I18n.t("sd.share")))
            } catch (_: Exception) {} finally { busy = false }
        }
    }

    // System-Leisten AUSSERHALB des Dialogfensters messen: hier laeuft der Code noch in der
    // Komposition der Activity, und dort stimmen die Insets. IM Dialogfenster meldete
    // `systemBarsPadding()` unten 0 — deshalb lag die Teilen-Schaltflaeche unter der
    // Gestenleiste, und der Scrollweg endete zu frueh. Zweimal gemeldet: 08.09.2026 (Galaxy
    // S23) und 18.09.2026 („es fehlen die save insets unten, ich kann nicht weit genug nach
    // oben scrollen"). Beim ersten Mal war die Antwort `decorFitsSystemWindows=false` plus
    // `systemBarsPadding()` — offensichtlich nicht verlaesslich. Jetzt feste dp aus der
    // Activity, das kann das Dialogfenster nicht verschlucken.
    val (randOben, randUnten) = leistenRaender()

    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        // Bei usePlatformDefaultWidth=false bestimmt der Inhalt selbst seine Hoehe. Die scrollbare
        // Column war damit UNBEGRENZT hoch: das Fenster wuchs ueber den Bildschirm hinaus, die
        // Teilen-Schaltflaeche lag darunter — und Scrollen half nicht, weil der Scroll-Container
        // genauso hoch war wie sein Inhalt (Feldbefund 04.08. Samsung: „cannot scroll down to
        // press share"; reproduziert: nur der obere Rand des Knopfes sichtbar). Dieser Box ist auf
        // die Fenstergroesse begrenzt und gibt der Column damit eine Maximalhoehe -> es scrollt.
        // systemBarsPadding haelt die Karte aus Status-/Navigationsleiste heraus, imePadding
        // schiebt sie hoch, wenn fuer den Titel die Tastatur aufgeht.
        //
        // Dafuer MUSS oben decorFitsSystemWindows=false stehen. Sonst bekommt die Komposition im
        // Dialogfenster ueberhaupt keine Insets zugestellt, systemBarsPadding addiert 0, und der
        // Teilen-Knopf liegt unter der Navigationsleiste — genau so gemeldet am 08.09. von einem
        // Nutzer mit Galaxy S23 („die Taste ist unter den Display Tasten"). Seit targetSdk 35
        // erzwingt Android edge-to-edge, das Fenster reicht also bis unter die Leisten.
        Box(
            // OBEN kein eigener Inset-Abstand: das Dialogfenster haelt die Statusleiste schon
            // frei, mein zusaetzlicher Rand kam obendrauf und liess oben viel Luft stehen
            // (Jan, 18.09.2026: „dafuer ist oben seehr viel platz, ggf. insets doppelt oben
            // jetzt?"). UNTEN bleibt es beim gemessenen Wert — dort fehlte er ja.
            Modifier.fillMaxSize().imePadding().padding(vertical = 12.dp),
            contentAlignment = Alignment.Center,
        ) {
        Column(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp)   // nur schmaler Rand zum Bildschirm (kein großer Default-Dialog-Rand)
                .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(20.dp))
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(I18n.t("sd.share"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f))
                IconButton(onClick = onDismiss) { Icon(Icons.Filled.Close, contentDescription = I18n.t("common.cancel")) }
            }

            // Vorschau (quadratisch); mit Foto: ein Finger schieben, zwei Finger zoomen.
            Box(
                Modifier.fillMaxWidth().aspectRatio(1f)
                    .background(MaterialTheme.colorScheme.surfaceVariant, RoundedCornerShape(14.dp))
                    .onSizeChanged { if (it.width > 0) previewPx = it.width }
                    .then(
                        if (photo != null) Modifier.pointerInput(Unit) {
                            detectTransformGestures { centroid, pan, zoom, _ ->
                                val k = N / previewPx.toFloat()   // px → 1080-Einheiten
                                val fx = centroid.x * k; val fy = centroid.y * k
                                var nx = xf.x + pan.x * k; var ny = xf.y + pan.y * k
                                nx = fx + (nx - fx) * zoom; ny = fy + (ny - fy) * zoom
                                xf = Xf(nx, ny, xf.w * zoom, xf.h * zoom)
                            }
                        } else Modifier
                    ),
                contentAlignment = Alignment.Center,
            ) {
                composed?.let { Image(it, contentDescription = null, modifier = Modifier.fillMaxWidth()) }
                if (loading) CircularProgressIndicator()
            }
            if (photo != null) {
                Text(I18n.t("share.photoHint"), style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.fillMaxWidth(),
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            }

            OutlinedTextField(
                value = title, onValueChange = { if (it.length <= 40) title = it },
                label = { Text(I18n.t("share.cardTitle")) },
                placeholder = { Text(I18n.t("share.cardTitlePlaceholder")) },
                singleLine = true, modifier = Modifier.fillMaxWidth(),
                keyboardOptions = KeyboardOptions.Default,
            )

            Row(verticalAlignment = Alignment.CenterVertically) {
                Switch(checked = track, onCheckedChange = { track = it })
                Spacer(Modifier.width(8.dp))
                Text(I18n.t("share.showTrack"))
            }

            // Track-Farbe (Labels weggelassen — selbsterklärend).
            if (track) {
                val colors = if (hasHr) listOf("cyan", "speed", "hr") else listOf("cyan", "speed")
                SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                    colors.forEachIndexed { i, c ->
                        SegmentedButton(
                            selected = color == c, onClick = { color = c },
                            shape = SegmentedButtonDefaults.itemShape(i, colors.size),
                        ) { Text(I18n.t("share.color.$c")) }
                    }
                }
            }

            // Hintergrund: einfarbig | Karte | Satellit. Ein Foto gewinnt und blendet die Zeile
            // aus — zwei Hintergruende gleichzeitig gibt es nicht (wie in der PWA).
            if (photo == null) {
                val ebenen = listOf("" to "share.noPhoto", "karte" to "map.street", "satellit" to "map.satellite")
                SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                    ebenen.forEachIndexed { i, (k, lbl) ->
                        SegmentedButton(
                            selected = karte == k,
                            onClick = { if (karte != k) { karte = k; autoFuer = null } },
                            shape = SegmentedButtonDefaults.itemShape(i, ebenen.size),
                        ) { Text(I18n.t(lbl)) }
                    }
                }
            }

            // Foto-Hintergrund links + Lauf-Auswahl rechts in einer Zeile.
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.material3.OutlinedButton(onClick = { picker.launch("image/*") }) {
                    Text(if (photo != null) I18n.t("share.changePhoto") else I18n.t("share.addPhoto"))
                }
                if (photo != null) {
                    androidx.compose.material3.TextButton(onClick = { photo = null }) { Text(I18n.t("share.noPhoto")) }
                }
                Spacer(Modifier.weight(1f))
                if (track && segments.size >= 2) {
                    Box {
                        androidx.compose.material3.OutlinedButton(onClick = { hlOpen = true }) {
                            Text(if (highlight < 0) I18n.t("share.allRuns")
                                 else I18n.t("share.runLabel").replace("{n}", "${highlight + 1}"))
                        }
                        androidx.compose.material3.DropdownMenu(expanded = hlOpen, onDismissRequest = { hlOpen = false }) {
                            androidx.compose.material3.DropdownMenuItem(text = { Text(I18n.t("share.allRuns")) },
                                onClick = { highlight = -1; hlOpen = false })
                            segments.forEachIndexed { i, seg ->
                                val km = if (seg.distanceM >= 1000) "%.1f km".format(seg.distanceM / 1000) else "${seg.distanceM.toInt()} m"
                                androidx.compose.material3.DropdownMenuItem(
                                    text = { Text("${I18n.t("share.runLabel").replace("{n}", "${i + 1}")} · $km") },
                                    onClick = { highlight = i; hlOpen = false })
                            }
                        }
                    }
                }
            }
            // Helligkeitsregler fuer Foto UND Karte. Beim Foto wirkt er sofort (lokal
            // gezeichnet), bei der Karte holt er ein neues Bild vom Server — entprellt, s. oben.
            if (photo != null || karte.isNotEmpty()) {
                Slider(value = dim, onValueChange = { dim = it }, valueRange = 0f..0.85f, steps = 16)
            }

            val shades = listOf("light", "dark")
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                shades.forEachIndexed { i, sh ->
                    SegmentedButton(
                        selected = shade == sh, onClick = { shade = sh },
                        shape = SegmentedButtonDefaults.itemShape(i, shades.size),
                    ) { Text(I18n.t(if (sh == "light") "theme.light" else "theme.dark")) }
                }
            }

            if (avail.isNotEmpty()) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    avail.forEach { k ->
                        FilterChip(
                            selected = sel.contains(k),
                            onClick = { sel = if (sel.contains(k)) sel - k else sel + k },
                            label = { Text(I18n.t("share.stat.$k")) },
                        )
                    }
                }
            }

            // Teilen und Speichern nebeneinander, wie in der PWA.
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                Button(
                    onClick = { doShare() }, enabled = !busy && card != null,
                    modifier = Modifier.weight(1f).height(48.dp),
                ) {
                    Icon(Icons.Filled.Share, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text(I18n.t("sd.share"))
                }
                OutlinedButton(
                    onClick = { doSave() }, enabled = !busy && card != null,
                    modifier = Modifier.weight(1f).height(48.dp),
                ) {
                    Icon(Icons.Filled.Download, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text(I18n.t("share.save"))
                }
            }

            // Luft UNTER dem Knopf, und zwar im scrollbaren Inhalt. Damit laesst sich der Knopf
            // immer ueber die Gestenleiste schieben, egal was das Dialogfenster an Insets meldet
            // (Jan, 18.09.2026: „mach doch bitte einfach auf android fix zusaetzliches padding
            // von z.b. 50px unter den teilen button … das stoert ja nicht wenn man das hoeher
            // scrollen kann als es inhalt hat, aber es schadet immer wenn man dann garnicht
            // teilen kann"). Bewusst gemessene Leiste PLUS ein fester Zuschlag: die Leiste kann
            // 0 melden, der Zuschlag traegt dann allein.
            Spacer(Modifier.height(randUnten + ZUSATZ_UNTEN))
        }
        }
    }
}
