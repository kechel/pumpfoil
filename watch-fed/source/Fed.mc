using Toybox.Application;
using Toybox.Graphics;
using Toybox.Lang;
using Toybox.Communications;
using Toybox.PersistedContent;
using Toybox.StringUtil;
using Toybox.System;

// FED: Federation-Uhr (20.11.2026; server/app/federation/uhr_kopplung.py).
//
// Jan: „die uhren-apps sollten … nach start _immer_ nur den pairing code in einer neutralen farbe anzeigen und die
// gesamte funktionalitaet erst _nach_ dem pairing freigeschaltet werden". Die Uhr wartet bei einem Knoten der eingebauten
// Liste (FedKnoten), zeigt Code + Kennziffer und bekommt dort ihre Heimat genannt. Die Heimat-ADRESSE kommt immer aus
// der eingebauten Liste — ein Knoten kann die Uhr nicht auf einen fremden Server umlenken. Bei der Heimat holt sie ihr
// Token mit einem Geheimnis ab, das nur sie kennt (beim Warten ging nur sein Hash raus).
//
// Gespeichert in Application.Storage (nicht Properties: die brauchen Eintraege in settings.xml und erscheinen in der
// Garmin-Connect-App). Das Geraete-Token bleibt, wo es in watch/ liegt (Properties „deviceToken").
module Fed {

    function _hol(k) {
        var v = Application.Storage.getValue(k);
        return v == null ? "" : v;
    }

    function _setz(k, v) {
        try { Application.Storage.setValue(k, v); return true; } catch (e) { return false; }
    }

    // Adresse der Heimat ("" = noch keine).
    function heimatUrl() { return _hol("fedHeimatUrl"); }

    function heimatId() { return _hol("fedHeimatId"); }

    // Anzeigename der Heimat (Startbild, Menue). Ohne Heimat neutral.
    function name() {
        var n = _hol("fedName");
        return n.equals("") ? "Foil" : n;
    }

    function akzent() {
        var a = Application.Storage.getValue("fedAkzent");
        return a == null ? Graphics.COLOR_WHITE : a;
    }

    // Titel in der Farbe der Heimat — nur auf Farb-Displays (auf 1-Bit-Uhren landeten Farben auf Schwarz).
    (:farbig) function titelFarbe() { return akzent(); }
    (:mono) function titelFarbe() { return Graphics.COLOR_WHITE; }

    // Knoten der Liste per Instanz-Name -> Adresse, sonst null (= unbekannt, nicht annehmen).
    function urlVon(id) {
        var l = FedKnoten.LISTE;
        for (var i = 0; i < l.size(); i++) {
            if (l[i][1].equals(id)) { return l[i][2]; }
        }
        return null;
    }

    // Index in der Liste, bei dem die Uhr gerade wartet (wandert bei Fehlern weiter).
    function _warteIndex() {
        var i = Application.Storage.getValue("fedWarteIdx");
        if (i != null && i >= 0 && i < FedKnoten.LISTE.size()) { return i; }
        var l = FedKnoten.LISTE;
        for (var j = 0; j < l.size(); j++) {
            if (l[j][0] == FedKnoten.WARTEN) { return j; }
        }
        return 0;
    }

    function warteUrl() { return FedKnoten.LISTE[_warteIndex()][2]; }

    // Knoten nicht erreichbar / ohne Federation (404): beim naechsten der Liste warten.
    function naechsterWarteKnoten() {
        _setz("fedWarteIdx", (_warteIndex() + 1) % FedKnoten.LISTE.size());
    }

    function setHeimat(id, url, n, farbe) {
        _setz("fedHeimatId", id);
        _setz("fedHeimatUrl", url);
        if (n != null) { _setz("fedName", n.toString()); }
        if (farbe instanceof Lang.Number) { _setz("fedAkzent", farbe); }
    }

    function setAuftritt(data) {
        if (data instanceof Lang.Dictionary) {
            if (data["name"] != null) { _setz("fedName", data["name"].toString()); }
            if (data["akzent"] instanceof Lang.Number) { _setz("fedAkzent", data["akzent"]); }
        }
    }

    // Abgekoppelt (401 von der Heimat oder neu koppeln): Heimat vergessen -> Startbild zeigt wieder nur den Code.
    function vergessen() {
        _setz("fedHeimatId", "");
        _setz("fedHeimatUrl", "");
        _setz("fedName", "");
        Application.Storage.deleteValue("fedAkzent");
    }

