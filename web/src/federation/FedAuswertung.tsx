// Federation: Reiter „Auswertung" im Federation-Admin (Jan, 02.12.2026: „eine kommunikation/historie wann welches
// model angewendet wird, welcher stichtag / welche parameter/optionen und eine erklaerung was geaendert wurde als
// information fuer die node-betreiber"). Reine Anzeige (Admin-Listen-Konvention), keine Aktion: seit 03.12.2026 gibt es
// keinen Knopf je Event mehr (Jan: „es muss immer die erlaubte version benutzt werden, auch emergency muss den gleichen
// weg nehmen"). Seit 03.12.2026 je Sportart (Rechenweg): Stand, Kurzbeschreibung, Bausteine mit Changelog.
import { Fragment, type ReactNode, useEffect, useMemo, useState } from "react";
import { Card, Spinner } from "../components/ui";
import { fedGet } from "./fed";
import { useFedDe } from "./transparenz";

type Fassung = {
  fassung: string; fingerabdruck: string; angekuendigt?: string; gilt_ab: string; wirkt_ab?: string | null; commit?: string;
  auch_laufende_events?: boolean; erklaerung?: { de?: string; en?: string } | null; stichtage?: { id: string; ab: string }[];
  notfall: boolean; notfall_gueltig: boolean; umschalt_ab: string; signiert?: string | null;
  rechenwege?: Record<string, string> | null; geaendert?: string[] | null;
};
type Text2 = { de?: string; en?: string };
type Baustein = { modul: string; datei: string; ab?: string | null; beschreibung?: Text2; aenderungen?: Text2 };
type Rechenweg = { id: string; name: Text2; beschreibung?: Text2; fingerabdruck?: string; bausteine: Baustein[] };
type RwStand = { gesamt: number; aktuell: number; ohne_rohdaten: number; unveraendert: number };
type Stichtag = { id: string; ab: string; text: string; text_en: string };
type EventStand = { event_id: number; gastgeber: string; titel?: string; start?: string; ende?: string; fed_weit: boolean;
  eigen: boolean };
type Daten = {
  fingerabdruck: string; historie: Fassung[]; stichtage: Stichtag[]; events: EventStand[];
  rechenwege_anzeige?: Rechenweg[]; auch_laufende?: string[];
  eigene?: { gesamt: number; aktuell: number; unveraendert?: number; wirkt_ab?: string; je_rechenweg?: Record<string, RwStand> };
  nachrechnen?: { grund: string; ab?: string | null; schatten?: { vorgerechnet: number; noetig: number };
    fassung?: { name?: string; wirkt_ab?: string | null; umschalt_ab?: string; notfall?: boolean; auch_laufende_events?: boolean } };
};

const zeit = (s?: string | null) => (s ? s.replace("T", " ").replace(/:\d\dZ$/, " UTC").replace(/\+00:00$/, " UTC") : "–");

