import { uiLocale } from "../lib/time";
import { FedPerfNachtrag } from "../federation/FedGlobalEtikett";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, type SaisonZeile } from "../lib/api";
import { useT } from "../i18n";
import { FedPerformanceTor } from "../federation/FedPerformanceTor";
import { Avatar, Card, Spinner } from "./ui";
import { Flagge } from "./Flagge";
import { openDmOverlay } from "./DmWidget";
import { Reiterleiste } from "./Reiter";
import { KATS, KatIcon, beideText, tagUrl, wertText, zielUrl, zweitText, type Kat } from "./perfKats";
import { sportLabel, standardSportart } from "../lib/sportClass";
import { BeatIcon, CalendarCheckIcon, DailyAverageIcon, PlaceLineIcon, PlacingGridIcon, MedalIcon, PodiumIcon, SeasonCupIcon, TrophyIcon } from "./Icons";

/**
 * Community › Performance (bis 24.12.2026 Home › Performance; Idee eines Fahrers, DM 16.11.2026; Jan 18.11.: „so wie empfohlen umsetzen").
 * Je Kalendertag (UTC) die EIGENE Platzierung in vier Kategorien gegen alle Fahrer weltweit derselben Sportart
 * (Server: /api/community/performance, nur die eigenen Zeilen). Platz immer mit Feldgroesse, Vergleich ueber das
 * Perzentil (Anteil geschlagener Fahrer), weil die Felder zwischen 15 und 80 Fahrern schwanken.
 * 18.11. abends (Jan: „erstmal das was gut und schnell umsetzbar ist"): aus den Entwuerfen des Fahrers Kategorie-Tabelle,
 * Bestleistungen, Platzverlauf je Kategorie, Zeitraum „letzte 25 Tage", aufgeteilt in Uebersicht | Verlauf.
 */
type Zeile = { tag: string; wert: number; platz: number; feld: number; perzentil: number; session_id: number; run_idx?: number;
  dauer_s?: number;   // nur laengster Lauf: Dauer desselben Laufs (02.01.2027)
  // laufender Tag (UTC): Platz und Feld aendern sich noch, Server rechnet alle ~10 min neu -> gelb hinterlegt
  vorlaeufig?: boolean };
const BUCKETS: [string, (p: number) => boolean][] = [
  ["1", (p) => p === 1], ["2", (p) => p === 2], ["3", (p) => p === 3],
  ["4–5", (p) => p >= 4 && p <= 5], ["6–10", (p) => p >= 6 && p <= 10],
  // Weitere Stufen (Jan 18.11.2026): die Felder haben 15 bis 80 Fahrer, „11+" sagte zu wenig.
  ["11–20", (p) => p >= 11 && p <= 20], ["21–30", (p) => p >= 21 && p <= 30], ["31–50", (p) => p >= 31 && p <= 50],
  ["51+", (p) => p > 50],
];
// `s2027` = Saison 2027 (1.1.–31.12.), je begonnener Saison ein Eintrag (Jan 21.11.2026)
type Zeitraum = "alle" | "30" | "25" | `s${number}`;

const schnitt = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
const tagKurz = (d: string) => new Date(d + "T12:00:00Z").toLocaleDateString(uiLocale(), { day: "numeric", month: "numeric" });

// Eine Farbe (Marken-Cyan), Deckkraft nach Perzentil: je dunkler, desto mehr Fahrer geschlagen. Die Zahl steht immer
// in der Zelle — die Farbe allein traegt keine Information.
function zellFarbe(perz: number): string {
  const a = 0.12 + 0.78 * Math.max(0, Math.min(1, perz / 100));
  return `rgba(34, 211, 238, ${a.toFixed(2)})`;
}

// Federation (nur im Knoten-Baum): ohne „Ja … weltweite Ranglisten" statt des Boards die Zustimmung (FedPerformanceTor)
export function PerformanceBereich() {
  return <FedPerformanceTor><PerformanceInhalt /></FedPerformanceTor>;
}

