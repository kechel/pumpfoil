// Federationsweite Events, Ausbaustufe 1 (14.11.2026).
// Der Server liefert die Teilnahmebedingungen nur als Bausteine (Schluessel + Parameter, bedingungen.py); die Texte
// stehen HIER, je Sprache, damit jeder Knoten denselben Inhalt in seiner Sprache zeigt. ENTWURF — rechtlich pruefen.
// Transparenz-Pflicht: welche Daten, an wen, wie lange, wie widerrufen, was der Widerruf bewirkt.
import EinSatz from "./EinSatz";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n";
import { kennzahl as kennzahlInfo } from "../lib/teamKennzahlen";
import { fedGet, fedPost, useFedEvents } from "./fed";
import { FtFett, UebersetzungHinweis, useFt, useFedLocale, type FtFunc } from "./i18n";
import { useFedDe } from "./transparenz";

export type Baustein = { schluessel: string; parameter: Record<string, unknown> };
type Stand = {
  fed_weit: boolean; gastgeber?: string; event_id?: number; fassung?: number; titel?: string; start?: string; ende?: string;
  endgueltig?: boolean; endgueltig_am?: string | null; grace_min?: number; bausteine?: Baustein[]; hash?: string;
  teilnahme?: "an" | "ab" | null; seit?: string | null; gast?: boolean; reichweite?: boolean; netzweit?: boolean;
  wartet_auf?: string[]; ohne_knoten?: string[]; neu_bestaetigen?: boolean;
  automatisch?: boolean; auto_eingetragen?: boolean;   // Stufe 2 netzweit: ab Start automatisch dabei (01.12.2026)
};

// Sprache: Federation-Woerterbuch (i18n/<sprache>.ts), seit 06.12.2026 alle App-Sprachen. Die Baustein-Texte (event.b.*)
// stehen wortgleich in server/app/federation/texte/<sprache>.json (REST /texte, Test vergleicht).
function zeit(iso: unknown, locale: string): string {
  if (typeof iso !== "string" || !iso) return "?";
  try {
    return new Date(iso).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });
  } catch { return String(iso); }
}

function stunden(min: number, ft: FtFunc): string {
  if (min % 60 === 0) { const h = min / 60; return ft(h === 1 ? "event.b.stunde" : "event.b.stunden", { n: h }); }
  return ft("event.b.minuten", { n: min });
}

type T = (k: string, v?: Record<string, string>) => string;

/** Klartext eines Bausteins in der Kontosprache. Unbekannte Schluessel (neuere Gastgeber) zeigen wir roh — nie stumm
 *  weglassen. `t` (optional): uebersetzt Kennzahl- und Sportart-Namen wie in den Bestenlisten. */
