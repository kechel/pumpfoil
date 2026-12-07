import { useEffect, useState } from "react";
import FedLogin from "../federation/FedLogin";   // Federation
import { Link } from "react-router-dom";
import { leerePersoenlicheCaches } from "../lib/pwaCache";
import { api, setToken } from "../lib/api";
import { Button, Card, ErrorBox } from "../components/ui";
import { PROVIDER_ICONS, FacebookGlyphIcon } from "../components/BrandIcons";
import { useI18n, TFunc } from "../i18n";
import { LanguageSelect } from "../components/LanguageSelect";
import { ThemeToggle } from "../components/ThemeToggle";
import { useKopie } from "../lib/lesendeKopie";
import { useAuftritt } from "../federation/auftritt";   // Federation: Registrierung abschaltbar

/**
 * Knopf-Fassung je Anbieter — jeweils die OFFIZIELLE (Vorgabe Jan, 12.09.2026: „ich mag lieber
 * immer die perfekte offizielle variante, das ist auch wiedererkennung fuer die nutzer").
 *
 * Jeder Anbieter schreibt etwas anderes vor, deshalb sieht die Reihe absichtlich uneinheitlich
 * aus. Je Modus die vorgesehene Fassung, weil unsere Seite hell UND dunkel kann:
 *   · Google — hell: weiss mit Rahmen #747775 und Text #1F1F1F; dunkel: #131314 mit Rahmen
 *     #8E918F und Text #E3E3E3. Das „G" bleibt vierfarbig.
 *   · Apple — hell: schwarzer Knopf mit weissem Zeichen; dunkel: weisser Knopf mit schwarzem
 *     Zeichen. Beide Fassungen stehen so in den „Sign in with Apple"-Vorgaben; das Zeichen nimmt
 *     ueber `currentColor` von selbst die richtige Farbe.
 *   · Facebook — #1877F2 mit weisser Schrift und weisser Buchstabenform, in beiden Modi.
 * Der Wortlaut („Weiter mit …") ist bei allen dreien zugelassen.
 *
 * Nicht erfuellbar und bewusst hingenommen: die Hausschriften (Roboto bei Google, SF Pro bei
 * Apple). Wir setzen die Systemschrift wie auf der ganzen Seite.
 *
 * HIER KEINE `slate`-KLASSEN VERWENDEN, auch nicht fuers Ueberfahren. Der Hellmodus dreht die
 * slate-Skala ueber CSS-Variablen um (index.css) — `hover:bg-slate-50` wurde im Hellmodus also
 * zu einem DUNKLEN Grund unter dunkler Schrift, und der Knopf war beim Ueberfahren nicht mehr zu
 * lesen (Jans Befund, 12.09.2026). Diese Knoepfe tragen feste Markenfarben und duerfen an der
 * Umkehr gar nicht teilnehmen: jeder Zustand als eigener Hexwert.
 */
const PROVIDER_STYLE: Record<string, string> = {
  google:
    "border-[#747775] bg-white text-[#1f1f1f] hover:bg-[#f8f9fa] " +
    "dark:border-[#8e918f] dark:bg-[#131314] dark:text-[#e3e3e3] dark:hover:bg-[#1e1f20]",
  apple:
    "border-black bg-black text-white hover:bg-[#1a1a1a] " +
    "dark:border-white dark:bg-white dark:text-black dark:hover:bg-[#f0f0f0]",
  facebook:
    "border-[#1877f2] bg-[#1877f2] text-white hover:bg-[#166fe0] " +
    "dark:border-[#1877f2] dark:bg-[#1877f2] dark:hover:bg-[#166fe0]",
};

// Neutraler Rueckfall fuer Anbieter ohne eigene Vorgabe (Strava, Garmin …).
const PROVIDER_STYLE_STD =
  "border-slate-700 bg-slate-800/60 text-slate-100 hover:bg-slate-700";

/** `?next=` auch ueber Google/Apple/… halten: deren Ruecksprung landet immer auf `/` (#token=…) und kennt das Ziel
 *  nicht. Darum merken wir es hier; App.tsx fuehrt nach dem Laden des Profils dorthin (Jan, 01.11.2026: „Anmelden und
 *  beitreten" auf einer Event-Seite endete mit neuem Konto im Einrichtungs-Assistenten statt im Team). */
