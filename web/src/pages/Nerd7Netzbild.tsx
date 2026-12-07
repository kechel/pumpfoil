import type { N7 } from "./nerd7.i18n";
import { WELLEN_PFAD, WELLEN_TRANSFORM, WELLEN_VIEWBOX } from "./nerd7.wellen";

// Schaubild Teil 7 (Jan 07.12.2026): je Betreiber ein Kreis in eigener Farbe — App -> REST-API -> Knoten; pumpfoil.org im
// echten CI (Navy/Cyan, echte Wellen aus brand/master/base/waves.svg) ohne REST, Web/Apps/Uhren direkt am Knoten. Die Knoten
// sind ueberall gleich (Cyan, „pumpfoil.org-Auswertung") und zeigen zur Mitte; nur sie sprechen miteinander (Netz in der
// Mitte, Pfeile von Knoten zu Knoten). Vier Kreise im Quadrat, oben Stapel nach unten, unten nach oben — keine Linie
// kreuzt ein anderes Element. Feste Farben auf weissem Grund (wie FedStufen); Beschriftung aus der Sprachdatei.

const CYAN = "#22d3ee", NAVY = "#020617", DUNKEL = "#0f172a", GRAU = "#64748b";
const SCHRIFT = "Lato, system-ui, sans-serif";

type Farbe = { rand: string; grund: string; app: string; appText: string; titel: string; pfeil: string; gestrichelt?: boolean };
const PUMPFOIL: Farbe = { rand: CYAN, grund: NAVY, app: "#1e293b", appText: "#ffffff", titel: "#ffffff", pfeil: "#ffffff" };
const VIOLETT: Farbe = { rand: "#8b5cf6", grund: "#f5f3ff", app: "#ede9fe", appText: DUNKEL, titel: "#6d28d9", pfeil: "#6d28d9" };
const ORANGE: Farbe = { rand: "#f59e0b", grund: "#fffbeb", app: "#fef3c7", appText: DUNKEL, titel: "#b45309", pfeil: "#b45309" };
const GRAUTON: Farbe = { rand: "#94a3b8", grund: "#f8fafc", app: "#e2e8f0", appText: DUNKEL, titel: GRAU, pfeil: GRAU, gestrichelt: true };

const R = 150;           // Kreisradius
const BREIT = 196;       // Breite von App- und Knoten-Kasten

type Pkt = { x: number; y: number };

function Kasten({ x, y, w, h, fill, rand, strich, rx, zeile1, zeile2, farbe, dick }: {
  x: number; y: number; w: number; h: number; fill: string; rand?: string; strich?: string; rx: number;
  zeile1: string; zeile2?: string; farbe: string; dick?: boolean;
}) {
  return (
    <g>
      <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={rx} fill={fill} stroke={rand ?? "none"} strokeWidth={rand ? 1.5 : 0}
        strokeDasharray={strich} />
      <text x={x} y={zeile2 ? y - 4 : y + 5} textAnchor="middle" fontSize={15} fontWeight={dick ? 800 : 600} fill={farbe}
        fontFamily={SCHRIFT}>{zeile1}</text>
      {zeile2 && <text x={x} y={y + 15} textAnchor="middle" fontSize={12} fontWeight={600} fill="#155e75" fontFamily={SCHRIFT}>{zeile2}</text>}
    </g>
  );
}

function Pfeil({ x, von, bis, farbe }: { x: number; von: number; bis: number; farbe: string }) {
  const id = `n7p-${farbe.slice(1)}`;
  return (
    <g>
      <defs>
        <marker id={id} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={farbe} />
        </marker>
      </defs>
      <line x1={x} y1={von} x2={x} y2={bis} stroke={farbe} strokeWidth={2} markerEnd={`url(#${id})`} />
    </g>
  );
}

