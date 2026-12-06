"""Uferlinie asynchron (Jan 19.11.2026): fehlt sie im Cache, rechnet die Analyse sofort ohne und holt sie im Hintergrund;
mit gefundenem Wasser wird die Session danach neu gerechnet, ohne Wasser bzw. bei Fehlschlag nicht."""
import secrets
import threading
from datetime import datetime, timezone

import pytest


def _session() -> int:
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        u = models.User(email=f"w-{secrets.token_hex(3)}@t.de", password_hash="x", display_name=f"W{secrets.token_hex(2)}")
        db.add(u); db.flush()
        s = models.Session(session_uuid=secrets.token_hex(16), user_id=u.id, started_at=datetime.now(timezone.utc),
                           sport="pumpfoil", sport_class="pumpfoil", status="analyzed")
        db.add(s); db.commit()
        return s.id
    finally:
        db.close()


def _gps(lat: float, lon: float) -> list:
    return [[i * 1000, lat + i * 1e-5, lon, 4.0] for i in range(60)]     # bewegt (4 m/s) -> Suchpunkt


def _warten():
    from app import analysis
    analysis._wasser_arbeiter().submit(lambda: None).result(timeout=20)   # ein Arbeiter, FIFO: alles davor ist fertig


@pytest.mark.parametrize("ergebnis,neu_gerechnet", [([[[54.0, 10.0], [54.0, 10.1], [54.1, 10.1]]], True), ([], False)])
def test_cache_fehlt_hintergrund_und_neu_rechnen(client, monkeypatch, ergebnis, neu_gerechnet):
    from app import analysis, places
    from app.db import SessionLocal
    lat = 40 + secrets.randbelow(10_000) / 1000          # eigene Rasterzelle je Lauf
    sid = _session()
    tor = threading.Event()

    def abfrage(la, lo, timeout=12.0):
        tor.wait(5)                                      # Analyse muss VORHER zurueck sein
        return ergebnis
    monkeypatch.setattr(places, "lookup_water_rings", abfrage)
    gerechnet = []
    monkeypatch.setattr(analysis, "run_analysis", lambda db, s, final=True, erzwingen=False: gerechnet.append(s.id))
    db = SessionLocal()
    try:
        assert analysis._water_rings_cached(db, _gps(lat, 9.0), sid) is None     # nicht blockiert, kein Ergebnis
        tor.set()
        _warten()
        assert gerechnet == ([sid] if neu_gerechnet else [])
        # jetzt im Cache: sofort da (bzw. „kein Wasser" = None), kein neuer Abruf
        monkeypatch.setattr(places, "lookup_water_rings", lambda *a, **k: pytest.fail("kein zweiter Abruf"))
        assert analysis._water_rings_cached(db, _gps(lat, 9.0), sid) == (ergebnis or None)
    finally:
        db.close()


def test_fehlschlag_wird_nicht_gecacht(client, monkeypatch):
    from app import analysis, models, places
    from app.db import SessionLocal

    def weg(*a, **k):
        raise places.OverpassUnavailable("weg")
    monkeypatch.setattr(places, "lookup_water_rings", weg)
    monkeypatch.setattr(analysis, "run_analysis", lambda *a, **k: pytest.fail("nichts neu zu rechnen"))
    lat = 30 + secrets.randbelow(10_000) / 1000
    db = SessionLocal()
    try:
        assert analysis._water_rings_cached(db, _gps(lat, 8.0), _session()) is None
        _warten()
        key = f"{round(lat + 29.5e-5, 3)},{round(8.0, 3)}"
        assert db.query(models.WaterPolygon).filter(models.WaterPolygon.grid_key.like(f"{round(lat, 2)}%")).count() == 0, key
        assert analysis._WASSER_OFFEN == {} or all(k != key for k in analysis._WASSER_OFFEN)
    finally:
        db.close()
