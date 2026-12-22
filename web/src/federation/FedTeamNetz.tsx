// Federation (27.11.2026): Team im Netz — Jan: „wer einem team beitritt muss akzeptieren das die fed-weite
// verteilung vom team-leader festgelegt wird und dazu muss man zustimmen, nur transparent, aber keine unnoetigen huerden".
//  * FedTeamNetzKlein: Satz im Beitritts-Dialog (immer, wie der Satz zu oeffentlichen Bestenlisten) + Zustimmung beim Klick.
//  * FedTeamNetzHinweis: Teamseite fuer Mitglieder — Team im Netz, man selbst dabei; wer vor der Regel beigetreten ist,
//    bestaetigt einmal (ohne Bestaetigung steht er drueben nicht in der Liste).
//  * FedTeamsNetzListe / FedTeamNetzSeite: Teams anderer Knoten in der Teamliste und als eigene Seite.
// Server: federation/api.py (/api/fed/team/{slug}/netz, /teams-netz, /team-netz/{id}), stufe1.teams_stand, teams_netz.py.
//  * FedTeamNetzBeitritt (27.11.2026): Teams anderer Knoten beitreten (/team-netz/{id}/beitritt, teams_beitritt.py).
import EinSatz from "./EinSatz";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Avatar, Card, Spinner } from "../components/ui";
import { TeamHerkunft } from "../components/TeamHerkunft";
import TeamWappen from "../components/TeamWappen";
import { fedGet, fedPost, useFedEvents } from "./fed";
import { PlattformIcon, PlattformZeile, type PlattformKennung } from "./Plattform";
import { useFt } from "./i18n";

type Stand = { im_netz: boolean; mitglied: boolean; zugestimmt: boolean; netzweit?: boolean };
const pfad = (slug: string) => `/api/fed/team/${encodeURIComponent(slug)}/netz`;

function useStand(slug?: string) {
  const [s, setS] = useState<Stand | null>(null);
  useEffect(() => { if (slug) fedGet<Stand>(pfad(slug)).then(setS).catch(() => setS(null)); }, [slug]);
  return [s, setS] as const;
}

/** Beim Klick auf Beitreten/Anfragen: Zustimmung festhalten (Register). Fehler stoppen den Beitritt nicht. */
export function fedTeamNetzZustimmen(slug: string | undefined, netz: boolean): void {
  if (slug && netz) fedPost(pfad(slug), {}, "PUT").catch(() => {});
}

/** Satz im Beitritts-Dialog. Ohne Federation (404) nichts. */
export function FedTeamNetzKlein({ slug }: { slug?: string }) {
  const ft = useFt();
  const [s] = useStand(slug);
  const netz = useFedEvents();
  if (!s || s.netzweit || !netz) return null;           // 28.11.2026: mit „netzweit" kein Satz (Jan: nie wieder ein Dialog)
  const jetzt = s.im_netz ? ft("teamNetz.currentlyYes") : ft("teamNetz.currentlyNo");
  return <div className="mb-4"><EinSatz klein satz={ft("teamNetz.byJoiningYouAppearIn")}>
    {ft("consent.teamNetz", { jetzt })}</EinSatz></div>;
}

/** Teamseite (Mitglieder): Hinweis bzw. einmalige Bestaetigung fuer Mitglieder von vor der Regel. */
export function FedTeamNetzHinweis({ slug }: { slug?: string }) {
  const ft = useFt();
  const [s, setS] = useStand(slug);
  const netz = useFedEvents();
  if (!s || !s.im_netz || !s.mitglied || !netz) return null;
  if (s.zugestimmt) return (
    <p className="mb-3 text-xs text-slate-400">{ft("teamNetz.thisTeamIsShownIn")}</p>
  );
  return (
    <div className="mb-3 flex flex-wrap items-start gap-2">
      <div className="min-w-0 flex-1"><EinSatz klein satz={ft("teamNetz.thisTeamIsShownIn2")}>
        {ft("consent.teamNetz", { jetzt: ft("teamNetz.currentlyYes") })}</EinSatz></div>
      <button className="text-xs underline" onClick={() => slug && fedPost<Stand>(pfad(slug), {}, "PUT").then(setS).catch(() => {})}>
        {ft("teamNetz.confirm")}</button>
    </div>
  );
}

type NetzTeam = { id: number; name: string; logo_url: string | null; farbe: string | null; land: string | null;
  mitglieder_anzahl: number; plattform?: PlattformKennung | null };

