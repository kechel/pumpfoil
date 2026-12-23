// Ersatztakt (23.12.2026) — aus der QUELLE geschnitten: node tests/takt.test.mjs
//
// Auf Amazfit-Uhren steht `setInterval` minutenlang, der Accel-Rueckruf laeuft weiter. Gespielt wird eine Uhr mit
// kuenstlicher Zeit: Zeitgeber, Accel und Ortung lassen sich getrennt anhalten; geprueft wird, was in der Spur landet.
import { readFileSync } from "node:fs";

const quelle = readFileSync(new URL("../page/index.js", import.meta.url), "utf8");
function block(start) {
  let tiefe = 0;
  for (let j = quelle.indexOf("{", quelle.indexOf(")", start)); j < quelle.length; j++) {
    if (quelle[j] === "{") tiefe++;
    else if (quelle[j] === "}" && --tiefe === 0) return quelle.slice(start, j + 1);
  }
  throw new Error("nicht abgeschlossen");
}
const methode = (n) => { const m = new RegExp(`\\n    ${n}\\([^)]*\\) \\{`).exec(quelle); if (!m) throw new Error(n); return block(m.index + 1); };
const zeile = (n) => { const m = new RegExp(`^const [^\\n]*\\b${n} = [^\\n]*$`, "m").exec(quelle); if (!m) throw new Error(n); return m[0]; };
const konst = [...new Set(["GEO_CACHE_MS", "GEO_NEUSTART_NACH_MS", "GEO_NEUSTART_ABSTAND_MS", "TAKT_STILL_MS", "TAKT_ERSATZ_MS",
  "TAKT_DOPPELT_MS", "MAX_SANE_MPS", "GPS_CHUNK"].map(zeile))].join("\n");
const methoden = ["_diagNeu", "_systemModus", "_takt", "_ersatzTakt", "_diagTakt", "sample", "_geoWache", "_geoNeustart",
  "_geoModus", "_geoMessweg", "_displayHalten", "_setBrightMode", "_aktivMs"].map(methode).join(",\n");

let jetzt = 0, aufrufe = [], modus = {};
const DatumFake = { now: () => jetzt };
const uhr = new Function("Date", "log", "getSystemMode", `
  ${konst}
  const DEV_FAKE_GPS = false, DEV_FAKE_LUECKE = false, SPEED_WIN_S = 3, MIN_RUN_MS = 5000, ERSTE_DATENSEITE = 2;
  const RECORDING_BRIGHT_MS = 2147483000, IDLE_BRIGHT_MS = 300000;
  const console = { log() {} };
  const distM = (a, b, c, d) => Math.hypot((c - a) * 111320, (d - b) * 111320);
  const maxKandidat = (_b, _t, v) => v;
  const f = (n) => (o) => { log(n, o); return 0; };
  const setPageBrightTime = f("zeit"), resetPageBrightTime = f("zeit-reset"), pauseDropWristScreenOff = f("arm"),
        resetDropWristScreenOff = f("arm-reset"), pausePalmScreenOff = f("hand"), resetPalmScreenOff = f("hand-reset");
  return { state: null, ${methoden},
    renderRecording() { log("zeichnen"); }, applyButton() {}, _vibrate() { log("vibration"); },
    _checkAlarm() { log("alarm"); }, _checkMarks() { log("alarm"); }, _luecke() {}, _pushSpeed() {},
    _updateRun() { this.state.foiling = this.state.cur > 3; }, _flushGpsBuffer() {}, persistActive() {}, _pauseMahnen() {} };
`)(DatumFake, (n, o) => aufrufe.push([n, o, jetzt]), () => modus);

let fehler = 0;
const pruefe = (ok, text) => { if (!ok) { fehler++; console.log("FEHLER:", text); } else console.log("ok:", text); };

// Fenster [von, bis) in Sekunden: takt = Zeitgeber steht, accel = auch der Accel steht, ortung = Position friert ein,
// rueckruf = false: die Ortung ruft im Dunkeln nicht zurueck (Position bleibt aber abfragbar). bremse: steht der Fahrer?
function fahrt({ dauer = 300, takt = [], accel = [], ortung = [], rueckruf = true, hz = 25, tempo = 5, abgelegt = false }) {
  const drin = (l, t) => l.some(([a, b]) => t >= a * 1000 && t < b * 1000);
  const t0 = 1_000_000; jetzt = t0; aufrufe = [];
  let lat = 47;
  const s = uhr.state = { recording: true, paused: false, startedAtMs: t0, pausedMs: 0, screen: "recording", gps: [], gpsFile: "x",
    gpsBuffer: [], dist: 0, hrSum: 0, hrN: 0, hrMax: 0, w: {}, almOn: true, geoFixMs: t0, geoNeustartMs: 0, geoNeustarts: 0, geoAusS: 0,
    geoAusMaxS: 0, geoAusLauf: 0, geoCallback() {}, haltenArm: 0, haltenHand: 0,
    geo: { getStatus: () => "A", getLatitude: () => lat, getLongitude: () => 11, start() {}, stop() {}, onChange() {}, offChange() {} },
    screenSensor: { dunkel: false, getStatus() { return this.dunkel ? 2 : 1; }, getAodMode: () => true },
    wearSensor: { getStatus: () => (abgelegt ? 0 : 1) } };
  uhr._diagNeu(jetzt);
  let phase = 0, stand = false;   // nach einem Stillstand beginnt der Zeitgeber mit neuer Phase
  const schritt = 1000 / hz;
  let naechsterAccel = 0, naechsterTakt = 1000;
  for (let t = 1; t <= dauer * 1000; t++) {
    jetzt = t0 + t;
    const steht = drin(takt, t); s.screenSensor.dunkel = steht;
    if (t % 1000 === 400 && !drin(ortung, t)) {
      lat += tempo / 111320;
      if ((rueckruf || !steht) && !drin(accel, t)) { s.geoLast = [lat, 11, jetzt]; uhr._ersatzTakt(); }
    }
    if (t >= naechsterAccel) { naechsterAccel = t + schritt; if (!drin(accel, t)) uhr._ersatzTakt(); }
    if (steht) { stand = true; continue; }
    if (stand) { stand = false; naechsterTakt = t + 137; }
    if (t >= naechsterTakt) { naechsterTakt = t + 1000; uhr._takt(); }
  }
  const p = s.gpsBuffer, dt = p.slice(1).map((q, i) => q[0] - p[i][0]);
  return { n: p.length, dt, max: Math.max(...dt), min: Math.min(...dt), mw: uhr._geoMessweg(), s, aufrufe: aufrufe.slice() };
}
const zahl = (r, n) => r.aufrufe.filter((a) => a[0] === n).length;

