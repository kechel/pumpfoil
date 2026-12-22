import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { NerdNav } from "../components/NerdNav";
import { useI18n } from "../i18n";
import { NERD10, type N10 } from "./nerd10.i18n";
import { useSprachSeite, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 10: Ein Board, jede Uhr. Entwurf 18.12.2026, veroeffentlicht 22.12.2026 mit dem Performance-Board
// fuer alle (Einstellungen › Federation verlinkt hierher). Vorerst nur Deutsch + Englisch, andere Sprachen fallen auf Englisch
// zurueck — deshalb noch keine Sprach-Adressen und nicht in SPRACH_SEITEN/Sitemap. Inhalt: nerd10.i18n.ts.

function H({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-3 mt-10 border-b border-slate-800 pb-1 text-lg font-bold text-slate-100">{children}</h2>;
}
// Rich-Markup wie Teil 9: **fett**, `code`, *kursiv*, [label](/pfad)
function RT({ children }: { children: string }) {
  const nodes: React.ReactNode[] = [];
  const re = /\*\*([^*]+?)\*\*|`([^`]+?)`|\*([^*]+?)\*|\[([^\]]+?)\]\(([^)]+?)\)/g;
  let last = 0, i = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(children))) {
    if (m.index > last) nodes.push(children.slice(last, m.index));
    if (m[1] !== undefined) nodes.push(<b key={i++}>{m[1]}</b>);
    else if (m[2] !== undefined) nodes.push(<code key={i++} className="rounded bg-slate-800/70 px-1 py-0.5 text-[0.85em]">{m[2]}</code>);
    else if (m[3] !== undefined) nodes.push(<i key={i++}>{m[3]}</i>);
    else nodes.push(<Link key={i++} to={m[5]} className="text-brand-400 hover:underline">{m[4]}</Link>);
    last = re.lastIndex;
  }
  if (last < children.length) nodes.push(children.slice(last));
  return <>{nodes}</>;
}
function Pr({ children }: { children: string }) {
  return <p className="mt-3 text-sm text-slate-300"><RT>{children}</RT></p>;
}
function Liste({ items }: { items: string[] }) {
  return (
    <ul className="mt-2 space-y-1.5 text-sm text-slate-300">
      {items.map((x, i) => (
        <li key={i} className="flex gap-2"><span className="mt-[0.45em] h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" /><span><RT>{x}</RT></span></li>
      ))}
    </ul>
  );
}

// ---- Nachbauten des Boards (feste Farben auf Weiss wie die Schaubilder in Teil 7–9; Fahrer erfunden wie in der Werbung) ----
const NAVY = "#0f172a", GRAU = "#475569", LINIE = "#e2e8f0", CY = "#22d3ee", CYD = "#0e7490";
function Bild({ children, cap }: { children: React.ReactNode; cap?: string }) {
  return (
    <figure className="my-4 overflow-hidden rounded-xl border border-slate-800 bg-white">
      <div className="overflow-x-auto"><div className="min-w-[560px] p-3" style={{ color: NAVY }}>{children}</div></div>
      {cap && <figcaption className="border-t border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-400">{cap}</figcaption>}
    </figure>
  );
}
function Reiter({ namen, an }: { namen: string[]; an: number }) {
  return (
    <div className="mb-3 inline-flex gap-1 rounded-xl p-1" style={{ background: LINIE }}>
      {namen.map((n, i) => (
        <span key={i} className="rounded-lg px-3 py-1 text-xs font-semibold"
          style={i === an ? { background: "#fff", color: NAVY } : { color: GRAU }}>{n}</span>
      ))}
    </div>
  );
}
function Kacheln({ c }: { c: N10["tour"]["tage"] }) {
  const werte = ["31", "72 %", "3", "19 %", "58 %", "412"];
  return (
    <Bild>
      <Reiter namen={c.reiter} an={0} />
      <div className="grid grid-cols-3 gap-2">
        {werte.map((w, i) => (
          <div key={i} className="rounded-xl border px-3 py-2 text-center"
            style={i === 5 ? { background: "#ecfeff", borderColor: "#67e8f9" } : { borderColor: LINIE }}>
            <div className="text-xl font-black" style={{ color: NAVY }}>{w}</div>
            <div className="text-[11px]" style={{ color: i === 5 ? CYD : GRAU, fontWeight: i === 5 ? 800 : 400 }}>{c.kacheln[i]}</div>
          </div>
        ))}
      </div>
    </Bild>
  );
}
// Erkennbare Fantasienamen (Jan 18.12.2026): Mustermann-Varianten je Sprache und Spitznamen wie PumpfoilJack
const RANG: [string, string, number, number][] = [["Sir Pumpalot", "#7c3aed", 41, 1286], ["El Pumpador", "#ea580c", 38, 1174],
  ["FoilingMarie", "#0891b2", 44, 1102], ["PumpfoilJack", "#16a34a", 29, 987], ["Lady Liftoff", "#db2777", 35, 912]];
function Rangliste({ c, reiter }: { c: N10["tour"]["rang"]; reiter: string[] }) {
  return (
    <Bild>
      <Reiter namen={reiter} an={1} />
      {RANG.map(([n, farbe, d, pt], i) => (
        <div key={n} className="mt-1 flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm"
          style={i === 2 ? { background: "#ecfeff", boxShadow: `inset 4px 0 0 ${CY}` } : { background: "#f1f5f9" }}>
          <span className="w-4 text-center font-semibold" style={{ color: GRAU }}>{i + 1}</span>
          <span className="flex h-7 w-7 items-center justify-center rounded-full text-xs font-black text-white" style={{ background: farbe }}>{n[0]}</span>
          <span className="flex-1" style={{ color: NAVY }}>{n}{i === 2 && <span className="ml-2 rounded px-1.5 text-[10px] font-black" style={{ background: CY, color: "#04202a" }}>{c.you}</span>}</span>
          <span className="text-xs" style={{ color: GRAU }}>{d} {c.days}</span>
          <span className="w-24 text-right font-black" style={{ color: NAVY }}>{pt} <span className="text-[10px] font-bold uppercase" style={{ color: "#64748b" }}>{c.points}</span></span>
        </div>
      ))}
    </Bild>
  );
}
function Verlauf({ c }: { c: N10["tour"]["verlauf"] }) {
  const pkt: [number, number][] = [[16, 62], [15, 70], [17, 57], [8, 56], [14, 58], [23, 60], [11, 83], [9, 77], [9, 79], [13, 65],
    [13, 60], [22, 55], [18, 73], [10, 74], [29, 30], [30, 46], [19, 61], [13, 52], [21, 46], [10, 25], [34, 51], [38, 48], [4, 95], [19, 55]];
  const W = 640, H = 230, L = 44, R = 12, T = 22, B = 16;
  const x = (i: number) => L + (i * (W - L - R)) / (pkt.length - 1);
  const y = (p: number) => T + ((100 - p) / 100) * (H - T - B);
  return (
    <Bild cap={c.hint}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="mr-2 text-sm font-bold" style={{ color: NAVY }}>{c.titel}</span>
        {c.kats.map((k, i) => (
          <span key={k} className="rounded-lg px-2 py-0.5 text-[11px] font-semibold"
            style={i === 0 ? { background: CY, color: "#04202a" } : { background: "#f1f5f9", color: "#334155" }}>{k}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="img" aria-label={c.titel}>
        <rect x={L} y={y(100)} width={W - L - R} height={y(80) - y(100)} fill="#dcfce7" />
        <rect x={L} y={y(80)} width={W - L - R} height={y(50) - y(80)} fill="#fef3c7" />
        <line x1={L} x2={W - R} y1={y(0)} y2={y(0)} stroke="#cbd5e1" />
        {[100, 80, 50, 0].map((v) => <text key={v} x={L - 6} y={y(v) + 4} textAnchor="end" fontSize={11} fill={GRAU}>{v}%</text>)}
        <polyline points={pkt.map(([, p], i) => `${x(i)},${y(p)}`).join(" ")} fill="none" stroke={CY} strokeWidth={2.5} />
        {pkt.map(([pl, p], i) => (
          <g key={i}>
            <circle cx={x(i)} cy={y(p)} r={4} fill={CY} />
            <text x={x(i)} y={y(p) - 8} textAnchor="middle" fontSize={11} fontWeight={700} fill={NAVY}>{pl}</text>
          </g>
        ))}
      </svg>
    </Bild>
  );
}

export default function NerdAnalysen10() {
  const { lang } = useI18n();
  const c = NERD10[lang] ?? (lang.startsWith("de") || lang === "gsw" ? NERD10.de : undefined) ?? NERD10.en!;
  useSprachSeite("/nerd-analysen-10", lang, c.h1, ohneMarkup(c.subtitle));
  return (
    <div className="w-full">
      <Link to="/nerd-analysen-9" className="text-sm text-brand-400 hover:underline">{c.back}</Link>
      <h1 className="mb-1 mt-4 flex items-center gap-2 text-2xl font-bold">
        <FoilIcon className="h-7 w-7 text-brand-400" /> {c.h1}
      </h1>
      <p className="mb-2 text-sm text-slate-400">{c.subtitle}</p>
      <Pr>{c.intro}</Pr>

      <H>{c.board.h}</H>
      <Pr>{c.board.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-brand-500 bg-slate-900/60 p-4"><Liste items={c.board.li} /></div>

      <H>{c.frist.h}</H>
      <Pr>{c.frist.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-brand-500 bg-slate-900/60 p-4"><Liste items={c.frist.li} /></div>

      <H>{c.tour.h}</H>
      <Pr>{c.tour.p}</Pr>
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.tage.h}</h3>
      <Pr>{c.tour.tage.p}</Pr>
      <Kacheln c={c.tour.tage} />
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.rang.h}</h3>
      <Pr>{c.tour.rang.p}</Pr>
      <Liste items={c.tour.rang.li} />
      <Rangliste c={c.tour.rang} reiter={c.tour.tage.reiter} />
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.verlauf.h}</h3>
      <Pr>{c.tour.verlauf.p}</Pr>
      <Verlauf c={c.tour.verlauf} />
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.punkte.h}</h3>
      <Pr>{c.tour.punkte.p}</Pr>
      <p className="mt-4 rounded-lg border border-slate-800 bg-slate-900/40 px-3 py-2 text-xs text-slate-400">{c.tour.spiel}</p>

      <H>{c.privat.h}</H>
      <Pr>{c.privat.p}</Pr>

      <H>{c.warum.h}</H>
      <Pr>{c.warum.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-amber-500 bg-slate-900/60 p-4"><Liste items={c.warum.li} /></div>
      <p className="mt-2 text-xs text-slate-400"><RT>{c.warum.p2}</RT></p>

      <H>{c.netz.h}</H>
      <Pr>{c.netz.p}</Pr>
      <H>{c.wege.h}</H>
      <Pr>{c.wege.p}</Pr>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        {[c.wege.app, c.wege.konto].map((w, i) => (
          <div key={i} className={`rounded-xl border bg-slate-900/60 p-4 ${i === 0 ? "border-brand-500/60" : "border-slate-800"}`}>
            <div className="text-[11px] font-bold uppercase tracking-wider text-brand-400">{i === 0 ? "1" : "2"}</div>
            <h3 className="text-base font-bold text-slate-100">{w.titel}</h3>
            <Liste items={w.li} />
          </div>
        ))}
      </div>
      <Pr>{c.wege.p2}</Pr>

      <p className="mt-6 rounded-lg border border-slate-800 px-3 py-2 text-xs text-slate-400"><RT>{c.hinweis}</RT></p>

      <NerdNav current={10} />
    </div>
  );
}
