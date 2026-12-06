"""Sensor-Pausen ohne Ankuendigung (06.12.2026): die Uhr liefert die volle Rate, solange der Sensor laeuft, pausiert ihn
aber minutenlang (Wear OS, Energiesparen). Geprueft: die Zeitachse laesst die Pausen als Luecke stehen statt die Proben
darueber zu dehnen (timebase.PAUSE_*), lueckenlose Aufnahmen bleiben bitgleich, und die Beschleunigung wird JE LAUF
benutzt (detect_v2: Laeufe in Pausen aus dem GPS; run_analysis: Pumps nur fuer Laeufe mit genug Messwerten).
"""
import base64
import math

import numpy as np

from app.analysis.timebase import (LAUF_ACCEL_MIN, PAUSE_MIN_S, _accel_chunk_axis, abdeckung_anteil, abgedeckt,
                                   build_timebase)

HZ = 26.0   # Wear liefert ~26 Hz bei 25 angefordert


def _alte_achse(counts, t0):
    """So rechnete die Achse vor dem 06.12.: Rate je Block = Werte / Abstand, der letzte erbt die des vorletzten."""
    idx = sorted(counts)
    t = np.array([t0[i] for i in idx], float)
    n = np.array([counts[i] for i in idx], float)
    r = np.empty(len(idx))
    r[:-1] = n[:-1] / (np.diff(t) / 1000.0)
    r[-1] = r[-2]
    return np.concatenate([t[k] + np.arange(int(n[k])) / r[k] * 1000.0 for k in range(len(idx))])


def _wear_bloecke(plan, hz=HZ):
    """plan: Liste (Sekunden Sensor an, Sekunden Pause danach). Bloecke nach ZEIT wie Wear (alle 10 s), t0 = erste Probe."""
    counts, t0, t, i = {}, {}, 0.0, 0
    for an, pause in plan:
        rest = an
        while rest > 1e-9:
            d = min(10.0, rest)
            counts[i], t0[i] = int(round(d * hz)), int(round(t * 1000))
            t += d
            rest -= d
            i += 1
        t += pause
    return counts, t0, t


def test_lueckenlos_bitgleich():
    """Normaler Fall: keine Pause -> exakt die alte Achse, keine Abdeckung."""
    rng = np.random.default_rng(1)
    counts, t0, t = {}, {}, 0.0
    for i in range(40):
        n = int(rng.integers(245, 266))                 # schwankende Blockgroesse, lueckenlos
        counts[i], t0[i] = n, int(round(t))
        t += n / HZ * 1000.0
    info = {}
    neu, hz, grund = _accel_chunk_axis(counts, t0, 25.0, t, info=info)
    assert np.array_equal(neu, _alte_achse(counts, t0))
    assert grund == "t0_ms je Chunk" and info == {}


def test_pausen_bleiben_luecke():
    """Wear-Muster: 8 s Sensor, 60 s Pause, immer wieder. Alt: Median-Rate ~3 Hz -> Achse verworfen (Band). Neu: exakt,
    jeder Block ab t0 mit der vollen Rate, dazwischen Luecken."""
    plan = [(30, 0), (8, 60), (25, 0), (6, 90), (40, 0), (7, 45), (20, 0), (9, 120), (30, 0)]
    counts, t0, ende = _wear_bloecke(plan)
    info = {}
    t, hz, grund = _accel_chunk_axis(counts, t0, 25.0, ende * 1000, info=info)
    assert t is not None and "Sensor-Pausen" in grund
    assert abs(hz - HZ) < 0.3 and abs(info["ref_hz"] - HZ) < 0.3
    assert info["pausen"] == 4
    # Block vor der ersten Pause (Index 3, ab 30 s): 8 s Daten, endet bei ~38 s, nicht erst bei 98 s
    grenzen = np.concatenate([[0], np.cumsum([counts[i] for i in sorted(counts)])])
    letzte_probe = t[grenzen[4] - 1]
    assert abs(letzte_probe - 38_000) < 100
    assert t[grenzen[4]] - letzte_probe > PAUSE_MIN_S * 1000     # die Pause ist eine Luecke
    # Abdeckung = Summe der Sensor-Zeiten
    abd = info["abdeckung"]
    assert abs(sum(b - a for a, b in abd) / 1000.0 - sum(an for an, _ in plan)) < 1.0
    assert abdeckung_anteil(abd, 40_000, 90_000) == 0.0
    assert abdeckung_anteil(abd, 0, 30_000) == 1.0


