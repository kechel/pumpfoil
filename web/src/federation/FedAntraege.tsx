// Federation: Aufnahmeantraege auf der Admin-Seite — stellen (bei einer anderen Instanz) und entscheiden.
// Annehmen geht erst mit vermerkter Vereinbarung (Datenschutz/gemeinsame Verantwortung, bei Stufe 3 Auftragsverarbeitung).
import { useEffect, useState } from "react";
import { Card, Button } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { useFedDe } from "./transparenz";
import { linkUrl } from "./Markdown";

// Antrags-Status (Server: offen/angenommen/abgelehnt) fuer englische Konten; Unbekanntes bleibt roh.
const STATUS_EN: Record<string, string> = { offen: "open", angenommen: "accepted", abgelehnt: "rejected" };

type Antrag = { id: number; instanz: string; basis_url: string; schluessel: string; betreiber: string | null;
  kontakt: string | null; impressum_url: string | null; datenschutz_url: string | null; stufe_wunsch: number;
  nachricht: string | null; status: string; vereinbarung_am: string | null; vereinbarung_art: string | null;
  notiz: string | null; stufe: number | null; grund: string | null; antwort_zugestellt: boolean; eingegangen_at: string };
type Aus = { id: number; instanz: string; status: string; stufe_wunsch: number; stufe: number | null; grund: string | null; gestellt_at: string };

function Eingang({ a, laden, fang }: { a: Antrag; laden: () => void; fang: (e: any) => void }) {
  const [v, setV] = useState({ am: a.vereinbarung_am || "", art: a.vereinbarung_art || "Vereinbarung gemeinsame Verantwortung", notiz: a.notiz || "" });
  const [stufe, setStufe] = useState(a.stufe_wunsch), [grund, setGrund] = useState(""), [abruf, setAbruf] = useState("");
  const de = useFedDe();
  return (
    <div className="rounded-lg border border-slate-700 p-3 text-sm">
      <div className="flex flex-wrap gap-3"><b>{a.instanz}</b><span>{de ? a.status : STATUS_EN[a.status] ?? a.status}</span><span>{de ? "Stufe gewünscht" : "Level requested"} {a.stufe_wunsch}</span>
        <span className="text-slate-400">{a.eingegangen_at.slice(0, 16).replace("T", " ")}</span></div>
      <div className="mt-1">{a.betreiber} · {a.kontakt}</div>
      <div className="mt-1 flex gap-3">{a.impressum_url && <a className="underline" href={linkUrl(a.impressum_url)} target="_blank" rel="noreferrer noopener">{de ? "Impressum" : "Legal notice"}</a>}
        {a.datenschutz_url && <a className="underline" href={linkUrl(a.datenschutz_url)} target="_blank" rel="noreferrer noopener">{de ? "Datenschutz" : "Privacy policy"}</a>}<span className="text-slate-400">{a.basis_url}</span></div>
      {a.nachricht && <p className="mt-1 whitespace-pre-wrap">{a.nachricht}</p>}
      <p className="mt-1 break-all font-mono text-xs">{de ? `Schlüssel ${a.schluessel} — beim Betreiber gegenprüfen` : `Key ${a.schluessel} — verify with the operator`}</p>
      {a.status === "offen" ? (
        <div className="mt-2 grid gap-2">
          <div className="flex flex-wrap gap-2">
            <input className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Vereinbart am YYYY-MM-DD" : "Agreed on YYYY-MM-DD"} value={v.am} onChange={(e) => setV({ ...v, am: e.target.value })} />
            <input className="flex-1 rounded bg-slate-800 px-2 py-1" placeholder={de ? "Art der Vereinbarung" : "Type of agreement"} value={v.art} onChange={(e) => setV({ ...v, art: e.target.value })} />
          </div>
          <textarea className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Notiz (wo liegt der Vertrag, wer hat unterschrieben …)" : "Note (where the contract is kept, who signed …)"} value={v.notiz} onChange={(e) => setV({ ...v, notiz: e.target.value })} />
          <div><Button variant="secondary" onClick={() => fedPost(`/api/fed/antraege/${a.id}/vereinbarung`, v).then(laden).catch(fang)}>{de ? "Vereinbarung vermerken" : "Record agreement"}</Button>
            {a.vereinbarung_am && <span className="ml-2">{de ? "vermerkt" : "recorded"}: {a.vereinbarung_am}, {a.vereinbarung_art}</span>}</div>
          <div className="flex flex-wrap items-center gap-2">
            <span>{de ? "Stufe" : "Level"}</span>
            <select className="rounded bg-slate-800 px-1" value={stufe} onChange={(e) => setStufe(Number(e.target.value))}>
              <option value={1}>1</option><option value={2}>2</option><option value={3}>3</option><option value={4}>4</option></select>
            <input className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Abruf-Adresse von innen (optional)" : "Internal fetch address (optional)"} value={abruf} onChange={(e) => setAbruf(e.target.value)} />
            <Button disabled={!a.vereinbarung_am} onClick={() => fedPost(`/api/fed/antraege/${a.id}/entscheiden`, { annehmen: true, stufe, abruf_url: abruf || undefined }).then(laden).catch(fang)}>{de ? "Annehmen" : "Accept"}</Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input className="flex-1 rounded bg-slate-800 px-2 py-1" placeholder={de ? "Grund der Ablehnung" : "Reason for rejection"} value={grund} onChange={(e) => setGrund(e.target.value)} />
            <Button variant="ghost" onClick={() => fedPost(`/api/fed/antraege/${a.id}/entscheiden`, { annehmen: false, grund }).then(laden).catch(fang)}>{de ? "Ablehnen" : "Reject"}</Button>
          </div>
        </div>
      ) : (
        <div className="mt-2">
          {de ? (a.status === "angenommen" ? `Angenommen mit Stufe ${a.stufe}, Vereinbarung ${a.vereinbarung_am} (${a.vereinbarung_art})` : `Abgelehnt: ${a.grund || "–"}`)
            : (a.status === "angenommen" ? `Accepted with level ${a.stufe}, agreement ${a.vereinbarung_am} (${a.vereinbarung_art})` : `Rejected: ${a.grund || "–"}`)}
          {!a.antwort_zugestellt && <span className="ml-2 font-semibold text-amber-600 dark:text-amber-300">{de ? "Antwort nicht zugestellt" : "Reply not delivered"}
            <button className="ml-2 underline" onClick={() => fedPost(`/api/fed/antraege/${a.id}/entscheiden`, { erneut_senden: true }).then(laden).catch(fang)}>{de ? "erneut senden" : "send again"}</button></span>}
        </div>
      )}
    </div>
  );
}

