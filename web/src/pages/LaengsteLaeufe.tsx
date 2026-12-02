// Die laengsten EIGENEN Laeufe ueber alle Sessions, untereinander vergleichbar — dieselben drei
// Ansichten wie in einer Session (Puls ueber die Zeit, Lauf-Tabelle, Lage je Lauf), nur quer
// durch alle Sessions. Jan, 02.10.2026: „erstmal die fuenf laengsten … vielleicht spaeter andere
// Auswahlkriterien". Seit 02.10.2026 fuer alle; Knopf ganz unten auf der Startseite.
//
// Woher die Daten kommen: die AUSWAHL liefert der Server in einem Aufruf
// (GET /api/sessions/longest-runs). Die Kurven je Lauf brauchen die volle Session (Puls je
// Trackpunkt) und bei „Handy am Brett" die Lage-Kennzahlen je Lauf — beides holt die Seite je
// betroffener Session nach. Bei fuenf Laeufen sind das hoechstens fuenf Abrufe.
import { KorrekturUmschalter, LAUF_GRUPPE, LAUF_HOVER, LaufLegende, LaufPhasenZeilen, PhasenKopf } from "../components/TechnikTabelle";
import React, { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { api, BoardAttitude, LaufAuswahl, SessionSummary } from "../lib/api";
import { Card, Spinner } from "../components/ui";
import { CompareHrStrips, HrStripItem } from "../components/CompareHrStrips";
import { useT } from "../i18n";
import { fmtDate } from "../lib/time";
import { fmtPumpRate, pumpUnit } from "../lib/pumpRate";
import { useCompare } from "../lib/compare";

type Lauf = Awaited<ReturnType<typeof api.longestRuns>>[number] & {
  fahrer?: string | null;   // nur bei Laeufen aus dem Vergleichskorb, die einem anderen gehoeren
};
type LageZeile = NonNullable<BoardAttitude["laeufe"]>[number];

const ANZAHL = [5, 10, 20];   // Jan, 02.10.2026: „maximal bis top 20"
// AUSWAHL (Jan, 02.12.2026, angeregt durch eine Nutzermeldung „compare my fastest runs (minute and 100 m)"): eine
// Auswahl auf der Seite statt mehrerer Knoepfe auf der Startseite; dazu je Foil filterbar (= „gleiches Foil").
// Seit 02.12.2026 abends alle Vorschlaege (Jan: „das sind aber noch nicht alle oder?"): dazu ruhigstes Pumpen,
// laengste Gleitphase, niedrigster Puls, aktuelles gegen vorheriges Foil; Filter gleiches Setup (Stab) und aehnliches Foil.
const AUSWAHL: LaufAuswahl[] = ["dauer", "tempo", "minute", "m100", "effizienz", "ruhig", "gleiten", "puls", "foilwechsel"];
const AUSWAHL_TEXT: Record<LaufAuswahl, string> = { dauer: "longest.byDuration", tempo: "longest.bySpeed",
  minute: "longest.byMinute", m100: "longest.by100m", effizienz: "longest.byEfficiency", ruhig: "longest.byCalm",
  gleiten: "longest.byGlide", puls: "longest.byHr", foilwechsel: "longest.byFoilChange" };
// Zusatzspalte je Auswahl; null = die Zahl steht schon in einer festen Spalte (Takt, Gleiten, Puls).
const KRIT_KOPF: Record<LaufAuswahl, string | null> = { dauer: null, tempo: "longest.col3s", minute: "longest.colMinute",
  m100: "longest.col100m", effizienz: "longest.colEff", ruhig: null, gleiten: null, puls: null, foilwechsel: "longest.foil" };
const HINWEIS: Partial<Record<LaufAuswahl, string>> = { effizienz: "longest.effHint", ruhig: "longest.calmHint",
  gleiten: "longest.glideHint", puls: "longest.hrHint", foilwechsel: "longest.foilChangeHint" };

// SORTIERUNG, gemeinsam fuer alle drei Ansichten (Jan, 02.10.2026: „Spaltentitel anklickbar …
// alle 3 Tabellen entsprechend nach der Spalte sortieren"). Ohne Wahl gilt die Lauf-Dauer,
// laengste zuerst — so liefert der Server die Liste.
const SORT = ["datum", "krit", "dauer", "strecke", "hrStart", "hrAvg", "hrEnd", "avg", "max", "pumps", "rate", "glide",
  "pitch", "roll", "yaw", "pitchHz", "hub"] as const;
type SortKey = typeof SORT[number];

function mmss(s: number | null | undefined) {
  if (s == null) return "–";
  const t = Math.round(s), m = Math.floor(t / 60), ss = t % 60;
  return `${m}:${String(ss).padStart(2, "0")}`;
}

/** Puls Start / Ø / Ende eines Laufs aus den Trackpunkten der Session (wie die Lauf-Tabelle). */
function pulsDesLaufs(s: SessionSummary | undefined, runIdx: number): [number | null, number | null, number | null] {
  const seg = s?.analysis?.segments?.[runIdx];
  const hr = s?.analysis?.track_geojson?.properties?.hr as (number | null)[] | undefined;
  if (!seg || !hr) return [null, null, null];
  const w = hr.slice(seg.i_start, seg.i_end + 1).filter((x): x is number => x != null && x > 0);
  if (!w.length) return [null, null, null];
  return [w[0], Math.round(w.reduce((a, b) => a + b, 0) / w.length), w[w.length - 1]];
}

// eingebettet (Jan, 02.12.2026): als Reiter „Compare" auf Home zwischen Stats und Watches — ohne eigene Ueberschrift.
export default function LaengsteLaeufe({ eingebettet = false }: { eingebettet?: boolean }) {
  const t = useT();
  // Die Ansicht steht in der ADRESSE (Top x, markierte Laeufe) — so bringt der Zurueck-Knopf der
  // Session-Detailansicht genau hierher zurueck (Jan, 02.10.2026). `replace`, damit das Markieren
  // nicht jede Zeile einzeln in den Browser-Verlauf schreibt.
  const [suche, setSuche] = useSearchParams();
  const ort = useLocation();
  const n = [5, 10, 20].includes(Number(suche.get("n"))) ? Number(suche.get("n")) : 5;
  const setN = (k: number) => { const q = new URLSearchParams(suche); q.set("n", String(k)); setSuche(q, { replace: true }); };
  const nach: LaufAuswahl = (AUSWAHL as string[]).includes(suche.get("k") ?? "") ? (suche.get("k") as LaufAuswahl) : "dauer";
  const fRoh = suche.get("f") ?? "";
  const aehnlich = /^a\d+$/.test(fRoh);                    // „a<id>" = aehnliche Foils (+-10 % Flaeche)
  const foilId: number | null = /^a?\d+$/.test(fRoh) ? Number(fRoh.replace("a", "")) : null;
  const stabId: number | null = /^\d+$/.test(suche.get("st") ?? "") ? Number(suche.get("st")) : null;
  // Gleiches Foil gegen andere (Jan, 02.12.2026): nur mit gewaehltem Foil, nicht bei Puls/Foilwechsel.
  const andereMoeglich = !!foilId && nach !== "puls" && nach !== "foilwechsel";
  const andere = andereMoeglich && suche.get("a") === "1";
  const setzeParam = (k: string, v: string | null) => {
    const q = new URLSearchParams(suche); if (v == null) q.delete(k); else q.set(k, v);
    q.delete("s"); q.delete("d");         // neue Auswahl -> Grundordnung der Liste
    setSuche(q, { replace: true });
  };
  const [foils, setFoils] = useState<Awaited<ReturnType<typeof api.longestRunFoils>>>([]);
  useEffect(() => { api.longestRunFoils().then(setFoils).catch(() => setFoils([])); }, []);
  const [laeufe, setLaeufe] = useState<Lauf[] | null>(null);
  const [sessions, setSessions] = useState<Record<number, SessionSummary>>({});
  const [lage, setLage] = useState<Record<number, LageZeile[]>>({});
  // Brett-Lage korrigiert (Standard) oder unkorrigiert (Jan, 08.10.2026).
  const [lageKorr, setLageKorr] = useState(true);
  // Eigene Auswahl fuer den Lage-Abschnitt: die N laengsten Laeufe MIT Handy am Brett (Jan,
  // 02.10.2026: „bei Top 5 im Abschnitt fuer die Attitude die 5 laengsten mit phone on board") —
  // unabhaengig von der Gesamtliste, deren laengste Laeufe meist von der Uhr stammen.
  const [brettLaeufe, setBrettLaeufe] = useState<Lauf[] | null>(null);
  // MARKIERTE Laeufe, gemeinsam fuer alle drei Ansichten (Jan, 02.10.2026: „egal in welcher der
  // drei Tabellen ich auf eine Zeile klicke … in allen Tabellen hervorheben und nach ganz oben
  // schieben, Mehrfachauswahl"). Reihenfolge = Reihenfolge des Markierens.
  const markiert = useMemo(() => (suche.get("m") ?? "").split(",").filter((x) => /^\d+-\d+$/.test(x)), [suche]);
  const setMarkiert = (f: string[] | ((alt: string[]) => string[])) => {
    const neu = typeof f === "function" ? f(markiert) : f;
    const q = new URLSearchParams(suche);
    if (neu.length) q.set("m", neu.join(",")); else q.delete("m");
    setSuche(q, { replace: true });
  };
  const markSet = useMemo(() => new Set(markiert), [markiert]);
  const sortGewaehlt = (SORT as readonly string[]).includes(suche.get("s") ?? "");
  const sortKey: SortKey = sortGewaehlt ? (suche.get("s") as SortKey) : "dauer";
  const sortAuf = sortGewaehlt && suche.get("d") === "auf";
  // Erster Klick: groesster Wert (bzw. neuestes Datum) zuerst, zweiter Klick dreht um.
  // „#" fuehrt zurueck zur Grundordnung.
  const sortieren = (k: SortKey | null) => {
    const q = new URLSearchParams(suche);
    if (k == null) { q.delete("s"); q.delete("d"); }
    else { q.set("s", k); if (k === sortKey && !sortAuf) q.set("d", "auf"); else q.delete("d"); }
    setSuche(q, { replace: true });
  };
  const umschalten = (k: string) => setMarkiert((alt) => alt.includes(k) ? alt.filter((x) => x !== k) : [...alt, k]);
  const schl = (l: Lauf) => `${l.session_id}-${l.run_idx}`;

  // VERGLEICHSKORB (Jan, 02.10.2026: „die laengsten Laeufe der Sessions, die ich zum Vergleich
  // markiert habe, ebenso anzeigen, auch die von anderen Fahrern, mit anderer Farbmarkierung"):
  // ein Lauf im Korb -> genau dieser; eine ganze Session -> ihr laengster Lauf.
  const korb = useCompare();
  useEffect(() => {
    korb.map((r) => r.sessionId).filter((id) => !sessions[id])
      .forEach((id) => api.session(id).then((x) => setSessions((alt) => ({ ...alt, [id]: x }))).catch(() => {}));
  }, [korb]); // eslint-disable-line react-hooks/exhaustive-deps
  const vergleich: Lauf[] = useMemo(() => korb.flatMap((r) => {
    const x = sessions[r.sessionId]; const segs = x?.analysis?.segments ?? [];
    if (!x || !segs.length) return [];
    const ri = r.runIdx ?? segs.reduce((b, sg, i) => ((sg.duration_s ?? 0) > (segs[b].duration_s ?? 0) ? i : b), 0);
    const sg = segs[ri]; if (!sg) return [];
    return [{ session_id: r.sessionId, run_idx: ri, started_at: x.started_at, tz: x.tz ?? null,
      spot: x.place_name ?? null, placement: x.placement ?? null, duration_s: sg.duration_s ?? null,
      distance_m: sg.distance_m ?? null, avg_speed_mps: sg.avg_speed_mps ?? null, max_speed_mps: sg.max_speed_mps ?? null,
      pumps: sg.pumps ?? null, avg_pump_hz: sg.avg_pump_hz ?? null, longest_glide_s: sg.longest_glide_s ?? null,
      t_start_ms: null, fahrer: x.owned === false ? (x.owner_name ?? "—") : null } as Lauf];
  }), [korb, sessions]);
  const vglSet = useMemo(() => new Set(vergleich.map(schl)), [vergleich]);
  useEffect(() => {
    vergleich.filter((l) => l.placement === "board" && !lage[l.session_id]).forEach((l) =>
      api.boardAttitude(l.session_id, { nurLaeufe: true })
        .then((a) => setLage((alt) => ({ ...alt, [l.session_id]: a.laeufe ?? [] }))).catch(() => {}));
  }, [vergleich]); // eslint-disable-line react-hooks/exhaustive-deps
  // Reihenfolge in jeder Ansicht: markierte (Markier-Reihenfolge) -> Vergleichskorb -> Rest.
  // MARKIERTE erscheinen in JEDER Ansicht, auch wenn sie dort nicht in den Top x stehen (Jan,
  // 02.10.2026: „wenn ich einen Lauf aus der Phone-on-board-Tabelle waehle, soll der auch in den
  // beiden anderen Tabellen angezeigt werden"). Die Lage-Tabelle nimmt davon nur Brett-Laeufe —
  // fuer die anderen gibt es keine Lage.
  function anordnen(arr: Lauf[], mitVergleich: Lauf[], nurBrett = false): Lauf[] {
    const bekannt = [...(laeufe ?? []), ...(brettLaeufe ?? []), ...vergleich];
    const zusatz = markiert.map((k) => bekannt.find((l) => schl(l) === k))
      .filter((x): x is Lauf => !!x && (!nurBrett || x.placement === "board"));
    const alle: Lauf[] = [];
    for (const l of [...arr, ...mitVergleich, ...zusatz]) if (!alle.some((a) => schl(a) === schl(l))) alle.push(l);
    const oben = markiert.map((k) => alle.find((l) => schl(l) === k)).filter((x): x is Lauf => !!x);
    const vgl = alle.filter((l) => vglSet.has(schl(l)) && !markSet.has(schl(l)));
    const rest = alle.filter((l) => !markSet.has(schl(l)) && !vglSet.has(schl(l)));
    // Sortiert wird INNERHALB der drei Gruppen — markierte bleiben oben, der Korb darunter.
    // Ohne gewaehlte Spalte bleibt alles wie geliefert (Markier-Reihenfolge, Korb-Reihenfolge).
    if (!sortGewaehlt) return [...oben, ...vgl, ...rest];
    return [...sortiert(oben), ...sortiert(vgl), ...sortiert(rest)];
  }
  function lageVon(l: Lauf): LageZeile | undefined {
    const k = lage[l.session_id]?.find((x) => x.lauf === l.run_idx);
    return k?.ok ? k : undefined;
  }
  function wert(l: Lauf, k: SortKey): number | null {
    switch (k) {
      case "datum": return l.started_at ? Date.parse(l.started_at) : null;
      case "krit": return kritWert(l);
      case "dauer": return l.duration_s ?? null;
      case "strecke": return l.distance_m ?? null;
      case "hrStart": return pulsDesLaufs(sessions[l.session_id], l.run_idx)[0];
      case "hrAvg": return pulsDesLaufs(sessions[l.session_id], l.run_idx)[1];
      case "hrEnd": return pulsDesLaufs(sessions[l.session_id], l.run_idx)[2];
      case "avg": return l.avg_speed_mps ?? null;
      case "max": return l.max_speed_mps ?? null;
      case "pumps": return l.pumps ?? null;
      case "rate": return l.avg_pump_hz ?? null;
      case "glide": return l.longest_glide_s ?? null;
      // Sortiert wird nach der Zahl, die oben in der Zelle steht: je Pumpzug (Mittelteil), bei kurzen
      // Laeufen die bisherige ueber den ganzen Lauf.
      case "pitch": { const x = lageVon(l); return (x?.technik?.teil !== "ganz" ? x?.technik?.mit?.pump_nicken_deg : null) ?? x?.pitch_amplitude_deg ?? null; }
      case "roll": { const x = lageVon(l); return (x?.technik?.teil !== "ganz" ? x?.technik?.mit?.pump_rollen_deg : null) ?? x?.roll_amplitude_deg ?? null; }
      case "yaw": return lageVon(l)?.gier_rms_deg_s ?? null;
      case "pitchHz": { const x = lageVon(l); return (x?.technik?.teil !== "ganz" ? x?.technik?.mit?.takt_hz : null) ?? x?.pitch_hz ?? null; }
      case "hub": { const x = lageVon(l); return (x?.technik?.teil !== "ganz" ? x?.technik?.mit?.hub_cm : null) ?? x?.hub_pp_cm ?? null; }
    }
  }
  function kritWert(l: Lauf): number | null {
    switch (nach) {
      case "tempo": return l.max_3s_mps ?? null;
      case "minute": return l.sprint_60s_mps ?? null;
      case "m100": return l.sprint_100m_mps ?? null;
      case "effizienz": return l.dist_per_pump_m ?? null;
      case "puls": return l.avg_hr ?? null;
      default: return null;
    }
  }
  const kritText = (l: Lauf) => {
    const v = kritWert(l);
    if (nach === "foilwechsel") return l.foil ?? "–";
    if (v == null) return "–";
    return nach === "effizienz" ? `${v.toFixed(1)} m` : (v * 3.6).toFixed(1);
  };
  // Fehlende Werte stehen immer unten, egal in welche Richtung sortiert wird.
  function sortiert(arr: Lauf[]): Lauf[] {
    return [...arr].sort((a, b) => {
      const va = wert(a, sortKey), vb = wert(b, sortKey);
      if (va == null || vb == null) return va == null ? (vb == null ? 0 : 1) : -1;
      return sortAuf ? va - vb : vb - va;
    });
  }
  // Anklickbarer Spaltentitel; der Pfeil zeigt die aktive Spalte und Richtung.
  const kopf = (k: SortKey | null, inhalt: React.ReactNode) => (
    <th className="px-3 py-2 font-medium">
      <button type="button" onClick={() => sortieren(k)}
        className={`inline-flex items-center gap-1 uppercase tracking-wide hover:text-slate-200 ${k === sortKey ? "text-slate-200" : ""}`}>
        {inhalt}
        {k === sortKey && <span aria-hidden>{sortAuf ? "▲" : "▼"}</span>}
      </button>
    </th>
  );
  // Scrollposition fuer den Rueckweg aus der Session-Detailansicht.
  const merkeScroll = () => { try { sessionStorage.setItem("laeufeScroll", String(window.scrollY)); } catch { /* egal */ } };
  const zuSession = (l: Lauf) => ({ pathname: `/sessions/${l.session_id}`, search: `?run=${l.run_idx}` });
  const zurueckState = { zurueck: `${ort.pathname}${ort.search}`, zurueckText: t("longest.title") };
  // Rueckweg aus der Session-Detailansicht: Position wiederherstellen, sobald die Liste da ist,
  // und bis zu ~4 s nachsetzen — das Seiten-Scrollen der App und die nachladenden Puls-Streifen
  // (die Seite waechst) schieben sie sonst wieder weg.
  const listeDa = !!laeufe;
  useEffect(() => {
    if (!listeDa) return;
    let y: string | null = null;
    try { y = sessionStorage.getItem("laeufeScroll"); sessionStorage.removeItem("laeufeScroll"); } catch { /* egal */ }
    if (!y) return;
    const ziel = Number(y);
    let n = 0;
    const iv = setInterval(() => {
      if (Math.abs(window.scrollY - ziel) > 4) window.scrollTo(0, ziel);
      if (++n >= 26) clearInterval(iv);
    }, 150);
    return () => clearInterval(iv);
  }, [listeDa]);
  const zeilenFarbe = (l: Lauf) => markSet.has(schl(l)) ? "bg-brand-500/20" : vglSet.has(schl(l)) ? "bg-amber-500/20" : "";
  const [fehler, setFehler] = useState(false);
  const einheit = pumpUnit();
  // Seit 02.10.2026 fuer alle (Jan: „jetzt auch fuer alle anzeigen, nicht mehr nur Admins").

  useEffect(() => {
    setLaeufe(null); setBrettLaeufe(null); setFehler(false);
    const f = nach === "foilwechsel" ? null : foilId, st = nach === "foilwechsel" || aehnlich ? null : stabId;
    api.longestRuns(n, false, nach, f, st, aehnlich, andere).then(setLaeufe).catch(() => setFehler(true));
    api.longestRuns(n, true, nach, f, st, aehnlich, andere).then(setBrettLaeufe).catch(() => setBrettLaeufe([]));
  }, [n, nach, foilId, stabId, aehnlich, andere]);
  useEffect(() => {
    // Volle Session auch fuer Brett-Laeufe: markiert man einen, erscheint er in den Puls-Streifen.
    (brettLaeufe ?? []).map((l) => l.session_id).filter((id, i, a) => a.indexOf(id) === i && !sessions[id])
      .forEach((id) => api.session(id).then((x) => setSessions((alt) => ({ ...alt, [id]: x }))).catch(() => {}));
    (brettLaeufe ?? []).map((l) => l.session_id).filter((id, i, a) => a.indexOf(id) === i && !lage[id])
      .forEach((id) => api.boardAttitude(id, { nurLaeufe: true })
        .then((a) => setLage((alt) => ({ ...alt, [id]: a.laeufe ?? [] }))).catch(() => {}));
  }, [brettLaeufe]); // eslint-disable-line react-hooks/exhaustive-deps

  // Je betroffener Session die volle Session (Puls) und bei „Handy am Brett" die Lage je Lauf.
  useEffect(() => {
    if (!laeufe) return;
    const ids = [...new Set(laeufe.map((l) => l.session_id))].filter((id) => !sessions[id]);
    ids.forEach((id) => api.session(id).then((s) => setSessions((alt) => ({ ...alt, [id]: s }))).catch(() => {}));
  }, [laeufe]); // eslint-disable-line react-hooks/exhaustive-deps

  const datum = (l: Lauf) => (l.started_at ? fmtDate(l.started_at, l.tz) : "–");
  const items: HrStripItem[] = useMemo(() => anordnen(laeufe ?? [], vergleich)
    .filter((l) => sessions[l.session_id])
    .map((l) => ({ key: `${l.session_id}-${l.run_idx}`, label: (l.fahrer ? `${l.fahrer} · ` : "") + (l.started_at ? fmtDate(l.started_at, l.tz, { day: "2-digit", month: "2-digit", year: "2-digit" }) : "–"),   // kurz; die Lauf-Nummer setzt CompareHrStrips selbst
                   session: sessions[l.session_id], runIdx: l.run_idx })),
  [laeufe, brettLaeufe, sessions, markiert, vergleich, sortKey, sortAuf, lage]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="py-2">   {/* volle Breite (Jan, 02.10.2026) — der Rahmen der App polstert schon */}
      {!eingebettet && <h1 className="mb-4 text-xl font-bold">{t("longest.title")}</h1>}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <select value={nach} onChange={(e) => setzeParam("k", e.target.value === "dauer" ? null : e.target.value)}
          aria-label={t("longest.by")} className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200">
          {AUSWAHL.map((k) => <option key={k} value={k}>{t(AUSWAHL_TEXT[k])}</option>)}
        </select>
        {foils.length > 1 && nach !== "foilwechsel" && (
          <select value={fRoh} onChange={(e) => { const q = new URLSearchParams(suche); if (e.target.value) q.set("f", e.target.value); else q.delete("f");
              q.delete("st"); q.delete("s"); q.delete("d"); setSuche(q, { replace: true }); }}
            aria-label={t("longest.foil")} className="max-w-full rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200">
            <option value="">{t("longest.allFoils")}</option>
            {foils.map((f) => <option key={f.foil_id} value={String(f.foil_id)}>{f.label ?? t("longest.noFoil")} ({f.sessions})</option>)}
            {foils.filter((f) => f.foil_id && f.area_cm2).map((f) => <option key={`a${f.foil_id}`} value={`a${f.foil_id}`}>{t("longest.similarFoil", { foil: f.label ?? "" })}</option>)}
          </select>
        )}
        {(() => {   // gleiches Setup: Stab zum gewaehlten Fluegel, nur wenn es mehr als einen gibt
          const f = !aehnlich && nach !== "foilwechsel" ? foils.find((x) => x.foil_id === foilId) : undefined;
          if (!f || f.stabs.length < 2) return null;
          return (
            <select value={stabId == null ? "" : String(stabId)} onChange={(e) => setzeParam("st", e.target.value === "" ? null : e.target.value)}
              aria-label={t("longest.stab")} className="max-w-full rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200">
              <option value="">{t("longest.allStabs")}</option>
              {f.stabs.map((x) => <option key={x.stab_id} value={String(x.stab_id)}>{x.label ?? t("longest.noStab")} ({x.sessions})</option>)}
            </select>
          );
        })()}
      </div>
      {andereMoeglich && (
        <label className="mb-3 flex w-fit cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" checked={andere} onChange={(e) => setzeParam("a", e.target.checked ? "1" : null)} className="accent-cyan-500" />
          {t("longest.withOthers")}
        </label>
      )}
      {andere && <p className="mb-3 text-sm text-slate-400">{t("longest.othersHint")}</p>}
      {HINWEIS[nach] && <p className="mb-3 text-sm text-slate-400">{t(HINWEIS[nach]!)}</p>}
      <div className="mb-5 flex flex-wrap gap-2">
        {ANZAHL.map((k) => (
          <button key={k} onClick={() => setN(k)}
            className={`rounded-lg px-3 py-1.5 text-sm ${n === k ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}>
            {t("longest.top", { n: k })}
          </button>
        ))}
        {markiert.length > 0 && (
          <button onClick={() => setMarkiert([])} className="rounded-lg px-3 py-1.5 text-sm text-brand-600 hover:underline dark:text-brand-300">
            {t("longest.unmark", { n: markiert.length })}
          </button>
        )}
      </div>
      <p className="-mt-3 mb-4 text-sm text-slate-400">{t("longest.markHint")}</p>

      {fehler && <Card className="p-4 text-sm text-red-400">{t("profile.error")}</Card>}
      {!laeufe && !fehler && <Spinner />}
      {laeufe && laeufe.length === 0 && <Card className="p-4 text-sm text-slate-400">{t("longest.none")}</Card>}

      {laeufe && laeufe.length > 0 && (
        <>
          {/* 1. Lauf-Tabelle: dieselben Spalten wie in der Session (sd.col*), plus woher der Lauf stammt. */}
          <Card className="mb-4 overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                  {kopf(null, "#")}
                  {kopf("datum", t("longest.session"))}
                  {KRIT_KOPF[nach] && kopf("krit", t(KRIT_KOPF[nach]!))}
                  {kopf("dauer", t("sd.colDuration"))}
                  {kopf("strecke", t("sd.colDistance"))}
                  {kopf("hrStart", t("sd.colHrStart"))}
                  {kopf("hrAvg", t("sd.colHrAvg"))}
                  {kopf("hrEnd", t("sd.colHrEnd"))}
                  {kopf("avg", t("sd.colAvg"))}
                  {kopf("max", t("longest.max"))}
                  {kopf("pumps", t("sd.colPumps"))}
                  {kopf("rate", t("sd.colAvgPump", { unit: einheit === "hz" ? "Hz" : t("unit.pumpPerMin") }))}
                  {kopf("glide", t("sd.colGlide"))}
                </tr>
              </thead>
              <tbody>
                {anordnen(laeufe, vergleich).map((l) => {
                  const [hs, ha, he] = pulsDesLaufs(sessions[l.session_id], l.run_idx);
                  return (
                    <tr key={schl(l)} onClick={() => umschalten(schl(l))}
                      className={`cursor-pointer border-b border-slate-800/50 hover:bg-slate-800/50 ${zeilenFarbe(l)}`}>
                      {/* Rang in der Gesamtliste — bleibt beim Hochschieben stehen; Vergleichslaeufe: „V". */}
                      <td className="px-3 py-2 tabular-nums text-slate-400">{laeufe.indexOf(l) >= 0 ? laeufe.indexOf(l) + 1 : vglSet.has(schl(l)) ? "V" : "–"}</td>
                      <td className="px-3 py-2">
                        <Link to={zuSession(l)} state={zurueckState} onClick={(e) => { e.stopPropagation(); merkeScroll(); }} className="text-brand-600 hover:underline dark:text-brand-300">
                          {datum(l)} · #{l.run_idx + 1}
                        </Link>
                        {l.fahrer && <span className="ml-1 font-semibold text-amber-600 dark:text-amber-300">· {l.fahrer}</span>}
                      </td>
                      {KRIT_KOPF[nach] && <td className="px-3 py-2 tabular-nums font-semibold">{kritText(l)}</td>}
                      <td className={`px-3 py-2 tabular-nums ${nach === "dauer" ? "font-semibold" : ""}`}>{mmss(l.duration_s)}</td>
                      <td className="px-3 py-2 tabular-nums">{l.distance_m != null ? `${Math.round(l.distance_m)} m` : "–"}</td>
                      <td className="px-3 py-2 tabular-nums">{hs ?? "–"}</td>
                      <td className="px-3 py-2 tabular-nums"><b>{ha ?? "–"}</b></td>
                      <td className="px-3 py-2 tabular-nums">{he ?? "–"}</td>
                      <td className="px-3 py-2 tabular-nums">{l.avg_speed_mps != null ? (l.avg_speed_mps * 3.6).toFixed(1) : "–"}</td>
                      <td className="px-3 py-2 tabular-nums">{l.max_speed_mps != null ? (l.max_speed_mps * 3.6).toFixed(1) : "–"}</td>
                      <td className="px-3 py-2 tabular-nums">{l.pumps ?? "–"}</td>
                      <td className="px-3 py-2 tabular-nums">{l.avg_pump_hz != null ? fmtPumpRate(l.avg_pump_hz, einheit, t) : "–"}</td>
                      <td className="px-3 py-2 tabular-nums">{l.longest_glide_s != null ? `${l.longest_glide_s.toFixed(1)} s` : "–"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>

          {/* 2. Puls ueber die Zeit — dieselben Streifen wie in der Session, je Lauf eine Zeile. */}
          {items.length > 0 ? <CompareHrStrips items={items} markiert={markSet} onKlick={umschalten} vergleich={vglSet}
            sortierung={{ puls: sortKey === "hrAvg", m: sortKey === "strecke", kmh: sortKey === "avg", auf: sortAuf }}
            onSortieren={(k) => sortieren(k === "puls" ? "hrAvg" : k === "m" ? "strecke" : "avg")} /> : <Spinner />}

          {/* 3. Lage je Lauf — nur Laeufe mit „Handy am Brett". */}
          {brettLaeufe && brettLaeufe.length > 0 && (
            <Card className="mt-6 overflow-x-auto">
              <div className="flex flex-wrap items-center gap-2 px-3 pt-3">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{t("sd.attitudePerRun")}</p>
                <span className="ml-auto"><KorrekturUmschalter korr={lageKorr} onChange={setLageKorr} /></span>
              </div>
              <table className="w-full min-w-[860px] text-sm">
                <thead>
                  <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                    {kopf("datum", t("longest.session"))}
                    {kopf("dauer", t("sd.colDuration"))}
                    {kopf("strecke", t("sd.colDistance"))}
                    <PhasenKopf sortierbar={(key, label) => ["pitch", "roll", "yaw", "pitchHz", "hub"].includes(key)
                      ? kopf(key as Parameters<typeof kopf>[0], label)
                      : <th key={key} className="px-3 py-2 text-right font-medium">{label}</th>} />
                  </tr>
                </thead>
                  {anordnen(brettLaeufe, vergleich.filter((v) => v.placement === "board"), true).map((l) => {
                    const k = lage[l.session_id]?.find((x) => x.lauf === l.run_idx);
                    const kopfZellen = (n: number) => (<>
                      <td rowSpan={n} className="px-3 py-1.5 align-top">
                        <Link to={zuSession(l)} state={zurueckState} onClick={(e) => { e.stopPropagation(); merkeScroll(); }} className="text-brand-600 hover:underline dark:text-brand-300">
                          {datum(l)} · #{l.run_idx + 1}
                        </Link>
                      </td>
                      <td rowSpan={n} className="px-3 py-1.5 align-top tabular-nums font-semibold">{mmss(l.duration_s)}</td>
                      <td rowSpan={n} className="px-3 py-1.5 align-top tabular-nums">{l.distance_m != null ? `${Math.round(l.distance_m)} m` : "–"}</td>
                    </>);
                    const zeile = `cursor-pointer ${LAUF_HOVER} ${zeilenFarbe(l)}`;
                    // Je Lauf eine Zeile pro Phase, wie „Lage je Lauf" in den Session-Details (Jan, 08.10.2026).
                    return !k?.ok ? (
                      <tbody key={schl(l)} className={LAUF_GRUPPE}>
                      <tr onClick={() => umschalten(schl(l))} className={zeile}>
                        {kopfZellen(1)}
                        <td colSpan={8} className="px-3 py-2 text-slate-500">{lage[l.session_id] ? "–" : "…"}</td>
                      </tr>
                      </tbody>
                    ) : (
                      <LaufPhasenZeilen key={schl(l)} k={k} korr={lageKorr} onClick={() => umschalten(schl(l))} className={zeile} vorne={kopfZellen} />
                    );
                  })}
              </table>
              <LaufLegende />
            </Card>
          )}

        </>
      )}
    </div>
  );
}

