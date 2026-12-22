import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { NetzRuhtHinweis } from "../federation/NetzRuhtHinweis";
import { NerdNav } from "../components/NerdNav";
import { useI18n } from "../i18n";
import { NERD8 } from "./nerd8.i18n";
import { Vertrauensbild } from "./Nerd8Bild";
import { GrafikAnfrage, GrafikArbeit, GrafikLoeschen, GrafikServerliste, GrafikVersiegelt } from "./Nerd8Grafiken";
import { useSprachSeite, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 8: Federation, Vertrauen und Weiterreichen (Entwurf 07.12.2026, Jan: „bau direkt mal teil 8").
// Veroeffentlicht 07.12.2026 (Jan: „teil 8 passt so"): Sidebar (mit Teil 7 als neu), NerdNav, Startseite, Sitemap, llms.txt.

function H({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-3 mt-10 border-b border-slate-800 pb-1 text-lg font-bold text-slate-100">{children}</h2>;
}
function Code({ children }: { children: React.ReactNode }) {
  return <code className="rounded bg-slate-800/70 px-1 py-0.5 text-[0.85em] text-brand-600 dark:text-brand-300">{children}</code>;
}
// Rich-Markup: **fett**, `code`, *kursiv*, [label](/pfad). Bewusst kopiert statt geteilt (wie Teil 3-6).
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
    else if (m[4] !== undefined) nodes.push(<Link key={i++} to={m[5]} className="text-brand-400 hover:underline">{m[4]}</Link>);
    last = re.lastIndex;
  }
  if (last < s.length) nodes.push(s.slice(last));
  return <>{nodes}</>;
}
function Pr({ children }: { children: string }) {
  return <p className="mt-3 text-sm text-slate-300"><RT>{children}</RT></p>;
}
function List({ items, nummeriert }: { items: string[]; nummeriert?: boolean }) {
  const cls = `my-3 space-y-1.5 pl-5 text-sm text-slate-300 ${nummeriert ? "list-decimal" : "list-disc"}`;
  const li = items.map((x, i) => <li key={i}><RT>{x}</RT></li>);
  return nummeriert ? <ol className={cls}>{li}</ol> : <ul className={cls}>{li}</ul>;
}

/** Grafik eines Abschnitts: weisser Grund, am Handy waagerecht scrollbar, Bildunterschrift wie beim Hauptbild */
function Bild({ cap, children }: { cap: string; children: React.ReactNode }) {
  return (
    <figure className="my-5 overflow-hidden rounded-xl border border-slate-800 bg-white">
      <div className="overflow-x-auto"><div className="min-w-[640px]">{children}</div></div>
      <figcaption className="border-t border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-400">{cap}</figcaption>
    </figure>
  );
}

export default function NerdAnalysen8() {
  const { lang } = useI18n();
  const c = NERD8[lang] ?? NERD8.en!;
  useSprachSeite("/nerd-analysen-8", lang, c.h1, ohneMarkup(c.subtitle));
  return (
    <div className="w-full">
      <Link to="/nerd-analysen-7" className="text-sm text-brand-400 hover:underline">{c.back}</Link>
      <h1 className="mb-1 mt-4 flex items-center gap-2 text-2xl font-bold">
        <FoilIcon className="h-7 w-7 text-brand-400" /> {c.h1}
      </h1>
      <p className="mb-2 text-sm text-slate-400">{c.subtitle}</p>
      <NetzRuhtHinweis wo="artikel" />
      <Pr>{c.intro}</Pr>

      <figure className="my-5 overflow-hidden rounded-xl border border-slate-800 bg-white">
        {/* am Handy waagerecht scrollbar (wie Teil 7) */}
        <div className="overflow-x-auto"><div className="min-w-[640px]"><Vertrauensbild b={c.bild} /></div></div>
        <figcaption className="border-t border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-400">{c.bild.cap}</figcaption>
      </figure>

      <H>{c.schluessel.h}</H>
      <Pr>{c.schluessel.p}</Pr>
      <List items={c.schluessel.li} />
      <Bild cap={c.g.cap1}><GrafikAnfrage g={c.g} /></Bild>

      <H>{c.liste.h}</H>
      <Pr>{c.liste.p}</Pr>
      <List items={c.liste.li} />
      <Bild cap={c.g.cap2}><GrafikServerliste g={c.g} b={c.bild} /></Bild>
      <Pr>{c.liste.p2}</Pr>

      <H>{c.arbeit.h}</H>
      <Pr>{c.arbeit.p}</Pr>
      <Bild cap={c.g.cap3}><GrafikArbeit g={c.g} b={c.bild} /></Bild>

      <H>{c.relay.h}</H>
      <Pr>{c.relay.p}</Pr>
      <List items={c.relay.li} />
      <Bild cap={c.g.cap4}><GrafikVersiegelt g={c.g} b={c.bild} /></Bild>
      <Pr>{c.relay.p2}</Pr>

      <H>{c.loeschen.h}</H>
      <Pr>{c.loeschen.p}</Pr>
      <List items={c.loeschen.li} />
      <Bild cap={c.g.cap5}><GrafikLoeschen g={c.g} b={c.bild} /></Bild>

      {/* Kein Ausblick mehr (Jan 09.12.2026: „das ist jetzt falsch / kann ganz weg, wir brauchen keinen teaser") — `next` bleibt
          in den Texten ungenutzt stehen */}

      {/* Einladung an andere Plattformen: die Endcard der Werbevideos, neu gerendert NUR mit pumpfoil.org (Jan 07.12.2026: „an beide
          part 7 und 8 diese endcard am ende an mit der einladung fuer andere plattformen" — „aber ohne <Partner>!"). Englisch wie die Kachel. */}
      <img src="/nerd7/einladung.webp" lang="en" alt="Open invitation: run a pump foiling platform? Join the network. Open source, no fees, your riders, your data, nothing shared without a yes. The Performance board is open to new platforms until July 1, 2027; their riders count retroactively from January 1, 2027."
        loading="lazy" className="mx-auto mb-2 mt-10 block h-auto w-full max-w-md rounded-2xl border border-slate-800" />

      <NerdNav current={8} />
    </div>
  );
}
