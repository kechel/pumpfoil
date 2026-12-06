// Federation: Kreisel „Verfügbarkeit prüfen" unter dem Anzeigenamen (Profil + Einrichtungsassistent) und der
// Hinweis, wenn es den eigenen Namen auch auf einer verbundenen Instanz gibt (Jan 11.11.2026). Ohne Federation
// (/api/fed/* = 404) zeigt die Komponente nichts.
import { useEffect, useState } from "react";
import { getToken } from "../lib/api";
import { useFedAktiv } from "./fed";
import { useFt } from "./i18n";

const kopf = (): Record<string, string> => (getToken() ? { Authorization: `Bearer ${getToken()}` } : {});

/** Unter dem Eingabefeld: prueft (verzoegert) lokal + bei allen Partnern. `eigener` = gespeicherter Name. */
export function NameVerfuegbar({ name, eigener }: { name: string; eigener?: string | null }) {
  const ft = useFt();
  const aktiv = useFedAktiv();
  const [stand, setStand] = useState<"leer" | "pruefe" | "frei" | "vergeben">("leer");
  const n = name.trim();
  useEffect(() => {
    if (!aktiv || n.length < 2 || n.toLowerCase() === (eigener ?? "").trim().toLowerCase()) { setStand("leer"); return; }
    setStand("pruefe");
    let weg = false;
    const tm = window.setTimeout(() => {
      fetch(`/api/fed/name-frei?name=${encodeURIComponent(n)}`, { headers: kopf() })
        .then((r) => (r.ok ? r.json() : null))
        .then((j) => { if (!weg) setStand(j ? (j.frei ? "frei" : "vergeben") : "leer"); })
        .catch(() => { if (!weg) setStand("leer"); });
    }, 450);
    return () => { weg = true; window.clearTimeout(tm); };
  }, [aktiv, n, eigener]);
  if (stand === "leer") return null;
  if (stand === "pruefe") return (
    <p className="mt-2 flex items-center gap-2 text-xs text-slate-400">
      <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-slate-500 border-t-transparent" />
      {ft("fed.namePruefe")}
    </p>
  );
  return stand === "frei"
    ? <p className="mt-2 text-xs text-emerald-700 dark:text-emerald-400">✓ {ft("fed.nameFrei")}</p>
    : <p className="mt-2 text-xs font-semibold text-red-700 dark:text-red-300">{ft("fed.nameVergeben")}</p>;
}

/** Profil: den eigenen Namen gibt es auch auf einer verbundenen Instanz (Altbestand) — beide sehen das. */
export function NamensKonflikt({ name }: { name?: string | null }) {
  const ft = useFt();
  const aktiv = useFedAktiv();
  const [konflikt, setKonflikt] = useState(false);
  useEffect(() => {
    if (!aktiv) return;
    fetch("/api/fed/namenskonflikt", { headers: kopf() }).then((r) => (r.ok ? r.json() : null))
      .then((j) => setKonflikt(!!j?.konflikt)).catch(() => {});
  }, [aktiv, name]);
  if (!konflikt) return null;
  return <p className="mt-2 rounded-lg bg-amber-500/15 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">{ft("fed.nameKonflikt")}</p>;
}
