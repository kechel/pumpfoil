// Suche „Alle Fahrer auf …" fuer die Tempo-Verteilung (Jan 01.12.2026, Wunsch eines Nutzers: „all rider on XXXX where
// XXXX can be any foil with stats available" — Jan: „mit suchfunktion, kein 300 zeilen langes dropdown"). Zeigt nur
// Foils, fuer die es den Vergleich gibt (ab TEMPO_MIN_FAHRER Fahrern in der Sportart, /api/tempo/foils).
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useT } from "../i18n";
import { api, type TempoFoilEintrag } from "../lib/api";
import { gearMatches } from "../lib/gearSearch";

const EIN = "w-full min-w-0 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

/** Knopf „Anderes Foil suchen" neben dem Vergleichs-Menue, Suche im Fenster (Jan 01.12.2026: „die auswahl verschwindet
 *  wieder, ich finde das auch unintuitiv so, lieber ein button 'search other foil' oder so neben das dropdown"). Das
 *  Fenster schliesst erst mit der Wahl oder mit Abbrechen. */
export function TempoFoilSuche({ sport, ohne, onWahl }: {
  sport: string; ohne?: number | null; onWahl: (f: TempoFoilEintrag) => void;
}) {
  const t = useT();
  const [offen, setOffen] = useState(false);
  const [liste, setListe] = useState<TempoFoilEintrag[] | null>(null);
  const [q, setQ] = useState("");
  useEffect(() => { if (offen) { setListe(null); api.tempoFoils(sport).then(setListe).catch(() => setListe([])); } }, [sport, offen]);
  const passend = (liste ?? []).filter((f) => f.id !== ohne && (!q.trim() || gearMatches(f.label, q)));
  return (
    <>
      <button type="button" onClick={() => { setQ(""); setOffen(true); }}
        className="rounded-lg border border-slate-700 px-2 py-1 text-sm text-slate-200 hover:bg-slate-800">{t("tempo.searchOther")}</button>
      {offen && createPortal(
        <div className="fixed inset-0 z-[1500] flex items-start justify-center bg-black/60 p-4 pt-[10vh]" role="dialog" aria-modal="true"
          onClick={() => setOffen(false)}>
          <div className="w-full max-w-md space-y-2 rounded-2xl border border-slate-700 bg-white p-4 shadow-xl dark:bg-slate-900"
            onClick={(e) => e.stopPropagation()}>
            <h3 className="font-semibold text-slate-100">{t("tempo.searchOther")}</h3>
            <input autoFocus type="search" name="tempo-foil-q" autoComplete="off" autoCorrect="off" spellCheck={false}
              data-1p-ignore data-lpignore="true" data-form-type="other"
              value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("tempo.searchFoil")}
              aria-label={t("tempo.searchFoil")} className={EIN} />
            {!liste ? <p className="text-xs text-slate-400">…</p> : passend.length === 0
              ? <p className="text-xs text-slate-400">{t("tempo.noFoilMatch")}</p>
              : (
                <ul className="max-h-[50vh] overflow-y-auto rounded-lg border border-slate-800">
                  {passend.slice(0, 50).map((f) => (
                    <li key={f.id}>
                      <button type="button" onClick={() => { onWahl(f); setOffen(false); }}
                        className="flex w-full items-center justify-between gap-3 px-2 py-1.5 text-left text-sm text-slate-200 hover:bg-slate-800">
                        <span className="min-w-0 truncate">{f.label}</span>
                        <span className="shrink-0 text-xs text-slate-400">{t("tempo.riders", { n: String(f.fahrer) })}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            <div className="flex justify-end">
              <button type="button" className="text-sm underline" onClick={() => setOffen(false)}>{t("common.cancel")}</button>
            </div>
          </div>
        </div>, document.body)}
    </>
  );
}
