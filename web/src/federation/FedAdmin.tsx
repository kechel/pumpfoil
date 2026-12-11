// Federation: Verwaltung /federation/admin — eigener Hauptpunkt im Menue (unter Admin), alle Einstellbereiche
// als Reiter (?tab=): Uebersicht, Partner, Antraege, Auftritt. Bewusst NICHT im Admin-Bereich (Jan, 11.11.2026).
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Reiterleiste, useReiter } from "../components/Reiter";
import FedEinrichtung, { GastAnmeldung } from "./FedEinrichtung";
import FedAuftritt from "./FedAuftritt";
import FedStufen from "./FedStufen";
import FedKnotenPrivat from "./FedKnotenPrivat";
import FedMesh from "./FedMesh";
import { FedBruecke, FedEinwilligung, FedEventAblauf } from "./FedSchaubilder";
import FedVorschau from "./FedVorschau";
import { Card, Button, Spinner } from "../components/ui";
import { fedGet, fedPost, fehlerText } from "./fed";
import { useAdminBestaetigung, useFedDe } from "./transparenz";
import FedAntraege from "./FedAntraege";
import { PartnerBearbeiten, PartnerWerte } from "./FedPartnerBearbeiten";
import FedRest from "./FedRest";
import FedKiBoard from "./FedKiBoard";
import FedAuswertungReiter from "./FedAuswertung";
import { getToken } from "../lib/api";
import { useT } from "../i18n";
import { useFt } from "./i18n";

const ABSAGE: Record<string, string> = { entfernt: "hat uns aus seiner Partnerliste genommen", blockiert: "blockiert unsere Daten", sperrliste: "führt uns auf der Sperrliste", kein_partner: "führt uns nicht als Partner" };
const ABSAGE_EN: Record<string, string> = { entfernt: "removed us from its partner list", blockiert: "blocks our data", sperrliste: "has us on its block list", kein_partner: "does not list us as a partner" };
type Partner = { avv_am?: string | null; avv_fassung?: string | null; avv_ok?: boolean; absage?: string | null; absage_at?: string | null; instanz: string; basis_url: string; abruf_url: string | null; aktiv: boolean; stufe_max: number; stufe_gegen?: number | null; nur_relay?: boolean; eigener_betreiber: boolean; interaktionen: boolean; gast_anmeldung?: boolean | null;
  vertritt?: string | null; ueber_zwilling?: string | null; gesperrt_liste?: string | null;
  zwilling_wartet?: string | null; zwilling_wirkung?: Record<string, number> | null;
  cursor: number; letzter_abgleich: string | null; fehler: string | null; fremde_sessions: number; fremde_nutzer: number;
  auswertung?: string | null; auswertung_gleich?: boolean | null };
type Status = { instanz: string; basis_url: string; schluessel: string; log_bis: number; partner: Partner[] };

function zwillingWirkung(w?: Record<string, number> | null, de = true): string {
  const t = Object.entries(w ?? {}).filter(([, n]) => n > 0).map(([s, n]) => de ? `${n} × Stufe ${s}` : `${n} × level ${s}`);
  if (!de) return t.length ? `currently ${t.join(", ")}` : "currently no sharing above level 1";
  return t.length ? `derzeit ${t.join(", ")}` : "derzeit keine Freigaben über Stufe 1";
}

