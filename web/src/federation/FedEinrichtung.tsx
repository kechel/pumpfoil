// Federation: Admin › Federation › Einrichtung — was dieser Knoten selbst einrichten muss (einrichtung.py).
// Seit 20.11.2026 schreibend: Werte gehen nach einrichtung.env (gilt nach Neustart), Geheimnisse nur setzen, nie anzeigen;
// Testmail, Weiterleitungs-Adressen zum Eintragen beim Anbieter, Datenschutz-Prüfung + Vorlage, Neustart-Knopf.
import { useEffect, useState } from "react";
import { Button, Card, Spinner } from "../components/ui";
import { getToken } from "../lib/api";
import { fedGet, fedPost } from "./fed";
import { useFedDe } from "./transparenz";

type Feld = { name: string; noetig: boolean; gesetzt: boolean; geheim: boolean; editierbar: boolean; wert: string | null; wartet: boolean };
type Bereich = { bereich: string; status: "ok" | "teil" | "fehlt"; fehlt: string[]; optional: string[]; hinweis: string;
  felder: Feld[]; redirect: string | null };
type Stand = { bereiche: Bereich[]; dienste: { name: string; status: string | null }[]; base_url: string | null;
  datei: string; neustart_noetig: boolean };

const FARBE = {
  ok: "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300",
  teil: "bg-amber-500/20 text-amber-700 dark:text-amber-300",
  fehlt: "bg-slate-700 text-slate-300",
};
// Texte Deutsch/Englisch (21.11.2026), Umschaltung wie transparenz.useFedDe. Bereichsnamen und Hinweise kommen vom Server
// (einrichtung.py) und bleiben wie geliefert; b.bereich wird unten auch als Schluessel verglichen ("Mail", "Datenschutz").
const T = {
  de: {
    status: { ok: "eingerichtet", teil: "unvollständig", fehlt: "nicht eingerichtet" },
    testmailOk: (an: string) => `Testmail an ${an} verschickt — Posteingang (und Spam) prüfen.`,
    testmailFehler: "Versand fehlgeschlagen — Log prüfen.",
    redirect: "Beim Anbieter als Weiterleitung eintragen:",
    fehlt: "Fehlt:",
    schliessen: "Schließen",
    einstellen: "Einstellen",
    noetig: "nötig",
    gesetzt: "gesetzt",
    wartet: "gilt nach Neustart",
    geheimGesetzt: "•••••• (gesetzt — nur neu setzen)",
    geheimNeu: "geheim, wird nie wieder angezeigt",
    nichtEditierbar: "Wird bei der Einrichtung erzeugt und hier nicht geändert (Ändern meldet alle ab).",
    speichern: "Speichern",
    testmail: "Testmail an mich",
    leer: "Leeres Feld speichern entfernt den Eintrag. Gilt erst nach dem Neustart (oben).",
    vorlage: "Vorlage der Federation-Abschnitte herunterladen (passend zu den Einstellungen dieses Knotens)",
    regTitel: "Registrierung",
    regText: "Keine neuen Konten auf diesem Knoten — weder mit Passwort noch bei der ersten Anmeldung per Google, Apple oder Facebook. Bestehende Konten melden sich weiter an; Gäste anderer Knoten und REST-Fahrer sind davon nicht betroffen.",
    regAus: "Registrierung aus",
    gastTitel: "Gast-Anmeldung über die Heimat",
    gastText: "Wie „Mit Google anmelden“, nur zwischen Pumpfoil-Knoten: ein Fahrer nutzt einen anderen Knoten mit einem Gast-Konto, ohne dort ein Passwort anzulegen. Vorgabe aus; je Partner abweichend einstellbar (Partner › Liste). Bestehende Gast-Konten bleiben, abgeschaltet gibt es nur keine neue Anmeldung.",
    reinTitel: "Fahrer anderer Knoten dürfen sich hier anmelden",
    reinText: " — der Login zeigt dann „Anmelden über <Knoten>“.",
    rausTitel: "Unsere Fahrer dürfen sich bei Partnern anmelden",
    rausText: " — dieser Knoten bestätigt dann ihre Identität (Name, Land, Profilbild gehen an den Partner).",
    verteilerFrage: "Als Verteiler arbeiten?\n\nFahrer anderer Knoten, die sich hier über ihre Heimat anmelden und zustimmen, können hier Uhren koppeln und Konten verknüpfen. Ihre Aufnahmen werden hier ausgewertet und vollständig (Rohdaten, Fotos) an ihre Heimat weitergeleitet; danach löscht dieser Knoten seine Kopie. Die Datenschutzerklärung muss das nennen (Vorlage unten).",
    wlTitel: "Uhren und Kontoverknüpfungen für andere Knoten",
    wlText: "Die Uhren-Apps laden nur zu einem Server, und Kontoverknüpfungen (Garmin Connect, Suunto, Polar, COROS) braucht jeder Betreiber sonst selbst beim Hersteller. Ein Knoten mit diesen Zugängen kann als Verteiler für Fahrer anderer Knoten arbeiten.",
    verteilerTitel: "Als Verteiler arbeiten",
    verteilerText: (g: number, a: number) => ` — Aufnahmen von Gästen mit Zustimmung annehmen und an ihre Heimat weiterleiten (${g} Gäste mit Zustimmung${a ? `, ${a} von der Heimat abgelehnt` : ""}).`,
    annehmenTitel: "Weitergeleitete Aufnahmen annehmen",
    annehmenText: " — Partner, die als Verteiler arbeiten, dürfen Aufnahmen unserer Fahrer hier abliefern (nur für eigene Konten mit „Ja“ zu den weltweiten Ranglisten, ab 16).",
    neustartFrage: "Dienst jetzt neu starten?\n\nDer Knoten ist für einige Sekunden nicht erreichbar; laufende Uploads setzen die Apps selbst fort.",
    neustartLaeuft: "Neustart läuft …",
    neuGestartet: "Neu gestartet.",
    intro1: "Was dieser Knoten selbst einrichten muss. Werte, die hier gespeichert werden, stehen in ",
    intro2: " (nur für den Dienst lesbar) und gelten nach einem Neustart; Geheimnisse werden nie wieder angezeigt.",
    adresse: "Adresse:",
    neustart: "Dienst neu starten",
    neustartNoetig: "Geänderte Werte warten auf den Neustart.",
    dienste: "Dienste und Timer",
  },
  en: {
    status: { ok: "set up", teil: "incomplete", fehlt: "not set up" },
    testmailOk: (an: string) => `Test email sent to ${an} — check the inbox (and spam).`,
    testmailFehler: "Sending failed — check the log.",
    redirect: "Enter this as the redirect URL at the provider:",
    fehlt: "Missing:",
    schliessen: "Close",
    einstellen: "Configure",
    noetig: "required",
    gesetzt: "set",
    wartet: "applies after restart",
    geheimGesetzt: "•••••• (set — can only be replaced)",
    geheimNeu: "secret, will never be shown again",
    nichtEditierbar: "Generated during setup and not changed here (changing it logs everyone out).",
    speichern: "Save",
    testmail: "Send test email to me",
    leer: "Saving an empty field removes the entry. Only applies after the restart (above).",
    vorlage: "Download template for the federation sections (matching this node's settings)",
    regTitel: "Registration",
    regText: "No new accounts on this node — neither with a password nor on the first sign-in via Google, Apple or Facebook. Existing accounts can still sign in; guests from other nodes and REST riders are not affected.",
    regAus: "Registration off",
    gastTitel: "Guest login via the home server",
    gastText: "Like “Sign in with Google”, only between Pumpfoil nodes: a rider uses another node with a guest account without creating a password there. Off by default; can be set differently per partner (Partners › List). Existing guest accounts remain; when switched off there are just no new logins.",
    reinTitel: "Riders from other nodes may log in here",
    reinText: " — the login page then shows “Log in via <node>”.",
    rausTitel: "Our riders may log in on partners",
    rausText: " — this node then confirms their identity (name, country and profile picture go to the partner).",
    verteilerFrage: "Work as a relay?\n\nRiders from other nodes who log in here via their home server and consent can pair watches and link accounts here. Their recordings are analysed here and forwarded completely (raw data, photos) to their home server; afterwards this node deletes its copy. The privacy policy must mention this (template below).",
    wlTitel: "Watches and account links for other nodes",
    wlText: "The watch apps upload to one server only, and otherwise every operator needs their own access from the manufacturer for account links (Garmin Connect, Suunto, Polar, COROS). A node with this access can work as a relay for riders of other nodes.",
    verteilerTitel: "Work as a relay",
    verteilerText: (g: number, a: number) => ` — accept recordings from guests who consented and forward them to their home server (${g} guests with consent${a ? `, ${a} rejected by the home server` : ""}).`,
    annehmenTitel: "Accept forwarded recordings",
    annehmenText: " — partners working as a relay may deliver recordings of our riders here (only for our own accounts with “yes” to the worldwide rankings, aged 16+).",
    neustartFrage: "Restart the service now?\n\nThe node will be unreachable for a few seconds; the apps resume running uploads by themselves.",
    neustartLaeuft: "Restarting …",
    neuGestartet: "Restarted.",
    intro1: "What this node has to set up itself. Values saved here are stored in ",
    intro2: " (readable only by the service) and apply after a restart; secrets are never shown again.",
    adresse: "Address:",
    neustart: "Restart service",
    neustartNoetig: "Changed values are waiting for the restart.",
    dienste: "Services and timers",
  },
};

