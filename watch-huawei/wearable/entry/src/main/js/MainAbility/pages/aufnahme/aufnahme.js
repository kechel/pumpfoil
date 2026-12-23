/*
 * Aufnahmeseite (seit 1.0.12 getrennt von der Startseite). Logik in common/recorder.js; hier nur Anzeige und Bedienung,
 * Ablauf wie Zepp/Wear/Apple: Pause/Fortsetzen und STOPP lang druecken oder zweimal tippen (Profil stopMode „press": ein
 * Tipp), Verwerfen zweimal tippen. Krone und Finger blaettern beide den sichtbaren Swiper.
 */
import router from "@system.router";
import vibrator from "@system.vibrator";
import device from "@system.device";
import Z from "../../common/anzeige.js";
import S from "../../common/seiten.js";
import M from "../../common/maler.js";
import { P2pClient, Message, Builder } from "../../wearengine/wearengine.js";

var R = null;
// Eigene Layouts: nach so vielen Bildern wird die Leinwand neu angelegt. Lite sammelt alle Zeichenbefehle (kein Loeschen),
// ohne Neuanlage wurde jedes Bild langsamer; jede Neuanlage verliert in der Engine ~80 Byte JS-Heap, also nicht jedes Mal.
var BILDER = 20;

export default {
  // ix = Vorgabe an den Swiper, `seite` (nicht gebunden) = wo er steht (s. index.js)
  data: { seiten: [], ix: 0, zeit: "", strecke: "", info: "", tPause: "", tWeg: "", tStopp: "",
    gesperrt: false, hinweisDa: false, tSperre: "" },
  onInit() {
    this.seite = 2; this.n = 0; this.bilder = []; this.reihum = 0;
    this.zustandVorher = ""; this.wegScharf = false; this.scharf = "";
    R = Z.recorder();
    if (!R) return;
    this.dw = 466; this.dh = 466; this.lite = true; this.rund = true;
    this.tx = R.seitenTx; this.mahnVorher = R.mahnung;
    if (!R.seitenTexte) R.seitenTexte = {};
    R.seitenTexte.paused = this.tx.paused;
    this.tSperre = this.tx.lockHold;
    var t = this;
    device.getInfo({ success: function (d) {
      if (d.windowWidth > 0) { t.dw = d.windowWidth; t.dh = d.windowHeight; }
      t.lite = d.deviceType !== "wearable";
      // Form fuer die Rand-Grafik: screenShape (rect|circle), sonst aus dem Seitenverhaeltnis
      t.rund = d.screenShape ? d.screenShape !== "rect" : d.windowWidth === d.windowHeight;
    } });
    this.startUhr = setTimeout(function () { t.los(); }, 30);
  },
  los() {
    var t = this;
    if (R.modus === "bereit") this.ausfuehren("start");
    if (R.sperreAn()) this.gesperrt = true;   // wie Zepp: sperrt gleich beim Start
    this.letzteBedienung = Date.now();
    this.zeigen();
    this.kroneFokus();
    this.weUhr = setTimeout(function () { R.init({ P2pClient: P2pClient, Message: Message, Builder: Builder }); }, 1000);
    this.takt = setInterval(function () { t.zeigen(); }, 1000);
  },
  onDestroy() {
    clearInterval(this.takt); clearTimeout(this.weUhr);
    clearTimeout(this.startUhr); clearTimeout(this.scharfUhr); clearTimeout(this.wegUhr); clearTimeout(this.hinweisUhr); clearTimeout(this.nachUhr);
    if (R) { if (this.weg) R.init(null); else R.ende(); }
  },
  // --- Krone -----------------------------------------------------------------------------------
  onShow() { this.kroneFokus(); },
  onHide() { try { this.$refs.blaetter.rotation({ focus: false }); } catch (e) { /* ohne Krone */ } },
  kroneFokus() { try { this.$refs.blaetter.rotation({ focus: true }); } catch (e) { if (R) R.logEinmal("Krone: " + e); } },
  /** Der Swiper steht (Krone oder Finger); kommt auch, wenn er auf dieselbe Seite zurueckfaellt. */
  blatt(e) {
    if (!e) return;
    this.letzteBedienung = Date.now();
    if (e.index === this.seite) return;
    this.seite = e.index;
    R.logEinmal("Blaettern Aufnahme geht");
    this.zeigen();
  },
  gehe(n) { this.ix = n ? 0 : 1; this.ix = n; this.seite = n; },
  wischen(e) {
    if (e && e.direction === "right" && !this.gesperrt) this.gehe(1);
  },
  nichts() {},
  // --- Anzeige ------------------------------------------------------------------------------------
  zeigen() {
    if (this.weg) return;
    try { this.zeigenRoh(); } catch (e) { this.info = "zeigen: " + e; R.logEinmal("zeigen: " + e); }
  },
  zeigenRoh() {
    if (R.modus === "bereit") return;
    var vorn = R.takt();   // Lauf begonnen/beendet -> erste Datenseite (wie Zepp)
    var c = R.seitenKontext(), ring = S.ring(c.k, c.zustand);
    // Pause <-> Fahrt: auf die erste Datenseite des neuen Zustands (wie Zepp/Wear)
    if (c.zustand !== this.zustandVorher) {
      if (this.zustandVorher === "p" || c.zustand === "p" || !this.zustandVorher) vorn = true;
      this.zustandVorher = c.zustand;
      this.alleNeu = true;
    }
    this.bauen(ring);
    if (vorn) this.gehe(2);
    // Pause-Erinnerung (recorder.js, vibriert selbst): auf die Aktionsseite mit „Fortsetzen"
    if (R.mahnung !== this.mahnVorher) { this.mahnVorher = R.mahnung; if (c.zustand === "p" && R.mahnung > 0) this.gehe(0); }
    this.texte();
    this.sperreTakt();
    // Sichtbare Seite jede Sekunde, die uebrigen alle 5 s reihum: beim Drehen steht auf jeder schon etwas
    var i = this.seite - 2; this.sek = (this.sek || 0) + 1;
    if (i >= 0 && i < this.n) this.malen(i, ring, c);
    if (this.alleNeu) { this.alleNeu = false; this.reihum = 0; this.nachmalen(); return; }
    if (this.sek % 5) return;
    this.reihum = (this.reihum + 1) % this.n;
    if (this.reihum !== i) this.malen(this.reihum, ring, c);
  },
  /** Nach einem Umbau die uebrigen Datenseiten nacheinander fuellen, ohne den Tipp davor aufzuhalten. */
  nachmalen() {
    var t = this;
    clearTimeout(this.nachUhr);
    this.nachUhr = setTimeout(function () {
      if (t.weg || t.reihum >= t.n || R.modus === "bereit") return;
      try { var c = R.seitenKontext(), r = S.ring(c.k, c.zustand); if (t.reihum !== t.seite - 2 && r.length === t.n) t.malen(t.reihum, r, c); }
      catch (e) { R.logEinmal("nachmalen: " + e); }
      t.reihum++; t.nachmalen();
    }, 40);
  },
  /** Seitenfolge neu anlegen, wenn sich Anzahl oder Art der Datenseiten geaendert haben. */
  bauen(ring) {
    var n = ring.length, l = [{ t: "a" }, { t: "s" }], muster = "";
    for (var i = 0; i < n; i++) {
      var d = ring[i] && ring[i][0] === 1;   // eigenes Layout
      muster += d ? "d" : "k";
      l.push(d ? { t: "d", r: "l" + i, an: true } : { t: "k", k: "", n: n > 1 ? (i + 1) + "/" + n : "",
        w1: "", f1: "", c1: "#ffffff", w2: "", f2: "", c2: "#ffffff", w3: "", f3: "", c3: "#ffffff" });
    }
    if (muster === this.muster) return;
    l.push({ t: "s" }, { t: "a" });
    this.muster = muster; this.n = n; this.bilder = []; this.alleNeu = true;
    this.seiten = l;
    this.gehe(this.seite > n + 3 ? 2 : this.seite);
  },
  texte() {
    var z = Z.zustand(R), tx = this.tx, p = z.modus === "pause", sc = this.scharf;
    this.halten = R.konfig.stopMode !== "press";
    this.zeit = Z.zeitText(z.ms);   // „Pausiert" sagt schon der Knopf „Fortsetzen"; schmal war beides zu breit
    this.strecke = (z.m / 1000).toFixed(2) + " km";
    this.tPause = (p ? tx.resume : tx.pause) + (sc === "pause" ? "?" : "");
    this.tStopp = tx.stop + (sc === "stopp" ? "?" : "");
    this.tWeg = tx.discard + (this.wegScharf ? "?" : "");
    this.info = Z.infoZeile(R, z, tx);
  },
  feldText(k) { var x = R.seitenTexte; return x[k] || (x[k] = this.$t("strings.f_" + k)); },
  malen(i, ring, c) {
    var t = this, item = this.seiten[i + 2];
    if (!item) return;
    var ctx = { dw: this.dw, dh: this.dh, rund: this.rund, s: c.s, el: c.el, k: c.k,
      jetzt: new Date(), pausiert: c.pausiert, idx: i, anzahl: this.n, t: function (k) { return t.feldText(k); } };
    if (item.t === "k") {
      item.k = c.pausiert ? this.tx.paused : "";
      for (var j = 1; j < 4; j++) {
        var f = S.klassikFeld(ring[i][j], ctx);
        item["w" + j] = f[0]; item["f" + j] = f[1]; item["c" + j] = f[2];
      }
      return;
    }
    if ((this.bilder[i] = (this.bilder[i] || 0) + 1) > BILDER) { this.bilder[i] = 1; item.an = false; item.an = true; }
    var el = this.$refs[item.r];
    if (!el) return;
    M.malen(el.getContext("2d"), S.layout(ring[i], ctx), this.lite);
  },
  // --- Touch-Sperre wie Zepp (Profil waterLock „on"): bei Start gesperrt, nach 10 s ohne Bedienung wieder ---------
  sperreTakt() {
    if (!R.sperreAn()) { this.gesperrt = false; return; }
    if (!this.gesperrt && Date.now() - this.letzteBedienung > 10000) this.gesperrt = true;
  },
  hinweis() {
    var t = this;
    this.hinweisDa = true;
    clearTimeout(this.hinweisUhr);
    this.hinweisUhr = setTimeout(function () { t.hinweisDa = false; }, 3000);
  },
  entsperren() {
    this.gesperrt = false; this.hinweisDa = false; this.letzteBedienung = Date.now();
    try { vibrator.vibrate({ mode: "short" }); } catch (e) { /* ohne Vibrator */ }
  },
  // --- Knoepfe ------------------------------------------------------------------------------------
  pauseAktion() { return R.modus === "pause" ? "weiter" : "pause"; },
  /** Lang gedrueckt (System, ~1 s). */
  lang(aktion) { if (!this.weg && Date.now() - (this.aktionZeit || 0) > 800) this.ausfuehren(aktion); },
  pauseLang() { this.lang(this.pauseAktion()); },
  stoppLang() { this.lang("stopp"); },
  /** Tippen (AppGallery 01.12.2026: „clicking STOP has no response"): erster Tipp macht scharf
   *  („STOPP?"), zweiter binnen 4 s loest aus — wie Verwerfen. Profil „press": ein Tipp genuegt. */
  tipp(art, aktion) {
    // Kurz nach einer Aktion nichts tun (Loslassen nach langem Druecken)
    if (this.weg || Date.now() - (this.aktionZeit || 0) < 800) return;
    this.letzteBedienung = Date.now();
    clearTimeout(this.scharfUhr);
    if (!this.halten || this.scharf === art) { this.scharf = ""; this.ausfuehren(aktion); return; }
    var t = this;
    this.scharf = art;
    this.scharfUhr = setTimeout(function () { t.scharf = ""; t.texte(); }, 4000);
    this.texte();
  },
  pauseTipp() { this.tipp("pause", this.pauseAktion()); },
  stoppTipp() { this.tipp("stopp", "stopp"); },
  verwerfenTipp() {
    var t = this;
    if (this.weg) return;
    clearTimeout(this.wegUhr); this.letzteBedienung = Date.now();
    if (this.wegScharf) { this.wegScharf = false; this.ausfuehren("verwerfen"); return; }
    this.wegScharf = true;
    this.wegUhr = setTimeout(function () { t.wegScharf = false; t.texte(); }, 4000);
    this.texte();
  },
  ausfuehren(aktion) {
    try { vibrator.vibrate({ mode: "short" }); } catch (e) { /* ohne Vibrator */ }
    this.aktionZeit = Date.now(); this.scharf = "";
    try { R[aktion](); } catch (e) { R.meldung = aktion + ": " + e; R.log(R.meldung); }
    if (R.modus !== "bereit") { if (aktion !== "start") this.zeigen(); return; }
    // Hier auch bei gescheitertem Start: zurueck, die Startseite zeigt R.meldung
    // Verwerfen: keine Zusammenfassung (wie Zepp/Wear)
    R.zeigeFertig = aktion === "stopp";
    this.weg = true;
    router.replace({ uri: "pages/index/index" });
  }
};