/** Teamliste: Teams anderer Knoten (nur wenn es welche gibt). */
export function FedTeamsNetzListe({ q = "" }: { q?: string }) {
  const ft = useFt();
  const [rows, setRows] = useState<NetzTeam[] | null>(null);
  useEffect(() => { fedGet<NetzTeam[]>("/api/fed/teams-netz").then(setRows).catch(() => setRows(null)); }, []);
  const treffer = (rows ?? []).filter((t) => !q || t.name.toLowerCase().includes(q.toLowerCase()));
  if (!treffer.length) return null;
  return (
    <div className="mt-6">
      <h3 className="mb-2 font-semibold text-slate-100">{ft("teamNetz.teamsOnOtherServersIn")}</h3>
      <div className="grid gap-2 sm:grid-cols-2">
        {treffer.map((t) => (
          <Link key={t.id} to={`/federation/team/${t.id}`}
            className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3 hover:border-slate-600">
            <TeamWappen name={t.name} logo={t.logo_url} farbe={t.farbe} size={40} />
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-2 truncate font-semibold text-slate-100">{t.name}<TeamHerkunft land={t.land} kuerzel={false} /><PlattformIcon p={t.plattform} /></p>
              <p className="text-xs text-slate-400">{t.mitglieder_anzahl} {ft("teamNetz.members")}</p>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}

type Ich = { beitritt: "offen" | "anfrage" | "zu"; mitglied: boolean; angefragt: boolean; stufe2?: boolean; netzweit?: boolean };
type Seite = { id: number; name: string; logo_url: string | null; farbe: string | null; land: string | null; beschreibung: string;
  plattform?: PlattformKennung | null; ich?: Ich;
  mitglieder: { name: string; avatar_url: string | null; fid: number | null; uid?: number | null; rolle: string; seit: string | null }[] };

/** Beitreten / Anfragen / Austreten bei einem Team eines anderen Knotens (teams_beitritt.py). Der Klick haelt die
 *  Zustimmung fest — derselbe Text wie beim Beitritt im eigenen Knoten. */
function FedTeamNetzBeitritt({ fid, ich, onNeu }: { fid: number; ich: Ich; onNeu: (i: Ich) => void }) {
  const ft = useFt();
  const [laeuft, setLaeuft] = useState(false);
  const setzen = (an: boolean) => {
    setLaeuft(true);
    fedPost<Ich>(`/api/fed/team-netz/${fid}/beitritt`, { an }, "PUT").then((i) => { onNeu(i); })
      .catch(() => {}).finally(() => setLaeuft(false));
  };
  if (ich.mitglied || ich.angefragt) return (
    <div className="flex flex-wrap items-center gap-3 text-sm text-slate-300">
      <span>{ich.mitglied ? (ft("teamNetz.youAreAMember"))
        : (ft("teamNetz.requestSentTheTeamLeaders"))}</span>
      <button className="underline" disabled={laeuft} onClick={() => setzen(false)}>
        {ich.mitglied ? (ft("teamNetz.leave")) : (ft("teamNetz.withdrawRequest"))}</button>
    </div>
  );
  if (ich.stufe2 === false) return <p className="text-sm text-slate-400">{ft("teamNetz.youCanOnlyJoinIf")}</p>;
  if (ich.beitritt === "zu") return <p className="text-sm text-slate-400">{ft("teamNetz.thisTeamIsNotAccepting")}</p>;
  const knopf = ich.beitritt === "offen" ? (ft("teamNetz.join")) : (ft("teamNetz.requestToJoin"));
  // 28.11.2026 (Jan): ein Klick. Mit „netzweit" ohne Satz; sonst EIN Satz (Beitritt + netzweit gehoeren zusammen),
  // Einzelheiten aufklappbar
  return (
    <div className="space-y-2">
      {!ich.netzweit && <EinSatz satz={ft("teamNetz.byJoiningYouAlsoAppear")}>
        {ft("consent.teamNetz", { jetzt: ft("teamNetz.currentlyYes") })}</EinSatz>}
      <button className="team-knopf rounded-xl px-3 py-1.5 text-sm font-semibold" disabled={laeuft} onClick={() => setzen(true)}>{knopf}</button>
    </div>
  );
}

/** /federation/team/:fid — Teamseite eines Teams auf einem anderen Knoten (nur lesen). */
export default function FedTeamNetzSeite() {
  const ft = useFt();
  const { fid } = useParams();
  const [d, setD] = useState<Seite | null>(null);
  const [fehler, setFehler] = useState(false);
  useEffect(() => { fedGet<Seite>(`/api/fed/team-netz/${encodeURIComponent(fid || "")}`).then(setD).catch(() => setFehler(true)); }, [fid]);
  if (fehler) return <Card className="p-6"><p className="font-semibold text-slate-300">{ft("teamNetz.teamNotFound")}</p></Card>;
  if (!d) return <Spinner />;
  const rolle = (r: string) => r === "leiter" ? (ft("teamNetz.leader")) : r === "moderator" ? (ft("teamNetz.moderator")) : "";
  return (
    <div className="space-y-4">
      <Card className="flex items-center gap-4 p-4">
        <TeamWappen name={d.name} logo={d.logo_url} farbe={d.farbe} size={64} />
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-xl font-bold text-slate-100">{d.name}<TeamHerkunft land={d.land} gross kuerzel={false} /><PlattformIcon p={d.plattform} /></h2>
          <p className="text-sm text-slate-400">{d.mitglieder.length} {ft("teamNetz.members")} · {ft("teamNetz.teamOnAnotherServerIn")}</p>
          <PlattformZeile p={d.plattform} />
        </div>
      </Card>
      {d.ich && <Card className="p-4"><FedTeamNetzBeitritt fid={d.id} ich={d.ich} onNeu={(ich) => setD({ ...d, ich })} /></Card>}
      {d.beschreibung && <Card className="whitespace-pre-line p-4 text-sm text-slate-300">{d.beschreibung}</Card>}
      <Card className="p-4">
        <h3 className="mb-2 font-semibold text-slate-100">{ft("teamNetz.members2")}</h3>
        <ul className="grid gap-2 sm:grid-cols-2">
          {d.mitglieder.map((m, i) => {
            const inner = <><Avatar name={m.name} url={m.avatar_url} size={32} /><span className="truncate">{m.name}</span>
              {rolle(m.rolle) && <span className="text-xs text-slate-400">{rolle(m.rolle)}</span>}</>;
            const ziel = m.uid ? `/foiler/${m.uid}` : m.fid ? `/federation/foiler/${m.fid}` : null;
            return <li key={i}>{ziel
              ? <Link to={ziel} className="flex items-center gap-2 hover:underline">{inner}</Link>
              : <span className="flex items-center gap-2">{inner}</span>}</li>;
          })}
        </ul>
      </Card>
    </div>
  );
}
