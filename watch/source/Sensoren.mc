using Toybox.Activity;
using Toybox.ActivityMonitor;
using Toybox.Application.Storage;
using Toybox.Lang;
using Toybox.Graphics;
using Toybox.Math;
using Toybox.Position;
using Toybox.Sensor;
using Toybox.SensorLogging;
using Toybox.StringUtil;
using Toybox.System;
using Toybox.WatchUi;

// Sensoren je Sportart (27.12.2026, Jan: „tanzen auch direkt in meiner garmin-app mit gyro als erstes"). Welche Sportart was
// braucht, sagt der SERVER je Eintrag in `sports` (nur an Uhren, die mit sp=2 fragen, server/app/uhrsensoren.py):
//   gps  = 0  -> kein GPS: nicht einschalten, nicht darauf warten, kein Auto-Start. Der Puls haengt sonst an den GPS-Punkten und
//               kommt deshalb je Sekunde als eigene Zeile [t_ms, puls, kurs, kadenz, schritte] (Kanal `hr`).
//   gyro = 1  -> Kreisel im Takt der Beschleunigung (Kanal `gyro`, rad/s x 1024, docs/data-format.md).
// Fehlen die Angaben, ist alles wie bisher. Format und Vorgehen kommen aus der Tanz-App (watch-dance/, Dance.mc + TanzSensoren.mc);
// Tanz-Erkennung, Auswahl und Marker: Tanz.mc, angebunden ueber TanzWeg (unten).
//
// SELBSTUEBERWACHUNG (27.12.2026): die erste Tanz-Aufnahme auf einer echten Uhr kam ganz ohne Sensorpakete an, ohne Fehler und ohne
// Absturz. Bleibt es nach der Anmeldung 4 s still, wird anders angemeldet: Kreisel wie gehabt -> Kreisel synchron -> nur Beschleunigung.
// Was dabei herauskam, geht als messweg.sensor mit dem Abschluss an den Server.
//
// NUR VOLL-Build (`(:layouts)`): LITE und ENG haben keine Sportart-Wahl und bekommen den leeren Ersatz unten.
(:layouts)
module Sensoren {
    var _fest = null;            // waehrend der Aufnahme: [ohneGps, gyro] — die Wahl darf sich mittendrin nicht aendern
    var _buf = new [0]b;
    var _stufe = 0;              // 0 = Kreisel, 1 = Kreisel synchron, 2 = nur Beschleunigung, 3 = aufgegeben
    var _seit = 0;               // System-ms der letzten Anmeldung
    var _pakete = 0;             // Pakete mit Beschleunigung
    var _leer = 0;               // Rueckrufe ohne Beschleunigung
    var _mitG = 0;               // Pakete mit Kreisel
    var _fehler = null;          // erster Fehler (Text)
    var _cb = null; var _hz = 25;   // fuer die erneute Anmeldung
    var _g = null;               // Kreisel, der allein kam und auf seine Beschleunigung wartet

    function ohneGps() as Lang.Boolean { return (_fest != null) ? _fest[0] : Sport.angabe("gps") == 0; }
    function gyro() as Lang.Boolean { return (_fest != null) ? _fest[1] : Sport.angabe("gyro") == 1; }
    // Eigene Wege (keine Aufnahme wie beim Foilen): alles selbst speichern, nichts am GPS-Tempo sparen.
    function eigen() as Lang.Boolean { return ohneGps() || gyro(); }

    function beiStart() as Void {
        var o = ohneGps(); var g = gyro();
        _fest = [o, g];
        _buf = new [0]b;
        _stufe = 0; _pakete = 0; _leer = 0; _mitG = 0; _fehler = null; _g = null;
    }
    function beiStop() as Void { _fest = null; _buf = new [0]b; _cb = null; }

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

