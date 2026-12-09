// Federation (28.11.2026): „netzweit" beenden — Jan: „eher wie eine dsgvo loeschung zu sehen die niemand
// 'prominent' angeboten bekommen sollte sondern dann auch unter account oder so gehoert mit hinweis auf die ganzen
// folgen". Stand bis 01.12.2026 unter Einstellungen › Konto neben „Konto loeschen"; seit Jan 01.12.2026 („so zusamengeklappt
// koennen wir das von account doch wieder auf die settings / federation seite verschieben") zusammengeklappt unter
// Einstellungen › Federation (FedEinstellungen › NetzweitSchalter), sobald einmal entschieden.
// Server: PUT /api/fed/global {fed_global:false} -> relay2.netzweit_folgen (Events abmelden, Teams anderer Knoten).
import { useState } from "react";
import { fedPost, useFedAktiv } from "./fed";
import { FELDER_VORGABE, NetzFelder, NetzweitWahl, OhnePartner, felderSpeichern, netzFehlerText, useNetzStand } from "./NetzweitWahl";
import { Dialog } from "./FedPartnerBearbeiten";
import { useFt } from "./i18n";

// 01.12.2026 (Jan: „das aendern der consent-einstellung sollte auch nur unter account moeglich sein"): hier steht jetzt
// auch die volle Wahl (Ja / Umfang Stufe 1–2); Federation-Reiter und Performance-Board zeigen nach der ersten
// Entscheidung nur noch den Stand mit Link hierher (NetzweitKurz).
export default function FedNetzweitBeenden() {
  const aktiv = useFedAktiv();
  return aktiv ? <NetzweitKonto /> : null;
}

/** Jan 01.12.2026: „das hier bitte auch nur in einem popup editierbar machen und erst anwenden nach speichern" — Stand als
 *  Anzeige, Aendern im Popup (NetzweitWahl im Entwurf-Modus), erst „Speichern & anwenden" schickt es ab. Beenden ist der
 *  eigene Weg mit den Folgen, seit 09.12. unten im selben Popup. */
export function NetzweitKonto({ oben }: { oben?: boolean }) {
  const [s, laden] = useNetzStand();
  const ft = useFt();
  const [offen, setOffen] = useState(false);
  const [ja, setJa] = useState(false);
  const [umfang, setUmfang] = useState<1 | 2>(2);
  const [felder, setFelder] = useState<NetzFelder>(FELDER_VORGABE);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  if (!s || s.gast) return null;
  const dabei = s.fed_global === true;
  const umfangJetzt: 1 | 2 = dabei && !s.details_netzweit ? 1 : 2;
  const stand = dabei
    ? (s.details_netzweit ? ft("netzweit.kurzStufe2") : ft("netzweit.kurzStufe1"))
    : (ft("netzweitBeenden.youDontTakePartIn"));
  const oeffnen = () => { setJa(dabei); setUmfang(umfangJetzt); setFelder(FELDER_VORGABE); setFehler(null); setOffen(true); };
  const geaendert = ja !== dabei || (ja && umfang !== umfangJetzt);
  const speichern = async () => {
    setBusy(true); setFehler(null);
    try {
      if (ja && !dabei) {
        await fedPost("/api/fed/global", { fed_global: true }, "PUT");
        await felderSpeichern(felder);
      }
      if (ja && (umfang === 2) !== (s.details_netzweit === true)) await fedPost("/api/fed/details-netzweit", { an: umfang === 2 }, "PUT");
      setOffen(false);
    } catch (x) {
      setFehler(netzFehlerText(x, ft));
    } finally {
      setBusy(false);
      laden();
    }
  };
  return (
    <div className={oben ? "" : "mt-4 border-t border-slate-800 pt-3"}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm text-slate-300">{stand}</p>
        <button className="shrink-0 rounded-lg border border-slate-600 px-3 py-1 text-sm font-semibold text-slate-200 hover:bg-slate-800"
          onClick={oeffnen}>{ft("netzweitBeenden.edit")}</button>
      </div>
      {/* Livegang (02.12.2026): solange kein Server eines anderen Betreibers verbunden ist, wirkt das Ja noch nicht */}
      {dabei && <div className="mt-2"><OhnePartner stand={s} /></div>}
      {offen && (
        <Dialog breit /* so breit wie der Login-Dialog (Jan 01.12.2026: „hier ist das popup viel schmaler") */ onClose={() => setOffen(false)}>
          {/* Entwurf: Ja einmal gesetzt laesst sich hier nicht abwaehlen — Beenden ist der eigene Weg mit den Folgen */}
          <NetzweitWahl stand={s} onGeaendert={() => {}} imKonto fehlerVonAussen={fehler}
            entwurf={{ ja, umfang, setJa: (v) => setJa(dabei ? true : v), setUmfang, felder, setFelder }} />
          <div className="mt-3 flex flex-wrap justify-end gap-2">
            <button className="text-sm underline" onClick={() => setOffen(false)}>{ft("netzweitBeenden.cancel")}</button>
            <button className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50"
              disabled={busy || !geaendert} onClick={speichern}>{ft("netzweitBeenden.saveApply")}</button>
          </div>
          {/* Jan 09.12.: Beenden mit Folgen und Widerruf gehoert ins Bearbeiten-Popup, nicht unter die Anzeige */}
          <NetzweitBeenden s={s} laden={laden} />
        </Dialog>
      )}
    </div>
  );
}