/** Ein Betreiber-Kreis. `unten` = Kreis in der unteren Reihe: Knoten oben (zur Mitte), Titel unten. */
function Betreiber({ m, f, unten, titel, app, rest, knoten, auswertung, wortmarke }: {
  m: Pkt; f: Farbe; unten: boolean; titel: string; app?: string; rest?: string; knoten: string; auswertung: string; wortmarke?: boolean;
}) {
  const s = unten ? -1 : 1;                         // Richtung des Stapels: oben nach unten, unten nach oben
  const yTitel = m.y - s * 106, yRest = m.y + s * 6, yKnoten = m.y + s * 68;
  // ohne REST (pumpfoil.org): App direkt ueber dem Knoten, kurzer Pfeil (Jan: „an dem Pfeil steht doch nix")
  const yApp = rest ? m.y - s * 52 : m.y - s * 4;
  const yMarke = m.y - 70;   // Wortmarke mittig zwischen Kreisrand oben und App-Kasten
  return (
    <g>
      <circle cx={m.x} cy={m.y} r={R} fill={f.grund} stroke={f.rand} strokeWidth={2.5} strokeDasharray={f.gestrichelt ? "8 6" : undefined} />
      {wortmarke ? (
        <g>
          {/* tiefer und mittig, damit sie ganz im Kreis liegt (Breite ~162: Wellen 34 + 6 + Text ~122) */}
          <svg x={m.x - 81} y={yMarke - 19} width={34} height={23} viewBox={WELLEN_VIEWBOX}>
            <path transform={WELLEN_TRANSFORM} d={WELLEN_PFAD} fill={CYAN} />
          </svg>
          <text x={m.x - 41} y={yMarke} fontSize={20} fontWeight={800} fill="#ffffff" fontFamily={SCHRIFT}>
            pumpfoil<tspan fill={CYAN}>.org</tspan>
          </text>
        </g>
      ) : (
        <text x={m.x} y={yTitel + (unten ? 10 : 0)} textAnchor="middle" fontSize={16} fontWeight={800} fill={f.titel} fontFamily={SCHRIFT}
          letterSpacing="0.3">{titel}</text>
      )}
      {app && <Kasten x={m.x} y={yApp} w={BREIT} h={40} rx={8} fill={f.app} zeile1={app} farbe={f.appText} />}
      {app && rest && <>
        <Pfeil x={m.x} von={yApp + s * 21} bis={yRest - s * 17} farbe={f.pfeil} />
        <Kasten x={m.x} y={yRest} w={132} h={30} rx={15} fill="#ffffff" rand={f.rand} strich="5 3" zeile1={rest} farbe={DUNKEL} />
        <Pfeil x={m.x} von={yRest + s * 16} bis={yKnoten - s * 28} farbe={f.pfeil} />
      </>}
      {app && !rest && <Pfeil x={m.x} von={yApp + s * 21} bis={yKnoten - s * 28} farbe={f.pfeil} />}
      <Kasten x={m.x} y={yKnoten} w={BREIT} h={52} rx={9} fill={CYAN} rand="#0e7490" zeile1={knoten} zeile2={auswertung} farbe={DUNKEL} dick />
    </g>
  );
}

export function Netzbild({ b }: { b: N7["bild"] }) {
  const PF: Pkt = { x: 200, y: 175 }, A: Pkt = { x: 800, y: 175 }, W: Pkt = { x: 200, y: 585 }, B: Pkt = { x: 800, y: 585 };
  const kn = (m: Pkt, unten: boolean): Pkt => ({ x: m.x, y: m.y + (unten ? -68 : 68) });
  const knoten = [kn(PF, false), kn(A, false), kn(B, true), kn(W, true)];
  const kanten: [number, number][] = [[0, 1], [1, 2], [2, 3], [3, 0], [0, 2], [1, 3]];
  const halbB = BREIT / 2 + 6, halbH = 26 + 6;
  return (
    <svg viewBox="0 0 1000 890" role="img" aria-label={b.cap} className="block h-auto w-full">
      <defs>
        <marker id="n7netz" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={GRAU} />
        </marker>
      </defs>
      <rect width="1000" height="890" fill="#ffffff" />
      <Betreiber m={PF} f={PUMPFOIL} unten={false} titel="pumpfoil.org" wortmarke app={b.direkt} knoten={b.knoten.replace("{x}", "pumpfoil.org")} auswertung={b.auswertung} />
      <Betreiber m={A} f={VIOLETT} unten={false} titel={b.betreiber.replace("{x}", "A")} app={b.app.replace("{x}", "A")} rest={b.rest} knoten={b.knoten.replace("{x}", "A")} auswertung={b.auswertung} />
      <Betreiber m={B} f={ORANGE} unten titel={b.betreiber.replace("{x}", "B")} app={b.app.replace("{x}", "B")} rest={b.rest} knoten={b.knoten.replace("{x}", "B")} auswertung={b.auswertung} />
      <Betreiber m={W} f={GRAUTON} unten titel={b.weitere} knoten={b.knoten.replace("{x}", "…")} auswertung={b.auswertung} />
      {/* Netz: nur die Knoten sprechen miteinander — vom Kastenrand zum Kastenrand, beidseitig */}
      {kanten.map(([i, j]) => {
        const p = knoten[i], q = knoten[j];
        const dx = q.x - p.x, dy = q.y - p.y, l = Math.hypot(dx, dy), ux = dx / l, uy = dy / l;
        const t = Math.min(ux ? halbB / Math.abs(ux) : 1e9, uy ? halbH / Math.abs(uy) : 1e9);
        return <line key={`${i}${j}`} x1={p.x + ux * t} y1={p.y + uy * t} x2={q.x - ux * t} y2={q.y - uy * t}
          stroke={GRAU} strokeWidth={2.5} markerStart="url(#n7netz)" markerEnd="url(#n7netz)" />;
      })}
      {/* Erklaerung unten links (Jan 07.12.2026) */}
      <g>
        {b.legende.map((t, i) => (
          <g key={i}>
            <circle cx={58} cy={786 + i * 30} r={5} fill={CYAN} stroke="#0e7490" strokeWidth={1.5} />
            <text x={74} y={791 + i * 30} fontSize={16} fontWeight={600} fill={DUNKEL} fontFamily={SCHRIFT}>{t}</text>
          </g>
        ))}
      </g>
    </svg>
  );
}