def test_build_timebase_pausen_achse_und_fenster():
    plan = [(30, 0), (8, 60), (30, 0), (6, 200), (30, 0)]
    counts, t0, ende = _wear_bloecke(plan)
    acc = np.zeros((sum(counts.values()), 3), dtype=np.int16)
    gps = [[int(x), 54.0, 10.0, 0.0, None, 5.0] for x in range(0, int(ende * 1000) + 1000, 1000)]
    tb = build_timebase(gps, acc, 2048, 25, chunk_counts=counts, t0_by_index=t0, trim_start_ms=20_000)
    assert tb.source == "exact_chunks" and tb.abdeckung is not None
    assert tb.abdeckung[0][0] == 20_000.0                     # auf das Auswertefenster gekappt
    assert abs(tb.accel_hz - HZ) < 0.3


def test_raten_senkung_bleibt_gedehnt():
    """Die Uhr senkt die Rate wirklich (Wear 50 -> 25 Hz, Session A in DATA-PIPELINE §9.1): halb so viele Werte je 10 s,
    aber kein Loch ueber PAUSE_MIN_S -> wie bisher."""
    counts, t0, t = {}, {}, 0.0
    for i in range(60):
        counts[i] = 251 if 20 <= i < 40 else 502
        t0[i] = int(round(t))
        t += 10_000.0
    neu, _, grund = _accel_chunk_axis(counts, t0, 25.0, t)
    assert np.array_equal(neu, _alte_achse(counts, t0)) and "Pausen" not in grund


def test_voller_block_fester_groesse_bleibt_gedehnt():
    """Garmin-App: Bloecke fester Groesse (1500). Ein VOLLER Block vor einer Pause sagt nicht, wo die Pause in ihm lag."""
    counts = {i: 1500 for i in range(12)}
    t0, t = {}, 0.0
    for i in range(12):
        t0[i] = int(round(t))
        t += 60_000.0 + (90_000.0 if i == 5 else 0.0)
    neu, _, grund = _accel_chunk_axis(counts, t0, 25.0, t)
    assert np.array_equal(neu, _alte_achse(counts, t0)) and "Pausen" not in grund


def test_ref_weit_weg_von_der_angeforderten_rate_keine_pausen_achse():
    """Nachlade-Schuebe mit Sekunden-Abstand ergeben „Raten" von hunderten Hz -> keine belastbare Referenz."""
    counts, t0, t = {}, {}, 0.0
    for i in range(30):
        counts[i] = 300
        t0[i] = int(round(t))
        t += 1000.0 if i % 3 else 60_000.0
    neu, _, grund = _accel_chunk_axis(counts, t0, 50.0, t)
    assert neu is None or "Pausen" not in grund


def test_abgedeckt_je_zeitpunkt():
    abd = [(0.0, 10_000.0), (50_000.0, 60_000.0)]
    m = abgedeckt(abd, np.array([0, 5000, 10_000, 10_001, 30_000, 55_000, 61_000]))
    assert m.tolist() == [True, True, True, False, False, True, False]
    assert abgedeckt(None, np.array([1, 2])).all()


# --- Laufe in Pausen: detect_v2 -----------------------------------------------------------------------------------

def _gps_fahrt(abschnitte):
    """abschnitte: (Sekunden, Tempo m/s). 1-Hz-GPS mit Bewegung nach Osten."""
    lat, lon, t, out = 54.0, 10.0, 0, []
    for dauer, v in abschnitte:
        for _ in range(int(dauer)):
            out.append([t * 1000, lat, lon, v, 130, 4.0])
            lon += v / (111_320.0 * math.cos(math.radians(lat)))
            t += 1
    return out


def test_detect_v2_lauf_in_pause_aus_gps():
    """Ein Lauf liegt ganz in einer Sensor-Pause: mit Pausen-Achse findet ihn die GPS-Heuristik (Sportart erlaubt das),
    ohne Erlaubnis gar nicht. Die Fremdkraft-Frage entscheidet dort nicht das Modell."""
    from app.analysis.detect_v2 import detect_v2
    gps = _gps_fahrt([(60, 0.0), (90, 4.2), (60, 0.0), (90, 4.2), (60, 0.0)])
    # Sensor: 0-150 s an (deckt Lauf 1), 150-360 s Pause (Lauf 2 bei 210-300 s), danach an
    counts, t0, _ = _wear_bloecke([(148, 212), (10, 0)])     # der Block vor der Pause ist angefangen (8 s)
    acc = np.zeros((sum(counts.values()), 3), dtype=np.int16)
    acc[:, 2] = 2048
    tb = build_timebase(gps, acc, 2048, 25, chunk_counts=counts, t0_by_index=t0)
    assert tb.abdeckung is not None
    mit = detect_v2(tb, use_model=True, gps_in_pausen=True)
    ohne = detect_v2(tb, use_model=True, gps_in_pausen=False)
    in_pause = lambda r: [g for g in r["segments"] if g["t_start_ms"] >= 150_000 and g["t_end_ms"] <= 360_000]  # noqa: E731
    assert len(in_pause(mit)) == 1
    assert in_pause(ohne) == []


