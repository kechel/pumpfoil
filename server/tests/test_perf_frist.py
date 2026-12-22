"""Einreichfrist des Performance-Boards (app/perf_frist.py, 22.12.2026): 14 Tage nach der Session, Kulanz bis 1.7.2027."""
import secrets
from datetime import datetime, timedelta, timezone

import pytest

from app import perf_frist as F

UTC = timezone.utc


@pytest.fixture
def db(client):
    from app.db import SessionLocal
    d = SessionLocal()
    yield d
    d.rollback()
    d.close()


def _nutzer(db):
    from app import models
    k = f"frist-{secrets.token_hex(5)}"
    u = models.User(email=f"{k}@t.de", password_hash="x", display_name=k)
    db.add(u); db.flush()
    return u


def _s(db, uid, start, eingang, ende=None, **mehr):
    from app import models
    s = models.Session(session_uuid=secrets.token_hex(16), user_id=uid, started_at=start, ended_at=ende, created_at=eingang,
                       sport="pumpfoil", sport_class="pumpfoil", is_pumpfoil=True, status="analyzed", data_quality="ok", **mehr)
    db.add(s); db.flush()
    db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=2, best_distance_m=300,
                                 best_duration_s=60, best_speed_mps=6, foiling_time_s=100, best_distance_idx=0))
    db.flush()
    return s


AUG = datetime(2027, 8, 1, 10, tzinfo=UTC)
FAELLE = [  # (Start, Ende, Eingang, zaehlt)
    (datetime(2027, 1, 2, tzinfo=UTC), None, datetime(2027, 6, 30, 23, 59, tzinfo=UTC), True),       # Kulanz
    (datetime(2027, 1, 2, tzinfo=UTC), None, datetime(2027, 7, 1, tzinfo=UTC), False),               # Kulanz vorbei
    (datetime(2027, 6, 25, tzinfo=UTC), None, datetime(2027, 7, 5, tzinfo=UTC), True),               # nach dem Stichtag, aber frisch
    (AUG, None, AUG + timedelta(days=14), True),
    (AUG, None, AUG + timedelta(days=14, seconds=1), False),
    (AUG, AUG + timedelta(hours=3), AUG + timedelta(days=14, hours=2), True),                        # Frist ab Session-ENDE
]


def test_regel_python_und_sql_gleich(db):
    from app import models
    u = _nutzer(db)
    for start, ende, ein, soll in FAELLE:
        s = _s(db, u.id, start, ein, ende)
        sql = db.query(models.Session.id).filter(models.Session.id == s.id, F.bedingung()).first() is not None
        assert (F.zaehlt(s), sql) == (soll, soll), (start, ein)
        assert F.stand(s) == (None if soll else "zu_spaet")
        s.perf_ausnahme = True
        db.flush()
        assert db.query(models.Session.id).filter(models.Session.id == s.id, F.bedingung()).first() and F.zaehlt(s)
        assert F.stand(s) == (None if soll else "ausnahme")


def test_board_laesst_verspaetete_weg(db):
    from app.api import community as C
    puenktlich, spaet = _nutzer(db), _nutzer(db)
    _s(db, puenktlich.id, AUG, AUG + timedelta(days=1))
    z = _s(db, spaet.id, AUG, AUG + timedelta(days=30))
    def board():
        C._PERF_CACHE.clear(); C._SAISON_CACHE.clear()
        return (C._perf_tageswerte(db, "pumpfoil", "run_distance", C._perf_kategorien()["run_distance"]).get("2027-08-01", {}),
                C._saison_tabelle(db, "pumpfoil", "2027-08-01", "2027-08-01"))
    tag, saison = board()
    assert puenktlich.id in tag and spaet.id not in tag
    assert saison[puenktlich.id]["tage"] == 1 and spaet.id not in saison      # auch kein Mitmach-Punkt
    z.perf_ausnahme = True
    db.flush()
    tag, saison = board()
    assert spaet.id in tag and saison[spaet.id]["tage"] == 1
    C._PERF_CACHE.clear(); C._SAISON_CACHE.clear()


def test_eingang_beim_zusammenfuehren_und_verknuepfen(db):
    from app import models
    u = _nutzer(db)
    a, b = _s(db, u.id, AUG, AUG + timedelta(days=1)), _s(db, u.id, AUG + timedelta(hours=1), AUG + timedelta(days=40))
    neu = models.Session(session_uuid="x", user_id=u.id, started_at=AUG, created_at=AUG + timedelta(days=50))
    F.nach_zusammenfuehren(neu, [a, a])
    assert F.zaehlt(neu)                       # spaetes Zusammenfuehren rechtzeitiger Teile schadet nicht
    F.nach_zusammenfuehren(neu, [a, b])
    assert not F.zaehlt(neu)                   # verspaeteter Teil kommt so nicht hinein
    b.perf_ausnahme = True
    F.nach_zusammenfuehren(neu, [a, b])
    assert F.zaehlt(neu) and neu.perf_ausnahme
    b.perf_ausnahme = None
    F.nach_verknuepfen(b, a)                   # dieselbe Fahrt war schon rechtzeitig da
    assert F.zaehlt(b)


def test_admin_ausnahme(client, db):
    from app import models
    from app.security import create_access_token
    u, chef = _nutzer(db), _nutzer(db)
    chef.is_admin = True
    s = _s(db, u.id, AUG, AUG + timedelta(days=30))
    db.commit()
    url = f"/api/admin/sessions/{s.id}/perf-ausnahme"
    k = lambda x: {"Authorization": f"Bearer {create_access_token(x.id)}"}
    try:
        assert client.put(url, headers=k(u), json={"an": True, "notiz": "x"}).status_code == 403
        assert client.put(url, headers=k(chef), json={"an": True}).status_code == 400
        assert client.get(f"/api/sessions/{s.id}", headers=k(u)).json()["perf_frist"] == "zu_spaet"
        assert client.put(url, headers=k(chef), json={"an": True, "notiz": "Uhr war defekt"}).json()["perf_frist"] == "ausnahme"
        assert client.put(url, headers=k(chef), json={"an": False}).json()["perf_frist"] == "zu_spaet"
    finally:
        db.query(models.AdminAudit).filter_by(admin_id=chef.id).delete()
        db.query(models.AnalysisResult).filter_by(session_id=s.id).delete()
        db.query(models.Session).filter_by(id=s.id).delete()
        db.commit()
