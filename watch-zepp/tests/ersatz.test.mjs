// Ersatz-Server fuer Uploads (docs/ERSATZ-SERVER.md) — app-side/ersatz.js gegen Schein-Netz und Schein-Uhr.
//
//     node tests/ersatz.test.mjs
//
// Prueft die Reihenfolge der Bedingungen (Serie >= 10 min -> Ersatz antwortet -> Hauptserver nach 30 s noch einmal),
// die dauerhafte Speicherung (Liste je Token, Beginn der Serie), 4xx zaehlt nicht, kein Geraete-Token an den Ersatz,
// /analyze nicht an den Ersatz, Pfad ohne "/api/ingest".
import { readFileSync } from "node:fs";

// Node 20 laedt eine .js-Datei ohne "type": "module" nicht als ES-Modul — deshalb aus der QUELLE gebaut.
const quelle = readFileSync(new URL("../app-side/ersatz.js", import.meta.url), "utf8")
  .replace("export function ersatzServer", "function ersatzServer");
const ersatzServer = new Function(quelle + "\nreturn ersatzServer;")();

let fehler = 0;
const pruefe = (name, ok) => { if (!ok) fehler++; console.log(`${ok ? "  ok  " : "  FEHL"} ${name}`); };

const MIN = 60 * 1000;
const FB = { u: ["https://e1.test/api/fed", "https://e2.test/api/fed"], c: ["https://e1.test/api/health", "https://e2.test/api/health"], k: "X-Ersatz", v: "ausweis" };

function welt({ erreichbar = [true, true], ersatzStatus = 200 } = {}) {
  const daten = new Map();
  const speicher = { getItem: (k) => (daten.has(k) ? daten.get(k) : null), setItem: (k, v) => daten.set(k, String(v)), removeItem: (k) => daten.delete(k) };
  const w = { uhr: 1_000_000_000, gewartet: [], aufrufe: [], daten, speicher };
  const holen = async (opt) => {
    w.aufrufe.push(opt);
    if (opt.method === "GET") {
      const i = FB.c.indexOf(opt.url);
      if (i >= 0 && erreichbar[i]) return { status: 200, body: "ok" };
      throw new Error("netz");
    }
    return { status: ersatzStatus, body: '{"ok":true}' };
  };
  // Warten ruecken die Uhr nur vor (keine echte Zeit); Fristen-Rennen verlieren so nie gegen einen schnellen Abruf.
  const warte = (ms) => { w.gewartet.push(ms); return new Promise((r) => setTimeout(() => { w.uhr += ms; r(); }, ms >= 30000 ? 0 : 5)); };
  w.e = ersatzServer({ speicher, holen, warte, jetzt: () => w.uhr });
  return w;
}
const netzfehler = () => Promise.reject(new Error("netz"));
const http = (st) => () => { const e = new Error("http " + st); e.status = st; return Promise.reject(e); };

console.log("1) zaehlt: Netz, 0, 5xx ja — 4xx nein");
{
  const { e } = welt();
  pruefe("Netzfehler zaehlt", e.zaehlt(new Error("x")));
  pruefe("Status 0 zaehlt", e.zaehlt(Object.assign(new Error(), { status: 0 })));
  pruefe("503 zaehlt", e.zaehlt(Object.assign(new Error(), { status: 503 })));
  pruefe("404 zaehlt nicht", !e.zaehlt(Object.assign(new Error(), { status: 404 })));
  pruefe("401 zaehlt nicht", !e.zaehlt(Object.assign(new Error(), { status: 401 })));
}

console.log("2) Ohne Liste: nichts, kein Warten");
{
  const w = welt();
  w.e.fehlschlag(); w.uhr += 60 * MIN;
  const r = await w.e.versuchen("tok", "/api/ingest/session", "{}", netzfehler);
  pruefe("null", r === null);
  pruefe("kein Abruf, kein Warten", w.aufrufe.length === 0 && w.gewartet.length === 0);
}

console.log("3) Serie erst 2 min: kein Ausweichen");
{
  const w = welt();
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 2 * MIN;
  const r = await w.e.versuchen("tok", "/api/ingest/session", "{}", netzfehler);
  pruefe("null", r === null);
  pruefe("kein Abruf, kein Warten", w.aufrufe.length === 0 && w.gewartet.length === 0);
}

