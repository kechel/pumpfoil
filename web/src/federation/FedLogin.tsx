// Federation: Knoepfe „Mit Konto von <Partner> anmelden" auf der Login-Seite.
// Rendert nichts, wenn die Instanz keine Federation hat (/api/fed/heimaten -> 404) oder keine Partner kennt.
import { useEffect, useState } from "react";
import { fedGet } from "./fed";
import { useFt } from "./i18n";

export default function FedLogin() {
  const ft = useFt();
  const [heimaten, setHeimaten] = useState<{ instanz: string }[]>([]);
  useEffect(() => {
    fedGet<{ instanz: string }[]>("/api/fed/heimaten").then(setHeimaten).catch(() => {});
  }, []);
  if (!heimaten.length) return null;
  return (
    <div className="mt-5">
      <div className="mb-2 text-center text-xs text-slate-500">{ft("fed.loginTitel")}</div>
      <div className="flex flex-col gap-2">
        {heimaten.map((h) => (
          <a key={h.instanz}
             href={`/api/fed/anmelden/start?heimat=${encodeURIComponent(h.instanz)}`}
             className="flex items-center justify-center rounded-xl border border-slate-600 px-4 py-2.5 text-sm font-medium hover:bg-slate-800">
            {ft("fed.loginMit", { instanz: h.instanz })}
          </a>
        ))}
        {/* Notfall-Anmeldung (Stufe 3) seit 01.12.2026 stillgelegt — Stufe 3 ist keine Fahrer-Wahl mehr */}
      </div>
    </div>
  );
}
