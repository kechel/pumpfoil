"""Schwuenge / Carves Ski und Snowboard alpin (analysis/schwung.py, 02.12.2026): synthetische Spuren mit bekanntem Radius
und Tempo, Geraden ohne Schwung, GPS-Rauschen und -Spruenge; nur Gruppe schnee wird angefasst."""
from __future__ import annotations

import json
import math
from types import SimpleNamespace

import numpy as np

LAT0, LON0 = 47.0, 11.0


def _geo(x, y):
    lat = LAT0 + np.asarray(y) / 6371000 / math.pi * 180
    lon = LON0 + np.asarray(x) / (6371000 * math.cos(math.radians(LAT0))) / math.pi * 180
    return lat, lon


def _slalom(v_kmh, r, winkel_grad, n, rauschen=0.0, seed=0, gerade_s=10.0, phase=0.0):
    """1-Hz-Spur: Gerade, n Kreisboegen (Radius r, je `winkel_grad`, abwechselnd rechts/links), Gerade."""
    v = v_kmh / 3.6
    rng = np.random.default_rng(seed)
    dt, x, y, t = 0.01, 0.0, 0.0, 0.0
    th = math.radians(-90 + winkel_grad / 2)
    plan = [(0.0, gerade_s)] + [((-1 if k % 2 == 0 else 1) * v / r, math.radians(winkel_grad) * r / v)
                                for k in range(n)] + [(0.0, gerade_s)]
    pts, nxt = [], phase
    for om, dauer in plan:
        tt = 0.0
        while tt < dauer:
            if t >= nxt - 1e-9:
                pts.append((t, x, y))
                nxt += 1.0
            th += om * dt
            x += v * math.cos(th) * dt
            y += v * math.sin(th) * dt
            tt += dt
            t += dt
    p = np.array(pts)
    lat, lon = _geo(p[:, 1] + rng.normal(0, rauschen, len(p)), p[:, 2] + rng.normal(0, rauschen, len(p)))
    return p[:, 0], lat, lon, np.full(len(p), v)


def _gerade(v_kmh, dauer_s, rauschen, seed=0):
    rng = np.random.default_rng(seed)
    v = v_kmh / 3.6
    t = np.arange(0.0, dauer_s, 1.0)
    x = v * t * math.cos(0.7) + rng.normal(0, rauschen, t.size)
    y = v * t * math.sin(0.7) + rng.normal(0, rauschen, t.size)
    lat, lon = _geo(x, y)
    return t, lat, lon, np.full(t.size, v)


def _g(v_kmh, r):
    return (v_kmh / 3.6) ** 2 / r / 9.81


def test_slalom_bekannter_radius():
    from app.analysis import schwung as SW
    for phase in (0.0, 0.5):
        z = SW.zusammenfassen(SW.schwuenge(*_slalom(40, 20, 90, 10, phase=phase)), 60.0)
        assert z["sw_n"] == 10 and z["sw_l"] == 5 and z["sw_r"] == 5, z
        # Spitze = erwartete Querbeschleunigung (0,63 g), das Mittel enthaelt die Wechsel und liegt darunter
        assert abs(z["sw_g_max"] - _g(40, 20)) < 0.06, z
        assert 0.35 < z["sw_g_mittel"] < z["sw_g_max"], z
        assert 18 < z["sw_radius_m"] < 32, z
        assert 2.5 <= z["sw_dauer_s"] <= 3.5 and z["sw_pro_min"] == 10.0, z


def test_schneller_hoehere_g():
    from app.analysis import schwung as SW
    z = SW.zusammenfassen(SW.schwuenge(*_slalom(60, 30, 80, 10)))
    assert z["sw_n"] == 10
    assert abs(z["sw_g_max"] - _g(60, 30)) < 0.1, z      # 0,94 g erwartet


