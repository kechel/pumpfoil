// Anfang und Ende eines Laufs wie am Server (27.12.2026, LaufRand.mc). Monkey C laeuft nicht in Node: der Test stellt das Modul nach
// und prueft, dass die tragenden Zeilen im Quelltext stehen. Messung an echten Aufnahmen: scripts/uhr-laeufe-messen.py.
//   node --test watch/test/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const hier = path.dirname(fileURLToPath(import.meta.url));
const lies = (f) => readFileSync(path.join(hier, '..', 'source', f), 'utf-8');
const lr = lies('LaufRand.mc'), rec = lies('SessionRecorder.mc'), sen = lies('Sensoren.mc'), sp = lies('Sport.mc');

test('tragende Zeilen stehen im Quelltext', () => {
  assert.match(lr, /const N = 16;/);
  assert.match(lr, /const LOS_MPS = 0\.972;/);
  assert.match(lr, /const MAX_S = 10;/);
  assert.match(lr, /while \(r > unten && i - r < MAX_S && _v\[\(r - 1\) % N\] >= LOS_MPS && _t\[\(r - 1\) % N\] > _ende\) \{ r--; \}/);
  assert.match(lr, /if \(r > unten && _v\[\(r - 1\) % N\] < LOS_MPS && _t\[\(r - 1\) % N\] > _ende\) \{ i = r - 1; \}/);
  assert.match(rec, /LaufRand\.tick\(tMs, dist, v3\);/);
  assert.match(rec, /var an = LaufRand\.anfang\(tMs - RUN_ENTER_DWELL \* 1000, dist\);/);
  assert.match(lr, /if \(!trennen && _n >= 4\) \{ eT = _t\[\(_n - 4\) % N\]; eD = _d\[\(_n - 4\) % N\]; \}/);
  // Mindestmasse an der Kernzeit, sonst werden Fehlversuche zu Laeufen
  assert.match(lr, /return \[eT, eD, t - _kT, d - _kD, hr\];/);
  assert.match(rec, /if \(!_runIstFortsetzung && \(en\[2\] < MIN_RUN_MS \|\| !schnellGenug\)\)/);
});

function laufRand() {
  const N = 16, T = [], D = [], V = [];
  let n = 0, ende = -1, kT = 0, kD = 0;
  return {
    tick(t, d, v) { const i = n % N; T[i] = t; D[i] = d; V[i] = v; n++; },
    anfang(t, d) {
      kT = t; kD = d;
      if (n < 4) return [t, d];
      let i = n - 4, r = i;
      const unten = n > N ? n - N : 0, k = (x) => (x - 1) % N;
      while (r > unten && i - r < 10 && V[k(r)] >= 0.972 && T[k(r)] > ende) r--;
      if (r > unten && V[k(r)] < 0.972 && T[k(r)] > ende) i = r - 1;
      return [T[i % N], D[i % N]];
    },
    abschluss(t, d) {   // ohne GPS-Luecke (die prueft laufluecke.test.mjs)
      const e = n < 4 ? [t, d] : [T[(n - 4) % N], D[(n - 4) % N]];
      ende = t;
      return [...e, t - kT, d - kD, null];
    },
  };
}
// Tempo je Sekunde einspielen; liefert Zeit/Strecke mit.
function fahre(L, tempi, t0 = 0, d0 = 0) {
  let t = t0, d = d0;
  for (const v of tempi) { t += 1000; d += v; L.tick(t, d, v); }
  return [t, d];
}

test('Start vom Steg: Anfang beim Losfahren, Strecke von dort', () => {
  const L = laufRand();
  const [t, d] = fahre(L, [0, 0, 0, 0, 0, 1.5, 2.2, 3, 4, 4, 4]);   // 4. schnelle Sekunde = t 11
  const [st, sd] = L.anfang(t - 4000, d);
  assert.equal(st, 5000);                                // letzte Sekunde im Stand
  assert.equal(d - sd, d);                               // alles seit dem Losfahren zaehlt mit
});

