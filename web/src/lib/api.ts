// Schmaler API-Client. JWT im localStorage.
import { mitAufstiegen } from "./laufArt";
import { downscaleImage } from "./downscaleImage";
import { setzeRanglistenSport, setzeStandardSport } from "./sportClass";
import { demoAnonymisieren, demoLive } from "./demoNames";
import { istNurLesen, kopieAntwort, kopieFehlschlag, kopieFrist, kopieKopf, NurLesenFehler, nurLesenMelden } from "./lesendeKopie";

const TOKEN_KEY = "foil_jwt";

// Aktive Datei-Uploads — der PWA-Updater wartet damit, bis kein Upload mehr läuft (kein
// Reload mitten im Hochladen).
let _activeUploads = 0;
export function uploadsActive(): boolean { return _activeUploads > 0; }

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string) {
  localStorage.setItem(TOKEN_KEY, t);
}
export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

// Ansicht „Freunde" (Jan, 15.10.2026): Community-Seite und Session-Liste schalten sie beim Rendern
// ein (setFreundeAnsicht), dann haengt JEDE Community-Abfrage `friends=1` an — Rekorde, Ranglisten,
// Feed, Medien. Der Server filtert damit in `_community` auf mich + meine Freunde (app/freunde.py).
// Ausgenommen: die Statistikzeile (bleibt die ganze Community), die gruenen Spots und die
// Foiler-Seite (beide kennen Freunde ohnehin). Beim Verlassen der Seite wieder aus.
let freundeAnsicht = false;
export type Freundschaft = "freund" | "angefragt" | "eingehend" | null;
export type FreundKurz = { user_id: number; name: string | null; avatar_url: string | null };
export type AktiverFreund = FreundKurz & { spot_id: number | null; spot: string | null };
export function setFreundeAnsicht(an: boolean) { freundeAnsicht = an; }
function mitFreunden(path: string): string {
  if (!freundeAnsicht || !path.startsWith("/api/community/")
      || /^\/api\/community\/(stats|spot-active|foiler|heatmap)/.test(path)) return path;
  return path + (path.includes("?") ? "&" : "?") + "friends=1";
}

// Geteilte Antworten fuer Abfragen, die mehrere Teile einer Seite gleichzeitig stellen (03.11.2026). Kurz, damit nach
// einer Aenderung anderswo (Uhr gekoppelt, anderes Geraet) nichts Altes haengen bleibt.
const GETEILT_MS = 2000;
let einstellungenGeteilt: { at: number; p: Promise<Record<string, any>> } | null = null;
const geraeteGeteilt: Record<string, { at: number; p: Promise<PairedDevice[]> }> = {};

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  path = mitFreunden(path);
  // Jede Aenderung verwirft die geteilten Antworten (s. GETEILT_MS) — sonst saehe eine Liste direkt nach Abmelden einer
  // Uhr oder Speichern noch den alten Stand.
  if (opts.method && opts.method !== "GET") { einstellungenGeteilt = null; for (const k in geraeteGeteilt) delete geraeteGeteilt[k]; }
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    // Client-Kennung: Web kann alle Video-Plattformen (IG/TikTok) anzeigen -> Server liefert sie.
    "X-Pumpfoil-Client": "web",
    ...(opts.headers as Record<string, string>),
  };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  // Tab im Hintergrund: der Server soll uns dann NICHT als online fuehren (gruener Punkt am
  // Profilbild, s. server/app/api/deps.py) — sonst gaelte als online, wer einen Tab vergessen hat.
  if (typeof document !== "undefined" && document.hidden) headers["X-Foil-Sichtbar"] = "0";

  // Lesende Kopie (lib/lesendeKopie.ts): Fehlschlaege des Hauptservers dem Service Worker melden; im Kopie-Modus den
  // Hinweis fuer seinen Kaltstart mitschicken.
  Object.assign(headers, kopieKopf());
  // Zeitueberschreitung nur bei Lese-Anfragen beobachten: schreibende duerfen lange rechnen (Reanalyse u. a.).
  const fertig = (opts.method ?? "GET").toUpperCase() === "GET" ? kopieFrist() : () => {};
  let res: Response;
  try {
    res = await fetch(path, { ...opts, headers });
  } catch (e) {
    if (!(e instanceof DOMException && e.name === "AbortError")) kopieFehlschlag();
    throw e;
  } finally {
    fertig();
  }
  kopieAntwort(res);
  // Sliding-Refresh: der Server schickt bei knapper Restlaufzeit ein frisches Token mit.
  const refreshed = res.headers.get("X-Refresh-Token");
  if (refreshed) setToken(refreshed);
  if (!res.ok) {
    const text = await res.text();
    // Gesperrter Schreibversuch auf der Kopie: kurzer Hinweis statt Fehlermeldung (der Fehler traegt denselben Text,
    // falls die Seite ihn anzeigt).
    if (istNurLesen(res.status, text)) throw new NurLesenFehler(nurLesenMelden());
    // Abgelaufene/ungültige Session: war ein Token gesetzt und der Server lehnt mit 401 ab,
    // Session verwerfen und zum Login schicken — statt stumm eine kaputte eingeloggte
    // Oberfläche zu zeigen (JWT läuft nach JWT_EXPIRE_HOURS ab).
    if (res.status === 401 && token) {
      clearToken();
      if (window.location.pathname !== "/login") window.location.assign("/login");
    }
    throw new Error(`${res.status}: ${text}`);
  }
  // DEMO-MODUS (nur Admin, nur PWA): echte Nutzernamen werden HIER abgefangen, bevor irgendeine
  // Komponente sie sieht — auch in Freitexten wie Chat-Nachrichten. Aus = unveraendert
  // durchgereicht, kostet also nur einen Vergleich. Siehe lib/demoNames.ts.
  return demoLive(demoAnonymisieren(mitAufstiegen((await res.json()) as T), path), path);
}

async function uploadFile<T>(path: string, file: File): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  const token = getToken();
  _activeUploads++;
  try {
    const res = await fetch(path, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: fd,
    });
    if (!res.ok) {
      const text = await res.text();
      if (istNurLesen(res.status, text)) throw new NurLesenFehler(nurLesenMelden());
      throw new Error(`${res.status}: ${text}`);
    }
    return (await res.json()) as T;
  } finally {
    _activeUploads--;
  }
}

export interface ChatMsg {
  id: number; user_id: number; name: string | null; avatar_url: string | null;
  text: string; created_at: string | null; mine: boolean; hidden: boolean; report_count: number;
  author_new?: boolean;   // Konto jünger als 24 h -> "neu"-Badge
  like_count?: number; liked?: boolean;   // 👍
  photos?: ChatPhoto[];   // angehaengte Bilder (30.09.2026, vorerst nur Admins koennen senden)
  reply_to?: ChatQuote | null;   // Antwort auf diese Nachricht (13.10.2026)
}

// Zitat des Originals ueber einer Antwort. `missing`: geloescht, verborgen oder nicht sichtbar.
export interface ChatQuote {
  id: number; missing: boolean;
  user_id?: number; name?: string | null; text?: string; photo?: boolean;
}

export interface ChatPhoto { id: number; url: string; thumb_url: string }

export interface ChatRoom {
  scope: string; label: string; url: string; push: boolean;
  unread: number; last_text: string; last_at: string | null;
  last_photo?: boolean;   // letzte Nachricht hat Bilder (Vorschau zeigt dann ein Kamera-Symbol)
  kind?: string;   // spot | dm | session
  other?: { id: number; name: string | null; avatar_url: string | null };  // nur bei dm
}

export interface DmUser { id: number; display_name: string | null; avatar_url: string | null; }

// Bot-Audit (nur Admin): Raeume, in denen der KI-Assistent geschrieben hat, + deren Verlauf.
// `bot_count`/`total_count` = Nachrichten des Bots / im Raum insgesamt.
export interface BotRoom {
  scope: string; kind: string; label: string; url: string;
  bot_count: number; total_count: number; last_text: string; last_at: string | null;
  last_photo?: boolean;
  other?: { id: number; name: string | null; avatar_url: string | null };   // nur bei dm
}
export interface BotMsg {
  id: number; user_id: number; name: string; avatar_url: string | null;
  text: string; hidden: boolean; is_bot: boolean; created_at: string | null;
  photos?: ChatPhoto[];
  /** Nur Bot-Nachrichten im 1:1-Chat: hat der Nutzer sie schon gelesen? */
  read?: boolean;
}

export interface TransferSessionBrief { id: number; place: string | null; water: string | null; started_at: string | null; sport: string; foiling_time_s: number | null; }
export interface Transfer { id: number; status: string; created_at: string | null; other: DmUser | null; session: TransferSessionBrief | null; role?: "sender" | "recipient"; }

export interface ActiveRoom {
  scope: string; label: string; url: string;
  messages: number; last_text: string; last_at: string | null;
}

export interface Foil {
  id: number; brand: string; model: string; size: string;
  span_cm: number; area_cm2: number; thickness_mm: number; thickness_estimated?: boolean; specs_estimated?: boolean;
  aspect_ratio: number | null; mean_chord_cm: number | null; is_baseline: boolean;
  // Durchsuchbare Zweitbezeichnungen (offizielle Produktcodes), „|"-getrennt.
  // NICHT anzeigen — nur zum Filtern, s. server/app/api/foils.py.
  aliases?: string | null;
}

/** Antwort von `/api/sessions/{id}/attitude`. Zeiten sind Session-ms. */
export type BoardAttitude = {
  ok: boolean;
  grund?: string;
  placement?: string | null;
  run?: number | null;
  runs?: number;
  hz?: number;
  rechen_hz?: number;
  quelle_hz?: { accel: number | null; gyro: number | null };
  yaw_fenster_s?: number;
  // Woher der Nullpunkt kommt: aus den erkannten Laeufen (gut), aus dem Mittelteil des
  // Fensters (kein Lauf erkannt) oder notfalls aus dem ganzen Fenster.
  nullpunkt?: "laeufe" | "mittelteil" | "fenster";
  null_pitch_deg?: number;
  null_roll_deg?: number;
  // Montage-Drehung um die Hochachse, die tatsaechlich gerechnet wurde — bei „automatisch" die
  // gefundene. `rot_quelle` sagt, woher sie kommt: manuell | achse | heuristik | achse+heuristik
  // | keine; `rot_klarheit` ist das Eigenwert-Verhaeltnis der Pump-Achse (je groesser, desto
  // eindeutiger liegt das Geraet).
  rot_deg?: number;
  rot_quelle?: string;
  // Vorn/hinten aus der Anfahrt gemessen? false = Vorzeichen von Nicken/Rollen unbekannt.
  richtung_bestimmt?: boolean;
  rot_klarheit?: number | null;
  // Gegenprobe des Gierens am GPS-Kurs: beide messen dasselbe, die Steigung sollte also nahe 1
  // liegen. null, wenn im Lauf zu wenig Kurven liegen. `gier_umgekehrt` = die Aufnahme hat dem
  // Vorzeichen widersprochen und es wurde gedreht.
  gier_gps?: { n: number; kurs_spanne_deg: number; steigung: number; r: number } | null;
  gier_umgekehrt?: boolean;
  // Abmessungen des Foils in ZENTIMETERN fuer die Zeichnung. `gemessen` sagt je Feld, ob der
  // Wert aus den Daten kommt oder eine Annahme ist (die Laengspositionen sind bisher Annahme).
  rig?: {
    foil_span_cm: number; foil_area_cm2: number; foil_chord_cm: number;
    stab_span_cm: number; stab_area_cm2: number; stab_chord_cm: number;
    mast_len_cm: number; board_len_cm: number; shim_deg: number;
    x_foil_cm: number; x_mast_cm: number; x_stab_cm: number; fuse_len_cm: number;
    gemessen: Record<string, boolean>;
    name: { foil: string | null; stab: string | null; board: string | null };
  };
  hat_gyro?: boolean;
  t_ms?: number[];
  pitch_deg?: number[];
  roll_deg?: number[];
  gier_delta_deg?: number[];
  // Senkrechte Auslenkung in cm — BANDBEGRENZT: nur das Auf und Ab im Pumptakt, keine absolute
  // Hoehe. null, wenn das Stueck zu kurz fuers gewaehlte Fenster ist.
  hub_cm?: number[] | null;
  hub_fenster_s?: number;
  // Dieselben Kennzahlen je erkanntem Lauf, in der Reihenfolge der Segmente. In EINEM Abruf
  // mitgerechnet (s. `lage.py`) — die Lauf-Tabelle braucht dafuer keinen Abruf je Zeile.
  laeufe?: {
    lauf: number; ok: boolean;
    pitch_amplitude_deg?: number; roll_amplitude_deg?: number; gier_rms_deg_s?: number;
    pitch_hz?: number | null; hub_fenster_s?: number;
    hub_pp_cm?: number | null; hub_hz?: number | null; hub_sicher?: boolean;
    // Die Montage-Drehung DIESES Laufs. `rot_eigen` = aus dem Lauf selbst gefunden; false
    // heisst, sie ist von der ganzen Aufnahme geerbt (Signal im Lauf zu unklar).
    rot_deg?: number; rot_klarheit?: number | null; rot_eigen?: boolean; rot_quelle?: string;
    // `rot_verrutscht`: die Achse dieses Laufs passt nicht zu den uebrigen (Handy verrutscht
    // oder Fehlgriff). `rot_strittig`: die Richtung dieses Laufs wurde von der klareren
    // Mehrheit ueberstimmt.
    rot_verrutscht?: boolean; rot_strittig?: boolean;
    // Technik-Kennzahlen aus dem Mittelteil (ab 30 s), korrigiert und unkorrigiert; null = zu kurz.
    technik?: TechnikPaar | null;
  }[];
  // Der ausgewaehlte Lauf/Versuch OHNE den Rand von `pad_s` — die Kurven markieren damit, wo er
  // wirklich anfaengt und aufhoert. null, wenn die ganze Aufnahme gezeigt wird.
  auswahl_von_ms?: number | null;
  auswahl_bis_ms?: number | null;
  // Technik-Kennzahlen des gewaehlten Laufs (nur bei `run`), korrigiert und unkorrigiert.
  technik?: (TechnikPaar & { min_s?: number; rand_s?: number }) | null;
  kennzahlen?: {
    pitch_amplitude_deg: number; roll_amplitude_deg: number; gier_rms_deg_s: number;
    pitch_hz: number | null; ruhe_anteil: number; bias_abgezogen: boolean;
    hub_pp_cm?: number | null; hub_hz?: number | null;
    // false = die Bewegung liegt zu dicht an der unteren Bandgrenze, die Zahl ist dann wertlos.
    hub_sicher?: boolean;
  };
};

// Stabilizer (Rear Wing) — NUR die Bezeichnung („GONG Stab Trail L"); Maße pflegen wir nicht,
// es rechnet nichts damit. is_own = eigener, privater Eintrag (nicht im globalen Katalog).
export interface Stab {
  id: number; brand: string; model: string; size: string; is_own?: boolean;
  // Maße, sofern gepflegt (null = Hersteller/Katalog liefert keine).
  span_cm?: number | null; area_cm2?: number | null; specs_estimated?: boolean;
  aliases?: string | null;   // wie bei Foil: nur durchsuchbar, nicht anzeigen
}

// Ein frei gestaltetes Uhr-Layout (= EINE Seite). Element-Format kompakt/positionell:
// [typ, x, y, size, color, flags, extra…] — s. lib/watchLayout.ts + server/app/api/layouts.py.
// authored_* = wo das Layout entworfen wurde (Hinweis + Galerie-Filter, KEINE Schranke).
export type LayoutElement = (number | string)[];
export interface WatchLayout {
  id: number;
  name: string;
  category: "on_foil" | "off_foil" | "pause";
  shape: "round" | "rect" | "semioctagon";
  bg_color: number;
  elements: LayoutElement[];
  published: boolean;
  copied_from_id: number | null;
  authored_w: number | null;
  authored_h: number | null;
  authored_shape: string | null;
  has_freetext: boolean;
  updated_at: string | null;
  author?: string;   // in der Galerie und bei Standard-Layouts
  standard?: boolean;  // Standard-Seite aus der Community (negative ID, server/app/standard_layouts.py)
  copies?: number;   // nur in der Galerie
  // Nutzungs-Ranking (nur in der Galerie): `used_by` = verschiedene Nutzer, die dieses Layout oder
  // eine Kopie davon wirklich eingebunden haben; `unchanged_copies` = davon unverändert.
  used_by?: number;
  unchanged_copies?: number;
}
export type WatchLayoutPatch = Omit<WatchLayout,
  "id" | "published" | "copied_from_id" | "has_freetext" | "updated_at" | "author" | "copies"
  | "used_by" | "unchanged_copies">;
export interface LayoutMeta {
  palette: string[];
  categories: string[];
  shapes: string[];
  max_elements: number;
  max_layouts: number;
  max_text_len: number;
  element_types: Record<string, number>;
}

// Weitere Ausruestung (Wing, Kite, Segel …, 28.11.2026, server/app/api/ausruestung.py) — eigene Eintraege, kein Katalog.
export type AusruestungTyp = "wing" | "kite" | "parawing" | "segel" | "paddel" | "rumpf" | "sonstiges";
export interface AusruestungEintrag { id: number; typ: AusruestungTyp; name: string; groesse: number | null }

// Board — kein Katalog, sondern eigene Einträge des Nutzers.
export interface Board {
  id: number; name: string; volume_l: number | null; length_cm: number | null;
}

export interface SessionEvent {
  id: number; titel: string; team_slug: string; global: boolean; status: string;
  kategorien: string[];          // laufbezogene Kennzahlen des Events (heute sprint_*)
  laeufe_ms: number[];           // Laufstart (Session-ms) je zaehlendem Lauf
  plaetze: { kennzahl: string; sportart: string; rang: number; run_idx?: number }[];
}

export interface Analysis {
  algo_version: string;
  total_distance_m: number | null;
  // Zusatzzahlen je Sportart (19.10.2026, server/app/sportzahlen.py), nur Wind/Motor, nur Detail.
  /** Fliegende Sprints (11.11.2026): bester Wert (m/s), Lauf und Fenster [Start, Ende] in Session-ms je Kennzahl. */
  sprints?: null | { best: Record<string, number>; lauf: Record<string, number>; fenster: Record<string, [number, number]>;
    /** Je Lauf (Index wie segments_json, 16.11.2026): Werte und Fenster je Kennzahl. */
    laeufe?: (Record<string, number> | null)[]; laeufe_fenster?: (Record<string, [number, number]> | null)[];
    /** Rechenfassung (18.11.2026): 7 = Mischstrecke ab 18.11. 07:00 UTC, 6 und aelter = nur Uhr-Tempo. */
    v?: number };
  sport_zahlen?: null | {
    fahrzeit_s?: number; tempo_kmh?: number; tempo_max_kmh?: number; foil_anteil?: number; fahrt_pause_s?: number;
    fahrten?: { laeufe: number; lauf_von: number; lauf_bis: number; t_start_ms: number; dauer_s: number; strecke_m: number; foil_m: number; foil_s: number;
      ab_m?: number; ab_kmh?: number | null; foil_anteil?: number | null;   // ab_*: nur Downwind
      /** Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km der Fahrt — Zeit s, Schnitt km/h, Spur-Indizes. */
      schnellste_1000?: DwBest; schnellste_10000?: DwBest }[];
    /** Downwind: Bestwerte der Session ueber alle Fahrten, Schluessel "1000" / "10000". */
    schnellste?: Record<string, DwBest>;
    wellen?: { anzahl: number; laengste_s: number; laengste_m: number; reiten_s: number; paddeln_s: number | null;   // nur Wave
      // Surffoil (Welle, 28.11.2026, server/app/welle_ozean.py): Wellen innerhalb der Laeufe, nur mit quelle="wellen"
      quelle?: "wellen"; laeufe_mit_welle?: number; verbunden_max?: number; vmax_kmh?: number; wellentempo_kmh?: number;
      richtung_m?: number; entlang_m?: number; rauspumpen_s?: number; anteil?: number | null; pumps_raus?: number | null;
      kurven?: number; bottom_turns?: number; cutbacks?: number; richtung_grad?: number };
  };
  foiling_distance_m: number | null;
  foiling_time_s: number | null;
  max_speed_mps: number | null;
  pump_count: number | null;
  avg_cadence_hz: number | null;
  metrics: Metrics | null;
  track_geojson: any | null;
  segments: any[] | null;
  accel_windows: any[] | null;
  // Zahl der Startversuche (attempts-Preset, reines GPS: >= 2 s ueber ~8 km/h). null = keine
  // Daten -> die Kachel zeigt dann wie frueher nur die Laufzahl.
  start_attempts?: number | null;
}

export interface Metrics {
  num_segments?: number;
  avg_hr?: number | null;
  /** Ø Puls nur ueber die Laeufe (Server rechnet aus der GPS-Spur, 01.11.2026); fehlt ohne Puls oder ohne Laeufe */
  avg_hr_foil?: number | null;
  /** Takt laut Uhr in 1/min (Suunto/SuuntoPlus `cadence`, 16.11.2026) — Angabe der Uhr, keine eigene Erkennung */
  uhr_takt_min?: number | null;
  /** Schwuenge/Carves Ski/Snowboard alpin (02.12.2026, server/app/analysis/schwung.py); je Lauf `segments[].sw_*` */
  schwuenge?: { version: string; n: number; l: number; r: number; g_max?: number; g_max_lauf?: number | null;
    g_mittel?: number; radius_m?: number; dauer_s?: number; pro_min?: number | null; max_lauf_n?: number;
    max_lauf?: number | null;
    /** Last inkl. Schwerkraft (05.12.2026): GPS sqrt(1+g_quer²), acc_* aus der Beschleunigung (1-s-Mittel), beide >= 1 g */
    last_max?: number; last_mittel?: number; acc_max?: number; acc_mittel?: number };
  /** Ski/Snowboard (05.12.2026): Zahl der Abfahrten und erkannte Liftfahrten (Session-ms), zaehlen nicht als Abfahrt */
  abfahrten?: number;
  lifte?: { t_start_ms: number; t_end_ms: number; dauer_s: number; distanz_m: number; kmh: number }[];
  /** Ski/Snowboard (05.12.2026): Hoehenmeter aus der Datei-Hoehe — ab = Summe der Abfahrten, auf = ganze Aufnahme (Lift),
   *  max/min hoechster/tiefster Punkt in m. Fehlt, wenn die Aufnahme keine Hoehe hat. Je Lauf `segments[].sw_hm_ab`,
   *  `sw_gefaelle_pct`, `sw_hoehe_oben`, `sw_hoehe_unten`. */
  hoehe?: { ab: number | null; ab_gesamt: number; auf: number; max: number; min: number; quelle: string; modell?: string };
  /** Nur Seilspringen (26.12.2026, Baustein pumpgleit_003); null = keine brauchbaren Bewegungsdaten. `versuche` = Serien unter
   *  3 Spruengen, `max_lauf` = Index der Serie mit den meisten Spruengen, `liste` nur ohne Spur (lib/laufArt.ts). */
  seil?: { serien: number; versuche: number; spruenge: number; zeit_s: number; takt_min: number | null;
    max_spruenge: number | null; max_lauf: number | null; liste?: any[] } | null;
  /** Nur Skitour (25.12.2026, Baustein schwung_007): Aufstieg ohne Pausen und Lifte; hm_h erst ab 5 min Gehzeit */
  aufstieg?: { hm: number; zeit_s: number; weg_m: number; hm_h: number | null; anzahl: number;
    /** die einzelnen Aufstiege in Lauf-Form (schwung_008), art "auf" — lib/laufArt.ts haengt sie an `segments` */
    liste?: any[] };
  /** Seit 07.12.2026 (Baustein schwung_004): quelle "datei" (Barometer der FIT-Datei) oder "gelaende" (Geländemodell
   *  Copernicus DEM GLO-30, modell "copernicus-glo30"). Fehlt die Höhe ganz, sagt `hoehe_fehlt` warum
   *  (grund: nicht_freigegeben | nicht_geladen | pruefsumme | format | luecke | keine_spur; kacheln = 1°-Kacheln). */
  hoehe_fehlt?: { grund: string; kacheln?: string[]; modell?: string };
  max_hr?: number | null;
  avg_speed_mps?: number | null;
  max_speed_5s_mps?: number | null;
  min_speed_5s_mps?: number | null;
  longest_segment_s?: number;
  farthest_segment_m?: number;
  avg_pump_hz?: number | null;
  max_pump_hz?: number | null;
  min_pump_hz?: number | null;
  detection?: string;   // "model" | "gps_only" | "none"
  // Warum das Handgelenk-Modell uebersprungen wurde ("board" = Handy war am Brett montiert).
  // Ohne das liest sich gps_only wie „Accel-Rate zu niedrig", was dort nicht stimmt.
  model_skipped?: string;
  accel_hz_effective?: number | null;   // tatsächliche Accel-Rate aus den Daten (kann < getaggt)
  accel_abdeckung?: { hz: number; anteil: number } | null;   // Rate wenn der Sensor laeuft / Anteil Foil-Zeit mit Daten (06.12.2026)
  // Das Gerät hat immer wieder dieselbe gespeicherte Position gemeldet statt neu zu messen
  // (Anteil exakter Wiederholungen; ab 60 % gilt die Ortung als eingefroren).
  gps_frozen?: boolean;
  gps_frozen_share?: number;
}