def test_rauschen_zaehlt_noch():
    from app.analysis import schwung as SW
    z = SW.zusammenfassen(SW.schwuenge(*_slalom(40, 20, 90, 10, rauschen=1.0)))
    assert 9 <= z["sw_n"] <= 11, z
    assert z["sw_g_max"] < 1.0, z


def test_gerade_ohne_schwung():
    from app.analysis import schwung as SW
    for v in (15, 30, 45, 60):                    # Lift-Tempo bis schnelle Schussfahrt
        for seed in range(5):
            assert SW.schwuenge(*_gerade(v, 300, 0.5, seed)) == [], (v, seed)
    # Lift/Schlepper mit 1 m Punkt-Rauschen
    for seed in range(5):
        assert SW.schwuenge(*_gerade(15, 300, 1.0, seed)) == [], seed


def test_langsam_kein_schwung():
    """Unter 10 km/h (Anstehen, Schieben) zaehlt keine Richtungsaenderung — auch ein enger Kreis nicht."""
    from app.analysis import schwung as SW
    t = np.arange(0.0, 120.0)
    w = t * (2.2 / 8.0)                           # 8 km/h auf r = 8 m
    lat, lon = _geo(8 * np.cos(w), 8 * np.sin(w))
    assert SW.schwuenge(t, lat, lon, np.full(t.size, 2.2)) == []


def test_gps_sprung_einzelpunkt():
    from app.analysis import schwung as SW
    t, lat, lon, v = _slalom(40, 20, 90, 10)
    for sprung_m in (20, 40, 80):
        la = lat.copy()
        la[25] += sprung_m / 111320
        z = SW.zusammenfassen(SW.schwuenge(t, la, lon, v))
        assert z["sw_n"] == 10 and z["sw_g_max"] < 0.7, (sprung_m, z)
    t, lat, lon, v = _gerade(45, 120, 0.3)
    la = lat.copy()
    la[40] += 60 / 111320
    assert SW.schwuenge(t, la, lon, v) == []


def test_gps_sprung_mehrere_punkte():
    """Versatz ueber mehrere Punkte: die Sehnen passen nicht zum Uhr-Tempo -> kein Schein-Carve mit hohen g."""
    from app.analysis import schwung as SW
    t, lat, lon, v = _gerade(45, 120, 0.3)
    for idx, m in (([40, 41, 42], 25), ([40, 41], 60)):
        la = lat.copy()
        la[idx] += m / 111320
        assert SW.schwuenge(t, la, lon, v) == [], (idx, m)


def test_luecke_trennt_abschnitte():
    from app.analysis import schwung as SW
    t, lat, lon, v = _slalom(40, 20, 90, 10)
    t2 = t.copy()
    t2[40:] += 30.0                               # 30 s Luecke mitten im Slalom
    z = SW.zusammenfassen(SW.schwuenge(t2, lat, lon, v))
    assert 8 <= z["sw_n"] <= 10


def test_session_summen_und_laeufe():
    from app.analysis import schwung as SW
    t, lat, lon, v = _slalom(40, 20, 90, 10)
    t1, la1, lo1, v1 = _gerade(15, 120, 0.5)      # „Lift": gerade
    gps = [[int(a * 1000), b, c, d, None] for a, b, c, d in zip(t, lat, lon, v)]
    off = int(t[-1] * 1000) + 60_000
    gps += [[off + int(a * 1000), b, c, d, None] for a, b, c, d in zip(t1, la1, lo1, v1)]
    segs = [{"t_start_session_ms": 0, "t_end_session_ms": int(t[-1] * 1000), "duration_s": float(t[-1])},
            {"t_start_session_ms": off, "t_end_session_ms": off + 119_000, "duration_s": 119.0}]
    je, summe = SW.session(gps, segs)
    assert je[0]["sw_n"] == 10 and je[1] == {"sw_n": 0, "sw_l": 0, "sw_r": 0}
    assert summe["n"] == 10 and summe["max_lauf"] == 0 and summe["max_lauf_n"] == 10 and summe["g_max_lauf"] == 0
    assert summe["version"] == SW.VERSION and abs(summe["g_max"] - _g(40, 20)) < 0.06
    # Rhythmus nur ueber Fahrten mit Schwuengen (der Lift verduennt ihn nicht)
    assert summe["pro_min"] == je[0]["sw_pro_min"]


