// STILLGELEGT 01.12.2026 (Jan: Stufe 3/4 sind Auftragsverarbeitung, keine Fahrer-Wahl) — keine Route mehr (main.tsx).
// Federation: Notfall-Anmeldung /federation/notfall — Heimat nicht erreichbar, Stufe 3 vorhanden.
// Der Browser packt den Schluessel mit der Passphrase aus und beantwortet das Raetsel; die Passphrase verlaesst ihn nie.
import { useEffect, useState } from "react";
import { Card, Button } from "../components/ui";
import { setToken } from "../lib/api";
import { fedGet, fedPost } from "./fed";
import { privatAuspacken, raetselLoesen, Verpackt } from "./krypto";
import { useFedDe } from "./transparenz";

// Texte Deutsch/Englisch (21.11.2026), Umschaltung wie transparenz.useFedDe — sehen auch normale Fahrer
const T = {
  de: {
    titel: "Notfall-Anmeldung",
    intro: "Deine Heimat-Instanz ist nicht erreichbar? Wenn du dort ein verschlüsseltes Backup (Stufe 3) bei dieser Instanz eingeschaltet hast, meldest du dich hier mit deiner Notfall-Kennung und deiner Backup-Passphrase an. Die Kennung hast du beim Anlegen des Backups bekommen; die Passphrase verlässt deinen Browser nicht.",
    kennung: "Notfall-Kennung (XXXX-XXXX-…)",
    pass: "Backup-Passphrase",
    pruefe: "prüfe …",
    anmelden: "Anmelden",
    spiegel: "Mit Spiegel (Stufe 4)",
    spiegelText: "Hast du hier einen Spiegel eingeschaltet, meldest du dich mit deiner E-Mail und deinem Passwort von der Heimat an.",
    mail: "E-Mail",
    pw: "Passwort der Heimat",
  },
  en: {
    titel: "Emergency login",
    intro: "Your home server can't be reached? If you switched on an encrypted backup (level 3) on this server there, you can log in here with your emergency code and your backup passphrase. You got the code when you set up the backup; your passphrase never leaves your browser.",
    kennung: "Emergency code (XXXX-XXXX-…)",
    pass: "Backup passphrase",
    pruefe: "checking …",
    anmelden: "Log in",
    spiegel: "With a mirror (level 4)",
    spiegelText: "If you switched on a mirror here, log in with the email address and password of your home server.",
    mail: "Email",
    pw: "Password of your home server",
  },
};

export default function FedNotfall() {
  const t = useFedDe() ? T.de : T.en;
  const [heimaten, setHeimaten] = useState<{ instanz: string }[]>([]);
  const [heimat, setHeimat] = useState(""), [kennung, setKennung] = useState(""), [pass, setPass] = useState("");
  const [busy, setBusy] = useState(false), [fehler, setFehler] = useState<string | null>(null);
  useEffect(() => { fedGet<{ instanz: string }[]>("/api/fed/heimaten").then((h) => { setHeimaten(h); if (h[0]) setHeimat(h[0].instanz); }).catch(() => {}); }, []);
  async function los() {
    setBusy(true); setFehler(null);
    try {
      const s = await fedPost<{ raetsel: string; privat_verpackt: Verpackt; ticket: string }>("/api/fed/notfall/start", { heimat, kennung });
      const privat = await privatAuspacken(s.privat_verpackt, pass);
      const antwort = await raetselLoesen(privat, s.raetsel);
      const r = await fedPost<{ token: string }>("/api/fed/notfall/beweis", { ticket: s.ticket, antwort });
      setToken(r.token);
      window.location.replace("/");
    } catch (e: any) { setFehler(e.message); setBusy(false); }
  }
  const [mail, setMail] = useState(""), [pw, setPw] = useState("");
  async function spiegelLogin() {
    setBusy(true); setFehler(null);
    try {
      const r = await fedPost<{ token: string }>("/api/fed/spiegel/login", { heimat, email: mail, password: pw });
      setToken(r.token);
      window.location.replace("/");
    } catch (e: any) { setFehler(e.message); setBusy(false); }
  }
  return (
    <Card className="mx-auto max-w-md p-6">
      <h2 className="text-xl font-bold">{t.titel}</h2>
      <p className="mt-1 text-sm">{t.intro}</p>
      <div className="mt-3 grid gap-2 text-sm">
        <select className="rounded bg-slate-800 px-2 py-1" value={heimat} onChange={(e) => setHeimat(e.target.value)}>
          {heimaten.map((h) => <option key={h.instanz} value={h.instanz}>{h.instanz}</option>)}
        </select>
        <input className="rounded bg-slate-800 px-2 py-1 font-mono" placeholder={t.kennung} value={kennung} onChange={(e) => setKennung(e.target.value)} autoComplete="off" />
        <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={t.pass} value={pass} onChange={(e) => setPass(e.target.value)} />
        <Button onClick={los} disabled={busy || kennung.length < 20 || !pass}>{busy ? t.pruefe : t.anmelden}</Button>
        {fehler && <p className="font-semibold text-red-500">{fehler}</p>}
      </div>
      <h3 className="mt-6 font-bold">{t.spiegel}</h3>
      <p className="mt-1 text-sm">{t.spiegelText}</p>
      <div className="mt-2 grid gap-2 text-sm">
        <input className="rounded bg-slate-800 px-2 py-1" placeholder={t.mail} value={mail} onChange={(e) => setMail(e.target.value)} />
        <input type="password" className="rounded bg-slate-800 px-2 py-1" placeholder={t.pw} value={pw} onChange={(e) => setPw(e.target.value)} />
        <Button variant="secondary" onClick={spiegelLogin} disabled={busy || !mail || !pw}>{t.anmelden}</Button>
      </div>
    </Card>
  );
}
