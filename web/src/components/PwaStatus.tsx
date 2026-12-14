import { useEffect, useState } from "react";
import { useRegisterSW } from "virtual:pwa-register/react";
import { useT } from "../i18n";
import { uploadsActive } from "../lib/api";
import { WEB_PFLICHT, setzeUpdate } from "../lib/appUpdate";

// GENAU EIN Reload pro Update. Ohne Guard feuerten Plugin ('controlling' -> reload) UND unser
// eigener controllerchange-Listener + Fallback-Timer fast gleichzeitig -> die zweite Navigation
// bricht die erste ab -> weiße Seite auf Mobile (iOS-PWA/Android). Modul-global, damit auch ein
// Remount nicht doppelt lädt.
let reloaded = false;
function reloadOnce() {
  if (reloaded) return;
  reloaded = true;
  window.location.reload();
}

// Offline-Indikator + Update der Web-App (vite-plugin-pwa, registerType "prompt", Service Worker mit skipWaiting).
//
// SEIT 14.12.2026 STILL (Nutzerwunsch: das Banner war zu praegnant, und das Update „zog" beim naechsten Antippen
// einen Neuladen der Seite nach sich). Eine neue Fassung wird nur noch angewandt, wenn es niemand merkt:
//   B  beim naechsten Kaltstart (der Service Worker ist dann schon neu — passiert von selbst, ohne Code hier),
//   C  wenn die App nach >= HINTERGRUND_MS im Hintergrund wieder nach vorn kommt, oder nach >= UNTAETIG_MS ohne
//      Eingabe bei sichtbarer Seite (Event-Leinwand, ewig offener Desktop-Tab) — jeweils nur, wenn kein Overlay offen
//      ist, kein Upload laeuft und kein Textfeld etwas enthaelt; die Scroll-Position wird mitgenommen.
//   D  oder wenn man selbst den kleinen Knopf bei „Neuerungen" drueckt (lib/appUpdate.ts, App.tsx, Changelog.tsx).
// Bis dahin laeuft die offene Seite mit der alten Fassung weiter: fehlende alte Chunks liefert der Server aus dem
// Asset-Archiv (30 Tage), die API bleibt abwaertskompatibel.
//   E  PFLICHT: ist die Pflicht-Stufe in /version.json hoeher als die eigene (WEB_PFLICHT in lib/appUpdate.ts), gilt
//      das alte Verhalten — Neuladen beim naechsten Seitenwechsel, nach 20 s das Banner.
const HINTERGRUND_MS = 30 * 60 * 1000;
const UNTAETIG_MS = 30 * 60 * 1000;
const SCROLL_KEY = "pf_update_scroll";

// Darf jetzt still neu geladen werden? Konservativ: im Zweifel nicht (dann eben beim naechsten Mal / Kaltstart).
function stillSicher(): boolean {
  const st = window.history.state as { __overlay?: unknown } | null;
  if (st && st.__overlay) return false;                 // Diktat/Teilen/Galerie/Chat offen
  if (uploadsActive()) return false;
  const a = document.activeElement as HTMLElement | null;
  if (a && (a.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))) return false;
  // Irgendein Textfeld mit Inhalt (Entwurf, Formular, Suche) -> nicht neu laden. Vorbelegte Formulare (Profil
  // bearbeiten) blockieren damit auch — harmlos, das Update kommt dann beim Kaltstart.
  const felder = document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
    'textarea, input:not([type]), input[type="text"], input[type="search"], input[type="email"], input[type="url"], input[type="tel"], input[type="number"], input[type="password"]');
  for (const f of felder) if (f.value && f.value.trim() !== "") return false;
  for (const e of document.querySelectorAll<HTMLElement>('[contenteditable="true"]')) if ((e.textContent || "").trim() !== "") return false;
  return true;
}

