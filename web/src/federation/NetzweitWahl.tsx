// Federation: EINE Zustimmung fuer alles, was netzweit zaehlt (Jan 21.11.2026: „der erste haken sollte beides
// implizieren, also beides an oder beides aus, 'nur direkte partner' wollen wir garnicht anbieten" — „default ist aus,
// das ist dann auch genau die ansicht die wir beim login in dem consent-dialog anzeigen" — „das performance-board sollte
// dann auch ausgeblendet werden und stattdessen diesen consent dialog anzeigen, genauso wenn man einem federation-weiten
// event beitreten will"). Dieselbe Ansicht an allen vier Stellen: Einstellungen, Login, Performance, Event-Beitritt.
//
// Haken „Ja, ich nehme an den weltweiten Ranglisten teil" (= fed_global). Erst angehakt die Bilder Stufe 1/2 mit je einem
// Radiobutton darueber: Stufe 1 (Kennzahlen, Performance Board, Events je Event selbst) oder Stufe 2 (zusaetzlich Spur und
// Laeufe = Details netzweit, automatisch bei federationsweiten Events). Dazu die Felder Ort und Spot / genaue Startzeit /
// Puls (Puls geht nur mit den Stufe-2-Details). Ohne Haken geht nichts an andere Server, und es gibt keine Interaktion
// ueber Servergrenzen (Zielbild Jan 01.12.2026, Memory federation-drei-wahlen).
import { Link } from "react-router-dom";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { fedGet, fedPost } from "./fed";
import { FreigabeBilder, NetzweitText, useEmpfaenger, useFedTexte } from "./transparenz";
import { UebersetzungHinweis, useFt, type FtFunc } from "./i18n";

// Fahrer-Texte: Federation-Woerterbuch (netzweit.*, consent.*), alle App-Sprachen (06.12.2026); Zustimmungstexte
// massgeblich deutsch (UebersetzungHinweis).

/** `abfrage` (FED_ABFRAGE, 02.12.2026): Dialog beim Login nur, wenn true. `verbunden`: direkt verbundene Server anderer
 *  Betreiber; leer -> Hinweis OHNE_PARTNER_TEXT. Beide schickt jeder Server (seit 06.12.2026 kein Zweig mehr fuer aeltere). */
export type NetzStand = { fed_global: boolean | null; global_events_aus: boolean; details_netzweit?: boolean; gast?: unknown;
  abfrage: boolean; verbunden: string[];
  /** FED_PERFORMANCE_TOR (19.12.2026): false = Performance-Board ohne Zustimmung; fehlt = Tor wie bisher. */
  performance_tor?: boolean };

/** Hinweis „noch kein Server verbunden" (Fassung netzweit-12, unveraendert in -13) — automatisch aus der Partnerliste, nie mit festem Namen. */
export function OhnePartner({ stand }: { stand: NetzStand }) {
  const ft = useFt();
  if (stand.verbunden.length > 0) return null;
  return <p className="mb-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2 text-sm text-slate-200">
    {ft("consent.netzweit.ohnePartner")}</p>;
}

export function useNetzStand(): [NetzStand | null, () => void] {
  const [s, setS] = useState<NetzStand | null>(null);
  const laden = () => { fedGet<NetzStand>("/api/fed/global").then(setS).catch(() => {}); };
  useEffect(laden, []);
  return [s, laden];
}

/** `entwurf` (Login-/Event-Dialog, Jan 21.11.2026: „beim ersten login im consent-dialog soll die auswahl erst nach submit
 *  wirken"): Haken und Auswahl sind nur ein Entwurf, gespeichert wird beim Schliessen. Seit 07.12.2026 auch Einstellungen
 *  und Performance-Board (NetzweitErstwahl). Ohne `entwurf` (derzeit keine Stelle mehr) wirkt jede Aenderung sofort — immer mit Rueckfrage, die sagt, was passiert und welche Sperrzeit folgt
 *  (Jan: „beim aendern spaeter im profil immer eine confirmation … mit den debump-zeiten und was passiert"). */
export type NetzEntwurf = { ja: boolean; umfang: 1 | 2; setJa: (v: boolean) => void; setUmfang: (n: 1 | 2) => void;
  felder?: NetzFelder; setFelder?: (f: NetzFelder) => void };