export interface SessionSummary {
  tz?: string | null;   // IANA-Zeitzone des Spots — Uhrzeiten in Spot-Ortszeit anzeigen
  id: number;
  // Stempel der letzten Analyse (Sekunden, aus `sessions.updated_at`) — derselbe Wert, aus dem
  // der Server sein ETag baut. Damit laesst sich beantworten „ist wirklich etwas Neues da?",
  // ohne die ganze Antwort zu vergleichen (Track/Segmente/Accel sind gross).
  data_version?: number | null;
  session_uuid: string;
  sport: string;
  started_at: string;
  ended_at: string | null;
  status: string;
  trim_start_ms?: number | null;
  trim_end_ms?: number | null;
  // Laenge der SAMPLE-Achse in Session-ms (aktive Zeit), nur in der Detailansicht gesetzt.
  // NIE `ended_at - started_at` dafuer rechnen: das ist die Wanduhr-Spanne und bei einer
  // pausierten Aufnahme laenger — der Zuschnitt laeuft in Session-ms und schneidet sonst daneben.
  duration_ms?: number | null;
  // Pausen der Aufnahme als [[session_ms, dauer_ms], …]. Damit wird aus Session-ms eine Uhrzeit
  // (s. src/lib/clock.ts); leer = keine bekannt (alle Plattformen ausser Garmin, und alte Garmins).
  pause_windows?: number[][];
  app_version?: string | null;   // App-Version der Aufnahme (nur Besitzer/Admin sichtbar)
  // Wo das Gerät bei der Aufnahme war: "board" = Handy am Brett befestigt (nur dann ist die
  // Lage-Ansicht sinnvoll), "phone" = am Körper, null = Uhr oder unbekannt. Setzen dürfen das
  // nur Admins — deshalb braucht die Ansicht selbst kein zweites Gate.
  placement?: string | null;
  // Wer „am Brett" gesetzt hat: "auto" = Brett-Automatik der Analyse, "nutzer" = Besitzer.
  placement_quelle?: string | null;
  // „Ort verbergen": `ort_verborgen` = der Server hat Ort und Spur nach Point Nemo
  // versetzt (auch fuer den Besitzer). `ort_sichtbarkeit` ist der EIGENE Zustand
  // dieser Aufnahme: null = wie im Profil, "show", "hide".
  ort_verborgen?: boolean;
  ort_sichtbarkeit?: string | null;
  // „Uhrzeit verbergen" (17.11.2026): started_at/ended_at stehen auf 12:00 Ortszeit des Tages -> nur das Datum zeigen,
  // Laufzeiten relativ zum Start.
  zeit_verborgen?: boolean;
  // Aussortierte Läufe als Zeitfenster [[start_ms, end_ms], …] (ms ab Session-Start).
  // Nur die Auswertung ist betroffen — Rohdaten bleiben, jederzeit zurücknehmbar.
  excluded_ranges?: number[][];
  // Zurückgeholte Fremdkraft-Läufe (Erkennung v2), Zeitfenster in Session-ms. Die noch offenen
  // VORSCHLÄGE stehen in analysis.metrics.fremdkraft_laeufe (t_start_ms/t_end_ms/dauer_s/kmh/
  // puls_antwort_bpm/grund).
  fremdkraft_keep?: number[][];
  owned?: boolean;
  owner_id?: number | null;   // Besitzer — Profilbild verlinkt auf /foiler/<id>
  // Partner-Session (02.12.2026, server/app/federation/session_ansicht.py): Kennung im Netz, Profil-Link auf
  // diesem Knoten (/federation/foiler/<fid>), Instanz des Fahrers (nur fuer Admins geliefert)
  fed_uuid?: string | null;
  owner_link?: string | null;
  heimat?: string | null;
  // Menschliche Sportart-Klassifikation (docs/sport-classification.md). ACHTUNG: `sport` oben ist
  // der Aktivitätstyp AUS DER AUFNAHME — etwas anderes.
  sport_class?: string | null;          // pumpfoil (Default) | wingfoil | foildrive | …
  // Anzeige-Profil der Sportart (server/app/sportprofil.py, 19.10.2026). Fehlt es, gilt das bisherige
  // Verhalten (= Pumpfoil): nur Laeufe auf der Karte, On-Foil-Zahlen vorn, Pump-Zahlen sichtbar.
  sport_profil?: { gruppe: string; karte: "laeufe" | "ganz"; hauptzahl: "foil" | "gesamt"; pumpzahlen: boolean; foil?: boolean } | null;
  perf_frist?: "zu_spaet" | "ausnahme" | null;   // zaehlt nicht im Performance-Board bzw. Admin-Ausnahme (server/app/perf_frist.py)
  data_quality?: string | null;        // ok | false_data | duplicate | test
  sport_source?: string | null;        // default | auto | owner | admin
  needs_classification?: boolean;      // 2 Melder, noch nicht zugeordnet -> in keiner Auswertung
  // Begründung der automatischen Erkennung (nur Besitzer/Admin, nur solange sie gilt). Der Text
  // wird HIER gebaut, nicht am Server: der Server schickt die Messwerte, die Sprache macht die App.
  // Hinweis „sieht nach Wind aus" (19.10.2026): nur Besitzer, Einzelansicht.
  wind_vorschlag?: null | { sportarten: string[]; regel: { dauer_med?: number; tempo_med?: number; anteil_foil?: number; flaeche_km?: number } };
  sport_auto?: {
    hinweis?: string;                  // auto.motor | auto.unklar | regel.wind | regel.welle | regel.pump
    grund?: string;                    // Klartext (deutsch) — nur für Admin/Support, nicht für die UI
    merkmale?: {
      laengster_lauf_s?: number;
      tempo_median_kmh?: number;
      spitze_kmh?: number;
      puls_antwort_bpm?: number | null;
      laeufe?: number;
    };
    // Sportart-Regel (server/app/analysis/sportregel.py), vom Admin angewandt
    regel?: {
      tempo_med?: number; dauer_med?: number; anteil_foil?: number; flaeche_km?: number;
      kueste_km?: number | null; zw_weg_m?: number; zw_kmh?: number; laeufe?: number;
    };
  } | null;
  flag_count?: number;                 // nur Besitzer/Admin (Melder bleiben anonym)
  appeal_text?: string | null;         // eigener Widerspruch
  merged_count?: number;   // >0 = zusammengeführt (auflösbar)
  split_from?: number | null;   // Teil einer getrennten Session (auflösbar), s. server/app/split.py
  split_teile?: number[];       // alle Teile dieser Trennung, zeitlich sortiert
  // Garmin Connect + eigene Aufnahme derselben Fahrt (09.12.2026, server app/garmin_teilbar.py)
  garmin_varianten?: { garmin: number; app: number; netz: "app" | "garmin"; aktiv: "app" | "garmin"; unterschied: boolean } | null;
  // Alle Aufnahmen dieser Fahrt (09.12.2026), nur bei mehr als einer
  aufnahmen?: { id: number; art: "garmin" | "app" | "datei" | "verknuepfung" | "zusammengefuehrt" | "geteilt"; quelle: string | null;
               geraet: string | null; angezeigt: boolean; netz: boolean }[] | null;
  owner_name?: string | null;
  owner_avatar_url?: string | null;
  place_name?: string | null;
  place_water?: string | null;
  spot_id?: number | null;   // Spot-Cluster (Server liefert es; Ziel fuer den Spot-Link)
  caption?: string | null;
  youtube_url?: string | null;
  video_url?: string | null;   // erstes Video jeder Plattform (nur anzeige-fähige Clients)
  thumb_url?: string | null;
  device_label?: string | null;
  quelle?: string | null;   // Federation: Herkunft (App/Plattform) einer Partner-Session, Stufe 1
  plattform?: { bezeichnung?: string | null; url?: string | null; logo?: string | null; icon?: string | null } | null;   // Federation: Kennung der Heimat
  neu_bewerten?: boolean | null;   // eigene Liste: Rueckfrage an der Bewertung
  device_model?: string | null;
  // Kam ein Kreisel mit? Nur die Handy-Recorder liefern einen, Uhren nicht — Gate fuer die
  // Lage-Ansicht (ohne Kreisel gaebe es dort nur eine verrauschte Neigung und kein Gieren).
  has_gyro?: boolean | null;
  // Montage-Drehung des Handys auf dem Brett um die Hochachse (0/90/180/270). Laesst sich NICHT
  // messen: die Neigungs-Hauptachse findet die Achse, nicht die Richtung.
  attitude_rot_deg?: number | null;
  // Fahrergewicht des BESITZERS (kg) — die theoretische Leistung haengt quadratisch davon ab,
  // also muss sie mit SEINEM Gewicht gerechnet werden, egal wer zuschaut. Nur in der
  // Einzel-Session-Ausgabe (Listen zeigen keine Leistung).
  owner_weight_kg?: number | null;
  share_token?: string | null;   // nur dem Besitzer geliefert (öffentlicher Teilen-Link gesetzt?)
  /** Events, fuer die die Session zaehlt (Wertung je Lauf, 16.11.2026). */
  events?: SessionEvent[] | null;
  photos?: { id: number; url: string; thumb_url?: string | null }[];  // im öffentlichen Payload (/s/<token>)
  videos?: SessionVideo[];  // im öffentlichen Payload (/s/<token>)
  photo_count?: number;
  like_count?: number;
  /** sichtbare Kommentare (02.11.2026) */
  comment_count?: number;
  /** Inhaber hat Kommentare abgeschaltet (nur Detailansicht) */
  comments_off?: boolean;
  liked?: boolean;
  track_preview?: string | null;
  foil_id?: number | null;
  foil?: { id: number; brand: string; model: string; size: string; span_cm?: number; area_cm2?: number; thickness_mm?: number; thickness_estimated?: boolean; aspect_ratio: number | null; is_default?: boolean } | null;
  // Aufgeloestes restliches Setup (Stab/Mast/Shim/Board) — je Komponente sagt *_is_default,
  // ob der Wert von den Nutzer-Standards geerbt ist oder fuer diese Session explizit gesetzt.
  setup?: {
    stab?: { id: number; brand: string; model: string; size: string; is_default?: boolean };
    mast_len_cm?: number; mast_is_default?: boolean;
    shim_deg?: number; shim_is_default?: boolean;
    board?: { id: number; name: string; volume_l: number | null; length_cm: number | null; is_default?: boolean };
    ausruestung?: AusruestungEintrag[];
    // Fahrergewicht dieser Session (kg); fehlt bei fremden Sessions, wenn der Besitzer es verbirgt.
    weight_kg?: number; weight_is_default?: boolean;
  } | null;
  transfer_to?: string | null;   // offene Übertragung an diesen Empfänger (eigene Liste)
  analysis: Analysis | null;
}

export interface SpotNotePhoto { id: number; url: string; thumb_url: string | null }
export interface SpotNote {
  id: number; user_id: number; name: string | null; avatar_url: string | null;
  text: string; photos: SpotNotePhoto[];
  like_count: number; liked: boolean; my_report: boolean;
  updated_at: string | null; mine: boolean;
}
export interface SpotNotesOut {
  spot_id: number; notes: SpotNote[]; can_write: boolean; max_photos: number; max_text: number;
}

export interface SpotWeatherDay {
  date: string; code: number | null; tmax: number | null; tmin: number | null;
  wind_max: number | null; gust_max: number | null; dir: number | null; precip: number | null;
}
export interface SpotWeather {
  lat: number; lon: number;
  weather: {
    current: { temp: number | null; wind: number | null; dir: number | null; code: number | null };
    days: SpotWeatherDay[];
    wind_unit: string;
  } | null;
  pegel: { station: string; water: string | null; value: number | null; unit: string; timestamp: string | null; trend: number | null; km: number } | null;
  water?: { current: number | null; min: number | null; max: number | null; avg: number | null; at: string | null; source: string } | null;
}

export interface HistoryPoint {
  session_id: number;
  started_at: string;
  sport?: string;          // Sportart der Session (NULL = pumpfoil); fehlt bei aelteren Servern, 10.12.2026
  distance: number;
  duration: number;
  speed: number;
  glide: number;
  pump_hz: number | null;
  avg_pump_hz: number | null;
  avg_speed: number | null;
  pumps: number;
  runs: number;
  foiling_km: number;
  run_s?: number;          // Summe der Laufzeiten (s) — fuer die Ø Laufzeit (Σ run_s / Σ run_n), 20.11.2026
  run_n?: number;          // Zahl der Laeufe mit Dauer
  run_idx: Partial<Record<"distance" | "duration" | "speed" | "glide", number | null>>;
}

export interface RecordSet {
  distance: StatRecord;
  duration: StatRecord;
  speed: StatRecord;
  glide: StatRecord;
  runs: StatRecord;
  // Fun-Rekorde (Session-bezogen); optional für ältere Server-Antworten.
  session_distance?: StatRecord;
  session_total?: StatRecord;      // nur Wind-Sportarten (19.10.2026)
  session_time?: StatRecord;
  session_pumps?: StatRecord;
  max_hr?: StatRecord;
  early_bird?: StatRecord;   // Wert = Sekunden seit Mitternacht (Sonnenzeit)
  night_owl?: StatRecord;
  // Einziger Rekord OHNE Session: Summe der Carves > 180° eines NUTZERS im Zeitraum.
  // session_id/started_at/spot/track_preview sind hier immer null -> Kachel verlinkt nicht.
  carves180?: StatRecord;
  // Rekorde je Sportart (20.10.2026, server/app/sportrekorde.py) — der Server liefert nur die der Sportart.
  jibe_quote?: StatRecord; tack_quote?: StatRecord; vmg_best?: StatRecord; upwind_m?: StatRecord;
  jibes_foil?: StatRecord; ride_longest?: StatRecord; ride_farthest?: StatRecord;
  paddle_success?: StatRecord; paddle_quote?: StatRecord; paddle_foil_longest?: StatRecord; paddle_attempts?: StatRecord;
  wake_longest?: StatRecord; wake_time?: StatRecord; dw_ab?: StatRecord; dw_ab_speed?: StatRecord; dw_km1?: StatRecord; dw_km10?: StatRecord;
  waves?: StatRecord; wave_longest?: StatRecord; wave_farthest?: StatRecord; wave_top_speed?: StatRecord; waves_in_row?: StatRecord;
  sprint_100m?: StatRecord; sprint_60s?: StatRecord;   // nur Pumpfoil/Foil Scoot (17.11.2026)
  carve_last_max?: StatRecord; turns_ride_max?: StatRecord;   // nur Ski/Snowboard alpin (02.12.2026)
}

export type SyncStart = { gestartet?: boolean; laeuft?: boolean };
export type SyncStand = {
  laeuft: boolean;
  gesamt: number;
  fertig: number;
  schritt: string | null;
  ergebnis: string | null;
  // Dasselbe Ergebnis strukturiert — daraus baut die Oberflaeche die uebersetzten Gruende.
  daten: Record<string, unknown> | null;
};

export type ImportSport = {
  sport_key: string;      // Schluessel des Anbieters (COROS-Code, Suunto-activityId, Polar-Name)
  label: string;          // lesbarer Name
  importieren: boolean;
  gesehen: number;        // wie oft dieser Modus schon aufgetaucht ist
};

export type CommunityRecords = Record<string, RecordSet>;

/** Ein Foil-Band für Rekorde/Bestenlisten (GET /api/community/foil-bands).
 *
 *  `art`: "alle" | "eigenes" | "flaeche" | "ar". Bei `eigenes` kommen zusätzlich `foil` (Name des
 *  Referenz-Foils) und `ar_von`/`ar_bis` mit — das Fenster ist ±15 % Fläche und ±2 AR um das
 *  eigene Foil. Fläche und AR sind nachweislich unabhängig (r = −0,12), deshalb beides.
 *  `sessions`/`fahrer` sind die echten Zahlen des Bandes, nicht geschätzt. */
export type FoilBand = {
  key: string;
  art: "alle" | "eigenes" | "flaeche" | "ar";
  sessions: number;
  fahrer: number;
  von: number | null;
  bis: number | null;
  foil?: string;
  ar_von?: number;
  ar_bis?: number;
};

// Carve-Erkennung (Accel-Zentripetal-g-Modell, nur Anzeige). g = Kurvenlage je Track-Punkt;
// carves = erkannte Carves mit Grad-Bucket (s=90–180 als <180 / m=180–360 / l=>360).
/** Tempo-Verteilung: `a` = Sekunden je Stufe, `g` = davon in erkannten Gleitphasen, `g_basis` = Sekunden der Laeufe,
 *  fuer die Gleiten ueberhaupt bekannt ist (pg-1). */
export interface TempoHist { breite_kmh: number; a: number[]; g: number[]; g_basis: number[] }
export interface TempoEigen extends TempoHist {
  sessions: number; unvollstaendig: number;
  foils: { id: number; label: string; s: number }[]; spots: { id: number; label: string; s: number }[];
  sportarten?: string[];   // eigene Sportarten mit Sessions (01.12.2026)
  art?: "foil" | "fahrt";  // fahrt = ganze Fahrt in Bewegung (Sportarten mit Gesamtzahl vorn, 09.12.2026)
}
/** Foil mit Community-Vergleich (ab min_fahrer Fahrern), fuer die Suche „Alle Fahrer auf …". */
export interface TempoFoilEintrag { id: number; label: string; fahrer: number }
/** Community je Foil: Anteile in Promille (Mittel ueber die Fahrer), erst ab `min_fahrer`. */
export interface TempoFoil extends Partial<TempoHist> { breite_kmh: number; fahrer: number; sessions: number; min_fahrer: number; genug: boolean }

export interface MusikMixOut {
  id: number; name: string; cfg: any; published: boolean; geladen: number; exportiert: number; eigen: boolean; author: string | null;
  updated_at: string | null;
}

export interface CarveData {
  g: number[];   // Zentripetal-g je Track-Punkt (0 = keine Kurvenlage) — grobe Fallback-Färbung
  // Ski/Snowboard alpin (Gruppe schnee, 05.12.2026): Carves = Schwuenge aus analysis/schwung.py, dann zusaetzlich
  // mittlere Quer-g, Radius, Tempo und Dauer je Schwung (fehlen bei allen anderen Sportarten).
  carves: { i0: number; i1: number; peak_g: number; rot: number; dir: "L" | "R"; bucket: "s" | "m" | "l";
            g_mittel?: number; radius_m?: number; v_kmh?: number; dauer_s?: number;
            // Last je Schwung inkl. Schwerkraft (05.12.2026): last_g* aus GPS, acc_* aus der Beschleunigung (wenn vorhanden)
            last_g?: number; last_g_max?: number; acc_mittel?: number; acc_max?: number }[];
  // Nur Schnee (05.12.2026): Last in g je Track-Punkt (0 ausserhalb der Laeufe; Beschleunigung, sonst GPS)
  // und Liftfahrten als Track-Index-Bereiche [i0, i1].
  last?: number[];
  lifte?: [number, number][];
  arcs: [number, number, number][][];  // feine 25-Hz-Polylinie je Carve: [lat, lon, g] auf Catmull-Rom
  counts: { s: number; m: number; l: number };
}

// Einzel-Rekord je Spot (von einer Session/einem Lauf gewonnen -> mit Rekordhalter).
export interface SpotRecHolder {
  user_id?: number | null;   // fuer den Online-Punkt am Profilbild (Server additiv seit 01.10.2026)
  value: number;
  session_id: number | null;
  run_idx?: number | null;
  name?: string | null;
  started_at?: string | null;
  tz?: string | null;
}

// Kennzahlen je Spot (Spot-Vergleich unter der Karte).
export interface SpotAgg {
  spot: string;
  spot_id: number | null;
  sessions: number;
  runs: number;
  pumps: number;
  foilers: number;
  foiling_km: number;
  onfoil_s: number;
  longest_run: SpotRecHolder | null;   // weitester Einzel-Lauf (m) + Halter
  top_speed: SpotRecHolder | null;     // Topspeed (km/h) + Halter
}

/** „Neu bei deinen Sessions" (03.11.2026): Kommentar oder Likes (je Session zusammengefasst) anderer. */
export interface Aktivitaet {
  typ: "comment" | "like";
  at: string;
  session_id: number;
  started_at: string | null;
  spot: string | null;
  user: { id: number; name: string; avatar_url: string | null };
  anzahl?: number;        // like: Likes im Zeitraum (der genannte ist der neueste)
  message_id?: number;    // comment
  antwort?: boolean;      // comment: Antwort auf einen eigenen Kommentar (auch unter fremder Session), 10.12.2026
  text?: string;          // comment, gekuerzt
}

export interface CommunitySession {
  /** Federation: Session einer Partner-Instanz */
  link?: string; heimat?: string;
  user_id?: number | null;   // fuer den Online-Punkt am Profilbild (Server additiv seit 01.10.2026)
  // "board" = Handy war am Brett (Feed + „alle"-Tab haengen das an die
  // Geraete-Bezeichnung); null = Uhr oder Handy am Koerper.
  placement?: string | null;
  sport_class?: string | null;   // null/"pumpfoil" = Pumpfoilen; sonst kennzeichnet die Karte es
  // Setup der Aufnahme (Session-Wert, sonst Standard des Besitzers). Je Teil optional —
  // fehlt es, zeigt die Karte den Chip gar nicht.
  setup?: { stab?: { brand: string; model: string; size: string }; mast_len_cm?: number;
            board?: { name: string } } | null;
  tz?: string | null;   // IANA-Zeitzone des Spots — Uhrzeiten in Spot-Ortszeit anzeigen
  session_id: number;
  started_at: string | null;
  ended_at?: string | null;
  name: string | null;
  author_new?: boolean;   // Konto jünger als 24 h -> "neu"-Badge
  avatar_url: string | null;
  spot: string | null;
  caption?: string | null;
  track_preview?: string | null;
  runs: number;
  foiling_km: number;
  gesamt_km?: number | null;      // Gesamtstrecke (19.10.2026), Wind zeigt sie zuerst
  sport_profil?: { gruppe: string; karte: string; hauptzahl: string; pumpzahlen: boolean; foil?: boolean } | null;
  max_speed_mps: number | null;
  detection: string | null;
  like_count?: number;
  /** sichtbare Kommentare (02.11.2026) */
  comment_count?: number;
  liked?: boolean;
  photo_count?: number;
  thumb_url?: string | null;
  youtube_url?: string | null;
  video_url?: string | null;   // erstes Video jeder Plattform (nur anzeige-fähige Clients)
  foil?: { id: number; brand: string; model: string; size: string } | null;
  device_label?: string | null;
}

// Tages-Gruppe (ein Nutzer, ein Tag, ein Spot) aus /community/sessions-grouped.
// count===1 -> als normale Kachel rendern; count>=2 -> Akkordeon. Stats sind Tages-Summen
// (Speed = Maximum). `sessions` = die Einzel-Sessions, neueste zuerst.
export interface CommunityGroup {
  kind: "group";
  heimat?: string;   // Federation
  user_id: number;
  name: string | null;
  avatar_url: string | null;
  author_new?: boolean;
  date: string;            // lokaler Kalendertag (YYYY-MM-DD, Spot-Ortszeit)
  spot: string | null;
  tz?: string | null;
  count: number;
  foiling_km: number;
  foiling_time_s: number;
  pump_count: number;
  max_speed_mps: number | null;
  track_previews?: string[];   // Kombi-Minimap(s) der Läufe — je Spot eine (nur bei count>=2)
  sessions: CommunitySession[];
}

export interface SessionSocial {
  like_count: number;
  liked: boolean;
  fake_count: number;
  my_fake: boolean;
  inappropriate_count: number;
  my_inappropriate: boolean;
  photos: { id: number; url: string; thumb_url?: string | null }[];
  videos: SessionVideo[];
  blocked_media?: number;   // gesperrte Fotos + Videos (Hinweis, 12.11.2026)
}

export interface SessionVideo {
  id: number;
  youtube_url: string;
}

export interface AdminMedium {
  art: "photo" | "video"; id: number; session_id: number; url: string | null; youtube_url: string | null;
  blocked: boolean; freigabe_offen: boolean; name: string | null; spot: string | null;
  user_id: number; user_hidden: boolean; user_blocked: boolean;
}

export interface AdminMediaPending {
  art: "photo" | "video"; id: number; session_id: number; url: string | null; youtube_url: string | null;
  created_at: string | null; spot: string | null;
  besitzer: { id: number; name: string | null; seit: string | null; hidden: boolean; blocked: boolean };
}

export interface AdminMediaReport {
  art: "photo" | "video"; id: number; session_id: number; url: string | null; youtube_url: string | null;
  blocked: boolean; report_count: number; zuletzt: string | null; besitzer: { id: number; name: string | null };
  spot: string | null; melder: { name: string | null; at: string | null }[];
}

export interface CommunityPhoto {
  user_id?: number | null;   // fuer den Online-Punkt am Profilbild (Server additiv seit 01.10.2026)
  tz?: string | null;   // IANA-Zeitzone des Spots — Uhrzeiten in Spot-Ortszeit anzeigen
  kind?: "photo" | "video";
  photo_id?: number;
  video_id?: number;   // fuer „Medium melden" (12.11.2026)
  url: string | null;
  thumb_url?: string | null;
  youtube_url?: string | null;
  session_id: number;
  started_at: string | null;
  name: string | null;
  avatar_url: string | null;
  spot: string | null;
  caption?: string | null;
  like_count?: number;
  liked?: boolean;
  my_inappropriate?: boolean;
}

export interface PerfSession { tag: string | null; punkte: number; mitmachen: number; vorlaeufig?: boolean; zaehlt?: boolean;
  kategorien: { kategorie: string; wert: number; dauer_s?: number; platz: number; feld: number; punkte: number }[] }

export interface SaisonZeile { user_id: number | null; fid?: number | null; heimat?: string | null; name: string; avatar_url?: string | null; land?: string | null; punkte: number;
  platzpunkte: number; tage: number; rank: number | null;   // null nur in der Ø-Liste: noch zu wenige Tage
  kats?: Record<string, number>; schnitt?: number }   // Platzpunkte je Kategorie (04.12.2026, aeltere Server ohne)

/** Zeile der Tageswertung (/performance/tag): Platz mit Gleichstand, `punkte` nach der Saison-Regel (0 = keine). */
export interface PerfTagZeile {
  user_id: number | null; name: string; avatar_url: string | null; land?: string | null; heimat?: string | null;
  wert: number; dauer_s?: number;   // dauer_s nur beim laengsten Lauf (Server seit 02.01.2027)
  platz: number; punkte: number; session_id: number | null; run_idx?: number; sportarten?: string[];
}
export interface PerfTag {
  sport: string; tag: string; ab: string; heute: string; vorlaeufig: boolean; min_feld: number; quellen: string[];
  // mitmachen: 1 Punkt fuer jede Zeile dieser Liste (nur Zeit auf dem Foil; einmal je Tag)
  kategorien: Record<string, { feld: number; gewertet: boolean; mitmachen: number; top: PerfTagZeile[]; ich: PerfTagZeile | null; freunde: PerfTagZeile[] }>;
}
export interface LeaderRow {
  user_id?: number | null;   // fuer den Online-Punkt am Profilbild (Server additiv seit 01.10.2026)
  name: string;
  avatar_url: string | null;
  sessions: number;
  runs: number;
  spots: number;
  pumps: number;
  distance_m?: number;   // On-Foil-Strecke/-Zeit gesamt im Zeitraum (01.11.2026)
  time_s?: number;
  run_distance_m?: number;   // bester einzelner Lauf
  run_time_s?: number;
  ride_total_m?: number;   // laengste ganze Fahrt (Gesamtstrecke), Reiter nur bei Wind/Paddeln
  sprint_100m_mps?: number;   // fliegende 100 m / Minute, nur Pumpfoil/Foil Scoot (17.11.2026)
  sprint_60s_mps?: number;
  session_id?: number | null;   // nur bei Einzellauf-Listen: die Session des besten Laufs
  rank?: number;   // nur in `me`: die eigene Stelle, wenn sie nicht unter den ersten 10 ist
  land?: string | null;   // Nationalitaet (ISO-Code), nur wenn selbst eingestellt (02.11.2026)
  /** Gemischte Ansicht (z. B. Pumpfoil + Foil Scoot, 08.11.2026): Sportart(en) dieser Zeile fuers Abzeichen. */
  sportarten?: string[];
}
export interface Leaders {
  // Quellen der gezeigten Daten (server community.quellen), klein unter der Liste.
  quellen?: string[];
  sessions: LeaderRow[];
  runs: LeaderRow[];
  spots: LeaderRow[];
  pumps: LeaderRow[];
  distance?: LeaderRow[];
  time?: LeaderRow[];
  run_distance?: LeaderRow[];
  run_time?: LeaderRow[];
  ride_total?: LeaderRow[];
  sprint_100m?: LeaderRow[];
  sprint_60s?: LeaderRow[];
  me?: Record<string, LeaderRow | null>;   // eigene Zeile unter Platz 10 je Liste (01.11.2026)
  freunde?: Record<string, LeaderRow[]>;    // Freunde unter Platz 10 je Liste, mit echtem Rang (04.12.2026)
}

export interface Profile {
  id: number;        // eigene Nutzer-ID — fuer den Link auf die eigene Foiler-Seite
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  is_admin: boolean;
  show_online?: boolean;   // gruener Online-Punkt fuer andere sichtbar (Profil-Schalter, Standard an)
  chat_photos?: boolean;   // darf Bilder im Chat anhaengen (Server-Schalter, s. schalter.py)
  language: string;
  beta?: boolean;   // Beta-Features (z. B. Polar-BLE-Recorder) nur für Allowlist-User
  foil_sensitivity?: string;   // persönliche Erkennungs-Empfindlichkeit (normal|light|attempts)
  pump_unit?: "hz" | "ppm";    // Anzeige-Einheit der Pump-Kadenz (nur Darstellung, ppm = Hz×60)
  social_allowed?: boolean;   // false = unter 13, UGC/Feed/Chat gesperrt (Apple-Vorgabe)
  // Soll dieses Konto einmalig zum Einrichtungs-Assistenten geleitet werden? Die Regel liegt
  // KOMPLETT im Server (api/settings.onboarding_faellig, Stichtag) — hier nur gehorchen, nicht
  // nachbauen. Heute immer false: die Weiche ist aus.
  onboarding_due?: boolean;
  // Eigene Sessions, die auf eine Zuordnung warten (docs/sport-classification.md) + die neueste
  // davon, damit der Hinweis direkt dorthin verlinkt.
  needs_classification?: number;
  needs_classification_id?: number | null;
  // Aussortierte eigene Aufnahmen (nicht als Pumpfoilen gezählt, noch keiner Sportart zugeordnet):
  // Anzahl am Tab, und wie viele davon frisch sind (letzte 7 Tage) — nur die heben den Tab hervor.
  sorted_out?: number;
  sorted_out_new?: number;
}

