import React, { useEffect } from "react";
import "./federation/auftritt.css";   // Instanz-Auftritt
import { ladeAuftritt } from "./federation/auftritt";
import { ImpressumWahl, StartWahl } from "./federation/Wahl";
ladeAuftritt();
import { warumPfad } from "./lib/seo";
import ReactDOM from "react-dom/client";
import { Navigate, useParams, createBrowserRouter, RouterProvider, Outlet, useMatches } from "react-router-dom";
import "leaflet/dist/leaflet.css";
// Muss VOR der ersten Karte laufen: Leaflet soll keine Tasten schlucken, waehrend jemand tippt.
import "./lib/leafletKeyboard";
import "./index.css";

import { api, getToken, setToken } from "./lib/api";
import { APP_BUILD } from "./buildInfo";
import { applyTheme, getTheme, watchSystemTheme } from "./lib/theme";
import { applyFontScale, getFontScale } from "./lib/fontscale";
import { I18nProvider, langAusPfad, ladeSprache, detectInitialLang, useI18n } from "./i18n";

// Chunk-/Modul-Ladefehler nach einem Deploy (alte Chunk-URL nach PWA-Update) -> harter Neustart statt
// Blank-Screen: Service Worker + Caches weg, dann neu laden (public/app-watchdog.js, hoechstens 2 Versuche
// in 5 min). Ein normales reload() bekaeme dieselbe alte Huelle aus dem Cache (24.10.2026).
window.addEventListener("vite:preloadError", () => {
  const neustart = (window as { pfNeustart?: (grund: string) => boolean }).pfNeustart;
  if (neustart) neustart("preload");
  else window.location.reload();
});

// Build-Stempel (ändert den Bundle-Hash -> löst SW-Update/Banner aus; auch in den Einstellungen sichtbar).
console.info(`pumpfoil build ${APP_BUILD}`);

// Theme anwenden + bei "auto" auf System-Wechsel reagieren.
applyTheme(getTheme());
watchSystemTheme();
// Schriftgröße (Barrierefreiheit) anwenden (theme-init.js macht es schon früh gegen Flash).
applyFontScale(getFontScale());

// OAuth-Rücksprung: Token kommt als #token=… zurück -> speichern + Hash entfernen.
(() => {
  const m = window.location.hash.match(/[#&]token=([^&]+)/);
  if (m) {
    setToken(decodeURIComponent(m[1]));
    history.replaceState(null, "", window.location.pathname + window.location.search);
  }
})();

// PWA-Install-Prompt SEHR früh abfangen (feuert oft vor dem React-Mount) und global
// merken, damit der "App installieren"-Button es nutzen kann.
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  (window as any).__bip = e;
  window.dispatchEvent(new Event("bip-ready"));
});
window.addEventListener("appinstalled", () => { (window as any).__bip = null; });
import App from "./App";

