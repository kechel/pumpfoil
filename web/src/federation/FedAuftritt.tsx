// Instanz-Auftritt: Admin-Seite /federation/auftritt — Name, Design (Live-Vorschau), Betreiber/Impressum,
// Schalter, Markdown-Seiten. Speichert ueber /api/inst/*. Farben/Logo/Schrift wirken sofort auf die ganze Seite; Radius,
// Linie und Grundgroesse NUR im Vorschau-Kasten, bis gespeichert ist (Jan, 11.11.2026: sonst verschiebt der Regler die Seite
// unter der Maus). Verlassen ohne Speichern stellt den gespeicherten Stand wieder her.
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Card, Button, Spinner } from "../components/ui";
import { getToken } from "../lib/api";
import Markdown from "./Markdown";
import { akzentRampe, auftrittNeuLaden, Design, designAnwenden, grauRampen, rgbHex } from "./auftritt";
import { useFedDe } from "./transparenz";
import { PlattformIcon, PlattformZeile } from "./Plattform";
import FedManifest from "./FedManifest";

type Seite = { id?: number; slug: string; sprache: string; art: string; titel: string; md: string; pos: number; sichtbar: boolean };
type Plattform = { bezeichnung?: string; url?: string; logo?: string; icon?: string; logo_hell?: string; icon_hell?: string; werbung?: string; werbung_breit?: string; werbung_alt?: string; zeigen?: boolean };
type Alles = { name: string; betreiber: Record<string, string>; design: Design; schalter: Record<string, boolean>; seiten: Seite[];
  plattform?: Plattform };

