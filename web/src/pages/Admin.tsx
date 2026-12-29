import { uiLocale } from "../lib/time";
import FedVorschlagAnnehmen from "../federation/FedVorschlagAnnehmen";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { SupporterBadge } from "../components/SupporterBadge";
import { Link, useSearchParams } from "react-router-dom";
import { api, SystemHealth, SystemVerlauf, AdminSession, AdminUser, AdminOverview, AdminAuditEntry, AdminFeedback, OverallStats, ChatMsg, UserFilter, UserSort, AdminUserActivity, StatKey, NewsBanner, AdminBlock, AdminStatsSeries, AdminPending, AdminUserSport, AdminSocialChannel, AdminSocialItem, AdminStatsBucket, AdminBewertung, BewertungStatus, AdminTeamFreigabe, AdminEventVorschlag, AdminMediaReport, AdminMediaPending, AdminMedium, AdminAbstuerze } from "../lib/api";
import AdminPerformance from "../components/AdminPerformance";
import TeamWappen from "../components/TeamWappen";
import { teamFarbStil } from "../lib/teamFarben";
import { Card, Spinner, ErrorBox, Avatar, NewBadge } from "../components/ui";
import { FlagIcon, FakeIcon, HeartIcon, CameraIcon, LocationIcon, StarIcon } from "../components/Icons";
import { TimeChart } from "../components/TimeChart";
import { useT, useNumberFormat, LANGS } from "../i18n";
import { DATA_QUALITY, SPORTS, sortiereSports } from "../lib/sportClass";
import { demoGewuenscht, demoSetzen, demoAnzahl, demoBeobachten } from "../lib/demoNames";
import { maxVon } from "../lib/minmax";
import { ytId } from "../components/VideoModal";

type Tab = "overview" | "classify" | "sportregel" | "flagged" | "fake" | "suspect" | "sessions" | "deleted" | "users" | "photos" | "chat" | "spots" | "teams" | "audit" | "feedback" | "bewertungen" | "supporter" | "news" | "promo" | "performance" | "blocks" | "social" | "system" | "abstuerze";
const TABS: [Tab, string][] = [
  ["overview", "adm.tab.overview"],
  ["classify", "adm.tab.classify"],
  ["sportregel", "adm.tab.sportregel"],
  ["flagged", "adm.tab.flagged"],
  ["fake", "adm.tab.fake"],
  ["suspect", "adm.tab.suspect"],
  ["performance", "adm.tab.performance"],
  ["users", "adm.tab.users"],
  ["photos", "adm.tab.photos"],
  ["chat", "adm.tab.chat"],
  ["spots", "adm.tab.spots"],
  ["teams", "adm.tab.teams"],
  ["sessions", "adm.tab.sessions"],
  ["deleted", "adm.tab.deleted"],
  ["feedback", "adm.tab.feedback"],
  ["bewertungen", "adm.tab.bewertungen"],
  ["supporter", "adm.tab.supporter"],
  ["news", "adm.tab.news"],
  ["promo", "adm.tab.promo"],
  ["social", "adm.tab.social"],
  ["blocks", "adm.tab.blocks"],
  ["audit", "adm.tab.audit"],
  ["system", "adm.tab.system"],
  ["abstuerze", "adm.tab.abstuerze"],
];

export default function Admin() {
  const t = useT();
  const [sp, setSp] = useSearchParams();
  const tab = (TABS.find(([k]) => k === sp.get("tab"))?.[0] ?? "overview") as Tab;
  const setTab = (tb: Tab) => setSp(new URLSearchParams({ tab: tb }));  // frischer Tab (Suche/Filter weg)
  // Offene Moderationszahlen für Tab-Badges (leichtes /admin/pending).
  const [pending, setPending] = useState<AdminPending | null>(null);
  useEffect(() => { api.adminPending().then(setPending).catch(() => {}); }, []);
  // Alle Reiter, in denen wirklich etwas zu ENTSCHEIDEN ist, tragen ihre Zahl im Menue —
  // ohne dass man sie aufmachen muss (Jan, 18.09.2026). Bewusst OHNE Zahl bleiben:
  // „classify" (needs_classification ist KEINE Warteschlange, die Nutzer ordnen selbst zu),
  // „photos" (`blocked` ist das Ergebnis einer Entscheidung, keine offene Aufgabe) und alles
  // rein Beobachtende (Nutzer, Sessions, geloescht, News, Sperren, Protokoll, System).
  const badge: Partial<Record<Tab, number>> = {
    flagged: pending?.flagged ?? 0, fake: pending?.fake ?? 0,
    // „suspect" ohne Zahl seit 12.10.2026 (Jan): Reiter bleibt, ist aber keine offene Aufgabe mehr
    // (Gate schuetzt die Statistik, Sportart klaert der Knopf beim Besitzer). S. admin.py pending.
    chat: pending?.chat ?? 0,
    social: pending?.social ?? 0, feedback: pending?.feedback ?? 0,
    spots: pending?.spots ?? 0,
    teams: pending?.teams ?? 0,
    // Seit 12.11.2026 doch: Fotos zaehlt den Warteraum neuer Konten + offene Medien-Meldungen (nicht `blocked`).
    photos: pending?.photos ?? 0, bewertungen: pending?.bewertungen ?? 0,
    users: pending?.users ?? 0,   // als NEU markierte Konten (< 24 h), Jan 12.11.2026
  };
  return (
    <div>
      <nav className="mb-5 flex flex-wrap gap-0.5 rounded-xl border border-slate-800 bg-slate-900/60 p-1">
        {TABS.map(([k, labelKey]) => {
          const n = badge[k] ?? 0;
          const active = tab === k;
          return (
          <button
            key={k}
            onClick={() => setTab(k)}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs transition-colors ${active ? "bg-brand-500 font-semibold text-slate-950" : "text-slate-300 hover:bg-slate-800 hover:text-slate-100"}`}
          >
            {t(labelKey)}
            {n > 0 && (
              <span className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold leading-none tabular-nums ${active ? "bg-slate-950/25 text-slate-950" : "bg-amber-500 text-slate-950"}`}>{n}</span>
            )}
          </button>
          );
        })}
      </nav>
      <DemoModusZeile />
      {tab === "overview" && <OverviewTab />}
      {tab === "classify" && <><ClassifyTab /><FlagsTab /><UserSportTab /></>}
      {tab === "sportregel" && <SportregelTab />}
      {tab === "flagged" && <SessionsTab scope="flagged" />}
      {tab === "fake" && <SessionsTab scope="fake" />}
      {tab === "suspect" && <SessionsTab scope="suspect" />}
      {tab === "performance" && <AdminPerformance />}
      {tab === "sessions" && <SessionsTab scope="all" />}
      {tab === "deleted" && <SessionsTab scope="deleted" />}
      {tab === "users" && <UsersTab />}
      {tab === "photos" && <PhotosTab />}
      {tab === "chat" && <ChatModTab />}
      {tab === "spots" && <SpotsTab />}
      {tab === "teams" && <TeamsFreigabeTab />}
      {tab === "feedback" && <FeedbackTab />}
      {tab === "bewertungen" && <BewertungenTab />}
      {tab === "supporter" && <SupporterTab />}
      {tab === "news" && <NewsTab />}
      {tab === "promo" && <PromoTab />}
      {tab === "system" && <SystemTab />}
      {tab === "social" && <SocialTab />}
      {tab === "blocks" && <BlocksTab />}
      {tab === "audit" && <AuditTab />}
      {tab === "abstuerze" && <AbstuerzeTab />}
    </div>
  );
}

// Teams: Freigabe des Auftritts nach aussen (31.10.2026, docs/TEAMS.md). Intern duerfen Teams alles;
// geprueft werden nur Name, Adresse, Beschreibung, Wappen, Teambild und Farbe, so wie sie oeffentlich erscheinen.
// Das Teambild hier GANZ (nicht im Ausschnitt): der Fokus ist frei waehlbar, also muss das ganze Bild passen.
// Links die bisher freigegebene Fassung (falls es eine gibt), rechts die neue. Wie die Demo-Zeile ohne
// Uebersetzung der Inhalte — nur Jan und Admins sehen das.
// Als globales Event vorgeschlagen (16.11.2026): ansehen (Link zur Eventseite), annehmen oder mit Grund ablehnen.
// Annehmen macht das Event global; es bleibt beim Team („promoted by"), Titel/Zeitraum/Wertung danach nur noch hier/Admin.
function EventVorschlaegeAdmin() {
  const t = useT();
  const [rows, setRows] = useState<AdminEventVorschlag[] | null>(null);
  const [notiz, setNotiz] = useState<Record<number, string>>({});
  const laden = () => api.adminEventVorschlaege().then(setRows).catch(() => setRows([]));
  useEffect(() => { laden(); }, []);
  if (!rows?.length) return null;
  return (
    <div className="mb-6 space-y-3">
      <h3 className="text-lg font-bold text-slate-100">{t("adm.x.globalVorgeschlagen")}</h3>
      {rows.map((r) => (
        <Card key={r.id} className="p-4">
          <div className="mb-2 flex items-center gap-3">
            <TeamWappen name={r.team.name} logo={r.team.logo_url} farbe={r.team.farbe} size={40} />
            <div className="min-w-0 flex-1">
              <Link to={`/teams/${r.team.slug}/events/${r.id}`} className="font-semibold text-brand-700 underline dark:text-brand-300">{r.titel}</Link>
              <p className="text-xs text-slate-400">
                {r.team.name} · {new Date(r.start).toLocaleString(uiLocale())} – {new Date(r.ende).toLocaleString(uiLocale())}
                {r.von && <> · {t("adm.x.vorgeschlagenVon")} <Link to={`/foiler/${r.von.user_id}`} className="underline">{r.von.name ?? r.von.user_id}</Link></>}
              </p>
            </div>
          </div>
          <p className="mb-2 text-sm text-slate-300">
            Kennzahlen: {r.kennzahlen.join(", ") || "—"}{r.summen.length ? ` · Summen: ${r.summen.join(", ")}` : ""}
            {r.sportarten.length ? ` · ${r.sportarten.join(", ")}` : ""}{r.spots.length ? ` · Spots: ${r.spots.map((s) => s.name).join(", ")}` : ""}
          </p>
          {r.beschreibung && <p className="mb-2 whitespace-pre-line text-sm text-slate-400">{r.beschreibung}</p>}
          <input value={notiz[r.id] ?? ""} onChange={(e) => setNotiz({ ...notiz, [r.id]: e.target.value })}
            placeholder={t("adm.x.notizTeam")}
            className="mb-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100" />
          <div className="flex gap-2">
            {/* Federation (27.11.2026): ein Klick = federationsweit annehmen, zweiter Knopf = nur dieser Knoten */}
            <FedVorschlagAnnehmen onAnnehmen={(fedWeit) => api.adminEventVorschlagEntscheiden(r.id, true, notiz[r.id], fedWeit).then(laden)} />
            <button disabled={!(notiz[r.id] ?? "").trim()} onClick={() => api.adminEventVorschlagEntscheiden(r.id, false, notiz[r.id]).then(laden)}
              className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-40">{t("adm.x.ablehnen")}</button>
          </div>
        </Card>
      ))}
    </div>
  );
}

function TeamsFreigabeTab() {
  return <><EventVorschlaegeAdmin /><TeamsFreigabeListe /></>;
}

function TeamsFreigabeListe() {
  const t = useT();
  const [rows, setRows] = useState<AdminTeamFreigabe[] | null>(null);
  const [notiz, setNotiz] = useState<Record<number, string>>({});
  const laden = () => api.adminTeams().then(setRows).catch(() => setRows([]));
  useEffect(() => { laden(); }, []);
  if (!rows) return <p className="text-sm text-slate-400">…</p>;
  if (!rows.length) return <p className="text-sm text-slate-400">{t("adm.x.keineTeams")}</p>;
  const Fassung = ({ f, titel }: { f: AdminTeamFreigabe["neu"] | null; titel: string }) => (
    <div className="min-w-0 flex-1 rounded-xl border border-slate-800 p-3" style={teamFarbStil(f?.farbe)}>
      <p className="mb-2 text-xs uppercase tracking-wide text-slate-400">{titel}</p>
      {!f ? <p className="text-sm text-slate-400">{t("adm.x.nieFrei")}</p> : (
        <div className="team-farbe" style={teamFarbStil(f.farbe)}>
          {f.banner_url && <img src={f.banner_url} alt="" className="mb-2 w-full rounded-lg" />}
          <div className="mb-2 flex items-center gap-2">
            <TeamWappen name={f.name} logo={f.logo_url} farbe={f.farbe} size={48} />
            <div className="min-w-0">
              <p className="team-akzent truncate font-semibold">{f.name}</p>
              <p className="truncate text-xs text-slate-400">/teams/{f.slug} · {f.farbe}</p>
            </div>
          </div>
          <p className="whitespace-pre-line text-sm text-slate-300">{f.beschreibung || "—"}</p>
        </div>
      )}
    </div>
  );
  return (
    <div className="space-y-4">
      {rows.map((r) => (
        <Card key={r.id} className="p-4">
          <p className="mb-2 text-sm text-slate-300">
            Team #{r.id} · Leitung: {r.leiter ? <Link to={`/foiler/${r.leiter.user_id}`} className="underline">{r.leiter.name ?? r.leiter.user_id}</Link> : "—"}
            {r.oeffentlich && ` · ${t("adm.x.bestenlistenOeffentlich")}`}
          </p>
          <div className="mb-3 flex flex-col gap-3 sm:flex-row">
            <Fassung f={r.alt} titel="Bisher freigegeben" />
            <Fassung f={r.neu} titel="Neu" />
          </div>
          <input value={notiz[r.id] ?? ""} onChange={(e) => setNotiz({ ...notiz, [r.id]: e.target.value })}
            placeholder={t("adm.x.grundAblehnung")}
            className="mb-2 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100" />
          <div className="flex gap-2">
            <button onClick={() => api.adminTeamEntscheiden(r.id, true).then(laden)}
              className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400">{t("adm.x.freigeben")}</button>
            <button onClick={() => api.adminTeamEntscheiden(r.id, false, notiz[r.id]).then(laden)}
              className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:bg-slate-800">{t("adm.x.ablehnen")}</button>
          </div>
        </Card>
      ))}
    </div>
  );
}

