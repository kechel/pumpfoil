// Federation (27.11.2026): Plattform der Heimat eines Partner-Fahrers — Icon, Bezeichnung, Link, Logo. Kommt nur,
// wenn deren Betreiber „bei meinen Fahrern auf anderen Knoten zeigen" eingeschaltet hat (server plattform.py). Die
// Bilder sind lokale Kopien (/media/fed-plattform/), der Link geht auf die vom Betreiber angegebene Adresse.
import { linkUrl } from "./Markdown";
import { useFt } from "./i18n";

export type PlattformKennung = { bezeichnung?: string | null; url?: string | null; logo?: string | null; icon?: string | null;
  logo_hell?: string | null; icon_hell?: string | null };

/** Bild mit optionaler heller Fassung (03.12.2026): im hellen Modus die helle, sonst die normale — per CSS (index.css pk-*) */
function JeModus({ src, hell, alt, title, className }: { src: string; hell?: string | null; alt: string; title?: string; className: string }) {
  return (<>
    <img src={src} alt={alt} title={title} className={`pk-dunkel ${hell ? "pk-hat-hell" : ""} ${className}`} />
    {hell && <img src={hell} alt={alt} title={title} className={`pk-hell ${className}`} />}
  </>);
}

function Verlinkt({ url, children, className }: { url?: string | null; children: React.ReactNode; className?: string }) {
  return url ? <a href={linkUrl(url)} target="_blank" rel="noreferrer noopener" className={className}>{children}</a>
    : <span className={className}>{children}</span>;
}

/** Klein neben dem Namen: Icon (sonst nichts). */
export function PlattformIcon({ p }: { p?: PlattformKennung | null }) {
  if (!p?.icon) return null;
  return <Verlinkt url={p.url} className="shrink-0"><JeModus src={p.icon} hell={p.icon_hell} alt={p.bezeichnung || ""}
    title={p.bezeichnung || ""} className="h-5 w-5 rounded object-contain" /></Verlinkt>;
}

/** Zeile „Trackt über …" mit Logo (sonst Icon) und Bezeichnung. */
export function PlattformZeile({ p }: { p?: PlattformKennung | null }) {
  const ft = useFt();
  if (!p || !(p.bezeichnung || p.logo || p.icon)) return null;
  const bild = p.logo || p.icon;
  const bildHell = p.logo ? p.logo_hell : p.icon_hell;
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-slate-400">{ft("fed.plattformUeber")}</span>
      <Verlinkt url={p.url} className="inline-flex items-center gap-2 hover:underline">
        {bild && <JeModus src={bild} hell={bildHell} alt="" className={p.logo ? "h-8 max-w-[12rem] object-contain" : "h-5 w-5 rounded object-contain"} />}
        {p.bezeichnung && <span className="font-semibold">{p.bezeichnung}</span>}
      </Verlinkt>
    </p>
  );
}
