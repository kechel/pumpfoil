"""„Unangemessen"-Meldung zurueckgenommen -> Session wieder sichtbar (Jan, 01.10.2026: „behebe den bug").

Fall Session A: eine Meldung (vermutlich ein Fehlgriff) wurde zurueckgenommen und durch „fake" ersetzt; (Fall 2026-10-01-d)
die Session blieb trotzdem verborgen, ohne dass irgendwo stand, warum. Jetzt hebt die Ruecknahme
das Verbergen auf — aber nur, wenn es allein an Meldungen hing.

Seit 24.12.2026 ist „Melden" dasselbe wie „sieht nicht nach Pumpfoil aus" (Umleitung in community.toggle_vote, damit auch die
installierten Apps es tun). Die Ruecknahme gilt nur noch fuer Meldungen von davor — die Tests stellen sie direkt in der DB her.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app import models
from app.db import SessionLocal


def _konto(client, mail: str, admin: bool = False) -> tuple[dict, int]:
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    assert r.status_code == 200, r.text
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    uid = client.get("/api/auth/me", headers=auth).json()["id"]
    if admin:
        db = SessionLocal(); db.get(models.User, uid).is_admin = True; db.commit(); db.close()
    return auth, uid


def _session(uid: int) -> int:
    db = SessionLocal()
    s = models.Session(session_uuid=str(uuid.uuid4()), started_at=datetime(2026, 9, 18, tzinfo=timezone.utc),
                       user_id=uid, is_pumpfoil=True, sport_class="pumpfoil", status="done")
    db.add(s); db.commit(); sid = s.id; db.close()
    return sid


def _flagged(sid: int) -> bool:
    db = SessionLocal(); v = bool(db.get(models.Session, sid).flagged); db.close()
    return v


def _melden(client, auth, sid, kind="inappropriate"):
    r = client.post(f"/api/community/sessions/{sid}/vote?kind={kind}", headers=auth)
    assert r.status_code == 200, r.text


def _altmeldung(sid: int, *uids: int) -> None:
    db = SessionLocal()
    for uid in uids:
        db.add(models.SessionVote(user_id=uid, session_id=sid, kind="inappropriate"))
    db.get(models.Session, sid).flagged = True
    db.commit(); db.close()


def test_melden_wirkt_wie_nicht_pumpfoil(client):
    """Alte App tippt „Melden": kein `flagged`, keine Admin-Aufgabe, sondern die Bitte um Zuordnung — einmal je Melder."""
    besitzer, owner = _konto(client, "besitzer0@meldung.example.com")
    melder, mid = _konto(client, "melder0@meldung.example.com")
    admin, _ = _konto(client, "admin0@meldung.example.com", admin=True)
    sid = _session(owner)
    vorher = client.get("/api/admin/pending", headers=admin).json()["total"]
    for _ in range(2):                    # zweites Tippen aendert nichts
        j = client.post(f"/api/community/sessions/{sid}/vote?kind=inappropriate", headers=melder).json()
        assert j["my_inappropriate"] is True and j["inappropriate_count"] == 0
    db = SessionLocal()
    s = db.get(models.Session, sid)
    assert s.needs_classification is True and not s.flagged
    assert [f.user_id for f in db.query(models.SessionFlag).filter_by(session_id=sid)] == [mid]
    assert db.query(models.SessionVote).filter_by(session_id=sid).count() == 0
    db.close()
    assert client.get("/api/admin/pending", headers=admin).json()["total"] == vorher
    assert client.post(f"/api/community/sessions/{sid}/vote?kind=inappropriate", headers=besitzer).status_code == 400  # eigene


def test_ruecknahme_hebt_das_verbergen_auf(client):
    _, owner = _konto(client, "besitzer@meldung.example.com")
    melder, mid = _konto(client, "melder@meldung.example.com")
    sid = _session(owner)
    _altmeldung(sid, mid)
    assert _flagged(sid)
    _melden(client, melder, sid)          # zweiter Klick = Ruecknahme
    assert not _flagged(sid)


def test_andere_meldung_bleibt_bestehen(client):
    _, owner = _konto(client, "besitzer2@meldung.example.com")
    a, aid = _konto(client, "melder-a@meldung.example.com")
    b, bid = _konto(client, "melder-b@meldung.example.com")
    sid = _session(owner)
    _altmeldung(sid, aid, bid)
    _melden(client, a, sid)               # a nimmt zurueck, b nicht
    assert _flagged(sid)


def test_admin_verborgen_bleibt_verborgen(client):
    _, owner = _konto(client, "besitzer3@meldung.example.com")
    melder, mid = _konto(client, "melder3@meldung.example.com")
    admin, _ = _konto(client, "admin3@meldung.example.com", admin=True)
    sid = _session(owner)
    _altmeldung(sid, mid)
    assert client.post(f"/api/admin/sessions/{sid}/hide", headers=admin).status_code == 200
    _melden(client, melder, sid)          # Ruecknahme hebt die Admin-Entscheidung NICHT auf
    assert _flagged(sid)


def test_fake_beruehrt_die_sichtbarkeit_nicht(client):
    _, owner = _konto(client, "besitzer4@meldung.example.com")
    melder, _ = _konto(client, "melder4@meldung.example.com")
    sid = _session(owner)
    _melden(client, melder, sid, "fake"); _melden(client, melder, sid, "fake")
    assert not _flagged(sid)


def test_unecht_zaehler_nur_fuer_admins(client):
    """Seit 27.11.2026 gibt es „wirkt unecht" nicht mehr als Knopf; aeltere Apps schicken es weiter. Die Stimme wird
    gespeichert (Admin-Liste), aber die Zahl sieht niemand ausser Admins — kein oeffentlicher Pranger."""
    a_auth, a_uid = _konto(client, "unecht-besitzer@example.com")
    m_auth, _ = _konto(client, "unecht-melder@example.com")
    adm_auth, _ = _konto(client, "unecht-admin@example.com", admin=True)
    sid = _session(a_uid)
    j = client.post(f"/api/community/sessions/{sid}/vote?kind=fake", headers=m_auth).json()
    assert j["my_fake"] is True and j["fake_count"] == 0          # der Melder sieht keine Zahl
    assert client.get(f"/api/community/sessions/{sid}/social", headers=a_auth).json()["fake_count"] == 0
    assert client.get(f"/api/community/sessions/{sid}/social", headers=adm_auth).json()["fake_count"] == 1
    assert not _flagged(sid)                                      # Sichtbarkeit unveraendert
