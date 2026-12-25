package org.pumpfoil.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.input.pointer.pointerInput
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/*
 * LAGE DES BRETTS — Handy am Brett montiert, portiert aus der PWA am 25.09.2026
 * (SessionDetail.tsx, BoardAttitude.tsx). Bis dahin fehlte der App der ganze Bereich: keine
 * Frage, kein Schalter, keine Zahlen.
 *
 * Alles haengt an `placement == "board"`. Ohne feste Montage misst das Handy den FAHRER und
 * nicht das Brett (Kopf von server/app/analysis/lage.py) — Nick- und Rollwinkel aus einer
 * Hosentasche waeren keine Aussage ueber das Brett.
 */

/**
 * „Sass das Handy am Brett?" — nur, wenn die Erkennung anschlaegt, und dann stehen bleibend
 * (Jan, 24.09.2026: „der Hinweis soll nur kommen wenn die erkennung das sagt, dann erstmal
 * dauerhaft ist ok"). Ein Tipp setzt `placement`; danach liefert der Server `verdacht: false`,
 * und der Kasten verschwindet von selbst. Cyan statt Amber: ein Angebot, kein Problem.
 */
@Composable
fun BrettFrage(s: SessionDetail, onReload: () -> Unit) {
    var frage by remember(s.id, s.placement) { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    // Nur anfragen, wenn es Kreiseldaten gibt — ohne sie kann die Antwort nur „nein" lauten, und
    // der Aufruf kostet serverseitig einen Rechendurchgang je Lauf.
    LaunchedEffect(s.id, s.hasGyro, s.placement) {
        frage = false
        if (!s.owned || !s.hasGyro || s.placement == "board") return@LaunchedEffect
        frage = try { Api.boardHint(s.id).verdacht } catch (_: Exception) { false }
    }
    if (!frage) return
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
    ) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(I18n.t("sd.boardAsk"), Modifier.weight(1f), fontWeight = FontWeight.SemiBold,
                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onPrimaryContainer)
            Button(onClick = {
                scope.launch {
                    try { Api.setPlacement(s.id, "board"); frage = false; onReload() } catch (_: Exception) {}
                }
            }) { Text(I18n.t("sd.boardAskYes")) }
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * „Handy war am Brett" als Haken — nur bei Aufnahmen MIT Kreisel (die liefern allein die
 * Handy-Recorder); eine schon markierte behaelt ihn, sonst liesse sich nichts zuruecknehmen.
 *
 * ABHAKEN heisst NICHT „war am Koerper": bei einer Handy-Aufnahme wird "phone" gesetzt, bei allem
 * anderen das Feld geleert — sonst stuende eine Uhr als Handy-Recording in der DB (PWA, 25.09.).
 */
@Composable
fun BrettSchalter(s: SessionDetail, onReload: () -> Unit) {
    if (!s.owned || !(s.hasGyro || s.placement == "board")) return
    val scope = rememberCoroutineScope()
    var busy by remember(s.id) { mutableStateOf(false) }
    val an = s.placement == "board"
    Row(
        Modifier.fillMaxWidth().clickable(enabled = !busy) {
            busy = true
            val wert = if (!an) "board" else if (s.hasGyro) "phone" else ""
            scope.launch {
                try { Api.setPlacement(s.id, wert); onReload() } catch (_: Exception) {}
                busy = false
            }
        },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Checkbox(checked = an, onCheckedChange = null, enabled = !busy)
        Text(I18n.t("board.markBoard"), style = MaterialTheme.typography.bodyMedium)
    }
    // Von der Brett-Automatik gesetzt (15.10.2026, wie PWA): sagen, dass es geraten ist, und wie man
    // es zuruecknimmt. Ein Tipp macht daraus "nutzer" — danach setzt die Analyse es nie wieder.
    if (an && s.placementQuelle == "auto") {
        Text(I18n.t("board.autoErkannt"), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary)
    }
}

