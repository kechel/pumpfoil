/** Datenschutz des Knotens (Admin › Federation › Netz › Daten & Datenschutz; vorher Partner › Datenschutz, 01.12.2026).
 *  Jan: „je node will ich puls, location und uhrzeit genauso einschraenken koennen wie die user selber, und auch umgekehrt
 *  jeder user soll dann nochmal selber trotzdem das einschraenken koennen" — „alles als default ein".
 *  Wirksam ist ein Feld nur, wenn Knoten UND Fahrer es erlauben (server/app/federation/netzprivat.py). Gesperrte Felder
 *  sehen die Fahrer in ihrer Tabelle und im Zustimmungsdialog als „vom Server gesperrt“. Tabelle nur Anzeige, Aendern im
 *  Popup, erst mit Speichern (Muster der Admin-Listen). */
import { useEffect, useState } from "react";
import { Card } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { useFedDe, useFedTexte } from "./transparenz";
import { Dialog } from "./FedPartnerBearbeiten";

const T = {
  de: {
    titel: "Datenschutz dieses Servers im Netz",
    text: "Was dieser Server überhaupt an andere Server gibt. Fahrer können darunter weiter einschränken; was hier aus ist, steht bei ihnen als „vom Server gesperrt“ und ist nicht wählbar.",
    erlaubt: "erlaubt (Fahrer entscheiden)", gesperrt: "gesperrt — geht für keinen Fahrer ins Netz",
    feld: "Feld", stand: "Im Netz",
    hinweis: "Vorgabe: alles erlaubt. Eine Änderung gibt alle Fahrer neu aus (in Portionen, beim nächsten Abgleich). Puls aus: dieser Server nimmt auch keinen Puls von Partnern an, schon gespeicherter wird entfernt.",
    bearbeiten: "Bearbeiten", speichern: "Speichern & anwenden", abbrechen: "Abbrechen",
  },
  en: {
    titel: "Privacy of this server across the network",
    text: "What this server shares with other servers at all. Riders can restrict further; what is off here shows as “blocked by this server” for them and cannot be chosen.",
    erlaubt: "allowed (riders decide)", gesperrt: "blocked — not shared for any rider",
    feld: "Field", stand: "Across the network",
    hinweis: "Default: everything allowed. A change re-sends all riders (in portions, at the next sync). Heart rate off: this server also accepts no heart rate from partners; stored heart rate is removed.",
    bearbeiten: "Edit", speichern: "Save & apply", abbrechen: "Cancel",
  },
};

