import { Link } from "react-router-dom";
import { Card } from "../components/ui";
import { useFt } from "./i18n";

/** Netz ruht (22.12.2026): EIN Kasten fuer Einstellungen › Federation und die Federation-Teile der Nerd-Analysen (7 bis 9), immer an
 *  derselben Stelle ueber dem Inhalt. Aus den Einstellungen geht es zu Teil 7 (was die Federation ist), aus den Artikeln zu Teil 10
 *  (warum sie ruht). */
export function NetzRuhtHinweis({ wo, dabei }: { wo: "einstellungen" | "artikel"; dabei?: boolean }) {
  const ft = useFt();
  const artikel = wo === "artikel";
  return (
    <Card className={`border-amber-500/40 p-4 ${artikel ? "mt-4" : ""}`}>
      <h2 className="text-base font-bold text-slate-100">{ft("ruht.titel")}</h2>
      <p className="mt-1 text-sm text-slate-300">{ft(artikel ? "ruht.artikel" : "ruht.text")}</p>
      {dabei && <p className="mt-2 text-sm text-slate-300">{ft("ruht.dabei")}</p>}
      <Link to={artikel ? "/nerd-analysen-10" : "/nerd-analysen-7"}
        className="mt-2 inline-block text-sm font-semibold text-brand-600 underline dark:text-brand-300">{ft(artikel ? "ruht.link" : "ruht.linkFed")}</Link>
    </Card>
  );
}
