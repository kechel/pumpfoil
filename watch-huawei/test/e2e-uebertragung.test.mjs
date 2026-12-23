// ENDE-ZU-ENDE, Teil Uhr (Jan, 08.10.2026: „wir testen vorher was wir koennen"). Der ECHTE
// common/recorder.js laeuft in Node: Systemmodule als Attrappen (test/e2e/mock, per Loader-Hook),
// kuenstliche Zeit, eine Wear Engine, die Nachrichten verliert und doppelt zustellt. Aufgenommen wird
// eine Fahrt mit Pause (150 s, 40 s Pause, 120 s), danach laeuft die Sendeschleife, bis alles drueben ist.
//
// Ergebnis sind zwei Dateien, auf denen die anderen Glieder der Kette aufsetzen:
//   test/fixtures/huawei-e2e-nachrichten.txt  jede Nachricht, die beim Handy ANKAM, in der Reihenfolge
//   test/fixtures/huawei-e2e-dateien.json     die Dateien, wie die Uhr sie schrieb (Sollzustand)
// Handy: android/…/HuaweiBrueckeE2ETest.kt setzt die Nachrichten wieder zu Dateien zusammen.
// Server: server/tests/test_huawei_e2e.py laedt die Dateien wie die Bruecke hoch.
// Aendert sich das Format absichtlich: HUAWEI_E2E_NEU=1 node --test test/e2e-uebertragung.test.mjs
import { test, mock } from "node:test";
import { kuenstlicheZeit } from "./e2e/uhrzeit.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import { register } from "node:module";

register("./e2e/hook.mjs", import.meta.url);
const { uhr } = await import("./e2e/mock/uhr.mjs");
const K = (await import("../common/kern.js")).default;

const T0 = Date.UTC(2026, 9, 8, 10, 0, 0);
const FIX = new URL("./fixtures/", import.meta.url);

/** Rueckweg Handy -> Uhr: der Empfaenger, den recorder.js bei der Wear Engine anmeldet. */
const empfaenger = { cb: null };

/** Wear Engine der Uhr: jede 11. Sendung geht verloren, jede 17. kommt an, meldet aber Fehler. */
function wearEngine(zugestellt, protokoll) {
  let n = 0;
  function P2pClient() {}
  P2pClient.prototype.setPeerPkgName = function (p) { this.pkg = p; };
  P2pClient.prototype.setPeerFingerPrint = function () {};
  P2pClient.prototype.unregisterReceiver = function () {};
  P2pClient.prototype.ping = function (cb) { cb.onPingResult({ code: 205 }); };
  P2pClient.prototype.registerReceiver = function (cb) { empfaenger.cb = cb; };
  P2pClient.prototype.send = function (m, cb) {
    n++;
    const text = m.builder.text, pkg = this.pkg;
    const verloren = n % 11 === 0, doppelt = n % 17 === 0;
    if (!verloren && pkg === "org.pumpfoil.app") zugestellt.push(text);
    const code = verloren || doppelt || pkg !== "org.pumpfoil.app" ? 0 : 207;
    protokoll.push(code);
    setTimeout(() => cb.onSendResult({ code }), 30);
  };
  function Builder() {}
  Builder.prototype.setDescription = function (t) { this.text = t; };
  function Message() {}
  return { P2pClient, Message, Builder };
}

/** Die Seite des Handys in einfach: Teile sammeln, fertige Dateien ablegen (Referenz fuer den Kotlin-Test). */
function handy(nachrichten) {
  const teile = new Map(), dateien = {};
  for (const n of nachrichten) {
    const f = n.split("|");
    const [name, nr, anzahl] = [f[1], +f[2], +f[3]];
    if (!teile.has(name)) teile.set(name, new Array(anzahl));
    const a = teile.get(name);
    a[nr] = f.slice(5).join("|");
    // gezaehlt, nicht a.every(): every ueberspringt leere Stellen und haelt [t0, , ] fuer vollstaendig
    if (a.filter((x) => typeof x === "string").length === anzahl) { dateien[name] = a.join(""); teile.delete(name); }
  }
  return dateien;
}

const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };

