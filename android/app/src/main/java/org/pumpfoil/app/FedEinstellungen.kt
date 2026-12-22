package org.pumpfoil.app

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil.compose.AsyncImage
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.sin

// Einstellungen › Federation fuer Fahrer (07.12.2026) — Abbild von web/src/federation/FedEinstellungen.tsx mit denselben
// Reitern: Netz (FedMesh schlicht), Plattformen (FedSchaufenster), Zustimmung (NetzweitErstwahl bzw. NetzweitKonto mit
// „Beenden"), Meine Daten (FedMeineDaten), Privatsphaere im Netz, Verlauf (Einwilligungs-Register), Stufen (FedStufen).
// Kein Admin-Teil. Texte aus dem Federation-Woerterbuch (I18nFed.kt).

/** Den Link zu einer Fremdadresse nur oeffnen, wenn sie http(s) ist (web linkUrl, R2-F13). */
private fun fedOeffnen(ctx: android.content.Context, url: String?) {
    val u = url?.trim() ?: return
    if (!u.startsWith("https://", true) && !u.startsWith("http://", true)) return
    try { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u))) } catch (_: Exception) {}
}

private fun ohneSchema(u: String) = u.replace(Regex("^https?://"), "").trimEnd('/')

/** Dialog-Rahmen der Federation (web Dialog aus FedPartnerBearbeiten): breit, scrollbar, X oben rechts. */
@Composable
fun FedDialog(onZu: () -> Unit, inhalt: @Composable ColumnScope.() -> Unit) {
    Dialog(onDismissRequest = onZu, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(shape = RoundedCornerShape(24.dp), tonalElevation = 6.dp,
            modifier = Modifier.padding(16.dp).widthIn(max = 720.dp).fillMaxWidth()) {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp), content = inhalt)
        }
    }
}

// ---------------------------------------------------------------- Hauptseite