function NetzweitBeenden({ s, laden }: { s: NonNullable<ReturnType<typeof useNetzStand>[0]>; laden: () => void }) {
  const ft = useFt();
  const [offen, setOffen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fertig, setFertig] = useState<string | null>(null);
  if (s.fed_global !== true && !fertig) return null;
  const beenden = async () => {
    setBusy(true);
    try {
      const r = await fedPost<{ abgemeldet_events?: number; ausgetreten_teams?: number }>("/api/fed/global", { fed_global: false }, "PUT");
      setFertig(ft("netzweitBeenden.endedLeftEventSAnd", { wert: r.abgemeldet_events ?? 0, wert2: r.ausgetreten_teams ?? 0 }));
      setOffen(false); laden();
    } catch (x) { setFertig(String((x as Error).message)); } finally { setBusy(false); }
  };
  if (fertig) return <p className="mt-3 text-sm text-slate-300">{fertig}</p>;
  return (
    <div className="mt-4 border-t border-slate-800 pt-3">
      {/* Jan 09.12.: der Titel selbst ist der Link (Nutzer fanden den Widerruf hinter „What happens then?" nicht) */}
      {!offen ? (
        <button className="text-sm font-semibold text-slate-200 underline hover:text-red-700 dark:hover:text-red-300" onClick={() => setOffen(true)}>
          {ft("netzweitBeenden.endNetworkWideParticipation")}</button>
      ) : (
        <div className="space-y-2 text-sm text-slate-300">
          <p className="font-semibold text-slate-200">{ft("netzweitBeenden.endNetworkWideParticipation")}</p>
          <ul className="list-disc space-y-1 pl-5">
            {[ft("netzweitBeenden.folge1"), ft("netzweitBeenden.folge2"), ft("netzweitBeenden.folge3"), ft("netzweitBeenden.folge4"),
              ft("netzweitBeenden.folge5")].map((x, i) => <li key={i}>{x}</li>)}</ul>
          <div className="flex gap-2">
            <button disabled={busy} onClick={beenden}
              className="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-500/20 dark:text-red-300">
              {ft("netzweitBeenden.endNetworkWideParticipation")}</button>
            <button className="text-sm underline" onClick={() => setOffen(false)}>{ft("netzweitBeenden.cancel")}</button>
          </div>
        </div>
      )}
    </div>
  );
}
