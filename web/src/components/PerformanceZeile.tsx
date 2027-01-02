import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n";
import { api } from "../lib/api";
import { standardSportart } from "../lib/sportClass";
import { fmtDate } from "../lib/time";
import { PodiumIcon } from "./Icons";
import { KatIcon, beideText, type Kat } from "./perfKats";

/**
 * Eine Zeile auf Home zwischen den letzten Sessions und den neuen Kommentaren (Jan 24.12.2026; das Board selbst steht seitdem
 * in der Community): bester eigener Platz am letzten gewerteten Tag + Saisonstand, Klick fuehrt zum Board. Ohne gewerteten
 * Tag erscheint nichts.
 */
export function PerformanceZeile() {
  const t = useT();
  const [d, setD] = useState<Awaited<ReturnType<typeof api.performanceKurz>> | null>(null);
  useEffect(() => {
    let aus = false;
    api.performanceKurz(standardSportart()).then((x) => { if (!aus) setD(x); }).catch(() => {});
    return () => { aus = true; };
  }, []);
  if (!d?.tag || !d.kategorie || !d.saison) return null;
  const s = d.saison;
  const jahrDabei = d.tag.slice(0, 4) !== String(new Date().getUTCFullYear());
  const tag = fmtDate(`${d.tag}T12:00:00Z`, "UTC", { day: "numeric", month: "short", ...(jahrDabei ? { year: "numeric" } : {}) });
  return (
    <Link to="/community?tab=performance"
      className="mb-6 flex items-center gap-3 rounded-xl border border-brand-500/40 bg-brand-500/10 px-3 py-2.5 text-sm text-slate-200 hover:bg-brand-500/15">
      <PodiumIcon className="h-6 w-6 shrink-0 text-brand-600 dark:text-brand-300" />
      <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-1">
        <span className="font-semibold text-slate-100">{t("tab.performance")}</span>
        <span>
          {tag}{d.vorlaeufig ? ` (${t("perf.vorlaeufig")})` : ""} · <KatIcon k={d.kategorie} className="inline h-4 w-4 align-[-0.2em]" />{" "}
          {t(`perf.kat.${d.kategorie}`)}: <b className="text-slate-100">{t("perf.platzVon", { platz: d.platz ?? 0, feld: d.feld ?? 0 })}</b>
          {" "}({beideText(d.kategorie as Kat, { wert: d.wert ?? 0, dauer_s: d.dauer_s })})
        </span>
        <span className="text-slate-300">
          {t("perf.saisonTitel").replace("2027", String(s.jahr))}:{" "}
          {!s.gestartet ? t("perf.saison.startet", { jahr: s.jahr })
            : s.rang == null ? t("perf.saison.nochKeine")
            : <><b className="text-slate-100">{s.punkte} {t("perf.saison.punkte")}</b> · {t("perf.saison.rang", { rang: s.rang, fahrer: s.fahrer, tage: s.tage })}</>}
        </span>
      </span>
      <span aria-hidden className="shrink-0 text-brand-600 dark:text-brand-300">→</span>
    </Link>
  );
}
