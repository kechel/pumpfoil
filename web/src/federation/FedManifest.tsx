// Betreiber-Manifest (Review C1/C17, Jan 02.12.2026): Admin › Federation › Auftritt › Manifest.
// Uebersicht zeigt nur an; aendern im Bearbeiten-Popup (erst „Speichern & anwenden" wirkt). Dazu die Netzvereinbarung
// (aufklappbar, DE/EN) mit „Annehmen" — die Annahme steht danach signiert im Manifest (/fed/v1/manifest).
// Server: server/app/federation/manifest.py, Regeln: netzvereinbarung_de.md Abschnitt 9 (Knoten ausserhalb EU/EWR).
import { useEffect, useState } from "react";
import { Button, Card, Spinner } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { Dialog } from "./FedPartnerBearbeiten";
import Markdown from "./Markdown";
import { useFedDe } from "./transparenz";

type Eingabe = { betreiber_name: string; kontakt_datenschutz: string; rechtsraum: string; hosting_land: string; stufen: number[];
  avv_bereit: boolean; drittland_grundlage: string | null; drittland_text: string };
type Signiert = { instanz: string; ausgestellt: string; betreiber: { name: string; kontakt_datenschutz: string }; rechtsraum: string;
  hosting_land: string; eu_ewr: boolean; drittland: { grundlage: string; text: string } | null; stufen: number[]; avv_bereit: boolean;
  vereinbarung: { fassung: string; sha256: string; angenommen: string } | null };
type Partner = { instanz: string; aktiv: boolean; manifest: Signiert | null; fehlt: string[]; liste_stimmt: boolean | null; geholt: string | null };
type Stand = { gespeichert: (Eingabe & { vereinbarung?: unknown }) | null; signiert: Signiert | null; hash: string | null; liste_stimmt: boolean | null;
  fehlt: string[]; eu_ewr: string[]; grundlagen: string[]; vereinbarung: { fassung: string; sha256: string; de: string; en: string }; partner: Partner[] };

const LEER: Eingabe = { betreiber_name: "", kontakt_datenschutz: "", rechtsraum: "", hosting_land: "", stufen: [1, 2], avv_bereit: false,
  drittland_grundlage: null, drittland_text: "" };

