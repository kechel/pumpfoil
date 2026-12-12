"""Zusatzzahlen je Sportart (19.10.2026): Fahrten mit 5-min-Pause, Fahrzeit, Tempo, On-Foil-Anteil."""


def _spur(n, v=6.0):
    # n Punkte im 1-Hz-Takt, je v m/s nach Norden
    return {"geometry": {"coordinates": [[9.0, 47.0 + i * v / 111320.0] for i in range(n)]},
            "properties": {"speeds_mps": [v] * n}}


def test_fahrten_pause_5min():
    from app.sportzahlen import berechnen
    segs = [
        {"t_start_ms": 0, "duration_s": 60, "distance_m": 360, "i_start": 0, "i_end": 60},
        {"t_start_ms": 120_000, "duration_s": 60, "distance_m": 360, "i_start": 120, "i_end": 180},   # 60 s Pause
        {"t_start_ms": 600_000, "duration_s": 60, "distance_m": 360, "i_start": 600, "i_end": 660},   # 420 s Pause
    ]
    z = berechnen("wind", segs, _spur(700), 4200.0, 180.0)
    assert [f["laeufe"] for f in z["fahrten"]] == [2, 1]
    assert z["fahrten"][0]["dauer_s"] == 180 and z["fahrten"][0]["foil_m"] == 720
    assert z["fahrzeit_s"] == 700 and z["tempo_kmh"] == round(4200 / 700 * 3.6, 1)
    assert z["foil_anteil"] == round(180 / 700, 3)


def test_nicht_fuer_pumpfoil_und_motor_ohne_fahrten():
    from app.sportzahlen import berechnen
    segs = [{"t_start_ms": 0, "duration_s": 60, "distance_m": 360, "i_start": 0, "i_end": 60}]
    assert berechnen("pump", segs, _spur(100), 600.0, 60.0) is None
    m = berechnen("motor", segs, _spur(100), 600.0, 60.0)
    assert "fahrten" not in m and m["fahrzeit_s"] == 100


def test_wave_wellen_und_paddeln():
    from app.sportzahlen import berechnen
    segs = [{"t_start_ms": 0, "duration_s": 12, "distance_m": 80, "i_start": 0, "i_end": 12},
            {"t_start_ms": 100_000, "duration_s": 25, "distance_m": 150, "i_start": 100, "i_end": 125}]
    z = berechnen("welle", segs, _spur(200), 1200.0, 37.0, "surf_wave")
    assert z["wellen"] == {"anzahl": 2, "laengste_s": 25, "laengste_m": 150, "reiten_s": 37, "paddeln_s": 163}
    assert "fahrten" not in z


def test_downwind_a_nach_b():
    from app.sportzahlen import berechnen
    segs = [{"t_start_ms": 0, "duration_s": 100, "distance_m": 450, "i_start": 0, "i_end": 100}]
    z = berechnen("welle", segs, _spur(120), 720.0, 100.0, "surf_downwind")
    f = z["fahrten"][0]
    assert abs(f["ab_m"] - 600) <= 2 and abs(f["ab_kmh"] - 21.6) < 0.2   # gerade nach Norden, 6 m/s
    assert abs(f["foil_anteil"] - 0.75) < 0.01
    assert "wellen" not in z


def test_fahrten_efoil_aber_nicht_towed():
    from app.sportzahlen import berechnen
    segs = [{"t_start_ms": 0, "duration_s": 60, "distance_m": 360, "i_start": 0, "i_end": 60}]
    assert len(berechnen("motor", segs, _spur(100), 600.0, 60.0, "efoil")["fahrten"]) == 1
    assert "fahrten" not in berechnen("motor", segs, _spur(100), 600.0, 60.0, "towed")


