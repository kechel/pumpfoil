import { useEffect, useState } from "react";
import { api, AusruestungEintrag, AusruestungTyp } from "../lib/api";
import { Button, Card } from "./ui";
import { EditIcon } from "./Icons";
import { useT } from "../i18n";
import { ausruestungLabel } from "./AusruestungWahl";

// Reiter „Wing, Kite & mehr" unter Ausruestung (28.11.2026): die eigene Liste pflegen. Feste Typen (Jan: „feste kurze
// Liste der Typen inkl. Sonstiges"), Name frei, Groesse in m² nur bei Wing/Kite/Parawing/Segel. Keine Vorschlaege.
type Form = { typ: AusruestungTyp; name: string; groesse: string };
const LEER: Form = { typ: "wing", name: "", groesse: "" };

// Typen mit eigenem Reiter unter Ausruestung (Jan 01.12.2026: „fuselage & tail machen wir auch als eigenes tab oben weil
// das auch pumpfoil spezifisch ist") — im Reiter „Wing, Kite & mehr" nicht waehlbar und nicht gelistet.
export const EIGENER_REITER: AusruestungTyp[] = ["rumpf"];

export function AusruestungListe({ nur }: { nur?: AusruestungTyp } = {}) {
  const t = useT();
  const [alleTypen, setTypen] = useState<{ id: AusruestungTyp; einheit: string | null }[]>([]);
  const [alleListe, setListe] = useState<AusruestungEintrag[]>([]);
  const passt = (typ: AusruestungTyp) => (nur ? typ === nur : !EIGENER_REITER.includes(typ));
  const typen = alleTypen.filter((x) => passt(x.id));
  const liste = alleListe.filter((a) => passt(a.typ));
  const leer: Form = { ...LEER, typ: nur ?? LEER.typ };
  const [neu, setNeu] = useState<Form>(leer);
  const [edit, setEdit] = useState<(Form & { id: number }) | null>(null);
  useEffect(() => {
    api.ausruestung().then((d) => { setTypen(d.typen); setListe(d.eintraege); }).catch(() => {});
  }, []);
  const mitGroesse = (typ: AusruestungTyp) => typen.find((x) => x.id === typ)?.einheit != null;
  const zahl = (s: string) => (s.trim() === "" ? null : Number(s.replace(",", ".")));
  const sortiert = (l: AusruestungEintrag[]) => [...l].sort((a, b) =>
    typen.findIndex((x) => x.id === a.typ) - typen.findIndex((x) => x.id === b.typ) || a.name.localeCompare(b.name));

  function anlegen() {
    if (!neu.name.trim()) return;
    api.ausruestungAnlegen({ typ: neu.typ, name: neu.name.trim(), groesse: mitGroesse(neu.typ) ? zahl(neu.groesse) : null })
      .then((a) => { setListe((l) => [...l, a]); setNeu({ ...leer, typ: neu.typ }); }).catch(() => {});
  }
  function speichern() {
    if (!edit || !edit.name.trim()) return;
    api.ausruestungAendern(edit.id, { typ: edit.typ, name: edit.name.trim(), groesse: mitGroesse(edit.typ) ? zahl(edit.groesse) : null })
      .then((a) => { setListe((l) => l.map((x) => (x.id === a.id ? a : x))); setEdit(null); }).catch(() => {});
  }
  function loeschen(id: number) {
    if (!confirm(t("ausr.delConfirm"))) return;
    api.ausruestungLoeschen(id).then(() => setListe((l) => l.filter((x) => x.id !== id))).catch(() => {});
  }
  const feld = "rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100";
  const felder = (f: Form, setF: (f: Form) => void, enter: () => void) => (
    <>
      {!nur && (
        <select value={f.typ} onChange={(e) => setF({ ...f, typ: e.target.value as AusruestungTyp })} className={feld}
          aria-label={t("ausr.typ")}>
          {typen.map((x) => <option key={x.id} value={x.id}>{t(`ausr.typ.${x.id}`)}</option>)}
        </select>
      )}
      <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder={t("ausr.namePlaceholder")}
        onKeyDown={(e) => { if (e.key === "Enter") enter(); }} className={`min-w-[10rem] flex-1 ${feld}`} />
      {mitGroesse(f.typ) && (
        <input value={f.groesse} onChange={(e) => setF({ ...f, groesse: e.target.value })} inputMode="decimal"
          placeholder={t("ausr.groessePlaceholder")} onKeyDown={(e) => { if (e.key === "Enter") enter(); }} className={`w-28 ${feld}`} />
      )}
    </>
  );
  return (
    <Card className="mb-4 p-4">
      <h3 className="mb-1 font-semibold">{nur ? t(`ausr.typ.${nur}`) : t("ausr.titel")}</h3>
      <p className="mb-3 text-sm text-slate-400">{nur ? t(`ausr.desc.${nur}`) : t("ausr.desc")}</p>
      <div className="mb-3 space-y-2">
        {liste.length === 0 && <span className="text-sm text-slate-500">{t("setup.emptyList")}</span>}
        {sortiert(liste).map((a) => edit?.id === a.id ? (
          <div key={a.id} className="flex flex-wrap items-center gap-2 rounded-xl border border-brand-500 bg-brand-500/5 px-3 py-2">
            {felder(edit, (f) => setEdit({ ...f, id: a.id }), speichern)}
            <button onClick={() => setEdit(null)} className="rounded-lg px-2.5 py-1.5 text-sm text-slate-300 hover:bg-slate-800">
              {t("common.cancel")}
            </button>
            <Button onClick={speichern} className="text-sm">{t("common.save")}</Button>
          </div>
        ) : (
          <div key={a.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-700 bg-slate-900/50 px-3 py-2">
            <div className="min-w-0">
              <div className="text-sm font-medium text-slate-100">{ausruestungLabel(a)}</div>
              {!nur && <div className="text-sm text-slate-400">{t(`ausr.typ.${a.typ}`)}</div>}
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <button onClick={() => setEdit({ id: a.id, typ: a.typ, name: a.name, groesse: a.groesse == null ? "" : String(a.groesse) })}
                title={t("ausr.edit")} aria-label={t("ausr.edit")} className="rounded-lg px-2 py-1.5 text-slate-400 hover:text-slate-200">
                <EditIcon className="h-4 w-4" />
              </button>
              <button onClick={() => loeschen(a.id)}
                className="rounded-lg bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700">
                {t("common.deleteLower")}
              </button>
            </div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {felder(neu, setNeu, anlegen)}
        <Button onClick={anlegen} className="text-sm">{t("setup.addValue")}</Button>
      </div>
    </Card>
  );
}
