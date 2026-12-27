// Tanzen in der Pumpfoil-App (27.12.2026): Tanz.mc ist eine woertliche Kopie der Tanz-App, die Anbindung steht in Sensoren.mc.
//   node --test watch/test/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const hier = path.dirname(fileURLToPath(import.meta.url));
const lies = (...p) => readFileSync(path.join(hier, ...p), 'utf-8');
const sen = lies('..', 'source', 'Sensoren.mc'), rec = lies('..', 'source', 'SessionRecorder.mc');

test('Tanz.mc ist ab „module Tanz" gleich der Tanz-App', () => {
  const rumpf = (s) => s.slice(s.indexOf('module Tanz {'));
  assert.equal(rumpf(lies('..', 'source', 'Tanz.mc')), rumpf(lies('..', '..', 'watch-dance', 'source', 'Tanz.mc')),
    'erst watch-dance/source/Tanz.mc aendern, dann den Rumpf hierher kopieren');
  assert.match(lies('..', 'source', 'Tanz.mc'), /\(:layouts\)\nmodule Tanz \{/);
});

test('Tanz nur bei der Sportart dance', () => {
  assert.match(sen, /if \(!Sensoren\.ohneGps\(\) \|\| Sport\.id == null \|\| !\(Sport\.id as Lang\.String\)\.equals\("dance"\)\) \{ return; \}/);
});

test('Selbstueberwachung: Stufen und Bericht', () => {
  assert.match(sen, /if \(_stufe < 2\) \{ o\[:gyroscope\]/);
  assert.match(sen, /if \(_stufe == 1\) \{ o\[:synchronous\] = true; \}/);
  assert.match(sen, /if \(System\.getTimer\(\) - _seit < 4000\) \{ return; \}/);
  assert.match(sen, /b2\["messweg"\] = \{ "sensor" => v \};/);
  assert.match(lies('..', 'source', 'FitFelder.mc'), /Sensoren\.wache\(\);/);
  assert.match(rec, /Sensoren\.fehler\(e\);/);
});

test('beim Stopp: erst Sensor ab, dann Tanz-Abschnitt schliessen, dann Zustand speichern', () => {
  const s = rec.slice(rec.indexOf('(:full) function stop() {'));
  const a = s.indexOf('unregisterSensorDataListener'), b = s.indexOf('Sensoren.stopp('), c = s.indexOf('_saveState(true)'), d = s.indexOf('Sensoren.beiStop()');
  assert.ok(a > 0 && a < b && b < c && c < d);
});
