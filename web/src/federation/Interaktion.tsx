// Federation (01.12.2026, Review A13 erweitert — Jan: „ohne Einwilligung kann man fremde Sessions von anderen Nodes
// aus der Fed einfach nicht bewerten/kommentieren oder fremde Nutzer anchatten"). Der Server sperrt mit 403; hier werden
// die Bedienelemente vorher ausgeblendet bzw. deaktiviert und ein kurzer Hinweis zeigt, wo man einwilligt.
// Stand aus GET /api/fed/global (fed_global, jung, gast, gast_ja); einmal je Seitenaufruf geholt.
// 01.12.2026: Gaeste (ueber ihre Heimat angemeldet) unterliegen derselben Sperre — sie duerfen nur, wenn ihre Heimat die
// Einwilligung bei der Anmeldung bestaetigt hat (gast_ja). Ob der GETROFFENE hiesige Fahrer eingewilligt hat, prueft der
// Server (FedInteraktion, 403 mit Meldung).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getToken } from "../lib/api";
import { fedGet } from "./fed";
import { useFt } from "./i18n";

type Stand = { fed_global: boolean | null; jung?: boolean; gast?: boolean; gast_ja?: boolean };
let laden: Promise<boolean> | null = null;
let wert: boolean | null = null;

function holen(): Promise<boolean> {
  laden = laden ?? fedGet<Stand>("/api/fed/global")
    .then((s) => (wert = s.gast ? s.gast_ja === true : (s.fed_global === true && !s.jung)))
    .catch(() => (wert = true));              // Fehler: nicht sperren, der Server entscheidet
  return laden;
}

/** Darf der angemeldete Fahrer mit Fahrern anderer Server interagieren? null = noch unbekannt (dann nichts sperren). */
export function useFedInteraktion(): boolean | null {
  const [ja, setJa] = useState<boolean | null>(wert);
  useEffect(() => {
    if (!getToken()) return;
    let aktiv = true;
    if (wert === null) holen().then((x) => aktiv && setJa(x));
    const neu = () => { fedInteraktionVergessen(); holen().then((x) => aktiv && setJa(x)); };
    window.addEventListener("fed-zustimmung", neu);   // fedPost("/api/fed/global") nach einer Aenderung
    return () => { aktiv = false; window.removeEventListener("fed-zustimmung", neu); };
  }, []);
  return ja;
}

/** Wo man einwilligt — als Text (z. B. fuer einen Tooltip). */
export function useZustimmungPfad(): string {
  return useFt()("interaktion.zustimmungPfad");
}

/** Nach einer Aenderung der Einwilligung neu fragen (FedEinstellungen u. a.). */
export function fedInteraktionVergessen() {
  laden = null;
  wert = null;
}

export function InteraktionHinweis({ className = "text-sm text-slate-400" }: { className?: string }) {
  const ft = useFt();
  return (
    <p className={className}>
      {ft("interaktion.likesCommentsMessagesAndFriendships")}
      <Link className="underline" to="/einstellungen?tab=federation&ftab=zustimmung">
        {ft("interaktion.settingsFederationConsent")}
      </Link>
    </p>
  );
}