/**
 * LAGE JE LAUF als eigene kleine Tabelle unter der grossen (PWA, Jan 22.09.: „sollte eher als
 * zusaetzliche stats-zeile in der tabelle je lauf angezeigt & berechnet werden"). EIN Abruf fuer
 * alle Laeufe, mit `hz = 2` — die Kurven braucht die Tabelle nicht.
 *
 * Unsicherer Hub in Klammern, geerbte Montage grau — beides ohne Warnfarbe (Jan, 23.09.: eine
 * abweichende Gradzahl sagt schon, dass die Montage eine andere war; ein Alarm machte daraus
 * einen Fehler, wo keiner ist).
 */
@Composable
fun LageJeLaufTabelle(s: SessionDetail, selected: Int?, onSelect: (Int) -> Unit) {
    if (s.placement != "board") return
    var laeufe by remember(s.id) { mutableStateOf<List<LageLauf>>(emptyList()) }
    // Korrigiert (Standard) oder unkorrigiert — wie PWA (Jan, 08.10.2026).
    var korr by remember { mutableStateOf(true) }
    LaunchedEffect(s.id, s.placement) {
        laeufe = try {
            val d = Api.boardAttitude(s.id, nurLaeufe = true)
            if (d.ok) d.laeufe.filter { it.ok } else emptyList()
        } catch (_: Exception) { emptyList() }
    }
    if (laeufe.isEmpty()) return
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val segs = s.analysis?.segments.orEmpty()
    Spacer(Modifier.height(12.dp))
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(vertical = 10.dp)) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(I18n.t("sd.attitudePerRun").uppercase(), style = MaterialTheme.typography.labelMedium,
                    color = grau, modifier = Modifier.weight(1f))
                KorrekturUmschalter(korr) { korr = it }
            }
            Spacer(Modifier.height(4.dp))
            // Spalten wie in der PWA-Session: #, Dauer | Phase + Werte | Montage. Unsicherer Hub
            // steht in den Phasen schon nicht mehr (die Technik-Zahlen sind gesichert); die Montage
            // ist grau, wenn sie vom Lauf davor geerbt ist.
            LagePhasenTabelle(
                vorneSpalten = listOf(LageSpalte("#", 32), LageSpalte(I18n.t("sd.colDuration"), 56)),
                hintenSpalten = listOf(LageSpalte(I18n.t("board.mounting").trimEnd(':', ' ', '：'), 80)),
                korr = korr,
                zeilen = laeufe.map { k ->
                    LageTabZeile(
                        key = "${k.lauf}", k = k, geladen = true,
                        vorne = listOf(
                            { Text("${k.lauf + 1}", style = MaterialTheme.typography.bodySmall) },
                            { Text(segs.getOrNull(k.lauf)?.let { fmtLaufDauer(it.durationS) } ?: "–",
                                style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold) },
                        ),
                        hinten = listOf({
                            Text(k.rotDeg?.let { "${it.roundToInt()}°" } ?: "–", style = MaterialTheme.typography.bodySmall,
                                color = if (k.rotEigen) MaterialTheme.colorScheme.onSurface else grau)
                        }),
                        markiert = selected == k.lauf,
                        onClick = { onSelect(k.lauf) },
                    )
                },
            )
            LaufLegende()
        }
    }
}

private val GIER_FENSTER = listOf(0.1, 0.5, 1.0, 3.0, 5.0)   // Sekunden fuer die Gier-Aenderung

private class Reihe(val name: String, val werte: List<Double>, val farbe: androidx.compose.ui.graphics.Color,
                    val einheit: String) {
    val max: Double = maxOf(1.0, werte.maxOfOrNull { kotlin.math.abs(it) } ?: 1.0)
}

/**
 * Die LAGE-ANSICHT: drei Kacheln mit der massstaeblichen Zeichnung (Nicken, Rollen, Gieren), die
 * Kurven darunter mit Zeiger, und die Kennzahlen. Portiert aus BoardAttitude.tsx.
 *
 * WIE DIE ZEICHNUNG SICH BEWEGT: in der PWA folgt sie der Wiedergabe der Session-Karte — die gibt
 * es in der App nicht. Hier fuehren deshalb zwei Wege zur selben Stelle, wie im Web Maus und
 * Wiedergabe: der FINGER auf den Kurven, und ein eigener Abspielknopf, der in ECHTZEIT laeuft
 * (Changelog 24.09.: „Playing back a session starts at real speed instead of eight times
 * faster"). Beide speisen denselben Index, damit Zeiger und Zeichnung nie auseinanderlaufen.
 */
