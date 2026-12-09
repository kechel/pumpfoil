// Home › Stats › Tempo (Jan 24.11.2026, docs/TEMPO-VERTEILUNG.md): die eigene Tempo-Verteilung, gefiltert nach
// Zeitraum, Foil und Spot; Vergleich mit einem anderen eigenen Foil oder mit allen Fahrern auf dem gewaehlten Foil.
// 01.12.2026: Filter Sportart (Vorgabe die eigene Standard-Sportart) und Vergleich „Alle Fahrer auf …" mit jedem Foil, fuer
// das es genug Fahrer gibt (Suche, TempoFoilSuche). 04.12.2026: beliebig viele Vergleiche („+"), je eine Farbe.

import { useCallback, useEffect, useState } from "react";
import { useT } from "../i18n";
import { api, type TempoEigen, type TempoFoil } from "../lib/api";
import { PERIODS } from "../pages/Home";
import { TempoVerteilung, VGL_FARBEN, type TempoReihe } from "./TempoVerteilung";
import { TempoFoilSuche, useTempoMerk } from "./TempoFoilSuche";
import { sportLabel, standardSportart } from "../lib/sportClass";

const SEL = "min-w-0 max-w-[12rem] rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

type Slot = { id: number; farbe: string; vgl: string; andere: { id: number; label: string } | null };

/** Eine Vergleichszeile (Jan 04.12.2026: „mit einem + icon beliebig viele weitere foils hinzufuegen … jeweils in einer
 *  weiteren farbe"): Auswahl + Suche, holt ihre Reihe selbst und meldet sie nach oben. */
