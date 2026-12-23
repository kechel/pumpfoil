/*
 * Startseite + Einstellungen (START, Zusammenfassung, Alarm/Foil/Layouts/Sperre …). Die Aufnahme hat ihre eigene Seite
 * (pages/aufnahme): zwei kleine Buendel statt eines am 48-KB-Anschlag. Der Zustand liegt im Recorder (app.js-Buendel).
 *
 * KRONE (23.12.2026): der sichtbare Swiper hat den Fokus, das System blaettert. Bis 1.0.11 drehte sie einen unsichtbaren
 * picker-view, der erst nach dem Ausrollen meldete („slow") und dessen Richtung wir selbst deuteten („opposite").
 */
import app from "@system.app";
import router from "@system.router";
import vibrator from "@system.vibrator";
import A from "../../common/autostart.js";
import W from "../../common/wahl.js";
import Z from "../../common/anzeige.js";
// Wear Engine im Seiten-Buendel, an den Recorder durchgereicht (s. recorder.js WE). sim.sh tauscht diese
// Zeile im Simulator gegen die Attrappe.
import { P2pClient, Message, Builder } from "../../wearengine/wearengine.js";

// Gesetzt in onInit (dann steht das App-Objekt sicher).
var R = null;

export default {
  // eintraege: [{b: Begriff, z: Wert, n: "2/7", a: Aktion}] — eine Swiper-Seite je Eintrag. ix = Vorgabe an den Swiper,
  // `seite` (nicht gebunden) = wo er wirklich steht; so setzt nie ein Zeichnen den Swiper zurueck.
  data: { fertigDa: false, tStart: "", tFertig: "", info: "", balken: 0, balkenZeigen: false, fZeit: "", fStrecke: "", fTempo: "", fLaeufe: "", eintraege: [], ix: 0 },
  onInit() {
    this.seite = 0; this.sports = [];
    R = Z.recorder();
    // Ohne Recorder nichts weiter starten, aber SAGEN warum, statt still leer zu bleiben.
    if (!R) { this.info = "Kein Recorder"; return; }
    // Vor dem ersten Bild nur „START" (AppGallery 07.12.2026: Start > 1 s), alles andere in weiter2.
    this.tStart = R.seitenTx ? R.seitenTx.start : this.$t("strings.start");
    if (R.zeigeFertig && R.letzte) this.zusammenfassung();
    var t = this;
    this.startUhr = setTimeout(function () { t.weiter2(); }, 30);
  },
  texte(ziel, keys) {
    if (R[ziel]) return R[ziel];
    var o = {};
    for (var i = 0; i < keys.length; i++) o[keys[i]] = this.$t("strings." + keys[i]);
    R[ziel] = o;
    return o;
  },
  weiter2() {
    var t = this;
    // Texte einmal je App-Lauf, am Recorder gemerkt (jedes $t kostet auf der Uhr); die Aufnahmeseite nimmt dieselben.
    this.sx = this.texte("seitenTx", ["start", "pause", "resume", "stop", "discard", "discarded", "paused", "errors",
      "gpsWait", "openPhone", "allSent", "noAccel", "done", "lock", "lockHold"]);
    this.tFertig = this.sx.done;
    // Zuerst init ohne Wear Engine (Dateien laden), 1 s spaeter mit — P2P gleich beim Aufbau macht die Uhr zaeh.
    try { R.init(null); } catch (e) { R.meldung = "init: " + e; }
    R.log("Seite Start");
    this.weUhr = setTimeout(function () { R.init({ P2pClient: P2pClient, Message: Message, Builder: Builder }); }, 1000);
    this.takt = setInterval(function () { t.zeigen(); }, 1000);
    this.zeigen();
    // Einstellungen danach: START ist bedienbar, bevor die uebrigen Seiten entstehen
    this.baldUhr = setTimeout(function () { t.einstellungen(); }, 60);
  },
  einstellungen() {
    var t = this;
    this.tx = this.texte("auswahlTx", ["alarm", "thresholds", "autoFoil", "manual", "layoutsShort", "lock", "autoStart",
      "connect", "connected", "disconnect", "pairHint", "pairNoNet", "on", "off", "auto", "sport"]);
    this.liste();
    this.kroneFokus();
    // Watch 3/4: nachfragen, ob der Code eingeloest wurde
    if (R.direkt) this.dTakt = setInterval(function () { R.direkt.koppelnTakt(); t.liste(); }, 2000);
  },
  /** Sportarten (Server ?sp=1, Standard vorn) liest die Seite selbst aus der Konfiguration. Eine Wahl gibt es erst ab zwei. */
  sportarten() {
    var t = this;
    this.konfigVorher = R.konfig;
    R.konfigLesen(function (x) {
      try { var l = JSON.parse(x).sports; t.sports = l && l.length > 1 ? l : []; } catch (e) { /* ohne */ }
      t.liste();
    });
  },
  onDestroy() {
    clearInterval(this.takt); clearInterval(this.dTakt); clearTimeout(this.weUhr); clearTimeout(this.startUhr); clearTimeout(this.baldUhr);
    A.aus();
    // Zur Aufnahme: nur die Wear Engine der Seite loesen; sonst App-Ende
    if (R) { if (this.weg) R.init(null); else R.ende(); }
  },
  // --- Krone -----------------------------------------------------------------------------------
  onShow() { this.kroneFokus(); },
  onHide() { try { this.$refs.blaetter.rotation({ focus: false }); } catch (e) { /* ohne Krone */ } },
  kroneFokus() { try { this.$refs.blaetter.rotation({ focus: true }); } catch (e) { if (R) R.logEinmal("Krone: " + e); } },
  /** Der Swiper steht (nach Krone oder Wischen); kommt auch, wenn er auf dieselbe Seite zurueckfaellt. */
  blatt(e) {
    if (!e || e.index === this.seite) return;
    this.seite = e.index;
    if (R) R.logEinmal("Blaettern Start geht");
  },
  /** Von uns aus springen. Zweimal setzen: gleiche Werte reichen die Bindungen nicht weiter. */
  gehe(n) { this.ix = n ? 0 : 1; this.ix = n; this.seite = n; },
  wischen(e) {
    // Rechts wischen = zurueck (AppGallery-Pflicht): Einstellung -> START, Zusammenfassung zu, sonst App beenden.
    if (!e || e.direction !== "right") return;
    if (this.seite > 0) this.gehe(0);
    else if (this.fertigDa) this.fertig();
    else app.terminate();
  },
  // --- START -----------------------------------------------------------------------------------
  starten() {
    if (this.weg || !this.sx) return;
    // Gestartet wird auf der Aufnahmeseite, gleich nach ihrem ersten Bild: so reagiert die Uhr sofort auf den Tipp.
    try { vibrator.vibrate({ mode: "short" }); } catch (e) { /* ohne Vibrator */ }
    this.aufnahme();
  },
  aufnahme() {
    if (this.weg) return;
    this.weg = true;
    R.zeigeFertig = false; R.meldung = "";
    router.replace({ uri: "pages/aufnahme/aufnahme" });
  },
  fertig() { R.zeigeFertig = false; this.fertigDa = false; this.zeigen(); },
  zusammenfassung() {
    var l = R.letzte, k = R.seitenTexte || (R.seitenTexte = {});
    if (!k.runs) k.runs = this.$t("strings.f_runs");
    this.fZeit = Z.zeitText(l.ms); this.fStrecke = l.km; this.fTempo = l.kmh; this.fLaeufe = l.laeufe + " " + k.runs;
    this.fertigDa = true;
  },
  /** Einmal je Sekunde: Auto-Start pruefen, Infozeile und Uebertragungsbalken. Fehler sichtbar, nie stumm. */
  zeigen() {
    try {
      if (this.weg) return;
      if (R.modus !== "bereit" || A.pruefe(R)) { this.aufnahme(); return; }
      if (this.tx && this.konfigVorher !== R.konfig) this.sportarten();   // neue Konfiguration vom Handy
      var z = Z.zustand(R);
      this.info = Z.infoZeile(R, z, this.sx);
      this.balkenZeigen = z.offen > 0 && z.plan.gesamt > 0;
      this.balken = z.plan.gesamt > 0 ? Math.floor(100 * z.plan.fertig / z.plan.gesamt) : 0;
    } catch (e) { this.info = "zeigen: " + e; }
  },
  // --- Einstellungen ------------------------------------------------------------------------------
  anAus(v) { return v ? this.tx.on : this.tx.off; },
  /** „Auto (An)" zeigt, was das Profil gerade ergibt — wie Zepp. */
  stufe(v, profil) { return v === null ? this.tx.auto + " (" + this.anAus(profil) + ")" : this.anAus(v); },
  liste() {
    var a = R.auswahl, k = R.konfig, f = a.foil(k), tx = this.tx, l = this.sports;
    var e = [];
    if (l.length > 1) e.push({ b: tx.sport, z: l[this.sportNr(l)].name, a: "sport" });
    e.push({ b: tx.alarm, z: this.anAus(a.alarm), a: "alarm" });
    e.push({ b: tx.thresholds, z: a.quelle === "foil" ? tx.autoFoil : tx.manual, a: "quelle" });
    e.push({ b: "Foil", z: f ? f.label : "–", a: "foil" });
    e.push({ b: tx.layoutsShort, z: this.stufe(a.layouts, k.layoutsServer !== undefined ? k.layoutsServer : k.layoutsOn), a: "layouts" });
    e.push({ b: tx.lock, z: this.stufe(a.sperre, k.waterLock === "on"), a: "sperre" });
    e.push({ b: tx.autoStart, z: this.stufe(a.start, k.autoStart), a: "start" });
    if (R.direkt) e.push({ b: "pumpfoil.org", z: R.direkt.text(tx), a: "direkt" });
    for (var i = 0; i < e.length; i++) e[i].n = (i + 1) + "/" + e.length;
    // Gleiche Anzahl: nur die Werte tauschen, damit der Swiper beim Tippen nicht neu aufgebaut wird.
    var alt = this.eintraege;
    if (alt.length !== e.length) { this.eintraege = e; if (this.seite) this.gehe(this.seite); return; }
    for (var j = 0; j < e.length; j++) { alt[j].b = e[j].b; alt[j].z = e[j].z; alt[j].n = e[j].n; alt[j].a = e[j].a; }
  },
  /** Stelle der gewaehlten Sportart; nicht (mehr) in der Liste = der Standard vorn. */
  sportNr(l) { for (var i = 0; i < l.length; i++) if (l[i].id === R.auswahl.sport) return i; return 0; },
  /** Weiterschalten im Kreis wie Watch 5; beim Standard wird die Wahl geloescht (gilt bis die App schliesst, nicht gespeichert). */
  sport() {
    var l = this.sports, n = (this.sportNr(l) + 1) % l.length;
    R.auswahl.sport = n ? l[n].id : null; this.liste();
  },
  // Getippt wird immer die sichtbare Seite (ohne Parameter aus dem for — auf Lite ungeprueft).
  tippen() { var x = this.eintraege[this.seite - 1]; if (x && x.a && this[x.a]) this[x.a](); },
  aendern(fn) { fn(R.auswahl); R.auswahlAnwenden(); this.liste(); },
  alarm() { this.aendern(function (a) { a.alarm = !a.alarm; }); },
  quelle() { this.aendern(function (a) { a.quelle = a.quelle === "foil" ? "manual" : "foil"; }); },
  foil() { this.aendern(function (a) { W.naechstesFoil(a, R.konfig); }); },
  layouts() { this.aendern(function (a) { a.layouts = W.dreistufig(a.layouts); }); },
  sperre() { this.aendern(function (a) { a.sperre = W.dreistufig(a.sperre); }); },
  start() { this.aendern(function (a) { a.start = W.dreistufig(a.start); }); },
  direkt() { if (R.direkt) { R.direkt.tippen(); this.liste(); } }
};
