import { laufNr, zeitfolge } from "../lib/laufArt";
import { useEffect, useMemo, useRef, useState } from "react";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { fmtDate } from "../lib/time";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, BoardAttitude, SessionSummary } from "../lib/api";
import { Card } from "../components/ui";
import { CompareIcon, CloseIcon, FoilIcon, VideoIcon, WatchIcon } from "../components/Icons";
import { geraeteText } from "../lib/deviceLabel";
import { computeFoilPowerAtSpeed, DEFAULT_RIDER, riderWeightFor } from "../lib/foilPhysics";
import { useCompare, removeCompare, clearCompare, mergeableIds, CompareRef, refKey, setCompare } from "../lib/compare";
import { CompareMap, CompareMapItem } from "../components/CompareMap";
import { CompareHrStrips, HrStripItem } from "../components/CompareHrStrips";
import { invalidateSessionListCache } from "./Sessions";
import { fedGet } from "../federation/fed";
import { setLastSession } from "../lib/lastSession";
import { usePumpFmt } from "../lib/pumpRate";
import { useT } from "../i18n";
import { KorrekturUmschalter, LAUF_GRUPPE, LAUF_HOVER, LaufLegende, LaufPhasenZeilen, PhasenKopf } from "../components/TechnikTabelle";
import { maxVon, minVon } from "../lib/minmax";

// Farben zur Zuordnung Wert -> markiertes Element (Legende oben + Punkt je Wert).
const COLORS = ["#2dd4bf", "#f59e0b", "#a78bfa", "#f472b6"];
// Eigene, größere Palette für die Einfärbung je Fahrer.
const RIDER_COLORS = ["#2dd4bf", "#f59e0b", "#a78bfa", "#f472b6", "#60a5fa", "#34d399", "#fbbf24", "#fb7185", "#22d3ee", "#c084fc"];