/** Ort/Spot, genaue Uhrzeit, Puls im Netz (netzprivat; Bildunterschrift und Foil seit 01.12.2026 immer mit). Jan 01.12.2026: „sollte default alles
 *  auf shown stehen … dafuer gehoert das mit in den consent-dialog einmal egal fuer welche stufe man sich entscheidet" —
 *  beim Zustimmen vorausgewaehlt AN (Puls seit 01.12.2026 aus, FELDER_VORGABE) und mit dem Ja gespeichert; wer schon frueher zugestimmt hat, behaelt seinen Stand. */
// fahrtbild (03.12.2026, formbild.py): vierter Haken „Bild der Fahrt" — fehlt er, gilt die Vorgabe des Knotens (beim Ja
// speichert der Server sie dann ausdruecklich als eigene Wahl)
export type NetzFelder = Record<"ort" | "uhrzeit" | "puls", boolean> & { fahrtbild?: boolean };
export const FELDER_AN: NetzFelder = { ort: true, uhrzeit: true, puls: true };
/** Vorbelegung der Fahrer-Wahl im Zustimmungsdialog (01.12.2026, Jan): Puls NICHT vorausgewaehlt — Gesundheitsdaten,
 *  Art. 9 DSGVO verlangt eine ausdrueckliche Einwilligung; Ort und Startzeit bleiben vorausgewaehlt. Gleich zum Server
 *  (netzprivat.VORGABE_FAHRER). FELDER_AN bleibt die Vorgabe des KNOTENS (der gibt nur frei). */
export const FELDER_VORGABE: NetzFelder = { ort: true, uhrzeit: true, puls: false };
/** Was dieser Knoten ueberhaupt ins Netz laesst (Admin › Federation › Netz › Daten & Datenschutz, 01.12.2026): gesperrte Felder sind fuer
 *  Fahrer sichtbar, aber nicht waehlbar. */
export function useKnotenPrivat(): NetzFelder {
  const [k, setK] = useState<NetzFelder>(FELDER_AN);
  useEffect(() => { fedGet<NetzFelder>("/api/fed/netz-privat/knoten").then((r) => setK({ ...FELDER_AN, ...r })).catch(() => {}); }, []);
  return k;
}
/** Beim Ja (Review A7, 01.12.2026): `beim_ja` -> der Server speichert JEDES Feld ausdruecklich und traegt es ins Register
 *  ein (auch unveraendert „an"); vom Knoten gesperrte als aus (werden nicht spaeter ohne Zutun wirksam). */
export const felderSpeichern = (f: NetzFelder) =>
  fedPost("/api/fed/netz-privat", { ort: f.ort, uhrzeit: f.uhrzeit, puls: f.puls,
    ...(typeof f.fahrtbild === "boolean" ? { fahrtbild: f.fahrtbild } : {}), beim_ja: true }, "PUT");

/** Vorgabe des Knotens fuer „Bild der Fahrt" (Admin › Datenschutz) — Vorbelegung des vierten Hakens */
function useFahrtbildVorgabe(): boolean {
  const [v, setV] = useState(true);
  useEffect(() => { fedGet<{ vorgabe: boolean }>("/api/fed/fahrtbild").then((r) => setV(r.vorgabe !== false)).catch(() => {}); }, []);
  return v;
}

function FelderWahl({ felder, setFelder, gesperrt }: { felder: NetzFelder; setFelder: (f: NetzFelder) => void; gesperrt: boolean }) {
  const { ft, NETZ_FELDER_TEXT } = useFedTexte();
  const kn = useKnotenPrivat();
  const fbVorgabe = useFahrtbildVorgabe();
  return (
    <div className={`text-sm ${gesperrt ? "opacity-50" : ""}`}>
      <p className="text-slate-400">{ft("consent.netz.titel")}</p>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">{NETZ_FELDER_TEXT.map((f) => (
        <label key={f.feld} className={`flex items-center gap-1.5 text-slate-200 ${kn[f.feld] ? "cursor-pointer" : "opacity-60"}`}
          title={kn[f.feld] ? undefined : ft("consent.netz.gesperrt")}>
          <input type="checkbox" className="h-4 w-4 accent-brand-500" disabled={gesperrt || !kn[f.feld]}
            checked={kn[f.feld] && felder[f.feld]}
            onChange={(e) => setFelder({ ...felder, [f.feld]: e.target.checked })} />{f.was}
          {!kn[f.feld] && <span className="text-xs text-slate-400">({ft("netzweit.knotenSperrtKurz")})</span>}</label>))}
        <label className="flex cursor-pointer items-center gap-1.5 text-slate-200"
          title={ft("netzweit.onlyTheShapeOfYour")}>
          <input type="checkbox" className="h-4 w-4 accent-brand-500" disabled={gesperrt}
            checked={felder.fahrtbild ?? fbVorgabe}
            onChange={(e) => setFelder({ ...felder, fahrtbild: e.target.checked })} />{ft("netzweit.pictureOfTheRide")}</label>
      </div>
    </div>
  );
}

