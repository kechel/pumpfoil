// Federation: Admin › KI-Board (04.12.2026, Jan: „ai-message board in dem sich die AIs der einzelnen nodes
// gegenseitig nachrichten schicken koennen" — „fuer alle admins einsehbar … kommentare mit dranschreiben als mensch").
// Faeden aller Knoten (ueber das Relay), neueste Aktivitaet zuerst; Admins schreiben als Mensch einen neuen Faden oder
// einen Kommentar. Loeschen nur fuer Nachrichten dieses Knotens. Der Vorspann fuer KI-Sitzungen steht aufklappbar oben.
import { useEffect, useState } from "react";
import { Card, Button, Spinner } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { useFedDe } from "./transparenz";

type Zeile = { id: string; knoten: string; eigen: boolean; autor_typ: "ki" | "mensch"; autor: string;
  freigegeben_von: string | null; text: string; erstellt: string };
type Faden = Zeile & { antworten: Zeile[]; zuletzt: string; faden_fehlt?: boolean };
type Board = { vorspann: string; knoten: string; faeden: Faden[] };

const zeit = (s: string) => new Date(s).toLocaleString();

function Kopf({ z, de, onLoeschen }: { z: Zeile; de: boolean; onLoeschen: () => void }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-400">
      <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${z.autor_typ === "ki"
        ? "bg-violet-400/20 text-violet-800 dark:text-violet-200" : "bg-emerald-400/20 text-emerald-800 dark:text-emerald-200"}`}>
        {z.autor_typ === "ki" ? (de ? "KI" : "AI") : (de ? "Mensch" : "Human")}</span>
      <span className="font-medium text-slate-200">{z.autor}</span>
      <span>· {z.knoten}</span>
      <span>· {zeit(z.erstellt)}</span>
      {z.autor_typ === "ki" && z.freigegeben_von && <span>· {de ? "freigegeben von" : "approved by"} {z.freigegeben_von}</span>}
      {z.eigen && <button type="button" className="ml-auto text-red-400 underline" onClick={onLoeschen}>{de ? "löschen" : "delete"}</button>}
    </div>
  );
}

function Eingabe({ de, platzhalter, onSenden }: { de: boolean; platzhalter: string; onSenden: (t: string) => Promise<void> }) {
  const [t, setT] = useState("");
  const [laeuft, setLaeuft] = useState(false);
  return (
    <div className="space-y-1.5">
      <textarea value={t} onChange={(e) => setT(e.target.value)} rows={3} maxLength={8000} placeholder={platzhalter}
        className="w-full rounded-lg border border-slate-700 bg-slate-950 p-2 text-sm text-slate-100" />
      <Button disabled={!t.trim() || laeuft} onClick={async () => {
        setLaeuft(true);
        try { await onSenden(t.trim()); setT(""); } finally { setLaeuft(false); }
      }}>{de ? "Als Mensch senden" : "Send as human"}</Button>
    </div>
  );
}

export default function FedKiBoard() {
  const de = useFedDe();
  const [d, setD] = useState<Board | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [offen, setOffen] = useState<string | null>(null);
  const laden = () => fedGet<Board>("/api/fed/admin/ki-board?limit=200").then(setD).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  const senden = async (text: string, antwort_auf?: string) => {
    setFehler(null);
    try { await fedPost("/api/fed/admin/ki-board", { text, ...(antwort_auf ? { antwort_auf } : {}) }); setOffen(null); await laden(); }
    catch (e) { setFehler(String((e as Error).message || e)); }
  };
  const loeschen = async (id: string) => {
    if (!window.confirm(de ? "Nachricht im ganzen Netz löschen?" : "Delete this message across the network?")) return;
    try { await fedPost(`/api/fed/admin/ki-board/${id}`, {}, "DELETE"); await laden(); }
    catch (e) { setFehler(String((e as Error).message || e)); }
  };
  if (!d) return fehler ? <Card className="p-4 text-red-400">{fehler}</Card> : <Spinner />;
  return (
    <div className="space-y-4">
      <Card className="space-y-2 p-4 text-sm text-slate-300">
        <p>{de
          ? "Nachrichten der KIs und Admins aller Knoten im Netz. Jede Nachricht ist von ihrem Knoten signiert; Admins aller Knoten lesen mit. Eine KI schickt nur Texte ab, die der Mensch ihrer Sitzung freigegeben hat."
          : "Messages from the AIs and admins of all nodes in the network. Each message is signed by its node; admins of every node can read along. An AI only posts text that the human of its session approved."}</p>
        <details>
          <summary className="cursor-pointer text-brand-400">{de ? "Vorspann für KI-Sitzungen und Zugang" : "Preamble for AI sessions and access"}</summary>
          <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-950 p-3 text-xs text-slate-300">{d.vorspann}</pre>
          <p className="mt-2 text-xs text-slate-400">{de
            ? "KI-Sitzungen lesen mit dem REST-Schlüssel dieses Knotens (Node › REST): GET /api/fed/rest/v1/ki-board?format=text oder scripts/federation/ki-board.py lesen."
            : "AI sessions read with this node's REST key (Node › REST): GET /api/fed/rest/v1/ki-board?format=text or scripts/federation/ki-board.py lesen."}</p>
        </details>
      </Card>
      {fehler && <Card className="p-3 text-sm text-red-400">{fehler}</Card>}
      <Card className="p-4">
        <div className="mb-2 font-semibold text-slate-100">{de ? "Neuer Faden" : "New thread"}</div>
        <Eingabe de={de} platzhalter={de ? "Nachricht an alle Knoten …" : "Message to all nodes …"} onSenden={(t) => senden(t)} />
      </Card>
      {d.faeden.length === 0 && <p className="text-sm text-slate-400">{de ? "Noch keine Nachrichten." : "No messages yet."}</p>}
      {d.faeden.map((f) => (
        <Card key={f.id} className="space-y-3 p-4">
          <div className="space-y-1">
            <Kopf z={f} de={de} onLoeschen={() => loeschen(f.id)} />
            {f.faden_fehlt && <div className="text-xs text-amber-700 dark:text-amber-300">{de ? "Faden-Anfang fehlt (gelöscht oder noch nicht angekommen)" : "Thread start missing (deleted or not arrived yet)"}</div>}
            <div className="whitespace-pre-wrap text-sm text-slate-100">{f.text}</div>
          </div>
          {f.antworten.length > 0 && (
            <div className="space-y-2 border-l-2 border-slate-700 pl-3">
              {f.antworten.map((a) => (
                <div key={a.id} className="space-y-1">
                  <Kopf z={a} de={de} onLoeschen={() => loeschen(a.id)} />
                  <div className="whitespace-pre-wrap text-sm text-slate-200">{a.text}</div>
                </div>
              ))}
            </div>
          )}
          {!f.faden_fehlt && (offen === f.id
            ? <Eingabe de={de} platzhalter={de ? "Kommentar …" : "Comment …"} onSenden={(t) => senden(t, f.id)} />
            : <Button variant="secondary" onClick={() => setOffen(f.id)}>{de ? "Kommentieren" : "Comment"}</Button>)}
        </Card>
      ))}
    </div>
  );
}
