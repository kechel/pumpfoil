// Leichtgewichtige i18n ohne externe Dependency.
// Fehlende Keys fallen auf `en` zurück, dann auf `de` (Voll-Bestand), zuletzt wird der Key
// selbst zurückgegeben (im Dev sichtbar). Neue Sprachen zeigen fehlende Strings also Englisch.
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { kartenSprache, kartenTexte } from "../lib/mapTiles";
import { api, getToken } from "../lib/api";
// Nur Deutsch und Englisch stecken im Haupt-Bundle (beide sind Rueckfall-Stufen von t()). Die uebrigen
// 16 Sprachen laedt `ladeSprache` bei Bedarf als eigene Datei — vorher lagen alle 18 (rund 3 MB Quelltext)
// in index.js, das riss am 23.10.2026 die Precache-Grenze von 5 MiB (CI-Web-Build rot).
import de from "./locales/de";
import en from "./locales/en";
import { setzeSeitensprache } from "../lib/time";

export type Lang = "de" | "gsw" | "de-AT" | "en" | "fr" | "it" | "es" | "fi" | "nl" | "cs"
  | "pl" | "pt" | "pt-PT" | "ja" | "zh" | "ru" | "id" | "nb" | "hr" | "da" | "sv" | "hu";

export type Dict = Record<string, string>;

// Auswahl-Metadaten: Landesflagge + Eigenbezeichnung in der jeweiligen Sprache.
export const LANGS: { code: Lang; flag: string; native: string }[] = [
  { code: "de", flag: "🇩🇪", native: "Deutsch" },
  { code: "gsw", flag: "🇨🇭", native: "Schwiizerdütsch" },
  { code: "de-AT", flag: "🇦🇹", native: "Österreichisch" },
  { code: "en", flag: "🇬🇧", native: "English" },
  { code: "fr", flag: "🇫🇷", native: "Français" },
  { code: "it", flag: "🇮🇹", native: "Italiano" },
  { code: "es", flag: "🇪🇸", native: "Español" },
  { code: "fi", flag: "🇫🇮", native: "Suomi" },
  { code: "nl", flag: "🇳🇱", native: "Nederlands" },
  { code: "cs", flag: "🇨🇿", native: "Čeština" },
  { code: "pl", flag: "🇵🇱", native: "Polski" },
  { code: "pt", flag: "🇧🇷", native: "Português (Brasil)" },
  { code: "pt-PT", flag: "🇵🇹", native: "Português (Portugal)" },
  { code: "ja", flag: "🇯🇵", native: "日本語" },
  { code: "zh", flag: "🇨🇳", native: "中文" },
  { code: "ru", flag: "🇷🇺", native: "Русский" },
  { code: "id", flag: "🇮🇩", native: "Bahasa Indonesia" },
  { code: "nb", flag: "🇳🇴", native: "Norsk" },
  { code: "hr", flag: "🇭🇷", native: "Hrvatski" },
  { code: "da", flag: "🇩🇰", native: "Dansk" },
  { code: "sv", flag: "🇸🇪", native: "Svenska" },
  { code: "hu", flag: "🇭🇺", native: "Magyar" },
];

const DICTS: Partial<Record<Lang, Dict>> = { de, en };
const NACHLADEN: Record<Exclude<Lang, "de" | "en">, () => Promise<{ default: Dict }>> = {
  gsw: () => import("./locales/gsw"), "de-AT": () => import("./locales/de-AT"), fr: () => import("./locales/fr"),
  it: () => import("./locales/it"), es: () => import("./locales/es"), fi: () => import("./locales/fi"),
  nl: () => import("./locales/nl"), cs: () => import("./locales/cs"), pl: () => import("./locales/pl"),
  pt: () => import("./locales/pt"), "pt-PT": () => import("./locales/pt-PT"), ja: () => import("./locales/ja"),
  zh: () => import("./locales/zh"), ru: () => import("./locales/ru"), id: () => import("./locales/id"),
  nb: () => import("./locales/nb"), hr: () => import("./locales/hr"),
  da: () => import("./locales/da"), sv: () => import("./locales/sv"), hu: () => import("./locales/hu"),
};

// Sprachen, deren Rueckfall NICHT Englisch ist: Mundarten fallen auf ihre Hochsprache.
// gsw und de-AT sind Mundart-Faerbungen und decken nur einen Teil der Keys ab.
// pt-PT ist dagegen VOLLSTAENDIG — die Bruecke ist dort nur ein Netz: kommt ein neuer
// Key nach pt.ts und wird pt-PT.ts vergessen, sieht Portugal brasilianisch statt englisch.
const BRUECKE: Partial<Record<Lang, Lang>> = { gsw: "de", "de-AT": "de", "pt-PT": "pt" };

