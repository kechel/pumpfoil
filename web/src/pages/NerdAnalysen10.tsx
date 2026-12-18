import { Link } from "react-router-dom";
import { FoilIcon } from "../components/Icons";
import { useI18n } from "../i18n";
import { NERD10 } from "./nerd10.i18n";
import { useSprachSeite, ohneMarkup } from "../lib/seo";

// Nerd-Analysen — Teil 10: Ein Board, jede Uhr (ENTWURF 18.12.2026, Jan: „einen neuen nerd-artikel passend anfangen, aber
// nur fuer admins verlinken"). Route ohne Sprach-Variante, nicht in Sitemap/llms.txt/Startseite/NerdNav; im Menue nur fuer
// Admins (App.tsx). Inhalt: nerd10.i18n.ts. Beim Veroeffentlichen: Sprachen, NerdNav (current 10), Sitemap, Menue fuer alle.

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

export default function NerdAnalysen10() {
  const { lang } = useI18n();
  const c = NERD10[lang] ?? (lang.startsWith("de") || lang === "gsw" ? NERD10.de : undefined) ?? NERD10.en!;
  useSprachSeite("/nerd-analysen-10", lang, c.h1, ohneMarkup(c.subtitle));
  return (
    <div className="w-full">
      <Link to="/nerd-analysen-9" className="text-sm text-brand-400 hover:underline">{c.back}</Link>
      <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-700 dark:text-amber-300">{c.entwurf}</p>
      <h1 className="mb-1 mt-4 flex items-center gap-2 text-2xl font-bold">
        <FoilIcon className="h-7 w-7 text-brand-400" /> {c.h1}
      </h1>
      <p className="mb-2 text-sm text-slate-400">{c.subtitle}</p>
      <Pr>{c.intro}</Pr>

      <H>{c.warum.h}</H>
      <Pr>{c.warum.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-amber-500 bg-slate-900/60 p-4"><Liste items={c.warum.li} /></div>
      <p className="mt-2 text-xs text-slate-400"><RT>{c.warum.p2}</RT></p>

      <H>{c.board.h}</H>
      <Pr>{c.board.p}</Pr>
      <div className="mt-3 rounded-xl border border-slate-800 border-l-4 border-l-brand-500 bg-slate-900/60 p-4"><Liste items={c.board.li} /></div>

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

      <H>{c.privat.h}</H>
      <Pr>{c.privat.p}</Pr>

      <H>{c.netz.h}</H>
      <Pr>{c.netz.p}</Pr>
      <p className="mt-6 rounded-lg border border-slate-800 px-3 py-2 text-xs text-slate-400"><RT>{c.hinweis}</RT></p>

      <div className="mb-10" />
    </div>
  );
}
