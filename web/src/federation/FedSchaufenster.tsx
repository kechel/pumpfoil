/** Schaufenster-Karussell (Einstellungen › Federation › Plattformen, 01.12.2026).
 *  Jan: „einen neuen tab mit einem zufalls-carusell (also die reihenfolge) der angebundenen unterschiedlichen betreiber mit den
 *  neuen werbebildern". Daten: dieselbe Mesh-Schnittstelle (/api/fed/netz-ansicht, Feld `plattform` je Knoten, lokale
 *  Bildkopien — plattform.py). Je Betreiber EIN Eintrag (gleiche Adresse/Bezeichnung/Bild = derselbe Betreiber, z. B. ein
 *  Zwilling), Reihenfolge bei jedem Laden zufaellig. Hochkant bis md, quer darueber — wie im Popup der Mesh-Ansicht. */
import { useEffect, useMemo, useRef, useState } from "react";
import { Card, Spinner } from "../components/ui";
import { ChevronIcon } from "../components/Icons";
import { fedGet } from "./fed";
import { useFt } from "./i18n";

type Fenster = { bezeichnung?: string; url?: string; werbung?: string; werbung_breit?: string; werbung_alt?: string };
type Knoten = { instanz: string; ich: boolean; plattform?: Fenster | null };

function mischen<T>(a: T[]): T[] {
  const b = [...a];
  for (let i = b.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [b[i], b[j]] = [b[j], b[i]];
  }
  return b;
}

const ohneSchema = (u: string) => u.replace(/^https?:\/\//, "").replace(/\/$/, "");

export default function FedSchaufenster() {
  const ft = useFt();
  const [knoten, setKnoten] = useState<Knoten[] | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [i, setI] = useState(0);
  const [pause, setPause] = useState(false);
  const wisch = useRef<number | null>(null);
  useEffect(() => {
    fedGet<{ knoten: Knoten[] }>("/api/fed/netz-ansicht").then((d) => setKnoten(d.knoten)).catch((e) => setFehler(String(e.message || e)));
  }, []);
  const liste = useMemo(() => {
    if (!knoten) return [];
    const gesehen = new Set<string>();
    const aus: (Fenster & { instanz: string })[] = [];
    for (const k of knoten) {
      const p = k.plattform;
      if (!p || !(p.werbung || p.werbung_breit)) continue;
      const schluessel = p.url || p.bezeichnung || p.werbung || p.werbung_breit || k.instanz;
      if (gesehen.has(schluessel)) continue;
      gesehen.add(schluessel);
      aus.push({ ...p, instanz: k.instanz });
    }
    return mischen(aus);
  }, [knoten]);
  const n = liste.length;
  // Weiter alle 8 s, solange niemand mit der Maus darueber ist oder gerade gewischt hat
  useEffect(() => {
    if (n < 2 || pause) return;
    const t = window.setInterval(() => setI((x) => (x + 1) % n), 8000);
    return () => window.clearInterval(t);
  }, [n, pause]);
  if (fehler) return <Card className="p-4"><p className="text-sm font-semibold text-red-500">{fehler}</p></Card>;
  if (!knoten) return <Spinner />;
  if (!n) return <Card className="p-4"><p className="text-sm text-slate-400">{ft("schaufenster.noConnectedOperatorPresentsItself")}</p></Card>;
  const s = liste[i % n];
  const hoch = s.werbung || s.werbung_breit, quer = s.werbung_breit || s.werbung;
  const gehe = (d: number) => { setPause(true); setI((x) => (x + d + n) % n); };
  const pfeil = (d: 1 | -1) => (
    <button type="button" onClick={() => gehe(d)} aria-label={d === 1 ? (ft("schaufenster.next")) : (ft("schaufenster.previous"))}
      className={`absolute top-1/2 z-10 flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-white/40 bg-black/40 text-white hover:bg-black/60 ${d === 1 ? "right-2" : "left-2"}`}>
      <ChevronIcon className={`h-5 w-5 ${d === 1 ? "" : "rotate-180"}`} />
    </button>
  );
  return (
    <Card className="space-y-3 p-4">
      <p className="text-sm text-slate-400">{ft("schaufenster.theOperatorsAcrossTheNetwork")}</p>
      <div className="relative rounded-2xl p-3" style={{ background: "#6b7280" }}
        onMouseEnter={() => setPause(true)} onMouseLeave={() => setPause(false)}
        onTouchStart={(e) => { wisch.current = e.touches[0].clientX; }}
        onTouchEnd={(e) => {
          const x0 = wisch.current; wisch.current = null;
          if (x0 == null) return;
          const dx = e.changedTouches[0].clientX - x0;
          if (Math.abs(dx) > 40) gehe(dx < 0 ? 1 : -1);
        }}>
        {n > 1 && pfeil(-1)}
        {n > 1 && pfeil(1)}
        <picture key={`${s.instanz}-${i}`}>
          {quer && <source media="(min-width: 768px)" srcSet={quer} />}
          <img src={hoch} alt={s.werbung_alt || s.bezeichnung || s.instanz} loading="lazy"
            className="mx-auto max-h-[70vh] w-auto max-w-full rounded-xl object-contain" />
        </picture>
        {s.url && (
          <div className="mt-3 flex justify-center">
            <a href={s.url} target="_blank" rel="noopener noreferrer nofollow"
              className="max-w-full truncate rounded-xl border border-white/40 bg-black/20 px-4 py-2 text-sm font-semibold text-white hover:bg-black/40">
              {ohneSchema(s.url)}</a>
          </div>
        )}
      </div>
      {n > 1 && (
        <div className="flex justify-center gap-2" role="tablist">
          {liste.map((x, j) => (
            <button key={x.instanz} type="button" role="tab" aria-selected={j === i % n} aria-label={x.bezeichnung || x.instanz}
              onClick={() => { setPause(true); setI(j); }}
              className={`h-2.5 w-2.5 rounded-full ${j === i % n ? "bg-brand-500" : "bg-slate-600"}`} />
          ))}
        </div>
      )}
    </Card>
  );
}