export default function FedKnotenPrivat() {
  const de = useFedDe();
  const t = de ? T.de : T.en;
  const { NETZ_FELDER_TEXT } = useFedTexte();
  const [k, setK] = useState<Record<string, boolean> | null>(null);
  const [entwurf, setEntwurf] = useState<Record<string, boolean> | null>(null);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  useEffect(() => { fedGet<Record<string, boolean>>("/api/fed/admin/netz-privat").then(setK).catch((x) => setFehler(String(x.message))); }, []);
  // Bild der Fahrt im Netz — Vorgabe fuer Fahrer ohne eigene Wahl (03.12.2026, formbild.py)
  const [fbV, setFbV] = useState<boolean | null>(null);
  const [fbE, setFbE] = useState<boolean | null>(null);
  useEffect(() => { fedGet<{ vorgabe: boolean }>("/api/fed/fahrtbild").then((r) => setFbV(r.vorgabe)).catch(() => {}); }, []);
  const fbText = (an: boolean) => de ? (an ? "an — Fahrer können es abschalten" : "aus — Fahrer können es einschalten")
    : (an ? "on — riders can switch it off" : "off — riders can switch it on");
  if (!k) return fehler ? <Card className="p-4"><p className="font-semibold text-red-500">{fehler}</p></Card> : null;
  const geaendert = !!entwurf && (NETZ_FELDER_TEXT.some((f) => !!entwurf[f.feld] !== !!k[f.feld]) || (fbE != null && fbE !== fbV));
  const speichern = () => {
    if (!entwurf) return;
    const body: Record<string, boolean> = {};
    for (const f of NETZ_FELDER_TEXT) body[f.feld] = !!entwurf[f.feld];
    setBusy(true); setFehler(null);
    const fbNeu = fbE != null && fbE !== fbV
      ? fedPost<{ vorgabe: boolean }>("/api/fed/admin/fahrtbild", { vorgabe: fbE }, "PUT").then((r) => setFbV(r.vorgabe))
      : Promise.resolve();
    Promise.all([fedPost<Record<string, boolean>>("/api/fed/admin/netz-privat", body, "PUT"), fbNeu])
      .then(([r]) => { setK(r); setEntwurf(null); })
      .catch((x) => setFehler(String(x.message))).finally(() => setBusy(false));
  };
  return (
    <Card className="p-4">
      <div className="mb-1 flex items-center justify-between gap-2">
        <h2 className="text-lg font-bold">{t.titel}</h2>
        <button className="rounded-lg border border-slate-600 px-3 py-1 text-sm font-semibold text-slate-200 hover:bg-slate-800"
          onClick={() => { setFehler(null); setEntwurf({ ...k }); setFbE(fbV); }}>{t.bearbeiten}</button>
      </div>
      <p className="mb-2 text-sm text-slate-400">{t.text}</p>
      <table className="w-full text-left text-sm">
        <thead><tr className="text-slate-400"><th className="pr-2 font-normal">{t.feld}</th><th className="font-normal">{t.stand}</th></tr></thead>
        <tbody>{NETZ_FELDER_TEXT.map((f) => (
          <tr key={f.feld} className="border-t border-slate-800 align-top">
            <td className="py-1 pr-2 font-semibold">{f.was}</td>
            <td className={`py-1 ${k[f.feld] ? "" : "font-semibold text-amber-600 dark:text-amber-400"}`}>{k[f.feld] ? t.erlaubt : t.gesperrt}</td>
          </tr>))}
          {fbV != null && (
            <tr className="border-t border-slate-800 align-top">
              <td className="py-1 pr-2 font-semibold">{de ? "Bild der Fahrt (Vorgabe)" : "Picture of the ride (default)"}</td>
              <td className="py-1">{fbText(fbV)}</td>
            </tr>)}</tbody>
      </table>
      <p className="mt-2 text-sm text-slate-400">{t.hinweis}</p>
      {entwurf && (
        <Dialog onClose={() => setEntwurf(null)}>
          <h3 className="mb-3 text-base font-bold text-slate-100">{t.titel}</h3>
          <div className="space-y-2 text-sm text-slate-200">
            {NETZ_FELDER_TEXT.map((f) => (
              <label key={f.feld} className="flex items-start gap-2 border-t border-slate-800 pt-2">
                <input type="checkbox" className="mt-1" checked={!!entwurf[f.feld]}
                  onChange={(x) => setEntwurf({ ...entwurf, [f.feld]: x.target.checked })} />
                <span><b>{f.was}</b><br /><span className="text-slate-400">{entwurf[f.feld] ? t.erlaubt : t.gesperrt}</span></span>
              </label>))}
            {fbE != null && (
              <label className="flex items-start gap-2 border-t border-slate-800 pt-2">
                <input type="checkbox" className="mt-1" checked={fbE} onChange={(x) => setFbE(x.target.checked)} />
                <span><b>{de ? "Bild der Fahrt (Vorgabe)" : "Picture of the ride (default)"}</b><br /><span className="text-slate-400">{fbText(fbE)}</span></span>
              </label>)}
            <p className="text-sm text-slate-400">{t.hinweis}</p>
            {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
            <div className="flex flex-wrap justify-end gap-2 pt-1">
              <button className="text-sm underline" onClick={() => setEntwurf(null)}>{t.abbrechen}</button>
              <button className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50"
                disabled={busy || !geaendert} onClick={speichern}>{t.speichern}</button>
            </div>
          </div>
        </Dialog>
      )}
    </Card>
  );
}
