import { uiLocale } from "../lib/time";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, HistoryPoint } from "../lib/api";
import { usePumpFmt, type PumpFmt } from "../lib/pumpRate";
import { Card, Spinner, ErrorBox } from "../components/ui";
import { ChartIcon } from "../components/Icons";
import { SpotProgression } from "../components/SpotProgression";
import { HrProgress } from "../components/HrProgress";
import { useT, useNumberFormat } from "../i18n";
import { fmtLaufDauerEinheit } from "../lib/dauer";
import { maxVon, minVon } from "../lib/minmax";

export type Mode = "cumulative" | "window7" | "window30";
export type Pt = { t: number; v: number; sid: number; run: number | null };
const RUN_METRICS = ["distance", "duration", "speed", "glide"];

const METRICS: { key: keyof HistoryPoint; labelKey: string; fmt: (v: number) => string; color: string }[] = [
  { key: "distance", labelKey: "rec.farthestRun", fmt: (v) => `${Math.round(v)} m`, color: "#22d3ee" },
  { key: "duration", labelKey: "rec.longestRun", fmt: (v) => fmtLaufDauerEinheit(v), color: "#34d399" },
  { key: "glide", labelKey: "rec.longestGlide", fmt: (v) => `${v.toFixed(1)} s`, color: "#a78bfa" },
  { key: "foiling_km", labelKey: "metric.foilingPerSession", fmt: (v) => `${v.toFixed(1)} km`, color: "#60a5fa" },
];

// Aggregat-Metriken (Summen/Mittel über das Fenster bzw. kumuliert).
type Agg = {
  key: string; field?: keyof HistoryPoint | null; kind: "sum" | "avg" | "count" | "ratio" | "max";
  num?: keyof HistoryPoint; den?: keyof HistoryPoint | "count";
  // nf = sprachabhaengige Zahl-Gruppierung (nur die Summen brauchen sie).
  // Quoten (20.10.2026): `mitNull` = Sessions ohne Erfolg zaehlen mit (0 von n), `halten` = Tage ohne Session
  // behalten im Fenster den letzten Wert statt auf 0 % zu fallen.
  mitNull?: boolean; halten?: boolean;
  labelKey: string; fmt: (v: number, pf: PumpFmt, nf: (n: number) => string) => string; color: string;
};
// Oben (Einzel-Werte je Fenster/kumuliert): Mittel + Verhältnis, neben den Bestwerten.
const AGG_TOP: Agg[] = [
  // Bestwert-Sektion: bester Session-Ø im Fenster (kumuliert = laufender Bestwert).
  { key: "avg_speed", field: "avg_speed", kind: "max", labelKey: "sd.avgSpeed", fmt: (v) => `${(v * 3.6).toFixed(1)} km/h`, color: "#f59e0b" },
  { key: "avg_pump_hz", field: "avg_pump_hz", kind: "max", labelKey: "metric.avgPumpFreq", fmt: (v, pf) => pf.fmt(v), color: "#f472b6" },
  { key: "pumps_per_session", kind: "ratio", num: "pumps", den: "count", labelKey: "metric.pumpsPerSession", fmt: (v) => v.toFixed(0), color: "#fb7185" },
  // Ø Laufzeit (Nutzerwunsch 20.11.2026: werden meine Laeufe ueber die Zeit laenger?) — Σ Laufzeit / Σ Laeufe im Fenster
  { key: "avg_run_s", kind: "ratio", num: "run_s", den: "run_n", labelKey: "metric.avgRunTime", fmt: (v) => fmtLaufDauerEinheit(v), color: "#ca8a04" },   // yellow-600: yellow-400 war im Light-Mode unlesbar (Jan 21.11.2026)
  // Meter pro Pump im Zeitverlauf: Σ Foiling-km / Σ Pumps (×1000 = m), als Verhältnis
  // (kein Summen-Wert -> bewusst nicht in der Kumuliert-/Summen-Sektion).
  { key: "meters_per_pump", kind: "ratio", num: "foiling_km", den: "pumps", labelKey: "metric.metersPerPump", fmt: (v) => `${(v * 1000).toFixed(1)} m`, color: "#2dd4bf" },
];
// Unten: reine Summen über das Fenster bzw. kumuliert.
const AGG_SUM: Agg[] = [
  { key: "sessions", field: null, kind: "count", labelKey: "stat.sessions", fmt: (v) => `${Math.round(v)}`, color: "#60a5fa" },
  { key: "runs", field: "runs", kind: "sum", labelKey: "stat.runs", fmt: (v) => `${Math.round(v)}`, color: "#34d399" },
  { key: "foiling_km", field: "foiling_km", kind: "sum", labelKey: "stat.foiling", fmt: (v) => `${v.toFixed(1)} km`, color: "#22d3ee" },
  { key: "pumps", field: "pumps", kind: "sum", labelKey: "stat.pumps", fmt: (v, _pf, nf) => nf(Math.round(v)), color: "#a78bfa" },
];