test("Ende-zu-Ende Uhr: Fahrt mit Pause, Verluste und Doppelte — alles kommt genau einmal an", async () => {
  const zeit = kuenstlicheZeit(T0);
  const zufall = mock.method(Math, "random", () => 0.4242);
  try {
    const R = (await import("../common/recorder.js")).default;
    const zugestellt = [], codes = [];
    R.init(wearEngine(zugestellt, codes));
    let lat = 52.5, lon = 13.4;
    const laufen = async (ms, aufnahme) => {
      for (let t = 0; t < ms; t += 20) {
        zeit.tick(20);
        const jetzt = Date.now();
        if (aufnahme && uhr.accel) {
          const p = Math.sin((jetzt - T0) / 1000 * 2 * Math.PI);   // Pumpen mit 1 Hz
          uhr.accel.success({ x: 0.3 * p, y: 0.1, z: 9.81 + 2 * p });
        }
        if (jetzt % 1000 === 0) {
          if (aufnahme && uhr.gps) { lat += 4 / 111320; uhr.gps.success({ latitude: lat, longitude: lon, accuracy: 5, time: jetzt }); }
          if (aufnahme && uhr.puls) uhr.puls.success({ heartRate: 120 + ((jetzt / 1000) % 7) });
          R.takt();   // wie die Seite, einmal je Sekunde
        }
        await flush();
      }
    };
    await laufen(5000, false);          // Start, Hallo
    R.start(); await flush();
    assert.equal(R.modus, "laeuft");
    await laufen(150000, true);
    R.pause(); await flush();
    await laufen(40000, true);          // Sensoren sind aus: es darf nichts ankommen
    R.weiter(); await flush();
    await laufen(120000, true);
    R.stopp(); await flush();
    for (let i = 0; i < 2400 && (R.plan.offen() > 0 || R.halloOffen); i++) await laufen(500, false);

    // Uhr: alles drueben, nichts liegen geblieben
    assert.equal(R.plan.offen(), 0, "Sendeplan leer");
    const rest = [...uhr.dateien.keys()].filter((u) => /\/(m|c|e)_/.test(u));
    assert.deepEqual(rest, [], "keine Aufnahme-Datei mehr auf der Uhr");
    assert.ok(codes.includes(0) && codes.includes(207), "Fehler UND Erfolge kamen vor");

    // Sollzustand: die Dateien, wie die Uhr sie schrieb
    const soll = {};
    for (const [uri, text] of uhr.geschrieben) {
      const name = uri.substring(uri.lastIndexOf("/") + 1);
      if (/^(m|c|e)_/.test(name)) soll[name] = text;
    }
    const ist = handy(zugestellt);
    // Protokoll: eigene Dateien l_<s>.json, jede Zeile kommt an, und was zugestellt ist, liegt nicht mehr auf der Uhr
    const zeilen = Object.keys(ist).filter((k) => k.startsWith("l_")).flatMap((k) => JSON.parse(ist[k]).log);
    for (const w of ["init 1.0.12", "Start hw-", "erste Beschleunigung", "erster GPS-Punkt", "Pause, ", "Stopp, "])
      assert.ok(zeilen.some((z) => z.includes(w)), `Protokollzeile „${w}"`);
    assert.ok(zeilen.every((z) => /^\d{10} \S/.test(z)), "jede Zeile: Zeit + Text");
    for (const k of Object.keys(ist)) if (/^[hl]_/.test(k)) delete ist[k];
    assert.deepEqual(Object.keys(ist).sort(), Object.keys(soll).sort(), "dieselben Dateien");
    // Inhalt gleich, nicht Text: fuer den Funkweg schreibt kern.teile Nicht-ASCII als \uXXXX.
    for (const k of Object.keys(soll)) assert.deepEqual(JSON.parse(ist[k]), JSON.parse(soll[k]), k);
    assert.ok(zugestellt.length > Object.keys(soll).length, "doppelte Teile kamen an (Wiederholung nach Fehler)");

    // Inhalt: lueckenlose Indizes, Pause im Ende, Mengen plausibel
    const chunks = Object.keys(soll).filter((k) => k.startsWith("c_")).map((k) => JSON.parse(soll[k]));
    const idx = chunks.map((c) => c.index).sort((a, b) => a - b);
    assert.deepEqual(idx, idx.map((_, i) => i), "Indizes 0..n-1 ohne Luecke");
    const ende = JSON.parse(soll[Object.keys(soll).find((k) => k.startsWith("e_"))]);
    assert.equal(ende.total_chunks, chunks.length);
    assert.equal(ende.pauses.length, 1, "eine Pause");
    const accel = chunks.filter((c) => c.kind === "accel").reduce((s, c) => s + c.count, 0);
    const gps = chunks.filter((c) => c.kind === "gps").reduce((s, c) => s + c.count, 0);
    assert.ok(Math.abs(accel - 270 * 50) <= 50, `Accel ${accel} ~ 13500`);
    assert.ok(Math.abs(gps - 270) <= 3, `GPS ${gps} ~ 270`);

    const nachrichten = zugestellt.join("\n") + "\n";
    const dateien = JSON.stringify(soll, Object.keys(soll).sort(), 1) + "\n";
    if (process.env.HUAWEI_E2E_NEU) {
      fs.writeFileSync(new URL("huawei-e2e-nachrichten.txt", FIX), nachrichten);
      fs.writeFileSync(new URL("huawei-e2e-dateien.json", FIX), dateien);
    }
    assert.equal(fs.readFileSync(new URL("huawei-e2e-nachrichten.txt", FIX), "utf8"), nachrichten,
      "Testdaten veraltet — HUAWEI_E2E_NEU=1 node --test test/e2e-uebertragung.test.mjs");
    assert.equal(fs.readFileSync(new URL("huawei-e2e-dateien.json", FIX), "utf8"), dateien);
  } finally {
    zufall.mock.restore();
    zeit.zurueck();
  }
});

