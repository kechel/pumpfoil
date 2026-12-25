package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Watch
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

// Uhr-Seite als eigener Bildschirm (Titelzeile + Scrollen) um denselben Inhalt wie der Reiter „Uhr" in Uhren & Konten.
// Derzeit ohne eigene Route; die App zeigt den Bereich eingebettet (UhrenKontenBereich).
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WatchScreen(
    onBack: () -> Unit,
    eingebettet: Boolean = false,   // als Reiter: ohne Titelzeile, die umgebende Seite scrollt
) {
    if (eingebettet) { UhrBereich(); return }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(I18n.t("nav.watch")) },
                navigationIcon = {
                    IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = I18n.t("a11y.back")) }
                },
                actions = { FeedbackKnopf() },
            )
        },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
            UhrBereich()
        }
    }
}

/** Ob die Start-Wahl des Uhr-Reiters schon feststeht — fuer die Dauer der App-Sitzung, wie ReiterSpeicher. Gesetzt,
 * sobald der Nutzer selbst einen Reiter waehlt oder die Geraete-Abfrage einmal durch ist; danach springt nichts mehr um. */
internal object UhrStartWahl { var fest = false }

/**
 * Reiter „Uhr" wie im Web (Account.tsx, 02.11.2026): Anleitung | Einstellungen | Meine Uhr(en). Die drei Teile waren
 * vorher eigene Seiten hinter Listeneintraegen; jetzt stehen sie hier, die Seiten (Routen guide/datafields/alarm/
 * garminpair) gibt es weiter einzeln. Ohne eigenes Scrollen — die umgebende Seite scrollt.
 */
@Composable
private fun UhrBereich() {
    val ctx = LocalContext.current
    val reiter = listOf(
        ReiterDef("anleitung", I18n.t("account.tabGuide")),
        ReiterDef("einstellungen", I18n.t("tab.watchSettings")),
        ReiterDef("uhren", I18n.t("account.tabConnect")),
    )
    var tab by rememberReiter("uhr", reiter.map { it.id }, "anleitung")
    // Wer schon eine Uhr verbunden hat, kommt nicht wegen der Anleitung, sondern um sie einzustellen (Web: Startreiter
    // „Einstellungen", sobald ein nicht widerrufenes Geraet existiert). Ein selbst gewaehlter Reiter bleibt.
    LaunchedEffect(Unit) {
        if (UhrStartWahl.fest) return@LaunchedEffect
        val geraete = try { Api.myDevices() } catch (_: Exception) { return@LaunchedEffect }
        if (UhrStartWahl.fest) return@LaunchedEffect
        if (geraete.any { it.revokedAt == null } && tab == "anleitung") tab = "einstellungen"
        UhrStartWahl.fest = true
    }
    Column {
        Reiterleiste(reiter, tab, { UhrStartWahl.fest = true; tab = it })
        Spacer(Modifier.height(12.dp))
        when (tab) {
            "anleitung" -> UhrAnleitung(onConnect = { UhrStartWahl.fest = true; tab = "uhren" })
            "einstellungen" -> UhrEinstellungen()
            "uhren" -> {
                // Verbinden (Code eingeben/erzeugen), dann die Uhren je Plattform, zuletzt die Liste der verbundenen Uhren.
                // Rueckmeldung „gespeichert" steht seit 28.09.2026 direkt unter dem jeweiligen Regler (wie die PWA).
                // Wer nur eines von beiden hat (Garmin-Uhr gekoppelt ODER Garmin Connect), bekommt den Hinweis aufs andere.
                GarminBeidesHinweis(zu = "gc")
                GarminPairScreen(onBack = {}, eingebettet = true)
                Spacer(Modifier.height(8.dp))
                WatchCard(ctx)
                HuaweiKarte()
                SuuntoKarte()
                Spacer(Modifier.height(8.dp))
                PairedDevicesCard()
            }
        }
    }
}

/** Uhr › Einstellungen mit eigener Reiterzeile wie im Web (Account.tsx EinstellungenReiter, 02.11.2026):
 * Uhr-Einstellungen | Zifferblaetter / Datenfelder | Community-Layouts | Eigene Layouts | On-Foil-Alarm.
 * Die ersten beiden laden und speichern dasselbe Profil (DataFieldsScreen mit `teil`). */
