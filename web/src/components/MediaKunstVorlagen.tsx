// Media-Reiter „Kunst" (docs/MEDIA.md Teil C, Jan 29.11.2026): Einstellungen unter freiem Namen speichern, in der
// Community teilen und auf Knopfdruck laden — wie die Musik-Mixe (MediaMixe.tsx). Eine Vorlage enthaelt keine
// Laufdaten. Server: api/kunstvorlagen.py (prueft jede Einstellung).

import { useEffect, useState } from "react";
import { useT } from "../i18n";
import { api, type MusikMixOut } from "../lib/api";
import { KUNST_DEFAULT, type KunstCfg } from "../lib/media/kunst";
import { TrashIcon } from "./Icons";

/** Die freie Drehung je Lauf gehoert zur Session, nicht in eine (teilbare) Vorlage. */
function ohneDrehung<T extends Partial<KunstCfg>>(k: T): T {
  const { drehung: _weg, ...rest } = k;   // eslint-disable-line @typescript-eslint/no-unused-vars
  return rest as T;
}

export function MediaKunstVorlagen({ kunst, setKunst, setBasis }: {
  kunst: KunstCfg; setKunst: (k: KunstCfg) => void;
  /** geladene FREMDE Vorlage (fuer den Export-Zaehler), null = eigene/keine */
  setBasis: (id: number | null) => void;
}) {
  const t = useT();
  const [meine, setMeine] = useState<MusikMixOut[]>([]);
  const [community, setCommunity] = useState<MusikMixOut[]>([]);
  const [aktiv, setAktiv] = useState<MusikMixOut | null>(null);
  const [name, setName] = useState("");
  const [teilen, setTeilen] = useState(false);
  const [offen, setOffen] = useState<"" | "meine" | "community">("");
  const [fehler, setFehler] = useState<string | null>(null);
  const [gespeichert, setGespeichert] = useState(false);

  const neuLaden = () => {
    api.kunstVorlagen().then((r) => setMeine(Array.isArray(r) ? r : [])).catch(() => {});
    api.kunstVorlagenCommunity().then((r) => setCommunity(Array.isArray(r) ? r : [])).catch(() => {});
  };
  useEffect(neuLaden, []);

  const speichern = async (alsNeu: boolean) => {
    setFehler(null);
    const n = name.trim();
    if (!n) { setFehler(t("media.mix.nameMissing")); return; }
    try {
      let v = aktiv && !alsNeu ? await api.kunstVorlageAendern(aktiv.id, n, ohneDrehung(kunst)) : await api.kunstVorlageSpeichern(n, ohneDrehung(kunst), teilen);
      if (aktiv && !alsNeu && v.published !== teilen) v = await api.kunstVorlageTeilen(v.id, teilen);
      setAktiv(v);
      setGespeichert(true);
      window.setTimeout(() => setGespeichert(false), 2000);
      neuLaden();
    } catch (e: any) { setFehler(String(e?.message ?? e)); }
  };

  const laden = (v: MusikMixOut) => {
    // Fehlende Felder (aeltere Vorlagen) mit Standardwerten auffuellen.
    setKunst({ ...KUNST_DEFAULT, ...ohneDrehung(v.cfg ?? {}), drehung: kunst.drehung });   // Drehung bleibt beim Lauf
    if (v.eigen) { setAktiv(v); setName(v.name); setTeilen(v.published); setBasis(null); }
    else { setAktiv(null); setName(v.name); setTeilen(false); setBasis(v.id); api.kunstVorlageGeladen(v.id).catch(() => {}); }
    setOffen("");
  };

  const zeile = (v: MusikMixOut, eigeneListe: boolean) => (
    <li key={v.id} className="flex flex-wrap items-center gap-2 py-1.5 text-sm">
      <span className="min-w-0 flex-1 truncate text-slate-200">
        {v.name}
        {!eigeneListe && v.author && <span className="text-slate-400"> · {v.author}</span>}
        {eigeneListe && v.published && <span className="ml-1 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">{t("media.mix.shared")}</span>}
        {v.exportiert > 0 && <span className="text-xs text-slate-400"> · {t("media.mix.exports", { n: String(v.exportiert) })}</span>}
        {v.geladen > 0 && <span className="text-xs text-slate-400"> · {t("media.mix.loads", { n: String(v.geladen) })}</span>}
      </span>
      <button className="rounded-lg bg-brand-500 px-2.5 py-1 text-xs font-semibold text-slate-950 hover:bg-brand-400" onClick={() => laden(v)}>
        {t("media.mix.load")}
      </button>
      {eigeneListe && (
        <>
          <button className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-700"
            onClick={() => api.kunstVorlageTeilen(v.id, !v.published).then(neuLaden).catch(() => {})}>
            {v.published ? t("media.mix.unshare") : t("media.mix.share")}
          </button>
          <button className="rounded-lg bg-slate-800 px-2 py-1 text-slate-300 hover:bg-slate-700" title={t("media.v.delete")}
            onClick={() => {
              if (!window.confirm(t("media.art.preset.deleteConfirm", { name: v.name }))) return;
              api.kunstVorlageLoeschen(v.id).then(() => { if (aktiv?.id === v.id) setAktiv(null); neuLaden(); }).catch(() => {});
            }}><TrashIcon className="h-4 w-4" /></button>
        </>
      )}
    </li>
  );

  return (
    <div className="space-y-2 rounded-xl border border-slate-800 p-3">
      <div className="text-sm font-semibold">{t("media.art.preset.title")}</div>
      <div className="flex flex-wrap items-center gap-2">
        <input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder={t("media.art.preset.namePlaceholder")}
          className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100" />
        <button className="rounded-lg bg-brand-500 px-3 py-1 text-sm font-semibold text-slate-950 hover:bg-brand-400" onClick={() => speichern(false)}>
          {gespeichert ? t("media.mix.saved") : t("media.mix.save")}
        </button>
        {aktiv && (
          <button className="rounded-lg bg-slate-800 px-3 py-1 text-sm text-slate-300 hover:bg-slate-700" onClick={() => speichern(true)}>
            {t("media.art.preset.saveNew")}
          </button>
        )}
      </div>
      <label className="flex items-center gap-2 text-xs text-slate-300">
        <input type="checkbox" checked={teilen} onChange={(e) => setTeilen(e.target.checked)} className="accent-brand-400" />
        {t("media.art.preset.shareCheckbox")}
      </label>
      {fehler && <p className="text-xs text-red-700 dark:text-red-300">{fehler}</p>}
      <div className="flex flex-wrap gap-2">
        <button className={`rounded-lg px-2.5 py-1 text-xs ${offen === "meine" ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}
          onClick={() => setOffen(offen === "meine" ? "" : "meine")}>{t("media.art.preset.mine", { n: String(meine.length) })}</button>
        <button className={`rounded-lg px-2.5 py-1 text-xs ${offen === "community" ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}
          onClick={() => setOffen(offen === "community" ? "" : "community")}>{t("media.art.preset.community", { n: String(community.length) })}</button>
      </div>
      {offen === "meine" && (meine.length
        ? <ul className="divide-y divide-slate-800">{meine.map((v) => zeile(v, true))}</ul>
        : <p className="text-xs text-slate-400">{t("media.mix.noneMine")}</p>)}
      {offen === "community" && (community.length
        ? <ul className="divide-y divide-slate-800">{community.map((v) => zeile(v, false))}</ul>
        : <p className="text-xs text-slate-400">{t("media.art.preset.noneCommunity")}</p>)}
    </div>
  );
}