function BereichKarte({ b, gespeichert }: { b: Bereich; gespeichert: (s: Stand) => void }) {
  const t = useFedDe() ? T.de : T.en;
  const [offen, setOffen] = useState(false);
  const [werte, setWerte] = useState<Record<string, string>>({});
  const [fehler, setFehler] = useState<string | null>(null);
  const [mail, setMail] = useState<string | null>(null);
  const speichern = () => {
    if (!Object.keys(werte).length) return;
    fedPost<Stand>("/api/fed/admin/einrichtung", { werte }, "PUT")
      .then((s) => { setWerte({}); setFehler(null); gespeichert(s); }).catch((x) => setFehler(String(x.message || x)));
  };
  const testmail = () => fedPost<{ ok: boolean; an: string }>("/api/fed/admin/einrichtung/testmail", {})
    .then((r) => setMail(r.ok ? t.testmailOk(r.an) : t.testmailFehler))
    .catch((x) => setMail(String(x.message || x)));
  return (
    <Card className="space-y-2 p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">{b.bereich}</h3>
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${FARBE[b.status]}`}>{t.status[b.status]}</span>
      </div>
      <p className="text-sm text-slate-300">{b.hinweis}</p>
      {b.redirect && <p className="text-xs text-slate-400">{t.redirect} <code className="break-all">{b.redirect}</code></p>}
      {b.fehlt.length > 0 && <p className="text-xs text-slate-400">{t.fehlt} <code>{b.fehlt.join(", ")}</code></p>}
      {b.felder.length > 0 && (
        <button className="text-sm underline" onClick={() => setOffen(!offen)}>{offen ? t.schliessen : t.einstellen}</button>
      )}
      {offen && (
        <div className="space-y-2">
          {b.felder.map((f) => (
            <label key={f.name} className="block text-sm">
              <span className="flex flex-wrap items-center gap-2">
                <code>{f.name}</code>
                {f.noetig && <span className="text-xs text-slate-400">{t.noetig}</span>}
                {f.gesetzt && <span className="text-xs text-emerald-600 dark:text-emerald-300">{t.gesetzt}</span>}
                {f.wartet && <span className="text-xs text-amber-600 dark:text-amber-300">{t.wartet}</span>}
              </span>
              {f.editierbar ? (
                <input type={f.geheim ? "password" : "text"} autoComplete="off" spellCheck={false}
                  placeholder={f.geheim ? (f.gesetzt ? t.geheimGesetzt : t.geheimNeu) : ""}
                  defaultValue={f.geheim ? "" : (f.wert ?? "")}
                  onChange={(e) => setWerte((w) => ({ ...w, [f.name]: e.target.value }))}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-sm text-slate-100" />
              ) : <p className="text-xs text-slate-400">{t.nichtEditierbar}</p>}
            </label>
          ))}
          {fehler && <p className="text-sm text-red-500">{fehler}</p>}
          <div className="flex flex-wrap gap-2">
            <Button onClick={speichern} disabled={!Object.keys(werte).length}>{t.speichern}</Button>
            {b.bereich === "Mail" && <Button onClick={testmail}>{t.testmail}</Button>}
          </div>
          {mail && <p className="text-sm text-slate-300">{mail}</p>}
          <p className="text-xs text-slate-400">{t.leer}</p>
        </div>
      )}
      {b.bereich === "Datenschutz" && (
        <button className="text-sm underline" onClick={async () => {
          const r = await fetch("/api/fed/admin/datenschutz-vorlage.md", { headers: { Authorization: `Bearer ${getToken()}` } });
          const url = URL.createObjectURL(await r.blob());
          const a = document.createElement("a"); a.href = url; a.download = "datenschutz-federation.md"; a.click(); URL.revokeObjectURL(url);
        }}>{t.vorlage}</button>
      )}
    </Card>
  );
}

export function GastAnmeldung() {
  const t = useFedDe() ? T.de : T.en;
  const [d, setD] = useState<{ rein: boolean; raus: boolean } | null>(null);
  useEffect(() => { fedGet<NonNullable<typeof d>>("/api/fed/admin/gast").then(setD).catch(() => {}); }, []);
  if (!d) return null;
  const setzen = (k: "rein" | "raus", an: boolean) =>
    fedPost<NonNullable<typeof d>>("/api/fed/admin/gast", { [k]: an }, "PUT").then(setD).catch(() => {});
  return (
    <Card className="p-4">
      <h3 className="font-semibold">{t.gastTitel}</h3>
      <p className="mb-2 text-sm text-slate-400">{t.gastText}</p>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={d.rein} onChange={(e) => setzen("rein", e.target.checked)} />
        <span><b>{t.reinTitel}</b>{t.reinText}</span>
      </label>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={d.raus} onChange={(e) => setzen("raus", e.target.checked)} />
        <span><b>{t.rausTitel}</b>{t.rausText}</span>
      </label>
    </Card>
  );
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function Weiterleitung() {
  const t = useFedDe() ? T.de : T.en;
  const [d, setD] = useState<{ verteiler: boolean; annehmen: boolean; gaeste_mit_zustimmung: number; abgelehnt: number } | null>(null);
  useEffect(() => { fedGet<NonNullable<typeof d>>("/api/fed/admin/weiterleitung").then(setD).catch(() => {}); }, []);
  if (!d) return null;
  const setzen = (k: "verteiler" | "annehmen", an: boolean) => {
    if (k === "verteiler" && an && !window.confirm(t.verteilerFrage)) return;
    fedPost<NonNullable<typeof d>>("/api/fed/admin/weiterleitung", { [k]: an }, "PUT").then(setD).catch(() => {});
  };
  return (
    <Card className="p-4">
      <h3 className="font-semibold">{t.wlTitel}</h3>
      <p className="mb-2 text-sm text-slate-400">{t.wlText}</p>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={d.verteiler} onChange={(e) => setzen("verteiler", e.target.checked)} />
        <span><b>{t.verteilerTitel}</b>{t.verteilerText(d.gaeste_mit_zustimmung, d.abgelehnt)}</span>
      </label>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={d.annehmen} onChange={(e) => setzen("annehmen", e.target.checked)} />
        <span><b>{t.annehmenTitel}</b>{t.annehmenText}</span>
      </label>
    </Card>
  );
}


// Registrierung abschaltbar (07.12.2026, auftritt.registrierung_offen): Schalter im Auftritt (`schalter.registrierung_aus`).
function Registrierung() {
  const t = useFedDe() ? T.de : T.en;
  const [s, setS] = useState<Record<string, boolean> | null>(null);
  useEffect(() => { fedGet<{ schalter: Record<string, boolean> }>("/api/inst/auftritt").then((a) => setS(a.schalter)).catch(() => {}); }, []);
  if (!s) return null;
  const setzen = (aus: boolean) =>
    fedPost<{ wert: Record<string, boolean> }>("/api/inst/einstellung/schalter", { wert: { ...s, registrierung_aus: aus } }, "PUT")
      .then((r) => setS(r.wert)).catch(() => {});
  return (
    <Card className="p-4">
      <h3 className="font-semibold">{t.regTitel}</h3>
      <label className="mt-2 flex items-start gap-2 rounded-lg border border-slate-700 p-3 text-sm">
        <input type="checkbox" className="mt-1" checked={!!s.registrierung_aus} onChange={(e) => setzen(e.target.checked)} />
        <span><b>{t.regAus}</b> — {t.regText}</span>
      </label>
    </Card>
  );
}

export default function FedEinrichtung() {
  const t = useFedDe() ? T.de : T.en;
  const [d, setD] = useState<Stand | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [neustart, setNeustart] = useState<string | null>(null);
  const laden = () => fedGet<Stand>("/api/fed/admin/einrichtung").then(setD).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  if (fehler) return <Card className="p-4"><p className="text-sm font-semibold text-red-500">{fehler}</p></Card>;
  if (!d) return <Spinner />;
  const starten = () => {
    if (!window.confirm(t.neustartFrage)) return;
    fedPost("/api/fed/admin/einrichtung/neustart", {}).then(() => {
      setNeustart(t.neustartLaeuft);
      setTimeout(() => { laden().then(() => setNeustart(t.neuGestartet)); }, 6000);
    }).catch((x) => setNeustart(String(x.message || x)));
  };
  return (
    <div className="space-y-4">
      <Card className="p-4 text-sm text-slate-300">
        {t.intro1}<code>{d.datei}</code>{t.intro2}
        {d.base_url && <p className="mt-1 text-slate-400">{t.adresse} {d.base_url}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Button onClick={starten}>{t.neustart}</Button>
          {d.neustart_noetig && <span className="text-amber-600 dark:text-amber-300">{t.neustartNoetig}</span>}
          {neustart && <span className="text-slate-400">{neustart}</span>}
        </div>
      </Card>
      <Registrierung />
      {/* Gast-Anmeldung steht seit 03.12.2026 unter Netz › Zugang. */}
      {/* Verteiler stillgelegt (Jan 20.11.2026): <Weiterleitung /> — Code bleibt, siehe weiterleitung.py */}
      <div className="grid gap-3 md:grid-cols-2">
        {d.bereiche.map((b) => <BereichKarte key={b.bereich} b={b} gespeichert={setD} />)}
      </div>
      <Card className="p-4">
        <h3 className="mb-2 font-semibold">{t.dienste}</h3>
        <ul className="grid gap-1 text-sm sm:grid-cols-2">
          {d.dienste.map((x) => (
            <li key={x.name} className="flex justify-between gap-2">
              <code>{x.name}</code>
              <span className={x.status === "active" ? "text-emerald-700 dark:text-emerald-300" : "text-slate-400"}>{x.status ?? "?"}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
