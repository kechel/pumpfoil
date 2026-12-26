// Prueft public/kopie-sw.js (lesende Kopie, docs/ERSATZ-SERVER.md) in einer nachgebauten Service-Worker-Umgebung:
// Umschalten nach zwei Fehlschlaegen >= 10 s, Weiterleiten an die Kopie, lokale 503 fuer Schreibendes, Rueckkehr,
// Kaltstart — und vor allem, dass ausserhalb des Kopie-Modus NICHTS angefasst wird (Workbox wie bisher).
//   node scripts/test-kopie-sw.mjs
import { readFileSync } from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const QUELLE = readFileSync(new URL("../public/kopie-sw.js", import.meta.url), "utf8");
const HAUPT = "https://pumpfoil.example";
const KOPIE = "https://kopie.example/lesen";
const PROBE = HAUPT + "/api/health?db=1";

function umgebung(speicher = new Map()) {
  const zeit = { t: 1_000_000 };
  const lauscher = { fetch: [], message: [] };
  const nachrichten = [];
  const abrufe = [];
  let netz = async () => { throw new TypeError("kein Netz"); };
  const caches = {
    open: async (name) => ({
      match: async (k) => (speicher.has(`${name}|${k}`) ? new Response(speicher.get(`${name}|${k}`)) : undefined),
      put: async (k, r) => { speicher.set(`${name}|${k}`, await r.text()); },
    }),
    match: async () => undefined,
  };
  const ctx = {
    Date: { now: () => zeit.t },
    URL, Headers, Request, Response, AbortController, setTimeout, clearTimeout, JSON, Promise, Array, TypeError,
    location: new URL(HAUPT + "/sw.js"),
    caches,
    clients: { matchAll: async () => [{ postMessage: (n) => nachrichten.push({ ...n }) }] },
    fetch: (url, init) => { abrufe.push({ url: String(url instanceof Request ? url.url : url), init }); return netz(url, init); },
    addEventListener: (typ, f) => { (lauscher[typ] ||= []).push(f); },
  };
  ctx.self = ctx;
  vm.createContext(ctx);
  vm.runInContext(QUELLE, ctx);
  return {
    zeit, nachrichten, abrufe, speicher,
    netz: (f) => { netz = f; },
    async ruhe() { for (let i = 0; i < 20; i++) await new Promise((ok) => setImmediate(ok)); },
    abruf(pfad, init = {}, extra = {}) {
      const request = extra.request || new Request(pfad.startsWith("http") ? pfad : HAUPT + pfad, init);
      const ev = { request, antwort: null, gestoppt: false, warten: [],
        respondWith(p) { this.antwort = p; }, stopImmediatePropagation() { this.gestoppt = true; },
        waitUntil(p) { this.warten.push(p); } };
      lauscher.fetch.forEach((f) => { if (!ev.gestoppt) f(ev); });
      return ev;
    },
    async melde(d) {
      const ev = { data: d, source: { postMessage: (n) => nachrichten.push({ ...n, antwort: true }) }, warten: [],
        waitUntil(p) { this.warten.push(p); } };
      lauscher.message.forEach((f) => f(ev));
      await Promise.all(ev.warten);
      await this.ruhe();
    },
  };
}

const zustandIm = (u) => JSON.parse(u.speicher.get("pumpfoil-kopie|/__kopie/zustand") || "{}");
let n = 0;
const test = async (name, f) => { await f(); n++; console.log("ok  " + name); };

await test("Normalfall ohne Liste: nichts wird angefasst", async () => {
  const u = umgebung();
  assert.equal(u.abruf("/api/sessions").antwort, null);        // vor dem Laden des Zustands
  await u.ruhe();
  for (const p of ["/api/sessions", "/media/a.jpg", "/index.html", "/api/community/sessions/1/like"]) {
    const ev = u.abruf(p, p.endsWith("like") ? { method: "POST" } : {});
    assert.equal(ev.antwort, null, p);
    assert.equal(ev.gestoppt, false, p);
  }
  await u.melde({ typ: "kopie-fehler" });
  u.zeit.t += 20_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.equal(u.abrufe.length, 0, "ohne Liste keine Pruefung");
  await u.melde({ typ: "SKIP_WAITING" });                        // fremde Nachrichten: unberuehrt
});

