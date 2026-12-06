"""Knotenuebergreifende Uhren-Kopplung (20.11.2026): Code mit Kennziffer, Anspruch, Abholen mit Uhr-Geheimnis."""
import hashlib
import json
import secrets

import pytest

GEHEIM = "uhr-geheimnis-" + "x" * 20
GEHEIM_HASH = hashlib.sha256(GEHEIM.encode()).hexdigest()


@pytest.fixture
def netz(client, tmp_path, monkeypatch):
    """Ein Prozess, zwei Rollen: hier.test (nr 1) und dort.test (nr 2) teilen DB und Schluessel; die Rolle wechselt
    ueber FED_INSTANZ. Der signierte Anspruch geht ueber den Test-Client an /fed/v1/uhr/anspruch."""
    from app.federation import konfig, uhr_kopplung as U
    liste = tmp_path / "knoten.json"
    liste.write_text(json.dumps({"knoten": [
        {"nr": 0, "id": "pumpfoil.org", "url": "https://pumpfoil.org"},
        {"nr": 1, "id": "hier.test", "url": "http://testserver"},
        {"nr": 2, "id": "dort.test", "url": "http://testserver"}]}))
    monkeypatch.setenv("FED_UHR_KNOTEN_DATEI", str(liste))
    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    monkeypatch.setenv("FED_SCHLUESSEL", str(tmp_path / "k.pem"))
    monkeypatch.setenv("FED_ANSTOSS", "0")
    konfig.privat.cache_clear()
    konfig.schluessel_erzeugen()
    monkeypatch.setattr(U, "_schluessel_der_heimat", lambda db, inst: konfig.oeffentlich_b64())
    U._ANSPRUCH_VERSUCHE.clear()

    def rolle(name):
        monkeypatch.setenv("FED_INSTANZ", name)

    def an_knoten(ziel, methode, pfad, body):
        from app.federation import signatur
        h = signatur.kopfzeilen(methode, pfad, body, mit_nonce=True)     # signiert als Heimat
        rolle(ziel["id"])
        try:
            return client.request(methode, pfad, content=body, headers={**h, "Content-Type": "application/json"})
        finally:
            rolle(h["Fed-Instanz"])
    monkeypatch.setattr(U, "_an_knoten", an_knoten)
    yield rolle
    konfig.privat.cache_clear()


def _konto(client, mail):
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _init(client):
    r = client.post("/api/fed/uhr/init", json={"label": "fenix 7", "platform": "garmin", "geheim_hash": GEHEIM_HASH})
    assert r.status_code == 200, r.text
    return r.json()


def test_code_zerlegen():
    from app.federation.uhr_kopplung import code_zerlegen
    assert code_zerlegen("abc234-3") == ("ABC234", 3)
    assert code_zerlegen("ABC234 12") == ("ABC234", 12)
    assert code_zerlegen("ABC2343") == ("ABC234", 3)
    assert code_zerlegen("ABC234") == ("ABC234", None)
    with pytest.raises(Exception):
        code_zerlegen("ABC23")
    with pytest.raises(Exception):
        code_zerlegen("ABC234-X")


def test_gleicher_knoten(client, netz):
    """W == H: Code mit eigener Kennziffer -> wie pair-claim, die Uhr bekommt ihr Token direkt beim Pollen."""
    auth = _konto(client, "uhr-hier@b.de")
    i = _init(client)
    assert i["nr"] == 1 and i["anzeige"] == f"{i['code']}-1"
    assert client.get("/api/fed/uhr/poll", params={"claim_token": i["claim_token"]}).json() == {"fertig": False}
    r = client.post("/api/fed/uhr/koppeln", json={"code": i["anzeige"].lower()}, headers=auth).json()
    assert r["ok"] and r["device_id"]
    p = client.get("/api/fed/uhr/poll", params={"claim_token": i["claim_token"]}).json()
    assert p["fertig"] and p["heimat"] == {"nr": 1, "id": "hier.test"} and p["device_token"]
    assert client.get(f"/api/devices/pair-confirmed/{r['device_id']}", headers=auth).json()["confirmed"]
    assert client.get("/api/fed/uhr/auftritt", headers={"X-Device-Token": p["device_token"]}).status_code == 200