    // Neues Geheimnis fuer eine Kopplung: [geheim, sha256-hex] oder null (Uhr ohne Cryptography, API < 3.0).
    function neuesGeheimnis() {
        if (!(Toybox has :Cryptography)) { return null; }
        var roh = Toybox.Cryptography.randomBytes(16);
        var geheim = StringUtil.convertEncodedString(roh, {
            :fromRepresentation => StringUtil.REPRESENTATION_BYTE_ARRAY,
            :toRepresentation => StringUtil.REPRESENTATION_STRING_HEX });
        var h = new Toybox.Cryptography.Hash({ :algorithm => Toybox.Cryptography.HASH_SHA256 });
        h.update(StringUtil.convertEncodedString(geheim, {
            :fromRepresentation => StringUtil.REPRESENTATION_STRING_PLAIN_TEXT,
            :toRepresentation => StringUtil.REPRESENTATION_BYTE_ARRAY }));
        var hex = StringUtil.convertEncodedString(h.digest(), {
            :fromRepresentation => StringUtil.REPRESENTATION_BYTE_ARRAY,
            :toRepresentation => StringUtil.REPRESENTATION_STRING_HEX });
        return [geheim, hex.toLower()];
    }
}

// FED: Zustand und Rueckrufe einer Kopplung — eigene Klasse, weil SessionRecorder an der 253-Member-Grenze des
// Compilers steht (128-KB-Klasse, Memory garmin-sessionrecorder-memberlimit). Dort kommt nur EIN Feld dazu.
class FedKopplung {
    var geheim = "";          // Geheimnis dieser Kopplung (nur auf der Uhr; beim Warten ging der Hash raus)
    var warteUrl = "";        // Knoten, bei dem die Uhr gerade wartet
    hidden var _rec = null;
    hidden var _hid = "";
    hidden var _hurl = "";

    function initialize() {}

    function label() {
        var ds = System.getDeviceSettings();
        var pn = (ds has :partNumber) ? ds.partNumber : null;
        return pn == null ? "Garmin" : "Garmin " + pn;
    }

    function abholen(rec, abhol, hid, hurl) {
        _rec = rec; _hid = hid; _hurl = hurl;
        Communications.makeWebRequest(
            hurl + "/api/fed/uhr/abholen",
            { "abhol" => abhol, "geheim" => geheim },
            {
                :method => Communications.HTTP_REQUEST_METHOD_POST,
                :headers => { "Content-Type" => Communications.REQUEST_CONTENT_TYPE_JSON },
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onAbholen));
    }

    function onAbholen(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        if (responseCode == 200 && data instanceof Lang.Dictionary && data["device_token"] != null) {
            fertig(_rec, data["device_token"], _hid, _hurl, data["auftritt"]);
        } else if (_rec != null) {
            _rec.pairCode = "";
            _rec.pairStatus = Strings.s("common.error") + " (" + responseCode + ")";
        }
    }

    function fertig(rec, tok, hid, hurl, auftritt) {
        Config.setString("deviceToken", tok);
        Fed.setHeimat(hid, hurl, null, null);
        geheim = "";
        rec.pairCode = "";
        rec.pairing = false;
        rec.pairStatus = Strings.s("pair.done");
        if (auftritt != null) { Fed.setAuftritt(auftritt); } else { _auftrittHolen(); }
        rec.fetchConfig();      // Einstellungen der Heimat laden
        Uploader.syncAll();
    }

    // Name + Akzentfarbe der Heimat (falls nicht schon beim Abholen mitgekommen).
    hidden function _auftrittHolen() {
        Communications.makeWebRequest(
            Fed.heimatUrl() + "/api/fed/uhr/auftritt", {},
            {
                :method => Communications.HTTP_REQUEST_METHOD_GET,
                :headers => { "X-Device-Token" => Config.getString("deviceToken") },
                :responseType => Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON
            },
            method(:onAuftritt));
    }

    function onAuftritt(responseCode as Lang.Number, data as Lang.Dictionary or Lang.String or PersistedContent.Iterator or Null) as Void {
        if (responseCode == 200) { Fed.setAuftritt(data); }
    }
}