function PerformanceInhalt() {
  const t = useT();
  // Vorgabe nach der eigenen Standard-Sportart (Jan 21.11.2026): wer Foil Scoot faehrt, sieht die Mischung — Foil Scoot
  // allein hat zu wenige Fahrer fuer ein Feld (18.11.2026)
  const [sport, setSport] = useState<"pumpfoil" | "pumpfoil+foil_scoot">(standardSportart() === "foil_scoot" ? "pumpfoil+foil_scoot" : "pumpfoil");
  // Vorgabe: die Saison des laufenden Jahres (Jan 18.12.2026: „Season 2026 und Season 2027 und standard halt das aktuelle jahr")
  const [zeitraum, setZeitraum] = useState<Zeitraum>(`s${new Date().getUTCFullYear()}`);
  const [daten, setDaten] = useState<Awaited<ReturnType<typeof api.performance>> | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  // Saison-Rangliste als Unterreiter (Jan 05.12.2026: „vielleicht probieren wir es doch als unter-tabs unter performance";
  // vorher eigene Ansicht mit „zurueck", 04.12.) — in der Adresse (?perf=saison), die Saison-Kachel schaltet seit 07.12. nur Punkte / Ø je Tag um
  const [suche, setSuche] = useSearchParams();
  // dritter Unterreiter „Punkte" (Jan 07.12.2026): die Saison-Regeln als eigene Seite statt (i)-Fenster (?perf=punkte)
  const unter = suche.get("perf") === "saison" ? "saison" : suche.get("perf") === "punkte" ? "punkte" : "tage";
  const saisonAnsicht = unter === "saison";
  const unterZeigen = (id: string) => {
    const n = new URLSearchParams(suche);
    if (id === "saison" || id === "punkte") n.set("perf", id); else n.delete("perf");
    setSuche(n, { replace: true });
  };
  const saisonZeigen = (an: boolean) => unterZeigen(an ? "saison" : "tage");
  // Gesamtpunkte oder Punkte je Tag (Jan 05.12.2026: „einmal totals und einmal avg/day umschaltbar"), im Browser gemerkt
  const [nachSchnitt, setNachSchnitt] = useState(() => { try { return localStorage.getItem(SCHNITT_LS) === "1"; } catch { return false; } });
  const schnittSetzen = (an: boolean) => { setNachSchnitt(an); try { localStorage.setItem(SCHNITT_LS, an ? "1" : "0"); } catch { /* egal */ } };

  // Gewaehlte Saison -> Saison-Rangliste dieses Jahres vom Server (18.12.2026, Jan: „entweder ausblenden oder halt
  // funktionsfaehig machen"); „30"/„25" betreffen nur die eigenen Tage, die Rangliste bleibt dann bei der laufenden Saison.
  const rangJahr = zeitraum.startsWith("s") ? Number(zeitraum.slice(1)) : undefined;
  useEffect(() => {
    let aus = false;
    setDaten(null); setFehler(null);
    api.performance(sport, rangJahr).then((d) => { if (!aus) setDaten(d); }).catch((e) => { if (!aus) setFehler(String(e)); });
    // Der laufende Tag ist vorlaeufig und wird serverseitig alle ~10 min neu gerechnet: offene Seite still nachladen
    // (nur sichtbar, Fehler beim Nachladen ignorieren — die alten Zahlen bleiben stehen).
    const iv = window.setInterval(() => {
      if (document.visibilityState === "visible") api.performance(sport, rangJahr).then((d) => { if (!aus) setDaten(d); }).catch(() => {});
    }, 5 * 60 * 1000);
    return () => { aus = true; window.clearInterval(iv); };
  }, [sport, rangJahr]);

  // Ziel in der Titelzeile der Community (Home.tsx #kopf-rechts); fehlt es, steht die Auswahl ueber dem Inhalt
  const [kopf, setKopf] = useState<HTMLElement | null>(null);
  useEffect(() => { setKopf(document.getElementById("kopf-rechts")); }, []);
  const saisonJahr = zeitraum.startsWith("s") ? Number(zeitraum.slice(1)) : null;
  const bis = saisonJahr ? `${saisonJahr}-12-31` : "9999-12-31";
  const grenze = useMemo(() => {
    if (saisonJahr) return `${saisonJahr}-01-01`;
    if (zeitraum === "30") return new Date(Date.now() - 30 * 86400000).toISOString().slice(0, 10);
    if (zeitraum === "25") {
      const alleTage = [...new Set(KATS.flatMap((k) => (daten?.kategorien[k] ?? []).map((z) => z.tag)))].sort().reverse();
      return alleTage[24] ?? "";
    }
    return "";
  }, [zeitraum, daten, saisonJahr]);
  const je: Record<Kat, Zeile[]> = useMemo(() => {
    const o = {} as Record<Kat, Zeile[]>;
    for (const k of KATS) o[k] = (daten?.kategorien[k] ?? []).filter((z) => z.tag >= grenze && z.tag <= bis);
    return o;
  }, [daten, grenze, bis]);
  const alle = KATS.flatMap((k) => je[k]);
  const tage = [...new Set(alle.map((z) => z.tag))].sort().reverse();

  const zeitraumWahl = (
          <select value={zeitraum}
            onChange={(e) => setZeitraum(e.target.value as Zeitraum)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100">
            {/* Saisons statt „Seit 1.8.2026" (Jan 18.12.2026): Season 2026 = die Daten seit Beginn (1.8.2026), ab 2027 je
                Kalenderjahr; die kommende Saison steht schon zur Wahl. Titel aus perf.saisonTitel („Season 2027" in jeder Sprache). */}
            {saisonListe().map((j) => (
              <option key={j} value={`s${j}`}>{t("perf.saisonTitel").replace("2027", String(j))}</option>
            ))}
            {/* Nur noch die Saisons (Jan 18.12.2026: „die last 25/30 days brauchen wir garnicht mehr“) */}
          </select>
  );
  return (
    <div>
      {/* Sportart + Zeitraum rechts in der Reiterleiste (Jan 20.11.2026: „sportarten & zeitraum mit in die tab-zeile") */}
      {/* Keine Unterreiter mehr (Vorschlag eines Fahrers, 20.11.2026: „…dann koennte man den Tab Verlauf eigentlich auch raus
          nehmen. Dann braucht es keine Tabs. Einfach nur PERFORMANCE") — alles auf einer Seite, Auswahl oben rechts. */}
      {/* Zeitraum oben in der Titelzeile der Seite, sonst hier */}
      {kopf ? createPortal(zeitraumWahl, kopf) : <div className="mb-3 flex justify-end">{zeitraumWahl}</div>}
      <Reiterleiste stufe={2} aktiv={unter} onWahl={unterZeigen}
        reiter={[{ id: "tage", label: t("perf.tab.tage") }, { id: "saison", label: t("perf.rangliste.titel") },
          ...(daten?.saison || unter === "punkte" ? [{ id: "punkte", label: t("perf.punkteTag") }] : [])]} />
      <div className="space-y-4">
        {daten?.sperre && <Sperre s={daten.sperre} />}
        {fehler ? <Card className="p-4 text-sm text-red-700 dark:text-red-400">{fehler}</Card> : !daten ? <Spinner /> : unter === "punkte" ? (
          daten.saison ? <SaisonRegeln s={daten.saison} /> : <Card className="p-6 text-center text-slate-300">{t("perf.rangliste.leer")}</Card>
        ) : saisonAnsicht ? (
          daten.saison?.rangliste ? <SaisonRangliste s={daten.saison} nachSchnitt={nachSchnitt} onSchnitt={schnittSetzen} />
            : <Card className="p-6 text-center text-slate-300">{t("perf.rangliste.leer")}</Card>
        ) : (
          <>
            {/* Ohne gewertete Tage dasselbe Layout mit „–" bzw. 0 (Jan 07.12.2026: „kann das nicht schon die ganzen kacheln
                und panels … anzeigen … anstelle nur so eines leeren spruchs?"); der Satz bleibt als Hinweis darueber */}
            {alle.length === 0 && !daten.sperre && <p className="rounded-lg bg-brand-500/10 px-3 py-2 text-slate-200">{t("perf.leer")}</p>}
            <UebersichtTab je={je} alle={alle} tage={tage} saison={daten?.saison}
              nachSchnitt={nachSchnitt} onSchnitt={schnittSetzen}
              onRangliste={daten?.saison?.rangliste ? () => { saisonZeigen(true); window.scrollTo({ top: 0 }); } : undefined} />
            <VerlaufTab je={je} alle={alle} tage={tage} regel={daten?.saison?.regel} sport={sport} />
            <p className="text-xs text-slate-400">{t("perf.hinweis")}</p>
          </>
        )}
        {/* Sportart-Umschalter ganz unten (Jan 21.11.2026), Vorgabe nach der eigenen Standard-Sportart */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Foil Scoot nur zusammen mit Pumpfoil — allein zu wenige Fahrer fuer ein Feld (Jan 18.11.2026). */}
          {(["pumpfoil", "pumpfoil+foil_scoot"] as const).map((s) => (
            <button key={s} type="button" onClick={() => setSport(s)} aria-pressed={sport === s}
              className={`rounded-lg px-3 py-1.5 text-sm ${sport === s ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-950/60 text-slate-300 hover:text-slate-100"}`}>
              {sportLabel(s, t)}
            </button>
          ))}
        </div>
        <p className="text-xs text-slate-400">{t("perf.intro", { n: daten?.min_feld ?? 5 })}</p>
      </div>
    </div>
  );
}

/** Von einem Admin fuer die Saison aus dem Board genommen (Jan 24.12.2026): der Fahrer sieht es samt Grund und kann schreiben.
 *  Einen eigenen Austritt gibt es bewusst nicht. */
function Sperre({ s }: { s: { jahr: number; grund: string | null; von: number | null } }) {
  const t = useT();
  return (
    <Card className="border-amber-500/50 p-4">
      <h3 className="font-semibold text-slate-100">{t("perf.sperre.titel", { jahr: s.jahr })}</h3>
      <p className="mt-1 text-sm text-slate-300">{t("perf.sperre.text")}</p>
      {s.grund && <p className="mt-2 text-sm text-slate-100">{t("perf.sperre.grund", { grund: s.grund })}</p>}
      {s.von != null && (
        <button type="button" onClick={() => openDmOverlay(s.von!)}
          className="mt-3 rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400">{t("perf.sperre.schreiben")}</button>
      )}
    </Card>
  );
}

type Saison = NonNullable<Awaited<ReturnType<typeof api.performance>>["saison"]>;

/** Saison mit Punkten (Jan 20.11.2026: „die ab 1.1.27 zu fuellende gesamtpunkte-anzeige schon richtig, und die info was das
 *  ist … hinter einem (i) das das in einem popup anzeigt"). Server: community._saison. */
/** Seit 07.12.2026 (Jan: „season total / avg per day in die gleiche kachel und schalten bei klick die ansicht um, dann haben
 *  wir einfach wieder immer nur genau 6 kacheln") zeigt die Kachel wahlweise die Saisonpunkte oder Ø je Tag; Klick schaltet
 *  um — derselbe gemerkte Schalter wie in der Saison-Rangliste (SCHNITT_LS). Ohne Ø vom Server (aeltere Server) nur Punkte. */
function SaisonKarte({ s, nachSchnitt, onSchnitt, onRangliste }: { s: Saison; nachSchnitt: boolean; onSchnitt: (an: boolean) => void;
  onRangliste?: () => void }) {
  const t = useT();
  const schnittDa = s.schnitt !== undefined;
  const jeTag = nachSchnitt && schnittDa;
  // ohne Ø (aelterer Server) wie vorher: Klick oeffnet die Saison-Rangliste, falls es sie gibt
  const onWahl = schnittDa ? () => onSchnitt(!nachSchnitt) : onRangliste;
  const Icon = jeTag ? DailyAverageIcon : SeasonCupIcon;
  return (
    <>
      {/* Sechste Kennzahl-Kachel (Jan 20.11.2026: „mach die gesamtpunkte doch in die zeile drunter"): Pokal links,
          Punkte mittig, „Season 2027" als Label. */}
      {/* Klick schaltet Punkte / Ø je Tag um (07.12.2026; zur Saison-Rangliste fuehrt der Unterreiter, die Regeln stehen im
          Unterreiter „Punkte" — das (i) ist weg), das Umschalt-Symbol oben rechts zeigt, dass man umschalten kann */}
      <div className={`relative rounded-xl border border-brand-500/40 bg-brand-500/10 px-2.5 py-2 ${onWahl ? "cursor-pointer select-none hover:bg-brand-500/20" : ""}`}
        onClick={onWahl} role={!onWahl ? undefined : schnittDa ? "switch" : "button"} aria-checked={schnittDa ? jeTag : undefined}
        tabIndex={onWahl ? 0 : undefined} onKeyDown={onWahl ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onWahl(); } } : undefined}>
        {schnittDa && <UmschaltSymbol className="absolute right-1 top-1 h-3 w-3 text-slate-400" />}
        <div className="flex items-center gap-2">
          <Icon className="h-8 w-8 shrink-0 text-brand-700 dark:text-brand-400" />
          <div className="min-w-0 flex-1">
            <div className="whitespace-nowrap text-center text-lg font-bold leading-tight tabular-nums text-slate-100">{jeTag ? zahl1(s.schnitt) : s.punkte}</div>
            <div className="truncate text-center text-[11px] font-semibold uppercase leading-tight tracking-wide text-brand-700 dark:text-brand-300">{jeTag ? t("perf.rangliste.schnitt") : t("perf.saisonTitel")}</div>
          </div>
        </div>
      </div>
    </>
  );
}

