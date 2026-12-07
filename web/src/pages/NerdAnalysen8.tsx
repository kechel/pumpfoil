import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { NerdNav } from "../components/NerdNav";
import { useI18n } from "../i18n";
import { NERD8 } from "./nerd8.i18n";
import { Vertrauensbild } from "./Nerd8Bild";
import { useSprachSeite, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 8: Federation, Vertrauen und Weiterreichen (Entwurf 07.12.2026, Jan: „bau direkt mal teil 8").
// Erst Deutsch + Englisch, Rueckfall Englisch. NOCH NICHT VERLINKT (Sidebar, NerdNav, Startseite, Sitemap, llms.txt nach Jans OK).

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
      <Pr>{c.intro}</Pr>

      <figure className="my-5 overflow-hidden rounded-xl border border-slate-800 bg-white">
        {/* am Handy waagerecht scrollbar (wie Teil 7) */}
        <div className="overflow-x-auto"><div className="min-w-[640px]"><Vertrauensbild b={c.bild} /></div></div>
        <figcaption className="border-t border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-400">{c.bild.cap}</figcaption>
      </figure>

      <H>{c.schluessel.h}</H>
      <Pr>{c.schluessel.p}</Pr>
      <List items={c.schluessel.li} />

      <H>{c.liste.h}</H>
      <Pr>{c.liste.p}</Pr>
      <List items={c.liste.li} />
      <Pr>{c.liste.p2}</Pr>

      <H>{c.arbeit.h}</H>
      <Pr>{c.arbeit.p}</Pr>

      <H>{c.relay.h}</H>
      <Pr>{c.relay.p}</Pr>
      <List items={c.relay.li} />
      <Pr>{c.relay.p2}</Pr>

      <H>{c.loeschen.h}</H>
      <Pr>{c.loeschen.p}</Pr>
      <List items={c.loeschen.li} />

      <H>{c.next.h}</H>
      <Pr>{c.next.p}</Pr>

      <NerdNav current={8} />
    </div>
  );
}
