// Federation: „Wo liegen meine Daten" (Review C 11, Jan 02.12.2026: vor dem Livegang bauen) — Einstellungen ›
// Federation › Meine Daten. Je verbundenem Server: was von mir dort liegt (Profil, Sessions Stufe 1, Details Stufe 2) und
// wann zuletzt etwas von mir an ihn ging. Server: GET /api/fed/meine-daten (meine_daten.py, nur unser Log + Abholstand).
import { useEffect, useState } from "react";
import { Spinner } from "../components/ui";
import { fedGet } from "./fed";
import { linkUrl } from "./Markdown";
import { useFt, useFedLocale } from "./i18n";

type Partner = { instanz: string; basis_url: string; stufe: number; stufe2_verbindung: boolean; gleicher_betreiber: boolean;
  ersatz: boolean; profil: boolean; sessions: number; details: number; zuletzt: string | null; wartet: number;
  quittiert_bis_aktuell: boolean | null };
type Antwort = { gast: boolean; ja?: boolean; stufe?: 0 | 1 | 2; partner: Partner[]; weitere: string[]; verbunden: string[] };

// Texte: meineDaten.* im Federation-Woerterbuch (i18n/<sprache>.ts)

export default function FedMeineDaten() {
  const ft = useFt();
  const locale = useFedLocale();
  const [d, setD] = useState<Antwort | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  useEffect(() => { fedGet<Antwort>("/api/fed/meine-daten").then(setD).catch((e) => setFehler(String(e.message || e))); }, []);
  if (fehler) return <p className="text-sm font-semibold text-red-500">{fehler}</p>;
  if (!d) return <Spinner />;
  if (d.gast) return <p className="text-sm text-slate-300">{ft("meineDaten.gast")}</p>;
  const zeit = (z: string | null) => (z ? new Date(z).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" }) : ft("meineDaten.nie"));
  const zeile = (was: string, wert: string) => (
    <div className="flex justify-between gap-3 border-t border-slate-800 py-1"><span className="text-slate-400">{was}</span><span className="text-right font-semibold text-slate-100">{wert}</span></div>
  );
  return (
    <div className="space-y-3 text-sm">
      <div>
        <h3 className="text-base font-bold">{ft("meineDaten.titel")}</h3>
        <p className="mt-1 text-slate-400">{ft("meineDaten.intro")}</p>
        <p className="mt-2 text-slate-200">{[ft("meineDaten.wahl.0"), ft("meineDaten.wahl.1"), ft("meineDaten.wahl.2")][d.stufe ?? 0]}</p>
      </div>
      {d.verbunden.length === 0 && <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-2 text-slate-200">
        {ft("consent.netzweit.ohnePartner")}</p>}
      {d.partner.length === 0 ? <p className="text-slate-400">{ft("meineDaten.keinPartner")}</p> : (
        <div className="grid gap-3 sm:grid-cols-2">{d.partner.map((p) => (
          <div key={p.instanz} className="rounded-lg border border-slate-700 p-3">
            <a className="break-all font-semibold underline" href={linkUrl(p.basis_url)} target="_blank" rel="noreferrer">{p.basis_url.replace(/^https?:\/\//, "")}</a>
            {p.ersatz ? <p className="mt-1 text-slate-300">{ft("meineDaten.ersatz")}</p> : <>
              <p className="mt-0.5 text-xs text-slate-400">{p.gleicher_betreiber ? `${ft("meineDaten.gleich")} ` : ""}{ft(p.stufe2_verbindung ? "meineDaten.verbindung" : "meineDaten.verbindungOhneS2", { n: p.stufe })}</p>
              <div className="mt-2">
                {zeile(ft("meineDaten.profil"), p.profil ? ft("meineDaten.ja") : ft("meineDaten.nein"))}
                {zeile(ft("meineDaten.sessions"), String(p.sessions))}
                {p.stufe2_verbindung && zeile(ft("meineDaten.details"), String(p.details))}
                {zeile(ft("meineDaten.zuletzt"), zeit(p.zuletzt))}
              </div>
              {p.zuletzt && p.quittiert_bis_aktuell !== null && <p className="mt-1 text-xs text-slate-400">{p.quittiert_bis_aktuell ? ft("meineDaten.quittiert") : ft("meineDaten.unbestaetigt")}</p>}
              {p.wartet > 0 && <p className="mt-1 text-xs font-semibold text-amber-700 dark:text-amber-300">{ft(p.wartet === 1 ? "meineDaten.wartet1" : "meineDaten.wartetN", { n: p.wartet })}</p>}
            </>}
          </div>))}
        </div>)}
      {d.weitere.length > 0 && <p className="text-slate-400">{ft("meineDaten.weitere")} <span className="text-slate-200">{d.weitere.join(", ")}</span></p>}
    </div>
  );
}
