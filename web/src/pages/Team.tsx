// Teamseite /teams/:slug (31.10.2026, docs/TEAMS.md). Eine Seite fuer drei Betrachter:
//  * Mitglieder: Bestenlisten mit Links zu den Sessions, Mitgliederliste, Austreten/Einstellungen.
//  * Angemeldete ohne Mitgliedschaft: freigegebener Auftritt, Beitreten-Knopf (wenn zugelassen),
//    Bestenlisten nur bei oeffentlichem Team.
//  * Gaeste (ohne Login): nur die oeffentliche Bestenliste — Rang, Name, Initialen, Wert. Keine Links.
// Die Regeln setzt der Server (server/app/teams.py); hier wird nur gezeigt, was er liefert.
import { uiLocale } from "../lib/time";
import { Heimat } from "../federation/Heimat";
import { useFedEvents } from "../federation/fed";
import { FedTeamNetzHinweis, FedTeamNetzKlein, fedTeamNetzZustimmen } from "../federation/FedTeamNetz";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, getToken, TeamInfo, TeamLogbuchEintrag, TeamMitglied, TeamStatistik, TeamTafelMitZeilen } from "../lib/api";
import { Avatar, Card } from "../components/ui";
import { Flagge } from "../components/Flagge";
import { SportAbzeichen } from "../components/SportAbzeichen";
import { sportLabel } from "../lib/sportClass";
import { ChatBubbleIcon, FlagIcon, ShareIcon } from "../components/Icons";
import TeamTafelBild from "../components/TeamTafelBild";
import TeamQr from "../components/TeamQr";
import { Reiterleiste, useReiter } from "../components/Reiter";
import TeamEinstellungen from "./TeamEinstellungen";
import { openChatOverlay } from "../components/DmWidget";
import TeamRegeln from "./TeamRegeln";
import type { TeamAuftritt, TeamEvent, TeamEventKurz, TeamKurz } from "../lib/api";
import { TeamPrimaer } from "../components/TeamPrimaer";
import EventKurzKachel from "../components/EventKurzKachel";
import TeamWappen from "../components/TeamWappen";
import { TeamHerkunft } from "../components/TeamHerkunft";
import TeamBanner from "../components/TeamBanner";
import { teamFarbStil } from "../lib/teamFarben";
import { fehlerCode, kennzahl, sportartenText } from "../lib/teamKennzahlen";
import { KUNST_VORLAGE } from "../lib/teamEvents";
import { useI18n } from "../i18n";
import { BESTENLISTEN_PERIODS, periodeText } from "../lib/perioden";

// Kalenderjahre statt „1 Jahr" wie die Community-Bestenlisten (18.12.2026); Beschriftung ueber periodeText.
const ZEITRAEUME = BESTENLISTEN_PERIODS;

type Kopf = Pick<TeamInfo, "name" | "slug" | "beschreibung" | "logo_url" | "farbe" | "mitglieder_anzahl"> & Partial<TeamInfo>;

/** Beitritts-Dialog — auch fuer die Einladungslinks. Das Kleingedruckte steht IMMER da (Jan, 31.10.2026):
 *  wer beitritt, stimmt zu, dass die Bestenlisten oeffentlich sein KOENNEN. */
export function BeitrittDialog({ name, oeffentlich, freigabeNoetig, busy, onJa, onNein, slug }: {
  name: string; oeffentlich: boolean; freigabeNoetig: boolean; busy: boolean; onJa: () => void; onNein: () => void; slug?: string;
}) {
  const { t } = useI18n();
  const fedEvents = useFedEvents();   // aus: Beitritt ohne Netz-Zustimmung
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onNein}>
      <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-white p-5 dark:bg-slate-900" onClick={(e) => e.stopPropagation()}>
        <h3 className="mb-2 text-lg font-bold text-slate-100">{t("team.join.title", { name })}</h3>
        <p className="mb-3 text-sm text-slate-300">{freigabeNoetig ? `${t("team.join.anfrage")} ${t("team.join.anfrageProfil")}` : t("team.join.direkt")}</p>
        <p className="mb-4 text-xs leading-relaxed text-slate-400">
          {oeffentlich ? t("team.join.kleinOeffentlich") : t("team.join.kleinIntern")} {t("team.join.kleinAenderbar")}
        </p>
        {/* Federation: Teamleitung bestimmt die Verteilung im Netz — Beitritt = Zustimmung */}
        <FedTeamNetzKlein slug={slug} />
        <div className="flex justify-end gap-2">
          <button onClick={onNein} className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800">{t("common.cancel")}</button>
          <button onClick={() => { fedTeamNetzZustimmen(slug, fedEvents); onJa(); }} disabled={busy} className="team-knopf rounded-xl px-4 py-2 text-sm font-semibold disabled:opacity-50">
            {freigabeNoetig ? t("team.join.anfragen") : t("team.join.beitreten")}
          </button>
        </div>
      </div>
    </div>
  );
}

/** Volle Teamadresse zum Teilen (Jan, 31.10.2026: „das muss klar und einfach kommuniziert werden, dass das eine
 *  adresse ist, die man veroeffentlichen / teilen kann, auch an menschen ohne login"). Der Satz darunter sagt,
 *  was Gaeste dort gerade WIRKLICH sehen — haengt an Freigabe und Schalter „Bestenlisten oeffentlich". */
