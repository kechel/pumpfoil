// Events anlegen/aendern/loeschen in den Team-Einstellungen (Stufe 3, docs/TEAMS.md). Nur die Teamleitung.
// Vorlagen fuellen Titel, Kennzahl und (Wochenende/Monat) das Zeitfenster vor — danach ist alles frei
// aenderbar. Zeiten gelten in der Zeitzone des Browsers; die wird mitgespeichert und auf der Teamseite so
// angezeigt, damit „Samstag 0 Uhr" fuer alle derselbe Zeitpunkt bleibt.
import { useEffect, useState } from "react";
import { FedEventEinstellungen } from "../federation/FedEventTeilnahme";
import { useGlobalVerwalter } from "../federation/globalVerwalter";
import { FedGlobalHakenText, FedWeitNeu } from "../federation/FedGlobalEtikett";
import { createPortal } from "react-dom";
import { teamFarbStil } from "../lib/teamFarben";
import { BannerBearbeiten } from "./TeamBanner";
import { api, EventVorschlag, FoilBand, TeamEvent, TeamEventTafel } from "../lib/api";
import { Card } from "./ui";
import { TrashIcon } from "./Icons";
import { EVENT_KENNZAHLEN, EVENT_SUMMEN, fehlerCode } from "../lib/teamKennzahlen";
import { KUNST_VORLAGE, EVENT_VORLAGEN, alsEingabe, eventZeitraum, neueEventTafel } from "../lib/teamEvents";
import { istMix, sortiereNachSport } from "../lib/sportClass";
import { bandLabel } from "../pages/Home";
import { useI18n } from "../i18n";

const eingabe = "w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100";
const knopf = "rounded-xl border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-50";
const auswahl = "rounded-xl border border-slate-700 bg-slate-950 px-2 py-1 text-sm text-slate-100";

type Entwurf = { fed_weit?: boolean; promoted?: boolean; vorschlag?: EventVorschlag | null; global_event?: boolean; team_wertung_n?: number | null; id?: number; eingefroren?: boolean; banner_url?: string | null; banner_fokus?: string | null; ohne_dateien?: boolean; teambild_zeigen?: boolean; summen?: string[]; summen_sportart?: string; summen_accel_only?: boolean; titel: string; beschreibung: string; start: string; ende: string; tafeln: TeamEventTafel[]; spot_ids: number[]; vorlage: string | null; kunst_runden_tage?: number; kunst_abstimmen_tage?: number };

function leer(): Entwurf {
  const v = EVENT_VORLAGEN[0];
  const [a, b] = v.zeit!();
  return { titel: "", beschreibung: "", start: alsEingabe(a), ende: alsEingabe(b), tafeln: [neueEventTafel()], spot_ids: [], vorlage: null };
}

