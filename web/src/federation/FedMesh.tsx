// Federation: Mesh-Diagramm (Admin › Federation › Uebersicht ganz oben, seit 03.12.2026; vorher Partner › Mesh, Jan 11.11.2026).
// Alle bekannten Knoten im Kreis, die eigene Instanz hervorgehoben. Kanten: eigene Verbindungen (mit Stufe in beide
// Richtungen, soweit bekannt) und die, die Partner ueber /fed/v1/netz melden. Ueber Zwischenknoten laeuft nur das Relay
// (relay2.py: Stufe 1 mit netzweitem Ja; details_netz.py: Stufe 2 mit eigenem Ja, nur ueber Stufe-2-Verbindungen).
import { useEffect, useState } from "react";
import { Card, Spinner } from "../components/ui";
import { fedGet } from "./fed";
import { useFedDe } from "./transparenz";
import { Dialog } from "./FedPartnerBearbeiten";
import { useFt, type FedKey, type FtFunc } from "./i18n";

type Knoten = { instanz: string; ich: boolean; status: "ok" | "fehler" | "aus" | "fremd" | "absage" | "gesperrt" | "relay"; fehler?: string | null; icon?: string;
  // Schaufenster (01.12.2026): aus der Plattform-Kennung (plattform.py), Bilder als lokale Kopie
  plattform?: { bezeichnung?: string; url?: string; werbung?: string; werbung_breit?: string; werbung_alt?: string } | null;
  // Land (Review C17, 02.12.2026): aus dem Betreiber-Manifest bzw. der signierten Serverliste
  land?: Land };
