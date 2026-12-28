@file:OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)

package org.pumpfoil.app

import androidx.compose.foundation.layout.navigationBarsPadding
import kotlinx.serialization.json.booleanOrNull
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Label
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CompareArrows
import androidx.compose.material.icons.filled.ContentCut
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.FileDownload
import androidx.compose.material.icons.filled.Flag
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.HelpOutline
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.OpenInFull
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material.icons.filled.RemoveCircleOutline
import androidx.compose.material.icons.filled.Report
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Watch
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.material3.Surface
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LocalMinimumInteractiveComponentEnforcement
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.FileProvider
import coil.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.BoundingBox
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.Polyline
import org.osmdroid.views.overlay.ScaleBarOverlay

// Amber für „Fake melden" (wie im Web); Rot kommt aus dem Theme (error).
private val AmberReport = Color(0xFFF59E0B)

// Sky-Blau für den Fremdkraft-Kasten (wie PWA: bg-sky-500/10, Text sky-700 hell / sky-300 dunkel).
private val SkyReport = Color(0xFF0EA5E9)
private val SkyOnLight = Color(0xFF0369A1)
private val SkyOnDark = Color(0xFF7DD3FC)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SessionDetailScreen(id: Int, onBack: () -> Unit, onLabel: (Int) -> Unit = {}, onOpenSession: (Int) -> Unit = {}, onSpotChat: (String) -> Unit = {}, onSpotSessions: (String) -> Unit = {}, dataVersion: Long? = null, social: Boolean = true,
                        // Kommentare (Web 6fc0a4f8): Faden oeffnen (id, Inhaber?) bzw. Einstellungen › Privatsphaere zum Einschalten.
                        onKommentare: (Int, Boolean) -> Unit = { _, _ -> }, onKommentareEinschalten: () -> Unit = {},
                        // Zusammengefuehrt (Garmin, 05.11.2026): der Server leitet die alte ID auf die neue Session weiter
                        // (307, HttpURLConnection folgt selbst) -> auf die neue ID umsteigen, wie die PWA die Adresse umstellt.
                        onWeitergeleitet: (Int) -> Unit = {},
                        // Diese Session gibt es nicht mehr (getrennt, Trennung/Zusammenfuehrung aufgehoben): `neu` an ihrer Stelle zeigen
                        onErsetzt: (Int) -> Unit = {},
                        // Aus einer Bestenliste (11.11.2026, Web ?run= / ?sprint=): diesen Lauf vorauswaehlen bzw. bei einer
                        // Sprint-Kennzahl den Lauf ueber die Zeit des Fensters bestimmen und den Abschnitt hervorheben.
                        startLauf: Int? = null, sprintKennzahl: String? = null) {
    var session by remember { mutableStateOf<SessionDetail?>(null) }
    var neighbors by remember(id) { mutableStateOf<Neighbors?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var confirmDelete by remember { mutableStateOf(false) }
    var showTrim by remember { mutableStateOf(false) }
    var showShare by remember { mutableStateOf(false) }
    // Session als Datei (GPX/FIT) — wie in der PWA, nur eigene Sessions. Android hat keinen
    // Browser-Download: die Datei landet im Cache und geht ans System-Teilen weiter, damit sie
    // der Nutzer in Drive/Dateien/Garmin Connect ablegen kann.
    var showExport by remember { mutableStateOf(false) }
    var exportBusy by remember { mutableStateOf(false) }
    var showLink by remember { mutableStateOf(false) }        // Teilen-Link-Popup (Besitzer)
    var shareUrl by remember { mutableStateOf<String?>(null) }
    var linkCopied by remember { mutableStateOf(false) }
    var trimStart by remember { mutableStateOf(0f) }
    var trimEnd by remember { mutableStateOf(0f) }
    // Zeitbereich aussortieren (dieselben zwei Regler wie der Zuschnitt) — Rückfrage vor dem Senden.
    var askExcludeRange by remember { mutableStateOf(false) }
    var excludeErr by remember { mutableStateOf<String?>(null) }
    var reloadTick by remember { mutableStateOf(0) }
    // Auswertung der eigenen Uhr-Aufnahme statt der Garmin-Connect-Datei (Web ?quelle=app); nie im Cache
    var quelleApp by remember(id) { mutableStateOf(false) }
    var showSplit by remember { mutableStateOf(false) }
    // In der Detailansicht ausgewählter Lauf -> Teilen-Dialog übernimmt ihn als Vorauswahl (#37).
    var shareRun by remember(id) { mutableStateOf<Int?>(null) }
    val scope = rememberCoroutineScope()
    val ctxExport = LocalContext.current
    // Datei erzeugen und ans System-Teilen geben. Dateiname wie der Server (export_track.dateiname):
    // pumpfoil-<Datum der AUFNAHME in ihrer Zeitzone>-<id>.<endung> — so heisst die Datei gleich,
    // egal ob sie im Browser oder hier geladen wurde.
    fun exportiere(kind: String) {
        val sess = session ?: return
        exportBusy = true
        scope.launch {
            try {
                val (bytes, name) = Api.exportSession(sess.id, kind)
                val dir = java.io.File(ctxExport.cacheDir, "shared").apply { mkdirs() }
                // Original: nur der Server kennt Endung und Namen; sonst wie bisher
                val f = java.io.File(dir, name?.substringAfterLast('/')?.takeIf { it.isNotBlank() } ?: exportDateiname(sess, kind))
                f.writeBytes(bytes)
                val uri = FileProvider.getUriForFile(ctxExport, "${ctxExport.packageName}.fileprovider", f)
                val send = Intent(Intent.ACTION_SEND).apply {
                    // FIT hat einen eigenen MIME-Typ (Garmin Connect erkennt ihn), GPX ist XML.
                    type = when {
                        f.name.endsWith(".fit", true) -> "application/vnd.ant.fit"
                        f.name.endsWith(".zip", true) -> "application/zip"
                        f.name.endsWith(".gpx", true) -> "application/gpx+xml"
                        else -> "application/octet-stream"
                    }
                    putExtra(Intent.EXTRA_STREAM, uri)
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
                ctxExport.startActivity(Intent.createChooser(send, I18n.t("sd.exportFile")))
            } catch (_: Exception) {
                android.widget.Toast.makeText(ctxExport, I18n.t("sd.exportFail"), android.widget.Toast.LENGTH_LONG).show()
            } finally { exportBusy = false }
        }
    }
    // Laenge der SAMPLE-Achse in Sekunden — die Basis fuer Zuschnitt/Aussortieren, beides laeuft
    // in Session-ms (aktive Zeit). `ended_at - started_at` ist die WANDUHR-Spanne und bei einer
    // pausierten Aufnahme laenger; damit schnitt der Regler daneben (Befund 10.09.2026). Nur
    // wenn `duration_ms` fehlt (aelterer Server), die alte Rechnung minus Pausen als Rueckfall.
    val durSec = remember(session) {
        session?.durationMs?.takeIf { it > 0 }?.let { return@remember (it / 1000).toFloat() }
        val a = epochMs(session?.startedAt); val b = epochMs(session?.endedAt)
        if (a != null && b != null && b > a) {
            val ohnePause = (b - a) - Clockmap.pauseVersatzMs(session?.pauseWindows, Long.MAX_VALUE)
            if (ohnePause > 0) (ohnePause / 1000).toFloat() else 0f
        } else 0f
    }

    var geladen by remember { mutableStateOf<Pair<Int, Boolean>?>(null) }
    LaunchedEffect(id, reloadTick, quelleApp) {
        // Nachladen derselben Session (Lauf gekuerzt, Foil geaendert …): Seite stehen lassen — der Ladekreis setzte die Ansicht sonst
        // jedes Mal an den Anfang zurueck (25.12.2026, im Web bleibt sie auch stehen).
        loading = session == null || geladen != id to quelleApp
        if (quelleApp) {
            try { session = Api.sessionQuelleApp(id); error = null }
                catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { quelleApp = false }
            loading = false; geladen = id to quelleApp
            return@LaunchedEffect
        }
        // Cache-Treffer (data_version passt) -> Detail aus dem Disk-Cache, kein Netz-Fetch.
        val cached = if (session == null && reloadTick == 0) SessionCache.load(id, dataVersion) else null
        if (cached != null) {
            session = cached; error = null; loading = false; geladen = id to false
            // Trotzdem kurz nachfragen (07.10.2026): data_version kennt nur die Session selbst, nicht
            // Profil-Standards wie das geerbte Gewicht. Mit ETag kostet das bei „unveraendert" nur ein 304.
            val (fresh, tag) = try { Api.sessionPruefen(id, SessionCache.etag(id)) } catch (_: Exception) { null to null }
            if (fresh != null && fresh.id != id) { onWeitergeleitet(fresh.id); return@LaunchedEffect }
            if (fresh != null) { session = fresh; SessionCache.store(fresh, tag) }
        } else {
            try {
                val (s, tag) = Api.sessionPruefen(id, null)
                if (s != null && s.id != id) { onWeitergeleitet(s.id); return@LaunchedEffect }
                if (s != null) { session = s; SessionCache.store(s, tag) }
                error = null
            } catch (e: Exception) { error = e.message }
            loading = false; geladen = id to false
        }
    }
    // Mit dem Filter der Liste, aus der man kam: „älter/neuer" bleibt in derselben Menge
    // (meine / alle / ein Spot, nur Accel, Monat). Ohne Listen-Besuch ist der Merker leer.
    LaunchedEffect(id) { neighbors = try { Api.sessionNeighbors(id, NachbarFilter.aktuell) } catch (_: Exception) { null } }
    // 4a: eigene In-Progress-Session (recording/live) -> nachpollen. Der GET triggert server-seitig
    // die gps_only-Vorabanalyse; sobald sie/der fertige Upload da ist, aktualisiert sich das Detail
    // (Track/Läufe/Pumps) seamless. Stoppt, sobald der Status nicht mehr recording/live ist.
    LaunchedEffect(session?.status, session?.owned) {
        val st = session?.status
        // „complete“ dazu (25.12.2026, wie Web): getrennte Teile werden im Hintergrund ausgewertet und stehen bis dahin darauf.
        if (session?.owned == true && (st == "recording" || st == "live" || st == "complete")) {
            while (true) {
                kotlinx.coroutines.delay(4000)
                val fresh = try { Api.session(id) } catch (_: Exception) { null }
                // Nur Neues uebernehmen (wie Web) — sonst setzt sich die Karte alle paar Sekunden zurueck
                if (fresh != null && (fresh.dataVersion == null || fresh.dataVersion != session?.dataVersion || fresh.status != session?.status)) {
                    session = fresh; SessionCache.store(fresh)
                }
            }
        }
    }

    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text(I18n.t("sd.deleteTitle")) },
            text = { Text(I18n.t("sd.deleteBody")) },
            confirmButton = {
                TextButton(onClick = {
                    confirmDelete = false
                    scope.launch { try { Api.deleteSession(id); onBack() } catch (_: Exception) {} }
                }) { Text(I18n.t("common.delete")) }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
    // Nutzer-Feedback (PWA 2026-07-30): die Lauf-Tabelle zeigt Ortszeit, das Zuschneiden zeigte nur
    // Sekunden ab Sessionbeginn -> man konnte nicht sehen, WO man schneidet. Beides nebeneinander
    // schlägt die Brücke; die Rückfrage beim Aussortieren nennt ebenfalls Uhrzeiten.
    val clockAt: (Float) -> String? = { sec ->
        // Der Regler steht in Session-Sekunden (aktive Zeit), daneben soll eine UHRZEIT stehen.
        hhmmssOffset(session?.startedAt, session?.tz,
                     Clockmap.wanduhrMs(session?.pauseWindows, (sec * 1000).toLong()) / 1000)
    }
    fun withClock(label: String, sec: Float): String =
        label + (clockAt(sec)?.let { "   $it" } ?: "")
    if (showSplit) session?.let { sess ->
        SplitDialog(sess, durSec.toInt(), onClose = { showSplit = false }) { ids ->
            showSplit = false; WatchSync.tick.value++
            ids.firstOrNull()?.let(onErsetzt)
        }
    }
    if (showTrim) {
        AlertDialog(
            onDismissRequest = { showTrim = false },
            title = { Text(I18n.t("sd.trim")) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(withClock("${I18n.t("common.start")}: ${mmss(trimStart)}", trimStart))
                    Slider(value = trimStart, onValueChange = { trimStart = it.coerceIn(0f, (trimEnd - 1).coerceAtLeast(0f)) }, valueRange = 0f..durSec)
                    Text(withClock("${I18n.t("common.end")}: ${mmss(trimEnd)}", trimEnd))
                    Slider(value = trimEnd, onValueChange = { trimEnd = it.coerceIn(trimStart + 1, durSec) }, valueRange = 0f..durSec)
                    // Wo auf der Strecke stehen die Regler? (Web ZeitSkizze)
                    ZeitSkizze(id, { t -> if (t / 1000f in trimStart..trimEnd) Color(0xFF22D3EE) else Color(0xFF94A3B8) },
                        listOf((trimStart * 1000).toLong() to Color(0xFF22C55E), (trimEnd * 1000).toLong() to Color(0xFFEF4444)))
                    // Denselben Bereich AUSSORTIEREN statt zuschneiden (wie PWA TrimPanel): nötig,
                    // wenn der Störteil mitten in der Aufnahme liegt — der Trim kann nur vorne/hinten weg.
                    Spacer(Modifier.height(6.dp))
                    Text(I18n.t("sd.excludeRangeHint"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    TextButton(onClick = { showTrim = false; askExcludeRange = true }) {
                        Text(I18n.t("sd.excludeRange"))
                    }
                    TextButton(onClick = {
                        showTrim = false
                        scope.launch { try { Api.setTrim(id, null, null); reloadTick++ } catch (_: Exception) {} }
                    }) { Text(I18n.t("sd.trimReset")) }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    showTrim = false
                    scope.launch {
                        try { Api.setTrim(id, (trimStart * 1000).toLong(), (trimEnd * 1000).toLong()); reloadTick++ } catch (_: Exception) {}
                    }
                }) { Text(I18n.t("sd.apply")) }
            },
            dismissButton = { TextButton(onClick = { showTrim = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
    // Rückfrage „Bereich aussortieren" — der Bereich steht in trimStart/trimEnd (Regler bleiben stehen).
    if (askExcludeRange) {
        AlertDialog(
            onDismissRequest = { askExcludeRange = false },
            title = { Text(I18n.t("sd.excludeRange")) },
            text = {
                // Uhrzeiten statt mm:ss: „von 12:47:10 bis 12:53:02" sagt einem im Zweifelsfall
                // etwas, „von 07:10 bis 13:02" (ab Sessionbeginn) gar nichts. Wie PWA.
                Text(I18n.t("sd.excludeRangeConfirm")
                    .replace("{from}", clockAt(trimStart) ?: mmss(trimStart))
                    .replace("{to}", clockAt(trimEnd) ?: mmss(trimEnd)),
                    style = MaterialTheme.typography.bodyMedium)
            },
            confirmButton = {
                TextButton(onClick = {
                    askExcludeRange = false
                    scope.launch {
                        try {
                            val fresh = Api.excludeRange(id, (trimStart * 1000).toLong(), (trimEnd * 1000).toLong())
                            SessionCache.store(fresh); reloadTick++
                        } catch (e: Exception) { excludeErr = I18n.t("sd.excludeFail") + (e.message ?: "") }
                    }
                }) { Text(I18n.t("sd.excludeRange")) }
            },
            dismissButton = { TextButton(onClick = { askExcludeRange = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
    excludeErr?.let { msg ->
        AlertDialog(
            onDismissRequest = { excludeErr = null },
            text = { Text(msg, style = MaterialTheme.typography.bodyMedium) },
            confirmButton = { TextButton(onClick = { excludeErr = null }) { Text(I18n.t("common.close")) } },
        )
    }

    if (showShare) session?.let { ShareDialog(it, initialHighlight = shareRun ?: -1) { showShare = false } }

    if (showLink) {
        val clipboard = LocalClipboardManager.current
        AlertDialog(
            onDismissRequest = { showLink = false },
            title = { Text(I18n.t("share.linkTitle")) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(I18n.t("share.linkExplain"), style = MaterialTheme.typography.bodyMedium)
                    Text(shareUrl ?: I18n.t("common.loading"),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.fillMaxWidth()
                            .clip(RoundedCornerShape(8.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .padding(10.dp))
                    TextButton(
                        onClick = {
                            scope.launch { try { Api.revokeShareLink(id) } catch (_: Exception) {} }
                            shareUrl = null; showLink = false
                        },
                    ) { Text(I18n.t("share.revoke")) }
                }
            },
            confirmButton = {
                TextButton(enabled = shareUrl != null, onClick = {
                    shareUrl?.let { clipboard.setText(AnnotatedString(it)); linkCopied = true }
                }) { Text(if (linkCopied) I18n.t("share.copied") else I18n.t("share.copy")) }
            },
            dismissButton = { TextButton(onClick = { showLink = false }) { Text(I18n.t("common.close")) } },
        )
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(I18n.t("sd.title"), maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = I18n.t("a11y.back"))
                    }
                },
                actions = {
                    val s = session
                    // Die Melde-Knöpfe standen früher hier in einem Überlauf-Menü hinter dem
                    // Flaggen-Symbol — praktisch unsichtbar. Sie stehen jetzt sichtbar in der
                    // Aktionszeile im Inhalt (ReportRow), genau wie in der PWA.
                    // Spot-Chat der Session (scope "spot:<name>") — für jede Session mit Spot.
                    // Bei Age-Gate (social=false) ausgeblendet; Spot/Session bleiben sichtbar, nur Chat aus.
                    if (social) s?.placeName?.takeIf { it.isNotBlank() }?.let { sp ->
                        IconButton(onClick = { onSpotChat(sp) }) {
                            Icon(Icons.Filled.Forum, contentDescription = I18n.t("nav.chat"), tint = MaterialTheme.colorScheme.primary)
                        }
                    }
                    // Zum Spot: Sessions aller Nutzer dort UND die Spot-Beschreibungen (Wunsch Jan,
                    // 24.08. — im Web steht der Knopf neben dem Spot-Chat).
                    s?.placeName?.takeIf { it.isNotBlank() }?.let { sp ->
                        IconButton(onClick = { onSpotSessions(sp) }) {
                            Icon(Icons.Filled.Place, contentDescription = I18n.t("sd.spotPage"),
                                tint = MaterialTheme.colorScheme.primary)
                        }
                    }
                    // Datei laden (GPX/FIT) — nur eigene Sessions, wie in der PWA. Ein Knopf mit
                    // Auswahl statt zweier: in der Kopfzeile ist kein Platz fuer beide.
                    if (s?.owned == true) {
                        Box {
                            IconButton(onClick = { showExport = true }, enabled = !exportBusy) {
                                Icon(Icons.Filled.FileDownload, contentDescription = I18n.t("sd.exportFile"),
                                    tint = MaterialTheme.colorScheme.primary)
                            }
                            DropdownMenu(expanded = showExport, onDismissRequest = { showExport = false }) {
                                // Im Menue ist Platz fuer die ganze Erklaerung — anders als in
                                // der PWA, wo nur „GPX"/„FIT" auf den Knopf passt.
                                DropdownMenuItem(
                                    text = { Text(I18n.t("sd.exportGpx")) },
                                    onClick = { showExport = false; exportiere("gpx") },
                                )
                                DropdownMenuItem(
                                    text = { Text(I18n.t("sd.exportFit")) },
                                    onClick = { showExport = false; exportiere("fit") },
                                )
                                // Alle Rohdaten als CSV bzw. die Originaldatei (Web 04.10.2026)
                                DropdownMenuItem(
                                    text = { Text("CSV: " + I18n.t("sd.exportCsv"), modifier = Modifier.padding(vertical = 6.dp)) },
                                    onClick = { showExport = false; exportiere("zip") },
                                )
                                DropdownMenuItem(
                                    text = { Text(I18n.t("sd.exportOriginalLabel") + ": " + I18n.t("sd.exportOriginal"), modifier = Modifier.padding(vertical = 6.dp)) },
                                    onClick = { showExport = false; exportiere("original") },
                                )
                            }
                        }
                    }
                    if (s?.owned == true && s.analysis?.trackGeojson != null) {
                        IconButton(onClick = { showShare = true }) {
                            Icon(Icons.Filled.Share, contentDescription = I18n.t("sd.share"), tint = MaterialTheme.colorScheme.primary)
                        }
                    }
                    // Öffentlicher Teilen-Link (Besitzer): Link-Icon -> Popup mit Erklärung + Kopieren.
                    if (s?.owned == true) {
                        IconButton(onClick = {
                            showLink = true; linkCopied = false
                            if (shareUrl == null) scope.launch {
                                shareUrl = try { Api.createShareLink(id) } catch (_: Exception) { null }
                            }
                        }) {
                            Icon(Icons.Filled.Link, contentDescription = I18n.t("share.linkBtn"), tint = MaterialTheme.colorScheme.primary)
                        }
                    }
                    // Pump-Label-Ansicht mobil vorerst ausgeblendet (Jan: „machen wir andermal").
                    // Code bleibt bestehen — nur der Button ist deaktiviert.
                    @Suppress("SimplifyBooleanWithConstants")
                    if (false && s?.owned == true) {
                        IconButton(onClick = { onLabel(id) }) {
                            Icon(Icons.AutoMirrored.Filled.Label, contentDescription = I18n.t("lab.title"), tint = MaterialTheme.colorScheme.primary)
                        }
                    }
                    // Trimmen/Löschen sind selten gebraucht -> nicht mehr oben, sondern unten im Body.
                    FeedbackKnopf()   // ganz rechts; schickt /sessions/<id> mit (FeedbackKnopf.kt)
                },
            )
        },
    ) { pad ->
        Box(Modifier.padding(pad).fillMaxSize().padding(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 16.dp)) {
            val s = session
            when {
                loading -> CircularProgressIndicator(Modifier.align(Alignment.Center))
                error != null -> Text(error!!, color = MaterialTheme.colorScheme.error)
                s != null -> androidx.compose.runtime.key(quelleApp) { DetailContent(s, neighbors = neighbors, onOpenSession = onOpenSession, onErsetzt = onErsetzt, onReload = { reloadTick++ },
                    social = social,
                    onKommentare = { onKommentare(s.id, s.owned) }, onKommentareEinschalten = onKommentareEinschalten,
                    canTrim = (s.owned && durSec > 1f),
                    onTrim = {
                        // Regler auf den gespeicherten Zuschnitt setzen (wie die PWA), sonst volle Dauer.
                        trimStart = ((s.trimStartMs ?: 0L) / 1000f).coerceIn(0f, durSec)
                        trimEnd = ((s.trimEndMs?.let { e -> e / 1000f }) ?: durSec).coerceIn(0f, durSec)
                        showTrim = true
                    },
                    onDelete = { confirmDelete = true },
                    onRunSelected = { shareRun = it }, startLauf = startLauf, sprintKennzahl = sprintKennzahl,
                    onQuelle = { quelleApp = it }, onSplit = { showSplit = true }) }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun DetailContent(s: SessionDetail, neighbors: Neighbors? = null, onOpenSession: (Int) -> Unit = {}, onReload: () -> Unit = {},
                          canTrim: Boolean = false, onTrim: () -> Unit = {}, onDelete: () -> Unit = {},
                          onRunSelected: (Int?) -> Unit = {}, social: Boolean = true,
                          onKommentare: () -> Unit = {}, onKommentareEinschalten: () -> Unit = {},
                          startLauf: Int? = null, sprintKennzahl: String? = null,
                          onQuelle: (Boolean) -> Unit = {}, onSplit: () -> Unit = {}, onErsetzt: (Int) -> Unit = {}) {
    val scope = rememberCoroutineScope()
    var liked by remember(s.id) { mutableStateOf(s.liked) }
    var likeCount by remember(s.id) { mutableStateOf(s.likeCount) }
    // Karten-Ansicht kommt aus der zuletzt gewaehlten (SharedPreferences, s. SessionViewPrefs) —
    // sonst muesste man Farbmodus, Glaettung und Schalter in jeder Session neu einstellen.
    val ctxPrefs = LocalContext.current
    var colorMode by remember(s.id) { mutableStateOf(SessionViewPrefs.modus(ctxPrefs)) }
    // Carve-Daten (nur Anzeige) einmal je Session laden.
    var carve by remember(s.id) { mutableStateOf<CarveData?>(null) }
    LaunchedEffect(s.id) { carve = try { Api.sessionCarves(s.id) } catch (_: Exception) { null } }
    val hasCarves = carve?.carves?.isNotEmpty() == true
    var carveSel by remember(s.id) { mutableStateOf<Int?>(null) }
    // Tempo-Farbskala: automatisch aus den Laeufen oder eigene Grenzen aus den Einstellungen (Web speed_auto/speed_min/speed_max)
    var skalaAuto by remember { mutableStateOf(true) }
    var skalaHand by remember { mutableStateOf<Pair<Double, Double>?>(null) }
    // Ausgewaehlter Startversuch (nur Handy am Brett, Web versuchWahl): Ausschnitt der Lage-Ansicht und der Wiedergabe
    var versuchSel by remember(s.id) { mutableStateOf<Int?>(null) }
    // Wind am Spot + Wenden/Halsen (19.10.2026) — nur Wind-Sportarten (Profil gruppe=wind).
    val istWind = s.sportProfil?.gruppe == "wind"
    var windInfo by remember(s.id) { mutableStateOf<SessionWindInfo?>(null) }
    var windVergleich by remember(s.id) { mutableStateOf<WindVergleich?>(null) }
    var manoever by remember(s.id) { mutableStateOf<ManoeverAntwort?>(null) }
    // Seit 13.11.2026 auch Pumpfoil: nur der Wind (Fairness-Kontext), keine Wenden/Halsen.
    val windAuchPump = (s.sportClass ?: "pumpfoil") == "pumpfoil"
    LaunchedEffect(s.id, istWind, windAuchPump) {
        if (istWind || windAuchPump) {
            val wa = try { Api.sessionWind(s.id) } catch (_: Exception) { null }
            windInfo = wa?.wind; windVergleich = wa?.vergleich
        }
        if (istWind) manoever = try { Api.sessionManoever(s.id) } catch (_: Exception) { null }
    }
    // Wake thief: Welle gegen gepumpt (20.10.2026).
    var wellePumpen by remember(s.id) { mutableStateOf<WellePumpen?>(null) }
    LaunchedEffect(s.id, s.sportClass) {
        wellePumpen = if (s.sportClass == "wakethief") try { Api.sessionWellePumpen(s.id) } catch (_: Exception) { null } else null
    }
    // Surffoil (Welle, Web 6e92ddd1/b98a2783, 28.11.2026; server/app/welle_ozean.py): erkannte Wellen innerhalb der Laeufe
    // (Zeitfenster in Session-ms) und Kurven auf der Welle (Bottom-Turn, Cutback).
    var welleOzean by remember(s.id) { mutableStateOf<WelleOzean?>(null) }
    LaunchedEffect(s.id, s.sportClass) {
        welleOzean = if (s.sportClass == "surf_wave") try { Api.sessionWelleOzean(s.id) } catch (_: Exception) { null } else null
    }
    val wellenFenster = remember(welleOzean) { welleOzean?.wellen.orEmpty().map { it.t0Ms to it.t0Ms + it.dauerS * 1000.0 } }
    // Ebenen ein/aus wie die Pumps (Web faf3261c): Wellen-Band, Kurven, Wenden/Halsen — Standard an, Ausschalten gemerkt.
    var showWellen by remember(s.id) { mutableStateOf(SessionViewPrefs.zeigeWellen(ctxPrefs)) }
    var showKurven by remember(s.id) { mutableStateOf(SessionViewPrefs.zeigeKurven(ctxPrefs)) }
    var showManoever by remember(s.id) { mutableStateOf(SessionViewPrefs.zeigeManoever(ctxPrefs)) }
    // SUP: Paddle-up-Versuche ein/aus (Web 6922bdea7, Nutzermeldung: das Orange verdeckte die Tempo-Faerbung)
    var showPaddel by remember(s.id) { mutableStateOf(SessionViewPrefs.zeigePaddel(ctxPrefs)) }
    LaunchedEffect(showPaddel) { SessionViewPrefs.merkePaddel(ctxPrefs, showPaddel) }
    LaunchedEffect(showWellen, showKurven, showManoever) {
        SessionViewPrefs.merkeEbenen(ctxPrefs, showWellen, showKurven, showManoever)
    }
    // Farbmodus Welle nur bei Surffoil (Welle) — sonst zurueck auf Tempo (gemerkt, wie im Web).
    LaunchedEffect(colorMode, s.sportClass) {
        if (colorMode == ColorMode.WELLE && s.sportClass != "surf_wave") colorMode = ColorMode.SPEED
    }
    // Paddelschlaege + Paddle-up-Versuche (SUP, 20.10.2026).
    var paddel by remember(s.id) { mutableStateOf<PaddelAntwort?>(null) }
    LaunchedEffect(s.id, s.sportClass) {
        paddel = if (s.sportClass == "sup_paddle" || s.sportClass == "sup") try { Api.sessionPaddel(s.id) } catch (_: Exception) { null } else null
    }
    // Skalen-Max: 0,6 g, aber höher wenn härter gecarvt (gedeckelt 1,0 g gegen GPS-Glitches).
    val carveGMax = remember(carve) {
        val vals = (carve?.g ?: emptyList()) + (carve?.arcs?.flatten()?.mapNotNull { it.getOrNull(2) } ?: emptyList())
        minOf(maxOf(0.6, vals.maxOrNull() ?: 0.6), 1.0)
    }
    var win by remember(s.id) { mutableStateOf(SessionViewPrefs.glaettung(ctxPrefs)) }
    // Vollbild-Karte, s. unten beim TrackMap.
    var mapFull by remember(s.id) { mutableStateOf(false) }
    var showPumps by remember(s.id) { mutableStateOf(SessionViewPrefs.zeigePumps(ctxPrefs)) }
    // Gleitphasen (wie PWA seit 03.10.2026, Daten aus `seg.glides`) — seit 12.11.2026 eine eigene Faerbung wie Carves
    // statt ein Schalter neben Tempo/Puls (Web ad4dbfe3, Jan: „entweder puls oder carves oder glides").
    val showGlides = colorMode == ColorMode.GLIDES
    // Startversuche: die Anlaeufe, aus denen KEIN Lauf wurde. Standardmaessig an; die Linien holt
    // ein eigener Endpunkt, und zwar erst wenn der Schalter das erste Mal an ist.
    var showAttempts by remember(s.id) { mutableStateOf(SessionViewPrefs.zeigeVersuche(ctxPrefs)) }
    var attempts by remember(s.id) { mutableStateOf<List<AttemptLine>?>(null) }
    LaunchedEffect(s.id, showAttempts) {
        // Am Brett auch ohne den Schalter: dort sind die Versuche auswaehlbar (Lage-Ansicht, Web)
        if ((showAttempts || s.placement == "board") && attempts == null) {
            attempts = try { Api.sessionAttempts(s.id) } catch (_: Exception) { emptyList() }
        }
    }
    // Jede Aenderung merken — sie gilt dann auch fuer die naechste Session.
    LaunchedEffect(colorMode, win, showPumps, showAttempts) {
        // Wind (ohne Pump-Zahlen) merkt nichts: der Rueckfall von Pump-Faerbung auf Tempo soll die
        // naechste Pumpfoil-Session nicht verstellen (wie im Web).
        if (s.sportProfil?.pumpzahlen != false)
            SessionViewPrefs.merke(ctxPrefs, colorMode, win, showPumps, showAttempts)
    }
    // Anzeige-Profil der Sportart (19.10.2026). Ohne Profil oder bei Pumpfoil alles wie bisher.
    // Wind: ganze Fahrt grau unter den Laeufen (umschaltbar, nicht gemerkt), Gesamtstrecke + Dauer
    // vorn, keine Pump-Zahlen.
    // Ski/Snowboard alpin (Gruppe schnee, Web istSchnee 05.12.2026): Abfahrten, Lifte und Schwuenge statt Foil-/Pump-Zahlen in
    // Kacheln, Lauf-Tabelle und Carve-Legende. Ohne Profil (alter Cache-Eintrag) aus der Sportarten-Liste.
    val istSchnee = (s.sportProfil?.gruppe ?: Sportarten.gruppe(s.sportClass)) == "schnee"
    val istTour = s.sportClass == "ski_touring"
    // Seilspringen (Web istSeil, 26.12.2026): auf der Stelle — Serien mit Spruengen statt Karte, Strecke, Tempo und Abspielen.
    val istSeil = s.sportClass == "jump_rope"
    val pumpzahlen = s.sportProfil?.pumpzahlen != false && !istSchnee
    val karteGanzMoeglich = s.sportProfil?.karte == "ganz"
    val hauptGesamt = s.sportProfil?.hauptzahl == "gesamt"
    // Sportart ohne On-Foil-Fahren (25.10.2026, wie PWA): keine „on foil"-Begriffe, kein Foil-Anteil.
    val ohneFoil = s.sportProfil?.foil == false || istSchnee
    var ganzeFahrt by remember(s.id) { mutableStateOf(true) }
    val zeigeGanz = karteGanzMoeglich && ganzeFahrt
    // Tempo-Faerbung (km/h): bisher fest 8-25, Wind 10-40 aus dem Profil.
    val tempoSkala = s.sportProfil?.tempoSkala?.takeIf { it.size == 2 && it[1] > it[0] }?.let { it[0] to it[1] } ?: (8.0 to 25.0)
    var selectedRun by remember(s.id) { mutableStateOf<Int?>(null) }   // ausgewählter Lauf -> nur dieser farbig
    LaunchedEffect(selectedRun) { onRunSelected(selectedRun) }   // hoch melden -> Teilen-Vorauswahl (#37)
    // Aus einer Sprint-Bestenliste (Web f8927f95/587a99d7, 11.11.2026): Lauf ueber die ZEIT bestimmen — Mitte des Fensters in
    // [t_start_session_ms, t_end_session_ms] —, denn die Laufnummern unterscheiden sich zwischen den normalen Laeufen und
    // einem Empfindlichkeits-Preset des Besitzers.
    // Schluessel bewusst schmal: SessionDetail per equals zu vergleichen hiesse, die ganze Spur bei jeder Recomposition zu vergleichen.
    // Event-Kategorie (Web 67651cf0, 16.11.2026): anklickbare Kennzeichen „<Event> · <Kategorie>" in Sessions, die fuer ein Event
    // zaehlen. null = nie angefasst (dann gilt die Kennzahl aus der Bestenliste), "" = bewusst keine.
    var eventKat by remember(s.id) { mutableStateOf<String?>(null) }
    var perfWahl by remember(s.id) { mutableStateOf<String?>(null) }   // im Abschnitt Performance angetippte Kategorie
    val karteInsBild = remember { BringIntoViewRequester() }
    val kzWahl = (eventKat ?: sprintKennzahl)?.takeIf { it.isNotEmpty() }
    val sprintLauf = remember(s.id, s.dataVersion, s.analysis?.sprints, kzWahl) { sprintLaufFuer(s, kzWahl) }
    // Lauf vorauswaehlen (Bestenlisten-Zeile mit run_idx), einmal je Session.
    var laufAngewandt by remember(s.id) { mutableStateOf(false) }
    LaunchedEffect(s.id, sprintLauf, startLauf) {
        if (laufAngewandt) return@LaunchedEffect
        val n = s.analysis?.segments?.size ?: 0
        val i = sprintLauf?.lauf ?: startLauf
        if (i != null && i in 0 until n) { selectedRun = i; laufAngewandt = true }
    }
    // Kategorie gewaehlt und kein Lauf ausgewaehlt: den Lauf mit dem besten Stueck vorauswaehlen (Web).
    LaunchedEffect(eventKat) {
        if (!eventKat.isNullOrEmpty() && selectedRun == null) sprintLauf?.let { selectedRun = it.lauf }
    }
    // Hervorhebung fuer den GEWAEHLTEN Lauf (Web sprintHL): sein eigenes Fenster der Kategorie (laeufe_fenster, Zuordnung
    // ueber die Zeit), sonst — alte Auswertung ohne Fenster je Lauf — nur das beste Fenster, wenn es in diesem Lauf liegt.
    val sprintHL = remember(kzWahl, sprintLauf, selectedRun, s.id, s.dataVersion) {
        sprintFensterImLauf(s, kzWahl, selectedRun) ?: sprintLauf?.takeIf { selectedRun == it.lauf }
    }
    // Sprint-Ebene „1 min" / „100 m" (Web 982f492c/cae0d4c8, 17.11.2026, Wunsch aus der Community): ein/aus wie die Pumps,
    // unabhaengig von der Faerbung, immer nur eine Kategorie, nicht gemerkt. Zeigt je Lauf das beste Fenster der Kategorie
    // (weisses Band unter der Spur + Endpunkte), mit gewaehltem Lauf nur dessen Fenster samt Schild mit dem Wert. Die
    // Event-Kennzeichen bleiben davon unberuehrt.
    var sprintEbene by remember(s.id) { mutableStateOf("") }
    // Nur Pumpfoil und Foil Scoot (Web, 17.11.2026; ohne Sportart = Pumpfoil) — sonst keine Schalter und nichts gezeichnet.
    val sprintSport = true   // Fliegende Sprints bei allen Sportarten (Web, 02.12.2026)
    val sprintJeLauf = remember(s.id, s.dataVersion, s.analysis?.sprints, sprintSport) {
        if (!sprintSport) emptyMap()
        else listOf("sprint_60s", "sprint_100m").associateWith { sprintFensterJeLauf(s, it) }
    }
    val sprintEbeneDaten = sprintJeLauf[sprintEbene]
    // Aus einer Sprint-Bestenliste: Glides-Faerbung aus (Web ad4dbfe3) — sonst ist der Track grau und vom gewerteten
    // Abschnitt bleibt nur der Rand. Einmal je Session, danach darf man zurueckschalten.
    var sprintFarbeAngewandt by remember(s.id) { mutableStateOf(false) }
    LaunchedEffect(s.id, sprintLauf) {
        if (sprintLauf == null || sprintFarbeAngewandt) return@LaunchedEffect
        sprintFarbeAngewandt = true
        if (colorMode == ColorMode.GLIDES) colorMode = ColorMode.SPEED
    }
    var weightKg by remember { mutableStateOf(0.0) }
    var caption by remember(s.id) { mutableStateOf(s.caption ?: "") }
    var allFoils by remember(s.id) { mutableStateOf<List<Foil>>(emptyList()) }
    var mineIds by remember(s.id) { mutableStateOf<Set<Int>>(emptySet()) }
    // Restliches Setup: Katalog/Listen fuer die Auswahlfelder. Mast und Shim sind reine Werte aus
    // den Einstellungen des Nutzers (my_masts/my_shims) — ohne eigene Werte kein Auswahlfeld,
    // genau wie in der PWA (FoilSelect.tsx).
    var allStabs by remember(s.id) { mutableStateOf<List<StabBrief>>(emptyList()) }
    var myStabIds by remember(s.id) { mutableStateOf<Set<Int>>(emptySet()) }
    var myMasts by remember(s.id) { mutableStateOf<List<Int>>(emptyList()) }
    var myShims by remember(s.id) { mutableStateOf<List<Double>>(emptyList()) }
    var myBoards by remember(s.id) { mutableStateOf<List<BoardBrief>>(emptyList()) }
    LaunchedEffect(Unit) {
        // Fahrergewicht fuer die Leistungsrechnung: das des BESITZERS der Session hat Vorrang.
        // Sonst rechnet man die Session eines anderen mit seinem eigenen Gewicht — die Leistung
        // haengt quadratisch davon ab und war damit einfach falsch (Meldung 27.08.). Erst wenn der
        // Server das Feld nicht liefert (alte Version) oder der Besitzer kein Gewicht hinterlegt
        // hat, das eigene Profil.
        val einst = try { Api.settings() } catch (_: Exception) { null }
        weightKg = FoilPhysics.gewichtFuer(s, einst?.get("weight_kg")?.jsonPrimitive?.doubleOrNull ?: 0.0)
        skalaAuto = einst?.get("speed_auto")?.jsonPrimitive?.booleanOrNull != false
        val smin = einst?.get("speed_min")?.jsonPrimitive?.doubleOrNull; val smax = einst?.get("speed_max")?.jsonPrimitive?.doubleOrNull
        if (smin != null && smax != null && smax > smin) skalaHand = smin to smax
        if (s.owned) {
            try {
                val st = Api.settings()
                mineIds = st["my_foils"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull }?.toSet() ?: emptySet()
                myStabIds = st["my_stabs"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull }?.toSet() ?: emptySet()
                myMasts = st["my_masts"]?.jsonArray?.mapNotNull { it.jsonPrimitive.intOrNull } ?: emptyList()
                myShims = st["my_shims"]?.jsonArray?.mapNotNull { it.jsonPrimitive.doubleOrNull } ?: emptyList()
                allFoils = Api.foils()
                allStabs = try { Api.stabs() } catch (_: Exception) { emptyList() }
                myBoards = try { Api.boards() } catch (_: Exception) { emptyList() }
            } catch (_: Exception) {}
        }
    }
    Column(
        Modifier.verticalScroll(rememberScrollState()),
        // 8 dp, nicht 12: die Seite besteht ueberwiegend aus kurzen Zeilen (Ort, Zeit, Knopfzeilen),
        // da wirkte der groessere Abstand zusammen mit den Antippflaechen wie Leerraum (Jan, 17.09.).
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        // Eigene Session laedt noch hoch -> dieselbe Karte wie in Home/Sessions statt einer
        // eigenen Notiz (Jan, 01.09.). Verschwindet von selbst, sobald der Upload durch ist.
        if (s.owned && (s.status == "recording" || s.status == "live")) {
            SessionUploadCard(s.id, onFertig = onReload)
        }
        // Nur-GPS-Auswertung: OHNE diesen Satz sucht man die fehlenden Pumps in der Erkennung,
        // obwohl gar keine (brauchbaren) Beschleunigungsdaten in der Aufnahme sind. Stand bisher
        // nur in der PWA. Zwei Faelle: gar kein Accel — oder zu niedrig getaktet (FR55 & Co.).
        val mdet = s.analysis?.metrics
        // Eingefrorene Ortung: das Geraet hat dieselbe Position wiederholt statt neu zu messen.
        // Ohne diesen Hinweis steht der Nutzer vor „0 Laeufe, 0,0 km/h" und haelt die App fuer
        // kaputt — genau so am 03.09. gemeldet.
        //
        // NUR wenn wirklich keine Laeufe herauskamen (18.09.2026). Der Satz behauptet woertlich
        // „no distance, no speed and no runs"; bei einer Session MIT Laeufen ist er falsch, und
        // genau so gemeldet. `gps_frozen_share` rechnet naemlich ueber die GANZE Aufnahme samt
        // Pausen — beim Melder lagen 2527 von 2909 wiederholten Fixes in den Pausen, er foilte
        // 671 s von 6255 s. Wer viel steht, reisst die 60-%-Schwelle, obwohl die Ortung waehrend
        // der Fahrt sauber arbeitet (56 markierte Sessions, 44 davon mit Laeufen, 18 Nutzer).
        val zeigeEingefroren = mdet?.gpsFrozen == true && s.analysis?.segments.orEmpty().isEmpty()
        if (zeigeEingefroren && s.status != "live") {
            Card(
                Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.tertiaryContainer),
            ) {
                Text(I18n.t("sd.gpsFrozen"), Modifier.padding(12.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onTertiaryContainer)
            }
            Spacer(Modifier.height(8.dp))
        }
        // Teilen-Link nach dem Zusammenfuehren (PWA 03b0b7da) — ueber der Brett-Frage, weil er sich
        // auf die eben ausgeloeste Aktion bezieht. Keine Warnung: es ist nichts kaputt.
        MergeLinkHinweis(s.id)
        // Handy am Brett? — nur wenn die Erkennung anschlaegt (s. LageAnsicht.kt).
        BrettFrage(s, onReload)
        // Am Brett KEIN Hinweis (Jan, 03.10.2026: „einfach ganz weg bei Phone on Board") — dort ist
        // die GPS-Erkennung gewollt; „nur ~47 Hz, braucht 15 Hz" stand so bei einem Nutzer am 07.10.
        if (mdet?.detection == "gps_only" && !istSeil && mdet.modelSkipped != "board" && !zeigeEingefroren && s.status != "live") {
            val hzEff = mdet.accelHzEffective
            // Sensor pausiert (Rate ok, aber zu wenig Foil-Zeit abgedeckt) — wie PWA lowCoverageWarning.
            val abd = mdet.accelAbdeckung
            val abdHz = abd?.hz
            val abdAnteil = abd?.anteil
            val warnText = if (abdHz != null && abdAnteil != null && abdAnteil < 0.9)
                I18n.t("sd.lowCoverageWarning").replace("{hz}", Math.round(abdHz).toString())
                    .replace("{pct}", Math.round(abdAnteil * 100).toString())
            else if (hzEff != null && hzEff > 0)
                I18n.t("sd.lowRateWarning").replace("{hz}", Math.round(hzEff).toString())
            else I18n.t("sd.gpsWarning")
            Card(
                Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.tertiaryContainer),
            ) {
                Text(warnText, Modifier.padding(12.dp), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onTertiaryContainer)
            }
        }
        // Vor/Zurück zu Nachbar-Sessions (wie Web): deaktiviert, wenn es keine gibt.
        neighbors?.let { nb ->
            if (nb.older != null || nb.newer != null) {
                Kompakt {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        TextButton(onClick = { nb.older?.let(onOpenSession) }, enabled = nb.older != null) { Text(I18n.t("sd.older")) }
                        TextButton(onClick = { nb.newer?.let(onOpenSession) }, enabled = nb.newer != null) { Text(I18n.t("sd.newer")) }
                    }
                }
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            // Wie im Web auch auf der eigenen Session: der Tipp fuehrt dann auf die eigene Profilseite.
            AvatarCircle(name = s.ownerName, avatarUrl = s.ownerAvatarUrl, size = 44.dp, userId = s.ownerId)
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                // „Uhrzeit verbergen" des Besitzers: nur das Datum (die Zeiten stehen auf 12:00 geschoben).
                Text(if (s.zeitVerborgen) (shortDateFull(s.startedAt, s.tz) ?: prettyDate(s.startedAt, s.tz)) else prettyDate(s.startedAt, s.tz),
                    style = MaterialTheme.typography.headlineSmall)
                if (!s.owned && !s.ownerName.isNullOrBlank()) {
                    Text(s.ownerName, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)
                }
            }
            // Eigene Session: das Herz zeigt, wer geliked hat, statt sich selbst zu liken (Web 689317cdf, 19.12.2026 —
            // vorher eigener „Wer?"-Knopf daneben, zu versteckt). Fremde Sessions: Herz = liken, nur die Zahl.
            var likerOffen by remember(s.id) { mutableStateOf(false) }
            FilledTonalButton(
                onClick = {
                    if (s.owned) {
                        if (likeCount > 0) likerOffen = true
                        return@FilledTonalButton
                    }
                    val prev = liked; liked = !liked; likeCount += if (liked) 1 else -1
                    scope.launch {
                        try { val st = Api.toggleLike(s.id); liked = st.liked; likeCount = st.like_count }
                        catch (_: Exception) { liked = prev; likeCount += if (liked) 1 else -1 }
                    }
                },
                colors = ButtonDefaults.filledTonalButtonColors(
                    containerColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.12f),
                    contentColor = MaterialTheme.colorScheme.primary,
                ),
            ) {
                // Herz rosa im „geliked"-Zustand (wie Web), sonst Marken-Cyan.
                Icon(if (liked) Icons.Filled.Favorite else Icons.Filled.FavoriteBorder, contentDescription = "Like",
                    tint = if (liked) Color(0xFFF43F5E) else MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(6.dp))
                Text("$likeCount")
            }
            // Nur der Inhaber sieht, wer geliked hat (Web LikerListe); laedt erst beim Oeffnen.
            if (s.owned && likerOffen) LikerListe(s.id, likeCount) { likerOffen = false }
            // Kommentar-Zahl neben dem Herz (Web SocialBar): Tipp oeffnet den Faden (im Web: Sprung zum Abschnitt unten).
            if (social && !s.commentsOff) {
                Spacer(Modifier.width(6.dp))
                FilledTonalButton(onClick = onKommentare,
                    colors = ButtonDefaults.filledTonalButtonColors(
                        containerColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.12f),
                        contentColor = MaterialTheme.colorScheme.primary,
                    ),
                ) {
                    Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = I18n.t("comments.title"))
                    Spacer(Modifier.width(6.dp))
                    Text("${s.commentCount}")
                }
            }
        }
        // Ort, Gewaesser, Zeit, Uhr und Bildtext gehoeren zusammen und stehen deshalb in einem
        // eigenen Block mit 2 dp Abstand — als einzelne Kinder der Seiten-Column lagen 8 dp
        // zwischen jeder Textzeile, was oben wie eine halbe leere Seite wirkte (Jan, 17.09.).
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            // Alles in derselben normalen Schriftgroesse (Jan, 07.10.2026); Zeit + Uhr in EINER Zeile,
            // solange es passt (FlowRow bricht sonst um), der Bildtext fett und nur, wenn es einen gibt.
            val normal = MaterialTheme.typography.bodyLarge
            // Sportart-Badge ganz oben, fuer alle (Jan, 20.10.2026: „auch den owner dann halt doppelt"),
            // orange wie in der PWA; nur wenn die Session nicht Pumpfoil ist oder offen.
            val sportBadge = if (s.needsClassification) I18n.t("cls.needsBadge")
                else if (isClassified(s.sportClass, s.dataQuality)) I18n.t(classLabelKey(s.sportClass, s.dataQuality)) else null
            sportBadge?.let {
                Surface(color = Color(0xFFF59E0B).copy(alpha = 0.18f), shape = RoundedCornerShape(4.dp)) {
                    Text(it, Modifier.padding(horizontal = 8.dp, vertical = 2.dp), style = normal, color = Color(0xFFD97706))
                }
            }
            s.placeName?.takeIf { it.isNotBlank() }?.let {
                Text(it, style = normal, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            s.placeWater?.takeIf { it.isNotBlank() && it != s.placeName }?.let {
                Text(it, style = normal, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                // Start–End-Zeit + Dauer (wie Web); End-Zeit kommt vom Server (ggf. aus letztem GPS abgeleitet).
                val sMs = epochMs(s.startedAt); val eMs = epochMs(s.endedAt)
                if (sMs != null && eMs != null && eMs > sMs) {
                    val secs = ((eMs - sMs) / 1000).toInt()
                    val dur = if (secs >= 3600) "%d:%02d h".format(secs / 3600, (secs % 3600) / 60)
                              else "%d:%02d min".format(secs / 60, secs % 60)
                    val oc = I18n.t("sessions.oclock").let { if (it.isBlank()) "" else " $it" }
                    // Bei „Uhrzeit verbergen" nur die Dauer (Web SessionDetail, 17.11.2026).
                    Text(if (s.zeitVerborgen) "${I18n.t("sd.duration")} $dur"
                         else "${hhmmLoc(s.startedAt, s.tz)} – ${hhmmLoc(s.endedAt, s.tz)}$oc · ${I18n.t("sd.duration")} $dur",
                        style = normal, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                // Uhr-Badge: mit welcher Uhr aufgenommen — dasselbe Abzeichen wie auf den Karten, hier
                // in normaler Groesse.
                s.deviceLabel?.takeIf { it.isNotBlank() }?.let { GeraeteAbzeichen(it, s.placement, schrift = normal) }
            }
            if (caption.isNotBlank()) Text(caption, style = normal, fontWeight = FontWeight.Bold)
        }
        // Medien (Videos + Fotos): Besitzer kann Fotos hochladen + YouTube-Videos verlinken
        // (mehrere, wie PWA). Tippen -> Vollbild/Video.
        var photos by remember(s.id) { mutableStateOf<List<SessionPhoto>>(emptyList()) }
        var videos by remember(s.id) { mutableStateOf<List<SessionVideo>>(emptyList()) }
        var lightboxIdx by remember(s.id) { mutableStateOf<Int?>(null) }
        val ctx = LocalContext.current
        suspend fun reloadPhotos() { photos = try { Api.sessionPhotos(s.id) } catch (_: Exception) { emptyList() } }
        suspend fun reloadVideos() {
            videos = try { Api.sessionVideos(s.id) } catch (_: Exception) {
                // Fallback (alter Server): Legacy-Feld als Einzelvideo zeigen.
                s.youtubeUrl?.let { listOf(SessionVideo(0, it)) } ?: emptyList()
            }
        }
        // Gesperrte Medien: Hinweis statt stillem Verschwinden (Jan, 12.11.2026; Web SessionDetail)
        var gesperrteMedien by remember(s.id) { mutableStateOf(0) }
        LaunchedEffect(s.id) {
            reloadPhotos(); reloadVideos()
            gesperrteMedien = try { Api.sessionVotes(s.id).blocked_media } catch (_: Exception) { 0 }
        }
        val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
            if (uri != null) scope.launch {
                val bytes = withContext(Dispatchers.IO) {
                    ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() }?.let { downscaleJpeg(it) }
                }
                if (bytes != null) { try { Api.uploadSessionPhoto(s.id, bytes); reloadPhotos() } catch (_: Exception) {} }
            }
        }
        // Zustand des „Video verlinken"-Dialogs: steht hier oben, weil der Knopf dazu jetzt in
        // der gemeinsamen Knopfzeile sitzt, der Dialog selbst aber weiter unten gezeigt wird.
        var videoDialog by remember(s.id) { mutableStateOf(false) }
        var videoUrl by remember(s.id) { mutableStateOf("") }
        var videoErr by remember(s.id) { mutableStateOf<String?>(null) }
        // Setup dieser Session: Foil, Stab, Mastlaenge, Shim, Board — OHNE Labels, alles in EINER
        // umbrechenden Zeile. Die Label-Spalte darueber brauchte viel zu viel Platz (Jan, 29.07.);
        // dieselbe Form hat die iOS-App und die PWA (FoilSelect.tsx). Ein Feld erscheint nur, wenn
        // dafuer ueberhaupt ein Wert gesetzt ist (explizit fuer die Session ODER als Profil-Standard)
        // — der Platzhalter „Standard verwenden" faellt damit weg. Wer eine Kategorie ganz ohne Wert
        // fuellen will, setzt zuerst den Standard im Profil.
        // Foil + Setup + Gewicht als EINE kompakte Zeile, Aendern im Popup (Jan, 07.10.2026;
        // SetupBearbeiten.kt). Fuer alle sichtbar, der Stift nur beim Besitzer.
        var setupDialog by remember(s.id) { mutableStateOf(false) }
        SetupZeile(s, kannBearbeiten = s.owned) { setupDialog = true }
        if (setupDialog) {
            SetupBearbeitenDialog(
                s, foils = allFoils, meineFoils = mineIds, stabs = allStabs, meineStabs = myStabIds,
                masten = myMasts, shims = myShims, boards = myBoards,
                caption = caption, onCaption = { caption = it },
                onDismiss = { setupDialog = false }, onGespeichert = { onReload() },
            )
        }
        if (s.owned) {
            Kompakt {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    OutlinedButton(onClick = {
                        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    }) { Text(I18n.t("sd.addPhoto")) }
                    OutlinedButton(onClick = { videoUrl = ""; videoErr = null; videoDialog = true }) {
                        Text(I18n.t("meta.linkVideo"))
                    }
                }
            }
        }

        // Sportart-Klassifikation (docs/sport-classification.md): der Besitzer ordnet selbst zu,
        // Fremde können nur bitten. Der amber Kasten erscheint, solange eine Bitte offen ist.
        if (s.owned) ClassificationNotice(s, scope, onReload)
        if (s.owned && s.windVorschlag != null) WindHinweis(s, scope, onReload)
        // Zu spaet fuers Performance-Board eingegangen (Web PerfFristHinweis, 22.12.2026) — nur der Besitzer, ohne Admin-Knopf
        if (s.owned && s.perfFrist == "zu_spaet") {
            val gelb = androidx.compose.ui.graphics.Color(0xFFF59E0B)
            Text(I18n.t("sd.perfZuSpaet").replace("{n}", "14"), style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)
                    .background(gelb.copy(alpha = 0.10f), androidx.compose.foundation.shape.RoundedCornerShape(12.dp))
                    .border(1.dp, gelb.copy(alpha = 0.4f), androidx.compose.foundation.shape.RoundedCornerShape(12.dp)).padding(12.dp))
        }

        if (gesperrteMedien > 0) {
            Text(I18n.t("sd.blockedMedia").replace("{n}", "$gesperrteMedien"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        // Festes 2-spaltiges Grid: Videos (falls verlinkt) + Fotos, alle Kacheln gleich groß (16:9).
        val shownVideos = videos.filter { youtubeId(it.youtubeUrl) != null }
        val total = shownVideos.size + photos.size
        if (total > 0) {
            val ctxYt = LocalContext.current
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                var row = 0
                while (row * 2 < total) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        for (col in 0 until 2) {
                            val idx = row * 2 + col
                            if (idx >= total) { Spacer(Modifier.weight(1f)); continue }
                            Box(Modifier.weight(1f).aspectRatio(16f / 9f).clip(RoundedCornerShape(12.dp))) {
                                if (idx < shownVideos.size) {
                                    val v = shownVideos[idx]
                                    AsyncImage(
                                        model = "${Api.BASE}/api/public/video-thumb/${youtubeId(v.youtubeUrl)}",
                                        contentDescription = "YouTube", contentScale = ContentScale.Crop,
                                        modifier = Modifier.fillMaxSize().clickable {
                                            ctxYt.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(v.youtubeUrl)))
                                        },
                                    )
                                    Icon(Icons.Filled.PlayCircle, contentDescription = null,
                                        modifier = Modifier.align(Alignment.Center).size(48.dp), tint = Color.White)
                                    if (s.owned && v.id > 0) {
                                        Icon(Icons.Filled.Close, contentDescription = I18n.t("common.delete"), tint = Color.White,
                                            modifier = Modifier.align(Alignment.TopEnd).padding(6.dp).size(24.dp)
                                                .background(Color.Black.copy(alpha = 0.5f), CircleShape)
                                                .clickable { scope.launch { try { Api.deleteSessionVideo(s.id, v.id); reloadVideos() } catch (_: Exception) {} } }
                                                .padding(3.dp))
                                    }
                                } else {
                                    val p = photos[idx - shownVideos.size]
                                    AsyncImage(
                                        model = Api.mediaUrl(p.url), contentDescription = null, contentScale = ContentScale.Crop,
                                        modifier = Modifier.fillMaxSize().clickable { lightboxIdx = photos.indexOf(p) },
                                    )
                                    if (s.owned) {
                                        Icon(Icons.Filled.Close, contentDescription = I18n.t("common.delete"), tint = Color.White,
                                            modifier = Modifier.align(Alignment.TopEnd).padding(6.dp).size(24.dp)
                                                .background(Color.Black.copy(alpha = 0.5f), CircleShape)
                                                .clickable { scope.launch { try { Api.deleteSessionPhoto(s.id, p.id); reloadPhotos() } catch (_: Exception) {} } }
                                                .padding(3.dp))
                                    }
                                }
                            }
                        }
                    }
                    row++
                }
            }
        }
        // Vollbild-Lightbox: tippen schließt; bei mehreren Fotos horizontal wischen.
        lightboxIdx?.let { startIdx ->
            PhotoLightbox(photos, startIdx, onClose = { lightboxIdx = null })
        }
        if (s.owned) {
            if (videoDialog) {
                AlertDialog(
                    onDismissRequest = { videoDialog = false },
                    title = { Text(I18n.t("meta.linkVideo")) },
                    text = {
                        Column {
                            OutlinedTextField(
                                value = videoUrl, onValueChange = { videoUrl = it },
                                placeholder = { Text(I18n.t("meta.youtubePlaceholder")) },
                                singleLine = true, modifier = Modifier.fillMaxWidth(),
                            )
                            videoErr?.let {
                                Spacer(Modifier.height(6.dp))
                                Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    },
                    confirmButton = {
                        TextButton(onClick = {
                            val u = videoUrl.trim()
                            if (u.isBlank()) { videoDialog = false; return@TextButton }
                            scope.launch {
                                try { Api.addSessionVideo(s.id, u); reloadVideos(); videoDialog = false }
                                catch (_: Exception) { videoErr = I18n.t("meta.errYoutube") }
                            }
                        }) { Text(I18n.t("common.save")) }
                    },
                    dismissButton = { TextButton(onClick = { videoDialog = false }) { Text(I18n.t("common.cancel")) } },
                )
            }
        }

        val a = s.analysis
        // EINMAL geparst und hochgezogen: die Karte weiter unten braucht den Track, die Lauf-Tabelle
        // braucht daraus den Puls je Punkt. Vorher lag `track` in dem `let`-Block der Karte und war
        // fuer die Tabelle nicht sichtbar. `remember` steht bewusst UNBEDINGT (nicht im `let`), damit
        // die Composition-Struktur stabil bleibt, wenn eine Session noch keinen Track hat.
        val trackForRuns = remember(a?.trackGeojson) { a?.trackGeojson?.let { parseTrack(it) } }
        // Echte Session-ms je Trackpunkt (wie die PWA, 14.10.2026) — nur fuer die Pulsabfall-Spalten
        // der Lauf-Tabelle: Auto-Pausen lassen Punkte aus, „Index + 60" ist dann nicht 60 s.
        // Genommen nur, wenn die Anzahl zur Spur passt; sonst null und die Spalten fehlen.
        var trackZeiten by remember(s.id) { mutableStateOf<List<Long>?>(null) }
        LaunchedEffect(s.id, a?.trackGeojson) {
            trackZeiten = if (a?.trackGeojson == null) null
                else try { Api.sessionTrackTimes(s.id) } catch (_: Exception) { null }
        }
        val zeitenFuerLaeufe = trackZeiten?.takeIf { it.size == (trackForRuns?.points?.size ?: -1) }
        // Track auf OSM-Karte (osmdroid): nur die Foiling-Läufe, gefärbt nach Modus (Speed/Puls/Pump),
        // optional Pump-Marker — wie im Web.
        // Aufnahme OHNE eine einzige Position: sagen, was passiert ist, statt nichts zu zeigen.
        // Am 07.09.2026 nachgezaehlt: 199 solche Sessions bei 82 Nutzern, und 11 Nutzer haben
        // AUSSCHLIESSLICH solche — sechs davon nach einem einzigen Versuch. Fuer die entscheidet
        // genau diese Seite, ob sie es nochmal probieren. Gleiche Anzeige wie in PWA und iOS.
        if (a != null && !istSeil && (trackForRuns?.points?.size ?: 0) == 0) {
            Card(
                Modifier.fillMaxWidth().padding(vertical = 8.dp),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.tertiaryContainer),
            ) {
                Column(Modifier.padding(14.dp)) {
                    Text(I18n.t("sd.noFix.title"), style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold)
                    Text(I18n.t("sd.noFix.text"), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        trackForRuns?.takeUnless { istSeil }?.let { track ->
            val segs = a?.segments.orEmpty()
            // Gewerteter Sprint-Abschnitt (s. sprintHL): die Spurpunkte im Fenster (±0,5 s, wie Web), Schild „100 m"/„60 s".
            val sprintIdx = remember(track, sprintHL, zeitenFuerLaeufe) {
                val hl = sprintHL ?: return@remember emptyList<Int>()
                val ms = indexZuSessionMs(track.points.size, segs, zeitenFuerLaeufe)
                track.points.indices.filter { val t = ms(it); t >= hl.a - 500 && t <= hl.b + 500 }
            }
            val sprintSchild = sprintHL?.let { if (it.kz == "sprint_60s") "60 s" else it.kz.removePrefix("sprint_").removeSuffix("m") + " m" }
            // Sprint-Ebene (s. sprintEbene): Spurpunkte je Fenster (±0,5 s wie oben), mit gewaehltem Lauf nur dessen Fenster.
            val ebeneIdx = remember(track, sprintEbeneDaten, selectedRun, zeitenFuerLaeufe) {
                val daten = sprintEbeneDaten ?: return@remember emptyList<List<Int>>()
                val ms = indexZuSessionMs(track.points.size, segs, zeitenFuerLaeufe)
                daten.filterKeys { selectedRun == null || it == selectedRun }.values.map { f ->
                    track.points.indices.filter { val t = ms(it); t >= f.a - 500 && t <= f.b + 500 }
                }.filter { it.size >= 2 }
            }
            val ebeneSchild = selectedRun?.let { sprintEbeneDaten?.get(it) }?.let { kennzahlWert(it.kz, it.wert) }
            // Spurindex -> Session-ms fuer Wellen-Fenster und Kurven (Surffoil), wie Web indexZuSessionMs.
            val idxMs = remember(track, segs, zeitenFuerLaeufe) { indexZuSessionMs(track.points.size, segs, zeitenFuerLaeufe) }
            // Karte auch OHNE erkannte Laeufe zeigen: die PWA macht das laengst (dort wird dann
            // die komplette Spur gezeichnet), Android und iOS blendeten sie ganz aus. Fuer wen das
            // wichtig ist: wer prueft, ob seine Uhr ueberhaupt ortet, sieht sonst NICHTS und haelt
            // die App fuer kaputt — genau so gemeldet am 04.09. („Karte sehe ich keine noch").
            if (track.points.size >= 2) {
                val hasHr = remember(track) { track.hr.any { it != null && it > 0 } }
                val hasPump = remember(track) { track.pumpHz.any { it != null } }
                val hrRange = remember(track) {
                    val vs = track.hr.filterNotNull().filter { it > 0 }
                    (vs.minOrNull() ?: 0) to (vs.maxOrNull() ?: 1)
                }
                val pumpRange = remember(track) {
                    val vs = track.pumpHz.filterNotNull()
                    (vs.minOrNull() ?: 0.0) to (vs.maxOrNull() ?: 1.0)
                }
                // Der gemerkte Farbmodus kann in DIESER Session fehlen (Puls ohne Gurt, Carves
                // ohne Accel) — dann gibt es weder Chip noch Farben, die Karte waere grau.
                // Zurueck auf Speed, und zwar gemerkt (der Effekt unten schreibt mit); die PWA
                // macht es genauso.
                // SUP: keine Gleitphasen (Pumpfoil-Begriff, Jan 20.10.2026)
                val gleitMoeglich = pumpzahlen && s.sportClass != "sup_paddle" && segs.any { it.glides.isNotEmpty() }
                val optimal = remember(s.foil, weightKg) { optimalKmh(s.foil, weightKg) }
                val skala = if (skalaAuto) remember(track, segs, selectedRun, win) { autoTempoSkala(track, segs, selectedRun, win) } ?: tempoSkala
                            else skalaHand ?: tempoSkala
                val wiedergabe = remember(track, segs, selectedRun, versuchSel, zeitenFuerLaeufe) {
                    val n = track.points.size
                    val v = versuchSel?.let { attempts?.getOrNull(it) }
                    val g = selectedRun?.let { segs.getOrNull(it) }
                    val liste = when {
                        g != null -> (g.iStart..minOf(g.iEnd, n - 1)).toList()
                        v != null -> (0 until n).filter { idxMs(it) >= v.tStartMs - 20000 && idxMs(it) <= v.tStartMs + v.durationS * 1000 + 20000 }
                        segs.isNotEmpty() -> segs.zeitfolge().flatMap { k -> (segs[k].iStart..minOf(segs[k].iEnd, n - 1)).toList() }
                            .let { l -> if (segs.any { it.istAufstieg }) l.distinct().sorted() else l }   // Aufstieg und Abfahrt teilen sich am Gipfel Punkte
                        else -> (0 until n).toList()
                    }
                    Wiedergabe(liste.toIntArray(), DoubleArray(liste.size) { idxMs(liste[it]) }, track.points.map { GeoPoint(it.second, it.first) })
                }
                WiedergabeTakt(wiedergabe)
                LaunchedEffect(optimal, colorMode, weightKg) { if (colorMode == ColorMode.OPTIMAL && optimal == null && weightKg > 0) colorMode = ColorMode.SPEED }
                LaunchedEffect(hasHr, hasPump, hasCarves, gleitMoeglich, colorMode) {
                    if ((colorMode == ColorMode.HR && !hasHr) ||
                        (colorMode == ColorMode.PUMP && (!hasPump || !pumpzahlen)) ||
                        (colorMode == ColorMode.TURNS && !hasCarves) ||
                        (colorMode == ColorMode.GLIDES && !gleitMoeglich)) colorMode = ColorMode.SPEED
                }
                // Die Bedienzeilen ueber der Karte in EINEM Block mit engem Abstand: als
                // einzelne Kinder der Seiten-Column lagen 12 dp dazwischen, plus je 16 dp
                // unsichtbarer Antippflaeche ober- und unterhalb (siehe Kompakt).
                Kompakt {
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        // Farbmodus (Speed/Puls/Pump) + Marker-Umschalter in DERSELBEN Zeile (rechts).
                        val hatWellen = wellenFenster.isNotEmpty()
                        if (hasHr || hasPump || hasCarves || gleitMoeglich || hatWellen || optimal != null) {
                            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                FilterChip(selected = colorMode == ColorMode.SPEED, onClick = { colorMode = ColorMode.SPEED }, label = { Text(I18n.t("sd.colorSpeed")) }, colors = cyanChipColors())
                                if (hasHr) FilterChip(selected = colorMode == ColorMode.HR, onClick = { colorMode = ColorMode.HR }, label = { Text(I18n.t("sd.colorPuls")) }, colors = cyanChipColors())
                                if (optimal != null) FilterChip(selected = colorMode == ColorMode.OPTIMAL, onClick = { colorMode = ColorMode.OPTIMAL }, label = { Text(I18n.t("sd.colorOptimal")) }, colors = cyanChipColors())
                                if (hasPump && pumpzahlen) FilterChip(selected = colorMode == ColorMode.PUMP, onClick = { colorMode = ColorMode.PUMP }, label = { Text(I18n.t("sd.colorPump")) }, colors = cyanChipColors())
                                if (hasCarves) FilterChip(selected = colorMode == ColorMode.TURNS, onClick = { colorMode = ColorMode.TURNS }, label = { Text(if (istSchnee) I18n.t("sd.swTurns") else "Carves") }, colors = cyanChipColors())
                                if (gleitMoeglich) FilterChip(selected = colorMode == ColorMode.GLIDES, onClick = { colorMode = ColorMode.GLIDES }, label = { Text(I18n.t("sd.glides")) }, colors = cyanChipColors())
                                // Surffoil: auf der Welle magenta, Rauspumpen orange (Web b98a2783)
                                if (hatWellen) FilterChip(selected = colorMode == ColorMode.WELLE, onClick = { colorMode = ColorMode.WELLE }, label = { Text(I18n.t("sd.colorWave")) }, colors = cyanChipColors())
                            }
                        }
                        // Zweite Zeile: links die Glättung (nur im Speed-Modus), rechts die
                        // Startversuche. Jan, 02.09.: die obere Zeile ist waagerecht scrollbar, ein
                        // Schalter am Ende wäre dort halb versteckt. Diese Zeile scrollt NICHT, deshalb
                        // gibt es sie jetzt IMMER — sonst verschwände der Schalter in den anderen
                        // Farbmodi (Puls/Pump/Carves), wo es keine Glättung gibt.
                        // Glaettung: nur im Speed-Modus — bei Puls/Pump/Carves gibt es nichts zu
                        // glaetten (die PWA macht es genauso). Eigene Zeile, links.
                        // Glaettung (nur Speed, links) und die zwei Schalter (rechts) in EINER Zeile —
                        // vorher drei Zeilen (Jan, 07.10.2026: „Platz sparen"). FlowRow bricht nur um,
                        // wenn es wirklich nicht passt.
                        // Nur wenn es wirklich Pumps bzw. Schlaege zu zeichnen gibt (Web 44db57d8, 28.11.2026) — ohne
                        // Bewegungsdaten (GPS only) erkennen wir keine, der Schalter haette nichts geschaltet. Bedingung = das, was
                        // die Karte zeichnet (Schlaege bei SUP, sonst pump_idx der Laeufe).
                        val schlagSport = s.sportClass == "sup_paddle" || s.sportClass == "sup"
                        val zeigeMarker = if (schlagSport) !paddel?.schlagPkt.isNullOrEmpty()
                                          else pumpzahlen && segs.any { it.pumpIdx.isNotEmpty() }
                        // Ebenen-Schalter (Web faf3261c): nur, wenn es die Ebene gibt. Das Wellen-Band entfaellt im Farbmodus Welle.
                        val ebenenSchalter = buildList {
                            if ((wellePumpen?.linien.orEmpty().isNotEmpty() || wellenFenster.isNotEmpty()) && colorMode != ColorMode.WELLE)
                                add(Triple(I18n.t("sd.waves"), showWellen) { v: Boolean -> showWellen = v })
                            if (welleOzean?.kurvenListe.orEmpty().isNotEmpty())
                                add(Triple(I18n.t("sd.waveTurns"), showKurven) { v: Boolean -> showKurven = v })
                            if (manoever?.items.orEmpty().isNotEmpty())
                                add(Triple("${I18n.t("sd.tacks")}/${I18n.t("sd.jibes")}", showManoever) { v: Boolean -> showManoever = v })
                            if (paddel?.versuche.orEmpty().isNotEmpty())
                                add(Triple(I18n.t("sd.attempts"), showPaddel) { v: Boolean -> showPaddel = v })
                        }
                        // Startversuche nur anbieten, wenn es welche gibt (oder noch geladen wird).
                        // Bewusst NICHT an der Kachel-Zahl festmachen: die gilt nur fuer den ausgewerteten
                        // Bereich, Versuche vor dem Zuschnitt kommen dort nicht vor.
                        // Startversuche nur beim Pumpen — bei Wind (ohne Pump-Zahlen) kein Schalter, wie im Web.
                        val zeigeVersuchsSchalter = pumpzahlen && (attempts == null || attempts!!.isNotEmpty())
                        // Wind: Schalter „nur on-foil / ganze Fahrt" (Standard ganze Fahrt).
                        if (karteGanzMoeglich) {
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                FilterChip(selected = !ganzeFahrt, onClick = { ganzeFahrt = false }, label = { Text(I18n.t(if (ohneFoil) "sd.rides" else "sd.mapOnFoil")) }, colors = cyanChipColors())
                                FilterChip(selected = ganzeFahrt, onClick = { ganzeFahrt = true }, label = { Text(I18n.t("sd.mapWhole")) }, colors = cyanChipColors())
                            }
                        }
                        val ebenenKz = listOf("sprint_60s" to "1 min", "sprint_100m" to "100 m").filter { sprintJeLauf[it.first].orEmpty().isNotEmpty() }
                        if (colorMode == ColorMode.SPEED || colorMode == ColorMode.OPTIMAL || colorMode == ColorMode.GLIDES || zeigeMarker || zeigeVersuchsSchalter || ebenenKz.isNotEmpty() || ebenenSchalter.isNotEmpty()) {
                            FlowRow(
                                Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalArrangement = Arrangement.Center,
                            ) {
                                if (colorMode == ColorMode.SPEED || colorMode == ColorMode.OPTIMAL || colorMode == ColorMode.GLIDES) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        listOf(1, 3, 5).forEach { w ->
                                            FilterChip(selected = win == w, onClick = { win = w }, label = { Text("${w}s") },
                                                colors = cyanChipColors(), modifier = Modifier.padding(end = 6.dp))
                                        }
                                    }
                                }
                                // FlowRow statt Row: mit den Sprint-Schaltern passen nicht mehr alle in eine Zeile.
                                FlowRow(verticalArrangement = Arrangement.Center) {
                                    if (zeigeMarker) Row(verticalAlignment = Alignment.CenterVertically) {
                                        // SUP: dort sind es Paddelschlaege (Schlag-Erkennung), keine Pumps (20.10.2026).
                                        Text(I18n.t(if (schlagSport) "sd.strokes" else "sd.markerShort"), style = MaterialTheme.typography.bodyMedium,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Spacer(Modifier.width(4.dp))
                                        Switch(checked = showPumps, onCheckedChange = { showPumps = it })
                                        Spacer(Modifier.width(12.dp))
                                    }
                                    // Wellen / Kurven / Wenden-Halsen ein/aus wie die Pumps (gemerkt, s. SessionViewPrefs).
                                    ebenenSchalter.forEach { (label, an, setze) ->
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Text(label, style = MaterialTheme.typography.bodyMedium,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                                            Spacer(Modifier.width(4.dp))
                                            Switch(checked = an, onCheckedChange = setze)
                                            Spacer(Modifier.width(12.dp))
                                        }
                                    }
                                    // Sprint-Ebene (s. sprintEbene): je Kategorie ein Schalter wie bei den Pumps, an = fuchsia; nur eine
                                    // Kategorie zugleich, nur wenn die Session Werte je Lauf dafuer hat.
                                    ebenenKz.forEach { (kz, label) ->
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Text(label, style = MaterialTheme.typography.bodyMedium,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                                            Spacer(Modifier.width(4.dp))
                                            Switch(checked = sprintEbene == kz, onCheckedChange = { sprintEbene = if (it) kz else "" },
                                                colors = SwitchDefaults.colors(checkedTrackColor = SPRINT_HINWEIS))
                                            Spacer(Modifier.width(12.dp))
                                        }
                                    }
                                    if (zeigeVersuchsSchalter) Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(I18n.t("sd.showAttempts"), style = MaterialTheme.typography.bodyMedium,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Spacer(Modifier.width(4.dp))
                                        Switch(checked = showAttempts, onCheckedChange = { showAttempts = it })
                                    }
                                }
                            }
                        }
                    }
                }
                Card(Modifier.fillMaxWidth().bringIntoViewRequester(karteInsBild)) {
                    Box {
                        TrackMap(track, segs, colorMode, hrRange, pumpRange, showPumps && (pumpzahlen || s.sportClass == "sup"), showGlides && gleitMoeglich, win,
                        if (showAttempts && pumpzahlen) attempts.orEmpty() else emptyList(),
                            selectedRun, { selectedRun = if (selectedRun == it) null else it },
                            if (colorMode == ColorMode.TURNS) carve else null, carveGMax,
                            Modifier.fillMaxWidth().height(kartenHoehe()), ganzeFahrt = zeigeGanz, tempoSkala = skala, wiedergabe = wiedergabe, optimal = optimal, carveAlle = carve, carveSel = carveSel, manoever = manoever?.items.orEmpty(), sprints = if (showPaddel) paddel?.versuche?.map { it.linie }.orEmpty() else emptyList(), schlaege = (if (zeigeGanz) paddel?.schlagPkt else paddel?.versuche?.flatMap { it.schlagPkt }).orEmpty(), wellen = wellePumpen?.linien.orEmpty(), wellenFenster = wellenFenster, wellenKurven = welleOzean?.kurvenListe.orEmpty(), zeigeWellen = showWellen, zeigeKurven = showKurven, zeigeManoever = showManoever, idxMs = idxMs, sprintIdx = sprintIdx, sprintSchild = sprintSchild, ebeneIdx = ebeneIdx, ebeneSchild = ebeneSchild)
                        WiedergabeWerte(wiedergabe, track.speedsFor(win), track.hr, carve, istSchnee, Modifier.align(Alignment.TopEnd).padding(top = 48.dp, end = 6.dp))
                        // Vollbild-Karte (PWA-Paritaet: dort ein Knopf "Vollbild" ueber der Karte
                        // bzw. die Taste F). Hier ein Knopf IN der Kartenecke — dasselbe Muster,
                        // das die Vergleichskarte dieser App schon nutzt.
                        IconButton(
                            onClick = { mapFull = true },
                            modifier = Modifier.align(Alignment.TopEnd).padding(6.dp).size(34.dp)
                                .background(Color.Black.copy(alpha = 0.45f), CircleShape),
                        ) {
                            Icon(Icons.Filled.OpenInFull, contentDescription = I18n.t("sd.fullscreen"),
                                tint = Color.White, modifier = Modifier.size(17.dp))
                        }
                    }
                }
                if (mapFull) {
                    // Vollbild als Dialog: die Karte bleibt vollstaendig bedienbar (Lauf antippen,
                    // Farb-Modus wirkt weiter), nur ohne den uebrigen Seiteninhalt.
                    Dialog(onDismissRequest = { mapFull = false },
                           properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
                        // Bedienung UNTER der Karte, nicht darueber: sonst verdeckt sie das untere Ende der Spur
                        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
                        Box(Modifier.fillMaxWidth().weight(1f).clipToBounds()) {   // osmdroid malt sonst ueber den Rahmen
                            TrackMap(track, segs, colorMode, hrRange, pumpRange, showPumps && (pumpzahlen || s.sportClass == "sup"), showGlides && gleitMoeglich, win,
                                if (showAttempts && pumpzahlen) attempts.orEmpty() else emptyList(),
                                selectedRun, { selectedRun = if (selectedRun == it) null else it },
                                if (colorMode == ColorMode.TURNS) carve else null, carveGMax,
                                Modifier.fillMaxSize(), ganzeFahrt = zeigeGanz, tempoSkala = skala, wiedergabe = wiedergabe, optimal = optimal, carveAlle = carve, carveSel = carveSel, manoever = manoever?.items.orEmpty(), sprints = if (showPaddel) paddel?.versuche?.map { it.linie }.orEmpty() else emptyList(), schlaege = (if (zeigeGanz) paddel?.schlagPkt else paddel?.versuche?.flatMap { it.schlagPkt }).orEmpty(), wellen = wellePumpen?.linien.orEmpty(), wellenFenster = wellenFenster, wellenKurven = welleOzean?.kurvenListe.orEmpty(), zeigeWellen = showWellen, zeigeKurven = showKurven, zeigeManoever = showManoever, idxMs = idxMs, sprintIdx = sprintIdx, sprintSchild = sprintSchild, ebeneIdx = ebeneIdx, ebeneSchild = ebeneSchild)
                            WiedergabeWerte(wiedergabe, track.speedsFor(win), track.hr, carve, istSchnee, Modifier.align(Alignment.TopEnd).statusBarsPadding().padding(top = 64.dp, end = 12.dp))
                            IconButton(
                                onClick = { mapFull = false },
                                // Karte bleibt randlos, das X nicht — sonst liegt es unter der Statusleiste.
                                modifier = Modifier.align(Alignment.TopEnd).statusBarsPadding()
                                    .padding(12.dp).size(40.dp)
                                    .background(Color.Black.copy(alpha = 0.5f), CircleShape),
                            ) {
                                Icon(Icons.Filled.Close, contentDescription = I18n.t("sd.close"),
                                    tint = Color.White, modifier = Modifier.size(22.dp))
                            }
                        }
                        if (wiedergabe.liste.size >= 2) WiedergabeLeiste(wiedergabe, selectedRun != null,
                            Modifier.padding(horizontal = 12.dp, vertical = 8.dp).navigationBarsPadding())
                        }
                    }
                }
                // Lauf-Auswahl DIREKT unter der Karte — wie in der PWA (SessionDetail.tsx,
                // „1. Lauf-Auswahl direkt unter der Karte"). Gemeldet von Fahrer A am 17.09.2026: (Fall 2026-09-17-a)
                // „In der Android-App fehlen in der Session-Ansicht die Nummern für die einzelnen
                // Runs unter der Karte, was die Run-Auswahl immer in Gescrolle ausarten lässt,
                // weil sie nur über die Liste anwählbar sind." Der Umweg ueber die Karte selbst
                // half ihm nicht: „Dazu ist mein Display echt zu klein und ungenau. Besonders da
                // ich momentan immer an einer Wand entlang fahre und sich viel überlappt."
                //
                // FlowRow, nicht Row: bei 15 Laeufen (kommt vor, s. Fahrer B) liefe eine Zeile aus dem
                // Bild. Die Tabelle weiter unten bleibt, sie zeigt ja zusaetzlich die Werte.
                // Events, fuer die die Session zaehlt (Web 62429a12/67651cf0): je Kategorie mit Wert ein Kennzeichen (an/aus hebt das
                // Stueck des gewaehlten Laufs hervor), ohne Kategorie „Zaehlt fuer <Event> · n Laeufe"; Pfeil oeffnet das Event.
                if (!s.events.isNullOrEmpty()) {
                    // Wert + Lage im gewaehlten Lauf stehen im aktiven Kennzeichen (Web 67651cf0, kein zweites Kennzeichen).
                    val hlText = sprintHL?.let { hl ->
                        val ab = hl.a - (segs.getOrNull(hl.lauf)?.tStartSessionMs ?: hl.a)
                        val lage = if (ab > 0) " · +${(ab / 60000).toInt()}:" + ((Math.round(ab / 1000.0) % 60).toString().padStart(2, '0')) else ""
                        hl.kz to (kennzahlWert(hl.kz, hl.wert) + lage)
                    }
                    SessionEventKennzeichen(s, kzWahl, hlText, onKat = { k ->
                        if (kzWahl == k) { eventKat = ""; selectedRun = null } else eventKat = k
                    })
                }
                if (segs.isNotEmpty()) {
                    Kompakt {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(I18n.t("sd.run"), style = MaterialTheme.typography.bodySmall,
                                 color = MaterialTheme.colorScheme.onSurfaceVariant,
                                 modifier = Modifier.align(Alignment.CenterVertically))
                            // Sprint-Ebene an: Wert des Fensters hinter der Nummer, wie in der Event-Wertung (100 m = Zeit + km/h,
                            // 1 min = km/h + Strecke), in der Sprint-Farbe — ausser auf dem gewaehlten Knopf.
                            val ebeneFarbe = if (MaterialTheme.colorScheme.background.luminance() < 0.5f) Color(0xFFF0ABFC) else Color(0xFFA21CAF)
                            segs.zeitfolge().forEach { i ->
                                val aktiv = selectedRun == i
                                val ebeneWert = sprintEbeneDaten?.get(i)?.let { kennzahlWert(it.kz, it.wert) }
                                FilterChip(
                                    selected = aktiv,
                                    onClick = { selectedRun = if (aktiv) null else i },
                                    label = {
                                        if (ebeneWert == null) Text(segs.laufNr(i))
                                        else Row {
                                            Text(segs.laufNr(i))
                                            Spacer(Modifier.width(6.dp))
                                            Text(ebeneWert, fontWeight = FontWeight.SemiBold,
                                                color = if (aktiv) Color.Unspecified else ebeneFarbe)
                                        }
                                    },
                                    colors = cyanChipColors(),
                                )
                            }
                            // Sprint-Fassung (Jan 18.11.2026, wie Web): klein neben den Lauf-Knoepfen, nur bei aktiver Sprint-Anzeige;
                            // V7 ab 18.11. 07:00 UTC, aeltere bleiben bei ihrer Fassung. Tipp oeffnet den Nerd-Artikel.
                            val sprintV = s.analysis?.sprints?.v
                            if (sprintEbeneDaten != null && sprintEbeneDaten.isNotEmpty() && sprintV != null) {
                                val uri = LocalUriHandler.current
                                Text("V$sprintV", fontSize = 10.sp, fontWeight = FontWeight.Medium,
                                     color = MaterialTheme.colorScheme.onSurfaceVariant,
                                     modifier = Modifier.align(Alignment.CenterVertically)
                                         .clickable { runCatching { uri.openUri("https://pumpfoil.org/nerd-analysen-sprints") } })
                            }
                            if (selectedRun != null) {
                                FilterChip(
                                    selected = false,
                                    onClick = { selectedRun = null },
                                    label = { Text(I18n.t("sd.allRuns")) },
                                    colors = cyanChipColors(),
                                )
                            }
                        }
                    }
                }
                // Farb-Legende (min→max) für den gewählten Modus — wie PWA.
                if (colorMode == ColorMode.TURNS) CarveLegend(carve?.counts, carveGMax, if (istSchnee) carve else null)
                else if (colorMode == ColorMode.OPTIMAL && optimal != null) OptimalLegende(optimal)
                else if (colorMode == ColorMode.WELLE) WelleLegende()
                // Glides: Gleitphasen in der Tempo-Farbe -> Tempo-Legende.
                else ColorLegend(if (colorMode == ColorMode.GLIDES) ColorMode.SPEED else colorMode, hrRange, pumpRange, skala)
                KartenZusatz(s, segs, colorMode, skalaAuto, skala, carve, carveSel, selectedRun, wiedergabe,
                    gleiten = gleitMoeglich, schnee = istSchnee,
                    onAuto = { an ->
                        skalaAuto = an
                        if (!an) skalaHand = skala
                        scope.launch { try { Api.saveSettings(kotlinx.serialization.json.buildJsonObject {
                            put("speed_auto", kotlinx.serialization.json.JsonPrimitive(an))
                            if (!an) { put("speed_min", kotlinx.serialization.json.JsonPrimitive(skala.first.toInt())); put("speed_max", kotlinx.serialization.json.JsonPrimitive(skala.second.toInt())) }
                        }) } catch (_: Exception) {} }
                    },
                    onSkala = { lo, hi ->
                        if (hi > lo) {
                            skalaHand = lo.toDouble() to hi.toDouble()
                            scope.launch { try { Api.saveSettings(kotlinx.serialization.json.buildJsonObject {
                                put("speed_min", kotlinx.serialization.json.JsonPrimitive(lo)); put("speed_max", kotlinx.serialization.json.JsonPrimitive(hi))
                            }) } catch (_: Exception) {} }
                        }
                    },
                    onGleit = { lauf -> selectedRun = lauf; colorMode = ColorMode.GLIDES; carveSel = null
                        scope.launch { try { karteInsBild.bringIntoView() } catch (_: Exception) {} } },
                    onCarve = { ci, lauf ->
                        carveSel = ci
                        if (ci != null) {
                            colorMode = ColorMode.TURNS
                            if (lauf != null) selectedRun = lauf
                            scope.launch { try { karteInsBild.bringIntoView() } catch (_: Exception) {} }
                        }
                    })
            }
        }
        // Leistungs-Karte (theoretische Pump-Leistung bei Ø-/Top-Speed). hasSpecs: Katalog-Einträge
        // ohne Herstellermaße stehen mit 0 in Fläche/Spannweite -> die Rechnung teilt durch 0 und
        // käme auf Unsinn. Solche Foils bleiben wählbar, die Leistungs-Karte fällt nur weg.
        // Theoretische Leistung rechnet die Pump-Physik — nur, wo gepumpt wird (Profil, 19.10.2026).
        if (pumpzahlen && a != null && s.foil != null && s.foil.hasSpecs && s.foil.thicknessMm > 0 && weightKg > 0) {
            PowerCard(a, s.foil, weightKg)
        }
        if (a == null) {
            Text(I18n.t("sd.analyzing"), color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else {
            val m = a.metrics
            val segList = a.segments.orEmpty()
            fun dist(x: Double) = if (x < 1000) "%.0f m".format(x) else "%.2f km".format(x / 1000)
            fun mmssD(x: Double) = fmtLaufDauer(x)
            // Rekord-Läufe (für anklickbare Kacheln -> Lauf auswählen).
            val erkannt = segList.indices.filterNot { segList[it].istAufstieg }   // laengste/weiteste/schnellste = Abfahrten
            val bestSpeedIdx = erkannt.maxByOrNull { segList[it].maxSpeedMps }
            val longestRunIdx = erkannt.maxByOrNull { segList[it].durationS }
            val farthestRunIdx = erkannt.maxByOrNull { segList[it].distanceM }
            val bestGlideIdx = segList.indices.filter { segList[it].longestGlideS != null }.maxByOrNull { segList[it].longestGlideS ?: 0.0 }
            val stats = if (istSeil) buildList {
                // Seilspringen (Web, 26.12.2026): Spruenge und Serien statt Strecke und Tempo
                m?.seil?.let { w ->
                    add(StatItem(I18n.t("sd.seilLongest"), w.maxSpruenge?.toString() ?: "–", w.maxLauf?.takeIf { it in segList.indices }, sub = I18n.t("sd.seilJumps")))
                    longestRunIdx?.let { add(StatItem(I18n.t("sd.seilLongestTime"), mmssD(segList[it].durationS), it)) }
                    add(StatItem(I18n.t("sd.seilJumps"), "${w.spruenge}"))
                    add(StatItem(I18n.t("sd.seilStreaks"), "${w.serien}"))
                    add(StatItem(I18n.t("sd.seilAttempts"), "${w.versuche}"))
                    add(StatItem(I18n.t("sd.swRhythm"), w.taktMin?.let { "${Math.round(it)} /min" } ?: "–"))
                    add(StatItem(I18n.t("sd.seilTime"), mmssD(w.zeitS)))
                }
                s.durationMs?.let { d -> add(StatItem(I18n.t("sd.duration"), mmssD(((s.trimEndMs ?: d) - (s.trimStartMs ?: 0L)) / 1000.0))) }
                m?.avgHr?.takeIf { it > 0 }?.let { add(StatItem(I18n.t("sd.avgHr"), "$it")) }
                m?.maxHr?.takeIf { it > 0 }?.let { add(StatItem(I18n.t("sd.maxHr"), "$it")) }
            } else buildList {
                // Ski/Snowboard alpin (Web, 07.12.2026): zuerst die Strecke auf Ski/Board ohne Lifte, dann die Gesamtstrecke MIT Lift
                if (istSchnee && !istTour) a.foilingDistanceM?.let {
                    add(StatItem(I18n.t(if (s.sportClass == "ski_alpin") "sd.snowDistSki" else "sd.snowDistBoard"), dist(it))) }
                a.totalDistanceM?.let { add(StatItem(I18n.t(if (istSchnee && !istTour) "sd.totalDistanceLift" else "compare.distance"), dist(it))) }
                // Wind (hauptzahl="gesamt"): Dauer der ganzen Fahrt direkt nach der Gesamtstrecke —
                // aktive Zeit im Zuschnitt (durationMs), nie endedAt - startedAt (Pausen).
                if (hauptGesamt) s.durationMs?.let { d ->
                    add(StatItem(I18n.t("sd.duration"), mmssD(((s.trimEndMs ?: d) - (s.trimStartMs ?: 0L)) / 1000.0)))
                }
                // Skitour (Web, 25.12.2026): nach der ganzen Tour der Aufstieg (ohne Pausen) und die Abfahrten
                if (istTour) {
                    m?.aufstieg?.let { w ->
                        add(StatItem(I18n.t("sd.elevUphill"), "${Math.round(w.hm)} m"))
                        if (w.zeitS > 0) add(StatItem(I18n.t("sd.climbTime"), mmssD(w.zeitS)))
                        w.hmH?.let { add(StatItem(I18n.t("sd.climbRate"), "${Math.round(it)} m/h")) }
                    }
                    m?.hoehe?.ab?.let { add(StatItem(I18n.t("sd.elevDownhill"), "${Math.round(it)} m")) }
                    a.foilingDistanceM?.let { add(StatItem(I18n.t("sd.descentDist"), dist(it))) }
                }
                // Zusatzzahlen je Sportart (19.10.2026): Fahrten, Fahrzeit, Tempo ganze Fahrt, On-Foil-Anteil.
                a.sportZahlen?.let { z ->
                    z.fahrten?.let { add(StatItem(I18n.t("sd.rides"), "${it.size}")) }
                    z.fahrzeitS?.let { add(StatItem(I18n.t("sd.movingTime"), mmssD(it))) }
                    z.tempoKmh?.let { add(StatItem(I18n.t("sd.avgSpeedRide"), "%.1f km/h".format(it))) }
                    z.tempoMaxKmh?.let { add(StatItem(I18n.t("sd.maxSpeedRide"), "%.1f km/h".format(it))) }
                    if (!ohneFoil) z.foilAnteil?.let { add(StatItem(I18n.t("sd.foilShare"), "${kotlin.math.round(it * 100).toInt()} %")) }
                    // Downwind (12.12.2026, wie im Web): schnellster Kilometer / schnellste 10 km der Session
                    z.schnellste?.get("1000")?.let { add(StatItem(I18n.t("rec.dwKm1"), mmssD(it.s) + " · %.1f km/h".format(it.kmh))) }
                    z.schnellste?.get("10000")?.let { add(StatItem(I18n.t("rec.dwKm10"), mmssD(it.s) + " · %.1f km/h".format(it.kmh))) }
                    // Wave (19.10.2026, wie im Web): Wellen, laengste Welle, Rauspaddeln.
                    z.wellen?.let { w ->
                        add(StatItem(I18n.t("sd.waves"), "${w.anzahl}"))
                        add(StatItem(I18n.t("sd.longestWave"), "${mmssD(w.laengsteS)} · ${w.laengsteM.toInt()} m"))
                        w.paddelnS?.let { add(StatItem(I18n.t("sd.paddleTime"), mmssD(it))) }
                        // Surffoil (Welle, Web 6e92ddd1, 28.11.2026): Wellen innerhalb der Laeufe (server/app/welle_ozean.py).
                        if (w.quelle == "wellen") {
                            w.wellentempoKmh?.let { add(StatItem(I18n.t("sd.waveSpeed"), "%.1f km/h".format(it))) }
                            w.vmaxKmh?.let { add(StatItem(I18n.t("sd.waveMaxSpeed"), "%.1f km/h".format(it))) }
                            w.verbundenMax?.takeIf { it > 1 }?.let { add(StatItem(I18n.t("sd.wavesInRow"), "$it")) }
                            add(StatItem(I18n.t("sd.waveTime"), mmssD(w.reitenS),
                                sub = w.anteil?.let { "${kotlin.math.round(it * 100).toInt()} %" }))
                            w.rauspumpenS?.let { add(StatItem(I18n.t("sd.pumpOutTime"), mmssD(it))) }
                            w.kurven?.takeIf { it > 0 }?.let { add(StatItem(I18n.t("sd.waveTurns"), "$it",
                                sub = I18n.t("sd.waveTurnsSub").replace("{b}", "${w.bottomTurns ?: 0}").replace("{c}", "${w.cutbacks ?: 0}"))) }
                        }
                    }
                }
                // Ski/Snowboard alpin (Web 02./05.12.2026): Schwuenge mit links/rechts, hoechste Last (g mit Schwerkraft; aus der
                // Beschleunigung, sonst GPS, aeltere Auswertung aus g_max nachgerechnet), Ø Radius, Rhythmus.
                if (istSchnee) m?.schwuenge?.let { w ->
                    add(StatItem(I18n.t("sd.swTurns"), "${w.n}", sub = I18n.t("sd.swLR").replace("{l}", "${w.l}").replace("{r}", "${w.r}")))
                    (w.accMax ?: w.lastMax ?: w.gMax?.let { kotlin.math.sqrt(1.0 + it * it) })?.let { lm ->
                        // Den Lauf kennen wir nur fuer die GPS-Last (g_max_lauf); die Beschleunigungs-Last kann woanders liegen.
                        add(StatItem(I18n.t("sd.swMaxLoad"), "%.2f g".format(lm),
                            runIdx = if (w.accMax == null) w.gMaxLauf?.takeIf { it in segList.indices } else null))
                    }
                    w.radiusM?.let { add(StatItem(I18n.t("sd.swRadius"), "${Math.round(it)} m")) }
                    w.proMin?.let { add(StatItem(I18n.t("sd.swRhythm"), "%.1f /min".format(it))) }
                }
                // Ohne Foil keine On-Foil-Strecke/-Zeit (04.11.2026, wie Web); Strecke, Fahrzeit und Tempo stehen oben.
                if (!ohneFoil) {
                    a.foilingDistanceM?.let { add(StatItem(I18n.t("home.foiling"), dist(it))) }
                    a.foilingTimeS?.let { add(StatItem(I18n.t("compare.foilTime"), mmssD(it))) }
                }
                // Laeufe/Starts (Jan, 01.09.): links die Laeufe, rechts die Startversuche — sonst
                // sieht „2 Laeufe" nach faulem Abend aus, wenn es 15 Anlaeufe waren. Zwei Zahlen
                // aus ZWEI Detektoren (Laeufe = Bewegungsmodell, Versuche = reines GPS), darum:
                // ohne Versuchsdaten oder wenn mehr Laeufe als Versuche herauskommen (im Bestand
                // 15 von 2265 Sessions) zeigen wir nur die Laufzahl statt eines unsinnigen 12/9.
                // Schnee: Abfahrten statt Laeufe/Starts (Liftfahrten zaehlen nicht), dazu die Lifte mit Gesamtzeit (Web).
                if (istSchnee) {
                    add(StatItem(I18n.t("sd.descents"), "${m?.abfahrten ?: erkannt.size}"))
                    m?.lifte?.takeIf { it.isNotEmpty() }?.let { lf ->
                        add(StatItem(I18n.t("sd.lift"), "${lf.size}", sub = mmssD(lf.sumOf { it.dauerS ?: 0.0 })))
                    }
                    // Hoehenmeter bergab auf den Abfahrten und hoechster/tiefster Punkt (schwung_003, 05.12.2026) — nur mit Hoehe.
                    m?.hoehe?.let { h ->
                        if (!istTour) h.ab?.let { add(StatItem(I18n.t("sd.hmDown"), "${Math.round(it)} m", sub = I18n.t("sd.hmDownSub"))) }
                        if (h.max != null && h.min != null)
                            add(StatItem(I18n.t("sd.altitude"), "${Math.round(h.max)} / ${Math.round(h.min)} m"))
                    }
                } else if (segList.isNotEmpty()) {
                    val ver = s.analysis?.startAttempts
                    if (ver != null && ver > 0 && ver >= segList.size) {
                        add(StatItem(I18n.t("stat.runsStarts"), "${segList.size}/$ver",
                            info = I18n.t("stat.runsStartsTip")))
                    } else {
                        add(StatItem(I18n.t("home.runs"), segList.size.toString()))
                    }
                }
                (m?.avgSpeedMps)?.let { add(StatItem(I18n.t("sd.avgSpeed"), "%.1f km/h".format(it * 3.6))) }
                a.maxSpeedMps?.let { add(StatItem(I18n.t("home.topSpeed"), "%.1f km/h".format(it * 3.6), bestSpeedIdx)) }
                // Wake thief: nur die Pumps im gepumpten Teil (20.10.2026).
                // Surffoil (Welle): nur die Pumps beim Rauspumpen (Web 6e92ddd1).
                if (pumpzahlen) (wellePumpen?.pumps ?: a.sportZahlen?.wellen?.pumpsRaus ?: a.pumpCount)?.let { pc ->
                    add(StatItem(I18n.t("home.pumps"), pc.toString()))
                    if (pc > 0 && a.foilingDistanceM != null) add(StatItem(I18n.t("sd.avgDistPerPump"), "%.1f m".format(a.foilingDistanceM / pc)))
                }
                if (pumpzahlen) (m?.avgPumpHz ?: a.avgCadenceHz)?.let { add(StatItem(I18n.t("sd.avgPump"), PumpUnit.fmt(it))) }
                // Takt laut Uhr (Suunto/SuuntoPlus, Web 6b7055ae): nur ohne eigene Pump-Werte; Server liefert 1/min.
                if (!(m?.avgPumpHz != null && (a.pumpCount ?: 0) > 0)) m?.uhrTaktMin?.let { add(StatItem(I18n.t("sd.taktUhr"), PumpUnit.fmt(it / 60.0))) }
                // Ø Puls auf dem Foil als Hauptzahl, der Gesamtwert (mit Pausen am Ufer) klein darunter (wie Web,
                // 01.11.2026). Ohne Laeufe gibt es keinen Foil-Wert, dann wie bisher der Gesamtwert.
                val hrFoil = m?.avgHrFoil?.takeIf { it > 0 }
                // Tippen schaltet auf den Gesamtwert und zurueck (Web PulsStat, nicht gemerkt).
                val hrGesamt = m?.avgHr?.takeIf { it > 0 }
                if (hrFoil != null) add(StatItem(I18n.t(if (istSchnee) "sd.avgHrRuns" else "sd.avgHrFoil"), "$hrFoil",
                    sub = hrGesamt?.let { I18n.t("sd.avgHrGesamt").replace("{n}", it.toString()) },
                    umschalt = hrGesamt?.let { StatItem(I18n.t("sd.avgHrTotal"), "$it") }))
                else (m?.avgHr)?.let { if (it > 0) add(StatItem(I18n.t("sd.avgHr"), "$it")) }
                (m?.maxHr)?.let { if (it > 0) add(StatItem(I18n.t("sd.maxHr"), "$it")) }
                longestRunIdx?.let { add(StatItem(I18n.t("home.longestRun"), mmssD(segList[it].durationS), it)) }
                farthestRunIdx?.let { add(StatItem(I18n.t("home.farthestRun"), dist(segList[it].distanceM), it)) }
                if (pumpzahlen) bestGlideIdx?.let { i -> segList[i].longestGlideS?.takeIf { it > 0 }?.let { add(StatItem(I18n.t("home.longestGlide"), "%.1f s".format(it), i)) } }
            }
            // Surffoil ohne erkennbare Wellenrichtung (Web 9d94fa8e, 28.11.2026): server welle_ozean.py fand keine Richtung,
            // deshalb zaehlt jeder Lauf als eine Welle. Der Besitzer bekommt den Tipp, die Sportart zu aendern.
            if (s.sportClass == "surf_wave" && a.sportZahlen?.wellen?.let { it.quelle != "wellen" } == true) {
                Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                    Text(I18n.t("sd.waveNoDirection") + if (s.owned) " " + I18n.t("sd.waveNoDirectionOwner") else "",
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(12.dp))
                }
            }
            if (istSeil && s.status != "live" && m?.seil == null) Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                Text(I18n.t("sd.seilNoData"), style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(12.dp))
            }
            // Lage des Bretts (Handy am Brett) — Zeichnung, Kurven, Kennzahlen; folgt dem gewaehlten Lauf.
            if (s.placement == "board" && !attempts.isNullOrEmpty()) VersuchWahl(attempts.orEmpty(), versuchSel) { i ->
                versuchSel = if (versuchSel == i) null else i
                if (versuchSel != null) { selectedRun = null; showAttempts = true }
            }
            LageAnsicht(s, selectedRun, versuchSel?.takeIf { selectedRun == null }?.let { attempts?.getOrNull(it) }
                ?.let { it.tStartMs to it.tStartMs + (it.durationS * 1000).toLong() })
            StatGrid(stats, selectedRun) { selectedRun = if (selectedRun == it) null else it }
            // „Rate this analysis" (22.10.2026, wie Web): nur auf eigenen Sessions, halbe Breite wie eine Kachel.
            if (s.owned) {
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    BewertungKachel(s.id, Modifier.weight(1f))
                    Spacer(Modifier.weight(1f))
                }
            }
            a.sportZahlen?.fahrten?.takeIf { it.isNotEmpty() }?.let { FahrtenKarte(it, manoever?.fahrten.orEmpty(), s.sportClass, ohneFoil) }
            paddel?.let { PaddelKarte(it, s.sportClass) }
            wellePumpen?.let { WelleKarte(it, s.sportClass) }
            windInfo?.mittel?.let { WindKarte(it, manoever?.zahlen, manoever?.hoehe, windInfo?.vorhersage == true, windVergleich, ohneFoil) }
            // Aussortierte/abgetrennte Läufe stehen nicht mehr in den Segmenten — die Hinweise über
            // der Tabelle sind die einzige Spur davon, deshalb auch bei 0 Läufen rendern (wie PWA).
            val excluded = s.excludedRanges.orEmpty()
            val powered = m?.fremdkraftLaeufe.orEmpty()
            val kept = s.fremdkraftKeep.orEmpty()
            // Punkte im Performance-Board (Web 24.12.2026): Tippen hebt das gewertete Stueck auf der Karte hervor — Sprints ueber
            // dieselbe Hervorhebung wie die Event-Kennzeichen, der laengste Lauf ueber die Lauf-Auswahl. Waehlt man danach von Hand
            // einen anderen Lauf, gilt die Kategorie nicht mehr als gezeigt.
            if (s.owned) PerfSessionAbschnitt(s.id,
                aktiv = perfWahl?.takeIf { selectedRun != null && selectedRun == perfLauf(s, it) },
                zeigbar = { perfLauf(s, it) != null },
                onZeigen = { k ->
                    val lauf = k?.let { perfLauf(s, it) }
                    perfWahl = k
                    eventKat = k?.takeIf { it.startsWith("sprint_") } ?: ""
                    selectedRun = lauf
                    if (lauf != null) scope.launch { try { karteInsBild.bringIntoView() } catch (_: Exception) {} }
                })
            if (segList.isNotEmpty() || excluded.isNotEmpty() || powered.isNotEmpty() || kept.isNotEmpty()) RunsTable(
                segments = segList, selected = selectedRun, sessionId = s.id,
                hr = trackForRuns?.hr.orEmpty(),
                zeiten = zeitenFuerLaeufe,
                excluded = excluded, poweredRuns = powered, keptWindows = kept,
                canEdit = s.owned, startedAt = s.startedAt, tz = s.tz, zeitVerborgen = s.zeitVerborgen,
                trimStartMs = s.trimStartMs, pausen = s.pauseWindows.orEmpty(),
                tempo = trackForRuns?.speedsFor(win).orEmpty(),
                win = win, wattFuer = FoilPhysics.wattRechner(s.foil, weightKg, ohneGrundlast = istWind),
                zugeklappt = istWind && !ohneFoil, schnee = istSchnee, seil = istSeil,
                onSaved = { fresh -> selectedRun = null; SessionCache.store(fresh); onReload() },
            ) { selectedRun = if (selectedRun == it) null else it }
            // Tempo-Verteilung dieser Session bzw. des gewaehlten Laufs (Web bc91dd51d, docs/TEMPO-VERTEILUNG.md) — nicht bei
            // Sportarten ohne Foil; im Geraet gerechnet aus Laeufen und 1-s-Tempo.
            if (!ohneFoil && segList.isNotEmpty()) SessionTempo(s.id, segList, a.trackGeojson, selectedRun, s.foil?.id,
                s.foil?.let { f -> listOf(f.brand, f.model, f.size).filter { it.isNotBlank() }.joinToString(" ") }, eigene = s.owned,
                sport = s.sportClass?.takeIf { it.isNotBlank() } ?: "pumpfoil")
            // Puls je Lauf als Streifen (Web CompareHrStrips, Port 16.11.2026) — zeigt sich nur mit Puls.
            trackForRuns?.let { tr -> if (segList.isNotEmpty()) HrStreifenKarte(tr, segList, zugeklappt = true) }
            // Lage je Lauf — nur am Brett, eigene kleine Tabelle unter der grossen (wie PWA).
            LageJeLaufTabelle(s, selectedRun) { selectedRun = if (selectedRun == it) null else it }
        }

        // Kommentare direkt nach den Auswertungen; Melden, Einstellungen und Werkzeuge darunter (Web, Jan 03.11.2026).
        if (social) SessionKommentareAbschnitt(s, onKommentare, onKommentareEinschalten)

        // Melden ganz unten, UNTER den Lauf-Statistiken (Jan, 29.07.): erst die Session ansehen,
        // dann urteilen — oben stand es im Weg. Nur bei FREMDEN Sessions; bei eigenen sitzen an
        // dieser Stelle im Ablauf die Klassifikations-Felder (oben im Inhalt).
        // Ganz unten, weil selten gebraucht: bei EIGENEN Sessions die beiden Klassifikations-
        // Anpassungen, bei FREMDEN die Melde-Knoepfe — erst ansehen, dann urteilen.
        Spacer(Modifier.height(12.dp))
        HorizontalDivider()
        Spacer(Modifier.height(8.dp))
        // Melden ist eine SOZIALE Funktion und haengt damit am Age-Gate, genau wie der Spot-Chat
        // oben. Fuer Konten unter 13 (social=false) weist der Server den Vote mit 403 ab — die
        // Knoepfe waeren also nicht nur unerlaubt, sondern kaputt. Die Klassifikation der EIGENEN
        // Session bleibt, die ist nicht sozial.
        if (s.owned) ClassificationPickers(s, scope, onReload) else if (social) ReportRow(s.id)

        GarminVarianten(s.garminVarianten, onQuelle)
        SplitInfo(s, onOpenSession, onErsetzt)
        // Zusammenführung wieder auflösen (nur Besitzer, ganz am Ende).
        if (s.owned && s.mergedCount > 0) {
            Spacer(Modifier.height(4.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(I18n.t("merge.mergedFrom"), Modifier.weight(1f),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                TextButton(onClick = {
                    scope.launch { try { val ids = Api.unmergeSession(s.id); WatchSync.tick.value++; ids.firstOrNull()?.let(onErsetzt) ?: onReload() } catch (_: Exception) {} }
                }) { Text(I18n.t("merge.unmerge")) }
            }
        }

        // Selten gebrauchte Aktionen ganz unten (wie PWA): Übertragen · Trimmen · Löschen.
        if (s.owned) {
            Spacer(Modifier.height(12.dp))
            HorizontalDivider()
            Spacer(Modifier.height(8.dp))
            TransferPicker(s.id)
            Spacer(Modifier.height(8.dp))
            // „Ort verbergen" fuer DIESE Aufnahme — eine Entscheidung ueber die Aufnahme, keine
            // Anzeige-Einstellung, deshalb hier unten. Was es bewirkt, sieht man sofort: die Karte
            // springt nach Point Nemo, auch fuer einen selbst (Jan, 25.09.2026: „dann sieht man
            // sich selber an Point Nemo und weiss: so darf auch jeder andere sehen").
            OrtSchalter(s, onReload)
            Spacer(Modifier.height(8.dp))
            // „Handy war am Brett" — nur bei Handy-Aufnahmen mit Kreisel (s. LageAnsicht.kt).
            BrettSchalter(s, onReload)
            // Trennen (Web 25.10.2026): nicht fuer zusammengefuehrte — die loest man erst auf
            if (canTrim && s.status == "analyzed" && s.mergedCount == 0) OutlinedButton(onClick = onSplit, modifier = Modifier.fillMaxWidth()) {
                Text(I18n.t("split.button"))
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (canTrim) {
                    OutlinedButton(onClick = onTrim, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Filled.ContentCut, contentDescription = null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(6.dp)); Text(I18n.t("sd.trim"))
                    }
                }
                OutlinedButton(onClick = onDelete, modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error)) {
                    Icon(Icons.Filled.Delete, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp)); Text(I18n.t("common.delete"))
                }
            }
        }

        // Aufnahmen dieser Fahrt ganz unten (Web 576e3861a, App-Port 19.12.2026): welche es gibt, welche angezeigt wird
        // und welche im Netz zaehlt. Nur Text — die App hat (noch) keinen Garmin/App-Umschalter wie das Web.
        AufnahmenHinweis(s.aufnahmen)
    }
}

@Composable
private fun AufnahmenHinweis(aufnahmen: List<Aufnahme>?) {
    if (aufnahmen == null || aufnahmen.size <= 1) return
    val teile = aufnahmen.joinToString(" · ") { a ->
        val name = if (a.art == "verknuepfung") (a.quelle ?: "") else I18n.t("au.${a.art}")
        val zusatz = listOfNotNull(if (a.angezeigt) I18n.t("au.shown") else null, if (a.netz) I18n.t("au.netz") else null)
            .joinToString(", ")
        name + (a.geraet?.takeIf { it.isNotBlank() }?.let { " · $it" } ?: "") + (if (zusatz.isNotEmpty()) " ($zusatz)" else "")
    }
    val ende = if (aufnahmen.none { it.netz }) " — ${I18n.t("au.nichtNetz")}" else ""
    Spacer(Modifier.height(16.dp))
    HorizontalDivider()
    Text("${I18n.t("au.title")} $teile$ende", Modifier.padding(top = 8.dp),
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

// Geparster Track: GPS-Punkte (lon,lat) + Speed je Glättungsfenster (1/3/5 s) + Puls + Pump-Hz.
class Track(
    val points: List<Pair<Double, Double>>,
    val speedsMps: List<Double>,         // 3 s (Default)
    val speeds1: List<Double>,
    val speeds5: List<Double>,
    val hr: List<Int?>,
    val pumpHz: List<Double?>,
) {
    fun speedsFor(win: Int): List<Double> = when (win) { 1 -> speeds1; 5 -> speeds5; else -> speedsMps }
}

// internal statt private: die gemerkte Karten-Ansicht (SessionViewPrefs) speichert den Modus.
internal enum class ColorMode { SPEED, HR, PUMP, TURNS, GLIDES, WELLE, OPTIMAL }   // WELLE: Surffoil (28.11.2026); OPTIMAL: gegen das optimale Foil-Tempo

// Kurvenlage-g -> Farbe (wie Web/turns.ts). Untere Hälfte an ABSOLUTE g gebunden (grün 0,1 →
// gelb 0,35 → rot 0,6); oberhalb 0,6 g bis zum Lauf-Max (gMax, gedeckelt 1,0) rot → magenta → weiß.
// g<=0.02 = kein Carve (grau).
fun carveColor(g: Double, gMax: Double = 0.6): Color {
    if (g <= 0.02) return GRAY
    val top = maxOf(0.6, gMax)
    val gc = g.coerceIn(0.1, top)
    fun lerp(a: Color, b: Color, t: Double): Color {
        val tt = t.coerceIn(0.0, 1.0).toFloat()
        return Color(a.red + (b.red - a.red) * tt, a.green + (b.green - a.green) * tt, a.blue + (b.blue - a.blue) * tt)
    }
    val green = Color(0xFF22C55E); val yellow = Color(0xFFEAB308); val red = Color(0xFFDC2626)
    val magenta = Color(0xFFD946EF); val white = Color(0xFFFFFFFF)
    if (gc <= 0.35) return lerp(green, yellow, (gc - 0.1) / 0.25)
    if (gc <= 0.6) return lerp(yellow, red, (gc - 0.35) / 0.25)
    val f = (gc - 0.6) / (top - 0.6)
    return if (f <= 0.5) lerp(red, magenta, f / 0.5) else lerp(magenta, white, (f - 0.5) / 0.5)
}

// Farb-Legende (horizontaler Verlauf min→max) für den gewählten Farbmodus — wie die PWA.
@Composable
private fun ColorLegend(mode: ColorMode, hrRange: Pair<Int, Int>, pumpRange: Pair<Double, Double>,
                        tempoSkala: Pair<Double, Double> = 8.0 to 25.0) {
    val (lo, hi) = when (mode) {
        ColorMode.SPEED -> "${tempoSkala.first.toInt()} km/h" to "${tempoSkala.second.toInt()} km/h"   // wie speedColor
        ColorMode.HR -> "${hrRange.first}" to "${hrRange.second} bpm"
        ColorMode.PUMP -> PumpUnit.fmtLegend(pumpRange.first, false) to PumpUnit.fmtLegend(pumpRange.second, true)
        ColorMode.TURNS, ColorMode.GLIDES, ColorMode.WELLE, ColorMode.OPTIMAL -> "" to ""   // eigene Legenden (CarveLegend, Glides-Zeile, WelleLegende)
    }
    val ramp = remember { (0..12).map { rampColor(it / 12.0) } }
    Column(Modifier.fillMaxWidth().padding(top = 2.dp)) {
        Box(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(5.dp))
            .background(androidx.compose.ui.graphics.Brush.horizontalGradient(ramp)))
        Row(Modifier.fillMaxWidth().padding(top = 2.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(lo, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(hi, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

// Carve-Legende: Kurvenlage-Verlauf (grün→rot, oberhalb 0,6 g magenta→weiß bis Lauf-Max) +
// Carve-Zähler nach Drehung (fett wenn >0). Nur Anzeige, NICHT Rekorde/Stats.
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CarveLegend(counts: CarveCounts?, gMax: Double, schnee: CarveData? = null) {
    val c = counts ?: CarveCounts()
    val ramp = remember(gMax) { (0..12).map { carveColor(0.1 + (gMax - 0.1) * it / 12.0, gMax) } }
    // Last inkl. Grund-g (Jan 06.12.2026): Farbe nach Quer-g, Zahlen als sqrt(1 + g^2)
    fun lastText(g: Double) = String.format(java.util.Locale.US, "%.2f", kotlin.math.sqrt(1.0 + g * g)).replace(".", ",")
    val maxLabel = lastText(if (gMax <= 0.6) 0.6 else gMax)
    Column(Modifier.fillMaxWidth().padding(top = 2.dp)) {
        Box(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(5.dp))
            .background(androidx.compose.ui.graphics.Brush.horizontalGradient(ramp)))
        Row(Modifier.fillMaxWidth().padding(top = 2.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("${lastText(0.1)} g", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text("$maxLabel g", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        // Ski/Snowboard (Web 05.12.2026): Grad-Buckets sagen bei Schwuengen (40–120°) nichts — Schwuenge je Seite und die
        // hoechste Last (g mit Schwerkraft; Beschleunigung vor GPS, aeltere Antwort aus peak_g nachgerechnet).
        if (schnee != null) {
            val nl = schnee.carves.count { it.dir == "L" }
            val nr = schnee.carves.size - nl
            val lastMax = schnee.carves.maxOfOrNull { it.accMax ?: it.lastGMax ?: kotlin.math.sqrt(1.0 + it.peakG * it.peakG) }
            FlowRow(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                CarveCount(I18n.t("sd.swLeftN").replace("{n}", "$nl"), nl, mitZahl = false)
                CarveCount(I18n.t("sd.swRightN").replace("{n}", "$nr"), nr, mitZahl = false)
                lastMax?.let { CarveCount("${I18n.t("sd.swMaxLoad")}: %.2f g".format(it), 1, mitZahl = false) }
            }
        } else Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            CarveCount("90–180°", c.s); CarveCount("180–360°", c.m); CarveCount(">360°", c.l)
        }
    }
}

@Composable
private fun CarveCount(label: String, n: Int, mitZahl: Boolean = true) {
    Text(if (mitZahl) "$label: $n" else label, style = MaterialTheme.typography.bodySmall,
        fontWeight = if (n > 0) FontWeight.Bold else FontWeight.Normal,
        color = if (n > 0) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
}

fun parseTrack(tg: JsonElement): Track {
    return try {
        val obj = tg.jsonObject
        val coords = obj["geometry"]!!.jsonObject["coordinates"]!!.jsonArray
        val pts = coords.map { c ->
            val arr = c.jsonArray
            arr[0].jsonPrimitive.doubleOrNull!! to arr[1].jsonPrimitive.doubleOrNull!!  // lon,lat
        }
        val props = obj["properties"]?.jsonObject
        val s3def = props?.get("speeds_mps")?.jsonArray?.map { it.jsonPrimitive.doubleOrNull ?: 0.0 } ?: emptyList()
        val sw = props?.get("speeds")?.jsonObject
        fun win(key: String): List<Double> =
            sw?.get(key)?.jsonArray?.map { it.jsonPrimitive.doubleOrNull ?: 0.0 } ?: s3def
        val hr = props?.get("hr")?.jsonArray?.map { it.jsonPrimitive.intOrNull } ?: emptyList()
        val pumpHz = props?.get("pump_hz")?.jsonArray?.map { it.jsonPrimitive.doubleOrNull } ?: emptyList()
        Track(pts, win("3"), win("1"), win("5"), hr, pumpHz)
    } catch (_: Exception) { Track(emptyList(), emptyList(), emptyList(), emptyList(), emptyList(), emptyList()) }
}

// Wert -> Farbe (blau niedrig -> rot hoch).
fun rampColor(t: Double): Color {
    val hue = ((1 - t.coerceIn(0.0, 1.0)) * 240).toFloat()
    return Color(android.graphics.Color.HSVToColor(floatArrayOf(hue, 0.85f, 0.95f)))
}
// Speed -> Farbe (8..25 km/h), wie Wear/Web.
fun speedColor(kmh: Double, skala: Pair<Double, Double> = 8.0 to 25.0): Color =
    rampColor((kmh - skala.first) / (skala.second - skala.first).coerceAtLeast(1.0))

val GRAY = Color(0xFF64748B)
// Bernstein wie in der PWA (#f59e0b) fuer die Startversuche — klar unterscheidbar von den
// Lauf-Farbskalen (gruen/gelb/rot bzw. cyan) und von grau.
val ATTEMPT_COLOR = Color(0xFFF59E0B)
// Wake thief / Surffoil: Wellen (wie Web WELLE_FARBE), Rauspumpen und Kurven auf der Welle (Web b98a2783, 28.11.2026).
private val WELLE_FARBE = Color(0xFFE879F9)
private val PUMP_RAUS_FARBE = Color(0xFFF59E0B)
private val WELLEN_KURVE_FARBE = mapOf("bottom" to Color(0xFFA855F7), "cutback" to Color(0xFFF43F5E), "kurve" to Color(0xFF94A3B8))

/** Legende des Farbmodus Welle / Pumpen: Welle, Rauspumpen, Bottom-Turn, Cutback, Kurve (Web b98a2783). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun WelleLegende() {
    FlowRow(Modifier.fillMaxWidth().padding(top = 2.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        listOf(WELLE_FARBE to "sd.legWave", PUMP_RAUS_FARBE to "sd.legPumpOut", WELLEN_KURVE_FARBE.getValue("bottom") to "sd.legBottom",
            WELLEN_KURVE_FARBE.getValue("cutback") to "sd.legCutback", WELLEN_KURVE_FARBE.getValue("kurve") to "sd.legTurn").forEach { (f, k) ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(10.dp).background(f, CircleShape))
                Spacer(Modifier.width(4.dp))
                Text(I18n.t(k), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

// Track auf OSM-Karte (osmdroid, FLOSS — wie Spots/Web). Nur die Foiling-Läufe
// (segments[].iStart..iEnd), je Punktpaar nach Modus gefärbt; Nicht-Foiling unsichtbar.
// Optional weiße Pump-Marker an den erkannten Pump-Stößen.

private fun pumpDot(): android.graphics.drawable.Drawable {
    // Dichteskaliert: 14 PHYSISCHE px waren auf HiDPI-Displays winzig (~5 dp). Jetzt ~13 dp,
    // weißer Punkt mit dunklem Ring -> gut sichtbar über der farbigen Linie (wie im Web).
    val d = android.content.res.Resources.getSystem().displayMetrics.density
    val s = (13f * d).toInt().coerceAtLeast(14)
    val r = s / 2f
    val ring = 2f * d
    val bmp = android.graphics.Bitmap.createBitmap(s, s, android.graphics.Bitmap.Config.ARGB_8888)
    val cv = android.graphics.Canvas(bmp)
    val fill = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.WHITE }
    val edge = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
        color = android.graphics.Color.rgb(15, 23, 42); style = android.graphics.Paint.Style.STROKE; strokeWidth = ring
    }
    cv.drawCircle(r, r, r - ring, fill)
    cv.drawCircle(r, r, r - ring, edge)
    return android.graphics.drawable.BitmapDrawable(null, bmp)
}

/** Start/Ende des gewerteten Sprint-Abschnitts (Web circleMarker radius 5, weisser Rand 2, #c026d3). */
private fun sprintPunkt(ctx: android.content.Context, dens: Float): android.graphics.drawable.BitmapDrawable {
    val r = 5f * dens
    val rand = 2f * dens
    val size = ((r + rand) * 2f).toInt().coerceAtLeast(6)
    val bmp = android.graphics.Bitmap.createBitmap(size, size, android.graphics.Bitmap.Config.ARGB_8888)
    val c = android.graphics.Canvas(bmp)
    val p = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
    p.color = 0xFFC026D3.toInt()
    c.drawCircle(size / 2f, size / 2f, r, p)
    p.style = android.graphics.Paint.Style.STROKE
    p.strokeWidth = rand
    p.color = android.graphics.Color.WHITE
    c.drawCircle(size / 2f, size / 2f, r, p)
    return android.graphics.drawable.BitmapDrawable(ctx.resources, bmp)
}

/** Schild des Sprint-Abschnitts (Web .sprint-schild): magenta, weisser Rand, weisse fette Schrift. */
private fun sprintSchildIcon(ctx: android.content.Context, text: String, dens: Float): android.graphics.drawable.BitmapDrawable {
    val tp = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
        color = android.graphics.Color.WHITE; textSize = 12 * dens; typeface = android.graphics.Typeface.DEFAULT_BOLD
    }
    val rand = 2f * dens
    val w = (tp.measureText(text) + 12 * dens + 2 * rand).toInt()
    val h = (tp.descent() - tp.ascent() + 4 * dens + 2 * rand).toInt()
    val bmp = android.graphics.Bitmap.createBitmap(w, h, android.graphics.Bitmap.Config.ARGB_8888)
    val c = android.graphics.Canvas(bmp)
    val rect = android.graphics.RectF(rand / 2, rand / 2, w - rand / 2, h - rand / 2)
    val p = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFA21CAF.toInt() }
    c.drawRoundRect(rect, 6 * dens, 6 * dens, p)
    p.style = android.graphics.Paint.Style.STROKE; p.strokeWidth = rand; p.color = android.graphics.Color.WHITE
    c.drawRoundRect(rect, 6 * dens, 6 * dens, p)
    c.drawText(text, (w - tp.measureText(text)) / 2f, h / 2f - (tp.descent() + tp.ascent()) / 2f, tp)
    return android.graphics.drawable.BitmapDrawable(ctx.resources, bmp)
}

/** Runde bernsteinfarbene Marke mit der Versuchsnummer (SUP-Sprints, wie PWA). */
private fun nummerIcon(ctx: android.content.Context, nr: Int, dens: Float): android.graphics.drawable.BitmapDrawable {
    val size = (18 * dens).toInt().coerceAtLeast(8)
    val bmp = android.graphics.Bitmap.createBitmap(size, size, android.graphics.Bitmap.Config.ARGB_8888)
    val c = android.graphics.Canvas(bmp)
    val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
    paint.color = 0xFFF59E0B.toInt()
    c.drawCircle(size / 2f, size / 2f, size / 2f, paint)
    paint.color = 0xFF0F172A.toInt()
    paint.textSize = 11 * dens
    paint.typeface = android.graphics.Typeface.DEFAULT_BOLD
    paint.textAlign = android.graphics.Paint.Align.CENTER
    c.drawText("$nr", size / 2f, size / 2f - (paint.descent() + paint.ascent()) / 2f, paint)
    return android.graphics.drawable.BitmapDrawable(ctx.resources, bmp)
}

@Composable
private fun TrackMap(
    track: Track, segments: List<Segment>, mode: ColorMode,
    hrRange: Pair<Int, Int>, pumpRange: Pair<Double, Double>, showPumps: Boolean, showGlides: Boolean, win: Int,
    /** Misslungene Startversuche als fertige Linien; leer = nicht anzeigen. */
    attempts: List<AttemptLine>,
    selectedRun: Int?, onSelectRun: (Int) -> Unit,
    carve: CarveData?, carveGMax: Double,
    modifier: Modifier = Modifier,
    /** Wind (Profil karte="ganz"): die ganze Fahrt grau unter den Laeufen (19.10.2026). */
    ganzeFahrt: Boolean = false,
    /** Tempo-Faerbung in km/h (Profil tempo_skala, Standard 8-25 wie bisher). */
    tempoSkala: Pair<Double, Double> = 8.0 to 25.0,
    /** Wenden (violett) / Halsen (orange) als Marken; voll = auf dem Foil durchgefahren. */
    manoever: List<Manoever> = emptyList(),
    /** SUP (20.10.2026, wie PWA): Sprints je Versuch [[lat,lon],…]; bernsteinfarben bei ganzer Fahrt, sonst
     *  in der gewaehlten Faerbung, mit Versuchsnummer. */
    sprints: List<List<List<Double>>> = emptyList(),
    /** SUP: Orte der Paddelschlaege (Schlag-Erkennung). Nicht leer -> ersetzt die Pump-Marker. */
    schlaege: List<List<Double>> = emptyList(),
    /** Wake thief: Wellenstuecke als breites, halbdurchsichtiges Band. */
    wellen: List<List<List<Double>>> = emptyList(),
    /** Surffoil (Welle, 28.11.2026): Zeitfenster der erkannten Wellen in Session-ms [t0, t0 + dauer]. */
    wellenFenster: List<Pair<Double, Double>> = emptyList(),
    /** Surffoil: Kurven auf der Welle (Bottom-Turn, Cutback, sonst Kurve). */
    wellenKurven: List<WelleOzeanKurve> = emptyList(),
    /** Ebenen ein/aus (Web faf3261c): Wellen-Band, Kurven, Wenden/Halsen. */
    zeigeWellen: Boolean = true, zeigeKurven: Boolean = true, zeigeManoever: Boolean = true,
    /** Spurindex -> Session-ms (indexZuSessionMs); noetig fuer Wellen-Fenster und Kurven. */
    idxMs: (Int) -> Double = { it * 1000.0 },
    /** Gewerteter Sprint-Abschnitt aus einer Sprint-Bestenliste (11.11.2026): Indizes der Spurpunkte; leer = keiner. */
    sprintIdx: List<Int> = emptyList(),
    /** Schild in der Mitte des Sprint-Abschnitts („100 m", „60 s"). */
    sprintSchild: String? = null,
    /** Sprint-Ebene „1 min"/„100 m" (17.11.2026): Spurpunkt-Indizes je Fenster (je Lauf eines); leer = aus. */
    ebeneIdx: List<List<Int>> = emptyList(),
    /** Schild mit dem Wert in der Mitte des Fensters, nur bei gewaehltem Lauf. */
    ebeneSchild: String? = null,
    /** Laeuft die Wiedergabe, zeichnet nur sie (SessionWiedergabe.kt). */
    wiedergabe: Wiedergabe? = null,
    /** Optimales Tempo des Foils (Faerbung OPTIMAL). */
    optimal: Double? = null,
    /** In der Liste gewaehlter Carve: Lila-Band unter seinem Bogen, Karte zoomt hin. */
    carveAlle: CarveData? = null, carveSel: Int? = null,
) {
    val pts = track.points
    val speeds = track.speedsFor(win)
    // Session-ms -> naechster Spurindex (Binaersuche wie Web msZuIdx; die Zeiten steigen mit dem Index).
    fun msZuIdx(ms: Double): Int {
        if (pts.isEmpty()) return 0
        var lo = 0; var hi = pts.size - 1
        while (lo < hi) { val m = (lo + hi) ushr 1; if (idxMs(m) < ms) lo = m + 1 else hi = m }
        return if (lo > 0 && ms - idxMs(lo - 1) < idxMs(lo) - ms) lo - 1 else lo
    }
    fun colorAt(i: Int): Color = when (mode) {
        ColorMode.SPEED -> speedColor((speeds.getOrNull(i) ?: 0.0) * 3.6, tempoSkala)
        ColorMode.HR -> {
            val v = track.hr.getOrNull(i)
            val (lo, hi) = hrRange
            // WEISS = hier wurde kein Puls gemessen (wie PWA und iOS). Stehengebliebene Werte
            // nimmt die Analyse heraus, sie kommen also als null an.
            if (v == null || v <= 0) Color.White else rampColor((v - lo).toDouble() / (hi - lo).coerceAtLeast(1).toDouble())
        }
        ColorMode.PUMP -> {
            val v = track.pumpHz.getOrNull(i)
            val (lo, hi) = pumpRange
            if (v == null) GRAY else rampColor((v - lo) / (hi - lo).coerceAtLeast(1e-6))
        }
        ColorMode.TURNS -> GRAY   // Basis-Track grau; die Carve-Bögen kommen farbig darüber
        ColorMode.OPTIMAL -> optimalColor((speeds.getOrNull(i) ?: 0.0) * 3.6, optimal)
        ColorMode.GLIDES -> GRAY  // wie im Web: Track grau, nur die Gleitphasen cyan darueber
        // Surffoil: auf der Welle magenta, Rauspumpen orange (Zeitfenster der erkannten Wellen, Web b98a2783)
        ColorMode.WELLE -> { val ms = idxMs(i); if (wellenFenster.any { ms >= it.first && ms <= it.second }) WELLE_FARBE else PUMP_RAUS_FARBE }
    }
    MapTiles.MitUmschalter(modifier) { ebene ->
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            // osmdroid raeumt NICHT von selbst auf: eine MapView haelt Kachel-Threads und
            // einen Kachel-Cache, und beides bleibt liegen, wenn Compose die View verwirft.
            // In einer scrollenden Liste heisst das: jedes Rein- und Rausscrollen legt eine neue
            // Karte an, die alte bleibt im Speicher. Jan: „die Spots-Ansicht crasht beim
            // Scrollen" (02.09.). `onDetach()` ist der von osmdroid dafuer vorgesehene Weg.
            onRelease = { it.onDetach() },
            factory = { c ->
                Configuration.getInstance().userAgentValue = c.packageName
                MapView(c).apply {
                    MapTiles.anwenden(this, ebene)
                    setMultiTouchControls(true)
                    controller.setZoom(13.0)
                }
            },
            update = { map ->
                MapTiles.anwenden(map, ebene)
                map.overlays.clear()
                Schutzgebiete.anhaengen(map)   // Schutzgebiete wieder einhaengen (Schutzgebiete.kt)
                val dens = map.context.resources.displayMetrics.density   // px<->dp, sonst zu dünn auf HiDPI
                // Dezente metrische Maßstabsleiste unten links (wie Web-Karte, #15).
                map.overlays.add(ScaleBarOverlay(map).apply {
                    setAlignBottom(true)
                    setScaleBarOffset((10 * dens).toInt(), (10 * dens).toInt())
                })
                if (wiedergabe?.aktiv == true) {
                    val sel = selectedRun?.let { segments.getOrNull(it) }
                    val pumps = if (showPumps && schlaege.isEmpty()) (sel?.let { listOf(it) } ?: segments).flatMap { it.pumpIdx }.toSet() else emptySet()
                    map.overlays.add(WiedergabeOverlay(wiedergabe, { i ->
                        when (mode) {
                            ColorMode.GLIDES -> speedColor((speeds.getOrNull(i) ?: 0.0) * 3.6, tempoSkala)
                            ColorMode.TURNS -> carveAlle?.g?.getOrNull(i)?.let { carveColor(it, carveGMax) } ?: GRAY
                            else -> colorAt(i)
                        }.toArgb()
                    }, pumps, dens))
                    wiedergabe.karten.add(map)
                    // Ausschnitt bleibt, wie er ist — ausser die Karte ist neu (Vollbild waehrend der Wiedergabe): dann auf die abgespielte Spur
                    if (map.tag == null && wiedergabe.liste.isNotEmpty()) {
                        map.tag = "eingepasst"
                        map.einpassen(BoundingBox.fromGeoPoints(wiedergabe.liste.map { wiedergabe.punkte[it] }).increaseByScale(1.3f), 48)
                    }
                    map.invalidate()
                    return@AndroidView
                }
                val allPts = ArrayList<GeoPoint>()
                val selPts = ArrayList<GeoPoint>()
                val carveBogen = carveSel?.let { carveAlle?.arcs?.getOrNull(it) }?.mapNotNull { if (it.size >= 2) GeoPoint(it[0], it[1]) else null }.orEmpty()
                if (carveBogen.size >= 2) map.overlays.add(Polyline(map).apply {
                    setPoints(carveBogen)
                    outlinePaint.color = Color(0xFFD946EF).copy(alpha = 0.6f).toArgb()
                    outlinePaint.strokeWidth = 15f * dens
                    outlinePaint.strokeCap = android.graphics.Paint.Cap.ROUND
                    outlinePaint.strokeJoin = android.graphics.Paint.Join.ROUND
                    infoWindow = null
                })
                // Ohne erkannte Laeufe (GPS-only, grobes FIT-GPS, oder der Detektor fand nichts):
                // die KOMPLETTE Spur zeichnen, damit man die Fahrt trotzdem sieht — wie die PWA.
                // Groessere Lueckenschwelle, weil grobe Trackpunkte weiter auseinanderliegen.
                if (segments.isEmpty()) {
                    for (i in 0 until pts.size - 1) {
                        val a0 = pts[i]; val b0 = pts[i + 1]
                        val pa = GeoPoint(a0.second, a0.first)
                        val pb = GeoPoint(b0.second, b0.first)
                        if (pa.distanceToAsDouble(pb) > 200.0) continue
                        map.overlays.add(Polyline(map).apply {
                            setPoints(listOf(pa, pb))
                            outlinePaint.color = colorAt(i + 1).toArgb()
                            outlinePaint.strokeWidth = 5f * dens
                        })
                        allPts.add(pa); allPts.add(pb)
                    }
                    // Start gruen, Ende rot — dieselben Marken wie im Web (punktMarker teilt sich
                    // die Darstellung mit der Vergleichskarte).
                    if (pts.isNotEmpty()) {
                        map.overlays.add(punktMarker(map, GeoPoint(pts.first().second, pts.first().first),
                            Color(0xFF22C55E), dens, hohl = false))
                        map.overlays.add(punktMarker(map, GeoPoint(pts.last().second, pts.last().first),
                            Color(0xFFEF4444), dens, hohl = false))
                    }
                }
                // Gewerteter Sprint-Abschnitt als weisses, halbtransparentes Band UNTER dem Lauf (Web 5d1f97df/7cc47a32/35833cc5):
                // die gewaehlte Faerbung (Tempo, Puls …) bleibt sichtbar. Vor den Laeufen eingehaengt = darunter gezeichnet.
                val sprintPkte = sprintIdx.mapNotNull { pts.getOrNull(it)?.let { p -> GeoPoint(p.second, p.first) } }
                // Sprint-Ebene: dieselben Baender je Fenster.
                val ebenePkte = ebeneIdx.map { idx -> idx.mapNotNull { pts.getOrNull(it)?.let { p -> GeoPoint(p.second, p.first) } } }
                for (band in ebenePkte + listOf(sprintPkte)) {
                    if (band.size < 2) continue
                    map.overlays.add(Polyline(map).apply {
                        setPoints(band)
                        outlinePaint.color = Color.White.copy(alpha = 0.85f).toArgb()
                        outlinePaint.strokeWidth = 11f * dens
                        outlinePaint.strokeCap = android.graphics.Paint.Cap.ROUND
                        outlinePaint.strokeJoin = android.graphics.Paint.Join.ROUND
                        infoWindow = null
                    })
                }
                // Wellen-Band HINTER der Tempo-/Puls-Faerbung (Web 63fdd188/e958a7b4): vor den Laeufen eingehaengt, breiter als
                // die Spur, damit nur der Rand hervorschaut. Wake thief: Linien ohne Zeit, nur bei allen Laeufen. Surffoil: ueber
                // die ZEIT an die gezeichnete Spur gehaengt und auf den gewaehlten Lauf beschnitten (die Roh-GPS-Linien liegen
                // neben der geglaetteten Spur). Im Farbmodus Welle entfaellt es (die Spur zeigt die Wellen selbst).
                val laufSeg = selectedRun?.let { segments.getOrNull(it) }
                val laufMs = laufSeg?.let { idxMs(it.iStart) to idxMs(it.iEnd) }
                if (mode != ColorMode.WELLE && zeigeWellen) {
                    val baender: List<List<GeoPoint>> = if (wellen.isNotEmpty()) {
                        if (selectedRun == null) wellen.map { ln -> ln.mapNotNull { if (it.size >= 2) GeoPoint(it[0], it[1]) else null } }
                        else emptyList()
                    } else if (pts.isNotEmpty()) wellenFenster.mapNotNull { (a0, b0) ->
                        val a2 = maxOf(a0, laufMs?.first ?: Double.NEGATIVE_INFINITY)
                        val b2 = minOf(b0, laufMs?.second ?: Double.POSITIVE_INFINITY)
                        if (b2 <= a2) null else (msZuIdx(a2)..msZuIdx(b2)).map { GeoPoint(pts[it].second, pts[it].first) }
                    } else emptyList()
                    for (gp in baender) {
                        if (gp.size < 2) continue
                        map.overlays.add(Polyline(map).apply {
                            setPoints(gp)
                            outlinePaint.color = WELLE_FARBE.copy(alpha = 0.6f).toArgb()
                            outlinePaint.strokeWidth = 12f * dens
                            outlinePaint.strokeCap = android.graphics.Paint.Cap.ROUND
                            outlinePaint.strokeJoin = android.graphics.Paint.Join.ROUND
                            infoWindow = null
                        })
                    }
                }
                segments.forEachIndexed { runIdx, seg ->
                    val dim = selectedRun != null && runIdx != selectedRun   // anderer Lauf -> ausgegraut
                    val start = seg.iStart.coerceIn(0, pts.size - 1)
                    val end = seg.iEnd.coerceIn(0, pts.size - 1)
                    for (i in start until end) {
                        // Im Lauf IMMER durchgehend, GPS-Luecken als Kurve (Kurve.kt)
                        val linie = Kurve.abschnitt(pts, i, start, end)
                        val pa = linie.first(); val pb = linie.last()
                        map.overlays.add(Polyline(map).apply {
                            setPoints(linie)
                            outlinePaint.color = if (dim) GRAY.copy(alpha = 0.5f).toArgb() else colorAt(i + 1).toArgb()
                            outlinePaint.strokeWidth = (if (dim) 2.5f else 5f) * dens
                            setOnClickListener { _, _, _ -> onSelectRun(runIdx); true }   // Lauf antippen -> auswählen
                        })
                        allPts.add(pa); allPts.add(pb)
                        if (!dim) { selPts.add(pa); selPts.add(pb) }
                    }
                    // Gleitphasen UNTER den Pump-Markern (wie PWA), nur fuer nicht gedimmte Laeufe — in der TEMPO-Farbe
                    // (Web 12.11.2026, Jan: „dann sieht man wie man langsamer wird im glide, und nicht fix blau").
                    if (showGlides && !dim) {
                        for (g in seg.glides) {
                            if (g.size < 2) continue
                            val i0 = g[0].toInt().coerceIn(0, pts.size - 1)
                            val i1 = maxOf(g[1].toInt(), i0 + 1).coerceIn(0, pts.size - 1)
                            for (i in i0 until i1) {
                                map.overlays.add(Polyline(map).apply {
                                    setPoints(listOf(GeoPoint(pts[i].second, pts[i].first), GeoPoint(pts[i + 1].second, pts[i + 1].first)))
                                    outlinePaint.color = speedColor((speeds.getOrNull(i + 1) ?: 0.0) * 3.6, tempoSkala).toArgb()
                                    outlinePaint.strokeWidth = 6f * dens
                                    outlinePaint.strokeCap = android.graphics.Paint.Cap.ROUND
                                    setOnClickListener { _, _, _ -> onSelectRun(runIdx); true }
                                })
                            }
                        }
                    }
                    // Pump-Marker nur für den (ggf. ausgewählten) Lauf, nicht für gedimmte. Bei SUP stattdessen
                    // die Paddelschlaege (unten), nicht die Pumps der Pump-Erkennung.
                    if (showPumps && !dim && schlaege.isEmpty()) {
                        val dot = pumpDot()
                        for (idx in seg.pumpIdx) {
                            val p = pts.getOrNull(idx) ?: continue
                            map.overlays.add(Marker(map).apply {
                                position = GeoPoint(p.second, p.first)
                                icon = dot
                                setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
                                setInfoWindow(null)
                                setOnMarkerClickListener { _, _ -> true }
                            })
                        }
                    }
                }
                // Wind-Sportarten („Ganze Fahrt"): auch die Stuecke AUSSERHALB der Laeufe, gefaerbt wie
                // die Laeufe — langsame Stuecke erscheinen blau statt als Luecke (Jan, 19.10.2026;
                // vorher grau darunter, kaum zu sehen). Mit ausgewaehltem Lauf gedimmt.
                // NACH den Laeufen -> obendrauf: die langsamen Stuecke liegen fast alle an Lauf-Anfang/-Ende.
                if (ganzeFahrt && segments.isNotEmpty()) {
                    val imLauf = BooleanArray(pts.size)
                    segments.forEach { g ->
                        for (k in g.iStart.coerceAtLeast(0)..g.iEnd.coerceAtMost(pts.size - 1)) imLauf[k] = true
                    }
                    for (i in 0 until pts.size - 1) {
                        if (imLauf[i] && imLauf[i + 1]) continue
                        val pa = GeoPoint(pts[i].second, pts[i].first)
                        val pb = GeoPoint(pts[i + 1].second, pts[i + 1].first)
                        if (pa.distanceToAsDouble(pb) > 200.0) continue
                        map.overlays.add(Polyline(map).apply {
                            setPoints(listOf(pa, pb))
                            outlinePaint.color = if (selectedRun != null) android.graphics.Color.argb(110, 0x64, 0x74, 0x8B)
                                                 else if (mode == ColorMode.WELLE) Color(0xFF334155).toArgb()   // ausserhalb der Laeufe grau
                                                 else colorAt(i + 1).toArgb()
                            outlinePaint.strokeWidth = 4f * dens
                            infoWindow = null
                        })
                        allPts.add(pa); allPts.add(pb)
                    }
                }
                // Wake thief / Surffoil: Wellen-Band steht jetzt VOR den Laeufen (darunter), s. oben.
                // SUP (20.10.2026, wie PWA): Sprints bernsteinfarben (ganze Fahrt) bzw. in der gewaehlten
                // Faerbung (nur Foil, Farbe vom naechsten Track-Punkt), Versuchsnummer am Anfang.
                if (selectedRun == null) sprints.forEachIndexed { nr, ln ->
                    val gp = ln.mapNotNull { if (it.size >= 2) GeoPoint(it[0], it[1]) else null }
                    if (gp.isEmpty()) return@forEachIndexed
                    for (k in 0 until gp.size - 1) {
                        val farbe = if (ganzeFahrt || pts.isEmpty()) Color(0xFFF59E0B) else {
                            val q = gp[k + 1]
                            var best = 0; var bd = Double.MAX_VALUE
                            for (j in pts.indices) {
                                val d = (pts[j].second - q.latitude) * (pts[j].second - q.latitude) +
                                        (pts[j].first - q.longitude) * (pts[j].first - q.longitude)
                                if (d < bd) { bd = d; best = j }
                            }
                            colorAt(best)
                        }
                        map.overlays.add(Polyline(map).apply {
                            setPoints(listOf(gp[k], gp[k + 1]))
                            outlinePaint.color = farbe.toArgb()
                            outlinePaint.strokeWidth = 6f * dens
                            outlinePaint.strokeCap = android.graphics.Paint.Cap.ROUND
                            infoWindow = null
                        })
                    }
                    map.overlays.add(Marker(map).apply {
                        position = gp[0]
                        icon = nummerIcon(map.context, nr + 1, dens)
                        setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
                        setInfoWindow(null)
                        setOnMarkerClickListener { _, _ -> true }
                    })
                }
                // SUP: Paddelschlaege als kleine Punkte (Knopf „Paddelschlaege"), nur ohne ausgewaehlten Lauf.
                if (showPumps && selectedRun == null && schlaege.isNotEmpty()) {
                    val dot = pumpDot()
                    for (p in schlaege) {
                        if (p.size < 2) continue
                        map.overlays.add(Marker(map).apply {
                            position = GeoPoint(p[0], p[1])
                            icon = dot
                            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
                            setInfoWindow(null)
                            setOnMarkerClickListener { _, _ -> true }
                        })
                    }
                }
                // Wenden/Halsen (nur Wind, nur ohne ausgewaehlten Lauf): violett/orange, hohl = abgesetzt.
                if (selectedRun == null && zeigeManoever) manoever.forEach { mv ->
                    val p = pts.getOrNull(mv.i) ?: return@forEach
                    map.overlays.add(punktMarker(map, GeoPoint(p.second, p.first),
                        if (mv.typ == "wende") Color(0xFFA855F7) else Color(0xFFF97316), dens, hohl = !mv.durch))
                }
                // Surffoil: Kurven auf der Welle wie Wenden/Halsen (Bottom-Turn violett, Cutback rot, sonst grau), auf dem
                // Spurpunkt zur selben Zeit; beim gewaehlten Lauf nur die in dessen Zeitfenster (Web e958a7b4). Antippen -> Art · Winkel.
                if (zeigeKurven) wellenKurven.filter { k -> laufMs == null || (k.tMs >= laufMs.first && k.tMs <= laufMs.second) }.forEach { k ->
                    val farbe = WELLEN_KURVE_FARBE[k.typ] ?: WELLEN_KURVE_FARBE.getValue("kurve")
                    val ort = if (pts.isNotEmpty()) pts[msZuIdx(k.tMs)].let { GeoPoint(it.second, it.first) } else GeoPoint(k.lat, k.lon)
                    val name = I18n.t(when (k.typ) { "bottom" -> "sd.legBottom"; "cutback" -> "sd.legCutback"; else -> "sd.legTurn" })
                    map.overlays.add(punktMarker(map, ort, farbe, dens * 0.75f, hohl = false).apply {
                        setOnMarkerClickListener { _, mv ->
                            android.widget.Toast.makeText(mv.context, "$name · ${kotlin.math.round(k.winkel).toInt()}°", android.widget.Toast.LENGTH_SHORT).show()
                            true
                        }
                    })
                }
                // Carve-Bögen (feine 25-Hz-Polylinie je Carve) über dem grauen Basis-Track,
                // Startversuche ZULETZT in die Overlay-Liste: osmdroid zeichnet in dieser
                // Reihenfolge, sie liegen damit ÜBER den Läufen. Ihre Linien sind dünner, ein
                // Lauf würde sie sonst verdecken (Jans Befund im Web, dort eigene Karten-Ebene).
                // Gestrichelt und bernsteinfarben wie in der PWA; außerhalb des ausgewerteten
                // Bereichs dünner gestrichelt.
                for (v in attempts) {
                    val punkte = v.points.mapNotNull { pp ->
                        if (pp.size >= 2) GeoPoint(pp[0], pp[1]) else null
                    }
                    if (punkte.size < 2) continue
                    map.overlays.add(Polyline(map).apply {
                        setPoints(punkte)
                        outlinePaint.color = ATTEMPT_COLOR.toArgb()
                        outlinePaint.strokeWidth = 3f * dens
                        outlinePaint.alpha = if (v.outsideTrim) 150 else 220
                        outlinePaint.pathEffect = android.graphics.DashPathEffect(
                            if (v.outsideTrim) floatArrayOf(2f * dens, 6f * dens)
                            else floatArrayOf(5f * dens, 5f * dens), 0f)
                    })
                }
                // je Segment nach Kurvenlage-g gefärbt (wie PWA). Nur im TURNS-Modus (carve != null).
                if (mode == ColorMode.TURNS && carve != null) {
                    for (arc in carve.arcs) {
                        for (k in 0 until arc.size - 1) {
                            val p0 = arc[k]; val p1 = arc[k + 1]
                            if (p0.size < 3 || p1.size < 3) continue
                            val g0 = GeoPoint(p0[0], p0[1]); val g1 = GeoPoint(p1[0], p1[1])   // [lat,lon,g]
                            map.overlays.add(Polyline(map).apply {
                                setPoints(listOf(g0, g1))
                                outlinePaint.color = carveColor(p1[2], carveGMax).toArgb()
                                outlinePaint.strokeWidth = 6f * dens
                            })
                            allPts.add(g0); allPts.add(g1)
                        }
                    }
                }
                // Sprint-Ebene: Endpunkte je Fenster UEBER dem Track, Schild nur fuer den gewaehlten Lauf.
                for (band in ebenePkte) {
                    if (band.size < 2) continue
                    for (gp in listOf(band.first(), band.last())) {
                        map.overlays.add(Marker(map).apply {
                            position = gp
                            icon = sprintPunkt(map.context, dens)
                            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
                            setInfoWindow(null)
                            setOnMarkerClickListener { _, _ -> true }
                        })
                    }
                    if (selectedRun != null) ebeneSchild?.let { txt ->
                        map.overlays.add(Marker(map).apply {
                            position = band[band.size / 2]
                            icon = sprintSchildIcon(map.context, txt, dens)
                            setAnchor(Marker.ANCHOR_CENTER, 1.35f)
                            setInfoWindow(null)
                            setOnMarkerClickListener { _, _ -> true }
                        })
                    }
                }
                // Start/Ende des Sprint-Abschnitts (kleine magenta Punkte, weisser Rand) und das Schild UEBER dem Track.
                if (sprintPkte.size >= 2) {
                    for (gp in listOf(sprintPkte.first(), sprintPkte.last())) {
                        map.overlays.add(Marker(map).apply {
                            position = gp
                            icon = sprintPunkt(map.context, dens)
                            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
                            setInfoWindow(null)
                            setOnMarkerClickListener { _, _ -> true }
                        })
                    }
                    sprintSchild?.let { txt ->
                        map.overlays.add(Marker(map).apply {
                            position = sprintPkte[sprintPkte.size / 2]
                            icon = sprintSchildIcon(map.context, txt, dens)
                            // unten mittig verankert und etwas hoeher: das Schild steht ueber der Spur (Web offset -10 px)
                            setAnchor(Marker.ANCHOR_CENTER, 1.35f)
                            setInfoWindow(null)
                            setOnMarkerClickListener { _, _ -> true }
                        })
                    }
                }
                // Auf den ausgewählten Lauf zoomen, sonst auf alle Foiling-Läufe.
                val fitPts = if (carveBogen.size >= 2) carveBogen else if (selectedRun != null && selPts.isNotEmpty()) selPts else allPts
                if (fitPts.isNotEmpty()) {
                    val bb = BoundingBox.fromGeoPoints(fitPts)
                    map.einpassen(bb.increaseByScale(1.3f), 48)
                    map.tag = "eingepasst"
                }
                map.invalidate()
            },
        )
    }
}


// Leistungs-Karte: theoretische Pump-Leistung (Watt) bei Ø- und Top-Speed.
@Composable
private fun PowerCard(a: Analysis, foil: Foil, weightKg: Double) {
    val dims = FoilPhysics.FoilDims(foil.spanCm, foil.areaCm2, foil.thicknessMm)
    val rider = FoilPhysics.RiderParams(riderWeight = weightKg)
    val pump = a.avgCadenceHz?.let { FoilPhysics.PumpParams(pumpFreqHz = it) }
    val avgKmh = if ((a.foilingTimeS ?: 0.0) > 0 && a.foilingDistanceM != null)
        a.foilingDistanceM / a.foilingTimeS!! * 3.6 else null
    val topKmh = a.maxSpeedMps?.let { it * 3.6 }
    // Tempo 0 (Session ohne Laeufe) ergibt NaN -> hier stand „NaN W"; iOS stuerzte daran sogar ab
    // (Int(NaN), Peter3 07.10.2026). Nur positive, endliche Werte zeigen.
    fun watt(kmh: Double?): String {
        if (kmh == null || kmh <= 0) return "–"
        val p = FoilPhysics.computeFoilPowerAtSpeed(dims, kmh, rider, pump = pump).power
        return if (p.isFinite()) "%.0f W".format(p) else "–"
    }
    // Erklaerung hinter einem (i) — wie die PWA seit 02.09. (dort dasselbe Popup wie bei
    // „Laeufe/Starts"). Ohne sie ist die Watt-Zahl eine Behauptung: es steht nirgends, mit welchem
    // Gewicht, welcher Geschwindigkeit und welchen Anteilen (Vortrieb + Pump-Traegheit) sie
    // gerechnet ist. Und ohne erkannte Kadenz ist der Traegheitsanteil pauschal.
    var zeigeInfo by remember { mutableStateOf(false) }
    val erklaerung = I18n.t("power.tip")
        .replace("{foil}", "${foil.brand} ${foil.model} ${foil.size}")
        .replace("{weight}", "%.0f".format(weightKg + FoilPhysics.RiderParams().equipmentWeight))
        .replace("{speed}", avgKmh?.let { "%.1f".format(it) } ?: "–")
        .replace("{drag}", "%.0f".format(avgKmh?.let {
            FoilPhysics.computeFoilPowerAtSpeed(dims, it, rider, pump = pump).dragPower } ?: 0.0))
        .replace("{inertia}", "%.0f".format(avgKmh?.let {
            FoilPhysics.computeFoilPowerAtSpeed(dims, it, rider, pump = pump).inertiaPower } ?: 0.0))
        .replace("{note}", if (pump == null) " (${I18n.t("power.estPump")})" else "") +
        (if (foil.thicknessEstimated == true) " · ${I18n.t("power.estimated")}" else "")
    if (zeigeInfo) {
        AlertDialog(
            onDismissRequest = { zeigeInfo = false },
            title = { Text(I18n.t("sd.power")) },
            text = { Text(erklaerung, style = MaterialTheme.typography.bodyMedium) },
            confirmButton = { TextButton(onClick = { zeigeInfo = false }) { Text(I18n.t("common.close")) } },
        )
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${I18n.t("sd.power")} (${foil.brand} ${foil.model} ${foil.size})",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(1f))
                IconButton(onClick = { zeigeInfo = true }, modifier = Modifier.size(28.dp)) {
                    Icon(Icons.Outlined.Info, contentDescription = I18n.t("sd.power"),
                        tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(16.dp))
                }
            }
            Spacer(Modifier.height(6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                Column {
                    Text(watt(avgKmh), style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.primary)
                    Text(I18n.t("sd.atAvg"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Column {
                    Text(watt(topKmh), style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.primary)
                    Text(I18n.t("sd.atTop"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
}

// Läufe-Tabelle: je Foiling-Lauf Distanz/Dauer/Ø-/Top-Speed/Pumps. Zeile antippen -> Lauf auswählen
// (Karte zeigt dann nur diesen farbig); ausgewählte Zeile ist hervorgehoben.
// Beim Besitzer zusätzlich je Zeile „Lauf aussortieren" (Rückfrage) und über der Tabelle der
// Hinweis-Block mit den aussortierten Fenstern + „wieder aufnehmen" — wie PWA (RunsTable).
@Composable
private fun RunsTable(
    segments: List<Segment>,
    selected: Int?,
    sessionId: Int = 0,
    // Puls JE TRACKPUNKT (analysis.track_geojson.properties.hr) — gleiche Reihenfolge und Laenge wie
    // die Koordinaten, und `iStart`/`iEnd` eines Laufs sind Indizes darauf. Daraus rechnet die
    // Tabelle den Hoechstpuls je Lauf selbst; Server und Reanalyse bleiben unangetastet.
    // (`pulsAntwortBpm` im Segment ist der MITTELWERT ueber den Lauf, nicht das Maximum.)
    hr: List<Int?> = emptyList(),
    // Echte Session-ms je Trackpunkt (GET …/track-times), gleich lang wie `hr`. Ohne sie keine
    // Pulsabfall-Spalten: Auto-Pausen lassen Punkte aus, „Index + 60" ist dann nicht 60 s.
    zeiten: List<Long>? = null,
    tempo: List<Double> = emptyList(),   // m/s je Trackpunkt, fuer das Diagramm beim Kuerzen
    excluded: List<List<Long>> = emptyList(),
    // Fremdkraft-Vorschläge der Erkennung v2 (analysis.metrics.fremdkraft_laeufe) + bereits
    // zurückgeholte Fenster (session.fremdkraft_keep). Beides Session-ms.
    poweredRuns: List<FremdkraftLauf> = emptyList(),
    keptWindows: List<List<Long>> = emptyList(),
    canEdit: Boolean = false,
    startedAt: String = "",
    tz: String? = null,
    // „Uhrzeit verbergen" des Besitzers: Laufzeiten relativ zum Start („+12:30") statt als Uhrzeit.
    zeitVerborgen: Boolean = false,
    // Zuschnitt-Beginn und Pausen der Aufnahme — beides braucht es, um aus einer Session-Zeit
    // eine UHRZEIT zu machen (s. Clockmap.kt).
    trimStartMs: Long? = null,
    pausen: List<List<Long>> = emptyList(),
    // Glaettungsfenster der Detailansicht (1/3/5 s) — dieselbe Wahl wie im Geschwindigkeits-
    // diagramm, damit Max/Min in der Tabelle dasselbe zeigen wie die Kurve darueber.
    win: Int = 3,
    // Watt je Lauf; null, wenn Foil-Masse oder Fahrergewicht fehlen -> Spalte entfaellt.
    wattFuer: ((Double, Double?) -> Int?)? = null,
    // Wind mit Foil (Web 18.11.2026): „On-foil segments", zugeklappt, Watt-Spalte heisst „Foil drag".
    zugeklappt: Boolean = false,
    // Ski/Snowboard alpin (Web RunsTable schnee, 05.12.2026): Schwung-Spalten statt Pump-/Gleit-/Foil-Spalten.
    schnee: Boolean = false,
    seil: Boolean = false,   // Seilspringen: Spruenge und Takt statt Strecke und Tempo
    onSaved: (SessionDetail) -> Unit = {},
    onSelect: (Int) -> Unit,
) {
    var offen by rememberSaveable { mutableStateOf(!zugeklappt) }
    val scope = rememberCoroutineScope()
    // Vergleichskorb: die erste Spalte legt EINZELNE LAEUFE hinein (wie die PWA-Lauf-Tabelle).
    val korb by CompareStore.refs.collectAsState()
    // NICHT isSystemInDarkTheme(): ThemeState kann Hell/Dunkel erzwingen (Theme.kt:57-60).
    val dark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val amber = if (dark) AmberOnDark else AmberOnLight
    var busy by remember(sessionId) { mutableStateOf(false) }
    var askExclude by remember(sessionId) { mutableStateOf<Int?>(null) }
    var kuerzen by remember(sessionId) { mutableStateOf<Int?>(null) }
    kuerzen?.let { i -> segments.getOrNull(i) }?.let { g ->
        // Erkannte Grenzen in Session-ms; ohne die Felder (aeltere Auswertung) die Zeit der Spurpunkte
        val von = g.tStartSessionMs?.toLong() ?: zeiten?.getOrNull(g.iStart); val bis = g.tEndSessionMs?.toLong() ?: zeiten?.getOrNull(g.iEnd)
        if (von != null && bis != null && bis > von) LaufKuerzenDialog(sessionId, kuerzen!! + 1, von, bis, zeiten.orEmpty(), tempo, hr, onClose = { kuerzen = null }, onSaved = onSaved)
    }
    var err by remember(sessionId) { mutableStateOf<String?>(null) }

    askExclude?.let { runIdx ->
        AlertDialog(
            onDismissRequest = { askExclude = null },
            title = { Text(I18n.t("sd.excludeRun")) },
            text = { Text(I18n.t("sd.excludeConfirm"), style = MaterialTheme.typography.bodyMedium) },
            confirmButton = {
                TextButton(onClick = {
                    askExclude = null; busy = true
                    scope.launch {
                        try { onSaved(Api.excludeRun(sessionId, runIdx)) }
                        catch (e: Exception) { err = I18n.t("sd.excludeFail") + (e.message ?: "") }
                        finally { busy = false }
                    }
                }) { Text(I18n.t("sd.excludeRun")) }
            },
            dismissButton = { TextButton(onClick = { askExclude = null }) { Text(I18n.t("common.cancel")) } },
        )
    }
    err?.let { msg ->
        AlertDialog(
            onDismissRequest = { err = null },
            text = { Text(msg, style = MaterialTheme.typography.bodyMedium) },
            confirmButton = { TextButton(onClick = { err = null }) { Text(I18n.t("common.close")) } },
        )
    }

    if (excluded.isNotEmpty()) {
        Column(
            Modifier.fillMaxWidth()
                .background(AmberReport.copy(alpha = 0.12f), RoundedCornerShape(12.dp))
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Icon(Icons.Filled.RemoveCircleOutline, contentDescription = null, tint = amber, modifier = Modifier.size(18.dp))
                Text(
                    if (excluded.size == 1) I18n.t("sd.excludedTitleOne")
                    else I18n.t("sd.excludedTitle").replace("{n}", excluded.size.toString()),
                    style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, color = amber,
                )
            }
            Text(I18n.t("sd.excludedHint"), style = MaterialTheme.typography.bodyMedium, color = amber)
            excluded.forEachIndexed { i, win ->
                val from = win.getOrNull(0) ?: 0L
                val to = win.getOrNull(1) ?: from
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${clockAt(startedAt, tz, Clockmap.wanduhrMs(pausen, from), zeitVerborgen)} · ${mmss(((to - from).coerceAtLeast(0L) / 1000.0).toFloat())}",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (canEdit) {
                        Spacer(Modifier.width(4.dp))
                        TextButton(enabled = !busy, onClick = {
                            busy = true
                            scope.launch {
                                try { onSaved(Api.includeRange(sessionId, i)) }
                                catch (e: Exception) { err = I18n.t("sd.excludeFail") + (e.message ?: "") }
                                finally { busy = false }
                            }
                        }) { Text(I18n.t("sd.includeRun")) }
                    }
                }
            }
        }
        Spacer(Modifier.height(8.dp))
    }
    // Fremdkraft-Vorschläge der Erkennung v2: abgetrennte Läufe (Boot/Auto/Motor-Verdacht) mit
    // Grund und Ein-Tipp-Rückholung — Vorschlag, keine stille Löschung. Für ALLE sichtbar
    // (Transparenz, warum die Zahlen so sind), Knöpfe nur mit Bearbeitungsrecht. Wie PWA RunsTable.
    var sepOffen by remember { mutableStateOf(false) }
    // Unter der Laufliste, zugeklappt als eine blaue Zeile (Web, Jan 18.11.2026).
    val zurueckgestellt: @Composable () -> Unit = { if (poweredRuns.isNotEmpty() || keptWindows.isNotEmpty()) {
        Spacer(Modifier.height(8.dp))
        val sky = if (dark) SkyOnDark else SkyOnLight
        // Grund-Text HIER bauen (lokalisiert aus den Messwerten) — metrics.grund ist deutscher
        // Admin-Klartext und erscheint nie in der UI.
        fun poweredWhy(r: FremdkraftLauf): String {
            val dur = Math.round(r.dauerS).toString()
            val kmh = "%.1f".format(r.kmh)
            val hr = r.pulsAntwortBpm
            // Vom Erkennungsmodell aussortiert: eigener Grund — „ohne eigene Kraft" waere fuer einen
            // Gang an Land falsch (wie PWA poweredWhy).
            if (r.quelle == "v3") return I18n.t("v3.sepWhy").replace("{dur}", dur).replace("{kmh}", kmh)
            // Autofahrt (Spitze, Dauer in Minuten) und zu schnell fuer die Sportart (25.10.2026) — wie PWA poweredWhy.
            if (r.quelle == "fahrt") return I18n.t("fahrt.sepWhy").replace("{kmh}", Math.round(r.kmh).toString())
                .replace("{min}", maxOf(1L, Math.round(r.dauerS / 60.0)).toString())
            if (r.quelle == "tempo") return I18n.t("tempo.sepWhy").replace("{kmh}", Math.round(r.kmh).toString())
                .replace("{grenze}", Math.round(r.grenzeKmh ?: 0.0).toString())
            return if (hr != null)
                I18n.t("v2.sepWhyPulse").replace("{dur}", dur).replace("{kmh}", kmh)
                    .replace("{hr}", (if (hr > 0) "+" else "") + Math.round(hr))
            else I18n.t("v2.sepWhy").replace("{dur}", dur).replace("{kmh}", kmh)
        }
        Column(
            Modifier.fillMaxWidth()
                .background(SkyReport.copy(alpha = 0.12f), RoundedCornerShape(12.dp))
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Row(Modifier.fillMaxWidth().clickable { sepOffen = !sepOffen },
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(if (sepOffen) "▾" else "▸", color = sky)
                Icon(Icons.Filled.RemoveCircleOutline, contentDescription = null, tint = sky, modifier = Modifier.size(18.dp))
                Text("${I18n.t("v2.sepTitle")} (${poweredRuns.size + keptWindows.size})", style = MaterialTheme.typography.bodyMedium,
                    fontWeight = FontWeight.SemiBold, color = sky)
            }
            if (!sepOffen) return@Column
            if (poweredRuns.isNotEmpty()) {
                Text(I18n.t("v2.sepIntro"), style = MaterialTheme.typography.bodyMedium, color = sky)
            }
            poweredRuns.forEach { r ->
                Column {
                    Text("${clockAt(startedAt, tz, Clockmap.wanduhrMs(pausen, r.tStartMs), zeitVerborgen)} · ${poweredWhy(r)}",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (canEdit) {
                        TextButton(enabled = !busy, onClick = {
                            busy = true
                            scope.launch {
                                try { onSaved(Api.keepPoweredRun(sessionId, r.tStartMs, r.tEndMs, keep = true)) }
                                catch (e: Exception) { err = I18n.t("sd.excludeFail") + (e.message ?: "") }
                                finally { busy = false }
                            }
                        }) { Text(I18n.t("v2.keep")) }
                    }
                }
            }
            keptWindows.forEach { win ->
                val from = win.getOrNull(0) ?: 0L
                val to = win.getOrNull(1) ?: from
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${clockAt(startedAt, tz, Clockmap.wanduhrMs(pausen, from), zeitVerborgen)} · ${mmss(((to - from).coerceAtLeast(0L) / 1000.0).toFloat())} · ${I18n.t("v2.keptLabel")}",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (canEdit) {
                        Spacer(Modifier.width(4.dp))
                        TextButton(enabled = !busy, onClick = {
                            busy = true
                            scope.launch {
                                try { onSaved(Api.keepPoweredRun(sessionId, from, to, keep = false)) }
                                catch (e: Exception) { err = I18n.t("sd.excludeFail") + (e.message ?: "") }
                                finally { busy = false }
                            }
                        }) { Text(I18n.t("v2.unkeep")) }
                    }
                }
            }
        }
    } }
    if (segments.isEmpty()) { zurueckgestellt(); return }
    // Hoechstpuls im Lauf, aus dem Puls je Trackpunkt (Wunsch eines Nutzers, 15.08.).
    // Identische Logik wie die PWA: ueber iStart..iEnd laufen, Nullen und 0-Werte ignorieren.
    val maxHrImLauf: (Segment) -> Int? = { seg ->
        if (hr.isEmpty()) null else {
            var m = 0
            var i = maxOf(0, seg.iStart)
            val bis = minOf(seg.iEnd, hr.size - 1)
            while (i <= bis) { hr[i]?.let { if (it > m) m = it }; i++ }
            if (m > 0) m else null
        }
    }
    // Alle GEMESSENEN Pulswerte im Lauf (Nullen/0 raus) — daraus Start/Durchschnitt/Ende
    // (Jan, 26.09.2026, wie die PWA). Start/Ende = erster/letzter gemessene Wert, nicht
    // hr[iStart]: am Laufanfang fehlt der Puls oft ein paar Sekunden.
    val hrWerteImLauf: (Segment) -> List<Int> = { seg ->
        if (hr.isEmpty()) emptyList() else {
            val out = ArrayList<Int>()
            var i = maxOf(0, seg.iStart)
            val bis = minOf(seg.iEnd, hr.size - 1)
            while (i <= bis) { hr[i]?.let { if (it > 0) out.add(it) }; i++ }
            out
        }
    }
    // Pulsabfall nach dem Lauf (Heart Rate Recovery; Wunsch eines Nutzers, Jan 14.10.2026, wie die
    // PWA `hrDrop`): Hoechstpuls des Laufs minus Puls 60 bzw. 120 s nach Laufende. null („–"), wenn
    // dort kein Messwert liegt (±5 s: Auto-Pause, Uhr nicht am Arm, Aufnahme zu Ende) oder der
    // naechste Lauf vorher beginnt — dann steigt der Puls schon wieder.
    val chrono = segments.sortedBy { it.iStart }
    val hrAbfall: (Segment, Int) -> Int? = abfall@{ seg, sek ->
        val z = zeiten
        if (z == null || hr.isEmpty() || seg.iEnd < 0 || seg.iEnd >= z.size) return@abfall null
        val ziel = z[seg.iEnd] + sek * 1000L
        val naechster = chrono.firstOrNull { it.iStart > seg.iEnd }
        if (naechster != null && naechster.iStart < z.size && z[naechster.iStart] <= ziel) return@abfall null
        var best: Int? = null
        var abst = 5001L
        var i = seg.iEnd + 1
        while (i < z.size && z[i] <= ziel + 5000) {
            val d = kotlin.math.abs(z[i] - ziel)
            val v = hr.getOrNull(i)
            if (d < abst && v != null && v > 0) { abst = d; best = v }
            i++
        }
        val top = maxHrImLauf(seg)
        if (best != null && top != null) top - best else null
    }
    // Spalte nur zeigen, wenn wenigstens EIN Lauf einen Puls hat — sonst steht eine Spalte voller
    // Striche und nimmt auf dem Handy Platz weg (genauso macht es die PWA mit `hasHr`).
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            if (zugeklappt) {
                Text("${if (offen) "▾" else "▸"} ${I18n.t("sd.foilSegmentsTitle").replace("{count}", segments.size.toString())}",
                    style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.clickable { offen = !offen }.padding(vertical = 4.dp))
                if (!offen) return@Column
            } else {
                val auf = segments.count { it.istAufstieg }
                Text(if (auf > 0) "${I18n.t("sd.descents")} (${segments.size - auf}) · ${I18n.t("sd.climbs")} ($auf)"
                     else "${I18n.t(if (seil) "sd.seilStreaks" else if (schnee) "sd.descents" else "home.runs")} (${segments.size})", style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Spacer(Modifier.height(6.dp))
            // WAAGERECHT SCROLLBAR mit FESTEN Spaltenbreiten. Vorher standen hier sechs bis
            // sieben Spalten mit weight() und ohne Scroll — sieben der dreizehn PWA-Spalten
            // fehlten damit ganz (Jans Meldung 18.08.). Gewichte gehen bei Scroll nicht: der
            // Inhalt ist dann breiter als der Container, und Kopf und Zellen muessen exakt
            // dieselbe Breite haben, sonst laufen sie auseinander.
            val spalten = laufSpalten(segments, win, wattFuer, maxHrImLauf, hrWerteImLauf, hrAbfall, startedAt, tz,
                                      trimStartMs, pausen, zeitVerborgen, schnee, seil)
                .map { if (zugeklappt && it.key == "power") it.copy(kopf = I18n.t("sd.colFoilDrag")) else it }
            // Sortieren per Tipp auf die Spaltenueberschrift, wie die PWA (Wunsch eines Fahrers,
            // 10.10.2026): erster Tipp aufsteigend, zweiter absteigend; „#" stellt die
            // Laufreihenfolge wieder her. Fehlende Werte stehen immer unten, Gleichstand bleibt in
            // Laufreihenfolge. Die Zeilen behalten ihren Lauf-Index — Auswahl, Vergleich und
            // Aussortieren haengen am Lauf, nicht an der Position. Nur Bildschirm-Zustand.
            var sortKey by remember { mutableStateOf<String?>(null) }
            var sortAsc by remember { mutableStateOf(true) }
            val sortSpalte = spalten.firstOrNull { it.key == sortKey }
            val order = if (sortSpalte == null) segments.zeitfolge() else {
                val werte = segments.map { sortSpalte.sortWert(it) }
                segments.indices.sortedWith { a, b ->
                    val va = werte[a]
                    val vb = werte[b]
                    if (va == null || vb == null) {
                        if (va == null) (if (vb == null) a - b else 1) else -1
                    } else {
                        val c = if (sortAsc) va.compareTo(vb) else vb.compareTo(va)
                        if (c != 0) c else a - b
                    }
                }
            }
            val sortBy: (String?) -> Unit = { k ->
                if (k == null) { sortKey = null; sortAsc = true }
                else if (sortKey == k) sortAsc = !sortAsc
                else { sortKey = k; sortAsc = true }
            }
            val hScroll = rememberScrollState()
            Column(Modifier.horizontalScroll(hScroll)) {
                Row(Modifier.padding(horizontal = 4.dp), verticalAlignment = Alignment.Bottom) {
                    // Kopf der Vergleichs-Spalte: nur ein Symbol, wie in der PWA.
                    Icon(Icons.Filled.CompareArrows, contentDescription = null,
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.width(32.dp).size(16.dp))
                    Text("#", style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.width(28.dp).clickable { sortBy(null) })
                    spalten.forEach { sp ->
                        val aktiv = sp.key == sortKey
                        Text(if (aktiv) sp.kopf + (if (sortAsc) " ▲" else " ▼") else sp.kopf,
                            style = MaterialTheme.typography.labelSmall, maxLines = 2,
                            color = if (aktiv) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.width(sp.breite.dp).clickable { sortBy(sp.key) }.padding(end = 6.dp))
                    }
                    // Kopf der Aussortier-Spalte: nur Platzhalter, damit die Zellen darunter passen.
                    if (canEdit) Spacer(Modifier.width(if (zeiten != null) 72.dp else 36.dp))
                }
                // `i` ist der Lauf-Index (nicht die Zeilenposition) — alles in der Zeile haengt daran.
                order.forEach { i ->
                    val seg = segments[i]
                    val sel = selected == i
                    Row(
                        Modifier.padding(top = 4.dp)
                            .clip(RoundedCornerShape(6.dp))
                            .background(if (sel) MaterialTheme.colorScheme.primary.copy(alpha = 0.16f) else Color.Transparent)
                            .clickable { onSelect(i) }
                            .padding(vertical = 4.dp, horizontal = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        // Diesen EINEN Lauf in den Korb legen bzw. herausnehmen. Eigener Knopf,
                        // damit der Tap nicht die Zeilen-Auswahl umschaltet.
                        val ref = CompareRef(sessionId, i)
                        val drin = ref in korb
                        IconButton(onClick = { CompareStore.toggle(ref) }, modifier = Modifier.size(32.dp)) {
                            Icon(Icons.Filled.CompareArrows,
                                contentDescription = I18n.t(if (drin) "compare.remove" else "compare.add"),
                                tint = if (drin) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(16.dp))
                        }
                        Text(segments.laufNr(i), style = MaterialTheme.typography.bodySmall,
                            color = if (sel) MaterialTheme.colorScheme.primary else Color.Unspecified, maxLines = 1, softWrap = false,
                            modifier = Modifier.width(28.dp))
                        spalten.forEach { sp ->
                            Text(sp.wert(seg), style = MaterialTheme.typography.bodySmall, maxLines = 1,
                                color = if (sel) MaterialTheme.colorScheme.primary else Color.Unspecified,
                                modifier = Modifier.width(sp.breite.dp).padding(end = 6.dp))
                        }
                        // Aufstiege sind gerechnet, nicht erkannt: kein Aussortieren/Kuerzen (Web)
                        if (canEdit && !seg.istAufstieg && zeiten != null) {
                            IconButton(enabled = !busy, onClick = { kuerzen = i }, modifier = Modifier.size(36.dp)) {
                                Icon(Icons.Filled.ContentCut, contentDescription = I18n.t("sd.trimRun"),
                                    tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(16.dp))
                            }
                        }
                        if (canEdit && !seg.istAufstieg) {
                            IconButton(enabled = !busy, onClick = { askExclude = i }, modifier = Modifier.size(36.dp)) {
                                Icon(Icons.Filled.RemoveCircleOutline, contentDescription = I18n.t("sd.excludeRun"),
                                    tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
        }
    }
    zurueckgestellt()
}

/**
 * Eine Spalte der Lauf-Tabelle: Sortier-Schluessel, Kopf, feste Breite in dp, Sortierwert (die
 * rohe Zahl, nicht der formatierte Text; null = fehlt, steht immer unten), Zellwert.
 */
private data class LaufSpalte(
    val key: String,
    val kopf: String,
    val breite: Int,
    val sortWert: (Segment) -> Double?,
    val wert: (Segment) -> String,
)

/**
 * Die dreizehn Spalten der PWA-Lauf-Tabelle, in derselben Reihenfolge und mit denselben
 * Bedingungen (`hasPump` / `hasHr` / `showPower`): eine Spalte erscheint nur, wenn wenigstens EIN
 * Lauf sie fuellt — sonst stehen dort nur Striche und nehmen Breite weg.
 */
private fun laufSpalten(
    segments: List<Segment>,
    win: Int,
    wattFuer: ((Double, Double?) -> Int?)?,
    maxHr: (Segment) -> Int?,
    hrWerte: (Segment) -> List<Int>,
    hrAbfall: (Segment, Int) -> Int?,
    startedAt: String,
    tz: String?,
    trimStartMs: Long?,
    pausen: List<List<Long>>,
    zeitVerborgen: Boolean = false,
    schnee: Boolean = false,
    seil: Boolean = false,
): List<LaufSpalte> {
    val einheit = PumpUnit.unitLabel()
    // Die PWA-Keys tragen Platzhalter ({win}, {unit}); I18n.t kennt keine Interpolation.
    fun k(key: String) = I18n.t(key).replace("{win}", win.toString()).replace("{unit}", einheit)
    val hatPump = segments.any { it.avgPumpHz != null && (it.pumps ?: 0) > 0 }
    val zeigeMaxHr = segments.any { maxHr(it) != null }
    // Wie `hasDrop` in der PWA: nur, wenn wenigstens ein Lauf einen Wert hat.
    val zeigeAbfall = zeigeMaxHr && segments.any { hrAbfall(it, 60) != null || hrAbfall(it, 120) != null }
    // „−23 bpm" fuer einen Abfall, „+8 bpm" fuer einen Anstieg (wie die PWA).
    fun abfall(v: Int?) = if (v == null) "–" else "${if (v > 0) "−" else if (v < 0) "+" else ""}${kotlin.math.abs(v)} bpm"
    val zeigeWatt = wattFuer != null && segments.any { wattFuer(it.avgSpeedMps, it.avgPumpHz) != null }
    fun eine(v: Double?) = if (v == null) "–" else "%.1f".format(v)
    if (seil) return buildList {
        fun puls(v: Double?) = v?.let { "${Math.round(it)} bpm" } ?: "–"
        add(LaufSpalte("start", k("sd.colStart"), 68, { it.tStartMs }) { seg ->
            Clockmap.laufUhrzeitMs(seg, trimStartMs, pausen)?.let { clockAt(startedAt, tz, it, zeitVerborgen) } ?: "–" })
        add(LaufSpalte("spruenge", k("sd.seilJumps"), 66, { it.spruenge?.toDouble() }) { seg -> seg.spruenge?.toString() ?: "–" })
        add(LaufSpalte("duration", k("sd.colDuration"), 56, { it.durationS }) { seg -> fmtLaufDauer(seg.durationS) })
        add(LaufSpalte("takt", k("sd.swRhythm") + " (/min)", 72, { it.taktMin }) { seg -> seg.taktMin?.let { "${Math.round(it)}" } ?: "–" })
        add(LaufSpalte("seilHr", k("sd.colHrAvg"), 62, { it.hrAvg }) { seg -> puls(seg.hrAvg) })
        add(LaufSpalte("seilHrMax", k("sd.colMaxHr"), 62, { it.hrMax }) { seg -> puls(seg.hrMax) })
    }
    if (schnee) return schneeSpalten(segments, win, hrWerte, startedAt, tz, trimStartMs, pausen, zeitVerborgen)
    return buildList {
        add(LaufSpalte("start", k("sd.colStart"), 68, { it.tStartMs }) { seg ->
            Clockmap.laufUhrzeitMs(seg, trimStartMs, pausen)?.let { clockAt(startedAt, tz, it, zeitVerborgen) } ?: "–"
        })
        // Distanz in Metern, auch oberhalb von 1000 — wie die PWA (Math.round + " m").
        add(LaufSpalte("distance", k("sd.colDistance"), 62, { it.distanceM }) { seg -> "%.0f m".format(seg.distanceM) })
        add(LaufSpalte("duration", k("sd.colDuration"), 56, { it.durationS }) { seg ->
            fmtLaufDauer(seg.durationS)
        })
        add(LaufSpalte("avg", k("sd.colAvg"), 54, { it.avgSpeedMps }) { seg -> eine(seg.avgSpeedMps * 3.6) })
        add(LaufSpalte("max", k("sd.colMax"), 64, { it.fenster(win, "max") }) { seg -> eine(seg.fenster(win, "max")?.times(3.6)) })
        add(LaufSpalte("min", k("sd.colMin"), 64, { it.fenster(win, "min") }) { seg -> eine(seg.fenster(win, "min")?.times(3.6)) })
        if (zeigeWatt) add(LaufSpalte("power", k("sd.colPower"), 58,
            { wattFuer!!(it.avgSpeedMps, it.avgPumpHz)?.toDouble() }) { seg ->
            wattFuer!!(seg.avgSpeedMps, seg.avgPumpHz)?.let { "$it W" } ?: "–"
        })
        // „–" auch fuer null: Lauf ohne Beschleunigungswerte (Segment.accelFehlt), nichts gemessen.
        add(LaufSpalte("pumps", k("sd.colPumps"), 52, { it.pumps?.toDouble() }) { seg -> seg.pumps?.takeIf { it > 0 }?.toString() ?: "–" })
        if (hatPump) {
            add(LaufSpalte("distPerPump", k("sd.colDistPerPump"), 70,
                { s -> s.pumps?.takeIf { it > 0 }?.let { s.distanceM / it } }) { seg ->
                seg.pumps?.takeIf { it > 0 }?.let { "%.1f m".format(seg.distanceM / it) } ?: "–"
            })
            add(LaufSpalte("avgPump", k("sd.colAvgPump"), 62, { it.avgPumpHz }) { seg -> PumpUnit.fmtValue(seg.avgPumpHz) })
            add(LaufSpalte("pumpMax", k("sd.colPumpMaxMin"), 84, { it.maxPumpHz }) { seg ->
                PumpUnit.fmtValue(seg.maxPumpHz) + " / " + PumpUnit.fmtValue(seg.minPumpHz)
            })
        }
        // Takt laut Uhr je Lauf (Suunto, Web 6b7055ae): nur ohne eigene Pump-Werte.
        if (!hatPump && segments.any { it.uhrTaktMin != null }) {
            add(LaufSpalte("uhrTakt", I18n.t("sd.taktUhr") + " ($einheit)", 70, { it.uhrTaktMin }) { seg ->
                PumpUnit.fmtValue(seg.uhrTaktMin?.div(60.0))
            })
        }
        // Puls: Start, Durchschnitt, Max., Ende — Reihenfolge wie in der PWA (26.09.2026).
        if (zeigeMaxHr) {
            add(LaufSpalte("hrStart", k("sd.colHrStart"), 62, { hrWerte(it).firstOrNull()?.toDouble() }) { seg -> hrWerte(seg).firstOrNull()?.let { "$it bpm" } ?: "–" })
            add(LaufSpalte("hrAvg", k("sd.colHrAvg"), 62,
                { s -> hrWerte(s).takeIf { it.isNotEmpty() }?.average() }) { seg ->
                hrWerte(seg).takeIf { it.isNotEmpty() }?.let { "${Math.round(it.average())} bpm" } ?: "–"
            })
            add(LaufSpalte("hrMax", k("sd.colMaxHr"), 62, { maxHr(it)?.toDouble() }) { seg ->
                maxHr(seg)?.let { "$it bpm" } ?: "–"
            })
            add(LaufSpalte("hrEnd", k("sd.colHrEnd"), 62, { hrWerte(it).lastOrNull()?.toDouble() }) { seg -> hrWerte(seg).lastOrNull()?.let { "$it bpm" } ?: "–" })
        }
        if (zeigeAbfall) {
            for (sek in listOf(60, 120)) {
                add(LaufSpalte("hrDrop$sek", I18n.t("sd.colHrDrop").replace("{s}", sek.toString()), 72,
                    { hrAbfall(it, sek)?.toDouble() }) { seg -> abfall(hrAbfall(seg, sek)) })
            }
        }
        add(LaufSpalte("glide", k("sd.colGlide"), 68, { it.longestGlideS }) { seg -> seg.longestGlideS?.let { "%.1f s".format(it) } ?: "–" })
    }
}

/**
 * Lauf-Tabelle bei Ski/Snowboard alpin (Web RunsTable schnee, 05.12.2026): Start, Strecke, Dauer, Tempo, Schwuenge
 * „13 (5 L / 8 R)", Ø Radius, Last max/Ø (g mit Schwerkraft, Beschleunigung vor GPS), Schwuenge je Minute und Ø Puls.
 * Pump-, Gleit-, Leistungs- und Mindesttempo-Spalten gibt es hier nicht. Eine Schwung-Spalte erscheint nur, wenn
 * wenigstens ein Lauf sie fuellt.
 */
private fun schneeSpalten(
    segments: List<Segment>,
    win: Int,
    hrWerte: (Segment) -> List<Int>,
    startedAt: String,
    tz: String?,
    trimStartMs: Long?,
    pausen: List<List<Long>>,
    zeitVerborgen: Boolean,
): List<LaufSpalte> {
    fun k(key: String) = I18n.t(key).replace("{win}", win.toString())
    fun eine(v: Double?) = if (v == null) "–" else "%.1f".format(v)
    fun g2(v: Double?) = if (v == null) "–" else "%.2f g".format(v)
    // Ø Puls je Lauf aus dem Track, sonst der Mittelwert der Erkennung (Web hrAvgSchnee).
    val hrAvg: (Segment) -> Double? = { s -> hrWerte(s).takeIf { it.isNotEmpty() }?.average() ?: s.v2HrBpm }
    return buildList {
        add(LaufSpalte("start", k("sd.colStart"), 68, { it.tStartMs }) { seg ->
            Clockmap.laufUhrzeitMs(seg, trimStartMs, pausen)?.let { clockAt(startedAt, tz, it, zeitVerborgen) } ?: "–"
        })
        add(LaufSpalte("distance", k("sd.colDistance"), 62, { it.distanceM }) { seg -> "%.0f m".format(seg.distanceM) })
        add(LaufSpalte("duration", k("sd.colDuration"), 56, { it.durationS }) { seg -> fmtLaufDauer(seg.durationS) })
        add(LaufSpalte("avg", k("sd.colAvg"), 54, { it.avgSpeedMps }) { seg -> eine(seg.avgSpeedMps * 3.6) })
        add(LaufSpalte("max", k("sd.colMax"), 64, { it.fenster(win, "max") }) { seg -> eine(seg.fenster(win, "max")?.times(3.6)) })
        if (segments.any { it.swN != null }) add(LaufSpalte("swN", I18n.t("sd.swTurns"), 104, { it.swN?.toDouble() }) { seg ->
            val n = seg.swN
            if (n == null) "–"
            else if (seg.swL != null && seg.swR != null)
                "$n (" + I18n.t("sd.swLR").replace("{l}", "${seg.swL}").replace("{r}", "${seg.swR}") + ")"
            else "$n"
        })
        if (segments.any { it.swRadiusM != null }) add(LaufSpalte("swR", I18n.t("sd.swRadius") + " (m)", 64, { it.swRadiusM }) { seg ->
            seg.swRadiusM?.let { "${Math.round(it)}" } ?: "–"
        })
        if (segments.any { it.swLastMaxWert() != null }) add(LaufSpalte("swLastMax", I18n.t("sd.swMaxLoad"), 66,
            { it.swLastMaxWert() }) { seg -> g2(seg.swLastMaxWert()) })
        if (segments.any { it.swLastMittelWert() != null }) add(LaufSpalte("swLastMittel", I18n.t("sd.swMeanLoad"), 66,
            { it.swLastMittelWert() }) { seg -> g2(seg.swLastMittelWert()) })
        if (segments.any { it.istAufstieg }) {
            // Skitour mit Vorzeichen: bergauf +, bergab −; dazu Hoehenmeter je Stunde (Web tour)
            fun vz(v: Double?): String = v?.let { x -> Math.round(x).let { r -> (if (r > 0) "+" else if (r < 0) "−" else "") + kotlin.math.abs(r) } } ?: "–"
            val hm: (Segment) -> Double? = { it.hm ?: it.swHmAb?.let { v -> -v } }
            val pct: (Segment) -> Double? = { it.steigungPct ?: it.swGefaellePct?.let { v -> -v } }
            add(LaufSpalte("swHm", I18n.t("sd.colElev") + " (m)", 66, hm) { seg -> vz(hm(seg)) })
            add(LaufSpalte("swGef", I18n.t("sd.colGrade") + " (%)", 66, pct) { seg -> vz(pct(seg)) })
            add(LaufSpalte("hmh", "m/h", 50, { it.hmH }) { seg -> seg.hmH?.let { "${Math.round(it)}" } ?: "–" })
        } else if (segments.any { it.swHmAb != null }) {
            add(LaufSpalte("swHm", I18n.t("sd.colHm"), 58, { it.swHmAb }) { seg -> seg.swHmAb?.let { "${Math.round(it)} m" } ?: "–" })
            add(LaufSpalte("swGef", I18n.t("sd.colSlope"), 66, { it.swGefaellePct }) { seg -> seg.swGefaellePct?.let { "%.1f".format(it) } ?: "–" })
        }
        if (segments.any { it.swProMin != null }) add(LaufSpalte("swPm", I18n.t("sd.swRhythm") + " (/min)", 70, { it.swProMin }) { seg ->
            eine(seg.swProMin)
        })
        if (segments.any { hrAvg(it) != null }) add(LaufSpalte("hrAvg", k("sd.colHrAvg"), 62, hrAvg) { seg ->
            hrAvg(seg)?.let { "${Math.round(it)} bpm" } ?: "–"
        })
    }
}

// Uhrzeit (HH:mm:ss) in der Ortszeit des Spots für einen Zeitpunkt „ms ab Session-Start".
// Fallback ohne tz: der Offset aus dem ISO-String der Startzeit (wie TimeFmt/web).
// relativ = „Uhrzeit verbergen" des Besitzers: Zeit ab Start („+12:30", „+1:02:05") wie Web relZeit.
private val CLOCK_HMS = java.time.format.DateTimeFormatter.ofPattern("HH:mm:ss")
private fun clockAt(startedAt: String, tz: String?, offsetMs: Long, relativ: Boolean = false): String {
    if (relativ) return relZeit(offsetMs)
    val start = try { java.time.OffsetDateTime.parse(startedAt) } catch (_: Exception) { return "–" }
    val zone: java.time.ZoneId =
        (if (!tz.isNullOrBlank()) try { java.time.ZoneId.of(tz) } catch (_: Exception) { null } else null) ?: start.offset
    return start.toInstant().plusMillis(offsetMs).atZone(zone).format(CLOCK_HMS)
}

// Eine Kennzahl-Kachel; runIdx != null => an einen Lauf gebunden (anklickbar -> Lauf auswählen).
private data class StatItem(val label: String, val value: String, val runIdx: Int? = null,
                            /** Erklaertext hinter einem (i) — z. B. was als Startversuch zaehlt. */
                            val info: String? = null,
                            /** Kleine Zeile unter der Beschriftung — z. B. „gesamt 142" beim Foil-Puls. */
                            val sub: String? = null,
                            /** Tippen schaltet auf diese Kachel um und zurueck (Puls: Ø auf dem Foil <-> Ø gesamt, Web PulsStat);
                             *  nicht gemerkt. */
                            val umschalt: StatItem? = null)

// Fahrten (Wind): eine Zeile je Fahrt — Dauer, Gesamtstrecke, davon auf dem Foil, Laeufe (wie Web).
/** Eine Spalte der Sportart-Tabellen: Sortierwert (null = nicht sortierbar) und Zelltext je Zeile. */
private class SortSpalte(val label: String, val breite: Int, val wert: ((Int) -> Double?)?, val zelle: (Int) -> String,
                         val farbe: ((Int) -> Color?)? = null)

/**
 * Sortierbare Tabelle fuer die Sportart-Tabellen (Fahrten, Paddle-up-Versuche; 20.10.2026, wie PWA SortTabelle):
 * Ueberschrift antippen -> aufsteigend, nochmal -> absteigend, „#" stellt die Reihenfolge wieder her; fehlende
 * Werte immer unten. Die Zeile behaelt ihre Nummer. Breite Tabellen scrollen waagrecht.
 */
@Composable
private fun SortTabelle(titel: String, n: Int, spalten: List<SortSpalte>) {
    var sortKey by remember { mutableStateOf<Int?>(null) }
    var auf by remember { mutableStateOf(true) }
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val reihen = (0 until n).toMutableList()
    sortKey?.let { k ->
        val f = spalten[k].wert ?: return@let
        reihen.sortWith { a, b ->
            val va = f(a); val vb = f(b)
            when {
                va == null && vb == null -> a - b
                va == null -> 1
                vb == null -> -1
                else -> (if (auf) va.compareTo(vb) else vb.compareTo(va)).takeIf { it != 0 } ?: (a - b)
            }
        }
    }
    Text(titel, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 12.dp))
    Card(Modifier.fillMaxWidth().padding(top = 4.dp)) {
        Column(Modifier.horizontalScroll(rememberScrollState()).padding(10.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Row {
                Text("#", Modifier.width(28.dp).clickable { sortKey = null; auf = true }, textAlign = TextAlign.End,
                    color = grau, style = MaterialTheme.typography.labelSmall)
                spalten.forEachIndexed { k, sp ->
                    val aktiv = sortKey == k
                    Text(sp.label + (if (aktiv) (if (auf) " ▲" else " ▼") else ""),
                        Modifier.width(sp.breite.dp).padding(start = 8.dp)
                            .then(if (sp.wert != null) Modifier.clickable { if (aktiv) auf = !auf else { sortKey = k; auf = true } } else Modifier),
                        textAlign = TextAlign.End, style = MaterialTheme.typography.labelSmall,
                        color = if (aktiv) Color(0xFF22D3EE) else grau, maxLines = 2)
                }
            }
            reihen.forEach { i ->
                Row {
                    Text("${i + 1}", Modifier.width(28.dp), textAlign = TextAlign.End, color = grau)
                    spalten.forEach { sp ->
                        Text(sp.zelle(i), Modifier.width(sp.breite.dp).padding(start = 8.dp), textAlign = TextAlign.End,
                            color = sp.farbe?.invoke(i) ?: MaterialTheme.colorScheme.onSurface, maxLines = 1, softWrap = false)
                    }
                }
            }
        }
    }
}

@Composable
private fun FahrtenKarte(fahrten: List<Fahrt>, jeFahrt: List<ManoeverFahrt> = emptyList(), sport: String? = null,
                         ohneFoil: Boolean = false) {
    // Sortierbare Tabelle unter der Karte (20.10.2026, wie PWA): Downwind mit A->B, Wind mit den Kennzahlen je Fahrt.
    val ab = fahrten.any { it.abM != null }
    val m = fahrten.map { f -> jeFahrt.firstOrNull { it.tStartMs == f.tStartMs } }
    val mitWind = m.any { it != null }
    fun km(v: Double?) = v?.let { "%.1f".format(it / 1000.0) } ?: "–"
    val spalten = buildList {
        add(SortSpalte(I18n.t("sd.colDuration"), 76, { fahrten[it].dauerS }, { fmtLaufDauer(fahrten[it].dauerS) }))
        add(SortSpalte(I18n.t("sd.colDistance") + " km", 66, { fahrten[it].streckeM }, { km(fahrten[it].streckeM) }))
        if (!ohneFoil) add(SortSpalte("Foil km", 56, { fahrten[it].foilM }, { km(fahrten[it].foilM) }))
        add(SortSpalte(I18n.t("stat.runs"), 48, { fahrten[it].laeufe.toDouble() }, { "${fahrten[it].laeufe}" }))
        if (ab) {
            add(SortSpalte("A→B km", 60, { fahrten[it].abM }, { km(fahrten[it].abM) }))
            add(SortSpalte("A→B km/h", 66, { fahrten[it].abKmh }, { fahrten[it].abKmh?.let { v -> "%.1f".format(v) } ?: "–" }))
            if (!ohneFoil) add(SortSpalte("Foil %", 50, { fahrten[it].foilAnteil }, { fahrten[it].foilAnteil?.let { v -> "${kotlin.math.round(v * 100).toInt()} %" } ?: "–" }))
        }
        // Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km je Fahrt
        if (fahrten.any { it.schnellste1000 != null }) {
            add(SortSpalte("1 km", 56, { fahrten[it].schnellste1000?.s }, { fahrten[it].schnellste1000?.let { v -> fmtLaufDauer(v.s) } ?: "–" }))
            if (fahrten.any { it.schnellste10000 != null })
                add(SortSpalte("10 km", 64, { fahrten[it].schnellste10000?.s }, { fahrten[it].schnellste10000?.let { v -> fmtLaufDauer(v.s) } ?: "–" }))
        }
        if (mitWind) {
            // Ohne Foil nur die Anzahl (es gibt kein „auf dem Foil durchgefahren")
            if (ohneFoil) {
                add(SortSpalte(I18n.t("sd.tacks"), 72, { m[it]?.wende?.toDouble() }, { m[it]?.let { x -> if (x.wende > 0) "${x.wende}" else "–" } ?: "–" }))
                add(SortSpalte(I18n.t("sd.jibes"), 80, { m[it]?.halse?.toDouble() }, { m[it]?.let { x -> if (x.halse > 0) "${x.halse}" else "–" } ?: "–" }))
            } else {
                add(SortSpalte(I18n.t("sd.tacks"), 72, { m[it]?.wendeDurch?.toDouble() }, { m[it]?.let { x -> if (x.wende > 0) "${x.wendeDurch}/${x.wende}" else "–" } ?: "–" }))
                add(SortSpalte(I18n.t("sd.jibes"), 80, { m[it]?.halseDurch?.toDouble() }, { m[it]?.let { x -> if (x.halse > 0) "${x.halseDurch}/${x.halse}" else "–" } ?: "–" }))
            }
            add(SortSpalte(I18n.t("sd.colHeight"), 64, { m[it]?.hoeheM }, { km(m[it]?.hoeheM) }))
            add(SortSpalte(I18n.t("sd.colVmg") + " km/h", 76, { m[it]?.vmgMaxKmh }, { m[it]?.vmgMaxKmh?.let { v -> "%.1f".format(v) } ?: "–" }))
            add(SortSpalte(I18n.t("sd.wind") + " km/h", 64, { m[it]?.windKmh }, { m[it]?.windKmh?.let { v -> "%.0f".format(v) } ?: "–" }))
        }
    }
    SortTabelle("${I18n.t("cls.sport.${sport ?: "other"}")} · ${I18n.t("sd.rides")}", fahrten.size, spalten)
}

// Wake thief (20.10.2026): auf der Welle gegen gepumpt, als zwei buendige Zeilen wie im Web.
@Composable
private fun WelleKarte(w: WellePumpen, sport: String? = null) {
    fun mmss(sek: Int) = "%d:%02d".format(sek / 60, sek % 60)
    Text(I18n.t("cls.sport.${sport ?: "wakethief"}"), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold,
        modifier = Modifier.padding(top = 12.dp))
    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row {
                Box(Modifier.padding(top = 6.dp).width(16.dp).height(8.dp).background(Color(0xFFE879F9).copy(alpha = 0.7f), RoundedCornerShape(2.dp)))
                Spacer(Modifier.width(6.dp))
                Text(I18n.t("sd.onWake"), Modifier.width(110.dp), fontWeight = FontWeight.SemiBold)
                Text(mmss(w.welleS), Modifier.width(52.dp), textAlign = TextAlign.End)
                Text("%.1f km".format(w.welleM / 1000.0), Modifier.width(64.dp), textAlign = TextAlign.End)
            }
            if (w.laengsteWelleS > 0) Text(I18n.t("sd.longestT").replace("{t}", mmss(w.laengsteWelleS)),
                Modifier.padding(start = 22.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row {
                Spacer(Modifier.width(22.dp))
                Text(I18n.t("sd.pumpedPart"), Modifier.width(110.dp), fontWeight = FontWeight.SemiBold)
                Text(mmss(w.gepumptS), Modifier.width(52.dp), textAlign = TextAlign.End)
                Text("%.1f km".format(w.gepumptM / 1000.0), Modifier.width(64.dp), textAlign = TextAlign.End)
            }
            Text("${w.pumps} ${I18n.t("home.pumps")}" + (w.pumpsProMin?.let { " · " + I18n.t("sd.perMin").replace("{n}", "$it") } ?: ""),
                Modifier.padding(start = 22.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

// Paddelschlaege + Paddle-up-Versuche (SUP, 20.10.2026) — wie die Box im Web, nur Datenzeilen.
@Composable
private fun PaddelKarte(p: PaddelAntwort, sport: String? = null) {
    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row {
                Text(I18n.t("sd.strokes"), fontWeight = FontWeight.SemiBold); Spacer(Modifier.width(8.dp))
                Text("${p.schlaege}" + (p.schlaegeProMin?.let { " · " + I18n.t("sd.perMin").replace("{n}", "$it") } ?: "") +
                     // Strecke pro Schlag nur bei SUP ohne Foil (25.10.2026, wie PWA)
                     (p.mProSchlag?.takeIf { sport == "sup" }?.let { " · " + I18n.t("sd.perStroke").replace("{m}", "%.1f".format(it)) } ?: ""))
            }
            if (p.versuche.isNotEmpty()) {
                Row(Modifier.padding(top = 4.dp)) {
                    Text(I18n.t("sd.attempts"), fontWeight = FontWeight.SemiBold); Spacer(Modifier.width(8.dp))
                    Text("${p.versuche.size} · " + I18n.t("sd.attOnFoil").replace("{n}", "${p.aufFoil}") +
                        (if (p.kurz > 0) " · " + I18n.t("sd.attBrief").replace("{n}", "${p.kurz}") else ""))
                }
            }
        }
    }
    // Versuche als sortierbare Tabelle (20.10.2026, wie PWA).
    if (p.versuche.isNotEmpty()) {
        val v = p.versuche
        val grau = MaterialTheme.colorScheme.onSurfaceVariant
        SortTabelle("${I18n.t("cls.sport.${sport ?: "sup_paddle"}")} · ${I18n.t("sd.attempts")}", v.size, listOf(
            SortSpalte(I18n.t("sd.sprintStrokes"), 96, { v[it].schlaege.toDouble() }, { "${v[it].schlaege}" }),
            SortSpalte("", 150, { when (v[it].ergebnis) { "foil" -> 2.0; "kurz" -> 1.0; else -> 0.0 } },
                { when (v[it].ergebnis) { "foil" -> I18n.t("sd.onFoil"); "kurz" -> I18n.t("sd.attShort"); else -> I18n.t("sd.attNot") } },
                farbe = { when (v[it].ergebnis) { "foil" -> Color(0xFF22D3EE); "kurz" -> Color(0xFFF59E0B); else -> grau } }),
            SortSpalte("Foil", 52, { if (v[it].ergebnis == "foil") v[it].foilS ?: 0.0 else null },
                { if (v[it].ergebnis == "foil") (v[it].foilS ?: 0.0).toInt().let { x -> "%d:%02d".format(x / 60, x % 60) } else "" }),
        ))
    }
}

// Wind am Spot (Modellwert, keine Messung am Wasser) + Wenden/Halsen — wie die Wind-Box im Web.
@Composable
private fun WindKarte(w: WindMittel, z: ManoeverZahlen?, h: Hoehe? = null, vorhersage: Boolean = false, vg: WindVergleich? = null,
                      ohneFoil: Boolean = false) {
    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(I18n.t("sd.wind"), fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.width(8.dp))
                Text("%.0f–%.0f km/h (%.0f–%.0f kn)".format(w.kmhMin, w.kmhMax, w.kmhMin / 1.852, w.kmhMax / 1.852))
            }
            Text(buildString {
                w.boeenMaxKmh?.let { append(I18n.t("sd.windGusts") + " %.0f km/h · ".format(it)) }
                append(I18n.t("sd.windFrom") + " ${w.richtung}° ")
                append(windPfeil(w.richtung))
            })
            if (vorhersage) Text(I18n.t("sd.windForecast"), style = MaterialTheme.typography.bodySmall, color = Color(0xFFF59E0B))
            vg?.let {
                Text(I18n.t("sd.windCompare").replace("{a}", "${it.windVon}").replace("{b}", "${it.windBis}")
                    .replace("{m}", "%.1f".format(it.foilKmhMittel)).replace("{n}", "${it.sessions}").replace("{e}", "%.1f".format(it.foilKmh)),
                    style = MaterialTheme.typography.bodySmall)
            }
            if (z != null) {
                Spacer(Modifier.height(4.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("●", color = Color(0xFFA855F7)); Spacer(Modifier.width(4.dp))
                    Text(if (ohneFoil) "${I18n.t("sd.tacks")} ${z.wende.durch + z.wende.ab}"
                         else "${I18n.t("sd.tacks")} ${z.wende.durch} / ${z.wende.durch + z.wende.ab} ${I18n.t("sd.onFoil")}")
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("●", color = Color(0xFFF97316)); Spacer(Modifier.width(4.dp))
                    Text(if (ohneFoil) "${I18n.t("sd.jibes")} ${z.halse.durch + z.halse.ab}"
                         else "${I18n.t("sd.jibes")} ${z.halse.durch} / ${z.halse.durch + z.halse.ab} ${I18n.t("sd.onFoil")}")
                }
                // Drehungen am Stueck (Web 26.10.2026)
                if (!ohneFoil && z.maxJeLauf > 1) Text(I18n.t("sd.maxTurnsRun").replace("{n}", "${z.maxJeLauf}"))
            }
            // Hoehe laufen (19.10.2026, wie im Web): VMG zum Wind, nur Anzeige.
            if (h != null) {
                Spacer(Modifier.height(4.dp))
                Text(I18n.t("sd.upwind"), fontWeight = FontWeight.SemiBold)
                Text(buildList {
                    add(I18n.t("sd.vmgBest").replace("{v}", "%.1f".format(h.vmgMaxKmh)))
                    h.vmgMittelKmh?.let { add(I18n.t("sd.vmgAvg").replace("{v}", "%.1f".format(it))) }
                    h.amWindAnteil?.let { add(I18n.t("sd.upwindShare").replace("{p}", Math.round(it * 100).toString())) }
                    add(I18n.t("sd.heightGained").replace("{km}", "%.1f".format(h.hoeheM / 1000.0)))
                    h.winkelMed?.let { add(I18n.t("sd.angleToWind").replace("{a}", it.toString())) }
                }.joinToString(" · "))
            }
        }
    }
}

/** Pfeil in die Richtung, WOHIN der Wind weht (aus `richtung` + 180), als Unicode-Pfeil in 8 Stufen. */
private fun windPfeil(richtungVon: Int): String {
    val pfeile = listOf("↑", "↗", "→", "↘", "↓", "↙", "←", "↖")
    val wohin = (richtungVon + 180) % 360
    return pfeile[((wohin + 22) % 360) / 45]
}

@Composable
private fun StatGrid(stats: List<StatItem>, selected: Int? = null, onSelect: (Int) -> Unit = {}) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        stats.chunked(2).forEach { rowItems ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                rowItems.forEach { st0 ->
                    var umgeschaltet by remember(st0.label, st0.value) { mutableStateOf(false) }
                    val st = if (umgeschaltet) st0.umschalt ?: st0 else st0
                    val sel = st.runIdx != null && st.runIdx == selected
                    val mod = Modifier.weight(1f).then(
                        if (st0.umschalt != null) Modifier.clickable { umgeschaltet = !umgeschaltet }
                        else if (st.runIdx != null) Modifier.clickable { onSelect(st.runIdx) } else Modifier
                    )
                    val colors = if (sel) CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)
                                 else CardDefaults.cardColors()
                    Card(mod, colors = colors) {
                        Box {
                            Column(Modifier.padding(12.dp)) {
                                Text(st.value, style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.primary)
                                Text(st.label, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                st.sub?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                            }
                            st.info?.let { text ->
                                var zeigen by remember { mutableStateOf(false) }
                                IconButton(onClick = { zeigen = true },
                                    modifier = Modifier.align(Alignment.TopEnd).size(28.dp)) {
                                    Icon(Icons.Outlined.Info, contentDescription = st.label,
                                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                        modifier = Modifier.size(16.dp))
                                }
                                if (zeigen) {
                                    AlertDialog(
                                        onDismissRequest = { zeigen = false },
                                        title = { Text(I18n.t("stat.runsStartsInfo")) },
                                        text = { Text(text, style = MaterialTheme.typography.bodyMedium) },
                                        confirmButton = {
                                            TextButton(onClick = { zeigen = false }) { Text(I18n.t("common.close")) }
                                        },
                                    )
                                }
                            }
                        }
                    }
                }
                if (rowItems.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

// Vollbild-Foto-Ansicht (Dialog): tippen schließt, bei mehreren Fotos horizontal wischen.
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun PhotoLightbox(photos: List<SessionPhoto>, startIdx: Int, onClose: () -> Unit) =
    BilderVollbild(photos.map { it.url }, startIdx, onClose)

// Vollbild-Lightbox fuer eine Bilderliste (Roh-Pfade): tippen schließt; bei mehreren Bildern
// horizontal wischen. Gemeinsam fuer Session-Fotos und Chat-Bilder (ChatFotos.kt).
@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun BilderVollbild(urls: List<String>, startIdx: Int, onClose: () -> Unit) {
    if (urls.isEmpty()) return
    Dialog(onDismissRequest = onClose, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        val pager = rememberPagerState(
            initialPage = startIdx.coerceIn(0, urls.size - 1), pageCount = { urls.size })
        Box(
            Modifier.fillMaxSize().background(Color.Black).clickable(onClick = onClose),
            contentAlignment = Alignment.Center,
        ) {
            HorizontalPager(state = pager, modifier = Modifier.fillMaxSize()) { page ->
                AsyncImage(
                    model = Api.mediaUrl(urls[page]),
                    contentDescription = null,
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize(),
                )
            }
            // Sichtbares Schließen-X (zusätzlich zu Zurück/Tippen).
            IconButton(onClick = onClose,
                       modifier = Modifier.align(Alignment.TopEnd).statusBarsPadding().padding(8.dp)) {
                Icon(Icons.Filled.Close, contentDescription = I18n.t("common.cancel"), tint = Color.White)
            }
        }
    }
}

// YouTube-Video-ID aus watch?v=, youtu.be/, shorts/, embed/ ziehen (wie web/SessionDetail).
private fun youtubeId(url: String?): String? {
    if (url.isNullOrBlank()) return null
    val patterns = listOf(
        Regex("""[?&]v=([\w-]{11})"""),
        Regex("""youtu\.be/([\w-]{11})"""),
        Regex("""shorts/([\w-]{11})"""),
        Regex("""embed/([\w-]{11})"""),
    )
    for (p in patterns) p.find(url)?.let { return it.groupValues[1] }
    return null
}

private fun epochMs(iso: String?): Long? = iso?.let {
    try { java.time.OffsetDateTime.parse(it).toInstant().toEpochMilli() } catch (_: Exception) { null }
}
private fun mmss(sec: Float): String = "%d:%02d".format((sec / 60).toInt(), (sec % 60).toInt())
// HH:mm in der Ortszeit des Spots (tz), Fallback Offset aus dem ISO-String — via TimeFmt.
private fun hhmmLoc(iso: String?, tz: String?): String = hhmm(iso, tz) ?: ""

// Session an einen anderen Nutzer übertragen (spiegelt web/TransferPicker). Zeigt sonst
// den Status einer ausstehenden Übertragung + Zurücknehmen.
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TransferPicker(sessionId: Int) {
    val scope = rememberCoroutineScope()
    var pending by remember(sessionId) { mutableStateOf<Transfer?>(null) }
    var open by remember { mutableStateOf(false) }
    var friends by remember { mutableStateOf<List<DmUser>>(emptyList()) }
    var q by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<List<DmUser>>(emptyList()) }
    var busy by remember { mutableStateOf(false) }
    var confirmUser by remember { mutableStateOf<DmUser?>(null) }

    LaunchedEffect(sessionId) {
        val t = try { Api.transferForSession(sessionId) } catch (_: Exception) { null }
        if (t?.role == "sender") pending = t
    }
    LaunchedEffect(open) { if (open) friends = try { Api.transferFriends() } catch (_: Exception) { emptyList() } }
    LaunchedEffect(q) {
        val s = q.trim()
        if (s.isEmpty()) { results = emptyList(); return@LaunchedEffect }
        kotlinx.coroutines.delay(250)
        results = try { Api.chatSearchUsers(s) } catch (_: Exception) { emptyList() }
    }

    val p = pending
    if (p != null) {
        Row(
            Modifier.fillMaxWidth().padding(top = 8.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(I18n.t("transfer.pending").replace("{name}", p.other?.displayName ?: "?"),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.tertiary, modifier = Modifier.weight(1f))
            TextButton(onClick = {
                scope.launch { try { Api.transferCancel(p.id); pending = null } catch (_: Exception) {} }
            }) { Text(I18n.t("transfer.cancel")) }
        }
        return
    }

    OutlinedButton(onClick = { open = true }) {
        Icon(Icons.AutoMirrored.Filled.Send, contentDescription = null, modifier = Modifier.size(18.dp),
            tint = MaterialTheme.colorScheme.primary)
        Spacer(Modifier.width(6.dp))
        Text(I18n.t("transfer.action"))
    }

    if (open) {
        ModalBottomSheet(onDismissRequest = { open = false }) {
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
                Text(I18n.t("transfer.title"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                Text(I18n.t("transfer.desc"), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 10.dp))
                OutlinedTextField(
                    value = q, onValueChange = { q = it },
                    singleLine = true, placeholder = { Text(I18n.t("transfer.searchAll")) },
                    modifier = Modifier.fillMaxWidth(),
                )
                val list = if (q.isBlank()) friends else results
                if (q.isBlank() && friends.isNotEmpty()) {
                    Text(I18n.t("transfer.friends"), style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 10.dp, bottom = 2.dp))
                }
                Column(Modifier.fillMaxWidth().heightIn(max = 320.dp).verticalScroll(rememberScrollState())) {
                    if (list.isEmpty()) {
                        Text(I18n.t("transfer.noResults"), style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 12.dp))
                    } else list.forEach { u ->
                        Row(
                            Modifier.fillMaxWidth().clickable(enabled = !busy) { confirmUser = u }
                                .padding(vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            val av = Api.mediaUrl(u.avatarUrl)
                            // Punkt ja, Link nein: der Tipp waehlt hier den Empfaenger aus.
                            ProfilbildRahmen(u.id, 32.dp, link = false) {
                                if (av != null) {
                                    AsyncImage(model = av, contentDescription = null, contentScale = ContentScale.Crop,
                                        modifier = Modifier.size(32.dp).clip(CircleShape))
                                } else {
                                    Icon(Icons.Filled.Person, contentDescription = null,
                                        tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(32.dp))
                                }
                            }
                            Spacer(Modifier.width(10.dp))
                            Text(u.displayName ?: "?", style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
            }
        }
    }

    confirmUser?.let { u ->
        AlertDialog(
            onDismissRequest = { confirmUser = null },
            title = { Text(I18n.t("transfer.title")) },
            text = { Text(I18n.t("transfer.confirmSend").replace("{name}", u.displayName ?: "?")) },
            confirmButton = {
                TextButton(onClick = {
                    confirmUser = null
                    busy = true
                    scope.launch {
                        try {
                            pending = Api.transferInitiate(sessionId, u.id)
                            open = false; q = ""; results = emptyList()
                        } catch (_: Exception) {}
                        busy = false
                    }
                }) { Text(I18n.t("transfer.action")) }
            },
            dismissButton = { TextButton(onClick = { confirmUser = null }) { Text(I18n.t("common.cancel")) } },
        )
    }
}

// Bild vor dem Upload auf Web-Größe verkleinern (max 1920 px lange Kante, JPEG q85) — spart
// Upload-Zeit + Speicher. EXIF-Orientierung wird angewandt. Bei Fehler/kein-Gewinn: Original.
// `internal`, damit auch der Spot-Beschreibungs-Abschnitt dieselbe Verkleinerung nutzt
// (eine zweite Kopie waere die naechste Stelle, die man beim Aendern vergisst).
internal fun downscaleJpeg(src: ByteArray, maxEdge: Int = 1920, quality: Int = 85): ByteArray {
    return try {
        val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        android.graphics.BitmapFactory.decodeByteArray(src, 0, src.size, bounds)
        val (w, h) = bounds.outWidth to bounds.outHeight
        if (w <= 0 || h <= 0) return src
        // Grob per inSampleSize vorskalieren (speicherschonend bei großen Fotos).
        var sample = 1
        while (maxOf(w, h) / sample > maxEdge * 2) sample *= 2
        val opts = android.graphics.BitmapFactory.Options().apply { inSampleSize = sample }
        var bmp = android.graphics.BitmapFactory.decodeByteArray(src, 0, src.size, opts) ?: return src
        // EXIF-Rotation anwenden.
        val ori = try {
            android.media.ExifInterface(java.io.ByteArrayInputStream(src))
                .getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION, android.media.ExifInterface.ORIENTATION_NORMAL)
        } catch (_: Exception) { android.media.ExifInterface.ORIENTATION_NORMAL }
        val deg = when (ori) {
            android.media.ExifInterface.ORIENTATION_ROTATE_90 -> 90f
            android.media.ExifInterface.ORIENTATION_ROTATE_180 -> 180f
            android.media.ExifInterface.ORIENTATION_ROTATE_270 -> 270f
            else -> 0f
        }
        // Präzise auf maxEdge skalieren.
        val cur = maxOf(bmp.width, bmp.height)
        val scale = if (cur > maxEdge) maxEdge.toFloat() / cur else 1f
        if (scale < 1f || deg != 0f) {
            val m = android.graphics.Matrix().apply { if (scale < 1f) postScale(scale, scale); if (deg != 0f) postRotate(deg) }
            bmp = android.graphics.Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true)
        }
        val out = java.io.ByteArrayOutputStream()
        bmp.compress(android.graphics.Bitmap.CompressFormat.JPEG, quality, out)
        val res = out.toByteArray()
        if (res.size < src.size) res else src   // kein Gewinn -> Original
    } catch (_: Exception) { src }
}

// ---------------------------------------------------------------------------------------------
// Sportart-Klassifikation (docs/sport-classification.md), Besitzer-Sicht.
// Aufbau wie in der PWA (web/src/pages/SessionDetail.tsx): amber Kasten nur solange eine Bitte
// offen ist, darunter/immer die zwei Auswahlfelder. Widerspruch ist der EINZIGE Weg zurück auf
// „Pumpfoil" — der Server lehnt das direkte Zurücksetzen nach einer Meldung mit 409 ab.
// Farben in beiden Modi lesbar (amber-800 auf hell, amber-200 auf dunkel).
// internal, weil die Session-Karten (SessionsScreen.Pill) dasselbe Amber für das
// Sportart-Kennzeichen nutzen — eine Definition, damit es überall gleich aussieht.
internal val AmberOnLight = Color(0xFF92400E)
internal val AmberOnDark = Color(0xFFFDE68A)

// ---------------------------------------------------------------------------------------------
// Melde-Knopf für FREMDE Sessions — an derselben Stelle, an der bei eigenen Sessions die
// Klassifikations-Felder stehen (wie in der PWA, web/src/pages/SessionDetail.tsx). Sich selbst zu
// melden ist sinnlos, deshalb nur bei fremden. Seit 24.12.2026 nur noch „sieht nicht nach Pumpfoil aus" (Bitte um
// Zuordnung); „Melden" entfiel wie im Web, der Server leitet es bei älteren Fassungen dorthin um.
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun ReportRow(sessionId: Int) {
    val scope = rememberCoroutineScope()
    // NICHT isSystemInDarkTheme(): ThemeState kann Hell/Dunkel erzwingen (Theme.kt:57-60).
    val dark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val amber = if (dark) AmberOnDark else AmberOnLight
    var flagDone by remember(sessionId) { mutableStateOf(false) }
    var askNotPumpfoil by remember(sessionId) { mutableStateOf(false) }

    // Melden „sieht nicht nach Pumpfoil aus": erst erklären, dann senden. Der Text sagt ausdrücklich,
    // dass niemandem etwas vorgeworfen wird und der Melder anonym bleibt.
    if (askNotPumpfoil) {
        AlertDialog(
            onDismissRequest = { askNotPumpfoil = false },
            title = { Text(I18n.t("cls.notPumpfoil")) },
            text = { Text(I18n.t("cls.confirmFlag")) },
            confirmButton = {
                TextButton(onClick = {
                    askNotPumpfoil = false
                    // Bewusst OHNE Rückmeldung, ob die Meldung „gezählt" hat (wie PWA): sonst wird
                    // das Nachzählen zum Spiel. Der Knopf weicht einfach dem Dank.
                    flagDone = true
                    scope.launch { try { Api.flagNotPumpfoil(sessionId) } catch (_: Exception) {} }
                }) { Text(I18n.t("sd.report")) }
            },
            dismissButton = { TextButton(onClick = { askNotPumpfoil = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (flagDone) {
            Text(I18n.t("cls.thanks"), color = MaterialTheme.colorScheme.onSurfaceVariant)
        } else {
            FilledTonalButton(
                onClick = { askNotPumpfoil = true },
                colors = ButtonDefaults.filledTonalButtonColors(
                    containerColor = MaterialTheme.colorScheme.surfaceVariant,
                    contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                ),
            ) {
                Icon(Icons.Filled.HelpOutline, contentDescription = null, modifier = Modifier.size(18.dp),
                    tint = MaterialTheme.colorScheme.primary)
                Spacer(Modifier.width(6.dp))
                Text(I18n.t("cls.notPumpfoil"))
            }
        }
    }
}

// Hinweis „sieht nach einer Wind-Session aus" (19.10.2026, wie im Web): Knopf je Wind-Sportart oder
// „Nein, passt so" — blendet ihn fuer diese Session auf allen Geraeten aus, ohne etwas zu aendern.
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun WindHinweis(s: SessionDetail, scope: kotlinx.coroutines.CoroutineScope, onReload: () -> Unit) {
    val v = s.windVorschlag ?: return
    var weg by remember(s.id) { mutableStateOf(false) }
    if (weg) return
    val dark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val amber = if (dark) AmberOnDark else AmberOnLight
    val rg = v.regel
    val warum = I18n.t("cls.ruleWhyWind").replace("{dur}", Math.round(rg?.dauerMed ?: 0.0).toString())
        .replace("{kmh}", "%.1f".format(rg?.tempoMed ?: 0.0)).replace("{foil}", Math.round((rg?.anteilFoil ?: 0.0) * 100).toString())
        .replace("{fl}", "%.1f".format(rg?.flaecheKm ?: 0.0))
    Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(I18n.t("cls.windHint"), color = amber, fontWeight = FontWeight.SemiBold)
            Text(warum, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                v.sportarten.forEach { sp ->
                    Button(onClick = {
                        scope.launch { try { Api.setClassification(s.id, sport = sp); onReload() } catch (_: Exception) {} }
                    }) { Text(I18n.t("cls.sport.$sp")) }
                }
                OutlinedButton(onClick = {
                    weg = true
                    scope.launch { try { Api.windHinweisWeg(s.id) } catch (_: Exception) {} }
                }) { Text(I18n.t("cls.windHintNo")) }
            }
        }
    }
}

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun ClassificationNotice(s: SessionDetail, scope: kotlinx.coroutines.CoroutineScope, onReload: () -> Unit) {
    var appealDraft by remember(s.id) { mutableStateOf("") }
    var appealOpen by remember(s.id) { mutableStateOf(false) }
    var msg by remember(s.id) { mutableStateOf<String?>(null) }
    // NICHT isSystemInDarkTheme(): ThemeState kann Hell/Dunkel erzwingen (Theme.kt:57-60).
    val dark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val amber = if (dark) AmberOnDark else AmberOnLight

    // Hat die automatische Erkennung geurteilt (sport_source == "auto"), erklären wir das auch
    // dann, wenn nichts mehr „offen" ist: der Nutzer soll wissen, dass eine Maschine das war und
    // dass er sie hier direkt überstimmen kann (wie PWA ClassificationPanel).
    val isAuto = s.sportSource == "auto"
    if (!s.needsClassification && !isAuto) return

    // Begründungszeile aus den MESSWERTEN bauen — sport_auto.grund ist deutscher Admin-Klartext
    // und darf nie in der UI erscheinen (die Sprache macht die App, nicht der Server).
    val m = if (isAuto) s.sportAuto?.merkmale else null
    val warum = if (m == null) null else {
        val dur = Math.round(m.laengsterLaufS ?: 0.0).toString()
        val kmh = "%.1f".format(m.tempoMedianKmh ?: 0.0)
        val hr = m.pulsAntwortBpm
        if (hr != null)
            I18n.t("cls.autoWhyPulse").replace("{dur}", dur).replace("{kmh}", kmh)
                .replace("{hr}", (if (hr > 0) "+" else "") + Math.round(hr))
        else I18n.t("cls.autoWhy").replace("{dur}", dur).replace("{kmh}", kmh)
    }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Column(
            Modifier
                .fillMaxWidth()
                .background(AmberReport.copy(alpha = 0.12f), RoundedCornerShape(12.dp))
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                if (isAuto) {
                    if (s.needsClassification) I18n.t("cls.autoAsk")
                    else I18n.t("cls.autoSetAs")
                        .replace("{sport}", I18n.t("cls.sport.${s.sportClass ?: "other"}"))
                } else I18n.t("cls.ownerAsk"),
                color = amber,
            )
            warum?.let { Text(it, color = amber.copy(alpha = 0.85f)) }
            // Der Besitzer ordnet die Sportart direkt hier zu (dasselbe Dropdown wie unten in
            // ClassificationPickers); solange die Bitte offen ist, steht ein Platzhalter drin.
            ClassDropdown(
                options = sortiereSports(SPORTS), selected = s.sportClass ?: "pumpfoil", keyPrefix = "cls.sport.",
                placeholder = if (s.needsClassification) I18n.t("cls.choose") else null,
                onPick = { v ->
                    scope.launch {
                        try { Api.setClassification(s.id, sport = v); msg = null; onReload() }
                        catch (_: Exception) { msg = I18n.t("cls.pickErr") }
                    }
                },
            )
            // Widerspruch geht an den Admin und ist NUR nötig, wenn ein Mensch gemeldet hat. Beim
            // reinen Maschinen-Urteil (flag_count == 0) wählt der Besitzer einfach „Pumpfoil" —
            // der Server lässt das direkt zu; der Umweg würde nur die Warteschlange füllen (PWA).
            if (!isAuto || s.flagCount > 0) {
                if (s.appealText != null) {
                    Text(I18n.t("cls.appealPending"), color = amber, fontWeight = FontWeight.SemiBold)
                } else if (!appealOpen) {
                    TextButton(onClick = { appealOpen = true }) { Text(I18n.t("cls.wasPumpfoil")) }
                } else {
                    OutlinedTextField(
                        value = appealDraft, onValueChange = { appealDraft = it },
                        placeholder = { Text(I18n.t("cls.appealPlaceholder")) },
                        modifier = Modifier.fillMaxWidth(), singleLine = false,
                    )
                    FilledTonalButton(onClick = {
                        scope.launch {
                            try { Api.appealClassification(s.id, appealDraft); appealOpen = false; onReload() }
                            catch (_: Exception) { msg = I18n.t("cls.pickErr") }
                        }
                    }) { Text(I18n.t("cls.appealSend")) }
                }
            }
            msg?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
    }
}

// Die beiden Anpassungen (Sportart, Datenqualitaet) sitzen GANZ UNTEN: man braucht sie selten, und
// oben nahmen sie mit Label zwei Zeilen weg (Jan, 29.07.). Der Hinweis „bitte einordnen" bleibt dagegen
// oben — als Aufforderung waere er unten wirkungslos.
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun ClassificationPickers(s: SessionDetail, scope: kotlinx.coroutines.CoroutineScope, onReload: () -> Unit) {
    var msg by remember(s.id) { mutableStateOf<String?>(null) }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        // Ohne Label und umbrechend — wie die Setup-Zeile darueber (Jan: die Labels brauchten viel
        // zu viel Platz). Was die beiden Auswahlen bedeuten, steht im gewaehlten Wert selbst.
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            ClassDropdown(
                options = sortiereSports(SPORTS), selected = s.sportClass ?: "pumpfoil", keyPrefix = "cls.sport.",
                onPick = { v ->
                    scope.launch {
                        try { Api.setClassification(s.id, sport = v); msg = null; onReload() }
                        catch (_: Exception) { msg = I18n.t("cls.pickErr") }
                    }
                },
            )
            ClassDropdown(
                options = DATA_QUALITY, selected = s.dataQuality ?: "ok", keyPrefix = "cls.dq.",
                onPick = { v ->
                    scope.launch {
                        try { Api.setClassification(s.id, dataQuality = v); msg = null; onReload() }
                        catch (_: Exception) { msg = I18n.t("cls.pickErr") }
                    }
                },
            )
        }
        msg?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

// placeholder: statt des gewählten Werts anzeigen, solange noch nichts zugeordnet ist
// (offene Bitte im Auto-Kasten — wie die leere <option> „Sportart wählen …" der PWA).
@Composable
private fun ClassDropdown(options: List<String>, selected: String, keyPrefix: String, placeholder: String? = null, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick = { open = true }) {
            Text(placeholder ?: I18n.t("$keyPrefix$selected"), maxLines = 1)
            Icon(Icons.Filled.ArrowDropDown, contentDescription = null)
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { o ->
                DropdownMenuItem(text = { Text(I18n.t("$keyPrefix$o")) }, onClick = { open = false; onPick(o) })
            }
        }
    }
}



/** Dateiname wie server/app/export_track.py:dateiname — pumpfoil-<Datum>-<id>.<endung>.
 *  Datum in der Zeitzone der AUFNAHME, wenn die Session eine kennt; sonst UTC. */
private fun exportDateiname(s: SessionDetail, kind: String): String {
    val ms = epochMs(s.startedAt)
    val tag = if (ms == null) "session" else {
        val zone = try {
            s.tz?.takeIf { it.isNotBlank() }?.let { java.time.ZoneId.of(it) } ?: java.time.ZoneOffset.UTC
        } catch (_: Exception) { java.time.ZoneOffset.UTC }
        java.time.Instant.ofEpochMilli(ms).atZone(zone).toLocalDate().toString()
    }
    return "pumpfoil-$tag-${s.id}.$kind"
}


@Composable
private fun OrtSchalter(s: SessionDetail, onReload: () -> Unit) {
    val scope = rememberCoroutineScope()
    var busy by remember(s.id) { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(I18n.t("sd.ortLabel"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(end = 8.dp))
        Box(Modifier.weight(1f)) {
            Dropdown(
                options = listOf(
                    "" to I18n.t("sd.ortProfil"),
                    "show" to I18n.t("sd.ortZeigen"),
                    "hide" to I18n.t("sd.ortVerbergen"),
                ),
                selected = s.ortSichtbarkeit ?: "",
                onSelect = { neu ->
                    if (!busy && neu != (s.ortSichtbarkeit ?: "")) {
                        busy = true
                        scope.launch {
                            try { Api.setOrtSichtbarkeit(s.id, neu); onReload() } catch (_: Exception) {}
                            busy = false
                        }
                    }
                },
            )
        }
    }
    if (s.ortVerborgen) {
        Text(I18n.t("sd.ortAktiv"), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 4.dp))
        // Im Web der Tooltip am Auswahlfeld; seit 18.11.2026 sehen Freunde den echten Ort -> das muss man lesen koennen.
        Text(I18n.t("sd.ortTitle"), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 2.dp))
    }
}

/** Einmaliger Hinweis nach dem Zusammenfuehren, s. [MergeHinweis]. Wegklickbar. */
@Composable
private fun MergeLinkHinweis(sessionId: Int) {
    var anzahl by remember(sessionId) { mutableStateOf(MergeHinweis.abholen(sessionId)) }
    if (anzahl <= 0) return
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
    ) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(if (anzahl == 1) I18n.t("sd.mergeShareGone")
                 else I18n.t("sd.mergeShareGoneN").replace("{n}", anzahl.toString()),
                Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onPrimaryContainer)
            Spacer(Modifier.width(8.dp))
            Button(onClick = { anzahl = 0 }) { Text(I18n.t("sd.mergeShareGoneOk")) }
        }
    }
    Spacer(Modifier.height(8.dp))
}

/** Liste der Liker (Name -> Profil), geoeffnet vom Herz der eigenen Session (Web LikerListe, 689317cdf). */
@Composable
private fun LikerListe(sessionId: Int, anzahl: Int, onClose: () -> Unit) {
    var liste by remember(sessionId) { mutableStateOf<List<Api.Liker>?>(null) }
    val oeffneFoiler = LocalOpenFoiler.current
    LaunchedEffect(sessionId, anzahl) {
        liste = try { Api.sessionLikers(sessionId) } catch (_: Exception) { emptyList() }
    }
    AlertDialog(
        onDismissRequest = onClose,
        confirmButton = { TextButton(onClick = onClose) { Text(I18n.t("common.close")) } },
        title = { Text(I18n.t("sd.whoLiked")) },
        text = {
            val l = liste
            when {
                l == null -> Text(I18n.t("common.loading"))
                l.isEmpty() -> Text("—")
                else -> Column(Modifier.heightIn(max = 360.dp).verticalScroll(rememberScrollState())) {
                    l.forEach { e ->
                        Row(Modifier.fillMaxWidth().clickable(enabled = oeffneFoiler != null) { onClose(); oeffneFoiler?.invoke(e.user_id) }
                            .padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                            AvatarCircle(name = e.name ?: "—", avatarUrl = e.avatar_url, size = 28.dp, userId = e.user_id, link = false)
                            Spacer(Modifier.width(10.dp))
                            Text(e.name ?: "—", maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                        }
                    }
                }
            }
        },
    )
}

/**
 * Kommentare unter einer Session (Web SessionKommentare, 02.11.2026; Regeln in server/app/kommentare.py). Der Faden selbst
 * ist der Chat im Raum `session:<id>` (ChatScreen.kt SessionKommentareRaum) auf eigener Seite — hier die Ueberschrift, die
 * letzten drei Kommentare und das Feld, das den Faden oeffnet. Abgeschaltet sieht nur der Inhaber einen Hinweis.
 */
@Composable
private fun SessionKommentareAbschnitt(s: SessionDetail, onOeffnen: () -> Unit, onEinschalten: () -> Unit) {
    if (s.commentsOff) {
        if (!s.owned) return
        Column(Modifier.padding(top = 16.dp)) {
            Text(I18n.t("comments.offOwner"), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            TextButton(onClick = onEinschalten, contentPadding = PaddingValues(0.dp)) { Text(I18n.t("comments.offLink")) }
        }
        return
    }
    var letzte by remember(s.id) { mutableStateOf<List<ChatMsg>?>(null) }
    LaunchedEffect(s.id) { letzte = try { Api.chatLatest("session:${s.id}", limit = 3) } catch (_: Exception) { emptyList() } }
    Card(Modifier.fillMaxWidth().padding(top = 16.dp).clickable(onClick = onOeffnen)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text(I18n.t("comments.title"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                if (s.commentCount > 0) Text("  ${s.commentCount}", color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            val l = letzte
            if (l != null && l.isEmpty()) Text(I18n.t("comments.empty"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            l.orEmpty().filter { !it.hidden }.forEach { m ->
                Row(verticalAlignment = Alignment.Top) {
                    AvatarCircle(name = m.name ?: "—", avatarUrl = m.avatarUrl, size = 28.dp, userId = if (m.mine) null else m.userId)
                    Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(m.name ?: "—", style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
                        Text(m.text.ifBlank { if (m.photos.isNotEmpty()) I18n.t("chat.quotePhoto") else "" },
                            style = MaterialTheme.typography.bodyMedium, maxLines = 3, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                    }
                }
            }
            // Sieht aus wie das Eingabefeld des Web-Abschnitts; der Tipp oeffnet den Faden mit Tastatur, Antworten und Likes.
            Surface(shape = RoundedCornerShape(8.dp), color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f),
                modifier = Modifier.fillMaxWidth()) {
                Text(I18n.t("comments.placeholder"), Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/** Farbe des Sprint-Hinweises neben der Laufauswahl (Web fuchsia-500, seit 11.11.). */
private val SPRINT_HINWEIS = Color(0xFFD946EF)

/** Gewerteter Sprint-Abschnitt einer Session: Kennzahl, Lauf (Index in den Segmenten), Fenster in Session-ms, Wert (m/s). */
internal data class SprintLauf(val kz: String, val lauf: Int, val a: Double, val b: Double, val wert: Double)

/** Lauf zum Sprint-Fenster ueber die Zeit (Web sprintLauf): Fenstermitte in [t_start_session_ms, t_end_session_ms]. */
/** Fenster der Kennzahl `kz` im Lauf `lauf` aus analysis.sprints.laeufe_fenster (sprint-VERSION 5), Zuordnung ueber die Zeit. */
internal fun sprintFensterImLauf(s: SessionDetail, kz: String?, lauf: Int?): SprintLauf? {
    if (kz == null || lauf == null) return null
    val sp = s.analysis?.sprints ?: return null
    val segs = s.analysis.segments.orEmpty()
    val g = segs.getOrNull(lauf) ?: return null
    val a0 = g.tStartSessionMs ?: return null; val b0 = g.tEndSessionMs ?: return null
    sp.laeufeFenster.orEmpty().forEachIndexed { j, m ->
        val f = m?.get(kz)?.takeIf { it.size >= 2 } ?: return@forEachIndexed
        val mitte = (f[0] + f[1]) / 2
        if (a0 <= mitte && mitte <= b0) return SprintLauf(kz, lauf, f[0], f[1], sp.laeufe?.getOrNull(j)?.get(kz) ?: 0.0)
    }
    return null
}

/** Kennzeichen der Events, fuer die die Session zaehlt (Web SessionDetail, 16.11.2026), fuchsia wie im Web. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SessionEventKennzeichen(s: SessionDetail, kzWahl: String?, hlText: Pair<String, String>?, onKat: (String) -> Unit) {
    val openEvent = LocalOpenTeamEvent.current
    val dunkel = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val textFarbe = if (dunkel) Color(0xFFF0ABFC) else Color(0xFFA21CAF)   // fuchsia-300 / fuchsia-700
    val best = s.analysis?.sprints?.best.orEmpty()
    FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)) {
        s.events.orEmpty().forEach { ev ->
            val kurz = if (ev.titel.length > 24) ev.titel.take(23).trimEnd() + "…" else ev.titel
            val mitWert = ev.kategorien.filter { (best[it] ?: 0.0) > 0 }
            if (mitWert.isEmpty()) {
                Text(I18n.t("sd.eventZaehlt").replace("{titel}", kurz).replace("{n}", ev.laeufeMs.size.toString()),
                    color = textFarbe, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.clip(RoundedCornerShape(8.dp)).border(2.dp, SPRINT_HINWEIS, RoundedCornerShape(8.dp))
                        .clickable { openEvent?.invoke(ev.teamSlug, ev.id) }.padding(horizontal = 8.dp, vertical = 4.dp))
            } else {
                mitWert.forEach { k ->
                    val an = kzWahl == k
                    val rang = ev.plaetze.firstOrNull { it.kennzahl == k }?.rang
                    val wert = hlText?.takeIf { an && it.first == k }?.let { " · " + it.second } ?: ""
                    Text(kurz + " · " + kennzahlLabel(k) + (rang?.let { " · #$it" } ?: "") + wert,
                        color = if (an) Color(0xFF020617) else textFarbe, style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.clip(RoundedCornerShape(8.dp))
                            .then(if (an) Modifier.background(SPRINT_HINWEIS) else Modifier)
                            .border(2.dp, SPRINT_HINWEIS, RoundedCornerShape(8.dp))
                            .clickable { onKat(k) }.padding(horizontal = 8.dp, vertical = 4.dp))
                }
                Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = ev.titel, tint = textFarbe,
                    modifier = Modifier.align(Alignment.CenterVertically).clip(RoundedCornerShape(8.dp))
                        .clickable { openEvent?.invoke(ev.teamSlug, ev.id) }.padding(4.dp).size(18.dp))
            }
        }
    }
}

/** Sprint-Ebene (Web sprintJeLauf): je Lauf (Index in den Segmenten) das Fenster der Kennzahl `kz` aus
 *  analysis.sprints.laeufe_fenster, Zuordnung ueber die Zeit wie in sprintFensterImLauf; nur Fenster mit Wert > 0. */
internal fun sprintFensterJeLauf(s: SessionDetail, kz: String): Map<Int, SprintLauf> {
    val sp = s.analysis?.sprints ?: return emptyMap()
    val segs = s.analysis.segments.orEmpty()
    val m = LinkedHashMap<Int, SprintLauf>()
    sp.laeufeFenster.orEmpty().forEachIndexed { j, fm ->
        val f = fm?.get(kz)?.takeIf { it.size >= 2 } ?: return@forEachIndexed
        val wert = sp.laeufe?.getOrNull(j)?.get(kz) ?: 0.0
        if (wert <= 0) return@forEachIndexed
        val mitte = (f[0] + f[1]) / 2
        val i = segs.indexOfFirst { g ->
            val a = g.tStartSessionMs; val b = g.tEndSessionMs
            a != null && b != null && a <= mitte && mitte <= b
        }
        if (i >= 0) m[i] = SprintLauf(kz, i, f[0], f[1], wert)
    }
    return m
}

internal fun sprintLaufFuer(s: SessionDetail, kz: String?): SprintLauf? {
    if (kz == null) return null
    val sp = s.analysis?.sprints ?: return null
    val f = sp.fenster[kz]?.takeIf { it.size >= 2 } ?: return null
    val mitte = (f[0] + f[1]) / 2
    val i = s.analysis.segments.orEmpty().indexOfFirst { g ->
        val a = g.tStartSessionMs; val b = g.tEndSessionMs
        a != null && b != null && a <= mitte && mitte <= b
    }
    return if (i >= 0) SprintLauf(kz, i, f[0], f[1], sp.best[kz] ?: 0.0) else null
}

/**
 * Spurindex -> Session-ms (Web indexZuSessionMs): erste Wahl die echten Zeiten vom Server (nur bei passender Anzahl), sonst
 * linear zwischen den Laufgrenzen (i_start/i_end mit t_start/t_end_session_ms), ausserhalb mit 1 Hz fortgeschrieben.
 */
internal fun indexZuSessionMs(n: Int, segs: List<Segment>, zeiten: List<Long>?): (Int) -> Double {
    if (zeiten != null && zeiten.size == n && n > 0) return { i -> zeiten[i.coerceIn(0, n - 1)].toDouble() }
    val anker = ArrayList<Pair<Int, Double>>()
    for (g in segs) {
        g.tStartSessionMs?.let { anker.add(g.iStart to it) }
        g.tEndSessionMs?.let { anker.add(g.iEnd to it) }
    }
    anker.sortBy { it.first }
    return { i ->
        when {
            anker.isEmpty() -> i * 1000.0
            i <= anker.first().first -> anker.first().second - (anker.first().first - i) * 1000.0
            i >= anker.last().first -> anker.last().second + (i - anker.last().first) * 1000.0
            else -> {
                var k = 0
                while (k < anker.size - 2 && i > anker[k + 1].first) k++
                val (ia, ta) = anker[k]; val (ib, tb) = anker[k + 1]
                if (ib == ia) ta else ta + (i - ia).toDouble() / (ib - ia) * (tb - ta)
            }
        }
    }
}
