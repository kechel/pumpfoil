import { istAufstieg } from "../lib/laufArt";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, getToken } from "../lib/api";
import { useI18n } from "../i18n";
import { CloseIcon, ShareIcon, CameraIcon, DownloadIcon } from "./Icons";
import { useCloseOnBack } from "../lib/useCloseOnBack";

// Konfig-Dialog vor dem Teilen einer Session-Card. Track-Farbmodus, Stats-Auswahl
// (leere Stats erscheinen nicht), optionales Hintergrund-Foto mit Pinch-Zoom/Verschieben.
// Farbe + Stats werden im Nutzerprofil (settings.share) als Default gespeichert.
// Card kommt server-generiert; das Foto wird lokal per Canvas darunter komponiert.

const N = 1080;
// Reihenfolge wie auf der Card. „Ø Speed" steht zwischen Pumps und Top-Speed (Vorgabe Jan,
// 13.09.2026) — die beiden Geschwindigkeiten damit nebeneinander, Schnitt vor Spitze.
const STAT_ORDER = ["foiling", "runs", "pumps", "avgspeed", "speed", "time", "longest", "distance", "pumprate"] as const;
// Beschriftung: DIESELBEN Schluessel, die der Server fuer das PNG benutzt
// (`scripts/i18n-sharecard.py` erzeugt daraus `server/app/sharecard_labels.py`). Frueher stand
// hier eine feste deutsche Liste — dann zeigte die Auswahl deutsche Woerter und das Bild
// haette theoretisch andere zeigen koennen. Eine Quelle, kein Auseinanderlaufen.
const STAT_KEY: Record<string, string> = {
  foiling: "share.stat.foiling", runs: "share.stat.runs", pumps: "share.stat.pumps",
  avgspeed: "share.stat.avgspeed", speed: "share.stat.speed", time: "share.stat.time",
  longest: "share.stat.longest", distance: "share.stat.distance", pumprate: "share.stat.pumprate",
};

function availableStats(a: any): string[] {
  if (!a) return [];
  const ok: Record<string, boolean> = {
    foiling: a.foiling_distance_m > 0, runs: a.num_runs > 0, pumps: a.pump_count > 0,
    // Schnitt = Foiling-Strecke / Foil-Zeit; ohne eines von beiden gibt es ihn nicht.
    avgspeed: a.foiling_time_s > 0 && a.foiling_distance_m > 0,
    speed: a.max_speed_mps > 0, time: a.foiling_time_s > 0, longest: a.best_distance_m > 0,
    distance: a.foiling_distance_m > 0 && a.pump_count > 0, pumprate: a.foiling_time_s > 0 && a.pump_count > 0,
  };
  return STAT_ORDER.filter((k) => ok[k]);
}

function loadImg(src: string): Promise<HTMLImageElement> {
  return new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = src; });
}

// Bild als Blob laden (fetch -> objectURL -> Image). Wichtig fürs Teilen: ein per <img src>
// direkt geladenes (u. U. vom Service-Worker gecachtes) Bild kann das Canvas „tainten" ->
// canvas.toBlob liefert null -> leere Datei -> WhatsApp/Fotos „kein Zugriff". Ein Blob-URL-
// Bild ist immer same-origin -> Canvas bleibt sauber.
async function loadImgBlob(url: string): Promise<HTMLImageElement> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`img ${r.status}`);
  return loadImg(URL.createObjectURL(await r.blob()));
}

