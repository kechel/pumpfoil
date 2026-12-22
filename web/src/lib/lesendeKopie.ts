// Lesende Kopie — Seitenteil (docs/ERSATZ-SERVER.md, „Lesende Kopie (Web und Handy-Apps)").
//
// Die Umschaltung selbst sitzt im Service Worker (public/kopie-sw.js). Die Seite
//   - holt die Adressen der Kopien (`GET /api/ersatz-lesen`) beim Start und dann hoechstens alle 6 h, solange der
//     Hauptserver antwortet, merkt sie sich (localStorage) und gibt sie dem Service Worker;
//   - meldet ihm Fehlschlaege des Hauptservers (Netzfehler, Zeitueberschreitung, 5xx — nicht 4xx);
//   - hoert, ob er im Kopie-Modus ist, und zeigt dann Leiste und Hinweise (components/KopieHinweise.tsx).
// Ist die Liste leer (Normalfall), schickt die Seite dem Service Worker nichts ausser der leeren Liste beim Start.
import { useSyncExternalStore } from "react";

const LISTE_KEY = "foil_ersatz_lesen";       // { liste: string[], geholt: ms }
const MODUS_KEY = "foil_kopie_modus";        // "1" solange der Service Worker im Kopie-Modus ist (fuer den Kaltstart)
const ABRUF_MS = 6 * 3600 * 1000;
const FRIST_MS = 20 * 1000;                  // so lange ohne Antwort = Zeitueberschreitung (nur GET)
const PRUEF_MS = 60 * 1000;

type Gemerkt = { liste: string[]; geholt: number };
/** `von` = Name des Hauptservers, wenn diese Seite SELBST die Kopie ist (Ersatzserver direkt aufgerufen, 22.12.2026). */
export type KopieZustand = { kopie: boolean; stand: string; von: string };

// Die Leiste erscheint erst, wenn der Service Worker den Modus bestaetigt (oder eine Antwort `X-Nur-Lesen` traegt). Der
// gemerkte Modus dient nur dem Kopfzeilen-Hinweis fuer den Kaltstart, bis die erste Rueckmeldung da ist.
let zustand: KopieZustand = { kopie: false, stand: "", von: "" };
let vermutet = lesen(MODUS_KEY) === "1";
const hoerer = new Set<() => void>();
let gestartet = false;
let fehlerGemeldet = false;
let letzteMeldung = 0;
let pruefUhr: ReturnType<typeof setInterval> | null = null;

function lesen(k: string): string | null {
  try { return localStorage.getItem(k); } catch { return null; }
}
function schreiben(k: string, v: string | null) {
  try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* privates Fenster */ }
}
function gemerkt(): Gemerkt | null {
  try {
    const g = JSON.parse(lesen(LISTE_KEY) || "null");
    return g && Array.isArray(g.liste) ? g : null;
  } catch { return null; }
}

function sw(): ServiceWorker | null {
  return (typeof navigator !== "undefined" && navigator.serviceWorker?.controller) || null;
}
function senden(d: Record<string, unknown>) {
  try { sw()?.postMessage(d); } catch { /* ohne Service Worker: nichts zu tun */ }
}

function setzen(neu: Partial<KopieZustand>) {
  vermutet = false;
  const z = { ...zustand, ...neu };
  schreiben(MODUS_KEY, z.kopie ? "1" : null);
  if (z.kopie === zustand.kopie && z.stand === zustand.stand && z.von === zustand.von) return;
  zustand = z;
  // Solange die Kopie gilt: jede Minute den Service Worker an die Rueckfrage beim Hauptserver erinnern (sein eigener
  // Takt endet, wenn der Browser ihn schlafen legt).
  if (z.kopie && !z.von && !pruefUhr) pruefUhr = setInterval(() => senden({ typ: "kopie-pruefen" }), PRUEF_MS);
  if (!z.kopie && pruefUhr) { clearInterval(pruefUhr); pruefUhr = null; }
  hoerer.forEach((h) => h());
}

/** Gibt es ueberhaupt eine Kopie? Ohne Liste meldet die Seite nichts. */
function hatListe(): boolean {
  return (gemerkt()?.liste.length ?? 0) > 0;
}

async function listeHolen() {
  if (zustand.kopie) return;
  try {
    const res = await fetch("/api/ersatz-lesen", { cache: "no-store" });
    // Antwort der Kopie selbst (kennt keine Kopien) oder Fehler: nichts aendern.
    if (!res.ok || res.headers.get("X-Nur-Lesen")) return;
    const d = await res.json();
    const liste = (Array.isArray(d?.lesen) ? d.lesen : []).filter((u: unknown) => typeof u === "string" && u.startsWith("https://")).slice(0, 3);
    if (liste.length) schreiben(LISTE_KEY, JSON.stringify({ liste, geholt: Date.now() }));
    else schreiben(LISTE_KEY, null);                 // leer = vergessen
    senden({ typ: "kopie-liste", liste });
  } catch { /* Hauptserver weg: die gemerkte Liste bleibt */ }
}