/** Netz ruht (Web federation/NetzRuhtHinweis.tsx, wo="einstellungen"): Link auf Nerd-Analysen Teil 7 (was die Federation ist). */
@Composable
private fun NetzRuhtHinweis(dabei: Boolean) {
    val uri = androidx.compose.ui.platform.LocalUriHandler.current
    FedKasten(rand = Color(0xFFF59E0B).copy(alpha = 0.4f)) {
        Text(ft("ruht.titel"), fontWeight = FontWeight.Bold)
        Text(ft("ruht.text"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
        if (dabei) Text(ft("ruht.dabei"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 8.dp))
        Text(ft("ruht.linkFed"), color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.SemiBold,
            textDecoration = androidx.compose.ui.text.style.TextDecoration.Underline,
            modifier = Modifier.padding(top = 8.dp).clickable { runCatching { uri.openUri(teamWebUrl("/nerd-analysen-7")) } })
    }
}

@Composable
fun FedEinstellungen() {
    var d by remember { mutableStateOf<FedFreigaben?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { try { d = FedApi.freigaben() } catch (e: Exception) { fehler = fedFehlerRoh(e) } }
    val ctx = LocalContext.current
    fehler?.let { FedKasten { FedFehler(it) }; return }
    val a = d ?: run { FedLaden(); return }
    a.gast?.let { g ->
        FedKasten {
            WeiterleitungSchalter()
            Text(ft("fed.gast", "heimat" to g.heimat), fontWeight = FontWeight.SemiBold)
            TextButton(onClick = { fedOeffnen(ctx, "${g.heimatUrl.trimEnd('/')}/federation/einstellungen") }) { Text("${g.heimat} ↗") }
        }
        return
    }
    val reiter = listOf("netz", "plattformen", "zustimmung", "daten", "privat", "verlauf", "stufen")
        .map { ReiterDef(it, ft("einstellungen.reiter.$it")) }
    var tab by rememberReiter("federation", reiter.map { it.id }, "netz")
    // Netz ruht (Web NetzRuhtHinweis, 22.12.2026): Kasten ueber den Reitern, solange der Server das Performance-Board ohne
    // Zustimmung oeffnet (performance_tor=false). Reiter bleiben bedienbar; wer frueher zugestimmt hat, bekommt einen Satz dazu.
    var stand by remember { mutableStateOf<NetzStand?>(null) }
    LaunchedEffect(Unit) { stand = runCatching { FedApi.global() }.getOrNull() }
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        stand?.takeIf { !it.performanceTor }?.let { NetzRuhtHinweis(dabei = it.fedGlobal == true) }
        Reiterleiste(reiter, tab, { tab = it }, stufe = 2)
        when (tab) {
            "netz" -> FedMeshSchlicht()
            "plattformen" -> FedSchaufenster()
            "zustimmung" -> FedKasten {
                NetzweitSchalter()
                JungHinweis()
                // Ausweich-Uploads: wo Aufnahmen voruebergehend liegen koennen
                FedKasten { Text(ftFett(ft("einstellungen.ausfall")), style = MaterialTheme.typography.bodySmall) }
            }
            "daten" -> FedKasten { FedMeineDaten() }
            "privat" -> FedKasten { NetzPrivat() }
            "verlauf" -> FedKasten { MeineZustimmungen() }
            "stufen" -> FedStufen()
        }
    }
}

/** Kachel unter Einstellungen › Privatsphaere mit dem Weg zum Federation-Reiter (web Settings.tsx, settings.fedLink). */
@Composable
fun FedPrivatLink(onOeffnen: () -> Unit) {
    val p = MaterialTheme.colorScheme.primary
    FedKasten(Modifier.padding(bottom = 16.dp).clip(RoundedCornerShape(12.dp)).clickable(onClick = onOeffnen),
        rand = p.copy(alpha = 0.4f), grund = p.copy(alpha = 0.10f)) {
        Text(androidx.compose.ui.text.buildAnnotatedString {
            pushStyle(androidx.compose.ui.text.SpanStyle(fontWeight = FontWeight.Bold)); append("Federation: "); pop()
            append(ft("settings.fedLink"))
        }, style = MaterialTheme.typography.bodyMedium)
    }
}

// ---------------------------------------------------------------- Gast: Weiterleitung an die Heimat

@Composable
private fun WeiterleitungSchalter() {
    var s by remember { mutableStateOf<FedWeiterleitung?>(null) }
    var frage by remember { mutableStateOf<FedFrage?>(null) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { s = runCatching { FedApi.weiterleitung() }.getOrNull() }
    val w = s ?: return
    if (!w.gast || !w.verteiler) return
    val h = w.heimat ?: ""
    fun setzen(an: Boolean) {
        val tun: suspend () -> Unit = { runCatching { FedApi.weiterleitungSetzen(an) }.getOrNull()?.let { s = w.copy(weiterleitung = it) } }
        // Einschalten mit Rueckfrage, Ausschalten sofort (wie im Web)
        if (an) frage = FedFrage(ft("einstellungen.weiterFrage", "h" to h) + "\n\n" + ft("consent.weiterleitung"), tun)
        else scope.launch { tun() }
    }
    FedKasten(Modifier.padding(bottom = 12.dp)) {
        FedHaken(ft("einstellungen.weiterHaken", "h" to h), an = w.weiterleitung, fett = true) { setzen(it) }
        FedGrau(ft("consent.weiterleitung"))
    }
    FedFrageDialog(frage) { frage = null }
}

// ---------------------------------------------------------------- Zustimmung

/** Vor der ersten Entscheidung die volle Wahl, danach zusammengeklappt (Stand, Bearbeiten, Beenden) — web NetzweitSchalter. */
@Composable
private fun NetzweitSchalter() {
    var s by remember { mutableStateOf<NetzStand?>(null) }
    var zaehler by remember { mutableStateOf(0) }
    LaunchedEffect(zaehler) { runCatching { FedApi.global() }.getOrNull()?.let { s = it } }
    val st = s ?: return
    if (st.istGast) return
    Box(Modifier.padding(bottom = 12.dp)) {
        FedKasten {
            if (st.fedGlobal == null) NetzweitErstwahl(st, onGeaendert = { zaehler++ })
            else NetzweitKonto(st, laden = { zaehler++ })
        }
    }
}

/** Stand als Anzeige, Aendern im Popup (erst „Speichern & anwenden" schickt es ab), darunter „Beenden" mit den Folgen. */
@Composable
private fun NetzweitKonto(s: NetzStand, laden: () -> Unit) {
    val scope = rememberCoroutineScope()
    var offen by remember { mutableStateOf(false) }
    var ja by remember { mutableStateOf(false) }
    var umfang by remember { mutableStateOf(2) }
    var felder by remember { mutableStateOf(NetzFelder.VORGABE) }
    var busy by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val dabei = s.fedGlobal == true
    val umfangJetzt = if (dabei && !s.detailsNetzweit) 1 else 2
    val stand = if (dabei) (if (s.detailsNetzweit) ft("netzweit.kurzStufe2") else ft("netzweit.kurzStufe1"))
                else ft("netzweitBeenden.youDontTakePartIn")
    val geaendert = ja != dabei || (ja && umfang != umfangJetzt)
    Row(verticalAlignment = Alignment.Top) {
        Text(stand, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        Spacer(Modifier.width(8.dp))
        OutlinedButton(onClick = { ja = dabei; umfang = umfangJetzt; felder = NetzFelder.VORGABE; fehler = null; offen = true }) {
            Text(ft("netzweitBeenden.edit"))
        }
    }
    if (dabei) Box(Modifier.padding(top = 8.dp)) { FedOhnePartner(s) }
    if (offen) FedDialog(onZu = { offen = false }) {
        // Ein einmal gesetztes Ja laesst sich hier nicht abwaehlen — Beenden ist der eigene Weg mit den Folgen
        NetzweitWahl(s, onGeaendert = {}, imKonto = true, fehlerVonAussen = fehler,
            entwurf = NetzEntwurf(ja, umfang, { ja = if (dabei) true else it }, { umfang = it }, felder, { felder = it }))
        Row(Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { offen = false }) { Text(ft("netzweitBeenden.cancel")) }
            Spacer(Modifier.width(8.dp))
            Button(enabled = !busy && geaendert, onClick = {
                busy = true; fehler = null
                scope.launch {
                    try {
                        if (ja && !dabei) { FedApi.globalSetzen(true); FedApi.felderSpeichern(felder) }
                        if (ja && (umfang == 2) != s.detailsNetzweit) FedApi.detailsSetzen(umfang == 2)
                        offen = false
                    } catch (e: Exception) { fehler = netzFehlerText(e, speichern = true) }
                    finally { busy = false; laden() }
                }
            }) { Text(ft("netzweitBeenden.saveApply")) }
        }
    }
    NetzweitBeenden(s, laden)
}

/** „Netzweite Teilnahme beenden" — wie eine Loeschung, mit aufklappbarer Folgenliste (Memory netzweit-widerruf-offen). */
@Composable
private fun NetzweitBeenden(s: NetzStand, laden: () -> Unit) {
    val scope = rememberCoroutineScope()
    var offen by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var fertig by remember { mutableStateOf<String?>(null) }
    if (s.fedGlobal != true && fertig == null) return
    HorizontalDivider(Modifier.padding(top = 12.dp, bottom = 12.dp))
    fertig?.let { Text(it, style = MaterialTheme.typography.bodyMedium); return }
    Text(ft("netzweitBeenden.endNetworkWideParticipation"), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
    if (!offen) {
        TextButton(onClick = { offen = true }) { Text(ft("netzweitBeenden.whatHappensThen")) }
        return
    }
    Column(Modifier.padding(top = 6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        for (i in 1..5) Text("• " + ft("netzweitBeenden.folge$i"), style = MaterialTheme.typography.bodySmall)
    }
    Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        OutlinedButton(enabled = !busy, colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
            border = androidx.compose.foundation.BorderStroke(1.dp, MaterialTheme.colorScheme.error.copy(alpha = 0.5f)),
            onClick = {
                busy = true
                scope.launch {
                    fertig = try {
                        val (ev, te) = FedApi.globalSetzen(false)
                        offen = false
                        ft("netzweitBeenden.endedLeftEventSAnd", "wert" to ev, "wert2" to te)
                    } catch (e: Exception) { fedFehlerRoh(e) }
                    busy = false; laden()
                }
            }) { Text(ft("netzweitBeenden.endNetworkWideParticipation")) }
        Spacer(Modifier.width(8.dp))
        TextButton(onClick = { offen = false }) { Text(ft("netzweitBeenden.cancel")) }
    }
}

/** Unter 16: nichts verlaesst den Server. */
@Composable
private fun JungHinweis() {
    val w = rememberFedLaden { FedApi.global() }
    if (w?.jung != true) return
    Box(Modifier.padding(bottom = 12.dp)) { FedHinweisGelb(ft("einstellungen.jung")) }
}

// ---------------------------------------------------------------- Meine Daten

@Composable
private fun FedMeineDaten() {
    var d by remember { mutableStateOf<FedMeineDatenAntwort?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val ctx = LocalContext.current
    LaunchedEffect(Unit) { try { d = FedApi.meineDaten() } catch (e: Exception) { fehler = fedFehlerRoh(e) } }
    fehler?.let { FedFehler(it); return }
    val a = d ?: run { FedLaden(); return }
    if (a.gast) { Text(ft("meineDaten.gast"), style = MaterialTheme.typography.bodyMedium); return }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(ft("meineDaten.titel"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        FedGrau(ft("meineDaten.intro"))
        Text(ft("meineDaten.wahl.${(a.stufe ?: 0).coerceIn(0, 2)}"), style = MaterialTheme.typography.bodyMedium)
        if (a.verbunden.isEmpty()) FedHinweisGelb(ft("consent.netzweit.ohnePartner"))
        if (a.partner.isEmpty()) FedGrau(ft("meineDaten.keinPartner"))
        for (p in a.partner) FedKasten {
            Text(ohneSchema(p.basisUrl), fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.primary,
                modifier = Modifier.clickable { fedOeffnen(ctx, p.basisUrl) })
            if (p.ersatz) Text(ft("meineDaten.ersatz"), style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 4.dp))
            else {
                FedGrau((if (p.gleicherBetreiber) ft("meineDaten.gleich") + " " else "") +
                    ft(if (p.stufe2Verbindung) "meineDaten.verbindung" else "meineDaten.verbindungOhneS2", "n" to p.stufe))
                Spacer(Modifier.height(6.dp))
                DatenZeile(ft("meineDaten.profil"), if (p.profil) ft("meineDaten.ja") else ft("meineDaten.nein"))
                DatenZeile(ft("meineDaten.sessions"), p.sessions.toString())
                if (p.stufe2Verbindung) DatenZeile(ft("meineDaten.details"), p.details.toString())
                DatenZeile(ft("meineDaten.zuletzt"), p.zuletzt?.let { fedZeit(it) } ?: ft("meineDaten.nie"))
                if (p.zuletzt != null && p.quittiertBisAktuell != null)
                    FedGrau(if (p.quittiertBisAktuell) ft("meineDaten.quittiert") else ft("meineDaten.unbestaetigt"), Modifier.padding(top = 4.dp))
                if (p.wartet > 0) Text(ft(if (p.wartet == 1) "meineDaten.wartet1" else "meineDaten.wartetN", "n" to p.wartet),
                    style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, color = Color(0xFFD97706),
                    modifier = Modifier.padding(top = 4.dp))
            }
        }
        if (a.weitere.isNotEmpty()) FedGrau(ft("meineDaten.weitere") + " " + a.weitere.joinToString(", "))
    }
}

@Composable
private fun DatenZeile(was: String, wert: String) {
    HorizontalDivider()
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Text(was, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(1f))
        Text(wert, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
    }
}

// ---------------------------------------------------------------- Privatsphaere im Netz

private data class NetzFeldText(val feld: String, val was: String, val lokal: String, val netzAus: String, val netzAn: String?)

private fun netzFelderText() = listOf("ort", "uhrzeit", "puls").map { f ->
    NetzFeldText(f, ft("consent.netz.$f.was"), ft("consent.netz.$f.lokal"), ft("consent.netz.$f.netzAus"),
        if (f == "puls") ft("consent.netz.puls.netzAn") else null)
}

/** Tabelle nur Anzeige, Haken im Popup, ein Speichern (web NetzPrivat). Vom Knoten gesperrte Felder sichtbar, nicht aenderbar. */
@Composable
private fun NetzPrivat() {
    val scope = rememberCoroutineScope()
    var n by remember { mutableStateOf<Map<String, Boolean>?>(null) }
    var kn by remember { mutableStateOf<Map<String, Boolean>>(emptyMap()) }
    var fb by remember { mutableStateOf<FedFahrtbild?>(null) }
    var entwurf by remember { mutableStateOf<Map<String, Boolean>?>(null) }
    var fbEntwurf by remember { mutableStateOf<Boolean?>(null) }
    var busy by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) {
        runCatching { FedApi.netzPrivat() }.getOrNull()?.let { n = it.felder; kn = it.knoten }
        fb = runCatching { FedApi.fahrtbild() }.getOrNull()
    }
    val felder = netzFelderText()
    val jetzt = n ?: return
    fun frei(f: String) = kn[f] != false
    fun fbText(an: Boolean) = if (an) ft("einstellungen.fahrtbildAn") else ft("einstellungen.fahrtbildAus")
    fun zeile(f: NetzFeldText, an: Boolean) =
        if (!frei(f.feld)) "${f.netzAus} — ${ft("einstellungen.knotenSperrt")}" else if (an) (f.netzAn ?: ft("einstellungen.gezeigt")) else f.netzAus
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(ft("einstellungen.privTitel"), fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        OutlinedButton(onClick = { fehler = null; entwurf = jetzt; fbEntwurf = fb?.an }) { Text(ft("einstellungen.bearbeiten")) }
    }
    Spacer(Modifier.height(8.dp))
    // Je Feld: was · auf diesem Server · im Netz (am Handy untereinander statt drei Spalten)
    for (f in felder) PrivatZeile(f.was, f.lokal, zeile(f, jetzt[f.feld] == true), jetzt[f.feld] == true && frei(f.feld))
    fb?.let { b ->
        PrivatZeile(ft("einstellungen.pictureOfTheRide"), ft("einstellungen.mapWithTrack"),
            fbText(b.an) + if (b.eigen == null) ft("einstellungen.thisServerSDefault") else "", b.an)
    }
    FedGrau(ft("einstellungen.privHinweis"), Modifier.padding(top = 6.dp))
    val e = entwurf ?: return
    val geaendert = felder.any { (e[it.feld] == true) != (jetzt[it.feld] == true) } || (fb != null && fbEntwurf != null && fbEntwurf != fb?.an)
    FedDialog(onZu = { entwurf = null }) {
        Text(ft("einstellungen.privTitel"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(8.dp))
        for (f in felder) {
            HorizontalDivider()
            FedHaken(f.was, an = frei(f.feld) && e[f.feld] == true, enabled = frei(f.feld), fett = true) { entwurf = e + (f.feld to it) }
            FedGrau("${ft("einstellungen.privNetz")}: ${zeile(f, e[f.feld] == true)}", Modifier.padding(start = 48.dp, bottom = 6.dp))
        }
        val fe = fbEntwurf
        if (fb != null && fe != null) {
            HorizontalDivider()
            FedHaken(ft("einstellungen.pictureOfTheRide"), an = fe, fett = true) { fbEntwurf = it }
            FedGrau("${ft("einstellungen.privNetz")}: ${fbText(fe)}", Modifier.padding(start = 48.dp, bottom = 6.dp))
        }
        FedGrau(ft("einstellungen.privHinweis"), Modifier.padding(top = 6.dp))
        FedFehler(fehler)
        Row(Modifier.fillMaxWidth().padding(top = 12.dp), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { entwurf = null }) { Text(ft("einstellungen.abbrechen")) }
            Spacer(Modifier.width(8.dp))
            Button(enabled = !busy && geaendert, onClick = {
                busy = true; fehler = null
                scope.launch {
                    try {
                        val r = FedApi.netzPrivatSetzen(felder.associate { it.feld to (e[it.feld] == true) })
                        val fbNeu = fbEntwurf
                        if (fb != null && fbNeu != null && fbNeu != fb?.an) fb = FedApi.fahrtbildSetzen(fbNeu)
                        n = r.felder; kn = r.knoten; entwurf = null
                    } catch (x: Exception) { fehler = fedFehlerRoh(x) } finally { busy = false }
                }
            }) { Text(ft("einstellungen.speichern")) }
        }
    }
}

@Composable
private fun PrivatZeile(was: String, lokal: String, netz: String, hervor: Boolean) {
    HorizontalDivider()
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Text(was, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
        FedGrau("${ft("einstellungen.privHier")}: $lokal")
        Text("${ft("einstellungen.privNetz")}: $netz", style = MaterialTheme.typography.bodySmall,
            fontWeight = if (hervor) FontWeight.SemiBold else FontWeight.Normal,
            color = if (hervor) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

// ---------------------------------------------------------------- Verlauf der Zustimmungen

private fun artText(a: String): String {
    val teile = a.split(":")
    val f = teile.first(); val r = teile.drop(1)
    return when (f) {
        "netzweit" -> ft("einstellungen.art.netzweit")
        "details_netzweit" -> ft("einstellungen.art.details")
        "stufe" -> ft("einstellungen.art.stufe", "z" to r.joinToString(":"))
        "live" -> ft("einstellungen.art.live", "f" to r.getOrElse(1) { "" }, "z" to r.getOrElse(0) { "" })
        "event" -> ft("einstellungen.art.event", "e" to r.getOrElse(1) { "" }, "g" to r.getOrElse(0) { "" })
        "team" -> ft("einstellungen.art.team", "t" to r.getOrElse(0) { "" })
        else -> a
    }
}

/** Was der Fahrer wann in welcher Textfassung zugestimmt oder widerrufen hat (web MeineZustimmungen, aufklappbar). */
@Composable
private fun MeineZustimmungen() {
    val d = rememberFedLaden { FedApi.einwilligungen() } ?: return
    var offen by remember { mutableStateOf(false) }
    fun det(x: FedEinw): String {
        val st = (x.details?.get("stufe") as? kotlinx.serialization.json.JsonPrimitive)?.let { p -> if (p.isString) null else p.content.toDoubleOrNull() }
        return if (st != null) " · ${ft("einstellungen.stufeKurz")} ${st.toInt()}" else ""
    }
    Row(Modifier.fillMaxWidth().clickable { offen = !offen }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(ft("einstellungen.meine", "n" to d.stand.size), fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        Icon(if (offen) Icons.AutoMirrored.Filled.KeyboardArrowLeft else Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null)
    }
    if (!offen) return
    Spacer(Modifier.height(6.dp))
    if (d.stand.isEmpty()) Text(ft("einstellungen.keine"), style = MaterialTheme.typography.bodyMedium)
    for (x in d.stand) Text("• " + artText(x.art) + det(x) + " — " + ft("einstellungen.seit") + " " + fedZeit(x.zeit) +
        " (" + ft("einstellungen.fassung") + " " + x.textfassung + ")", style = MaterialTheme.typography.bodySmall,
        modifier = Modifier.padding(vertical = 2.dp))
    Text(ft("einstellungen.verlauf"), fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
    for (x in d.verlauf) Text(androidx.compose.ui.text.buildAnnotatedString {
        append(fedZeit(x.zeit) + " · " + artText(x.art) + det(x) + " · ")
        pushStyle(androidx.compose.ui.text.SpanStyle(fontWeight = FontWeight.Bold)); append(x.wert); pop()
        append(" · " + ft("einstellungen.fassungKurz") + " " + x.textfassung)
        append(when (x.weg) { "bestand" -> ft("einstellungen.bestand"); "umstellung" -> ft("einstellungen.umstellung"); else -> "" })
    }, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(vertical = 1.dp))
    FedGrau(ft("einstellungen.anhaengen"), Modifier.padding(top = 8.dp))
}

// ---------------------------------------------------------------- Stufen

/** Aufbau der Kaesten (Zahl der Punkte je Teil) — wie web FedStufen.STRUKTUR; die Texte stehen im Woerterbuch. */
private data class Kasten(val nr: String, val uebertragen: Int, val gespeichert: Int, val nicht: Int, val weiter: Int)
private val STRUKTUR = listOf(
    Kasten("immer", 17, 7, 4, 32), Kasten("1", 24, 6, 4, 14), Kasten("2", 8, 5, 3, 9), Kasten("3", 2, 2, 2, 4),
    Kasten("4", 2, 5, 3, 5), Kasten("5", 5, 2, 2, 11), Kasten("relay", 8, 3, 4, 5),
)

/**
 * Was je Stufe ausgetauscht wird (web FedStufen, ohne die Kaesten „rest"/„wer" — die stehen dort in eigenen Reitern).
 * Das Schaubild stufen.svg zeigt die App nicht (offen: SVG-Darstellung).
 */
@Composable
private fun FedStufen() {
    var offen by remember { mutableStateOf(true) }
    FedKasten {
        Row(Modifier.fillMaxWidth().clickable { offen = !offen }, verticalAlignment = Alignment.CenterVertically) {
            Text(ft("stufen.whatIsExchangedAtEach"), fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            FedGrau(if (offen) ft("stufen.hide") else ft("stufen.show"))
        }
        if (!offen) return@FedKasten
        FedGrau(ft("stufen.intro"), Modifier.padding(top = 4.dp, bottom = 12.dp))
        for (k in STRUKTUR) {
            KastenAnsicht(k)
            Spacer(Modifier.height(10.dp))
        }
    }
}

@Composable
private fun KastenAnsicht(k: Kasten) {
    fun t(x: String) = ft("stufen.k.${k.nr}.$x")
    fun liste(teil: String, n: Int) = (1..n).map { t("$teil.$it") }
    FedKasten {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (k.nr != "immer") {
                Text(if (k.nr == "relay") "Relay" else ft("stufen.level", "nr" to k.nr), style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onPrimary,
                    modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.primary).padding(horizontal = 8.dp, vertical = 2.dp))
                Spacer(Modifier.width(8.dp))
            }
            Text(t("titel"), fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodyMedium)
        }
        FedGrau(t("wer"), Modifier.padding(top = 4.dp))
        for ((titel, punkte) in listOf(ft("stufen.transferred") to liste("uebertragen", k.uebertragen),
            ft("stufen.storedAtThePartner") to liste("gespeichert", k.gespeichert), ft("stufen.notIncluded") to liste("nicht", k.nicht),
            ft("stufen.rulesAndProcess") to liste("weiter", k.weiter))) {
            if (punkte.isEmpty()) continue
            Text(titel.uppercase(fedLocale()), style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 8.dp, bottom = 2.dp))
            for (p in punkte) Text("• $p", style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(vertical = 1.dp))
        }
    }
}

// ---------------------------------------------------------------- Netz (Mesh, schlicht)

private val RING = mapOf("ok" to Color(0xFF10B981), "fehler" to Color(0xFFEF4444), "aus" to Color(0xFF64748B), "fremd" to Color(0xFF94A3B8),
    "absage" to Color(0xFF8B5CF6), "gesperrt" to Color(0xFFB91C1C), "relay" to Color(0xFFCBD5E1))
private val CYAN = Color(0xFF22D3EE)

private fun landText(l: FedLand): String {
    val h = l.hostingLand ?: "?"
    val r = if (!l.rechtsraum.isNullOrBlank() && l.rechtsraum != h) ft("mesh.operatorUnderTheLawOf", "rechtsraum" to l.rechtsraum) else ""
    return if (l.eu) ft("mesh.serverInEuEea", "h" to h, "r" to r) else ft("mesh.serverInOutsideTheEu", "h" to h, "r" to r)
}

/**
 * Alle bekannten Knoten im Kreis, die eigene Instanz oben (web FedMesh schlicht: volle Adressen, ohne Legende und Durchsatz).
 * Statt Tooltips: Tippen auf einen Knoten hebt seine Verbindungen hervor und zeigt die Saetze darunter; hat er ein
 * Schaufenster, geht es als Popup auf.
 */
@Composable
private fun FedMeshSchlicht() {
    var d by remember { mutableStateOf<FedNetz?>(null) }
    var gewaehlt by remember { mutableStateOf<String?>(null) }
    var popup by remember { mutableStateOf<FedKnoten?>(null) }
    LaunchedEffect(Unit) {
        while (true) {
            runCatching { FedApi.netzAnsicht() }.getOrNull()?.let { d = it }
            delay(60_000)
        }
    }
    val netz = d ?: run { FedLaden(); return }
    val reihe = netz.knoten.sortedWith(compareBy<FedKnoten>({ !it.ich }, { it.instanz }))
    val mess = rememberTextMeasurer()
    val farben = MaterialTheme.colorScheme
    val dichte = LocalDensity.current
    FedKasten {
        BoxWithConstraints(Modifier.fillMaxWidth().aspectRatio(640f / 460f)) {
            val w = with(dichte) { maxWidth.toPx() }
            val h = with(dichte) { maxHeight.toPx() }
            val einheit = w / 640f
            val cx = w / 2; val cy = h / 2
            val r = min(w, h) / 2 - 64f * einheit
            val pos = reihe.mapIndexed { i, k ->
                val wi = -Math.PI / 2 + 2 * Math.PI * i / reihe.size
                k.instanz to Offset((cx + r * cos(wi)).toFloat(), (cy + r * sin(wi)).toFloat())
            }.toMap()
            val rIch = 26f * einheit; val rAnd = 20f * einheit
            Canvas(Modifier.fillMaxWidth().aspectRatio(640f / 460f).pointerInput(reihe, w) {
                detectTapGestures { p ->
                    val k = reihe.minByOrNull { (pos[it.instanz] ?: Offset.Zero).let { q -> hypot(q.x - p.x, q.y - p.y) } }
                    val q = k?.let { pos[it.instanz] }
                    if (k != null && q != null && hypot(q.x - p.x, q.y - p.y) < 40f * einheit + 24f) {
                        gewaehlt = if (gewaehlt == k.instanz) null else k.instanz
                        if (k.plattform != null) popup = k
                    } else gewaehlt = null
                }
            }) {
                val etikettStil = TextStyle(fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = farben.onSurface)
                fun etikett(m: Offset, t: String) {
                    val lay = mess.measure(t, etikettStil)
                    val tl = Offset(m.x - lay.size.width / 2f, m.y - lay.size.height / 2f)
                    drawRoundRect(farben.surface, topLeft = Offset(tl.x - 3f, tl.y - 1f),
                        size = Size(lay.size.width + 6f, lay.size.height + 2f), cornerRadius = androidx.compose.ui.geometry.CornerRadius(6f))
                    drawText(lay, topLeft = tl)
                }
                for (e in netz.kanten) {
                    val p = pos[e.a] ?: continue; val q = pos[e.b] ?: continue
                    val betrifft = gewaehlt == null || e.a == gewaehlt || e.b == gewaehlt
                    val a = if (betrifft) 1f else 0.15f
                    drawLine(if (e.eigen) CYAN.copy(alpha = a) else Color(0xFF94A3B8).copy(alpha = a), p, q,
                        strokeWidth = (if (e.eigen) 2.5f else 1.5f) * einheit * 1.5f,
                        pathEffect = if (e.aktiv) null else PathEffect.dashPathEffect(floatArrayOf(12f, 10f)))
                    if (!betrifft) continue
                    fun anteil(t: Float) = Offset(p.x + (q.x - p.x) * t, p.y + (q.y - p.y) * t)
                    val sa = e.stufe[e.a]; val sb = e.stufe[e.b]
                    when {
                        e.stufe5 -> etikett(anteil(0.5f), ft("mesh.s5HotSwap"))
                        sa != null && sa == sb -> etikett(anteil(0.5f), "S$sa")
                        else -> { sa?.let { etikett(anteil(0.27f), "S$it") }; sb?.let { etikett(anteil(0.73f), "S$it") } }
                    }
                }
                for (k in reihe) {
                    val p = pos[k.instanz] ?: continue
                    val rr = if (k.ich) rIch else rAnd
                    drawCircle(Color(0xFF0F172A), rr, p)
                    drawCircle(if (k.ich) CYAN else RING[k.status] ?: Color.Gray, rr, p, style = Stroke((if (k.ich) 4f else 3f) * einheit * 1.3f))
                    val name = k.instanz + if (k.land != null && !k.land.eu && !k.land.hostingLand.isNullOrBlank()) " (${k.land.hostingLand})" else ""
                    val lay = mess.measure(name, TextStyle(fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = farben.onSurface))
                    drawText(lay, topLeft = Offset(p.x - lay.size.width / 2f, p.y + rr + 4f))
                }
            }
            // Icons der Knoten (Plattform-Kennung) als Bilder ueber dem Kreis
            for (k in reihe) {
                val url = Api.mediaUrl(k.icon) ?: continue
                val p = pos[k.instanz] ?: continue
                val rr = (if (k.ich) rIch else rAnd) - 3f * einheit
                val groesse = with(dichte) { (2 * rr).toDp() }
                AsyncImage(model = url, contentDescription = k.instanz, contentScale = ContentScale.Crop,
                    modifier = Modifier.offset { IntOffset((p.x - rr).toInt(), (p.y - rr).toInt()) }.size(groesse).clip(CircleShape))
            }
        }
        // Statt Tooltip: Knoten und seine Verbindungen als Saetze
        gewaehlt?.let { g ->
            val k = reihe.firstOrNull { it.instanz == g }
            if (k != null) {
                Text(k.instanz + " — " + (if (k.ich) ft("mesh.thisInstance") else ft("mesh.status.${k.status}")) +
                    (k.land?.takeIf { !it.hostingLand.isNullOrBlank() }?.let { " · " + landText(it) } ?: ""),
                    fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 8.dp))
                for (e in netz.kanten.filter { it.a == g || it.b == g }) {
                    val sa = e.stufe[e.a]; val sb = e.stufe[e.b]
                    val satz = listOfNotNull(
                        if (e.stufe5) ft("mesh.satz.stufe5", "a" to e.a, "b" to e.b) else null,
                        if (sa != null) ft("mesh.satz.erlaubt", "a" to e.a, "b" to e.b, "n" to sa) else ft("mesh.satz.unbekannt", "a" to e.a),
                        if (sb != null) ft("mesh.satz.erlaubt", "a" to e.b, "b" to e.a, "n" to sb) else ft("mesh.satz.unbekannt", "a" to e.b),
                        if (e.aktiv) null else ft("mesh.satz.aus"),
                    ).joinToString(" ")
                    FedGrau("• $satz", Modifier.padding(top = 2.dp))
                }
            }
        }
        // Server ausserhalb von EU/EWR
        if (netz.drittland.isNotEmpty()) {
            Spacer(Modifier.height(8.dp))
            FedKasten(rand = Color(0xFFD97706).copy(alpha = 0.5f)) {
                for (x in netz.drittland) Text(androidx.compose.ui.text.buildAnnotatedString {
                    pushStyle(androidx.compose.ui.text.SpanStyle(fontWeight = FontWeight.Bold)); append(x.instanz ?: ""); pop()
                    append(": " + landText(x))
                }, style = MaterialTheme.typography.bodySmall, color = Color(0xFFD97706))
                FedGrau(ft("mesh.theseServersAreOutsideThe"), Modifier.padding(top = 4.dp))
            }
        }
    }
    popup?.plattform?.let { pf -> PlattformPopup(pf, popup?.instanz ?: "") { popup = null } }
}

/** Schaufenster eines Betreibers als Popup (web FedMesh: mittelgrauer Grund, X, unten die verlinkte Adresse). */
@Composable
private fun PlattformPopup(pf: FedFenster, instanz: String, onZu: () -> Unit) {
    val ctx = LocalContext.current
    Dialog(onDismissRequest = onZu, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Box(Modifier.padding(16.dp).widthIn(max = 720.dp).fillMaxWidth().clip(RoundedCornerShape(24.dp))
            .background(SCHAUFENSTER_GRUND).padding(12.dp)) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                val bild = pf.werbung ?: pf.werbungBreit
                if (bild != null) AsyncImage(model = Api.mediaUrl(bild), contentDescription = pf.werbungAlt ?: pf.bezeichnung ?: instanz,
                    contentScale = ContentScale.Fit, modifier = Modifier.fillMaxWidth().heightIn(max = 560.dp).clip(RoundedCornerShape(12.dp)))
                else Text(pf.bezeichnung ?: instanz, color = Color.White, fontWeight = FontWeight.Bold,
                    modifier = Modifier.padding(vertical = 24.dp, horizontal = 40.dp))
                pf.url?.let { u -> AdresseKnopf(u) { fedOeffnen(ctx, u) } }
            }
            Box(Modifier.align(Alignment.TopEnd).size(36.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.3f))
                .border(1.dp, Color.White.copy(alpha = 0.4f), CircleShape).clickable(onClick = onZu), contentAlignment = Alignment.Center) {
                Icon(Icons.Filled.Close, contentDescription = ft("mesh.close"), tint = Color.White, modifier = Modifier.size(20.dp))
            }
        }
    }
}

// Feste Farben (web #6b7280), damit der helle Modus nichts kippt
private val SCHAUFENSTER_GRUND = Color(0xFF6B7280)

@Composable
private fun AdresseKnopf(url: String, onClick: () -> Unit) {
    Text(ohneSchema(url), color = Color.White, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium,
        maxLines = 1, overflow = TextOverflow.Ellipsis,
        modifier = Modifier.padding(top = 12.dp).clip(RoundedCornerShape(12.dp)).background(Color.Black.copy(alpha = 0.2f))
            .border(1.dp, Color.White.copy(alpha = 0.4f), RoundedCornerShape(12.dp)).clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 8.dp))
}

// ---------------------------------------------------------------- Plattformen (Schaufenster-Karussell)

/**
 * Je Betreiber ein Eintrag, Reihenfolge bei jedem Laden zufaellig, weiter alle 8 s, solange niemand gewischt/getippt hat
 * (web FedSchaufenster). Am Handy das Hochkant-Bild.
 */
@Composable
private fun FedSchaufenster() {
    var knoten by remember { mutableStateOf<List<FedKnoten>?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { try { knoten = FedApi.netzAnsicht().knoten } catch (e: Exception) { fehler = fedFehlerRoh(e) } }
    fehler?.let { FedKasten { FedFehler(it) }; return }
    val kn = knoten ?: run { FedLaden(); return }
    val liste = remember(kn) {
        val gesehen = mutableSetOf<String>()
        kn.mapNotNull { k ->
            val p = k.plattform ?: return@mapNotNull null
            if (p.werbung == null && p.werbungBreit == null) return@mapNotNull null
            val sl = p.url ?: p.bezeichnung ?: p.werbung ?: p.werbungBreit ?: k.instanz
            if (!gesehen.add(sl)) null else k.instanz to p
        }.shuffled()
    }
    val n = liste.size
    if (n == 0) { FedKasten { FedGrau(ft("schaufenster.noConnectedOperatorPresentsItself")) }; return }
    var i by remember { mutableStateOf(0) }
    var pause by remember { mutableStateOf(false) }
    LaunchedEffect(n, pause) {
        if (n < 2 || pause) return@LaunchedEffect
        while (true) { delay(8000); i = (i + 1) % n }
    }
    fun gehe(d: Int) { pause = true; i = (i + d + n) % n }
    val ctx = LocalContext.current
    val (instanz, s) = liste[i % n]
    FedKasten {
        FedGrau(ft("schaufenster.theOperatorsAcrossTheNetwork"), Modifier.padding(bottom = 8.dp))
        Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(SCHAUFENSTER_GRUND).padding(12.dp)
            .pointerInput(n) {
                var dx = 0f
                detectHorizontalDragGestures(onDragStart = { dx = 0f },
                    onDragEnd = { if (kotlin.math.abs(dx) > 40f) gehe(if (dx < 0) 1 else -1); dx = 0f }) { _, x -> dx += x }
            }) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                AsyncImage(model = Api.mediaUrl(s.werbung ?: s.werbungBreit), contentDescription = s.werbungAlt ?: s.bezeichnung ?: instanz,
                    contentScale = ContentScale.Fit, modifier = Modifier.fillMaxWidth().heightIn(max = 520.dp).clip(RoundedCornerShape(12.dp)))
                s.url?.let { u -> AdresseKnopf(u) { fedOeffnen(ctx, u) } }
            }
            if (n > 1) for (d in listOf(-1, 1)) {
                Box(Modifier.align(if (d < 0) Alignment.CenterStart else Alignment.CenterEnd).size(40.dp).clip(CircleShape)
                    .background(Color.Black.copy(alpha = 0.4f)).border(1.dp, Color.White.copy(alpha = 0.4f), CircleShape)
                    .clickable { gehe(d) }, contentAlignment = Alignment.Center) {
                    Icon(if (d < 0) Icons.AutoMirrored.Filled.KeyboardArrowLeft else Icons.AutoMirrored.Filled.KeyboardArrowRight,
                        contentDescription = if (d < 0) ft("schaufenster.previous") else ft("schaufenster.next"), tint = Color.White)
                }
            }
        }
        if (n > 1) Row(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalArrangement = Arrangement.Center) {
            liste.forEachIndexed { j, _ ->
                Box(Modifier.padding(horizontal = 4.dp).size(10.dp).clip(CircleShape)
                    .background(if (j == i % n) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant)
                    .clickable { pause = true; i = j })
            }
        }
    }
}
