import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n";
import { FedPerformanceTor } from "../federation/FedPerformanceTor";
import { Heimat } from "../federation/Heimat";
import { api, type PerfTag, type PerfTagZeile } from "../lib/api";
import { fmtDate } from "../lib/time";
import { Flagge } from "./Flagge";
import { ChevronIcon } from "./Icons";
import { KATS, KatIcon, wertText, zielUrl, zweitText, type Kat, type PerfSport } from "./perfKats";
import { VorlHinweis } from "./PerformanceBereich";
import { Quellen } from "./Quellen";
import { sportLabel } from "../lib/sportClass";
import { SportAbzeichen } from "./SportAbzeichen";
import { Avatar, Card, Spinner } from "./ui";

/**
 * Tageswertung im Reiter Ranglisten (Vorschlag eines Fahrers 27.12.2026; Jan 28.12.: Umschalter „filter wie im
 * performance-board" + Kalendertag, statt Teams, Auswahl und Rekord-Kacheln die vier Listen des Boards hintereinander, je Top 10,
 * darunter ich und meine Freunde). Eigene Ansicht mit eigener Abfrage (/performance/tag): Plaetze und Punkte kommen aus
 * denselben Werten wie das Raster im Board; die gemerkten Filter der Rangliste bleiben unberuehrt.
 */
export function PerformanceTag(p: { tag: string; sport: PerfSport; onTag: (tag: string) => void }) {
  return <FedPerformanceTor><Inhalt {...p} /></FedPerformanceTor>;
}

/** Tag aus der Adresse: gueltig oder null; die Grenzen zieht der Server. */
export const tagAusAdresse = (v: string | null) => (v && /^\d{4}-\d\d-\d\d$/.test(v) && !Number.isNaN(Date.parse(v)) ? v : null);