export interface AdminUser {
  id: number;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  is_admin: boolean;
  blocked: boolean;
  hidden: boolean;
  new?: boolean;            // Konto jünger als 24 h
  social_allowed?: boolean; // false = age-gated (<13) -> Feed/Chat gesperrt
  age_bracket?: string | null;   // zuletzt gemeldete Altersspanne (under13|13-15|16-17|18+)
  created_at: string | null;
  last_seen_at: string | null;   // zuletzt aktiv (Admin)
  sessions: number;
  watches?: AdminWatch[];        // gepaarte Uhren (Plattform + Modell + Version)
  oauth?: string[];              // Login-Identitäten (google|apple|strava|garmin)
  links?: string[];              // Import-Konten (polar|coros|suunto|strava)
}

/** Admin: Sportart je Nutzer (docs/sport-classification.md). */
/** Zeile in Admin › Performance (server/app/perf_sperre.py, uebersicht) */
export interface AdminPerfFahrer {
  id: number; name: string | null; avatar_url: string | null; blocked: boolean;
  nicht_selbst: number;           // gemeldete Sessions, die der Fahrer nicht selbst umgestellt hat (Sortierung)
  gemeldet: number;
  zahl: Record<"offen" | "admin" | "selbst" | "geloescht" | "pumpfoil", number>;
  meldungen: { id: number; tag: string | null; stand: "offen" | "admin" | "selbst" | "geloescht" | "pumpfoil"; sport: string;
    melder: number; notiz: string | null; widerspruch: string | null }[];
  standard: string | null;        // null = Standard-Sportart nie eingestellt (gilt als Pumpfoil)
  sessions: number; selbst: number; selbst_andere: number; gewertet: number; ungeklaert: number;
  sportarten: Record<string, number>;
  sperre: { jahr: number; grund: string | null; am: string | null } | null;
}

export interface AdminUserSport {
  id: number;
  display_name: string | null;
  avatar_url: string | null;
  default_sport_class: string;    // Profil-Standard für KÜNFTIGE Sessions
  sessions: number;
  open_classifications: number;   // noch offene Aufforderungen (needs_classification)
  sessions_unjudged: number;      // ohne menschliches Urteil -> „alle setzen" würde sie ändern
  sessions_judged: number;        // von Besitzer/Admin eingeordnet -> bleiben unverändert
}

export interface AdminWatch {
  platform: string | null;       // garmin | wear | apple
  name: string;                  // Modellname (partmap) oder Label
  version: string | null;        // gemeldete App-Version
  last_seen_at: string | null;
}

export interface AdminUserActivity {
  today: number; week: number; month: number; total: number;
  new_today: number; new_week: number; new_month: number; inactive_week: number;
}

// Sortierung der Nutzerliste.
export type UserSort = "id" | "seen" | "created" | "sessions";

// Anklickbare Statistik-Kacheln = Klick-Filter der Nutzerliste.
export type StatKey = "today" | "week" | "month" | "total" | "new_today" | "new_week" | "new_month" | "inactive_week";

// Kategorie-Filter der Nutzerverwaltung (alle default true).
export interface UserFilter { normal: boolean; tester: boolean; admin: boolean; new: boolean;
  // Federation-Zustimmung (07.12.2026): Ja mit Stufe 2 / Ja Stufe 1 / Nein / nie gefragt — fehlend = an
  fed_s2?: boolean; fed_s1?: boolean; fed_nein?: boolean; fed_offen?: boolean; }
// Eigene Session im Zwischenzustand (recording/live) — Datenquelle der Live-Upload-Karte.
// upload_total ist null, bis die Clients expected_chunks senden (Phase 3) -> UI zeigt dann
// unbestimmt „lädt hoch" statt %.
export interface InProgressSession {
  id: number;
  session_uuid: string;
  started_at: string;
  tz?: string | null;
  status: string;
  device_label?: string | null;
  upload_received: number;
  upload_total: number | null;
  gps_received: number;
  accel_received: number;
  has_gps: boolean;
  last_received_at?: string | null;
  /** danach ist eine neuere Session vollstaendig angekommen -> nicht mehr von der Uhr holbar */
  ueberholt?: boolean;   // Zeitpunkt des letzten Chunks; für Stall-Erkennung (>5 min)
  placement?: string | null;   // "phone" + status "live" = Handy nimmt gerade auf (Live-Upload)
}

export interface CommunityStatsData {
  foilers: number; spots: number; sessions: number; pumps: number;
  /** vermutlich gerade auf dem Wasser (devices.gerade_aktiv); 0 = Zusatz weglassen */
  pumping_now?: number;
}

export interface LiveWatch {
  device_id: number;
  device: string;
  last_seen_at: string;
  last_seen_age_s: number;
  state: "probably_recording" | "paused" | "uploaded";
}

function userFilterQS(f?: UserFilter): string {
  if (!f) return "";
  // Nur explizit ausgeschaltete Klassen senden (Server-Default = true).
  return (["normal", "tester", "admin", "new", "fed_s2", "fed_s1", "fed_nein", "fed_offen"] as const)
    .filter((k) => f[k] === false).map((k) => `&${k}=false`).join("");
}

export interface AdminPhoto {
  id: number;
  url: string;
  session_id: number;
  blocked: boolean;
  user_id?: number; user_hidden?: boolean; user_blocked?: boolean; freigabe_offen?: boolean;   // 12.11.2026
  name: string | null;
  spot: string | null;
}

export interface AdminOverview {
  users: number; users_blocked: number; admins: number;
  sessions: number; sessions_deleted: number; pumpfoil: number;
  flagged: number; fake: number; reported: number; photos: number; photos_blocked: number; likes: number;
}

export interface AdminPending {
  flagged: number; fake: number; suspect?: number; chat?: number;
  // Seit 18.09.2026 auch diese drei — sie waren nur im Reiter zu sehen, also erst nach dem
  // Aufmachen. `feedback` zaehlt die UNGESTERNTEN: der Stern hebt ein Zitat auf, er hakt
  // nichts ab. `social` = wartende Kanaele + gemeldete Videos. `spots` = ausgeblendete
  // Spot-Beschreibungen, die auf eine Entscheidung warten.
  social?: number; feedback?: number; spots?: number;
  photos?: number; bewertungen?: number; users?: number;   // users = als NEU markiert (< 24 h)   // 12.11.2026: Warteraum + Medien-Meldungen, offene Bewertungen
  teams?: number;   // Teams, die auf Freigabe ihres Auftritts warten (31.10.2026)
  total: number;
}

export interface AdminStatsBucket {
  date: string; new_users: number; active_users: number;
  // ZWEI verschiedene Daten je Session, nicht dasselbe (s. `api/admin.py`):
  //   sessions = an diesem Tag GEFAHREN, imported = an diesem Tag ueber eine
  //   Kontoverknuepfung (Suunto/Polar/COROS) bei uns ANGEKOMMEN.
  // Eine Nachhol-Aktion der Kontoverknuepfungen bringt 1000 alte Fahrten an einem Tag —
  // die gehoeren in `imported`, nicht in `sessions`.
  sessions: number; imported: number; photos: number; likes: number; comments: number; chat: number;
  // Je Plattform die Zahl der NUTZER, die an dem Tag etwas uebertragen haben — nicht die Zahl
  // der Sessions. Wer ein Konto neu verknuepft, holt seine ganze Historie auf einmal nach; als
  // Sessionzahl waere das ein Ausreisser, als Nutzerzahl ist es eine 1.
  p_garmin: number; p_apple: number; p_wear: number; p_zepp: number; p_phone_android: number; p_phone_ios: number;
  // Sessions ohne Geraet, aufgeschluesselt nach Quelle (Praefix der session_uuid):
  // Kontoverknuepfungen und hochgeladene Dateien.
  p_suunto: number; p_polar: number; p_coros: number; p_datei: number; p_huawei: number; p_garmin_connect: number;
  // Wer hat an dem Tag ueber welchen Client HEREINGESCHAUT — ohne jede Aufnahme. Quelle ist
  // `client_seen`: eine Zeile je Nutzer, Client und Tag, kein Zugriffs-Protokoll. Die Reihe
  // beginnt am 12.09.2026, vorher wurde das nicht festgehalten.
  c_web: number; c_android: number; c_ios: number; c_unbekannt: number;
  // Seitenaufrufe der oeffentlichen Website — Tageszahlen, keine Nutzer. Gezaehlt von der
  // LAUFENDEN Seite (POST /api/app/hit), nicht aus dem Zugriffs-Log: dort sind 87 % der
  // Aufrufe unsere eigenen Pruefungen, und wiederkehrende Besucher holen die Seite aus dem
  // Service-Worker-Cache. `h_bot` sind die, die sich per User-Agent als Crawler ausweisen.
  h_web: number; h_bot: number;
  // KI-Zugang (MCP), ab 25.09.2026. `mcp_users` = verschiedene Nutzer AN DEM TAG, `mcp_calls` =
  // Einzelaufrufe an dem Tag. Quelle ist `mcp_call_stats` (ein Zaehler je Tag, Nutzer und
  // Werkzeug) — wann genau und mit welchen Angaben jemand gefragt hat, steht nirgends.
  mcp_users: number; mcp_calls: number;
}
export interface AdminStatsSeries {
  period: string;
  buckets: AdminStatsBucket[];
  totals: { new_users: number; active_users: number; sessions: number; imported: number;
            photos: number; likes: number; comments: number; chat: number;
            p_garmin: number; p_apple: number; p_wear: number; p_zepp: number; p_phone_android: number; p_phone_ios: number;
            p_suunto: number; p_polar: number; p_coros: number; p_datei: number; p_huawei: number; p_garmin_connect: number;
            c_web: number; c_android: number; c_ios: number; c_unbekannt: number;
            h_web: number; h_bot: number;
            // KI-Zugang: wie viele LEUTE im Fenster gefragt haben (verschiedene Nutzer, nicht die
            // Summe der Tageswerte) und wie viele Einzelaufrufe es insgesamt waren.
            mcp_users: number; mcp_calls: number };
  /** Fenster-Summe je Werkzeug — zeigt, welche Aufrufe wirklich gebraucht werden. */
  mcp_werkzeuge?: Record<string, number>;
  /** Je Reihe, die Personen zaehlt (active_users, mcp_users): Fensterlaenge in Tagen ("0" =
   *  seit Beginn) → Tag → VERSCHIEDENE Nutzer im nachlaufenden Fenster. */
  fenster_distinct?: Record<string, Record<string, Record<string, number>>>;
}

/** Systemzustand des Servers (Admin). Feldnamen wie im Server (`api/health.py`) — deutsch, weil
 *  der Admin-Bereich deutsch ist und eine Übersetzungsebene hier nur Fehler einbaut. */
export interface SystemHealth {
  zeit: number;
  system: { kernel: string; rechner: string; kerne: number; cpu_modell: string; uptime_s: number };
  cpu: { auslastung: number | null; last: number[] | null; last_je_kern: number | null };
  speicher: {
    total: number; verfuegbar: number; benutzt: number; prozent: number | null;
    cached: number; puffer: number; swap_total: number; swap_benutzt: number; swap_prozent: number | null;
  };
  platten: { pfad: string; geraet: string; typ: string; total: number; benutzt: number; frei: number; prozent: number | null }[];
  prozesse: {
    anzahl: number;
    nach_cpu: { pid: number; nutzer: string; cpu: number; mem: number; rss: number; laufzeit_s: number; name: string }[];
    nach_speicher: { pid: number; nutzer: string; cpu: number; mem: number; rss: number; laufzeit_s: number; name: string }[];
  };
  dienste: { name: string; zustand: string; seit: string }[];
  timer: { name: string; zustand: string; letzte: number | null; naechste: number | null }[];
  fehlerhafte_units: string[];
  postgres: {
    groesse?: number; verbindungen?: number; max_verbindungen?: number; aktive_abfragen?: number;
    laengste_abfrage_s?: number; tabellen?: { name: string; bytes: number }[]; fehler?: string;
  };
  backup: { pfad: string; stand?: number; alter_h?: number; bytes?: number; secrets_da?: boolean; fehler?: string };
  oom_24h: number | null;
  medien_bytes: number | null;
  warnungen: { stufe: "rot" | "gelb"; schluessel: string; text: string }[];
}

/** Messreihen fuer die Verlaufsdiagramme — eigener Endpunkt, damit das 10-Sekunden-Pollen der
 *  Momentaufnahme klein bleibt. Serverseitig auf <= 600 Punkte verdichtet. */
export interface SystemVerlauf {
  fenster: number;
  messungen: number;
  punkte: { t: number; cpu: number | null; speicher: number | null; swap: number | null; last1: number | null; root: number | null; tmp: number | null }[];
}

export interface NewsBanner { version: number; enabled: boolean; texts: Record<string, string>; updated_at?: string | null; }

export interface AdminBlock {
  id: number; created_at: string | null;
  blocker: { id: number; email: string | null; display_name: string | null };
  blocked: { id: number; email: string | null; display_name: string | null };
}

export interface AdminAuditEntry {
  id: number; action: string; target_type: string; target_id: number | null;
  detail: string | null; at: string | null; admin: string | null;
}

export interface AdminSession {
  session_id: number;
  started_at: string | null;
  name: string | null;
  email: string | null;
  spot: string | null;
  sport: string;
  is_pumpfoil: boolean;
  pumpfoil_override?: boolean | null;   // false = admin-aussortiert
  deleted: boolean;
  flagged: boolean;
  mod_ok: boolean;
  inappropriate: number;
  fake: number;
  gated_runs?: number;   // vom Physik-Gate verworfene Läufe (>40 km/h)
  likes: number;
  photos: number;
  reporters?: { name: string | null; kind: string; at: string | null }[];
}

export interface RawData {
  gps_t_ms: number[];
  gps_speed_mps: (number | null)[];
  gps_lat: (number | null)[];
  gps_lon: (number | null)[];
  accel_hz_effective: number;
  accel_t_ms: number[];
  accel_mag_g: number[];
  accel_band_g: number[];
}

export interface LabelItem {
  id: number;
  t_start_ms: number;
  t_end_ms: number;
  label: string;
}

// Eine Lauflaengen-Klasse der Brett-Lage-Auswertung (/api/community/board-attitude).
// `takt_hz` und `hub_cm` duerfen fehlen — beide brauchen einen erkannten Pumptakt; `hub_laeufe`
// sagt, auf wie vielen Laeufen die Hub-Zahl steht. KEIN Gieren: das ist die gewaehlte Route,
// keine Aussage ueber Technik oder Foil (Jan, 24.09.2026).
/** Technik-Kennzahlen eines Laufs bzw. Median ueber Laeufe (lage.py `technik_kennzahlen`). */
export type Technik = {
  pump_nicken_deg: number | null; pump_rollen_deg: number | null; wackeln_deg: number | null;
  kurvenlage_deg: number | null; hub_cm: number | null; takt_hz: number | null;
  gier_deg_s?: number | null; mitte_s?: number; laeufe?: number;
};
/** Pumpzuege in der Kurve bzw. geradeaus (lage.py `kurve_gerade`); zuege/laeufe = worauf es steht. */
export type KurveGeradeSeite = { zuege: number; laeufe?: number; takt_hz: number | null; nicken_deg: number | null; hub_cm: number | null;
  rollen_deg?: number | null; wackeln_deg?: number | null; kurvenlage_deg?: number | null; gier_deg_s?: number | null };
export type KurveGerade = { kurve: KurveGeradeSeite | null; gerade: KurveGeradeSeite | null };
/** Mit und ohne Fliehkraft-Korrektur; null = Lauf zu kurz (unter 30 s) bzw. nichts auswertbar. */
export type TechnikPaar = { mit: Technik | null; ohne: Technik | null; kurve_gerade?: KurveGerade | null;
  /** "mitte" = Lauf ab 30 s, ruhiger Mittelteil; "ganz" = Lauf unter 30 s, ueber den ganzen Lauf. */
  teil?: "mitte" | "ganz";
  /** Lange Laeufe: Phase „ganzer Lauf" — dieselbe Rechnung mit Anfang und Ende. */
  ganz?: TechnikPaar | null;
  /** Kurve/gerade aus der UNKORRIGIERTEN Rechnung (Umschalter korrigiert | unkorrigiert). */
  kurve_gerade_ohne?: KurveGerade | null };

export type BoardKlasse = {
  klasse: string; laeufe: number; pitch_deg: number; roll_deg: number | null;
  takt_hz: number | null; takt_laeufe: number; hub_cm: number | null; hub_laeufe: number;
};

export interface BewertungAntworten {
  sterne?: number;
  laeufe?: "alle" | "fehlen" | "zuviele" | "zerstueckelt";
  laeufe_echt?: number;
  pumps?: "wenig" | "passt" | "viel" | "weiss_nicht";
  tempo_ok?: boolean;
  probleme?: boolean;
  probleme_art?: string[];
}
export type BewertungStatus = "offen" | "rueckfrage" | "erledigt";
export interface AdminBewertung extends Bewertung {
  id: number; session_id: number; user_id: number; name: string | null; sprache: string | null; gefahren: string | null;
  status: BewertungStatus; status_notiz: string; status_at: string | null; antwort_fahrer: string;
}
export interface Bewertung {
  antworten: BewertungAntworten;
  kommentar: string;
  schnappschuss: Record<string, unknown>;
  aktualisiert: string | null;
  rueckfrage?: { text: string; am: string | null } | null;   // unsere Rueckfrage, bis neu bewertet
}

export interface TanzAbschnitt {
  start_ms: number; ende_ms: number | null; vorschlag: string | null; gewaehlt: string | null;
  quelle: string; tempo: number | null; dreh: number | null;
  server_vorschlag?: string | null;   // Server-Erkennung (server/app/tanz_server.py), Version in TanzDaten
  server_top3?: { tanz: string; prozent: number }[];   // die drei besten mit Sicherheit in % (25.10.2026)
  uhr_top3?: { tanz: string; prozent: number }[];      // dasselbe nach der Uhr-Rechnung (Tanz.mc), aus den Rohdaten
}
export interface TanzDaten { abschnitte: TanzAbschnitt[]; taenze: string[]; server_version?: string }

// Eine Zeile der Uhren-Auswertung (scripts/uhren-qualitaet.py). `weg`: "app" = mit unserer App aufgenommen,
// "gc" = ueber die Garmin-Connect-Verknuepfung importiert (15.11.2026). `vollstaendig` = % ganz angekommener Sessions.
export type AdminAbstuerze = {
  tage: number;
  modelle: { modell: string; plattform: string | null; geraete: number; geraete_mit_absturz: number;
    bisher_lauf: number; bisher_speicher: number; bisher_layout: number;
    log_lauf: number; log_speicher: number; log_layout: number; log_phasen: Record<string, number> }[];
  letzte: { at: string; art: string; phase: number | null; kb: number | null; app_version: string | null;
    modell: string; device_id: number; user_id: number }[];
};

export interface WatchQualityRow {
  plattform: string; modell: string; sessions: number; nutzer: number;
  accel_hz: number | null; gps_only: number; ortung_steht: number | null;
  guete_gut: number | null; hacc_m: number | null;
  puls_wechsel: number | null; puls_tot: number | null; puls_sessions: number;
  // Ab welcher App-Version gezaehlt wurde bzw. nur aeltere Aufnahmen (15.10.2026).
  accel_ab?: string | null; accel_alt?: boolean;
  puls_ab?: string | null; puls_alt?: boolean;
  urteil: string;
  weg?: string; vollstaendig?: number; mit_accel?: number;   // % Sessions mit Beschleunigung >= 15 Hz
  laengste_accel_s?: number | null;   // laengste vollstaendige Session mit Bewegungsdaten (21.11.2026)
}

export type FoilStatWerte = { sessions: number; users: number; avg_speed_kmh: number | null; meters_per_pump: number | null; best_distance_m: number | null; best_duration_s: number | null; avg_pump_hz: number | null; laeufe?: number };

// GPS-Kunst-Event (18.11.2026, server app/api/kunst.py)
/** Linie eines Bildes: Striche (einer je Lauf, seit 18.11.2026); aeltere Bilder sind ein einzelner Strich. */
export type KunstLinieDaten = [number, number][][] | [number, number][];
export type KunstBild = { id: number; linie: KunstLinieDaten; eigen?: boolean; herz?: boolean; entfernt?: string | null; meldungen?: number; karte?: boolean;
  /** nur fuer Admins (01.12.2026): wer, welche Session, welches Zeitfenster */
  admin?: { user_id: number; name: string | null; session_id: number; von_ms: number; bis_ms: number; herzen?: number } };
export type KunstErgebnis = { bild_id: number; platz: number; herzen: number; user_id: number; session_id: number | null;
  linie: KunstLinieDaten; name: string | null; avatar_url: string | null; spot: string | null; karte?: boolean; foto?: string | null; laeufe?: { s: number; m: number }[];
  /** nur fuer Admins (20.12.2026): Zeitfenster fuer den Art-Reiter */
  admin?: { von_ms: number; bis_ms: number } };
export type KunstRunde = { nr: number; start: string; ende: string; einreichen_bis?: string; abstimmen_bis: string; phase: "kommt" | "einreichen" | "abstimmen" | "fertig";
  anzahl: number; herzen_vergeben: number; galerie: KunstBild[]; ergebnis?: KunstErgebnis[];
  eigen: (KunstBild & { session_id: number; von_ms: number; bis_ms: number; drehung: number; entfernt: string | null }) | null };
export type KunstEvent = { event_id: number; titel: string; herzen_je_runde: number; teilnehmen: boolean; moderieren: boolean;
  admin: boolean; test: boolean; phasen: Record<string, string>; runden_tage: number; abstimmen_tage: number; runden: KunstRunde[] };

