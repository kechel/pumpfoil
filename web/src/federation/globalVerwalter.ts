// Federation (27.11.2026): globale Verwalter des Knotens (Admin, Leitung/Moderation des offiziellen Teams)
// duerfen angenommene Vorschlaege („promoted") bearbeiten — Jan: „promotete events muessen auch immer vom node-admin /
// globalen team-leader des nodes bearbeitet und auch gerefereed werden koennen". Server: /api/fed/global-verwalter.
import { useEffect, useState } from "react";
import { fedGet } from "./fed";

export function useGlobalVerwalter(an = true): boolean {
  const [ja, setJa] = useState(false);
  useEffect(() => { if (an) fedGet<{ ja: boolean }>("/api/fed/global-verwalter").then((x) => setJa(!!x.ja)).catch(() => setJa(false)); }, [an]);
  return ja;
}
