// Ein Event mit allen Bestenlisten: /teams/:slug/events/:id (Jan, 01.11.2026: „eine event-ansicht fuer alle
// team-mitglieder mit den ergebnissen bei klick auf die event-kachel"). Laufend = aktueller Stand, danach das
// Ergebnis (eingefroren 24 h nach dem Ende). Gaeste sehen das Event nur bei oeffentlichem Team, in Gastform
// (Rang, Name, Initialen, Wert) — dieselben Daten, die die oeffentliche Teamseite ohnehin liefert.
import FedGlobalEtikett from "../federation/FedGlobalEtikett";
import { useGlobalVerwalter } from "../federation/globalVerwalter";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { fedGet } from "../federation/fed";
import { FedMitmachen } from "../federation/FedEventTeilnahme";
import { useFt } from "../federation/i18n";
import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, FoilBand, getToken, TeamAuftritt, TeamEvent, TeamRolle, TeamTafelMitZeilen } from "../lib/api";
import { SettingsIcon, ShareIcon, VideoIcon } from "../components/Icons";
import BestenlisteBildDialog from "../components/BestenlisteBildDialog";
import { teamInitialen } from "../components/TeamWappen";
import { TEAM_FARBEN } from "../lib/teamFarben";
import type { TeamWertungZeile } from "../lib/api";
import TeamEventsVerwalten from "../components/TeamEventsVerwalten";
import { Card } from "../components/ui";
import EventMeinTeam, { EventAngetreten } from "../components/EventMeinTeam";
import EventPodest from "../components/EventPodest";
import KunstBereich from "../components/KunstBereich";
import TeamWappen from "../components/TeamWappen";
import { bildAbzeichen, dateiTeil, uebersichtHoehe, type BildZeile } from "../lib/bestenlisteBild";
import { TeamHerkunft } from "../components/TeamHerkunft";
import TeamBanner from "../components/TeamBanner";
import { HINWEIS_KLASSE, OPTOUT_LINK, useGlobalAus } from "../components/GlobalAusHinweis";
import TeamTafelBild, { wappenVon } from "../components/TeamTafelBild";
import { teamFarbStil } from "../lib/teamFarben";
import { EVENT_SUMMEN, eventGemessen, kennzahl, tafelTitel, wertungText } from "../lib/teamKennzahlen";
import { KUNST_VORLAGE, eventZeit, eventZeitraum, eventZeitraumGenau } from "../lib/teamEvents";
import { BeitrittDialog, Tafel } from "./Team";
import { fehlerCode } from "../lib/teamKennzahlen";
import { useI18n } from "../i18n";
import { SportAbzeichen } from "../components/SportAbzeichen";
import { SPORTS, ranglistenSportart, sportLabel } from "../lib/sportClass";

/** Wie die Ergebnisse heissen: vorher Details, waehrenddessen aktueller Stand, danach Ergebnis. */
export function eventStandKey(status: TeamEvent["status"]): string {
  return status === "kommend" ? "team.event.details" : status === "beendet" ? "team.event.ergebnis" : "team.event.stand";
}

/** Vor dem Start (Jan, 01.11.2026): Countdown, gross das genaue Zeitfenster und bis wann Uploads zaehlen. */
/** Tage/Std./Min./Sek. bis `ziel`, sekundengenau. `klein` fuer die Zeile ueber den Bestenlisten eines laufenden Events. */
function Uhr({ ziel, klein = false, t }: { ziel: string; klein?: boolean; t: (k: string) => string }) {
  const [jetzt, setJetzt] = useState(Date.now());
  useEffect(() => { const h = setInterval(() => setJetzt(Date.now()), 1000); return () => clearInterval(h); }, []);
  const rest = Math.max(0, Math.floor((new Date(ziel).getTime() - jetzt) / 1000));
  const teile: [number, string][] = [
    [Math.floor(rest / 86400), "team.event.tage"], [Math.floor(rest / 3600) % 24, "team.event.stunden"],
    [Math.floor(rest / 60) % 60, "team.event.minuten"], [rest % 60, "team.event.sekunden"],
  ];
  return (
    <div className={`flex justify-center ${klein ? "gap-2" : "mb-5 gap-3"}`}>
      {teile.map(([n, k]) => (
        <div key={k} className={`rounded-xl border border-slate-800 bg-slate-900/60 text-center ${klein ? "min-w-[3.5rem] px-2 py-1" : "min-w-[4.5rem] px-3 py-2"}`}>
          <div className={`team-akzent font-bold tabular-nums ${klein ? "text-xl" : "text-3xl sm:text-4xl"}`}>{String(n).padStart(k === "team.event.tage" ? 1 : 2, "0")}</div>
          <div className="text-xs text-slate-400">{t(n === 1 && k === "team.event.tage" ? "team.event.tag" : k)}</div>
        </div>
      ))}
    </div>
  );
}

function Countdown({ ev, lang, t }: { ev: TeamEvent; lang: string; t: (k: string, p?: Record<string, string>) => string }) {
  const [von, bis] = eventZeitraumGenau(ev.start, ev.ende, ev.zeitzone, lang);
  return (
    <div className="team-rand rounded-2xl border-2 p-5 text-center">
      <p className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">{t("team.event.startIn")}</p>
      <Uhr ziel={ev.start} t={t} />
      <p className="text-xl font-bold text-slate-100 sm:text-2xl">{von}</p>
      <p className="text-sm text-slate-400">–</p>
      <p className="mb-4 text-xl font-bold text-slate-100 sm:text-2xl">{bis}</p>
      <p className="text-sm text-slate-300">{t("team.event.uploadsBis", { bis: eventZeit(ev.einfrieren_am, ev.zeitzone, lang) })}</p>
      <p className="mt-1 text-xs text-slate-400">{t("team.event.nochNichts")}</p>
    </div>
  );
}

/** Oeffentliche Event-Adresse zum Teilen (Jan, 01.11.2026) — nur bei oeffentlichem, freigegebenem Team; Gaeste sehen
 *  dort die Bestenlisten in Gastform. */
/** Gesamtsummen ueber alle Teilnehmer (Jan, 01.11.2026) — nur die angeklickten, Kacheln wie die Teamstatistik. */
const SUMMEN_SPALTEN: Record<number, string> = {
  1: "grid-cols-1", 2: "grid-cols-2", 3: "grid-cols-1 sm:grid-cols-3", 4: "grid-cols-2 sm:grid-cols-4",
  5: "grid-cols-2 sm:grid-cols-3 lg:grid-cols-5", 6: "grid-cols-2 sm:grid-cols-3 lg:grid-cols-6",
  7: "grid-cols-2 sm:grid-cols-4 lg:grid-cols-7",
};

