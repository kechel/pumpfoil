using Toybox.Application.Storage;
using Toybox.Communications;
using Toybox.Lang;
using Toybox.Time;

// Ersatz-Server fuer Uploads (docs/ERSATZ-SERVER.md, 01.12.2026). Unsichtbar im Hintergrund: ist der Hauptserver
// wiederholt nicht erreichbar, der Ersatz aber schon, geht ein Upload-Durchgang an den Ersatz; der liefert ihn spaeter
// dem Hauptserver nach. Keine Texte, keine Einstellung.
//
// - Liste `fb` = {u, c, k, v} aus GET /api/devices/config (nur mit `fb=1` angefragt), dauerhaft im Store ("fb_liste"):
//   ist der Hauptserver weg, kommt auch keine neue Konfiguration. Ersetzt/geloescht nur durch eine neue Konfiguration.
// - Beginn der laufenden Fehlschlag-Serie dauerhaft ("fb_seit", Unix s) — Uhren-Apps sind oft nur kurz offen. Zaehlt:
//   Netzfehler (Code <= 0) und 5xx, nicht 4xx. Jeder Erfolg beim Hauptserver loescht ihn.
// - Ausweichen nur, wenn (1) die Serie >= 10 min laeuft, (2) ein Ersatz auf `c` gerade mit 200 antwortet und (3) der
//   Hauptserver danach (>= ~30 s spaeter, naechster Versuch des RetryWatch: 3/10/30 s) noch einmal scheitert. Dann geht
//   der GANZE Durchgang (Stand -> Start -> alle noch vorhandenen Teile -> Abschluss) an den Ersatz, ohne Geraete-Token,
//   nur mit der Kopfzeile k: v. /analyze entfaellt dort. Jeder neue Durchgang versucht zuerst wieder den Hauptserver.
// - Hat ein Ersatz in diesem App-Lauf angenommen: 10 min lang ohne erneute Pruefung und ohne Wartezeit dorthin
//   (nur im Speicher). Antwortet er nicht mehr oder hat der Hauptserver Erfolg -> Abkuerzung aus.
//
// NUR VOLL + ENG (`(:full)`). LITE (96 KB, Minimal-Recorder mit `min=1`) bekommt `fb` nie und hat diesen Code nicht.
(:full)
module Ersatz {
    var _s = -1;          // Cache von "fb_seit": -1 = ungelesen, 0 = keine Serie, sonst Unix s
    var _okZeit = 0;      // Unix s: wann zuletzt ein Ersatz auf `c` mit 200 antwortete (nur dieser App-Lauf)
    var _okIdx = 0;
    var _aktivBis = 0;    // Unix s: bis wann die Abkuerzung gilt (Ersatz hat angenommen)
    var _aktivIdx = 0;

    function jetzt() { return Time.now().value(); }

    function param(p) as Void { p["fb"] = "1"; }

    // Aus onConfig (nur bei 200 — der Hauptserver lebt, also endet auch die Serie).
    function merken(data) as Void {
        var fb = data["fb"];
        try {
            if (fb instanceof Lang.Dictionary && fb["u"] instanceof Lang.Array) {
                Storage.setValue("fb_liste", fb);
            } else {
                Storage.deleteValue("fb_liste");
            }
        } catch (e) { }
        _s = 1; erfolg();   // _s = 1 erzwingt das Loeschen von "fb_seit" (Cache koennte veraltet sein)
    }

    function seit() {
        if (_s < 0) { var v = Storage.getValue("fb_seit"); _s = (v instanceof Lang.Number) ? v : 0; }
        return _s;
    }

    function erfolg() as Void {
        _aktivBis = 0;
        if (seit() != 0) { _s = 0; try { Storage.deleteValue("fb_seit"); } catch (e) { } }
    }

    function fehlschlag() as Void {
        if (seit() == 0) { _s = jetzt(); try { Storage.setValue("fb_seit", _s); } catch (e) { } }
    }
}

// Upload-Durchgang mit Ersatz. Nur angelegt, wenn eine Liste im Store liegt (Uploader._next) — sonst laeuft der
// unveraenderte SessionSyncJob. Alle Anfragen des Durchgangs gehen durch `_web` (es laeuft immer nur eine).
(:full)
class ErsatzJob extends SessionSyncJob {
    hidden var _fb;               // {u, c, k, v}
    hidden var _ziel = -1;        // Index des Ersatzes fuer diesen Durchgang; -1 = Hauptserver
    hidden var _cb = null;        // Callback der laufenden Anfrage
    hidden var _ingest = false;   // laufende Anfrage geht an /api/ingest (nur die darf ausweichen)
    hidden var _code = 0;         // Fehlercode des Hauptservers, gemeldet erst nach der Pruefung
    hidden var _i = 0;            // Index beim Pruefen der `c`-Adressen

