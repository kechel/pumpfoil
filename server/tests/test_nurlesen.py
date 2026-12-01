"""Nur-Lese-Modus (app/nurlesen.py, 01.12.2026): nichts wird geschrieben, Schreibendes gesperrt, Anmelden geht."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker


def test_nur_lese_sitzung_schreibt_nichts(client):
    from app import models, nurlesen
    from app.db import SessionLocal, engine
    db = SessionLocal()
    u = models.User(email="nurlesen@test.local", display_name="Vorher", password_hash="x")
    db.add(u)
    db.commit()
    uid = u.id
    db.close()
    NL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    nurlesen.sitzung_einrichten(NL)
    s = NL()
    assert isinstance(s, nurlesen.NurLeseSession)
    x = s.get(models.User, uid)
    x.display_name = "Nachher"
    s.add(models.User(email="nurlesen2@test.local", display_name="Neu", password_hash="x"))
    s.flush()
    s.commit()
    s.close()
    db = SessionLocal()
    assert db.get(models.User, uid).display_name == "Vorher"
    assert db.query(models.User).filter_by(email="nurlesen2@test.local").first() is None
    db.delete(db.get(models.User, uid))
    db.commit()
    db.close()


def test_middleware_sperrt_schreibendes_und_setzt_kopfzeilen(monkeypatch):
    from app import nurlesen
    monkeypatch.setattr(nurlesen, "stand", lambda: "2026-12-01T10:00:00+00:00")
    monkeypatch.setattr(nurlesen, "herkunft", lambda: "https://pumpfoil.org")
    app = FastAPI()
    app.middleware("http")(nurlesen.middleware)

    @app.get("/api/sessions/1")
    def lesen():
        return {"ok": True}

    @app.post("/api/auth/login")
    def login():
        return {"access_token": "t"}

    @app.post("/api/social/like")
    def like():
        return {"ok": True}

    c = TestClient(app)
    r = c.get("/api/sessions/1", headers={"Origin": "https://pumpfoil.org"})
    assert r.status_code == 200 and r.headers["X-Nur-Lesen"].startswith("2026-12-01")
    assert r.headers["Access-Control-Allow-Origin"] == "https://pumpfoil.org"
    assert "Access-Control-Allow-Origin" not in c.get("/api/sessions/1", headers={"Origin": "https://boese.example"}).headers
    assert c.post("/api/auth/login").status_code == 200                       # Anmelden mit Passwort geht
    r = c.post("/api/social/like")
    assert r.status_code == 503 and r.json()["nur_lesen"] is True             # Aendern nicht
    assert c.get("/api/auth/oauth/google/start").status_code == 503           # Anbieter-Anmeldung nicht
    r = c.options("/api/sessions/1", headers={"Origin": "https://pumpfoil.org", "Access-Control-Request-Method": "GET",
                                              "Access-Control-Request-Headers": "authorization"})
    assert r.status_code == 204 and r.headers["Access-Control-Allow-Origin"] == "https://pumpfoil.org"


def test_rate_limit_im_speicher(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from app import nurlesen, ratelimit
    monkeypatch.setattr(nurlesen, "AKTIV", True)
    ratelimit._SPEICHER.clear()
    for _ in range(3):
        ratelimit._check_and_hit(None, [("t:1", 3, 60)], "zu viel")
    with pytest.raises(HTTPException):
        ratelimit._check_and_hit(None, [("t:1", 3, 60)], "zu viel")
    ratelimit.fehlversuch_merken(None, "f:1")
    with pytest.raises(HTTPException):
        ratelimit.fehlversuche_pruefen(None, "f:1", 1, 60, "gesperrt")
    ratelimit._SPEICHER.clear()


def test_lesende_kopien_und_csp(client, monkeypatch):
    from app import nurlesen
    assert client.get("/api/ersatz-lesen").json() == {"lesen": []}
    assert "connect-src 'self';" in client.get("/api/ersatz-lesen").headers["Content-Security-Policy"]
    monkeypatch.setattr(nurlesen, "QUELLE", lambda: ["https://ersatz.example/ersatz-lesen/", "http://unsicher.example/x"])
    monkeypatch.setattr(nurlesen, "_LISTE", {"t": 0.0, "wert": []})
    r = client.get("/api/ersatz-lesen")
    assert r.json()["lesen"] == ["https://ersatz.example/ersatz-lesen"]                            # nur https
    assert "connect-src 'self' https://ersatz.example;" in r.headers["Content-Security-Policy"]   # nur https


def test_sw_aendert_sich_mit_der_liste(client, monkeypatch):
    """Der Service Worker behaelt die CSP seiner Installation: neue Kopie-Adressen muessen sw.js aendern."""
    from app import nurlesen
    from app.config import get_settings
    if not (get_settings().web_dist / "sw.js").is_file():
        import pytest
        pytest.skip("kein web/dist")
    vorher = client.get("/sw.js").content
    assert b"lesende-kopien" not in vorher
    monkeypatch.setattr(nurlesen, "QUELLE", lambda: ["https://ersatz.example/ersatz-lesen"])
    monkeypatch.setattr(nurlesen, "_LISTE", {"t": 0.0, "wert": []})
    r = client.get("/sw.js")
    assert r.content.startswith(vorher) and b"// lesende-kopien:" in r.content
    assert "https://ersatz.example" in r.headers["Content-Security-Policy"]
