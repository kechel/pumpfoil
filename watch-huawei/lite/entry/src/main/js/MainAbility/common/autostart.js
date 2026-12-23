/*
 * Auto-Start im Bereit-Zustand (Profil „autoStart" oder Wahl auf der Uhr). Im Buendel der Startseite, nicht in app.js
 * (dort ist kein Platz mehr); gestartet wird dann auf der Aufnahmeseite.
 */
import geolocation from "@system.geolocation";

/**
 * Auto-Start wie Zepp (AUTOSTART_SPEED 7 km/h, AUTOSTART_TICKS 3): drei Fixe in Folge schneller als
 * 7 km/h -> starten. Die Lite-API hat kein Speed-Feld, also aus Weg/Zeit zweier Fixe. Ein Fix mit mehr
 * als 5 s Abstand oder ein Sprung ueber 30 m/s (kein Fahrer) setzt den Zaehler zurueck.
 */
var AUTOSTART_MPS = 7 / 3.6, AUTOSTART_TICKS = 3;
/** meter = Abstandsfunktion (kern.meter), hereingereicht: kern.js liegt im app.js-Buendel. */
function AutoStart(meter) { this.meter = meter; this.letzter = null; this.ticks = 0; }
/** true = jetzt starten. */
AutoStart.prototype.fix = function (lat, lon, tMs) {
  var p = this.letzter;
  this.letzter = [lat, lon, tMs];
  if (!p) return false;
  var dt = (tMs - p[2]) / 1000;
  var v = dt > 0 ? this.meter(p[0], p[1], lat, lon) / dt : 0;
  if (dt > 0 && dt <= 5 && v > AUTOSTART_MPS && v < 30) {
    this.ticks++;
    return this.ticks >= AUTOSTART_TICKS;
  }
  this.ticks = 0;
  return false;
};

var an = null, los = false;
/** GPS der Vorstufe aus (Start, Wechsel, abgeschaltet). */
function aus() { if (an) { try { geolocation.unsubscribe(); } catch (e) { /* war nicht an */ } } an = null; los = false; }
/** Einmal je Sekunde von der Startseite; true = jetzt aufnehmen. GPS laeuft dafuer nur, wenn Auto-Start gewollt ist (Akku). */
function pruefe(R) {
  if (!(R.auswahl.start === null ? R.konfig.autoStart : R.auswahl.start)) { aus(); return false; }
  if (!an) {
    an = new AutoStart(R.meter);
    try {
      geolocation.subscribe({
        coordType: "wgs84",
        success: function (g) { if ((g.latitude || g.longitude) && an && an.fix(g.latitude, g.longitude, g.time || Date.now())) los = true; },
        fail: function (d, code) { R.logEinmal("GPS Auto-Start " + code); }
      });
    } catch (e) { R.logEinmal("GPS Auto-Start " + e); }
  }
  if (!los) return false;
  aus();
  R.log("Auto-Start");
  return true;
}

export default { AutoStart: AutoStart, pruefe: pruefe, aus: aus };
