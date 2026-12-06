// Federation: Herkunfts-Knoten eines Fahrers/Events nur fuer Admins anzeigen (Jan 20.11.2026: „sieht niemand
// ausser admins von welchem node der kommt, oben das @node1.pumpfoil.org gehoert da auch nicht rein"). Die Heimat bleibt in
// den Daten (Direktnachrichten, Likes und Schluessel brauchen sie) — nur die Anzeige ist Admins vorbehalten.
import { useEffect, useState } from "react";
import { api, getToken } from "../lib/api";

let istAdmin: boolean | null = null;
let laden: Promise<boolean> | null = null;
// An das Login-Token gebunden (02.12.2026): beim Kontowechsel im selben Tab galt sonst noch der Admin-Stand des
// vorigen Kontos, und ein normaler Nutzer sah „@node4.pumpfoil.org".
let fuerToken: string | null = null;
function frisch() {
  const t = getToken();
  if (t !== fuerToken) { fuerToken = t; istAdmin = null; laden = null; }
}

/** Ohne Hook (fuer Render-Funktionen): bekannter Stand, startet das Laden beim ersten Aufruf. */
export function fedAdminJetzt(): boolean {
  frisch();
  if (istAdmin === null && !laden && getToken())
    laden = api.getProfile().then((p) => (istAdmin = !!p.is_admin)).catch(() => (istAdmin = false));
  return istAdmin ?? false;
}

export function useFedAdmin(): boolean {
  frisch();
  const [a, setA] = useState<boolean>(istAdmin ?? false);
  useEffect(() => {
    if (istAdmin !== null || !getToken()) return;
    laden = laden ?? api.getProfile().then((p) => (istAdmin = !!p.is_admin)).catch(() => (istAdmin = false));
    laden.then(setA);
  }, []);
  return a;
}

/** „@<knoten>" — nur fuer Admins, sonst nichts. */
export function Heimat({ h, className = "text-slate-400", vor = "@", nach = "" }: { h?: string | null; className?: string;
  vor?: string; nach?: string }) {
  // Kein eigener Admin-Check mehr (03.12.2026): der wartete auf das Profil und liess „@heimat" erst nachtraeglich
  // erscheinen (Flackern). Das Feld kommt ohnehin nur bei Admins an — die Middleware entfernt es sonst (api.ohne_heimat).
  if (!h) return null;
  return <span className={className}>{vor}{h}{nach}</span>;
}
