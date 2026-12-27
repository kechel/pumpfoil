using Toybox.ActivityRecording;
using Toybox.FitContributor;
using Toybox.Lang;

// Eigene Datenfelder in der Garmin-Aktivitaet (FitContributor), damit Garmin Connect mehr zeigt als Puls und GPS
// (Jan 09.12.2026, Anlass: Fahrer fragte, warum in Garmin Connect nur eine Runde und keine eigenen Werte stehen;
// die Entscheidung vom 19.10. „keine eigenen Felder" ist damit aufgehoben).
//
// NUR im VOLL-Build: das Modul traegt (:layouts), das LITE (96 KB) und ENG (128 KB) ausschliessen. Dort steht unten
// der leere Ersatz, und monkey.jungle laesst fuer diese Geraete auch die Ressourcen (resources-fit/) weg.
//
// Was Garmin Connect daraus macht (Feld-IDs = resources-fit/fitfelder.xml, NIE umnummerieren — alte Aktivitaeten
// tragen sie fuer immer):
//   0  Kurve      „On foil" 0/1 je Sekunde
//   1  Runden     Lauf-Nummer der Runde (0 = Pause dazwischen); je Lauf eine Runde (addLap am Laufbeginn und -ende)
//   2  Summe      Laeufe
//   3  Summe      Foil-Strecke (km)
//   4  Summe      Foil-Zeit (min)
//   5  Summe      laengster Lauf (m)
//   6  Summe      Hoechsttempo in Laeufen (km/h)
// Es sind die LIVE-Werte der Uhr (nur GPS), nicht die Server-Auswertung. Die Summen (2-6) sind seit 27.12.2026 an den Server
// angeglichen (Anfang/Ende samt Strecke, LaufRand.mc; Hoechsttempo = 3-s-Median nur in Laeufen): Foil-Strecke im Median 3 %
// daneben. Kurve und Runden (0, 1) kann eine FIT-Datei nicht zurueckdatieren — sie beginnen ~4 s nach dem Losfahren.
(:layouts)
module FitFelder {
    var _s = null;          // ActivityRecording.Session
    var _f = null;          // [foil, lauf, laeufe, strecke, zeit, laengster, vmax]
    var _laengster = 0.0;

    function anlegen(s) {
        _s = s; _f = null; _laengster = 0.0;
        if (s == null || !(Toybox has :FitContributor)) { return; }
        try {
            var R = FitContributor.MESG_TYPE_RECORD, L = FitContributor.MESG_TYPE_LAP, S = FitContributor.MESG_TYPE_SESSION;
            _f = [
                s.createField("on_foil", 0, FitContributor.DATA_TYPE_UINT8, { :mesgType => R }),
                s.createField("run", 1, FitContributor.DATA_TYPE_UINT16, { :mesgType => L }),
                s.createField("runs", 2, FitContributor.DATA_TYPE_UINT16, { :mesgType => S }),
                s.createField("foil_distance", 3, FitContributor.DATA_TYPE_FLOAT, { :mesgType => S, :units => "km" }),
                s.createField("foil_time", 4, FitContributor.DATA_TYPE_FLOAT, { :mesgType => S, :units => "min" }),
                s.createField("longest_run", 5, FitContributor.DATA_TYPE_UINT16, { :mesgType => S, :units => "m" }),
                s.createField("max_speed_runs", 6, FitContributor.DATA_TYPE_FLOAT, { :mesgType => S, :units => "km/h" })
            ];
            (_f[0] as FitContributor.Field).setData(0);
            (_f[1] as FitContributor.Field).setData(0);
        } catch (e) {
            _f = null;   // nie die Aufnahme gefaehrden
        }
    }

    // 1 Hz aus dem Tick: Wert fuer den naechsten Record. Der Tick ist fuer alle Builds derselbe, diese Stelle gibt es nur im
    // VOLL-Build — deshalb haengt hier auch die Selbstueberwachung der Sensoren (Sensoren.mc).
    function sekunde(foil as Lang.Boolean) {
        Sensoren.wache();
        if (_f == null) { return; }
        try { (_f[0] as FitContributor.Field).setData(foil ? 1 : 0); } catch (e) {}
    }

    // Runde schliessen. nr = Lauf-Nummer der ENDENDEN Runde (0 = Pause), distM = Laenge des Laufs.
    function runde(nr as Lang.Number, distM as Lang.Float) {
        if (_f == null || _s == null) { return; }
        if (distM > _laengster) { _laengster = distM; }
        try {
            (_f[1] as FitContributor.Field).setData(nr);
            (_s as ActivityRecording.Session).addLap();
            (_f[1] as FitContributor.Field).setData(0);
        } catch (e) {}
    }

    // VOR save(): Summen setzen. Die Felder muessen dabei am Leben bleiben — Garmin schreibt Summen und letzte Runde erst beim
    // Speichern, und ein freigegebenes Feld-Objekt ist weg. Bis 27.12.2026 stand hier weg(): alle fuenf Summen fehlten in der FIT
    // (Simulator-Datei). weg() ruft der Recorder NACH save().
    // Summen: offenNr = Nummer des noch laufenden Laufs (0 = keiner) fuer die letzte Runde.
    // offenM = Laenge dieses noch laufenden Laufs.
    function abschluss(laeufe, distM, durMs, vmaxMps, offenNr, offenM) {
        if (offenM > _laengster) { _laengster = offenM; }
        if (_f != null) {
            try {
                (_f[1] as FitContributor.Field).setData(offenNr);
                (_f[2] as FitContributor.Field).setData(laeufe);
                (_f[3] as FitContributor.Field).setData(distM / 1000.0);
                (_f[4] as FitContributor.Field).setData(durMs / 60000.0);
                (_f[5] as FitContributor.Field).setData((_laengster < 65535.0) ? _laengster.toNumber() : 65535);   // UINT16
                (_f[6] as FitContributor.Field).setData(vmaxMps * 3.6);
            } catch (e) {}
        }
    }

    function weg() { _s = null; _f = null; }
}

// LITE + ENG: keine eigenen Felder. `(:full)` = ruft nur ENG auf, fehlt in LITE.
(:nolayouts)
module FitFelder {
    (:full) function anlegen(s) {}
    function sekunde(foil) {}
    function runde(nr, distM) {}
    (:full) function abschluss(laeufe, distM, durMs, vmaxMps, offenNr, offenM) {}
    (:full) function weg() {}
}
