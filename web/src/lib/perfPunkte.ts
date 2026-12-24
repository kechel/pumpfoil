import { useEffect, useState } from "react";
import { api, getToken } from "./api";
import { standardSportart } from "./sportClass";

/**
 * Punkte des Performance-Boards je EIGENER Session, fuer die Session-Kacheln (Jan 24.12.2026). Eine Abfrage fuer alle Kacheln,
 * 10 Minuten gueltig (so lange rechnet auch der Server nicht neu). Fremde Sessions kommen in der Antwort nicht vor — die Kachel
 * braucht darum keine Unterscheidung.
 */
const GUELTIG_MS = 10 * 60 * 1000;
let stand: { token: string; sport: string; zeit: number; p: Promise<Record<string, number>> } | null = null;

function holen(): Promise<Record<string, number>> {
  const token = getToken();
  if (!token) return Promise.resolve({});
  const sport = standardSportart();
  if (!stand || stand.token !== token || stand.sport !== sport || Date.now() - stand.zeit > GUELTIG_MS) {
    const p = api.performanceSessions(sport).then((r) => r.punkte ?? {});
    const neu = { token, sport, zeit: Date.now(), p };
    stand = neu;
    p.catch(() => { if (stand === neu) stand = null; });   // Fehler nicht festhalten
  }
  return stand.p;
}

export function usePerfPunkte(sessionId: number, aus = false): number | undefined {
  const [n, setN] = useState<number>();
  useEffect(() => {
    let weg = false;
    setN(undefined);
    if (!aus) holen().then((m) => { if (!weg) setN(m[String(sessionId)]); }).catch(() => {});
    return () => { weg = true; };
  }, [sessionId, aus]);
  return n;
}