    // Listener dieser Sportart anmelden. false = normale Sportart -> Aufrufer meldet wie immer an.
    function abonnieren(cb, hz) as Lang.Boolean {
        if (!eigen()) { return false; }
        _cb = cb; _hz = hz;
        if (!gyro() && _stufe < 2) { _stufe = 2; }
        while (_stufe < 3) {
            _seit = System.getTimer();
            try {
                var o = { :period => 1, :accelerometer => { :enabled => true, :sampleRate => hz } };
                if (_stufe < 2) { o[:gyroscope] = { :enabled => true, :sampleRate => hz }; }
                if (_stufe == 1) { o[:synchronous] = true; }
                Sensor.registerSensorDataListener(cb, o);
                return true;
            } catch (e) { fehler(e); _stufe++; }
        }
        return true;
    }

    // 1 Hz aus dem Tick: seit der Anmeldung nichts gekommen -> naechste Stufe.
    function wache() as Void {
        if (_fest == null || _cb == null || !eigen() || _pakete > 0 || _stufe >= 3) { return; }
        if (System.getTimer() - _seit < 4000) { return; }
        _stufe++;
        try { Sensor.unregisterSensorDataListener(); } catch (e) {}
        if (_stufe < 3) { abonnieren(_cb, _hz); }
    }
    // Es laeuft eine solche Aufnahme, aber (noch) ohne Daten -> auf dem Bildschirm sagen.
    function stumm() as Lang.Boolean { return _fest != null && _pakete == 0 && System.getTimer() - _seit > 2000; }

    function fehler(e) as Void {
        if (_fehler != null) { return; }
        try { _fehler = e.getErrorMessage(); } catch (x) {}
        if (_fehler == null) { _fehler = "?"; }
    }
    function bericht() as Lang.String {
        return "s" + _stufe + " p" + _pakete + " l" + _leer + " g" + _mitG + ((_fehler != null) ? " " + _fehler : "");
    }

    // Jeder Rueckruf, vor allem anderen. Kommt der Kreisel in einem eigenen Paket, wartet er auf die Beschleunigung.
    function ankunft(daten) as Void {
        if (!eigen() || daten == null || daten.accelerometerData != null) { return; }
        _leer++;
        if ((daten has :gyroscopeData) && daten.gyroscopeData != null) { _g = daten.gyroscopeData; }
    }

    // Kreisel eines Sensorpakets; immer genau `n` Werte je Achse, damit Probe i zu Beschleunigung i gehoert.
    function paket(daten, n, ms) as Void {
        if (!eigen()) { return; }
        _pakete++;
        var g = (daten has :gyroscopeData) ? daten.gyroscopeData : null;
        if (g == null) { g = _g; }
        _g = null;
        var m = (g != null && g.x != null && g.y != null && g.z != null) ? g.x.size() : 0;
        if (m > 0) { _mitG++; }
        if (gyro()) {
            for (var i = 0; i < n; i++) {
                if (i < m) { _i16(g.x[i]); _i16(g.y[i]); _i16(g.z[i]); }
                else { _i16(0); _i16(0); _i16(0); }
            }
        }
        TanzWeg.paket(daten.accelerometerData, (m > 0) ? g : null, ms);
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
    // Aufruf aus start(), sobald die Session-ID steht.
    function wege(uuid) as Void {
        if (eigen()) { Wege._gps = true; Wege._accel = true; }
        TanzWeg.start(uuid);
    }

    function loeschen(uuid, idx) as Void { Storage.deleteValue("cy_" + uuid + "_" + idx); }
    // Was ausser den Bloecken noch zu einer Aufnahme gehoert.
    function allesWeg(uuid) as Void {
        Storage.deleteValue("tz_" + uuid); Storage.deleteValue("tv_" + uuid); Storage.deleteValue("to_" + uuid);
        Storage.deleteValue("sb_" + uuid);
    }
    // Beim Stopp: Bericht der Selbstueberwachung fuer den Upload.
    function stopp(uuid, ms) as Void {
        TanzWeg.stopp(ms);
        if (_fest != null && eigen()) { try { Storage.setValue("sb_" + uuid, bericht()); } catch (e) {} }
    }
}

// Anbindung der Tanz-Erkennung (Tanz.mc): nur bei der Sportart „dance". Dazu ein GPS-Fix ohne Warten beim Start und alle 30 min
// (aus watch-dance/TanzSensoren.mc) — kein GPS-Kanal, keine Karte, kein Spot; nur der Besitzer sieht ihn (Server: tanz_orte).
(:layouts)
module TanzWeg {
    const FIX_ALLE_MS = 1800000;     // 30 min
    const FIX_SUCHE_MS = 300000;     // nach 5 min ohne Fix aufgeben
    var _uuid = null;                // null = keine Tanz-Aufnahme
    var _orte = [];
    var _naechsterFix = 0;
    var _sucheSeit = -1;             // -1 = sucht gerade nicht
    var _jetzt = 0;
    var _empf = null;

