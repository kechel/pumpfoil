// Media-Ansicht, Musik (docs/MEDIA.md, Jan 24.11.2026): frei kombinierbare Stimmen — je Stimme Instrument, Muster,
// wann sie spielt und welche Daten Tonhoehe, Lautstaerke, Klangfarbe, Dichte und Richtung steuern. Dieselben Daten
// duerfen mehrere Stimmen steuern. Vorlagen (die frueheren Stile) laden eine fertige Liste.

import { useT } from "../i18n";
import { CopyIcon, HeadphonesIcon, MuteIcon, TrashIcon } from "./Icons";
import {
  ABS, BPM, DICHTE_Q, EUKLID, FARBE_Q, FOLGEN, INTENS_Q, KIT_MUSTER, KITS, LAUT_Q, MUSTER, SAMPLES, SKALA, SKALEN, STILE,
  SYNTHS, TONARTEN, TON_Q, WANN, neueStimme, vorlage, type MusikCfg, type Stimme, type Verfuegbar,
} from "../lib/media/musik";

const SEL = "min-w-0 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

/** Regler 0..1 fuer die Klang-Zusaetze (28.11.2026); 0 = aus. */
function Regler({ label, wert, onWert }: { label: string; wert: number | undefined; onWert: (x: number) => void }) {
  return (
    <label className="flex items-center gap-2 text-xs text-slate-400">
      <span className="w-24 shrink-0">{label}</span>
      <input type="range" min={0} max={1} step={0.05} value={wert ?? 0} onChange={(e) => onWert(Number(e.target.value))}
        className="min-w-0 flex-1 accent-brand-400" />
      <span className="w-8 text-right tabular-nums">{wert ? Math.round(wert * 100) : "–"}</span>
    </label>
  );
}

function Feld({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block min-w-0 text-xs text-slate-400">
      {label}
      <div className="mt-0.5">{children}</div>
    </label>
  );
}