export function bausteinText(b: Baustein, ft: FtFunc, locale: string, t?: T): string {
  const p = b.parameter || {};
  const bekannt = (k: string[]) => (k.length ? ft("event.b.bekannt", { knoten: k.join(", ") }) : "");
  switch (b.schluessel) {
    case "opt_in": return ft("event.b.optIn");
    case "zeitraum": return ft("event.b.zeitraum", { start: zeit(p.start, locale), ende: zeit(p.ende, locale),
      zeitzone: p.zeitzone ? ft("event.b.zeitzone", { zone: String(p.zeitzone) }) : "" });
    case "wertungen": {
      const tl = (p.tafeln as Record<string, unknown>[] | undefined) ?? [];
      const tr = t;
      const name = (k: unknown) => (tr ? tr(kennzahlInfo(String(k)).labelKey) : String(k));
      const sport = (s: unknown) => (tr ? tr(`cls.sport.${String(s)}`) : String(s));
      const liste = tl.map((x) => `${name(x.kennzahl)} · ${sport(x.sportart)}${x.nur_brett ? (ft("event.b.nurBrett")) : ""}${x.foil_band && x.foil_band !== "all" ? ` · ${x.foil_band}` : ""}`).join("; ");
      return ft("event.b.wertungen", { liste: liste || ft("event.b.keine") });
    }
    case "beschraenkung": {
      const spots = (p.spots as string[] | undefined) ?? [];
      const teile = [spots.length ? ft("event.b.nurSpots", { spots: spots.join(", ") }) : "",
        p.ohne_dateien ? (ft("event.b.ohneDateien")) : ""].filter(Boolean);
      return ft("event.b.einschraenkung", { teile: teile.join("; ") });
    }
    case "daten": return ft("event.b.daten");
    case "veroeffentlicht": if (p.karte) return ft("event.b.veroeffKarte");
      return ft("event.b.veroeff");
    case "empfaenger": {
      const k = (p.knoten as string[] | undefined) ?? [];
      // 01.12.2026 (Fassung event-bausteine-3): federationsweite Events gehen samt Ergebnis an alle Partner (events.py)
      if (p.netz) return ft("event.b.empfaengerNetz", { bekannt: bekannt(k) });
      // aeltere Gastgeber (Parameter s2): Text, dem dort zugestimmt wurde
      if (p.s2) return ft("event.b.empfaengerS2", { bekannt: bekannt(k) });
      return ft("event.b.empfaenger", { bekannt: bekannt(k) });
    }
    // 01.12.2026 (Fassung event-bausteine-3): Abmelden sperrt ab Ende + Wartezeit (fedweit._endgueltig)
    case "dauerhaft": if (p.bis_ende_wartezeit) return ft("event.b.dauerhaftWartezeit");
      return ft("event.b.dauerhaft");
    case "name_nach_loeschung": if (p.ergebnis_bleibt) return ft("event.b.ergebnisBleibt");
      return p.name_bleibt ? ft("event.b.nameBleibt") : ft("event.b.nameEntfernt");
    // 01.12.2026 (Fassung event-bausteine-3): Referee Board bis „endgueltig", danach nichts mehr
    case "automatisch": if (p.referee) return ft("event.b.automatischReferee");
      return ft("event.b.automatisch");
    case "abschluss": return ft("event.b.abschluss", { dauer: stunden(Number(p.grace_min) || 0, ft) });
    case "team": return ft("event.b.team", { n: Number(p.n) || ft("event.b.alle") });
    case "zusatz": return ft("event.b.zusatz", { text: String(p.text ?? "") });
    default: return `${b.schluessel}: ${JSON.stringify(p)}`;
  }
}

export function BausteinListe({ bs }: { bs: Baustein[] }) {
  const ft = useFt();
  const locale = useFedLocale();
  const t = useT() as unknown as T;
  return <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">{bs.map((b, i) => <li key={i}>{bausteinText(b, ft, locale, t)}</li>)}</ul>;
}

function Dialog({ children, onClose }: { children: React.ReactNode; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-[1500] flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-slate-800 bg-white p-4 shadow-xl dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}>{children}</div>
    </div>
  );
}

const knopf = "rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50";
const knopf2 = "rounded-xl bg-slate-800 px-4 py-2 text-sm text-slate-100 hover:bg-slate-700";

