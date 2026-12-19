package org.pumpfoil.app

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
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
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil.compose.AsyncImage
import kotlinx.coroutines.launch

// Federation — Einwilligung in der App (07.12.2026), Abbild von web/src/federation/NetzweitWahl.tsx, FedGlobalAbfrage.tsx,
// FedPerformanceTor.tsx und transparenz.tsx (FreigabeBilder, NetzweitText). Genau drei Wahlen: nicht teilnehmen / Stufe 1 /
// Stufe 2, dazu Ort, Startzeit, Puls und Bild der Fahrt (Memory federation-drei-wahlen). Texte aus dem Federation-
// Woerterbuch des Webs (I18nFed.kt, erzeugt von android/scripts/gen-i18n-fed.py), Zustimmungstexte massgeblich deutsch.

// ---------------------------------------------------------------- Texte

/** Federation-Text in der App-Sprache (wie web useFt): Platzhalter {name}; fehlt der Schluessel, der Schluessel selbst. */
fun ft(key: String, vararg vars: Pair<String, Any?>): String {
    var s = fedText(key, I18n.lang) ?: return key
    for ((k, v) in vars) s = s.replace("{" + k + "}", v?.toString() ?: "")
    return s
}

/** Text mit **fett** markierten Stellen (web FtFett). */
fun ftFett(text: String): AnnotatedString = buildAnnotatedString {
    text.split("**").forEachIndexed { i, t -> if (i % 2 == 1) withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(t) } else append(t) }
}

/** Sprache fuer Datums-/Zahlenformate (web fedLocale). */
fun fedLocale(): java.util.Locale {
    val l = I18n.lang
    return when {
        l.startsWith("de") || l == "gsw" -> java.util.Locale.GERMANY
        l == "en" -> java.util.Locale.UK
        else -> java.util.Locale.forLanguageTag(l)
    }
}

private fun fedInstant(iso: String): java.time.Instant? =
    runCatching { java.time.OffsetDateTime.parse(iso).toInstant() }.getOrNull()
        ?: runCatching { java.time.LocalDateTime.parse(iso).toInstant(java.time.ZoneOffset.UTC) }.getOrNull()

/** Datum + Uhrzeit wie web toLocaleString(locale, {dateStyle: "medium", timeStyle: "short"}). */
fun fedZeit(iso: String?): String {
    val t = iso?.let { fedInstant(it) } ?: return ""
    return java.time.format.DateTimeFormatter.ofLocalizedDateTime(java.time.format.FormatStyle.MEDIUM, java.time.format.FormatStyle.SHORT)
        .withLocale(fedLocale()).format(t.atZone(java.time.ZoneId.systemDefault()))
}

/** Fehlertext wie in NetzweitWahl: Sperre nach einem Widerruf („erneut_ab:<ISO>") als Uhrzeit. */
fun netzFehlerText(e: Throwable, speichern: Boolean = false): String {
    val m = fedFehlerRoh(e)
    if (m.startsWith("erneut_ab:")) {
        val z = fedInstant(m.removePrefix("erneut_ab:"))?.atZone(java.time.ZoneId.systemDefault())
            ?.let { java.time.format.DateTimeFormatter.ofPattern("HH:mm").format(it) } ?: ""
        return ft("netzweit.sperre", "z" to z) + if (speichern) " " + ft("netzweit.sperreSpeichern") else ""
    }
    return m
}

/** Weg zu Einstellungen › Federation › Zustimmung (MainActivity setzt ihn; web Link /einstellungen?tab=federation&ftab=zustimmung). */
val LocalOpenFedZustimmung = staticCompositionLocalOf<(() -> Unit)?> { null }

// ---------------------------------------------------------------- Bausteine

/** Gerahmter Kasten wie die Karten im Web (Rand, runde Ecken). */
@Composable
fun FedKasten(modifier: Modifier = Modifier, rand: Color = MaterialTheme.colorScheme.outlineVariant, grund: Color = Color.Transparent,
              inhalt: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(grund)
        .border(1.dp, rand, RoundedCornerShape(12.dp)).padding(12.dp), content = inhalt)
}