function VergleichZeile({ slot, sport, period, spotId, foilId, d, merkFoils, onAendern, onReihe, onEntfernen }: {
  slot: Slot; sport: string; period: string; spotId: number | null; foilId: number | null; d: TempoEigen | null;
  merkFoils: { id: number; label: string }[]; onAendern: (s: Slot) => void;
  onReihe: (id: number, r: TempoReihe | null) => void; onEntfernen?: () => void;
}) {
  const t = useT();
  const { vgl, andere } = slot;
  const fahrt = d?.art === "fahrt";
  const [vInfo, setVInfo] = useState<TempoFoil | null>(null);
  useEffect(() => {
    onReihe(slot.id, null); setVInfo(null);
    const setze = (a: number[], label: string) => onReihe(slot.id, { a, label, farbe: slot.farbe });
    if (vgl.startsWith("foil:")) {
      const id = Number(vgl.slice(5));
      const label = d?.foils.find((f) => f.id === id)?.label ?? "";
      api.tempoEigen({ period, foilId: id, spotId, sport }).then((r) => setze(r.a, label)).catch(() => {});
    } else if (vgl === "community" && foilId != null) {
      api.tempoFoil(foilId, sport).then((r) => {
        setVInfo(r);
        if (r.genug && r.a) setze(r.a, t("tempo.community", { n: String(r.fahrer) }));
      }).catch(() => {});
    } else if (vgl === "andere" && andere) {
      api.tempoFoil(andere.id, sport).then((r) => {
        setVInfo(r);
        if (r.genug && r.a) setze(r.a, t("tempo.communityOn", { foil: andere.label, n: String(r.fahrer) }));
      }).catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vgl, period, spotId, foilId, sport, andere?.id, d?.foils.length]);
  // Vergleich mit dem gerade gewaehlten Foil selbst ergibt nichts -> zuruecksetzen
  useEffect(() => { if (vgl === `foil:${foilId}` || (vgl === "community" && foilId == null)) onAendern({ ...slot, vgl: "" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [foilId, vgl]);
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-block h-0.5 w-4 shrink-0" style={{ background: slot.farbe }} aria-hidden />
        <select className={SEL} value={vgl} aria-label={t("tempo.compare")} onChange={(e) => {
          const v = e.target.value, m = v.startsWith("merk:") ? merkFoils.find((f) => `merk:${f.id}` === v) : null;
          onAendern(m ? { ...slot, andere: { id: m.id, label: m.label }, vgl: "andere" } : { ...slot, vgl: v });
        }}>
          <option value="">—</option>
          {/* Ganze Fahrt (09.12.2026): die Werte aller Fahrer sind On-Foil-Sekunden, also kein Vergleich damit. */}
          {foilId != null && !fahrt && <option value="community">{t("tempo.compareCommunity")}</option>}
          {andere && !fahrt && <option value="andere">{t("tempo.communityOnKurz", { foil: andere.label })}</option>}
          {!fahrt && merkFoils.filter((f) => f.id !== foilId && f.id !== andere?.id).map((f) => (
            <option key={`m${f.id}`} value={`merk:${f.id}`}>★ {t("tempo.communityOnKurz", { foil: f.label })}</option>))}
          {d?.foils.filter((f) => f.id !== foilId).map((f) => <option key={f.id} value={`foil:${f.id}`}>{f.label}</option>)}
        </select>
        {!fahrt && <TempoFoilSuche sport={sport} ohne={foilId} onWahl={(f) => onAendern({ ...slot, andere: { id: f.id, label: f.label }, vgl: "andere" })} />}
        {onEntfernen && <button type="button" onClick={onEntfernen} title={t("tempo.removeCompare")} aria-label={t("tempo.removeCompare")}
          className="rounded-lg border border-slate-700 px-2 py-1 text-sm leading-none text-slate-300 hover:bg-slate-800">×</button>}
      </div>
      {(vgl === "community" || vgl === "andere") && vInfo && !vInfo.genug && (
        <p className="text-xs text-slate-400">{t("tempo.communityTooFew", { n: String(vInfo.min_fahrer), m: String(vInfo.fahrer) })}</p>
      )}
    </>
  );
}

export function TempoBereich() {
  const t = useT();
  const [sport, setSport] = useState(() => standardSportart());
  const [period, setPeriod] = useState("all");
  const { foils: merkFoils } = useTempoMerk(sport);
  const [foilId, setFoilId] = useState<number | null>(null);
  const [spotId, setSpotId] = useState<number | null>(null);
  const [slots, setSlots] = useState<Slot[]>([{ id: 1, farbe: VGL_FARBEN[0], vgl: "", andere: null }]);
  const [reihen, setReihen] = useState<Record<number, TempoReihe | null>>({});
  const [d, setD] = useState<TempoEigen | null>(null);
  const [fehler, setFehler] = useState(false);

  useEffect(() => {
    setFehler(false);
    api.tempoEigen({ period, foilId, spotId, sport }).then(setD).catch(() => setFehler(true));
  }, [period, foilId, spotId, sport]);

  const aendern = (s: Slot) => setSlots((alt) => alt.map((x) => (x.id === s.id ? s : x)));
  const onReihe = useCallback((id: number, r: TempoReihe | null) => setReihen((alt) => ({ ...alt, [id]: r })), []);
  // Neue Zeile: naechste freie Farbe (Farbe folgt der Zeile, Entfernen faerbt die uebrigen nicht um)
  const dazu = () => setSlots((alt) => {
    const belegt = alt.map((x) => x.farbe);
    const i = Math.max(0, ...alt.map((x) => x.id)) + 1;
    const frei = VGL_FARBEN.find((f) => !belegt.includes(f)) ?? VGL_FARBEN[alt.length % VGL_FARBEN.length];
    return [...alt, { id: i, farbe: frei, vgl: "", andere: null }];
  });
  const weg = (id: number) => { setSlots((alt) => alt.filter((x) => x.id !== id)); setReihen((alt) => ({ ...alt, [id]: null })); };

  const fLabel = foilId != null ? d?.foils.find((f) => f.id === foilId)?.label : null;
  const label = fLabel ?? t("tempo.mine");
  const vergleiche = slots.map((s) => reihen[s.id]).filter((r): r is TempoReihe => !!r);

  return (
    <div className="mt-8 space-y-3">
      <h2 className="text-xl font-bold">{t("tempo.title")}</h2>
      <p className="text-sm text-slate-400">{t(d?.art === "fahrt" ? "tempo.introRide" : "tempo.intro")}</p>
      <div className="flex flex-wrap items-center gap-2">
        {(d?.sportarten?.length ?? 0) > 1 && (
          <select className={SEL} value={sport} onChange={(e) => {
            setSport(e.target.value); setFoilId(null); setSpotId(null);
            setSlots((alt) => alt.map((x) => (x.vgl === "andere" ? { ...x, vgl: "", andere: null } : { ...x, andere: null })));
          }} aria-label={t("tempo.sport")}>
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
      {/* Vergleiche in eigenen Zeilen, getrennt von den eigenen Filtern (Jan 01.12.2026); „+" fuer weitere (04.12.2026) */}
      <div className="space-y-2">
        <div className="flex items-start gap-2">
          <span className="pt-1 text-sm text-slate-300">{t("tempo.compare")}</span>
          <div className="min-w-0 flex-1 space-y-2">
            {slots.map((s) => (
              <VergleichZeile key={s.id} slot={s} sport={sport} period={period} spotId={spotId} foilId={foilId} d={d}
                merkFoils={merkFoils} onAendern={aendern} onReihe={onReihe} onEntfernen={slots.length > 1 ? () => weg(s.id) : undefined} />
            ))}
            <button type="button" onClick={dazu} title={t("tempo.addCompare")}
              className="flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-sm text-slate-200 hover:bg-slate-800">
              <span className="text-base leading-none" aria-hidden>+</span>{t("tempo.addCompare")}</button>
          </div>
        </div>
      </div>
      {fehler && <p className="text-sm text-red-700 dark:text-red-300">{t("tempo.error")}</p>}
      {d && (
        <TempoVerteilung breiteKmh={d.breite_kmh}
          haupt={{ a: d.a, g: d.g, g_basis: d.g_basis, label }}
          vergleiche={vergleiche} />
      )}
      {d && d.unvollstaendig > 0 && <p className="text-xs text-slate-400">{t("tempo.incomplete", { n: String(d.unvollstaendig) })}</p>}
    </div>
  );
}
