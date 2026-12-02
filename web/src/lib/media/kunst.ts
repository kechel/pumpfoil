// Media-Reiter „Kunst" (Jan 29.11.2026, Idee vom 28.11. in docs/TODO.md): die Fahrer sind Pinsel. Ihre Spur malt auf
// eine Leinwand, die NICHT geloescht wird; Farbe aus Tempo/Puls/Pumpfrequenz, Breite aus dem Tempo, jeder Pump ein
// Klecks, Carves spritzen nach aussen, nasse Farbe blutet aus und laeuft in Tropfen, bis sie getrocknet ist.
//
// Deterministisch: die Simulation laeuft in festen Schritten (DT Video-Sekunden) mit eigenem Zufall aus `seed`. Vorschau,
// Video-Export und Druckbild rechnen also dasselbe Bild — auch in anderer Aufloesung (alle Masse relativ zu `basis`).
// Rueckwaerts springen heisst: von vorn neu malen (`bis`).

import { type Clip, clipZuSession } from "./clip";
import { type Lage, type Mehrfach, lageAnwenden } from "./mehrfach";
import { hrColor, rampColor } from "../trackColors";

export type KunstStil = "aquarell" | "oel" | "neon" | "tusche" | "punkte" | "spray";
export type KunstGrund = "papier" | "leinwand" | "weiss" | "schwarz" | "transparent";
export type KunstFarbe = "speed" | "hr" | "pump" | "fahrer";
/** Wohin nasse Farbe laeuft. „aussen" = zur Kurvenaussenseite (auf Geraden nach unten), „wind"/„wellen" = Richtung
 *  aus den Daten der Session (`fliessGrad` im Konstruktor; fehlt sie, nach unten). */
export type KunstRichtung = "unten" | "oben" | "links" | "rechts" | "aussen" | "wind" | "wellen" | "aus";
export type KunstVerlaufQuelle = "aus" | "speed" | "hr" | "pump" | "strecke";
export type KunstForm = "normal" | "spiegel" | "kaleido4" | "kaleido6";

export interface KunstCfg {
  stil: KunstStil;
  grund: KunstGrund;
  farbe: KunstFarbe;
  breite: number;        // Pinselbreite (Faktor 0,4 … 3)
  breiteTempo: boolean;  // schneller = breiter
  deckkraft: number;     // 0,1 … 1
  waessrig: number;      // 0 … 1: wie weit die Farbe ausblutet
  tropfenSpur: number;   // 0 … 1: feine Laeufer gleichmaessig entlang der ganzen Spur (Jan 29.11.)
  tropfenPump: number;   // 0 … 1: dicke Tropfen an den Klecksen der Pumps
  dickeSpur: number;     // Faktor 0,3 … 3: Dicke der Tropfen an der Spur (Jan 29.11.)
  dickePump: number;     // Faktor 0,3 … 3: Dicke der Tropfen an den Pumps
  flaeche: number;       // 0 … 1: die ganze Spur verlaeuft flaechig als Vorhang in Laufrichtung (Jan 29.11.)
  schmieren: number;     // 0 … 1: nasse Farbe wird flaechig in Laufrichtung verschmiert (Jan 29.11.)
  schwere: number;       // 0 … 1: je langsamer ein Tropfen, desto staerker zieht es ihn nach unten (Jan 29.11.)
  fluss: number;         // 0 … 1: wie schnell sie laeuft (0 = zaeh)
  trocknen: number;      // Video-Sekunden, bis Farbe steht
  verblassen: number;    // 0 … 1: aeltere Farbe der Spur wird durchsichtiger
  verblassenTropfen: number; // 0 … 1: Tropfen verblassen (eigene Ebene, Jan 29.11.)
  tropfenFade: "ursprung" | "alter"; // ursprung: jeder Laeufer wird mit Abstand/Zeit vom Ursprung blasser; alter: aeltere Tropfen verblassen
  klecks: boolean;       // jeder Pump ein Klecks
  puls: boolean;         // Breite pulsiert mit dem Puls
  spritzer: boolean;     // Carves spritzen nach aussen
  richtung: KunstRichtung;
  form: KunstForm;
  seed: number;
  fahrerFarben: string[]; // Farbe je Fahrer (1 … 4) bei farbe „fahrer", einstellbar (Jan 29.11.)
  // Fahrerfarbe zusaetzlich aus den Daten veraendern (Jan 29.11.): Quelle -> Anteil 0 … 1, dann entweder Spektrum
  // (Farbton ab der Fahrerfarbe um bis zu `verlaufSpanne` Grad drehen) oder Verlauf zur zweiten Farbe des Fahrers.
  verlaufQuelle: KunstVerlaufQuelle;
  verlaufArt: "spektrum" | "zweite";
  verlaufSpanne: number;  // Grad, nur Spektrum
  fahrerFarben2: string[];
  // Freie Drehung je Lauf in Grad im Uhrzeigersinn, Index = Fahrer-Nr. − 1 (Jan 02.12.2026: „jeden run auch frei rotieren
  // koennen, aehnlich wie im advents event"). Gedreht wird um die Mitte des eigenen Laufs, danach alles gemeinsam eingepasst.
  // Gehoert zur Session, nicht zur Vorlage (MediaKunstVorlagen speichert/laedt es nicht mit).
  drehung?: number[];
}

export const KUNST_DEFAULT: KunstCfg = {
  stil: "aquarell", grund: "papier", farbe: "speed", breite: 1, breiteTempo: true, deckkraft: 0.65,
  waessrig: 0.55, tropfenSpur: 0.3, tropfenPump: 0.4, dickeSpur: 1, dickePump: 1, flaeche: 0, schmieren: 0, schwere: 0.4, fluss: 0.4, trocknen: 6, verblassen: 0, verblassenTropfen: 0, tropfenFade: "ursprung", klecks: true, puls: false, spritzer: true,
  richtung: "unten", form: "normal", seed: 1, fahrerFarben: ["#0891b2", "#db2777", "#d97706", "#7c3aed"],
  verlaufQuelle: "aus", verlaufArt: "zweite", verlaufSpanne: 90, fahrerFarben2: ["#facc15", "#22d3ee", "#dc2626", "#16a34a"], drehung: [0, 0, 0, 0],
};

/** Ein Stil setzt passende Startwerte; danach ist alles einzeln einstellbar. */
export const KUNST_VORLAGEN: Record<KunstStil, Partial<KunstCfg>> = {
  aquarell: { grund: "papier", deckkraft: 0.6, waessrig: 0.6, tropfenSpur: 0.3, tropfenPump: 0.4, fluss: 0.4, breite: 1 },
  oel: { grund: "leinwand", deckkraft: 0.95, waessrig: 0.1, tropfenSpur: 0.05, tropfenPump: 0.1, fluss: 0.15, breite: 1.6 },
  neon: { grund: "schwarz", deckkraft: 0.8, waessrig: 0, tropfenSpur: 0.2, tropfenPump: 0.25, fluss: 0.6, breite: 0.8 },
  tusche: { grund: "papier", deckkraft: 0.9, waessrig: 0.35, tropfenSpur: 0.25, tropfenPump: 0.3, fluss: 0.5, breite: 1 },
  punkte: { grund: "weiss", deckkraft: 0.85, waessrig: 0, tropfenSpur: 0, tropfenPump: 0, fluss: 0.3, breite: 1.2 },
  spray: { grund: "leinwand", deckkraft: 0.8, waessrig: 0.1, tropfenSpur: 0.5, tropfenPump: 0.6, fluss: 0.7, breite: 1.4 },
};