/** Gelber Hinweis (web border-amber/bg-amber). */
@Composable
fun FedHinweisGelb(text: String) {
    FedKasten(rand = Color(0xFFF59E0B).copy(alpha = 0.5f), grund = Color(0xFFF59E0B).copy(alpha = 0.10f)) {
        Text(text, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
fun FedLaden() {
    Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
}

@Composable
internal fun FedGrau(text: String, modifier: Modifier = Modifier) =
    Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = modifier)

@Composable
internal fun FedFehler(text: String?) {
    if (!text.isNullOrBlank()) Text(text, color = MaterialTheme.colorScheme.error, fontWeight = FontWeight.SemiBold,
        style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 8.dp))
}

/** Rueckfrage (web window.confirm) als Material-Dialog. */
data class FedFrage(val text: String, val ja: suspend () -> Unit)

@Composable
fun FedFrageDialog(frage: FedFrage?, onZu: () -> Unit) {
    val f = frage ?: return
    val scope = rememberCoroutineScope()
    AlertDialog(
        onDismissRequest = onZu,
        text = { Text(f.text, modifier = Modifier.verticalScroll(rememberScrollState())) },
        confirmButton = { TextButton(onClick = { onZu(); scope.launch { f.ja() } }) { Text(androidx.compose.ui.res.stringResource(android.R.string.ok), fontWeight = FontWeight.SemiBold) } },
        dismissButton = { TextButton(onClick = onZu) { Text(ft("einstellungen.abbrechen")) } },
    )
}

/** Hinweis unter Zustimmungen in Sprachen ohne eigene Textfassung (massgeblich ist Deutsch). Nichts fuer de/de-AT/gsw/en. */
@Composable
fun FedUebersetzungHinweis() {
    val l = I18n.lang
    if (l.startsWith("de") || l == "gsw" || l == "en") return
    FedGrau(ft("consent.uebersetzungHinweis"), Modifier.padding(top = 8.dp))
}

/** Hinweis „noch kein Server verbunden" — automatisch aus der Partnerliste, nie mit festem Namen. */
@Composable
fun FedOhnePartner(stand: NetzStand) {
    if (stand.verbunden.isNotEmpty()) return
    Box(Modifier.padding(bottom = 8.dp)) { FedHinweisGelb(ft("consent.netzweit.ohnePartner")) }
}

// ---------------------------------------------------------------- Bilder je Stufe (transparenz.tsx)

// Stand der Bilder wie web transparenz.BILD_STAND — beim Neuaufnehmen dort hochgesetzt, hier mitziehen.
private const val BILD_STAND = "2026-12-03a"
private fun freigabeBild(n: Int) = Api.mediaUrl("/federation/freigabe-stufe$n.webp?v=$BILD_STAND")
private fun nutzenBild(n: Int) = Api.mediaUrl("/federation/nutzen-s$n.webp?v=$BILD_STAND")

/** Vorschaubild, das gross in einem Vollbild-Dialog aufgeht (web GrossBild); lange Bilder dort scrollbar. */
@Composable
fun FedGrossBild(url: String?, alt: String) {
    var offen by remember { mutableStateOf(false) }
    AsyncImage(model = url, contentDescription = alt, contentScale = ContentScale.FillWidth,
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable { offen = true })
    if (offen) {
        Dialog(onDismissRequest = { offen = false }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
            Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.85f)).clickable { offen = false }) {
                Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    AsyncImage(model = url, contentDescription = alt, contentScale = ContentScale.FillWidth,
                        modifier = Modifier.widthIn(max = 560.dp).fillMaxWidth().clip(RoundedCornerShape(12.dp)))
                }
                Box(Modifier.align(Alignment.TopEnd).padding(12.dp).size(36.dp).clip(CircleShape)
                    .background(Color(0xFF0F172A).copy(alpha = 0.9f)).clickable { offen = false }, contentAlignment = Alignment.Center) {
                    Icon(Icons.Filled.Close, contentDescription = ft("transparenz.close"), tint = Color.White, modifier = Modifier.size(20.dp))
                }
            }
        }
    }
}