export type LaufAuswahl = "dauer" | "tempo" | "minute" | "m100" | "effizienz" | "ruhig" | "gleiten" | "puls" | "foilwechsel";
export const api = {
  register: (email: string, password: string, display_name?: string, language?: string) =>
    req<{ access_token: string }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, display_name, language }),
    }),
  getProfile: () => req<Profile>("/api/auth/me"),
  polarStatus: () => req<{ available: boolean; linked: boolean; last_sync_at: string | null; expired?: boolean }>("/api/integrations/polar/status"),
  polarConnect: () => req<{ authorize_url: string }>("/api/integrations/polar/connect"),
  // S-014: Rueckweg vom Hersteller MIT Login abschliessen (s. server/app/api/verknuepfung.py).
  verknuepfungAbschliessen: (pfad: string, body: { code: string | null; state: string | null; error: string | null }) =>
    req<{ weiter: string | null; titel?: string | null; text?: string | null }>(
      `/api/integrations/${pfad}/abschliessen`, { method: "POST", body: JSON.stringify(body) }),
  // Release-Stand fuer die Tabelle oben auf /changelog. Die Live-Spalte kommt aus derselben
  // Quelle wie der Update-Hinweis in den Apps (appmeta), damit beides nicht auseinanderlaeuft.
  appReleases: () => req<{
    live: { name: string; version: string; store_url: string; note?: string }[];
    review: { name: string; version: string; note: string; items?: string[] }[];
    next: { name: string; version: string; note: string; items?: string[] }[];
  }>("/api/app/releases?ohne_sport=1"),   // Web zeigt den Sportarten-Stand als eigenen Abschnitt
  // Wind am Spot waehrend der Session (Open-Meteo-Modell, server/app/sessionwind.py), 19.10.2026.
  sessionWind: (id: number) => req<{ wind: null | {
    quelle: string;
    stunden: { t: string; kmh: number; richtung: number; boeen_kmh: number | null }[];
    mittel: { kmh_min: number; kmh_max: number; kmh_mittel: number; richtung: number; boeen_max_kmh: number | null } | null;
    vorhersage?: boolean;   // teils noch Vorhersage (19.10.2026)
  }; vergleich?: null | { wind_von: number; wind_bis: number; sessions: number; foil_kmh_mittel: number; foil_kmh: number } }>(`/api/sessions/${id}/wind`),
  // Wenden/Halsen (Wind-Sportarten, nur Anzeige; server/app/manoever.py), 19.10.2026.
  sessionManoever: (id: number) => req<{
    items: { i: number; t_ms: number; typ: "wende" | "halse"; durch: boolean; drehung: number }[];
    zahlen: null | { wende: { durch: number; ab: number }; halse: { durch: number; ab: number }; max_je_lauf?: number };
    // Wenden/Halsen AUF DEM FOIL je Lauf, Reihenfolge wie analysis.segments (26.10.2026, Wunsch eines Nutzers).
    je_lauf?: { wende: number; halse: number }[];
    hoehe?: null | { vmg_max_kmh: number; vmg_mittel_kmh: number | null; am_wind_anteil: number | null; hoehe_m: number; winkel_med: number | null };
    // Je Fahrt (20.10.2026), zugeordnet ueber t_start_ms wie in sport_zahlen.fahrten.
    fahrten?: { t_start_ms: number; wende_durch: number; wende: number; halse_durch: number; halse: number;
                hoehe_m: number | null; vmg_max_kmh: number | null; wind_kmh: number | null }[];
  }>(`/api/sessions/${id}/manoever`),
  // Wake thief: Welle gegen gepumpt, Pumps nur im gepumpten Teil (nur Anzeige; server/app/welle_pumpen.py), 20.10.2026.
  sessionWelleOzean: (id: number) => req<null | { linien: [number, number][][]; richtung_grad?: number;
    wellen: { lauf: number; t0_ms: number; dauer_s: number; strecke_m: number; vmax_kmh: number; tempo_kmh: number; kurven: number }[];
    kurven_liste?: { typ: "bottom" | "cutback" | "kurve"; lat: number; lon: number; t_ms: number; winkel: number }[] }>(`/api/sessions/${id}/welle-ozean`),
  sessionWellePumpen: (id: number) => req<null | {
    welle_s: number; welle_m: number; gepumpt_s: number; gepumpt_m: number; pumps: number;
    pumps_pro_min: number | null; laengste_welle_s: number; abschnitte: [number, number][]; linien: [number, number][][];
  }>(`/api/sessions/${id}/welle-pumpen`),
  // Paddelschlaege + Paddle-up-Versuche (nur SUP mit Accel, nur Anzeige; server/app/paddel.py), 20.10.2026.
  sessionPaddel: (id: number) => req<null | {
    schlaege: number; schlaege_pro_min: number | null; m_pro_schlag?: number | null; auf_foil: number; kurz: number; schlag_pkt?: [number, number][];
    versuche: { t_ms: number; sprint_s: number; schlaege: number; staerke: number; max_kmh: number | null; linie?: [number, number][]; schlag_pkt?: [number, number][];
                ergebnis: "foil" | "kurz" | "nein"; foil_s?: number; schnell_s?: number }[];
  }>(`/api/sessions/${id}/paddel`),
  // Stand je Sportart (19.10.2026) — Abschnitt auf /changelog, Quelle server/app/data/sportarten_stand.json.
  // Wenden/Halsen-Quote im Verlauf (19.10.2026): je Monat, aus dem Manoever-Cache.
  manoeverVerlauf: (userId?: number) => req<{ monate: { monat: string; sessions: number; wende_durch: number; wende: number; halse_durch: number; halse: number }[] }>(`/api/sessions/manoever-verlauf${userId ? `?user_id=${userId}` : ""}`),
  // Erfolg auf dem Foil im Verlauf (20.10.2026): Zaehler je Session, /verlauf rechnet die Quoten je Fenster.
  sportVerlauf: (userId?: number) => req<{ session_id: number; started_at: string; sport: string; [k: string]: number | string }[]>(`/api/sessions/sport-verlauf${userId ? `?user_id=${userId}` : ""}`),
  // Eigene Bestwerte je Sportart (20.10.2026): eine Zeile je Sportart.
  sportRekorde: (period = "all", userId?: number) => req<{ sportarten: { sport: string; rekorde: Record<string, { session_id: number; value: number; started_at: string | null; spot: string | null; tz: string | null }> }[] }>(`/api/sessions/sport-rekorde?period=${period}${userId ? `&user_id=${userId}` : ""}`),
  // Jahresbilanz je Sportart (19.10.2026): eigene Sessions je Kalenderjahr.
  jahresbilanz: (userId?: number) => req<{ jahre: { jahr: number; sportarten: { sport: string; sessions: number; stunden: number; km: number; foil_km: number }[] }[] }>(`/api/sessions/jahresbilanz${userId ? `?user_id=${userId}` : ""}`),
  // Security-Reviews fuer /changelog (server/app/data/security_reviews.json) — nur Erledigtes.
  securityReviews: () => req<{ reviews: { datum: string; titel: string; text: string;
                                          punkte: { bereich: string; text: string }[] }[] }>("/api/app/security-reviews"),
  sportStatus: () => req<{
    stand: string;
    status: Record<string, string>;
    merkmale: { id: string; name: string }[];
    sportarten: { id: string; name: string; gruppe: string;
                  merkmale: { id: string; status: string; text: string; seit: string | null }[] }[];
    // Fuer alle Sportarten gleich (19.10.2026), eigener Abschnitt ueber den Sportarten.
    allgemein_titel?: string;
    allgemein?: { id: string; name: string; status: string; text: string; seit: string | null }[];
  }>("/api/app/sport-status"),

  /** Oeffentliche Foiler-Seite eines Nutzers. Anmeldung noetig; was drin steht, entscheidet
   *  der Server nach den Schaltern des Nutzers (`public_profile` in den Einstellungen). */
  // `als`: Vorschau der EIGENEN Seite, so wie Freunde bzw. alle anderen sie sehen (04.11.2026; fremde Seiten ignorieren es).
  foilerProfil: (id: number, titel = true, als?: "freunde" | "alle") => req<{
    vorschau_ausgeblendet?: boolean;   // nur mit als=alle: die Seite ist fuer andere abgeschaltet
    supporter?: { stufe: number; tage_jahr: number };   // Supporter-Badge (23.10.2026)
    team_abzeichen?: TeamAbzeichen[];   // Event-Abzeichen, Plaetze 1–3 (Teams Stufe 3)
    land?: string | null;               // Nationalitaet (ISO-Code), 05.11.2026
    teams?: { slug: string; name: string; logo_url: string | null; farbe: string | null; land: string | null }[];   // nur freigegebene
    id: number; name: string | null; avatar_url: string | null;
    ich: boolean; aus: boolean;
    // Aus Sicht des Betrachters (Freunde, 15.10.2026) + Gewicht nur fuer Freunde und einen selbst.
    freundschaft?: Freundschaft; freundschaft_moeglich?: boolean; gewicht_kg?: number | null;
    zeigt: { join: boolean; watch: boolean; foil: boolean; homespot: boolean; records: boolean;
             media: boolean; spots: boolean; sessions: boolean; titles: boolean;
             channel: boolean };
    seit?: string; homespot?: string | null; homespot_id?: number | null; uhren?: string[];
    kanal?: string | null;   // freigegebener YouTube-Kanal (nur der, kein pending)
    foils?: { brand: string; model: string; size: string }[];
    rekorde?: OverallStats;
    // Alle Medien an eigenen Sessions, neueste zuerst (Fotos + verlinkte YouTube-Videos).
    medien?: { kind: "photo" | "video"; url: string | null; thumb_url: string | null;
               youtube_url: string | null; session_id: number; started_at: string | null }[];
    // Spots, zu denen er eine Beschreibung geschrieben hat.
    spot_notizen?: { spot_id: number; name: string; area_name?: string | null }[];
    // Rekorde, die er AKTUELL haelt (12 Monate): community-weit und je Spot.
    // basis: "accel" = unter Aufnahmen MIT Bewegungssensor, "gps" = unter denen ohne.
    // Zwei getrennte Zeilen, damit jede Gleiches mit Gleichem vergleicht.
    titel?: { metric: string; value: number; basis: "accel" | "gps";
              started_at?: string | null; spot?: string | null; session_id?: number | null }[];
    spot_titel?: { metric: string; value: number; spot_id: number; spot?: string;
                   started_at?: string | null; session_id?: number | null;
                   // true = er ist dort der einzige Fahrer, haelt also zwangslaeufig alles
                   allein?: boolean }[];
    // Die letzten fuenf Sessions — dieselbe Form wie die eigene Liste, ohne Besitzer-Felder.
    sessions?: SessionSummary[];
  }>(`/api/community/foiler/${id}?${new URLSearchParams({ ...(titel ? {} : { titel: "false" }), ...(als ? { als } : {}) })}`),
  // Nur die Rekord-Titel (03.11.2026): die Seite laedt ohne sie und holt sie danach.
  foilerTitel: (id: number, als?: "freunde" | "alle") => req<Pick<Awaited<ReturnType<typeof api.foilerProfil>>, "titel" | "spot_titel">>(`/api/community/foiler/${id}/titel${als ? `?als=${als}` : ""}`),

  // Der Changelog selbst — seit 07.09.2026 aus der Datenbank, nicht mehr fest im Code.
  // `plattform`/`version` sind fuer die nativen Apps gedacht (der Server markiert dann, was
  // erst ein Update bringt); die PWA ist immer aktuell und schickt sie deshalb nicht.
  changelog: () => req<{
    days: { date: string; items: { text: string; img?: string; img_alt?: string;
                                   mit_update?: string }[] }[];
    latest: string;
  }>("/api/app/changelog"),

  // Uhren-Auswertung fuer /watch-stats: Snapshot aus scripts/uhren-qualitaet.py.
  watchQuality: () => req<{
    stand: string; sessions?: number; nutzer?: number; stunden?: number;
    // Garmin-Connect-Importe getrennt (15.11.2026), gleiche Felder; alte Apps lesen nur `modelle`.
    modelle_konto?: WatchQualityRow[];
    modelle: WatchQualityRow[];
  }>("/api/app/watch-quality"),

  // Die drei Sync-Aufrufe STOSSEN nur an und antworten sofort — der Import laeuft im
  // Hintergrund, sonst laeuft der Apache-Proxy in den Timeout (502 beim Nutzer, 07.09.).
  // Den Stand holt `syncProgress`.
  polarSync: () => req<SyncStart>("/api/integrations/polar/sync", { method: "POST" }),
  syncProgress: (provider: "polar" | "suunto" | "coros") =>
    req<SyncStand>(provider === "coros" ? "/api/integrations/coros/mcp/sync-progress"
                                        : `/api/integrations/${provider}/sync-progress`),

  // Sportart-Modi eines verknuepften Kontos: welche der Nutzer tatsaechlich uebertraegt und
  // welche davon er importieren will. Fuer alle drei Anbieter derselbe Vertrag (server:
  // app/importsports.py) — deshalb ein Aufrufpaar mit dem Anbieter als Parameter.
  importSports: (provider: "polar" | "suunto" | "coros" | "garmin") =>
    req<{ sports: ImportSport[] }>(
      provider === "coros" ? "/api/integrations/coros/mcp/sports"
                           : `/api/integrations/${provider}/sports`),
  setImportSports: (provider: "polar" | "suunto" | "coros" | "garmin", wahl: Record<string, boolean>) =>
    req<{ ok: boolean; geaendert: number; sports: ImportSport[] }>(
      provider === "coros" ? "/api/integrations/coros/mcp/sports"
                           : `/api/integrations/${provider}/sports`,
      { method: "PUT", body: JSON.stringify(wahl) }),
  polarUnlink: () => req<{ ok: boolean }>("/api/integrations/polar", { method: "DELETE" }),
  // Tanz-App (21.10.2026): Abschnitte einer eigenen Tanz-Session (sport == "dance") lesen/korrigieren.
  // „Rate this analysis" (22.10.2026): nur Besitzer; Admin-Liste unter /api/admin/bewertungen.
  bewertung: (sid: number) => req<{ bewertung: Bewertung | null; laeufe_jetzt: number | null }>(`/api/sessions/${sid}/bewertung`),
  bewertungSpeichern: (sid: number, antworten: BewertungAntworten, kommentar: string) =>
    req<{ bewertung: Bewertung }>(`/api/sessions/${sid}/bewertung`, { method: "PUT", body: JSON.stringify({ antworten, kommentar }) }),
  adminPerfAusnahme: (id: number, an: boolean, notiz: string) =>
    req<{ ok: boolean; perf_frist: "zu_spaet" | "ausnahme" | null }>(`/api/admin/sessions/${id}/perf-ausnahme`, { method: "PUT", body: JSON.stringify({ an, notiz }) }),
  adminAbstuerze: (tage = 30) => req<AdminAbstuerze>(`/api/admin/abstuerze?tage=${tage}`),
  adminBewertungen: (erledigte = false) => req<{ bewertungen: AdminBewertung[]; anzahl_erledigt: number }>(`/api/admin/bewertungen${erledigte ? "?erledigte=true" : ""}`),
  adminBewertungStatus: (id: number, status: BewertungStatus, notiz?: string, antwort?: string) =>
    req<{ id: number; status: BewertungStatus; status_notiz: string; antwort_fahrer: string }>(`/api/admin/bewertungen/${id}`, { method: "PUT", body: JSON.stringify({ status, notiz, antwort }) }),
  supporterStufen: (ids: number[]) => req<{ stufen: Record<string, number> }>(`/api/supporter?ids=${ids.join(",")}`),
  adminSupporter: () => req<{ nutzer: { user_id: number; name: string | null; tage_jahr: number; beitraege: number; zuletzt: string | null; sichtbar: boolean; stufe: number; quellen: Record<string, number> }[]; fenster_tage: number; stufen: Record<string, number>; quellen: string[] }>("/api/admin/supporter"),
  adminSupporterNutzer: (uid: number) => req<{ id: number; quelle: string; at: string; notiz: string }[]>(`/api/admin/supporter/${uid}`),
  adminSupporterHinzu: (b: { user_id: number; quelle: string; notiz: string; am?: string }) => req<{ id: number }>("/api/admin/supporter", { method: "POST", body: JSON.stringify(b) }),
  adminSupporterWeg: (id: number) => req<{ ok: boolean }>(`/api/admin/supporter/beitrag/${id}`, { method: "DELETE" }),
  adminBewertungLoeschen: (id: number) => req<{ ok: boolean }>(`/api/admin/bewertungen/${id}`, { method: "DELETE" }),
  tanzAbschnitte: (sid: number) => req<TanzDaten>(`/api/sessions/${sid}/tanz`),
  tanzKorrigieren: (sid: number, abschnitte: { index: number; gewaehlt: string | null }[]) =>
    req<TanzDaten>(`/api/sessions/${sid}/tanz`, { method: "PUT", body: JSON.stringify({ abschnitte }) }),

  // Garmin Connect (05.11.2026, server/app/api/garmin.py): verknuepfen, Aktivitaeten kommen per Push.
  garminStatus: () => req<{ available: boolean; linked: boolean; limit?: boolean; last_sync_at: string | null; activity_export: boolean }>("/api/integrations/garmin/status"),
  garminConnect: () => req<{ authorize_url: string }>("/api/integrations/garmin/connect"),
  garminUnlink: () => req<{ ok: boolean }>("/api/integrations/garmin", { method: "DELETE" }),
  corosStatus: () => req<{ available: boolean; linked: boolean; last_sync_at: string | null }>("/api/integrations/coros/status"),
  corosConnect: () => req<{ authorize_url: string }>("/api/integrations/coros/connect"),
  corosUnlink: () => req<{ ok: boolean }>("/api/integrations/coros", { method: "DELETE" }),
  // COROS ueber den MCP-Server: der Weg ohne Partner-Vertrag (server/app/api/coros_mcp.py).
  corosMcpStatus: () => req<{ available: boolean; linked: boolean; last_sync_at: string | null; expired?: boolean }>("/api/integrations/coros/mcp/status"),
  corosMcpConnect: () => req<{ authorize_url: string }>("/api/integrations/coros/mcp/connect"),
  corosMcpSync: () => req<SyncStart>("/api/integrations/coros/mcp/sync", { method: "POST" }),
  corosMcpUnlink: () => req<{ ok: boolean }>("/api/integrations/coros/mcp", { method: "DELETE" }),

  getPumpTruth: (id: number, runIdx: number | null) =>
    req<{ run_idx: number | null; takes: { take: number; times_ms: number[] }[]; next_take: number }>(
      `/api/sessions/${id}/pump-truth${runIdx != null ? `?run_idx=${runIdx}` : ""}`),
  savePumpTruth: (id: number, timesMs: number[], runIdx: number | null) =>
    req<{ ok: boolean; saved: number; take: number; n_takes: number }>(`/api/sessions/${id}/pump-truth`, {
      method: "PUT", body: JSON.stringify({ times_ms: timesMs, run_idx: runIdx }),
    }),
  deletePumpTruth: (id: number, runIdx: number | null) =>
    req<{ ok: boolean; deleted: number }>(`/api/sessions/${id}/pump-truth${runIdx != null ? `?run_idx=${runIdx}` : ""}`, { method: "DELETE" }),
  comparePumpTruth: (id: number, runIdx: number | null) =>
    req<{
      n_takes: number; ref_take?: number; consensus_n?: number; consensus_ms: number[];
      takes: { take: number; n: number; offset_ms: number; matched: number; jitter_ms: number; is_ref: boolean }[];
      verdict: "verified" | "unverified" | "implausible"; n_plausible: number; foil_s: number | null;
      quality: { take: number; n: number; cadence_hz: number; coverage: number; recall: number | null; jitter_ms: number | null; plausible: boolean }[];
    }>(`/api/sessions/${id}/pump-truth/compare${runIdx != null ? `?run_idx=${runIdx}` : ""}`),

  suuntoStatus: () => req<{ available: boolean; linked: boolean; last_sync_at: string | null; expired?: boolean }>("/api/integrations/suunto/status"),
  suuntoConnect: () => req<{ authorize_url: string }>("/api/integrations/suunto/connect"),
  // `reasons`: warum etwas NICHT importiert wurde, je Fall gezaehlt (s. `suunto._grund_code`).
  suuntoSync: () => req<SyncStart>("/api/integrations/suunto/sync", { method: "POST" }),
  suuntoUnlink: () => req<{ ok: boolean }>("/api/integrations/suunto", { method: "DELETE" }),

  stravaStatus: () => req<{ available: boolean; linked: boolean; last_sync_at: string | null }>("/api/integrations/strava/status"),
  stravaConnect: () => req<{ authorize_url: string }>("/api/integrations/strava/connect"),
  stravaSync: () => req<{ imported: number; skipped: number; message?: string }>("/api/integrations/strava/sync", { method: "POST" }),
  stravaUnlink: () => req<{ ok: boolean }>("/api/integrations/strava", { method: "DELETE" }),

  publicVideos: () => req<{ videos: { id: string; title: string; published: string }[]; channel: string }>("/api/public/videos"),

  mySpots: () => req<{ spot: string; count: number }[]>("/api/sessions/my-spots"),
  mySpotsStats: () => req<MeinSpot[]>("/api/sessions/my-spots-stats"),
  // Habe ICH an diesem Spot schon aufgenommen? Zaehlt bewusst JEDE eigene Aufnahme dort, auch
  // aussortierte und solche ohne erkannten Lauf (die haengen an gar keinem Spot und werden
  // serverseitig geometrisch gefunden). Gate fuer „Namen vorschlagen".
  spotMine: (spotId: number) =>
    req<{ mine: boolean; sessions: number }>(`/api/sessions/spot-mine?spot_id=${spotId}`),
  // `runs` = je Lauf eine eigene Linie (seit 31.08.); `track` = die komplette Aufnahme, bleibt
  // fuer draussen laufende App-Versionen erhalten. Neue Clients nehmen `runs`, wenn nicht leer.
  spotTracks: (spot: string) => req<{ session_id: number; started_at: string | null; foiling_km: number; track: [number, number, number | null][]; runs: [number, number, number | null][][] }[]>(
    `/api/sessions/spot-tracks?spot=${encodeURIComponent(spot)}`),

  // Als BLOB laden, nicht als JSON-Objekt: der Export traegt je Session die GPS-Spur und wird
  // dreistellig MB gross (bei 657 Sessions ~134 MB). `req` wuerde ihn parsen und die
  // Speicherfunktion ihn danach wieder serialisieren — dreimal dasselbe im Speicher, und auf
  // Android hat genau das die App zerlegt (02.09.). Hier reicht der rohe Datenstrom.
  exportMyDataBlob: async () => {
    const token = getToken();
    const res = await fetch("/api/auth/me/export", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
    return res.blob();
  },

  // --- Spot-Beschreibungen (je Nutzer ein Textblock + Fotos pro Spot) ---
  spotNotes: (spotId: number) => req<SpotNotesOut>(`/api/community/spot/${spotId}/notes`),
  saveSpotNote: (spotId: number, text: string) =>
    req<{ ok: boolean; id: number }>(`/api/community/spot/${spotId}/note`,
      { method: "PUT", body: JSON.stringify({ text }) }),
  deleteSpotNote: (spotId: number) =>
    req<{ ok: boolean }>(`/api/community/spot/${spotId}/note`, { method: "DELETE" }),
  // Foto-Upload geht ueber denselben Weg wie Session-Fotos (multipart, Bild vorher verkleinert).
  uploadSpotNotePhoto: async (spotId: number, file: File) =>
    uploadFile<SpotNotePhoto>(`/api/community/spot/${spotId}/note/photos`, await downscaleImage(file)),
  mySpotSessionPhotos: (spotId: number) =>
    req<{ id: number; url: string; thumb_url: string | null; started_at: string | null }[]>(
      `/api/community/spot/${spotId}/my-session-photos`),
  adoptSpotNotePhoto: (spotId: number, photoId: number) =>
    req<SpotNotePhoto>(`/api/community/spot/${spotId}/note/photos/from-session?photo_id=${photoId}`,
      { method: "POST" }),
  deleteSpotNotePhoto: (spotId: number, photoId: number) =>
    req<{ ok: boolean }>(`/api/community/spot/${spotId}/note/photos/${photoId}`, { method: "DELETE" }),
  sortSpotNotePhotos: (spotId: number, photoIds: number[]) =>
    req<{ ok: boolean }>(`/api/community/spot/${spotId}/note/photos/order`,
      { method: "PUT", body: JSON.stringify({ photo_ids: photoIds }) }),
  likeSpotNote: (noteId: number) =>
    req<{ liked: boolean; like_count: number }>(`/api/community/spot/notes/${noteId}/like`, { method: "POST" }),
  reportSpotNote: (noteId: number) =>
    req<{ reported: boolean; hidden: boolean }>(`/api/community/spot/notes/${noteId}/report`, { method: "POST" }),

  // Datei-Export EINER EIGENEN Session (GPX/FIT). Bewusst nicht als <a href> verlinkbar: der
  // Endpunkt verlangt den Token im Header, ein Link wuerde ihn in die URL zwingen (steht dann in
  // History/Server-Logs). Daher fetch + Blob; der Dateiname kommt vom Server (Content-Disposition),
  // damit Web und kuenftige Clients denselben Namen benutzen.
  // zip = alle Rohdaten als CSV (ganze Aufnahme), original = Originaldaten unveraendert (04.10.2026).
  sessionExport: async (id: number, kind: "gpx" | "fit" | "zip" | "original"): Promise<{ blob: Blob; name: string }> => {
    const tok = getToken();
    const res = await fetch(kind === "original" ? `/api/sessions/${id}/export-original` : `/api/sessions/${id}/export.${kind}`, {
      headers: tok ? { Authorization: `Bearer ${tok}` } : {},
    });
    if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
    const cd = res.headers.get("Content-Disposition") || "";
    const m = /filename="([^"]+)"/.exec(cd);
    return { blob: await res.blob(), name: m?.[1] || `pumpfoil-${id}.${kind}` };
  },
  // Gruene Spots „gerade aktiv" (Regeln: server devices.aktive_spots).
  // `friends`: Freunde, die gerade pumpen, mit ihrem Spot (je Betrachter, s. app/freunde.py).
  /** Demo-Modus: gruene Spots + „gerade am Pumpen" zu einem vergangenen Zeitpunkt (nur Admin). */
  adminDemoAktiv: (t: string) =>
    req<{ spots: number[]; area: number[]; pumping_now: number; friends: [];
      freunde: { user_id: number; name: string | null; avatar_url: string | null; spot_id: number; spot: string }[] }>(`/api/admin/demo-aktiv?t=${encodeURIComponent(t)}`),
  spotActive: () => req<{ spots: number[]; area: number[]; friends?: AktiverFreund[] }>(`/api/community/spot-active`),

  // Freunde (15.10.2026): Liste + Anfragen, Regeln in server/app/freunde.py.
  friends: () => req<{ freunde: (FreundKurz & { seit: string })[]; eingehend: (FreundKurz & { am: string })[];
                       ausgehend: (FreundKurz & { am: string })[]; aktiv: AktiverFreund[] }>("/api/friends"),
  // Heatmap der Spot-Karte (app/heatmap.py): Kachel-Zellen (x, y, Sessions) auf Stufe `z`.
  /** `art`: „foil" = wo gefahren wird (die Laeufe), „start" = wo die Laeufe beginnen. */
  heatmap: (period: "30d" | "all", z: number, w: number, s: number, e: number, n: number,
            art: "foil" | "start" = "foil", sport = "all") =>
    req<{ z: number | null; cells: [number, number, number][]; max: number; stand: string | null; sessions: number }>(
      `/api/community/heatmap?period=${period}&z=${z}&w=${w}&s=${s}&e=${e}&n=${n}&art=${art}&sport=${encodeURIComponent(sport)}`),
  /** Verlaessliche Startpositionen eines Spots (>= minStarts Starts aus >= 2 Sessions), fuer Routen. */
  // Windfenster je Spot (19.10.2026): Modellwind der Wind-Sessions des Spots, nur aus dem Cache.
  spotWindfenster: (spotId: number) => req<{ sessions: number; fahrer: number; kmh_p25: number | null; kmh_p75: number | null;
    sektoren: { richtung: number; sessions: number; kmh: number | null }[] }>(`/api/community/spot/${spotId}/windfenster`),
  spotStartpositionen: (spotId: number, minStarts: number, minFahrer = 1, sport = "all", umkreisKm = 0) =>
    req<{ positionen: { lat: number; lon: number; starts: number; sessions: number; fahrer: number; vom_spot?: boolean }[] }>(
      `/api/community/spot/${spotId}/startpositionen?min_starts=${minStarts}&min_fahrer=${minFahrer}&sport=${encodeURIComponent(sport)}&umkreis_km=${umkreisKm}`),
  /** Wo man selbst an diesem Spot schon gestartet ist (nur eigene Sessions) — gruen in der Routenplanung. */
  spotMeineStarts: (spotId: number, sport = "all") =>
    req<{ starts: [number, number][] }>(`/api/community/spot/${spotId}/meine_starts?sport=${encodeURIComponent(sport)}`),
  /** Gemerkte Routen eines Spots — oeffentlich, nur mit Datum; `eigene_id` nur bei den eigenen. */
  spotRouten: (spotId: number) => req<unknown[]>(`/api/community/spot/${spotId}/routen`),
  /** Alle gemerkten Routen aller Spots (Community-Seite), mit spot_id/spot_name — nur Datum, nie wer. */
  alleRouten: () => req<unknown[]>(`/api/community/routen`),
  spotRouteMerken: (spotId: number, body: { punkte: number[][]; einstellungen: Record<string, unknown> }) =>
    req<{ id: number }>(`/api/community/spot/${spotId}/routen`, { method: "POST", body: JSON.stringify(body) }),
  spotRouteVergessen: (spotId: number, id: number) =>
    req<{ ok: boolean }>(`/api/community/spot/${spotId}/routen/${id}`, { method: "DELETE" }),
  /** Schutzgebiete + Bade-/Fahrverbote im Ausschnitt (Server holt sie aus OSM, zwischengespeichert). */
  schutzgebiete: (w: number, s: number, e: number, n: number) =>
    req<{ zu_weit: boolean; unvollstaendig: boolean; flaechen: unknown[] }>(
      `/api/community/schutzgebiete?w=${w}&s=${s}&e=${e}&n=${n}`),
  // Home (02.11.2026): je Freund die letzte Session, und die letzten Sessions eines eigenen Teams — als Feed-Karten.
  friendsLatest: () => req<CommunitySession[]>("/api/community/friends-latest"),
  myActivity: () => req<Aktivitaet[]>("/api/community/my-activity"),
  // `team` = „alle" (alle eigenen Teams) oder eine Team-ID (02.11.2026, components/TeamWahl).
  teamLatest: (team: string) => req<CommunitySession[]>(`/api/community/team-latest?team=${encodeURIComponent(team)}`),
  // Wer hat meine Session geliked (nur Inhaber, 02.11.2026)
  sessionLikers: (id: number) => req<{ user_id: number; name: string | null; avatar_url: string | null; am: string | null }[]>(`/api/community/sessions/${id}/likes`),
  friendsCount: () => req<{ incoming: number }>("/api/friends/count"),
  // Nur „wer von meinen Freunden pumpt gerade wo" — Startseite (FreundePumpen.tsx).
  friendsActive: () => req<AktiverFreund[]>("/api/friends/active"),
  friendRequest: (id: number) => req<{ status: Freundschaft }>(`/api/friends/${id}/request`, { method: "POST" }),
  friendAccept: (id: number) => req<{ status: Freundschaft }>(`/api/friends/${id}/accept`, { method: "POST" }),
  friendDecline: (id: number) => req<{ status: Freundschaft }>(`/api/friends/${id}/decline`, { method: "POST" }),
  friendRemove: (id: number) => req<{ status: Freundschaft }>(`/api/friends/${id}`, { method: "DELETE" }),
  spotMap: (accelOnly = true, sport = "all") => req<{ spot: string; spot_id: number | null; water?: string | null; lat: number; lon: number; sessions: number; notes?: number }[]>(`/api/community/spot-map?accel_only=${accelOnly}&sport=${encodeURIComponent(sport)}`),
  spotWeather: (spot: string) => req<SpotWeather>(`/api/community/spot/weather?spot=${encodeURIComponent(spot)}`),
  chatList: (scope: string, after = 0) => req<ChatMsg[]>(`/api/chat?scope=${encodeURIComponent(scope)}&after=${after}`),
  chatLatest: (scope: string, limit = 30) => req<ChatMsg[]>(`/api/chat?scope=${encodeURIComponent(scope)}&limit=${limit}`),
  chatBefore: (scope: string, before: number, limit = 30) => req<ChatMsg[]>(`/api/chat?scope=${encodeURIComponent(scope)}&before=${before}&limit=${limit}`),
  chatPost: (scope: string, text: string, photoIds: number[] = [], replyTo?: number) => req<ChatMsg>(`/api/chat?scope=${encodeURIComponent(scope)}`, { method: "POST", body: JSON.stringify(replyTo ? { text, photo_ids: photoIds, reply_to: replyTo } : { text, photo_ids: photoIds }) }),
  // Alle Nachrichten von fromId (einschliesslich) bis vor before — Sprung auf ein zitiertes Original.
  chatRange: (scope: string, fromId: number, before: number) => req<ChatMsg[]>(`/api/chat?scope=${encodeURIComponent(scope)}&from_id=${fromId}&before=${before}`),
  // Bild VOR dem Senden hochladen (Vorschau im Eingabefeld), vorerst nur Admins.
  uploadChatPhoto: async (file: File) => uploadFile<ChatPhoto>(`/api/chat/photos`, await downscaleImage(file)),
  chatReport: (id: number) => req<{ ok: boolean; report_count: number; hidden: boolean }>(`/api/chat/${id}/report`, { method: "POST" }),
  chatLike: (id: number) => req<{ liked: boolean; like_count: number }>(`/api/chat/${id}/like`, { method: "POST" }),
  // photoIds: die KOMPLETTE neue Bildliste (weglassen = Bilder unveraendert lassen)
  chatEdit: (id: number, text: string, photoIds?: number[]) => req<{ ok: boolean; id: number; text: string; photos?: ChatPhoto[] }>(`/api/chat/${id}`, { method: "PATCH", body: JSON.stringify(photoIds ? { text, photo_ids: photoIds } : { text }) }),
  chatDelete: (id: number) => req<{ ok: boolean; id: number }>(`/api/chat/${id}`, { method: "DELETE" }),
  chatHide: (id: number, hidden: boolean) => req<{ ok: boolean; id: number; hidden: boolean }>(`/api/chat/${id}/hide`, { method: "POST", body: JSON.stringify({ hidden }) }),
  chatReported: () => req<(ChatMsg & { scope: string })[]>(`/api/chat/reported`),
  chatDismissReports: (id: number) => req<{ ok: boolean; id: number }>(`/api/chat/${id}/dismiss-reports`, { method: "POST" }),
  chatSetReadonly: (userId: number, readonly: boolean) => req<{ ok: boolean; user_id: number; chat_readonly: boolean }>(`/api/chat/moderation/readonly`, { method: "POST", body: JSON.stringify({ user_id: userId, readonly }) }),
  chatMarkRead: (scope: string, upTo: number) => req<{ ok: boolean; last_read_id: number }>(`/api/chat/read`, { method: "POST", body: JSON.stringify({ scope, up_to: upTo }) }),
  chatLeave: (scope: string) => req<{ ok: boolean }>(`/api/chat/leave?scope=${encodeURIComponent(scope)}`, { method: "POST" }),
  chatSubscribe: (scope: string, on: boolean) => req<{ ok: boolean; push: boolean }>(`/api/chat/subscribe`, { method: "POST", body: JSON.stringify({ scope, on }) }),
  chatRoomState: (scope: string) => req<{ scope: string; push: boolean; left: boolean; last_read_id: number; gelesen_bis?: number | null; weiter_an?: { id: number; name: string | null; avatar_url: string | null } | null }>(`/api/chat/state?scope=${encodeURIComponent(scope)}`),
  chatRooms: () => req<ChatRoom[]>(`/api/chat/rooms`),
  chatOnline: (ids: number[]) => req<{ online: number[] }>(`/api/chat/online?ids=${ids.join(",")}`),
  chatDmOpen: (userId: number) => req<{ scope: string; other: { id: number; name: string | null; avatar_url: string | null }; blocked: boolean }>(`/api/chat/dm?user_id=${userId}`),
  chatSearchUsers: (q: string) => req<DmUser[]>(`/api/chat/users?q=${encodeURIComponent(q)}`),
  chatBlock: (userId: number) => req<{ ok: boolean; blocked: boolean }>(`/api/chat/block`, { method: "POST", body: JSON.stringify({ user_id: userId }) }),
  chatUnblock: (userId: number) => req<{ ok: boolean; blocked: boolean }>(`/api/chat/block/${userId}`, { method: "DELETE" }),
  chatBlocks: () => req<DmUser[]>(`/api/chat/blocks`),
  chatActive: (hours = 48, limit = 3) => req<ActiveRoom[]>(`/api/chat/active?hours=${hours}&limit=${limit}`),
  chatAllSpots: () => req<{ scope: string; label: string; url: string; messages: number }[]>(`/api/chat/all-spots`),
  // Audit-Sicht auf den KI-Assistenten (nur Admin, rein lesend): welche Raeume, welcher Verlauf.
  chatBotRooms: () => req<{ bot: { id: number; name: string | null }; rooms: BotRoom[] }>(`/api/chat/bot/rooms`),
  chatBotMessages: (scope: string) => req<BotMsg[]>(`/api/chat/bot/messages?scope=${encodeURIComponent(scope)}`),
  chatBotEdit: (id: number, text: string) => req<{ ok: boolean; id: number; text: string }>(`/api/chat/bot/messages/${id}`, { method: "PATCH", body: JSON.stringify({ text }) }),
  chatBotDelete: (id: number) => req<{ ok: boolean; id: number }>(`/api/chat/bot/messages/${id}`, { method: "DELETE" }),
  transferInitiate: (sessionId: number, toUserId: number) => req<Transfer>(`/api/transfers`, { method: "POST", body: JSON.stringify({ session_id: sessionId, to_user_id: toUserId }) }),
  transfersIncoming: () => req<Transfer[]>(`/api/transfers/incoming`),
  transferForSession: (sessionId: number) => req<Transfer | Record<string, never>>(`/api/transfers/for-session/${sessionId}`),
  transferAccept: (id: number) => req<{ ok: boolean; session_id: number }>(`/api/transfers/${id}/accept`, { method: "POST" }),
  transferDecline: (id: number) => req<{ ok: boolean }>(`/api/transfers/${id}/decline`, { method: "POST" }),
  transferCancel: (id: number) => req<{ ok: boolean }>(`/api/transfers/${id}`, { method: "DELETE" }),
  transferFriends: () => req<DmUser[]>(`/api/transfers/friends`),
  foils: (params?: { q?: string; brand?: string; ids?: number[] }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.brand) qs.set("brand", params.brand);
    if (params?.ids) qs.set("ids", params.ids.join(","));
    const s = qs.toString();
    return req<Foil[]>(`/api/foils${s ? "?" + s : ""}`);
  },
  foilBrands: () => req<string[]>("/api/foils/brands"),
  stabs: (params?: { q?: string; brand?: string }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.brand) qs.set("brand", params.brand);
    const s = qs.toString();
    return req<Stab[]>(`/api/stabs${s ? "?" + s : ""}`);
  },
  stabBrands: () => req<string[]>("/api/stabs/brands"),
  // Eigene Bezeichnung anlegen (privat). Gibt es sie schon, kommt der bestehende Eintrag zurück.
  stabCreate: (s: { brand: string; model: string; size: string }) =>
    req<Stab>("/api/stabs", { method: "POST", body: JSON.stringify(s) }),
  stabDelete: (id: number) => req<void>(`/api/stabs/${id}`, { method: "DELETE" }),

  /** Lage des Bretts für einen Lauf (Pitch/Roll absolut, Gierwinkel-Änderung je Fenster). */
  boardAttitude: (sessionId: number, o: {
    run?: number | null; yawWindowS?: number; hz?: number;
    // Freies Fenster in Session-ms — fuer Startversuche, die keine Lauf-Nummer haben.
    vonMs?: number | null; bisMs?: number | null;
    // Sekunden vor und nach der Auswahl, die mitgezeigt werden (Server-Standard 10).
    padS?: number;
    // Kennzahlen je erkanntem Lauf mitliefern. Kostet serverseitig einen Durchgang je Lauf
    // (jeder bekommt seine eigene Montage-Drehung), deshalb nur fuer die Lauf-Tabelle.
    jeLauf?: boolean;
    // NUR die Kennzahlen je Lauf, serverseitig gespeichert (lage_cache.py) — ohne Lage-Kurven,
    // dadurch sofort statt 5-14 s. Fuer alle Lauf-Tabellen (13.10.2026).
    nurLaeufe?: boolean;
    // Teilen-Token: dann laeuft der Abruf ueber den oeffentlichen Weg, ohne Login.
    token?: string | null;
  } = {}) => {
    const q = new URLSearchParams();
    if (o.run != null) q.set("run", String(o.run));
    if (o.jeLauf) q.set("je_lauf", "1");
    if (o.nurLaeufe) q.set("nur_laeufe", "1");
    if (o.run == null && o.vonMs != null && o.bisMs != null) {
      q.set("from_ms", String(Math.round(o.vonMs)));
      q.set("to_ms", String(Math.round(o.bisMs)));
    }
    if (o.yawWindowS != null) q.set("yaw_window_s", String(o.yawWindowS));
    if (o.hz != null) q.set("hz", String(o.hz));
    if (o.padS != null) q.set("pad_s", String(o.padS));
    // Mit Token ueber den oeffentlichen Weg (kein Login), sonst wie bisher. Beide Endpunkte
    // rechnen dieselbe Antwort (`_lage_antwort` im Server).
    const basis = o.token
      ? `/api/public/session/${encodeURIComponent(o.token)}/attitude`
      : `/api/sessions/${sessionId}/attitude`;
    return req<BoardAttitude>(`${basis}${q.toString() ? "?" + q : ""}`);
  },
  boards: () => req<Board[]>("/api/boards"),
  boardCreate: (b: { name: string; volume_l?: number | null; length_cm?: number | null }) =>
    req<Board>("/api/boards", { method: "POST", body: JSON.stringify(b) }),
  boardUpdate: (id: number, b: { name: string; volume_l?: number | null; length_cm?: number | null }) =>
    req<Board>(`/api/boards/${id}`, { method: "PUT", body: JSON.stringify(b) }),
  boardDelete: (id: number) => req<{ ok: boolean }>(`/api/boards/${id}`, { method: "DELETE" }),
  ausruestung: () => req<{ typen: { id: AusruestungTyp; einheit: string | null }[]; eintraege: AusruestungEintrag[] }>("/api/ausruestung"),
  ausruestungAnlegen: (a: { typ: AusruestungTyp; name: string; groesse: number | null }) =>
    req<AusruestungEintrag>("/api/ausruestung", { method: "POST", body: JSON.stringify(a) }),
  ausruestungAendern: (id: number, a: { typ: AusruestungTyp; name: string; groesse: number | null }) =>
    req<AusruestungEintrag>(`/api/ausruestung/${id}`, { method: "PUT", body: JSON.stringify(a) }),
  ausruestungLoeschen: (id: number) => req<{ ok: boolean }>(`/api/ausruestung/${id}`, { method: "DELETE" }),
  // Advanced Uhr-Layouts
  layoutMeta: () => req<LayoutMeta>("/api/layouts/meta"),
  layouts: (category?: string) =>
    req<WatchLayout[]>(`/api/layouts${category ? `?category=${category}` : ""}`),
  layoutCommunity: (p?: { category?: string; shape?: string; w?: number; h?: number }) => {
    const qs = new URLSearchParams();
    if (p?.category) qs.set("category", p.category);
    if (p?.shape) qs.set("shape", p.shape);
    if (p?.w) qs.set("w", String(p.w));
    if (p?.h) qs.set("h", String(p.h));
    const s = qs.toString();
    return req<WatchLayout[]>(`/api/layouts/community${s ? "?" + s : ""}`);
  },
  layoutCreate: (l: WatchLayoutPatch) =>
    req<WatchLayout>("/api/layouts", { method: "POST", body: JSON.stringify(l) }),
  layoutUpdate: (id: number, l: WatchLayoutPatch) =>
    req<WatchLayout>(`/api/layouts/${id}`, { method: "PUT", body: JSON.stringify(l) }),
  layoutPublish: (id: number, published: boolean) =>
    req<WatchLayout>(`/api/layouts/${id}/publish?published=${published}`, { method: "POST" }),
  layoutCopy: (id: number) => req<WatchLayout>(`/api/layouts/${id}/copy`, { method: "POST" }),
  layoutDelete: (id: number) => req<void>(`/api/layouts/${id}`, { method: "DELETE" }),
  // nurBrett: nur Aufnahmen mit dem Handy am Brett (genauer als die Uhr am Handgelenk).
  // mitScoot: je Foil zusaetzlich `scoot` (dieselben Kennzahlen aus Foil-Scoot-Sessions), reine Scooter-Foils mit sessions 0.
  foilStats: (nurBrett = false, minLaufS = 0, mitScoot = false) => req<(FoilStatWerte & { foil_id: number; brand: string; model: string; size: string; aspect_ratio: number | null; low_end_kmh: number | null; low_end_laeufe: number; low_end_fahrer: number; scoot?: FoilStatWerte })[]>(`/api/community/foil-stats?only_board=${nurBrett ? 1 : 0}${minLaufS ? `&min_run_s=${minLaufS}` : ""}${mitScoot ? "&mit_scoot=1" : ""}`),
  // Die laengsten eigenen Laeufe ueber alle Sessions (Seite /laeufe, vorerst nur Admins).
  // nach (02.12.2026): dauer | tempo (3 s) | minute | m100 (bester Sprint im Lauf) | effizienz (Strecke je Pump); foilId 0 = ohne Foil.
  longestRuns: (n = 5, nurBrett = false, nach: LaufAuswahl = "dauer", foilId: number | null = null, stabId: number | null = null, aehnlich = false, andere = false) => req<{ session_id: number; run_idx: number; started_at: string | null; tz: string | null;
    spot: string | null; placement: string | null; duration_s: number | null; distance_m: number | null;
    avg_speed_mps: number | null; max_speed_mps: number | null; pumps: number | null; avg_pump_hz: number | null;
    longest_glide_s: number | null; t_start_ms: number | null; max_3s_mps?: number | null; dist_per_pump_m?: number | null;
    sprint_60s_mps?: number | null; sprint_100m_mps?: number | null; foil_id?: number | null; avg_hr?: number | null;
    gruppe?: "aktuell" | "vorher"; foil?: string | null; fahrer?: string | null; user_id?: number }[]>(`/api/sessions/longest-runs?n=${n}${nurBrett ? "&nur_brett=true" : ""}${nach !== "dauer" ? `&nach=${nach}` : ""}${foilId != null ? `&foil_id=${foilId}` : ""}${stabId != null ? `&stab_id=${stabId}` : ""}${aehnlich ? "&aehnlich=true" : ""}${andere ? "&andere=true" : ""}`),
  longestRunFoils: () => req<{ foil_id: number; label: string | null; area_cm2: number | null; sessions: number;
    stabs: { stab_id: number; label: string | null; sessions: number }[] }[]>("/api/sessions/longest-runs/foils"),
  watchStats: () => req<{ watch: string; sessions: number; users: number; foiling_km: number; avg_speed_kmh: number | null; best_distance_m: number | null; best_speed_kmh: number | null; avg_pump_hz: number | null }[]>("/api/community/watch-stats"),
  kunst: (eventId: number) => req<KunstEvent>(`/api/kunst/${eventId}`),
  kunstKandidaten: (eventId: number, runde: number) =>
    req<{ id: number; started_at: string; sport_class: string | null; caption: string | null; vorschau: KunstLinieDaten }[]>(`/api/kunst/${eventId}/kandidaten?runde=${runde}`),
  kunstSpur: (eventId: number, sessionId: number) => req<{ session_id: number; punkte: [number, number, number][]; laeufe: [number, number][] }>(`/api/kunst/${eventId}/spur/${sessionId}`),
  kunstEinreichen: (eventId: number, body: { runde: number; session_id: number; von_ms: number; bis_ms: number; drehung: number }) =>
    req<{ id: number; linie: KunstLinieDaten }>(`/api/kunst/${eventId}/bild`, { method: "POST", body: JSON.stringify(body) }),
  kunstZurueckziehen: (eventId: number, runde: number) => req<{ ok: boolean }>(`/api/kunst/${eventId}/bild?runde=${runde}`, { method: "DELETE" }),
  kunstHerz: (bildId: number) => req<{ herz: boolean; uebrig: number }>(`/api/kunst/bild/${bildId}/herz`, { method: "POST" }),
  kunstMelden: (bildId: number, grund: string) => req<{ ok: boolean }>(`/api/kunst/bild/${bildId}/melden`, { method: "POST", body: JSON.stringify({ grund }) }),
  kunstEntfernen: (bildId: number, grund: string) => req<{ ok: boolean }>(`/api/kunst/bild/${bildId}/entfernen`, { method: "POST", body: JSON.stringify({ grund }) }),
  kunstTest: (eventId: number, test: boolean) => req<unknown>(`/api/kunst/${eventId}/test`, { method: "POST", body: JSON.stringify({ test }) }),
  kunstPhase: (eventId: number, runde: number, phase: string | null) =>
    req<unknown>(`/api/kunst/${eventId}/phase`, { method: "POST", body: JSON.stringify({ runde, phase }) }),
  kunstKarte: (bildId: number) => req<{ striche: [number, number][][] }>(`/api/kunst/bild/${bildId}/karte`),
  /** Echter Track als fertiges Bild (Satellit, Norden oben, Quellennennung eingebrannt) — keine interaktive Karte im Event. */
  kunstKartenBild: async (bildId: number) => {
    const token = getToken();
    const res = await fetch(`/api/kunst/bild/${bildId}/karte.png`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
    return res.blob();
  },
  kunstZurueckholen: (bildId: number) => req<{ ok: boolean }>(`/api/kunst/bild/${bildId}/zurueck`, { method: "POST" }),
  pushKey: () => req<{ key: string }>("/api/push/key"),
  pushSubscribe: (sub: unknown) => req<{ ok: boolean }>("/api/push/subscribe", { method: "POST", body: JSON.stringify(sub) }),
  pushUnsubscribe: (endpoint: string) => req<{ ok: boolean }>("/api/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint }) }),
  pushTest: () => req<{ sent: number }>("/api/push/test", { method: "POST" }),
  deleteMyAccount: () => req<{ ok: boolean }>("/api/auth/me", { method: "DELETE" }),
  updateProfile: (display_name: string) =>
    req<Profile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify({ display_name }),
    }),
  updateLanguage: (language: string) =>
    req<Profile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify({ language }),
    }),
  // Gruener Online-Punkt am Profilbild fuer andere sichtbar (Standard an).
  updateShowOnline: (show_online: boolean) =>
    req<Profile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify({ show_online }),
    }),
  // Anzeige-Einheit der Pump-Kadenz (hz|ppm). Reine Darstellung — nichts wird neu berechnet.
  updatePumpUnit: (pump_unit: string) =>
    req<Profile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify({ pump_unit }),
    }),
  // Persönliche Erkennungs-Empfindlichkeit (normal|light|attempts). Server reanalysiert
  // danach die EIGENEN Sessions (kann kurz dauern); Community/Rekorde bleiben Standard.
  updateFoilSensitivity: (foil_sensitivity: string) =>
    req<Profile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify({ foil_sensitivity }),
    }),
  // Fortschritt der Hintergrund-Reanalyse nach Empfindlichkeits-Wechsel (für die Anzeige).
  getFoilReanalysis: () =>
    req<{ running: boolean; done: number; total: number }>("/api/auth/me/reanalysis"),
  uploadAvatar: async (file: File) => uploadFile<Profile>("/api/auth/me/avatar", await downscaleImage(file, 1024)),
  deleteAvatar: () => req<Profile>("/api/auth/me/avatar", { method: "DELETE" }),   // 06.12.2026
  changePassword: (current_password: string, new_password: string) =>
    req<{ ok: boolean }>("/api/auth/me/password", {
      method: "PATCH",
      body: JSON.stringify({ current_password, new_password }),
    }),
  login: (email: string, password: string) =>
    req<{ access_token: string }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  /** `note` = befristeter Hinweis ueber dem Knopf (Server: OAUTH_<P>_NOTE), sonst nicht gesetzt. */
  // `show` blendet EINEN versteckten Anbieter wieder ein — fuer Store-/Plattform-Reviews, bei
  // denen ein Pruefer den Knopf sehen muss, bevor er fuer alle freigeschaltet ist.
  oauthProviders: (show?: string) => req<{ id: string; label: string; note?: string }[]>(
    `/api/auth/oauth/providers${show ? `?show=${encodeURIComponent(show)}` : ""}`),
  forgotPassword: (email: string) =>
    req<{ ok: boolean }>("/api/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) }),
  resetPassword: (token: string, new_password: string) =>
    req<{ access_token: string }>("/api/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),
  pairingCode: () =>
    req<{ code: string; expires_at: string }>("/api/devices/pairing-code", {
      method: "POST",
    }),
  // Wie getSettings: gleichzeitige Abfragen derselben Liste teilen sich eine Antwort (Profil-Kachel + Update-Hinweis).
  myDevices: (includeHidden = false) => {
    const k = String(includeHidden), jetzt = Date.now(), alt = geraeteGeteilt[k];
    if (alt && jetzt - alt.at <= GETEILT_MS) return alt.p;
    const p = req<PairedDevice[]>(`/api/devices/list?include_hidden=${includeHidden}`);
    geraeteGeteilt[k] = { at: jetzt, p };
    p.catch(() => { delete geraeteGeteilt[k]; });
    return p;
  },
  // Ausblenden ist rein kosmetisch — die Uhr laedt weiter hoch (s. devices.py /hide).
  hideDevice: (id: number, hidden = true) =>
    req<{ ok: boolean; hidden: boolean }>(`/api/devices/${id}/hide?hidden=${hidden}`, { method: "POST" }),
  forgetDevice: (id: number) =>
    req<{ ok: boolean; deleted: boolean }>(`/api/devices/${id}/forget`, { method: "POST" }),
  revokeDevice: (id: number) => req<{ ok: boolean }>(`/api/devices/${id}`, { method: "DELETE" }),
  // Absturz-Zähler dieser Uhr zurücksetzen -> sie bekommt wieder eigene Layouts.
  resetLayoutCanary: (id: number) =>
    req<{ ok: boolean }>(`/api/devices/${id}/layout-canary/reset`, { method: "POST" }),
  setDeviceFitAccel: (id: number, fit_accel: "auto" | "on" | "off") =>
    req<{ ok: boolean; fit_accel: string; fit_accel_jetzt: boolean }>(`/api/devices/${id}/fit-accel`, {
      method: "PUT", body: JSON.stringify({ fit_accel }),
    }),
  setDeviceGpsSparen: (id: number, gps_sparen: boolean) =>
    req<{ ok: boolean; gps_sparen: boolean }>(`/api/devices/${id}/gps-sparen`, {
      method: "PUT", body: JSON.stringify({ gps_sparen }),
    }),
  setDeviceGnssMode: (id: number, gnss_mode: string) =>
    req<{ ok: boolean; gnss_mode: string }>(`/api/devices/${id}/gnss-mode`, {
      method: "PUT", body: JSON.stringify({ gnss_mode }),
    }),
  // Wake-up-Sensor je Uhr: on | off | default (entfernt den Override). Nur Wear OS.
  setDeviceAccelWakeup: (id: number, accel_wakeup: string) =>
    req<{ ok: boolean; accel_wakeup: string | null }>(`/api/devices/${id}/accel-wakeup`, {
      method: "PUT", body: JSON.stringify({ accel_wakeup }),
    }),
  // Wassersperre je Uhr: auto | on | off. Nicht fuer Garmin — unser Aufnahme-Bildschirm hat
  // dort gar keine Tipp-Behandlung, ein Wassertropfen kann also nichts ausloesen.
  setDeviceWaterLock: (id: number, water_lock: string) =>
    req<{ ok: boolean; water_lock: string }>(`/api/devices/${id}/water-lock`, {
      method: "PUT", body: JSON.stringify({ water_lock }),
    }),
  setDeviceRecordMode: (id: number, record_mode: string) =>
    req<{ ok: boolean; record_mode: string }>(`/api/devices/${id}/record-mode`, {
      method: "PUT", body: JSON.stringify({ record_mode }),
    }),
  // Reverse-Pairing: Code von der Uhr hier eingeben.
  // Federation (20.11.2026): Code mit Kennziffer des wartenden Knotens (ABC234-3) -> /api/fed/uhr/koppeln.
  pairClaim: (code: string) =>
    req<{ ok: boolean; label?: string; already?: boolean; platform?: string; device_id?: number | null }>(
      code.replace(/[\s\-_.·]/g, "").length > 6 ? "/api/fed/uhr/koppeln" : "/api/devices/pair-claim", {
      method: "POST", body: JSON.stringify({ code, label: "Garmin" }),
    }),
  // Hat die Uhr das Token abgeholt? Erst dann gilt sie als verbunden (s. PairWarten.tsx).
  // Laeuft gerade etwas? Live-Uploads + vermuteter Zustand der Uhren (devices.py /live).
  liveStatus: () => req<{ sessions: unknown[]; watches: LiveWatch[] }>("/api/devices/live"),
  pairConfirmed: (deviceId: number) =>
    req<{ confirmed: boolean }>(`/api/devices/pair-confirmed/${deviceId}`),
  // rueckfrage: Server meldet „andere Datei zu vorhandener Fahrt“ (skipped exists_different) statt sie still zu
  // ignorieren; ersetzen: diese Session-ID loeschen und die Datei neu anlegen (01.11.2026).
  uploadFit: async (file: File, opts?: { rueckfrage?: boolean; ersetzen?: number }) => {
    const fd = new FormData();
    fd.append("file", file);
    const token = getToken();
    const qs = new URLSearchParams();
    if (opts?.rueckfrage) qs.set("rueckfrage", "1");
    if (opts?.ersetzen != null) qs.set("ersetzen", String(opts.ersetzen));
    _activeUploads++;
    try {
      const res = await fetch(`/api/sessions/upload-fit${qs.toString() ? `?${qs}` : ""}`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
      return (await res.json()) as SessionSummary;
    } finally {
      _activeUploads--;
    }
  },
  // `fresh: true` haengt `fresh=1` an. Der Service Worker nimmt solche Aufrufe von seinem
  // Cache AUS (s. vite.config.ts) — sie gehen garantiert ans Netz. Gedacht fuer die
  // Nachpruefung einer schon angezeigten Liste: die Anzeige kommt sofort aus dem Cache, die
  // Wahrheit kommt hierueber nach. Der Server ignoriert den Zusatzparameter.
  sessions: (params?: { limit?: number; offset?: number; month?: string; filter?: string; accelOnly?: boolean; foilId?: number; sport?: string; fresh?: boolean; board?: boolean; sort?: string }) => {
    const qs = new URLSearchParams();
    if (params?.limit != null) qs.set("limit", String(params.limit));
    if (params?.offset != null) qs.set("offset", String(params.offset));
    if (params?.month) qs.set("month", params.month);
    if (params?.filter) qs.set("filter", params.filter);
    if (params?.accelOnly) qs.set("accel_only", "true");
    // Genau ein Foil (Foil-Detailseite): meine Sessions mit diesem Fluegel.
    if (params?.foilId) qs.set("foil_id", String(params.foilId));
    if (params?.sport && params.sport !== "all") qs.set("sport", params.sport);
    if (params?.fresh) qs.set("fresh", "1");
    if (params?.board) qs.set("board", "true");   // nur Handy am Brett (Sessions-Seite)
    if (params?.sort && params.sort !== "neu") qs.set("sort", params.sort);   // Filter-Knopf, nur Meine
    const q = qs.toString();
    return req<SessionSummary[]>(`/api/sessions${q ? "?" + q : ""}`);
  },
  sessionMonths: (filter?: string, sport?: string) => {
    const qs = new URLSearchParams();
    if (filter) qs.set("filter", filter);
    if (sport && sport !== "all") qs.set("sport", sport);
    const q = qs.toString();
    return req<{ month: string; count: number }[]>(`/api/sessions/months${q ? "?" + q : ""}`);
  },
  hasAccel: () => req<{ has_accel: boolean }>("/api/sessions/has-accel"),
  // period: today|10d|30d|365d|all — dieselben Fenster wie die Community-Ranglisten (PERIODS).
  // `sport` leer lassen = der Server nimmt die haeufigste Sportart des Nutzers und sagt in der
  // Antwort (`sport`), welche das war. Die Auswahlliste kommt als `sports` gleich mit.
  // `grid`: zusaetzlich das feine Zeit-Raster je Session (fuer den frei waehlbaren Zeitpunkt).
  // Ohne das bleibt die Antwort so klein wie bisher — es sind 59 Zahlen je Session.
  hrProgress: (sport?: string, grid?: boolean) =>
    req<HrProgress>(`/api/sessions/hr-progress?${new URLSearchParams({
      ...(sport ? { sport } : {}), ...(grid ? { grid: "1" } : {}),
    })}`),
  // Dieselben Kennzahlen, aber einzeln je Foil (Startseite, Abschnitt unter den Rekorden).
  // Nur Foils, die im gewaehlten Zeitfenster vorkommen; `foil_id: null` = Sessions ohne Eintrag.
  // Tempo-Verteilung (24.11.2026, docs/TEMPO-VERTEILUNG.md): Sekunden auf dem Foil je 0,5 km/h, Gleiten getrennt.
  tempoEigen: (o: { period?: string; foilId?: number | null; spotId?: number | null; sport?: string; ohneSession?: number } = {}) =>
    req<TempoEigen>(`/api/tempo/eigen?${new URLSearchParams({
      period: o.period ?? "all", ...(o.sport ? { sport: o.sport } : {}),
      ...(o.foilId != null ? { foil_id: String(o.foilId) } : {}), ...(o.spotId != null ? { spot_id: String(o.spotId) } : {}),
      ...(o.ohneSession != null ? { ohne_session: String(o.ohneSession) } : {}),
    })}`),
  tempoFoil: (foilId: number, sport = "pumpfoil") => req<TempoFoil>(`/api/tempo/foil/${foilId}?sport=${encodeURIComponent(sport)}`),
  tempoFoils: (sport = "pumpfoil") => req<TempoFoilEintrag[]>(`/api/tempo/foils?sport=${encodeURIComponent(sport)}`),
  statsByFoil: (accelOnly = true, period = "all", sport?: string) =>
    req<FoilStatsGroup[]>(`/api/sessions/stats-by-foil?accel_only=${accelOnly}&period=${encodeURIComponent(period)}`
      + (sport ? `&sport=${encodeURIComponent(sport)}` : "")),
  stats: (accelOnly = true, period = "all", sport?: string) =>
    req<OverallStats>(`/api/sessions/stats?accel_only=${accelOnly}&period=${encodeURIComponent(period)}`
      + (sport ? `&sport=${encodeURIComponent(sport)}` : "")),
  // `sport` = Sportart-Filter der Community-Seite (docs/sport-classification.md). Default pumpfoil,
  // damit Aufrufer ohne Filter unverändert weiterlaufen.
  /** `spot`: nur Rekorde an diesem Spot (numerische id oder Ortsname, s. `community._spot_cond`). */
  // `fresh: true` haengt `fresh=1` an und geht damit am Service-Worker-Cache vorbei (s.
  // vite.config.ts) — fuer die Nachpruefung eines schon angezeigten Standes.
  // `period`: nur DIESEN Zeitraum holen. Die Antwort behaelt die Form `{zeitraum: {...}}`, ist
  // aber ein Fuenftel so gross — die Seite zeigt ohnehin immer nur einen. Ohne Angabe kommen
  // weiter alle fuenf (Spot- und Foil-Rekorde brauchen das, sie suchen sich das erste Fenster
  // mit Inhalt selbst).
  // `region` (05.11.2026): Nationalitaet der Fahrer, "all" | "k:eu" … | "PL" (server app/regionen.py).
  communityRecords: (accelOnly = true, sport = "pumpfoil", foilBand = "all", spot?: string,
                     fresh?: boolean, period?: string, region = "all") =>
    req<CommunityRecords>(`/api/community/records?${new URLSearchParams({
      accel_only: String(accelOnly), sport, foil_band: foilBand,
      ...(spot ? { spot } : {}), ...(period ? { period } : {}), ...(fresh ? { fresh: "1" } : {}),
      ...(region !== "all" ? { region } : {}),
    })}`),
  /** Die Foil-Baender fuer das Dropdown — MIT Sessionzahl und Fahrerzahl je Band, damit die
   *  Oberflaeche duenne Gruppen ausblenden kann (ein Rekord aus zwei Fahrern ist keiner). */
  foilBands: (accelOnly = true, sport = "pumpfoil") =>
    req<FoilBand[]>(`/api/community/foil-bands?accel_only=${accelOnly}&sport=${encodeURIComponent(sport)}`),
  // `spot`: nur die Sportarten dieses Spots (Sessions statt Laeufe, Filter-Knoepfe der Spot-Seite, 28.10.2026).
  // `mix` (08.11.2026): gemischte Ansichten („pumpfoil+foil_scoot") mit anbieten, wenn alle Teile vorkommen.
  communitySports: (spot?: string, mix = false) => req<{ sport: string; runs: number; sessions?: number; teile?: string[] }[]>(
    `/api/community/sports?${new URLSearchParams({ ...(spot ? { spot } : {}), ...(mix ? { mix: "1" } : {}) })}`),
  // Lage-Zahlen aus Aufnahmen MIT DEM HANDY AM BRETT (`placement = "board"`). Leere `klassen`
  // heisst: der Nutzer hat keine solche Aufnahme — die Startseite zeigt den Abschnitt dann nicht.
  // Heisst NICHT `boardAttitude` — den Namen hat schon die Lage-Ansicht EINER Session (s. oben).
  // „Sass das Handy am Brett?" — Verdacht aus den Daten. Der Server antwortet `verdacht: false`
  // fuer Fremde und fuer bereits markierte Aufnahmen; die Seite muss das nicht selbst pruefen.
  boardHint: (id: number) => req<{
    verdacht: boolean; laeufe?: number; nick_roll?: number | null; hub_anteil?: number | null;
  }>(`/api/sessions/${id}/board-hint`),
  boardAttitudeStats: () => req<{
    gesamt: BoardKlasse[];
    je_foil: { foil_id: number; foil: string; laeufe: number; klassen: BoardKlasse[]; technik?: TechnikPaar | null;
      kurve_gerade?: KurveGerade | null; technik_kurz?: TechnikPaar | null; kurve_gerade_kurz?: KurveGerade | null;
      technik_ganz?: TechnikPaar | null; kurve_gerade_ohne?: KurveGerade | null }[];
    sessions: number; laeufe: number; ohne_kreisel: number;
    technik?: TechnikPaar | null;
    kurve_gerade?: KurveGerade | null;
    technik_kurz?: TechnikPaar | null;
    kurve_gerade_kurz?: KurveGerade | null;
    technik_ganz?: TechnikPaar | null;
    kurve_gerade_ohne?: KurveGerade | null;
  }>("/api/community/board-attitude"),
  startSuccess: () => req<{ threshold_m: number; windows: Record<string, { total: number; success: number; failed: number; rate: number | null }> }>("/api/community/start-success"),
  carveStats: () => req<{ windows: Record<string, { s: number; m: number; l: number }> }>("/api/community/carve-stats"),
  communitySpots: (accelOnly = true, sport = "pumpfoil") =>
    req<{ mine: string[]; all: string[] }>(`/api/community/spots?accel_only=${accelOnly}&sport=${encodeURIComponent(sport)}`),
  // `fresh` geht am Service-Worker-Cache vorbei (s. vite.config.ts) — die Zahlen aendern sich
  // mit jeder Session, der gecachte Stand ist also immer ein bisschen alt.
  communityStats: (fresh?: boolean) =>
    req<CommunityStatsData>(`/api/community/stats${fresh ? "?fresh=1" : ""}`),
  spotRecords: (spot: string, period = "all", accelOnly = true, sport = "pumpfoil") =>
    req<RecordSet>(`/api/community/spot-records?spot=${encodeURIComponent(spot)}&period=${period}&accel_only=${accelOnly}&sport=${encodeURIComponent(sport)}`),
  spotCompare: (period = "all", accelOnly = false) =>
    req<{ spots: SpotAgg[] }>(`/api/community/spot-compare?period=${period}&accel_only=${accelOnly}`),
  // Startversuche als Index-Bereiche fuer die Karte (nur die MISSLUNGENEN — die geglueckten sind
  // die Laeufe). Wird serverseitig frisch gerechnet, deshalb erst beim Einschalten des Schalters.
  sessionAttempts: (id: number) =>
    req<{ attempts: { points: [number, number][]; speeds?: (number | null)[]; t_start_ms: number; distance_m: number; duration_s: number; avg_speed_mps: number; outside_trim: boolean }[] }>(
      `/api/sessions/${id}/attempts`),

  // ECHTE Zeit je Punkt der Kartenspur (Session-ms). Ohne sie muss die Oberflaeche den Index
  // in eine Zeit SCHAETZEN, und das geht bei GPS-Luecken schief (s. Endpunkt).
  sessionTrackTimes: (id: number) =>
    req<{ t_ms: number[] }>(`/api/sessions/${id}/track-times`),
  // Musik-Mixe der Media-Ansicht (24.11.2026, server/app/api/mixe.py)
  mixe: () => req<MusikMixOut[]>("/api/media/mixe"),
  mixeCommunity: (sort: "geladen" | "new" = "geladen") => req<MusikMixOut[]>(`/api/media/mixe/community?sort=${sort}`),
  mixSpeichern: (name: string, cfg: unknown, published = false) =>
    req<MusikMixOut>("/api/media/mixe", { method: "POST", body: JSON.stringify({ name, cfg, published }) }),
  mixAendern: (id: number, name: string, cfg: unknown) =>
    req<MusikMixOut>(`/api/media/mixe/${id}`, { method: "PUT", body: JSON.stringify({ name, cfg }) }),
  mixTeilen: (id: number, published: boolean) =>
    req<MusikMixOut>(`/api/media/mixe/${id}/publish?published=${published}`, { method: "POST" }),
  mixGeladen: (id: number) => req<{ ok: boolean }>(`/api/media/mixe/${id}/geladen`, { method: "POST" }),
  mixExportiert: (id: number) => req<{ ok: boolean }>(`/api/media/mixe/${id}/exportiert`, { method: "POST" }),
  mixLoeschen: (id: number) => req<void>(`/api/media/mixe/${id}`, { method: "DELETE" }),
  // Kunst-Vorlagen der Media-Ansicht (29.11.2026, server/app/api/kunstvorlagen.py) — gleiche Form wie die Mixe.
  kunstVorlagen: () => req<MusikMixOut[]>("/api/media/kunst"),
  kunstVorlagenCommunity: (sort: "geladen" | "new" = "geladen") => req<MusikMixOut[]>(`/api/media/kunst/community?sort=${sort}`),
  kunstVorlageSpeichern: (name: string, cfg: unknown, published = false) =>
    req<MusikMixOut>("/api/media/kunst", { method: "POST", body: JSON.stringify({ name, cfg, published }) }),
  kunstVorlageAendern: (id: number, name: string, cfg: unknown) =>
    req<MusikMixOut>(`/api/media/kunst/${id}`, { method: "PUT", body: JSON.stringify({ name, cfg }) }),
  kunstVorlageTeilen: (id: number, published: boolean) =>
    req<MusikMixOut>(`/api/media/kunst/${id}/publish?published=${published}`, { method: "POST" }),
  kunstVorlageGeladen: (id: number) => req<{ ok: boolean }>(`/api/media/kunst/${id}/geladen`, { method: "POST" }),
  kunstVorlageExportiert: (id: number) => req<{ ok: boolean }>(`/api/media/kunst/${id}/exportiert`, { method: "POST" }),
  kunstVorlageLoeschen: (id: number) => req<void>(`/api/media/kunst/${id}`, { method: "DELETE" }),
  sessionCarves: (id: number) =>
    req<CarveData>(`/api/sessions/${id}/carves`),
  /** Media-Overlay mit mehreren Fahrern (docs/MEDIA.md Schritt 6): wen man zu diesem Lauf dazuholen kann. */
  sessionMitfahrer: (id: number, quelle: "gleichzeitig" | "tag" | "freunde" | "eigene") =>
    req<{ quelle: string; echtzeit: boolean; zeilen: MitfahrerZeile[] }>(`/api/sessions/${id}/mitfahrer?quelle=${quelle}`),
  communitySessions: (limit = 20, offset = 0, opts: { name?: string; spot?: string; accelOnly?: boolean;
      // "all" = alle Sportarten (Liste "was ist neu"); sonst genau eine (Community-Ansichten).
      sport?: string; foilId?: number } = {}) => {
    const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (opts.name) p.set("name", opts.name);
    if (opts.spot) p.set("spot", opts.spot);
    // Genau ein Foil (Foil-Detailseite) — alle Fahrer, nicht nur die eigenen.
    if (opts.foilId) p.set("foil_id", String(opts.foilId));
    if (opts.accelOnly === false) p.set("accel_only", "false");
    if (opts.sport) p.set("sport", opts.sport);
    return req<CommunitySession[]>(`/api/community/sessions?${p}`);
  },
  // „X new sessions so far today" (04.10.2026): seit Mitternacht beim Betrachter, Regeln wie die Liste.
  sessionsToday: (opts: { spot?: string; accelOnly?: boolean; sport?: string; mine?: boolean; board?: boolean }) => {
    const mitternacht = new Date(); mitternacht.setHours(0, 0, 0, 0);
    const q = new URLSearchParams({ since_ms: String(mitternacht.getTime()), accel_only: String(opts.accelOnly ?? true),
      sport: opts.sport ?? "pumpfoil", mine: String(!!opts.mine) });
    if (opts.spot) q.set("spot", opts.spot);
    if (opts.board) q.set("board", "true");
    return req<{ n: number; pumping_here?: boolean; friends_here?: { user_id: number; name: string | null }[] }>(`/api/community/sessions-today?${q}`);
  },
  // Punkte je eigener Session (24.12.2026): alle fuer die Kacheln, eine mit Aufschluesselung fuer die Details
  performanceSessions: (sport = "pumpfoil") => req<{ sport: string; punkte: Record<string, number> }>(
    `/api/community/performance/sessions?sport=${encodeURIComponent(sport)}`),
  performanceSession: (id: number, sport = "pumpfoil") => req<PerfSession>(
    `/api/community/performance/session/${id}?sport=${encodeURIComponent(sport)}`),
  // Zeile auf Home (24.12.2026): bester eigener Platz am letzten gewerteten Tag + Saisonstand; tag null = nichts zeigen
  performanceKurz: (sport = "pumpfoil") => req<{ sport: string; tag: string | null; kategorie?: string; platz?: number; feld?: number;
    wert?: number; dauer_s?: number; vorlaeufig?: boolean;
    saison?: { jahr: number; gestartet: boolean; punkte: number; tage: number; rang: number | null; fahrer: number } }>(
    `/api/community/performance/kurz?sport=${encodeURIComponent(sport)}`),
  // Tageswertung im Ranglisten-Reiter (28.12.2026): die vier Board-Kategorien eines Kalendertags (UTC)
  performanceTag: (tag: string, sport = "pumpfoil") => req<PerfTag>(
    `/api/community/performance/tag?tag=${tag}&sport=${encodeURIComponent(sport)}`),
  // Performance-Reiter (18.11.2026): eigene Tagesplatzierungen je Kategorie, weltweit je Sportart.
  performance: (sport = "pumpfoil", jahr?: number) => req<{ sport: string; min_feld: number; ab: string;
    kategorien: Record<string, { tag: string; wert: number; platz: number; feld: number; perzentil: number; session_id: number }[]>;
    // Saison mit Punkten ab 1.1.2027 (fehlt bei aelteren Servern)
    saison?: { jahr: number; ab: string; bis: string; gestartet: boolean; punkte: number; platzpunkte: number; tage: number;
      rang: number | null; fahrer: number; regel: { platz: number[]; mitmachen: number; min_feld: number; kategorien: string[]; max_tag: number;
        min_tage?: number; frist_tage?: number; kulanz_bis?: string };
      // Punkte je Tag (05.12.2026, aeltere Server ohne): eigener Schnitt, Rang ab regel.min_tage Tagen
      schnitt?: number | null; schnitt_rang?: number | null; schnitt_fahrer?: number;
      // Saison-Rangliste (04.12.2026): Top 10, eigene Zeile, Freunde; vor dem ersten Start ein Probelauf (probe_ab)
      rangliste?: { top: SaisonZeile[]; ich: SaisonZeile | null; freunde: SaisonZeile[]; probe_ab?: string;
        schnitt?: { top: SaisonZeile[]; ich: SaisonZeile | null; freunde: SaisonZeile[]; min_tage: number } } };
    // von einem Admin fuer diese Saison aus dem Board genommen (24.12.2026); `von` = Admin, dem man schreiben kann
    sperre?: { jahr: number; grund: string | null; von: number | null } | null;
    saison_jahre?: number[] }>(
    `/api/community/performance?sport=${encodeURIComponent(sport)}${jahr ? `&jahr=${jahr}` : ""}`),
  communitySessionsGrouped: (limit = 20, offset = 0, opts: { name?: string; spot?: string; accelOnly?: boolean;
      // "all" = alle Sportarten (Liste "was ist neu"); sonst genau eine (Community-Ansichten).
      sport?: string; fresh?: boolean; board?: boolean; team?: string; foil?: number } = {}) => {
    const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (opts.team) p.set("team", opts.team);
    if (opts.foil) p.set("foil_id", String(opts.foil));   // Sessions › Team: „alle" oder Team-ID, letzte 30 Tage
    if (opts.board) p.set("board", "true");
    if (opts.name) p.set("name", opts.name);
    if (opts.spot) p.set("spot", opts.spot);
    if (opts.accelOnly === false) p.set("accel_only", "false");
    if (opts.sport) p.set("sport", opts.sport);
    if (opts.fresh) p.set("fresh", "1");   // am Service-Worker-Cache vorbei, s. `sessions`
    return req<CommunityGroup[]>(`/api/community/sessions-grouped?${p}`);
  },
  spotSessions: (spot: string, accelOnly = true) =>
    req<CommunitySession[]>(`/api/community/spot-sessions?spot=${encodeURIComponent(spot)}&accel_only=${accelOnly}`),
  // `fresh` geht am Service-Worker-Cache vorbei (s. communityRecords).
  // `spot`: dieselben Listen nur an einem Spot (Spot-Seite, 02.11.2026).
  leaders: (period = "all", accelOnly = true, sport = "pumpfoil", foilBand = "all", fresh = false, spot?: string, region = "all") =>
    req<Leaders>(`/api/community/leaders?period=${period}&accel_only=${accelOnly}&sport=${encodeURIComponent(sport)}&foil_band=${foilBand}${spot ? `&spot=${encodeURIComponent(spot)}` : ""}${fresh ? "&fresh=1" : ""}${region !== "all" ? `&region=${encodeURIComponent(region)}` : ""}`),
  communityRegionen: (period: string, sport: string) =>
    req<{ regionen: { key: string; fahrer: number; teams: number }[]; ich: string | null }>(
      `/api/community/regionen?period=${period}&sport=${encodeURIComponent(sport)}`),
  reportMedia: (art: "photo" | "video", id: number) =>
    req<{ reported: boolean; report_count: number; hidden: boolean }>(`/api/community/media/${art}/${id}/report`, { method: "POST" }),
  sessionBlockedMedia: (id: number) => req<{ photos: number; videos: number; total: number }>(`/api/sessions/${id}/blocked-media`),
  // fresh: am Service Worker vorbei (dessen StaleWhileRevalidate-Regel laesst `fresh` aus) — „Latest media" zeigt erst den
  // gespeicherten Stand und tauscht ihn gegen den frischen, sobald der da ist (Jan, 19.11.2026).
  communityLatestPhotos: (limit = 5, fresh = false) =>
    req<CommunityPhoto[]>(`/api/community/latest-photos?limit=${limit}${fresh ? "&fresh=1" : ""}`),
  topLiked: (period = "all") => req<CommunitySession[]>(`/api/community/top-liked?period=${period}`),
  topCommented: (period = "all") => req<CommunitySession[]>(`/api/community/top-commented?period=${period}`),
  toggleLike: (id: number) =>
    req<{ like_count: number; liked: boolean }>(`/api/community/sessions/${id}/like`, { method: "POST" }),
  sessionSocial: (id: number) => req<SessionSocial>(`/api/community/sessions/${id}/social`),
  sessionPhotos: (id: number) => req<{ id: number; url: string; thumb_url?: string | null }[]>(`/api/sessions/${id}/photos`),
  uploadSessionPhoto: async (id: number, file: File) =>
    uploadFile<{ id: number; url: string; thumb_url?: string | null }>(`/api/sessions/${id}/photos`, await downscaleImage(file)),
  deleteSessionPhoto: (id: number, photoId: number) =>
    req(`/api/sessions/${id}/photos/${photoId}`, { method: "DELETE" }),
  addSessionVideo: (id: number, youtubeUrl: string) =>
    req<SessionVideo>(`/api/sessions/${id}/videos`, {
      method: "POST",
      body: JSON.stringify({ youtube_url: youtubeUrl }),
    }),
  deleteSessionVideo: (id: number, videoId: number) =>
    req(`/api/sessions/${id}/videos/${videoId}`, { method: "DELETE" }),
  history: () => req<HistoryPoint[]>("/api/sessions/history"),
  weightHistory: () => req<{ ab: string; bis: string; kg: number }[]>("/api/settings/weight-history"),
  inProgress: () => req<InProgressSession[]>("/api/sessions/in-progress"),
  updateSessionMeta: (id: number, patch: { caption?: string; youtube_url?: string; foil_id?: number | null;
    stab_id?: number | null; mast_len_cm?: number | null; shim_deg?: number | null; board_id?: number | null;
    rider_weight_kg?: number | null;
    ausruestung_ids?: number[];
    // "board" | "phone" | "" — nur Admins, der Server weist alle anderen mit 403 ab.
    placement?: string;
    // „Ort verbergen" fuer diese Aufnahme: "" = wie im Profil, "show", "hide".
    ort_sichtbarkeit?: string;
    // Montage-Drehung 0/90/180/270 — ebenfalls nur Admins.
    attitude_rot_deg?: number }) =>
    req<SessionSummary>(`/api/sessions/${id}/meta`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  // Eine haengengebliebene Aufnahme bewusst mit dem abschliessen, was da ist: der Server rechnet
  // final durch, die Session wird „analyzed" und verlaesst die Upload-Karte. Fuer den Knopf
  // „jetzt auswerten" auf der Detailseite einer ueberholten Session.
  finalizeSession: (id: number) =>
    req<SessionSummary>(`/api/sessions/${id}/reanalyze`, { method: "POST" }),
  trimSession: (id: number, trim_start_ms: number | null, trim_end_ms: number | null) =>
    req<SessionSummary>(`/api/sessions/${id}/trim`, {
      method: "PATCH",
      body: JSON.stringify({ trim_start_ms, trim_end_ms }),
    }),
  // Lauf aussortieren / wieder aufnehmen. Der Server nimmt die Lauf-NUMMER und speichert
  // deren ZEITFENSTER (Index wäre nach der nächsten Neuanalyse ein anderer Lauf).
  excludeRun: (id: number, run_index: number) =>
    req<SessionSummary>(`/api/sessions/${id}/runs/exclude`, {
      method: "POST",
      body: JSON.stringify({ run_index }),
    }),
  // Freies Zeitfenster aussortieren (ms ab Session-Start, gleiche Basis wie der Trim). Für
  // Abschnitte, die KEIN Lauf sind — eine Autofahrt zwischen zwei Spots zählt der Detektor
  // nicht als Lauf, verfälscht aber Gesamtstrecke/Höchstgeschwindigkeit/Karte.
  excludeRange: (id: number, start_ms: number, end_ms: number) =>
    req<SessionSummary>(`/api/sessions/${id}/runs/exclude`, {
      method: "POST",
      body: JSON.stringify({ start_ms, end_ms }),
    }),
  includeRun: (id: number, range_index: number) =>
    req<SessionSummary>(`/api/sessions/${id}/runs/include`, {
      method: "POST",
      body: JSON.stringify({ range_index }),
    }),
  // Fremdkraft-Lauf (Erkennung v2) zurückholen bzw. wieder abtrennen. Zeiten in Session-ms,
  // genau wie sie in analysis.metrics.fremdkraft_laeufe stehen.
  keepPoweredRun: (id: number, start_ms: number, end_ms: number, keep: boolean) =>
    req<SessionSummary>(`/api/sessions/${id}/powered-runs/keep`, {
      method: "POST",
      body: JSON.stringify({ start_ms, end_ms, keep }),
    }),
  // `quelleApp` (09.12.2026): bei einer Garmin-Connect-Session die Auswertung unserer eigenen Aufnahme derselben Fahrt
  session: (id: number, quelleApp = false) => req<SessionSummary>(`/api/sessions/${id}${quelleApp ? "?quelle=app" : ""}`),
  // Admin: dieselbe Session nach den Brett-Regeln (Vorschau, s. server/app/api/brett_vorschau.py)
  sessionBrettNeu: (id: number) => req<SessionSummary>(`/api/sessions/${id}?brett=neu`),
  sessionV3: (id: number, name: string) => req<SessionSummary>(`/api/sessions/${id}?v3=${encodeURIComponent(name)}`),
  sessionPumpgleit: (id: number) => req<SessionSummary>(`/api/sessions/${id}?pumpgleit=1`),
  // Öffentlicher Teilen-Link: erzeugen (idempotent) / widerrufen / anonym abrufen.
  // Links laufen nach 4 Wochen ab (`gueltig_bis`; null = dauerhaft), s. server/app/teilen.py.
  createShareLink: (id: number) => req<{ token: string; path: string; gueltig_bis: string | null }>(`/api/sessions/${id}/share`, { method: "POST" }),
  revokeShareLink: (id: number) => req<{ ok: boolean }>(`/api/sessions/${id}/share`, { method: "DELETE" }),
  // Alle eigenen Aufnahmen, fuer die gerade ein Teilen-Link besteht. `share_token` ist NULL, bis
  // jemand den Teilen-Knopf drueckt — die Liste zeigt also wirklich Erzeugtes, nichts Moegliches.
  geteilteLinks: () => req<{ id: number; started_at: string | null; tz: string;
                             place_name: string | null; sport: string;
                             path: string; gueltig_bis: string | null }[]>("/api/sessions/geteilte"),

  // --- KI-Zugang (MCP) ---------------------------------------------------------------------
  // `url` ist die Adresse, die der Nutzer in seinem KI-Programm eintraegt; `verbunden` sind die
  // Agenten, die gerade Zugriff haben. Der Zustimmungsschritt laeuft ueber /oauth/consent.
  mcpStatus: () => req<{ url: string; scope: string;
                         verbunden: { client_id: string; name: string; seit: string;
                                      zuletzt: string | null; zugaenge: number }[] }>("/api/mcp/status"),
  mcpVerbindungSchliessen: (clientId: string) =>
    req<{ geschlossen: number; nachwirkzeit_s: number }>(
      `/api/mcp/verbindungen/${encodeURIComponent(clientId)}`, { method: "DELETE" }),
  mcpZustimmen: (body: { client_id: string; redirect_uri: string; code_challenge: string; resource?: string; ablehnen?: boolean }) =>
    req<{ code?: string; redirect_uri: string }>("/oauth/consent",
      { method: "POST", body: JSON.stringify(body) }),
  publicSession: (token: string) => req<SessionSummary>(`/api/public/session/${encodeURIComponent(token)}`),
  // „Älter/neuer" folgt dem Filter der Liste, aus der man kam (s. lastSession.ts). Ohne
  // Angaben antwortet der Server wie bisher: eigene Sessions, gleiche Art.
  sessionNeighbors: (id: number, f?: {
    scope?: "mine" | "all" | "friends"; spot?: string; sport?: string;
    accelOnly?: boolean; filter?: "pump" | "other"; month?: string;
  }) => {
    const q = new URLSearchParams();
    if (f?.scope === "all" || f?.scope === "friends") q.set("scope", f.scope);
    if (f?.spot) q.set("spot", f.spot);
    if (f?.sport) q.set("sport", f.sport);
    if (f?.accelOnly) q.set("accel_only", "true");
    if (f?.filter === "other") q.set("filter", "other");
    if (f?.month) q.set("month", f.month);
    const s = q.toString();
    return req<{ older: number | null; newer: number | null }>(
      `/api/sessions/${id}/neighbors${s ? `?${s}` : ""}`);
  },
  deleteSession: (id: number) => req<{ ok: boolean }>(`/api/sessions/${id}`, { method: "DELETE" }),
  // Alle EIGENEN AUSSORTIERTEN auf einmal (Server erzwingt owner + filter=other serverseitig).
  deleteAllOtherSessions: () => req<{ ok: boolean; deleted: number }>(`/api/sessions/other/all`, { method: "DELETE" }),
  raw: (id: number) => req<RawData>(`/api/sessions/${id}/raw`),
  labels: (id: number) => req<LabelItem[]>(`/api/sessions/${id}/labels`),
  addLabel: (id: number, t_start_ms: number, t_end_ms: number, label: string) =>
    req<LabelItem>(`/api/sessions/${id}/labels`, {
      method: "POST",
      body: JSON.stringify({ t_start_ms, t_end_ms, label }),
    }),
  deleteLabel: (id: number, labelId: number) =>
    req(`/api/sessions/${id}/labels/${labelId}`, { method: "DELETE" }),
  mergeSuggestions: () => req<{ ids: number[]; count: number; place: string | null; date: string; sessions: { id: number; start: string; end: string }[] }[]>("/api/sessions/merge-suggestions"),
  // `geteilte_links` = wie viele der Quellen einen Teilen-Link hatten. Er ist nach dem
  // Zusammenfuehren ungueltig; die Detailansicht sagt es dem Nutzer einmal (s. SessionDetail).
  mergeSessions: (ids: number[]) =>
    req<{ id: number; geteilte_links?: number }>("/api/sessions/merge", { method: "POST", body: JSON.stringify({ session_ids: ids }) }),
  unmergeSession: (id: number) =>
    req<{ ids: number[] }>(`/api/sessions/${id}/unmerge`, { method: "POST" }),
  // Session an einer Stelle (Session-ms) in zwei Sessions trennen; die Teile werden im Hintergrund ausgewertet.
  // Eine Stelle oder mehrere (`cuts`, n+1 Teile, 05.11.2026).
  splitSession: (id: number, tMs: number | number[], sports?: (string | null)[]) =>
    req<{ ids: number[]; geteilter_link: boolean }>(`/api/sessions/${id}/split`, { method: "POST",
      body: JSON.stringify(Array.isArray(tMs) ? { cuts: tMs, sports } : { t_ms: tMs, sports }) }),
  unsplitSession: (id: number) =>
    req<{ id: number }>(`/api/sessions/${id}/unsplit`, { method: "POST" }),
  // Ganze Spur ohne Zuschnitt, ausgeduennt (nur Besitzer) — fuer die Skizze beim Zuschneiden/Trennen.
  rawTrack: (id: number) => req<{ punkte: [number, number, number][] }>(`/api/sessions/${id}/raw-track`),
  // Mehrere Teile einer Seite fragen die Einstellungen gleichzeitig ab (Profil: drei Mal beim Oeffnen, 03.11.2026) —
  // laufende und gerade erst geholte Antworten werden geteilt; jedes Speichern verwirft sie.
  getSettings: () => {
    const jetzt = Date.now();
    if (!einstellungenGeteilt || jetzt - einstellungenGeteilt.at > GETEILT_MS) {
      const p = req<Record<string, any>>("/api/settings").then((r) => { setzeStandardSport(r?.default_sport_class); setzeRanglistenSport(r?.rangliste_sport); return r; });
      einstellungenGeteilt = { at: jetzt, p };
      p.catch(() => { einstellungenGeteilt = null; });
    }
    return einstellungenGeteilt.p;
  },
  // --- Sportart-Klassifikation (docs/sport-classification.md) ---
  flagNotPumpfoil: (id: number, note?: string) =>
    req<{ ok: boolean; flags?: number; needs_classification?: boolean }>(
      `/api/sessions/${id}/not-pumpfoil`, { method: "POST", body: JSON.stringify({ note: note ?? null }) }),
  windHinweisWeg: (id: number) => req<{ ok: boolean }>(`/api/sessions/${id}/wind-hinweis-weg`, { method: "POST" }),
  setClassification: (id: number, patch: { sport?: string; data_quality?: string }) =>
    req<{ ok: boolean; sport_class: string; data_quality: string; sport_source: string }>(
      `/api/sessions/${id}/classification`, { method: "PUT", body: JSON.stringify(patch) }),
  appealClassification: (id: number, text: string) =>
    req<{ ok: boolean }>(`/api/sessions/${id}/appeal`, { method: "POST", body: JSON.stringify({ text }) }),
  adminClassificationQueue: () => req<Record<string, any>[]>("/api/admin/classification-queue"),
  adminSportregel: () => req<{ version: string; geprueft: number; abweichend: number; items: Record<string, any>[] }>("/api/admin/sportregel"),
  adminSportregelApply: (id: number, sport: string) =>
    req<{ ok: boolean; sport_class: string; sport_source: string }>(
      `/api/admin/sportregel/${id}/anwenden`, { method: "POST", body: JSON.stringify({ sport }) }),
  adminPerfMeldungen: (q?: string) =>
    req<{ saison: number; fahrer: AdminPerfFahrer[] }>(`/api/admin/performance-meldungen${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  adminPerfSperre: (uid: number, an: boolean, grund = "") =>
    req<{ ok: boolean }>(`/api/admin/users/${uid}/perf-sperre`, { method: "PUT", body: JSON.stringify({ an, grund }) }),
  adminSessionFlags: () => req<Record<string, any>[]>("/api/admin/session-flags"),
  adminFlagBlock: (uid: number, blocked: boolean) =>
    req<{ ok: boolean; flag_blocked: boolean }>(`/api/admin/users/${uid}/flag-block?blocked=${blocked}`, { method: "POST" }),
  adminKeepPumpfoil: (id: number) =>
    req<{ ok: boolean }>(`/api/admin/sessions/${id}/keep-pumpfoil`, { method: "POST" }),
  // Sportart je Nutzer (für Nutzer, die auf die Bitte nicht reagieren) — drei getrennte Aktionen.
  adminUserSport: (q?: string) =>
    req<AdminUserSport[]>(`/api/admin/user-sport${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  adminSetDefaultSport: (uid: number, sport: string) =>
    req<{ ok: boolean; default_sport_class: string }>(`/api/admin/users/${uid}/default-sport`,
      { method: "POST", body: JSON.stringify({ sport }) }),
  adminResolveClassifications: (uid: number, sport: string) =>
    req<{ ok: boolean; sport: string; resolved: number }>(`/api/admin/users/${uid}/resolve-classification`,
      { method: "POST", body: JSON.stringify({ sport }) }),
  // Alle Sessions ohne menschliches Urteil auf eine Sportart setzen (auch die ohne Aufforderung).
  adminSetAllSport: (uid: number, sport: string) =>
    req<{ ok: boolean; sport: string; changed: number; skipped: number; sessions: number }>(
      `/api/admin/users/${uid}/set-all-sport`,
      { method: "POST", body: JSON.stringify({ sport }) }),
  saveSettings: (patch: Record<string, unknown>) =>
    req<Record<string, any>>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(patch),
    }).then((r) => { setzeStandardSport(r?.default_sport_class); setzeRanglistenSport(r?.rangliste_sport); return r; }),
  mlStatus: () =>
    req<{ n_samples: number; n_sessions: number; classes: string[]; features: string[] }>(
      "/api/ml/status"
    ),
  mlTrain: () => req<any>("/api/ml/train", { method: "POST" }),
  appDevices: () => req<AppDevice[]>("/api/app/devices"),
  adminOverview: () => req<AdminOverview>("/api/admin/overview"),
  adminStatsSeries: (period: string) => req<AdminStatsSeries>(`/api/admin/stats-series?period=${period}`),
  adminPending: () => req<AdminPending>("/api/admin/pending"),
  adminBlocks: () => req<AdminBlock[]>("/api/admin/blocks"),
  newsBanner: () => req<NewsBanner>("/api/app/news"),
  // Die zentrale Sportarten-Liste (server/app/data/sportarten.json); hier nur, was das Web davon braucht.
  appSports: () => req<{ sportarten: { id: string; foil?: boolean; land?: boolean; ausruestung?: AusruestungTyp[] }[] }>("/api/app/sports"),
  /** Einen Seitenaufruf melden. Zaehlt EINE Zahl je Tag, ohne jede Kennung — s. models.PageHit. */
  seitenAufruf: () => req<{ ok: boolean }>("/api/app/hit", { method: "POST" }),
  adminHealth: () => req<SystemHealth>("/api/admin/health"),
  adminHealthVerlauf: (stunden: number) => req<SystemVerlauf>(`/api/admin/health/verlauf?fenster=${stunden}`),

  // Platzbedarf des PROJEKTS (Datenbank + data/ + media/), einmal taeglich gemessen.
  // `stand: null` heisst „noch nie gemessen" — nicht „nichts belegt".
  adminSpeicher: () => req<{
    stand: null | {
      tag: string; db: number; db_tabellen: [string, number][];
      data: number; data_dateien: number; media: number; media_dateien: number;
      projekt: number; platte_belegt: number; platte_gesamt: number;
    };
    verlauf: { tag: string; db: number; data: number; media: number; projekt: number }[];
  }>("/api/admin/health/speicher"),
  adminNewsGet: () => req<NewsBanner>("/api/admin/news"),
  adminPromo: () => req<{ name: string; bytes: number; geaendert: string; typ: string; breite: number | null; hoehe: number | null }[]>("/api/admin/promo"),
  adminNewsSet: (p: Partial<NewsBanner>) => req<NewsBanner>("/api/admin/news", { method: "PUT", body: JSON.stringify(p) }),
  adminSpots: () => req<{ id: number; name: string | null; name_source: string | null; water: string | null; lat: number | null; lon: number | null; sessions: number }[]>("/api/admin/spots"),
  adminMergeSpots: (into: number, from: number[]) => req<{ ok: boolean; into: number; merged: number }>("/api/admin/spots/merge", { method: "POST", body: JSON.stringify({ into, from }) }),
  // Moderation der Spot-Beschreibungen: eine Meldung blendet sofort aus, hier entscheidet der Admin.
  adminSpotNotes: (scope = "reported") => req<{
    id: number; spot_id: number; spot: string | null; user_id: number; name: string | null;
    text: string; photos: string[]; hidden: boolean; mod_ok: boolean; reports: number;
    updated_at: string | null;
  }[]>(`/api/admin/spot-notes?scope=${scope}`),
  adminSpotNoteOk: (id: number) => req(`/api/admin/spot-notes/${id}/ok`, { method: "POST" }),
  adminSpotNoteDelete: (id: number) => req(`/api/admin/spot-notes/${id}/delete`, { method: "POST" }),
  adminRenameSpot: (id: number, name: string) => req<{ ok: boolean; name: string }>(`/api/admin/spots/${id}/rename?name=${encodeURIComponent(name)}`, { method: "POST" }),
  adminFlagged: () => req<AdminSession[]>("/api/admin/flagged"),
  adminSessions: (scope: "all" | "flagged" | "fake" | "suspect" | "deleted" = "all",
                  opts: { limit?: number; offset?: number; q?: string; userId?: number } = {}) => {
    const p = new URLSearchParams({ scope });
    p.set("limit", String(opts.limit ?? 30));
    if (opts.offset) p.set("offset", String(opts.offset));
    if (opts.q) p.set("q", opts.q);
    if (opts.userId != null) p.set("user_id", String(opts.userId));
    return req<AdminSession[]>(`/api/admin/sessions?${p}`);
  },
  // --- Community-Feed aus den Social-Kanaelen der Nutzer -------------------------------
  socialFeed: (limit = 60, offset = 0) =>
    req<SocialItem[]>(`/api/social/feed?limit=${limit}&offset=${offset}`),
  socialMine: () => req<SocialChannelState>("/api/social/mine"),
  socialSetChannel: (url: string) =>
    req<SocialChannelState>("/api/social/mine", { method: "PUT", body: JSON.stringify({ url }) }),
  socialRemoveChannel: () => req<SocialChannelState>("/api/social/mine", { method: "DELETE" }),
  socialReport: (id: number) => req<{ ok: boolean }>(`/api/social/item/${id}/report`, { method: "POST" }),
  adminSocial: () => req<{ pending: AdminSocialChannel[]; approved: AdminSocialChannel[]; reported: AdminSocialItem[] }>("/api/admin/social"),
  adminSocialApprove: (userId: number) => req<{ ok: boolean }>(`/api/admin/social/${userId}/approve`, { method: "POST" }),
  adminSocialReject: (userId: number, reason: string) =>
    req<{ ok: boolean }>(`/api/admin/social/${userId}/reject`, { method: "POST", body: JSON.stringify({ reason }) }),
  adminSocialBlock: (userId: number, blocked: boolean) =>
    req<{ ok: boolean }>(`/api/admin/social/${userId}/block?blocked=${blocked}`, { method: "POST" }),
  // Meldung abhaken, ohne zu sperren (Video bleibt im Feed, Zaehler auf 0).
  adminSocialDismiss: (id: number) =>
    req<{ ok: boolean }>(`/api/admin/social/item/${id}/dismiss`, { method: "POST" }),
  adminSocialBlockItem: (id: number, blocked: boolean) =>
    req<{ ok: boolean }>(`/api/admin/social/item/${id}/block?blocked=${blocked}`, { method: "POST" }),

  adminUserStats: (id: number) => req<{ user: AdminUser; stats: OverallStats }>(`/api/admin/users/${id}/stats`),
  adminApprove: (id: number) => req<{ ok: boolean }>(`/api/admin/sessions/${id}/ok`, { method: "POST" }),
  adminHideSession: (id: number) => req<{ ok: boolean }>(`/api/admin/sessions/${id}/hide`, { method: "POST" }),
  // Aussortieren „wie vom Detektor" (kein Shadow-Ban); undo=true -> Override weg + Neuanalyse.
  adminSortOut: (id: number, undo = false) =>
    req<{ ok: boolean; is_pumpfoil: boolean }>(`/api/admin/sessions/${id}/sortout${undo ? "?undo=true" : ""}`, { method: "POST" }),
  adminDismiss: (id: number, kind: "fake" | "inappropriate") =>
    req<{ ok: boolean }>(`/api/admin/sessions/${id}/dismiss?kind=${kind}`, { method: "POST" }),
  adminDeleteSession: (id: number) => req<{ ok: boolean }>(`/api/admin/sessions/${id}/delete`, { method: "POST" }),
  adminRestoreSession: (id: number) => req<{ ok: boolean }>(`/api/admin/sessions/${id}/restore`, { method: "POST" }),
  adminUsers: (q = "", limit = 30, offset = 0, f?: UserFilter, sort: UserSort = "id", stat?: StatKey | null) =>
    req<AdminUser[]>(`/api/admin/users?limit=${limit}&offset=${offset}&sort=${sort}${stat ? "&stat=" + stat : ""}${q ? "&q=" + encodeURIComponent(q) : ""}${userFilterQS(f)}`),
  adminUsersCount: (q = "", f?: UserFilter, stat?: StatKey | null) =>
    req<{ total: number }>(`/api/admin/users/count?${stat ? "stat=" + stat + "&" : ""}${q ? "q=" + encodeURIComponent(q) : ""}${userFilterQS(f)}`),
  adminUsersActivity: () => req<AdminUserActivity>("/api/admin/users/activity"),
  adminBlockUser: (id: number, blocked: boolean) =>
    req<{ blocked: boolean }>(`/api/admin/users/${id}/block?blocked=${blocked}`, { method: "POST" }),
  adminHideUser: (id: number, hidden: boolean) =>
    req<{ hidden: boolean }>(`/api/admin/users/${id}/hide?hidden=${hidden}`, { method: "POST" }),
  adminSetAdmin: (id: number, isAdmin: boolean) =>
    req<{ is_admin: boolean }>(`/api/admin/users/${id}/admin?is_admin=${isAdmin}`, { method: "POST" }),
  adminResetPassword: (id: number, password?: string) =>
    req<{ temp_password?: string; set?: boolean }>(
      `/api/admin/users/${id}/reset-password`,
      { method: "POST", body: JSON.stringify(password ? { password } : {}) }),
  adminSetUserName: (id: number, name: string) =>
    req<{ display_name: string | null }>(`/api/admin/users/${id}/display-name?name=${encodeURIComponent(name)}`, { method: "POST" }),
  adminRemoveAvatar: (id: number) => req<{ ok: boolean }>(`/api/admin/users/${id}/remove-avatar`, { method: "POST" }),
  adminDeleteUser: (id: number) => req<{ ok: boolean }>(`/api/admin/users/${id}`, { method: "DELETE" }),
  adminPhotos: (limit = 60, offset = 0) => req<AdminPhoto[]>(`/api/admin/photos?limit=${limit}&offset=${offset}`),
  adminBlockPhoto: (id: number, blocked: boolean) =>
    req<{ blocked: boolean }>(`/api/admin/photos/${id}/block?blocked=${blocked}`, { method: "POST" }),
  adminMediaList: (limit = 30, offset = 0) => req<AdminMedium[]>(`/api/admin/media-list?limit=${limit}&offset=${offset}`),
  adminMediaPending: () => req<AdminMediaPending[]>(`/api/admin/media-pending`),
  adminApproveMedia: (art: "photo" | "video", id: number) =>
    req<{ ok: boolean }>(`/api/admin/media/${art}/${id}/approve`, { method: "POST" }),
  adminMediaReports: () => req<AdminMediaReport[]>(`/api/admin/media-reports`),
  adminBlockMedia: (art: "photo" | "video", id: number, blocked: boolean) =>
    req<{ blocked: boolean }>(`/api/admin/media/${art}/${id}/block?blocked=${blocked}`, { method: "POST" }),
  adminDismissMedia: (art: "photo" | "video", id: number) =>
    req<{ erledigt: number }>(`/api/admin/media/${art}/${id}/dismiss`, { method: "POST" }),
  adminDeletePhoto: (id: number) => req<{ ok: boolean }>(`/api/admin/photos/${id}`, { method: "DELETE" }),
  adminAudit: (limit = 100) => req<AdminAuditEntry[]>(`/api/admin/audit?limit=${limit}`),
  adminFeedback: (limit = 200) => req<AdminFeedback[]>(`/api/admin/feedback?limit=${limit}`),
  // Anhang als Blob holen. Ein blosses <a href>/<img src> geht NICHT: der Bearer-Token steckt im
  // localStorage und wird nur von unseren eigenen Aufrufen mitgeschickt — der Browser bekaeme
  // „Missing bearer token" (Jan, 30.08.). Die Route ist bewusst admin-geschuetzt, also holen wir
  // die Datei hier und zeigen sie aus einer Blob-URL.
  adminFeedbackAttachment: async (id: number): Promise<Blob> => {
    const token = getToken();
    const res = await fetch(`/api/admin/feedback/attachment/${id}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`${res.status}`);
    return res.blob();
  },
  adminDeleteFeedback: (id: number) => req<{ ok: boolean }>(`/api/admin/feedback/${id}`, { method: "DELETE" }),
  adminDeleteAllFeedback: () => req<{ ok: boolean; deleted: number }>(`/api/admin/feedback/all`, { method: "DELETE" }),
  adminStarFeedback: (id: number, starred: boolean) =>
    req<{ ok: boolean; starred: boolean }>(`/api/admin/feedback/${id}/star?starred=${starred}`, { method: "POST" }),
  submitFeedback: (text: string, url: string) =>
    req<{ ok: boolean; id: number }>("/api/feedback", { method: "POST", body: JSON.stringify({ text, url }) }),
  // Anhang an die eben abgeschickte Meldung (Screenshot oder Log). Ueber uploadFile, weil `req`
  // immer application/json setzt — damit fehlt einem multipart-Upload die Grenzmarkierung.
  feedbackAttachment: (feedbackId: number, file: File) =>
    uploadFile<{ id: number; kind: string; filename: string; bytes: number }>(
      `/api/feedback/${feedbackId}/attachment`, file),

  // ---- Teams (31.10.2026, docs/TEAMS.md; Server: server/app/api/teams.py) ----
  teamsMine: () => req<TeamKurz[]>("/api/teams/mine"),
  teamsListe: () => req<TeamListenEintrag[]>("/api/teams/liste"),
  teamsEventsAktuell: () => req<TeamEventKurz[]>("/api/teams/liste/events"),
  /** Team-Events der eigenen Teams (laufend, kommend, letzte 7 Tage) — Community unter den globalen (06.11.2026). */
  teamsEventsMeine: () => req<TeamEventKurz[]>("/api/teams/liste/events/meine"),
  teamsVergleich: (period: string, top: number, sport = "pumpfoil", region = "all") =>
    req<TeamVergleich>(`/api/teams/liste/vergleich?period=${period}&top=${top}&sport=${encodeURIComponent(sport)}${region !== "all" ? `&region=${encodeURIComponent(region)}` : ""}`),
  teamsEventsAlle: (offset: number, n: number) => req<TeamEventKurz[]>(`/api/teams/liste/events/alle?offset=${offset}&n=${n}`),
  teamSlug: (q: { name?: string; slug?: string; team_id?: number }) =>
    req<{ slug: string; frei: boolean; fehler: string | null }>(`/api/teams/slug?${new URLSearchParams(
      Object.entries(q).filter(([, v]) => v != null && v !== "").map(([k, v]) => [k, String(v)])).toString()}`),
  teamAnlegen: (name: string, slug?: string) =>
    req<{ slug: string; id: number }>("/api/teams", { method: "POST", body: JSON.stringify({ name, slug: slug || null }) }),
  team: (slug: string) => req<TeamInfo>(`/api/teams/${encodeURIComponent(slug)}`),
  teamOeffentlich: (slug: string, period: string) =>
    req<TeamOeffentlich>(`/api/public/teams/${encodeURIComponent(slug)}?period=${period}&mix=1&sprint=1`),
  teamBestenlisten: (slug: string, period: string) =>
    req<{ period: string; tafeln: TeamTafelMitZeilen[] }>(`/api/teams/${encodeURIComponent(slug)}/bestenlisten?period=${period}&sprint=1`),
  teamStatistik: (slug: string, period: string) =>
    req<TeamStatistik>(`/api/teams/${encodeURIComponent(slug)}/statistik?period=${period}`),
  teamLogbuch: (slug: string) => req<TeamLogbuchEintrag[]>(`/api/teams/${encodeURIComponent(slug)}/logbuch`),
  // `mix=1` (08.11.2026): gemischte Event-Bestenlisten („Pumpfoil + Foil Scoot") mitliefern, `sprint=1` (09.11.2026) die
  // Sprint-Bestenlisten (fliegende 100/200/300 m, Minute) — die Apps kennen beide noch nicht.
  teamEvents: (slug: string) => req<TeamEvent[]>(`/api/teams/${encodeURIComponent(slug)}/events?mix=1&sprint=1`),
  teamEvent: (slug: string, id: number | string, team?: string, klasse?: string) =>
    req<TeamEvent>(`/api/teams/${encodeURIComponent(slug)}/events/${id}?mix=1&sprint=1${team ? `&team=${encodeURIComponent(team)}` : ""}${klasse ? `&klasse=${encodeURIComponent(klasse)}` : ""}`),
  teamEventOeffentlich: (slug: string, id: number | string) =>
    req<{ team: TeamAuftritt & { id: number; bestenlisten_oeffentlich: boolean; anmeldungen_zulassen?: boolean }; event: TeamEvent }>(`/api/public/teams/${encodeURIComponent(slug)}/events/${id}?mix=1&sprint=1`),
  teamEventBanner: async (slug: string, id: number, file: File) =>
    uploadFile<{ banner_url: string; banner_fokus: string }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/banner`, file),
  teamEventBannerFokus: (slug: string, id: number, fokus: string) =>
    req<{ banner_fokus: string }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/banner`, { method: "PUT", body: JSON.stringify({ fokus }) }),
  teamEventBannerEntfernen: (slug: string, id: number) =>
    req<{ banner_url: null }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/banner`, { method: "DELETE" }),
  teamEventAnlegen: (slug: string, body: TeamEventIn) =>
    req<TeamEvent>(`/api/teams/${encodeURIComponent(slug)}/events?sprint=1`, { method: "POST", body: JSON.stringify(body) }),
  teamEventAendern: (slug: string, id: number, body: TeamEventIn) =>
    req<TeamEvent>(`/api/teams/${encodeURIComponent(slug)}/events/${id}?sprint=1`, { method: "PUT", body: JSON.stringify(body) }),
  // Referee Board (16.11.2026, server/app/referee.py)
  refereeBoard: (slug: string, id: number | string) =>
    req<RefereeBoard>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/referee`),
  refereeAnlegen: (slug: string, id: number | string, body: { session_id: number; lauf_start_ms: number; grund: string; kommentar_oeffentlich?: string; notiz_intern?: string }) =>
    req<RefereeKorrektur>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/referee`, { method: "POST", body: JSON.stringify(body) }),
  refereeAendern: (slug: string, id: number | string, kid: number, body: { grund?: string; kommentar_oeffentlich?: string; notiz_intern?: string; status?: string }) =>
    req<RefereeKorrektur>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/referee/${kid}`, { method: "PATCH", body: JSON.stringify(body) }),
  teamEventMelden: (slug: string, id: number | string, body: { session_id: number; run_idx: number; grund: string; text?: string }) =>
    req<{ ok: boolean; gemeldet: number[][]; gesperrt: number[][] }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/melden`, { method: "POST", body: JSON.stringify(body) }),
  refereeKommentar: (slug: string, id: number | string, kid: number, text: string) =>
    req<RefereeKorrektur>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/referee/${kid}/kommentare`, { method: "POST", body: JSON.stringify({ text }) }),
  // Events mehrerer Teams (16.11.2026)
  teamEventEinladen: (slug: string, id: number, team: string) =>
    req<{ teams_beteiligt: NonNullable<TeamEvent["teams_beteiligt"]> }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/teams`, { method: "POST", body: JSON.stringify({ team }) }),
  teamEventTeamEntfernen: (slug: string, id: number, team: string) =>
    req<{ teams_beteiligt: NonNullable<TeamEvent["teams_beteiligt"]> }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/teams/${encodeURIComponent(team)}`, { method: "DELETE" }),
  teamEventEinladungen: (slug: string) =>
    req<{ event_id: number; titel: string; start: string; ende: string; status: string; team: { slug: string; name: string; logo_url: string | null; farbe: string | null } }[]>(`/api/teams/${encodeURIComponent(slug)}/event-einladungen`),
  teamEventEinladungAntworten: (slug: string, eventId: number, annehmen: boolean) =>
    req<{ status: string }>(`/api/teams/${encodeURIComponent(slug)}/event-einladungen/${eventId}`, { method: "POST", body: JSON.stringify({ annehmen }) }),
  teamPrimaer: (slug: string) => req<{ primaer: string }>(`/api/teams/${encodeURIComponent(slug)}/primaer`, { method: "PUT" }),
  teamEventMeinTeam: (slug: string, id: number, teamId: number | null) =>
    req<EventMeinTeam>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/mein-team`, { method: "PUT", body: JSON.stringify({ team_id: teamId }) }),
  teamEventLoeschen: (slug: string, id: number) =>
    req<{ ok: boolean }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}`, { method: "DELETE" }),
  teamMitglieder: (slug: string) =>
    req<{ mitglieder: TeamMitglied[]; anfragen: TeamMitglied[] }>(`/api/teams/${encodeURIComponent(slug)}/mitglieder`),
  teamBeitreten: (slug: string) =>
    req<{ status: "aktiv" | "angefragt"; slug: string }>(`/api/teams/${encodeURIComponent(slug)}/beitreten`, { method: "POST" }),
  teamAustreten: (slug: string) => req<{ ok: boolean }>(`/api/teams/${encodeURIComponent(slug)}/austreten`, { method: "POST" }),
  teamEinladungAnsehen: (token: string) => req<TeamEinladungInfo>(`/api/teams/einladung/${encodeURIComponent(token)}`),
  teamEinladungAnnehmen: (token: string) =>
    req<{ status: "aktiv" | "angefragt"; slug: string }>(`/api/teams/einladung/${encodeURIComponent(token)}`, { method: "POST" }),
  teamEinstellen: (slug: string, body: Partial<TeamEinstellungen>) =>
    req<TeamInfo>(`/api/teams/${encodeURIComponent(slug)}`, { method: "PUT", body: JSON.stringify(body) }),
  teamLogo: async (slug: string, file: File) =>
    uploadFile<{ logo_url: string }>(`/api/teams/${encodeURIComponent(slug)}/logo`, file),
  teamBanner: async (slug: string, file: File) =>
    uploadFile<{ banner_url: string; banner_fokus: string }>(`/api/teams/${encodeURIComponent(slug)}/banner`, file),
  teamBannerEntfernen: (slug: string) =>
    req<{ banner_url: null }>(`/api/teams/${encodeURIComponent(slug)}/banner`, { method: "DELETE" }),
  teamFreigabe: (slug: string) =>
    req<{ freigabe: string }>(`/api/teams/${encodeURIComponent(slug)}/freigabe`, { method: "POST" }),
  teamTafelnSetzen: (slug: string, tafeln: TeamTafel[]) =>
    req<{ tafeln: TeamTafel[] }>(`/api/teams/${encodeURIComponent(slug)}/tafeln?sprint=1`, { method: "PUT", body: JSON.stringify(tafeln) }),
  teamSpotsSetzen: (slug: string, ids: number[]) =>
    req<{ spots: number[] }>(`/api/teams/${encodeURIComponent(slug)}/spots`, { method: "PUT", body: JSON.stringify(ids) }),
  teamEinladungen: (slug: string) => req<{ join: string; apply: string }>(`/api/teams/${encodeURIComponent(slug)}/einladungen`),
  teamEinladungNeu: (slug: string, art: "join" | "apply") =>
    req<Partial<{ join: string; apply: string }>>(`/api/teams/${encodeURIComponent(slug)}/einladungen/${art}/neu`, { method: "POST" }),
  teamAnnehmen: (slug: string, uid: number) =>
    req<{ ok: boolean }>(`/api/teams/${encodeURIComponent(slug)}/mitglieder/${uid}/annehmen`, { method: "POST" }),
  teamEntfernen: (slug: string, uid: number) =>
    req<{ ok: boolean }>(`/api/teams/${encodeURIComponent(slug)}/mitglieder/${uid}`, { method: "DELETE" }),
  teamRolle: (slug: string, uid: number, rolle: TeamRolle) =>
    req<{ ok: boolean }>(`/api/teams/${encodeURIComponent(slug)}/mitglieder/${uid}/rolle`, { method: "PUT", body: JSON.stringify({ rolle }) }),
  teamLoeschen: (slug: string, name: string) =>
    req<{ ok: boolean }>(`/api/teams/${encodeURIComponent(slug)}/loeschen`, { method: "POST", body: JSON.stringify({ name }) }),
  adminTeams: () => req<AdminTeamFreigabe[]>("/api/admin/teams"),
  adminEventVorschlaege: () => req<AdminEventVorschlag[]>("/api/admin/teams/event-vorschlaege"),
  adminEventVorschlagEntscheiden: (id: number, annehmen: boolean, notiz?: string, fedWeit = true) =>
    req<{ vorschlag: EventVorschlag; global: boolean }>(`/api/admin/teams/event-vorschlaege/${id}`, { method: "POST", body: JSON.stringify({ annehmen, notiz: notiz || null, fed_weit: fedWeit }) }),
  teamEventVorschlagen: (slug: string, id: number) =>
    req<{ vorschlag: EventVorschlag }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/vorschlag`, { method: "POST" }),
  teamEventVorschlagZurueck: (slug: string, id: number) =>
    req<{ vorschlag: null }>(`/api/teams/${encodeURIComponent(slug)}/events/${id}/vorschlag`, { method: "DELETE" }),
  adminTeamEntscheiden: (id: number, ok: boolean, notiz?: string) =>
    req<{ freigabe: string }>(`/api/admin/teams/${id}`, { method: "POST", body: JSON.stringify({ ok, notiz: notiz || null }) }),
};

