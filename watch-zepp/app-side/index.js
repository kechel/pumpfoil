import { BaseSideService } from "@zeppos/zml/base-side";
import { ersatzServer } from "./ersatz.js";

// App-Side-Service (Zepp-Handy-App): Bindeglied Uhr <-> pumpfoil.org (Uhr darf kein freies HTTP).
// STATELESS: kein @zos/settings hier (im Side-Service nicht auflösbar -> crasht beim Laden).
// Die Uhr (page) hält Token/Claim in @zos/storage LocalStorage und schickt sie pro Request mit.
//
// PAIRING = REVERSE (wie Garmin/alle Uhren): die Uhr zeigt einen Code (pair-init), der Nutzer
// trägt ihn auf pumpfoil.org/Konto ein, die Uhr pollt (pair-poll) und bekommt das Device-Token.
//
// EINZIGE Ausnahme vom „stateless": der Ersatz-Server fuer Uploads (ersatz.js, docs/ERSATZ-SERVER.md) merkt sich
// seine Liste und den Beginn einer Ausfall-Serie im globalen `settings.settingsStorage` des Side-Service (nicht
// @zos/settings — das ist hier nicht aufloesbar; `settings.settingsStorage` nutzt auch BaseSideService selbst).

const BASE = "https://pumpfoil.org";

function iso(ms) { return new Date(ms).toISOString(); }
function parse(r) { return typeof r.body === "string" ? JSON.parse(r.body) : r.body; }

// Dauerhafter Speicher nur fuer den Ersatz-Server. Fehlt er (aeltere Zepp-App), bleibt alles wie bisher.
function ersatzSpeicher() {
  try {
    if (typeof settings !== "undefined" && settings && settings.settingsStorage) return settings.settingsStorage;
  } catch (e) {}
  return null;
}
const ersatz = ersatzServer({
  speicher: ersatzSpeicher(),
  holen: (opt) => fetch(opt),
  warte: (ms) => new Promise((r) => setTimeout(r, ms)),
  jetzt: () => Date.now(),
});

async function postDirekt(token, path, text) {
  console.log("[pumpfoil] POST " + path + " tok=" + (token ? token.slice(0, 6) : "-"));
  const r = await fetch({
    url: BASE + path, method: "POST",
    headers: { "Content-Type": "application/json", "X-Device-Token": token },
    body: text,
  });
  const code = r.status || 0;
  console.log("[pumpfoil] POST " + path + " -> status=" + code + " body=" + (typeof r.body === "string" ? r.body.slice(0, 120) : JSON.stringify(r.body).slice(0, 120)));
  if (code < 200 || code >= 300) { const e = new Error("http " + code); e.status = code; throw e; }
  return r;
}

// Ist der Hauptserver wiederholt nicht erreichbar, geht der Upload unsichtbar an einen Ersatz-Server (ersatz.js) —
// nur wenn der Server einen genannt hat. Sonst genau wie bisher: der Fehler geht an die Uhr.
async function authPost(token, path, body) {
  if (!token) throw new Error("not paired");
  const text = JSON.stringify(body);
  try {
    const r = await postDirekt(token, path, text);
    ersatz.erfolg();
    return r;
  } catch (e) {
    if (!ersatz.zaehlt(e)) throw e;
    ersatz.fehlschlag();
    const r = await ersatz.versuchen(token, path, text, () => postDirekt(token, path, text));
    if (r) return r;
    throw e;
  }
}