/** Auswahl Stufe 1 / Stufe 2 mit aufklappbaren Beispielen (web FreigabeBilder im Auswahl-Modus). */
@Composable
fun FedFreigabeBilder(wahl: Int, onWahl: (Int) -> Unit, gesperrt: Boolean, genau: Map<Int, @Composable () -> Unit>,
                      zwischen: (@Composable () -> Unit)?) {
    var offen by remember { mutableStateOf(false) }
    val farben = MaterialTheme.colorScheme
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        for (n in listOf(1, 2)) {
            val aktiv = !gesperrt && wahl == n
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                .border(BorderStroke(2.dp, if (aktiv) farben.primary else farben.outlineVariant), RoundedCornerShape(12.dp))
                .padding(8.dp)) {
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                    .background(if (aktiv) farben.primary.copy(alpha = 0.15f) else farben.surfaceVariant.copy(alpha = 0.6f))
                    .toggleable(value = aktiv, enabled = !gesperrt, role = Role.RadioButton) { onWahl(n) }
                    .alpha(if (gesperrt) 0.6f else 1f).padding(6.dp), verticalAlignment = Alignment.Top) {
                    RadioButton(selected = aktiv, onClick = null, enabled = !gesperrt)
                    Spacer(Modifier.size(8.dp))
                    Text(ft("consent.wahl$n"), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
                }
                if (offen) {
                    Spacer(Modifier.height(8.dp))
                    Text(ft("transparenz.bild$n.titel"), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(6.dp))
                    FedGrossBild(freigabeBild(n), ft("transparenz.bild$n.titel"))
                    FedGrau(ft("transparenz.bild$n.unter"), Modifier.padding(top = 6.dp))
                    Spacer(Modifier.height(10.dp))
                    Text(ft("transparenz.nutzen$n.titel"), fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(6.dp))
                    FedGrossBild(nutzenBild(n), ft("transparenz.nutzen$n.titel"))
                    FedGrau(ft("transparenz.nutzen$n.unter"), Modifier.padding(top = 6.dp))
                    genau[n]?.let { Spacer(Modifier.height(10.dp)); it() }
                }
            }
        }
        zwischen?.invoke()
        OutlinedButton(onClick = { offen = !offen }, modifier = Modifier.fillMaxWidth()) {
            Text(if (offen) ft("transparenz.showLess") else ft("transparenz.showExamplesAndDetails"))
        }
    }
}

/** Was „netzweit in den Bestenlisten stehen" bedeutet (= Stufe 1), web NetzweitText. */
@Composable
fun FedNetzweitText(e: FedEmpfaenger?) {
    val inst = e?.instanz?.takeIf { it.isNotBlank() }
    val v = arrayOf("instanz" to (inst ?: ft("transparenz.dieserServer")), "instanzDativ" to (inst ?: ft("transparenz.diesemServer")))
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        for (i in 1..5) Text(ftFett(ft("consent.netzweit.genau$i", *v)), style = MaterialTheme.typography.bodySmall)
    }
}

/** Ort/Spot, Startzeit, Puls, Bild der Fahrt — beim Zustimmen (web FelderWahl). Vom Knoten gesperrte Felder sichtbar, nicht waehlbar. */
@Composable
private fun FelderWahl(felder: NetzFelder, setFelder: (NetzFelder) -> Unit, gesperrt: Boolean) {
    val kn = rememberFedLaden { FedApi.knotenPrivat() } ?: NetzFelder.AN
    val fbVorgabe = rememberFedLaden { FedApi.fahrtbild().vorgabe } ?: true
    Column(Modifier.alpha(if (gesperrt) 0.5f else 1f)) {
        FedGrau(ft("consent.netz.titel"))
        for (feld in listOf("ort", "uhrzeit", "puls")) {
            val frei = kn[feld]
            FedHaken(text = ft("consent.netz.$feld.was") + if (!frei) " (" + ft("netzweit.knotenSperrtKurz") + ")" else "",
                an = frei && felder[feld], enabled = !gesperrt && frei) { setFelder(felder.mit(feld, it)) }
        }
        FedHaken(text = ft("netzweit.pictureOfTheRide"), an = felder.fahrtbild ?: fbVorgabe, enabled = !gesperrt) {
            setFelder(felder.copy(fahrtbild = it))
        }
        FedGrau(ft("netzweit.onlyTheShapeOfYour"), Modifier.padding(start = 48.dp))
    }
}

/** Zeile mit Haken, ganze Zeile antippbar. */
@Composable
fun FedHaken(text: String, an: Boolean, enabled: Boolean = true, fett: Boolean = false, onWechsel: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().toggleable(value = an, enabled = enabled, role = Role.Checkbox, onValueChange = onWechsel)
        .heightIn(min = 44.dp).alpha(if (enabled) 1f else 0.6f), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked = an, onCheckedChange = null, enabled = enabled)
        Spacer(Modifier.size(10.dp))
        Text(text, style = if (fett) MaterialTheme.typography.titleMedium else MaterialTheme.typography.bodyMedium,
            fontWeight = if (fett) FontWeight.SemiBold else FontWeight.Normal)
    }
}