const LS_KEY = "foil_lang";

function isLang(x: string | null): x is Lang {
  return !!x && LANGS.some((l) => l.code === x);
}

/** Sprache (und ihre Bruecke, z. B. gsw -> de, pt-PT -> pt) laden, falls noch nicht da. main.tsx wartet
 *  darauf vor dem ersten Rendern, damit niemand kurz Englisch sieht. Scheitert das Laden (offline ohne
 *  Cache), bleibt der Rueckfall auf Englisch/Deutsch — nie eine leere Seite. */
export async function ladeSprache(l: Lang): Promise<void> {
  const noetig = [l, BRUECKE[l]].filter((x): x is Lang => !!x && !DICTS[x]);
  await Promise.all(noetig.map(async (x) => {
    try {
      DICTS[x] = (await NACHLADEN[x as keyof typeof NACHLADEN]()).default;
    } catch {
      /* Rueckfall auf en/de */
    }
  }));
}

// HTML-lang-Attribut (Dialekte auf passende BCP-47-Codes mappen).
function htmlLang(l: Lang): string {
  // "pt" ist bei uns die brasilianische Fassung — wie bei YouTube, wo `pt` Brasilien meint
  // und `pt-PT` die Abweichung ist. Fuer Browser und Suchmaschinen wird daraus pt-BR.
  if (l === "gsw") return "de-CH";
  if (l === "pt") return "pt-BR";
  return l;
}

/**
 * Sprachpraefix der Adresse, z. B. "/en/" -> "en". Nur bekannte Codes zaehlen; alles andere
 * ergibt null, damit `/login` oder `/impressum` nicht als Sprache missverstanden werden.
 *
 * Das gibt es, damit jede Sprache eine EIGENE Adresse hat (Jan, 06.09.2026). Vorher lagen alle
 * 17 Sprachen auf `/` und die Wahl stand nur im localStorage — fuer eine Suchmaschine ist das
 * eine einzige deutsche Seite. Mit `/en/`, `/fr/` … kann jede Sprache fuer sich ranken, und die
 * `hreflang`-Angaben in `index.html` sagen Google, dass es Uebersetzungen derselben Seite sind.
 */
export function langAusPfad(pfad?: string): Lang | null {
  const teil = (pfad ?? window.location.pathname).split("/")[1] || "";
  return isLang(teil) ? teil : null;
}

export function detectInitialLang(): Lang {
  // Die Adresse schlaegt alles: wer `/fr/` aufruft, will Franzoesisch sehen — auch wenn im
  // localStorage noch Deutsch von einem frueheren Besuch steht.
  const ausPfad = langAusPfad();
  if (ausPfad) return ausPfad;
  const saved = localStorage.getItem(LS_KEY);
  if (isLang(saved)) return saved;
  const nav = (navigator.language || "").toLowerCase();
  // Regional-Varianten vor dem generischen "de": Österreich -> de-AT, Schweiz -> Schwiizerdütsch.
  if (nav.startsWith("de-at")) return "de-AT";
  if (nav.startsWith("de-ch") || nav.startsWith("gsw")) return "gsw";
  if (nav.startsWith("de")) return "de";
  if (nav.startsWith("fr")) return "fr";
  if (nav.startsWith("it")) return "it";
  if (nav.startsWith("es")) return "es";
  if (nav.startsWith("fi")) return "fi";
  if (nav.startsWith("nl")) return "nl";
  if (nav.startsWith("cs")) return "cs";
  if (nav.startsWith("pl")) return "pl";
  if (nav.startsWith("pt-pt")) return "pt-PT";
  if (nav.startsWith("pt")) return "pt";
  if (nav.startsWith("ja")) return "ja";
  if (nav.startsWith("zh")) return "zh";
  if (nav.startsWith("ru")) return "ru";
  if (nav.startsWith("id")) return "id";
  // Norwegisch: Geraete melden nb-NO (Bokmaal), nn-NO (Nynorsk) oder das generische "no".
  // Alle drei landen auf unserer Bokmaal-Uebersetzung — Nynorsk-Leser sind Bokmaal gewohnt,
  // und eine zweite norwegische Norm zu pflegen waere fuer den Nutzen zu viel.
  if (nav.startsWith("nb") || nav.startsWith("nn") || nav.startsWith("no")) return "nb";
  if (nav.startsWith("hr")) return "hr";
  if (nav.startsWith("da")) return "da";
  if (nav.startsWith("sv")) return "sv";
  if (nav.startsWith("hu")) return "hu";
  if (nav.startsWith("en")) return "en";
  return "en";   // unbekannte Browsersprache -> Englisch (nicht Deutsch)
}

