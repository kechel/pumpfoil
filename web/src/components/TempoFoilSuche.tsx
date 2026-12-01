// Suche „Alle Fahrer auf …" fuer die Tempo-Verteilung (Jan 01.12.2026, Wunsch eines Nutzers: „all rider on XXXX where
// XXXX can be any foil with stats available" — Jan: „mit suchfunktion, kein 300 zeilen langes dropdown"). Zeigt nur
// Foils, fuer die es den Vergleich gibt (ab TEMPO_MIN_FAHRER Fahrern in der Sportart, /api/tempo/foils).
import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { api, type TempoFoilEintrag } from "../lib/api";
import { gearMatches } from "../lib/gearSearch";

const EIN = "w-full min-w-0 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

export function TempoFoilSuche({ sport, ohne, onWahl }: {
  sport: string; ohne?: number | null; onWahl: (f: TempoFoilEintrag) => void;
}) {
  const t = useT();
  const [liste, setListe] = useState<TempoFoilEintrag[] | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => { setListe(null); api.tempoFoils(sport).then(setListe).catch(() => setListe([])); }, [sport]);
  const passend = (liste ?? []).filter((f) => f.id !== ohne && (!q.trim() || gearMatches(f.label, q)));
  return (
    <div className="max-w-md space-y-1">
      <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("tempo.searchFoil")}
        aria-label={t("tempo.searchFoil")} className={EIN} />
      {liste && passend.length === 0 && <p className="text-xs text-slate-400">{t("tempo.noFoilMatch")}</p>}
      {passend.length > 0 && (
        <ul className="max-h-60 overflow-y-auto rounded-lg border border-slate-800">
          {passend.slice(0, 30).map((f) => (
            <li key={f.id}>
              <button type="button" onClick={() => onWahl(f)}
                className="flex w-full items-center justify-between gap-3 px-2 py-1.5 text-left text-sm text-slate-200 hover:bg-slate-800">
                <span className="min-w-0 truncate">{f.label}</span>
                <span className="shrink-0 text-xs text-slate-400">{t("tempo.riders", { n: String(f.fahrer) })}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
