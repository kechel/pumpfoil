// Federation: Einstellungen des Fahrers (/federation/einstellungen).
// Seit 01.12.2026 nur: nicht teilnehmen / Stufe 1 / Stufe 2 (netzweit) + Netz-Privatsphaere. Keine Wahl je Partner mehr
// (Stufe 3/4 sind Auftragsverarbeitung zwischen Betreibern, keine Fahrer-Wahl; Stufe 5 legt der Betreiber fest).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, Spinner } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { useFedTexte } from "./transparenz";
import { linkUrl } from "./Markdown";

// Fahrer-Texte: einstellungen.* im Federation-Woerterbuch (i18n/<sprache>.ts), alle App-Sprachen (06.12.2026)
import { NetzweitErstwahl, useNetzStand } from "./NetzweitWahl";
import { NetzweitKonto } from "./FedNetzweitBeenden";
import { Dialog } from "./FedPartnerBearbeiten";
import FedMesh from "./FedMesh";
import FedMeineDaten from "./FedMeineDaten";
import FedSchaufenster from "./FedSchaufenster";
import FedStufen from "./FedStufen";
import { Reiterleiste, useReiter } from "../components/Reiter";
import { FtFett, useFt, useFedLocale, type FtFunc } from "./i18n";

// Verteiler (20.11.2026): Gast eines anderen Knotens — Uhr/Konten hier koppeln, Aufnahmen an die Heimat weiterleiten.
function WeiterleitungSchalter() {
  const [s, setS] = useState<{ verteiler: boolean; gast: boolean; heimat: string | null; weiterleitung: boolean } | null>(null);
  const ft = useFt();
  const { WEITERLEITUNG_TEXT } = useFedTexte();
  useEffect(() => { fedGet<NonNullable<typeof s>>("/api/fed/weiterleitung").then(setS).catch(() => {}); }, []);
  if (!s || !s.gast || !s.verteiler) return null;
  const setzen = (an: boolean) => {
    if (an && !window.confirm(`${ft("einstellungen.weiterFrage", { h: s.heimat ?? "" })}\n\n${WEITERLEITUNG_TEXT}`)) return;
    fedPost<{ weiterleitung: boolean }>("/api/fed/weiterleitung", { an }, "PUT").then((r) => setS({ ...s, weiterleitung: r.weiterleitung })).catch(() => {});
  };
  return (
    <div className="mb-4 rounded-lg border border-slate-700 p-3">
      <label className="flex items-center gap-2 font-semibold">
        <input type="checkbox" checked={s.weiterleitung} onChange={(e) => setzen(e.target.checked)} className="accent-brand-500" />
        {ft("einstellungen.weiterHaken", { h: s.heimat ?? "" })}
      </label>
      <p className="mt-1 text-sm text-slate-400">{WEITERLEITUNG_TEXT}</p>
    </div>
  );
}

// Ein Haken fuer alles, was netzweit zaehlt (Jan 21.11.2026) — dieselbe Ansicht wie beim Login (NetzweitWahl.tsx).
function NetzweitSchalter() {
  const [s, laden] = useNetzStand();
  if (!s) return null;
  if (s.gast) return null;
  // Einmal entschieden (Ja oder Nein): zusammengeklappt — Stand, „Bearbeiten" (Popup) und „Beenden" mit den Folgen
  // (Jan 01.12.2026: „so zusamengeklappt koennen wir das von account doch wieder auf die settings / federation seite verschieben")
  return <div className="mb-4 rounded-lg border border-slate-700 p-3">
    {s.fed_global === null ? <NetzweitErstwahl stand={s} onGeaendert={laden} /> : <NetzweitKonto oben />}</div>;
}

type P = { instanz: string; basis_url: string; stufe: number; stufe_max: number };

type Antwort = { instanz: string; gast: { heimat: string; heimat_url: string } | null; partner: P[] };

/** Netz ruht (Jan 22.12.2026: „bekommt einen info-kasten … link auf den nerd 10 artikel, von mir aus deaktivieren wir das
 *  ganze / opacity"): solange der Server das Performance-Board ohne Zustimmung oeffnet (FED_PERFORMANCE_TOR=0). */
