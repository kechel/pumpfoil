import { useEffect, useState } from "react";

// Gemeinsamer Zustand „neue Web-Fassung liegt bereit" (14.12.2026, Nutzerwunsch: Update dezenter, kein Neuladen
// mitten in der Benutzung). PwaStatus meldet hier, ob eine neue Fassung im Service Worker wartet bzw. schon aktiv
// ist, und hinterlegt die Funktion, die sie anwendet; der Menue-Link „Neuerungen", das Home-Badge und die
// Changelog-Seite zeigen daraus einen kleinen Punkt bzw. Knopf (Variante D). Siehe PwaStatus.tsx.

// PFLICHT-STUFE (Variante E). Normalerweise wird eine neue Fassung STILL angewandt: beim naechsten Kaltstart, nach
// langer Zeit im Hintergrund oder nach langer Untaetigkeit. Eine offene alte Seite laeuft solange weiter (alte
// Chunks liefert der Server aus dem Asset-Archiv, die API bleibt abwaertskompatibel).
// HOCHZAEHLEN, wenn eine alte offene Seite mit dem neuen Server NICHT mehr richtig laeuft (Endpunkt/Feld entfernt
// oder umgedeutet, Datenformat im localStorage geaendert, Sicherheitsfix im Client). Dann laedt jede aeltere Seite
// beim naechsten Seitenwechsel neu und zeigt nach 20 s das Banner — wie vor dem 14.12.2026.
export const WEB_PFLICHT = 1;

type Zustand = { bereit: boolean; anwenden: (() => void) | null };
let zustand: Zustand = { bereit: false, anwenden: null };
const hoerer = new Set<(z: Zustand) => void>();

export function setzeUpdate(z: Zustand) {
  zustand = z;
  hoerer.forEach((h) => h(zustand));
}

export function updateZustand(): Zustand { return zustand; }

export function abonniereUpdate(h: (z: Zustand) => void): () => void {
  hoerer.add(h);
  return () => { hoerer.delete(h); };
}

// React-Haken fuer Punkt/Knopf (Variante D).
export function useAppUpdate(): Zustand {
  const [z, setZ] = useState(zustand);
  useEffect(() => abonniereUpdate(setZ), []);
  return z;
}
