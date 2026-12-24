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


def test_pumps_aus_fuer_schnee():
    import json
    from types import SimpleNamespace
    from app.analysis.bausteine import pumpgleit_002 as PG
    from app.analysis.rechenwege import datei_fuer
    assert datei_fuer("snowboard_alpin", "pumpgleit", None) == "pumpgleit_002"
    assert datei_fuer("ski_alpin", "pumpgleit", None) == "pumpgleit_002"
    assert datei_fuer("pumpfoil", "pumpgleit", None) is None
    seg = {"pumps": 200, "pump_idx": [1, 2], "avg_pump_hz": 1.3, "longest_glide_s": 1.9, "glides": [[1, 2]],
           "sw_n": 7, "pg_pumps": 3}
    r = SimpleNamespace(
        pump_count=800, avg_cadence_hz=1.3, max_pump_hz=2.2, best_glide_s=1.87, best_glide_idx=3,
        accel_windows_json="[]", pg_version=None, pg_pump_count=None, pg_avg_cadence_hz=None, pg_best_glide_s=None,
        pg_best_glide_idx=None, tempo_hist_json="{}", segments_json=json.dumps([seg]),
        sensitivity_json=json.dumps({"light": {"num_runs": 1, "segments": [dict(seg)]}}),
        metrics_json=json.dumps({"avg_pump_hz": 1.3, "gleit_s": 4, "lifte": [], "abfahrten": 1}),
        track_geojson=json.dumps({"type": "Feature", "properties": {"speeds": [1], "pump_hz": [1.2]}}))
    assert PG.stufe(None, r) is True
    assert r.pump_count is None and r.best_glide_s is None and r.accel_windows_json is None
    g = json.loads(r.segments_json)[0]
    assert g["pumps"] is None and g["pump_idx"] == [] and g["longest_glide_s"] is None and g["sw_n"] == 7
    assert "pg_pumps" not in g
    assert json.loads(r.sensitivity_json)["light"]["segments"][0]["pumps"] is None
    m = json.loads(r.metrics_json)
    assert "avg_pump_hz" not in m and "gleit_s" not in m and m["abfahrten"] == 1
    assert "pump_hz" not in json.loads(r.track_geojson)["properties"]