async function patch(instanz: string, body: object) {
  const r = await fetch(`/api/fed/partner/${encodeURIComponent(instanz)}`, { method: "PATCH",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
}

// [id, Deutsch, Englisch]
const REITER = [["uebersicht", "Übersicht", "Overview"], ["partner", "Partner", "Partners"], ["netz", "Netz", "Network"], ["node", "Node", "Node"], ["auswertung", "Auswertung", "Analysis"], ["board", "KI-Board", "AI board"], ["log", "Log", "Log"], ["hilfe", "Hilfe", "Help"]] as const;
// 03.12.2026 (Jan): Anträge unter Partner (ohne zweite Reiterzeile), Auftritt/Globale Events/Datenschutz unter Einrichtung,
// Kontoloeschungen + Partner-Aenderungslog im Reiter „Log". Alte Adressen -> neuer Ort:
// 03.12.2026 (Jan: „trenne mal aussehen von inhalten und node/fed-sachen"): Einrichtung aufgeteilt in Netz (was der Knoten
// mit dem Netz austauscht), Website (was Besucher hier sehen) und Server (Technik). Alte Adressen -> neuer Ort:
function altZiel(t: string, te: string): [string, string | null] | null {
  // 03.12.2026 (spaeter): Website + Server + REST zusammen unter „Node"
  if (t === "antraege") return ["partner", null];
  if (t === "auftritt") return ["node", "design"];
  if (t === "rest") return ["node", "rest"];
  if (t === "server") return ["node", "server"];
  if (t === "website") return ["node", te || null];
  if (t === "netz" && te === "rest") return ["node", "rest"];
  const teil: Record<string, [string, string | null]> = { knoten: ["node", "server"], auftritt: ["node", "design"], rest: ["node", "rest"],
    events: ["netz", "events"], datenschutz: ["netz", "daten"] };
  if (t === "einrichtung") return teil[te] ?? ["node", "server"];
  const hilfe = ["stufen", "vorschau", "einwilligung", "eventablauf", "bruecke"];
  if (t === "partner" && (te === "events" || te === "datenschutz")) return teil[te];
  if (t === "partner" && hilfe.includes(te)) return ["hilfe", te];
  return null;
}
type Reiter = (typeof REITER)[number][0];

// Zweite Reiterzeile unter „Partner" (Jan 11.11.2026): je Abschnitt ein Reiter statt einer langen Seite.
// 03.12.2026 (Jan): die erklaerenden Unterreiter (vorher unter Partner) als eigener Reiter „Hilfe" auf der ersten Ebene.
const HILFE = [["stufen", "Stufen", "Levels"], ["vorschau", "Vorschau", "Preview"], ["einwilligung", "Einwilligung", "Consent"], ["eventablauf", "Event-Ablauf", "Event flow"], ["bruecke", "REST-Brücke", "REST bridge"]] as const;
function FedHilfe() {
  const de = useFedDe();
  const [teil, setTeil] = useReiter("fedadmin-hilfe", HILFE.map(([k]) => k), "stufen", { param: "teil" });
  return (
    <div className="space-y-4">
      <Reiterleiste reiter={HILFE.map(([id, label, en]) => ({ id, label: de ? label : en }))} aktiv={teil} onWahl={setTeil} stufe={2} />
      {teil === "stufen" && <FedStufen />}
      {teil === "vorschau" && <FedVorschau />}
      {teil === "einwilligung" && <FedEinwilligung />}
      {teil === "eventablauf" && <FedEventAblauf />}
      {teil === "bruecke" && <FedBruecke />}
    </div>
  );
}
const NETZ = [["zugang", "Zugang", "Access"], ["daten", "Daten & Datenschutz", "Data & privacy"], ["events", "Events", "Events"], ["auftritt", "Auftritt im Netz", "Presence"]] as const;
function FedNetz() {
  const de = useFedDe();
  const [teil, setTeil] = useReiter("fedadmin-netz", NETZ.map(([k]) => k), "zugang", { param: "teil" });
  return (
    <div className="space-y-4">
      <Reiterleiste reiter={NETZ.map(([id, label, en]) => ({ id, label: de ? label : en }))} aktiv={teil} onWahl={setTeil} stufe={2} />
      {teil === "zugang" && <GastAnmeldung />}
      {teil === "daten" && <><FedKnotenPrivat /><Sportarten /><RelayNetz /></>}
      {teil === "events" && <><EventRecht /><PartnerEvents /></>}
      {teil === "auftritt" && <FedAuftritt teile={["plattform", "manifest"]} />}
    </div>
  );
}
const WEBSITE = [["design", "Design", "Design"], ["inhalte", "Inhalte", "Content"], ["betreiber", "Betreiber & Impressum", "Operator & imprint"], ["server", "Server", "Server"], ["rest", "REST", "REST"]] as const;
function FedWebsite() {
  const de = useFedDe();
  const [teil, setTeil] = useReiter("fedadmin-node", WEBSITE.map(([k]) => k), "design", { param: "teil" });
  return (
    <div className="space-y-4">
      <Reiterleiste reiter={WEBSITE.map(([id, label, en]) => ({ id, label: de ? label : en }))} aktiv={teil} onWahl={setTeil} stufe={2} />
      {teil === "design" && <FedAuftritt teile={["design"]} />}
      {teil === "inhalte" && <FedAuftritt teile={["seiten", "schalter"]} />}
      {teil === "betreiber" && <FedAuftritt teile={["betreiber"]} />}
      {teil === "server" && <FedEinrichtung />}
      {teil === "rest" && <FedRest />}
    </div>
  );
}
/** Loeschmarken je Art (11.12.2026, vorher nur Kontoloeschungen) — Bezeichnung fuer die Anzeige. */
const LOESCH_ART: Record<string, [string, string]> = {
  loeschung_session: ["Sessions", "sessions"], loeschung_details: ["Session-Details (Stufe 2)", "session details (level 2)"],
  loeschung_konto: ["Konten", "accounts"], loeschung_nutzer: ["Fahrer-Einträge", "rider entries"],
  loeschung_name: ["Namen", "names"], loeschung_spot: ["Spots", "spots"], loeschung_spotnotiz: ["Spot-Notizen", "spot notes"],
  loeschung_team: ["Teams", "teams"], loeschung_team_mitglied: ["Team-Mitgliedschaften", "team memberships"],
  loeschung_teilnahme: ["Event-Teilnahmen", "event entries"], loeschung_event_session: ["Event-Sessions", "event sessions"],
  loeschung_event_nutzer: ["Event-Fahrer", "event riders"], loeschung_kommentar: ["Kommentare", "comments"],
  loeschung_kommentar_in: ["Kommentare", "comments"], loeschung_like_in: ["Likes", "likes"],
  loeschung_meldung_in: ["Meldungen", "reports"], loeschung_plattform: ["Plattform-Angaben", "platform details"],
  loeschung_ki_nachricht: ["KI-Board-Nachrichten", "AI board messages"], loeschung_alles: ["alles eines Partners", "everything of a partner"],
};
const artText = (art: string, de: boolean) => (LOESCH_ART[art] ?? [art.replace("loeschung_", ""), art.replace("loeschung_", "")])[de ? 0 : 1];
const zeit = (s: string | null | undefined) => (s ? new Date(s).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" }) : "");

/** Log: Loeschmarken (ausgegeben + empfangen) und Aenderungslog der Partner-Einstellungen. Ohne Personenbezug —
 * nur Art, Anzahl, Zeit und Partner (fed_loesch_beleg / fed_quittung / fed_loesch_eingang, 11.12.2026). */
function FedLog() {
  const de = useFedDe();
  const [st, setSt] = useState<Status | null>(null);
  useEffect(() => { fedGet<Status>("/api/fed/status").then(setSt).catch(() => {}); }, []);
  type Gruppe = { at: string; art: string; widerruf: boolean; n: number; log_von: number; log_bis: number;
    partner: Record<string, { offen: number; quittiert: string | null; vor_protokoll: number }> };
  const loe = ((st as any)?.loeschungen ?? []) as Gruppe[];
  const ein = ((st as any)?.loesch_eingang ?? []) as { at: string; instanz: string; weg: string; art: string; n: number }[];
  return (
    <div className="space-y-4">
      <Card className="p-4">
        <h3 className="font-semibold">{de ? "Ausgegebene Löschmarken — bei den Partnern angekommen?" : "Deletion markers sent — received by the partners?"}</h3>
        <p className="text-xs text-slate-400">{de ? "Jede Löschung, die an Partner geht (Sessions, Details, Konten, Kommentare, Teams …). Ein Partner bestätigt mit seinem nächsten Abruf alles bis dahin; die Uhrzeit dieser Quittung steht dabei. Festgehalten werden nur Art, Anzahl, Log-Nummern und Zeiten — keine Kennungen. Lückenlos seit 11.12.2026; davor nur Kontolöschungen."
          : "Every deletion that goes to partners (sessions, details, accounts, comments, teams …). A partner confirms everything up to then with its next fetch; the time of that receipt is shown. Only type, count, log numbers and times are kept — no identifiers. Complete since 11 Dec 2026; before that only account deletions."}</p>
        {!st ? <Spinner /> : loe.length === 0 ? <p className="mt-1 text-sm text-slate-400">{de ? "Keine." : "None."}</p> : (
          <ul className="mt-2 space-y-1 text-sm">
            {loe.map((g) => (
              <li key={g.log_von}>
                <span className="text-slate-400">{zeit(g.at)}</span>{" "}
                <span className="font-medium">{g.n} × {artText(g.art, de)}</span>
                {g.art === "loeschung_konto" && <span className="text-slate-400"> {g.widerruf ? (de ? "(Widerruf / kein Ja, Konto besteht)" : "(withdrawal / no consent, account exists)") : (de ? "(gelöscht)" : "(deleted)")}</span>}
                <span className="ml-1 text-xs text-slate-500">#{g.log_von === g.log_bis ? g.log_von : `${g.log_von}–${g.log_bis}`}</span>
                {Object.entries(g.partner).map(([inst, e]) => (
                  <span key={inst} className={`ml-2 rounded px-1.5 text-xs ${!e.offen ? "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300" : "bg-amber-500/20 text-amber-700 dark:text-amber-300"}`}>
                    {inst}: {e.offen ? (de ? `${e.offen} offen` : `${e.offen} pending`)
                      : e.quittiert ? (de ? `quittiert ${zeit(e.quittiert)}` : `confirmed ${zeit(e.quittiert)}`)
                      : (de ? "angekommen" : "received")}
                  </span>
                ))}
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card className="p-4">
        <h3 className="font-semibold">{de ? "Empfangene Löschmarken — hier umgesetzt" : "Deletion markers received — applied here"}</h3>
        <p className="text-xs text-slate-400">{de ? "Löschungen, die Partner (direkt oder über das Relay) geschickt haben, je Abruf zusammengefasst. Nur Herkunft, Art, Anzahl und Zeit. Seit 11.12.2026."
          : "Deletions sent by partners (directly or via relay), grouped per fetch. Only origin, type, count and time. Since 11 Dec 2026."}</p>
        {!st ? <Spinner /> : ein.length === 0 ? <p className="mt-1 text-sm text-slate-400">{de ? "Keine." : "None."}</p> : (
          <ul className="mt-2 space-y-1 text-sm">
            {ein.map((g, i) => (
              <li key={i}>
                <span className="text-slate-400">{zeit(g.at)}</span>{" "}
                <span className="font-medium">{g.n} × {artText(g.art, de)}</span>{" "}
                <span className="text-slate-400">{de ? "von" : "from"} {g.instanz}{g.weg === "relay" ? (de ? " (über Relay)" : " (via relay)") : ""}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <PartnerLog offen />
    </div>
  );
}

export default function FedAdmin() {
  const [tabRoh] = useReiter("fedadmin", REITER.map(([k]) => k), "uebersicht");
  const tab = tabRoh as Reiter;
  const de = useFedDe();
  const [adresse, setAdresse] = useSearchParams();
  useEffect(() => {
    const t = adresse.get("tab") ?? "", te = adresse.get("teil") ?? "";
    const ziel = altZiel(t, te);
    if (!ziel) return;
    setAdresse((alt) => { const n = new URLSearchParams(alt); n.set("tab", ziel[0]); if (ziel[1]) n.set("teil", ziel[1]); else n.delete("teil"); return n; }, { replace: true });
  }, [adresse, setAdresse]);
  return (
    <div className="space-y-4">
      <div>
        <h1 className="mb-3 text-2xl font-bold">Federation</h1>
        <Reiterleiste reiter={REITER.map(([id, label, en]) => ({ id, label: de ? label : en }))} aktiv={tab} onWahl={(id) => setAdresse((alt) => { const n = new URLSearchParams(alt); n.set("tab", id); n.delete("teil"); return n; }, { replace: true })}
          unter={tab === "netz" || tab === "node" || tab === "hilfe"} />
      </div>
      {tab === "auswertung" ? <FedAuswertungReiter gemeinsam={<GemeinsameAuswertung de={de} />} /> : tab === "netz" ? <FedNetz /> : tab === "node" ? <FedWebsite /> : tab === "board" ? <FedKiBoard /> : tab === "log" ? <FedLog /> : tab === "hilfe" ? <FedHilfe /> : <Verwaltung tab={tab} />}
    </div>
  );
}

function Verwaltung({ tab }: { tab: "uebersicht" | "partner" }) {
  const [st, setSt] = useState<Status | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [neu, setNeu] = useState({ basis_url: "", abruf_url: "", schluessel: "" });
  const [vorschau, setVorschau] = useState<{ instanz: string; schluessel: string } | null>(null);
  const [meldung, setMeldung] = useState<string | null>(null);
  const [bearbeiten, setBearbeiten] = useState<string | null>(null);   // Partner im Bearbeiten-Popup (28.11.2026)
  const laden = () => fedGet<Status>("/api/fed/status").then(setSt).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); const t = setInterval(laden, 10000); return () => clearInterval(t); }, []);
  const fang = (e: any) => setFehler(String(e.message || e));
  const de = useFedDe();
  const BEST = useAdminBestaetigung();   // Bestaetigungstexte aus transparenz.tsx (de/en)

  if (fehler && !st) return <Card className="p-6"><p className="font-semibold text-red-500">{fehler}</p></Card>;
  if (!st) return <Spinner />;
  // 02.12.2026 (Jan: „warum werden auf node 1 unter partners der node 5 angezeigt?"): Relay-Herkuenfte (nur_relay) legt der
  // Knoten selbst an, sobald ueber Partner Daten von dort ankommen — nur fuer den Schluessel. Sie sind KEINE Partner.
  const direkt = st.partner.filter((p) => !p.nur_relay);
  const relay = st.partner.filter((p) => p.nur_relay);
  return (
    <div className="space-y-4">
      {/* 03.12.2026 (Jan): das Mesh (vorher Partner › Mesh) steht als Erstes in der Uebersicht, der Unterreiter ist weg. */}
      {tab === "uebersicht" && <FedMesh />}
      {tab === "uebersicht" && <Card className="p-4">
        <h2 className="text-xl font-bold">{de ? "Diese Instanz" : "This instance"} — {st.instanz}</h2>
        <p className="text-sm text-slate-400">{st.basis_url} · {de ? "Log bis" : "Log up to"} {st.log_bis}</p>
        <p className="mt-2 break-all font-mono text-xs">{de ? "Schlüssel" : "Key"}: {st.schluessel}</p>
        {/* 02.12.2026 (Jan: „warum ist da oben so en grosser fetter sync button? wozu braucht man den?"): stammt aus der Zeit
            vor dem Abgleich-Takt (10.11.) — heute gleicht der Knoten alle 20 s selbst ab. Nur noch ein kleiner Link zum
            Ausloesen (Diagnose), Ergebnis lesbar statt als JSON. */}
        <p className="mt-2 text-sm text-slate-400">{de ? "Abgleich läuft automatisch alle 20 Sekunden" : "Sync runs automatically every 20 seconds"} ·{" "}
          <button type="button" className="text-brand-600 hover:underline dark:text-brand-300"
            onClick={() => fedPost<Record<string, unknown>>("/api/fed/abgleich", {}).then((r) => { setMeldung(abgleichText(r, de)); laden(); }).catch(fang)}>
            {de ? "jetzt auslösen" : "trigger now"}</button></p>
        {meldung && <p className="mt-1 text-sm">{meldung}</p>}
        {fehler && <p className="mt-2 font-semibold text-red-500">{fehler}</p>}
        <p className="mt-3 text-sm">{direkt.length} {de ? "Partner" : direkt.length === 1 ? "partner" : "partners"}{direkt.some((p) => !p.aktiv) ? (de ? `, davon ${direkt.filter((p) => !p.aktiv).length} blockiert` : `, ${direkt.filter((p) => !p.aktiv).length} of them blocked`) : ""}
          {direkt.some((p) => p.absage) && <span className="font-semibold text-violet-600 dark:text-violet-300"> · {direkt.filter((p) => p.absage).length} {de ? "lehnen uns ab" : "reject us"}</span>}
          {direkt.some((p) => p.fehler && !p.absage) && <span className="font-semibold text-red-500"> · {direkt.filter((p) => p.fehler && !p.absage).length} {de ? "mit Fehler" : "with errors"}</span>}
          {relay.length > 0 && <span className="text-slate-400"> · {relay.length} {de ? "nur über Relay bekannt" : "known only via relay"}</span>}</p>
      </Card>}
      {/* 03.12.2026: Status-Anzeigen (vorher unter Globale Events) */}
      {tab === "uebersicht" && <><Abgleich /><Serverliste /></>}
      {tab === "partner" && <>
      {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
      {bearbeiten && (() => { const bp = st.partner.find((x) => x.instanz === bearbeiten);
        return bp ? <PartnerBearbeiten p={bp} onClose={() => setBearbeiten(null)}
          speichern={(body) => patch(bp.instanz, body).then(laden)} /> : null; })()}
      <Card className="p-4">
        <h3 className="mb-2 font-bold">{de ? "Partner" : "Partners"}</h3>
        {direkt.length === 0 && <p>{de ? "Noch keine." : "None yet."}</p>}
        <div className="space-y-3">
          {direkt.map((p) => (
            <div key={p.instanz} className="rounded-lg border border-slate-700 p-3 text-sm">
              <div className="flex flex-wrap items-center gap-3">
                <b>{p.instanz}</b>
                <span className={p.aktiv ? "text-emerald-600 dark:text-emerald-400" : p.zwilling_wartet ? "text-amber-600 dark:text-amber-300" : "text-red-500"}>{de ? (p.aktiv ? "Partner" : p.zwilling_wartet ? "wartet auf Bestätigung" : "blockiert")
                  : (p.aktiv ? "partner" : p.zwilling_wartet ? "awaiting confirmation" : "blocked")}</span>
                {p.vertritt && <span className="rounded bg-sky-500/15 px-1.5 text-sky-700 dark:text-sky-300"
                  title={de ? "Von diesem Partner signiert angekündigt (gleicher Betreiber). Stufe, Schalter und die Freigaben der Nutzer gelten wie beim Original."
                    : "Announced with a signature by this partner (same operator). Level, switches and the users' sharing apply as for the original."}>
                  {de ? "Zwilling von" : "twin of"} {p.vertritt}</span>}
                {p.ueber_zwilling && <span className="rounded bg-violet-500/15 px-1.5 text-violet-700 dark:text-violet-300"
                  title={de ? "Partner des eigenen Zwillings, von dort übernommen (Stufe 5). Abschalten hält: der Zwilling schaltet ihn nicht wieder ein."
                    : "Partner of our own twin, taken over from there (level 5). Switching it off sticks: the twin does not switch it back on."}>
                  {de ? "über Zwilling" : "via twin"} {p.ueber_zwilling}</span>}
                {p.gesperrt_liste && <span className="rounded bg-red-500/15 px-1.5 font-semibold text-red-700 dark:text-red-300"
                  title={de ? "Steht auf der Sperrliste der signierten Serverliste — kein Austausch, was hier von dort lag, ist gelöscht (wie beim Blockieren). Aufheben nur über einen neuen Eintrag mit neuem Schlüssel."
                    : "On the block list of the signed server list — no exchange, whatever was stored here from there is deleted (as with blocking). Can only be lifted by a new entry with a new key."}>
                  {de ? "gesperrt (Serverliste)" : "blocked (server list)"}</span>}
                {/* 28.11.2026 (Jan): Uebersicht zeigt nur an; aendern im Popup, erst „Speichern & anwenden" wirkt */}
                <PartnerWerte p={p} />
                {p.stufe_gegen != null && p.stufe_gegen < p.stufe_max && <span className="text-xs font-semibold text-amber-700 dark:text-amber-300">
                  {de ? `${p.instanz} nimmt von uns nur bis Stufe ${p.stufe_gegen} an` : `${p.instanz} accepts only up to level ${p.stufe_gegen} from us`}</span>}
                <button className="underline" onClick={() => setBearbeiten(p.instanz)}>{de ? "Bearbeiten" : "Edit"}</button>
              </div>
              {p.zwilling_wartet && (
                <div className="mt-2 rounded border border-amber-500/50 bg-amber-500/10 px-2 py-2">
                  {de ? <>
                  <p className="font-semibold">{p.vertritt} kündigt {p.instanz} als seinen Zwilling an — noch nicht bestätigt</p>
                  <p className="mt-1 text-slate-300">Bestätigst du, behandeln wir {p.instanz} wie {p.vertritt}: gleiche Stufe, gleiche
                    Schalter, und die Freigaben unserer Fahrer für {p.vertritt} gelten auch dort ({zwillingWirkung(p.zwilling_wirkung)}).
                    Nur bestätigen, wenn du sicher bist, dass beide Server demselben Betreiber gehören.</p>
                  </> : <>
                  <p className="font-semibold">{p.vertritt} announces {p.instanz} as its twin — not confirmed yet</p>
                  <p className="mt-1 text-slate-300">If you confirm, we treat {p.instanz} like {p.vertritt}: same level, same
                    switches, and our riders' sharing for {p.vertritt} also applies there ({zwillingWirkung(p.zwilling_wirkung, false)}).
                    Only confirm if you are sure that both servers belong to the same operator.</p>
                  </>}
                  <div className="mt-2 flex gap-2">
                    <Button onClick={() => window.confirm(BEST.zwillingJa(p.instanz, p.vertritt ?? "", zwillingWirkung(p.zwilling_wirkung, de)))
                      && fedPost<any>(`/api/fed/partner/${encodeURIComponent(p.instanz)}/zwilling`, { ja: true }).then(laden).catch(fang)}>{de ? "Bestätigen" : "Confirm"}</Button>
                    <Button variant="secondary" onClick={() => window.confirm(de ? `Ankündigung von ${p.instanz} ablehnen? Der Eintrag wird gelöscht.` : `Reject the announcement of ${p.instanz}? The entry will be deleted.`)
                      && fedPost<any>(`/api/fed/partner/${encodeURIComponent(p.instanz)}/zwilling`, { ja: false }).then(laden).catch(fang)}>{de ? "Ablehnen" : "Reject"}</Button>
                  </div>
                </div>
              )}
              {!p.aktiv && !p.nur_relay && !p.gesperrt_liste && !p.zwilling_wartet && (
                <div className="mt-1 rounded bg-amber-500/15 px-2 py-1 text-amber-800 dark:text-amber-200">
                  {de ? <>Blockiert: kein Austausch mit {p.instanz}, und nichts, was andere Knoten von dort weiterreichen, wird
                  angenommen. Gespeichertes ist ausgeblendet.</>
                    : <>Blocked: no exchange with {p.instanz}, and nothing that other nodes relay from there is
                  accepted. Stored data is hidden.</>}
                </div>
              )}
              <div className="mt-1 text-slate-400">{p.basis_url}{p.abruf_url ? (de ? ` · Abruf ${p.abruf_url}` : ` · fetch ${p.abruf_url}`) : ""}</div>
              <div className="mt-1">{de ? <>Cursor {p.cursor} · {p.fremde_nutzer} Fahrer · {p.fremde_sessions} Sessions · letzter Abgleich {p.letzter_abgleich?.slice(0, 19).replace("T", " ") ?? "–"}</>
                : <>Cursor {p.cursor} · {p.fremde_nutzer} riders · {p.fremde_sessions} sessions · last sync {p.letzter_abgleich?.slice(0, 19).replace("T", " ") ?? "–"}</>}</div>
              {p.absage ? (
                <div className="mt-1 rounded bg-violet-500/15 px-2 py-1 font-semibold text-violet-800 dark:text-violet-200"
                  title={de ? "Signierte Antwort von dort — kein Netzwerkproblem. Wir fragen alle 30 min nach, ob es noch gilt."
                    : "Signed reply from there — not a network problem. We check every 30 min whether it still applies."}>
                  {de ? <>Absichtlich: {p.instanz} {ABSAGE[p.absage] ?? p.absage} (signiert, seit {p.absage_at?.slice(0, 16).replace("T", " ")})</>
                    : <>Intentional: {p.instanz} {ABSAGE_EN[p.absage] ?? p.absage} (signed, since {p.absage_at?.slice(0, 16).replace("T", " ")})</>}
                </div>
              ) : p.fehler && <div className="mt-1 font-semibold text-red-500">{de ? "Netzwerk/Fehler" : "Network/error"}: {p.fehler}</div>}
              {p.auswertung_gleich === false && (
                <div className="mt-1 font-semibold text-amber-700 dark:text-amber-300"
                  title={de ? "Der Partner meldet in /fed/v1/info einen anderen Auswertungsstand (Profil oder Versionen). Gemeinsame Bestenlisten setzen dieselbe Auswertung voraus."
                    : "The partner reports a different analysis state in /fed/v1/info (profile or versions). Shared leaderboards require the same analysis."}>
                  {de ? "Andere Auswertung" : "Different analysis"}: {p.auswertung}
                </div>
              )}
            </div>
          ))}
        </div>
      </Card>
      {relay.length > 0 && <Card className="p-4">
        <h3 className="font-bold">{de ? "Nur über Relay bekannt" : "Known only via relay"}</h3>
        <p className="mb-2 text-sm text-slate-400">{de
          ? "Keine Partner: Über unsere Partner kommen Fahrer dieser Knoten an, die netzweit zugestimmt haben — vom Heimatknoten signiert. Wir merken uns dafür nur den Schlüssel. Kein direkter Austausch, von uns geht nichts dorthin."
          : "Not partners: riders of these nodes who consented network-wide reach us via our partners — signed by their home node. We only keep the key for that. No direct exchange, nothing goes there from us."}</p>
        <div className="space-y-2">
          {relay.map((p) => (
            <div key={p.instanz} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-700 p-3 text-sm">
              <b>{p.instanz}</b>
              {p.aktiv ? <span className="text-slate-400">{p.fremde_nutzer} {de ? "Fahrer" : "riders"} · {p.fremde_sessions} Sessions</span>
                : <span className="text-red-500">{de ? "blockiert" : "blocked"}</span>}
              {p.aktiv && <button className="underline" onClick={() => { setNeu({ basis_url: p.basis_url, abruf_url: "", schluessel: "" }); setVorschau(null); document.getElementById("partner-eintragen")?.scrollIntoView({ behavior: "smooth" }); }}>
                {de ? "Als Partner eintragen" : "Add as partner"}</button>}
              <button className="underline" onClick={() => {
                const frage = p.aktiv
                  ? (de ? `Daten von ${p.instanz} blockieren?\n\nAuch was andere Knoten von dort weiterreichen, wird nicht mehr angenommen; was hier von dort liegt, wird gelöscht.`
                    : `Block data from ${p.instanz}?\n\nWhat other nodes relay from there is no longer accepted either; what is stored here from there is deleted.`)
                  : (de ? `Blockierung von ${p.instanz} aufheben?` : `Lift the block of ${p.instanz}?`);
                if (window.confirm(frage)) patch(p.instanz, { aktiv: !p.aktiv }).then(laden).catch(fang);
              }}>{p.aktiv ? (de ? "Blockieren" : "Block") : (de ? "Blockierung aufheben" : "Lift block")}</button>
            </div>
          ))}
        </div>
      </Card>}
      <FedAntraege />
      <Card className="p-4" id="partner-eintragen">
        <h3 className="mb-2 font-bold">{de ? "Partner direkt eintragen (Probelauf, ohne Antrag)" : "Add partner directly (trial, without application)"}</h3>
        <div className="grid gap-2 text-sm">
          <input className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Öffentliche Adresse, z. B. https://node2.pumpfoil.org" : "Public address, e.g. https://node2.pumpfoil.org"}
                 value={neu.basis_url} onChange={(e) => setNeu({ ...neu, basis_url: e.target.value })} />
          <input className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Abruf-Adresse von innen (optional), z. B. http://192.0.2.12:8090" : "Internal fetch address (optional), e.g. http://192.0.2.12:8090"}
                 value={neu.abruf_url} onChange={(e) => setNeu({ ...neu, abruf_url: e.target.value })} />
          <input className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Schlüssel des Partners (auf anderem Weg erhalten, optional)" : "Partner's key (received through another channel, optional)"}
                 value={neu.schluessel} onChange={(e) => setNeu({ ...neu, schluessel: e.target.value })} />
          <div className="flex gap-3">
            <Button variant="secondary" onClick={() => fedPost<any>("/api/fed/partner", neu).then(setVorschau).catch(fang)}>{de ? "Prüfen" : "Check"}</Button>
            {vorschau && <Button onClick={() => fedPost<any>("/api/fed/partner", { ...neu, bestaetigt: true })
              .then(() => { setVorschau(null); setNeu({ basis_url: "", abruf_url: "", schluessel: "" }); laden(); }).catch(fang)}>
              {de ? `${vorschau.instanz} eintragen` : `Add ${vorschau.instanz}`}</Button>}
          </div>
          {vorschau && <p className="break-all font-mono text-xs">{de ? `Instanz ${vorschau.instanz}, Schlüssel ${vorschau.schluessel} — bitte beim Betreiber gegenprüfen.`
            : `Instance ${vorschau.instanz}, key ${vorschau.schluessel} — please verify with the operator.`}</p>}
        </div>
      </Card>
      </>}
    </div>
  );
}

/** Globale Events der Partner: erscheinen automatisch in den Event-Listen hier; der Admin kann einzelne ausblenden
 *  (Jan 11.11.2026). Team-Events von Teams anderer Instanzen sehen deren Mitglieder immer — die stehen hier nicht. */
type PartnerEvent = { id: number; titel: string; start: string; ende: string; status: string; heimat: string; link: string;
  ausgeblendet: boolean; weitergereicht?: boolean };
/** Relay-Stufe 1 + 2 (12.11.2026): netzweite Zahlen und Daten — mit Klartext, was der Schalter fuer die Nutzer aendert. */
// Sync-Architektur (12.11.2026): Aenderungs-Trigger + Warteschlange des Takts.
function Abgleich() {
  const [d, setD] = useState<{ trigger: number; trigger_soll: number; warteschlange: number; vollabgleich_angefordert: boolean } | null>(null);
  const laden = () => fedGet<NonNullable<typeof d>>("/api/fed/admin/abgleich").then(setD).catch(() => {});
  useEffect(() => { laden(); }, []);
  const de = useFedDe();
  if (!d) return null;
  const ok = d.trigger >= d.trigger_soll;
  return (
    <Card className="mb-4 p-4">
      <h3 className="font-bold">{de ? "Abgleich" : "Sync"}</h3>
      <div className="mt-1 space-y-1 text-sm">
        <p>{de ? "Änderungs-Trigger" : "Change triggers"}: <b className={ok ? "" : "text-red-600 dark:text-red-400"}>{d.trigger}/{d.trigger_soll}</b>
          {ok ? "" : de ? " — es fehlen Trigger, Änderungen werden NICHT erkannt (Dienst neu starten bzw. Admin-Seite neu laden legt sie an)"
            : " — triggers are missing, changes are NOT detected (restarting the service or reloading the admin page creates them)"}</p>
        {de ? <p>Fahrer in der Warteschlange: <b>{d.warteschlange}</b> (der Takt arbeitet sie alle 20 s ab){d.vollabgleich_angefordert ? " · Vollabgleich angefordert" : ""}</p>
          : <p>Riders in the queue: <b>{d.warteschlange}</b> (the cycle processes them every 20 s){d.vollabgleich_angefordert ? " · full sync requested" : ""}</p>}
        <p className="text-slate-400">{de ? "Der Takt vergleicht nur Fahrer, deren Daten sich geändert haben. Ein Vollabgleich vergleicht einmal alle — nur nötig nach Störungen."
          : "The cycle only compares riders whose data has changed. A full sync compares all of them once — only needed after outages."}</p>
        <button className="underline" onClick={() => { if (window.confirm(de ? "Vollabgleich anfordern? Der nächste Takt vergleicht einmal alle Fahrer (dauert bei großem Bestand länger)."
          : "Request a full sync? The next cycle compares all riders once (takes longer with a large data set).")) fedPost("/api/fed/admin/abgleich/voll", {}).then(laden); }}>{de ? "Vollabgleich anfordern" : "Request full sync"}</button>
      </div>
    </Card>
  );
}

// Baustein 7 (12.11.2026): signierte Serverliste — nur Anzeige; ausgestellt offline mit dem Wurzelschluessel.
function Serverliste() {
  const [d, setD] = useState<{ wurzel: boolean; modus?: "2-von-3" | "uebergang" | null; wurzeln?: number; schwelle?: number; vor_livegang?: boolean; testnetz?: boolean;
    v: number | null; ausgestellt: string | null; server: string[];
    eintraege?: { id: string; manifest: boolean; rechtsraum?: string | null; hosting_land?: string | null; eu?: boolean | null }[];
    gesperrt: { id: string; seit: string | null; grund: string | null }[]; ich_gelistet: boolean;
    arbeit?: { key: string; zweck: string[]; gueltig_bis?: string | null; name?: string | null }[];
    dokumente?: Record<string, { v: number | null; ausgestellt: string | null; von: "arbeit" | "wurzel" | "eingebettet" | null } | null> } | null>(null);
  useEffect(() => { fedGet<NonNullable<typeof d>>("/api/fed/admin/serverliste").then(setD).catch(() => {}); }, []);
  const de = useFedDe();
  const ft = useFt();
  if (!d) return null;
  return (
    <Card className="mb-4 p-4">
      <h3 className="font-bold">{de ? "Signierte Serverliste" : "Signed server list"}
        {/* Testnetz (06.12.2026): FED_TESTNETZ=1 — Wurzeln aus FED_WURZELN, auch nach dem Livegang */}
        {d.testnetz && <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-sm font-semibold text-amber-800 dark:bg-amber-900/40 dark:text-amber-200">{ft("admin.serverliste.testnetz.marke")}</span>}</h3>
      {d.testnetz && <p className="mt-1 text-sm font-semibold text-amber-700 dark:text-amber-300">{(d.wurzeln ?? 0) >= (d.schwelle ?? 2)
        ? ft("admin.serverliste.testnetz.text", { schwelle: d.schwelle ?? 2, wurzeln: d.wurzeln ?? 3 })
        : ft("admin.serverliste.testnetz.fehlt", { schwelle: d.schwelle ?? 2 })}</p>}
      {/* Wurzel 2-von-3 (Review C1, 02.12.2026): drei Wurzelschluessel fest im Code, zwei Signaturen noetig */}
      {d.wurzel && <p className="mt-1 text-sm text-slate-400">{d.modus === "2-von-3"
        ? (de ? `Gültig nur mit Signaturen von ${d.schwelle ?? 2} der ${d.wurzeln ?? 3} Wurzelschlüssel (offline verwahrt).`
          : `Valid only with signatures of ${d.schwelle ?? 2} of the ${d.wurzeln ?? 3} root keys (kept offline).`)
        : (de ? `Übergang bis zum Livegang: die alte Einzelsignatur (FED_WURZEL) gilt noch${(d.wurzeln ?? 0) >= 2 ? `, daneben ${d.schwelle ?? 2} von ${d.wurzeln} Wurzelschlüsseln` : ""}.`
          : `Transition until go-live: the old single signature (FED_WURZEL) is still accepted${(d.wurzeln ?? 0) >= 2 ? `, as well as ${d.schwelle ?? 2} of ${d.wurzeln} root keys` : ""}.`)}</p>}
      {!d.wurzel ? <p className="mt-1 text-sm">{de ? "Keine Wurzelschlüssel konfiguriert — die Liste wird ignoriert, jede Domain gilt mit dem Schlüssel, den sie selbst nennt."
          : "No root keys configured — the list is ignored, every domain is accepted with the key it states itself."}</p>
        : d.v == null ? <p className="mt-1 text-sm">{de ? "Noch keine gültige Liste empfangen." : "No valid list received yet."}</p> : (
        <div className="mt-1 space-y-1 text-sm">
          {de ? <p>Version <b>{d.v}</b> vom {d.ausgestellt?.slice(0, 16).replace("T", " ")} · {d.server.length} Server · diese Instanz {d.ich_gelistet ? "ist gelistet" : <b>ist NICHT gelistet</b>}</p>
            : <p>Version <b>{d.v}</b> of {d.ausgestellt?.slice(0, 16).replace("T", " ")} · {d.server.length} servers · this instance {d.ich_gelistet ? "is listed" : <b>is NOT listed</b>}</p>}
          <p className="text-slate-400">{de ? "Für gelistete Server gilt nur der Schlüssel aus der Liste. Gesperrte Instanzen: kein Abgleich, keine Anfragen, nichts Weitergereichtes — auch wenn sie hier als Partner eingetragen sind."
            : "For listed servers only the key from the list applies. Blocked instances: no sync, no requests, nothing relayed — even if they are entered here as partners."}</p>
          {d.gesperrt.length > 0 && <p>{de ? "Gesperrt" : "Blocked"}: {d.gesperrt.map((g) => `${g.id}${g.grund ? ` (${g.grund})` : ""}`).join(", ")}</p>}
          {/* Arbeitsschluessel (02.12.2026): von der Wurzel eingesetzt, signieren Paketliste und Fassungen */}
          {d.arbeit && <p>{de ? "Arbeitsschlüssel" : "Working keys"}: {d.arbeit.length === 0 ? (de ? "keiner eingesetzt" : "none set")
            : d.arbeit.map((a) => `${a.name ? a.name + " " : ""}${a.key} (${a.zweck.join(", ")}${a.gueltig_bis ? (de ? `, bis ${a.gueltig_bis.slice(0, 10)}` : `, until ${a.gueltig_bis.slice(0, 10)}`) : ""})`).join(" · ")}</p>}
          {d.dokumente && <p>{Object.entries(d.dokumente).map(([art, x]) => {
            const name = art === "pakete" ? (de ? "Paketliste" : "Package list") : (de ? "Fassungen" : "Versions");
            if (!x) return `${name}: ${de ? "keine gültige" : "none valid"}`;
            const von = x.von === "arbeit" ? (de ? "Arbeitsschlüssel" : "working key") : x.von === "wurzel" ? (de ? "Wurzel" : "root")
              : (de ? "alter Weg, in der Serverliste" : "old way, inside the server list");
            return `${name}${x.v != null ? ` v${x.v}` : ""} (${von})`;
          }).join(" · ")}</p>}
          {(d.eintraege || []).length > 0 && <ul className="mt-1 space-y-0.5">
            {(d.eintraege || []).map((e) => (
              <li key={e.id}>{e.id} · {!e.manifest ? <span className="text-slate-400">{de ? "ohne Manifest" : "no manifest"}</span>
                : e.eu === false ? <span className="font-semibold text-amber-700 dark:text-amber-300">{de ? `Server in ${e.hosting_land}, außerhalb der EU` : `server in ${e.hosting_land}, outside the EU`}</span>
                : <span>{e.hosting_land} · {de ? "Manifest" : "manifest"}</span>}</li>))}
          </ul>}
        </div>
      )}
    </Card>
  );
}

type SportStand = { raus: string[] | null; rein: string[] | null; bekannt: string[]; folgen?: string[] };

// Sportarten im Austausch (20.11.2026): was dieser Knoten ins Netz gibt und was er annimmt. null = alle.
// Recht „Federation-Events verwalten" (Jan 02.12.2026, Review C Punkt 7; server/app/federation/eventrecht.py): nur Admins
// mit diesem Recht (und der Knoten-Inhaber) verwalten federationsweite Events. Vergeben/entziehen nur, wer es selbst hat.
type RechtAdmin = { user_id: number; name: string; inhaber: boolean; offizielles_team: boolean; eintrag: boolean; recht: boolean; seit: string | null };
function EventRecht() {
  const de = useFedDe();
  const [d, setD] = useState<{ admins: RechtAdmin[]; ich: boolean } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const laden = () => fedGet<{ admins: RechtAdmin[]; ich: boolean }>("/api/fed/admin/event-recht").then(setD)
    .catch((x) => setFehler(String(x.message || x)));
  useEffect(() => { laden(); }, []);
  if (!d) return fehler ? <Card className="p-4"><p className="text-red-500">{fehler}</p></Card> : null;
  const setzen = (a: RechtAdmin, an: boolean) => {
    const frage = de ? (an ? `${a.name} darf danach federationsweite Events verwalten (Vorschläge annehmen, Einstellungen, Abschluss, Referee). Recht vergeben?`
      : `${a.name} darf danach keine federationsweiten Events mehr verwalten. Recht entziehen?`)
      : (an ? `${a.name} will then be able to manage federation-wide events (accept proposals, settings, closing, referee). Grant the right?`
      : `${a.name} will then no longer be able to manage federation-wide events. Revoke the right?`);
    if (!window.confirm(frage)) return;
    fedPost(`/api/fed/admin/event-recht/${a.user_id}`, { an }, "PUT").then(() => { setFehler(null); laden(); })
      .catch((x) => setFehler(String(x.message || x)));
  };
  return (
    <Card className="p-4">
      <h3 className="mb-1 font-bold">{de ? "Recht: Federation-Events verwalten" : "Right: manage federation events"}</h3>
      <p className="mb-3 text-sm text-slate-400">{de
        ? "Vorschläge als globales Event annehmen, Federationsweit-Einstellungen, Abschluss ohne fehlende Knoten, angenommene Vorschläge bearbeiten und Referee globaler Events — nur Admins mit diesem Recht. Jede Änderung steht im Admin-Protokoll."
        : "Accepting proposals as global events, federation-wide settings, closing without missing nodes, editing accepted proposals and refereeing global events — only admins with this right. Every change is in the admin log."}</p>
      {fehler && <p className="mb-2 font-semibold text-red-500">{fehler}</p>}
      <ul className="space-y-2 text-sm">
        {d.admins.map((a) => (
          <li key={a.user_id} className="flex flex-wrap items-center gap-2">
            <b>{a.name}</b>
            <span className={a.recht ? "text-emerald-600 dark:text-emerald-400" : "text-slate-400"}>{a.recht ? (de ? "hat das Recht" : "has the right") : (de ? "ohne Recht" : "without the right")}</span>
            {a.inhaber && <span className="rounded bg-sky-500/15 px-1.5 text-sky-700 dark:text-sky-300">{de ? "Knoten-Inhaber" : "node owner"}</span>}
            {a.offizielles_team && !a.inhaber && !a.eintrag && <span className="text-xs text-slate-400">{de ? "über die Leitung des offiziellen Teams" : "via leading the official team"}</span>}
            {d.ich && !a.inhaber && (a.eintrag
              ? <button className="underline" onClick={() => setzen(a, false)}>{de ? "Recht entziehen" : "Revoke right"}</button>
              : !a.recht && <button className="underline" onClick={() => setzen(a, true)}>{de ? "Recht vergeben" : "Grant right"}</button>)}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Sportarten() {
  const t = useT();
  const [d, setD] = useState<SportStand | null>(null);
  const [entwurf, setEntwurf] = useState<{ raus: string[] | null; rein: string[] | null } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [folgen, setFolgen] = useState<string[]>([]);
  const de = useFedDe();
  const BEST = useAdminBestaetigung();
  useEffect(() => {
    fedGet<SportStand>("/api/fed/admin/sportarten").then((x) => { setD(x); setEntwurf({ raus: x.raus, rein: x.rein }); })
      .catch((x) => setFehler(String(x.message || x)));
  }, []);
  if (!d || !entwurf) return fehler ? <Card className="p-4"><p className="text-red-500">{fehler}</p></Card> : null;
  const name = (s: string) => t(`cls.sport.${s}`);
  const umschalten = (k: "raus" | "rein", s: string) => setEntwurf((e) => {
    if (!e) return e;
    const alt = e[k] ?? d.bekannt;
    const neu = alt.includes(s) ? alt.filter((x) => x !== s) : [...alt, s];
    return { ...e, [k]: neu.length === d.bekannt.length ? null : neu };
  });
  const geaendert = JSON.stringify(entwurf) !== JSON.stringify({ raus: d.raus, rein: d.rein });
  const speichern = () => {
    const leer = (["raus", "rein"] as const).find((k) => entwurf[k] !== null && entwurf[k]!.length === 0);
    if (leer) { setFehler(de ? "Mindestens eine Sportart je Richtung (oder alle)." : "At least one sport per direction (or all)."); return; }
    if (!window.confirm(BEST.sportarten)) return;
    fedPost<SportStand>("/api/fed/admin/sportarten", entwurf, "PUT")
      .then((x) => { setD(x); setEntwurf({ raus: x.raus, rein: x.rein }); setFolgen(x.folgen ?? []); setFehler(null); })
      .catch((x) => setFehler(String(x.message || x)));
  };
  const spalte = (k: "raus" | "rein", titel: string, text: string) => (
    <div className="rounded-lg border border-slate-700 p-3">
      <p className="font-semibold">{titel} {entwurf[k] === null && <span className="text-xs text-slate-400">{de ? "(alle)" : "(all)"}</span>}</p>
      <p className="mb-2 text-xs text-slate-400">{text}</p>
      <div className="grid grid-cols-2 gap-x-3 gap-y-1">
        {d.bekannt.map((s) => (
          <label key={s} className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={(entwurf[k] ?? d.bekannt).includes(s)} onChange={() => umschalten(k, s)} />{name(s)}
          </label>
        ))}
      </div>
    </div>
  );
  return (
    <Card className="p-4">
      <h3 className="font-bold">{de ? "Sportarten im Austausch" : "Sports in the exchange"}</h3>
      {de ? <p className="mb-3 text-sm text-slate-400">Ein Knoten kann sich auf bestimmte Sportarten beschränken, z. B. nur Pumpfoil oder nur
        Wingfoil. Wird eine Session später einer anderen Sportart zugeordnet, ruft der nächste Abgleich sie überall zurück, wo sie
        nicht mehr hingehört.</p>
        : <p className="mb-3 text-sm text-slate-400">A node can limit itself to certain sports, e.g. only pump foil or only
        wing foil. If a session is later assigned to a different sport, the next sync recalls it everywhere it
        no longer belongs.</p>}
      <div className="grid gap-3 md:grid-cols-2">
        {de ? spalte("raus", "Ins Netz geben", "Nur Sessions dieser Sportarten verlassen den Knoten (Stufe 1 und damit auch Details und Weiterreichen).")
          : spalte("raus", "Give to the network", "Only sessions of these sports leave the node (level 1 and thus also details and relaying).")}
        {de ? spalte("rein", "Von anderen annehmen", "Sessions anderer Sportarten werden nicht gespeichert und deshalb auch nicht weitergereicht.")
          : spalte("rein", "Accept from others", "Sessions of other sports are not stored and therefore not relayed either.")}
      </div>
      {fehler && <p className="mt-2 text-sm text-red-500">{fehler}</p>}
      {folgen.length > 0 && <p className="mt-2 text-sm text-emerald-500">{de ? "Gespeichert" : "Saved"}: {folgen.join(" · ")}</p>}
      <div className="mt-3"><Button disabled={!geaendert} onClick={speichern}>{de ? "Speichern" : "Save"}</Button></div>
    </Card>
  );
}

function RelayNetz() {
  const [d, setD] = useState<{ zahlen: boolean; daten: boolean; zustimmung: { ja: number; nein: number; offen: number } } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const de = useFedDe();
  const BEST = useAdminBestaetigung();
  useEffect(() => { fedGet<NonNullable<typeof d>>("/api/fed/admin/relay-netz").then(setD).catch((x) => setFehler(String(x.message || x))); }, []);
  const setzen = (k: "zahlen" | "daten", an: boolean) => {
    if (k === "zahlen" && !an && !window.confirm(BEST.relayZahlenAus)) return;
    if (k === "daten" && an && !window.confirm(BEST.relayDatenAn)) return;
    fedPost<NonNullable<typeof d>>("/api/fed/admin/relay-netz", { [k]: an }, "PUT").then(setD).catch((x) => setFehler(String(x.message || x)));
  };
  if (!d) return fehler ? <Card className="p-4"><p className="text-red-500">{fehler}</p></Card> : null;
  return (
    <Card className="p-4">
      <h3 className="font-bold">{de ? "Netzweit weiterreichen (Relay-Stufen)" : "Relay network-wide (relay levels)"}</h3>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={d.zahlen} onChange={(e) => setzen("zahlen", e.target.checked)} />
        {de ? <span><b>Relay-Stufe 1: Zahlen</b> — die signierten Summen anderer Instanzen (Fahrer, Sessions, Pumps, gerade am Pumpen,
          Spot-Lagen) an die Partner weitergeben. Keine Personen. Aus: diese Instanz gibt nur ihre eigenen Summen heraus.</span>
          : <span><b>Relay level 1: figures</b> — pass on the signed totals of other instances (riders, sessions, pumps, currently pumping,
          spot locations) to the partners. No individuals. Off: this instance only gives out its own totals.</span>}
      </label>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={d.daten} onChange={(e) => setzen("daten", e.target.checked)} />
        {de ? <span><b>Relay-Stufe 2: Daten</b> — Namen, Profilbilder und Session-Kennzahlen von Fahrern ANDERER Instanzen weiterreichen,
          die bei ihrer Heimat ausdrücklich „netzweit“ zugestimmt haben (jeder Eintrag von der Heimat signiert, Widerruf löscht
          überall). Die eigenen Nutzer betrifft der Schalter nicht — sie entscheiden selbst (Popup beim Login).</span>
          : <span><b>Relay level 2: data</b> — relay names, profile pictures and session figures of riders from OTHER instances
          who explicitly consented “network-wide” on their home instance (each entry signed by the home instance, withdrawal deletes
          everywhere). This switch does not affect your own users — they decide for themselves (popup at login).</span>}
      </label>
      {de ? <p className="mt-2 text-xs text-slate-400">Zustimmung der eigenen Nutzer: {d.zustimmung.ja} ja · {d.zustimmung.nein} nein ·
        {" "}{d.zustimmung.offen} noch nicht gefragt.</p>
        : <p className="mt-2 text-xs text-slate-400">Consent of your own users: {d.zustimmung.ja} yes · {d.zustimmung.nein} no ·
        {" "}{d.zustimmung.offen} not asked yet.</p>}
    </Card>
  );
}

function PartnerEvents() {
  const [evs, setEvs] = useState<PartnerEvent[] | null>(null);
  const [relay, setRelay] = useState<boolean | null>(null);
  const de = useFedDe();
  useEffect(() => { fedGet<{ an: boolean }>("/api/fed/admin/relay").then((r) => setRelay(r.an)).catch(() => {}); }, []);
  const relaySetzen = (an: boolean) => fedPost<{ an: boolean }>("/api/fed/admin/relay", { an }, "PUT").then((r) => setRelay(r.an))
    .catch((x) => setFehler(String(x.message || x)));
  const [fehler, setFehler] = useState<string | null>(null);
  const laden = () => fedGet<PartnerEvent[]>("/api/fed/admin/events").then(setEvs).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  const umschalten = (e: PartnerEvent) =>
    fedPost(`/api/fed/admin/events/${encodeURIComponent(e.heimat)}/${e.id}`, { aus: !e.ausgeblendet }, "PUT")
      .then(laden).catch((x) => setFehler(String(x.message || x)));
  return (
    <Card className="p-4">
      <h3 className="font-bold">{de ? "Globale Events der Partner" : "Partners' global events"}</h3>
      {de ? <p className="mb-2 text-sm text-slate-400">Erscheinen automatisch in den Event-Listen dieser Instanz. Ausgeblendete sieht hier niemand;
        mitgezählt wird beim Gastgeber trotzdem (abmelden kann sich jeder selbst im Profil).</p>
        : <p className="mb-2 text-sm text-slate-400">Appear automatically in this instance's event lists. Hidden ones are seen by no one here;
        they are still counted at the host (anyone can leave themselves in their profile).</p>}
      {relay !== null && (
        <label className="mb-3 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
          <input type="checkbox" className="mt-1" checked={relay} onChange={(e) => relaySetzen(e.target.checked)} />
          {de ? <span><b>Weiterreichen (Relay)</b> — globale Events der Partner samt Bestenlisten an die anderen Partner weitergeben,
            auch über mehrere Instanzen (A → B → C …). Ausgeblendete werden nicht weitergereicht. Bei federationsweiten Events
            mitmachen geht über jede Stufe-2-Verbindung, auch über mehrere Server; Server, die nur über Stufe 1 verbunden
            sind, zeigen das Event nur an. Aus: jeder Partner bekommt nur Events und Zeilen,
            die ihn direkt betreffen.</span>
            : <span><b>Relay</b> — pass on the partners' global events including leaderboards to the other partners,
            also across several instances (A → B → C …). Hidden ones are not relayed. Joining federation-wide
            events works over any level-2 connection, also across several servers; servers connected only at level 1
            just show the event. Off: each partner only gets events and rows
            that concern it directly.</span>}
        </label>
      )}
      {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
      {!evs ? <Spinner /> : evs.length === 0 ? <p className="text-sm">{de ? "Gerade keine." : "None at the moment."}</p> : (
        <ul className="space-y-1.5">
          {evs.map((e) => (
            <li key={`${e.heimat}-${e.id}`} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm">
              <Link to={e.link} className={`min-w-0 flex-1 truncate font-semibold hover:underline ${e.ausgeblendet ? "text-slate-400 line-through" : ""}`}>{e.titel}</Link>
              <span className="text-xs text-slate-400">@{e.heimat}{e.weitergereicht ? (de ? " (weitergereicht)" : " (relayed)") : ""} · {e.start.slice(0, 10)} – {e.ende.slice(0, 10)} · {e.status}</span>
              <button onClick={() => umschalten(e)}
                className={`rounded-lg px-3 py-1 text-xs font-semibold ${e.ausgeblendet ? "bg-brand-500 text-slate-950" : "border border-slate-600 text-slate-300 hover:bg-slate-800"}`}>
                {e.ausgeblendet ? (de ? "Wieder anzeigen" : "Show again") : (de ? "Ausblenden" : "Hide")}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}


/** AUFTRAG-3 L6: Aenderungslog der Partner-Einstellungen (wer, wann, was alt -> neu). */
function PartnerLog({ offen = false }: { offen?: boolean }) {
  const [z, setZ] = useState<{ instanz: string; zeit: string | null; feld: string; alt: string | null; neu: string | null; admin: string | null }[] | null>(null);
  useEffect(() => { fedGet<typeof z>("/api/fed/admin/partner-log").then(setZ).catch(() => setZ([])); }, []);
  const de = useFedDe();
  if (!z) return null;
  return (
    <Card className="p-4">
      <details open={offen}>
        <summary className="cursor-pointer font-bold">{de ? "Änderungslog der Partner-Einstellungen" : "Change log of partner settings"} ({z.length})</summary>
        {z.length === 0 ? <p className="mt-2 text-sm text-slate-400">{de ? "Noch keine Einträge (geschrieben seit 14.11.2026)." : "No entries yet (recorded since 14 Nov 2026)."}</p> : (
          <table className="mt-2 w-full text-left text-xs">
            <thead>{de ? <tr className="text-slate-400"><th className="pr-2">Zeit</th><th className="pr-2">Partner</th><th className="pr-2">Was</th><th className="pr-2">alt → neu</th><th>Admin</th></tr>
              : <tr className="text-slate-400"><th className="pr-2">Time</th><th className="pr-2">Partner</th><th className="pr-2">What</th><th className="pr-2">old → new</th><th>Admin</th></tr>}</thead>
            <tbody>{z.map((x, i) => (
              <tr key={i} className="border-t border-slate-800">
                <td className="pr-2">{x.zeit ? new Date(x.zeit).toLocaleString(de ? "de-DE" : undefined) : ""}</td><td className="pr-2">{x.instanz}</td>
                <td className="pr-2">{x.feld}</td><td className="pr-2">{x.alt ?? "—"} → {x.neu ?? "—"}</td><td>{x.admin ?? "—"}</td>
              </tr>))}</tbody>
          </table>)}
      </details>
    </Card>
  );
}




// Gemeinsame Auswertung (27.11.2026, app/federation/netzprofil.py): womit dieser Knoten rechnet, wie viele eigene Sessions
// schon damit gerechnet sind (nach einem Update: neu auswerten), und welche Fassung die Serverliste vorgibt.
type Auswertung = { fingerabdruck: string; erzwungen: boolean; profil: Record<string, string>; teile: Record<string, string>;
  eigene?: { gesamt: number; aktuell: number; fertig: boolean };
  fassung?: { aktuell: string | null; naechste: { fassung: string; gilt_ab: string; fingerabdruck: string } | null; gueltig: boolean };
  // automatisch nachrechnen im Abgleich-Takt (02.12.2026, app/federation/nachrechnen.py)
  nachrechnen?: { an: boolean; laeuft: boolean; grund: string; ab: string | null; ausgelassen: number; im_event?: number;
    schatten?: { vorgerechnet: number; noetig: number }; fassung?: { notfall?: boolean; umschalt_ab?: string };
    system?: NachrechnenSystem; einstellung?: NachrechnenEinstellung } };
type NachrechnenSystem = { cpus: number; cpu_pct?: number[]; ram_pct?: number; ram_mb?: number; je_min?: number; prozesse?: number };
type NachrechnenEinstellung = { cpu_pct: number; ram_pct: number; cpu_max: number; quelle: "admin" | "vorgabe" };
// Rechenlast des automatischen Nachrechnens (02.12.2026, Jan: „systemauslastung anzeigen, und dann mit einem regler
// oder so hoch/runter stellen" — „also ram & cpu last oder?"): Auslastung jetzt + zwei Grenzen, sofort wirksam
function Lastbalken({ wert, grenze, label }: { wert?: number; grenze: number; label: string }) {
  const w = Math.min(100, Math.max(0, wert ?? 0));
  const ueber = wert !== undefined && wert > grenze;
  return (
    <div className="flex items-center gap-2">
      <span className="w-12 shrink-0">{label}</span>
      <div className="relative h-3 flex-1 overflow-hidden rounded bg-slate-500/20">
        <div className={`h-full ${ueber ? "bg-amber-500" : "bg-cyan-500"}`} style={{ width: `${w}%` }} />
        <div className="absolute top-0 h-full w-0.5 bg-slate-100" style={{ left: `${Math.min(100, grenze)}%` }} />
      </div>
      <span className="w-24 shrink-0 text-right tabular-nums">{wert ?? "—"} % / {grenze} %</span>
    </div>
  );
}
function NachrechnenLast({ n, de }: { n: NonNullable<Auswertung["nachrechnen"]>; de: boolean }) {
  const [sys, setSys] = useState<NachrechnenSystem | undefined>(n.system);
  const [e, setE] = useState<NachrechnenEinstellung | undefined>(n.einstellung);
  const [cpu, setCpu] = useState(n.einstellung?.cpu_pct ?? 60);
  const [ram, setRam] = useState(n.einstellung?.ram_pct ?? 85);
  const [fehler, setFehler] = useState("");
  const [laeuft, setLaeuft] = useState(false);
  useEffect(() => {       // Auslastung alle 10 s nachladen, solange der Reiter offen ist
    const t = setInterval(() => {
      fedGet<Auswertung>("/api/fed/admin/auswertung").then((a) => { if (a.nachrechnen?.system) setSys(a.nachrechnen.system); }).catch(() => {});
    }, 10000);
    return () => clearInterval(t);
  }, []);
  if (!e) return null;
  const geaendert = cpu !== e.cpu_pct || ram !== e.ram_pct;
  const speichern = () => {
    setLaeuft(true); setFehler("");
    fedPost<{ einstellung: NachrechnenEinstellung; system: NachrechnenSystem }>("/api/fed/admin/nachrechnen/einstellung", { cpu_pct: cpu, ram_pct: ram }, "PUT")
      .then((r) => { setE(r.einstellung); setSys(r.system); setCpu(r.einstellung.cpu_pct); setRam(r.einstellung.ram_pct); })
      .catch((x) => setFehler(fehlerText(x))).finally(() => setLaeuft(false));
  };
  const c = sys?.cpu_pct;
  return (
    <div className="mt-2 space-y-1 rounded bg-slate-500/10 p-2">
      <p className="font-semibold">{de ? "Rechenlast beim Nachrechnen" : "Load while recomputing"}
        <span className="font-normal"> · {sys?.cpus ?? "?"} {de ? "Kerne" : "cores"}{sys?.prozesse ? (de ? ` · ${sys.prozesse} Rechenprozess${sys.prozesse === 1 ? "" : "e"}` : ` · ${sys.prozesse} worker process${sys.prozesse === 1 ? "" : "es"}`) : ""}{sys?.ram_mb ? ` · ${(sys.ram_mb / 1024).toFixed(1)} GB RAM` : ""}
          {sys?.je_min !== undefined ? (de ? ` · ${sys.je_min} Sessions/min (10 min)` : ` · ${sys.je_min} sessions/min (10 min)`) : ""}</span></p>
      <Lastbalken label="CPU" wert={c?.[0]} grenze={cpu} />
      {c && <p className="pl-14 text-xs">{de ? "Mittel" : "average"} 1/5/15 min: {c[0]} / {c[1]} / {c[2]} % {de ? "je Kern" : "per core"}</p>}
      <Lastbalken label="RAM" wert={sys?.ram_pct} grenze={ram} />
      <label className="flex items-center gap-2">
        <span className="w-28 shrink-0">{de ? "CPU-Grenze" : "CPU limit"}</span>
        <input type="range" min={10} max={e.cpu_max} step={5} value={cpu} onChange={(x) => setCpu(Number(x.target.value))} className="flex-1 accent-cyan-500" />
        <span className="w-12 text-right tabular-nums">{cpu} %</span>
      </label>
      <label className="flex items-center gap-2">
        <span className="w-28 shrink-0">{de ? "RAM-Grenze" : "RAM limit"}</span>
        <input type="range" min={30} max={95} step={5} value={ram} onChange={(x) => setRam(Number(x.target.value))} className="flex-1 accent-cyan-500" />
        <span className="w-12 text-right tabular-nums">{ram} %</span>
      </label>
      <p className="text-xs">{de
        ? `Gerechnet wird nur, solange die CPU-Last (1 min, je Kern) und der belegte RAM unter der Grenze liegen; je höher die CPU-Grenze, desto mehr Rechenprozesse (Kerne × Grenze, begrenzt durch freien RAM) und desto länger rechnet jeder Takt.${e.cpu_max < 100 ? ` Höchstens ${e.cpu_max} % auf diesem Knoten.` : ""}${e.quelle === "vorgabe" ? " Derzeit die Vorgabe aus der Konfiguration." : ""}`
        : `Recomputation only runs while CPU load (1 min, per core) and used RAM stay below the limit; the higher the CPU limit, the more worker processes (cores × limit, capped by free RAM) and the longer each cycle computes.${e.cpu_max < 100 ? ` At most ${e.cpu_max} % on this node.` : ""}${e.quelle === "vorgabe" ? " Currently the default from the configuration." : ""}`}</p>
      {geaendert && <button onClick={speichern} disabled={laeuft} className="rounded bg-cyan-600 px-3 py-1 text-white disabled:opacity-50">{de ? "Speichern & anwenden" : "Save & apply"}</button>}
      {fehler && <p className="text-red-700 dark:text-red-300">{fehler}</p>}
    </div>
  );
}
// Warum gerade (nicht) automatisch nachgerechnet wird — Gruende aus nachrechnen.freigabe()
// Ergebnis eines von Hand ausgeloesten Abgleichs (sync.lauf): Summe der neuen Eintraege statt rohem JSON.
function abgleichText(r: Record<string, unknown>, de: boolean): string {
  let n = 0;
  const zaehlen = (v: unknown): void => {
    if (typeof v === "number") n += v;
    else if (v && typeof v === "object" && !Array.isArray(v)) Object.entries(v as Record<string, unknown>)
      .forEach(([k, x]) => { if (!k.startsWith("hotswap")) zaehlen(x); });
  };
  Object.entries(r).forEach(([k, v]) => { if (!k.startsWith("hotswap")) zaehlen(v); });
  return n ? (de ? `Abgeglichen: ${n} neue Einträge.` : `Synced: ${n} new entries.`) : (de ? "Abgeglichen: nichts Neues." : "Synced: nothing new.");
}
function nachrechnenText(n: NonNullable<Auswertung["nachrechnen"]>, de: boolean): string {
  if (!n.an) return de ? "neu auswerten (scripts/federation/auswertung-nachziehen.py) — automatisches Nachrechnen ist aus (FED_AUTO_NACHRECHNEN=0)"
    : "re-analyse (scripts/federation/auswertung-nachziehen.py) — automatic recomputation is off (FED_AUTO_NACHRECHNEN=0)";
  // 02.12.2026: Sessions im Zeitraum eines laufenden Events werden zurueckgestellt, nicht der ganze Knoten
  const ev = n.im_event ? (de ? ` — ${n.im_event} im Zeitraum eines laufenden Events, die folgen nach dessen Ende` : ` — ${n.im_event} within a running event's period, these follow after it ends`) : "";
  if (n.laeuft && n.fassung?.notfall) return (de ? "Notfall-Neuberechnung läuft (Wurzel-signierte Fassung, sofort)" : "emergency recomputation running (root-signed version, immediate)") + ev;
  if (n.laeuft) return (de ? "wird automatisch nachgerechnet (im Abgleich-Takt, in kleinen Portionen)" : "being recomputed automatically (in the sync cycle, in small batches)") + ev;
  // 02.12.2026: vor dem Stichtag wird vorgerechnet (Schattenkopie), am Stichtag nur umgeschaltet
  if (n.grund === "vor_gilt_ab" && n.ab) {
    const sch = n.schatten ? (de ? `, vorgerechnet ${n.schatten.vorgerechnet} von ${n.schatten.noetig}` : `, precomputed ${n.schatten.vorgerechnet} of ${n.schatten.noetig}`) : "";
    return de ? `Umschalten am ${n.ab.slice(0, 16).replace("T", " ")} UTC${sch}` : `switches at ${n.ab.slice(0, 16).replace("T", " ")} UTC${sch}`;
  }
  if (n.grund === "event") return de ? "automatisches Nachrechnen wartet: laufende Events gerade nicht prüfbar" : "automatic recomputation waiting: running events cannot be checked right now";
  if (n.grund === "last") return de ? "automatisches Nachrechnen wartet auf weniger Last" : "automatic recomputation waiting for lower load";
  if (n.grund === "keine_fassung") return de ? "wird automatisch nachgerechnet, sobald eine Fassung diesen Stand ankündigt" : "will be recomputed automatically once a version announces this state";
  return de ? "automatisches Nachrechnen gerade nicht möglich" : "automatic recomputation currently not possible";
}
// 03.12.2026 (Jan): die Box steht im Reiter Auswertung zwischen „Stand dieses Knotens" und „Fassungen", nicht mehr in der Uebersicht.
function GemeinsameAuswertung({ de }: { de: boolean }) {
  const [a, setA] = useState<Auswertung | null>(null);
  useEffect(() => { fedGet<Auswertung>("/api/fed/admin/auswertung").then(setA).catch(() => setA(null)); }, []);
  if (!a) return null;
  const e = a.eigene, f = a.fassung;
  const warn = (e && !e.fertig) || (f && !f.gueltig) || a.teile.geo === "fehlt";
  return (
    <div className={`rounded p-3 text-sm ${warn ? "bg-amber-500/15" : "bg-emerald-500/10"}`}>
      <h3 className="font-semibold">{de ? "Gemeinsame Auswertung" : "Shared analysis"}: <span className="font-mono">{a.fingerabdruck}</span></h3>
      {e && <p>{de ? `Eigene Sessions mit diesem Stand gerechnet: ${e.aktuell} von ${e.gesamt}` : `Own sessions computed with this state: ${e.aktuell} of ${e.gesamt}`}
        {!e.fertig && <span className="font-semibold text-amber-700 dark:text-amber-300"> — {a.nachrechnen ? nachrechnenText(a.nachrechnen, de) : (de ? "neu auswerten (scripts/federation/auswertung-nachziehen.py)" : "re-analyse (scripts/federation/auswertung-nachziehen.py)")}</span>}
        {a.nachrechnen && a.nachrechnen.ausgelassen > 0 && <span> · {de ? `${a.nachrechnen.ausgelassen} ausgelassen (festgehaltene Auswertung oder Fehler)` : `${a.nachrechnen.ausgelassen} skipped (pinned analysis or error)`}</span>}</p>}
      {a.nachrechnen?.an && a.nachrechnen.einstellung && <NachrechnenLast n={a.nachrechnen} de={de} />}
      {a.teile.geo === "fehlt" && <p className="font-semibold text-amber-700 dark:text-amber-300">{de ? "Geodaten (Küste) fehlen — die Sportart-Regel rechnet sonst anders." : "Geodata (coastline) missing — the sport rule computes differently."}</p>}
      {f ? (<p>{de ? "Fassung" : "Version"}: {f.aktuell ?? "—"} · {f.gueltig ? (de ? "gültig" : "valid") : <span className="font-semibold text-amber-700 dark:text-amber-300">{de ? "dieser Stand ist keine gültige Fassung — Einträge zählen bei Partnern nicht" : "this state is not a valid version — entries do not count at partners"}</span>}
        {f.naechste && <> · {de ? "angekündigt" : "announced"}: {f.naechste.fassung} {de ? "ab" : "from"} {f.naechste.gilt_ab.slice(0, 10)}{f.naechste.fingerabdruck === a.fingerabdruck ? (de ? " (schon eingespielt)" : " (already installed)") : ""}</>}</p>)
        : <p className="text-slate-500">{de ? "Noch keine Fassung in der Serverliste angekündigt — Abweichungen werden nur angezeigt." : "No version announced in the server list yet — mismatches are only shown."}</p>}
    </div>
  );
}