/** Einmal beim App-Start (main.tsx). */
export function kopieStarten() {
  if (gestartet || typeof window === "undefined") return;
  gestartet = true;
  const sw0 = navigator.serviceWorker;
  if (sw0) {
    sw0.addEventListener("message", (e: MessageEvent) => {
      const d = e.data;
      if (zustand.von) return;                       // die Seite selbst ist die Kopie: der Service Worker weiss davon nichts
      if (d && d.typ === "kopie-zustand") setzen({ kopie: !!d.kopie, stand: typeof d.stand === "string" ? d.stand : "" });
    });
    const melden = () => {
      const g = gemerkt();
      if (g) senden({ typ: "kopie-liste", liste: g.liste });
      senden({ typ: "kopie-status" });
    };
    melden();
    sw0.addEventListener("controllerchange", melden);
  }
  // Ohne steuernden Service Worker (erster Besuch, Entwicklung) gibt es keinen Kopie-Modus.
  if (!sw()) setzen({ kopie: false });
  listeHolen();
  setInterval(() => {
    const g = gemerkt();
    if (!g || Date.now() - g.geholt > ABRUF_MS) listeHolen();
  }, 30 * 60 * 1000);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && zustand.kopie) senden({ typ: "kopie-pruefen" });
  });
}

/** Der Hauptserver ist gescheitert (Netzfehler, Zeitueberschreitung, 5xx). Hoechstens alle 2 s eine Meldung. */
export function kopieFehlschlag() {
  if (zustand.kopie || !hatListe() || (typeof navigator !== "undefined" && navigator.onLine === false)) return;
  const t = Date.now();
  if (t - letzteMeldung < 2000) return;
  letzteMeldung = t;
  fehlerGemeldet = true;
  senden({ typ: "kopie-fehler" });
}

/** Eine Antwort ist da. Traegt sie `X-Nur-Lesen`, kommt sie von der Kopie; sonst hat der Hauptserver geantwortet. */
export function kopieAntwort(res: Response) {
  const stand = res.headers.get("X-Nur-Lesen");
  if (stand) {
    const von = res.headers.get("X-Nur-Lesen-Von") || "";
    setzen({ kopie: true, stand: stand === "1" ? zustand.stand : stand, von: von && von !== window.location.host ? von : "" });
    return;
  }
  if (zustand.von) setzen({ kopie: false, stand: "", von: "" });      // nach dem Umschalten: jetzt das Original
  if (res.status >= 500) { kopieFehlschlag(); return; }
  if (fehlerGemeldet) { fehlerGemeldet = false; senden({ typ: "kopie-ok" }); }
}

/** Zeitueberschreitung beobachten, ohne die Anfrage abzubrechen: `fertig()` aufrufen, sobald sie zurueck ist. */
export function kopieFrist(): () => void {
  const uhr = setTimeout(kopieFehlschlag, FRIST_MS);
  return () => clearTimeout(uhr);
}

/** Kopfzeile fuer den Kaltstart des Service Workers (s. kopie-sw.js), nur im Kopie-Modus. */
export function kopieKopf(): Record<string, string> {
  return (zustand.kopie && !zustand.von) || vermutet ? { "X-Foil-Kopie": "1" } : {};
}

/** Ist das ein von der Kopie (bzw. dem Service Worker) gesperrter Schreibversuch? */
export function istNurLesen(status: number, text: string): boolean {
  if (status !== 503) return false;
  try { return JSON.parse(text)?.nur_lesen === true; } catch { return false; }
}

// Text des Hinweises; components/KopieHinweise.tsx setzt ihn in der Sprache der Seite (hier gibt es kein t()).
let hinweisText = () => "Gerade nur lesend.";
export function setzeNurLesenText(f: () => string) { hinweisText = f; }

/** Kurzen Hinweis zeigen (components/KopieHinweise.tsx hoert auf das Ereignis); gibt seinen Text zurueck. */
export function nurLesenMelden(): string {
  setzen({ kopie: true });
  window.dispatchEvent(new Event("foil:nur-lesen"));
  return hinweisText();
}

/** Fehler eines gesperrten Schreibversuchs. Name bleibt „Error", damit Anzeigen wie `String(e)` nur den Hinweis zeigen. */
export class NurLesenFehler extends Error {
  readonly nurLesen = true;
}

export function kopieZustand(): KopieZustand { return zustand; }

export function useKopie(): KopieZustand {
  return useSyncExternalStore(
    (h) => { hoerer.add(h); return () => { hoerer.delete(h); }; },
    () => zustand,
  );
}
