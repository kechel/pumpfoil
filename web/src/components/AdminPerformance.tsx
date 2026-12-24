import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type AdminPerfFahrer } from "../lib/api";
import { useT } from "../i18n";
import { Avatar, Card, ErrorBox, Spinner } from "./ui";

/**
 * Admin › Performance (Jan 24.12.2026): Entscheidungshilfe, wer fuer die Saison aus dem Performance-Board genommen wird. Sortiert nach
 * gemeldeten Sessions, die der Fahrer nicht selbst umgestellt hat, dazu das Verhaeltnis zu allen Sessions und ob er sonst selbst
 * zuordnet — „ich will erkennen, ob er einfach seinen default-sport nicht umgestellt hat oder … nur mal vergessen hat".
 * KEINE Automatik: gesperrt wird nur hier von Hand. Server: app/perf_sperre.py.
 */
export default function AdminPerformance() {
  const t = useT();
  const [q, setQ] = useState("");
  const [suche, setSuche] = useState("");
  const [daten, setDaten] = useState<{ saison: number; fahrer: AdminPerfFahrer[] } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const laden = () => api.adminPerfMeldungen(suche || undefined).then((d) => { setDaten(d); setFehler(null); }).catch((e) => setFehler(String(e)));
  useEffect(() => { setDaten(null); laden(); }, [suche]); // eslint-disable-line react-hooks/exhaustive-deps
  const fahrer = daten?.fahrer ?? [];
  const gesperrt = suche ? [] : fahrer.filter((f) => f.sperre);
  const offen = suche ? fahrer : fahrer.filter((f) => !f.sperre && f.nicht_selbst > 0);
  const fertig = suche ? [] : fahrer.filter((f) => !f.sperre && f.nicht_selbst === 0);
  const zeilen = (l: AdminPerfFahrer[]) => <div className="space-y-2">{l.map((f) => <Zeile key={f.id} f={f} saison={daten!.saison} fertig={laden} />)}</div>;
  return (
    <div>
      <h3 className="mb-2 text-lg font-semibold">{t("adm.perf.titel")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("adm.perf.hint", { jahr: daten?.saison ?? 2027 })}</p>
      <form onSubmit={(e) => { e.preventDefault(); setSuche(q.trim()); }} className="mb-4 flex gap-2">
        <input value={q} onChange={(e) => { setQ(e.target.value); if (!e.target.value) setSuche(""); }} placeholder={t("adm.perf.suche")}
          className="w-72 max-w-full rounded-xl border border-slate-700 bg-white px-3 py-1.5 text-sm text-slate-100 dark:bg-slate-900" />
        <button className="rounded-xl bg-slate-800 px-3 text-sm text-slate-200 hover:bg-slate-700">{t("common.search")}</button>
      </form>
      {fehler ? <ErrorBox message={fehler} /> : !daten ? <Spinner /> : (
        <div className="space-y-6">
          {gesperrt.length > 0 && (
            <section>
              <h4 className="mb-2 font-semibold">{t("adm.perf.gesperrte", { jahr: daten.saison })}</h4>
              {zeilen(gesperrt)}
            </section>
          )}
          {offen.length === 0 && fertig.length === 0 && gesperrt.length === 0
            ? <Card className="p-4 text-sm text-slate-300">{t("adm.perf.leer")}</Card> : zeilen(offen)}
          {fertig.length > 0 && (
            <details>
              <summary className="cursor-pointer text-sm text-slate-300">{t("adm.perf.fertige", { n: fertig.length })}</summary>
              <div className="mt-2">{zeilen(fertig)}</div>
            </details>
          )}
        </div>
      )}
    </div>
  );
}

const GELB = "rounded bg-amber-500/15 px-2 py-0.5 text-amber-800 dark:text-amber-200";
const GRUEN = "rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-800 dark:text-emerald-200";
const GRAU = "rounded bg-slate-800 px-2 py-0.5 text-slate-300";
const ROT = "rounded bg-red-500/15 px-2 py-0.5 text-red-700 dark:text-red-300";