export const DAY_MS = 24 * 3600 * 1000;

function aggSeries(data: HistoryPoint[], m: Agg, mode: Mode, domain: [number, number]): Pt[] {
  // Verhältnis-Metrik (z. B. Pumps / Session): Σnum / Σden über Fenster bzw. kumuliert.
  if (m.kind === "ratio") {
    const valid = data
      .map((d) => ({ t: new Date(d.started_at).getTime(), num: Number((d as any)[m.num!]), den: m.den === "count" ? 1 : Number((d as any)[m.den!]), sid: d.session_id }))
      // Nur Sessions, die die Kennzahl wirklich haben (z. B. Pumps>0): sonst würden
      // GPS-only-Sessions ohne Pump-Daten den Schnitt verwässern.
      .filter((b) => Number.isFinite(b.num) && (m.mitNull ? b.num >= 0 : b.num > 0) && Number.isFinite(b.den) && b.den > 0)
      .sort((a, b) => a.t - b.t);
    if (valid.length < 2) return [];
    if (mode === "cumulative") {
      let sn = 0, sd = 0;
      return valid.map((b) => { sn += b.num; sd += b.den; return { t: b.t, v: sd ? sn / sd : 0, sid: b.sid, run: null }; });
    }
    const winMs = (mode === "window7" ? 7 : 30) * DAY_MS;
    let lastSid = valid[0].sid;
    let lastV = 0;
    const at = (tt: number): Pt => {
      let sn = 0, sd = 0, sid = lastSid;
      for (const b of valid) if (b.t > tt - winMs && b.t <= tt) { sn += b.num; sd += b.den; sid = b.sid; }
      if (sd > 0) lastSid = sid;
      const v = sd ? sn / sd : (m.halten ? lastV : 0);
      lastV = v;
      return { t: tt, v, sid, run: null };
    };
    const out: Pt[] = [];
    for (let tt = domain[0]; tt < domain[1]; tt += DAY_MS) out.push(at(tt));
    out.push(at(domain[1]));
    return out;
  }

  const valid = data
    .map((d) => ({ t: new Date(d.started_at).getTime(), v: m.field ? Number((d as any)[m.field]) : 1, sid: d.session_id }))
    .filter((b) => Number.isFinite(b.v))
    .sort((a, b) => a.t - b.t);
  if (valid.length < 2) return [];
  if (mode === "cumulative") {
    let sum = 0, n = 0, mx = 0;
    return valid.map((b) => {
      sum += b.v; n += 1; if (b.v > mx) mx = b.v;
      const v = m.kind === "avg" ? sum / n : m.kind === "count" ? n : m.kind === "max" ? mx : sum;
      return { t: b.t, v, sid: b.sid, run: null };
    });
  }
  const winMs = (mode === "window7" ? 7 : 30) * DAY_MS;
  let lastSid = valid[0].sid;
  const at = (tt: number): Pt => {
    let sum = 0, n = 0, mx = 0, sid = lastSid;
    for (const b of valid) if (b.t > tt - winMs && b.t <= tt) { sum += b.v; n += 1; if (b.v > mx) mx = b.v; sid = b.sid; }
    if (n > 0) lastSid = sid;
    const v = m.kind === "avg" ? (n ? sum / n : 0) : m.kind === "count" ? n : m.kind === "max" ? mx : sum;
    return { t: tt, v, sid, run: null };
  };
  const out: Pt[] = [];
  for (let tt = domain[0]; tt < domain[1]; tt += DAY_MS) out.push(at(tt));
  out.push(at(domain[1]));
  return out;
}