export const NACH_LOGIN_MERKER = "foil_nach_login";
export function sichererPfad(ziel: string | null | undefined): string | null {
  // Nur eigene Pfade, kein Backslash (s. unten bei nav): sonst offene Weiterleitung.
  return ziel && ziel.startsWith("/") && !ziel.startsWith("//") && !ziel.includes("\\") ? ziel : null;
}
function nachLoginMerken() {
  const ziel = sichererPfad(new URLSearchParams(window.location.search).get("next"));
  try { if (ziel) localStorage.setItem(NACH_LOGIN_MERKER, ziel); } catch { /* privates Fenster: dann eben ohne */ }
}

export default function Login() {
  const { t, lang } = useI18n();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [isRegister, setIsRegister] = useState(false);
  const regAus = !!useAuftritt()?.schalter?.registrierung_aus;   // Federation-Knoten mit „Registrierung aus"
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [forgotMsg, setForgotMsg] = useState<string | null>(null);
  const [providers, setProviders] = useState<{ id: string; label: string; note?: string }[]>([]);
  const { kopie } = useKopie();

  // `?show=<anbieter>` aus der Adresszeile durchreichen: macht einen noch versteckten
  // Anmelde-Knopf sichtbar, ohne ihn fuer alle freizuschalten (Meta-App-Review, 15.09.2026).
  useEffect(() => {
    const show = new URLSearchParams(window.location.search).get("show") || undefined;
    api.oauthProviders(show).then(setProviders).catch(() => {});
  }, []);

  function forgot() {
    setError(null); setForgotMsg(null);
    if (!email) { setError(t("login.enterEmail")); return; }
    api.forgotPassword(email).catch(() => {});
    setForgotMsg(t("login.resetSent"));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = isRegister
        ? await api.register(email, password, displayName, lang)
        : await api.login(email, password);
      await leerePersoenlicheCaches();   // Antworten des vorigen Kontos (SW cacht nach URL) — 02.12.2026
      setToken(res.access_token);
      try { localStorage.removeItem(NACH_LOGIN_MERKER); } catch { /* egal */ }   // Ziel kommt hier aus ?next=
      // `?next=` fuehrt nach der Anmeldung dorthin zurueck, wo man hinwollte — gebraucht seit
      // 25.09.2026 von der OAuth-Zustimmungsseite, die man aus einem fremden Programm heraus
      // aufruft. NUR eigene Pfade: ein „next" mit Gegenstelle waere eine offene Weiterleitung,
      // mit der man von unserer Adresse aus auf eine fremde Seite schicken koennte.
      const ziel = new URLSearchParams(window.location.search).get("next") || "";
      // Kein Backslash: Browser lesen „/\\evil.de" wie „//evil.de" (react-router 6, GHSA-wrjc-x8rr-h8h6).
      // Harte Navigation wie beim Abmelden (02.12.2026): Merker auf Modulebene (Admin-Stand, Einwilligung,
      // Accel-Vorgabe …) gehoerten sonst noch zum vorigen Konto, wenn man ohne Abmelden das Konto wechselt.
      window.location.assign(ziel.startsWith("/") && !ziel.startsWith("//") && !ziel.includes("\\") ? ziel : "/home");
    } catch (err) {
      setError(humanError(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative flex min-h-[100dvh] items-center justify-center overflow-hidden p-4">
      {/* Hintergrund-Video (stumm, loop, textfrei). Browser wählt Hoch-/Querformat per
          media-Query. Bei „reduzierter Bewegung" ausgeblendet -> Poster/Hintergrund bleibt. */}
      <video
        autoPlay
        muted
        loop
        playsInline
        preload="metadata"
        poster="/login-bg-landscape-poster.jpg"
        className="pointer-events-none absolute inset-0 h-full w-full object-cover motion-reduce:hidden"
      >
        <source src="/login-bg-portrait.mp4" media="(max-aspect-ratio: 1/1)" type="video/mp4" />
        <source src="/login-bg-landscape.mp4" type="video/mp4" />
      </video>
      {/* Abdunkelung für Lesbarkeit der Card. */}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-slate-950/60 to-slate-950/90" />
      {/* wie in Landing: unter der iPhone-Statusleiste waere der Schalter nicht erreichbar */}
      <div className="absolute right-4 z-10" style={{ top: "calc(1rem + env(safe-area-inset-top))" }}><ThemeToggle /></div>
      <Card className="relative z-10 w-full max-w-sm p-7">
        <div className="mb-6 flex flex-col items-center text-center">
          <h1>
            <img src="/wordmark-stacked-dark.png" alt="Pumpfoil.org — Track every pump" className="logo-dark mx-auto h-20 w-auto max-w-none" />
            <img src="/wordmark-stacked-light.png" alt="Pumpfoil.org — Track every pump" className="logo-light mx-auto h-20 w-auto max-w-none" />
          </h1>
          <p className="mt-3 text-sm text-slate-300">
            {isRegister ? t("login.createAccount") : t("login.welcomeBack")}
          </p>
        </div>
        <form onSubmit={submit} className="flex flex-col gap-3">
          <input
            type="email"
            placeholder={t("login.email")}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            className="rounded-xl border border-slate-700 bg-slate-800/60 px-4 py-3 outline-none focus:border-brand-500"
          />
          <input
            type="password"
            placeholder={t("login.password")}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
            className="rounded-xl border border-slate-700 bg-slate-800/60 px-4 py-3 outline-none focus:border-brand-500"
          />
          {isRegister && (
            <input
              type="text"
              placeholder={t("login.displayName")}
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              required
              minLength={2}
              maxLength={40}
              className="rounded-xl border border-slate-700 bg-slate-800/60 px-4 py-3 outline-none focus:border-brand-500"
            />
          )}
          {error && <ErrorBox message={error} />}
          {forgotMsg && <p className="text-xs text-emerald-400">{forgotMsg}</p>}
          <Button type="submit" className="mt-1 w-full">
            {busy ? "…" : isRegister ? t("login.register") : t("login.login")}
          </Button>
        </form>
        {!isRegister && (
          <button onClick={forgot} className="mt-3 w-full text-center text-xs text-slate-400 hover:text-slate-200">
            {t("login.forgot")}
          </button>
        )}
        {!regAus && <button
          className={`mt-4 w-full text-center font-semibold ${
            isRegister ? "text-sm text-slate-300 hover:text-slate-200" : "text-brand-400 hover:text-brand-300"
          }`}
          onClick={() => {
            setIsRegister(!isRegister);
            setError(null);
          }}
        >
          {isRegister ? t("login.haveAccount") : t("login.newHere")}
        </button>}
        {/* Auf der lesenden Kopie geht nur E-Mail + Passwort (docs/ERSATZ-SERVER.md): die Anbieter leiten nur auf den
            Hauptserver zurueck. */}
        {kopie && (
          <p role="status" className="mt-5 rounded-lg bg-amber-500/10 px-3 py-2 text-center text-amber-700 dark:text-amber-300">
            {t("kopie.login")}
          </p>
        )}
        {!kopie && providers.length > 0 && (
          <div className="mt-5">
            <div className="mb-3 flex items-center gap-3 text-xs text-slate-500">
              <span className="h-px flex-1 bg-slate-700" />{t("login.or")}<span className="h-px flex-1 bg-slate-700" />
            </div>
            <div className="flex flex-col gap-2">
              {providers.map((p) => {
                // Auf dem blauen Facebook-Knopf die weisse Buchstabenform, sonst das runde Zeichen.
                const Icon = p.id === "facebook" ? FacebookGlyphIcon : PROVIDER_ICONS[p.id];
                return (
                  // Eigener Rahmen je Anbieter, damit ein Hinweis ueber SEINEM Knopf steht.
                  <div key={p.id} className="flex flex-col gap-1">
                    {p.note && (
                      <span className="text-center text-xs text-amber-700 dark:text-amber-300">{p.note}</span>
                    )}
                    <a
                      href={`/api/auth/oauth/${p.id}/start?lang=${encodeURIComponent(lang)}`}
                      onClick={nachLoginMerken}
                      className={`flex items-center justify-center gap-2.5 rounded-xl border px-4 py-2.5 text-sm font-medium transition-colors ${PROVIDER_STYLE[p.id] ?? PROVIDER_STYLE_STD}`}
                    >
                      {Icon && <Icon className="h-5 w-5" />}
                      {t("login.continueWith", { provider: p.label })}
                    </a>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <FedLogin />

        <div className="mt-5 flex flex-col items-center gap-3">
          <LanguageSelect className="text-sm" />
          <Link to="/impressum" className="text-xs text-slate-400 hover:text-slate-300">
            {t("nav.imprint")}
          </Link>
        </div>
      </Card>
    </div>
  );
}

function humanError(err: unknown, t: TFunc): string {
  const s = String(err);
  if (s.includes("Anzeigename ist bereits")) return t("login.nameTaken");
  if (s.includes("Anzeigename muss")) return t("login.nameLen");
  if (s.includes("401")) return t("login.badCreds");
  if (s.includes("409")) return t("login.emailTaken");
  if (s.includes("429")) return t("login.tooMany");
  return s.replace(/^Error:\s*/, "");
}
