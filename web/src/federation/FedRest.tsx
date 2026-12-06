// Federation: Admin › Federation › REST (19.11.2026, Jan: „Admin-Seite für REST-Schlüssel", „Begrenzung je
// Anbieter"). Anbieter anlegen, Schluessel ausgeben (nur einmal sichtbar), wechseln, widerrufen, Anbieter abschalten,
// Grenzen je Minute. Der Master-Token (FED_REST_MASTER in .env) erscheint als Anbieter „Betreiber" ohne Schluessel.
import { useEffect, useState } from "react";
import { Card, Button, Spinner } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { getToken } from "../lib/api";
import { useFedDe } from "./transparenz";

type Schluessel = { praefix: string; angelegt: string; laeuft_ab: string | null; zuletzt: string | null; widerrufen: string | null };
type Anbieter = { id: number; name: string; aktiv: boolean; master: boolean; angelegt: string; max_anfragen_min: number;
  max_uploads_min: number; fahrer: number;
  webhook: { url: string; gesendet_bis: number; fehler: number; letzter_versuch: string | null; letzter_status: string | null } | null; sessions: number; schluessel: Schluessel[] };
const tag = (s: string | null) => (s ? new Date(s).toLocaleString() : "—");

export default function FedRest() {
  const de = useFedDe();
  const [d, setD] = useState<{ anbieter: Anbieter[]; master_gesetzt: boolean } | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [neuName, setNeuName] = useState("");
  const [neuTage, setNeuTage] = useState(365);
  const [klartext, setKlartext] = useState<{ name: string; schluessel: string } | null>(null);
  const laden = () => fedGet<{ anbieter: Anbieter[]; master_gesetzt: boolean }>("/api/fed/admin/rest-anbieter").then(setD)
    .catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  // Doku mit der Adresse dieses Knotens (Admin-Token noetig -> per fetch holen und als Datei speichern)
  const doku = async () => {
    try {
      const tok = getToken();
      const r = await fetch("/api/fed/admin/rest-doku.md", { headers: tok ? { Authorization: `Bearer ${tok}` } : {} });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "")?.[1] || "rest-api.md";
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) { setFehler(String((e as Error).message || e)); }
  };
  const tun = (p: Promise<unknown>) => p.then(() => laden()).catch((e) => setFehler(String(e.message || e)));
  if (!d) return fehler ? <Card className="p-4"><p className="text-sm font-semibold text-red-500">{fehler}</p></Card> : <Spinner />;
  return (
    <div className="space-y-4">
      <Card className="space-y-2 p-4">
        <h3 className="font-bold">{de ? "REST-Schnittstelle" : "REST interface"}</h3>
        {de ? <p className="text-sm text-slate-300">Plattformen laden über <code>/api/fed/rest/v1</code> Aufzeichnungen ihrer Fahrer
          auf diesen Knoten und holen Auswertung, Bestenlisten und Rekorde ab. Jeder Anbieter sieht nur seine eigenen Fahrer.
          Ins Netz geht nur, was Stufe 1 für jeden Fahrer dieses Knotens ausgibt.</p>
          : <p className="text-sm text-slate-300">Platforms upload their riders' recordings to this node via <code>/api/fed/rest/v1</code>
          and fetch analysis, leaderboards and records. Each provider only sees its own riders.
          Only what level 1 releases for each rider of this node goes into the network.</p>}
        {de ? <p className="text-sm text-slate-300">Master-Token des Betreibers (<code>FED_REST_MASTER</code> in der .env):{" "}
          {d.master_gesetzt
            ? <><b>gesetzt</b> — er erscheint unten als Anbieter „Betreiber“, sobald er einmal benutzt wurde.</>
            : <><b>nicht gesetzt</b> — für den eigenen Zugang des Betreibers in der .env eintragen (mindestens 32 Zeichen).</>}</p>
          : <p className="text-sm text-slate-300">Operator master token (<code>FED_REST_MASTER</code> in .env):{" "}
          {d.master_gesetzt
            ? <><b>set</b> — it appears below as provider “Betreiber” (operator) once it has been used.</>
            : <><b>not set</b> — add it to .env for the operator's own access (at least 32 characters).</>}</p>}
        <div><Button onClick={doku}>{de ? "API-Doku herunterladen (.md, mit A2A-Anweisung)" : "Download API docs (.md, with A2A instructions)"}</Button></div>
        {fehler && <p className="text-sm font-semibold text-red-500">{fehler}</p>}
      </Card>
      {klartext && (
        <Card className="space-y-2 border border-amber-500/60 p-4">
          <p className="font-semibold text-amber-300">{de ? `Neuer Schlüssel für ${klartext.name} — nur jetzt sichtbar, bitte sicher weitergeben:` : `New key for ${klartext.name} — visible only now, please pass it on securely:`}</p>
          <code className="block break-all rounded bg-slate-900 p-2 text-sm text-slate-100">{klartext.schluessel}</code>
          <Button onClick={() => { navigator.clipboard?.writeText(klartext.schluessel); }}>{de ? "Kopieren" : "Copy"}</Button>{" "}
          <Button onClick={() => setKlartext(null)}>{de ? "Ausblenden" : "Hide"}</Button>
        </Card>
      )}
      <Card className="space-y-2 p-4">
        <h4 className="font-semibold">{de ? "Anbieter anlegen" : "Add provider"}</h4>
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-sm">Name<br />
            <input value={neuName} onChange={(e) => setNeuName(e.target.value)} className="rounded border border-slate-600 bg-slate-900 px-2 py-1 text-slate-100" /></label>
          <label className="text-sm">{de ? "Gültig (Tage)" : "Valid (days)"}<br />
            <input type="number" min={1} max={3650} value={neuTage} onChange={(e) => setNeuTage(Number(e.target.value))}
              className="w-24 rounded border border-slate-600 bg-slate-900 px-2 py-1 text-slate-100" /></label>
          <Button disabled={neuName.trim().length < 2} onClick={() => fedPost<{ schluessel: string; anbieter: Anbieter }>(
            "/api/fed/admin/rest-anbieter", { name: neuName.trim(), tage: neuTage })
            .then((r) => { setKlartext({ name: r.anbieter.name, schluessel: r.schluessel }); setNeuName(""); laden(); })
            .catch((e) => setFehler(String(e.message || e)))}>{de ? "Anlegen + Schlüssel ausgeben" : "Create + issue key"}</Button>
        </div>
      </Card>
      {d.anbieter.map((a) => (
        <Card key={a.id} className="space-y-2 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="font-semibold">{a.name}{a.master && <span className="ml-2 text-xs text-slate-400">{de ? "(Master-Token)" : "(master token)"}</span>}
              {!a.aktiv && <span className="ml-2 rounded bg-red-900/60 px-1.5 text-xs text-red-200">{de ? "abgeschaltet" : "disabled"}</span>}</h4>
            <span className="text-xs text-slate-400">{de ? `${a.fahrer} Fahrer · ${a.sessions} Sessions mit Fremd-ID · seit ${tag(a.angelegt)}`
              : `${a.fahrer} riders · ${a.sessions} sessions with external ID · since ${tag(a.angelegt)}`}</span>
          </div>
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <Grenze label={de ? "Anfragen je Minute" : "Requests per minute"} wert={a.max_anfragen_min} speichern={(v) => tun(fedPost(`/api/fed/admin/rest-anbieter/${a.id}`, { max_anfragen_min: v }, "PATCH"))} />
            <Grenze label={de ? "Uploads je Minute" : "Uploads per minute"} wert={a.max_uploads_min} speichern={(v) => tun(fedPost(`/api/fed/admin/rest-anbieter/${a.id}`, { max_uploads_min: v }, "PATCH"))} />
            <span className="text-xs text-slate-400">{de ? "0 = unbegrenzt; zu viel → 429 mit Retry-After" : "0 = unlimited; too many → 429 with Retry-After"}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {!a.master && <Button onClick={() => fedPost<{ schluessel: string }>(`/api/fed/admin/rest-anbieter/${a.id}/schluessel`, {})
              .then((r) => { setKlartext({ name: a.name, schluessel: r.schluessel }); laden(); })
              .catch((e) => setFehler(String(e.message || e)))}>{de ? "Neuer Schlüssel (Wechsel)" : "New key (rotation)"}</Button>}
            <Button onClick={() => {
              if (a.aktiv && !confirm(de ? `${a.name} abschalten? Seine Plattform kommt dann nicht mehr an die Schnittstelle (403). Die Fahrer und ihre Daten bleiben auf diesem Knoten und im Netz.`
                : `Disable ${a.name}? Its platform can then no longer reach the interface (403). The riders and their data stay on this node and in the network.`)) return;
              tun(fedPost(`/api/fed/admin/rest-anbieter/${a.id}`, { aktiv: !a.aktiv }, "PATCH"));
            }}>{a.aktiv ? (de ? "Abschalten" : "Disable") : (de ? "Wieder einschalten" : "Enable again")}</Button>
          </div>
          <p className="text-xs text-slate-400">Webhook: {a.webhook
            ? <>{a.webhook.url} · {de ? "zugestellt bis Ereignis" : "delivered up to event"} {a.webhook.gesendet_bis} · {de ? "zuletzt" : "last"} {tag(a.webhook.letzter_versuch)}
                {a.webhook.letzter_status ? ` (${a.webhook.letzter_status})` : ""}
                {a.webhook.fehler > 0 && <span className="text-red-400"> · {a.webhook.fehler} {de ? "Fehlschläge in Folge" : "consecutive failures"}</span>}</>
            : de ? "keiner — der Anbieter holt Ereignisse über GET /ereignisse ab (einrichten per PUT /webhook)"
              : "none — the provider fetches events via GET /ereignisse (set up via PUT /webhook)"}</p>
          {a.schluessel.length > 0 && (
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400">{de ? <tr><th>Präfix</th><th>angelegt</th><th>läuft ab</th><th>zuletzt benutzt</th><th /></tr>
                : <tr><th>Prefix</th><th>created</th><th>expires</th><th>last used</th><th /></tr>}</thead>
              <tbody>{a.schluessel.map((k) => (
                <tr key={k.praefix} className={k.widerrufen ? "text-slate-500 line-through" : "text-slate-200"}>
                  <td className="font-mono">pfk_{k.praefix}_…</td><td>{tag(k.angelegt)}</td><td>{tag(k.laeuft_ab)}</td><td>{tag(k.zuletzt)}</td>
                  <td>{!k.widerrufen && <button type="button" className="text-red-400 underline" onClick={() => {
                    if (confirm(de ? `Schlüssel pfk_${k.praefix}_… sofort widerrufen? Wer ihn benutzt, bekommt ab jetzt 401.`
                      : `Revoke key pfk_${k.praefix}_… immediately? Anyone using it will get 401 from now on.`))
                      tun(fedPost(`/api/fed/admin/rest-anbieter/schluessel/${k.praefix}`, {}, "DELETE"));
                  }}>{de ? "widerrufen" : "revoke"}</button>}</td>
                </tr>))}</tbody>
            </table>
          )}
        </Card>
      ))}
    </div>
  );
}

function Grenze({ label, wert, speichern }: { label: string; wert: number; speichern: (v: number) => void }) {
  const [v, setV] = useState(wert);
  const de = useFedDe();
  return (
    <label className="text-sm">{label}<br />
      <input type="number" min={0} value={v} onChange={(e) => setV(Number(e.target.value))}
        className="w-24 rounded border border-slate-600 bg-slate-900 px-2 py-1 text-slate-100" />
      {v !== wert && <button type="button" className="ml-1 text-brand-400 underline" onClick={() => speichern(v)}>{de ? "speichern" : "save"}</button>}
    </label>
  );
}