await test("Liste merken (nur https, hoechstens 3, ohne Schraegstrich)", async () => {
  const u = umgebung();
  await u.melde({ typ: "kopie-liste", liste: [KOPIE + "/", "http://unsicher.example", "https://b.example", "https://c.example", "https://d.example"] });
  assert.deepEqual(zustandIm(u).liste, [KOPIE, "https://b.example", "https://c.example"]);
  await u.melde({ typ: "kopie-status" });
  assert.deepEqual(u.nachrichten.at(-1), { typ: "kopie-zustand", kopie: false, stand: "", liste: 3, antwort: true });
});

async function umgeschaltet() {
  const u = umgebung();
  await u.melde({ typ: "kopie-liste", liste: [KOPIE] });
  u.netz(async (url) => (String(url) === KOPIE + "/api/health" ? new Response("{}", { status: 200 }) : Promise.reject(new TypeError("weg"))));
  await u.melde({ typ: "kopie-fehler" });
  u.zeit.t += 10_000;
  await u.melde({ typ: "kopie-fehler" });
  return u;
}

await test("Umschalten: zwei Fehlschlaege >= 10 s und Kopie antwortet", async () => {
  const u = umgebung();
  await u.melde({ typ: "kopie-liste", liste: [KOPIE] });
  u.netz(async (url) => (String(url).startsWith(KOPIE) ? new Response("{}", { status: 200 }) : Promise.reject(new TypeError("weg"))));
  await u.melde({ typ: "kopie-fehler" });
  u.zeit.t += 9_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.equal(u.abrufe.length, 0, "unter 10 s: keine Pruefung");
  await u.melde({ typ: "kopie-ok" });                             // Hauptserver antwortete dazwischen
  u.zeit.t += 2_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.equal(u.abrufe.length, 0, "nach Erfolg zaehlt der alte Fehlschlag nicht");
  u.zeit.t += 10_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.deepEqual(u.abrufe.map((a) => a.url), [PROBE, KOPIE + "/api/health"]);
  assert.equal(zustandIm(u).aktiv, KOPIE);
  assert.deepEqual(u.nachrichten.at(-1), { typ: "kopie-zustand", kopie: true, stand: "", liste: 1 });
});

await test("Kopie antwortet auch nicht (Netz weg): nicht umschalten", async () => {
  const u = umgebung();
  await u.melde({ typ: "kopie-liste", liste: [KOPIE] });
  u.netz(async () => new Response("", { status: 502 }));
  await u.melde({ typ: "kopie-fehler" });
  u.zeit.t += 15_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.deepEqual(u.abrufe.map((a) => a.url), [PROBE, KOPIE + "/api/health"]);
  assert.equal(zustandIm(u).aktiv, "");
  await u.melde({ typ: "kopie-fehler" });
  assert.equal(u.abrufe.length, 2, "Suche gedrosselt");
});

await test("Hauptserver antwortet auf die Gegenprobe (eingefrorene Anfragen nach einer Pause): nicht umschalten", async () => {
  const u = umgebung();
  await u.melde({ typ: "kopie-liste", liste: [KOPIE] });
  u.netz(async () => new Response("{}", { status: 200 }));
  await u.melde({ typ: "kopie-fehler" });
  u.zeit.t += 240_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.deepEqual(u.abrufe.map((a) => a.url), [PROBE], "Kopie gar nicht erst gefragt");
  assert.equal(zustandIm(u).aktiv, "");
  assert.equal(zustandIm(u).ersterFehler, 0, "Serie beendet");
  assert.ok(!u.nachrichten.some((m) => m.kopie), "keine Leiste");
  assert.equal(u.abruf("/api/sessions").antwort, null, "weiter Workbox");
});