// ---------------------------------------------------------------- Die Wahl (NetzweitWahl.tsx)

/** Entwurf (Login-/Bearbeiten-Dialog): Haken und Auswahl wirken erst beim Speichern. */
class NetzEntwurf(val ja: Boolean, val umfang: Int, val setJa: (Boolean) -> Unit, val setUmfang: (Int) -> Unit,
                  val felder: NetzFelder, val setFelder: (NetzFelder) -> Unit)

/**
 * Haken „Ja, ich nehme an den weltweiten Ranglisten teil", darunter Stufe 1/2 und die Felder. Ohne `entwurf` wirkt jede
 * Aenderung sofort — immer mit Rueckfrage (seit 07.12.2026 keine Stelle mehr, vor der ersten Entscheidung NetzweitErstwahl).
 * `frei`: Stufe 1/2 und die Felder auch ohne Haken waehlbar (NetzweitErstwahl).
 */
@Composable
fun NetzweitWahl(stand: NetzStand, onGeaendert: () -> Unit, entwurf: NetzEntwurf? = null, fehlerVonAussen: String? = null,
                 imKonto: Boolean = false, frei: Boolean = false) {
    val empf = rememberFedLaden { FedApi.empfaenger() }
    val scope = rememberCoroutineScope()
    val zuEinstellungen = LocalOpenFedZustimmung.current
    var fehler by remember { mutableStateOf<String?>(null) }
    var frage by remember { mutableStateOf<FedFrage?>(null) }
    var felderLokal by remember { mutableStateOf(NetzFelder.VORGABE) }
    val dabei = entwurf?.ja ?: (stand.fedGlobal == true)
    val felderZeigen = stand.fedGlobal != true
    val felder = entwurf?.felder ?: felderLokal
    val setFelder: (NetzFelder) -> Unit = entwurf?.setFelder ?: { felderLokal = it }
    // Vorgabe Stufe 2; Stufe 1 nur, wer schon Ja ohne Details hat
    val umfang = entwurf?.umfang ?: if (stand.fedGlobal == true && !stand.detailsNetzweit) 1 else 2

    fun jaSetzen(an: Boolean) {
        if (entwurf != null) { entwurf.setJa(an); return }
        frage = FedFrage(if (an) ft("netzweit.rein") + "\n\n" + ft("netzweit.reinDetails") else ft("netzweit.raus")) {
            fehler = null
            try {
                FedApi.globalSetzen(an)
                if (an && !stand.detailsNetzweit) FedApi.detailsSetzen(true)
                if (an) FedApi.felderSpeichern(felder)
            } catch (e: Exception) { fehler = netzFehlerText(e) }
            onGeaendert()
        }
    }
    fun umfangSetzen(n: Int) {
        if (entwurf != null) { entwurf.setUmfang(n); return }
        val an = n == 2
        if (an == stand.detailsNetzweit) return
        frage = FedFrage(if (an) ft("netzweit.detailsRein") else ft("netzweit.detailsRaus")) {
            fehler = null
            try { FedApi.detailsSetzen(an); onGeaendert() } catch (e: Exception) { fehler = netzFehlerText(e) }
        }
    }

    Column {
        // Zuruecknehmen nicht hier, sondern wie eine Loeschung unter Einstellungen › Federation › Zustimmung
        FedHaken(ft("consent.netzweit.haken"), an = dabei, enabled = entwurf != null || stand.fedGlobal != true, fett = true) { jaSetzen(it) }
        Text(buildAnnotatedString {
            append(if (dabei) ft("netzweit.sichtbar") else ft("consent.netzweit.ohne"))
            if (entwurf == null && !imKonto && stand.fedGlobal == true) {
                append(" " + ft("netzweit.toEndItSee"))
                withStyle(SpanStyle(color = MaterialTheme.colorScheme.primary)) { append(ft("netzweit.settingsFederationConsent")) }
                append(".")
            }
        }, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(top = 2.dp, bottom = 8.dp)
                .then(if (entwurf == null && !imKonto && stand.fedGlobal == true && zuEinstellungen != null) Modifier.clickable { zuEinstellungen() } else Modifier))
        FedOhnePartner(stand)
        FedFreigabeBilder(wahl = umfang, onWahl = ::umfangSetzen, gesperrt = !frei && !dabei,
            genau = mapOf(1 to { FedNetzweitText(empf) }, 2 to { FedGrau(ft("consent.detailsNetzweit")) }),
            zwischen = if (felderZeigen) ({ FelderWahl(felder, setFelder, gesperrt = !frei && !dabei) }) else null)
        FedUebersetzungHinweis()
        FedFehler(fehlerVonAussen ?: fehler)
    }
    FedFrageDialog(frage) { frage = null }
}