// Demo-Modus fuer Screen-Recordings. Absichtlich OHNE Uebersetzung: die Admin-Ansicht wird nie
// oeffentlich gezeigt (Jan), 16 Sprachen fuer ein internes Werkzeug waeren verschwendete Muehe.
// Steht bewusst UEBER allen Tabs, damit man ihn im Eifer der Aufnahme nicht suchen muss.
function DemoModusZeile() {
  const [an, setAn] = useState(demoGewuenscht());
  const [n, setN] = useState(demoAnzahl());
  const [busy, setBusy] = useState(false);
  useEffect(() => demoBeobachten(() => setN(demoAnzahl())), []);
  async function um() {
    setBusy(true);
    try {
      await demoSetzen(!an);
      setAn(demoGewuenscht());
      setN(demoAnzahl());
    } finally { setBusy(false); }
  }
  return (
    <Card className={`mb-4 p-3 text-sm ${an ? "ring-2 ring-amber-500" : ""}`}>
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={um}
          disabled={busy}
          className={`rounded-lg px-3 py-1.5 font-semibold disabled:opacity-50 ${
            an ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}
        >
          {an ? "Demo-Modus AN" : "Demo-Modus aus"}
        </button>
        <span className="text-slate-300">
          Für Screen-Recordings: alle Nutzernamen werden durch „Rider N" ersetzt und zusätzlich
          verschwommen gezeichnet — Avatare ebenfalls.
        </span>
      </div>
      <p className="mt-2 text-slate-400">
        Ersetzt wird schon in der API-Antwort, der echte Name kommt also nirgends in die Seite —
        auch nicht mitten in einer Chat-Nachricht. Gilt nur für dich, nur in diesem Browser
        (localStorage), und der Admin-Bereich ist bewusst ausgenommen, weil man sonst nicht mehr
        moderieren könnte. Dazu zeigen Spot-Karte, Spot-Seiten und „gerade am Pumpen“ eine Wiederholung
        des bisher vollsten Moments (So 04.10.2026 ab 15:05, ~27 Spots), die ab dem Einschalten mitläuft.
        {an ? ` Aktiv, ${n} Namen erkannt.` : ""}
      </p>
      {an && (
        <p className="mt-1 font-semibold text-amber-400">
          Nicht vergessen, ihn nach der Aufnahme wieder auszuschalten.
        </p>
      )}
    </Card>
  );
}

function useInfinite<T>(fetchPage: (offset: number) => Promise<T[]>, deps: unknown[], page = 30) {
  const [items, setItems] = useState<T[]>([]);
  const [loading, setLoading] = useState(false);
  const offsetRef = useRef(0); const moreRef = useRef(true); const loadingRef = useRef(false);
  const sentinel = useRef<HTMLDivElement>(null);
  const load = (reset: boolean) => {
    if (loadingRef.current || (!reset && !moreRef.current)) return;
    loadingRef.current = true; setLoading(true);
    const off = reset ? 0 : offsetRef.current;
    fetchPage(off)
      .then((pg) => { offsetRef.current = off + pg.length; moreRef.current = pg.length === page; setItems((prev) => (reset ? pg : [...prev, ...pg])); })
      .catch(() => {})
      .finally(() => { loadingRef.current = false; setLoading(false); });
  };
  useEffect(() => { moreRef.current = true; load(true); }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const o = new IntersectionObserver((e) => { if (e[0].isIntersecting) load(false); }, { rootMargin: "300px" });
    if (sentinel.current) o.observe(sentinel.current);
    return () => o.disconnect();
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { items, setItems, loading, sentinel, PAGE: page };
}

function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = () => { setData(null); fn().then(setData).catch((e) => setError(String(e))); };
  useEffect(reload, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, setData, reload };
}

function fmtDate(s: string | null) {
  return s ? new Date(s).toLocaleDateString(uiLocale(), { day: "2-digit", month: "short", year: "2-digit" }) : "";
}

// ---------------------------------------------------------------- Overview ----
function OverviewTab() {
  const t = useT();
  const { data, error } = useAsync<AdminOverview>(() => api.adminOverview());
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  // Tab-Link (3. Feld) = anklickbare Moderations-Kachel; leuchtet, wenn > 0 offen.
  const cells: [string, number, Tab?][] = [
    ["adm.ov.flaggedOpen", data.flagged, "flagged"], ["adm.ov.fake", data.fake, "fake"], ["adm.ov.reported", data.reported],
    ["adm.ov.users", data.users], ["adm.ov.blocked", data.users_blocked], ["adm.ov.admins", data.admins],
    ["adm.ov.sessions", data.sessions], ["adm.ov.pumpfoil", data.pumpfoil], ["adm.ov.deleted", data.sessions_deleted],
    ["adm.ov.photos", data.photos], ["adm.ov.photosBlocked", data.photos_blocked], ["adm.ov.likes", data.likes],
  ];
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {cells.map(([labelKey, v, tab]) => {
          const attn = !!tab && v > 0;
          const inner = (
            <>
              <div className={`text-2xl font-bold tabular-nums ${attn ? "text-amber-400" : "text-brand-400"}`}>{v}</div>
              <div className="text-[11px] uppercase tracking-wide text-slate-300">{t(labelKey)}</div>
            </>
          );
          return tab ? (
            <Link key={labelKey} to={`/admin?tab=${tab}`}
              className={`block rounded-xl p-3 transition-colors ${attn ? "border border-amber-500/60 bg-amber-500/10 hover:bg-amber-500/20" : "border border-slate-800 bg-slate-900/60 hover:border-slate-600"}`}>
              {inner}
            </Link>
          ) : (
            <Card key={labelKey} className="p-3">{inner}</Card>
          );
        })}
      </div>
      <StatsSection />
    </div>
  );
}

// ============================ Verlaufsgrafiken im Admin ============================
//
// ZWEI SCHALTER, klar getrennt (Neubau 13.09.2026 auf Jans Befund: „irgendwie bringen wir hier
// fenster-groesse und anzeige-zeitraum durcheinander"):
//
//   1. ZEITRAUM  — welcher Ausschnitt der x-Achse zu sehen ist (10 Tage / 30 Tage / 1 Jahr).
//   2. FENSTER   — worueber ein einzelner Punkt aufsummiert ist (24 h … 1 Jahr, oder „Gesamt"
//                  als mitlaufende Gesamtsumme seit Beginn).
//
// Der Trick, der die beiden entkoppelt: das FENSTER wird immer ueber die GANZE Historie gerechnet
// und erst DANACH auf den Zeitraum beschnitten. Damit ist jede Kombination sinnvoll — auch „10
// Tage zeigen, ueber 30 Tage summiert". Vorher hing beides an einem Knopf und an drei
// verschiedenen Stellen: die Nutzerkurven waren fest kumuliert (ausser bei „heute", das
// heimlich auf Tageswerte umschaltete), die Plattformkurven hatten einen eigenen
// Glaettungsregler, und „Wer schaut herein" hatte gar keinen und lief immer ueber alles. Drei
// Kacheln nebeneinander zeigten also drei verschiedene Rechnungen auf drei verschiedenen Achsen.
//
// Warum Summe und nicht Mittelwert: „kumuliert" ist die Frage, die man an diese Zahlen stellt
// („wie viele in den letzten 3 Tagen"). Die Form der Kurve ist dieselbe wie beim gleitenden
// Mittel — es aendert sich nur der Maßstab —, ein Einbruch bleibt also genauso sichtbar, wie es
// fuer die Plattform-Kacheln gedacht war.
const STATS_METRICS: [keyof AdminStatsSeries["totals"], string, string][] = [
  ["new_users", "adm.stats.newUsers", "#22d3ee"],
  ["active_users", "adm.stats.activeUsers", "#a3e635"],
  ["sessions", "adm.stats.sessions", "#f59e0b"],
  // Zweite Kurve, bewusst neben der ersten (Jan, 08.09.2026: „vielleicht sind beide Kurven
  // interessant"): `sessions` = an dem Tag GEFAHREN, `imported` = an dem Tag ueber eine
  // Kontoverknuepfung (Suunto/Polar/COROS) ANGEKOMMEN, ohne Aufnahme durch unsere Apps.
  // Die beiden laufen normalerweise fast deckungsgleich; auseinander laufen sie genau dann, wenn
  // eine Kontoverknuepfung Historie nachholt — am 07.09. waren das 1049 alte Suunto-Fahrten aus
  // 2021 bis 2026 an einem Tag.
  ["imported", "adm.stats.imported", "#38bdf8"],
  ["photos", "adm.stats.photos", "#c084fc"],
  ["likes", "adm.stats.likes", "#fb7185"],
  // Jan, 22.11.2026: Kommentare unter Sessions und alle Chatnachrichten (DM, global, Spot, Team, Session).
  ["comments", "adm.stats.comments", "#facc15"],
  ["chat", "adm.stats.chat", "#2dd4bf"],
];

// Je Plattform: wie viele NUTZER haben etwas uebertragen.
//
// Zweck ist das Erkennen von EINBRUECHEN (Jan, 11.09.2026: „kann an allem moeglichen liegen,
// marketing, bugs, problemen, konkurrenz").
//
// Nutzer und nicht Sessions: wer ein Konto neu verknuepft, holt seine ganze Historie auf einmal
// nach (am 07.09. 1049 alte Suunto-Fahrten an EINEM Tag). Als Sessionzahl ist das ein Ausreisser,
// der die Kurve unlesbar macht; als Nutzerzahl eine 1. Derselbe Nutzer an zwei Tagen zaehlt
// zweimal — gemessen wird Aktivitaet, nicht Reichweite.
const PLATTFORM_METRICS: [keyof AdminStatsSeries["totals"], string, string][] = [
  ["p_garmin", "Garmin", "#22d3ee"],
  ["p_apple", "Apple Watch", "#a3a3a3"],
  ["p_wear", "Wear OS", "#4ade80"],
  ["p_zepp", "Amazfit", "#fbbf24"],
  ["p_huawei", "Huawei", "#e11d48"],
  ["p_phone_android", "Handy Android", "#c084fc"],
  ["p_phone_ios", "Handy iPhone", "#f472b6"],
  // Kontoverknuepfungen und Datei-Uploads einzeln: „Konto-Import" als eine Kurve verbarg, ob
  // Suunto, Polar oder COROS einbricht — und das sind drei verschiedene Anbindungen mit drei
  // verschiedenen Ausfallgruenden. „Datei" fasst FIT und TCX/GPX zusammen, fuer den Blick von
  // aussen ist beides dasselbe.
  ["p_suunto", "Suunto", "#f97316"],
  ["p_polar", "Polar", "#ef4444"],
  ["p_coros", "COROS", "#14b8a6"],
  // Garmin Connect (Push, seit 05.11.2026): nur Fahrten, die als eigene Garmin-Session ankamen — Dateien, die an einer
  // Aufnahme unserer Garmin-App haengen oder sie ersetzen, zaehlen dort unter „Garmin" (Geraet wandert mit).
  ["p_garmin_connect", "Garmin Connect", "#0ea5e9"],
  ["p_datei", "Datei-Upload (FIT/GPX/TCX)", "#38bdf8"],
];

// Die Clients, ueber die jemand hereinschaut — reine ZUGRIFFSFRAGE, ohne Aufnahmen. „unbekannt"
// steht bewusst dabei: das sind App-Fassungen, die die Kennung `X-Pumpfoil-Client` noch nicht
// schicken. Ohne die Kachel verschwaende ein Teil der Nutzer stillschweigend aus dem Bild.
const CLIENT_METRICS: [keyof AdminStatsSeries["totals"], string, string][] = [
  ["c_web", "PWA (Website)", "#22d3ee"],
  ["c_android", "Android-App", "#4ade80"],
  ["c_ios", "iPhone-App", "#a78bfa"],
  ["c_unbekannt", "ohne Kennung", "#94a3b8"],
];

// Seitenaufrufe der oeffentlichen Website. Zwei Reihen, damit die Stoergroesse SICHTBAR ist
// statt in der Zahl zu stecken: „bot" sind die, die sich per User-Agent als Crawler ausweisen.
const HIT_METRICS: [keyof AdminStatsSeries["totals"], string, string][] = [
  ["h_web", "Seitenaufrufe", "#f59e0b"],
  ["h_bot", "davon erkannte Bots", "#94a3b8"],
];

// KI-Zugang (MCP), ab 25.09.2026. Zwei Zahlen, und mehr gibt die Quelle auch nicht her: ein
// Zaehler je Tag, Nutzer und Werkzeug. „Nutzer" ist im FENSTER die Zahl verschiedener Personen,
// nicht die Summe der Tageswerte — wer an drei Tagen fragt, ist eine Person.
/** Welche Werkzeuge im gewaehlten Fenster wirklich gerufen wurden. Sagt, was ein Agent braucht —
 *  und was wir gebaut haben, ohne dass es jemand benutzt. */
function McpWerkzeuge({ daten }: { daten?: Record<string, number> }) {
  const zeilen = Object.entries(daten ?? {}).sort((a, b) => b[1] - a[1]);
  if (!zeilen.length) return null;
  return (
    <div className="mt-2 overflow-x-auto rounded-xl border border-slate-800">
      <table className="w-full min-w-[280px] text-sm">
        <tbody>
          {zeilen.map(([name, n]) => (
            <tr key={name} className="border-t border-slate-800 first:border-t-0">
              <td className="px-3 py-1.5 font-mono text-slate-300">{name}</td>
              <td className="px-3 py-1.5 text-right tabular-nums text-brand-400">{n}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const MCP_METRICS: [keyof AdminStatsSeries["totals"], string, string][] = [
  ["mcp_users", "Nutzer mit KI-Zugang", "#22d3ee"],
  ["mcp_calls", "Abfragen", "#a78bfa"],
];

const DAY_MS = 86400000;

/** Anzeigezeitraum: was auf der x-Achse zu sehen ist. */
const ZEITRAUM: [number, string][] = [
  [10, "10 Tage"], [30, "30 Tage"], [90, "3 Monate"], [180, "6 Monate"], [365, "1 Jahr"],
];

/** Fensterlaenge: worueber ein einzelner Punkt summiert wird. `Infinity` = seit Beginn. */
const FENSTER: number[] = [1, 3, 10, 30, 365, Infinity];

function fensterLabel(n: number): string {
  if (n === 1) return "24 h";
  if (n === 365) return "1 Jahr";
  return n === Infinity ? "Gesamt" : `${n} Tage`;
}

/** Beschriftung neben der Kopfzahl — sagt, WORUEBER die Zahl geht. */
function fensterZusatz(n: number): string {
  if (n === 1) return "heute";
  return n === Infinity ? "gesamt" : `letzte ${fensterLabel(n)}`;
}

/** Lueckenlose Tagesachse ueber die ganze Historie, als Datums-ZEICHENKETTEN ("2026-09-13").
 *
 *  Lueckenlos ist Pflicht: der Server liefert nur Tage MIT Werten. Ohne die stillen Tage als 0
 *  zeigte eine verstummte Plattform eine flache Linie statt eines Abfalls auf null — genau das,
 *  was hier auffallen soll.
 *
 *  ZEICHENKETTEN UND UTC-SCHRITTE, NICHT `+ 86400000` AUF EINEM LOKALEN ZEITSTEMPEL. Genau das
 *  stand hier am 13.09.2026 fuer ein paar Minuten und liess ALLE Grafiken ausser „Nutzung" auf
 *  null stehen (Jans Befund). Grund: die Reihe beginnt am 26.12.2018, also in der Winterzeit.
 *  Wer von dort in exakten 24-Stunden-Schritten weitergeht, landet nach der naechsten
 *  Zeitumstellung auf 01:00 Uhr statt Mitternacht — und der Abgleich mit den Tageswerten, die an
 *  Mitternacht haengen, findet dann nichts mehr. Gemessen: gesucht war 2026-09-11T22:00Z, der
 *  naechste Achsenpunkt lag auf 2026-09-10T23:00Z. Ueber ein Datum als Zeichenkette kann das
 *  nicht passieren. */
function tagesachse(buckets: AdminStatsBucket[]): string[] {
  if (!buckets.length) return [];
  const heute = new Date().toISOString().slice(0, 10);
  let tag = buckets.reduce((a, b) => (b.date < a ? b.date : a), buckets[0].date);
  const out: string[] = [];
  // In UTC weiterzaehlen: dort hat jeder Tag wirklich 24 Stunden.
  let d = new Date(tag + "T00:00:00Z");
  while (tag <= heute) {
    out.push(tag);
    d = new Date(d.getTime() + DAY_MS);
    tag = d.toISOString().slice(0, 10);
  }
  return out;
}

/** Die Achse als lokale Mitternachts-Zeitstempel — nur zum Zeichnen. */
function achseMs(achse: string[]): number[] {
  return achse.map((t) => new Date(t + "T00:00:00").getTime());
}

/** Werte einer Reihe auf die Tagesachse legen (fehlende Tage = 0). */
function aufAchse(buckets: AdminStatsBucket[], key: keyof AdminStatsSeries["totals"],
                  achse: string[]): number[] {
  const proTag = new Map<string, number>();
  for (const b of buckets) proTag.set(b.date, b[key] as number);
  return achse.map((t) => proTag.get(t) ?? 0);
}

/** Nachlaufende Fenstersumme ueber `n` Tage; `Infinity` = mitlaufende Gesamtsumme. */
function fensterSumme(werte: number[], n: number): number[] {
  const out: number[] = [];
  let summe = 0;
  for (let i = 0; i < werte.length; i++) {
    summe += werte[i];
    if (n !== Infinity && i >= n) summe -= werte[i - n];
    out.push(summe);
  }
  return out;
}

/** Erster Tag, an dem diese Reihe ueberhaupt etwas gemessen hat.
 *
 *  Davor wird NICHT gezeichnet: „Angemeldete je Client" und die Seitenaufrufe gibt es erst seit
 *  dem 12.09.2026, und eine Linie auf 0 fuer die Zeit davor behauptete, es sei damals niemand da
 *  gewesen — dabei haben wir schlicht nicht gezaehlt. */
function ersterTag(werte: number[], achse: number[]): number {
  const i = werte.findIndex((v) => v > 0);
  return i < 0 ? Infinity : achse[i];
}

/** Eine Kachel: Kopfzahl + Kurve + Datumsleiste. Alle vier Raster nutzen dieselbe — vorher waren
 *  es vier fast gleiche Kopien, die genau deshalb auseinandergelaufen sind. */
function VerlaufKachel({ titel, color, achse, werte, domain, ticks, fmtTick, zusatz, nf, kommastelle }: {
  titel: string; color: string; achse: number[]; werte: number[];
  domain: [number, number]; ticks: number[]; fmtTick: (ms: number) => string;
  zusatz: string; nf: (n: number) => string; kommastelle?: boolean;
}) {
  const ab = ersterTag(werte, achse);
  // Sichtbarer Ausschnitt: Fenster ist schon gerechnet, hier wird nur beschnitten.
  const idx = achse.map((t, i) => [t, i] as const)
    .filter(([t]) => t >= Math.max(domain[0], ab) && t <= domain[1]);
  const tPlot = idx.map(([t]) => t);
  const vPlot = idx.map(([, i]) => werte[i]);
  const zahl = (v: number) => (kommastelle ? v.toFixed(1) : nf(Math.round(v)));
  const kopf = vPlot.length ? vPlot[vPlot.length - 1] : 0;
  const max = vPlot.length ? maxVon(vPlot) : 0;
  const vmax = Math.max(max, 1);
  return (
    <Card className="p-3">
      <div className="mb-1 flex items-baseline justify-between px-1">
        <span className="text-xs uppercase tracking-wide text-slate-300">{titel}</span>
        <span className="text-lg font-bold tabular-nums" style={{ color }}>
          {zahl(kopf)}
          <span className="ml-2 text-xs font-normal text-slate-400">{zusatz} · max {zahl(max)}</span>
        </span>
      </div>
      <div className="flex gap-1">
        <div className="flex h-[100px] w-9 shrink-0 flex-col justify-between py-0.5 text-right text-[10px] tabular-nums text-slate-500">
          <span>{zahl(vmax)}</span><span>{zahl(vmax / 2)}</span><span>0</span>
        </div>
        <div className="min-w-0 flex-1">
          {vPlot.length === 0 ? (
            <div className="flex h-[100px] items-center justify-center text-[11px] text-slate-500">
              keine Daten in diesem Zeitraum
            </div>
          ) : (
            /* Feste Skala 0…max per `yRange` — sonst skaliert TimeChart auf min…max und eine
               ruhige Reihe saehe aus wie starke Ausschlaege. Frueher standen dafuer zwei
               Stuetzpunkte am Rand der Reihe; die zogen die Linie sichtbar dorthin. */
            <TimeChart t={tPlot} values={vPlot} color={color} domainMs={domain}
              yRange={[0, vmax]} height={100} />
          )}
        </div>
      </div>
      <div className="ml-10 mt-1 flex justify-between px-1 text-[10px] tabular-nums text-slate-500">
        {ticks.map((tk, i) => <span key={i}>{fmtTick(tk)}</span>)}
      </div>
    </Card>
  );
}

function StatsSection() {
  const t = useT();
  const nf = useNumberFormat();
  // Zwei getrennte Schalter, EINMAL fuer alle Grafiken darunter (Vorgabe Jan, 13.09.2026).
  const [tage, setTage] = useState(30);        // Anzeigezeitraum
  const [fenster, setFenster] = useState(1);   // Fensterlaenge der Summe
  // EIN Abruf fuer alles: „all". Das Fenster muss ueber die ganze Historie laufen koennen, auch
  // wenn nur 10 Tage zu sehen sind — sonst waere „30 Tage summiert" im 10-Tage-Ausschnitt eine
  // Luege (es fehlten die 20 Tage davor).
  const { data } = useAsync<AdminStatsSeries>(() => api.adminStatsSeries("all"), []);
  const achse = tagesachse(data?.buckets ?? []);
  const achseZeit = achseMs(achse);
  const now = Date.now();
  const domain: [number, number] = [now - tage * DAY_MS, now];
  const ticks = Array.from({ length: 5 }, (_, i) => domain[0] + ((domain[1] - domain[0]) * i) / 4);
  const fmtTick = (ms: number) => new Date(ms).toLocaleDateString(uiLocale(),
    tage <= 120 ? { day: "2-digit", month: "short" } : { month: "short", year: "2-digit" });
  const zusatz = fensterZusatz(fenster);
  // Reihen, die PERSONEN zaehlen, kommen fertig je Fenster vom Server: die Summe der Tageswerte
  // waere Fahrer-TAGE (Befund Jan, 16.10.2026: „1 Jahr" zeigte 10 143 aktive Nutzer bei 466
  // Fahrern insgesamt). Alle anderen Reihen werden hier summiert.
  const reihe = (key: keyof AdminStatsSeries["totals"]) => {
    const fertig = data?.fenster_distinct?.[key]?.[String(fenster === Infinity ? 0 : fenster)];
    return fertig ? achse.map((tag) => fertig[tag] ?? 0)
      : fensterSumme(aufAchse(data?.buckets ?? [], key, achse), fenster);
  };

  const knopf = (aktiv: boolean) =>
    `rounded-lg px-3 py-1.5 text-xs transition-colors ${aktiv
      ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`;

  const raster = (metriken: [keyof AdminStatsSeries["totals"], string, string][], uebersetzt: boolean) => (
    <div className="grid gap-4 sm:grid-cols-2">
      {metriken.map(([key, titel, color]) => (
        <VerlaufKachel key={key} titel={uebersetzt ? t(titel) : titel} color={color}
          achse={achseZeit} werte={reihe(key)} domain={domain} ticks={ticks} fmtTick={fmtTick}
          zusatz={zusatz} nf={nf} />
      ))}
    </div>
  );

  return (
    <div className="space-y-3">
      {/* Die zwei Schalter stehen GANZ OBEN und gelten fuer alles darunter. */}
      <Card className="flex flex-col gap-2 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="w-28 shrink-0 text-xs text-slate-400">{t("adm.x.zeitraum")}</span>
          {ZEITRAUM.map(([n, label]) => (
            <button key={n} onClick={() => setTage(n)} className={knopf(tage === n)}>{label}</button>
          ))}
          <span className="text-[11px] text-slate-500">{t("adm.x.ausschnitt")}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="w-28 shrink-0 text-xs text-slate-400">{t("adm.x.summiert")}</span>
          {FENSTER.map((n) => (
            <button key={String(n)} onClick={() => setFenster(n)} className={knopf(fenster === n)}>
              {fensterLabel(n)}
            </button>
          ))}
          <span className="text-[11px] text-slate-500">{t("adm.x.punktZaehlt")}</span>
        </div>
        <p className="text-[11px] text-slate-500">
          Beides ist unabhängig: das Fenster wird über die ganze Historie gerechnet und erst danach
          auf den Zeitraum beschnitten. „30 Tage summiert" stimmt also auch im 10-Tage-Ausschnitt.
          „24 h" ist der rohe Tageswert, „Gesamt" die mitlaufende Summe seit Beginn.
        </p>
      </Card>

      {!data ? <Spinner /> : (
        <>
          <h3 className="pt-2 text-sm font-semibold text-slate-100">{t("adm.x.nutzung")}</h3>
          {raster(STATS_METRICS, true)}

          <h3 className="pt-4 text-sm font-semibold text-slate-100">{t("adm.x.aktivPlattform")}</h3>
          <p className="-mt-1 text-xs text-slate-400">
            Nutzer, die über diese Plattform etwas übertragen haben. Ein Knick nach unten heißt:
            von dort kommt weniger.
          </p>
          {raster(PLATTFORM_METRICS, false)}

          <h3 className="pt-4 text-sm font-semibold text-slate-100">{t("adm.x.werSchaut")}</h3>
          <p className="-mt-1 text-xs text-slate-400">
            Aufrufe der öffentlichen Website und angemeldete Nutzer je Client. Beides zählt die
            laufende Seite selbst, nicht das Zugriffs-Log — dort sind 87 % der Aufrufe unsere
            eigenen Prüfungen, und wer wiederkommt, bekommt die Seite aus dem Cache. Gespeichert
            wird eine Tageszahl bzw. ein Eintrag je Nutzer, Client und Tag; wann und wie oft
            jemand da war, steht nirgends. Die Reihen beginnen am 12.09.2026 — davor wird nichts
            gezeichnet, weil damals nicht gezählt wurde.
          </p>
          {raster(HIT_METRICS, false)}
          <h3 className="pt-4 text-sm font-semibold text-slate-100">{t("adm.x.jeClient")}</h3>
          {raster(CLIENT_METRICS, false)}

          <h3 className="pt-4 text-sm font-semibold text-slate-100">{t("adm.x.mcp")}</h3>
          <p className="-mt-1 text-xs text-slate-400">
            Wie viele Nutzer ihre eigenen Aufnahmen von einem KI-Programm lesen lassen, und wie
            viele Abfragen das waren. Gespeichert wird ein Zähler je Tag, Nutzer und Werkzeug —
            keine Zeitpunkte, keine Parameter, keine Antworten. Erlaubt sind 200 Abfragen je
            Stunde und Nutzer.
          </p>
          {raster(MCP_METRICS, false)}
          <McpWerkzeuge daten={data?.mcp_werkzeuge} />
        </>
      )}
    </div>
  );
}


// ---------------------------------------------------------------- Blocks ----
function BlocksTab() {
  const t = useT();
  const { data, error } = useAsync<AdminBlock[]>(() => api.adminBlocks());
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  const nm = (u: { display_name: string | null; email: string | null }) => u.display_name || u.email || "?";
  return (
    <div>
      {data.length === 0 ? (
        <Card className="p-8 text-center text-slate-300">{t("adm.blocks.empty")}</Card>
      ) : (
        <div className="space-y-2">
          {data.map((b) => (
            <Card key={b.id} className="flex flex-wrap items-center gap-2 p-3 text-sm">
              <span className="font-medium text-slate-100">{nm(b.blocker)}</span>
              <span className="text-slate-500">{b.blocker.email}</span>
              <span className="text-red-400">⛔ {t("adm.blocks.blocked")}</span>
              <span className="font-medium text-slate-100">{nm(b.blocked)}</span>
              <span className="text-slate-500">{b.blocked.email}</span>
              <span className="ml-auto text-[11px] text-slate-500">{fmtDate(b.created_at)}</span>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Systemzustand ----
// Betriebs-Bildschirm: erkennen, wenn etwas langsam zulaeuft (Platte, Datenbank, Backup zu alt)
// oder gerade akut Last macht. Bewertet wird SERVERSEITIG (`api/health.py` liefert `warnungen`) —
// hier wird nur dargestellt, damit Schwellen nicht an zwei Stellen gepflegt werden muessen.
//
// Beschriftungen deutsch und unuebersetzt, wie der Rest des Admin-Bereichs.

function gb(b: number | null | undefined): string {
  if (b === null || b === undefined) return "—";
  if (b >= 1024 ** 3) return `${(b / 1024 ** 3).toFixed(1)} GB`;
  if (b >= 1024 ** 2) return `${(b / 1024 ** 2).toFixed(0)} MB`;
  return `${(b / 1024).toFixed(0)} kB`;
}

function dauer(s: number | null | undefined): string {
  if (!s && s !== 0) return "—";
  const t = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (t > 0) return `${t} d ${h} h`;
  if (h > 0) return `${h} h ${m} min`;
  return `${m} min`;
}

function zeitpunkt(unix: number | null | undefined): string {
  if (!unix) return "—";
  return new Date(unix * 1000).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });
}

/** Farbe nach Fuellstand — dieselben Schwellen wie im Server (75 / 90 %). */
function fuellFarbe(p: number | null | undefined): string {
  if (p === null || p === undefined) return "bg-slate-600";
  if (p >= 90) return "bg-red-500";
  if (p >= 75) return "bg-amber-500";
  return "bg-brand-500";
}

function Balken({ prozent }: { prozent: number | null | undefined }) {
  const p = Math.max(0, Math.min(100, prozent ?? 0));
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
      <div className={`h-full rounded-full ${fuellFarbe(prozent)}`} style={{ width: `${p}%` }} />
    </div>
  );
}

/** Verlaufsdiagramme wie auf /verlauf — derselbe TimeChart, damit im Projekt EIN Diagrammstil
 *  gilt. Y-Achse links, Zeitachse darunter, feste 0…100-Skala bei Prozentwerten (sonst sieht ein
 *  Rauschen zwischen 20 und 22 % aus wie ein Drama). */
const VERLAUF_FENSTER: [number, string][] = [[1, "1 h"], [6, "6 h"], [24, "24 h"], [168, "7 Tage"], [336, "14 Tage"]];
const VERLAUF_REIHEN: { key: keyof SystemVerlauf["punkte"][number]; titel: string; farbe: string; einheit: string; fest100: boolean }[] = [
  { key: "cpu", titel: "CPU-Auslastung", farbe: "#22d3ee", einheit: "%", fest100: true },
  { key: "speicher", titel: "Arbeitsspeicher", farbe: "#34d399", einheit: "%", fest100: true },
  { key: "last1", titel: "Lastmittel (1 min)", farbe: "#f59e0b", einheit: "", fest100: false },
  { key: "swap", titel: "Swap", farbe: "#f472b6", einheit: "%", fest100: true },
  { key: "root", titel: "Platte /", farbe: "#a78bfa", einheit: "%", fest100: true },
  { key: "tmp", titel: "Platte /tmp", farbe: "#60a5fa", einheit: "%", fest100: true },
];

function VerlaufsDiagramme() {
  const tv = useT();
  const [fenster, setFenster] = useState(24);
  const [v, setV] = useState<SystemVerlauf | null>(null);
  useEffect(() => {
    let weg = false;
    const holen = () => api.adminHealthVerlauf(fenster).then((r) => { if (!weg) setV(r); }).catch(() => {});
    holen();
    // Seltener als die Momentaufnahme: eine Messung entsteht ohnehin nur alle 5 Minuten.
    const id = setInterval(holen, 60000);
    return () => { weg = true; clearInterval(id); };
  }, [fenster]);

  const punkte = v?.punkte ?? [];
  const t = punkte.map((p) => p.t * 1000);
  const domain: [number, number] = punkte.length
    ? [t[0], Math.max(t[t.length - 1], Date.now())]
    : [Date.now() - fenster * 3600_000, Date.now()];
  const ticks = Array.from({ length: 5 }, (_, i) => domain[0] + ((domain[1] - domain[0]) * i) / 4);
  const fmtTick = (ms: number) => new Date(ms).toLocaleString("de-DE",
    fenster <= 24 ? { hour: "2-digit", minute: "2-digit" } : { day: "2-digit", month: "2-digit" });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold text-slate-100">{tv("adm.x.verlauf")}</h3>
        {VERLAUF_FENSTER.map(([h, label]) => (
          <button key={h} onClick={() => setFenster(h)}
            className={`rounded-lg px-3 py-1.5 text-xs transition-colors ${fenster === h
              ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}>
            {label}
          </button>
        ))}
        <span className="text-xs text-slate-400">
          {v ? `${v.messungen} Messungen` : "…"}
        </span>
      </div>
      {punkte.length < 2 ? (
        <Card className="p-3 text-sm text-slate-300">
          Noch zu wenig Messpunkte für diesen Zeitraum — der Zeitgeber misst alle 5 Minuten.
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {VERLAUF_REIHEN.map((r) => {
            const werte = punkte.map((p) => (p[r.key] as number | null));
            const zahlen = werte.filter((x): x is number => x !== null);
            const jetzt = [...zahlen].pop() ?? 0;
            const max = zahlen.length ? maxVon(zahlen) : 0;
            const vmax = r.fest100 ? 100 : Math.max(max, 1);
            const vmin = 0;
            // Feste Skala vmin..vmax bekommt der Chart per `yRange` gesagt. Frueher hingen
            // dafuer zwei Stuetzpunkte am Rand der Reihe — die waren nicht unsichtbar, sondern
            // zogen die Linie an beiden Raendern senkrecht auf 0 bzw. Maximum.
            return (
              <Card key={String(r.key)} className="p-3">
                <div className="mb-1 flex items-baseline justify-between px-1">
                  <span className="text-xs uppercase tracking-wide text-slate-300">{r.titel}</span>
                  <span className="text-lg font-bold tabular-nums" style={{ color: r.farbe }}>
                    {jetzt.toFixed(r.fest100 ? 0 : 2)}{r.einheit}
                    <span className="ml-2 text-xs font-normal text-slate-400">
                      max {max.toFixed(r.fest100 ? 0 : 2)}{r.einheit}
                    </span>
                  </span>
                </div>
                <div className="flex gap-1">
                  <div className="flex h-[100px] w-8 shrink-0 flex-col justify-between py-0.5 text-right text-[10px] tabular-nums text-slate-500">
                    <span>{vmax.toFixed(0)}</span><span>{(vmax / 2).toFixed(0)}</span><span>0</span>
                  </div>
                  <div className="min-w-0 flex-1">
                    <TimeChart t={t} values={werte} color={r.farbe} domainMs={domain}
                      yRange={[vmin, vmax]} height={100} />
                  </div>
                </div>
                <div className="ml-9 mt-1 flex justify-between px-1 text-[10px] tabular-nums text-slate-500">
                  {ticks.map((tk, i) => <span key={i}>{fmtTick(tk)}</span>)}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

function Kachel({ titel, children, rechts }: { titel: string; children: ReactNode; rechts?: ReactNode }) {
  return (
    <Card className="space-y-2 p-4">
      <div className="flex items-baseline gap-2">
        <h3 className="text-sm font-semibold text-slate-100">{titel}</h3>
        {rechts && <span className="ml-auto text-xs text-slate-400">{rechts}</span>}
      </div>
      {children}
    </Card>
  );
}

function ZustandsPille({ zustand }: { zustand: string }) {
  const gut = zustand === "active";
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${
      gut ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
          : "bg-red-500/15 text-red-700 dark:text-red-300"}`}>
      {zustand}
    </span>
  );
}

/** Platzbedarf des Projekts: aktueller Stand + Verlauf je Tag.
 *
 *  Getrennt vom uebrigen Systemzustand geladen, denn der wird alle 10 s neu geholt — dieser
 *  Wert aendert sich einmal am Tag (`foil-speicher.timer`, 03:20). Gemessen wird NICHT hier:
 *  `server/data` sind rund 620.000 Dateien, das dauert Sekunden (s. scripts/speicher-messen.py).
 */
function SpeicherKarte() {
  const t = useT();
  const [d, setD] = useState<Awaited<ReturnType<typeof api.adminSpeicher>> | null>(null);
  useEffect(() => { api.adminSpeicher().then(setD).catch(() => setD(null)); }, []);
  if (!d) return null;
  if (!d.stand) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm text-slate-400">
        Platzbedarf noch nicht gemessen — der Zeitgeber läuft täglich um 03:20.
      </div>
    );
  }
  const s = d.stand;
  const teile: [string, number, string][] = [
    ["Datenbank", s.db, "#22d3ee"],
    ["Dateien (data)", s.data, "#f59e0b"],
    ["Medien", s.media, "#a3e635"],
  ];
  // Wachstum: erster gegen letzten Punkt. Bei einem einzigen Tag gibt es keine Aussage.
  const ersteZeile = d.verlauf[0];
  const wachstum = d.verlauf.length > 1 ? s.projekt - ersteZeile.projekt : null;
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      <div className="mb-2 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className="text-sm font-bold text-slate-100">{t("adm.x.platz")}</h3>
        <span className="text-lg font-semibold text-slate-100">{gb(s.projekt)}</span>
        <span className="text-xs text-slate-400">
          Stand {s.tag} · Platte {gb(s.platte_belegt)} von {gb(s.platte_gesamt)} belegt
          {wachstum !== null && ` · ${wachstum >= 0 ? "+" : ""}${gb(Math.abs(wachstum))} seit ${ersteZeile.tag}`}
        </span>
      </div>
      {/* Ein Balken, drei Teile — die Verhaeltnisse sind hier die eigentliche Aussage
          (aktuell: die Dateien sind das Sechsfache der Datenbank). */}
      <div className="mb-2 flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
        {teile.map(([name, wert, farbe]) => (
          <div key={name} title={`${name}: ${gb(wert)}`}
            style={{ width: `${(100 * wert) / Math.max(1, s.projekt)}%`, background: farbe }} />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-300">
        {teile.map(([name, wert, farbe]) => (
          <span key={name} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2 w-2 rounded-full" style={{ background: farbe }} />
            {name} {gb(wert)}
          </span>
        ))}
        <span className="text-slate-400">
          {s.data_dateien.toLocaleString("de-DE")} Dateien, {s.media_dateien} Medien
        </span>
      </div>
      {s.db_tabellen.length > 0 && (
        <p className="mt-2 text-xs text-slate-400">
          Größte Tabellen: {s.db_tabellen.slice(0, 4).map(([n, b]) => `${n} ${gb(b)}`).join(" · ")}
        </p>
      )}
    </div>
  );
}

/** Absturz-Meldungen der Uhren (Jan, 21.11.2026: „logbuch ueber die crash-reports … zaehler je modell"). Je Modell
 *  ueber alle Uhren und Nutzer; „Uhren mit Meldung" zeigt, ob es viele trifft oder eine einzelne Uhr. */
function AbstuerzeTab() {
  const t = useT();
  const [tage, setTage] = useState(30);
  const [d, setD] = useState<AdminAbstuerze | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  useEffect(() => { setD(null); api.adminAbstuerze(tage).then(setD).catch((e) => setFehler(String(e?.message ?? e))); }, [tage]);
  if (fehler) return <ErrorBox message={fehler} />;
  if (!d) return <Spinner />;
  const phase = (p: number | null) => (p == null ? "" : t(`adm.abs.phase${p}`));
  const art = (a: string) => t(`adm.abs.art.${a}`);
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-300">{t("adm.abs.erklaerung")}</p>
      <div className="flex flex-wrap gap-1">
        {[7, 30, 90, 365].map((n) => (
          <button key={n} onClick={() => setTage(n)}
            className={`rounded-lg px-3 py-1 text-sm ${tage === n ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-300"}`}>
            {t("adm.abs.tage", { n: String(n) })}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto rounded-xl border border-slate-800">
        <table className="w-full min-w-[720px] text-sm">
          <thead><tr className="bg-slate-900/70 text-left text-slate-300">
            <th className="px-3 py-2">{t("adm.abs.modell")}</th>
            <th className="px-3 py-2 text-right">{t("adm.abs.uhren")}</th>
            <th className="px-3 py-2 text-right">{t("adm.abs.uhrenMit")}</th>
            <th className="px-3 py-2 text-right">{t("adm.abs.lauf", { n: String(d.tage) })}</th>
            <th className="px-3 py-2 text-right">{t("adm.abs.speicher", { n: String(d.tage) })}</th>
            <th className="px-3 py-2 text-right">{t("adm.abs.layout", { n: String(d.tage) })}</th>
            <th className="px-3 py-2 text-right">{t("adm.abs.bisher")}</th>
          </tr></thead>
          <tbody>{d.modelle.map((m) => (
            <tr key={m.modell} className="border-t border-slate-800">
              <td className="px-3 py-2 font-semibold">{m.modell}<div className="text-xs font-normal text-slate-400">{m.plattform}</div></td>
              <td className="px-3 py-2 text-right tabular-nums">{m.geraete}</td>
              <td className="px-3 py-2 text-right tabular-nums">{m.geraete_mit_absturz}</td>
              <td className="px-3 py-2 text-right tabular-nums">{m.log_lauf}
                {Object.keys(m.log_phasen).length > 0 && <div className="text-xs text-slate-400">
                  {Object.entries(m.log_phasen).map(([p, n]) => `${phase(Number(p))} ${n}`).join(" · ")}</div>}
              </td>
              <td className="px-3 py-2 text-right tabular-nums">{m.log_speicher}</td>
              <td className="px-3 py-2 text-right tabular-nums">{m.log_layout}</td>
              <td className="px-3 py-2 text-right tabular-nums text-slate-400">{m.bisher_lauf} / {m.bisher_speicher} / {m.bisher_layout}</td>
            </tr>))}</tbody>
        </table>
      </div>
      <h3 className="font-semibold">{t("adm.abs.letzte")}</h3>
      {d.letzte.length === 0 ? <p className="text-sm text-slate-400">{t("adm.abs.keine")}</p> : (
        <div className="overflow-x-auto rounded-xl border border-slate-800">
          <table className="w-full min-w-[640px] text-sm">
            <tbody>{d.letzte.map((z, i) => (
              <tr key={i} className="border-t border-slate-800">
                <td className="px-3 py-1.5 tabular-nums text-slate-400">{new Date(z.at).toLocaleString(uiLocale())}</td>
                <td className="px-3 py-1.5">{z.modell}</td>
                <td className="px-3 py-1.5">{art(z.art)}{z.phase != null ? ` · ${phase(z.phase)}` : ""}{z.kb ? ` · ${z.kb} KB` : ""}</td>
                <td className="px-3 py-1.5 text-slate-400">{z.app_version ?? ""}</td>
                <td className="px-3 py-1.5 text-slate-400">u{z.user_id} · #{z.device_id}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function SystemTab() {
  const t = useT();
  const [d, setD] = useState<SystemHealth | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [auto, setAuto] = useState(true);
  const [stand, setStand] = useState<number | null>(null);

  const laden = () => api.adminHealth()
    .then((r) => { setD(r); setFehler(null); setStand(Date.now()); })
    .catch((e) => setFehler(String(e?.message ?? e)));

  useEffect(() => { laden(); }, []);
  // Alle 10 s nachladen, solange der Tab offen ist. Die Messung kostet serverseitig ~150 ms
  // (eine CPU-Stichprobe) — oefter waere Selbstzweck.
  useEffect(() => {
    if (!auto) return;
    const id = setInterval(laden, 10000);
    return () => clearInterval(id);
  }, [auto]);

  if (fehler) return <ErrorBox message={fehler} />;
  if (!d) return <Spinner />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm text-slate-300">
          {d.system.rechner} · {d.system.kerne} Kerne · seit {dauer(d.system.uptime_s)} in Betrieb
        </span>
        <label className="ml-auto flex cursor-pointer select-none items-center gap-2 text-sm text-slate-300">
          <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)}
            className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-brand-500 focus:ring-brand-500" />
          alle 10 s aktualisieren
        </label>
        <button onClick={laden} className="rounded-lg bg-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-600">
          jetzt aktualisieren
        </button>
        <span className="text-xs text-slate-400">
          Stand {stand ? new Date(stand).toLocaleTimeString("de-DE") : "—"}
        </span>
      </div>

      {/* Platzbedarf des Projekts — eigener Abruf, weil er sich nur taeglich aendert
          (Jan, 08.09.2026: „wieviel Speicherplatz nur unser Projekt benoetigt … gerne auch ab
          jetzt im Zeitverlauf mit tracken"). */}
      <SpeicherKarte />

      {/* Bewertung zuerst: was JETZT wichtig ist, statt in Kacheln zu suchen. */}
      {d.warnungen.length === 0 ? (
        <Card className="p-3 text-sm text-emerald-700 dark:text-emerald-300">
          Keine Auffälligkeiten — Platten, Speicher, Last, Dienste, Backup und Datenbank im Rahmen.
        </Card>
      ) : (
        <div className="space-y-2">
          {d.warnungen.map((w, i) => (
            <Card key={i} className={`p-3 text-sm ${w.stufe === "rot"
              ? "border-red-500/40 text-red-700 dark:text-red-300"
              : "border-amber-500/40 text-amber-700 dark:text-amber-300"}`}>
              <span className="font-semibold">{w.stufe === "rot" ? "Kritisch" : "Achtung"}:</span> {w.text}
            </Card>
          ))}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <Kachel titel="CPU & Last" rechts={d.system.cpu_modell}>
          <div className="flex items-baseline gap-3">
            <span className="text-2xl font-bold tabular-nums text-slate-100">
              {d.cpu.auslastung === null ? "—" : `${d.cpu.auslastung.toFixed(0)} %`}
            </span>
            <span className="text-sm text-slate-400">
              Last {d.cpu.last ? d.cpu.last.map((x) => x.toFixed(2)).join(" / ") : "—"}
              {d.cpu.last_je_kern !== null && ` · ${d.cpu.last_je_kern.toFixed(2)} je Kern`}
            </span>
          </div>
          <Balken prozent={d.cpu.auslastung} />
          <div className="text-xs text-slate-400">{d.prozesse.anzahl} Prozesse</div>
        </Kachel>

        <Kachel titel="Arbeitsspeicher" rechts={`${gb(d.speicher.benutzt)} von ${gb(d.speicher.total)}`}>
          <div className="flex items-baseline gap-3">
            <span className="text-2xl font-bold tabular-nums text-slate-100">
              {d.speicher.prozent === null ? "—" : `${d.speicher.prozent.toFixed(0)} %`}
            </span>
            <span className="text-sm text-slate-400">{gb(d.speicher.verfuegbar)} verfügbar</span>
          </div>
          <Balken prozent={d.speicher.prozent} />
          <div className="text-xs text-slate-400">
            Cache {gb(d.speicher.cached)} · Swap {gb(d.speicher.swap_benutzt)} von {gb(d.speicher.swap_total)}
            {d.speicher.swap_prozent !== null && ` (${d.speicher.swap_prozent.toFixed(0)} %)`}
          </div>
        </Kachel>

        <Kachel titel="Platten" rechts={`${d.platten.length} Dateisysteme`}>
          <div className="space-y-3">
            {d.platten.map((p) => (
              <div key={p.pfad}>
                <div className="flex items-baseline justify-between text-sm">
                  <span className="font-mono text-slate-200">{p.pfad}</span>
                  <span className="text-slate-400">
                    {p.prozent?.toFixed(0)} % · {gb(p.frei)} frei von {gb(p.total)}
                  </span>
                </div>
                <Balken prozent={p.prozent} />
              </div>
            ))}
          </div>
        </Kachel>

        <Kachel titel="Datenbank" rechts={d.postgres.fehler ? `Fehler: ${d.postgres.fehler}` : gb(d.postgres.groesse)}>
          <div className="text-sm text-slate-300">
            {d.postgres.verbindungen} von {d.postgres.max_verbindungen} Verbindungen ·{" "}
            {d.postgres.aktive_abfragen} aktive Abfragen
            {(d.postgres.laengste_abfrage_s ?? 0) > 0 && ` · längste seit ${d.postgres.laengste_abfrage_s} s`}
          </div>
          <Balken prozent={d.postgres.verbindungen && d.postgres.max_verbindungen
            ? (d.postgres.verbindungen / d.postgres.max_verbindungen) * 100 : 0} />
          <div className="space-y-1 pt-1">
            {(d.postgres.tabellen ?? []).slice(0, 5).map((t) => (
              <div key={t.name} className="flex justify-between text-xs text-slate-400">
                <span className="font-mono">{t.name}</span><span>{gb(t.bytes)}</span>
              </div>
            ))}
          </div>
        </Kachel>

        <Kachel titel="Dienste & Zeitgeber">
          <div className="space-y-1">
            {d.dienste.map((s) => (
              <div key={s.name} className="flex items-center justify-between text-sm">
                <span className="font-mono text-slate-200">{s.name}</span>
                <ZustandsPille zustand={s.zustand} />
              </div>
            ))}
          </div>
          <div className="space-y-1 border-t border-slate-800 pt-2">
            {d.timer.map((t) => (
              <div key={t.name} className="flex items-center justify-between gap-2 text-xs">
                <span className="truncate font-mono text-slate-300">{t.name.replace(".timer", "")}</span>
                <span className="whitespace-nowrap text-slate-400">
                  zuletzt {zeitpunkt(t.letzte)} · nächster {zeitpunkt(t.naechste)}
                </span>
              </div>
            ))}
          </div>
          {d.fehlerhafte_units.length > 0 && (
            <div className="text-sm text-red-700 dark:text-red-300">
              Fehlerzustand: {d.fehlerhafte_units.join(", ")}
            </div>
          )}
        </Kachel>

        <Kachel titel="Backup" rechts={d.backup.fehler ?? gb(d.backup.bytes)}>
          <div className="text-sm text-slate-300">
            Stand {zeitpunkt(d.backup.stand)}
            {d.backup.alter_h !== undefined && ` · ${d.backup.alter_h.toFixed(0)} h alt`}
          </div>
          <div className="text-xs text-slate-400">
            {d.backup.secrets_da === undefined ? "" : d.backup.secrets_da
              ? t("adm.x.umschlagDa")
              : t("adm.x.umschlagFehlt")}
          </div>
          <div className="font-mono text-xs text-slate-500">{d.backup.pfad}</div>
          <div className="border-t border-slate-800 pt-2 text-xs text-slate-400">
            Medienordner {gb(d.medien_bytes)} · Kernel {d.system.kernel}
            {d.oom_24h !== null && ` · vom Speicherwächter beendet (24 h): ${d.oom_24h}`}
          </div>
        </Kachel>
      </div>

      <VerlaufsDiagramme />

      <div className="grid gap-4 md:grid-cols-2">
        {([["Nach CPU", d.prozesse.nach_cpu], ["Nach Speicher", d.prozesse.nach_speicher]] as const).map(([titel, liste]) => (
          <Kachel key={titel} titel={`Prozesse — ${titel}`}>
            <div className="space-y-1">
              {liste.map((p) => (
                <div key={`${p.pid}-${titel}`} className="flex items-baseline justify-between gap-2 text-xs">
                  <span className="truncate font-mono text-slate-200">{p.name}</span>
                  <span className="whitespace-nowrap text-slate-400">
                    {p.nutzer} · {p.cpu.toFixed(0)} % CPU · {gb(p.rss)} · {dauer(p.laufzeit_s)}
                  </span>
                </div>
              ))}
            </div>
          </Kachel>
        ))}
      </div>

      <p className="text-sm text-slate-400">
        Ein Zeitgeber (<span className="font-mono">foil-health.timer</span>) prüft dasselbe alle
        5 Minuten und schickt bei Warnungen eine Push-Nachricht an die Admins — beim ersten
        Auftreten, danach höchstens alle 6 Stunden erneut, und einmal Entwarnung, wenn es wieder
        im Rahmen ist. Messpunkte werden 14 Tage behalten, die Verlaufslinien decken also auch
        Zeiten ab, in denen niemand hinschaut. Prozesse erscheinen bewusst nur mit Namen, nicht
        mit Befehlszeile.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------- News-Banner ----
// Sprachliste kommt aus i18n (LANGS) und NICHT mehr aus einer eigenen Kopie. Die alte Kopie
// kannte nur die ersten sieben Sprachen — mit dem Ergebnis, dass ein Banner-Text auf Finnisch
// (gesetzt am 07.07.2026, persoenlich adressiert) hier zwei Monate lang UNSICHTBAR war: nicht
// anzeigbar, nicht loeschbar, und beim Speichern wurde er stumm mit durchgeschleift, weil das
// Formular `texts` als Ganzes zurueckschickt. Aufgefallen erst, als er im Android-Emulator auf
// einem finnisch eingestellten Testkonto auftauchte.
//
// Zwei Konsequenzen daraus, absichtlich beide:
//  1. Liste aus LANGS ableiten -> neue Sprache = automatisch hier drin.
//  2. Was in der DB steht, aber in KEINER bekannten Sprache liegt, wird trotzdem angezeigt
//     (Abschnitt „unbekannt"). Ein Text, den man nicht sieht, kann man nicht zurueckziehen.
// Beschriftungen bewusst deutsch/unuebersetzt — wie der Demo-Modus oben; diese Ansicht sieht
// nur der Betreiber.

// Oeffentliche Werbe-Grafiken unter pumpfoil.org/promo/ (Endcards usw., server/media/promo/) plus App-Icon und
// Store-Links — zum Kopieren fuer Foren und Chats, damit Jan nicht nach den Adressen fragen muss (04.11.2026).
// Absolute Adressen mit pumpfoil.org, auch wenn die Seite woanders laeuft: genau die werden geteilt.
const PROMO_BASIS = "https://pumpfoil.org";
const PROMO_FEST: { name: string; pfad: string }[] = [
  { name: "App-Icon 512", pfad: "/icon-512.png" },
  { name: "App-Icon 192", pfad: "/icon-192.png" },
  { name: "App-Icon 180 (Apple)", pfad: "/apple-touch-icon.png" },
  { name: "Logo Anmeldeseiten 512", pfad: "/oauth-logo-512.png" },
];
const PROMO_KAMPAGNEN: { anfang: string; titel: string; hinweis: string }[] = [
  { anfang: "performance-2027-", titel: "Performance board 2027",
    hinweis: "Numbers 01 to 12 = order in the Short. 14 and 15 = the rules (categories, deadlines)." },
];
function PromoTab() {
  const t = useT();
  const [liste, setListe] = useState<Awaited<ReturnType<typeof api.adminPromo>> | null>(null);
  const [kopiert, setKopiert] = useState("");
  useEffect(() => { api.adminPromo().then(setListe).catch(() => setListe([])); }, []);
  if (!liste) return <Spinner />;
  const kopieren = (url: string) => {
    navigator.clipboard?.writeText(url).then(() => { setKopiert(url); setTimeout(() => setKopiert(""), 1500); }).catch(() => {});
  };
  const zeile = (titel: string, pfad: string, info: string, bild: boolean) => {
    const url = PROMO_BASIS + pfad;
    return (
      <li key={pfad} className="flex items-center gap-3 border-b border-slate-800 py-2 last:border-0">
        {bild ? <img src={pfad} alt="" loading="lazy" className="h-14 w-14 shrink-0 rounded-md border border-slate-800 object-contain" />
          : <div className="h-14 w-14 shrink-0" />}
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{titel}</div>
          <a href={url} target="_blank" rel="noopener noreferrer" className="block truncate text-xs text-brand-400 underline hover:text-brand-600 dark:hover:text-brand-300">{url}</a>
          {info && <div className="text-xs text-slate-500">{info}</div>}
        </div>
        <button type="button" onClick={() => kopieren(url)} className="shrink-0 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100 hover:border-brand-500">
          {kopiert === url ? t("adm.promo.copied") : t("adm.promo.copy")}
        </button>
      </li>
    );
  };
  type Datei = NonNullable<typeof liste>[number];
  const datei = (f: Datei) => zeile(f.name, "/promo/" + f.name,
    [f.breite && f.hoehe ? `${f.breite}×${f.hoehe}` : "", `${Math.round(f.bytes / 1024)} KB`, f.geaendert.slice(0, 10)].filter(Boolean).join(" · "),
    f.typ.startsWith("image/"));
  // Kampagnen mit eigenem Abschnitt: alles mit diesem Namensanfang (Jan 24.12.2026), zugeschnitten und Shorts-Format getrennt.
  const inKampagne = (f: Datei) => PROMO_KAMPAGNEN.some((k) => f.name.startsWith(k.anfang));
  return (
    <div className="space-y-4">
      {PROMO_KAMPAGNEN.map((k) => {
        const alle = liste.filter((f) => f.name.startsWith(k.anfang));
        if (!alle.length) return null;
        const shorts = (f: Datei) => f.name.includes("-1080x1920.");
        const klein = (f: Datei) => f.name.includes("-300.");
        return (
          <Card key={k.anfang} className="p-4">
            <h3 className="mb-1 font-semibold">{k.titel}</h3>
            <p className="mb-3 text-sm text-slate-400">{k.hinweis}</p>
            <h4 className="text-sm font-semibold text-slate-300">300 px wide, for forum posts</h4>
            <ul className="mb-4">{alle.filter(klein).map(datei)}</ul>
            <h4 className="text-sm font-semibold text-slate-300">Cut out, full size</h4>
            <ul className="mb-4">{alle.filter((f) => !shorts(f) && !klein(f)).map(datei)}</ul>
            <h4 className="text-sm font-semibold text-slate-300">1080×1920, for Shorts</h4>
            <ul>{alle.filter(shorts).map(datei)}</ul>
          </Card>
        );
      })}
      <Card className="p-4">
        <h3 className="mb-1 font-semibold">{t("adm.promo.title")}</h3>
        <p className="mb-3 text-sm text-slate-400">{t("adm.promo.hint")}</p>
        <ul>
          {liste.filter((f) => !inKampagne(f)).map(datei)}
          {liste.length === 0 && <li className="py-2 text-sm text-slate-500">–</li>}
        </ul>
      </Card>
      <Card className="p-4">
        <h3 className="mb-3 font-semibold">{t("adm.promo.icons")}</h3>
        <ul>{PROMO_FEST.map((f) => zeile(f.name, f.pfad, "", true))}</ul>
      </Card>
    </div>
  );
}

function NewsTab() {
  const t = useT();
  const [n, setN] = useState<NewsBanner | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  useEffect(() => { api.adminNewsGet().then(setN).catch(() => {}); }, []);
  if (!n) return <Spinner />;
  const setText = (l: string, v: string) => setN({ ...n, texts: { ...n.texts, [l]: v } });
  const save = async () => {
    setSaving(true);
    try { const r = await api.adminNewsSet(n); setN(r); setSaved(true); setTimeout(() => setSaved(false), 2000); }
    finally { setSaving(false); }
  };

  const bekannt = LANGS.map((l) => l.code as string);
  const fremd = Object.keys(n.texts).filter((k) => !bekannt.includes(k));
  const belegt = Object.entries(n.texts).filter(([, v]) => (v || "").trim()).map(([k]) => k);
  const feld = (code: string, label: string) => (
    <div key={code}>
      <div className="mb-0.5 flex items-center gap-2 text-xs text-slate-400">
        <span>{label}</span>
        <span className="font-mono text-[10px] text-slate-500">{code}</span>
        {(n.texts[code] || "").trim() && <span className="rounded bg-brand-500/20 px-1.5 text-[10px] font-semibold text-brand-600 dark:text-brand-300">{t("adm.x.belegt")}</span>}
      </div>
      <textarea value={n.texts[code] || ""} onChange={(e) => setText(code, e.target.value)} rows={2}
        className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100" />
    </div>
  );

  return (
    <div className="max-w-2xl space-y-4">
      <Card className="space-y-3 p-4">
        <label className="flex cursor-pointer select-none items-center gap-2 text-sm text-slate-200">
          <input type="checkbox" checked={n.enabled} onChange={(e) => setN({ ...n, enabled: e.target.checked })}
            className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-brand-500 focus:ring-brand-500" />
          {t("adm.news.enabled")}
        </label>
        <div className="flex items-center gap-2 text-sm text-slate-200">
          <span>{t("adm.news.version")}</span>
          <input type="number" value={n.version} onChange={(e) => setN({ ...n, version: Number(e.target.value) })}
            className="w-20 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100" />
          <button onClick={() => setN({ ...n, version: n.version + 1 })}
            className="rounded-lg bg-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-600">{t("adm.news.bump")}</button>
          <span className="text-xs text-slate-400">{t("adm.news.versionHint")}</span>
        </div>
        {/* Kurzbilanz: WAS steht gerade drin und seit wann. Ohne die Zeile muss man 17 Felder
            durchscrollen, um zu sehen, ob ueberhaupt ein Text aktiv ist. */}
        <div className="border-t border-slate-700 pt-3 text-sm text-slate-300">
          {belegt.length === 0
            ? <span>{t("adm.x.keinText")}</span>
            : <span>{t("adm.x.textIn")} <span className="font-semibold text-slate-100">{belegt.join(", ")}</span>
                {" "}({belegt.length === 1 ? "eine Sprache" : `${belegt.length} Sprachen`})</span>}
          {n.updated_at && <span className="text-slate-400"> · zuletzt geändert {fmtDate(n.updated_at)}</span>}
        </div>
      </Card>

      {fremd.length > 0 && (
        <Card className="space-y-3 border-amber-500/40 p-4">
          <div className="text-sm font-semibold text-amber-700 dark:text-amber-300">
            Text in einer Sprache, die die App nicht (mehr) anbietet: {fremd.join(", ")}
          </div>
          <div className="text-sm text-slate-300">
            Zum Zurückziehen Feld leeren und speichern — leere Texte werden serverseitig entfernt.
          </div>
          {fremd.map((k) => feld(k, "unbekannt"))}
        </Card>
      )}

      <div className="space-y-2">
        {LANGS.map((l) => feld(l.code as string, `${l.flag} ${l.native}`))}
      </div>
      <div className="flex items-center gap-3">
        <button onClick={save} disabled={saving}
          className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50">
          {saving ? "…" : saved ? t("adm.news.saved") : t("adm.news.save")}
        </button>
        <span className="text-xs text-slate-400">{t("adm.news.hint")}</span>
      </div>
      {/* Die harte Regel steht in CLAUDE.md; sie gehoert auch dorthin, wo man tippt. */}
      <div className="text-sm text-slate-300">
        {t("adm.x.bannerGlobal")}
        Nur allgemeine Ankündigungen; nichts Persönliches und nichts an einzelne Nutzer Gerichtetes (dafür 1:1-Chat).
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Sessions ----
function Badge({ tone, children }: { tone: "red" | "amber" | "green" | "slate"; children: React.ReactNode }) {
  // Solide Akzentflächen + dunkler Text -> in BEIDEN Themes lesbar (der Light-Mode
  // remappt nur slate via --s-*, nicht red/amber/emerald).
  const c = { red: "bg-red-400 text-red-950", amber: "bg-amber-400 text-amber-950", green: "bg-emerald-400 text-emerald-950", slate: "bg-slate-700 text-slate-200" }[tone];
  return <span className={`rounded px-1.5 py-0.5 text-xs ${c}`}>{children}</span>;
}

const SCOPE_HINT: Record<string, string> = {
  flagged: "adm.hint.flagged",
  suspect: "adm.hint.suspect",
  fake: "adm.hint.fake",
  all: "adm.hint.all",
  deleted: "adm.hint.deleted",
};

const PAGE = 30;

function SessionsTab({ scope }: { scope: "flagged" | "fake" | "suspect" | "all" | "deleted" }) {
  const t = useT();
  const [sp, setSp] = useSearchParams();
  const urlQ = sp.get("q") || "";
  const userId = sp.get("user") ? Number(sp.get("user")) : undefined;
  const [items, setItems] = useState<AdminSession[]>([]);
  const [q, setQ] = useState(urlQ);
  const [loading, setLoading] = useState(false);
  const [filterUser, setFilterUser] = useState<string | null>(null);
  const offsetRef = useRef(0);
  const loadingRef = useRef(false);
  const hasMoreRef = useRef(true);
  const sentinel = useRef<HTMLDivElement>(null);

  const load = (reset: boolean) => {
    if (loadingRef.current || (!reset && !hasMoreRef.current)) return;
    loadingRef.current = true; setLoading(true);
    const off = reset ? 0 : offsetRef.current;
    api.adminSessions(scope, { limit: PAGE, offset: off, q: urlQ, userId })
      .then((page) => {
        offsetRef.current = off + page.length;
        hasMoreRef.current = page.length === PAGE;
        setItems((prev) => (reset ? page : [...prev, ...page]));
        if (userId && page[0]) setFilterUser(page[0].email);
      })
      .catch(() => {})
      .finally(() => { loadingRef.current = false; setLoading(false); });
  };

  useEffect(() => { setQ(urlQ); hasMoreRef.current = true; load(true); }, [scope, urlQ, userId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const obs = new IntersectionObserver((e) => { if (e[0].isIntersecting) load(false); }, { rootMargin: "300px" });
    if (sentinel.current) obs.observe(sentinel.current);
    return () => obs.disconnect();
  }, [scope, urlQ, userId]); // eslint-disable-line react-hooks/exhaustive-deps

  const upd = (id: number, patch: Partial<AdminSession>) =>
    setItems((prev) => prev.map((s) => (s.session_id === id ? { ...s, ...patch } : s)));
  const submitSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const n = new URLSearchParams(sp); if (q) n.set("q", q); else n.delete("q"); setSp(n);
  };
  const clearUser = () => { const n = new URLSearchParams(sp); n.delete("user"); setSp(n); };

  return (
    <div>
      <p className="mb-3 text-xs text-slate-300">{t(SCOPE_HINT[scope])}</p>
      <form onSubmit={submitSearch} className="mb-3 flex gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("adm.searchSessions")}
          className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100" />
        <button className="rounded-xl bg-slate-800 px-4 text-sm text-slate-200">{t("common.search")}</button>
      </form>
      {userId && (
        <div className="mb-3 flex items-center gap-2 text-xs text-slate-300">
          <span>{t("adm.onlyFrom")} <b className="text-brand-600 dark:text-brand-300">{filterUser || `#${userId}`}</b></span>
          <button onClick={clearUser} className="rounded bg-slate-800 px-2 py-0.5 text-slate-200">{t("adm.clearFilter")}</button>
        </div>
      )}
      {items.length === 0 && !loading ? <Card className="p-8 text-center text-slate-300">{t("adm.nothingFound")}</Card> : (
        <div className="space-y-2">
          {items.map((s) => (
            <Card key={s.session_id} className="flex flex-wrap items-center gap-3 p-3">
              <Link to={`/sessions/${s.session_id}`} className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium text-slate-100">
                  {s.name ? <span className="text-brand-600 dark:text-brand-300">{s.name}</span> : <span className="text-slate-400">—</span>}
                  {s.spot && <span className="inline-flex items-center gap-1 text-slate-300"> · <LocationIcon className="h-3.5 w-3.5" /> {s.spot}</span>}
                  <span className="text-slate-400"> · {s.sport}</span>
                </div>
                <div className="text-[11px] text-slate-400">{fmtDate(s.started_at)} · <span className="text-slate-300">{s.email}</span></div>
              </Link>
              <div className="flex shrink-0 flex-wrap items-center gap-2 tabular-nums">
                {s.inappropriate > 0 && <Badge tone="red"><FlagIcon className="inline h-3.5 w-3.5" /> {s.inappropriate}</Badge>}
                {s.fake > 0 && <Badge tone="amber"><FakeIcon className="inline h-3.5 w-3.5" /> {t("adm.unecht")} {s.fake}</Badge>}
                {(s.gated_runs ?? 0) > 0 && <Badge tone="amber">{t("adm.gated", { n: s.gated_runs! })}</Badge>}
                {s.likes > 0 && <Badge tone="slate"><HeartIcon className="inline h-3.5 w-3.5" filled /> {s.likes}</Badge>}
                {s.photos > 0 && <Badge tone="slate"><CameraIcon className="inline h-3.5 w-3.5" /> {s.photos}</Badge>}
                {s.flagged && <Badge tone="red">{t("adm.hidden")}</Badge>}
                {s.pumpfoil_override === false && <Badge tone="amber">{t("adm.sortedOutBadge")}</Badge>}
                {s.mod_ok && s.inappropriate > 0 && <Badge tone="green">{t("adm.approved")}</Badge>}
                {s.deleted && <Badge tone="slate">{t("adm.deletedBadge")}</Badge>}
              </div>
              <div className="flex shrink-0 flex-wrap gap-2">
                {s.deleted ? (
                  <Act tone="green" onClick={() => api.adminRestoreSession(s.session_id).then(() => upd(s.session_id, { deleted: false }))}>{t("adm.restore")}</Act>
                ) : (
                  <>
                    {s.flagged
                      ? <Act tone="green" onClick={() => api.adminApprove(s.session_id).then(() => upd(s.session_id, { flagged: false, mod_ok: true }))}>{t("adm.approve")}</Act>
                      : <Act tone="amber" confirm={t("adm.hideConfirm")} onClick={() => api.adminHideSession(s.session_id).then(() => upd(s.session_id, { flagged: true, mod_ok: false }))}>{t("adm.hide")}</Act>}
                    {s.fake > 0 && <Act tone="slate" onClick={() => api.adminDismiss(s.session_id, "fake").then(() => upd(s.session_id, { fake: 0 }))}>{t("adm.dismissFake")}</Act>}
                    {/* Verdacht (Physik-Gate) geprueft und in Ordnung: nimmt sie aus der Liste, aendert sonst
                        nichts (Jan, 04.10.2026 — den Knopf gab es bisher nur fuer versteckte Sessions). */}
                    {!s.flagged && !s.mod_ok && (s.gated_runs ?? 0) > 0 && (
                      <Act tone="green" onClick={() => api.adminApprove(s.session_id).then(() => upd(s.session_id, { mod_ok: true }))}>{t("adm.checkedOk")}</Act>
                    )}
                    {/* Aussortieren „wie vom Detektor" (sanft, kein Shadow-Ban) bzw. rückgängig. */}
                    {s.pumpfoil_override === false
                      ? <Act tone="green" onClick={() => api.adminSortOut(s.session_id, true).then((r) => upd(s.session_id, { pumpfoil_override: null, is_pumpfoil: r.is_pumpfoil }))}>{t("adm.unsortOut")}</Act>
                      : s.is_pumpfoil && <Act tone="amber" confirm={t("adm.sortOutConfirm")} onClick={() => api.adminSortOut(s.session_id).then(() => upd(s.session_id, { pumpfoil_override: false, is_pumpfoil: false, mod_ok: true }))}>{t("adm.sortOut")}</Act>}
                    <Act tone="red" confirm={t("adm.deleteSessionConfirm")} onClick={() => api.adminDeleteSession(s.session_id).then(() => upd(s.session_id, { deleted: true }))}>{t("adm.delete")}</Act>
                  </>
                )}
              </div>
              {s.reporters && s.reporters.length > 0 && (
                <div className="basis-full border-t border-slate-800 pt-2 text-[11px] text-slate-400">
                  {t("adm.reportedBy")}:{" "}
                  {s.reporters.map((r, i) => (
                    <span key={i} className="mr-3 inline-block">
                      {r.kind === "fake" ? <FakeIcon className="inline h-3 w-3 text-amber-400" /> : <FlagIcon className="inline h-3 w-3 text-red-400" />}{" "}
                      <span className="text-slate-300">{r.name || "—"}</span> <span className="text-slate-500">({fmtDate(r.at)})</span>
                    </span>
                  ))}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
      <div ref={sentinel} className="h-8" />
      {loading && <Spinner />}
    </div>
  );
}

function Act({ tone, onClick, confirm: confirmMsg, children }: { tone: "red" | "green" | "slate" | "amber"; onClick: () => Promise<unknown>; confirm?: string; children: React.ReactNode }) {
  const t = useT();
  // Solide Akzentfarben + weißer Text -> in beiden Themes lesbar (slate bleibt remappt).
  const c = { red: "bg-red-600 text-white hover:bg-red-700", green: "bg-emerald-600 text-white hover:bg-emerald-700", slate: "bg-slate-700 text-slate-200 hover:bg-slate-600", amber: "bg-amber-600 text-white hover:bg-amber-700" }[tone];
  return (
    <button
      onClick={() => { if (confirmMsg && !confirm(confirmMsg)) return; onClick().catch((e) => alert(t("adm.error") + e)); }}
      className={`rounded-lg px-3 py-1.5 text-xs font-medium ${c}`}
    >
      {children}
    </button>
  );
}

// ------------------------------------------------------------------- Users ----
const FILTER_KEYS = ["normal", "tester", "admin", "new"] as const;
const FED_FILTER_KEYS = ["fed_s2", "fed_s1", "fed_nein", "fed_offen"] as const;   // Federation-Zustimmung

function UsersTab() {
  const t = useT();
  const [sp, setSp] = useSearchParams();
  const query = sp.get("q") || "";
  const [q, setQ] = useState(query);
  useEffect(() => { setQ(query); }, [query]);
  const setQuery = (val: string) => {
    const n = new URLSearchParams(sp);
    if (val) n.set("q", val); else n.delete("q");
    setSp(n);
  };
  const [filter, setFilter] = useState<UserFilter>({ normal: true, tester: true, admin: true, new: true, fed_s2: true, fed_s1: true, fed_nein: true, fed_offen: true });
  const [sort, setSort] = useState<UserSort>("created");
  const [stat, setStat] = useState<StatKey | null>(null);
  const [total, setTotal] = useState<number | null>(null);
  const [act, setAct] = useState<AdminUserActivity | null>(null);
  const toggle = (k: keyof UserFilter) => setFilter((f) => ({ ...f, [k]: !f[k] }));
  const pickStat = (k: StatKey) => setStat((s) => (s === k ? null : k));  // Einzelauswahl: nochmal = aus
  const { items, setItems, loading, sentinel } = useInfinite<AdminUser>(
    (off) => api.adminUsers(query, 30, off, filter, sort, stat),
    [query, filter.normal, filter.tester, filter.admin, filter.new, filter.fed_s2, filter.fed_s1, filter.fed_nein, filter.fed_offen, sort, stat]);
  useEffect(() => {
    setTotal(null);
    api.adminUsersCount(query, filter, stat).then((r) => setTotal(r.total)).catch(() => {});
  }, [query, filter.normal, filter.tester, filter.admin, filter.new, filter.fed_s2, filter.fed_s1, filter.fed_nein, filter.fed_offen, stat]);
  useEffect(() => { api.adminUsersActivity().then(setAct).catch(() => {}); }, []);
  const upd = (id: number, patch: Partial<AdminUser>) =>
    setItems((prev) => prev.map((u) => (u.id === id ? { ...u, ...patch } : u)));
  return (
    <div>
      {([
        [["today", "adm.act.today", "text-brand-400"], ["week", "adm.act.week", "text-brand-400"], ["month", "adm.act.month", "text-brand-400"], ["total", "adm.act.total", "text-brand-400"]],
        [["new_today", "adm.act.newToday", "text-emerald-400"], ["new_week", "adm.act.newWeek", "text-emerald-400"], ["new_month", "adm.act.newMonth", "text-emerald-400"], ["inactive_week", "adm.act.inactive", "text-slate-400"]],
      ] as const).map((row, ri) => (
        <div key={ri} className={`grid grid-cols-2 gap-2 sm:grid-cols-4 ${ri === 0 ? "mb-2" : "mb-4"}`}>
          {row.map(([k, lbl, color]) => {
            const on = stat === k;
            return (
              <button key={k} onClick={() => pickStat(k as StatKey)} aria-pressed={on}
                className={`rounded-xl border px-3 py-[3px] text-center transition-colors ${on ? "border-brand-500 bg-brand-500/10 ring-1 ring-brand-500" : "border-slate-800 bg-slate-900/60 hover:border-slate-600"}`}>
                <div className={`text-base font-bold tabular-nums ${color}`}>{act ? act[k] : "…"}</div>
                <div className="text-[10px] text-slate-400">{t(lbl)}</div>
              </button>
            );
          })}
        </div>
      ))}
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q); }} className="flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("adm.searchUsers")}
            className="w-44 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-slate-100" />
          <button className="rounded-xl bg-slate-800 px-3 text-sm text-slate-200">{t("common.search")}</button>
        </form>
        {FILTER_KEYS.map((k) => (
          <label key={k} className="flex cursor-pointer select-none items-center gap-1.5 text-sm text-slate-300">
            <input type="checkbox" checked={filter[k]} onChange={() => toggle(k)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-brand-500 focus:ring-brand-500" />
            {t(`adm.filter.${k}`)}
          </label>
        ))}
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1 border-l border-slate-700 pl-3">
          <span className="text-xs text-slate-400">{t("adm.filter.fed")}</span>
          {FED_FILTER_KEYS.map((k) => (
            <label key={k} className="flex cursor-pointer select-none items-center gap-1.5 text-sm text-slate-300">
              <input type="checkbox" checked={filter[k] !== false} onChange={() => toggle(k)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-brand-500 focus:ring-brand-500" />
              {t(`adm.filter.${k}`)}
            </label>
          ))}
        </span>
        <label className="flex items-center gap-1.5 text-sm text-slate-300">
          <span className="text-xs text-slate-400">{t("adm.sortBy")}</span>
          <select value={sort} onChange={(e) => setSort(e.target.value as UserSort)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100">
            <option value="seen">{t("adm.sort.seen")}</option>
            <option value="created">{t("adm.sort.created")}</option>
            <option value="sessions">{t("adm.sort.sessions")}</option>
            <option value="id">{t("adm.sort.id")}</option>
          </select>
        </label>
        <span className="ml-auto text-xs text-slate-400">{total === null ? "…" : t("adm.foundCount", { count: total })}</span>
      </div>
      {items.length === 0 && !loading ? <Card className="p-8 text-center text-slate-300">{t("adm.noUsers")}</Card> : (
        <div className="space-y-2">
          {items.map((u) => (
            <UserRow key={u.id} u={u}
              upd={(patch) => upd(u.id, patch)}
              onRemove={() => setItems((p) => p.filter((x) => x.id !== u.id))} />
          ))}
        </div>
      )}
      <div ref={sentinel} className="h-8" />
      {loading && <Spinner />}
    </div>
  );
}

function UserRow({ u, upd, onRemove }: { u: AdminUser; upd: (p: Partial<AdminUser>) => void; onRemove: () => void }) {
  const t = useT();
  const [stats, setStats] = useState<OverallStats | null>(null);
  const [open, setOpen] = useState(false);
  const [edit, setEdit] = useState(false);
  const toggleStats = () => {
    setOpen((v) => !v);
    if (!stats) api.adminUserStats(u.id).then((r) => setStats(r.stats)).catch(() => {});
  };
  return (
    <Card className="p-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
        <div className="flex min-w-0 flex-1 items-center gap-3">
        {/* Profilbild fuehrt zur Foiler-Seite des Nutzers (Jan, 30.09.2026). */}
        <Link to={`/foiler/${u.id}`} title={u.display_name || undefined} className="shrink-0 rounded-full hover:ring-2 hover:ring-brand-400">
          <Avatar name={u.display_name} url={u.avatar_url} userId={u.id} link={false} size={36} />
        </Link>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium text-slate-100">
            {u.display_name || <span className="text-slate-400">{t("adm.noName")}</span>}
            {u.is_admin && <span className="ml-1"><Badge tone="green">{t("adm.adminBadge")}</Badge></span>}
            {u.blocked && <span className="ml-1"><Badge tone="red">{t("adm.blockedBadge")}</Badge></span>}
            {u.hidden && <span className="ml-1"><Badge tone="amber">{t("adm.testerBadge")}</Badge></span>}
            {u.social_allowed === false && <span className="ml-1"><Badge tone="red">🔞 Age-Gate{u.age_bracket ? ` ${u.age_bracket}` : ""}</Badge></span>}
            {u.social_allowed !== false && u.age_bracket != null && <span className="ml-1"><Badge tone="slate">{u.age_bracket}</Badge></span>}
            {u.new && <span className="ml-1"><NewBadge /></span>}
          </div>
          <div className="truncate text-[11px] text-slate-400">{u.email} · {t("adm.sessionsSince", { sessions: u.sessions, date: fmtDate(u.created_at) })}</div>
          <div className="truncate text-[11px] text-slate-500">
            {t("adm.lastSeen")}: {u.last_seen_at ? new Date(u.last_seen_at).toLocaleString(uiLocale()) : "–"}
          </div>
          {((u.watches?.length ?? 0) + (u.oauth?.length ?? 0) + (u.links?.length ?? 0)) > 0 && (
            <div className="mt-1 flex flex-wrap gap-1">
              {u.watches?.map((w, i) => (
                <span key={"w" + i} title={t("adm.watchTip")} className="rounded bg-slate-700 px-1.5 py-0.5 text-[10px] text-slate-200">
                  ⌚ {w.name}{w.version ? ` ${w.version}` : ""}
                </span>
              ))}
              {u.oauth?.map((p) => (
                <span key={"o" + p} title={t("adm.loginTip")} className="rounded bg-sky-400 px-1.5 py-0.5 text-[10px] capitalize text-sky-950">
                  🔑 {p}
                </span>
              ))}
              {u.links?.map((p) => (
                <span key={"l" + p} title={t("adm.importTip")} className="rounded bg-emerald-400 px-1.5 py-0.5 text-[10px] capitalize text-emerald-950">
                  ↔ {p}
                </span>
              ))}
            </div>
          )}
        </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={`/admin?tab=sessions&user=${u.id}`} className="rounded-lg bg-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-600">{t("adm.sessionsLink")}</Link>
          <button onClick={toggleStats} className="rounded-lg bg-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-600">{open ? t("adm.statsHide") : t("adm.statsShow")}</button>
          <button onClick={() => setEdit((v) => !v)} className={`rounded-lg px-3 py-1.5 text-xs font-medium ${edit ? "bg-brand-600 text-white hover:bg-brand-500" : "bg-slate-700 text-slate-200 hover:bg-slate-600"}`}>{edit ? t("adm.editClose") : t("adm.edit")}</button>
        </div>
      </div>
      {edit && (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-800 pt-3">
          <Act tone={u.blocked ? "green" : "red"} onClick={() => api.adminBlockUser(u.id, !u.blocked).then((r) => upd({ blocked: r.blocked }))}>{u.blocked ? t("adm.unblock") : t("adm.block")}</Act>
          <Act tone={u.hidden ? "green" : "amber"} onClick={() => api.adminHideUser(u.id, !u.hidden).then((r) => upd({ hidden: r.hidden }))}>{u.hidden ? t("adm.unhideUser") : t("adm.hideUser")}</Act>
          <Act tone="slate" onClick={() => api.adminSetAdmin(u.id, !u.is_admin).then((r) => upd({ is_admin: r.is_admin }))}>{u.is_admin ? t("adm.adminRevoke") : t("adm.adminGrant")}</Act>
          <Act tone="slate" onClick={async () => {
            const pw = prompt(t("adm.pwPrompt", { email: u.email }), "");
            if (!pw) return;
            if (pw.length < 8) { alert(t("adm.pwMin")); return; }
            return api.adminResetPassword(u.id, pw).then(() => alert(t("adm.pwSet", { email: u.email, pw })));
          }}>{t("adm.setPassword")}</Act>
          <Act tone="slate" onClick={async () => {
            const n = prompt(t("adm.namePrompt"), u.display_name || "");
            if (n === null) return;
            return api.adminSetUserName(u.id, n).then((r) => upd({ display_name: r.display_name }));
          }}>{t("adm.name")}</Act>
          {u.avatar_url && <Act tone="slate" onClick={() => api.adminRemoveAvatar(u.id).then(() => upd({ avatar_url: null }))}>{t("adm.removeAvatar")}</Act>}
          <Act tone="red" confirm={t("adm.deleteUserConfirm", { email: u.email })} onClick={() => api.adminDeleteUser(u.id).then(onRemove)}>{t("adm.delete")}</Act>
        </div>
      )}
      {open && stats && (
        <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-800 pt-3 text-center sm:grid-cols-6">
          {[
            [t("adm.st.sessions"), String(stats.count)],
            [t("adm.st.foilingKm"), stats.foiling_km.toFixed(1)],
            [t("adm.st.pumps"), String(stats.pumps)],
            [t("adm.st.runs"), String(stats.runs_total)],
            [t("adm.st.farRun"), stats.records.distance.value ? `${Math.round(stats.records.distance.value)} m` : "–"],
            [t("adm.st.topSpeed"), stats.records.speed.value ? `${(stats.records.speed.value * 3.6).toFixed(1)}` : "–"],
          ].map(([l, v]) => (
            <div key={l}><div className="text-sm font-bold tabular-nums text-brand-400">{v}</div><div className="text-[10px] uppercase text-slate-400">{l}</div></div>
          ))}
        </div>
      )}
    </Card>
  );
}

// Vorschau, die fuer die Oeffentlichkeit NICHT sichtbar ist (Medium gesperrt, im Warteraum, Konto versteckt/gesperrt):
// verschwommen, erst ein Klick zeigt sie (Jan 12.11.2026: „nicht sichtbare bilder auch in der vorschau ausblenden und
// nur bei klick drauf einblenden"). Sichtbare Vorschauen fuehren wie bisher per Klick zur Session.
function Vorschau({ src, verdeckt, sessionId, hoehe = "h-40" }: { src: string | null; verdeckt: boolean; sessionId: number; hoehe?: string }) {
  const t = useT();
  const [zeigen, setZeigen] = useState(false);
  const bild = src ? <img src={src} alt="" className={`${hoehe} w-full rounded object-cover ${verdeckt && !zeigen ? "scale-110 blur-xl" : ""}`} />
    : <span className={`flex ${hoehe} w-full items-center justify-center rounded bg-slate-800`}>Video</span>;
  if (verdeckt && !zeigen) {
    return (
      <button onClick={() => setZeigen(true)} className={`relative block ${hoehe} w-full overflow-hidden rounded`}>
        {bild}
        <span className="absolute inset-0 flex items-center justify-center bg-slate-900/40 px-2 text-center text-sm font-semibold text-white">{t("adm.vorschau.verdeckt")}</span>
      </button>
    );
  }
  return <Link to={`/sessions/${sessionId}`} className="block">{bild}</Link>;
}

// Medien-Uploads neuer Nutzer (Jan, 12.11.2026; server/app/medienfreigabe.py): Konten juenger als 7 Tage — ihre Fotos
// und Videos sieht nur der Uploader selbst, bis hier jemand freigibt. Direkt daneben: Nutzer verstecken (Shadow-Ban) oder sperren.
// Medien von schon versteckten/gesperrten Konten zaehlen nicht (die sieht ohnehin niemand) und stehen zugeklappt darunter.
function MediaPending() {
  const t = useT();
  const { data, setData } = useAsync(() => api.adminMediaPending(), []);
  const [erledigteZeigen, setErledigteZeigen] = useState(false);
  if (!data || data.length === 0) return null;
  const weg = (r: AdminMediaPending) => setData((d) => (d || []).filter((x) => !(x.art === r.art && x.id === r.id)));
  const nutzer = (uid: number, patch: Partial<AdminMediaPending["besitzer"]>) =>
    setData((d) => (d || []).map((x) => (x.besitzer.id === uid ? { ...x, besitzer: { ...x.besitzer, ...patch } } : x)));
  const tot = (r: AdminMediaPending) => r.besitzer.hidden || r.besitzer.blocked;
  const offen = data.filter((r) => !tot(r)), erledigt = data.filter(tot);
  const karte = (r: AdminMediaPending) => (
    <div key={`${r.art}-${r.id}`} className="rounded-lg border border-slate-700 p-2 text-sm">
      <Vorschau src={r.art === "photo" ? r.url : ytId(r.youtube_url) ? `/api/public/video-thumb/${ytId(r.youtube_url)}` : null}
        verdeckt={tot(r)} sessionId={r.session_id} />
      {r.youtube_url && <a href={r.youtube_url} target="_blank" rel="noopener noreferrer" className="mt-1 block truncate text-slate-400 underline">{r.youtube_url}</a>}
      <div className="mt-1 truncate">{r.besitzer.name || "—"}{r.spot ? ` · ${r.spot}` : ""}</div>
      <div className="text-slate-400">{t("adm.mediaPending.seit", { d: fmtDate(r.besitzer.seit) })}{r.besitzer.hidden ? ` · ${t("adm.mediaPending.versteckt")}` : ""}{r.besitzer.blocked ? ` · ${t("adm.mediaPending.gesperrt")}` : ""}</div>
      {/* Jan 12.11.2026: „schreib dazu ob es um den account oder nur das medium geht" — zwei beschriftete Zeilen */}
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="w-16 text-slate-400">{t("adm.mediaPending.zeileMedium")}</span>
        <Act tone="green" onClick={() => api.adminApproveMedia(r.art, r.id).then(() => weg(r))}>{t("adm.mediaPending.freigeben")}</Act>
        <Act tone="slate" onClick={() => api.adminBlockMedia(r.art, r.id, true).then(() => weg(r))}>{t("adm.mediaPending.mediumSperren")}</Act>
      </div>
      {(!r.besitzer.hidden || !r.besitzer.blocked) && (
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <span className="w-16 text-slate-400">{t("adm.mediaPending.zeileKonto")}</span>
          {!r.besitzer.hidden && <Act tone="amber" confirm={t("adm.mediaPending.versteckenConfirm")} onClick={() => api.adminHideUser(r.besitzer.id, true).then(() => nutzer(r.besitzer.id, { hidden: true }))}>{t("adm.mediaPending.verstecken")}</Act>}
          {!r.besitzer.blocked && <Act tone="red" confirm={t("adm.mediaPending.sperrenConfirm")} onClick={() => api.adminBlockUser(r.besitzer.id, true).then(() => nutzer(r.besitzer.id, { blocked: true }))}>{t("adm.mediaPending.sperren")}</Act>}
        </div>
      )}
    </div>
  );
  return (
    <Card className="mb-4 p-4">
      <h3 className="font-bold">{t("adm.mediaPending")} ({offen.length})</h3>
      <p className="mb-2 text-sm text-slate-400">{t("adm.mediaPending.hint")}</p>
      {offen.length > 0 && <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">{offen.map(karte)}</div>}
      {erledigt.length > 0 && (
        <div className="mt-3">
          <button className="text-sm underline" onClick={() => setErledigteZeigen(!erledigteZeigen)}>
            {t("adm.mediaPending.erledigt", { n: erledigt.length })}
          </button>
          {erledigteZeigen && <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">{erledigt.map(karte)}</div>}
        </div>
      )}
    </Card>
  );
}

// Gemeldete Medien (12.11.2026): Fotos UND verlinkte Videos, die Nutzer gemeldet haben; ab 3 Meldungen schon
// automatisch gesperrt. Hier sperren/entsperren und die Meldungen als erledigt markieren.
function MediaReports() {
  const t = useT();
  const { data, setData } = useAsync(() => api.adminMediaReports(), []);
  if (!data || data.length === 0) return null;
  const upd = (r: AdminMediaReport, patch: Partial<AdminMediaReport>) =>
    setData((d) => (d || []).map((x) => (x.art === r.art && x.id === r.id ? { ...x, ...patch } : x)));
  return (
    <Card className="mb-4 p-4">
      <h3 className="mb-2 font-bold">{t("adm.mediaReports")} ({data.length})</h3>
      <div className="space-y-2">
        {data.map((r) => (
          <div key={`${r.art}-${r.id}`} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-700 p-2 text-sm">
            <Link to={`/sessions/${r.session_id}`} className="shrink-0">
              {r.art === "photo" && r.url
                ? <img src={r.url} alt="" className={`h-14 w-14 rounded object-cover ${r.blocked ? "opacity-30 grayscale" : ""}`} />
                : <span className="flex h-14 w-14 items-center justify-center rounded bg-slate-800 text-xs">Video</span>}
            </Link>
            <div className="min-w-0 flex-1">
              <div className="truncate">{r.besitzer.name || "—"}{r.spot ? ` · ${r.spot}` : ""}</div>
              {r.youtube_url && <a href={r.youtube_url} target="_blank" rel="noopener noreferrer" className="block truncate text-slate-400 underline">{r.youtube_url}</a>}
              <div className="text-slate-400">{t("adm.mediaReports.melder", { n: r.report_count })}: {r.melder.map((m) => m.name || "—").join(", ")}</div>
            </div>
            <div className="flex gap-1.5">
              <Act tone={r.blocked ? "green" : "amber"} onClick={() => api.adminBlockMedia(r.art, r.id, !r.blocked).then((x) => upd(r, { blocked: x.blocked }))}>
                {r.blocked ? t("adm.unblockMedia") : t("adm.blockMedia")}
              </Act>
              <Act tone="slate" onClick={() => api.adminDismissMedia(r.art, r.id).then(() => setData((d) => (d || []).filter((x) => !(x.art === r.art && x.id === r.id))))}>
                {t("adm.mediaReports.erledigt")}
              </Act>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

// ------------------------------------------------------------------ Fotos ----
function PhotosTab() {
  const t = useT();
  // Fotos UND Videos (Jan 12.11.2026: „unten nur bilder und keine videos"), neueste zuerst
  const { items, setItems, loading, sentinel } = useInfinite<AdminMedium>(
    (off) => api.adminMediaList(30, off), []);
  const k = (m: AdminMedium) => `${m.art}-${m.id}`;
  const upd = (m: AdminMedium, patch: Partial<AdminMedium>) =>
    setItems((prev) => prev.map((x) => (k(x) === k(m) ? { ...x, ...patch } : x)));
  const nutzer = (uid: number, patch: Partial<AdminMedium>) =>
    setItems((prev) => prev.map((x) => (x.user_id === uid ? { ...x, ...patch } : x)));
  return (
    <div>
      <MediaPending />
      <MediaReports />
      {items.length === 0 && !loading ? <Card className="p-8 text-center text-slate-300">{t("adm.noPhotos")}</Card> : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {items.map((p) => (
            <Card key={k(p)} className="overflow-hidden p-0">
              <Vorschau src={p.art === "photo" ? p.url : ytId(p.youtube_url) ? `/api/public/video-thumb/${ytId(p.youtube_url)}` : null}
                sessionId={p.session_id} hoehe="h-36"
                verdeckt={!!(p.blocked || p.freigabe_offen || p.user_hidden || p.user_blocked)} />
              <div className="p-2 text-sm">
                {p.youtube_url && <a href={p.youtube_url} target="_blank" rel="noopener noreferrer" className="block truncate text-slate-400 underline">{p.youtube_url}</a>}
                <div className="truncate text-slate-300">{p.name || "—"}{p.spot ? ` · ${p.spot}` : ""}</div>
                <div className="text-slate-400">{[p.freigabe_offen && t("adm.medium.warteraum"), p.blocked && t("adm.medium.gesperrt"), p.user_hidden && t("adm.mediaPending.versteckt"), p.user_blocked && t("adm.mediaPending.gesperrt")].filter(Boolean).join(" · ")}</div>
                {/* Wie im Warteraum (Jan 12.11.2026): Zeile „Medium" und Zeile „Konto", damit klar ist, was gesperrt wird */}
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                  <span className="w-16 text-slate-400">{t("adm.mediaPending.zeileMedium")}</span>
                  {p.freigabe_offen && !p.blocked && <Act tone="green" onClick={() => api.adminApproveMedia(p.art, p.id).then(() => upd(p, { freigabe_offen: false }))}>{t("adm.mediaPending.freigeben")}</Act>}
                  <Act tone={p.blocked ? "green" : "slate"} onClick={() => api.adminBlockMedia(p.art, p.id, !p.blocked).then((r) => upd(p, { blocked: r.blocked }))}>
                    {p.blocked ? t("adm.unblockMedia") : t("adm.mediaPending.mediumSperren")}
                  </Act>
                  {p.art === "photo" && <Act tone="red" confirm={t("adm.deletePhotoConfirm")} onClick={() => api.adminDeletePhoto(p.id).then(() => setItems((prev) => prev.filter((x) => k(x) !== k(p))))}>{t("adm.delete")}</Act>}
                </div>
                {(!p.user_hidden || !p.user_blocked) && (
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="w-16 text-slate-400">{t("adm.mediaPending.zeileKonto")}</span>
                    {!p.user_hidden && <Act tone="amber" confirm={t("adm.mediaPending.versteckenConfirm")} onClick={() => api.adminHideUser(p.user_id, true).then(() => nutzer(p.user_id, { user_hidden: true }))}>{t("adm.mediaPending.verstecken")}</Act>}
                    {!p.user_blocked && <Act tone="red" confirm={t("adm.mediaPending.sperrenConfirm")} onClick={() => api.adminBlockUser(p.user_id, true).then(() => nutzer(p.user_id, { user_blocked: true }))}>{t("adm.mediaPending.sperren")}</Act>}
                  </div>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
      <div ref={sentinel} className="h-8" />
      {loading && <Spinner />}
    </div>
  );
}

// --------------------------------------------------------------- Feedback ----
// „Rate this analysis" (22.10.2026): alle Bewertungen, neueste zuerst. Echte Laufzahl gegen unsere
// Zahl beim Bewerten (Schnappschuss) — die Abweichung ist das Interessante fuer die Lauferkennung.
function BewertungenTab() {
  const t = useT();
  const [erledigte, setErledigte] = useState(false);
  const { data, error, setData } = useAsync(() => api.adminBewertungen(erledigte), [erledigte]);
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  const setzen = (b: AdminBewertung, status: BewertungStatus) => {
    // erledigt: interne Notiz. Zurueck an Fahrer: Nachricht an ihn (1:1 + an seiner Bewertung), Pflicht.
    let notiz: string | undefined, antwort: string | undefined;
    if (status === "erledigt") {
      notiz = window.prompt(t("adm.bewNotiz"), b.status_notiz) ?? undefined;
      if (notiz === undefined) return Promise.resolve();
    } else if (status === "rueckfrage") {
      antwort = window.prompt(t("adm.bewAntwort"), b.antwort_fahrer)?.trim() || undefined;
      if (!antwort) return Promise.resolve();
    }
    return api.adminBewertungStatus(b.id, status, notiz, antwort).then((r) => setData({
      anzahl_erledigt: data.anzahl_erledigt + (r.status === "erledigt" ? 1 : 0) - (b.status === "erledigt" ? 1 : 0),
      bewertungen: data.bewertungen
        .map((x) => (x.id === b.id ? { ...x, status: r.status, status_notiz: r.status_notiz, antwort_fahrer: r.antwort_fahrer } : x))
        .filter((x) => erledigte || x.status !== "erledigt"),
    }));
  };
  const loeschen = (b: AdminBewertung) => api.adminBewertungLoeschen(b.id).then(() => setData({
    anzahl_erledigt: data.anzahl_erledigt - (b.status === "erledigt" ? 1 : 0),
    bewertungen: data.bewertungen.filter((x) => x.id !== b.id),
  }));
  return (
    <div className="space-y-2">
      <label className="flex items-center justify-end gap-2 text-sm text-slate-300">
        <input type="checkbox" checked={erledigte} onChange={(e) => setErledigte(e.target.checked)} />
        {t("adm.bewZeigeErledigt", { n: data.anzahl_erledigt })}
      </label>
      {data.bewertungen.length === 0 && <Card className="p-8 text-center text-slate-300">{t("adm.noBewertungen")}</Card>}
      {data.bewertungen.map((b) => {
        const a = b.antworten;
        const s = b.schnappschuss as { laeufe?: number | null; pumps?: number | null; algo?: string | null; geraet?: string | null; app?: string | null };
        const teile: string[] = [];
        if (a.laeufe) teile.push(`${t("rate.runs")}: ${t(`rate.runs.${a.laeufe}`)}`);
        if (a.laeufe_echt != null) teile.push(`${t("rate.runsReal")} ${a.laeufe_echt} (${t("adm.bewWir")} ${s.laeufe ?? "?"})`);
        if (a.pumps) teile.push(`${t("rate.pumps")}: ${t(`rate.pumps.${a.pumps}`)} (${s.pumps ?? "?"})`);
        if (a.tempo_ok != null) teile.push(`${t("rate.speedOk")} ${a.tempo_ok ? t("rate.yes") : t("rate.no")}`);
        if (a.probleme != null) teile.push(`${t("rate.problems")} ${a.probleme ? t("rate.yes") : t("rate.no")}${(a.probleme_art ?? []).length ? ": " + (a.probleme_art ?? []).map((k) => t(`rate.prob.${k}`)).join(", ") : ""}`);
        return (
          <Card key={b.id} className={`p-3 ${b.status === "erledigt" ? "opacity-60" : b.status === "rueckfrage" ? "border-amber-500/50" : ""}`}>
            <div className="mb-1 flex flex-wrap items-baseline gap-2 text-xs text-slate-400">
              <span className="font-medium text-brand-600 dark:text-brand-300">{b.name ?? `u${b.user_id}`}</span>
              <span>u{b.user_id}{b.sprache ? ` · ${b.sprache}` : ""}</span>
              <a href={`/sessions/${b.session_id}`} className="underline hover:text-slate-200">#{b.session_id}</a>
              <span>{b.gefahren ? new Date(b.gefahren).toLocaleDateString(uiLocale()) : ""}</span>
              <span>{b.aktualisiert ? new Date(b.aktualisiert).toLocaleString(uiLocale()) : ""}</span>
              <span>{[s.geraet, s.app, s.algo].filter(Boolean).join(" · ")}</span>
              {b.status !== "offen" && (
                <span className="rounded bg-slate-800 px-1.5 py-0.5 font-medium text-amber-700 dark:text-amber-300">{t(`adm.bewStatus.${b.status}`)}</span>
              )}
            </div>
            {a.sterne != null && (
              <div className="mb-1 flex text-brand-400">
                {Array.from({ length: 5 }, (_, i) => <StarIcon key={i} className="h-4 w-4" filled={i < (a.sterne ?? 0)} />)}
              </div>
            )}
            {teile.length > 0 && <ul className="text-sm text-slate-200">{teile.map((x, i) => <li key={i}>{x}</li>)}</ul>}
            {b.kommentar && <div className="mt-1 whitespace-pre-wrap text-sm text-slate-100">„{b.kommentar}“</div>}
            {b.status_notiz && <div className="mt-1 text-sm text-slate-300">{t("adm.bewNotizLabel")} {b.status_notiz}</div>}
            {b.antwort_fahrer && <div className="mt-1 whitespace-pre-wrap text-sm text-slate-300">{t("adm.bewAntwortLabel")} {b.antwort_fahrer}</div>}
            <div className="mt-2 flex flex-wrap gap-2">
              {b.status !== "erledigt" && <Act tone="green" onClick={() => setzen(b, "erledigt")}>{t("adm.bewErledigt")}</Act>}
              {b.status !== "rueckfrage" && <Act tone="amber" onClick={() => setzen(b, "rueckfrage")}>{t("adm.bewRueckfrage")}</Act>}
              {b.status !== "offen" && <Act tone="slate" onClick={() => setzen(b, "offen")}>{t("adm.bewOffen")}</Act>}
              <Act tone="red" confirm={t("adm.bewLoeschenConfirm")} onClick={() => loeschen(b)}>{t("adm.bewLoeschen")}</Act>
            </div>
          </Card>
        );
      })}
    </div>
  );
}

// Supporter (23.10.2026): wer uns wann geholfen hat (Tabelle feedback_beitraege, alle Quellen), Badge-Stufe,
// Beitraege je Nutzer ansehen/loeschen und von Hand nachtragen (Mail, Test, GitHub …). Nur Deutsch (Admin).
function SupporterTab() {
  const t = useT();
  const { data, error, reload } = useAsync(() => api.adminSupporter());
  const [nurSichtbar, setNurSichtbar] = useState(true);
  const [offen, setOffen] = useState<number | null>(null);
  const [details, setDetails] = useState<{ id: number; quelle: string; at: string; notiz: string }[]>([]);
  const [neu, setNeu] = useState({ user_id: "", quelle: "mail", notiz: "", am: "" });
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  const zeigen = (uid: number) => {
    if (offen === uid) { setOffen(null); return; }
    setOffen(uid); setDetails([]);
    api.adminSupporterNutzer(uid).then(setDetails).catch(() => {});
  };
  const rows = data.nutzer.filter((r) => !nurSichtbar || r.sichtbar);
  const stufen = [1, 2, 3].map((n) => data.nutzer.filter((r) => r.stufe === n).length);
  return (
    <div className="space-y-3">
      <Card className="space-y-1 p-3 text-sm text-slate-300">
        <div className="text-base font-semibold text-slate-100">
          {stufen[0] + stufen[1] + stufen[2]} Supporter sichtbar
          <span className="ml-2 text-sm font-normal text-slate-400">von {data.nutzer.length} Nutzern mit Beiträgen · {rows.length} in der Liste</span>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span>Sichtbar bei Beitrag in den letzten {data.fenster_tage} Tagen, Stufe nach Beitragstagen im Jahr:</span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap"><SupporterBadge stufe={1} /> ab 1 ({stufen[0]})</span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap"><SupporterBadge stufe={2} /> ab {data.stufen["2"]} ({stufen[1]})</span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap"><SupporterBadge stufe={3} /> ab {data.stufen["3"]} ({stufen[2]})</span>
          <label className="ml-auto inline-flex items-center gap-1 whitespace-nowrap">
            <input type="checkbox" checked={nurSichtbar} onChange={(e) => setNurSichtbar(e.target.checked)} /> nur sichtbare
          </label>
        </div>
      </Card>
      <Card className="flex flex-wrap items-end gap-2 p-3 text-sm">
        <span className="font-medium text-slate-200">{t("adm.x.handNachtragen")}</span>
        <input className="w-20 rounded border border-slate-700 bg-slate-900 px-2 py-1" placeholder={t("adm.x.userId")} value={neu.user_id}
          onChange={(e) => setNeu({ ...neu, user_id: e.target.value })} />
        <select className="rounded border border-slate-700 bg-slate-900 px-2 py-1" value={neu.quelle}
          onChange={(e) => setNeu({ ...neu, quelle: e.target.value })}>
          {data.quellen.map((q) => <option key={q} value={q}>{q}</option>)}
        </select>
        <input className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-900 px-2 py-1" placeholder={t("adm.x.notizWas")} value={neu.notiz}
          onChange={(e) => setNeu({ ...neu, notiz: e.target.value })} />
        <input type="date" className="rounded border border-slate-700 bg-slate-900 px-2 py-1" value={neu.am}
          onChange={(e) => setNeu({ ...neu, am: e.target.value })} />
        <Act tone="green" onClick={() => api.adminSupporterHinzu({ user_id: Number(neu.user_id), quelle: neu.quelle, notiz: neu.notiz, am: neu.am || undefined })
          .then(() => { setNeu({ ...neu, notiz: "" }); reload(); })}>{t("adm.x.eintragen")}</Act>
      </Card>
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
              <th className="px-3 py-2">{t("adm.x.badge")}</th><th className="px-3 py-2">{t("adm.x.nutzer")}</th><th className="px-3 py-2">{t("adm.x.tageJahr")}</th>
              <th className="px-3 py-2">{t("adm.x.beitraege")}</th><th className="px-3 py-2">{t("adm.x.zuletzt")}</th><th className="px-3 py-2">{t("adm.x.quellen")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (<Fragment key={r.user_id}>
              <tr onClick={() => zeigen(r.user_id)} className="cursor-pointer border-b border-slate-800/50 hover:bg-slate-800/50">
                <td className="px-3 py-2">{r.stufe ? <SupporterBadge stufe={r.stufe} size={18} /> : <span className="text-slate-500">–</span>}</td>
                <td className="px-3 py-2"><a href={`/foiler/${r.user_id}`} onClick={(e) => e.stopPropagation()} className="underline">{r.name ?? "?"}</a> <span className="text-slate-500">u{r.user_id}</span></td>
                <td className="px-3 py-2 tabular-nums">{r.tage_jahr}</td>
                <td className="px-3 py-2 tabular-nums">{r.beitraege}</td>
                <td className="px-3 py-2 tabular-nums">{r.zuletzt ? new Date(r.zuletzt).toLocaleDateString(uiLocale()) : "–"}</td>
                <td className="px-3 py-2 text-xs text-slate-400">{Object.entries(r.quellen).map(([q, n]) => `${q} ${n}`).join(" · ")}</td>
              </tr>
              {offen === r.user_id && (
                <tr className="border-b border-slate-800/50 bg-slate-900/60">
                  <td colSpan={6} className="px-3 py-2">
                    {details.length === 0 ? <Spinner /> : (
                      <ul className="space-y-1 text-xs text-slate-300">
                        {details.map((d) => (
                          <li key={d.id} className="flex items-start gap-2">
                            <span className="w-20 shrink-0 tabular-nums">{new Date(d.at).toLocaleDateString(uiLocale())}</span>
                            <span className="w-20 shrink-0 font-medium text-slate-200">{d.quelle}</span>
                            <span className="min-w-0 flex-1 truncate">{d.notiz}</span>
                            <Act tone="red" confirm={t("adm.x.beitragLoeschen")} onClick={() => api.adminSupporterWeg(d.id)
                              .then(() => { setDetails(details.filter((x) => x.id !== d.id)); reload(); })}>×</Act>
                          </li>
                        ))}
                      </ul>
                    )}
                  </td>
                </tr>
              )}
            </Fragment>))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

function FeedbackTab() {
  const t = useT();
  const { data, error, setData } = useAsync<AdminFeedback[]>(() => api.adminFeedback());
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  if (data.length === 0) return <Card className="p-8 text-center text-slate-300">{t("adm.noFeedback")}</Card>;
  return (
    <div className="space-y-2">
      <div className="flex justify-end">
        <Act tone="red" confirm={t("adm.feedbackDelAllConfirm", { n: data.filter((x) => !x.starred).length })}
          onClick={() => api.adminDeleteAllFeedback().then(() => setData((data ?? []).filter((x) => x.starred)))}>
          {t("adm.feedbackDelAll")}
        </Act>
      </div>
      {data.map((f) => (
        <Card key={f.id} className={`flex items-start gap-3 p-3 ${f.starred ? "border-amber-500/50" : ""}`}>
          <div className="min-w-0 flex-1">
            <div className="mb-1 flex flex-wrap items-baseline gap-2 text-xs text-slate-400">
              <span className="font-medium text-brand-600 dark:text-brand-300">{f.name}</span>
              <span>{f.at ? new Date(f.at).toLocaleString(uiLocale()) : ""}</span>
              {f.url && <a href={f.url} className="truncate text-slate-400 underline hover:text-slate-200">{f.url}</a>}
            </div>
            <div className="whitespace-pre-wrap text-sm text-slate-100">{f.text}</div>
            {/* Anhaenge: Bilder als Vorschau, Logs als Download. Beides laeuft ueber die
                Admin-Route — die Dateien liegen NICHT unter /media. */}
            {(f.attachments?.length ?? 0) > 0 && (
              <div className="mt-2 flex flex-wrap items-start gap-2">
                {f.attachments!.map((a) => <Anhang key={a.id} a={a} />)}
              </div>
            )}
          </div>
          {/* ⭐ Testimonial-Archiv: überlebt „Alle löschen"; vor öffentlicher Nutzung Autor fragen. */}
          <button
            onClick={() => api.adminStarFeedback(f.id, !f.starred)
              .then((r) => setData((data ?? []).map((x) => (x.id === f.id ? { ...x, starred: r.starred } : x))))}
            title={t("adm.feedbackStarTitle")}
            className={`rounded-lg px-2 py-1.5 text-base leading-none ${f.starred ? "bg-amber-500/20" : "bg-slate-800 opacity-50 hover:opacity-100"}`}
          >
            {f.starred ? "⭐" : "☆"}
          </button>
          <Act tone="red" confirm={t("adm.feedbackDelConfirm")}
            onClick={() => api.adminDeleteFeedback(f.id).then(() => setData((data ?? []).filter((x) => x.id !== f.id)))}>
            {t("adm.delete")}
          </Act>
        </Card>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------- Chat ----
function ChatModTab() {
  const t = useT();
  const [rows, setRows] = useState<(ChatMsg & { scope: string })[] | null>(null);
  const reload = () => api.chatReported().then(setRows).catch(() => setRows([]));
  useEffect(() => { reload(); }, []);
  if (!rows) return <Spinner />;
  if (rows.length === 0) return <Card className="p-8 text-center text-slate-300">{t("adm.chat.none")}</Card>;

  const hide = (id: number, hidden: boolean) =>
    api.chatHide(id, hidden).then(() => setRows((r) => r && r.map((m) => m.id === id ? { ...m, hidden } : m))).catch(() => {});
  const dismiss = (id: number) =>
    api.chatDismissReports(id).then(() => setRows((r) => r && r.filter((m) => m.id !== id))).catch(() => {});
  const readonly = (uid: number, name: string | null) => {
    if (!confirm(t("chat.readonlyConfirm", { name: name || "?" }))) return;
    api.chatSetReadonly(uid, true).then(() => alert(t("adm.chat.readonlyDone"))).catch(() => {});
  };

  return (
    <div className="space-y-2">
      {rows.map((m) => (
        <Card key={m.id} className={`p-3 ${m.hidden ? "opacity-60" : ""}`}>
          <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="font-medium text-slate-200">{m.name || "—"}</span>
            <span>· {m.scope}</span>
            <span className="inline-flex items-center gap-1 text-amber-400"><FlagIcon className="h-3.5 w-3.5" /> {m.report_count}</span>
            {m.hidden && <span className="rounded bg-slate-700/50 px-1.5 text-slate-300">{t("adm.chat.hidden")}</span>}
            <span className="ml-auto">{m.created_at ? new Date(m.created_at).toLocaleString(uiLocale()) : ""}</span>
          </div>
          <p className="mb-2 whitespace-pre-wrap break-words text-sm text-slate-100">{m.text}</p>
          <div className="flex flex-wrap gap-2 text-xs">
            {m.hidden ? (
              <button onClick={() => hide(m.id, false)} className="rounded-lg bg-emerald-600/20 px-2.5 py-1 text-emerald-700 hover:bg-emerald-600/30 dark:text-emerald-300">{t("chat.unhide")}</button>
            ) : (
              <button onClick={() => hide(m.id, true)} className="rounded-lg bg-amber-600/20 px-2.5 py-1 text-amber-700 hover:bg-amber-600/30 dark:text-amber-300">{t("chat.hide")}</button>
            )}
            <button onClick={() => readonly(m.user_id, m.name)} className="rounded-lg bg-red-500/10 px-2.5 py-1 text-red-700 hover:bg-red-500/20 dark:bg-red-950/40 dark:text-red-300 dark:hover:bg-red-950/70">{t("chat.readonly")}</button>
            <button onClick={() => dismiss(m.id)} className="rounded-lg bg-slate-500/10 px-2.5 py-1 text-slate-300 hover:bg-slate-500/20">{t("adm.chat.dismiss")}</button>
          </div>
        </Card>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ Audit ----
function AuditTab() {
  const t = useT();
  const { data, error } = useAsync<AdminAuditEntry[]>(() => api.adminAudit());
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  if (data.length === 0) return <Card className="p-8 text-center text-slate-300">{t("adm.noActions")}</Card>;
  return (
    <div className="space-y-1">
      {data.map((a) => (
        <div key={a.id} className="flex items-baseline gap-2 rounded-lg bg-slate-900 px-3 py-1.5 text-xs">
          <span className="shrink-0 text-slate-400">{a.at ? new Date(a.at).toLocaleString(uiLocale()) : ""}</span>
          <span className="shrink-0 font-medium text-brand-600 dark:text-brand-300">{a.admin}</span>
          <span className="text-slate-200">{a.action}</span>
          <span className="text-slate-400">{a.target_type}#{a.target_id}{a.detail ? ` (${a.detail})` : ""}</span>
        </div>
      ))}
    </div>
  );
}

function SpotNotesModeration() {
  const t = useT();
  const [scope, setScope] = useState<"reported" | "all">("reported");
  const { data, error, reload } = useAsync(() => api.adminSpotNotes(scope), [scope]);
  if (error || !data) return null;
  if (scope === "reported" && data.length === 0) {
    return (
      <div className="mb-3 text-xs text-slate-400">
        {t("adm.spotnote.none")}{" "}
        <button onClick={() => setScope("all")} className="underline">{t("adm.spotnote.showAll")}</button>
      </div>
    );
  }
  return (
    <div className="mb-4 rounded-lg border border-slate-700 p-3">
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-100">
        {t("adm.spotnote.title")}
        <span className="text-xs font-normal text-slate-400">({data.length})</span>
        <button onClick={() => setScope(scope === "all" ? "reported" : "all")}
          className="ml-auto rounded bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700">
          {scope === "all" ? t("adm.spotnote.onlyReported") : t("adm.spotnote.showAll")}
        </button>
      </div>
      <div className="space-y-2">
        {data.map((n) => (
          <div key={n.id} className="rounded bg-slate-800 p-2 text-sm">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <span className="text-slate-200">{n.spot ?? n.spot_id}</span>
              <span>· {n.name ?? n.user_id}</span>
              {n.updated_at && <span>· {new Date(n.updated_at).toLocaleDateString(uiLocale())}</span>}
              {n.reports > 0 && <span className="text-red-600 dark:text-red-300">· {n.reports}× {t("adm.spotnote.reported")}</span>}
              {n.hidden && <span className="text-amber-700 dark:text-amber-300">· {t("adm.spotnote.hidden")}</span>}
              {n.mod_ok && <span className="text-emerald-700 dark:text-emerald-300">· {t("adm.spotnote.checked")}</span>}
              <button onClick={() => api.adminSpotNoteOk(n.id).then(reload)}
                className="ml-auto rounded bg-brand-500 px-2 py-1 font-semibold text-slate-950">{t("adm.approve")}</button>
              <button onClick={() => { if (confirm(t("adm.spotnote.deleteConfirm"))) api.adminSpotNoteDelete(n.id).then(reload); }}
                className="rounded bg-slate-700 px-2 py-1 text-red-600 dark:text-red-300">{t("adm.delete")}</button>
            </div>
            {n.text && <p className="mt-1 whitespace-pre-wrap text-slate-200">{n.text}</p>}
            {n.photos.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1">
                {n.photos.map((u) => <img key={u} src={u} alt="" className="h-16 w-16 rounded object-cover" />)}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function SpotsTab() {
  const t = useT();
  const { data, error, reload } = useAsync(() => api.adminSpots(), []);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [into, setInto] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  if (error) return <ErrorBox message={error} />;
  if (!data) return <Spinner />;
  const selIds = [...sel];
  const toggle = (id: number) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  async function merge() {
    if (into == null || selIds.filter((i) => i !== into).length === 0) return;
    setBusy(true);
    try { await api.adminMergeSpots(into, selIds); setSel(new Set()); setInto(null); reload(); }
    finally { setBusy(false); }
  }
  async function rename(id: number, cur: string | null) {
    const name = prompt(t("adm.spot.renamePrompt"), cur ?? "");
    if (name == null || !name.trim()) return;
    await api.adminRenameSpot(id, name.trim()); reload();
  }
  return (
    <div>
      {/* Gemeldete Spot-Beschreibungen zuerst: eine einzige Meldung blendet sie sofort aus,
          also darf die Liste nicht in einem Nebentab versauern. */}
      <SpotNotesModeration />
      {selIds.length >= 2 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg bg-slate-800 p-2 text-sm">
          <span>{t("adm.spot.mergeSel", { n: selIds.length })}</span>
          <select value={into ?? ""} onChange={(e) => setInto(e.target.value ? Number(e.target.value) : null)}
            className="rounded bg-slate-900 px-2 py-1 text-slate-100">
            <option value="">{t("adm.spot.mergeTarget")}</option>
            {selIds.map((id) => <option key={id} value={id}>{data.find((s) => s.id === id)?.name ?? id}</option>)}
          </select>
          <button onClick={merge} disabled={busy || into == null}
            className="rounded bg-brand-500 px-3 py-1 font-semibold text-slate-950 disabled:opacity-50">{t("adm.spot.merge")}</button>
        </div>
      )}
      <div className="space-y-1">
        {data.map((s) => (
          <div key={s.id} className="flex items-center gap-2 rounded-lg bg-slate-900 px-3 py-2 text-sm">
            <input type="checkbox" checked={sel.has(s.id)} onChange={() => toggle(s.id)} className="accent-brand-500" />
            <span className="min-w-0 truncate font-medium">{s.name ?? "—"}</span>
            <span className="shrink-0 text-xs text-slate-500">#{s.id} · {s.name_source ?? "?"}{s.water ? ` · ${s.water}` : ""}</span>
            <span className="ml-auto shrink-0 tabular-nums text-slate-400">{s.sessions}</span>
            <button onClick={() => rename(s.id, s.name)} className="shrink-0 rounded bg-slate-800 px-2 py-1 text-xs hover:bg-slate-700">{t("adm.spot.rename")}</button>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---- Sportart-Klassifikation: WIDERSPRÜCHE (docs/sport-classification.md) ----
// Hier stehen ausschließlich Fälle, in denen der Besitzer sagt „war doch Pumpfoiling" (Jan: „sonst
// will ich damit nichts zu tun haben"). Sessions, die bloß auf die Zuordnung durch den Besitzer
// warten, tauchen NICHT auf — das klärt er selbst. Anders als der Besitzer sieht der Admin, WER
// gemeldet hat und was sie geschrieben haben; genau dafür ist diese Seite da.
function ClassifyTab() {
  const t = useT();
  const [rows, setRows] = useState<Record<string, any>[] | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const load = () => api.adminClassificationQueue().then(setRows).catch(() => setRows([]));
  useEffect(() => { load(); }, []);
  const act = (id: number, fn: () => Promise<unknown>) => {
    setBusy(id);
    fn().then(load).catch(() => {}).finally(() => setBusy(null));
  };
  if (!rows) return <Spinner />;
  if (rows.length === 0) return <Card className="p-6 text-sm text-slate-300">{t("adm.cls.none")}</Card>;
  return (
    <div className="space-y-3">
      {rows.map((r) => (
        <Card key={r.session_id} className="p-4">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <Link to={`/sessions/${r.session_id}`} className="font-semibold text-brand-700 hover:underline dark:text-brand-300">
              #{r.session_id}
            </Link>
            <span className="text-sm text-slate-300">{r.name}</span>
            <span className="text-sm text-slate-400">{r.spot ?? "—"}</span>
            {r.appeal_text && (
              <span className="rounded bg-amber-500/15 px-2 py-0.5 text-sm text-amber-800 dark:text-amber-200">
                {t("adm.cls.appeal")}
              </span>
            )}
          </div>
          {/* Entscheidungshilfe: was sagt der Detektor, was sagen die Melder? */}
          <p className="text-sm text-slate-300">
            {t("adm.cls.detector", { detection: r.detection ?? "—", runs: r.num_runs ?? 0,
              speed: r.max_speed ? (r.max_speed * 3.6).toFixed(1) : "—" })}
          </p>
          {r.appeal_text && <p className="mt-1 text-sm italic text-slate-200">„{r.appeal_text}"</p>}
          <ul className="mt-1 space-y-0.5 text-sm text-slate-400">
            {(r.flags ?? []).map((f: any) => (
              <li key={f.user_id}>{f.name}{f.note ? `: „${f.note}"` : ""}</li>
            ))}
          </ul>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button disabled={busy === r.session_id}
              onClick={() => act(r.session_id, () => api.adminKeepPumpfoil(r.session_id))}
              className="rounded-lg bg-brand-500 px-2.5 py-1.5 text-sm text-slate-950 hover:bg-brand-400 disabled:opacity-40">
              {t("adm.cls.keep")}
            </button>
            <select value="" disabled={busy === r.session_id}
              onChange={(e) => { const v = e.target.value; if (v) act(r.session_id, () => api.setClassification(r.session_id, { sport: v })); }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100">
              <option value="">{t("adm.cls.setSport")}</option>
              {sortiereSports(SPORTS.filter((k) => k !== "pumpfoil"), t).map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
            </select>
            <select value="" disabled={busy === r.session_id}
              onChange={(e) => { const v = e.target.value; if (v) act(r.session_id, () => api.setClassification(r.session_id, { data_quality: v })); }}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100">
              <option value="">{t("adm.cls.setQuality")}</option>
              {DATA_QUALITY.filter((k) => k !== "ok").map((k) => <option key={k} value={k}>{t(`cls.dq.${k}`)}</option>)}
            </select>
          </div>
        </Card>
      ))}
    </div>
  );
}

// ---- Alle „Sieht nicht nach Pumpfoil aus"-Meldungen (Missbrauchs-Blick) ----
// Seit EINE Meldung genügt (Jan, 2026-07-27), ist das der Ausgleich: jede Meldung ist hier mit Melder
// sichtbar, „Meldungen insgesamt" macht Serien-Melder sofort erkennbar, und wer stört, verliert die
// Funktion. Die Meldungen selbst bleiben beim Sperren stehen — sie können ja berechtigt gewesen sein.
function FlagsTab() {
  const t = useT();
  const [rows, setRows] = useState<Record<string, any>[] | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const load = () => api.adminSessionFlags().then(setRows).catch(() => setRows([]));
  useEffect(() => { load(); }, []);
  if (!rows) return null;
  // Erledigte NICHT mehr in der Hauptliste: sobald die Zuordnung entschieden ist, ist die Meldung
  // abgearbeitet und verstopft nur den Blick auf das Offene (Jan, 29.07.). Sie bleibt aber
  // erreichbar -- als Melde-Historie ist sie der Missbrauchs-Blick, und Serien-Melder erkennt man
  // nur, wenn die alten Meldungen nicht verschwinden.
  const open = rows.filter((r) => r.needs_classification);
  const done = rows.filter((r) => !r.needs_classification);
  const flagRow = (r: Record<string, any>) => (
            <Card key={r.id} className="flex flex-wrap items-center gap-2 p-3 text-sm">
              <Link to={`/sessions/${r.session_id}`} className="text-brand-700 hover:underline dark:text-brand-300">
                #{r.session_id}
              </Link>
              <span className="text-slate-400">{r.owner?.name ?? "—"}</span>
              <span className="text-slate-200">
                {t("adm.flags.by", { name: r.by?.name ?? "—", n: r.by?.flags_total ?? 0 })}
              </span>
              {r.note && <span className="italic text-slate-400">„{r.note}"</span>}
              {r.needs_classification && (
                <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-800 dark:text-amber-200">
                  {t("cls.needsBadge")}
                </span>
              )}
              {r.by?.flag_blocked && (
                <span className="rounded bg-red-500/15 px-2 py-0.5 text-red-700 dark:text-red-300">
                  {t("adm.flags.blocked")}
                </span>
              )}
              <button disabled={busy === r.by?.id}
                onClick={() => {
                  setBusy(r.by.id);
                  api.adminFlagBlock(r.by.id, !r.by.flag_blocked).then(load).catch(() => {}).finally(() => setBusy(null));
                }}
                className="ml-auto rounded-lg bg-slate-800 px-2.5 py-1 text-slate-200 hover:bg-slate-700 disabled:opacity-40">
                {r.by?.flag_blocked ? t("adm.flags.unblock") : t("adm.flags.block")}
              </button>
            </Card>
  );
  return (
    <div className="mt-6">
      <h3 className="mb-2 font-semibold">{t("adm.flags.title")}</h3>
      {open.length === 0 ? (
        <Card className="p-4 text-sm text-slate-300">{t("adm.flags.none")}</Card>
      ) : (
        <div className="space-y-2">{open.map(flagRow)}</div>
      )}
      {done.length > 0 && (
        <details className="mt-3">
          <summary className="cursor-pointer text-sm text-slate-300">
            {t("adm.flags.doneToggle", { n: done.length })}
          </summary>
          <div className="mt-2 space-y-2">{done.map(flagRow)}</div>
        </details>
      )}
    </div>
  );
}

// ---- Sportart JE NUTZER (docs/sport-classification.md) ----
// Für die Nutzer, die auf die Bitte „bitte richtig zuordnen" schlicht nicht reagieren. Bisher musste
// Jan dafür in die Datenbank. DREI GETRENNTE Knöpfe, weil es drei verschiedene Dinge sind:
//   * Profil-Standard -> wirkt nur für KÜNFTIGE Sessions
//   * offene Aufforderungen auflösen -> wirkt nur auf die BESTEHENDEN Sessions mit Aufforderung
//   * alle Sessions setzen -> alle bestehenden Sessions OHNE menschliches Urteil, auch wenn nie
//     jemand gemeldet hat (der Fall, den „Offene auflösen" nicht erreichen konnte)
// Die Anzahl steht VOR dem Klick am Knopf, damit niemand blind eine Massenänderung auslöst.
function UserSportTab() {
  const t = useT();
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [rows, setRows] = useState<AdminUserSport[] | null>(null);
  const load = () => api.adminUserSport(term || undefined).then(setRows).catch(() => setRows([]));
  useEffect(() => { setRows(null); load(); }, [term]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="mt-8">
      <h3 className="mb-2 font-semibold">{t("adm.usport.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("adm.usport.hint")}</p>
      <form onSubmit={(e) => { e.preventDefault(); setTerm(q.trim()); }} className="mb-3 flex gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("adm.usport.search")}
          className="w-56 rounded-xl border border-slate-700 bg-white px-3 py-1.5 text-sm text-slate-100 dark:bg-slate-900" />
        <button className="rounded-xl bg-slate-800 px-3 text-sm text-slate-200 hover:bg-slate-300 dark:hover:bg-slate-700">
          {t("common.search")}
        </button>
      </form>
      {!rows ? <Spinner /> : rows.length === 0 ? (
        <Card className="p-4 text-sm text-slate-300">
          {term ? t("adm.usport.noMatch") : t("adm.usport.none")}
        </Card>
      ) : (
        <div className="space-y-2">
          {rows.map((u) => <UserSportRow key={u.id} u={u} onDone={load} />)}
        </div>
      )}
    </div>
  );
}

function UserSportRow({ u, onDone }: { u: AdminUserSport; onDone: () => void }) {
  const t = useT();
  const [sport, setSport] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const run = (fn: () => Promise<unknown>, done: (r: any) => string) => {
    setBusy(true); setMsg(null);
    fn().then((r) => { setMsg(done(r)); onDone(); })
      .catch((e) => setMsg(t("adm.error") + e))
      .finally(() => setBusy(false));
  };
  const setDefault = () => {
    if (!sport) return;
    run(() => api.adminSetDefaultSport(u.id, sport), () => t("adm.usport.doneDefault", { sport: t(`cls.sport.${sport}`) }));
  };
  const resolve = () => {
    if (!sport || u.open_classifications === 0) return;
    if (!confirm(t("adm.usport.confirm", { n: u.open_classifications, sport: t(`cls.sport.${sport}`) }))) return;
    run(() => api.adminResolveClassifications(u.id, sport),
        (r) => t("adm.usport.doneResolve", { n: r?.resolved ?? 0 }));
  };
  const setAll = () => {
    if (!sport || u.sessions_unjudged === 0) return;
    if (!confirm(t("adm.usport.setAllConfirm", {
      n: u.sessions_unjudged, k: u.sessions_judged, sport: t(`cls.sport.${sport}`),
    }))) return;
    run(() => api.adminSetAllSport(u.id, sport),
        (r) => t("adm.usport.doneSetAll", { n: r?.changed ?? 0, k: r?.skipped ?? 0 }));
  };
  return (
    <Card className="p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <Link to={`/foiler/${u.id}`} title={u.display_name || undefined} className="shrink-0 rounded-full hover:ring-2 hover:ring-brand-400">
          <Avatar url={u.avatar_url} name={u.display_name} userId={u.id} link={false} size={28} />
        </Link>
        <span className="font-semibold text-slate-100">{u.display_name ?? "—"}</span>
        <span className="text-slate-300">
          {t("adm.usport.default", { sport: t(`cls.sport.${u.default_sport_class}`) })}
        </span>
        <span className="text-slate-400">{t("adm.usport.sessions", { n: u.sessions })}</span>
        {u.open_classifications > 0 && (
          <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-800 dark:text-amber-200">
            {t("adm.usport.open", { n: u.open_classifications })}
          </span>
        )}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <select value={sport} onChange={(e) => setSport(e.target.value)} disabled={busy}
          className="rounded-lg border border-slate-700 bg-white px-2 py-1.5 text-sm text-slate-100 dark:bg-slate-900">
          <option value="">{t("adm.usport.pick")}</option>
          {sortiereSports(SPORTS, t).map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
        </select>
        <button onClick={setDefault} disabled={busy || !sport}
          className="rounded-lg bg-brand-500 px-2.5 py-1.5 text-sm font-medium text-slate-950 hover:bg-brand-400 disabled:opacity-40">
          {t("adm.usport.setDefault")}
        </button>
        <button onClick={resolve} disabled={busy || !sport || u.open_classifications === 0}
          className="rounded-lg bg-amber-500 px-2.5 py-1.5 text-sm font-medium text-slate-950 hover:bg-amber-400 disabled:opacity-40">
          {u.open_classifications === 0
            ? t("adm.usport.resolveNone")
            : t("adm.usport.resolve", { n: u.open_classifications })}
        </button>
        <button onClick={setAll} disabled={busy || !sport || u.sessions_unjudged === 0}
          className="rounded-lg bg-red-500 px-2.5 py-1.5 text-sm font-medium text-slate-950 hover:bg-red-400 disabled:opacity-40">
          {u.sessions_unjudged === 0
            ? t("adm.usport.setAllNone")
            : t("adm.usport.setAll", { n: u.sessions_unjudged })}
        </button>
        {msg && <span className="text-sm text-slate-200">{msg}</span>}
      </div>
      {/* Was der Knopf NICHT anfasst — vor dem Klick sichtbar, nicht erst im Ergebnis. */}
      <p className="mt-2 text-sm text-slate-300">
        {t("adm.usport.setAllKeep", { k: u.sessions_judged })}
      </p>
    </Card>
  );
}

// Freigabe der Social-Kanaele (Jan, 30.08.). Drei Listen: was auf Freigabe wartet, was laeuft,
// und was Nutzer gemeldet haben. Freigeben loest den Kanal auf und prueft den RSS-Feed gegen —
// schlaegt das fehl, kommt eine sichtbare Fehlermeldung statt eines stummen Kanals.
function SocialTab() {
  const t = useT();
  const [d, setD] = useState<{ pending: AdminSocialChannel[]; approved: AdminSocialChannel[]; reported: AdminSocialItem[] } | null>(null);
  const [fehler, setFehler] = useState("");
  const laden = () => api.adminSocial().then(setD).catch(() => setD(null));
  useEffect(() => { laden(); }, []);

  const freigeben = async (uid: number) => {
    setFehler("");
    try { await api.adminSocialApprove(uid); await laden(); }
    catch (e: any) { setFehler(e?.message || "Freigabe fehlgeschlagen"); }
  };
  const ablehnen = async (uid: number) => {
    const grund = window.prompt(t("adm.social.rejectReason"), t("adm.social.rejectDefault"));
    if (grund == null) return;
    await api.adminSocialReject(uid, grund); await laden();
  };

  if (!d) return <Card className="p-5 text-slate-300">…</Card>;
  return (
    <div className="space-y-4">
      {fehler && <Card className="border-rose-700 p-3 text-sm text-rose-300">{fehler}</Card>}

      <Card className="p-5">
        <h3 className="mb-2 font-semibold">{t("adm.social.pending")} ({d.pending.length})</h3>
        {d.pending.length === 0 && <p className="text-sm text-slate-400">—</p>}
        {d.pending.map((k) => (
          <div key={k.user_id} className="flex flex-wrap items-center gap-2 border-t border-slate-800 py-2 text-sm">
            <span className="font-semibold">{k.user_name}</span>
            <a href={k.pending_url ?? "#"} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 truncate text-brand-600 dark:text-brand-300 underline">{k.pending_url}</a>
            {k.url && <span className="text-xs text-slate-400">{t("adm.social.replaces")}: {k.url}</span>}
            <button onClick={() => freigeben(k.user_id)} className="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white">{t("adm.social.approve")}</button>
            <button onClick={() => ablehnen(k.user_id)} className="rounded-lg bg-slate-700 px-2.5 py-1 text-xs">{t("adm.social.reject")}</button>
          </div>
        ))}
      </Card>

      <Card className="p-5">
        <h3 className="mb-2 font-semibold">{t("adm.social.approved")} ({d.approved.length})</h3>
        {d.approved.map((k) => (
          <div key={k.user_id} className="flex flex-wrap items-center gap-2 border-t border-slate-800 py-2 text-sm">
            <span className="font-semibold">{k.user_name}</span>
            <a href={k.url ?? "#"} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 truncate text-brand-600 dark:text-brand-300 underline">{k.url}</a>
            <span className="text-xs text-slate-400">{k.videos} {t("adm.social.videos")}</span>
            {k.blocked && <span className="rounded bg-rose-900/60 px-1.5 py-0.5 text-xs text-rose-200">{t("adm.social.blocked")}</span>}
            {/* Eindeutig benennen: in diesem Tab gibt es ZWEI Sperren — eines fuer den ganzen
                Kanal, eines fuer ein einzelnes Video. „Sperren" allein war nicht zu unterscheiden
                (Jan suchte den Kanal-Schalter und fand ihn nicht). */}
            <button onClick={async () => { await api.adminSocialBlock(k.user_id, !k.blocked); laden(); }}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${k.blocked ? "bg-emerald-700 text-white" : "bg-rose-800 text-white"}`}>
              {k.blocked ? t("adm.social.unblockChannel") : t("adm.social.blockChannel")}
            </button>
          </div>
        ))}
      </Card>

      <Card className="p-5">
        <h3 className="mb-2 font-semibold">{t("adm.social.reported")} ({d.reported.length})</h3>
        {d.reported.length === 0 && <p className="text-sm text-slate-400">—</p>}
        {d.reported.map((v) => (
          <div key={v.id} className="flex flex-wrap items-center gap-2 border-t border-slate-800 py-2 text-sm">
            <span className="rounded bg-amber-900/60 px-1.5 py-0.5 text-xs text-amber-200">{v.reports}×</span>
            <a href={v.url} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 truncate text-brand-600 dark:text-brand-300 underline">{v.title || v.url}</a>
            {/* Ohne „aufheben" bliebe nur sperren — eine unberechtigte Meldung waere damit ein
                stilles Urteil ueber ein Video, das in Ordnung ist. */}
            <button onClick={async () => { await api.adminSocialDismiss(v.id); laden(); }}
              className="rounded-lg bg-emerald-700 px-2.5 py-1 text-xs text-white">
              {t("adm.social.dismiss")}
            </button>
            <button onClick={async () => { await api.adminSocialBlockItem(v.id, !v.blocked); laden(); }}
              className="rounded-lg bg-slate-700 px-2.5 py-1 text-xs">
              {v.blocked ? t("adm.social.unblockVideo") : t("adm.social.blockVideo")}
            </button>
          </div>
        ))}
      </Card>
    </div>
  );
}

// Ein Feedback-Anhang. Die Datei liegt hinter einer admin-geschuetzten Route, ein blosses
// <img src> bekaeme deshalb nur „Missing bearer token" — also holen wir sie mit unserem Token
// und zeigen sie aus einer Blob-URL. Die wird beim Verlassen wieder freigegeben.
function Anhang({ a }: { a: { id: number; kind: string; filename: string | null; bytes: number } }) {
  const [url, setUrl] = useState<string | null>(null);
  const [fehler, setFehler] = useState(false);
  useEffect(() => {
    let tot = false;
    let erzeugt: string | null = null;
    api.adminFeedbackAttachment(a.id)
      .then((b) => {
        if (tot) return;
        erzeugt = URL.createObjectURL(b);
        setUrl(erzeugt);
      })
      .catch(() => { if (!tot) setFehler(true); });
    return () => { tot = true; if (erzeugt) URL.revokeObjectURL(erzeugt); };
  }, [a.id]);

  const groesse = `${Math.max(1, Math.round(a.bytes / 1024))} kB`;
  if (fehler) return <span className="text-xs text-rose-400">{a.filename} (nicht ladbar)</span>;
  if (!url) return <span className="text-xs text-slate-500">{a.filename} …</span>;
  if (a.kind === "image") {
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" title={`${a.filename ?? ""} · ${groesse}`}>
        <img src={url} alt={a.filename ?? ""}
          className="h-24 w-auto rounded-lg border border-slate-700 object-cover hover:border-slate-500" />
      </a>
    );
  }
  return (
    <a href={url} download={a.filename || "anhang.txt"}
      className="rounded-lg bg-slate-800 px-2 py-1 text-xs text-brand-600 dark:text-brand-300 underline hover:bg-slate-700">
      {a.filename || "Datei"} · {groesse}
    </a>
  );
}


// ---- Sportart-REGEL als Gegenprobe (server/app/analysis/sportregel.py) ----
// Die Regel (ohne KI) gegen die aktuelle Einordnung. Die Liste aendert nichts; „Anwenden" ordnet ueber
// den Auto-Weg ein, damit der Besitzer den Hinweis samt Begruendung sieht und ihn mit einem Klick
// ueberstimmt (Jan, 06.10.2026). Besitzer-Urteile sind nicht anwendbar.
const SR_WIND = ["wingfoil", "kitefoil", "parawing", "kitesurf", "windsurf", "snowkite", "kite_atb", "kitebuggy"];
function SportregelTab() {
  const t = useT();
  const [data, setData] = useState<Awaited<ReturnType<typeof api.adminSportregel>> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api.adminSportregel().then(setData).catch((e) => setErr(String(e))); }, []);
  if (err) return <Card className="p-4 text-sm text-red-700 dark:text-red-300">{t("adm.error")}{err}</Card>;
  if (!data) return <Spinner />;
  return (
    <div>
      <p className="mb-2 text-sm text-slate-300">{t("adm.sr.hint")}</p>
      <p className="mb-3 text-sm font-medium text-slate-200">
        {t("adm.sr.summary", { n: data.abweichend, g: data.geprueft, v: data.version })}
      </p>
      {data.items.length === 0 ? <Card className="p-4 text-sm text-slate-300">{t("adm.sr.none")}</Card> : (
        <div className="space-y-2">{data.items.map((r) => <SportregelRow key={r.session_id} r={r} />)}</div>
      )}
    </div>
  );
}

function SportregelRow({ r }: { r: Record<string, any> }) {
  const t = useT();
  const [sport, setSport] = useState<string>(r.vorschlag);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const m = r.merkmale || {};
  const wahl = r.urteil === "wind" ? SR_WIND : [r.vorschlag];
  const apply = () => {
    setBusy(true); setMsg(null);
    api.adminSportregelApply(r.session_id, sport)
      .then((x) => setMsg(t("adm.sr.applied", { sport: t(`cls.sport.${x.sport_class}`) })))
      .catch((e) => setMsg(t("adm.error") + e))
      .finally(() => setBusy(false));
  };
  return (
    <Card className="p-3 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Link to={`/sessions/${r.session_id}`} className="font-semibold text-brand-700 hover:underline dark:text-brand-300">#{r.session_id}</Link>
        <span className="text-slate-200">{r.name ?? "—"}</span>
        <span className="text-slate-400">{r.ort ?? "—"} · {r.started_at?.slice(0, 10)}</span>
        <span className="text-slate-300">{t("adm.sr.now", { sport: t(`cls.sport.${r.sport_class}`), src: r.sport_source })}</span>
        {r.datei_sport && <span className="text-slate-400">{t("adm.sr.file", { sport: r.datei_sport })}</span>}
        <span className="rounded bg-amber-500/15 px-2 py-0.5 font-medium text-amber-800 dark:text-amber-200">
          {t("adm.sr.says", { g: t(`adm.sr.g.${r.urteil}`) })}
        </span>
      </div>
      <div className="mt-1 text-slate-300 tabular-nums">
        {m.laeufe} × {m.dauer_med} s · {m.tempo_med} km/h · Foil {Math.round((m.anteil_foil ?? 0) * 100)} % ·
        {" "}{t("adm.sr.feat", { fl: m.flaeche_km ?? "—", zw: m.zw_weg_m ?? "—", zwk: m.zw_kmh ?? "—", kue: m.kueste_km ?? "—" })}
        {r.spot_andere > 0 && <> · {t("adm.sr.spot", { p: r.spot_pump, n: r.spot_andere })}</>}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {r.anwendbar ? (
          <>
            {wahl.length > 1 && (
              <select value={sport} onChange={(e) => setSport(e.target.value)} disabled={busy}
                className="rounded-lg border border-slate-700 bg-white px-2 py-1.5 text-sm text-slate-100 dark:bg-slate-900">
                {wahl.map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
              </select>
            )}
            <button onClick={apply} disabled={busy || !!msg}
              className="rounded-lg bg-brand-500 px-2.5 py-1.5 text-sm font-medium text-slate-950 hover:bg-brand-400 disabled:opacity-40">
              {t("adm.sr.apply")}{wahl.length === 1 ? ` (${t(`cls.sport.${sport}`)})` : ""}
            </button>
          </>
        ) : <span className="text-slate-400">{t("adm.sr.owner")}</span>}
        {msg && <span className="text-slate-200">{msg}</span>}
      </div>
    </Card>
  );
}