@Composable
fun LageAnsicht(s: SessionDetail, run: Int?, ausschnitt: Pair<Long, Long>? = null) {
    if (s.placement != "board") return
    var fenster by remember { mutableStateOf(1.0) }
    var d by remember(s.id) { mutableStateOf<BoardAttitude?>(null) }
    var laden by remember { mutableStateOf(true) }
    // Standard: alles in EINEM Bild (Jan, 21.09.) — der Vergleich der Kurven ist der Zweck.
    var zusammen by remember { mutableStateOf(true) }
    var pos by remember(s.id, run, ausschnitt) { mutableStateOf(1f) }          // 0..1 auf der Zeitachse
    var spielt by remember(s.id, run) { mutableStateOf(false) }
    var gezogen by remember { mutableStateOf(false) }
    LaunchedEffect(s.id, run, fenster, ausschnitt) {
        laden = true
        d = try { Api.boardAttitude(s.id, run = run, hz = 20, yawWindowS = fenster, vonMs = ausschnitt?.first, bisMs = ausschnitt?.second) }
            // Abgebrochen (anderer Lauf gewaehlt): nicht „keine Daten“ melden, der naechste Abruf laeuft schon
            catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { null }
        laden = false
    }
    val daten = d
    val tMs = daten?.tMs.orEmpty()
    // Abspielen in Echtzeit: die Position waechst um die vergangene Wanduhrzeit geteilt durch die
    // Spanne der Aufnahme. Vom Ende aus neu starten.
    LaunchedEffect(spielt, tMs) {
        if (!spielt || tMs.size < 2) return@LaunchedEffect
        val spanne = (tMs.last() - tMs.first()).coerceAtLeast(1L).toFloat()
        if (pos >= 1f) pos = 0f
        var vorher = androidx.compose.runtime.withFrameMillis { it }
        while (spielt && pos < 1f) {
            val jetzt = androidx.compose.runtime.withFrameMillis { it }
            if (!gezogen) pos = (pos + (jetzt - vorher) / spanne).coerceAtMost(1f)
            vorher = jetzt
        }
        spielt = false
    }

    Spacer(Modifier.height(12.dp))
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Text(I18n.t("board.title"), style = MaterialTheme.typography.titleSmall)
            Spacer(Modifier.height(6.dp))
            when {
                laden && daten == null -> Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
                daten == null || !daten.ok || tMs.isEmpty() -> Text(
                    daten?.grund?.let { "${I18n.t("board.noData")} ($it)" } ?: I18n.t("board.noData"),
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                else -> LageInhalt(s, daten, fenster, zusammen, pos, spielt,
                    onPos = { pos = it }, onZiehen = { gezogen = it; if (it) spielt = false },
                    onSpielen = { spielt = !spielt }, onZusammen = { zusammen = !zusammen },
                    onFenster = { fenster = it })
            }
        }
    }
}