const plusTage = (tag: string, n: number) => new Date(Date.parse(`${tag}T00:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
export const PERF_AB = "2026-08-01";                                  // wie community.PERF_AB
export const heuteUtc = () => new Date().toISOString().slice(0, 10);  // Tage zaehlen wie im Board nach UTC
export const gesternUtc = () => plusTage(heuteUtc(), -1);

export function PerfSportWahl({ sport, onSport }: { sport: PerfSport; onSport: (s: PerfSport) => void }) {
  const t = useT();
  return (
    <select value={sport} onChange={(e) => onSport(e.target.value as PerfSport)}
      className="max-w-[14rem] truncate rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm font-medium text-slate-100">
      {(["pumpfoil", "pumpfoil+foil_scoot"] as const).map((s) => <option key={s} value={s}>{sportLabel(s, t)}</option>)}
    </select>
  );
}

/** Kalendertag mit Pfeilen; steht in der Filterzeile an der Stelle der Zeitraum-Knoepfe. */
export function TagWahl({ tag, onTag }: { tag: string; onTag: (tag: string) => void }) {
  const t = useT();
  const heute = heuteUtc();
  const pfeil = (n: 1 | -1, aus: boolean, label: string) => (
    <button type="button" onClick={() => onTag(plusTage(tag, n))} disabled={aus} aria-label={label} title={label}
      className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40">
      <ChevronIcon className={`h-4 w-4 ${n < 0 ? "rotate-180" : ""}`} />
    </button>
  );
  return (
    <span className="inline-flex items-center gap-1">
      {pfeil(-1, tag <= PERF_AB, t("land.prev"))}
      <input type="date" value={tag} min={PERF_AB} max={heute} aria-label={t("tab.performance")}
        // beim Tippen eines Datums meldet der Browser auch Zwischenstaende (leer, Jahr 0002): nur Tage im Bereich uebernehmen
        onChange={(e) => { const v = e.target.value; if (v && v >= PERF_AB && v <= heute) onTag(v); }}
        className="h-9 rounded-lg border border-slate-700 bg-slate-900 px-2 text-sm font-medium text-slate-100" />
      {pfeil(1, tag >= heute, t("land.next"))}
    </span>
  );
}

function Inhalt({ tag, sport, onTag }: { tag: string; sport: PerfSport; onTag: (tag: string) => void }) {
  const t = useT();
  const [d, setD] = useState<PerfTag | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  useEffect(() => {
    let aus = false;
    setFehler(null);
    const laden = (still: boolean) => api.performanceTag(tag, sport)
      .then((x) => { if (!aus) { setD(x); if (x.tag !== tag) onTag(x.tag); } })
      .catch((e) => { if (!aus && !still) setFehler(String(e)); });
    laden(false);
    // laufender Tag: still nachladen wie das Board (der Server rechnet alle ~10 min neu)
    const iv = tag >= heuteUtc() ? window.setInterval(() => { if (document.visibilityState === "visible") laden(true); }, 5 * 60 * 1000) : 0;
    return () => { aus = true; if (iv) window.clearInterval(iv); };
  }, [tag, sport]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (fehler) return <Card className="p-4 text-sm text-red-700 dark:text-red-400">{fehler}</Card>;
  if (!d) return <Spinner />;
  // beim Blaettern bleibt der alte Tag blass stehen, bis der neue da ist — die Seite springt nicht
  const alt = d.tag !== tag || d.sport !== sport;
  return (
    <div className={`space-y-4 ${alt ? "opacity-50" : ""}`} aria-busy={alt}>
      <div>
        <h3 className="text-lg font-bold">
          {t("tab.performance")} · {fmtDate(`${d.tag}T12:00:00Z`, "UTC", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
        </h3>
        <p className="text-sm text-slate-400">{t("perf.tagInfo")}</p>
        {d.vorlaeufig && <VorlHinweis />}
      </div>
      <div className="grid gap-x-8 gap-y-6 lg:grid-cols-2">
        {KATS.map((k) => {
          const x = d.kategorien[k];
          return (
            <section key={k} className="min-w-0">
              <h4 className="mb-2 flex items-center gap-2 font-semibold text-slate-100">
                <KatIcon k={k} className="h-5 w-5 text-brand-700 dark:text-brand-400" />
                <span className="min-w-0 truncate">{t(`perf.kat.${k}`)}</span>
                {!!x?.feld && <span className="ml-auto shrink-0 text-xs font-normal text-slate-400">{t("tempo.riders", { n: x.feld })}</span>}
              </h4>
              {!x || x.top.length === 0 ? <p className="text-xs text-slate-400">—</p> : (
                <div className="space-y-1.5">
                  {x.top.map((z, i) => <Reihe key={z.user_id ?? `${i}-${z.name}`} z={z} kat={k} plus={x.mitmachen} />)}
                  <Darunter ich={x.ich} freunde={x.freunde} kat={k} plus={x.mitmachen} />
                  {x.mitmachen > 0 && <p className="text-xs text-slate-400">{t("perf.saison.mitmachen", { n: x.mitmachen })}</p>}
                  {!x.gewertet && <p className="text-xs text-slate-400">{t("perf.tagZuWenig", { n: d.min_feld })}</p>}
                </div>
              )}
            </section>
          );
        })}
      </div>
      <Quellen quellen={d.quellen} />
    </div>
  );
}

/** Unter Platz 10: die eigene Zeile und die Freunde, nach Platz — wie bei den Ranglisten. */
function Darunter({ ich, freunde, kat, plus }: { ich: PerfTagZeile | null; freunde: PerfTagZeile[]; kat: Kat; plus: number }) {
  const unten = [...(ich ? [{ z: ich, ich: true }] : []), ...freunde.map((z) => ({ z, ich: false }))]
    .sort((a, b) => a.z.platz - b.z.platz || Number(b.ich) - Number(a.ich));
  if (unten.length === 0) return null;
  return (
    <>
      <div className="text-center text-xs leading-none text-slate-400" aria-hidden>⋮</div>
      {unten.map((u, i) => <Reihe key={u.z.user_id ?? `u${i}`} z={u.z} kat={kat} ich={u.ich} plus={plus} />)}
    </>
  );
}

function Reihe({ z, kat, ich = false, plus = 0 }: { z: PerfTagZeile; kat: Kat; ich?: boolean; plus?: number }) {
  const t = useT();
  const inhalt = (
    <>
      <span className="pf-name min-w-0 flex-1 truncate text-sm text-slate-200">{z.name}<Heimat h={z.heimat} /></span>
      <SportAbzeichen sportarten={z.sportarten} klein />
      {/* beide Werte (Jan 02.01.2027): am Handy untereinander, damit der Name Platz behaelt, sonst nebeneinander in festen Spalten */}
      <span className="flex shrink-0 flex-col items-end leading-tight tabular-nums sm:flex-row sm:items-baseline">
        <span className="text-sm font-semibold text-slate-100">{wertText(kat, z.wert)}</span>
        {kat !== "foil_time_day" && <span className="text-xs text-slate-300 sm:w-[5.25rem] sm:text-right sm:text-sm">{zweitText(kat, z)}</span>}
      </span>
      {/* feste Breite, damit die Werte untereinander stehen; ohne Punkte bleibt die Stelle leer */}
      <span className="w-8 shrink-0 text-right text-sm font-semibold tabular-nums text-brand-700 dark:text-brand-300"
        title={z.punkte ? `${z.punkte} ${t("perf.saison.punkte")}` : undefined}>{z.punkte ? `+${z.punkte}` : ""}</span>
      {plus > 0 && <span className="shrink-0 text-xs tabular-nums text-slate-400" title={t("perf.saison.mitmachen", { n: plus })}>+{plus}</span>}
    </>
  );
  return (
    <div className={`flex items-center gap-2 rounded-lg bg-slate-900 px-2.5 py-1.5 ${ich ? "ring-1 ring-cyan-400/60" : ""}`}>
      <span className="min-w-4 shrink-0 text-center text-xs font-bold tabular-nums text-slate-400">{z.platz}</span>
      <Avatar name={z.name} url={z.avatar_url} userId={z.user_id} size={30} />
      <Flagge land={z.land} />
      {z.session_id
        ? <Link to={zielUrl(kat, { session_id: z.session_id, run_idx: z.run_idx })} className="flex min-w-0 flex-1 items-center gap-2 hover:underline">{inhalt}</Link>
        : <div className="flex min-w-0 flex-1 items-center gap-2">{inhalt}</div>}
    </div>
  );
}
