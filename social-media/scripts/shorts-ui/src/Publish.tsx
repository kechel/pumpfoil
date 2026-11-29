import { useCallback, useEffect, useRef, useState } from "react";
import { api, ExportItem, fmtDur } from "./api";
import { Icon } from "./icons";

// Upload-Tab: fertige Renders je Plattform sichten und koordiniert hochladen.
// YouTube: als geplantes Video (privat + publishAt). Instagram/TikTok folgen,
// sobald die jeweiligen Developer-Apps eingerichtet sind.


interface UpInfo {
  status?: string;
  video_id?: string;
  publish_id?: string;
  publish_at?: string;
  uploaded_at?: number;
  languages?: number;
  privacy?: string;
}
type UpState = Record<string, Record<string, UpInfo>>;

const PF_LABEL: Record<string, string> = { youtube: "YouTube", instagram: "Instagram", tiktok: "TikTok" };

interface UpProg { active: boolean; label: string; sent: number; total: number }

const mb = (n: number) => (n / 1048576).toFixed(1).replace(".", ",");

function ProgBar({ p }: { p: UpProg | null }) {
  if (!p?.active || !p.total) return null;
  return (
    <div className="prog" style={{ display: "block" }}>
      <div className="track">
        <div className="fill" style={{ width: `${((p.sent / p.total) * 100).toFixed(0)}%` }} />
      </div>
      <div className="txt">
        {PF_LABEL[p.label] ?? p.label}: {mb(p.sent)} / {mb(p.total)} MB
      </div>
    </div>
  );
}

// Reichweite & Lücken: was lief auf YouTube gut und fehlt noch auf FB/IG?
interface CovVideo {
  n: number;
  title: string;
  video_id: string;
  views: number;
  likes: number;
  fb: boolean;
  ig: boolean;
  fb_views: number | null;
  ig_views: number | null;
  tt: boolean;
  tt_views: number | null;
  ig_likes: number | null;
}
interface Coverage {
  videos: CovVideo[];
  median: number;
  note?: string;
  counts: {
    total: number; fb: number; ig: number;
    yt_views_total: number; fb_views_total: number; fb_views_median: number;
    ig_views_total: number; ig_views_median: number;
    tt: number; tt_views_total: number; tt_views_median: number;
  };
  error?: string;
}
const de = (n: number) => n.toLocaleString("de-DE");

// Einen Kalendertag weiter, OHNE die Uhrzeit zu verschieben. Schlicht 24 h
// draufzurechnen ist falsch: ueber die Zeitumstellung hinweg wird aus 05:00
// dann 04:00 (Jan, 18.10.2026 — die Termine nach dem 25.10. lagen eine
// Stunde zu frueh, und jeder Folgetermin erbte den Versatz).
const plusTag = (t: number, tage = 1) => {
  const d = new Date(t);
  d.setDate(d.getDate() + tage);
  return d.getTime();
};
const vidNum = (name: string) => {
  const m = name.match(/^(\d{1,3})-/);
  return m ? +m[1] : 1e9;
};
// Date -> Wert für <input type="datetime-local"> (lokale Zeit, nicht UTC)
const toLocalInput = (d: Date) =>
  new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

/** Noch nicht auf YouTube geplante Exporte bekommen der Reihe nach je einen
 *  Termin 24 h nach dem letzten bereits geplanten Upload.
 *
 *  Die Reihenfolge ist NICHT einfach die Dateinummer: zuerst kommt, was neuer
 *  ist als alles Bekannte — das sind die naechsten Uploads. Der aeltere Rest
 *  haengt sich hinten an. Sonst schiebt jeder Altbestand, der nie hochgeladen
 *  wird (die beiden 000-Promos, doppelte Dateien), das frische Video um einen
 *  weiteren Tag nach hinten (Jan, 09.09.: 174 landete auf dem 16.01.2027). */