export default function FedAuswertung({ gemeinsam }: { gemeinsam?: ReactNode }) {
  const de = useFedDe();
  const [d, setD] = useState<Daten | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [alle, setAlle] = useState(false);
  const [offen, setOffen] = useState<string | null>(null);
  useEffect(() => {
    fedGet<Daten>("/api/fed/admin/auswertung").then(setD).catch((e) => setFehler(String(e.message || e)));
  }, []);
  const t = (x?: Text2) => (de ? x?.de : x?.en) || x?.de || "";
  const namen = useMemo(() => Object.fromEntries((d?.rechenwege_anzeige ?? []).map((r) => [r.id, r.name])), [d]);
  if (fehler) return <Card className="p-4 text-sm text-slate-400">{fehler}</Card>;
  if (!d) return <Spinner />;
  const nr = d.nachrechnen, f = nr?.fassung;
  const je = d.eigene?.je_rechenweg ?? {};
  const rws = (d.rechenwege_anzeige ?? []).map((r) => {
    const z = je[r.id] ?? { gesamt: 0, aktuell: 0, ohne_rohdaten: 0, unveraendert: 0 };
    return { ...r, z, offen: Math.max(z.gesamt - z.aktuell, 0), sessions: z.gesamt + z.unveraendert + z.ohne_rohdaten };
  }).sort((a, b) => (b.offen - a.offen) || (b.sessions - a.sessions) || t(a.name).localeCompare(t(b.name)));
  const sichtbar = alle ? rws : rws.filter((r) => r.sessions > 0 || r.bausteine.length > 0 || r.offen > 0);
  const offenSumme = rws.reduce((n, r) => n + r.offen, 0);
  const mitBaustein = rws.filter((r) => r.bausteine.length > 0).length;
  const betrifft = (x: Fassung) => {
    if (!x.geaendert) return null;
    if (x.rechenwege && x.geaendert.length >= Object.keys(x.rechenwege).length) return de ? "alle Sportarten" : "all sports";
    if (x.geaendert.length === 0) return de ? "keine Sportart" : "no sport";
    return x.geaendert.map((id) => t(namen[id]) || id).join(", ");
  };
  // Bausteine mit Stichtag, gleiche Fassung fuer mehrere Sportarten zusammengefasst
  const gruppen = new Map<string, { b: Baustein; sport: string[] }>();
  for (const r of rws) for (const b of r.bausteine) {
    const k = `${b.datei}|${b.ab ?? ""}`;
    const g = gruppen.get(k) ?? { b, sport: [] };
    g.sport.push(t(r.name));
    gruppen.set(k, g);
  }
  return (
    <div className="space-y-4">
      <Card className="space-y-2 p-4 text-sm">
        <h3 className="font-semibold">{de ? "Stand dieses Knotens" : "This node"}</h3>
        <p className="text-slate-300">
          {de ? "Code-Stand" : "Code state"}: <code>{d.fingerabdruck}</code>{f?.name ? ` · ${de ? "Fassung" : "version"} ${f.name}` : ""}
          {` · ${rws.length} ${de ? "Sportarten" : "sports"}`}
          {mitBaustein === 0 ? (de ? " · alle Fassung 001" : " · all version 001") : ` · ${mitBaustein} ${de ? "mit neueren Bausteinen" : "with newer modules"}`}
          {` · ${offenSumme} ${de ? "offen" : "pending"}`}
        </p>
        {d.eigene && (
          <p className="text-slate-300">
            {de ? "Eigene Sessions mit aktuellem Stand" : "Own sessions with current state"}: {d.eigene.aktuell} / {d.eigene.gesamt}
            {!!d.eigene.unveraendert && <> · {de ? `${d.eigene.unveraendert} mit älterem Stand weiter gültig` : `${d.eigene.unveraendert} with an older state still valid`}</>}
          </p>
        )}
        {nr?.schatten && nr.grund === "vor_gilt_ab" && (
          <p className="text-slate-300">
            {de ? "Vorgerechnet (Schattenkopie)" : "Precomputed (shadow copy)"}: {nr.schatten.vorgerechnet} / {nr.schatten.noetig} · {de ? "Umschalten am" : "Switch at"} {zeit(f?.umschalt_ab ?? nr.ab)}
          </p>
        )}
        {f?.notfall && <p className="font-semibold text-amber-700 dark:text-amber-300">{de ? "Notfall-Neuberechnung läuft" : "Emergency recomputation running"}: {d.eigene ? `${d.eigene.aktuell} / ${d.eigene.gesamt}` : ""}</p>}
        {f?.auch_laufende_events && <p className="text-amber-700 dark:text-amber-300">{de ? "Diese Fassung stellt auch laufende Events um." : "This version also switches running events."}</p>}
        {rws.length > 0 && (
          <div className="overflow-x-auto">
            <table className="mt-1 w-full min-w-[34rem] text-left text-xs">
              <thead className="text-slate-400">
                <tr>
                  <th className="py-1 pr-3 font-medium">{de ? "Sportart" : "Sport"}</th>
                  <th className="py-1 pr-3 font-medium">{de ? "Stand" : "State"}</th>
                  <th className="py-1 pr-3 font-medium">{de ? "Bausteine" : "Modules"}</th>
                  <th className="py-1 pr-3 text-right font-medium">{de ? "aktuell / gesamt" : "current / total"}</th>
                  <th className="py-1 text-right font-medium">{de ? "offen" : "pending"}</th>
                </tr>
              </thead>
              <tbody>
                {sichtbar.map((r) => (
                  <Fragment key={r.id}>
                    <tr onClick={() => setOffen(offen === r.id ? null : r.id)}
                        className={`cursor-pointer border-t border-slate-800/70 ${r.offen > 0 ? "text-amber-700 dark:text-amber-300" : "text-slate-300"}`}>
                      <td className="py-1.5 pr-3 text-slate-200">{offen === r.id ? "▾" : "▸"} {t(r.name)}</td>
                      <td className="py-1.5 pr-3"><code>{(r.fingerabdruck ?? "").slice(0, 8)}</code></td>
                      <td className="py-1.5 pr-3">
                        {r.bausteine.length === 0 ? "001"
                          : r.bausteine.map((b) => `${b.datei}${b.ab ? ` ${de ? "ab" : "from"} ${zeit(b.ab).slice(0, 10)}` : ""}`).join(", ")}
                      </td>
                      <td className="py-1.5 pr-3 text-right">{r.z.aktuell} / {r.z.gesamt}{r.z.unveraendert ? ` (+${r.z.unveraendert})` : ""}</td>
                      <td className="py-1.5 text-right">{r.offen}</td>
                    </tr>
                    {offen === r.id && (
                      <tr className="text-slate-300">
                        <td colSpan={5} className="pb-2 pl-4">
                          <p>{t(r.beschreibung)}</p>
                          {r.bausteine.map((b) => (
                            <p key={b.datei + (b.ab ?? "")} className="mt-1">
                              <code className="text-slate-200">{b.datei}</code>{b.ab ? ` · ${de ? "für Sessions ab" : "for sessions from"} ${zeit(b.ab)}` : (de ? " · für alle Sessions" : " · for all sessions")}
                              {t(b.beschreibung) && <span className="block text-slate-400">{t(b.beschreibung)}</span>}
                              {t(b.aenderungen) && <span className="block">{de ? "Änderungen" : "Changes"}: {t(b.aenderungen)}</span>}
                            </p>
                          ))}
                          <p className="mt-1 text-slate-500"><code>{r.fingerabdruck}</code>{r.z.ohne_rohdaten ? ` · ${r.z.ohne_rohdaten} ${de ? "ohne Rohdaten" : "without raw data"}` : ""}</p>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
            {sichtbar.length < rws.length && (
              <button onClick={() => setAlle(true)} className="mt-1 text-xs text-cyan-700 dark:text-cyan-300">
                {de ? `alle ${rws.length} Sportarten anzeigen` : `show all ${rws.length} sports`}
              </button>
            )}
          </div>
        )}
      </Card>

      {gemeinsam}

      <Card className="space-y-3 p-4 text-sm">
        <h3 className="font-semibold">{de ? "Fassungen (neueste oben)" : "Versions (newest first)"}</h3>
        {d.historie.length === 0 && <p className="text-slate-400">{de ? "Noch keine Fassung angekündigt." : "No version announced yet."}</p>}
        {d.historie.map((x) => (
          <div key={x.fassung + x.fingerabdruck} className="border-t border-slate-800/70 pt-2">
            <p className="font-medium text-slate-200">
              {x.fassung} · <code className="text-xs">{x.fingerabdruck}</code>
              {betrifft(x) && <span className="ml-2 font-normal text-slate-300">· {de ? "betrifft" : "affects"} {betrifft(x)}</span>}
              {x.notfall && <span className={`ml-2 rounded px-1.5 py-0.5 text-xs ${x.notfall_gueltig ? "bg-amber-600/20 text-amber-700 dark:text-amber-300" : "bg-slate-800 text-slate-400"}`}>
                {x.notfall_gueltig ? (de ? "Notfall (Wurzel)" : "emergency (root)") : (de ? "Notfall ohne gültigen Wurzel-Beleg — wie normal" : "emergency without valid root proof — treated as normal")}</span>}
            </p>
            {(de ? x.erklaerung?.de : x.erklaerung?.en) && <p className="text-slate-300">{de ? x.erklaerung?.de : x.erklaerung?.en}</p>}
            <p className="text-xs text-slate-400">
              {de ? "angekündigt" : "announced"} {zeit(x.angekuendigt)} · {de ? "gilt ab" : "valid from"} {zeit(x.gilt_ab)} · {de ? "Umschalten" : "switch"} {zeit(x.umschalt_ab)} ·{" "}
              {de ? "wirkt für Sessions ab" : "applies to sessions from"} {x.wirkt_ab ? zeit(x.wirkt_ab) : (de ? "allen (rückwirkend)" : "all (retroactive)")}
              {x.auch_laufende_events ? (de ? " · auch laufende Events" : " · also running events") : ""}
              {x.commit ? ` · Commit ${x.commit}` : ""}
              {x.signiert ? ` · ${de ? "signiert" : "signed"}: ${x.signiert === "arbeit" ? (de ? "Arbeitsschlüssel" : "working key") : (de ? "Wurzel" : "root")}` : ""}
            </p>
          </div>
        ))}
      </Card>

      <Card className="space-y-2 p-4 text-sm">
        <h3 className="font-semibold">{de ? "Analyse-Änderungen mit Stichtag" : "Analysis changes with a cut-off date"}</h3>
        {d.stichtage.map((x) => (
          <p key={x.id} className="border-t border-slate-800/70 pt-1.5"><span className="text-slate-200">{zeit(x.ab)}</span> · {de ? x.text : x.text_en} <code className="text-xs text-slate-400">{x.id}</code></p>
        ))}
        {[...gruppen.values()].map(({ b, sport }) => (
          <p key={b.datei + (b.ab ?? "")} className="border-t border-slate-800/70 pt-1.5">
            <span className="text-slate-200">{b.ab ? zeit(b.ab) : (de ? "alle Sessions" : "all sessions")}</span> · {sport.join(", ")}: {t(b.aenderungen) || t(b.beschreibung)} <code className="text-xs text-slate-400">{b.datei}</code>
          </p>
        ))}
        {d.stichtage.length === 0 && gruppen.size === 0 && <p className="text-slate-400">{de ? "Keine." : "None."}</p>}
      </Card>

      <Card className="space-y-2 p-4 text-sm">
        <h3 className="font-semibold">{de ? "Laufende Events" : "Running events"}</h3>
        {d.events.length === 0 && <p className="text-slate-400">{de ? "Kein laufendes Event." : "No running event."}</p>}
        {d.events.map((e) => (
          <div key={`${e.gastgeber}-${e.event_id}`} className="border-t border-slate-800/70 pt-1.5">
            <span className="text-slate-200">{e.titel ?? e.event_id}</span>{e.fed_weit ? (de ? " · federationsweit" : " · network-wide") : ""}{!e.eigen ? ` · ${e.gastgeber}` : ""}
            <span className="block text-xs text-slate-400">
              {d.auch_laufende && d.auch_laufende.length > 0
                ? (de ? `rechnet nach Fassung ${d.auch_laufende.join(", ")} (stellt laufende Events mit um)` : `uses version ${d.auch_laufende.join(", ")} (also switches running events)`)
                : (de ? "rechnet mit dem Stand zum Event-Beginn" : "uses the state from the event start")}
            </span>
          </div>
        ))}
      </Card>
    </div>
  );
}
