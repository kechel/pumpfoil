// Home › Stats › Tempo (Jan 24.11.2026, docs/TEMPO-VERTEILUNG.md): die eigene Tempo-Verteilung, gefiltert nach
// Zeitraum, Foil und Spot; Vergleich mit einem anderen eigenen Foil oder mit allen Fahrern auf dem gewaehlten Foil.
// 01.12.2026: Filter Sportart (Vorgabe die eigene Standard-Sportart) und Vergleich „Alle Fahrer auf …" mit jedem Foil, fuer
// das es genug Fahrer gibt (Suche, TempoFoilSuche).

import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { api, type TempoEigen, type TempoFoil } from "../lib/api";
import { PERIODS } from "../pages/Home";
import { TempoVerteilung } from "./TempoVerteilung";
import { TempoFoilSuche, useTempoMerk } from "./TempoFoilSuche";
import { sportLabel, standardSportart } from "../lib/sportClass";

const SEL = "min-w-0 max-w-[12rem] rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

export function TempoBereich() {
  const t = useT();
  const [sport, setSport] = useState(() => standardSportart());
  const [period, setPeriod] = useState("all");
  const [andere, setAndere] = useState<{ id: number; label: string } | null>(null);   // „Alle Fahrer auf …"
  const { foils: merkFoils } = useTempoMerk(sport);
  const [foilId, setFoilId] = useState<number | null>(null);
  const [spotId, setSpotId] = useState<number | null>(null);
  const [vgl, setVgl] = useState<string>("");          // "" | "foil:<id>" | "community" | "andere"
  const [d, setD] = useState<TempoEigen | null>(null);
  const [vd, setVd] = useState<{ a: number[]; label: string } | null>(null);
  const [vInfo, setVInfo] = useState<TempoFoil | null>(null);
  const [fehler, setFehler] = useState(false);

  useEffect(() => {
    setFehler(false);
    api.tempoEigen({ period, foilId, spotId, sport }).then(setD).catch(() => setFehler(true));
  }, [period, foilId, spotId, sport]);

  useEffect(() => {
    setVd(null); setVInfo(null);
    if (vgl.startsWith("foil:")) {
      const id = Number(vgl.slice(5));
      const label = d?.foils.find((f) => f.id === id)?.label ?? "";
      api.tempoEigen({ period, foilId: id, spotId, sport }).then((r) => setVd({ a: r.a, label })).catch(() => {});
    } else if (vgl === "community" && foilId != null) {
      api.tempoFoil(foilId, sport).then((r) => {
        setVInfo(r);
        if (r.genug && r.a) setVd({ a: r.a, label: t("tempo.community", { n: String(r.fahrer) }) });
      }).catch(() => {});
    } else if (vgl === "andere" && andere) {
      api.tempoFoil(andere.id, sport).then((r) => {
        setVInfo(r);
        if (r.genug && r.a) setVd({ a: r.a, label: t("tempo.communityOn", { foil: andere.label, n: String(r.fahrer) }) });
      }).catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vgl, period, spotId, foilId, sport, andere?.id, d?.foils.length]);

  // Vergleich mit dem gerade gewaehlten Foil selbst ergibt nichts -> zuruecksetzen
  useEffect(() => { if (vgl === `foil:${foilId}` || (vgl === "community" && foilId == null)) setVgl(""); }, [foilId, vgl]);

  const fLabel = foilId != null ? d?.foils.find((f) => f.id === foilId)?.label : null;
  const label = fLabel ?? t("tempo.mine");

  return (
    <div className="mt-8 space-y-3">
      <h2 className="text-xl font-bold">{t("tempo.title")}</h2>
      <p className="text-sm text-slate-400">{t("tempo.intro")}</p>
      <div className="flex flex-wrap items-center gap-2">
        {(d?.sportarten?.length ?? 0) > 1 && (
          <select className={SEL} value={sport} onChange={(e) => { setSport(e.target.value); setFoilId(null); setSpotId(null); setAndere(null); if (vgl === "andere") setVgl(""); }}
            aria-label={t("tempo.sport")}>
            {Array.from(new Set([sport, ...(d?.sportarten ?? [])])).map((s) => <option key={s} value={s}>{sportLabel(s, t)}</option>)}
          </select>
        )}
        <select className={SEL} value={period} onChange={(e) => setPeriod(e.target.value)} aria-label={t("tempo.period")}>
          {PERIODS.map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}
        </select>
        <select className={SEL} value={foilId ?? ""} onChange={(e) => setFoilId(e.target.value ? Number(e.target.value) : null)} aria-label={t("tempo.foil")}>
          <option value="">{t("tempo.allFoils")}</option>
          {d?.foils.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
        </select>
        <select className={SEL} value={spotId ?? ""} onChange={(e) => setSpotId(e.target.value ? Number(e.target.value) : null)} aria-label={t("tempo.spot")}>
          <option value="">{t("tempo.allSpots")}</option>
          {d?.spots.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
        </select>
      </div>
      {/* Vergleich in eigener Zeile, getrennt von den eigenen Filtern (Jan 01.12.2026) */}
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm text-slate-300">
          {t("tempo.compare")}
          <select className={SEL} value={vgl} onChange={(e) => {
            const v = e.target.value, m = v.startsWith("merk:") ? merkFoils.find((f) => `merk:${f.id}` === v) : null;
            if (m) { setAndere({ id: m.id, label: m.label }); setVgl("andere"); } else setVgl(v);
          }}>
            <option value="">—</option>
            {foilId != null && <option value="community">{t("tempo.compareCommunity")}</option>}
            {andere && <option value="andere">{t("tempo.communityOnKurz", { foil: andere.label })}</option>}
                {merkFoils.filter((f) => f.id !== foilId && f.id !== andere?.id).map((f) => (
                  <option key={`m${f.id}`} value={`merk:${f.id}`}>★ {t("tempo.communityOnKurz", { foil: f.label })}</option>))}
            {d?.foils.filter((f) => f.id !== foilId).map((f) => <option key={f.id} value={`foil:${f.id}`}>{f.label}</option>)}
          </select>
        </label>
        <TempoFoilSuche sport={sport} ohne={foilId} onWahl={(f) => { setAndere({ id: f.id, label: f.label }); setVgl("andere"); }} />
      </div>
      {fehler && <p className="text-sm text-red-700 dark:text-red-300">{t("tempo.error")}</p>}
      {d && (
        <TempoVerteilung breiteKmh={d.breite_kmh}
          haupt={{ a: d.a, g: d.g, g_basis: d.g_basis, label }}
          vergleich={vd} />
      )}
      {(vgl === "community" || vgl === "andere") && vInfo && !vInfo.genug && (
        <p className="text-xs text-slate-400">{t("tempo.communityTooFew", { n: String(vInfo.min_fahrer), m: String(vInfo.fahrer) })}</p>
      )}
      {d && d.unvollstaendig > 0 && <p className="text-xs text-slate-400">{t("tempo.incomplete", { n: String(d.unvollstaendig) })}</p>}
    </div>
  );
}