/** Mitmachen-Kasten auf der Event-Seite (lokal und fuer Events anderer Gastgeber). Nichts, wenn nicht federationsweit. */
export function FedMitmachen({ gastgeber, id }: { gastgeber: string; id: number | string }) {
  const ft = useFt();
  const locale = useFedLocale();
  const [s, setS] = useState<Stand | null>(null);
  const [offen, setOffen] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  const [laeuft, setLaeuft] = useState(false);
  const pfad = `/api/fed/event/${encodeURIComponent(gastgeber)}/${encodeURIComponent(String(id))}/teilnahme`;
  useEffect(() => { fedGet<Stand>(pfad).then(setS).catch(() => setS(null)); }, [pfad]);
  // 28.11.2026: Bedingungen geaendert, Fahrer hat „netzweit" — still weiter dabei (kein Dialog, Jan)
  useEffect(() => {
    if (s?.neu_bestaetigen && s.netzweit && s.teilnahme === "an" && !s.endgueltig)
      fedPost<Stand>(pfad, { an: true, hash: s.hash }, "PUT").then(setS).catch(() => {});
  }, [s?.neu_bestaetigen, s?.netzweit]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!s || !s.fed_weit) return null;
  if ((s as Stand & { nur_ansehen?: boolean }).nur_ansehen) return (
    <div className="mb-4 rounded-xl border border-slate-700 p-3 text-sm text-slate-300">
      {ft("event.networkWideEventOfAnother")}
    </div>
  );
  const setzen = async (an: boolean, netzweit = false) => {
    setLaeuft(true); setFehler(null);
    try {
      setS(await fedPost<Stand>(pfad, { an, hash: s.hash, netzweit }, "PUT"));
      setOffen(false);
    } catch (x) {
      const c = String((x as Error).message);
      setFehler(c === "netzweit_noetig" ? (ft("event.yourDataDoesNotReach"))
        : c === "bedingungen_geaendert" ? (ft("event.theTermsJustChangedPlease"))
        : c === "fed_event_endgueltig" ? (ft("event.theResultIsAlreadyFinal")) : c);
      if (c === "bedingungen_geaendert") fedGet<Stand>(pfad).then(setS).catch(() => {});
    } finally { setLaeuft(false); }
  };
  const dabei = s.teilnahme === "an";
  return (
    <div className="mb-4 rounded-xl border border-brand-500/40 bg-brand-500/10 p-3 text-sm text-slate-200">
      <p className="font-semibold">{s.automatisch
        ? (ft("event.federationWideEventAutomaticallyIn"))
        : (ft("event.federationWideEventJoiningRequired"))}</p>
      {s.endgueltig ? (
        <p className="mt-1">{s.endgueltig_am ? (ft("event.finalSince", { wert: zeit(s.endgueltig_am, locale) }))
          : (ft("event.waitTimeIsOverThe"))}
          {dabei && <> {ft("event.youTookPartThisResult")}</>}</p>
      ) : s.gast ? (
        <p className="mt-1">{ft("event.youAreLoggedInHere")}</p>
      ) : dabei ? (
        <div className="mt-1 flex flex-wrap items-center gap-3">
          {/* Bedingungen geaendert, seit er mitmacht (z. B. Baustein Event-Daten): ohne neue Bestaetigung zaehlt er womoeglich nicht voll */}
          {/* 28.11.2026: mit „netzweit" bestaetigt die Seite selbst (useEffect oben), sonst ein Klick */}
          {s.neu_bestaetigen && !s.netzweit && <span className="w-full text-slate-300">
            {ft("event.theTermsOfParticipationHave")}
            {" "}<button className="underline" disabled={laeuft} onClick={() => setzen(true, true)}>{ft("event.keepTakingPart")}</button></span>}
          <span>{s.auto_eingetragen
            ? (ft("event.youAreTakingPartAutomatically", { wert: zeit(s.seit, locale) }))
            : (ft("event.youAreTakingPartSince", { wert: zeit(s.seit, locale) }))}
            {" "}{ft("event.youCanLeaveUntilThe")}</span>
          <button className={knopf2} disabled={laeuft} onClick={() => setzen(false)}>{ft("event.leave")}</button>
        </div>
      ) : s.automatisch && s.teilnahme == null ? (
        // Stufe 2 netzweit, Event noch nicht begonnen (bzw. Eintrag im naechsten Abgleich): kein Klick noetig
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <span>{ft("event.youTakePartAutomaticallyFrom", { wert: zeit(s.start, locale) })}</span>
          <button className={knopf2} disabled={laeuft} onClick={() => setzen(false)}>{ft("event.skipThisEvent")}</button>
        </div>
      ) : (
        <div className="mt-1 space-y-2">
          {/* 28.11.2026 (Jan): ein Klick; mit „netzweit" ohne jeden weiteren Satz, sonst EIN Satz + Details aufklappbar */}
          <EinSatz satz={s.netzweit ? (ft("event.youAreOnlyRankedIf"))
            : (ft("event.byJoiningYouAlsoAppear"))}>
            <BausteinListe bs={s.bausteine ?? []} />
            <UebersetzungHinweis />
            <p className="mt-1"><Link className="underline" to="/federation/einstellungen">{ft("event.federationSettings")}</Link></p>
          </EinSatz>
          <button className={knopf} disabled={laeuft} onClick={() => setzen(true, !s.netzweit)}>{ft("event.join")}</button>
        </div>
      )}
      {/* Endgueltigkeit je Knoten (21.11.2026) */}
      {!!s.wartet_auf?.length && <p className="mt-2 text-amber-700 dark:text-amber-300">{ft("event.stillProvisionalWaitingForThe", { wert: s.wartet_auf.join(", ") })}</p>}
      {!!s.ohne_knoten?.length && <p className="mt-2 text-slate-400">{ft("event.closedWithoutTheDataOf", { wert: s.ohne_knoten.join(", ") })}</p>}
      {fehler && !offen && <p className="mt-2 font-semibold text-red-500">{fehler}</p>}
    </div>
  );
}

