// Federation: Partner-Spot ohne eigenen Spot in der Naehe (Karte: spot_id null, Spot-Seite per Name).
// Jan 11.11.2026: „spots und heatmaps, ohne sessions … das halte ich ja fuer level 1". Beschreibungen der
// Partner-Fahrer (nur lesen) und die Heatmap um den Spot — die Zellen der Partner stecken seit heatmap_netz.py in
// derselben Heatmap wie die eigenen.
import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { api } from "../lib/api";
import { basiskarten, kartenTexte } from "../lib/mapTiles";
import { heatZeichnen } from "../lib/heatmap";
import { useT } from "../i18n";
import { Avatar } from "../components/ui";
import { fedGet } from "./fed";

type Notiz = { id: number; name: string | null; avatar_url: string | null; text: string; updated_at: string | null };
type PartnerSpot = { name: string; lat: number; lon: number; notes: Notiz[] };

export function usePartnerSpot(name: string, an: boolean): PartnerSpot | null {
  const [d, setD] = useState<PartnerSpot | null>(null);
  useEffect(() => {
    if (!an || !name) { setD(null); return; }
    fedGet<PartnerSpot>(`/api/fed/spot?name=${encodeURIComponent(name)}`).then(setD).catch(() => setD(null));
  }, [name, an]);
  return d;
}

export function FedSpotNotizen({ spot }: { spot: PartnerSpot }) {
  const t = useT();
  if (!spot.notes.length) return <p className="text-sm text-slate-500">{t("spotnote.none")}</p>;
  return (
    <div className="space-y-3">
      {spot.notes.map((n) => (
        <div key={n.id} className="rounded-xl border border-slate-700 p-3">
          <div className="flex items-center gap-2">
            <Avatar name={n.name} url={n.avatar_url} size={32} />
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-semibold text-slate-100">{n.name ?? "—"}</div>
              {n.updated_at && <div className="text-xs text-slate-400">{t("spotnote.updated")} {n.updated_at.slice(0, 10)}</div>}
            </div>
          </div>
          <p className="mt-2 whitespace-pre-wrap text-sm text-slate-200">{n.text}</p>
        </div>
      ))}
    </div>
  );
}

export function FedSpotHeatmap({ spot, sport = "all" }: { spot: PartnerSpot; sport?: string }) {
  const t = useT();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!box.current) return;
    const m = L.map(box.current, { keyboard: false }).setView([spot.lat, spot.lon], 15);
    basiskarten(m, kartenTexte(t), { maxZoom: 22 });
    const renderer = L.canvas();
    const grp = L.layerGroup().addTo(m);
    const laden = () => {
      const b = m.getBounds();
      api.heatmap("all", m.getZoom(), b.getWest(), b.getSouth(), b.getEast(), b.getNorth(), "foil", sport)
        .then((r) => heatZeichnen(grp, renderer, r)).catch(() => {});
    };
    m.on("moveend", laden);
    laden();
    return () => { m.remove(); };   // sonst bleibt Leaflets Tastatur-Handler am document haengen
  }, [spot.lat, spot.lon, sport]);  // eslint-disable-line react-hooks/exhaustive-deps
  return <div ref={box} className="h-80 w-full overflow-hidden rounded-xl" />;
}
