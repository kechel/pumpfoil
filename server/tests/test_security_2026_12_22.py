"""Security-Review 22.12.2026: verborgener Ort, fremde Sessions beim Teilen/Aufloesen, Kontoloeschung, Speicher von aussen."""
from __future__ import annotations

import json
import uuid as U
from datetime import datetime, timedelta, timezone

import pytest

from app import loeschung, merge, models, split, storage
from app.db import SessionLocal

T0 = datetime(2026, 10, 3, 8, 0, tzinfo=timezone.utc)
LAT, LON = 46.9661, 7.385


@pytest.fixture(autouse=True)
def ohne_analyse(monkeypatch):
    import app.api.sessions as A
    monkeypatch.setattr(merge, "run_analysis", lambda db, s: None)
    monkeypatch.setattr(split, "run_analysis", lambda db, s: None)
    monkeypatch.setattr(A, "_spot_nachziehen", lambda db, s: None)
    monkeypatch.setattr(merge, "can_merge", lambda s: (True, ""))


def _konto(client, db):
    m = f"sr-{U.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"email": m, "password": "supersecret"})
    u = db.query(models.User).filter_by(email=m).one()
    u.display_name = m.split("@")[0]
    db.commit()
    return u, {"Authorization": f"Bearer {r.json()['access_token']}"}


def _session(db, u, minute=0, prefix="sr", **kw):
    uuid = f"{prefix}-{U.uuid4().hex}"
    storage.save_gps_chunk(uuid, 0, [[i * 1000, LAT + i * 1e-5, LON, 4.0] for i in range(600)])
    s = models.Session(session_uuid=uuid, user_id=u.id, sport="pumpfoil", started_at=T0 + timedelta(minutes=minute),
                       ended_at=T0 + timedelta(minutes=minute + 10), gps_hz=1, accel_hz=25, accel_scale=2048, status="analyzed",
                       place_lat=LAT, place_lon=LON, place_name="Geheimer See", is_pumpfoil=True, sport_class="pumpfoil", **kw)
    db.add(s)
    db.commit()
    return s


def _ergebnis(db, s, laeufe):
    gj = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {
        "type": "LineString", "coordinates": [[LON, LAT + i * 1e-4] for i in range(20)]}}]}
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=laeufe, foiling_distance_m=100.0 * laeufe, track_geojson=json.dumps(gj),
                                 segments_json="[]"))
    db.commit()


def test_ort_verbergen_auch_bei_quelle_app(client):
    db = SessionLocal()
    try:
        a, ka = _konto(client, db)
        _b, kb = _konto(client, db)
        s = _session(db, a, prefix="garmin")
        e = _session(db, a, merged_into=s.id, deleted=True)
        _ergebnis(db, s, 2)
        _ergebnis(db, e, 5)
        s.ort_sichtbarkeit = "hide"                      # nur die sichtbare, wie im Bestand
        db.commit()
        fremd = client.get(f"/api/sessions/{s.id}?quelle=app", headers=kb).text
        assert str(LAT)[:5] not in fremd and "Geheimer See" not in fremd
        assert str(LAT)[:5] in client.get(f"/api/sessions/{s.id}?quelle=app", headers=ka).text      # Besitzer sieht ihn
        assert client.patch(f"/api/sessions/{s.id}", headers=ka, json={"ort_sichtbarkeit": "hide"}).status_code in (200, 404, 405)
    finally:
        db.close()


def test_mitfahrer_verraet_verborgenen_spot_nicht(client):
    db = SessionLocal()
    try:
        a, ka = _konto(client, db)
        b, kb = _konto(client, db)
        spot = models.Spot(name="Geheimer See", lat=LAT, lon=LON) if hasattr(models, "Spot") else None
        db.add(spot)
        db.commit()
        s = _session(db, a, spot_id=spot.id, ort_sichtbarkeit="hide")
        eigene = _session(db, b, 2, spot_id=spot.id)
        for q in ("tag", "gleichzeitig"):
            assert client.get(f"/api/sessions/{s.id}/mitfahrer?quelle={q}", headers=kb).json()["zeilen"] == []
        zeilen = client.get(f"/api/sessions/{s.id}/mitfahrer?quelle=eigene", headers=kb).json()["zeilen"]
        assert not any(z.get("gleicher_spot") for z in zeilen) and eigene.id
    finally:
        db.close()