@Composable
private fun UhrEinstellungen() {
    val ctx = LocalContext.current
    val reiter = listOf(
        ReiterDef("uhr", I18n.t("tab.watchSettingsUhr")),
        ReiterDef("seiten", I18n.t("account.tabFaces")),
        ReiterDef("community", I18n.t("lay.galleryTitle")),
        ReiterDef("eigene", I18n.t("account.toLayouts")),
        ReiterDef("alarm", I18n.t("account.tabAlarm")),
    )
    var tab by rememberReiter("uhreinst", reiter.map { it.id }, "uhr")
    Column {
        Reiterleiste(reiter, tab, { tab = it })
        Spacer(Modifier.height(12.dp))
        when (tab) {
            "uhr" -> DataFieldsScreen(onBack = {}, eingebettet = true, teil = "einstellungen")
            // Der Galerie-Knopf in den Datenseiten springt hier auf den Nachbar-Reiter statt auf eine eigene Seite.
            "seiten" -> DataFieldsScreen(onBack = {}, onGallery = { tab = "community" }, eingebettet = true, teil = "seiten")
            "community" -> LayoutGalleryScreen(onBack = {}, eingebettet = true)
            "eigene" -> {
                // Eigene Layouts baut man im Browser (Editor bewusst nur im Web, Jan 17.08.) — die App hat keine eigene
                // Liste dafuer, also der Weg zur Web-Seite.
                Text(I18n.t("datafields.editorInBrowser"), style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(10.dp))
                OutlinedButton(onClick = {
                    try { ctx.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
                        android.net.Uri.parse(Api.BASE + "/layouts"))) } catch (_: Exception) {}
                }) { Text(I18n.t("account.toLayouts") + " · pumpfoil.org") }
            }
            "alarm" -> AlarmScreen(onBack = {}, eingebettet = true)
        }
    }
}

