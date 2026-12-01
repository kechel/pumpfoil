// Ersatz-Server der Watch 5 (arkts/…/Ersatz.ets, docs/ERSATZ-SERVER.md): der reine Teil — `fb` aus der
// Konfiguration lesen und merken, was als Fehlschlag zaehlt, 10-min-Serie, Adresse und Kopfzeilen beim Ersatz
// (NIE das Geraete-Token). Wie arkts-kern.test.mjs: tsc aus web/node_modules uebersetzt die .ets.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, copyFileSync, renameSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const hier = dirname(fileURLToPath(import.meta.url));
const TSC = join(hier, "../../web/node_modules/.bin/tsc");
const QUELLE = join(hier, "../arkts/entry/src/main/ets/common/Ersatz.ets");
const ohneTsc = !existsSync(TSC) && "tsc fehlt (cd web && npm ci)";

async function ersatz() {
  const dir = mkdtempSync(join(tmpdir(), "pf-ersatz-"));
  copyFileSync(QUELLE, join(dir, "Ersatz.ts"));
  execFileSync(TSC, ["--strict", "--target", "ES2020", "--module", "ES2020", "--outDir", dir, join(dir, "Ersatz.ts")]);
  renameSync(join(dir, "Ersatz.js"), join(dir, "Ersatz.mjs"));
  return import(pathToFileURL(join(dir, "Ersatz.mjs")).href);
}

const FB = { u: ["https://e1.test/api/x", "https://e2.test/api/y", "https://e3.test/z", "https://e4.test/w"],
  c: ["https://e1.test/api/health", "https://e2.test/api/health"], k: "X-Knoten", v: "geheim" };

test("Ersatz.ets: fb aus der Konfiguration, hoechstens 3, ohne fb = null", { skip: ohneTsc }, async () => {
  const E = await ersatz();
  const fb = E.fbAusKonfig(JSON.stringify({ views: [[1, 2]], fb: FB }));
  assert.deepEqual(fb.u, FB.u.slice(0, 3));
  assert.deepEqual(fb.c, ["https://e1.test/api/health", "https://e2.test/api/health", ""]);
  assert.equal(fb.k, "X-Knoten");
  assert.equal(fb.v, "geheim");
  assert.equal(E.fbAusKonfig(JSON.stringify({ views: [] })), null);
  assert.equal(E.fbAusKonfig(JSON.stringify({ fb: null })), null);
  assert.equal(E.fbAusKonfig(JSON.stringify({ fb: { u: [] } })), null);
  assert.equal(E.fbAusKonfig(JSON.stringify({ fb: { u: "x" } })), null);
  assert.equal(E.fbAusKonfig("kaputt"), null);
  assert.equal(E.fbAusKonfig("null"), null);
});

test("Ersatz.ets: ersatz.json hin und zurueck, kaputt = nichts gemerkt", { skip: ohneTsc }, async () => {
  const E = await ersatz();
  const fb = E.fbAusKonfig(JSON.stringify({ fb: FB }));
  const d = E.dateiLesen(JSON.stringify({ fb, seit: 1234 }));
  assert.deepEqual(d, { fb, seit: 1234 });
  assert.deepEqual(E.dateiLesen(null), { fb: null, seit: 0 });
  assert.deepEqual(E.dateiLesen("{kaputt"), { fb: null, seit: 0 });
  assert.deepEqual(E.dateiLesen("null"), { fb: null, seit: 0 });
  assert.deepEqual(E.dateiLesen(JSON.stringify({ fb: null, seit: 99 })), { fb: null, seit: 99 });
});

test("Ersatz.ets: Netz/5xx zaehlen, 4xx nicht; Serie erst ab 10 min", { skip: ohneTsc }, async () => {
  const E = await ersatz();
  assert.equal(E.zaehlt(0), true);
  assert.equal(E.zaehlt(500), true);
  assert.equal(E.zaehlt(503), true);
  assert.equal(E.zaehlt(401), false);
  assert.equal(E.zaehlt(404), false);
  assert.equal(E.zaehlt(207), false);   // „nicht alles quittiert": der Server lebt
  assert.equal(E.zaehlt(200), false);
  const t = 1_000_000_000;
  assert.equal(E.serieLangGenug(0, t), false);
  assert.equal(E.serieLangGenug(t - 2 * 60000, t), false);
  assert.equal(E.serieLangGenug(t - 10 * 60000, t), true);
  assert.equal(E.MIN_SERIE_MS, 600000);
  assert.equal(E.NOCHMAL_MS, 30000);
  assert.equal(E.AKTIV_MS, 600000);
});

test("Ersatz.ets: nur Ingest, Adresse ohne /api/ingest, Kopfzeile k: v, nie Geraete-Token", { skip: ohneTsc }, async () => {
  const E = await ersatz();
  assert.equal(E.ausweichbar("/api/ingest/session"), true);
  assert.equal(E.ausweichbar("/api/ingest/session/abc/chunks"), true);
  assert.equal(E.ausweichbar("/api/ingest/session/abc/analyze"), false);
  assert.equal(E.ausweichbar("/api/devices/config?fb=1"), false);
  assert.equal(E.ausweichbar("/api/devices/position"), false);
  assert.equal(E.ersatzUrl("https://e1.test/api/x", "/api/ingest/session/abc/complete"), "https://e1.test/api/x/session/abc/complete");
  assert.equal(E.ersatzUrl("https://e1.test/api/x", "/api/ingest/session"), "https://e1.test/api/x/session");
  const fb = E.fbAusKonfig(JSON.stringify({ fb: FB }));
  assert.deepEqual(E.ersatzKopf(fb), { "Content-Type": "application/json", "X-Knoten": "geheim" });
  const boese = E.fbAusKonfig(JSON.stringify({ fb: { u: ["https://e.test"], k: "X-Device-Token", v: "x" } }));
  assert.deepEqual(E.ersatzKopf(boese), { "Content-Type": "application/json" });
  assert.equal(E.pruefUrl(fb, 0), "https://e1.test/api/health");
  assert.equal(E.pruefUrl(fb, 2), "");
});
