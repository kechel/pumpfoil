/*
 * Die eine Seite des Recorders. Logik in common/recorder.js + common/kern.js; hier nur Anzeige und
 * Bedienung — im Ablauf wie Zepp/Wear/Apple (Jan, 08.10.2026): START tippen; Pause/Fortsetzen und
 * STOPP 2 s halten (Profil stopMode „press": tippen); Verwerfen zweimal tippen.
 */
import app from "@system.app";
import router from "@system.router";
import vibrator from "@system.vibrator";
import device from "@system.device";
import S from "../../common/seiten.js";
// Wear Engine im Seiten-Buendel, an den Recorder durchgereicht (s. recorder.js WE). sim.sh tauscht diese
// Zeile im Simulator gegen die Attrappe.
import { P2pClient, Message, Builder } from "../../wearengine/wearengine.js";

// Der Recorder steckt im app.js-Buendel (s. dort, Grund: 48 KB Uebersetzungs-Heap je Buendel).
// Gesetzt in onInit (dann steht das App-Objekt sicher).
var R = null;

// Feldbeschriftungen (Schluessel wie seiten.js feld) aus den i18n-Dateien.

// 1,5 s (AppGallery-Pruefung 18.11.2026 auf GT 6/Fit 5: „does not respond after you touch the stop button for 2 seconds"
// — wer „2 s" haelt, laesst oft knapp davor los, und auf echter Uhr kam das System-longpress nicht an). Die Beschriftung
// bleibt „2 s"; ausgeloest wird etwas frueher, damit ein knappes Halten sicher reicht.
var HALTEN_MS = 1500;

/** Recorder aus dem app.js-Buendel: Lite gibt per getApp() nur dessen `data` heraus (Simulator 08.10.2026). */
function holeRecorder() {
  try { var a = getApp(); return (a && a.data && a.data.R) || (a && a.R) || null; }
  catch (e) { console.error("PF getApp: " + e); return null; }
}

