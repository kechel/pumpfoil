import type { N8 } from "./nerd8.i18n";

// Schaubild Teil 8 (07.12.2026): links die Vertrauenskette (3 Wurzelschluessel, 2 von 3 signieren -> Serverliste ->
// Arbeitsschluessel), rechts das Weiterreichen (Heimat signiert -> Knoten dazwischen reicht unveraendert weiter ->
// Empfaenger prueft mit dem Schluessel der Heimat aus der Serverliste). Gleiche Bildsprache wie Teil 7: Knoten in Cyan,
// feste Farben auf weissem Grund, Beschriftung aus der Sprachdatei.

const CYAN = "#22d3ee", NAVY = "#020617", DUNKEL = "#0f172a", GRAU = "#64748b", HELLGRAU = "#cbd5e1";
const SCHRIFT = "Lato, system-ui, sans-serif";

function Schluessel({ x, y, an }: { x: number; y: number; an: boolean }) {
  const f = an ? CYAN : HELLGRAU, r = an ? "#0e7490" : "#94a3b8";
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle cx={0} cy={0} r={15} fill={f} stroke={r} strokeWidth={2} />
      <circle cx={0} cy={0} r={5} fill="#ffffff" stroke={r} strokeWidth={1.5} />
      <path d="M15 -4 H52 V4 H46 V12 H40 V4 H34 V10 H28 V4 H15 Z" fill={f} stroke={r} strokeWidth={2} strokeLinejoin="round" />
    </g>
  );
}

function Box({ x, y, w, h, titel, unter, fill, rand, titelFarbe = DUNKEL, unterFarbe = "#155e75" }: {
  x: number; y: number; w: number; h: number; titel: string; unter?: string; fill: string; rand: string; titelFarbe?: string; unterFarbe?: string;
}) {
  return (
    <g>
      <rect x={x - w / 2} y={y - h / 2} width={w} height={h} rx={10} fill={fill} stroke={rand} strokeWidth={2} />
      <text x={x} y={unter ? y - 5 : y + 6} textAnchor="middle" fontSize={17} fontWeight={800} fill={titelFarbe} fontFamily={SCHRIFT}>{titel}</text>
      {unter && <text x={x} y={y + 16} textAnchor="middle" fontSize={13} fontWeight={600} fill={unterFarbe} fontFamily={SCHRIFT}>{unter}</text>}
    </g>
  );
}

function Pfeil({ x1, y1, x2, y2, gestrichelt, farbe = DUNKEL }: { x1: number; y1: number; x2: number; y2: number; gestrichelt?: boolean; farbe?: string }) {
  return <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={farbe} strokeWidth={2} strokeDasharray={gestrichelt ? "6 5" : undefined}
    markerEnd={farbe === DUNKEL ? "url(#n8spitze)" : "url(#n8spitzegrau)"} />;
}

/** Kleiner Beleg: Blatt mit Siegel — „von der Heimat signiert" */
function Beleg({ x, y }: { x: number; y: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <path d="M-11 -14 H6 L11 -9 V14 H-11 Z" fill="#ffffff" stroke={DUNKEL} strokeWidth={1.5} strokeLinejoin="round" />
      <line x1={-7} y1={-6} x2={5} y2={-6} stroke={GRAU} strokeWidth={1.5} />
      <line x1={-7} y1={-1} x2={5} y2={-1} stroke={GRAU} strokeWidth={1.5} />
      <circle cx={6} cy={10} r={6} fill={CYAN} stroke="#0e7490" strokeWidth={1.5} />
    </g>
  );
}

export function Vertrauensbild({ b }: { b: N8["bild"] }) {
  const L = 250, R = 750;   // Mitte der linken und rechten Haelfte
  return (
    <svg viewBox="0 0 1000 470" role="img" aria-label={b.cap} className="block h-auto w-full">
      <defs>
        <marker id="n8spitze" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={DUNKEL} />
        </marker>
        <marker id="n8spitzegrau" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill={GRAU} />
        </marker>
      </defs>
      <rect width="1000" height="470" fill="#ffffff" />
      <line x1={500} y1={30} x2={500} y2={445} stroke="#e2e8f0" strokeWidth={2} />
      <text x={L} y={42} textAnchor="middle" fontSize={14} fontWeight={800} fill={GRAU} fontFamily={SCHRIFT} letterSpacing="1.5">{b.links.toUpperCase()}</text>
      <text x={R} y={42} textAnchor="middle" fontSize={14} fontWeight={800} fill={GRAU} fontFamily={SCHRIFT} letterSpacing="1.5">{b.rechts.toUpperCase()}</text>

      {/* links: Wurzeln -> Serverliste -> Arbeitsschluessel */}
      <rect x={L - 190} y={66} width={380} height={112} rx={14} fill={NAVY} />
      <Schluessel x={L - 142} y={106} an />
      <Schluessel x={L - 32} y={106} an />
      <Schluessel x={L + 78} y={106} an={false} />
      <text x={L} y={148} textAnchor="middle" fontSize={17} fontWeight={800} fill="#ffffff" fontFamily={SCHRIFT}>{b.wurzeln}</text>
      <text x={L} y={168} textAnchor="middle" fontSize={13} fontWeight={600} fill={CYAN} fontFamily={SCHRIFT}>{b.zweiVonDrei}</text>
      <Pfeil x1={L} y1={180} x2={L} y2={232} />
      <Box x={L} y={270} w={380} h={70} titel={b.liste} unter={b.listeInhalt} fill="#ecfeff" rand={CYAN} />
      <Pfeil x1={L} y1={307} x2={L} y2={360} />
      <Box x={L} y={398} w={380} h={70} titel={b.arbeit} unter={b.arbeitInhalt} fill="#f1f5f9" rand="#94a3b8" unterFarbe={GRAU} />

      {/* rechts: Heimat -> dazwischen -> Empfaenger */}
      <Box x={R} y={110} w={300} h={64} titel={b.heimat} unter={b.signiert} fill={CYAN} rand="#0e7490" />
      <Pfeil x1={R} y1={144} x2={R} y2={222} />
      <Beleg x={R + 34} y={183} />
      <Box x={R} y={258} w={300} h={64} titel={b.weiter} unter={b.unveraendert} fill={CYAN} rand="#0e7490" />
      <Pfeil x1={R} y1={292} x2={R} y2={370} />
      <Beleg x={R + 34} y={331} />
      <Box x={R} y={406} w={300} h={64} titel={b.empfaenger} unter={b.prueft} fill={CYAN} rand="#0e7490" />

      {/* Serverliste liefert dem Empfaenger den Schluessel der Heimat */}
      <path d={`M ${L + 190} 270 C 560 270, 520 406, ${R - 156} 406`} fill="none" stroke={GRAU} strokeWidth={2} strokeDasharray="6 5"
        markerEnd="url(#n8spitzegrau)" />
      <text x={L + 205} y={262} fontSize={13} fontWeight={600} fill={GRAU} fontFamily={SCHRIFT} fontStyle="italic">{b.schluesselVon}</text>
    </svg>
  );
}
