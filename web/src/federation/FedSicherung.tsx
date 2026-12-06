// STILLGELEGT 01.12.2026 (Jan: Stufe 3/4 sind Auftragsverarbeitung, keine Fahrer-Wahl) — keine Route mehr (main.tsx).
// Federation Stufe 3: /federation/sicherung — Schluessel anlegen (Heimat) und Umzug (Partner).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, Button, Spinner } from "../components/ui";
import { getToken } from "../lib/api";
import { fedGet, fedPost } from "./fed";
import { blockEntschluesseln, kennungErzeugen, kennungHash, paarErzeugen, privatAuspacken, Verpackt } from "./krypto";
import { useFedDe } from "./transparenz";

// Texte Deutsch/Englisch (21.11.2026), Umschaltung wie transparenz.useFedDe — sehen auch normale Fahrer
const T = {
  de: {
    passKurz: "Passphrase mindestens 12 Zeichen",
    passUngleich: "Passphrasen verschieden",
    neueKennungFrage: "Neue Notfall-Kennung erzeugen? Die alte gilt dann nicht mehr.",
    titel: "Verschlüsseltes Backup (Stufe 3)",
    intro: (i: string) => `Deine Rohdaten liegen verschlüsselt bei einer Partner-Instanz. Lesen kann sie nur, wer deine Passphrase kennt — weder ${i} noch der Partner. Damit kannst du jederzeit dorthin umziehen.`,
    warnung: "Passphrase vergessen = Backup unbrauchbar. Niemand kann sie zurücksetzen.",
    schluessel: "Schlüssel:",
    angelegt: "angelegt",
    keiner: "noch keiner",
    kennungStand: "Notfall-Kennung:",
    vorhanden: "vorhanden",
    fehlt: "fehlt",
    neuErzeugen: "neu erzeugen",
    jetztErzeugen: "jetzt erzeugen",
    kennungTitel: "Deine Notfall-Kennung — jetzt aufschreiben, sie wird nur dieses eine Mal angezeigt:",
    kennungText: (i: string) => `Fällt ${i} aus, meldest du dich bei einem Partner mit dieser Kennung UND deiner Passphrase an. Ohne Kennung geht die Notfall-Anmeldung nicht; ein Umzug über die Backup-Seite des Partners bleibt möglich.`,
    ausblenden: "Aufgeschrieben, ausblenden",
    neuePass: "Neue Passphrase (ersetzt den Schlüssel)",
    pass: "Passphrase",
    passWdh: "Passphrase wiederholen",
    erzeuge: "erzeuge …",
    ersetzen: "Schlüssel ersetzen",
    anlegen: "Schlüssel anlegen",
    backupBei: "Backup bei",
    nichtFrei: " (dort nicht freigeschaltet)",
    stufenLink: "Stufen je Instanz",
    entsperrt: "Schlüssel entsperrt",
    kontoAngelegt: "Konto angelegt — das hier ist jetzt deine Heimat",
    schonDa: "schon da",
    uebernommen: "übernommen",
    fertigUmzug: "Fertig. Die Sessions werden jetzt neu ausgewertet.",
    ausSpiegelLog: (h: string | null, s: number, f: number) => `Konto übernommen (gleiche Zugangsdaten wie auf ${h}), ${s} Sessions, ${f} Fotos. Die Sessions werden jetzt neu ausgewertet.`,
    umziehenVon: (h: string | null) => `Umziehen von ${h}`,
    spiegel: "Spiegel (Stufe 4)",
    spiegelText: (n: number) => `: ${n} Blöcke liegen hier unverschlüsselt. Übernahme ohne Passphrase, deine Zugangsdaten bleiben dieselben.`,
    ausSpiegel: "Aus dem Spiegel übernehmen",
    keinBackup: "Hier liegt kein Backup von dir.",
    bloeckeHier: (n: number, mb: string) => `${n} Blöcke (${mb} MB) verschlüsselt hier. Entschlüsselt wird in deinem Browser.`,
    kontoHier: "Dein Konto hier (danach ist das deine Heimat):",
    mail: "E-Mail",
    pw: "Passwort (mind. 8 Zeichen)",
    laeuft: "läuft …",
    umziehen: "Umziehen",
    kontoBleibt: (h: string | null) => `Dein Konto auf ${h} bleibt bestehen — lösch es dort selbst, wenn du fertig bist.`,
    whFrage: (i: string) => `Aus dem Backup bei ${i} wiederherstellen?\n\nFehlende Sessions (mit Fotos und Ausrüstung), Bretter, Direktnachrichten und Team-Mitgliedschaften kommen zurück. Was hier schon da ist, bleibt unverändert.`,
    wiederhergestellt: "wiederhergestellt",
    fertigWh: "Fertig. Wiederhergestellte Sessions werden neu ausgewertet.",
    whTitel: "Aus dem Backup wiederherstellen",
    whText: (i: string) => `Falls auf ${i} Daten von dir verloren gegangen sind: ${i} holt dein verschlüsseltes Backup beim Partner zurück, entschlüsselt wird nur hier in deinem Browser mit deiner Passphrase. Fehlendes kommt zurück, Vorhandenes bleibt unverändert.`,
    fragePartner: "frage Partner …",
    suchen: "Backups suchen",
    keinPartner: "Kein Partner hat ein Backup von dir.",
    bloecke: (n: number) => `: ${n} Blöcke`,
    wiederherstellen: "Wiederherstellen",
  },
  en: {
    passKurz: "Passphrase must be at least 12 characters",
    passUngleich: "Passphrases don't match",
    neueKennungFrage: "Create a new emergency code? The old one will stop working.",
    titel: "Encrypted backup (level 3)",
    intro: (i: string) => `Your raw data is stored encrypted on a partner server. Only someone who knows your passphrase can read it — neither ${i} nor the partner. This lets you move there at any time.`,
    warnung: "Forget your passphrase and the backup is useless. Nobody can reset it.",
    schluessel: "Key:",
    angelegt: "created",
    keiner: "none yet",
    kennungStand: "Emergency code:",
    vorhanden: "available",
    fehlt: "missing",
    neuErzeugen: "create a new one",
    jetztErzeugen: "create now",
    kennungTitel: "Your emergency code — write it down now, it is shown only this once:",
    kennungText: (i: string) => `If ${i} goes down, you log in on a partner with this code AND your passphrase. Without the code the emergency login won't work; moving via the partner's backup page is still possible.`,
    ausblenden: "Written down, hide it",
    neuePass: "New passphrase (replaces the key)",
    pass: "Passphrase",
    passWdh: "Repeat passphrase",
    erzeuge: "creating …",
    ersetzen: "Replace key",
    anlegen: "Create key",
    backupBei: "Backup on",
    nichtFrei: " (not enabled there)",
    stufenLink: "Levels per server",
    entsperrt: "Key unlocked",
    kontoAngelegt: "Account created — this is now your home server",
    schonDa: "already here",
    uebernommen: "transferred",
    fertigUmzug: "Done. Your sessions are now being analysed again.",
    ausSpiegelLog: (h: string | null, s: number, f: number) => `Account taken over (same login details as on ${h}), ${s} sessions, ${f} photos. Your sessions are now being analysed again.`,
    umziehenVon: (h: string | null) => `Move from ${h}`,
    spiegel: "Mirror (level 4)",
    spiegelText: (n: number) => `: ${n} blocks are stored here unencrypted. Taking them over needs no passphrase, your login details stay the same.`,
    ausSpiegel: "Take over from the mirror",
    keinBackup: "There is no backup of yours here.",
    bloeckeHier: (n: number, mb: string) => `${n} blocks (${mb} MB) stored here encrypted. Decryption happens in your browser.`,
    kontoHier: "Your account here (afterwards this is your home server):",
    mail: "Email",
    pw: "Password (min. 8 characters)",
    laeuft: "running …",
    umziehen: "Move",
    kontoBleibt: (h: string | null) => `Your account on ${h} stays as it is — delete it there yourself once you're done.`,
    whFrage: (i: string) => `Restore from the backup on ${i}?\n\nMissing sessions (with photos and equipment), boards, direct messages and team memberships come back. Anything already here stays unchanged.`,
    wiederhergestellt: "restored",
    fertigWh: "Done. Restored sessions are being analysed again.",
    whTitel: "Restore from backup",
    whText: (i: string) => `If data of yours got lost on ${i}: ${i} fetches your encrypted backup back from the partner, and it is decrypted only here in your browser with your passphrase. Whatever is missing comes back, whatever is there stays unchanged.`,
    fragePartner: "asking partners …",
    suchen: "Search for backups",
    keinPartner: "No partner has a backup of yours.",
    bloecke: (n: number) => `: ${n} blocks`,
    wiederherstellen: "Restore",
  },
};

