"""Seilspringen (jump_rope, 26.12.2026): Serien, Spruenge und Takt nur aus der Beschleunigung, auch ohne GPS; Ort verborgen, kein
Spot, kein Foilen."""
import base64
import json

import numpy as np
import pytest

from app.analysis.bausteine import pumpgleit_003 as P3
from app.analysis.bausteine import pumpgleit_004 as P
from app.analysis.rechenwege import datei_fuer


def _signal(plan, hz=25.0, rausch=0.03):
    """plan: (Spruenge, Takt/min) = Serie, (Sekunden, None) = Ruhe -> (t in s, xyz in g). Je Sprung ein Stoss, Handgelenk kreist."""
    x = []
    for a, takt in plan:
        if takt is None:
            n = int(a * hz)
            x.append(np.stack([np.zeros(n), np.zeros(n), np.ones(n)], 1))
        else:
            f = takt / 60.0
            t = np.arange(int(a / f * hz)) / hz
            w = 2 * np.pi * f * t
            x.append(np.stack([0.9 * np.sin(w), 0.5 * np.cos(w) + 0.2 * np.sin(2 * w), 1.6 - 0.9 * np.cos(w)], 1))
    x = np.concatenate(x)
    return np.arange(len(x)) / hz, x + np.random.default_rng(1).normal(0, rausch, x.shape)


PLAN = [(5, None), (20, 120), (5, None), (42, 130), (6, None), (2, 110), (5, None), (8, 100), (5, None)]


def test_rechenweg():
    assert datei_fuer("jump_rope", "pumpgleit", None) == "pumpgleit_004"
    assert datei_fuer("pumpfoil", "pumpgleit", None) not in ("pumpgleit_003", "pumpgleit_004")
    assert datei_fuer("ski_alpin", "pumpgleit", None) == "pumpgleit_002"


@pytest.mark.parametrize("P", [P3, P])
@pytest.mark.parametrize("hz", [25.0, 50.0, 100.0])
def test_zaehlt_spruenge(hz, P):
    s, versuche = P.serien(*_signal(PLAN, hz))
    assert [abs(a["spruenge"] - n) <= 1 for a, n in zip(s, (20, 42, 8))] == [True] * 3 and len(s) == 3
    assert versuche == 1                                                     # die zwei Spruenge
    assert all(abs(a["takt_min"] - t) < 4 for a, t in zip(s, (120, 130, 100)))


def test_ruhe_und_unrhythmisches_zaehlt_nicht():
    assert P.serien(*_signal([(60, None)])) == ([], 0)
    t, x = _signal([(5, None)])
    rng = np.random.default_rng(4)
    wild = np.cumsum(rng.normal(0, 0.35, (int(8 * 25), 3)), 0)
    wild = np.concatenate([x, x[:1] + wild - wild.mean(0), x])
    s, _ = P.serien(np.arange(len(wild)) / 25.0, wild)
    assert sum(a["spruenge"] for a in s) <= 6


def test_an_und_ausschwingen_ist_kein_sprung():
    """Fassung 004: halb so starke Bewegungen direkt vor und nach der Serie zaehlen nicht, in 003 zaehlten sie mit."""
    def schwung(t):
        w = 2 * np.pi * 2.0 * t
        return np.stack([0.9 * np.sin(w), 0.5 * np.cos(w) + 0.2 * np.sin(2 * w), -0.9 * np.cos(w)], 1)
    ruhe = np.tile([0.0, 0.0, 1.0], (100, 1))
    klein = np.arange(12) / 25.0
    serie = schwung(np.arange(int(15 / 2.0 * 25)) / 25.0) + [0, 0, 1.6]
    x = np.concatenate([ruhe, 0.38 * schwung(klein) + [0, 0, 1.45], serie, 0.38 * schwung(klein) + [0, 0, 1.45], ruhe])
    x = x + np.random.default_rng(2).normal(0, 0.03, x.shape)
    t = np.arange(len(x)) / 25.0
    alt, neu = P3.serien(t, x)[0], P.serien(t, x)[0]
    assert len(neu) == 1 and abs(neu[0]["spruenge"] - 15) <= 1 and alt[0]["spruenge"] > neu[0]["spruenge"]


def test_gebunden_an_fassung_004():
    assert P.zusammenfassung([], 0)["v"] == "seil-2" and P3.zusammenfassung([], 0)["v"] == "seil-1"