function fmtMMSS(s: number) {
  const total = Math.round(s);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const ss = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(ss)}` : `${m}:${pad(ss)}`;
}

// `weight` ist das EIGENE Profilgewicht — es gilt nur fuer die eigenen Sessions im Korb. Jede
// Session bringt das Gewicht ihres Fahrers mit (`owner_weight_kg`); genau darum geht es hier, denn
// der Vergleich ist fuer mehrere Fahrer gebaut. Bis 27.08. wurde der ganze Korb mit dem Gewicht
// des Betrachters gerechnet — ein 70-kg-Fahrer erschien damit neben einem 95-kg-Fahrer staerker,
// als er ist, und zwar auf genau der Seite, die zum Vergleichen da ist.
function powerOf(session: SessionSummary | null, avgMps: number | null | undefined, pumpHz: number | null | undefined, weight: number | null): number | null {
  const fo = session?.foil;
  const dims = fo?.span_cm && fo?.area_cm2 && fo?.thickness_mm
    ? { span_cm: fo.span_cm, area_cm2: fo.area_cm2, thickness_mm: fo.thickness_mm } : null;
  if (!dims || !avgMps || avgMps <= 0) return null;
  const rider = { riderWeight: riderWeightFor(session, weight), equipmentWeight: DEFAULT_RIDER.equipmentWeight };
  const pump = pumpHz && pumpHz > 0 ? { heaveAmp_cm: 12, pumpFreq_hz: pumpHz, recoveryLoss_pct: 35 } : undefined;
  const r = computeFoilPowerAtSpeed(dims, avgMps * 3.6, { rider, pump });
  return Math.round(r.dragPower + (pump ? r.inertiaPower : 50));
}

// Bestwert je Segment-Kennzahl über alle Läufe einer Session.
function bestSeg(segs: any[], getter: (s: any) => number | null | undefined, better: (x: number, y: number) => boolean): number | null {
  let bv: number | null = null;
  segs.forEach((s) => { const v = getter(s); if (v != null && (bv === null || better(v, bv))) bv = v; });
  return bv;
}

type Stats = Record<string, number | null>;

function statsFor(it: Item, win: "1" | "3" | "5", weight: number | null): Stats {
  const a = it.session?.analysis;
  const m = a?.metrics;
  const segs: any[] = a?.segments ?? [];
  if (it.seg) {
    const s = it.seg;
    return {
      foilingKm: s.distance_m != null ? s.distance_m / 1000 : null,
      foilingTimeS: s.duration_s ?? null,
      runs: null,
      avgKmh: s.avg_speed_mps != null ? s.avg_speed_mps * 3.6 : null,
      powerW: powerOf(it.session, s.avg_speed_mps, s.avg_pump_hz, weight),
      maxKmh: (s[`max_${win}s`] ?? s.max_speed_mps) != null ? (s[`max_${win}s`] ?? s.max_speed_mps) * 3.6 : null,
      minKmh: (s[`min_${win}s`] ?? s.min_speed_mps) != null ? (s[`min_${win}s`] ?? s.min_speed_mps) * 3.6 : null,
      maxGlide: s.longest_glide_s ?? null,
      pumps: s.pumps ?? null,
      avgPump: s.avg_pump_hz ?? null,
      distPerPump: s.pumps ? s.distance_m / s.pumps : null,
      avgHr: null,
      maxHr: null,
      longestRunS: s.duration_s ?? null,
      farthestRunM: s.distance_m ?? null,
    };
  }
  const maxV = bestSeg(segs, (s) => s[`max_${win}s`], (x, y) => x > y);
  const minV = bestSeg(segs, (s) => s[`min_${win}s`], (x, y) => x < y);
  return {
    foilingKm: a?.foiling_distance_m != null ? a.foiling_distance_m / 1000 : null,
    foilingTimeS: a?.foiling_time_s ?? null,
    runs: segs.length || null,
    avgKmh: m?.avg_speed_mps != null ? m.avg_speed_mps * 3.6 : null,
    powerW: powerOf(it.session, m?.avg_speed_mps, m?.avg_pump_hz, weight),
    maxKmh: maxV != null ? maxV * 3.6 : null,
    minKmh: minV != null ? minV * 3.6 : null,
    maxGlide: bestSeg(segs, (s) => s.longest_glide_s, (x, y) => x > y),
    pumps: a?.pump_count ?? null,
    avgPump: m?.avg_pump_hz ?? null,
    distPerPump: a?.pump_count && a?.foiling_distance_m != null ? a.foiling_distance_m / a.pump_count : null,
    avgHr: m?.avg_hr ?? null,
    maxHr: m?.max_hr ?? null,
    longestRunS: bestSeg(segs, (s) => s.duration_s, (x, y) => x > y),
    farthestRunM: bestSeg(segs, (s) => s.distance_m, (x, y) => x > y),
  };
}

// Schluessel im Lade-Speicher: dieselbe Session kann zweimal drin sein — einmal wie gespeichert,
// einmal nach den Brett-Regeln (`modell: "neu"`, Admin-Vorschau).
const ladeKey = (r: CompareRef) => (r.fed ? `fed:${r.fed}` : r.modell ? `${r.sessionId}:${r.modell}` : String(r.sessionId));
// Link zur Session: Partner-Sessions (Federation, Baustein 5b) auf ihre Federation-Seite
const sessionLink = (r: CompareRef) => (r.fed ? `/federation/session/${encodeURIComponent(r.fed)}` : `/sessions/${r.sessionId}`);

interface Item {
  ref: CompareRef;
  session: SessionSummary | null;
  seg: any | null;
  color: string;
  rider: string | null;
  riderColor: string;
}

// Alt gegen neu derselben Session: der Name traegt das Modell, sonst sind beide nicht zu unterscheiden
// (und bekaemen dieselbe Fahrer-Farbe). Admin-Vorschau, daher bewusst nicht uebersetzt.
function riderName(r: CompareRef, s: SessionSummary | null, hatNeu: Set<number>): string {
  const n = s?.owner_name ?? "?";
  if (r.modell === "neu") return `${n} · Brett-Regeln neu`;
  if (r.modell === "pg") return `${n} · Pump/Gleit neu`;
  if (r.modell?.startsWith("v3:")) return `${n} · Modell ${r.modell.slice(3)}`;
  return hatNeu.has(r.sessionId) ? `${n} · bisher` : n;
}

export default function Compare() {
  const t = useT();
  const pf = usePumpFmt();   // Pump-Kadenz-Einheit (Hz | /min) aus dem Profil
  const refs = useCompare();
  const hatNeu = useMemo(() => new Set(refs.filter((r) => !!r.modell).map((r) => r.sessionId)), [refs]);
  // Admin-Vorschau per Link (23.10.2026): /vergleich?s=16666,13909&v3=r5[&alt=live] stellt je Session „bisher"
  // (gespeichert, oder mit `alt` frisch gerechnet) neben das Kandidatenmodell.
  const [suche] = useSearchParams();
  useEffect(() => {
    const v3 = suche.get("v3"), ids = (suche.get("s") || "").split(",").map(Number).filter((n) => n > 0);
    // /vergleich?s=<ids>&pg=1: je Session bisher gegen die Pump-/Gleit-Erkennung pg-1 (Admin, ?pumpgleit=1)
    if (suche.get("pg") === "1" && ids.length) {
      setCompare(ids.flatMap((id) => [{ sessionId: id, runIdx: null }, { sessionId: id, runIdx: null, modell: "pg" as const }]));
      return;
    }
    if (!v3 || !ids.length || !/^[a-z0-9_]{1,40}$/.test(v3)) return;
    const alt = suche.get("alt");
    setCompare(ids.flatMap((id) => [
      { sessionId: id, runIdx: null, ...(alt && /^[a-z0-9_]{1,40}$/.test(alt) ? { modell: `v3:${alt}` as const } : {}) },
      { sessionId: id, runIdx: null, modell: `v3:${v3}` as const },
    ]));
  }, [suche]);
  const nav = useNavigate();
  const [merging, setMerging] = useState(false);
  const [mergeErr, setMergeErr] = useState<string | null>(null);
  const [sessions, setSessions] = useState<Record<string, SessionSummary | null>>({});
  const unterwegs = useRef(new Set<string>());   // Lade-Schluessel, deren Anfrage noch laeuft
  const mergeIdsBase = mergeableIds(refs);
  // Zusätzlich zum Client-Check (ganze Sessions, eigene, gleiches Datum): nur DERSELBEN Uhr.
  // Die Sessions sind hier voll geladen (device_label). Bei bekannt-verschiedenen Uhren gar
  // kein Merge-Angebot (Server lehnt sonst mit „verschiedene Uhren“ ab). null = unbekannt -> zulassen.
  const canMergeIds = useMemo(() => {
    if (!mergeIdsBase) return null;
    const labels = mergeIdsBase.map((id) => sessions[id]?.device_label).filter((l): l is string => !!l);
    if (labels.length >= 2 && new Set(labels).size > 1) return null;
    return mergeIdsBase;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mergeIdsBase?.join(","), sessions]);
  async function doMerge() {
    if (!canMergeIds) return;
    setMerging(true); setMergeErr(null);
    try {
      const r = await api.mergeSessions(canMergeIds);
      await invalidateSessionListCache(); clearCompare(); setLastSession(r.id);
      // War eine der Quellen per Link geteilt, sagt es die Detailansicht einmal — der Link ist
      // mit der Quelle weg. Ueber den Navigations-Zustand, damit der Hinweis genau einmal
      // erscheint: ein Neuladen der Seite bringt ihn nicht zurueck.
      nav(`/sessions/${r.id}`, r.geteilte_links ? { state: { geteilteLinks: r.geteilte_links } } : undefined);
    }
    catch (e) {
      const raw = e instanceof Error ? e.message : String(e);
      const m = raw.match(/\{"detail":"(.*?)"\}/);
      setMergeErr(m ? m[1] : raw);
      setMerging(false);
    }
  }
  const [weight, setWeight] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [win, setWin] = useState<"1" | "3" | "5">("3");

  useEffect(() => {
    api.getSettings().then((s) => {
      const w = Number(s.weight_kg);
      setWeight(Number.isFinite(w) && w > 0 ? w : DEFAULT_RIDER.riderWeight);
    }).catch(() => setWeight(DEFAULT_RIDER.riderWeight));
  }, []);

  // Alle referenzierten Sessions laden (dedupliziert; fehlende -> null).
  useEffect(() => {
    const missing = Array.from(new Map(refs.map((r) => [ladeKey(r), r] as const)).entries())
      .filter(([k]) => !(k in sessions) && !unterwegs.current.has(k));
    if (!missing.length) return;
    missing.forEach(([k]) => unterwegs.current.add(k));   // sonst holt jeder Eingang die anderen erneut
    setLoading(true);
    // Jede Session eintragen, sobald sie da ist: die Brett-Regeln-Vorschau rechnet ~10 s, die
    // gespeicherte Fassung daneben soll nicht so lange auf „–" stehen.
    Promise.all(missing.map(([k, r]) =>
      (r.fed ? fedGet<SessionSummary>(`/api/fed/vergleich/${encodeURIComponent(r.fed)}`)
        : r.modell === "neu" ? api.sessionBrettNeu(r.sessionId)
        : r.modell === "pg" ? api.sessionPumpgleit(r.sessionId)
        : r.modell?.startsWith("v3:") ? api.sessionV3(r.sessionId, r.modell.slice(3)) : api.session(r.sessionId))
        .catch(() => null)
        .then((s) => { unterwegs.current.delete(k); setSessions((prev) => ({ ...prev, [k]: s })); }),
    )).finally(() => setLoading(unterwegs.current.size > 0));
  }, [refs, sessions]);

  // Farbe je Fahrer (gleicher Fahrer -> gleiche Farbe, auch über mehrere Sessions).
  const riderColor = useMemo(() => {
    const map = new Map<string, string>();
    let n = 0;
    for (const r of refs) {
      const name = riderName(r, sessions[ladeKey(r)] ?? null, hatNeu);
      if (!map.has(name)) map.set(name, RIDER_COLORS[n++ % RIDER_COLORS.length]);
    }
    return map;
  }, [refs, sessions, hatNeu]);

  const items: Item[] = useMemo(() => refs.map((r, i) => {
    const session = sessions[ladeKey(r)] ?? null;
    const seg = r.runIdx != null ? (session?.analysis?.segments?.[r.runIdx] ?? null) : null;
    const rider = session ? riderName(r, session, hatNeu) : null;
    return { ref: r, session, seg, color: COLORS[i % COLORS.length], rider, riderColor: riderColor.get(rider ?? "?") ?? COLORS[i % COLORS.length] };
  }), [refs, sessions, riderColor, hatNeu]);

  // Items mit geladener Session + Track für die Karte.
  const mapItems: CompareMapItem[] = useMemo(() =>
    items.filter((it) => it.session?.analysis?.track_geojson)
      .map((it) => ({ key: refKey(it.ref), session: it.session!, runIdx: it.ref.runIdx, color: it.color, riderColor: it.riderColor, rider: it.rider })),
    [items]);

  const itemStats = useMemo(() => items.map((it) => statsFor(it, win, weight)), [items, win, weight]);

  // Puls-Streifen: dieselben Eintraege, aber nur Beschriftung + Lauf-Bezug. Ist ein EINZELNER Lauf
  // im Korb, zeigt der Streifen auch nur diesen (Jan) — sonst alle Laeufe der Session.
  const hrItems: HrStripItem[] = useMemo(() => items.map((it) => ({
    key: refKey(it.ref),
    label: it.rider ?? (it.session?.started_at ? fmtDate(it.session.started_at, it.session.tz, { day: "2-digit", month: "short" }) : `#${it.ref.sessionId}`),
    session: it.session,
    runIdx: it.ref.runIdx,
  })), [items]);

  function itemLabel(it: Item): string {
    const date = it.session?.started_at
      ? fmtDate(it.session.started_at, it.session.tz, { day: "2-digit", month: "short", year: "2-digit" })
      : `#${it.ref.sessionId}`;
    if (it.ref.runIdx != null) return `${t("compare.run", { n: laufNr(it.session?.analysis?.segments, it.ref.runIdx) })} · ${date}`;
    return date;
  }

  function foilLabel(it: Item): string | null {
    const fo = it.session?.foil;
    if (!fo) return null;
    return [fo.brand, fo.model, fo.size].filter(Boolean).join(" ").trim() || null;
  }

  const metrics: { key: string; label: string; unit?: string; dir?: "max" | "min"; fmt: (v: number) => string }[] = [
    { key: "foilingKm", label: t("stat.foiling"), unit: "km", dir: "max", fmt: (v) => v.toFixed(2) },
    { key: "foilingTimeS", label: t("stat.foilingTime"), unit: "min:s", dir: "max", fmt: fmtMMSS },
    { key: "runs", label: t("stat.runs"), dir: "max", fmt: (v) => String(v) },
    { key: "avgKmh", label: t("sd.avgSpeed"), unit: "km/h", dir: "max", fmt: (v) => v.toFixed(1) },
    { key: "powerW", label: t("power.title"), unit: "W", fmt: (v) => String(Math.round(v)) },
    { key: "maxKmh", label: t("sd.maxSpeed", { win }), unit: "km/h", dir: "max", fmt: (v) => v.toFixed(1) },
    { key: "minKmh", label: t("sd.minSpeed", { win }), unit: "km/h", fmt: (v) => v.toFixed(1) },
    { key: "maxGlide", label: t("sd.maxGlide"), unit: "s", dir: "max", fmt: (v) => v.toFixed(1) },
    { key: "pumps", label: t("stat.pumps"), fmt: (v) => String(v) },
    { key: "avgPump", label: t("sd.avgPump"), unit: pf.suffix, fmt: (v) => pf.value(v) },
    { key: "distPerPump", label: t("sd.avgDistPerPump"), unit: "m/Pump", dir: "max", fmt: (v) => v.toFixed(1) },
    { key: "avgHr", label: t("sd.avgHr"), unit: "bpm", fmt: (v) => String(Math.round(v)) },
    { key: "maxHr", label: t("sd.maxHr"), unit: "bpm", fmt: (v) => String(Math.round(v)) },
    { key: "longestRunS", label: t("rec.longestRun"), unit: "min:s", dir: "max", fmt: fmtMMSS },
    { key: "farthestRunM", label: t("rec.farthestRun"), unit: "m", dir: "max", fmt: (v) => String(Math.round(v)) },
  ];

  const empty = refs.length === 0;
  // Media mit dem Vergleich (Jan 25.11.2026): die erste eigene Session ist Hauptfahrer (Media gibt es nur fuer eigene),
  // bis zu drei weitere Eintraege fahren mit. Vorschau-Modelle (Admin) bleiben draussen.
  const mediaLink = (() => {
    const echt = items.filter((it) => !it.ref.modell && it.session);
    const haupt = echt.find((it) => it.session?.owned === true);
    if (!haupt) return null;
    const mit = echt.filter((it) => it !== haupt).slice(0, 3).map((it) => `${it.ref.sessionId}:${it.ref.runIdx ?? "s"}`);
    if (!mit.length) return null;
    const q = new URLSearchParams();
    if (haupt.ref.runIdx != null) q.set("lauf", String(haupt.ref.runIdx));
    q.set("mit", mit.join(","));
    return `/sessions/${haupt.ref.sessionId}/media?${q.toString()}`;
  })();

  return (
    <div className="mx-auto max-w-5xl">
      <div className="mb-4 flex items-center gap-2">
        <ZurueckPfeil fallback="/sessions" />
        <h2 className="flex items-center gap-2 text-xl font-bold">
          <CompareIcon className="h-6 w-6 text-brand-400" /> {t("compare.title")}
        </h2>
        {!empty && (
          <>
            <span className="text-sm text-slate-400">{t("compare.subtitle", { n: refs.length })}</span>
            {mediaLink && (
              <Link to={mediaLink} title={t("media.title")}
                className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-semibold text-slate-200 hover:bg-slate-700">
                <VideoIcon className="h-4 w-4" /> {t("media.button")}
              </Link>
            )}
            <button onClick={clearCompare} className={`${mediaLink ? "" : "ml-auto "} rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400`}>
              {t("compare.clear")}
            </button>
          </>
        )}
      </div>

      {canMergeIds && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-brand-500/40 bg-brand-500/10 px-4 py-3 text-sm">
          <span className="text-slate-200">{t("merge.compareHint")}</span>
          {mergeErr && <span className="w-full text-xs text-rose-400 sm:w-auto">{mergeErr}</span>}
          <button onClick={doMerge} disabled={merging}
            className="ml-auto rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50">
            {merging ? "…" : t("merge.action")}
          </button>
        </div>
      )}

      {empty ? (
        <Card className="p-6 text-center text-sm text-slate-300">{t("compare.empty")}</Card>
      ) : (
        <>
          {/* Legende: welcher Punkt/welche Farbe gehört zu welcher Markierung. */}
          <div className="mb-4 flex flex-wrap gap-2">
            {items.map((it) => (
              <div key={refKey(it.ref)} className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/60 px-2.5 py-1.5">
                <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: it.color }} />
                <Link to={sessionLink(it.ref)} className="text-sm text-slate-200 hover:text-brand-600 dark:hover:text-brand-300">
                  {it.rider && <span className="pf-name font-semibold text-slate-100">{it.rider} · </span>}
                  <span>{itemLabel(it)}</span>
                  {foilLabel(it) && <span className="ml-1.5 inline-flex items-center gap-1 text-xs text-slate-400"><FoilIcon className="h-3.5 w-3.5" />{foilLabel(it)}</span>}
                  {/* „Handy am Brett" nur wenn es zutrifft — im Vergleich ist genau das der
                      Unterschied zwischen zwei Aufnahmen derselben Fahrt (Jan, 22.09.).
                      Hervorgehoben wie in Liste und Detailansicht. */}
                  {it.session?.placement === "board" && (
                    <span className="ml-1.5 inline-flex items-center gap-1 rounded bg-brand-500/20 px-1.5 py-0.5 text-xs font-semibold text-brand-700 dark:text-brand-300">
                      <WatchIcon className="h-3.5 w-3.5" />
                      {geraeteText(it.session.device_label, it.session.placement, t)}
                    </span>
                  )}
                  {it.session === null && !loading && <span className="ml-1 text-xs text-slate-500">{t("compare.gone")}</span>}
                </Link>
                <button onClick={() => removeCompare(it.ref)} title={t("compare.remove")}
                  className="text-slate-400 hover:text-rose-300">
                  <CloseIcon className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>

          <div className="mb-4 flex items-center gap-2">
            <span className="text-xs text-slate-400">{t("sd.smoothing")}</span>
            {(["1", "3", "5"] as const).map((w) => (
              <button key={w} onClick={() => setWin(w)}
                className={`rounded-lg px-2.5 py-1 text-xs ${win === w ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200"}`}>
                {w}s
              </button>
            ))}
            {loading && <span className="ml-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-slate-700 border-t-brand-400" />}
          </div>

          {/* Gemeinsame Karte aller verglichenen Sessions/Läufe. */}
          {mapItems.length > 0 && <CompareMap items={mapItems} win={win} weight={weight} />}

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
            {metrics.map((mt) => {
              const vals = itemStats.map((st) => st[mt.key]);
              // Bestwert(e) bestimmen (nur bei dir + mind. 2 vergleichbaren Werten).
              let bestVal: number | null = null;
              const nums = vals.filter((v): v is number => v != null);
              if (mt.dir && nums.length >= 2) {
                bestVal = mt.dir === "max" ? maxVon(nums) : minVon(nums);
              }
              return (
                <Card key={mt.key} className="p-2">
                  <div className="mb-1.5 text-[10px] uppercase leading-tight tracking-wide text-slate-300">{mt.label}</div>
                  <div className="flex flex-col gap-1">
                    {items.map((it, i) => {
                      const v = vals[i];
                      const isBest = bestVal != null && v != null && v === bestVal;
                      return (
                        <div key={refKey(it.ref)} className="flex items-baseline gap-1.5 leading-none">
                          <span className="inline-block h-2 w-2 shrink-0 self-center rounded-full" style={{ backgroundColor: it.color }} />
                          <span className={`tabular-nums ${isBest ? "text-base font-bold text-brand-400" : "text-sm font-semibold text-slate-100"}`}>
                            {v == null ? "–" : mt.fmt(v)}
                          </span>
                          {mt.unit && v != null && <span className="text-[10px] text-slate-400">{mt.unit}</span>}
                        </div>
                      );
                    })}
                  </div>
                </Card>
              );
            })}
          </div>

          {/* Tabelle aller Einzelläufe aller verglichenen Sessions (mit Fahrer). */}
          {/* Puls-Streifen je Lauf — direkt ueber der Lauf-Tabelle, weil beide dieselben Laeufe
              zeigen: oben der Verlauf, darunter die Zahlen. */}
          <CompareHrStrips items={hrItems} />
          <AllRunsTable items={items} win={win} weight={weight} />
          <BrettLageTabelle items={items} />
        </>
      )}
    </div>
  );
}

