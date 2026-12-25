import { SessionTempo } from "../components/SessionTempo";
import { PerfSessionPunkte } from "../components/PerfSessionPunkte";
import { SessionBewertungKachel } from "../components/SessionBewertung";
import { glatteSpur } from "../lib/spurGlatt";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import { LaufKuerzen } from "../components/LaufKuerzen";
import { createPortal } from "react-dom";
import { KorrekturUmschalter, LAUF_HOVER, LaufLegende, LaufPhasenZeilen, PhasenKopf } from "../components/TechnikTabelle";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { geraeteText } from "../lib/deviceLabel";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import L from "leaflet";
import { basiskarten, kartenTexte } from "../lib/mapTiles";
import { api, BoardAttitude as Lage, SessionSummary, SessionSocial as SocialData } from "../lib/api";
import { fmtDate, fmtTime } from "../lib/time";
import { laufUhrzeitMs, pauseVersatzMs, wanduhrMs } from "../lib/clock";
import { Card, Stat, Spinner, ErrorBox, Avatar, InfoDialog, InfoKnopf, SELECT_SCHRUMPFT } from "../components/ui";
import { Chat } from "../components/Chat";
import { HeartIcon, CameraIcon, VideoIcon, PlayIcon, LocationIcon, EditIcon, StarIcon, CloseIcon, KeyboardIcon, WifiOffIcon, EyeIcon, EyeOffIcon, CompareIcon, ChatBubbleIcon, ShareIcon, WatchIcon, ScissorsIcon, LinkIcon, CheckIcon, InstagramIcon, TikTokIcon, DownloadIcon } from "../components/Icons";
import { Lightbox } from "../components/Lightbox";
import { ShareDialog } from "../components/ShareDialog";
import { useCloseOnBack } from "../lib/useCloseOnBack";
import { FoilSelect } from "../components/FoilSelect";
import { FoilIcon, FoilOffIcon } from "../components/Icons";
import { DATA_QUALITY, SPORTS, classLabelKey, isClassified, sortiereSports } from "../lib/sportClass";
import { invalidateSessionListCache, ProcessingNote, updateCachedSession } from "./Sessions";
import { FoilPowerStat } from "../components/FoilPower";
import { SessionUploadCard } from "../components/UploadProgressCard";
import { openChatOverlay } from "../components/DmWidget";
import { computeFoilPowerAtSpeed, DEFAULT_RIDER, riderWeightFor, calculateAR, calculateCLmax, calculateStallSpeed, calculateOptimalSpeed } from "../lib/foilPhysics";
import { rampColor, hrColor, hrRange as hrRangeOf, speedColor, optimalColor, OPTIMAL_SPAN } from "../lib/trackColors";
import BoardAttitude from "../components/BoardAttitude";
import { carveColor } from "../lib/turns";
import { setPumpUnit, usePumpFmt } from "../lib/pumpRate";
import type { CarveData } from "../lib/api";
import { useCompare, toggleCompare, refKey, setCompare, type CompareRef } from "../lib/compare";
import { sessionQuelle, type SessionQuelle } from "../lib/sessionQuelle";
import { Heimat } from "../federation/Heimat";
import { setLastSession, getLastSessionsSearch } from "../lib/lastSession";
import { abschnitt } from "../lib/kurve";
import { useT } from "../i18n";
import { TransferPicker } from "../components/TransferPicker";
import { CompareHrStrips } from "../components/CompareHrStrips";
import { istAufstieg, laufNr, zeitfolge } from "../lib/laufArt";
import { TanzAbschnitte } from "../components/TanzAbschnitte";
import { ZeitSkizze } from "../components/ZeitSkizze";
import { ErsatzbildAllein, ErsatzbildUeberKarte, useErsatzbild } from "../federation/FedErsatzbild";
import { useNennung, useNennungText } from "../federation/FedNennung";
import { PlattformIcon, PlattformZeile } from "../federation/Plattform";

// Wake thief: Farbe der Wellenstuecke auf der Karte und im Kasten (20.10.2026).
const WELLE_FARBE = "#e879f9";
// Surffoil (Welle, 28.11.2026): Farbmodus „Welle / Pumpen" und Kurven-Marker (server/app/welle_ozean.py)
const PUMP_RAUS_FARBE = "#f59e0b";
const WELLEN_KURVE_FARBE: Record<string, string> = { bottom: "#a855f7", cutback: "#f43f5e", kurve: "#94a3b8" };

function fmtMMSS(s: number | null | undefined) {
  if (s == null) return "–";
  const total = Math.round(s);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const ss = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  // Sekunden immer; Stunden nur falls nötig.
  return h > 0 ? `${h}:${pad(m)}:${pad(ss)}` : `${m}:${pad(ss)}`;
}
function fmtM(m: number | null | undefined) {
  return m == null ? "–" : `${Math.round(m)}`;
}
function fmtSpan(start: string, end: string) {
  const s = Math.max(0, Math.round((new Date(end).getTime() - new Date(start).getTime()) / 1000));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)} h` : `${m}:${pad(s % 60)} min`;
}
function kmh(mps: number | null | undefined) {
  return mps == null ? "–" : `${(mps * 3.6).toFixed(1)}`;
}

import { ladeSessionView, merkeSessionView, type ColorMode } from "../lib/sessionViewPrefs";
import { maxVon, minMax } from "../lib/minmax";
import { kennzahl } from "../lib/teamKennzahlen";
import { useFt } from "../federation/i18n";
import { useFedEvents } from "../federation/fed";

// YouTube-Video-ID aus einer URL ziehen (watch?v=, youtu.be/, shorts/, embed/).
function ytId(url: string | null | undefined): string {
  if (!url) return "";
  try {
    const u = new URL(url);
    if (u.hostname.includes("youtu.be")) return u.pathname.slice(1).split("/")[0];
    if (u.pathname.startsWith("/shorts/")) return u.pathname.split("/")[2] || "";
    if (u.pathname.startsWith("/embed/")) return u.pathname.split("/")[2] || "";
    return u.searchParams.get("v") || "";
  } catch {
    return "";
  }
}

// Plattform eines Video-Links. YouTube wird eingebettet (youtube-nocookie, CSP-konform);
// Instagram/TikTok NICHT (bräuchten Dritt-Skripte) -> Link-Kachel, öffnet in neuem Tab.
type VideoPlatform = "youtube" | "instagram" | "tiktok" | null;
function videoPlatform(url: string | null | undefined): VideoPlatform {
  if (!url) return null;
  try {
    const h = new URL(url).hostname.toLowerCase();
    if (h.includes("youtube") || h.includes("youtu.be")) return "youtube";
    if (h.includes("instagram")) return "instagram";
    if (h.includes("tiktok")) return "tiktok";
  } catch { /* ignore */ }
  return null;
}

/** Liste der Liker (Name -> Profil) unter dem Herz der eigenen Session. Laedt erst beim Oeffnen. */
function LikerListe({ sessionId, anzahl, onClose }: { sessionId: number; anzahl: number; onClose: () => void }) {
  const t = useT();
  const ref = useRef<HTMLDivElement>(null);
  const [liste, setListe] = useState<{ user_id: number; name: string | null; avatar_url: string | null }[] | null>(null);
  useEffect(() => { api.sessionLikers(sessionId).then(setListe).catch(() => setListe([])); }, [sessionId, anzahl]);
  useEffect(() => {
    const weg = (e: MouseEvent) => { if (!ref.current?.parentElement?.contains(e.target as Node)) onClose(); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("mousedown", weg);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", weg); document.removeEventListener("keydown", esc); };
  }, [onClose]);
  return (
    <div ref={ref} className="absolute left-0 top-full z-20 mt-1 max-h-64 w-56 overflow-y-auto rounded-xl border border-slate-700 bg-white p-1 shadow-lg dark:bg-slate-900">
      {!liste ? <p className="p-2 text-xs text-slate-400">{t("common.loading")}</p>
        : liste.length === 0 ? <p className="p-2 text-xs text-slate-400">—</p>
        : liste.map((l) => (
          <Link key={l.user_id} to={`/foiler/${l.user_id}`} className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-800">
            <Avatar name={l.name ?? "—"} url={l.avatar_url} size={24} />
            <span className="pf-name truncate text-sm text-slate-200">{l.name ?? "—"}</span>
          </Link>
        ))}
    </div>
  );
}

/** Kommentare unter einer Session (Jan, 02.11.2026; Regeln in server/app/kommentare.py): alle Angemeldeten duerfen
 * kommentieren, der Inhaber kann es im Profil abschalten und fremde Kommentare loeschen. Unter 13 (social_allowed)
 * gar nicht. Abgeschaltet sieht nur der Inhaber einen Hinweis, wo er es wieder einschaltet. */
function SessionKommentare({ session, owned, quelle }: { session: SessionSummary; owned: boolean; quelle: SessionQuelle }) {
  const t = useT();
  const [sozial, setSozial] = useState<boolean | null>(null);
  useEffect(() => { api.getProfile().then((p) => setSozial(p.social_allowed !== false)).catch(() => setSozial(false)); }, []);
  // Link mit #kommentare (Push, „Neu bei deinen Sessions"): erst springen, wenn der Abschnitt steht — die Seite
  // darueber (Karte, Diagramme) baut sich noch auf, deshalb kurz nachziehen.
  useEffect(() => {
    if (!sozial || window.location.hash !== "#kommentare") return;
    const hin = () => document.getElementById("kommentare")?.scrollIntoView({ block: "start" });
    const ts = [100, 800, 2000].map((ms) => window.setTimeout(hin, ms));
    const stopp = () => ts.forEach(clearTimeout);            // wer selbst scrollt, wird nicht mehr zurueckgerissen
    window.addEventListener("wheel", stopp, { once: true, passive: true });
    window.addEventListener("touchstart", stopp, { once: true, passive: true });
    return () => { stopp(); window.removeEventListener("wheel", stopp); window.removeEventListener("touchstart", stopp); };
  }, [sozial]);
  if (!sozial) return null;
  if (session.comments_off) {
    if (!owned) return null;
    return (
      <p id="kommentare" className="mt-8 text-sm text-slate-400">
        {t("comments.offOwner")}{" "}
        <Link to="/einstellungen?tab=privat" className="text-brand-700 underline hover:no-underline dark:text-brand-300">{t("comments.offLink")}</Link>
      </p>
    );
  }
  return (
    <Card id="kommentare" className="mt-8 scroll-mt-20 p-4">
      <h3 className="mb-3 flex items-center gap-2 font-semibold">
        <ChatBubbleIcon className="h-5 w-5 text-brand-400" /> {t("comments.title")}
      </h3>
      {/* Partner-Session: Kommentare netzweit synchronisiert, lokal im Raum fed:<uuid> (sozial_netz.py) */}
      <Chat scope={quelle.kommentarRaum(session)} kommentare inhaber={owned} />
    </Card>
  );
}

function SocialBar({ quelle, session, sessionId, owned, isPublic = false, ownerName, ownerAvatar, analysis, selectedRun = null, kommentare = null }: {
  quelle: SessionQuelle; session: SessionSummary;
  sessionId: number; owned: boolean; isPublic?: boolean;
  /** Anzahl der Kommentare; null = abgeschaltet bzw. nicht anzeigen */
  kommentare?: number | null;
  ownerName: string | null; ownerAvatar: string | null;
  analysis: any;
  selectedRun?: number | null;   // gerade ausgewählter Lauf -> im Teilen-Dialog vorausgewählt
}) {
  const t = useT();
  const [s, setS] = useState<SocialData | null>(null);
  const [busy, setBusy] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [likerOffen, setLikerOffen] = useState(false);
  const schliesseLiker = useCallback(() => setLikerOffen(false), []);
  const [lb, setLb] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [ytOpen, setYtOpen] = useState(false);
  const [yt, setYt] = useState("");
  const [metaErr, setMetaErr] = useState<string | null>(null);
  const [dlBusy, setDlBusy] = useState<"gpx" | "fit" | "zip" | "original" | null>(null);
  const [dlErr, setDlErr] = useState<string | null>(null);
  // Export-Formate in einem kleinen Menue hinter EINEM Knopf (Jan, 04.10.2026: „viel zu viel Platz
  // fuer etwas, was nur selten benoetigt wird"). Schliesst bei Klick daneben und mit Escape.
  const [dlOffen, setDlOffen] = useState(false);
  const dlRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!dlOffen) return;
    const zu = (e: MouseEvent | TouchEvent) => { if (dlRef.current && !dlRef.current.contains(e.target as Node)) setDlOffen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setDlOffen(false); };
    document.addEventListener("mousedown", zu); document.addEventListener("touchstart", zu);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", zu); document.removeEventListener("touchstart", zu); document.removeEventListener("keydown", esc); };
  }, [dlOffen]);
  // Session als Datei laden. Der Endpunkt braucht den Token, also fetch + Blob statt Link
  // (siehe api.sessionExport); den Dateinamen gibt der Server vor.
  const exportieren = async (kind: "gpx" | "fit" | "zip" | "original") => {
    setDlBusy(kind); setDlErr(null);
    try {
      const { blob, name } = await api.sessionExport(sessionId, kind);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = name;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setDlErr(t("sd.exportFail"));
    } finally {
      setDlBusy(null);
    }
  };
  const [video, setVideo] = useState<string | null>(null);  // YouTube-ID im iframe-Popup (null = zu)
  useCloseOnBack(video != null, () => setVideo(null));
  // Öffentlicher Teilen-Link (nur Besitzer): Popup mit Erklärung + Link + Kopieren/Deaktivieren.
  const [linkOpen, setLinkOpen] = useState(false);
  const [shareUrl, setShareUrl] = useState<string | null>(null);
  const [shareBis, setShareBis] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  useCloseOnBack(linkOpen, () => setLinkOpen(false));
  const openShareLink = async () => {
    setLinkOpen(true); setCopied(false);
    if (!shareUrl) {
      try {
        const r = await api.createShareLink(sessionId);
        setShareUrl(window.location.origin + r.path); setShareBis(r.gueltig_bis);
      }
      catch { setMetaErr(t("profile.error")); }
    }
  };
  const revoke = async () => {
    if (!confirm(t("share.revokeConfirm"))) return;
    try { await api.revokeShareLink(sessionId); } catch {}
    setShareUrl(null); setLinkOpen(false);
  };
  const copyLink = async () => {
    if (!shareUrl) return;
    try { await navigator.clipboard.writeText(shareUrl); setCopied(true); setTimeout(() => setCopied(false), 2000); }
    catch {}
  };

  useEffect(() => {
    // Öffentlicher Link: keine authentifizierte Abfrage — nur die Medien read-only (die Quelle weiss das).
    quelle.sozial(session).then(setS).catch(() => {});
  }, [quelle]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!s) return null;

  const videos = s.videos ?? [];
  const saveVideo = () => {
    if (!yt.trim()) return;
    setMetaErr(null);
    api.addSessionVideo(sessionId, yt.trim())
      .then((v) => {
        setS((p) => (p && !(p.videos ?? []).some((x) => x.id === v.id)
          ? { ...p, videos: [...(p.videos ?? []), v] } : p));
        setYt(""); setYtOpen(false);
      })
      .catch((e) => setMetaErr(String(e).includes("YouTube") ? t("meta.errYoutube") : t("profile.error")));
  };
  const removeVideo = (videoId: number) => {
    if (!confirm(t("sd.removeVideoConfirm"))) return;
    api.deleteSessionVideo(sessionId, videoId)
      .then(() => setS((p) => (p ? { ...p, videos: (p.videos ?? []).filter((x) => x.id !== videoId) } : p)))
      .catch(() => setMetaErr(t("profile.error")));
  };

  const like = () =>
    quelle.like().then((r) => setS((p) => (p ? { ...p, liked: r.liked, like_count: r.like_count } : p))).catch(() => {});
  const onPick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setBusy(true);
    api
      .uploadSessionPhoto(sessionId, f)
      .then((ph) => setS((p) => (p ? { ...p, photos: [...p.photos, ph] } : p)))
      .catch((err) => alert(t("profile.uploadFail") + err))
      .finally(() => {
        setBusy(false);
        if (fileRef.current) fileRef.current.value = "";
      });
  };
  const del = (pid: number) => {
    if (!confirm(t("sd.photoDeleteConfirm"))) return;
    api
      .deleteSessionPhoto(sessionId, pid)
      .then(() => setS((p) => (p ? { ...p, photos: p.photos.filter((x) => x.id !== pid) } : p)))
      .catch(() => {});
  };

  return (
    <div className="space-y-2">
      {/* Gesperrte Medien (gemeldet bzw. vom Admin gesperrt): Hinweis statt stillem Verschwinden — Jan, 12.11.2026 */}
      {!!s.blocked_media && <p className="text-sm text-slate-400">{t("sd.blockedMedia", { n: s.blocked_media })}</p>}
      {/* Angehängte Medien (Fotos + ggf. Videos) */}
      {(s.photos.length > 0 || videos.length > 0) && (
        <div className="flex flex-wrap items-center gap-2">
          {s.photos.map((ph, idx) => (
            <div key={ph.id} className="relative">
              <button onClick={() => setLb(idx)} className="block">
                <img src={ph.thumb_url || ph.url} alt="" className="h-20 w-auto rounded-lg object-cover" />
              </button>
              {owned && (
                <button
                  onClick={() => del(ph.id)}
                  className="absolute right-1 top-1 rounded-full bg-black/60 px-1.5 text-xs leading-5 text-white hover:bg-black/80"
                >
                  ×
                </button>
              )}
            </div>
          ))}
          {videos.map((v) => {
            const plat = videoPlatform(v.youtube_url);
            const vid = plat === "youtube" ? ytId(v.youtube_url) : "";
            if (plat === "youtube" && !vid) return null;
            // YouTube: Thumbnail + Inline-Player. Instagram/TikTok: branded Kachel, öffnet extern.
            const inner = plat === "youtube" ? (
              <button onClick={() => setVideo(vid)} className="block">
                <img src={`/api/public/video-thumb/${vid}`} alt="" className="h-20 w-auto rounded-lg object-cover" />
                <span className="absolute inset-0 flex items-center justify-center">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-black/55 text-white"><PlayIcon className="h-4 w-4" /></span>
                </span>
              </button>
            ) : (
              <a href={v.youtube_url} target="_blank" rel="noopener noreferrer"
                 className={`flex h-20 w-28 flex-col items-center justify-center gap-1 rounded-lg text-white ${plat === "instagram" ? "bg-gradient-to-br from-[#833ab4] via-[#e1306c] to-[#f77737]" : "bg-black"}`}>
                {plat === "instagram" ? <InstagramIcon className="h-6 w-6" /> : <TikTokIcon className="h-6 w-6" />}
                <span className="text-[10px] font-medium">{plat === "instagram" ? "Instagram" : "TikTok"}</span>
              </a>
            );
            return (
              <div key={v.id} className="relative">
                {inner}
                {owned && (
                  <button
                    onClick={() => removeVideo(v.id)}
                    aria-label={t("sd.removeVideo")}
                    className="absolute right-1 top-1 rounded-full bg-black/60 px-1.5 text-xs leading-5 text-white hover:bg-black/80"
                  >
                    ×
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
      {/* Aktionszeile — im öffentlichen Link komplett aus (nur Medien read-only oben bleiben). */}
      {!isPublic && (<>
      <div className="flex flex-wrap items-center gap-2">
        {/* Eigene Session: das Herz zeigt, wer geliked hat, statt sich selbst zu liken (Jan, 10.12.2026 —
            vorher eigener „Who?"-Knopf, zu versteckt). Fremde Sessions: Herz = liken, nur die Zahl. */}
        <div className="relative">
          <button
            onClick={owned ? () => s.like_count > 0 && setLikerOffen((o) => !o) : like}
            aria-expanded={owned ? likerOffen : undefined}
            title={owned ? t("sd.whoLiked") : undefined}
            className={`flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm ${s.liked ? "bg-rose-500/20 text-rose-600" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}${owned && s.like_count === 0 ? " cursor-default" : ""}`}
          >
            <HeartIcon className={`h-4 w-4 ${s.liked ? "" : "text-rose-500"}`} filled={s.liked} /> <span className="tabular-nums">{s.like_count}</span> <span className="text-xs">{t("sd.likes")}</span>
          </button>
          {owned && likerOffen && <LikerListe sessionId={sessionId} anzahl={s.like_count} onClose={schliesseLiker} />}
        </div>
        {/* Kommentare: Zahl mit Sprung zum Abschnitt unten (02.11.2026). */}
        {kommentare != null && (
          <button
            onClick={() => document.getElementById("kommentare")?.scrollIntoView({ behavior: "smooth", block: "start" })}
            className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700"
          >
            <ChatBubbleIcon className="h-4 w-4 text-brand-400" /> <span className="tabular-nums">{kommentare}</span> <span className="text-xs">{t("comments.title")}</span>
          </button>
        )}
        {owned && (
          <button
            onClick={() => setShareOpen(true)}
            className="flex items-center gap-1 rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400"
          >
            <ShareIcon className="h-4 w-4" /> {t("sd.share")}
          </button>
        )}
        {owned && (
          <button
            onClick={openShareLink}
            aria-label={t("share.linkBtn")}
            title={t("share.linkBtn")}
            className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700"
          >
            <LinkIcon className="h-4 w-4 text-brand-400" /> Link
          </button>
        )}
        {owned && shareOpen && <ShareDialog sessionId={sessionId} analysis={analysis} defaultPhoto={s.photos[0]?.url ?? null} initialHighlight={selectedRun} onClose={() => setShareOpen(false)} />}
        {owned && (
          <>
            <button
              onClick={() => fileRef.current?.click()}
              disabled={busy}
              className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700 disabled:opacity-50"
            >
              <CameraIcon className="h-4 w-4 text-brand-400" /> {busy ? t("common.loading") : t("sd.addPhoto")}
            </button>
            <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={onPick} />
            <button
              onClick={() => { setYt(""); setMetaErr(null); setYtOpen((o) => !o); }}
              className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700"
            >
              <VideoIcon className="h-4 w-4 text-brand-400" /> {t("meta.linkVideo")}
            </button>
            {/* Datei-Export: Beschriftung ist das Format selbst (GPX/FIT braucht keine
                Uebersetzung), die Erklaerung steckt im title/aria-label. */}
          </>
        )}
        <div className="ml-auto flex items-center gap-2">
          {/* Download rechtsbuendig (Jan, 04.10.2026), nur fuer die eigene Session. */}
          {owned && (
            <>
                {/* Datei-Export: EIN Knopf, die Formate im Menue. CSV = alle Rohdaten (ZIP), Original =
                    unveraendert wie empfangen (04.10.2026). */}
                <div ref={dlRef} className="relative">
                  <button
                    onClick={() => setDlOffen((v) => !v)}
                    disabled={dlBusy !== null}
                    title={t("sd.download")}
                    aria-label={t("sd.download")}
                    aria-expanded={dlOffen}
                    className="flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1.5 text-sm text-slate-200 hover:bg-slate-700 disabled:opacity-50 sm:px-3"
                  >
                    {/* Auf dem Handy nur das Symbol, sonst mit Beschriftung (Jan, 04.10.2026). */}
                    {dlBusy ? <span className="px-0.5">{t("common.loading")}</span> : (
                      <>
                        <DownloadIcon className="h-4 w-4 text-brand-400" />
                        <span className="hidden sm:inline">{t("sd.download")}</span>
                      </>
                    )}
                  </button>
                  {dlOffen && (
                    <div role="menu" className="absolute right-0 top-full z-[1000] mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-xl border border-slate-700 bg-slate-900 p-1 shadow-xl">
                      {(["gpx", "fit", "zip", "original"] as const).map((k) => (
                        <button key={k} role="menuitem"
                          onClick={() => { setDlOffen(false); exportieren(k); }}
                          className="flex w-full flex-col items-start rounded-lg px-3 py-2 text-left hover:bg-slate-800">
                          <span className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                            <DownloadIcon className="h-4 w-4 text-brand-400" />
                            {k === "zip" ? "CSV" : k === "original" ? t("sd.exportOriginalLabel") : k.toUpperCase()}
                          </span>
                          <span className="text-sm text-slate-400">
                            {t({ gpx: "sd.exportGpx", fit: "sd.exportFit", zip: "sd.exportCsv", original: "sd.exportOriginal" }[k])}
                          </span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                {dlErr && <span className="text-xs text-red-400">{dlErr}</span>}
            </>
          )}
          {/* EIGENE Session: hier stehen die Klassifikations-Felder. „wirkt unecht" und
              „unangemessen" gibt es dafür nur bei FREMDEN Sessions — sich selbst zu melden ist
              sinnlos (Jan). Reihenfolge bei fremden = Schwere: „nicht Pumpfoil" ist die harmloseste
              Meldung (nur eine Bitte um Zuordnung), deshalb links. */}
          {/* Weder die Klassifikations-Anpassungen der EIGENEN Session noch die Melde-Knoepfe
              fremder stehen hier oben: beides sitzt ganz unten unter den Lauf-Statistiken
              (ClassPickers bzw. ReportButtons) — selten gebraucht, und erst ansehen, dann urteilen. */}
        </div>
      </div>
      {owned && ytOpen && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <input
            value={yt}
            onChange={(e) => setYt(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") saveVideo(); }}
            placeholder={t("meta.youtubePlaceholder")}
            className="min-w-[16rem] flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-slate-100"
          />
          <button onClick={saveVideo} className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400">
            {t("common.save")}
          </button>
          {metaErr && <span className="text-xs text-red-400">{metaErr}</span>}
        </div>
      )}
      </>)}
      {/* Teilen-Link-Popup (nur Besitzer): kurze Erklärung + Link + Kopieren + Deaktivieren. */}
      {linkOpen && (
        <div className="fixed inset-0 z-[3000] flex items-center justify-center bg-black/70 p-4" onClick={() => setLinkOpen(false)}>
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5" onClick={(e) => e.stopPropagation()}>
            <div className="mb-2 flex items-center gap-2 text-slate-100">
              <LinkIcon className="h-5 w-5 text-brand-400" /> <h3 className="font-semibold">{t("share.linkTitle")}</h3>
            </div>
            <p className="mb-3 text-sm text-slate-300">{t("share.linkExplain")}</p>
            <div className="flex items-center gap-2">
              <input
                readOnly value={shareUrl ?? t("common.loading")}
                onFocus={(e) => e.currentTarget.select()}
                className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
              <button
                onClick={copyLink} disabled={!shareUrl}
                className="flex shrink-0 items-center gap-1 rounded-lg bg-brand-500 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50"
              >
                {copied ? <CheckIcon className="h-4 w-4" /> : <LinkIcon className="h-4 w-4" />}
                {copied ? t("share.copied") : t("share.copy")}
              </button>
            </div>
            {shareBis && <p className="mt-2 text-sm text-slate-300">{t("share.validUntil", { d: fmtDate(shareBis) })}</p>}
            <div className="mt-4 flex items-center justify-between">
              <button onClick={revoke} disabled={!shareUrl} className="rounded-lg border border-slate-600 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-50">{t("share.revoke")}</button>
              <button onClick={() => setLinkOpen(false)} className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-700">{t("common.close")}</button>
            </div>
          </div>
        </div>
      )}
      {video != null && (
        <div className="fixed inset-0 z-[3000] flex items-center justify-center bg-black/85 p-4" onClick={() => setVideo(null)}>
          <button onClick={() => setVideo(null)} aria-label="Close"
            style={{ top: "calc(0.75rem + env(safe-area-inset-top))", right: "calc(0.75rem + env(safe-area-inset-right))" }}
            className="absolute rounded-full bg-white/10 p-1.5 text-white hover:bg-white/20"><CloseIcon className="h-5 w-5" /></button>
          <div className="aspect-video" style={{ width: "min(96vw, calc((100vh - 5rem) * 16 / 9))" }} onClick={(e) => e.stopPropagation()}>
            <iframe
              src={`https://www.youtube-nocookie.com/embed/${video}`}
              title="YouTube"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              allowFullScreen
              className="h-full w-full rounded-xl"
            />
          </div>
        </div>
      )}
      {lb != null && (
        <Lightbox
          photos={s.photos.map((ph) => ({ url: ph.url, session_id: sessionId, name: ownerName, avatar_url: ownerAvatar }))}
          index={lb}
          onClose={() => setLb(null)}
          readOnly={quelle.art !== "lokal"}
        />
      )}
    </div>
  );
}

// Gleitphasen-Liste unter der Karte: so viele (die laengsten) ohne Aufklappen.
const GLIDES_KURZ = 10;

export default function SessionDetail() {
  const t = useT();
  const pf = usePumpFmt();   // Pump-Kadenz-Einheit (Hz | /min) aus dem Profil
  const { id, token, uuid } = useParams();
  // Woher die Daten kommen (lib/sessionQuelle.ts): lokal, Teilen-Link (/s/:token) oder Partner-Session
  // (/federation/session/:uuid) — dieselbe Seite fuer alle drei (Jan 02.12.2026).
  const quelle = useMemo(() => sessionQuelle({ id, token, uuid }), [id, token, uuid]);
  const isPublic = quelle.art === "teilen";   // Route /s/:token → öffentliche read-only Ansicht ohne Login
  const nav = useNavigate();
  // Federation: negative ID = Session einer Partner-Instanz aus dem Feed -> Federation-Detailseite
  useEffect(() => {
    if (!id || Number(id) >= 0) return;
    fetch(`/api/fed/session-id/${-Number(id)}`, { headers: { Authorization: `Bearer ${localStorage.getItem("foil_jwt") ?? ""}` } })
      .then((r) => r.ok ? r.json() : null).then((j) => { if (j?.uuid) nav(`/federation/session/${j.uuid}`, { replace: true }); })
      .catch(() => {});
  }, [id, nav]);
  const [unmerging, setUnmerging] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const [session, setSession] = useState<SessionSummary | null>(null);
  // Fuer welche Session die Karte schon eingepasst wurde (s. Karten-Effekt).
  const gefittetFuer = useRef<number | string | null>(null);
  // Nach dem SPEICHERN: eigenen State setzen UND die gecachten Listen nachziehen. Ohne das
  // zeigte die Session-Liste Foil, Stab/Mast und Beschriftung bis zum naechsten echten Reload
  // alt an (Feedback Jan, 27.08.) — sie liest beim Zurueckkommen aus einem Modul-Cache, und
  // dessen Revalidate mischt nur NEUE Sessions ein. Bewusst kein `invalidateSessionListCache()`:
  // das wuerfe auch die Scrollposition weg, zu der man gerade zurueck wollte.
  const uebernehmen = (s: SessionSummary) => { setSession(s); updateCachedSession(s); };
  const [cap, setCap] = useState("");            // Beschriftungs-Eingabe (Inline-Edit in der Überschrift)
  const [editingCap, setEditingCap] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [neighbors, setNeighbors] = useState<{ older?: number; newer?: number }>({});

  useEffect(() => {
    if (quelle.art !== "lokal") { setNeighbors({}); return; }   // keine authentifizierten Nachbar-/Verlauf-Abfragen
    setLastSession(Number(id));  // Liste hebt die zuletzt geöffnete Session hervor
    // Mit dem Filter der Liste, aus der man kam: „älter/neuer" bleibt in derselben Menge
    // (meine / alle / ein Spot, nur Accel, Sportart, Monat). Ohne Listen-Besuch ist der
    // Merker leer -> Serverdefault (eigene Sessions), wie bisher.
    quelle.nachbarn().then(setNeighbors).catch(() => {});
  }, [id, quelle]);
  // Karten-Ansicht: Farbmodus, Glättung, Pumps und Startversuche kommen aus der zuletzt
  // gewählten Ansicht (localStorage) — sonst müsste man sie in jeder Session neu einstellen.
  const gemerkt = useRef(ladeSessionView()).current;
  const [colorMode, setColorMode] = useState<ColorMode>(gemerkt.colorMode);
  const [selectedRun, setSelectedRun] = useState<number | null>(null);
  // Ausgewaehlter STARTVERSUCH (Index in `attemptSegs`). Schliesst sich mit `selectedRun` aus:
  // beide schneiden denselben Zeitraum zu, zwei gleichzeitige Auswahlen waeren nicht darstellbar.
  const [selectedAttempt, setSelectedAttempt] = useState<number | null>(null);
  // Lage-Abschnitt (Nicken/Rollen/Gieren). KEIN eigener Schalter mehr (Jan, 21.09.: „gar nicht
  // mehr per Button extra einblendbar machen, sobald ‚Handy am Brett' immer anzeigen"). Er
  // haengt allein an der Markierung, und die darf nur ein Admin setzen — damit braucht der
  // Abschnitt kein weiteres Gate.
  // Braucht die Rohdaten (Kreisel/Beschleunigung) dieses Servers — eine Partner-Session (id 0) hat keine.
  const zeigeLage = session?.placement === "board" && (session?.id ?? 0) > 0;
  // „Sass das Handy am Brett?" — der Server entscheidet, ob gefragt wird (er prueft Besitzer,
  // Markierung und die Daten). Nur anfragen, wenn es ueberhaupt Kreiseldaten gibt; ohne die
  // kann die Antwort nur „nein" lauten, und der Aufruf kostet einen Rechendurchgang je Lauf.
  // Nach dem Zusammenfuehren: eine der Quellen war per Link geteilt. Der Link ist mit der Quelle
  // weg (er war es schon immer — der oeffentliche Endpunkt filtert geloeschte Sessions), nur
  // wusste es bisher niemand. Die Zahl kommt aus dem Navigations-Zustand, den `Compare` setzt;
  // sie wird beim ersten Rendern gelesen und dann verworfen, damit ein Neuladen der Seite den
  // Hinweis nicht wiederholt.
  const ort = useLocation();
  // Mitgegebener Rueckweg (Link-State), s. Kopfzeile. Nur Pfade innerhalb der App.
  const zurueckZu = (() => {
    const st = ort.state as { zurueck?: string; zurueckText?: string } | null;
    return st?.zurueck?.startsWith("/") ? { zurueck: st.zurueck, zurueckText: st.zurueckText ?? "" } : null;
  })();
  const [geteilteLinksWeg, setGeteilteLinksWeg] = useState<number>(
    () => Number((ort.state as { geteilteLinks?: number } | null)?.geteilteLinks || 0));
  const [brettFrage, setBrettFrage] = useState(false);
  useEffect(() => {
    setBrettFrage(false);
    if (!session?.id || !session.has_gyro || session.placement === "board") return;
    let lebt = true;
    api.boardHint(session.id)
      .then((a) => { if (lebt) setBrettFrage(!!a.verdacht); })
      .catch(() => {});
    return () => { lebt = false; };
  }, [session?.id, session?.has_gyro, session?.placement]);
  const [speedMin, setSpeedMin] = useState(8);
  const [speedMax, setSpeedMax] = useState(25);
  const [autoScaleOn, setAutoScaleOn] = useState(true);
  const [fullscreen, setFullscreen] = useState(false);
  useCloseOnBack(fullscreen, () => setFullscreen(false));
  const [win, setWin] = useState<"1" | "3" | "5">(gemerkt.win);
  const [trimOpen, setTrimOpen] = useState(false);
  const [splitOpen, setSplitOpen] = useState(false);
  const [unsplitting, setUnsplitting] = useState(false);
  const [showPumps, setShowPumps] = useState(gemerkt.showPumps);
  const [showWellen, setShowWellen] = useState(gemerkt.showWellen);
  const [showKurven, setShowKurven] = useState(gemerkt.showKurven);
  const [showManoever, setShowManoever] = useState(gemerkt.showManoever);
  const [showPaddel, setShowPaddel] = useState(gemerkt.showPaddel);
  // Startversuche auf der Karte (Jan, 02.09.): die Anlaeufe, aus denen KEIN Lauf wurde. Sie
  // stehen nicht in der Session-Antwort — Gespeichert sind nur ihre Distanzen; die Linien holt
  // ein eigener, rein lesender Endpunkt, und zwar erst beim ersten Einschalten.
  const [showAttempts, setShowAttempts] = useState(gemerkt.showAttempts);
  // Gleitphasen (Jan, 03.10.2026; Daten aus `seg.glides`) — seit 12.11.2026 eine eigene Faerbung wie Carves statt
  // ein Schalter, der sich mit Tempo/Puls kombinierte (Jan: „entweder schaue ich mir puls an oder carves oder glides").
  const showGlides = colorMode === "glides";
  const [alleGlides, setAlleGlides] = useState(false);   // Gleitphasen-Liste: alle statt der GLIDES_KURZ laengsten
  // Startversuche gibt es NUR beim Pumpfoilen. Anlass: Feedback von Fahrer A zu Session A (Fall 2026-09-08-f)
  // (08.09.2026, "Hi, this is wingfoiling, but still, my first long run is recognized as long
  // start attempt"). Beim Wingfoilen, Efoilen oder am Seil ist ein Start etwas voellig anderes —
  // die Erkennung sucht das Anschieben und Aufsteigen aus eigener Kraft, und ein langer Lauf
  // sieht fuer sie wie ein langer Startversuch aus. Also gar nicht anzeigen, statt Unsinn zu
  // erklaeren. `sport_class` ist die MENSCHLICHE Klassifikation, nicht `sport` (Aktivitaetstyp
  // aus der Aufnahme) — 5272 traegt sport="pumpfoil" UND sport_class="wingfoil".
  const istPumpfoil = (session?.sport_class ?? "pumpfoil") === "pumpfoil";
  // Anzeige-Profil der Sportart (Stufe 1, 19.10.2026). Ohne Profil (alter Server-Stand) oder bei
  // Pumpfoil: alles wie bisher. Wind: ganze Fahrt grau unter den Laeufen (umschaltbar), Gesamt-
  // strecke + Dauer vorn, keine Pump-Zahlen.
  const profil = session?.sport_profil;
  // Sportart ohne On-Foil-Fahren (Kitesurfen, Windsurfen, Snowkite … — 25.10.2026): keine „on foil"-Begriffe, kein Foil-Anteil.
  const ohneFoil = profil?.foil === false;
  // Ski/Snowboard alpin (Gruppe schnee): Schwuenge statt Foil-/Pump-Zahlen in Kacheln, Lauf-Tabelle, Carve-Legende, Abspielen.
  const istSchnee = profil?.gruppe === "schnee";
  // Seilspringen (26.12.2026): auf der Stelle — Serien mit Spruengen statt Karte, Strecke, Tempo und Abspielen.
  const istSeil = session?.sport_class === "jump_rope";
  const karteGanzMoeglich = profil?.karte === "ganz";
  const [ganzeFahrt, setGanzeFahrt] = useState(true);
  const zeigeGanz = karteGanzMoeglich && ganzeFahrt;
  const pumpzahlen = profil?.pumpzahlen !== false;
  // Gleitphasen zwischen zwei Pumps sind ein Pumpfoil-Begriff. Bei SUP verwirrte der Schalter (Jan, 20.10.2026:
  // die Foil-Laeufe wurden grau, nur die Sprints blieben farbig) -> dort kein Gleit-Schalter.
  // Gleitphasen-Modus nur, wenn diese Session auch Gleitphasen HAT (22.10.2026): `showGlides` wird ueber
  // Sessions hinweg gemerkt, der Knopf erscheint aber nur bei vorhandenen Gleitphasen. Ohne diese Bedingung
  // war die Spur einer Session ohne Gleitphasen ganz grau — nichts farbig und kein Knopf zum Ausschalten
  // (Jans #17417). Der gemerkte Wunsch bleibt, er wirkt wieder, sobald eine Session Gleitphasen hat.
  const gleitenMoeglich = pumpzahlen && session?.sport_class !== "sup_paddle"
    && (session?.analysis?.segments ?? []).some((g: any) => g.glides?.length);
  const hauptGesamt = profil?.hauptzahl === "gesamt";
  // SUP mit und ohne Foil (ohne seit 25.10.2026): Paddelschlaege statt Pumps (server/app/paddel.py).
  const schlagSport = session?.sport_class === "sup_paddle" || session?.sport_class === "sup";
  // Wind am Spot (Stand-Buch wind_am_spot, 19.10.2026): Wind-Sportarten, seit 13.11.2026 auch Pumpfoil (Jan: „eine
  // anzeige der windstaerke und richtung bei pumpfoil-sessions" — Wind ist dort Fairness-Kontext, z. B. bei Sprints).
  const [wind, setWind] = useState<Awaited<ReturnType<typeof api.sessionWind>>["wind"]>(null);
  const [windVergleich, setWindVergleich] = useState<Awaited<ReturnType<typeof api.sessionWind>>["vergleich"]>(null);
  useEffect(() => {
    setWind(null); setWindVergleich(null);
    if ((profil?.gruppe !== "wind" && !istPumpfoil) || !session?.id) return;
    api.sessionWind(session.id).then((r) => { setWind(r.wind); setWindVergleich(r.vergleich ?? null); }).catch(() => {});
  }, [session?.id, profil?.gruppe, istPumpfoil]);
  // Wenden/Halsen (nur Anzeige, wie Carves): Zaehler in der Wind-Box, Marken auf der Karte.
  const [manoever, setManoever] = useState<Awaited<ReturnType<typeof api.sessionManoever>> | null>(null);
  useEffect(() => {
    setManoever(null);
    if (profil?.gruppe !== "wind" || !session?.id) return;
    api.sessionManoever(session.id).then(setManoever).catch(() => {});
  }, [session?.id, profil?.gruppe]);
  // Wake thief: Welle gegen gepumpt (20.10.2026; server/app/welle_pumpen.py).
  const [wellePumpen, setWellePumpen] = useState<Awaited<ReturnType<typeof api.sessionWellePumpen>>>(null);
  useEffect(() => {
    setWellePumpen(null);
    if (session?.sport_class !== "wakethief" || !session?.id) return;
    api.sessionWellePumpen(session.id).then(setWellePumpen).catch(() => {});
  }, [session?.id, session?.sport_class]);
  // Surffoil (Welle, 28.11.2026; server/app/welle_ozean.py): erkannte Wellen als Band auf der Karte.
  const [welleOzean, setWelleOzean] = useState<Awaited<ReturnType<typeof api.sessionWelleOzean>>>(null);
  useEffect(() => {
    setWelleOzean(null);
    if (session?.sport_class !== "surf_wave" || !session?.id) return;
    api.sessionWelleOzean(session.id).then(setWelleOzean).catch(() => {});
  }, [session?.id, session?.sport_class]);
  const wellenFenster = useMemo<[number, number][]>(
    () => (welleOzean?.wellen ?? []).map((w) => [w.t0_ms, w.t0_ms + w.dauer_s * 1000]), [welleOzean]);
  // Paddelschlaege + Paddle-up-Versuche (SUP, 20.10.2026; server/app/paddel.py).
  const [paddel, setPaddel] = useState<Awaited<ReturnType<typeof api.sessionPaddel>>>(null);
  useEffect(() => {
    setPaddel(null);
    if (!schlagSport || !session?.id) return;
    api.sessionPaddel(session.id).then(setPaddel).catch(() => {});
  }, [session?.id, session?.sport_class]);
  const [attemptSegs, setAttemptSegs] = useState<{ points: [number, number][]; speeds?: (number | null)[]; t_start_ms: number; distance_m: number; duration_s: number; outside_trim: boolean }[] | null>(null);
  const [weightKg, setWeightKg] = useState<number | null>(null);
  const compareRefs = useCompare();

  // --- Play-Animation: zeichnet die Strecke über die Zeit auf (wie beim Fahren) ---
  const [playMode, setPlayMode] = useState(false);   // Wiedergabe-Modus aktiv (Teilstrecke sichtbar)
  const [playing, setPlaying] = useState(false);      // läuft gerade (vs. pausiert)
  // 1× = Echtzeit, und das ist jetzt der Standard (Jan, 24.09.2026). Vorher startete die
  // Wiedergabe mit 8× — wer zum ersten Mal auf Abspielen drueckt, sieht dann einen Strich
  // ueber die Karte huschen und muss erst herunterschalten, um etwas zu erkennen.
  const [playMul, setPlayMul] = useState(1);
  // ECHTE Zeit je Track-Punkt (Session-ms) vom Server. null = noch nicht da oder nicht
  // nutzbar, dann greift die Schaetzung in `indexZuSessionMs`.
  const [trackZeiten, setTrackZeiten] = useState<number[] | null>(null);
  // Laenge der Wiedergabe in Sekunden (Luecken gedeckelt) — fuer Balken und Zeitangabe. Vorher
  // stand dort die Zahl der GPS-Punkte, was „ein Punkt = eine Sekunde" unterstellte.
  const [spielDauerS, setSpielDauerS] = useState(0);
  const [progress, setProgress] = useState(0);        // 0..1 (für Fortschrittsbalken)
  // ABSOLUTE Zeit des Abspielzeigers in Session-ms. Der Bruchteil oben taugt nur fuer den
  // Balken; wer einen anderen Zeitraum zeigt (Lage-Ansicht), braucht die echte Zeit.
  const [playTMs, setPlayTMs] = useState<number | null>(null);
  const [playStarted, setPlayStarted] = useState(false); // Controls (Tempo/Timeline/…) erst nach dem 1. Play
  // Live-Werte beim Abspielen (für coole Videos): aktuelles Tempo (km/h) + Strecke (m) des Laufs.
  // Live-Werte beim Abspielen. `hr` = Puls am aktuellen Punkt, null wenn die Session keinen hat
  // (Wunsch eines Nutzers 18.08.: sehen, wie der Puls beim Pumpen steigt — die Seite ist voll,
  // deshalb ein drittes Badge statt eines eigenen Diagramms, Jans Entscheidung 19.08.).
  // i = GPS-Punkt vor dem Abspielkopf, j = der danach, f = Anteil dazwischen (0..1) — fuer interpolierte Werte (Schnee-Last)
  const [readout, setReadout] = useState<{ v: number; d: number; hr: number | null; i: number; j: number; f: number } | null>(null);
  const [showReadout, setShowReadout] = useState(true);   // Overlay rechts oben ein/aus
  const playheadRef = useRef(0);                      // aktuelle (Float-)Position in der Play-Timeline
  // Abspiel-Zeitachse (ms je Listeneintrag, Luecken gedeckelt) — vom Karten-Effekt gesetzt, vom Schieberegler gelesen.
  const spielTRef = useRef<number[]>([]);
  const posMarkerRef = useRef<L.CircleMarker | null>(null);
  const tipRef = useRef<L.Polyline | null>(null);     // bewegliche Spitze (interpoliertes Teilstück)

  // --- Tap-to-Label: echte Pump-Zeitpunkte antippen (Owner/Admin), für Modell-Training ---
  const [isAdmin, setIsAdmin] = useState(false);
  const [tagMode, setTagMode] = useState(false);      // Tap-Modus aktiv (PUMP-Button + Leertaste)
  const [taps, setTaps] = useState<number[]>([]);     // getappte Zeitpunkte (ms ab Session-Start)
  const [countdown, setCountdown] = useState(0);      // 3-2-1 vor Play-Start (zum Sync mit Video)
  const [tapSaved, setTapSaved] = useState<string>(""); // kurze Speicher-Rückmeldung
  const [takeCount, setTakeCount] = useState(0);       // bereits gespeicherte Durchläufe
  const [cmp, setCmp] = useState<Awaited<ReturnType<typeof api.comparePumpTruth>> | null>(null);
  useEffect(() => { if (isPublic) return; api.getProfile().then((p) => setIsAdmin(p.is_admin)).catch(() => {}); }, [isPublic]);

  // Fahrergewicht fuer die theoretische Leistung. Reihenfolge:
  //   1. das des BESITZERS aus der Session — die Leistung ist SEINE Zahl, unabhaengig davon, wer
  //      zuschaut. Damit zeigt der Teilen-Link dasselbe wie die eingeloggte Ansicht (Meldung
  //      27.08.: 227 W vs. 243 W) und die Session eines anderen wird nicht mit dem eigenen
  //      Gewicht gerechnet.
  //   2. das eigene Profil — falls der Besitzer keins hinterlegt hat und man selbst eingeloggt ist.
  //   3. der Standardwert.
  useEffect(() => {
    // Gewicht des Besitzers, sonst — bei FREMDER Session oder ohne Login — der Standardwert;
    // nur fuer die eigene Session das eigene Profil. Eine Regel fuer alle Ansichten:
    // `riderWeightFor` (lib/foilPhysics.ts).
    const fremd = isPublic || session?.owned === false;
    if (session?.owner_weight_kg || fremd) {
      setWeightKg(riderWeightFor(session, null));
      return;
    }
    if (!session) return;
    api.getSettings().then((s) => {
      const w = Number(s.weight_kg);
      setWeightKg(riderWeightFor(session, Number.isFinite(w) ? w : null));
    }).catch(() => setWeightKg(DEFAULT_RIDER.riderWeight));
  }, [isPublic, session?.owner_weight_kg, session?.owned, session?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Hotkeys: Ziffern 1–9 wählen den Lauf direkt, 0 zeigt alle; ←/→ (bzw. ↑/↓) blättern
  // durch die Einzelläufe (Reihenfolge: alle → Lauf 1 → … → Lauf n → alle).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)) return;
      const n = session?.analysis?.segments?.length ?? 0;
      if (n === 0) return;
      // Blaettern und Ziffern in zeitlicher Folge (Skitour: Auf- und Abstiege gemischt); sonst die Reihenfolge des Servers
      const folge = zeitfolge(session?.analysis?.segments ?? []);
      const weiter = (p: number | null, d: 1 | -1): number | null =>
        folge[p === null ? (d > 0 ? 0 : n - 1) : folge.indexOf(p) + d] ?? null;
      if (e.key >= "1" && e.key <= "9") {
        const idx = Number(e.key) - 1;
        if (idx < n) setSelectedRun(folge[idx]);
      } else if (e.key === "0") {
        setSelectedRun(null);
      } else if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedRun((p) => weiter(p, 1));
      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedRun((p) => weiter(p, -1));
      } else if (e.key === "f" || e.key === "F") {
        // F = Karten-Vollbild (wie YouTube). Bewusst NUR hier (Inputs/Modifier oben ausgefiltert).
        setFullscreen((v) => !v);
      } else if (e.code === "Space" && playMode && !tagMode) {
        // Space = Play/Pause — NUR im Wiedergabe-Modus und NICHT im Tap-Label-Modus
        // (dort ist Space der Pump-Tap, eigener Handler); sonst bleibt Space = Seiten-Scroll.
        e.preventDefault();
        setPlaying((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [session, playMode, tagMode]);

  useEffect(() => {
    // Nach Größenwechsel mehrfach invalidateSize, damit OSM-Kacheln neu laden.
    const ts = [60, 250, 500].map((d) =>
      setTimeout(() => mapObj.current?.invalidateSize(), d)
    );
    return () => ts.forEach(clearTimeout);
  }, [fullscreen]);

  useEffect(() => {
    // Bei Fenster-/Orientierungswechsel (mobil) Kartengröße neu messen,
    // sonst behält Leaflet eine zu breite Pixelgröße und die Seite scrollt horizontal.
    const onResize = () => mapObj.current?.invalidateSize();
    window.addEventListener("resize", onResize);
    window.addEventListener("orientationchange", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      window.removeEventListener("orientationchange", onResize);
    };
  }, []);

  function computeAutoRange(): [number, number] | null {
    const gj = session?.analysis?.track_geojson;
    const segs = session?.analysis?.segments ?? [];
    if (!gj || !segs.length) return null;
    const speeds: number[] = gj.properties?.speeds?.[win] ?? gj.properties?.speeds_mps ?? [];
    const ranges = selectedRun != null && segs[selectedRun] ? [segs[selectedRun]] : segs.filter((x: any) => !istAufstieg(x));
    const vals: number[] = [];
    for (const s of ranges)
      for (let i = s.i_start; i <= s.i_end; i++) {
        const v = speeds[i];
        if (v != null && isFinite(v)) vals.push(v * 3.6);
      }
    if (!vals.length) return null;
    const [lo, hi] = minMax(vals);
    return [Math.max(0, Math.floor(lo)), Math.min(50, Math.ceil(hi))];
  }

  // Einstellungen laden: Auto-Modus + (bei manuell) gespeicherte Skala-Grenzen.
  useEffect(() => {
    api.getSettings().then((s) => {
      if (s.speed_auto != null) setAutoScaleOn(!!s.speed_auto);
      if (!s.speed_auto) {
        if (s.speed_min != null) setSpeedMin(s.speed_min);
        if (s.speed_max != null) setSpeedMax(s.speed_max);
      }
    }).catch(() => {});
  }, []);

  // Aus einer Sprint-Bestenliste (?sprint=sprint_100m, 11.11.2026): den gewerteten Abschnitt hervorheben, solange
  // sein Lauf ausgewaehlt ist. Fenster in Session-ms (wie indexZuSessionMs) aus analysis.sprints.
  // Lauf ueber die ZEIT (Mitte des Fensters in [t_start_session_ms, t_end_session_ms]) — die Laufnummern unterscheiden sich
  // zwischen den normalen Laeufen und einem Empfindlichkeits-Preset des Besitzers.
  // Event-Kategorie (16.11.2026, Jan): Dropdown neben „Pumps" in Sessions, die fuer ein Event zaehlen — hebt je Lauf das
  // Stueck der gewaehlten Kategorie hervor (heute die Sprints; generisch ueber `events[].kategorien` vom Server).
  // Vorbelegt mit `?sprint=` aus der Bestenliste.
  // null = nie angefasst (dann gilt ?sprint= aus der URL), "" = bewusst keine Kategorie (Jan 16.11.: Platzhalter waehlen
  // liess sonst den Sprint aus der URL und den vorgewaehlten Lauf stehen).
  const [eventKat, setEventKat] = useState<string | null>(null);
  const sprintKz = eventKat ?? (searchParams.get("sprint") || "");
  const laufZurZeit = (mitte: number) => ((session?.analysis?.segments ?? []) as any[]).findIndex((g) =>
    g.t_start_session_ms != null && g.t_start_session_ms <= mitte && mitte <= g.t_end_session_ms);
  const sprintLauf = useMemo(() => {
    const kz = sprintKz;
    const f = kz ? session?.analysis?.sprints?.fenster?.[kz] : null;
    if (!kz || !f) return null;
    const i = laufZurZeit((f[0] + f[1]) / 2);
    return i >= 0 ? { kz, i, a: f[0], b: f[1], wert: session?.analysis?.sprints?.best?.[kz] ?? 0 } : null;
  }, [sprintKz, session]);
  // Hervorhebung fuer den GEWAEHLTEN Lauf: sein eigenes Fenster der Kategorie (laeufe_fenster, Zuordnung ueber die Zeit),
  // sonst — alte Auswertung ohne Fenster je Lauf — nur das beste Fenster, wenn es in diesem Lauf liegt.
  const sprintHL = useMemo(() => {
    if (!sprintKz || selectedRun == null) return null;
    const sp = session?.analysis?.sprints;
    const lf = sp?.laeufe_fenster ?? [];
    for (let j = 0; j < lf.length; j++) {
      const f = lf[j]?.[sprintKz];
      if (f && laufZurZeit((f[0] + f[1]) / 2) === selectedRun)
        return { kz: sprintKz, i: selectedRun, a: f[0], b: f[1], wert: sp?.laeufe?.[j]?.[sprintKz] ?? 0 };
    }
    return sprintLauf && selectedRun === sprintLauf.i ? sprintLauf : null;
  }, [sprintKz, sprintLauf, selectedRun, session]);
  // Sprint-Ebene „1 min" / „100 m" (Jan, 17.11.2026, Wunsch aus der Community): ein/aus wie die Pumps, unabhaengig von
  // der Faerbung. Zeigt je Lauf das beste Fenster der Kategorie (weisses Band unter der Spur + Endpunkte), mit gewaehltem
  // Lauf nur dessen Fenster samt Schild mit dem Wert. Daten aus sprints.laeufe/laeufe_fenster (sprint-VERSION >= 4, alle
  // Sessions), Zuordnung zum Lauf ueber die Zeit wie oben. Die Event-Kennzeichen bleiben davon unberuehrt.
  const [sprintEbene, setSprintEbene] = useState<"" | "sprint_60s" | "sprint_100m">("");
  const sprintJeLauf = useMemo(() => {
    const aus = (kz: string) => {
      const sp = session?.analysis?.sprints;
      const lf = sp?.laeufe_fenster ?? [];
      const m = new Map<number, { a: number; b: number; wert: number }>();
      for (let j = 0; j < lf.length; j++) {
        const f = lf[j]?.[kz];
        const wert = sp?.laeufe?.[j]?.[kz] ?? 0;
        if (!f || !(wert > 0)) continue;
        const i = laufZurZeit((f[0] + f[1]) / 2);
        if (i >= 0) m.set(i, { a: f[0], b: f[1], wert });
      }
      return m;
    };
    return { sprint_60s: aus("sprint_60s"), sprint_100m: aus("sprint_100m") } as Record<string, Map<number, { a: number; b: number; wert: number }>>;
  }, [session]);
  // Nur Pumpfoil und Foil Scoot (Jan, 17.11.2026) — bei anderen Sportarten gibt es die Sprint-Ebene nicht.
  const sprintSport = true;   // Fliegende Sprints bei ALLEN Sportarten (Jan 02.12.2026: „flying sprints ueberall anzeigbar machen")
  const sprintEbeneDaten = sprintEbene && sprintSport ? sprintJeLauf[sprintEbene] : null;
  // Aus einer Sprint-Bestenliste: Glides-Faerbung aus (Jan 12.11.2026), sonst ist der Track grau und vom gewerteten
  // Abschnitt bleiben nur die weissen Raender. Einmal je Session/Sprint, danach darf man zurueckschalten.
  const sprintFarbeRef = useRef<string | null>(null);
  useEffect(() => {
    if (!sprintLauf || !session) return;
    const key = `${session.id}:${sprintLauf.kz}`;
    if (sprintFarbeRef.current === key) return;
    sprintFarbeRef.current = key;
    if (colorMode === "glides") setColorMode("speed");
  }, [sprintLauf, session, colorMode]);

  // Kategorie im Dropdown gewaehlt und kein Lauf ausgewaehlt: den Lauf mit dem besten Stueck vorauswaehlen.
  useEffect(() => {
    if (eventKat && selectedRun == null && sprintLauf) setSelectedRun(sprintLauf.i);
  }, [eventKat]);  // eslint-disable-line react-hooks/exhaustive-deps

  // Performance-Punkte: Lauf, in dem das gewertete Stueck einer Kategorie liegt (null = nichts zu zeigen, z. B. Tagessumme).
  const [perfWahl, setPerfWahl] = useState<string | null>(null);
  const perfLauf = (k: string): number | null => {
    if (k.startsWith("sprint_")) {
      const f = session?.analysis?.sprints?.fenster?.[k];
      const i = f ? laufZurZeit((f[0] + f[1]) / 2) : -1;
      return i >= 0 ? i : null;
    }
    if (k !== "run_distance") return null;
    let best = -1;
    ((session?.analysis?.segments ?? []) as any[]).forEach((g, i, alle) => {
      if (g.distance_m != null && (best < 0 || g.distance_m > alle[best].distance_m)) best = i;
    });
    return best >= 0 ? best : null;
  };
  // Waehlt man danach von Hand einen anderen Lauf, gilt die Kategorie nicht mehr als gezeigt.
  const perfKat = perfWahl && selectedRun != null && selectedRun === perfLauf(perfWahl) ? perfWahl : null;

  // Beim Aufruf über einen Rekord-Link (?run=N) den Lauf vorauswählen (einmal je Session).
  const appliedRunRef = useRef<string | null>(null);
  useEffect(() => {
    const sgs = session?.analysis?.segments;
    const runParam = sprintLauf ? String(sprintLauf.i) : searchParams.get("run");
    if (!sgs || runParam == null) return;
    const key = `${session!.id}:${runParam}`;
    if (appliedRunRef.current === key) return;
    const i = Number(runParam);
    if (i >= 0 && i < sgs.length) {
      setSelectedRun(i);
      appliedRunRef.current = key;
    }
  }, [session, searchParams, sprintLauf]);

  // Auto-Skala (Checkbox): folgt der Session bzw. Lauf-Auswahl/Glättung, solange aktiv.
  useEffect(() => {
    if (!autoScaleOn) return;
    const r = computeAutoRange();
    if (r) {
      setSpeedMin(r[0]);
      setSpeedMax(r[1]);
    }
  }, [session, selectedRun, win, autoScaleOn]);

  function toggleAuto(on: boolean) {
    setAutoScaleOn(on);
    api.saveSettings({ speed_auto: on }).catch(() => {});
    if (!on) saveScale(speedMin, speedMax); // beim Ausschalten aktuellen Bereich als manuell sichern
  }

  function saveScale(lo: number, hi: number) {
    setSpeedMin(lo); setSpeedMax(hi);
    api.saveSettings({ speed_min: lo, speed_max: hi }).catch(() => {});
  }
  const mapRef = useRef<HTMLDivElement>(null);
  const mapObj = useRef<L.Map | null>(null);

  // Karte beim Unmount zerstoeren — sonst bleibt Leaflets Tastatur-Handler am `document`
  // haengen und schluckt -, _, +, *, 6, & und die Pfeiltasten auf der ganzen Seite
  // (Befund 17.08., ausfuehrlich in Spots.tsx).
  useEffect(() => () => { mapObj.current?.remove(); mapObj.current = null; }, []);
  const trackLayer = useRef<L.LayerGroup | null>(null);
  const lastFitRun = useRef<number | null | undefined>(undefined);  // letzter Lauf, auf den gezoomt wurde

  useEffect(() => {
    setAttemptSegs(null);   // Linien der vorigen Session verwerfen (Indizes gelten je Session)
    // `?v3=<kandidat>` (nur Admin, Server prueft): Session mit einem v3-Kandidatenmodell gerechnet, nur lesend.
    const v3 = searchParams.get("v3");
    // `?pumpgleit=1` (nur Admin, Server prueft): Pumps/Gleitphasen nach pg-1, nur lesend (api/pumpgleit_vorschau.py).
    const pg = searchParams.get("pumpgleit") === "1";
    // `?quelle=app` (09.12.2026): Garmin-Connect-Session mit der Auswertung der eigenen Aufnahme (Umschalter unten)
    quelle.laden({ v3, pumpgleit: pg, quelleApp: searchParams.get("quelle") === "app" }).then((r) => {
      // Verknuepft/zusammengefuehrt: der Server leitet die alte Adresse auf die neue Session weiter (05.11.2026) —
      // dann auch die Adresszeile umstellen, sonst holen Nebenabfragen (Nachbarn, Kurven …) die alte ID.
      // Ebenso eine Partner-Session, die hier lokal liegt (Link aus einer Bestenliste des Gastgebers).
      if (r.umleiten) { nav(r.umleiten, { replace: true }); return; }
      if (r.session) setSession(r.session);
    }).catch((e) => setError(String(e)));
  }, [quelle, searchParams.get("v3"), searchParams.get("pumpgleit"), searchParams.get("quelle")]);   // eslint-disable-line react-hooks/exhaustive-deps

  // Jede Änderung an der Ansicht merken — sie gilt dann auch für die nächste Session.
  // Der automatische Rückfall auf "speed" (Modus in DIESER Session nicht verfügbar, s. unten)
  // schreibt bewusst mit: wer keine Puls-Daten hat, soll nicht bei jeder Session hängen bleiben.
  useEffect(() => {
    // Sportarten ohne Pump-Zahlen (Wind) merken NICHTS: ihr Rueckfall von „Pump-Faerbung" auf Tempo
    // soll die Ansicht der naechsten Pumpfoil-Session nicht verstellen (19.10.2026).
    if (!pumpzahlen) return;
    merkeSessionView({ colorMode, win, showPumps, showAttempts, showWellen, showKurven, showManoever, showPaddel, showGlides: false });
  }, [colorMode, win, showPumps, showAttempts, showWellen, showKurven, showManoever, showPaddel, pumpzahlen]);

  // Startversuche erst holen, wenn der Schalter das erste Mal angeht (die Rechnung laeuft
  // serverseitig ueber die Roh-GPS-Punkte — nichts, was man ungefragt bei jedem Aufruf machen will).
  useEffect(() => {
    // Auch fuer die LAGE-ANSICHT: dort sind die Versuche auswaehlbar wie Laeufe (Jan, 21.09.),
    // und gerade bei einer Brett-Aufnahme gibt es oft gar keinen erkannten Lauf — dann waeren
    // die Knoepfe ohne diese zweite Bedingung nie da.
    if ((!showAttempts && !zeigeLage) || attemptSegs !== null || isPublic || !session || !istPumpfoil) return;
    // Bewusst NICHT an den gespeicherten Zahlen der Kachel festmachen: die gelten nur fuer den
    // ausgewerteten Bereich, und gerade VOR dem (automatischen) Zuschnitt liegen die
    // Fehlversuche, bis der erste Start sass. Eine Session mit „4/4" kann hier trotzdem
    // Versuche haben — #3219 hat zwei.
    quelle.versuche()
      .then((a) => setAttemptSegs(a))
      .catch(() => setAttemptSegs([]));
  }, [showAttempts, zeigeLage, attemptSegs, quelle, isPublic, session]);

  // Öffentlicher Link ungültig/widerrufen -> nach 5 s zur Startseite.
  useEffect(() => {
    if (!isPublic || !error) return;
    const id2 = window.setTimeout(() => { window.location.href = "/"; }, 5000);
    return () => clearTimeout(id2);
  }, [isPublic, error]);

  // Spot-Name wird serverseitig im HINTERGRUND aufgelöst (OSM/Overpass kann dauern) -> die
  // Session kommt sofort ohne Namen. Solange place_name noch null ist (nicht "" = definitiv
  // kein Gewässer), degressiv nachpollen und übernehmen, sobald da.
  useEffect(() => {
    if (isPublic || !session || session.place_name != null) return;
    const delays = [1000, 3000, 5000, 10000, 20000, 30000];
    let cancelled = false;
    let acc = 0;
    const timers = delays.map((d) => {
      acc += d;
      return window.setTimeout(() => {
        if (cancelled) return;
        api.session(Number(id)).then((fresh) => {
          if (!cancelled && fresh.place_name != null) setSession(fresh);
        }).catch(() => {});
      }, acc);
    });
    return () => { cancelled = true; timers.forEach(clearTimeout); };
  }, [id, session?.place_name]);

  // GPS-first-Upload: solange die Session noch lädt/vorläufig ist (status "recording" = erste
  // Analyse durch den Detail-Aufruf gerade getriggert, oder "live" = gps_only-Vorabanalyse da,
  // Accel lädt noch), still nachpollen und die fertige Version übernehmen -> Läufe/Längen/Pumps
  // aktualisieren sich automatisch (4a: seamless nachladen).
  // 14.09.2026: das Ergebnis wird nur UEBERNOMMEN, wenn sich wirklich etwas geaendert hat.
  // Vorher rief der Poll bedingungslos `setSession(fresh)` — alle 4 s ein NEUES Objekt, auch wenn
  // die Antwort Byte fuer Byte dieselbe war. React sieht eine neue Referenz, also lief jeder
  // Effekt und jedes `useMemo` mit `session` in den Abhaengigkeiten erneut, darunter der
  // Karten-Effekt mit seinem `fitBounds`. Gemeldet von einem Nutzer (14.09.), dessen Aufnahme
  // wegen eines Server-Fehlers dauerhaft auf „live" stand: „der Zoom der Karte resettet sich alle
  // paar Sekunden, was die grafische Analyse der Runs sehr beeintraechtigt."
  // `data_version` ist der Stempel der letzten Analyse — genau die Frage, die hier zaehlt.
  // Gibt der Server ihn nicht mit (aeltere Fassung), bleibt es beim alten Verhalten.
  const pollStatus = session?.status;
  const pollFremd = isPublic || session?.owned === false;
  useEffect(() => {
    // „complete" dazu (25.10.2026): getrennte Teile (server/app/split.py) werden im Hintergrund
    // ausgewertet und stehen bis dahin auf complete.
    if (pollFremd || (pollStatus !== "live" && pollStatus !== "recording" && pollStatus !== "complete")) return;
    const iv = setInterval(() => {
      api.session(Number(id)).then((fresh) => {
        setSession((cur) => {
          if (cur && cur.data_version != null && fresh.data_version != null
              && cur.data_version === fresh.data_version && cur.status === fresh.status) {
            return cur;      // nichts Neues -> dieselbe Referenz, React rendert gar nicht erst
          }
          return fresh;
        });
      }).catch(() => {});
    }, 4000);
    return () => clearInterval(iv);
  }, [pollFremd, pollStatus, id]);

  // HR-Bereich der Foiling-Punkte (für die Puls-Farbskala).
  // Bereich + Farbe kommen aus lib/trackColors — dieselbe Rechnung wie Vergleichskarte und
  // Puls-Streifen, sonst zeigt derselbe Puls je Ansicht eine andere Farbe.
  const hrRange = useMemo<[number, number]>(
    () => hrRangeOf(session?.analysis?.track_geojson?.properties?.hr ?? []),
    [session],
  );

  // Pump-Frequenz-Bereich (Hz) der Foiling-Punkte -> automatische Skala min..max.
  const pumpHz: (number | null)[] = session?.analysis?.track_geojson?.properties?.pump_hz ?? [];
  const hasPump = pumpHz.some((v) => v != null);
  const pumpRange = useMemo<[number, number]>(() => {
    const vals = pumpHz.filter((v): v is number => v != null);
    return vals.length ? minMax(vals) : [0, 2];
  }, [session]);

  // Falls Pump-Modus aktiv, aber Session keine Pump-Daten hat -> zurück auf Speed.
  useEffect(() => {
    if (colorMode === "pump" && (!hasPump || !pumpzahlen)) setColorMode("speed");
  }, [colorMode, hasPump, pumpzahlen]);

  // Carve-Erkennung: server-seitiges Accel-Zentripetal-g-Modell (nur Anzeige). Einmal je Session laden.
  const [carveData, setCarveData] = useState<CarveData | null>(null);
  useEffect(() => {
    if (!id) return;
    setCarveData(null);
    api.sessionCarves(Number(id)).then(setCarveData).catch(() => setCarveData(null));
  }, [id]);
  const hasTurns = !!carveData && carveData.carves.length > 0;
  // Ski/Snowboard (06.12.2026): ein Schwung aus der Liste unter der Karte gewaehlt -> Band unter seinem Bogen + Zoom
  const [carveSel, setCarveSel] = useState<number | null>(null);
  const [alleCarves, setAlleCarves] = useState(false);
  useEffect(() => { setCarveSel(null); setAlleCarves(false); }, [id]);
  // Skalen-Maximum für die Carve-Farbe: 0,6 g (realistische Kappe), aber höher, falls ein Lauf
  // härter carvt — dann läuft die Farbe oberhalb 0,6 g weiter (rot→magenta→weiß) bis zu diesem Max.
  const carveGMax = useMemo(() => {
    if (!carveData) return 0.6;
    let mx = 0.6;
    for (const g of carveData.g) if (g > mx) mx = g;
    for (const arc of carveData.arcs) for (const p of arc) if (p[2] > mx) mx = p[2];
    // Plausible Obergrenze 1,0 g (≈45°): GPS-Glitches erzeugen bei einem Sprung einen winzigen
    // Radius -> v²/r explodiert (z. B. S829: 16,86 g). Ohne Deckel würde ein einziger Ausreißer
    // die ganze Skala sprengen und alle echten Carves ins Grün quetschen. (Sauberer wäre ein
    // Filter im Detektor server-seitig — separat, mit Regressions-Check.)
    return Math.min(mx, 1.0);
  }, [carveData]);
  useEffect(() => {
    if (colorMode === "turns" && !hasTurns) setColorMode("speed");
  }, [colorMode, hasTurns]);
  // Glides ohne Gleitphasen in dieser Session -> Tempo (wie Carves; erst wenn die Session geladen ist).
  useEffect(() => {
    if (colorMode === "glides" && session?.analysis && !gleitenMoeglich) setColorMode("speed");
    if (colorMode === "welle" && session && session.sport_class !== "surf_wave") setColorMode("speed");
  }, [colorMode, session, gleitenMoeglich]);

  // Optimale Geschwindigkeit (km/h) für das Foil dieser Session beim Gewicht des Nutzers.
  const optimalKmh = useMemo(() => {
    const fo = session?.foil;
    if (!fo?.span_cm || !fo?.area_cm2 || !fo?.thickness_mm) return null;
    const rider = { riderWeight: weightKg ?? DEFAULT_RIDER.riderWeight, equipmentWeight: DEFAULT_RIDER.equipmentWeight };
    const ar = calculateAR(fo.span_cm, fo.area_cm2);
    const clmax = calculateCLmax(ar, fo.thickness_mm, fo.area_cm2, 15);
    const stall = calculateStallSpeed(fo.area_cm2, clmax, rider);
    return calculateOptimalSpeed(stall);   // ≈ 1,75 × Stall
  }, [session?.foil, weightKg]);

  // Optimal-Modus aktiv, aber keine Foil-Maße/Gewicht -> zurück auf Speed.
  useEffect(() => {
    if (colorMode === "optimal" && !optimalKmh) setColorMode("speed");
  }, [colorMode, optimalKmh]);

  // Play-Timeline: geordnete Punkt-Indizes, die abgespielt werden — der gewählte Lauf,
  // sonst alle Foiling-Läufe nacheinander, sonst (GPS-only) die ganze Spur. ~1 Hz GPS,
  // d.h. ein Index ≈ eine Sekunde.
  // Die echten Zeiten holen. Nur in der eigenen Ansicht (der Endpunkt verlangt ein Konto).
  useEffect(() => {
    if (!session?.analysis?.track_geojson) return;
    let weg = false;
    quelle.spurZeiten()
      .then((z) => { if (!weg) setTrackZeiten(z); })
      .catch(() => { if (!weg) setTrackZeiten(null); });
    return () => { weg = true; };
  }, [quelle, session?.analysis?.track_geojson]);

  /**
   * Track-Index -> SESSION-Millisekunde.
   *
   * Gebraucht, seit die Lage-Ansicht einen ANDEREN Zeitraum zeigen kann als die Karte (die
   * Karte haengt am Zuschnitt, die Lage-Ansicht zeigt ohne Lauf-Auswahl die ganze Aufnahme).
   * Den Abspielzeiger als BRUCHTEIL weiterzugeben war deshalb falsch: bei 37 s Karte gegen
   * 11,8 min Lage lagen beide voellig auseinander, und bei ausgewaehltem Lauf passte es nur,
   * weil die Zeitraeume dann zufaellig gleich sind (Jans Befund 21.09.).
   *
   * Die Anker sind die Laeufe: sie tragen `i_start`/`i_end` UND `t_start_ms`/`t_end_ms`
   * (auf den Trim re-based, also + `trim_start_ms`). Dazwischen und ausserhalb wird mit 1 Hz
   * fortgeschrieben — `gps_hz` ist projektweit 1 (docs/DATA-PIPELINE.md).
   */
  const indexZuSessionMs = useMemo(() => {
    // ERSTE WAHL: die echten Zeiten vom Server. Nur wenn ihre ANZAHL zur Spur passt — sonst
    // zeigte eine kuenftige Abweichung in der Pipeline hier lautlos auf die falschen Punkte.
    const nPunkte = session?.analysis?.track_geojson?.geometry?.coordinates?.length ?? 0;
    if (trackZeiten && nPunkte > 0 && trackZeiten.length === nPunkte) {
      return (idx: number): number =>
        trackZeiten[Math.min(Math.max(Math.round(idx), 0), trackZeiten.length - 1)];
    }
    const off = session?.trim_start_ms ?? 0;
    const anker: { i: number; t: number }[] = [];
    for (const g of (session?.analysis?.segments ?? []) as any[]) {
      if (g.i_start != null && g.t_start_ms != null) anker.push({ i: g.i_start, t: g.t_start_ms + off });
      if (g.i_end != null && g.t_end_ms != null) anker.push({ i: g.i_end, t: g.t_end_ms + off });
    }
    anker.sort((a, b) => a.i - b.i);
    return (idx: number): number => {
      if (!anker.length) return off + idx * 1000;
      if (idx <= anker[0].i) return anker[0].t - (anker[0].i - idx) * 1000;
      const letzter = anker[anker.length - 1];
      if (idx >= letzter.i) return letzter.t + (idx - letzter.i) * 1000;
      for (let k = 0; k < anker.length - 1; k++) {
        const a = anker[k], b = anker[k + 1];
        if (idx >= a.i && idx <= b.i) {
          return b.i === a.i ? a.t : a.t + ((idx - a.i) / (b.i - a.i)) * (b.t - a.t);
        }
      }
      return off + idx * 1000;
    };
  }, [session, trackZeiten]);

  // Neuzeichnen der Karte anstossen, wenn die Maus in der Lage-Ansicht den Zeiger verschiebt.
  // Ein Zaehler statt der Position selbst: die Position steht in `playheadRef` (die grosse
  // Karten-Effekt liest sie dort ohnehin), der Zaehler loest nur den Neuaufbau aus.
  const [zeigerTick, setZeigerTick] = useState(0);
  // Hinweis aus der Lage-Ansicht (z. B. „Hub nicht belastbar"). Er steht bewusst NICHT dort,
  // sondern unter dem Abspielen-Knopf — Jans Anordnung, 21.09.
  const [lageHinweis, setLageHinweis] = useState<string | null>(null);
  // Kennzahlen JE LAUF fuer die Tabelle (Jan, 22.09.: „sollte eher als zusaetzliche stats-zeile
  // in der tabelle je lauf angezeigt & berechnet werden"). EIN Abruf fuer alle Laeufe, und mit
  // `hz: 2` bewusst die groebste erlaubte Aufloesung: die Kennzahlen rechnet der Server intern
  // mit voller Rate, herunter geregelt werden nur die Kurven — die wir hier gar nicht brauchen.
  const [laufKennz, setLaufKennz] = useState<NonNullable<Lage["laeufe"]>>([]);
  // NUR am Brett — dieselbe Bedingung wie fuer die Lage-ANSICHT (`zeigeLage`), naemlich das
  // gesetzte Flag. Bis 24.09.2026 stand hier `has_gyro || placement === "board"`, die
  // Tabelle erschien also bei JEDER Aufnahme mit Kreisel. Jans Befund an Session A: „aber (Fall 2026-09-24-e)
  // https://pumpfoil.org/sessions/<Session A> ist doch schon umgestellt oder nicht? ich sehe
  // ‚attitude per run‘ als tabelle" — war sie nicht, die Bedingung war zu weit.
  //
  // Warum das nicht nur unsauber, sondern falsch war: ohne feste Montage misst das Handy
  // den FAHRER und nicht das Brett (s. Kopf von analysis/lage.py). Nick- und Rollwinkel
  // aus einer Hosentasche sind keine Aussage ueber das Brett — die Animation war deshalb
  // immer schon auf `board` beschraenkt, die Tabelle daneben nicht.
  const hatLagedaten = session?.placement === "board";
  useEffect(() => {
    if (!session?.id || !hatLagedaten) { setLaufKennz([]); return; }
    let weg = false;
    api.boardAttitude(session.id, { nurLaeufe: true, token })
      .then((d) => { if (!weg) setLaufKennz(d.ok ? (d.laeufe ?? []) : []); })
      .catch(() => { if (!weg) setLaufKennz([]); });
    return () => { weg = true; };
  }, [session?.id, hatLagedaten, token]);
  const zeigerRaf = useRef(0);
  const zeigerZuletzt = useRef(0);

  /**
   * Rand um eine Auswahl in der Lage-Ansicht, in Sekunden.
   *
   * EINE Zahl fuer Karte, Wiedergabe und Kurven — sie geht auch als `pad_s` an den Endpunkt.
   * Liefen die drei mit verschiedenen Raendern, zeigte die Karte wieder etwas anderes als die
   * Kurven, und genau das hat heute schon einmal den Abspielzeiger auseinandergetrieben.
   *
   * NUR in der Lage-Ansicht: an einer normalen Session soll „Lauf auswaehlen und abspielen"
   * unveraendert genau den Lauf zeigen.
   */
  const LAGE_RAND_S = 20;   // 10 waren Jan zu wenig (21.09.)

  // Zeitfenster des ausgewaehlten Startversuchs in Session-ms — eine Quelle fuer Karte,
  // Wiedergabe und Lage-Ansicht, damit die drei nie auseinanderlaufen koennen.
  const versuchFenster = useMemo<[number, number] | null>(() => {
    const v = selectedAttempt != null ? attemptSegs?.[selectedAttempt] : null;
    return v ? [v.t_start_ms, v.t_start_ms + v.duration_s * 1000] : null;
  }, [selectedAttempt, attemptSegs]);

  const playTimeline = useMemo<number[]>(() => {
    const gj = session?.analysis?.track_geojson;
    if (!gj) return [];
    const n = gj.geometry.coordinates.length;
    const segs = session?.analysis?.segments ?? [];
    const push = (s: any, out: number[]) => {
      for (let i = s.i_start; i <= s.i_end && i < n; i++) out.push(i);
    };
    // Track-Punkte in einem Zeitfenster (Session-ms) — fuer Auswahlen MIT Rand.
    const imFenster = (va: number, vb: number): number[] => {
      const a: number[] = [];
      for (let i = 0; i < n; i++) { const t = indexZuSessionMs(i); if (t >= va && t <= vb) a.push(i); }
      return a;
    };
    const randMs = zeigeLage ? LAGE_RAND_S * 1000 : 0;
    if (selectedRun != null && segs[selectedRun]) {
      const g: any = segs[selectedRun];
      if (randMs && g.i_start != null && g.i_end != null) {
        // Jan, 21.09.: „das Abspielen soll aber auch diese Vor-/Nach-Zeit mitnehmen."
        const a = imFenster(indexZuSessionMs(g.i_start) - randMs, indexZuSessionMs(g.i_end) + randMs);
        if (a.length >= 2) return a;
      }
      const a: number[] = []; push(g, a); return a;
    }
    // Ausgewaehlter STARTVERSUCH: die Track-Punkte in seinem Zeitfenster abspielen (Jan, 21.09.:
    // er will die Versuche fuer ein Praesentationsvideo mit den Grafiken zusammen abspielen).
    // Versuche haben keine `i_start`/`i_end` — sie kommen als Zeiten aus `/attempts` —, deshalb
    // hier ueber die Zeitachse zurueckgesucht. Liegt der Versuch ausserhalb des Zuschnitts, ist
    // er im Track gar nicht enthalten; dann bleibt die Liste leer und die Wiedergabe zeigt
    // nichts — genau das passiert an #9484, solange der kaputte Zuschnitt steht.
    if (versuchFenster) {
      const a = imFenster(versuchFenster[0] - randMs, versuchFenster[1] + randMs);
      if (a.length >= 2) return a;
    }
    if (segs.length) {
      const a: number[] = []; zeitfolge(segs).forEach((k) => push(segs[k], a));
      // Aufstieg und Abfahrt teilen sich am Gipfel Punkte: keinen zweimal
      return segs.some(istAufstieg) ? [...new Set(a)].sort((x, y) => x - y) : a;
    }
    return Array.from({ length: n }, (_, i) => i);
  }, [session, selectedRun, versuchFenster, indexZuSessionMs, zeigeLage]);

  /**
   * Die Karte bis zu einer Zeit zeichnen (Jan, 21.09.: „wenn ich in den Lage-Bildern mit der
   * Maus rumfahre, dann will ich das auch die GPS-Ansicht genau bis dahin angezeigt wird").
   *
   * Der Abspielmodus IST die Teilstrecken-Anzeige — deshalb schaltet das Ueberfahren ihn ein
   * und pausiert. Absichtlich ohne Zuruecksetzen beim Verlassen: ein zurueckspringender Track
   * waere unruhiger als einer, der stehen bleibt.
   *
   * ZWEIFACH gedrosselt, und das mit Absicht: der Karten-Effekt baut die Spur KOMPLETT neu auf
   * (ein Segment je GPS-Punkt). Ein Bildaufbau allein wuerde das bei 60 Mausereignissen pro
   * Sekunde 60-mal tun — bei 568 Punkten geht das, bei einer Zwei-Stunden-Aufnahme mit
   * Tausenden nicht mehr. Darum zusaetzlich ein Mindestabstand von 50 ms (rund 20 Aktualisierungen
   * je Sekunde); fluessig genug fuers Auge, und die Last bleibt gedeckelt.
   */
  const zeigeZeitAufKarte = useCallback((tMs: number | null) => {
    if (tMs == null || !playTimeline.length) return;
    const jetzt = performance.now();
    if (jetzt - zeigerZuletzt.current < 50) return;
    zeigerZuletzt.current = jetzt;
    cancelAnimationFrame(zeigerRaf.current);
    zeigerRaf.current = requestAnimationFrame(() => {
      let best = 0, bestAbw = Infinity;
      for (let k = 0; k < playTimeline.length; k++) {
        const abw = Math.abs(indexZuSessionMs(playTimeline[k]) - tMs);
        if (abw < bestAbw) { bestAbw = abw; best = k; }
      }
      playheadRef.current = best;
      setPlayMode(true); setPlaying(false); setPlayStarted(true);
      setZeigerTick((n) => n + 1);
    });
  }, [playTimeline, indexZuSessionMs]);

  /**
   * Schieberegler unter der Wiedergabe (Feedback eines Nutzers, 05.11.2026: „ein Schieberegler … dass man genau durch
   * die Maus steuern kann, wo man sich zu welchem Zeitpunkt befunden hat"). `anteil` 0…1 auf der ABSPIEL-Zeitachse,
   * also genau wie der Balken vorher. Laeuft die Wiedergabe, laeuft sie ab der neuen Stelle weiter; pausiert bleibt sie
   * stehen. Gedrosselt wie das Ueberfahren der Lage-Kurven (der Karten-Effekt baut die Spur neu auf).
   */
  const springeAufAnteil = useCallback((anteil: number) => {
    const spielT = spielTRef.current;
    if (spielT.length < 2) return;
    const dauer = spielT[spielT.length - 1] || 1;
    const e = Math.min(Math.max(anteil, 0), 1) * dauer;
    let lo = 0, hi = spielT.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (spielT[m] <= e) lo = m + 1; else hi = m; }
    const k = Math.max(0, lo - 1);
    const w = (spielT[k + 1] ?? spielT[k]) - spielT[k];
    playheadRef.current = Math.min(k + (w > 0 ? (e - spielT[k]) / w : 0), spielT.length - 1);
    setProgress(e / dauer);
    const jetzt = performance.now();
    if (jetzt - zeigerZuletzt.current < 50) return;
    zeigerZuletzt.current = jetzt;
    cancelAnimationFrame(zeigerRaf.current);
    zeigerRaf.current = requestAnimationFrame(() => setZeigerTick((n) => n + 1));
  }, []);

  // Wechselt die Timeline (Lauf-Auswahl/Session), Wiedergabe zurücksetzen.
  useEffect(() => {
    playheadRef.current = 0; setProgress(0); setPlayTMs(null);
    setPlaying(false); setPlayMode(false); setPlayStarted(false);
  }, [playTimeline]);

  // Beim Abspielen der GANZEN Session: welcher Lauf läuft gerade? (fürs Ring-Highlight unten).
  const playRunIdx = useMemo(() => {
    if (!playMode || selectedRun != null) return null;
    const segs = session?.analysis?.segments ?? [];
    if (!segs.length || playTimeline.length < 2) return null;
    const ci = playTimeline[Math.min(Math.floor(progress * (playTimeline.length - 1)), playTimeline.length - 1)];
    const idx = segs.findIndex((sg: any) => ci >= sg.i_start && ci <= sg.i_end);
    return idx >= 0 ? idx : null;
  }, [playMode, selectedRun, progress, playTimeline, session]);

  const togglePlay = () => {
    if (playTimeline.length < 2) return;
    setPlayStarted(true);   // ab jetzt Tempo/Timeline/Werte-Controls zeigen
    if (!playMode) {
      if (playheadRef.current >= playTimeline.length - 1) { playheadRef.current = 0; setProgress(0); }
      setPlayMode(true); setPlaying(true); return;
    }
    if (playing) { setPlaying(false); return; }              // Pause
    if (playheadRef.current >= playTimeline.length - 1) { playheadRef.current = 0; setProgress(0); }
    setPlaying(true);                                         // Fortsetzen / Neu
  };
  const stopPlay = () => {
    setPlaying(false); setPlayMode(false);
    playheadRef.current = 0; setProgress(0); posMarkerRef.current = null; setReadout(null);
  };

  // coords-Index (aus der Play-Timeline) -> ms ab Session-Start, via Lauf-Segment-Interpolation.
  const ciToMs = (ci: number): number | null => {
    const segs = session?.analysis?.segments ?? [];
    for (const s of segs) {
      if (ci >= s.i_start && ci <= s.i_end) {
        const span = s.i_end - s.i_start;
        const f = span > 0 ? (ci - s.i_start) / span : 0;
        return Math.round(s.t_start_ms + f * (s.t_end_ms - s.t_start_ms));
      }
    }
    return null;
  };

  // Beim Betreten des Tap-Modus (bzw. Lauf-Wechsel): gespeicherte Durchläufe zählen.
  // Der Tap-Puffer bleibt LEER — jeder Durchlauf wird frisch getappt und als neuer Take gespeichert.
  useEffect(() => {
    if (!tagMode || !session) return;
    setTaps([]); setCmp(null);
    api.getPumpTruth(session.id, selectedRun).then((r) => setTakeCount(r.takes.length)).catch(() => {});
  }, [tagMode, session?.id, selectedRun]); // eslint-disable-line react-hooks/exhaustive-deps

  // Einen Tap aufnehmen: aktuelle (Float-)Playhead-Position -> ms. WICHTIG: die Nachkommastelle
  // zwischen zwei GPS-Punkten interpolieren, NICHT runden — sonst wäre die Tap-Zeit auf das
  // 1-Hz-GPS-Raster (±0,5 s) gequantelt und Offset/Jitter zwischen Takes verschwänden künstlich.
  const recordTap = () => {
    if (!playTimeline.length) return;
    const f = Math.min(Math.max(playheadRef.current, 0), playTimeline.length - 1);
    const i0 = Math.floor(f);
    const i1 = Math.min(i0 + 1, playTimeline.length - 1);
    const ms0 = ciToMs(playTimeline[i0]);
    if (ms0 == null) return;
    const ms1 = ciToMs(playTimeline[i1]);
    const ms = ms1 == null ? ms0 : Math.round(ms0 + (f - i0) * (ms1 - ms0));
    setTaps((prev) => [...prev, ms].sort((a, b) => a - b));
  };

  // Play mit 3-2-1-Countdown starten (Zeit, um das Video synchron zu starten).
  const startTagPlay = () => {
    if (playTimeline.length < 2 || countdown > 0) return;
    playheadRef.current = 0; setProgress(0); setPlayMode(true); setPlaying(false);
    let c = 3; setCountdown(c);
    const iv = setInterval(() => {
      c -= 1;
      if (c <= 0) { clearInterval(iv); setCountdown(0); setPlayMul(1); setPlaying(true); }
      else setCountdown(c);
    }, 1000);
  };

  // Aktuellen Durchlauf als NEUEN Take speichern (hängt an, überschreibt nichts) -> Puffer leeren.
  const saveTaps = () => {
    if (!session || !taps.length) return;
    api.savePumpTruth(session.id, taps, selectedRun).then((r) => {
      setTakeCount(r.n_takes); setTaps([]);
      setTapSaved(t("sd.tapSavedTake", { take: r.take, saved: r.saved }));
      setTimeout(() => setTapSaved(""), 3000);
    }).catch(() => setTapSaved("!"));
  };

  const runCompare = () => {
    if (!session) return;
    api.comparePumpTruth(session.id, selectedRun).then(setCmp).catch(() => setCmp(null));
  };

  // Alle gespeicherten Durchläufe dieses Laufs verwerfen (Bestätigung).
  const clearTakes = () => {
    if (!session || !takeCount) return;
    if (!window.confirm(t("sd.tapDeleteConfirm", { n: takeCount }))) return;
    api.deletePumpTruth(session.id, selectedRun).then(() => {
      setTakeCount(0); setCmp(null); setTaps([]); setTapSaved("");
    }).catch(() => {});
  };

  // Leertaste = Tap (nur im Tap-Modus, nicht in Eingabefeldern).
  useEffect(() => {
    if (!tagMode) return;
    const onKey = (e: KeyboardEvent) => {
      const tgt = e.target as HTMLElement;
      if (tgt && /^(INPUT|TEXTAREA|SELECT)$/.test(tgt.tagName)) return;
      if (e.code === "Space") { e.preventDefault(); recordTap(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tagMode, playTimeline]); // eslint-disable-line react-hooks/exhaustive-deps

  // Beschriftung: Eingabewert bei Session-Wechsel initialisieren.
  useEffect(() => { setCap(session?.caption ?? ""); }, [session?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const saveCaption = () => {
    if (!session) return;
    const v = cap.trim();
    setEditingCap(false);
    if (v === (session.caption ?? "")) return;
    api.updateSessionMeta(session.id, { caption: v }).then(uebernehmen).catch(() => {});
  };

  // „Keine einzige Position" heisst: die Analyse ist gelaufen (sonst wuesste man es noch nicht),
  // und die Spur ist leer. NICHT dasselbe wie „keine Laeufe erkannt" — dort gibt es eine Spur.
  const ohneOrtung =
    !!session?.analysis &&
    (session.analysis.track_geojson?.geometry?.coordinates?.length ?? 0) === 0;
  const ohneKarte = ohneOrtung || istSeil;
  // Ersatzzeichnung der Plattform (Federation, 03.12.2026): statt der Karte bzw. umschaltbar darueber
  const ersatz = useErsatzbild(session);
  // Herkunft + Geraet (Federation Stufe 1, 03.12.2026): fester Satz im Uhr-Abzeichen, z. B. „Aufgenommen mit X auf Y"
  const nennung = useNennung(session);
  const nennungText = useNennungText(nennung);
  const ft = useFt();   // Federation-Woerterbuch
  const fedNetz = useFedEvents();   // Netz ruht: keine „zaehlt im Netz"-Vermerke
  const geraetLabel = nennung?.geraet || session?.device_label;

  // Karte initialisieren (einmal je Session).
  useEffect(() => {
    if (!session?.analysis?.track_geojson || !mapRef.current) return;
    const coords: [number, number][] = glatteSpur(
      session.analysis.track_geojson.geometry.coordinates.map((c: [number, number]) => [c[1], c[0]]));
    if (coords.length === 0) return;
    if (!mapObj.current) {
      mapObj.current = L.map(mapRef.current, { zoomControl: false, maxZoom: 22 });
      L.control.zoom({ position: "bottomright" }).addTo(mapObj.current);
      // Dezente Maßstabsleiste (Nutzer-Wunsch: bei fremden Spots fehlt das Größengefühl).
      L.control.scale({ imperial: false, maxWidth: 100 }).addTo(mapObj.current);
      basiskarten(mapObj.current, kartenTexte(t), { maxZoom: 22 });
      // Eigene Panes über den Track-Linien (overlayPane z=400): Pump-Marker + die
      // bewegte Position bleiben so immer sichtbar, egal in welcher Reihenfolge die
      // Linien gezeichnet werden.
      // Startversuche ueber die Laeufe (Jan, 02.09.): ihre Linien sind duenner, ein Lauf
      // verdeckt sie sonst — umgekehrt stoert es nicht. Eigene Ebene statt Zeichenreihenfolge:
      // die Laeufe werden an mehreren Stellen neu gezeichnet (u. a. beim Abspielen), auf die
      // Reihenfolge ist also kein Verlass. Unter den Pumps (640), ueber dem Track.
      mapObj.current.createPane("attemptPane"); mapObj.current.getPane("attemptPane")!.style.zIndex = "630";
      mapObj.current.createPane("pumpPane"); mapObj.current.getPane("pumpPane")!.style.zIndex = "640";
      mapObj.current.createPane("posPane"); mapObj.current.getPane("posPane")!.style.zIndex = "650";
      trackLayer.current = L.layerGroup().addTo(mapObj.current);
    }
    // EINMAL je Session einpassen — was die Ueberschrift immer behauptet hat, der Code aber nicht
    // hielt: die Abhaengigkeit ist `[session]`, und bei einer laufenden Aufnahme kommt alle paar
    // Sekunden ein neues Objekt. Jedes Mal sprang die Ansicht zurueck, mitten hinein, waehrend
    // jemand einen Lauf ansah (Nutzermeldung 14.09.). Wer selbst gezoomt hat, behaelt das jetzt;
    // fuer den Blick auf die ganze Strecke gibt es die Lauf-Auswahl, die bewusst einpasst.
    const sessKey = session.fed_uuid ?? session.id;      // Partner-Sessions haben id 0, ihre Kennung ist fed_uuid
    if (gefittetFuer.current !== sessKey) {
      gefittetFuer.current = sessKey;
      mapObj.current.fitBounds(L.latLngBounds(coords), { padding: [24, 24] });
    }
    setTimeout(() => mapObj.current?.invalidateSize(), 100);
  }, [session]);

  // Track (neu) einfärben bei Moduswechsel / Lauf-Auswahl.
  useEffect(() => {
    const map = mapObj.current;
    const lg = trackLayer.current;
    if (!map || !lg || !session?.analysis?.track_geojson) return;
    if (playMode) return;   // im Wiedergabe-Modus übernimmt der Play-Effekt das Zeichnen
    // Autoskala hinkt beim Laufwechsel einen Render hinterher (State) → diesen Stale-Pass
    // überspringen; der Folge-Render zeichnet direkt mit der korrekten Skala (kein Farb-Blitzer).
    if (autoScaleOn && (colorMode === "speed" || colorMode === "glides")) {
      const r = computeAutoRange();
      if (r && (r[0] !== speedMin || r[1] !== speedMax)) return;
    }
    lg.clearLayers();
    const gj = session.analysis.track_geojson;
    // nur fuer die Anzeige geglaettet, gleiche Laenge/Index (lib/spurGlatt.ts)
    const coords: [number, number][] = glatteSpur(gj.geometry.coordinates.map((c: [number, number]) => [c[1], c[0]]));
    const speeds: number[] = gj.properties?.speeds?.[win] ?? gj.properties?.speeds_mps ?? [];
    const hr: (number | null)[] = gj.properties?.hr ?? [];
    const phz: (number | null)[] = gj.properties?.pump_hz ?? [];

    // Nur die Foiling-Läufe zeichnen — Nicht-Foiling wird komplett ausgeblendet.
    const segs = session.analysis.segments ?? [];
    // Ohne erkannte Foiling-Läufe (z. B. GPS-only / grobes FIT-GPS, oder Accel-Session
    // wo der Detektor nichts fand wie #427-Glide): die KOMPLETTE GPS-Spur speed-gefärbt
    // zeichnen, damit man die Fahrt trotzdem sieht. Große Lückenschwelle für grobe Trackpoints.
    if (segs.length === 0) {
      // Leistung (21.12.2026, Session C: Handy 4,8 h ohne Lauf, 13 849 Punkte -> je Punktpaar eine SVG-Linie, Ziehen und
      // Zoomen hingen auf einem M1): wie bei „Ganze Fahrt" Canvas statt SVG, gleiche Farben hintereinander als EINE Linie.
      const leinwand = L.canvas({ padding: 0.5 });
      let linie: L.LatLngExpression[] = [];
      let farbe = "";
      const zeichnen = () => {
        if (linie.length >= 2) L.polyline(linie, { color: farbe, weight: 5, opacity: 0.95, interactive: false, renderer: leinwand }).addTo(lg);
        linie = [];
      };
      for (let i = 0; i < coords.length - 1; i++) {
        if (map.distance(coords[i], coords[i + 1]) > 200) { zeichnen(); continue; }
        let color: string;
        if (colorMode === "optimal") color = optimalColor((speeds[i + 1] ?? 0) * 3.6, optimalKmh ?? 0);
        else if (colorMode === "pump") { const v = phz[i + 1]; const [lo, hi] = pumpRange; color = v == null ? "#64748b" : rampColor((v - lo) / Math.max(hi - lo, 1e-6)); }
        else if (colorMode === "hr") color = hrColor(hr[i + 1], hrRange);
        else color = speedColor((speeds[i + 1] ?? 0) * 3.6, speedMin, speedMax);
        if (color !== farbe || !linie.length) { zeichnen(); farbe = color; linie = [coords[i]]; }
        linie.push(coords[i + 1]);
      }
      zeichnen();
      if (coords.length) {
        L.circleMarker(coords[0], { radius: 5, color: "#052e16", weight: 1.5, fillColor: "#22c55e", fillOpacity: 1 }).addTo(lg);
        L.circleMarker(coords[coords.length - 1], { radius: 5, color: "#450a0a", weight: 1.5, fillColor: "#ef4444", fillOpacity: 1 }).addTo(lg);
      }
    }
    // Gewerteter Sprint-Abschnitt als breites Magenta-Band UNTER dem Track (Jan, 11.11.2026: die gewaehlte Faerbung —
    // Tempo, Puls … — soll nicht ueberdeckt werden). Vor den Laeufen gezeichnet = darunter.
    const sprintPkte: L.LatLngExpression[] = [];
    if (sprintHL) {
      for (let i = 0; i < coords.length; i++) {
        const tm = indexZuSessionMs(i);
        if (tm >= sprintHL.a - 500 && tm <= sprintHL.b + 500) sprintPkte.push(coords[i]);
      }
      if (sprintPkte.length >= 2) {
        // Leichter (Jan, 11.11.2026: „etwas zu dick/viel"): ohne dunklen Rand, schmaler, halbtransparent.
        // Weiss statt Lila (Jan, 11.11.2026: „probier mal weiss").
        L.polyline(sprintPkte, { color: "#ffffff", weight: 11, opacity: 0.85, interactive: false, lineCap: "round" }).addTo(lg);
      }
    }
    // Sprint-Ebene (s. sprintEbene): je Lauf das beste Fenster als weisses Band UNTER der Spur, wie der Event-Sprint.
    const ebenePkte: { idx: number; pk: L.LatLngExpression[] }[] = [];
    if (sprintEbeneDaten) {
      sprintEbeneDaten.forEach((f, idx) => {
        if (selectedRun != null && idx !== selectedRun) return;
        const pk: L.LatLngExpression[] = [];
        for (let i = 0; i < coords.length; i++) {
          const tm = indexZuSessionMs(i);
          if (tm >= f.a - 500 && tm <= f.b + 500) pk.push(coords[i]);
        }
        if (pk.length >= 2) {
          L.polyline(pk, { color: "#ffffff", weight: 11, opacity: 0.85, interactive: false, lineCap: "round" }).addTo(lg);
          ebenePkte.push({ idx, pk });
        }
      });
    }
    segs.forEach((seg: any, idx: number) => {
      // Inaktive Läufe nur grau + transparent (nicht farbig), wenn einer aktiv ist.
      const dim = selectedRun != null && idx !== selectedRun;
      for (let i = seg.i_start; i < seg.i_end; i++) {
        // Innerhalb eines Laufs IMMER durchgehend, GPS-Luecken als Kurve (lib/kurve.ts)
        const linie = abschnitt(coords, i, seg.i_start, seg.i_end, map.distance(coords[i], coords[i + 1]));
        let color: string;
        if (dim) {
          color = "#64748b";
        } else if (showGlides && gleitenMoeglich) {
          // Wie bei den Carves (Jan, 03.10.2026): Track dezent grau, nur die Gleitphasen farbig.
          color = "#334155";
        } else if (colorMode === "speed") {
          color = speedColor((speeds[i + 1] ?? 0) * 3.6, speedMin, speedMax);
        } else if (colorMode === "optimal") {
          color = optimalColor((speeds[i + 1] ?? 0) * 3.6, optimalKmh ?? 0);
        } else if (colorMode === "pump") {
          const v = phz[i + 1];
          const [lo, hi] = pumpRange;
          color = v == null ? "#64748b" : rampColor((v - lo) / Math.max(hi - lo, 1e-6));
        } else if (colorMode === "turns") {
          // Basis-Track dezent grau — die Carves kommen als feine 25-Hz-Bögen darüber (unten).
          color = "#334155";
        } else if (colorMode === "welle") {
          // Surffoil: auf der Welle magenta, Rauspumpen orange (Zeitfenster der erkannten Wellen)
          const ms = indexZuSessionMs(i);
          color = wellenFenster.some(([a, b]) => ms >= a && ms <= b) ? WELLE_FARBE : PUMP_RAUS_FARBE;
        } else {
          const v = hr[i + 1];
          const [lo, hi] = hrRange;
          color = v == null ? "#64748b" : rampColor((v - lo) / Math.max(hi - lo, 1));
        }
        L.polyline(linie, { color, weight: dim ? 3 : 5, opacity: dim ? 0.35 : 0.95 })
          .on("click", () => setSelectedRun((p) => (p === idx ? null : idx)))
          .addTo(lg);
      }
      // Start (grün) & Ende (rot) nur für den aktiven Lauf. start_pt/end_pt = [lon, lat].
      // NICHT in der Ansicht „Ganze Fahrt" (Wind/eFoil), ausser ein Lauf ist ausgewaehlt: dort sind
      // Lauf-Anfang/-Ende Pumpfoil-Begriffe, jede abgesetzte Halse waere ein rotes Ende (Jan, 19.10.2026).
      if (!dim && (!zeigeGanz || selectedRun != null)) {
        const startLL = seg.start_pt ? [seg.start_pt[1], seg.start_pt[0]] : coords[seg.i_start];
        const endLL = seg.end_pt ? [seg.end_pt[1], seg.end_pt[0]] : coords[seg.i_end];
        if (startLL)
          L.circleMarker(startLL as [number, number], {
            radius: 5, color: "#052e16", weight: 1.5, fillColor: "#22c55e", fillOpacity: 1,
          }).addTo(lg);
        if (endLL)
          L.marker(endLL as [number, number], {
            icon: L.divIcon({
              className: "",
              html: '<div style="width:10px;height:10px;background:#ef4444;border:1.5px solid #450a0a;border-radius:1px"></div>',
              iconSize: [10, 10],
              iconAnchor: [5, 5],
            }),
            interactive: false,
          }).addTo(lg);
      }
    });
    // Wind-Sportarten (Profil karte="ganz", Schalter „Ganze Fahrt"): auch die Stuecke AUSSERHALB der
    // Laeufe zeichnen, gefaerbt wie die Laeufe (Jan, 19.10.2026: „ganze fahrt soll entsprechend anders
    // einfaerben"). Langsame Stuecke — Stuerze, Wasserstarts, Paddeln — erscheinen so blau statt als
    // Luecke; vorher grau unter den Laeufen, auf dem Satellitenbild kaum zu sehen (Session A: 46 % der (Fall 2026-10-19-s)
    // Punkte ausserhalb der Laeufe, aber nur 13,8 km). Ist ein Lauf ausgewaehlt, bleiben sie gedimmt.
    // NACH den Laeufen gezeichnet, also obendrauf: die langsamen Stuecke liegen fast alle an Lauf-Anfang
    // und -Ende, unter den Laeufen und den Start-/Ziel-Marken waren sie nicht zu sehen.
    // Leistung (24.10.2026, Session B: iPhone 7,4 h, ~24 000 Punkte ausserhalb der Laeufe -> je Punktpaar eine SVG-Linie,
    // Zoomen haengte): Canvas statt SVG, und aufeinanderfolgende Stuecke gleicher Farbe als EINE Linie.
    if (zeigeGanz && segs.length > 0) {
      const imLauf = new Uint8Array(coords.length);
      segs.forEach((g: any) => { for (let k = g.i_start; k <= g.i_end && k < coords.length; k++) imLauf[k] = 1; });
      const leinwand = L.canvas({ padding: 0.5 });
      const opts = { weight: 4, opacity: selectedRun != null ? 0.35 : 0.9, interactive: false, renderer: leinwand };
      let linie: L.LatLngExpression[] = [];
      let farbe = "";
      const zeichnen = () => {
        if (linie.length >= 2) L.polyline(linie, { ...opts, color: farbe }).addTo(lg);
        linie = [];
      };
      for (let i = 0; i < coords.length - 1; i++) {
        if ((imLauf[i] && imLauf[i + 1]) || map.distance(coords[i], coords[i + 1]) > 200) {
          zeichnen();   // gehoert zu einem Lauf (kommt farbig darueber) bzw. GPS-Sprung
          continue;
        }
        let color: string;
        if (selectedRun != null) color = "#64748b";
        else if (colorMode === "optimal") color = optimalColor((speeds[i + 1] ?? 0) * 3.6, optimalKmh ?? 0);
        else if (colorMode === "hr") color = hrColor(hr[i + 1], hrRange);
        else if (colorMode === "turns" || colorMode === "glides" || colorMode === "welle") color = "#334155";
        else color = speedColor((speeds[i + 1] ?? 0) * 3.6, speedMin, speedMax);
        if (color !== farbe || !linie.length) {
          zeichnen();
          farbe = color;
          linie = [coords[i]];
        }
        linie.push(coords[i + 1]);
      }
      zeichnen();
    }
    // SUP (20.10.2026): Paddle-up-Sprints bernsteinfarben (ganze Fahrt) bzw. in der gewaehlten Faerbung
    // (nur Foil), immer mit der Versuchsnummer aus der Tabelle.
    // Ein/aus wie die anderen Ebenen (Nutzermeldung 08.12.2026: das Orange verdeckte die Tempo-Faerbung).
    if (paddel?.versuche?.length && selectedRun == null && showPaddel) {
      paddel.versuche.forEach((v, i) => {
        const ln = v.linie ?? [];
        if (ln.length >= 2) {
          if (zeigeGanz || !coords.length) {
            L.polyline(ln, { color: "#f59e0b", weight: 6, opacity: 0.9, interactive: false }).addTo(lg);
          } else {
            // Ansicht „nur Foil" (Jan, 20.10.2026): der Sprint in der gewaehlten Faerbung (Tempo, Puls, …)
            // statt bernsteinfarben. Die Punkte kommen aus derselben GPS-Spur -> naechsten Track-Punkt suchen.
            const idx = ln.map(([la, lo]) => {
              let best = 0, bd = Infinity;
              for (let k = 0; k < coords.length; k++) {
                const d = (coords[k][0] - la) ** 2 + (coords[k][1] - lo) ** 2;
                if (d < bd) { bd = d; best = k; }
              }
              return best;
            });
            for (let k = 0; k < ln.length - 1; k++) {
              const j = idx[k + 1];
              const color = colorMode === "optimal" ? optimalColor((speeds[j] ?? 0) * 3.6, optimalKmh ?? 0)
                : colorMode === "hr" ? hrColor(hr[j], hrRange)
                : colorMode === "turns" || colorMode === "glides" || colorMode === "welle" ? "#334155"
                : speedColor((speeds[j] ?? 0) * 3.6, speedMin, speedMax);
              L.polyline([ln[k], ln[k + 1]], { color, weight: 6, opacity: 0.95, interactive: false }).addTo(lg);
            }
          }
        }
        if (ln.length) {
          L.marker(ln[0], { interactive: false, icon: L.divIcon({ className: "",
            html: `<div style="background:#f59e0b;color:#0f172a;border-radius:9999px;font:600 11px/18px system-ui;width:18px;height:18px;text-align:center">${i + 1}</div>`,
            iconSize: [18, 18], iconAnchor: [9, 9] }) }).addTo(lg);
        }
      });
    }
    // Wake thief (20.10.2026): Wellenstuecke als breites, halbdurchsichtiges Band ueber dem Track.
    // Wellen und Kurven ueber die ZEIT an die gezeichnete Spur haengen (Jan, 28.11.2026: „gehoeren die turns wirklich zu
    // dem run?"): die Roh-GPS-Positionen liegen neben der geglaetteten Spur, und ein Abstandstest zog Kurven fremder
    // Laeufe heran. Jetzt: Zeitfenster des gewaehlten Laufs filtern, Position = Spurpunkt zur selben Zeit.
    const msZuIdx = (ms: number): number => {
      let lo = 0, hi = coords.length - 1;
      while (lo < hi) { const m = (lo + hi) >> 1; if (indexZuSessionMs(m) < ms) lo = m + 1; else hi = m; }
      return lo > 0 && ms - indexZuSessionMs(lo - 1) < indexZuSessionMs(lo) - ms ? lo - 1 : lo;
    };
    const laufSg = selectedRun != null ? segs[selectedRun] : null;
    const laufMs: [number, number] = laufSg ? [indexZuSessionMs(laufSg.i_start), indexZuSessionMs(laufSg.i_end)] : [-Infinity, Infinity];
    if (colorMode !== "welle" && showWellen) {
      // hinter der Tempo-/Puls-Faerbung (Jan, 28.11.2026): nur der Rand des Bands schaut hervor
      const band = (ln: [number, number][]) =>
        ln.length >= 2 && L.polyline(ln, { color: WELLE_FARBE, weight: 12, opacity: 0.6, interactive: false }).addTo(lg).bringToBack();
      if (wellePumpen?.linien?.length) {
        if (selectedRun == null) wellePumpen.linien.forEach(band);   // Wake thief: Linien ohne Zeit, nur bei allen Laeufen
      } else if (wellenFenster.length && coords.length) {
        wellenFenster.forEach(([a, b]) => {
          const a2 = Math.max(a, laufMs[0]), b2 = Math.min(b, laufMs[1]);
          if (b2 > a2) band(coords.slice(msZuIdx(a2), msZuIdx(b2) + 1));
        });
      }
    }
    // Wenden (violett) und Halsen (orange); voll = auf dem Foil durchgefahren, hohl = abgesetzt/gestuerzt.
    if (manoever?.items?.length && selectedRun == null && showManoever) {
      manoever.items.forEach((mv) => {
        const p = coords[mv.i];
        if (!p) return;
        const farbe = mv.typ === "wende" ? "#a855f7" : "#f97316";
        L.circleMarker(p, { radius: 5, color: farbe, weight: 2, fillColor: farbe, fillOpacity: mv.durch ? 0.95 : 0, interactive: false }).addTo(lg);
      });
    }
    // Surffoil: Kurven auf der Welle wie Wenden/Halsen beim Wind (Bottom-Turn violett, Cutback rot, sonst grau)
    if (welleOzean?.kurven_liste?.length && showKurven) {
      welleOzean.kurven_liste.filter((k) => k.t_ms >= laufMs[0] && k.t_ms <= laufMs[1]).forEach((k) => {
        const farbe = WELLEN_KURVE_FARBE[k.typ] ?? "#94a3b8";
        const name = k.typ === "bottom" ? t("sd.legBottom") : k.typ === "cutback" ? t("sd.legCutback") : t("sd.legTurn");
        L.circleMarker(coords[msZuIdx(k.t_ms)] ?? [k.lat, k.lon], { radius: 5, color: farbe, weight: 2, fillColor: farbe, fillOpacity: 0.95 })
          .bindTooltip(`${name} · ${k.winkel}°`).addTo(lg);
      });
    }
    // Sprint-Ebene: Endpunkte ueber der Spur (Wert im Tooltip), Schild mit dem Wert nur fuer den gewaehlten Lauf.
    if (sprintEbene && sprintEbeneDaten) {
      const kzInfo = kennzahl(sprintEbene);
      for (const { idx, pk } of ebenePkte) {
        const wert = sprintEbeneDaten.get(idx)!.wert;
        for (const pt of [pk[0], pk[pk.length - 1]])
          L.circleMarker(pt, { radius: 5, color: "#ffffff", weight: 2, fillColor: "#c026d3", fillOpacity: 1 })
            .bindTooltip(`${t("sd.run")} ${idx + 1} · ${kzInfo.fmt(wert)}`).addTo(lg);
        if (selectedRun != null)
          L.tooltip({ permanent: true, direction: "top", className: "sprint-schild", offset: [0, -10] })
            .setLatLng(pk[Math.floor(pk.length / 2)]).setContent(kzInfo.fmt(wert)).addTo(lg);
      }
    }
    // Gewerteter Sprint-Abschnitt (s. sprintHL): Start/Ende-Punkte + Schild UEBER dem Track (das Band liegt darunter).
    if (sprintPkte.length >= 2) {
      for (const pt of [sprintPkte[0], sprintPkte[sprintPkte.length - 1]])
        L.circleMarker(pt, { radius: 5, color: "#ffffff", weight: 2, fillColor: "#c026d3", fillOpacity: 1 }).addTo(lg);
      L.tooltip({ permanent: true, direction: "top", className: "sprint-schild", offset: [0, -10] })
        .setLatLng(sprintPkte[Math.floor(sprintPkte.length / 2)])
        .setContent(sprintHL!.kz === "sprint_60s" ? "60 s" : `${sprintHL!.kz.replace("sprint_", "").replace("m", "")} m`)
        .addTo(lg);
    }
    // Gewaehlter Carve/Schwung (Liste unter der Karte, 06.12.2026): breites Lila-Band UNTER seinem Bogen.
    if (carveSel != null && carveData?.arcs?.[carveSel]?.length) {
      L.polyline(carveData.arcs[carveSel].map((p) => [p[0], p[1]] as L.LatLngExpression),
        { color: "#d946ef", weight: 15, opacity: 0.6, interactive: false, lineCap: "round" }).addTo(lg);
    }
    // Carves als feine 25-Hz-Bögen (Catmull-Rom-geglättet) über dem grauen Basis-Track.
    // Jedes Teilstück nach seiner Kurvenlage-g eingefärbt -> Verlauf feiner als GPS-Punkt.
    if (colorMode === "turns" && carveData?.arcs) {
      carveData.arcs.forEach((arc, ci) => {
        // Bei Einzel-Lauf-Auswahl nur die Carves DIESES Laufs zeigen (Arc ci ↔ carve ci, via i0).
        if (selectedRun != null) {
          const seg = segs[selectedRun];
          const cv = carveData.carves[ci];
          if (!seg || !cv || cv.i0 < seg.i_start || cv.i0 > seg.i_end) return;
        }
        for (let k = 0; k < arc.length - 1; k++) {
          L.polyline([[arc[k][0], arc[k][1]], [arc[k + 1][0], arc[k + 1][1]]],
            { color: carveColor(arc[k + 1][2], carveGMax), weight: 6, opacity: 0.98, interactive: false }).addTo(lg);
        }
      });
    }
    // Ski/Snowboard (05.12.2026): Liftfahrten gestrichelt und gedeckt grau ueber der Spur — sie zaehlen nicht als
    // Abfahrt. Der Server liefert Track-Index-Bereiche [i0, i1]; nur in der Gesamtansicht (kein Lauf gewaehlt).
    if (istSchnee && carveData?.lifte?.length && selectedRun == null && coords.length) {
      carveData.lifte.forEach(([i0, i1]) => {
        const ln = coords.slice(Math.max(0, i0), Math.min(coords.length, i1 + 1));
        if (ln.length >= 2) L.polyline(ln, { color: LIFT_FARBE, weight: 4, opacity: 0.9, dashArray: "6 6", interactive: false }).addTo(lg);
      });
    }
    // Startversuche: gestrichelt und bernsteinfarben, damit sie sich klar von den Läufen
    // abheben — es sind ja gerade die Anläufe, die KEIN Lauf geworden sind. Eigene Karten-Ebene
    // ÜBER den Läufen (s. createPane oben), weil ihre Linien dünner sind; unter den Pumps.
    if (istPumpfoil && showAttempts && attemptSegs?.length) {
      attemptSegs.forEach((v) => {
        if (v.points.length < 2) return;
        // Der Server liefert fertige Punkte (lat/lon) — bewusst keine Indizes: Versuche VOR dem
        // Zuschnitt haben im getrimmten Track gar keinen Index, und aussortierte Bereiche
        // verschieben ihn (das lag an Session A daneben). (Fall 2026-10-25-r)
        // Seit 25.10.2026 nach GPS-Tempo eingefaerbt wie ein Lauf (Jan: „ich wuerde gerne auch startversuch-gps-speed
        // sehen"), gestrichelt bleibt das Erkennungszeichen. Ohne Tempo (alter Server) wie bisher bernsteinfarben.
        // Start (gruen) & Ende (rot) wie bei den Laeufen, eine Spur kleiner (Jan, 25.10.2026).
        L.circleMarker(v.points[0], {
          pane: "attemptPane", radius: 4, color: "#052e16", weight: 1.5, fillColor: "#22c55e", fillOpacity: 1, interactive: false,
        }).addTo(lg);
        L.marker(v.points[v.points.length - 1], {
          pane: "attemptPane", interactive: false,
          icon: L.divIcon({
            className: "",
            html: '<div style="width:8px;height:8px;background:#ef4444;border:1.5px solid #450a0a;border-radius:1px"></div>',
            iconSize: [8, 8], iconAnchor: [4, 4],
          }),
        }).addTo(lg);
        const sp = v.speeds;
        if (sp && sp.length === v.points.length && sp.some((x) => x != null)) {
          for (let i = 0; i < v.points.length - 1; i++) {
            L.polyline([v.points[i], v.points[i + 1]], {
              pane: "attemptPane",
              // Nie schwarz (Jan, 25.10.2026): unter der eingestellten Untergrenze in der niedrigsten Farbe, darueber in
              // der hoechsten — ein Startversuch liegt oft bei 6-8 km/h und soll trotzdem durchgehend farbig sein.
              color: speedColor(Math.min(Math.max((sp[i + 1] ?? sp[i] ?? 0) * 3.6, speedMin), speedMax), speedMin, speedMax),
              weight: 4, opacity: v.outside_trim ? 0.6 : 0.95,
              dashArray: v.outside_trim ? "2 6" : "6 4", interactive: false,
            }).addTo(lg);
          }
          return;
        }
        L.polyline(v.points, {
          pane: "attemptPane",
          color: "#f59e0b", weight: 3, opacity: v.outside_trim ? 0.6 : 0.85,
          dashArray: v.outside_trim ? "2 6" : "5 5", interactive: false,
        }).addTo(lg);
      });
    }
    // Gleitphasen (1,5-10 s ohne Pump, auch letzter Pump -> Laufende; server-seitig in `seg.glides`
    // als [Start-Index, End-Index, Dauer s, Start]) auf grauem Track, UNTER den Pump-Markern. In der TEMPO-Farbe
    // (Jan 12.11.2026: „dann sieht man wie man langsamer wird im glide, und nicht fix blau"), Skala wie bei „Tempo".
    if (showGlides && gleitenMoeglich) {
      segs.forEach((seg: any, idx: number) => {
        if (selectedRun != null && idx !== selectedRun) return;
        for (const [i0, i1, d] of (seg.glides ?? []) as number[][]) {
          const bis = Math.min(Math.max(i1, i0 + 1), coords.length - 1);
          for (let i = i0; i < bis; i++) {
            if (!coords[i] || !coords[i + 1]) continue;
            L.polyline([coords[i], coords[i + 1]], {
              color: speedColor((speeds[i + 1] ?? 0) * 3.6, speedMin, speedMax), weight: 6, opacity: 0.98, lineCap: "round",
            }).bindTooltip(`${t("sd.glide")} ${d.toFixed(1)} s`, { sticky: true }).addTo(lg);
          }
        }
      });
    }
    // Pump-Marker GANZ OBEN (nach den Carve-Bögen, sonst verdecken die Bögen sie). Bei
    // gedimmten Läufen weglassen. Bleiben weiß.
    // SUP (Jan, 20.10.2026): der Knopf heisst dort „Paddelschlaege" und zeigt die Schlaege der Schlag-Erkennung
    // (/paddel, server/app/paddel.py), nicht die Pumps der Pump-Erkennung.
    if (showPumps && schlagSport) {
      // Nur in den gezeigten Abschnitten (Jan, 20.10.2026): ganze Fahrt alle, „nur Foil" nur die Sprintschlaege.
      // SUP ohne Foil hat kein „nur Foil" -> immer alle Schlaege.
      const pkte = (zeigeGanz || session.sport_class === "sup") ? (paddel?.schlag_pkt ?? [])
        : (paddel?.versuche ?? []).flatMap((v) => v.schlag_pkt ?? []);
      if (selectedRun == null) pkte.forEach((p) => {
        L.circleMarker(p, { radius: 2.5, color: "#0f172a", weight: 1, fillColor: "#f8fafc", fillOpacity: 0.9, interactive: false }).addTo(lg);
      });
    } else if (showPumps && pumpzahlen) {
      segs.forEach((seg: any, idx: number) => {
        if (selectedRun != null && idx !== selectedRun) return;
        for (const pidx of seg.pump_idx ?? []) {
          if (coords[pidx]) {
            L.circleMarker(coords[pidx], {
              radius: 2.5, color: "#0f172a", weight: 1,
              fillColor: "#f8fafc", fillOpacity: 0.9,
            }).addTo(lg);
          }
        }
      });
    }
    // Zoom NUR bei echtem Laufwechsel — nicht bei jedem Redraw (Farben/Skala), sonst wird die
    // laufende fitBounds-Animation neu gestartet und ruckelt am Ende.
    if (selectedRun != null && segs[selectedRun] && lastFitRun.current !== selectedRun) {
      const seg = segs[selectedRun];
      map.fitBounds(L.latLngBounds(coords.slice(seg.i_start, seg.i_end + 1)), { padding: [40, 40] });
    }
    lastFitRun.current = selectedRun;
  }, [session, colorMode, selectedRun, hrRange, pumpRange, speedMin, speedMax, win, showPumps, showAttempts, showGlides, attemptSegs, fullscreen, optimalKmh, playMode, autoScaleOn, carveData, zeigeGanz, pumpzahlen, gleitenMoeglich, manoever, wellePumpen, welleOzean, wellenFenster, showWellen, showKurven, showManoever, showPaddel, paddel, sprintHL, indexZuSessionMs, sprintEbene, sprintEbeneDaten, carveSel]);
  // Gewaehlten Schwung ins Bild holen (eigener Effekt: der Karten-Effekt oben zoomt nur bei Laufwechsel).
  useEffect(() => {
    const arc = carveSel != null ? carveData?.arcs?.[carveSel] : null;
    if (!arc?.length || !mapObj.current) return;
    mapObj.current.fitBounds(L.latLngBounds(arc.map((p) => [p[0], p[1]] as L.LatLngTuple)), { padding: [60, 60], maxZoom: 19 });
  }, [carveSel, carveData]);

  // Play-Animation: zeichnet die Timeline progressiv (wie beim Fahren). Beim (Wieder-)
  // Eintritt komplett bis zum aktuellen Kopf neu zeichnen (mit aktuellen Farben), dann —
  // falls laufend — pro Frame die neuen Segmente anhängen + Positionsmarker bewegen.
  useEffect(() => {
    const map = mapObj.current;
    const lg = trackLayer.current;
    const gj = session?.analysis?.track_geojson;
    if (!map || !lg || !gj || !playMode || playTimeline.length < 2) return;

    // nur fuer die Anzeige geglaettet, gleiche Laenge/Index (lib/spurGlatt.ts)
    const coords: [number, number][] = glatteSpur(gj.geometry.coordinates.map((c: [number, number]) => [c[1], c[0]]));
    const speeds: number[] = gj.properties?.speeds?.[win] ?? gj.properties?.speeds_mps ?? [];
    const hr: (number | null)[] = gj.properties?.hr ?? [];
    const phz: (number | null)[] = gj.properties?.pump_hz ?? [];
    const segs = session?.analysis?.segments ?? [];
    const runs = selectedRun != null && segs[selectedRun] ? [segs[selectedRun]] : segs;
    const pumpSet = new Set<number>();
    runs.forEach((s: any) => (s.pump_idx ?? []).forEach((pi: number) => pumpSet.add(pi)));
    const MAX_GAP = 30;
    const lastIdx = playTimeline.length - 1;

    // Prefix-Distanzen entlang der Timeline (m) — für die Strecken-Anzeige beim Abspielen.
    // Lücken (nicht benachbart / >MAX_GAP) zählen nicht mit.
    const prefix: number[] = new Array(playTimeline.length).fill(0);
    for (let k = 1; k < playTimeline.length; k++) {
      const a = playTimeline[k - 1], b = playTimeline[k];
      const d = (b === a + 1 && map.distance(coords[a], coords[b]) <= MAX_GAP) ? map.distance(coords[a], coords[b]) : 0;
      prefix[k] = prefix[k - 1] + d;
    }
    // Tempo (km/h, interpoliert) + zurückgelegte Strecke (m) an der Float-Kopfposition.
    const readoutAt = (headF: number): { v: number; d: number; hr: number | null; i: number; j: number; f: number } => {
      const hi = Math.min(Math.floor(headF), lastIdx), frac = headF - Math.floor(headF);
      const va = speeds[playTimeline[hi]] ?? 0;
      const vb = speeds[playTimeline[Math.min(hi + 1, lastIdx)]] ?? va;
      const v = Math.max(0, (va + (vb - va) * Math.min(frac, 1)) * 3.6);
      let d = prefix[hi] ?? 0;
      if (hi < lastIdx) d += (prefix[hi + 1] - prefix[hi]) * Math.min(frac, 1);
      // Puls NICHT interpolieren: er kommt als ganze Schläge pro Minute und springt ohnehin nur
      // sekundenweise — ein Zwischenwert wäre erfunden. Fehlt er, bleibt das Badge weg.
      const h = hr[playTimeline[hi]];
      const i = playTimeline[hi] ?? 0, j = playTimeline[Math.min(hi + 1, lastIdx)] ?? i;
      return { v, d, hr: h != null && h > 0 ? h : null, i, j: j === i + 1 ? j : i, f: j === i + 1 ? Math.min(frac, 1) : 0 };
    };

    /**
     * ABSPIEL-ZEITACHSE: zu jedem Eintrag der Liste die aufgelaufene Wiedergabezeit in ms.
     *
     * Die Wiedergabe lief bisher ueber den INDEX — ein GPS-Punkt je Sekunde bei 1x. Das ist nur
     * ungefaehr Echtzeit (die Punkte kommen mit 998 statt 1000 ms) und faellt ganz auseinander,
     * wo das GPS eine Luecke hat. Jan will 1:1 (21.09.: „mir geht es um die 1:1
     * Echtzeit-Wiedergabe der Play-Funktion mit den Animationen und Lage-Kurven"), also laeuft
     * die Wiedergabe jetzt ueber die ZEIT und der Index folgt ihr.
     *
     * LUECKEN WERDEN GEDECKELT. Bei „alle Laeufe" haengt die Liste Laeufe aneinander, zwischen
     * denen Minuten liegen — die auszusitzen waere kein Realismus, sondern ein Standbild. Ueber
     * `LUECKE_MAX_MS` hinaus wird gesprungen; innerhalb eines Laufs (und mit dem Rand darum)
     * gibt es solche Spruenge nicht, dort ist die Wiedergabe exakt 1:1.
     */
    // 02.12.2026 (Meldung eines Nutzers: 37 min zugeschnitten, Wiedergabe 20:36): gedeckelt wurde JEDE Luecke ueber 2 s —
    // Uhren mit GPS etwa alle 2 s (Zepp) liefen so fast doppelt so schnell. Jetzt: zwischen Laeufen (die Liste springt,
    // Index nicht fortlaufend) 2 s wie bisher; zwischen aufeinanderfolgenden Punkten Echtzeit, auch ueber GPS-Ausfaelle
    // (Uhr unter Wasser: dort steht der Punkt, die Zeit laeuft weiter). In der gemeldeten Session fehlten so 18 min GPS in
    // 43 Ausfaellen ueber 10 s (laengster 92 s) — gedeckelt waere die Wiedergabe wieder zu kurz.
    const LUECKE_MAX_MS = 2000;
    const AUSFALL_MAX_MS = Infinity;
    const listeZeiten = playTimeline.map((i) => indexZuSessionMs(i));
    const spielT: number[] = new Array(listeZeiten.length);
    spielT[0] = 0;
    for (let k = 1; k < listeZeiten.length; k++) {
      const fortlaufend = playTimeline[k] === playTimeline[k - 1] + 1;
      spielT[k] = spielT[k - 1] + Math.min(Math.max(listeZeiten[k] - listeZeiten[k - 1], 0), fortlaufend ? AUSFALL_MAX_MS : LUECKE_MAX_MS);
    }
    const spielDauer = spielT[spielT.length - 1] || 1;
    if (Math.abs(spielDauerS - spielDauer / 1000) > 0.05) setSpielDauerS(spielDauer / 1000);
    spielTRef.current = spielT;
    /** Abspielzeit -> Kommazahl-Index in der Liste. */
    const kopfBeiSpielzeit = (e: number): number => {
      if (e <= 0) return 0;
      if (e >= spielDauer) return lastIdx;
      let lo = 0, hi = lastIdx;
      while (lo < hi) { const m = (lo + hi) >> 1; if (spielT[m] <= e) lo = m + 1; else hi = m; }
      const k = Math.max(0, lo - 1);
      const w = spielT[k + 1] - spielT[k];
      return k + (w > 0 ? (e - spielT[k]) / w : 0);
    };

    /**
     * Zeit des Abspielkopfs in Session-ms — ZWISCHEN den GPS-Punkten interpoliert.
     *
     * `headF` ist eine Kommazahl, die Spitze auf der Karte wird damit auch schon fein
     * gezeichnet. Fuer die Lage-Ansicht habe ich sie erst abgerundet, also auf ganze
     * GPS-Sekunden — und die Foil-Grafiken sprangen dadurch im Sekundentakt, obwohl die Lage
     * mit 20 Hz vorliegt (Jans „sehr ruckelig", 21.09.). Hier wird deshalb dieselbe Kommazahl
     * verwendet wie fuer die Spitze.
     */
    const zeitBeiKopf = (headF: number): number => {
      const hi = Math.min(Math.floor(headF), lastIdx);
      const frac = headF - hi;
      const t0 = indexZuSessionMs(playTimeline[hi] ?? 0);
      const t1 = indexZuSessionMs(playTimeline[Math.min(hi + 1, lastIdx)] ?? 0);
      return t0 + (t1 - t0) * Math.min(Math.max(frac, 0), 1);
    };

    const colorAt = (i: number): string => {
      if (colorMode === "optimal") return optimalColor((speeds[i] ?? 0) * 3.6, optimalKmh ?? 0);
      if (colorMode === "pump") { const v = phz[i]; const [lo, hi] = pumpRange; return v == null ? "#64748b" : rampColor((v - lo) / Math.max(hi - lo, 1e-6)); }
      if (colorMode === "turns") { const gg = carveData?.g[i]; return gg != null ? carveColor(gg, carveGMax) : "#334155"; }
      if (colorMode === "hr") return hrColor(hr[i], hrRange);
      return speedColor((speeds[i] ?? 0) * 3.6, speedMin, speedMax);
    };
    // Sind timeline[k] und timeline[k+1] ein zeichenbares Nachbarpaar (keine Lücke)?
    const adj = (k: number): boolean => {
      const a = playTimeline[k], b = playTimeline[k + 1];
      return b === a + 1 && map.distance(coords[a], coords[b]) <= MAX_GAP;
    };
    const lerp = (a: [number, number], b: [number, number], f: number): [number, number] =>
      [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
    // Permanentes Segment k->k+1 (Linie + ggf. Pump-Marker am Zielpunkt, eigene Pane = oben).
    const addSeg = (k: number) => {
      const a = playTimeline[k], b = playTimeline[k + 1];
      if (adj(k)) L.polyline([coords[a], coords[b]], { color: colorAt(b), weight: 5, opacity: 0.95 }).addTo(lg);
      if (showPumps && pumpzahlen && session?.sport_class !== "sup_paddle" && pumpSet.has(b) && coords[b])
        L.circleMarker(coords[b], { pane: "pumpPane", radius: 3, color: "#0f172a", weight: 1, fillColor: "#f8fafc", fillOpacity: 1 }).addTo(lg);
    };
    const setPos = (ll: [number, number]) => {
      if (!posMarkerRef.current) posMarkerRef.current = L.circleMarker(ll, { pane: "posPane", radius: 7, color: "#0f172a", weight: 2, fillColor: "#22d3ee", fillOpacity: 1 }).addTo(lg);
      else posMarkerRef.current.setLatLng(ll);
    };
    // Bewegliche Spitze: interpoliertes Teilstück von Punkt hi zum nächsten + Positionsmarker
    // an der interpolierten Stelle -> kontinuierlicher Verlauf statt punktweisem Springen.
    // Hin und zurueck: am 21.09.2026 auf ganze GPS-Punkte umgestellt (8a40c779, „das verwirrt"),
    // am 06.11.2026 wieder fluessig (Jan: „springt der punkt immer jede sekunde … koennen wir das
    // auch fluessig darstellen", Variante „wie vor dem 21.9."). Ueber Luecken (adj) wird nicht
    // interpoliert, dort springt der Punkt weiter.
    const renderTip = (hi: number, frac: number) => {
      const a = coords[playTimeline[hi]];
      if (!a) return;
      let p: [number, number] = a;
      if (hi < lastIdx && frac > 0 && adj(hi)) {
        p = lerp(a, coords[playTimeline[hi + 1]], Math.min(frac, 1));
        if (!tipRef.current) tipRef.current = L.polyline([a, p], { color: colorAt(playTimeline[hi + 1]), weight: 5, opacity: 0.95 }).addTo(lg);
        else { tipRef.current.setLatLngs([a, p]); tipRef.current.setStyle({ color: colorAt(playTimeline[hi + 1]) }); }
      } else if (tipRef.current) {
        tipRef.current.setLatLngs([a, a]);
      }
      setPos(p);
    };

    // Bis zum aktuellen (Float-)Kopf neu aufbauen (Farb-/Lauf-/Pump-Änderungen greifen live).
    lg.clearLayers();
    posMarkerRef.current = null; tipRef.current = null;
    let headF = Math.min(playheadRef.current, lastIdx);
    if (coords[playTimeline[0]])
      L.circleMarker(coords[playTimeline[0]], { radius: 5, color: "#052e16", weight: 1.5, fillColor: "#22c55e", fillOpacity: 1 }).addTo(lg);
    let drawn = Math.floor(headF);
    for (let k = 0; k < drawn; k++) addSeg(k);
    renderTip(drawn, headF - drawn);
    setReadout(readoutAt(headF));
    setPlayTMs(zeitBeiKopf(headF));
    setProgress(spielT[Math.min(Math.floor(headF), lastIdx)] / spielDauer);

    if (!playing) return;   // pausiert: Standbild, keine Animation

    let raf = 0;
    let last = performance.now();
    // Wo stehen wir auf der ABSPIEL-Zeitachse? Aus dem aktuellen Kopf zurueckgerechnet, damit
    // Pause, Sprung per Maus und Schleifen-Neustart alle denselben Einstieg haben.
    let e = spielT[Math.min(Math.floor(headF), lastIdx)]
            + (headF % 1) * ((spielT[Math.min(Math.floor(headF) + 1, lastIdx)]
                              - spielT[Math.min(Math.floor(headF), lastIdx)]) || 0);
    const step = (now: number) => {
      const dt = (now - last) / 1000; last = now;
      // 1x = 1000 ms Aufnahme je Sekunde Wanduhr. Exakt, nicht „ungefaehr ein GPS-Punkt".
      e = Math.min(e + dt * playMul * 1000, spielDauer);
      headF = kopfBeiSpielzeit(e);
      const hi = Math.floor(headF);
      for (let k = drawn; k < hi; k++) addSeg(k);
      drawn = hi;
      renderTip(hi, headF - hi);
      playheadRef.current = headF;
      setProgress(e / spielDauer);
      setPlayTMs(zeitBeiKopf(headF));
      setReadout(readoutAt(headF));
      // Am Ende von vorn (Jan, 21.09.) — fuer eine Bildschirmaufzeichnung soll die Runde
      // weiterlaufen, ohne dass jemand nachklickt. `playing` bleibt an; der Zaehler laesst den
      // Karten-Effekt neu aufbauen, und der startet bei `playheadRef` = 0 samt Animation.
      // Die Spur muss dafuer wirklich neu gezeichnet werden: sie waechst Stueck fuer Stueck,
      // ein blosses Zuruecksetzen des Kopfes liesse das alte Bild stehen.
      if (e >= spielDauer) {
        if (lastIdx <= 0) { setPlaying(false); return; }
        playheadRef.current = 0;
        setProgress(0);
        setZeigerTick((z) => z + 1);
        return;
      }
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [playMode, playing, playMul, playTimeline, session, colorMode, selectedRun, showPumps, speedMin, speedMax, win, hrRange, pumpRange, optimalKmh, fullscreen, carveData, zeigerTick, pumpzahlen]);

  if (error) {
    // Öffentlicher Link ungültig/widerrufen -> freundliche Meldung + Auto-Redirect (siehe Effekt oben).
    if (isPublic) return (
      <Card className="mx-auto mt-10 max-w-md p-8 text-center text-slate-300">
        <p className="text-lg font-semibold text-slate-100">{t("share.notFound")}</p>
        <p className="mt-2 text-sm">{t("share.notFoundBody")}</p>
      </Card>
    );
    // Offline + nicht im Cache -> klare Meldung statt technischem Fehler.
    if (!navigator.onLine) return (
      <Card className="mx-auto mt-10 max-w-md p-8 text-center text-slate-300">
        <WifiOffIcon className="mx-auto mb-2 h-8 w-8 text-slate-400" />
        <p className="font-semibold text-slate-100">{t("pwa.sessionOfflineTitle")}</p>
        <p className="mt-1 text-sm">{t("pwa.sessionOfflineBody")}</p>
      </Card>
    );
    return <ErrorBox message={error} />;
  }
  if (!session) return <Spinner />;

  const a = session.analysis;
  const m = a?.metrics;
  const segs: any[] = a?.segments ?? [];
  const owned = session.owned !== false;
  // Der Satz zur eingefrorenen Ortung behauptet „no distance, no speed and no runs" — er darf
  // deshalb nur erscheinen, wenn das auch eintrat (Begruendung an der Ausgabestelle weiter unten).
  // EINE Groesse fuer beide Hinweise: der GPS-only-Hinweis darf nicht ebenfalls verschwinden,
  // nur weil das Merkmal gesetzt ist — sonst stuende bei einer gps_only-Session MIT Laeufen gar
  // nichts mehr da.
  const zeigeEingefroren = !!m?.gps_frozen && segs.length === 0;

  // Theoretische Leistung (W) für oben + je Lauf. Ohne Pump-Frequenz pauschal +50 W.
  const fo = session.foil;
  const foilDims = fo?.span_cm && fo?.area_cm2 && fo?.thickness_mm
    ? { span_cm: fo.span_cm, area_cm2: fo.area_cm2, thickness_mm: fo.thickness_mm } : null;
  const powerFor = (avgMps?: number | null, pumpHz?: number | null): number | null => {
    if (!foilDims || !avgMps || avgMps <= 0) return null;
    const rider = { riderWeight: weightKg ?? DEFAULT_RIDER.riderWeight, equipmentWeight: DEFAULT_RIDER.equipmentWeight };
    const pump = pumpHz && pumpHz > 0 ? { heaveAmp_cm: 12, pumpFreq_hz: pumpHz, recoveryLoss_pct: 35 } : undefined;
    const r = computeFoilPowerAtSpeed(foilDims, avgMps * 3.6, { rider, pump });
    // Wind (18.11.2026): nur der Foil-Widerstand im Wasser, ohne die pauschalen 50 W Pump-Grundaufwand —
    // die Leistung, die der Wing/Kite ans Foil abgeben muss (Luftwiderstand nicht enthalten).
    return Math.round(r.dragPower + (pump ? r.inertiaPower : profil?.gruppe === "wind" ? 0 : 50));
  };
  const argBest = (
    getter: (s: any) => number | null | undefined,
    better: (x: number, y: number) => boolean,
  ): { i: number; v: number | null } => {
    let bi = -1;
    let bv: number | null = null;
    segs.forEach((s, i) => {
      if (istAufstieg(s)) return;       // laengste/weiteste/schnellste = Abfahrten
      const v = getter(s);
      if (v != null && (bv === null || better(v, bv))) { bv = v; bi = i; }
    });
    return { i: bi, v: bv };
  };
  const maxSp = argBest((s) => s[`max_${win}s`], (x, y) => x > y);
  const minSp = argBest((s) => s[`min_${win}s`], (x, y) => x < y);
  const maxGl = argBest((s) => s.longest_glide_s, (x, y) => x > y);
  const longSeg = argBest((s) => s.duration_s, (x, y) => x > y);
  const farSeg = argBest((s) => s.distance_m, (x, y) => x > y);
  const hasPumpStats = m?.avg_pump_hz != null && (a?.pump_count ?? 0) > 0;
  return (
    <div>
      {/* Kopfzeile (Zurück/Nachbarn/Spot-Chat/Vergleich) — nur in der App, im öffentlichen Link ganz aus. */}
      {!isPublic && (
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {/* Zurueck: kam man von einer Seite, die sich mitgegeben hat (z. B. „Laengste Laeufe", Jan
            02.10.2026: „einen Zurueck-Button, der mich wieder genau in die gleiche Ansicht
            zurueckbringt"), dorthin — sonst wie bisher in die Sessionliste. */}
        <ZurueckPfeil fallback={zurueckZu?.zurueck ?? `/sessions${getLastSessionsSearch()}`} />
        <div className="ml-auto inline-flex shrink-0 overflow-hidden rounded-lg sm:order-last sm:ml-0">
          <button
            disabled={neighbors.older == null}
            onClick={() => neighbors.older != null && nav(`/sessions/${neighbors.older}`, { state: ort.state, replace: true })}
            className="bg-slate-800 px-3 py-1 text-sm text-slate-200 enabled:hover:bg-slate-700 disabled:opacity-40"
            title={t("sd.olderTitle")}
          >
            {t("sd.older")}
          </button>
          <button
            disabled={neighbors.newer == null}
            onClick={() => neighbors.newer != null && nav(`/sessions/${neighbors.newer}`, { state: ort.state, replace: true })}
            className="border-l border-slate-900/60 bg-slate-800 px-3 py-1 text-sm text-slate-200 enabled:hover:bg-slate-700 disabled:opacity-40"
            title={t("sd.newerTitle")}
          >
            {t("sd.newer")}
          </button>
        </div>
        {/* erzwingt mobil den Zeilenumbruch vor Spot-Chat; ab sm unsichtbar (eine Reihe) */}
        <div className="w-full sm:hidden" />
        {session.place_name && (
          <button
            onClick={() => openChatOverlay(`spot:${session.place_name}`, session.place_name!)}
            title={`${t("chat.spotChat")} ${session.place_name}`}
            className="flex min-w-0 flex-1 items-center gap-1 rounded-lg bg-slate-800 px-3 py-1 text-sm text-slate-200 hover:bg-slate-700 sm:ml-auto sm:flex-none"
          >
            <ChatBubbleIcon className="h-4 w-4 shrink-0 text-brand-400" />
            <span className="truncate">{t("chat.spotChat")} {session.place_name}</span>
          </button>
        )}
        {session.place_name && (
          // Zum Spot: Sessions aller Nutzer dort UND die Spot-Beschreibungen (Wunsch Jan, 24.08.).
          // Ziel bevorzugt die spot_id; ohne Spot-Zeile (Altbestand) filtert der Name — beide
          // Formen versteht die Sessions-Ansicht.
          <Link
            to={`/sessions?spot=${session.spot_id ?? encodeURIComponent(session.place_name)}`}
            title={t("sd.spotPage")}
            className="flex min-w-0 items-center gap-1 rounded-lg bg-slate-800 px-3 py-1 text-sm text-slate-200 hover:bg-slate-700"
          >
            <LocationIcon className="h-4 w-4 shrink-0 text-brand-400" />
            <span className="truncate">{t("sd.spotPage")}</span>
          </Link>
        )}
        {session.place_water && session.place_water !== session.place_name && (
          <span className="shrink-0 text-xs text-slate-500" title={t("sd.waterBody")}>· {session.place_water}</span>
        )}
        {(() => {
          const ref = quelle.vergleichRef(session, null);
          const inCmp = compareRefs.some((r) => refKey(r) === refKey(ref));
          return (
            <button
              onClick={() => toggleCompare({ ...ref, owned, date: session.started_at ? session.started_at.slice(0, 10) : undefined })}
              title={inCmp ? t("compare.remove") : t("compare.add")}
              className={`ml-auto inline-flex shrink-0 items-center gap-1 rounded-lg px-3 py-1 text-sm ${session.place_name ? "sm:ml-0" : "sm:ml-auto"} ${inCmp ? "bg-brand-500/20 text-brand-300" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}
            >
              <CompareIcon className="h-4 w-4 shrink-0" /> {inCmp ? t("compare.inList") : t("compare.add")}
            </button>
          );
        })()}
      </div>
      )}
      <div className="mb-4 flex items-start gap-3">
        {/* Profilbild zuerst, daneben Überschrift + Meta + Medien/Aktionen */}
        {/* Profilbild fuehrt auf die Foiler-Seite des Besitzers (Jan, 08.09.2026). Ohne
            `owner_id` (oeffentlicher Teilen-Link, dort ist niemand angemeldet) bleibt es ein
            reines Bild — ein Link auf eine Seite, die Anmeldung verlangt, waere eine Sackgasse. */}
        <div className="flex shrink-0 flex-col items-center gap-1">
          {session.owner_link || session.owner_id ? (
            <Link to={session.owner_link ?? `/foiler/${session.owner_id}`} className="flex flex-col items-center gap-1">
              <Avatar name={session.owner_name ?? null} url={session.owner_avatar_url ?? null} userId={session.owner_id} link={false} size={96} className="h-24 w-24" />
              {session.owner_name && <span className="max-w-24 truncate text-[10px] text-slate-300">{session.owner_name}</span>}
            </Link>
          ) : (
            <>
              <Avatar name={session.owner_name ?? null} url={session.owner_avatar_url ?? null} userId={session.owner_id} link={false} size={96} className="h-24 w-24" />
              {session.owner_name && <span className="max-w-24 truncate text-[10px] text-slate-300">{session.owner_name}</span>}
            </>
          )}
        </div>
        <div className="min-w-0 flex-1">
      <h2 className="mb-1 text-xl font-bold">
        {fmtDate(session.started_at, session.tz, {
          weekday: "long",
          day: "2-digit",
          month: "long",
          year: "numeric",
        })}
        {!owned && session.owner_name && (
          <span className="text-brand-400"> · {session.owner_name}</span>
        )}
        {/* Partner-Session: Plattform-Kennung der Heimat (Icon). Die Instanz selbst steht nur fuer Admins klein
            ganz unten (Jan 03.12.2026: „gehoert da oben im titel nicht hin") */}
        {session.plattform && <span className="ml-1.5 inline-block align-middle"><PlattformIcon p={session.plattform} /></span>}
        {owned ? (
          (editingCap || !session.caption) ? (
            <input
              value={cap}
              onChange={(e) => setCap(e.target.value)}
              onBlur={saveCaption}
              onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }}
              maxLength={30}
              autoFocus={editingCap}
              placeholder={t("meta.captionPlaceholder")}
              className="ml-2 w-64 max-w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-base font-normal text-slate-100"
            />
          ) : (
            <span className="text-brand-600 dark:text-brand-300"> · {session.caption}
              <button onClick={() => { setCap(session.caption ?? ""); setEditingCap(true); }} title={t("meta.edit")}
                className="ml-1 inline-flex align-middle text-slate-400 hover:text-slate-200"><EditIcon className="h-4 w-4" /></button>
            </span>
          )
        ) : (
          session.caption && <span className="text-brand-600 dark:text-brand-300"> · {session.caption}</span>
        )}
      </h2>
      <p className="mb-2 text-sm text-slate-300">
        {/* „Uhrzeit verbergen" des Besitzers: nur die Dauer, keine Uhrzeiten. */}
        {session.zeit_verborgen ? (session.ended_at && <span className="text-slate-400">{t("sd.duration")} {fmtSpan(session.started_at, session.ended_at)}</span>) : <>
        {fmtTime(session.started_at, session.tz)}
        {session.ended_at && (
          <>
            {` ${t("sessions.timeTo")} `}
            {fmtTime(session.ended_at, session.tz)}
            {t("sessions.oclock") && ` ${t("sessions.oclock")}`}
            <span className="text-slate-400"> · {t("sd.duration")} {fmtSpan(session.started_at, session.ended_at)}</span>
          </>
        )}
        </>}
      </p>
      {/* Badges einheitlich hoch + horizontal ausgerichtet (flex, items-center). */}
      <div className="mb-5 flex flex-wrap items-center gap-2 text-xs text-slate-300">
        {/* Sportart-Badge wie auf den Session-Karten (Jan, 20.10.2026: „fuer alle ganz oben, auch
            den owner dann halt doppelt" — der Besitzer hat zusaetzlich die Auswahl unten). */}
        {session.needs_classification ? (
          <span className="inline-flex items-center rounded bg-amber-500/15 px-2 py-1 text-amber-800 dark:text-amber-200">{t("cls.needsBadge")}</span>
        ) : isClassified(session) && (
          <span className="inline-flex items-center rounded bg-amber-500/15 px-2 py-1 text-amber-700 dark:text-amber-300">{t(classLabelKey(session))}</span>
        )}
        {session.place_name && <span className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1"><LocationIcon className="h-3.5 w-3.5" /> {session.place_name}</span>}
        {/* Kein Chip mehr mit `session.sport` (Aktivitaetstyp aus der Datei/dem Recorder, Jan 20.10.2026:
            „eigentlich irrelevant als was das beim Import bezeichnet war") — die Sportart zeigt das Badge oben. */}
        {(geraetLabel || nennungText) && (
          // App-Version der Aufnahme nur dem Besitzer zeigen (Fehlersuche: „mit welcher Version
          // war das?" liess sich vorher nicht beantworten). Fremde brauchen das nicht.
          // Hervorhebung wie beim Skateboard (SessionCard.tsx): „Handy am Brett" ist der
          // Sonderfall, der auffallen soll statt im Fliesstext unterzugehen.
          <span className={`inline-flex items-center gap-1 rounded px-2 py-1 ${
            session.placement === "board"
              ? "bg-brand-500/20 font-semibold text-brand-700 dark:text-brand-300"
              : "bg-slate-800"}`}
                title={[session.device_model, session.app_version && `App ${session.app_version}`]
                  .filter(Boolean).join(" · ") || undefined}>
            <WatchIcon className="h-3.5 w-3.5" /> {nennungText ?? geraeteText(geraetLabel, session.placement, t)}
            {session.owned && session.app_version && (
              <span className="text-slate-400">· {session.app_version}</span>
            )}
          </span>
        )}
        {!istSeil && <FoilSelect session={session} owned={owned} onMeta={uebernehmen} />}
        {!owned && !isPublic && <span className="inline-flex items-center rounded bg-sky-500/15 px-2 py-1 text-sky-700 dark:text-sky-300">{t("sd.communityView")}</span>}
      </div>
      {!isPublic && <ClassificationPanel session={session} owned={owned} onChange={uebernehmen} />}
      {!isPublic && (owned || isAdmin) && session.perf_frist && (owned && session.perf_frist === "zu_spaet" || isAdmin) &&
        <PerfFristHinweis session={session} admin={isAdmin} onChange={uebernehmen} />}
      {!isPublic && owned && session.wind_vorschlag && <WindHinweis session={session} onChange={uebernehmen} />}
        </div>
      </div>

      {/* Aktionszeile volle Breite (links), nicht in der eingerückten Textspalte. */}
      <div className="mb-4">
        <SocialBar
          quelle={quelle}
          session={session}
          sessionId={session.id}
          owned={owned}
          isPublic={isPublic}
          ownerName={session.owner_name ?? null}
          ownerAvatar={session.owner_avatar_url ?? null}
          analysis={session.analysis}
          selectedRun={selectedRun}
          kommentare={session.comments_off ? null : (session.comment_count ?? 0)}
        />
      </div>

      {/* Zwischenzustand (GPS da, Accel lädt noch): Prozess-Notiz statt der GPS-only-Warnung. */}
      {owned && session.status === "live" && (
        <div className="mb-4">
          <SessionUploadCard id={session.id} fallback={<ProcessingNote />} />
        </div>
      )}
      {/* Eingefrorene Ortung: das Gerät hat dieselbe Position wiederholt statt neu zu messen.
          Ohne diesen Hinweis steht der Nutzer vor „0 Läufe, 0,0 km/h" und hält die App für
          kaputt — genau so ist es am 03.09. gemeldet worden.

          NUR wenn wirklich keine Läufe herauskamen (seit 18.09.2026). Der Hinweis behauptet
          wörtlich „no distance, no speed and no runs" — bei einer Session MIT Läufen ist das
          schlicht falsch, und genau so gemeldet (Fahrer A: „the session itself seems to have been (Fall 2026-09-03-g)
          recorded and saved normally. I can see the GPS track and all the data").
          Warum der Befund trotzdem stimmt und der Satz nicht: `gps_frozen_share` rechnet über
          die GANZE Aufnahme, Pausen eingeschlossen. Bei dem Melder liegen 2527 der 2909
          wiederholten Fixes in den Pausen und nur 382 in den Läufen — er foilt 671 s von
          6255 s. Wer viel steht, reißt die 60-%-Schwelle, obwohl die Ortung während der Fahrt
          einwandfrei arbeitet. Nachgemessen am 18.09.: von 56 markierten Sessions haben 44
          Läufe, betroffen sind 18 Nutzer.
          Die MESSUNG bleibt, wie sie ist (sie ist ein Diagnose-Merkmal) — nur der Satz, der
          eine Folge behauptet, erscheint jetzt ausschließlich, wenn die Folge eingetreten ist. */}
      {zeigeEingefroren && session.status !== "live" && (
        <div className="mb-4 rounded-xl border border-amber-600/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-700 dark:text-amber-300">
          {t("sd.gpsFrozen")}
        </div>
      )}
      {/* HANDY AM BRETT? Hervorgehoben wie die anderen Hinweise hier, aber in Marken-Cyan statt
          Amber: es ist kein Problem, sondern ein Angebot. Er erscheint NUR, wenn die Erkennung
          anschlaegt, und bleibt dann stehen (Jan, 24.09.2026: „der Hinweis soll nur kommen wenn
          die erkennung das sagt, dann erstmal dauerhaft ist ok") — kein Wegklicken, kein
          Merker. Ein Klick setzt `placement`, danach ist die Frage beantwortet und der Kasten
          verschwindet von selbst, weil der Server dann `verdacht: false` liefert. */}
      {/* TEILEN-LINK NACH DEM ZUSAMMENFUEHREN (Jan, 25.09.2026). Keine Warnung in Amber: es ist
          nichts kaputt, es ist eine Folge dessen, was der Nutzer gerade selbst getan hat. Er
          steht ueber der Brett-Frage, weil er sich auf die eben ausgeloeste Aktion bezieht.
          Wegklickbar, denn anders als die Brett-Frage gibt es hier nichts zu entscheiden. */}
      {geteilteLinksWeg > 0 && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-brand-500/40 bg-brand-500/10 px-3 py-2 text-sm text-brand-700 dark:text-brand-200">
          <span>{geteilteLinksWeg === 1 ? t("sd.mergeShareGone") : t("sd.mergeShareGoneN", { n: geteilteLinksWeg })}</span>
          <button type="button" onClick={() => setGeteilteLinksWeg(0)}
            className="ml-auto rounded-lg bg-brand-500 px-3 py-1 text-sm font-semibold text-slate-950 hover:bg-brand-400">
            {t("sd.mergeShareGoneOk")}
          </button>
        </div>
      )}
      {brettFrage && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-brand-500/40 bg-brand-500/10 px-3 py-2 text-sm text-brand-700 dark:text-brand-200">
          <span className="font-semibold">{t("sd.boardAsk")}</span>
          <button
            type="button"
            onClick={() => {
              api.updateSessionMeta(session.id, { placement: "board" })
                .then((frisch) => {
                  setBrettFrage(false);
                  setSession((alt) => (alt ? { ...alt, placement: frisch.placement } : alt));
                })
                .catch(() => {});
            }}
            className="rounded-lg bg-brand-500 px-3 py-1 text-sm font-semibold text-slate-950 hover:bg-brand-400"
          >
            {t("sd.boardAskYes")}
          </button>
        </div>
      )}
      {/* Am Brett KEIN Hinweis (Jan, 03.10.2026: „einfach ganz weg bei Phone on Board") — dort ist
          die GPS-Erkennung gewollt, und „Rate zu niedrig" waere bei 61 Hz ohnehin falsch. */}
      {m?.detection === "gps_only" && !istSeil && m.model_skipped !== "board" && !zeigeEingefroren && session.status !== "live" && (
        <div className="mb-4 rounded-xl border border-amber-600/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300">
          {/* 06.12.2026: Rate wenn der Sensor laeuft + Anteil der Zeit auf dem Foil mit Daten statt einer Durchschnittszahl,
              die Pausen mitzaehlt (Jan: „25Hz/70% … alles andere macht doch garkeinen sinn"; server app/accel_abdeckung.py) */}
          {m.accel_abdeckung && m.accel_abdeckung.anteil < 0.9
              ? t("sd.lowCoverageWarning", { hz: Math.round(m.accel_abdeckung.hz), pct: Math.round(m.accel_abdeckung.anteil * 100) })
              : m.accel_hz_effective != null && m.accel_hz_effective > 0
              ? t("sd.lowRateWarning", { hz: Math.round(m.accel_hz_effective) })
              : t("sd.gpsWarning")}
        </div>
      )}

      {/* Surffoil ohne erkennbare Wellenrichtung (Jan, 28.11.2026: „nur den hinweis bitte, dann ordnet der nutzer die
          sportart ja vielleicht um auf pumpfoil"): server/app/welle_ozean.py liefert None -> Lauf = Welle. */}
      {session.sport_class === "surf_wave" && a?.sport_zahlen?.wellen && a.sport_zahlen.wellen.quelle !== "wellen" && (
        <div className="mb-4 rounded-xl border border-slate-700 bg-slate-800/50 px-3 py-2 text-sm text-slate-300">
          {t("sd.waveNoDirection")}{owned && <> {t("sd.waveNoDirectionOwner")}</>}
        </div>
      )}

      {istSeil && session.status !== "live" && a && !m?.seil && (
        <div className="mb-4 rounded-xl border border-slate-700 bg-slate-800/50 px-3 py-2 text-sm text-slate-300">{t("sd.seilNoData")}</div>
      )}
      {istSeil ? (
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-7">
          {m?.seil && <>
            <ClickStat label={t("sd.seilLongest")} value={m.seil.max_spruenge != null ? String(m.seil.max_spruenge) : "–"} sub={t("sd.seilJumps")}
              runIdx={m.seil.max_lauf ?? -1} selected={selectedRun} onSelect={setSelectedRun} />
            <ClickStat label={t("sd.seilLongestTime")} value={longSeg.v != null ? fmtMMSS(longSeg.v) : "–"} sub="min:s"
              runIdx={longSeg.i} selected={selectedRun} onSelect={setSelectedRun} />
            <Stat label={t("sd.seilJumps")} value={String(m.seil.spruenge)} />
            <Stat label={t("sd.seilStreaks")} value={String(m.seil.serien)} />
            <Stat label={t("sd.seilAttempts")} value={String(m.seil.versuche)} />
            <Stat label={t("sd.swRhythm")} value={m.seil.takt_min != null ? String(Math.round(m.seil.takt_min)) : "–"} sub="/min" />
            <Stat label={t("sd.seilTime")} value={fmtMMSS(m.seil.zeit_s)} sub="min:s" />
          </>}
          <Stat label={t("sd.duration")}
            value={session.duration_ms != null
              ? fmtMMSS(((session.trim_end_ms ?? session.duration_ms) - (session.trim_start_ms ?? 0)) / 1000)
              : "–"}
            sub="min:s" />
          <Stat label={t("sd.avgHr")} value={m?.avg_hr != null ? String(m.avg_hr) : "–"} sub="bpm" />
          <Stat label={t("sd.maxHr")} value={m?.max_hr != null ? String(m.max_hr) : "–"} sub="bpm" />
          {owned && !isPublic && <SessionBewertungKachel sessionId={session.id} />}
        </div>
      ) : (
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-7">
        {/* Wind, Paddeln, eFoil, SUP-Foil (Profil hauptzahl="gesamt"; SUP-Foil seit 07.12.2026, Paddle-up: das Paddeln
            zwischen den Laeufen gehoert zur Fahrt): Gesamtstrecke und Dauer der ganzen Fahrt ZUERST, die
            On-Foil-Zahlen folgen als zweite Angabe. Dauer = aktive Zeit im Zuschnitt (duration_ms,
            nie ended_at - started_at, s. api.ts). */}
        {/* Ski/Snowboard alpin (Jan, 07.12.2026): zuerst die Strecke auf Ski/Board (Summe der Abfahrten OHNE Lifte =
            foiling_distance_m), Hoehenmeter bergab und Dauer, danach die Gesamtstrecke MIT Lift. */}
        {/* Skitour (25.12.2026): zuerst die ganze Tour, dann Aufstieg (metrics.aufstieg, ohne Pausen) und Abfahrten. */}
        {session.sport_class === "ski_touring" && (
          <>
            <Stat label={t("sd.totalDistance")}
              value={a?.total_distance_m == null ? "–" : a.total_distance_m < 1000 ? String(Math.round(a.total_distance_m)) : (a.total_distance_m / 1000).toFixed(2)}
              sub={a?.total_distance_m != null && a.total_distance_m < 1000 ? "m" : "km"} />
            <Stat label={t("sd.duration")}
              value={session.duration_ms != null
                ? fmtMMSS(((session.trim_end_ms ?? session.duration_ms) - (session.trim_start_ms ?? 0)) / 1000)
                : "–"}
              sub="min:s" />
            {m?.aufstieg && <Stat label={t("sd.elevUphill")} value={String(m.aufstieg.hm)} sub="m" />}
            {m?.aufstieg && m.aufstieg.zeit_s > 0 && <Stat label={t("sd.climbTime")} value={fmtMMSS(m.aufstieg.zeit_s)} sub="min:s" />}
            {m?.aufstieg?.hm_h != null && <Stat label={t("sd.climbRate")} value={String(m.aufstieg.hm_h)} sub="m/h" />}
            {m?.hoehe?.ab != null && <Stat label={t("sd.elevDownhill")} value={String(m.hoehe.ab)} sub="m" />}
            <Stat label={t("sd.descentDist")}
              value={a?.foiling_distance_m == null ? "–" : a.foiling_distance_m < 1000 ? String(Math.round(a.foiling_distance_m)) : (a.foiling_distance_m / 1000).toFixed(2)}
              sub={a?.foiling_distance_m != null && a.foiling_distance_m < 1000 ? "m" : "km"} />
          </>
        )}
        {istSchnee && session.sport_class !== "ski_touring" && (
          <>
            <Stat label={t(session.sport_class === "ski_alpin" ? "sd.snowDistSki" : "sd.snowDistBoard")}
              value={a?.foiling_distance_m == null ? "–" : a.foiling_distance_m < 1000 ? String(Math.round(a.foiling_distance_m)) : (a.foiling_distance_m / 1000).toFixed(2)}
              sub={a?.foiling_distance_m != null && a.foiling_distance_m < 1000 ? "m" : "km"} />
            {m?.hoehe?.ab != null && <Stat label={t("sd.elevDownhill")} value={String(m.hoehe.ab)} sub="m" />}
            <Stat label={t("sd.duration")}
              value={session.duration_ms != null
                ? fmtMMSS(((session.trim_end_ms ?? session.duration_ms) - (session.trim_start_ms ?? 0)) / 1000)
                : "–"}
              sub="min:s" />
            <Stat label={t("sd.totalDistanceLift")}
              value={a?.total_distance_m == null ? "–" : a.total_distance_m < 1000 ? String(Math.round(a.total_distance_m)) : (a.total_distance_m / 1000).toFixed(2)}
              sub={a?.total_distance_m != null && a.total_distance_m < 1000 ? "m" : "km"} />
          </>
        )}
        {hauptGesamt && !istSchnee && (
          <>
            <Stat label={t("sd.totalDistance")}
              value={a?.total_distance_m == null ? "–" : a.total_distance_m < 1000 ? String(Math.round(a.total_distance_m)) : (a.total_distance_m / 1000).toFixed(2)}
              sub={a?.total_distance_m != null && a.total_distance_m < 1000 ? "m" : "km"} />
            <Stat label={t("sd.duration")}
              value={session.duration_ms != null
                ? fmtMMSS(((session.trim_end_ms ?? session.duration_ms) - (session.trim_start_ms ?? 0)) / 1000)
                : "–"}
              sub="min:s" />
          </>
        )}
        {/* Zusatzzahlen je Sportart (19.10.2026): Fahrten (Wind), Fahrzeit in Bewegung, Tempo ueber
            die ganze Fahrt, On-Foil-Anteil — vom Server aus Laeufen und Spur berechnet. */}
        {a?.sport_zahlen?.fahrten && <Stat label={t("sd.rides")} value={String(a.sport_zahlen.fahrten.length)} />}
        {a?.sport_zahlen?.fahrzeit_s != null && <Stat label={t("sd.movingTime")} value={fmtMMSS(a.sport_zahlen.fahrzeit_s)} sub="min:s" />}
        {a?.sport_zahlen?.tempo_kmh != null && <Stat label={t("sd.avgSpeedRide")} value={a.sport_zahlen.tempo_kmh.toFixed(1)} sub="km/h" />}
        {/* SUP (Nutzer-Wunsch 08.12.2026): Hoechsttempo der ganzen Fahrt neben dem On-Foil-Hoechsttempo der Laeufe. */}
        {a?.sport_zahlen?.tempo_max_kmh != null && <Stat label={t("sd.maxSpeedRide")} value={a.sport_zahlen.tempo_max_kmh.toFixed(1)} sub="km/h" />}
        {a?.sport_zahlen?.foil_anteil != null && !ohneFoil && <Stat label={t("sd.foilShare")} value={String(Math.round(a.sport_zahlen.foil_anteil * 100))} sub="%" />}
        {/* Downwind (12.12.2026, Rueckmeldung eines Downwind-Fahrers): schnellster Kilometer / schnellste 10 km der Session */}
        {a?.sport_zahlen?.schnellste?.["1000"] && <Stat label={t("rec.dwKm1")} value={fmtMMSS(a.sport_zahlen.schnellste["1000"].s)} sub={`${a.sport_zahlen.schnellste["1000"].kmh.toFixed(1)} km/h`} />}
        {a?.sport_zahlen?.schnellste?.["10000"] && <Stat label={t("rec.dwKm10")} value={fmtMMSS(a.sport_zahlen.schnellste["10000"].s)} sub={`${a.sport_zahlen.schnellste["10000"].kmh.toFixed(1)} km/h`} />}
        {/* Ski/Snowboard alpin (02.12.2026): Schwuenge aus dem GPS (server/app/analysis/schwung.py) */}
        {profil?.gruppe === "schnee" && m?.schwuenge && (() => { const w = m.schwuenge!; return <>
          <Stat label={t("sd.swTurns")} value={String(w.n)} sub={`← ${w.l} · ${w.r} →`} />
          {/* Max. Last statt Quer-g (05.12.2026, Jan: „weniger als 1 g gibt es nur bei Spruengen"): Last inkl. Schwerkraft,
              aus der Beschleunigung, sonst GPS sqrt(1+g_quer²) — bei aelteren Auswertungen aus g_max nachgerechnet.
              Den Lauf kennen wir nur fuer die GPS-Last (g_max_lauf); die Beschleunigungs-Last kann woanders liegen. */}
          {(() => {
            const lastMax = w.acc_max ?? w.last_max ?? (w.g_max != null ? Math.sqrt(1 + w.g_max * w.g_max) : null);
            if (lastMax == null) return null;
            return w.acc_max == null
              ? <ClickStat label={t("sd.swMaxLoad")} value={lastMax.toFixed(2)} sub="g"
                  runIdx={w.g_max_lauf ?? -1} selected={selectedRun} onSelect={setSelectedRun} />
              : <Stat label={t("sd.swMaxLoad")} value={lastMax.toFixed(2)} sub="g" />;
          })()}
          {w.radius_m != null && <Stat label={t("sd.swRadius")} value={String(Math.round(w.radius_m))} sub="m" />}
          {w.pro_min != null && <Stat label={t("sd.swRhythm")} value={w.pro_min.toFixed(1)} sub="/min" />}
        </>; })()}
        {/* Wave (19.10.2026): jeder Lauf ist eine Welle; Rauspaddeln = uebrige Fahrzeit in Bewegung. */}
        {a?.sport_zahlen?.wellen && <Stat label={t("sd.waves")} value={String(a.sport_zahlen.wellen.anzahl)} />}
        {a?.sport_zahlen?.wellen && <Stat label={t("sd.longestWave")} value={fmtMMSS(a.sport_zahlen.wellen.laengste_s)} sub={`min:s · ${a.sport_zahlen.wellen.laengste_m} m`} />}
        {a?.sport_zahlen?.wellen?.paddeln_s != null && <Stat label={t("sd.paddleTime")} value={fmtMMSS(a.sport_zahlen.wellen.paddeln_s)} sub="min:s" />}
        {/* Surffoil (Welle, 28.11.2026): Wellen innerhalb der Laeufe (server/app/welle_ozean.py) */}
        {a?.sport_zahlen?.wellen?.quelle === "wellen" && (() => { const w = a.sport_zahlen.wellen!; return <>
          {w.wellentempo_kmh != null && <Stat label={t("sd.waveSpeed")} value={w.wellentempo_kmh.toFixed(1)} sub="km/h" />}
          {w.vmax_kmh != null && <Stat label={t("sd.waveMaxSpeed")} value={w.vmax_kmh.toFixed(1)} sub="km/h" />}
          {w.verbunden_max != null && w.verbunden_max > 1 && <Stat label={t("sd.wavesInRow")} value={String(w.verbunden_max)} />}
          <Stat label={t("sd.waveTime")} value={fmtMMSS(w.reiten_s)} sub={w.anteil != null ? `min:s · ${Math.round(w.anteil * 100)} %` : "min:s"} />
          {w.rauspumpen_s != null && <Stat label={t("sd.pumpOutTime")} value={fmtMMSS(w.rauspumpen_s)} sub="min:s" />}
          {w.kurven != null && w.kurven > 0 && <Stat label={t("sd.waveTurns")} value={String(w.kurven)}
            sub={t("sd.waveTurnsSub", { b: String(w.bottom_turns ?? 0), c: String(w.cutbacks ?? 0) })} />}
        </>; })()}
        {/* Ohne Foil keine On-Foil-Strecke/-Zeit (Jan, 04.11.2026); Strecke, Fahrzeit und Tempo der Fahrt stehen oben. */}
        {!ohneFoil && <>
        <Stat label={t("stat.foiling")}
          value={a?.foiling_distance_m == null ? "–" : a.foiling_distance_m < 1000 ? String(Math.round(a.foiling_distance_m)) : (a.foiling_distance_m / 1000).toFixed(2)}
          sub={a?.foiling_distance_m != null && a.foiling_distance_m < 1000 ? "m" : "km"} />
        <Stat label={t("stat.foilingTime")} value={fmtMMSS(a?.foiling_time_s)} sub="min:s" />
        </>}
        {/* Ski/Snowboard (05.12.2026): Abfahrten statt Laeufe/Starts (Liftfahrten zaehlen nicht), dazu die Lifte. */}
        {istSchnee ? <>
          <Stat label={t("sd.descents")} value={String(m?.abfahrten ?? segs.length)} />
          {(m?.lifte?.length ?? 0) > 0 && <Stat label={t("sd.lift")} value={String(m!.lifte!.length)}
            sub={`${fmtMMSS(m!.lifte!.reduce((sum, l) => sum + (l.dauer_s ?? 0), 0))} min:s`} />}
          {/* Hoehenmeter bergab stehen seit 07.12.2026 vorn (s. o.); hier nur hoechster/tiefster Punkt. */}
          {m?.hoehe?.max != null && <Stat label={t("sd.elevRange")} value={`${m.hoehe.max} / ${m.hoehe.min}`} sub="m" />}
        </> : <RunsStartsStat runs={segs.length > 0 ? segs.length : ((a as { num_runs?: number } | null | undefined)?.num_runs ?? 0)} attempts={istPumpfoil ? (a?.start_attempts ?? null) : null} />}
        <Stat label={t("sd.avgSpeed")} value={kmh(m?.avg_speed_mps)} sub="km/h" />
        {/* Theoretische Leistung rechnet die Pump-Physik (Kadenz, Tempo) — nur, wo gepumpt wird. */}
        {pumpzahlen && session.foil?.span_cm && session.foil?.area_cm2 && session.foil?.thickness_mm && (
          <FoilPowerStat
            foil={{
              brand: session.foil.brand, model: session.foil.model, size: session.foil.size,
              span_cm: session.foil.span_cm, area_cm2: session.foil.area_cm2, thickness_mm: session.foil.thickness_mm,
            }}
            avgKmh={m?.avg_speed_mps != null ? m.avg_speed_mps * 3.6 : null}
            pumpHz={m?.avg_pump_hz ?? null}
            estimated={session.foil.thickness_estimated}
            weightKg={riderWeightFor(session, weightKg)}
          />
        )}

        <ClickStat label={t("sd.maxSpeed", { win })} value={maxSp.v != null ? (maxSp.v * 3.6).toFixed(1) : "–"} sub="km/h"
          runIdx={maxSp.i} selected={selectedRun} onSelect={setSelectedRun} />
        {/* Mindesttempo sagt bei Ski/Snowboard nichts (Abschwingen, Anstehen) — ausgeblendet (05.12.2026). */}
        {!istSchnee && <ClickStat label={t("sd.minSpeed", { win })} value={minSp.v != null ? (minSp.v * 3.6).toFixed(1) : "–"} sub="km/h"
          runIdx={minSp.i} selected={selectedRun} onSelect={setSelectedRun} />}
        {pumpzahlen && (
          <>
            <ClickStat label={t("sd.maxGlide")} value={maxGl.v != null ? maxGl.v.toFixed(1) : "–"} sub="s"
              runIdx={maxGl.i} selected={selectedRun} onSelect={setSelectedRun} />
            {/* Wake thief: nur die Pumps im gepumpten Teil — auf der Welle zaehlt die Analyse sonst mit (20.10.2026). */}
            <Stat label={t("stat.pumps")} value={wellePumpen ? String(wellePumpen.pumps)
              : a?.sport_zahlen?.wellen?.pumps_raus != null ? String(a.sport_zahlen.wellen.pumps_raus)   // Surffoil: nur beim Rauspumpen
              : a?.pump_count != null ? String(a.pump_count)
              : nennung?.pumps ? String(nennung.pumps.summe) : "–"}
              sub={(a as { pumps_quelle?: string } | null | undefined)?.pumps_quelle
                ? ft("session.laut", { quelle: (a as { pumps_quelle?: string }).pumps_quelle ?? "" })
                : a?.pump_count == null && nennung?.pumps ? ft("session.laut", { quelle: nennung.pumps.quelle })
                : hasPumpStats ? undefined : t("sd.phase2")} />
          </>
        )}
        {/* Takt laut Uhr (Suunto/SuuntoPlus, 16.11.2026): nur wenn wir selbst keinen Takt haben — die Angabe der Uhr, keine
            eigene Erkennung; dieselbe Einheit/Umschaltung wie die Pumpfrequenz. */}
        {!hasPumpStats && m?.uhr_takt_min != null && <PumpRateStat hz={m.uhr_takt_min / 60} label={t("sd.taktUhr")} />}
        {pumpzahlen && hasPumpStats && (
          <>
            <PumpRateStat hz={m!.avg_pump_hz!} />
            <Stat label={t("sd.avgDistPerPump")}
              value={a?.pump_count && a.foiling_distance_m != null ? (a.foiling_distance_m / a.pump_count).toFixed(1) : "–"} sub="m/Pump" />
          </>
        )}

        {/* Ø Puls auf dem Foil als Hauptzahl (Feedback Fahrer A, 01.11.2026); Tippen schaltet auf den Gesamtwert mit Pausen (Fall 2026-11-01-g)
            am Ufer um (Jan, 03.11.2026: wie die Pumpfrequenz, aber ohne Merken — Standard immer On-Foil). Ohne Laeufe
            gibt es keinen Foil-Wert, dann nur der Gesamtwert. */}
        {m?.avg_hr_foil != null && m.avg_hr != null
          ? <PulsStat foil={m.avg_hr_foil} gesamt={m.avg_hr} foilKey={istSchnee ? "sd.avgHrRuns" : "sd.avgHrFoil"} />
          : m?.avg_hr_foil != null
            ? <Stat label={t(istSchnee ? "sd.avgHrRuns" : "sd.avgHrFoil")} value={String(m.avg_hr_foil)} sub="bpm" />
            : <Stat label={t("sd.avgHr")} value={m?.avg_hr != null ? String(m.avg_hr) : "–"} sub="bpm" />}
        <Stat label={t("sd.maxHr")} value={m?.max_hr != null ? String(m.max_hr) : "–"} sub="bpm" />
        <ClickStat label={t("rec.longestRun")} value={longSeg.v != null ? fmtMMSS(longSeg.v) : "–"} sub="min:s"
          runIdx={longSeg.i} selected={selectedRun} onSelect={setSelectedRun} />
        <ClickStat label={t("rec.farthestRun")} value={farSeg.v != null ? fmtM(farSeg.v) : "–"} sub="m"
          runIdx={farSeg.i} selected={selectedRun} onSelect={setSelectedRun} />
        {/* „Rate this analysis" (22.10.2026): nur der Besitzer, Antworten nur fuer ihn + Admin */}
        {owned && !isPublic && <SessionBewertungKachel sessionId={session.id} />}
      </div>
      )}
      {/* Ski/Snowboard (07.12.2026): woher die Hoehe kommt — Aufnahmen ohne eigene Hoehe (Handy, Uhr-Apps) bekommen sie aus
          dem Gelaendemodell (server app/gelaende.py, Quellenangabe der Lizenz); ohne freigegebene Kachel keine Hoehenmeter. */}
      {istSchnee && (m?.hoehe?.quelle === "gelaende" || (!m?.hoehe && m?.hoehe_fehlt && m.hoehe_fehlt.grund !== "keine_spur")) && (
        <p className="mt-2 text-xs text-slate-400">
          {m?.hoehe?.quelle === "gelaende" ? t("sd.elevSourceDem") : t("sd.elevMissing")}
        </p>
      )}

      {/* Wind am Spot (Wind-Sportarten + Pumpfoil): Modellwerte, ausdruecklich keine Messung am Wasser. Der Pfeil
          zeigt, WOHIN der Wind weht (Richtung + 180), die Gradzahl, woher er kommt (Konvention). */}
      {wind?.mittel && (
        <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/40 px-3 py-2 text-sm">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-slate-200">
            <span className="font-semibold">{t("sd.wind")}</span>
            <span>
              {Math.round(wind.mittel.kmh_min)}–{Math.round(wind.mittel.kmh_max)} km/h
              <span className="text-slate-400"> ({(wind.mittel.kmh_min / 1.852).toFixed(0)}–{(wind.mittel.kmh_max / 1.852).toFixed(0)} kn)</span>
            </span>
            {wind.mittel.boeen_max_kmh != null && (
              <span>{t("sd.windGusts")} {Math.round(wind.mittel.boeen_max_kmh)} km/h</span>
            )}
            <span className="inline-flex items-center gap-1">
              {t("sd.windFrom")} {wind.mittel.richtung}°
              <svg viewBox="0 0 24 24" className="h-4 w-4 text-brand-500" style={{ transform: `rotate(${wind.mittel.richtung + 180}deg)` }} aria-hidden="true">
                <path d="M12 3l5 7h-3.5v11h-3V10H7z" fill="currentColor" />
              </svg>
            </span>
          </div>
          {wind.vorhersage && <div className="mt-0.5 text-amber-700 dark:text-amber-300">{t("sd.windForecast")}</div>}
          {/* Tempo je Windstaerke (19.10.2026): dieselbe Person bei aehnlichem Wind, nur aus dem Wind-Cache. */}
          {windVergleich && (
            <div className="mt-1 text-slate-300">
              {t("sd.windCompare", { a: String(windVergleich.wind_von), b: String(windVergleich.wind_bis),
                m: windVergleich.foil_kmh_mittel.toFixed(1), n: String(windVergleich.sessions), e: windVergleich.foil_kmh.toFixed(1) })}
            </div>
          )}
          {manoever?.zahlen && (
            <>
              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-slate-200">
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#a855f7]" />
                  <b>{t("sd.tacks")}</b> {ohneFoil ? manoever.zahlen.wende.durch + manoever.zahlen.wende.ab
                    : <>{manoever.zahlen.wende.durch} / {manoever.zahlen.wende.durch + manoever.zahlen.wende.ab} {t("sd.onFoil")}</>}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-[#f97316]" />
                  <b>{t("sd.jibes")}</b> {ohneFoil ? manoever.zahlen.halse.durch + manoever.zahlen.halse.ab
                    : <>{manoever.zahlen.halse.durch} / {manoever.zahlen.halse.durch + manoever.zahlen.halse.ab} {t("sd.onFoil")}</>}
                </span>
                {/* Drehungen am Stueck (ein Nutzer, 26.10.2026: „turns / Run will be more interesting"). */}
                {!ohneFoil && (manoever.zahlen.max_je_lauf ?? 0) > 1 && (
                  <span>{t("sd.maxTurnsRun", { n: String(manoever.zahlen.max_je_lauf) })}</span>
                )}
              </div>
            </>
          )}
          {/* Hoehe laufen (19.10.2026, Stand-Buch: hoehe): VMG zum Wind aus Spur + Modellwind, nur Anzeige. */}
          {manoever?.hoehe && (
            <>
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-slate-200">
                <b>{t("sd.upwind")}</b>
                <span>{t("sd.vmgBest", { v: manoever.hoehe.vmg_max_kmh.toFixed(1) })}</span>
                {manoever.hoehe.vmg_mittel_kmh != null && <span>{t("sd.vmgAvg", { v: manoever.hoehe.vmg_mittel_kmh.toFixed(1) })}</span>}
                {manoever.hoehe.am_wind_anteil != null && <span>{t("sd.upwindShare", { p: String(Math.round(manoever.hoehe.am_wind_anteil * 100)) })}</span>}
                <span>{t("sd.heightGained", { km: (manoever.hoehe.hoehe_m / 1000).toFixed(1) })}</span>
                {manoever.hoehe.winkel_med != null && <span>{t("sd.angleToWind", { a: String(manoever.hoehe.winkel_med) })}</span>}
              </div>
            </>
          )}
        </div>
      )}

      {/* KEINE sichtbare Zeile mit dem Fahrergewicht (Jan, 27.08.: „das muss doch nicht noch extra
          zur Schau getragen werden"). Sie war nur solange sinnvoll, wie die Leistung mit dem
          Standardgewicht gerechnet wurde und die Zahl dadurch unerklaerlich war — jetzt gilt das
          Gewicht des Besitzers, die Zahl stimmt, und die Rechengrundlage steht wie vorher im
          (i)-Tooltip der Kachel (`power.tip`). */}


      <div
        className={fullscreen ? "fixed inset-0 z-[2000] flex flex-col bg-slate-950" : "mt-5"}
        style={fullscreen ? {
          paddingTop: "env(safe-area-inset-top)", paddingBottom: "env(safe-area-inset-bottom)",
          paddingLeft: "env(safe-area-inset-left)", paddingRight: "env(safe-area-inset-right)",
        } : undefined}
      >
        {/* Ohne eine einzige Position (Hinweis darunter) Karte samt Leisten ausblenden — sonst bleibt
            nur eine leere Flaeche (Jan, 21.10.2026). Ausgeblendet statt entfernt: Leaflet haengt am mapRef. */}
        <div className={`flex flex-wrap items-center gap-2 ${fullscreen ? "shrink-0 p-2" : ""} ${ohneKarte ? "hidden" : ""}`}>
          <span className="text-xs text-slate-400">{t("sd.coloring")}</span>
          <ModeButton active={colorMode === "speed"} onClick={() => setColorMode("speed")}>{t("sd.colorSpeed")}</ModeButton>
          <ModeButton active={colorMode === "hr"} onClick={() => setColorMode("hr")}>{t("sd.colorPulse")}</ModeButton>
          {hasPump && pumpzahlen && (
            <ModeButton active={colorMode === "pump"} onClick={() => setColorMode("pump")}>{t("sd.colorPumpHz", { unit: pf.suffix })}</ModeButton>
          )}
          {optimalKmh != null && (
            <ModeButton active={colorMode === "optimal"} onClick={() => setColorMode("optimal")}>{t("sd.colorOptimal")}</ModeButton>
          )}
          {hasTurns && (
            <ModeButton active={colorMode === "turns"} onClick={() => setColorMode("turns")}>{istSchnee ? t("sd.swTurns") : "Carves"}</ModeButton>
          )}
          {gleitenMoeglich && (
            <ModeButton active={colorMode === "glides"} onClick={() => setColorMode("glides")}>{t("sd.glides")}</ModeButton>
          )}
          {!!welleOzean?.wellen?.length && (
            <ModeButton active={colorMode === "welle"} onClick={() => setColorMode("welle")}>{t("sd.colorWave")}</ModeButton>
          )}
          {colorMode === "welle" && !!welleOzean?.wellen?.length && (
            <span className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
              {([[WELLE_FARBE, "sd.legWave"], [PUMP_RAUS_FARBE, "sd.legPumpOut"], [WELLEN_KURVE_FARBE.bottom, "sd.legBottom"],
                 [WELLEN_KURVE_FARBE.cutback, "sd.legCutback"], [WELLEN_KURVE_FARBE.kurve, "sd.legTurn"]] as const).map(([f, k]) => (
                <span key={k} className="inline-flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: f }} />{t(k)}</span>
              ))}
            </span>
          )}
          {(colorMode === "speed" || colorMode === "optimal" || colorMode === "glides") && (
            <>
              <span className="ml-2 text-xs text-slate-400">{t("sd.smoothing")}</span>
              {(["1", "3", "5"] as const).map((w) => (
                <button
                  key={w}
                  onClick={() => setWin(w)}
                  className={`rounded-lg px-2.5 py-1 text-xs ${win === w ? "bg-brand-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-200"}`}
                >
                  {w}s
                </button>
              ))}
            </>
          )}
          {karteGanzMoeglich && (
            <>
              <span className="ml-2 text-xs text-slate-400">|</span>
              <ModeButton active={!ganzeFahrt} onClick={() => setGanzeFahrt(false)}>{t(ohneFoil ? "sd.rides" : "sd.mapOnFoil")}</ModeButton>
              <ModeButton active={ganzeFahrt} onClick={() => setGanzeFahrt(true)}>{t("sd.mapWhole")}</ModeButton>
            </>
          )}
          {/* Nur wenn es wirklich Pumps/Schlaege zu zeichnen gibt (Jan, 28.11.2026) — ohne Bewegungsdaten (GPS only)
              erkennen wir keine, der Knopf haette nichts geschaltet. Bedingung = genau das, was unten gezeichnet wird. */}
          {(schlagSport ? !!paddel?.schlag_pkt?.length
            : pumpzahlen && (session?.analysis?.segments ?? []).some((g: any) => g.pump_idx?.length)) && (
          <button
            onClick={() => setShowPumps((v) => !v)}
            className={`ml-2 rounded-lg px-2.5 py-1 text-xs ${showPumps ? "bg-brand-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-200"}`}
          >
            {/* SUP (Jan, 20.10.2026): dort sind es Paddelschlaege, keine Pumps. */}
            <span className="inline-flex items-center gap-1">{schlagSport ? t("sd.strokes") : t("stat.pumps")} {showPumps ? <EyeIcon className="h-3.5 w-3.5" /> : <EyeOffIcon className="h-3.5 w-3.5" />}</span>
          </button>
          )}
          {/* Ebenen ein/aus wie die Pumps (Jan, 28.11.2026: „die einfaerbungen muss man getrennt ein/ausschalten koennen") */}
          {([
            [!!(wellePumpen?.linien ?? welleOzean?.linien)?.length && colorMode !== "welle", showWellen, setShowWellen, t("sd.waves")],
            [!!welleOzean?.kurven_liste?.length, showKurven, setShowKurven, t("sd.waveTurns")],
            [!!manoever?.items?.length, showManoever, setShowManoever, `${t("sd.tacks")}/${t("sd.jibes")}`],
            [!!paddel?.versuche?.length, showPaddel, setShowPaddel, t("sd.attempts")],
          ] as const).map(([da, an, setze, label]) => da && (
            <button key={label} onClick={() => setze((v) => !v)}
              className={`ml-1 rounded-lg px-2.5 py-1 text-xs ${an ? "bg-brand-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-200"}`}>
              <span className="inline-flex items-center gap-1">{label} {an ? <EyeIcon className="h-3.5 w-3.5" /> : <EyeOffIcon className="h-3.5 w-3.5" />}</span>
            </button>
          ))}
          {/* Sprint-Ebene (s. sprintEbene): je eine Kategorie, ein/aus wie die Pumps. */}
          {sprintSport && ([["sprint_60s", "1 min"], ["sprint_100m", "100 m"]] as const).map(([kz, label]) => sprintJeLauf[kz].size > 0 && (
            <button key={kz} onClick={() => setSprintEbene((v) => (v === kz ? "" : kz))}
              className={`ml-1 rounded-lg px-2.5 py-1 text-xs ${sprintEbene === kz ? "bg-fuchsia-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-200"}`}>
              <span className="inline-flex items-center gap-1">{label} {sprintEbene === kz ? <EyeIcon className="h-3.5 w-3.5" /> : <EyeOffIcon className="h-3.5 w-3.5" />}</span>
            </button>
          ))}
          {/* Nur zeigen, wenn es wirklich etwas zu zeigen gibt: mehr Versuche als Läufe heißt,
              dass Anläufe dabei waren, aus denen kein Lauf wurde. Beides steht schon in der
              Session-Antwort — kein zusätzlicher Aufruf nur für die Frage, ob der Schalter hin soll. */}
          {istPumpfoil && (attemptSegs === null || attemptSegs.length > 0) && (
            <button
              onClick={() => setShowAttempts((v) => !v)}
              title={t("sd.showAttemptsHint")}
              className={`ml-1 rounded-lg px-2.5 py-1 text-xs ${showAttempts ? "bg-amber-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200"}`}
            >
              <span className="inline-flex items-center gap-1">{t("sd.showAttempts")} {showAttempts ? <EyeIcon className="h-3.5 w-3.5" /> : <EyeOffIcon className="h-3.5 w-3.5" />}</span>
            </button>
          )}
          {selectedRun != null && (
            <button onClick={() => setSelectedRun(null)} title={t("sd.clearSelection")} className="ml-1 rounded bg-slate-800 px-2 py-1 text-slate-200 hover:bg-slate-700">
              <CloseIcon className="h-3.5 w-3.5" />
            </button>
          )}
          <button
            onClick={() => setFullscreen((v) => !v)}
            className="ml-auto rounded-lg bg-slate-800 px-3 py-1 text-sm text-slate-200 hover:bg-slate-700"
          >
            {fullscreen ? t("sd.close") : t("sd.fullscreen")}
          </button>
        </div>


        {/* Aufnahme ohne eine einzige Position: hier stand bisher eine leere Karte und sonst
            nichts. Am 07.09.2026 nachgezählt: 199 solche Sessions bei 82 Nutzern, und 11 Nutzer
            haben AUSSCHLIESSLICH solche — sechs davon nach einem einzigen Versuch. Für die
            entscheidet genau diese Seite, ob sie es nochmal probieren. Also sagen wir, was
            passiert ist, statt sie ratlos vor einer grauen Fläche zu lassen. */}
        {/* Tanz zeichnet absichtlich ohne GPS auf — dort waere der Hinweis „warte auf GPS" falsch. */}
        {ohneOrtung && ersatz && <ErsatzbildAllein e={ersatz} />}
        {/* Partner-Session ohne Stufe 2 hat keine Spur, das ist kein GPS-Fehler (03.12.2026) */}
        {ohneOrtung && !ersatz && !istSeil && session.sport !== "dance" && !session.fed_uuid && (
          <div className="mb-3 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-800 dark:text-amber-200">
            <p className="font-semibold">{t("sd.noFix.title")}</p>
            <p className="mt-1">{t("sd.noFix.text")}</p>
          </div>
        )}

        {/* KEINE Card (backdrop-blur = Containing-Block). Vollbild: Karte füllt den
            flex-1-Bereich; Karte selbst nur height:100% (kein position-Hack). */}
        <div className={`relative ${fullscreen ? "min-h-0 flex-1" : "overflow-hidden rounded-2xl border border-slate-800"} ${ohneKarte ? "hidden" : ""}`}>
          <div
            ref={mapRef}
            style={{ width: "100%", height: fullscreen ? "100%" : "60vh", minHeight: fullscreen ? undefined : 320 }}
          />
          {ersatz && !ohneOrtung && <ErsatzbildUeberKarte e={ersatz} />}
          {/* Live-Werte beim Abspielen (rechts oben, gestapelt) — für Screen-Recording-Videos */}
          {playMode && showReadout && readout && (
            <div className="pointer-events-none absolute right-3 top-3 z-[1000] flex flex-col items-end gap-2">
              <div className="rounded-xl bg-slate-950/70 px-3 py-1.5 text-right backdrop-blur-sm ring-1 ring-white/10">
                <div className="text-[10px] font-medium uppercase tracking-wide text-slate-300">{t("sd.roSpeed")}</div>
                <div className="text-2xl font-bold leading-tight tabular-nums text-brand-600 dark:text-brand-300">
                  {readout.v.toFixed(1)} <span className="text-sm font-semibold text-slate-300">km/h</span>
                </div>
              </div>
              <div className="rounded-xl bg-slate-950/70 px-3 py-1.5 text-right backdrop-blur-sm ring-1 ring-white/10">
                <div className="text-[10px] font-medium uppercase tracking-wide text-slate-300">{t("sd.roDist")}</div>
                <div className="text-2xl font-bold leading-tight tabular-nums text-brand-600 dark:text-brand-300">
                  {readout.d < 1000 ? Math.round(readout.d) : (readout.d / 1000).toFixed(2)}
                  <span className="ml-0.5 text-sm font-semibold text-slate-300">{readout.d < 1000 ? "m" : "km"}</span>
                </div>
              </div>
              {/* Puls nur, wenn die Session einen hat — sonst stünde dort dauerhaft ein Strich.
                  Label ist der vorhandene Feldname (field.2 = „Puls"), kein neuer Text. */}
              {readout.hr != null && (
                <div className="rounded-xl bg-slate-950/70 px-3 py-1.5 text-right backdrop-blur-sm ring-1 ring-white/10">
                  <div className="text-[10px] font-medium uppercase tracking-wide text-slate-300">{t("field.2")}</div>
                  <div className="text-2xl font-bold leading-tight tabular-nums text-brand-600 dark:text-brand-300">
                    {readout.hr} <span className="text-sm font-semibold text-slate-300">bpm</span>
                  </div>
                </div>
              )}
              {/* Ski/Snowboard (05.12.2026): Radius des Schwungs und Last inkl. Schwerkraft unter dem Abspielkopf, nach Last
                  gefaerbt. Quer-g allein zeigte Werte unter 1 g, die es ausser bei Spruengen nicht gibt (Jan). Last kommt
                  vom Server je Track-Punkt (0 ausserhalb der Laeufe → Badge weg); fehlt sie (aeltere Fassung), aus Quer-g. */}
              {istSchnee && carveData && (() => {
                // Wie das Tempo zwischen den GPS-Punkten interpolieren (12.12.2026, Jan: „g-Kraft hinkt hinterher" — vorher
                // stand bis zu 1 s lang der Wert des zuletzt ueberfahrenen Punkts). Radius: naechster Punkt.
                const { i, j, f } = readout;
                const lastAn = (k: number): number | null => {
                  const gk = carveData.g[k];
                  const x = carveData.last ? carveData.last[k] : gk != null && gk > 0 ? Math.sqrt(1 + gk * gk) : null;
                  return x != null && x > 0 ? x : null;
                };
                const la = lastAn(i), lb = j !== i ? lastAn(j) : la;
                const lastRoh = la != null && lb != null ? la + (lb - la) * f : f < 0.5 ? la : lb;
                const n = f < 0.5 ? i : j;
                const cv = carveData.carves.find((c) => c.i0 <= n && n <= c.i1);
                const last = lastRoh != null && lastRoh > 0 ? lastRoh : null;
                const farbe = schwungLastFarbe(last);
                return (<>
                  <div className="rounded-xl bg-slate-950/70 px-3 py-1.5 text-right backdrop-blur-sm ring-1 ring-white/10">
                    <div className="text-[10px] font-medium uppercase tracking-wide text-slate-300">{t("sd.roRadius")}</div>
                    <div className={`text-2xl font-bold leading-tight tabular-nums ${cv?.radius_m != null ? farbe : "text-slate-100"}`}>
                      {cv?.radius_m != null ? Math.round(cv.radius_m) : "–"}
                      {cv?.radius_m != null && <span className="ml-0.5 text-sm font-semibold text-slate-300">m</span>}
                    </div>
                  </div>
                  {last != null && <div className="rounded-xl bg-slate-950/70 px-3 py-1.5 text-right backdrop-blur-sm ring-1 ring-white/10">
                    <div className="text-[10px] font-medium uppercase tracking-wide text-slate-300">{t("sd.roLoad")}</div>
                    <div className={`text-2xl font-bold leading-tight tabular-nums ${farbe}`}>
                      {last.toFixed(2)}
                      <span className="ml-0.5 text-sm font-semibold text-slate-300">g</span>
                    </div>
                  </div>}
                </>);
              })()}
            </div>
          )}
        </div>

        {/* 1. Lauf-Auswahl, Brett-Schalter und Lage-Ansicht.

            REIHENFOLGE HAENGT AN DER ANSICHT (Jan, 20.09.): in der Lage-Ansicht sollen Karte,
            Animation und Kurven ohne Trenner hintereinanderstehen, damit alles zusammen auf
            EINEN Bildschirm passt. Die Bedienelemente wandern dafuer unter die Kurven. In der
            normalen Kartenansicht bleibt alles, wo es war. Im Vollbild ebenfalls — dort haben
            die Lauf-Knoepfe eine eigene Leiste, die oben bleiben muss. */}
        {/* Events, fuer die die Session zaehlt (Jan, 16.11.2026): je laufbezogener Kategorie, in der die Session einen Wert
            hat, ein anklickbares Kennzeichen (an/aus hebt das Stueck des gewaehlten Laufs hervor und zeigt dessen Wert) —
            kein Dropdown, nichts doppelt. Eventtitel gekuerzt, voll im Tooltip; der Link zum Event am Ende. */}
        {!fullscreen && (session?.events ?? []).length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {(session?.events ?? []).map((ev) => {
              const kurz = ev.titel.length > 24 ? `${ev.titel.slice(0, 23).trimEnd()}…` : ev.titel;
              const sp = session?.analysis?.sprints;
              const mitWert = ev.kategorien.filter((k) => (sp?.best?.[k] ?? 0) > 0);
              const rang = (k: string) => ev.plaetze.find((p) => p.kennzahl === k)?.rang;
              const zumEvent = (
                <Link key={`l${ev.id}`} to={`/teams/${ev.team_slug}/events/${ev.id}`} title={ev.titel}
                  className="rounded-lg p-1 text-fuchsia-700 hover:bg-fuchsia-500/10 dark:text-fuchsia-300">
                  <LinkIcon className="h-4 w-4" />
                </Link>
              );
              if (mitWert.length === 0)
                return [
                  <Link key={ev.id} to={`/teams/${ev.team_slug}/events/${ev.id}`} title={ev.titel}
                    className="rounded-lg border-2 border-fuchsia-500 px-2 py-1 text-xs font-semibold text-fuchsia-700 hover:underline dark:text-fuchsia-300">
                    {t("sd.eventZaehlt", { titel: kurz, n: ev.laeufe_ms.length })}
                  </Link>,
                ];
              return [
                ...mitWert.map((k) => {
                  const an = sprintKz === k;
                  const kz = kennzahl(k);
                  const r = rang(k);
                  return (
                    <button key={`${ev.id}-${k}`} title={`${ev.titel} · ${t(kz.labelKey)} — ${t("sd.eventKategorieHinweis")}`}
                      onClick={() => { if (an) { setEventKat(""); setSelectedRun(null); } else setEventKat(k); }}
                      className={`inline-flex items-center gap-1.5 rounded-lg border-2 border-fuchsia-500 px-2 py-1 text-xs font-semibold ${an ? "bg-fuchsia-500 text-slate-950" : "text-fuchsia-700 hover:bg-fuchsia-500/10 dark:text-fuchsia-300"}`}>
                      {kurz} · {t(kz.labelKey)}{r ? ` · #${r}` : ""}
                      {an && sprintHL && (() => {
                        const ab = sprintHL.a - ((segs[sprintHL.i] as any)?.t_start_session_ms ?? sprintHL.a);
                        return <span className="tabular-nums">· {kz.fmt(sprintHL.wert)}{ab > 0 ? ` · +${Math.floor(ab / 60000)}:${String(Math.round(ab / 1000) % 60).padStart(2, "0")}` : ""}</span>;
                      })()}
                    </button>
                  );
                }),
                zumEvent,
              ];
            })}
          </div>
        )}
        {(() => {
          const untenAnordnen = zeigeLage && !fullscreen;

          const laufWahl = segs.length > 0 && !istSeil && (   // Seilspringen: keine Karte, die Tabelle reicht
            <div className={`flex flex-wrap items-center gap-1.5 ${fullscreen
              ? "shrink-0 bg-slate-950 px-2 pt-2"
              /* In der Lage-Ansicht traegt die gemeinsame Zeile mit den Startversuchen den
                 Abstand (s. unten), sonst stuende er zweimal drin. */
              : untenAnordnen ? "" : "mt-3"}`}>
              <span className="mr-1 text-xs text-slate-400">{t("sd.run")}</span>
              <span className="mr-1 hidden items-center gap-1 text-[10px] text-slate-500 sm:inline-flex"
                title={t("sd.hotkeysTitle")}><KeyboardIcon className="h-3.5 w-3.5" /> 1–9 · ←→ · F{playMode ? " · ␣" : ""}</span>
              {zeitfolge(segs).map((i) => (
                <button
                  key={i}
                  onClick={() => { setSelectedRun(selectedRun === i ? null : i); setSelectedAttempt(null); }}
                  className={`rounded-lg px-2.5 py-1 text-xs tabular-nums ${selectedRun === i ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"} ${playRunIdx === i ? "ring-2 ring-brand-400" : ""}`}
                >
                  {laufNr(segs, i)}
                  {sprintEbene && sprintEbeneDaten?.get(i) && (
                    // Wie in der Event-Wertung (Jan 17.11.): 100 m = Zeit + km/h, 1 min = km/h + Strecke; Sprint-Farbe.
                    <span className={`ml-1.5 font-semibold ${selectedRun === i ? "" : "text-fuchsia-700 dark:text-fuchsia-300"}`}>
                      {kennzahl(sprintEbene).fmt(sprintEbeneDaten.get(i)!.wert)}
                    </span>
                  )}
                </button>
              ))}
              {/* Sprint-Fassung (Jan 18.11.2026): klein neben den Lauf-Knoepfen, nur bei aktiver Sprint-Anzeige. V7 ab
                  18.11. 07:00 UTC, aeltere bleiben bei ihrer Fassung (nie rueckwirkend). Link zum Nerd-Artikel. */}
              {sprintEbene && sprintEbeneDaten && sprintEbeneDaten.size > 0 && session?.analysis?.sprints?.v && (
                <Link to="/nerd-analysen-sprints" title={t("sd.sprintVersion", { v: session.analysis.sprints.v })}
                  className="ml-1 text-[10px] font-medium text-slate-500 hover:text-fuchsia-700 hover:underline dark:hover:text-fuchsia-300">
                  V{session.analysis.sprints.v}
                </Link>
              )}
              {(selectedRun != null || selectedAttempt != null) && (
                <button
                  onClick={() => { setSelectedRun(null); setSelectedAttempt(null); }}
                  className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                >
                  {t("sd.allRuns")}
                </button>
              )}
            </div>
          );

          // Startversuche als eigene Knoepfe (Jan, 21.09.: „vielleicht auch die Startversuche
          // auswaehlbar machen als weitere Buttons neben den Laeufen"). Bewusst eine eigene
          // Reihe in Bernstein — es sind KEINE Laeufe, und die Nummerierung soll sich nicht
          // mit der der Laeufe vermischen. Nur in der Lage-Ansicht: dort schneiden sie den
          // Zeitraum zu, auf der Karte gibt es dafuer schon den Anzeigen-Schalter.
          const versuchWahl = untenAnordnen && (attemptSegs?.length ?? 0) > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs text-slate-400">{t("sd.attemptsLabel")}</span>
              {attemptSegs!.map((v, i) => (
                <button
                  key={i}
                  title={`${v.distance_m} m · ${v.duration_s.toFixed(0)} s`}
                  onClick={() => {
                    const an = selectedAttempt === i ? null : i;
                    setSelectedAttempt(an);
                    if (an != null) { setSelectedRun(null); setShowAttempts(true); }
                  }}
                  className={`rounded-lg px-2.5 py-1 text-xs tabular-nums ${selectedAttempt === i
                    ? "bg-amber-500 font-semibold text-slate-950"
                    : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}
                >
                  {i + 1} <span className="opacity-70">· {Math.round(v.distance_m)} m</span>
                </button>
              ))}
            </div>
          );

          // Die Ansicht selbst haengt am `progress` der Karte — eine zweite Zeitachse zu bauen
          // waere genau der Fehler, der `syncPlayback` schon 14 % Drift gekostet hat.
          const lageAnsicht = untenAnordnen && (
            <div className="mt-3">
              <BoardAttitude sessionId={session.id} run={selectedRun}
                vonMs={versuchFenster?.[0] ?? null}
                bisMs={versuchFenster?.[1] ?? null}
                progress={progress} playMode={playMode} playTMs={playTMs}
                onZeit={zeigeZeitAufKarte} onHinweis={setLageHinweis}
                randS={LAGE_RAND_S} token={token}
                startedAt={session.started_at} tz={session.tz}
                pausen={session.pause_windows ?? []} />
            </div>
          );

          return (
            <>
              {!untenAnordnen && laufWahl}
              {lageAnsicht}
              {/* Laeufe und Startversuche NEBENEINANDER in einer Zeile (Jan, 22.09.2026) — zwei
                  Zeilen untereinander kosteten Hoehe, und die Lage-Ansicht soll mit Karte und
                  Kurven zusammen auf einen Bildschirm passen. Bei schmalem Fenster bricht die
                  Versuchs-Gruppe als Ganzes um, nicht mitten in den Knoepfen. */}
              {untenAnordnen && (laufWahl || versuchWahl) && (
                <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2">
                  {laufWahl}
                  {versuchWahl}
                </div>
              )}
            </>
          );
        })()}

        {/* 2. Skala der Farbverteilung + Geschwindigkeitsanzeige. */}
        <div className={`flex flex-wrap items-center gap-4 px-1 ${fullscreen ? "shrink-0 bg-slate-950 p-2" : "mt-2"} ${ohneKarte ? "hidden" : ""}`}>
          {colorMode === "turns" ? (
            // Kurvenlage-Farbverlauf + Carve-Zähler nach Drehung (nur Anzeige, NICHT Rekorde/Stats).
            // Untere Hälfte fix (grün 0,1 → gelb 0,35 → rot 0,6), oberhalb 0,6 g bis zum Lauf-Max
            // gestreckt (rot → magenta → weiß). Gradient-Stops entsprechend positioniert.
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-300">
              <span className="inline-flex items-center gap-1 text-slate-400">
                <span className="inline-block h-2.5 w-16 rounded" style={{ background: (() => {
                  if (carveGMax <= 0.6) return "linear-gradient(90deg,#22c55e,#eab308,#dc2626)";
                  const span = carveGMax - 0.1;
                  const y = Math.round(((0.35 - 0.1) / span) * 100);
                  const r = Math.round(((0.6 - 0.1) / span) * 100);
                  const mp = Math.round((((0.6 + carveGMax) / 2 - 0.1) / span) * 100);
                  return `linear-gradient(90deg,#22c55e 0%,#eab308 ${y}%,#dc2626 ${r}%,#d946ef ${mp}%,#ffffff 100%)`;
                })() }} />
                {/* Last inkl. Grund-g (Jan 06.12.2026): Farbe weiter nach Quer-g, die Zahlen als √(1+g²) */}
                {`${[0.1, carveGMax <= 0.6 ? 0.6 : carveGMax].map((g) => Math.sqrt(1 + g * g).toFixed(2).replace(".", ",")).join("–")} g ${t("sd.roLoad")}`}
              </span>
              {istSchnee ? (() => {
                // Ski/Snowboard: Grad-Buckets sagen bei Schwuengen (40–120°) nichts — Schwuenge je Seite + hoechste Last
                // inkl. Schwerkraft (05.12.2026; Beschleunigung, sonst GPS, sonst aus Quer-g nachgerechnet).
                const cs = carveData?.carves ?? [];
                const nl = cs.filter((c) => c.dir === "L").length, nr = cs.length - nl;
                const lastMax = cs.reduce((mx, c) => Math.max(mx, c.acc_max ?? c.last_g_max ?? Math.sqrt(1 + c.peak_g * c.peak_g)), 0);
                return <>
                  <span className={nl ? "font-bold text-slate-100" : "text-slate-500"}>{t("sd.swLeftN", { n: nl })}</span>
                  <span className={nr ? "font-bold text-slate-100" : "text-slate-500"}>{t("sd.swRightN", { n: nr })}</span>
                  {lastMax > 0 && <span className="font-bold text-slate-100">{t("sd.swMaxLoad")}: {lastMax.toFixed(2)} g</span>}
                  {(carveData?.lifte?.length ?? 0) > 0 && <LiftLegende />}
                </>;
              })() : <>
                <span className={carveData?.counts.s ? "font-bold text-slate-100" : "text-slate-500"}>90–180°: {carveData?.counts.s ?? 0}</span>
                <span className={carveData?.counts.m ? "font-bold text-slate-100" : "text-slate-500"}>180–360°: {carveData?.counts.m ?? 0}</span>
                <span className={carveData?.counts.l ? "font-bold text-slate-100" : "text-slate-500"}>&gt;360°: {carveData?.counts.l ?? 0}</span>
              </>}
            </span>
          ) : (
            // Glides: Gleitphasen in der Tempo-Farbe -> dieselbe Tempo-Legende samt Skala (s. unten).
            <Legend mode={colorMode === "glides" ? "speed" : colorMode} hrRange={hrRange} speedRange={[speedMin, speedMax]} pumpRange={pumpRange} optimal={optimalKmh} />
          )}
          {/* Lifte werden in jeder Faerbung gezeichnet (Gesamtansicht) — Legende auch ausserhalb der Schwung-Ansicht. */}
          {istSchnee && colorMode !== "turns" && selectedRun == null && (carveData?.lifte?.length ?? 0) > 0 && (
            <span className="text-xs"><LiftLegende /></span>
          )}
          {(colorMode === "speed" || colorMode === "glides") && (
            <span className="flex items-center gap-1 text-xs text-slate-300">
              <label className="mr-1 flex items-center gap-1" title={t("sd.autoScaleTitle")}>
                <input type="checkbox" checked={autoScaleOn} onChange={(e) => toggleAuto(e.target.checked)} className="accent-brand-500" />
                {t("sd.auto")}
              </label>
              {t("sd.scale")}
              <input
                type="number" min={0} max={50} value={speedMin} disabled={autoScaleOn}
                onChange={(e) => saveScale(Number(e.target.value), speedMax)}
                className="w-14 rounded bg-slate-800 px-2 py-1 text-slate-100 disabled:opacity-50"
              />
              –
              <input
                type="number" min={0} max={50} value={speedMax} disabled={autoScaleOn}
                onChange={(e) => saveScale(speedMin, Number(e.target.value))}
                className="w-14 rounded bg-slate-800 px-2 py-1 text-slate-100 disabled:opacity-50"
              />
              km/h
            </span>
          )}
        </div>

        {/* 2b. Gleitphasen als Liste (Jan, 03.10.2026: „jeden Glide mit Uhrzeit und Dauer unter der
            Karte, auch wenn die Anzeige in der Karte nicht aktiviert ist"). Ein Tipp waehlt den Lauf
            und blendet die Gleitphasen auf der Karte ein. Uhrzeit = Wanduhr (Pausen eingerechnet). */}
        {!fullscreen && pumpzahlen && (() => {
          const segsG: any[] = session?.analysis?.segments ?? [];
          const alle = segsG.flatMap((g: any, ri: number) =>
            ((g.glides ?? []) as number[][]).map((x) => ({ lauf: ri, d: x[2], t: x.length > 3 ? x[3] : null })));
          const liste = selectedRun != null ? alle.filter((x) => x.lauf === selectedRun) : alle;
          if (!alle.length) return null;
          const startMs = new Date(session!.started_at).getTime();
          // Mehr als GLIDES_KURZ: nur die laengsten zeigen, Rest auf Knopfdruck (Nutzerhinweis 11.11.2026: „eine ellenlange
          // Liste mit glides … das braucht doch keiner"). Reihenfolge der gezeigten bleibt zeitlich.
          const lang = liste.length > GLIDES_KURZ && !alleGlides;
          const grenze = lang ? [...liste].sort((a, b) => b.d - a.d)[GLIDES_KURZ - 1].d : -1;
          let rest = GLIDES_KURZ;
          const gezeigt = lang ? liste.filter((x) => x.d >= grenze && rest-- > 0) : liste;
          return (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 px-1">
              <span className="mr-1 text-xs text-slate-400">{t("sd.glides")} ({liste.length}){lang ? ` · ${t("sd.glidesTop")}` : ""}</span>
              {gezeigt.map((x, i) => (
                <button key={i}
                  onClick={() => { setSelectedRun(x.lauf); setColorMode("glides"); }}
                  className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs tabular-nums text-slate-200 hover:bg-slate-700">
                  #{x.lauf + 1}
                  {x.t != null && <span className="opacity-70"> · {session!.zeit_verborgen ? relZeit(wanduhrMs(session!.pause_windows, x.t))
                    : fmtTime(new Date(startMs + wanduhrMs(session!.pause_windows, x.t)).toISOString(), session!.tz,
                    { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span>}
                  <span className="font-semibold"> · {x.d.toFixed(1)} s</span>
                </button>
              ))}
              {liste.length > GLIDES_KURZ && (
                <button onClick={() => setAlleGlides(!alleGlides)} className="px-1 text-xs text-slate-400 underline hover:text-slate-200">
                  {alleGlides ? t("sd.glidesTop") : t("sd.glidesAll", { n: String(liste.length) })}
                </button>
              )}
            </div>
          );
        })()}

        {/* 2c. Carves/Schwuenge als Liste (Jan 06.12.2026: „so eine Liste der Carves mit der Gradzahl und der
            Max-G-Zahl … zum Draufklicken und dann anzeigen … lila hinterlegt"; seit 06.12. auch Pumpfoil-Carves, Jan: „ja bitte").
            Wie die Gleitphasen-Liste: Lauf, Seite,
            Winkel, hoechste Last inkl. Grund-g; ein Tipp schaltet die Schwung-Faerbung ein, waehlt den Lauf, legt ein
            Lila-Band unter den Bogen und zoomt hin; nochmal tippen hebt die Auswahl auf. Viele: erst die haertesten. */}
        {!fullscreen && hasTurns && (() => {
          const laufVon = (i0: number) => segs.findIndex((g: any) => g.i_start <= i0 && i0 <= g.i_end);
          const alle = carveData!.carves.map((c, ci) => ({
            ci, lauf: laufVon(c.i0), rot: Math.abs(c.rot), dir: c.dir,
            last: (c as { acc_max?: number }).acc_max ?? (c as { last_g_max?: number }).last_g_max ?? Math.sqrt(1 + c.peak_g * c.peak_g),
          }));
          const liste = selectedRun != null ? alle.filter((x) => x.lauf === selectedRun) : alle;
          if (!liste.length) return null;
          const lang = liste.length > GLIDES_KURZ && !alleCarves;
          // Haerteste zuerst (Jan 06.12.2026: „nach maximal G an erster Stelle sortieren, nicht nach der zeitlichen Reihenfolge")
          const sortiert = [...liste].sort((a, b) => b.last - a.last);
          const gezeigt = lang ? sortiert.slice(0, GLIDES_KURZ) : sortiert;
          return (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 px-1">
              <span className="mr-1 text-xs text-slate-400">{istSchnee ? t("sd.swTurns") : "Carves"} ({liste.length}){lang ? ` · ${t("sd.swTop")}` : ""}</span>
              {gezeigt.map((x) => {
                const an = carveSel === x.ci;
                return (
                  <button key={x.ci}
                    onClick={() => {
                      if (an) { setCarveSel(null); return; }
                      setCarveSel(x.ci); setColorMode("turns");
                      if (x.lauf >= 0 && selectedRun !== x.lauf) setSelectedRun(x.lauf);
                    }}
                    className={`rounded-lg px-2.5 py-1 text-xs tabular-nums ${an ? "bg-fuchsia-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>
                    {x.lauf >= 0 && <>#{x.lauf + 1} · </>}{x.dir === "L" ? "↺" : "↻"} {Math.round(x.rot)}°
                    <span className="font-semibold"> · {x.last.toFixed(2)} g</span>
                  </button>
                );
              })}
              {liste.length > GLIDES_KURZ && (
                <button onClick={() => setAlleCarves(!alleCarves)} className="px-1 text-xs text-slate-400 underline hover:text-slate-200">
                  {alleCarves ? t("sd.swTop") : t("sd.glidesAll", { n: String(liste.length) })}
                </button>
              )}
            </div>
          );
        })()}

        {/* 3. Abspielen: Strecke über die Zeit aufzeichnen (gesamt oder gewählter Lauf). */}
        {playTimeline.length >= 2 && !istSeil && (
          <div className={`flex flex-wrap items-center gap-2 ${fullscreen ? "shrink-0 bg-slate-950 px-2 pt-1" : "mt-2"}`}>
            {/* Media (24.11.2026, docs/MEDIA.md): Overlay-Video in eigener Ansicht; der gewaehlte Lauf wird mitgegeben. */}
            {owned && !isPublic && !fullscreen && (
              <Link to={`/sessions/${session.id}/media${selectedRun != null ? `?lauf=${selectedRun}` : ""}`}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1 text-sm font-semibold text-slate-200 hover:bg-slate-700">
                <VideoIcon className="h-4 w-4" /> {t("media.button")}
              </Link>
            )}
            <button
              onClick={togglePlay}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3 py-1 text-sm font-semibold text-slate-950 hover:bg-brand-400"
              title={playing ? t("sd.pause") : t("sd.play")}
            >
              {playing
                ? <><span className="inline-block h-3 w-3" style={{ borderLeft: "3px solid currentColor", borderRight: "3px solid currentColor" }} /> {t("sd.pause")}</>
                : <><PlayIcon className="h-4 w-4" /> {t("sd.play")}</>}
            </button>
            {/* Controls erst nach dem ersten Abspielen-Klick — vorher braucht man sie nicht. */}
            {playStarted && (
              <>
                {playMode && (
                  <button
                    onClick={stopPlay}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-2.5 py-1 text-sm text-slate-200 hover:bg-slate-700"
                    title={t("sd.stop")}
                  >
                    <span className="inline-block h-3 w-3 bg-current" /> {t("sd.stop")}
                  </button>
                )}
                <span className="ml-1 text-xs text-slate-400">{t("sd.playSpeed")}</span>
                {[1, 2, 4, 8, 16].map((mul) => (
                  <button
                    key={mul}
                    onClick={() => setPlayMul(mul)}
                    className={`rounded-lg px-2 py-1 text-xs ${playMul === mul ? "bg-brand-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-200"}`}
                  >
                    {mul}×
                  </button>
                ))}
                <span className="text-xs tabular-nums text-slate-400">
                  {selectedRun != null ? t("sd.playRun") : t("sd.playWhole")}
                </span>
                <button
                  onClick={() => setShowReadout((v) => !v)}
                  className={`rounded-lg px-2 py-1 text-xs ${showReadout ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200"}`}
                  title={t("sd.roToggle")}
                >
                  {t("sd.roToggle")}
                </button>
                <div className="flex min-w-[120px] flex-1 items-center gap-2">
                  <input type="range" min={0} max={1000} step={1} value={Math.round(progress * 1000)}
                    onChange={(e) => springeAufAnteil(Number(e.target.value) / 1000)}
                    onPointerUp={() => setZeigerTick((n) => n + 1)}
                    aria-label={t("sd.playPos")} title={t("sd.playPos")}
                    className="h-1.5 flex-1 cursor-pointer accent-brand-400" />
                  <span className="w-20 shrink-0 text-right text-[11px] tabular-nums text-slate-400">
                    {fmtMMSS(progress * spielDauerS)} / {fmtMMSS(spielDauerS)}
                  </span>
                </div>
              </>
            )}
          </div>
        )}

        {/* Hinweis aus der Lage-Ansicht — UNTER der ganzen Abspiel-Leiste, nicht zwischen
            Knopf und Steuerung (Jan, 21.09.). In normaler Schriftgroesse: Hinweise nie
            kleiner als der Fliesstext. Amber ist ein Nicht-slate-Ton und braucht deshalb beide
            Farbmodi ausdruecklich. */}
        {lageHinweis && !fullscreen && (
          <p className="mt-2 rounded-lg bg-amber-100 px-3 py-2 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-300">
            {lageHinweis}
          </p>
        )}

        {/* 4. Labeln (Pump-Marken) — nur am PC. Der Umschalter „Pumps taggen" + „Label" sitzt unten
            in der Button-Liste (Trimmen/Übertragen); hier nur noch die Tap-Steuerung im Tag-Modus. */}
        <div className="hidden md:block">

          {/* Tap-to-Label: Steuerung — nur im Tag-Modus. */}
          {playTimeline.length >= 2 && (owned || isAdmin) && tagMode && (
          <div className={`flex flex-wrap items-center gap-2 ${fullscreen ? "shrink-0 bg-slate-950 px-2 pb-1" : "mt-1"}`}>
                <button
                  onClick={startTagPlay}
                  disabled={countdown > 0}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-3 py-1 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50"
                  title={t("sd.tapStartTitle")}
                >
                  {countdown > 0 ? countdown : <><PlayIcon className="h-4 w-4" /> {t("sd.tapStart")}</>}
                </button>
                <button
                  onClick={recordTap}
                  disabled={!playing}
                  className="rounded-lg bg-rose-500 px-5 py-1 text-base font-bold text-white hover:bg-rose-400 disabled:opacity-40"
                  title={t("sd.tapHint")}
                >
                  PUMP
                </button>
                <span className="text-xs tabular-nums text-slate-300">{t("sd.tapCount", { n: taps.length })}</span>
                <button onClick={() => setTaps((p) => p.slice(0, -1))} disabled={!taps.length}
                  className="rounded-lg bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40">
                  {t("sd.tapUndo")}
                </button>
                <button onClick={() => setTaps([])} disabled={!taps.length}
                  className="rounded-lg bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40">
                  {t("sd.tapClear")}
                </button>
                <button onClick={saveTaps} disabled={!taps.length}
                  className="rounded-lg bg-emerald-500 px-3 py-1 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40">
                  {t("sd.tapSaveTake")}
                </button>
                <span className="text-xs tabular-nums text-slate-400">{t("sd.tapTakes", { n: takeCount })}</span>
                <button onClick={runCompare} disabled={takeCount < 1}
                  className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40">
                  {t("sd.tapCompare")}
                </button>
                <button onClick={clearTakes} disabled={!takeCount}
                  className="rounded-lg bg-slate-800 px-2 py-1 text-xs text-rose-300 hover:bg-slate-700 disabled:opacity-40">
                  {t("sd.tapDeleteAll")}
                </button>
                {tapSaved && <span className="text-xs text-emerald-700 dark:text-emerald-400">{tapSaved}</span>}
                <p className="w-full rounded-lg border border-slate-800 bg-slate-900/40 p-3 text-sm leading-relaxed text-slate-300"
                  dangerouslySetInnerHTML={{ __html: t("sd.tapHelp") }} />
                {cmp && (() => {
                  const qual = new Map(cmp.quality?.map((q) => [q.take, q]));
                  const vClass = cmp.verdict === "verified" ? "bg-emerald-500/20 text-emerald-300"
                    : cmp.verdict === "unverified" ? "bg-amber-500/20 text-amber-300"
                    : "bg-rose-500/20 text-rose-300";
                  return (
                  <div className="w-full rounded-lg border border-slate-700 bg-slate-900/60 p-2 text-xs">
                    <div className="mb-1 flex flex-wrap items-center gap-2 text-slate-300">
                      <span className={`rounded px-1.5 py-0.5 font-semibold ${vClass}`}>{t(`sd.tapVerdict.${cmp.verdict}`)}</span>
                      <span>{t("sd.tapCmpHead", { n: cmp.n_takes, ref: cmp.ref_take ?? 0 })}
                        {" · "}{t("sd.tapCmpConsensus", { n: cmp.consensus_n ?? 0 })}</span>
                    </div>
                    {/* Sieben Spalten in einer Karte, die auf dem Handy die volle Breite hat —
                        knapp, aber nicht garantiert passend. Scroll-Rahmen wie bei allen anderen
                        Tabellen der App (Lauf-Tabelle, Vergleich, Foil-Stats). */}
                    <div className="overflow-x-auto">
                    <table className="tabular-nums text-slate-400">
                      <thead><tr className="text-slate-500">
                        <th className="pr-3 text-left">Take</th><th className="pr-3 text-right">{t("stat.pumps")}</th>
                        <th className="pr-3 text-right">Offset</th><th className="pr-3 text-right">Match</th>
                        <th className="pr-3 text-right">Jitter</th><th className="pr-2 text-right">{pf.suffix}</th><th className="pl-1 text-center">✓</th>
                      </tr></thead>
                      <tbody>
                        {cmp.takes.map((r) => {
                          const q = qual.get(r.take);
                          const bad = q && !q.plausible;
                          return (
                          <tr key={r.take} className={bad ? "text-rose-300/80" : r.is_ref ? "text-brand-300" : ""}>
                            <td className="pr-3">{r.take}{r.is_ref ? " ★" : ""}</td>
                            <td className="pr-3 text-right">{r.n}</td>
                            <td className="pr-3 text-right">{r.is_ref ? "–" : `${r.offset_ms > 0 ? "+" : ""}${(r.offset_ms / 1000).toFixed(2)}s`}</td>
                            <td className="pr-3 text-right">{r.is_ref ? "–" : r.matched}</td>
                            <td className="pr-3 text-right">{r.is_ref ? "–" : `±${Math.round(r.jitter_ms)}ms`}</td>
                            <td className="pr-2 text-right">{q ? pf.tick(q.cadence_hz) : "–"}</td>
                            <td className="pl-1 text-center">{q ? (q.plausible ? "✓" : "⚠") : ""}</td>
                          </tr>
                          );
                        })}
                      </tbody>
                    </table>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">{t("sd.tapVerdictHint")}</p>
                  </div>
                  );
                })()}
          </div>
        )}

        </div>
      </div>

      {/* Sportart-Tabellen unter der Karte (Jan, 20.10.2026: „diese neuen Tabellen je sportart drunter"). */}
      {/* Wake thief (20.10.2026): Zeit/Strecke auf der Welle und gepumpt, nur fette Datenzeilen. */}
      {wellePumpen && (
        <>
        <h3 className="mt-5 mb-1 text-base font-semibold text-slate-200">{t(classLabelKey(session))}</h3>
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 px-3 py-2 text-sm text-slate-200">
          <table className="tabular-nums">
            <tbody>
              <tr>
                <td className="pr-4 font-bold">
                  <span className="mr-1.5 inline-block h-2.5 w-4 rounded-sm align-middle" style={{ background: WELLE_FARBE, opacity: 0.7 }} />
                  {t("sd.onWake")}
                </td>
                <td className="pr-4 text-right">{fmtMMSS(wellePumpen.welle_s)}</td>
                <td className="pr-4 text-right">{(wellePumpen.welle_m / 1000).toFixed(1)} km</td>
                <td className="text-slate-300">{wellePumpen.laengste_welle_s > 0 ? t("sd.longestT", { t: fmtMMSS(wellePumpen.laengste_welle_s) }) : ""}</td>
              </tr>
              <tr>
                <td className="pr-4 font-bold">{t("sd.pumpedPart")}</td>
                <td className="pr-4 text-right">{fmtMMSS(wellePumpen.gepumpt_s)}</td>
                <td className="pr-4 text-right">{(wellePumpen.gepumpt_m / 1000).toFixed(1)} km</td>
                <td className="text-slate-300">
                  {wellePumpen.pumps} {t("stat.pumps")}
                  {wellePumpen.pumps_pro_min != null && <> · {t("sd.perMin", { n: String(wellePumpen.pumps_pro_min) })}</>}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        </>
      )}

      {/* Paddelschlaege + Paddle-up-Versuche (SUP, 20.10.2026): nur fette Datenzeilen, je Versuch eine Zeile. */}
      {paddel && (
        <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/40 px-3 py-2 text-sm text-slate-200">
          <div className="flex flex-wrap items-center gap-x-3">
            <b>{t("sd.strokes")}</b>
            <span className="tabular-nums">{paddel.schlaege}{paddel.schlaege_pro_min != null && <> · {t("sd.perMin", { n: String(paddel.schlaege_pro_min) })}</>}
              {/* Strecke pro Schlag (SUP ohne Foil, 25.10.2026, server/app/paddel.py m_pro_schlag) */}
              {session.sport_class === "sup" && paddel.m_pro_schlag != null && <> · {t("sd.perStroke", { m: paddel.m_pro_schlag.toFixed(1) })}</>}</span>
          </div>
          {paddel.versuche.length > 0 && (
            <>
              <div className="mt-1 flex flex-wrap items-center gap-x-3">
                <b>{t("sd.attempts")}</b>
                <span className="tabular-nums">
                  {paddel.versuche.length} · {t("sd.attOnFoil", { n: String(paddel.auf_foil) })}
                  {paddel.kurz > 0 && <> · {t("sd.attBrief", { n: String(paddel.kurz) })}</>}
                </span>
              </div>
            </>
          )}
        </div>
      )}

      {paddel && paddel.versuche.length > 0 && (
        <SortTabelle titel={`${t(classLabelKey(session))} · ${t("sd.attempts")}`} zeilen={paddel.versuche} spalten={[
          { key: "schlaege", rechts: true, label: <><span className="mr-1.5 inline-block h-2.5 w-4 rounded-sm align-middle" style={{ background: "#f59e0b" }} />{t("sd.sprintStrokes")}</>,
            wert: (v) => v.schlaege, zelle: (v) => v.schlaege },
          { key: "ergebnis", label: t("sd.attempts"), wert: (v) => (v.ergebnis === "foil" ? 2 : v.ergebnis === "kurz" ? 1 : 0),
            zelle: (v) => <span className={v.ergebnis === "foil" ? "text-brand-400" : v.ergebnis === "kurz" ? "text-amber-700 dark:text-amber-300" : "text-slate-400"}>
              {v.ergebnis === "foil" ? t("sd.onFoil") : v.ergebnis === "kurz" ? t("sd.attShort") : t("sd.attNot")}</span> },
          { key: "foil", rechts: true, label: <FoilIcon className="inline h-4 w-4" aria-label={t("sd.foilShare")} />,
            wert: (v) => (v.ergebnis === "foil" ? v.foil_s ?? 0 : null), zelle: (v) => (v.ergebnis === "foil" ? fmtMMSS(v.foil_s ?? 0) : "") },
        ]} />
      )}
      {(a?.sport_zahlen?.fahrten?.length ?? 0) > 0 && (() => {
        const fahrten = a!.sport_zahlen!.fahrten!;
        const ab = fahrten.some((f) => f.ab_m != null);
        // Wind: Wenden/Halsen, Hoehe, beste VMG und Modellwind je Fahrt (20.10.2026) aus dem Manoever-Cache.
        type F = typeof fahrten[number];
        const mf = (f: F) => manoever?.fahrten?.find((x) => x.t_start_ms === f.t_start_ms) ?? null;
        const mitWind = (manoever?.fahrten?.length ?? 0) > 0;
        const quote = (d: number, n: number) => (n ? `${d} / ${n}` : "–");
        return (
          <SortTabelle titel={`${t(classLabelKey(session))} · ${t("sd.rides")}`} zeilen={fahrten} spalten={[
            { key: "dauer", rechts: true, label: t("sd.colDuration"), wert: (f) => f.dauer_s, zelle: (f) => fmtMMSS(f.dauer_s) },
            { key: "strecke", rechts: true, label: t("sd.colDistance"), wert: (f) => f.strecke_m, zelle: (f) => `${(f.strecke_m / 1000).toFixed(1)} km` },
            ...(ohneFoil ? [] : [{ key: "foil", rechts: true, label: <><FoilIcon className="inline h-4 w-4" aria-label={t("sd.foilShare")} /> km</>, wert: (f: F) => f.foil_m, zelle: (f: F) => `${(f.foil_m / 1000).toFixed(1)} km` }]),
            { key: "laeufe", rechts: true, label: t("stat.runs"), wert: (f) => f.laeufe, zelle: (f) => f.laeufe },
            ...(ab ? [
              { key: "ab", rechts: true, label: "A→B", wert: (f: typeof fahrten[number]) => f.ab_m, zelle: (f: typeof fahrten[number]) => (f.ab_m != null ? `${(f.ab_m / 1000).toFixed(1)} km` : "–") },
              { key: "abv", rechts: true, label: "A→B km/h", wert: (f: typeof fahrten[number]) => f.ab_kmh, zelle: (f: typeof fahrten[number]) => (f.ab_kmh != null ? f.ab_kmh.toFixed(1) : "–") },
              ...(ohneFoil ? [] : [{ key: "anteil", rechts: true, label: <><FoilIcon className="inline h-4 w-4" aria-label={t("sd.foilShare")} /> %</>, wert: (f: typeof fahrten[number]) => f.foil_anteil, zelle: (f: typeof fahrten[number]) => (f.foil_anteil != null ? `${Math.round(f.foil_anteil * 100)} %` : "–") }]),
            ] : []),
            // Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km je Fahrt (Zeit, Schnitt im Tooltip)
            ...(fahrten.some((f) => f.schnellste_1000) ? [
              { key: "km1", rechts: true, label: "1 km", wert: (f: F) => f.schnellste_1000?.s ?? null, zelle: (f: F) => (f.schnellste_1000 ? <span title={`${f.schnellste_1000.kmh.toFixed(1)} km/h`}>{fmtMMSS(f.schnellste_1000.s)}</span> : "–") },
              ...(fahrten.some((f) => f.schnellste_10000) ? [
                { key: "km10", rechts: true, label: "10 km", wert: (f: F) => f.schnellste_10000?.s ?? null, zelle: (f: F) => (f.schnellste_10000 ? <span title={`${f.schnellste_10000.kmh.toFixed(1)} km/h`}>{fmtMMSS(f.schnellste_10000.s)}</span> : "–") },
              ] : []),
            ] : []),
            ...(mitWind ? [
              { key: "wenden", rechts: true, label: t("sd.tacks"), wert: (f: F) => (ohneFoil ? mf(f)?.wende : mf(f)?.wende_durch), zelle: (f: F) => { const m = mf(f); return m ? (ohneFoil ? m.wende : quote(m.wende_durch, m.wende)) : "–"; } },
              { key: "halsen", rechts: true, label: t("sd.jibes"), wert: (f: F) => (ohneFoil ? mf(f)?.halse : mf(f)?.halse_durch), zelle: (f: F) => { const m = mf(f); return m ? (ohneFoil ? m.halse : quote(m.halse_durch, m.halse)) : "–"; } },
              { key: "hoehe", rechts: true, label: t("sd.colHeight"), wert: (f: F) => mf(f)?.hoehe_m, zelle: (f: F) => { const v = mf(f)?.hoehe_m; return v != null ? (v / 1000).toFixed(1) : "–"; } },
              { key: "vmg", rechts: true, label: `${t("sd.colVmg")} km/h`, wert: (f: F) => mf(f)?.vmg_max_kmh, zelle: (f: F) => { const v = mf(f)?.vmg_max_kmh; return v != null ? v.toFixed(1) : "–"; } },
              { key: "wind", rechts: true, label: `${t("sd.wind")} km/h`, wert: (f: F) => mf(f)?.wind_kmh, zelle: (f: F) => { const v = mf(f)?.wind_kmh; return v != null ? v.toFixed(0) : "–"; } },
            ] : []),
          ]} />
        );
      })()}

      {owned && !isPublic && (session.sport === "dance" || session.sport_class === "other") && session.started_at && (
        <TanzAbschnitte sessionId={session.id} startedAt={session.started_at} />
      )}

      {/* Punkte im Performance-Board (Jan 24.12.2026): Klick hebt das gewertete Stueck auf der Karte hervor — die Sprints ueber
          dieselbe Hervorhebung wie die Event-Kennzeichen, der laengste Lauf ueber die Lauf-Auswahl. */}
      {owned && !isPublic && quelle.art === "lokal" && (
        <PerfSessionPunkte sessionId={session.id}
          aktiv={perfKat}
          zeigbar={(k) => perfLauf(k) != null}
          onZeigen={(k) => {
            const lauf = k ? perfLauf(k) : null;
            setPerfWahl(k);
            setEventKat(k?.startsWith("sprint_") ? k : "");
            setSelectedAttempt(null);
            setSelectedRun(lauf);
            if (lauf != null) mapRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
          }} />
      )}

      <RunsTable segments={a?.segments ?? []} selected={selectedRun} onSelect={setSelectedRun} win={win} powerFor={powerFor} sessionId={session.id} compareRefs={compareRefs} vergleichRef={(i) => quelle.vergleichRef(session, i)} startedAt={session.started_at} tz={session.tz} zeitVerborgen={!!session.zeit_verborgen}
        trimStartMs={session.trim_start_ms ?? null} pausen={session.pause_windows ?? []}
        hr={session.analysis?.track_geojson?.properties?.hr ?? []}
        zeiten={trackZeiten && trackZeiten.length === (session.analysis?.track_geojson?.geometry?.coordinates?.length ?? -1) ? trackZeiten : null}
        speeds={session.analysis?.track_geojson?.properties?.speeds?.[win] ?? session.analysis?.track_geojson?.properties?.speeds_mps ?? []}
        excluded={session.excluded_ranges ?? []}
        poweredRuns={(session.analysis?.metrics as any)?.fremdkraft_laeufe ?? []}
        keptWindows={session.fremdkraft_keep ?? []}
        canEdit={owned && !isPublic} onSaved={uebernehmen} laufKennz={laufKennz}
        drehungen={!ohneFoil && manoever?.je_lauf?.length === (a?.segments?.length ?? -1) && manoever.je_lauf.some((x) => x.wende + x.halse > 0) ? manoever.je_lauf : null}
        zugeklappt={profil?.gruppe === "wind" && !ohneFoil} schnee={istSchnee} seil={istSeil}
        titel={istSeil ? `${t("sd.seilStreaks")} (${segs.length})` : session.sport_class === "ski_touring" ? `${t("sd.descents")} (${segs.filter((x) => !istAufstieg(x)).length}) · ${t("sd.climbs")} (${segs.filter(istAufstieg).length})` : undefined} />

      {/* Tempo-Verteilung dieser Session bzw. des gewaehlten Laufs (Jan 24.11.2026, docs/TEMPO-VERTEILUNG.md). */}
      {!ohneFoil && (
        <SessionTempo sessionId={session.id} segments={a?.segments ?? []}
          speeds1={session.analysis?.track_geojson?.properties?.speeds?.["1"] ?? session.analysis?.track_geojson?.properties?.speeds_mps ?? []}
          selectedRun={selectedRun} foilId={session.foil_id ?? null}
          foilLabel={session.foil ? [session.foil.brand, session.foil.model, session.foil.size].filter(Boolean).join(" ") : null}
          eigene={owned && !isPublic} sport={session.sport_class || "pumpfoil"} />
      )}

      {/* Puls je Lauf — dieselbe Darstellung wie im Vergleich, hier nur fuer diese eine Session.
          Ohne Fahrer-Beschriftung (jede Zeile waere derselbe Name), nur mit der Lauf-Nummer.
          Zeigt sich von selbst nicht, wenn die Session keinen Puls hat. */}
      <div className="mt-4">
        <CompareHrStrips items={[{ key: `s${session.id}`, label: "", session, runIdx: null }]} zugeklappt />
      </div>

      {/* Kommentare (02.11.2026) — auf der Chat-Technik, Raum session:<id>; nicht im geteilten Link. Direkt nach den
          Auswertungen; Melde-Knoepfe, Einstellungen und Werkzeuge stehen alle darunter (Jan, 03.11.2026). */}
      {!isPublic && <SessionKommentare session={session} owned={owned} quelle={quelle} />}

      {/* Partner-Session: Plattform-Zeile der Heimat; fuer Admins klein die Instanz */}
      {(session.plattform || session.heimat) && (
        <div className="mt-6 space-y-1">
          <PlattformZeile p={session.plattform} />
          {session.heimat && <p className="text-xs text-slate-500"><Heimat h={session.heimat} /></p>}
        </div>
      )}

      {/* In der oeffentlichen Teilen-Ansicht KEINES von beiden: dort ist man evtl. nicht angemeldet,
          und beide Aktionen brauchen ein Konto (der Not-Pumpfoil-Knopf war schon vorher so gegated). */}
      {!owned && !isPublic && <ReportButtons quelle={quelle} />}
      {owned && !isPublic && (
        <div className="mt-8 border-t border-slate-800 pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <ClassPickers sessionId={session.id} compact />
            {/* „Handy war am Brett" und die Montage-Drehung gehoeren zusammen in EINE Box und
                ganz nach unten zu den anderen Schaltern, die die SESSION betreffen (Sportart,
                Daten in Ordnung) — Jans Anordnung, 21.09. Oben stoerten sie zwischen Karte und
                Grafiken.
                Nur bei Aufnahmen MIT Kreisel: den liefern allein die Handy-Recorder, an einer
                Uhren-Session waere die Markierung sinnlos. Eine bereits markierte Session behaelt
                die Box, sonst liesse sich nichts zuruecknehmen.
                Die Admin-Schranke ist am 21.09.2026 gefallen (Jan: „dann darf ab jetzt jeder
                selber entscheiden ob das am Board war oder nicht, falls nicht wuerden wir das eh
                merken anhand der Daten") — der Server prueft dasselbe Merkmal noch einmal, eine
                ausgeblendete Schaltflaeche ist keine Zugriffskontrolle. */}
            {(session.has_gyro || session.placement === "board") && (
              <div className="inline-flex flex-wrap items-center gap-3 rounded-lg bg-slate-800/60 px-3 py-2 ring-1 ring-slate-700">
                <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
                  <input
                    type="checkbox"
                    checked={session.placement === "board"}
                    onChange={(e) => {
                      // ABHAKEN heisst NICHT „war am Koerper" (25.09.2026). Bis hierher schrieb
                      // das Wegnehmen des Hakens immer "phone" — auch bei einer UHREN-Aufnahme,
                      // und dann stand dort die glatte Unwahrheit, das sei ein Handy-Recording
                      // gewesen. Jan hatte #8546 (fenix 7X Pro) versehentlich als „am Brett"
                      // markiert; nach dem Abhaken stand sie als Handy-Aufnahme in der DB.
                      //
                      // Das ist nicht nur kosmetisch: `_handy_aufnahme` im Server (sessions.py)
                      // liest JEDEN gesetzten `placement`-Wert als „kam vom Handy-Recorder" —
                      // eine Uhr waere damit dauerhaft als Handy verbucht.
                      //
                      // Richtig ist: bei einer Handy-Aufnahme heisst „nicht am Brett" wirklich
                      // "phone" (Tasche/Huefte), bei allem anderen gehoert das Feld geleert.
                      // Merkmal ist der Kreisel — den liefern nur die Handy-Recorder, und genau
                      // daran haengt auch der Server (eine Bedeutung, eine Pruefung).
                      const wert = e.target.checked ? "board" : (session.has_gyro ? "phone" : "");
                      api.updateSessionMeta(session.id, { placement: wert })
                        .then((frisch) => setSession((alt) => (alt
                          ? { ...alt, placement: frisch.placement,
                              placement_quelle: frisch.placement_quelle } : alt)))
                        .catch(() => {});
                    }}
                    className="h-4 w-4 rounded border-slate-600 bg-slate-800"
                  />
                  {t("board.markBoard")}
                </label>
                {/* Brett-Automatik (15.10.2026): hat die Analyse den Haken gesetzt, sagt es die
                    Seite — automatische Zuordnungen sind immer sichtbar und mit einem Klick
                    rueckgaengig (Rausnehmen setzt im Server `placement_quelle = "nutzer"`). */}
                {session.placement === "board" && session.placement_quelle === "auto" && (
                  <span className="text-sm text-cyan-300">{t("board.autoErkannt")}</span>
                )}
                {/* HANDEINSTELLUNG DER MONTAGE IST RAUS (Jan, 23.09.2026: „das manuelle
                    'festlegen' koennen wir uns ganz sparen, die erkennung ist doch relativ genau
                    und gut oder").

                    Nachgemessen, bevor es wegkam: in der ganzen Datenbank war GENAU EINE Drehung
                    je von Hand gesetzt (Session #9528, 270°, Jans eigene vom 21.09., aus der Zeit
                    als die Erkennung noch jung war). Laesst man die Automatik darueber laufen,
                    sagt sie 269,4° — 0,6° Unterschied. Eine Bedienmoeglichkeit, die in einem
                    einzigen Fall benutzt wurde und dort dasselbe Ergebnis liefert wie die
                    Automatik, kostet nur Platz und Erklaerung.

                    Der SERVER kann es weiterhin: `attitude_rot_deg` bleibt im Modell und in
                    `PATCH /meta` (mit Tests), als Notausstieg fuer einen Fall, den die Automatik
                    einmal nicht trifft. Nur die Knopfreihe ist weg. Session #9528 traegt ihre
                    270° unveraendert weiter — 0,6° neben der Automatik, das aendert keine Zahl.

                    Falls das je zurueckkommt: die Richtung (nicht die Achse) ist der unsichere
                    Teil — die Hauptachse findet die ACHSE, die Richtung raet der Server aus der
                    Startlage („beim Start faehrt man bergab"). */}
              </div>
            )}
          </div>
        </div>
      )}


      {/* Garmin Connect + eigene Aufnahme derselben Fahrt (09.12.2026, Jan: „wenn es hier wirklich unterschiede gibt einen
          umschalter in den session-details garmin connect / pumpfoil app mit hinweis auf … part 9 legal stuff"). */}
      {session.garmin_varianten && (session.garmin_varianten.unterschied || session.garmin_varianten.aktiv === "app") && (
        <div className="mt-8 rounded-xl border border-slate-700 bg-slate-900/60 p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-slate-300">{t("gv.title")}</span>
            {(["garmin", "app"] as const).map((k) => (
              <button key={k} onClick={() => setSearchParams((alt) => {
                  const n = new URLSearchParams(alt);
                  if (k === "app") n.set("quelle", "app"); else n.delete("quelle");
                  return n;
                }, { replace: true })}
                className={`rounded-lg px-2.5 py-1 text-xs ${session.garmin_varianten!.aktiv === k ? "bg-brand-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>
                {t(k === "garmin" ? "gv.garmin" : "gv.app")}
              </button>
            ))}
          </div>
          {session.garmin_varianten.netz === "app" && (
            <p className="mt-2 text-xs text-slate-400">
              {t("gv.hint")}{" "}
              <Link to="/nerd-analysen-9" className="text-brand-600 underline dark:text-brand-300">{t("gv.why")}</Link>
            </p>
          )}
        </div>
      )}

      {owned && session.split_from != null && (
        <div className="mt-8 flex flex-wrap items-center gap-2 text-sm text-slate-400">
          <span>{t("split.info")}</span>
          {(session.split_teile ?? []).map((pid, i) => pid === session.id
            ? <span key={pid} className="font-semibold text-slate-200">{t("split.part", { n: i + 1 })}</span>
            : <Link key={pid} to={`/sessions/${pid}`} className="text-brand-600 underline dark:text-brand-300">
                {t("split.part", { n: i + 1 })}
              </Link>)}
          <button
            onClick={async () => {
              if (!confirm(t("split.undoConfirm"))) return;
              setUnsplitting(true);
              try { const r = await api.unsplitSession(session.id); await invalidateSessionListCache(); nav(`/sessions/${r.id}`); }
              catch (e) { setUnsplitting(false); alert(String(e)); }
            }}
            disabled={unsplitting}
            className="rounded-lg bg-slate-800 px-2.5 py-1 text-slate-200 hover:bg-slate-700 disabled:opacity-50"
          >
            {unsplitting ? "…" : t("split.undo")}
          </button>
        </div>
      )}

      {owned && (session.merged_count ?? 0) > 0 && (
        <div className="mt-8 flex flex-wrap items-center gap-2 text-sm text-slate-400">
          <span>{t("merge.mergedInfo", { n: session.merged_count ?? 0 })}</span>
          <button
            onClick={async () => {
              setUnmerging(true);
              try { const r = await api.unmergeSession(session.id); await invalidateSessionListCache(); nav(`/sessions/${r.ids[0]}`); }
              catch { setUnmerging(false); }
            }}
            disabled={unmerging}
            className="rounded-lg bg-slate-800 px-2.5 py-1 text-slate-200 hover:bg-slate-700 disabled:opacity-50"
          >
            {unmerging ? "…" : t("merge.unmerge")}
          </button>
        </div>
      )}

      {owned && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              {/* Pumps taggen + Labeln (PC): unten in der Button-Liste bei Trimmen/Übertragen. */}
              {playTimeline.length >= 2 && !istSeil && (
                <button
                  onClick={() => { setTagMode((v) => !v); setTapSaved(""); }}
                  className={`hidden items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs md:inline-flex ${tagMode ? "bg-amber-500 font-semibold text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}
                  title={t("sd.tapModeTitle")}
                >
                  {tagMode ? t("sd.tapModeOn") : t("sd.tapMode")}
                </button>
              )}
              <Link
                to={`/sessions/${session.id}/label`}
                className="hidden items-center rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700 md:inline-flex"
              >
                {t("sd.label")}
              </Link>
              <button
                onClick={() => setTrimOpen((o) => !o)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
              >
                <ScissorsIcon className="h-3.5 w-3.5" />
                {t("sd.trim")}{(session.trim_start_ms != null || session.trim_end_ms != null) && <span className="ml-1 text-brand-400">{t("sd.trimActive")}</span>}
              </button>
              {/* TRENNEN (Nutzerwunsch 25.10.2026: Wingfoilen und Pumpfoilen in einer Aufnahme). Nicht fuer
                  zusammengefuehrte Sessions — die loest man erst auf (s. server/app/split.py). */}
              {session.status === "analyzed" && !(session.merged_count ?? 0) && (
                <button
                  onClick={() => setSplitOpen((o) => !o)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
                >
                  {t("split.button")}
                </button>
              )}
              <TransferPicker sessionId={session.id} />
              {/* ORT VERBERGEN je Aufnahme (Jan, 25.09.2026: „ich haette das ganz unten neben
                  diesen buttons erwartet"). Ein Auswahlfeld und kein Haken, weil es DREI
                  Zustaende gibt: „wie im Profil" ist etwas anderes als „sichtbar". Nur so
                  erreicht eine spaetere Aenderung im Profil auch diese Aufnahme. */}
              <OrtSchalter session={session} onChange={(frisch) =>
                setSession((alt) => (alt ? { ...alt, ...frisch } : alt))} />
            </div>
            <button
              onClick={() => {
                if (!confirm(t("sd.deleteConfirm"))) return;
                // ERST aufraeumen, DANN navigieren: `invalidateSessionListCache` wirft auch die
                // Listen aus den PWA-Caches, und das ist asynchron. Ohne das Warten mountet die
                // Liste vorher und der Service Worker liefert ihr die geloeschte Session erneut.
                api.deleteSession(session.id)
                  .then(() => invalidateSessionListCache())
                  .then(() => nav("/sessions"))
                  .catch((e) => alert(t("sd.deleteFail") + e));
              }}
              className="rounded-lg border border-red-300 bg-red-500/10 px-3 py-1.5 text-xs text-red-700 hover:bg-red-500/20 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300 dark:hover:bg-red-950/60"
            >
              {t("sd.deleteSession")}
            </button>
          </div>
          {trimOpen && <TrimPanel session={session} onSaved={uebernehmen} onClose={() => setTrimOpen(false)} />}
          {splitOpen && <SplitPanel session={session} onDone={async (ids) => {
            await invalidateSessionListCache(); setSplitOpen(false); nav(`/sessions/${ids[0]}`);
          }} />}
        </div>
      )}
      {/* ADMIN-VORSCHAU Brett-Regeln (Jan, 10.10.2026): dieselbe Session zweimal in den Vergleich,
          wie gespeichert und nach den Regeln (`?brett=neu`, server/app/api/brett_vorschau.py) —
          mit Pump-Markern und Gleitphasen wie bei zwei normalen Sessions. Ersetzt den Korb. */}
      {/* Nur solange die gespeicherte Analyse die Regeln noch nicht traegt (live seit 10.10.2026). */}
      {isAdmin && session.placement === "board" && session.has_gyro && !(session.analysis?.metrics as any)?.brett_regel && (
        <div className="mt-3 border-t border-slate-800 pt-3">
          <button
            onClick={() => {
              setCompare([{ sessionId: session.id, runIdx: null }, { sessionId: session.id, runIdx: null, modell: "neu" }]);
              nav("/vergleich");
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            Admin: bisheriges Modell gegen Brett-Regeln vergleichen
          </button>
        </div>
      )}

      {/* Aufnahmen dieser Fahrt (09.12.2026, Jan: „ganz unten vielleicht ein hinweis … wenn es mehrere aufnahmen gibt, welche es
          gibt und welche angezeigt wird gerade"). Garmin/App lassen sich anklicken (wie der Umschalter oben). */}
      {(session.aufnahmen?.length ?? 0) > 1 && (
        <div className="mt-10 border-t border-slate-800 pt-3 text-xs text-slate-400">
          <span>{t("au.title")} </span>
          {session.aufnahmen!.map((a, i) => {
            const name = a.art === "verknuepfung" ? (a.quelle ?? "") : t(`au.${a.art}`);
            const zusatz = [a.angezeigt ? t("au.shown") : null, a.netz && fedNetz ? t("au.netz") : null].filter(Boolean).join(", ");
            const wechselbar = session.garmin_varianten && (a.art === "garmin" || a.art === "app") && !a.angezeigt
              && (a.id === session.garmin_varianten.garmin || a.id === session.garmin_varianten.app);
            const text = <>{name}{a.geraet ? ` · ${a.geraet}` : ""}{zusatz ? ` (${zusatz})` : ""}</>;
            return (
              <span key={a.id}>
                {i > 0 && " · "}
                {wechselbar ? (
                  <button className="text-brand-600 underline dark:text-brand-300" onClick={() => setSearchParams((alt) => {
                    const n = new URLSearchParams(alt);
                    if (a.art === "app") n.set("quelle", "app"); else n.delete("quelle");
                    return n;
                  }, { replace: true })}>{text}</button>
                ) : <span className={a.angezeigt ? "text-slate-300" : ""}>{text}</span>}
              </span>
            );
          })}
          {fedNetz && !session.aufnahmen!.some((a) => a.netz) && <span> — {t("au.nichtNetz")}</span>}
        </div>
      )}
    </div>
  );
}

function ClickStat({
  label, value, sub, runIdx, selected, onSelect,
}: {
  label: string; value: string; sub?: string;
  runIdx: number; selected: number | null; onSelect: (i: number | null) => void;
}) {
  const t = useT();
  const clickable = runIdx >= 0;
  const isSel = selected === runIdx && runIdx >= 0;
  return (
    <button
      disabled={!clickable}
      onClick={() => onSelect(isSel ? null : runIdx)}
      className={`overflow-hidden rounded-xl border p-1.5 text-left ${isSel ? "border-brand-500 bg-brand-500/10" : "border-slate-800 bg-slate-900/60"} ${clickable ? "hover:border-slate-600" : ""}`}
    >
      <div className="flex items-baseline gap-1 leading-none">
        <span className="text-base font-bold tabular-nums text-brand-400 sm:text-lg">{value}</span>
        {sub && <span className="truncate text-[11px] font-normal text-slate-400">{sub}</span>}
      </div>
      <div className="mt-1 text-[10px] uppercase leading-tight tracking-wide text-slate-300">
        {label}{clickable && <span className="ml-1 text-brand-400">{t("sd.runN", { n: runIdx + 1 })}</span>}
      </div>
    </button>
  );
}

// Pump-Kadenz-Kachel: per Tap zwischen Hz und Pumps/Minute (Hz×60) umschalten. Merk-Badge
// oben rechts zeigt die ALTERNATIVE Einheit -> signalisiert, dass man tippen kann. Die Wahl
// landet im Profil (siehe lib/pumpRate) und gilt sofort in allen Ansichten.
function PumpRateStat({ hz, label }: { hz: number; label?: string }) {
  const t = useT();
  const pf = usePumpFmt();
  const toggle = () => setPumpUnit(pf.unit === "hz" ? "ppm" : "hz");
  const value = pf.value(hz);
  const sub = pf.suffix;
  const alt = pf.unit === "hz" ? t("unit.pumpPerMin") : "Hz";
  return (
    <button
      onClick={toggle}
      title={label ?? t("sd.avgPump")}
      className="relative overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 p-1.5 text-left hover:border-slate-600"
    >
      {/* Merk-Badge oben rechts: die andere Einheit -> hier kann man tippen. */}
      <span className="absolute right-1 top-1 rounded bg-slate-800 px-1 text-[9px] font-medium leading-none text-slate-400">{alt}</span>
      <div className="flex items-baseline gap-1 leading-none">
        <span className="text-base font-bold tabular-nums text-brand-400 sm:text-lg">{value}</span>
        <span className="truncate text-[11px] font-normal text-slate-400">{sub}</span>
      </div>
      <div className="mt-1 text-[10px] uppercase leading-tight tracking-wide text-slate-300">{label ?? t("sd.avgPump")}</div>
    </button>
  );
}

// Puls-Kachel: Tippen wechselt zwischen Ø auf dem Foil und Ø gesamt. Das Badge oben rechts zeigt den jeweils
// ANDEREN Wert (wie bei der Pumpfrequenz die andere Einheit). Bewusst nicht gemerkt — jede Session startet On-Foil.
// Farbe der Last beim Abspielen (Ski/Snowboard, 05.12.2026). Last = Belastung inkl. Schwerkraft (Geradeausfahrt 1 g),
// aus der Beschleunigung oder GPS sqrt(1+g_quer²). Freizeit-Carven ~1,1–1,5 g, kraeftige Schwuenge ab ~1,6 g, Rennlauf
// ueber 2 g. Unter 1,3 g neutral; Farben mit Hell-/Dunkel-Paar (Wächter check-contrast.mjs).
// Liftfahrten auf der Karte (Ski/Snowboard, 05.12.2026): gedecktes Grau, gestrichelt — kein Tempo-/Lastwert.
const LIFT_FARBE = "#94a3b8";
function LiftLegende() {
  const t = useT();
  return (
    <span className="inline-flex items-center gap-1 text-slate-300">
      <svg width="24" height="6" aria-hidden="true"><line x1="0" y1="3" x2="24" y2="3" stroke={LIFT_FARBE} strokeWidth="3" strokeDasharray="5 4" /></svg>
      {t("sd.lift")}
    </span>
  );
}

const SCHWUNG_LAST_STUFEN: [number, string][] = [
  [2.0, "text-red-700 dark:text-red-400"],
  [1.6, "text-orange-700 dark:text-orange-300"],
  [1.3, "text-yellow-700 dark:text-yellow-300"],
];
function schwungLastFarbe(last: number | null): string {
  if (last == null) return "text-slate-100";
  for (const [ab, cls] of SCHWUNG_LAST_STUFEN) if (last >= ab) return cls;
  return "text-slate-100";
}

function PulsStat({ foil, gesamt, foilKey = "sd.avgHrFoil" }: { foil: number; gesamt: number; foilKey?: string }) {
  const t = useT();
  const [alle, setAlle] = useState(false);
  return (
    <button
      onClick={() => setAlle((v) => !v)}
      title={t(alle ? foilKey : "sd.avgHrTotal")}
      className="relative overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60 p-1.5 text-left hover:border-slate-600"
    >
      <span className="absolute right-1 top-1 rounded bg-slate-800 px-1 text-[9px] font-medium leading-none text-slate-400">{alle ? foil : gesamt}</span>
      <div className="flex items-baseline gap-1 leading-none">
        <span className="text-base font-bold tabular-nums text-brand-400 sm:text-lg">{alle ? gesamt : foil}</span>
        <span className="truncate text-[11px] font-normal text-slate-400">bpm</span>
      </div>
      <div className="mt-1 text-[10px] uppercase leading-tight tracking-wide text-slate-300">{t(alle ? "sd.avgHrTotal" : foilKey)}</div>
    </button>
  );
}

function ModeButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`rounded-lg px-3 py-1 text-sm ${active ? "bg-brand-500 text-slate-950 font-semibold" : "bg-slate-800 text-slate-200"}`}
    >
      {children}
    </button>
  );
}

function Legend({ mode, hrRange, speedRange, pumpRange, optimal }: { mode: ColorMode; hrRange: [number, number]; speedRange: [number, number]; pumpRange: [number, number]; optimal?: number | null }) {
  const t = useT();
  const pf = usePumpFmt();
  // Optimal-Modus: divergierende Skala blau -> grün (Optimal) -> rot mit km/h-Ticks.
  if (mode === "optimal") {
    const opt = optimal ?? 0;
    const ticks = [1 - OPTIMAL_SPAN, 1, 1 + OPTIMAL_SPAN].map((r) => Math.round(opt * r));
    return (
      <div className="text-xs text-slate-300">
        <div className="flex items-center gap-3">
          <div className="w-48">
            <div className="h-2 w-full rounded" style={{ background: "linear-gradient(to right, hsl(220,80%,48%), hsl(140,80%,48%), hsl(0,80%,48%))" }} />
            <div className="mt-1 flex w-full justify-between tabular-nums">
              {ticks.map((v, i) => <span key={i}>{v}</span>)}
            </div>
          </div>
          <span>km/h</span>
          <span className="text-slate-400">{t("sd.optimalLegend", { v: String(Math.round(opt)) })}</span>
        </div>
      </div>
    );
  }
  const [lo, hi] = mode === "speed" ? speedRange : mode === "pump" ? pumpRange : hrRange;
  const unit = mode === "speed" ? "km/h" : mode === "pump" ? pf.suffix : "bpm";
  const ticksT = [0, 0.25, 0.5, 0.75, 1];
  const stops = ticksT.map((tt) => rampColor(tt)).join(", ");
  const ticks = ticksT.map((tt) =>
    mode === "pump" ? pf.tick(lo + tt * (hi - lo)) : Math.round(lo + tt * (hi - lo))
  );
  return (
    <div className="text-xs text-slate-300">
      <div className="flex items-center gap-3">
        <div className="w-48">
          <div className="h-2 w-full rounded" style={{ background: `linear-gradient(to right, ${stops})` }} />
          <div className="mt-1 flex w-full justify-between tabular-nums">
            {ticks.map((v, i) => <span key={i}>{v}</span>)}
          </div>
        </div>
        <span>{unit}</span>
        {mode === "speed" && (
          <span className="flex items-center gap-1">
            <i className="inline-block h-3 w-4 rounded border border-slate-600 bg-black" /> {t("sd.outside")}
          </span>
        )}
      </div>
    </div>
  );
}

function TrimPanel({ session, onSaved, onClose }: { session: SessionSummary; onSaved: (s: SessionSummary) => void; onClose: () => void }) {
  const t = useT();
  // LAENGE UNBEKANNT = NICHT ZUSCHNEIDEN. `ended_at` darf null sein (laufende Aufnahme, oder ein
  // Recorder hat es nie geschickt). Vorher fiel die Rechnung dann auf `started_at` zurueck, die
  // Differenz war 0 und `Math.max(1, 0)` machte daraus EINE SEKUNDE: der Regler stand auf 0..1,
  // und ein Klick auf „Anwenden" schnitt die Aufnahme auf eine Sekunde zusammen.
  //
  // Genau so passiert (Session A, gemeldet am 08.09.2026): ein Nutzer schrieb „no run (Fall 2026-09-08-g)
  // detected", und in seiner Aufnahme steckte ein Lauf von 20,1 s / 130,7 m — unsichtbar hinter
  // `trim 0..1000`. Sie ist die EINZIGE von 208 manuellen Zuschnitten mit einem Fenster unter
  // 33 Sekunden, also kein Nutzerfehler, sondern dieser Rueckfall.
  //
  // ZWEITE Falle an derselben Stelle (10.09.2026): `ended_at - started_at` ist die WANDUHR-Spanne.
  // Der Zuschnitt laeuft aber in Session-ms (aktive Zeit) — bei einer pausierten Aufnahme war der
  // Regler also laenger als die Achse und schnitt daneben. Maßgeblich ist `duration_ms` vom
  // Server; nur wenn das fehlt (aeltere Antwort im Cache), bleibt die alte Rechnung als Rueckfall.
  const achseMs = typeof session.duration_ms === "number" && session.duration_ms > 0
    ? session.duration_ms
    : (session.ended_at
        ? new Date(session.ended_at).getTime() - new Date(session.started_at).getTime()
          - pauseVersatzMs(session.pause_windows, Number.MAX_SAFE_INTEGER)
        : 0);
  const dauerBekannt = achseMs > 0;
  const totalSec = Math.max(1, Math.round(achseMs / 1000));
  const [a, setA] = useState(Math.round((session.trim_start_ms ?? 0) / 1000));
  const [b, setB] = useState(Math.round((session.trim_end_ms ?? totalSec * 1000) / 1000));
  // Nutzer-Feedback: die Lauf-Tabelle zeigt Ortszeit, das Zuschneiden zeigte nur Sekunden ab
  // Sessionbeginn -> man konnte nicht sehen, WO man schneidet. Beides nebeneinander schlägt die
  // Brücke (gleiche Formatierung wie die Lauf-Zeilen, Ortszeit des Spots).
  const startMs = new Date(session.started_at).getTime();
  // Der Regler steht in Session-Sekunden, die Anzeige daneben ist eine UHRZEIT -> Pausen dazu.
  const clock = (sec: number) =>
    fmtTime(new Date(startMs + wanduhrMs(session.pause_windows, sec * 1000)).toISOString(), session.tz,
            { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const [saving, setSaving] = useState(false);
  const trimmed = session.trim_start_ms != null || session.trim_end_ms != null;

  async function apply(clear: boolean) {
    if (!clear && !dauerBekannt) return;   // s. Kommentar oben — nie auf 1 s zuschneiden
    setSaving(true);
    try {
      const r = clear
        ? await api.trimSession(session.id, null, null)
        : await api.trimSession(session.id, a * 1000, Math.min(b, totalSec) * 1000);
      onSaved(r);
      if (clear) onClose();
    } finally {
      setSaving(false);
    }
  }

  // Denselben Bereich AUSSORTIEREN statt zuschneiden: nötig, wenn der Störteil mitten in der
  // Aufnahme liegt (Fahrt zwischen zwei Spots) — der Trim kann nur Anfang/Ende abschneiden.
  async function excludeRange() {
    if (!dauerBekannt) return;             // s. Kommentar oben
    if (!confirm(t("sd.excludeRangeConfirm", { from: clock(a), to: clock(Math.min(b, totalSec)) }))) return;
    setSaving(true);
    try {
      onSaved(await api.excludeRange(session.id, a * 1000, Math.min(b, totalSec) * 1000));
      onClose();
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="space-y-4 p-4">
      {!dauerBekannt && (
        <p className="text-sm text-amber-700 dark:text-amber-300">{t("sd.trimNoLength")}</p>
      )}
      <p className="text-sm text-slate-300">
        {t("sd.trimHint", { total: fmtMMSS(totalSec) })}
      </p>
      <p className="text-sm text-slate-300">{t("sd.excludeRangeHint")}</p>
      <label className="block text-sm text-slate-200">
        {t("sd.start")} <span className="tabular-nums text-slate-100">{fmtMMSS(a)}</span>
        <span className="ml-2 tabular-nums text-slate-300">{clock(a)}</span>
        <input type="range" min={0} max={totalSec} value={a}
          onChange={(e) => setA(Math.min(Number(e.target.value), b - 1))}
          className="mt-1 w-full accent-brand-500" />
      </label>
      <label className="block text-sm text-slate-200">
        {t("sd.end")} <span className="tabular-nums text-slate-100">{fmtMMSS(b)}</span>
        <span className="ml-2 tabular-nums text-slate-300">{clock(b)}</span>
        <input type="range" min={0} max={totalSec} value={b}
          onChange={(e) => setB(Math.max(Number(e.target.value), a + 1))}
          className="mt-1 w-full accent-brand-500" />
      </label>
      {/* Bezugspunkt zum Regler (Nutzerwunsch 25.10.2026): ganze Spur, behaltener Teil farbig, die
          beiden Reglerstellungen als Punkte. */}
      {dauerBekannt && (
        <ZeitSkizze sessionId={session.id}
          farbe={(tt) => (tt >= a * 1000 && tt <= b * 1000 ? SKIZZE_FARBE_A : SKIZZE_FARBE_AUS)}
          marken={[{ tMs: a * 1000, farbe: SKIZZE_FARBE_A }, { tMs: Math.min(b, totalSec) * 1000, farbe: SKIZZE_FARBE_A }]} />
      )}
      <div className="flex flex-wrap gap-2">
        {/* Beide schreibenden Knoepfe sind gesperrt, solange die Laenge unbekannt ist — s.
            Kommentar oben. „Zuruecksetzen" bleibt IMMER benutzbar: wer schon in der Falle
            sitzt, muss wieder herauskommen. */}
        <button disabled={saving || !dauerBekannt} onClick={() => apply(false)}
          className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50">
          {saving ? "…" : t("sd.saveReanalyze")}
        </button>
        <button disabled={saving || !dauerBekannt} onClick={excludeRange}
          className="rounded-xl bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 disabled:opacity-50">
          {t("sd.excludeRange")}
        </button>
        {trimmed && (
          <button disabled={saving} onClick={() => apply(true)}
            className="rounded-xl bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 disabled:opacity-50">
            {t("common.reset")}
          </button>
        )}
      </div>
    </Card>
  );
}

const SKIZZE_FARBE_A = "#22d3ee";     // Markenfarbe: behaltener Teil / Teil 1
const SKIZZE_FARBE_B = "#f59e0b";     // Teil 2
const SKIZZE_FARBE_AUS = "#94a3b8";   // abgeschnitten

/**
 * Session TRENNEN (Nutzerwunsch 25.10.2026: „eine Session aus Wingfoilen und Pumpfoilen trennen und die
 * Teile neu kategorisieren"). Eine Stelle waehlen, je Teil die Sportart; der Server legt zwei neue
 * Sessions an, archiviert das Original und wertet die Teile im Hintergrund aus (server/app/split.py).
 * Die Trennung laesst sich in jedem Teil wieder aufheben.
 */
// Farben der Teile in der Skizze: Teil 1 Markenfarbe, Teil 2 wie bisher, danach weitere gut unterscheidbare.
const SPLIT_FARBEN = [SKIZZE_FARBE_A, SKIZZE_FARBE_B, "#a3e635", "#f472b6", "#818cf8", "#fb7185", "#34d399", "#fbbf24"];

function SplitPanel({ session, onDone }: { session: SessionSummary; onDone: (ids: number[]) => void }) {
  const t = useT();
  // Achse wie beim Zuschneiden: Session-ms (aktive Zeit), Laenge vom Server (s. TrimPanel).
  const totalSec = Math.round((session.duration_ms ?? 0) / 1000);
  const MIN = 60;                       // jeder Teil mindestens 1 min (server/app/split.py MIN_TEIL_MS)
  const moeglich = totalSec > 2 * MIN;
  // MEHRERE Trennstellen (Feedback eines Nutzers 05.11.2026: „Pumpfoil -> Wingfoil -> Pumpfoil -> Wingfoil -> Pumpfoil …
  // kann nur 1x trennen"). Sortiert gehalten; jeder Teil mindestens MIN.
  const [cuts, setCuts] = useState<number[]>([Math.round(totalSec / 2)]);
  const startMs = new Date(session.started_at).getTime();
  const clock = (sec: number) =>
    fmtTime(new Date(startMs + wanduhrMs(session.pause_windows, sec * 1000)).toISOString(), session.tz,
            { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const eigen = session.sport_class ?? "pumpfoil";
  const [sports, setSports] = useState<string[]>([eigen, eigen]);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);
  const grenzen = [0, ...cuts, totalSec];
  const farbe = (i: number) => SPLIT_FARBEN[i % SPLIT_FARBEN.length];
  const teilBei = (sec: number) => { let i = 0; while (i < cuts.length && sec >= cuts[i]) i++; return i; };

  // Eine Stelle verschieben: zwischen den Nachbarn, je Teil mindestens MIN.
  const setzeCut = (i: number, v: number) => setCuts((alt) => {
    const lo = (i === 0 ? 0 : alt[i - 1]) + MIN, hi = (i === alt.length - 1 ? totalSec : alt[i + 1]) - MIN;
    const n = [...alt]; n[i] = Math.min(Math.max(v, lo), hi); return n;
  });
  // Neue Stelle in die Mitte des laengsten Teils (nur wenn der fuer zwei Teile reicht); seine Sportart wird kopiert.
  const dazu = () => {
    let best = -1, laenge = 0;
    for (let i = 0; i < grenzen.length - 1; i++) {
      const l = grenzen[i + 1] - grenzen[i];
      if (l > laenge) { laenge = l; best = i; }
    }
    if (best < 0 || laenge < 2 * MIN) return;
    const mitte = Math.round((grenzen[best] + grenzen[best + 1]) / 2);
    setCuts((alt) => [...alt, mitte].sort((x, y) => x - y));
    setSports((alt) => [...alt.slice(0, best + 1), alt[best], ...alt.slice(best + 1)]);
  };
  // Stelle i entfernen: Teil i und i+1 werden einer (Sportart des vorderen bleibt).
  const weg = (i: number) => {
    setCuts((alt) => alt.filter((_, k) => k !== i));
    setSports((alt) => alt.filter((_, k) => k !== i + 1));
  };
  const kannDazu = grenzen.some((g, i) => i < grenzen.length - 1 && grenzen[i + 1] - g >= 2 * MIN) && cuts.length < 20;

  async function trennen() {
    if (!confirm(t("split.confirm", { at: cuts.map(clock).join(", ") }))) return;
    setBusy(true); setFehler(null);
    try {
      // Sportart je Teil setzt der Server beim Trennen mit — so laeuft je Teil nur EINE Auswertung.
      const r = await api.splitSession(session.id, cuts.map((c) => c * 1000), sports);
      onDone(r.ids);
    } catch (e) {
      setFehler(t("split.fail", { err: String((e as any)?.message ?? e) }));
      setBusy(false);
    }
  }
  return (
    <Card className="space-y-4 p-4">
      <p className="text-sm text-slate-300">{t("split.hint")}</p>
      {!moeglich ? (
        <p className="text-sm text-amber-700 dark:text-amber-300">{t("split.tooShort")}</p>
      ) : (<>
        {cuts.map((c, i) => (
          <div key={i} className="text-sm text-slate-200">
            <div className="flex items-center gap-2">
              <span>{t("split.at")}</span>
              <span className="tabular-nums text-slate-100">{fmtMMSS(c)}</span>
              <span className="tabular-nums text-slate-300">{clock(c)}</span>
              {cuts.length > 1 && (
                <button type="button" disabled={busy} onClick={() => weg(i)}
                  className="ml-auto rounded-lg px-2 py-0.5 text-xs text-slate-300 hover:bg-slate-800" title={t("split.removeCut")}>
                  {t("split.removeCut")}
                </button>
              )}
            </div>
            <input type="range" min={MIN} max={totalSec - MIN} value={c} disabled={busy}
              onChange={(e) => setzeCut(i, Number(e.target.value))} className="mt-1 w-full accent-brand-500" />
          </div>
        ))}
        <ZeitSkizze sessionId={session.id}
          farbe={(tt) => farbe(teilBei(tt / 1000))}
          marken={cuts.map((c) => ({ tMs: c * 1000, farbe: "#f8fafc" }))} />
        <div className="flex flex-wrap gap-4">
          {sports.map((v, i) => (
            <label key={i} className="flex items-center gap-2 text-sm text-slate-200">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: farbe(i) }} />
              {t("split.part", { n: i + 1 })}
              <select value={v} disabled={busy}
                onChange={(e) => setSports((alt) => alt.map((x, k) => (k === i ? e.target.value : x)))}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm">
                {sortiereSports(SPORTS, t).map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
              </select>
            </label>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          {kannDazu && (
            <button type="button" disabled={busy} onClick={dazu}
              className="rounded-xl bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 disabled:opacity-50">
              + {t("split.addCut")}
            </button>
          )}
          <button disabled={busy} onClick={trennen}
            className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50">
            {busy ? t("split.busy") : t("split.do")}
          </button>
        </div>
        {fehler && <p className="text-sm text-red-700 dark:text-red-400">{fehler}</p>}
      </>)}
    </Card>
  );
}

// Sortierbare Tabelle fuer die Sportart-Tabellen unter der Karte (Fahrten, Paddle-up-Versuche; Jan 20.10.2026:
// „schoener alignen bitte, spalten sortierbar wie immer"). Gleiches Aussehen und Sortierverhalten wie die
// Lauf-Tabelle: erster Klick aufsteigend, zweiter absteigend, „#" stellt die Reihenfolge wieder her,
// fehlende Werte immer unten. Die Zeile behaelt ihre Nummer.
type SortSpalte<T> = { key: string; label: React.ReactNode; wert?: (r: T) => number | null | undefined;
                      zelle: (r: T) => React.ReactNode; rechts?: boolean };
function SortTabelle<T>({ zeilen, spalten, titel }: { zeilen: T[]; spalten: SortSpalte<T>[]; titel?: React.ReactNode }) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortAsc, setSortAsc] = useState(true);
  const order = zeilen.map((_, i) => i);
  const sp = spalten.find((c) => c.key === sortKey);
  if (sp?.wert) {
    const f = sp.wert;
    order.sort((a, b) => {
      const va = f(zeilen[a]), vb = f(zeilen[b]);
      if (va == null || vb == null) return va == null ? (vb == null ? a - b : 1) : -1;
      return (sortAsc ? va - vb : vb - va) || a - b;
    });
  }
  const sortBy = (k: string | null) => {
    if (k === null) { setSortKey(null); setSortAsc(true); return; }
    if (sortKey === k) setSortAsc((v) => !v); else { setSortKey(k); setSortAsc(true); }
  };
  const kopf = (k: string | null, label: React.ReactNode, rechts = false) => {
    const aktiv = k !== null && sortKey === k;
    return (
      <th key={k ?? "nr"} className={`px-3 py-2 font-medium ${rechts ? "text-right" : ""}`} aria-sort={aktiv ? (sortAsc ? "ascending" : "descending") : undefined}>
        <button type="button" onClick={() => sortBy(k)}
          className={`inline-flex items-center gap-0.5 uppercase tracking-wide hover:text-slate-200 ${aktiv ? "text-brand-600 dark:text-brand-300" : ""}`}>
          {label}{aktiv && <span aria-hidden>{sortAsc ? "▲" : "▼"}</span>}
        </button>
      </th>
    );
  };
  return (
    <>
    {/* Ueberschrift mit der Sportart (Jan, 20.10.2026: „dann weiss man, dass hier spezifische Daten angezeigt werden"). */}
    {titel && <h3 className="mt-5 mb-1 text-base font-semibold text-slate-200">{titel}</h3>}
    <Card className={`${titel ? "" : "mt-4 "}overflow-x-auto`}>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
            {kopf(null, "#", true)}
            {spalten.map((c) => kopf(c.wert ? c.key : null, c.label, c.rechts))}
          </tr>
        </thead>
        <tbody>
          {order.map((i) => (
            <tr key={i} className="border-b border-slate-800/60 last:border-0">
              <td className="px-3 py-2 text-right tabular-nums text-slate-400">{i + 1}</td>
              {spalten.map((c) => (
                <td key={c.key} className={`px-3 py-2 tabular-nums ${c.rechts ? "text-right" : ""}`}>{c.zelle(zeilen[i])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
    </>
  );
}

// „Uhrzeit verbergen" (17.11.2026): Zeit ab Session-Start statt Uhrzeit, z. B. „+12:30" bzw. „+1:02:05".
function relZeit(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sek = s % 60;
  return h > 0 ? `+${h}:${String(m).padStart(2, "0")}:${String(sek).padStart(2, "0")}` : `+${m}:${String(sek).padStart(2, "0")}`;
}

function RunsTable({
  segments,
  selected,
  onSelect,
  win,
  powerFor,
  sessionId,
  compareRefs,
  vergleichRef,
  startedAt,
  tz,
  zeitVerborgen = false,
  trimStartMs = null,
  pausen = [],
  excluded = [],
  poweredRuns = [],
  hr = [],
  zeiten = null,
  speeds = [],
  keptWindows = [],
  canEdit = false,
  onSaved,
  laufKennz = [],
  drehungen = null,
  zugeklappt = false,
  titel,
  schnee = false, seil = false,
}: {
  // Ski/Snowboard alpin (05.12.2026): Schwung-Spalten statt Pump-/Gleit-/Foil-Spalten.
  schnee?: boolean;
  seil?: boolean;   // Seilspringen: Spruenge und Takt statt Strecke und Tempo
  // Wenden/Halsen auf dem Foil je Lauf (Index wie segments) — nur Wind-Sessions mit Foil.
  drehungen?: { wende: number; halse: number }[] | null;
  segments: any[];
  selected: number | null;
  onSelect: (i: number | null) => void;
  win: "1" | "3" | "5";
  // Kennzahlen der Lage je Lauf, s. die Tabelle am Ende dieser Komponente.
  laufKennz?: NonNullable<Lage["laeufe"]>;
  powerFor?: (avgMps?: number | null, pumpHz?: number | null) => number | null;
  sessionId: number;
  compareRefs: CompareRef[];
  /** Vergleichs-Eintrag je Lauf aus der Datenquelle (lib/sessionQuelle.ts); ohne: lokale Session-ID */
  vergleichRef?: (runIdx: number) => CompareRef;
  startedAt: string;
  zeitVerborgen?: boolean;   // „Uhrzeit verbergen": Laufzeiten relativ (+m:ss) statt Uhrzeit
  tz?: string | null;
  // Zuschnitt-Beginn und Pausen der Aufnahme — beides braucht es, um aus einer Session-Zeit eine
  // UHRZEIT zu machen (s. src/lib/clock.ts).
  trimStartMs?: number | null;
  pausen?: number[][];
  // Aussortierte Zeitfenster [[start_ms, end_ms], …] (ms ab Session-Start) + Rechte/Callback.
  excluded?: number[][];
  // Fremdkraft-Vorschläge der Erkennung (analysis.metrics.fremdkraft_laeufe) + bereits
  // zurückgeholte Fenster (session.fremdkraft_keep). Beides Session-ms.
  poweredRuns?: any[];
  keptWindows?: number[][];
  // Puls JE TRACK-PUNKT (analysis.track_geojson.properties.hr) — dieselbe Reihenfolge und Laenge
  // wie die Koordinaten, und `i_start`/`i_end` eines Laufs sind Indizes darauf. Damit laesst sich
  // der Hoechstpuls je Lauf hier ausrechnen, ohne den Server oder eine Reanalyse anzufassen.
  // (`v2_hr_bpm` im Segment ist der MITTELWERT ueber den Lauf, nicht das Maximum.)
  hr?: (number | null)[];
  // Echte Session-ms je Track-Punkt (GET …/track-times, nur eigene Ansicht), gleich lang wie `hr`.
  // Ohne sie keine Pulsabfall-Spalten: Auto-Pausen lassen Punkte aus, „Index + 60" ist dann
  // nicht 60 s.
  zeiten?: number[] | null;
  // Tempo je Track-Punkt (m/s, gleiche Laenge wie `zeiten`) — nur fuer den Kürzen-Dialog.
  speeds?: number[];
  canEdit?: boolean;
  onSaved?: (s: SessionSummary) => void;
  // Wind-Sessions (Jan 18.11.2026): viele kurze Laeufe, Tabelle erst auf Klick aufklappen.
  zugeklappt?: boolean;
  titel?: string;            // eigene Ueberschrift statt „Laeufe (n)" (Skitour: „Abfahrten (n) · Aufstiege (n)")
}) {
  const [offen, setOffen] = useState(!zugeklappt);
  const [sepOffen, setSepOffen] = useState(false);
  // Lage je Lauf: korrigiert (Standard) oder unkorrigiert (Jan, 08.10.2026).
  const [lageKorr, setLageKorr] = useState(true);
  const t = useT();
  const pf = usePumpFmt();
  const [busy, setBusy] = useState(false);
  // Offenes „⋯"-Menü: Laufindex + Position. `fixed`, weil die Tabelle in einer overflow-Karte steckt und ein
  // absolutes Menü an der letzten Zeile abgeschnitten wuerde.
  const [menu, setMenu] = useState<{ i: number; x: number; y: number } | null>(null);
  const [kuerzen, setKuerzen] = useState<number | null>(null);  // Lauf im Kürzen-Dialog
  // Sortieren per Klick auf die Spaltenueberschrift (Wunsch eines Nutzers, 10.10.2026). Erster Klick
  // aufsteigend, zweiter absteigend; „#" stellt die Laufreihenfolge wieder her. Die Zeilen behalten
  // ihre Laufnummer — Auswahl, Vergleich und Aussortieren haengen am Lauf, nicht an der Position.
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortAsc, setSortAsc] = useState(true);
  // Aussortierte/abgetrennte Läufe stehen nicht mehr in den Segmenten — die Hinweise oben sind
  // die einzige Spur davon, deshalb auch bei 0 Läufen rendern (alle aussortiert/abgetrennt).
  if (!segments.length && !excluded.length && !poweredRuns.length && !keptWindows.length) return null;
  // Uhrzeit in Spot-Ortszeit. `uhr()` erwartet einen WANDUHR-Offset ab Session-Start; wer eine
  // Session-Zeit hat (Ausschluss-Fenster, Fremdkraft-Vorschlaege), schickt sie durch `wanduhrMs`.
  // Frueher stand hier `sessionStartMs + t_start_ms` — das liess den Zuschnitt weg UND die
  // Pausen, jeder Lauf war also zu frueh (s. src/lib/clock.ts).
  const sessionStartMs = new Date(startedAt).getTime();
  const uhr = (msAbStart: number): string => zeitVerborgen ? relZeit(msAbStart)
    : fmtTime(new Date(sessionStartMs + msAbStart).toISOString(), tz,
            { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const runClock = (s: any): string => {
    const ms = laufUhrzeitMs(s, trimStartMs, pausen);
    return ms == null ? "–" : uhr(ms);
  };
  const showPower = !schnee && !seil && !!powerFor && segments.some((s) => powerFor(s.avg_speed_mps, s.avg_pump_hz) != null);
  const bestDist = maxVon(segments.map((s) => (istAufstieg(s) ? 0 : (seil ? s.spruenge : s.distance_m) ?? 0)));
  const tour = segments.some(istAufstieg);    // Skitour: Auf- und Abstieg mit Vorzeichen, dazu Hoehenmeter je Stunde
  const hasPump = !schnee && !seil && segments.some((s) => s.avg_pump_hz != null && (s.pumps ?? 0) > 0);
  const hasUhrTakt = !schnee && !hasPump && segments.some((s) => s.uhr_takt_min != null);   // Takt laut Uhr (Suunto, 16.11.2026)
  const hasSw = segments.some((s) => s.sw_n != null);   // Schwuenge Ski/Snowboard alpin (02.12.2026, analysis/schwung.py)
  // Schnee (05.12.2026): nur Dauer, Strecke, Tempo, Schwuenge (Anzahl L/R, Radius, g, Rhythmus) und Ø Puls.
  const fs = !schnee && !seil;   // Foil-/Pump-Spalten zeigen
  const hasSwR = schnee && segments.some((s) => s.sw_radius_m != null);
  // Last je Lauf inkl. Schwerkraft statt Quer-g (05.12.2026): Beschleunigung, sonst GPS; Max. bei aelteren Auswertungen
  // aus sw_g_max nachgerechnet (GPS-Last = sqrt(1+g_quer²) ist monoton), das Mittel nicht (waere nur angenaehert).
  const swLastMax = (s: any): number | null =>
    s.sw_acc_max ?? s.sw_last_max ?? (s.sw_g_max != null ? Math.sqrt(1 + s.sw_g_max * s.sw_g_max) : null);
  const swLastMittel = (s: any): number | null => s.sw_acc_mittel ?? s.sw_last_mittel ?? null;
  const hasSwGm = schnee && segments.some((s) => swLastMittel(s) != null);
  const hasSwPm = schnee && segments.some((s) => s.sw_pro_min != null);
  // Hoehenmeter bergab und Ø Gefaelle je Lauf (05.12.2026) — nur wenn die Aufnahme eine Hoehe hat.
  const hasHm = schnee && segments.some((s) => s.sw_hm_ab != null);
  // Hoechstpuls im Lauf (Wunsch eines Nutzers, 15.08.: „max Heartrate pro Lauf").
  const maxHr = (s: any): number | null => {
    if (!hr.length || s?.i_start == null || s?.i_end == null) return null;
    let m = 0;
    for (let i = Math.max(0, s.i_start); i <= Math.min(s.i_end, hr.length - 1); i++) {
      const v = hr[i];
      if (v != null && v > m) m = v;
    }
    return m || null;
  };
  const hasHr = fs && segments.some((s) => maxHr(s) != null);
  // Start-, End- und Durchschnittspuls je Lauf (Jan, 26.09.2026) — aus denselben Messpunkten wie
  // der Hoechstpuls. Start/Ende = erster/letzter GEMESSENE Wert im Lauf, nicht hr[i_start]: am
  // Laufanfang fehlt der Puls oft ein paar Sekunden.
  const hrWerte = (s: any): number[] => {
    if (!hr.length || s?.i_start == null || s?.i_end == null) return [];
    const out: number[] = [];
    for (let i = Math.max(0, s.i_start); i <= Math.min(s.i_end, hr.length - 1); i++) {
      const v = hr[i];
      if (v != null && v > 0) out.push(v);
    }
    return out;
  };
  // Pulsabfall nach dem Lauf (Heart Rate Recovery; Wunsch eines Nutzers, Jan 14.10.2026): Hoechstpuls
  // des Laufs minus Puls 60 bzw. 120 s nach Laufende. Kein neues Messen, die Uhr zeichnet in den
  // Pausen ohnehin weiter auf. „–", wenn dort kein Messwert liegt (±5 s: Auto-Pause, Uhr nicht am
  // Arm, Aufnahme zu Ende) oder der naechste Lauf vorher beginnt — dann steigt der Puls schon wieder.
  const chrono = segments.filter((s) => s?.i_start != null).sort((a, b) => a.i_start - b.i_start);
  const hrDrop = (s: any, sek: number): number | null => {
    if (!zeiten || !hr.length || s?.i_end == null || s.i_end >= zeiten.length) return null;
    const ziel = zeiten[s.i_end] + sek * 1000;
    const naechster = chrono.find((x) => x.i_start > s.i_end);
    if (naechster && naechster.i_start < zeiten.length && zeiten[naechster.i_start] <= ziel) return null;
    let best: number | null = null, abst = 5001;
    for (let i = s.i_end + 1; i < zeiten.length && zeiten[i] <= ziel + 5000; i++) {
      const d = Math.abs(zeiten[i] - ziel), v = hr[i];
      if (d < abst && v != null && v > 0) { abst = d; best = v; }
    }
    const top = maxHr(s);
    return best != null && top != null ? top - best : null;
  };
  const hasDrop = fs && hasHr && segments.some((s) => hrDrop(s, 60) != null || hrDrop(s, 120) != null);
  const drop = (v: number | null) => (v != null ? `${v > 0 ? "−" : v < 0 ? "+" : ""}${Math.abs(v)} bpm` : "–");
  const bpm = (v: number | null | undefined) => (v != null ? `${Math.round(v)} bpm` : "–");
  // Kadenz-Zellen ohne Einheit — die steht in der Spaltenüberschrift (Hz bzw. /min).
  const hz = (v: number | null | undefined) => (v != null ? pf.value(v) : "–");
  const speedOf = (s: any, kind: "avg" | "max" | "min"): number | null =>
    s[`${kind}_${win}s`] ?? (kind === "avg" ? s.avg_speed_mps : kind === "max" ? s.max_speed_mps : s.min_speed_mps) ?? null;
  const val = (s: any, kind: "avg" | "max" | "min") => {
    const v = speedOf(s, kind);
    return v != null ? (v * 3.6).toFixed(1) : "–";
  };
  const hrAvg = (s: any): number | null => { const w = hrWerte(s); return w.length ? w.reduce((a, b) => a + b, 0) / w.length : null; };
  // Schnee: Ø Puls je Lauf aus dem Track, sonst der Mittelwert der Erkennung (v2_hr_bpm).
  const hrAvgSchnee = (s: any): number | null => hrAvg(s) ?? s.v2_hr_bpm ?? null;
  const hasHrSchnee = schnee && segments.some((s) => hrAvgSchnee(s) != null);
  // Skitour mit Vorzeichen: bergauf +, bergab −. Sonst wie bisher der Betrag bergab.
  const vz = (ab: number | null | undefined, auf: number | null | undefined): number | null =>
    (auf != null ? auf : ab == null ? null : tour ? -ab : ab);
  const hmVon = (s: any): number | null => vz(s.sw_hm_ab, s.hm);
  const pctVon = (s: any): number | null => vz(s.sw_gefaelle_pct, s.steigung_pct);
  const vzText = (v: number | null): string => (v == null ? "–" : !tour ? String(Math.round(v))
    : `${Math.round(v) > 0 ? "+" : Math.round(v) < 0 ? "−" : ""}${Math.abs(Math.round(v))}`);
  // Sortierwert je Spalte; fehlende Werte stehen immer unten, egal in welcher Richtung.
  const SORT: Record<string, (s: any) => number | null | undefined> = {
    start: (s) => s.t_start_ms, distance: (s) => s.distance_m, duration: (s) => s.duration_s,
    avg: (s) => s.avg_speed_mps, max: (s) => speedOf(s, "max"), min: (s) => speedOf(s, "min"),
    power: (s) => powerFor?.(s.avg_speed_mps, s.avg_pump_hz), pumps: (s) => s.pumps,
    distPerPump: (s) => (s.pumps ? s.distance_m / s.pumps : null), avgPump: (s) => s.avg_pump_hz, uhrTakt: (s) => s.uhr_takt_min,
    pumpMax: (s) => s.max_pump_hz, hrStart: (s) => hrWerte(s)[0] ?? null, hrAvg: (s) => hrAvg(s),
    hrMax: (s) => maxHr(s), hrEnd: (s) => { const w = hrWerte(s); return w.length ? w[w.length - 1] : null; },
    hrDrop60: (s) => hrDrop(s, 60), hrDrop120: (s) => hrDrop(s, 120),
    glide: (s) => s.longest_glide_s,
    spruenge: (s) => s.spruenge, takt: (s) => s.takt_min, seilHr: (s) => s.hr_avg, seilHrMax: (s) => s.hr_max,
    turns: (s) => { const d = drehungen?.[segments.indexOf(s)]; return d ? d.wende + d.halse : null; },
    swN: (s) => s.sw_n, swG: (s) => (schnee ? swLastMax(s) : s.sw_g_max),
    swR: (s) => s.sw_radius_m, swGm: (s) => swLastMittel(s), swPm: (s) => s.sw_pro_min, hrAvgSchnee: (s) => hrAvgSchnee(s),
    hm: (s) => hmVon(s), gefaelle: (s) => pctVon(s), hmh: (s) => s.hm_h,
  };
  const order = zeitfolge(segments);
  if (sortKey && SORT[sortKey]) {
    const f = SORT[sortKey];
    order.sort((a, b) => {
      const va = f(segments[a]), vb = f(segments[b]);
      if (va == null || vb == null) return va == null ? (vb == null ? a - b : 1) : -1;
      return (sortAsc ? va - vb : vb - va) || a - b;
    });
  }
  const sortBy = (k: string | null) => {
    if (k === null) { setSortKey(null); setSortAsc(true); return; }
    if (sortKey === k) setSortAsc((v) => !v); else { setSortKey(k); setSortAsc(true); }
  };
  const th = (k: string | null, label: React.ReactNode) => {
    const aktiv = k !== null && sortKey === k;
    return (
      <th key={k ?? "nr"} className="px-3 py-2 font-medium" aria-sort={aktiv ? (sortAsc ? "ascending" : "descending") : undefined}>
        <button type="button" onClick={() => sortBy(k)}
          className={`inline-flex items-center gap-0.5 uppercase tracking-wide hover:text-slate-200 ${aktiv ? "text-brand-600 dark:text-brand-300" : ""}`}>
          {label}{aktiv && <span aria-hidden>{sortAsc ? "▲" : "▼"}</span>}
        </button>
      </th>
    );
  };
  // Lauf aussortieren / wieder aufnehmen: der Server rechnet die Session danach neu und
  // liefert die frischen Kennzahlen zurück -> Seite und Listen-Cache aktualisieren.
  // `onSaved` ist `uebernehmen` und zieht den Listen-Cache gezielt nach; der frühere
  // `invalidateSessionListCache()` warf zusätzlich die Scrollposition weg und ist damit unnötig.
  const after = (s: SessionSummary) => { onSelect(null); onSaved?.(s); };
  const doExclude = (i: number) => {
    if (!confirm(t("sd.excludeConfirm"))) return;
    setBusy(true);
    api.excludeRun(sessionId, i).then(after).catch((e) => alert(t("sd.excludeFail") + e)).finally(() => setBusy(false));
  };
  const doInclude = (i: number) => {
    setBusy(true);
    api.includeRun(sessionId, i).then(after).catch((e) => alert(t("sd.excludeFail") + e)).finally(() => setBusy(false));
  };
  // Fremdkraft-Vorschlag zurückholen / wieder abtrennen (Erkennung v2). Der Grund-Text wird
  // HIER gebaut (lokalisiert aus den Messwerten) — metrics.grund ist deutscher Admin-Klartext.
  const doKeep = (r: any, keep: boolean) => {
    setBusy(true);
    api.keepPoweredRun(sessionId, r.t_start_ms ?? r[0], r.t_end_ms ?? r[1], keep)
      .then(after).catch((e) => alert(t("sd.excludeFail") + e)).finally(() => setBusy(false));
  };
  const poweredWhy = (r: any): string => {
    const dur = Math.round(r.dauer_s ?? 0);
    const kmh = (r.kmh ?? 0).toFixed(1);
    // Vom Erkennungsmodell aussortiert (Erkennung v3, metrics.fremdkraft_laeufe mit quelle "v3"):
    // eigene Begruendung — „ohne eigene Kraft" waere fuer einen Gang an Land falsch.
    if (r.quelle === "v3") return t("v3.sepWhy", { dur, kmh });
    // Automatisch erkannte Autofahrt (04.10.2026): Spitze statt Schnitt, Dauer in Minuten.
    if (r.quelle === "fahrt") return t("fahrt.sepWhy", { kmh: Math.round(r.kmh ?? 0), min: Math.max(1, Math.round(dur / 60)) });
    // Von der Physik-Schranke verworfen: schneller als die Lauf-Spitze der Sportart (25.10.2026, zurueckholbar).
    if (r.quelle === "tempo") return t("tempo.sepWhy", { kmh: Math.round(r.kmh ?? 0), grenze: Math.round(r.grenze_kmh ?? 0) });
    return r.puls_antwort_bpm != null
      ? t("v2.sepWhyPulse", { dur, kmh, hr: (r.puls_antwort_bpm > 0 ? "+" : "") + Math.round(r.puls_antwort_bpm) })
      : t("v2.sepWhy", { dur, kmh });
  };
  return (
    <div className="mt-8">
      <div className="mb-3 flex items-center gap-2">
        {zugeklappt ? (
          <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen}
            className="flex items-center gap-1 text-sm font-semibold text-slate-200 hover:text-brand-500">
            <span aria-hidden="true" className="inline-block w-3">{offen ? "▾" : "▸"}</span>
            {t(zugeklappt ? "sd.foilSegmentsTitle" : "sd.runsTitle", { count: segments.length })}
          </button>
        ) : (
          <h3 className="text-sm font-semibold text-slate-200">{titel ?? t(zugeklappt ? "sd.foilSegmentsTitle" : "sd.runsTitle", { count: segments.length })}</h3>
        )}
        {offen && !seil && <span className="ml-auto text-xs text-slate-400">{t("sd.smoothToggle", { win })}</span>}
      </div>
      {excluded.length > 0 && (
        <div className="mb-3 rounded-xl border border-amber-300 bg-amber-500/10 p-3 dark:border-amber-900/60 dark:bg-amber-950/30">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-700 dark:text-amber-300">
            <FoilOffIcon className="h-4 w-4" />
            {excluded.length === 1 ? t("sd.excludedTitleOne") : t("sd.excludedTitle", { n: excluded.length })}
          </div>
          <p className="mt-1 text-sm leading-relaxed text-amber-700 dark:text-amber-200">{t("sd.excludedHint")}</p>
          <ul className="mt-2 space-y-1">
            {excluded.map(([from, to], i) => (
              <li key={`${from}-${to}`} className="flex flex-wrap items-center gap-2 text-sm text-slate-300">
                <span className="tabular-nums">
                  {uhr(wanduhrMs(pausen, from))}
                  {" · "}{fmtMMSS(Math.max(0, (to - from) / 1000))}
                </span>
                {canEdit && (
                  <button
                    onClick={() => doInclude(i)}
                    disabled={busy}
                    className="rounded-lg bg-slate-800 px-2 py-0.5 text-sm text-slate-200 hover:bg-slate-700 disabled:opacity-50"
                  >
                    {t("sd.includeRun")}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      {segments.length > 0 && offen && (
      <Card className="overflow-x-auto">
        <table className={`w-full text-sm ${seil ? "min-w-[560px]" : "min-w-[820px]"}`}>
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
              <th className="px-3 py-2 font-medium" title={t("compare.add")}><CompareIcon className="h-4 w-4" /></th>
              {th(null, "#")}
              {th("start", t("sd.colStart"))}
              {seil && th("spruenge", t("sd.seilJumps"))}
              {!seil && th("distance", t("sd.colDistance"))}
              {th("duration", t("sd.colDuration"))}
              {seil && th("takt", `${t("sd.swRhythm")} (/min)`)}
              {seil && th("seilHr", t("sd.colHrAvg"))}
              {seil && th("seilHrMax", t("sd.colMaxHr"))}
              {!seil && th("avg", t("sd.colAvg"))}
              {!seil && th("max", t("sd.colMax", { win }))}
              {fs && th("min", t("sd.colMin", { win }))}
              {drehungen && th("turns", t("sd.colTurns"))}
              {hasSw && th("swN", t("sd.swTurns"))}
              {hasSwR && th("swR", `${t("sd.swRadius")} (m)`)}
              {hasSw && th("swG", schnee ? `${t("sd.swLoadMax")} (g)` : t("sd.swMaxG"))}
              {hasSwGm && th("swGm", `${t("sd.swLoadMean")} (g)`)}
              {hasSwPm && th("swPm", `${t("sd.swRhythm")} (/min)`)}
              {hasHm && th("hm", `${t("sd.colElev")} (m)`)}
              {hasHm && th("gefaelle", `${t(tour ? "sd.colGrade" : "sd.colSlope")} (%)`)}
              {tour && th("hmh", "m/h")}
              {hasHrSchnee && th("hrAvgSchnee", t("sd.colHrAvg"))}
              {showPower && th("power", t(zugeklappt ? "sd.colFoilDrag" : "sd.colPower"))}
              {fs && th("pumps", t("sd.colPumps"))}
              {hasPump && th("distPerPump", t("sd.colDistPerPump"))}
              {hasPump && th("avgPump", t("sd.colAvgPump", { unit: pf.suffix }))}
              {hasUhrTakt && th("uhrTakt", `${t("sd.taktUhr")} (${pf.suffix})`)}
              {hasPump && th("pumpMax", t("sd.colPumpMaxMin", { unit: pf.suffix }))}
              {hasHr && th("hrStart", t("sd.colHrStart"))}
              {hasHr && th("hrAvg", t("sd.colHrAvg"))}
              {hasHr && th("hrMax", t("sd.colMaxHr"))}
              {hasHr && th("hrEnd", t("sd.colHrEnd"))}
              {hasDrop && th("hrDrop60", t("sd.colHrDrop", { s: 60 }))}
              {hasDrop && th("hrDrop120", t("sd.colHrDrop", { s: 120 }))}
              {fs && th("glide", t("sd.colGlide"))}
              {canEdit && <th className="px-3 py-2 font-medium" aria-label={t("sd.runActions")} />}
            </tr>
          </thead>
          <tbody>
            {order.map((i) => {
              const s = segments[i];
              const auf = istAufstieg(s);
              const best = !auf && ((seil ? s.spruenge : s.distance_m) ?? 0) === bestDist;
              const sel = selected === i;
              return (
                <tr
                  key={i}
                  onClick={() => onSelect(sel ? null : i)}
                  className={`cursor-pointer border-b border-slate-800/50 hover:bg-slate-800/50 ${sel ? "bg-brand-500/20" : best ? "bg-brand-500/5" : ""}`}
                >
                  <td className="px-3 py-2">
                    {(() => {
                      const ref = vergleichRef ? vergleichRef(i) : { sessionId, runIdx: i };
                      const inCmp = compareRefs.some((r) => refKey(r) === refKey(ref));
                      return (
                        <button
                          onClick={(e) => { e.stopPropagation(); toggleCompare(ref); }}
                          title={inCmp ? t("compare.remove") : t("compare.add")}
                          className={inCmp ? "text-brand-400" : "text-slate-400 hover:text-slate-200"}
                        >
                          <CompareIcon className="h-4 w-4" />
                        </button>
                      );
                    })()}
                  </td>
                  <td className="px-3 py-2 tabular-nums">
                    {laufNr(segments, i)}{best && <span className="ml-1 inline-flex align-middle text-brand-400" title={t(seil ? "sd.seilLongest" : "sd.farthestRunTitle")}><StarIcon className="h-3.5 w-3.5" filled /></span>}
                  </td>
                  <td className="px-3 py-2 tabular-nums text-slate-300">{runClock(s)}</td>
                  {seil && <td className="px-3 py-2 font-semibold tabular-nums">{s.spruenge}</td>}
                  {!seil && <td className="px-3 py-2 tabular-nums">{Math.round(s.distance_m)} m</td>}
                  <td className="px-3 py-2 tabular-nums">{fmtMMSS(s.duration_s)}</td>
                  {seil && <td className="px-3 py-2 tabular-nums">{s.takt_min != null ? Math.round(s.takt_min) : "–"}</td>}
                  {seil && <td className="px-3 py-2 tabular-nums">{bpm(s.hr_avg)}</td>}
                  {seil && <td className="px-3 py-2 tabular-nums">{bpm(s.hr_max)}</td>}
                  {!seil && <td className="px-3 py-2 tabular-nums">{s.avg_speed_mps != null ? (s.avg_speed_mps * 3.6).toFixed(1) : "–"}</td>}
                  {!seil && <td className="px-3 py-2 tabular-nums">{val(s, "max")}</td>}
                  {fs && <td className="px-3 py-2 tabular-nums">{val(s, "min")}</td>}
                  {drehungen && <td className="px-3 py-2 tabular-nums">{drehungen[i] ? `${drehungen[i].wende} / ${drehungen[i].halse}` : "–"}</td>}
                  {hasSw && <td className="px-3 py-2 tabular-nums">
                    {s.sw_n ?? "–"}
                    {schnee && s.sw_n != null && s.sw_l != null && s.sw_r != null &&
                      <span className="ml-1 text-slate-400">({t("sd.swLR", { l: s.sw_l, r: s.sw_r })})</span>}
                  </td>}
                  {hasSwR && <td className="px-3 py-2 tabular-nums">{s.sw_radius_m != null ? Math.round(s.sw_radius_m) : "–"}</td>}
                  {hasSw && <td className="px-3 py-2 tabular-nums">{(() => {
                    const v = schnee ? swLastMax(s) : s.sw_g_max;
                    return v != null ? v.toFixed(2) : "–";
                  })()}</td>}
                  {hasSwGm && <td className="px-3 py-2 tabular-nums">{swLastMittel(s)?.toFixed(2) ?? "–"}</td>}
                  {hasSwPm && <td className="px-3 py-2 tabular-nums">{s.sw_pro_min != null ? s.sw_pro_min.toFixed(1) : "–"}</td>}
                  {hasHm && <td className="px-3 py-2 tabular-nums">{vzText(hmVon(s))}</td>}
                  {hasHm && <td className="px-3 py-2 tabular-nums">{vzText(pctVon(s))}</td>}
                  {tour && <td className="px-3 py-2 tabular-nums">{s.hm_h ?? "–"}</td>}
                  {hasHrSchnee && <td className="px-3 py-2 tabular-nums">{bpm(hrAvgSchnee(s))}</td>}
                  {showPower && (
                    <td className="px-3 py-2 tabular-nums text-brand-400">
                      {(() => { const w = powerFor!(s.avg_speed_mps, s.avg_pump_hz); return w != null ? `${w} W` : "–"; })()}
                    </td>
                  )}
                  {fs && <td className="px-3 py-2 tabular-nums">{s.pumps ?? "–"}</td>}
                  {hasPump && <td className="px-3 py-2 tabular-nums">{s.pumps ? `${(s.distance_m / s.pumps).toFixed(1)} m` : "–"}</td>}
                  {hasPump && <td className="px-3 py-2 tabular-nums">{hz(s.avg_pump_hz)}</td>}
                  {hasUhrTakt && <td className="px-3 py-2 tabular-nums">{hz(s.uhr_takt_min != null ? s.uhr_takt_min / 60 : null)}</td>}
                  {hasPump && <td className="px-3 py-2 tabular-nums">{hz(s.max_pump_hz)} / {hz(s.min_pump_hz)}</td>}
                  {hasHr && (() => {
                    const w = hrWerte(s);
                    const avg = w.length ? w.reduce((a, b) => a + b, 0) / w.length : null;
                    return (<>
                      <td className="px-3 py-2 tabular-nums">{bpm(w.length ? w[0] : null)}</td>
                      <td className="px-3 py-2 tabular-nums">{bpm(avg)}</td>
                      <td className="px-3 py-2 tabular-nums">{bpm(maxHr(s))}</td>
                      <td className="px-3 py-2 tabular-nums">{bpm(w.length ? w[w.length - 1] : null)}</td>
                    </>);
                  })()}
                  {hasDrop && <td className="px-3 py-2 tabular-nums">{drop(hrDrop(s, 60))}</td>}
                  {hasDrop && <td className="px-3 py-2 tabular-nums">{drop(hrDrop(s, 120))}</td>}
                  {fs && <td className="px-3 py-2 tabular-nums">{s.longest_glide_s != null ? `${s.longest_glide_s.toFixed(1)} s` : "–"}</td>}
                  {canEdit && (
                    <td className="px-3 py-2 text-right" onClick={(e) => e.stopPropagation()}>
                      {/* Aufstiege sind gerechnet, nicht erkannt: kein Aussortieren/Kuerzen */}
                      {!auf && <>
                      {/* „⋯"-Menü (23.10.2026): Aussortieren wie bisher + Anfang/Ende kürzen (seltener Fall,
                          deshalb nicht als eigener Knopf in jeder Zeile). */}
                      <button
                        onClick={(e) => {
                          const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
                          setMenu(menu?.i === i ? null : { i, x: r.right, y: r.bottom });
                        }}
                        disabled={busy}
                        title={t("sd.runActions")}
                        aria-label={t("sd.runActions")}
                        className="rounded-md border border-slate-700 px-2 py-0.5 text-base font-bold leading-none text-slate-200 hover:border-brand-500 hover:bg-slate-800 disabled:opacity-50"
                      >
                        ⋯
                      </button>
                      {menu?.i === i && createPortal(<>
                        {/* Ins <body> (Portal): in der Karte verschob ein Vorfahr mit transform das `fixed`-Menue
                            um eine Zeile nach unten und rechts aus dem Bild (Jan, 23.10.2026). */}
                        <div className="fixed inset-0 z-[1500]" onClick={() => setMenu(null)} />
                        <div className="fixed z-[1501] w-60 rounded-xl border border-brand-500/60 bg-slate-900 py-1 text-left shadow-2xl"
                          style={{ left: Math.max(8, Math.min(menu.x - 240, window.innerWidth - 248)), top: Math.min(menu.y + 4, window.innerHeight - 110) }}>
                          <button type="button" onClick={() => { setMenu(null); doExclude(i); }}
                            className="flex w-full items-center gap-2 px-3 py-2 text-sm text-slate-100 hover:bg-slate-800">
                            <FoilOffIcon className="h-4 w-4" /> {t("sd.excludeRun")}
                          </button>
                          {zeiten && s.t_start_ms != null && s.t_end_ms != null && (
                            <button type="button" onClick={() => { setMenu(null); setKuerzen(i); }}
                              className="flex w-full items-center gap-2 px-3 py-2 text-sm text-slate-100 hover:bg-slate-800">
                              <span aria-hidden className="w-4 text-center">↔</span> {t("sd.trimRun")}
                            </button>
                          )}
                        </div>
                      </>, document.body)}
                      </>}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
        {kuerzen != null && zeiten && segments[kuerzen] && (
          <LaufKuerzen sessionId={sessionId} nr={kuerzen + 1}
            vonMs={segments[kuerzen].t_start_ms + (trimStartMs ?? 0)} bisMs={segments[kuerzen].t_end_ms + (trimStartMs ?? 0)}
            zeiten={zeiten} speeds={speeds} hr={hr}
            onClose={() => setKuerzen(null)} onSaved={after} />
        )}
      </Card>
      )}
      {/* Gehoert zur Lauf-Tabelle, nicht unter die Lage-Tabelle (Jan, 08.10.2026). */}
      {segments.length > 0 && offen && (
        <p className="mt-2 px-1 text-xs text-slate-400">
          {!seil && t("sd.tableFooter")}
        </p>
      )}
      {/* Fremdkraft-Vorschläge der Erkennung v2: abgetrennte Läufe (Boot/Auto/Motor-Verdacht) mit
          Grund und Ein-Tipp-Rückholung — Vorschlag, keine stille Löschung. Für ALLE sichtbar
          (Transparenz, warum die Zahlen so sind), Knöpfe nur mit Bearbeitungsrecht. */}
      {(poweredRuns.length > 0 || keptWindows.length > 0) && (
        <div className="mt-3 rounded-xl border border-sky-300 bg-sky-500/10 p-3 dark:border-sky-900/60 dark:bg-sky-950/30">
          {/* Zugeklappt als eine blaue Zeile (Jan 18.11.2026), Klick klappt auf. */}
          <button type="button" onClick={() => setSepOffen((o) => !o)} aria-expanded={sepOffen}
            className="flex w-full items-center gap-2 text-left font-semibold text-sky-700 hover:underline dark:text-sky-300">
            <span aria-hidden="true" className="inline-block w-3">{sepOffen ? "▾" : "▸"}</span>
            <FoilOffIcon className="h-4 w-4" />
            {t("v2.sepTitle")} ({poweredRuns.length + keptWindows.length})
          </button>
          {sepOffen && poweredRuns.length > 0 && (
            <p className="mt-1 leading-relaxed text-sky-800 dark:text-sky-200">{t("v2.sepIntro")}</p>
          )}
          {sepOffen && <ul className="mt-2 space-y-1.5">
            {poweredRuns.map((r: any) => (
              <li key={`${r.t_start_ms}`} className="flex flex-wrap items-center gap-2 text-slate-300">
                <span className="tabular-nums">{uhr(wanduhrMs(pausen, r.t_start_ms))}</span>
                <span>{poweredWhy(r)}</span>
                {canEdit && (
                  <button onClick={() => doKeep(r, true)} disabled={busy}
                    className="rounded-lg bg-brand-500 px-2.5 py-0.5 font-medium text-slate-950 hover:bg-brand-400 disabled:opacity-50">
                    {t("v2.keep")}
                  </button>
                )}
              </li>
            ))}
            {keptWindows.map(([from, to]) => (
              <li key={`kept-${from}`} className="flex flex-wrap items-center gap-2 text-slate-300">
                <span className="tabular-nums">
                  {uhr(wanduhrMs(pausen, from))}
                  {" · "}{fmtMMSS(Math.max(0, (to - from) / 1000))}
                </span>
                <span>{t("v2.keptLabel")}</span>
                {canEdit && (
                  <button onClick={() => doKeep([from, to], false)} disabled={busy}
                    className="rounded-lg bg-slate-800 px-2 py-0.5 text-slate-200 hover:bg-slate-700 disabled:opacity-50">
                    {t("v2.unkeep")}
                  </button>
                )}
              </li>
            ))}
          </ul>}
        </div>
      )}
      {/* LAGE JE LAUF (Jan, 22.09.2026: „sollte eher als zusaetzliche stats-zeile in der tabelle
          je lauf angezeigt & berechnet werden oder?").
          Bewusst eine eigene kleine Tabelle unter der grossen statt weiterer Spalten: die grosse
          hat schon 15 und scrollt waagerecht, und diese Zahlen gibt es nur bei Handy-am-Brett —
          sie wuerden bei allen anderen Aufnahmen als leere Spalten mitlaufen.
          Was hier NICHT steht: Montage-Drehung, Gier/GPS-Gegenprobe und die Abtastraten. Die
          gehoeren zur AUFNAHME und waeren in jeder Zeile dieselbe Zahl; sie bleiben unter der
          Lage-Ansicht stehen. */}
      {laufKennz.some((k) => k.ok) && (
        <Card className="mt-4 overflow-x-auto">
          <div className="flex flex-wrap items-center gap-2 px-3 pt-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{t("sd.attitudePerRun")}</p>
            <span className="ml-auto"><KorrekturUmschalter korr={lageKorr} onChange={setLageKorr} /></span>
          </div>
          <table className="w-full min-w-[520px] text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                <th className="px-3 py-2 font-medium">#</th>
                <th className="px-3 py-2 font-medium">{t("sd.colDuration")}</th>
                <PhasenKopf />
                <th className="px-3 py-2 font-medium">{t("board.mounting").replace(/\s*[:：]\s*$/, "")}</th>
              </tr>
            </thead>
            {laufKennz.filter((k) => k.ok).map((k) => (
                // Je Lauf eine Zeile pro Phase (Jan, 08.10.2026); Nummer und Montage einmal je Lauf.
                <LaufPhasenZeilen key={k.lauf} k={k} korr={lageKorr}
                  onClick={() => onSelect(selected === k.lauf ? null : k.lauf)}
                  className={`cursor-pointer ${LAUF_HOVER} ${selected === k.lauf ? "bg-brand-500/20" : ""}`}
                  vorne={(n) => (<>
                    <td rowSpan={n} className="px-3 py-1.5 align-top tabular-nums">{k.lauf + 1}</td>
                    {/* Laufdauer der Uebersicht zuliebe (Jan, 08.10.2026). */}
                    <td rowSpan={n} className="px-3 py-1.5 align-top tabular-nums">{fmtMMSS(segments[k.lauf]?.duration_s)}</td>
                  </>)}
                  hinten={(n) => (<>
                  {/* Die Montage je Lauf SICHTBAR machen (Jan, 22.09.): das Handy kann zwischen
                      zwei Laeufen verrutschen. Grau, wenn sie nicht aus diesem Lauf stammt,
                      sondern von der ganzen Aufnahme geerbt ist — dann war das Signal hier zu
                      unklar, und die Zahl ist keine eigene Messung.

                      KEINE WARNFARBE UND KEIN ⚠ mehr (Jan, 23.09.2026: „die gradzahl muss
                      garnicht hervorgehoben werden mehr"). Anlass war sein eigener Test: er hat
                      das Handy MIT ABSICHT mitten in der Aufnahme gedreht, die Erkennung hat das
                      korrekt gemeldet — und das bernsteinfarbene „⚠ vermutlich verrutscht" las
                      sich trotzdem wie ein Defekt, den er sich nicht erklaeren konnte. Eine
                      abweichende Gradzahl SAGT ja schon, dass die Montage eine andere war; ein
                      Alarm macht daraus einen Fehler, wo keiner ist. Die Erklaerung bleibt im
                      Tooltip, fuer den, der hinschaut. */}
                  <td rowSpan={n} className={`px-3 py-1.5 align-top tabular-nums ${k.rot_eigen ? "" : "text-slate-500"}`}
                    title={k.rot_verrutscht ? t("sd.mountSlipped")
                      : k.rot_strittig ? t("sd.mountDisputed")
                      : k.rot_eigen ? `${t("board.mountAuto")} · ${k.rot_klarheit ?? "–"}`
                      : t("sd.mountInherited")}>
                    {k.rot_deg != null ? `${Math.round(k.rot_deg)}°` : "–"}
                  </td>
                  </>)} />
              ))}
            
          </table>
          <LaufLegende />
        </Card>
      )}
    </div>
  );
}

// ---- Sportart-Klassifikation (docs/sport-classification.md) ----
// Hinweis „sieht nach einer Wind-Session aus" (Jan, 19.10.2026: „Hinweis anbieten und wegklickbar
// ohne zu akzeptieren"): Knopf je Wind-Sportart (die eigene zuerst) oder „Nein, passt so" — das blendet
// ihn fuer diese Session auf allen Geraeten aus, ohne etwas zu aendern.
function WindHinweis({ session, onChange }: { session: SessionSummary; onChange: (s: SessionSummary) => void }) {
  const t = useT();
  const [weg, setWeg] = useState(false);
  const [busy, setBusy] = useState(false);
  const v = session.wind_vorschlag;
  if (!v || weg) return null;
  const rg = v.regel || {};
  const nimm = (sport: string) => {
    setBusy(true);
    api.setClassification(session.id, { sport })
      .then((r) => onChange({ ...session, sport_class: r.sport_class, data_quality: r.data_quality,
                              sport_source: r.sport_source, needs_classification: false, wind_vorschlag: null }))
      .catch(() => {}).finally(() => setBusy(false));
  };
  return (
    <div className="mb-4 rounded-xl border border-amber-600/40 bg-amber-500/10 p-3">
      <p className="mb-1 text-amber-800 dark:text-amber-200">{t("cls.windHint")}</p>
      <p className="mb-2 text-sm text-amber-800/80 dark:text-amber-200/80">
        {t("cls.ruleWhyWind", { dur: Math.round(rg.dauer_med ?? 0), kmh: (rg.tempo_med ?? 0).toFixed(1),
                                foil: Math.round((rg.anteil_foil ?? 0) * 100), fl: (rg.flaeche_km ?? 0).toFixed(1) })}
      </p>
      <div className="flex flex-wrap gap-2">
        {v.sportarten.map((sp) => (
          <button key={sp} disabled={busy} onClick={() => nimm(sp)}
            className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-medium text-slate-950 disabled:opacity-50">
            {t(`cls.sport.${sp}`)}
          </button>
        ))}
        <button disabled={busy} onClick={() => { setWeg(true); api.windHinweisWeg(session.id).catch(() => {}); }}
          className="rounded-lg border border-slate-600 px-3 py-1.5 text-sm text-slate-300">
          {t("cls.windHintNo")}
        </button>
      </div>
    </div>
  );
}

/** Zu spaet fuers Performance-Board eingegangen (22.12.2026, server/app/perf_frist.py): Hinweis fuer den Besitzer, Admins
 *  koennen die Session mit Begruendung trotzdem zaehlen lassen. */
function PerfFristHinweis({ session, admin, onChange }: { session: SessionSummary; admin: boolean; onChange: (s: SessionSummary) => void }) {
  const t = useT();
  const [fehler, setFehler] = useState("");
  const zuSpaet = session.perf_frist === "zu_spaet";
  const setzen = (an: boolean) => {
    const notiz = an ? window.prompt("Count this late ride on the Performance board anyway. Reason:")?.trim() : "";
    if (an && !notiz) return;
    setFehler("");
    api.adminPerfAusnahme(session.id, an, notiz ?? "").then((r) => onChange({ ...session, perf_frist: r.perf_frist })).catch((e) => setFehler(String(e)));
  };
  return (
    <div className="mb-4 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-slate-200">
      <p>{zuSpaet ? t("sd.perfZuSpaet", { n: "14" }) : "Admin: late ride, counts on the Performance board by exception."}</p>
      {admin && <button type="button" onClick={() => setzen(zuSpaet)}
        className="mt-2 rounded-lg border border-slate-600 px-3 py-1.5 text-sm font-semibold text-slate-200 hover:bg-slate-800">
        {zuSpaet ? "Admin: count anyway" : "Admin: remove exception"}</button>}
      {fehler && <p className="mt-2 font-semibold text-red-700 dark:text-red-400">{fehler}</p>}
    </div>
  );
}

// Drei Rollen in einem Bauteil, weil sie dieselbe Sache betreffen:
//   Besitzer + offene Frage -> freundliche Bitte, zuordnen ODER widersprechen
//   Besitzer, nichts offen   -> Kategorie frei änderbar (unauffällig, kein Alarm)
//   Fremder                  -> „Sieht nicht nach Pumpfoil aus" (eine Bitte, keine Anzeige)
function ClassificationPanel({ session, owned, onChange }: {
  session: SessionSummary; owned: boolean; onChange: (s: SessionSummary) => void;
}) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [appealOpen, setAppealOpen] = useState(false);
  const [appealText, setAppealText] = useState("");
  const [msg, setMsg] = useState("");
  const needs = !!session.needs_classification;

  const setClass = (patch: { sport?: string; data_quality?: string }) => {
    setBusy(true); setMsg("");
    api.setClassification(session.id, patch)
      .then((r) => onChange({ ...session, sport_class: r.sport_class, data_quality: r.data_quality,
                              sport_source: r.sport_source, needs_classification: false }))
      .catch((e) => setMsg(String(e)))
      .finally(() => setBusy(false));
  };

  // Fremde Sessions: der Knopf sitzt bei den anderen Melde-Knöpfen (NotPumpfoilButton), nicht hier.
  if (!owned) return null;

  const picker = (
    <div className="flex flex-wrap items-center gap-2">
      <select value={needs ? "" : (session.sport_class ?? "pumpfoil")} disabled={busy}
        onChange={(e) => e.target.value && setClass({ sport: e.target.value })}
        className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100">
        {needs && <option value="">{t("cls.choose")}</option>}
        {sortiereSports(SPORTS, t).map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
      </select>
      {/* Federation (privat, 02.12.2026): eigene Messung des Betreibers (REST) — fest, der Server lehnt Aendern ab */}
      {session.data_quality === "betreiber" ? <span className="text-sm text-slate-400">{t("cls.dq.betreiber")}</span> : (
      <select value={session.data_quality ?? "ok"} disabled={busy}
        onChange={(e) => setClass({ data_quality: e.target.value })}
        className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100">
        {DATA_QUALITY.map((k) => <option key={k} value={k}>{t(`cls.dq.${k}`)}</option>)}
      </select>)}
    </div>
  );

  // Hat die automatische Erkennung geurteilt (docs/sport-classification.md, Stufe 1b), erklären wir
  // das hier — auch dann, wenn sie eine Sportart gesetzt hat und nichts mehr „offen" ist. Der Nutzer
  // soll wissen, dass eine Maschine das war und dass er sie mit einem Klick überstimmen kann.
  const auto = session.sport_auto || null;
  // Dritter Grund, warum eine Session offen sein kann: die DATEI nennt einen Wassersport, der
  // weder fuer noch gegen Foilen spricht (Spiegel von `UNKLAR_WASSER` in `sessions.py`). Ohne
  // diesen Fall bekaeme der Besitzer den Text fuer GEMELDETE Sessions zu lesen — „ein anderer
  // Foiler glaubt ..." — obwohl niemand etwas gemeldet hat.
  const dateiUnklar = needs && !auto && ["stand_up_paddleboarding", "kitesurfing", "sailing",
    "windsurfing", "wakeboarding", "water_skiing"].includes((session.sport || "").toLowerCase());
  const m = auto?.merkmale;
  // Urteil der Sportart-REGEL (Admin hat es angewandt, server/app/analysis/sportregel.py): eigene
  // Begruendung je Muster. Kommt bewusst ohne `merkmale` — die Apps zeigen dann nur die Kopfzeile.
  const rg = auto?.regel;
  const regelWarum = !rg || !auto?.hinweis?.startsWith("regel.") ? null
    : auto.hinweis === "regel.wind"
      ? t("cls.ruleWhyWind", { dur: Math.round(rg.dauer_med ?? 0), kmh: (rg.tempo_med ?? 0).toFixed(1),
                               foil: Math.round((rg.anteil_foil ?? 0) * 100), fl: (rg.flaeche_km ?? 0).toFixed(1) })
      : auto.hinweis === "regel.welle"
        ? t("cls.ruleWhyWave", { dur: Math.round(rg.dauer_med ?? 0), kmh: (rg.tempo_med ?? 0).toFixed(1),
                                 zw: Math.round(rg.zw_weg_m ?? 0) })
        : t("cls.ruleWhyPump", { dur: Math.round(rg.dauer_med ?? 0), kmh: (rg.tempo_med ?? 0).toFixed(1) });
  const warum = regelWarum ?? (!m ? null
    : m.puls_antwort_bpm != null
      ? t("cls.autoWhyPulse", { dur: Math.round(m.laengster_lauf_s ?? 0),
                                kmh: (m.tempo_median_kmh ?? 0).toFixed(1),
                                hr: (m.puls_antwort_bpm > 0 ? "+" : "") + Math.round(m.puls_antwort_bpm) })
      : t("cls.autoWhy", { dur: Math.round(m.laengster_lauf_s ?? 0),
                           kmh: (m.tempo_median_kmh ?? 0).toFixed(1) }));

  // Nichts offen und kein Maschinen-Urteil -> kein Kasten. Die Kategorie ändert man dann in der
  // Aktionszeile (ClassPickers).
  if (!needs && !auto) return null;
  return (
    <div className="mb-4 rounded-xl border border-amber-600/40 bg-amber-500/10 p-3">
      <p className="mb-2 text-amber-800 dark:text-amber-200">
        {auto
          ? (needs ? t("cls.autoAsk")
                   : t("cls.autoSetAs", { sport: t(`cls.sport.${session.sport_class ?? "other"}`) }))
          : dateiUnklar ? t("cls.fileAsk", { sport: session.sport ?? "" })
          : t("cls.ownerAsk")}
      </p>
      {warum && <p className="mb-2 text-amber-800/80 dark:text-amber-200/80">{warum}</p>}
      {picker}
      {/* Widerspruch geht an den Admin und ist NUR nötig, wenn ein Mensch gemeldet hat. Beim reinen
          Maschinen-Urteil wählt der Besitzer einfach „Pumpfoil" — der Server laesst das seit heute
          direkt zu (sessions.set_classification). Den Umweg hier trotzdem anzubieten wuerde Jans
          Warteschlange mit Faellen fuellen, die niemand entscheiden muss. */}
      {/* Widerspruch NUR, wenn wirklich ein Mensch gemeldet hat. Beim Maschinen-Urteil und beim
          Datei-Fall waehlt der Besitzer einfach die richtige Sportart — ein Umweg ueber den Admin
          wuerde die Warteschlange mit Faellen fuellen, die niemand entscheiden muss. */}
      <div className="mt-2" hidden={(session.flag_count ?? 0) === 0 && (!!auto || dateiUnklar)}>
        {appealOpen ? (
          <div className="flex flex-col gap-2 sm:flex-row">
            <input value={appealText} onChange={(e) => setAppealText(e.target.value)}
              placeholder={t("cls.appealPlaceholder")}
              className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100" />
            <button disabled={busy}
              onClick={() => {
                setBusy(true); setMsg("");
                api.appealClassification(session.id, appealText)
                  .then(() => { setAppealOpen(false); onChange({ ...session, appeal_text: appealText || "—" }); })
                  .catch((e) => setMsg(String(e))).finally(() => setBusy(false));
              }}
              className="rounded-lg bg-brand-500 px-2.5 py-1.5 text-sm text-slate-950 hover:bg-brand-400">
              {t("cls.appealSend")}
            </button>
          </div>
        ) : session.appeal_text ? (
          <p className="text-sm text-slate-300">{t("cls.appealPending")}</p>
        ) : (
          <button onClick={() => setAppealOpen(true)}
            className="text-sm text-brand-700 hover:underline dark:text-brand-300">
            {t("cls.wasPumpfoil")}
          </button>
        )}
      </div>
      {msg && <p className="mt-1 text-sm text-red-700 dark:text-red-300">{msg}</p>}
    </div>
  );
}

// „Sieht nicht nach Pumpfoil aus" — steht bei den anderen Melde-Knöpfen, als mildeste Stufe links.
// Danach nur „Danke": bewusst OHNE Rückmeldung, ob die Meldung „gezählt" hat — sonst wird das
// Nachzählen zum Spiel, und die Wirkung tritt erst beim zweiten unabhängigen Melder ein.
// Melden einer FREMDEN Session — ganz unten unter den Lauf-Statistiken (Jan, 29.07.): oben stand es
// im Weg, und urteilen sollte man erst, nachdem man die Session angesehen hat. Holt den Stand selbst,
// weil die SocialBar oben nur die Session-ID kennt (gleiches Muster wie ClassPickers).
// Nur noch EIN Knopf (Jan, 24.12.2026): „Melden" entfiel — wirklich Anstoessiges kommt per Chat; Fotos, Videos, Kommentare
// und Spot-Texte haben ihr eigenes Melden. Alte Apps haben den Knopf noch, der Server behandelt ihn wie diesen hier.
function ReportButtons({ quelle }: { quelle: SessionQuelle }) {
  return (
    <div className="mt-8 border-t border-slate-800 pt-4">
      <NotPumpfoilButton quelle={quelle} />
    </div>
  );
}

function NotPumpfoilButton({ quelle }: { quelle: SessionQuelle }) {
  const t = useT();
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  if (done) return <span className="text-sm text-slate-400">{t("cls.thanks")}</span>;
  return (
    <button
      disabled={busy}
      onClick={() => {
        if (!window.confirm(t("cls.confirmFlag"))) return;
        setBusy(true);
        quelle.nichtPumpfoil().then(() => setDone(true)).catch(() => {}).finally(() => setBusy(false));
      }}
      className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-700 disabled:opacity-40"
    >
      <FoilOffIcon className="h-4 w-4 text-slate-400" /> {t("cls.notPumpfoil")}
    </button>
  );
}

// Klassifikations-Felder für die EIGENE Session — sitzen in der Aktionszeile an der Stelle, an der
// bei fremden Sessions „wirkt unecht"/„unangemessen" stehen (Jans Vorgabe). Sie holen ihren Stand
// selbst, weil die SocialBar nur die Session-ID kennt.
function ClassPickers({ sessionId, compact = false }: { sessionId: number; compact?: boolean }) {
  const t = useT();
  const [sport, setSport] = useState<string | null>(null);
  const [dq, setDq] = useState<string | null>(null);
  const [needs, setNeeds] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => {
    api.session(sessionId).then((x) => {
      setSport(x.sport_class ?? "pumpfoil");
      setDq(x.data_quality ?? "ok");
      setNeeds(!!x.needs_classification);
    }).catch(() => {});
  }, [sessionId]);
  if (sport == null) return null;
  const save = (patch: { sport?: string; data_quality?: string }) => {
    setBusy(true); setErr("");
    api.setClassification(sessionId, patch)
      .then((r) => { setSport(r.sport_class); setDq(r.data_quality); setNeeds(false); })
      .catch(() => setErr(t("cls.pickErr")))
      .finally(() => setBusy(false));
  };
  const cls = "rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100 disabled:opacity-40";
  return (
    <div className={`flex flex-wrap items-center gap-2 ${compact ? "" : "mb-4"}`}>
      <select value={needs ? "" : sport} disabled={busy} onChange={(e) => e.target.value && save({ sport: e.target.value })} className={cls}>
        {needs && <option value="">{t("cls.choose")}</option>}
        {sortiereSports(SPORTS, t).map((k) => <option key={k} value={k}>{t(`cls.sport.${k}`)}</option>)}
      </select>
      <select value={dq ?? "ok"} disabled={busy} onChange={(e) => save({ data_quality: e.target.value })} className={cls}>
        {DATA_QUALITY.map((k) => <option key={k} value={k}>{t(`cls.dq.${k}`)}</option>)}
      </select>
      {err && <span className="text-sm text-red-700 dark:text-red-300">{err}</span>}
    </div>
  );
}

/** Kachel „Läufe/Starts" (Jan, 01.09.). Links die Läufe — dieselbe Zahl wie bisher —, rechts die
 *  Startversuche, damit „2 Läufe" nicht wie ein fauler Abend aussieht, wenn es 15 Anläufe waren.
 *
 *  Zwei Zahlen aus ZWEI Detektoren: Läufe kommen aus dem Bewegungsmodell, Versuche aus reinem GPS
 *  (attempts-Preset: >= 2 s über ~8 km/h). Deshalb zwei Regeln:
 *   - ohne Versuchsdaten (`null`) bleibt es bei der alten Anzeige,
 *   - und wenn mehr Läufe als Versuche herauskommen (im Bestand 15 von 2265 Sessions — die zwei
 *     Detektoren sind sich dort uneins), zeigen wir NUR die Läufe statt eines unsinnigen „12/9".
 *  Gedeckelt wird bewusst nicht: die linke Zahl IST die Laufzahl der Session, sie darf nicht von
 *  der Liste darunter abweichen. */
function RunsStartsStat({ runs, attempts }: { runs: number; attempts: number | null }) {
  const t = useT();
  const [offen, setOffen] = useState(false);
  const paar = attempts != null && attempts > 0 && attempts >= runs;
  if (!paar) return <Stat label={t("stat.runs")} value={String(runs)} />;
  const quote = Math.round((100 * runs) / attempts!);
  return (
    <>
      <Card className="relative overflow-hidden p-1.5">
        <InfoKnopf label={t("stat.runsStartsInfo")} onClick={() => setOffen(true)} />
        <div className="flex items-baseline gap-1 leading-none">
          <span className="text-base font-bold tabular-nums text-brand-400 sm:text-lg">{runs}/{attempts}</span>
          <span className="text-[11px] text-slate-400">{quote} %</span>
        </div>
        <div className="mt-1 text-[10px] uppercase leading-tight tracking-wide text-slate-300">
          {t("stat.runsStarts")}
        </div>
      </Card>
      {offen && (
        <InfoDialog title={t("stat.runsStartsInfo")} text={t("stat.runsStartsTip")} onClose={() => setOffen(false)} />
      )}
    </>
  );
}


/**
 * „Ort verbergen" fuer EINE Aufnahme — drei Zustaende.
 *
 * Steht bei den uebrigen Aktionen unten, weil es eine Entscheidung ueber diese Aufnahme ist und
 * keine Anzeige-Einstellung. Was es bewirkt, sieht man sofort: die Karte springt nach Point Nemo,
 * und zwar auch fuer einen selbst (Jan, 25.09.2026: „dann sieht man sich selber an Point Nemo und
 * weiss: so darf auch jeder andere sehen").
 */
function OrtSchalter({ session, onChange }: {
  session: { id: number; ort_sichtbarkeit?: string | null; ort_verborgen?: boolean };
  onChange: (frisch: { ort_sichtbarkeit: string | null; ort_verborgen: boolean }) => void;
}) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const wert = session.ort_sichtbarkeit ?? "";
  return (
    <label className="inline-flex items-center gap-1.5 text-xs text-slate-300">
      <span className="sr-only">{t("sd.ortLabel")}</span>
      <select
        value={wert}
        disabled={busy}
        onChange={(e) => {
          const neu = e.target.value;
          setBusy(true);
          api.updateSessionMeta(session.id, { ort_sichtbarkeit: neu })
            .then((frisch) => onChange({
              ort_sichtbarkeit: frisch.ort_sichtbarkeit ?? null,
              ort_verborgen: !!frisch.ort_verborgen,
            }))
            .catch(() => {})
            .finally(() => setBusy(false));
        }}
        className={`rounded-lg bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 ${SELECT_SCHRUMPFT}`}
        title={t("sd.ortTitle")}
      >
        <option value="">{t("sd.ortProfil")}</option>
        <option value="show">{t("sd.ortZeigen")}</option>
        <option value="hide">{t("sd.ortVerbergen")}</option>
      </select>
      {session.ort_verborgen && (
        <span className="font-semibold text-brand-700 dark:text-brand-300">{t("sd.ortAktiv")}</span>
      )}
    </label>
  );
}