type Einst = {
  fed_weit: boolean; grace_min: number; name_bleibt: boolean; zusatz_text: string; fassung: number;
  endgueltig_am: string | null; gesperrt: boolean; darf: boolean; teilnehmer: number; bausteine: Baustein[]; hash: string;
  wartet_auf?: { instanz: string; stand_bis: string | null }[]; ohne_knoten?: string[];
};

/** Admin: Abschnitt „Federationsweit" im Formular eines gespeicherten globalen Events des offiziellen Teams. */
export function FedEventEinstellungen({ eventId }: { eventId: number }) {
  const ft = useFt();
  const netz = useFedEvents();
  const de = useFedDe();   // Admin-Teil: bleibt Deutsch/Englisch (Entscheidung 21.11.2026)
  const [e, setE] = useState<Einst | null>(null);
  const [entwurf, setEntwurf] = useState<Partial<Einst>>({});
  const [frage, setFrage] = useState(false);
  const [meldung, setMeldung] = useState<string | null>(null);
  const pfad = `/api/fed/admin/event/${eventId}/einstellung`;
  const laden = () => fedGet<Einst>(pfad).then((x) => { setE(x); setEntwurf({}); }).catch(() => setE(null));
  useEffect(() => { laden(); }, [eventId]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!e || !netz) return null;
  const w = { ...e, ...entwurf };
  const speichern = async (body: Partial<Einst>) => {
    setMeldung(null);
    try { await fedPost(pfad, body, "PUT"); await laden(); setMeldung(ft("eventAdmin.saved")); }
    catch (x) {
      const c = String((x as Error).message);
      setMeldung(c === "fed_event_gesperrt" ? (ft("eventAdmin.lockedTheEventHasStarted")) : c);
    }
  };
  const fest = e.fed_weit && e.gesperrt;
  return (
    <div className="mb-3 rounded-xl border border-violet-500/40 bg-violet-500/10 p-3 text-sm text-slate-200">
      <p className="font-semibold">{ft("eventAdmin.federationWideOrNodeWide")}</p>
      <label className="mt-2 flex cursor-pointer items-start gap-2">
        <input type="checkbox" className="mt-1" disabled={fest} checked={!!w.fed_weit}
          onChange={(x) => x.target.checked ? setFrage(true) : setEntwurf({ ...entwurf, fed_weit: false })} />
        <span>{ft("eventAdmin.federationWideDefaultRidersOn")}</span>
      </label>
      {w.fed_weit && (
        <div className="mt-2 grid gap-2">
          <label className="flex flex-wrap items-center gap-2">{ft("eventAdmin.waitAfterTheEndUntil")}
            <input type="number" min={5} max={10080} disabled={fest} value={w.grace_min}
              onChange={(x) => setEntwurf({ ...entwurf, grace_min: Number(x.target.value) })}
              className="w-24 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1" />
          </label>
          {/* Zusatztext des Veranstalters vorerst weg (Jan 01.12.2026: „wir wollen keine globalen events die zusaetzliche
              consent-dialoge erzwingen") — Server ignoriert zusatz_text (fedweit.einstellung_setzen) */}
          <p className="text-xs text-slate-400">{de
            ? `Zeitraum, Bestenlisten, Spots, Team-Wertung, Wartezeit und „Name bleibt“ sind fest, sobald das Event begonnen hat oder der erste Fahrer mitmacht.${e.fed_weit ? ` Teilnehmer: ${e.teilnehmer} · Fassung ${e.fassung}` : ""}`
            : `Period, leaderboards, spots, team ranking, wait time and “name stays” are locked once the event starts or the first rider joins.${e.fed_weit ? ` Participants: ${e.teilnehmer} · version ${e.fassung}` : ""}`}</p>
          {e.fed_weit && <p className="rounded-lg bg-violet-500/15 p-2 font-semibold">{ft("eventAdmin.federationWideOnlyRidersWho")}</p>}
          <details className="rounded-lg bg-slate-950/40 p-2" onToggle={(x) => { if ((x.target as HTMLDetailsElement).open) fedGet<Einst>(pfad).then(setE).catch(() => {}); }}>
            <summary className="cursor-pointer font-semibold">{ft("eventAdmin.previewTermsAsRidersSee")}</summary>
            <div className="mt-2"><BausteinListe bs={e.bausteine} /></div>
            <p className="mt-2 text-xs text-slate-500">{ft("eventAdmin.thePreviewShowsTheSaved")}</p>
          </details>
        </div>
      )}
      {/* Endgueltigkeit je Knoten (21.11.2026): nach der Wartezeit noch offen — Veranstalter entscheidet */}
      {!e.endgueltig_am && !!e.wartet_auf?.length && (
        <div className="mt-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2">
          <p className="font-semibold">{ft("eventAdmin.waitingForDataFrom")}</p>
          <ul className="ml-5 list-disc">{e.wartet_auf.map((w) => (
            <li key={w.instanz}>{w.instanz} — {w.stand_bis
              ? (de ? `Stand bis ${new Date(w.stand_bis).toLocaleString("de-DE")}` : `state up to ${new Date(w.stand_bis).toLocaleString("en-GB")}`)
              : (ft("eventAdmin.noReportYet"))}</li>))}</ul>
          <p className="mt-1 text-xs text-slate-400">{ft("eventAdmin.theseServersHaveParticipantsBut")}</p>
          <button className={`${knopf} mt-2`} onClick={async () => {
            if (!window.confirm(ft("eventAdmin.closeWithoutTheirParticipantsMay", { wert: e.wartet_auf!.map((w) => w.instanz).join(", ") }))) return;
            try { await fedPost(`/api/fed/admin/event/${eventId}/ohne-abschliessen`, {}); await laden(); setMeldung(ft("eventAdmin.closed")); }
            catch (x) { setMeldung(String((x as Error).message)); }
          }}>{ft("eventAdmin.closeWithoutThem")}</button>
        </div>
      )}
      {!!e.ohne_knoten?.length && <p className="mt-2 text-xs text-slate-400">{ft("eventAdmin.closedWithout", { wert: e.ohne_knoten.join(", ") })}</p>}
      <div className="mt-2 flex items-center gap-3">
        {Object.keys(entwurf).length > 0 && <button className={knopf} onClick={() => speichern(entwurf)}>{ft("eventAdmin.saveFederationSettings")}</button>}
        {meldung && <span className="text-sm">{meldung}</span>}
      </div>
      {frage && (
        <Dialog onClose={() => setFrage(false)}>
          <h3 className="mb-2 text-base font-bold text-slate-100">{ft("eventAdmin.openTheEventNetworkWide")}</h3>
          <div className="space-y-1.5 text-sm text-slate-200">{de ? <>
            <p><b>Was passiert:</b> das Event mit Regeln, Bild und Teilnahmebedingungen geht signiert an alle Server im Netz. Fahrer dort machen mit Stufe 2 netzweit automatisch mit, sonst per Mitmachen; nur diese werden gewertet.</p>
            <p><b>Welche Daten kommen zurück:</b> von Mitmachenden die Kennzahlen, die ihre Server ohnehin schon schicken (kein neuer Datenweg), dazu ihre Teilnahme.</p>
            <p><b>Was dauerhaft bleibt:</b> nach der Wartezeit signiert dieser Server das Ergebnis endgültig; Platzierung, Name, Nationalität, Klasse und Wert bleiben stehen (bei Kontolöschung ohne Namen, außer „Name bleibt“).</p>
            <p><b>Fahrer dieses Servers</b> zählen dann wie alle im Netz: mit Stufe 2 netzweit automatisch ab dem Start, sonst per Mitmachen.</p>
          </> : <>
            <p><b>What happens:</b> the event with its rules, picture and terms goes signed to all servers in the network. Riders there take part automatically with level 2 network-wide, otherwise by joining; only they are ranked.</p>
            <p><b>What data comes back:</b> from joiners the key figures their servers already send (no new data path), plus their participation.</p>
            <p><b>What stays permanently:</b> after the wait time this server signs the final result; rank, name, nationality, class and value remain (without the name after an account deletion, unless “name stays”).</p>
            <p><b>Riders of this server</b> then count like everyone in the network: automatically from the start with level 2 network-wide, otherwise by joining.</p>
          </>}</div>
          <div className="mt-4 flex justify-end gap-2">
            <button className={knopf2} onClick={() => setFrage(false)}>{ft("eventAdmin.cancel")}</button>
            <button className={knopf} onClick={() => { setEntwurf({ ...entwurf, fed_weit: true }); setFrage(false); }}>{ft("eventAdmin.openNetworkWide")}</button>
          </div>
        </Dialog>
      )}
    </div>
  );
}

