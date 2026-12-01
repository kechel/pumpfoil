import { useEffect, useState } from "react";
import { api, AusruestungEintrag, AusruestungTyp } from "../lib/api";
import { useT } from "../i18n";

// Weitere Ausruestung (Wing, Kite, Segel …, 28.11.2026, server/app/api/ausruestung.py): gemeinsame Bausteine fuer
// Einstellungen, Standard je Sportart und Session. Eigene Eintraege, kein Katalog (wie die Boards).

const TYP_REIHE: AusruestungTyp[] = ["wing", "kite", "parawing", "segel", "paddel", "rumpf", "sonstiges"];

/** „Duotone Unit · 5 m²" — Groesse nur bei Typen mit Einheit (Server liefert sonst null). */
export function ausruestungLabel(a: AusruestungEintrag): string {
  return a.groesse != null ? `${a.name} · ${String(a.groesse).replace(".", ",")} m²` : a.name;
}

/** Welche Typen bietet welche Sportart an (aus der zentralen Liste, GET /api/app/sports). Einmal je Seitenaufruf. */
let typenCache: Promise<Record<string, AusruestungTyp[]>> | null = null;
export function useTypenJeSport(): Record<string, AusruestungTyp[]> {
  const [m, setM] = useState<Record<string, AusruestungTyp[]>>({});
  useEffect(() => {
    const p = typenCache ??= api.appSports()
      .then((d) => Object.fromEntries(d.sportarten.map((s) => [s.id, s.ausruestung ?? (["sonstiges"] as AusruestungTyp[])])))
      .catch(() => { typenCache = null; return {} as Record<string, AusruestungTyp[]>; });
    let weg = false;
    p.then((x) => { if (!weg) setM(x); });
    return () => { weg = true; };
  }, []);
  return m;
}

/** Mehrfachauswahl als Chips: nur Eintraege der angebotenen Typen, plus bereits gewaehlte (nichts verschwindet still). */
export function AusruestungChips({ eintraege, typen, gewaehlt, onChange }: {
  eintraege: AusruestungEintrag[]; typen: AusruestungTyp[] | undefined; gewaehlt: number[];
  onChange: (ids: number[]) => void;
}) {
  const t = useT();
  const zeigen = eintraege.filter((a) => (typen ?? ["sonstiges"]).includes(a.typ) || gewaehlt.includes(a.id));
  if (!zeigen.length) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {zeigen.map((a) => {
        const an = gewaehlt.includes(a.id);
        return (
          <button key={a.id} type="button" title={t(`ausr.typ.${a.typ}`)}
            onClick={() => onChange(an ? gewaehlt.filter((i) => i !== a.id) : [...gewaehlt, a.id])}
            className={`rounded px-2 py-1 text-xs ${an ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}>
            {ausruestungLabel(a)}
          </button>
        );
      })}
    </span>
  );
}

/** An der Session (Besitzer): gewaehlte Teile als Chips mit ×, daneben ein Auswahlfeld „+ Ausruestung" — passende
 *  Typen zuerst, die uebrigen darunter, und „Liste bearbeiten …" fuehrt zum Reiter (Jan 28.11.2026: „ich sehe keinen
 *  neuen button fuer equipment" — ohne eigene Eintraege war vorher gar nichts zu sehen). */
export function AusruestungSession({ eintraege, typen, gewaehlt, onChange, onVerwalten }: {
  eintraege: AusruestungEintrag[]; typen: AusruestungTyp[] | undefined; gewaehlt: AusruestungEintrag[];
  onChange: (ids: number[]) => void; onVerwalten: () => void;
}) {
  const t = useT();
  const ids = gewaehlt.map((a) => a.id);
  const frei = eintraege.filter((a) => !ids.includes(a.id));
  const passtTyp = (typ: AusruestungTyp) => (typen ?? ["sonstiges"]).includes(typ);
  return (
    <>
      {gewaehlt.map((a) => (
        <span key={a.id} className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-xs text-slate-200"
          title={t(`ausr.typ.${a.typ}`)}>
          {ausruestungLabel(a)}
          <button type="button" aria-label={t("common.deleteLower")} className="text-slate-400 hover:text-slate-100"
            onClick={() => onChange(ids.filter((i) => i !== a.id))}>×</button>
        </span>
      ))}
      <select value="" className="max-w-[14rem] rounded bg-slate-800 px-2 py-1 text-xs text-slate-200" title={t("ausr.titel")}
        onChange={(e) => {
          const v = e.target.value;
          if (v === "verwalten") onVerwalten();
          else if (v) onChange([...ids, Number(v)]);
        }}>
        <option value="">+ {t("ausr.hinzu")}</option>
        {/* Je Typ eine Gruppe mit dem Typnamen (Jan 28.11.2026: „der erste ist doch sonstiges und das andere sind
            kites?") — zur Sportart passende Typen zuerst. */}
        {[...new Set(frei.map((a) => a.typ))]
          .sort((x, y) => Number(!passtTyp(x)) - Number(!passtTyp(y)) || TYP_REIHE.indexOf(x) - TYP_REIHE.indexOf(y))
          .map((typ) => (
            <optgroup key={typ} label={t(`ausr.typ.${typ}`)}>
              {frei.filter((a) => a.typ === typ).map((a) => <option key={a.id} value={a.id}>{ausruestungLabel(a)}</option>)}
            </optgroup>
          ))}
        <option value="verwalten">{t("ausr.verwalten")}</option>
      </select>
    </>
  );
}
