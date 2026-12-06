// Federation: Foiler-Seite eines Partner-Fahrers (/federation/foiler/:fid, SYNC-MATRIX Punkt 5, 11.11.2026).
// Stufe 1: Name, Land, Bild, Supporter-Abzeichen, Sessions aus der Kopie. Ab Stufe 2 (Fahrer gibt diesem Partner
// Details) kommt der Rest LIVE von seiner Heimat — nur Abschnitte, die er fuer alle zeigt (foiler.py).
import EinSatz from "./EinSatz";
import { Heimat } from "./Heimat";
import { PlattformIcon, PlattformZeile, type PlattformKennung } from "./Plattform";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Avatar, Card, Spinner } from "../components/ui";
import { Flagge } from "../components/Flagge";
import { SupporterBadge } from "../components/SupporterBadge";
import { useT } from "../i18n";
import { RekordKacheln, type RekordSummen } from "../components/RekordKacheln";
import { renderCommunitySession } from "../pages/Sessions";
import type { CommunitySession } from "../lib/api";
import { ListenAnsicht } from "../components/ListenAnsicht";
import { useKompakteListe } from "../lib/kompakteListe";
import { fedGet, fedPost } from "./fed";
import { InteraktionHinweis, useFedInteraktion } from "./Interaktion";
import { linkUrl } from "./Markdown";
import { useFt } from "./i18n";

type Rekord = { value: number; started_at?: string | null; session_uuid?: string | null };
type Seite = {
  name: string | null; land: string | null; avatar_url: string | null; heimat?: string; stufe: number;
  supporter?: { stufe: number } | null; seit?: string; homespot?: string; uhren?: string[];
  foils?: { brand: string; model: string; size: string }[]; kanal?: string;
  rekorde?: Record<string, Rekord>;
  team_abzeichen?: { rang: number; event: string; team: string; datum: string }[];
  teams?: { name: string; logo_url: string | null; farbe: string | null; land: string | null }[];
  medien?: { kind: string; url: string | null; youtube_url: string | null; session_uuid: string | null }[];
  spot_notizen?: string[]; weitergereicht?: boolean; freundschaft?: "freund" | "angefragt" | "eingehend" | null; live?: boolean;
  freund?: boolean; gewicht_kg?: number | null; plattform?: PlattformKennung | null;
  summen?: RekordSummen | null;
  sessions: CommunitySession[];   // dieselbe Karte wie im Feed (bestenlisten.fremd_brief)
};