function AggMetricChart({ data, metric, mode, onPick, domain }: { data: HistoryPoint[]; metric: Agg; mode: Mode; onPick: (p: Pt) => void; domain: [number, number] }) {
  const t = useT();
  const pf = usePumpFmt();
  const nf = useNumberFormat();
  const pts = useMemo(() => aggSeries(data, metric, mode, domain), [data, metric, mode, domain]);
  const cur = pts.length ? pts[pts.length - 1].v : 0;
  const fmt = (v: number) => metric.fmt(v, pf, nf);
  return (
    <Card className="p-4">
      <div className="mb-1 flex items-baseline justify-between">
        <span className="text-sm font-semibold text-slate-200">{t(metric.labelKey)}</span>
        <span className="tabular-nums font-bold" style={{ color: metric.color }}>{cur ? fmt(cur) : "–"}</span>
      </div>
      <LineChart pts={pts} color={metric.color} fmt={fmt} onPick={onPick} domain={domain} />
    </Card>
  );
}

// Erfolg auf dem Foil je Sportart (Jan, 20.10.2026: „die %zahl der on-foil erfolgreichen dinge (wingfoil/kite-foil/
// paddle-up)"). Quelle /api/sessions/sport-verlauf (Zaehler je Session aus den Anzeige-Caches), Quote je Fenster
// = Summe Erfolge / Summe Versuche. Ein Block je Sportart, eigene Zeitachse (nur deren Sessions).
const PCT = (v: number) => `${Math.round(v * 100)} %`;
const SPORT_ERFOLG: Record<string, Agg[]> = (() => {
  const wind: Agg[] = [
    { key: "halse", kind: "ratio", num: "halse_durch" as any, den: "halse" as any, mitNull: true, halten: true, labelKey: "history.jibesOnFoil", fmt: PCT, color: "#f97316" },
    { key: "wende", kind: "ratio", num: "wende_durch" as any, den: "wende" as any, mitNull: true, halten: true, labelKey: "history.tacksOnFoil", fmt: PCT, color: "#a855f7" },
  ];
  return {
    wingfoil: wind, kitefoil: wind, parawing: wind,
    sup_paddle: [{ key: "paddle", kind: "ratio", num: "paddle_durch" as any, den: "paddle" as any, mitNull: true, halten: true, labelKey: "history.paddleUps", fmt: PCT, color: "#f59e0b" }],
    wakethief: [{ key: "welle", kind: "ratio", num: "welle_s" as any, den: "lauf_s" as any, mitNull: true, halten: true, labelKey: "history.onWake", fmt: PCT, color: "#e879f9" }],
  };
})();