async function handle(req) {
  console.log("[pumpfoil] handle: " + (req && req.method));
  // --- Pairing (reverse) ---
  if (req.method === "PAIR_INIT") {
    console.log("[pumpfoil] PAIR_INIT -> fetch " + BASE + "/api/devices/pair-init");
    const r = await fetch({ url: BASE + "/api/devices/pair-init", method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.assign({ label: (req.model || "Amazfit").slice(0, 60), platform: "zepp" },
      // Konto-Wechsel: der Server widerruft das alte Token beim Abholen des neuen (Uhr ab 1.0.14).
      req.oldToken ? { old_token: String(req.oldToken).slice(0, 64) } : {})) });
    console.log("[pumpfoil] PAIR_INIT fetch status=" + (r && r.status));
    const b = parse(r);
    if (!b || !b.code) throw new Error("init failed");
    return { code: b.code, claim_token: b.claim_token };
  }
  if (req.method === "PAIR_POLL") {
    if (!req.claimToken) return { paired: false };
    const r = await fetch({ url: BASE + "/api/devices/pair-poll?claim_token=" + encodeURIComponent(req.claimToken), method: "GET" });
    const b = parse(r);
    if (b && b.device_token) return { paired: true, device_token: b.device_token };
    return { paired: false };
  }

  // --- Config (konfigurierte Datenfelder) ---
  if (req.method === "CONFIG") {
    if (!req.token) return { paired: false };
    // Die Uhr darf kein HTTP -- alles laeuft hier durch. Diese Whitelist war der Grund, warum die
    // Uhr Sprache, Update-Hinweis und Layouts nie sah: sie kamen vom Server, wurden aber hier
    // weggefiltert. `v` (gemeldete App-Version) und `lay` (Uhr will Layouts) gehen jetzt mit raus.
    const qv = req.version ? "&v=" + encodeURIComponent(req.version) : "";
    const ql = req.wantLayouts ? "&lay=1" : "";
    // Modellname als `pn` — dieselbe Stelle, an der Garmin seine Part-Number meldet. Der Server
    // ersetzt damit das generische "Amazfit" durch die echte Uhr (s. devices.py).
    const qm = req.model ? "&pn=" + encodeURIComponent(req.model) : "";
    // Absturz-/Neustart-Meldung der Uhr (Phase 1-4, s. Lauf-Waechter in page/index.js). Ohne
    // diese Zeile bliebe der Waechter auf der Uhr stehen und erreichte den Server nie — genau
    // dieselbe Falle wie damals bei Sprache, Update-Hinweis und Layouts.
    const qc = req.crash ? "&crash=" + encodeURIComponent(req.crash) : "";
    // Speicher-Spitzenwert der App und Systemspeicher der Uhr, beide in KB (s. models.py).
    const qmem = req.mem ? "&mem=" + encodeURIComponent(req.mem) : "";
    const qmt = req.memtot ? "&memtot=" + encodeURIComponent(req.memtot) : "";
    // Speicher voll (Uhr ab 1.0.14): dieselben Parameter wie Garmin, der Server zaehlt entprellt.
    const qsf = req.sfKb ? "&sf=1&kb=" + encodeURIComponent(req.sfKb) : "";
    // `sp=1`: Server liefert `sports` (bis 6 x {id, name}, Standard zuerst) fuer die Sportart-Wahl.
    // `fb=1`: Server darf `fb` (Ersatz-Server fuer Uploads) mitschicken — bleibt hier auf der Handy-Seite, geht
    // NICHT an die Uhr (docs/ERSATZ-SERVER.md).
    const r = await fetch({ url: BASE + "/api/devices/config?p=zepp&sp=1&fb=1" + qv + ql + qm + qc + qmem + qmt + qsf, method: "GET", headers: { "X-Device-Token": req.token } });
    const code = r.status || 0;
    if (code === 401) return { paired: false, revoked: true };
    if (code < 200 || code >= 300) return { paired: true };
    const b = parse(r);
    // Hauptserver lebt: Ausfall-Serie beenden, Ersatz-Liste ersetzen bzw. loeschen (ohne `fb`).
    ersatz.erfolg();
    ersatz.merkeListe(req.token, b && b.fb);
    // `ok`: der Server hat wirklich geantwortet (2xx) — erst dann darf die Uhr Gemeldetes loeschen.
    return { paired: true, ok: true, views: b && b.views, offFoilView: b && b.offFoilView, autoStart: b && b.autoStart,
      // Halten oder kurzer Druck fuer STOPP (Profil-Einstellung, gilt fuer alle Uhren).
      stopMode: b && b.stopMode, colorByValue: b && b.colorByValue,
      foils: b && b.foils, alarmEnabled: b && b.alarmEnabled, alarmDefault: b && b.alarmDefault, speedHigh: b && b.speedHigh, speedLow: b && b.speedLow,
      // Puls-Grenze, Vibrationsmuster, Wiederholung und Aufzeichnungsmodus. FEHLTEN hier —
      // und damit konnte die Uhr sie nicht kennen, egal was sie koennte: kein Puls-Alarm,
      // ein einziges Vibrationsmuster, keine Wiederholung, und „sparsam"/„nur GPS" aus dem
      // Profil wirkte nicht (immer 25 Hz). Garmin, Wear OS und Apple Watch haben das alles
      // laengst; geprueft und aufgeschrieben am 18.09.2026 (Paritaets-Durchsicht in
      // docs/TODO.md). GENAU DER FEHLER, vor dem der Kommentar unten bei hrZones warnt.
      hrHigh: b && b.hrHigh, alarmPatternHigh: b && b.alarmPatternHigh,
      alarmPatternLow: b && b.alarmPatternLow, alarmPatternHr: b && b.alarmPatternHr,
      alarmRepeat: b && b.alarmRepeat, alarmRepeatS: b && b.alarmRepeatS,
      // Marken IM LAUF (Strecke/Zeit). Muessen hier durch, sonst kennt die Uhr sie nicht —
      // s. den Absatz darueber.
      runDistM: b && b.runDistM, runDistMode: b && b.runDistMode,
      alarmPatternDist: b && b.alarmPatternDist,
      runTimeS: b && b.runTimeS, runTimeMode: b && b.runTimeMode,
      alarmPatternTime: b && b.alarmPatternTime,
      recordMode: b && b.recordMode,
      // Chunks je Upload-Anfrage (Sammel-Endpunkt, 24.11.2026) — Warnung oben gilt auch hier.
      uploadBatch: b && b.uploadBatch,
      // Neu durchgelassen: Profil-Sprache (i18n), Update-Hinweis, Pausen-Screen und das
      // Layout-Paket (gemischte Seiten-Saetze + Definitionen + Voreinstellung des Schalters).
      language: b && b.language, latestVersion: b && b.latestVersion, pauseView: b && b.pauseView,
      layoutsOn: b && b.layoutsOn, layouts: b && b.layouts, pages: b && b.pages,
      // Wassersperre aus dem Profil ("auto" | "on" | "off"). Nur die VORBELEGUNG fuer
      // "Automatisch" — die Wahl im Uhr-Menue gewinnt und ueberlebt den App-Start
      // (dasselbe Muster wie layoutsOn, s. Kommentar bei den Foil-Knoepfen).
      waterLock: b && b.waterLock,
      offFoilPages: b && b.offFoilPages, pausePages: b && b.pausePages, browseAll: b && b.browseAll,
      // Wert-Skalen der Layout-Grafiken. FEHLTEN hier zuerst: die Uhr liest `r.hrZones`, aber die
      // Whitelist liess sie nicht durch — genau der Fehler, vor dem der Kommentar oben warnt
      // (Sprache/Update-Hinweis/Layouts waren schon einmal aus demselben Grund unsichtbar).
      hrZones: b && b.hrZones, speedZones: b && b.speedZones,
      // Handy-Recorder desselben Kontos (Uhr ab 1.0.14) — auch hier gilt die Warnung oben.
      phone_rec: b && b.phone_rec,
      // Sportart-Wahl vor dem Start (nur id + name, Standard zuerst) — Warnung oben gilt auch hier.
      sports: b && Array.isArray(b.sports)
        ? b.sports.slice(0, 6).map((x) => ({ id: x && x.id, name: x && x.name })) : undefined };
  }

  // --- App beendet (Uhr ab 1.0.14): nicht mehr als „gerade am Pumpen" zaehlen ---
  if (req.method === "APP_CLOSED") {
    if (!req.token) return { ok: false };
    const r = await fetch({ url: BASE + "/api/devices/app-closed", method: "POST", headers: { "X-Device-Token": req.token, "Content-Type": "application/json" }, body: "{}" });
    return { ok: (r.status || 0) >= 200 && (r.status || 0) < 300 };
  }

  // --- Erster GPS-Fix im Startbildschirm (Uhr ab 1.0.14): Spot-Meldung fuer „gerade am Pumpen" ---
  // done = nicht wiederholen (angekommen oder 4xx); sonst probiert die Uhr es beim naechsten Fix.
  if (req.method === "POSITION") {
    if (!req.token || typeof req.lat !== "number" || typeof req.lon !== "number") return { ok: false, done: true };
    const r = await fetch({ url: BASE + "/api/devices/position", method: "POST", headers: { "X-Device-Token": req.token, "Content-Type": "application/json" }, body: JSON.stringify({ lat: req.lat, lon: req.lon }) });
    const st = r.status || 0;
    return { ok: st >= 200 && st < 300, done: st >= 200 && st < 500 };
  }

  // --- Ingest-Upload (Token pro Request) ---
  if (req.method === "START") {
    const m = req.meta;
    // Diese Whitelist ist die einzige Stelle, die den Body baut -> neue Felder muessen hier
    // durchgelassen werden, sonst kommen sie beim Server nie an (app_version = App-Version
    // der Uhr-App, foil_id = gewaehltes Foil).
    const body = { session_uuid: m.session_uuid, started_at: iso(m.started_at_ms), sport: m.sport, gps_hz: m.gps_hz, accel_hz: m.accel_hz, accel_scale: m.accel_scale };
    if (m.app_version) body.app_version = m.app_version;
    if (m.foil_id != null) body.foil_id = m.foil_id;
    // Sportart nur, wenn die Uhr sie mitschickt (= der Nutzer hatte eine Wahl; Uhr nach 1.0.14).
    if (typeof m.sport_class === "string" && m.sport_class) body.sport_class = m.sport_class;
    const r = await authPost(req.token, "/api/ingest/session", body);
    return { ok: true, http: r.status, url: BASE + "/api/ingest/session", body: (typeof r.body === "string" ? r.body.slice(0, 50) : JSON.stringify(r.body).slice(0, 50)) };
  }
  if (req.method === "CHUNK") {
    const r = await authPost(req.token, `/api/ingest/session/${req.session_uuid}/chunk`, { index: req.index, kind: req.kind, encoding: req.encoding, t0_ms: req.t0_ms || 0, count: req.count != null ? req.count : ((req.data && req.data.length) || 0), data: req.data });
    return { ok: true, index: req.index, http: r.status };
  }
  // Mehrere Chunks in EINER Anfrage (Uhr ab 24.11.2026, Server /chunks seit 29.09.2026). Befund Fahrer A: die Uhr starb nach (Fall 2026-11-24-d)
  // ~330 Einzel-Anfragen ueber BLE. `ok` nur, wenn der Server ALLE quittiert — sonst sendet die Uhr den Block erneut
  // (der Server ueberschreibt gleiche Indizes).
  if (req.method === "CHUNKS") {
    const chunks = (req.chunks || []).map((c) => ({ index: c.index, kind: c.kind, encoding: c.encoding, t0_ms: c.t0_ms || 0,
      count: c.count != null ? c.count : ((c.data && c.data.length) || 0), data: c.data }));
    const r = await authPost(req.token, `/api/ingest/session/${req.session_uuid}/chunks`, { chunks });
    let b = r.body;
    if (typeof b === "string") { try { b = JSON.parse(b); } catch (e) { b = null; } }
    const st = r.status || 0;
    const alle = !!(b && Array.isArray(b.received) && b.received.length === chunks.length);
    if (st >= 200 && st < 300 && alle) return { ok: true, n: chunks.length, http: st };
    return { error: "chunks http " + st + " received " + ((b && b.received && b.received.length) || 0) + "/" + chunks.length };
  }
  if (req.method === "COMPLETE") {
    // `pauses` nur mitschicken, wenn es welche gibt — ein leeres Feld wuerde auf dem Server
    // `pause_windows` auf null setzen und damit eine frueher gemeldete Pause loeschen, falls
    // ein Wiederholungsversuch ohne sie ankommt.
    const body = { ended_at: iso(req.ended_at_ms), total_chunks: req.total_chunks };
    if (req.pauses && req.pauses.length) body.pauses = req.pauses;
    if (req.messweg) body.messweg = req.messweg;   // GPS-Diagnose (Neustarts, Zeit ohne Fix, Ortungsmodus), 15.11.2026
    const r = await authPost(req.token, `/api/ingest/session/${req.session_uuid}/complete`, body);
    return { ok: true, http: r.status };
  }
  // TEIL-Upload aus einer Pause heraus: der Server rechnet das Bisherige durch und haelt die
  // Session auf `status = live`. Ausdruecklich NICHT /complete — die Aufnahme laeuft weiter,
  // und die Uhr darf ihre Daten nicht wegwerfen.
  if (req.method === "ANALYZE") {
    const r = await authPost(req.token, `/api/ingest/session/${req.session_uuid}/analyze`, {});
    return { ok: true, http: r.status };
  }
  return { error: "unknown method" };
}

AppSideService(
  BaseSideService({
    onInit() { console.log("[pumpfoil] app-side onInit"); },
    onRun() { console.log("[pumpfoil] app-side onRun"); },
    onDestroy() {},
    onRequest(req, res) {
      console.log("[pumpfoil] onRequest raw=" + JSON.stringify(req));
      handle(req).then((out) => {
        console.log("[pumpfoil] -> res " + JSON.stringify(out));
        res(null, out);
      }).catch((err) => {
        console.log("[pumpfoil] onRequest ERROR: " + ((err && err.message) || String(err)));
        res(null, { error: (err && err.message) || String(err) });
      });
    },
  })
);