    function an() as Lang.Boolean { return _uuid != null; }

    function start(uuid) as Void {
        _uuid = null;
        if (!Sensoren.ohneGps() || Sport.id == null || !(Sport.id as Lang.String).equals("dance")) { return; }
        _uuid = uuid; _orte = []; _naechsterFix = 0; _sucheSeit = -1; _jetzt = 0;
        if (_empf == null) { _empf = new TanzFixEmpfaenger(); }
        Tanz.start(uuid);
    }
    function paket(a, g, ms) as Void {
        if (_uuid == null) { return; }
        _jetzt = ms;
        _fixPlanen(ms);
        Tanz.add(a, g, ms);
    }
    function pause() as Void { if (_uuid != null && _sucheSeit >= 0) { _aus(); _naechsterFix = 0; } }
    function stopp(ms) as Void {
        if (_uuid == null) { return; }
        pause();
        Tanz.stopp(ms);
        _uuid = null;
    }

    function _fixPlanen(t) as Void {
        if (_sucheSeit >= 0) {
            if (t - _sucheSeit > FIX_SUCHE_MS) { _aus(); _naechsterFix = t + FIX_ALLE_MS; }
            return;
        }
        // Erst wenn der Kreisel sicher laeuft (5 s): die Ortung soll der Anmeldung der Sensoren nicht in die Quere kommen.
        if (t < _naechsterFix || t < 5000) { return; }
        try {
            Position.enableLocationEvents(Position.LOCATION_ONE_SHOT, _empf.method(:onFix));
            _sucheSeit = t;
        } catch (e) { _naechsterFix = t + FIX_ALLE_MS; }
    }
    function fix(info) as Void {
        if (_uuid == null || _sucheSeit < 0) { return; }
        if (info == null || info.position == null || (info.accuracy != null && info.accuracy < Position.QUALITY_POOR)) {
            // nur „zuletzt bekannt"/nichts: der Einzel-Fix ist damit verbraucht -> neu anfordern
            try { Position.enableLocationEvents(Position.LOCATION_ONE_SHOT, _empf.method(:onFix)); } catch (e) {}
            return;
        }
        var p = info.position.toDegrees();
        _orte.add([_jetzt, p[0].toFloat(), p[1].toFloat(), info.accuracy]);
        try { Storage.setValue("to_" + _uuid, _orte); } catch (e) {}
        _naechsterFix = _sucheSeit + FIX_ALLE_MS;
        _aus();
    }
    function _aus() as Void {
        try { Position.enableLocationEvents(Position.LOCATION_DISABLE, _empf.method(:onFix)); } catch (e) {}
        _sucheSeit = -1;
    }

    // Statt der Datenseiten: Uhrzeit + Tanz (Tanz.mc). Der Stop-Ring erscheint erst nach 0,5 s, weil START kurz bestaetigt.
    function zeichnen(dc, haltMs, pause) as Lang.Boolean {
        if (_uuid == null || pause || haltMs > 500) { return false; }
        Tanz.zeichnen(dc);
        if (Sensoren.stumm()) {
            dc.setColor(Graphics.COLOR_RED, Graphics.COLOR_BLACK);
            dc.drawText(dc.getWidth() / 2, dc.getHeight() * 6 / 100, Graphics.FONT_XTINY, "keine Sensordaten", Graphics.TEXT_JUSTIFY_CENTER);
        }
        return true;
    }
}

// Position braucht einen Methoden-Empfaenger; ein Modul taugt dafuer nicht verlaesslich.
(:layouts)
class TanzFixEmpfaenger {
    function initialize() {}
    function onFix(info as Position.Info) as Void { TanzWeg.fix(info); }
}

// Tasten waehrend einer Tanz-Aufnahme: HOCH/RUNTER = Tanz waehlen, START kurz = bestaetigen, ZURUECK = Auswahl verwerfen.
// Eigene Klasse statt Abfragen in RecordDelegate, damit LITE und ENG nichts davon tragen (FoilApp.mc waehlt).
(:layouts)
class TanzDelegate extends RecordDelegate {
    function initialize(rec, view) { RecordDelegate.initialize(rec, view); }

