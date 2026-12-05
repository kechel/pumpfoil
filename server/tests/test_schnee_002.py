"""Schnee Fassung 002 (05.12.2026): Liftfahrten abtrennen (detect_v2_002), Last je Schwung (schwung_002)."""
import math

import numpy as np

from app.analysis.bausteine import detect_v2_002 as D
from app.analysis.bausteine import schwung_002 as SW


def _linie(n, v_mps, kurs_grad=200.0, wackeln_m=0.0, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(n) * 1000.0
    d = np.arange(n) * v_mps
    k = math.radians(kurs_grad)
    x = d * math.sin(k) + rng.normal(0, wackeln_m, n)
    y = d * math.cos(k) + rng.normal(0, wackeln_m, n)
    lat = 47.0 + y / 6371000.0 * 180 / math.pi
    lon = 13.0 + x / (6371000.0 * math.cos(math.radians(47.0))) * 180 / math.pi
    return t, lat, lon


def test_sessellift_wird_erkannt():
    t, lat, lon = _linie(400, 5.1, wackeln_m=0.3)
    v = 5.1 + np.random.default_rng(2).normal(0, 0.1, 400)
    m = D.lift_maske(t, lat, lon, v)
    assert m.mean() > 0.95


def test_abfahrt_mit_schwuengen_ist_kein_lift():
    n = 300
    t = np.arange(n) * 1000.0
    s = np.arange(n) * 9.0
    x = 12.0 * np.sin(s / 30.0)            # Schwuenge quer zur Falllinie
    y = -s
    lat = 47.0 + y / 6371000.0 * 180 / math.pi
    lon = 13.0 + x / (6371000.0 * math.cos(math.radians(47.0))) * 180 / math.pi
    v = 9.0 + 2.0 * np.sin(np.arange(n) / 3.0)
    assert not D.lift_maske(t, lat, lon, v).any()


def test_kurzes_gerades_stueck_ist_kein_lift():
    t, lat, lon = _linie(70, 5.0)
    assert not D.lift_maske(t, lat, lon, np.full(70, 5.0)).any()     # unter LIFT_MIN_S


def test_last_mit_schwerkraft():
    z = SW.zusammenfassen([{"seite": "l", "g_mittel": 0.49, "g_max": 0.6, "radius_m": 20.0, "dauer_s": 3.0,
                            "last_g": math.sqrt(1 + 0.49 ** 2), "last_g_max": math.sqrt(1 + 0.6 ** 2),
                            "acc_mittel": 1.3, "acc_max": 1.7}], 60.0)
    assert z["sw_g_max"] == 0.6                      # Fassung 001 unveraendert (waagrecht)
    assert z["sw_last_max"] == round(math.sqrt(1.36), 2) and z["sw_last_mittel"] > 1.0
    assert z["sw_acc_max"] == 1.7 and z["sw_acc_mittel"] == 1.3
