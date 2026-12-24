import { ReactNode, useRef, useState } from "react";
import { usePerfPunkte } from "../lib/perfPunkte";
import { PerfPunkteMarke } from "./PerfSessionPunkte";
import { geraeteText } from "../lib/deviceLabel";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { Card, Avatar } from "./ui";
import { ChevronIcon, ChatBubbleIcon, HeartIcon, LocationIcon, FoilIcon, CompareIcon, WatchIcon, PlayIcon, InstagramIcon, TikTokIcon, StabIcon, MastIcon, BoardIcon } from "./Icons";
import { TrackPreview } from "./TrackPreview";
import { VideoModal, ytId, videoPlatform } from "./VideoModal";
import { useCompare, toggleCompare, refKey } from "../lib/compare";
import { useT } from "../i18n";
import { classLabelKey, isClassified } from "../lib/sportClass";
import { fmtDate, fmtTime } from "../lib/time";
import { useKompakteListe, ZEILEN_RASTER } from "../lib/kompakteListe";
import { useFedInteraktion, useZustimmungPfad } from "../federation/Interaktion";   // Federation (Review A13, 01.12.2026)
function fmtSpan(start: string, end: string) {
  const s = Math.max(0, Math.round((new Date(end).getTime() - new Date(start).getTime()) / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h > 0 ? `${h}:${String(m).padStart(2, "0")} h` : `${m}:${String(s % 60).padStart(2, "0")} min`;
}

// Einheitliche Session-Listenkarte (genutzt von „Meine Sessions" und „Alle Sessions").
// Avatar + Datum (+ optionaler Name), optionale Zeit/Dauer, Spot/Sport, Beschriftung,
// frei einsetzbarer Stats-Block, rechts Like + Vorschaubild + optionaler Status.
export function SessionCard({
  sessionId, startedAt, endedAt, tz, spot, foil, sportLabel, stab, mast, board, deviceLabel, placement, caption,
  avatarName, avatarUrl, avatarUserId, name, stats, thumbUrl, photoCount = 0, youtubeUrl, videoUrl,
  likeCount0 = 0, liked0 = false, kommentare = 0, statusBadge, trackPreview, highlight = false, owned = false,
  sportClass, dataQuality, needsClassification = false, ohneFoil = false, zeitVerborgen = false, ziel,
}: {
  sessionId: number;
  // „Uhrzeit verbergen" des Besitzers (17.11.2026): nur das Datum zeigen — die Zeiten sind auf 12:00 geschoben.
  zeitVerborgen?: boolean;
  owned?: boolean;   // eigene Session? -> Merge-Angebot in Vergleichen
  startedAt: string | null;
  endedAt?: string | null;
  tz?: string | null;   // Spot-Zeitzone -> Uhrzeiten in Ortszeit
  spot?: string | null;
  foil?: string | null;   // Foil-Label (nur wenn explizit gewählt)
  // Sportart ohne Foil (sport_profil.foil === false, z. B. Kitesurfen, Tanz — Jan 26.10.2026): Foil, Stab und Mast
  // ausblenden, Uhr und Board bleiben.
  ohneFoil?: boolean;
  // Restliches Setup als fertige Labels — je Teil nur, wenn hinterlegt (sonst weglassen, nicht leer
  // anzeigen). Bewusst Strings statt Objekte: die Karte formatiert nichts, sie zeigt nur.
  // Sportart, wenn es KEIN Pumpfoilen war (die Liste "was ist neu" zeigt alle Sportarten).
  sportLabel?: string | null;
  stab?: string | null;
  mast?: string | null;
  board?: string | null;
  deviceLabel?: string | null;   // Uhr-/Geräte-Bezeichnung der Aufnahme
  placement?: string | null;     // "board" = Handy war am Brett (s. lib/deviceLabel.ts)
  caption?: string | null;
  avatarName?: string | null;
  avatarUrl?: string | null;
  avatarUserId?: number | null;   // Online-Punkt am Profilbild (lib/online.ts)
  name?: string | null;
  stats?: ReactNode;
  thumbUrl?: string | null;
  photoCount?: number;
  youtubeUrl?: string | null;   // verlinktes YouTube-Video -> Vorschau-Thumbnail mit Play
  videoUrl?: string | null;     // erstes Video jeder Plattform (IG/TikTok -> Marken-Kachel, extern)
  likeCount0?: number;
  /** Anzahl Kommentare (02.11.2026), nur angezeigt, wenn > 0 */
  kommentare?: number;
  liked0?: boolean;
  statusBadge?: ReactNode;
  trackPreview?: string | null;
  highlight?: boolean;   // zuletzt angesehene Session in der Liste hervorheben
  // Menschliche Sportart-Klassifikation (docs/sport-classification.md) — Jan: „klassifikation dann
  // auch in den session cards mit anzeigen". Die Karte rendert das Badge selbst, damit es in allen
  // Listen gleich aussieht.
  sportClass?: string | null;
  dataQuality?: string | null;
  needsClassification?: boolean;
  /** Federation: Session einer Partner-Instanz — eigener Link, kein Vergleich.
   *  Erkannt am `ziel` (heimat liefert der Server nur Admins). Likes gehen ueber /api/fed/session/<uuid>/like. */
  ziel?: string;
  heimat?: string;
}) {
  const t = useT();
  const [liked, setLiked] = useState(liked0);
  const [count, setCount] = useState(likeCount0);
  const [vid, setVid] = useState<string | null>(null);   // offenes Video-Popup
  const compareRefs = useCompare();
  const kompakt = useKompakteListe();
  const punkte = usePerfPunkte(sessionId, !!ziel);   // nur eigene Sessions haben hier einen Wert
  const inCompare = compareRefs.some((r) => refKey(r) === refKey({ sessionId, runIdx: null }));
  // Federation (Review A13 01.12.2026): Likes an Partner-Sessions nur mit Einwilligung
  const fedDarf = useFedInteraktion() !== false;
  const fedGesperrt = !!ziel?.startsWith("/federation/session/") && !fedDarf;
  const zustimmungPfad = useZustimmungPfad();
  const likeTitel = fedGesperrt ? `${t("row.like")} — ${zustimmungPfad}` : liked ? t("row.unlike") : t("row.like");
  const toggleLike = (e: React.MouseEvent) => {
    e.preventDefault(); e.stopPropagation();
    // Federation: Partner-Session -> Like ueber den Weiterleiter (liegt bei ihrer Heimat)
    const fedUuid = ziel?.startsWith("/federation/session/") ? ziel.slice("/federation/session/".length) : null;
    (fedUuid
      ? fetch(`/api/fed/session/${encodeURIComponent(fedUuid)}/like`, { method: "POST", headers: { Authorization: `Bearer ${localStorage.getItem("foil_jwt") ?? ""}` } })
          .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      : api.toggleLike(sessionId)).then((r: { liked: boolean; like_count: number }) => { setLiked(r.liked); setCount(r.like_count); }).catch(() => {});
  };
  const onCompare = (e: React.MouseEvent) => {
    e.preventDefault(); e.stopPropagation();
    toggleCompare({ sessionId, runIdx: null, owned, date: startedAt ? startedAt.slice(0, 10) : undefined });
  };
  // Long-Press (gedrückt halten) markiert die ganze Karte für den Vergleich.
  const timer = useRef<number | null>(null);
  const longPressed = useRef(false);
  const startPt = useRef<{ x: number; y: number } | null>(null);
  const cancelHold = () => { if (timer.current != null) { clearTimeout(timer.current); timer.current = null; } };
  const onPointerDown = (e: React.PointerEvent) => {
    longPressed.current = false;
    startPt.current = { x: e.clientX, y: e.clientY };
    cancelHold();
    if (ziel) return;   // Federation: Partner-Sessions lassen sich (noch) nicht vergleichen
    timer.current = window.setTimeout(() => {
      longPressed.current = true;
      toggleCompare({ sessionId, runIdx: null, owned, date: startedAt ? startedAt.slice(0, 10) : undefined });
      if (navigator.vibrate) { navigator.vibrate(30); }
    }, 450);
  };
  const onPointerMove = (e: React.PointerEvent) => {
    if (startPt.current && (Math.abs(e.clientX - startPt.current.x) > 10 || Math.abs(e.clientY - startPt.current.y) > 10)) cancelHold();
  };
  const onClickCapture = (e: React.MouseEvent) => {
    if (longPressed.current) { e.preventDefault(); e.stopPropagation(); longPressed.current = false; }
  };
  const dateStr = startedAt
    ? fmtDate(startedAt, tz, { weekday: "short", day: "2-digit", month: "short", year: "numeric" })
    : "";

  const thumbEl = thumbUrl ? (
    <div className="relative">
      <img src={thumbUrl} alt="" className="h-12 w-12 rounded-lg object-cover" />
      {photoCount > 1 && (
        <span className="absolute -right-1 -top-1 rounded-full bg-slate-900/90 px-1.5 text-[10px] text-slate-200">{photoCount}</span>
      )}
    </div>
  ) : null;
  const trackEl = trackPreview ? <TrackPreview data={trackPreview} className="h-12 w-16 text-brand-400" /> : null;
  // Verlinktes Video: erstes Video jeder Plattform (video_url), sonst Legacy-YouTube-Spiegel.
  // YouTube -> Vorschau-Thumbnail (CSP-sicherer Proxy) + Play-Badge, Klick oeffnet das Popup.
  // Instagram/TikTok (kein Embed erlaubt) -> Marken-Kachel, Klick oeffnet extern.
  // Long-Press-Compare wird jeweils unterbunden.
  const videoLink = videoUrl ?? youtubeUrl ?? null;
  const plat = videoPlatform(videoLink);
  const vidId = plat === "youtube" ? ytId(videoLink) : "";
  let videoEl: ReactNode = null;
  if (vidId) {
    videoEl = (
      <button
        type="button"
        title={t("row.playVideo")}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); setVid(videoLink!); }}
        className="relative block h-12 w-16 overflow-hidden rounded-lg"
      >
        <img src={`/api/public/video-thumb/${vidId}`} alt="" className="h-12 w-16 object-cover" />
        <span className="absolute inset-0 flex items-center justify-center">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-black/60">
            <PlayIcon className="h-3.5 w-3.5 text-white" />
          </span>
        </span>
      </button>
    );
  } else if (plat === "instagram" || plat === "tiktok") {
    const isIg = plat === "instagram";
    videoEl = (
      <a
        href={videoLink!}
        target="_blank"
        rel="noopener noreferrer"
        title={t("row.playVideo")}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
        className={`relative flex h-12 w-16 items-center justify-center rounded-lg text-white ${
          isIg ? "bg-gradient-to-br from-[#feda75] via-[#d62976] to-[#4f5bd5]" : "bg-black"
        }`}
      >
        {isIg ? <InstagramIcon className="h-6 w-6" /> : <TikTokIcon className="h-6 w-6" />}
      </a>
    );
  }

  // EINE ZEILE je Session (Umschalter ueber den Listen, lib/kompakteListe.ts; Feedback #156). Datum,
  // Uhrzeit, Name, Spot, die Kennzahlen und das Herz — ohne Bilder, Setup und Geraet. Die Kennzahlen
  // (`stats`) kommen unveraendert von der Liste und werden hier nur auf eine Zeile gezwungen; auf dem
  // Handy darf die Zeile umbrechen, statt Zahlen abzuschneiden. Long-Press = Vergleich wie bei der Kachel.
  if (kompakt) {
    const kurzDatum = startedAt ? fmtDate(startedAt, tz, { weekday: "short", day: "2-digit", month: "short", year: "2-digit" }) : "";
    const aktionen = (
      <span className="flex shrink-0 items-center gap-2">
        {statusBadge}
        <PerfPunkteMarke punkte={punkte} />
        {(
        <button
          onClick={toggleLike}
          disabled={fedGesperrt}
          title={likeTitel}
          className={`flex shrink-0 items-center gap-1 disabled:opacity-50 ${liked ? "text-rose-400" : "text-slate-400 hover:text-slate-200"}`}
        >
          <HeartIcon className="h-4 w-4" filled={liked} />{count > 0 && <span className="text-xs tabular-nums">{count}</span>}
        </button>
        )}
        {kommentare > 0 && <span className="flex items-center gap-1 text-slate-400" title={t("comments.title")}><ChatBubbleIcon className="h-4 w-4" /><span className="text-xs tabular-nums">{kommentare}</span></span>}
        <ChevronIcon className="h-4 w-4 shrink-0 text-slate-400" />
      </span>
    );
    return (
      <Link
        to={ziel ?? `/sessions/${sessionId}`}
        id={highlight ? "session-highlight" : undefined}
        className="block select-none scroll-mt-24"
        style={{ WebkitTouchCallout: "none" }}
        draggable={false}
        onContextMenu={(e) => e.preventDefault()}
        onPointerDown={onPointerDown}
        onPointerUp={cancelHold}
        onPointerLeave={cancelHold}
        onPointerCancel={cancelHold}
        onPointerMove={onPointerMove}
        onClickCapture={onClickCapture}
      >
        <div className={`rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-1.5 text-sm transition-colors hover:border-slate-700 hover:bg-slate-900 ${
          inCompare ? "ring-2 ring-brand-500" : highlight ? "ring-2 ring-brand-400" : ""}`}>
          {/* HANDY: hoechstens ZWEI Zeilen (Jan, 30.09.2026) — oben Datum/Zeit/Name/Spot, unten
              Kennzahlen + Herz; was nicht passt, wird abgeschnitten statt umzubrechen. */}
          <div className="sm:hidden">
            <div className="flex items-center gap-2 overflow-hidden whitespace-nowrap">
              <Avatar name={avatarName ?? name} url={avatarUrl} userId={avatarUserId} size={20} />
              <span className="shrink-0 font-semibold tabular-nums">{kurzDatum}</span>
              {startedAt && !zeitVerborgen && <span className="shrink-0 tabular-nums text-slate-400">{fmtTime(startedAt, tz)}</span>}
              {/* Name vor Spot: der Name bekommt bis zu 40 % der Breite, gekuerzt wird zuerst der Spot. */}
              {name && <span className="pf-name min-w-0 max-w-[40%] shrink-0 truncate text-brand-600 dark:text-brand-300">{name}</span>}
              {spot && <span className="inline-flex min-w-0 shrink items-center gap-1 text-slate-300"><LocationIcon className="h-3.5 w-3.5 shrink-0" /><span className="truncate">{spot}</span></span>}
            </div>
            <div className="mt-0.5 flex items-center gap-2">
              <div className="min-w-0 flex-1 overflow-hidden whitespace-nowrap [&>div]:mt-0 [&>div]:flex-nowrap [&>div]:gap-x-3">
                {sportLabel && <span className="mr-2 rounded bg-amber-500/15 px-1.5 py-0.5 text-xs text-amber-700 dark:text-amber-300">{sportLabel}</span>}
                {stats}
              </div>
              {aktionen}
            </div>
          </div>
          {/* AB sm: ein Raster, dieselben Spalten in jeder Zeile (ZEILEN_RASTER). */}
          <div className={`hidden ${ZEILEN_RASTER}`}>
            <Avatar name={avatarName ?? name} url={avatarUrl} userId={avatarUserId} size={22} />
            <span className="truncate font-semibold tabular-nums">{kurzDatum}</span>
            <span className="truncate tabular-nums text-slate-400">{startedAt && !zeitVerborgen ? fmtTime(startedAt, tz) : ""}</span>
            <span className="pf-name truncate text-brand-600 dark:text-brand-300">{name ?? ""}</span>
            <span className="flex min-w-0 items-center gap-1 text-slate-300">
              {spot && <><LocationIcon className="h-3.5 w-3.5 shrink-0" /><span className="truncate">{spot}</span></>}
            </span>
            <div className="flex min-w-0 items-center gap-2 overflow-hidden whitespace-nowrap [&>div]:mt-0 [&>div]:flex-nowrap [&>div]:gap-x-3">
              {sportLabel && <span className="shrink-0 rounded bg-amber-500/15 px-1.5 py-0.5 text-xs text-amber-700 dark:text-amber-300">{sportLabel}</span>}
              {stats}
            </div>
            <span className="flex justify-end">{aktionen}</span>
          </div>
        </div>
      </Link>
    );
  }

  const klasseBadge = needsClassification ? (
    <span className="rounded-lg bg-amber-500/15 px-2 py-0.5 text-sm text-amber-800 dark:text-amber-200">
      {t("cls.needsBadge")}
    </span>
  ) : isClassified({ sport_class: sportClass, data_quality: dataQuality })
      // Sportart steht schon als gelbes Label neben der Zeit (Feedback Fahrer A, 26.10.2026) — grau nur (Fall 2026-10-26-t)
      // noch Datenqualitaet, sonst stuende dieselbe Sportart zweimal auf der Karte.
      && !(sportLabel && (dataQuality ?? "ok") === "ok") ? (
    <span className="rounded-lg bg-slate-500/15 px-2 py-0.5 text-sm text-slate-300">
      {t(classLabelKey({ sport_class: sportClass, data_quality: dataQuality }))}
    </span>
  ) : null;

  return (
    <>
    <Link
      to={ziel ?? `/sessions/${sessionId}`}
      id={highlight ? "session-highlight" : undefined}
      className="block select-none scroll-mt-24"
      style={{ WebkitTouchCallout: "none" }}
      draggable={false}
      onContextMenu={(e) => e.preventDefault()}
      onPointerDown={onPointerDown}
      onPointerUp={cancelHold}
      onPointerLeave={cancelHold}
      onPointerCancel={cancelHold}
      onPointerMove={onPointerMove}
      onClickCapture={onClickCapture}
    >
      <Card className={`flex flex-col gap-2 p-4 transition-colors hover:border-slate-700 hover:bg-slate-900 ${inCompare ? "ring-2 ring-brand-500" : highlight ? "ring-2 ring-brand-400 ring-offset-2 ring-offset-slate-950" : ""}`}>
        {/* Status in eine EIGENE Zeile darueber (Jan, 15.09.2026). Vorher stand er rechts neben
            dem Inhalt, in einer `shrink-0`-Spalte: die gab nie Platz ab, und weil die
            Inhaltsspalte `min-w-0` traegt, schrumpfte immer sie. Auf dem Handy quetschte das den
            Text bis auf Wortbreite — Datum und alle Setup-Abzeichen brachen einzeln um. Auf
            Englisch fiel es kaum auf, auf DEUTSCH zerlegte es die Karte: „wird verarbeitet" ist
            gut doppelt so breit wie „processing". */}
        {/* Sportart-Abzeichen auf dem Handy ebenfalls hier oben (Jan, 15.10.2026: „Andere
            Sportart" in der rechten Spalte quetschte den Titel „Tanzen Langsamer Walzer, Jive" bis
            auf Wortbreite — derselbe Fehler wie beim Status oben). Ab `sm` bleibt es rechts. */}
        {(statusBadge || klasseBadge) && (
          <div className="flex flex-wrap items-center gap-2">
            {statusBadge}
            {klasseBadge && <span className="sm:hidden">{klasseBadge}</span>}
          </div>
        )}
        <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 gap-3">
          <div className="flex shrink-0 flex-col items-center gap-1.5">
            <Avatar name={avatarName ?? name} url={avatarUrl} userId={avatarUserId} size={44} />
            {(
            <button
              onClick={toggleLike}
              disabled={fedGesperrt}
              title={likeTitel}
              className={`flex items-center gap-1 text-sm disabled:opacity-50 ${liked ? "text-rose-400" : "text-slate-400 hover:text-slate-200"}`}
            >
              <HeartIcon className="h-4 w-4" filled={liked} />{count > 0 && <span className="text-xs tabular-nums">{count}</span>}
            </button>
            )}
            {kommentare > 0 && <span className="flex items-center gap-1 text-slate-400" title={t("comments.title")}><ChatBubbleIcon className="h-4 w-4" /><span className="text-xs tabular-nums">{kommentare}</span></span>}
            {/* Mobil: Thumbnail + Video + Track linksbündig unter dem Profilbild */}
            {(thumbEl || videoEl || trackEl) && (
              <div className="mt-1 flex flex-col items-center gap-1.5 sm:hidden">
                {thumbEl}
                {videoEl}
                {trackEl}
              </div>
            )}
          </div>
          <div className="min-w-0">
            <div className="font-semibold">
              {dateStr}
              {name && <span className="pf-name text-brand-600 dark:text-brand-300"> · {name}</span>}
              {caption && <span className="text-slate-100"> · {caption}</span>}
            </div>
            <div className="text-sm text-slate-300">
              {startedAt && !zeitVerborgen && fmtTime(startedAt, tz)}
              {startedAt && endedAt && !zeitVerborgen && <>{` ${t("sessions.timeTo")} `}{fmtTime(endedAt, tz)}</>}
              {startedAt && !zeitVerborgen && t("sessions.oclock") && ` ${t("sessions.oclock")}`}
              {startedAt && endedAt && <span className="text-slate-400">{zeitVerborgen ? "" : " · "}{fmtSpan(startedAt, endedAt)}</span>}
              {sportLabel && <span className="ml-2 inline-flex items-center rounded bg-amber-500/15 px-1.5 py-0.5 text-xs text-amber-700 dark:text-amber-300">{sportLabel}</span>}
              {spot && <span className="ml-2 inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-300"><LocationIcon className="h-3.5 w-3.5" /> {spot}</span>}
              {foil && !ohneFoil && <span className="ml-2 inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-300"><FoilIcon className="h-3.5 w-3.5" /> {foil}</span>}
              {stab && !ohneFoil && <span className="ml-2 inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-300"><StabIcon className="h-3.5 w-3.5" /> {stab}</span>}
              {mast && !ohneFoil && <span className="ml-2 inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-300"><MastIcon className="h-3.5 w-3.5" /> {mast}</span>}
              {board && (
                // Sonderbehandlung fuer das Skateboard: Pumpen auf dem Skateboard ist kein
                // Tippfehler, sondern Trockentraining — das darf in Marken-Cyan auffallen.
                // Bewusst beide Farbmodi (Nicht-Slate braucht das), Vergleich ohne Gross-/Kleinschreibung.
                <span className={`ml-2 inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs ${
                  /skateboard/i.test(board)
                    ? "bg-brand-500/20 font-semibold text-brand-700 dark:text-brand-300"
                    : "bg-slate-800 text-slate-300"}`}>
                  <BoardIcon className="h-3.5 w-3.5" /> {board}
                </span>
              )}
              {deviceLabel && (
                // Sonderbehandlung wie beim Skateboard: "Handy am Brett" ist der Sonderfall,
                // den man auf den ersten Blick sehen soll, nicht erst beim genauen Lesen.
                <span className={`ml-2 inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs ${
                  placement === "board"
                    ? "bg-brand-500/20 font-semibold text-brand-700 dark:text-brand-300"
                    : "bg-slate-800 text-slate-300"}`}>
                  <WatchIcon className="h-3.5 w-3.5" /> {geraeteText(deviceLabel, placement, t)}
                </span>
              )}
            </div>
            {/* VERGLEICHEN HINTER DIE KENNZAHLEN (Jan, 24.09.2026): „in den session-kacheln
                haben wir dieses icon zum markieren das bei vielen das einzige ist was die
                kacheln hoeher macht als noetig, lass uns das mal woanders positionieren, z.B.
                hinter der anzahl laeufe und km anzeige, und dann kann da auch ein label dran."

                Vorher sass es unter dem Profilbild, als dritte Zeile einer Spalte, die sonst nur
                Bild und Herz trug — bei jeder Kachel ohne Foto und ohne Spur war ALLEIN dieser
                Knopf dafuer verantwortlich, dass die Karte hoeher wurde als ihr Inhalt.

                Hier steht Platz zur Verfuegung, der ohnehin gebraucht wird, und es passt eine
                Beschriftung dazu — ein Balkensymbol allein hat niemandem gesagt, was es tut. */}
            <div className="flex flex-wrap items-center gap-x-4">
              {stats}
              <PerfPunkteMarke punkte={punkte} className="mt-2" />
              {!ziel && <button
                onClick={onCompare}
                title={inCompare ? t("compare.remove") : t("compare.add")}
                className={`mt-2 inline-flex items-center gap-1.5 text-sm ${inCompare ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-200"}`}
              >
                <CompareIcon className="h-4 w-4" />
                {t("compare.short")}
              </button>}
            </div>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          {/* Desktop: Thumbnail + Video + Track rechts */}
          <div className="hidden items-center gap-3 sm:flex">
            {thumbEl}
            {videoEl}
            {trackEl}
          </div>
          {klasseBadge && <span className="hidden sm:inline-flex">{klasseBadge}</span>}
          <ChevronIcon className="h-5 w-5 text-slate-400" />
        </div>
        </div>
      </Card>
    </Link>
    {vid && <VideoModal url={vid} onClose={() => setVid(null)} />}
    </>
  );
}