def test_tempo_ohne_gps_zittern_im_stand():
    """Session A (24.10.2026): stundenlang liegendes Handy summiert GPS-Zittern zu Kilometern; Schnitt nur aus Bewegung. (Fall 2026-10-24-p) """
    from app.sportzahlen import berechnen
    t = _spur(101, 5.0)                                         # 100 s mit 5 m/s
    c, v = t["geometry"]["coordinates"], t["properties"]["speeds_mps"]
    for i in range(3000):                                       # danach 3000 s Stand mit 8 m Zittern je Sekunde
        c.append([c[-1][0], c[-1][1] + (8 if i % 2 == 0 else -8) / 111320.0])
        v.append(0.3)
    z = berechnen("wind", [{"t_start_ms": 0, "duration_s": 100, "distance_m": 500, "i_start": 0, "i_end": 100}],
                  t, 24500.0, 100.0)
    assert z["fahrzeit_s"] == 101 and abs(z["tempo_kmh"] - 18.0) < 0.5


def test_sup_foil_nur_tempo_der_ganzen_fahrt():
    """SUP-Foil (07.12.2026): Pump-Gruppe, aber Tempo ueber die ganze Fahrt (Paddle-up), auch ohne erkannten Lauf;
    keine Fahrten/Fahrzeit/Foil-Anteil. Bewegt ab 2 km/h (Paddeln)."""
    from app.sportzahlen import berechnen
    z = berechnen("pump", [], _spur(600, v=1.0), 600.0, 0.0, "sup_paddle")   # 3,6 km/h Paddeln, kein Lauf
    assert z == {"tempo_kmh": 3.6, "tempo_max_kmh": 3.6}   # Hoechsttempo der ganzen Fahrt (Nutzer-Wunsch 08.12.2026)
    assert berechnen("pump", [], _spur(30, v=1.0), 30.0, 0.0, "sup_paddle") is None   # unter einer Minute kein Schnitt
    assert berechnen("pump", [], _spur(600, v=1.0), 600.0, 0.0, "pumpfoil") is None


def test_sup_foil_profil_gesamt():
    from app.sportprofil import profil
    p = profil("sup_paddle")
    assert p["hauptzahl"] == "gesamt" and p["karte"] == "ganz" and p["gruppe"] == "pump" and p["pumpzahlen"] is True


def test_sup_hoechsttempo_ganze_fahrt_ohne_ausreisser():
    """Hoechsttempo der ganzen Fahrt (08.12.2026): 3-Punkt-Median, ein einzelner GPS-Ausreisser zaehlt nicht."""
    from app.sportzahlen import berechnen
    spur = _spur(600, v=1.0)
    sp = spur["properties"]["speeds_mps"]
    sp[100] = 20.0                       # Einzelausreisser
    sp[300:305] = [3.0] * 5              # echte schnelle Strecke
    z = berechnen("pump", [], spur, 600.0, 0.0, "sup_paddle")
    assert z["tempo_max_kmh"] == 10.8


def test_downwind_schnellster_km_und_10km():
    """Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km je Fahrt und Session; ein schneller Abschnitt in der
    Mitte bestimmt den Kilometer, die 10 km zaehlen die ganze Fahrt mit Abwassern dazwischen."""
    from app.sportzahlen import berechnen
    v = [6.0] * 3000
    for i in range(1000, 1100):
        v[i] = 10.0                                   # 100 s schnell = 1000 m in 100 s
    lat, c = 47.0, []
    for x in v:
        c.append([9.0, lat])
        lat += x / 111320.0
    spur = {"geometry": {"coordinates": c}, "properties": {"speeds_mps": v}}
    segs = [{"t_start_ms": 0, "duration_s": 1500, "distance_m": 9400, "i_start": 0, "i_end": 1500},
            {"t_start_ms": 1_560_000, "duration_s": 1400, "distance_m": 8400, "i_start": 1560, "i_end": 2999}]
    z = berechnen("welle", segs, spur, 18000.0, 2900.0, "surf_downwind")
    f = z["fahrten"][0]
    assert abs(f["schnellste_1000"]["s"] - 100.0) < 1.5 and f["schnellste_1000"]["kmh"] >= 35.5
    assert f["schnellste_10000"]["s"] > 1000 and 21.6 < f["schnellste_10000"]["kmh"] < 23.5
    assert z["schnellste"]["1000"]["s"] == f["schnellste_1000"]["s"]
    # andere Sportarten: keine Bestwerte
    assert "schnellste" not in (berechnen("welle", segs, spur, 18000.0, 2900.0, "surf_wave") or {})
