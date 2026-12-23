/*
 * Geraete-Schicht des Huawei-Recorders: Sensoren, GPS, Dateien, Wear Engine. Fuer beide
 * SDK-Linien gleich — Lite Wearable (GT) und Wearable (Watch 3/4) kennen dieselben
 * @system-Module. Die Logik selbst steckt in kern.js (in Node getestet); hier wird nur
 * verdrahtet. Was eine Seite anzeigen soll, steht in common/anzeige.js `zustand`.
 *
 * Bekannte Fallen (docs/HUAWEI.md) und was hier dagegen getan wird:
 *  - Wear Engine meldet 206 u. a., wenn die App nicht im Vordergrund ist oder das Handy fehlt
 *    -> Warteschlange mit steigender Wartezeit, Fehler gezaehlt und angezeigt.
 *  - iOS-SDK nimmt nur Nachrichten (<= 1 KB), keine Dateien -> alles in Teilen (kern.teile).
 *  - P2P gleich auf der ersten Seite starten friert die Uhr ein -> erst beim ersten Senden,
 *    fruehestens 3 s nach dem Start.
 *  - 64 KB Heap -> keine Dateiliste, nur der Sendeplan; Bloecke klein; nichts Grosses im Speicher.
 *  - Wird die App mitten in der Aufnahme beendet (Akku, System), ist sie beim naechsten Start
 *    nicht verloren: `laufend.json` sagt, welche Session offen war, und sie wird abgeschlossen.
 */
import sensor from "@system.sensor";
import geolocation from "@system.geolocation";
import file from "@system.file";
import brightness from "@system.brightness";
import device from "@system.device";
import vibrator from "@system.vibrator";
import K from "./kern.js";
import S from "./lauf.js";   // nur Stand + Konfig — das Zeichnen gehoert ins Seiten-Buendel
import C from "./konfig.js";
// Wear Engine kommt von der SEITE herein (R.init(we)), nicht per Import: das app.js-Buendel lag mit ihr
// im Debug-Build ueber 48 KB Datei, die die Uhr nicht laedt („app.js is bigger than 48 KB", 08.10.2026).
var WE = null;   // { P2pClient, Message, Builder }

var PLAN = "internal://app/plan.json";
var GEGEN = "internal://app/gegenstelle.json";
var LAUF = "internal://app/laufend.json";
var KONFIG = "internal://app/konfig";   // in Stuecken konfig0, konfig1 … (s. R.konfigSchreiben)
var LOG = "internal://app/log.txt", LOG_ALT = "internal://app/log-alt.txt";
var AUSWAHL = "internal://app/auswahl.json";   // Wahl auf der Uhr: Alarm, Foil, Layouts, Touch-Sperre
var HALLO_ALLE_MS = 30 * 60 * 1000;   // Seiten-Konfiguration halbstuendlich neu anfragen

var R = {
  modus: "bereit",            // bereit | laeuft | pause
  mahnung: 0,                 // Pause-Erinnerungen in dieser Pause (s. senden)
  id: "",
  achse: null, sammler: null, anzeige: null,
  plan: new K.Sendeplan(),
  gegen: new K.Gegenstelle(C.GEGENSTELLEN, 0),
  schlange: new K.Warteschlange(),
  p2p: null, startWand: 0, modell: "HUAWEI",
  // Diagnose — geht im /complete mit und steht auf der Uhr, nie nur im Log.
  f: { speicher: 0, accel: 0, gps: 0, puls: 0, sonst: 0 },
  letzterFehler: "",
  accelLetzt: 0, maxLuecke: 0, gpsLetzt: 0,
  // Datenseiten (seiten.js): Lauf-Stand, Seiten-Konfiguration vom Handy, frischer GPS-Punkt
  stand: new S.Stand(), konfig: new S.Konfig(null), fixNeu: null,
  auswahl: new S.Auswahl(null), alarm: new S.Alarm(),
  kTeile: null, halloOffen: false, halloZuletzt: 0
};

