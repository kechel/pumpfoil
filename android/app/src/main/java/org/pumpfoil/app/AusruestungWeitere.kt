package org.pumpfoil.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.InputChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.launch

/*
 * Wing, Kite & mehr (App-Port 01.12.2026; Web 28.11.2026: components/AusruestungListe.tsx + AusruestungWahl.tsx,
 * Server api/ausruestung.py): eigene Liste je Nutzer ohne Katalog (wie die Boards), feste kurze Typ-Liste, Groesse in m²
 * nur bei Typen mit Einheit. Gebraucht als Reiter unter Ausruestung, als Standard je Sportart (EquipmentJeSport.kt) und
 * im Setup-Popup der Session (SetupBearbeiten.kt).
 */

/** Anzeige-Reihenfolge der Typen (wie Server TYPEN und Web TYP_REIHE). */
internal val AUSR_TYP_REIHE = listOf("wing", "kite", "parawing", "segel", "paddel", "rumpf", "sonstiges")

/** Typen mit eigenem Reiter unter Ausruestung (Web EIGENER_REITER, 01.12.2026: Rumpf & Heck ist pumpfoil-spezifisch) —
 *  im Reiter „Wing, Kite & mehr" nicht waehlbar und nicht gelistet. */
internal val AUSR_EIGENER_REITER = listOf("rumpf")

/** Typen mit Groesse, falls der Server (noch) keine Typen-Liste geliefert hat. */
private val AUSR_TYPEN_START = AUSR_TYP_REIHE.map { AusruestungTyp(it, if (it in setOf("wing", "kite", "parawing", "segel")) "m2" else null) }

private fun typRang(typ: String): Int = AUSR_TYP_REIHE.indexOf(typ).let { if (it < 0) 99 else it }

/** „Duotone Unit · 5 m²" — Groesse nur bei Typen mit Einheit (Server liefert sonst null). Schreibweise wie im Web. */
internal fun ausruestungLabel(a: AusruestungEintrag): String {
    val g = a.groesse ?: return a.name
    val zahl = if (g == Math.rint(g)) g.toLong().toString() else g.toString()
    return "${a.name} · ${zahl.replace(".", ",")} m²"
}

private fun groesseText(g: Double?): String =
    if (g == null) "" else if (g == Math.rint(g)) g.toLong().toString() else g.toString().replace(".", ",")

private fun zahl(s: String): Double? = s.trim().replace(",", ".").takeIf { it.isNotEmpty() }?.toDoubleOrNull()

/** Typ waehlen (statt <select> im Web). */
@Composable
private fun TypWahl(typ: String, typen: List<AusruestungTyp>, onWahl: (String) -> Unit, modifier: Modifier = Modifier) {
    var offen by remember { mutableStateOf(false) }
    Box(modifier) {
        OutlinedButton(onClick = { offen = true }, modifier = Modifier.fillMaxWidth()) {
            Text(I18n.t("ausr.typ.$typ"), maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            Icon(Icons.Filled.ArrowDropDown, contentDescription = I18n.t("ausr.typ"))
        }
        DropdownMenu(expanded = offen, onDismissRequest = { offen = false }) {
            typen.forEach { x ->
                DropdownMenuItem(text = { Text(I18n.t("ausr.typ.${x.id}")) }, onClick = { offen = false; onWahl(x.id) })
            }
        }
    }
}

/** Typ (ausser im Reiter eines einzelnen Typs), Name und (nur bei Typen mit Einheit) Groesse — fuer „neu" und „bearbeiten". */
@Composable
private fun AusruestungFelder(typ: String, name: String, groesse: String, typen: List<AusruestungTyp>, mitTyp: Boolean,
                              onTyp: (String) -> Unit, onName: (String) -> Unit, onGroesse: (String) -> Unit) {
    val mitGroesse = typen.firstOrNull { it.id == typ }?.einheit != null
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (mitTyp) TypWahl(typ, typen, onTyp, Modifier.fillMaxWidth())
        OutlinedTextField(value = name, onValueChange = { onName(it.take(80)) }, singleLine = true,
            label = { Text(I18n.t("ausr.namePlaceholder")) }, modifier = Modifier.fillMaxWidth())
        if (mitGroesse) OutlinedTextField(value = groesse, onValueChange = onGroesse, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
            label = { Text(I18n.t("ausr.groessePlaceholder")) }, modifier = Modifier.fillMaxWidth())
    }
}

/**
 * Reiter „Wing, Kite & mehr": die eigene Liste pflegen (Web AusruestungListe). Zeilen mit Name (samt Groesse) und Typ,
 * Stift = Bearbeiten im Popup, Loeschen mit Rueckfrage; darunter das Formular fuer einen neuen Eintrag.
 * `nur`: Reiter eines einzelnen Typs (Rumpf & Heck), ohne Typ-Auswahl; sonst alle Typen ausser denen mit eigenem Reiter.
 * `onGeaendert`: neue (volle) Liste nach jeder Aenderung (fuer das Setup-Popup der Session).
 */
