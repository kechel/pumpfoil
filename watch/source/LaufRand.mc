using Toybox.Lang;

// Anfang und Ende eines Laufs wie am Server (27.12.2026). Die Uhr merkt einen Lauf erst nach 4 schnellen Sekunden und sein
// Ende nach 3 langsamen. Die ZEIT hat sie dafuer schon immer zurueckdatiert, die STRECKE nicht, und das Losfahren vom Steg
// (Server: analysis/laufstart.py) kannte sie nicht. Gemessen an 199 Aufnahmen / 1310 Laeufen (scripts/uhr-laeufe-messen.py):
// Strecke je Lauf im Median 17,3 m zu kurz -> 0,2 m; Foil-Strecke je Session 12,2 % -> 3,0 % daneben. Anlass: die eigenen
// Datenfelder in Garmin Connect (FitFelder.mc) sollen dasselbe sagen wie pumpfoil.org.
//
// Merkt sich die letzten 16 Sekunden [Zeit, Strecke, 3-s-Tempo] in drei festen Feldern (kein Wachsen, ~250 B).
// Ob ein Lauf ueberhaupt zaehlt (Mindestdauer/-tempo), wird weiter an der KERNZEIT wie bisher geprueft — sonst wuerden durch den
// laengeren Anfang Fehlversuche zu Laeufen (gemessen: Laufzahl 1,36-fach statt 1,09-fach).
//
// NUR VOLL-Build. ENG (128 KB) rechnet wie bis 1.0.106: auf der FR245 brachte die Fassung hier den Speicher beim Losfahren zum Ueberlaufen
// (Simulator 27.12.2026, 114,6 von 123,8 KB). LITE (96 KB) ebenso, ohne die GPS-Luecke.
(:layouts)
module LaufRand {
    const N = 16;
    const LOS_MPS = 0.972;      // 3,5 km/h = laufstart.VMIN_KMH: darunter steht er noch
    const MAX_S = 10;           // laufstart.MAX_S
    var _t = new [N];
    var _d = new [N];
    var _v = new [N];
    var _n = 0;                 // Sekunden seit reset()
    var _ende = -1;             // Ende des vorigen Laufs: davor darf der naechste nicht beginnen
    var _kT = 0;                // Anfang der Kernzeit (alte Regel)
    var _kD = 0.0;

    function reset() as Void { _n = 0; _ende = -1; }

    // Pause/Fortsetzen: Sekunden davor gehoeren nicht zum naechsten Lauf.
    function leeren() as Void { _n = 0; }

    function tick(t, d, v) as Void {
        var i = _n % N;
        _t[i] = t; _d[i] = d; _v[i] = v;
        _n++;
    }

    // Lauf erkannt (4. schnelle Sekunde). t/d = Anfang nach alter Regel. -> [Zeit, Strecke]
    function anfang(t, d) {
        _kT = t; _kD = d;
        if (_n < 4) { return [t, d]; }
        var i = _n - 4;                                   // erste schnelle Sekunde
        var r = i;
        var unten = (_n > N) ? _n - N : 0;                // aelteste noch gemerkte Sekunde
        while (r > unten && i - r < MAX_S && _v[(r - 1) % N] >= LOS_MPS && _t[(r - 1) % N] > _ende) { r--; }
        // Nur wenn davor wirklich Stillstand war, beginnt der Lauf dort (wie laufstart: Start aus der Fahrt bleibt).
        if (r > unten && _v[(r - 1) % N] < LOS_MPS && _t[(r - 1) % N] > _ende) { i = r - 1; }
        return [_t[i % N], _d[i % N]];
    }

    // Lauf zu Ende (3. langsame Sekunde bzw. GPS-Luecke). endeT/endeD = Ende nach alter Regel.
    // -> [Zeit, Strecke, Kernzeit ms, Kernstrecke m, null | Hoechstpuls bis zum Sturz]
    function abschluss(endeT, endeD, tMs, trennen, startT, startD) {
        var t = endeT, d = endeD, eT = endeT, eD = endeD, hr = null;
        if (!trennen && _n >= 4) { eT = _t[(_n - 4) % N]; eD = _d[(_n - 4) % N]; }   // letzte schnelle Sekunde
        // Lag vor dem Ende eine GPS-Luecke, ueber die er nicht weitergefahren ist (Sturz, Uhr unter
        // Wasser), hat die Uhr dort mit der eingefrorenen letzten Geschwindigkeit weitergezaehlt:
        // Lauf endet am letzten guten Fix (12.11.2026, Uhr 1:34 / Server 1:09).
        var sn = LaufLuecke.schnitt(tMs, startT);
        if (sn != null) { t = sn[0]; d = sn[1]; eT = t; eD = d; hr = sn[2]; }
        _ende = t;
        return [eT, eD, t - _kT, d - _kD, hr];
    }
}

(:nolayouts, :full)
module LaufRand {
    function reset() {}
    function leeren() {}
    function tick(t, d, v) {}
    function anfang(t, d) { return [t, d]; }
    function abschluss(endeT, endeD, tMs, trennen, startT, startD) {
        var sn = LaufLuecke.schnitt(tMs, startT);   // Sturz mit Uhr unter Wasser, s. LaufLuecke.mc
        if (sn != null) { return [sn[0], sn[1], sn[0] - startT, sn[1] - startD, sn[2]]; }
        return [endeT, endeD, endeT - startT, endeD - startD, null];
    }
}

(:lite)
module LaufRand {
    function tick(t, d, v) {}
    function anfang(t, d) { return [t, d]; }
    function abschluss(endeT, endeD, tMs, trennen, startT, startD) { return [endeT, endeD, endeT - startT, endeD - startD, null]; }
}