/** Einladung zur Saison 2027 (Jan 22.12.2026): bis 1.7.2027 zaehlt alles ab 1.1. auch nachtraeglich, danach Eingang innerhalb
 *  von 14 Tagen (server/app/perf_frist.py). Garmin Connect und Polar liefern nur ab der Verknuepfung -> vorher
 *  verknuepfen oder Dateien importieren. Verschwindet am 1.7.2027 von selbst. */
const EINLADUNG_BIS = Date.UTC(2027, 6, 1);
function SaisonEinladung() {
  const t = useT();
  return (
    <Card className="border-brand-500/50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-100">{t("perf.einladung.titel")}</h2>
        <Link to="/nerd-analysen-10" className="rounded-xl border border-brand-500 bg-brand-500/10 px-3 py-1.5 text-sm font-semibold text-brand-700 hover:bg-brand-500/20 dark:text-brand-300">
          {t("perf.einladung.mehr")} →</Link>
      </div>
      <p className="mt-2 text-sm text-slate-200">{t("perf.einladung.text")}</p>
      <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-slate-200">{t("perf.einladung.konto")}</p>
      <p className="mt-3 text-sm text-slate-300">{t("perf.einladung.datei")}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Link to="/konten?tab=garmin" className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400">{t("linked.title")}</Link>
        <Link to="/import" className="rounded-xl border border-slate-600 px-4 py-2 text-sm font-semibold text-slate-200 hover:bg-slate-800">{t("import.title")}</Link>
      </div>
    </Card>
  );
}