function TeamAdresse({ kopf, t, kompakt = false }: { kopf: Kopf; t: (k: string, p?: Record<string, string>) => string; kompakt?: boolean }) {
  const url = `${window.location.origin}/teams/${kopf.slug}`;
  const [kopiert, setKopiert] = useState(false);
  const zustand = kopf.bestenlisten_oeffentlich ? "oeffentlich" : kopf.oeffentlich ? "wartet" : "intern";
  const zeile = (
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
        <input readOnly value={url} onFocus={(e) => e.currentTarget.select()}
          className={`min-w-[14rem] flex-1 rounded-lg bg-slate-950 px-3 py-2 font-mono text-sm text-slate-100 ${kompakt ? "text-right" : ""}`} />
        <button className="team-knopf rounded-xl px-3 py-2 text-sm font-semibold"
          onClick={() => navigator.clipboard?.writeText(url).then(() => { setKopiert(true); setTimeout(() => setKopiert(false), 2000); }).catch(() => {})}>
          {kopiert ? t("team.kopiert") : t("team.kopieren")}
        </button>
        {typeof navigator.share === "function" && (
          <button className="rounded-xl border border-slate-700 px-3 py-2 text-sm text-slate-200 hover:bg-slate-800"
            onClick={() => navigator.share({ url, title: kopf.name }).catch(() => {})}>{t("team.teilen")}</button>
        )}
      </div>
  );
  // Fremde (Jan, 01.11.2026): nur die Zeile neben „Beitreten“, ohne Karte und ohne Erklaerung.
  if (kompakt) return zeile;
  return (
    <Card className="mb-4 p-4">
      <p className="mb-1 text-sm font-semibold text-slate-100">{t("team.adresseTeilen.titel")}</p>
      {zeile}
      <p className={`mt-2 text-sm ${zustand === "oeffentlich" ? "text-slate-300" : "text-amber-700 dark:text-amber-300"}`}>
        {t(`team.adresseTeilen.${zustand}`)}
      </p>
    </Card>
  );
}

