using Toybox.Activity;
using Toybox.ActivityMonitor;
using Toybox.Application.Storage;
using Toybox.Lang;
using Toybox.Math;
using Toybox.Sensor;
using Toybox.SensorLogging;
using Toybox.StringUtil;

// Sensoren je Sportart (27.12.2026, Jan: „tanzen auch direkt in meiner garmin-app mit gyro als erstes"). Welche Sportart was
// braucht, sagt der SERVER je Eintrag in `sports` (nur an Uhren, die mit sp=2 fragen, server/app/uhrsensoren.py):
//   gps  = 0  -> kein GPS: nicht einschalten, nicht darauf warten, kein Auto-Start. Der Puls haengt sonst an den GPS-Punkten und
//               kommt deshalb je Sekunde als eigene Zeile [t_ms, puls, kurs, kadenz, schritte] (Kanal `hr`).
//   gyro = 1  -> Kreisel im Takt der Beschleunigung (Kanal `gyro`, rad/s x 1024, docs/data-format.md).
// Fehlen die Angaben, ist alles wie bisher. Format und Vorgehen kommen aus der Tanz-App (watch-dance/, Dance.mc + TanzSensoren.mc);
// die Tanz-ERKENNUNG ist bewusst nicht dabei.
//
// NUR VOLL-Build (`(:layouts)`): LITE und ENG haben keine Sportart-Wahl und bekommen den leeren Ersatz unten.
(:layouts)
module Sensoren {
    var _fest = null;            // waehrend der Aufnahme: [ohneGps, gyro] — die Wahl darf sich mittendrin nicht aendern
    var _buf = new [0]b;

    function ohneGps() as Lang.Boolean { return (_fest != null) ? _fest[0] : Sport.angabe("gps") == 0; }
    function gyro() as Lang.Boolean { return (_fest != null) ? _fest[1] : Sport.angabe("gyro") == 1; }
    // Eigene Wege (keine Aufnahme wie beim Foilen): alles selbst speichern, nichts am GPS-Tempo sparen.
    function eigen() as Lang.Boolean { return ohneGps() || gyro(); }

    function beiStart() as Void {
        var o = ohneGps(); var g = gyro();
        _fest = [o, g];
        _buf = new [0]b;
    }
    function beiStop() as Void { _fest = null; _buf = new [0]b; }

    // Aktivitaet in Garmin Connect: Connect IQ kennt kein „Tanzen" -> Cardio-Training mit dem Namen der Sportart. Der Name
    // entscheidet am Server, ob die Datei zu unserer Aufnahme gehoert (garmin.UNSERE_NAMEN).
    function aktivitaet() {
        if (!ohneGps()) { return null; }
        var o = { :name => Sport.name() };
        if (Activity has :SPORT_TRAINING) { o[:sport] = Activity.SPORT_TRAINING; }
        if (Activity has :SUB_SPORT_CARDIO_TRAINING) { o[:subSport] = Activity.SUB_SPORT_CARDIO_TRAINING; }
        return o;
    }

    // Logger fuer die FIT-Datei mit Kreisel; null = ohne (dann nimmt der Aufrufer den ueblichen).
    function logger() {
        if (!gyro()) { return null; }
        try {
            return new SensorLogging.SensorLogger({ :accelerometer => { :enabled => true }, :gyroscope => { :enabled => true } });
        } catch (e) { return null; }
    }

    // Listener mit Kreisel anmelden. false = nicht gewuenscht oder die Uhr kann es nicht -> Aufrufer meldet nur Accel an.
    function abonnieren(cb, hz) as Lang.Boolean {
        if (!gyro()) { return false; }
        try {
            Sensor.registerSensorDataListener(cb, {
                :period => 1,
                :accelerometer => { :enabled => true, :sampleRate => hz },
                :gyroscope => { :enabled => true, :sampleRate => hz }
            });
            return true;
        } catch (e) {
            _fest = [ohneGps(), false];
            return false;
        }
    }

    // Kreisel eines Sensorpakets; immer genau `n` Werte je Achse, damit Probe i zu Beschleunigung i gehoert.
    function paket(daten, n) as Void {
        if (!gyro()) { return; }
        var g = (daten has :gyroscopeData) ? daten.gyroscopeData : null;
        var m = (g != null && g.x != null && g.y != null && g.z != null) ? g.x.size() : 0;
        for (var i = 0; i < n; i++) {
            if (i < m) { _i16(g.x[i]); _i16(g.y[i]); _i16(g.z[i]); }
            else { _i16(0); _i16(0); _i16(0); }
        }
    }

    // Grad/s -> rad/s x 1024, auf int16 begrenzt.
    function _i16(dps) as Void {
        var v = (dps == null) ? 0 : (dps * 17.8711).toNumber();      // 1024 * pi / 180
        if (v > 32767) { v = 32767; } else if (v < -32768) { v = -32768; }
        if (v < 0) { v += 65536; }
        _buf.add(v & 0xFF);
        _buf.add((v >> 8) & 0xFF);
    }

    // Mit dem Accel-Chunk `idx` zusammen: gleicher Index, gleiche Startzeit.
    function sichern(uuid, idx) as Void {
        if (_buf.size() == 0) { return; }
        try { Storage.setValue("cy_" + uuid + "_" + idx, _buf); } catch (e) {}
        _buf = new [0]b;
    }
    function verwerfen() as Void { _buf = new [0]b; }