export const KUNST_STILE: KunstStil[] = ["aquarell", "oel", "neon", "tusche", "punkte", "spray"];
export const KUNST_GRUENDE: KunstGrund[] = ["papier", "leinwand", "weiss", "schwarz", "transparent"];
/** Fahrerfarben auf der Leinwand (Fahrer 1 ist im Overlay weiss — auf Papier unsichtbar). */
export const KUNST_FAHRER = ["#0891b2", "#db2777", "#d97706", "#7c3aed"];

const GRUND_FARBE: Record<KunstGrund, string> = { papier: "#f4efe4", leinwand: "#ebe4d4", weiss: "#ffffff", schwarz: "#0a0a0f", transparent: "" };
const DT = 1 / 60;
const MAX_TROPFEN = 1500;
const MAX_NASS = 600;
const MAX_FAHNEN = 1200;

export interface KunstZeit { vor: number; tempo: number }

function zufall(seed: number): () => number {
  let a = (seed * 2654435761) | 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

interface Station { x: number; y: number; v: number; hr: number | null; ph: number | null; d: number; span: number; ts: number }
interface Pinsel {
  nr: number; clip: Clip; delta: number; lage: Lage; tVon: number; tBis: number;
  dreh: { c: number; s: number; cx: number; cy: number } | null;   // freie Drehung um die Laufmitte (cfg.drehung)
  letzt: Station | null; ux: number; uy: number; kruemm: number; tropfAkku: number; fahneVon: [number, number] | null; naechsterPump: number; naechsterCarve: number; phase: number;
}
interface Tropfen { x: number; y: number; dx: number; dy: number; r: number; c: string; alter: number; leben: number; wob: number }
/** Ein Stueck Spur, das als Ganzes in Laufrichtung wandert und dabei eine Flaeche hinter sich faerbt (Vorhang). */
interface Fahne {
  x1: number; y1: number; x2: number; y2: number; gx1: number; gy1: number; gx2: number; gy2: number;
  dx: number; dy: number; w: number; c: string; alter: number; leben: number; tempo: number;
}
interface Nass { x: number; y: number; r: number; c: string; alter: number; leben: number; stufe: number }

function hexRgb(h: string): [number, number, number] {
  const m = /^#?([0-9a-f]{6})$/i.exec(h.trim());
  const n = m ? parseInt(m[1], 16) : 0x22d3ee;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
/** Zwei Farben linear mischen (im RGB-Raum, gamma-korrigiert, damit die Mitte nicht schmutzig dunkel wird). */
function mischen(a: string, b: string, t: number): string {
  const A = hexRgb(a), B = hexRgb(b);
  const m = A.map((x, i) => Math.round(Math.sqrt(x * x * (1 - t) + B[i] * B[i] * t)));
  return `rgb(${m[0]},${m[1]},${m[2]})`;
}
/** Farbton um `grad` drehen, Saettigung und Helligkeit bleiben. */
function farbtonDrehen(hex: string, grad: number): string {
  const [r, g, b] = hexRgb(hex).map((x) => x / 255);
  const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, d = max - min;
  let h = 0, sa = 0;
  if (d > 0) {
    sa = d / (1 - Math.abs(2 * l - 1));
    h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    h *= 60;
  }
  return `hsl(${(((h + grad) % 360) + 360) % 360}, ${Math.round(sa * 100)}%, ${Math.round(l * 100)}%)`;
}

function neueLeinwand(w: number, h: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  return c;
}

export class KunstMaler {
  /** Messanzeige der Vorschau (?perf=1): angelegte/freigegebene Maler seit dem Laden der Seite. */
  static zaehler = { neu: 0, frei: 0 };
  readonly W: number; readonly H: number;
  t = 0;
  private paint: HTMLCanvasElement;
  private p: CanvasRenderingContext2D;
  // Tropfen auf eigener Ebene, damit sie getrennt von der Spur verblassen koennen.
  private tropfBild: HTMLCanvasElement;
  private tp: CanvasRenderingContext2D;
  // Verschmieren: nasse Farbe in kleiner Aufloesung (von Natur aus weich), wird verschoben und blass abgelegt.
  private schmierBild: HTMLCanvasElement;
  private sp: CanvasRenderingContext2D;
  private schmierTmp: HTMLCanvasElement;
  private ablage: HTMLCanvasElement;
  private mitte: [number, number] = [0, 0];
  private nassBox: [number, number, number, number] | null = null;   // Rahmen der nassen Farbe (Pixel der nassen Ebene)
  private sf = 2;   // Verkleinerung der nassen Ebene (~360 px kurze Seite, unabhaengig von der Ausgabegroesse)
  private rnd: () => number;
  private pinsel: Pinsel[] = [];
  private tropfen: Tropfen[] = [];
  private fahnen: Fahne[] = [];
  private nass: Nass[] = [];
  private basis: number;
  private schritte = 0;
  private proj: (x: number, y: number) => [number, number];
  private textur: HTMLCanvasElement | null = null;

  /** `fliessGrad`: Kompassrichtung (0 = Nord, 90 = Ost), WOHIN Wind/Wellen laufen — fuer `richtung` „wind"/„wellen". */
  constructor(private clip: Clip, private mehr: Mehrfach | null, private cfg: KunstCfg, private zeit: KunstZeit, W: number, H: number,
    private fliessGrad: number | null = null) {
    this.W = W; this.H = H;
    KunstMaler.zaehler.neu++;
    this.basis = Math.min(W, H) / 1080;
    this.paint = neueLeinwand(W, H);
    this.p = this.paint.getContext("2d")!;
    this.tropfBild = neueLeinwand(W, H);
    this.tp = this.tropfBild.getContext("2d")!;
    this.sf = Math.max(1.5, Math.min(W, H) / 360);
    this.schmierBild = neueLeinwand(Math.ceil(W / this.sf), Math.ceil(H / this.sf));
    this.sp = this.schmierBild.getContext("2d", { willReadFrequently: true })!;
    this.schmierTmp = neueLeinwand(this.schmierBild.width, this.schmierBild.height);
    this.ablage = neueLeinwand(this.schmierBild.width, this.schmierBild.height);
    this.rnd = zufall(cfg.seed);
    // Lage auf der Leinwand: normal ganz, Spiegel in der linken Haelfte, Kaleidoskop in einem Sektor ueber der Mitte.
    const [x0, y0, x1, y1] = this.bboxGedreht() ?? mehr?.bbox ?? clip.bbox;
    const bw = Math.max(x1 - x0, 1), bh = Math.max(y1 - y0, 1);
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    let mx = W / 2, my = H / 2, s: number;
    const rand = Math.min(W, H) * 0.08;
    if (cfg.form === "spiegel") { mx = W / 4; s = Math.min((W / 2 - rand) / bw, (H - 2 * rand) / bh); }
    else if (cfg.form === "normal") s = Math.min((W - 2 * rand) / bw, (H - 2 * rand) / bh);
    else { const R = Math.min(W, H) / 2 - rand / 2; my = H / 2 - R * 0.42; s = (R * 0.95) / Math.max(bw, bh); }
    this.proj = (x, y) => [mx + (x - cx) * s, my - (y - cy) * s];
    this.mitte = [mx, my];
    this.reset();
  }

  /** Quellen (Hauptfahrer + Mitfahrer) mit ihrem Fenster. */
  private quellen() {
    const keine: Lage = { ox: 0, oy: 0, rot: 0, dx: 0, dy: 0 };
    return this.mehr ? [this.mehr.haupt, ...this.mehr.mit]
      : [{ nr: 1, clip: this.clip, delta: 0, lage: keine, tVon: -Infinity, tBis: Infinity }];
  }

  /** Freie Drehung eines Laufs (cfg.drehung): um die Mitte seiner Punkte im Fenster, nach der Lage. */
  private drehFuer(q: { nr: number; clip: Clip; lage: Lage; tVon: number; tBis: number }): Pinsel["dreh"] {
    const grad = this.cfg.drehung?.[q.nr - 1] ?? 0;
    if (!(((grad % 360) + 360) % 360)) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const p of q.clip.pts) {
      if (p.t < q.tVon || p.t > q.tBis) continue;
      const [x, y] = lageAnwenden(q.lage, p.x, p.y);
      minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    }
    if (!isFinite(minX)) return null;
    const w = (-grad * Math.PI) / 180;       // y zeigt nach Norden: im Uhrzeigersinn = mathematisch negativ
    return { c: Math.cos(w), s: Math.sin(w), cx: (minX + maxX) / 2, cy: (minY + maxY) / 2 };
  }

  private lagePos(pi: { lage: Lage; dreh: Pinsel["dreh"] }, x: number, y: number): [number, number] {
    const [lx, ly] = lageAnwenden(pi.lage, x, y);
    const d = pi.dreh;
    if (!d) return [lx, ly];
    const ux = lx - d.cx, uy = ly - d.cy;
    return [d.cx + d.c * ux - d.s * uy, d.cy + d.s * ux + d.c * uy];
  }

  /** Einpass-Rahmen, wenn mindestens ein Lauf gedreht ist (sonst null = wie bisher mehr.bbox / clip.bbox). */
  private bboxGedreht(): [number, number, number, number] | null {
    const qs = this.quellen().map((q) => ({ ...q, dreh: this.drehFuer(q) }));
    if (!qs.some((q) => q.dreh)) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const q of qs) for (const p of q.clip.pts) {
      if (p.t < q.tVon || p.t > q.tBis) continue;
      const [x, y] = this.lagePos(q, p.x, p.y);
      minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    }
    return isFinite(minX) ? [minX, minY, maxX, maxY] : null;
  }

  private reset() {
    this.t = 0; this.schritte = 0;
    this.rnd = zufall(this.cfg.seed);
    this.p.setTransform(1, 0, 0, 1, 0, 0);
    this.p.clearRect(0, 0, this.W, this.H);
    this.tp.setTransform(1, 0, 0, 1, 0, 0);
    this.tp.clearRect(0, 0, this.W, this.H);
    this.sp.clearRect(0, 0, this.schmierBild.width, this.schmierBild.height);
    this.nassBox = null;
    this.tropfen = []; this.nass = []; this.fahnen = [];
    this.pinsel = this.quellen().map((q) => ({
      nr: q.nr, clip: q.clip, delta: q.delta, lage: q.lage, tVon: q.tVon, tBis: q.tBis, dreh: this.drehFuer(q),
      letzt: null, ux: NaN, uy: NaN, kruemm: 0, tropfAkku: 0, fahneVon: null, naechsterPump: 0, naechsterCarve: 0, phase: 0,
    }));
  }

  /** Bis zur Video-Zeit `tv` malen (rueckwaerts: von vorn). Mit `budgetMs` hoechstens so lange (Vorschau: ein
   *  Sprung im Regler rechnete sonst alle Schritte am Stueck — auf dem Handy sekundenlang, Jan 29.11.: Absturz);
   *  Rueckgabe: Ziel erreicht. */
  bis(tv: number, budgetMs = Infinity): boolean {
    if (tv < this.t - 1e-9) this.reset();
    const ende = budgetMs === Infinity ? Infinity : performance.now() + budgetMs;
    let n = 0;
    while (this.t + DT <= tv + 1e-9) {
      this.schritt();
      if ((++n & 3) === 0 && performance.now() > ende) return this.t + DT > tv + 1e-9;
    }
    return true;
  }

  /** Leinwaende sofort freigeben (iOS gibt Canvas-Speicher sonst spaet zurueck und beendet die Seite). */
  freigeben() {
    KunstMaler.zaehler.frei++;
    for (const c of [this.paint, this.tropfBild, this.schmierBild, this.schmierTmp, this.ablage, this.textur]) {
      if (c) { c.width = 0; c.height = 0; }
    }
    this.tropfen = []; this.fahnen = []; this.nass = [];
  }

  /** Fuer die Messanzeige: lebende Teilchen. */
  stats() { return { tropfen: this.tropfen.length, nass: this.nass.length, fahnen: this.fahnen.length }; }

  /** Hintergrund + Farbe (mit Spiegelung/Kaleidoskop) auf `ctx` bringen; skaliert auf dessen Groesse. */
  blit(ctx: CanvasRenderingContext2D) {
    const W = ctx.canvas.width, H = ctx.canvas.height;
    const dunkel = this.cfg.grund === "schwarz";
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
    // Durchsichtig (29.11.2026): nur die Farbe, fuer PNG mit Alphakanal bzw. WebM zum Ueberlagern im Schnitt.
    ctx.clearRect(0, 0, W, H);
    if (this.cfg.grund !== "transparent") { ctx.fillStyle = GRUND_FARBE[this.cfg.grund]; ctx.fillRect(0, 0, W, H); }
    const tex = this.texturBild();
    if (tex) { const pat = ctx.createPattern(tex, "repeat"); if (pat) { ctx.fillStyle = pat; ctx.fillRect(0, 0, W, H); } }
    ctx.globalCompositeOperation = dunkel || this.cfg.grund === "transparent"
      ? (this.cfg.stil === "neon" ? "lighter" : "source-over")
      : (this.cfg.stil === "aquarell" || this.cfg.stil === "tusche" ? "multiply" : "source-over");
    const k = W / this.W;
    const kopie = (rot: number, spiegel: boolean) => {
      ctx.save();
      ctx.translate(W / 2, H / 2);
      ctx.rotate(rot);
      if (spiegel) ctx.scale(-1, 1);
      ctx.translate(-W / 2, -H / 2);
      ctx.drawImage(this.paint, 0, 0, this.W * k, this.H * k);
      ctx.drawImage(this.tropfBild, 0, 0, this.W * k, this.H * k);
      ctx.restore();
    };
    if (this.cfg.form === "normal") kopie(0, false);
    else if (this.cfg.form === "spiegel") { kopie(0, false); kopie(0, true); }
    else {
      const n = this.cfg.form === "kaleido4" ? 4 : 6;
      for (let i = 0; i < n; i++) kopie((2 * Math.PI * i) / n, i % 2 === 1);
    }
    ctx.restore();
  }

  // ------------------------------------------------------------------ Simulation

  private schritt() {
    const tAlt = this.t;
    this.t += DT;
    this.schritte++;
    const msVon = Math.min(Math.max((tAlt - this.zeit.vor) * 1000 * this.zeit.tempo, 0), this.clip.dauerMs);
    const msBis = Math.min(Math.max((this.t - this.zeit.vor) * 1000 * this.zeit.tempo, 0), this.clip.dauerMs);
    if (msBis > msVon || this.schritte === 1) {
      const ts = clipZuSession(this.clip, msBis);
      for (const pi of this.pinsel) this.malePinsel(pi, ts);
    }
    this.laufen();
    this.vorhang();
    this.schmieren();
    this.ausbluten();
    // Verblassen: alle 15 Schritte ein Stueck Deckkraft weg (feiner waere unter der 8-Bit-Aufloesung), Spur und
    // Tropfen getrennt.
    if (this.schritte % 15 === 0) {
      for (const [p, wert] of [[this.p, this.cfg.verblassen], [this.tp, this.cfg.tropfenFade === "alter" ? this.cfg.verblassenTropfen ?? 0 : 0]] as const) {
        if (!(wert > 0)) continue;
        p.save();
        p.globalCompositeOperation = "destination-out";
        p.globalAlpha = Math.min(0.3, wert * 0.04);
        p.fillStyle = "#000";
        p.fillRect(0, 0, this.W, this.H);
        p.restore();
      }
    }
  }

  private station(pi: Pinsel, ts: number, k: number): Station {
    const pts = pi.clip.pts;
    const a = pts[k], b = pts[Math.min(k + 1, pts.length - 1)];
    let f = 0;
    if (b !== a && b.span === a.span && b.t > a.t) f = Math.min(Math.max((ts - a.t) / (b.t - a.t), 0), 1);
    const [lx, ly] = this.lagePos(pi, a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f);
    const [x, y] = this.proj(lx, ly);
    return { x, y, v: a.v + (b.v - a.v) * f, hr: a.hr, ph: a.ph, d: a.d + (b.d - a.d) * f, span: a.span, ts };
  }

  private malePinsel(pi: Pinsel, tsHaupt: number) {
    const pts = pi.clip.pts;
    let ts1 = tsHaupt + pi.delta;
    if (ts1 < pi.tVon || ts1 < pts[0].t) return;
    ts1 = Math.min(ts1, pi.tBis, pts[pts.length - 1].t);
    const ts0 = pi.letzt?.ts ?? Math.max(pi.tVon, pts[0].t);
    if (ts1 < ts0) return;
    // Alle echten Punkte dazwischen, dann der interpolierte Endpunkt.
    let lo = 0, hi = pts.length - 1;
    while (lo < hi) { const m = (lo + hi + 1) >> 1; if (pts[m].t <= ts0) lo = m; else hi = m - 1; }
    const stationen: Station[] = [];
    for (let k = lo + 1; k < pts.length && pts[k].t < ts1; k++) stationen.push(this.station(pi, pts[k].t, k));
    let ke = lo;
    while (ke + 1 < pts.length && pts[ke + 1].t <= ts1) ke++;
    stationen.push(this.station(pi, ts1, ke));
    for (const s of stationen) {
      const l = pi.letzt;
      if (s.hr != null && l) pi.phase += 2 * Math.PI * (s.hr / 60) * Math.max(0, s.ts - l.ts) / 1000;
      if (l && l.span === s.span) this.strich(pi, l, s);
      else { pi.ux = NaN; pi.uy = NaN; pi.kruemm = 0; pi.fahneVon = null; }   // Pinsel abgesetzt: Kruemmung neu
      pi.letzt = s;
    }
    // Pumps -> Kleckse
    const pp = pi.clip.pumpPos;
    while (pi.naechsterPump < pp.length && pp[pi.naechsterPump].t <= ts1) {
      const q = pp[pi.naechsterPump++];
      if (q.t < ts0 || !this.cfg.klecks) continue;
      const [lx, ly] = this.lagePos(pi, q.x, q.y);
      const [x, y] = this.proj(lx, ly);
      const s = pi.letzt!;
      this.klecks(x, y, this.breite(s, pi) * 1.5, this.farbe(s, pi), pi);
    }
    // Carves -> Spritzer nach aussen
    const cv = pi.clip.carves;
    while (pi.naechsterCarve < cv.length && (cv[pi.naechsterCarve].a + cv[pi.naechsterCarve].b) / 2 <= ts1) {
      const c = cv[pi.naechsterCarve++];
      const mitte = (c.a + c.b) / 2;
      if (mitte < ts0 || !this.cfg.spritzer) continue;
      this.spritzer(pi, c.dir, c.g, mitte);
    }
  }

  private breite(s: Station, pi: Pinsel): number {
    const c = this.clip;
    let w = this.cfg.breite * 7 * this.basis;
    if (this.cfg.breiteTempo) w *= 0.45 + 1.1 * Math.min(Math.max((s.v - c.vLo) / Math.max(c.vHi - c.vLo, 1), 0), 1);
    if (this.cfg.puls && s.hr != null) w *= 1 + 0.3 * Math.sin(pi.phase);
    if (this.cfg.stil === "tusche") w *= 0.7 + 0.6 * this.rnd();
    return Math.max(w, 0.6 * this.basis);
  }

  private farbe(s: Station, pi: Pinsel): string {
    if (this.cfg.stil === "tusche") return this.cfg.grund === "schwarz" ? "#f1f5f9" : "#111827";
    const c = this.clip;
    switch (this.cfg.farbe) {
      case "fahrer": {
        const i = pi.nr - 1, cfg = this.cfg;
        const basis = cfg.fahrerFarben?.[i] ?? KUNST_DEFAULT.fahrerFarben[i % 4];
        const a = this.anteil(s, pi);
        if (a == null) return basis;
        if (cfg.verlaufArt === "spektrum") return farbtonDrehen(basis, a * (cfg.verlaufSpanne ?? 90));
        return mischen(basis, cfg.fahrerFarben2?.[i] ?? KUNST_DEFAULT.fahrerFarben2[i % 4], a);
      }
      case "hr": return s.hr != null ? hrColor(s.hr, [c.hrLo, c.hrHi]) : rampColor(0.5);
      case "pump": return s.ph != null && s.ph > 0 ? rampColor((s.ph - c.phLo) / Math.max(c.phHi - c.phLo, 0.01)) : rampColor(0.1);
      default: return rampColor((s.v - c.vLo) / Math.max(c.vHi - c.vLo, 1));
    }
  }

  /** Anteil 0 … 1 der Verlaufsquelle an dieser Stelle; Strecke je Fahrer bis zu seinem Ende. Tempo/Puls/Pumpfrequenz
   *  auf das 5.–95. Perzentil des Hauptclips (min/max lagen so weit aussen, dass ein Verlauf fast nur eine Farbe zeigte). */
  private anteil(s: Station, pi: Pinsel): number | null {
    const k = (x: number) => Math.min(Math.max(x, 0), 1);
    const sk = this.skalen();
    switch (this.cfg.verlaufQuelle) {
      case "speed": return k((s.v - sk.v[0]) / Math.max(sk.v[1] - sk.v[0], 0.5));
      case "hr": return s.hr != null ? k((s.hr - sk.hr[0]) / Math.max(sk.hr[1] - sk.hr[0], 1)) : null;
      case "pump": return s.ph != null && s.ph > 0 ? k((s.ph - sk.ph[0]) / Math.max(sk.ph[1] - sk.ph[0], 0.01)) : null;
      case "strecke": { const p = pi.clip.pts; return k(s.d / Math.max(p[p.length - 1].d, 1)); }
      default: return null;
    }
  }

  private skalenCache: { v: [number, number]; hr: [number, number]; ph: [number, number] } | null = null;
  private skalen() {
    if (this.skalenCache) return this.skalenCache;
    const p = this.clip.pts;
    const band = (werte: number[], ersatz: [number, number]): [number, number] => {
      const w = werte.filter((x) => Number.isFinite(x) && x > 0).sort((a, b) => a - b);
      if (w.length < 5) return ersatz;
      return [w[Math.floor(w.length * 0.05)], w[Math.min(w.length - 1, Math.floor(w.length * 0.95))]];
    };
    const c = this.clip;
    this.skalenCache = {
      v: band(p.map((x) => x.v), [c.vLo, c.vHi]),
      hr: band(p.map((x) => x.hr ?? NaN), [c.hrLo, c.hrHi]),
      ph: band(p.map((x) => x.ph ?? NaN), [c.phLo, c.phHi]),
    };
    return this.skalenCache;
  }

  private modus(): GlobalCompositeOperation {
    switch (this.cfg.stil) {
      case "aquarell": return "multiply";
      case "neon": return "lighter";
      default: return "source-over";
    }
  }

  private strich(pi: Pinsel, a: Station, b: Station) {
    const p = this.p, cfg = this.cfg;
    const w = this.breite(b, pi), c = this.farbe(b, pi);
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    if (len < 0.01) return;
    // Fahrtrichtung und geglaettete Kruemmung (Winkelsumme der letzten ~60 Bild-Einheiten) fuer „nach aussen".
    const ux = (b.x - a.x) / len, uy = (b.y - a.y) / len;
    const winkel = Number.isNaN(pi.ux) ? 0 : Math.atan2(pi.ux * uy - pi.uy * ux, pi.ux * ux + pi.uy * uy);
    pi.kruemm = pi.kruemm * Math.exp(-len / (60 * this.basis)) + winkel;
    pi.ux = ux; pi.uy = uy;
    p.save();
    p.globalCompositeOperation = this.modus();
    p.lineCap = "round"; p.lineJoin = "round";
    p.strokeStyle = c; p.fillStyle = c;
    const linie = (breite: number, alpha: number) => {
      p.globalAlpha = alpha; p.lineWidth = breite;
      p.beginPath(); p.moveTo(a.x, a.y); p.lineTo(b.x, b.y); p.stroke();
    };
    switch (cfg.stil) {
      case "aquarell":
        // Weicher Rand ohne shadowBlur (der kostet in Software-Canvas das Hundertfache): gestaffelte, blasse Striche.
        if (cfg.waessrig > 0) {
          linie(w * (1 + cfg.waessrig * 1.8), cfg.deckkraft * 0.06);
          linie(w * (1 + cfg.waessrig * 0.9), cfg.deckkraft * 0.1);
        }
        linie(w, cfg.deckkraft * 0.2);
        linie(w * 0.55, cfg.deckkraft * 0.3);
        break;
      case "oel":
        // Relief: dunkle Kante unten rechts, helle Kante oben links, dann die Farbe.
        p.shadowColor = "rgba(0,0,0,0.3)"; p.shadowBlur = 0; p.shadowOffsetX = w * 0.12; p.shadowOffsetY = w * 0.12;
        linie(w, cfg.deckkraft);
        p.shadowColor = "transparent"; p.shadowBlur = 0; p.shadowOffsetX = 0; p.shadowOffsetY = 0;
        p.strokeStyle = "rgba(255,255,255,0.35)";
        p.globalAlpha = cfg.deckkraft * 0.6; p.lineWidth = w * 0.18;
        p.beginPath(); p.moveTo(a.x - w * 0.18, a.y - w * 0.18); p.lineTo(b.x - w * 0.18, b.y - w * 0.18); p.stroke();
        break;
      case "neon":
        // Leuchten aus drei Stufen statt shadowBlur (s. Aquarell).
        linie(w * 2.6, cfg.deckkraft * 0.035);
        linie(w * 1.4, cfg.deckkraft * 0.08);
        linie(w * 0.6, cfg.deckkraft * 0.4);
        p.strokeStyle = "#ffffff";
        linie(w * 0.16, cfg.deckkraft * 0.5);
        break;
      case "tusche":
        linie(w, cfg.deckkraft);
        break;
      case "punkte": {
        const abst = w * 1.3;
        for (let d = 0; d < len; d += abst) {
          const f = d / len, j = (this.rnd() - 0.5) * w * 0.5;
          p.globalAlpha = cfg.deckkraft * (0.7 + 0.3 * this.rnd());
          p.beginPath(); p.arc(a.x + (b.x - a.x) * f + j, a.y + (b.y - a.y) * f - j, w * 0.45, 0, 2 * Math.PI); p.fill();
        }
        break;
      }
      case "spray": {
        const n = Math.ceil((len / this.basis) * 1.2 * cfg.breite);
        for (let i = 0; i < n; i++) {
          const f = this.rnd(), r = w * 1.2 * Math.sqrt(this.rnd()), wi = this.rnd() * 2 * Math.PI;
          p.globalAlpha = cfg.deckkraft * 0.5;
          p.beginPath();
          p.arc(a.x + (b.x - a.x) * f + Math.cos(wi) * r, a.y + (b.y - a.y) * f + Math.sin(wi) * r, this.basis * (0.6 + this.rnd()), 0, 2 * Math.PI);
          p.fill();
        }
        break;
      }
    }
    p.restore();
    if ((cfg.schmieren ?? 0) > 0) {
      const q = this.sp;
      q.save(); q.lineCap = "round"; q.strokeStyle = c; q.globalAlpha = Math.min(1, cfg.deckkraft * 1.2); q.lineWidth = w / this.sf;
      const k = this.sf; q.beginPath(); q.moveTo(a.x / k, a.y / k); q.lineTo(b.x / k, b.y / k); q.stroke(); q.restore();
      this.nassDazu(Math.min(a.x, b.x) / k, Math.min(a.y, b.y) / k, Math.max(a.x, b.x) / k, Math.max(a.y, b.y) / k, w / k);
    }
    // Nasse Farbe merken (blutet aus) und ab und zu einen Tropfen loslassen.
    if (cfg.waessrig > 0 && cfg.stil !== "punkte" && cfg.stil !== "neon" && this.nass.length < MAX_NASS
      && this.rnd() < Math.min(1, len / (w * 2))) {
      this.nass.push({ x: b.x, y: b.y, r: w * 0.6, c, alter: 0, leben: cfg.trocknen * (0.6 + 0.4 * this.rnd()), stufe: 0 });
    }
    // Feine Laeufer entlang der ganzen Spur: gleichmaessig ueber die Strecke verteilt (Akku statt Wuerfeln je Stueck,
    // sonst hinge die Dichte an der Schrittlaenge), duenner und kuerzer als die Pump-Tropfen, eigener Regler.
    if (cfg.tropfenSpur > 0) {
      pi.tropfAkku += (len / this.basis) * cfg.tropfenSpur * 0.06;
      while (pi.tropfAkku >= 1) {
        pi.tropfAkku -= 1;
        const f = this.rnd(), quer = (this.rnd() - 0.5) * w * 0.6;
        this.neuerTropfen(a.x + (b.x - a.x) * f + quer, a.y + (b.y - a.y) * f, w, c, 0.45 * (cfg.dickeSpur ?? 1), 0.6, pi);
      }
    }
    // Flaechig verlaufen (Jan 29.11.: „die gesamte Track flaechendeckend … nicht nur ueber einzelne Drops"): die Spur
    // wird in Stuecke von etwa Pinselbreite geteilt, jedes wandert als Kante in Laufrichtung und faerbt die ueberstrichene
    // Flaeche. Jedes Stueck hat ein eigenes Tempo -> unruhige Vorderkante wie bei echtem Ablaufen.
    const fl = cfg.flaeche ?? 0;
    if (fl > 0 && cfg.richtung !== "aus") {
      if (!pi.fahneVon) pi.fahneVon = [a.x, a.y];
      const [fx, fy] = pi.fahneVon, d = Math.hypot(b.x - fx, b.y - fy);
      if (d >= Math.max(w * 0.9, 4 * this.basis) && this.fahnen.length < MAX_FAHNEN) {
        const [dx, dy] = this.fliessen(pi);
        // 8 % Ueberlappung zum Nachbarstueck, sonst blieben haarfeine Spalten zwischen den Bahnen.
        const ex = (b.x - fx) * 0.04, ey = (b.y - fy) * 0.04;
        const x1 = fx - ex, y1 = fy - ey, x2 = b.x + ex, y2 = b.y + ey;
        this.fahnen.push({
          x1, y1, x2, y2, gx1: x1, gy1: y1, gx2: x2, gy2: y2, dx, dy, w, c, alter: 0,
          leben: cfg.trocknen * (0.3 + 0.9 * fl) * (0.7 + 0.3 * this.rnd()), tempo: 0.55 + 0.45 * this.rnd(),
        });
        pi.fahneVon = [b.x, b.y];
      }
    }
  }

  private klecks(x: number, y: number, w: number, c: string, pi: Pinsel) {
    const p = this.p, cfg = this.cfg;
    p.save();
    p.globalCompositeOperation = this.modus();
    p.fillStyle = c;
    const n = 3 + Math.floor(this.rnd() * 3);
    for (let i = 0; i < n; i++) {
      const r = w * (0.35 + 0.4 * this.rnd()), wi = this.rnd() * 2 * Math.PI, d = w * 0.35 * this.rnd();
      p.globalAlpha = cfg.deckkraft * (cfg.stil === "aquarell" ? 0.3 : 0.75);
      p.beginPath(); p.arc(x + Math.cos(wi) * d, y + Math.sin(wi) * d, r, 0, 2 * Math.PI); p.fill();
    }
    p.restore();
    if ((cfg.schmieren ?? 0) > 0) {
      const q = this.sp;
      q.save(); q.fillStyle = c; q.globalAlpha = Math.min(1, cfg.deckkraft * 1.2);
      q.beginPath(); q.arc(x / this.sf, y / this.sf, (w * 0.7) / this.sf, 0, 2 * Math.PI); q.fill(); q.restore();
      this.nassDazu(x / this.sf, y / this.sf, x / this.sf, y / this.sf, (w * 0.7) / this.sf);
    }
    const dp = cfg.dickePump ?? 1;
    if (this.rnd() < cfg.tropfenPump * 0.8) this.neuerTropfen(x, y, w, c, dp, 1, pi);
    if (this.rnd() < cfg.tropfenPump * 0.3) this.neuerTropfen(x, y, w, c, dp, 1, pi);
    if (cfg.waessrig > 0 && cfg.stil !== "neon" && this.nass.length < MAX_NASS)
      this.nass.push({ x, y, r: w * 0.7, c, alter: 0, leben: cfg.trocknen, stufe: 0 });
  }

  private spritzer(pi: Pinsel, dir: "L" | "R", g: number, mitte: number) {
    const pts = pi.clip.pts;
    const k = (ts: number) => { let lo = 0, hi = pts.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (pts[m].t <= ts) lo = m; else hi = m - 1; } return lo; };
    const a = this.station(pi, mitte - 600, k(mitte - 600)), b = this.station(pi, mitte + 600, k(mitte + 600));
    const m = this.station(pi, mitte, k(mitte));
    let tx = b.x - a.x, ty = b.y - a.y;
    const l = Math.hypot(tx, ty);
    if (l < 0.5) return;
    tx /= l; ty /= l;
    // Bildschirm (y nach unten): rechte Normale = (-ty, tx). Linkskurve -> Fliehkraft nach rechts.
    const nx = dir === "L" ? -ty : ty, ny = dir === "L" ? tx : -tx;
    const w = this.breite(m, pi), c = this.farbe(m, pi);
    const p = this.p;
    p.save();
    p.globalCompositeOperation = this.modus();
    p.fillStyle = c;
    const n = Math.round(6 + Math.min(g, 2) * 10);
    const spritzLaeufer: [number, number][] = [];
    for (let i = 0; i < n; i++) {
      const d = w * (1 + 6 * this.rnd()) * (0.6 + Math.min(g, 2) * 0.5);
      const seit = (this.rnd() - 0.5) * w * 3;
      p.globalAlpha = this.cfg.deckkraft * (0.4 + 0.5 * this.rnd());
      p.beginPath();
      const sx = m.x + nx * d + tx * seit, sy = m.y + ny * d + ty * seit;
      p.arc(sx, sy, w * (0.08 + 0.22 * this.rnd()), 0, 2 * Math.PI);
      p.fill();
      // Ein Teil der Spritzer fliegt als kleiner Laeufer weiter nach aussen; mit Schwerkraft knickt er nach unten ab.
      if (this.rnd() < 0.35) spritzLaeufer.push([sx, sy]);
    }
    p.restore();
    for (const [sx, sy] of spritzLaeufer) this.neuerTropfen(sx, sy, w, c, 0.5, 0.35, pi, [nx, ny]);
  }

  /** `groesse`/`lauf`: Faktoren fuer Dicke und Laufzeit (feine Laeufer der Spur kleiner als Pump-Tropfen). */
  private neuerTropfen(x: number, y: number, w: number, c: string, groesse = 1, lauf = 1, pi: Pinsel | null = null,
    richtung: [number, number] | null = null) {
    if (this.cfg.richtung === "aus" || this.tropfen.length >= MAX_TROPFEN) return;
    const [dx, dy] = richtung ?? this.fliessen(pi);
    this.tropfen.push({
      x, y, dx, dy, r: w * (0.15 + 0.25 * this.rnd()) * groesse, c, alter: 0,
      leben: this.cfg.trocknen * (0.4 + 0.6 * this.rnd()) * lauf, wob: this.rnd() * 10,
    });
  }

  /** Laufrichtung eines neuen Tropfens als Einheitsvektor im Bild (y nach unten). Jeder Tropfen behaelt seine. */
  private fliessen(pi: Pinsel | null): [number, number] {
    switch (this.cfg.richtung) {
      case "oben": return [0, -1];
      case "links": return [-1, 0];
      case "rechts": return [1, 0];
      case "aussen":
        // Rechtskurve im Bild (Winkel > 0) -> aussen ist links der Fahrtrichtung (uy, -ux); Linkskurve umgekehrt.
        if (pi && Math.abs(pi.kruemm) > 0.15) return pi.kruemm > 0 ? [pi.uy, -pi.ux] : [-pi.uy, pi.ux];
        return [0, 1];
      case "wind": case "wellen":
        if (this.fliessGrad == null) return [0, 1];
        { const g = (this.fliessGrad * Math.PI) / 180; return [Math.sin(g), -Math.cos(g)]; }   // Norden ist oben
      default: return [0, 1];
    }
  }

  /** Deckkraft-Faktor eines Laeufers an der Stelle `anteil` (0 = Ursprung, 1 = trocken/Ende) bei „verblasst zum Ende". */
  private tropfAlpha(anteil: number): number {
    if (this.cfg.tropfenFade === "alter") return 1;
    // Wurzel: blasst frueh merklich ab (die runden Enden aufeinanderfolgender Stuecke ueberlappen und decken sonst nach).
    return Math.max(0, 1 - (this.cfg.verblassenTropfen ?? 0) * Math.sqrt(anteil));
  }

  /** Tropfen laufen in ihre Richtung, werden langsamer und duenner, bis sie trocken sind. */
  private laufen() {
    if (!this.tropfen.length) return;
    const p = this.tp;
    p.save();
    p.globalCompositeOperation = this.modus();
    p.lineCap = "round";
    const bleiben: Tropfen[] = [];
    const fadeUrsprung = this.cfg.tropfenFade !== "alter" && (this.cfg.verblassenTropfen ?? 0) > 0;
    for (const t of this.tropfen) {
      t.alter += DT;
      const rest = 1 - t.alter / t.leben;
      if (rest <= 0) {
        // Perle am Ende
        p.fillStyle = t.c; p.globalAlpha = this.cfg.deckkraft * 0.7 * this.tropfAlpha(1);
        p.beginPath(); p.arc(t.x, t.y, t.r * 1.1, 0, 2 * Math.PI); p.fill();
        continue;
      }
      // Schwerkraft (29.11.2026): je langsamer der Tropfen (rest -> 0), desto mehr dreht seine Richtung nach unten und
      // desto weniger bremst er — Laeufer nach aussen/mit dem Wind knicken so im Bogen ab.
      const sw = this.cfg.schwere ?? 0, zug = sw * (1 - rest) ** 0.7;
      let rx = t.dx * (1 - zug), ry = t.dy * (1 - zug) + zug;
      const rl = Math.hypot(rx, ry) || 1; rx /= rl; ry /= rl;
      const v = this.basis * 70 * (0.15 + this.cfg.fluss * 1.6) * rest * (1 + sw * (1 - rest) * 1.5) * (t.r / (2 * this.basis)) ** 0.5;
      const quer = Math.sin(t.alter * 3 + t.wob) * 0.15;
      const nx = t.x + (rx - ry * quer) * v * DT, ny = t.y + (ry + rx * quer) * v * DT;
      p.strokeStyle = t.c;
      p.globalAlpha = this.cfg.deckkraft * (this.cfg.stil === "aquarell" ? 0.45 : 0.85) * this.tropfAlpha(1 - rest);
      p.lineWidth = Math.max(t.r * 2 * (0.4 + 0.6 * rest), 0.5 * this.basis);
      // Beim Verblassen zum Ende gerade Enden: die Stuecke sind kuerzer als breit, runde Enden ueberlappten und deckten nach.
      p.lineCap = fadeUrsprung ? "butt" : "round";
      p.beginPath(); p.moveTo(t.x, t.y); p.lineTo(nx, ny); p.stroke();
      t.x = nx; t.y = ny;
      bleiben.push(t);
    }
    this.tropfen = bleiben;
    p.restore();
  }

  /** Vorhang: jedes Spurstueck wandert wie ein Tropfen (Richtung, Schwerkraft, Verblassen), gezeichnet wird die
   *  ueberstrichene Flaeche als Viereck. Nur alle 6 Schritte (und am Ende) — weniger Naehte, weniger Arbeit. */
  private vorhang() {
    if (!this.fahnen.length) return;
    const p = this.tp, cfg = this.cfg;
    const zeichnen = this.schritte % 6 === 0;
    const grund = cfg.deckkraft * (cfg.stil === "aquarell" ? 0.4 : 0.38) * (0.4 + 0.6 * (cfg.flaeche ?? 0));
    p.save();
    p.globalCompositeOperation = this.modus();
    const bleiben: Fahne[] = [];
    const sw = cfg.schwere ?? 0;
    for (const f of this.fahnen) {
      f.alter += DT;
      const rest = Math.max(0, 1 - f.alter / f.leben);
      const zug = sw * (1 - rest) ** 0.7;
      let rx = f.dx * (1 - zug), ry = f.dy * (1 - zug) + zug;
      const rl = Math.hypot(rx, ry) || 1; rx /= rl; ry /= rl;
      const v = this.basis * 70 * (0.15 + cfg.fluss * 1.6) * rest * (1 + sw * (1 - rest) * 1.5) * f.tempo * (f.w / (6 * this.basis)) ** 0.3;
      const mx = rx * v * DT, my = ry * v * DT;
      f.x1 += mx; f.y1 += my; f.x2 += mx; f.y2 += my;
      const fertig = rest <= 0;
      if (zeichnen || fertig) {
        p.fillStyle = f.c;
        p.globalAlpha = grund * (0.35 + 0.65 * rest) * this.tropfAlpha(1 - rest);
        p.beginPath();
        p.moveTo(f.gx1, f.gy1); p.lineTo(f.gx2, f.gy2); p.lineTo(f.x2, f.y2); p.lineTo(f.x1, f.y1);
        p.closePath(); p.fill();
        f.gx1 = f.x1; f.gy1 = f.y1; f.gx2 = f.x2; f.gy2 = f.y2;
      }
      if (fertig) {
        // Getrocknete Vorderkante: etwas dunklerer Rand wie beim Aquarell.
        p.strokeStyle = f.c; p.lineCap = "round";
        p.globalAlpha = grund * 0.9 * this.tropfAlpha(1);
        p.lineWidth = Math.max(f.w * 0.12, 0.8 * this.basis);
        p.beginPath(); p.moveTo(f.x1, f.y1); p.lineTo(f.x2, f.y2); p.stroke();
        continue;
      }
      bleiben.push(f);
    }
    this.fahnen = bleiben;
    p.restore();
  }

  /** Verschmieren (Jan 29.11.: „Verschmieren, nicht nur Drops, flaechendeckend"): die nasse Ebene wandert alle 8
   *  Schritte ein Stueck in Laufrichtung (Bruchteil-Pixel in halber Aufloesung -> weich, zweifach versetzt gezogen ->
   *  verwischt), trocknet mit `trocknen` ab; die ueberstrichene Flaeche wird jedes Mal auf die Spur-Ebene gelegt. „Nach aussen" schmiert
   *  strahlenfoermig von der Mitte der Spur weg; Schwerkraft zieht bei allen Richtungen ausser unten etwas nach unten. */
  private schmieren() {
    const st = this.cfg.schmieren ?? 0;
    if (!(st > 0) || this.cfg.richtung === "aus" || this.schritte % 8 !== 0) return;
    const cfg = this.cfg, q = this.sp, w2 = this.schmierBild.width, h2 = this.schmierBild.height;
    const schritt = 8 * DT;
    // Nass bleibt ~ein Viertel von `trocknen`; in der Zeit soll die Farbe bei voller Staerke ~die ganze kurze
    // Bildseite weit geschmiert sein (Zielweite / Lebensdauer bis zur Abschneide-Schwelle, ~1,5 Zeitkonstanten).
    const tau = Math.max(cfg.trocknen * 0.25, 0.4);
    const weite = (Math.min(w2, h2) * (0.06 + 0.9 * st) * (0.5 + cfg.fluss)) / 1.5;
    const v = (weite / tau) * schritt;   // in Pixeln der nassen Ebene
    const sw = cfg.schwere ?? 0;
    // Versatz um den Bruchteil `f` des Weges in diesem Takt (nach aussen: strahlenfoermig um die Mitte der Spur).
    let [dx, dy] = this.fliessen(null);
    if (cfg.richtung !== "unten" && cfg.richtung !== "aussen") { dx *= 1 - sw * 0.6; dy = dy * (1 - sw * 0.6) + sw * 0.6; }
    const versetzt = (c: CanvasRenderingContext2D, f: number) => {
      if (cfg.richtung === "aussen") {
        const k = 1 + (v * f) / (Math.min(w2, h2) * 0.35), mx = this.mitte[0] / this.sf, my = this.mitte[1] / this.sf;
        c.translate(mx, my + v * f * sw); c.scale(k, k); c.translate(-mx, -my);
      } else c.translate(dx * v * f, dy * v * f);
    };
    // Nur im Rahmen der nassen Farbe arbeiten (alter Rahmen + wohin er in diesem Takt wandert) — sonst kostete jeder
    // Takt Vollbild-Operationen, obwohl meist nur ein kleiner Fleck nass ist.
    const box = this.nassBox;
    if (!box) return;
    const ecken = (f: number): number[] => {
      if (cfg.richtung === "aussen") {
        const k = 1 + (v * f) / (Math.min(w2, h2) * 0.35), mx = this.mitte[0] / this.sf, my = this.mitte[1] / this.sf;
        return [mx + (box[0] - mx) * k, my + v * f * sw + (box[1] - my) * k, mx + (box[2] - mx) * k, my + v * f * sw + (box[3] - my) * k];
      }
      return [box[0] + dx * v * f, box[1] + dy * v * f, box[2] + dx * v * f, box[3] + dy * v * f];
    };
    const e = ecken(1);
    const ax = Math.max(0, Math.floor(Math.min(box[0], e[0]) - 2)), ay = Math.max(0, Math.floor(Math.min(box[1], e[1]) - 2));
    const aw = Math.min(w2, Math.ceil(Math.max(box[2], e[2]) + 2)) - ax, ah = Math.min(h2, Math.ceil(Math.max(box[3], e[3]) + 2)) - ay;
    if (aw <= 0 || ah <= 0) { this.nassBox = null; return; }
    const bx = Math.max(0, Math.floor(box[0])), by = Math.max(0, Math.floor(box[1]));
    const bw = Math.min(w2, Math.ceil(box[2]) + 1) - bx, bh = Math.min(h2, Math.ceil(box[3]) + 1) - by;
    if (bw <= 0 || bh <= 0) { this.nassBox = null; return; }
    // Stand vor dem Takt nach tmp (nur der Rahmen; ausserhalb ist tmp veraltet und wird nie gelesen).
    const t = this.schmierTmp.getContext("2d")!;
    t.clearRect(bx, by, bw, bh); t.drawImage(this.schmierBild, bx, by, bw, bh, bx, by, bw, bh);
    const kopie = (c: CanvasRenderingContext2D, f: number, al: number) => {
      c.save(); c.globalAlpha = al; versetzt(c, f); c.drawImage(this.schmierTmp, bx, by, bw, bh, bx, by, bw, bh); c.restore();
    };
    // Ablage: die ganze ueberstrichene Flaeche in Teilschritten (<= 1,2 px), sonst bleiben einzelne „Echo"-Linien.
    // Menge je Takt mit dem Weg skaliert (bezogen auf die halbe Pinselbreite) -> gleich satt bei jedem Tempo.
    const n = Math.min(16, Math.max(1, Math.ceil(v / 1.2)));
    const menge = (0.4 + 0.6 * st) * (cfg.stil === "aquarell" ? 0.45 : 0.55) * Math.min(1, v / Math.max((this.basis * 6) / this.sf, 0.5));
    const ab = this.ablage.getContext("2d")!;
    ab.clearRect(ax, ay, aw, ah);
    for (let k = 1; k <= n; k++) kopie(ab, k / n, Math.min(1, (menge * 2) / n));
    // Nasse Ebene weiterschieben: Zwischen- + Hauptkopie zusammen = `halt` (bei blasser Farbe addieren sich die Kopien;
    // mehr als `halt` in Summe, und blasse Farbe trocknet nie, sondern waechst).
    const halt = Math.exp(-schritt / tau), zw = 0.35 * halt, haupt = halt - zw;
    q.clearRect(ax, ay, aw, ah);
    kopie(q, 0.5, zw); kopie(q, 1, haupt);
    // Blasse Reste hart abschneiden: in 8 Bit (vormultipliziert) verlieren fast durchsichtige Pixel ihre Farbe und
    // wuerden als graue/schwarze Fahnen immer wieder abgelegt. Dabei den neuen Rahmen bestimmen.
    const bild = q.getImageData(ax, ay, aw, ah), d = bild.data;
    let x0 = Infinity, y0 = Infinity, x1 = -1, y1 = -1;
    for (let i = 3, px = 0; i < d.length; i += 4, px++) {
      if (d[i] < 28) { d[i] = 0; continue; }
      const x = px % aw, y = (px / aw) | 0;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    q.putImageData(bild, ax, ay);
    this.nassBox = x1 < 0 ? null : [ax + x0, ay + y0, ax + x1 + 1, ay + y1 + 1];
    const p = this.p, k = this.sf;
    p.save();
    p.globalCompositeOperation = this.modus();
    p.imageSmoothingEnabled = true;
    p.drawImage(this.ablage, ax, ay, aw, ah, ax * k, ay * k, aw * k, ah * k);
    p.restore();
  }

  private nassDazu(x0: number, y0: number, x1: number, y1: number, rand: number) {
    const b = this.nassBox;
    const n: [number, number, number, number] = [x0 - rand, y0 - rand, x1 + rand, y1 + rand];
    this.nassBox = b ? [Math.min(b[0], n[0]), Math.min(b[1], n[1]), Math.max(b[2], n[2]), Math.max(b[3], n[3])] : n;
  }

  /** Nasse Stellen breiten sich in vier Stufen weich aus (Aquarell-Rand), dann bleiben sie stehen. */
  private ausbluten() {
    if (!this.nass.length) return;
    const p = this.p;
    p.save();
    p.globalCompositeOperation = this.modus();
    const bleiben: Nass[] = [];
    for (const n of this.nass) {
      n.alter += DT;
      const ziel = Math.min(4, Math.floor((n.alter / n.leben) * 4));
      while (n.stufe < ziel) {
        n.stufe++;
        const r = n.r * (1 + this.cfg.waessrig * 0.9 * n.stufe);
        const g = p.createRadialGradient(n.x, n.y, r * 0.2, n.x, n.y, r);
        g.addColorStop(0, n.c);
        g.addColorStop(1, "rgba(0,0,0,0)");
        p.fillStyle = g;
        p.globalAlpha = this.cfg.deckkraft * this.cfg.waessrig * 0.12;
        p.beginPath(); p.arc(n.x, n.y, r, 0, 2 * Math.PI); p.fill();
      }
      if (n.stufe < 4) bleiben.push(n);
    }
    this.nass = bleiben;
    p.restore();
  }

  /** Papier-Koernung bzw. Leinwand-Gewebe als Kachel (einmal je Maler, eigener Zufall -> immer gleich). */
  private texturBild(): HTMLCanvasElement | null {
    if (this.cfg.grund !== "papier" && this.cfg.grund !== "leinwand") return null;
    if (this.textur) return this.textur;
    const n = 256, c = neueLeinwand(n, n), x = c.getContext("2d")!;
    const r = zufall(7);
    if (this.cfg.grund === "papier") {
      for (let i = 0; i < 2600; i++) {
        x.fillStyle = r() < 0.5 ? "rgba(0,0,0,0.035)" : "rgba(255,255,255,0.05)";
        x.fillRect(r() * n, r() * n, 1 + r() * 2, 1 + r() * 2);
      }
    } else {
      for (let i = 0; i < n; i += 4) {
        x.fillStyle = `rgba(0,0,0,${0.03 + r() * 0.03})`; x.fillRect(0, i, n, 1.5);
        x.fillStyle = `rgba(0,0,0,${0.03 + r() * 0.03})`; x.fillRect(i, 0, 1.5, n);
      }
    }
    this.textur = c;
    return c;
  }
}
