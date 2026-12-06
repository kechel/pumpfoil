// Federation (28.11.2026): Partner bearbeiten im Popup — Jan: „in der uebersicht nur die werte _anzeigen_,
// aenderungen nur nach klick auf 'bearbeiten' … in einem popup und nicht direkt beim aendern sondern erst wenn man dann
// im popup auf 'speichern & anwenden' klickt". Ein PATCH mit allen geaenderten Feldern; Rueckfrage nur bei Stufe,
// Stufe 5 und Likes & Kommentare (Texte aus useAdminBestaetigung). Blockieren / aus der Partnerliste nehmen auch hier.
import { createPortal } from "react-dom";
import { useEffect, useState } from "react";
import { fedGet, fedPost } from "./fed";
import { StufeMaxText, useAdminBestaetigung, useFedDe } from "./transparenz";

export type PartnerFelder = { instanz: string; aktiv: boolean; stufe_max: number; stufe_gegen?: number | null;
  eigener_betreiber: boolean; interaktionen: boolean; gast_anmeldung?: boolean | null; avv_am?: string | null;
  avv_fassung?: string | null; avv_ok?: boolean; vertritt?: string | null;
  ausliefern_ab?: string | null; ab_gegen?: string | null; ab_wirksam?: string | null;
  rolle5?: "original" | "ersatz" | null; rolle5_gegen?: "original" | "ersatz" | null; rolle5_zustand?: "wirksam" | "wartet" | "passt_nicht" | null };

const knopf = "rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50";

export function Dialog({ children, onClose, breit, max, grund }: { children: React.ReactNode; onClose: () => void; breit?: boolean; max?: string; grund?: string }) {
  // Ueber ein Portal an <body> (01.12.2026): in Karten mit transform/filter (z. B. Einstellungen › Konto) galt `fixed`
  // sonst nur fuer die Karte — das Abdunkeln deckte nur sie ab und der Dialog sass mittendrin.
  return createPortal(
    <div className="fixed inset-0 z-[1500] flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" onClick={onClose}>
      <div className={`max-h-[90vh] w-full ${max ?? (breit ? "max-w-4xl" : "max-w-lg")} overflow-y-auto rounded-2xl border border-slate-800 ${grund ? "" : "bg-white dark:bg-slate-900"} p-4 shadow-xl`}
        style={grund ? { background: grund } : undefined} onClick={(e) => e.stopPropagation()}>{children}</div>
    </div>,
    document.body,
  );
}

/** Nur-Anzeige der Partner-Werte (Uebersicht). */
export function PartnerWerte({ p }: { p: PartnerFelder }) {
  const de = useFedDe();
  const ja = de ? "ja" : "yes", nein = de ? "nein" : "no";
  const wirksam = p.stufe_gegen != null && p.stufe_gegen < p.stufe_max ? p.stufe_gegen : null;
  const teile = [
    p.vertritt ? (de ? `Stufe ${p.stufe_max} wie ${p.vertritt}` : `Level ${p.stufe_max} as ${p.vertritt}`)
      : `${de ? "Stufe max." : "Max. level"} ${p.stufe_max}${wirksam != null ? (de ? ` (wirksam ${wirksam})` : ` (effective ${wirksam})`) : ""}`,
    `${de ? "Stufe 5" : "Level 5"}: ${p.eigener_betreiber ? ja : nein}`,
    `${de ? "Likes & Kommentare" : "Likes & comments"}: ${p.interaktionen ? ja : nein}`,
    `${de ? "Gast-Anmeldung" : "Guest sign-in"}: ${p.gast_anmeldung == null ? (de ? "wie Vorgabe" : "as default") : p.gast_anmeldung ? ja : nein}`,
    p.avv_am ? `${de ? "AVV vom" : "DPA of"} ${p.avv_am}` : p.avv_ok ? (de ? "kein AVV nötig" : "no DPA needed") : (de ? "kein AVV" : "no DPA"),
    stichtagText(p, de),
  ];
  return <span className="text-slate-300">{teile.join(" · ")}</span>;
}