// ---- Teams ----
export type TeamRolle = "leiter" | "moderator" | "mitglied";
export interface TeamAuftritt { name: string; slug: string; beschreibung: string | null; logo_url: string | null; farbe: string | null; banner_url?: string | null; banner_fokus?: string | null; sportarten?: string[]; land?: string | null }
export interface TeamKurz extends TeamAuftritt { id: number; rolle: TeamRolle; status: "aktiv" | "angefragt"; anfragen: number; freigabe: string | null;
  /** Primaeres Team (10.11.2026): zaehlt in globalen Events / ist das Team, fuer das man dort antritt / selbst gewaehlt */
  wertbar?: boolean; primaer?: boolean; primaer_gewaehlt?: boolean;
  /** als primaer markierbar: aktive Mitgliedschaft, nicht das offizielle Team (11.11.2026) */
  waehlbar?: boolean }
/** Team-Bestenlisten der Community (03.11.2026): je Kennzahl Summe der besten `top` Fahrer, `<k>_fahrer` = wie viele davon. */
export type TeamVergleichKennzahl = "pumps" | "distance_m" | "time_s" | "sessions" | "runs";
export type TeamVergleichZeile = Pick<TeamAuftritt, "name" | "slug" | "logo_url" | "farbe" | "land"> & { mitglieder: number; aktive: number; sportarten?: string[] }
  & Record<TeamVergleichKennzahl | `${TeamVergleichKennzahl}_fahrer`, number>;