console.log("4) Serie 10 min, kein Ersatz erreichbar (kein Netz): sofort null, keine 30 s");
{
  const w = welt({ erreichbar: [false, false] });
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 10 * MIN;
  const r = await w.e.versuchen("tok", "/api/ingest/session", "{}", netzfehler);
  pruefe("null", r === null);
  pruefe("keine 30 s gewartet", !w.gewartet.includes(30000));
  pruefe("kein POST an einen Ersatz", !w.aufrufe.some((a) => a.method === "POST"));
}

console.log("5) Serie 10 min, Ersatz erreichbar, Hauptserver nach 30 s wieder da: Hauptserver gewinnt");
{
  const w = welt();
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 10 * MIN;
  const r = await w.e.versuchen("tok", "/api/ingest/session", "{}", () => Promise.resolve({ status: 200, body: "haupt" }));
  pruefe("Antwort vom Hauptserver", r && r.body === "haupt");
  pruefe("30 s gewartet", w.gewartet.includes(30000));
  pruefe("kein POST an einen Ersatz", !w.aufrufe.some((a) => a.method === "POST"));
  pruefe("Serie beendet", !w.daten.has("ersatz_serie_seit"));
}

console.log("6) Alles erfuellt: Upload beim Ersatz, richtige Adresse, Ausweis, KEIN Geraete-Token");
{
  const w = welt({ erreichbar: [false, true] });
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 61 * MIN;
  const body = '{"index":3}';
  const r = await w.e.versuchen("tok", "/api/ingest/session/abc/chunks", body, netzfehler);
  const post = w.aufrufe.filter((a) => a.method === "POST");
  pruefe("Antwort vom Ersatz", r && r.status === 200);
  pruefe("genau ein POST", post.length === 1);
  pruefe("an Ersatz 2 (1 nicht erreichbar)", post[0] && post[0].url === "https://e2.test/api/fed/session/abc/chunks");
  pruefe("gleicher Inhalt", post[0] && post[0].body === body);
  pruefe("Ausweis-Kopfzeile", post[0] && post[0].headers["X-Ersatz"] === "ausweis");
  pruefe("kein X-Device-Token", post[0] && !Object.keys(post[0].headers).some((h) => /device-token/i.test(h)));
  pruefe("Reihenfolge: erst pruefen, dann 30 s", w.aufrufe[0].method === "GET" && w.gewartet.includes(30000));
  // Naechster Block desselben Uploads: kein erneutes Pruefen, keine 30 s.
  w.gewartet.length = 0; w.aufrufe.length = 0;
  const r2 = await w.e.versuchen("tok", "/api/ingest/session/abc/complete", "{}", netzfehler);
  pruefe("Folgeanfrage direkt beim selben Ersatz (2), ohne Pruefung", r2 && w.aufrufe.length === 1 && w.aufrufe[0].url === "https://e2.test/api/fed/session/abc/complete");
  pruefe("Folgeanfrage ohne 30 s", !w.gewartet.includes(30000));
  // Erfolg beim Hauptserver beendet das.
  w.e.erfolg(); w.e.fehlschlag();
  const r3 = await w.e.versuchen("tok", "/api/ingest/session/abc/complete", "{}", netzfehler);
  pruefe("nach Erfolg + neuem Fehler: neue Serie, kein Ausweichen", r3 === null);
}

console.log("6b) Abkuerzung: nach 10 min ohne Annahme aus; schweigender Ersatz -> normaler Weg");
{
  let ersatzAntwortet = true;
  const w = welt();
  const alt = w.e;
  // Holen umleiten: POST scheitert, wenn der Ersatz schweigt.
  const daten = w.speicher;
  const holen = async (opt) => {
    w.aufrufe.push(opt);
    if (opt.method === "GET") return ersatzAntwortet ? { status: 200 } : Promise.reject(new Error("netz"));
    if (!ersatzAntwortet) throw new Error("netz");
    return { status: 200, body: "{}" };
  };
  const e = ersatzServer({ speicher: daten, holen, warte: (ms) => { w.gewartet.push(ms); w.uhr += ms; return Promise.resolve(); }, jetzt: () => w.uhr });
  e.merkeListe("tok", FB); e.fehlschlag(); w.uhr += 15 * MIN;
  await e.versuchen("tok", "/api/ingest/session", "{}", netzfehler);
  w.gewartet.length = 0; w.uhr += 11 * MIN;
  await e.versuchen("tok", "/api/ingest/session/a/chunks", "{}", netzfehler);
  pruefe("nach 11 min wieder mit Pruefung + 30 s", w.gewartet.includes(30000));
  w.gewartet.length = 0; w.aufrufe.length = 0; ersatzAntwortet = false;
  const r = await e.versuchen("tok", "/api/ingest/session/a/chunks", "{}", netzfehler);
  pruefe("Ersatz schweigt: null, nach Abkuerzung Pruefung versucht, keine 30 s", r === null && w.aufrufe.some((a) => a.method === "GET") && !w.gewartet.includes(30000));
  ersatzAntwortet = true; w.gewartet.length = 0;
  await e.versuchen("tok", "/api/ingest/session/a/chunks", "{}", netzfehler);
  pruefe("Abkuerzung war aus: wieder mit 30 s", w.gewartet.includes(30000));
  void alt;
}