// Wear-OS-Status: zeigt, ob unsere App auf der gekoppelten Uhr ist. Wenn die Uhr gekoppelt
// ist, die App aber fehlt -> Button öffnet den Play Store DIREKT auf der Uhr. Updates laufen
// danach automatisch über den Play Store (kein eigener Updater nötig/möglich).
@Composable
fun WatchCard(ctx: android.content.Context) {
    val paired by WatchSync.watchPaired.collectAsState()
    val installed by WatchSync.watchInstalled.collectAsState()
    LaunchedEffect(Unit) { WatchSync.refreshConnection(ctx) }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Watch, contentDescription = null)
                Spacer(Modifier.width(10.dp))
                Text(I18n.t("watch.title"), style = MaterialTheme.typography.titleMedium)
            }
            Spacer(Modifier.height(6.dp))
            when {
                installed -> Text(I18n.t("watch.ok"),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                paired -> {
                    Text(I18n.t("watch.notInstalled"),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(8.dp))
                    Button(onClick = { WatchSync.installOnWatch(ctx) }) {
                        Text(I18n.t("watch.install"))
                    }
                }
                else -> Text(I18n.t("watch.none"),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

// Verbundene Uhren mit Aufzeichnungsmodus je Uhr (wie PWA „Verbundene Uhren"). Nur aktive
// (nicht widerrufene) Geräte; Auto-Save + Snackbar-Feedback. FR55-low_accel-Hinweis.
@Composable
fun PairedDevicesCard(onSaved: () -> Unit = {}) {
    val scope = rememberCoroutineScope()
    var devices by remember { mutableStateOf<List<PairedDevice>?>(null) }
    // Ausgeblendete mitladen, sobald man sie sehen will — sonst waere Ausblenden eine Einbahnstrasse.
    var zeigeAusgeblendete by remember { mutableStateOf(false) }
    var neuLaden by remember { mutableStateOf(0) }
    var frage by remember { mutableStateOf<Triple<String, String, () -> Unit>?>(null) }
    // Rueckmeldung je Uhr UND Einstellung (PWA 3ffb76ca, Jan 26.09.2026: „fehlt der uebliche
    // 'gespeichert' hinweis"): die Regler speichern sofort beim Umstellen. „Gespeichert" steht
    // 3 s unter dem Regler; schlaegt es fehl, steht der Fehler da und die Liste wird neu geladen,
    // damit der Regler wieder den echten Wert zeigt. Schluessel "<id>:mode|gnss|water|accel".
    var rueckmeldung by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    var rueckJob by remember { mutableStateOf<kotlinx.coroutines.Job?>(null) }
    fun speichern(k: String, tun: suspend () -> Unit) {
        rueckJob?.cancel()
        rueckmeldung = null
        rueckJob = scope.launch {
            try {
                tun()
                onSaved()
                rueckmeldung = k to true
                kotlinx.coroutines.delay(3000)
                rueckmeldung = null
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (_: Exception) {
                rueckmeldung = k to false
                neuLaden++
            }
        }
    }
    @Composable
    fun Rueck(k: String) {
        val r = rueckmeldung ?: return
        if (r.first != k) return
        Text(I18n.t(if (r.second) "common.saved" else "profile.saveError"),
            style = MaterialTheme.typography.bodyMedium,
            color = if (r.second) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error,
            modifier = Modifier.padding(top = 4.dp))
    }
    // Zaehlt jede frisch geladene Liste mit: die Regler-Zustaende haengen daran, damit sie nach
    // einem fehlgeschlagenen Speichern (-> Neuladen) wieder den Wert vom Server zeigen.
    var ladeStand by remember { mutableStateOf(0) }
    LaunchedEffect(zeigeAusgeblendete, neuLaden) {
        devices = try { Api.myDevices(includeHidden = zeigeAusgeblendete) } catch (_: Exception) { emptyList() }
        ladeStand++
    }
    val active = devices?.filter { it.revokedAt == null } ?: return
    val ausgeblendet = devices?.firstOrNull()?.hiddenTotal ?: 0
    if (active.isEmpty() && ausgeblendet == 0) return

    // Rueckfrage vor Entfernen/Widerrufen — dieselben Texte wie in der PWA.
    frage?.let { (titel, text, tun) ->
        AlertDialog(
            onDismissRequest = { frage = null },
            title = { Text(titel) },
            text = { Text(text, style = MaterialTheme.typography.bodyMedium) },
            confirmButton = { TextButton(onClick = { frage = null; tun() }) { Text(titel) } },
            dismissButton = { TextButton(onClick = { frage = null }) { Text(I18n.t("common.cancel")) } },
        )
    }

    val modes = listOf(
        "full" to I18n.t("account.recordModeFull"),
        "lite" to I18n.t("account.recordModeLite"),
        "gps" to I18n.t("account.recordModeGps"),
    )
    // GNSS-Stufen wie in der PWA. NUR Garmin: nur dort waehlt unsere App die Stufe selbst
    // (ab Uhr 1.0.77). Voreinstellung bleibt das Maximum.
    val gnssStufen = listOf(
        "best" to I18n.t("account.gnssModeBest"),
        "l1" to I18n.t("account.gnssModeL1"),
        "two" to I18n.t("account.gnssModeTwo"),
        "gps" to I18n.t("account.gnssModeGps"),
    )
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp)) {
            Text(I18n.t("account.devicesTitle"), style = MaterialTheme.typography.titleMedium)
            // Was die Regler eigentlich tun — sie wirken auf die UHR und greifen dort beim naechsten
            // App-Start. Ohne den Satz sucht man den Effekt an der falschen Stelle; belegt daran,
            // dass gnss_mode bei ALLEN 115 Garmin-Uhren auf NULL stand.
            Spacer(Modifier.height(4.dp))
            Text(I18n.t("account.devicesSettingsIntro"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            active.forEachIndexed { idx, d ->
                if (idx > 0) HorizontalDivider(Modifier.padding(vertical = 10.dp))
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    // Bild der verknuepften Uhr (nur Garmin, aus dem Simulator; wie im Web), sonst das Symbol
                    val bild = Api.mediaUrl(d.bildUrl)
                    if (bild != null) {
                        coil.compose.AsyncImage(model = bild, contentDescription = null, modifier = Modifier.size(56.dp))
                    } else {
                        Icon(Icons.Filled.Watch, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                    }
                    Spacer(Modifier.width(8.dp))
                    Text(d.model ?: d.label ?: I18n.t("account.deviceUnnamed"), fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
                    d.appVersion?.let { Text("v$it", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                }
                // Update-Hinweis je Uhr — die PWA zeigt ihn seit Langem, die Apps nicht. Ohne ihn
                // faehrt man monatelang eine alte Uhr-App, ohne es zu erfahren. Hier bewusst NUR
                // der Hinweis: den .prg-Download hat das Telefon nicht, die Uhr holt sich das
                // Update ueber ihren eigenen Store.
                if (d.updateAvailable && !d.latestVersion.isNullOrBlank()) {
                    // Bewusst `settings.watchUpdate` und NICHT `account.deviceUpdate`: letzterer
                    // endet auf „→ herunterladen", und den .prg-Download gibt es nur im Web.
                    val plattform = (d.platform ?: "").replaceFirstChar { it.uppercase() }
                    Text(I18n.t("settings.watchUpdate")
                            .replace("{platform}", plattform)
                            .replace("{version}", d.latestVersion),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.tertiary,
                        modifier = Modifier.padding(top = 2.dp))
                }
                Spacer(Modifier.height(6.dp))
                Text(I18n.t("account.recordMode"), style = MaterialTheme.typography.labelMedium)
                var open by remember(d.id) { mutableStateOf(false) }
                var mode by remember(d.id, ladeStand) { mutableStateOf(d.recordMode) }
                Box {
                    OutlinedButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) {
                        Text(modes.firstOrNull { it.first == mode }?.second ?: mode)
                    }
                    DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                        modes.forEach { (id, lbl) ->
                            DropdownMenuItem(text = { Text(lbl) }, onClick = {
                                open = false
                                if (id != mode) { mode = id; speichern("${d.id}:mode") { Api.setDeviceRecordMode(d.id, id) } }
                            })
                        }
                    }
                }
                Rueck("${d.id}:mode")
                if (d.lowAccel && mode == "full") {
                    Text(I18n.t("account.recordModeAutoLite"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.tertiary, modifier = Modifier.padding(top = 4.dp))
                }
                // "Nur GPS" schaltet alles ab, was aus der Bewegung kommt — das MUSS dranstehen.
                // Fehlte der App bisher, obwohl die PWA es zeigt.
                if (mode == "gps") {
                    Text(I18n.t("account.recordModeGpsHint"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.tertiary, modifier = Modifier.padding(top = 4.dp))
                }
                if (d.platform == "garmin") {
                    Text(I18n.t("account.recordModeGarminHint"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                }
                // Satellitensysteme — nur Garmin. Der groesste Akku-Hebel (s. Changelog 17.08.).
                if (d.platform == "garmin") {
                    Spacer(Modifier.height(10.dp))
                    Text(I18n.t("account.gnssMode"), style = MaterialTheme.typography.labelMedium)
                    var gnssOffen by remember(d.id) { mutableStateOf(false) }
                    var gnss by remember(d.id, ladeStand) { mutableStateOf(d.gnssMode ?: "best") }
                    Box {
                        OutlinedButton(onClick = { gnssOffen = true }, modifier = Modifier.fillMaxWidth()) {
                            Text(gnssStufen.firstOrNull { it.first == gnss }?.second ?: gnss)
                        }
                        DropdownMenu(expanded = gnssOffen, onDismissRequest = { gnssOffen = false }) {
                            gnssStufen.forEach { (id, lbl) ->
                                DropdownMenuItem(text = { Text(lbl) }, onClick = {
                                    gnssOffen = false
                                    if (id != gnss) {
                                        gnss = id
                                        speichern("${d.id}:gnss") { Api.setDeviceGnssMode(d.id, id) }
                                    }
                                })
                            }
                        }
                    }
                    Rueck("${d.id}:gnss")
                    Text(I18n.t("account.gnssModeHint"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                }
                // Speicher sparen (Garmin ab 1.0.92): GPS + Bewegungsdaten nur um bewegte Abschnitte. Genau
                // erklaert wie im Web (Jan: „wichtig ist das das genau erklaert wird"), mit den Zahlen DIESER Uhr.
                if (d.gpsSparenMoeglich) {
                    Spacer(Modifier.height(10.dp))
                    var sparen by remember(d.id, ladeStand) { mutableStateOf(d.gpsSparen != false) }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(I18n.t("account.gpsSparen"), style = MaterialTheme.typography.labelMedium, modifier = Modifier.weight(1f))
                        androidx.compose.material3.Switch(checked = sparen, onCheckedChange = { an ->
                            sparen = an
                            speichern("${d.id}:sparen") { Api.setDeviceGpsSparen(d.id, an) }
                        })
                    }
                    Rueck("${d.id}:sparen")
                    val hinweis = MaterialTheme.typography.bodyMedium
                    val grau = MaterialTheme.colorScheme.onSurfaceVariant
                    Text(I18n.t("account.gpsSparenHint"), style = hinweis, color = grau, modifier = Modifier.padding(top = 4.dp))
                    Text(sparUhrText(d), style = hinweis, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.padding(top = 4.dp))
                    Text(I18n.t("account.gpsSparenNotfall"), style = hinweis, color = grau, modifier = Modifier.padding(top = 4.dp))
                    Text(I18n.t("account.gpsSparenAus"), style = hinweis, color = grau, modifier = Modifier.padding(top = 4.dp))
                }
                // Bewegungsdaten in Garmins eigener Aktivitaetsdatei (web 0ec632c7, 21.11.2026): getrennt vom Aufzeichnungs-
                // modus, Jan: „getrennt einstellen koennen ... was aufzeichnen bei uns, was bei garmin connect".
                if (d.fitAccelMoeglich) {
                    Spacer(Modifier.height(10.dp))
                    Text(I18n.t("account.fitAccel"), style = MaterialTheme.typography.labelMedium)
                    var fitOffen by remember(d.id) { mutableStateOf(false) }
                    var fit by remember(d.id, ladeStand) { mutableStateOf(d.fitAccel ?: "auto") }
                    var fitJetzt by remember(d.id, ladeStand) { mutableStateOf(d.fitAccelJetzt) }
                    val fitStufen = listOf(
                        "auto" to I18n.t("account.fitAccelAuto").replace("{jetzt}",
                            I18n.t(if (fitJetzt == true) "account.fitAccelJetztAn" else "account.fitAccelJetztAus")),
                        "on" to I18n.t("account.fitAccelOn"),
                        "off" to I18n.t("account.fitAccelOff"),
                    )
                    Box {
                        OutlinedButton(onClick = { fitOffen = true }, modifier = Modifier.fillMaxWidth()) {
                            Text(fitStufen.firstOrNull { it.first == fit }?.second ?: fit)
                        }
                        DropdownMenu(expanded = fitOffen, onDismissRequest = { fitOffen = false }) {
                            fitStufen.forEach { (id, lbl) ->
                                DropdownMenuItem(text = { Text(lbl) }, onClick = {
                                    fitOffen = false
                                    if (id != fit) {
                                        fit = id
                                        speichern("${d.id}:fitAccel") { Api.setDeviceFitAccel(d.id, id)?.let { fitJetzt = it } }
                                    }
                                })
                            }
                        }
                    }
                    Rueck("${d.id}:fitAccel")
                    Text(I18n.t("account.fitAccelHint"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
                    if (mode == "gps" && fitJetzt == false) {
                        Text(I18n.t("account.fitAccelNirgends"), style = MaterialTheme.typography.bodyMedium,
                            fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.tertiary, modifier = Modifier.padding(top = 4.dp))
                    }
                    if (d.fitAccelAlt) {
                        Text(I18n.t("account.fitAccelUpdate"), style = MaterialTheme.typography.bodyMedium,
                            fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.tertiary, modifier = Modifier.padding(top = 4.dp))
                    }
                }
                // Je Uhr NUR, was sie auch umsetzt — wie die PWA (Jan, 25.09.2026: „je uhr einfach
                // nur das anbieten was auch sinn ergibt"). Wassersperre: alle ausser Garmin, dort hat
                // der Aufnahme-Bildschirm gar keine Tipp-Behandlung.
                if (d.platform != "garmin") {
                    Spacer(Modifier.height(10.dp))
                    UhrAuswahl(
                        titel = I18n.t("account.waterLock"),
                        optionen = listOf(
                            "auto" to I18n.t("account.waterLockAuto"),
                            "on" to I18n.t("account.waterLockOn"),
                            "off" to I18n.t("account.waterLockOff"),
                        ),
                        start = d.waterLock ?: "auto",
                        schluessel = d.id,
                        stand = ladeStand,
                        hinweis = I18n.t("account.waterLockHint"),
                        rueck = { Rueck("${d.id}:water") },
                    ) { id -> speichern("${d.id}:water") { Api.setDeviceWaterLock(d.id, id) } }
                }
                // Eigene Layouts je Uhr (Web Account.tsx): warum sie gerade keine bekommt, und nach Abstuerzen der Weg zurueck.
                if (d.layoutCapable && d.layoutState != null && d.layoutState != "on") {
                    Text(I18n.t("account.layoutState.${d.layoutState}"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 10.dp))
                }
                if (d.layoutCanaryCount > 0) {
                    val gelb = androidx.compose.ui.graphics.Color(0xFFF59E0B)
                    val form = androidx.compose.foundation.shape.RoundedCornerShape(8.dp)
                    Column(Modifier.fillMaxWidth().padding(top = 10.dp).background(gelb.copy(alpha = 0.10f), form)
                        .border(1.dp, gelb.copy(alpha = 0.4f), form).padding(10.dp)) {
                        Text(I18n.t("account.layoutCanary").replace("{n}", "${d.layoutCanaryCount}"), style = MaterialTheme.typography.bodyMedium)
                        OutlinedButton(onClick = {
                            scope.launch { try { Api.resetLayoutCanary(d.id) } catch (_: Exception) {}; neuLaden++ }
                        }, modifier = Modifier.padding(top = 6.dp)) { Text(I18n.t("account.layoutCanaryReset")) }
                    }
                }
                // Wake-up-Schalter je Uhr entfernt (06.12.2026): die Wear-App wertet ihn seit 1.2.40 nicht mehr aus (Messweg mit Batching, Server-Notschalter accelBatch); ein Nutzer schaltete ihn ein und hielt ihn fuer wirksam. Endpunkt/Feld bleiben fuer aeltere Apps.

                // Aufraeumen je Uhr — bisher nur in der PWA, dadurch war eine verkaufte oder
                // doppelt gepairte Uhr aus den Apps nicht loszuwerden.
                //  * Ausblenden ist reversibel und rein kosmetisch (die Uhr laedt weiter hoch).
                //  * Entfernen NUR ohne Session — sonst verliert die Session ihre Geraetezuordnung;
                //    das trifft genau die fehlgeschlagenen Pairing-Versuche.
                //  * Widerrufen macht den Token ungueltig, die Sessions bleiben.
                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    TextButton(onClick = {
                        scope.launch {
                            try { Api.hideDevice(d.id, d.hiddenAt == null) } catch (_: Exception) {}
                            neuLaden++
                        }
                    }) { Text(I18n.t(if (d.hiddenAt != null) "account.deviceUnhide" else "account.deviceHide")) }
                    if (d.sessions == 0) {
                        TextButton(onClick = {
                            val name = d.model ?: d.label ?: I18n.t("account.deviceUnnamed")
                            frage = Triple(
                                I18n.t("account.deviceForget"),
                                I18n.t("account.deviceForgetConfirm").replace("{name}", name),
                            ) {
                                scope.launch {
                                    try { Api.forgetDevice(d.id) } catch (_: Exception) {}
                                    neuLaden++
                                }
                            }
                        }) { Text(I18n.t("account.deviceForget")) }
                    }
                    TextButton(onClick = {
                        val name = d.model ?: d.label ?: I18n.t("account.deviceUnnamed")
                        frage = Triple(
                            I18n.t("account.deviceRevoke"),
                            I18n.t("account.revokeConfirm").replace("{name}", name),
                        ) {
                            scope.launch {
                                try { Api.revokeDevice(d.id) } catch (_: Exception) {}
                                neuLaden++
                            }
                        }
                    }) { Text(I18n.t("account.deviceRevoke"), color = MaterialTheme.colorScheme.error) }
                }
            }
            Text(I18n.t("account.deviceHideHint"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp))
            // "N ausgeblendete anzeigen" — ohne das waere Ausblenden auf dem Handy endgueltig.
            if (ausgeblendet > 0 || zeigeAusgeblendete) {
                TextButton(onClick = { zeigeAusgeblendete = !zeigeAusgeblendete }) {
                    Text(if (zeigeAusgeblendete) I18n.t("account.devicesHideHidden")
                         else I18n.t("account.devicesShowHidden").replace("{n}", ausgeblendet.toString()))
                }
            }
        }
    }
}


/** Auswahl je Uhr (Titel, Knopf mit Aufklappliste, Hinweis darunter) — dieselbe Form wie
 *  Aufzeichnungsmodus und GNSS-Stufe, fuer die Einstellungen, die nur manche Uhren haben. */
@Composable
private fun UhrAuswahl(
    titel: String,
    optionen: List<Pair<String, String>>,
    start: String,
    schluessel: Int,
    hinweis: String,
    stand: Int = 0,
    rueck: @Composable () -> Unit = {},
    onWahl: (String) -> Unit,
) {
    Text(titel, style = MaterialTheme.typography.labelMedium)
    var offen by remember(schluessel) { mutableStateOf(false) }
    var wert by remember(schluessel, start, stand) { mutableStateOf(start) }
    Box {
        OutlinedButton(onClick = { offen = true }, modifier = Modifier.fillMaxWidth()) {
            Text(optionen.firstOrNull { it.first == wert }?.second ?: wert)
        }
        DropdownMenu(expanded = offen, onDismissRequest = { offen = false }) {
            optionen.forEach { (id, lbl) ->
                DropdownMenuItem(text = { Text(lbl) }, onClick = {
                    offen = false
                    if (id != wert) { wert = id; onWahl(id) }
                })
            }
        }
    }
    // „Gespeichert"/Fehler direkt unter dem Regler, vor dem Hinweis — wie in der PWA.
    rueck()
    Text(hinweis, style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp))
}


// HUAWEI-Uhr (Beta, 07.10.2026): nur sichtbar, wenn Huawei Health auf dem Handy ist oder schon
// verbunden wurde — alle anderen sehen nichts davon. Die Uhren-App schickt ihre Aufnahmen ueber
// dieses Handy (HuaweiBruecke); hier verbindet man und sieht, ob etwas wartet oder klemmt.
@Composable
fun HuaweiKarte() {
    val ctx = LocalContext.current
    val st by HuaweiBruecke.stand.collectAsState()
    LaunchedEffect(Unit) { HuaweiBruecke.start(ctx) }
    if (!HuaweiBruecke.karteZeigen(ctx, st)) return
    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Column(Modifier.padding(16.dp)) {
            Text(I18n.t("huawei.title"), style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(4.dp))
            Text(I18n.t("huawei.body"), style = MaterialTheme.typography.bodyMedium)
            if (st.verbunden && st.uhren.isNotEmpty()) {
                Spacer(Modifier.height(6.dp))
                Text(I18n.t("huawei.connected").replace("{uhren}", st.uhren.joinToString(", ")),
                    style = MaterialTheme.typography.bodyMedium)
            }
            HuaweiSchritte(st)
            // Zwei Balken, unabhaengig voneinander und auch gleichzeitig: Uhr -> Handy (Dateien,
            // je ~5 s Aufnahme; die Uhr zeigt dieselbe Zahl) und Handy -> Server (Chunks).
            if (st.empfGesamt > 0 && st.empfFertig < st.empfGesamt) {
                // Meldet sich die Uhr mitten in einer Ladung nicht mehr, steht das da — sonst sieht
                // ein abgebrochener Transfer aus wie ein langsamer (Regel 13.09.: nicht stumm).
                var jetzt by remember { mutableLongStateOf(System.currentTimeMillis()) }
                LaunchedEffect(st.empfLetzteMs) {
                    while (true) { jetzt = System.currentTimeMillis(); kotlinx.coroutines.delay(5000) }
                }
                Spacer(Modifier.height(8.dp))
                Text(I18n.t("huawei.receiving").replace("{a}", st.empfFertig.toString())
                    .replace("{b}", st.empfGesamt.toString()), style = MaterialTheme.typography.bodyMedium)
                LinearProgressIndicator(progress = { st.empfAnteil },
                    modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
                if (jetzt - st.empfLetzteMs > 30_000) {
                    Text(I18n.t("huawei.watchSilent"), style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 4.dp))
                }
            }
            if (st.laedt && st.hochGesamt > 0) {
                Spacer(Modifier.height(8.dp))
                Text(I18n.t("huawei.uploading").replace("{a}", st.hochFertig.toString())
                    .replace("{b}", st.hochGesamt.toString()), style = MaterialTheme.typography.bodyMedium)
                LinearProgressIndicator(progress = { (st.hochFertig.toFloat() / st.hochGesamt).coerceIn(0f, 1f) },
                    modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
            } else if (st.offen > 0) {
                Spacer(Modifier.height(6.dp))
                Text(I18n.t("huawei.pending").replace("{n}", st.offen.toString()),
                    style = MaterialTheme.typography.bodyMedium)
            }
            // Fehler stehen sichtbar da, solange es sie gibt (Berechtigungen nie stumm scheitern).
            val fehler = when {
                st.fehler.isEmpty() -> ""
                st.fehler == "health" -> I18n.t("huawei.errHealth")
                st.fehler == "config" -> I18n.t("huawei.errConfig")
                st.fehler == "keine-uhr" -> I18n.t("huawei.errNoWatch")
                st.fehler == "abgelehnt" -> I18n.t("huawei.errDenied")
                st.fehler == "scope" -> I18n.t("huawei.hint.scope")
                else -> I18n.t("huawei.errOther").replace("{f}", st.fehler)
            }
            if (fehler.isNotEmpty()) {
                Spacer(Modifier.height(6.dp))
                Text(fehler, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
            }
            Spacer(Modifier.height(8.dp))
            // Upload haengt (Netz weg, Server-Fehler): von Hand neu anstossen. Bereits angekommene
            // Chunks fragt der Upload beim Server ab und schickt sie nicht noch einmal.
            if (st.offen > 0 && !st.laedt) {
                OutlinedButton(onClick = { HuaweiBruecke.hochladen(ctx) }) { Text(I18n.t("huawei.retry")) }
                Spacer(Modifier.height(4.dp))
            }
            if (st.verbunden) {
                // Fragt Handy und Uhr ab und oeffnet dabei Pumpfoil auf der Uhr (Ping) — deshalb nur auf Knopfdruck.
                OutlinedButton(onClick = { HuaweiBruecke.pruefen(ctx) }) { Text(I18n.t("huawei.check")) }
                Spacer(Modifier.height(4.dp))
                OutlinedButton(onClick = { HuaweiBruecke.trennen(ctx) }) { Text(I18n.t("huawei.disconnect")) }
            } else {
                Button(onClick = { (ctx as? android.app.Activity)?.let { HuaweiBruecke.verbinden(it) } }) {
                    Text(I18n.t("huawei.connect"))
                }
            }
        }
    }
}

/**
 * Woran haengt es? (23.12.2026: ein Pruefer meldete nur „kann das Handy nicht mit der Uhr verbinden".) Schritt fuer Schritt
 * bis zum ersten, der fehlt — was danach kommt, kann noch gar nicht gehen und wuerde nur ablenken.
 */
@Composable
private fun HuaweiSchritte(st: HuaweiBruecke.Stand) {
    val schritte = ArrayList<Pair<Boolean?, String>>()
    fun dazu(ok: Boolean?, ja: String, nein: String): Boolean {
        if (ok != null) schritte.add(ok to I18n.t(if (ok) ja else nein))
        return ok != false
    }
    if (dazu(st.healthDa, "huawei.st.healthOk", "huawei.st.healthNo") &&
        (st.verbunden || dazu(if (st.hmsFehlt) false else null, "", "huawei.st.hmsNo")) &&
        dazu(st.berechtigt ?: st.verbunden, "huawei.st.permOk", "huawei.st.permNo") && st.verbunden &&
        dazu(st.uhrVerbunden, "huawei.st.watchOk", "huawei.st.watchNo") &&
        dazu(st.uhrenApp, "huawei.st.appOk", "huawei.st.appNo") && st.letzteMeldungMs == 0L) {
        schritte.add(false to I18n.t("huawei.st.neverMsg"))
    }
    if (st.letzteMeldungMs > 0L) {
        val wann = java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT)
            .format(java.util.Date(st.letzteMeldungMs))
        schritte.add(true to I18n.t("huawei.st.lastMsg").replace("{t}", wann))
    }
    // Kein Dialog gekommen (Huawei-FAQ): Health darf auf fremden Handys oft keine Fenster aus dem Hintergrund zeigen.
    val hinweis = if (st.dialogOffen && st.berechtigt == null && !st.verbunden) I18n.t("huawei.hint.popup") else null
    Column(Modifier.padding(top = 8.dp)) {
        for ((ok, text) in schritte) Row(Modifier.padding(top = 2.dp)) {
            Text(if (ok == true) "✓" else "✗", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.width(22.dp),
                color = if (ok == true) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error)
            Text(text, style = MaterialTheme.typography.bodyMedium)
        }
        hinweis?.let { Text(it, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 6.dp)) }
    }
}

// Suunto-Uhr (Beta, 17.10.2026): nur sichtbar, wenn ein Suunto-Konto verknuepft ist oder der
// Empfang schon an ist. Die SuuntoPlus-App schickt Rohdaten ueber dieses Handy (SuuntoBruecke);
// ohne Handy in Reichweite kommen nur GPS, Puls und die 5 Werte der Uhr ueber die Suunto-Cloud.
@Composable
fun SuuntoKarte() {
    val ctx = LocalContext.current
    val st by SuuntoBruecke.stand.collectAsState()
    var verknuepft by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        // Bruecke nur mit verknuepftem Suunto-Konto (Jan, 18.10.2026); offline gilt der letzte Stand.
        val konto = try { Api.integrationStatus("suunto").linked } catch (_: Exception) { null }
        SuuntoBruecke.start(ctx, konto)
        verknuepft = SuuntoBruecke.verknuepft(ctx)
    }
    val rechte = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions()) {
        SuuntoBruecke.einschalten(ctx)   // prueft selbst und meldet „rechte", wenn abgelehnt
    }
    if (!verknuepft) return
    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Column(Modifier.padding(16.dp)) {
            Text(I18n.t("suunto.title"), style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(4.dp))
            Text(I18n.t("suunto.body"), style = MaterialTheme.typography.bodyMedium)
            if (st.an) {
                Spacer(Modifier.height(6.dp))
                val zeile = when {
                    st.verbunden && st.aufnahme -> I18n.t("suunto.receiving").replace("{s}", (st.empfangenS / 60).toString())
                    st.verbunden -> I18n.t("suunto.connected").replace("{uhr}", st.uhr.ifBlank { "Suunto" })
                    st.werben -> I18n.t("suunto.waiting")
                    else -> ""
                }
                if (zeile.isNotEmpty()) Text(zeile, style = MaterialTheme.typography.bodyMedium)
                if (st.verlorenS > 0) Text(I18n.t("suunto.lost").replace("{s}", st.verlorenS.toString()),
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
            }
            if (st.offen > 0 && !st.aufnahme) {
                Spacer(Modifier.height(6.dp))
                Text(I18n.t("huawei.pending").replace("{n}", st.offen.toString()), style = MaterialTheme.typography.bodyMedium)
            }
            val fehler = when {
                st.fehler.isEmpty() -> ""
                st.fehler == "rechte" -> I18n.t("suunto.errPerm")
                st.fehler == "bt" -> I18n.t("suunto.errBt")
                else -> I18n.t("huawei.errOther").replace("{f}", st.fehler)
            }
            if (fehler.isNotEmpty()) {
                Spacer(Modifier.height(6.dp))
                Text(fehler, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
            }
            Spacer(Modifier.height(8.dp))
            if (st.offen > 0 && !st.laedt) {
                OutlinedButton(onClick = { SuuntoBruecke.hochladen(ctx) }) { Text(I18n.t("huawei.retry")) }
                Spacer(Modifier.height(4.dp))
            }
            if (st.an) {
                OutlinedButton(onClick = { SuuntoBruecke.ausschalten(ctx) }) { Text(I18n.t("suunto.off")) }
            } else {
                Button(onClick = {
                    val n = SuuntoBruecke.benoetigteRechte()
                    if (n.isEmpty() || SuuntoBruecke.rechte(ctx)) SuuntoBruecke.einschalten(ctx) else rechte.launch(n)
                }) { Text(I18n.t("suunto.on")) }
            }
        }
    }
}

// Aufnahmezeit bis „Speicher voll" fuer den Hinweis bei Speicher sparen — dieselbe Rechnung wie das Web
// (Account.tsx sparMinuten) und die Uhr: 90 % der gemessenen Grenze, 11,5 KB/min bei 25 Hz, 6,1 bei 10 Hz,
// 2,5 nur GPS; mit Sparen bleiben meist 30–50 % gespeichert -> Faktor 2 bis 3. Ohne Messung keine Zahl.
private fun sparUhrText(d: PairedDevice): String {
    val kb = d.speicherKb
    if (kb <= 0 || kb >= 5000) return I18n.t("account.gpsSparenUhrUnbekannt")
    val modus = when {
        d.seitenKlasse == "lite" || d.recordMode == "gps" -> "gps"
        d.recordMode == "lite" || d.lowAccel -> "lite"
        else -> "full"
    }
    val kbMin = when (modus) { "gps" -> 2.5; "lite" -> 6.1; else -> 11.5 }
    val ohne = Math.round(kb * 0.9 / kbMin).toInt()
    val modusText = I18n.t(when (modus) { "gps" -> "account.sparModusGps"; "lite" -> "account.sparModusLite"; else -> "account.sparModusFull" })
    return I18n.t("account.gpsSparenUhr")
        .replace("{kb}", kb.toString()).replace("{modus}", modusText)
        .replace("{ohne}", ohne.toString()).replace("{von}", (ohne * 2).toString()).replace("{bis}", (ohne * 3).toString())
}

/**
 * Uhren und verknuepfte Konten in EINER Ansicht (Web LinkedAccounts.tsx `eingebettet`, 02.11.2026): Home › Uhren und
 * Einstellungen › Uhren. Zweite Zeile direkt unter der Hauptzeile: Uhr | Polar | COROS | Suunto | Xiaomi — je Anbieter
 * ein Reiter wie im Web (Strava zeigt die App nicht, es ist zurueckgestellt). MCP stand bis 22.11.2026 hier als Reiter,
 * jetzt unter Einstellungen › Konto (Web 3139830a2: unter „Uhr" kaum zu finden, unter Konto vermutet).
 */
@Composable
fun UhrenKontenBereich() {
    // Garmin Connect nur, wenn der Server es diesem Konto anbietet (vor der Freigabe nur Admins/Tester).
    var garmin by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { garmin = try { Api.integrationStatus("garmin").available } catch (_: Exception) { false } }
    val reiter = listOfNotNull(
        ReiterDef("uhr", I18n.t("nav.watch")),
        if (garmin) ReiterDef("garmin", "Garmin Connect") else null,
        ReiterDef("polar", "Polar"),
        ReiterDef("coros", "COROS"),
        ReiterDef("suunto", "Suunto"),
        ReiterDef("xiaomi", "Xiaomi"),
    )
    var tab by rememberReiter("konten", listOf("uhr", "garmin", "polar", "coros", "suunto", "xiaomi"), "uhr")
    Column {
        Reiterleiste(reiter, tab, { tab = it }, stufe = 2)
        Spacer(Modifier.height(10.dp))
        if (tab == "uhr") UhrBereich()
        // key: je Anbieter eine eigene Instanz, damit Stand und Lade-Effekte beim Reiterwechsel neu anlaufen.
        else androidx.compose.runtime.key(tab) { LinkedAccountsScreen(onBack = {}, eingebettet = true, nur = tab) }
        Spacer(Modifier.height(16.dp))
    }
}