export interface TeamVergleich { period: string; top: number; teams: TeamVergleichZeile[]; quellen?: string[] }
/** Community-Seite: laufende und bald beginnende Events (ohne Bestenlisten) */
export interface EventPromotedBy { slug: string; name: string; logo_url: string | null; farbe: string | null }
export interface EventVorschlag { status: "vorgeschlagen" | "angenommen" | "abgelehnt"; notiz: string | null; am: string | null; entschieden_am: string | null }
export interface AdminEventVorschlag extends TeamEventKurz {
  team: EventPromotedBy & { id: number; land?: string | null };
  vorschlag: EventVorschlag; von: { user_id: number; name: string | null } | null; kennzahlen: string[]; summen: string[];
}
export interface MitfahrerZeile {
  session_id: number; user_id: number; name: string | null; avatar_url: string | null; started_at: string | null;
  ended_at: string | null; tz: string | null; spot: string | null; runs: number; foiling_km: number;
  zeit_verborgen?: boolean; ort_verborgen?: boolean; ueberlappt: boolean | null; eigene: boolean; gleicher_spot: boolean | null;
}
export interface TeamEventKurz {
  id: number; titel: string; beschreibung: string | null; start: string; ende: string; zeitzone: string | null;
  status: "kommend" | "laeuft" | "auswertung" | "beendet"; sportarten: string[]; spots: { id: number; name: string | null }[];
  team: { slug: string; name: string; logo_url: string | null; farbe: string | null; land?: string | null };
  /** Globales Event (06.11.2026): jeder nimmt automatisch teil */
  global?: boolean;
  /** Als globales Event vorgeschlagen und angenommen (16.11.2026): das ausrichtende Team */
  promoted_by?: EventPromotedBy | null;
  /** Bild unten in der Kachel (10.11.2026): Eventbild, sonst Teambild (wenn das Event es zeigt), sonst null */
  banner_url?: string | null; banner_fokus?: string | null;
  /** Federation: Event einer Partner-Instanz — eigener Link, Instanz als Abzeichen */
  link?: string; heimat?: string;
  /** Event mehrerer Teams (16.11.2026): ausrichtendes + angenommene Teams, fuer die Zeile „Mit:“ in der Kachel */
  mit_teams?: { slug: string; name: string; logo_url: string | null; farbe: string | null }[];
}
export interface TeamListenEintrag extends TeamAuftritt { id: number; mitglieder_anzahl: number; anmeldungen_zulassen: boolean; bestenlisten_oeffentlich: boolean;
  sessions_30d?: number }   // Sessions der Mitglieder in 30 Tagen (02.11.2026, „aktivste Teams")
