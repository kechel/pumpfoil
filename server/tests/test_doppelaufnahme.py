"""Ski/Snowboard mit Uhr + Handy gleichzeitig: die schwaechere Aufnahme wird Duplikat (doppelaufnahme.py, 05.12.2026)."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app import doppelaufnahme as D

T0 = datetime(2026, 12, 5, 9, 39, tzinfo=timezone.utc)


def _s(i, start_s=0, dauer_s=420, **kw):
    d = dict(id=i, session_uuid=f"u{i}", started_at=T0 + timedelta(seconds=start_s),
             ended_at=T0 + timedelta(seconds=start_s + dauer_s))
    d.update(kw)
    return SimpleNamespace(**d)


def test_deckung():
    assert D._deckung(_s(1), _s(2, start_s=4)) > 0.95
    assert D._deckung(_s(1), _s(2, start_s=300)) < D.MIN_DECKUNG       # naechste Abfahrt, nur angeschnitten
    assert D._deckung(_s(1), _s(2, start_s=500)) == 0.0


def test_bessere_puls_vor_spur(monkeypatch):
    werte = {"u1": (416, 416), "u2": (434, 0), "u3": (200, 200)}
    monkeypatch.setattr(D, "_kennzahl", lambda s: werte[s.session_uuid])
    uhr, handy, duenn = _s(1), _s(2), _s(3)
    assert D.bessere(uhr, handy) is uhr and D.bessere(handy, uhr) is uhr     # Puls, Spur fast gleich dicht
    assert D.bessere(duenn, handy) is handy                                  # Puls, aber Spur viel duenner


def test_markieren_ueber_db(client):
    from app import models
    from app.db import SessionLocal
    from app.security import hash_password
    import secrets
    db = SessionLocal()
    k = secrets.token_hex(3)              # markieren() committet — Namen je Lauf eindeutig
    u = models.User(email=f"doppel-schnee-{k}@x.de", password_hash=hash_password("supersecret"))
    db.add(u); db.flush()
    gr = [models.DeviceToken(user_id=u.id, token=f"t-doppel-{n}-{k}", label=n) for n in ("uhr", "handy")]
    db.add_all(gr); db.flush()
    def neu(uuid, dev, sport="snowboard_alpin", start_s=0):
        uuid = f"{uuid}-{k}"
        s = models.Session(session_uuid=uuid, user_id=u.id, device_id=dev.id, sport_class=sport, data_quality="ok",
                           started_at=T0 + timedelta(seconds=start_s), ended_at=T0 + timedelta(seconds=start_s + 420),
                           gps_hz=1, accel_hz=0)
        db.add(s); db.flush(); return s
    werte = {}
    import app.doppelaufnahme as mod
    orig = mod._kennzahl
    mod._kennzahl = lambda s: werte.get(s.session_uuid, (0, 0))
    try:
        uhr, handy = neu("dop-uhr", gr[0]), neu("dop-handy", gr[1], start_s=-4)
        werte.update({uhr.session_uuid: (416, 416), handy.session_uuid: (434, 0)})
        assert D.markieren(db, handy) == handy.id
        assert handy.data_quality == "duplicate" and uhr.data_quality == "ok"
        # Pumpfoil bleibt unberuehrt (gewollte Paare Handy am Brett + Uhr)
        p1, p2 = neu("dop-p1", gr[0], "pumpfoil", 3600), neu("dop-p2", gr[1], "pumpfoil", 3600)
        assert D.markieren(db, p2) is None and p1.data_quality == p2.data_quality == "ok"
        # dasselbe Geraet = Teile einer Fahrt, nicht doppelt
        a, b = neu("dop-a", gr[0], start_s=7200), neu("dop-b", gr[0], start_s=7210)
        assert D.markieren(db, b) is None
    finally:
        mod._kennzahl = orig
        db.rollback(); db.close()
