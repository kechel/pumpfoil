// Session-Details › Tempo-Verteilung (Jan 24.11.2026, docs/TEMPO-VERTEILUNG.md Schritt 2): aufklappbar unter der
// Lauftabelle. Ganze Session, oder — ist ein Lauf gewaehlt — dieser Lauf mit der Session als Vergleichslinie. Der
// Besitzer kann stattdessen mit seinen uebrigen Sessions auf demselben Foil vergleichen (nur er: das verraet etwas
// ueber seine anderen Sessions). Gerechnet im Browser aus den schon geladenen Daten (lib/tempoHist.ts).
// 01.12.2026 (Jan): fuer alle auch „Alle Fahrer auf diesem Foil" und „Alle Fahrer auf …" (Suche, TempoFoilSuche), je in der
// Sportart der Session.

import { useEffect, useMemo, useState } from "react";
import { useT } from "../i18n";
import { api } from "../lib/api";
import { TEMPO_BREITE_KMH, tempoHist } from "../lib/tempoHist";
import { TempoVerteilung, type TempoReihe } from "./TempoVerteilung";
import { TempoFoilSuche, useTempoMerk } from "./TempoFoilSuche";

const SCHLUESSEL = "pumpfoil_session_tempo_offen";
const SEL = "min-w-0 max-w-[12rem] rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

export function SessionTempo({ sessionId, segments, speeds1, selectedRun, foilId, foilLabel, eigene, sport }: {
  sessionId: number; segments: any[]; speeds1: (number | null)[]; selectedRun: number | null;
  foilId: number | null; foilLabel: string | null; eigene: boolean; sport: string;
}) {
  const t = useT();
  const [offen, setOffen] = useState(() => { try { return localStorage.getItem(SCHLUESSEL) === "1"; } catch { return false; } });
  const [vgl, setVgl] = useState<"auto" | "keiner" | "foil" | "community" | "andere">("auto");
  const [andere, setAndere] = useState<{ id: number; label: string } | null>(null);
  const { foils: merkFoils } = useTempoMerk(sport);
  const [comm, setComm] = useState<{ reihe: TempoReihe | null; zuWenig: { n: number; m: number } | null } | null>(null);
  const [foilReihe, setFoilReihe] = useState<TempoReihe | null>(null);
  const [foilLeer, setFoilLeer] = useState(false);

  const lauf = selectedRun != null && segments[selectedRun] ? selectedRun : null;
  const session = useMemo(() => tempoHist(segments, speeds1), [segments, speeds1]);
  const einLauf = useMemo(() => (lauf != null ? tempoHist([segments[lauf]], speeds1) : null), [segments, speeds1, lauf]);

  useEffect(() => {
    if (!offen || vgl !== "foil" || foilId == null || foilReihe) return;
    api.tempoEigen({ foilId, ohneSession: sessionId, period: "all" })
      .then((r) => {
        if (r.a.some((x) => x > 0)) setFoilReihe({ a: r.a, label: t("tempo.sessionOthers", { foil: foilLabel ?? "" }) });
        else setFoilLeer(true);
      }).catch(() => setFoilLeer(true));
  }, [offen, vgl, foilId, sessionId, foilReihe, foilLabel, t]);

  // Alle Fahrer auf diesem bzw. einem gesuchten Foil (Promille, Mittel ueber die Fahrer)
  const commId = vgl === "community" ? foilId : vgl === "andere" ? andere?.id ?? null : null;
  const commLabel = vgl === "community" ? foilLabel ?? "" : andere?.label ?? "";
  useEffect(() => {
    setComm(null);
    if (!offen || commId == null) return;
    api.tempoFoil(commId, sport).then((r) => setComm(r.genug && r.a
      ? { reihe: { a: r.a, label: t("tempo.communityOn", { foil: commLabel, n: String(r.fahrer) }) }, zuWenig: null }
      : { reihe: null, zuWenig: { n: r.min_fahrer, m: r.fahrer } })).catch(() => setComm(null));
  }, [offen, commId, sport, commLabel, t]);

  if (!session.a.some((x) => x > 0)) return null;

  const umschalten = () => {
    const neu = !offen; setOffen(neu);
    try { localStorage.setItem(SCHLUESSEL, neu ? "1" : "0"); } catch { /* egal */ }
  };
  const haupt: TempoReihe = einLauf
    ? { ...einLauf, label: t("tempo.run", { n: String((lauf ?? 0) + 1) }) }
    : { ...session, label: t("tempo.thisSession") };
  const vergleich: TempoReihe | null =
    vgl === "foil" ? foilReihe
      : vgl === "community" || vgl === "andere" ? comm?.reihe ?? null
      : vgl === "auto" && einLauf ? { a: session.a, label: t("tempo.thisSession") }
        : null;

  return (
    <div className="mt-4 rounded-xl border border-slate-800">
      <button className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm font-semibold text-slate-200 hover:bg-slate-900/60"
        aria-expanded={offen} onClick={umschalten}>
        <span>{t("tempo.title")}{einLauf ? ` · ${t("tempo.run", { n: String((lauf ?? 0) + 1) })}` : ""}</span>
        <span className={`text-slate-400 transition-transform ${offen ? "rotate-90" : ""}`} aria-hidden>›</span>
      </button>
      {offen && (
        <div className="space-y-2 border-t border-slate-800 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex flex-wrap items-center gap-2 text-sm text-slate-300">
              {t("tempo.compare")}
              <select className={SEL} value={vgl} onChange={(e) => {
                const v = e.target.value, m = v.startsWith("merk:") ? merkFoils.find((f) => `merk:${f.id}` === v) : null;
                if (m) { setAndere({ id: m.id, label: m.label }); setVgl("andere"); } else setVgl(v as typeof vgl);
              }}>
                {einLauf ? <option value="auto">{t("tempo.wholeSession")}</option> : <option value="auto">—</option>}
                {einLauf && <option value="keiner">—</option>}
                {eigene && foilId != null && <option value="foil">{t("tempo.sessionOthers", { foil: foilLabel ?? "" })}</option>}
                {foilId != null && <option value="community">{t("tempo.compareCommunity")}</option>}
                {andere && <option value="andere">{t("tempo.communityOnKurz", { foil: andere.label })}</option>}
                {merkFoils.filter((f) => f.id !== foilId && f.id !== andere?.id).map((f) => (
                  <option key={`m${f.id}`} value={`merk:${f.id}`}>★ {t("tempo.communityOnKurz", { foil: f.label })}</option>))}
              </select>
            </label>
            <TempoFoilSuche sport={sport} ohne={foilId} onWahl={(f) => { setAndere({ id: f.id, label: f.label }); setVgl("andere"); }} />
          </div>
          <TempoVerteilung breiteKmh={TEMPO_BREITE_KMH} haupt={haupt} vergleich={vergleich} />
          {vgl === "foil" && foilLeer && <p className="text-xs text-slate-400">{t("tempo.sessionOthersNone")}</p>}
          {(vgl === "community" || vgl === "andere") && comm?.zuWenig && (
            <p className="text-xs text-slate-400">{t("tempo.communityTooFew", { n: String(comm.zuWenig.n), m: String(comm.zuWenig.m) })}</p>
          )}
        </div>
      )}
    </div>
  );
}