    hidden function _tanzt() as Lang.Boolean { return TanzWeg.an() && _rec.isRecording() && !_rec.isPaused(); }

    function onKeyReleased(evt as WatchUi.KeyEvent) as Lang.Boolean {
        if (_tanzt() && evt.getKey() == WatchUi.KEY_ENTER && _rec.stopHoldStartMs != null
                && System.getTimer() - _rec.stopHoldStartMs < _rec.STOP_HOLD_MS && Tanz.bestaetigen()) {
            _cancelHold();
            WatchUi.requestUpdate();
            return true;
        }
        return RecordDelegate.onKeyReleased(evt);
    }
    function onNextPage() as Lang.Boolean {
        if (_tanzt()) { Tanz.blaettern(1); WatchUi.requestUpdate(); return true; }
        return RecordDelegate.onNextPage();
    }
    function onPreviousPage() as Lang.Boolean {
        if (_tanzt()) { Tanz.blaettern(-1); WatchUi.requestUpdate(); return true; }
        return RecordDelegate.onPreviousPage();
    }
    function onBack() as Lang.Boolean {
        if (_tanzt() && Tanz.abbrechen()) { WatchUi.requestUpdate(); return true; }
        return RecordDelegate.onBack();
    }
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
        if (_partial || _meta["ohne_gps"] != true) { SessionSyncJob._finalize(); return; }
        // Abschluss mit Tanz-Abschnitten, 10-s-Fenstern und GPS-Fixen (Server: app/tanz.py) und dem Sensor-Bericht.
        var b2 = { "total_chunks" => _gpsTotal, "pauses" => _pauses };
        if (_endedAt != null) { b2["ended_at"] = _endedAt; }
        var v = Storage.getValue("tz_" + _uuid);
        if (v instanceof Lang.Array) { b2["tanz"] = v; }
        v = Storage.getValue("tv_" + _uuid);
        if (v instanceof Lang.Dictionary) { b2["tanz_fenster"] = v; }
        v = Storage.getValue("to_" + _uuid);
        if (v instanceof Lang.Array) { b2["tanz_orte"] = v; }
        v = Storage.getValue("sb_" + _uuid);
        if (v != null) { b2["messweg"] = { "sensor" => v }; }
        _phase = :complete;
        _web(Config.baseUrl() + "/api/ingest/session/" + _uuid + "/complete", b2, _opts(), method(:onFinal));
    }

    function onKreisel(code as Lang.Number, data as WebData) as Void {
        if (code == 200) { Sensoren.loeschen(_uuid, _gi); _gi++; }
        onStep(code, data);      // Fehler: Lauf beenden, spaeter weiter; Erfolg: _advance -> _finalize -> naechster Block
    }

    hidden function _cleanup() as Void {
        if (_meta["gyro"] == true) { for (var i = 0; i < _accelTotal; i++) { Sensoren.loeschen(_uuid, i); } }
        if (_meta["ohne_gps"] == true) { Sensoren.allesWeg(_uuid); }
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
    function wege(uuid) {}
    function fehler(e) {}
    function ankunft(daten) {}
    function stopp(uuid, ms) {}
    function allesWeg(uuid) {}
    function aktivitaet() { return null; }
    function logger() { return null; }
    function abonnieren(cb, hz) { return false; }
    function paket(daten, n, ms) {}
    function sichern(uuid, idx) {}
    function verwerfen() {}
    function zeile(t) { return null; }
    function loeschen(uuid, idx) {}
}

(:nolayouts, :full)
module TanzWeg {
    function pause() {}
    function zeichnen(dc, haltMs, pause) { return false; }
}

(:nolayouts, :full)
class SensorJob extends SessionSyncJob {
    function initialize(uuid as Lang.String) { SessionSyncJob.initialize(uuid); }
}
