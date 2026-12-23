// Bedienung der beiden Lite-Seiten gegen einen nachgebauten Swiper. Regeln aus dem Quelltext der Engine
// (ace_engine_lite swiper_component.cpp, observer.js; arkui_ui_lite ui_swipe_view.cpp):
//  - `index` wirkt nur, wenn sich der gebundene Wert aendert; Setzen per `index` loest kein change aus
//  - Krone und Finger bewegen den Swiper selbst; change kommt, wenn er steht — auch auf derselben Seite
//  - kein Umlauf (loop=false)
// Ob die Krone den Swiper wirklich dreht, prueft der Emulator (watch-huawei/emulator), nicht dieser Test.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./e2e/hook.mjs", import.meta.url);
const S = (await import("../common/seiten.js")).default;
const W = (await import("../common/wahl.js")).default;
const L = (await import("../common/lauf.js")).default;

const Z = (await import("../common/anzeige.js")).default;

const SEITEN = join(dirname(fileURLToPath(import.meta.url)), "../lite/entry/src/main/js/MainAbility/pages");
const lies = (n, e) => readFileSync(join(SEITEN, n, `${n}.${e}`), "utf8");

/** Kuenstliche Uhr fuer setTimeout/setInterval/Date der Seite. */
function zeitgeber() {
  let jetzt = 1e12, nr = 0; const l = new Map();
  const an = (fn, ms, takt) => { l.set(++nr, { fn, t: jetzt + (ms || 0), takt }); return nr; };
  class Datum extends Date { constructor(...a) { super(...(a.length ? a : [jetzt])); } static now() { return jetzt; } }
  return { Date: Datum, setTimeout: (f, ms) => an(f, ms, 0), setInterval: (f, ms) => an(f, ms, ms), clearTimeout: (n) => l.delete(n), clearInterval: (n) => l.delete(n),
    vor(ms) {
      const bis = jetzt + ms;
      for (;;) {
        const e = [...l].filter(([, x]) => x.t <= bis).sort((a, b) => a[1].t - b[1].t || a[0] - b[0])[0];
        if (!e) break;
        jetzt = e[1].t;
        if (e[1].takt) e[1].t += e[1].takt; else l.delete(e[0]);
        e[1].fn();
      }
      jetzt = bis;
    } };
}

function rekorder(mehr = {}) {
  const R = { modus: "bereit", mahnung: 0, protokoll: [], aufrufe: [], auswahl: { start: null, sperre: null, layouts: null, alarm: true, quelle: "foil", foil: () => null },
    konfig: new L.Konfig(null), stand: new L.Stand(), sperre: false, zustandJetzt: "off", meter: () => 0,
    init(we) { this.aufrufe.push(we ? "init+we" : "init"); }, ende() { this.aufrufe.push("ende"); },
    log(t) { this.protokoll.push(t); }, logEinmal(t) { if (!this.protokoll.includes(t)) this.protokoll.push(t); },
    bild() { return { modus: this.modus, ms: 65000, m: 1234, offen: 0, plan: { fertig: 0, gesamt: 0 }, fehler: 0 }; },
    takt: () => false, sperreAn() { return this.sperre; }, konfigLesen() {}, auswahlAnwenden() {},
    seitenKontext() { return { s: this.stand, k: this.konfig, el: 65, pausiert: this.modus === "pause", zustand: this.modus === "pause" ? "p" : this.zustandJetzt }; },
    start() { this.aufrufe.push("start"); this.modus = "laeuft"; }, pause() { this.modus = "pause"; }, weiter() { this.modus = "laeuft"; },
    stopp() { this.modus = "bereit"; this.letzte = { ms: 65000, km: "1.23 km", kmh: "18.0 km/h", laeufe: 3 }; }, verwerfen() { this.modus = "bereit"; } };
  return Object.assign(R, mehr);
}

