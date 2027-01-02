import type React from "react";
import { FoilTimeIcon, LongestRunIcon, Sprint100Icon, SprintMinuteIcon } from "./Icons";

// Kategorien des Performance-Boards: Schluessel, Icon, Anzeige des Werts — fuer das Board und die Zeile auf der Startseite.
// Zwei Tempo-, zwei Ausdauer-Kategorien (Vorschlag eines Fahrers 19.11.2026, Jan 20.11.): `run_time` (laengste Laufzeit)
// ersetzt durch die Zeit auf dem Foil des ganzen Tages — die Laufzeit war dem laengsten Lauf zu aehnlich.
export const KATS = ["sprint_100m", "sprint_60s", "run_distance", "foil_time_day"] as const;
// Eigene Icons je Kategorie (Jan 20.11.2026: „zu textlastig") — Icons.tsx
const KAT_ICON: Record<string, (p: { className?: string }) => React.JSX.Element> = {
  sprint_100m: Sprint100Icon, sprint_60s: SprintMinuteIcon, run_distance: LongestRunIcon, foil_time_day: FoilTimeIcon,
};
export function KatIcon({ k, className = "h-4 w-4" }: { k: string; className?: string }) {
  const I = KAT_ICON[k];
  return I ? <I className={`${className} shrink-0`} /> : null;
}
export type Kat = typeof KATS[number];
// Ziel eines Verweises: direkt der Lauf (?run=), bei Sprints mit eingeschalteter Sprint-Anzeige (&sprint=) — wie die
// Bestenlisten (Jan 20.11.2026). Tagessumme (foil_time_day) hat keinen Lauf -> nur die Session.
export function zielUrl(k: string, z: { session_id: number; run_idx?: number }): string {
  if (z.run_idx == null) return `/sessions/${z.session_id}`;
  return `/sessions/${z.session_id}?run=${z.run_idx}${k.startsWith("sprint_") ? `&sprint=${k}` : ""}`;
}
// Hauptwert (fett): bei 100 m die Zeit, bei der Minute die Strecke, das Tempo steht dahinter (Jan 02.01.2027) — fuer den Platz
// sind beide gleichwertig. Beim laengsten Lauf die Strecke, nach ihr wird gewertet.
export function wertText(k: Kat, v: number): string {
  if (k === "sprint_100m") return v > 0 ? `${(100 / v).toFixed(1)} s` : "–";
  if (k === "sprint_60s") return `${Math.round(v * 60)} m`;
  // ab 1000 m in km (Hinweis eines Fahrers, 20.11.2026: „13199 m" -> „13.20 km"); zwei Stellen, sonst sehen Nachbarplaetze gleich aus (Jan 02.01.2027)
  if (k === "run_distance") return v >= 1000 ? `${(v / 1000).toFixed(2)} km` : `${Math.round(v)} m`;
  return dauerText(v);
}
function dauerText(v: number): string {
  const s = Math.round(v);
  // ab 60 min mit Sekunden: „1:34 h" ueber „14:55 min" las sich wie weniger (Jan 02.01.2027)
  if (s >= 3600) return `${Math.floor(s / 3600)}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")} h`;
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} min`;
}
/** Der zweite Wert zu `wertText` (Jan 02.01.2027: „beide werte anzeigen"): Sprints -> km/h, laengster Lauf ->
 *  Dauer desselben Laufs (`dauer_s` vom Server). Zeit auf dem Foil hat keinen, ebenso Zeilen ohne `dauer_s` -> null. */
export function zweitText(k: Kat, z: { wert: number; dauer_s?: number }): string | null {
  if (k === "sprint_100m" || k === "sprint_60s") return `${(z.wert * 3.6).toFixed(1)} km/h`;
  if (k === "run_distance") return z.dauer_s ? dauerText(z.dauer_s) : null;
  return null;
}
/** Beide Werte in einem Satzteil: „18.0 s · 20.0 km/h". */
export const beideText = (k: Kat, z: { wert: number; dauer_s?: number }): string =>
  [wertText(k, z.wert), zweitText(k, z)].filter(Boolean).join(" · ");
// Foil Scoot nur zusammen mit Pumpfoil, wie im Board
export type PerfSport = "pumpfoil" | "pumpfoil+foil_scoot";
export const perfSport = (s: string | null | undefined): PerfSport => (s?.includes("foil_scoot") ? "pumpfoil+foil_scoot" : "pumpfoil");
/** Adresse der Tageswertung (Verweise aus dem Board): Reiter, Tag und Sportart. */
export const tagUrl = (tag: string, sport: string) =>
  `/community?tab=bestenliste&ptag=${tag}${perfSport(sport) === "pumpfoil" ? "" : "&psport=mix"}`;