test("Ende-zu-Ende Rueckweg: Datenseiten vom Handy in Teilen (einer doppelt) landen im Recorder und im Speicher", async () => {
  const R = (await import("../common/recorder.js")).default;
  assert.ok(empfaenger.cb && empfaenger.cb.onReceiveMessage, "recorder.js hat einen Empfaenger angemeldet");
  const konfig = JSON.stringify({ views: [[1, 2, 3]], pauseView: [12, 20, 2], layoutsOn: false, stopMode: "press",
    hrZones: [95, 114, 133, 152, 171, 190], foils: [{ id: 42, label: "Gong Sirus XL", min: 12, max: 17 }],
    alarmEnabled: true, alarmDefault: "foil" });
  // so zerlegt es die Android-Bruecke (HuaweiBruecke.konfigTeile, 800 Zeichen je Teil) — hier kleiner, damit es mehrere sind
  const max = 40, n = Math.ceil(konfig.length / max);
  const teile = [];
  for (let i = 0; i < n; i++) teile.push(`PF1|k_konfig.json|${i}|${n}|1|` + konfig.substring(i * max, (i + 1) * max));
  assert.ok(n >= 3);
  for (const t of [teile[1], teile[0], teile[1], ...teile.slice(2)]) empfaenger.cb.onReceiveMessage(t);
  await flush();
  assert.deepEqual(R.konfig.views, [[1, 2, 3]]);
  assert.equal(R.konfig.layoutsOn, false);
  assert.equal(R.konfig.stopMode, "press", "Ablauf-Einstellung aus dem Profil kommt an");
  assert.equal(uhr.dateien.get("internal://app/konfig0"), konfig, "gespeichert fuer den naechsten Start");
  // Foils/Alarm: Auswahl auf der Uhr aus dem Profil vorbelegt und gespeichert (Einstellungsseite)
  assert.equal(R.auswahl.foilId, 42); assert.equal(R.auswahl.alarm, true); assert.equal(R.auswahl.quelle, "foil");
  assert.equal(JSON.parse(uhr.dateien.get("internal://app/auswahl.json")).foilId, 42);
  // Fremdes und Kaputtes wird ignoriert, nichts geht kaputt
  empfaenger.cb.onReceiveMessage("PF1|k_konfig.json|0|1|1|{kaputt");
  empfaenger.cb.onReceiveMessage("XYZ|irgendwas");
  await flush();
  assert.deepEqual(R.konfig.views, [[1, 2, 3]], "kaputte Konfig ueberschreibt die gute nicht");
});

test("Grosse Konfiguration (ueber 4096 Byte, Lesegrenze der Lite-Uhren) ist nach dem Neustart noch da", async () => {
  const R = (await import("../common/recorder.js")).default;
  for (const laenge of [2999, 3000, 3001, 6000, 9500]) {
    const text = "x".repeat(laenge);
    R.konfigSchreiben("y".repeat(12000)); R.konfigSchreiben(text); await flush();   // davor lag eine laengere
    const zurueck = await new Promise((f) => R.konfigLesen(f));
    assert.equal(zurueck.trim(), text, laenge + " Zeichen");
  }
});

test("Protokoll: laeuft es ohne Handy voll, bleiben die juengsten zwei Dateien, keine ueber 4096 Byte", async () => {
  const R = (await import("../common/recorder.js")).default;
  for (let i = 0; i < 400; i++) R.log("Zeile " + i);
  await flush();
  const neu = uhr.dateien.get("internal://app/log.txt"), alt = uhr.dateien.get("internal://app/log-alt.txt");
  assert.ok(neu.length <= 4096 && alt.length <= 4096);
  assert.match(neu, /Zeile 399\n$/);
  const z = (alt + neu).match(/Zeile (\d+)/g).map((x) => +x.slice(6));
  assert.deepEqual(z, z.map((_, i) => z[0] + i), "lueckenlos"); assert.ok(z.length > 150);
});
