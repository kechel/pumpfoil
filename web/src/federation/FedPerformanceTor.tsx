// Federation: Performance-Board nur mit „Ja, ich nehme an den weltweiten Ranglisten teil" (Jan 21.11.2026: „das
// performance-board sollte dann auch ausgeblendet werden und stattdessen diesen consent dialog anzeigen"). Das Board
// vergleicht mit den Fahrern aller Partner — wer selbst nicht mitzaehlt, sieht es nicht (sonst einseitig). Ohne
// Federation (Server ohne FED_INSTANZ) und fuer Gaeste anderer Knoten (die entscheiden bei ihrer Heimat) bleibt es wie es
// ist. pumpfoil.org ist seit 06.12.2026 selbst Federation-Knoten: dort gilt das Tor also auch (Jan 06.12.: „performance-
// board wird ohne ja gesperrt"); die Android-/iOS-Apps machen es seit 07.12. genauso.
import type { ReactNode } from "react";
import { Card, Spinner } from "../components/ui";
import { useFedAktiv } from "./fed";
import { NetzweitErstwahl, NetzweitKurz, useNetzStand } from "./NetzweitWahl";
import { useFt } from "./i18n";

function Tor({ children }: { children: ReactNode }) {
  const [s, laden] = useNetzStand();
  const ft = useFt();
  if (!s) return <Spinner />;
  // Jan 02.12.2026: „das performance board ist live sichtbar wenn man lvl1 zugestimmt hat, sonst nicht. egal ob es schon
  // partner gibt oder nicht" — die Sperre haengt NICHT an FED_ABFRAGE (der steuert nur den Login-Dialog).
  if (s.gast || s.fed_global === true || s.performance_tor === false) return <>{children}</>;
  return (
    <Card className="p-4">
      <h2 className="text-lg font-bold">{ft("perfTor.performanceAcrossTheNetwork")}</h2>
      <p className="mb-3 mt-1 text-sm text-slate-400">{ft("perfTor.thePerformanceBoardComparesYour")}</p>
      {/* Jan 02.12.2026: erklaeren, warum es nur mit Ja geht — Punkte gibt es nur netzweit */}
      <p className="mb-3 text-sm text-slate-400">{ft("perfTor.whyOnlyWithConsentDaily")}</p>
      {s.fed_global === null ? <NetzweitErstwahl stand={s} onGeaendert={laden} /> : <NetzweitKurz stand={s} />}
    </Card>
  );
}

export function FedPerformanceTor({ children }: { children: ReactNode }) {
  const aktiv = useFedAktiv();
  return aktiv ? <Tor>{children}</Tor> : <>{children}</>;
}
