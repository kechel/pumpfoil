import { useEffect, useRef, useState } from "react";
import { useAuftritt } from "./federation/auftritt";   // Instanz-Auftritt
import InstMenue from "./federation/InstMenue";
import FedGlobalAbfrage from "./federation/FedGlobalAbfrage";   // Relay-Stufe 2: Popup beim Login
import { ZurueckPfeil, useSeitenPfeil } from "./components/ZurueckPfeil";
import type React from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ScrollToTop } from "./components/ScrollToTop";
import { FeedbackRequestBanner } from "./components/FeedbackRequestBanner";
import { api, clearToken, Profile } from "./lib/api";
import { applyPumpUnit } from "./lib/pumpRate";
import { clearLastSession } from "./lib/lastSession";
import { Avatar } from "./components/ui";
import { SessionsIcon, LogoutIcon, SettingsIcon, ShieldIcon, CommunityIcon, SpotsIcon, HomeIcon, FoilIcon, DiscussionIcon, ServerIcon, UploadIcon, ChevronIcon } from "./components/Icons";
import { ThemeToggle } from "./components/ThemeToggle";
import { useI18n, useT } from "./i18n";
// Die Untertitel der vier Artikel dienen als Titel fuer den Mauszeiger — sie sind
// ohnehin in allen Sprachen gepflegt.
import { NERD1 } from "./pages/nerd1.i18n";
import { NERD2 } from "./pages/nerd2.i18n";
import { NERD3 } from "./pages/nerd3.i18n";
import { NERD4 } from "./pages/nerd4.i18n";
import { NERD5 } from "./pages/nerd5.i18n";
import { NERD6 } from "./pages/nerd6.i18n";
import { NERD7 } from "./pages/nerd7.i18n";
import { NERD8 } from "./pages/nerd8.i18n";
import { NERD9 } from "./pages/nerd9.i18n";
import { NERD10 } from "./pages/nerd10.i18n";
import { CHANGELOG_SEEN_KEY, abonnieren, neuestesDatum } from "./lib/changelogLatest";
import { useAppUpdate } from "./lib/appUpdate";
import { FeedbackWidget } from "./components/FeedbackWidget";
import { DmWidget } from "./components/DmWidget";
import { CompareBar } from "./components/CompareBar";
import { InstallPwa } from "./components/InstallPwa";
import { warmMySessions, warmMedia, raeumeAlteCaches, leerePersoenlicheCaches } from "./lib/pwaCache";
import { demoStart } from "./lib/demoNames";
import { warumPfad } from "./lib/seo";
import { istOffen } from "./pages/Onboarding";

// `start`: Startansicht des Bereichs — dorthin fuehrt ein Tippen auf den Knopf des Bereichs, in dem man schon ist
// (Plan docs/UX-IA.md, 02.11.2026). „Verlauf" ist seit dann ein Reiter in Home, die Leiste hat damit 5 Knoepfe.
type NavItem = { to: string; start?: string; labelKey: string; label?: string; shortKey?: string; nurIcon?: boolean; icon: (p: { className?: string }) => React.JSX.Element; end: boolean };
const navItems: NavItem[] = [
  { to: "/", labelKey: "nav.home", icon: HomeIcon, end: true },
  { to: "/community", start: "/community?tab=bestenliste", labelKey: "home.community", icon: CommunityIcon, end: false },
  { to: "/sessions", labelKey: "nav.sessions", icon: SessionsIcon, end: false },
  { to: "/spots", start: "/spots?tab=karte", labelKey: "nav.spots", icon: SpotsIcon, end: false },
  // „Einstellungen" statt „Profil" (Jan, 04.11.2026); in der Leiste unten nur das Zahnrad (`nurIcon`, Jan: „selbsterklaerend",
  // ein Wort passte nicht in jeder Sprache). Am Desktop steht der Punkt nicht in der Seitenleiste — dorthin fuehrt das
  // eigene Profilbild oben.
  { to: "/einstellungen", labelKey: "nav.settings", nurIcon: true, icon: SettingsIcon, end: false },
];
const adminItem: NavItem = { to: "/admin", labelKey: "nav.admin", icon: ShieldIcon, end: false };
// Federation: eigener Hauptpunkt unter Admin, eigene Reiter — nicht in Admin integriert (Jan, 11.11.2026)
const fedItem: NavItem = { to: "/federation/admin", labelKey: "", label: "Federation", icon: ServerIcon, end: false };

// Bis wann Teil 4 der Nerd-Analysen im Menue als „neu" markiert wird (Jan, 22.09.2026:
// „bitte Teil 4 noch hervorheben fuer 1-2 wochen, der ist neu"). Als Datum im Code und nicht
// als Schalter irgendwo: so verschwindet die Hervorhebung von selbst. Ein Merker, an den sich
// jemand erinnern muesste, waere in drei Wochen noch da.
// Teil 4: Hervorhebung am 30.09.2026 vorzeitig beendet (Jan: „teil 4 im menue nicht mehr highlighten
// jetzt") — Teil 5 ist erschienen und traegt jetzt die Markierung.
const NEU_BIS = Date.UTC(2026, 8, 30);   // 30. September 2026
const NEU_BIS_5 = Date.UTC(2026, 9, 14); // Teil 5, erschienen 30.09.2026 — zwei Wochen „neu" wie Teil 4
// Hinweis „Einstellungen: oben auf dein Bild" an der Stelle des alten Menuepunkts, eine Woche ab dem Umbau 04.11.2026.
const EINSTELLUNGEN_HINWEIS_BIS = Date.UTC(2026, 10, 11);
// Open Discussions, erschienen 08.11.2026 — Hervorhebung am 09.11.2026 an den Sprint-Artikel abgegeben (Jan).
const NEU_BIS_OD = Date.UTC(2026, 10, 9);
const NEU_BIS_SPRINTS = Date.UTC(2026, 10, 23); // Flying sprints, erschienen 09.11.2026 — zwei Wochen „neu"
const NEU_BIS_6 = Date.UTC(2026, 10, 2); // Teil 6, erschienen 24.10.2026 — Hervorhebung am 02.11.2026 beendet (Jan: „ist jetzt lang genug gewesen")
// Teil 7 (Federation), erschienen 07.12.2026 — zwei Wochen „neu"; solange steht er auch bei zugeklappter Info-Gruppe im Menue
// (Jan 07.12.2026: „als neu highlighten und erstmal auch als einzigen artikel jetzt immer anzeigen auch wenn Info zugeklappt ist").
const NEU_BIS_7 = Date.UTC(2026, 11, 21);
const NEU_BIS_8 = Date.UTC(2026, 11, 21); // Teil 8 (Vertrauen ohne Zentrale), erschienen 07.12.2026 — zusammen mit Teil 7 „neu"
const NEU_BIS_9 = Date.UTC(2026, 11, 23); // Teil 9 (Legal stuff), erschienen 09.12.2026 (Jan: „part 9 ist prima so, bitte dann verlinken im menue“)