function iso(ms) { return new Date(ms).toISOString(); }
function fehler(art, text) { R.f[art]++; R.letzterFehler = text; logEinmal("Fehler " + text); }
// Ablauf-Protokoll (Jan, 23.12.2026: beim Pruefer war nie nachzusehen, was passiert ist): jede Zeile „<Unix-s> <Text>" an
// eine DATEI haengen (kein Heap), mit dem naechsten Hallo ans Handy, von dort zum Server. Uebersteht App-Neustarts;
// geloescht wird nur, was zugestellt ist. Voll (~3 KB, readText liest hoechstens 4096 Byte) -> wird zur alten Datei, davon
// gibt es eine. Keine Orte, keine Messwerte.
var logLen = 0, logVoll = 0, gesagt = {};
function log(text) {
  console.info("Pumpfoil " + text);
  var z = K.ascii((Date.now() / 1000 | 0) + " " + text + "\n");
  if (logLen + z.length > 3000) { file.move({ srcUri: LOG, dstUri: LOG_ALT }); logLen = 0; logVoll++; }
  logLen += z.length;
  file.writeText({ uri: LOG, text: z, append: true });
}
/** Dieselbe Meldung nur einmal je App-Lauf (Sensorfehler kommen im Takt). */
function logEinmal(text) { if (!gesagt[text]) { gesagt[text] = 1; log(text); } }
R.log = log; R.logEinmal = logEinmal;

function schreibe(uri, obj, danach) {
  file.writeText({
    uri: uri, text: JSON.stringify(obj),
    success: function () { if (danach) danach(); },
    fail: function (d, code) { fehler("speicher", "Speicher " + code + " " + uri); }
  });
}
function planSichern() { schreibe(PLAN, R.plan.daten()); }
function laufSichern() {
  if (R.modus === "bereit") return;
  schreibe(LAUF, { id: R.id, n: R.sammler.index, start: R.startWand, zuletzt: Date.now(),
    pausen: R.achse.pausen, hr: R.sammler.hrAnzahl });
}

// Jeder vergebene Index zaehlt im Plan — auch wenn das Schreiben scheitert. Sonst wartete der
// Plan ewig auf eine Datei, die nie kommt; eine fehlende Datei ueberspringt `senden` (gezaehlt).
function chunkSchreiben(c) {
  var id = R.id;
  file.writeText({
    uri: K.dateiChunk(id, c.index), text: JSON.stringify(c),
    success: function () { R.plan.chunk(id); planSichern(); },
    fail: function (d, code) {
      fehler("speicher", "Speicher " + code + " Chunk " + c.index);
      R.plan.chunk(id); planSichern();
    }
  });
}

