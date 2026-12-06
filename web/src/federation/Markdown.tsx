// Kleiner, sicherer Markdown-Renderer (Instanz-Seiten). Baut React-Elemente — kein innerHTML, also kein
// eingeschleustes HTML/Skript. Kann: # ## ### Ueberschriften, Absaetze, **fett**, *kursiv*, `code`, [Link](url),
// ![Bild](url), - und 1. Listen, > Zitat, --- Linie. Links nur http(s), mailto und relative Pfade.
import type { ReactNode } from "react";

export function sichereUrl(u: string, bild = false): string | null {
  const x = u.trim();
  if (/^(https?:\/\/|\/(?!\/))/i.test(x)) return x;
  if (!bild && /^mailto:/i.test(x)) return x;
  return null;
}

/** href aus Fremddaten (R2-F13): nur http(s) und eigene relative Pfade — nie javascript:, data: o. ae. */
export function linkUrl(u: string | null | undefined): string | undefined {
  return u ? sichereUrl(String(u), true) ?? undefined : undefined;
}

function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(!\[([^\]]*)\]\(([^)\s]+)\))|(\[([^\]]+)\]\(([^)\s]+)\))|(\*\*([^*]+)\*\*)|(\*([^*]+)\*)|(`([^`]+)`)/g;
  let rest = 0, m: RegExpExecArray | null, i = 0;
  while ((m = re.exec(text))) {
    if (m.index > rest) out.push(text.slice(rest, m.index));
    const k = `${key}-${i++}`;
    if (m[1]) {
      const u = sichereUrl(m[3], true);
      out.push(u ? <img key={k} src={u} alt={m[2]} className="my-3 max-w-full rounded-xl" /> : m[0]);
    } else if (m[4]) {
      const u = sichereUrl(m[6]);
      out.push(u ? <a key={k} href={u} className="text-brand-600 underline dark:text-brand-300"
        {...(u.startsWith("http") ? { target: "_blank", rel: "noopener noreferrer" } : {})}>{m[5]}</a> : m[5]);
    } else if (m[7]) out.push(<strong key={k}>{m[8]}</strong>);
    else if (m[9]) out.push(<em key={k}>{m[10]}</em>);
    else if (m[11]) out.push(<code key={k} className="rounded bg-slate-800 px-1">{m[12]}</code>);
    rest = re.lastIndex;
  }
  if (rest < text.length) out.push(text.slice(rest));
  return out;
}

export default function Markdown({ md, className = "" }: { md: string; className?: string }) {
  const zeilen = (md || "").replace(/\r/g, "").split("\n");
  const bloecke: ReactNode[] = [];
  let i = 0, n = 0;
  while (i < zeilen.length) {
    const z = zeilen[i];
    const k = `b${n++}`;
    if (!z.trim()) { i++; continue; }
    const h = /^(#{1,3})\s+(.*)$/.exec(z);
    if (h) {
      const cls = ["text-2xl font-bold mt-6 mb-3", "text-xl font-bold mt-5 mb-2", "text-lg font-semibold mt-4 mb-2"][h[1].length - 1];
      const Tag = (["h2", "h3", "h4"] as const)[h[1].length - 1];
      bloecke.push(<Tag key={k} className={cls}>{inline(h[2], k)}</Tag>);
      i++; continue;
    }
    if (/^---+\s*$/.test(z)) { bloecke.push(<hr key={k} className="my-5 border-slate-700" />); i++; continue; }
    if (/^>\s?/.test(z)) {
      const teil: string[] = [];
      while (i < zeilen.length && /^>\s?/.test(zeilen[i])) teil.push(zeilen[i++].replace(/^>\s?/, ""));
      bloecke.push(<blockquote key={k} className="my-3 border-l-4 border-brand-500 pl-3 text-slate-300">{inline(teil.join(" "), k)}</blockquote>);
      continue;
    }
    if (/^(\s*[-*]\s+|\s*\d+\.\s+)/.test(z)) {
      const nummer = /^\s*\d+\./.test(z);
      const punkte: string[] = [];
      while (i < zeilen.length && /^(\s*[-*]\s+|\s*\d+\.\s+)/.test(zeilen[i])) punkte.push(zeilen[i++].replace(/^(\s*[-*]\s+|\s*\d+\.\s+)/, ""));
      const L = nummer ? "ol" : "ul";
      bloecke.push(<L key={k} className={`my-3 space-y-1 pl-6 ${nummer ? "list-decimal" : "list-disc"}`}>
        {punkte.map((p, j) => <li key={j}>{inline(p, `${k}-${j}`)}</li>)}</L>);
      continue;
    }
    const absatz: string[] = [];
    while (i < zeilen.length && zeilen[i].trim() && !/^(#{1,3}\s|---|>|\s*[-*]\s+|\s*\d+\.\s+)/.test(zeilen[i])) absatz.push(zeilen[i++]);
    if (!absatz.length) absatz.push(zeilen[i++]);   // z. B. „---text": kein Block, aber nie haengenbleiben
    bloecke.push(<p key={k} className="my-3 leading-relaxed">{inline(absatz.join(" "), k)}</p>);
  }
  return <div className={className}>{bloecke}</div>;
}