const T = {
  de: {
    titel: "Betreiber-Manifest",
    intro: "Wer diesen Server betreibt und unter welchen Regeln — mit dem Schlüssel dieses Servers signiert, öffentlich unter /fed/v1/manifest. Die signierte Serverliste verweist darauf (Hash, Land). Andere Server zeigen ihren Fahrern daraus, wenn ein Server außerhalb der EU liegt.",
    leer: "Noch kein Manifest — ohne Manifest kommt dieser Server nicht in die Serverliste.",
    bearbeiten: "Bearbeiten", speichern: "Speichern & anwenden", abbrechen: "Abbrechen",
    betreiber: "Betreiber (Name)", kontakt: "Kontakt für Datenschutz (Mail oder Adresse)", rechtsraum: "Rechtsraum des Betreibers (Land, ISO-Code)",
    hosting: "Hosting-Land (wo die Daten liegen, ISO-Code)", stufen: "Angebotene Stufen", avv: "Bereit, einen AVV abzuschließen (nötig für Stufe 3/4 mit fremden Betreibern)",
    grundlage: "Grundlage der Übermittlung (Pflicht außerhalb von EU/EWR)", grundlageText: "Beschreibung (bei „andere“ Pflicht)",
    grundlagen: { angemessenheit: "Angemessenheitsbeschluss", standardvertragsklauseln: "Standardvertragsklauseln", bcr: "Verbindliche interne Vorschriften", andere: "Andere (beschreiben)" } as Record<string, string>,
    eu: "in EU/EWR", nichtEu: (l: string) => `Server in ${l}, außerhalb der EU`,
    vereinbarung: "Netzvereinbarung", angenommen: (f: string, d: string) => `Fassung ${f} angenommen am ${d}`,
    nichtAngenommen: "Aktuelle Fassung noch nicht angenommen.", lesen: (f: string) => `Netzvereinbarung lesen (Fassung ${f})`,
    annehmen: (f: string) => `Fassung ${f} annehmen`, annehmenFrage: (f: string) => `Netzvereinbarung Fassung ${f} für diesen Server annehmen?\n\nDie Annahme steht danach mit Zeitpunkt und Text-Hash im signierten Manifest.`,
    fehlt: "Fehlt noch", vollstaendig: "Vollständig", ausgestellt: "Stand", liste: (ok: boolean | null): string => ok == null ? "Serverliste nennt noch keinen Hash" : ok ? "stimmt mit der Serverliste überein" : "weicht von der Serverliste ab (neu listen lassen)",
    partner: "Manifeste der Partner", keinManifest: "kein Manifest", gespeichert: "Manifest gespeichert", ja: "ja", nein: "nein",
    feld: { manifest: "Manifest", betreiber: "Betreiber", kontakt_datenschutz: "Datenschutz-Kontakt", drittland_grundlage: "Grundlage außerhalb EU/EWR", vereinbarung: "Netzvereinbarung (aktuelle Fassung)" } as Record<string, string>,
  },
  en: {
    titel: "Operator manifest",
    intro: "Who runs this server and under which rules — signed with this server's key, public at /fed/v1/manifest. The signed server list refers to it (hash, country). Other servers use it to tell their riders when a server is outside the EU.",
    leer: "No manifest yet — without a manifest this server is not added to the server list.",
    bearbeiten: "Edit", speichern: "Save & apply", abbrechen: "Cancel",
    betreiber: "Operator (name)", kontakt: "Privacy contact (email or address)", rechtsraum: "Operator's jurisdiction (country, ISO code)",
    hosting: "Hosting country (where the data is stored, ISO code)", stufen: "Offered levels", avv: "Ready to sign a data processing agreement (needed for levels 3/4 with other operators)",
    grundlage: "Basis for the transfer (mandatory outside the EU/EEA)", grundlageText: "Description (mandatory for “other”)",
    grundlagen: { angemessenheit: "Adequacy decision", standardvertragsklauseln: "Standard contractual clauses", bcr: "Binding corporate rules", andere: "Other (describe)" } as Record<string, string>,
    eu: "in the EU/EEA", nichtEu: (l: string) => `Server in ${l}, outside the EU`,
    vereinbarung: "Network agreement", angenommen: (f: string, d: string) => `Version ${f} accepted on ${d}`,
    nichtAngenommen: "Current version not accepted yet.", lesen: (f: string) => `Read the network agreement (version ${f})`,
    annehmen: (f: string) => `Accept version ${f}`, annehmenFrage: (f: string) => `Accept the network agreement version ${f} for this server?\n\nThe acceptance is then recorded with time and text hash in the signed manifest.`,
    fehlt: "Still missing", vollstaendig: "Complete", ausgestellt: "As of", liste: (ok: boolean | null): string => ok == null ? "server list has no hash yet" : ok ? "matches the server list" : "differs from the server list (have it listed again)",
    partner: "Partners' manifests", keinManifest: "no manifest", gespeichert: "Manifest saved", ja: "yes", nein: "no",
    feld: { manifest: "manifest", betreiber: "operator", kontakt_datenschutz: "privacy contact", drittland_grundlage: "basis outside the EU/EEA", vereinbarung: "network agreement (current version)" } as Record<string, string>,
  },
};

const istEu = (l: string, eu: string[]) => eu.includes((l || "").toUpperCase());

/** Kurzzeile „DE · in EU/EWR" bzw. „Server in US, außerhalb der EU" (auch fuer die Partnerliste). */
function LandZeile({ m, t }: { m: Signiert; t: typeof T.de }) {
  return m.eu_ewr
    ? <span>{m.hosting_land}{m.rechtsraum !== m.hosting_land ? ` / ${m.rechtsraum}` : ""} · {t.eu}</span>
    : <span className="font-semibold text-amber-700 dark:text-amber-300">{t.nichtEu(m.hosting_land)}{m.rechtsraum !== m.hosting_land ? ` (${t.rechtsraum.split(" (")[0]}: ${m.rechtsraum})` : ""}
        {m.drittland?.grundlage ? ` · ${t.grundlagen[m.drittland.grundlage] ?? m.drittland.grundlage}` : ""}</span>;
}

