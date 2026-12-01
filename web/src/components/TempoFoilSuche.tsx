// Suche „Alle Fahrer auf …" fuer die Tempo-Verteilung (Jan 01.12.2026, Wunsch eines Nutzers: „all rider on XXXX where
// XXXX can be any foil with stats available" — Jan: „mit suchfunktion, kein 300 zeilen langes dropdown"). Zeigt nur
// Foils, fuer die es den Vergleich gibt (ab TEMPO_MIN_FAHRER Fahrern in der Sportart, /api/tempo/foils).
import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { api, type TempoFoilEintrag } from "../lib/api";
import { gearMatches } from "../lib/gearSearch";

const EIN = "w-full min-w-0 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

/** Immer sichtbares Suchfeld mit Trefferliste darunter (Jan 01.12.2026: „ich kann die suche nicht sehen" — vorher erst
 *  nach Auswahl im Vergleichs-Menue). Treffer erscheinen beim Tippen bzw. beim Fokus. */
export function TempoFoilSuche({ sport, ohne, onWahl }: {
  sport: string; ohne?: number | null; onWahl: (f: TempoFoilEintrag) => void;
}) {
  const t = useT();
  const [liste, setListe] = useState<TempoFoilEintrag[] | null>(null);
  const [q, setQ] = useState("");
  const [offen, setOffen] = useState(false);
  useEffect(() => { setListe(null); api.tempoFoils(sport).then(setListe).catch(() => setListe([])); }, [sport]);
  const passend = (liste ?? []).filter((f) => f.id !== ohne && (!q.trim() || gearMatches(f.label, q)));
  return (
    <div className="relative w-full max-w-xs">
      <input value={q} onChange={(e) => { setQ(e.target.value); setOffen(true); }} onFocus={() => setOffen(true)}
        onBlur={() => setTimeout(() => setOffen(false), 150)} placeholder={t("tempo.searchFoil")}
        aria-label={t("tempo.searchFoil")} className={EIN} />
      {offen && liste && (
        <div className="absolute left-0 right-0 z-20 mt-1 rounded-lg border border-slate-700 bg-slate-900 shadow-xl">
          {passend.length === 0 ? <p className="px-2 py-1.5 text-xs text-slate-400">{t("tempo.noFoilMatch")}</p> : (
            <ul className="max-h-60 overflow-y-auto">
              {passend.slice(0, 30).map((f) => (
                <li key={f.id}>
                  <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => { onWahl(f); setQ(""); setOffen(false); }}
                    className="flex w-full items-center justify-between gap-3 px-2 py-1.5 text-left text-sm text-slate-200 hover:bg-slate-800">
                    <span className="min-w-0 truncate">{f.label}</span>
                    <span className="shrink-0 text-xs text-slate-400">{t("tempo.riders", { n: String(f.fahrer) })}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