export function ShareDialog({ sessionId, analysis, defaultPhoto, initialHighlight, onClose }: {
  sessionId: number; analysis: any; defaultPhoto?: string | null;
  initialHighlight?: number | null;   // in der Detailansicht ausgewählter Lauf -> vorauswählen
  onClose: () => void;
}) {
  const { t, lang } = useI18n();
  useCloseOnBack(true, onClose);
  const avail = availableStats(analysis);
  const hasHr = !!((analysis?.track_geojson?.properties?.hr || []).some((v: number | null) => v != null));
  const [color, setColor] = useState<"cyan" | "speed" | "hr">("cyan");
  const [sel, setSel] = useState<Set<string>>(new Set(avail));
  const [dim, setDim] = useState(0.55);   // Abdunklung des Hintergrundfotos (Scrim-Deckkraft)
  const [showTrack, setShowTrack] = useState(true);   // Track (GPS-Läufe) anzeigen?
  const [shade, setShade] = useState<"light" | "dark">("light");  // Textfarbe: helles/dunkles Blau
  const segments: any[] = (analysis?.segments ?? []).filter((s: any) => !istAufstieg(s));   // Bild kommt vom Server: Abfahrten
  const [highlight, setHighlight] = useState(initialHighlight ?? -1);   // -1 = alle Läufe, sonst 0-basierter Lauf
  const [cardTitle, setCardTitle] = useState("");     // optionaler eigener Titel/Text
  // Kartenhintergrund: "" = keiner, sonst die Ebene wie in der PWA-Karte. Foto und Karte
  // schliessen sich aus — beides sind Hintergruende, und die Karte muss deckungsgleich unter dem
  // Track liegen, was sie unter einem verschobenen Foto nicht kann.
  const [karte, setKarte] = useState<"" | "karte" | "satellit">("");
  const [hasPhoto, setHasPhoto] = useState(false);
  // Ebene, fuer die der Server seinen gemessenen Schleierwert schon geliefert hat. Beim ersten
  // Bild einer Ebene fragen wir ihn automatisch an (dim=-1) und stellen den Regler danach.
  const autoFuer = useRef<string>("");
  const [busy, setBusy] = useState(false);
  const [shareErr, setShareErr] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loading, setLoading] = useState(true);   // Vorschau wird (neu) berechnet

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cardRef = useRef<HTMLImageElement | null>(null);      // server-Card (navy o. transparent)
  const photoRef = useRef<HTMLImageElement | null>(null);
  const xf = useRef({ x: 0, y: 0, w: N, h: N });              // Foto-Rechteck in 1080-Einheiten
  const ptrs = useRef<Map<number, { x: number; y: number }>>(new Map());
  const fileRef = useRef<HTMLInputElement>(null);

  // Defaults aus dem Profil laden
  useEffect(() => {
    api.getSettings().then((s) => {
      const sh = (s as any)?.share || {};
      if (sh.color === "cyan" || sh.color === "speed" || (sh.color === "hr" && hasHr)) setColor(sh.color);
      if (Array.isArray(sh.stats)) {
        const keep = sh.stats.filter((k: string) => avail.includes(k));
        if (keep.length) setSel(new Set(keep));
      }
      if (typeof sh.dim === "number") setDim(sh.dim);
      if (typeof sh.track === "boolean") setShowTrack(sh.track);
      if (sh.shade === "light" || sh.shade === "dark") setShade(sh.shade);
      // Hintergrund nur uebernehmen, wenn KEIN Session-Foto vorliegt — das hat Vorrang und ist
      // oben schon gesetzt worden.
      if ((sh.karte === "karte" || sh.karte === "satellit") && !defaultPhoto) setKarte(sh.karte);
    }).catch(() => {}).finally(() => setLoaded(true));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Session-Foto (falls vorhanden) automatisch als Hintergrund vorbelegen.
  useEffect(() => {
    if (!defaultPhoto) return;
    loadImgBlob(defaultPhoto).then((img) => {
      photoRef.current = img;
      const s = Math.max(N / img.width, N / img.height);
      xf.current = { x: (N - img.width * s) / 2, y: (N - img.height * s) / 2, w: img.width * s, h: img.height * s };
      setHasPhoto(true);
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Defaults speichern (entprellt), sobald geladen
  useEffect(() => {
    if (!loaded) return;
    const id = setTimeout(() => {
      api.saveSettings({ share: { color, stats: STAT_ORDER.filter((k) => sel.has(k)), dim, track: showTrack, shade, karte } }).catch(() => {});
    }, 500);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [color, [...sel].sort().join(","), dim, showTrack, shade, karte, loaded]);

  // Dim ändert nur den Scrim -> lokal neu zeichnen (kein Server-Refetch).
  useEffect(() => { draw(); /* eslint-disable-next-line */ }, [dim]);

  function draw() {
    const cv = canvasRef.current; if (!cv) return;
    const ctx = cv.getContext("2d")!; ctx.clearRect(0, 0, N, N);
    if (hasPhoto && photoRef.current) {
      const r = xf.current; ctx.drawImage(photoRef.current, r.x, r.y, r.w, r.h);
      ctx.fillStyle = `rgba(2,6,23,${dim})`; ctx.fillRect(0, 0, N, N);
    }
    if (cardRef.current) ctx.drawImage(cardRef.current, 0, 0, N, N);
  }

  // Card (server) neu holen bei Farbe/Stats/Foto-An-Aus -> solange Vorschau veraltet: Ladeindikator
  useEffect(() => {
    let alive = true;
    setLoading(true);
    const id = setTimeout(async () => {
      try {
        const tok = getToken();
        const chosen = STAT_ORDER.filter((k) => sel.has(k));
        const hintergrund = hasPhoto ? "transparent" : (karte || "navy");
        // Erstes Bild einer Kartenebene: Schleier vom Server messen lassen (s. sharecard._schleier).
        const brauchtAuto = !!karte && !hasPhoto && autoFuer.current !== karte;
        const q = new URLSearchParams({ color, bg: hintergrund, track: showTrack ? "1" : "0", shade });
        if (karte && !hasPhoto) q.set("dim", brauchtAuto ? "-1" : String(dim));
        if (showTrack && highlight >= 0) q.set("highlight", String(highlight));
        // "none" = explizit KEINE Stats (sonst interpretiert der Server "leer" als Default=alle).
        q.set("stats", chosen.length ? chosen.join(",") : "none");
        if (cardTitle.trim()) q.set("title", cardTitle.trim());
        // Sprache der Beschriftung: was der Mensch gerade SIEHT, nicht was im Profil steht.
        q.set("lang", lang);
        const res = await fetch(`/api/sessions/${sessionId}/share.png?${q}`, { headers: tok ? { Authorization: `Bearer ${tok}` } : {} });
        if (!res.ok || !alive) return;
        const img = await loadImg(URL.createObjectURL(await res.blob()));
        if (!alive) return;
        cardRef.current = img; draw();
        if (brauchtAuto) {
          autoFuer.current = karte;
          const gemessen = parseFloat(res.headers.get("X-Card-Dim") || "");
          // Das kostet EIN zusaetzliches Rendern: der neue Regler-Wert loest den Effekt erneut
          // aus, diesmal mit festem `dim`. Das Bild ist dasselbe, die Kacheln liegen im
          // Server-Cache — dafuer steht der Regler an der gemessenen statt an einer geratenen
          // Stelle, und alles danach laeuft ueber denselben Weg wie beim Foto.
          if (!Number.isNaN(gemessen) && Math.abs(gemessen - dim) > 0.001) setDim(gemessen);
        }
      } catch { /* ignore */ }
      finally { if (alive) setLoading(false); }
    }, 160);
    return () => { alive = false; clearTimeout(id); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
    // `dim` steht hier drin, weil der Schleier bei der Karte SERVERSEITIG ins Bild kommt (beim
    // Foto dagegen lokal, s. den Effekt darueber). Der Regler loest also eine Neuberechnung aus —
    // entprellt, und die Kacheln kommen aus dem Plattencache.
  }, [color, [...sel].sort().join(","), hasPhoto, showTrack, shade, cardTitle, highlight, lang,
      karte, karte && !hasPhoto ? dim : 0]);

  async function pickPhoto(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0]; if (!f) return;
    const img = await loadImg(URL.createObjectURL(f));
    photoRef.current = img;
    // Cover-Fit als Start
    const s = Math.max(N / img.width, N / img.height);
    xf.current = { x: (N - img.width * s) / 2, y: (N - img.height * s) / 2, w: img.width * s, h: img.height * s };
    setKarte("");                 // Foto und Karte schliessen sich aus
    setHasPhoto(true); requestAnimationFrame(draw);
  }

  // Mausrad-Zoom über dem Canvas darf NICHT gleichzeitig die Seite scrollen. React-onWheel ist
  // (am Root) passiv -> preventDefault wirkt dort nicht zuverlässig; daher nativer non-passiver Listener.
  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const h = (e: WheelEvent) => { if (hasPhoto) e.preventDefault(); };
    cv.addEventListener("wheel", h, { passive: false });
    return () => cv.removeEventListener("wheel", h);
  }, [hasPhoto]);

  // --- Gesten (nur mit Foto): 1 Finger schieben, 2 Finger zoomen ---
  function toCanvas(e: React.PointerEvent) {
    const cv = canvasRef.current!; const r = cv.getBoundingClientRect(); const k = N / r.width;
    return { x: (e.clientX - r.left) * k, y: (e.clientY - r.top) * k };
  }
  function onDown(e: React.PointerEvent) {
    if (!hasPhoto) return;
    canvasRef.current!.setPointerCapture(e.pointerId);
    ptrs.current.set(e.pointerId, toCanvas(e));
  }
  function onMove(e: React.PointerEvent) {
    if (!hasPhoto || !ptrs.current.has(e.pointerId)) return;
    const prev = ptrs.current.get(e.pointerId)!; const cur = toCanvas(e); const r = xf.current;
    if (ptrs.current.size >= 2) {
      const o = [...ptrs.current.entries()].find(([k]) => k !== e.pointerId)![1];
      const pMid = { x: (prev.x + o.x) / 2, y: (prev.y + o.y) / 2 }, cMid = { x: (cur.x + o.x) / 2, y: (cur.y + o.y) / 2 };
      const pD = Math.hypot(prev.x - o.x, prev.y - o.y), cD = Math.hypot(cur.x - o.x, cur.y - o.y);
      const f = pD > 0 ? cD / pD : 1;
      r.x += cMid.x - pMid.x; r.y += cMid.y - pMid.y;
      r.x = cMid.x + (r.x - cMid.x) * f; r.y = cMid.y + (r.y - cMid.y) * f; r.w *= f; r.h *= f;
    } else {
      r.x += cur.x - prev.x; r.y += cur.y - prev.y;
    }
    ptrs.current.set(e.pointerId, cur); draw();
  }
  function onUp(e: React.PointerEvent) { ptrs.current.delete(e.pointerId); }
  function onWheel(e: React.WheelEvent) {
    if (!hasPhoto) return;
    const cv = canvasRef.current!; const rect = cv.getBoundingClientRect(); const k = N / rect.width;
    const mx = (e.clientX - rect.left) * k, my = (e.clientY - rect.top) * k; const r = xf.current;
    const f = e.deltaY < 0 ? 1.06 : 0.94;
    r.x = mx + (r.x - mx) * f; r.y = my + (r.y - my) * f; r.w *= f; r.h *= f; draw();
  }

  // WICHTIG: synchron bleiben. Ein `await` VOR navigator.share() verbraucht (v. a. iOS/Safari)
  // die transiente Nutzer-Aktivierung -> share() wird mit NotAllowedError abgelehnt. Daher das
  // Bild synchron per toDataURL erzeugen (statt async toBlob) und share() direkt in der Geste rufen.
  // Card synchron als JPEG-File erzeugen (deckendes Canvas -> JPEG viel kleiner als PNG).
  // toDataURL wirft SecurityError bei verunreinigtem Canvas -> als Fehler anzeigen. null = Fehler.
  function buildFile(): File | null {
    const cv = canvasRef.current; if (!cv) return null;
    try {
      const dataUrl = cv.toDataURL("image/jpeg", 0.92);
      const bytes = Uint8Array.from(atob(dataUrl.split(",")[1] || ""), (c) => c.charCodeAt(0));
      if (bytes.length === 0) { setShareErr(t("share.errImage")); return null; }
      return new File([bytes], `pumpfoil-${sessionId}.jpg`, { type: "image/jpeg" });
    } catch (e) {
      const err = e as { message?: string };
      setShareErr(`${t("share.errImage")}${err?.message ? " (" + err.message + ")" : ""}`);
      return null;
    }
  }

  function doShare() {
    setShareErr(null);
    const file = buildFile(); if (!file) return;
    const nav = navigator as Navigator & { canShare?: (d: unknown) => boolean };
    if (nav.canShare && nav.canShare({ files: [file] })) {
      setBusy(true);
      nav.share({ files: [file] } as ShareData)  // nur Datei (kein title) — WhatsApp-Routing
        .catch((e: { name?: string; message?: string }) => {
          if (e?.name !== "AbortError") setShareErr(`${e?.name || "Error"}: ${e?.message || String(e)}`);
        })
        .finally(() => setBusy(false));
    } else {
      doSave();
    }
  }

  // Verlässlicher Ausweg: Bild in die Galerie/Downloads speichern -> aus WhatsApp/Fotos teilen.
  // Umgeht den Web-Share-Bug mancher Ziel-Apps (WhatsApp „Teilen fehlgeschlagen").
  function doSave() {
    setShareErr(null);
    const file = buildFile(); if (!file) return;
    const url = URL.createObjectURL(file);
    const a = document.createElement("a"); a.href = url; a.download = file.name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  const toggle = (k: string) => setSel((s) => { const n = new Set(s); n.has(k) ? n.delete(k) : n.add(k); return n; });
  const seg = "flex-1 rounded-lg px-3 py-1.5 text-sm font-medium";

  return createPortal(
    <div
      className="fixed inset-0 z-[3000] flex items-center justify-center bg-black/60"
      style={{
        paddingTop: "calc(1rem + env(safe-area-inset-top))", paddingBottom: "calc(1rem + env(safe-area-inset-bottom))",
        paddingLeft: "calc(1rem + env(safe-area-inset-left))", paddingRight: "calc(1rem + env(safe-area-inset-right))",
      }}
      onClick={onClose}
    >
      <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-4 shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-3 flex items-center justify-between">
          <h3 className="font-semibold text-slate-100">{t("sd.share")}</h3>
          <button onClick={onClose} aria-label="Close" className="text-slate-400 hover:text-slate-200"><CloseIcon className="h-4 w-4" /></button>
        </div>

        <div className="relative mb-1">
          <canvas
            ref={canvasRef} width={N} height={N}
            onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp} onWheel={onWheel}
            className={`block aspect-square w-full touch-none rounded-xl bg-slate-950 ${hasPhoto ? "cursor-move" : ""}`}
          />
          {loading && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-xl bg-slate-950/50">
              <span className="h-8 w-8 animate-spin rounded-full border-2 border-slate-500 border-t-brand-400" />
            </div>
          )}
        </div>
        {hasPhoto && <div className="mb-3 text-center text-[11px] text-slate-500">{t("share.photoHint")}</div>}

        <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">{t("share.cardTitle")}</div>
        <input value={cardTitle} onChange={(e) => setCardTitle(e.target.value)} maxLength={40}
          placeholder={t("share.cardTitlePlaceholder")}
          className="mb-3 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500" />

        <label className="mb-3 flex items-center gap-2 text-sm text-slate-200">
          <input type="checkbox" checked={showTrack} onChange={(e) => setShowTrack(e.target.checked)} className="accent-brand-500" />
          {t("share.showTrack")}
        </label>

        {/* Labels weggelassen — selbsterklärend (wie iOS/Android). */}
        {showTrack && (
          <>
            <div className="mb-3 flex gap-2">
              {((hasHr ? ["cyan", "speed", "hr"] : ["cyan", "speed"]) as ("cyan" | "speed" | "hr")[]).map((c) => (
                <button key={c} onClick={() => setColor(c)} className={`${seg} ${color === c ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>
                  {t(`share.color.${c}`)}
                </button>
              ))}
            </div>
          </>
        )}

        {/* Hintergrund: ohne / Karte / Satellit / Foto. Die Karte kommt vom Server und liegt
            deckungsgleich unter dem Track; die Quellennennung steht fest im Bild (Bedingung der
            Freigabe, s. server/app/maptiles.py). */}
        <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">{t("share.background")}</div>
        <div className="mb-3 flex gap-2">
          {([["", "share.noPhoto"], ["karte", "map.street"], ["satellit", "map.satellite"]] as const).map(([k, lbl]) => (
            <button key={k}
              onClick={() => { photoRef.current = null; setHasPhoto(false); setKarte(k); }}
              className={`${seg} ${!hasPhoto && karte === k ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>
              {t(lbl)}
            </button>
          ))}
        </div>

        {/* Foto waehlen links + Lauf-Auswahl rechts. Ein zweites „Ohne" steht hier NICHT:
            das gibt es eine Zeile hoeher in der Hintergrund-Wahl, und zwei gleich beschriftete
            Knoepfe im selben Dialog sind eine Falle. */}
        <div className="mb-3 flex items-center gap-2">
          <button onClick={() => fileRef.current?.click()} className="flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700">
            <CameraIcon className="h-4 w-4" /> {hasPhoto ? t("share.changePhoto") : t("share.addPhoto")}
          </button>
          <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={pickPhoto} />
          {showTrack && segments.length >= 2 && (
            <select value={highlight} onChange={(e) => setHighlight(parseInt(e.target.value))}
              className="ml-auto rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100">
              <option value={-1}>{t("share.allRuns")}</option>
              {segments.map((sg, i) => {
                const m = sg?.distance_m ?? 0;
                const dist = m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`;
                return <option key={i} value={i}>{t("share.runLabel", { n: i + 1 })}{m ? ` · ${dist}` : ""}</option>;
              })}
            </select>
          )}
        </div>

        {/* Helligkeitsregler — derselbe fuer Foto UND Karte (Jan, 16.09.2026). Beim Foto wirkt er
            sofort und lokal, bei der Karte ueber den Server (der Schleier ist dort Teil des
            gerenderten Bildes). Sein Startwert bei der Karte ist gemessen, nicht geraten. */}
        {(hasPhoto || karte) && (
          <input type="range" min={0} max={0.85} step={0.05} value={dim}
            onChange={(e) => setDim(parseFloat(e.target.value))} className="mb-3 w-full accent-brand-500" />
        )}

        <div className="mb-3 flex gap-2">
          {(["light", "dark"] as const).map((s) => (
            <button key={s} onClick={() => setShade(s)} className={`${seg} ${shade === s ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>
              {t(s === "light" ? "theme.light" : "theme.dark")}
            </button>
          ))}
        </div>

        <div className="mb-4 flex flex-wrap gap-2">
          {avail.map((k) => (
            <button key={k} onClick={() => toggle(k)} className={`rounded-lg px-2.5 py-1 text-sm ${sel.has(k) ? "bg-brand-500/20 text-brand-300" : "bg-slate-800 text-slate-400 hover:bg-slate-700"}`}>
              {t(STAT_KEY[k])}
            </button>
          ))}
        </div>

        <div className="flex gap-2">
          <button onClick={doShare} disabled={busy} className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-brand-500 px-4 py-2.5 font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50">
            <ShareIcon className="h-5 w-5" /> {busy ? "…" : t("sd.share")}
          </button>
          <button onClick={doSave} className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-slate-800 px-4 py-2.5 font-semibold text-slate-100 hover:bg-slate-700">
            <DownloadIcon className="h-5 w-5" /> {t("share.save")}
          </button>
        </div>
        {shareErr && <p className="mt-2 break-words rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-300">{t("share.errShare")}: {shareErr}</p>}
      </div>
    </div>,
    document.body,
  );
}