def test_fremder_knoten(client, netz):
    """Uhr wartet bei dort.test (nr 2), Fahrer koppelt bei hier.test: Anspruch, Poll mit abhol, Abholen mit Geheimnis."""
    auth = _konto(client, "uhr-fremd@b.de")
    netz("dort.test")
    i = _init(client)
    assert i["nr"] == 2
    netz("hier.test")
    r = client.post("/api/fed/uhr/koppeln", json={"code": i["anzeige"]}, headers=auth)
    assert r.status_code == 200, r.text
    r = r.json()
    assert r["warte_knoten"] == "dort.test" and r["label"] == "fenix 7" and r["platform"] == "garmin"
    assert not client.get(f"/api/devices/pair-confirmed/{r['device_id']}", headers=auth).json()["confirmed"]

    netz("dort.test")
    p = client.get("/api/fed/uhr/poll", params={"claim_token": i["claim_token"]}).json()
    assert p["fertig"] and p["heimat"] == {"nr": 1, "id": "hier.test"} and "device_token" not in p
    abhol = p["abhol"]

    netz("hier.test")
    assert client.post("/api/fed/uhr/abholen", json={"abhol": abhol, "geheim": "falsch"}).status_code == 404
    a = client.post("/api/fed/uhr/abholen", json={"abhol": abhol, "geheim": GEHEIM})
    assert a.status_code == 200, a.text
    a = a.json()
    assert a["heimat"]["id"] == "hier.test" and a["heimat"]["nr"] == 1 and a["auftritt"]["akzent"]
    # einmalig
    assert client.post("/api/fed/uhr/abholen", json={"abhol": abhol, "geheim": GEHEIM}).status_code == 404
    assert client.get(f"/api/devices/pair-confirmed/{r['device_id']}", headers=auth).json()["confirmed"]
    c = client.get("/api/devices/config", headers={"X-Device-Token": a["device_token"]})
    assert c.status_code == 200
    # Zweiter Anspruch auf denselben Code geht nicht mehr
    netz("hier.test")
    assert client.post("/api/fed/uhr/koppeln", json={"code": i["anzeige"]}, headers=auth).status_code == 400


def test_anspruch_regeln(client, netz):
    """Nur gelistete Heimat, keine Wiederholung, falscher Code -> 404, Body-Heimat muss zum Absender passen."""
    from app.federation import signatur
    netz("dort.test")
    i = _init(client)
    netz("hier.test")
    pfad = "/fed/v1/uhr/anspruch"
    body = json.dumps({"code": i["code"], "heimat": "hier.test", "abhol": secrets.token_urlsafe(24)}).encode()
    h = {**signatur.kopfzeilen("POST", pfad, body, mit_nonce=True), "Content-Type": "application/json"}
    netz("dort.test")
    assert client.post(pfad, content=body, headers=h).status_code == 200
    assert client.post(pfad, content=body, headers=h).status_code == 409          # Wiederholung
    # nicht gelistete Heimat
    netz("fremd.test")
    body2 = json.dumps({"code": i["code"], "heimat": "fremd.test", "abhol": secrets.token_urlsafe(24)}).encode()
    h2 = {**signatur.kopfzeilen("POST", pfad, body2, mit_nonce=True), "Content-Type": "application/json"}
    netz("dort.test")
    assert client.post(pfad, content=body2, headers=h2).status_code == 403
    # Heimat im Body passt nicht zum Absender
    netz("hier.test")
    body3 = json.dumps({"code": "ZZZZZZ", "heimat": "dort.test", "abhol": secrets.token_urlsafe(24)}).encode()
    h3 = {**signatur.kopfzeilen("POST", pfad, body3, mit_nonce=True), "Content-Type": "application/json"}
    netz("dort.test")
    assert client.post(pfad, content=body3, headers=h3).status_code == 400
    # falscher Code
    netz("hier.test")
    body4 = json.dumps({"code": "ZZZZZZ", "heimat": "hier.test", "abhol": secrets.token_urlsafe(24)}).encode()
    h4 = {**signatur.kopfzeilen("POST", pfad, body4, mit_nonce=True), "Content-Type": "application/json"}
    netz("dort.test")
    assert client.post(pfad, content=body4, headers=h4).status_code == 404
    # unsigniert / kaputte Signatur
    h5 = dict(h4)
    h5["Fed-Signatur"] = h4["Fed-Signatur"][:-4] + "AAA="
    assert client.post(pfad, content=body4, headers=h5).status_code in (401, 409)


