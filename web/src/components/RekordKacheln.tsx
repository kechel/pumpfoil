// Rekorde + Summen der letzten 12 Monate als Kacheln — EINE Darstellung fuer die lokale Profilseite (Foiler.tsx) und
// die Seite eines Fahrers auf einem anderen Knoten (FedFoiler.tsx). Jan, 02.12.2026: „warum haben wir immer eigene
// ansichten fuer fed-daten ueberhaupt?" — driftet die Darstellung auseinander, wirken es zwei verschiedene Zahlen.
import { uiLocale } from "../lib/time";
import { Link } from "react-router-dom";
import { Card } from "./ui";
import { useI18n, useNumberFormat } from "../i18n";
import { fmtLaufDauer } from "../lib/dauer";

export type RekordWert = { value?: number | null; started_at?: string | null; tz?: string | null; ziel?: string | null };
export type RekordSummen = { count?: number; runs_total?: number; foiling_km?: number; foiling_min?: number; pumps?: number };

// Bewusst dieselbe Formel wie auf der eigenen Startseite (`PersonalHome.fmtDur`).
export function fmtDur(min: number): string {
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  return h > 0 ? `${h} h ${m} min` : `${m} min`;
}

export function RekordKacheln({ rekorde, summen }: { rekorde: Record<string, RekordWert | undefined>; summen?: RekordSummen | null }) {
  const { t } = useI18n();
  const nf = useNumberFormat();
  // Datum in der PROFILSPRACHE und in Spot-Zeit, wo bekannt (Jan, 08.09.2026)
  const datum = (iso: string, tz?: string | null) => {
    const opts: Intl.DateTimeFormatOptions = { day: "2-digit", month: "2-digit", year: "2-digit" };
    try {
      return new Intl.DateTimeFormat(uiLocale(), { ...opts, timeZone: tz ?? undefined }).format(new Date(iso));
    } catch {
      return new Date(iso).toLocaleDateString(uiLocale(), opts);
    }
  };
  const zeilen: { label: string; x?: RekordWert; fmt: (v: number) => string }[] = [
    { label: t("rec.farthestRun"), x: rekorde.distance, fmt: (v) => `${Math.round(v)} m` },
    { label: t("rec.longestRun"), x: rekorde.duration, fmt: (v) => fmtLaufDauer(v) },
    { label: t("rec.topSpeed"), x: rekorde.speed, fmt: (v) => `${(v * 3.6).toFixed(1)} km/h` },
    { label: t("rec.longestGlide"), x: rekorde.glide, fmt: (v) => `${v.toFixed(1)} s` },
    { label: t("rec.mostRuns"), x: rekorde.runs, fmt: (v) => `${Math.round(v)}` },
  ];
  const s = summen;
  const sum = s ? [
    { label: t("side.sessions"), wert: s.count != null ? String(s.count) : null },
    { label: t("stat.runs"), wert: s.runs_total != null ? String(s.runs_total) : null },
    { label: t("side.foiling"), wert: s.foiling_km != null ? `${s.foiling_km.toFixed(1)} km` : null },
    { label: t("side.foilingTime"), wert: s.foiling_min != null ? fmtDur(s.foiling_min) : null },
    { label: t("side.pumps"), wert: s.pumps != null ? nf(s.pumps) : null },
  ].filter((x) => x.wert != null) : [];
  return (
    <div className="grid grid-cols-3 gap-1.5 lg:grid-cols-5">
      {/* Jede Kachel fuehrt in die Session, in der der Rekord gefahren wurde (Jan, 08.09.2026). */}
      {zeilen.map(({ label, x, fmt }) => {
        const v = x?.value;
        const inner = (
          <Card className="h-full px-2.5 py-1.5">
            <div className="text-[11px] leading-tight text-slate-400">{label}</div>
            <div className="text-base font-bold leading-tight tabular-nums text-brand-400 sm:text-lg">
              {v && v > 0 ? fmt(v) : "–"}
            </div>
            {/* !! statt v && …: bei 0 schrieb React sonst eine nackte „0" in die Kachel. */}
            {!!v && v > 0 && !!x?.started_at && (
              <div className="text-[10px] leading-tight tabular-nums text-slate-500">{datum(x.started_at, x.tz)}</div>
            )}
          </Card>
        );
        return v && v > 0 && x?.ziel
          ? <Link key={label} to={x.ziel} className="block transition-transform hover:scale-[1.02]">{inner}</Link>
          : <div key={label}>{inner}</div>;
      })}
      {sum.map((x) => (
        <Card key={x.label} className="h-full px-2.5 py-1.5">
          <div className="text-[11px] leading-tight text-slate-400">{x.label}</div>
          <div className="text-base font-bold leading-tight tabular-nums text-brand-400 sm:text-lg">{x.wert}</div>
        </Card>
      ))}
    </div>
  );
}
