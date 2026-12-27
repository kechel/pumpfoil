"""Sensoren je Sportart (app/uhrsensoren.py, watch/source/Sensoren.mc): „Dance" in der Pumpfoil-App, nur fuer Admins waehlbar."""
import base64
import struct


def _konto(client, mail, admin=False):
    from app import models
    from app.db import SessionLocal
    auth = {"Authorization": "Bearer " + client.post(
        "/api/auth/register", json={"email": mail, "password": "supersecret"}).json()["access_token"]}
    with SessionLocal() as db:
        db.query(models.User).filter_by(email=mail).one().is_admin = admin
        db.commit()
    uhr = {"X-Device-Token": client.post("/api/devices/mint?label=Uhr", headers=auth).json()["device_token"]}
    return auth, uhr


def _sports(client, uhr, sp):
    return client.get(f"/api/devices/config?p=garmin&v=1.0.107&sp={sp}", headers=uhr).json()["sports"]


def test_nur_admins_und_nur_neue_uhren(client):
    auth, uhr = _konto(client, "adm@b.de", admin=True)
    assert [x["id"] for x in client.get("/api/settings", headers=auth).json()["uhr_sport_extra_wahl"]] == ["dance"]
    assert "dance" not in [x["id"] for x in _sports(client, uhr, 2)]          # erst waehlen
    r = client.put("/api/settings", headers=auth, json={"uhr_sport_extra": ["dance", "quatsch"],
                   "my_sports": ["wingfoil", "efoil", "kitesurf", "windsurf", "sup", "parawing"]})
    assert r.status_code == 200 and r.json()["uhr_sport_extra"] == ["dance"]
    neu = _sports(client, uhr, 2)
    assert neu[-1] == {"id": "dance", "name": "Dance", "gps": 0, "gyro": 1}
    assert len(neu) == 6 and neu[0]["id"] == "pumpfoil"                       # die Uhr nimmt hoechstens 6
    assert all(set(x) == {"id", "name"} for x in neu[:-1])                    # alle anderen: Aufnahme wie bisher
    alt = _sports(client, uhr, 1)
    assert "dance" not in [x["id"] for x in alt] and all(set(x) == {"id", "name"} for x in alt)

    auth2, uhr2 = _konto(client, "normal@b.de")
    assert "uhr_sport_extra_wahl" not in client.get("/api/settings", headers=auth2).json()
    assert client.put("/api/settings", headers=auth2, json={"uhr_sport_extra": ["dance"]}).json()["uhr_sport_extra"] == []
    assert "dance" not in [x["id"] for x in _sports(client, uhr2, 2)]


def test_admin_recht_weg_sportart_weg(client):
    from app import models
    from app.db import SessionLocal
    auth, uhr = _konto(client, "adm2@b.de", admin=True)
    client.put("/api/settings", headers=auth, json={"uhr_sport_extra": ["dance"]})
    assert "dance" in [x["id"] for x in _sports(client, uhr, 2)]
    with SessionLocal() as db:
        db.query(models.User).filter_by(email="adm2@b.de").one().is_admin = False
        db.commit()
    assert "dance" not in [x["id"] for x in _sports(client, uhr, 2)]


def test_aufnahme_wie_sie_die_uhr_schickt(client):
    """Meta, Bloecke und Reihenfolge wie SensorJob (watch/source/Sensoren.mc): hr statt gps, Accel, Kreisel zuletzt."""
    from app import models, storage
    from app.db import SessionLocal
    auth, uhr = _konto(client, "adm3@b.de", admin=True)
    uuid = "1798350000-4711"
    r = client.post("/api/ingest/session", headers=uhr, json={
        "session_uuid": uuid, "started_at": 1798350000, "gps_hz": 1, "accel_hz": 25, "accel_scale": 1000, "foil_id": None,
        "zeit_v": 2, "sport_class": "dance", "ohne_gps": True, "gyro": True, "expected_chunks": 3})
    assert r.status_code == 200, r.text
    ch = f"/api/ingest/session/{uuid}/chunk"
    zeilen = [[i * 1000, 100, 90, None, 5000 + i] for i in range(120)]
    assert client.post(ch, headers=uhr, json={"index": 0, "kind": "hr", "encoding": "json", "data": zeilen}).status_code == 200
    for i in range(2):
        for art in ("accel", "gyro"):
            roh = base64.b64encode(struct.pack("<4500h", *([10, 20, 1000] * 1500))).decode()
            assert client.post(ch, headers=uhr, json={"index": i, "kind": art, "encoding": "int16-b64", "t0_ms": i * 60000,
                                                      "data": roh}).status_code == 200
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=uhr,
                    json={"total_chunks": 1, "pauses": [], "ended_at": 1798350120,
                          "tanz": [[10000, 90000, "samba", "boogie", 2, 97, 5], [95000, 95000, None, "boogie", 5, 0, 0]],
                          "tanz_fenster": {"t0": 0, "w": [97 + (40 << 8) + (77 << 15) + (16 << 23)]},
                          "tanz_orte": [[6000, 47.85, 9.28, 3]], "messweg": {"sensor": "s0 p120 l0 g120", "quatsch": 1}})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        s = db.query(models.Session).filter_by(session_uuid=uuid).one()
        assert (s.sport, s.sport_class, s.sport_source) == ("dance", "other", "owner")
        assert s.status == "analyzed" and s.spot_id is None and s.ended_at is not None
        t = client.get(f"/api/sessions/{s.id}/tanz", headers=auth).json()["abschnitte"]
        assert [x["gewaehlt"] for x in t] == ["boogie", "boogie"]
        assert s.messweg_json == '{"sensor": "s0 p120 l0 g120"}'
    assert len(storage.load_gyro(uuid)) == len(storage.load_accel(uuid)) == 3000
    assert storage.load_gyro_t0(uuid) == {0: 0, 1: 60000}
