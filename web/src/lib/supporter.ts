// Supporter-Badge am Profilbild (Jan, 23.10.2026) — wie der Online-Punkt (lib/online.ts): jedes sichtbare
// <Avatar userId=…> meldet sich an, EIN Aufruf fragt alle faelligen IDs gemeinsam ab (GET /api/supporter).
// Gemerkt je Geraet (Jan, 29.12.2026: „bei anderen kann es da ruhig ein caching ueber mehrere stunden geben"): eine bekannte Stufe
// steht sofort da, auch nach dem Neuladen; andere Fahrer werden nach 6 h neu gefragt, die eigene Stufe bei jedem Start, nach dem
// Absenden von Feedback und alle 10 min. Gemerkt wird auch „kein Badge", sonst fragte jede Liste wieder nach allen.
import { useEffect, useSyncExternalStore } from "react";
import { api, getToken } from "./api";

const TAKT_MS = 10 * 60_000;
const FRISCH_MS = 6 * 3600_000;
const VERGESSEN_MS = 7 * 24 * 3600_000;   // aelter: lieber kein Badge zeigen als ein laengst abgelaufenes
const HOECHSTENS = 200;                    // so viele IDs nimmt der Server je Aufruf
const KEY = "foil_supporter";
const angemeldet = new Map<number, number>();
const hoerer = new Set<() => void>();
let timer: ReturnType<typeof setInterval> | null = null;
let bald: ReturnType<typeof setTimeout> | null = null;

/** id -> [Stufe 0-3, zuletzt gefragt (ms)] */
const gemerkt = laden();
let eigeneAb = Date.now();                      // die eigene Stufe muss nach diesem Zeitpunkt gefragt worden sein

function laden(): Map<number, [number, number]> {
  const m = new Map<number, [number, number]>();
  try {
    const jetzt = Date.now();
    for (const [k, v] of Object.entries(JSON.parse(localStorage.getItem(KEY) || "{}") as Record<string, unknown>)) {
      if (Array.isArray(v) && typeof v[0] === "number" && typeof v[1] === "number" && v[1] <= jetzt && jetzt - v[1] < VERGESSEN_MS) m.set(Number(k), [v[0], v[1]]);
    }
  } catch { /* privates Fenster oder unlesbar: leer anfangen */ }
  return m;
}

function eigeneId(): number {
  try { return Number(JSON.parse(atob(getToken()!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).sub) || 0; } catch { return 0; }
}

function faellig(id: number, ich: number): boolean {
  const g = gemerkt.get(id);
  if (!g) return true;
  if (id === ich) return g[1] < eigeneAb || Date.now() - g[1] >= TAKT_MS - 1000;
  return Date.now() - g[1] >= FRISCH_MS;
}

async function abfragen() {
  bald = null;
  if (!getToken() || document.hidden) return;
  const ich = eigeneId();
  const alle = [...angemeldet.keys()].filter((id) => faellig(id, ich));
  if (alle.length === 0) return;
  const ids = alle.slice(0, HOECHSTENS);
  const jetzt = Date.now();                // Stand vor dem Aufruf: Feedback waehrenddessen fragt noch einmal
  try {
    const r = await api.supporterStufen(ids);
    for (const id of ids) gemerkt.set(id, [r.stufen[String(id)] ?? 0, jetzt]);
    try { localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(gemerkt))); } catch { /* voll oder privat: nur im Speicher */ }
    hoerer.forEach((h) => h());
    if (alle.length > ids.length) planen();
  } catch { /* offline: Badges bleiben wie sie sind */ }
}

function planen(ms = 400) {
  if (bald) clearTimeout(bald);
  bald = setTimeout(abfragen, ms);
  if (!timer) {
    timer = setInterval(abfragen, TAKT_MS);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) planen(); });
  }
}

/** Nach Feedback oder Bewertung: die eigene Stufe gleich neu holen. */
export function supporterNeu() { eigeneAb = Date.now(); planen(); }

/** Supporter-Stufe 1-3 dieses Nutzers, 0 = kein Badge. */
export function useSupporter(id: number | null | undefined): number {
  useEffect(() => {
    if (!id) return;
    angemeldet.set(id, (angemeldet.get(id) ?? 0) + 1);
    if (faellig(id, eigeneId())) planen();
    return () => {
      const n = (angemeldet.get(id) ?? 1) - 1;
      if (n <= 0) angemeldet.delete(id); else angemeldet.set(id, n);
    };
  }, [id]);
  return useSyncExternalStore(
    (h) => { hoerer.add(h); return () => { hoerer.delete(h); }; },
    () => (id ? gemerkt.get(id)?.[0] ?? 0 : 0),
  );
}
