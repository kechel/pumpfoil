/*
 * Attrappe der Wear Engine fuer den Simulator (Jan, 08.10.2026: Lite-Simulator blieb schwarz).
 * Im Simulator gibt es `@system.wearengine` nicht — schon der Import von wearengine.js scheitert,
 * bevor eine Zeile von uns laeuft. Mit `./sim.sh an` importiert die Seite diese Datei statt
 * der echten: Aufnahme und Datenseiten laufen, Senden scheitert sichtbar mit Code -2 (mit `./sim.sh an-ok` gelingt
 * es mit 207 wie bei der echten Wear Engine — fuer Screenshots von „To phone: n/m" und „All sent"); Empfang geht ueber
 * das Simulator-Feld „Distributed Capability" (s. registerReceiver).
 * NIE fuer eine echte Uhr bauen — build-all.sh synct vorher und stellt den echten Import her.
 */
// Seiten-Konfiguration, die ./sim.sh an <datei.json> hier unten anhaengt (SIM_KONFIG = …): kommt kurz nach
// dem Start wie vom Handy an, in Teilen wie die Android-Bruecke sie schickt (HuaweiBruecke.konfigTeile).
var SIM_KONFIG = null;
// true (./sim.sh an-ok): jedes Teil gilt nach 100 ms als angekommen (Code 207), sonst Code -2.
var SIM_SENDEN_OK = false;

export function P2pClient() {}
P2pClient.prototype.setPeerPkgName = function () {};
P2pClient.prototype.setPeerFingerPrint = function () {};
P2pClient.prototype.unregisterReceiver = function () {};
P2pClient.prototype.ping = function (cb) { cb.onPingResult({ code: 205 }); };
// Empfang ueber das Feld „Distributed Capability" des Simulators: dort eingetippte Nachrichten kommen per
// FeatureAbility.subscribeMsg an — derselbe Weg, den wearengine.js auf Wear-Engine-Versionen < 401 nimmt.
// Testen: Message = PF1|k_konfig.json|0|1|1|{"views":[[1,2,3]],"layoutsOn":false}  -> Datenseiten wechseln.
P2pClient.prototype.registerReceiver = function (cb) {
  if (SIM_KONFIG && cb && cb.onReceiveMessage) {
    setTimeout(function () {
      var t = JSON.stringify(SIM_KONFIG), max = 800, n = Math.ceil(t.length / max);
      for (var i = 0; i < n; i++) cb.onReceiveMessage("PF1|k_konfig.json|" + i + "|" + n + "|1|" + t.substring(i * max, (i + 1) * max));
      console.info("Pumpfoil SIM: Konfiguration aus sim.sh geliefert, " + n + " Teile");
    }, 1500);
  }
  if (typeof FeatureAbility === "undefined" || !FeatureAbility.subscribeMsg) {
    console.info("Pumpfoil SIM: kein Empfang (FeatureAbility fehlt)");
    return;
  }
  FeatureAbility.subscribeMsg({
    success: function (d) {
      var m = d && d.message;
      console.info("Pumpfoil SIM: empfangen " + (typeof m === "string" ? m.substring(0, 60) : typeof m));
      if (m && cb && cb.onReceiveMessage) cb.onReceiveMessage(m);
    },
    fail: function (d, code) { console.info("Pumpfoil SIM: subscribeMsg fail " + code); }
  });
  console.info("Pumpfoil SIM: Empfang ueber Distributed Capability");
};
P2pClient.prototype.send = function (m, cb) {
  var code = SIM_SENDEN_OK ? 207 : -2;
  console.info("Pumpfoil SIM: senden -> Code " + code);
  setTimeout(function () { if (cb && cb.onSendResult) cb.onSendResult({ code: code }); }, SIM_SENDEN_OK ? 100 : 200);
};
export function Message() {}
export function Builder() {}
Builder.prototype.setDescription = function () {};