/** Seite laden, Bindungen und Swiper anschliessen. */
function oeffne(name, R) {
  const uhr = zeitgeber(), erg = { ziel: "", beendet: false, vibr: 0, bilder: [], fokus: 0 };
  const u = { app: { terminate: () => { erg.beendet = true; } }, router: { replace: (x) => { erg.ziel = x.uri; } }, vibrator: { vibrate: () => { erg.vibr++; } },
    device: { getInfo: (o) => o.success({ windowWidth: 466, windowHeight: 466, screenShape: "circle", deviceType: "liteWearable" }) },
    A: { pruefe: () => !!R.autoLos, aus: () => {} }, S, W, Z: { ...Z, recorder: () => R, zustand: () => R.bild() }, M: { malen: (c, b) => erg.bilder.push([c, b]) },
    P2pClient: 1, Message: 1, Builder: 1, ...uhr };
  const quelle = lies(name, "js").replace(/^import .*$/gm, "").replace("export default {", "return {");
  const k = Object.keys(u), seite = new Function(...k, quelle)(...k.map((x) => u[x]));
  const werte = { ...seite.data }; erg.steht = 0;
  const zahl = () => (name === "index" ? 1 + werte.eintraege.length : werte.seiten.length);
  for (const f of Object.keys(werte)) Object.defineProperty(seite, f, { get: () => werte[f], set: (v) => {
    const gleich = werte[f] === v; werte[f] = v;
    if (!gleich && f === "ix") erg.steht = v < zahl() ? v : 0;
  } });
  seite.$t = (x) => x.replace("strings.", "");
  // Leinwand: neues Objekt, sobald `an` aus- und wieder eingeschaltet wurde
  const lw = {};
  seite.$refs = new Proxy({ blaetter: { rotation: (o) => { erg.fokus = o.focus; } } }, { get: (z, r) => z[r] ||
    (() => { const e = werte.seiten?.find((x) => x.r === r); if (!e) return undefined;
      if (!lw[r]) { lw[r] = { nr: 0 }; let an = e.an; Object.defineProperty(e, "an", { get: () => an, set: (v) => { if (v && !an) lw[r].nr++; an = v; } }); }
      return { getContext: () => r + "#" + lw[r].nr }; })() });
  seite.onInit(); seite.onShow();
  return { ...erg, erg, seite, uhr, R, vor: uhr.vor,
    /** Krone/Finger: der Swiper geht n Seiten weiter und meldet, wo er steht. */
    blaettern(n) { erg.steht = Math.max(0, Math.min(zahl() - 1, erg.steht + n)); seite.blatt({ index: erg.steht }); } };
}

test("Krone: Fokus haengt am sichtbaren Swiper, nirgends mehr ein unsichtbarer Picker", () => {
  for (const n of ["index", "aufnahme"]) {
    const hml = lies(n, "hml");
    assert.match(hml, /<swiper class="blaetter" ref="blaetter" vertical="true" loop="false" index="{{ ix }}" onchange="blatt">/);
    assert.doesNotMatch(hml, /picker-view/); assert.doesNotMatch(lies(n, "js"), /newSelected/);
    const s = oeffne(n, rekorder({ seitenTx: {} })); s.vor(200);
    assert.equal(s.erg.fokus, true);
  }
});

test("Startseite: START fuehrt sofort zur Aufnahmeseite, die Aufnahme beginnt dort", () => {
  const R = rekorder(), a = oeffne("index", R); a.vor(2000);
  a.seite.starten(); a.seite.starten();
  assert.equal(a.erg.ziel, "pages/aufnahme/aufnahme"); assert.equal(a.erg.vibr, 1);
  a.seite.onDestroy(); assert.equal(R.aufrufe.at(-1), "init", "GPS/Bildschirm nicht abschalten beim Seitenwechsel");
  const b = oeffne("aufnahme", R); b.vor(100);
  assert.equal(R.modus, "laeuft"); assert.equal(b.erg.steht, 2, "erste Datenseite");
  assert.ok(b.seite.seiten[2].w1, "sofort Werte");
});