type Freigaben = { instanz: string; gast: any; schluessel: boolean; notfall?: boolean; partner: { instanz: string; stufe: number; stufe_max: number }[] };
type Umzug = { heimat: string | null; gast: boolean; spiegel?: { bloecke: number; konto: boolean }; schluessel: { oeffentlich: string; privat_verpackt: Verpackt } | null;
  bloecke: { block: string; groesse: number }[] };

async function put(pfad: string, body: unknown) {
  const r = await fetch(pfad, { method: "PUT", headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
    body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
}

function Heimat({ f, laden }: { f: Freigaben; laden: () => void }) {
  const t = useFedDe() ? T.de : T.en;
  const [p1, setP1] = useState(""), [p2, setP2] = useState("");
  const [busy, setBusy] = useState(false), [fehler, setFehler] = useState<string | null>(null);
  const [kennung, setKennung] = useState<string | null>(null);   // nur einmal angezeigt, nie gespeichert
  async function anlegen() {
    if (p1.length < 12) return setFehler(t.passKurz);
    if (p1 !== p2) return setFehler(t.passUngleich);
    setBusy(true); setFehler(null);
    try {
      const k = kennungErzeugen();
      await put("/api/fed/sicherung/schluessel", { ...(await paarErzeugen(p1)), notfall_hash: await kennungHash(k) });
      setP1(""); setP2(""); setKennung(k); laden();
    } catch (e: any) { setFehler(e.message); } finally { setBusy(false); }
  }
  async function neueKennung() {
    if (f.notfall && !window.confirm(t.neueKennungFrage)) return;
    const k = kennungErzeugen();
    try { await put("/api/fed/sicherung/notfall", { notfall_hash: await kennungHash(k) }); setKennung(k); laden(); }
    catch (e: any) { setFehler(e.message); }
  }
  return (
    <Card className="p-4">
      <h2 className="text-xl font-bold">{t.titel}</h2>
      <p className="mt-1 text-sm">{t.intro(f.instanz)}</p>
      <p className="mt-2 text-sm font-semibold text-amber-600 dark:text-amber-300">{t.warnung}</p>
      <div className="mt-3 text-sm">{t.schluessel} <b>{f.schluessel ? t.angelegt : t.keiner}</b>
        {f.schluessel && <> · {t.kennungStand} <b>{f.notfall ? t.vorhanden : t.fehlt}</b>{" "}
          <button className="underline" onClick={neueKennung}>{f.notfall ? t.neuErzeugen : t.jetztErzeugen}</button></>}</div>
      {kennung && (
        <div className="mt-2 rounded-lg border border-amber-500/60 bg-amber-500/10 p-3 text-sm">
          <p className="font-semibold">{t.kennungTitel}</p>
          <p className="mt-1 select-all font-mono text-lg tracking-wider">{kennung}</p>
          <p className="mt-1">{t.kennungText(f.instanz)}</p>
          <button className="mt-1 underline" onClick={() => setKennung(null)}>{t.ausblenden}</button>
        </div>
      )}
      <div className="mt-2 grid max-w-sm gap-2">
        <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={f.schluessel ? t.neuePass : t.pass} value={p1} onChange={(e) => setP1(e.target.value)} />
        <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={t.passWdh} value={p2} onChange={(e) => setP2(e.target.value)} />
        <Button onClick={anlegen} disabled={busy}>{busy ? t.erzeuge : f.schluessel ? t.ersetzen : t.anlegen}</Button>
        {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
      </div>
      {f.schluessel && (
        <div className="mt-4 space-y-2 text-sm">
          {/* 01.12.2026 (Review A9): Haken weg = Stufe 1, nicht 2 — Stufe 2 gibt es seit 01.12. nur noch netzweit; eine
              Stufe 2 je Partner blieb sonst unsichtbar in der UI stehen und schickte weiter Klartext-Details. */}
          {f.partner.map((p) => (
            <label key={p.instanz} className={`flex items-center gap-2 ${p.stufe_max < 3 ? "opacity-50" : ""}`}>
              <input type="checkbox" checked={p.stufe === 3} disabled={p.stufe_max < 3}
                     onChange={(e) => put("/api/fed/freigaben", { instanz: p.instanz, stufe: e.target.checked ? 3 : 1 }).then(laden).catch((x) => setFehler(x.message))} />
              {t.backupBei} <b>{p.instanz}</b>{p.stufe_max < 3 ? t.nichtFrei : ""}
            </label>
          ))}
        </div>
      )}
      <p className="mt-4 text-sm"><Link to="/federation/einstellungen" className="underline">{t.stufenLink}</Link></p>
    </Card>
  );
}

function Umziehen({ u, laden }: { u: Umzug; laden: () => void }) {
  const t = useFedDe() ? T.de : T.en;
  const [pass, setPass] = useState(""), [mail, setMail] = useState(""), [pw, setPw] = useState("");
  const [log, setLog] = useState<string[]>([]), [busy, setBusy] = useState(false), [fehler, setFehler] = useState<string | null>(null);
  const schreib = (z: string) => setLog((l) => [...l, z]);
  async function los() {
    if (!u.schluessel) return;
    setBusy(true); setFehler(null); setLog([]);
    try {
      const privat = await privatAuspacken(u.schluessel.privat_verpackt, pass);
      schreib(t.entsperrt);
      if (u.gast) {
        await fedPost("/api/fed/umzug/konto", { email: mail, password: pw });
        schreib(t.kontoAngelegt);
      }
      for (const b of u.bloecke) {
        const r = await fetch(`/api/fed/umzug/block/${encodeURIComponent(b.block)}`, { headers: { Authorization: `Bearer ${getToken()}` } });
        if (!r.ok) throw new Error(`${b.block}: HTTP ${r.status}`);
        const klar = await blockEntschluesseln(privat, await r.arrayBuffer());
        const ant = await fedPost<any>("/api/fed/umzug/import", klar);
        schreib(`${b.block}: ${ant.uebersprungen ? t.schonDa : t.uebernommen}`);
      }
      schreib(t.fertigUmzug);
      laden();
    } catch (e: any) { setFehler(e.message); } finally { setBusy(false); }
  }
  async function ausSpiegel() {
    setBusy(true); setFehler(null); setLog([]);
    try {
      const r = await fedPost<any>("/api/fed/umzug/aus-spiegel", {});
      schreib(t.ausSpiegelLog(u.heimat, r.sessions, r.fotos));
      laden();
    } catch (e: any) { setFehler(e.message); } finally { setBusy(false); }
  }
  return (
    <Card className="p-4">
      <h2 className="text-xl font-bold">{t.umziehenVon(u.heimat)}</h2>
      {u.gast && u.spiegel?.konto && (
        <div className="mt-2 rounded-lg border border-slate-700 p-3 text-sm">
          <p><b>{t.spiegel}</b>{t.spiegelText(u.spiegel.bloecke)}</p>
          <Button className="mt-2" onClick={ausSpiegel} disabled={busy}>{t.ausSpiegel}</Button>
        </div>
      )}
      {!u.schluessel ? (!u.spiegel?.konto && <p className="mt-2">{t.keinBackup}</p>) : (
        <>
          <p className="mt-1 text-sm">{t.bloeckeHier(u.bloecke.length, (u.bloecke.reduce((a, b) => a + b.groesse, 0) / 1e6).toFixed(1))}</p>
          <div className="mt-3 grid max-w-sm gap-2">
            <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={t.pass} value={pass} onChange={(e) => setPass(e.target.value)} />
            {u.gast && (<>
              <p className="text-sm">{t.kontoHier}</p>
              <input className="rounded bg-slate-800 px-2 py-1" placeholder={t.mail} value={mail} onChange={(e) => setMail(e.target.value)} />
              <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={t.pw} value={pw} onChange={(e) => setPw(e.target.value)} />
            </>)}
            <Button onClick={los} disabled={busy || !pass}>{busy ? t.laeuft : t.umziehen}</Button>
            {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
          </div>
          {log.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm">{log.map((z, i) => <li key={i}>{z}</li>)}</ul>}
          <p className="mt-3 text-sm">{t.kontoBleibt(u.heimat)}</p>
        </>
      )}
    </Card>
  );
}

// Baustein (4), 12.11.2026: Wiederherstellen auf der EIGENEN Heimat (z. B. nach Datenverlust hier). Die Heimat holt die
// verschluesselten Bloecke signiert beim Partner zurueck; entschluesselt wird nur hier im Browser mit der Passphrase.
type Wh = { partner: { instanz: string; fehler?: string; schluessel?: { oeffentlich: string; privat_verpackt: Verpackt } | null;
  bloecke?: { block: string; groesse: number }[] }[] };

function Wiederherstellen({ instanz }: { instanz: string }) {
  const t = useFedDe() ? T.de : T.en;
  const [w, setW] = useState<Wh | null>(null), [pass, setPass] = useState("");
  const [log, setLog] = useState<string[]>([]), [busy, setBusy] = useState(false), [fehler, setFehler] = useState<string | null>(null);
  const suchen = () => { setBusy(true); fedGet<Wh>("/api/fed/wiederherstellen").then(setW).catch((e) => setFehler(e.message)).finally(() => setBusy(false)); };
  async function los(p: Wh["partner"][number]) {
    if (!p.schluessel || !p.bloecke) return;
    if (!window.confirm(t.whFrage(p.instanz))) return;
    setBusy(true); setFehler(null); setLog([]);
    try {
      const privat = await privatAuspacken(p.schluessel.privat_verpackt, pass);
      setLog((l) => [...l, t.entsperrt]);
      for (const b of p.bloecke) {
        const r = await fetch(`/api/fed/wiederherstellen/${encodeURIComponent(p.instanz)}/block/${encodeURIComponent(b.block)}`, { headers: { Authorization: `Bearer ${getToken()}` } });
        if (!r.ok) throw new Error(`${b.block}: HTTP ${r.status}`);
        const ant = await fedPost<any>("/api/fed/wiederherstellen/import", await blockEntschluesseln(privat, await r.arrayBuffer()));
        setLog((l) => [...l, `${b.block}: ${ant.uebersprungen ? t.schonDa : t.wiederhergestellt}`]);
      }
      setLog((l) => [...l, t.fertigWh]);
    } catch (e: any) { setFehler(e.message); } finally { setBusy(false); }
  }
  return (
    <Card className="p-4">
      <h2 className="text-xl font-bold">{t.whTitel}</h2>
      <p className="mt-1 text-sm">{t.whText(instanz)}</p>
      {!w ? <Button className="mt-3" onClick={suchen} disabled={busy}>{busy ? t.fragePartner : t.suchen}</Button> : (
        <div className="mt-3 space-y-3">
          {w.partner.length === 0 && <p className="text-sm">{t.keinPartner}</p>}
          {w.partner.map((p) => (
            <div key={p.instanz} className="rounded-lg border border-slate-700 p-3 text-sm">
              <b>{p.instanz}</b>{p.fehler ? ` — ${p.fehler}` : t.bloecke(p.bloecke?.length ?? 0)}
              {!p.fehler && !!p.bloecke?.length && (
                <div className="mt-2 grid max-w-sm gap-2">
                  <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={t.pass} value={pass} onChange={(e) => setPass(e.target.value)} />
                  <Button onClick={() => los(p)} disabled={busy || !pass}>{busy ? t.laeuft : t.wiederherstellen}</Button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      {fehler && <p className="mt-2 font-semibold text-red-500">{fehler}</p>}
      {log.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm">{log.map((z, i) => <li key={i}>{z}</li>)}</ul>}
    </Card>
  );
}

export default function FedSicherung() {
  const [f, setF] = useState<Freigaben | null>(null);
  const [u, setU] = useState<Umzug | null>(null);
  const [fertig, setFertig] = useState(false);
  const laden = () => {
    Promise.allSettled([fedGet<Freigaben>("/api/fed/freigaben").then(setF), fedGet<Umzug>("/api/fed/umzug").then(setU)])
      .finally(() => setFertig(true));
  };
  useEffect(laden, []);
  if (!fertig) return <Spinner />;
  return (
    <div className="space-y-4">
      {f && !f.gast && <Heimat f={f} laden={laden} />}
      {f && !f.gast && <Wiederherstellen instanz={f.instanz} />}
      {u && <Umziehen u={u} laden={laden} />}
    </div>
  );
}
