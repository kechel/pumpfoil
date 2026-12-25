"""Skitour (ski_touring, 25.12.2026): Mindest-Hoehenverlust je Abfahrt, Aufstieg ist kein Lift, Aufstieg als eigene Zahl."""
import json
import math
from types import SimpleNamespace

import numpy as np

from app.analysis.bausteine import detect_v2_005 as D5
from app.analysis.bausteine import detect_v2_006 as D6
from app.analysis.bausteine import schwung_007 as S7
from app.analysis.paddellauf import v2_parameter
from app.analysis.rechenwege import datei_fuer
from app.analysis.timebase import build_timebase


def _tour(teile):
    """teile: (dauer_s, v_mps, steig_mps) -> (gps, hoehe), leichtes Schlaengeln, sonst griffe schon die Lift-Geometrie."""
    gps, hoehe, d, z = [], [], 0.0, 1500.0
    for dauer, v, steig in teile:
        for _ in range(dauer):
            i = len(gps)
            quer = 6.0 * math.sin(i / 6.0) if v > 3 else 0.0
            gps.append([i * 1000, 47.0 - d / 111195.0, 13.0 + quer / 75800.0, v, 120, 4.0])
            hoehe.append([i * 1000, z])
            d += v
            z += steig
    return gps, hoehe


def _rechne(D, gps, hoehe):
    tb = build_timebase(gps, np.zeros((0, 3), dtype=np.int16), 2048, None)
    return D.detect_v2(tb, judge_fremdkraft=False, max_foil_speed=80 / 3.6, run_max_kmh=110, hoehe=hoehe, **v2_parameter())


# stehen, Aufstieg 4 km/h + 0,15 m/s, stehen, flach schieben 14 km/h, stehen, Abfahrt 29 km/h -1,5 m/s, stehen
TOUR = [(20, 0, 0), (600, 1.1, 0.15), (30, 0, 0), (60, 4.0, 0), (30, 0, 0), (60, 8.0, -1.5), (30, 0, 0)]


def test_rechenweg():
    assert datei_fuer("ski_touring", "detect_v2", None) == "detect_v2_006"
    assert datei_fuer("ski_touring", "schwung", None) == "schwung_008"
    assert datei_fuer("ski_touring", "pumpgleit", None) == "pumpgleit_002"
    assert datei_fuer("ski_alpin", "detect_v2", None) == "detect_v2_005"      # alpin unveraendert


def test_flaches_schieben_ist_keine_abfahrt():
    gps, hoehe = _tour(TOUR)
    assert len(_rechne(D5, gps, hoehe)["segments"]) == 2
    r = _rechne(D6, gps, hoehe)
    assert r["algo_version"].endswith("006") and len(r["segments"]) == 1 == r["metrics"]["abfahrten"]
    assert r["segments"][0]["max_5s"] > 6
    flach = [w for w in r["metrics"]["fusswege"] if w.get("grund") == "flach"]
    assert len(flach) == 1 and abs(flach[0]["hm_ab"]) < 1
    assert r["foiling_distance_m"] < 600                                     # Strecke ohne das flache Stueck
    assert len(_rechne(D6, gps, None)["segments"]) == 2                      # ohne Hoehe wie bisher


def test_steiler_aufstieg_ist_kein_lift_schlepplift_schon():
    steil = _tour([(20, 0, 0), (400, 1.2, 0.3), (20, 0, 0)])                 # 1080 Hm/h auf Fellen
    assert _rechne(D5, *steil)["metrics"]["lifte"] and not _rechne(D6, *steil)["metrics"]["lifte"]
    lift = _tour([(20, 0, 0), (300, 2.8, 0.6), (20, 0, 0)])
    assert len(_rechne(D6, *lift)["metrics"]["lifte"]) == 1