function Zeile({ f, saison, fertig }: { f: AdminPerfFahrer; saison: number; fertig: () => Promise<void> | void }) {
  const t = useT();
  const [auf, setAuf] = useState(false);
  const [grund, setGrund] = useState("");
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  const setzen = (an: boolean) => {
    setBusy(true); setFehler(null);
    api.adminPerfSperre(f.id, an, grund).then(() => { setAuf(false); setGrund(""); return fertig(); })
      .catch((e) => setFehler(String(e))).finally(() => setBusy(false));
  };
  const sport = (k: string) => { const s = t(`cls.sport.${k}`); return s === `cls.sport.${k}` ? k : s; };
  const sportarten = Object.entries(f.sportarten).sort((a, b) => b[1] - a[1]);
  return (
    <Card className="p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <Avatar url={f.avatar_url} name={f.name} userId={f.id} size={32} />
        <Link to={`/foiler/${f.id}`} className="font-semibold text-slate-100 hover:underline">{f.name ?? `#${f.id}`}</Link>
        <span className="text-slate-300">
          <b className="text-lg tabular-nums text-slate-100">{f.nicht_selbst}</b> {t("adm.perf.vonSessions", { n: f.sessions })}
        </span>
        {f.sperre ? (
          <button disabled={busy} onClick={() => { if (confirm(t("adm.perf.aufhebenFrage", { name: f.name ?? `#${f.id}` }))) setzen(false); }}
            className="ml-auto rounded-lg bg-slate-800 px-2.5 py-1.5 text-slate-200 hover:bg-slate-700 disabled:opacity-40">{t("adm.perf.aufheben")}</button>
        ) : !auf && (
          <button onClick={() => setAuf(true)}
            className="ml-auto rounded-lg bg-slate-800 px-2.5 py-1.5 text-slate-200 hover:bg-slate-700">{t("adm.perf.sperren")}</button>
        )}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-sm">
        {f.sperre && <span className={ROT}>{t("adm.perf.gesperrt", { jahr: f.sperre.jahr })}{f.sperre.grund ? ` · ${f.sperre.grund}` : ""}</span>}
        <span className={f.gewertet ? GRAU : GRUEN}>{f.gewertet ? t("adm.perf.gewertet", { n: f.gewertet }) : t("adm.perf.nichtsZaehlt")}</span>
        {f.ungeklaert > 0 && <span className={GRAU}>{t("adm.perf.ungeklaert", { n: f.ungeklaert })}</span>}
        <span className={f.standard ? GRAU : GELB}>{f.standard ? t("adm.perf.standard", { sport: sport(f.standard) }) : t("adm.perf.standardNie")}</span>
        {f.selbst_andere > 0
          ? <span className={f.selbst_andere >= f.nicht_selbst ? GRUEN : GRAU}>
              {f.selbst_andere >= f.nicht_selbst ? `${t("adm.perf.ordnetZu")} · ` : ""}{t("adm.perf.selbst", { n: f.selbst_andere })}</span>
          : f.gemeldet > 0 && <span className={GELB}>{t("adm.perf.nieZugeordnet")}</span>}
      </div>
      {sportarten.length > 0 && <p className="mt-2 text-sm text-slate-400">{sportarten.map(([k, n]) => `${sport(k)} ${n}`).join(" · ")}</p>}
      {f.meldungen.length > 0 && (
        <details className="mt-2" open={f.nicht_selbst > 0 && f.meldungen.length <= 3}>
          <summary className="cursor-pointer text-sm text-slate-300">{t("adm.perf.sessions", { n: f.meldungen.length })}</summary>
          <ul className="mt-1 space-y-1 text-sm">
            {f.meldungen.map((m) => (
              <li key={m.id} className="flex flex-wrap items-baseline gap-x-2">
                {m.stand === "geloescht" ? <span className="tabular-nums text-slate-400">{m.tag}</span>
                  : <Link to={`/sessions/${m.id}`} className="tabular-nums text-brand-700 hover:underline dark:text-brand-300">{m.tag ?? `#${m.id}`}</Link>}
                <span className="text-slate-200">{sport(m.sport)}</span>
                <span className={m.stand === "offen" ? GELB : GRAU}>{t(`adm.perf.stand.${m.stand}`)}</span>
                {m.notiz && <span className="italic text-slate-400">„{m.notiz}“</span>}
                {m.widerspruch && <span className="text-amber-800 dark:text-amber-200">{t("adm.perf.widerspruch", { text: m.widerspruch })}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {auf && (
        <div className="mt-3 rounded-lg border border-slate-700 p-3">
          <label className="block text-sm text-slate-200">{t("adm.perf.grund")}
            <textarea value={grund} onChange={(e) => setGrund(e.target.value)} maxLength={300} rows={2}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-white px-3 py-1.5 text-sm text-slate-100 dark:bg-slate-900" /></label>
          <p className="mt-1 text-sm text-slate-400">{t("adm.perf.folge")}</p>
          <div className="mt-2 flex gap-2">
            <button disabled={busy} onClick={() => setzen(true)}
              className="rounded-lg bg-red-500 px-3 py-1.5 text-sm font-medium text-slate-950 hover:bg-red-400 disabled:opacity-40">{t("adm.perf.sperrenJetzt", { jahr: saison })}</button>
            <button disabled={busy} onClick={() => setAuf(false)}
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700">{t("common.cancel")}</button>
          </div>
        </div>
      )}
      {fehler && <p className="mt-2 text-sm text-red-700 dark:text-red-400">{fehler}</p>}
    </Card>
  );
}
