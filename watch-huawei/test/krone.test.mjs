// Krone der Lite-Seiten gegen einen nachgebauten picker-view. Regeln aus dem Quelltext (ace_engine_lite
// picker_view_component.cpp, observer.js; arkui_ui_lite ui_picker.cpp):
//  - `selected` wird verworfen, solange die Liste leer ist (RefreshSelected: maxCount_ <= index)
//  - eine neue Liste behaelt die gemerkte Stelle (anfangs 0), `selected` wird dabei nicht neu gelesen
//  - gleiche Werte melden die Bindungen nicht weiter; Setzen per `selected` loest kein change aus
//  - die Liste laeuft im Kreis
// 1.0.10/1.0.11 fielen hier durch: der Picker stand auf 0, gerechnet wurde ab 10 -> erste Raste verkehrt herum.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const SEITEN = join(dirname(fileURLToPath(import.meta.url)), "../lite/entry/src/main/js/MainAbility/pages");

/** Seite ohne ihre Importe laden; die Systemmodule kommen als Attrappen herein. */
function lade(name, umgebung) {
  const quelle = readFileSync(join(SEITEN, name, name + ".js"), "utf8")
    .replace(/^import .*$/gm, "").replace("export default {", "return {");
  const n = Object.keys(umgebung);
  return new Function(...n, quelle)(...n.map((k) => umgebung[k]));
}

/** Seite + Picker; drehen(r) = r Rasten, liefert nichts, die Seite reagiert ueber krone(). */
function baue(name, umgebung) {
  const seite = lade(name, umgebung);
  const p = { liste: [], stelle: 0 };
  const waehle = (i) => { if (i < p.liste.length) p.stelle = i; };
  const werte = { ...seite.data };
  p.liste = werte.kroneWerte; waehle(werte.kroneStand);
  for (const k of Object.keys(werte)) Object.defineProperty(seite, k, {
    get: () => werte[k],
    set: (v) => {
      const gleich = werte[k] === v;
      werte[k] = v;
      if (gleich) return;
      if (k === "kroneWerte") p.liste = v;
      if (k === "kroneStand") waehle(v);
    },
  });
  seite.$t = (x) => x; seite.$refs = {};
  return { seite, p, drehen(r) {
    p.stelle = (((p.stelle + r) % p.liste.length) + p.liste.length) % p.liste.length;
    seite.krone({ newSelected: p.stelle });
  } };
}

/** setTimeout der Seite: sofort nur, was fuer den Aufbau noetig ist (30 ms). */
const uhr = (fn, ms) => { if (ms <= 30) fn(); return 1; };
const ohne = () => {};

function start() {
  const R = { modus: "bereit", mahnung: 0, init: ohne, konfig: {} };
  let ziel = "";
  const u = { app: { terminate: ohne }, router: { replace: (x) => { ziel = x.uri; } }, vibrator: { vibrate: ohne },
    device: { getInfo: ohne }, S: {}, P2pClient: 0, Message: 0, Builder: 0, getApp: () => ({ data: { R } }),
    setTimeout: uhr, setInterval: () => 1, clearTimeout: ohne, clearInterval: ohne };
  const b = baue("index", u);
  b.seite.zeigen = ohne; b.seite.zeigenBald = ohne;
  b.seite.onInit();
  return { ...b, R, ziel: () => ziel };
}

function einstellungen() {
  let ziel = "";
  const u = { router: { replace: (x) => { ziel = x.uri; } }, file: { readText: ohne }, P2pClient: 0, Message: 0, Builder: 0,
    getApp: () => ({ data: { R: null } }), setTimeout: uhr, setInterval: () => 1, clearTimeout: ohne, clearInterval: ohne };
  const b = baue("auswahl", u);
  b.seite.onInit();
  b.seite.eintraege = [1, 2, 3, 4, 5, 6].map((i) => ({ b: "" + i, z: "", n: "", a: "" }));
  return { ...b, ziel: () => ziel };
}

test("Krone: der Picker steht nach dem Aufbau dort, wo die Seite rechnet", () => {
  for (const b of [start(), einstellungen()]) { assert.equal(b.p.stelle, 10); assert.equal(b.seite.kAlt, 10); }
});

test("Krone auf der Startseite: schon die erste Raste stimmt, die Gegenrichtung tut nichts", () => {
  const a = start(); a.drehen(-1); assert.equal(a.ziel(), "pages/auswahl/auswahl");
  const b = start(); b.drehen(1); assert.equal(b.ziel(), "");
});

test("Krone in der Aufnahme: jede Raste eine Seite, auch ueber das Zuruecksetzen an die Mitte hinweg", () => {
  for (const r of [1, -1]) {
    const b = start(); b.R.modus = "aufnahme"; b.seite.seite = 50;
    for (let i = 1; i <= 25; i++) { b.drehen(r); assert.equal(b.seite.seite, 50 - r * i, `Raste ${i}, Richtung ${r}`); }
  }
});

test("Krone in den Einstellungen: vor, zurueck und von der ersten Einstellung zur Startseite", () => {
  const b = einstellungen();
  b.drehen(-1); assert.equal(b.seite.seite, 2);
  b.drehen(-1); assert.equal(b.seite.seite, 3);
  b.drehen(1); assert.equal(b.seite.seite, 2);
  b.drehen(1); assert.equal(b.ziel(), "");
  b.drehen(1); assert.equal(b.ziel(), "pages/index/index");
});
