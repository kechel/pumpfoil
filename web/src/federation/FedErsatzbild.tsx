// Ersatzzeichnung + Bild der Fahrtform je Session (03.12.2026). Jan: „ersatzzeichnung oder gps je uebertragener
// session, und wenn beides drin ist zeigen wir die ersatzzeichnung umschaltbar an" und „auf lvl1 … immer ein bild des
// gps-tracks … nur die form der fahrt … unterschiedliche 'layer' als unterschiedliche bilder … flying sprint 100m / 1min /
// carves". Die Plattform laedt die Zeichnung per REST hoch (ersatzbild.py); die Fahrtform rendert die Heimat selbst
// (formbild.py). Fuer Partner-Sessions liegen beide als lokale Kopie vor. Die Karte bleibt darunter eingehaengt (Leaflet
// braucht sein Element), die Zeichnung liegt als deckende Ebene darueber.
import { useEffect, useState } from "react";
import { getToken } from "../lib/api";
import { fedGet, useFedAktiv } from "./fed";
import { useFt, type FedKey } from "./i18n";

export type Ersatzbild = { url: string | null; gps: boolean; bilder: Record<string, string> };

const EBENEN: [string, FedKey][] = [
  ["form", "ersatzbild.ebene.form"], ["sprint_100m", "ersatzbild.ebene.sprint100m"],
  ["sprint_60s", "ersatzbild.ebene.sprint60s"], ["carves", "ersatzbild.ebene.carves"],
];

/** Zeichnung / Fahrtform der Session (eigene: id, Partner: fed_uuid) oder null. */
export function useErsatzbild(session: { id?: number; fed_uuid?: string | null } | null | undefined): Ersatzbild | null {
  const aktiv = useFedAktiv();
  const [e, setE] = useState<Ersatzbild | null>(null);
  const id = session?.id, fu = session?.fed_uuid;
  useEffect(() => {
    setE(null);
    if (!aktiv || !getToken() || (!id && !fu)) return;
    const q = fu ? `fed_uuid=${encodeURIComponent(fu)}` : `session_id=${id}`;
    fedGet<{ url?: string | null; gps?: boolean; bilder?: Record<string, string> }>(`/api/fed/ersatzbild?${q}`)
      .then((d) => setE(d.url || (d.bilder && Object.keys(d.bilder).length)
        ? { url: d.url ?? null, gps: d.gps !== false, bilder: d.bilder ?? {} } : null))
      .catch(() => {});
  }, [aktiv, id, fu]);
  return e;
}

/** Ohne Karte: Zeichnung der Plattform, sonst die Fahrtform mit Ebenen-Umschalter */
export function ErsatzbildAllein({ e }: { e: Ersatzbild }) {
  const ft = useFt();
  const ebenen = EBENEN.filter(([k]) => e.bilder[k]);
  const [wahl, setWahl] = useState<string>(e.url ? "zeichnung" : (ebenen[0]?.[0] ?? "form"));
  const src = wahl === "zeichnung" ? e.url : e.bilder[wahl];
  const knoepfe: [string, string][] = [
    ...(e.url ? [["zeichnung", ft("ersatzbild.drawing")] as [string, string]] : []),
    ...ebenen.map(([k, key]) => [k, ft(key)] as [string, string]),
  ];
  return (
    <div className="mb-3 overflow-hidden rounded-2xl border border-slate-800 bg-white dark:bg-slate-900">
      {src && <img src={src} alt={ft("ersatzbild.shapeOfTheRide")} className="mx-auto max-h-[60vh] w-auto object-contain" />}
      {knoepfe.length > 1 && (
        <div className="flex flex-wrap gap-2 border-t border-slate-800 p-2">
          {knoepfe.map(([k, label]) => (
            <button key={k} onClick={() => setWahl(k)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${wahl === k
                ? "bg-brand-500/20 text-brand-700 dark:text-brand-300" : "bg-slate-800 text-slate-300"}`}>
              {label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Zeichnung als Ebene ueber der Karte, mit Umschalter (Session mit GPS) — nur fuer eine echte Zeichnung der Plattform */
export function ErsatzbildUeberKarte({ e }: { e: Ersatzbild }) {
  const ft = useFt();
  const [karte, setKarte] = useState(false);
  if (!e.url) return null;
  return (
    <>
      {!karte && (
        <div className="absolute inset-0 z-[900] flex items-center justify-center bg-white dark:bg-slate-900">
          <img src={e.url} alt={ft("ersatzbild.drawnRide")} className="max-h-full max-w-full object-contain" />
        </div>
      )}
      <button onClick={() => setKarte((v) => !v)}
        className="absolute bottom-3 left-3 z-[1001] rounded-lg bg-slate-950/75 px-3 py-1.5 text-xs font-semibold text-white ring-1 ring-white/15 backdrop-blur-sm">
        {karte ? (ft("ersatzbild.showDrawing")) : (ft("ersatzbild.showMap"))}
      </button>
    </>
  );
}