def test_setzen_nur_schnee(monkeypatch):
    from app import storage
    from app.analysis import schwung as SW
    t, lat, lon, v = _slalom(40, 20, 90, 10)
    gps = [[int(a * 1000), b, c, d, None] for a, b, c, d in zip(t, lat, lon, v)]
    monkeypatch.setattr(storage, "load_gps", lambda uuid, roh=False: gps)
    segs = json.dumps([{"t_start_session_ms": 0, "t_end_session_ms": int(t[-1] * 1000), "duration_s": float(t[-1]),
                        "distance_m": 400.0}])
    metr = json.dumps({"detection": "gps_only", "num_segments": 1})
    # Andere Sportarten: nichts angefasst, bitgleich
    for sp in ("pumpfoil", "wingfoil", "sup", "surf_wave", None):
        r = SimpleNamespace(segments_json=segs, metrics_json=metr)
        assert SW.setzen(SimpleNamespace(sport_class=sp, session_uuid="x", trim_start_ms=0), r) is False
        assert r.segments_json == segs and r.metrics_json == metr
    for sp in ("ski_alpin", "snowboard_alpin"):
        r = SimpleNamespace(segments_json=segs, metrics_json=metr)
        assert SW.setzen(SimpleNamespace(sport_class=sp, session_uuid="x", trim_start_ms=0), r) is True
        g = json.loads(r.segments_json)[0]
        m = json.loads(r.metrics_json)
        assert g["distance_m"] == 400.0 and g["sw_n"] == 10 and m["num_segments"] == 1
        assert m["schwuenge"]["n"] == 10 and m["schwuenge"]["version"] == SW.VERSION
        # wiederholbar: alte sw_*-Felder werden ersetzt, nicht verdoppelt
        r2 = SimpleNamespace(segments_json=r.segments_json, metrics_json=r.metrics_json)
        SW.setzen(SimpleNamespace(sport_class=sp, session_uuid="x", trim_start_ms=0), r2)
        assert r2.segments_json == r.segments_json and r2.metrics_json == r.metrics_json


def test_rekorde_schnee():
    from app import sportrekorde as SR
    keys = [m.key for m in SR.JE_SPORT["ski_alpin"]]
    assert keys == ["ride_longest", "ride_farthest", "carve_last_max", "turns_ride_max"]
    assert [m.key for m in SR.JE_SPORT["snowboard_alpin"]] == keys
    assert [m.key for m in SR.JE_SPORT["sup"]] == ["ride_longest", "ride_farthest"]
    m = {x.key: x for x in SR.SCHNEE}
    # Rekord = Max. Last wie die Session-Seite: Beschleunigung vor GPS-Last vor Quer-g (10.12.2026)
    e = {"n": 40, "g_max": 0.83, "last_max": 1.3, "acc_max": 2.56, "max_lauf_n": 18}
    assert m["carve_last_max"].wert(e) == (2.56, 40.0) and m["turns_ride_max"].wert(e) == (18.0, 40.0)
    assert m["carve_last_max"].wert({"n": 40, "g_max": 0.83, "last_max": 1.3}) == (1.3, 40.0)
    assert m["carve_last_max"].wert({"n": 40, "g_max": 0.75}) == (1.25, 40.0)
    assert m["carve_last_max"].wert({"n": 0}) is None and m["turns_ride_max"].wert({"n": 0, "max_lauf_n": 0}) is None


