// Federation (27.11.2026): Vorschlag eines Teams als globales Event annehmen — Jan: „also promoten, und bei der
// annahme direkt 'fed-weit akzeptieren' mit einem klick". Erster Knopf = federationsweit (Vorgabe), zweiter = nur dieser
// Knoten (umschaltbar im Event, Abschnitt „Federationsweit"). Server: fed_weit in /api/admin/teams/event-vorschlaege/{id}.
import { useT } from "../i18n";
import { useFedEvents } from "./fed";
import { useFedDe } from "./transparenz";

export default function FedVorschlagAnnehmen({ onAnnehmen }: { onAnnehmen: (fedWeit: boolean) => void }) {
  const de = useFedDe();
  const t = useT();
  if (!useFedEvents()) return (      // FED_EVENTS_NETZ=0: ein Knopf wie vor der Federation
    <button onClick={() => onAnnehmen(false)}
      className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400">{t("adm.x.globalAnnehmen")}</button>
  );
  return (
    <>
      <button onClick={() => onAnnehmen(true)}
        className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400">
        {de ? "Federationsweit annehmen" : "Accept network-wide"}</button>
      <button onClick={() => onAnnehmen(false)}
        className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800">
        {de ? "Nur auf diesem Knoten" : "This server only"}</button>
    </>
  );
}