    // Ohne GPS je Paket (~1 s) eine Zeile; null = es laeuft GPS, der Puls steht dort.
    function zeile(t) {
        if (!ohneGps()) { return null; }
        var puls = null; var kurs = null; var kad = null; var schritte = null;
        try {
            var a = Activity.getActivityInfo();
            if (a != null) { puls = a.currentHeartRate; kad = a.currentCadence; kurs = a.currentHeading; }
        } catch (e) {}
        try {
            var s = Sensor.getInfo();
            if (s != null && (s has :heading) && s.heading != null) { kurs = s.heading; }
        } catch (e) {}
        if (kurs != null) {
            var g = (kurs * 180.0 / Math.PI).toNumber() % 360;
            kurs = g < 0 ? g + 360 : g;
        }
        try {
            var m = ActivityMonitor.getInfo();
            if (m != null) { schritte = m.steps; }
        } catch (e) {}
        return [t, puls, kurs, kad, schritte];
    }

    // In die Session-Meta: sagt dem Uploader (auch beim Fortsetzen nach einem Neustart), was in den Bloecken steckt.
    function meta(m) as Void {
        if (ohneGps()) { m["ohne_gps"] = true; }
        if (gyro()) { m["gyro"] = true; }
    }

    // Datenwege (Wege.mc) duerfen hier nichts weglassen: Kreisel und Puls-Zeilen kommen nur ueber unsere Bloecke.
    function wege() as Void { if (eigen()) { Wege._gps = true; Wege._accel = true; } }

    function loeschen(uuid, idx) as Void { Storage.deleteValue("cy_" + uuid + "_" + idx); }
}

// Upload-Durchgang fuer solche Aufnahmen: dieselben Bloecke in derselben Reihenfolge, die Puls-Zeilen als Kanal `hr`, zuletzt der
// Kreisel (Index und Startzeit = Beschleunigungs-Block). Kein eigener Wasserstand: ein bestaetigter Kreisel-Block wird geloescht,
// was noch da ist, fehlt dem Server. Ohne die Kennzeichen in der Meta verhaelt sich die Klasse wie SessionSyncJob.
(:layouts)
class SensorJob extends SessionSyncJob {
    hidden var _gi = 0;

    function initialize(uuid as Lang.String) { SessionSyncJob.initialize(uuid); }

    hidden function _sendGps(i as Lang.Number, gdata) as Void {
        if (_meta["ohne_gps"] != true) { SessionSyncJob._sendGps(i, gdata); return; }
        _pendingKind = "gps"; _pendingIdx = i; _idx = i + 1;      // Buchhaltung wie bei GPS (cg_/sg_)
        _web(Config.baseUrl() + "/api/ingest/session/" + _uuid + "/chunk",
            { "index" => i, "kind" => "hr", "encoding" => "json", "data" => gdata }, _opts(), method(:onStep));
    }

    hidden function _finalize() as Void {
        if (_meta["gyro"] == true) {
            while (_gi < _accelTotal) {
                var b = Storage.getValue("cy_" + _uuid + "_" + _gi);
                if (b == null) { _gi++; continue; }
                var body = { "index" => _gi, "kind" => "gyro", "encoding" => "int16-b64",
                    "data" => StringUtil.convertEncodedString(b, {
                        :fromRepresentation => StringUtil.REPRESENTATION_BYTE_ARRAY,
                        :toRepresentation => StringUtil.REPRESENTATION_STRING_BASE64 }) };
                if (_accelT0.hasKey(_gi)) { body["t0_ms"] = _accelT0[_gi]; }
                _web(Config.baseUrl() + "/api/ingest/session/" + _uuid + "/chunk", body, _opts(), method(:onKreisel));
                return;
            }
        }
        SessionSyncJob._finalize();
    }

    function onKreisel(code as Lang.Number, data as WebData) as Void {
        if (code == 200) { Sensoren.loeschen(_uuid, _gi); _gi++; }
        onStep(code, data);      // Fehler: Lauf beenden, spaeter weiter; Erfolg: _advance -> _finalize -> naechster Block
    }

    hidden function _cleanup() as Void {
        if (_meta["gyro"] == true) { for (var i = 0; i < _accelTotal; i++) { Sensoren.loeschen(_uuid, i); } }
        SessionSyncJob._cleanup();
    }
}

// ENG ruft die Stellen in `(:full)`-Code auf, hat aber keine Sportart-Wahl -> leerer Ersatz. LITE hat weder Aufrufe noch Modul.
(:nolayouts, :full)
module Sensoren {
    function ohneGps() { return false; }
    function gyro() { return false; }
    function eigen() { return false; }
    function beiStart() {}
    function beiStop() {}
    function wege() {}
    function aktivitaet() { return null; }
    function logger() { return null; }
    function abonnieren(cb, hz) { return false; }
    function paket(daten, n) {}
    function sichern(uuid, idx) {}
    function verwerfen() {}
    function zeile(t) { return null; }
    function loeschen(uuid, idx) {}
}

(:nolayouts, :full)
class SensorJob extends SessionSyncJob {
    function initialize(uuid as Lang.String) { SessionSyncJob.initialize(uuid); }
}