def test_gedehnter_blockanfang():
    """Sensor lief im ersten Block erst spaeter an: die Achse zieht die Werte auseinander, der Takt muss trotzdem stimmen."""
    t, x = _signal([(2, None), (12, 120), (2, None), (30, 120), (3, None)])
    n = 225
    gedehnt = t.copy()
    gedehnt[:n] = t[:n] * 1.7
    gedehnt[n:] = t[n:] + t[n] * 0.7
    s, _ = P.serien(gedehnt, x)
    assert len(s) == 2 and abs(s[0]["takt_min"] - 120) < 5 and abs(s[1]["spruenge"] - 30) <= 1


def _aufnahme(client, name, gps, sport_uhr="jump_rope"):
    r = client.post("/api/auth/register", json={"email": f"{name}@test.de", "password": "supersecret"})
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    code = client.post("/api/devices/pairing-code", headers=auth).json()["code"]
    dev = {"X-Device-Token": client.post("/api/devices/pair", json={"code": code, "label": "Wear OS"}).json()["device_token"]}
    uuid = f"uuid-{name}"
    assert client.post("/api/ingest/session", headers=dev, json={
        "session_uuid": uuid, "started_at": "2026-12-26T10:00:00Z", "accel_hz": 25, "sport": "pumpfoil",
        "sport_class": sport_uhr}).status_code == 200
    t, x = _signal(PLAN)
    if gps:
        punkte = [[i * 1000, 47.5 + 1e-6 * (i % 3), 8.5, 0.0, 120 + i // 5, 5.0] for i in range(int(t[-1]) + 1)]
        assert client.post(f"/api/ingest/session/{uuid}/chunk", headers=dev, json={
            "index": 0, "kind": "gps", "encoding": "json", "data": punkte}).status_code == 200
    roh = np.round(x * 2048).astype("<i2")
    for k in range(0, len(roh), 250):
        assert client.post(f"/api/ingest/session/{uuid}/chunk", headers=dev, json={
            "index": k // 250 + 1, "kind": "accel", "encoding": "int16-b64", "t0_ms": k * 40,
            "data": base64.b64encode(roh[k:k + 250].tobytes()).decode()}).status_code == 200
    return auth, uuid


@pytest.mark.parametrize("gps", [True, False])
def test_ganze_auswertung(client, monkeypatch, gps):
    from app import models
    from app.analysis import run_analysis
    from app.db import SessionLocal
    from app.spots import ist_zugeordnet, spot_berechtigt
    monkeypatch.setenv("DETECTOR_V2", "1")
    monkeypatch.setenv("DETECTOR_V3", "1")
    auth, uuid = _aufnahme(client, f"seil-{'mit' if gps else 'ohne'}", gps)
    with SessionLocal() as db:
        s = db.query(models.Session).filter_by(session_uuid=uuid).one()
        assert s.sport_class == "jump_rope" and s.ort_sichtbarkeit == "hide"
        r = run_analysis(db, s, final=True)
        assert r.num_runs == 3 and s.is_pumpfoil is False and r.pump_count is None and r.foiling_distance_m == 0
        assert not ist_zugeordnet(s) and not spot_berechtigt(s, r.num_runs)
        assert len(json.loads(r.segments_json)) == (3 if gps else 0)         # aeltere Apps: kein Lauf ohne Spur
        sid = s.id
    a = client.get(f"/api/sessions/{sid}", headers=auth).json()["analysis"]
    seil = a["metrics"]["seil"]
    assert seil["v"] == "seil-2" and seil["serien"] == 3 and seil["versuche"] == 1 and abs(seil["max_spruenge"] - 42) <= 1 and seil["max_lauf"] == 1
    laeufe = a["segments"] or seil["liste"]
    assert len(laeufe) == 3 and laeufe[1]["t_start_clock_ms"] is not None
    assert (laeufe[1]["hr_avg"] is not None) == gps
    liste = client.get("/api/sessions", headers=auth).json()
    zeile = next(x for x in (liste if isinstance(liste, list) else liste["items"]) if x["id"] == sid)   # steht in der eigenen Liste
    assert "liste" not in zeile["analysis"]["metrics"]["seil"]


def test_ort_nur_als_vorgabe(client):
    """Verborgen beim Anlegen/Umstellen; danach entscheidet der Besitzer."""
    from app import models
    from app.db import SessionLocal
    _, uuid = _aufnahme(client, "seil-ort", False, sport_uhr="pumpfoil")
    with SessionLocal() as db:
        s = db.query(models.Session).filter_by(session_uuid=uuid).one()
        assert s.ort_sichtbarkeit is None
        s.sport_class = "jump_rope"
        db.commit()
        assert s.ort_sichtbarkeit == "hide"
        s.ort_sichtbarkeit = None
        db.commit()
        db.refresh(s)
        assert s.ort_sichtbarkeit is None
        s.ort_sichtbarkeit = "show"
        s.caption = "x"
        db.commit()
        db.refresh(s)
        assert s.ort_sichtbarkeit == "show"