/** Unterreiter „Punkte" (Jan 07.12.2026): die Saison-Regeln als normale Seite — vorher das (i)-Fenster an der Saison-Kachel. */
function SaisonRegeln({ s }: { s: Saison }) {
  const t = useT();
  const kats = s.regel.kategorien.map((k) => t(`perf.kat.${k}`)).join(" · ");
  const status = !s.gestartet ? t("perf.saison.startet", { jahr: String(s.jahr) })
    : s.rang ? t("perf.saison.rang", { rang: String(s.rang), fahrer: String(s.fahrer), tage: String(s.tage) })
    : t("perf.saison.nochKeine");
  return (
    <>
    {Date.now() < EINLADUNG_BIS && <SaisonEinladung />}
    <Card className="p-4">
      <div className="mb-2 flex items-center gap-2 font-semibold text-slate-100"><SeasonCupIcon className="h-5 w-5 shrink-0 text-brand-700 dark:text-brand-400" />{t("perf.saisonTitel")}</div>
      <p className="text-sm text-slate-300">{t("perf.saison.infoIntro")}</p>
      <p className="mt-2 rounded-lg bg-brand-500/10 px-3 py-2 text-sm font-medium text-slate-100">{status}</p>
      <table className="mt-3 w-full text-sm">
        <thead>
          <tr className="text-xs text-slate-400"><th className="text-left font-normal">{t("perf.saison.platz")}</th>
            <th className="text-right font-normal">{t("perf.saison.punkte")}</th></tr>
        </thead>
        <tbody className="tabular-nums">
          {s.regel.platz.map((p, i) => (
            <tr key={i} className="border-t border-slate-800">
              <td className="py-0.5 text-slate-200">{i + 1}.</td>
              <td className="py-0.5 text-right font-semibold text-slate-100">{p}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 rounded-lg bg-brand-500/10 px-3 py-2 text-sm text-slate-200">{t("perf.saison.mitmachen", { n: String(s.regel.mitmachen) })}</p>
      <p className="mt-3 text-sm text-slate-300">{t("perf.saison.kategorien", { kats })}</p>
      {s.regel.frist_tage != null && <p className="mt-3 text-sm text-slate-300">{t("perf.frist.regel", { n: String(s.regel.frist_tage) })}</p>}
      <p className="mt-2 text-xs text-slate-400">{t("perf.saison.regeln", { n: String(s.regel.min_feld), max: String(s.regel.max_tag), jahr: String(s.jahr) })}</p>
      {s.schnitt !== undefined && <p className="mt-2 text-xs text-slate-400">{t("perf.rangliste.schnittInfo", { n: String(s.regel.min_tage ?? 10) })}</p>}
    </Card>
    </>
  );
}

/** Kleines Umschalt-Symbol (zwei Pfeile) in der Saison-Kachel. */
function UmschaltSymbol({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <path d="M7 4 3 8l4 4" /><path d="M3 8h14" /><path d="m17 20 4-4-4-4" /><path d="M21 16H7" />
    </svg>
  );
}

const zahl1 = (v?: number | null) => (v == null ? "—" : v.toLocaleString(uiLocale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
const SCHNITT_LS = "pf.saison.schnitt";
/** Saisons der Zeitraum-Auswahl, neueste zuerst: 2026 (Daten seit 1.8.2026) bis zum laufenden Jahr, mindestens bis 2027. */
const saisonListe = (): number[] => {
  const bis = Math.max(new Date().getUTCFullYear(), 2027);
  return Array.from({ length: bis - 2026 + 1 }, (_, i) => bis - i);
};

function Schalter({ an, onClick, label }: { an: boolean; onClick: () => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={an} onClick={onClick}
      className="flex shrink-0 items-center gap-1.5 text-xs font-normal text-slate-400 hover:text-slate-200">
      <span className={`relative inline-block h-4 w-7 rounded-full transition-colors ${an ? "bg-brand-500" : "bg-slate-600"}`}>
        <span className={`absolute top-0.5 h-3 w-3 rounded-full bg-white transition-all ${an ? "left-3.5" : "left-0.5"}`} /></span>
      {label}</button>
  );
}

/** Saison-Rangliste (entschieden 18.11.2026, Wunsch eines Fahrers 04.12.2026): Top 10 nach Punkten, darunter die eigene
 *  Zeile und die der Freunde mit echtem Rang (Idee Jan) — wie die Bestenlisten. Vor dem ersten Start ein Probelauf. */
/** Punkteverteilung unter jeder Ranglisten-Zeile (Skizze eines Fahrers 04.12.2026): Anteil der Punkte je Kategorie,
 *  dazu grau die Mitmach-Punkte. Feste Reihenfolge und Farbe je Kategorie, damit Zeilen vergleichbar bleiben.
 *  05.12.2026 (zweite Skizze desselben Fahrers, Jan: „umsetzen"): nur zwei Farbtoene — Gold fuer Strecke/Zeit, Blau fuer
 *  Tempo, je dunkel/hell —, gedeckter, duenn und ohne Zahlen im Balken; standardmaessig aus, per Schalter an. */
const VERTEILUNG: { k: string; farbe: string }[] = [
  { k: "run_distance", farbe: "bg-amber-600" }, { k: "foil_time_day", farbe: "bg-amber-400/80" },
  { k: "sprint_60s", farbe: "bg-sky-600" }, { k: "sprint_100m", farbe: "bg-sky-400/80" },
];
const VERTEILUNG_LS = "pf.saison.verteilung";

function Verteilung({ z }: { z: SaisonZeile }) {
  const t = useT();
  if (!z.kats || z.punkte <= 0) return null;
  const teile = [...VERTEILUNG.map((v) => ({ ...v, p: z.kats![v.k] ?? 0, name: t(`perf.kat.${v.k}`) })),
    { k: "dabei", farbe: "bg-slate-500", p: z.punkte - z.platzpunkte, name: t("perf.rangliste.dabei") }].filter((x) => x.p > 0);
  return (
    <div className="flex h-1.5 w-full gap-0.5 overflow-hidden rounded-full" role="img"
      aria-label={teile.map((x) => `${x.name} ${Math.round((100 * x.p) / z.punkte)} %`).join(", ")}>
      {teile.map((x) => {
        const pz = Math.round((100 * x.p) / z.punkte);
        return <div key={x.k} className={`${x.farbe} min-w-[3px]`}
          style={{ flexGrow: x.p, flexBasis: 0 }} title={`${x.name}: ${x.p} ${t("perf.saison.punkte")} (${pz} %)`} />;
      })}
    </div>
  );
}

function VerteilungLegende() {
  const t = useT();
  return (
    <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-400">
      {VERTEILUNG.map((v) => <span key={v.k} className="flex items-center gap-1"><span className={`inline-block h-2.5 w-2.5 rounded-sm ${v.farbe}`} />
        <KatIcon k={v.k as Kat} className="h-3.5 w-3.5" />{t(`perf.kat.${v.k}`)}</span>)}
      <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-sm bg-slate-500" />{t("perf.rangliste.dabei")}</span>
    </div>
  );
}

function SaisonRangliste({ s, nachSchnitt, onSchnitt }: { s: Saison; nachSchnitt: boolean; onSchnitt: (an: boolean) => void }) {
  const t = useT();
  // Ø je Tag nur mit neuerem Server (rangliste.schnitt); sonst Gesamtpunkte
  const schnittDa = !!s.rangliste?.schnitt;
  const jeTag = nachSchnitt && schnittDa;
  const r = jeTag ? s.rangliste!.schnitt! : s.rangliste!;
  const minTage = s.rangliste?.schnitt?.min_tage ?? s.regel.min_tage ?? 10;
  const hatVerteilung = [...r.top, ...(r.ich ? [r.ich] : []), ...r.freunde].some((z) => z.kats);
  const [verteilungAn, setVerteilungAn] = useState(() => { try { return localStorage.getItem(VERTEILUNG_LS) === "1"; } catch { return false; } });
  const umschalten = () => setVerteilungAn((v) => { try { localStorage.setItem(VERTEILUNG_LS, v ? "0" : "1"); } catch { /* egal */ } return !v; });
  const mitVerteilung = hatVerteilung && verteilungAn;
  const rangZahl = (z: SaisonZeile) => z.rank ?? Number.MAX_SAFE_INTEGER;
  const unten = [...(r.ich ? [{ z: r.ich, ich: true }] : []), ...r.freunde.map((z) => ({ z, ich: false }))]
    .sort((a, b) => rangZahl(a.z) - rangZahl(b.z) || Number(b.ich) - Number(a.ich));
  const zeile = (z: SaisonZeile, ich = false) => (
    <div key={ich ? "ich" : (z.user_id ?? `p${z.fid}`)} className={`rounded-lg bg-slate-900 px-2.5 py-1.5 ${ich ? "ring-1 ring-cyan-400/60" : ""}`}>
     <div className="flex items-center gap-2">
      <span className="min-w-4 shrink-0 text-center text-xs font-bold tabular-nums text-slate-400">{z.rank ?? "–"}</span>
      <Avatar name={z.name} url={z.avatar_url} userId={z.user_id} size={30} />
      <Flagge land={z.land} />
      <div className="min-w-0 flex-1">
        {/* Partner-Fahrer (Federation): Foiler-Seite ueber die Netz-Ansicht */}
        <Link to={z.user_id != null ? `/foiler/${z.user_id}` : `/federation/foiler/${z.fid}`} className="pf-name block truncate text-sm text-slate-200 hover:underline">{z.name}</Link>
        {jeTag && z.rank == null && <div className="truncate text-[11px] text-slate-400">{t("perf.rangliste.nochTage", { n: String(Math.max(1, minTage - z.tage)) })}</div>}
      </div>
      <span className="hidden shrink-0 text-xs tabular-nums text-slate-400 sm:inline">{t("perf.rangliste.tage", { n: String(z.tage) })}</span>
      <span className="shrink-0 text-sm font-semibold tabular-nums text-slate-100">{jeTag ? zahl1(z.schnitt) : z.punkte}</span>
      <span className="shrink-0 text-[10px] uppercase text-slate-400">{jeTag ? t("perf.rangliste.proTag") : t("perf.saison.punkte")}</span>
     </div>
     {mitVerteilung && <div className="mt-1 pl-6"><Verteilung z={z} /></div>}
    </div>
  );
  const status = !s.gestartet ? null : jeTag
    ? (s.schnitt_rang ? t("perf.saison.rang", { rang: String(s.schnitt_rang), fahrer: String(s.schnitt_fahrer ?? 0), tage: String(s.tage) }) : null)
    : (s.rang ? t("perf.saison.rang", { rang: String(s.rang), fahrer: String(s.fahrer), tage: String(s.tage) }) : t("perf.saison.nochKeine"));
  // Keine eigene Box mehr (Jan 05.12.2026: „der inhalt ist in einer eigenen extra box was keinen sinn macht") — der
  // Unterreiter traegt den Titel, darunter nur die Schalter und die Liste
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-end gap-x-4 gap-y-2">
        {status && <p className="mr-auto text-sm text-slate-300">{status}</p>}
        {schnittDa && <Schalter an={nachSchnitt} onClick={() => onSchnitt(!nachSchnitt)} label={t("perf.rangliste.schnitt")} />}
        {hatVerteilung && <Schalter an={verteilungAn} onClick={umschalten} label={t("perf.rangliste.verteilung")} />}
      </div>
      {s.rangliste!.probe_ab && <p className="mb-2 rounded-lg bg-amber-300/40 px-3 py-1.5 text-xs text-amber-900 dark:bg-amber-400/15 dark:text-amber-200">
        {t("perf.rangliste.probe", { ab: new Date(s.rangliste!.probe_ab).toLocaleDateString(uiLocale()), jahr: String(Math.max(s.jahr, 2027)) })}</p>}
      {jeTag && <p className="mb-2 text-xs text-slate-400">{t("perf.rangliste.schnittInfo", { n: String(minTage) })}</p>}
      {r.top.length === 0 && !r.ich ? <p className="text-sm text-slate-400">{t("perf.rangliste.leer")}</p> : (
        <div className="space-y-1.5">
          {r.top.map((z) => zeile(z, z.user_id === r.ich?.user_id))}
          {unten.length > 0 && <>
            {r.top.length > 0 && <div className="text-center text-xs leading-none text-slate-400" aria-hidden>⋮</div>}
            {unten.map((u) => zeile(u.z, u.ich))}
          </>}
          {mitVerteilung && <VerteilungLegende />}
        </div>
      )}
    </div>
  );
}

function UebersichtTab({ je, alle, tage, saison, nachSchnitt, onSchnitt, onRangliste }: { je: Record<Kat, Zeile[]>; alle: Zeile[]; tage: string[];
  saison?: Saison | null; nachSchnitt: boolean; onSchnitt: (an: boolean) => void; onRangliste?: () => void }) {
  const t = useT();
  const quote = (n: number) => (alle.length ? `${Math.round((100 * n) / alle.length)}\u00a0%` : "–");
  const katName = (k: Kat) => t(`perf.kat.${k}`);
  return (
    <>
      {/* Kennzahlen */}
      {/* kompakt, sechs in einer Zeile ab lg (Jan 21.11.2026: „lieber etwas kleiner so das es noch in eine zeile passt ohne
          umbruch"); Werte brechen nie um (bei 1600 px mit Seitenleiste brachen Wert und „%" frueher um) */}
      {/* Wieder genau 6 Kacheln (Jan 07.12.2026): Saison und Ø je Tag teilen sich eine umschaltbare Kachel */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {([
          [t("perf.tage"), String(tage.length), CalendarCheckIcon],
          [t("perf.besserAls"), alle.length ? `${Math.round(schnitt(alle.map((z) => z.perzentil)))}\u00a0%` : "–", BeatIcon],
          [t("perf.siege"), String(alle.filter((z) => z.platz === 1).length), TrophyIcon],
          [t("perf.podium"), quote(alle.filter((z) => z.platz <= 3).length), PodiumIcon],
          [t("perf.top10"), quote(alle.filter((z) => z.platz <= 10).length), MedalIcon],
        ] as const).map(([l, v, I]) => (
          <Card key={l} className="px-2.5 py-2">
            {/* Icon ueber die ganze Hoehe links; rechts Wert und Label mittig darunter (Jan 20.11.2026) */}
            <div className="flex items-center gap-2">
              <I className="h-8 w-8 shrink-0 text-brand-700 dark:text-brand-400" />
              <div className="min-w-0 flex-1">
                <div className="whitespace-nowrap text-center text-lg font-semibold leading-tight tabular-nums text-slate-100">{v}</div>
                <div className="truncate text-center text-[11px] leading-tight text-slate-400" title={l}>{l}</div>
              </div>
            </div>
          </Card>
        ))}
        {saison && <SaisonKarte s={saison} nachSchnitt={nachSchnitt} onSchnitt={onSchnitt} onRangliste={onRangliste} />}
      </div>


      {/* Kategorie-Tabelle: Ø Platz immer mit Ø Feld, sonst sagt die Zahl nichts */}
      <Card className="overflow-x-auto p-3">
        <div className="mb-2 font-semibold text-slate-100">{t("perf.tabelle")}</div>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-400">
              <th className="py-1 pr-3 font-normal">{t("perf.spKategorie")}</th>
              <th className="px-2 py-1 text-right font-normal">{t("perf.tage")}</th>
              <th className="px-2 py-1 text-right font-normal">{t("perf.spSchnitt")}</th>
              <th className="px-2 py-1 text-right font-normal">{t("perf.spBester")}</th>
              <th className="px-2 py-1 text-right font-normal">{t("perf.spTop3")}</th>
              <th className="px-2 py-1 text-right font-normal">{t("perf.spTop20")}</th>
              <th className="px-2 py-1 text-right font-normal">{t("perf.siege")}</th>
            </tr>
          </thead>
          <tbody>
            {KATS.map((k) => {
              const z = je[k];
              return (
                <tr key={k} className="border-t border-slate-800">
                  <td className="py-1.5 pr-3 font-medium text-slate-200"><span className="flex items-center gap-1.5"><KatIcon k={k} className="h-4 w-4 text-brand-700 dark:text-brand-400" />{katName(k)}</span></td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{z.length}</td>
                  {/* Am Handy kurz „17.2 / 43", ab sm ausgeschrieben „17.2 of Ø 43 riders" (Jan 21.11.2026: „in mobile, wo wir
                      platz sparen wollen … nur noch 17,2-43 … wenn mehr platz ist, dann schreiben wir das aus") */}
                  <td className="whitespace-nowrap px-2 py-1.5 text-right tabular-nums">{z.length ? (() => {
                    const pl = schnitt(z.map((x) => x.platz)).toFixed(1), fe = Math.round(schnitt(z.map((x) => x.feld)));
                    return <>
                      <span className="sm:hidden">{pl}<span className="text-slate-400"> / {fe}</span></span>
                      <span className="hidden sm:inline">{t("perf.schnittVon", { platz: pl, feld: fe })}</span>
                    </>;
                  })() : "–"}</td>
                  {/* bester Platz = ein einzelner Tag/Lauf -> direkt zur Session (Jan 20.11.2026); bei Gleichstand der neueste */}
                  <td className="px-2 py-1.5 text-right tabular-nums">{z.length ? (() => {
                    const b = z.reduce((a, x) => (x.platz < a.platz || (x.platz === a.platz && x.tag > a.tag) ? x : a));
                    return <Link to={zielUrl(k, b)} title={b.tag} className="font-semibold text-brand-700 hover:underline dark:text-brand-300">{b.platz}</Link>;
                  })() : "–"}</td>
                  <td className="whitespace-nowrap px-2 py-1.5 text-right tabular-nums">{z.length ? `${Math.round((100 * z.filter((x) => x.platz <= 3).length) / z.length)}\u00a0%` : "–"}</td>
                  <td className="whitespace-nowrap px-2 py-1.5 text-right tabular-nums">{z.length ? `${Math.round((100 * z.filter((x) => x.platz <= 20).length) / z.length)}\u00a0%` : "–"}</td>
                  {/* genau ein Sieg = ein Lauf -> verlinkt */}
                  <td className="px-2 py-1.5 text-right tabular-nums">{z.length ? (() => {
                    const s1 = z.filter((x) => x.platz === 1);
                    return s1.length === 1
                      ? <Link to={zielUrl(k, s1[0])} title={s1[0].tag} className="font-semibold text-brand-700 hover:underline dark:text-brand-300">1</Link>
                      : s1.length;
                  })() : 0}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>

      {/* Bestleistungen: der beste eigene Wert je Kategorie im Zeitraum, mit Tag und Platz, fuehrt zur Session */}
      <Card className="p-3">
        <div className="mb-2 font-semibold text-slate-100">{t("perf.bestleistungen")}</div>
        <div className="grid grid-cols-2 gap-2 xl:grid-cols-4">
          {KATS.map((k) => {
            const z = je[k];
            const b = z.length ? z.reduce((a, x) => (x.wert > a.wert ? x : a)) : null;
            return (
              <div key={k} className="rounded-lg bg-slate-800/50 px-2.5 py-2">
                {/* kompakt wie die Kennzahl-Kacheln oben (Jan 21.11.2026: „die kacheln unten noch bitte genauso") */}
                <div className="flex items-center gap-2">
                  <KatIcon k={k} className="h-8 w-8 shrink-0 text-brand-700 dark:text-brand-400" />
                  <div className="min-w-0 flex-1">
                    {b ? (
                      <Link to={zielUrl(k, b)} className="block whitespace-nowrap text-center text-lg font-semibold leading-tight tabular-nums text-slate-100 hover:text-brand-700 dark:hover:text-brand-300">{wertText(k, b.wert)}
                        {zweitText(k, b) && <span className="block text-sm font-medium leading-tight text-slate-300">{zweitText(k, b)}</span>}</Link>
                    ) : <div className="text-center text-lg leading-tight text-slate-400">–</div>}
                    <div className="truncate text-center text-[11px] leading-tight text-slate-400">{katName(k)}</div>
                    {b && <div className="truncate text-center text-[11px] leading-tight text-slate-400">{tagKurz(b.tag)} · {t("perf.platzVon", { platz: b.platz, feld: b.feld })}</div>}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Je Kategorie: Haeufigkeit der Plaetze */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {KATS.map((k) => {
          const z = je[k];
          const max = Math.max(1, ...BUCKETS.map(([, f]) => z.filter((x) => f(x.platz)).length));
          return (
            <Card key={k} className="p-3">
              <div className="flex items-center gap-1.5 font-semibold text-slate-100"><KatIcon k={k} className="h-4 w-4 text-brand-700 dark:text-brand-400" />{katName(k)}</div>
              <div className="mt-1 text-xs text-slate-400">
                {z.length === 0 ? t("perf.keineTage") : t("perf.katZeile", { n: z.length, perz: Math.round(schnitt(z.map((x) => x.perzentil))) })}
              </div>
              <div className="mt-2 space-y-1">
                  {BUCKETS.map(([label, f]) => {
                    const n = z.filter((x) => f(x.platz)).length;
                    return (
                      <div key={label} className="flex items-center gap-2 text-xs">
                        <span className="w-11 shrink-0 text-right tabular-nums text-slate-400">{label}</span>
                        <div className="h-3 flex-1 rounded bg-slate-800">
                          {n > 0 && <div className="h-3 rounded bg-brand-500" style={{ width: `${(100 * n) / max}%` }} />}
                        </div>
                        <span className="w-6 shrink-0 tabular-nums text-slate-300">{n}</span>
                      </div>
                    );
                  })}
              </div>
            </Card>
          );
        })}
      </div>
    </>
  );
}

/** Punkte eines Tages nach der Saisonregel (community._saison_tabelle): Platzpunkte je Kategorie ab `min_feld` Fahrern
 *  plus Mitmach-Punkt. Fuer JEDEN Tag, auch vor dem ersten Saisonstart (Jan 21.11.2026: „einfach jetzt schon in der
 *  tabelle anzeigen, zaehlt halt nicht zur saison 27"). */
function tagesPunkte(je: Record<Kat, Zeile[]>, tag: string, r: Saison["regel"]): number | null {
  let p = 0, da = false;
  for (const k of KATS) {
    const z = je[k].find((x) => x.tag === tag);
    if (!z) continue;
    da = true;
    if ((r.kategorien as string[]).includes(k) && z.feld >= r.min_feld && z.platz <= r.platz.length) p += r.platz[z.platz - 1];
  }
  return da ? p + r.mitmachen : null;
}

function VerlaufTab({ je, alle, tage, regel, sport }: { je: Record<Kat, Zeile[]>; alle: Zeile[]; tage: string[]; regel?: Saison["regel"]; sport: string }) {
  const t = useT();
  // Punkte je Tag + bester Tag (Vorschlag eines Fahrers, 21.11.2026: Punkte-Zeile unter dem Raster, feste Spalte „best").
  // Bester Tag bei Gleichstand: der fruehere (wer zuerst).
  const punkte = new Map<string, number>();
  if (regel) for (const d of tage) { const p = tagesPunkte(je, d, regel); if (p != null) punkte.set(d, p); }
  const best = [...punkte.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0]?.[0] ?? null;
  // deckender Hintergrund der festen Spalten: .perf-fest in index.css (mit Ersatz fuer Browser ohne color-mix)
  const stickyBg = "perf-fest";
  const [kat, setKat] = useState<Kat>("sprint_100m");
  const katName = (k: Kat) => t(`perf.kat.${k}`);
  const reihe = [...je[kat]].sort((a, b) => a.tag.localeCompare(b.tag));
  const vorl = new Set(alle.filter((z) => z.vorlaeufig).map((z) => z.tag));
  // ohne gewertete Tage leere Zellen als Rahmen (keine Werte, keine Daten im Kopf)
  const leerSpalten = tage.length === 0 ? Array.from({ length: RASTER_LEER }, (_, i) => i) : [];
  return (
    <>
      {/* Platz je Tag in EINER Kategorie: Hoehe = Anteil geschlagener Fahrer (vergleichbar ueber Feldgroessen), die Zahl
          am Punkt ist der Platz. Baender ab 80 % / 50 % statt fester Plaetze — Platz 6 von 80 ist stark, 6 von 8 nicht. */}
      <Card className="p-3">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-2 font-semibold text-slate-100"><PlaceLineIcon className="h-5 w-5 shrink-0 text-brand-700 dark:text-brand-400" />{t("perf.platzverlauf")}</span>
          <div className="ml-auto flex flex-wrap gap-1">
            {KATS.map((k) => (
              <button key={k} type="button" onClick={() => setKat(k)} aria-pressed={kat === k}
                className={`rounded-lg px-2.5 py-1 text-xs ${kat === k ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-300 hover:text-slate-100"}`}>
                <span className="flex items-center gap-1"><KatIcon k={k} className="h-3.5 w-3.5" />{katName(k)}</span>
              </button>
            ))}
          </div>
        </div>
        <PlatzLinie reihe={reihe} kat={kat} />
        {reihe.length === 0 && <div className="text-sm text-slate-400">{t("perf.keineTage")}</div>}
        {reihe.some((z) => z.vorlaeufig) && <VorlHinweis />}
        <p className="mt-1 text-xs text-slate-400">{t("perf.platzverlaufHint")}</p>
      </Card>

      {/* Raster Kategorie x Tag: Zahl = Platz, Farbe = Anteil geschlagener Fahrer. Zeit laeuft von links nach rechts wie in
          den anderen Darstellungen (Hinweis eines Fahrers, 19.11.2026). */}
      <Card className="p-3">
        <div className="mb-2 flex items-center gap-2 font-semibold text-slate-100"><PlacingGridIcon className="h-5 w-5 shrink-0 text-brand-700 dark:text-brand-400" />{t("perf.raster")}</div>
        {/* steht beim Oeffnen ganz rechts (neueste Tage, heute): rtl-Rollbereich beginnt von selbst am rechten Ende, auch
            wenn sich die Breite nach dem ersten Zeichnen noch aendert; die Tabelle selbst bleibt ltr */}
        <div className="overflow-x-auto" dir="rtl">
          {/* innerer ltr-Block mindestens so breit wie der Rollbereich: passt die Tabelle hinein, steht sie links (Jan
              21.11.2026: „sollte trotzdem linksbuendig starten"); ist sie breiter, startet das Rollen weiter rechts */}
          <div dir="ltr" className="w-max min-w-full">
          <table className="text-xs">
            <thead>
              <tr>
                <th className="sticky left-0 z-10 perf-fest" />
                {[...tage].reverse().map((d) => (
                  // Datum und Tagespunkte oeffnen die Tageswertung im Reiter Ranglisten (Vorschlag eines Fahrers 27.12., Jan 28.12.2026)
                  <th key={d} className={`p-0 font-normal ${vorl.has(d) ? "rounded-t bg-amber-300/40 text-amber-800 dark:bg-amber-400/25 dark:text-amber-200" : "text-brand-700 dark:text-brand-300"}`}>
                    <Link to={tagUrl(d, sport)} title={vorl.has(d) ? `${d} · ${t("perf.vorlaeufig")}` : d}
                      className="block px-0.5 pb-1.5 pt-2 underline decoration-dotted underline-offset-2 hover:decoration-solid">{tagKurz(d)}</Link></th>
                ))}
                {leerSpalten.map((i) => <th key={`leer${i}`} className="px-0.5 pb-1 font-normal text-slate-400">–</th>)}
                {best && <th className={`sticky right-0 z-10 border-l-2 border-brand-500 pb-1 pl-1.5 font-normal ${stickyBg}`}>
                  <div className="text-[10px] font-semibold uppercase leading-none text-brand-700 dark:text-brand-300">{t("perf.best")}</div>
                  <Link to={tagUrl(best, sport)} title={best} className="block text-brand-700 underline decoration-dotted underline-offset-2 hover:decoration-solid dark:text-brand-300">{tagKurz(best)}</Link></th>}
              </tr>
            </thead>
            <tbody>
              {KATS.map((k) => {
                const m = new Map(je[k].map((z) => [z.tag, z]));
                return (
                  <tr key={k}>
                    <th className="sticky left-0 z-10 whitespace-nowrap perf-fest pr-2 text-left font-medium text-slate-300" title={katName(k)}>
                      <span className="flex items-center gap-1.5"><KatIcon k={k} className="h-4 w-4 text-brand-700 dark:text-brand-400" /><span className="hidden sm:inline">{katName(k)}</span></span></th>
                    {[...tage].reverse().concat(best ? [`best:${best}`] : []).map((dd) => {
                      const istBest = dd.startsWith("best:");
                      const d = istBest ? dd.slice(5) : dd;
                      const z = m.get(d);
                      return (
                        <td key={dd} className={istBest ? `sticky right-0 z-10 border-l-2 border-brand-500 p-0.5 pl-1.5 ${stickyBg}`
                          : `p-0.5 ${vorl.has(d) ? "bg-amber-300/40 dark:bg-amber-400/25" : ""}`}>
                          {z ? (
                            <Link to={zielUrl(k, z)}
                              title={`${d} · ${t("perf.platzVon", { platz: z.platz, feld: z.feld })} · ${beideText(k, z)}${z.vorlaeufig ? ` · ${t("perf.vorlaeufig")}` : ""}`}
                              className="flex h-7 w-8 items-center justify-center rounded font-semibold tabular-nums text-slate-50"
                              style={{ background: zellFarbe(z.perzentil) }}>
                              {z.platz}
                            </Link>
                          ) : <div className="h-7 w-8 rounded bg-slate-800/40" />}
                        </td>
                      );
                    })}
                    {leerSpalten.map((i) => <td key={`leer${i}`} className="p-0.5"><div className="h-7 w-8 rounded bg-slate-800/40" /></td>)}
                  </tr>
                );
              })}
              {punkte.size > 0 && (
                <tr className="border-t-2 border-slate-700">
                  <th className={`sticky left-0 z-10 whitespace-nowrap pr-2 pt-1 text-left font-semibold text-slate-200 ${stickyBg}`}>
                    <span className="flex items-center gap-1.5"><span className="inline-block w-4 text-center text-brand-700 dark:text-brand-400">Σ</span>
                      <span className="hidden sm:inline">{t("perf.punkteTag")}</span></span></th>
                  {[...tage].reverse().map((d) => (
                    <td key={d} className={`pt-1 text-center text-sm font-bold tabular-nums text-slate-100 ${vorl.has(d) ? "bg-amber-300/40 dark:bg-amber-400/25" : ""}`}
                      title={`${d} · ${t("perf.punkteTag")}`}>
                      {punkte.has(d) && <Link to={tagUrl(d, sport)} className="block py-1 hover:text-brand-700 hover:underline dark:hover:text-brand-300">{punkte.get(d)}</Link>}</td>
                  ))}
                  {best && <td className={`sticky right-0 z-10 border-l-2 border-brand-500 pl-1.5 pt-1 text-center text-sm font-bold tabular-nums text-brand-700 dark:text-brand-300 ${stickyBg}`}>
                    {punkte.get(best)}</td>}
                </tr>
              )}
            </tbody>
          </table>
          </div>
        </div>
        {tage.length > 0 && <p className="mt-2 text-sm text-slate-300">{t("perf.tagHint")}</p>}
        {punkte.size > 0 && <p className="mt-1 text-xs text-slate-400">{t("perf.punkteHint")}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span>{t("perf.legende")}</span>
          {[10, 50, 90].map((p) => (
            <span key={p} className="inline-flex items-center gap-1">
              <span className="inline-block h-3 w-5 rounded" style={{ background: zellFarbe(p) }} />{p} %
            </span>
          ))}
        </div>
        {vorl.size > 0 && <VorlHinweis />}
      </Card>

      {/* Ø Perzentil je Tag ueber alle Kategorien */}
      <Card className="p-3">
        <div className="mb-2 flex items-center gap-2 font-semibold text-slate-100"><DailyAverageIcon className="h-5 w-5 shrink-0 text-brand-700 dark:text-brand-400" />{t("perf.verlauf")}</div>
        <Verlauf punkte={[...tage].reverse().map((d) => ({ tag: d, perz: schnitt(alle.filter((x) => x.tag === d).map((x) => x.perzentil)), vorl: vorl.has(d) }))} />
        {vorl.size > 0 && <VorlHinweis />}
      </Card>
    </>
  );
}

const RASTER_LEER = 7;   // leere Rahmen-Spalten im Raster ohne gewertete Tage
const B0 = 600, H = 170, L = 34, R = 10, O = 14, U = 22;

// Diagramme auf volle Breite (Jan 20.11.2026): feste Hoehe in px, die viewBox-Breite folgt der gemessenen Breite —
// so fuellt die Linie die Karte, Schrift und Punkte bleiben unverzerrt (kein preserveAspectRatio="none").
function useViewBreite(hoeheEinheiten: number, hoehePx: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [b, setB] = useState(B0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const messen = () => { const w = el.clientWidth; if (w > 0) setB(Math.max(300, (w * hoeheEinheiten) / hoehePx)); };
    messen();
    const ro = new ResizeObserver(messen);
    ro.observe(el);
    return () => ro.disconnect();
  }, [hoeheEinheiten, hoehePx]);
  return [ref, b] as const;
}

function PlatzLinie({ reihe, kat }: { reihe: Zeile[]; kat: string }) {
  const t = useT();
  const nav = useNavigate();
  const [ref, B] = useViewBreite(H, 192);   // h-48
  const n = reihe.length;
  const x = (i: number) => (n === 1 ? (L + B - R) / 2 : L + ((B - L - R) * i) / (n - 1));
  const y = (p: number) => O + ((H - O - U) * (100 - p)) / 100;
  const nurZahlenJeder = n > 30 ? Math.ceil(n / 30) : 1;   // bei vielen Tagen nicht jede Zahl, sonst ueberlappen sie
  return (
    <div ref={ref} className="w-full"><svg viewBox={`0 0 ${B} ${H}`} className="h-48 w-full" role="img" aria-label={t("perf.platzverlauf")}>
      {/* Baender: ab 80 % und ab 50 % geschlagener Fahrer */}
      <rect x={L} y={y(100)} width={B - L - R} height={y(80) - y(100)} className="fill-emerald-500/15" />
      <rect x={L} y={y(80)} width={B - L - R} height={y(50) - y(80)} className="fill-amber-500/10" />
      {[0, 50, 80, 100].map((p) => (
        <g key={p}>
          <line x1={L} x2={B - R} y1={y(p)} y2={y(p)} stroke="currentColor" className="text-slate-700" strokeWidth={1} />
          <text x={L - 4} y={y(p) + 4} textAnchor="end" className="fill-slate-400" fontSize={11}>{p}%</text>
        </g>
      ))}
      {reihe.map((z, i) => z.vorlaeufig && <rect key={`v${z.tag}`} x={x(i) - 9} y={y(100)} width={18} height={y(0) - y(100)} rx={3} className="fill-amber-300/50 dark:fill-amber-400/25" />)}
      {n > 1 && <polyline fill="none" stroke="#22d3ee" strokeWidth={2} points={reihe.map((z, i) => `${x(i)},${y(z.perzentil)}`).join(" ")} />}
      {reihe.map((z, i) => (
        <g key={z.tag}>
          {/* jeder Punkt = ein Tag, eine Session -> antippen fuehrt hin (Jan 20.11.2026); grosse Trefferflaeche */}
          <circle cx={x(i)} cy={y(z.perzentil)} r={11} fill="transparent" className="cursor-pointer" onClick={() => nav(zielUrl(kat, z))}>
            <title>{`${z.tag} · ${t("perf.platzVon", { platz: z.platz, feld: z.feld })}`}</title>
          </circle>
          <circle cx={x(i)} cy={y(z.perzentil)} r={4} fill={z.vorlaeufig ? "#f59e0b" : "#22d3ee"} className="pointer-events-none">
            <title>{`${z.tag} · ${t("perf.platzVon", { platz: z.platz, feld: z.feld })} · ${Math.round(z.perzentil)} %`}</title>
          </circle>
          {i % nurZahlenJeder === 0 && (
            <text x={x(i)} y={y(z.perzentil) - 7} textAnchor="middle" className="fill-slate-200" fontSize={10} fontWeight={600}>{z.platz}</text>
          )}
        </g>
      ))}
      {n > 0 && <>
        <text x={L} y={H - 6} className="fill-slate-400" fontSize={11}>{reihe[0].tag}</text>
        <text x={B - R} y={H - 6} textAnchor="end" className="fill-slate-400" fontSize={11}>{reihe[n - 1].tag}</text>
      </>}
    </svg></div>
  );
}

// Legende fuer den gelb hinterlegten laufenden Tag (Jan 20.11.2026: „drunter in der Legende … Preliminary Results")
export function VorlHinweis() {
  const t = useT();
  return (
    <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
      <span className="inline-block h-3 w-5 shrink-0 rounded bg-amber-300/60 dark:bg-amber-400/40" />{t("perf.vorlaeufigLegende")}<FedPerfNachtrag />
    </div>
  );
}

function Verlauf({ punkte }: { punkte: { tag: string; perz: number; vorl?: boolean }[] }) {
  const t = useT();
  const H2 = 160, O2 = 8;
  const [ref, B] = useViewBreite(H2, 176);  // h-44
  const x = (i: number) => L + ((B - L - R) * i) / (punkte.length - 1);
  const y = (p: number) => O2 + ((H2 - O2 - U) * (100 - p)) / 100;
  return (
    <div ref={ref} className="w-full"><svg viewBox={`0 0 ${B} ${H2}`} className="h-44 w-full" role="img" aria-label={t("perf.verlauf")}>
      {[0, 50, 100].map((p) => (
        <g key={p}>
          <line x1={L} x2={B - R} y1={y(p)} y2={y(p)} stroke="currentColor" className="text-slate-700" strokeWidth={1} />
          <text x={L - 4} y={y(p) + 4} textAnchor="end" className="fill-slate-400" fontSize={11}>{p}%</text>
        </g>
      ))}
      {punkte.length >= 2 && <>
      {punkte.map((p, i) => p.vorl && <rect key={`v${p.tag}`} x={x(i) - 9} y={y(100)} width={18} height={y(0) - y(100)} rx={3} className="fill-amber-300/50 dark:fill-amber-400/25" />)}
      <polyline fill="none" stroke="#22d3ee" strokeWidth={2} points={punkte.map((p, i) => `${x(i)},${y(p.perz)}`).join(" ")} />
      {punkte.map((p, i) => (
        <circle key={p.tag} cx={x(i)} cy={y(p.perz)} r={4} fill={p.vorl ? "#f59e0b" : "#22d3ee"}>
          <title>{`${p.tag} · ${Math.round(p.perz)} %`}</title>
        </circle>
      ))}
      <text x={L} y={H2 - 6} className="fill-slate-400" fontSize={11}>{punkte[0].tag}</text>
      <text x={B - R} y={H2 - 6} textAnchor="end" className="fill-slate-400" fontSize={11}>{punkte[punkte.length - 1].tag}</text>
      </>}
    </svg>
    {/* unter zwei Tagen leerer Rahmen mit Hinweis (Jan 07.12.2026) */}
    {punkte.length < 2 && <div className="text-sm text-slate-400">{t("perf.zuWenig")}</div>}
    </div>
  );
}
