import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { NetzRuhtHinweis } from "../federation/NetzRuhtHinweis";
import { NerdNav } from "../components/NerdNav";
import { useI18n } from "../i18n";
import { NERD7 } from "./nerd7.i18n";
import { Netzbild } from "./Nerd7Netzbild";
import { useSprachSeite, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 7: die Federation, Grundlagen (Entwurf 07.12.2026). Erst Deutsch + Englisch, Rueckfall Englisch.
// Veroeffentlicht 07.12.2026 (Jan): Sidebar (auch bei zugeklappter Info-Gruppe, solange neu), NerdNav, Startseite, Sitemap, llms.txt.
//
// Die Kacheln (web/public/nerd7/, same-origin -> CSP-konform) sind die Overlays der beiden Werbevideos — nur die OHNE
// Partner darin (Jan 07.12.2026). Sie sind englisch; der Alternativtext steht in der Seitensprache.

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
/** Kachel aus dem Werbevideo: schmal, ohne Bildunterschrift (der Text steht in der Kachel), Alternativtext in der Seitensprache */
function Kachel({ src, alt, breit }: { src: string; alt: string; breit?: boolean }) {
  return <img src={src} alt={alt} loading="lazy" className={`mx-auto my-5 block h-auto w-full ${breit ? "max-w-md" : "max-w-lg"}`} />;
}

export default function NerdAnalysen7() {
  const { lang } = useI18n();
  const c = NERD7[lang] ?? NERD7.en!;
  useSprachSeite("/nerd-analysen-7", lang, c.h1, ohneMarkup(c.subtitle));
  return (
    <div className="w-full">
      <Link to="/nerd-analysen-6" className="text-sm text-brand-400 hover:underline">{c.back}</Link>
      <h1 className="mb-1 mt-4 flex items-center gap-2 text-2xl font-bold">
        <FoilIcon className="h-7 w-7 text-brand-400" /> {c.h1}
      </h1>
      <p className="mb-2 text-sm text-slate-400">{c.subtitle}</p>
      <NetzRuhtHinweis wo="artikel" />
      <Pr>{c.intro}</Pr>
      <Kachel src="/nerd7/dream.webp" alt={c.alt.dream} />

      <H>{c.why.h}</H>
      <Pr>{c.why.p}</Pr>
      <List items={c.why.li} />
      <Kachel src="/nerd7/email.webp" alt={c.alt.email} />

      <H>{c.algo.h}</H>
      <Pr>{c.algo.p}</Pr>
      <List items={c.algo.li} />
      <Pr>{c.algo.p2}</Pr>

      <H>{c.nodes.h}</H>
      <Pr>{c.nodes.p}</Pr>
      <List items={c.nodes.li} />

      <H>{c.rest.h}</H>
      <Pr>{c.rest.p}</Pr>
      <List items={c.rest.li} nummeriert />
      <Pr>{c.rest.p2}</Pr>
      <figure className="my-5 overflow-hidden rounded-xl border border-slate-800 bg-white">
        {/* am Handy waagerecht scrollbar, sonst wird die Erklaerung im Bild zu klein (wie die Schaubilder in der Admin-Hilfe) */}
        <div className="overflow-x-auto"><div className="min-w-[640px]"><Netzbild b={c.bild} /></div></div>
        <figcaption className="border-t border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-400">{c.bild.cap}</figcaption>
      </figure>
      <Kachel src="/nerd7/any-app.webp" alt={c.alt.anyApp} />

      <H>{c.consent.h}</H>
      <Pr>{c.consent.p}</Pr>
      <Kachel src="/nerd7/nothing-changes.webp" alt={c.alt.nothingChanges} />
      <List items={c.consent.li} />
      <Kachel src="/nerd7/one-tick.webp" alt={c.alt.oneTick} breit />
      <Kachel src="/nerd7/gdpr.webp" alt={c.alt.gdpr} />

      <H>{c.next.h}</H>
      <Pr>{c.next.p}</Pr>

      {/* Einladung an andere Plattformen: die Endcard der Werbevideos, neu gerendert NUR mit pumpfoil.org (Jan 07.12.2026: „an beide
          part 7 und 8 diese endcard am ende an mit der einladung fuer andere plattformen" — „aber ohne <Partner>!"). Englisch wie die Kachel. */}
      <img src="/nerd7/einladung.webp" lang="en" alt="Open invitation: run a pump foiling platform? Join the network. Open source, no fees, your riders, your data, nothing shared without a yes. The Performance board is open to new platforms until July 1, 2027; their riders count retroactively from January 1, 2027."
        loading="lazy" className="mx-auto mb-2 mt-10 block h-auto w-full max-w-md rounded-2xl border border-slate-800" />

      <NerdNav current={7} />
    </div>
  );
}
