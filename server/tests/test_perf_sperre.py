"""Sperre im Performance-Board (app/perf_sperre.py, 24.12.2026): nur Admin, ganze Saison, wirkt sofort trotz Cache."""
import secrets
from datetime import datetime, timedelta, timezone

import pytest

from app import perf_sperre as P

UTC = timezone.utc
TAG = datetime(2027, 3, 9, 10, tzinfo=UTC)          # gehoert keinem anderen Test
VOR = datetime(2026, 9, 27, 10, tzinfo=UTC)         # Probelauf


@pytest.fixture
def feld(client):
    """Sechs Fahrer mit je einer Session an zwei Tagen; f[0] ist der schnellste."""
    from app import models
    from app.api import community as C
    from app.db import SessionLocal
    db = SessionLocal()
    k = secrets.token_hex(4)
    f = [models.User(email=f"sperre-{k}-{i}@t.de", password_hash="x", display_name=f"sperre-{k}-{i}") for i in range(6)]
    chef = models.User(email=f"chef-{k}@t.de", password_hash="x", display_name=f"chef-{k}", is_admin=True)
    db.add_all([*f, chef]); db.flush()
    sessions = []
    for i, u in enumerate(f):
        for t in (TAG, VOR):
            s = models.Session(session_uuid=secrets.token_hex(16), user_id=u.id, started_at=t, ended_at=t + timedelta(minutes=30),
                               created_at=t, sport="pumpfoil", sport_class="pumpfoil", is_pumpfoil=True, status="analyzed",
                               data_quality="ok")
            db.add(s); db.flush()
            db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=2, best_distance_idx=0,
                                         best_distance_m=900 - 100 * i, best_duration_s=60, best_speed_mps=6, foiling_time_s=600 - 50 * i))
            sessions.append(s)
    db.commit()
    C._PERF_CACHE.clear(); C._SAISON_CACHE.clear()
    yield db, f, chef, sessions
    db.rollback()
    ids, sids = [u.id for u in f] + [chef.id], [s.id for s in sessions]
    for m, feldname, werte in ((models.PerfSperre, "user_id", ids), (models.AdminAudit, "admin_id", ids),
                               (models.SessionFlag, "session_id", sids), (models.AnalysisResult, "session_id", sids),
                               (models.Session, "id", sids), (models.User, "id", ids)):
        db.query(m).filter(getattr(m, feldname).in_(werte)).delete(synchronize_session=False)
    db.commit(); db.close()
    C._PERF_CACHE.clear(); C._SAISON_CACHE.clear()


def _k(u):
    from app.security import create_access_token
    return {"Authorization": f"Bearer {create_access_token(u.id)}"}


def _tag(db, d="2027-03-09"):
    from app.api import community as C
    return C._perf_tageswerte(db, "pumpfoil", "run_distance", C._perf_kategorien()["run_distance"]).get(d, {})


def _saison(db):
    from app.api import community as C
    return C._saison_tabelle(db, "pumpfoil", "2027-03-09", "2027-03-09")


def _punkte(client, u):
    return client.get("/api/community/performance/sessions", headers=_k(u)).json()["punkte"]


def test_sperre_wirkt_sofort_und_laesst_sich_aufheben(client, feld):
    db, f, chef, sessions = feld
    a, b = f[0], f[1]
    url = f"/api/admin/users/{a.id}/perf-sperre"
    vorher = _saison(db)
    assert a.id in _tag(db) and vorher[a.id]["punkte"] > vorher[b.id]["punkte"] > 0
    assert _punkte(client, a)
    assert client.put(url, headers=_k(b), json={"an": True}).status_code == 403          # nur Admins
    r = client.put(url, headers=_k(chef), json={"an": True, "grund": " Wingfoil "}).json()
    assert r["sperre"] == {"jahr": P.laufende_saison(), "grund": "Wingfoil", "von": chef.id}
    # ohne Cache-Leeren: weg aus Tagesfeld und Saison, die anderen ruecken nach, auch die Tage vor dem Saisonstart
    db.expire_all()
    assert a.id not in _tag(db) and a.id not in _tag(db, "2026-09-27") and b.id in _tag(db)
    nachher = _saison(db)
    assert a.id not in nachher and nachher[b.id]["punkte"] > vorher[b.id]["punkte"]
    d = client.get("/api/community/performance", headers=_k(a)).json()
    assert d["sperre"]["grund"] == "Wingfoil" and not any(d["kategorien"].values()) and d["saison"]["punkte"] == 0
    assert client.get("/api/community/performance/kurz", headers=_k(a)).json()["tag"] is None
    assert _punkte(client, a) == {} and _punkte(client, b)
    s = next(x for x in sessions if x.user_id == a.id)
    assert client.get(f"/api/community/performance/session/{s.id}", headers=_k(a)).json()["tag"] is None
    assert client.get(f"/api/sessions/{s.id}", headers=_k(a)).status_code == 200          # Session selbst unberuehrt
    assert client.get("/api/community/performance", headers=_k(b)).json()["sperre"] is None
    assert client.get("/api/auth/me/export", headers=_k(a)).json()["performance_board_bans"][0]["reason"] == "Wingfoil"
    # zweimal sperren aendert nur den Grund; aufheben stellt alles wieder her
    assert client.put(url, headers=_k(chef), json={"an": True}).json()["sperre"]["grund"] is None
    assert client.put(url, headers=_k(chef), json={"an": False}).json()["sperre"] is None
    db.expire_all()
    assert _saison(db)[a.id] == vorher[a.id] and _punkte(client, a)