/** Stichtag (stichtag.py, 30.11.2026): Sessions ab dem SPAETEREN der beiden Tage; ohne beide bestaetigt keine. */
function stichtagText(p: PartnerFelder, de: boolean): string {
  const unser = p.ausliefern_ab ?? (de ? "keiner" : "none"), sein = p.ab_gegen ?? (de ? "unbestätigt" : "unconfirmed");
  const w = p.ab_wirksam == null ? (de ? "keine Sessions" : "no sessions") : p.ab_wirksam === "ohne" ? (de ? "alle" : "all")
    : (de ? `ab ${p.ab_wirksam}` : `from ${p.ab_wirksam}`);
  return de ? `Sessions: ${w} (wir ab ${unser}, ${p.instanz} ab ${sein})` : `Sessions: ${w} (we from ${unser}, ${p.instanz} from ${sein})`;
}

export function PartnerBearbeiten({ p, onClose, speichern }: { p: PartnerFelder; onClose: () => void;
  speichern: (body: Record<string, unknown>) => Promise<unknown> }) {
  const de = useFedDe();
  const BEST = useAdminBestaetigung();
  const [stufe, setStufe] = useState(p.stufe_max);
  const [s5, setS5] = useState(p.eigener_betreiber);
  const [inter, setInter] = useState(p.interaktionen);
  const [gast, setGast] = useState<"" | "ja" | "nein">(p.gast_anmeldung == null ? "" : p.gast_anmeldung ? "ja" : "nein");
  const [avvAm, setAvvAm] = useState(p.avv_am ?? "");
  const [avvFassung, setAvvFassung] = useState(p.avv_fassung ?? "");
  const [ab, setAb] = useState(p.ausliefern_ab ?? "");
  const [rolle, setRolle] = useState<"" | "original" | "ersatz">(p.rolle5 ?? "");
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);

  const body: Record<string, unknown> = {};
  if (!p.vertritt && stufe !== p.stufe_max) body.stufe_max = stufe;
  if (s5 !== p.eigener_betreiber) body.eigener_betreiber = s5;
  if (inter !== p.interaktionen) body.interaktionen = inter;
  const gastWert = gast === "" ? null : gast === "ja";
  if (gastWert !== (p.gast_anmeldung ?? null)) body.gast_anmeldung = gastWert;
  if ((avvAm || null) !== (p.avv_am ?? null) || (avvFassung || "") !== (p.avv_fassung ?? "")) body.avv = { am: avvAm || null, fassung: avvFassung };
  if ((ab || null) !== (p.ausliefern_ab ?? null)) body.ausliefern_ab = ab || null;
  if ((rolle || null) !== (p.rolle5 ?? null)) body.rolle5 = rolle || null;
  const geaendert = Object.keys(body).length > 0;

  const anwenden = async () => {
    const fragen: string[] = [];
    if ("stufe_max" in body) fragen.push(stufe > p.stufe_max ? BEST.stufeHoch(p.instanz, stufe) : BEST.stufeRunter(p.instanz, stufe));
    if (body.eigener_betreiber === true) fragen.push(de ? `Stufe 5: ${p.instanz} ist ein eigener Backup-/Hot-Swap-Server desselben Betreibers? Dann werden ALLE Nutzer samt Zugangsdaten unverschlüsselt dorthin gespiegelt.`
      : `Level 5: is ${p.instanz} an own backup/hot-swap server of the same operator? Then ALL users including credentials are mirrored there unencrypted.`);
    if ("rolle5" in body) fragen.push(rolle === "original"
      ? (de ? `Dieser Server ist das Original, ${p.instanz} hält eine laufende Kopie von ALLEM (Datenbank mit allen Konten und Zugangsdaten, Dateien, Schlüssel) und kann jederzeit übernehmen. Gilt erst, wenn ${p.instanz} „Ersatz von uns“ einträgt.`
        : `This server is the original; ${p.instanz} keeps a running copy of EVERYTHING (database with all accounts and credentials, files, key) and can take over at any time. Applies once ${p.instanz} sets "replacement of us".`)
      : rolle === "ersatz"
      ? (de ? `Dieser Server wird Ersatz von ${p.instanz}: er hält eine laufende Kopie von ${p.instanz} in einer zweiten Datenbank (eigene Nutzer, Aussehen und Partner bleiben). Gilt erst, wenn ${p.instanz} „Original“ einträgt.`
        : `This server becomes the replacement of ${p.instanz}: it keeps a running copy of ${p.instanz} in a second database (own users, appearance and partners stay). Applies once ${p.instanz} sets "original".`)
      : (de ? `Hot Swap mit ${p.instanz} beenden? Die Kopie wird nicht mehr aktualisiert.` : `End hot swap with ${p.instanz}? The copy is no longer updated.`));
    if (body.interaktionen === true) fragen.push(BEST.interaktionenAn(p.instanz));
    if ("ausliefern_ab" in body) {
      const frueher = !!ab && !!p.ausliefern_ab && ab < p.ausliefern_ab;
      fragen.push(!ab ? (de ? `Stichtag für ${p.instanz} entfernen? Dann werden keine Sessions mehr ausgetauscht, was von dort hier liegt, wird gelöscht.`
          : `Remove the start date for ${p.instanz}? Then no sessions are exchanged any more; what is stored here from there is deleted.`)
        : frueher || !p.ausliefern_ab ? (de ? `Sessions mit ${p.instanz} ab ${ab} austauschen? Gilt erst, wenn ${p.instanz} auch ein Datum bestätigt hat — dann das spätere der beiden. Ältere Sessions werden dann in beide Richtungen nachgeliefert.`
          : `Exchange sessions with ${p.instanz} from ${ab}? Applies once ${p.instanz} has confirmed a date too — then the later of both. Older sessions are then delivered in both directions.`)
        : (de ? `Sessions mit ${p.instanz} erst ab ${ab}? Ältere Sessions von dort werden hier gelöscht, unsere dort ebenso.`
          : `Exchange sessions with ${p.instanz} only from ${ab}? Older sessions from there are deleted here, ours there likewise.`));
    }
    if (fragen.length && !window.confirm(fragen.join("\n\n———\n\n"))) return;
    setBusy(true); setFehler(null);
    try { await speichern(body); onClose(); } catch (x) { setFehler(String((x as Error).message)); } finally { setBusy(false); }
  };
  const aktion = async (b: Record<string, unknown>, frage: string) => {
    if (!window.confirm(frage)) return;
    setBusy(true); setFehler(null);
    try { await speichern(b); onClose(); } catch (x) { setFehler(String((x as Error).message)); } finally { setBusy(false); }
  };
  const feld = "rounded border border-slate-700 bg-slate-950 px-2 py-1 text-sm";
  return (
    <Dialog onClose={onClose}>
      <h3 className="mb-3 text-base font-bold text-slate-100">{p.instanz} {de ? "bearbeiten" : "— edit"}</h3>
      <div className="space-y-3 text-sm text-slate-200">
        {!p.vertritt && <label className="flex flex-wrap items-center gap-2">{de ? "Stufe max." : "Max. level"}
          <select className={feld} value={stufe} onChange={(e) => setStufe(Number(e.target.value))}>
            {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
          <span className="block w-full text-xs text-slate-400"><StufeMaxText n={stufe} instanz={p.instanz} /></span>
          {p.stufe_gegen != null && <span className="text-xs text-slate-400">{de ? `${p.instanz} nimmt von uns bis Stufe ${p.stufe_gegen} an` : `${p.instanz} accepts up to level ${p.stufe_gegen} from us`}</span>}
        </label>}
        {!p.vertritt && <div className="text-xs text-slate-400">
          <p>{p.avv_ok && !p.avv_am ? (de ? "Kein AVV nötig (eigener Betreiber/Zwilling oder Testnetz-Schalter)." : "No DPA needed (own operator/twin or test network switch).")
            : (de ? "AVV (für Stufe 3/4 nötig):" : "DPA (needed for level 3/4):")}</p>
          <div className="mt-1 flex flex-wrap gap-2">
            <input type="date" className={feld} value={avvAm} onChange={(e) => setAvvAm(e.target.value)} />
            <input className={`${feld} w-44`} placeholder={de ? "Fassung / Bezeichnung" : "Version / name"} value={avvFassung} onChange={(e) => setAvvFassung(e.target.value)} />
          </div>
        </div>}
        <div className="text-xs text-slate-400">
          <label className="flex flex-wrap items-center gap-2 text-sm text-slate-200">{de ? "Sessions ab" : "Sessions from"}
            <input type="date" className={feld} value={ab} onChange={(e) => setAb(e.target.value)} /></label>
          <p className="mt-1">{de ? `Tag auf dem Wasser. Es gilt das spätere Datum von uns und ${p.instanz}; erst wenn beide eins gesetzt haben, werden Sessions ausgetauscht — auch rückwirkend.`
            : `Day on the water. The later date of us and ${p.instanz} applies; sessions are exchanged only once both have set one — retroactively too.`}</p>
          <p>{stichtagText(p, de)}</p>
        </div>
        <label className="flex items-center gap-2"><input type="checkbox" checked={s5} onChange={(e) => setS5(e.target.checked)} />
          {de ? "Stufe 5: eigener Backup-/Hot-Swap-Server" : "Level 5: own backup/hot-swap server"}</label>
        {s5 && <div className="-mt-1 space-y-1 pl-6 text-xs text-slate-400">
          <select className={feld} value={rolle} onChange={(e) => setRolle(e.target.value as "" | "original" | "ersatz")}>
            <option value="">{de ? "Rolle wählen …" : "Choose role …"}</option>
            <option value="original">{de ? `Dieser Server ist das Original, ${p.instanz} ist der Ersatz` : `This server is the original, ${p.instanz} is the replacement`}</option>
            <option value="ersatz">{de ? `${p.instanz} ist das Original, dieser Server ist der Ersatz` : `${p.instanz} is the original, this server is the replacement`}</option>
          </select>
          <p>{de ? "Hot Swap: der Ersatz hält eine laufende Kopie von allem (Datenbank samt Konten, Dateien, Aussehen, Schlüssel) und kann jederzeit übernehmen. Beide Seiten müssen die Rolle passend eintragen."
            : "Hot swap: the replacement keeps a running copy of everything (database with accounts, files, appearance, key) and can take over at any time. Both sides must set matching roles."}</p>
          <p className="font-semibold">{p.rolle5_zustand === "wirksam" ? (de ? "Wirksam." : "In effect.")
            : p.rolle5_zustand === "passt_nicht" ? (de ? `Passt nicht: ${p.instanz} hat dieselbe Rolle eingetragen.` : `Mismatch: ${p.instanz} set the same role.`)
            : (de ? `Wartet auf ${p.instanz}${p.rolle5_gegen ? "" : " (noch keine Rolle eingetragen)"}.` : `Waiting for ${p.instanz}${p.rolle5_gegen ? "" : " (no role set yet)"}.`)}</p>
          {p.rolle5_zustand === "wirksam" && <HotswapStand instanz={p.instanz} de={de} />}
        </div>}
        <label className="flex items-center gap-2"><input type="checkbox" checked={inter} onChange={(e) => setInter(e.target.checked)} />
          {de ? "Likes & Kommentare" : "Likes & comments"}</label>
        <label className="flex items-center gap-2">{de ? "Gast-Anmeldung" : "Guest sign-in"}
          <select className={feld} value={gast} onChange={(e) => setGast(e.target.value as "" | "ja" | "nein")}>
            <option value="">{de ? "wie Vorgabe" : "as default"}</option><option value="ja">{de ? "ja" : "yes"}</option><option value="nein">{de ? "nein" : "no"}</option>
          </select></label>
        {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
        <div className="flex flex-wrap justify-end gap-2 pt-1">
          <button className="text-sm underline" onClick={onClose}>{de ? "Abbrechen" : "Cancel"}</button>
          <button className={knopf} disabled={busy || !geaendert} onClick={anwenden}>{de ? "Speichern & anwenden" : "Save & apply"}</button>
        </div>
        <div className="flex flex-wrap gap-3 border-t border-slate-800 pt-3 text-xs text-slate-400">
          <button className="underline" disabled={busy} onClick={() => p.aktiv
            ? aktion({ aktiv: false }, de ? `Daten von ${p.instanz} blockieren?\n\nKein Austausch mehr mit ${p.instanz}, und auch nichts, was andere Knoten von dort weiterreichen, wird angenommen. Was hier von dort liegt, wird gelöscht — auch Gast-Konten seiner Fahrer samt Direktnachrichten, Freundschaften und Bildkopien; ${p.instanz} bekommt einmal „lösche alles von uns“. Beim Aufheben gleichen beide neu ab.`
              : `Block data from ${p.instanz}?\n\nNo more exchange with ${p.instanz}, and nothing that other nodes relay from there is accepted either. What is stored here from there is deleted — including guest accounts of its riders with their direct messages, friendships and picture copies; ${p.instanz} gets a one-time “delete everything from us”. When the block is lifted, both sync again from scratch.`)
            : aktion({ aktiv: true }, de ? `Blockierung von ${p.instanz} aufheben?` : `Lift the block of ${p.instanz}?`)}>
            {p.aktiv ? (de ? "Daten von diesem Knoten blockieren" : "Block data from this node") : (de ? "Blockierung aufheben" : "Lift block")}</button>
          {p.aktiv && !p.eigener_betreiber && !p.vertritt && <button className="underline" disabled={busy} onClick={() => aktion({ nur_relay: true },
            de ? `${p.instanz} aus der Partnerliste nehmen?\n\nEinseitig — ${p.instanz} muss nicht zustimmen: seinen Schlüssel nehmen wir für Anfragen nicht mehr an, er bekommt nichts mehr von uns (Stufe, Likes/Kommentare, Freigaben der Nutzer entfallen). Wie bei jedem fremden Knoten kommen dann nur noch die Fahrer an, die netzweit zugestimmt haben — über andere Knoten weitergereicht, vom Heimatknoten signiert. Wer gar nichts von dort will: blockieren.`
              : `Remove ${p.instanz} from the partner list?\n\nOne-sided — ${p.instanz} does not have to agree: we no longer accept its key for requests, and it gets nothing more from us (level, likes/comments and the users' sharing are dropped). As with any unknown node, only riders who consented network-wide will then arrive — relayed via other nodes, signed by their home node. If you want nothing at all from there: block it.`)}>
            {de ? "Aus der Partnerliste nehmen" : "Remove from partner list"}</button>}
        </div>
      </div>
    </Dialog>
  );
}


/** Stufe 5 Hot Swap: Stand beim Original bzw. Ersatz, mit Uebernehmen-Knopf beim Ersatz (hotswap.py). */
type HsStand = { ersatz_von: string | null; original_fuer: string[];
  ersatz: { basis_eingespielt: boolean; wal_bis?: string | null; pg_laeuft?: boolean; verzug_s?: number | null;
    dateien_geholt?: number | null; identitaet: boolean; zuletzt?: number | null; fehler?: string | null;
    neu_grund?: string | null; original_signiert_vor_s?: number | null } | null;
  original: { basis: { groesse: number } | null; wal: string[]; aktiv: boolean;
    pausiert?: { at: number; grund: string } | null; spool_mb?: number; grenze_mb?: number } | null };
function HotswapStand({ instanz, de }: { instanz: string; de: boolean }) {
  const [s, setS] = useState<HsStand | null>(null);
  const [meldung, setMeldung] = useState<string | null>(null);
  useEffect(() => { fedGet<HsStand>("/api/fed/hotswap/status").then(setS).catch((e) => setMeldung(String(e.message || e))); }, []);
  if (!s) return meldung ? <p className="text-red-500">{meldung}</p> : null;
  if (s.ersatz_von === instanz && s.ersatz) {
    const e = s.ersatz;
    const verzug = e.verzug_s == null ? "–" : e.verzug_s < 120 ? `${e.verzug_s} s` : `${Math.round(e.verzug_s / 60)} min`;
    const uebernehmen = async () => {
      const t = window.prompt(de ? `ÜBERNAHME: Dieser Server wird zu ${instanz} (Datenbank, Dateien, Aussehen, Schlüssel). Nur, wenn ${instanz} ausgefallen ist — danach DNS umstellen.\n\nZur Bestätigung „${instanz}“ eintippen:`
        : `TAKEOVER: this server becomes ${instanz} (database, files, appearance, key). Only if ${instanz} has failed — then switch DNS.\n\nType "${instanz}" to confirm:`);
      if (!t) return;
      // Review A11 e (01.12.2026): kein Fencing — war das Original in den letzten 10 Minuten signiert erreichbar,
      // braucht es die ausdrückliche Bestätigung „Original ist abgeschaltet“ (sonst zwei Server mit derselben Identität)
      const frisch = e.original_signiert_vor_s != null && e.original_signiert_vor_s < 600;
      const abgeschaltet = frisch ? window.confirm(de
        ? `${instanz} hat vor ${e.original_signiert_vor_s} s noch geantwortet.\n\nNur fortfahren, wenn ${instanz} jetzt abgeschaltet ist (sonst laufen zwei Server mit derselben Identität).\n\nOK = „Original ist abgeschaltet“`
        : `${instanz} answered ${e.original_signiert_vor_s} s ago.\n\nOnly continue if ${instanz} is switched off now (otherwise two servers run with the same identity).\n\nOK = "original is switched off"`) : false;
      if (frisch && !abgeschaltet) return;
      try { await fedPost("/api/fed/hotswap/uebernehmen", { instanz, bestaetigung: t, original_abgeschaltet: abgeschaltet }); setMeldung(de ? "Übernahme läuft, der Server startet neu." : "Takeover running, the server restarts."); }
      catch (x) { setMeldung(String((x as Error).message).replace(/^noch_erreichbar: /, "")); }
    };
    return (
      <div className="rounded-lg border border-slate-700 p-2">
        <p>{de ? "Grundkopie" : "Base copy"}: {e.basis_eingespielt ? (de ? "eingespielt" : "restored") : (de ? "wird geholt" : "being fetched")}
          {" · "}{de ? "Verzug" : "Lag"}: {verzug}{" · "}{de ? "Dateien geholt" : "Files fetched"}: {e.dateien_geholt ?? 0}
          {" · "}{de ? "Identität" : "Identity"}: {e.identitaet ? "✓" : "–"}</p>
        {e.original_signiert_vor_s != null && <p className="text-sm">{de ? `Original zuletzt erreichbar: vor ${Math.round(e.original_signiert_vor_s / 60)} min` : `Original last reachable: ${Math.round(e.original_signiert_vor_s / 60)} min ago`}</p>}
        {e.neu_grund && !e.basis_eingespielt && <p className="text-sm text-amber-700 dark:text-amber-300">{e.neu_grund}</p>}
        {e.fehler && <p className="text-red-500">{e.fehler}</p>}
        <button className="mt-1 rounded-lg border border-red-500/50 px-2 py-1 font-semibold text-red-600 dark:text-red-300" onClick={uebernehmen}>
          {de ? `Übernehmen (${instanz} ausgefallen)` : `Take over (${instanz} failed)`}</button>
        {meldung && <p>{meldung}</p>}
      </div>
    );
  }
  if (s.original_fuer.includes(instanz) && s.original) {
    const o = s.original;
    const fortsetzen = async () => {
      try { await fedPost("/api/fed/hotswap/fortsetzen", {}); setMeldung(de ? "Wird beim nächsten Abgleich fortgesetzt; der Ersatz holt eine neue Grundkopie." : "Resumes with the next sync; the standby fetches a new base copy."); }
      catch (x) { setMeldung(String((x as Error).message)); }
    };
    return <div>
      <p>{de ? `Archivierung ${o.aktiv ? "an" : "aus"} · ${o.wal.length} WAL-Pakete warten (${o.spool_mb ?? 0} von höchstens ${o.grenze_mb ?? "?"} MB) · Grundkopie ${o.basis ? "bereit" : "–"}`
        : `Archiving ${o.aktiv ? "on" : "off"} · ${o.wal.length} WAL packets waiting (${o.spool_mb ?? 0} of at most ${o.grenze_mb ?? "?"} MB) · base copy ${o.basis ? "ready" : "–"}`}</p>
      {/* Review A11 c (01.12.2026): Spool-Obergrenze erreicht -> Rolle pausiert, das Original läuft normal weiter */}
      {o.pausiert && <div className="mt-1 rounded bg-amber-500/20 px-2 py-1 text-sm font-semibold text-amber-800 dark:text-amber-200">
        {de ? `Hot Swap pausiert: ${o.pausiert.grund}. Der Ersatz bekommt nichts mehr, bis du fortsetzt.` : `Hot swap paused: ${o.pausiert.grund}. The standby gets nothing until you resume.`}
        <button className="ml-2 underline" onClick={fortsetzen}>{de ? "Fortsetzen" : "Resume"}</button></div>}
      {meldung && <p>{meldung}</p>}
    </div>;
  }
  return null;
}
