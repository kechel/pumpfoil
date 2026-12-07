package org.pumpfoil.app

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Surface
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.material.icons.filled.Groups
import androidx.compose.material.icons.filled.Flag
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.Calculate
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.automirrored.filled.CompareArrows
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.QueryStats
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Surfing
import androidx.compose.material.icons.filled.Vibration
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.NewReleases
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.Watch
import androidx.compose.material.icons.filled.FileUpload
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.Switch
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import kotlinx.coroutines.launch
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProfileScreen(onLogout: () -> Unit, onFoilCalc: () -> Unit = {}, onFoilStats: () -> Unit = {}, onCompare: () -> Unit = {}, onImprint: () -> Unit = {}, onOnboarding: () -> Unit = {}, onChangelog: () -> Unit = {},
                  // Eingebettete Teile (App-Port Phase 6, 04.11.2026): Freunde und Team brauchen ihre Wege nach draussen.
                  onOpenFoiler: (Int) -> Unit = {}, onOpenSpot: (String) -> Unit = {}, onOpenTeam: (String) -> Unit = {},
                  onAlleTeams: () -> Unit = {}, onTeamGegruendet: (String) -> Unit = {}, onOpenSession: (Int) -> Unit = {}) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var profile by remember { mutableStateOf<Profile?>(null) }
    var editing by remember { mutableStateOf(false) }
    var draftName by remember { mutableStateOf("") }
    var confirmingDelete by remember { mutableStateOf(false) }
    var exportBusy by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        profile = try { Api.me() } catch (e: Exception) { null }
    }
    // „Meine Foils & Sportarten" (Jan, 21.10.2026, wie im Web): Standard vorn und hervorgehoben,
    // dann die an der Uhr waehlbaren Sportarten bzw. die eigenen Foils.
    var meineSportarten by remember { mutableStateOf<List<Pair<String, Boolean>>>(emptyList()) }
    var meineFoils by remember { mutableStateOf<List<Pair<String, Boolean>>>(emptyList()) }
    LaunchedEffect(Unit) {
        try {
            val st = Api.settings()
            val def = (st["default_sport_class"] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() } ?: "pumpfoil"
            standardSport = def
            val mine = (st["my_sports"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList()
            meineSportarten = listOf(I18n.t("cls.sport.$def") to true) +
                sortiereSports(SPORTS.filter { it != def && it in mine }).map { I18n.t("cls.sport.$it") to false }
            val foilIds = (st["my_foils"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.intOrNull } ?: emptyList()
            val defFoil = (st["foil_id"] as? JsonPrimitive)?.intOrNull
            if (foilIds.isNotEmpty()) {
                val byId = Api.foils().associateBy { it.id }
                meineFoils = foilIds.mapNotNull { byId[it] }
                    .map { foilLabel(it.brand, it.model, it.size, it.aspectRatio) to (it.id == defFoil) }
                    .sortedBy { !it.second }
            }
        } catch (_: Exception) {}
    }
    val avatarPicker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch {
            val bytes = withContext(Dispatchers.IO) { ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() } }
            if (bytes != null) {
                try { Api.uploadAvatar(bytes); profile = Api.me() } catch (_: Exception) {}
            }
        }
    }

    if (editing) {
        AlertDialog(
            onDismissRequest = { editing = false },
            title = { Text(I18n.t("profile.editName")) },
            text = {
                OutlinedTextField(value = draftName, onValueChange = { draftName = it }, singleLine = true)
            },
            confirmButton = {
                TextButton(onClick = {
                    val n = draftName.trim()
                    editing = false
                    if (n.isNotEmpty()) scope.launch {
                        try { profile = Api.updateDisplayName(n) } catch (_: Exception) {}
                    }
                }) { Text(I18n.t("common.save")) }
            },
            dismissButton = { TextButton(onClick = { editing = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
    // Einstellungen mit Reitern wie im Web (Settings.tsx, docs/UX-IA.md App-Port Phase 6): Uebersicht · Ich · Uhren · Freunde ·
    // Team · Sportarten · Ausruestung · Fahren · Privatsphaere · Darstellung · Konto. Die Kacheln der Uebersicht schalten auf
    // den jeweiligen Reiter (keine eigenen Seiten). Freunde gibt es unter 13 nicht (Server: 403), wie bisher.
    val z = rememberEinstellungenStand()
    val fedAktiv = rememberFedAktiv()
    val reiter = listOfNotNull(
        ReiterDef("uebersicht", I18n.t("tab.overview")),
        ReiterDef("ich", I18n.t("ptab.me")),   // „Ich" an zweiter Stelle (Web c40c8424, 11.11.2026)
        ReiterDef("konten", I18n.t("ptab.watches")),
        if (profile?.socialAllowed != false) ReiterDef("freunde", I18n.t("friends.title")) else null,
        ReiterDef("team", I18n.t("tab.team")),
        ReiterDef("sportarten", I18n.t("mySpots.sports")),
        ReiterDef("ausruestung", I18n.t("gear.title")),
        ReiterDef("fahren", I18n.t("ptab.riding")),
        ReiterDef("privat", I18n.t("ptab.privacy")),
        ReiterDef("darstellung", I18n.t("ptab.display")),
        ReiterDef("konto", I18n.t("ptab.account")),
        // Federation (07.12.2026, wie web Settings.tsx): nur wenn der Server sie hat (/api/fed/* sonst 404); Eigenname, unuebersetzt
        if (fedAktiv == true) ReiterDef("federation", "Federation") else null,
    )
    var tab by rememberReiter("einstellungen", reiter.map { it.id }, "uebersicht")
    Scaffold(topBar = { PumpfoilTopBar(I18n.t("nav.settings")) { SyncIndicator() } },
             snackbarHost = { androidx.compose.material3.SnackbarHost(z.snackHost) }) { pad ->
      Column(Modifier.padding(pad).fillMaxSize()) {
        // Uhren und Ausruestung haben eine zweite Reiterzeile -> aktiven Reiter in deren Farbe hinterlegen.
        Reiterleiste(reiter, tab, { tab = it }, unter = tab == "konten" || tab == "ausruestung")
        if (tab == "ausruestung") {
            // Die Teile der Ausruestung scrollen selbst (Listen mit dem Katalog) — deshalb ausserhalb der scrollenden Spalte.
            AusruestungInhalt(Modifier.fillMaxWidth().weight(1f), stufe = 2)
            return@Column
        }
        if (tab == "sportarten") {
            // Standard-Sportart, Auswahl an der Uhr und Ausruestung je Sportart — scrollt selbst wie die Ausruestung.
            Box(Modifier.fillMaxWidth().weight(1f)) { FoilsScreen(teil = "sport", eingebettet = true) }
            return@Column
        }
        androidx.compose.runtime.key(tab) {
        Column(Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())
                   .padding(horizontal = 16.dp, vertical = if (tab == "konten") 0.dp else 16.dp)) {
          when (tab) {
            "uebersicht" -> {
                // Sprache GANZ OBEN, noch vor den Kacheln (Web, Jan 02.11.2026).
                EinstellungenTeil(z, "sprache")
                HandyRecorderSchalter()
                // Uhr und verknuepfte Konten als EIN Eintrag zum Reiter „Uhren" (Web: eine Kachel, 02.11.2026).
                ListItem(
                    modifier = Modifier.clickable { tab = "konten" },
                    headlineContent = { Text(I18n.t("tab.watchAccounts")) },
                    supportingContent = { Text(I18n.t("watch.sectionSub")) },
                    leadingContent = { Icon(Icons.Filled.Watch, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                // Freunde verwalten (Jan, 15.10.2026: „zwischen verknuepfte Konten und meine foils und ein
                // 'neu' Badge mit dran"). Die Zahl zaehlt offene Anfragen an mich. Unter 13 gibt es
                // keine Freunde (Server: 403) — dann faellt der Eintrag weg, wie Chat und Community.
                var anfragen by remember { mutableStateOf(0) }
                LaunchedEffect(Unit) { anfragen = try { Api.friendsCount() } catch (_: Exception) { 0 } }
                if (profile?.socialAllowed != false) ListItem(
                    modifier = Modifier.clickable { tab = "freunde" },
                    headlineContent = {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(I18n.t("friends.manage"))
                            Spacer(Modifier.width(8.dp))
                            NeuBadge()
                            if (anfragen > 0) {
                                Spacer(Modifier.width(6.dp))
                                Surface(shape = CircleShape, color = MaterialTheme.colorScheme.primary) {
                                    Text("$anfragen", style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold,
                                        color = MaterialTheme.colorScheme.onPrimary,
                                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 1.dp))
                                }
                            }
                        }
                    },
                    supportingContent = { Text(I18n.t("friends.profileHint")) },
                    leadingContent = { Icon(Icons.Filled.Groups, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                // Teams (01.11.2026, wie der Knopf „Team" auf der Profilseite im Web): eigene Teams, Alle Teams, Gruenden.
                // Offene Beitrittsanfragen (nur Leitung/Moderatoren) als Zahl wie bei den Freunden.
                var teamAnfragen by remember { mutableStateOf(0) }
                LaunchedEffect(Unit) { teamAnfragen = try { Api.teamsMine().sumOf { it.anfragen } } catch (_: Exception) { 0 } }
                ListItem(
                    modifier = Modifier.clickable { tab = "team" },
                    headlineContent = {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(I18n.t("team.meine"))
                            if (teamAnfragen > 0) {
                                Spacer(Modifier.width(8.dp))
                                Surface(shape = CircleShape, color = MaterialTheme.colorScheme.primary) {
                                    Text("$teamAnfragen", style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold,
                                        color = MaterialTheme.colorScheme.onPrimary,
                                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 1.dp))
                                }
                            }
                        }
                    },
                    supportingContent = { Text(I18n.t("team.profilHinweis")) },
                    // Teams: drei Personen (Web TeamIcon, 06.11.2026) — die Fahne steht seitdem fuer Events.
                    leadingContent = { Icon(TeamSymbol, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                ListItem(
                    modifier = Modifier.clickable { tab = "ausruestung" },
                    headlineContent = { Text(I18n.t("gear.title")) },
                    supportingContent = {
                        if (meineSportarten.isEmpty() && meineFoils.isEmpty()) Text(I18n.t("profile.foilsSub"))
                        else Column {
                            val hervor = MaterialTheme.colorScheme.primary
                            listOf(meineSportarten, meineFoils).filter { it.isNotEmpty() }.forEach { zeile ->
                                Text(buildAnnotatedString {
                                    zeile.forEachIndexed { i, (txt, std) ->
                                        if (i > 0) append(" · ")
                                        if (std) withStyle(SpanStyle(color = hervor)) { append(txt) } else append(txt)
                                    }
                                })
                            }
                        }
                    },
                    leadingContent = { FoilIcon(tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                // Aktivitaet importieren (Web: Kachel zur Seite /import) — hier gleich die Dateiauswahl des vorhandenen
                // Imports (ImportFileButton); die neue Session oeffnet sich danach wie in „Meine Sessions".
                ImportFileButton({ neueId -> if (neueId != null) onOpenSession(neueId) }, knopf = { start, busy, fortschritt ->
                    ListItem(
                        modifier = Modifier.clickable(enabled = !busy) { start() },
                        headlineContent = { Text(I18n.t("import.title")) },
                        supportingContent = if (busy) ({ Text(fortschritt.ifEmpty { "…" }) }) else null,
                        leadingContent = { Icon(Icons.Filled.FileUpload, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                        trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                    )
                })
                ListItem(
                    modifier = Modifier.clickable { onFoilCalc() },
                    headlineContent = { Text(I18n.t("profile.calc")) },
                    supportingContent = { Text(I18n.t("profile.calcSub")) },
                    leadingContent = { Icon(Icons.Filled.Calculate, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                ListItem(
                    modifier = Modifier.clickable { onFoilStats() },
                    headlineContent = { Text(I18n.t("profile.stats")) },
                    supportingContent = { Text(I18n.t("profile.statsSub")) },
                    leadingContent = { Icon(Icons.Filled.QueryStats, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                ListItem(
                    modifier = Modifier.clickable { onCompare() },
                    headlineContent = { Text(I18n.t("profile.compare")) },
                    supportingContent = { Text(I18n.t("profile.compareSub")) },
                    leadingContent = { Icon(Icons.AutoMirrored.Filled.CompareArrows, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                // Changelog nativ (12.10.2026, Nutzer-Meldung) — wie der Menuepunkt im Web.
                ListItem(
                    modifier = Modifier.clickable { onChangelog() },
                    headlineContent = { Text(I18n.t("nav.changelog")) },
                    leadingContent = { Icon(Icons.Filled.NewReleases, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                ListItem(
                    modifier = Modifier.clickable { onImprint() },
                    headlineContent = { Text(I18n.t("nav.imprint")) },
                    leadingContent = { Icon(Icons.Filled.Info, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                // Social-Kanäle (wie im Web-Menü): öffnen im Browser/der jeweiligen App.
                run {
                    val ctxSocial = LocalContext.current
                    fun open(url: String) {
                        try { ctxSocial.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } catch (_: Exception) {}
                    }
                    Row(Modifier.padding(start = 16.dp, top = 6.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        TextButton(onClick = { open("https://www.youtube.com/@pumpfoil-org") }) { Text("YouTube") }
                        TextButton(onClick = { open("https://www.instagram.com/pumpfoil_org/") }) { Text("Instagram") }
                        TextButton(onClick = { open("https://www.tiktok.com/@pumpfoil.org") }) { Text("TikTok") }
                    }
                }
            }
            "konten" -> UhrenKontenBereich()
            "freunde" -> FreundeScreen(onBack = {}, onOpenFoiler = onOpenFoiler, onOpenSpot = onOpenSpot, eingebettet = true)
            "team" -> MeineTeamsInhalt(onOpenTeam, onAlleTeams, onTeamGegruendet)
            "ich" -> {
                // Ueberschrift wie im Web (Settings.tsx, Karte „Profilbild").
                Text(I18n.t("profile.avatar"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(bottom = 8.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    val avatar = Api.mediaUrl(profile?.avatarUrl)
                    val pickAvatar = { avatarPicker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }
                    if (avatar != null) {
                        AsyncImage(
                            model = avatar,
                            contentDescription = I18n.t("a11y.avatarChange"),
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.size(56.dp).clip(CircleShape).clickable { pickAvatar() },
                        )
                    } else {
                        Icon(
                            Icons.Filled.AccountCircle, contentDescription = I18n.t("a11y.avatarAdd"),
                            modifier = Modifier.size(56.dp).clip(CircleShape).clickable { pickAvatar() },
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Spacer(Modifier.width(14.dp))
                    Column(Modifier.weight(1f)) {
                        Text(profile?.displayName ?: "—", style = MaterialTheme.typography.titleLarge)
                        profile?.email?.let {
                            Text(it, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        // Bild entfernen wie im Web (Settings.tsx): nur wenn eins gesetzt ist; danach Platzhalter.
                        if (avatar != null) {
                            TextButton(onClick = {
                                scope.launch { try { profile = Api.deleteAvatar() } catch (_: Exception) {} }
                            }, contentPadding = PaddingValues(0.dp)) { Text(I18n.t("profile.removeImg")) }
                        }
                    }
                    IconButton(onClick = { draftName = profile?.displayName ?: ""; editing = true }) {
                        Icon(Icons.Filled.Edit, contentDescription = I18n.t("a11y.nameChange"))
                    }
                }
                Spacer(Modifier.height(20.dp))
                // Nationalitaet direkt unter dem Namen (Web Settings.tsx, 02.11.2026).
                LandKarteProfil(onSaved = { z.flashSaved() })
                // Wertungsklasse unter der Nationalitaet (Web a2081ec0, 10.11.2026): nur fuer den Filter der Event-Bestenlisten.
                WertungsklasseKarte(onSaved = { z.flashSaved() })
                EinstellungenTeil(z, "ich")
            }
            "fahren" -> EinstellungenTeil(z, "fahren")   // Handy-Recorder seit 05.11.2026 in der Uebersicht
            "privat" -> {
                // Federation: Weg zu Zustimmung, Privatsphaere im Netz und „Meine Daten" (web Settings.tsx, settings.fedLink)
                if (fedAktiv == true) FedPrivatLink { tab = "federation" }
                EinstellungenTeil(z, "privat")
            }
            "federation" -> FedEinstellungen()
            "darstellung" -> EinstellungenTeil(z, "darstellung")
            "konto" -> {
                EinstellungenTeil(z, "konto")
                // Einrichtungs-Assistent: fuer ALLE und jederzeit, nicht nur fuer neue Konten
                // (die erreicht zusaetzlich die Weiche beim ersten Login).
                ListItem(
                    modifier = Modifier.clickable { onOnboarding() },
                    headlineContent = { Text(I18n.t("onb.startTitle")) },
                    supportingContent = { Text(I18n.t("onb.startSub")) },
                    leadingContent = { Icon(Icons.Filled.Settings, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                    trailingContent = { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null) },
                )
                // DEBUG: Age-Gate erzwingen (nur Debug-Build) — verifiziert Feed/Chat-Sperre.
                if (BuildConfig.DEBUG) {
                    Spacer(Modifier.height(20.dp))
                    Text("DEBUG · Age-Gate", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                    Text("social_allowed = ${profile?.socialAllowed}", style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { scope.launch { profile = try { Api.setAgeRange(false, "under13") } catch (_: Exception) { profile } } }) {
                            Text("Gate AN (<13)")
                        }
                        OutlinedButton(onClick = { scope.launch { profile = try { Api.setAgeRange(true, "18+") } catch (_: Exception) { profile } } }) {
                            Text("AUS (18+)")
                        }
                    }
                    Text(I18n.t("profile.restartHint"),
                        style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Spacer(Modifier.height(24.dp))
                Button(
                    onClick = { Api.logout(ctx); onLogout() },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
                ) {
                    Text(I18n.t("profile.logout"))
                }
                // „Daten & Konto" als Ueberschrift wie im Web (Settings.tsx) ueber Datenauskunft und Konto-Loeschung.
                Spacer(Modifier.height(20.dp))
                Text(I18n.t("profile.dataTitle"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                // Datenauskunft (DSGVO-Gegenstueck zur Loeschung, wie in der PWA unter Einstellungen):
                // JSON in den Cache schreiben und ans System-Teilen-Blatt geben — Android hat keinen
                // Browser-Download. Derselbe Weg wie der GPX/FIT-Export der Session-Ansicht.
                Spacer(Modifier.height(8.dp))
                TextButton(
                    enabled = !exportBusy,
                    onClick = {
                        exportBusy = true
                        scope.launch {
                            try {
                                val dir = java.io.File(ctx.cacheDir, "shared").apply { mkdirs() }
                                val f = java.io.File(dir, "pumpfoil-export.json")
                                // In die Datei STREAMEN, nicht in den Speicher: der Export ist bei
                                // vielen Sessions dreistellig MB gross (s. Api.exportMyDataToFile).
                                Api.exportMyDataToFile(f)
                                val uri = androidx.core.content.FileProvider.getUriForFile(
                                    ctx, "${ctx.packageName}.fileprovider", f)
                                val send = android.content.Intent(android.content.Intent.ACTION_SEND).apply {
                                    type = "application/json"
                                    putExtra(android.content.Intent.EXTRA_STREAM, uri)
                                    addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                }
                                ctx.startActivity(android.content.Intent.createChooser(
                                    send, I18n.t("profile.exportData")))
                            } catch (_: Exception) {
                            } finally { exportBusy = false }
                        }
                    },
                ) { Text(I18n.t("profile.exportData")) }
                // Konto-Löschung (Google-Play-Pflicht, analog Apple 5.1.1(v)): DSGVO-Delete + Logout.
                Spacer(Modifier.height(8.dp))
                TextButton(onClick = { confirmingDelete = true }) {
                    Text(I18n.t("profile.deleteAccount"), color = MaterialTheme.colorScheme.error)
                }
                Spacer(Modifier.height(16.dp))
                Text(
                    "Pumpfoil v${BuildConfig.VERSION_NAME}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                // Nur Debug: App-Rating-Dialog neu triggerbar machen (Test-Flags löschen).
                if (BuildConfig.DEBUG) {
                    TextButton(onClick = {
                        ctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE).edit()
                            .remove("rating_done").remove("rating_snooze").remove("rating_min_count").remove("rating_fb_count").apply()
                    }) { Text("↻ Rating-Test zurücksetzen") }
                }
            }
          }
            // Platz, damit der letzte Button nicht hinter der Mobile-Bottom-Nav klebt.
            Spacer(Modifier.height(96.dp))
        }
        }
      }
    }

    if (confirmingDelete) {
        AlertDialog(
            onDismissRequest = { confirmingDelete = false },
            title = { Text(I18n.t("profile.deleteAccount")) },
            text = { Text(I18n.t("profile.deleteConfirm")) },
            confirmButton = {
                TextButton(onClick = {
                    confirmingDelete = false
                    scope.launch {
                        try { Api.deleteAccount() } catch (_: Exception) {}
                        Api.logout(ctx); onLogout()
                    }
                }) { Text(I18n.t("profile.deleteConfirmBtn"), color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirmingDelete = false }) { Text(I18n.t("common.cancel")) } },
        )
    }
}

// Unser Foil-Icon (Flügel + Mast + Basis) — portiert aus dem Web (Icons.tsx FoilIcon).
@Composable
fun FoilIcon(modifier: Modifier = Modifier, tint: androidx.compose.ui.graphics.Color = MaterialTheme.colorScheme.primary) {
    androidx.compose.foundation.Canvas(modifier.size(24.dp)) {
        val u = size.minDimension / 24f
        val sw = 2f * u
        val wing = androidx.compose.ui.graphics.Path().apply {
            moveTo(2 * u, 7 * u)
            cubicTo(8 * u, 4 * u, 16 * u, 4 * u, 22 * u, 7 * u)
            cubicTo(16 * u, 9.5f * u, 8 * u, 9.5f * u, 2 * u, 7 * u)
            close()
        }
        drawPath(wing, tint, style = androidx.compose.ui.graphics.drawscope.Stroke(
            width = sw, cap = androidx.compose.ui.graphics.StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round))
        drawLine(tint, androidx.compose.ui.geometry.Offset(12 * u, 7 * u), androidx.compose.ui.geometry.Offset(12 * u, 18 * u),
            strokeWidth = sw, cap = androidx.compose.ui.graphics.StrokeCap.Round)
        drawLine(tint, androidx.compose.ui.geometry.Offset(8.5f * u, 18 * u), androidx.compose.ui.geometry.Offset(15.5f * u, 18 * u),
            strokeWidth = sw, cap = androidx.compose.ui.graphics.StrokeCap.Round)
    }
}

/** Schalter „Handy-Recorder" (+ Live-Upload). Seit 05.11.2026 in Einstellungen › Uebersicht direkt unter der Sprache
 *  (Jan: „das ist das erste was viele suchen die die app gerade neu installiert haben"); vorher im Reiter Fahren.
 *  Haengt NUR am lokalen Schalter `phone_rec_enabled` und steuert den Aufnehmen-Knopf auf der Startseite. */
@Composable
private fun HandyRecorderSchalter() {
    val pctx = LocalContext.current
    var phoneRec by remember {
        mutableStateOf(pctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
            .getBoolean("phone_rec_enabled", false))
    }
    ListItem(
        headlineContent = { Text(I18n.t("profile.phoneRec")) },
        supportingContent = {
            Column {
                Text(I18n.t("profile.phoneRecSub"))
                if (phoneRec) Text(I18n.t("rec.waterproof"),
                    fontWeight = androidx.compose.ui.text.font.FontWeight.Bold,
                    color = MaterialTheme.colorScheme.error)
            }
        },
        trailingContent = {
            Switch(checked = phoneRec, onCheckedChange = {
                phoneRec = it
                pctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
                    .edit().putBoolean("phone_rec_enabled", it).apply()
            })
        },
    )
    // Live-Upload waehrend der Aufnahme (Recorder.liveLoop), Standard an.
    if (phoneRec) {
        var live by remember {
            mutableStateOf(pctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
                .getBoolean("phone_live_upload", true))
        }
        ListItem(
            headlineContent = { Text(I18n.t("profile.phoneLive")) },   // ohne Erklaertext (Jan, 18.10.2026)
            trailingContent = {
                Switch(checked = live, onCheckedChange = {
                    live = it
                    pctx.getSharedPreferences("pumpfoil", android.content.Context.MODE_PRIVATE)
                        .edit().putBoolean("phone_live_upload", it).apply()
                })
            },
        )
    }
}