// Jeder Schritt fuer sich: wirft einer (Funktion fehlt im Simulator/auf einem Modell — 08.10.2026
// „start: TypeError"), laufen die anderen trotzdem an, und der Fehler wird gezaehlt und gezeigt.
// Vorher brach der erste Wurf R.start ab: Aufnahme lief, aber ohne Sensoren.
function versuch(art, name, fn) {
  try { fn(); } catch (e) { fehler(art, name + ": " + e); }
}
function sensorenAn() {
  versuch("accel", "Accel an", accelAn);
  versuch("puls", "Puls an", pulsAn);
  versuch("gps", "GPS an", gpsAn);
}
function accelAn() {
  // Bietet die Uhr gar keine Beschleunigung an (DevEco-Simulator 08.10.2026: sensor hat nur Barometer,
  // Schrittzaehler, Puls, Trageerkennung), ist das KEIN Fehler, sondern ein Zustand: ruhiger Hinweis auf
  // der Uhr, `messweg.accel = "keine"` im /complete — so zeigen die Daten, welche Modelle nichts liefern.
  if (typeof sensor.subscribeAccelerometer !== "function") {
    var k = [];
    for (var x in sensor) k.push(x);
    R.ohneAccel = true;
    log("ohne Beschleunigung, sensor: " + k.join(","));
    return;
  }
  sensor.subscribeAccelerometer({
    interval: "game",
    success: function (r) {
      var jetzt = Date.now();
      if (R.accelLetzt > 0 && jetzt - R.accelLetzt > R.maxLuecke) R.maxLuecke = jetzt - R.accelLetzt;
      R.accelLetzt = jetzt;
      logEinmal("erste Beschleunigung");
      var c = R.sammler.accelWert(r.x, r.y, r.z, R.achse.jetzt(jetzt));
      if (c) { chunkSchreiben(c); laufSichern(); }
    },
    fail: function (d, code) { fehler("accel", "Accel " + code); }
  });
}
function pulsAn() {
  sensor.subscribeHeartRate({
    success: function (r) { R.sammler.puls(r.heartRate); },
    fail: function (d, code) { fehler("puls", "Puls " + code); }
  });
}
function gpsAn() {
  geolocation.subscribe({
    coordType: "wgs84",
    success: function (g) {
      if (!g.latitude && !g.longitude) return;   // Platzhalter 0,0 nie aufzeichnen (ArkTS-Emulator 08.10.2026)
      var jetzt = Date.now();
      var t = R.achse.auf(g.time, jetzt);
      if (t < 0) t = R.achse.jetzt(jetzt);
      R.gpsLetzt = jetzt;
      logEinmal("erster GPS-Punkt");
      R.fixNeu = [g.latitude, g.longitude];
      R.anzeige.fix(g.latitude, g.longitude, g.accuracy, t);
      var c = R.sammler.gpsFix(g.latitude, g.longitude, g.accuracy, t);
      if (c) chunkSchreiben(c);
    },
    fail: function (d, code) { fehler("gps", "GPS " + code); }
  });
}
function sensorenAus() {
  try { sensor.unsubscribeAccelerometer(); } catch (e) { /* war nicht an */ }
  try { sensor.unsubscribeHeartRate(); } catch (e) { /* war nicht an */ }
  try { geolocation.unsubscribe(); } catch (e) { /* war nicht an */ }
}
function bildschirmAn(an) {
  // Verhindert nur den Inaktivitaets-Timeout, nicht Handgelenk senken (Lite-Doku) — aber das
  // ist alles, was eine Lite-App hat; ob die Aufnahme dunkel weiterlaeuft, zeigt die Diagnose.
  versuch("sonst", "Bildschirm", function () { brightness.setKeepScreenOn({ keepScreenOn: an }); });
}

function restSchreiben() {
  var r = R.sammler.rest();
  for (var i = 0; i < r.length; i++) chunkSchreiben(r[i]);
}

R.start = function () {
  if (R.modus !== "bereit") return;
  var jetzt = Date.now();
  R.id = K.neueId(jetzt, Math.random());
  R.startWand = jetzt;
  R.achse = new K.Zeitachse(jetzt);
  R.sammler = new K.Sammler();
  R.anzeige = new K.Anzeige();
  R.maxLuecke = 0; R.accelLetzt = 0;
  R.f = { speicher: 0, accel: 0, gps: 0, puls: 0, sonst: 0 }; R.letzterFehler = ""; R.verworfen = 0;
  R.ohneAccel = false;
  R.stand.neu(); R.fixNeu = null;
  R.plan.neu(R.id);
  var meta = {
    session_uuid: R.id, started_at: iso(jetzt), sport: "pumpfoil",
    gps_hz: 1, accel_hz: 50, accel_scale: 2048,
    device_model: R.modell, app_version: C.APP_VERSION
  };
  // gewaehltes Foil wie Zepp (meta.foil_id, nur wenn gewaehlt); sonst setzt der Server den Profil-Standard
  if (R.auswahl.foilId !== null) meta.foil_id = R.auswahl.foilId;
  // Sportart (Einstellungsseite, nur wenn nicht der Standard gewaehlt ist); ohne setzt der Server den Profil-Standard,
  // das ist der erste Eintrag der Liste — wie Watch 5. Mehr Code passt hier nicht: der Snapshot von app.js scheiterte
  // am 04.11. schon an zwei Zeilen (rc 10, nicht der Heap).
  if (R.auswahl.sport) meta.sport_class = R.auswahl.sport;
  schreibe(K.dateiMeta(R.id), meta, planSichern);
  R.alarm = new S.Alarm();
  R.modus = "laeuft";
  log("Start " + R.id);
  laufSichern();
  bildschirmAn(true);
  sensorenAn();
};