test('Start aus der Fahrt (kein Stillstand davor): erste schnelle Sekunde', () => {
  const L = laufRand();
  const [t, d] = fahre(L, [...Array(20).fill(2), 3, 3, 3, 3]);
  const [st] = L.anfang(t - 4000, d);
  assert.equal(st, 21000);
});

test('nie vor das Ende des vorigen Laufs', () => {
  const L = laufRand();
  let [t, d] = fahre(L, [0, 0, 3, 3, 3, 3, 3, 3]);
  L.anfang(t - 4000, d);
  [t, d] = fahre(L, [1.2, 1.2, 1.2], t, d);
  L.abschluss(t - 3000, d);
  [t, d] = fahre(L, [3, 3, 3, 3], t, d);
  const [st] = L.anfang(t - 4000, d);
  assert.equal(st, 12000);
});

test('Ende: Strecke ohne die langsamen Sekunden', () => {
  const L = laufRand();
  const [t, d] = fahre(L, [0, 4, 4, 4, 4, 4, 1, 1, 1]);
  assert.deepEqual(L.abschluss(t - 3000, d).slice(0, 2), [6000, 20]);
});

test('mehr als 16 Sekunden: der Ring liefert die richtigen Plaetze', () => {
  const L = laufRand();
  const [t, d] = fahre(L, [...Array(50).fill(0), 2, 3, 3, 3, 3]);
  const [st, sd] = L.anfang(t - 4000, d);
  assert.equal(st, 50000);
  assert.equal(sd, 0);
});

test('Sensoren je Sportart: Vertrag mit dem Server', () => {
  assert.match(sp, /p\["sp"\] = "2";/);
  assert.match(sp, /if \(e\["gps"\] instanceof Lang\.Number\)/);
  assert.match(sen, /"kind" => "hr"/);
  assert.match(sen, /"kind" => "gyro"/);
  assert.match(sen, /m\["ohne_gps"\] = true;/);
  // Waehrend der Aufnahme gilt die Wahl vom Start
  assert.match(sen, /return \(_fest != null\) \? _fest\[0\] : Sport\.angabe\("gps"\) == 0;/);
  // LITE bekommt weder Modul noch Klasse
  assert.match(sen, /\(:nolayouts, :full\)\nmodule Sensoren/);
  assert.match(sen, /\(:nolayouts, :full\)\nclass SensorJob extends SessionSyncJob/);
});

test('Garmin-Datenfelder leben bis nach dem Speichern', () => {
  const f = lies('FitFelder.mc');
  const abschluss = f.slice(f.indexOf('function abschluss('), f.indexOf('function weg()'));
  assert.doesNotMatch(abschluss, /\bweg\(\);/);
  const stop = rec.slice(rec.indexOf('(:full) function stop() {'), rec.indexOf('(:full) function discard()'));
  const a = stop.indexOf('FitFelder.abschluss('), b = stop.indexOf('_fitSession.save()'), c = stop.indexOf('FitFelder.weg()');
  assert.ok(a > 0 && a < b && b < c);
});

test('Vorlauf-Ring: Pakete gleich freigeben, kleine Bloecke auf 128-KB-Uhren, richtige Endzeit', () => {
  assert.equal(rec.match(/ar\[k\] = null;/g).length, 2);
  assert.equal(rec.match(/_accelTgt == 750 && _accelCount >= 375/g).length, 2);
  assert.equal(rec.match(/if \(_gZ\[10\]\.hasKey\(ci\)\) \{ _gZ\[10\]\[ci\] = bis; \}/g).length, 2);
  // LaufRand nur im VOLL-Build, ENG rechnet wie 1.0.106
  assert.match(lr, /\(:layouts\)\nmodule LaufRand/);
  assert.match(lr, /\(:nolayouts, :full\)\nmodule LaufRand/);
});