export default function FedFoiler() {
  const t = useT();
  const { fid } = useParams();
  const [d, setD] = useState<Seite | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const ft = useFt();
  const kompakt = useKompakteListe();
  const [busy, setBusy] = useState(false);
  // Review A13 (01.12.2026): Freundschaft/Live-Spot ueber Servergrenzen nur mit Einwilligung; Ablehnen/Beenden geht immer
  const darf = useFedInteraktion() !== false;
  const freundTun = (aktion: string, frage?: string) => {
    if (frage && !confirm(frage)) return;
    setBusy(true);
    fedPost<{ freundschaft: Seite["freundschaft"]; live: boolean }>(`/api/fed/freund/${fid}/${aktion}`, {})
      .then((r) => setD((alt) => alt && { ...alt, ...r })).catch((e) => alert(e.message)).finally(() => setBusy(false));
  };
  // Transparenz (12.11.2026): Fremd-Freund liegt auf einem ANDEREN Server — vor Zustimmung sagen, was dorthin geht.
  const FREMD = ft("foiler.noteThisRiderSHome");
  // 28.11.2026 (Jan): Zustimmungen ohne Popup — ein Satz, Einzelheiten aufklappbar (LIVE_DETAILS unten)
  const LIVE_DETAILS = ft("foiler.whileYouAreRecordingTheir");
  const liveSetzen = (an: boolean) =>
    fedPost<{ freundschaft: Seite["freundschaft"]; live: boolean }>(`/api/fed/freund/${fid}/live`, { an }, "PUT")
      .then((r) => setD((alt) => alt && { ...alt, ...r })).catch((e) => alert(e.message));
  useEffect(() => { fedGet<Seite>(`/api/fed/foiler/${encodeURIComponent(fid || "")}`).then(setD).catch((e) => setFehler(String(e.message || e))); }, [fid]);
  if (fehler) return <Card className="p-6"><p className="font-semibold text-slate-300">{t("foiler.notFound")}</p></Card>;
  if (!d) return <Spinner />;
  const r = d.rekorde || {};
  // Dieselben Kacheln wie auf der lokalen Profilseite (Jan 02.12.2026), Rekord fuehrt in die Partner-Session
  const rk = (x?: Rekord) => x ? { value: x.value, started_at: x.started_at, ziel: x.session_uuid ? `/federation/session/${x.session_uuid}` : null } : undefined;
  const rekorde = { distance: rk(r.distance), duration: rk(r.duration), speed: rk(r.speed), glide: rk(r.glide), runs: rk(r.runs) };
  const mitRekorden = Object.values(r).some(Boolean) || !!(d.summen && Object.keys(d.summen).length);
  const zeile = (label: string, wert: React.ReactNode) => wert ? <p className="text-sm"><span className="text-slate-400">{label}: </span>{wert}</p> : null;
  return (
    <div className="space-y-4">
      <Card className="flex items-center gap-4 p-4">
        <Avatar name={d.name} url={d.avatar_url} size={64} />
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-xl font-bold">
            {d.name || "?"}<Heimat h={d.heimat} /><PlattformIcon p={d.plattform} />
            <Flagge land={d.land} />
            {d.supporter?.stufe ? <SupporterBadge stufe={d.supporter.stufe} size={20} /> : null}
          </h2>
          {d.seit && <p className="text-sm text-slate-400">{t("foiler.since", { date: d.seit })}</p>}
          <PlattformZeile p={d.plattform} />
          {d.gewicht_kg ? <p className="text-sm text-slate-300">{t("friends.weight")}: {d.gewicht_kg} kg</p> : null}
          {!!d.teams?.length && (
            <p className="mt-1 flex flex-wrap gap-2 text-xs">
              {d.teams.map((tm) => <span key={tm.name} className="rounded-full bg-slate-800 px-2 py-0.5 text-slate-200">{tm.name}</span>)}
            </p>
          )}
        </div>
      </Card>
      {!d.weitergereicht && <Card className="space-y-2 p-4">
        {(!d.freundschaft || d.freundschaft === "eingehend")
          ? <EinSatz satz={ft("fed.freundFremd")}>{t("friends.terms")}{FREMD}</EinSatz>
          : <p className="text-sm text-slate-300">{ft("fed.freundFremd")}</p>}
        <div className="flex flex-wrap gap-2">
          {!d.freundschaft && darf && <button disabled={busy} onClick={() => freundTun("anfragen")}
            className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950">{t("friends.request")}</button>}
          {d.freundschaft === "angefragt" && <>
            <span className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-300">{t("friends.requested")}</span>
            <button disabled={busy} onClick={() => freundTun("beenden", t("friends.withdrawConfirm", { name: d.name || "?" }))} className="text-sm underline">{t("friends.withdraw")}</button>
          </>}
          {d.freundschaft === "eingehend" && <>
            <button disabled={busy || !darf} onClick={() => freundTun("annehmen")}
              className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950">{t("friends.accept")}</button>
            <button disabled={busy} onClick={() => freundTun("ablehnen")} className="text-sm underline" title={t("friends.declineSilent")}>{t("friends.decline")}</button>
          </>}
          {d.freundschaft === "freund" && <>
            <span className="rounded-lg bg-emerald-500/20 px-3 py-1.5 text-sm font-semibold text-emerald-700 dark:text-emerald-300">{t("friends.isFriend")}</span>
            <button disabled={busy} onClick={() => freundTun("beenden", t("friends.removeConfirm", { name: d.name || "?" }))} className="text-sm underline">{t("friends.remove")}</button>
          </>}
        </div>
        {!darf && <InteraktionHinweis />}
        {d.freundschaft === "freund" && (
          <label className="flex items-start gap-2 text-sm text-slate-300">
            <input type="checkbox" className="mt-1" checked={!!d.live} disabled={!darf && !d.live}
              onChange={(e) => liveSetzen(e.target.checked)} />
            <span className="min-w-0"><EinSatz satz={ft("fed.freundLive")}>{LIVE_DETAILS}</EinSatz></span>
          </label>
        )}
      </Card>}
      {(d.homespot || d.uhren?.length || d.foils?.length || d.kanal) && (
        <Card className="space-y-1 p-4">
          {zeile(t("foiler.homespot"), d.homespot)}
          {zeile(t("foiler.watch"), d.uhren?.join(", "))}
          {zeile(t("foiler.foil"), d.foils?.map((f) => `${f.brand} ${f.model} ${f.size}`).join(", "))}
          {d.kanal && <p className="text-sm"><a href={linkUrl(d.kanal)} target="_blank" rel="noreferrer noopener" className="underline">{d.kanal}</a></p>}
        </Card>
      )}
      {mitRekorden && (
        <div>
          <h3 className="mb-2 text-sm font-semibold text-slate-200">{t("foiler.records")}</h3>
          <RekordKacheln rekorde={rekorde} summen={d.summen} />
        </div>
      )}
      {!!d.team_abzeichen?.length && (
        <Card className="space-y-1 p-4 text-sm">
          {d.team_abzeichen.map((a, i) => <p key={i}><b>#{a.rang}</b> {a.event} · {a.team} · {a.datum}</p>)}
        </Card>
      )}
      {!!d.medien?.length && (
        <Card className="p-4">
          <h3 className="mb-2 font-semibold">{t("foiler.media")}</h3>
          <div className="flex flex-wrap gap-2">
            {d.medien.map((m, i) => m.url
              ? <Link key={i} to={m.session_uuid ? `/federation/session/${m.session_uuid}` : "#"}><img src={m.url} alt="" loading="lazy" className="h-28 rounded-lg object-cover" /></Link>
              : <a key={i} href={linkUrl(m.youtube_url)} target="_blank" rel="noreferrer noopener" className="break-all text-sm underline">{m.youtube_url}</a>)}
          </div>
        </Card>
      )}
      {!!d.spot_notizen?.length && (
        <Card className="p-4 text-sm"><h3 className="mb-1 font-semibold">{t("foiler.spotNotes")}</h3>{d.spot_notizen.join(", ")}</Card>
      )}
      {!!d.sessions.length && (
        <div>
          <div className="mb-2 flex items-center justify-between gap-3">
            <h3 className="text-sm font-semibold text-slate-200">{t("foiler.lastSessions")}</h3>
            <ListenAnsicht />
          </div>
          <div className={kompakt ? "space-y-1.5" : "space-y-3"}>
            {d.sessions.slice(0, 5).map((s) => renderCommunitySession(s, t, null))}
          </div>
        </div>
      )}
    </div>
  );
}
