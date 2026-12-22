"""FED_EVENTS_NETZ=0 (22.12.2026): globale Events wie vor der Federation — alle zaehlen ohne Zustimmung, auch Fahrten aus
Garmin Connect; neue globale Events werden nicht federationsweit; jeder Admin verwaltet sie."""
import json
import secrets
from datetime import datetime, timedelta, timezone

import pytest

UTC = timezone.utc
START = datetime(2026, 12, 5, 0, tzinfo=UTC)


@pytest.fixture
def netz(client, monkeypatch, tmp_path):
    from app.federation import konfig
    monkeypatch.setenv("FED_INSTANZ", "a.test")
    monkeypatch.setenv("FED_GARMIN_NUR_EIGENE", "1")
    pfad = tmp_path / "k.pem"
    konfig.schluessel_erzeugen(pfad)
    monkeypatch.setenv("FED_SCHLUESSEL", str(pfad))
    for f in ("privat",):
        getattr(getattr(konfig, f), "cache_clear", lambda: None)()
    from app.db import SessionLocal
    db = SessionLocal()
    yield db
    db.rollback()
    db.close()
    for f in ("privat",):
        getattr(getattr(konfig, f), "cache_clear", lambda: None)()


def _nutzer(db, **kw):
    from app import models
    k = f"ev-{secrets.token_hex(5)}"
    u = models.User(email=f"{k}@t.de", password_hash="x", display_name=k, **kw)
    db.add(u); db.flush()
    return u


def _fahrt(db, uid, uuid):
    from app import models
    s = models.Session(session_uuid=uuid, user_id=uid, started_at=START + timedelta(hours=10), ended_at=START + timedelta(hours=11),
                       sport="pumpfoil", sport_class="pumpfoil", is_pumpfoil=True, status="analyzed", data_quality="ok")
    db.add(s); db.flush()
    seg = {"t_start_ms": 60_000, "t_end_ms": 160_000, "t_start_session_ms": 60_000, "t_end_session_ms": 160_000,
           "duration_s": 100, "distance_m": 400, "i_start": 0, "i_end": 10}
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", detection="model", num_runs=1, best_distance_m=400,
                                 best_duration_s=100, best_speed_mps=5, foiling_time_s=100, foiling_distance_m=400,
                                 best_distance_idx=0, segments_json=json.dumps([seg])))
    db.flush()
    return s


def _event(db, von):
    from app import models, teams as T
    t = models.Team(name=f"T{secrets.token_hex(4)}", slug=f"t-{secrets.token_hex(5)}")
    db.add(t); db.flush()
    e = models.TeamEvent(team_id=t.id, titel="Global", start=START, ende=START + timedelta(days=1), global_event=True,
                         vorschlag_status="angenommen",
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False}]),
                         spots_json="[]")
    db.add(e); db.flush()
    from app.federation.modelle import FedEventEinstellung
    # Zeile steht auf federationsweit (z. B. von frueher) — der Schalter muss trotzdem gewinnen
    db.add(FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=240, name_bleibt=False, einsprueche=False,
                               echte_spur_top=0, fassung=0))
    db.flush()
    T._cache.clear()
    return t, e


@pytest.mark.parametrize("schalter,dabei", [("0", True), ("1", False)])
def test_globales_event_zaehlt_alle(netz, monkeypatch, schalter, dabei):
    from app import teams as T
    from app.federation.fedweit import ist_fed_weit
    monkeypatch.setenv("FED_EVENTS_NETZ", schalter)
    db = netz
    chef, u = _nutzer(db, is_admin=True), _nutzer(db)
    _fahrt(db, u.id, "garmin-" + secrets.token_hex(8))      # nur ueber die Kontoverknuepfung, ohne Zustimmung zum Netz
    t, e = _event(db, chef.id)
    assert ist_fed_weit(db, e) is (not dabei)
    ids = T.event_teilnehmer(db, t, e)
    assert (ids == T.ALLE) is dabei
    zeilen = [z for tf in T._event_voll(db, t, e) for z in tf["zeilen"]]
    assert (u.id in {z["user_id"] for z in zeilen}) is dabei