/** `frei` (NetzweitErstwahl, 07.12.2026): Stufe 1/2 und die Felder sind auch ohne Haken waehlbar. */
export function NetzweitWahl({ stand, onGeaendert, entwurf, fehlerVonAussen, imKonto, frei }: { stand: NetzStand; onGeaendert: () => void;
  entwurf?: NetzEntwurf; fehlerVonAussen?: string | null; imKonto?: boolean; frei?: boolean }) {
  const empf = useEmpfaenger();
  const { ft, DETAILS_NETZWEIT_TEXT } = useFedTexte();
  const [fehler, setFehler] = useState<string | null>(null);
  const [felderLokal, setFelderLokal] = useState<NetzFelder>(FELDER_VORGABE);
  const dabei = entwurf ? entwurf.ja : stand.fed_global === true;
  // Felder nur beim Zustimmen (noch nicht dabei bzw. im Dialog); danach stehen sie in der Tabelle „Privatsphaere im Netz"
  const felderZeigen = entwurf ? stand.fed_global !== true && !!entwurf.setFelder : stand.fed_global !== true;
  const felder = entwurf?.felder ?? felderLokal;
  const setFelder = entwurf?.setFelder ?? setFelderLokal;
  // Vorgabe Stufe 2 (Jan 21.11.2026: „lvl 2 als default vorauswaehlen"); Stufe 1 nur, wer schon Ja ohne Details hat
  const umfang: 1 | 2 = entwurf ? entwurf.umfang : (stand.fed_global === true && !stand.details_netzweit ? 1 : 2);
  const fehlerText = (x: unknown) => {
    const m = String((x as Error)?.message || x);
    // erneutes Ja hoechstens 1 h nach dem letzten Widerruf (Jan 21.11.2026), der Widerruf selbst geht immer sofort
    if (m.startsWith("erneut_ab:")) {
      const ab = new Date(m.slice(10));
      setFehler(ft("netzweit.sperre", { z: ab.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) }));
      return;
    }
    setFehler(m);
  };
  const jaSetzen = (an: boolean) => {
    if (entwurf) { entwurf.setJa(an); return; }
    // Einschalten in den Einstellungen nimmt die Vorgabe Stufe 2 gleich mit (Details), Umstellen auf Stufe 1 danach jederzeit
    if (!window.confirm(an ? `${ft("netzweit.rein")}\n\n${ft("netzweit.reinDetails")}` : ft("netzweit.raus"))) return;
    setFehler(null);
    fedPost("/api/fed/global", { fed_global: an }, "PUT")
      .then(() => (an && !stand.details_netzweit ? fedPost("/api/fed/details-netzweit", { an: true }, "PUT") : null))
      .then(() => (an ? felderSpeichern(felder) : null))
      .then(onGeaendert).catch((x) => { fehlerText(x); onGeaendert(); });
  };
  const umfangSetzen = (n: 1 | 2) => {
    if (entwurf) { entwurf.setUmfang(n); return; }
    const an = n === 2;
    if (an === (stand.details_netzweit === true)) return;
    if (!window.confirm(an ? ft("netzweit.detailsRein") : ft("netzweit.detailsRaus"))) return;
    setFehler(null);
    fedPost("/api/fed/details-netzweit", { an }, "PUT").then(onGeaendert).catch(fehlerText);
  };
  const genau = { 1: <NetzweitText e={empf} />, 2: <p className="text-slate-400">{DETAILS_NETZWEIT_TEXT}</p> };
  return (
    <div>
      {/* 28.11.2026 (Jan): Zustimmen ein Klick; Zuruecknehmen nicht hier, sondern wie eine Loeschung unter Konto
          („sollte nicht prominent irgendwo so einfach moeglich sein … unter account … mit hinweis auf die ganzen folgen") */}
      <label className="flex cursor-pointer items-center gap-2 text-lg font-semibold">
        <input type="checkbox" checked={dabei} disabled={!entwurf && stand.fed_global === true}
          onChange={(e) => jaSetzen(e.target.checked)} className="h-5 w-5 accent-brand-500" />
        {ft("consent.netzweit.haken")}
      </label>
      <p className="mb-2 mt-1 text-sm text-slate-400">{dabei ? ft("netzweit.sichtbar") : ft("consent.netzweit.ohne")}
        {!entwurf && !imKonto && stand.fed_global === true && <> {ft("netzweit.toEndItSee")}
          <Link className="underline" to="/einstellungen?tab=federation&ftab=zustimmung">{ft("netzweit.settingsFederationConsent")}</Link>.</>}</p>
      <OhnePartner stand={stand} />
      {/* eine Instanz fuer beide Zustaende, sonst klappt „Show more" beim Haken wieder zu (Jan 21.11.2026) */}
      {/* Felder erst mit Haken waehlbar, auch im Entwurf (Jan 01.12.2026: „warum … schon an/abwaehlbar obwohl ich oben … noch
          nicht angewaehlt habe?") */}
      <FreigabeBilder wahl={umfang} onWahl={umfangSetzen} gesperrt={!frei && !dabei} genau={genau}
        zwischen={felderZeigen ? <FelderWahl felder={felder} setFelder={setFelder} gesperrt={!frei && !dabei} /> : undefined} />
      <UebersetzungHinweis />
      {(fehlerVonAussen ?? fehler) && <p className="mt-2 text-sm font-semibold text-red-500">{fehlerVonAussen ?? fehler}</p>}
    </div>
  );
}