export interface TeamEinstellungen {
  name: string; slug: string; beschreibung: string; farbe: string;
  anmeldungen_zulassen: boolean; automatisch_akzeptieren: boolean; oeffentlich: boolean;
  mitglieder_sichtbar: "mitglieder" | "angemeldete"; banner_fokus: string; land: string;
}
export interface TeamInfo extends TeamAuftritt {
  id: number; mitglieder_anzahl: number; oeffentlich: boolean; bestenlisten_oeffentlich: boolean;
  anmeldungen_zulassen: boolean; automatisch_akzeptieren: boolean; mitglieder_sichtbar: "mitglieder" | "angemeldete";
  meine_rolle: TeamRolle | null; mein_status: "aktiv" | "angefragt" | null;
  darf_bestenlisten: boolean; darf_mitglieder: boolean;
  /** Offizielles Team (server TEAM_GLOBAL): nur hier gibt es globale Events */
  offiziell?: boolean;
  chat_scope?: string | null;   // nur fuer aktive Mitglieder
  anfragen_offen?: number;      // offene Beitrittsanfragen, nur fuer Leitung/Moderatoren > 0
  spots?: { id: number; name: string | null }[];
  // nur fuer den Leiter:
  freigabe?: "keine" | "wartet" | "frei" | "abgelehnt"; freigabe_notiz?: string | null;
  auftritt_geaendert?: boolean; frei?: TeamAuftritt | null;
}
export interface TeamTafel {
  id?: number; kennzahl: string; sportart: string; accel_only: boolean; nur_brett: boolean;
  foil_band: string; nur_teamspots: boolean;
}
export interface TeamZeile {
  rang: number; name: string | null; initialen: string; value: number;
  user_id?: number; avatar_url?: string | null; session_id?: number; started_at?: string | null; spot?: string | null;
  /** Bestenlisten aus EINEM Lauf (Strecke, Dauer, Tempo, Gleiten, Sprints): Lauf in der Session (`?run=`), 11.11.2026 */
  run_idx?: number;
  /** Nationalitaet (ISO), nur fuer Eingeloggte */
  land?: string | null;
  /** Offene Meldung „nicht Pumpfoil" gegen (eine der) Sessions dieser Zeile, noch nicht entschieden (08.11.2026). */
  strittig?: boolean;
  /** Globale Events: Teams der Person (Wappen-Spalte, 07.11.2026) — dieselben wie in der Team-Wertung. */
  teams?: { slug: string; name: string; logo_url: string | null; farbe: string | null }[];
  /** Gemischte Ansicht (z. B. Pumpfoil + Foil Scoot, 08.11.2026): Sportart(en) dieser Zeile fuers Abzeichen. */
  sportarten?: string[];
}
export interface TeamStatistik {
  sessions: number; runs: number; pumps: number; distance_m: number; time_s: number; spots: number;
  aktive: number; mitglieder: number;
}
export interface TeamLogbuchEintrag {
  kennzahl: string; sportart: string; user_id: number | null; name: string | null; avatar_url: string | null;
  session_id: number | null; wert: number; vorher_user_id: number | null; vorher_name: string | null;
  vorher_wert: number | null; gefahren_am: string | null; erfasst_am: string | null;
}
/** Team-Rangliste eines globalen Events: Summe der besten N Mitglieder (`fahrer` davon gezaehlt, `teilnehmer` im Event). */
export interface TeamWertungZeile extends Pick<TeamAuftritt, "name" | "slug" | "logo_url" | "farbe" | "land"> {
  rang: number; value: number; fahrer: number; teilnehmer: number;
  /** ein mitgezaehltes Mitglied hat eine offene Meldung (08.11.2026) */
  strittig?: boolean;
  /** Gemischte Ansicht (z. B. Pumpfoil + Foil Scoot, 08.11.2026): Sportart(en) dieser Zeile fuers Abzeichen. */
  sportarten?: string[];
}
export interface TeamTafelMitZeilen extends TeamTafel { zeilen: TeamZeile[]; teams?: TeamWertungZeile[];
  /** Sprints: Teams mit weniger als N Fahrern (Event-Einstellung), ohne Rang (12.11.2026) */
  teams_ungewertet?: Omit<TeamWertungZeile, "rang">[];
  /** globale Events: die eigene Zeile, auch hinter den gezeigten Plaetzen */
  eigene?: TeamZeile | null;
  /** Events: wann die Bestenliste gerechnet wurde (ISO) */
  stand?: string }
