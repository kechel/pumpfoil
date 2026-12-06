// Herkunft + Geraet je Session (03.12.2026, server/app/federation/nennung.py): feste Felder in Stufe 1, die eine
// Plattform per REST setzt. Angezeigt als fester Satz im Uhr-Abzeichen der Session-Seite, nie als Freitext und nie in
// Listen. Partner-Sessions bringen beides schon mit (session_ansicht.py), eigene holen es hier.
import { useEffect, useState } from "react";
import { getToken } from "../lib/api";
import { fedGet, useFedAktiv } from "./fed";
import { useFt } from "./i18n";

export type Nennung = { quelle: string | null; geraet: string | null; pumps?: { summe: number; quelle: string } | null };

export function useNennung(
  session: { id?: number; fed_uuid?: string | null; quelle?: string | null; device_label?: string | null } | null | undefined,
): Nennung | null {
  const aktiv = useFedAktiv();
  const [n, setN] = useState<Nennung | null>(null);
  const id = session?.id, fu = session?.fed_uuid;
  useEffect(() => {
    setN(null);
    if (!aktiv || fu || !id || !getToken()) return;
    fedGet<{ quelle?: string | null; geraet?: string | null; pumps?: { summe: number; quelle: string } }>(`/api/fed/nennung?session_id=${id}`)
      .then((d) => setN(d.quelle || d.geraet || d.pumps ? { quelle: d.quelle ?? null, geraet: d.geraet ?? null, pumps: d.pumps ?? null } : null))
      .catch(() => {});
  }, [aktiv, id, fu]);
  if (fu) return session?.quelle ? { quelle: session.quelle, geraet: session.device_label ?? null } : null;
  return n;
}

/** Satz fuer das Uhr-Abzeichen, oder null (dann bleibt das normale Abzeichen) */
export function useNennungText(n: Nennung | null): string | null {
  const ft = useFt();
  if (!n?.quelle) return null;
  if (n.geraet) return ft("nennung.trackedWithOn", { quelle: n.quelle, geraet: n.geraet });
  return ft("nennung.trackedWith", { quelle: n.quelle });
}