R.pause = function () {
  if (R.modus !== "laeuft") return;
  sensorenAus();
  restSchreiben();
  R.achse.pause(Date.now());
  R.modus = "pause";
  R.mahnung = 0;
  log("Pause, Bloecke " + R.sammler.index);
  R.accelLetzt = 0;
  laufSichern();
};

R.weiter = function () {
  if (R.modus !== "pause") return;
  R.achse.weiter(Date.now());
  R.modus = "laeuft";
  laufSichern();
  sensorenAn();
};

function abschliessen(id, n, endeWand, pausen, hr, extra) {
  var e = { ended_at: iso(endeWand), total_chunks: n, hr_samples: hr,
    hr_source: hr > 0 ? "active" : "none", messweg: { gps: "lite", accel: R.ohneAccel ? "keine" : "lite" } };
  if (pausen && pausen.length > 0) e.pauses = pausen;
  if (extra) e.messweg.accel = extra;
  schreibe(K.dateiEnde(id), e, function () {
    R.plan.ende(id); planSichern();
    file.delete({ uri: LAUF });
  });
}

R.stopp = function () {
  if (R.modus === "bereit") return;
  var jetzt = Date.now();
  if (R.modus === "laeuft") { sensorenAus(); restSchreiben(); }
  else R.achse.weiter(jetzt);   // Stopp aus der Pause: die Pause endet hier
  // Zusammenfassung fuer die Seite nach dem Stopp (wie Zepp: Strecke, Dauer, Schnitt) — aktive Zeit.
  var aktiv = R.achse.jetzt(jetzt);
  var kmh = aktiv > 0 ? R.anzeige.strecke / (aktiv / 1000) * 3.6 : 0;
  R.letzte = { ms: aktiv, laeufe: R.stand.runCount,
    km: (R.anzeige.strecke / 1000).toFixed(2) + " km", kmh: kmh.toFixed(1) + " km/h" };
  R.modus = "bereit";
  log("Stopp, Bloecke " + R.sammler.index + ", Accel-Luecke " + R.maxLuecke + " ms, " + (aktiv / 1000 | 0) + " s");
  R.halloZuletzt = 0;   // Protokoll gleich mitschicken
  bildschirmAn(false);
  abschliessen(R.id, R.sammler.index, jetzt, R.achse.pausen, R.sammler.hrAnzahl);
};

// --- Uebertragung zum Handy -------------------------------------------------------------
//
// Als NACHRICHTEN in Teilen (kern.teile), nicht als Dateien: das iOS-SDK von Wear Engine nimmt
// keine Dateien an, und so ist es fuer Android und iOS derselbe Weg. Eine Datei wird gelesen,
// in Teile < 1 KB zerlegt, Teil fuer Teil geschickt; erst wenn alle quittiert sind, gilt sie
// als erledigt und wird geloescht. Scheitert ein Teil, geht es nach der Wartezeit mit genau
// diesem Teil weiter (das Handy nimmt doppelte Teile ohne Schaden an).

var wache = 0;
var offenDatei = null;    // { d, uri, teile, nr }

function p2p() {
  if (!R.p2p) {
    var g = R.gegen.jetzt();
    logEinmal("P2P an " + g[0] + " Schluessel " + g[1].substring(0, 4));
    R.p2p = new WE.P2pClient();
    R.p2p.setPeerPkgName(g[0]);
    R.p2p.setPeerFingerPrint(g[1]);
    // Nur fuers Protokoll: 205 = App auf dem Handy installiert, 204 = nicht (Paketname, ohne Signatur)
    try { R.p2p.ping({ onSuccess: function () {}, onFailure: function () {},
      onPingResult: function (r) { logEinmal("Handy-App " + g[0] + ": " + r.code); } }); } catch (e) { logEinmal("ping " + e); }
    // Rueckweg Handy -> Uhr: die Seiten-Konfiguration (Antwort auf das Hallo), in Teilen wie hin.
    R.p2p.registerReceiver({
      onSuccess: function () { logEinmal("Empfang vom Handy angemeldet"); },
      // Kein Speicherfehler: das Handy ist nur nicht erreichbar — das sagt schon „Pumpfoil am Handy oeffnen".
      // Gezaehlt unter „sonst" (im Log, nicht als Fehler auf der Uhr).
      onFailure: function () { fehler("sonst", "Empfang Handy"); },
      onReceiveMessage: function (m) { if (typeof m === "string") konfigTeil(m); }
    });
  }
  return R.p2p;
}