const kopf = () => ({ Authorization: `Bearer ${getToken()}` });
async function put(pfad: string, body: unknown) {
  const r = await fetch(pfad, { method: "PUT", headers: { ...kopf(), "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
  return r.json();
}
async function hochladen(art: string, f: File): Promise<string> {
  const fd = new FormData();
  fd.append("file", f);
  const r = await fetch(`/api/inst/datei/${art}`, { method: "POST", headers: kopf(), body: fd });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
  return (await r.json()).url;
}

const ARTEN: [string, string][] = [["start", "Startseiten-Block"], ["nerd", "Nerd-Artikel"], ["seite", "Seite"],
  ["impressum", "Impressum (Zusatz)"], ["datenschutz", "Datenschutz"]];
const ARTEN_EN: [string, string][] = [["start", "Home page block"], ["nerd", "Nerd article"], ["seite", "Page"],
  ["impressum", "Imprint (addition)"], ["datenschutz", "Privacy policy"]];

// Texte Deutsch/Englisch (21.11.2026), Umschaltung wie transparenz.useFedDe. Betreiber-Felder: deutsch steht weiter der
// Schluessel selbst da (capitalize), englisch eine Beschriftung.
const T = {
  de: {
    arten: ARTEN,
    titel: "Auftritt dieser Instanz",
    intro: "Aussehen, Betreiber und Inhalte — nur für diese Instanz. Ohne Einstellung gilt das eingebaute Aussehen.",
    tabs: [["design", "Design"], ["betreiber", "Betreiber & Impressum"], ["seiten", "Seiten & Artikel"], ["schalter", "Eingebaute Inhalte"], ["plattform", "Plattform im Netz"], ["manifest", "Manifest & Netzvereinbarung"]] as const,
    plattform: {
      intro: "Wie eure Plattform bei euren Fahrern auf ANDEREN Knoten erscheint (Profilseite dort). Logo und Icon sind bewusst eigene Bilder, unabhängig vom Logo dieses Auftritts.",
      bezeichnung: "Bezeichnung (z. B. Name der Plattform)",
      url: "Link zur Plattform (https://…)",
      logo: "Logo (PNG/WebP/JPEG, wird auf höchstens 640 px verkleinert; sollte auf hellem und dunklem Grund lesbar sein)",
      icon: "Icon (quadratisch, PNG/WebP/JPEG, wird auf 128 px verkleinert)",
      logoHell: "Logo für den hellen Modus (optional — sonst gilt das Logo oben auch dort)",
      iconHell: "Icon für den hellen Modus (optional — sonst gilt das Icon oben auch dort)",
      zeigen: "Bei meinen Fahrern auf anderen Knoten zeigen",
      zeigenText: "Ist das an, bekommen alle verbundenen Knoten Bezeichnung, Link, Logo und Icon (signiert, sie legen eine Kopie der Bilder an) und zeigen sie auf der Profilseite JEDES Fahrers dieser Instanz: Andere sehen dann, über welche Plattform er trackt. Das gilt für alle eure Fahrer, sie wählen es nicht einzeln. Ausschalten: die Knoten vergessen die Angaben beim nächsten Abgleich (spätestens nach etwa 10 Minuten), ihre Bildkopien werden nach einem Tag gelöscht.",
      vorschau: "So sieht es dort aus",
      ok: "Plattform gespeichert",
      werbung: "Schaufenster (großes Bild: eure Apps und Funktionen) — erscheint im Popup, wenn jemand im Netz auf euren Knoten klickt",
      werbungHinweis: "Zwei Bilder: hochkant fürs Handy (empfohlen 4:5, 1280 × 1600) und quer für große Bildschirme (empfohlen 16:10, 1920 × 1200). Fehlt eins, gilt das andere überall. PNG/WebP/JPEG bis 10 MB; wird auf höchstens 1600 bzw. 1920 px, WebP und höchstens 1 MB gebracht, Metadaten (z. B. GPS) werden entfernt.",
      werbungHoch: "Hochkant (Handy)", werbungQuer: "Quer (Desktop)",
      werbungAlt: "Bildbeschreibung (für Screenreader, höchstens 200 Zeichen)",
    },
    name: "Name der Instanz",
    nameOk: "Name gespeichert",
    akzent: "Akzentfarbe",
    grundton: "Grundton der Flächen",
    farbenZurueck: "Farben zurücksetzen",
    radius: "Ecken-Radius (px)",
    linie: "Linienstärke (px)",
    basis: "Grundgröße / Abstände (px)",
    logoDunkel: "Logo (dunkler Modus, PNG/WebP)",
    logoHell: "Logo (heller Modus)",
    favicon: "Favicon (PNG/ICO)",
    schrift: "Schrift (WOFF2, wird selbst ausgeliefert)",
    vorschau: "Vorschau",
    vorschauHinweis: "— Radius, Linienstärke und Grundgröße wirken erst nach dem Speichern auf die ganze Seite",
    knopf: "Knopf",
    akzenttext: "Akzenttext",
    kasten: "Kasten",
    karte: "Karte mit Überschrift",
    karteText: "Fließtext in einer Karte, so wie Sessions und Bestenlisten aussehen.",
    plaetze: ["1. Erster Platz", "2. Zweiter Platz", "3. Dritter Platz"],
    designOk: "Design gespeichert",
    designSpeichern: "Design speichern",
    standard: "Alles auf Standard",
    betreiberIntro: "Pflichtangaben des Betreibers dieser Instanz. Weitere Texte als Seite der Art „Impressum (Zusatz)“ bzw. „Datenschutz“.",
    felder: null as Record<string, string> | null,
    betreiberOk: "Betreiber gespeichert",
    speichern: "Speichern",
    schalter: { nerd_eingebaut: "Eingebaute Nerd-Artikel und Diskussionen von pumpfoil.org im Menü zeigen",
      start_eigen: "Eigene Startseite (Blöcke der Art „Startseiten-Block“) statt der eingebauten" },
    gespeichert: "gespeichert",
    seiten: "Seiten",
    neueSeite: "Neue Seite",
    versteckt: "versteckt",
    bearbeiten: "bearbeiten",
    loeschenFrage: (titel: string, sprache: string) => `„${titel}“ (${sprache}) löschen?`,
    loeschen: "löschen",
    slug: "Adresse (slug)",
    sprache: "Sprache (de, en, …)",
    reihenfolge: "Reihenfolge",
    seitenTitel: "Titel",
    mdVorlage: "# Überschrift\n\nText mit **fett**, *kursiv*, [Link](https://…), ![Bild](/media/inst/…)\n\n- Liste",
    sichtbar: "sichtbar",
    bild: "Bild hochladen (fügt Markdown ein)",
    seiteOk: "Seite gespeichert",
    abbrechen: "Abbrechen",
  },
  en: {
    arten: ARTEN_EN,
    titel: "Branding of this server",
    intro: "Look, operator and content — for this server only. Without settings the built-in look applies.",
    tabs: [["design", "Design"], ["betreiber", "Operator & imprint"], ["seiten", "Pages & articles"], ["schalter", "Built-in content"], ["plattform", "Platform in the network"], ["manifest", "Manifest & network agreement"]] as const,
    plattform: {
      intro: "How your platform appears for your riders on OTHER nodes (their profile page there). Logo and icon are deliberately separate images, independent of this site's logo.",
      bezeichnung: "Label (e.g. name of the platform)",
      url: "Link to the platform (https://…)",
      logo: "Logo (PNG/WebP/JPEG, scaled down to at most 640 px; should be readable on light and dark backgrounds)",
      icon: "Icon (square, PNG/WebP/JPEG, scaled down to 128 px)",
      logoHell: "Logo for light mode (optional — otherwise the logo above is used there too)",
      iconHell: "Icon for light mode (optional — otherwise the icon above is used there too)",
      zeigen: "Show this for my riders on other nodes",
      zeigenText: "When on, all connected nodes receive label, link, logo and icon (signed; they keep a copy of the images) and show them on the profile page of EVERY rider of this server: others then see which platform they track with. This applies to all your riders; they don't choose individually. Turning it off: the nodes forget the details at their next sync (within about 10 minutes), their image copies are deleted after one day.",
      vorschau: "How it looks there",
      ok: "Platform saved",
      werbung: "Showcase (large image: your apps and features) — shown in a popup when someone clicks your node in the network view",
      werbungHinweis: "Two images: portrait for phones (recommended 4:5, 1280 × 1600) and landscape for large screens (recommended 16:10, 1920 × 1200). If one is missing, the other is used everywhere. PNG/WebP/JPEG up to 10 MB; scaled to at most 1600 or 1920 px, WebP and at most 1 MB, metadata (e.g. GPS) removed.",
      werbungHoch: "Portrait (phone)", werbungQuer: "Landscape (desktop)",
      werbungAlt: "Image description (for screen readers, at most 200 characters)",
    },
    name: "Name of the server",
    nameOk: "Name saved",
    akzent: "Accent colour",
    grundton: "Base tone of surfaces",
    farbenZurueck: "Reset colours",
    radius: "Corner radius (px)",
    linie: "Line width (px)",
    basis: "Base size / spacing (px)",
    logoDunkel: "Logo (dark mode, PNG/WebP)",
    logoHell: "Logo (light mode)",
    favicon: "Favicon (PNG/ICO)",
    schrift: "Font (WOFF2, served by this server)",
    vorschau: "Preview",
    vorschauHinweis: "— radius, line width and base size only affect the whole site after saving",
    knopf: "Button",
    akzenttext: "Accent text",
    kasten: "Box",
    karte: "Card with heading",
    karteText: "Body text in a card, the way sessions and leaderboards look.",
    plaetze: ["1. First place", "2. Second place", "3. Third place"],
    designOk: "Design saved",
    designSpeichern: "Save design",
    standard: "Reset everything to default",
    betreiberIntro: "Mandatory details of the operator of this server. Further texts as a page of type “Imprint (addition)” or “Privacy policy”.",
    felder: { name: "Name", anschrift: "Address", email: "Email", telefon: "Phone", verantwortlich: "Responsible person",
      zusatz: "Additional information" } as Record<string, string> | null,
    betreiberOk: "Operator saved",
    speichern: "Save",
    schalter: { nerd_eingebaut: "Show the built-in nerd articles and discussions from pumpfoil.org in the menu",
      start_eigen: "Own home page (blocks of type “Home page block”) instead of the built-in one" },
    gespeichert: "saved",
    seiten: "Pages",
    neueSeite: "New page",
    versteckt: "hidden",
    bearbeiten: "edit",
    loeschenFrage: (titel: string, sprache: string) => `Delete “${titel}” (${sprache})?`,
    loeschen: "delete",
    slug: "Address (slug)",
    sprache: "Language (de, en, …)",
    reihenfolge: "Order",
    seitenTitel: "Title",
    mdVorlage: "# Heading\n\nText with **bold**, *italic*, [link](https://…), ![image](/media/inst/…)\n\n- list",
    sichtbar: "visible",
    bild: "Upload image (inserts Markdown)",
    seiteOk: "Page saved",
    abbrechen: "Cancel",
  },
};
const LEER: Seite = { slug: "", sprache: "de", art: "seite", titel: "", md: "", pos: 0, sichtbar: true };

type AuftrittTeil = "design" | "betreiber" | "seiten" | "schalter" | "plattform" | "manifest";
/** `teile` (03.12.2026): nur diese Abschnitte, untereinander, ohne eigenen Kopf und eigene Knopfzeile — der Fed-Admin
 *  verteilt sie auf Website (Design, Inhalte, Betreiber) und Netz (Plattform im Netz, Manifest). */
export default function FedAuftritt({ teile }: { teile?: AuftrittTeil[] } = {}) {
  const t = useFedDe() ? T.de : T.en;
  const [a, setA] = useState<Alles | null>(null);
  const [tabWahl, setTab] = useState<AuftrittTeil>("design");
  const zeig = (k: AuftrittTeil) => (teile ? teile.includes(k) : tabWahl === k);
  const tab = tabWahl;
  const [pf, setPf] = useState<Plattform>({});
  const [d, setD] = useState<Design>({});
  const [meldung, setMeldung] = useState<string | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [edit, setEdit] = useState<Seite | null>(null);
  const laden = () => fetch("/api/inst/admin", { headers: kopf() }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((x: Alles) => { setA(x); setD(x.design || {}); setPf(x.plattform || {}); gespeichert.current = x.design || {}; }).catch((e) => setFehler(String(e.message || e)));
  useEffect(() => { laden(); }, []);
  const ok = (t: string) => { setMeldung(t); setFehler(null); setTimeout(() => setMeldung(null), 2500); };
  const fang = (e: any) => setFehler(String(e.message || e));
  // Global nur Farben/Logo/Schrift; Masse bleiben auf dem gespeicherten Stand (s. Kopf).
  const gespeichert = useRef<Design>({});
  const global = (neu: Design) => {
    const g = gespeichert.current;
    designAnwenden({ ...neu, radius: g.radius, linie: g.linie, basis: g.basis });
  };
  const vorschau = (neu: Design) => { setD(neu); global(neu); };
  useEffect(() => () => designAnwenden(gespeichert.current), []);   // Seite verlassen: ungespeichertes verwerfen

  if (fehler && !a) return <Card className="p-6"><p className="font-semibold text-red-500">{fehler}</p></Card>;
  if (!a) return <Spinner />;
  const datei = (art: keyof Design, typ: string) => (
    <input type="file" accept={typ} className="text-sm" onChange={(e) => {
      const f = e.target.files?.[0];
      if (f) hochladen(art === "logo_dunkel" || art === "logo_hell" || art === "favicon" || art === "schrift" ? art : "bild", f)
        .then((url) => vorschau({ ...d, [art]: url })).catch(fang);
    }} />
  );

  return (
    <div className="space-y-4">
      {teile ? ((meldung || fehler) && <Card className="p-3">
        {meldung && <p className="text-sm text-emerald-600 dark:text-emerald-400">{meldung}</p>}
        {fehler && <p className="text-sm font-semibold text-red-500">{fehler}</p>}
      </Card>) : <Card className="p-4">
        <h2 className="text-lg font-bold">{t.titel}</h2>
        <p className="text-sm text-slate-400">{t.intro}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {t.tabs.map(([k, l]) => (
            <button key={k} onClick={() => setTab(k)} className={`rounded-lg px-3 py-1 text-sm ${tab === k ? "bg-brand-500 font-semibold text-slate-950" : "border border-slate-600"}`}>{l}</button>
          ))}
        </div>
        {meldung && <p className="mt-2 text-sm text-emerald-600 dark:text-emerald-400">{meldung}</p>}
        {fehler && <p className="mt-2 text-sm font-semibold text-red-500">{fehler}</p>}
      </Card>}

      {zeig("design") && (
        <Card className="space-y-4 p-4 text-sm">
          <label className="block">{t.name}
            <input className="mt-1 block w-full rounded bg-slate-800 px-2 py-1" defaultValue={a.name}
              onBlur={(e) => put("/api/inst/einstellung/name", { wert: e.target.value }).then(() => ok(t.nameOk)).catch(fang)} />
          </label>
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2">{t.akzent}
              <input type="color" value={rgbHex(d.akzent?.["400"])} onChange={(e) => vorschau({ ...d, akzent: akzentRampe(e.target.value) })} /></label>
            <label className="flex items-center gap-2">{t.grundton}
              <input type="color" value={rgbHex(d.grau_dunkel?.["800"] || "30 41 59")}
                onChange={(e) => { const g = grauRampen(e.target.value); vorschau({ ...d, grau_dunkel: g.dunkel, grau_hell: g.hell }); }} /></label>
            <button className="underline" onClick={() => vorschau({ ...d, akzent: undefined, grau_dunkel: undefined, grau_hell: undefined })}>{t.farbenZurueck}</button>
          </div>
          {([["radius", t.radius, 0, 32, 1, 12], ["linie", t.linie, 0, 4, 0.5, 1], ["basis", t.basis, 12, 20, 0.5, 16]] as const).map(([k, l, lo, hi, st, std]) => (
            <label key={k} className="flex items-center gap-3">
              <span className="w-56">{l}</span>
              <input type="range" min={lo} max={hi} step={st} value={(d as any)[k] ?? std} onChange={(e) => vorschau({ ...d, [k]: Number(e.target.value) })} />
              <span className="w-10 text-right">{(d as any)[k] ?? std}</span>
            </label>
          ))}
          <div className="grid gap-2 sm:grid-cols-2">
            <label>{t.logoDunkel} {datei("logo_dunkel", "image/png,image/webp,image/jpeg")}</label>
            <label>{t.logoHell} {datei("logo_hell", "image/png,image/webp,image/jpeg")}</label>
            <label>{t.favicon} {datei("favicon", "image/png,image/x-icon")}</label>
            <label>{t.schrift} {datei("schrift", ".woff2,.woff")}</label>
          </div>
          <div>
            <p className="mb-2 font-semibold">{t.vorschau} <span className="font-normal text-slate-400">{t.vorschauHinweis}</span></p>
            <div style={kastenStil(d, gespeichert.current.basis)} className="rounded-xl border border-slate-700 bg-slate-950 p-4">
              <div className="flex flex-wrap items-center gap-3">
                {d.logo_dunkel && <img src={d.logo_dunkel} className="h-8" alt="" />}
                <button className="rounded-xl bg-brand-500 px-4 py-2 font-semibold text-slate-950">{t.knopf}</button>
                <span className="text-brand-400">{t.akzenttext}</span>
                <span className="rounded-lg border border-slate-600 px-2 py-1">{t.kasten}</span>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
                  <p className="text-lg font-bold text-slate-100">{t.karte}</p>
                  <p className="mt-1 text-sm text-slate-400">{t.karteText}</p>
                  <div className="mt-3 flex gap-2">
                    <span className="rounded-full bg-brand-500/15 px-2 py-0.5 text-xs text-brand-600 dark:text-brand-300">Chip</span>
                    <span className="rounded-full border border-slate-700 px-2 py-0.5 text-xs text-slate-300">Filter</span>
                  </div>
                </div>
                <div className="divide-y divide-slate-800 rounded-2xl border border-slate-800 bg-slate-900 text-sm">
                  {t.plaetze.map((z) => (
                    <div key={z} className="flex justify-between px-4 py-2"><span>{z}</span><span className="tabular-nums text-slate-400">12,3 km</span></div>))}
                </div>
              </div>
            </div>
          </div>
          <div className="flex gap-3">
            <Button onClick={() => put("/api/inst/einstellung/design", { wert: d }).then(() => { gespeichert.current = d; designAnwenden(d); ok(t.designOk); auftrittNeuLaden(); }).catch(fang)}>{t.designSpeichern}</Button>
            <Button variant="ghost" onClick={() => { vorschau({}); }}>{t.standard}</Button>
          </div>
        </Card>
      )}

      {zeig("betreiber") && (
        <Card className="space-y-2 p-4 text-sm">
          <p className="text-slate-400">{t.betreiberIntro}</p>
          {(["name", "anschrift", "email", "telefon", "verantwortlich", "zusatz"] as const).map((k) => (
            <label key={k} className="block capitalize">{t.felder?.[k] ?? k}
              {k === "anschrift" || k === "zusatz"
                ? <textarea className="mt-1 block w-full rounded bg-slate-800 px-2 py-1" rows={3} defaultValue={a.betreiber?.[k] || ""} onChange={(e) => (a.betreiber = { ...a.betreiber, [k]: e.target.value })} />
                : <input className="mt-1 block w-full rounded bg-slate-800 px-2 py-1" defaultValue={a.betreiber?.[k] || ""} onChange={(e) => (a.betreiber = { ...a.betreiber, [k]: e.target.value })} />}
            </label>
          ))}
          <Button onClick={() => put("/api/inst/einstellung/betreiber", { wert: a.betreiber }).then(() => ok(t.betreiberOk)).catch(fang)}>{t.speichern}</Button>
        </Card>
      )}

      {zeig("manifest") && <FedManifest />}

      {zeig("plattform") && (
        <Card className="space-y-3 p-4 text-sm">
          <p className="text-slate-400">{t.plattform.intro}</p>
          <label className="block">{t.plattform.bezeichnung}
            <input className="mt-1 block w-full rounded bg-slate-800 px-2 py-1" maxLength={60} value={pf.bezeichnung || ""}
              onChange={(e) => setPf({ ...pf, bezeichnung: e.target.value })} /></label>
          <label className="block">{t.plattform.url}
            <input className="mt-1 block w-full rounded bg-slate-800 px-2 py-1" placeholder="https://" value={pf.url || ""}
              onChange={(e) => setPf({ ...pf, url: e.target.value })} /></label>
          <div className="grid gap-3 sm:grid-cols-2">
            {([["logo", "plattform_logo", t.plattform.logo], ["icon", "plattform_icon", t.plattform.icon],
               ["logo_hell", "plattform_logo_hell", t.plattform.logoHell], ["icon_hell", "plattform_icon_hell", t.plattform.iconHell]] as const).map(([k, art, l]) => (
              <label key={k} className="block">{l}
                <div className="mt-1 flex items-center gap-3">
                  {pf[k] && <img src={pf[k]} alt="" className={`${k.startsWith("logo") ? "h-10 max-w-[12rem] object-contain" : "h-10 w-10 rounded object-contain"} ${k.endsWith("_hell") ? "rounded bg-white p-1" : ""}`} />}
                  <input type="file" accept="image/png,image/webp,image/jpeg" className="text-sm" onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) hochladen(art, f).then((url) => setPf({ ...pf, [k]: url })).catch(fang);
                  }} />
                  {pf[k] && <button className="underline" onClick={() => setPf({ ...pf, [k]: undefined })}>{t.loeschen}</button>}
                </div>
              </label>
            ))}
          </div>
          <div className="block">{t.plattform.werbung}
            <p className="text-slate-400">{t.plattform.werbungHinweis}</p>
            <div className="mt-1 grid gap-3 sm:grid-cols-2">
              {([["werbung", "plattform_werbung", t.plattform.werbungHoch], ["werbung_breit", "plattform_werbung_breit", t.plattform.werbungQuer]] as const).map(([k, art, l]) => (
                <div key={k}>
                  <p className="font-semibold">{l}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-3">
                    {pf[k] && <img src={pf[k]} alt={pf.werbung_alt || ""} className="h-40 rounded border border-slate-700 object-contain" />}
                    <input type="file" accept="image/png,image/webp,image/jpeg" className="text-sm" onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) hochladen(art, f).then((url) => setPf({ ...pf, [k]: url })).catch(fang);
                    }} />
                    {pf[k] && <button className="underline" onClick={() => setPf({ ...pf, [k]: undefined })}>{t.loeschen}</button>}
                  </div>
                </div>))}
            </div>
            <label className="mt-2 block">{t.plattform.werbungAlt}
              <input className="mt-1 block w-full rounded bg-slate-800 px-2 py-1" maxLength={200} value={pf.werbung_alt || ""}
                onChange={(e) => setPf({ ...pf, werbung_alt: e.target.value })} /></label>
          </div>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" checked={!!pf.zeigen} onChange={(e) => setPf({ ...pf, zeigen: e.target.checked })} />
            <span><span className="font-semibold">{t.plattform.zeigen}</span><br /><span className="text-slate-400">{t.plattform.zeigenText}</span></span>
          </label>
          <div className="rounded-xl border border-slate-700 p-3">
            <p className="mb-2 font-semibold">{t.plattform.vorschau}</p>
            <p className="flex items-center gap-2 text-lg font-bold">Foiler <PlattformIcon p={pf} /></p>
            <PlattformZeile p={pf} />
          </div>
          <Button onClick={() => put("/api/inst/einstellung/plattform", { wert: pf }).then((r) => { setPf(r.wert); ok(t.plattform.ok); }).catch(fang)}>{t.speichern}</Button>
        </Card>
      )}

      {zeig("schalter") && (
        <Card className="space-y-2 p-4 text-sm">
          {([["nerd_eingebaut", t.schalter.nerd_eingebaut],
             ["start_eigen", t.schalter.start_eigen]] as const).map(([k, l]) => (
            <label key={k} className="flex items-center gap-2">
              <input type="checkbox" checked={!!a.schalter?.[k]} onChange={(e) => {
                const s = { ...a.schalter, [k]: e.target.checked };
                put("/api/inst/einstellung/schalter", { wert: s }).then(() => { setA({ ...a, schalter: s }); ok(t.gespeichert); auftrittNeuLaden(); }).catch(fang);
              }} /> {l}
            </label>
          ))}
        </Card>
      )}

      {zeig("seiten") && (
        <Card className="p-4 text-sm">
          <div className="mb-3 flex items-center justify-between">
            <span className="font-semibold">{t.seiten} ({a.seiten.length})</span>
            <Button onClick={() => setEdit({ ...LEER })}>{t.neueSeite}</Button>
          </div>
          <table className="w-full">
            <tbody>
              {a.seiten.map((s) => (
                <tr key={s.id} className="border-t border-slate-700">
                  <td className="py-1">{s.titel}</td><td>{s.slug}</td><td>{s.sprache}</td><td>{t.arten.find((x) => x[0] === s.art)?.[1]}</td>
                  <td>{s.sichtbar ? "" : t.versteckt}</td>
                  <td className="text-right"><button className="underline" onClick={() => setEdit({ ...s })}>{t.bearbeiten}</button>{" "}
                    <button className="underline" onClick={() => window.confirm(t.loeschenFrage(s.titel, s.sprache)) &&
                      fetch(`/api/inst/seite/${s.id}`, { method: "DELETE", headers: kopf() }).then(() => { laden(); auftrittNeuLaden(); })}>{t.loeschen}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {edit && (
            <div className="mt-4 space-y-2 rounded-xl border border-slate-700 p-3">
              <div className="grid gap-2 sm:grid-cols-4">
                <input className="rounded bg-slate-800 px-2 py-1" placeholder={t.slug} value={edit.slug} onChange={(e) => setEdit({ ...edit, slug: e.target.value })} />
                <input className="rounded bg-slate-800 px-2 py-1" placeholder={t.sprache} value={edit.sprache} onChange={(e) => setEdit({ ...edit, sprache: e.target.value })} />
                <select className="rounded bg-slate-800 px-2 py-1" value={edit.art} onChange={(e) => setEdit({ ...edit, art: e.target.value })}>
                  {t.arten.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
                <input type="number" className="rounded bg-slate-800 px-2 py-1" placeholder={t.reihenfolge} value={edit.pos} onChange={(e) => setEdit({ ...edit, pos: Number(e.target.value) })} />
              </div>
              <input className="block w-full rounded bg-slate-800 px-2 py-1" placeholder={t.seitenTitel} value={edit.titel} onChange={(e) => setEdit({ ...edit, titel: e.target.value })} />
              <div className="grid gap-3 lg:grid-cols-2">
                <textarea className="h-80 w-full rounded bg-slate-800 px-2 py-1 font-mono text-xs" value={edit.md}
                  placeholder={t.mdVorlage}
                  onChange={(e) => setEdit({ ...edit, md: e.target.value })} />
                <div className="h-80 overflow-auto rounded border border-slate-700 p-2"><Markdown md={edit.md} /></div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-1"><input type="checkbox" checked={edit.sichtbar} onChange={(e) => setEdit({ ...edit, sichtbar: e.target.checked })} /> {t.sichtbar}</label>
                <label>{t.bild} <input type="file" accept="image/png,image/webp,image/jpeg" onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) hochladen("bild", f).then((url) => setEdit({ ...edit, md: `${edit.md}\n\n![](${url})\n` })).catch(fang);
                }} /></label>
                <Button onClick={() => put("/api/inst/seite", edit).then(() => { ok(t.seiteOk); setEdit(null); laden(); auftrittNeuLaden(); }).catch(fang)}>{t.speichern}</Button>
                <Button variant="ghost" onClick={() => setEdit(null)}>{t.abbrechen}</Button>
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

/** Masse nur fuer den Vorschau-Kasten: CSS-Variablen wirken auf seine Kinder; die Grundgroesse haengt an rem (html), also
 *  per `zoom` auf den Kasten skaliert. */
function kastenStil(d: Design, basisJetzt?: number): CSSProperties {
  const st: Record<string, string | number> = {};
  if (d.radius != null) Object.assign(st, { "--r-lg": `${d.radius * 0.6667}px`, "--r-xl": `${d.radius}px`, "--r-2xl": `${d.radius * 1.3333}px` });
  if (d.linie != null) st["--line"] = `${d.linie}px`;
  if (d.basis != null) st.zoom = d.basis / (basisJetzt ?? 16);   // relativ zur gerade geltenden Grundgroesse
  return st as CSSProperties;
}
