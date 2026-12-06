// Federation-Texte in allen App-Sprachen (06.12.2026 — Jan: „bitte jetzt alles in alle Sprachen übersetzen").
// Eigenes Woerterbuch neben den Haupt-Locales (web/src/i18n/locales), damit Uebersetzer je Sprache EINE Datei bearbeiten:
// web/src/federation/i18n/<sprache>.ts, flach Schluessel -> Text, Platzhalter {name} wie im Haupt-i18n, **fett** fuer
// hervorgehobene Stellen (FtFett). de.ts ist die Quelle (Typ FedKey), en.ts muss vollstaendig sein (tsc prueft das),
// alle anderen duerfen Luecken haben.
//
// Rueckfall je Schluessel: eigene Sprache -> de (nur de-AT und gsw, Mundarten) bzw. en (alle anderen) — wie die
// Haupt-i18n (BRUECKE). Geladen wird per dynamischem Import je Sprache (eigene Datei im Build, nicht im index.js —
// Precache-Grenze, Memory web-bundle-precache-grenze); bis die Datei da ist, liefert ft() einen leeren Text.
//
// Zustimmungstexte (Schluessel consent.* und event.b.*) gelten rechtlich in der deutschen Fassung; die Textfassungen
// (transparenz.TEXT_FASSUNG, server register.FASSUNGEN) beziehen sich auf Deutsch + Englisch. Alle anderen Sprachen sind
// Lesehilfen (UebersetzungHinweis). Server-Abschrift: server/app/federation/texte/<sprache>.json (Test vergleicht).
import { Fragment, createElement, useCallback, useEffect, useReducer, type ReactNode } from "react";
import { useI18n } from "../../i18n";
import type { FedKey } from "./de";

export type { FedKey };
type Woerter = Partial<Record<FedKey, string>>;
export type FtVars = Record<string, string | number | null | undefined>;
export type FtFunc = (key: FedKey, vars?: FtVars) => string;

const DATEIEN = import.meta.glob<{ default: Woerter }>("./*.ts");
const DA: Record<string, Woerter> = {};
const LAEUFT: Record<string, Promise<void>> = {};

/** Sprachen, in denen ein Schluessel gesucht wird (in dieser Reihenfolge). */
export function fedKette(lang: string): string[] {
  if (lang === "de") return ["de"];
  if (lang === "en") return ["en"];
  if (lang === "de-AT" || lang === "gsw") return [lang, "de"];
  return [lang, "en"];
}

const vorhanden = (l: string) => `./${l}.ts` in DATEIEN;
const geladen = (lang: string) => fedKette(lang).every((l) => !vorhanden(l) || DA[l]);

/** Dateien der Kette laden (scheitert eine, bleibt der Rueckfall — nie ein Fehler nach oben). */
export function ladeFedTexte(lang: string): Promise<void> {
  return Promise.all(fedKette(lang).filter(vorhanden).map((l) => {
    if (!LAEUFT[l]) {
      LAEUFT[l] = DATEIEN[`./${l}.ts`]().then((m) => { DA[l] = m.default; }).catch(() => { delete LAEUFT[l]; });
    }
    return LAEUFT[l];
  })).then(() => undefined);
}

function einsetzen(s: string, vars?: FtVars): string {
  if (!vars) return s;
  return s.replace(/\{(\w+)\}/g, (m, n) => (n in vars ? String(vars[n] ?? "") : m));
}

/** Text ausserhalb von Komponenten (Sprache ausdruecklich). Leer, solange die Datei noch laedt; fehlt der Schluessel in
 *  der ganzen Kette, der Schluessel selbst (faellt auf). */
export function fedText(lang: string, key: FedKey, vars?: FtVars): string {
  let roh: string | undefined;
  for (const l of fedKette(lang)) { roh = DA[l]?.[key]; if (roh !== undefined) break; }
  if (roh === undefined) return geladen(lang) ? key : "";
  return einsetzen(roh, vars);
}

/** Hook: ft(key, vars) in der Kontosprache; rendert neu, sobald das Woerterbuch geladen ist. */
export function useFt(): FtFunc {
  const { lang } = useI18n();
  const [, neu] = useReducer((n: number) => n + 1, 0);
  const fertig = geladen(lang);
  useEffect(() => {
    if (fertig) return;
    let aktiv = true;
    ladeFedTexte(lang).then(() => { if (aktiv) neu(); });
    return () => { aktiv = false; };
  }, [lang, fertig]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useCallback<FtFunc>((key, vars) => fedText(lang, key, vars), [lang, fertig]);
}

/** Sprache fuer Datums-/Zahlenformate der Federation-Texte (wie bisher: Deutsch de-DE, Englisch en-GB). */
export function fedLocale(lang: string): string {
  if (lang.startsWith("de") || lang === "gsw") return "de-DE";
  if (lang === "en") return "en-GB";
  return lang;
}
export function useFedLocale(): string {
  return fedLocale(useI18n().lang);
}

/** Text mit **fett** markierten Stellen als React-Elemente (kein innerHTML — Uebersetzungen bleiben reiner Text). */
export function FtFett({ text }: { text: string }): ReactNode {
  const teile = text.split(/\*\*(.+?)\*\*/g);
  return createElement(Fragment, null, ...teile.map((t, i) => (i % 2 ? createElement("b", { key: i }, t) : t)));
}

/** Hinweis unter Zustimmungen in Sprachen ohne eigene Textfassung: massgeblich ist der deutsche Text. Nichts fuer
 *  de, de-AT, gsw, en. */
export function UebersetzungHinweis({ className = "mt-2 text-xs text-slate-400" }: { className?: string }) {
  const { lang } = useI18n();
  const ft = useFt();
  if (lang.startsWith("de") || lang === "gsw" || lang === "en") return null;
  return createElement("p", { className }, ft("consent.uebersetzungHinweis"));
}