/** Empfaenger abmelden (Huawei: spaetestens in onDestroy) — er gehoert der Seite, die gerade geht. */
function p2pAus() {
  if (R.p2p) try { R.p2p.unregisterReceiver({ onSuccess: function () {}, onFailure: function () {} }); } catch (e) { /* war nicht an */ }
  R.p2p = null;
}

/** Ein Teil `PF1|k_konfig.json|nr|anzahl|rest|inhalt` vom Handy; vollstaendig -> speichern + anwenden. */
function konfigTeil(text) {
  var f = text.split("|");
  if (f.length < 6 || f[0] !== "PF1" || f[1] !== "k_konfig.json") return;
  var nr = parseInt(f[2], 10), n = parseInt(f[3], 10);
  if (!(n >= 1 && n <= 200 && nr >= 0 && nr < n)) return;
  if (!R.kTeile || R.kTeile.length !== n) R.kTeile = new Array(n);
  R.kTeile[nr] = f.slice(5).join("|");
  for (var i = 0; i < n; i++) if (typeof R.kTeile[i] !== "string") return;
  var ganz = R.kTeile.join("");
  R.kTeile = null;
  try { R.konfigAnwenden(new S.Konfig(JSON.parse(ganz))); } catch (e) { fehler("speicher", "Konfig kaputt"); return; }
  log("Konfig vom Handy, " + n + " Teile");
  R.konfigSchreiben(ganz);
}

// Pause-Erinnerung alle 10 min (Jan 22.10.2026, immer an): zweimal long2, die Seite springt auf die
// Aktionsseite. Bewusst knapp — der app.js-Snapshot der Lite-Uhren steht an seiner Grenze.
function senden() {
  if (R.modus === "pause" && Date.now() - R.achse.pauseSeit >= (R.mahnung + 1) * 6e5) {
    R.mahnung++; vibrieren("long2", 0); vibrieren("long2", 1500);
  }
  if (!WE) return;   // zwischen zwei Seiten (Wechsel zur Einstellungsseite) gibt es keine Wear Engine
  p2p();   // Empfaenger der neuen Seite gleich anmelden, nicht erst, wenn etwas zu senden ist
  if (!R.schlange.darf(Date.now())) return;
  if (offenDatei) { teilSenden(); return; }
  if (Date.now() - R.halloZuletzt > HALLO_ALLE_MS) R.halloOffen = true;
  if (R.halloOffen) {
    // Hallo zuerst: Modell + Version -> das Handy antwortet mit der Seiten-Konfiguration vom Server.
    offenDatei = { hallo: 1, teile: K.teile("h_hallo.json",
      JSON.stringify({ device_model: R.modell, app_version: C.APP_VERSION }), 1), nr: 0 };
    teilSenden();
    return;
  }
  if (logDran) { var lu = logDran; logDran = ""; logSenden(lu); return; }
  var d = R.plan.naechste();
  if (!d) return;
  var uri = K.dateiVon(d);
  R.schlange.start();
  file.readText({
    uri: uri,
    success: function (r) {
      var name = uri.substring(uri.lastIndexOf("/") + 1);
      offenDatei = { d: d, uri: uri, teile: K.teile(name, r.text, R.plan.offen()), nr: 0 };
      R.schlange.laeuft = false;
      teilSenden();
    },
    fail: function () {
      // Datei fehlt (Schreiben scheiterte, App mitten im Schreiben beendet): ueberspringen,
      // gezaehlt — nie ewig darauf warten.
      fehler("speicher", "fehlt " + uri);
      R.plan.erledigt(d); planSichern();
      R.schlange.ok();
    }
  });
}