type Land = { hosting_land?: string | null; rechtsraum?: string | null; eu: boolean };
type Kante = { a: string; b: string; eigen: boolean; aktiv: boolean; stufe: Record<string, number | null>; stufe5: boolean };
type Wert = { anfragen: number; bytes: number; eintraege: number };
// Durchsatz je direkter Verbindung (19.11.2026): {partner: {fenster_min: {raus|rein: Wert je Minute}}} — nur, was DIESER
// Knoten selbst misst: raus = Partner holt bei uns ab, rein = wir holen bei ihm ab.
type Netz = { knoten: Knoten[]; kanten: Kante[]; ich?: string; drittland?: (Land & { instanz: string })[]; durchsatz?: Record<string, Record<string, { raus?: Wert; rein?: Wert }>>; fenster?: number[] };
const FENSTER_TEXT: Record<string, string> = { "5": "5 min", "15": "15 min", "60": "1 h", "1440": "24 h" };
const zahl = (x: number) => (x >= 100 ? Math.round(x).toString() : x >= 10 ? x.toFixed(0) : x >= 1 ? x.toFixed(1) : x > 0 ? x.toFixed(2) : "0");
const kb = (b: number) => (b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${(b / 1e3).toFixed(b >= 1e4 ? 0 : 1)} KB`);

const RING: Record<Knoten["status"], string> = { ok: "#10b981", fehler: "#ef4444", aus: "#64748b", fremd: "#94a3b8", absage: "#8b5cf6", gesperrt: "#b91c1c", relay: "#cbd5e1" };
// Status-Texte: Federation-Woerterbuch (mesh.status.*), alle App-Sprachen; die Legende unten (nur Admin) bleibt de/en.
const STATUS_KEY: Record<Knoten["status"], FedKey> = { ok: "mesh.status.ok", fehler: "mesh.status.fehler", aus: "mesh.status.aus",
  fremd: "mesh.status.fremd", absage: "mesh.status.absage", gesperrt: "mesh.status.gesperrt", relay: "mesh.status.relay" };

/** „Server in US, außerhalb der EU" (Review C17); Rechtsraum dazu, wenn er vom Hosting-Land abweicht. */
function landText(l: Land, ft: FtFunc): string {
  const h = l.hosting_land || "?";
  const r = l.rechtsraum && l.rechtsraum !== h ? (ft("mesh.operatorUnderTheLawOf", { rechtsraum: l.rechtsraum })) : "";
  if (l.eu) return ft("mesh.serverInEuEea", { h, r });
  return ft("mesh.serverInOutsideTheEu", { h, r });
}

/** `schlicht` (Einstellungen › Federation fuer jeden Fahrer, Jan 01.12.2026: „diese anzeige … ohne legende oder kommentare
 *  auch fuer jeden user … als erstes anzeigen" — „zeige doch die komplette url an statt nur der subdomain und dann keine
 *  legende"): eigene Schnittstelle ohne Admin-Recht, ohne Durchsatz, ohne Texte. Knoten heissen ueberall mit voller Adresse. */
export default function FedMesh({ schlicht = false }: { schlicht?: boolean }) {
  const de = useFedDe();
  const ft = useFt();
  const statusText = (x: Knoten["status"]) => ft(STATUS_KEY[x]);
  const [d, setD] = useState<Netz | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [offen, setOffen] = useState<Knoten | null>(null);       // Schaufenster-Popup (Klick auf einen Knoten)
  const [fenster, setFenster] = useState<string>(() => { try { return localStorage.getItem("fed_mesh_fenster") || "15"; } catch { return "15"; } });
  useEffect(() => {
    const laden = () => fedGet<Netz>(schlicht ? "/api/fed/netz-ansicht" : "/api/fed/admin/netz").then(setD).catch((e) => setFehler(String(e.message || e)));
    laden();
    const t = window.setInterval(laden, 60_000);          // Durchsatz: einmal je Minute neu
    return () => window.clearInterval(t);
  }, [schlicht]);
  const fensterSetzen = (f: string) => { setFenster(f); try { localStorage.setItem("fed_mesh_fenster", f); } catch { /* privat */ } };
  if (fehler) return schlicht ? null : <Card className="p-4"><p className="text-sm font-semibold text-red-500">{fehler}</p></Card>;
  if (!d) return <Spinner />;
  const W = 640, H = 460, cx = W / 2, cy = H / 2, R = Math.min(W, H) / 2 - 64;
  // eigene Instanz oben, die anderen im Uhrzeigersinn
  const reihe = [...d.knoten].sort((x, y) => (x.ich ? -1 : y.ich ? 1 : x.instanz.localeCompare(y.instanz)));
  const pos: Record<string, { x: number; y: number }> = {};
  reihe.forEach((k, i) => {
    const w = -Math.PI / 2 + (2 * Math.PI * i) / reihe.length;
    pos[k.instanz] = { x: cx + R * Math.cos(w), y: cy + R * Math.sin(w) };
  });
  const kurz = (s: string) => s;          // volle Adresse (Jan 01.12.2026), keine Legende mit Adressen mehr
  const betrifft = (e: Kante) => !hover || e.a === hover || e.b === hover;
  return (
    <Card className="space-y-3 p-4">
      {/* 03.12.2026 (Jan): keine Ueberschrift und kein Hinweis — Erklaerungen stehen unter Hilfe */}
      {!schlicht && <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="text-slate-400">{ft("mesh.throughputOfOwnConnectionsAverage")}</span>
        {(d.fenster || [5, 15, 60, 1440]).map((f) => String(f)).map((f) => (
          <button key={f} type="button" onClick={() => fensterSetzen(f)}
            className={`rounded-lg px-2 py-1 font-semibold ${f === fenster ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>
            {FENSTER_TEXT[f] || `${f} min`}</button>
        ))}
      </div>}
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full max-w-3xl" role="img" aria-label={ft("mesh.federationMesh")}>
        {d.kanten.map((e) => {
          const p = pos[e.a], q = pos[e.b];
          if (!p || !q) return null;
          const sa = e.stufe[e.a], sb = e.stufe[e.b];
          // Jan 12.11.2026: „labels ueberlappen … oder kann das asymmetrisch sein so ein link?" — ja: jede Seite legt
          // fest, bis zu welcher Stufe ihre Nutzer der anderen freigeben duerfen. Die Zahl steht deshalb NAHE der Seite,
          // die sie vergibt; sind beide gleich, eine Zahl in der Mitte. Ganzer Satz im Tooltip der Linie.
          const anteil = (t: number) => ({ x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t });
          const gleich = sa != null && sa === sb;
          const satz = [
            // 01.12.2026: Stufe 5 ist ein Hot Swap (hotswap.py) — der Ersatz haelt eine laufende Kopie des Originals, kein gegenseitiger Spiegel mehr
            e.stufe5 ? ft("mesh.satz.stufe5", { a: kurz(e.a), b: kurz(e.b) }) : null,
            sa != null ? ft("mesh.satz.erlaubt", { a: kurz(e.a), b: kurz(e.b), n: sa }) : ft("mesh.satz.unbekannt", { a: kurz(e.a) }),
            sb != null ? ft("mesh.satz.erlaubt", { a: kurz(e.b), b: kurz(e.a), n: sb }) : ft("mesh.satz.unbekannt", { a: kurz(e.b) }),
            e.aktiv ? null : ft("mesh.satz.aus"),
          ].filter(Boolean).join(" ");
          const etikett = (x: number, y: number, t: string) => (
            <text x={x} y={y + 4} textAnchor="middle" strokeWidth={5} style={{ paintOrder: "stroke" }}
              className="fill-slate-200 stroke-slate-900 text-[11px] font-semibold">{t}</text>
          );
          const mitte = anteil(0.5);
          // Durchsatz: nur an Linien, an denen diese Instanz haengt (nur dort misst sie selbst), je Richtung ein Pfeil
          const ich = d.ich || "";
          const partner = e.a === ich ? e.b : e.b === ich ? e.a : null;
          const dw = partner ? d.durchsatz?.[partner]?.[fenster] : undefined;
          const len = Math.hypot(q.x - p.x, q.y - p.y) || 1;
          const nx = -(q.y - p.y) / len, ny = (q.x - p.x) / len;            // Normale zur Linie
          const pfeil = (von: { x: number; y: number }, nach: { x: number; y: number }, w: Wert | undefined, seite: number, wo: string) => {
            if (!w) return null;
            // 24 px neben der Linie (vorher 14: lief in das S1/S2-Etikett in der Mitte), Pfeil als eigenes Dreieck
            // (das Zeichen ◀/▶ fehlt in der Schrift und kam winzig aus einer Ersatzschrift, 20.11.2026)
            const m = { x: von.x + (nach.x - von.x) * 0.5 + nx * 24 * seite, y: von.y + (nach.y - von.y) * 0.5 + ny * 24 * seite };
            const winkel = Math.atan2(nach.y - von.y, nach.x - von.x) * 180 / Math.PI;
            const gedreht = winkel > 90 || winkel < -90;         // Text nie auf dem Kopf; der Pfeil zeigt trotzdem „nach“
            const text = `${zahl(w.eintraege)}/min`;
            const halb = text.length * 2.9 + 3;                  // ~halbe Textbreite bei 10 px
            const px = gedreht ? -halb - 5 : halb + 5;           // Pfeil am Ende in Flussrichtung
            const spitze = gedreht ? -4.5 : 4.5;
            return (
              <g key={wo} transform={`rotate(${gedreht ? winkel + 180 : winkel} ${m.x} ${m.y})`}>
                <title>{ft("mesh.perMinuteOnAverageEntries", { wo, wert: zahl(w.eintraege), wert2: zahl(w.anfragen), wert3: kb(w.bytes), wert4: FENSTER_TEXT[fenster] })}</title>
                <text x={m.x} y={m.y + 3.5} textAnchor="middle" strokeWidth={4} style={{ paintOrder: "stroke" }}
                  className="fill-slate-200 stroke-slate-900 text-[10px] font-semibold">{text}</text>
                <path d={`M ${m.x + px - spitze} ${m.y - 3.5} L ${m.x + px + spitze} ${m.y} L ${m.x + px - spitze} ${m.y + 3.5} Z`}
                  className="fill-slate-200 stroke-slate-900" strokeWidth={1.5} style={{ paintOrder: "stroke" }} />
              </g>
            );
          };
          const vonIch = partner ? (e.a === ich ? [p, q] : [q, p]) : null;
          return (
            <g key={`${e.a}|${e.b}`} opacity={betrifft(e) ? 1 : 0.15}>
              <title>{satz}</title>
              <line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke={e.eigen ? "#22d3ee" : "#94a3b8"}
                strokeWidth={e.eigen ? 2.5 : 1.5} strokeDasharray={e.aktiv ? undefined : "6 5"} />
              {/* breite unsichtbare Linie: Tooltip auch ohne genaues Zielen */}
              <line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke="transparent" strokeWidth={14} />
              {e.stufe5 ? etikett(mitte.x, mitte.y, ft("mesh.s5HotSwap"))
                : gleich ? etikett(mitte.x, mitte.y, `S${sa}`)
                : <>
                    {sa != null && (() => { const a = anteil(0.27); return etikett(a.x, a.y, `S${sa}`); })()}
                    {sb != null && (() => { const b = anteil(0.73); return etikett(b.x, b.y, `S${sb}`); })()}
                  </>}
              {vonIch && dw && <>
                {pfeil(vonIch[0], vonIch[1], dw.raus, -1, `${kurz(ich)} → ${kurz(partner!)}`)}
                {pfeil(vonIch[1], vonIch[0], dw.rein, -1, `${kurz(partner!)} → ${kurz(ich)}`)}
              </>}
            </g>
          );
        })}
        {reihe.map((k, i) => {
          const p = pos[k.instanz];
          const r0 = k.ich ? 26 : 20;
          return (
            <g key={k.instanz} onMouseEnter={() => setHover(k.instanz)} onMouseLeave={() => setHover(null)}
              className={k.plattform ? "cursor-pointer" : "cursor-default"} onClick={() => k.plattform && setOffen(k)}
              role={k.plattform ? "button" : undefined} tabIndex={k.plattform ? 0 : undefined}
              onKeyDown={(e) => { if (k.plattform && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); setOffen(k); } }}>
              <title>{`${k.instanz} — ${k.ich ? (ft("mesh.thisInstance")) : statusText(k.status)}${k.fehler ? `: ${k.fehler}` : ""}${k.land?.hosting_land ? ` · ${landText(k.land, ft)}` : ""}`}</title>
              <circle cx={p.x} cy={p.y} r={k.ich ? 26 : 20} className="fill-slate-900" stroke={k.ich ? "#22d3ee" : RING[k.status]} strokeWidth={k.ich ? 4 : 3} />
              {k.icon ? <>
                  <clipPath id={`mesh-icon-${i}`}><circle cx={p.x} cy={p.y} r={(k.ich ? 26 : 20) - 3} /></clipPath>
                  <image href={k.icon} x={p.x - r0 + 3} y={p.y - r0 + 3} width={2 * (r0 - 3)} height={2 * (r0 - 3)} clipPath={`url(#mesh-icon-${i})`} />
                </>
                : null}
              <text x={p.x} y={p.y + r0 + 15} textAnchor="middle" strokeWidth={4} style={{ paintOrder: "stroke" }}
                className="fill-slate-100 stroke-slate-900 text-[11px] font-semibold">{kurz(k.instanz)}{k.land && !k.land.eu && k.land.hosting_land ? ` (${k.land.hosting_land})` : ""}</text>
            </g>
          );
        })}
      </svg>
      {/* Review C17 (02.12.2026): Hinweis an Fahrer — Server ausserhalb von EU/EWR (Netzvereinbarung Abschnitt 9) */}
      {(d.drittland || []).length > 0 && (
        <div className="rounded-lg border border-amber-600/50 p-2 text-sm">
          {(d.drittland || []).map((x) => (
            <p key={x.instanz} className="text-amber-700 dark:text-amber-300"><b>{x.instanz}</b>: {landText(x, ft)}</p>))}
          <p className="mt-1 text-xs text-slate-400">{ft("mesh.theseServersAreOutsideThe")}</p>
        </div>
      )}
      {offen?.plattform && (() => {
        // Zwei Bilder (01.12.2026, Jan: „eins fuer mobile und eins fuer desktop"): quer ab md, sonst hochkant; fehlt eins,
        // gilt das andere ueberall.
        const pf = offen.plattform;
        const hoch = pf.werbung || pf.werbung_breit, quer = pf.werbung_breit || pf.werbung;
        const alt = pf.werbung_alt || pf.bezeichnung || offen.instanz;
        return (
          <Dialog max={pf.werbung_breit ? "max-w-6xl" : "max-w-4xl"} grund="#6b7280" onClose={() => setOffen(null)}>
            {/* Jan 01.12.2026: keine Titelzeile, X statt „Schließen", unten die verlinkte Adresse neutral statt „Visit platform";
                mittleres Grau als Grund (weiss war „zu krass") — feste Farben, damit der Light Mode nichts kippt */}
            <div className="relative">
              <button type="button" aria-label={ft("mesh.close")} onClick={() => setOffen(null)}
                className="absolute -right-1 -top-1 z-10 flex h-9 w-9 items-center justify-center rounded-full border border-white/40 bg-black/30 text-xl leading-none text-white hover:bg-black/50">×</button>
              {hoch ? (
                <picture>
                  {quer && <source media="(min-width: 768px)" srcSet={quer} />}
                  <img src={hoch} alt={alt} className="mx-auto max-h-[75vh] w-auto max-w-full rounded-xl object-contain" />
                </picture>
              ) : <p className="py-6 pr-10 text-center text-base font-bold text-white">{pf.bezeichnung || offen.instanz}</p>}
            </div>
            {pf.url && (
              <div className="mt-3 flex justify-center">
                <a href={pf.url} target="_blank" rel="noopener noreferrer nofollow"
                  className="max-w-full truncate rounded-xl border border-white/40 bg-black/20 px-4 py-2 text-sm font-semibold text-white hover:bg-black/40">
                  {pf.url.replace(/^https?:\/\//, "").replace(/\/$/, "")}</a>
              </div>
            )}
          </Dialog>
        );
      })()}
      {!schlicht && <div className="space-y-2 text-xs text-slate-300">
        <ul className="flex flex-wrap gap-x-4 gap-y-1.5">
          <li><span className="mr-1 inline-block h-0.5 w-6 align-middle" style={{ background: "#22d3ee" }} />{ft("meshAdmin.ownConnection")}</li>
          <li><span className="mr-1 inline-block w-6 border-t-2 border-dashed align-middle" style={{ borderColor: "#22d3ee" }} />{ft("meshAdmin.ownConnectionBlockedNoExchange")}</li>
          <li><span className="mr-1 inline-block h-0.5 w-6 align-middle" style={{ background: "#94a3b8" }} />{ft("meshAdmin.connectionBetweenOthersReportedBy")}</li>
        </ul>
        <ul className="flex flex-wrap gap-x-4 gap-y-1.5">
          <li><span className="mr-1 inline-block h-3 w-3 rounded-full border-[3px] align-middle" style={{ borderColor: "#22d3ee" }} />{ft("meshAdmin.thisInstance")}</li>
          {(["ok", "fehler", "absage", "aus", "gesperrt", "fremd", "relay"] as const).map((s) => (
            <li key={s}><span className="mr-1 inline-block h-3 w-3 rounded-full border-2 align-middle" style={{ borderColor: RING[s] }} />{statusText(s)}</li>
          ))}
        </ul>
        {de ? <p><b>S1–S4 an einer Linie:</b> die höchste Stufe, die die Seite, an der die Zahl steht, der anderen erlaubt — jede Seite
          entscheidet das selbst, deshalb kann eine Verbindung zwei verschiedene Zahlen haben. Eine Zahl in der Mitte: beide
          Seiten gleich. <b>S5 Hot Swap:</b> gleicher Betreiber; der Ersatz hält eine laufende Kopie des Originals und kann übernehmen. Maus über eine Linie: der ganze Satz;
          über einen Knoten: seine Adresse und nur seine Verbindungen. <b>Pfeile</b> an den eigenen Linien: übertragene
          Einträge (Sessions, Fahrer, Löschungen …) je Minute in Pfeilrichtung, gemessen von dieser Instanz; Maus darüber:
          dazu Anfragen und Datenmenge. Linien zwischen anderen Knoten kann diese Instanz nicht messen.</p>
          : <p><b>S1–S4 on a line:</b> the highest level that the side where the number sits allows the other — each side
          decides this itself, so a connection can carry two different numbers. One number in the middle: both
          sides are equal. <b>S5 hot swap:</b> same operator; the replacement keeps a running copy of the original and can take over. Hover over a line: the full sentence;
          over a node: its address and only its connections. <b>Arrows</b> on own lines: transferred
          entries (sessions, riders, deletions …) per minute in the arrow's direction, measured by this instance; hover over them:
          plus requests and data volume. This instance cannot measure lines between other nodes.</p>}
      </div>}
    </Card>
  );
}