def test_aufstieg_zahlen():
    gps, hoehe = _tour(TOUR)
    auf, ab = S7.aufstieg(gps, hoehe)
    assert abs(auf["hm"] - 90) <= 3 and abs(ab - 90) <= 3 and auf["anzahl"] == 1
    assert abs(auf["zeit_s"] - 600) <= 30 and abs(auf["weg_m"] - 660) <= 40 and abs(auf["hm_h"] - 540) <= 40
    # Pause mitten im Aufstieg ist keine Gehzeit, Zittern der Hoehe keine Hoehenmeter
    gps, hoehe = _tour([(300, 1.1, 0.15), (600, 0, 0), (300, 1.1, 0.15)])
    rng = np.random.default_rng(3)
    hoehe = [[t, z + float(rng.normal(0, 1.0))] for t, z in hoehe]
    auf, ab = S7.aufstieg(gps, hoehe)
    assert abs(auf["hm"] - 90) <= 4 and ab == 0 and abs(auf["zeit_s"] - 600) <= 40
    # Uhr meldet beim Gehen 0 km/h: zaehlt trotzdem (Position)
    auf0, _ = S7.aufstieg([[p[0], p[1], p[2], 0.0] for p in gps], hoehe)
    assert auf0 == auf


def test_aufstieg_ohne_lift_und_im_zuschnitt():
    gps, hoehe = _tour([(300, 2.8, 0.6), (60, 0, 0), (300, 1.1, 0.15)])
    auf, _ = S7.aufstieg(gps, hoehe, lifte=[(0, 300_000)])
    assert abs(auf["hm"] - 45) <= 3
    auf, _ = S7.aufstieg(gps, hoehe, a_ms=510_000)
    assert abs(auf["hm"] - 22) <= 3 and auf["hm_h"] is None                  # unter 5 min keine Hoehenmeter je Stunde
    assert S7.aufstieg(gps, None) == (None, 0.0)


def test_setzen_schreibt_aufstieg(monkeypatch):
    from app import gelaende, storage
    gps, hoehe = _tour(TOUR)
    monkeypatch.setattr(storage, "load_gps", lambda *a, **k: gps)
    monkeypatch.setattr(gelaende, "fuer_session", lambda s: (hoehe, {"quelle": "gelaende", "modell": "m"}))
    sess = SimpleNamespace(sport_class="ski_touring", session_uuid="x", trim_start_ms=None, trim_end_ms=None, id=1)
    r = SimpleNamespace(segments_json=json.dumps(_rechne(D6, gps, hoehe)["segments"], default=float), sensitivity_json=None,
                        metrics_json=json.dumps({"lifte": []}))
    assert S7.setzen(sess, r) is True
    m = json.loads(r.metrics_json)
    assert m["aufstieg"]["hm"] == m["hoehe"]["ab"] == 90 or abs(m["aufstieg"]["hm"] - 90) <= 3
    assert m["schwuenge"]["version"] == "schwung-6"


def test_verborgener_ort_ohne_kachel(client):
    """Bei „Ort verbergen" gehen weder die Gelaendekachel noch der Kuestenabstand hinaus."""
    from app.api.sessions import _analysis_out
    felder = dict.fromkeys(("foiling_time_s", "foiling_distance_m", "sensitivity_json", "segments_json", "track_geojson",
                            "accel_windows_json", "start_attempts_json", "pg_version", "total_distance_m", "max_speed_mps",
                            "pump_count", "avg_cadence_hz", "num_runs", "best_distance_m", "sprint_json", "pg_pump_count",
                            "pg_avg_cadence_hz"))
    r = SimpleNamespace(**{**felder, "id": 1, "algo_version": "t", "metrics_json": json.dumps(
        {"hoehe_fehlt": {"grund": "nicht_freigegeben", "kacheln": ["N47E013"]}, "sportregel": {"kueste_km": 300.6}})})
    offen = _analysis_out(r, slim=True).metrics
    assert offen["hoehe_fehlt"]["kacheln"] and offen["sportregel"]
    zu = _analysis_out(r, slim=True, ort_verbergen=True).metrics
    assert zu["hoehe_fehlt"] == {"grund": "nicht_freigegeben"} and "sportregel" not in zu