function nextSlots(exports: ExportItem[], up: UpState, aufYt: Set<number>): Record<string, string> {
  const geplantAt = Object.values(up)
    .map((p) => p.youtube?.publish_at)
    .filter((s): s is string => !!s)
    .map((s) => new Date(s).getTime())
    .filter((t) => !isNaN(t));
  let base: number;
  if (geplantAt.length) {
    base = Math.max(...geplantAt);
  } else {
    const d = new Date();          // nichts geplant -> heute 05:00 als Startraster
    d.setHours(5, 0, 0, 0);
    base = d.getTime();
  }
  // Hoechste Nummer, die schon auf dem Kanal liegt oder terminiert ist.
  const geplantNr = Object.entries(up)
    .filter(([, p]) => p.youtube?.publish_at || p.youtube?.video_id)
    .map(([name]) => vidNum(name))
    .filter((n) => n < 1e9);
  const hoechste = Math.max(0, ...aufYt, ...geplantNr);
  // „offen" = weder per Tool hochgeladen noch schon von Hand auf dem Kanal
  const offen = exports
    .filter((e) => !up[e.name]?.youtube?.video_id && !aufYt.has(vidNum(e.name)));
  const nachNr = (a: ExportItem, b: ExportItem) => vidNum(a.name) - vidNum(b.name);
  const reihe = [
    ...offen.filter((e) => vidNum(e.name) > hoechste).sort(nachNr),
    ...offen.filter((e) => vidNum(e.name) <= hoechste).sort(nachNr),
  ];
  const out: Record<string, string> = {};
  reihe.forEach((e, i) => {
    let t = plusTag(base, i + 1);
    while (t < Date.now() + 10 * 60000) t = plusTag(t);   // nie in der Vergangenheit
    out[e.name] = toLocalInput(new Date(t));
  });
  return out;
}

