import { useSyncExternalStore } from "react";

// "Vergleichskorb": markierte Sessions bzw. einzelne Läufe, die in der
// Vergleichsansicht (/vergleich) nebeneinander gestellt werden.
// runIdx === null  -> ganze Session; sonst der Lauf-Index (0-basiert).
export interface CompareRef {
  sessionId: number;
  runIdx: number | null;
  owned?: boolean;   // gehoert mir? (fuer Merge-Angebot in Vergleichen)
  date?: string;     // YYYY-MM-DD (Start), fuer „gleiches Datum"-Merge
  // "neu" = dieselbe Session nach den Brett-Regeln (nur Admin, `?brett=neu`, s. brett_vorschau.py);
  // "v3:<name>" = mit einem v3-Kandidatenmodell gerechnet (nur Admin, `?v3=<name>`, s. api/v3_vorschau.py);
  // "pg" = Pumps/Gleitphasen nach der Pump-/Gleit-Erkennung pg-1 (nur Admin, `?pumpgleit=1`, s. api/pumpgleit_vorschau.py).
  modell?: "neu" | "pg" | `v3:${string}`;
  // Federation (Baustein 5b, 12.11.2026): Partner-Session per UUID (sessionId = 0), Daten aus /api/fed/vergleich.
  fed?: string;
}

const KEY = "foil_compare";
const MAX = 4; // 2–3 sind der Normalfall; etwas Luft nach oben.

export function refKey(r: CompareRef): string {
  return `${r.fed ? "fed:" + r.fed : r.sessionId}:${r.runIdx ?? "s"}${r.modell ? ":" + r.modell : ""}`;
}

function read(): CompareRef[] {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return [];
    const arr = JSON.parse(raw);
    if (!Array.isArray(arr)) return [];
    return arr
      .filter((x) => x && typeof x.sessionId === "number")
      .map((x) => ({ sessionId: x.sessionId, runIdx: x.runIdx ?? null, owned: x.owned, date: x.date,
        ...(typeof x.fed === "string" && /^[A-Za-z0-9._:-]{1,80}$/.test(x.fed) ? { fed: x.fed } : {}),
        ...(x.modell === "neu" || x.modell === "pg" || (typeof x.modell === "string" && /^v3:[a-z0-9_]{1,40}$/.test(x.modell))
          ? { modell: x.modell as CompareRef["modell"] } : {}) }));
  } catch {
    return [];
  }
}

// useSyncExternalStore braucht eine stabile Referenz, solange sich nichts ändert.
let cache: CompareRef[] = read();
const listeners = new Set<() => void>();

function emit() {
  cache = read();
  listeners.forEach((l) => l());
  // Andere Tabs informieren passiert via 'storage'-Event automatisch.
}

function write(list: CompareRef[]) {
  localStorage.setItem(KEY, JSON.stringify(list));
  emit();
}

export function getCompare(): CompareRef[] {
  return cache;
}

export function isInCompare(r: CompareRef): boolean {
  const k = refKey(r);
  return cache.some((x) => refKey(x) === k);
}

// true = hinzugefügt, false = entfernt oder abgelehnt (Korb voll).
export function toggleCompare(r: CompareRef): boolean {
  const k = refKey(r);
  const list = read();
  const idx = list.findIndex((x) => refKey(x) === k);
  if (idx >= 0) {
    list.splice(idx, 1);
    write(list);
    return false;
  }
  if (list.length >= MAX) return false;
  // fed + modell mitnehmen (02.12.2026: Partner-Sessions landeten sonst als #0 im Korb, „no longer available")
  list.push({ sessionId: r.sessionId, runIdx: r.runIdx, owned: r.owned, date: r.date,
    ...(r.fed ? { fed: r.fed } : {}), ...(r.modell ? { modell: r.modell } : {}) });
  write(list);
  return true;
}

export function removeCompare(r: CompareRef) {
  const k = refKey(r);
  write(read().filter((x) => refKey(x) !== k));
}

export function clearCompare() {
  write([]);
}

// Korb komplett ersetzen (z. B. Merge-Vorschlag: genau diese Sessions vorauswaehlen).
export function setCompare(refs: CompareRef[]) {
  write(refs.slice(0, MAX).map((r) => ({ sessionId: r.sessionId, runIdx: r.runIdx ?? null, owned: r.owned, date: r.date,
    ...(r.fed ? { fed: r.fed } : {}), ...(r.modell ? { modell: r.modell } : {}) })));
}

export const COMPARE_MAX = MAX;

// -> ids der zu mergenden Sessions, wenn die Auswahl mergebar ist: nur ganze Sessions
// (keine einzelnen Laeufe), alle EIGENE, gleiches Datum, >=2 verschiedene. Sonst null.
export function mergeableIds(refs: CompareRef[]): number[] | null {
  if (refs.some((r) => r.runIdx != null || r.modell)) return null;
  const ids = [...new Set(refs.map((r) => r.sessionId))];
  if (ids.length < 2) return null;
  if (!refs.every((r) => r.owned && r.date)) return null;
  if (new Set(refs.map((r) => r.date)).size !== 1) return null;
  return ids;
}

// Reaktiver Zugriff: Komponenten re-rendern bei Korb-Änderungen (auch tab-übergreifend).
export function useCompare(): CompareRef[] {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      const onStorage = (e: StorageEvent) => { if (e.key === KEY) emit(); };
      window.addEventListener("storage", onStorage);
      return () => { listeners.delete(cb); window.removeEventListener("storage", onStorage); };
    },
    getCompare,
    getCompare,
  );
}
