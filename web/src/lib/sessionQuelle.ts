// Woher die Session-Detailseite ihre Daten hat — EINE Stelle fuer lokal, Teilen-Link und Partner-Session.
//
// Jan, 02.12.2026: „KEINE eigene Seite" fuer Sessions anderer Knoten. /sessions/:id, /s/:token und
// /federation/session/:uuid rendern dieselbe SessionDetail; was sich unterscheidet (laden, Likes, Melden, „nicht
// Pumpfoil", Vergleichs-Eintrag, Nachbarn, Spurzeiten …), steckt hier. Was eine Quelle nicht hat, liefert sie leer —
// die Seite blendet den Baustein dann aus, wie bei einer lokalen Session ohne diese Daten. So gilt jede kuenftige
// Aenderung an SessionDetail automatisch fuer alle drei.
import { api, type SessionSocial, type SessionSummary } from "./api";
import { getLastSessionsFilter } from "./lastSession";
import type { CompareRef } from "./compare";
import { fedGet, fedPost } from "../federation/fed";

export type QuellenArt = "lokal" | "teilen" | "fed";

export interface SessionQuelle {
  art: QuellenArt;
  /** Fuer Effekt-Abhaengigkeiten: aendert sich, wenn eine andere Session gemeint ist. */
  schluessel: string;
  /** Session laden; `umleiten` = diese Session liegt unter einer anderen Adresse (verknuepft, oder lokal statt Partner). */
  laden(opts?: { v3?: string | null; pumpgleit?: boolean; quelleApp?: boolean }): Promise<{ session?: SessionSummary; umleiten?: string }>;
  nachbarn(): Promise<{ older?: number; newer?: number }>;
  versuche(): Promise<Awaited<ReturnType<typeof api.sessionAttempts>>["attempts"]>;
  spurZeiten(): Promise<number[] | null>;
  /** Likes/Meldungen + Medien. `s` = die geladene Session (Teilen-Link und Partner: Medien kommen mit ihr). */
  sozial(s: SessionSummary): Promise<SessionSocial>;
  like(): Promise<{ like_count: number; liked: boolean }>;
  melden(s: SessionSummary): Promise<SessionSocial>;
  nichtPumpfoil(): Promise<unknown>;
  /** Chat-Raum der Kommentare — Partner-Sessions haben einen eigenen, netzweit synchronisierten (fed:<uuid>). */
  kommentarRaum(s: SessionSummary): string;
  /** Eintrag im Vergleichskorb fuer die ganze Session (runIdx null) oder einen Lauf. */
  vergleichRef(s: SessionSummary, runIdx: number | null): CompareRef;
}

// Antwort der Partner-Sozial-Endpunkte (federation/sozial.py) — in die lokale Form gebracht
type FedSozial = { like_count: number; liked: boolean; fake_count?: number; my_fake?: boolean;
  inappropriate_count?: number; my_inappropriate?: boolean };
const ausFed = (x: FedSozial, s: SessionSummary): SessionSocial => ({
  like_count: x.like_count ?? 0, liked: !!x.liked, fake_count: x.fake_count ?? 0, my_fake: !!x.my_fake,
  inappropriate_count: x.inappropriate_count ?? 0, my_inappropriate: !!x.my_inappropriate,
  photos: s.photos ?? [], videos: s.videos ?? [],
});
const medienNur = (s: SessionSummary): SessionSocial => ({
  photos: s.photos ?? [], videos: s.videos ?? [], liked: false, like_count: 0, fake_count: 0,
  my_fake: false, inappropriate_count: 0, my_inappropriate: false,
});

export function sessionQuelle(p: { id?: string; token?: string; uuid?: string }): SessionQuelle {
  if (p.uuid) {
    const uuid = p.uuid;
    const pfad = `/api/fed/session/${encodeURIComponent(uuid)}`;
    return {
      art: "fed", schluessel: `fed:${uuid}`,
      laden: () => fedGet<SessionSummary & { lokal_id?: number }>(`/api/fed/session-ansicht/${encodeURIComponent(uuid)}`)
        .then((s) => (s.lokal_id ? { umleiten: `/sessions/${s.lokal_id}` } : { session: s })),
      nachbarn: () => Promise.resolve({}),
      versuche: () => Promise.resolve([]),
      spurZeiten: () => Promise.resolve(null),
      // Likes liegen synchronisiert hier (sozial_netz.py, 02.12.2026) — Zahl + eigener Like, keine Live-Abfrage mehr
      sozial: (s) => fedGet<FedSozial>(`${pfad}/sozial`).then((x) => ausFed(x, s))
        .catch(() => ({ ...medienNur(s), like_count: s.like_count ?? 0 })),
      like: () => fedPost<FedSozial>(`${pfad}/like`, {}).then((x) => ({ like_count: x.like_count, liked: x.liked })),
      melden: (s) => fedPost<FedSozial>(`${pfad}/vote?art=inappropriate`, {}).then((x) => ausFed(x, s)),
      nichtPumpfoil: () => fedPost(`${pfad}/nicht-pumpfoil`, {}),
      kommentarRaum: () => `fed:${uuid}`,
      vergleichRef: (_s, runIdx) => ({ sessionId: 0, runIdx, fed: uuid }),
    };
  }
  if (p.token) {
    const token = p.token;
    return {
      art: "teilen", schluessel: `s:${token}`,
      laden: () => api.publicSession(token).then((s) => ({ session: s })),
      nachbarn: () => Promise.resolve({}),
      versuche: () => Promise.resolve([]),
      spurZeiten: () => Promise.resolve(null),
      sozial: (s) => Promise.resolve(medienNur(s)),
      like: () => Promise.reject(new Error("read-only")),
      melden: (s) => Promise.resolve(medienNur(s)),
      nichtPumpfoil: () => Promise.reject(new Error("read-only")),
      kommentarRaum: (s) => `session:${s.id}`,
      vergleichRef: (s, runIdx) => ({ sessionId: s.id, runIdx }),
    };
  }
  const id = Number(p.id);
  return {
    art: "lokal", schluessel: `id:${p.id}`,
    laden: (o) => (o?.v3 ? api.sessionV3(id, o.v3) : o?.pumpgleit ? api.sessionPumpgleit(id) : api.session(id, !!o?.quelleApp))
      // Verknuepft/zusammengefuehrt: der Server leitet die alte Adresse auf die neue Session weiter (05.11.2026)
      .then((s) => (s.id && s.id !== id ? { umleiten: `/sessions/${s.id}${window.location.search}` } : { session: s })),
    // Mit dem Filter der Liste, aus der man kam: „älter/neuer" bleibt in derselben Menge
    nachbarn: () => api.sessionNeighbors(id, getLastSessionsFilter())
      .then((n) => ({ older: n.older ?? undefined, newer: n.newer ?? undefined })),
    versuche: () => api.sessionAttempts(id).then((r) => r.attempts ?? []),
    spurZeiten: () => api.sessionTrackTimes(id).then((r) => r.t_ms ?? null),
    sozial: () => api.sessionSocial(id),
    like: () => api.toggleLike(id),
    melden: () => api.toggleVote(id, "inappropriate"),
    nichtPumpfoil: () => api.flagNotPumpfoil(id),
    kommentarRaum: () => `session:${id}`,
    vergleichRef: (s, runIdx) => ({ sessionId: s.id, runIdx }),
  };
}