export default function FedAntraege() {
  const de = useFedDe();
  const [d, setD] = useState<{ eingang: Antrag[]; ausgang: Aus[] } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [neu, setNeu] = useState({ basis_url: "", abruf_url: "", schluessel: "", betreiber: "", kontakt: "", impressum_url: "", datenschutz_url: "", stufe: 1, nachricht: "" });
  const laden = () => fedGet<any>("/api/fed/antraege").then(setD).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  const fang = (e: any) => setFehler(String(e.message || e));
  const feld = (k: keyof typeof neu, ph: string) => (
    <input className="rounded bg-slate-800 px-2 py-1" placeholder={ph} value={neu[k] as string} onChange={(e) => setNeu({ ...neu, [k]: e.target.value })} />);
  return (
    <>
      <Card className="p-4">
        <h3 className="mb-2 font-bold">{de ? "Aufnahmeanträge an uns" : "Applications to join us"}</h3>
        {fehler && <p className="mb-2 font-semibold text-red-500">{fehler}</p>}
        {d && d.eingang.length === 0 && <p className="text-sm">{de ? "Keine." : "None."}</p>}
        <div className="space-y-3">{d?.eingang.map((a) => <Eingang key={a.id} a={a} laden={laden} fang={fang} />)}</div>
      </Card>
      <Card className="p-4">
        <h3 className="mb-2 font-bold">{de ? "Aufnahme bei einer anderen Instanz beantragen" : "Apply to join another instance"}</h3>
        <div className="grid gap-2 text-sm">
          {feld("basis_url", de ? "Adresse der Instanz, z. B. https://pumpfoil.org" : "Address of the instance, e.g. https://pumpfoil.org")}
          {feld("abruf_url", de ? "Abruf-Adresse von innen (optional)" : "Internal fetch address (optional)")}
          {feld("schluessel", de ? "Ihr Schlüssel (falls schon bekannt, optional)" : "Their key (if already known, optional)")}
          {feld("betreiber", de ? "Betreiber (Name/Firma/Verein)" : "Operator (name/company/club)")}
          {feld("kontakt", de ? "Kontakt (E-Mail)" : "Contact (email)")}
          {feld("impressum_url", de ? "Link Impressum" : "Link to legal notice")}
          {feld("datenschutz_url", de ? "Link Datenschutzerklärung" : "Link to privacy policy")}
          <label>{de ? "Gewünschte Stufe" : "Requested level"} <select className="ml-1 rounded bg-slate-800 px-1" value={neu.stufe} onChange={(e) => setNeu({ ...neu, stufe: Number(e.target.value) })}>
            <option value={1}>1</option><option value={2}>2</option><option value={3}>3</option><option value={4}>4</option></select></label>
          <textarea className="rounded bg-slate-800 px-2 py-1" placeholder={de ? "Nachricht" : "Message"} value={neu.nachricht} onChange={(e) => setNeu({ ...neu, nachricht: e.target.value })} />
          <div><Button onClick={() => fedPost("/api/fed/antrag-stellen", neu).then(laden).catch(fang)}>{de ? "Antrag stellen" : "Submit application"}</Button></div>
        </div>
        {d && d.ausgang.length > 0 && (
          <ul className="mt-3 list-disc pl-5 text-sm">{d.ausgang.map((a) => (
            <li key={a.id}><b>{a.instanz}</b>: {de ? a.status : STATUS_EN[a.status] ?? a.status}{a.stufe ? (de ? ` (Stufe ${a.stufe})` : ` (level ${a.stufe})`) : ""}{a.grund ? ` — ${a.grund}` : ""} · {a.gestellt_at.slice(0, 10)}</li>))}</ul>
        )}
      </Card>
    </>
  );
}