console.log("7) Hauptserver antwortet beim zweiten Versuch mit 4xx: Fehler geht durch, kein Ersatz");
{
  const w = welt();
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 20 * MIN;
  let geworfen = null;
  try { await w.e.versuchen("tok", "/api/ingest/session", "{}", http(409)); } catch (e) { geworfen = e; }
  pruefe("409 geworfen", geworfen && geworfen.status === 409);
  pruefe("kein POST an einen Ersatz", !w.aufrufe.some((a) => a.method === "POST"));
}

console.log("8) /analyze nicht an den Ersatz, aber kein Fehler");
{
  const w = welt();
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 20 * MIN;
  const r = await w.e.versuchen("tok", "/api/ingest/session/abc/analyze", "{}", http(502));
  pruefe("Schein-Erfolg", r && r.status === 200);
  pruefe("kein POST an einen Ersatz", !w.aufrufe.some((a) => a.method === "POST"));
}

console.log("9) Nur Upload-Pfade, Ersatz mit 5xx -> null");
{
  const w = welt({ ersatzStatus: 503 });
  w.e.merkeListe("tok", FB);
  w.e.fehlschlag(); w.uhr += 20 * MIN;
  pruefe("Config-Pfad nie", (await w.e.versuchen("tok", "/api/devices/config", "{}", netzfehler)) === null);
  pruefe("Ersatz 503 -> null", (await w.e.versuchen("tok", "/api/ingest/session", "{}", netzfehler)) === null);
}

console.log("10) Speicherung: Serie bleibt beim ersten Zeitpunkt, Liste je Token, ohne fb geloescht");
{
  const w = welt();
  w.e.fehlschlag(); const t0 = w.daten.get("ersatz_serie_seit");
  w.uhr += 5 * MIN; w.e.fehlschlag();
  pruefe("Beginn der Serie bleibt", w.daten.get("ersatz_serie_seit") === t0);
  // Neuer Lauf (App neu gestartet) mit demselben Speicher: Serie zaehlt weiter.
  const neu = ersatzServer({ speicher: w.speicher, holen: async () => ({ status: 200 }), warte: async () => {}, jetzt: () => w.uhr + 6 * MIN });
  neu.merkeListe("tok", FB);
  const r = await neu.versuchen("tok", "/api/ingest/session", "{}", netzfehler);
  pruefe("ueber App-Starts: 5 + 6 min -> ausgewichen", r && r.status === 200);
  const fbKeys = [...w.daten.keys()].filter((k) => k.startsWith("fb_"));
  pruefe("ein Listen-Eintrag, Token nicht im Klartext", fbKeys.length === 1 && !fbKeys[0].includes("tok"));
  neu.merkeListe("anderes", FB);
  pruefe("je Token eigener Eintrag", [...w.daten.keys()].filter((k) => k.startsWith("fb_")).length === 2);
  neu.merkeListe("tok", undefined);
  pruefe("Konfiguration ohne fb loescht", [...w.daten.keys()].filter((k) => k.startsWith("fb_")).length === 1);
  pruefe("ohne Liste kein Ausweichen", (await neu.versuchen("tok", "/api/ingest/session", "{}", netzfehler)) === null);
  neu.erfolg();
  pruefe("Erfolg loescht Serie", !w.daten.has("ersatz_serie_seit"));
}

console.log("11) Ohne Speicher (aeltere Zepp-App): wirft nie, weicht nie aus");
{
  const e = ersatzServer({ speicher: null, holen: async () => ({ status: 200 }), warte: async () => {}, jetzt: () => 0 });
  e.merkeListe("tok", FB); e.fehlschlag(); e.erfolg();
  pruefe("null", (await e.versuchen("tok", "/api/ingest/session", "{}", netzfehler)) === null);
}

console.log(fehler ? `\n${fehler} FEHLER` : "\nalles ok");
process.exit(fehler ? 1 : 0);