export interface TeamOeffentlich extends TeamAuftritt { id: number; mitglieder_anzahl: number; period: string; tafeln: TeamTafelMitZeilen[]; events?: TeamEvent[] }
export type TeamEventTafel = Pick<TeamTafel, "kennzahl" | "sportart" | "accel_only" | "nur_brett" | "foil_band">;
export interface TeamEventIn {
  fed_weit?: boolean;   // neues globales Event federationsweit (Vorgabe ja)
  titel: string; beschreibung?: string | null; start: string; ende: string; zeitzone?: string | null;
  tafeln: TeamEventTafel[]; spot_ids: number[]; vorlage?: string | null; kunst_runden_tage?: number; kunst_abstimmen_tage?: number;
  ohne_dateien?: boolean; teambild_zeigen?: boolean; summen?: string[];
  /** nur fuer Events ohne Bestenliste */
  summen_sportart?: string; summen_accel_only?: boolean;
  /** Globales Event (nur im offiziellen Team) und Teamwertung: beste N, 0 = alle */
  global_event?: boolean; team_wertung_n?: number | null;
}
export type RefereeStatus = "entwurf" | "offen" | "veroeffentlicht" | "abgelehnt" | "aufgehoben";
export interface RefereeKorrektur {
  id: number; status: RefereeStatus; session_id: number; user_id: number; fahrer: string | null; lauf_start_ms: number;
  run_idx?: number | null; grund: string; kommentar_oeffentlich: string | null; veroeffentlicht_am: string | null;
  abgeschlossen_am: string | null; bearbeitet_am?: string | null;
  wirkung: null | { vorher: Record<string, { rang: number; value: number } | null>; nachher: Record<string, { rang: number; value: number } | null> };
  // nur im Board (intern)
  notiz_intern?: string | null; erstellt_von?: string | null; erstellt_von_id?: number; erstellt_am?: string | null; von_teilnehmer?: boolean;
  bestaetigt_von?: string | null; abgeschlossen_von?: string | null;
  kommentare?: { id: number; von: string; user_id: number; text: string; am: string }[];
}
export interface RefereeKandidat {
  kennzahl: string; sportart: string; rang: number; user_id: number; name: string; value: number;
  session_id: number; run_idx: number | null; lauf_start_ms?: number; hinweise: string[];
}
export interface RefereeBoard {
  event_id: number; titel: string; status: string; frist_bis: string | null; wirkung_erlaubt: boolean;
  referees: string[]; ich: number; gruende: string[]; kandidaten: RefereeKandidat[]; korrekturen: RefereeKorrektur[];
}

export interface TeamEvent {
  /** Referee Board (16.11.2026): oeffentliche Korrekturen + ob der Betrachter Referee ist. */
  korrekturen?: RefereeKorrektur[];
  referee?: boolean;
  /** Teilnehmer duerfen Laeufe anderer zur Pruefung melden (bis zum Festschreiben); gemeldet = [[session_id, run_idx]]. */
  melden?: { erlaubt: boolean; gemeldet: number[][]; gesperrt: number[][]; ich: number };
  /** Events mehrerer Teams (16.11.2026): Team-Wertung wie global, beteiligte Teams; `gastgeber` fuer Gast-Team-Mitglieder. */
  mehrteam?: boolean;
  teams_beteiligt?: { slug: string; name: string; logo_url: string | null; farbe: string | null; status: string }[];
  team_slug?: string;
  /** Als globales Event vorschlagen (16.11.2026): Stand fuer das Team; promoted_by fuer alle, wenn angenommen. */
  vorschlag?: EventVorschlag | null;
  promoted_by?: EventPromotedBy | null;
  gastgeber?: any;
  /** Regel-/Auswertungsstand (16.11.2026): beim Festschreiben festgehalten; vorher der aktuelle als Vorschau. */
  stand?: null | { festgeschrieben: string; regeln: string; wertung: string; erkennung: Record<string, number>;
    sprint_aktuell: number; sprints: Record<string, number>; korrekturen: number; server: string | null;
    regeln_text?: { titel: string; intro: string; abschnitte: { key: string; titel: string; text: string }[] } | null };
  stand_aktuell?: null | { regeln: string; wertung: string; server: string | null };
  /** Filter „Wertungsklasse" (10.11.2026): angebotene Klassen mit Anzahl (leer = kein Filter), aktive Klasse */
  klassen?: Record<string, number>; klasse?: string | null;
  id: number; titel: string; beschreibung: string | null; start: string; ende: string; zeitzone: string | null;
  vorlage: string | null; kunst?: { runden_tage: number; abstimmen_tage: number } | null; status: "kommend" | "laeuft" | "auswertung" | "beendet";
  spots: { id: number; name: string | null }[]; spot_ids: number[]; einfrieren_am: string;
  tafeln: TeamTafelMitZeilen[];
  /** Eventbild, auch fuer Gaeste (ohne Freigabe, Jans Entscheidung 01.11.2026) */
  banner_url?: string | null; banner_fokus?: string | null;
  /** keine von Hand hochgeladenen Dateien (FIT/GPX/TCX); Uhr, App, Kontoverknuepfungen zaehlen */
  ohne_dateien?: boolean;
  /** ohne eigenes Eventbild das Teambild zeigen (Standard an) */
  teambild_zeigen?: boolean;
  /** Gesamtsummen ueber alle Teilnehmer: angeklickte Schluessel (teams.EVENT_SUMMEN) und ihre Werte */
  summen_auswahl?: string[]; summen?: Partial<Record<string, number>>;
  /** Sportart/Bewegungsdaten der Summen, wenn das Event keine Bestenliste hat */
  summen_sportart?: string; summen_accel_only?: boolean;
  /** Globales Event (06.11.2026) und Teamwertung (beste N, 0 = alle) */
  global?: boolean; team_wertung_n?: number;
  /** Globale Events (10.11.2026): fuer welches seiner Teams der Betrachter antritt — nur, wenn er in einem zaehlt */
  mein_team?: EventMeinTeam | null;
  /** „Du bist angetreten für …" (11.11.2026): Team(s) des Betrachters laut Zuordnung des Events, und ob er Werte hat */
  angetreten?: { slug: string | null; name: string | null; logo_url: string | null; farbe: string | null }[];
  angetreten_mit_werten?: boolean;
}
export interface EventMeinTeam {
  auswahl: { id: number; slug: string; name: string; logo_url: string | null; farbe: string | null }[];
  gewaehlt: number | null; primaer: number | null; effektiv: number | null; aenderbar: boolean;
  /** eigene Teams, die in globalen Events nicht auftauchen (ausgegraut), und das markierte primaere Team (11.11.2026) */
  nicht_zaehlend?: { id: number; slug: string; name: string; logo_url: string | null; farbe: string | null }[];
  markiert?: number | null;
}
export interface TeamAbzeichen {
  rang: number; event: string; team: string; team_slug: string; farbe: string | null; kennzahl: string; wert: number; datum: string;
  global?: boolean; event_id?: number; sportart?: string | null;
}
export interface TeamMitglied {
  user_id: number; name: string; avatar_url: string | null; rolle: TeamRolle; seit: string | null;
  /** nur bei Anfragen, fuer Leitung/Moderatoren: Sessions je Sportart und je Spot (meistgefahrene zuerst) */
  profil?: { sessions: number; sportarten: { sport: string; n: number }[]; spots: { name: string; n: number }[] };
}
export interface TeamEinladungInfo extends TeamAuftritt { id: number; art: "join" | "apply"; oeffentlich: boolean; mein_status: string | null }
export interface AdminTeamFreigabe {
  id: number; neu: TeamAuftritt; alt: TeamAuftritt | null; oeffentlich: boolean;
  leiter: { user_id: number; name: string | null } | null;
}

export interface AdminFeedback {
  id: number;
  text: string;
  url: string | null;
  at: string | null;
  name: string | null;
  email: string | null;
  starred?: boolean;   // ⭐ Testimonial-Archiv — überlebt „Alle löschen"
  attachments?: { id: number; kind: string; filename: string | null; bytes: number }[];
}

export interface StatRecord {
  user_id?: number | null;   // fuer den Online-Punkt am Profilbild (Server additiv seit 01.10.2026)
  tz?: string | null;   // IANA-Zeitzone des Spots — Uhrzeiten in Spot-Ortszeit anzeigen
  session_id: number | null;
  value: number;
  started_at: string | null;
  run_idx?: number | null;
  name?: string | null;
  avatar_url?: string | null;
  spot?: string | null;
  track_preview?: string | null;
  sportarten?: string[];   // gemischte Ansicht: Sportart der Rekord-Session (08.11.2026)
}
// Trainingskurve: je Session der Median des Hoechstpulses nach 1/2/5 Minuten Lauf.
// `hr60`/`hr120`/`hr300` = die Werte, `n60`/`n120`/`n300` = aus wievielen Laeufen sie kommen.
export interface HrProgress {
  sport: string;
  sports: { sport: string; sessions: number }[];
  marks: number[];
  // Nur mit `grid=1`: die Sekunden-Marken des feinen Rasters, und je Session `g` (Median-Puls
  // je Marke) und `gn` (Zahl der Laeufe). Gleiche Laenge und Reihenfolge wie `grid`.
  grid?: number[];
  series: { session_id: number; started_at: string | null;
            // `g`/`gn` = Median-Puls und Lauf-Zahl je Raster-Marke, `dg` derselbe Median fuer den
            // ANSTIEG gegenueber dem Start-Puls. Je Marke daneben `hr<n>` bzw. `d<n>`.
            g?: (number | null)[]; gn?: number[]; dg?: (number | null)[];
            [k: string]: number | string | null | (number | null)[] | number[] | undefined }[];
}

export interface SocialItem {
  id: number;
  platform: string;
  external_id: string;
  url: string;
  title: string | null;
  thumb_url: string | null;
  published_at: string | null;
  user_id: number;
  user_name: string | null;
  user_avatar: string | null;
  channel_url: string | null;
}

export interface SocialChannelState {
  url: string | null;
  pending_url: string | null;
  status: "none" | "pending" | "approved" | "rejected" | "blocked";
  blocked: boolean;
  rejected_reason: string | null;
  approved_at?: string | null;
}

export interface AdminSocialChannel {
  user_id: number;
  user_name: string | null;
  url: string | null;
  pending_url: string | null;
  channel_id: string | null;
  blocked: boolean;
  videos: number;
  fetched_at: string | null;
}

export interface AdminSocialItem {
  id: number; url: string; title: string | null; reports: number; blocked: boolean; user_id: number;
}

export interface FoilStatsGroup {
  foil_id: number | null;
  brand: string | null;
  model: string | null;
  size: string | null;
  aspect_ratio: number | null;
  sessions: number;
  stats: OverallStats;
}

export interface OverallStats {
  // Tatsaechlich verwendete Sportart + Auswahlliste (haeufigste zuerst) — s. api.stats.
  sport?: string;
  sports?: { sport: string; sessions: number }[];
  count: number;
  foiling_km: number;
  foiling_min: number;
  pumps: number;
  runs_total: number;
  records: {
    distance: StatRecord;
    duration: StatRecord;
    speed: StatRecord;
    runs: StatRecord;
    glide: StatRecord;
  };
}

export interface PairedDevice {
  /** Wie viele Sessions haengen dran? 0 = fehlgeschlagener Pairing-Versuch, darf ganz weg. */
  sessions?: number;
  id: number;
  label: string | null;
  created_at: string | null;
  last_seen_at: string | null;
  revoked_at: string | null;
  hidden_at?: string | null;
  hidden_total?: number;
  app_version: string | null;
  platform: string | null;
  latest_version: string | null;
  update_available: boolean;
  model: string | null;       // aufgelöstes Modell (aus Part-Number), z. B. "fēnix® 7X Pro"
  model_id: string | null;    // Katalog-/Download-ID -> /api/app/download/<id>
  record_mode: string;        // Aufzeichnungsmodus dieser Uhr (full|lite|gps)
  gnss_mode?: string;         // GNSS-Stufe dieser Uhr (best|l1|two|gps), nur Garmin ab 1.0.77
  gps_sparen?: boolean;       // Speicher sparen: GPS + Accel nur um bewegte Abschnitte (Standard nach Ablage)
  gps_sparen_moeglich?: boolean;  // alle Garmin-Uhren, wirkt ab Uhr 1.0.92
  fit_accel?: "auto" | "on" | "off";  // Bewegungsdaten in Garmins Aktivitaetsdatei (21.11.2026), Uhr ab 1.0.100
  fit_accel_moeglich?: boolean;
  fit_accel_alt?: boolean;            // App-Version der Uhr kennt den Schalter noch nicht
  fit_accel_jetzt?: boolean | null;   // was gerade gilt (bei „auto" nach der Regel)
  speicher_kb?: number;
  bild_url?: string | null;   // Geraetebild der Uhr (/media/uhrbilder/<id>.webp), nur Garmin       // gemessene Speichergrenze dieser Uhr bzw. des Modells (0 = nicht gemessen)
  water_lock?: string;        // Wassersperre dieser Uhr (auto|on|off); nicht fuer Garmin
  accel_wakeup?: string | null;       // Wake-up-Sensor (on|off), null = Standard; nur Wear
  accel_wakeup_standard?: string;     // was ohne Override gilt (Konto bzw. global)
  low_accel: boolean;         // FR55 & Co.: 'full' wird automatisch auf 'lite' gekappt
  // Displaymaße/Form aus dem Build-Katalog (nur Garmin; Apple/Wear melden sie noch nicht) —
  // damit die Layout-Vorschau die ECHTE Größe dieser Uhr nutzen kann.
  screen_w?: number | null;
  screen_h?: number | null;
  shape?: string | null;
  // Eigene Layouts: Speicher reicht? Und hat DIESE Uhr einen Absturz gemeldet (Canary)?
  // Ein Absturz schaltet die Layouts nur für diese Uhr ab, bis der Nutzer zurücksetzt.
  layout_capable?: boolean;
  // Was die Uhr von den Datenseiten zeigen kann: "layouts" | "klassik" | "lite" (nur Garmin).
  seiten_klasse?: string | null;
  layout_canary_count?: number;
  layout_canary_at?: string | null;
  // Warum liefert der Server dieser Uhr (keine) Layouts: on | off_user | off_memory | off_canary
  // | off_model | off_nolayout. Ohne diese Begründung bleibt bei „steht auf An, kommt aber nichts"
  // nur Raten.
  layout_state?: string;
}

export interface AppDevice {
  id: string;
  name: string;
  family: string;
  w: number;
  h: number;
  bytes: number;
  version?: string;
}

/** Home › Homespot › „Meine Spots" (03.11.2026): je eigenem Spot ein paar Zahlen, zuletzt besuchte zuerst. */
export interface MeinSpot { spot_id: number; name: string | null; water: string | null; sessions: number; first: string | null;
  last: string | null; time_s: number; distance_m: number; runs: number; pumps: number; sports: string[]; foil_sessions: number }

/** Downwind (12.12.2026, server/app/sportzahlen.py `_schnellste`): bestes Fenster ueber eine feste Strecke. */
export type DwBest = { s: number; kmh: number; i0: number; i1: number };
