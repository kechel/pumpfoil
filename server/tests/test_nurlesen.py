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


def test_kopie_spricht_nie_fuer_das_original_und_kennt_den_alten_vorsatz(monkeypatch):
    """22.12.2026: die Kopie ist direkt erreichbar und traegt die Identitaet des Hauptservers."""
    from app import nurlesen
    monkeypatch.setattr(nurlesen, "stand", lambda: "")
    monkeypatch.setattr(nurlesen, "herkunft", lambda: "https://pumpfoil.org")
    app = FastAPI()
    app.middleware("http")(nurlesen.middleware)

    @app.get("/fed/v1/info")
    def info():
        return {"instanz": "pumpfoil.org"}

    @app.get("/api/x/{y}")
    def x(y: str):
        return {"y": y}

    @app.post("/api/x/{y}")
    def schreiben(y: str):
        return {"y": y}

    c = TestClient(app)
    assert c.get("/fed/v1/info").status_code == 404
    r = c.get("/ersatz-lesen/api/x/a%20b?q=1")
    assert r.json() == {"y": "a b"} and r.headers["X-Nur-Lesen-Von"] == "pumpfoil.org" and "noindex" in r.headers["X-Robots-Tag"]
    assert c.post("/ersatz-lesen/api/x/a").status_code == 503
    assert c.get("/ersatz-lesen/fed/v1/info").status_code == 404


def test_kopie_nur_admins_melden_sich_an(client, monkeypatch):
    from app import kontensync, models, nurlesen
    from app.security import hash_password
    from app.db import SessionLocal
    db = SessionLocal()
    for mail, adm in (("kopie-a@example.com", True), ("kopie-n@example.com", False)):
        db.add(models.User(email=mail, display_name=mail.split("@")[0], password_hash=hash_password("geheim-123"), is_admin=adm))
    db.commit()
    abgerufen = []
    monkeypatch.setattr(kontensync, "fuer_nutzer", lambda uid: abgerufen.append(uid))
    monkeypatch.setattr(nurlesen, "AKTIV", True)
    try:
        def an(m):
            return client.post("/api/auth/login", json={"email": m, "password": "geheim-123"})
        assert an("kopie-a@example.com").status_code == 200 and an("kopie-n@example.com").status_code == 403
        assert abgerufen == []                    # Uhren-Anbieter nie von der Kopie aus fragen
        monkeypatch.setattr(nurlesen, "AKTIV", False)
        assert an("kopie-n@example.com").status_code == 200 and len(abgerufen) == 1
    finally:
        db.query(models.User).filter(models.User.email.like("kopie-%@example.com")).delete(synchronize_session=False)
        db.commit()
        db.close()
