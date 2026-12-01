// Ersatz-Server fuer Uploads (docs/ERSATZ-SERVER.md, 01.12.2026) — Handy-Seite der Amazfit-App, nach dem Vorbild
// von android/app/.../ErsatzServer.kt. Unsichtbar im Hintergrund: ist der Hauptserver wiederholt nicht erreichbar,
// der Ersatz aber schon, geht der Upload an den Ersatz; der liefert ihn spaeter dem Hauptserver nach.
//
// - Die Liste (`fb` in /api/devices/config, nur mit `fb=1` angefragt) gilt je Geraete-Token und wird dauerhaft
//   gemerkt — ist der Hauptserver weg, kommt auch keine neue Konfiguration.
// - Beginn der laufenden Fehlschlag-Serie dauerhaft gemerkt (die App ist oft nur kurz offen); jeder Erfolg beim
//   Hauptserver loescht ihn.
// - Ausweichen nur, wenn die Serie >= 10 min laeuft, ein Ersatz gerade antwortet UND der Hauptserver nach ~30 s
//   noch einmal scheitert. Ohne Netz antwortet auch der Ersatz nicht -> nichts aendert sich, kein Warten.
// - Der Ersatz bekommt NIE das Geraete-Token, nur die Kopfzeile aus `fb` (Ausweis).
//
// Ohne Zepp-Importe, alles Noetige kommt herein (`speicher`, `holen`, `warte`, `jetzt`) — so laeuft es auch in
// Node (tests/ersatz.test.mjs).

const SERIE = "ersatz_serie_seit";
const MIN_SERIE_MS = 10 * 60 * 1000;
const NOCHMAL_MS = 30 * 1000;
const PRUEF_MS = 5000;
const SENDEN_MS = 25000;
// Hat ein Ersatz in diesem Lauf schon angenommen, geht es 10 min lang ohne erneute Pruefung und ohne die 30 s direkt
// dorthin (nur im Speicher, wie `aktivBis`/`aktivIndex` in ErsatzServer.kt) — sonst kostete JEDER Block 30 s, und eine
// Zwei-Stunden-Aufnahme (~470 Sammel-Anfragen) braeuchte Stunden. Der Hauptserver wird trotzdem bei jeder Anfrage
// zuerst versucht; sein erster Erfolg setzt das zurueck, ein schweigender Ersatz ebenso.
const AKTIV_MS = 10 * 60 * 1000;
const MAX_ERSATZ = 3;

// Kurzer, nicht umkehrbarer Schluessel je Token (FNV-1a, 32 Bit) — das Token selbst steht nicht im Speicher.
function schluessel(token) {
  let h = 0x811c9dc5;
  const s = String(token);
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return "fb_" + ("0000000" + h.toString(16)).slice(-8);
}

function mitFrist(p, ms, warte) {
  return Promise.race([p, warte(ms).then(() => { throw new Error("timeout"); })]);
}

