using Toybox.Graphics;
using Toybox.Lang;
using Toybox.System;
using Toybox.Timer;
using Toybox.WatchUi;

// FED: Startbild einer ungekoppelten Federation-Uhr (20.11.2026). NUR der Kopplungs-Code mit Kennziffer, neutral
// weiss/grau, kein Name, kein Logo, keine Aufnahme. Ist die Uhr gekoppelt, geht es direkt in die normale App
// (RecordView) — mit Name und Farbe der Heimat.
class FedStartView extends WatchUi.View {
    hidden var _rec;

    function initialize(rec) {
        View.initialize();
        _rec = rec;
    }

    function onUpdate(dc) {
        dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_BLACK);
        dc.clear();
        var w = dc.getWidth();
        var h = dc.getHeight();
        if (!_rec.pairCode.equals("")) {
            // Code in der grossen alphanumerischen Schrift (FONT_NUMBER_* verschluckt Buchstaben). Die Zeile ab 0.38
            // liegt unter dem Teildisplay der Instinct-Klasse (s. PairView).
            dc.setColor(Graphics.COLOR_LT_GRAY, Graphics.COLOR_TRANSPARENT);
            dc.drawText(w / 2, h * 0.38, Graphics.FONT_XTINY, "Code", Graphics.TEXT_JUSTIFY_CENTER);
            dc.setColor(Graphics.COLOR_WHITE, Graphics.COLOR_TRANSPARENT);
            var f = Graphics.FONT_LARGE;
            if (dc.getTextWidthInPixels(_rec.pairCode, f) > w * 0.9) { f = Graphics.FONT_MEDIUM; }
            dc.drawText(w / 2, h * 0.58, f, _rec.pairCode, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        } else {
            dc.setColor(Graphics.COLOR_LT_GRAY, Graphics.COLOR_TRANSPARENT);
            var msg = _rec.pairStatus.equals("") ? Strings.s("pair.generating") : _rec.pairStatus;
            dc.drawText(w / 2, h * 0.50, Graphics.FONT_XTINY, msg, Graphics.TEXT_JUSTIFY_CENTER | Graphics.TEXT_JUSTIFY_VCENTER);
        }
    }
}

class FedStartDelegate extends WatchUi.BehaviorDelegate {
    hidden var _rec;
    hidden var _timer;
    hidden var _n = 0;

    function initialize(rec) {
        BehaviorDelegate.initialize();
        _rec = rec;
        _timer = new Timer.Timer();
        _timer.start(method(:onTick), 1000, true);
        _rec.startPairing();
    }

    function onTick() as Void {
        _n++;
        try { _rec.tick(); } catch (e) {}
        if (_rec.isPaired()) {
            _timer.stop();
            try { _rec.startGps(); } catch (e) {}          // wie FoilApp.getInitialView bei gekoppelter Uhr
            var v = new RecordView(_rec);
            WatchUi.switchToView(v, new RecordDelegate(_rec, v), WatchUi.SLIDE_IMMEDIATE);
            return;
        }
        // Kein Code (kein Netz, Knoten weg, Heimat unbekannt): alle 10 s neu versuchen — beim naechsten Knoten.
        if (_rec.pairCode.equals("") && _n % 10 == 0) { _rec.startPairing(); }
        WatchUi.requestUpdate();
    }

    // ENTER = neuer Code
    function onKeyPressed(evt as WatchUi.KeyEvent) as Lang.Boolean {
        if (evt.getKey() == WatchUi.KEY_ENTER) {
            _rec.startPairing();
            WatchUi.requestUpdate();
            return true;
        }
        return false;
    }

    function onBack() as Lang.Boolean {
        _timer.stop();
        return false;     // letzte Ansicht -> App beendet
    }
}
