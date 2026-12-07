"""Instanz-Auftritt: Design, Betreiber/Impressum, Seiten, Dateien — Rechte und Pruefungen."""
import base64


def _konto(client, mail, admin=False):
    from app import models
    from app.db import SessionLocal
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    if admin:
        db = SessionLocal()
        db.get(models.User, uid).is_admin = True
        db.commit()
        db.close()
    return h


def test_auftritt_leer_und_rechte(client):
    a = client.get("/api/inst/auftritt").json()
    assert a["eigen"] is True and a["schalter"]["nerd_eingebaut"] is True
    h = _konto(client, "inst-nutzer@t.de")
    assert client.put("/api/inst/einstellung/name", headers=h, json={"wert": "X"}).status_code == 403
    assert client.get("/api/inst/impressum").json()["gesetzt"] is False


def test_design_wird_bereinigt(client):
    ha = _konto(client, "inst-admin@t.de", admin=True)
    r = client.put("/api/inst/einstellung/design", headers=ha, json={"wert": {
        "akzent": {"400": "255 0 128", "500": "red; background:url(x)"}, "radius": 99, "linie": 2,
        "logo_dunkel": "https://boese.example/x.png", "schrift_name": "Fira<script>", "unbekannt": 1}}).json()["wert"]
    assert r["akzent"] == {"400": "255 0 128"} and r["radius"] == 32 and r["linie"] == 2
    assert "logo_dunkel" not in r and r["schrift_name"] == "Firascript" and "unbekannt" not in r
    assert client.get("/api/inst/auftritt").json()["design"]["akzent"]["400"] == "255 0 128"


def test_impressum_und_seiten(client):
    ha = _konto(client, "inst-admin2@t.de", admin=True)
    client.put("/api/inst/einstellung/betreiber", headers=ha, json={"wert": {"name": "Verein Testsee e.V.", "email": "v@t.de"}})
    client.put("/api/inst/seite", headers=ha, json={"slug": "impressum", "sprache": "de", "art": "impressum",
                                                    "titel": "Impressum", "md": "Vertreten durch **den Vorstand**."})
    i = client.get("/api/inst/impressum?lang=fr").json()
    assert i["gesetzt"] and i["betreiber"]["name"] == "Verein Testsee e.V." and "Vorstand" in i["impressum"]["md"]
    assert client.put("/api/inst/seite", headers=ha, json={"slug": "Böse/../x", "art": "seite"}).status_code == 400
    client.put("/api/inst/seite", headers=ha, json={"slug": "unser-see", "sprache": "de", "art": "seite", "titel": "Unser See", "md": "# Hallo"})
    client.put("/api/inst/seite", headers=ha, json={"slug": "unser-see", "sprache": "en", "art": "seite", "titel": "Our lake", "md": "# Hi"})
    assert client.get("/api/inst/seite/unser-see?lang=en").json()["titel"] == "Our lake"
    assert client.get("/api/inst/seite/unser-see?lang=fr").json()["titel"] == "Our lake"          # Rueckfall Englisch
    s = [x for x in client.get("/api/inst/auftritt").json()["seiten"] if x["slug"] == "unser-see"][0]
    assert s["titel"] == {"de": "Unser See", "en": "Our lake"}


def test_dateien_nur_erlaubte_typen(client):
    ha = _konto(client, "inst-admin3@t.de", admin=True)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    r = client.post("/api/inst/datei/logo_dunkel", headers=ha, files={"file": ("l.png", png, "image/png")})
    assert r.status_code == 200 and r.json()["url"].startswith("/media/inst/logo_dunkel-")
    assert client.post("/api/inst/datei/logo_dunkel", headers=ha, files={"file": ("l.svg", b"<svg/>", "image/svg+xml")}).status_code == 400
    assert client.post("/api/inst/datei/logo_dunkel", headers=ha, files={"file": ("l.png", b"GIF89a", "image/png")}).status_code == 400
    assert client.post("/api/inst/datei/unbekannt", headers=ha, files={"file": ("l.png", png, "image/png")}).status_code == 404


def test_registrierung_aus_nur_auf_knoten(client, monkeypatch):
    """07.12.2026: Schalter „Registrierung aus" — auf einem Federation-Knoten keine neuen Konten (Passwort und erste
    Anmeldung per Anbieter), bestehende Konten melden sich weiter an; ohne Federation (pumpfoil.org) wirkungslos."""
    import pytest
    from fastapi import HTTPException
    from app.api.oauth import _login_or_create
    from app.db import SessionLocal
    ha = _konto(client, "inst-admin-reg@t.de", admin=True)
    _konto(client, "inst-reg-alt@t.de")
    try:
        assert client.put("/api/inst/einstellung/schalter", headers=ha,
                          json={"wert": {"registrierung_aus": True}}).json()["wert"]["registrierung_aus"] is True
        # ohne Federation: Schalter wirkt nicht
        assert client.post("/api/auth/register", json={"email": "inst-reg-1@t.de", "password": "supersecret"}).status_code == 200
        monkeypatch.setenv("FED_INSTANZ", "knoten.example")
        r = client.post("/api/auth/register", json={"email": "inst-reg-2@t.de", "password": "supersecret"})
        assert r.status_code == 403
        assert client.post("/api/auth/login", json={"email": "inst-reg-alt@t.de", "password": "supersecret"}).status_code == 200
        db = SessionLocal()
        try:
            with pytest.raises(HTTPException) as e:
                _login_or_create(db, "google", "sub-neu-reg", "inst-reg-3@t.de", "Neu", email_bestaetigt=True)
            assert e.value.status_code == 403
        finally:
            db.close()
        assert client.get("/api/inst/auftritt").json()["schalter"]["registrierung_aus"] is True
    finally:
        monkeypatch.delenv("FED_INSTANZ", raising=False)
        client.put("/api/inst/einstellung/schalter", headers=ha, json={"wert": {}})
