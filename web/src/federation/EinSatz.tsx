// Federation (28.11.2026): Zustimmung in EINEM Satz, Details nur aufklappbar — Jan: „texte alle immer nur
// optional aufklappbar, wie beim consent-dialog beim login, ansonsten nur in einem satz wozu man zustimmt". Wer
// netzweit zugestimmt hat, bekommt gar keinen Satz mehr (die Aufrufer pruefen das).
import type { ReactNode } from "react";
import { useFt } from "./i18n";

export default function EinSatz({ satz, children, klein = false }: { satz: ReactNode; children?: ReactNode; klein?: boolean }) {
  const ft = useFt();
  return (
    <div className={klein ? "text-xs leading-relaxed text-slate-400" : "text-sm text-slate-300"}>
      <p>{satz}</p>
      {children && (
        <details className="mt-1">
          <summary className="cursor-pointer text-xs text-slate-400 underline">{ft("einSatz.whatExactly")}</summary>
          <div className="mt-1 text-xs leading-relaxed text-slate-400">{children}</div>
        </details>
      )}
    </div>
  );
}