await test("Datenbank des Hauptservers weg (Gegenprobe 503): umschalten", async () => {
  const u = umgebung();
  await u.melde({ typ: "kopie-liste", liste: [KOPIE] });
  u.netz(async (url) => new Response("{}", { status: String(url).startsWith(KOPIE) ? 200 : 503 }));
  await u.melde({ typ: "kopie-fehler" });
  u.zeit.t += 10_000;
  await u.melde({ typ: "kopie-fehler" });
  assert.equal(zustandIm(u).aktiv, KOPIE);
  u.zeit.t += 60_000;
  await u.melde({ typ: "kopie-pruefen" });
  assert.equal(zustandIm(u).aktiv, KOPIE, "bleibt, solange die Datenbank fehlt");
});

await test("Spaete Antwort der Kopie nach dem Zurueckschalten: ohne X-Nur-Lesen, haengende Leiste wird geloest", async () => {
  const u = await umgeschaltet();
  let fertig;
  u.netz((url) => (String(url).startsWith(KOPIE) ? new Promise((ok) => { fertig = ok; }) : Promise.resolve(new Response("{}", { status: 200 }))));
  const ev = u.abruf("/api/sessions");
  await u.ruhe();
  u.zeit.t += 60_000;
  await u.melde({ typ: "kopie-pruefen" });
  assert.equal(zustandIm(u).aktiv, "");
  fertig(new Response("[]", { status: 200, headers: { "X-Nur-Lesen": "2026-12-01T10:00:00+00:00" } }));
  const res = await ev.antwort;
  assert.equal(res.status, 200);
  assert.equal(res.headers.get("X-Nur-Lesen"), null);
  u.nachrichten.length = 0;
  await u.melde({ typ: "kopie-pruefen" });
  assert.equal(u.nachrichten.at(-1)?.kopie, false, "Seite erfaehrt, dass es vorbei ist");
});

await test("Kopie-Modus: Lesen geht an die Kopie, mit Anmeldung und Stand", async () => {
  const u = await umgeschaltet();
  u.abrufe.length = 0;
  u.netz(async () => new Response('{"a":1}', { status: 200, headers: { "X-Nur-Lesen": "2026-12-01T10:00:00+00:00", "Content-Type": "application/json" } }));
  const ev = u.abruf("/api/sessions?limit=5", { headers: { Authorization: "Bearer abc", "X-Foil-Kopie": "1" } });
  assert.ok(ev.antwort && ev.gestoppt, "antwortet selbst und haelt Workbox an");
  const res = await ev.antwort;
  await Promise.all(ev.warten); await u.ruhe();
  assert.equal(u.abrufe[0].url, KOPIE + "/api/sessions?limit=5");
  assert.equal(u.abrufe[0].init.mode, "cors");
  assert.equal(u.abrufe[0].init.headers.get("authorization"), "Bearer abc");
  assert.equal(u.abrufe[0].init.headers.get("x-foil-kopie"), null);
  assert.equal(res.status, 200);
  assert.deepEqual(await res.json(), { a: 1 });
  assert.equal(res.headers.get("X-Nur-Lesen"), "2026-12-01T10:00:00+00:00");
  assert.equal(zustandIm(u).stand, "2026-12-01T10:00:00+00:00");
  assert.equal(u.nachrichten.at(-1).stand, "2026-12-01T10:00:00+00:00");
  const bild = u.abruf("/media/thumbs/1.jpg");
  await bild.antwort;
  assert.equal(u.abrufe.at(-1).url, KOPIE + "/media/thumbs/1.jpg");
});