@Composable
private fun LageInhalt(
    s: SessionDetail, d: BoardAttitude, fenster: Double, zusammen: Boolean, pos: Float, spielt: Boolean,
    onPos: (Float) -> Unit, onZiehen: (Boolean) -> Unit, onSpielen: () -> Unit, onZusammen: () -> Unit,
    onFenster: (Double) -> Unit,
) {
    val tMs = d.tMs
    val idx = ((tMs.size - 1) * pos).roundToInt().coerceIn(0, tMs.size - 1)
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    val reihen = remember(d) {
        buildList {
            add(Reihe(I18n.t("board.pitch"), d.pitchDeg, androidx.compose.ui.graphics.Color(0xFF38BDF8), "°"))
            add(Reihe(I18n.t("board.roll"), d.rollDeg, androidx.compose.ui.graphics.Color(0xFFF59E0B), "°"))
            add(Reihe(I18n.t("board.yaw"), d.gierDeltaDeg, androidx.compose.ui.graphics.Color(0xFFA78BFA), "°"))
            d.hubCm?.let { add(Reihe(I18n.t("board.height"), it, androidx.compose.ui.graphics.Color(0xFF34D399), " cm")) }
        }
    }
    // Bildausschnitt der Seitenansicht NUR aus dem ausgewaehlten Lauf, mit robustem Maximum
    // (95. Perzentil) — sonst bestimmt der Rand (Steg, Sturz, doppelt integrierter Hub bis 147 cm)
    // den Massstab, und das Rig wird winzig (Jan, 21.09.: „warum ist das board links so klein?").
    val hubBereich = remember(d) {
        val hub = d.hubCm.orEmpty()
        if (hub.isEmpty()) 0.0 else {
            val von = d.auswahlVonMs; val bis = d.auswahlBisMs
            val nur = if (von != null && bis != null) hub.filterIndexed { i, _ -> tMs[i] in von..bis } else hub
            val basis = if (nur.size >= 8) nur else hub
            val sortiert = basis.map { kotlin.math.abs(it) }.sorted()
            maxOf(2.0, sortiert[minOf(sortiert.size - 1, (sortiert.size * 0.95).toInt())])
        }
    }
    val hub = (d.hubCm?.getOrNull(idx) ?: 0.0).coerceIn(-hubBereich, hubBereich)
    val pitch = d.pitchDeg.getOrNull(idx) ?: 0.0
    val roll = d.rollDeg.getOrNull(idx) ?: 0.0
    val gier = d.gierDeltaDeg.getOrNull(idx) ?: 0.0
    val uhrzeit = { t: Long ->
        // „Uhrzeit verbergen" des Besitzers: Zeit ab Start statt Uhrzeit.
        if (s.zeitVerborgen) relZeit(Clockmap.wanduhrMs(s.pauseWindows, t))
        else hhmmssOffset(s.startedAt, s.tz, Clockmap.wanduhrMs(s.pauseWindows, t) / 1000) ?: ""
    }

    // Vorn/hinten nicht aus den Daten bestimmbar (keine eindeutige Anfahrt): dann ist das
    // Vorzeichen von Nicken und Rollen NICHT bekannt — sagen statt still ein Bild zeigen, das
    // genauso gut spiegelverkehrt sein kann (Jan, 27.09.2026: „keinerlei annahmen"; PWA a7e6cdb6).
    // Bernstein wie die uebrigen Hinweis-Kaesten (tertiaryContainer, s. Theme.kt), normale Schrift.
    if (d.richtungBestimmt == false) {
        Surface(
            color = MaterialTheme.colorScheme.tertiaryContainer,
            shape = androidx.compose.foundation.shape.RoundedCornerShape(8.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(I18n.t("board.directionUnknown"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onTertiaryContainer,
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp))
        }
        Spacer(Modifier.height(10.dp))
    }

    d.rig?.let { rig ->
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            LageKachel(I18n.t("board.pitch"), I18n.t("board.pitchHint"), pitch) {
                SeitenAnsicht(rig, pitch, hub, hubBereich, grau)
            }
            LageKachel(I18n.t("board.roll"), I18n.t("board.rollHint"), roll) {
                FrontAnsicht(rig, roll, pitch, grau)
            }
            LageKachel(I18n.t("board.yaw"),
                I18n.t("board.yawHint").replace("{s}", fensterText(fenster)), gier) {
                DraufAnsicht(rig, gier, grau)
            }
        }
        Spacer(Modifier.height(10.dp))
    }

    // Ausschnitt der Kurven vergroessern (Web: Bereich aufziehen). `pos` bleibt ein Bruchteil der GANZEN Reihe.
    var bereich by remember(d) { mutableStateOf(0f..1f) }
    val gezoomt = bereich.start > 0f || bereich.endInclusive < 1f
    val v0 = ((tMs.size - 1) * bereich.start).roundToInt().coerceIn(0, tMs.size - 1)
    val v1 = ((tMs.size - 1) * bereich.endInclusive).roundToInt().coerceIn(v0, tMs.size - 1)
    if (gezoomt && v1 - v0 >= 2) {
        val teil = remember(reihen, v0, v1) { reihen.map { r -> Reihe(r.name, r.werte.subList(v0, minOf(v1 + 1, r.werte.size)), r.farbe, r.einheit) } }
        val n = v1 - v0
        val p = (idx - v0) / n.toFloat()
        LageKurven(teil, tMs.subList(v0, v1 + 1), p.coerceIn(0f, 1f), (idx - v0).coerceIn(0, n), zusammen, d.auswahlVonMs, d.auswahlBisMs,
            { x -> onPos((v0 + x * n) / (tMs.size - 1)) }, onZiehen)
    } else LageKurven(reihen, tMs, pos, idx, zusammen, d.auswahlVonMs, d.auswahlBisMs, onPos, onZiehen)
    if (tMs.size > 40) {
        androidx.compose.material3.RangeSlider(value = bereich, modifier = Modifier.fillMaxWidth(),
            onValueChange = { if (it.endInclusive - it.start >= 0.02f) bereich = it })
        if (gezoomt) androidx.compose.material3.TextButton(onClick = { bereich = 0f..1f }) { Text(I18n.t("board.zoomReset")) }
    }
    Row(Modifier.fillMaxWidth().padding(top = 2.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        listOf(0f, 0.5f, 1f).forEach { f ->
            val i = (v0 + (v1 - v0) * f).roundToInt().coerceIn(0, tMs.size - 1)
            Text(uhrzeit(tMs[i]), style = MaterialTheme.typography.labelSmall, color = grau)
        }
    }

    // Bedienelemente UNTER den Kurven (Jan, 20.09.), damit Zeichnung und Kurve zusammenstehen.
    Spacer(Modifier.height(8.dp))
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        FilledTonalButton(onClick = onSpielen) {
            Icon(if (spielt) Icons.Filled.Pause else Icons.Filled.PlayArrow, contentDescription = null)
        }
        OutlinedButton(onClick = onZusammen) {
            Text(I18n.t(if (zusammen) "board.separate" else "board.combined"))
        }
        Spacer(Modifier.weight(1f))
        val sek = (tMs[idx] - tMs.first()) / 1000.0
        Text("${uhrzeit(tMs[idx])} · ${String.format("%.1f", sek)} s",
            style = MaterialTheme.typography.labelMedium, color = grau)
    }
    Row(Modifier.horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(I18n.t("board.window"), style = MaterialTheme.typography.labelMedium, color = grau)
        GIER_FENSTER.forEach { f ->
            FilterChip(selected = f == fenster, onClick = { onFenster(f) },
                label = { Text("${fensterText(f)} s") })
        }
    }

    d.kennzahlen?.let { k ->
        val teile = buildList {
            add(I18n.t("board.stats")
                .replace("{pitch}", k.pitchAmplitudeDeg.roundToInt().toString())
                .replace("{roll}", k.rollAmplitudeDeg.roundToInt().toString())
                .replace("{yaw}", k.gierRmsDegS.roundToInt().toString()))
            k.pitchHz?.let { add(I18n.t("board.cadence").replace("{hz}", String.format("%.2f", it))) }
            k.hubPpCm?.let {
                add(I18n.t("board.heaveStat").replace("{cm}", it.roundToInt().toString())
                    .replace("{s}", fensterText(d.hubFensterS ?: 3.0)))
            }
            d.rotDeg?.let { add("${I18n.t("board.mounting")} ${it.roundToInt()}° (${I18n.t("board.mountAuto")})") }
        }
        Text(teile.joinToString(" · "), style = MaterialTheme.typography.bodyMedium, color = grau,
            modifier = Modifier.padding(top = 6.dp))
        // Unsicherer Hub: sagen, WORAUF sich das bezieht — die ganze Aufnahme oder der Lauf
        // (Jan, 23.09.2026: „hier" war je nach Auswahl etwas anderes).
        if (k.hubPpCm != null && !k.hubSicher) {
            val schluessel = if (d.auswahlVonMs == null) "board.heaveShakyAll" else "board.heaveShaky"
            Text(I18n.t(schluessel).replace("{s}", fensterText(d.hubFensterS ?: 3.0)),
                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.tertiary,
                modifier = Modifier.padding(top = 4.dp))
        }
    }
}