@Composable
fun AusruestungListeInhalt(modifier: Modifier = Modifier, nur: String? = null, onGeaendert: (List<AusruestungEintrag>) -> Unit = {}) {
    val scope = rememberCoroutineScope()
    var alleTypen by remember { mutableStateOf(AUSR_TYPEN_START) }
    var liste by remember { mutableStateOf<List<AusruestungEintrag>?>(null) }
    fun passt(typ: String) = if (nur != null) typ == nur else typ !in AUSR_EIGENER_REITER
    val typen = alleTypen.filter { passt(it.id) }
    var nTyp by remember { mutableStateOf(nur ?: "wing") }
    var nName by remember { mutableStateOf("") }
    var nGroesse by remember { mutableStateOf("") }
    var edit by remember { mutableStateOf<AusruestungEintrag?>(null) }
    var eTyp by remember { mutableStateOf("") }
    var eName by remember { mutableStateOf("") }
    var eGroesse by remember { mutableStateOf("") }
    var loeschId by remember { mutableStateOf<Int?>(null) }
    var fehler by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        try {
            val d = Api.ausruestung()
            if (d.typen.isNotEmpty()) alleTypen = d.typen
            liste = d.eintraege
        } catch (_: Exception) { liste = liste ?: emptyList() }
    }
    fun mitGroesse(typ: String) = alleTypen.firstOrNull { it.id == typ }?.einheit != null
    fun setzen(l: List<AusruestungEintrag>) { liste = l; onGeaendert(l) }
    val sortiert = liste.orEmpty().filter { passt(it.typ) }.sortedWith(compareBy<AusruestungEintrag>({ t -> typen.indexOfFirst { it.id == t.typ }.let { if (it < 0) 99 else it } },
        { it.name.lowercase() }))

    LazyColumn(modifier.padding(horizontal = 12.dp)) {
        item {
            Text(if (nur != null) I18n.t("ausr.typ.$nur") else I18n.t("ausr.titel"), style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 12.dp))
            Text(if (nur != null) I18n.t("ausr.desc.$nur") else I18n.t("ausr.desc"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
        }
        if (liste != null && sortiert.isEmpty()) item {
            Text(I18n.t("setup.emptyList"), style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 6.dp))
        }
        items(sortiert, key = { "a${it.id}" }) { a ->
            Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(ausruestungLabel(a), fontWeight = FontWeight.Medium)
                    if (nur == null) Text(I18n.t("ausr.typ.${a.typ}"), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                IconButton(onClick = {
                    eTyp = a.typ; eName = a.name; eGroesse = groesseText(a.groesse); edit = a
                }) { Icon(Icons.Filled.Edit, contentDescription = I18n.t("ausr.edit"), tint = MaterialTheme.colorScheme.onSurfaceVariant) }
                IconButton(onClick = { loeschId = a.id }) {
                    Icon(Icons.Filled.Delete, contentDescription = I18n.t("common.deleteLower"), tint = MaterialTheme.colorScheme.error)
                }
            }
            HorizontalDivider()
        }
        item {
            Column(Modifier.padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                AusruestungFelder(nTyp, nName, nGroesse, typen, nur == null, { nTyp = it }, { nName = it }, { nGroesse = it })
                fehler?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
                OutlinedButton(enabled = nName.isNotBlank(), onClick = {
                    val n = nName.trim()
                    scope.launch {
                        try {
                            val a = Api.ausruestungAnlegen(nTyp, n, if (mitGroesse(nTyp)) zahl(nGroesse) else null)
                            setzen(liste.orEmpty() + a)
                            nName = ""; nGroesse = ""; fehler = null
                        } catch (e: Exception) { fehler = e.message }
                    }
                }) { Text(I18n.t("setup.addValue")) }
            }
        }
    }

    edit?.let { a ->
        AlertDialog(
            onDismissRequest = { edit = null },
            title = { Text(I18n.t("ausr.edit")) },
            text = { AusruestungFelder(eTyp, eName, eGroesse, typen, nur == null, { eTyp = it }, { eName = it }, { eGroesse = it }) },
            confirmButton = {
                TextButton(enabled = eName.isNotBlank(), onClick = {
                    scope.launch {
                        try {
                            val neu = Api.ausruestungAendern(a.id, eTyp, eName.trim(), if (mitGroesse(eTyp)) zahl(eGroesse) else null)
                            setzen(liste.orEmpty().map { if (it.id == neu.id) neu else it })
                            edit = null
                        } catch (_: Exception) {}
                    }
                }) { Text(I18n.t("common.save")) }
            },
            dismissButton = { TextButton(onClick = { edit = null }) { Text(I18n.t("common.cancel")) } },
        )
    }
    loeschId?.let { id ->
        AlertDialog(
            onDismissRequest = { loeschId = null },
            text = { Text(I18n.t("ausr.delConfirm")) },
            confirmButton = {
                TextButton(onClick = {
                    loeschId = null
                    scope.launch {
                        try { Api.ausruestungLoeschen(id); setzen(liste.orEmpty().filter { it.id != id }) } catch (_: Exception) {}
                    }
                }) { Text(I18n.t("common.deleteLower")) }
            },
            dismissButton = { TextButton(onClick = { loeschId = null }) { Text(I18n.t("common.cancel")) } },
        )
    }
}