await test("Kopie-Modus: Schreibendes lokal 503, Anmelden mit Passwort geht durch", async () => {
  const u = await umgeschaltet();
  u.abrufe.length = 0;
  for (const m of ["POST", "PUT", "PATCH", "DELETE"]) {
    const ev = u.abruf("/api/community/sessions/1/like", { method: m });
    const res = await ev.antwort;
    assert.equal(res.status, 503);
    assert.deepEqual(await res.json(), { nur_lesen: true });
  }
  assert.equal(u.abrufe.length, 0);
  u.netz(async () => new Response('{"access_token":"t"}', { status: 200 }));
  const ev = u.abruf("/api/auth/login", { method: "POST", body: '{"email":"x"}', headers: { "Content-Type": "application/json" } });
  const res = await ev.antwort;
  assert.equal(res.status, 200);
  assert.equal(u.abrufe[0].url, KOPIE + "/api/auth/login");
  assert.equal(new TextDecoder().decode(u.abrufe[0].init.body), '{"email":"x"}');
});

await test("Kopie-Modus: Navigation, fremde Herkunft und App-Huelle bleiben bei Workbox", async () => {
  const u = await umgeschaltet();
  const nav = u.abruf("", {}, { request: { mode: "navigate", url: HAUPT + "/api/x", headers: new Headers(), method: "GET" } });
  assert.equal(nav.antwort, null);
  assert.equal(u.abruf("https://tiles.example/api/1.png").antwort, null);
  assert.equal(u.abruf("/assets/index.js").antwort, null);
});

await test("Zurueck: Hauptserver antwortet auf /api/health -> sofort zurueck", async () => {
  const u = await umgeschaltet();
  u.abrufe.length = 0;
  u.netz(async () => new Response("{}", { status: 200 }));
  await u.melde({ typ: "kopie-pruefen" });
  assert.equal(u.abrufe.length, 0, "innerhalb der Minute nicht fragen");
  u.zeit.t += 60_000;
  await u.melde({ typ: "kopie-pruefen" });
  assert.equal(u.abrufe[0].url, PROBE);
  assert.equal(zustandIm(u).aktiv, "");
  assert.equal(u.nachrichten.at(-1).kopie, false);
  assert.equal(u.abruf("/api/sessions").antwort, null, "danach wieder Workbox");
});

await test("Kopie-Modus: leere Liste (von der Kopie) aendert nichts", async () => {
  const u = await umgeschaltet();
  await u.melde({ typ: "kopie-liste", liste: [] });
  assert.equal(zustandIm(u).aktiv, KOPIE);
});

await test("Kaltstart im Kopie-Modus: nur mit Hinweis der Seite sofort, danach aus dem Zustand", async () => {
  const alt = await umgeschaltet();
  const u = umgebung(alt.speicher);                              // neuer Service-Worker-Lauf, gleicher Cache
  // Hauptserver weiterhin weg (die Rueckfrage nach dem Kaltstart scheitert), Kopie antwortet.
  u.netz(async (url) => (String(url).startsWith(KOPIE) ? new Response("[]", { status: 200, headers: { "X-Nur-Lesen": "1" } })
                                                       : Promise.reject(new TypeError("weg"))));
  assert.equal(u.abruf("/api/sessions").antwort, null, "ohne Hinweis: Workbox");
  const ev = u.abruf("/api/sessions", { headers: { "X-Foil-Kopie": "1" } });
  assert.ok(ev.antwort);
  assert.equal((await ev.antwort).status, 200);
  assert.ok(u.abrufe.some((a) => a.url === KOPIE + "/api/sessions"));
  await u.ruhe();
  assert.ok(u.abruf("/media/x.jpg").antwort, "Zustand bekannt: auch ohne Hinweis");
});

await test("Kaltstart im Normalfall mit veraltetem Hinweis: geht ans Netz, nicht an die Kopie", async () => {
  const u = umgebung();
  u.netz(async () => new Response("[]", { status: 200 }));
  const ev = u.abruf("/api/sessions", { headers: { "X-Foil-Kopie": "1" } });
  await ev.antwort;
  assert.equal(u.abrufe[0].url, HAUPT + "/api/sessions");
});

console.log(`${n} Pruefungen bestanden`);
