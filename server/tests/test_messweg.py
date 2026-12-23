"""Messweg nach Doku (Wear 1.2.40, 07.10.2026): die Uhr meldet im /complete, woher das GPS kam und
wie die Beschleunigung lief; die Config schickt die zwei Notschalter mit (Standard an)."""
from __future__ import annotations

import json


def _geraet(client, mail):
    auth = {"Authorization": "Bearer " + client.post(
        "/api/auth/register", json={"email": mail, "password": "supersecret"}).json()["access_token"]}
    code = client.post("/api/devices/pairing-code", headers=auth).json()["code"]
    return auth, {"X-Device-Token": client.post("/api/devices/pair", json={"code": code}).json()["device_token"]}


def test_complete_speichert_den_messweg(client):
    from app import models
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg@b.de")
    uuid = "messweg-uuid-1"
    assert client.post("/api/ingest/session", headers=dev, json={
        "session_uuid": uuid, "started_at": "2026-10-07T09:00:00Z"}).status_code == 200
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={
        "total_chunks": 0,
        "messweg": {"gps": "lm", "gps_neu": 2, "gps_wechsel": "tethered" + "x" * 200,
                    "accel": "batch", "fremd": "wird verworfen",
                    # Wear 1.2.43: Puls-Waechter-Neustarts + Grund eines fremden Uebungsendes.
                    "puls_neu": 3, "puls_ende": "ENDED/" + "9" * 100,
                    # Wear 1.2.44: CPU per WakeLock wach gehalten (normaler Accel).
                    "wach": True}})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        s = db.query(models.Session).filter_by(session_uuid=uuid).one()
        mw = json.loads(s.messweg_json)
    finally:
        db.close()
    assert mw["gps"] == "lm" and mw["gps_neu"] == 2 and mw["accel"] == "batch"
    assert "fremd" not in mw and len(mw["gps_wechsel"]) == 60
    assert mw["puls_neu"] == 3 and len(mw["puls_ende"]) == 40
    assert mw["wach"] is True


def test_handy_meldet_gps_luecken_und_energiesparen(client):
    """Handy-Recorder 1.1.47 (04.11.2026): GPS-Luecken in Sekunden + Ortungsmodus des Energiesparens."""
    from app import models
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg-handy@b.de")
    uuid = "messweg-uuid-handy"
    client.post("/api/ingest/session", headers=dev, json={"session_uuid": uuid, "started_at": "2026-11-04T13:00:00Z"})
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={
        "total_chunks": 0, "messweg": {"gps_aus_s": 2525, "gps_aus_max_s": "viel", "gps_spar": 1}})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        mw = json.loads(db.query(models.Session).filter_by(session_uuid=uuid).one().messweg_json)
    finally:
        db.close()
    assert mw == {"gps_aus_s": 2525, "gps_spar": 1}   # kein Text, wo eine Zahl stehen muss


def test_ohne_messweg_bleibt_das_feld_leer(client):
    from app import models
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg2@b.de")
    uuid = "messweg-uuid-2"
    client.post("/api/ingest/session", headers=dev, json={"session_uuid": uuid, "started_at": "2026-10-07T09:00:00Z"})
    client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={"total_chunks": 0})
    db = SessionLocal()
    try:
        assert db.query(models.Session).filter_by(session_uuid=uuid).one().messweg_json is None
    finally:
        db.close()


def test_config_schickt_die_notschalter(client):
    _, dev = _geraet(client, "messweg3@b.de")
    c = client.get("/api/devices/config?p=wear", headers=dev).json()
    assert c["accelBatch"] == "on" and c["gpsHs"] == "on"


def test_amazfit_meldet_gps_neustarts_und_ortungsmodus(client):
    """Amazfit ab 1.0.17 (15.11.2026): Neustarts des GPS-Sensors nach Funkstille + eingestellter Ortungsmodus."""
    from app import models
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg-zepp@b.de")
    uuid = "messweg-uuid-zepp"
    client.post("/api/ingest/session", headers=dev, json={"session_uuid": uuid, "started_at": "2026-11-15T09:00:00Z"})
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={
        "total_chunks": 0, "messweg": {"gps_neustart": 7, "gps_aus_s": 340, "gps_aus_max_s": 61, "gps_modus": 2}})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        mw = json.loads(db.query(models.Session).filter_by(session_uuid=uuid).one().messweg_json)
    finally:
        db.close()
    assert mw == {"gps_neustart": 7, "gps_aus_s": 340, "gps_aus_max_s": 61, "gps_modus": 2}