/**
 * „Liste bearbeiten …" aus dem Setup-Popup der Session: dieselbe Liste als Vollbild-Dialog ueber dem Popup. Im Web
 * fuehrt der Eintrag auf die Ausruestungsseite; in der App bliebe dabei die Session zurueck (anderer Reiter der
 * unteren Leiste) und das halb ausgefuellte Popup waere weg. `onZu` bekommt die aktuelle Liste (null = unveraendert).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun AusruestungListeDialog(onZu: (List<AusruestungEintrag>?) -> Unit) {
    var neu by remember { mutableStateOf<List<AusruestungEintrag>?>(null) }
    Dialog(onDismissRequest = { onZu(neu) }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Scaffold(topBar = {
            TopAppBar(
                title = { Text(I18n.t("ausr.titel")) },
                navigationIcon = {
                    IconButton(onClick = { onZu(neu) }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = I18n.t("a11y.back")) }
                },
            )
        }) { pad ->
            AusruestungListeInhalt(Modifier.padding(pad).fillMaxSize(), onGeaendert = { neu = it })
        }
    }
}

/**
 * Mehrfachauswahl als Chips (Standard je Sportart, Web AusruestungChips): nur Eintraege der angebotenen Typen, plus
 * bereits gewaehlte (nichts verschwindet still).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun AusruestungChipsWahl(eintraege: List<AusruestungEintrag>, typen: List<String>, gewaehlt: List<Int>,
                                  onChange: (List<Int>) -> Unit) {
    val zeigen = eintraege.filter { it.typ in typen || it.id in gewaehlt }
        .sortedWith(compareBy<AusruestungEintrag>({ typRang(it.typ) }, { it.name.lowercase() }))
    if (zeigen.isEmpty()) return
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        zeigen.forEach { a ->
            val an = a.id in gewaehlt
            FilterChip(selected = an, onClick = { onChange(if (an) gewaehlt - a.id else gewaehlt + a.id) },
                label = { Text(ausruestungLabel(a)) })
        }
    }
}

/**
 * An der Session (Besitzer, im Setup-Popup; Web AusruestungSession): gewaehlte Teile als Chips mit ×, darunter
 * „+ Ausruestung" — je Typ eine Gruppe, zur Sportart passende Typen zuerst — und „Liste bearbeiten …".
 * `bekannt`: alle bekannten Eintraege (eigene Liste + was die Session schon traegt, falls die Liste noch laedt).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun AusruestungSessionWahl(bekannt: List<AusruestungEintrag>, eigene: List<AusruestungEintrag>, typen: List<String>,
                                    gewaehlt: List<Int>, onChange: (List<Int>) -> Unit, onVerwalten: () -> Unit) {
    var offen by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth()) {
        Text(I18n.t("ausr.titel"), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        val sel = gewaehlt.mapNotNull { id -> bekannt.firstOrNull { it.id == id } }
            .sortedWith(compareBy<AusruestungEintrag>({ typRang(it.typ) }, { it.name.lowercase() }))
        if (sel.isNotEmpty()) FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            sel.forEach { a ->
                InputChip(selected = false, onClick = { onChange(gewaehlt - a.id) }, label = { Text(ausruestungLabel(a)) },
                    trailingIcon = { Icon(Icons.Filled.Close, contentDescription = I18n.t("common.deleteLower"), modifier = Modifier.size(16.dp)) })
            }
        }
        Box {
            OutlinedButton(onClick = { offen = true }) { Text("+ " + I18n.t("ausr.hinzu")) }
            DropdownMenu(expanded = offen, onDismissRequest = { offen = false }) {
                val frei = eigene.filter { it.id !in gewaehlt }
                frei.map { it.typ }.distinct()
                    .sortedWith(compareBy<String>({ if (it in typen) 0 else 1 }, { typRang(it) }))
                    .forEach { typ ->
                        // Gruppenueberschrift (wie <optgroup> im Web), nicht waehlbar
                        Text(I18n.t("ausr.typ.$typ"), style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp))
                        frei.filter { it.typ == typ }.sortedBy { it.name.lowercase() }.forEach { a ->
                            DropdownMenuItem(text = { Text(ausruestungLabel(a), Modifier.padding(start = 8.dp)) },
                                onClick = { offen = false; onChange(gewaehlt + a.id) })
                        }
                    }
                if (frei.isNotEmpty()) HorizontalDivider()
                DropdownMenuItem(text = { Text(I18n.t("ausr.verwalten")) }, onClick = { offen = false; onVerwalten() })
            }
        }
    }
}
