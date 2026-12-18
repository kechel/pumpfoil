// Bestenlisten und Rekorde der Community (Vorschlag eines Fahrers 18.12.2026, Jan: „direkt so implementieren"): statt
// „1 Jahr" die Kalenderjahre — dieses und das letzte, beschriftet mit der Jahreszahl (sprachneutral). `PERIODS` in pages/Home.tsx
// bleibt fuer Stellen, deren Daten der Server ohne `period` in den alten sechs Zeitraeumen liefert (Spot-Rekorde, Tempo).
export const BESTENLISTEN_PERIODS: [string, string][] = [
  ["today", "period.today"],
  ["yesterday", "period.yesterday"],
  ["10d", "period.10d"],
  ["30d", "period.30d"],
  ["year", "period.year"],
  ["lastyear", "period.lastyear"],
  ["all", "period.all"],
];
/** Beschriftung eines Zeitraums: Kalenderjahre als Jahreszahl (UTC wie der Server), sonst der Sprachschluessel. */
export function periodeText(k: string, t: (key: string) => string, labelKey?: string): string {
  const jahr = new Date().getUTCFullYear();
  if (k === "year") return String(jahr);
  if (k === "lastyear") return String(jahr - 1);
  // „365d" kommt noch ueber alte Links/Lesezeichen (?period=365d) — der Server kennt es weiter
  const lk = labelKey ?? [...BESTENLISTEN_PERIODS, ["365d", "period.365d"]].find(([x]) => x === k)?.[1];
  return lk ? t(lk) : "";
}