// Seiten als eigene Dateien, geladen beim ersten Aufruf (Code-Splitting, 23.10.2026). Vorher steckte die ganze
// App in EINER index.js (5,26 MB), das riss die Precache-Grenze des Service Workers. Der Service Worker
// cacht die Teile weiterhin alle (globPatterns js), offline aendert sich also nichts — nur der erste
// Seitenaufruf laedt weniger. Ladefehler nach einem Deploy faengt `vite:preloadError` oben ab.
// Nach einem Deploy kann der alte Chunk fehlen bzw. der Import ohne Modul zurueckkommen ("reading 'default'",
// Jan 12.11.2026). Dann startet der Watchdog hart neu (asynchron: SW abmelden, Caches leeren) — bis dahin den
// Spinner stehen lassen statt kurz die Fehlerseite zu zeigen. Nur wenn kein Neustart mehr erlaubt ist (2 in 5 min),
// geht der Fehler an die Fehlerseite.
function ohneAufblitzen<T>(grund: unknown): Promise<T> {
  const neustart = (window as { pfNeustart?: (grund: string) => boolean }).pfNeustart;
  if (neustart && neustart("chunk")) return new Promise<T>(() => {});
  return Promise.reject(grund instanceof Error ? grund : new Error("Seite konnte nicht geladen werden"));
}
function seite(laden: () => Promise<{ default: React.ComponentType }>) {
  const Teil = React.lazy(() => laden().then(
    (m) => (m && m.default ? m : ohneAufblitzen<{ default: React.ComponentType }>(undefined)),
    (e) => ohneAufblitzen<{ default: React.ComponentType }>(e)));
  return function Seite() {
    return (
      <React.Suspense fallback={<div className="flex justify-center py-16"><div className="h-6 w-6 animate-spin rounded-full border-2 border-brand-400 border-t-transparent" /></div>}>
        <Teil />
      </React.Suspense>
    );
  };
}
const Login = seite(() => import("./pages/Login"));
const Account = seite(() => import("./pages/Account"));
const Onboarding = seite(() => import("./pages/Onboarding"));
const Home = seite(() => import("./pages/Home"));
const Settings = seite(() => import("./pages/Settings"));
const LinkedAccounts = seite(() => import("./pages/LinkedAccounts"));
const OAuthConsent = seite(() => import("./pages/OAuthConsent"));
// Federation
const FedAnmelden = seite(() => import("./federation/FedAnmelden"));
const FedFoiler = seite(() => import("./federation/FedFoiler"));
const FedTeamNetzSeite = seite(() => import("./federation/FedTeamNetz"));
const FedEinstellungen = seite(() => import("./federation/FedEinstellungen"));
const FedAdmin = seite(() => import("./federation/FedAdmin"));
// FedSicherung/FedNotfall: seit 01.12.2026 stillgelegt (Stufe 3 keine Fahrer-Wahl mehr), Routen leiten um
const FedEventSeite = seite(() => import("./federation/FedEventSeite"));
const InstSeite = seite(() => import("./federation/InstSeite"));
const Sessions = seite(() => import("./pages/Sessions"));
const CurrentFeedbackRequest = seite(() => import("./pages/CurrentFeedbackRequest"));
const AllSessionsRedirect = seite(() => import("./pages/AllSessionsRedirect"));
const SessionDetail = seite(() => import("./pages/SessionDetail"));
const PublicSession = seite(() => import("./pages/PublicSession"));
const Compare = seite(() => import("./pages/Compare"));
const Labeling = seite(() => import("./pages/Labeling"));
const SessionMedia = seite(() => import("./pages/SessionMedia"));
const Impressum = seite(() => import("./pages/Impressum"));
const Warum = seite(() => import("./pages/Warum"));
const Datenloeschung = seite(() => import("./pages/Datenloeschung"));
const Changelog = seite(() => import("./pages/Changelog"));
const Import = seite(() => import("./pages/Import"));
const Foiler = seite(() => import("./pages/Foiler"));
function LaeufeUmleitung() {
  const q = new URLSearchParams(window.location.search); q.set("tab", "stats"); q.set("sub", "vergleich");
  return <Navigate to={`/?${q.toString()}`} replace />;
}
const Spots = seite(() => import("./pages/Spots"));
const Foils = seite(() => import("./pages/Foils"));
const Layouts = seite(() => import("./pages/Layouts"));
const LayoutEditor = seite(() => import("./pages/LayoutEditor"));
const LayoutGallery = seite(() => import("./pages/LayoutGallery"));
const FoilStats = seite(() => import("./pages/FoilStats"));
const FoilDetail = seite(() => import("./pages/FoilDetail"));
const WatchStats = seite(() => import("./pages/WatchStats"));
const Friends = seite(() => import("./pages/Friends"));
// Teams (31.10.2026, docs/TEAMS.md)
const Teams = seite(() => import("./pages/Teams"));
const TeamsAlle = seite(() => import("./pages/TeamsAlle"));
const EventsAlle = seite(() => import("./pages/EventsAlle"));
const Team = seite(() => import("./pages/Team"));
// Alte Adressen der Team-Verwaltung -> Reiter der Teamseite (01.12.2026, Team.tsx)
function TeamVerwaltenAlt({ teil }: { teil: string }) {
  const { slug = "" } = useParams();
  return <Navigate to={`/teams/${slug}?tab=${teil}`} replace />;
}
const TeamEinladung = seite(() => import("./pages/TeamEinladung"));
const TeamEventSeite = seite(() => import("./pages/TeamEventSeite"));
const RefereeBoardSeite = seite(() => import("./pages/RefereeBoard"));
const TeamRegeln = seite(() => import("./pages/TeamRegeln"));
const FoilCalculator = seite(() => import("./pages/FoilCalculator"));
const PersonalHome = seite(() => import("./pages/PersonalHome"));
const Admin = seite(() => import("./pages/Admin"));
const NerdAnalysen = seite(() => import("./pages/NerdAnalysen"));
const NerdAnalysen2 = seite(() => import("./pages/NerdAnalysen2"));
const NerdAnalysen3 = seite(() => import("./pages/NerdAnalysen3"));
const NerdAnalysen4 = seite(() => import("./pages/NerdAnalysen4"));
const NerdAnalysen5 = seite(() => import("./pages/NerdAnalysen5"));
// Teil 6: ENTWURF zum Gegenlesen (23.10.2026) — Route ja, aber nirgends verlinkt (kein NerdNav, keine Sidebar).
const NerdAnalysen6 = seite(() => import("./pages/NerdAnalysen6"));
const NerdAnalysen7 = seite(() => import("./pages/NerdAnalysen7"));
const NerdAnalysen8 = seite(() => import("./pages/NerdAnalysen8"));
const NerdAnalysen9 = seite(() => import("./pages/NerdAnalysen9"));
// Teil 10: ENTWURF (18.12.2026) — Route ja, im Menue nur fuer Admins (App.tsx), keine Sprach-Route, keine Sitemap.
const NerdAnalysen10 = seite(() => import("./pages/NerdAnalysen10"));
const NerdSprints = seite(() => import("./pages/NerdSprints"));
const OpenDiscussions = seite(() => import("./pages/OpenDiscussions"));
const Systemarchitektur = seite(() => import("./pages/Systemarchitektur"));
const Reset = seite(() => import("./pages/Reset"));