export default function TeamEventsVerwalten({ slug, farbe, sports, bands, alleSpots, onMeldung, nurEvent, onZu, offiziell = false, ohneListe = false }: {
  slug: string; farbe: string | null; sports: string[]; bands: FoilBand[]; alleSpots: { id: number; name: string }[]; onMeldung: (s: string) => void;
  /** Offizielles Team (06.11.2026): Haken „globales Event" und Teamwertung. */
  offiziell?: boolean;
  /** Nur das Popup fuer dieses eine Event (Zahnrad auf der Event-Seite, Jan 01.11.2026); `onZu` nach Schliessen/Speichern. */
  nurEvent?: TeamEvent; onZu?: () => void;
  /** Nur „+ Event anlegen" mit Popup, ohne Liste (Reiter Events der Teamseite, Jan 01.12.2026: „auf meiner
   *  team-events-seite will ich direkt den button 'create event' haben"); Bearbeiten ueber das Zahnrad der Event-Seite. */
  ohneListe?: boolean;
}) {
  const { t, lang } = useI18n();
  const [liste, setListe] = useState<TeamEvent[]>([]);
  const [e, setE] = useState<Entwurf | null>(null);
  // Fehler beim Speichern IM Popup zeigen (Jan, 02.11.2026: „popup schliesst auch nicht bei save") — `onMeldung` schreibt
  // auf die Seite dahinter, die das offene Popup verdeckt; man sah also gar nichts.
  const [popupFehler, setPopupFehler] = useState<string | null>(null);
  const [spotWahl, setSpotWahl] = useState("");
  const [istAdmin, setIstAdmin] = useState(false);
  const globalVerwalter = useGlobalVerwalter();   // Leitung/Moderation des offiziellen Teams wie Admin
  useEffect(() => { api.getProfile().then((p) => setIstAdmin(!!p.is_admin)).catch(() => {}); }, []);
  const [beteiligt, setBeteiligt] = useState<NonNullable<TeamEvent["teams_beteiligt"]>>([]);
  const [einladen, setEinladen] = useState("");
  const [teamVorschlaege, setTeamVorschlaege] = useState<{ slug: string; name: string }[]>([]);
  useEffect(() => { api.teamsListe().then((l) => setTeamVorschlaege(l.filter((x) => x.slug !== slug).map((x) => ({ slug: x.slug, name: x.name })))).catch(() => {}); }, [slug]);
  const laden = () => api.teamEvents(slug).then(setListe).catch(() => {});
  useEffect(() => { laden(); }, [slug]);   // eslint-disable-line react-hooks/exhaustive-deps

  const vorlage = (key: string) => {
    const v = EVENT_VORLAGEN.find((x) => x.key === key);
    if (!v || !e) return;
    const [a, b] = v.zeit ? v.zeit() : [new Date(e.start), new Date(e.ende)];
    setE({ ...e, vorlage: v.key, titel: t(v.titelKey), tafeln: v.tafeln.map((x) => ({ ...x })), start: alsEingabe(a), ende: alsEingabe(b),
      ...(v.key === KUNST_VORLAGE ? { summen: [], kunst_runden_tage: 7, kunst_abstimmen_tage: 2 } : {}) });
  };
  const tafel = (i: number, teil: Partial<TeamEventTafel>) => e && setE({ ...e, tafeln: e.tafeln.map((x, j) => (j === i ? { ...x, ...teil } : x)) });

  const speichern = () => {
    if (!e) return;
    const body = {
      titel: e.titel.trim(), beschreibung: e.beschreibung.trim() || null,
      start: new Date(e.start).toISOString(), ende: new Date(e.ende).toISOString(),
      zeitzone: Intl.DateTimeFormat().resolvedOptions().timeZone || null,
      tafeln: e.tafeln, spot_ids: e.spot_ids, vorlage: e.vorlage, ohne_dateien: !!e.ohne_dateien,
      teambild_zeigen: e.teambild_zeigen !== false, summen: e.summen ?? [],
      summen_sportart: e.summen_sportart ?? "pumpfoil", summen_accel_only: !!e.summen_accel_only,
      global_event: (offiziell || !!e.promoted) && !!e.global_event, team_wertung_n: e.team_wertung_n ?? null,
      ...(!e.id ? { fed_weit: e.fed_weit !== false } : {}),   // neues globales Event federationsweit?
      ...(e.vorlage === KUNST_VORLAGE ? { kunst_runden_tage: e.kunst_runden_tage ?? 7, kunst_abstimmen_tage: e.kunst_abstimmen_tage ?? 2 } : {}),
    };
    setPopupFehler(null);
    (e.id ? api.teamEventAendern(slug, e.id, body) : api.teamEventAnlegen(slug, body))
      .then(() => { schliessen(); laden(); onMeldung(t("team.gespeichert")); })
      .catch((x) => setPopupFehler(t(`team.err.${fehlerCode(x)}`)));
  };
  const bearbeiten = (ev: TeamEvent) => { setBeteiligt(ev.teams_beteiligt ?? []); setE({
    global_event: !!ev.global, team_wertung_n: ev.team_wertung_n ?? 5, promoted: !!ev.promoted_by, vorschlag: ev.vorschlag ?? null,
    id: ev.id, eingefroren: ev.status === "beendet", banner_url: ev.banner_url, banner_fokus: ev.banner_fokus, ohne_dateien: ev.ohne_dateien, teambild_zeigen: ev.teambild_zeigen, summen: ev.summen_auswahl ?? [], summen_sportart: ev.summen_sportart, summen_accel_only: ev.summen_accel_only, titel: ev.titel, beschreibung: ev.beschreibung ?? "", start: alsEingabe(new Date(ev.start)),
    ende: alsEingabe(new Date(ev.ende)), spot_ids: ev.spot_ids, vorlage: ev.vorlage,
    kunst_runden_tage: ev.kunst?.runden_tage, kunst_abstimmen_tage: ev.kunst?.abstimmen_tage,
    // Gemischte Bestenlisten (Pumpfoil + Foil Scoot) leitet der Server selbst ab — nicht als eigene Tafel speichern.
    tafeln: ev.tafeln.filter((x) => !istMix(x.sportart)).map(({ kennzahl, sportart, accel_only, nur_brett, foil_band }) => ({ kennzahl, sportart, accel_only, nur_brett, foil_band })),
  }); };
  const schliessen = () => { setE(null); setPopupFehler(null); onZu?.(); };
  useEffect(() => { if (nurEvent) bearbeiten(nurEvent); }, [nurEvent?.id]);   // eslint-disable-line react-hooks/exhaustive-deps
  const spotName = (id: number) => alleSpots.find((s) => s.id === id)?.name ?? `#${id}`;

  const popup = (e && createPortal(
        <div className="team-farbe fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" style={teamFarbStil(farbe)}>
        <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-700 bg-white p-5 dark:bg-slate-900">
          <h3 className="mb-3 text-lg font-bold text-slate-100">{e.id ? `${t("team.event.bearbeiten")}: ${e.titel}` : t("team.event.neu")}</h3>
          {e.eingefroren ? (
            <>
              <p className="mb-1 font-medium text-slate-100">{e.titel}</p>
              <p className="mb-4 text-sm text-slate-400">{t("team.err.event_eingefroren")}</p>
            </>
          ) : (<>
          {!e.id && (
            <>
              <label className="mb-1 block text-sm text-slate-300">{t("team.event.vorlage")}</label>
              <select value={e.vorlage ?? ""} onChange={(x) => vorlage(x.target.value)} className={`${auswahl} mb-3 w-full py-2`}>
                <option value="">{t("team.event.ohneVorlage")}</option>
                {EVENT_VORLAGEN.map((v) => <option key={v.key} value={v.key}>{t(v.titelKey)}</option>)}
              </select>
            </>
          )}
          {/* Eventbild (01.11.2026): erst bei einem gespeicherten Event — der Upload braucht dessen id. */}
          {e.id && (
            <BannerBearbeiten url={e.banner_url ?? null} fokus={e.banner_fokus ?? null} t={t} texte="team.eventbild"
              onFehler={(x) => onMeldung(t(`team.err.${fehlerCode(x)}`))}
              hochladen={(f) => api.teamEventBanner(slug, e.id!, f).then((r) => { setE((d) => d && { ...d, ...r }); laden(); })}
              fokusSetzen={(f) => api.teamEventBannerFokus(slug, e.id!, f).then((r) => { setE((d) => d && { ...d, ...r }); laden(); })}
              entfernen={() => api.teamEventBannerEntfernen(slug, e.id!).then(() => { setE((d) => d && { ...d, banner_url: null }); laden(); })} />
          )}
          {/* Ohne eigenes Eventbild: Teambild zeigen (Jan, 01.11.2026) — Standard an, nur sinnvoll ohne Eventbild. */}
          {!e.banner_url && (
            <label className="mb-3 flex cursor-pointer items-start gap-2 text-sm text-slate-300">
              <input type="checkbox" className="mt-1" checked={e.teambild_zeigen !== false} onChange={(x) => setE({ ...e, teambild_zeigen: x.target.checked })} />
              <span>{t("team.event.teambildZeigen")}</span>
            </label>
          )}
          {/* Globales Event (06.11.2026): nur im offiziellen Team. Jeder mit passenden Sessions nimmt teil, dazu eine
              Team-Rangliste aus den besten N Mitgliedern jedes Teams. */}
          {offiziell && (
            <div className="mb-3 rounded-xl border border-brand-500/30 bg-brand-500/10 p-3">
              <label className="flex cursor-pointer items-start gap-2 text-sm text-slate-200">
                <input type="checkbox" className="mt-1" checked={!!e.global_event} onChange={(x) => setE({ ...e, global_event: x.target.checked })} />
                <span className="font-semibold"><FedGlobalHakenText /></span>
              </label>
              {e.global_event && (
                <label className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-300">{t("team.event.wertung")}:
                  <select value={e.team_wertung_n ?? 5} onChange={(x) => setE({ ...e, team_wertung_n: Number(x.target.value) })} className={auswahl}>
                    {[3, 5, 10].map((n) => <option key={n} value={n}>{t("team.event.wertungBeste", { n: String(n) })}</option>)}
                    <option value={0}>{t("team.event.wertungAlle")}</option>
                  </select>
                </label>
              )}
              {/* Federation: neu -> Haken federationsweit (Vorgabe an); gespeichert -> Abschnitt mit Einstellungen */}
              {e.global_event && !e.id && <FedWeitNeu an={e.fed_weit !== false} setAn={(v) => setE({ ...e, fed_weit: v })} />}
              {/* Federation: Abschnitt „Federationsweit" — nur fuer gespeicherte Events, nur Admins */}
              {e.global_event && e.id && <div className="mt-3"><FedEventEinstellungen eventId={e.id} /></div>}
            </div>
          )}
          {/* Als globales Event vorschlagen (16.11.2026): Admin prueft; angenommen = global, bleibt beim Team. */}
          {e.id && !offiziell && !e.eingefroren && (e.promoted ? (
            <div className="mb-3 rounded-xl border border-brand-500/30 bg-brand-500/10 p-3 text-sm text-slate-200">{t("team.event.vorschlag.angenommen")}
              {e.vorschlag?.notiz && <span className="mt-1 block text-slate-400">„{e.vorschlag.notiz}“</span>}
              {/* Federation (27.11.2026): auch angenommene Vorschlaege federationsweit schalten (Admins) */}
              {istAdmin && <div className="mt-3"><FedEventEinstellungen eventId={e.id} /></div>}</div>
          ) : (
            <div className="mb-3 rounded-xl border border-slate-700 p-3">
              <p className="mb-1 text-sm font-semibold text-slate-200">{t("team.event.vorschlag.titel")}</p>
              {e.vorschlag?.status === "vorgeschlagen" ? (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-md bg-amber-500/15 px-1.5 py-0.5 text-xs font-semibold text-amber-700 dark:text-amber-300">{t("team.event.vorschlag.wirdGeprueft")}</span>
                  <button className={knopf} onClick={() => api.teamEventVorschlagZurueck(slug, e.id!).then(() => { setE({ ...e, vorschlag: null }); laden(); })
                    .catch((x) => setPopupFehler(t(`team.err.${fehlerCode(x)}`)))}>{t("team.event.vorschlag.zurueckziehen")}</button>
                </div>
              ) : (<>
                <p className="mb-2 text-xs text-slate-400">{t("team.event.vorschlag.hinweis")}</p>
                {e.vorschlag?.status === "abgelehnt" && (
                  <p className="mb-2 text-sm text-slate-300">{t("team.event.vorschlag.abgelehnt")}{e.vorschlag.notiz && <> „{e.vorschlag.notiz}“</>}</p>
                )}
                <button className={knopf} onClick={() => api.teamEventVorschlagen(slug, e.id!).then((r) => { setE({ ...e, vorschlag: r.vorschlag }); laden(); })
                  .catch((x) => setPopupFehler(t(`team.err.${fehlerCode(x)}`)))}>{t("team.event.vorschlag.knopf")}</button>
              </>)}
            </div>
          ))}
          {e.promoted && !(istAdmin || globalVerwalter) && <p className="mb-3 text-sm text-slate-400">{t("team.event.vorschlag.gesperrt")}</p>}
          {/* Mit anderen Teams austragen (16.11.2026): einladen, das andere Team nimmt an; erst gespeicherte Events. */}
          {e.id && !e.global_event && (
            <div className="mb-3 rounded-xl border border-slate-700 p-3">
              <p className="mb-1 text-sm font-semibold text-slate-200">{t("team.event.mehrteam")}</p>
              <p className="mb-2 text-xs text-slate-400">{t("team.event.mehrteamHinweis")}</p>
              <div className="mb-2 flex gap-2">
                <input value={einladen} onChange={(x) => setEinladen(x.target.value)} list="team-vorschlaege" placeholder={t("team.event.mehrteamFeld")}
                  className={`${eingabe} min-w-0 flex-1`} />
                <datalist id="team-vorschlaege">{teamVorschlaege.map((x) => <option key={x.slug} value={x.slug}>{x.name}</option>)}</datalist>
                <button disabled={!einladen.trim()} onClick={() => api.teamEventEinladen(slug, e.id!, einladen.trim())
                  .then((r) => { setBeteiligt(r.teams_beteiligt); setEinladen(""); laden(); })
                  .catch((x) => setPopupFehler(t(`team.err.${fehlerCode(x)}`)))}
                  className="rounded-lg bg-brand-500 px-3 py-1.5 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-40">{t("team.event.mehrteamEinladen")}</button>
              </div>
              {beteiligt.filter((x) => x.status !== "ausrichtend").map((x) => (
                <div key={x.slug} className="flex items-center gap-2 py-1 text-sm text-slate-200">
                  <span className="min-w-0 flex-1 truncate">{x.name}</span>
                  <span className={`rounded-md px-1.5 py-0.5 text-xs font-semibold ${x.status === "angenommen" ? "bg-brand-500/15 text-brand-700 dark:text-brand-300" : x.status === "abgelehnt" ? "bg-slate-800 text-slate-400" : "bg-amber-500/15 text-amber-700 dark:text-amber-300"}`}>
                    {t(`team.event.einladung.${x.status}`)}</span>
                  <button onClick={() => api.teamEventTeamEntfernen(slug, e.id!, x.slug).then((r) => { setBeteiligt(r.teams_beteiligt); laden(); })}
                    className="rounded-md px-1.5 py-0.5 text-xs text-slate-400 hover:bg-slate-800">{t("team.event.mehrteamEntfernen")}</button>
                </div>
              ))}
            </div>
          )}
          <fieldset disabled={!!e.promoted && !(istAdmin || globalVerwalter)} className="m-0 min-w-0 border-0 p-0 disabled:opacity-60">
          <label className="mb-1 block text-sm text-slate-300">{t("team.event.titel")}</label>
          <input value={e.titel} maxLength={80} onChange={(x) => setE({ ...e, titel: x.target.value })} className={`${eingabe} mb-3`} />
          <div className="mb-3 grid gap-3 sm:grid-cols-2">
            <label className="text-sm text-slate-300">{t("team.event.start")}
              <input type="datetime-local" value={e.start} onChange={(x) => setE({ ...e, start: x.target.value })} className={`${eingabe} mt-1`} />
            </label>
            <label className="text-sm text-slate-300">{t("team.event.ende")}
              <input type="datetime-local" value={e.ende} onChange={(x) => setE({ ...e, ende: x.target.value })} className={`${eingabe} mt-1`} />
            </label>
          </div>
          </fieldset>
          <label className="mb-1 block text-sm text-slate-300">{t("team.beschreibung")}</label>
          <textarea value={e.beschreibung} maxLength={1000} rows={2} onChange={(x) => setE({ ...e, beschreibung: x.target.value })} className={`${eingabe} mb-3`} />

          <fieldset disabled={!!e.promoted && !(istAdmin || globalVerwalter)} className="m-0 min-w-0 border-0 p-0 disabled:opacity-60">
          {e.vorlage === KUNST_VORLAGE ? (
            // GPS-Kunst (18.11.2026): statt Bestenlisten Runden + Abstimmung (app/kunst.py).
            <div className="mb-3 rounded-xl border border-brand-500/30 bg-brand-500/10 p-3 text-sm text-slate-200">
              <p className="mb-2">{t("kunst.einstellungHinweis")}</p>
              <div className="flex flex-wrap gap-4">
                <label className="flex items-center gap-2">{t("kunst.rundenTage")}
                  <input type="number" min={1} max={62} value={e.kunst_runden_tage ?? 7}
                    onChange={(x) => setE({ ...e, kunst_runden_tage: Math.max(1, Number(x.target.value) || 1) })} className={`${eingabe} w-20`} />
                </label>
                <label className="flex items-center gap-2">{t("kunst.abstimmenTage")}
                  <input type="number" min={1} max={14} value={e.kunst_abstimmen_tage ?? 2}
                    onChange={(x) => setE({ ...e, kunst_abstimmen_tage: Math.max(1, Number(x.target.value) || 1) })} className={`${eingabe} w-20`} />
                </label>
              </div>
            </div>
          ) : (<>
          <p className="mb-1 text-sm text-slate-300">{t("team.bestenlisten")}</p>
          {e.tafeln.map((tf, i) => (
            <div key={i} className="mb-2 flex flex-wrap items-center gap-2 text-sm text-slate-300">
              <select value={tf.kennzahl} onChange={(x) => tafel(i, { kennzahl: x.target.value })} className={`${auswahl} min-w-0 flex-1`}>
                {EVENT_KENNZAHLEN.map((k) => <option key={k.key} value={k.key}>{t(k.labelKey)}</option>)}
              </select>
              <select value={tf.sportart} onChange={(x) => tafel(i, { sportart: x.target.value })} className={auswahl}>
                {sortiereNachSport(sports, (x) => x, t).map((s) => <option key={s} value={s}>{t(`cls.sport.${s}`)}</option>)}
              </select>
              <select value={tf.foil_band} onChange={(x) => tafel(i, { foil_band: x.target.value })} className={auswahl}>
                {bands.filter((b) => b.art !== "eigenes").map((b) => <option key={b.key} value={b.key}>{bandLabel(b, t)}</option>)}
                {!bands.length && <option value="all">{t("team.tafel.alleFoils")}</option>}
              </select>
              <label className="flex items-center gap-1"><input type="checkbox" checked={tf.accel_only} onChange={(x) => tafel(i, { accel_only: x.target.checked })} /> {t("team.tafel.nurBewegung")}</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={tf.nur_brett} onChange={(x) => tafel(i, { nur_brett: x.target.checked })} /> {t("team.tafel.nurBrett")}</label>
              {/* Auch die letzte darf weg, wenn Gesamtsummen gewaehlt sind (Event nur mit Summen, 01.11.2026). */}
              {(e.tafeln.length > 1 || (e.summen ?? []).length > 0) && (
                <button className={knopf} aria-label={t("common.delete")} onClick={() => setE({ ...e, tafeln: e.tafeln.filter((_, j) => j !== i) })}>
                  <TrashIcon className="h-4 w-4" />
                </button>
              )}
            </div>
          ))}
          {e.tafeln.length < 10 && <button className={`${knopf} mb-3`} onClick={() => setE({ ...e, tafeln: [...e.tafeln, neueEventTafel()] })}>+ {t("team.tafel.neu")}</button>}

          {/* Gesamtsummen ueber alle Teilnehmer, einzeln anklickbar (Jan, 01.11.2026). */}
          <p className="mb-1 text-sm text-slate-300">{t("team.event.summen")}</p>
          <p className="mb-2 text-xs text-slate-400">{t("team.event.summenHinweis")}</p>
          <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1">
            {EVENT_SUMMEN.map((k) => (
              <label key={k.key} className="flex cursor-pointer items-center gap-1.5 text-sm text-slate-300">
                <input type="checkbox" checked={(e.summen ?? []).includes(k.key)}
                  disabled={!e.tafeln.length && (e.summen ?? []).length === 1 && (e.summen ?? []).includes(k.key)}
                  onChange={(x) => setE({ ...e, summen: x.target.checked ? [...(e.summen ?? []), k.key] : (e.summen ?? []).filter((y) => y !== k.key) })} />
                {t(k.labelKey)}
              </label>
            ))}
          </div>
          {e.tafeln.length === 0 && (
            // Ohne Bestenliste fehlen Sportart und Bewegungsdaten fuer die Summen — darum hier einstellbar.
            <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-300">
              <select value={e.summen_sportart ?? "pumpfoil"} onChange={(x) => setE({ ...e, summen_sportart: x.target.value })} className={auswahl}>
                {sortiereNachSport(sports, (x) => x, t).map((s) => <option key={s} value={s}>{t(`cls.sport.${s}`)}</option>)}
              </select>
              <label className="flex items-center gap-1"><input type="checkbox" checked={!!e.summen_accel_only} onChange={(x) => setE({ ...e, summen_accel_only: x.target.checked })} /> {t("team.tafel.nurBewegung")}</label>
            </div>
          )}

          <p className="mb-1 text-sm text-slate-300">{t("team.event.spots")}</p>
          <div className="mb-2 flex flex-wrap gap-2">
            {e.spot_ids.map((id) => (
              <span key={id} className="team-farbe team-flaeche inline-flex items-center gap-1 rounded-full px-3 py-1 text-sm text-slate-100">
                {spotName(id)}
                <button className="text-slate-400 hover:text-slate-100" aria-label={t("common.delete")}
                  onClick={() => setE({ ...e, spot_ids: e.spot_ids.filter((x) => x !== id) })}>×</button>
              </span>
            ))}
            {!e.spot_ids.length && <span className="text-sm text-slate-400">{t("team.event.alleSpots")}</span>}
          </div>
          <div className="mb-3 flex gap-2">
            <select value={spotWahl} onChange={(x) => setSpotWahl(x.target.value)} className={`${auswahl} min-w-0 flex-1 py-1.5`}>
              <option value="">{t("team.spotWaehlen")}</option>
              {alleSpots.filter((s) => !e.spot_ids.includes(s.id)).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            <button className={knopf} disabled={!spotWahl} onClick={() => { setE({ ...e, spot_ids: [...e.spot_ids, Number(spotWahl)] }); setSpotWahl(""); }}>
              + {t("team.spotHinzu")}
            </button>
          </div>
          </>)}
          </fieldset>

          </>)}
          {!e.eingefroren && (
            <label className="mb-3 flex cursor-pointer items-start gap-2 text-sm text-slate-300">
              <input type="checkbox" className="mt-1" disabled={!!e.promoted && !(istAdmin || globalVerwalter)} checked={!!e.ohne_dateien} onChange={(x) => setE({ ...e, ohne_dateien: x.target.checked })} />
              <span>{t("team.event.ohneDateien")}</span>
            </label>
          )}
          {popupFehler && <p className="mb-3 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-700 dark:text-red-300">{popupFehler}</p>}
          <div className="flex flex-wrap gap-2">
            {!e.eingefroren && (
              <button className="team-knopf rounded-xl px-4 py-2 text-sm font-semibold" disabled={e.titel.trim().length < 2 || (e.vorlage !== KUNST_VORLAGE && !e.tafeln.length && !(e.summen ?? []).length)} onClick={speichern}>
                {e.id ? t("common.save") : t("team.event.anlegen")}
              </button>
            )}
            <button className={knopf} onClick={() => schliessen()}>{t("common.cancel")}</button>
            {/* Eingefrorene Events nicht loeschbar (Jan, 09.11.2026), der Server lehnt es auch ab. */}
            {e.id && !e.eingefroren && !(e.promoted && !(istAdmin || globalVerwalter)) && (
              <button className={`${knopf} ml-auto inline-flex items-center gap-1.5 text-red-700 dark:text-red-300`} onClick={() => {
                if (!e.id || !window.confirm(t("team.event.loeschenFrage", { titel: e.titel }))) return;
                api.teamEventLoeschen(slug, e.id).then(() => { schliessen(); laden(); })
                  .catch((x) => onMeldung(t(`team.err.${fehlerCode(x)}`)));
              }}><TrashIcon className="h-4 w-4" /> {t("common.delete")}</button>
            )}
          </div>
        </div>
        </div>,
        document.body,
      ));
  if (nurEvent) return popup || null;
  if (ohneListe) return <><button className="team-knopf rounded-xl px-4 py-2 text-sm font-semibold" onClick={() => setE(leer())}>+ {t("team.event.neu")}</button>{popup}</>;

  return (
    <Card className="mb-4 p-4">
      <h3 className="mb-2 font-semibold text-slate-100">{t("team.events")}</h3>

      {liste.map((ev) => (
        <div key={ev.id} className="flex flex-wrap items-center gap-2 border-t border-slate-800 py-2 first:border-t-0">
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-slate-100">{ev.titel}</span>
            <span className="block text-xs text-slate-400">
              {t(`team.event.status.${ev.status}`)} · {eventZeitraum(ev.start, ev.ende, ev.zeitzone, lang)}
            </span>
          </span>
          {/* Loeschen nur im Popup (Jan, 01.11.2026); eingefrorene Events weder aenderbar noch loeschbar (09.11.2026). */}
          {ev.status !== "beendet" && <button className={knopf} onClick={() => bearbeiten(ev)}>{t("team.event.bearbeiten")}</button>}
        </div>
      ))}

      <button className="team-knopf mt-3 rounded-xl px-4 py-2 text-sm font-semibold" onClick={() => setE(leer())}>+ {t("team.event.neu")}</button>
      {/* Anlegen/Bearbeiten im Popup statt inline (Jan, 01.11.2026). Ein Klick daneben schliesst NICHT — sonst
          waeren halb eingegebene Events weg; zu geht es nur ueber Speichern oder Abbrechen. */}
      {/* Per Portal an <body>: die Karte darum (Unschaerfe-Hintergrund) macht sonst `fixed` zu „relativ zur Karte" —
          das Popup sass im falschen Element und wurde unscrollbar abgeschnitten. Teamfarbe deshalb hier neu setzen. */}
      {popup}
    </Card>
  );
}