type TeamStand = { angenommen: boolean; seit: string | null; fassung: number; angenommen_fassung?: number | null; leiter: boolean; offiziell?: boolean };

/** Team-Seite (Leitung): Team-Bedingungen — Fassung 2 (27.11.2026): Team im Netz, auch ohne Event, mit Mitgliederliste.
 *  Textfassung „team-2" (transparenz.TEXT_FASSUNG / register.FASSUNGEN). */
export function FedTeamBedingung({ slug }: { slug: string }) {
  const ft = useFt();
  const locale = useFedLocale();
  const netz = useFedEvents();
  const [s, setS] = useState<TeamStand | null>(null);
  const pfad = `/api/fed/team/${encodeURIComponent(slug)}/bedingung`;
  useEffect(() => { fedGet<TeamStand>(pfad).then(setS).catch(() => setS(null)); }, [pfad]);
  // Offizielles (knoten-globales) Team: nie „Im Netz zeigen" (Jan 01.12.2026) — der Server lehnt es auch ab
  // Netz ruht (FED_EVENTS_NETZ=0): keine Frage mehr; wer frueher angenommen hat, kann es weiter beenden
  if (!netz && !(s?.angenommen && s.leiter)) return null;
  if (!s || (!s.leiter && !s.angenommen) || (s.offiziell && !s.angenommen)) return null;
  const setzen = async (an: boolean) => { setS(await fedPost<TeamStand>(pfad, { an }, "PUT")); };
  const alt = s.angenommen && (s.angenommen_fassung ?? 1) < s.fassung;
  return (
    <div className="mb-4 rounded-xl border border-brand-500/30 bg-brand-500/5 p-3 text-sm text-slate-200">
      <p className="font-semibold">{ft("event.teamInThePumpfoilNetwork")}</p>
      {s.angenommen && !alt ? (
        <p className="mt-1">{ft("event.theTeamIsShownIn", { wert: zeit(s.seit, locale) })}
          {s.leiter && <> <button className="underline" onClick={() => setzen(false)}>{ft("event.stopShowing")}</button></>}</p>
      ) : s.leiter ? (
        // 28.11.2026 (Jan): ein Satz, Einzelheiten aufklappbar, ein Klick — kein Dialog
        <div className="mt-1 space-y-2">
          <EinSatz satz={ft("event.withShowInTheNetwork")}>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">
            {([ft("event.teamBed1"), ft("event.teamBed2"), ft("event.teamBed3"), ft("event.teamBed4"), ft("event.teamBed5")]).map((x, i) => <li key={i}><FtFett text={x} /></li>)}</ul>
          </EinSatz>
          <button className={knopf} onClick={() => setzen(true)}>{ft("event.showInTheNetwork")}</button>
        </div>
      ) : null}
    </div>
  );
}

/** Platzhalter einer Zeile, deren Konto nach dem Abschluss geloescht wurde (Server-Schluessel `geloeschter_fahrer`). */
export function geloeschterName(ft: FtFunc): string {
  return ft("event.deletedAccount");
}