import Landing from "./pages/Landing";
import VerknuepfenOhneLogin from "./pages/VerknuepfenOhneLogin";
import { PwaStatus } from "./components/PwaStatus";
import { KopieHinweise } from "./components/KopieHinweise";
import { kopieStarten } from "./lib/lesendeKopie";

// "/" -> eingeloggt: App-Shell; Gast: öffentliche Landing-Page (statt Login-Redirect),
// damit der App-Zweck ohne Anmeldung sichtbar ist (Google-OAuth-Anforderung).
/**
 * Startseite unter einem Sprachpraefix. Rendert dieselbe Landing-Page; die Sprache stellt
 * `detectInitialLang` schon beim Start aus der Adresse ein. Ist das Segment keine bekannte
 * Sprache, geht es auf `/` — sonst waere jede Tippfehler-Adresse eine Kopie der Startseite,
 * und genau das meldet Google als „Duplikat ohne Canonical".
 */
/** /en/why-pumpfoil, /fr/nerd-analysen … — die Sprache kommt aus der Adresse (wie bei der Startseite); Deutsch und
 * unbekannte Codes landen auf der Adresse ohne Praefix. Seiten: SPRACH_SEITEN in lib/seo.ts. */
function SprachSeite({ slug, children }: { slug: string; children: React.ReactNode }) {
  const { lang } = useParams();
  const { lang: aktiv, setLang } = useI18n();
  const code = langAusPfad("/" + (lang ?? ""));
  useEffect(() => { if (code && code !== aktiv) setLang(code, { persist: false }); }, [code, aktiv, setLang]);
  if (!code || code === "de") return <Navigate to={slug} replace />;
  return <>{children}</>;
}

function SprachStartseite() {
  const { lang } = useParams();
  if (!langAusPfad("/" + (lang ?? ""))) return <Navigate to="/" replace />;
  return <Landing />;
}

/**
 * EIN Rahmen fuer die ganze angemeldete App — auch fuer die Text-Seiten (Changelog, Nerd-Analysen,
 * Impressum …). Bis 10.10.2026 rendeten die Text-Seiten je ein EIGENES `<App>`; der Wechsel
 * dorthin baute den ganzen Rahmen neu auf, und das offene Chat-Fenster samt getipptem Text war
 * weg (Jan). Jetzt haengen alle Seiten unter derselben Route, `App` bleibt beim Wechsel stehen.
 *
 * Text-Seiten muss es in zwei Welten geben: oeffentlich (fuer Google und Gaeste, ohne Login)
 * und drinnen im App-Rahmen (fuer Angemeldete, mit Menue). Dieselbe Adresse, damit ein geteilter
 * Link fuer beide funktioniert. Markiert sind sie mit `handle: { text: true }`.
 */