function CoveragePanel() {
  const [cov, setCov] = useState<Coverage | null>(null);
  const [open, setOpen] = useState(false);
  const [onlyGaps, setOnlyGaps] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (refresh = false) => {
    setBusy(true);
    try {
      setCov(await (await fetch(`/api/coverage${refresh ? "?refresh=1" : ""}`)).json());
    } catch (e) {
      setCov({
        videos: [], median: 0, error: String(e),
        counts: {
          total: 0, fb: 0, ig: 0, yt_views_total: 0,
          fb_views_total: 0, fb_views_median: 0, ig_views_total: 0, ig_views_median: 0,
          tt: 0, tt_views_total: 0, tt_views_median: 0,
        },
      });
    }
    setBusy(false);
  }, []);

  useEffect(() => {
    if (open && !cov) void load();
  }, [open, cov, load]);

  const rows = (cov?.videos ?? []).filter((v) => (onlyGaps ? !v.fb : true));
  const c = cov?.counts;
  return (
    <div className="exp" style={{ borderColor: "#3b82f688", display: "block" }}>
      <div className="body">
        <div className="genrow" style={{ marginBottom: open ? 8 : 0 }}>
          <button className="btn" onClick={() => setOpen((o) => !o)}>
            📊 Reichweite &amp; Lücken {open ? "▲" : "▼"}
          </button>
          {open && (
            <>
              <label style={{ fontSize: 12 }}>
                <input type="checkbox" checked={onlyGaps} onChange={(e) => setOnlyGaps(e.target.checked)} />{" "}
                nur was auf Facebook fehlt
              </label>
              <button className="btn" disabled={busy} onClick={() => void load(true)}>
                {busy ? <span className="spin" /> : "neu laden"}
              </button>
              {c && (
                <span style={{ fontSize: 12, opacity: 0.75 }}>
                  {c.total} Videos · Views gesamt: YT {de(c.yt_views_total)} · FB {de(c.fb_views_total)} (
                  {c.fb} Videos){c.ig_views_total ? ` · IG ${de(c.ig_views_total)} (${c.ig})` : ""}
                  {c.tt_views_total ? ` · TT ${de(c.tt_views_total)} (${c.tt})` : ""} · Median YT{" "}
                  {de(cov!.median)} / FB {de(c.fb_views_median)}
                  {c.ig_views_median ? ` / IG ${de(c.ig_views_median)}` : ""}
                </span>
              )}
            </>
          )}
        </div>
        {open && cov?.error && <div className="log">{cov.error}</div>}
        {open && cov?.note && <div style={{ fontSize: 11, opacity: 0.6, marginBottom: 6 }}>ℹ️ {cov.note}</div>}
        {open && !cov && <div style={{ fontSize: 12, opacity: 0.6 }}>lade Zahlen von YouTube und Meta …</div>}
        {open && cov && (
          <table className="cov">
            <thead>
              <tr>
                <th title="YouTube-Aufrufe">YT</th>
                <th title="Likes auf YouTube">♥</th>
                <th title="Facebook-Aufrufe (— = dort nicht gepostet)">FB</th>
                <th title="Facebook im Verhältnis zu YouTube">FB/YT</th>
                <th title="Instagram-Aufrufe (— = dort nicht gepostet)">IG</th>
                <th title="TikTok-Aufrufe (— = dort nicht gepostet)">TT</th>
                <th>Titel</th>
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, 40).map((v) => (
                <tr key={v.n} className={v.views >= cov.median * 2 ? "top" : ""}>
                  <td>{de(v.views)}</td>
                  <td>{v.likes}</td>
                  <td>{v.fb_views ? de(v.fb_views) : v.fb ? "✅" : "—"}</td>
                  <td>{v.fb_views && v.views ? `${(v.fb_views / v.views).toFixed(1)}×` : ""}</td>
                  <td title={v.ig_likes != null ? `${v.ig_likes} Likes` : ""}>
                    {v.ig_views ? de(v.ig_views) : v.ig ? "✅" : "—"}
                  </td>
                  <td>{v.tt_views ? de(v.tt_views) : v.tt ? "✅" : "—"}</td>
                  <td>
                    <a href={`https://youtu.be/${v.video_id}`} target="_blank" rel="noreferrer">
                      {v.title}
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

// Verbindungs-Banner für Plattformen mit HTTPS-Redirect (TikTok, Instagram):
// Login öffnet sich im Browser, der Code kommt über pumpfoil.org zurück.
function ConnectBanner({ name, slug, hint, status, refresh }: {
  name: string;
  slug: string;
  hint: string;
  status: { configured: boolean; authorized: boolean };
  refresh: () => void;
}) {
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  if (status.authorized) return null;
  return (
    <div className="exp" style={{ borderColor: "#f59e0b88" }}>
      <div className="body">
        <div className="title">{name}-Verbindung</div>
        {!status.configured ? (
          <div className="meta" style={{ fontSize: 12 }}>{hint}</div>
        ) : (
          <>
            <div className="meta" style={{ fontSize: 12 }}>
              1. „Verbinden" öffnet den {name}-Login. 2. Nach dem Bestätigen landest du auf pumpfoil.org — die
              komplette Adresse aus der Browserzeile (oder nur den Code) hier einfügen.
            </div>
            <div className="genrow">
              <button className="btn primary" onClick={() => void api.post(`/api/${slug}/login`, {})}>
                Mit {name} verbinden
              </button>
              <input
                value={code}
                spellCheck={false}
                placeholder="Redirect-URL oder Code hier einfügen"
                onChange={(e) => setCode(e.target.value)}
              />
              <button
                className="btn"
                disabled={!code.trim()}
                onClick={async () => {
                  const r = await api.post<{ ok?: boolean; error?: string }>(`/api/${slug}/code`, { code });
                  setMsg(r.error ? `❌ ${r.error}` : "✅ verbunden");
                  if (!r.error) refresh();
                }}
              >
                Code einlösen
              </button>
            </div>
            {msg && <div style={{ fontSize: 12 }}>{msg}</div>}
          </>
        )}
      </div>
    </div>
  );
}

function PublishCard({ exp, up, ytReady, ttReady, refresh, slot }: {
  exp: ExportItem;
  up: Record<string, UpInfo> | undefined;
  ytReady: boolean;
  ttReady: boolean;
  refresh: () => void;
  slot?: string;
}) {
  const [when, setWhen] = useState(slot ?? "");
  const selbstGesetzt = useRef(false);
  // Vorschlag übernehmen, solange nichts von Hand geändert wurde
  useEffect(() => {
    if (slot && !selbstGesetzt.current) setWhen(slot);
  }, [slot]);
  const [busy, setBusy] = useState(false);
  const [ttBusy, setTtBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [prog, setProg] = useState<UpProg | null>(null);
  const yt = up?.youtube;
  const tt = up?.tiktok;

  const pollProgress = useCallback(() => {
    return window.setInterval(async () => {
      try {
        const p = (await (await fetch("/api/upload/progress")).json()) as UpProg;
        setProg(p.active ? p : null);
      } catch {
        /* ignore */
      }
    }, 400);
  }, []);

  const uploadTt = useCallback(async () => {
    if (!confirm(`"${exp.name}" (TikTok-Variante) als Entwurf in deine TikTok-Inbox laden?`)) return;
    setTtBusy(true);
    setMsg("");
    const iv = pollProgress();
    try {
      const r = await api.post<{ ok?: boolean; error?: string }>("/api/upload/tiktok", { name: exp.name });
      setMsg(r.error ? `❌ ${r.error}` : "✅ in deiner TikTok-Inbox — in der App finalisieren");
      if (!r.error) refresh();
    } catch (e) {
      setMsg(`❌ ${e}`);
    }
    window.clearInterval(iv);
    setProg(null);
    setTtBusy(false);
  }, [exp.name, refresh, pollProgress]);

  // Wird das Video auf YouTube geloescht, bleibt seine video_id hier stehen —
  // dann zeigt die Karte "YT geplant" und der Upload-Knopf ist weg, obwohl es
  // nichts mehr gibt (Jan, 29.11.2026). Das raeumt NUR den Eintrag im Studio
  // weg; auf YouTube wird nichts angefasst. Die Captions der anderen
  // Plattformen bleiben stehen, der Server loescht nur den youtube-Schluessel.
  const ytVergessen = useCallback(async () => {
    if (!confirm(`YouTube-Eintrag fuer "${exp.name}" im Studio zuruecksetzen?\n\n`
                 + "Das Video auf YouTube wird dabei NICHT geloescht — nur der Vermerk hier, "
                 + "damit der Upload-Knopf wieder erscheint.")) return;
    try {
      await api.post("/api/upload/manual",
                     { name: exp.name, platform: "youtube", status: "" });
      refresh();
    } catch (e) {
      setMsg(String(e));
    }
  }, [exp.name, refresh]);

  const uploadYt = useCallback(async () => {
    if (!when) {
      setMsg("Bitte erst den Veröffentlichungszeitpunkt setzen.");
      return;
    }
    const local = new Date(when);
    if (local.getTime() < Date.now() + 5 * 60_000) {
      setMsg("Zeitpunkt liegt in der Vergangenheit (oder < 5 min) — bitte anpassen.");
      return;
    }
    if (!confirm(`"${exp.name}" zu YouTube hochladen?\nGeplante Veröffentlichung: ${local.toLocaleString("de-DE")}`)) return;
    setBusy(true);
    setMsg("");
    const iv = pollProgress();
    try {
      const r = await api.post<UpInfo & { ok?: boolean; error?: string }>(
        "/api/upload/youtube",
        { name: exp.name, publish_at: local.toISOString() },
      );
      if (r.error) setMsg(`❌ ${r.error}`);
      else {
        setMsg(`✅ hochgeladen — ${r.languages} Sprachen, Status: ${r.privacy}`);
        refresh();
      }
    } catch (e) {
      setMsg(`❌ ${e}`);
    }
    window.clearInterval(iv);
    setProg(null);
    setBusy(false);
  }, [when, exp.name, refresh, pollProgress]);

  return (
    <div className="exp">
      <div className="body">
        <div className="title">{exp.name.replace(/\.mp4$/, "")}</div>
        <div className="meta">
          {new Date(exp.mtime * 1000).toLocaleString("de-DE")}
          {exp.duration ? ` · ${fmtDur(exp.duration)}` : ""}
        </div>
        <div className="pubvids">
          {(["youtube", "instagram", "tiktok", "rednote"] as const).map((pf) =>
            exp.platforms.includes(pf) ? (
              <figure key={pf}>
                <video
                  controls
                  preload="none"
                  poster={`/thumb/${encodeURIComponent(exp.files?.[pf] ?? exp.name)}?t=1&base=out:${pf}`}
                  src={`/media/out/${pf}/${encodeURIComponent(exp.files?.[pf] ?? exp.name)}`}
                />
                <figcaption title={exp.files?.[pf] ?? ""}>
                  {PF_LABEL[pf]}
                  {exp.sizes?.[pf] ? ` · ${(exp.sizes[pf] / 1048576).toFixed(1).replace(".", ",")} MB` : ""}
                  {(() => {
                    const m = (exp.files?.[pf] ?? "").match(/-pixabay-(\d+)/);
                    return m ? ` · pixabay ${m[1]}` : "";
                  })()}
                </figcaption>
              </figure>
            ) : null,
          )}
        </div>
        <div className="genrow" style={{ alignItems: "center" }}>
          <label style={{ fontSize: 12, whiteSpace: "nowrap" }}>
            Veröffentlichen am{" "}
            <input
              type="datetime-local"
              value={when}
              onChange={(e) => {
                selbstGesetzt.current = true;
                setWhen(e.target.value);
              }}
            />
          </label>
          {yt?.video_id ? (
            <>
            <a
              className="btn"
              href={`https://studio.youtube.com/video/${yt.video_id}/edit`}
              target="_blank"
              rel="noreferrer"
            >
              ✅ YT geplant
              {yt.publish_at ? ` (${new Date(yt.publish_at).toLocaleString("de-DE")})` : ""} — im Studio öffnen
            </a>
            <button
              className="btn"
              title="Vermerk im Studio zurücksetzen (z. B. wenn das Video auf YouTube gelöscht wurde) — das Video selbst bleibt unberührt"
              onClick={() => void ytVergessen()}
            >
              <Icon name="trash" size={13} />
            </button>
            </>
          ) : (
            <button
              className="btn primary"
              disabled={!ytReady || busy || !when}
              title={ytReady ? "Upload als geplantes Video (privat bis zum Termin)" : "Erst im Texte-Tab mit YouTube verbinden"}
              onClick={() => void uploadYt()}
            >
              {busy ? <span className="spin" /> : <><Icon name="upload" size={13} /> → YouTube (geplant)</>}
            </button>
          )}
          <button className="btn" disabled title="Kommt als Nächstes — braucht eine Meta-Developer-App (Business-Konto). Cross-Post zu Facebook dann automatisch.">
            → Instagram
          </button>
          {tt?.publish_id ? (
            <span className="btn" style={{ cursor: "default" }}>
              ✅ TT-Entwurf in der Inbox
              {tt.uploaded_at ? ` (${new Date(tt.uploaded_at * 1000).toLocaleString("de-DE")})` : ""}
            </span>
          ) : (
            <button
              className="btn"
              disabled={!ttReady || ttBusy || !exp.platforms.includes("tiktok")}
              title={ttReady ? "Als Entwurf in deine TikTok-Inbox (Feinschliff + Posten in der App)" : "Erst oben mit TikTok verbinden"}
              onClick={() => void uploadTt()}
            >
              {ttBusy ? <span className="spin" /> : "→ TikTok (Entwurf)"}
            </button>
          )}
        </div>
        <ProgBar p={prog} />
        {msg && <div style={{ fontSize: 12 }}>{msg}</div>}
      </div>
    </div>
  );
}

export default function Publish() {
  const [exports, setExports] = useState<ExportItem[] | null>(null);
  const [up, setUp] = useState<UpState>({});
  const [ytReady, setYtReady] = useState(false);
  const [tt, setTt] = useState({ configured: false, authorized: false });
  const [ytNums, setYtNums] = useState<Set<number>>(new Set());
  // Leer heisst nicht "nichts veroeffentlicht" — es kann auch heissen, dass die
  // Abfrage nicht durchkam (Kontingent, kein Netz). Dann darf hier kein Termin
  // vorgeschlagen werden: die Kette haengt sonst hinter 118 laengst
  // veroeffentlichten Exporten (Jan, 09.09.: "da steht jetzt 16.01.2027").
  const [ytNumsFehler, setYtNumsFehler] = useState("");
  const [meta, setMeta] = useState({ configured: false, authorized: false });
  // Knoten merken (nie auf null zurücksetzen — beim Unmount brauchen wir ihn noch)
  const rootRef = useRef<HTMLDivElement | null>(null);
  const setRoot = useCallback((el: HTMLDivElement | null) => {
    if (el) rootRef.current = el;
  }, []);

  // Tab verlassen → laufende Vorschauen stoppen (sonst spielen sie
  // aus dem DOM entfernt unsichtbar weiter)
  useEffect(
    () => () => {
      rootRef.current?.querySelectorAll("video").forEach((v) => {
        v.pause();
        v.removeAttribute("src");
        v.load();
      });
    },
    [],
  );

  const refresh = useCallback(() => {
    void fetch("/api/exports").then(async (r) => setExports((await r.json()).exports));
    void fetch("/api/uploads").then(async (r) => setUp((await r.json()).state ?? {}));
    void fetch("/api/yt/status").then(async (r) => setYtReady((await r.json()).authorized));
    void fetch("/api/tiktok/status").then(async (r) => setTt(await r.json()));
    void fetch("/api/meta/status").then(async (r) => setMeta(await r.json()));
    void fetch("/api/yt/numbers")
      .then(async (r) => {
        const d = (await r.json()) as { numbers?: number[]; error?: string; stale?: boolean };
        setYtNums(new Set<number>(d.numbers ?? []));
        setYtNumsFehler(
          d.error && !d.numbers?.length
            ? "Die Liste der schon veröffentlichten Videos kam nicht durch — deshalb schlägt "
              + "das Tab gerade keine Termine vor. " + d.error.slice(0, 200)
            : d.stale
              ? "Kanal gerade nicht erreichbar — Termine stehen auf dem zuletzt bekannten Stand."
              : "",
        );
      })
      .catch((e: unknown) => setYtNumsFehler(String(e)));
  }, []);

  useEffect(() => refresh(), [refresh]);

  const kanalBekannt = ytNums.size > 0 || !ytNumsFehler;
  const slots = exports && kanalBekannt ? nextSlots(exports, up, ytNums) : {};

  if (!exports) return <div className="uploads">lade …</div>;
  return (
    <div className="uploads" ref={setRoot}>
      <h1>Upload ({exports.length})</h1>
      {ytNumsFehler && <div className="log">{ytNumsFehler}</div>}
      <CoveragePanel />
      <ConnectBanner
        name="TikTok"
        slug="tiktok"
        hint="Client-Datei fehlt: social-media/.tiktok-client.json mit client_key + client_secret anlegen."
        status={tt}
        refresh={refresh}
      />
      <ConnectBanner
        name="Instagram"
        slug="meta"
        hint="Client-Datei fehlt: social-media/.meta-client.json mit ig_app_id + ig_app_secret anlegen."
        status={meta}
        refresh={refresh}
      />
      {exports.length === 0 && <div style={{ opacity: 0.6 }}>Noch keine Renders in shorts-mit-musik/.</div>}
      {exports.map((e) => (
        <PublishCard
          key={e.name}
          exp={e}
          up={up[e.name]}
          ytReady={ytReady}
          ttReady={tt.authorized}
          refresh={refresh}
          slot={slots[e.name]}
        />
      ))}
    </div>
  );
}
