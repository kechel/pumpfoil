import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { NerdNav } from "../components/NerdNav";
import { useI18n, useT } from "../i18n";
import { useFt } from "../federation/i18n";
import { NERD9, type N9 } from "./nerd9.i18n";
import { useSprachSeite, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 9: Legal stuff, Garmin-Daten im Netz (Entwurf 09.12.2026, Jan: „part 9 legal stuff", „gern auch
// schoen layouted wie der flyer ein bisschen"). Inhalt aus docs/federation/GARMIN-REGELN.md, Technik app/garmin_teilbar.py.
// Veroeffentlicht 09.12.2026 (Jan: part 9 ist prima so, bitte dann verlinken im menue): Menue (neu), Teil-Navigation,
// Startseite, Sitemap, llms.txt; auch aus dem Umschalter Datenquelle der Session-Details verlinkt.

function H({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-3 mt-10 border-b border-slate-800 pb-1 text-lg font-bold text-slate-100">{children}</h2>;
}
function Code({ children }: { children: React.ReactNode }) {
  return <code className="rounded bg-slate-800/70 px-1 py-0.5 text-[0.85em] text-brand-600 dark:text-brand-300">{children}</code>;
}
// Rich-Markup: **fett**, `code`, *kursiv*, [label](/pfad) — hier auch externe Links (https://…, neuer Tab).
function RT({ children }: { children: string }) {
  const s = children;
  const nodes: React.ReactNode[] = [];
  const re = /\*\*([^*]+?)\*\*|`([^`]+?)`|\*([^*]+?)\*|\[([^\]]+?)\]\(([^)]+?)\)/g;
  let last = 0, i = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(s))) {
    if (m.index > last) nodes.push(s.slice(last, m.index));
    if (m[1] !== undefined) nodes.push(<b key={i++}>{m[1]}</b>);
    else if (m[2] !== undefined) nodes.push(<Code key={i++}>{m[2]}</Code>);
    else if (m[3] !== undefined) nodes.push(<i key={i++}>{m[3]}</i>);
    else if (m[5].startsWith("http")) nodes.push(<a key={i++} href={m[5]} target="_blank" rel="noopener noreferrer" className="text-brand-400 hover:underline">{m[4]}</a>);
    else nodes.push(<Link key={i++} to={m[5]} className="text-brand-400 hover:underline">{m[4]}</Link>);
    last = re.lastIndex;
  }
  if (last < s.length) nodes.push(s.slice(last));
  return <>{nodes}</>;
}
function Pr({ children }: { children: string }) {
  return <p className="mt-3 text-sm text-slate-300"><RT>{children}</RT></p>;
}
function Haken({ items }: { items: string[] }) {
  return (
    <ul className="mt-2 space-y-1.5 text-sm text-slate-300">
      {items.map((x, i) => (
        <li key={i} className="flex gap-2"><span className="mt-[0.45em] h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" /><span><RT>{x}</RT></span></li>
      ))}
    </ul>
  );
}

/** Karte wie im Flyer: farbiger Rand links, Titel mit Marke, Vertrag klein darunter */
function Karte({ titel, tag, unter, ok, children }: { titel: string; tag: string; unter: string; ok: boolean; children: React.ReactNode }) {
  return (
    <div className={`rounded-xl border border-slate-800 bg-slate-900/60 p-4 ${ok ? "border-l-4 border-l-emerald-500" : "border-l-4 border-l-amber-500"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-base font-bold text-slate-100">{titel}</h3>
        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${ok
          ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" : "bg-amber-500/15 text-amber-700 dark:text-amber-300"}`}>{tag}</span>
      </div>
      <p className="mt-0.5 text-xs text-slate-400">{unter}</p>
      {children}
    </div>
  );
}

/** Schaubild: zwei Wege von der Uhr zu pumpfoil.org, nur der App-Weg ins Netz (feste Farben auf Weiss wie Teil 7/8) */
function ZweiWege({ b }: { b: N9["bild"] }) {
  const NAVY = "#0f172a", CY = "#0891b2", GR = "#059669", AM = "#d97706", GRAU = "#64748b";
  const Box = ({ x, y, w, h, titel, unter, farbe }: { x: number; y: number; w: number; h: number; titel: string; unter?: string; farbe: string }) => (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={10} fill="#fff" stroke={farbe} strokeWidth={2} />
      <text x={x + w / 2} y={y + (unter ? h / 2 - 3 : h / 2 + 5)} textAnchor="middle" fontSize={14} fontWeight={700} fill={NAVY}>{titel}</text>
      {unter && <text x={x + w / 2} y={y + h / 2 + 14} textAnchor="middle" fontSize={10.5} fill={GRAU}>{unter}</text>}
    </g>
  );
  const Pfeil = ({ x1, y1, x2, y2, farbe, gestrichelt }: { x1: number; y1: number; x2: number; y2: number; farbe: string; gestrichelt?: boolean }) => (
    <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={farbe} strokeWidth={2.5} strokeDasharray={gestrichelt ? "6 5" : undefined}
      markerEnd={`url(#n9-${farbe.slice(1)})`} />
  );
  return (
    <svg viewBox="0 0 680 290" className="block h-auto w-full" role="img" aria-label={b.cap}>
      <defs>
        {[CY, GR, AM, GRAU].map((f) => (
          <marker key={f} id={`n9-${f.slice(1)}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" fill={f} />
          </marker>
        ))}
      </defs>
      <Box x={16} y={115} w={120} h={58} titel={b.uhr} farbe={NAVY} />
      <Box x={190} y={40} w={160} h={58} titel={b.app} unter={b.appUnter} farbe={GR} />
      <Box x={190} y={190} w={160} h={58} titel={b.gc} unter={b.gcUnter} farbe={AM} />
      <Box x={404} y={115} w={120} h={58} titel={b.server} farbe={CY} />
      <Box x={570} y={115} w={96} h={58} titel={b.netz} farbe={NAVY} />
      <Pfeil x1={136} y1={132} x2={188} y2={78} farbe={GR} />
      <Pfeil x1={136} y1={156} x2={188} y2={210} farbe={AM} />
      <Pfeil x1={350} y1={78} x2={402} y2={132} farbe={GR} />
      <Pfeil x1={350} y1={210} x2={402} y2={156} farbe={AM} />
      {/* App-Fassung ins Netz */}
      <Pfeil x1={524} y1={136} x2={568} y2={136} farbe={GR} />
      <text x={546} y={104} textAnchor="middle" fontSize={10.5} fontWeight={700} fill={GR}>{b.teilt}</text>
      {/* Garmin-Connect-Fassung bleibt */}
      <line x1={524} y1={158} x2={556} y2={158} stroke={AM} strokeWidth={2.5} strokeDasharray="6 5" />
      <line x1={556} y1={150} x2={556} y2={166} stroke={AM} strokeWidth={3} />
      <text x={674} y={196} textAnchor="end" fontSize={10.5} fontWeight={700} fill={AM}>{b.bleibt}</text>
      <text x={464} y={268} textAnchor="middle" fontSize={10.5} fill={GRAU}>{b.eigene}</text>
      <Pfeil x1={464} y1={256} x2={464} y2={176} farbe={GRAU} gestrichelt />
    </svg>
  );
}

export default function NerdAnalysen9() {
  const { lang } = useI18n();
  const t = useT();
  const c = NERD9[lang] ?? NERD9.en!;
  const ft = useFt();
  useSprachSeite("/nerd-analysen-9", lang, c.h1, ohneMarkup(c.subtitle));
  return (
    <div className="w-full">
      <Link to="/nerd-analysen-8" className="text-sm text-brand-400 hover:underline">{c.back}</Link>
      {/* 22.12.2026: Netz ruht — Performance-Board und Events nehmen seitdem die bessere Aufnahme, nicht die teilbare */}
      <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-slate-200">
        <b>{ft("ruht.titel")}.</b>{" "}
        <Link to="/nerd-analysen-10" className="text-brand-600 underline dark:text-brand-300">{ft("ruht.link")}</Link>
      </p>
      <h1 className="mb-1 mt-4 flex items-center gap-2 text-2xl font-bold">
        <FoilIcon className="h-7 w-7 text-brand-400" /> {c.h1}
      </h1>
      <p className="mb-2 text-sm text-slate-400">{c.subtitle}</p>
      <Pr>{c.intro}</Pr>

      <figure className="my-5 overflow-hidden rounded-xl border border-slate-800 bg-white">
        <div className="overflow-x-auto"><div className="min-w-[640px] p-2"><ZweiWege b={c.bild} /></div></div>
        <figcaption className="border-t border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-400">{c.bild.cap}</figcaption>
      </figure>

      <H>{c.wege.h}</H>
      <Pr>{c.wege.p}</Pr>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <Karte titel={c.wege.ciq.titel} tag={c.wege.ciq.tag} unter={c.wege.ciq.vertrag} ok><Haken items={c.wege.ciq.li} /></Karte>
        <Karte titel={c.wege.gc.titel} tag={c.wege.gc.tag} unter={c.wege.gc.vertrag} ok={false}><Haken items={c.wege.gc.li} /></Karte>
      </div>
      <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/40 p-3 text-sm text-slate-300"><RT>{c.wege.frage}</RT></div>

      <H>{c.daten.h}</H>
      <Pr>{c.daten.p}</Pr>
      <div className="mt-4 overflow-hidden rounded-xl border border-slate-800">
        {c.daten.zeilen.map((z, i) => (
          <div key={i} className={`grid gap-1 p-3 text-sm sm:grid-cols-[9rem_1fr] sm:gap-4 ${i ? "border-t border-slate-800" : ""} ${i === c.daten.zeilen.length - 1 ? "bg-slate-900/60" : ""}`}>
            <div>
              <div className={`font-bold ${i === c.daten.zeilen.length - 1 ? "text-red-700 dark:text-red-300" : "text-slate-100"}`}>{z.stufe}</div>
              {z.wer && <div className="text-xs text-slate-400">{z.wer}</div>}
            </div>
            <div className="text-slate-300">{z.was}</div>
          </div>
        ))}
      </div>
      <Pr>{c.daten.p2}</Pr>

      <H>{c.bis.h}</H>
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"><Haken items={c.bis.li} /></div>

      <H>{c.umschalter.h}</H>
      <Pr>{c.umschalter.p}</Pr>
      {/* Nachbau des Umschalters (SessionDetail.tsx, „gv.*"), nicht klickbar */}
      <div className="mt-4 rounded-xl border border-slate-700 bg-slate-900/60 p-3 text-sm" aria-hidden>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-slate-300">{t("gv.title")}</span>
          <span className="rounded-lg bg-brand-500 px-2.5 py-1 text-xs font-semibold text-slate-950">Garmin Connect</span>
          <span className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-200">{t("gv.app")}</span>
        </div>
      </div>
      <p className="mt-2 text-xs text-slate-400">{c.umschalter.beispiel}</p>

      <H>{c.garmin.h}</H>
      <Pr>{c.garmin.p}</Pr>
      <p className="mt-6 rounded-lg border border-slate-800 px-3 py-2 text-xs text-slate-400"><RT>{c.hinweis}</RT></p>


      <NerdNav current={9} />
    </div>
  );
}
