// Lesende Kopie (docs/ERSATZ-SERVER.md): schmale Leiste oben, solange die App eine Kopie zeigt, und ein kurzer Hinweis,
// wenn ein Schreibversuch gesperrt wurde. Zustand aus lib/lesendeKopie.ts (meldet der Service Worker, kopie-sw.js).
// {host} ist der Hauptserver (location.host der App) — den Namen der Kopie nennen wir nicht.
import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { setzeNurLesenText, useKopie } from "../lib/lesendeKopie";

function minutenSeit(stand: string, jetzt: number): string {
  const t = Date.parse(stand);
  return Number.isFinite(t) ? String(Math.max(0, Math.round((jetzt - t) / 60000))) : "?";
}

export function KopieHinweise() {
  const t = useT();
  const { kopie, stand, von } = useKopie();
  const host = von || window.location.host;
  const [jetzt, setJetzt] = useState(Date.now());
  const [hinweis, setHinweis] = useState(false);

  // Text fuer gesperrte Schreibversuche in der Sprache der Seite bereitstellen (api.ts hat kein t()).
  // Direkt auf dem Ersatzserver (`von`): „nicht erreichbar" waere falsch, dort immer der eigene Satz.
  const gesperrt = von ? t("kopie.direkt", { host, min: minutenSeit(stand, jetzt) }) : t("kopie.nurLesen", { host });
  useEffect(() => { setzeNurLesenText(() => gesperrt); }, [gesperrt]);

  useEffect(() => {
    let uhr: ReturnType<typeof setTimeout> | null = null;
    const zeigen = () => {
      setHinweis(true);
      if (uhr) clearTimeout(uhr);
      uhr = setTimeout(() => setHinweis(false), 5000);
    };
    window.addEventListener("foil:nur-lesen", zeigen);
    return () => { window.removeEventListener("foil:nur-lesen", zeigen); if (uhr) clearTimeout(uhr); };
  }, []);

  useEffect(() => {
    if (!kopie) return;
    setJetzt(Date.now());
    const id = setInterval(() => setJetzt(Date.now()), 30_000);
    return () => clearInterval(id);
  }, [kopie]);

  return (
    <>
      {kopie && (
        <div role="status"
          className="sticky top-0 z-[3999] bg-amber-500 px-3 pb-1.5 text-center font-medium leading-snug text-slate-950"
          style={{ paddingTop: "calc(env(safe-area-inset-top) + 0.375rem)" }}>
          {von ? gesperrt : t("kopie.leiste", { host, min: minutenSeit(stand, jetzt) })}
        </div>
      )}
      {hinweis && (
        <div role="status" aria-live="polite"
          className="fixed inset-x-0 z-[5000] mx-auto w-fit max-w-[calc(100%-2rem)] rounded-xl bg-amber-500 px-4 py-2.5 text-center font-medium text-slate-950 shadow-lg"
          style={{ bottom: "calc(env(safe-area-inset-bottom) + 1rem)" }}>
          {gesperrt}
        </div>
      )}
    </>
  );
}
