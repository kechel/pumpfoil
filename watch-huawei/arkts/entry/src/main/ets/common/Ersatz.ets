/*
 * Ersatz-Server fuer Uploads (docs/ERSATZ-SERVER.md, 01.12.2026) — der reine Teil, OHNE Geraete-APIs,
 * damit test/arkts-ersatz.test.mjs ihn mit tsc in Node pruefen kann. Netz in Direkt.ets, Ablauf in
 * Recorder.ets (hochladen). Vorbild: android/app/…/ErsatzServer.kt.
 *
 * Unsichtbar im Hintergrund: ist der Hauptserver wiederholt nicht erreichbar, der Ersatz aber schon, geht der
 * Upload an den Ersatz; der liefert ihn spaeter nach. Keine Anzeige, keine Einstellung.
 * - Die Liste (`fb` in /api/devices/config, nur mit `fb=1` angefragt) wird dauerhaft gemerkt (ersatz.json) —
 *   ist der Hauptserver weg, kommt auch keine neue Konfiguration. Eine Konfiguration ohne `fb` loescht sie.
 * - Beginn der laufenden Fehlschlag-Serie ebenso dauerhaft (die Uhr-App ist oft nur kurz offen).
 * - Der Ersatz bekommt NIE das Geraete-Token, nur die Kopfzeile k: v aus `fb`.
 */

export const MIN_SERIE_MS: number = 10 * 60 * 1000;   // Serie muss so lange laufen (auch ueber App-Starts)
export const NOCHMAL_MS: number = 30 * 1000;          // Hauptserver danach noch einmal versuchen
export const AKTIV_MS: number = 10 * 60 * 1000;      // angenommener Ersatz: so lange ohne Pruefung/Wartezeit
export const PRUEF_MS: number = 5000;                 // Wartezeit fuer die Erreichbarkeit eines Ersatzes
const MAX_ERSATZ: number = 3;
const INGEST: string = '/api/ingest';

export interface Fb {
  u: string[];     // Basisadressen, ersetzen ".../api/ingest"
  c?: string[];    // je Ersatz: GET, 200 = erreichbar
  k?: string;      // Kopfzeile …
  v?: string;      // … und ihr Wert, bei jedem Aufruf an einen Ersatz
}

interface FbHuelle {
  fb?: Fb | null;
}

/** Dauerhaft in ersatz.json: Liste (oder null) und Beginn der Fehlschlag-Serie (0 = keine). */
export interface ErsatzDatei {
  fb: Fb | null;
  seit: number;
}

/** `fb` aus einer Antwort von /api/devices/config; null, wenn keins (oder unbrauchbar) mitkam. */
export function fbAusKonfig(text: string): Fb | null {
  let h: FbHuelle;
  try {
    h = JSON.parse(text) as FbHuelle;
  } catch (e) {
    return null;
  }
  if (h === null || typeof h !== 'object' || h.fb === undefined || h.fb === null) {
    return null;
  }
  return fbPruefen(h.fb);
}

/** Nur brauchbare Eintraege (Adresse als Text), hoechstens 3; null, wenn keiner bleibt. */
function fbPruefen(f: Fb): Fb | null {
  if (typeof f !== 'object' || !Array.isArray(f.u)) {
    return null;
  }
  const u: string[] = [];
  const c: string[] = [];
  for (let i = 0; i < f.u.length && u.length < MAX_ERSATZ; i++) {
    if (typeof f.u[i] !== 'string' || f.u[i] === '') {
      continue;
    }
    u.push(f.u[i]);
    const p: string = Array.isArray(f.c) && typeof f.c[i] === 'string' ? f.c[i] : '';
    c.push(p);
  }
  if (u.length === 0) {
    return null;
  }
  const aus: Fb = {
    u: u, c: c,
    k: typeof f.k === 'string' ? f.k : '',
    v: typeof f.v === 'string' ? f.v : ''
  };
  return aus;
}

/** ersatz.json lesen; kaputt oder fehlend = nichts gemerkt. */
export function dateiLesen(text: string | null): ErsatzDatei {
  const leer: ErsatzDatei = { fb: null, seit: 0 };
  if (text === null) {
    return leer;
  }
  try {
    const d: ErsatzDatei = JSON.parse(text) as ErsatzDatei;
    const fb: Fb | null = d.fb !== undefined && d.fb !== null ? fbPruefen(d.fb) : null;
    const aus: ErsatzDatei = { fb: fb, seit: typeof d.seit === 'number' && d.seit > 0 ? d.seit : 0 };
    return aus;
  } catch (e) {
    return leer;
  }
}

/** Zaehlt als „Hauptserver nicht erreichbar": Netzfehler/Zeitueberschreitung (0) oder 5xx — nicht 4xx. */
export function zaehlt(code: number): boolean {
  return code === 0 || code >= 500;
}

export function serieLangGenug(seit: number, jetzt: number): boolean {
  return seit > 0 && jetzt - seit >= MIN_SERIE_MS;
}

/** Nur Ingest-Aufrufe gehen an einen Ersatz (nie Konfiguration, Kopplung, Position …). */
export function ausweichbar(pfad: string): boolean {
  return pfad.startsWith(INGEST + '/') && !pfad.endsWith('/analyze');
}

/** Adresse beim Ersatz: Basis + Pfad ohne "/api/ingest" (gleiche Endungen wie beim Hauptserver). */
export function ersatzUrl(basis: string, pfad: string): string {
  return basis + (pfad.startsWith(INGEST) ? pfad.substring(INGEST.length) : pfad);
}

/** Kopfzeilen fuer einen Ersatz: JSON + k: v. Das Geraete-Token geht NIE mit. */
export function ersatzKopf(fb: Fb): Record<string, string> {
  const h: Record<string, string> = {};
  h['Content-Type'] = 'application/json';
  const k: string = fb.k !== undefined ? fb.k : '';
  if (k !== '' && k.toLowerCase() !== 'x-device-token') {
    h[k] = fb.v !== undefined ? fb.v : '';
  }
  return h;
}

/** Pruef-Adresse des i-ten Ersatzes ('' = keine angegeben, gilt als erreichbar wie in ErsatzServer.kt). */
export function pruefUrl(fb: Fb, i: number): string {
  return fb.c !== undefined && i < fb.c.length ? fb.c[i] : '';
}