function EventSummen({ ev, t, aktion }: { ev: TeamEvent; t: (k: string) => string; aktion?: ReactNode }) {
  const auswahl = EVENT_SUMMEN.filter((k) => (ev.summen_auswahl ?? []).includes(k.key));
  return (
    <div className="mb-4">
      {/* „Share summary" gehoert zu den Event-Summen (Jan, 16.11.2026): rechtsbuendig in deren Kopfzeile. */}
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <p className="flex-1 text-sm font-semibold uppercase tracking-wide text-slate-400">{t("team.event.teamGesamt")}</p>
        {aktion}
      </div>
      {/* Je nach Anzahl ueber die ganze Breite (Jan, 06.11.2026). Klassen ausgeschrieben, sonst findet Tailwind sie nicht. */}
      <div className={`grid gap-2 ${SUMMEN_SPALTEN[Math.min(auswahl.length, 7)] ?? "grid-cols-2"}`}>
        {auswahl.map((k) => (
          <div key={k.key} className="team-rand rounded-xl border-2 bg-slate-900/60 p-3 text-center">
            <div className="team-akzent text-2xl font-bold leading-tight">{k.fmt(ev.summen?.[k.key] ?? 0)}</div>
            <div className="text-xs text-slate-400">{t(ev.summen?.[k.key] === 1 && k.labelKey1 ? k.labelKey1 : k.labelKey)}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Team-Rangliste eines globalen Events (06.11.2026): je Team die Summe der besten N Mitglieder. */
/** Zeile des Teilen-Bilds einer Team-Rangliste — wie die Team-Bestenlisten der Community (Home.tsx TeamVergleich). */
function teamBildZeile(x: TeamWertungZeile, wert: string, ich: boolean, t: (k: string) => string) {
  const f = TEAM_FARBEN[x.farbe || "cyan"] ?? TEAM_FARBEN.cyan;
  return {
    rang: x.rang, name: x.name, initialen: teamInitialen(x.name), wert, ich, land: x.land || null,
    abzeichen: bildAbzeichen(t, x.sportarten, SPORTS),
    wappen: { logo: x.logo_url, flaeche: f.dunkelFlaeche ?? f.dunkel, schrift: f.dunkelAuf ?? "#020617",
              flaecheHell: f.hellFlaeche ?? f.hell, schriftHell: f.hellAuf ?? "#ffffff" },
  };
}

function TeamWertung({ tf, n, t, eigeneSlugs, standText, onBild }: { tf: TeamTafelMitZeilen; n: number; t: (k: string, p?: Record<string, string>) => string;
  eigeneSlugs: string[]; standText?: string | null; onBild?: () => void }) {
  const k = kennzahl(tf.kennzahl);
  // Top 10, dazu die eigenen Teams weiter hinten (wie die Community-Bestenliste, Jan 06.11.2026).
  const alle = tf.teams ?? [];
  const teams = [...alle.slice(0, 10), ...alle.slice(10).filter((x) => eigeneSlugs.includes(x.slug))];
  return (
    // Gleiche Karte und Ueberschrift wie die Fahrer-Liste links (Tafel), Jan 06.11.2026: „einheitlich".
    <Card className="p-4">
      <div className="flex items-start gap-2">
        <h3 className="team-akzent min-w-0 flex-1 font-semibold">{t("team.event.teams")} · {t(k.labelKey)}{tf.sportart && tf.sportart !== "pumpfoil" ? ` · ${sportLabel(tf.sportart, t)}` : ""}</h3>
        {onBild && alle.length > 0 && (
          <button onClick={onBild} title={t("team.bild.titel")} aria-label={t("team.bild.titel")}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1 text-sm bg-brand-500 font-semibold text-slate-950 hover:bg-brand-400">
            <ShareIcon className="h-4 w-4" /> {t("team.teilen")}
          </button>
        )}
      </div>
      <p className="text-xs text-slate-400">
        {[wertungText(tf.kennzahl, n, t), standText].filter(Boolean).join(" · ")}
      </p>
      {teams.length === 0 && <p className="mt-2 text-sm text-slate-400">{t("team.event.keineTeams")}</p>}
      <ol className="mt-2">
        {teams.map((x) => (
          <li key={x.slug ?? x.name} className="flex items-center gap-2 border-t border-slate-800 py-1.5 first:border-t-0">
            <span className={`w-6 shrink-0 text-right text-sm font-bold ${x.rang <= 3 ? "team-akzent" : "text-slate-400"}`}>{x.rang}</span>
            <TeamWappen name={x.name} logo={x.logo_url} farbe={x.farbe} size={24} />
            {/* Herkunft wie im Teilen-Bild (Jan, 07.11.2026); fester Platz, damit die Namen buendig stehen. */}
            <span className="flex w-[18px] shrink-0"><TeamHerkunft land={x.land} kuerzel={false} /></span>
            <span className="min-w-0 flex-1">
              {/* Team einer anderen Instanz (Federation): keine Teamseite hier */}
              {(x as any).extern ? <span className="block truncate text-sm text-slate-100">{x.name}</span>
                : <Link to={`/teams/${x.slug}`} className="block truncate text-sm text-slate-100 hover:text-brand-400">{x.name}</Link>}
              {x.sportarten && <span className="mt-0.5 block"><SportAbzeichen sportarten={x.sportarten} klein /></span>}
              {/* Ein mitgezaehltes Mitglied hat eine offene Meldung (08.11.2026). */}
              {x.strittig && (
                <span className="block text-[11px] font-medium text-amber-700 dark:text-amber-300" title={t("team.tafel.strittigTitel")}>
                  {t("team.tafel.strittig")}
                </span>
              )}
            </span>
            <span className="text-xs text-slate-400">{x.fahrer}/{x.teilnehmer}</span>
            <span className="text-sm font-semibold tabular-nums text-slate-100">{k.fmt(x.value)}</span>
          </li>
        ))}
      </ol>
      {/* Sprints (Jan 12.11.2026): Teams mit weniger als N Fahrern bekommen keinen Rang. */}
      {(tf.teams_ungewertet ?? []).length > 0 && (
        <>
          <p className="mt-3 text-sm text-slate-400">{t("team.event.ungewertet", { n: String(n) })}</p>
          <ul className="mt-1">
            {(tf.teams_ungewertet ?? []).map((x) => (
              <li key={x.slug ?? x.name} className="flex items-center gap-2 border-t border-slate-800 py-1.5 first:border-t-0 opacity-70">
                <span className="w-6 shrink-0 text-right text-sm text-slate-400">–</span>
                <TeamWappen name={x.name} logo={x.logo_url} farbe={x.farbe} size={24} />
                <span className="flex w-[18px] shrink-0"><TeamHerkunft land={x.land} kuerzel={false} /></span>
                <Link to={`/teams/${x.slug}`} className="min-w-0 flex-1 truncate text-sm text-slate-300 hover:text-brand-400">{x.name}</Link>
                <span className="text-xs text-slate-400">{x.fahrer}/{n}</span>
                <span className="text-sm tabular-nums text-slate-400">{k.fmt(x.value)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

/** Event-Uebersicht als Teilen-Bild (Jan, 07.11.2026): Gesamtsummen plus die ersten 3 je Kategorie; welche Kategorien
 *  (Bestenlisten, bei globalen Events auch ihre Team-Wertungen) waehlt man im Dialog. */
function EventUebersichtBild({ ev, team, t, lang, stand, onClose }: {
  ev: TeamEvent; team: TeamAuftritt; t: (k: string, p?: Record<string, string>) => string; lang: string;
  stand: string | null; onClose: () => void;
}) {
  const kategorien = [
    ...ev.tafeln.map((tf, i) => ({ key: `p${i}`, titel: tafelTitel(tf, ev, t), tf, team: false })),
    ...(ev.global || ev.mehrteam ? ev.tafeln.map((tf, i) => ({ key: `t${i}`, titel: `${t("team.event.teams")} · ${tafelTitel(tf, ev, t)}`, tf, team: true })) : []),
  ];
  // Standard: die Bestenlisten der Fahrer (hoechstens 4, damit das Bild nicht zu lang wird), Team-Wertungen abgewaehlt.
  const [wahl, setWahl] = useState<Set<string>>(() => new Set(kategorien.filter((k) => !k.team).slice(0, 4).map((k) => k.key)));
  const summen = EVENT_SUMMEN.filter((k) => (ev.summen_auswahl ?? []).includes(k.key))
    .map((k) => ({ wert: k.fmt(ev.summen?.[k.key] ?? 0), label: t(ev.summen?.[k.key] === 1 && k.labelKey1 ? k.labelKey1 : k.labelKey) }));
  const gruppen = kategorien.filter((k) => wahl.has(k.key)).map((k) => {
    const f = kennzahl(k.tf.kennzahl);
    const zeilen: BildZeile[] = k.team
      ? (k.tf.teams ?? []).slice(0, 3).map((x) => teamBildZeile(x, f.fmt(x.value), false, t))
      : k.tf.zeilen.slice(0, 3).map((z) => ({ rang: z.rang, name: z.name, initialen: z.initialen, land: z.land, wert: f.fmt(z.value),
          abzeichen: bildAbzeichen(t, z.sportarten, SPORTS), wappen: ev.global || ev.mehrteam ? wappenVon(z.teams?.[0]) : undefined }));
    return { titel: k.titel, zeilen };
  });
  const farbe = TEAM_FARBEN[team.farbe || "cyan"] ?? TEAM_FARBEN.cyan;
  const daten = {
    titel: ev.titel, titelAnpassen: true,
    unterzeile: team.name,
    unterzeile2: [eventZeitraum(ev.start, ev.ende, ev.zeitzone, lang, true), stand].filter(Boolean).join("\n"),
    zeilen: [], leer: "—", summen, gruppen, hoehe: uebersichtHoehe(summen.length, gruppen.length),
    wappenPlatz: gruppen.some((gr) => gr.zeilen.some((z) => z.wappen)),
    akzent: farbe.dunkel, akzentHell: farbe.hell,
    abzeichen: ev.status === "laeuft" || ev.status === "auswertung" ? t(`team.event.status.${ev.status}`) : null,
  };
  const umschalten = (key: string) => setWahl((w) => { const n = new Set(w); if (n.has(key)) n.delete(key); else n.add(key); return n; });
  return (
    <BestenlisteBildDialog onClose={onClose} titel={t("team.event.uebersichtTeilen")} logoUrl={ev.global ? null : team.logo_url}
      dateiname={`${dateiTeil(ev.titel) || `event-${ev.id}`}-uebersicht.jpg`} daten={daten}>
      <div className="mb-3">
        <p className="mb-1 text-xs text-slate-400">{t("team.event.uebersichtWahl")}</p>
        <div className="flex flex-col gap-1">
          {kategorien.map((k) => (
            <label key={k.key} className="flex items-center gap-2 text-sm text-slate-200">
              <input type="checkbox" checked={wahl.has(k.key)} onChange={() => umschalten(k.key)} className="h-4 w-4 accent-brand-500" />
              {k.titel}
            </label>
          ))}
        </div>
      </div>
    </BestenlisteBildDialog>
  );
}

function EventTeilen({ url, titel, t }: { url: string; titel: string; t: (k: string) => string }) {
  const [kopiert, setKopiert] = useState(false);
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <span className="text-sm text-slate-400">{t("team.event.teilen")}</span>
      <input readOnly value={url} onFocus={(e) => e.currentTarget.select()}
        className="min-w-[14rem] flex-1 rounded-lg bg-slate-950 px-3 py-1.5 font-mono text-sm text-slate-100" />
      <button className="team-knopf rounded-xl px-3 py-1.5 text-sm font-semibold"
        onClick={() => navigator.clipboard?.writeText(url).then(() => { setKopiert(true); setTimeout(() => setKopiert(false), 2000); }).catch(() => {})}>
        {kopiert ? t("team.kopiert") : t("team.kopieren")}
      </button>
      {typeof navigator.share === "function" && (
        <button className="rounded-xl border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
          onClick={() => navigator.share({ url, title: titel }).catch(() => {})}>{t("team.teilen")}</button>
      )}
    </div>
  );
}

/** `fremd` (Federation): Event eines anderen Knotens — dieselbe Seite, Daten vom Gastgeber
 *  (/api/fed/event/<instanz>/<id>), alles Lokale (Bearbeiten, Beitreten, Teamwahl, Klassenfilter) aus. */
export default function TeamEventSeite({ fremd }: { fremd?: { instanz: string; id: string } } = {}) {
  const p = useParams();
  const slug = fremd ? "" : (p.slug ?? "");
  const id = fremd ? fremd.id : (p.id ?? "");
  const { t, lang } = useI18n();
  const ft = useFt();   // Federation-Woerterbuch
  // Lauf eines anderen Fahrers zur Pruefung melden (16.11.2026): Pop-up mit Grund und optionalem Hinweis.
  const [laufMeldung, setLaufMeldung] = useState<null | { z: TeamTafelMitZeilen["zeilen"][number]; kennzahl: string }>(null);
  const gast = !getToken();
  const globalAus = useGlobalAus();
  const [team, setTeam] = useState<(TeamAuftritt & { id: number; bestenlisten_oeffentlich?: boolean; meine_rolle?: TeamRolle | null;
    anmeldungen_zulassen?: boolean; automatisch_akzeptieren?: boolean; oeffentlich?: boolean; mein_status?: string | null;
    offiziell?: boolean }) | null>(null);
  // Globale Events (06.11.2026): Bestenliste wahlweise nur fuer eines der eigenen Teams.
  const [meineTeams, setMeineTeams] = useState<{ slug: string; name: string }[]>([]);
  const teamFilter = "";   // Filter „Bestenliste fuer" entfernt (06.11.2026); der Server kennt ?team= weiter
  // Wertungsklasse (10.11.2026): "" = alle; der Server bietet nur Klassen mit >= 3 Teilnehmenden an, und nur wenn es >= 2 gibt.
  // Bestenliste + Wertungsklasse je Event merken (Jan, 11.11.2026: „wenn ich mir eine session anschaue und zurueck gehe
  // muss ich den filter wieder neu anwaehlen"). sessionStorage: gilt im Tab, bis er zu ist.
  const merkKey = `foil_event_wahl_${slug}_${id}`;
  const gemerkt = (() => { try { return JSON.parse(sessionStorage.getItem(merkKey) || "null") as { wahl?: number; klasse?: string } | null; } catch { return null; } })();
  const [klasse, setKlasse] = useState(gemerkt?.klasse ?? "");
  // Eine Bestenliste zur Zeit, per Auswahl wie die Community-Bestenliste (Jan, 06.11.2026).
  const [wahl, setWahl] = useState(gemerkt?.wahl ?? 0);
  useEffect(() => {
    try { sessionStorage.setItem(merkKey, JSON.stringify({ wahl, klasse })); } catch { /* privates Fenster */ }
  }, [merkKey, wahl, klasse]);
  const [laedt, setLaedt] = useState(false);
  const [bildTeams, setBildTeams] = useState<TeamTafelMitZeilen | null>(null);
  const [dialog, setDialog] = useState(false);
  // Ziel in der Gast-Kopfzeile (main.tsx GastRahmen); erst nach dem Einhaengen im DOM.
  const [kopfAktion, setKopfAktion] = useState<HTMLElement | null>(null);
  useEffect(() => { setKopfAktion(document.getElementById("gast-kopf-aktion")); }, []);
  const [busy, setBusy] = useState(false);
  const [ev, setEv] = useState<TeamEvent | null>(null);
  const [fehlt, setFehlt] = useState(false);
  const [bild, setBild] = useState<TeamTafelMitZeilen | null>(null);
  const [uebersicht, setUebersicht] = useState(false);
  const [popup, setPopup] = useState(false);
  const [meldung, setMeldung] = useState<string | null>(null);
  const [sports, setSports] = useState<string[]>(["pumpfoil"]);
  const [bands, setBands] = useState<FoilBand[]>([]);
  const [alleSpots, setAlleSpots] = useState<{ id: number; name: string }[]>([]);
  const nav = useNavigate();

  useEffect(() => {
    // Direkt das eine Event (01.11.2026) — auch aeltere, die in keiner Liste mehr stehen; Gaeste ueber den
    // oeffentlichen Weg (nur oeffentliche, freigegebene Teams).
    if (fremd) {   // Federation
      fedGet<any>(`/api/fed/event/${encodeURIComponent(fremd.instanz)}/${encodeURIComponent(fremd.id)}`).then((d) => {
        const k = d.kurz?.team ?? {};
        setTeam({ id: 0, slug: "", name: k.name ?? d.gastgeber, logo_url: k.logo_url ?? null, farbe: k.farbe ?? null,
          land: k.land ?? null, banner_url: k.banner_url ?? null, banner_fokus: k.banner_fokus ?? null, meine_rolle: null } as any);
        setEv({ ...d, klassen: {}, klasse: null });
      }).catch(() => setFehlt(true));
      return;
    }
    if (gast) {
      api.teamEventOeffentlich(slug, id).then((d) => { setTeam(d.team); setEv(d.event); }).catch(() => setFehlt(true));
    } else {
      // Event mehrerer Teams (16.11.2026): Mitglieder eines Gast-Teams sehen das ausrichtende Team evtl. nicht — dann
      // kommt der Kopf aus dem Event (`gastgeber`).
      Promise.allSettled([api.team(slug), api.teamEvent(slug, id, teamFilter || undefined, klasse || undefined)]).then(([tr, er]) => {
        if (er.status !== "fulfilled") { setFehlt(true); return; }
        setEv(er.value);
        if (tr.status === "fulfilled") setTeam(tr.value);
        else if (er.value.gastgeber) setTeam(er.value.gastgeber);
        else setFehlt(true);
      });
    }
  }, [slug, id, gast, teamFilter, klasse]);
  // Vorauswahl nach der Standard-Ansicht im Profil (08.11.2026): wer „Pumpfoil + Foil Scoot" eingestellt hat, sieht
  // zuerst die gemischte Bestenliste, sofern das Event eine hat. Nur beim ersten Laden dieses Events.
  useEffect(() => {
    if (!ev || gemerkt) return;   // eine gemerkte Wahl geht vor
    const i = ev.tafeln.findIndex((x) => x.sportart === ranglistenSportart());
    if (i > 0) setWahl(i);
  }, [ev?.id]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (gast || !ev?.global || fremd) return;
    api.teamsMine().then((l) => setMeineTeams(l.filter((x) => x.status === "aktiv" && x.slug !== slug)
      .map((x) => ({ slug: x.slug, name: x.name })))).catch(() => {});
  }, [gast, ev?.global, slug]);

  // Zurueck von „Anmelden und beitreten" (?beitreten=1): den Beitritts-Dialog gleich oeffnen — bestaetigen muss man
  // trotzdem, wegen des Kleingedruckten. Der Parameter wird danach entfernt (kein zweites Oeffnen beim Neuladen).
  const [such, setSuch] = useSearchParams();
  useEffect(() => {
    if (gast || !team || such.get("beitreten") !== "1") return;
    if (team.anmeldungen_zulassen && !team.mein_status) setDialog(true);
    setSuch({}, { replace: true });
  }, [team, gast]);   // eslint-disable-line react-hooks/exhaustive-deps

  // Zahnrad fuer Leitung/Moderatoren (Jan, 01.11.2026): dasselbe Popup wie in der Verwaltung.
  const globalVerwalter = useGlobalVerwalter(!gast);   // angenommene Vorschlaege auch fuer globale Verwalter
  const verwalter = !gast && (team?.meine_rolle === "leiter" || team?.meine_rolle === "moderator"
    || (globalVerwalter && !!(ev as any)?.promoted));
  // Media-Knopf (Jan 26.11.2026): Overlay-Video der ersten 3 einer Kategorie mit Namen — nur Betreiber und Event-Leitung.
  const [istAdmin, setIstAdmin] = useState(false);
  useEffect(() => { if (!gast) api.getProfile().then((p) => setIstAdmin(!!p.is_admin)).catch(() => {}); }, [gast]);
  const popupAuf = () => {
    api.communitySports().then((x) => setSports(Array.from(new Set(["pumpfoil", ...x.map((y) => y.sport)])))).catch(() => {});
    api.foilBands(true, "pumpfoil").then(setBands).catch(() => {});
    api.spotMap(false, "all").then((m) => setAlleSpots(m.filter((x) => x.spot_id != null)
      .map((x) => ({ id: x.spot_id as number, name: x.spot })).sort((a, b) => a.name.localeCompare(b.name)))).catch(() => {});
    setPopup(true);
  };
  const popupZu = () => {
    setPopup(false);
    api.teamEvent(slug, id, teamFilter || undefined).then(setEv).catch(() => nav(`/teams/${slug}`, { replace: true }));   // geloescht -> zurueck zum Team
  };

  // Beitreten direkt vom Event aus (Jan, 01.11.2026) — wer ueber einen geteilten Event-Link kommt, soll nicht erst
  // die Teamseite suchen muessen. Gaeste melden sich an und landen danach wieder hier.
  const beitreten = () => {
    setBusy(true);
    api.teamBeitreten(slug).then((r) => {
      setDialog(false);
      setMeldung(r.status === "aktiv" ? t("team.join.erfolg") : t("team.join.angefragt"));
      api.team(slug).then(setTeam).catch(() => {});
    }).catch((e) => setMeldung(t(`team.err.${fehlerCode(e)}`))).finally(() => setBusy(false));
  };

  // „Stand 14:32" in den Listen und im geteilten Bild, solange sich noch etwas aendern kann; danach „Endstand"
  // (Jan, 06.11.2026).
  const standFuer = (tf: TeamTafelMitZeilen | null | undefined): string | null => {
    if (!ev || !tf) return null;
    if (ev.status === "beendet") return t("team.event.endstand");
    if ((ev.status === "laeuft" || ev.status === "auswertung") && tf.stand) {
      // Mit Datum (Jan, 06.11.2026) — im geteilten Bild muss man sehen, von welchem Tag der Stand ist.
      return t("team.event.standUm", { zeit: new Date(tf.stand).toLocaleString(lang, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) });
    }
    return null;
  };

  if (fehlt) return <p className="text-sm text-slate-400">{t("team.nichtGefunden")}</p>;
  if (!team || !ev) return <p className="text-sm text-slate-400">{t("common.loading")}</p>;

  return (
    <div className="team-farbe w-full" style={teamFarbStil(team.farbe)}>
      {/* Zum Team: Wappen + Name als Link (der Zurueck-Pfeil steht in der Titelzeile darunter). */}
      {ev.global && ev.promoted_by ? (
        // Vorgeschlagenes globales Event (16.11.2026): „promoted by <Team>", verlinkt zum Team.
        <p className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-300">
          <FedGlobalEtikett fedWeit={!!(ev as any).fed_weit} />
          <Link to={`/teams/${ev.promoted_by.slug}`} className="inline-flex items-center gap-1.5 hover:text-slate-200">
            <TeamWappen name={ev.promoted_by.name} logo={ev.promoted_by.logo_url} farbe={ev.promoted_by.farbe} size={20} />
            {t("team.event.promotedBy", { team: ev.promoted_by.name })}
          </Link>
        </p>
      ) : ev.global ? (
        <p className="mb-3 inline-flex items-center gap-2 text-sm text-slate-300">
          <TeamWappen name={team.name} logo={team.logo_url} farbe={team.farbe} size={20} />
          {team.name}
          <FedGlobalEtikett fedWeit={!!(ev as any).fed_weit} />
        </p>
      ) : (
      <Link to={`/teams/${team.slug}`} className="mb-3 inline-flex items-center gap-2 text-sm text-slate-300 hover:text-slate-200">
        <TeamWappen name={team.name} logo={team.logo_url} farbe={team.farbe} size={20} />
        {team.name}
        <TeamHerkunft land={team.land} />
      </Link>
      )}
      {/* Event mehrerer Teams (16.11.2026): wer mitmacht — nur angenommene Teams, das ausrichtende zuerst. */}
      {ev.mehrteam && (
        <p className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-300">
          <span className="font-semibold">{t("team.event.mitTeams")}</span>
          {(ev.teams_beteiligt ?? []).filter((x) => x.status === "ausrichtend" || x.status === "angenommen").map((x) => (
            <span key={x.slug} className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 px-2 py-0.5">
              <TeamWappen name={x.name} logo={x.logo_url} farbe={x.farbe} size={18} />{x.name}
            </span>
          ))}
        </p>
      )}
      {meldung && <p className="mb-3 rounded-xl border border-slate-700 bg-slate-900/60 p-3 text-sm text-slate-200">{meldung}</p>}
      {ev.banner_url ? <TeamBanner url={ev.banner_url} fokus={ev.banner_fokus} className="mb-4" />
        : ev.teambild_zeigen !== false && team.banner_url ? <TeamBanner url={team.banner_url} fokus={team.banner_fokus} className="mb-4" /> : null}
      <div className="team-rand mb-4 border-b-2 pb-4">
        <div className="mb-1 flex flex-wrap items-center gap-2">
          {/* Eingefroren: nichts mehr zu aendern oder zu loeschen (Jan, 09.11.2026) — kein Zahnrad. */}
          {verwalter && ev.status !== "beendet" && (
            <button onClick={popupAuf} title={t("team.event.bearbeiten")} aria-label={t("team.event.bearbeiten")}
              className="order-last ml-auto shrink-0 rounded-xl border border-slate-700 p-2 text-slate-300 hover:bg-slate-800">
              <SettingsIcon className="h-5 w-5" />
            </button>
          )}
          <ZurueckPfeil fallback={`/teams/${team.slug}`} />
          <h2 className={`team-akzent text-2xl font-bold leading-tight`}>{ev.titel}</h2>
          <span className={`rounded-full px-2 py-0.5 text-xs ${ev.status === "laeuft" ? "team-knopf event-puls font-bold" : "bg-slate-800 font-semibold text-slate-300"}`}>
            {t(`team.event.status.${ev.status}`)}
          </span>
        </div>
        <p className="text-sm text-slate-400">
          <span className="font-semibold text-slate-200">{eventZeitraum(ev.start, ev.ende, ev.zeitzone, lang)}</span>
          {ev.spots.length > 0 && <> · {ev.spots.map((s) => s.name ?? `#${s.id}`).join(", ")}</>}
        </p>
        {ev.beschreibung && <p className="mt-2 whitespace-pre-line text-sm font-semibold text-slate-200">{ev.beschreibung}</p>}
        {/* Federation: federationsweit = Opt-in, der Opt-out-Satz waere falsch — dort steht der Mitmachen-Kasten */}
        {fremd && ev.global && !(ev as any).fed_weit && (
          <p className="mt-2 text-sm text-slate-300">{ft("teamEvent.fremdGlobal", { instanz: fremd.instanz })}</p>
        )}
        {!fremd && ev.global && !(ev as any).fed_weit && !globalAus && (
          <p className="mt-2 text-sm text-slate-300">
            {t("team.event.globalHinweis")}{" "}
            {/* Opt-out (Jan, 06.11.2026): Einstellungen › Privatsphaere, Karte „Globale Events". */}
            {gast ? t("team.event.globalOptOut")
              : <Link to={OPTOUT_LINK} className="text-brand-600 underline dark:text-brand-300">{t("team.event.globalOptOut")}</Link>}
          </p>
        )}
        {/* Selbst abgemeldet: derselbe Satz, angepasst und hervorgehoben, mit Link zum Aendern (Jan, 15.11.2026). */}
        {ev.global && globalAus && (
          <p className={`${HINWEIS_KLASSE} mt-2 px-3 py-2 text-sm font-semibold`}>
            {t("team.event.globalHinweisAus")}{" "}
            <Link to={OPTOUT_LINK} className="underline">{t("team.event.globalOptIn")}</Link>
          </p>
        )}
      </div>

      {/* Gaeste: „Anmelden und beitreten" oben in der Kopfzeile, in Pumpfoil-Farbe — man tritt zuerst pumpfoil.org bei
          (Jan, 01.11.2026). Angemeldete Nicht-Mitglieder: Beitreten in Teamfarbe hier auf der Seite. */}
      {team.anmeldungen_zulassen && !ev.global && gast && kopfAktion && createPortal(
        <Link to={`/login?next=${encodeURIComponent(`/teams/${team.slug}/events/${ev.id}?beitreten=1`)}`}
          className="shrink-0 rounded-xl bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400 sm:px-4 sm:py-2">
          {t("team.join.anmeldenKnopf")}
        </Link>, kopfAktion)}
      {team.anmeldungen_zulassen && !ev.global && !gast && !team.mein_status && (
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <button onClick={() => setDialog(true)} className="team-knopf shrink-0 rounded-xl px-4 py-2 font-semibold">{t("team.join.knopf")}</button>
          <span className="text-sm text-slate-400">{t("team.join.eventHinweis", { name: team.name })}</span>
        </div>
      )}
      {!gast && team.mein_status === "angefragt" && <p className="mb-4 text-sm text-slate-300">{t("team.join.wartet")}</p>}
      {/* Federation: federationsweites Event — Mitmachen je Event (Opt-in) */}
      {!gast && (ev as any).fed_weit && (ev as any).gastgeber && <FedMitmachen gastgeber={(ev as any).gastgeber} id={ev.id} />}

      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h3 className="flex-1 text-lg font-bold text-slate-100">{t(eventStandKey(ev.status))}</h3>
        {/* Referee Board (16.11.2026): nur fuer Referees (Team-Leitung/Moderation, bei globalen Events Admins). */}
        {ev.referee && (
          <Link to={`/teams/${team.slug}/events/${ev.id}/referee`}
            className="rounded-xl border-2 border-brand-500 px-3 py-1 text-sm font-semibold text-brand-700 hover:bg-brand-500/10 dark:text-brand-300">
            {t("ref.titel")}
          </Link>
        )}
      </div>
      {laufMeldung && ev.melden && (
        <MeldenDialog z={laufMeldung.z} t={t} onClose={() => setLaufMeldung(null)} onSenden={async (grund, text) => {
          const r = await api.teamEventMelden(team.slug, ev.id, { session_id: laufMeldung.z.session_id!, run_idx: laufMeldung.z.run_idx!, grund, text });
          setEv((x) => x && x.melden ? { ...x, melden: { ...x.melden, gemeldet: r.gemeldet, gesperrt: r.gesperrt } } : x);
          setLaufMeldung(null);
        }} />
      )}
      {/* Oeffentliche Korrekturen des Referees: was geaendert wurde, mit Grund und oeffentlichem Kommentar (Jan, 16.11.2026). */}
      {(ev.korrekturen ?? []).length > 0 && (
        <div className="mb-4 rounded-2xl border-2 border-fuchsia-500/60 p-3">
          <p className="mb-1.5 text-sm font-semibold uppercase tracking-wide text-slate-400">{t("ref.oeffentlichTitel")}</p>
          <ul className="space-y-1.5 text-sm">
            {(ev.korrekturen ?? []).map((k) => (
              <li key={k.id} className={k.status === "aufgehoben" ? "text-slate-500" : "text-slate-200"}>
                {k.status === "aufgehoben" && (
                  <span className="mr-1.5 rounded-md bg-slate-800 px-1.5 py-0.5 text-xs font-semibold text-slate-300">{t("ref.status.aufgehoben")}</span>
                )}
                <span className={k.status === "aufgehoben" ? "line-through" : ""}>
                <span className="font-semibold">{k.fahrer}</span>
                {" · "}<Link to={`/sessions/${k.session_id}${k.run_idx != null ? `?run=${k.run_idx}` : ""}`} className="text-brand-700 hover:underline dark:text-brand-300">
                  {k.run_idx != null ? t("ref.lauf", { n: k.run_idx + 1 }) : t("ref.session")}</Link>
                {" · "}{t(`ref.grund.${k.grund}`)}
                {k.kommentar_oeffentlich && <> — {k.kommentar_oeffentlich}</>}
                </span>
                <span className="ml-1 text-xs text-slate-500">{k.veroeffentlicht_am ? new Date(k.veroeffentlicht_am).toLocaleDateString(lang) : ""}
                  {k.bearbeitet_am ? ` · ${t("ref.bearbeitetAm", { am: new Date(k.bearbeitet_am).toLocaleDateString(lang) })}` : ""}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {/* Teamwahl globaler Events (10.11.2026): schon vor dem Start, bis 6 h vor dem Ende */}
      {(ev.global || ev.mehrteam) && ev.mein_team && !gast && ev.mein_team.aenderbar && (ev.status === "kommend" || ev.status === "laeuft") ? (
        <EventMeinTeam slug={team.slug} evId={ev.id} mt={ev.mein_team} t={t}
          onGeaendert={() => api.teamEvent(slug, id).then(setEv).catch(() => {})} />
      ) : ev.global && !gast && ev.angetreten && (ev.status === "laeuft" || ev.angetreten_mit_werten) && (
        // Nach dem Ende bzw. wenn die Teamwahl zu ist: nur noch „Du bist angetreten für …" (Jan, 11.11.2026)
        <EventAngetreten teams={ev.angetreten} t={t} />
      )}
      {ev.status === "kommend" ? (
        <Countdown ev={ev} lang={lang} t={t} />
      ) : (
        <>
        {/* GPS-Kunst (18.11.2026): Galerie, Herzen und Aufloesung statt Bestenlisten (components/KunstBereich). */}
        {ev.vorlage === KUNST_VORLAGE && !gast && <KunstBereich eventId={ev.id} />}
        {/* Waehrend das Event laeuft (Jan, 01.11.2026): wie lange noch. */}
        {ev.status === "laeuft" && (
          <div className="team-rand mb-4 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 rounded-2xl border-2 p-3">
            <span className="text-sm font-semibold uppercase tracking-wide text-slate-400">{t("team.event.endetIn")}</span>
            <Uhr ziel={ev.ende} klein t={t} />
          </div>
        )}
        {(() => {
          // Event-Uebersicht als Bild (07.11.2026): Summen + die ersten 3 je Kategorie. Blau, rechtsbuendig (Jan 16.11.2026).
          const teilen = !gast && ev.tafeln.length + (ev.summen_auswahl ?? []).length > 0 ? (
            <button onClick={() => setUebersicht(true)}
              className="ml-auto inline-flex items-center gap-1.5 rounded-xl px-3 py-1 text-sm bg-brand-500 font-semibold text-slate-950 hover:bg-brand-400">
              <ShareIcon className="h-4 w-4" /> {t("team.event.uebersichtTeilen")}
            </button>
          ) : null;
          return (ev.summen_auswahl ?? []).length > 0
            ? <EventSummen ev={ev} t={t} aktion={teilen} />
            : teilen && <div className="mb-3 flex">{teilen}</div>;
        })()}
        {/* Eine Bestenliste zur Zeit (Auswahl wie in der Community), bei globalen Events daneben ihre Team-Rangliste.
            Ueberschrift „Event category: …" + fettes Label vor der Auswahl (Jan, 16.11.2026: „zu unscheinbar"). */}
        {ev.tafeln.length > 0 && (
          <h3 className="mb-2 text-lg font-bold text-slate-100">
            {t("team.event.kategorieTitel", { name: tafelTitel(ev.tafeln[Math.min(wahl, ev.tafeln.length - 1)], ev, t) })}
          </h3>
        )}
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-300">
          {ev.tafeln.length > 1 && <span className="font-bold text-slate-100">{t("team.event.kategorieWaehlen")}</span>}
          {ev.tafeln.length > 1 && (
            <select value={Math.min(wahl, ev.tafeln.length - 1)} onChange={(x) => setWahl(Number(x.target.value))}
              className="rounded-xl border border-slate-700 bg-slate-950 px-2 py-1 text-sm font-semibold text-slate-100">
              {/* Mehrere Sportarten (z. B. Pumpfoil und Foil Scoot getrennt, Jan 07.11.2026): Sportart mit in die Auswahl. */}
              {ev.tafeln.map((tf, i) => <option key={i} value={i}>{tafelTitel(tf, ev, t)}</option>)}
            </select>
          )}
          {(() => {
            // Media (Jan 26.11.2026): die ersten 3 der angezeigten Kategorie (samt Wertungsklasse) in die Media-Ansicht,
            // Platz 1 als Hauptfahrer. Nur Kategorien aus EINEM Lauf (run_idx) — Session-Summen haben keine Spur.
            const tfM = ev.tafeln[Math.min(wahl, ev.tafeln.length - 1)];
            const top = (tfM?.zeilen ?? []).filter((z) => z.session_id && z.run_idx != null).slice(0, 3);
            if (gast || !(verwalter || istAdmin) || !tfM || !top.length) return null;
            const sprint = tfM.kennzahl.startsWith("sprint_");
            const q = new URLSearchParams({ lauf: String(top[0].run_idx) });
            if (top.length > 1) q.set("mit", top.slice(1).map((z) => `${z.session_id}:${z.run_idx}`).join(","));
            q.set("modus", sprint ? "sprint" : "start");
            if (sprint) q.set("sprint", tfM.kennzahl);
            q.set("event", [slug, ev.id, Math.min(wahl, ev.tafeln.length - 1), ...(ev.klasse ? [ev.klasse] : [])].join(":"));
            return (
              <Link to={`/sessions/${top[0].session_id}/media?${q.toString()}`} title={t("media.ev.buttonTitle")}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 px-3 py-1 text-sm font-semibold text-slate-200 hover:bg-slate-800">
                <VideoIcon className="h-4 w-4" /> {t("media.button")}
              </Link>
            );
          })()}
          {/* Wertungsklasse (10.11.2026) in derselben Zeile, ohne Beschriftung (Jan, 11.11.2026: „die buttons sind ja eindeutig"). */}
          {!gast && ev.klassen && Object.keys(ev.klassen).length > 0 &&
            (["", ...["w", "m", "nb"].filter((k) => k in ev.klassen!)] as string[]).map((k) => (
              <button key={k || "alle"} onClick={() => setKlasse(k)}
                className={`rounded-xl border px-3 py-1 text-sm ${(ev.klasse ?? "") === k ? "border-brand-500 bg-brand-500 font-semibold text-slate-950" : "border-slate-700 text-slate-200 hover:bg-slate-800"}`}>
                {k ? `${t(`wk.${k}`)} (${ev.klassen![k]})` : t("wk.alle")}
              </button>
            ))}
          {/* „Bestenliste für" (eigenes Team) wieder raus (Jan, 06.11.2026) — Top 10 + man selbst reicht. */}
          {/* Neu laden, solange sich noch etwas aendern kann (Jan, 06.11.2026). Der Server rechnet hoechstens alle 2 min neu. */}
          {!gast && !fremd && (ev.status === "laeuft" || ev.status === "auswertung") && (
            <button onClick={() => { setLaedt(true); api.teamEvent(slug, id).then(setEv).catch(() => {}).finally(() => setLaedt(false)); }}
              disabled={laedt}
              className="ml-auto inline-flex items-center gap-1.5 rounded-xl border border-slate-700 px-3 py-1 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-50">
              <svg viewBox="0 0 24 24" className={`h-4 w-4 ${laedt ? "animate-spin" : ""}`} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 12a9 9 0 1 1-2.64-6.36" /><path d="M21 3v6h-6" />
              </svg>
              {t("team.event.neuLaden")}
            </button>
          )}
        </div>
        {(() => {
          const tf0 = ev.tafeln[Math.min(wahl, ev.tafeln.length - 1)];
          if (!tf0) return null;
          // Globale Events: Top 10 und die eigene Zeile darunter (wie die Community-Bestenliste, Jan 06.11.2026).
          const tf = ev.global ? { ...tf0, zeilen: [...tf0.zeilen.slice(0, 10),
            ...(tf0.eigene && tf0.eigene.rang > 10 && !teamFilter ? [tf0.eigene] : [])] } : tf0;
          const standText = standFuer(tf0);
          return (
            <>
            {/* Siegertreppchen ueber der Bestenliste, nur beendete Events. Gleiche Rechte wie die Eventseite (Jan, 09.11.2026):
                es zeigt nur, was die Seite ohnehin geladen hat — Gaeste also in Gastform (Rang, Name, Wert, Wappen). */}
            {ev.status === "beendet" && <EventPodest evId={ev.id} tf={tf0} global={!!ev.global} t={t} />}
            <div className={`grid grid-cols-1 gap-3 ${ev.global || ev.mehrteam ? "sm:grid-cols-2" : ""}`}>
              <Tafel tf={tf} gast={gast} t={t} teamsZeigen={!!(ev.global || ev.mehrteam)} ohneFilter
                melden={!gast && ev.melden ? { ...ev.melden, onMelden: (z) => setLaufMeldung({ z, kennzahl: tf.kennzahl }) } : undefined} sportZeigen={new Set(ev.tafeln.map((x) => x.sportart)).size > 1} zurueck={{ zurueck: fremd ? `/federation/event/${fremd.instanz}/${ev.id}` : `/teams/${team.slug}/events/${ev.id}`, zurueckText: ev.titel }} onBild={gast ? undefined : () => setBild(tf)} standText={standText} />
              {(ev.global || ev.mehrteam) && <TeamWertung tf={tf} n={ev.team_wertung_n ?? 5} t={t} eigeneSlugs={meineTeams.map((x) => x.slug)} standText={standText}
                onBild={gast ? undefined : () => setBildTeams(tf0)} />}
            </div>
            </>
          );
        })()}
        </>
      )}

      {/* Teilen-Zeile unter den Bestenlisten, ueber den Regeln (Jan, 01.11.2026). */}
      {(team.bestenlisten_oeffentlich || ev.global) && !ev.mehrteam && <EventTeilen url={fremd ? window.location.href : `${window.location.origin}/teams/${team.slug}/events/${ev.id}`} titel={ev.titel} t={t} />}

      {/* Event-Regeln als kleine Box statt Link auf die ganze Regelseite (Jan, 01.11.2026): nur was fuers Event gilt. */}
      <div className="mt-6 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
        <p className="mb-1 text-sm font-semibold text-slate-200">{t("team.event.regelnTitel")}</p>
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
          {/* Was dieses Event misst und wie lange noch hochgeladen werden darf — als erste Punkte der Regeln statt oben
              im Kopf (Jan, 01.11.2026). */}
          {ev.vorlage !== KUNST_VORLAGE && eventGemessen(ev, t) && <li>{t("team.event.gemessen")}: {eventGemessen(ev, t)}</li>}
          {ev.ohne_dateien && <li>{t("team.event.ohneDateienKurz")}</li>}
          {ev.status === "auswertung" && <li>{t("team.event.auswertungHinweis", { bis: eventZeit(ev.einfrieren_am, ev.zeitzone, lang) })}</li>}
          {/* Globale Events: deren eigene Regeln statt der Team-Event-Regeln („Teamleitung kann …", 07.11.2026). */}
          {t(ev.vorlage === KUNST_VORLAGE ? "kunst.regeln" : ev.global ? "team.regeln.global.text" : "team.regeln.events.text").split("\n").filter(Boolean).map((z, i) => <li key={i}>{z}</li>)}
        </ul>
        {/* Haftungsausschluss (Jan, 01.11.2026): Events und ihre Zusagen sind Sache der Teams, nicht von pumpfoil.org. */}
        {!ev.global && <p className="mt-3 border-t border-slate-800 pt-3 text-sm text-slate-400">{t("team.event.disclaimer")}</p>}
      </div>

      {popup && (
        <TeamEventsVerwalten slug={team.slug} farbe={team.farbe} sports={sports} bands={bands} alleSpots={alleSpots}
          onMeldung={setMeldung} nurEvent={ev} onZu={popupZu} offiziell={!!team.offiziell} />
      )}

      {dialog && (
        <BeitrittDialog name={team.name} slug={team.slug} oeffentlich={!!team.oeffentlich} freigabeNoetig={!team.automatisch_akzeptieren}
          busy={busy} onJa={beitreten} onNein={() => setDialog(false)} />
      )}

      {bildTeams && (() => {
        // Team-Rangliste als Bild (Jan, 06.11.2026): Top 10, eigene Teams dahinter darunter, Wappen je Zeile.
        const k = kennzahl(bildTeams.kennzahl);
        const n = ev.team_wertung_n ?? 5;
        const alle = bildTeams.teams ?? [];
        const eigeneSlugs = meineTeams.map((x) => x.slug);
        const eigen = alle.slice(10).find((x) => eigeneSlugs.includes(x.slug));
        return (
          <BestenlisteBildDialog onClose={() => setBildTeams(null)} titel={t("team.bild.titel")} eigenesTeam logoUrl={ev.global ? null : team.logo_url}
            dateiname={`${dateiTeil(ev.titel) || `event-${ev.id}`}-teams-${bildTeams.kennzahl}.jpg`}
            daten={{
              // Wie das Fahrer-Bild: Eventname als Titel, „Teamname · Zeitraum", dann was gewertet wird (07.11.2026).
              titel: ev.titel, titelAnpassen: true,
              unterzeile: [bildTeams.sportart && bildTeams.sportart !== "pumpfoil" ? sportLabel(bildTeams.sportart, t) : null, t("team.event.teams"), t(k.labelKey)].filter(Boolean).join(" · "),
              unterzeile2: [eventZeitraum(ev.start, ev.ende, ev.zeitzone, lang, true),
                [team.name, wertungText(bildTeams.kennzahl, n, t), standFuer(bildTeams)].filter(Boolean).join(" · ")].join("\n"),
              zeilen: alle.slice(0, 10).map((x) => teamBildZeile(x, k.fmt(x.value), eigeneSlugs.includes(x.slug), t)),
              eigene: eigen ? teamBildZeile(eigen, k.fmt(eigen.value), true, t) : null,
              leer: t("team.event.keineTeams"),
              abzeichen: ev.status === "laeuft" || ev.status === "auswertung" ? t(`team.event.status.${ev.status}`) : null,
            }} />
        );
      })()}
      <EventStand ev={ev} t={t} lang={lang} />
      {uebersicht && <EventUebersichtBild ev={ev} team={team} t={t} lang={lang} stand={ev.tafeln[0] ? standFuer(ev.tafeln[0]) : null}
        onClose={() => setUebersicht(false)} />}
      {bild && <TeamTafelBild team={team} tafel={bild} onClose={() => setBild(null)} zeitraum={ev.titel} stand={standFuer(bild)}
        dateiBasis={dateiTeil(ev.titel) || `event-${ev.id}`} teamsZeigen={!!(ev.global || ev.mehrteam)}
        ohneLogo={!!ev.global} eventZeile={[ev.titel, eventZeitraum(ev.start, ev.ende, ev.zeitzone, lang, true)]}
        abzeichen={ev.status === "laeuft" || ev.status === "auswertung" ? t(`team.event.status.${ev.status}`) : null} />}
    </div>
  );
}


const MELDE_GRUENDE = ["andere_sportart", "messfehler", "doppelte_aufnahme", "fremdkraft", "ausserhalb_fenster", "sonstiges"];

function MeldenDialog({ z, t, onClose, onSenden }: {
  z: TeamTafelMitZeilen["zeilen"][number]; t: (k: string, p?: Record<string, string | number>) => string;
  onClose: () => void; onSenden: (grund: string, text: string) => Promise<void>;
}) {
  const [grund, setGrund] = useState(MELDE_GRUENDE[0]);
  const [text, setText] = useState("");
  const [fehler, setFehler] = useState<string | null>(null);
  const [laeuft, setLaeuft] = useState(false);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onClose}>
      <div className="w-full max-w-md space-y-3 rounded-2xl bg-slate-900 p-5" onClick={(e) => e.stopPropagation()}>
        <h3 className="text-lg font-bold text-slate-100">{t("ref.meldenTitel")}</h3>
        <p className="text-sm text-slate-300">{z.name} · {t("ref.lauf", { n: (z.run_idx ?? 0) + 1 })}</p>
        <div className="space-y-1">
          {MELDE_GRUENDE.map((g) => (
            <label key={g} className="flex items-center gap-2 text-sm text-slate-200">
              <input type="radio" checked={grund === g} onChange={() => setGrund(g)} /> {t(`ref.grund.${g}`)}
            </label>
          ))}
        </div>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={1000} placeholder={t("ref.meldenText")}
          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm text-slate-100" />
        <p className="text-xs text-slate-400">{t("ref.meldenHinweis")}</p>
        {fehler && <p className="text-sm text-red-700 dark:text-red-300">{fehler}</p>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-semibold text-slate-200 hover:bg-slate-700">{t("common.cancel")}</button>
          <button disabled={laeuft} onClick={async () => {
            setLaeuft(true);
            try { await onSenden(grund, text.trim()); }
            catch (e: any) { const c = /"detail":"([a-z_]+)"/.exec(String(e?.message))?.[1]; setFehler(c ? t(`ref.fehler.${c}`) : String(e?.message ?? e)); }
            finally { setLaeuft(false); }
          }} className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-40">{t("ref.meldenSenden")}</button>
        </div>
      </div>
    </div>
  );
}


/** „Ausgewertet mit …" (Jan, 16.11.2026: „damit man das nachvollziehen kann, auch noch 3 Jahre spaeter"): festgehaltener
 *  Regel- und Auswertungsstand des Endstands; vor dem Festschreiben der aktuelle als Vorschau. */
function EventStand({ ev, t, lang }: { ev: TeamEvent; t: (k: string, p?: Record<string, string | number>) => string; lang: string }) {
  // Regelstand ist ein Datum, ggf. mit Buchstaben fuer mehrere Fassungen am selben Tag ("2026-11-16b") — nur das Datum zeigen.
  const datum = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString(lang, { dateStyle: "medium" });
  const st = ev.stand;
  const teile: string[] = [];
  if (st) {
    teile.push(t("team.event.stand.regeln", { datum: datum(st.regeln) }));
    teile.push(t(st.wertung === "je-session" ? "team.event.stand.jeSession" : "team.event.stand.jeLauf", { v: st.wertung.replace(/^\D+/, "") }));
    const erk = Object.entries(st.erkennung).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} (${n})`).join(", ");
    if (erk) teile.push(t("team.event.stand.erkennung", { liste: erk }));
    const spr = Object.keys(st.sprints ?? {}).sort().map((v) => `v${v}`).join(", ");
    if (spr) teile.push(t("team.event.stand.sprints", { v: spr }));
    if (st.korrekturen) teile.push(t("team.event.stand.korrekturen", { n: st.korrekturen }));
    if (st.server) teile.push(t("team.event.stand.server", { c: st.server }));
  } else if (ev.stand_aktuell) {
    const a = ev.stand_aktuell;
    teile.push(t("team.event.stand.regeln", { datum: datum(a.regeln) }));
    teile.push(t(a.wertung === "je-session" ? "team.event.stand.jeSession" : "team.event.stand.jeLauf", { v: a.wertung.replace(/^\D+/, "") }));
    if (a.server) teile.push(t("team.event.stand.server", { c: a.server }));
  }
  const beendet = ev.status === "beendet";
  const [regelnAuf, setRegelnAuf] = useState(false);
  return (
    <div className="mt-8 border-t border-slate-800 pt-3 text-xs text-slate-500">
      <p>
        <span className="font-semibold">{t(st ? "team.event.stand.titel" : beendet ? "team.event.stand.titel" : "team.event.stand.titelVorschau")}:</span>{" "}
        {beendet && !st ? t("team.event.stand.alt") : teile.join(" · ")}
      </p>
      {!st && !beendet && <p>{t("team.event.stand.vorschau")}</p>}
      {st && <p>{t("team.event.stand.am", { zeit: new Date(st.festgeschrieben).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" }) })}{" "}
        {st.regeln_text ? (
          <button onClick={() => setRegelnAuf((v) => !v)} className="underline hover:text-slate-300">
            {t("team.event.stand.regelnDamals", { datum: datum(st.regeln) })}</button>
        ) : <Link to="/teams/regeln#events" className="underline hover:text-slate-300">{t("team.regeln.link")}</Link>}</p>}
      {/* Wortlaut der damals geltenden Regeln — festgehalten nur auf Englisch (Jan, 16.11.2026). */}
      {regelnAuf && st?.regeln_text && (
        <div lang="en" className="mt-2 space-y-2 rounded-xl border border-slate-800 p-3 text-slate-400">
          {st.regeln_text.abschnitte.map((a) => (
            <div key={a.key}>
              <p className="font-semibold text-slate-300">{a.titel}</p>
              <ul className="list-disc pl-5">{a.text.split("\n").filter(Boolean).map((z, i) => <li key={i}>{z}</li>)}</ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