def test_sperre_gilt_nur_fuer_ihre_saison():
    s = frozenset({(1, 2027)})
    assert P.gesperrt(s, 1, "2027-12-31") and P.gesperrt(s, 1, "2026-08-02")              # Probelauf gehoert zu 2027
    assert not P.gesperrt(s, 1, "2028-01-01") and not P.gesperrt(s, 2, "2027-05-01")
    assert not P.gesperrt(s, "fed:1:1", "2027-05-01")


def test_uebersicht_zaehlt_was_der_fahrer_nicht_selbst_umgestellt_hat(client, feld):
    from app import models
    db, f, chef, sessions = feld
    a, b, c = f[0], f[1], f[2]
    je = {u.id: [s for s in sessions if s.user_id == u.id] for u in f}
    def melden(s, **werte):
        db.add(models.SessionFlag(session_id=s.id, user_id=f[5].id, note="Wing?"))
        for k_, v in werte.items():
            setattr(s, k_, v)
    melden(je[a.id][0], needs_classification=True)                                        # offen
    melden(je[a.id][1], sport_class="wingfoil", sport_source="admin")                     # nicht selbst
    melden(je[b.id][0], sport_class="wingfoil", sport_source="owner")                     # selbst umgestellt
    melden(je[b.id][1], needs_classification=True)
    melden(je[c.id][0], pumpfoil_override=True, sport_source="admin")                     # doch Pumpfoil
    b.settings_json = '{"default_sport_class": "wingfoil"}'
    db.commit()
    url = "/api/admin/performance-meldungen"
    assert client.get(url, headers=_k(a)).status_code == 403
    d = client.get(url, headers=_k(chef)).json()
    z = {x["id"]: x for x in d["fahrer"]}
    assert (z[a.id]["nicht_selbst"], z[b.id]["nicht_selbst"], z[c.id]["nicht_selbst"]) == (2, 1, 0)
    assert f[3].id not in z                                                               # keine Meldung, keine Zeile
    folge = [x["id"] for x in d["fahrer"]]
    assert folge.index(a.id) < folge.index(b.id) < folge.index(c.id)
    assert (z[a.id]["standard"], z[b.id]["standard"]) == (None, "wingfoil")
    assert (z[a.id]["sessions"], z[a.id]["gewertet"], z[a.id]["selbst"]) == (2, 0, 0)
    assert (z[b.id]["selbst"], z[b.id]["selbst_andere"]) == (1, 1)
    assert z[c.id]["zahl"]["pumpfoil"] == 1 and z[c.id]["gewertet"] == 2
    assert {m["stand"] for m in z[a.id]["meldungen"]} == {"offen", "admin"}
    # Suche findet auch Fahrer ohne Meldung; Gesperrte stehen immer in der Liste
    assert [x["id"] for x in client.get(url, params={"q": f[3].display_name}, headers=_k(chef)).json()["fahrer"]] == [f[3].id]
    client.put(f"/api/admin/users/{f[3].id}/perf-sperre", headers=_k(chef), json={"an": True})
    z = {x["id"]: x for x in client.get(url, headers=_k(chef)).json()["fahrer"]}
    assert z[f[3].id]["sperre"]["jahr"] == d["saison"]


def test_konto_loeschen_nimmt_die_sperre_mit(client, feld):
    from app import models
    from app.loeschung import konto_loeschen
    db, f, chef, _ = feld
    u = models.User(email=f"weg-{secrets.token_hex(4)}@t.de", password_hash="x")
    db.add(u); db.flush()
    P.setzen(db, u.id, 2027, "x", chef.id)
    db.commit()
    uid = u.id
    konto_loeschen(db, u)
    assert db.query(models.PerfSperre).filter_by(user_id=uid).count() == 0