def test_amazfit_meldet_takt_stillstand(client):
    """Amazfit ab 1.0.19 (23.12.2026): Stillstand des Zeitgebers, Bildschirm und Trage-Zustand; Unsinn faellt raus."""
    from app import models
    from app.db import SessionLocal
    from app.api.ingest import ZEPP_TAKT
    _, dev = _geraet(client, "messweg-zepp-takt@b.de")
    uuid = "messweg-uuid-zepp-takt"
    client.post("/api/ingest/session", headers=dev, json={"session_uuid": uuid, "started_at": "2026-12-23T09:00:00Z"})
    gut = {k: i for i, k in enumerate(ZEPP_TAKT)} | {"aod": -1}
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={
        "total_chunks": 0, "messweg": {**gut, "takt_still_n": "x", "fremd": 1}})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        mw = json.loads(db.query(models.Session).filter_by(session_uuid=uuid).one().messweg_json)
    finally:
        db.close()
    assert mw == {k: v for k, v in gut.items() if k != "takt_still_n"}


def test_wear_meldet_accel_neuanmeldungen(client):
    """Wear ab 1.2.54 (08.12.2026): Accel-Sensor nach Stille neu angemeldet + Summe der Stille; Unsinn faellt raus."""
    from app import models
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg-accel@b.de")
    uuid = "messweg-uuid-accel"
    client.post("/api/ingest/session", headers=dev, json={"session_uuid": uuid, "started_at": "2026-12-08T09:00:00Z"})
    r = client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={
        "total_chunks": 0, "messweg": {"accel": "normal", "wach": True, "accel_neu": 12, "accel_still_s": "viel"}})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        mw = json.loads(db.query(models.Session).filter_by(session_uuid=uuid).one().messweg_json)
    finally:
        db.close()
    assert mw == {"accel": "normal", "wach": True, "accel_neu": 12}


def test_display_wecken_nur_fuer_betroffene_modelle(client, monkeypatch):
    """OPPO Watch X2 / OnePlus Watch 3 halten den Accel im Ambient an (23.12.2026) -> "wecken", alle anderen "auto"."""
    from app import models
    from app.api import devices
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg-wecken@b.de")

    def modus(label):
        db = SessionLocal()
        try:
            db.query(models.DeviceToken).filter_by(token=devices.token_hash(dev["X-Device-Token"])).one().label = label
            db.commit()
        finally:
            db.close()
        return client.get("/api/devices/config?p=wear", headers=dev).json()["displayAn"]

    monkeypatch.setattr(devices, "DISPLAY_AN_DEFAULT", "auto")
    assert modus("OWWE251") == "wecken" and modus("OPWWE251") == "wecken"
    assert modus("SM-L715F") == "auto" and modus("Pixel Watch 4") == "auto"
    monkeypatch.setattr(devices, "DISPLAY_AN_DEFAULT", "off")   # Notbremse gilt fuer alle
    assert modus("OWWE251") == "off"


def test_wear_meldet_display_an(client):
    """Wear ab 1.2.54 (15.12.2026): Display waehrend der Aufnahme angelassen; nur bool wird uebernommen."""
    from app import models
    from app.db import SessionLocal
    _, dev = _geraet(client, "messweg-display@b.de")
    for uuid, wert, erwartet in (("messweg-uuid-disp1", True, True), ("messweg-uuid-disp2", "ja", None)):
        client.post("/api/ingest/session", headers=dev, json={"session_uuid": uuid, "started_at": "2026-12-15T09:00:00Z"})
        r = client.post(f"/api/ingest/session/{uuid}/complete", headers=dev, json={
            "total_chunks": 0, "messweg": {"accel": "normal", "display_an": wert}})
        assert r.status_code == 200, r.text
        db = SessionLocal()
        try:
            mw = json.loads(db.query(models.Session).filter_by(session_uuid=uuid).one().messweg_json)
        finally:
            db.close()
        assert mw.get("display_an") == erwartet
