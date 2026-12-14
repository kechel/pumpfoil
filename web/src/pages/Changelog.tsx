import { Fragment, useEffect, useState, type ReactNode } from "react";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { Link } from "react-router-dom";
import { useT } from "../i18n";
import { api } from "../lib/api";
import { ScrollToTop } from "../components/ScrollToTop";
import { CHANGELOG_SEEN_KEY } from "../lib/changelogLatest";
import { useAppUpdate } from "../lib/appUpdate";
import { ChevronIcon } from "../components/Icons";
import { Lightbox } from "../components/Lightbox";

// Mehrere Bilder an einem Punkt (Jan, 12.11.2026: „die screenshots … als kleinere thumbnails und bei klick drauf
// groesser machen"): kleine Vorschauen nebeneinander, ein Tipp oeffnet die Galerie (Lightbox ohne Like/Melden).
type Bild = { src: string; alt?: string };
function BilderReihe({ bilder }: { bilder: Bild[] }) {
  const [offen, setOffen] = useState<number | null>(null);
  if (!bilder.length) return null;
  return (
    <>
      <div className="mt-2 flex flex-wrap gap-2">
        {bilder.map((b, i) => (
          <button key={b.src} type="button" onClick={() => setOffen(i)}
            className="overflow-hidden rounded-lg border border-slate-800 hover:border-brand-400">
            <img src={b.src} alt={b.alt ?? ""} loading="lazy" className="h-24 w-auto sm:h-28" />
          </button>
        ))}
      </div>
      {offen !== null && (
        <Lightbox readOnly index={offen} onClose={() => setOffen(null)}
          photos={bilder.map((b) => ({ url: b.src, session_id: 0, caption: b.alt ?? null }))} />
      )}
    </>
  );
}

// Inline-Links in Changelog-Items: [label](/interner-pfad) oder [label](https://extern).
function ItemText({ text }: { text: string }): ReactNode {
  const out: ReactNode[] = [];
  const re = /\[([^\]]+)\]\(([^)]+)\)/g;
  let last = 0, i = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const [, label, href] = m;
    out.push(href.startsWith("/")
      ? <Link key={i++} to={href} className="text-brand-400 hover:underline">{label}</Link>
      : <a key={i++} href={href} target="_blank" rel="noopener noreferrer" className="text-brand-400 hover:underline">{label}</a>);
    last = re.lastIndex;
  }
  if (last < text.length) out.push(text.slice(last));
  return <>{out}</>;
}

/**
 * „Wo steht welche App gerade?" — ganz oben auf der Changelog-Seite, fuer alle sichtbar
 * (Jan, 05.09.2026). Drei Zustaende: im Store, in der Pruefung, und was als Naechstes kommt.
 *
 * Die Daten kommen komplett vom Server (`GET /api/app/releases`). Die LIVE-Zeilen stammen dort
 * aus `appmeta._APP_META` — derselben Quelle, aus der die Apps ihren Update-Hinweis holen.
 * Damit kann diese Tabelle gar nicht behaupten, eine Version sei draussen, die die Apps noch
 * nicht angeboten bekommen. Die beiden anderen Abschnitte werden in `appmeta.py` von Hand
 * gepflegt; die Regel, wann, steht dort im Kommentar.
 *
 * Faellt der Abruf aus, verschwindet der Block einfach — das Changelog darunter ist die
 * eigentliche Seite und soll nie an einer Nebensache haengen.
 */
// Eine Zeile = eine Einreichung. Handy und Uhr stehen deshalb zusammen in `name`,
// ihre Versionen in `version` ("1.1.25 / 1.2.25") — s. `appmeta.GRUPPEN`.
type Release = { name: string; version: string; note?: string; store_url?: string; items?: string[]; bilder?: Bild[] };