/**
 * Volle Wahl vor der ersten Entscheidung (Einstellungen › Federation › Zustimmung, Performance-Tor; web NetzweitErstwahl) —
 * Jan 07.12.2026: erst waehlen (Haken, Stufe 1/2, Felder), dann EINMAL „Zustimmen". Entwurf im selben Composable, gespeichert
 * wird erst mit dem Knopf (nur aktiv mit Haken): fed_global, Felder (beim_ja), Details gemaess Stufe.
 */
@Composable
fun NetzweitErstwahl(stand: NetzStand, onGeaendert: () -> Unit) {
    val scope = rememberCoroutineScope()
    var ja by remember { mutableStateOf(false) }
    var umfang by remember { mutableStateOf(2) }
    var felder by remember { mutableStateOf(NetzFelder.VORGABE) }
    var busy by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    Column {
        NetzweitWahl(stand, onGeaendert = onGeaendert, fehlerVonAussen = fehler, frei = true,
            entwurf = NetzEntwurf(ja, umfang, { ja = it }, { umfang = it }, felder, { felder = it }))
        Spacer(Modifier.height(16.dp))
        Button(enabled = ja && !busy, modifier = Modifier.fillMaxWidth(), onClick = {
            busy = true; fehler = null
            scope.launch {
                try {
                    FedApi.globalSetzen(true)
                    FedApi.felderSpeichern(felder)
                    if ((umfang == 2) != stand.detailsNetzweit) FedApi.detailsSetzen(umfang == 2)
                } catch (e: Exception) { fehler = netzFehlerText(e, speichern = true) }
                finally { busy = false; onGeaendert() }
            }
        }) { Text(ft("netzweit.zustimmen")) }
    }
}

/** Nach der ersten Entscheidung: nur der Stand und der Weg zu Einstellungen › Federation › Zustimmung (web NetzweitKurz). */
@Composable
fun NetzweitKurz(stand: NetzStand) {
    val zu = LocalOpenFedZustimmung.current
    val txt = if (stand.fedGlobal == true) (if (stand.detailsNetzweit) ft("netzweit.kurzStufe2") else ft("netzweit.kurzStufe1"))
              else ft("netzweit.youDontTakePartIn")
    Text(buildAnnotatedString {
        append(txt + " " + ft("netzweit.changeItUnder"))
        withStyle(SpanStyle(color = MaterialTheme.colorScheme.primary)) { append(ft("netzweit.settingsFederationConsent")) }
        append(".")
    }, style = MaterialTheme.typography.bodyMedium, modifier = if (zu != null) Modifier.clickable { zu() } else Modifier)
}

/**
 * Als Dialog (Login): Haken und Auswahl sind ein Entwurf, gespeichert wird erst mit dem Knopf. Ohne Haken heisst der Knopf
 * „Jetzt nicht, vielleicht spaeter", mit Haken „Zustimmen" (web NetzweitDialog).
 */
