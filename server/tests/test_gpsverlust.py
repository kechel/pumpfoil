"""GPS verloren, Geraet rechnet weiter (analysis/gpsverlust.py). Kuenstliche Spuren, keine Datenbank."""
import math
import types

import numpy as np

from app.analysis import gpsverlust as V

HZ = 25.0


def _spur(tempo, hacc, sacc=None, lat0=47.0, lon0=8.0):
    """1-Hz-Spur nach Osten aus Tempo je Sekunde (m/s)."""
    out, x = [], 0.0
    for i, v in enumerate(tempo):
        x += v
        out.append([i * 1000, lat0, lon0 + x / (111320.0 * math.cos(math.radians(lat0))), v, 0, hacc[i],
                    sacc[i] if sacc else -1])
    return out


def _accel(n_s, ruhig_ab=None, seed=1):
    r = np.random.default_rng(seed)
    a = np.zeros((int(n_s * HZ), 3)); a[:, 2] = 1000
    staerke = np.full(a.shape[0], 400.0)
    if ruhig_ab is not None:
        staerke[int(ruhig_ab * HZ):] = 20.0
    return a + r.normal(size=a.shape) * staerke[:, None]


def _lauf(g, a, b):
    v = [p[3] for p in g[a:b + 1]]
    return {"t_start_ms": g[a][0], "t_end_ms": g[b][0], "t_start_session_ms": g[a][0] + 5000,
            "t_end_session_ms": g[b][0] + 5000, "i_start": a, "i_end": b, "duration_s": float(b - a),
            "distance_m": round(sum(v[1:]), 1), "avg_speed_mps": round(float(np.mean(v)), 2),
            "max_speed_mps": max(v), "min_speed_mps": min(v), "max_1s": max(v), "max_3s": max(v), "max_5s": max(v),
            "start_pt": [0, 0], "end_pt": [0, 0], "end_type": "fall"}


def _rechne(g, seg, accel, hz=HZ):
    res = {"segments": [seg], "metrics": {"max_speed_5s_mps": seg["max_5s"]}, "max_speed_mps": seg["max_speed_mps"],
           "foiling_time_s": seg["duration_s"], "foiling_distance_m": seg["distance_m"]}
    return V.anwenden(res, types.SimpleNamespace(id=1, gps_hz=1), g, accel, hz)


# 30 s Fahrt mit rund 5 m/s, dann 7 s weitergerechnet mit 12,5 m/s
FAHRT = [5.0 + 0.4 * math.sin(i) for i in range(30)]
WEG = [12.5] * 7
GUT = [5.0 + 0.01 * i for i in range(30)]
SCHLECHT = [15.0, 40, 79, 118, 165, 218, 277]


def test_im_wasser_weitergerechnet_endet_am_letzten_guten_punkt():
    g = _spur(FAHRT + WEG, GUT + SCHLECHT)
    r = _rechne(g, _lauf(g, 2, 36), _accel(37, ruhig_ab=30))
    s = r["segments"][0]
    assert s["i_end"] == 29 and s["t_end_ms"] == 29000 and s["t_end_session_ms"] == 34000
    assert s["duration_s"] == 27.0 and s["gps_verlust_s"] == 7.0
    assert s["max_1s"] < 5.6 and r["max_speed_mps"] < 5.6 and r["metrics"]["max_speed_5s_mps"] < 5.6
    assert r["foiling_distance_m"] == s["distance_m"] < 140
    assert r["metrics"]["gps_verlust"]["gekuerzt"] == 1


def test_bewegung_geht_weiter_lauf_bleibt_aber_kein_hoechsttempo():
    g = _spur(FAHRT + WEG, GUT + SCHLECHT)
    r = _rechne(g, _lauf(g, 2, 36), _accel(37))
    s = r["segments"][0]
    assert s["i_end"] == 36 and s["duration_s"] == 34.0
    assert s["max_speed_mps"] < 5.6 and r["max_speed_mps"] < 5.6


def test_ohne_beschleunigung_wird_nicht_gekuerzt():
    g = _spur(FAHRT + WEG, GUT + SCHLECHT)
    r = _rechne(g, _lauf(g, 2, 36), np.zeros((0, 3)), 0.0)
    assert r["segments"][0]["i_end"] == 36 and r["max_speed_mps"] < 5.6


def test_iphone_gleiche_schritte_und_tempo_guete_weg_reichen_ohne_ruhe():
    g = _spur(FAHRT + WEG, GUT + SCHLECHT, [1.0] * 30 + [3.7, 6.5, 8.5, 11, 13, 15, 17])
    r = _rechne(g, _lauf(g, 2, 36), _accel(37))
    assert r["segments"][0]["i_end"] == 29


def test_schlechter_empfang_von_anfang_an_ist_kein_verlust():
    """Handy in der Tasche: dauerhaft 14-20 m. Nichts aendert sich."""
    g = _spur(FAHRT + [5.0] * 7, [14.0 + (i % 7) for i in range(37)])
    seg = _lauf(g, 2, 36)
    assert _rechne(g, dict(seg), _accel(37, ruhig_ab=30))["segments"] == [seg]


def test_guetestufen_und_fehlende_guete_bleiben_unveraendert():
    for h in ([4 - (i % 2) for i in range(37)], [None] * 37, [125.0] * 37):
        g = _spur(FAHRT + WEG, h)
        seg = _lauf(g, 2, 36)
        r = _rechne(g, dict(seg), _accel(37, ruhig_ab=30))
        assert r["segments"] == [seg] and "gps_verlust" not in r["metrics"]


def test_guter_empfaenger_zwoelf_meter_sind_verlust():
    """Android: 2 m ueblich, 12 m am Ende, Tempo springt von 9,6 auf 18,5 km/h."""
    g = _spur([2.7] * 30 + [5.1] * 6, [2.1 + 0.01 * i for i in range(30)] + [3.4, 4.9, 6.9, 9.4, 12.3, 12.4])
    r = _rechne(g, _lauf(g, 2, 35), _accel(36, ruhig_ab=30))
    assert r["segments"][0]["i_end"] == 29 and r["max_speed_mps"] < 2.8


def test_kurzer_aussetzer_mitten_im_lauf_kuerzt_nicht():
    t = FAHRT[:15] + [9.0] * 3 + FAHRT[:15]
    h = GUT[:15] + [40, 60, 40] + GUT[:15]
    g = _spur(t, h)
    r = _rechne(g, _lauf(g, 2, 32), _accel(33))
    s = r["segments"][0]
    assert s["i_end"] == 32 and s["max_1s"] < 5.6


def test_lauf_nur_aus_weitergerechnetem_stueck_faellt_weg():
    g = _spur([0.5] * 26 + [4.0] * 4 + WEG, GUT + SCHLECHT)
    r = _rechne(g, _lauf(g, 26, 36), _accel(37, ruhig_ab=30))
    assert r["segments"] == [] and r["foiling_time_s"] == 0 and r["max_speed_mps"] == 0
    assert r["metrics"]["gps_verlust"]["entfallen"] == 1


def test_fehler_lassen_das_ergebnis_stehen():
    res = {"segments": [{"kaputt": 1}]}
    g = _spur(FAHRT + WEG, GUT + SCHLECHT)
    assert V.anwenden(res, types.SimpleNamespace(id=1, gps_hz=1), g, None, 0) is res