/** Aufklappbare Punkteliste einer Fassung — zu, bis man sie aufmacht.
 *
 *  Bewusst `<details>`/`<summary>` statt eigenem Zustand: das Aufklappen funktioniert damit ohne
 *  JavaScript-Zustand, ist per Tastatur bedienbar und bringt die Vorlese-Semantik mit. Der
 *  Der Standard-Marker wird ZWEIMAL abgeschaltet: `list-none` fuer Chrome/Firefox und
 *  `[&::-webkit-details-marker]:hidden` fuer WebKit — Safari und die iOS-PWA zeigen das
 *  Dreieck sonst zusaetzlich zu unserem eigenen Pfeil.
 */
function Details({ anzahl, children }: { anzahl: number; children: ReactNode }) {
  const t = useT();
  return (
    <details className="group">
      <summary className="flex cursor-pointer list-none items-center gap-1 text-sm text-brand-400 hover:underline [&::-webkit-details-marker]:hidden">
        <ChevronIcon className="h-3.5 w-3.5 transition-transform group-open:rotate-90" />
        {t("changelog.details", { n: String(anzahl) })}
      </summary>
      <div className="mt-1.5">{children}</div>
    </details>
  );
}


/** Ein aktuell bekanntes Problem — die Warnbox ganz oben. */
type Problem = { titel: string; text: string; note?: string };

/** Warnbox ueber bekannte Probleme, die JETZT Nutzer treffen.
 *
 *  Warum ueber der Release-Tabelle und nicht darin: die Tabelle sagt, welche Fassung wo steht,
 *  aber nicht, dass die live stehende kaputt ist. Ein Amazfit-Nutzer liest dort „Amazfit 1.0.8"
 *  und haelt das fuer den Normalbetrieb, waehrend ihm Aufnahmen abbrechen (Jan, 18.09.2026).
 *
 *  Der Server liefert die Liste; ist sie leer, verschwindet der ganze Block. Die Wartezeile
 *  („waiting for the Zepp store since 13 September — 6 days") wird dort ERZEUGT, damit die Zahl
 *  von selbst weiterlaeuft, statt von Hand nachgepflegt zu werden und zu veralten.
 */
