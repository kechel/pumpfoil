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
export type KunstGrund = "papier" | "leinwand" | "weiss" | "schwarz";
export type KunstFarbe = "speed" | "hr" | "pump" | "fahrer";
export type KunstRichtung = "unten" | "oben" | "links" | "rechts" | "aus";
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
  fluss: number;         // 0 … 1: wie schnell sie laeuft (0 = zaeh)
  trocknen: number;      // Video-Sekunden, bis Farbe steht
  verblassen: number;    // 0 … 1: aeltere Farbe wird durchsichtiger
  klecks: boolean;       // jeder Pump ein Klecks
  puls: boolean;         // Breite pulsiert mit dem Puls
  spritzer: boolean;     // Carves spritzen nach aussen
  richtung: KunstRichtung;
  form: KunstForm;
  seed: number;
}

export const KUNST_DEFAULT: KunstCfg = {
  stil: "aquarell", grund: "papier", farbe: "speed", breite: 1, breiteTempo: true, deckkraft: 0.65,
  waessrig: 0.55, tropfenSpur: 0.3, tropfenPump: 0.4, fluss: 0.4, trocknen: 6, verblassen: 0, klecks: true, puls: false, spritzer: true,
  richtung: "unten", form: "normal", seed: 1,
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
export const KUNST_GRUENDE: KunstGrund[] = ["papier", "leinwand", "weiss", "schwarz"];
/** Fahrerfarben auf der Leinwand (Fahrer 1 ist im Overlay weiss — auf Papier unsichtbar). */
export const KUNST_FAHRER = ["#0891b2", "#db2777", "#d97706", "#7c3aed"];

const GRUND_FARBE: Record<KunstGrund, string> = { papier: "#f4efe4", leinwand: "#ebe4d4", weiss: "#ffffff", schwarz: "#0a0a0f" };
const DT = 1 / 60;
const MAX_TROPFEN = 1500;
const MAX_NASS = 600;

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

interface Station { x: number; y: number; v: number; hr: number | null; ph: number | null; span: number; ts: number }
interface Pinsel {
  nr: number; clip: Clip; delta: number; lage: Lage; tVon: number; tBis: number;
  letzt: Station | null; tropfAkku: number; naechsterPump: number; naechsterCarve: number; phase: number;
}
interface Tropfen { x: number; y: number; r: number; c: string; alter: number; leben: number; wob: number }
interface Nass { x: number; y: number; r: number; c: string; alter: number; leben: number; stufe: number }

function neueLeinwand(w: number, h: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  return c;
}

export class KunstMaler {
  readonly W: number; readonly H: number;
  t = 0;
  private paint: HTMLCanvasElement;
  private p: CanvasRenderingContext2D;
  private rnd: () => number;
  private pinsel: Pinsel[] = [];
  private tropfen: Tropfen[] = [];
  private nass: Nass[] = [];
  private basis: number;
  private schritte = 0;
  private proj: (x: number, y: number) => [number, number];
  private textur: HTMLCanvasElement | null = null;

  constructor(private clip: Clip, private mehr: Mehrfach | null, private cfg: KunstCfg, private zeit: KunstZeit, W: number, H: number) {
    this.W = W; this.H = H;
    this.basis = Math.min(W, H) / 1080;
    this.paint = neueLeinwand(W, H);
    this.p = this.paint.getContext("2d")!;
    this.rnd = zufall(cfg.seed);
    // Lage auf der Leinwand: normal ganz, Spiegel in der linken Haelfte, Kaleidoskop in einem Sektor ueber der Mitte.
    const [x0, y0, x1, y1] = mehr?.bbox ?? clip.bbox;
    const bw = Math.max(x1 - x0, 1), bh = Math.max(y1 - y0, 1);
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    let mx = W / 2, my = H / 2, s: number;
    const rand = Math.min(W, H) * 0.08;
    if (cfg.form === "spiegel") { mx = W / 4; s = Math.min((W / 2 - rand) / bw, (H - 2 * rand) / bh); }
    else if (cfg.form === "normal") s = Math.min((W - 2 * rand) / bw, (H - 2 * rand) / bh);
    else { const R = Math.min(W, H) / 2 - rand / 2; my = H / 2 - R * 0.42; s = (R * 0.95) / Math.max(bw, bh); }
    this.proj = (x, y) => [mx + (x - cx) * s, my - (y - cy) * s];
    this.reset();
  }

  private reset() {
    this.t = 0; this.schritte = 0;
    this.rnd = zufall(this.cfg.seed);
    this.p.setTransform(1, 0, 0, 1, 0, 0);
    this.p.clearRect(0, 0, this.W, this.H);
    this.tropfen = []; this.nass = [];
    const keine: Lage = { ox: 0, oy: 0, rot: 0, dx: 0, dy: 0 };
    const quellen = this.mehr ? [this.mehr.haupt, ...this.mehr.mit]
      : [{ nr: 1, clip: this.clip, delta: 0, lage: keine, tVon: -Infinity, tBis: Infinity }];
    this.pinsel = quellen.map((q) => ({
      nr: q.nr, clip: q.clip, delta: q.delta, lage: q.lage, tVon: q.tVon, tBis: q.tBis,
      letzt: null, tropfAkku: 0, naechsterPump: 0, naechsterCarve: 0, phase: 0,
    }));
  }

  /** Bis zur Video-Zeit `tv` malen (rueckwaerts: von vorn). */
  bis(tv: number) {
    if (tv < this.t - 1e-9) this.reset();
    while (this.t + DT <= tv + 1e-9) this.schritt();
  }

  /** Hintergrund + Farbe (mit Spiegelung/Kaleidoskop) auf `ctx` bringen; skaliert auf dessen Groesse. */
  blit(ctx: CanvasRenderingContext2D) {
    const W = ctx.canvas.width, H = ctx.canvas.height;
    const dunkel = this.cfg.grund === "schwarz";
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
    ctx.fillStyle = GRUND_FARBE[this.cfg.grund];
    ctx.fillRect(0, 0, W, H);
    const tex = this.texturBild();
    if (tex) { const pat = ctx.createPattern(tex, "repeat"); if (pat) { ctx.fillStyle = pat; ctx.fillRect(0, 0, W, H); } }
    ctx.globalCompositeOperation = dunkel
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
    this.ausbluten();
    // Verblassen: alle 15 Schritte ein Stueck Deckkraft weg (feiner waere unter der 8-Bit-Aufloesung).
    if (this.cfg.verblassen > 0 && this.schritte % 15 === 0) {
      const p = this.p;
      p.save();
      p.globalCompositeOperation = "destination-out";
      p.globalAlpha = Math.min(0.3, this.cfg.verblassen * 0.04);
      p.fillStyle = "#000";
      p.fillRect(0, 0, this.W, this.H);
      p.restore();
    }
  }

  private station(pi: Pinsel, ts: number, k: number): Station {
    const pts = pi.clip.pts;
    const a = pts[k], b = pts[Math.min(k + 1, pts.length - 1)];
    let f = 0;
    if (b !== a && b.span === a.span && b.t > a.t) f = Math.min(Math.max((ts - a.t) / (b.t - a.t), 0), 1);
    const [lx, ly] = lageAnwenden(pi.lage, a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f);
    const [x, y] = this.proj(lx, ly);
    return { x, y, v: a.v + (b.v - a.v) * f, hr: a.hr, ph: a.ph, span: a.span, ts };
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
      pi.letzt = s;
    }
    // Pumps -> Kleckse
    const pp = pi.clip.pumpPos;
    while (pi.naechsterPump < pp.length && pp[pi.naechsterPump].t <= ts1) {
      const q = pp[pi.naechsterPump++];
      if (q.t < ts0 || !this.cfg.klecks) continue;
      const [lx, ly] = lageAnwenden(pi.lage, q.x, q.y);
      const [x, y] = this.proj(lx, ly);
      const s = pi.letzt!;
      this.klecks(x, y, this.breite(s, pi) * 1.5, this.farbe(s, pi));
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
      case "fahrer": return KUNST_FAHRER[(pi.nr - 1) % KUNST_FAHRER.length];
      case "hr": return s.hr != null ? hrColor(s.hr, [c.hrLo, c.hrHi]) : rampColor(0.5);
      case "pump": return s.ph != null && s.ph > 0 ? rampColor((s.ph - c.phLo) / Math.max(c.phHi - c.phLo, 0.01)) : rampColor(0.1);
      default: return rampColor((s.v - c.vLo) / Math.max(c.vHi - c.vLo, 1));
    }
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
        this.neuerTropfen(a.x + (b.x - a.x) * f + quer, a.y + (b.y - a.y) * f, w, c, 0.45, 0.6);
      }
    }
  }

  private klecks(x: number, y: number, w: number, c: string) {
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
    if (this.rnd() < cfg.tropfenPump * 0.8) this.neuerTropfen(x, y, w, c);
    if (this.rnd() < cfg.tropfenPump * 0.3) this.neuerTropfen(x, y, w, c);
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
    for (let i = 0; i < n; i++) {
      const d = w * (1 + 6 * this.rnd()) * (0.6 + Math.min(g, 2) * 0.5);
      const seit = (this.rnd() - 0.5) * w * 3;
      p.globalAlpha = this.cfg.deckkraft * (0.4 + 0.5 * this.rnd());
      p.beginPath();
      p.arc(m.x + nx * d + tx * seit, m.y + ny * d + ty * seit, w * (0.08 + 0.22 * this.rnd()), 0, 2 * Math.PI);
      p.fill();
    }
    p.restore();
  }

  /** `groesse`/`lauf`: Faktoren fuer Dicke und Laufzeit (feine Laeufer der Spur kleiner als Pump-Tropfen). */
  private neuerTropfen(x: number, y: number, w: number, c: string, groesse = 1, lauf = 1) {
    if (this.cfg.richtung === "aus" || this.tropfen.length >= MAX_TROPFEN) return;
    this.tropfen.push({
      x, y, r: w * (0.15 + 0.25 * this.rnd()) * groesse, c, alter: 0,
      leben: this.cfg.trocknen * (0.4 + 0.6 * this.rnd()) * lauf, wob: this.rnd() * 10,
    });
  }

  /** Tropfen laufen in die eingestellte Richtung, werden langsamer und duenner, bis sie trocken sind. */
  private laufen() {
    if (!this.tropfen.length) return;
    const [dx, dy] = ({ unten: [0, 1], oben: [0, -1], links: [-1, 0], rechts: [1, 0], aus: [0, 0] } as const)[this.cfg.richtung];
    const p = this.p;
    p.save();
    p.globalCompositeOperation = this.modus();
    p.lineCap = "round";
    const bleiben: Tropfen[] = [];
    for (const t of this.tropfen) {
      t.alter += DT;
      const rest = 1 - t.alter / t.leben;
      if (rest <= 0) {
        // Perle am Ende
        p.fillStyle = t.c; p.globalAlpha = this.cfg.deckkraft * 0.7;
        p.beginPath(); p.arc(t.x, t.y, t.r * 1.1, 0, 2 * Math.PI); p.fill();
        continue;
      }
      const v = this.basis * 70 * (0.15 + this.cfg.fluss * 1.6) * rest * (t.r / (2 * this.basis)) ** 0.5;
      const quer = Math.sin(t.alter * 3 + t.wob) * 0.15;
      const nx = t.x + (dx - dy * quer) * v * DT, ny = t.y + (dy + dx * quer) * v * DT;
      p.strokeStyle = t.c;
      p.globalAlpha = this.cfg.deckkraft * (this.cfg.stil === "aquarell" ? 0.45 : 0.85);
      p.lineWidth = Math.max(t.r * 2 * (0.4 + 0.6 * rest), 0.5 * this.basis);
      p.beginPath(); p.moveTo(t.x, t.y); p.lineTo(nx, ny); p.stroke();
      t.x = nx; t.y = ny;
      bleiben.push(t);
    }
    this.tropfen = bleiben;
    p.restore();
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
