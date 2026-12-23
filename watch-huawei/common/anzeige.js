/*
 * Was beide Seiten (index, aufnahme) brauchen. Im Buendel der Seiten, nicht in app.js: dort zaehlt jedes Byte (48-KB-Heap).
 */

/**
 * Recorder aus dem app.js-Buendel, ueber das globale `$app` (legt die Engine selbst an). NICHT ueber getApp(): das gibt
 * eine geliehene Referenz heraus, jeder Aufruf nimmt der App eine weg, bis sie mit „JS REF LIMIT" abstuerzt (Lite-Engine
 * app_data_module.cpp, im Emulator nachgestellt 23.12.2026). getApp() nur, falls es `$app` nicht gibt.
 */
function recorder() {
  var a = null;
  try { a = $app; } catch (e) { /* gibt es hier nicht */ }
  try { if (!a || !a.data) a = getApp(); return (a && a.data && a.data.R) || (a && a.R) || null; }
  catch (e) { console.error("PF App: " + e); return null; }
}

function zeitText(ms) {
  var s = Math.floor(ms / 1000);
  var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return (h > 0 ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (r < 10 ? "0" : "") + r;
}

/** Bild fuer die Seite. sendeFehler = Fehler IN FOLGE (nach einem Erfolg wieder 0), sonst bliebe „Handy oeffnen" stehen. */
function zustand(R) {
  return {
    modus: R.modus, ms: R.achse ? R.achse.jetzt(Date.now()) : 0, m: R.anzeige ? R.anzeige.strecke : 0,
    gpsOk: R.gpsLetzt > 0 && Date.now() - R.gpsLetzt < 5000,
    offen: R.plan.offen(), plan: R.plan.stand(), sendeFehler: R.schlange.fehlerFolge,
    fehler: R.f.speicher + R.f.accel + R.f.gps, letzterFehler: R.letzterFehler, ohneAccel: !!R.ohneAccel
  };
}

/**
 * Die eine Infozeile. Vorrang: Meldung der Seite > Fehler > GPS > ohne Beschleunigung > verworfen > Uebertragung.
 * Fehler bleiben stehen, solange es sie gibt (nie nur einmal melden). tx = Texte der Uhr-Sprache.
 */
function infoZeile(R, z, tx) {
  if (R.meldung) return R.meldung;
  if (z.fehler > 0) return tx.errors + " " + z.fehler + ": " + z.letzterFehler;
  if (z.modus === "laeuft" && !z.gpsOk) return tx.gpsWait;
  if (z.modus !== "bereit" && z.ohneAccel) return tx.noAccel;   // Zustand, kein Fehler (s. recorder.js accelAn)
  if (z.modus === "bereit" && R.verworfen && Date.now() - R.verworfen < 10000) return tx.discarded;
  var stand = z.plan.fertig + "/" + z.plan.gesamt;   // nur die Zahl, ohne „Zum Handy:" (Jan, 08.10.2026)
  var d = R.direkt && R.direkt.token ? R.direkt : null;   // Watch 3/4 gekoppelt: das Handy spielt keine Rolle
  if (d) return z.offen > 0 ? stand + (d.fehler > 0 ? " · offline" : "") : (z.modus === "bereit" ? tx.allSent : "");
  // ohne Fehlercode (Jan, 08.10.2026) — der steht im Protokoll
  if (z.offen > 0) return stand + (z.sendeFehler > 0 ? " · " + tx.openPhone : "");
  // Nichts offen, aber das Handy antwortet nicht (Hallo scheitert): sagen statt „Alles uebertragen" —
  // ueber das Hallo kommen auch die Datenseiten vom Server.
  if (z.modus === "bereit") return z.sendeFehler > 0 ? tx.openPhone : tx.allSent;
  return "";
}

export default { recorder: recorder, zeitText: zeitText, zustand: zustand, infoZeile: infoZeile };
