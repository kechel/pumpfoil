import { useEffect, useMemo, useRef, useState } from "react";
import { Card } from "./ui";
import { useT } from "../i18n";
import { rampColor, hrColor, hrRange as hrRangeOf } from "../lib/trackColors";
import type { SessionSummary } from "../lib/api";
import { minMax } from "../lib/minmax";
import { istAufstieg, istSerie, laufNr, zeitfolge } from "../lib/laufArt";

// Puls-Streifen je Lauf auf der Vergleichsseite (Jans Entwurf 19.08., ausgeloest durch
// Frage eines Nutzers, wie der Puls beim Pumpen steigt).
//
// Eine Zeile = EIN Lauf. Waagerecht die Zeit AB LAUFBEGINN, alle Zeilen auf derselben Achse von 0
// bis zum laengsten gezeigten Lauf — dadurch sieht man auf einen Blick, wer wie lange durchhaelt
// UND wo im Lauf der Puls hochgeht. Eingefaerbt nach Puls ueber die uebliche Rampe.
//
// Regeln (Jan): Laeufe OHNE Puls werden komplett ignoriert, nicht grau gezeichnet. Sind einzelne
// Laeufe im Vergleichskorb markiert, zaehlen nur diese; sonst alle Laeufe aller Eintraege. Viele
// Zeilen sind ausdruecklich in Ordnung, die Seite scrollt.

export interface HrStripItem {
  key: string;
  // Fahrer bzw. Datum — wird im Demo-Modus unkenntlich gemacht. LEER lassen, wenn alle Zeilen
  // ohnehin von derselben Session stammen (Session-Detailansicht): dort stuende sonst in jeder
  // Zeile derselbe Name und die Lauf-Nummer ginge darin unter.
  label: string;
  session: SessionSummary | null;
  runIdx: number | null;  // null = alle Laeufe dieser Session
}

interface Zeile {
  key: string;
  item: string;           // HrStripItem.key — fuer Hervorheben/Anklicken
  label: string;
  nr: string;             // Lauf-Nummer INNERHALB der Session (1-basiert; Skitour „↑2"/„↓3")
  hr: (number | null)[];  // ein Wert je Sekunde ab Laufbeginn
  dist: number[];         // aufsummierte Strecke in Metern ab Laufbeginn, gleiche Laenge
  // Geschwindigkeit in km/h ab Laufbeginn, gleiche Laenge. Quelle ist die FERTIG GEGLAETTETE
  // 5-Sekunden-Reihe des Servers (`properties.speeds["5"]`, m/s) — nicht aus `dist` abgeleitet:
  // die Punkt-fuer-Punkt-Summe traegt GPS-Rauschen, und die Karte faerbt mit denselben Zahlen.
  spd: (number | null)[];
  kmhSchnitt?: number;    // Aufstieg: Schnitt des Servers ueber die Gehzeit (Uhren melden beim Gehen oft 0 km/h)
  // Anstieg gegenüber dem ersten GEMESSENEN Puls dieses Laufs. Der erste Wert kann fehlen (der
  // Sensor braucht ein paar Sekunden), deshalb nicht hr[0], sondern der erste nicht-leere.
  delta: (number | null)[];
}

// Abstand zweier Punkte in Metern. Leaflets map.distance macht das sonst in der App, hier gibt es
// aber keine Karte — und ein Canvas-Baustein soll Leaflet nicht mitschleppen.
function meterZwischen(a: number[], b: number[]): number {
  const R = 6371000, rad = Math.PI / 180;
  const dLat = (b[1] - a[1]) * rad, dLon = (b[0] - a[0]) * rad;
  const la1 = a[1] * rad, la2 = b[1] * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}
// GPS-Spruenge nicht mitzaehlen — dieselbe Schwelle wie in der Karten-/Abspiel-Logik.
const MAX_LUECKE_M = 200;

const ZEILE_H = 13;
const ZEILE_LUECKE = 8;

