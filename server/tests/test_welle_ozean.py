"""Surffoil (Welle): Wellen innerhalb der Laeufe, Wellenrichtung aus den Daten (app/welle_ozean.py, 28.11.2026).

Synthetisch: ein Lauf = rauspumpen gegen die Duenung (hoher Takt, Tempo faellt) und eine Welle zurueck (wenig Takt,
Tempo steigt), dreimal am Stueck. Die Duenung laeuft absichtlich 45° schraeg — die Richtung muss aus der Fahrt kommen.
"""
import math

from app import welle_ozean


def _session(winkel_grad: float, mit_pumps: bool = True, wellen: int = 3):
    lat0, lon0 = 43.5, 3.95
    k = math.cos(math.radians(lat0))
    d = (math.sin(math.radians(winkel_grad)), math.cos(math.radians(winkel_grad)))   # Kompass -> (Ost, Nord)
    gps, pumps = [], []
    x = y = 0.0
    t = 0
    lo = t
    for _ in range(wellen):
        for i in range(12):                        # rauspumpen: entgegen, 5 -> 3,5 m/s, 1,7 Pumps/s
            v = 5.0 - 0.12 * i
            x -= d[0] * v
            y -= d[1] * v
            gps.append([t * 1000, lat0 + y / 111320.0, lon0 + x / (111320.0 * k), v])
            pumps += [t + 0.3, t + 0.9] if i % 10 < 7 else [t + 0.5]
            t += 1
        for i in range(12):                        # Welle: mit der Duenung, 4 -> 6 m/s, ~0,8 Pumps/s
            v = 4.0 + 0.18 * i
            x += d[0] * v + 0.3 * d[1]
            y += d[1] * v - 0.3 * d[0]
            gps.append([t * 1000, lat0 + y / 111320.0, lon0 + x / (111320.0 * k), v])
            if i % 5 < 4:
                pumps.append(t + 0.4)
            t += 1
    hi = t - 1
    # Rand: paddeln vor und nach dem Lauf
    rand = [[(-10 + i) * 1000, lat0, lon0, 0.5] for i in range(10)] + [[(t + i) * 1000, lat0 + y / 111320.0, lon0 + x / (111320.0 * k), 0.5] for i in range(10)]
    laeufe = [{"lo": float(lo), "hi": float(hi), "pumps_t": pumps if mit_pumps else None}]
    return sorted(rand + gps), laeufe


def test_drei_wellen_in_einem_lauf_mit_schraeger_duenung():
    gps, laeufe = _session(45.0)
    e = welle_ozean.auswerten(gps, laeufe)
    assert e is not None
    assert e["anzahl"] == 3 and e["verbunden_max"] == 3 and e["laeufe_mit_welle"] == 1
    assert abs(((e["richtung_grad"] - 45 + 180) % 360) - 180) <= 15       # Richtung aus der Fahrt, nicht aus der Kueste
    assert e["quelle"] == "pumps"
    assert 12 <= e["wellentempo_kmh"] <= 22
    assert e["pumps_raus"] > e["pumps_welle"]          # Pumps auf der Welle zaehlen nicht mehr als Pumps
    assert e["reiten_s"] < 3 * 24 and e["rauspumpen_s"] > 0
    assert len(e["linien"]) == 3


def test_ohne_pumps_aus_dem_tempo():
    gps, laeufe = _session(200.0, mit_pumps=False)
    e = welle_ozean.auswerten(gps, laeufe)
    assert e is not None and e["quelle"] == "gps" and e["anzahl"] == 3
    assert abs(((e["richtung_grad"] - 200 + 180) % 360) - 180) <= 15
    assert e["pumps_raus"] is None


def test_zu_wenig_daten_gibt_none():
    assert welle_ozean.auswerten([], [{"lo": 0.0, "hi": 10.0, "pumps_t": None}]) is None
    gps, _ = _session(0.0)
    assert welle_ozean.auswerten(gps, []) is None
