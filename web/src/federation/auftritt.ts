// Instanz-Auftritt: beim Start vom Server holen und als CSS-Variablen anwenden.
// Auf pumpfoil.org gibt es /api/inst/auftritt nicht (oeffentlicher Code) -> null, alles bleibt eingebaut.
import { useEffect, useState } from "react";

export type Design = {
  akzent?: Record<string, string>; grau_dunkel?: Record<string, string>; grau_hell?: Record<string, string>;
  radius?: number; linie?: number; basis?: number;
  logo_dunkel?: string; logo_hell?: string; favicon?: string; schrift?: string; schrift_name?: string;
};
export type InstSeiteKurz = { slug: string; art: string; pos: number; titel: Record<string, string> };
export type Auftritt = {
  eigen: true; name: string; design: Design; betreiber_gesetzt: boolean; seiten: InstSeiteKurz[];
  schalter: { nerd_eingebaut: boolean; start_eigen: boolean; landing_eingebaut_zeigen: boolean; registrierung_aus?: boolean };
  /** 02.12.2026: true = eingebautes Impressum (ohne Federation bzw. pumpfoil.org mit FED_IMPRESSUM_EINGEBAUT=1) */
  impressum_eingebaut?: boolean;
};

let stand: Auftritt | null | undefined;
// Zuletzt gesehener Auftritt (03.12.2026): bis die Antwort da ist, zeigt die App schon Logo/Name des Knotens statt
// pumpfoil.org (theme-init.js setzt mit derselben Ablage die Farben vor dem ersten Zeichnen)
let vorlaeufig: Auftritt | null = null;
try {
  const j = localStorage.getItem("inst_auftritt");
  vorlaeufig = j ? (JSON.parse(j) as Auftritt) : null;
} catch { vorlaeufig = null; }
// Vom Server in die index.html geschrieben (auftritt.index_html): gilt sofort als Stand, ganz ohne Netzanfrage. Fehlt
// beim Start aus dem Service-Worker-Cache — dann der zuletzt gesehene (oben) und die Antwort von /api/inst/auftritt.
try {
  const el = typeof document !== "undefined" ? document.getElementById("inst-auftritt-daten") : null;
  if (el?.textContent) { stand = JSON.parse(el.textContent) as Auftritt; merken(stand); }
} catch { /* dann eben per Anfrage */ }

function merken(a: Auftritt | null) {
  try {
    if (a?.eigen) {
      localStorage.setItem("inst_auftritt", JSON.stringify(a));
      localStorage.setItem("inst_css", a.design ? designCss(a.design) : "");
      const g = a.design?.grau_dunkel?.["950"];
      if (g) localStorage.setItem("inst_theme", "#" + g.split(" ").map((x) => Number(x).toString(16).padStart(2, "0")).join(""));
      document.documentElement.classList.add("inst-eigen");
    } else {
      for (const k of ["inst_auftritt", "inst_css", "inst_theme"]) localStorage.removeItem(k);
      document.documentElement.classList.remove("inst-eigen");
    }
  } catch { /* Speicher gesperrt: dann eben ohne */ }
}
const hoerer = new Set<(a: Auftritt | null) => void>();

export function designCss(d: Design): string {
  const zeilen: string[] = [];
  const dunkel: string[] = [], hell: string[] = [];
  for (const [k, v] of Object.entries(d.akzent || {})) zeilen.push(`--b-${k}: ${v};`);
  for (const [k, v] of Object.entries(d.grau_dunkel || {})) dunkel.push(`--s-${k}: ${v};`);
  for (const [k, v] of Object.entries(d.grau_hell || {})) hell.push(`--s-${k}: ${v};`);
  if (d.radius != null) zeilen.push(`--r-lg: ${d.radius * 0.6667}px;`, `--r-xl: ${d.radius}px;`, `--r-2xl: ${d.radius * 1.3333}px;`);
  if (d.linie != null) zeilen.push(`--line: ${d.linie}px;`);
  if (d.basis != null) zeilen.push(`--basis: ${d.basis}px;`);
  if (d.schrift) zeilen.push(`--font-inst: "InstSchrift";`);
  let css = `:root{${zeilen.join("")}}`;
  if (d.akzent && Object.keys(d.akzent).length) {
    // Feste Cyan-Werte aus index.css (Kontrastregeln, Titelleisten-Streifen, aktiver Menuepunkt) auf die Akzentfarbe.
    css += `body{background-color:rgb(var(--b-700))}html.theme-light body{background-color:rgb(var(--b-400))}`
      + `#titlebar-tint{background:rgb(var(--b-700))}html.theme-light #titlebar-tint{background:rgb(var(--b-400))}`
      + `.nav-active{color:rgb(var(--b-400))}html.theme-light .nav-active{color:rgb(var(--b-700))}`
      + `html.theme-light .text-brand-200,html.theme-light .text-brand-300,html.theme-light .text-brand-400{color:rgb(var(--b-700))}`;
  }
  if (dunkel.length) css += `:root:not(.theme-light){${dunkel.join("")}}`;
  if (hell.length) css += `html.theme-light{${hell.join("")}}`;
  if (d.schrift) css += `@font-face{font-family:"InstSchrift";src:url("${d.schrift}");font-display:swap;}`;
  return css;
}