export function CompareHrStrips({ items, markiert, onKlick, vergleich, sortierung, onSortieren, zugeklappt = false }: {
  items: HrStripItem[];
  // Optional (Seite „Laengste Laeufe", Jan 02.10.2026): Zeilen anklickbar und hervorgehoben.
  // Schluessel ist `HrStripItem.key`; die Reihenfolge bestimmt der Aufrufer ueber `items`.
  markiert?: Set<string>;
  onKlick?: (itemKey: string) => void;
  // Zweite Farbe: Laeufe aus dem Vergleichskorb (auch fremde Fahrer), bernsteinfarben.
  vergleich?: Set<string>;
  // Optional: Spaltentitel anklickbar (Seite „Laengste Laeufe" sortiert damit alle drei Ansichten).
  // Die Reihenfolge der Zeilen bestimmt weiterhin der Aufrufer ueber `items`.
  sortierung?: { puls: boolean; m: boolean; kmh: boolean; auf: boolean };
  onSortieren?: (spalte: "puls" | "m" | "kmh") => void;
  // Session-Detail (Jan 18.11.2026): zugeklappt starten, Klick auf den Titel klappt auf.
  zugeklappt?: boolean;
}) {
  const t = useT();
  const [offen, setOffen] = useState(!zugeklappt);
  // Zwei Lesarten derselben Streifen (Jan, 11.09.2026): der absolute Puls, oder der ANSTIEG
  // gegenüber dem Start-Puls DESSELBEN Laufs. Der Anstieg macht Läufe vergleichbar, deren
  // Ausgangspuls verschieden hoch lag. Dieselbe Wahl wie in der Trainingskurve, deshalb auch
  // derselbe Merker — wer so liest, liest überall so.
  const [anstieg, setAnstieg] = useState(() => {
    try { return localStorage.getItem("hrRise") === "1"; } catch { return false; }
  });
  const setzeAnstieg = (v: boolean) => {
    setAnstieg(v);
    try { localStorage.setItem("hrRise", v ? "1" : "0"); } catch { /* privates Fenster */ }
  };
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const boxRef = useRef<HTMLDivElement | null>(null);

  // Hell-/Dunkel-Modus fuer den Balken-Hintergrund (Jan: ab Lauf-Ende nach rechts hell weiss,
  // dunkel schwarz lassen). Ein Canvas kennt keine CSS-Klassen, die Farbe muss also hier fallen.
  // Das Thema haengt als Klasse `theme-light` am <html> (lib/theme.ts) und aendert sich ohne
  // Event — deshalb ein MutationObserver, sonst bliebe der Balken nach dem Umschalten falsch.
  // Zeit-Position unter dem Zeiger (Index auf der gemeinsamen Achse, also Sekunde ab Laufbeginn).
  // null = kein Zeiger auf dem Diagramm.
  const [hoverI, setHoverI] = useState<number | null>(null);
  const [hell, setHell] = useState(() => document.documentElement.classList.contains("theme-light"));
  useEffect(() => {
    const el = document.documentElement;
    const beobachter = new MutationObserver(() => setHell(el.classList.contains("theme-light")));
    beobachter.observe(el, { attributes: true, attributeFilter: ["class"] });
    return () => beobachter.disconnect();
  }, []);

  const zeilen = useMemo<Zeile[]>(() => {
    const out: Zeile[] = [];
    for (const it of items) {
      const a = it.session?.analysis;
      const segs = a?.segments ?? [];
      const hr: (number | null)[] = a?.track_geojson?.properties?.hr ?? [];
      const coords: number[][] = a?.track_geojson?.geometry?.coordinates ?? [];
      // Dieselbe Wahl wie in CompareMap: das 5-s-Fenster, mit Rueckfall auf die ungeglaettete
      // Reihe fuer Altbestaende, die `speeds` noch nicht mitbringen.
      const spdMps: number[] = a?.track_geojson?.properties?.speeds?.["5"]
        ?? a?.track_geojson?.properties?.speeds_mps ?? [];
      if (!segs.length || !hr.length) continue;
      const idxs = it.runIdx != null ? [it.runIdx] : zeitfolge(segs);
      for (const ri of idxs) {
        const s: any = segs[ri];
        if (!s || s.i_start == null || s.i_end == null) continue;
        if (istSerie(s) && s.hr_avg == null) continue;   // Serie vor der ersten Position: die Spur hat dafuer keinen Puls
        const werte = hr.slice(Math.max(0, s.i_start), Math.min(s.i_end + 1, hr.length))
          .map((v) => (v != null && v > 0 ? v : null));
        // Laeufe ohne Puls komplett ueberspringen (Jan) — eine graue Zeile hilft niemandem.
        if (!werte.some((v) => v != null)) continue;
        // Strecke ab Laufbeginn, damit die Maus-Anzeige beides zeigen kann.
        const von = Math.max(0, s.i_start);
        const dist: number[] = [];
        let summe = 0;
        for (let k = 0; k < werte.length; k++) {
          if (k > 0) {
            const p1 = coords[von + k - 1], p2 = coords[von + k];
            if (p1 && p2) {
              const d = meterZwischen(p1, p2);
              if (d <= MAX_LUECKE_M) summe += d;
            }
          }
          dist.push(summe);
        }
        // Auf die Lauf-Strecke des Servers normieren. Meine Punkt-fuer-Punkt-Summe liegt 0,3-0,5 %
        // daneben (an echten Daten gemessen) — ohne das zeigte die Maus-Anzeige am Laufende 615 m,
        // waehrend die Lauf-Tabelle direkt darueber 618 m sagt. Der Verlauf bleibt derselbe, nur
        // der Endwert stimmt mit der Tabelle ueberein.
        const soll = typeof s.distance_m === "number" ? s.distance_m : null;
        const ist = dist[dist.length - 1] ?? 0;
        if (soll != null && ist > 0) {
          const f = soll / ist;
          for (let k = 0; k < dist.length; k++) dist[k] *= f;
        }
        const spd: (number | null)[] = [];
        for (let k = 0; k < werte.length; k++) {
          // Aufstieg: Tempo aus der Strecke (10-s-Fenster), das der Uhr steht beim Gehen oft auf 0
          const k0 = Math.max(0, k - 5), k1 = Math.min(werte.length - 1, k + 5);
          const v = istAufstieg(s) ? (dist[k1] - dist[k0]) / Math.max(1, k1 - k0) : spdMps[von + k];
          spd.push(v != null && isFinite(v) ? v * 3.6 : null);
        }
        // Ein Punkt ist NICHT immer eine Sekunde (Nutzer-Feedback 12.11.2026): Uhren mit „intelligenter Aufzeichnung"
        // (z. B. Garmin Instinct ueber Garmin Connect) speichern nur etwa alle 2 s einen Punkt — die Zeitachse war dann
        // halb so lang wie der Lauf. Generisch aus den Daten: weichen Punktzahl und Laufdauer (Server, `duration_s`)
        // um mehr als 2 s ab, wird auf die echte Dauer umgerechnet — je Sekunde der zeitlich naechste Punkt
        // (gleichmaessige Abstaende angenommen; Zeiten je Punkt gibt es nur in der eigenen Ansicht).
        const dauer = typeof s.duration_s === "number" ? Math.round(s.duration_s) : null;
        const n = werte.length;
        const umrechnen = dauer != null && n > 1 && Math.abs(dauer - (n - 1)) > 2;
        const jeSek = <T,>(a: T[]): T[] => (!umrechnen ? a
          : Array.from({ length: dauer! + 1 }, (_, sek) => a[Math.min(n - 1, Math.round((sek * (n - 1)) / dauer!))]));
        const hrS = jeSek(werte), distS = jeSek(dist), spdS = jeSek(spd);
        const basis = hrS.find((v) => v != null) ?? null;
        const delta = hrS.map((v) => (v != null && basis != null ? v - basis : null));
        out.push({ key: `${it.key}:${ri}`, item: it.key, label: it.label, nr: laufNr(segs, ri), hr: hrS, dist: distS, spd: spdS, delta,
          kmhSchnitt: istAufstieg(s) && s.avg_speed_mps != null ? s.avg_speed_mps * 3.6 : undefined });
      }
    }
    return out;
  }, [items]);

  // Puls-Bereich fuer die Farbrampe — ueber die GANZEN Tracks, nicht nur ueber die Laufabschnitte.
  //
  // Das ist wichtig und war zuerst falsch: die Karten (SessionDetail und CompareMap) spannen ihre
  // Rampe ueber alle Punkte der ganzen Session bzw. aller verglichenen Sessions. Wer nur ueber die
  // Laeufe skaliert, zeigt DIESELBE Pulszahl in einer anderen Farbe als die Karte direkt darueber.
  // An echten Daten gemessen (Session A): 114 bpm liegen auf der Karte bei 49 % der Rampe, (Fall 2026-08-19-j)
  // ueber die Laeufe skaliert bei 84 % — gruen-gelb gegen orange-rot, fuer denselben Wert.
  // Gleiche Formel wie dort: Minimum/Maximum ueber alle nicht-leeren Werte, Rueckfall 100…170.
  const bereich = useMemo<[number, number]>(
    () => hrRangeOf(...items.map((it) => it.session?.analysis?.track_geojson?.properties?.hr ?? [])),
    [items],
  );
  const [lo, hi] = bereich;
  // Eigener Bereich fuer den Anstieg: die absolute Skala (z. B. 100…170) passt darauf nicht.
  // Ueber ALLE Zeilen, damit dieselbe Farbe in jeder Zeile dasselbe bedeutet. Mindestens 10 bpm
  // Spanne, sonst faerbt Messrauschen die halbe Rampe aus.
  const dBereich = useMemo<[number, number]>(() => {
    const alle = zeilen.flatMap((z) => z.delta).filter((v): v is number => v != null);
    if (!alle.length) return [0, 10];
    const [lo, hi] = minMax(alle);   // ohne Spread (lange Aufnahmen, s. lib/minmax.ts)
    const min = Math.min(lo, 0);
    return [min, Math.max(hi, min + 10)];
  }, [zeilen]);
  const [dLo, dHi] = dBereich;

  // Seilspringen: auf der Stelle, Strecke und Tempo waeren ueberall 0 — nur die Pulsspalte
  const nurPuls = items.length > 0 && items.every((it) => it.session?.sport_class === "jump_rope");
  const maxLen = useMemo(() => zeilen.reduce((m, z) => Math.max(m, z.hr.length), 0), [zeilen]);

  // Zusammenfassung je Lauf fuer die Werte-Spalte ohne Zeiger (s. unten).
  const zusammen = (z: Zeile) => {
    const hr = z.hr.filter((v): v is number => v != null);
    const sp = z.spd.filter((v): v is number => v != null);
    const dEnde = [...z.delta].reverse().find((v) => v != null);
    const puls = anstieg
      ? (dEnde == null ? "–" : dEnde > 0 ? `+${dEnde}` : `${dEnde}`)
      : (hr.length ? `${Math.round(hr.reduce((a, b) => a + b, 0) / hr.length)}` : "–");
    return {
      puls,
      m: z.dist.length ? String(Math.round(z.dist[z.dist.length - 1])) : "–",
      kmh: z.kmhSchnitt != null ? z.kmhSchnitt.toFixed(1) : sp.length ? (sp.reduce((a, b) => a + b, 0) / sp.length).toFixed(1) : "–",
    };
  };

  useEffect(() => {
    const cv = canvasRef.current, box = boxRef.current;
    if (!cv || !box || !zeilen.length || !maxLen) return;
    const dpr = window.devicePixelRatio || 1;
    const w = box.clientWidth;
    const h = zeilen.length * (ZEILE_H + ZEILE_LUECKE);
    cv.width = Math.max(1, Math.round(w * dpr));
    cv.height = Math.max(1, Math.round(h * dpr));
    cv.style.width = `${w}px`;
    cv.style.height = `${h}px`;
    const g = cv.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    zeilen.forEach((z, r) => {
      const y = r * (ZEILE_H + ZEILE_LUECKE);
      // Hintergrund der vollen Achse: zeigt, wie weit dieser Lauf im Vergleich reicht.
      // Ab Lauf-Ende nach rechts bleibt er sichtbar — hell weiss, dunkel dunkelgrau.
      g.fillStyle = hell ? "#ffffff" : "#1e293b";
      g.fillRect(0, y, w, ZEILE_H);
      const reihe = anstieg ? z.delta : z.hr;
      for (let i = 0; i < reihe.length; i++) {
        const v = reihe[i];
        const x0 = (i / maxLen) * w;
        const x1 = ((i + 1) / maxLen) * w;
        // Kein Messwert -> WEISS (Jan, 04.09.). Vorher blieb der Streifen dort einfach in der
        // Hintergrundfarbe, im dunklen Modus also dunkelgrau — das sah nach „niedrige Zone" aus
        // statt nach „nicht gemessen". Stehengebliebene Pulswerte nimmt die Analyse heraus
        // (detect_v2.puls_ohne_eingefrorene), sie landen also hier als null.
        // Im Anstiegs-Modus NICHT hrColor: das faerbt alles <= 0 weiss („nicht gemessen"), und
        // ein Anstieg von 0 oder ein fallender Puls sind echte Werte, keine Luecke.
        g.fillStyle = v == null ? "#ffffff"
          : anstieg ? rampColor((v - dLo) / Math.max(dHi - dLo, 1))
          : hrColor(v, bereich);
        g.fillRect(x0, y, Math.max(x1 - x0, 1), ZEILE_H);
      }
    });
    // Fuehrungslinie an der Zeit-Position unter dem Zeiger, ueber alle Zeilen hinweg.
    if (hoverI != null) {
      const x = ((hoverI + 0.5) / maxLen) * w;
      g.fillStyle = hell ? "rgba(15,23,42,0.75)" : "rgba(255,255,255,0.8)";
      g.fillRect(Math.round(x), 0, 1, h);
    }
  }, [zeilen, maxLen, bereich, hell, hoverI, anstieg, dLo, dHi, offen]);

  const dauer = (n: number) => `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`;

  if (!zeilen.length) return null;
  const titel = `${t("field.2")} · ${t("compare.runsTitle").replace("{count}", String(zeilen.length))}`;
  if (!offen) {
    return (
      <button type="button" onClick={() => setOffen(true)} aria-expanded={false}
        className="flex items-center gap-1 text-sm font-semibold text-slate-200 hover:text-brand-500">
        <span aria-hidden="true" className="inline-block w-3">▸</span>{titel}
      </button>
    );
  }

  return (
    <Card className="p-3">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {zugeklappt ? (
            <button type="button" onClick={() => setOffen(false)} aria-expanded={true}
              className="flex items-center gap-1 text-sm font-semibold text-slate-200 hover:text-brand-500">
              <span aria-hidden="true" className="inline-block w-3">▾</span>{titel}
            </button>
          ) : (
            <h3 className="text-sm font-semibold text-slate-200">{titel}</h3>
          )}
          <div className="inline-flex rounded-lg border border-slate-700 p-0.5">
            {[false, true].map((v) => (
              <button key={String(v)} type="button" onClick={() => setzeAnstieg(v)}
                aria-pressed={anstieg === v}
                className={`rounded px-2.5 py-1 text-sm ${anstieg === v
                  ? "bg-brand-500 font-semibold text-slate-950" : "text-slate-300 hover:text-slate-100"}`}>
                {t(v ? "hr.viewRise" : "hr.viewPeak")}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-1.5 text-sm text-slate-400">
          {hoverI != null && (
            <span className="mr-1 rounded bg-slate-800 px-1.5 py-0.5 font-semibold tabular-nums text-slate-200">
              {dauer(hoverI)}
            </span>
          )}
          <span className="tabular-nums">{anstieg ? (dLo > 0 ? `+${dLo}` : dLo) : lo}</span>
          <span
            className="inline-block h-2 w-24 rounded"
            style={{ background: `linear-gradient(to right, ${rampColor(0)}, ${rampColor(0.5)}, ${rampColor(1)})` }}
          />
          <span className="tabular-nums">{anstieg ? `+${dHi}` : hi} bpm</span>
        </div>
      </div>
      {/* Spaltentitel EINMAL oben statt in jeder Zeile (Jan, 11.09.2026). Eigene Flex-Zeile mit
          nur zwei Kindern: ein dehnbarer Platzhalter und dieselbe feste Breite wie die
          Werte-Spalte darunter. Dadurch fluchten die Titel mit den Zahlen, ohne dass diese
          Zeile die Breiten der Namens- und Canvas-Spalte kennen muesste — die sind
          inhaltsgetrieben und liessen sich hier gar nicht nachbilden. */}
      <div className="flex gap-2">
        <div className="min-w-0 flex-1" />
        {/* Auf dem Handy nur die Puls-Spalte: mit allen drei blieben dem Streifen dort wenige
            Pixel (Jan, 02.10.2026). Strecke und Tempo stehen in der Lauf-Tabelle darueber. */}
        <div className={`flex w-12 shrink-0 items-center gap-1 whitespace-nowrap pb-1 text-sm leading-none text-slate-400 ${nurPuls ? "" : "sm:w-[184px]"}`}>
          {(["puls", "m", "kmh"] as const).filter((sp) => sp === "puls" || !nurPuls).map((sp) => {
            const text = sp === "puls" ? (anstieg ? "Δ bpm" : "bpm") : sp === "m" ? "m" : "km/h (5s)";
            const breite = sp === "puls" ? "w-12" : sp === "m" ? "hidden w-14 sm:inline-flex" : "hidden w-[72px] sm:inline-flex";
            if (!onSortieren) return <span key={sp} className={`${sp === "puls" ? "w-12" : sp === "m" ? "hidden w-14 sm:inline" : "hidden w-[72px] sm:inline"} shrink-0 text-right`}>{text}</span>;
            const aktiv = !!sortierung?.[sp];
            return (
              <button key={sp} type="button" onClick={() => onSortieren(sp)}
                className={`${breite} shrink-0 justify-end text-right hover:text-slate-200 ${aktiv ? "text-slate-200" : ""}`}>
                {text}{aktiv && <span aria-hidden className="ml-0.5">{sortierung!.auf ? "▲" : "▼"}</span>}
              </button>
            );
          })}
        </div>
      </div>
      <div className="flex gap-2">
        <div className="shrink-0">
          {zeilen.map((z) => (
            <div
              key={z.key}
              onClick={onKlick ? () => onKlick(z.item) : undefined}
              className={`flex items-center justify-end gap-1.5 rounded px-1 text-sm leading-none ${
                markiert?.has(z.item) ? "bg-brand-500/20 font-semibold text-slate-100"
                  : vergleich?.has(z.item) ? "bg-amber-500/20 text-slate-200" : "text-slate-400"} ${
                onKlick ? "cursor-pointer hover:bg-slate-800/60" : ""}`}
              style={{ height: ZEILE_H, marginBottom: ZEILE_LUECKE }}
            >
              {z.label && <span className="pf-name max-w-[5.5rem] truncate sm:max-w-[9rem]">{z.label}</span>}
              <span className="tabular-nums text-slate-500">{/^\d/.test(z.nr) ? `#${z.nr}` : z.nr}</span>
            </div>
          ))}
        </div>
        <div
          ref={boxRef}
          className="min-w-0 flex-1"
          // pointer statt mouse: funktioniert damit auch beim Ziehen auf dem Touchscreen.
          onPointerMove={(ev) => {
            const r = ev.currentTarget.getBoundingClientRect();
            const f = (ev.clientX - r.left) / Math.max(r.width, 1);
            setHoverI(Math.max(0, Math.min(maxLen - 1, Math.floor(f * maxLen))));
          }}
          onPointerLeave={() => setHoverI(null)}
        >
          <canvas ref={canvasRef} className="cursor-crosshair" />
          <div className="mt-1 flex justify-between text-sm tabular-nums text-slate-400">
            <span>0:00</span>
            <span>{dauer(maxLen)}</span>
          </div>
        </div>
        {/* Werte-Spalte: zeigt fuer JEDEN Lauf die Zahlen an der Zeit-Position unter dem Zeiger.
            Immer vorhanden (auch leer), damit beim Ueberfahren nichts springt. Laeufe, die zu
            diesem Zeitpunkt schon vorbei sind, bleiben leer statt „0" zu behaupten. */}
        <div className={`w-12 shrink-0 overflow-hidden ${nurPuls ? "" : "sm:w-[184px]"}`}>
          {zeilen.map((z) => {
            const i = hoverI;
            const da = i != null && i < z.hr.length;
            const puls = da ? (anstieg ? z.delta[i!] : z.hr[i!]) : null;
            return (
              <div
                key={z.key}
                onClick={onKlick ? () => onKlick(z.item) : undefined}
                className={`flex items-center gap-1 whitespace-nowrap rounded text-sm leading-none tabular-nums text-slate-300 ${
                  markiert?.has(z.item) ? "bg-brand-500/20" : vergleich?.has(z.item) ? "bg-amber-500/20" : ""} ${onKlick ? "cursor-pointer" : ""}`}
                style={{ height: ZEILE_H, marginBottom: ZEILE_LUECKE }}
              >
                {/* Nur Zahlen — die Einheiten stehen einmal als Spaltentitel oben. Feste,
                    rechtsbuendige Breiten, damit beim Ueberfahren nichts springt; fehlt ein
                    Wert, steht ein Strich statt „0" (das waere eine Behauptung). */}
                {da ? (
                  <>
                    <span className="w-12 shrink-0 text-right font-semibold text-slate-100">
                      {puls == null ? "–" : anstieg && puls > 0 ? `+${puls}` : `${puls}`}
                    </span>
                    <span className="hidden w-14 shrink-0 text-right sm:inline">{Math.round(z.dist[i!])}</span>
                    <span className="hidden w-[72px] shrink-0 text-right sm:inline">
                      {z.spd[i!] != null ? z.spd[i!]!.toFixed(1) : "–"}
                    </span>
                  </>
                ) : (
                  // OHNE Zeiger die Zusammenfassung je Lauf (Jan, 02.10.2026: „mir fehlt noch der Puls
                  // bei den Laeufen, der wird nirgendwo angezeigt" — auf dem Handy gibt es kein
                  // Ueberfahren, die Spalte blieb dort immer leer). Ø-Puls (im Anstieg-Modus der
                  // Anstieg am Ende), Lauf-Strecke, Ø-Tempo — gedaempft, damit man sie von den
                  // Werten unter dem Zeiger unterscheidet.
                  <>
                    <span className="w-12 shrink-0 text-right text-slate-400">{zusammen(z).puls}</span>
                    <span className="hidden w-14 shrink-0 text-right text-slate-400 sm:inline">{zusammen(z).m}</span>
                    <span className="hidden w-[72px] shrink-0 text-right text-slate-400 sm:inline">{zusammen(z).kmh}</span>
                  </>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </Card>
  );
}