// Protokoll als eigene Datei l_<Unix-s>.json gleich nach dem Hallo, erst das alte, dann das laufende. Nicht IM Hallo: alte
// Android-Fassungen koennten Reste eines mehrteiligen Hallos mit dem naechsten mischen; diesen Namen ignorieren sie.
var logDran = "";
function logSenden(uri) {
  file.readText({ uri: uri, success: function (r) {
    var x = r.text;
    if (!x || offenDatei) return;
    offenDatei = { log: uri, l: x.length, voll: logVoll, teile: K.teile("l_" + (Date.now() / 1000 | 0) + ".json",
      JSON.stringify({ device_model: R.modell, app_version: C.APP_VERSION, log: x.substring(0, x.length - 1).split("\n") }), 1), nr: 0 };
    teilSenden();
  }, fail: function () { if (uri === LOG_ALT) logDran = LOG; } });
}
/** Zugestelltes aus dem Protokoll nehmen; was seitdem dazukam, bleibt. */
function logWeg(o) {
  if (o.voll !== logVoll) return;   // inzwischen umgezogen: lieber doppelt senden als etwas verlieren
  if (o.log === LOG_ALT) { file.delete({ uri: LOG_ALT }); logDran = LOG; return; }
  file.readText({ uri: LOG, success: function (r) { var x = r.text.substring(o.l); logLen = x.length; file.writeText({ uri: LOG, text: x }); } });
}

function teilSenden() {
  var o = offenDatei;
  if (!o || !R.schlange.darf(Date.now())) return;
  var b = new WE.Builder();
  b.setDescription(o.teile[o.nr]);
  var m = new WE.Message();
  m.builder = b;
  R.schlange.start();
  var fertig = false;
  // Kommt nie eine Antwort (Verbindung weg mitten im Senden), haengt die Schlange nicht fest.
  clearTimeout(wache);
  wache = setTimeout(function () { if (!fertig) { fertig = true; fehlschlag(-1); } }, 60000);
  p2p().send(m, {
    onSuccess: function () {},
    onFailure: function () {},
    onSendProgress: function () {},
    onSendResult: function (r) {
      if (fertig) return;
      fertig = true;
      clearTimeout(wache);
      codeLog(r ? r.code : 0, r && r.code !== 207 ? r.data : "");
      if (r && r.code === 207) {
        R.gegen.ok();
        R.schlange.laeuft = false;
        o.nr++;
        if (o.nr >= o.teile.length) {
          if (o.hallo) { R.halloOffen = false; R.halloZuletzt = Date.now(); logDran = LOG_ALT; }
          else if (o.log) logWeg(o);
          else { R.plan.erledigt(o.d); planSichern(); file.delete({ uri: o.uri }); }
          offenDatei = null;
          R.schlange.ok();
          setTimeout(senden, 0);   // naechste Datei gleich, nicht erst im 3-s-Takt
        } else {
          teilSenden();   // gleich weiter, solange es laeuft
        }
      } else {
        fehlschlag(r ? r.code : 0);
      }
    }
  });
}

/** Nur Wechsel des Ergebnisses (207 = zugestellt, 206 = Handy nicht erreichbar …), nicht jeden Teil. */
function codeLog(code, text) { if (code !== R.sCode) { log("Senden: Code " + code + (text ? " " + text : "")); R.sCode = code; } }
function fehlschlag(code) {
  codeLog(code);
  R.schlange.fehler(code, Date.now());
  if (R.gegen.fehler()) {
    // Andere Handy-App versuchen (Android <-> iOS); gemerkt wird, was zuletzt angenommen hat.
    p2pAus();
    if (R.gegen.ersteRunde()) R.schlange.naechsterVersuch = Date.now() + 1000;
    schreibe(GEGEN, { i: R.gegen.i });
  }
}

/**
 * Lange Texte in Stuecken zu 3000 Zeichen: file.readText liest auf Lite hoechstens 4096 Byte, eine groessere Konfiguration
 * war nach dem Neustart weg (Emulator 23.12.2026). Ein Stueck unter 3000 Zeichen ist das letzte. Der Text ist ASCII
 * (das Handy schickt Nicht-ASCII als \\uXXXX).
 */