/** Eine Stelle nach dem Komma, ohne „.0" — das Fenster kommt aus 2/Takt und ist krumm. */
private fun fensterText(f: Double): String = String.format(java.util.Locale.US, "%.1f", f).removeSuffix(".0")

@Composable
private fun LageKachel(label: String, hinweis: String, wert: Double, zeichnung: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f),
            androidx.compose.foundation.shape.RoundedCornerShape(12.dp)).padding(8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(label.uppercase(), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
        zeichnung()
        Text((if (wert > 0) "+" else "") + String.format("%.1f°", wert),
            style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Text(hinweis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center)
    }
}

/**
 * Die Kurven mit Zeiger. Im gemeinsamen Bild ist jede Reihe auf IHR EIGENES Maximum normiert —
 * Grad und Zentimeter haben keinen gemeinsamen Massstab; die Legende nennt je Farbe ihren Bereich.
 * Finger auflegen und ziehen setzt den Zeiger (wie die Maus im Web).
 */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun LageKurven(
    reihen: List<Reihe>, tMs: List<Long>, pos: Float, idx: Int, zusammen: Boolean,
    von: Long?, bis: Long?, onPos: (Float) -> Unit, onZiehen: (Boolean) -> Unit,
) {
    val linie = MaterialTheme.colorScheme.outline
    val zeiger = MaterialTheme.colorScheme.onSurface
    val t0 = tMs.first(); val spanne = (tMs.last() - t0).coerceAtLeast(1L).toFloat()
    val gruppen = if (zusammen) listOf(reihen) else reihen.map { listOf(it) }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        gruppen.forEach { gruppe ->
            if (!zusammen) {
                val r = gruppe.first()
                Row(Modifier.fillMaxWidth()) {
                    Text(r.name, color = r.farbe, style = MaterialTheme.typography.labelMedium, modifier = Modifier.weight(1f))
                    Text(wertText(r, idx) + "  ±${r.max.roundToInt()}${r.einheit}",
                        style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            androidx.compose.foundation.Canvas(
                Modifier.fillMaxWidth().height(if (zusammen) 150.dp else 72.dp)
                    .pointerInput(tMs) {
                        detectDragGestures(
                            onDragStart = { o -> onZiehen(true); onPos((o.x / size.width).coerceIn(0f, 1f)) },
                            onDragEnd = { onZiehen(false) },
                            onDragCancel = { onZiehen(false) },
                        ) { change, _ -> onPos((change.position.x / size.width).coerceIn(0f, 1f)) }
                    }
                    .pointerInput(tMs) {
                        detectTapGestures { o -> onPos((o.x / size.width).coerceIn(0f, 1f)) }
                    },
            ) {
                val w = size.width; val h = size.height
                fun x(t: Long) = (t - t0) / spanne * w
                // Grauer Rand vor und nach dem Lauf — dort liegt der Anlauf, der Grund fuer den Rand.
                if (von != null && bis != null) {
                    val a = x(von).coerceIn(0f, w); val b = x(bis).coerceIn(0f, w)
                    if (a > 0) drawRect(linie.copy(alpha = 0.14f), size = androidx.compose.ui.geometry.Size(a, h))
                    if (b < w) drawRect(linie.copy(alpha = 0.14f), topLeft = androidx.compose.ui.geometry.Offset(b, 0f),
                        size = androidx.compose.ui.geometry.Size(w - b, h))
                }
                drawLine(linie, androidx.compose.ui.geometry.Offset(0f, h / 2), androidx.compose.ui.geometry.Offset(w, h / 2), 1f)
                gruppe.forEach { r ->
                    val pfad = androidx.compose.ui.graphics.Path()
                    r.werte.forEachIndexed { i, v ->
                        val px = x(tMs[i]); val py = h / 2 - (v / r.max).toFloat() * (h / 2 - 6f)
                        if (i == 0) pfad.moveTo(px, py) else pfad.lineTo(px, py)
                    }
                    drawPath(pfad, r.farbe, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                }
                val zx = (pos * w).coerceIn(1f, w - 1f)
                drawLine(zeiger, androidx.compose.ui.geometry.Offset(zx, 0f), androidx.compose.ui.geometry.Offset(zx, h), 1.5.dp.toPx())
                gruppe.forEach { r ->
                    r.werte.getOrNull(idx)?.let { v ->
                        drawCircle(r.farbe, 4.dp.toPx(), androidx.compose.ui.geometry.Offset(zx, h / 2 - (v / r.max).toFloat() * (h / 2 - 6f)))
                    }
                }
            }
        }
        if (zusammen) {
            androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                reihen.forEach { r ->
                    Text("${r.name} ${wertText(r, idx)} (±${r.max.roundToInt()}${r.einheit})",
                        color = r.farbe, style = MaterialTheme.typography.labelMedium)
                }
            }
        }
    }
}

private fun wertText(r: Reihe, idx: Int): String =
    r.werte.getOrNull(idx)?.let { (if (it > 0) "+" else "") + String.format("%.1f", it) + r.einheit } ?: ""


/**
 * Home › Stats › Lage des Bretts wie im Web (PersonalHome `BoardAttitudeSection` + TechnikTabelle `TechnikUebersicht`,
 * Jan 08.10.2026: „noch die alte unuebersichtliche Darstellung"): ZWEI Tabellen, Laeufe ab 30 s (Mittelteil, Kurve,
 * gerade, ganzer Lauf) und Laeufe unter 30 s (nur ganzer Lauf), nie vermischt. Zeilen = alle Laeufe und je Foil (nur
 * bei mehr als einem), Umschalter korrigiert | unkorrigiert, Legende darunter. Nur aus Aufnahmen mit dem Handy am Brett.
 */
@Composable
fun BrettLageStartseite(ohneDaten: (@Composable () -> Unit)? = null) {
    var daten by remember { mutableStateOf<BoardAttitudeStats?>(null) }
    var geladen by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { daten = try { Api.boardAttitudeStats() } catch (_: Exception) { null }; geladen = true }
    fun hat(p: TechnikPaar?) = p?.mit != null || p?.ohne != null
    // Ohne Brett-Aufnahmen (oder Fehler): `ohneDaten` (Home › Stats › Lage des Bretts zeigt dann die Erklaerung).
    val d = daten
    if (d == null || (!hat(d.technik) && !hat(d.technikKurz))) { if (geladen) ohneDaten?.invoke(); return }
    if (ohneDaten == null) Spacer(Modifier.height(16.dp))
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(I18n.t("home.boardAttitude"), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        Spacer(Modifier.width(8.dp))
        // Abzeichen statt Erklaertext (Jan, 24.09.: „ganz raus") — es sagt, woher die Zahlen kommen.
        Text("Phone · ${I18n.t("session.onBoard")}", style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.primary,
            modifier = Modifier.background(MaterialTheme.colorScheme.primary.copy(alpha = 0.15f),
                androidx.compose.foundation.shape.RoundedCornerShape(4.dp)).padding(horizontal = 6.dp, vertical = 2.dp))
    }
    val mehrFoils = d.jeFoil.size > 1
    BrettTechnikUebersicht(I18n.t("tech.hLong"),
        listOf(BrettTechnikZeile(I18n.t("tech.allRuns"), d.technik, d.kurveGerade, d.kurveGeradeOhne, d.technikGanz)) +
            (if (mehrFoils) d.jeFoil.map { BrettTechnikZeile(it.foil, it.technik, it.kurveGerade, it.kurveGeradeOhne, it.technikGanz) } else emptyList()))
    BrettTechnikUebersicht(I18n.t("tech.hShort"),
        listOf(BrettTechnikZeile(I18n.t("tech.allRuns"), d.technikKurz, nurGanz = true)) +
            (if (mehrFoils) d.jeFoil.map { BrettTechnikZeile(it.foil, it.technikKurz, nurGanz = true) } else emptyList()),
        mitteText = I18n.t("tech.lShort"))
}

/** Eine Zeile der Uebersicht: alle Laeufe oder ein Foil. */
private class BrettTechnikZeile(val label: String, val technik: TechnikPaar?, val kg: KurveGerade? = null,
                                val kgOhne: KurveGerade? = null, val ganz: TechnikPaar? = null, val nurGanz: Boolean = false)

/** Web TechnikUebersicht: dieselbe Phasen-Tabelle wie „Lage je Lauf", Zeilen = alle Laeufe / je Foil. */
@Composable
private fun BrettTechnikUebersicht(titel: String, zeilen: List<BrettTechnikZeile>, mitteText: String? = null) {
    var korr by remember { mutableStateOf(true) }
    val mitDaten = zeilen.filter { it.technik?.mit != null || it.technik?.ohne != null }
    if (mitDaten.isEmpty()) return
    fun f(p: TechnikPaar?) = if (korr) p?.mit else p?.ohne
    fun phasen(z: BrettTechnikZeile): List<PhaseZeile> {
        if (z.nurGanz) return listOf(PhaseZeile(I18n.t("tech.sWhole"), f(z.technik), true))
        val kg = if (korr) z.kg else z.kgOhne
        return buildList {
            add(PhaseZeile(I18n.t("tech.sStable"), f(z.technik), true))
            if (kg != null) {
                add(PhaseZeile(I18n.t("tech.sTurn"), kg.kurve?.alsTechnik(), false))
                add(PhaseZeile(I18n.t("tech.sStraight"), kg.gerade?.alsTechnik(), false))
            }
            z.ganz?.takeIf { it.mit != null || it.ohne != null }?.let { add(PhaseZeile(I18n.t("tech.sWhole"), f(it), false)) }
        }
    }
    val grau = MaterialTheme.colorScheme.onSurfaceVariant
    Spacer(Modifier.height(12.dp))
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(titel, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        KorrekturUmschalter(korr) { korr = it }
    }
    Spacer(Modifier.height(4.dp))
    Card(Modifier.fillMaxWidth()) {
        LagePhasenTabelle(
            vorneSpalten = listOf(LageSpalte("", 120)),
            zeilen = mitDaten.map { z ->
                val n = z.technik?.mit?.laeufe ?: z.technik?.ohne?.laeufe ?: 0
                LageTabZeile(key = z.label, k = null, geladen = true, vorne = listOf({
                    Column {
                        Text(z.label, style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, maxLines = 2)
                        Text(I18n.t("home.baRuns").replace("{n}", n.toString()), style = MaterialTheme.typography.labelSmall, color = grau)
                    }
                }), phasen = phasen(z))
            },
            korr = korr,
            taktFormat = { PumpUnit.fmt(it) },
        )
        LaufLegende()
        if (mitteText != null) Text(mitteText, style = MaterialTheme.typography.bodySmall, color = grau,
            modifier = Modifier.padding(start = 12.dp, end = 12.dp, bottom = 8.dp))
    }
}

/** Was die Lage des Bretts ist, wie man sie bekommt und was sie zeigt — fuer alle ohne Brett-Aufnahme
 *  (Web PersonalHome `BrettErklaerung`, Home › Stats › Lage des Bretts). */
@Composable
fun BrettErklaerung(onNerd: () -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
            Text(I18n.t("brett.erkl.titel"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            listOf("brett.erkl.was", "brett.erkl.wie", "brett.erkl.bringt", "brett.erkl.daten").forEach {
                Text(I18n.t(it), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(I18n.t("brett.erkl.mehr") + " →", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.clickable { onNerd() })
        }
    }
}
