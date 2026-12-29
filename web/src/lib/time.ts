// Uhrzeiten/Daten in der ORTSZEIT DES SPOTS anzeigen — der Server liefert je Session die
// IANA-Zeitzone (`tz`, aus den Spot-Koordinaten). Eine 6-Uhr-Session in Helsinki erscheint
// damit überall als 06:00, egal von wo man schaut. Fallback: Browser-Zeitzone (tz fehlt/ungültig).

// Datum, Uhrzeit und Zahlen in der SPRACHE DER SEITE, nicht in der des Browsers: `toLocaleDateString(undefined, …)` nimmt die
// Browsersprache, dadurch stand auf der englischen Seite „Montag, 28. Dezember 2026" (gemeldet 29.12.2026). Passt der Browser zur
// Seitensprache, gilt seine Region (en-GB, de-AT), sonst fuer Englisch Tag vor Monat statt 12/28/2026.
let seitensprache = "";
/** Vom I18nProvider gesetzt (BCP-47, z. B. "de-CH"). */
export function setzeSeitensprache(tag: string): void { seitensprache = tag; }
export function uiLocale(): string | undefined {
  if (!seitensprache || seitensprache.includes("-")) return seitensprache || undefined;
  const browser = typeof navigator === "undefined" ? "" : navigator.language || "";
  if (browser.toLowerCase().split("-")[0] === seitensprache) return browser;
  return seitensprache === "en" ? "en-GB" : seitensprache;
}

export function fmtTime(
  iso: string,
  tz?: string | null,
  opts: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit" },
): string {
  const d = new Date(iso);
  try {
    return d.toLocaleTimeString(uiLocale(), { ...opts, timeZone: tz ?? undefined });
  } catch {
    return d.toLocaleTimeString(uiLocale(), opts);
  }
}

export function fmtDate(iso: string, tz?: string | null, opts?: Intl.DateTimeFormatOptions): string {
  const d = new Date(iso);
  try {
    return d.toLocaleDateString(uiLocale(), { ...opts, timeZone: tz ?? undefined });
  } catch {
    return d.toLocaleDateString(uiLocale(), opts);
  }
}