def test_verborgen_und_gemeldet_ueberleben_vereinen_und_teilen(client):
    db = SessionLocal()
    try:
        a, _ = _konto(client, db)
        x, y = _session(db, a), _session(db, a, 20, ort_sichtbarkeit="hide", flagged=True)
        m = merge.merge_sessions(db, [x, y])
        assert m.ort_sichtbarkeit == "hide" and m.flagged
        merge.unmerge_session(db, m)
        assert x.ort_sichtbarkeit == "hide" and y.ort_sichtbarkeit == "hide" and y.flagged
        teile = split.split_session(db, y, 300_000)
        assert all(t.ort_sichtbarkeit == "hide" and t.flagged for t in teile)
    finally:
        db.close()


def test_uebertragene_teile_loescht_niemand_mit(client):
    db = SessionLocal()
    try:
        a, ka = _konto(client, db)
        b, kb = _konto(client, db)
        p1, p2 = split.split_session(db, _session(db, a), 300_000)
        for p in (p1, p2):
            p.status = "analyzed"
        p1.user_id = b.id                                # wie nach transfers.accept
        db.commit()
        i1, i2 = p1.id, p2.id
        assert client.post(f"/api/sessions/{i1}/unsplit", headers=kb).status_code == 400
        assert client.post(f"/api/sessions/{i2}/unsplit", headers=ka).status_code == 400
        db.expire_all()
        assert db.get(models.Session, i1) is not None and db.get(models.Session, i2) is not None
        m = merge.merge_sessions(db, [_session(db, a, 40), _session(db, a, 60)])
        m.user_id = b.id
        db.commit()
        assert client.post(f"/api/sessions/{m.id}/unmerge", headers=kb).status_code == 400
    finally:
        db.close()


def test_nachbarn_nur_von_eigener_session(client):
    db = SessionLocal()
    try:
        a, _ = _konto(client, db)
        b, kb = _konto(client, db)
        s = _session(db, a, 30)
        _session(db, b, 0), _session(db, b, 60)
        assert client.get(f"/api/sessions/{s.id}/neighbors", headers=kb).json() == {"older": None, "newer": None}
    finally:
        db.close()


def test_kontoloeschung_nimmt_beiwerk_mit(client):
    from app.api.garmin import EINGANG
    db = SessionLocal()
    try:
        a, _ = _konto(client, db)
        b, _ = _konto(client, db)
        s = _session(db, a)
        basis, uid, sid = storage.settings.data_dir, a.id, s.id
        fa = storage.quarantaene_ablegen(b"kaputt-a" + U.uuid4().bytes, quelle="t", user_id=uid, grund="x")
        fb = storage.quarantaene_ablegen(b"kaputt-b" + U.uuid4().bytes, quelle="t", user_id=b.id, grund="x")
        (basis / EINGANG / str(uid)).mkdir(parents=True)
        (basis / EINGANG / str(uid) / "1.fit").write_bytes(b"x")
        (basis / "wind").mkdir(exist_ok=True)
        (basis / "wind" / f"{sid}.json").write_text("{}")
        ordner = storage.session_dir(s.session_uuid)
        loeschung.konto_loeschen(db, a)
        q = basis / storage.QUARANTAENE
        assert not (q / fa).exists() and (q / fb).exists()
        assert not (basis / EINGANG / str(uid)).exists() and not (basis / "wind" / f"{sid}.json").exists() and not ordner.exists()
    finally:
        db.close()


def test_speicher_laesst_sich_nicht_von_aussen_fuellen(client):
    from app.federation.api import FedVolumen
    n = len(FedVolumen.zaehler)
    for i in range(5):
        client.get(f"/fed/v1/{'x' * 200}{i}", headers={"Fed-Instanz": f"b{i}"})
    assert len(FedVolumen.zaehler) == n
    db = SessionLocal()
    try:
        _, k = _konto(client, db)
        assert client.get("/api/tempo/foils?sport=quatsch123", headers=k).status_code == 400
        assert client.get("/api/tempo/foils?sport=pumpfoil", headers=k).status_code == 200
    finally:
        db.close()