// Flache Tabelle: jeder Foiling-Lauf jeder verglichenen Session als eigene Zeile.
function AllRunsTable({ items, win, weight }: { items: Item[]; win: "1" | "3" | "5"; weight: number | null }) {
  const t = useT();
  const pf = usePumpFmt();
  const rows = useMemo(() => {
    const out: { color: string; rider: string | null; date: string; runNo: string; sessionId: number; runIdx: number; seg: any; session: SessionSummary }[] = [];
    for (const it of items) {
      const session = it.session;
      if (!session?.analysis?.segments?.length) continue;
      const date = session.started_at ? fmtDate(session.started_at, session.tz, { day: "2-digit", month: "short", year: "2-digit" }) : `#${it.ref.sessionId}`;
      const idxs = it.ref.runIdx != null ? [it.ref.runIdx] : zeitfolge(session.analysis.segments);
      for (const ri of idxs) {
        const seg = session.analysis.segments[ri];
        if (seg) out.push({ color: it.color, rider: it.rider, date, runNo: laufNr(session.analysis.segments, ri), sessionId: it.ref.sessionId, runIdx: ri, seg, session });
      }
    }
    return out;
  }, [items]);

  if (!rows.length) return null;
  const hasPump = rows.some((r) => r.seg.avg_pump_hz != null && (r.seg.pumps ?? 0) > 0);
  const showPower = rows.some((r) => powerOf(r.session, r.seg.avg_speed_mps, r.seg.avg_pump_hz, weight) != null);
  // Kadenz-Zellen ohne Einheit — die steht in der Spaltenüberschrift (Hz bzw. /min).
  const hz = (v: number | null | undefined) => (v != null ? pf.value(v) : "–");
  const spd = (s: any, kind: "avg" | "max" | "min") => {
    const v = s[`${kind}_${win}s`] ?? (kind === "avg" ? s.avg_speed_mps : kind === "max" ? s.max_speed_mps : s.min_speed_mps);
    return v != null ? (v * 3.6).toFixed(1) : "–";
  };
  // Bestwerte über alle Zeilen für dezente Hervorhebung.
  const bestDist = maxVon(rows.map((r) => r.seg.distance_m ?? 0));

  return (
    <div className="mt-8">
      <div className="mb-3 flex items-center gap-2">
        <h3 className="text-sm font-semibold text-slate-200">{t("compare.runsTitle", { count: rows.length })}</h3>
        <span className="ml-auto text-xs text-slate-400">{t("sd.smoothToggle", { win })}</span>
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[900px] text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
              <th className="px-3 py-2 font-medium">{t("compare.colRider")}</th>
              <th className="px-3 py-2 font-medium">{t("compare.colSession")}</th>
              <th className="px-3 py-2 font-medium">{t("sd.run")}</th>
              <th className="px-3 py-2 font-medium">{t("sd.colDistance")}</th>
              <th className="px-3 py-2 font-medium">{t("sd.colDuration")}</th>
              <th className="px-3 py-2 font-medium">{t("sd.colAvg")}</th>
              <th className="px-3 py-2 font-medium">{t("sd.colMax", { win })}</th>
              <th className="px-3 py-2 font-medium">{t("sd.colMin", { win })}</th>
              {showPower && <th className="px-3 py-2 font-medium">{t("sd.colPower")}</th>}
              <th className="px-3 py-2 font-medium">{t("sd.colPumps")}</th>
              {hasPump && <th className="px-3 py-2 font-medium">{t("sd.colDistPerPump")}</th>}
              {hasPump && <th className="px-3 py-2 font-medium">{t("sd.colAvgPump", { unit: pf.suffix })}</th>}
              <th className="px-3 py-2 font-medium">{t("sd.colGlide")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const best = (r.seg.distance_m ?? 0) === bestDist && bestDist > 0;
              const power = showPower ? powerOf(r.session, r.seg.avg_speed_mps, r.seg.avg_pump_hz, weight) : null;
              return (
                <tr key={`${r.sessionId}:${r.runIdx}:${r.rider}`} className={`border-b border-slate-800/50 hover:bg-slate-800/50 ${best ? "bg-brand-500/5" : ""}`}>
                  <td className="px-3 py-2">
                    <span className="flex items-center gap-2">
                      <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: r.color }} />
                      <span className="truncate text-slate-100">{r.rider ?? "—"}</span>
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <Link to={`${sessionLink(r)}?run=${r.runIdx}`} className="text-slate-300 hover:text-brand-600 dark:hover:text-brand-300">{r.date}</Link>
                  </td>
                  <td className="px-3 py-2 tabular-nums">{r.runNo}</td>
                  <td className="px-3 py-2 tabular-nums">{Math.round(r.seg.distance_m)} m</td>
                  <td className="px-3 py-2 tabular-nums">{fmtMMSS(r.seg.duration_s)}</td>
                  <td className="px-3 py-2 tabular-nums">{r.seg.avg_speed_mps != null ? (r.seg.avg_speed_mps * 3.6).toFixed(1) : "–"}</td>
                  <td className="px-3 py-2 tabular-nums">{spd(r.seg, "max")}</td>
                  <td className="px-3 py-2 tabular-nums">{spd(r.seg, "min")}</td>
                  {showPower && <td className="px-3 py-2 tabular-nums text-brand-400">{power != null ? `${power} W` : "–"}</td>}
                  <td className="px-3 py-2 tabular-nums">{r.seg.pumps ?? "–"}</td>
                  {hasPump && <td className="px-3 py-2 tabular-nums">{r.seg.pumps ? `${(r.seg.distance_m / r.seg.pumps).toFixed(1)} m` : "–"}</td>}
                  {hasPump && <td className="px-3 py-2 tabular-nums">{hz(r.seg.avg_pump_hz)}</td>}
                  <td className="px-3 py-2 tabular-nums">{r.seg.longest_glide_s != null ? `${r.seg.longest_glide_s.toFixed(1)} s` : "–"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

// LAGE JE LAUF fuer alle Sessions im Korb mit „Handy am Brett" — dieselbe Tabelle wie in „Meine
// laengsten Laeufe" (Jan, 13.10.2026: „im ganz normalen compare sessions View moechte ich dann auch
// die gesamte phone on board vergleiche haben … wenn ich sessions von anderen vorher markiert habe").
// Ein einzelner Lauf im Korb -> nur dieser, eine ganze Session -> alle ihre Laeufe.
type LageZeile = NonNullable<BoardAttitude["laeufe"]>[number];
type BrettSort = "dauer" | "strecke" | "pitch" | "roll" | "yaw" | "pitchHz" | "hub";
interface BrettLauf { key: string; it: Item; ri: number; seg: any }

function BrettLageTabelle({ items }: { items: Item[] }) {
  const t = useT();
  const [lage, setLage] = useState<Record<number, LageZeile[]>>({});
  const unterwegs = useRef(new Set<number>());
  const [korr, setKorr] = useState(true);
  const [sortKey, setSortKey] = useState<BrettSort | null>(null);
  const [sortAuf, setSortAuf] = useState(false);
  const brett = items.filter((it) => it.session?.placement === "board");

  useEffect(() => {
    brett.map((it) => it.ref.sessionId)
      .filter((id, i, a) => a.indexOf(id) === i && !(id in lage) && !unterwegs.current.has(id))
      .forEach((id) => {
        unterwegs.current.add(id);
        api.boardAttitude(id, { nurLaeufe: true })
          .then((a) => setLage((alt) => ({ ...alt, [id]: a.laeufe ?? [] })))
          .catch(() => setLage((alt) => ({ ...alt, [id]: [] })))
          .finally(() => unterwegs.current.delete(id));
      });
  }, [items]); // eslint-disable-line react-hooks/exhaustive-deps

  const laeufe: BrettLauf[] = brett.flatMap((it) => {
    const segs: any[] = it.session?.analysis?.segments ?? [];
    const idx = it.ref.runIdx != null ? [it.ref.runIdx] : segs.map((_, i) => i);
    return idx.filter((ri) => segs[ri]).map((ri) => ({ key: `${refKey(it.ref)}-${ri}`, it, ri, seg: segs[ri] }));
  });
  if (!laeufe.length) return null;

  const lageVon = (l: BrettLauf) => {
    const k = lage[l.it.ref.sessionId]?.find((x) => x.lauf === l.ri);
    return k?.ok ? k : undefined;
  };
  // Sortiert nach der Zahl, die oben in der Zelle steht (wie in „Meine laengsten Laeufe").
  const wert = (l: BrettLauf, k: BrettSort): number | null => {
    const x = lageVon(l);
    const mit = x?.technik?.teil !== "ganz" ? x?.technik?.mit : null;
    switch (k) {
      case "dauer": return l.seg.duration_s ?? null;
      case "strecke": return l.seg.distance_m ?? null;
      case "pitch": return mit?.pump_nicken_deg ?? x?.pitch_amplitude_deg ?? null;
      case "roll": return mit?.pump_rollen_deg ?? x?.roll_amplitude_deg ?? null;
      case "yaw": return x?.gier_rms_deg_s ?? null;
      case "pitchHz": return mit?.takt_hz ?? x?.pitch_hz ?? null;
      case "hub": return mit?.hub_cm ?? x?.hub_pp_cm ?? null;
    }
  };
  const k0 = sortKey;
  const zeilen = k0 == null ? laeufe : [...laeufe].sort((a, b) => {
    const va = wert(a, k0), vb = wert(b, k0);
    if (va == null || vb == null) return va == null ? (vb == null ? 0 : 1) : -1;
    return sortAuf ? va - vb : vb - va;
  });
  // Erster Klick: groesster Wert zuerst, zweiter dreht um, dritter zurueck zur Korb-Reihenfolge.
  const sortieren = (k: BrettSort) => {
    if (k !== sortKey) { setSortKey(k); setSortAuf(false); }
    else if (!sortAuf) setSortAuf(true);
    else { setSortKey(null); setSortAuf(false); }
  };
  const kopf = (k: BrettSort | null, inhalt: React.ReactNode, rechts = false) => (
    <th key={k ?? "lauf"} className={`px-3 py-2 font-medium ${rechts ? "text-right" : ""}`}>
      {k == null ? inhalt : (
        <button type="button" onClick={() => sortieren(k)}
          className={`inline-flex items-center gap-1 uppercase tracking-wide hover:text-slate-200 ${k === sortKey ? "text-slate-200" : ""}`}>
          {inhalt}
          {k === sortKey && <span aria-hidden>{sortAuf ? "▲" : "▼"}</span>}
        </button>
      )}
    </th>
  );
  const datum = (s: SessionSummary | null) => s?.started_at ? fmtDate(s.started_at, s.tz, { day: "2-digit", month: "short", year: "2-digit" }) : "–";

  return (
    <Card className="mt-6 overflow-x-auto">
      <div className="flex flex-wrap items-center gap-2 px-3 pt-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{t("sd.attitudePerRun")}</p>
        <span className="ml-auto"><KorrekturUmschalter korr={korr} onChange={setKorr} /></span>
      </div>
      <table className="w-full min-w-[900px] text-sm">
        <thead>
          <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
            {kopf(null, t("longest.session"))}
            {kopf("dauer", t("sd.colDuration"))}
            {kopf("strecke", t("sd.colDistance"))}
            <PhasenKopf sortierbar={(key, label) => ["pitch", "roll", "yaw", "pitchHz", "hub"].includes(key)
              ? kopf(key as BrettSort, label)
              : <th key={key} className="px-3 py-2 text-right font-medium">{label}</th>} />
          </tr>
        </thead>
        {zeilen.map((l) => {
          const k = lage[l.it.ref.sessionId]?.find((x) => x.lauf === l.ri);
          const vorne = (n: number) => (<>
            <td rowSpan={n} className="px-3 py-1.5 align-top">
              <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ backgroundColor: l.it.color }} />
              {l.it.rider && <span className="pf-name font-semibold" style={{ color: l.it.riderColor }}>{l.it.rider} · </span>}
              <Link to={{ pathname: sessionLink(l.it.ref), search: `?run=${l.ri}` }} className="text-brand-600 hover:underline dark:text-brand-300">
                {datum(l.it.session)} · #{l.ri + 1}
              </Link>
            </td>
            <td rowSpan={n} className="px-3 py-1.5 align-top tabular-nums font-semibold">{l.seg.duration_s != null ? fmtMMSS(l.seg.duration_s) : "–"}</td>
            <td rowSpan={n} className="px-3 py-1.5 align-top tabular-nums">{l.seg.distance_m != null ? `${Math.round(l.seg.distance_m)} m` : "–"}</td>
          </>);
          return !k?.ok ? (
            <tbody key={l.key} className={LAUF_GRUPPE}>
              <tr className={LAUF_HOVER}>
                {vorne(1)}
                <td colSpan={8} className="px-3 py-2 text-slate-500">{lage[l.it.ref.sessionId] ? "–" : "…"}</td>
              </tr>
            </tbody>
          ) : (
            <LaufPhasenZeilen key={l.key} k={k} korr={korr} className={LAUF_HOVER} vorne={vorne} />
          );
        })}
      </table>
      <LaufLegende />
    </Card>
  );
}