R.konfigSchreiben = function (text) {
  for (var i = 0; i * 3000 <= text.length; i++) {
    file.writeText({ uri: KONFIG + i, text: text.substr(i * 3000, 3000) || " ", fail: function (d, code) { fehler("speicher", "Speicher " + code + " Konfig"); } });
  }
};
R.konfigLesen = function (fertig, i, bisher) {
  i = i || 0;
  file.readText({ uri: KONFIG + i, success: function (d) {
    var t = (bisher || "") + d.text;
    if (d.text.length < 3000) fertig(t); else R.konfigLesen(fertig, i + 1, t);
  } });
};

/** Einmal beim App-Start: Modell, Sendeplan laden, abgebrochene Aufnahme abschliessen. */
R.init = function (we) {
  p2pAus();
  WE = we;
  // Die Seite wird beim Wechsel zur Einstellungsseite neu aufgebaut (Lite kennt nur router.replace) und
  // ruft init erneut: dann nur die Wear Engine der neuen Seite uebernehmen, nicht alles doppelt starten.
  if (R.initDone) return;
  R.initDone = true;
  file.readText({ uri: LOG, success: function (r) { logLen += r.text.length; } });
  log("init " + C.APP_VERSION);
  device.getInfo({
    success: function (i) {
      // Was die Uhr wirklich meldet, roh ins Log — ob `model` der Verkaufsname oder ein Code ist, ist
      // fuer echte Lite-Uhren noch offen (08.10.2026). Daraus wird der Uhrenname am Server.
      log("Geraeteinfo brand=" + i.brand + " manufacturer=" + i.manufacturer + " model=" + i.model + " product=" + i.product + " " + i.windowWidth + "x" + i.windowHeight + " " + i.screenShape);
      // Kein Regex (s. kern.ascii): „HUAWEI" nicht doppelt, Leerzeichen am Ende von Hand abschneiden.
      var roh = "" + (i.model || i.product || "");
      // Simulator meldet „***" — Platzhalter nie als Uhrenname (er landet in der Uhren-Statistik)
      if (roh.indexOf("*") >= 0) roh = "";
      var m = roh.substring(0, 6).toUpperCase() === "HUAWEI" ? roh : "HUAWEI " + roh;
      while (m.charAt(m.length - 1) === " ") m = m.substring(0, m.length - 1);
      R.modell = m + " · HarmonyOS";
    }
  });
  file.readText({
    uri: GEGEN,
    success: function (d) {
      try { R.gegen = new K.Gegenstelle(C.GEGENSTELLEN, JSON.parse(d.text).i); } catch (e) { /* Standard */ }
    }
  });
  file.readText({
    uri: AUSWAHL,
    success: function (d) { try { R.auswahl = new S.Auswahl(JSON.parse(d.text)); } catch (e) { /* neu */ } },
    complete: function () {
      R.konfigLesen(function (t) { try { R.konfigAnwenden(new S.Konfig(JSON.parse(t))); } catch (e) { log("Konfig unlesbar " + t.length); } });
    }
  });
  file.readText({
    uri: PLAN,
    success: function (d) { try { R.plan = new K.Sendeplan(JSON.parse(d.text)); } catch (e) { /* neu */ } },
    fail: function () { log("kein Sendeplan (neu)"); },
    complete: function () {
      file.readText({
        uri: LAUF,
        success: function (d) {
          var l;
          try { l = JSON.parse(d.text); } catch (e) { return; }
          if (!l || !l.id || R.modus !== "bereit") return;
          log("abgebrochene Aufnahme " + l.id + " abschliessen");
          if (!R.plan.finde(l.id)) R.plan.neu(l.id);
          var x = R.plan.finde(l.id);
          if (l.n > x.n) x.n = l.n;
          abschliessen(l.id, x.n, l.zuletzt || Date.now(), l.pausen, l.hr || 0, "lite-abgebrochen");
        }
      });
    }
  });
  setTimeout(function () { setInterval(senden, 3000); }, 3000);
};

/**
 * Einmal je Sekunde von der Seite: Lauf-Stand nachziehen (nur waehrend der Aufnahme, nicht in der
 * Pause — wie Zepp). true = Lauf begonnen oder beendet (die Seite springt dann auf die erste Datenseite).
 */