function zeitText(ms) {
  var s = Math.floor(ms / 1000);
  var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return (h > 0 ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (r < 10 ? "0" : "") + r;
}

// Seitenfolge waehrend der Aufnahme (wie Zepp): 0 Aktion, 1 STOPP, 2 … n+1 Daten, n+2 STOPP, n+3 Aktion.
function art(p, gesamt) {
  if (p === 0 || p === gesamt - 1) return "aktion";
  if (p === 1 || p === gesamt - 2) return "stopp";
  return "daten";
}

export default {
  data: {
    ansicht: "bereit", zeit: "", strecke: "", info: "", balken: 0, balkenZeigen: false,
    halten: true, kroneWerte: [], kroneStand: 0, tStart: "", tPause: "", tWeg: "", tStopp: "", tFertig: "", fZeit: "", fStrecke: "", fLaeufe: ""
  },
  onInit() {
    R = holeRecorder();
    if (!R) {
      // Ohne Recorder nichts weiter starten, aber SAGEN warum (Infozeile + Log), statt still leer zu bleiben.
      this.info = "Kein Recorder";
      return;
    }
    // Texte einmal holen (jedes $t kostet auf der Uhr), Displaygroesse fuer die Promille-Koordinaten.
    // Texte einmal je App-Lauf (am Recorder gemerkt): die Seite wird bei jedem Wechsel zu den Einstellungen neu
    // gebaut, und jedes $t kostet (AppGallery 23.11.2026: Start ~3 s, Wechsel zaeh). Feldtexte erst beim Zeichnen.
    // Vor dem ersten Bild nur „START" (AppGallery 07.12.2026: Start > 1 s); die uebrigen 15 Texte in weiter2.
    this.tStart = R.seitenTx ? R.seitenTx.start : this.$t("strings.start");
    // Start (AppGallery 01.12.2026: „delay of more than one second when launching"): onInit legt nur Texte und START
    // an; Geraeteinfo, Recorder-Start und erste Anzeige erst nach dem ersten Bild.
    var t0 = this;
    this.startUhr = setTimeout(function () { t0.weiter2(); }, 30);
  },
  weiter2() {
    if (!R.seitenTx) {
      var keys = ["start", "pause", "resume", "stop", "holding", "discard", "discarded", "paused", "errors",
        "gpsWait", "openPhone", "allSent", "noAccel", "done", "lock", "lockHold"];
      R.seitenTx = {};
      for (var j = 0; j < keys.length; j++) R.seitenTx[keys[j]] = this.$t("strings." + keys[j]);
      R.seitenTexte = { paused: R.seitenTx.paused };
    }
    this.tx = R.seitenTx; this.tFertig = this.tx.done;
    // Krone erst nach dem ersten Bild (AppGallery 07.12.2026: Start > 1 s) und mit 21 statt 61 Zeilen; s. krone().
    // kroneStand beginnt bei 0 und wird NACH der Liste 10: Lite verwirft `selected`, solange die Liste leer ist, und
    // meldet gleiche Werte nicht weiter. 1.0.10/1.0.11 (10 -> 10) standen deshalb auf 0, die erste Raste je Seite lief
    // verkehrt herum (test/krone.test.mjs).
    var w = []; for (var k = 0; k <= 20; k++) w.push("" + k);
    this.kroneWerte = w; this.kroneStand = 10; this.kAlt = 10;
    this.dw = 466; this.dh = 466; this.lite = true;
    this.seite = 2; this.zustandVorher = ""; this.haltAktion = ""; this.wegScharf = false; this.mahnVorher = R ? R.mahnung : 0;
    var that0 = this;
    device.getInfo({ success: function (d) {
      if (d.windowWidth > 0) { that0.dw = d.windowWidth; that0.dh = d.windowHeight; }
      that0.lite = d.deviceType !== "wearable";
      // Form fuer die Rand-Grafik: screenShape (rect|circle), sonst aus dem Seitenverhaeltnis
      that0.rund = d.screenShape ? d.screenShape !== "rect" : d.windowWidth === d.windowHeight;
    } });
    // Scheitert der Start (z. B. ein Systemmodul fehlt), die Meldung auf die Uhr statt einer schwarzen Seite.
    // Wear Engine 1 s nach dem Aufbau (Jan, 23.11.2026: Start/Seitenwechsel zaeh): zuerst init ohne Wear Engine
    // (Dateien laden), die Uhr zeigt sofort; dann init mit Wear Engine, das setzt nur WE. Die Einstellungsseite
    // macht dasselbe — die Uebertragung laeuft auf jeder Seite, Luecke nur waehrend des Wechsels.
    try { R.init(null); } catch (e) { this.startFehler = "init: " + e; }
    this.weUhr = setTimeout(function () { R.init({ P2pClient: P2pClient, Message: Message, Builder: Builder }); }, 1000);
    var that = this;
    this.takt = setInterval(function () { that.zeigen(); }, 1000);
    this.zeigen();
  },
  onDestroy() {
    clearInterval(this.takt); clearTimeout(this.weUhr); clearTimeout(this.startUhr); clearTimeout(this.bu);
    // Zu den Einstellungen: nur die Wear Engine der Seite loesen (init mit null), GPS und Bildschirm laufen weiter —
    // R.ende schaltete sie ab und beim Zurueckkommen wieder an.
    if (R) { if (this.zuAuswahl) R.init(null); else R.ende(); }
  },
  // Fehler beim Anzeigen sichtbar machen (Infozeile + Log), jede Sekunde neu — nie stumm.
  zeigen() {
    var vorher = this.ansicht;
    try { this.zeigenRoh(); } catch (e) { this.info = "zeigen: " + e; }
    // Anzeige umgebaut: Krone sicherheitshalber neu fokussieren (sonst ging sie nach dem Umschalten evtl. verloren)
    if (this.ansicht !== vorher) this.kroneFokus();
  },
  /** Nach Wischen/Krone (AppGallery 01.12.2026: schnelles Hoch/Runter flackerte, STOP reagierte danach nicht): sofort
   *  einmal nach 80 ms zeichnen, egal wie viele Gesten bis dahin kamen — statt eine volle Seite je Geste. */
  zeigenBald() {
    // Erste Geste sofort zeichnen (AppGallery 07.12.2026: Wischen „delayed and laggy"), weitere binnen 150 ms gebuendelt
    var t = this, j = Date.now();
    if (j - (this.gz || 0) > 150) { this.gz = j; this.zeigen(); }
    else if (!this.bu) this.bu = setTimeout(function () { t.bu = 0; t.gz = Date.now(); t.zeigen(); }, 80);
  },
  zeigenRoh() {
    if (R.takt()) this.seite = 2;   // Lauf begonnen/beendet -> erste Datenseite (wie Zepp)
    if (R.leerlauf()) {   // Auto-Start (Profil), wie Zepp
      this.seite = 2; this.zeigeFertig = false;
      if (R.sperreAn()) this.gesperrt = true;
    }
    var z = R.zustand(), tx = this.tx;
    var pausiert = z.modus === "pause";
    this.zeit = (pausiert ? tx.paused + " " : "") + zeitText(z.ms);
    this.strecke = (z.m / 1000).toFixed(2) + " km";
    this.halten = R.konfig.stopMode !== "press";
    var zwei = this.halten ? " · 2 s" : "";
    var pa = this.haltAktion;
    var sc = this.scharf;
    this.tPause = pa === "pause" || pa === "weiter" ? tx.holding : (pausiert ? tx.resume : tx.pause) + (sc === "pause" ? "?" : zwei);
    this.tStopp = pa === "stopp" ? tx.holding : tx.stop + (sc === "stopp" ? "?" : zwei);
    this.tWeg = this.wegScharf ? tx.discard + "?" : tx.discard;
    // Infozeile baut der Recorder (app.js-Buendel — die Seite liegt nah an 48 KB).
    this.info = this.startFehler || (this.sperrHinweis ? tx.lock + " · " + tx.lockHold : R.infoZeile(z, tx));
    this.sperreTakt(z.modus);
    // Balken nur ausserhalb der Aufnahme: waehrend der Fahrt gehen die Chunks laufend raus und
    // der Balken zappelte zwischen 1/2 und 2/2 — die Zahl in der Zeile reicht dort.
    // Waehrend des Haltens zeigt derselbe Balken den Fortschritt (Jan, 23.11.2026: Halte-Animation fehlte).
    if (this.haltAktion) { this.balkenZeigen = true; return this.seiten(); }
    this.balkenZeigen = z.modus === "bereit" && z.offen > 0 && z.plan.gesamt > 0;
    this.balken = z.plan.gesamt > 0 ? Math.floor(100 * z.plan.fertig / z.plan.gesamt) : 0;
    this.seiten();
  },
  /** Welche Seite der Folge gerade steht; Datenseiten zeichnen. */
  seiten() {
    if (R.modus === "bereit") {
      this.ansicht = this.zeigeFertig && R.letzte ? "fertig" : "bereit";
      if (this.ansicht === "fertig") {
        var l = R.letzte;
        // Strecke gross, Schnitt + Laeufe klein darunter (zusammen war die Zeile zu breit, 08.10.2026)
        this.fZeit = zeitText(l.ms); this.fStrecke = l.km; this.fLaeufe = l.kmh + " · " + l.laeufe + " " + this.feldText("runs");
      }
      this.seite = 2; this.zustandVorher = "";
      return;
    }
    var c = R.seitenKontext();
    // Pause <-> Fahrt: auf die erste Datenseite des neuen Zustands (wie Zepp/Wear).
    if (c.zustand !== this.zustandVorher) {
      if (this.zustandVorher === "p" || c.zustand === "p") this.seite = 2;
      this.zustandVorher = c.zustand;
    }
    // Pause-Erinnerung (recorder.js pauseMahnen, vibriert selbst): auf die Aktionsseite mit „Fortsetzen"
    if (R.mahnung !== this.mahnVorher) { this.mahnVorher = R.mahnung; if (c.zustand === "p" && R.mahnung > 0) this.seite = 0; }
    var ring = S.ring(c.k, c.zustand);
    var gesamt = ring.length + 4;
    if (this.seite > gesamt - 1) this.seite = gesamt - 1;
    if (this.seite < 0) this.seite = 0;
    this.ansicht = art(this.seite, gesamt);
    if (this.ansicht !== "daten") return;
    var that = this;
    var ctx = { dw: this.dw, dh: this.dh, rund: this.rund !== false, s: c.s, el: c.el, k: c.k, jetzt: new Date(), pausiert: c.pausiert,
      idx: this.seite - 2, anzahl: ring.length, t: function (k) { return that.feldText(k); } };
    var b = S.zeichne(ring[this.seite - 2], ctx);
    // Touch-Sperre: gelber Strich ganz unten; Text nur beim Antippen, auf schwarzem Band (lag sonst ueber Feld 3)
    var w = this.dw, h = this.dh, z = this.sperrHinweis;
    if (this.gesperrt) b.push({ k: "r", x: z ? 0 : w * 0.4, y: h * (z ? 0.78 : 0.94), w: z ? w : w * 0.2, h: z ? h * 0.16 : 6, c: z ? "#000" : "#fbbf24" },
      { k: "t", x: w / 2, y: h * 0.86, s: 30, c: "#fbbf24", a: "c", txt: z ? this.tx.lockHold : "", b: false });
    this.malen(b);
  },
  feldText(k) { var x = R.seitenTexte; return x[k] || (x[k] = this.$t("strings.f_" + k)); },
  /** Zeichenbefehle ausfuehren — der Zeichner liegt im app.js-Buendel (common/maler.js), die Seite ist knapp. */
  malen(befehle) {
    // Kein Gleiten mehr (AppGallery 26.11.2026, GT 6/Fit 5: Wischen verzoegert, eckig manchmal ohne Reaktion): es
    // zeichnete je Wisch sieben volle Seiten im 40-ms-Takt, waehrenddessen nahm die Uhr keine Gesten an.
    var el = this.$refs.leinwand;
    if (el) R.malen(el.getContext("2d"), befehle, this.lite);
  },
  // --- Bedienung -----------------------------------------------------------------------------
  /** Zusammenfassung schliessen (FERTIG tippen oder rechts wischen, wie Wear SavedScreen). */
  fertig() { this.zeigeFertig = false; this.zeigen(); },
  // --- Touch-Sperre wie Zepp (Profil waterLock „on"): bei Start gesperrt, nach 10 s ohne Bedienung wieder.
  // Gesperrt tut Tippen/Wischen nichts ausser einem Hinweis; langes Halten (irgendwo) entsperrt.
  sperreTakt(modus) {
    if (modus === "bereit") { this.gesperrt = false; this.sperrHinweis = false; return; }
    if (!R.sperreAn() || this.gesperrt) return;
    if (Date.now() - (this.letzteBedienung || 0) > 10000) this.gesperrt = true;
  },
  /** true = gesperrt, die Bedienung wird geschluckt (und erklaert). */
  sperre() {
    if (!this.gesperrt) { this.letzteBedienung = Date.now(); return false; }
    var that = this;
    this.sperrHinweis = true;
    clearTimeout(this.hinweisUhr);
    this.hinweisUhr = setTimeout(function () { that.sperrHinweis = false; that.zeigen(); }, 3000);
    this.zeigen();
    return true;
  },
  entsperren() {
    if (!this.gesperrt) return;
    this.gesperrt = false; this.sperrHinweis = false; this.letzteBedienung = Date.now();
    try { vibrator.vibrate({ mode: "short" }); } catch (e) { /* ohne Vibrator */ }
    this.zeigen();
  },
  seiteTipp() { this.sperre(); },
  starten() {
    if (R.modus !== "bereit") return;
    this.zeigeFertig = false;
    this.seite = 2;
    this.ausfuehren("start");
    if (R.sperreAn()) this.gesperrt = true;   // wie Zepp: sperrt gleich beim Start
  },
  /** 2 s halten (Pause/Fortsetzen, STOPP). Der Knopf zeigt „Halten …", bis es ausloest. */
  halteStart(aktion) {
    var that = this;
    clearTimeout(this.haltUhr);
    this.haltAktion = aktion;
    var seit = Date.now();
    this.balken = 0;
    this.zeigen();
    clearInterval(this.haltTakt);
    this.haltTakt = setInterval(function () { that.balken = Math.min(100, (Date.now() - seit) * 100 / HALTEN_MS | 0); }, 100);
    this.haltUhr = setTimeout(function () { clearInterval(that.haltTakt); that.haltAktion = ""; that.ausfuehren(aktion); }, HALTEN_MS);
  },
  pauseAktion() { return R.modus === "pause" ? "weiter" : "pause"; },
  /** Tippen auf einen Halte-Knopf (AppGallery 01.12.2026: „clicking STOP has no response"): erster Tipp macht scharf
   *  („STOPP?"), zweiter binnen 4 s loest aus — wie Verwerfen. Halten (2 s) geht weiter direkt. */
  halteTipp(art) {
    // Loslassen nach Halten/longpress schickt evtl. noch ein click: kurz nach einer Aktion nichts scharf machen
    if (R.modus === "bereit" || Date.now() - (this.aktionZeit || 0) < 800 || this.sperre()) return;
    if (this.haltAktion) this.loslassen();   // kurzer Tipp: das angefangene Halten abbrechen
    var that = this;
    clearTimeout(this.scharfUhr);
    if (this.scharf === art) { this.scharf = ""; this.ausfuehren(art === "stopp" ? "stopp" : this.pauseAktion()); return; }
    this.scharf = art;
    this.scharfUhr = setTimeout(function () { that.scharf = ""; that.zeigen(); }, 4000);
    this.zeigen();
  },

  pauseHalten() { if (!this.sperre()) this.halteStart(this.pauseAktion()); },
  stoppHalten() { if (!this.sperre()) this.halteStart("stopp"); },
  loslassen() {
    clearTimeout(this.haltUhr); clearInterval(this.haltTakt);
    this.haltAktion = "";
    this.zeigen();
  },
  // LONGPRESS ALS ERSATZ (08.10.2026, Simulator): touchstart/touchend kamen dort unzuverlaessig an
  // (touchend sofort), longpress dagegen sicher. Laeuft das 2-s-Halten (Touch kam an), zaehlt nur das;
  // sonst loest das System-longpress (~1 s) die Aktion aus. Ein Aermelstreifer loest nichts aus.
  lang(aktion) {
    if (this.gesperrt) { this.entsperren(); return; }   // gesperrt: langes Halten heisst entsperren
    if (this.haltAktion) return;
    this.ausfuehren(aktion);
  },
  pauseLang() { this.lang(this.pauseAktion()); },
  stoppLang() { this.lang("stopp"); },
  // Profil stopMode „press": ein Tipp genuegt (wie die anderen Uhren); sonst Tippen = scharf machen (halteTipp).
  pauseTipp() { if (this.halten) this.halteTipp("pause"); else if (!this.sperre()) this.ausfuehren(this.pauseAktion()); },
  stoppTipp() { if (this.halten) this.halteTipp("stopp"); else if (!this.sperre()) this.ausfuehren("stopp"); },
  /** Verwerfen wie Zepp: erster Tipp macht scharf („Verwerfen?"), zweiter binnen 4 s verwirft. */
  verwerfenTipp() {
    if (this.sperre()) return;
    var that = this;
    clearTimeout(this.wegUhr);
    if (this.wegScharf) { this.wegScharf = false; this.ausfuehren("verwerfen"); return; }
    this.wegScharf = true;
    this.wegUhr = setTimeout(function () { that.wegScharf = false; that.zeigen(); }, 4000);
    this.zeigen();
  },
  ausfuehren(aktion) {
    // Rumpeln darf die Aktion nie verhindern (im Simulator/auf manchen Uhren evtl. ohne Vibrator).
    try { vibrator.vibrate({ mode: "short" }); } catch (e) { /* ohne Vibrator */ }
    this.aktionZeit = Date.now(); this.scharf = "";
    try { R[aktion](); } catch (e) { this.startFehler = aktion + ": " + e; }
    if (aktion === "stopp") this.zeigeFertig = true;   // Verwerfen: keine Zusammenfassung (wie Zepp/Wear)
    this.zeigen();
  },
  // --- Krone (s. index.hml): jeder Rastschritt des picker-view.
  onShow() { this.kroneFokus(); },
  kroneFokus() { try { this.$refs.krone.rotation({ focus: true }); } catch (e) { /* ohne Krone */ } },
  krone(e) {
    // d = Drehung der Krone, bleibt neu - alt (Jan, 23.12.2026: nicht mehr anfassen). Gedreht ist ab 1.0.12 die ANZEIGE:
    // d > 0 = eine Seite zurueck (Inhalt laeuft nach unten), d < 0 = weiter. „opposite" kam zu 1.0.9 (Anzeige andersherum)
    // und zu 1.0.10/1.0.11 (Startwert-Fehler, s. weiter2). Gebundener Wert aendert sich nur zum Zuruecksetzen an die Mitte.
    var neu = e ? e.newSelected : 10, d = neu - this.kAlt;
    this.kAlt = neu;
    if (neu <= 3 || neu >= 17) { this.kroneStand = this.kroneStand === 10 ? 11 : 10; this.kAlt = this.kroneStand; }
    if (!d) return;
    // Mehrere Rasten in einem Ereignis (schnell gedreht) zaehlen auch mehrfach, hoechstens 3 Seiten
    var n = Math.min(3, d > 0 ? d : -d);
    if (R.modus === "bereit") { this.wischen({ direction: d > 0 ? "down" : "up" }); return; }
    // Die Krone ist kein Touch: die Touch-Sperre (Wasser) gilt fuer sie nicht
    this.letzteBedienung = Date.now();
    this.seite += d > 0 ? -n : n;
    this.zeigenBald();
  },
  wischen(e) {
    var d = e && e.direction;
    if (R.modus === "bereit") {
      // Nach rechts wischen beendet die App (AppGallery verlangt das) — nur ausserhalb einer Aufnahme.
      // Steht die Zusammenfassung, schliesst es erst diese. Hoch = Einstellungen (wie Zepp-Seite 4/4).
      if (d === "right") { if (this.zeigeFertig) this.fertig(); else app.terminate(); }
      else if (d === "up" && !this.zeigeFertig) { this.zuAuswahl = true; router.replace({ uri: "pages/auswahl/auswahl" }); }
      return;
    }
    if (this.sperre()) return;
    // Hoch = weiter, runter = zurueck, ohne Umlauf (wie Zepp). Rechts = zur STOPP-Seite (wie Zepp BACK).
    if (d === "up") this.seite++;
    else if (d === "down") this.seite--;
    else if (d === "right") this.seite = 1;
    else return;
    this.zeigenBald();
  }
};