// Englisches Changelog-Datum ("July 21, 2026") -> kurzes Datum im Locale des Nutzers
// fürs Menü-Badge (die Changelog-Seite selbst bleibt englisch). Fällt bei Fehler auf EN zurück.
function shortDate(d: string, lang: string): string {
  const dt = new Date(d);
  if (isNaN(dt.getTime())) return d;
  try {
    return new Intl.DateTimeFormat(lang, { month: "short", day: "numeric" }).format(dt);
  } catch {
    return new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(dt);
  }
}

// Menü-Link "Neuerungen" mit Datums-Badge des neuesten Eintrags. Gelb hervorgehoben,
// solange der neueste Eintrag ungesehen ist (localStorage); klärt sich beim Öffnen.
function ChangelogLink() {
  const { t, lang } = useI18n();
  const update = useAppUpdate();
  const loc = useLocation();
  const [seen, setSeen] = useState<string | null>(() => {
    try { return localStorage.getItem(CHANGELOG_SEEN_KEY); } catch { return null; }
  });
  // Das Datum kommt seit 07.09.2026 vom Server (der Changelog liegt in der DB), nicht mehr aus
  // einer Konstante. `abonnieren` holt es hoechstens einmal je Seitenaufruf.
  const [neuestes, setNeuestes] = useState(neuestesDatum());
  useEffect(() => abonnieren(setNeuestes), []);
  useEffect(() => {
    if (loc.pathname === "/changelog" && neuestes) {
      try { localStorage.setItem(CHANGELOG_SEEN_KEY, neuestes); } catch { /* ignore */ }
      setSeen(neuestes);
    }
  }, [loc.pathname, neuestes]);
  // Ohne Datum (erster Start, Abruf noch offen) NICHT hervorheben — sonst leuchtet das Badge
  // bei jedem Kaltstart kurz auf, als gaebe es Neues.
  const unseen = !!neuestes && seen !== neuestes;
  // Label bleibt neutral (wie die anderen Menü-Links); nur das Badge wird hervorgehoben.
  // Beide Modi setzen (light-mode-contrast-pattern): Base = dunkler Text, dark: = hell.
  // Halbtransparenter BG (Alpha) statt dark:-BG-Swap -> in keinem Modus ein dunkler Kasten,
  // nur dezentes Grau/Amber. Text: Light-Base + dark:-Variante (light-mode-contrast-pattern).
  const badge = unseen
    ? "bg-amber-400/25 text-amber-700 dark:text-amber-300"
    : "bg-slate-400/20 text-slate-600 dark:text-slate-400";
  return (
    <Link to="/changelog"
      className="mt-2 flex items-center gap-1.5 px-3 text-xs text-slate-400 hover:text-slate-400 dark:hover:text-slate-300">
      {t("nav.changelog")}
      {neuestes && (
        <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${badge}`}>
          {shortDate(neuestes, lang)}
        </span>
      )}
      {/* Neue Web-Fassung liegt bereit (PwaStatus, still seit 14.12.2026): nur ein Punkt, der Knopf steht im Changelog. */}
      {update.bereit && <span title={t("pwa.updateAvailable")} className="h-1.5 w-1.5 rounded-full bg-brand-500" />}
    </Link>
  );
}

// Nur fuer Admins, IMMER sichtbar (Jan, 01.11.2026: „das dauert mir zu lange bis ich updates sehe"): sofort nach
// einer neuen Fassung fragen und sie anwenden — auch wenn noch keins bekannt ist (die PWA fragt sonst nur alle 5 min
// bzw. beim Zurueckwechseln). Liegt eine wartende Fassung vor: aktivieren und neu laden; sonst einfach neu laden,
// damit eine eben gefundene Fassung bzw. frische Seitendaten greifen. Ohne Uebersetzung wie der Rest des Admin-Bereichs.
function AppAktualisieren() {
  const [busy, setBusy] = useState(false);
  async function los() {
    setBusy(true);
    let neuGeladen = false;
    const laden = () => { if (!neuGeladen) { neuGeladen = true; window.location.reload(); } };
    try {
      const r = await navigator.serviceWorker?.getRegistration();
      if (r) {
        await r.update().catch(() => {});
        // Kurz warten, falls die neue Fassung gerade installiert wird.
        for (let i = 0; i < 20 && r.installing; i++) await new Promise((ok) => setTimeout(ok, 250));
        if (r.waiting) {
          navigator.serviceWorker.addEventListener("controllerchange", laden, { once: true });
          r.waiting.postMessage({ type: "SKIP_WAITING" });
          setTimeout(laden, 4000);   // falls controllerchange nie kommt
          return;
        }
      }
    } catch { /* ohne Service Worker: einfach neu laden */ }
    laden();
  }
  return (
    <button onClick={los} disabled={busy}
      className="mt-2 flex items-center gap-1.5 px-3 text-left text-xs text-slate-400 hover:text-slate-400 disabled:opacity-60 dark:hover:text-slate-300">
      {busy ? "Aktualisiere …" : "App aktualisieren (Admin)"}
    </button>
  );
}

// Brand-Logo = horizontales Lockup (assets-master, 3 versetzte Wellen). dark-Bild
// (weisser Text) auf dunklem UI, light-Bild (navy Text) im Light-Mode — CSS-Swap
// via .logo-dark/.logo-light (index.css). Ersetzt das alte 2-Wellen-<Wordmark>.
function BrandLogo({ className = "h-9" }: { className?: string }) {
  const alt = "pumpfoil.org — track every pump";
  const inst = useAuftritt();   // Instanz-Auftritt: eigenes Logo
  // Knoten, Auftritt noch unbekannt (Start aus dem Service-Worker-Cache ohne gespeicherten Auftritt — sonst kommt er
  // aus der index.html oder dem Speicher): lieber leer als pumpfoil.org-Logo (03.12.2026)
  if (inst === undefined && typeof document !== "undefined" && document.documentElement.classList.contains("inst-eigen")) {
    return <span className={`inline-block w-32 ${className}`} aria-hidden="true" />;
  }
  if (inst?.name && !inst.design.logo_dunkel && !inst.design.logo_hell) {
    return <span className={`flex items-center text-xl font-bold text-slate-100 ${className}`}>{inst.name}</span>;
  }
  if (inst?.design.logo_dunkel || inst?.design.logo_hell) {
    const dunkel = inst.design.logo_dunkel || inst.design.logo_hell!, hell = inst.design.logo_hell || dunkel;
    return (<>
      <img src={dunkel} alt={inst.name || alt} className={`logo-dark ${className} max-w-none`} />
      <img src={hell} alt={inst.name || alt} className={`logo-light ${className} max-w-none`} />
    </>);
  }
  return (
    <>
      <img src="/wordmark-h-dark.png" alt={alt} className={`logo-dark ${className} max-w-none`} />
      <img src="/wordmark-h-light.png" alt={alt} className={`logo-light ${className} max-w-none`} />
    </>
  );
}

/**
 * Der App-Rahmen. Nimmt optional `children` statt der Route-`Outlet`.
 *
 * Warum (Jan, 07.09.2026): die vier Textseiten (Nerd-Analysen 1-3, Systemarchitektur) liegen
 * seit dem SEO-Umbau AUSSERHALB dieses Rahmens, damit Google sie ohne Login sieht. Fuer
 * Angemeldete sah das dann nackt aus — kein Menue, kein Zurueck, „sehr doof, wenn man da
 * reingeht". Mit `children` kann dieselbe Seite in beiden Welten leben: fuer Gaeste blank,
 * fuer Angemeldete im gewohnten Rahmen.
 */
export default function App({ children }: { children?: React.ReactNode } = {}) {
  const { t, lang, setLang } = useI18n();
  const inst = useAuftritt();   // Instanz-Auftritt
  // Import-Button (Sidebar + Mobile-Topbar) nur auf der Sessions-Seite zeigen —
  // dort gehört der FIT-Upload hin; im Profil gibt es einen eigenen Einstieg.
  const ort = useLocation();
  // Menuegruppe „Info" (Artikel): Wahl je Geraet gemerkt
  const [infoGemerkt, setInfoGemerkt] = useState<boolean | null>(() => {
    try { const v = localStorage.getItem("nav.info.offen"); return v === null ? null : v === "1"; } catch { return null; }
  });
  const aufArtikel = /^\/([a-z]{2,3}(-[A-Za-z]{2})?\/)?(nerd-analysen|open-discussions|systemarchitektur|why-pumpfoil)/.test(ort.pathname);
  // Nie selbst umgeschaltet: zu, ausser auf einer Artikelseite. Danach gilt die eigene Wahl.
  const infoOffen = infoGemerkt ?? aufArtikel;
  const infoUmschalten = () => {
    const neu = !infoOffen;
    setInfoGemerkt(neu);
    try { localStorage.setItem("nav.info.offen", neu ? "1" : "0"); } catch { /* privates Fenster */ }
  };
  // Teile 7 und 8 (Federation): derselbe Eintrag in der Reihe (Info offen) und allein unter „Info" (Info zu), solange neu
  const teilNeu = (n: 7 | 8 | 9, eingerueckt: boolean) => {
    const neu = (n === 7 ? NEU_BIS_7 : n === 8 ? NEU_BIS_8 : NEU_BIS_9) > Date.now();
    const titel = n === 7 ? (NERD7[lang]?.subtitle ?? NERD7.en?.subtitle) : n === 8 ? (NERD8[lang]?.subtitle ?? NERD8.en?.subtitle)
      : (NERD9[lang]?.subtitle ?? NERD9.en?.subtitle);
    return (
      <NavLink key={n} to={`/nerd-analysen-${n}`} end title={titel}
        className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 ${eingerueckt ? "pl-[26px]" : "ml-3"} text-xs ${
          neu ? "rounded-lg py-1 bg-brand-500/10 ring-1 ring-brand-500/25 " : ""
        }${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
        <span className="whitespace-nowrap">{eingerueckt ? "↳ " : ""}{t("nerd.part").replace("{n}", String(n))}: {t(n === 7 ? "nav.nerd7" : n === 8 ? "nav.nerd8" : "nav.nerd9")}</span>
        {neu && <span title={t("badge.new")} aria-label={t("badge.new")} className="h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />}
      </NavLink>
    );
  };
  const [blinken, setBlinken] = useState(false);
  const blinkUhr = useRef<number | undefined>(undefined);
  const aufleuchten = () => {
    setBlinken(true);
    window.clearTimeout(blinkUhr.current);
    blinkUhr.current = window.setTimeout(() => setBlinken(false), 1800);
  };
  const nav = useNavigate();
  const onSessions = ort.pathname.startsWith("/sessions");
  // Jeder Hauptbereich kehrt dorthin zurueck, wo man war (Reiter, Filter in der Adresse) — wie die Tab-Leisten der
  // Apps. Gemerkt nur fuer diese Sitzung; beim neuen Start entscheiden die Seiten selbst (s. components/Reiter.tsx).
  // Die Spot-Seite (/sessions?spot=) gehoert NICHT zu „Sessions": sonst landete man mit dem Sessions-Knopf auf ihr.
  const zuletzt = useRef<Record<string, string>>({});
  const bereich = ort.pathname === "/" || ort.pathname === "/home" ? "/"
    : ort.pathname === "/sessions" ? (new URLSearchParams(ort.search).has("spot") ? null : "/sessions")
    : ["/community", "/spots"].includes(ort.pathname) ? ort.pathname : null;
  if (bereich) zuletzt.current[bereich] = ort.pathname + ort.search;
  const navZiel = (it: NavItem) => zuletzt.current[it.to] ?? it.to;
  // Zurueck-Knopf (Jan, 02.11.2026: „ich schaue mir oft sessions oder profile von anderen oder meinen freunden an, und will
  // dann wieder dahin zurueck wo ich vorher war"). Echter Verlauf statt fester Ziele; auf den fuenf Hauptseiten nicht
  // (dort fuehrt die Leiste unten). Ohne Verlauf in der App (direkt geoeffneter Link) geht er auf Home.
  const hauptseite = bereich !== null || ort.pathname === "/einstellungen";
  const seitenPfeil = useSeitenPfeil();
  const navKlick = (it: NavItem) => (e: React.MouseEvent) => {
    if (it.to.startsWith("/sessions")) clearLastSession();
    if (bereich !== it.to) return;
    // Schon in diesem Bereich: zur Startansicht und nach oben.
    e.preventDefault();
    delete zuletzt.current[it.to];
    nav(it.start ?? it.to);
    window.scrollTo({ top: 0 });
  };
  const [isAdmin, setIsAdmin] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [pending, setPending] = useState(0);   // offene Moderation (gemeldet + unecht) fürs Admin-Badge

  // Letzte 10 eigene Sessions für Offline vorladen (nur was nicht schon gecacht ist).
  // Erst die alten Cache-Versionen wegräumen, dann vorwärmen — sonst bliebe eine veraltete
  // Antwort liegen und die Detailseite zeigte ein neues Feld nicht (s. pwaCache.ts).
  useEffect(() => { raeumeAlteCaches().finally(() => { warmMySessions(); }); }, []);
  useEffect(() => {
    api.getProfile().then((p) => {
      setProfile(p);
      setIsAdmin(p.is_admin);
      // Demo-Modus fuer Screen-Recordings wiederherstellen bzw. hart abschalten: nur Admins
      // duerfen ihn haben, und er braucht die Nutzerliste, um Namen zu erkennen (lib/demoNames.ts).
      demoStart(!!p.is_admin);
      warmMedia([p.avatar_url]);   // eigenes Profilbild offline-sicher vorladen
      // Serverseitig gespeicherte Sprachpräferenz anwenden (ohne erneut zu sichern).
      if (p.language) setLang(p.language as any, { persist: false });
      // Anzeige-Einheit der Pump-Kadenz aus dem Profil übernehmen (gilt app-weit).
      applyPumpUnit(p.pump_unit);
    }).catch(() => {});
    // Profil-Änderungen (Avatar/Name in den Einstellungen) sofort übernehmen.
    const h = (e: Event) => setProfile((e as CustomEvent).detail);
    window.addEventListener("foil:profile", h);
    return () => window.removeEventListener("foil:profile", h);
  }, [setLang]);

  // Nur für Admins: offene Moderationsaufgaben zählen (leichtes Endpoint) — Badge im Menü.
  useEffect(() => {
    if (!isAdmin) return;
    api.adminPending().then((r) => setPending(r.total)).catch(() => {});
  }, [isAdmin]);

  // Weiche zum Einrichtungs-Assistenten. Die BEDINGUNG kommt komplett vom Server
  // (`onboarding_due` = Stichtag gesetzt + Konto danach angelegt + Assistent nie beendet) —
  // hier wird sie nicht nachgebaut, sonst gaebe es zwei Fassungen davon.
  //
  // Drei Riegel gegen die Unfaelle, die so eine Weiche typischerweise baut:
  //   1. Nur von der Startseite. Wer einen geteilten Session-Link oeffnet, soll nicht
  //      stattdessen in einem Assistenten landen.
  //   2. Einmal je Browser-Sitzung (sessionStorage). „Spaeter fortsetzen" setzt den
  //      Server-Merker absichtlich NICHT — ohne diesen Riegel schickte die Weiche den Nutzer
  //      sofort wieder hinein, und er kaeme nie auf die Startseite. Beim naechsten Login ist
  //      die Sitzung neu und der Assistent wird wieder angeboten, genau wie beschriftet.
  //   3. Laesst sich sessionStorage nicht lesen (privates Fenster), wird NICHT geleitet: ohne
  //      Gedaechtnis waere die Schleife aus 2. nicht zu verhindern.
  // Einladungslink eines Teams, geoeffnet OHNE Anmeldung (pages/TeamEinladung.tsx merkt ihn): nach dem
  // Login bzw. der Registrierung genau dorthin zurueck, dann ist man direkt im Team (31.10.2026).
  const einladungOffen = useRef(false);
  useEffect(() => {
    if (!profile) return;
    let ziel: string | null = null;
    let weiter: string | null = null;
    try {
      ziel = localStorage.getItem("foil_team_einladung");
      if (ziel) localStorage.removeItem("foil_team_einladung");
      // `?next=` der Anmeldung ueber Google/Apple/… (Login.tsx NACH_LOGIN_MERKER; als Text, damit Login lazy bleibt)
      weiter = localStorage.getItem("foil_nach_login");
      if (weiter) localStorage.removeItem("foil_nach_login");
    } catch { return; }
    ziel = ziel || weiter;
    // Nur eigene Pfade (offene Weiterleitung sonst), wie in Login.tsx
    if (ziel && ziel.startsWith("/") && !ziel.startsWith("//") && !ziel.includes("\\") && ort.pathname + ort.search !== ziel) {
      einladungOffen.current = true;
      nav(ziel, { replace: true });
    }
  }, [profile]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!profile?.onboarding_due) return;
    if (ort.pathname !== "/" && ort.pathname !== "/home") return;
    // Wartet eine Team-Einladung, hat sie Vorrang (Effekt oben) — der Assistent kommt beim naechsten Mal.
    if (einladungOffen.current) return;
    try {
      if (sessionStorage.getItem("foil_onb_angeboten") === "1") return;
      sessionStorage.setItem("foil_onb_angeboten", "1");
    } catch { return; }
    nav("/onboarding", { replace: true });
  }, [profile, ort.pathname, nav]);

  // Social-Freigabe — für unter 13 gesperrt (Apple-Vorgabe). Age-Gate blendet NUR Chat/DM aus;
  // Foilers/Community ANSEHEN ist erlaubt (Server erlaubt Lesen, sperrt Chat/Schreiben per 403).
  const social = profile?.social_allowed !== false;
  const items = isAdmin ? [...navItems, adminItem, fedItem] : navItems;

  async function logout() {
    clearToken();
    // „Schon angeboten" ist eine Sperre JE BROWSER-SITZUNG, damit die Weiche niemand in eine
    // Schleife schickt, der gerade „Spaeter fortsetzen" geklickt hat. Beim Abmelden muss sie weg,
    // sonst waere die Zusage „beim naechsten Login nochmal" in Wahrheit „beim naechsten
    // Browser-Start nochmal": wer sich im SELBEN Tab neu anmeldet, bekaeme den Assistenten nicht
    // wieder angeboten. sessionStorage ueberlebt ein Abmelden naemlich.
    try { sessionStorage.removeItem("foil_onb_angeboten"); } catch { /* privates Fenster */ }
    // Nutzerbezogene PWA-Caches wegwerfen, sonst zeigt das Geraet dem naechsten Anmelder kurz
    // die Sessions, Einstellungen und den Namen seines Vorgaengers (s. pwaCache.ts).
    // MIT `await`: die harte Navigation unten raeumt die Seite ab, eine noch laufende Loeschung
    // waere damit abgeschnitten. Sie ist rein lokal und in Millisekunden durch.
    await leerePersoenlicheCaches();
    // Harte Navigation: Auth-Token ist kein reaktiver State, sonst bliebe die
    // App-Shell bis zum Reload gemountet -> Landing wird so garantiert frisch geladen.
    window.location.assign("/");
  }

  return (
    <div className="flex min-h-full flex-col bg-slate-950 md:flex-row">
      <ScrollToTop />
      <FeedbackWidget />
      {social && <DmWidget />}
      <CompareBar />
      <FedGlobalAbfrage />
      {/* Desktop-Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col gap-1 border-r border-slate-800/60 px-4 pb-4 pt-2 md:flex">
        <Link to="/" className="mb-3 block px-1"><BrandLogo className="w-full h-auto" /></Link>
        {/* Bild/Name/Mail fuehren in die Einstellungen (Jan, 04.11.2026; vom 08.09. an war es die eigene Profilseite,
            die steht jetzt als Reiter „Profil" in Home). Das Zahnrad zeigt, wohin es geht. */}
        {profile && (
          <Link to="/einstellungen"
                className={`mb-2 flex items-center gap-3 rounded-xl px-2 py-1.5 transition-shadow ${
                  ort.pathname === "/einstellungen" ? "bg-slate-800 nav-active" : "hover:bg-slate-900"} ${
                  blinken ? "animate-pulse ring-2 ring-brand-400" : ""}`}>
            <Avatar name={profile.display_name} url={profile.avatar_url} size={40} />
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-semibold text-slate-100">{profile.display_name || "—"}</div>
              <div className="truncate text-[11px] text-slate-400">{profile.email}</div>
            </div>
            <SettingsIcon className="h-4 w-4 shrink-0 text-slate-400" />
          </Link>
        )}
        {items.filter((it) => it.to !== "/einstellungen").map((it) => (
          <NavLink
            key={it.to}
            to={navZiel(it)}
            end={it.end}
            onClick={navKlick(it)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors ${
                isActive ? "bg-slate-800 nav-active" : "text-slate-300 hover:bg-slate-900 hover:text-slate-200"
              }`
            }
          >
            <it.icon /> <span className="flex-1">{it.label ?? t(it.labelKey)}</span>
            {it.to === "/admin" && pending > 0 && (
              <span className="rounded-full bg-amber-500 px-1.5 py-0.5 text-[10px] font-bold tabular-nums text-slate-950" title={t("nav.adminPending")}>{pending}</span>
            )}
          </NavLink>
        ))}
        {/* An der Stelle des alten Menuepunkts, eine Woche lang. Bewusst kein Link: Hover/Klick laesst das Profilbild oben
            kurz aufleuchten, damit man den neuen Weg lernt (Jan, 04.11.2026). */}
        {Date.now() < EINSTELLUNGEN_HINWEIS_BIS && (
          <div onMouseEnter={aufleuchten} onClick={aufleuchten}
               className="flex cursor-default items-center gap-3 rounded-xl px-3 py-2.5 text-xs text-slate-400">
            <SettingsIcon className="h-4 w-4 shrink-0" /> <span className="flex-1">{t("nav.settingsHint")}</span>
          </div>
        )}

        {onSessions && (
          <Link
            to="/import"
            className="mt-3 w-full rounded-xl bg-brand-500 px-4 py-2.5 text-center text-sm font-semibold text-slate-950 transition-colors hover:bg-brand-400"
          >
            {t("import.title")}
          </Link>
        )}

        <InstallPwa className="mt-3" />

        <div className="mt-3 flex items-center justify-between gap-2">
          <button
            onClick={logout}
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm text-slate-300 transition-colors hover:bg-slate-900 hover:text-slate-200"
          >
            <LogoutIcon /> {t("nav.logout")}
          </button>
          <ThemeToggle className="shrink-0" />
        </div>
        {/* Changelog DIREKT unter dem Abmelden-Knopf (Jan, 24.09.2026) — vorher stand es
            ganz unten zwischen den Social-Links und dem Impressum, also dort, wo niemand
            hinsieht. Es ist die Seite, die sagt, was sich geaendert hat; das gehoert nach
            oben zu den Inhalten, nicht in die Fussleiste. */}
        {isAdmin && <AppAktualisieren />}
        <ChangelogLink />
        {/* Instanz-Auftritt: eigene Seiten der Instanz; die eingebauten Artikel abschaltbar. */}
        <InstMenue />
        {inst?.schalter.nerd_eingebaut !== false && (<>
        {/* Artikel als eine aufklappbare Gruppe „Info" (Jan, 07.12.2026: „die ganzen artikel einklappen und unter einem
            gemeinsamen punkt … ausklappbar machen" — „vielleicht einfach 'Info' nennen"). Vorgabe zu (auf einer Artikelseite
            offen, damit der aktuelle Eintrag sichtbar ist); wer einmal umschaltet, behaelt seine Wahl je Geraet. Seit dem
            Abend gehoeren auch die Social-Kanaele und „Warum pumpfoil.org?" dazu (Jan: „mach die auch mal mit unter info"). */}
        <button type="button" onClick={() => infoUmschalten()} aria-expanded={infoOffen}
          className="mt-2 flex items-center gap-1.5 px-3 text-left text-xs text-slate-400 hover:text-slate-300">
          <ChevronIcon className={`h-4 w-4 transition-transform ${infoOffen ? "rotate-90" : ""}`} /> {t("nav.info")}
        </button>
        {!infoOffen && NEU_BIS_7 > Date.now() && teilNeu(7, false)}
        {!infoOffen && NEU_BIS_8 > Date.now() && teilNeu(8, false)}
        {!infoOffen && NEU_BIS_9 > Date.now() && teilNeu(9, false)}
        {infoOffen && (<div className="pl-3">
        {/* Open Discussions (08.11.2026, von Jan freigegeben): Uebermenuepunkt wie die Detection, darunter je Thema ein
            Eintrag. Nur Englisch. Die Hervorhebung „neu" liegt auf dem Thema, wie bei den Nerd-Teilen. */}
        <NavLink to="/open-discussions/foil-scoot"
          className={({ isActive }) => `mt-2 flex items-center gap-1.5 px-3 text-xs ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <DiscussionIcon className="h-4 w-4" /> Open Discussions
        </NavLink>
        <NavLink to="/open-discussions/foil-scoot" end
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${
            NEU_BIS_OD > Date.now() ? "rounded-lg py-1 bg-brand-500/10 ring-1 ring-brand-500/25 " : ""
          }${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <span className="whitespace-nowrap">↳ Foil scoot vs. pumpfoil</span>
          {NEU_BIS_OD > Date.now() && (
            <span title={t("badge.new")} aria-label={t("badge.new")}
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />
          )}
        </NavLink>
        {/* Die Reihe der Nerd-Analysen. BESCHRIFTUNGEN AUS DEN SPRACHDATEIEN (Jan, 22.09.2026:
            „ich habe mal japanisch probiert, die menuepunkte selber sind noch nicht uebersetzt
            fuer die 4 nerd-teile") — vorher stand hier deutscher Text fest im Quelltext, waehrend
            die Artikel dahinter in 18 Sprachen vorliegen.

            „Teil N" kommt aus `nerd.part`, dem Schluessel, den auch die Fussleiste der Artikel
            benutzt: eine Zaehlweise, eine Uebersetzung. Der Titel fuer den Mauszeiger ist der
            UNTERTITEL DES ARTIKELS SELBST — der ist ohnehin uebersetzt, und ein eigener Satz
            dafuer waere eine zweite Stelle, die auseinanderlaufen kann. */}
        <NavLink to="/nerd-analysen" end title={NERD1[lang]?.subtitle ?? NERD1.de?.subtitle}
          className={({ isActive }) => `mt-2 flex items-center gap-1.5 px-3 text-xs ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <FoilIcon className="h-4 w-4" /> {t("nav.nerdSection")}
        </NavLink>
        <NavLink to="/nerd-analysen-2" end title={NERD2[lang]?.subtitle ?? NERD2.de?.subtitle}
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          ↳ {t("nerd.part").replace("{n}", "2")}: {t("nav.nerd2")}
        </NavLink>
        <NavLink to="/nerd-analysen-3" end title={NERD3[lang]?.subtitle ?? NERD3.de?.subtitle}
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          ↳ {t("nerd.part").replace("{n}", "3")}: {t("nav.nerd3")}
        </NavLink>
        {/* Solange der Artikel neu ist, liegt der Eintrag auf einer schwachen Markenfarbe
            (Jan, 22.09.2026: „den link selber ruhig mit hintergrundfarbe oder so hervorheben").
            `brand-500/10` traegt in hell wie dunkel; die 500er sind von der Zwei-Zahlen-Regel
            ausgenommen. Die Hervorhebung faellt mit `NEU_BIS` von selbst weg — Polsterung und
            Abstaende bleiben dabei unveraendert, damit der Eintrag nicht springt, wenn sie geht. */}
        <NavLink to="/nerd-analysen-4" end title={NERD4[lang]?.subtitle ?? NERD4.en?.subtitle}
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${
            NEU_BIS > Date.now() ? "rounded-lg py-1 bg-brand-500/10 ring-1 ring-brand-500/25 " : ""
          }${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <span className="whitespace-nowrap">↳ {t("nerd.part").replace("{n}", "4")}: {t("nav.nerd4")}</span>
          {/* „neu" nur fuer zwei Wochen (Jan, 22.09.2026: „bitte Teil 4 noch hervorheben fuer
              1-2 wochen, der ist neu"). Das Datum steht im Code, damit die Hervorhebung von
              selbst verschwindet — ein Merker, an den sich jemand erinnern muesste, waere in
              drei Wochen noch da. Nach dem 6.10. rendert der Ausdruck nichts mehr.

              EIN PUNKT, KEIN WORT-ABZEICHEN (Jan, 22.09.: „das sieht unschoen aus so mit dem
              umbruch"): ein „NEU"-Schild kostete so viel Breite, dass der Menuepunkt in zwei
              Zeilen umbrach. Der Punkt kostet 6 Pixel, bricht nie um und braucht keine
              Uebersetzung; was er bedeutet, steht im Titel-Text fuer den Mauszeiger. */}
          {NEU_BIS > Date.now() && (
            <span title={t("badge.new")} aria-label={t("badge.new")}
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />
          )}
        </NavLink>
        <NavLink to="/nerd-analysen-5" end title={NERD5[lang]?.subtitle ?? NERD5.en?.subtitle}
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${
            NEU_BIS_5 > Date.now() ? "rounded-lg py-1 bg-brand-500/10 ring-1 ring-brand-500/25 " : ""
          }${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <span className="whitespace-nowrap">↳ {t("nerd.part").replace("{n}", "5")}: {t("nav.nerd5")}</span>
          {NEU_BIS_5 > Date.now() && (
            <span title={t("badge.new")} aria-label={t("badge.new")}
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />
          )}
        </NavLink>
        <NavLink to="/nerd-analysen-6" end title={NERD6[lang]?.subtitle ?? NERD6.en?.subtitle}
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${
            NEU_BIS_6 > Date.now() ? "rounded-lg py-1 bg-brand-500/10 ring-1 ring-brand-500/25 " : ""
          }${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <span className="whitespace-nowrap">↳ {t("nerd.part").replace("{n}", "6")}: {t("nav.nerd6")}</span>
          {NEU_BIS_6 > Date.now() && (
            <span title={t("badge.new")} aria-label={t("badge.new")}
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />
          )}
        </NavLink>
        {teilNeu(7, true)}
        {teilNeu(8, true)}
        {teilNeu(9, true)}
        {/* Teil 10: ENTWURF (18.12.2026, Jan: „nur fuer admins verlinken") — Menue nur fuer Admins, sonst nirgends verlinkt. */}
        {isAdmin && (
          <NavLink to="/nerd-analysen-10" end title={NERD10.en?.subtitle}
            className={({ isActive }) => `mt-1 flex items-center gap-1.5 rounded-lg px-3 py-1 pl-[26px] text-xs ring-1 ring-amber-500/30 ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
            <span className="whitespace-nowrap">↳ {t("nerd.part").replace("{n}", "10")}: {(NERD10[lang] ?? NERD10.en)?.nav} (draft)</span>
          </NavLink>
        )}
        {/* Fliegende Sprints (09.11.2026): oeffentlich, nur Englisch; zwei Wochen als neu markiert (statt Open Discussions). */}
        <NavLink to="/nerd-analysen-sprints" end
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 pl-[26px] text-xs ${
            NEU_BIS_SPRINTS > Date.now() ? "rounded-lg py-1 bg-brand-500/10 ring-1 ring-brand-500/25 " : ""
          }${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <span className="whitespace-nowrap">↳ Flying sprints</span>
          {NEU_BIS_SPRINTS > Date.now() && (
            <span title={t("badge.new")} aria-label={t("badge.new")}
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-brand-400" />
          )}
        </NavLink>
        {/* Derselbe Fall eine Zeile tiefer: stand ebenfalls fest auf Deutsch. */}
        <NavLink to="/systemarchitektur" end title={t("nav.arch")}
          className={({ isActive }) => `mt-2 flex items-center gap-1.5 px-3 text-xs ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          <ServerIcon className="h-4 w-4" /> {t("nav.arch")}
        </NavLink>
        {/* Social-Kanäle (Icons wie auf der öffentlichen Startseite) */}
        <a href="https://www.youtube.com/@pumpfoil-org/shorts" target="_blank" rel="noopener noreferrer"
          className="mt-2 flex items-center gap-1.5 px-3 text-xs text-slate-400 hover:text-slate-300">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden="true">
            <path d="M23 12s0-3.5-.4-5.1a2.6 2.6 0 0 0-1.8-1.8C19.2 4.7 12 4.7 12 4.7s-7.2 0-8.8.4A2.6 2.6 0 0 0 1.4 6.9C1 8.5 1 12 1 12s0 3.5.4 5.1a2.6 2.6 0 0 0 1.8 1.8c1.6.4 8.8.4 8.8.4s7.2 0 8.8-.4a2.6 2.6 0 0 0 1.8-1.8C23 15.5 23 12 23 12ZM9.8 15.3V8.7l6 3.3-6 3.3Z" />
          </svg>
          YouTube
        </a>
        <a href="https://www.instagram.com/pumpfoil_org/" target="_blank" rel="noopener noreferrer"
          className="mt-1 flex items-center gap-1.5 px-3 text-xs text-slate-400 hover:text-slate-300">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <rect x="2" y="2" width="20" height="20" rx="5" />
            <circle cx="12" cy="12" r="4" />
            <circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none" />
          </svg>
          Instagram
        </a>
        <a href="https://www.tiktok.com/@pumpfoil.org" target="_blank" rel="noopener noreferrer"
          className="mt-1 flex items-center gap-1.5 px-3 text-xs text-slate-400 hover:text-slate-300">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden="true">
            <path d="M16.5 3c.3 2.2 1.5 3.7 3.6 4v2.5c-1.3.1-2.5-.2-3.6-.9v5.9c0 3.3-2.4 5.5-5.4 5.5A5.2 5.2 0 0 1 6 14.9c0-3.2 3-5.6 6.3-4.8v2.7a2.3 2.3 0 0 0-1-.2 2.5 2.5 0 0 0 .1 5c1.4 0 2.5-1.1 2.5-2.7V3h2.6Z" />
          </svg>
          TikTok
        </a>
        <a href="https://www.facebook.com/pumpfoil" target="_blank" rel="noopener noreferrer"
          className="mt-1 flex items-center gap-1.5 px-3 text-xs text-slate-400 hover:text-slate-300">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden="true">
            <path d="M22 12a10 10 0 1 0-11.6 9.9v-7H7.9V12h2.5V9.8c0-2.5 1.5-3.8 3.7-3.8 1.1 0 2.2.2 2.2.2v2.4h-1.2c-1.2 0-1.6.8-1.6 1.6V12h2.7l-.4 2.9h-2.3v7A10 10 0 0 0 22 12Z" />
          </svg>
          Facebook
        </a>
        <a href="https://www.xiaohongshu.com/user/profile/6a9ef5d1000000000301c6a6"
          target="_blank" rel="noopener noreferrer"
          className="mt-1 flex items-center gap-1.5 px-3 text-xs text-slate-400 hover:text-slate-300">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <rect x="2" y="2" width="20" height="20" rx="5" />
            <path d="M7 8.6c1.7-.7 3.3-.7 5 0 1.7-.7 3.3-.7 5 0v6.8c-1.7-.7-3.3-.7-5 0-1.7-.7-3.3-.7-5 0V8.6Z" />
            <path d="M12 8.6v6.8" />
          </svg>
          RedNote
        </a>
        <Link to={warumPfad(lang)} className="mt-1 px-3 text-xs text-slate-400 hover:text-slate-300">
          {t("nav.why")}
        </Link>
        </div>)}
        </>)}
        <Link to="/impressum" className="mt-1 px-3 text-xs text-slate-400 hover:text-slate-300">
          {t("nav.imprint")}
        </Link>
      </aside>

      {/* Mobile-Topbar (Safe-Area oben fuer iPhone-Notch/Statusleiste) */}
      <header
        className="flex items-center justify-between border-b border-slate-800/60 px-4 pb-3 md:hidden"
        style={{ paddingTop: "calc(0.75rem + env(safe-area-inset-top))" }}
      >
        <Link to="/">
          <BrandLogo className="h-7" />
        </Link>
        <div className="flex items-center gap-2">
          {/* Import/Upload nur auf der Sessions-Seite (nur Icon); im Profil gibt es einen eigenen Einstieg. */}
          {onSessions && (
            <Link
              to="/import"
              aria-label={t("import.short")}
              title={t("import.short")}
              className="inline-flex items-center rounded-lg bg-brand-500 p-1.5 font-semibold text-slate-950 hover:bg-brand-400"
            >
              <UploadIcon className="h-4 w-4" />
            </Link>
          )}
          <ThemeToggle />
          <button onClick={logout} className="text-slate-300" aria-label={t("nav.logout")}>
            <LogoutIcon />
          </button>
        </div>
      </header>

      {/* Inhalt */}
      {/* pb groß genug, dass Seiteninhalt über die mobile Tab-Leiste UND den
          schwebenden Vergleichs-Button (CompareBar, bottom-20) gescrollt werden kann. */}
      <main className="min-w-0 flex-1 overflow-x-clip px-4 py-5 pb-32 md:px-8 md:pb-20">
        <AssistentBand />
        <FeedbackRequestBanner />
        {/* Rueckfall fuer Seiten ohne eigenen Pfeil in der Titelzeile (s. components/ZurueckPfeil.tsx). */}
        {!hauptseite && !seitenPfeil && <div className="mb-2"><ZurueckPfeil rahmen /></div>}
        {children ?? <Outlet />}
      </main>

      {/* Mobile-Bottom-Nav (Safe-Area unten fuer iPhone-Home-Indicator) */}
      <nav
        className="fixed inset-x-0 bottom-0 z-[1000] flex border-t border-slate-800 bg-slate-950/95 backdrop-blur md:hidden"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        {navItems.map((it) => (
          <NavLink
            key={it.to}
            to={navZiel(it)}
            end={it.end}
            onClick={navKlick(it)}
            aria-label={it.nurIcon ? t(it.labelKey) : undefined}
            title={it.nurIcon ? t(it.labelKey) : undefined}
            className={({ isActive }) =>
              `flex flex-1 flex-col items-center gap-1 py-3 text-xs ${it.nurIcon ? "justify-center" : ""} ${
                isActive ? "nav-active" : "text-slate-200"
              }`
            }
          >
            {it.nurIcon ? <SettingsIcon className="h-7 w-7" /> : <><it.icon /> {it.shortKey ? t(it.shortKey) : t(it.labelKey)}</>}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

/**
 * „Zurueck zum Einrichtungs-Assistenten" — Band ueber dem Inhalt, solange der Assistent laeuft
 * (Vorgabe Jan, 11.09.2026). Es gibt Wege aus dem Assistenten heraus, die wir nicht abschaffen
 * wollen: die ausfuehrliche Uhren-Anleitung, und der OAuth-Sprung zum Hersteller geht gar nicht
 * anders (dessen Rueckweg liegt serverseitig fest auf /konten). Statt die Links zu entfernen,
 * fuehrt von jeder Seite EIN Weg zurueck.
 *
 * Der Merker ist `localStorage`, nicht der Server-Merker `settings.onboarding`: dieser hier sagt
 * „gerade mitten drin", jener „einmal durch" — zwei verschiedene Fragen. Geloescht wird er von
 * „Nicht mehr zeigen" und „Fertig", also bei „beendet oder abgebrochen". „Spaeter fortsetzen"
 * laesst ihn ABSICHTLICH stehen: dieser Ausgang verspricht die Rueckkehr, und das Band ist der
 * Weg dorthin (samt gemerktem Schritt). Los wird man es also ueber den Assistenten selbst.
 * Auf /onboarding zeigt es sich nicht — dort steht man ja schon.
 */
function AssistentBand() {
  const t = useT();
  const ort = useLocation();
  // Bei jedem Seitenwechsel neu lesen: der Merker aendert sich ausserhalb von React (im
  // Assistenten), ein einmaliges Lesen beim Aufbau wuerde das Band nicht wieder verschwinden
  // lassen.
  const offen = istOffen();
  if (!offen || ort.pathname.startsWith("/onboarding")) return null;
  return (
    <Link to="/onboarding"
      className="mb-4 flex items-center gap-2 rounded-xl border border-brand-500/40 bg-brand-500/10 px-3 py-2.5 font-medium text-slate-100 hover:border-brand-400">
      <ChevronIcon className="h-4 w-4 rotate-180 shrink-0 text-brand-400" />
      {t("onb.resume")}
    </Link>
  );
}