def test_init_braucht_liste_und_hash(client, netz):
    netz("nicht-gelistet.test")
    assert client.post("/api/fed/uhr/init", json={"geheim_hash": GEHEIM_HASH}).status_code == 503
    netz("hier.test")
    assert client.post("/api/fed/uhr/init", json={"geheim_hash": "kurz"}).status_code == 400
    k = client.get("/api/fed/uhr/knoten").json()
    assert k["eigen"] == 1 and [x["nr"] for x in k["knoten"]] == [0, 1, 2]


def test_rest_uhr(client, netz):
    """REST-Fahrer (ohne Login) koppelt eine Uhr, die bei dort.test wartet; Liste + Abkoppeln."""
    from app.db import SessionLocal
    from app.federation import rest as R
    db = SessionLocal()
    a = R.anbieter_anlegen(db, "Uhrplattform")
    k = R.schluessel_anlegen(db, a)
    db.commit()
    h = {"Authorization": f"Bearer {k}"}
    B = "/api/fed/rest/v1"
    try:
        assert client.put(f"{B}/fahrer/u-uhr-1", json={"name": "Uhrfahrer"}, headers=h).status_code == 200
        netz("dort.test")
        i = _init(client)
        netz("hier.test")
        r = client.post(f"{B}/fahrer/u-uhr-1/uhr", json={"code": i["anzeige"]}, headers=h)
        assert r.status_code == 200, r.text
        gid = r.json()["geraet_id"]
        u = client.get(f"{B}/fahrer/u-uhr-1/uhren", headers=h).json()["uhren"]
        assert [x["geraet_id"] for x in u] == [gid] and u[0]["verbunden"] is False
        netz("dort.test")
        abhol = client.get("/api/fed/uhr/poll", params={"claim_token": i["claim_token"]}).json()["abhol"]
        netz("hier.test")
        tok = client.post("/api/fed/uhr/abholen", json={"abhol": abhol, "geheim": GEHEIM}).json()["device_token"]
        assert client.get(f"{B}/fahrer/u-uhr-1/uhren", headers=h).json()["uhren"][0]["verbunden"] is True
        assert client.delete(f"{B}/fahrer/u-uhr-1/uhren/{gid}", headers=h).json()["ok"]
        assert client.get("/api/devices/config", headers={"X-Device-Token": tok}).status_code == 401
        assert client.get(f"{B}/fahrer/u-uhr-1/uhren", headers=h).json()["uhren"] == []
    finally:
        from app import loeschung, models
        db.rollback()
        for (uid,) in db.query(R.FedRestFahrer.user_id).filter(R.FedRestFahrer.anbieter_id == a.id).all():
            loeschung.konto_loeschen(db, db.get(models.User, uid))
        db.query(R.FedRestSchluessel).filter_by(anbieter_id=a.id).delete()
        db.query(R.FedRestAnbieter).filter_by(id=a.id).delete()
        db.commit()
        db.close()


def test_kopflos_laesst_uhren_durch():
    from app.federation.api import Kopflos
    for p in ("/api/fed/uhr/init", "/api/fed/uhr/abholen", "/api/ingest/session", "/api/devices/config"):
        assert any(p.startswith(o) for o in Kopflos.OFFEN), p
