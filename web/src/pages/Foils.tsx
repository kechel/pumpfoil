import { useEffect, useMemo, useState } from "react";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { Reiterleiste, useReiter, type ReiterDef } from "../components/Reiter";
import Setup from "./Setup";
import { AusruestungListe } from "../components/AusruestungListe";
import { api, Foil } from "../lib/api";
import { gearMatches } from "../lib/gearSearch";
import { Card, Spinner } from "../components/ui";
import { MissingHint } from "../components/MissingHint";
import { StarIcon, FoilIcon } from "../components/Icons";
import { useI18n, useT } from "../i18n";
import { MIXE, SPORTS, mixTeile, sortiereSports, sportLabel } from "../lib/sportClass";

/** „Ausrüstung" (Jan, 04.11.2026): vorher zwei lange Seiten („Meine Foils" + „Detailliertes Setup"), jetzt Reiter.
 * Foils zuerst — dafuer kommen die meisten. Kataloge (Foils, Stabs) nur noch ueber die Suche. */
export default function Ausruestung({ eingebettet = false }: { eingebettet?: boolean } = {}) {   // eingebettet: Reiter in den Einstellungen
  const t = useT();
  const reiter: ReiterDef[] = [
    { id: "foils", label: "Foils" },
    { id: "stabs", label: t("setup.stabTitle") },
    { id: "rumpf", label: t("ausr.typ.rumpf") },   // Rumpf & Heck als eigener Reiter (01.12.2026)
    { id: "boards", label: t("setup.boardTitle") },
    { id: "mehr", label: t("ausr.titel") },   // Wing, Kite & mehr (28.11.2026)
    { id: "mast", label: t("gear.mastShim") },
    // „Sportarten" steht in den Einstellungen eine Ebene hoeher, zwischen Team und Ausruestung (Jan, 05.11.2026);
    // nur die eigenstaendige Seite /ausruestung behaelt den Reiter.
    ...(eingebettet ? [] : [{ id: "sport", label: t("mySpots.sports") }]),
  ];
  const [tab, setTab] = useReiter("ausruestung", reiter.map((r) => r.id), "foils", { param: eingebettet ? "atab" : "tab" });
  return (
    <div className="w-full">
      {!eingebettet && (
        <h2 className="mb-3 flex items-center gap-2 text-xl font-bold">
          <ZurueckPfeil fallback="/einstellungen" /><FoilIcon className="h-5 w-5 text-brand-400" /> {t("gear.title")}
        </h2>
      )}
      <Reiterleiste reiter={reiter} aktiv={tab} onWahl={setTab} stufe={eingebettet ? 2 : 1} />
      {tab === "foils" && <Foils />}
      {tab === "stabs" && <Setup teil="stabs" />}
      {tab === "boards" && <Setup teil="boards" />}
      {tab === "rumpf" && <AusruestungListe nur="rumpf" />}
      {tab === "mehr" && <AusruestungListe />}
      {tab === "mast" && <Setup teil="mast" />}
      {tab === "sport" && <><Sportarten /><Setup teil="jeSport" /></>}
    </div>
  );
}

/** Reiter „Sportarten" in den Einstellungen: Standard-Sportart, Sportarten an der Uhr, Ausruestung je Sportart. */
export function SportartenTeil() {
  return <><Sportarten /><Setup teil="jeSport" /></>;
}