// Nach einem stillen Neuladen dieselbe Stelle wieder anfahren (die Inhalte laden asynchron nach -> einige Male
// versuchen, bis die Seite lang genug ist; sobald der Nutzer selbst scrollt/tippt, aufhören).
function scrollWiederherstellen() {
  let ziel: { p: string; y: number } | null = null;
  try { ziel = JSON.parse(sessionStorage.getItem(SCROLL_KEY) || "null"); sessionStorage.removeItem(SCROLL_KEY); } catch { /* ignore */ }
  if (!ziel || ziel.p !== window.location.pathname + window.location.search || !(ziel.y > 0)) return;
  const y = ziel.y;
  let fertig = false;
  const stopp = () => { fertig = true; };
  for (const ev of ["wheel", "touchstart", "keydown", "pointerdown"]) window.addEventListener(ev, stopp, { once: true, passive: true });
  const t0 = Date.now();
  const schritt = () => {
    if (fertig) return;
    if (document.documentElement.scrollHeight >= y + window.innerHeight * 0.5) { window.scrollTo(0, y); fertig = true; return; }
    if (Date.now() - t0 < 5000) setTimeout(schritt, 150);
  };
  schritt();
}

export function PwaStatus() {
  const t = useT();
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine);
  const [updating, setUpdating] = useState(false);
  const [newVer, setNewVer] = useState<string | null>(null);   // Build der neuen Version
  const [pflicht, setPflicht] = useState(false);               // E: neue Fassung ist Pflicht -> altes Verhalten
  const [graceOver, setGraceOver] = useState(false);           // Banner (nur Pflicht) erst nach Karenz
  // Die neue Fassung wird im Service Worker SOFORT aktiv (skipWaiting, vite.config.ts); das Plugin meldet das ueber
  // 'controlling' -> onNeedReload. Die offene Seite laeuft trotzdem weiter (s. oben).
  const [aktiviert, setAktiviert] = useState(false);

  const { needRefresh: [wartet], updateServiceWorker } = useRegisterSW({
    onNeedReload: () => setAktiviert(true),
    // Aktiv nach Updates suchen: sofort, alle 5 min und bei Tab-Fokus (gedrosselt).
    onRegisteredSW(_swUrl, r) {
      if (!r) return;
      let last = Date.now();
      r.update();
      setInterval(() => { last = Date.now(); r.update(); }, 5 * 60 * 1000);
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible" && Date.now() - last > 60 * 1000) {
          last = Date.now();
          r.update();
        }
      });
    },
  });

  // Update anwenden: laeuft die neue Fassung schon im SW, nur neu laden; sonst skipWaiting anstossen (Reload ueber
  // onNeedReload bzw. den Fallback-Timer, falls 'controlling' nie kommt). reloadOnce verhindert Doppel-Reloads.
  function applyUpdate(still = false) {
    if (still) {
      try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify({ p: window.location.pathname + window.location.search, y: window.scrollY })); } catch { /* ignore */ }
    } else {
      setUpdating(true);
    }
    if (aktiviert) { reloadOnce(); return; }
    updateServiceWorker(true);
    setTimeout(reloadOnce, 4000);
  }
  const needRefresh = wartet || aktiviert;

  // Nach einem stillen Neuladen: Scroll-Position zurueck.
  useEffect(() => { scrollWiederherstellen(); }, []);

  // Neue Fassung da: Build + Pflicht-Stufe frisch holen; Zustand fuer Punkt/Knopf (D) melden.
  useEffect(() => {
    if (!needRefresh) return;
    fetch("/version.json", { cache: "no-store" })
      .then((r) => r.json()).then((d) => {
        setNewVer(d?.build ?? null);
        if (typeof d?.pflicht === "number" && d.pflicht > WEB_PFLICHT) setPflicht(true);
      }).catch(() => {});
  }, [needRefresh]);
  useEffect(() => {
    setzeUpdate({ bereit: needRefresh, anwenden: needRefresh ? () => applyUpdate(false) : null });
  }, [needRefresh, aktiviert]); // eslint-disable-line react-hooks/exhaustive-deps

  // E (Pflicht): Neuladen beim naechsten Routen-Wechsel, Banner nach 20 s — das Verhalten bis 14.12.2026.
  useEffect(() => {
    if (!needRefresh || !pflicht) return;
    const id = setTimeout(() => setGraceOver(true), 20000);
    const onNav = () => {
      const overlayOpen = !!(window.history.state && (window.history.state as { __overlay?: unknown }).__overlay);
      if (!updating && !overlayOpen && !uploadsActive()) applyUpdate(false);
    };
    window.addEventListener("foil:navigate", onNav);
    return () => { clearTimeout(id); window.removeEventListener("foil:navigate", onNav); };
  }, [needRefresh, pflicht, updating]); // eslint-disable-line react-hooks/exhaustive-deps

  // C (still): nach langer Zeit im Hintergrund beim Zurueckkommen, oder nach langer Untaetigkeit bei sichtbarer Seite.
  useEffect(() => {
    if (!needRefresh || pflicht) return;
    let versteckt = document.visibilityState === "hidden" ? Date.now() : 0;
    let aktiv = Date.now();
    const sichtbar = () => {
      if (document.visibilityState === "hidden") { versteckt = Date.now(); return; }
      const lange = versteckt && Date.now() - versteckt >= HINTERGRUND_MS;
      versteckt = 0;
      aktiv = Date.now();
      if (lange && stillSicher()) applyUpdate(true);
    };
    const benutzt = () => { aktiv = Date.now(); };
    const evs = ["pointerdown", "keydown", "wheel", "touchstart"];   // kein "scroll": Live-Ansichten/Chats scrollen selbst
    document.addEventListener("visibilitychange", sichtbar);
    evs.forEach((e) => window.addEventListener(e, benutzt, { passive: true }));
    const id = setInterval(() => {
      if (document.visibilityState === "visible" && Date.now() - aktiv >= UNTAETIG_MS && stillSicher()) applyUpdate(true);
    }, 60 * 1000);
    return () => {
      document.removeEventListener("visibilitychange", sichtbar);
      evs.forEach((e) => window.removeEventListener(e, benutzt));
      clearInterval(id);
    };
  }, [needRefresh, pflicht]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);

  // Öffentliche Teilen-Seite (/s/…): keine PWA-UI (Update-Banner/Offline-Indikator) für anonyme
  // Besucher — das ist keine App-Ansicht. Der Service Worker läuft normal weiter.
  if (window.location.pathname.startsWith("/s/")) return null;

  // Banner: waehrend ein Update angewandt wird (Spinner), sonst NUR im Pflicht-Fall nach der Karenz.
  if (needRefresh && (updating || (pflicht && graceOver))) {
    return (
      <div
        className="sticky top-0 z-[4000] flex items-center justify-center gap-3 bg-brand-500 px-3 pb-1.5 text-center text-xs font-medium text-slate-950"
        style={{ paddingTop: "calc(env(safe-area-inset-top) + 0.375rem)" }}
      >
        {updating ? (
          <span className="flex items-center gap-2">
            <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate-950/40 border-t-slate-950" />
            {t("pwa.updating")}
          </span>
        ) : (
          <>
            <span>{newVer ? t("pwa.updateTo", { v: newVer }) : t("pwa.updateAvailable")}</span>
            <button
              onClick={() => applyUpdate(false)}
              className="rounded bg-slate-950/20 px-2 py-0.5 font-semibold hover:bg-slate-950/30"
            >
              {t("pwa.update")}
            </button>
          </>
        )}
      </div>
    );
  }
  if (!online) {
    return (
      <div
        className="sticky top-0 z-[4000] flex items-center justify-center gap-2 bg-amber-500/90 px-3 pb-1 text-center text-xs font-medium text-slate-950"
        style={{ paddingTop: "calc(env(safe-area-inset-top) + 0.25rem)" }}
      >
        <span className="inline-block h-1.5 w-1.5 rounded-full bg-slate-900" />
        {t("pwa.offline")}
      </div>
    );
  }
  return null;
}
