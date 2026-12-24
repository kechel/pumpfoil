import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n";
import { api, type PerfSession } from "../lib/api";
import { standardSportart } from "../lib/sportClass";
import { ChevronIcon, PodiumIcon } from "./Icons";
import { KatIcon, wertText, type Kat } from "./perfKats";

/** Punkte an der Session-Kachel: „+46". */
export function PerfPunkteMarke({ punkte, className = "" }: { punkte?: number; className?: string }) {
  const t = useT();
  if (!punkte) return null;
  return (
    <span title={`${t("tab.performance")}: ${punkte} ${t("perf.saison.punkte")}`}
      className={`inline-flex shrink-0 items-center gap-1 rounded bg-brand-500/15 px-1.5 py-0.5 text-sm font-semibold tabular-nums text-brand-700 dark:text-brand-300 ${className}`}>
      <PodiumIcon className="h-4 w-4" />+{punkte}
    </span>
  );
}

/**
 * Aufklappbarer Abschnitt in den Session-Details (nur eigene, Jan 24.12.2026): Punkte je Kategorie. Klick auf eine Kategorie hebt
 * ihr Stueck auf der Karte hervor (`onZeigen`), nochmal Klick nimmt es zurueck; die Tagessumme hat kein Stueck.
 */
export function PerfSessionPunkte({ sessionId, aktiv, zeigbar, onZeigen }: {
  sessionId: number; aktiv: string | null; zeigbar: (kategorie: string) => boolean; onZeigen: (kategorie: string | null) => void;
}) {
  const t = useT();
  const [d, setD] = useState<PerfSession | null>(null);
  const [offen, setOffen] = useState(false);
  useEffect(() => {
    let aus = false;
    setD(null);
    api.performanceSession(sessionId, standardSportart()).then((x) => { if (!aus) setD(x); }).catch(() => {});
    return () => { aus = true; };
  }, [sessionId]);
  if (!d?.tag || (d.kategorien.length === 0 && !d.punkte)) return null;
  return (
    <div className="mt-6">
      <button type="button" onClick={() => setOffen((v) => !v)} aria-expanded={offen}
        className="flex w-full flex-wrap items-center gap-x-2 gap-y-1 text-left">
        <ChevronIcon className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${offen ? "rotate-90" : ""}`} />
        <PodiumIcon className="h-5 w-5 shrink-0 text-brand-600 dark:text-brand-300" />
        <h3 className="font-bold">{t("tab.performance")}</h3>
        <span className="font-semibold tabular-nums text-brand-700 dark:text-brand-300">+{d.punkte} {t("perf.saison.punkte")}</span>
        {d.vorlaeufig && <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-sm text-amber-800 dark:text-amber-200">{t("perf.vorlaeufig")}</span>}
      </button>
      {offen && (
        <div className="mt-2 divide-y divide-slate-800 rounded-xl border border-slate-800">
          {d.kategorien.map((k) => {
            const an = aktiv === k.kategorie;
            const inhalt = <>
              <KatIcon k={k.kategorie} className="h-5 w-5 text-brand-600 dark:text-brand-300" />
              <span className="min-w-0 flex-1">
                <span className="font-semibold text-slate-100">{t(`perf.kat.${k.kategorie}`)}</span>
                <span className="ml-2 whitespace-nowrap text-slate-300">{wertText(k.kategorie as Kat, k.wert)}</span>
              </span>
              <span className="whitespace-nowrap text-slate-300">{t("perf.platzVon", { platz: k.platz, feld: k.feld })}</span>
              <span className="w-10 text-right font-bold tabular-nums text-slate-100">+{k.punkte}</span>
            </>;
            const form = "flex w-full items-center gap-2 px-3 py-2 text-left text-sm";
            return zeigbar(k.kategorie)
              ? <button key={k.kategorie} type="button" aria-pressed={an} onClick={() => onZeigen(an ? null : k.kategorie)}
                  className={`${form} first:rounded-t-xl ${an ? "bg-brand-500/20" : "hover:bg-slate-800/60"}`}>{inhalt}</button>
              : <div key={k.kategorie} className={form}>{inhalt}</div>;
          })}
          {d.mitmachen > 0 && (
            <div className="flex items-center gap-2 px-3 py-2 text-sm">
              <span className="w-5" /><span className="flex-1 text-slate-300">{t("perf.rangliste.dabei")}</span>
              <span className="w-10 text-right font-bold tabular-nums text-slate-100">+{d.mitmachen}</span>
            </div>
          )}
          <Link to="/community?tab=performance" className="block px-3 py-2 text-sm text-brand-600 hover:underline dark:text-brand-300">
            {t("home.community")} › {t("tab.performance")} →
          </Link>
        </div>
      )}
    </div>
  );
}
