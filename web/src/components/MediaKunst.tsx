// Einstellungen des Media-Reiters „Kunst" (lib/media/kunst.ts, Jan 29.11.2026).
import { useT } from "../i18n";
import {
  KUNST_DEFAULT, KUNST_GRUENDE, KUNST_STILE, KUNST_VORLAGEN, type KunstCfg, type KunstForm, type KunstRichtung, type KunstVerlaufQuelle,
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

/** `windGrad`: undefined = laedt, null = kein Wind fuer diese Session; `wellenGrad`: nur bei erkannten Wellen. */
export function MediaKunst({ kunst, setKunst, hatPuls, hatPumps, hatCarves, fahrerListe, windGrad, wellenGrad }: {
  kunst: KunstCfg; setKunst: (k: KunstCfg) => void;
  hatPuls: boolean; hatPumps: boolean; hatCarves: boolean;
  fahrerListe: { nr: number; name: string }[]; windGrad: number | null | undefined; wellenGrad: number | null;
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
            {<Knopf an={kunst.farbe === "fahrer"} onClick={() => set({ farbe: "fahrer" })}>{t("media.art.color.rider")}</Knopf>}
          </div>
        )}
        {/* Eigene Farbe je Fahrer (Jan 29.11.2026), zusaetzlich aus den Daten veraenderbar: Spektrum ab der Farbe oder
            Verlauf zu einer zweiten Farbe. */}
        {kunst.stil !== "tusche" && kunst.farbe === "fahrer" && (() => {
          const f1 = KUNST_DEFAULT.fahrerFarben.map((d, i) => kunst.fahrerFarben?.[i] ?? d);
          const f2 = KUNST_DEFAULT.fahrerFarben2.map((d, i) => kunst.fahrerFarben2?.[i] ?? d);
          const zweite = kunst.verlaufQuelle !== "aus" && kunst.verlaufArt === "zweite";
          const waehler = (wert: string, name: string, neu: (v: string) => void) => (
            <input type="color" value={wert} aria-label={name} onChange={(e) => neu(e.target.value)}
              className="h-7 w-9 cursor-pointer rounded border border-slate-700 bg-transparent p-0" />
          );
          return (
            <div className="space-y-3 rounded-lg bg-slate-800/50 p-3">
              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-slate-300">
                {fahrerListe.map(({ nr, name }) => (
                  <span key={nr} className="flex items-center gap-1.5">
                    {waehler(f1[nr - 1], name, (v) => { const f = f1.slice(); f[nr - 1] = v; set({ fahrerFarben: f }); })}
                    {zweite && <>
                      <span className="text-slate-500">→</span>
                      {waehler(f2[nr - 1], `${name} 2`, (v) => { const f = f2.slice(); f[nr - 1] = v; set({ fahrerFarben2: f }); })}
                    </>}
                    <span className="max-w-32 truncate">{name}</span>
                  </span>
                ))}
              </div>
              <div className={zeile}>
                <span className="w-28">{t("media.art.vary")}</span>
                {(["aus", "speed", "hr", "pump", "strecke"] as KunstVerlaufQuelle[])
                  .filter((q) => !(q === "hr" && !hatPuls) && !(q === "pump" && !hatPumps))
                  .map((q) => <Knopf key={q} an={kunst.verlaufQuelle === q} onClick={() => set({ verlaufQuelle: q })}>{t(`media.art.vary.${q}`)}</Knopf>)}
              </div>
              {kunst.verlaufQuelle !== "aus" && (
                <div className={zeile}>
                  <span className="w-28" />
                  <Knopf an={kunst.verlaufArt === "zweite"} onClick={() => set({ verlaufArt: "zweite" })}>{t("media.art.vary.second")}</Knopf>
                  <Knopf an={kunst.verlaufArt === "spektrum"} onClick={() => set({ verlaufArt: "spektrum" })}>{t("media.art.vary.spectrum")}</Knopf>
                </div>
              )}
              {kunst.verlaufQuelle !== "aus" && kunst.verlaufArt === "spektrum" && (
                <Regler label={t("media.art.vary.span")} wert={kunst.verlaufSpanne} min={10} max={360} step={10}
                  onChange={(v) => set({ verlaufSpanne: v })} anzeige={`${kunst.verlaufSpanne}°`} />
              )}
            </div>
          );
        })()}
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
        <Regler label={t("media.art.smear")} wert={kunst.schmieren ?? 0} min={0} max={1} step={0.05} onChange={(v) => set({ schmieren: v })} />
        <Regler label={t("media.art.sheet")} wert={kunst.flaeche ?? 0} min={0} max={1} step={0.05} onChange={(v) => set({ flaeche: v })} />
        <Regler label={t("media.art.dripsTrack")} wert={kunst.tropfenSpur} min={0} max={1} step={0.05} onChange={(v) => set({ tropfenSpur: v })} />
        {kunst.tropfenSpur > 0 && (
          <Regler label={t("media.art.dripsThick")} wert={kunst.dickeSpur ?? 1} min={0.3} max={3} step={0.1}
            onChange={(v) => set({ dickeSpur: v })} anzeige={`${(kunst.dickeSpur ?? 1).toFixed(1)}×`} />
        )}
        {hatPumps && kunst.klecks && (
          <Regler label={t("media.art.dripsPump")} wert={kunst.tropfenPump} min={0} max={1} step={0.05} onChange={(v) => set({ tropfenPump: v })} />
        )}
        {hatPumps && kunst.klecks && kunst.tropfenPump > 0 && (
          <Regler label={t("media.art.dripsThick")} wert={kunst.dickePump ?? 1} min={0.3} max={3} step={0.1}
            onChange={(v) => set({ dickePump: v })} anzeige={`${(kunst.dickePump ?? 1).toFixed(1)}×`} />
        )}
        <Regler label={t("media.art.flow")} wert={kunst.fluss} min={0} max={1} step={0.05} onChange={(v) => set({ fluss: v })} />
        <Regler label={t("media.art.dry")} wert={kunst.trocknen} min={1} max={20} step={0.5} onChange={(v) => set({ trocknen: v })} anzeige={`${kunst.trocknen} s`} />
        <Regler label={t("media.art.fade")} wert={kunst.verblassen} min={0} max={1} step={0.05} onChange={(v) => set({ verblassen: v })} />
        <Regler label={t("media.art.fadeDrips")} wert={kunst.verblassenTropfen ?? 0} min={0} max={1} step={0.05} onChange={(v) => set({ verblassenTropfen: v })} />
        {(kunst.verblassenTropfen ?? 0) > 0 && (
          <div className={zeile}>
            <span className="w-32" />
            <Knopf an={kunst.tropfenFade !== "alter"} onClick={() => set({ tropfenFade: "ursprung" })}>{t("media.art.fadeDrips.origin")}</Knopf>
            <Knopf an={kunst.tropfenFade === "alter"} onClick={() => set({ tropfenFade: "alter" })}>{t("media.art.fadeDrips.age")}</Knopf>
          </div>
        )}
        <div className={zeile}>
          <span className="w-32">{t("media.art.dir")}</span>
          {(["unten", "oben", "links", "rechts", "aussen", "wind", "wellen", "aus"] as KunstRichtung[])
            .filter((r) => !(r === "wellen" && wellenGrad == null) && !(r === "wind" && windGrad === null && kunst.richtung !== "wind"))
            .map((r) => (
              <Knopf key={r} an={kunst.richtung === r} onClick={() => set({ richtung: r })}>{t(`media.art.dir.${r}`)}</Knopf>
            ))}
        </div>
        {kunst.richtung !== "unten" && kunst.richtung !== "aus" && (
          <Regler label={t("media.art.gravity")} wert={kunst.schwere ?? 0} min={0} max={1} step={0.05} onChange={(v) => set({ schwere: v })} />
        )}
        {kunst.richtung === "aussen" && <p className="text-xs text-slate-400">{t("media.art.dir.aussenHint")}</p>}
        {kunst.richtung === "wind" && (
          <p className="text-xs text-slate-400">
            {windGrad == null ? t(windGrad === null ? "media.art.dir.windNone" : "media.music.loading") : t("media.art.dir.windHint")}
          </p>
        )}
        {kunst.richtung === "wellen" && <p className="text-xs text-slate-400">{t("media.art.dir.wellenHint")}</p>}
      </div>

      {/* Freie Drehung je Lauf (Jan 02.12.2026, wie im Advents-Event: Regler + −90/−15/+15/+90) */}
      <div className="space-y-2">
        <div className="text-sm font-semibold">{t("media.art.rotate")}</div>
        {fahrerListe.map(({ nr, name }) => {
          const dreh = kunst.drehung ?? [0, 0, 0, 0];
          const g = (((dreh[nr - 1] ?? 0) % 360) + 360) % 360;
          const setze = (v: number) => { const d = [0, 1, 2, 3].map((i) => dreh[i] ?? 0); d[nr - 1] = ((v % 360) + 360) % 360; set({ drehung: d }); };
          return (
            <div key={nr} className="space-y-1">
              <label className="block text-sm text-slate-300">
                {fahrerListe.length > 1 ? `${name} · ` : ""}{t("kunst.drehung", { grad: String(g) })}
                <input type="range" min={0} max={359} value={g} className="w-full" onChange={(e) => setze(Number(e.target.value))} />
              </label>
              <div className="flex flex-wrap gap-2">
                {[-90, -15, 15, 90].map((d) => (
                  <button key={d} type="button" onClick={() => setze(g + d)}
                    className="rounded-lg bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700">{d > 0 ? `+${d}°` : `${d}°`}</button>
                ))}
                {g !== 0 && <button type="button" onClick={() => setze(0)}
                  className="rounded-lg bg-slate-800 px-2 py-1 text-xs text-slate-200 hover:bg-slate-700">0°</button>}
              </div>
            </div>
          );
        })}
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