function SportErfolgSection({ mode, onPick }: { mode: Mode; onPick: (p: Pt) => void }) {
  const t = useT();
  const [pts, setPts] = useState<any[]>([]);
  useEffect(() => { api.sportVerlauf().then(setPts).catch(() => {}); }, []);
  const je = useMemo(() => {
    const m: Record<string, any[]> = {};
    for (const p of pts) (m[p.sport] ||= []).push(p);
    return Object.entries(m).filter(([sp, l]) => SPORT_ERFOLG[sp] && l.length >= 2);
  }, [pts]);
  if (!je.length) return null;
  return (
    <div className="mt-8">
      <h3 className="mb-3 text-lg font-bold">
        {t("history.foilSuccess")}
        {mode !== "cumulative" ? ` · ${t(mode === "window7" ? "history.window7" : "history.window30")}` : ""}
      </h3>
      <div className="space-y-4">
        {je.map(([sp, liste]) => {
          const zeiten = liste.map((d) => new Date(d.started_at).getTime());
          const dom: [number, number] = [minVon(zeiten), maxVon(zeiten)];
          return (
            <div key={sp}>
              <div className="mb-2 inline-flex rounded bg-amber-500/15 px-2 py-0.5 text-sm text-amber-700 dark:text-amber-300">{t(`cls.sport.${sp}`)}</div>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {SPORT_ERFOLG[sp].filter((m) => liste.some((d) => (d as any)[m.den as string] > 0)).map((m) => (
                  <AggMetricChart key={m.key} data={liste as any} metric={m} mode={mode} onPick={onPick} domain={dom} />
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** `eingebettet`: als Reiter „Verlauf" auf Home (02.11.2026) — ohne eigene Ueberschrift. */
export default function History({ eingebettet = false }: { eingebettet?: boolean } = {}) {
  const t = useT();
  const [alle, setAlle] = useState<HistoryPoint[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>("window7");
  const [name, setName] = useState<string | null>(null);
  // Je Sportart getrennt (Jan, 10.12.2026: „schmeisst alle sportarten durcheinander, das muss man je sportart
  // getrennt anzeigen koennen"). Voreinstellung: die Sportart mit den meisten Sessions; die Wahl bleibt gemerkt.
  const [sportWahl, setSportWahlRoh] = useState<string | null>(() => {
    try { return localStorage.getItem("historySport"); } catch { return null; }
  });
  const setSportWahl = (v: string) => {
    setSportWahlRoh(v);
    try { localStorage.setItem("historySport", v); } catch { /* privates Fenster */ }
  };
  const nav = useNavigate();
  const pick = (p: Pt) => nav(`/sessions/${p.sid}${p.run != null ? `?run=${p.run}` : ""}`);

  // Sportarten nach Zahl der Sessions, haeufigste zuerst
  const sportarten = useMemo(() => {
    const n: Record<string, number> = {};
    for (const d of alle ?? []) n[d.sport ?? "pumpfoil"] = (n[d.sport ?? "pumpfoil"] ?? 0) + 1;
    return Object.entries(n).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([k]) => k);
  }, [alle]);
  const sport = sportWahl && sportarten.includes(sportWahl) ? sportWahl : (sportarten[0] ?? "pumpfoil");
  const data = useMemo(() => (alle ?? []).filter((d) => (d.sport ?? "pumpfoil") === sport), [alle, sport]);

  useEffect(() => {
    api.history().then(setAlle).catch((e) => setError(String(e)));
    api.getProfile().then((p) => setName(p.display_name)).catch(() => {});
  }, []);

  if (error) return <ErrorBox message={error} />;
  if (!alle) return <Spinner />;

  // Gemeinsame Zeitachse für ALLE Charts (gesamte Historie) — damit Lücken überall
  // gleich dargestellt werden und das Fenster-Raster auch außerhalb der jeweiligen
  // Metrik-Daten auf 0 fällt (z. B. Glide nur in Accel-Sessions).
  const times = data.map((d) => new Date(d.started_at).getTime());
  const domain: [number, number] = times.length ? [minVon(times), maxVon(times)] : [0, 1];

  return (
    <div>
      {!eingebettet && (
        <div className="mb-4 flex items-center gap-2">
          <ChartIcon className="h-7 w-7 text-brand-400" />
          <h2 className="text-2xl font-bold">{t("history.title")}{name ? ` · ${name}` : ""}</h2>
        </div>
      )}

      {sportarten.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-1">
          {sportarten.map((sp) => (
            <ModeBtn key={sp} active={sp === sport} onClick={() => setSportWahl(sp)}>{t(`cls.sport.${sp}`)}</ModeBtn>
          ))}
        </div>
      )}

      <div className="mb-5 flex gap-1">
        <ModeBtn active={mode === "cumulative"} onClick={() => setMode("cumulative")}>{t("history.cumulative")}</ModeBtn>
        <ModeBtn active={mode === "window7"} onClick={() => setMode("window7")}>{t("history.window7")}</ModeBtn>
        <ModeBtn active={mode === "window30"} onClick={() => setMode("window30")}>{t("history.window30")}</ModeBtn>
      </div>

      {data.length < 2 ? (
        <Card className="p-8 text-center text-slate-300">{t("history.tooFew")}</Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {METRICS.map((m) => (
              <MetricChart key={m.key as string} data={data} metric={m} mode={mode} onPick={pick} domain={domain} />
            ))}
            {AGG_TOP.map((m) => (
              <AggMetricChart key={m.key} data={data} metric={m} mode={mode} onPick={pick} domain={domain} />
            ))}
          </div>
          <h3 className="mb-3 mt-8 text-lg font-bold">
            {t("history.aggTitle")}
            {mode !== "cumulative" ? ` · ${t(mode === "window7" ? "history.window7" : "history.window30")}` : ""}
          </h3>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {AGG_SUM.map((m) => (
              <AggMetricChart key={m.key} data={data} metric={m} mode={mode} onPick={pick} domain={domain} />
            ))}
          </div>
        </>
      )}

      <SportErfolgSection mode={mode} onPick={pick} />

      {/* Trainingskurve: Höchstpuls nach 1/2/5 Minuten Lauf über die Sessions. Gehört hierher und
          nicht auf die Startseite (Jan, 17.08.) — es ist eine Verlaufs-Aussage, keine Momentaufnahme.
          Zeigt sich selbst nur, wenn genug Sessions Puls haben. */}
      <div className="mt-8">
        <HrProgress mode={mode} domain={domain} onPick={pick} sport={sport} />
      </div>

      {/* Entwicklungs-Animation: eigene Läufe eines Spots chronologisch durchschalten */}
      <div className="mt-8">
        <SpotProgression />
      </div>
    </div>
  );
}

function MetricChart({ data, metric, mode, onPick, domain }: { data: HistoryPoint[]; metric: typeof METRICS[number]; mode: Mode; onPick: (p: Pt) => void; domain: [number, number] }) {
  const t = useT();
  const pts = useMemo<Pt[]>(() => {
    const isRun = RUN_METRICS.includes(metric.key as string);
    const raw = data
      .map((d) => ({
        t: new Date(d.started_at).getTime(),
        v: Number(d[metric.key]),
        sid: d.session_id,
        run: isRun ? (d.run_idx?.[metric.key as "distance"] ?? null) : null,
      }))
      .filter((p) => isFinite(p.v) && p.v > 0)
      .sort((a, b) => a.t - b.t);
    if (raw.length < 1) return raw;
    if (mode === "cumulative") {
      // kumulierter Bestwert: verantwortlich ist die Session, die den Bestwert zuletzt setzte.
      let best = 0, sid = raw[0]?.sid ?? 0, run: number | null = raw[0]?.run ?? null;
      return raw.map((p) => {
        if (p.v > best) { best = p.v; sid = p.sid; run = p.run; }
        return { t: p.t, v: best, sid, run };
      });
    }
    // Gleitendes Fenster über ein Tagesraster über die GESAMTE Historie (domain):
    // so fällt die Kurve außerhalb von Aktivität/Datenlage korrekt auf 0 und alle
    // Charts teilen dieselbe Zeitachse. sid/run = zuletzt aktive Session (für Klick).
    const winMs = (mode === "window7" ? 7 : 30) * DAY_MS;
    const out: Pt[] = [];
    let lastSid = raw[0].sid, lastRun: number | null = raw[0].run;
    const at = (tt: number) => {
      let mx = 0, sid = lastSid, run = lastRun;
      for (const p of raw) {
        if (p.t > tt - winMs && p.t <= tt && p.v > mx) { mx = p.v; sid = p.sid; run = p.run; }
      }
      if (mx > 0) { lastSid = sid; lastRun = run; }
      return { t: tt, v: mx, sid, run };
    };
    for (let tt = domain[0]; tt < domain[1]; tt += DAY_MS) out.push(at(tt));
    out.push(at(domain[1]));
    return out;
  }, [data, metric, mode, domain]);

  const cur = pts.length ? pts[pts.length - 1].v : 0;
  return (
    <Card className="p-4">
      <div className="mb-1 flex items-baseline justify-between">
        <span className="text-sm font-semibold text-slate-200">{t(metric.labelKey)}</span>
        <span className="tabular-nums font-bold" style={{ color: metric.color }}>{cur ? metric.fmt(cur) : "–"}</span>
      </div>
      <LineChart pts={pts} color={metric.color} fmt={metric.fmt} onPick={onPick} domain={domain} />
    </Card>
  );
}

// Exportiert, damit die Puls-Kurve (HrProgress) EXAKT dasselbe Diagramm benutzt statt eines
// zweiten Stils: gleiche Hover-Anzeige, gleiche Datums-Ticks, gleicher Klick auf die Session.
// `vmin` verschiebt den Nullpunkt der y-Achse — bei Puls faengt eine Skala ab 0 an, den ganzen
// interessanten Bereich (110-175 bpm) auf ein Zehntel der Hoehe zu quetschen.
export function LineChart({ pts, color, fmt, onPick, domain, vmin: vminProp }: { pts: Pt[]; color: string; fmt: (v: number) => string; onPick: (p: Pt) => void; domain?: [number, number]; vmin?: number }) {
  const t = useT();
  const W = 320, H = 120, pad = 8, padB = 18, padL = 4;
  if (pts.length < 2) return <div className="h-[120px] text-xs text-slate-400">{t("history.tooFewData")}</div>;
  const tmin = domain ? domain[0] : pts[0].t, tmax = domain ? domain[1] : pts[pts.length - 1].t;
  const vmax = maxVon(pts.map((p) => p.v)) * 1.05 || 1;
  const vmin = vminProp ?? 0;
  const vspan = Math.max(vmax - vmin, 1e-6);
  const x = (t: number) => padL + ((t - tmin) / Math.max(tmax - tmin, 1)) * (W - pad - padL);
  const y = (v: number) => H - padB - ((v - vmin) / vspan) * (H - pad - padB);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.v).toFixed(1)}`).join(" ");
  const area = `${line} L${x(tmax).toFixed(1)} ${H - padB} L${x(tmin).toFixed(1)} ${H - padB} Z`;

  // ~4 Datums-Ticks gleichmäßig über die Zeitspanne.
  const N = 4;
  const ticks = Array.from({ length: N + 1 }, (_, i) => tmin + ((tmax - tmin) * i) / N);
  // Tick-Granularität an die Zeitspanne anpassen: liegen alle Daten in wenigen Wochen/Monaten,
  // würde "Monat kurz + Jahr" mehrfach identisch ("Jun. 26") erscheinen -> dann Tag + Monat.
  const spanDays = (tmax - tmin) / 86400000;
  const fmtDate = (t: number) => new Date(t).toLocaleDateString(uiLocale(), spanDays <= 120 ? { day: "2-digit", month: "short" } : { month: "short", year: "2-digit" });

  const [hov, setHov] = useState<Pt | null>(null);
  const nearest = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const cx = ((e.clientX - rect.left) / rect.width) * W; // CSS-px -> viewBox-x
    let best = pts[0], bd = Infinity;
    for (const p of pts) {
      const d = Math.abs(x(p.t) - cx);
      if (d < bd) { bd = d; best = p; }
    }
    return best;
  };
  const hovPct = hov ? Math.min(90, Math.max(10, (x(hov.t) / W) * 100)) : 0;
  const hovDate = (tk: number) => new Date(tk).toLocaleDateString(uiLocale(), { day: "2-digit", month: "short", year: "2-digit" });

  return (
    // Beschriftungen als HTML-Overlay (nicht im SVG) — das SVG wird per
    // preserveAspectRatio="none" horizontal gestreckt, was Text verzerren würde.
    <div className="relative" style={{ height: 120 }}>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full cursor-pointer" preserveAspectRatio="none"
        onClick={(e) => { const p = nearest(e); if (p.v > 0) onPick(p); }}
        onMouseMove={(e) => setHov(nearest(e))}
        onMouseLeave={() => setHov(null)}>
        <path d={area} fill={color} opacity={0.12} />
        {ticks.map((tk, i) => (
          <line key={i} x1={x(tk)} y1={pad} x2={x(tk)} y2={H - padB} stroke="#1e293b" strokeWidth={1} />
        ))}
        <path d={line} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" />
        <line x1={padL} y1={H - padB} x2={W - pad} y2={H - padB} stroke="#334155" strokeWidth={1} />
        {hov && <line x1={x(hov.t)} y1={pad} x2={x(hov.t)} y2={H - padB} stroke={color} strokeWidth={1} strokeDasharray="3 3" opacity={0.85} />}
      </svg>
      <div className="pointer-events-none absolute left-1 top-0 text-[10px] text-slate-300">{fmt(vmax / 1.05)}</div>
      {vminProp != null && (
        <div className="pointer-events-none absolute bottom-[18px] left-1 text-[10px] text-slate-300">{fmt(vmin)}</div>
      )}
      {hov && (
        <>
          <div className="pointer-events-none absolute h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-slate-950"
            style={{ left: `${(x(hov.t) / W) * 100}%`, top: `${y(hov.v)}px`, background: color }} />
          <div className="pointer-events-none absolute top-0 z-10 -translate-x-1/2 whitespace-nowrap rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-100 shadow"
            style={{ left: `${hovPct}%` }}>
            <b style={{ color }}>{fmt(hov.v)}</b> · {hovDate(hov.t)}
          </div>
        </>
      )}
      <div className="pointer-events-none absolute inset-x-1 bottom-0 flex justify-between text-[10px] text-slate-300">
        {ticks.map((tk, i) => <span key={i}>{fmtDate(tk)}</span>)}
      </div>
    </div>
  );
}

function ModeBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`rounded-lg px-3 py-1.5 text-xs ${active ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200"}`}
    >
      {children}
    </button>
  );
}
