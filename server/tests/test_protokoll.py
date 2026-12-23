"""Protokoll der HUAWEI-Strecke (app/protokoll.py, api/protokoll.py): Annahme, Grenzen, Loeschung, Anmeldeversuche der
Store-Testkonten und die Auswertung (scripts/huawei-protokoll.py)."""
from __future__ import annotations

import importlib.util
import pathlib
import secrets
import time
from datetime import datetime, timedelta, timezone

import pytest

from app import models, protokoll
from app.db import SessionLocal


@pytest.fixture()
def db(client):
    d = SessionLocal()
    d.query(models.RateEvent).delete()
    d.commit()
    yield d
    d.close()


def _konto(client, mail=None):
    mail = mail or f"p-{secrets.token_hex(4)}@b.de"
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return client.get("/api/auth/me", headers=kopf).json()["id"], kopf, mail


@pytest.fixture()
def tester(client, db):
    # eigener Wortstamm je Lauf: die Test-DB bleibt zwischen Laeufen erhalten
    stamm = "w" + secrets.token_hex(4)
    uid, kopf, mail = _konto(client, f"{stamm}-tester@pumpfoil.org")
    db.query(models.RateEvent).delete()
    db.commit()
    return uid, kopf, mail, stamm


def _zeilen(db, uid):
    db.expire_all()
    return db.query(models.AppProtokoll).filter_by(user_id=uid).order_by(models.AppProtokoll.id).all()


def _paket(*texte, ab=1, q="handy"):
    t = int(time.time() * 1000)
    return {"kennung": "abcd1234", "app": "1.1.57", "zeilen": [{"n": ab + i, "t": t + i, "q": q, "x": x} for i, x in enumerate(texte)]}


def test_annehmen_doppelt_und_sauber(client, db):
    uid, kopf, _ = _konto(client)
    assert client.post("/api/protokoll", json=_paket("a"), headers={}).status_code == 401
    p = _paket("Uhr meldet sich", "Fehler bei jemand@example.org\nToken " + "A1b2" * 10)
    assert client.post("/api/protokoll", json=p, headers=kopf).json() == {"ok": True}
    assert client.post("/api/protokoll", json=p, headers=kopf).status_code == 200      # Wiederholung
    assert client.post("/api/protokoll", json=_paket("GPS an", ab=3, q="uhr"), headers=kopf).status_code == 200
    z = _zeilen(db, uid)
    assert [(x.quelle, x.nr) for x in z] == [("handy", 1), ("handy", 2), ("uhr", 3)]
    assert "example.org" not in z[1].text and "A1b2" not in z[1].text and "\n" not in z[1].text
    assert client.get("/api/auth/me/export", headers=kopf).json()["diagnostic_log"][0]["text"] == "Uhr meldet sich"


def test_grenzen(client, db):
    _uid, kopf, _ = _konto(client)
    assert client.post("/api/protokoll", json=_paket(*["x"] * 201), headers=kopf).status_code == 422
    assert client.post("/api/protokoll", json=_paket("x" * 1001), headers=kopf).status_code == 422
    assert client.post("/api/protokoll", content=b"x" * (300 * 1024), headers=kopf).status_code == 413
    assert client.post("/api/protokoll", json={**_paket("a"), "kennung": "a b;c"}, headers=kopf).status_code == 422


def test_unsinnige_uhrzeit_wird_serverzeit(client, db):
    uid, kopf, _ = _konto(client)
    p = _paket("a", "b")
    p["zeilen"][0]["t"] = 0
    p["zeilen"][1]["t"] = 2**52
    assert client.post("/api/protokoll", json=p, headers=kopf).status_code == 200
    for z in _zeilen(db, uid):
        assert abs((datetime.now(timezone.utc) - z.at).total_seconds()) < 60


def test_aufbewahrung(client, db, monkeypatch):
    uid, kopf, _ = _konto(client)
    alt = datetime.now(timezone.utc) - timedelta(days=protokoll.TAGE + 1)
    db.add(models.AppProtokoll(user_id=uid, quelle="handy", at=alt, empfangen_at=alt, text="alt"))
    db.commit()
    monkeypatch.setattr(protokoll, "MAX_ZEILEN_KONTO", 3)
    client.post("/api/protokoll", json=_paket("1", "2", "3", "4", "5"), headers=kopf)
    assert [z.text for z in _zeilen(db, uid)] == ["3", "4", "5"]