// Einmal beim Laden festgestellt: die Seite nimmt Code/State sofort aus der Adresszeile, ein spaeteres
// Neu-Rendern des Rahmens saehe den Parameter sonst nicht mehr und zeigte die Startseite.
const VERKNUEPFEN_RUECKWEG = window.location.pathname === "/konten"
  && new URLSearchParams(window.location.search).has("verknuepfen");

function Rahmen() {
  const treffer = useMatches();
  const textSeite = treffer.some((m) => (m.handle as { text?: boolean } | undefined)?.text);
  const gastSeite = treffer.some((m) => (m.handle as { gast?: boolean } | undefined)?.gast);
  if (getToken()) return <App />;
  // Teamseite und Einladungslink fuer Gaeste (31.10.2026): eigene schmale Kopfzeile wie /s/<token>.
  // Die Seite selbst zeigt Gaesten nur die oeffentliche Bestenliste bzw. den Weg zur Anmeldung.
  if (gastSeite) return <GastRahmen />;
  // Rueckweg vom Hersteller ohne Anmeldung in diesem Browser (aus den Apps): Bestaetigung statt Startseite.
  if (VERKNUEPFEN_RUECKWEG) return <VerknuepfenOhneLogin />;
  if (!textSeite) return <StartWahl standard={<Landing />} />;   // Instanz-Auftritt
  // Fuer Gaeste fehlt der App-Rahmen — und damit auch dessen Innenabstand und Breite. Ohne
  // eigenen Rahmen liefen die Nerd-Analysen randlos ueber die ganze Bildschirmbreite, waehrend
  // `Systemarchitektur` einen eigenen `max-w-3xl` mitbringt und richtig aussah (Jan, 07.09.).
  // Dieselben Werte wie im App-Rahmen (`<main>` dort: px-4 py-5 md:px-8), damit eine Seite in
  // beiden Welten gleich wirkt. Der doppelte max-w in `Systemarchitektur` schadet nicht.
  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-5 md:px-8"><Outlet /></main>
  );
}

const TEXT = { text: true };
const GAST = { gast: true };

function GastRahmen() {
  const { t, lang } = useI18n();
  const alt = "pumpfoil.org — track every pump";
  return (
    <div className="flex min-h-screen flex-col bg-slate-950">
      <header className="flex items-center justify-between gap-3 border-b border-slate-800/60 px-4 pb-3"
        style={{ paddingTop: "calc(0.75rem + env(safe-area-inset-top))" }}>
        <a href="/" aria-label="pumpfoil.org" className="shrink-0">
          <img src="/wordmark-h-dark.png" alt={alt} className="logo-dark h-7 max-w-none" />
          <img src="/wordmark-h-light.png" alt={alt} className="logo-light h-7 max-w-none" />
        </a>
        {/* Platz fuer eine Seitenaktion in der Kopfzeile, z. B. „Anmelden und beitreten" auf der Event-Seite
            (per createPortal, Jan 01.11.2026) — in Pumpfoil-Farbe, weil man hier pumpfoil.org beitritt. */}
        <div id="gast-kopf-aktion" className="flex min-w-0 items-center" />
      </header>
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-6"><Outlet /></main>
      <footer className="border-t border-slate-800/60 px-4 py-5 text-center text-xs text-slate-400">
        <a href="/" className="hover:text-slate-200">pumpfoil.org</a>
        <span className="mx-2">·</span>
        <a href={warumPfad(lang)} className="hover:text-slate-200">{t("nav.why")}</a>
        <span className="mx-2">·</span>
        <a href="/impressum" className="hover:text-slate-200">Impressum</a>
      </footer>
    </div>
  );
}

