import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { NerdNav } from "../components/NerdNav";
import { useI18n } from "../i18n";
import { NERD10 } from "./nerd10.i18n";
import { useSeo, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 10: Performance 2027 (bis 24.12. „Ein Board, jede Uhr"). Entwurf 18.12.2026, veroeffentlicht 22.12.2026 mit dem Performance-Board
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

// ---- Overlays aus der Kampagne „Performance Board" (Jan 22.12.2026: „das overlay ist doch viel schoener"): dieselben Karten
// wie in den Shorts, Englisch, Fahrer erfunden. public/nerd/teil10-*.webp, dunkle Karte mit durchsichtigem Rand.
type Overlay = { bild: string; b: number; h: number; alt: string };
function Overlays({ liste }: { liste: Overlay[] }) {
  return (
    <div className={`my-5 grid items-center gap-4 ${liste.length === 1 ? "max-w-md" : liste.length === 2 ? "max-w-4xl sm:grid-cols-2" : "sm:grid-cols-2 xl:grid-cols-3"}`}>
      {liste.map((o) => (
        <img key={o.bild} src={`/nerd/teil10-${o.bild}.webp`} width={o.b} height={o.h} alt={o.alt} loading="lazy" decoding="async"
          className="mx-auto h-auto w-full max-w-md" />
      ))}
    </div>
  );
}

export default function NerdAnalysen10() {
  const { lang } = useI18n();
  const c = NERD10[lang] ?? (lang.startsWith("de") || lang === "gsw" ? NERD10.de : undefined) ?? NERD10.en!;
  const zweiWege: Overlay = { bild: "two-ways-in", b: 964, h: 916, alt: [c.wege.app, c.wege.konto].map((w) => `${w.titel}: ${w.li.join(", ")}`).join(". ") };
  useSeo(c.h1, ohneMarkup(c.subtitle), "/nerd-analysen-10");
  return (
    <div className="w-full">
      <Link to="/nerd-analysen-9" className="text-sm text-brand-400 hover:underline">{c.back}</Link>
      <h1 className="mb-1 mt-4 flex items-center gap-2 text-2xl font-bold">
        <FoilIcon className="h-7 w-7 text-brand-400" /> {c.h1}
      </h1>
      <p className="mb-2 text-sm text-slate-400">{c.subtitle}</p>
      <Pr>{c.intro}</Pr>
      <Overlays liste={[
        zweiWege,
        { bild: "season-2027", b: 964, h: 569, alt: "Season 2027 starts January 1. Every day counts." }]} />

      <H>{c.board.h}</H>
      <Pr>{c.board.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-brand-500 bg-slate-900/60 p-4"><Liste items={c.board.li} /></div>
      <Overlays liste={[
        { bild: "same-day-everyone", b: 964, h: 852, alt: "Same day. Everyone." },
        { bild: "four-ways-to-score", b: 964, h: 991, alt: "Four ways to score." },
        { bild: "points", b: 964, h: 1126, alt: "25 for the win. +1 per day on the water." }]} />

      <H>{c.frist.h}</H>
      <Pr>{c.frist.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-brand-500 bg-slate-900/60 p-4"><Liste items={c.frist.li} /></div>

      <H>{c.tour.h}</H>
      <Pr>{c.tour.p}</Pr>
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.tage.h}</h3>
      <Pr>{c.tour.tage.p}</Pr>
      <Overlays liste={[{ bild: "your-numbers", b: 964, h: 1036, alt: c.tour.tage.h }]} />
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.rang.h}</h3>
      <Pr>{c.tour.rang.p}</Pr>
      <Liste items={c.tour.rang.li} />
      <Overlays liste={[{ bild: "season-ranking", b: 875, h: 1199, alt: c.tour.rang.h }]} />
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.verlauf.h}</h3>
      <Pr>{c.tour.verlauf.p}</Pr>
      <Overlays liste={[{ bild: "place-per-day", b: 964, h: 1112, alt: c.tour.verlauf.h }]} />
      <h3 className="mt-6 text-base font-bold text-slate-100">{c.tour.punkte.h}</h3>
      <Pr>{c.tour.punkte.p}</Pr>
      <p className="mt-4 rounded-lg border border-slate-800 bg-slate-900/40 px-3 py-2 text-xs text-slate-400">{c.tour.spiel}</p>

      <H>{c.privat.h}</H>
      <Pr>{c.privat.p}</Pr>
      <Overlays liste={[{ bild: "privacy", b: 964, h: 657, alt: "Race everyone. Stay private." }]} />

      <H>{c.warum.h}</H>
      <Pr>{c.warum.p}</Pr>
      <Overlays liste={[{ bild: "story-teil1", b: 964, h: 742, alt: "I built a decentralized platform. Legal hurdles stopped it — so far." }]} />
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-amber-500 bg-slate-900/60 p-4"><Liste items={c.warum.li} /></div>
      <p className="mt-2 text-xs text-slate-400"><RT>{c.warum.p2}</RT></p>

      <H>{c.netz.h}</H>
      <Pr>{c.netz.p}</Pr>
      <H>{c.wege.h}</H>
      <Pr>{c.wege.p}</Pr>
      <Overlays liste={[
        zweiWege,
        { bild: "get-in", b: 964, h: 714, alt: "Get on the board. Takes two minutes." }]} />
      <Pr>{c.wege.p2}</Pr>

      <p className="mt-6 rounded-lg border border-slate-800 px-3 py-2 text-xs text-slate-400"><RT>{c.hinweis}</RT></p>

      <NerdNav current={10} />
    </div>
  );
}
