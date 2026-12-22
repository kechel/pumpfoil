// Federation (27.11.2026): Etikett an globalen Events — Jan: „node-wide vs federation-wide (beides auf seine art
// global)". Federationsweit -> „Federationsweit"; nur auf diesem Knoten -> „Knotenweit" (mit Erklaerung im Tooltip).
// Texte auch fuer den Haken im Formular (FedGlobalHakenText).
import { useFedEvents } from "./fed";
import { useI18n } from "../i18n";
import { useFt } from "./i18n";

export default function FedGlobalEtikett({ fedWeit }: { fedWeit?: boolean }) {
  const ft = useFt();
  const netz = useFedEvents();
  const { t } = useI18n();
  // Ohne Federation (FED_INSTANZ leer) wie bisher „Global" in allen Sprachen (06.12.2026, vor dem Umstieg pumpfoil.org)
  // und mit FED_EVENTS_NETZ=0 (22.12.2026): es gibt nur noch die eine Art
  if (!netz && !fedWeit) return <span className="rounded-full bg-brand-500/15 px-2 py-0.5 text-xs font-semibold text-brand-700 dark:text-brand-300">{t("team.event.global")}</span>;
  const titel = fedWeit
    ? (ft("globalEtikett.globalEventFederationWideRiders"))
    : (ft("globalEtikett.globalEventNodeWideEveryone"));
  return (
    <span title={titel} className={fedWeit
      ? "rounded-full bg-brand-500/15 px-2 py-0.5 text-xs font-semibold text-brand-700 dark:text-brand-300"
      : "rounded-full bg-slate-800 px-2 py-0.5 text-xs font-semibold text-slate-300"}>
      {fedWeit ? (ft("globalEtikett.federationWide")) : (ft("globalEtikett.nodeWide"))}
    </span>
  );
}

/** Text am Haken „Globales Event" im Event-Formular; ob federationsweit, entscheidet der Haken darunter (FedWeitNeu)
 *  bzw. nach dem Speichern der Abschnitt „Federationsweit oder nur knotenweit". */
export function FedGlobalHakenText() {
  const ft = useFt();
  const { t } = useI18n();
  return <>{useFedEvents() ? ft("globalEtikett.globalEvent") : t("team.event.globalHaken")}</>;
}

/** Neues globales Event: federationsweit ist die Vorgabe, abwaehlbar schon vor dem Speichern (Jan 01.12.2026: „wird das
 *  nicht beim speichern direkt federation-weit propagiert? geht das nicht direkt vorm speichern auszustellen?"). */
export function FedWeitNeu({ an, setAn }: { an: boolean; setAn: (v: boolean) => void }) {
  const ft = useFt();
  if (!useFedEvents()) return null;
  return (
    <label className="mt-2 flex cursor-pointer items-start gap-2 text-sm text-slate-200">
      <input type="checkbox" className="mt-1" checked={an} onChange={(x) => setAn(x.target.checked)} />
      <span>{an
        ? (ft("globalEtikett.federationWideRidersOnAll"))
        : (ft("globalEtikett.nodeWideOnlyEveryoneOn"))}</span>
    </label>
  );
}

/** Performance-Legende (28.11.2026, Jan: „halt entsprechend formulieren im hinweis, aber nicht gross irgendwo
 *  aufploppen"): Sessions von Servern, die nur ueber andere verbunden sind, koennen spaeter eintreffen. */
export function FedPerfNachtrag() {
  const ft = useFt();
  const netz = useFedEvents();
  if (!netz) return null;                            // ohne Federation kein Netz-Hinweis (06.12.2026)
  return <>{ft("globalEtikett.sessionsFromServersConnectedOnly")}</>;
}