def test_schwung_005_rand_halt_anschlag():
    """Fassung 005 (10.12.2026): keine Schwuenge in den ersten/letzten 5 s des Laufs und vor einem Halt; Sensor am
    Anschlag -> keine Sensor-Last (GPS bleibt)."""
    from app.analysis.bausteine import schwung_003 as V3, schwung_005 as V5
    t, lat, lon, v = _slalom(40, 20, 90, 10, gerade_s=1.0)
    gps = [[float(a) * 1000, float(b), float(c), float(d)] for a, b, c, d in zip(t, lat, lon, v)]
    a_ms, b_ms = gps[0][0], gps[-1][0]
    alle = V3.lauf(gps, a_ms, b_ms)
    neu = V5.lauf(gps, a_ms, b_ms)
    assert len(alle) >= 9 and 0 < len(neu) < len(alle)
    assert all(s["t0"] >= a_ms / 1000 + V5.RAND_S and s["t1"] <= b_ms / 1000 - V5.RAND_S for s in neu)
    # Halt mitten im Lauf: nach dem 5. Schwung steht der Fahrer -> dieser Schwung zaehlt nicht
    halt_t = alle[4]["t1"] + 1.5
    gps_halt = [[p[0], p[1], p[2], 0.0 if abs(p[0] / 1000 - halt_t) < 0.6 else p[3]] for p in gps]
    mit_halt = V5.lauf(gps_halt, a_ms, b_ms)
    assert not any(abs(s["t1"] - alle[4]["t1"]) < 0.01 for s in mit_halt)
    # Anschlag: Last-Reihe mit Marke im ersten behaltenen Schwung -> dort kein acc_max, sonst ja
    lt = np.arange(a_ms, b_ms, 250.0)
    lg = np.full(lt.size, 1.5)
    an = (lt >= neu[0]["t0"] * 1000) & (lt <= neu[0]["t1"] * 1000)
    mit = V5.lauf(gps, a_ms, b_ms, (lt, lg, an))
    assert "acc_max" not in mit[0] and all(s.get("acc_max") == 1.5 for s in mit[1:])
    assert all(s.get("acc_max") == 1.5 for s in V5.lauf(gps, a_ms, b_ms, (lt, lg)))


def test_schwung_006_vektormittel_halbe_sekunde(monkeypatch):
    """Fassung 006 (12.12.2026): Last = Betrag des 0,5-s-Vektormittels / Median-Betrag. Rattern (Rauschen um 1 g) hebt
    den Betrag je Probe, das Vektormittel nicht; ein 0,6-s-Scheitel mit 2 g bleibt fast ganz erhalten (005: 1-s-Mittel)."""
    import types as _t
    from app.analysis import timebase as TB
    from app.analysis.bausteine import schwung_005 as V5, schwung_006 as V6
    hz, n = 50.0, 3000
    rng = np.random.default_rng(1)
    a = np.zeros((n, 3))
    a[:, 2] = 1.0
    a += rng.normal(0, 0.4, (n, 3))          # Rattern
    a[1500:1530, 2] = 2.0                    # 0,6 s Scheitel mit 2 g
    tb = _t.SimpleNamespace(accel=a, t_accel_ms=np.arange(n) * 1000.0 / hz)
    monkeypatch.setattr(TB, "build_timebase_for_session", lambda s: tb)
    sess = _t.SimpleNamespace(trim_start_ms=0)
    t6, l6, an6 = V6.lastreihe(sess)
    t5, l5, _ = V5.lastreihe(sess)
    ruhig6 = float(np.median(l6[(t6 < 25000)]))
    ruhig5 = float(np.median(l5[(t5 < 25000)]))
    assert ruhig6 < ruhig5                   # Rattern zaehlt im Vektormittel weniger
    spitze6 = float(l6.max()) * float(np.median(np.linalg.norm(a, axis=1)))   # zurueck in Rohwert-g
    spitze5 = float(l5.max()) * float(np.median(np.linalg.norm(a, axis=1)))
    assert spitze6 > 1.6 and spitze6 > spitze5
    assert not an6.any() and len(t6) == len(l6) == len(an6)
