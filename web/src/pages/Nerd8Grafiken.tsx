import type { N8 } from "./nerd8.i18n";

// Grafiken je Abschnitt von Teil 8 (Jan 07.12.2026: „mit ein paar weiteren grafiken an je abschnitt"). Gleiche Bildsprache
// wie Teil 7/8: Knoten Cyan, Wurzeln Navy, feste Farben auf weissem Grund, Beschriftung aus der Sprachdatei (N8.g, N8.bild).
// Schluessel und Server in der Liste sind Beispielwerte (keine echten Fingerabdruecke).

const CYAN = "#22d3ee", CYAN_D = "#0e7490", NAVY = "#020617", DUNKEL = "#0f172a", GRAU = "#64748b", HELL = "#cbd5e1";
const ROT = "#dc2626", GRUEN = "#16a34a";
const SCHRIFT = "Lato, system-ui, sans-serif";
type G = N8["g"];
type B = N8["bild"];

function Defs({ p }: { p: string }) {
  const m = (id: string, f: string) => (
    <marker id={`${p}-${id}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill={f} />
    </marker>
  );
  return <defs>{m("d", DUNKEL)}{m("g", GRAU)}{m("r", ROT)}</defs>;
}

function T({ x, y, s = 14, w = 600, f = DUNKEL, a = "middle", kursiv, children }: {
  x: number; y: number; s?: number; w?: number; f?: string; a?: "start" | "middle" | "end"; kursiv?: boolean; children: React.ReactNode;
}) {
  return <text x={x} y={y} fontSize={s} fontWeight={w} fill={f} textAnchor={a} fontFamily={SCHRIFT} fontStyle={kursiv ? "italic" : undefined}>{children}</text>;
}

function Knoten({ x, y, w = 220, titel, unter }: { x: number; y: number; w?: number; titel: string; unter?: string }) {
  return (
    <g>
      <rect x={x - w / 2} y={y - 30} width={w} height={60} rx={10} fill={CYAN} stroke={CYAN_D} strokeWidth={2} />
      <T x={x} y={unter ? y - 3 : y + 6} s={17} w={800}>{titel}</T>
      {unter && <T x={x} y={y + 17} s={13} f="#155e75">{unter}</T>}
    </g>
  );
}

function Pfeil({ p, x1, y1, x2, y2, farbe = "d", strich }: { p: string; x1: number; y1: number; x2: number; y2: number; farbe?: "d" | "g" | "r"; strich?: boolean }) {
  const f = farbe === "d" ? DUNKEL : farbe === "g" ? GRAU : ROT;
  return <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={f} strokeWidth={2} strokeDasharray={strich ? "6 5" : undefined} markerEnd={`url(#${p}-${farbe})`} />;
}

function Schluessel({ x, y, an = true, s = 1 }: { x: number; y: number; an?: boolean; s?: number }) {
  const f = an ? CYAN : HELL, r = an ? CYAN_D : "#94a3b8";
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <circle r={15} fill={f} stroke={r} strokeWidth={2} />
      <circle r={5} fill="#ffffff" stroke={r} strokeWidth={1.5} />
      <path d="M15 -4 H52 V4 H46 V12 H40 V4 H34 V10 H28 V4 H15 Z" fill={f} stroke={r} strokeWidth={2} strokeLinejoin="round" />
    </g>
  );
}

function Siegel({ x, y, an = true, r = 11 }: { x: number; y: number; an?: boolean; r?: number }) {
  return (
    <g>
      <circle cx={x} cy={y} r={r} fill={an ? CYAN : "#f1f5f9"} stroke={an ? CYAN_D : "#94a3b8"} strokeWidth={2} strokeDasharray={an ? undefined : "3 3"} />
      {an && <path d={`M${x - r * 0.45} ${y} l${r * 0.3} ${r * 0.35} l${r * 0.6} ${-r * 0.7}`} fill="none" stroke={DUNKEL} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />}
    </g>
  );
}

function Dokument({ x, y, w = 34, h = 42, siegel = true, durch }: { x: number; y: number; w?: number; h?: number; siegel?: boolean; durch?: boolean }) {
  return (
    <g>
      <path d={`M${x - w / 2} ${y - h / 2} H${x + w / 2 - 9} L${x + w / 2} ${y - h / 2 + 9} V${y + h / 2} H${x - w / 2} Z`} fill="#ffffff" stroke={DUNKEL} strokeWidth={1.5} strokeLinejoin="round" />
      {[0, 1, 2].map((i) => <line key={i} x1={x - w / 2 + 6} y1={y - h / 2 + 12 + i * 7} x2={x + w / 2 - 8} y2={y - h / 2 + 12 + i * 7} stroke={GRAU} strokeWidth={1.5} />)}
      {siegel && <circle cx={x + w / 2 - 4} cy={y + h / 2 - 4} r={7} fill={durch ? HELL : CYAN} stroke={durch ? "#94a3b8" : CYAN_D} strokeWidth={1.5} />}
      {durch && <line x1={x - w / 2 - 6} y1={y + h / 2 + 4} x2={x + w / 2 + 6} y2={y - h / 2 - 4} stroke={ROT} strokeWidth={3} strokeLinecap="round" />}
    </g>
  );
}

function Schloss({ x, y, offen }: { x: number; y: number; offen?: boolean }) {
  return (
    <g>
      <path d={offen ? `M${x - 7} ${y - 4} v-7 a7 7 0 0 1 14 0` : `M${x - 7} ${y - 4} v-7 a7 7 0 0 1 14 0 v7`} fill="none" stroke={DUNKEL} strokeWidth={2.5} />
      <rect x={x - 11} y={y - 4} width={22} height={17} rx={3} fill={offen ? GRUEN : DUNKEL} />
    </g>
  );
}

function Paket({ x, y }: { x: number; y: number }) {
  return (
    <g>
      <rect x={x - 22} y={y - 16} width={44} height={32} rx={4} fill="#fef3c7" stroke="#b45309" strokeWidth={1.5} />
      <line x1={x - 22} y1={y - 4} x2={x + 22} y2={y - 4} stroke="#b45309" strokeWidth={1.5} />
      <g transform={`translate(${x + 18} ${y - 14}) scale(0.7)`}><Schloss x={0} y={0} /></g>
    </g>
  );
}

function Rahmen({ h, label, children }: { h: number; label: string; children: React.ReactNode }) {
  return (
    <svg viewBox={`0 0 1000 ${h}`} role="img" aria-label={label} className="block h-auto w-full">
      <rect width="1000" height={h} fill="#ffffff" />
      {children}
    </svg>
  );
}

/** 1 — signierte Anfrage zwischen zwei Knoten */
export function GrafikAnfrage({ g }: { g: G }) {
  const p = "n8a";
  return (
    <Rahmen h={290} label={g.cap1}>
      <Defs p={p} />
      <Knoten x={150} y={120} titel={g.knoten.replace("{x}", "A")} />
      <Schluessel x={92} y={190} s={0.8} />
      <T x={150} y={232} s={13} f={GRAU}>{g.privat}</T>
      <Pfeil p={p} x1={262} y1={120} x2={346} y2={120} />
      <rect x={350} y={50} width={300} height={140} rx={12} fill="#ffffff" stroke={DUNKEL} strokeWidth={1.5} />
      <T x={372} y={82} s={17} w={800} a="start">{g.anfrage}</T>
      <T x={372} y={112} s={14} f={GRAU} a="start">{g.zeit}</T>
      <T x={372} y={138} s={14} f={GRAU} a="start">{g.an}</T>
      <Siegel x={384} y={164} />
      <T x={404} y={169} s={14} w={700} a="start">{g.signatur}</T>
      <Pfeil p={p} x1={652} y1={120} x2={736} y2={120} />
      <Knoten x={850} y={120} titel={g.knoten.replace("{x}", "B")} />
      <T x={850} y={180} s={13} f={GRAU}>{g.prueft}</T>
      <circle cx={850} cy={232} r={11} fill="#fee2e2" stroke={ROT} strokeWidth={2} />
      <path d="M845 227 l10 10 M855 227 l-10 10" stroke={ROT} strokeWidth={2.5} strokeLinecap="round" />
      <Pfeil p={p} x1={560} y1={232} x2={833} y2={232} farbe="r" strich />
      <T x={545} y={237} s={13} f={ROT} a="end">{g.wiederholt}</T>
    </Rahmen>
  );
}

/** 2 — die Serverliste als Dokument, Signaturen, nur hoehere Version */
export function GrafikServerliste({ g, b }: { g: G; b: B }) {
  const p = "n8b";
  const zeilen: [string, string, string, string, boolean][] = [
    ["pumpfoil.org", "a3F9…", "pumpfoil.org", "DE", false],
    ["node-a.example", "7bQ1…", `${g.betreiber} A`, "AT", false],
    ["node-b.example", "Zx4e…", `${g.betreiber} B`, "PL", false],
    ["node-x.example", "m0Lk…", `${g.betreiber} X`, "—", true],
  ];
  const sx = [90, 300, 420, 610];
  return (
    <Rahmen h={380} label={g.cap2}>
      <Defs p={p} />
      <rect x={60} y={20} width={640} height={300} rx={14} fill="#ffffff" stroke={CYAN} strokeWidth={2} />
      <path d="M60 34 a14 14 0 0 1 14 -14 H686 a14 14 0 0 1 14 14 V68 H60 Z" fill={NAVY} />
      <T x={86} y={51} s={18} w={800} f="#ffffff" a="start">{b.liste}</T>
      <T x={676} y={51} s={15} w={700} f={CYAN} a="end">{g.version} 42</T>
      {[g.server, g.schluessel, g.betreiber, g.land].map((k, i) => <T key={i} x={sx[i]} y={96} s={12} w={800} f={GRAU} a="start">{k.toUpperCase()}</T>)}
      {zeilen.map(([s, k, o, l, sperr], i) => {
        const y = 128 + i * 34;
        return (
          <g key={i}>
            <line x1={80} y1={y - 22} x2={680} y2={y - 22} stroke="#e2e8f0" strokeWidth={1} />
            <T x={sx[0]} y={y} s={15} w={700} f={sperr ? GRAU : DUNKEL} a="start">{s}</T>
            <T x={sx[1]} y={y} s={14} f={sperr ? GRAU : "#155e75"} a="start">{k}</T>
            <T x={sx[2]} y={y} s={14} f={sperr ? GRAU : DUNKEL} a="start">{o}</T>
            <T x={sx[3]} y={y} s={14} f={sperr ? GRAU : DUNKEL} a="start">{l}</T>
            {sperr && <>
              <line x1={86} y1={y - 5} x2={560} y2={y - 5} stroke={ROT} strokeWidth={2} />
              <rect x={590} y={y - 18} width={92} height={24} rx={12} fill="#fee2e2" />
              <T x={636} y={y - 1} s={12} w={800} f={ROT}>{g.gesperrt}</T>
            </>}
          </g>
        );
      })}
      <line x1={80} y1={262} x2={680} y2={262} stroke="#e2e8f0" strokeWidth={1} />
      <Siegel x={100} y={291} r={13} />
      <Siegel x={134} y={291} r={13} />
      <Siegel x={168} y={291} r={13} an={false} />
      <T x={194} y={296} s={14} w={700} a="start">2 / 3 {g.signaturen}</T>
      {/* Versionen rechts */}
      {[["41", g.alt, false], ["42", "", true], ["43", g.neu, false]].map(([v, t, akt], i) => {
        const y = 80 + i * 92;
        return (
          <g key={i}>
            <rect x={760} y={y - 30} width={200} height={60} rx={10} fill={akt ? "#ecfeff" : "#f8fafc"} stroke={akt ? CYAN : "#cbd5e1"} strokeWidth={2} />
            <T x={782} y={y + 6} s={17} w={800} a="start">{`${g.version} ${v}`}</T>
            {t && <T x={940} y={y + 5} s={13} f={GRAU} a="end">{t as string}</T>}
          </g>
        );
      })}
      <Pfeil p={p} x1={704} y1={170} x2={756} y2={80} farbe="r" strich />
      <path d="M720 108 l10 10 M730 108 l-10 10" stroke={ROT} strokeWidth={2.5} strokeLinecap="round" />
      <Pfeil p={p} x1={704} y1={170} x2={756} y2={264} farbe="g" />
      <circle cx={726} cy={232} r={9} fill="#dcfce7" stroke={GRUEN} strokeWidth={2} />
      <path d="M722 232 l3 3 l6 -6" fill="none" stroke={GRUEN} strokeWidth={2} strokeLinecap="round" />
      <T x={500} y={360} s={14} f={GRAU} kursiv>{g.nurHoeher}</T>
    </Rahmen>
  );
}

/** 3 — Wurzeln setzen den Arbeitsschluessel ein, er signiert die Routine */
export function GrafikArbeit({ g, b }: { g: G; b: B }) {
  const p = "n8c";
  return (
    <Rahmen h={300} label={g.cap3}>
      <Defs p={p} />
      <rect x={30} y={60} width={290} height={120} rx={14} fill={NAVY} />
      <Schluessel x={66} y={100} s={0.8} />
      <Schluessel x={150} y={100} s={0.8} />
      <Schluessel x={234} y={100} an={false} s={0.8} />
      <T x={175} y={146} s={17} w={800} f="#ffffff">{b.wurzeln}</T>
      <T x={175} y={166} s={13} f={CYAN}>{g.selten}</T>
      <Pfeil p={p} x1={322} y1={120} x2={398} y2={120} />
      <T x={360} y={210} s={13} f={GRAU}>{g.setztEin}</T>
      <line x1={360} y1={124} x2={360} y2={194} stroke={HELL} strokeWidth={1.5} strokeDasharray="3 3" />
      <rect x={402} y={80} width={250} height={80} rx={12} fill="#f1f5f9" stroke="#94a3b8" strokeWidth={2} />
      <Schluessel x={430} y={120} s={0.7} />
      <T x={549} y={116} s={17} w={800}>{b.arbeit}</T>
      <T x={549} y={138} s={13} f={GRAU}>{g.routine}</T>
      <Pfeil p={p} x1={654} y1={108} x2={690} y2={72} />
      <Pfeil p={p} x1={654} y1={132} x2={690} y2={168} />
      <Dokument x={716} y={70} />
      <T x={744} y={75} s={15} w={700} a="start">{g.fassung}</T>
      <Dokument x={716} y={170} />
      <T x={744} y={175} s={15} w={700} a="start">{g.freigabe}</T>
      <Dokument x={716} y={252} durch />
      <T x={744} y={257} s={12.5} w={700} f={ROT} a="start">{g.entzogen}</T>
    </Rahmen>
  );
}

/** 4 — versiegelte Event-Daten: der Knoten dazwischen kann nicht lesen */
export function GrafikVersiegelt({ g, b }: { g: G; b: B }) {
  const p = "n8d";
  return (
    <Rahmen h={250} label={g.cap4}>
      <Defs p={p} />
      <Knoten x={150} y={110} titel={b.heimat} />
      <Pfeil p={p} x1={262} y1={110} x2={386} y2={110} />
      <Paket x={322} y={76} />
      <T x={322} y={150} s={13} f="#b45309">{g.versiegelt}</T>
      <Knoten x={500} y={110} w={220} titel={b.weiter} />
      <Schloss x={500} y={176} />
      <T x={500} y={214} s={13} f={GRAU}>{g.kannNicht}</T>
      <Pfeil p={p} x1={612} y1={110} x2={736} y2={110} />
      <Paket x={676} y={76} />
      <Knoten x={850} y={110} titel={g.gastgeber} />
      <Schloss x={850} y={176} offen />
      <T x={850} y={214} s={13} f={GRUEN} w={700}>{g.oeffnet}</T>
    </Rahmen>
  );
}

/** 5 — eine Loeschung reist als signierte Marke ueberallhin */
export function GrafikLoeschen({ g, b }: { g: G; b: B }) {
  const p = "n8e";
  const ziele = [60, 150, 240];
  return (
    <Rahmen h={310} label={g.cap5}>
      <Defs p={p} />
      {/* Fahrer */}
      <circle cx={80} cy={128} r={16} fill={HELL} />
      <path d="M50 182 a30 30 0 0 1 60 0 Z" fill={HELL} />
      <T x={80} y={212} s={14} w={700}>{g.loescht}</T>
      <Pfeil p={p} x1={118} y1={150} x2={206} y2={150} />
      <Knoten x={320} y={150} titel={b.heimat} />
      {ziele.map((y, i) => (
        <g key={i}>
          <Pfeil p={p} x1={432} y1={150} x2={676} y2={y} farbe="r" />
          <Knoten x={790} y={y} titel={g.knoten.replace("{x}", ["A", "B", "C"][i])} />
          <Dokument x={928} y={y} w={28} h={34} siegel={false} durch />
        </g>
      ))}
      <rect x={470} y={136} width={150} height={26} rx={13} fill="#fee2e2" />
      <T x={545} y={154} s={12} w={800} f={ROT}>{g.marke}</T>
      <T x={928} y={292} s={13} f={GRAU} a="end">{`${g.weg} · ${g.minuten}`}</T>
    </Rahmen>
  );
}