R.takt = function () {
  if (R.modus !== "laeuft") return false;
  var jetzt = Date.now(), f = R.fixNeu, el = R.achse.jetzt(jetzt);
  R.fixNeu = null;
  var wechsel = R.stand.tick(el, jetzt, !!f, f ? f[0] : 0, f ? f[1] : 0, -1, R.sammler.hr);
  var muster = R.alarm.pruefe(R.konfig, R.auswahl, R.stand.sp3 * 3.6, R.sammler.hr, R.stand, el / 1000, jetzt);
  for (var i = 0; i < muster.length; i++) vibrieren(muster[i], i * 1500);
  return wechsel;
};

/**
 * Muster-ID -> Stoesse, IDs wie Web/Garmin/Wear/Zepp: short1 · short2 · long2 · lsl. Lite kennt nur
 * „short" und „long" (@system.vibrator); was zaehlt, ist dass die Alarme unterscheidbar sind (wie Zepp).
 */
function vibrieren(muster, nach) {
  var folge = muster === "short1" ? ["short"] : muster === "long2" ? ["long", "long"]
    : muster === "lsl" ? ["long", "short", "long"] : ["short", "short"];
  for (var i = 0; i < folge.length; i++) {
    (function (m, t) {
      setTimeout(function () { try { vibrator.vibrate({ mode: m }); } catch (e) { /* ohne Vibrator */ } }, t);
    })(folge[i], nach + i * 600);
  }
}

/** Neue Seiten-Konfiguration: Auswahl vorbelegen, Layouts-Wahl der Uhr darueberlegen, Auswahl sichern. */
R.konfigAnwenden = function (k) {
  R.konfig = k;
  k.layoutsServer = k.layoutsOn;
  R.auswahl.vorbelegen(k);
  R.auswahlAnwenden();
};
/** Nach einer Aenderung auf der Einstellungsseite: Layouts-Wahl wirken lassen und speichern. */
R.auswahlAnwenden = function () {
  var k = R.konfig;
  if (k.layoutsServer === undefined) k.layoutsServer = k.layoutsOn;
  k.layoutsOn = R.auswahl.layouts === null ? k.layoutsServer : R.auswahl.layouts;
  schreibe(AUSWAHL, R.auswahl.daten());
};
R.meter = K.meter;             // fuer common/autostart.js

/** Touch-Sperre: Wahl auf der Uhr, sonst Profil (waterLock „on"). */
R.sperreAn = function () {
  return R.auswahl.sperre === null ? R.konfig.waterLock === "on" : R.auswahl.sperre;
};

/** Was die Datenseiten zum Zeichnen brauchen. */
R.seitenKontext = function () {
  return { s: R.stand, k: R.konfig, el: R.modus === "bereit" ? 0 : R.achse.jetzt(Date.now()) / 1000,
    pausiert: R.modus === "pause", zustand: R.modus === "pause" ? "p" : (R.stand.foiling ? "on" : "off") };
};

/**
 * Aufnahme VERWERFEN (wie Zepp/Wear/Apple: Aktionsseite, zweimal tippen): Sensoren aus, nichts mehr
 * senden, die noch nicht gesendeten Dateien loeschen, kein Ende schreiben. Was schon beim Handy ist,
 * bleibt dort unvollstaendig (s. kern Sendeplan.weg).
 */
R.verwerfen = function () {
  if (R.modus === "bereit") return;
  log("Verwerfen " + R.id + ", Bloecke " + R.sammler.index);
  if (R.modus === "laeuft") sensorenAus();
  R.modus = "bereit";
  bildschirmAn(false);
  if (offenDatei && offenDatei.d && offenDatei.d.id === R.id) offenDatei = null;
  var weg = R.plan.weg(R.id);
  for (var i = 0; i < weg.length; i++) file.delete({ uri: weg[i] });
  planSichern();
  file.delete({ uri: LAUF });
  R.verworfen = Date.now();
};

// Die Seite geht (App-Ende oder Wechsel zur Einstellungsseite): ihre Wear Engine gilt nicht mehr, bis die
// naechste Seite init(we) ruft. Sensoren aus — gewechselt wird nur ausserhalb einer Aufnahme.
R.ende = function () { p2pAus(); WE = null; if (R.modus === "bereit") sensorenAus(); bildschirmAn(R.modus !== "bereit"); };

export default R;