test("Startseite: START geht auch, bevor die Einstellungen da sind", () => {
  const a = oeffne("index", rekorder()); a.vor(31); a.seite.starten();
  assert.equal(a.erg.ziel, "pages/aufnahme/aufnahme");
});

test("Startseite: Auto-Start wechselt zur Aufnahme", () => {
  const R = rekorder(), a = oeffne("index", R); a.vor(500); assert.equal(a.erg.ziel, "");
  R.autoLos = true; a.vor(1000); assert.equal(a.erg.ziel, "pages/aufnahme/aufnahme");
});

test("Einstellungen: blaettern, tippen trifft die sichtbare, rechts wischen -> START -> App zu", () => {
  const R = rekorder(), a = oeffne("index", R); a.vor(1500);
  assert.equal(a.seite.eintraege.length, 6);
  a.blaettern(1); a.seite.tippen(); assert.equal(R.auswahl.alarm, false);
  a.blaettern(1); a.seite.tippen(); assert.equal(R.auswahl.quelle, "manual");
  assert.equal(a.erg.steht, 2, "Tippen verschiebt die Seite nicht");
  a.seite.wischen({ direction: "right" }); assert.equal(a.erg.steht, 0); assert.equal(a.erg.beendet, false);
  a.blaettern(1); a.seite.wischen({ direction: "right" }); assert.equal(a.erg.steht, 0, "auch beim zweiten Mal");
  a.seite.wischen({ direction: "right" }); assert.equal(a.erg.beendet, true);
});

test("Aufnahme: Seitenfolge Aktion, STOPP, Daten, STOPP, Aktion; rechts wischen -> STOPP", () => {
  const R = rekorder(), b = oeffne("aufnahme", Object.assign(R, { seitenTx: { stop: "STOP" } })); b.vor(1500);
  const t = b.seite.seiten.map((x) => x.t).join("");
  assert.match(t, /^ask+sa$/, "normale Seiten sind Texte, keine Leinwand");
  assert.equal(b.seite.seiten[2].f1, "f_clock");
  b.seite.wischen({ direction: "right" }); assert.equal(b.erg.steht, 1);
  b.blaettern(1); b.seite.wischen({ direction: "right" }); assert.equal(b.erg.steht, 1, "auch beim zweiten Mal");
});

test("Aufnahme: eigene Layouts auf Leinwaenden, keine sammelt mehr als 20 Bilder", () => {
  const seite = [1, 0, [[1, 500, 400, 6, 0, 0, 3], [8, 0, 500, 2, 0, 0, 1]]];
  const konfig = new L.Konfig({ views: [[1, 2, 3]], layoutsOn: true, pages: [seite, seite], offFoilPages: [seite, [0, 3, 4, 0]] });
  const b = oeffne("aufnahme", rekorder({ seitenTx: {}, konfig })); b.vor(1000);
  assert.match(b.seite.seiten.map((x) => x.t).join(""), /^asdk/);
  b.vor(300000);
  const je = {}; for (const [c] of b.erg.bilder) je[c] = (je[c] || 0) + 1;
  assert.ok(b.erg.bilder.length > 250); assert.ok(Math.max(...Object.values(je)) <= 20, JSON.stringify(je));
});

test("STOPP: nur langes Druecken oder zweimal tippen; ein Wisch ueber den Knopf darf nie etwas ausloesen", () => {
  // touchstart/touchend kommen in der Lite-Engine nur beim Ziehen: bis 1.0.11 beendete ein Wisch ueber STOPP die Aufnahme
  assert.doesNotMatch(lies("aufnahme", "hml"), /ontouch/);
  const b = oeffne("aufnahme", rekorder({ seitenTx: {} })); b.vor(1500); b.seite.gehe(1);
  b.seite.stoppLang(); assert.equal(b.R.modus, "bereit"); assert.equal(b.erg.ziel, "pages/index/index");
  const a = oeffne("index", b.R); assert.equal(a.seite.fertigDa, true); assert.equal(a.seite.fStrecke, "1.23 km");
  a.vor(500); a.seite.wischen({ direction: "right" }); assert.equal(a.seite.fertigDa, false); assert.equal(a.erg.beendet, false);
});