export default function FedManifest() {
  const de = useFedDe();
  const t = de ? T.de : T.en;
  const [s, setS] = useState<Stand | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [meldung, setMeldung] = useState<string | null>(null);
  const [entwurf, setEntwurf] = useState<Eingabe | null>(null);
  const laden = () => fedGet<Stand>("/api/fed/admin/manifest").then(setS).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  if (fehler && !s) return <Card className="p-4"><p className="text-sm font-semibold text-red-500">{fehler}</p></Card>;
  if (!s) return <Spinner />;
  const m = s.signiert;
  const v = s.vereinbarung;
  const speichern = () => entwurf && fedPost<Stand>("/api/fed/admin/manifest", { wert: entwurf }, "PUT")
    .then((x) => { setS(x); setEntwurf(null); setFehler(null); setMeldung(t.gespeichert); setTimeout(() => setMeldung(null), 2500); })
    .catch((e) => setFehler(String(e.message || e)));
  const annehmen = () => {
    if (!window.confirm(t.annehmenFrage(v.fassung))) return;
    fedPost<Stand>("/api/fed/admin/manifest/annehmen", { fassung: v.fassung, sha256: v.sha256 }).then((x) => { setS(x); setFehler(null); })
      .catch((e) => setFehler(String(e.message || e)));
  };
  const drittland = entwurf ? !(istEu(entwurf.rechtsraum, s.eu_ewr) && istEu(entwurf.hosting_land, s.eu_ewr)) : false;
  const feld = "mt-1 block w-full rounded bg-slate-800 px-2 py-1";
  return (
    <div className="space-y-4">
      <Card className="space-y-2 p-4 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-bold">{t.titel}</h3>
          <Button onClick={() => { setFehler(null); setEntwurf({ ...LEER, ...(s.gespeichert || {}) }); }}>{t.bearbeiten}</Button>
        </div>
        <p className="text-slate-400">{t.intro}</p>
        {meldung && <p className="text-emerald-700 dark:text-emerald-300">{meldung}</p>}
        {fehler && !entwurf && <p className="font-semibold text-red-500">{fehler}</p>}
        {!m ? <p className="font-semibold text-amber-700 dark:text-amber-300">{t.leer}</p> : (
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[14rem_1fr]">
            <dt className="text-slate-400">{t.betreiber}</dt><dd>{m.betreiber.name}</dd>
            <dt className="text-slate-400">{t.kontakt}</dt><dd className="break-words">{m.betreiber.kontakt_datenschutz}</dd>
            <dt className="text-slate-400">{t.hosting}</dt><dd><LandZeile m={m} t={t} /></dd>
            <dt className="text-slate-400">{t.stufen}</dt><dd>{m.stufen.join(", ")} · AVV: {m.avv_bereit ? t.ja : t.nein}</dd>
            <dt className="text-slate-400">{t.ausgestellt}</dt>
            <dd>{m.ausgestellt.slice(0, 16).replace("T", " ")} · <span className="font-mono text-xs">{s.hash?.slice(0, 16)}…</span> · {t.liste(s.liste_stimmt)}</dd>
          </dl>
        )}
        {m && (s.fehlt.length
          ? <p className="font-semibold text-amber-700 dark:text-amber-300">{t.fehlt}: {s.fehlt.map((f) => t.feld[f] ?? f).join(", ")}</p>
          : <p className="text-emerald-700 dark:text-emerald-300">{t.vollstaendig}</p>)}
      </Card>

      <Card className="space-y-2 p-4 text-sm">
        <h3 className="font-bold">{t.vereinbarung}</h3>
        {m?.vereinbarung
          ? <p>{t.angenommen(m.vereinbarung.fassung, m.vereinbarung.angenommen.slice(0, 16).replace("T", " "))}
              {m.vereinbarung.fassung !== v.fassung || m.vereinbarung.sha256 !== v.sha256 ? <b className="ml-1 text-amber-700 dark:text-amber-300">{t.nichtAngenommen}</b> : null}</p>
          : <p className="font-semibold text-amber-700 dark:text-amber-300">{t.nichtAngenommen}</p>}
        <details className="rounded-lg border border-slate-700 p-2">
          <summary className="cursor-pointer font-semibold">{t.lesen(v.fassung)}</summary>
          <div className="mt-2 max-h-[60vh] overflow-y-auto"><Markdown md={de ? v.de : v.en} /></div>
        </details>
        {m && (m.vereinbarung?.fassung !== v.fassung || m.vereinbarung?.sha256 !== v.sha256) && (
          <Button onClick={annehmen}>{t.annehmen(v.fassung)}</Button>)}
      </Card>

      {s.partner.length > 0 && (
        <Card className="space-y-2 p-4 text-sm">
          <h3 className="font-bold">{t.partner}</h3>
          <ul className="divide-y divide-slate-800">
            {s.partner.map((p) => (
              <li key={p.instanz} className="py-1.5">
                <span className="font-semibold">{p.instanz}</span>{!p.aktiv && <span className="ml-1 text-slate-400">({de ? "aus" : "off"})</span>}{" — "}
                {!p.manifest ? <span className="text-slate-400">{t.keinManifest}</span> : (
                  <span>{p.manifest.betreiber.name} · <LandZeile m={p.manifest} t={t} /> · {t.stufen}: {p.manifest.stufen.join(", ")}
                    {p.fehlt.length > 0 && <span className="ml-1 text-amber-700 dark:text-amber-300">· {t.fehlt}: {p.fehlt.map((f) => t.feld[f] ?? f).join(", ")}</span>}
                    {p.liste_stimmt === false && <span className="ml-1 font-semibold text-red-600 dark:text-red-400">· {t.liste(false)}</span>}</span>)}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {entwurf && (
        <Dialog onClose={() => setEntwurf(null)}>
          <div className="space-y-2 text-sm">
            <h3 className="text-lg font-bold">{t.titel}</h3>
            <label className="block">{t.betreiber}
              <input className={feld} maxLength={200} value={entwurf.betreiber_name} onChange={(e) => setEntwurf({ ...entwurf, betreiber_name: e.target.value })} /></label>
            <label className="block">{t.kontakt}
              <input className={feld} maxLength={300} value={entwurf.kontakt_datenschutz} onChange={(e) => setEntwurf({ ...entwurf, kontakt_datenschutz: e.target.value })} /></label>
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="block">{t.rechtsraum}
                <input className={`${feld} uppercase`} maxLength={2} placeholder="DE" value={entwurf.rechtsraum} onChange={(e) => setEntwurf({ ...entwurf, rechtsraum: e.target.value.toUpperCase() })} /></label>
              <label className="block">{t.hosting}
                <input className={`${feld} uppercase`} maxLength={2} placeholder="DE" value={entwurf.hosting_land} onChange={(e) => setEntwurf({ ...entwurf, hosting_land: e.target.value.toUpperCase() })} /></label>
            </div>
            {drittland && entwurf.rechtsraum.length === 2 && entwurf.hosting_land.length === 2 && (
              <div className="space-y-2 rounded-lg border border-amber-600/50 p-2">
                <p className="font-semibold text-amber-700 dark:text-amber-300">{t.nichtEu(istEu(entwurf.hosting_land, s.eu_ewr) ? entwurf.rechtsraum : entwurf.hosting_land)}</p>
                <label className="block">{t.grundlage}
                  <select className={feld} value={entwurf.drittland_grundlage || ""} onChange={(e) => setEntwurf({ ...entwurf, drittland_grundlage: e.target.value || null })}>
                    <option value="">—</option>
                    {s.grundlagen.map((g) => <option key={g} value={g}>{t.grundlagen[g] ?? g}</option>)}
                  </select></label>
                <label className="block">{t.grundlageText}
                  <textarea className={feld} rows={2} maxLength={500} value={entwurf.drittland_text} onChange={(e) => setEntwurf({ ...entwurf, drittland_text: e.target.value })} /></label>
              </div>
            )}
            <div>{t.stufen}
              <div className="mt-1 flex flex-wrap gap-3">
                {[1, 2, 3, 4, 5].map((n) => (
                  <label key={n} className="flex items-center gap-1">
                    <input type="checkbox" disabled={n === 1} checked={entwurf.stufen.includes(n)}
                      onChange={(e) => setEntwurf({ ...entwurf, stufen: e.target.checked ? [...entwurf.stufen, n].sort() : entwurf.stufen.filter((x) => x !== n) })} />
                    {n}</label>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={entwurf.avv_bereit} onChange={(e) => setEntwurf({ ...entwurf, avv_bereit: e.target.checked })} />{t.avv}</label>
            {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
            <div className="flex gap-2 pt-2">
              <Button variant="ghost" onClick={() => setEntwurf(null)}>{t.abbrechen}</Button>
              <Button onClick={speichern}>{t.speichern}</Button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}