export type TFunc = (key: string, vars?: Record<string, string | number>) => string;

interface I18nCtx {
  lang: Lang;
  setLang: (l: Lang, opts?: { persist?: boolean }) => void;
  t: TFunc;
}

const Ctx = createContext<I18nCtx | null>(null);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>(detectInitialLang);
  setzeSeitensprache(htmlLang(lang));   // schon beim Rendern, damit die Kinder das Datum gleich in der neuen Sprache schreiben
  // Zaehler, damit t() nach dem Nachladen einer Sprache neu gebaut wird.
  const [geladen, setGeladen] = useState(0);
  useEffect(() => {
    if (DICTS[lang] && (!BRUECKE[lang] || DICTS[BRUECKE[lang]!])) return;
    let aktiv = true;
    ladeSprache(lang).then(() => { if (aktiv) setGeladen((n) => n + 1); });
    return () => { aktiv = false; };
  }, [lang]);

  useEffect(() => {
    document.documentElement.lang = htmlLang(lang);
    localStorage.setItem(LS_KEY, lang);
  }, [lang]);

  const setLang = useCallback((l: Lang, opts?: { persist?: boolean }) => {
    setLangState(l);
    // Eingeloggt: Präferenz serverseitig sichern (außer beim Anwenden der Server-Sprache).
    if (opts?.persist !== false && getToken()) {
      api.updateLanguage(l).catch(() => {});
    }
  }, []);

  const t = useCallback<TFunc>(
    (key, vars) => {
      // Rueckfall: eigene Sprache -> Bruecke -> Englisch -> Deutsch -> der Key selbst.
      //
      // Die Bruecke ist der Punkt: gsw und de-AT sind Mundart-Faerbungen des Deutschen und
      // decken nur einen Teil der Keys ab (gsw 1082 von 1612, de-AT 1103) — beide Dateien sagen
      // im eigenen Kopf "fehlende Keys fallen auf Hochdeutsch zurueck". Genau das tat der Code
      // NICHT: er ging zuerst auf Englisch, also sahen Schweizer und oesterreichische Nutzer
      // rund 500 Texte auf Englisch statt auf Deutsch (gefunden 31.08. beim Sprachdurchgang).
      const bruecke = BRUECKE[lang];
      const nach = (k: string) => DICTS[lang]?.[k] ?? (bruecke ? DICTS[bruecke]?.[k] : undefined) ?? en[k] ?? de[k];
      // Gemischte Sportarten (server/app/sportmix.py, 08.11.2026): „cls.sport.pumpfoil+foil_scoot" aus den Namen der
      // Teile zusammensetzen („Pumpfoil + Foil Scoot") — so stimmt jede Stelle, die eine Sportart beschriftet.
      if (key.startsWith("cls.sport.") && key.includes("+") && nach(key) === undefined) {
        return key.slice(10).split("+").filter(Boolean).map((x) => nach(`cls.sport.${x}`) ?? x).join(" + ");
      }
      let s = nach(key) ?? key;
      if (vars) {
        for (const k of Object.keys(vars)) {
          s = s.replace(new RegExp(`\\{${k}\\}`, "g"), String(vars[k]));
        }
      }
      return s;
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [lang, geladen]
  );

  // Offene Karten mitnehmen (Knoepfe, Schutzgebiet-Fenster) — s. lib/mapTiles.ts kartenSprache
  useEffect(() => { kartenSprache(kartenTexte(t)); }, [t]);

  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>;
}

export function useI18n(): I18nCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("useI18n outside provider");
  return c;
}

// Bequemer Hook, wenn nur die t-Funktion gebraucht wird.
export function useT(): TFunc {
  return useI18n().t;
}

// Zahlen-Gruppierung folgt der UI-SPRACHE, nicht der Browsersprache: `toLocaleString()` ohne
// Argument nimmt die Systemsprache, dadurch stand in der englischen Oberflaeche "328.104"
// statt "328,104" (gemeldet 20.08.). Dialekte auf ihre BCP-47-Codes (htmlLang) mappen, damit
// z. B. de-CH sein Hochkomma bekommt. Kein Intl -> unformatierte Zahl statt Absturz.
export function formatNumber(n: number, lang: Lang, opts?: Intl.NumberFormatOptions): string {
  try {
    return new Intl.NumberFormat(htmlLang(lang), opts).format(n);
  } catch {
    return String(n);
  }
}

// Hook-Variante fuer Komponenten: haengt an der aktuellen UI-Sprache.
export function useNumberFormat(): (n: number, opts?: Intl.NumberFormatOptions) => string {
  const { lang } = useI18n();
  return useCallback((n: number, opts?: Intl.NumberFormatOptions) => formatNumber(n, lang, opts), [lang]);
}
