// Instanz-Auftritt: Weichen zwischen eingebautem pumpfoil.org-Inhalt und dem der Instanz.
import type { ReactNode } from "react";
import { useAuftritt } from "./auftritt";
import InstImpressum from "./InstImpressum";
import InstStart from "./InstStart";

/** Startseite fuer Gaeste: eigene, wenn der Schalter an ist; sonst die eingebaute. */
export function StartWahl({ standard }: { standard: ReactNode }) {
  const a = useAuftritt();
  if (a === undefined) return null;            // kurz warten, sonst blitzt die pumpfoil.org-Startseite auf
  return a?.schalter.start_eigen ? <InstStart /> : <>{standard}</>;
}

/** Impressum: auf jeder Instanz mit Auftritt (privater Code) das eigene — nie das von pumpfoil.org. Ausnahme (02.12.2026,
 *  Livegang): der Server meldet `impressum_eingebaut` — ohne Federation (nach dem Merge ins oeffentliche Repo) und auf
 *  pumpfoil.org selbst (FED_IMPRESSUM_EINGEBAUT=1). Fehlt das Feld, gilt es als false (eigenes Impressum). */
export function ImpressumWahl({ standard }: { standard: ReactNode }) {
  const a = useAuftritt();
  if (a === undefined) return null;
  return a && !a.impressum_eingebaut ? <InstImpressum /> : <>{standard}</>;
}