    function initialize(uuid as Lang.String, fb as Lang.Dictionary) {
        SessionSyncJob.initialize(uuid);
        _fb = fb;
    }

    hidden function _web(url, params, opts, cb) as Void {
        _cb = cb;
        var p = Config.baseUrl() + "/api/ingest";
        _ingest = (url.find(p) == 0);
        if (_ziel < 0 || !_ingest) {
            SessionSyncJob._web(url, params, opts, method(:onHaupt));
            return;
        }
        if (url.find("/analyze") != null) { cb.invoke(200, null); return; }   // gibt es beim Ersatz nicht
        _kopf(opts[:headers]);
        SessionSyncJob._web(_fb["u"][_ziel] + url.substring(p.length(), url.length()), params, opts,
            method(:onErsatz));
    }

    // Kopfzeilen fuer den Ersatz: NIE das Geraete-Token, dafuer k: v.
    hidden function _kopf(h) as Void {
        h.remove("X-Device-Token");
        var k = _fb["k"];
        if (k instanceof Lang.String && !k.equals("")) { h[k] = _fb["v"]; }
    }

    function onHaupt(code as Lang.Number, data as WebData) as Void {
        if (code == 200) {
            Ersatz.erfolg();
        } else if (code <= 0 || code >= 500) {
            Ersatz.fehlschlag();
            var u = _fb["u"];
            var n = u.size() < 3 ? u.size() : 3;
            var t = Ersatz.jetzt();
            if (_ingest && t - Ersatz.seit() >= 600) {
                var i = -1;
                if (t < Ersatz._aktivBis && Ersatz._aktivIdx < n) {
                    i = Ersatz._aktivIdx;                               // hat in diesem App-Lauf schon angenommen
                } else if (t - Ersatz._okZeit >= 25 && t - Ersatz._okZeit <= 300 && Ersatz._okIdx < n) {
                    i = Ersatz._okIdx;                                  // (3) Ersatz antwortete, Haupt scheitert erneut
                } else if (t - Ersatz._okZeit > 300) {
                    _code = code; _i = 0; _pruefe(); return;            // (2) erst pruefen, dann Fehlschlag melden
                }
                if (i >= 0 && u[i] instanceof Lang.String) {
                    // Ganzer Durchgang von vorn beim Ersatz: Stand -> Start -> alle noch vorhandenen Teile. Der
                    // gerade gescheiterte Teil ist NICHT bestaetigt -> nicht loeschen.
                    _ziel = i; _pendingKind = null;
                    _checkStatus();
                    return;
                }
            }
        }
        _cb.invoke(code, data);
    }

    function onErsatz(code as Lang.Number, data as WebData) as Void {
        if (code == 200) {
            Ersatz._aktivBis = Ersatz.jetzt() + 600; Ersatz._aktivIdx = _ziel;
        } else {
            Ersatz._aktivBis = 0;
            if (code > 0) { code = 500; }   // nie 401/403 vom Ersatz an noteResult: das wuerde die Uhr entkoppeln
        }
        _cb.invoke(code, data);
    }

    // Erreichbarkeit der Ersatz-Server nacheinander pruefen (GET c[i], 200 = erreichbar). Ohne Netz scheitert das
    // sofort -> Fehlschlag wie bisher melden, nichts umschalten.
    hidden function _pruefe() as Void {
        var u = _fb["u"];
        var c = _fb["c"];
        while (_i < u.size() && _i < 3) {
            var url = (c instanceof Lang.Array && _i < c.size()) ? c[_i] : null;
            if (!(url instanceof Lang.String) || url.equals("")) { onPruef(200, null); return; }   // ohne Pruefadresse
            var h = {};
            _kopf(h);
            try {
                Communications.makeWebRequest(url, {}, {
                    :method => Communications.HTTP_REQUEST_METHOD_GET,
                    :headers => h,
                    :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
                }, method(:onPruef));
                return;
            } catch (e) {
                _i++;
            }
        }
        _cb.invoke(_code, null);
    }

    function onPruef(code as Lang.Number, data as WebData) as Void {
        if (code == 200) {
            Ersatz._okZeit = Ersatz.jetzt(); Ersatz._okIdx = _i;
            _cb.invoke(_code, null);
            return;
        }
        _i++;
        _pruefe();
    }
}