def test_jeder_admin_verwaltet_und_keine_einstellung(netz, monkeypatch):
    from fastapi import HTTPException
    from app import teams as T
    from app.federation import fedweit
    db = netz
    monkeypatch.setenv("FED_EVENTS_NETZ", "0")
    monkeypatch.setenv("FED_INHABER_ID", "1")
    admin = _nutzer(db, is_admin=True)
    assert T.global_verwalter(db, admin)
    _t, e = _event(db, admin.id)
    db.delete(fedweit.einstellung(db, e.id)); db.flush()
    e.start = datetime.now(UTC) + timedelta(days=5)
    fedweit.standard_fed_weit(db, e, admin.id, True)        # Anlegen/Annehmen mit fed_weit=true (aeltere Clients)
    assert fedweit.einstellung(db, e.id) is None
    with pytest.raises(HTTPException) as x:
        fedweit.einstellung_setzen(db, e, {"fed_weit": True}, admin.id)
    assert x.value.detail == "events_netz_aus"


def test_netz_ruht_nebenwirkungen(netz, client, monkeypatch):
    """Keine neue Zustimmung (Widerruf geht), Partner sperren keine Namen und machen keine Tage vorlaeufig."""
    from app.federation import bestenlisten, namen
    from app.federation.modelle import FedFremdName, FedPartner
    from app.security import create_access_token
    db = netz
    u = _nutzer(db)
    p = FedPartner(instanz=f"p{secrets.token_hex(4)}.test", basis_url="https://p.test", schluessel="x", aktiv=True,
                   stand_bis=datetime(2026, 12, 1, tzinfo=UTC))
    db.add(p); db.flush()
    fremd = f"fremd{secrets.token_hex(4)}"
    db.add(FedFremdName(partner_id=p.id, name_klein=namen.name_hash(fremd), remote_id="1", name=""))
    db.commit()
    k = {"Authorization": f"Bearer {create_access_token(u.id)}"}
    try:
        monkeypatch.setenv("FED_EVENTS_NETZ", "1")
        assert namen.bei_partnern(db, fremd) and bestenlisten.performance_vorlaeufig_ab(db) == "2026-12-01"
        monkeypatch.setenv("FED_EVENTS_NETZ", "0")
        assert not namen.bei_partnern(db, fremd) and bestenlisten.performance_vorlaeufig_ab(db) is None
        assert client.put("/api/fed/global", headers=k, json={"fed_global": True}).status_code == 409
        assert client.put("/api/fed/global", headers=k, json={"fed_global": False}).status_code == 200
    finally:
        db.query(FedFremdName).filter_by(partner_id=p.id).delete()
        db.query(FedPartner).filter_by(id=p.id).delete()
        db.commit()


def test_nachziehen_laeuft_nicht_endlos(netz, monkeypatch):
    """garmin_teilbar.faellige_nachziehen: gleiche Auswertung -> created_at bleibt, trotzdem nur einmal."""
    from app import analysis, garmin_teilbar as G, models
    db = netz
    u = _nutzer(db)
    g = _fahrt(db, u.id, "garmin-" + secrets.token_hex(8))
    e = _fahrt(db, u.id, secrets.token_hex(16))
    e.deleted, e.merged_into = True, g.id
    jetzt = datetime.now(UTC)
    AR = models.AnalysisResult
    db.query(AR).filter_by(session_id=g.id).update({AR.created_at: jetzt - timedelta(minutes=5)})
    db.query(AR).filter_by(session_id=e.id).update({AR.created_at: jetzt - timedelta(minutes=9)})
    db.flush()
    db.query(models.Session).filter_by(id=e.id).update({models.Session.updated_at: jetzt - timedelta(minutes=8)})
    db.commit()
    gerechnet = []
    monkeypatch.setattr(analysis, "run_analysis", lambda _db, s, **k: gerechnet.append(s.id))
    try:
        G.faellige_nachziehen(db, 50)
        G.faellige_nachziehen(db, 50)
        assert gerechnet.count(e.id) == 1
    finally:
        db.query(AR).filter(AR.session_id.in_([g.id, e.id])).delete()
        db.query(models.Session).filter_by(id=e.id).delete()
        db.query(models.Session).filter_by(id=g.id).delete()
        db.commit()