export function ersatzServer({ speicher, holen, warte, jetzt }) {
  let aktivBis = 0, aktivIndex = -1;

  const lies = (k) => { try { return speicher ? speicher.getItem(k) : null; } catch (e) { return null; } };
  const schreib = (k, v) => { try { if (speicher) speicher.setItem(k, v); } catch (e) {} };
  const loesch = (k) => { try { if (speicher && lies(k) != null) speicher.removeItem(k); } catch (e) {} };

  /** Fehler, bei dem der Hauptserver als nicht erreichbar gilt (Netz, Zeitueberschreitung, 5xx — nicht 4xx). */
  function zaehlt(e) {
    const st = e && typeof e.status === "number" ? e.status : 0;
    return st === 0 || st >= 500;
  }

  function erfolg() { aktivBis = 0; loesch(SERIE); }

  function fehlschlag() {
    const seit = Number(lies(SERIE)) || 0;
    if (!seit) schreib(SERIE, String(jetzt()));
  }

  function serieLangGenug() {
    const seit = Number(lies(SERIE)) || 0;
    return seit > 0 && jetzt() - seit >= MIN_SERIE_MS;
  }

  /** Nach einer Konfiguration vom Hauptserver: Liste merken (mit `fb`) oder loeschen (ohne). */
  function merkeListe(token, fb) {
    if (!token) return;
    if (fb && typeof fb === "object" && Array.isArray(fb.u) && fb.u.length) schreib(schluessel(token), JSON.stringify(fb));
    else loesch(schluessel(token));
  }

  function liste(token) {
    const roh = lies(schluessel(token));
    if (!roh) return null;
    try { const fb = typeof roh === "string" ? JSON.parse(roh) : roh; return fb && Array.isArray(fb.u) ? fb : null; }
    catch (e) { return null; }
  }

  async function erreichbar(url) {
    try { const r = await mitFrist(holen({ url, method: "GET" }), PRUEF_MS, warte); return (r && r.status) === 200; }
    catch (e) { return false; }
  }

  async function senden(url, body, k, v) {
    const headers = { "Content-Type": "application/json" };
    if (k) headers[k] = v;
    const r = await mitFrist(holen({ url, method: "POST", headers, body }), SENDEN_MS, warte);
    const st = (r && r.status) || 0;
    if (st < 200 || st >= 300) throw new Error("Ersatz " + st);
    return r;
  }

  /**
   * Nach einem zaehlenden Fehlschlag beim Hauptserver: ausweichen, wenn alle Bedingungen erfuellt sind.
   * `nochmal` wiederholt den Aufruf beim Hauptserver (wirft bei Fehler). `body` ist der fertige JSON-Text.
   * Rueckgabe: Antwort `{status, body}` (vom Hauptserver oder Ersatz) oder null (= weiter wie heute).
   */
  async function versuchen(token, path, body, nochmal) {
    if (!token || typeof path !== "string" || path.indexOf("/api/ingest/") !== 0) return null;
    const fb = liste(token);
    if (!fb) return null;
    if (!serieLangGenug()) return null;
    const u = fb.u, c = Array.isArray(fb.c) ? fb.c : [];
    const k = typeof fb.k === "string" ? fb.k : "", v = typeof fb.v === "string" ? fb.v : "";
    const n = Math.min(u.length, MAX_ERSATZ);
    const ziel = (i) => u[i] + path.slice("/api/ingest".length);
    // Abkuerzung: dieser Ersatz hat in diesem Lauf vor kurzem angenommen.
    if (jetzt() < aktivBis && aktivIndex >= 0 && aktivIndex < n && typeof u[aktivIndex] === "string") {
      if (/\/analyze$/.test(path)) return { status: 200, body: "{}" };
      try {
        const r = await senden(ziel(aktivIndex), body, k, v);
        aktivBis = jetzt() + AKTIV_MS;
        return r;
      } catch (e) {
        console.log("[pumpfoil] Ersatz " + (aktivIndex + 1) + " antwortet nicht mehr: " + ((e && e.message) || e));
        aktivBis = 0;
      }
    }
    // Erst pruefen, ob ein Ersatz antwortet (kurz) — ohne Netz antwortet keiner, dann sofort zurueck wie heute,
    // ohne die 30 s zu warten. Nur wenn einer antwortet: Hauptserver nach ~30 s noch einmal, dann ausweichen.
    const kandidaten = [];
    for (let i = 0; i < n; i++) {
      if (typeof u[i] !== "string" || !u[i]) continue;
      const pruef = typeof c[i] === "string" ? c[i] : "";
      if (!pruef || await erreichbar(pruef)) kandidaten.push(i);
    }
    if (!kandidaten.length) return null;
    await warte(NOCHMAL_MS);
    try {
      const r = await nochmal();
      erfolg();
      return r;
    } catch (e) {
      if (!zaehlt(e)) throw e;
    }
    if (/\/analyze$/.test(path)) return { status: 200, body: "{}" };   // Zwischenanalyse gibt es beim Ersatz nicht
    for (const i of kandidaten) {
      try {
        const r = await senden(ziel(i), body, k, v);
        console.log("[pumpfoil] Upload ueber Ersatz " + (i + 1) + " (" + path + ")");
        aktivIndex = i; aktivBis = jetzt() + AKTIV_MS;
        return r;
      } catch (e) {
        console.log("[pumpfoil] Ersatz " + (i + 1) + " gescheitert: " + ((e && e.message) || e));
      }
    }
    return null;
  }

  return { zaehlt, erfolg, fehlschlag, merkeListe, versuchen };
}