/** Volle Wahl vor der ersten Entscheidung (Einstellungen › Federation › Zustimmung, Performance-Board) — Jan 07.12.2026:
 *  erst waehlen (Haken, Stufe 1/2, Felder), dann EINMAL ausdruecklich „Zustimmen"; vorher wirkte schon der Haken sofort.
 *  Entwurf mit eigenem Zustand wie im Login-Dialog, gespeichert wird erst mit dem Knopf (nur aktiv mit Haken). */
export function NetzweitErstwahl({ stand, onGeaendert }: { stand: NetzStand; onGeaendert: () => void }) {
  const ft = useFt();
  const [ja, setJa] = useState(false);
  const [umfang, setUmfang] = useState<1 | 2>(2);
  const [felder, setFelder] = useState<NetzFelder>(FELDER_VORGABE);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  const zustimmen = async () => {
    setBusy(true); setFehler(null);
    try {
      await fedPost("/api/fed/global", { fed_global: true }, "PUT");
      await felderSpeichern(felder);
      if ((umfang === 2) !== (stand.details_netzweit === true)) await fedPost("/api/fed/details-netzweit", { an: umfang === 2 }, "PUT");
    } catch (x) {
      setFehler(fehlerAus(x, ft));
    } finally {
      setBusy(false);
      onGeaendert();
    }
  };
  return (
    <div>
      <NetzweitWahl stand={stand} onGeaendert={onGeaendert} fehlerVonAussen={fehler} frei
        entwurf={{ ja, umfang, setJa, setUmfang, felder, setFelder }} />
      {/* Netz ruht: der Server nimmt keine neuen Zustimmungen an (Hinweis steht darueber) */}
      <button onClick={zustimmen} disabled={busy || !ja || stand.performance_tor === false}
        className="mt-4 w-full rounded-xl bg-brand-500 py-2 font-semibold text-slate-950 disabled:opacity-40">
        {ft("netzweit.zustimmen")}</button>
    </div>
  );
}

/** Fehlertext fuer andere Stellen (03.12.2026: das Popup unter Einstellungen › Federation zeigte „erneut_ab:<ISO>" roh). */
export function netzFehlerText(x: unknown, ft: FtFunc): string { return fehlerAus(x, ft); }

/** Fehlertext wie in NetzweitWahl (Sperre nach Widerruf -> Uhrzeit) */
function fehlerAus(x: unknown, ft: FtFunc): string {
  const m = String((x as Error)?.message || x);
  if (m.startsWith("erneut_ab:")) {
    const ab = new Date(m.slice(10));
    return `${ft("netzweit.sperre", { z: ab.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) })} ${ft("netzweit.sperreSpeichern")}`;
  }
  return m;
}