function RuhtHinweis({ dabei }: { dabei: boolean }) {
  const ft = useFt();
  return (
    <Card className="border-amber-500/40 p-4">
      <h2 className="text-base font-bold text-slate-100">{ft("ruht.titel")}</h2>
      <p className="mt-1 text-sm text-slate-300">{ft("ruht.text")}</p>
      {dabei && <p className="mt-2 text-sm text-slate-300">{ft("ruht.dabei")}</p>}
      <Link to="/nerd-analysen-10" className="mt-2 inline-block text-sm font-semibold text-brand-600 underline dark:text-brand-300">{ft("ruht.link")}</Link>
    </Card>
  );
}

export default function FedEinstellungen() {
  const ft = useFt();
  const [netz] = useNetzStand();
  const [d, setD] = useState<Antwort | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  // Reiter (Jan 01.12.2026: „die settings / federation seite wird auch schon zu lang, mach da auch mal tabs fuer die einzelnen
  // abschnitte") — eigener Adress-Parameter, weil die Einstellungen selbst `tab` belegen.
  const [ftab, setFtab] = useReiter("federation", ["netz", "plattformen", "zustimmung", "daten", "privat", "verlauf", "stufen"], "netz", { param: "ftab" });
  const laden = () => fedGet<Antwort>("/api/fed/freigaben").then(setD).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  if (fehler) return <Card className="p-6"><p className="font-semibold text-red-500">{fehler}</p></Card>;
  if (!d) return <Spinner />;
  if (d.gast) return <Card className="p-6"><WeiterleitungSchalter /><p className="font-semibold">{ft("fed.gast", { heimat: d.gast.heimat })}</p>
    <a className="underline" href={linkUrl(`${d.gast.heimat_url}/federation/einstellungen`)}>{d.gast.heimat} ↗</a></Card>;
  const reiter = [
    { id: "netz", label: ft("einstellungen.reiter.netz") }, { id: "plattformen", label: ft("einstellungen.reiter.plattformen") },
    { id: "zustimmung", label: ft("einstellungen.reiter.zustimmung") }, { id: "daten", label: ft("einstellungen.reiter.daten") }, { id: "privat", label: ft("einstellungen.reiter.privat") },
    { id: "verlauf", label: ft("einstellungen.reiter.verlauf") },
    { id: "stufen", label: ft("einstellungen.reiter.stufen") },
  ];
  const tab = ftab;     // alte Links auf ?ftab=server landen im ersten Reiter (useReiter kennt „server" nicht mehr)
  const ruht = netz?.performance_tor === false;
  // Wer schon Ja gesagt hat, muss weiter aendern und beenden koennen — nur fuer die anderen ist der Inhalt gesperrt.
  const dabei = netz?.fed_global === true;
  return (
    <div className="space-y-4">
    {ruht && <RuhtHinweis dabei={dabei} />}
    <Reiterleiste reiter={reiter} aktiv={tab} onWahl={setFtab} stufe={2} />
    {/* Jan 01.12.2026: „diese anzeige … fuer jeden user in settings / federation als erstes anzeigen" — erster Reiter */}
    <div className={ruht ? "space-y-4 opacity-60" : "space-y-4"} inert={ruht && !dabei}>
    {tab === "netz" && <FedMesh schlicht />}
    {tab === "plattformen" && <FedSchaufenster />}
    {tab === "zustimmung" && <Card className="p-4">
      <NetzweitSchalter />
      {/* Unter 16: nichts verlaesst den Server (AUFTRAG-5 E5). */}
      <JungHinweis />
      {/* AUFTRAG-3 L7 (Befund 16): Ausweich-Uploads — Fahrer erfahren, wo ihre Aufnahmen voruebergehend liegen koennen */}
      <p className="rounded-lg border border-slate-700 p-2 text-sm text-slate-300">
        <FtFett text={ft("einstellungen.ausfall")} />
      </p>
    </Card>}
    {/* Review C 11 (02.12.2026): je verbundenem Server, was von mir dort liegt und „zuletzt uebertragen" */}
    {tab === "daten" && <Card className="p-4"><FedMeineDaten /></Card>}
    {/* AUFTRAG-5 E7: Netz-Privatsphaere — Spalte „im Netz" neben „auf diesem Server" */}
    {tab === "privat" && <Card className="p-4"><NetzPrivat /></Card>}
    {/* AUFTRAG-4 R5: eigene Zustimmungen mit Zeit und Textfassung */}
    {tab === "verlauf" && <Card className="p-4"><MeineZustimmungen /></Card>}
    {/* 01.12.2026 (Jan): Reiter „Einzelne Server" entfernt — Stufe 3 (Backup) und 4 (Spiegel) sind keine Fahrer-Wahl
        mehr („das ist Auftragsverarbeitung und geht getrennt oder nur innerhalb desselben Betreibers"). Fahrer waehlen nur
        nicht teilnehmen / Stufe 1 / Stufe 2 (netzweit) und die Netz-Privatsphaere. */}
    {/* Dieselbe Erklaerung wie Admin › Federation › Partner (eine Komponente, Jan 11.11.2026) */}
    {tab === "stufen" && <FedStufen />}
    </div>
    </div>
  );
}