test("STOPP: zweimal tippen; Profil „press\": einmal; nur longpress vom System reicht auch", () => {
  const neu = (m) => { const b = oeffne("aufnahme", rekorder({ seitenTx: { stop: "STOP" }, ...m })); b.vor(1500); return b; };
  let b = neu(); b.seite.stoppTipp(); assert.equal(b.R.modus, "laeuft"); assert.equal(b.seite.tStopp, "STOP?"); b.vor(500); b.seite.stoppTipp(); assert.equal(b.R.modus, "bereit");
  b = neu(); b.R.konfig.stopMode = "press"; b.vor(1000); b.seite.stoppTipp(); assert.equal(b.R.modus, "bereit");
  b = neu(); b.seite.stoppLang(); assert.equal(b.R.modus, "bereit");
});

test("Pause -> erste Datenseite, Fortsetzen lang druecken; Verwerfen zweimal tippen, ohne Zusammenfassung", () => {
  const b = oeffne("aufnahme", rekorder({ seitenTx: {} })); b.vor(1500); b.seite.gehe(0);
  b.seite.pauseLang(); assert.equal(b.R.modus, "pause"); assert.equal(b.erg.steht, 2);
  b.vor(1000); b.seite.gehe(0); b.seite.pauseLang(); assert.equal(b.R.modus, "laeuft");
  b.vor(1000); b.seite.verwerfenTipp(); assert.equal(b.R.modus, "laeuft"); b.seite.verwerfenTipp(); assert.equal(b.R.modus, "bereit");
  assert.equal(b.R.zeigeFertig, false);
});

test("Touch-Sperre: beim Start gesperrt, Hinweis 3 s, lang druecken entsperrt, nach 10 s wieder zu; Krone blaettert weiter", () => {
  const b = oeffne("aufnahme", rekorder({ seitenTx: {}, sperre: true })); b.vor(500);
  assert.equal(b.seite.gesperrt, true);
  b.seite.wischen({ direction: "right" }); assert.equal(b.erg.steht, 2);
  b.seite.hinweis(); assert.equal(b.seite.hinweisDa, true); b.vor(3100); assert.equal(b.seite.hinweisDa, false);
  b.blaettern(-1); assert.equal(b.erg.steht, 1);
  b.seite.entsperren(); assert.equal(b.seite.gesperrt, false); b.vor(12000); assert.equal(b.seite.gesperrt, true);
});

test("Start scheitert: zurueck zur Startseite mit Meldung, nie eine schwarze Seite", () => {
  const R = rekorder({ seitenTx: {}, start() { throw new Error("kaputt"); } }), b = oeffne("aufnahme", R); b.vor(100);
  assert.equal(b.erg.ziel, "pages/index/index");
  const a = oeffne("index", R); a.vor(100); assert.match(a.seite.info, /kaputt/);
});

test("wahl.js (Startseite) schaltet wie lauf.js (Suunto, ArkTS-Vergleich)", () => {
  for (const v of [null, true, false]) assert.equal(W.dreistufig(v), L.dreistufig(v));
  const k = new L.Konfig({ foils: [{ id: 3, label: "a" }, { id: 7, label: "b" }] });
  for (const id of [null, 3, 7, 99]) {
    const a = new L.Auswahl(null), b = { foilId: id }; a.foilId = id;
    a.naechstesFoil(k); W.naechstesFoil(b, k); assert.equal(b.foilId, a.foilId);
  }
});