/** Als Dialog (Login, Event-Beitritt). `onFertig(ja)` beim Schliessen mit dem dann geltenden Stand. */
export function NetzweitDialog({ titel, text, knopf, onFertig, beimSchliessen }: { titel: string; text?: string;
  knopf?: string; onFertig: (ja: boolean) => void; beimSchliessen?: (s: NetzStand) => Promise<unknown> | void }) {
  const [s, laden] = useNetzStand();
  const ft = useFt();
  const [ja, setJa] = useState<boolean | null>(null);
  const [umfang, setUmfang] = useState<1 | 2 | null>(null);
  const [felder, setFelder] = useState<NetzFelder>(FELDER_VORGABE);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  if (!s) return null;
  const jaE = ja ?? s.fed_global === true;
  const umfangE: 1 | 2 = umfang ?? (s.fed_global === true && !s.details_netzweit ? 1 : 2);
  const fertig = async () => {
    setBusy(true); setFehler(null);
    try {
      // erst jetzt speichern, und nur, was sich gegenueber dem Server-Stand aendert
      const neuDabei = jaE && s.fed_global !== true;
      if (jaE !== (s.fed_global === true)) await fedPost("/api/fed/global", { fed_global: jaE }, "PUT");
      if (neuDabei) await felderSpeichern(felder);
      if (jaE && (umfangE === 2) !== (s.details_netzweit === true)) await fedPost("/api/fed/details-netzweit", { an: umfangE === 2 }, "PUT");
      const neu = { ...s, fed_global: jaE ? true : (s.fed_global === null && !jaE ? null : false) } as NetzStand;
      await beimSchliessen?.(neu);
      onFertig(jaE);
    } catch (x) {
      setFehler(fehlerAus(x, ft)); laden();
    } finally { setBusy(false); }
  };
  return createPortal(
    <div className="fixed inset-0 z-[2000] flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true">
      <div className="max-h-[94vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-5 text-slate-100 shadow-xl">
        <h2 className="text-lg font-bold">{titel}</h2>
        {text && <p className="mb-3 mt-1 text-sm text-slate-300">{text}</p>}
        <NetzweitWahl stand={s} onGeaendert={laden} fehlerVonAussen={fehler}
          entwurf={{ ja: jaE, umfang: umfangE, setJa: (v) => setJa(v), setUmfang: (n) => setUmfang(n), felder, setFelder }} />
        <p className="mt-3 text-xs text-slate-400">{ft("netzweit.jederzeit")}</p>
        {/* Jan 01.12.2026: statt „Fertig" grau „Jetzt nicht, vielleicht später"; erst mit Haken farbig „Zustimmen" — und
            zurueck, wenn der Haken wieder weg ist. `knopf` nur noch, wenn ein Aufrufer ausdruecklich einen festen Text will. */}
        <button onClick={fertig} disabled={busy}
          className={`mt-4 w-full rounded-xl py-2 font-semibold disabled:opacity-50 ${jaE
            ? "bg-brand-500 text-slate-950"
            : "border border-slate-600 bg-slate-800 text-slate-300 hover:bg-slate-700"}`}>
          {knopf ?? (jaE ? ft("netzweit.zustimmen") : ft("netzweit.spaeter"))}</button>
      </div>
    </div>, document.body);
}

/** Nach der ersten Entscheidung (Jan 01.12.2026: „das aendern der consent-einstellung sollte auch nur unter account
 *  moeglich sein, wenn man das einmal eingestellt hat ist das ausreichend"): nur noch eine Zeile mit dem Stand und dem
 *  Weg zu Einstellungen › Federation (bis 01.12.2026 Konto). Die volle Wahl (NetzweitWahl) steht nur dort und beim allerersten Mal (fed_global null). */
export function NetzweitKurz({ stand }: { stand: NetzStand }) {
  const ft = useFt();
  const stand_txt = stand.fed_global === true
    ? (stand.details_netzweit ? ft("netzweit.kurzStufe2") : ft("netzweit.kurzStufe1"))
    : ft("netzweit.youDontTakePartIn");
  return (
    <p className="text-sm text-slate-300">{stand_txt} {ft("netzweit.changeItUnder")}
      <Link className="underline" to="/einstellungen?tab=federation&ftab=zustimmung">{ft("netzweit.settingsFederationConsent")}</Link>.</p>
  );
}
