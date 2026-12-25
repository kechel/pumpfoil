// Skitour (Jan, 25.12.2026: „die aufstiege sind auch 'runs' oder? nur mit andere kennzeichnung"): der Server liefert die
// Aufstiege in Lauf-Form unter metrics.aufstieg.liste (server/app/analysis/bausteine/schwung_008.py). Hier werden sie hinter
// die Abfahrten in analysis.segments gehaengt — damit stehen sie in Lauf-Tabelle, Pulsstreifen, Karte, Abspielen und
// Vergleich. HINTEN und nicht einsortiert: die Nummern der Abfahrten bleiben die des Servers (Aussortieren, Kuerzen, Rekorde,
// ?run=). Zeitlich geordnet wird erst in der Anzeige (`zeitfolge`).

export const istAufstieg = (s: any): boolean => s?.art === "auf";

/** Seilspringen (26.12.2026, server/app/analysis/bausteine/pumpgleit_003.py): eine Serie statt eines Laufs auf der Spur. */
export const istSerie = (s: any): boolean => s?.art === "seil";

/** Antwort mit `analysis` (eine Session): Aufstiege anhaengen, Seil-Serien ohne Spur (drinnen) als Laeufe einsetzen. Alles andere kommt unveraendert zurueck. */
export function mitAufstiegen<T>(antwort: T): T {
  const a = (antwort as any)?.analysis;
  const liste = a?.metrics?.aufstieg?.liste;
  if (Array.isArray(liste) && Array.isArray(a.segments) && !a.segments.some(istAufstieg))
    a.segments = [...a.segments, ...liste.filter((x: any) => x.i_start != null)];
  const serien = a?.metrics?.seil?.liste;
  if (Array.isArray(serien) && serien.length && !a.segments?.length) a.segments = serien;
  return antwort;
}

/** Indizes der Laeufe in zeitlicher Folge; ohne Aufstiege die Reihenfolge des Servers. */
export function zeitfolge(segs: any[]): number[] {
  const idx = segs.map((_, i) => i);
  return segs.some(istAufstieg) ? idx.sort((a, b) => segs[a].t_start_ms - segs[b].t_start_ms) : idx;
}

/** Laufnummer zur Anzeige: „3", bei Touren „↓3" (Abfahrt) bzw. „↑2" (Aufstieg). */
export function laufNr(segs: any[] | null | undefined, i: number): string {
  if (!segs?.some(istAufstieg)) return String(i + 1);
  if (!istAufstieg(segs[i])) return `↓${i + 1}`;
  return `↑${segs.slice(0, i + 1).filter(istAufstieg).length}`;
}
