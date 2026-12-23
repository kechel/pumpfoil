/*
 * Weiterschalten auf der Startseite, im Buendel dieser Seite (app.js ist voll). Gleiche Regeln wie lauf.js (Auswahl
 * .naechstesFoil, dreistufig), das Suunto und die Tests nutzen; test/bedienung.test.mjs vergleicht beide.
 */
/** Naechstes Foil (Tippen auf die Zeile), im Kreis. */
function naechstesFoil(a, k) {
  var n = k.foils.length, i;
  if (!n) { a.foilId = null; return; }
  for (i = 0; i < n; i++) if (k.foils[i].id === a.foilId) break;
  a.foilId = k.foils[(i + 1) % n].id;
}
/** Auto -> An -> Aus -> Auto (wie das Garmin-Menue / Zepp). */
function dreistufig(v) { return v === null ? true : v === true ? false : null; }

export default { naechstesFoil: naechstesFoil, dreistufig: dreistufig };
