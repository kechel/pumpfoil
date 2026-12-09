"""Garmin Connect nicht an fremde Betreiber, stattdessen die eigene Aufnahme (app/garmin_teilbar.py, 09.12.2026)."""
import secrets
from datetime import datetime, timezone


def _konto(client):
    mail = f"gt-{secrets.token_hex(3)}@b.de"
    client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        return db.query(models.User).filter_by(email=mail).one().id
    finally:
        db.close()


def _s(db, uid, uuid, **kw):
    from app import models
    s = models.Session(session_uuid=uuid, user_id=uid, started_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc), **kw)
    db.add(s)
    db.flush()
    return s


def _ar(db, s, runs):
    from app import models
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=runs, foiling_distance_m=100.0 * runs))
    db.flush()


def test_teilbar_je_herkunft(client, monkeypatch):
    from app import garmin_teilbar as gt
    from app.db import SessionLocal
    uid = _konto(client)
    db = SessionLocal()
    try:
        g = _s(db, uid, "garmin-" + secrets.token_hex(6))
        _ar(db, g, 9)
        e = _s(db, uid, secrets.token_hex(16), deleted=True, merged_into=g.id)          # eigene Aufnahme, darin aufgegangen
        _ar(db, e, 7)
        nur_g = _s(db, uid, "garmin-" + secrets.token_hex(6))
        _ar(db, nur_g, 5)
        teil = _s(db, uid, "split-" + secrets.token_hex(6), split_from=nur_g.id)      # aus Garmin geteilt
        _ar(db, teil, 2)
        fit = _s(db, uid, "fit-" + secrets.token_hex(6))                               # eigene Datei des Fahrers
        _ar(db, fit, 3)
        db.commit()

        monkeypatch.delenv("FED_GARMIN_NUR_EIGENE", raising=False)
        assert gt.teilbar(db, g)[0].id == g.id                 # Schalter aus: alles wie vorher
        assert gt.ersatz_je_session(db, [g, nur_g]) == {}

        monkeypatch.setenv("FED_GARMIN_NUR_EIGENE", "1")
        s_d, ar_d = gt.teilbar(db, g)
        assert s_d.id == e.id and ar_d.num_runs == 7           # Zahlen der eigenen Aufnahme
        assert gt.teilbar(db, nur_g) is None                   # ohne eigene Aufnahme: nicht ins Netz
        assert gt.teilbar(db, teil) is None                    # aus Garmin geteilt: auch nicht
        assert gt.teilbar(db, fit)[0].id == fit.id             # FIT-Upload bleibt teilbar
        assert gt.ersatz_je_session(db, [g, nur_g, teil, fit]) == {g.id: e.id, nur_g.id: None, teil.id: None}
        drei = gt.paare_ersetzen(db, [(g, None), (nur_g, None), (fit, None)])
        assert [(a.id, b.id) for a, b, _ in drei] == [(g.id, e.id), (fit.id, fit.id)]
        assert gt.ziel_von_eigener(db, e).id == g.id
    finally:
        db.close()


def test_nachziehen_uebernimmt_einstellungen(client, monkeypatch):
    from app import garmin_teilbar as gt
    from app.db import SessionLocal
    monkeypatch.setenv("FED_GARMIN_NUR_EIGENE", "1")
    uid = _konto(client)
    db = SessionLocal()
    try:
        g = _s(db, uid, "garmin-" + secrets.token_hex(6), sport_class="wingfoil")
        _ar(db, g, 4)
        e = _s(db, uid, secrets.token_hex(16), deleted=True, merged_into=g.id, sport_class="pumpfoil")
        _ar(db, e, 3)
        db.commit()
        assert gt.nachziehen(db, g, rechnen=False).id == e.id
        db.refresh(e)
        assert e.sport_class == "wingfoil" and e.deleted       # Einordnung von Hand folgt, bleibt ausgeblendet
    finally:
        db.close()
