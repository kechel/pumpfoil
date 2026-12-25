package org.pumpfoil.app

import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/**
 * Starthilfe im Leerzustand (angemeldet, noch keine Session) auf Home und in der Sessions-Liste (Web StartHelp.tsx). Nur zeigen,
 * wenn der Abruf GEKLAPPT hat und kein Filter aktiv ist: eine leere Auswahl ist kein leeres Konto.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Starthilfe(onImportiert: (Int?) -> Unit, modifier: Modifier = Modifier) {
    val anleitung = LocalOpenAnleitung.current
    Card(modifier.fillMaxWidth()) {
        Column(Modifier.padding(18.dp)) {
            Text(I18n.t("phome.emptyTitle"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Text(I18n.t("phome.emptyBody"), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(top = 4.dp, bottom = 12.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (anleitung != null) Button(onClick = { anleitung() }) { Text(I18n.t("phome.emptyCtaWatch")) }
                ImportFileButton(onImportiert, knopf = { start, busy, fortschritt ->
                    androidx.compose.material3.OutlinedButton(onClick = start, enabled = !busy) {
                        Text(if (busy) fortschritt.ifBlank { I18n.t("common.loading") } else I18n.t("phome.emptyCtaImport"))
                    }
                })
            }
        }
    }
}

/** Standard-Ansicht der Ranglisten (Einstellung `rangliste_sport`, "" = Pumpfoil; Web lib/sportClass.ts): Vorgabe fuer die
 *  Community-Bestenlisten und die Vorauswahl in Events. */
object RanglistenSport {
    private const val SCHLUESSEL = "foil_rang_sport"
    private fun prefs(c: Context) = c.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
    fun aktuell(c: Context): String = prefs(c).getString(SCHLUESSEL, null)?.takeIf { it.isNotBlank() } ?: "pumpfoil"
    /** Geaendert (hier oder auf einem anderen Geraet): die zuletzt in der Community gewaehlte Sportart vergessen, sonst
     *  ueberdeckt sie die neue Vorgabe. */
    fun setze(c: Context, s: String) {
        val p = prefs(c)
        if (s == (p.getString(SCHLUESSEL, null) ?: "")) return
        p.edit().putString(SCHLUESSEL, s).remove("foil_komm_sport").apply()
    }
}