def test_detect_v2_ohne_pausen_unveraendert():
    """Lueckenlose Aufnahme: der Schalter gps_in_pausen wirkt nicht."""
    from app.analysis.detect_v2 import detect_v2
    gps = _gps_fahrt([(60, 0.0), (90, 4.2), (60, 0.0)])
    counts = {i: int(10 * HZ) for i in range(21)}
    t0 = {i: i * 10_000 for i in range(21)}
    acc = np.zeros((sum(counts.values()), 3), dtype=np.int16)
    acc[:, 2] = 2048
    tb = build_timebase(gps, acc, 2048, 25, chunk_counts=counts, t0_by_index=t0)
    assert tb.abdeckung is None
    a = detect_v2(tb, use_model=True, gps_in_pausen=True)
    b = detect_v2(tb, use_model=True, gps_in_pausen=False)
    assert [(g["t_start_ms"], g["t_end_ms"]) for g in a["segments"]] == \
           [(g["t_start_ms"], g["t_end_ms"]) for g in b["segments"]]


# --- Accel je Lauf: run_analysis ----------------------------------------------------------------------------------

def _accel_b64(n, hz=HZ, scale=2048):
    t = np.arange(n) / hz
    z = (scale + np.sin(2 * math.pi * 1.5 * t) * 0.5 * scale).astype("<i2")
    inter = np.zeros(n * 3, dtype="<i2")
    inter[2::3] = z
    return base64.b64encode(inter.tobytes()).decode()


def test_run_analysis_accel_je_lauf(client, monkeypatch):
    """Zwei Laeufe: der erste mit Sensor, der zweite ganz in einer Pause. Der zweite bekommt keine Pumps (None,
    accel_fehlt), die Session traegt `accel_je_lauf`; `detection` bleibt bei den bekannten Werten."""
    from app import models
    from app.analysis import run_analysis
    from app.db import SessionLocal

    monkeypatch.setenv("DETECTOR_V2", "1")      # wie in Produktion (server/.env)
    monkeypatch.setenv("DETECTOR_V3", "1")
    r = client.post("/api/auth/register", json={"email": "pausen@test.de", "password": "supersecret"})
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    code = client.post("/api/devices/pairing-code", headers=auth).json()["code"]
    dev = {"X-Device-Token": client.post("/api/devices/pair", json={"code": code, "label": "Wear OS"}).json()["device_token"]}
    uuid = "uuid-accel-pausen"
    assert client.post("/api/ingest/session", headers=dev, json={
        "session_uuid": uuid, "started_at": "2026-12-06T10:00:00Z", "accel_hz": 25, "sport": "pumpfoil"}).status_code == 200
    gps = _gps_fahrt([(60, 0.0), (90, 4.2), (60, 0.0), (90, 4.2), (60, 0.0)])
    assert client.post(f"/api/ingest/session/{uuid}/chunk", headers=dev, json={
        "index": 0, "kind": "gps", "encoding": "json", "data": gps}).status_code == 200
    # Sensor 0-148 s (Lauf 1 bei 60-150 s), Pause 148-355 s (Lauf 2 bei 210-300 s), 355-360 s ein kurzer Block
    counts, t0, _ = _wear_bloecke([(148, 207), (5, 0)])
    for i in sorted(counts):
        assert client.post(f"/api/ingest/session/{uuid}/chunk", headers=dev, json={
            "index": i + 1, "kind": "accel", "encoding": "int16-b64", "t0_ms": t0[i],
            "data": _accel_b64(counts[i])}).status_code == 200
    db = SessionLocal()
    try:
        s = db.query(models.Session).filter_by(session_uuid=uuid).one()
        res = run_analysis(db, s, final=True)
        import json
        m = json.loads(res.metrics_json)
        segs = json.loads(res.segments_json)
    finally:
        db.close()
    assert m["accel_axis"] == "exact_chunks" and m["accel_je_lauf"]["min_anteil"] == LAUF_ACCEL_MIN
    zwei = [g for g in segs if g["t_start_session_ms"] >= 160_000]
    assert zwei, "Lauf in der Pause muss aus dem GPS kommen"
    # model, sobald ein Lauf mit Beschleunigung ausgewertet wurde, sonst wie bisher gps_only (nur bekannte Werte)
    assert res.detection == ("model" if m["accel_je_lauf"]["mit"] > 0 else "gps_only")
    for g in segs:
        if g["accel_anteil"] < LAUF_ACCEL_MIN:
            assert g.get("pumps") is None and not g.get("pump_idx")
    assert all(g["accel_anteil"] < LAUF_ACCEL_MIN for g in zwei)
