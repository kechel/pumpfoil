// Instanz-Auftritt: Impressum/Datenschutz dieser Instanz. Ohne eingetragenen Betreiber ein deutlicher
// Platzhalter — ein fremder Betreiber darf nie mit den Angaben von pumpfoil.org erscheinen.
import { useEffect, useState } from "react";
import { useI18n } from "../i18n";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { Spinner } from "../components/ui";
import Markdown from "./Markdown";
import { useFt } from "./i18n";

type Imp = { gesetzt: boolean; betreiber: Record<string, string>; impressum?: { titel: string; md: string };
  datenschutz?: { titel: string; md: string } };

export default function InstImpressum() {
  const { lang } = useI18n();
  const ft = useFt();
  const [d, setD] = useState<Imp | null>(null);
  useEffect(() => { fetch(`/api/inst/impressum?lang=${lang}`).then((r) => r.json()).then(setD).catch(() => {}); }, [lang]);
  if (!d) return <Spinner />;
  const b = d.betreiber || {};
  return (
    <div className="mx-auto max-w-2xl p-6" style={{ paddingTop: "calc(1.5rem + env(safe-area-inset-top))" }}>
      <h1 className="mb-4 flex items-center gap-2 text-xl font-bold"><ZurueckPfeil />{d.impressum?.titel || (ft("impressum.legalNotice"))}</h1>
      {!d.gesetzt ? (
        <p className="rounded-xl border border-amber-700 bg-amber-950/30 p-4 font-semibold text-amber-700 dark:text-amber-300">
          {ft("impressum.theOperatorOfThisInstance")}
        </p>
      ) : (
        <div className="space-y-1 text-slate-200">
          <p className="font-semibold">{b.name}</p>
          {b.anschrift && b.anschrift.split("\n").map((z, i) => <p key={i}>{z}</p>)}
          {b.email && <p>{ft("impressum.email")}: <a className="underline" href={`mailto:${b.email}`}>{b.email}</a></p>}
          {b.telefon && <p>{ft("impressum.phone")}: {b.telefon}</p>}
          {b.verantwortlich && <p>{ft("impressum.responsible")}: {b.verantwortlich}</p>}
          {b.zusatz && <p className="whitespace-pre-wrap">{b.zusatz}</p>}
        </div>
      )}
      {d.impressum && <Markdown md={d.impressum.md} className="mt-6 text-slate-200" />}
      {d.datenschutz && (<>
        <h2 className="mb-2 mt-8 text-lg font-bold">{d.datenschutz.titel}</h2>
        <Markdown md={d.datenschutz.md} className="text-slate-200" />
      </>)}
    </div>
  );
}