const router = createBrowserRouter([
  { path: "/login", element: <Login /> },
  { path: "/reset", element: <Reset /> },
  // Eine eigene Adresse je Sprache fuer die oeffentliche Startseite: /en/, /fr/, /ja/ …
  // Statische Pfade wie /login und die Text-Seiten gewinnen in React Router gegen dieses
  // dynamische Segment, die bestehenden Routen bleiben also unberuehrt. Unbekannte Segmente
  // landen auf /.
  { path: "/:lang", element: <SprachStartseite /> },
  { path: "/s/:token", element: <PublicSession /> },   // öffentlicher Teilen-Link (read-only, ohne Login)
  {
    element: <Rahmen />,
    children: [
      // Text-Seiten: oeffentlich fuer Gaeste, im App-Rahmen fuer Angemeldete (s. `Rahmen`).
      // - Oeffentlich OHNE Login ist eine SEO-Entscheidung (Jan, 06.09.2026): fuer Gaeste rendert
      //   der Rahmen sonst die Landing-Page, Google saehe unter mehreren Adressen denselben Inhalt
      //   („Duplikat ohne Canonical"). Sie rufen keine API auf, es geht kein Zugriffsschutz verloren.
      // - IM App-Rahmen fuer Angemeldete, sonst steht der Text nackt da, ohne Menue und ohne Weg
      //   zurueck (Jan, 07.09.), und der Feedback-Knopf im Changelog tat nichts, weil das
      //   Feedback-Fenster im App-Rahmen haengt (Jan, 24.09.).
      // - /datenloeschung: Statusseite fuer Facebook-Loeschanfragen, Meta prueft sie vor der Freigabe.
      { path: "/why-pumpfoil", element: <Warum />, handle: TEXT },
      { path: "/impressum", element: <ImpressumWahl standard={<Impressum />} />, handle: TEXT },
      { path: "/seite/:slug", element: <InstSeite />, handle: TEXT },   // Instanz-Seiten
      { path: "/datenloeschung", element: <Datenloeschung />, handle: TEXT },
      { path: "/changelog", element: <Changelog />, handle: TEXT },
      // Open Discussions: Uebermenuepunkt, je Thema eine Seite (08.11.2026); die alte Adresse leitet aufs erste Thema.
      { path: "/open-discussions", element: <Navigate to="/open-discussions/foil-scoot" replace /> },
      { path: "/open-discussions/foil-scoot", element: <OpenDiscussions />, handle: TEXT },
      { path: "/nerd-analysen", element: <NerdAnalysen />, handle: TEXT },
      { path: "/nerd-analysen-2", element: <NerdAnalysen2 />, handle: TEXT },
      { path: "/nerd-analysen-3", element: <NerdAnalysen3 />, handle: TEXT },
      { path: "/nerd-analysen-4", element: <NerdAnalysen4 />, handle: TEXT },
      { path: "/nerd-analysen-5", element: <NerdAnalysen5 />, handle: TEXT },
      { path: "/nerd-analysen-6", element: <NerdAnalysen6 />, handle: TEXT },
      { path: "/nerd-analysen-7", element: <NerdAnalysen7 />, handle: TEXT },
      { path: "/nerd-analysen-8", element: <NerdAnalysen8 />, handle: TEXT },
      { path: "/nerd-analysen-9", element: <NerdAnalysen9 />, handle: TEXT },
      { path: "/nerd-analysen-10", element: <NerdAnalysen10 />, handle: TEXT },
      // Fliegende Sprints (09.11.2026, oeffentlich, nur Englisch).
      { path: "/nerd-analysen-sprints", element: <NerdSprints />, handle: TEXT },
      { path: "/systemarchitektur", element: <Systemarchitektur />, handle: TEXT },
      // Dieselben Seiten unter /<code>/… (02.11.2026), s. SprachSeite.
      { path: "/:lang/why-pumpfoil", element: <SprachSeite slug="/why-pumpfoil"><Warum /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen", element: <SprachSeite slug="/nerd-analysen"><NerdAnalysen /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-2", element: <SprachSeite slug="/nerd-analysen-2"><NerdAnalysen2 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-3", element: <SprachSeite slug="/nerd-analysen-3"><NerdAnalysen3 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-4", element: <SprachSeite slug="/nerd-analysen-4"><NerdAnalysen4 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-5", element: <SprachSeite slug="/nerd-analysen-5"><NerdAnalysen5 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-6", element: <SprachSeite slug="/nerd-analysen-6"><NerdAnalysen6 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-7", element: <SprachSeite slug="/nerd-analysen-7"><NerdAnalysen7 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-8", element: <SprachSeite slug="/nerd-analysen-8"><NerdAnalysen8 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/nerd-analysen-9", element: <SprachSeite slug="/nerd-analysen-9"><NerdAnalysen9 /></SprachSeite>, handle: TEXT },
      { path: "/:lang/impressum", element: <SprachSeite slug="/impressum"><ImpressumWahl standard={<Impressum />} /></SprachSeite>, handle: TEXT },
      {
        path: "/",
        children: [
          { index: true, element: <PersonalHome /> },
          { path: "home", element: <PersonalHome /> },   // Alias (Alt-Links/Bookmarks)
          { path: "community", element: <Home /> },
          // Verlauf ist seit 02.11.2026 ein Reiter in Home; alte Links und Lesezeichen fuehren dorthin.
          { path: "verlauf", element: <Navigate to="/?tab=stats" replace /> },
          { path: "sessions", element: <Sessions /> },
          { path: "current-feedback-request", element: <CurrentFeedbackRequest /> },
          { path: "import", element: <Import /> },
          // Oeffentliche Foiler-Seite. NOCH NICHT VERLINKT (Jan, 08.09.2026: erst ansehen,
          // dann entscheiden, wo sie erscheint) — nur direkt ueber /foiler/<id> erreichbar.
          { path: "foiler/:id", element: <Foiler /> },
          // Laengste eigene Laeufe im Vergleich (Jan, 02.10.2026) — seit 02.10. fuer alle, Knopf ganz unten auf Home.
          // Alt-Links (02.12.2026): Laeufe vergleichen ist jetzt der Reiter „Compare" auf Home.
          { path: "laeufe", element: <LaeufeUmleitung /> },
          { path: "alle-sessions", element: <AllSessionsRedirect /> },
          { path: "spots", element: <Spots /> },
          { path: "foils", element: <Foils /> },
          // „Detailliertes Setup" ist seit 04.11.2026 Teil der Seite „Ausrüstung" (Reiter); alte Links landen bei den Stabs.
          { path: "setup", element: <Navigate to="/foils?tab=stabs" replace /> },
          { path: "layouts", element: <Layouts /> },
          { path: "layouts/community", element: <LayoutGallery /> },
          { path: "layouts/:id", element: <LayoutEditor /> },
          { path: "foil-stats", element: <FoilStats /> },
          { path: "foil-stats/:foilId", element: <FoilDetail /> },
          { path: "watch-stats", element: <WatchStats /> },
          { path: "foil-rechner", element: <FoilCalculator /> },
          { path: "account", element: <Account /> },
          // Einrichtungs-Assistent fuer neue Konten. NOCH NICHT VERLINKT (Jan, 11.09.2026:
          // „noch nirgendwo verlinken, aber ich komme ja dann ueber die url da schon drauf") —
          // nur direkt ueber /onboarding erreichbar, wie /foiler/:id am 08.09. Die Weiche, die
          // neue Konten einmalig hierher leitet, kommt erst, wenn der Ablauf steht.
          { path: "onboarding", element: <Onboarding /> },
          { path: "einstellungen", element: <Settings /> },
          // Freunde verwalten (15.10.2026), Einstieg ueber den Knopf auf der Profilseite.
          { path: "friends", element: <Friends /> },
          // Teams (31.10.2026). Teamseite und Einladungslink auch fuer Gaeste (GAST-Rahmen).
          { path: "teams", element: <Teams /> },
          // Alle freigegebenen Teams (01.11.2026); „liste" ist als Team-Adresse gesperrt (teams.RESERVIERT).
          { path: "teams/liste", element: <TeamsAlle /> },
          { path: "events", element: <EventsAlle /> },   // alle Team-Events, endlos scrollend (01.11.2026)
          // Regeln als Text-Seite: auch fuer Gaeste (die oeffentliche Teamseite verweist darauf).
          { path: "teams/regeln", element: <TeamRegeln />, handle: TEXT },
          { path: "teams/:slug", element: <Team />, handle: GAST },
          { path: "teams/:slug/einstellungen", element: <TeamVerwaltenAlt teil="einstellungen" /> },
          { path: "teams/:slug/verwalten", element: <TeamVerwaltenAlt teil="mitglieder" /> },
          { path: "teams/:slug/events/:id", element: <TeamEventSeite />, handle: GAST },
          { path: "teams/:slug/events/:id/referee", element: <RefereeBoardSeite /> },
          { path: "teams/:slug/:einladung", element: <TeamEinladung />, handle: GAST },
          { path: "konten", element: <LinkedAccounts /> },
          // Zustimmungsseite des eigenen OAuth-Servers. IM App-Rahmen, damit sie aussieht wie der
          // Rest und der Nutzer sieht, wo er ist — wer aus einem fremden Programm hierher springt,
          // soll Pumpfoil erkennen und nicht ein nacktes Formular.
          { path: "/oauth/consent", element: <OAuthConsent /> },
          { path: "/federation/anmelden", element: <FedAnmelden /> },
          // alte Einzelseiten (globale Bestenliste, Event-Liste) aufgeraeumt 21.11.2026 — Partner stehen in den normalen
          // Community-Bestenlisten und Event-Kacheln; alte Links landen dort
          { path: "/federation", element: <Navigate to="/community" replace /> },
          { path: "/federation/session/:uuid", element: <SessionDetail /> },   // dieselbe Seite wie lokal (lib/sessionQuelle.ts)
          { path: "/federation/foiler/:fid", element: <FedFoiler /> },
          { path: "/federation/team/:fid", element: <FedTeamNetzSeite /> },
          { path: "/federation/einstellungen", element: <FedEinstellungen /> },
          { path: "/federation/admin", element: <FedAdmin /> },
          // 01.12.2026 (Jan): Stufe 3 (Backup) ist keine Fahrer-Wahl mehr — Backup-Seite und Notfall-Anmeldung stillgelegt
          { path: "/federation/sicherung", element: <Navigate to="/federation/einstellungen" replace /> },
          { path: "/federation/notfall", element: <Navigate to="/federation/anmelden" replace /> },
          { path: "/federation/events", element: <Navigate to="/events" replace /> },
          { path: "/federation/event/:instanz/:id", element: <FedEventSeite /> },
          { path: "/federation/auftritt", element: <Navigate to="/federation/admin?tab=node&teil=design" replace /> },
          { path: "vergleich", element: <Compare /> },
          { path: "sessions/:id", element: <SessionDetail /> },
          { path: "sessions/:id/label", element: <Labeling /> },
          { path: "sessions/:id/media", element: <SessionMedia /> },
          { path: "admin", element: <Admin /> },
        ],
      },
    ],
  },
]);

// Bei jedem Routen-Wechsel ein Event feuern — der PWA-Updater nutzt das als sicheren
// Moment, ein wartendes Update anzuwenden (die alte Ansicht wird ohnehin verlassen).
router.subscribe(() => window.dispatchEvent(new Event("foil:navigate")));

// Erst die Sprache des Besuchers laden (eigene Datei, s. i18n/index.tsx), dann rendern — sonst stuende
// die Seite einen Moment auf Englisch. Scheitert das Laden, rendert sie trotzdem (Rueckfall en/de).
ladeSprache(detectInitialLang()).finally(() => {
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <I18nProvider>
        <PwaStatus />
        <KopieHinweise />
        <RouterProvider router={router} />
      </I18nProvider>
    </React.StrictMode>
  );
});