function BekannteProbleme({ probleme }: { probleme: Problem[] }) {
  if (!probleme.length) return null;
  return (
    <section className="mb-6 rounded-xl border border-amber-600/40 bg-amber-500/10 p-4">
      <h2 className="mb-2 text-sm font-bold text-amber-800 dark:text-amber-300">Known problems right now</h2>
      <ul className="space-y-2">
        {probleme.map((p, i) => (
          <li key={i} className="text-sm text-amber-800 dark:text-amber-200">
            <span className="font-semibold">{p.titel}:</span> {p.text}
            {p.note && (
              <div className="mt-0.5 text-amber-700 dark:text-amber-400">{p.note}</div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function ReleaseStatus() {
  const [daten, setDaten] = useState<{
    live: Release[]; review: Release[]; rejected?: Release[]; next: Release[];
    ideen?: string[]; probleme?: Problem[];
  } | null>(null);
  useEffect(() => { api.appReleases().then(setDaten).catch(() => setDaten(null)); }, []);
  if (!daten) return null;

  // Farben je Abschnitt (Jan, 05.09.). Jede Farbe wird fuer BEIDE Modi gesetzt: die dunklen
  // Toene verschwinden auf hellem Grund fast, deshalb im Light-Mode jeweils die kraeftigere
  // Stufe derselben Farbfamilie (s. Marken-Cyan, das als brand-400 auf Weiss zu blass ist).
  const gruppen: { titel: string; farbe: string; zeilen: Release[] }[] = [
    { titel: "Live now", farbe: "text-brand-700 dark:text-brand-400", zeilen: daten.live },
    { titel: "Being reviewed", farbe: "text-emerald-700 dark:text-emerald-400", zeilen: daten.review },
    // Abgelehnt steht ZWISCHEN Review und Coming next, weil es genau dort passiert: die Fassung
    // war in Pruefung, kam nicht durch, der Nachfolger steht als Naechstes an. Die Zeile bleibt,
    // bis dieser Nachfolger freigegeben ist — sonst faellt die Erklaerung weg, warum die
    // angekuendigten Punkte immer noch fehlen (Jan, 10.09.2026). Amber statt Rot: es ist eine
    // Verzoegerung, kein Ausfall.
    //
    // Das Ausblenden macht der SERVER (`appmeta._noch_offen`): sobald jede Spur der abgelehnten
    // Fassung live ueberholt ist, liefert `rejected` sie nicht mehr mit. Hier also nichts filtern
    // — sonst gibt es zwei Wahrheiten.
    { titel: "Rejected", farbe: "text-amber-700 dark:text-amber-400", zeilen: daten.rejected ?? [] },
    // #ff5500 ist die Wunschfarbe; auf Weiss ist sie fuer kleine Versalien zu hell, dort eine
    // Stufe dunkler derselben Farbe.
    { titel: "Coming next", farbe: "text-[#c24100] dark:text-[#ff5500]", zeilen: daten.next },
  ].filter((g) => g.zeilen.length > 0);

  return (
    <>
    <BekannteProbleme probleme={daten.probleme ?? []} />
    <section className="mb-8 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      <h2 className="mb-1 text-sm font-bold text-slate-100">Release status</h2>
      <p className="mb-3 text-sm text-slate-400">
        Where everything stands right now — website, phone apps and watch apps.
      </p>
      {/* KEINE Tabelle mehr. Auf dem Handy (390 px) lag die dritte Spalte komplett jenseits des
          rechten Rands: die Notizen waren NICHT lesbar, "always up to date" brach als
          "always up to da" ab, und ihr Umbruch in der unsichtbaren Spalte blies die Zeilenhoehen
          zu leeren Bloecken auf (Jans Befund 10.09.2026, im Screenshot nachgestellt). Ursache war
          `whitespace-nowrap` auf Name UND Version: "Android phone + Wear OS" und "1.1.28 / 1.2.28"
          belegen zusammen rund 250 der 360 px, der Rest floss nach rechts hinaus.

          Jetzt: auf schmalen Schirmen GESTAPELT (Name, Version, Notiz je eine Zeile), ab sm die
          drei Spalten wie vorher. Nichts scrollt mehr seitwaerts, nichts wird abgeschnitten.

          Die ersten zwei Spalten haben FESTE Breiten, keine `max-content`. Grund: jede Zeile ist
          ihr eigenes Grid, `max-content` wird also je Zeile gerechnet und die Spalten fluchten
          nicht (gemessen: Notiz-Beginn sprang zwischen x=420 und x=540). Feste Breiten sind fuer
          alle Zeilen dieselbe Vorlage. 13rem traegt "Android phone + Wear OS", 9rem "1.1.28 /
          1.2.28"; laengere Namen brechen darin um, statt das Raster zu sprengen. */}
      <div className="text-sm">
        {gruppen.map((g) => (
          <Fragment key={g.titel}>
            <div className={`pb-1 pt-3 text-xs font-semibold uppercase tracking-wide ${g.farbe}`}>
              {g.titel}
            </div>
            {g.zeilen.map((r) => (
              <Fragment key={`${g.titel}-${r.name}`}>
                <div className="border-t border-slate-800/70 py-2 sm:grid sm:grid-cols-[13rem_9rem_1fr] sm:gap-x-3 sm:py-1.5">
                  {/* Auf dem Handy traegt der Name die Zeile, deshalb dort etwas fetter. */}
                  <div className="font-medium text-slate-200 sm:font-normal">{r.name}</div>
                  <div className="font-medium text-slate-100">
                    {r.store_url
                      ? <a href={r.store_url} target="_blank" rel="noopener noreferrer"
                           className="text-brand-400 hover:underline">{r.version}</a>
                      : r.version}
                  </div>
                  {r.note && <div className="text-slate-400">{r.note}</div>}
                </div>
                {/* Was in dieser Fassung steckt. Ohne das stehen die Aenderungen einer
                    eingereichten Version nirgends, bis sie veroeffentlicht ist.
                    EINGEKLAPPT als Standard (Jan, 07.09.2026): die Uebersicht soll auf einen
                    Blick zeigen, WO etwas steht — die Punktelisten sind schnell laenger als
                    die Tabelle selbst und schoben das Changelog darunter aus dem Bild. */}
                {r.items && r.items.length > 0 && (
                  <div className="pb-2 pl-1">
                    <Details anzahl={r.items.length}>
                      <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
                        {r.items.map((txt, i) => <li key={i}>{txt}</li>)}
                      </ul>
                      <BilderReihe bilder={r.bilder ?? []} />
                    </Details>
                  </div>
                )}
              </Fragment>
            ))}
          </Fragment>
        ))}
      </div>
      <Ideen ideen={daten.ideen ?? []} />
    </section>
    </>
  );
}

// „Ideas for future development" — der unterste Abschnitt der Release-Uebersicht.
//
// BEWUSST OHNE Versionsnummer, Reihenfolge oder Termin: das hier ist kein Fahrplan, sondern
// was wir vorhaben. Die Liste kommt vom Server (`appmeta.IDEEN`), damit ein neuer Punkt keinen
// Neubau der PWA braucht — dieselbe Ueberlegung wie beim Changelog selbst.
//
// Die Zeile darunter fuehrt ins Feedback-Fenster (dasselbe Ereignis wie `MissingHint`), damit
// aus einer Idee im Kopf eines Fahrers eine Zeile in unserer Liste werden kann.
function Ideen({ ideen }: { ideen: string[] }) {
  if (!ideen.length) return null;
  return (
    <div className="mt-4 border-t border-slate-800/70 pt-3">
      <div className="pb-1 text-xs font-semibold uppercase tracking-wide text-violet-700 dark:text-violet-400">
        Ideas for future development
      </div>
      <p className="mb-2 text-sm text-slate-400">
        No dates and no order — things we would like to build.
      </p>
      {/* Eingeklappt wie die Punkte je Plattform darueber, nur eine Ebene hoeher: EIN Aufklapper
          fuer alle Ideen (Jan, 29.09.2026). */}
      <Details anzahl={ideen.length}>
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
          {ideen.map((txt, i) => <li key={i}>{txt}</li>)}
        </ul>
      </Details>
      <p className="mt-3 text-sm text-slate-300">
        Do you have an idea or a bug report you want added to the roadmap?{" "}
        <button
          type="button"
          className="font-semibold text-brand-600 underline hover:no-underline dark:text-brand-400"
          onClick={() => window.dispatchEvent(new CustomEvent("open-feedback"))}
        >
          Send us your input via feedback
        </button>
      </p>
    </div>
  );
}

// Nutzer-sichtbares Changelog — seit 07.09.2026 aus der DATENBANK (`changelog_items`,
// `GET /api/app/changelog`), vorher ein festes Array genau hier.
//
// Zwei Gruende, beide von Jan: jede Textzeile brauchte einen Neubau der PWA, und im Array stand
// der 7. September zweimal und der 6. dreimal. Der Server gruppiert jetzt nach einem echten
// Datum — ein doppelter Tag ist damit nicht mehr moeglich, und ein neuer Punkt ist eine Zeile
// in der Tabelle.
//
// Ein Punkt kann ein Bild tragen (`img`), das UNTER ihm gerendert wird.
type Item = {
  text: string; img?: string; img_alt?: string; mit_update?: string;
  bilder?: Bild[];   // mehrere Bilder (Server: `img` mit einem Pfad je Zeile); `img` bleibt das erste fuer alte Apps
  // "ereignis" = ein Schritt im Store-Lauf (eingereicht / freigegeben), kein Funktionspunkt.
  // Fehlt das Feld, ist es ein normaler Punkt — der Server schickt nur die Ausnahme mit.
  art?: string;
  // Welche Plattform braucht welche App-Version fuer diesen Punkt? Leer/fehlt = gilt ueberall
  // sofort (Web- und Serveraenderungen sind mit dem Deploy da). Ohne diese Marke stand ein
  // Punkt, den nur eine Uhr kann, ohne jeden Hinweis darauf in der Liste (Befund 11.09.2026).
  plattformen?: { name: string; version: string }[];
};
type Entry = { date: string; items: Item[] };

// Das Datum wie bisher englisch ausgeschrieben („September 7, 2026"). Die Seite ist bewusst
// englisch (s. Memory `changelog-page`), deshalb hier fest "en" und nicht die Nutzersprache.
function tagLang(iso: string): string {
  try {
    return new Intl.DateTimeFormat("en", { month: "long", day: "numeric", year: "numeric" })
      .format(new Date(iso + "T12:00:00"));
  } catch { return iso; }
}

// Das Datum des neuesten Eintrags liegt jetzt in `lib/changelogLatest` — es kommt vom Server
// und laesst sich deshalb nicht mehr als Konstante exportieren. Der Re-Export haelt die
// bisherigen Importstellen am Leben.
export { CHANGELOG_SEEN_KEY };

// „Detection by sport" (19.10.2026, Jan: „damit jeder sehen kann was gerade der stand der
// Erkennungsmodi ist"). Das Buch fuehrt der Server (`server/app/data/sportarten_stand.json`), hier
// nur die Anzeige: je Sportart eine aufklappbare Zeile, zu bis man sie oeffnet — die Uebersicht
// soll auf einen Blick zeigen, wie weit jede Sportart ist, nicht 13 x 11 Zeilen auf einmal.
// Farben je Status in beiden Modi (Nicht-slate kippt nicht von selbst, s. check-contrast).
const STATUS_FARBE: Record<string, string> = {
  live: "bg-emerald-600/15 text-emerald-700 dark:text-emerald-300",
  teilweise: "bg-sky-600/15 text-sky-700 dark:text-sky-300",
  geplant: "bg-orange-600/15 text-[#c24100] dark:text-[#ff8a4c]",
  vorschlag: "bg-violet-600/15 text-violet-700 dark:text-violet-300",
  nein: "bg-slate-800/60 text-slate-400",
};
const STATUS_REIHE = ["live", "teilweise", "geplant", "vorschlag"];

function SportStand() {
  const [d, setD] = useState<Awaited<ReturnType<typeof api.sportStatus>> | null>(null);
  useEffect(() => { api.sportStatus().then(setD).catch(() => setD(null)); }, []);
  if (!d) return null;
  const namen = Object.fromEntries(d.merkmale.map((m) => [m.id, m.name]));
  const zeilen = [
    ...((d.allgemein?.length ?? 0) > 0
      ? [{ id: "_alle", name: d.allgemein_titel ?? "All sports", gruppe: "", merkmale: d.allgemein! }]
      : []),
    ...d.sportarten.map((sp) => ({ ...sp, merkmale: sp.merkmale.map((m) => ({ ...m, name: namen[m.id] ?? m.id })) })),
  ];
  return (
    <section className="mb-8 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      {/* Als Ganzes einklappbar (Jan 02.12.2026), zu bis man es oeffnet; benannte Gruppe, damit die Pfeile der
          Sportart-Zeilen darin nicht mitdrehen. */}
      <details className="group/sport">
      <summary className="flex cursor-pointer list-none items-start gap-2 [&::-webkit-details-marker]:hidden">
        <ChevronIcon className="mt-0.5 h-4 w-4 shrink-0 text-brand-400 transition-transform group-open/sport:rotate-90" />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-bold text-slate-100">Analysis by sport</span>
          <span className="block text-sm text-slate-400">
            The analysis started with pumpfoil. This shows what is already tuned for each sport and what is
            planned. <span className="whitespace-nowrap">As of {tagLang(d.stand)}.</span>
          </span>
        </span>
      </summary>
      <div className="mt-3">
      <div className="mb-2 flex flex-wrap gap-1.5 text-xs">
        {STATUS_REIHE.map((st) => (
          <span key={st} className={`rounded-full px-2 py-0.5 font-medium ${STATUS_FARBE[st]}`}>{d.status[st]}</span>
        ))}
        <span className="text-slate-400">basic = works, but not tuned for this sport yet</span>
      </div>
      <div className="text-sm">
        {/* Zuerst, was fuer ALLE Sportarten gleich gilt (Jan, 19.10.2026) — als Zeile wie eine
            Sportart, damit Aufklappen und Zaehler gleich funktionieren. */}
        {zeilen.map((sp) => {
          const zahl = (st: string) => sp.merkmale.filter((m) => m.status === st).length;
          return (
            <details key={sp.id} className="group border-t border-slate-800/70 py-2">
              <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-2 gap-y-1 [&::-webkit-details-marker]:hidden">
                <ChevronIcon className="h-3.5 w-3.5 shrink-0 text-brand-400 transition-transform group-open:rotate-90" />
                <span className="font-medium text-slate-200">{sp.name}</span>
                <span className="text-slate-400">{sp.gruppe}</span>
                <span className="ml-auto flex gap-1 text-xs">
                  {STATUS_REIHE.filter((st) => zahl(st) > 0).map((st) => (
                    <span key={st} className={`rounded-full px-2 py-0.5 font-medium ${STATUS_FARBE[st]}`}>
                      {zahl(st)} {d.status[st]}
                    </span>
                  ))}
                </span>
              </summary>
              <ul className="mt-2 space-y-1.5 pl-5">
                {sp.merkmale.map((m) => (
                  <li key={m.id} className="sm:grid sm:grid-cols-[11rem_5.5rem_1fr] sm:gap-x-2">
                    <span className="text-slate-300">{m.name}</span>{" "}
                    <span className={`inline-block self-start rounded-full px-2 py-0.5 text-center text-xs font-medium ${STATUS_FARBE[m.status] ?? STATUS_FARBE.nein}`}>
                      {d.status[m.status] ?? m.status}
                    </span>
                    <span className="block text-slate-400 sm:inline">
                      {m.text}
                      {m.seit && m.status !== "geplant" && <span className="whitespace-nowrap"> Since {tagLang(m.seit)}.</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          );
        })}
      </div>
      </div>
      </details>
    </section>
  );
}

// Security-Reviews (Jan, 29.10.2026): je Review ein Kasten wie „Analysis by sport", zu bis man ihn
// oeffnet. Inhalt vom Server (`server/app/data/security_reviews.json`) — nur, was geaendert wurde.
function SecurityReviews() {
  const [d, setD] = useState<Awaited<ReturnType<typeof api.securityReviews>> | null>(null);
  useEffect(() => { api.securityReviews().then(setD).catch(() => setD(null)); }, []);
  if (!d || !d.reviews.length) return null;
  // Alle Reviews in EINEM einklappbaren Kasten (Jan 02.12.2026), darin je Review eine aufklappbare Zeile.
  return (
    <section className="mb-8 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      <details className="group/sec">
        <summary className="flex cursor-pointer list-none items-start gap-2 [&::-webkit-details-marker]:hidden">
          <ChevronIcon className="mt-0.5 h-4 w-4 shrink-0 text-brand-400 transition-transform group-open/sec:rotate-90" />
          <span className="min-w-0 flex-1 text-sm font-bold text-slate-100">Security reviews</span>
          <span className="shrink-0 rounded-full bg-emerald-600/15 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-300">
            {d.reviews.length}
          </span>
        </summary>
        <div className="mt-3 text-sm">
          {d.reviews.map((r) => (
            <details key={`${r.datum}-${r.titel}`} className="group border-t border-slate-800/70 py-2">
              <summary className="flex cursor-pointer list-none items-start gap-2 [&::-webkit-details-marker]:hidden">
                <ChevronIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-400 transition-transform group-open:rotate-90" />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium text-slate-200">{r.titel} · {tagLang(r.datum)}</span>
                  <span className="block text-slate-400">{r.text}</span>
                </span>
                <span className="shrink-0 rounded-full bg-emerald-600/15 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:text-emerald-300">
                  {r.punkte.length} changes
                </span>
              </summary>
              <ul className="mt-2 space-y-2 pl-5">
                {r.punkte.map((p) => (
                  <li key={p.bereich} className="sm:grid sm:grid-cols-[11rem_1fr] sm:gap-x-3">
                    <span className="font-medium text-slate-200">{p.bereich}</span>{" "}
                    <span className="text-slate-300">{p.text}</span>
                  </li>
                ))}
              </ul>
            </details>
          ))}
        </div>
      </details>
    </section>
  );
}


export default function Changelog() {
  const t = useT();
  const [tage, setTage] = useState<Entry[] | null>(null);
  const [fehler, setFehler] = useState(false);
  useEffect(() => {
    api.changelog().then((d) => {
      setTage(d.days);
      // Beim Öffnen als gesehen merken -> Menü-Highlight verschwindet. Erst NACH dem Laden,
      // sonst gilt ein Eintrag als gesehen, den man nie zu sehen bekam.
      if (d.latest) {
        try { localStorage.setItem(CHANGELOG_SEEN_KEY, d.latest); } catch { /* ignore */ }
      }
    }).catch(() => setFehler(true));
  }, []);
  return (
    <div className="mx-auto max-w-2xl p-6"
         style={{ paddingTop: "calc(1.5rem + env(safe-area-inset-top))" }}>
      <ScrollToTop />
      <h1 className="mb-4 flex items-center gap-2 text-xl font-bold"><ZurueckPfeil />{t("nav.changelog")}</h1>
      <NeueFassung />

      <ReleaseStatus />
      <SportStand />
      <SecurityReviews />

      {tage === null && !fehler && (
        <p className="text-sm text-slate-400">{t("common.loading")}</p>
      )}
      {fehler && <p className="text-sm text-slate-400">{t("common.loadFailed")}</p>}

      <div className="space-y-8">
        {(tage ?? []).map((e) => (
          <section key={e.date}>
            <h2 className="mb-2 text-sm font-semibold text-brand-600 dark:text-brand-300">{tagLang(e.date)}</h2>
            <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">
              {e.items.map((it, i) => (
                // Store-Ereignisse stehen ohne Aufzaehlungspunkt und gedaempft: sie erzaehlen
                // nicht, was du kannst, sondern wo eine Fassung steht. Die SCHRIFTGROESSE bleibt
                // gleich — kleiner setzen waere genau der Fehler, den die Regel „Hinweise nie
                // winzig" meint.
                <li key={i}
                    className={it.art === "ereignis"
                      ? "-ml-5 list-none border-l-2 border-slate-700 pl-3 text-slate-400"
                      : undefined}>
                  <ItemText text={it.text} />
                  {(it.plattformen ?? []).map((p) => (
                    <span key={p.name}
                      className="ml-1.5 whitespace-nowrap rounded-full bg-slate-800/60 px-2 py-0.5 align-middle text-xs font-medium text-slate-300">
                      {p.version ? `${p.name} ${p.version}` : p.name}
                    </span>
                  ))}
                  {it.bilder && it.bilder.length > 1 ? <BilderReihe bilder={it.bilder} /> : it.img && (
                    <img src={it.img} alt={it.img_alt ?? ""} loading="lazy"
                      className="mt-2 w-full max-w-[260px] rounded-lg border border-slate-800" />
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

// Neue Web-Fassung liegt bereit (seit 14.12.2026 wird sie still angewandt, s. PwaStatus): hier ein kleiner Knopf
// fuer alle, die sie sofort wollen — statt des frueheren Banners ueber der ganzen Seite.
function NeueFassung() {
  const t = useT();
  const { bereit, anwenden } = useAppUpdate();
  if (!bereit || !anwenden) return null;
  return (
    <div className="mb-4 flex items-center gap-3 text-sm text-slate-300">
      <span className="h-2 w-2 rounded-full bg-brand-500" />
      <span>{t("pwa.updateAvailable")}</span>
      <button onClick={anwenden}
        className="rounded-full border border-brand-500/60 px-3 py-0.5 text-sm font-medium text-brand-700 hover:bg-brand-500/10 dark:text-brand-300">
        {t("pwa.update")}
      </button>
    </div>
  );
}