@Composable
fun NetzweitDialog(start: NetzStand, titel: String, text: String?, onFertig: (Boolean) -> Unit,
                   beimSchliessen: (suspend (NetzStand) -> Unit)? = null) {
    var s by remember { mutableStateOf(start) }
    val scope = rememberCoroutineScope()
    var ja by remember { mutableStateOf<Boolean?>(null) }
    var umfang by remember { mutableStateOf<Int?>(null) }
    var felder by remember { mutableStateOf(NetzFelder.VORGABE) }
    var busy by remember { mutableStateOf(false) }
    var fehler by remember { mutableStateOf<String?>(null) }
    val jaE = ja ?: (s.fedGlobal == true)
    val umfangE = umfang ?: if (s.fedGlobal == true && !s.detailsNetzweit) 1 else 2
    fun fertig() {
        busy = true; fehler = null
        scope.launch {
            try {
                val neuDabei = jaE && s.fedGlobal != true
                if (jaE != (s.fedGlobal == true)) FedApi.globalSetzen(jaE)
                if (neuDabei) FedApi.felderSpeichern(felder)
                if (jaE && (umfangE == 2) != s.detailsNetzweit) FedApi.detailsSetzen(umfangE == 2)
                val neu = s.copy(fedGlobal = if (jaE) true else if (s.fedGlobal == null) null else false)
                beimSchliessen?.invoke(neu)
                onFertig(jaE)
            } catch (e: Exception) {
                fehler = netzFehlerText(e, speichern = true)
                runCatching { FedApi.global() }.getOrNull()?.let { s = it }
            } finally { busy = false }
        }
    }
    // Wie im Web ohne Schliessen am Rand: die Entscheidung faellt ueber den Knopf (auch „Jetzt nicht").
    Dialog(onDismissRequest = {}, properties = DialogProperties(usePlatformDefaultWidth = false, dismissOnBackPress = false,
        dismissOnClickOutside = false)) {
        Surface(shape = RoundedCornerShape(24.dp), tonalElevation = 6.dp,
            modifier = Modifier.padding(16.dp).widthIn(max = 720.dp).fillMaxWidth()) {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(20.dp)) {
                Text(titel, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                if (!text.isNullOrBlank()) Text(text, style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.padding(top = 4.dp, bottom = 12.dp))
                NetzweitWahl(s, onGeaendert = {}, fehlerVonAussen = fehler,
                    entwurf = NetzEntwurf(jaE, umfangE, { ja = it }, { umfang = it }, felder, { felder = it }))
                FedGrau(ft("netzweit.jederzeit"), Modifier.padding(top = 12.dp))
                Spacer(Modifier.height(16.dp))
                if (jaE) Button(onClick = ::fertig, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text(ft("netzweit.zustimmen")) }
                else OutlinedButton(onClick = ::fertig, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text(ft("netzweit.spaeter")) }
            }
        }
    }
}

// ---------------------------------------------------------------- Login und Performance-Board

/**
 * Einwilligung beim Login (web FedGlobalAbfrage): einmal, solange der Server `fed_global: null` meldet — und NUR, wenn er
 * `abfrage: true` meldet (FED_ABFRAGE=1; auf pumpfoil.org derzeit aus). Nicht fuer Gaeste anderer Knoten. Wer ohne Haken
 * schliesst, hat entschieden (fed_global = false), der Dialog kommt nicht wieder.
 */
@Composable
fun FedGlobalAbfrage() {
    var stand by remember { mutableStateOf<NetzStand?>(null) }
    LaunchedEffect(Api.token) {
        if (Api.token == null || !FedApi.aktiv()) return@LaunchedEffect
        stand = runCatching { FedApi.global() }.getOrNull()
    }
    val s = stand ?: return
    if (s.istGast || s.fedGlobal != null || !s.abfrage) return
    NetzweitDialog(s, ft("consent.netzweit.titel"), ft("consent.netzweit.text"),
        beimSchliessen = { n -> if (n.fedGlobal == null) runCatching { FedApi.globalSetzen(false) } },
        onFertig = { ja -> stand = s.copy(fedGlobal = ja) })
}

/**
 * Performance-Board nur mit Ja (web FedPerformanceTor): sonst steht statt des Boards die Beitrittsanfrage. Haengt NICHT an
 * FED_ABFRAGE. Ohne Federation und fuer Gaeste anderer Knoten bleibt das Board, wie es ist.
 */
@Composable
fun FedPerformanceTor(inhalt: @Composable () -> Unit) {
    when (rememberFedAktiv()) {
        null -> FedLaden()
        false -> inhalt()
        true -> PerformanceTor(inhalt)
    }
}

@Composable
private fun PerformanceTor(inhalt: @Composable () -> Unit) {
    var s by remember { mutableStateOf<NetzStand?>(null) }
    var zaehler by remember { mutableStateOf(0) }
    LaunchedEffect(zaehler) { runCatching { FedApi.global() }.getOrNull()?.let { s = it } }
    val st = s ?: run { FedLaden(); return }
    if (st.istGast || st.fedGlobal == true || !st.performanceTor) { inhalt(); return }
    FedKasten(Modifier.padding(12.dp)) {
        Text(ft("perfTor.performanceAcrossTheNetwork"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        FedGrau(ft("perfTor.thePerformanceBoardComparesYour"), Modifier.padding(top = 4.dp, bottom = 8.dp))
        FedGrau(ft("perfTor.whyOnlyWithConsentDaily"), Modifier.padding(bottom = 12.dp))
        if (st.fedGlobal == null) NetzweitErstwahl(st, onGeaendert = { zaehler++ }) else NetzweitKurz(st)
    }
}