// Einen Seitenaufruf melden — EINMAL je Laden der Seite, fuer JEDEN Besucher. Bewusst HIER und
// nicht in `App`: die App-Huelle rendert nur fuer Angemeldete, Gaeste bekommen `Landing` — ein
// Zaehler in App haette also ausgerechnet die oeffentliche Website nicht gezaehlt.
//
// Warum ueberhaupt aus der laufenden Seite und nicht aus dem Zugriffs-Log: dort sind 87 % der
// Aufrufe von `GET /` unsere EIGENEN Pruefungen (localhost + Proxy-Sonde, gemessen 12.09.2026
// ueber zwei Tage: 2310 von 2641), und wer wiederkommt, bekommt die Huelle aus dem
// Service-Worker-Cache und fragt den Server gar nicht erst. Der Server fuehrt daraus nur eine
// Tageszahl (models.PageHit): keine Kennung, keine Adresse, nichts im Browser gespeichert.
api.seitenAufruf().catch(() => {});

// Lesende Kopie (docs/ERSATZ-SERVER.md): Adressen holen und dem Service Worker geben, Modus abfragen. Leere Liste =
// nichts aendert sich.
kopieStarten();

// Service Worker wird via vite-plugin-pwa (useRegisterSW in PwaStatus) registriert.