def test_doppelaufnahme_ueberspringt_vorlage(monkeypatch):
    """Garmin-Import: die eigene Uhr-Aufnahme, die gleich in der Garmin-Session aufgeht, ist kein Gegenueber."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app import doppelaufnahme as DA
    t0 = datetime(2026, 12, 5, 13, 9, tzinfo=timezone.utc)
    mk = lambda i, dev: SimpleNamespace(id=i, user_id=2, device_id=dev, deleted=False, started_at=t0,  # noqa: E731
                                        ended_at=t0 + timedelta(minutes=44), sport_class="snowboard_alpin",
                                        data_quality="ok", session_uuid=str(i))
    g, eigene = mk(1, None), mk(2, 7)

    class Q:
        def filter(self, *a):
            return self

        def all(self):
            return [eigene]

    commits = []
    db = SimpleNamespace(query=lambda *a: Q(), commit=lambda: commits.append(1), rollback=lambda: None)
    monkeypatch.setattr(DA, "_gruppe", lambda s: "schnee")
    monkeypatch.setattr(DA, "_kennzahl", lambda s: (100, 100 if s is eigene else 0))
    assert DA.markieren(db, g, ausser=eigene.id) is None and g.data_quality == "ok"
    assert DA.markieren(db, g) == g.id      # ohne `ausser` verlor die Garmin-Session gegen ihre Vorlage (der Fehler)


def test_hoehenmeter_mit_hysterese():
    from app.analysis.bausteine import schwung_003 as S3
    from app.analysis.rechenwege import datei_fuer
    assert datei_fuer("snowboard_alpin", "schwung", None) in ("schwung_003", "schwung_004", "schwung_005", "schwung_006")   # 004 seit 07.12., 005 seit 10.12., 006 seit 12.12.2026
    h = [2000, 2001, 1999, 2000.5, 1990, 1980, 1981, 1979, 1950, 1952, 1960]   # Rauschen +-1 m zaehlt nicht
    ab, auf = S3.hoehenmeter(h)
    assert ab == 50 and auf == 10


def test_hoehe_je_lauf_und_in_presets():
    import numpy as np
    from app.analysis.bausteine import schwung_003 as S3
    seg = {"t_start_session_ms": 10_000, "t_end_session_ms": 70_000, "distance_m": 600.0, "duration_s": 60}
    hoehe = [[t * 1000, 2000.0 - max(0, t - 10) * 2.0] for t in range(0, 90)]    # ab 10 s 2 m/s bergab
    segs, summen = S3._laeufe([], [dict(seg)], 0, None, hoehe)
    assert segs[0]["sw_hm_ab"] == 120 and segs[0]["sw_gefaelle_pct"] == 20.0
    assert summen["hoehe"]["ab"] == 120 and summen["hoehe"]["max"] == 2000
    _, ohne = S3._laeufe([], [dict(seg)], 0, None, None)
    assert ohne["hoehe"] is None
    assert np.isfinite(segs[0]["sw_hoehe_unten"])


def _spur(punkte):
    """punkte: Liste (dauer_s, v_mps, kurs_grad, steig_mps) -> t_ms, lat, lon, v, hoehe"""
    t, x, y, z, v = [0.0], [0.0], [0.0], [1500.0], []
    for dauer, vm, kurs, steig in punkte:
        for _ in range(int(dauer)):
            k = math.radians(kurs)
            t.append(t[-1] + 1000.0); x.append(x[-1] + vm * math.sin(k)); y.append(y[-1] + vm * math.cos(k))
            z.append(z[-1] + steig); v.append(vm)
    v = [v[0]] + v
    lat = 47.0 + np.array(y) / 6371000.0 * 180 / math.pi
    lon = 13.0 + np.array(x) / (6371000.0 * math.cos(math.radians(47.0))) * 180 / math.pi
    return np.array(t), lat, lon, np.array(v), [[a, b] for a, b in zip(t, z)]


def test_halt_im_lift_teilt_nicht():
    from app.analysis.bausteine import detect_v2_003 as D3
    t, lat, lon, v, _ = _spur([(200, 4.5, 30, 0), (60, 0.0, 30, 0), (200, 4.5, 30, 0)])
    m = D3.lifte_bestimmen(t, lat, lon, v)                       # ohne Hoehe
    assert len(D3._stuecke(m)) == 1 and m.mean() > 0.95


def test_schlepplift_ueber_hoehe():
    from app.analysis.bausteine import detect_v2_003 as D3
    # kurvig + kurz (80 s) -> Geometrie allein findet ihn nicht, die Hoehe schon (+0,5 m/s)
    teile = [(10, 1.6, k, 0.5) for k in (0, 25, 50, 25, 0, -25, -50, -25)]
    t, lat, lon, v, hoehe = _spur(teile)
    assert not D3.lift_maske(t, lat, lon, v).any()
    m = D3.lifte_bestimmen(t, lat, lon, v, hoehe)
    assert m.mean() > 0.8


def test_abfahrt_bleibt_mit_hoehe():
    from app.analysis.bausteine import detect_v2_003 as D3
    teile = [(4, 9.0, k, -2.5) for k in (150, 210) * 20]       # Schwuenge bergab
    t, lat, lon, v, hoehe = _spur(teile)
    assert not D3.lifte_bestimmen(t, lat, lon, v, hoehe).any()


def test_fusswege_zaehlen_nicht_als_abfahrt():
    """Fassung 005 (24.12.2026): Weg vom Parkplatz (5 km/h) ist keine Abfahrt; langsame Abfahrt (10 km/h) bleibt."""
    from app.analysis.bausteine import detect_v2_004 as D4
    from app.analysis.bausteine import detect_v2_005 as D5
    from app.analysis.paddellauf import v2_parameter
    from app.analysis.rechenwege import datei_fuer
    from app.analysis.timebase import build_timebase

    def spur(tempi):
        gps, d = [], 0.0
        for i, v in enumerate(tempi):
            d += v
            quer = 6.0 * math.sin(i / 6.0) if v > 3 else 0.0        # Schwuenge, sonst waere es ein Lift
            gps.append([i * 1000, 47.0 - d / 111195.0, 13.0 + quer / 75800.0, v, 0, 4.0])
        return gps
    gehen, schnell, langsam = 5 / 3.6, 12.0, 10 / 3.6
    gps = spur([0] * 20 + [gehen] * 60 + [0] * 30 + [schnell] * 80 + [0] * 30 + [langsam] * 60 + [0] * 20)
    for D, laeufe, wege in ((D4, 3, None), (D5, 2, 1)):
        tb = build_timebase(gps, np.zeros((0, 3), dtype=np.int16), 2048, None)
        r = D.detect_v2(tb, judge_fremdkraft=False, max_foil_speed=80 / 3.6, run_max_kmh=130, **v2_parameter())
        assert len(r["segments"]) == laeufe == r["metrics"]["num_segments"] == r["metrics"]["abfahrten"]
        if wege is not None:
            assert len(r["metrics"]["fusswege"]) == wege and r["metrics"]["fusswege"][0]["kmh"] < 8
            assert r["foiling_time_s"] < 160 and r["segments"][0]["max_speed_mps"] > 10
    assert datei_fuer("snowboard_alpin", "detect_v2", None) == datei_fuer("ski_alpin", "detect_v2", None) == "detect_v2_005"
    assert datei_fuer("pumpfoil", "detect_v2", None) != "detect_v2_005"