/** Standard-Sportart + Sportarten an der Uhr (Reiter „Sportarten"). */
function Sportarten() {
  const { t, lang } = useI18n();
  // Standard-Sportart für NEUE Sessions (docs/sport-classification.md) — derselbe Gedanke wie das Standard-Foil
  // (Jan: „ist ja wie mein default-foil").
  const [defSport, setDefSport] = useState("pumpfoil");
  // Sportarten an der Uhr (19.10.2026): Standard-Sportart immer dabei, die uebrigen hier anwaehlen.
  const [mySports, setMySports] = useState<string[]>([]);
  // Standard-Ansicht der Ranglisten (08.11.2026): Pumpfoil, eine Sportart einer Mischung oder die Mischung selbst.
  const [rangSport, setRangSport] = useState("");
  // Zusatz-Sportarten der Uhr (27.12.2026, server/app/uhrsensoren.py): der Server nennt sie nur, wenn das Konto sie waehlen darf
  // (Tanzen: Admins). Bekommen nur Uhren, die Sensoren je Sportart kennen.
  const [extraWahl, setExtraWahl] = useState<{ id: string; namen: Record<string, string> }[]>([]);
  const [extra, setExtra] = useState<string[]>([]);
  useEffect(() => {
    api.getSettings().then((s) => {
      setDefSport((s.default_sport_class as string) ?? "pumpfoil");
      setRangSport((s.rangliste_sport as string) ?? "");
      setMySports((s.my_sports as string[]) ?? []);
      setExtraWahl((s.uhr_sport_extra_wahl as { id: string; namen: Record<string, string> }[]) ?? []);
      setExtra((s.uhr_sport_extra as string[]) ?? []);
    }).catch(() => {});
  }, []);
  return <>
      {/* Standard-Sportart: wirkt nur auf NEUE Sessions. Wer überwiegend Wingfoil oder Foildrive
          aufzeichnet, muss dann nicht jede Session nachträglich zuordnen. */}
      <label className="mb-4 block text-sm text-slate-200">
        {t("foils.defaultSport")}
        <select value={defSport}
          onChange={(e) => { const v = e.target.value; setDefSport(v); api.saveSettings({ default_sport_class: v }).catch(() => {}); }}
          className="mt-1 block rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-2 text-sm text-slate-100">
          {sortiereSports(SPORTS, t).map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
        </select>
        <span className="mt-1 block text-sm text-slate-400">{t("foils.defaultSportHint")}</span>
      </label>

      {/* Standard-Ansicht der Ranglisten (Jan, 08.11.2026: „Das soll man im Profil einstellen können, wenn man das
          Default will"): Community-Bestenlisten, Team-Vergleich und die Vorauswahl in Events. In der gemischten
          Ansicht traegt jede Zeile ein Abzeichen ihrer Sportart. */}
      <label className="mb-4 block text-sm text-slate-200">
        {t("foils.rangSport")}
        <select value={rangSport || "pumpfoil"}
          onChange={(e) => { const v = e.target.value === "pumpfoil" ? "" : e.target.value; setRangSport(v); api.saveSettings({ rangliste_sport: v }).catch(() => {}); }}
          className="mt-1 block rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-2 text-sm text-slate-100">
          {Array.from(new Set(["pumpfoil", ...MIXE.flatMap((m) => [...mixTeile(m), m])])).map((k) => (
            <option key={k} value={k}>{sportLabel(k, t)}</option>
          ))}
        </select>
        <span className="mt-1 block text-sm text-slate-400">{t("foils.rangSportHint")}</span>
      </label>

      {/* Sportarten, die man an der Uhr vor dem Start waehlen kann (19.10.2026). */}
      <div className="mb-4">
        <div className="text-sm text-slate-200">{t("foils.mySports")}</div>
        <div className="mt-1 flex flex-wrap gap-1.5">
          {sortiereSports(SPORTS.filter((k) => k !== "other"), t).map((k) => {
            const an = k === defSport || mySports.includes(k);
            return (
              <button key={k} type="button" disabled={k === defSport}
                onClick={() => {
                  const neu = mySports.includes(k) ? mySports.filter((x) => x !== k) : [...mySports, k];
                  setMySports(neu);
                  api.saveSettings({ my_sports: neu }).catch(() => {});
                }}
                className={`rounded-full px-3 py-1 text-sm ${an ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200"} ${k === defSport ? "opacity-80" : ""}`}>
                {t(`cls.sport.${k}`)}
              </button>
            );
          })}
          {extraWahl.map((x) => {
            const an = extra.includes(x.id);
            return (
              <button key={x.id} type="button"
                onClick={() => {
                  const neu = an ? extra.filter((y) => y !== x.id) : [...extra, x.id];
                  setExtra(neu);
                  api.saveSettings({ uhr_sport_extra: neu }).catch(() => {});
                }}
                className={`rounded-full px-3 py-1 text-sm ${an ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200"}`}>
                {(lang.startsWith("de") || lang === "gsw" ? x.namen.de : x.namen.en) + " (Admin)"}
              </button>
            );
          })}
        </div>
        <span className="mt-1 block text-sm text-slate-400">{t("foils.mySportsHint")}</span>
      </div>

  </>;
}

// Foil-Katalog: mehrere als „meine" merken, eines als Standard (Stern).
function Foils() {
  const t = useT();
  const [foils, setFoils] = useState<Foil[] | null>(null);
  const [brands, setBrands] = useState<string[]>([]);
  const [brand, setBrand] = useState("");
  const [q, setQ] = useState("");
  const [mine, setMine] = useState<number[]>([]);
  const [def, setDef] = useState<number | null>(null);
  const [flash, setFlash] = useState<number | null>(null); // kurz hervorgehobenes Foil

  useEffect(() => {
    api.foils().then(setFoils).catch(() => setFoils([]));
    api.foilBrands().then(setBrands).catch(() => {});
    api.getSettings().then((s) => {
      setMine((s.my_foils as number[]) ?? []);
      setDef((s.foil_id as number) ?? null);
    }).catch(() => {});
  }, []);

  function persist(nextMine: number[], nextDef: number | null, flashId?: number) {
    setMine(nextMine); setDef(nextDef);
    if (flashId != null) { setFlash(flashId); setTimeout(() => setFlash((c) => (c === flashId ? null : c)), 1200); }
    api.saveSettings({ my_foils: nextMine, foil_id: nextDef }).catch(() => {});
  }
  function toggleMine(id: number) {
    if (mine.includes(id)) {
      const nm = mine.filter((x) => x !== id);
      persist(nm, def === id ? null : def, id); // war es Default -> Default entfernen
    } else {
      persist([...mine, id], def, id);
    }
  }
  function setDefault(id: number) {
    persist(mine.includes(id) ? mine : [...mine, id], def === id ? null : id, id);
  }

  const filtered = useMemo(() => {
    if (!foils) return [];
    const ql = q.trim().toLowerCase();
    return foils.filter((f) =>
      (!brand || f.brand === brand) &&
      // Zweitbezeichnungen mitsuchen (aliases): Nutzer tippen den offiziellen Produktcode ein,
      // wir fuehren den Marketing-Namen. Ohne das legen sie einen privaten Eintrag an und das Teil
      // steht zweimal im Katalog. Wird bewusst NICHT angezeigt, nur gefunden.
      (!ql || gearMatches(`${f.brand} ${f.model} ${f.size} ${f.aliases ?? ""}`, ql)));
  }, [foils, brand, q]);

  // „Meine" zuerst (Default ganz oben), dann der Rest.
  const mineList = useMemo(
    () => filtered.filter((f) => mine.includes(f.id)).sort((a, b) => (a.id === def ? -1 : b.id === def ? 1 : 0)),
    [filtered, mine, def]);
  const restList = useMemo(() => filtered.filter((f) => !mine.includes(f.id)), [filtered, mine]);
  const sucht = q.trim() !== "" || brand !== "";

  if (!foils) return <Spinner />;

  const card = (f: Foil) => {
    const isMine = mine.includes(f.id);
    const isDef = f.id === def;
    return (
      <Card key={f.id} className={`flex items-center justify-between gap-3 px-4 py-3 transition-all duration-300 ${flash === f.id ? "scale-[1.01] ring-2 ring-brand-400" : ""} ${isDef ? "border-brand-500" : isMine ? "border-slate-600" : ""}`}>
        <div className="min-w-0">
          <div className="font-semibold">{f.brand} {f.model} <span className="text-slate-400">{f.size}</span></div>
          <div className="text-xs text-slate-400">
            {/* Neu erschienene Modelle stehen mit 0 im Katalog, solange der Hersteller keine Maße
                veröffentlicht hat — auswählbar, aber "0 cm² · AR –" waere eine Falschaussage. */}
            {!f.area_cm2 || !f.span_cm ? t("foils.noSpecs") : <>
            {f.area_cm2} cm² · {f.span_cm} cm · AR {f.aspect_ratio ?? "–"} · {
              /* Dicke 0 = unbekannt (die meisten Hersteller veröffentlichen sie nicht, und ein
                 marken-fremder Schätzwert ist schlechter als eine Lücke) -> "–" statt "0 mm". */
              f.thickness_mm ? <>{f.thickness_estimated ? "≈ " : ""}{f.thickness_mm} mm</> : "– mm"
            }</>}
            {f.thickness_estimated && <span className="ml-1 rounded bg-amber-500/15 px-1 text-[10px] text-amber-700 dark:text-amber-300" title={t("foils.estimatedHint")}>{t("foils.estimated")}</span>}
            {f.specs_estimated && <span className="ml-1 rounded bg-orange-500/15 px-1 text-[10px] text-orange-700 dark:text-orange-300" title={t("foils.specsEstHint")}>{t("foils.specsEst")}</span>}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button onClick={() => setDefault(f.id)} title={t("foils.setDefault")}
            className={`rounded-lg px-2 py-1.5 ${isDef ? "bg-brand-500 text-slate-950" : "text-slate-400 hover:text-amber-300"}`}>
            <StarIcon className="h-4 w-4" filled={isDef} />
          </button>
          <button onClick={() => toggleMine(f.id)}
            className={`rounded-lg px-2.5 py-1.5 text-xs font-medium ${isMine ? "bg-slate-700 text-slate-100" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}>
            {isMine ? t("foils.remove") : t("foils.add")}
          </button>
        </div>
      </Card>
    );
  };

  return (
    <div className="w-full">
      <p className="mb-3 text-sm text-slate-300">{t("foils.hint")}</p>
      <div className="mb-4 flex flex-wrap gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("foils.search")}
          className="min-w-[12rem] flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100" />
        <select value={brand} onChange={(e) => setBrand(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-2 text-sm text-slate-100">
          <option value="">{t("foils.allBrands")}</option>
          {brands.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
      </div>

      {mineList.length > 0 && (
        <div className="mb-5">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:text-brand-300">{t("foils.title")} ({mineList.length})</p>
          <div className="space-y-2">{mineList.map(card)}</div>
        </div>
      )}
      {/* Katalog nur ueber die Suche (Jan, 04.11.2026): ohne Suchbegriff stehen nur die eigenen da. */}
      {sucht ? (
        <div className="space-y-2">
          {restList.map(card)}
          {restList.length === 0 && <p className="text-sm text-slate-500">{t("gear.noHits")}</p>}
          <MissingHint what={t("foils.missingFoil")} vorlage={t("foils.missingPrefill")} />
        </div>
      ) : <p className="text-sm text-slate-400">{t("gear.searchHint")}</p>}
    </div>
  );
}
