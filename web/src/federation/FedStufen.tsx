// Federation: Erklaerkaesten im Reiter „Stufen" (Admin › Partner und Einstellungen › Federation) — was je Stufe
// uebertragen, beim Partner gespeichert oder NICHT weitergegeben wird, plus die geltenden Regeln. Nur GEBAUTES: geplante
// und offene Punkte stehen nicht hier. Stand 02.12.2026 (Wurzel 2-von-3, Arbeitsschluessel, Manifest), gegen
// den Code geprueft (Review 01.12.2026). Beim Ausbau hier, im Schaubild (stufen.svg) und in
// FedVorschau.tsx mitpflegen; DE und EN immer gemeinsam.
// Texte seit 06.12.2026 im Federation-Woerterbuch: stufen.k.<nr>.titel/.wer/.marke und stufen.k.<nr>.<teil>.<n> (ab 1) in
// i18n/de.ts + en.ts (alle Sprachen: i18n/<sprache>.ts). Punkt dazu oder weg: Schluessel UND die Zahl in STRUKTUR anpassen.
import { useState } from "react";
import { Card } from "../components/ui";
import schaubild from "./stufen.svg?raw";   // erzeugtes Schaubild (Inhalte gemeinsam mit diesem Text pflegen)
import { useFt, type FedKey, type FtFunc } from "./i18n";

type Punkt = string;
type Kasten = { nr: string; marke?: string; titel: string; wer: string; uebertragen: Punkt[]; gespeichert: Punkt[]; nicht: Punkt[]; weiter?: Punkt[] };   // weiter = „Regeln und Ablauf“

// „rest" und „wer" stehen in eigenen Reitern (FedSchaubilder.tsx: REST-Brücke, Einwilligung)
type Teil = "uebertragen" | "gespeichert" | "nicht" | "weiter";
/** Aufbau der Kaesten (Zahl der Punkte je Teil); die Texte stehen im Woerterbuch. */
const STRUKTUR: ({ nr: string; marke?: boolean } & Record<Teil, number>)[] = [
  { nr: "immer", uebertragen: 17, gespeichert: 7, nicht: 4, weiter: 32 },
  { nr: "1", uebertragen: 24, gespeichert: 6, nicht: 4, weiter: 14 },
  { nr: "2", uebertragen: 8, gespeichert: 5, nicht: 3, weiter: 9 },
  { nr: "3", uebertragen: 2, gespeichert: 2, nicht: 2, weiter: 4 },
  { nr: "4", uebertragen: 2, gespeichert: 5, nicht: 3, weiter: 5 },
  { nr: "5", uebertragen: 5, gespeichert: 2, nicht: 2, weiter: 11 },
  { nr: "relay", uebertragen: 8, gespeichert: 3, nicht: 4, weiter: 5 },
  { nr: "rest", marke: true, uebertragen: 20, gespeichert: 5, nicht: 3, weiter: 8 },
  { nr: "wer", marke: true, uebertragen: 10, gespeichert: 2, nicht: 3, weiter: 10 },
];

/** Alle Kaesten in der Kontosprache. */
export function kaesten(ft: FtFunc): Kasten[] {
  const k = (x: string) => ft(`stufen.k.${x}` as FedKey);
  const liste = (nr: string, teil: Teil, n: number) => Array.from({ length: n }, (_, i) => k(`${nr}.${teil}.${i + 1}`));
  return STRUKTUR.map((s) => ({
    nr: s.nr, ...(s.marke ? { marke: k(`${s.nr}.marke`) } : {}), titel: k(`${s.nr}.titel`), wer: k(`${s.nr}.wer`),
    uebertragen: liste(s.nr, "uebertragen", s.uebertragen), gespeichert: liste(s.nr, "gespeichert", s.gespeichert),
    nicht: liste(s.nr, "nicht", s.nicht), weiter: liste(s.nr, "weiter", s.weiter),
  }));
}

function Liste({ titel, punkte }: { titel: string; punkte: Punkt[] }) {
  if (!punkte.length) return null;
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{titel}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5">
        {punkte.map((t) => <li key={t}>{t}</li>)}
      </ul>
    </div>
  );
}

export function KastenAnsicht({ k }: { k: Kasten }) {
  const ft = useFt();
  return (
            <div className={`space-y-2 rounded-xl border p-3 text-sm ${k.nr === "immer" || k.nr === "wer" ? "border-slate-700 lg:col-span-2" : "border-slate-700"}`}>
              <div className="flex items-baseline gap-2">
                {k.nr !== "immer" && <span className="rounded-lg bg-brand-500 px-2 py-0.5 text-xs font-bold text-slate-950">{k.marke ?? (k.nr === "relay" ? "Relay" : ft("stufen.level", { nr: k.nr }))}</span>}
                <span className="font-bold">{k.titel}</span>
              </div>
              <p className="text-slate-400">{k.wer}</p>
              <Liste titel={ft("stufen.transferred")} punkte={k.uebertragen} />
              <Liste titel={ft("stufen.storedAtThePartner")} punkte={k.gespeichert} />
              <Liste titel={ft("stufen.notIncluded")} punkte={k.nicht} />
              <Liste titel={ft("stufen.rulesAndProcess")} punkte={k.weiter ?? []} />
            </div>
  );
}

/** Eigenes, festes SVG (kein Nutzerinhalt); auf weissem Grund in beiden Modi, waagerecht scrollbar am Handy */
export function Schaubild({ svg }: { svg: string }) {
  return (
    <div className="mt-3 overflow-x-auto rounded-xl border border-slate-700 bg-white">
      <div className="min-w-[900px] [&>svg]:block [&>svg]:h-auto [&>svg]:w-full" dangerouslySetInnerHTML={{ __html: svg }} />
    </div>
  );
}

export default function FedStufen() {
  const [offen, setOffen] = useState(true);
  const ft = useFt();
  const alle = kaesten(ft);
  return (
    <Card className="p-4">
      <button className="flex w-full items-center justify-between text-left" onClick={() => setOffen(!offen)}>
        <h3 className="font-bold">{ft("stufen.whatIsExchangedAtEach")}</h3>
        <span className="text-sm text-slate-400">{offen ? (ft("stufen.hide")) : (ft("stufen.show"))}</span>
      </button>
      {offen && <>
        <p className="mt-1 text-sm text-slate-400">{ft("stufen.intro")}</p>
        <Schaubild svg={schaubild} />
        {/* Die Bilder je Stufe stehen in den Einstellungen direkt am Netzweit-Haken und im Admin-Reiter „Vorschau" — hier nicht
            noch einmal (Jan 21.11.2026: „das ist ja unten nochmal gedoppelt"). */}
        <p className="mt-3 text-sm text-slate-400">{ft("stufen.moreDiagramsInSeparateTabs")}</p>
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          {alle.filter((k) => k.nr !== "rest" && k.nr !== "wer").map((k) => <KastenAnsicht key={k.nr} k={k} />)}
        </div>
      </>}
    </Card>
  );
}