type Einw = { art: string; wert: string; zeit: string | null; textfassung: string; weg: string; details: Record<string, unknown> | null };

function artText(a: string, ft: FtFunc): string {
  const [f, ...r] = a.split(":");
  if (f === "netzweit") return ft("einstellungen.art.netzweit");
  if (f === "details_netzweit") return ft("einstellungen.art.details");
  if (f === "stufe") return ft("einstellungen.art.stufe", { z: r.join(":") });
  if (f === "live") return ft("einstellungen.art.live", { f: r[1] ?? "", z: r[0] ?? "" });
  if (f === "event") return ft("einstellungen.art.event", { e: r[1] ?? "", g: r[0] ?? "" });
  if (f === "team") return ft("einstellungen.art.team", { t: r[0] ?? "" });
  return a;
}

/** AUFTRAG-4 R5: was der Fahrer wann in welcher Textfassung zugestimmt oder widerrufen hat (nur anhaengend gespeichert). */
function MeineZustimmungen() {
  const [d, setD] = useState<{ stand: Einw[]; verlauf: Einw[] } | null>(null);
  const ft = useFt();
  const locale = useFedLocale();
  useEffect(() => { fedGet<{ stand: Einw[]; verlauf: Einw[] }>("/api/fed/einwilligungen").then(setD).catch(() => setD(null)); }, []);
  if (!d) return null;
  const zeit = (z: string | null) => (z ? new Date(z).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" }) : "");
  const det = (x: Einw) => (x.details && typeof x.details.stufe === "number" ? ` · ${ft("einstellungen.stufeKurz")} ${x.details.stufe}` : "");
  return (
    <details className="mb-4 rounded-lg border border-slate-700 p-2 text-sm text-slate-300">
      <summary className="cursor-pointer font-semibold">{ft("einstellungen.meine", { n: d.stand.length })}</summary>
      {d.stand.length === 0 ? <p className="mt-2">{ft("einstellungen.keine")}</p> : (
        <ul className="mt-2 list-disc space-y-1 pl-5">{d.stand.map((x) => (
          <li key={x.art}>{artText(x.art, ft)}{det(x)} — {ft("einstellungen.seit")} {zeit(x.zeit)} <span className="text-slate-500">({ft("einstellungen.fassung")} {x.textfassung})</span></li>))}</ul>)}
      <p className="mt-3 font-semibold">{ft("einstellungen.verlauf")}</p>
      <ul className="mt-1 space-y-0.5 text-xs">{d.verlauf.map((x, i) => (
        <li key={i}>{zeit(x.zeit)} · {artText(x.art, ft)}{det(x)} · <b>{x.wert}</b> · {ft("einstellungen.fassungKurz")} {x.textfassung}{x.weg === "bestand" ? ft("einstellungen.bestand") : x.weg === "umstellung" ? ft("einstellungen.umstellung") : ""}</li>))}</ul>
      <p className="mt-2 text-xs text-slate-500">{ft("einstellungen.anhaengen")}</p>
    </details>
  );
}


/** AUFTRAG-5 E5: Hinweis fuer unter 16 — nichts verlaesst den Server (der Widerspruch vom 14.11. ist seit 21.11.2026 durch den Ja-Haken ersetzt). */
function JungHinweis() {
  const [w, setW] = useState<{ jung?: boolean } | null>(null);
  const ft = useFt();
  useEffect(() => { fedGet<{ jung?: boolean }>("/api/fed/global").then(setW).catch(() => setW(null)); }, []);
  if (!w?.jung) return null;
  return <p className="mb-4 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2 text-sm text-slate-200">
    {ft("einstellungen.jung")}</p>;
}


/** AUFTRAG-5 E7 (Jan 14.11.2026): was im Netz zu sehen ist, getrennt von „auf diesem Server“ — Vorgabe streng.
 *  01.12.2026 (Jan: „diese einstellungen nur anzeigen und ein edit-button zum aendern im popup und erst uebernehmen nach
 *  speichern, nicht bei abbrechen"): Tabelle nur Anzeige, Haken im Popup, ein PUT beim Speichern. */
function NetzPrivat() {
  const [n, setN] = useState<Record<string, boolean> | null>(null);
  const [kn, setKn] = useState<Record<string, boolean>>({});
  const [entwurf, setEntwurf] = useState<Record<string, boolean> | null>(null);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  const ft = useFt();
  const { NETZ_FELDER_TEXT } = useFedTexte();
  type Antwort = Record<string, boolean> & { knoten?: Record<string, boolean> };
  const uebernehmen = (r: Antwort) => { const { knoten, ...rest } = r; setKn(knoten ?? {}); setN(rest); };
  useEffect(() => { fedGet<Antwort>("/api/fed/netz-privat").then(uebernehmen).catch(() => setN(null)); }, []);
  // Bild der Fahrt im Netz (03.12.2026, formbild.py): einmalig je Fahrer, ohne eigene Wahl die Vorgabe des Servers
  const [fb, setFb] = useState<{ an: boolean; eigen: boolean | null; vorgabe: boolean } | null>(null);
  const [fbEntwurf, setFbEntwurf] = useState<boolean | null>(null);
  useEffect(() => { fedGet<{ an: boolean; eigen: boolean | null; vorgabe: boolean }>("/api/fed/fahrtbild").then(setFb).catch(() => setFb(null)); }, []);
  const fbText = (an: boolean) => (an ? ft("einstellungen.fahrtbildAn") : ft("einstellungen.fahrtbildAus"));
  // Knoten-Sperre (Admin › Federation › Datenschutz, 01.12.2026): sichtbar, aber nicht aenderbar
  const frei = (feld: string) => kn[feld] !== false;
  if (!n) return null;
  const geaendert = !!entwurf && (NETZ_FELDER_TEXT.some((f) => !!entwurf[f.feld] !== !!n[f.feld])
    || (fb != null && fbEntwurf != null && fbEntwurf !== fb.an));
  const speichern = () => {
    if (!entwurf) return;
    const body: Record<string, boolean> = {};
    for (const f of NETZ_FELDER_TEXT) body[f.feld] = !!entwurf[f.feld];
    setBusy(true); setFehler(null);
    const fbNeu = fb != null && fbEntwurf != null && fbEntwurf !== fb.an
      ? fedPost<{ an: boolean; eigen: boolean | null; vorgabe: boolean }>("/api/fed/fahrtbild", { an: fbEntwurf }, "PUT").then(setFb)
      : Promise.resolve();
    Promise.all([fedPost<Antwort>("/api/fed/netz-privat", body, "PUT"), fbNeu])
      .then(([r]) => { uebernehmen(r); setEntwurf(null); })
      .catch((x) => setFehler(String(x.message))).finally(() => setBusy(false));
  };
  const zeile = (f: (typeof NETZ_FELDER_TEXT)[number], an: boolean) =>
    !frei(f.feld) ? `${f.netzAus} — ${ft("einstellungen.knotenSperrt")}` : an ? (f.netzAn ?? ft("einstellungen.gezeigt")) : f.netzAus;
  return (
    <div className="mb-4 rounded-lg border border-slate-700 p-2 text-sm text-slate-300">
      <div className="mb-1 flex items-center justify-between gap-2">
        <p className="font-semibold">{ft("einstellungen.privTitel")}</p>
        <button className="rounded-lg border border-slate-600 px-3 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-800"
          onClick={() => { setFehler(null); setEntwurf({ ...n }); setFbEntwurf(fb?.an ?? null); }}>{ft("einstellungen.bearbeiten")}</button>
      </div>
      <table className="w-full text-left text-xs sm:text-sm">
        <thead><tr className="text-slate-400"><th className="pr-2 font-normal"></th><th className="pr-2 font-normal">{ft("einstellungen.privHier")}</th><th className="font-normal">{ft("einstellungen.privNetz")}</th></tr></thead>
        <tbody>{NETZ_FELDER_TEXT.map((f) => (
          <tr key={f.feld} className="border-t border-slate-800 align-top">
            <td className="py-1 pr-2 font-semibold">{f.was}</td>
            <td className="py-1 pr-2">{f.lokal}</td>
            <td className={`py-1 ${n[f.feld] && frei(f.feld) ? "font-semibold text-slate-100" : ""}`}>{zeile(f, !!n[f.feld])}</td>
          </tr>))}
          {fb && (
            <tr className="border-t border-slate-800 align-top">
              <td className="py-1 pr-2 font-semibold">{ft("einstellungen.pictureOfTheRide")}</td>
              <td className="py-1 pr-2">{ft("einstellungen.mapWithTrack")}</td>
              <td className={`py-1 ${fb.an ? "font-semibold text-slate-100" : ""}`}>{fbText(fb.an)}{fb.eigen === null
                ? (ft("einstellungen.thisServerSDefault")) : ""}</td>
            </tr>)}</tbody>
      </table>
      <p className="mt-1 text-xs text-slate-500">{ft("einstellungen.privHinweis")}</p>
      {entwurf && (
        <Dialog onClose={() => setEntwurf(null)}>
          <h3 className="mb-3 text-base font-bold text-slate-100">{ft("einstellungen.privTitel")}</h3>
          <div className="space-y-2 text-sm text-slate-200">
            {NETZ_FELDER_TEXT.map((f) => (
              <label key={f.feld} className={`flex items-start gap-2 border-t border-slate-800 pt-2 ${frei(f.feld) ? "" : "opacity-60"}`}>
                <input type="checkbox" className="mt-1" checked={frei(f.feld) && !!entwurf[f.feld]} disabled={!frei(f.feld)}
                  onChange={(x) => setEntwurf({ ...entwurf, [f.feld]: x.target.checked })} />
                <span><b>{f.was}</b><br /><span className="text-slate-400">{ft("einstellungen.privNetz")}: {zeile(f, !!entwurf[f.feld])}</span></span>
              </label>))}
            {fb && fbEntwurf != null && (
              <label className="flex items-start gap-2 border-t border-slate-800 pt-2">
                <input type="checkbox" className="mt-1" checked={fbEntwurf} onChange={(x) => setFbEntwurf(x.target.checked)} />
                <span><b>{ft("einstellungen.pictureOfTheRide")}</b><br /><span className="text-slate-400">{ft("einstellungen.privNetz")}: {fbText(fbEntwurf)}</span></span>
              </label>)}
            <p className="text-xs text-slate-400">{ft("einstellungen.privHinweis")}</p>
            {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
            <div className="flex flex-wrap justify-end gap-2 pt-1">
              <button className="text-sm underline" onClick={() => setEntwurf(null)}>{ft("einstellungen.abbrechen")}</button>
              <button className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50"
                disabled={busy || !geaendert} onClick={speichern}>{ft("einstellungen.speichern")}</button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}