function Statistik({ s, t }: { s: TeamStatistik; t: (k: string, p?: Record<string, string>) => string }) {
  const km = (m: number) => (m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(m < 100000 ? 1 : 0)} km`);
  const zeit = (sek: number) => (sek < 3600 ? `${Math.round(sek / 60)} min` : `${(sek / 3600).toFixed(1)} h`);
  const kacheln: [string, string][] = [
    [t("team.stat.pumps"), s.pumps.toLocaleString(uiLocale())],
    [t("team.stat.strecke"), km(s.distance_m)],
    [t("team.stat.zeit"), zeit(s.time_s)],
    [t("team.stat.sessions"), s.sessions.toLocaleString(uiLocale())],
    [t("team.stat.laeufe"), s.runs.toLocaleString(uiLocale())],
    [t("team.stat.aktiv"), `${s.aktive} / ${s.mitglieder}`],
  ];
  return (
    <div className="mb-4 grid grid-cols-3 gap-2 sm:grid-cols-6">
      {kacheln.map(([l, v]) => (
        <div key={l} className="rounded-xl border border-slate-800 bg-slate-900/60 p-2 text-center">
          <div className="team-akzent text-lg font-bold leading-tight">{v}</div>
          <div className="text-xs text-slate-400">{l}</div>
        </div>
      ))}
    </div>
  );
}

/** Event-Kachel der Teamseite: seit 10.11.2026 dieselbe wie auf der Community-Seite und unter „Alle Events" (Jan: „nimm
 *  doch die gleiche wie ueberall") — ohne Teamabzeichen, das Team steht im Kopf. Bild nur das Eventbild: das Teambild
 *  steht auf dieser Seite schon oben. */
// Einladungen anderer Teams zu ihren Events (16.11.2026): nur offene zeigen, Leitung/Moderation nimmt an oder lehnt ab.
function EventEinladungen({ slug, onGeaendert }: { slug: string; onGeaendert: () => void }) {
  const { t } = useI18n();
  const [liste, setListe] = useState<Awaited<ReturnType<typeof api.teamEventEinladungen>> | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const holen = () => api.teamEventEinladungen(slug).then(setListe).catch(() => setListe(null));
  useEffect(() => { holen(); }, [slug]);   // eslint-disable-line react-hooks/exhaustive-deps
  const offen = (liste ?? []).filter((x) => x.status === "eingeladen");
  if (!offen.length) return null;
  const antworten = (id: number, ja: boolean) => api.teamEventEinladungAntworten(slug, id, ja)
    .then(() => { holen(); onGeaendert(); }).catch((e) => setFehler(t(`team.err.${fehlerCode(e)}`)));
  return (
    <div className="mb-4 space-y-2">
      {offen.map((x) => (
        <div key={x.event_id} className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3">
          <TeamWappen name={x.team.name} logo={x.team.logo_url} farbe={x.team.farbe} size={32} />
          <p className="min-w-0 flex-1 text-sm text-slate-200">
            {t("team.event.einladungText", { team: x.team.name, titel: x.titel })}
            <span className="block text-xs text-slate-400">{new Date(x.start).toLocaleDateString(uiLocale())} – {new Date(x.ende).toLocaleDateString(uiLocale())}</span>
          </p>
          <button onClick={() => antworten(x.event_id, true)}
            className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400">{t("team.event.einladungAnnehmen")}</button>
          <button onClick={() => antworten(x.event_id, false)}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800">{t("team.event.einladungAblehnen")}</button>
        </div>
      ))}
      {fehler && <p className="text-sm text-red-700 dark:text-red-400">{fehler}</p>}
    </div>
  );
}

function TeamEventKachel({ e, kopf }: { e: TeamEvent; kopf: TeamAuftritt }) {
  // Event eines anderen Teams, bei dem dieses Team mitmacht (16.11.2026): Kachel mit dem ausrichtenden Team, Link dorthin.
  const host = e.team_slug && e.team_slug !== kopf.slug ? (e.teams_beteiligt ?? []).find((x) => x.status === "ausrichtend") : null;
  const kurz: TeamEventKurz = {
    id: e.id, titel: e.titel, beschreibung: e.beschreibung, start: e.start, ende: e.ende, zeitzone: e.zeitzone,
    status: e.status, sportarten: eventSportarten(e), spots: e.spots, global: e.global,
    team: host ? { slug: host.slug, name: host.name, logo_url: host.logo_url, farbe: host.farbe, land: null }
      : { slug: kopf.slug, name: kopf.name, logo_url: kopf.logo_url, farbe: kopf.farbe, land: kopf.land },
    banner_url: e.banner_url ?? null, banner_fokus: e.banner_fokus ?? null,
    // Zugesagte Teams in der Kachel (Jan, 16.11.2026), wie „Mit:“ auf der Eventseite.
    mit_teams: e.mehrteam ? (e.teams_beteiligt ?? []).filter((x) => x.status === "ausrichtend" || x.status === "angenommen") : undefined,
  };
  return <EventKurzKachel e={kurz} ohneTeam={!host} />;
}

/** Vergangene Events (aelter als eine Woche) unten — mit derselben Kachel wie oben, ohne Sieger (Jan, 01.11.2026). */
function VergangeneEvents({ events, kopf, t }: {
  events: TeamEvent[]; kopf: TeamAuftritt; t: (k: string, p?: Record<string, string>) => string;
}) {
  return (
    <div className="mt-4">
      <h3 className="mb-2 font-semibold text-slate-100">{t("team.event.vergangen")}</h3>
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {events.map((e) => <TeamEventKachel key={e.id} e={e} kopf={kopf} />)}
      </div>
    </div>
  );
}

/** Sportarten eines Events: die seiner Bestenlisten, ohne Bestenliste die der Gesamtsummen. */
function eventSportarten(e: TeamEvent): string[] {
  if (e.vorlage === KUNST_VORLAGE) return []; // GPS-Kunst: alle Sportarten erlaubt, kein Badge
  const aus = e.tafeln.length ? e.tafeln.map((tf) => tf.sportart) : [e.summen_sportart ?? "pumpfoil"];
  return Array.from(new Set(aus));
}

function Logbuch({ eintraege, t, zurueck }: { eintraege: TeamLogbuchEintrag[]; t: (k: string, p?: Record<string, string>) => string; zurueck: { zurueck: string; zurueckText: string } }) {
  return (
    <Card className="mt-4 p-4">
      <h3 className="mb-1 font-semibold text-slate-100">{t("team.logbuch")}</h3>
      <p className="mb-2 text-xs text-slate-400">{t("team.logbuchHinweis")}</p>
      {eintraege.length === 0 ? <p className="text-sm text-slate-400">{t("team.logbuchLeer")}</p> : (
        <ul>
          {eintraege.map((e, i) => {
            const k = kennzahl(e.kennzahl);
            const p = { name: e.name ?? "—", was: t(k.labelKey), wert: k.fmt(e.wert),
                        vorher: e.vorher_name ?? "—", vorherWert: e.vorher_wert != null ? k.fmt(e.vorher_wert) : "" };
            const text = e.vorher_wert == null ? t("team.logbuch.start", p) : t("team.logbuch.gebrochen", p);
            const datum = e.gefahren_am ?? e.erfasst_am;
            return (
              <li key={i} className="flex items-start gap-2 border-t border-slate-800 py-2 text-sm first:border-t-0">
                <span className="w-20 shrink-0 text-xs text-slate-400">{datum ? new Date(datum).toLocaleDateString(uiLocale()) : ""}</span>
                <span className="min-w-0 flex-1 text-slate-200">
                  {e.session_id ? <Link to={`/sessions/${e.session_id}`} state={zurueck} className="hover:underline">{text}</Link> : text}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function Tafel({ tf, gast, t, onBild, ohneFilter = false, zurueck, sportZeigen = false, standText, teamsZeigen = false, melden }: {
  tf: TeamTafelMitZeilen; gast: boolean; t: (k: string, p?: Record<string, string>) => string; onBild?: () => void;
  /** Sportart als Marke neben der Ueberschrift — wenn die Bestenlisten verschiedene Sportarten haben (Jan, 02.11.2026:
   * „in den kacheln fehlt die anzeige welche sportart jeweils gemeint ist"). */
  sportZeigen?: boolean;
  /** Filterzeile („auch nur GPS" …) weglassen — auf der Event-Seite (Jan, 01.11.2026). */
  ohneFilter?: boolean;
  /** Zurueck-Link der Session- und Profilseite („‹ Eventname" statt „‹ Sessions", Jan 01.11.2026), wie in LaengsteLaeufe. */
  zurueck?: { zurueck: string; zurueckText: string };
  /** „Stand 14:32" unter der Ueberschrift (Event-Seite, Jan 06.11.2026: „direkt mit in den listen"). */
  standText?: string | null;
  /** Globale Events: Spalte mit den Team-Wappen, Teamname beim Darueberfahren (Jan, 07.11.2026). */
  teamsZeigen?: boolean;
  /** Events (16.11.2026): Teilnehmer markieren Laeufe anderer zur Pruefung; gemeldete zeigen „wird geprueft". */
  melden?: { erlaubt: boolean; gemeldet: number[][]; gesperrt: number[][]; ich: number; onMelden: (z: TeamTafelMitZeilen["zeilen"][number]) => void };
}) {
  const k = kennzahl(tf.kennzahl);
  const filter = [
    tf.sportart !== "pumpfoil" && !sportZeigen ? t(`cls.sport.${tf.sportart}`) : null,
    tf.nur_teamspots ? t("team.tafel.nurTeamspots") : null,
    tf.nur_brett ? t("team.tafel.nurBrett") : null,
    // „auch nur GPS" steht nicht mehr an jeder Bestenliste (Jan, 01.11.2026) — das erklaert das Team, wenn es will.
  ].filter(Boolean).join(" · ");
  return (
    <Card className="p-4">
      <div className="flex items-start gap-2">
        <h3 className="team-akzent min-w-0 flex-1 font-semibold">
          {t(k.labelKey)}
          {sportZeigen && (
            <span className="ml-2 inline-block rounded-full bg-slate-800 px-2 py-0.5 align-middle text-xs font-medium text-slate-300">
              {sportLabel(tf.sportart, t)}
            </span>
          )}
        </h3>
        {onBild && tf.zeilen.length > 0 && (
          <button onClick={onBild} title={t("team.bild.titel")} aria-label={t("team.bild.titel")}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1 text-sm bg-brand-500 font-semibold text-slate-950 hover:bg-brand-400">
            <ShareIcon className="h-4 w-4" /> {t("team.teilen")}
          </button>
        )}
      </div>
      {filter && !ohneFilter && <p className="text-xs text-slate-400">{filter}</p>}
      {standText && <p className="text-xs text-slate-400">{standText}</p>}
      {tf.zeilen.length === 0 ? <p className="mt-2 text-sm text-slate-400">{t("team.tafel.leer")}</p> : (
        <ol className="mt-2">
          {tf.zeilen.map((z) => {
            const wert = k.fmt(z.value);
            const ziel = gast || !z.user_id ? null
              : z.session_id ? `/sessions/${z.session_id}${z.run_idx != null ? `?run=${z.run_idx}${tf.kennzahl.startsWith("sprint_") ? `&sprint=${tf.kennzahl}` : ""}` : ""}`
              : `/foiler/${z.user_id}`;
            return (
              <li key={`${z.rang}-${z.user_id ?? z.name}`} className={`relative flex items-center gap-2 border-t border-slate-800 py-1.5 first:border-t-0 ${ziel ? "rounded-lg hover:bg-slate-800/60" : ""}`}>
                {/* Ganze Zeile klickbar (Jan, 11.11.2026): Lauf (?run=), Session oder Profil — je nachdem, worauf sich die
                    Bestenliste bezieht. Ein Link UEBER der Zeile, Profilbild und Wappen liegen darueber (eigene Links). */}
                {/* Federation: Gast mit Session auf der Heimat -> Zeile fuehrt dorthin */}
                {!gast && (z as any).extern_url
                  ? <a href={(z as any).extern_url} aria-label={`${z.name ?? "—"} · ${wert}`} className="absolute inset-0 z-0 rounded-lg" />
                  : ziel && <Link to={ziel} state={zurueck} aria-label={`${z.name ?? "—"} · ${wert}`} className="absolute inset-0 z-0 rounded-lg" />}
                <span className={`w-6 shrink-0 text-right text-sm font-bold ${z.rang <= 3 ? "team-akzent" : "text-slate-400"}`}>{z.rang}</span>
                {gast || !z.user_id ? (
                  <span className="team-farbe team-flaeche inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold text-slate-200">{z.initialen}</span>
                ) : <span className="relative z-10 shrink-0"><Avatar name={z.name} url={z.avatar_url} seed={z.user_id} userId={z.user_id} size={28} linkState={zurueck} /></span>}
                <Flagge land={z.land} />
                {teamsZeigen && (
                  <span className="relative z-10 flex w-7 shrink-0 -space-x-2" title={(z.teams ?? []).map((x) => x.name).join(", ") || undefined}>
                    {(z.teams ?? []).slice(0, 2).map((x) => (x as any).extern
                      ? <span key={x.name} className="shrink-0" title={x.name}><TeamWappen name={x.name} logo={x.logo_url} farbe={x.farbe} size={20} /></span>
                      : (
                      <Link key={x.slug} to={`/teams/${x.slug}`} className="shrink-0" aria-label={x.name}>
                        <TeamWappen name={x.name} logo={x.logo_url} farbe={x.farbe} size={20} />
                      </Link>
                    ))}
                  </span>
                )}
                <span className="min-w-0 flex-1">
                  {gast || !z.user_id ? <span className="block truncate text-sm text-slate-100">{z.name ?? "—"}</span>
                    : <span className="pf-name block truncate text-sm text-slate-100">{z.name ?? "—"}</span>}
                  {((z as any).heimat || (z as any).anbieter) && <span className="block truncate text-[11px] text-slate-400"><Heimat h={(z as any).heimat} className="" nach={(z as any).anbieter ? " · " : ""} />{(z as any).anbieter ? `über ${(z as any).anbieter}` : ""}</span>}
                  {z.sportarten && <span className="mt-0.5 block"><SportAbzeichen sportarten={z.sportarten} klein /></span>}
                  {/* Offene Meldung, noch nicht entschieden: zaehlt, aber mit Vermerk direkt an der Zeile (Jan, 08.11.2026). */}
                  {z.strittig && (
                    <span className="block text-[11px] font-medium text-amber-700 dark:text-amber-300" title={t("team.tafel.strittigTitel")}>
                      {t("team.tafel.strittig")}
                    </span>
                  )}
                  {!gast && z.started_at && (
                    <span className="block truncate text-xs text-slate-400">
                      {new Date(z.started_at).toLocaleDateString(uiLocale())}{z.spot ? ` · ${z.spot}` : ""}
                    </span>
                  )}
                </span>
                {/* „wird geprueft" auch an der eigenen Zeile (der Betroffene soll es sehen); die Fahne nur an fremden. */}
                {melden && z.session_id && z.run_idx != null && (
                  melden.gemeldet.some(([s, r]) => s === z.session_id && r === z.run_idx) ? (
                    <span className="relative z-10 shrink-0 rounded-md bg-amber-500/15 px-1.5 py-0.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                      {t("ref.wirdGeprueft")}</span>
                  ) : melden.erlaubt && z.user_id !== melden.ich && !melden.gesperrt.some(([s, r]) => s === z.session_id && r === z.run_idx) ? (
                    <button onClick={() => melden.onMelden(z)} title={t("ref.meldenTitel")} aria-label={t("ref.meldenTitel")}
                      className="relative z-10 shrink-0 rounded-md p-1 text-slate-500 hover:bg-amber-500/15 hover:text-amber-700 dark:hover:text-amber-300">
                      <FlagIcon className="h-3.5 w-3.5" />
                    </button>
                  ) : null
                )}
                <span className="shrink-0 text-sm font-semibold text-slate-100">{wert}</span>
              </li>
            );
          })}
        </ol>
      )}
      {tf.zeilen.some((z) => z.strittig) && (
        <p className="mt-2 text-xs text-amber-700 dark:text-amber-300">
          {t(tf.zeilen.filter((z) => z.strittig).length === 1 ? "team.tafel.strittigHinweis1" : "team.tafel.strittigHinweis",
            { n: String(tf.zeilen.filter((z) => z.strittig).length) })}
        </p>
      )}
    </Card>
  );
}

export default function Team() {
  const { slug = "" } = useParams();
  const { t } = useI18n();
  const nav = useNavigate();
  const gast = !getToken();
  const [tteil, setTteil] = useReiter("team", ["rekorde", "events", "logbuch", "mitglieder", "teilen", "einstellungen", "regeln"], "rekorde");
  const [kopf, setKopf] = useState<Kopf | null>(null);
  const [fehlt, setFehlt] = useState(false);
  const [period, setPeriod] = useState("30d");
  const [tafeln, setTafeln] = useState<TeamTafelMitZeilen[] | null>(null);
  const [mitglieder, setMitglieder] = useState<TeamMitglied[] | null>(null);
  const [dialog, setDialog] = useState(false);
  const [busy, setBusy] = useState(false);
  const [meldung, setMeldung] = useState<string | null>(null);
  const [stat, setStat] = useState<TeamStatistik | null>(null);
  const [logbuch, setLogbuch] = useState<TeamLogbuchEintrag[] | null>(null);
  const [bild, setBild] = useState<{ tf: TeamTafelMitZeilen; zeile: string } | null>(null);
  const [events, setEvents] = useState<TeamEvent[] | null>(null);
  // Primaeres Team auch auf der Teamseite (Jan, 11.11.2026: „ich klicke auf Test und will das dann als mein primaeres
  // festlegen"): Stand aus „Meine Teams" (wertbar/primaer kommen von dort).
  const [meine, setMeine] = useState<TeamKurz[] | null>(null);
  const meineLaden = () => api.teamsMine().then(setMeine).catch(() => setMeine(null));

  const laden = () => {
    if (gast) return;
    api.team(slug).then((d) => {
      if (d.slug && d.slug !== slug) { nav(`/teams/${d.slug}`, { replace: true }); return; }
      setKopf(d);
      if (d.darf_mitglieder) api.teamMitglieder(slug).then((m) => setMitglieder(m.mitglieder)).catch(() => setMitglieder(null));
    }).catch(() => setFehlt(true));
  };
  useEffect(laden, [slug]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!gast) meineLaden(); }, [slug, gast]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (gast) {
      api.teamOeffentlich(slug, period).then((d) => { setKopf(d); setTafeln(d.tafeln); setEvents(d.events ?? []); }).catch(() => setFehlt(true));
    } else if (kopf?.darf_bestenlisten) {
      api.teamBestenlisten(slug, period).then((d) => setTafeln(d.tafeln)).catch(() => setTafeln([]));
      api.teamStatistik(slug, period).then(setStat).catch(() => setStat(null));
    }
  }, [slug, period, gast, kopf?.darf_bestenlisten]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!gast && kopf?.darf_bestenlisten) {
      api.teamLogbuch(slug).then(setLogbuch).catch(() => setLogbuch(null));
      api.teamEvents(slug).then(setEvents).catch(() => setEvents(null));
    }
  }, [slug, gast, kopf?.darf_bestenlisten]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (fehlt) return <p className="text-sm text-slate-400">{t("team.nichtGefunden")}</p>;
  if (!kopf) return <p className="text-sm text-slate-400">{t("common.loading")}</p>;

  const freigabeNoetig = !kopf.automatisch_akzeptieren;
  // Teamleitung (Leitung + Moderation, wie bisher auf /verwalten): verwaltet direkt in den Reitern (Jan 01.12.2026)
  const verwalter = kopf.meine_rolle === "leiter" || kopf.meine_rolle === "moderator";
  const eventsNeu = () => api.teamEvents(slug).then(setEvents).catch(() => {});
  const beitreten = () => {
    setBusy(true);
    api.teamBeitreten(slug).then((r) => {
      setDialog(false);
      setMeldung(r.status === "aktiv" ? t("team.join.erfolg") : t("team.join.angefragt"));
      laden();
    }).catch((e) => setMeldung(t(`team.err.${fehlerCode(e)}`))).finally(() => setBusy(false));
  };
  // Oben: kommende, laufende und bis eine Woche nach dem Ende auch beendete Events; aeltere unten kompakt
  // (Jan, 01.11.2026). Reihenfolge oben: laeuft, kommend (naechstes zuerst), dann die gerade vorbei sind.
  const RANG = { laeuft: 0, kommend: 1, auswertung: 2, beendet: 3 } as const;
  const grenze = Date.now() - 7 * 24 * 3600 * 1000;
  const eventsOben = (events ?? []).filter((e) => e.status !== "beendet" || new Date(e.ende).getTime() > grenze)
    .sort((a, b) => RANG[a.status] - RANG[b.status] || (a.status === "kommend" ? a.start.localeCompare(b.start) : b.ende.localeCompare(a.ende)));
  const eventsUnten = (events ?? []).filter((e) => !eventsOben.includes(e)).sort((a, b) => b.ende.localeCompare(a.ende));
  const austreten = () => {
    if (!window.confirm(kopf.mein_status === "angefragt" ? t("team.zurueckziehenFrage") : t("team.austretenFrage", { name: kopf.name }))) return;
    api.teamAustreten(slug).then(() => { setMitglieder(null); setTafeln(null); laden(); })
      .catch((e) => setMeldung(t(`team.err.${fehlerCode(e)}`)));
  };

  return (
    <div className="team-farbe w-full" style={teamFarbStil(kopf.farbe)}>
      {kopf.banner_url && <TeamBanner url={kopf.banner_url} fokus={kopf.banner_fokus} className="mb-4" />}
      {/* Kopf als Raster: Wappen links ueber alle Zeilen; Name + Zahnrad oben; darunter Mitglieder · oeffentlich ·
          Sportarten, und der Team-Chat rechtsbuendig in derselben Spalte wie das Zahnrad (Jan, 01.11.2026). */}
      <div className="team-rand mb-4 grid grid-cols-[auto_auto_minmax(0,1fr)_auto] items-start gap-x-4 gap-y-1 border-b-2 pb-4">
        <div className="row-span-3 self-center"><ZurueckPfeil fallback="/teams" /></div>
        <div className="row-span-3"><TeamWappen name={kopf.name} logo={kopf.logo_url} farbe={kopf.farbe} size={64} /></div>
        <h2 className="team-akzent flex flex-wrap items-center gap-x-2 text-2xl font-bold leading-tight">{kopf.name}<TeamHerkunft land={kopf.land} gross /></h2>
        <div />
        <div className="col-span-2 flex flex-wrap items-center gap-x-3 gap-y-2">
          {(() => {
            const ich = meine?.find((m) => m.slug === kopf.slug);
            return ich && kopf.mein_status === "aktiv"
              ? <TeamPrimaer m={ich} mehrere={(meine ?? []).filter((m) => m.waehlbar ?? m.wertbar).length > 1} onGeaendert={meineLaden} />
              : null;
          })()}
          <p className="text-sm text-slate-400">
            {t(kopf.mitglieder_anzahl === 1 ? "team.mitgliederAnzahl1" : "team.mitgliederAnzahl", { n: String(kopf.mitglieder_anzahl) })}
            {kopf.bestenlisten_oeffentlich && <> · {t("team.oeffentlichBadge")}</>}
            {!!kopf.sportarten?.length && <> · {sportartenText(kopf.sportarten, t)}</>}
          </p>
          {/* Offene Anfragen fuer Leitung/Moderatoren, anklickbar zur Verwaltung (Jan, 01.11.2026). */}
          {!!kopf.anfragen_offen && (
            <button onClick={() => setTteil("mitglieder")}
              className="ml-auto inline-flex items-center rounded-xl bg-brand-500 px-3 py-1 text-sm font-semibold text-slate-950 hover:bg-brand-400">
              {t(kopf.anfragen_offen === 1 ? "team.anfragenEins" : "team.anfragenViele", { n: String(kopf.anfragen_offen) })}
            </button>
          )}
          {kopf.chat_scope && (
            <button onClick={() => openChatOverlay(kopf.chat_scope as string, t("team.chatTitel", { name: kopf.name }))}
              className={`${kopf.anfragen_offen ? "" : "ml-auto "}inline-flex items-center gap-1.5 rounded-xl border border-slate-700 px-3 py-1 text-sm text-slate-200 hover:bg-slate-800`}>
              <ChatBubbleIcon className="team-akzent h-4 w-4" /> {t("team.chat")}
            </button>
          )}
        </div>
        {kopf.beschreibung && <p className="col-span-2 mt-1 whitespace-pre-line text-sm text-slate-300">{kopf.beschreibung}</p>}
      </div>

      {(kopf.meine_rolle === "leiter" || kopf.meine_rolle === "moderator") && <EventEinladungen slug={kopf.slug} onGeaendert={() => { laden(); api.teamEvents(slug).then(setEvents).catch(() => {}); }} />}

      {/* Reiter wie ueberall (Jan, 02.11.2026): Rekorde | Events | Logbuch | Mitglieder | Teilen, direkt unter dem Trennstrich
          des Kopfs. Austreten und Regeln bleiben darunter fuer alle Reiter sichtbar. */}
      <Reiterleiste reiter={[
        // Reihenfolge (Jan 01.12.2026): Rekorde, Mitglieder, Events, Einstellungen, Teilen, Regeln, Logbuch.
        // Teilen mit QR-Code fuer jedes Mitglied, darunter die Einladungslinks der Teamleitung; Einstellungen nur Leitung;
        // Regeln brauchen Gaeste nicht (01.11.2026).
        { id: "rekorde", label: t("side.records") },
        ...(mitglieder || verwalter ? [{ id: "mitglieder", label: t("team.mitglieder") }] : []),
        { id: "events", label: t("tab.events") },
        ...(kopf.meine_rolle === "leiter" ? [{ id: "einstellungen", label: t("nav.settings") }] : []),
        ...(kopf.mein_status === "aktiv" ? [{ id: "teilen", label: t("team.teilen") }] : []),
        ...(!gast ? [{ id: "regeln", label: t("tab.rules") }] : []),
        { id: "logbuch", label: t("tab.logbook") },
      ]} aktiv={tteil} onWahl={setTteil} />
      {tteil === "regeln" && !gast && <TeamRegeln eingebettet />}

      {meldung && <p className="mb-3 rounded-xl border border-slate-700 bg-slate-900/60 p-3 text-sm text-slate-200">{meldung}</p>}

      {/* Fremde sehen die Teamadresse nur kompakt neben „Beitreten“, wenn das Team oeffentlich UND freigegeben ist;
          Mitglieder sehen sie immer, als Karte weiter unten (Jan, 01.11.2026). */}
      {!gast && kopf.mein_status !== "aktiv" && ((!kopf.mein_status && kopf.anmeldungen_zulassen) || kopf.bestenlisten_oeffentlich) && (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          {!kopf.mein_status && kopf.anmeldungen_zulassen && (
            <button onClick={() => setDialog(true)} className="team-knopf shrink-0 rounded-xl px-4 py-2 font-semibold">
              {t("team.join.knopf")}
            </button>
          )}
          {kopf.bestenlisten_oeffentlich && <TeamAdresse kopf={kopf} t={t} kompakt />}
        </div>
      )}
      {/* Federation: Team im Netz — Hinweis bzw. einmalige Bestaetigung fuer Mitglieder */}
      {kopf.mein_status === "aktiv" && <FedTeamNetzHinweis slug={kopf.slug} />}
      {kopf.mein_status === "angefragt" && (
        <p className="mb-4 text-sm text-slate-300">{t("team.join.wartet")}{" "}
          <button onClick={austreten} className="underline hover:text-slate-100">{t("team.zurueckziehen")}</button>
        </p>
      )}


      {tteil === "events" && verwalter && <div className="mb-4"><TeamEinstellungen teil="events" onGeaendert={eventsNeu} /></div>}
      {tteil === "events" && eventsOben.length === 0 && eventsUnten.length === 0 && (
        <p className="text-sm text-slate-400">{t("team.event.nochKeine")}</p>
      )}
      {tteil === "events" && eventsOben.length > 0 && (
        <div className="mb-5 grid grid-cols-1 gap-3 lg:grid-cols-2">
          {eventsOben.map((e) => (
            // Ein Klick oeffnet das Event mit allen Bestenlisten (Jan, 01.11.2026).
            <TeamEventKachel key={e.id} e={e} kopf={kopf} />
          ))}
        </div>
      )}

      {tteil === "rekorde" && (gast || kopf.darf_bestenlisten) && (
        <>
          <div className="mb-3 flex flex-wrap gap-2">
            {ZEITRAEUME.map(([k, lk]) => (
              <button key={k} onClick={() => setPeriod(k)}
                className={`rounded-full px-3 py-1 text-sm ${period === k ? "team-knopf font-semibold" : "border border-slate-700 text-slate-300 hover:bg-slate-800"}`}>
                {periodeText(k, t, lk)}
              </button>
            ))}
          </div>
          {stat && <Statistik s={stat} t={t} />}
          {!tafeln ? <p className="text-sm text-slate-400">{t("common.loading")}</p> : tafeln.length === 0
            ? <p className="text-sm text-slate-400">{t("team.keineTafeln")}</p>
            : <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">{tafeln.map((tf) => (
                <Tafel key={tf.id ?? tf.kennzahl} tf={tf} gast={gast} t={t} sportZeigen={new Set(tafeln.map((x) => x.sportart)).size > 1} zurueck={{ zurueck: `/teams/${kopf.slug}`, zurueckText: kopf.name }} onBild={gast ? undefined : () => setBild({ tf, zeile: periodeText(period, t) })} />
              ))}</div>}
        </>
      )}
      {tteil !== "events" && !gast && !kopf.darf_bestenlisten && kopf.mein_status !== "angefragt" && (
        <p className="text-sm text-slate-400">{t("team.nurFuerMitglieder")}</p>
      )}

      {tteil === "mitglieder" && verwalter && <TeamEinstellungen teil="mitglieder" onGeaendert={laden} />}
      {tteil === "einstellungen" && kopf.meine_rolle === "leiter" && <TeamEinstellungen teil="einstellungen" onGeaendert={laden} />}
      {tteil === "mitglieder" && !verwalter && mitglieder && (
        <Card className="p-4">
          <h3 className="mb-2 font-semibold text-slate-100">{t("team.mitglieder")}</h3>
          <div className="flex flex-wrap gap-3">
            {mitglieder.map((m) => (
              <Link key={m.user_id} to={`/foiler/${m.user_id}`} className="flex items-center gap-2 text-sm text-slate-200 hover:text-brand-400">
                <Avatar name={m.name} url={m.avatar_url} seed={m.user_id} size={28} link={false} />
                <span>{m.name}</span>
                {m.rolle !== "mitglied" && <span className="team-akzent text-xs">{t(`team.rolle.${m.rolle}`)}</span>}
              </Link>
            ))}
          </div>
        </Card>
      )}

      {/* Reihenfolge unten (Jan, 01.11.2026): Teamadresse vorletzt, Logbuch ganz unten. */}
      {tteil === "events" && eventsUnten.length > 0 && <VergangeneEvents events={eventsUnten} kopf={kopf} t={t} />}
      {tteil === "logbuch" && (gast || kopf.darf_bestenlisten) && logbuch && <Logbuch eintraege={logbuch} t={t} zurueck={{ zurueck: `/teams/${kopf.slug}`, zurueckText: kopf.name }} />}
      {tteil === "teilen" && kopf.mein_status === "aktiv" && <>
        <TeamAdresse kopf={kopf} t={t} />
        <Card className="mb-4 p-4">
          <TeamQr url={`${window.location.origin}/teams/${kopf.slug}`} dateiname={kopf.slug} />
        </Card>
        {/* Einladungslinks der Teamleitung darunter (Jan 01.12.2026: „die invite links koennen mit in das shared-tab unten drunter") */}
        {verwalter && <TeamEinstellungen teil="einladungen" />}
      </>}

      {kopf.mein_status === "aktiv" && kopf.meine_rolle !== "leiter" && (
        <button onClick={austreten} className="mt-6 text-sm text-slate-400 underline hover:text-slate-200">{t("team.austreten")}</button>
      )}

      {gast && (
        <p className="mt-6 text-sm text-slate-400">{t("team.gastHinweis")}</p>
      )}
      {/* „Auch nur GPS" einmal unten statt an jeder Bestenliste (Jan, 01.11.2026). */}
      {tteil === "rekorde" && tafeln && tafeln.some((tf) => !tf.accel_only) && (
        <p className="mt-6 text-sm text-slate-400">
          {t(tafeln.every((tf) => !tf.accel_only) ? "team.tafel.gpsAlle" : "team.tafel.gpsEinige")}
        </p>
      )}
      {/* Gaeste brauchen die ganze Regelseite nicht (Jan, 01.11.2026); die Event-Seite hat ihre eigene Regel-Box. */}

      {bild && (
        <TeamTafelBild team={kopf} tafel={bild.tf} onClose={() => setBild(null)} zeitraum={bild.zeile} />
      )}

      {dialog && (
        <BeitrittDialog name={kopf.name} slug={kopf.slug} oeffentlich={!!kopf.oeffentlich} freigabeNoetig={freigabeNoetig}
          busy={busy} onJa={beitreten} onNein={() => setDialog(false)} />
      )}
    </div>
  );
}