export function MediaStimmen({ musik, setMusik, klaengeDa, da }: {
  musik: MusikCfg; setMusik: (m: MusikCfg) => void; klaengeDa: boolean; da: Verfuegbar;
}) {
  const t = useT();
  const setze = (id: string, teil: Partial<Stimme>) =>
    setMusik({ ...musik, stimmen: musik.stimmen.map((v) => (v.id === id ? { ...v, ...teil } : v)) });
  const quelleDa = (q: string) => !((q === "puls" && !da.puls) || (q === "pumpfreq" && !da.pumps) || (q === "carve" && !da.carves));
  const wannDa = (w: string) => !((w === "pump" && !da.pumps) || (w === "sprint" && !da.sprints)
    || (w === "carve" && !da.carves) || (w === "gleiten" && !da.glides));
  const soloAn = musik.stimmen.some((x) => x.solo);
  const knopf = (an: boolean) => `h-7 min-w-7 rounded-md px-1.5 text-xs font-bold ${an ? "bg-brand-500 text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-300">
        <span>{t("media.music.template")}</span>
        <select value={musik.vorlage} className={`${SEL} w-auto`}
          onChange={(e) => {
            const st = e.target.value as MusikCfg["vorlage"];
            setMusik({ ...musik, vorlage: st, stimmen: vorlage(st), basisMix: null, bpm: null, skala: null });
          }}>
          {STILE.map((st) => <option key={st} value={st}>{t(`media.style.${st}`)}</option>)}
        </select>
        <button className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-700"
          onClick={() => setMusik({ ...musik, stimmen: vorlage(musik.vorlage), basisMix: null })}>{t("media.music.reset")}</button>
      </div>
      <p className="text-xs text-slate-400">{t("media.music.voicesHint")}</p>

      {/* Global (28.11.2026): Tonart, Tonleiter, Tempo, Akkordfolge, Intensitaet fuer den Aufbau */}
      <div className="grid grid-cols-2 gap-2 rounded-xl border border-slate-800 p-3 sm:grid-cols-3">
        <Feld label={t("media.g.key")}>
          <select className={SEL} value={musik.tonart ?? ""} onChange={(e) => setMusik({ ...musik, tonart: e.target.value || null })}>
            <option value="">{t("media.g.keyAuto")}</option>
            {TONARTEN.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </Feld>
        <Feld label={t("media.g.scale")}>
          <select className={SEL} value={musik.skala ?? ""} onChange={(e) => setMusik({ ...musik, skala: e.target.value || null })}>
            <option value="">{t("media.g.fromTemplate")} ({t(`media.scale.${SKALA[musik.vorlage].replace(":", "_")}`)})</option>
            {SKALEN.map((k) => <option key={k} value={k}>{t(`media.scale.${k.replace(":", "_")}`)}</option>)}
          </select>
        </Feld>
        <Feld label={t("media.g.chords")}>
          <select className={SEL} value={musik.folge ?? "standard"} onChange={(e) => setMusik({ ...musik, folge: e.target.value })}>
            {Object.keys(FOLGEN).map((k) => <option key={k} value={k}>{t(`media.prog.${k}`)}</option>)}
          </select>
        </Feld>
        <Feld label={t("media.g.intensity")}>
          <select className={SEL} value={musik.intensitaet ?? "fest"} onChange={(e) => setMusik({ ...musik, intensitaet: e.target.value })}>
            {INTENS_Q.filter((q) => quelleDa(q) || q === musik.intensitaet).map((q) => <option key={q} value={q}>{q === "fest" ? t("media.g.intensityOff") : t(`media.q2.${q}`)}</option>)}
          </select>
        </Feld>
        <label className="col-span-2 block min-w-0 text-xs text-slate-400">
          {t("media.g.bpm")}: <span className="tabular-nums text-slate-200">{musik.bpm ?? BPM[musik.vorlage]}</span>
          {musik.bpm != null && <button className="ml-2 text-brand-600 dark:text-brand-300 hover:underline" onClick={() => setMusik({ ...musik, bpm: null })}>{t("media.g.fromTemplate")}</button>}
          <input type="range" min={60} max={180} step={1} value={musik.bpm ?? BPM[musik.vorlage]}
            onChange={(e) => setMusik({ ...musik, bpm: Number(e.target.value) })} className="mt-1 block w-full accent-brand-400" />
        </label>
      </div>

      {musik.stimmen.map((v, i) => {
        const kit = v.instrument.startsWith("kit:");
        return (
          // Ausgegraut: stumm, oder eine ANDERE Stimme steht auf Solo (Jan 24.11.2026) — man sieht, was gerade klingt.
          <div key={v.id} className={`space-y-2 rounded-xl border border-slate-800 p-3 ${v.stumm || (soloAn && !v.solo) ? "opacity-50" : ""}`}>
            <div className="flex items-center gap-2">
              <input value={v.name} maxLength={24} onChange={(e) => setze(v.id, { name: e.target.value })}
                aria-label={t("media.v.name")}
                className="min-w-0 flex-1 rounded-lg border border-transparent bg-transparent px-1 py-0.5 text-sm font-semibold text-slate-100 hover:border-slate-700 focus:border-slate-600" />
              <button className={knopf(v.stumm)} title={t("media.v.muteHint")} aria-pressed={v.stumm} aria-label={t("media.v.muteHint")} onClick={() => setze(v.id, { stumm: !v.stumm })}><MuteIcon className="mx-auto h-4 w-4" /></button>
              <button className={knopf(v.solo)} title={t("media.v.soloHint")} aria-pressed={v.solo} aria-label={t("media.v.soloHint")} onClick={() => setze(v.id, { solo: !v.solo })}><HeadphonesIcon className="mx-auto h-4 w-4" /></button>
              <button className={knopf(false)} title={t("media.v.duplicate")} onClick={() => {
                const kopie = neueStimme({ ...v, id: undefined as unknown as string, name: `${v.name} 2`, solo: false });
                const l = musik.stimmen.slice(); l.splice(i + 1, 0, { ...kopie, id: neueStimme().id });
                setMusik({ ...musik, stimmen: l });
              }}><CopyIcon className="mx-auto h-4 w-4" /></button>
              <button className={knopf(false)} title={t("media.v.delete")}
                onClick={() => setMusik({ ...musik, stimmen: musik.stimmen.filter((x) => x.id !== v.id) })}><TrashIcon className="mx-auto h-4 w-4" /></button>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <Feld label={t("media.v.instrument")}>
                <select className={SEL} value={v.instrument} onChange={(e) => {
                  const instrument = e.target.value;
                  const nachKit = instrument.startsWith("kit:");
                  setze(v.id, { instrument, ...(nachKit && !KIT_MUSTER.includes(v.muster) ? { muster: "treffer" as const } : {}),
                    ...(!nachKit && (v.muster === "beat" || v.muster === "hihat" || v.muster === "klatschen") ? { muster: "treffer" as const } : {}) });
                }}>
                  <optgroup label={t("media.v.synths")}>{SYNTHS.map((x) => <option key={x} value={x}>{t(`media.instr.${x.replace(":", "_")}`)}</option>)}</optgroup>
                  {klaengeDa && <optgroup label={t("media.music.instruments")}>{SAMPLES.map((x) => <option key={x} value={x}>{t(`media.instr.${x}`)}</option>)}</optgroup>}
                  <optgroup label={t("media.v.drums")}>{KITS.filter((x) => klaengeDa || x === "kit:synth").map((x) => <option key={x} value={x}>{t(`media.instr.${x.replace(":", "_")}`)}</option>)}</optgroup>
                </select>
              </Feld>
              <Feld label={t("media.v.pattern")}>
                <select className={SEL} value={v.muster} onChange={(e) => setze(v.id, { muster: e.target.value as Stimme["muster"] })}>
                  {MUSTER.filter((m) => kit ? KIT_MUSTER.includes(m) : m !== "beat" && m !== "hihat" && m !== "klatschen").map((m) => <option key={m} value={m}>{t(`media.m.${m}`)}</option>)}
                </select>
              </Feld>
              <Feld label={t("media.v.when")}>
                <select className={SEL} value={v.wann} onChange={(e) => setze(v.id, { wann: e.target.value as Stimme["wann"] })}>
                  {WANN.filter((w) => wannDa(w) || w === v.wann).map((w) => <option key={w} value={w}>{t(`media.w.${w}`)}</option>)}
                </select>
              </Feld>
              {!kit && (
                <Feld label={t("media.v.pitch")}>
                  <select className={SEL} value={v.ton} onChange={(e) => setze(v.id, { ton: e.target.value as Stimme["ton"] })}>
                    {TON_Q.filter((q) => quelleDa(q) || q === v.ton).map((q) => <option key={q} value={q}>{t(`media.q2.${q}`)}</option>)}
                  </select>
                </Feld>
              )}
              <Feld label={t("media.v.volume")}>
                <select className={SEL} value={v.laut} onChange={(e) => setze(v.id, { laut: e.target.value as Stimme["laut"] })}>
                  {LAUT_Q.filter((q) => quelleDa(q) || q === v.laut).map((q) => <option key={q} value={q}>{t(`media.q2.${q}`)}</option>)}
                </select>
              </Feld>
              <Feld label={t("media.v.brightness")}>
                <select className={SEL} value={v.farbe} onChange={(e) => setze(v.id, { farbe: e.target.value as Stimme["farbe"] })}>
                  {FARBE_Q.filter((q) => quelleDa(q) || q === v.farbe).map((q) => <option key={q} value={q}>{t(`media.q2.${q}`)}</option>)}
                </select>
              </Feld>
              {v.wann !== "pump" && v.wann !== "meter" && v.muster !== "akkord" && (
                <Feld label={t("media.v.density")}>
                  <select className={SEL} value={v.dichte} onChange={(e) => setze(v.id, { dichte: e.target.value as Stimme["dichte"] })}>
                    {DICHTE_Q.filter((q) => quelleDa(q) || q === v.dichte).map((q) => <option key={q} value={q}>{t(`media.q2.${q}`)}</option>)}
                  </select>
                </Feld>
              )}
              {da.carves && (
                <Feld label={t("media.v.pan")}>
                  <select className={SEL} value={v.pan} onChange={(e) => setze(v.id, { pan: e.target.value as Stimme["pan"] })}>
                    <option value="mitte">{t("media.v.center")}</option>
                    <option value="carve">{t("media.v.panCarve")}</option>
                  </select>
                </Feld>
              )}
              {!kit && (
                <Feld label={t("media.v.octave")}>
                  <select className={SEL} value={v.oktave} onChange={(e) => setze(v.id, { oktave: Number(e.target.value) })}>
                    {[1, 2, 3, 4, 5, 6].map((o) => <option key={o} value={o}>{o}</option>)}
                  </select>
                </Feld>
              )}
            </div>
            <label className="flex items-center gap-3 text-xs text-slate-400">
              {t("media.v.level")}
              <input type="range" min={0} max={1} step={0.05} value={v.lautstaerke}
                onChange={(e) => setze(v.id, { lautstaerke: Number(e.target.value) })} className="min-w-0 flex-1 accent-brand-400" />
              <span className="w-8 text-right tabular-nums">{Math.round(v.lautstaerke * 100)}</span>
            </label>
            {/* Klang (28.11.2026): aufklappbar, damit die Stimme schlank bleibt; 0 = aus = bisheriger Klang */}
            <details className="rounded-lg bg-slate-900/40 px-2 py-1">
              <summary className="cursor-pointer text-xs font-medium text-slate-300">{t("media.k.title")}</summary>
              <div className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1.5 sm:grid-cols-2">
                {musik.intensitaet && musik.intensitaet !== "fest" && (
                  <Feld label={t("media.k.joinsAt")}>
                    <select className={SEL} value={v.ab ?? 0} onChange={(e) => setze(v.id, { ab: Number(e.target.value) })}>
                      {ABS.map((a) => <option key={a} value={a}>{a === 0 ? t("media.k.always") : `${Math.round(a * 100)} %`}</option>)}
                    </select>
                  </Feld>
                )}
                {v.muster === "euklid" && (
                  <Feld label={t("media.k.euclid")}>
                    <select className={SEL} value={v.euklid ?? "3,8"} onChange={(e) => setze(v.id, { euklid: e.target.value })}>
                      {EUKLID.map((x) => <option key={x} value={x}>{x.replace(",", " / ")}</option>)}
                    </select>
                  </Feld>
                )}
                {!kit && (
                  <Feld label={t("media.k.layer")}>
                    <select className={SEL} value={v.schicht ?? ""} onChange={(e) => setze(v.id, { schicht: e.target.value || null })}>
                      <option value="">—</option>
                      <optgroup label={t("media.v.synths")}>{SYNTHS.map((x) => <option key={x} value={x}>{t(`media.instr.${x.replace(":", "_")}`)}</option>)}</optgroup>
                      {klaengeDa && <optgroup label={t("media.music.instruments")}>{SAMPLES.map((x) => <option key={x} value={x}>{t(`media.instr.${x}`)}</option>)}</optgroup>}
                    </select>
                  </Feld>
                )}
                {!kit && v.schicht && <Regler label={t("media.k.layerLevel")} wert={v.schichtPegel ?? 0.6} onWert={(x) => setze(v.id, { schichtPegel: x })} />}
                {!kit && v.instrument.startsWith("pf_") && (
                  <Feld label={t("media.k.chop")}>
                    <select className={SEL} value={v.zerhacken ?? 0} onChange={(e) => setze(v.id, { zerhacken: Number(e.target.value) })}>
                      <option value={0}>—</option><option value={2}>2</option><option value={4}>4</option>
                    </select>
                  </Feld>
                )}
                <Regler label={t("media.k.reverb")} wert={v.hall ?? undefined} onWert={(x) => setze(v.id, { hall: x })} />
                <Regler label={t("media.k.echo")} wert={v.echo} onWert={(x) => setze(v.id, { echo: x })} />
                <Regler label={t("media.k.sweep")} wert={v.sweep} onWert={(x) => setze(v.id, { sweep: x })} />
                <Regler label={t("media.k.resonance")} wert={v.resonanz} onWert={(x) => setze(v.id, { resonanz: x })} />
                <Regler label={t("media.k.filterEnv")} wert={v.fhuelle} onWert={(x) => setze(v.id, { fhuelle: x })} />
                {v.pan !== "carve" && <Regler label={t("media.k.autopan")} wert={v.autopan} onWert={(x) => setze(v.id, { autopan: x })} />}
                <Regler label={t("media.k.distortion")} wert={v.verzerrung} onWert={(x) => setze(v.id, { verzerrung: x })} />
                <Regler label={t("media.k.crush")} wert={v.crush} onWert={(x) => setze(v.id, { crush: x })} />
                <Regler label={t("media.k.phaser")} wert={v.phaser} onWert={(x) => setze(v.id, { phaser: x })} />
                {!kit && <Regler label={t("media.k.random")} wert={v.zufall} onWert={(x) => setze(v.id, { zufall: x })} />}
              </div>
            </details>
          </div>
        );
      })}
      <button className="rounded-lg border border-dashed border-slate-600 px-3 py-1.5 text-sm text-slate-300 hover:bg-slate-800"
        onClick={() => setMusik({ ...musik, stimmen: [...musik.stimmen, neueStimme({ name: t("media.v.newName"), instrument: klaengeDa ? "pf_piano" : "synth:triangle" })] })}>
        + {t("media.v.add")}
      </button>
      {klaengeDa && <p className="text-xs text-slate-400">{t("media.music.instrLicense")}</p>}
    </div>
  );
}
