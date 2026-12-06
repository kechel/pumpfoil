// Federation: Zustimmungsseite auf der HEIMAT-Instanz (/federation/anmelden?ziel=&state=).
// Ein Partner moechte den Nutzer anmelden; hier — und nur hier — entscheidet er. Danach springt die Seite mit einer
// signierten, 2 Minuten gueltigen Bestaetigung zum Partner zurueck (s. server/app/federation/anmeldung.py).
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { getToken } from "../lib/api";
import { Card, Button, Spinner } from "../components/ui";
import { fedGet, fedPost } from "./fed";
import { UebersetzungHinweis, useFt } from "./i18n";

type Info = { ziel: string; ziel_url: string; name: string | null; heimat: string };

export default function FedAnmelden() {
  const ft = useFt();
  const [sp] = useSearchParams();
  const ziel = sp.get("ziel") || "";
  const state = sp.get("state") || "";
  const [info, setInfo] = useState<Info | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!getToken()) {
      const zurueck = encodeURIComponent(window.location.pathname + window.location.search);
      window.location.replace(`/login?next=${zurueck}`);
      return;
    }
    if (ziel) fedGet<Info>(`/api/fed/anmelden/info?ziel=${encodeURIComponent(ziel)}`).then(setInfo)
      .catch((e) => setFehler(String(e.message || e)));
  }, [ziel]);

  if (!ziel || !state) return <Card className="p-6"><p className="font-semibold">{ft("fed.kaputt")}</p></Card>;
  if (fehler) return <Card className="p-6"><p className="font-semibold text-red-500">{fehler}</p></Card>;
  if (!info) return <Spinner />;

  async function erlauben() {
    setBusy(true);
    try {
      const r = await fedPost<{ weiter: string }>("/api/fed/anmelden/bestaetigen", { ziel, state });
      window.location.replace(r.weiter);
    } catch (e) {
      setFehler(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  return (
    <Card className="mx-auto max-w-md p-6">
      <h2 className="mb-3 text-xl font-bold">{ft("fed.zustimmTitel", { ziel: info.ziel })}</h2>
      <p className="mb-2">{ft("fed.zustimmText", { ziel: info.ziel, heimat: info.heimat })}</p>
      <p className="mb-5 text-sm">{ft("fed.zustimmWas", { ziel: info.ziel, heimat: info.heimat })}</p>
      <UebersetzungHinweis className="-mt-3 mb-5 text-xs text-slate-400" />
      <div className="flex gap-3">
        <Button onClick={erlauben} disabled={busy}>{ft("fed.erlauben")}</Button>
        <Button variant="ghost" onClick={() => window.location.replace("/")} disabled={busy}>{ft("fed.abbrechen")}</Button>
      </div>
    </Card>
  );
}