export function designAnwenden(d: Design) {
  let el = document.getElementById("inst-auftritt") as HTMLStyleElement | null;
  if (!el) {
    el = document.createElement("style");
    el.id = "inst-auftritt";
    document.head.appendChild(el);
  }
  el.textContent = designCss(d);
  if (d.favicon) {
    document.querySelectorAll("link[rel~='icon']").forEach((l) => ((l as HTMLLinkElement).href = d.favicon!));
  }
  // Browser-/App-Leiste in der Instanzfarbe (wie im Manifest: Grauton 950 dunkel), 11.11.2026
  const g = d.grau_dunkel?.["950"];
  if (g) {
    const hex = "#" + g.split(" ").map((x) => Number(x).toString(16).padStart(2, "0")).join("");
    document.querySelectorAll("meta[name='theme-color']").forEach((m) => m.setAttribute("content", hex));
  }
}

export async function ladeAuftritt(): Promise<Auftritt | null> {
  if (stand !== undefined) return stand;
  try {
    const r = await fetch("/api/inst/auftritt");
    stand = r.ok ? ((await r.json()) as Auftritt) : null;
  } catch {
    stand = null;
  }
  if (stand?.design) designAnwenden(stand.design);
  merken(stand ?? null);
  if (stand?.name) document.title = document.title.replace(/pumpfoil(\.org)?/i, stand.name);
  hoerer.forEach((f) => f(stand ?? null));
  return stand ?? null;
}

export function auftrittNeuLaden() {
  stand = undefined;
  return ladeAuftritt();
}

/** React: der Auftritt (undefined = noch am Laden, null = eingebaut/pumpfoil.org). */
export function useAuftritt(): Auftritt | null | undefined {
  const [a, setA] = useState<Auftritt | null | undefined>(stand === undefined && vorlaeufig ? vorlaeufig : stand);
  useEffect(() => {
    const f = (x: Auftritt | null) => setA(x);
    hoerer.add(f);
    if (stand === undefined) ladeAuftritt();
    else setA(stand);
    return () => { hoerer.delete(f); };
  }, []);
  return a;
}

export function titelIn(t: Record<string, string>, lang: string): string {
  return t[lang] || t[lang.split("-")[0]] || t.en || t.de || Object.values(t)[0] || "";
}

// ---- Farbrampen aus EINER Farbe (Admin-Seite): HSL, Helligkeitsstufen wie die Tailwind-Rampen ungefaehr
function hexRgb(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function rgbHsl([r, g, b]: [number, number, number]): [number, number, number] {
  r /= 255; g /= 255; b /= 255;
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2;
  if (mx === mn) return [0, 0, l];
  const d = mx - mn, s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
  const h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h / 6, s, l];
}
function hslRgb(h: number, s: number, l: number): string {
  const f = (n: number) => {
    const k = (n + h * 12) % 12, a = s * Math.min(l, 1 - l);
    return Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
  };
  return `${f(0)} ${f(8)} ${f(4)}`;
}
export function akzentRampe(hex: string): Record<string, string> {
  const [h, s] = rgbHsl(hexRgb(hex));
  const L: Record<string, number> = { 50: 0.97, 100: 0.93, 200: 0.85, 300: 0.74, 400: 0.6, 500: 0.48, 600: 0.4, 700: 0.32 };
  return Object.fromEntries(Object.entries(L).map(([k, l]) => [k, hslRgb(h, Math.max(s, 0.35), l)]));
}
/** Grau-Rampe mit leichter Toenung (Farbton + Saettigung), dunkel = 950 fast schwarz, hell = invertiert. */
export function grauRampen(hex: string, saettigung = 0.15): { dunkel: Record<string, string>; hell: Record<string, string> } {
  const [h] = rgbHsl(hexRgb(hex));
  const L: [string, number][] = [["50", 0.98], ["100", 0.96], ["200", 0.9], ["300", 0.83], ["400", 0.65], ["500", 0.47],
    ["600", 0.34], ["700", 0.27], ["800", 0.18], ["900", 0.11], ["950", 0.05]];
  const dunkel = Object.fromEntries(L.map(([k, l]) => [k, hslRgb(h, saettigung, l)]));
  const hell = Object.fromEntries(L.map(([k], i) => [k, hslRgb(h, saettigung, L[L.length - 1 - i][1])]));
  return { dunkel, hell };
}
export function rgbHex(rgb?: string): string {
  if (!rgb) return "#22d3ee";
  return "#" + rgb.split(" ").map((x) => Number(x).toString(16).padStart(2, "0")).join("");
}
