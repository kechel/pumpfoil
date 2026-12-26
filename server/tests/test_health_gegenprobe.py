"""Gegenprobe der Apps vor dem Umschalten auf die lesende Kopie: /api/health?db=1 (docs/ERSATZ-SERVER.md)."""
from app import main


def test_health_ohne_parameter_immer_ok(client, monkeypatch):
    monkeypatch.setattr(main, "SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("weg")))
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_health_mit_db(client, monkeypatch):
    r = client.get("/api/health?db=1")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    monkeypatch.setattr(main, "SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("weg")))
    assert client.get("/api/health?db=1").status_code == 503