def test_vorab_verraet_nichts(client, db, tester):
    uid, _kopf, mail, _ = tester
    normal, _k, normalmail = _konto(client)
    antworten = [client.post("/api/protokoll/vorab", json={**_paket("TLS bricht ab"), "email": m})
                 for m in (mail, normalmail, "gibts-nicht-tester@pumpfoil.org", "quatsch")]
    assert {(a.status_code, a.text) for a in antworten} == {(200, '{"ok":true}')}
    assert [(z.quelle, z.text) for z in _zeilen(db, uid)] == [("vorab", "TLS bricht ab")]
    assert _zeilen(db, normal) == []


def test_anmeldeversuche_testkonto(client, db, tester):
    uid, _kopf, mail, stamm = tester
    h = {"X-Pumpfoil-Client": "android/1.1.56"}

    def versuch(m, pw="supersecret"):
        return client.post("/api/auth/login", json={"email": m, "password": pw}, headers=h).status_code
    assert versuch(mail) == 200
    assert versuch(mail, "falsch") == 401
    assert versuch(f"{stamm}-tester@pumpfoil.com") == 401
    assert versuch(f"{stamm.upper()} Tester") == 422
    t = [z.text for z in _zeilen(db, uid)]
    assert len(t) == 4 and all("[android/1.1.56]" in x for x in t)
    assert t[0].startswith("Anmeldung 200: ok") and "Passwort falsch" in t[1] and "Adresse unbekannt" in t[2]
    assert "422" in t[3] and "OHNE @" in t[3] and "mit Leerzeichen" in t[3] and stamm not in t[3].lower()


def test_anmeldung_429_und_normale_konten(client, db, tester):
    uid, _kopf, mail, _ = tester
    normal, _k, normalmail = _konto(client)
    assert client.post("/api/auth/login", json={"email": normalmail, "password": "falsch"}).status_code == 401
    assert _zeilen(db, normal) == []
    codes = [client.post("/api/auth/login", json={"email": mail, "password": "supersecret"}).status_code for _ in range(11)]
    assert codes[-1] == 429
    assert "429" in _zeilen(db, uid)[-1].text


def test_anmeldung_haengt_nicht_am_protokoll(client, db, tester, monkeypatch):
    monkeypatch.setattr(protokoll, "testkonto_zu", lambda *a: 1 / 0)
    assert client.post("/api/auth/login", json={"email": tester[2], "password": "supersecret"}).status_code == 200


def test_geht_mit_dem_konto(client, db):
    from app.loeschung import konto_loeschen
    uid, kopf, _ = _konto(client)
    client.post("/api/protokoll", json=_paket("a"), headers=kopf)
    konto_loeschen(db, db.get(models.User, uid))
    assert _zeilen(db, uid) == []


def _skript():
    pfad = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "huawei-protokoll.py"
    spec = importlib.util.spec_from_file_location("huawei_protokoll", pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_auswertung(client, db):
    s = _skript()
    uid, kopf, _ = _konto(client)
    assert "NEIN" in "\n".join(s.kurz(s.sammeln(db, uid, 14)))
    client.post("/api/protokoll", headers=kopf, json=_paket(
        "Health: installiert 14.1", "Berechtigung: erteilt", "Geraete: 1 — HUAWEI WATCH GT 5 (verbunden)",
        "Uhren-App: installiert, Version 1000012", "Empfang: Hallo Teil 1/1, 90 Zeichen",
        "Uhr meldet sich: HUAWEI WATCH GT 5 · HarmonyOS, App 1.0.12", "Konfig an Uhr: 207"))
    k = "\n".join(s.kurz(s.sammeln(db, uid, 14)))
    assert "JA" in k and "HUAWEI WATCH GT 5" in k and "1.0.12" in k
    client.post("/api/protokoll", headers=kopf, json=_paket("Berechtigung: abgebrochen", ab=20))
    assert "Berechtigung" in "\n".join(s.kurz(s.sammeln(db, uid, 14)))


def test_fingerabdruecke_der_uhr(client, monkeypatch):
    gut = "org.pumpfoil.gt_" + "A1b/" * 22 + "="
    monkeypatch.setenv("HUAWEI_WATCH_FP_ZUSATZ", f"{gut}, {'ab' * 32},org.fremd_{'A' * 60},kurz")
    assert client.get("/api/app/latest", params={"platform": "huawei-gt"}).json()["fp"] == [gut, "ab" * 32]
    assert "fp" not in client.get("/api/app/latest", params={"platform": "android"}).json()
    monkeypatch.delenv("HUAWEI_WATCH_FP_ZUSATZ")
    assert client.get("/api/app/latest", params={"platform": "huawei-gt"}).json()["fp"] == []