def test_sportzahlen_ohne_fahrzeit_je_abfahrt_eine_fahrt():
    """„Fahrzeit in Bewegung" ab 4 km/h waere kuerzer als die Gehzeit im Aufstieg -> bei Skitouren gibt es sie nicht."""
    from app.sportzahlen import berechnen
    n = 400
    track = {"geometry": {"coordinates": [[13.0, 47.0 - i * 2e-5] for i in range(n)]}, "properties": {"speeds_mps": [2.0] * n}}
    segs = [{"t_start_ms": a * 1000, "duration_s": 50, "distance_m": 110, "i_start": a, "i_end": a + 50} for a in (50, 200)]
    tour = berechnen("schnee", segs, track, 900.0, 100.0, sport="ski_touring")
    assert len(tour["fahrten"]) == 2 and not {"fahrzeit_s", "tempo_kmh", "foil_anteil"} & set(tour)
    alpin = berechnen("schnee", segs, track, 900.0, 100.0, sport="ski_alpin")
    assert len(alpin["fahrten"]) == 1 and alpin["fahrzeit_s"]


def test_liste_der_aufstiege(monkeypatch):
    """schwung_008: jeder Aufstieg einzeln, zusammen die Summe aus 007 (auch mit Lift dazwischen)."""
    from app import gelaende, storage
    from app.analysis.bausteine import schwung_008 as S8
    gps, hoehe = _tour([(400, 1.1, 0.15), (60, 8.0, -1.0), (30, 0, 0), (300, 2.8, 0.6), (60, 8.0, -1.0), (600, 1.1, 0.1)])
    lift = [(490_000, 790_000)]
    a7, ab7 = S7.aufstieg(gps, hoehe, lifte=lift)
    a8, ab8 = S8.aufstieg(gps, hoehe, lifte=lift)
    li = a8["liste"]
    assert ab7 == ab8 and {k: a8[k] for k in ("hm", "zeit_s", "weg_m", "hm_h")} == {k: a7[k] for k in ("hm", "zeit_s", "weg_m", "hm_h")}
    assert len(li) == 2 == a8["anzahl"] and abs(sum(x["hm"] for x in li) - a7["hm"]) <= 1
    assert abs(sum(x["zeit_s"] for x in li) - a7["zeit_s"]) <= 1 and li[0]["t_end_session_ms"] < 490_000 < li[1]["t_start_session_ms"]
    assert abs(li[0]["hm"] - 60) <= 3 and abs(li[0]["steigung_pct"] - 13.6) < 1.5
    assert li[0]["art"] == "auf" and abs(li[0]["avg_speed_mps"] - 1.1) < 0.1
    monkeypatch.setattr(storage, "load_gps", lambda *a, **k: gps)
    monkeypatch.setattr(gelaende, "fuer_session", lambda s: (hoehe, {"quelle": "gelaende", "modell": "m"}))
    # Zuschnitt ab 20 s: Index und Zeiten im Zuschnitt, Session-ms unveraendert
    sess = SimpleNamespace(sport_class="ski_touring", session_uuid="x", trim_start_ms=20_000, trim_end_ms=None, id=1,
                           excluded_ranges=None)
    n = len(gps) - 20
    track = {"geometry": {"coordinates": [[p[2], p[1]] for p in gps[20:]]}, "properties": {"speeds": {"3": [p[3] for p in gps[20:]]}}}
    r = SimpleNamespace(segments_json="[]", sensitivity_json=None, track_geojson=json.dumps(track),
                        metrics_json=json.dumps({"lifte": [{"t_start_ms": 490_000, "t_end_ms": 790_000}]}))
    assert S8.setzen(sess, r)
    li = json.loads(r.metrics_json)["aufstieg"]["liste"]
    assert len(li) == 2
    for x in li:
        assert 0 <= x["i_start"] < x["i_end"] < n and x["t_start_ms"] == x["i_start"] * 1000 == x["t_start_session_ms"] - 20_000
        assert x["duration_s"] == x["i_end"] - x["i_start"] and x["max_speed_mps"] >= 1.1


def test_ausgabe_ohne_fahrten():
    """Skitour: „Fahrten" waeren die Abfahrten noch einmal (Jan 25.12.2026)."""
    from app.api.sessions import _sport_zahlen
    assert _sport_zahlen(SimpleNamespace(sport_class="ski_touring"), SimpleNamespace(track_geojson=None), [], 0.0) is None
