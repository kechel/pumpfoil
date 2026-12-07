import type { N7 } from "./nerd7.i18n";

// Schaubild Teil 7 (Jan 07.12.2026): je Betreiber ein Kreis — Plattform -> REST-API -> Knoten; bei pumpfoil.org ohne
// REST, Web/Apps/Uhren direkt am Knoten. Die Netz-Pfeile laufen von Knoten zu Knoten („dann ist es klarer, dass nur die
// miteinander kommunizieren"), ohne Beschriftung (hier nur Technik). Feste Farben auf weissem Grund (wie FedStufen),
// damit es in hell und dunkel gleich aussieht; nur die Beschriftung kommt aus der Sprachdatei.

const CYAN = "#22d3ee", DUNKEL = "#0f172a", GRAU = "#64748b", LINIE = "#94a3b8";
const SCHRIFT = "Lato, system-ui, sans-serif";

type Kreis = { x: number; y: number; r: number; titel: string; gestrichelt?: boolean };
type Kn = { x: number; y: number; w: number; h: number };

function Kasten({ k, text, art }: { k: Kn; text: string; art: "app" | "rest" | "knoten" }) {
  const fill = art === "knoten" ? CYAN : art === "rest" ? "#ffffff" : "#e2e8f0";
  return (
    <g>
      <rect x={k.x - k.w / 2} y={k.y - k.h / 2} width={k.w} height={k.h} rx={art === "rest" ? k.h / 2 : 8} fill={fill}
        stroke={art === "rest" ? DUNKEL : "none"} strokeWidth={1.5} strokeDasharray={art === "rest" ? "5 3" : undefined} />
      <text x={k.x} y={k.y + 5} textAnchor="middle" fontSize={art === "rest" ? 14 : 15} fontWeight={art === "knoten" ? 700 : 600}
        fill={DUNKEL} fontFamily={SCHRIFT}>{text}</text>
    </g>
  );
}

function Pfeil({ x, y1, y2 }: { x: number; y1: number; y2: number }) {
  return <line x1={x} y1={y1} x2={x} y2={y2} stroke={DUNKEL} strokeWidth={2} markerEnd="url(#n7spitze)" />;
}

/** Abstand von der Kastenmitte bis zum Rand in Richtung (ux, uy), plus Luft fuer die Pfeilspitze */
function rand(k: Kn, ux: number, uy: number): number {
  return Math.min(ux ? k.w / 2 / Math.abs(ux) : 1e9, uy ? k.h / 2 / Math.abs(uy) : 1e9) + 5;
}

export function Netzbild({ b }: { b: N7["bild"] }) {
  const pf: Kreis = { x: 480, y: 165, r: 135, titel: "pumpfoil.org" };
  const a: Kreis = { x: 175, y: 440, r: 150, titel: b.betreiber.replace("{x}", "A") };
  const bb: Kreis = { x: 785, y: 440, r: 150, titel: b.betreiber.replace("{x}", "B") };
  const w: Kreis = { x: 480, y: 610, r: 85, titel: b.weitere, gestrichelt: true };
  const kPf: Kn = { x: pf.x, y: pf.y + 58, w: 200, h: 40 };
  const kA: Kn = { x: a.x, y: a.y + 62, w: 150, h: 40 };
  const kB: Kn = { x: bb.x, y: bb.y + 62, w: 150, h: 40 };
  const kW: Kn = { x: w.x, y: w.y - 8, w: 110, h: 40 };
  const kanten: [Kn, Kn][] = [[kPf, kA], [kPf, kB], [kA, kB], [kA, kW], [kB, kW], [kPf, kW]];
  return (
    <svg viewBox="0 0 960 710" role="img" aria-label={b.cap} className="block h-auto w-full">
      <defs>
        <marker id="n7spitze" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={DUNKEL} />
        </marker>
        <marker id="n7netz" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={GRAU} />
        </marker>
      </defs>
      <rect width="960" height="710" fill="#ffffff" />
      {[pf, a, bb, w].map((k, i) => (
        <g key={i}>
          <circle cx={k.x} cy={k.y} r={k.r} fill={k.gestrichelt ? "#f8fafc" : "#ecfeff"} stroke={k.gestrichelt ? LINIE : CYAN}
            strokeWidth={2.5} strokeDasharray={k.gestrichelt ? "7 5" : undefined} />
          <text x={k.x} y={k.gestrichelt ? k.y + 42 : k.y - k.r + 30} textAnchor="middle" fontSize={k.gestrichelt ? 14 : 16}
            fontWeight={800} fill={k.gestrichelt ? GRAU : DUNKEL} fontFamily={SCHRIFT} letterSpacing="0.5">{k.titel}</text>
        </g>
      ))}
      {/* Netz: nur Knoten sprechen miteinander, beidseitig, ueber den Kreisen */}
      {kanten.map(([p, q], i) => {
        const dx = q.x - p.x, dy = q.y - p.y, l = Math.hypot(dx, dy), ux = dx / l, uy = dy / l;
        const rp = rand(p, ux, uy), rq = rand(q, ux, uy);
        return <line key={i} x1={p.x + ux * rp} y1={p.y + uy * rp} x2={q.x - ux * rq} y2={q.y - uy * rq}
          stroke={GRAU} strokeWidth={2.5} markerStart="url(#n7netz)" markerEnd="url(#n7netz)" />;
      })}
      {/* pumpfoil.org: kein REST, Web/Apps/Uhren direkt am Knoten */}
      <Kasten k={{ x: pf.x, y: pf.y - 22, w: 190, h: 40 }} text={b.direkt} art="app" />
      <Pfeil x={pf.x} y1={pf.y} y2={pf.y + 34} />
      <Kasten k={kPf} text={b.knoten.replace("{x}", "pumpfoil.org")} art="knoten" />
      {/* Betreiber A und B: App -> REST-API -> Knoten */}
      {([[a, kA, "A"], [bb, kB, "B"]] as [Kreis, Kn, string][]).map(([c, kn, n]) => (
        <g key={n}>
          <Kasten k={{ x: c.x, y: c.y - 62, w: 150, h: 40 }} text={b.app.replace("{x}", n)} art="app" />
          <Pfeil x={c.x} y1={c.y - 41} y2={c.y - 17} />
          <Kasten k={{ x: c.x, y: c.y, w: 120, h: 30 }} text={b.rest} art="rest" />
          <Pfeil x={c.x} y1={c.y + 16} y2={c.y + 40} />
          <Kasten k={kn} text={b.knoten.replace("{x}", n)} art="knoten" />
        </g>
      ))}
      <Kasten k={kW} text={b.knoten.replace("{x}", "…")} art="knoten" />
    </svg>
  );
}
