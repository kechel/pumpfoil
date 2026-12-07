import type { N7 } from "./nerd7.i18n";

// Schaubild Teil 7 (Jan 07.12.2026): je Betreiber ein Kreis — Plattform -> REST-API -> Knoten; bei pumpfoil.org ohne
// REST, Web/Apps/Uhren direkt am Knoten; zwischen den Kreisen das Netz. Feste Farben auf weissem Grund (wie FedStufen),
// damit es in hell und dunkel gleich aussieht; nur die Beschriftung kommt aus der Sprachdatei.

const CYAN = "#22d3ee", DUNKEL = "#0f172a", GRAU = "#64748b", LINIE = "#94a3b8";

type Kreis = { x: number; y: number; r: number; titel: string; gestrichelt?: boolean };

function Kasten({ x, y, w, text, art }: { x: number; y: number; w: number; text: string; art: "app" | "rest" | "knoten" }) {
  const h = art === "rest" ? 30 : 40;
  const fill = art === "knoten" ? CYAN : art === "rest" ? "#ffffff" : "#e2e8f0";
  return (
    <g>
      <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={art === "rest" ? 15 : 8} fill={fill}
        stroke={art === "rest" ? DUNKEL : "none"} strokeWidth={1.5} strokeDasharray={art === "rest" ? "5 3" : undefined} />
      <text x={x} y={y + 5} textAnchor="middle" fontSize={art === "rest" ? 14 : 15} fontWeight={art === "knoten" ? 700 : 600}
        fill={DUNKEL} fontFamily="Lato, system-ui, sans-serif">{text}</text>
    </g>
  );
}

function Pfeil({ x, y1, y2 }: { x: number; y1: number; y2: number }) {
  return <line x1={x} y1={y1} x2={x} y2={y2} stroke={DUNKEL} strokeWidth={2} markerEnd="url(#n7spitze)" />;
}

export function Netzbild({ b }: { b: N7["bild"] }) {
  const pf: Kreis = { x: 480, y: 165, r: 135, titel: "pumpfoil.org" };
  const a: Kreis = { x: 175, y: 440, r: 150, titel: b.betreiber.replace("{x}", "A") };
  const bb: Kreis = { x: 785, y: 440, r: 150, titel: b.betreiber.replace("{x}", "B") };
  const w: Kreis = { x: 480, y: 560, r: 85, titel: b.weitere, gestrichelt: true };
  const kanten: [Kreis, Kreis, boolean][] = [[pf, a, true], [pf, bb, true], [a, bb, false], [a, w, false], [bb, w, false], [pf, w, false]];
  return (
    <svg viewBox="0 0 960 670" role="img" aria-label={b.cap} className="block h-auto w-full">
      <defs>
        <marker id="n7spitze" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={DUNKEL} />
        </marker>
        <marker id="n7netz" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={GRAU} />
        </marker>
      </defs>
      <rect width="960" height="670" fill="#ffffff" />
      {/* Netz zwischen den Kreisen: vom Rand zum Rand, beidseitig */}
      {kanten.map(([p, q, beschriften], i) => {
        const dx = q.x - p.x, dy = q.y - p.y, l = Math.hypot(dx, dy), ux = dx / l, uy = dy / l;
        const x1 = p.x + ux * (p.r + 6), y1 = p.y + uy * (p.r + 6), x2 = q.x - ux * (q.r + 6), y2 = q.y - uy * (q.r + 6);
        const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
        return (
          <g key={i}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={GRAU} strokeWidth={2.5} markerStart="url(#n7netz)" markerEnd="url(#n7netz)" />
            {beschriften && (
              <text x={mx + (ux > 0 ? 14 : -14)} y={my - 8} textAnchor={ux > 0 ? "start" : "end"} fontSize={13} fill={GRAU}
                fontFamily="Lato, system-ui, sans-serif" fontStyle="italic">{b.netz}</text>
            )}
          </g>
        );
      })}
      {[pf, a, bb, w].map((k, i) => (
        <g key={i}>
          <circle cx={k.x} cy={k.y} r={k.r} fill={k.gestrichelt ? "#f8fafc" : "#ecfeff"} stroke={k.gestrichelt ? LINIE : CYAN}
            strokeWidth={2.5} strokeDasharray={k.gestrichelt ? "7 5" : undefined} />
          <text x={k.x} y={k.gestrichelt ? k.y + 42 : k.y - k.r + 30} textAnchor="middle" fontSize={k.gestrichelt ? 14 : 16} fontWeight={800}
            fill={k.gestrichelt ? GRAU : DUNKEL} fontFamily="Lato, system-ui, sans-serif"
            letterSpacing="0.5">{k.titel}</text>
        </g>
      ))}
      {/* pumpfoil.org: kein REST, Web/Apps/Uhren direkt am Knoten */}
      <Kasten x={pf.x} y={pf.y - 22} w={190} text={b.direkt} art="app" />
      <Pfeil x={pf.x} y1={pf.y} y2={pf.y + 34} />
      <Kasten x={pf.x} y={pf.y + 58} w={200} text={b.knoten.replace("{x}", "pumpfoil.org")} art="knoten" />
      {/* Betreiber A und B: App -> REST-API -> Knoten */}
      {[[a, "A"], [bb, "B"]].map(([k, x]) => {
        const c = k as Kreis, n = x as string;
        return (
          <g key={n}>
            <Kasten x={c.x} y={c.y - 62} w={150} text={b.app.replace("{x}", n)} art="app" />
            <Pfeil x={c.x} y1={c.y - 41} y2={c.y - 17} />
            <Kasten x={c.x} y={c.y} w={120} text={b.rest} art="rest" />
            <Pfeil x={c.x} y1={c.y + 16} y2={c.y + 40} />
            <Kasten x={c.x} y={c.y + 62} w={150} text={b.knoten.replace("{x}", n)} art="knoten" />
          </g>
        );
      })}
      <Kasten x={w.x} y={w.y - 8} w={110} text={b.knoten.replace("{x}", "…")} art="knoten" />
    </svg>
  );
}