let r = fahrt({});
pruefe(r.n === 300 && r.max === 1000, `ohne Stillstand unveraendert 1 Hz (${r.n})`);
pruefe(r.mw.takt_ersatz === 0 && r.mw.takt_still_n === 0 && r.mw.app_still_s === 0, "ohne Stillstand springt der Ersatz nie ein");

const F = [[20, 72], [100, 275]];   // zwei Luecken wie auf der Bip 6 (52 s, 175 s)
for (const hz of [10, 25, 100]) {
  r = fahrt({ takt: F, hz });
  pruefe(r.n >= 290 && r.max < 3000, `Zeitgeber steht 227 s, Accel ${hz} Hz: ${r.n} von 300 Punkten, groesste Luecke ${r.max} ms`);
  pruefe(r.min >= 500, `keine doppelten Punkte (kleinster Abstand ${r.min} ms)`);
}
pruefe(r.mw.takt_still_n === 2 && Math.abs(r.mw.takt_still_s - 227) <= 3 && r.mw.takt_still_max_s >= 174, `Stillstand gemeldet: ${r.mw.takt_still_n}x, ${r.mw.takt_still_s} s`);
pruefe(r.mw.app_still_s === 0 && Math.abs(r.mw.display_aus_s - 226) < 6 && r.mw.aod === 1, "App lief weiter, Bildschirm aus und AOD gemeldet");
const imDunkeln = r.aufrufe.filter((a) => F.some(([x, y]) => a[2] - 1e6 >= x * 1000 && a[2] - 1e6 < y * 1000));
pruefe(imDunkeln.length === 0, "im Dunkeln weder Zeichnen noch Vibration noch Alarm");

r = fahrt({ takt: F, rueckruf: false });
pruefe(r.n >= 290, `ohne Ortungs-Rueckruf reicht die bewegte Position (${r.n})`);

r = fahrt({ takt: F, ortung: F, rueckruf: false });
pruefe(r.n < 85 && r.mw.gps_alt_n > 200, `eingefrorene Position wird nicht als Stillstand eingetragen (${r.n} Punkte, ${r.mw.gps_alt_n} verworfen)`);
pruefe(r.mw.gps_neustart === 0, "und loest keinen GPS-Neustart aus");

r = fahrt({ takt: F, accel: F, abgelegt: true });
pruefe(r.mw.app_still_s >= 220 && r.mw.takt_ersatz <= 4, `ganze App angehalten: app_still_s ${r.mw.app_still_s}`);
pruefe(r.mw.abgelegt_s > 0, "nicht getragen gemeldet");

// Pause: der Ersatz schreibt nichts
r = fahrt({ dauer: 10 }); const s = r.s; s.paused = true; s.pauseBeiMs = 10000; const vorher = s.gpsBuffer.length;
jetzt += 60000; uhr._ersatzTakt();
pruefe(s.gpsBuffer.length === vorher, "in der Pause kein Punkt");

// Bildschirm halten: an bei Aufnahme, genau einmal zurueck
aufrufe = []; uhr.state = { displayGehalten: false };
uhr._setBrightMode("recording"); uhr._setBrightMode("recording"); uhr._setBrightMode("idle", true); uhr._setBrightMode("idle");
const n = (x) => aufrufe.filter((a) => a[0] === x).length;
pruefe(n("arm") === 2 && n("hand") === 2 && aufrufe.find((a) => a[0] === "arm")[1].duration === 0, "Armsenken + Abdecken ausgesetzt, mit jeder Auffrischung");
pruefe(n("arm-reset") === 1 && n("hand-reset") === 1, "nach der Aufnahme genau einmal zurueckgesetzt");

modus = { systemLock: true, powerSaving: true };
pruefe(uhr._systemModus() === 3, "Systemsperre + Energiesparen = Bits 1 + 2");

console.log(fehler ? `\n${fehler} Fehler` : "\nalle ok");
process.exit(fehler ? 1 : 0);
