// Einstellungen des Media-Reiters „Kunst" (lib/media/kunst.ts, Jan 29.11.2026).
import { useT } from "../i18n";
import {
  KUNST_GRUENDE, KUNST_STILE, KUNST_VORLAGEN, type KunstCfg, type KunstForm, type KunstRichtung,
} from "../lib/media/kunst";

function Knopf({ an, onClick, children }: { an: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick}
      className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${an ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`}>
      {children}
    </button>
  );
}

function Regler({ label, wert, min, max, step, onChange, anzeige }: {
  label: string; wert: number; min: number; max: number; step: number; onChange: (v: number) => void; anzeige?: string;
}) {
  return (
    <label className="flex items-center gap-3 text-sm text-slate-300">
      <span className="w-32 shrink-0">{label}</span>
      <input type="range" min={min} max={max} step={step} value={wert} onChange={(e) => onChange(Number(e.target.value))}
        className="flex-1 accent-brand-400" />
      <span className="w-12 text-right text-xs tabular-nums text-slate-400">{anzeige ?? `${Math.round(wert * 100)} %`}</span>
    </label>
  );
}

export function MediaKunst({ kunst, setKunst, hatPuls, hatPumps, hatCarves, mehrere }: {
  kunst: KunstCfg; setKunst: (k: KunstCfg) => void;
  hatPuls: boolean; hatPumps: boolean; hatCarves: boolean; mehrere: boolean;
}) {
  const t = useT();
  const set = (p: Partial<KunstCfg>) => setKunst({ ...kunst, ...p });
  const zeile = "flex flex-wrap items-center gap-2 text-sm text-slate-300";
  return (
    <>
      <div className="space-y-3">
        <div className={zeile}>
          <span className="w-20">{t("media.art.style")}</span>
          {KUNST_STILE.map((s) => (
            <Knopf key={s} an={kunst.stil === s} onClick={() => set({ stil: s, ...KUNST_VORLAGEN[s] })}>{t(`media.art.style.${s}`)}</Knopf>
          ))}
        </div>
        <div className={zeile}>
          <span className="w-20">{t("media.art.ground")}</span>
          {KUNST_GRUENDE.map((g) => <Knopf key={g} an={kunst.grund === g} onClick={() => set({ grund: g })}>{t(`media.art.ground.${g}`)}</Knopf>)}
        </div>
        {kunst.stil !== "tusche" && (
          <div className={zeile}>
            <span className="w-20">{t("media.art.color")}</span>
            <Knopf an={kunst.farbe === "speed"} onClick={() => set({ farbe: "speed" })}>{t("share.color.speed")}</Knopf>
            {hatPuls && <Knopf an={kunst.farbe === "hr"} onClick={() => set({ farbe: "hr" })}>{t("share.color.hr")}</Knopf>}
            {hatPumps && <Knopf an={kunst.farbe === "pump"} onClick={() => set({ farbe: "pump" })}>{t("media.el.pumprate")}</Knopf>}
            {mehrere && <Knopf an={kunst.farbe === "fahrer"} onClick={() => set({ farbe: "fahrer" })}>{t("media.art.color.rider")}</Knopf>}
          </div>
        )}
      </div>

      <div className="space-y-2">
        <div className="text-sm font-semibold">{t("media.art.brush")}</div>
        <Regler label={t("media.art.width")} wert={kunst.breite} min={0.4} max={3} step={0.1} onChange={(v) => set({ breite: v })} anzeige={`${kunst.breite.toFixed(1)}×`} />
        <Regler label={t("media.art.opacity")} wert={kunst.deckkraft} min={0.1} max={1} step={0.05} onChange={(v) => set({ deckkraft: v })} />
        <div className="flex flex-col gap-1.5 pt-1 text-sm text-slate-300">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={kunst.breiteTempo} onChange={(e) => set({ breiteTempo: e.target.checked })} className="accent-brand-400" />
            {t("media.art.widthSpeed")}
          </label>
          {hatPumps && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={kunst.klecks} onChange={(e) => set({ klecks: e.target.checked })} className="accent-brand-400" />
              {t("media.art.blots")}
            </label>
          )}
          {hatPuls && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={kunst.puls} onChange={(e) => set({ puls: e.target.checked })} className="accent-brand-400" />
              {t("media.art.pulse")}
            </label>
          )}
          {hatCarves && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={kunst.spritzer} onChange={(e) => set({ spritzer: e.target.checked })} className="accent-brand-400" />
              {t("media.art.splash")}
            </label>
          )}
        </div>
      </div>

      <div className="space-y-2">
        <div className="text-sm font-semibold">{t("media.art.paint")}</div>
        <Regler label={t("media.art.wet")} wert={kunst.waessrig} min={0} max={1} step={0.05} onChange={(v) => set({ waessrig: v })} />
        <Regler label={t("media.art.dripsTrack")} wert={kunst.tropfenSpur} min={0} max={1} step={0.05} onChange={(v) => set({ tropfenSpur: v })} />
        {hatPumps && kunst.klecks && (
          <Regler label={t("media.art.dripsPump")} wert={kunst.tropfenPump} min={0} max={1} step={0.05} onChange={(v) => set({ tropfenPump: v })} />
        )}
        <Regler label={t("media.art.flow")} wert={kunst.fluss} min={0} max={1} step={0.05} onChange={(v) => set({ fluss: v })} />
        <Regler label={t("media.art.dry")} wert={kunst.trocknen} min={1} max={20} step={0.5} onChange={(v) => set({ trocknen: v })} anzeige={`${kunst.trocknen} s`} />
        <Regler label={t("media.art.fade")} wert={kunst.verblassen} min={0} max={1} step={0.05} onChange={(v) => set({ verblassen: v })} />
        <div className={zeile}>
          <span className="w-32">{t("media.art.dir")}</span>
          {(["unten", "oben", "links", "rechts", "aus"] as KunstRichtung[]).map((r) => (
            <Knopf key={r} an={kunst.richtung === r} onClick={() => set({ richtung: r })}>{t(`media.art.dir.${r}`)}</Knopf>
          ))}
        </div>
      </div>

      <div className="space-y-2">
        <div className={zeile}>
          <span className="w-20">{t("media.art.form")}</span>
          {(["normal", "spiegel", "kaleido4", "kaleido6"] as KunstForm[]).map((f) => (
            <Knopf key={f} an={kunst.form === f} onClick={() => set({ form: f })}>{t(`media.art.form.${f}`)}</Knopf>
          ))}
        </div>
        <button onClick={() => set({ seed: (kunst.seed % 9999) + 1 })}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-700">
          {t("media.art.seed")}
        </button>
      </div>
    </>
  );
}
