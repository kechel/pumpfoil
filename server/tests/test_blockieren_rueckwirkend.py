"""Blockieren wirkt rueckwirkend (06.12.2026, app/blocks.py): „blockieren soll alles, auch rueckwirkend, vom blockierte
user blockieren". Eine Sperre in EINER Richtung blendet fuer BEIDE alles des anderen aus — auch was vorher entstand."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone


def _konto(client, tag, admin=False):
    r = client.post("/api/auth/register", json={"email": f"blk-{tag}-{secrets.token_hex(3)}@t.de", "password": "supersecret"})
    kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    uid = client.get("/api/auth/me", headers=kopf).json()["id"]
    if admin:
        from app import models
        from app.db import SessionLocal
        db = SessionLocal()
        try:
            db.get(models.User, uid).is_admin = True
            db.commit()
        finally:
            db.close()
    return uid, kopf


def _session(uid):
    """Feed-taugliche Session (mit Auswertung), juengste im Feed."""
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        t = datetime.now(timezone.utc) - timedelta(minutes=5)
        s = models.Session(session_uuid=secrets.token_hex(16), user_id=uid, started_at=t, ended_at=t + timedelta(minutes=3),
                           sport="pumpfoil", sport_class="pumpfoil", is_pumpfoil=True, status="analyzed", data_quality="ok")
        db.add(s); db.commit()
        db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=2,
                                     foiling_distance_m=200.0))
        db.commit()
        return s.id
    finally:
        db.close()


def _post(client, kopf, scope, text, **extra):
    r = client.post("/api/chat", params={"scope": scope}, headers=kopf, json={"text": text, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _texte(client, kopf, scope):
    return [m["text"] for m in client.get("/api/chat", params={"scope": scope, "limit": 100}, headers=kopf).json()]


def _feed_ids(client, kopf):
    r = client.get("/api/community/sessions", params={"sport": "all", "accel_only": "false", "limit": 100}, headers=kopf)
    assert r.status_code == 200, r.text
    return {x["session_id"] for x in r.json()}


def _sperren(client, kopf, uid):
    assert client.post("/api/chat/block", headers=kopf, json={"user_id": uid}).status_code == 200


def _entsperren(client, kopf, uid):
    assert client.delete(f"/api/chat/block/{uid}", headers=kopf).status_code == 200


def test_alte_kommentare_und_chat_in_beide_richtungen(client):
    (a, ka), (b, kb), (c, kc) = _konto(client, "a"), _konto(client, "b"), _konto(client, "c")
    sid_c = _session(c)
    sc = f"session:{sid_c}"
    tb = f"von b {secrets.token_hex(3)}"
    ta = f"von a {secrets.token_hex(3)}"
    _post(client, kb, sc, tb)
    _post(client, ka, sc, ta)
    gb = f"global b {secrets.token_hex(3)}"
    mid_gb = _post(client, kb, "global:main", gb)["id"]
    # Dritter antwortet auf b — das Zitat darf b's Text fuer a nicht verraten.
    antwort = f"antwort c {secrets.token_hex(3)}"
    _post(client, kc, "global:main", antwort, reply_to=mid_gb)
    assert client.get(f"/api/sessions/{sid_c}", headers=ka).json()["comment_count"] == 2

    _sperren(client, ka, b)   # a sperrt b — VOR der Sperre Geschriebenes verschwindet trotzdem

    # Sicht des Sperrenden
    assert tb not in _texte(client, ka, sc) and ta in _texte(client, ka, sc)
    assert gb not in _texte(client, ka, "global:main")
    zeile = next(m for m in client.get("/api/chat", params={"scope": "global:main", "limit": 100}, headers=ka).json()
                 if m["text"] == antwort)
    assert zeile["reply_to"]["missing"] is True and "text" not in zeile["reply_to"]
    assert client.get(f"/api/sessions/{sid_c}", headers=ka).json()["comment_count"] == 1
    # Sicht des Gesperrten (andere Richtung)
    assert ta not in _texte(client, kb, sc) and tb in _texte(client, kb, sc)
    assert client.get(f"/api/sessions/{sid_c}", headers=kb).json()["comment_count"] == 1
    # Unbeteiligte sehen alles
    assert {ta, tb} <= set(_texte(client, kc, sc))
    assert gb in _texte(client, kc, "global:main")

    _entsperren(client, ka, b)
    assert {ta, tb} <= set(_texte(client, ka, sc))
    assert gb in _texte(client, ka, "global:main")


def test_likes_zaehlen_ohne_gesperrte(client):
    (a, ka), (b, kb), (c, kc) = _konto(client, "a"), _konto(client, "b"), _konto(client, "c")
    sid = _session(c)
    assert client.post(f"/api/community/sessions/{sid}/like", headers=kb).status_code == 200
    assert client.get(f"/api/sessions/{sid}", headers=ka).json()["like_count"] == 1
    _sperren(client, ka, b)
    d = client.get(f"/api/sessions/{sid}", headers=ka).json()
    assert d["like_count"] == 0 and d["liked"] is False
    # Eigenes Like zaehlt weiter; auch die Antwort des Like-Knopfs rechnet ohne b.
    r = client.post(f"/api/community/sessions/{sid}/like", headers=ka).json()
    assert r == {"like_count": 1, "liked": True}
    # Feed-Karte: gleiche Zahl
    karte = next(x for x in client.get("/api/community/sessions", params={"sport": "all", "accel_only": "false",
                                                                          "limit": 100}, headers=ka).json()
                 if x["session_id"] == sid)
    assert karte["like_count"] == 1 and karte["liked"] is True
    # Fuer den Unbeteiligten zaehlen beide
    assert client.get(f"/api/sessions/{sid}", headers=kc).json()["like_count"] == 2
    _entsperren(client, ka, b)
    assert client.get(f"/api/sessions/{sid}", headers=ka).json()["like_count"] == 2


def test_feed_und_session_detail(client):
    (a, ka), (b, kb), (c, kc) = _konto(client, "a"), _konto(client, "b"), _konto(client, "c")
    sid_a, sid_b = _session(a), _session(b)
    assert sid_b in _feed_ids(client, ka)
    _sperren(client, kb, a)   # b sperrt a: beide sehen den anderen nicht mehr
    assert sid_b not in _feed_ids(client, ka)
    assert sid_a not in _feed_ids(client, kb)
    assert client.get(f"/api/sessions/{sid_b}", headers=ka).status_code == 404
    assert client.get(f"/api/sessions/{sid_a}", headers=kb).status_code == 404
    assert client.get(f"/api/community/foiler/{b}", headers=ka).status_code == 404
    # Eigene Session und Unbeteiligte unberuehrt
    assert client.get(f"/api/sessions/{sid_a}", headers=ka).status_code == 200
    assert {sid_a, sid_b} <= _feed_ids(client, kc)
    assert client.get(f"/api/sessions/{sid_b}", headers=kc).status_code == 200
    _entsperren(client, kb, a)
    assert sid_b in _feed_ids(client, ka)
    assert client.get(f"/api/sessions/{sid_b}", headers=ka).status_code == 200


def test_sperre_gilt_auch_fuer_admins(client):
    """06.12.2026 (Jan: „admin-ausnahmen machen wir glaube nicht"): blockiert ein Admin jemanden, sieht auch er ihn in den
    normalen Ansichten nicht mehr."""
    (adm, kadm), (b, kb) = _konto(client, "adm", admin=True), _konto(client, "b")
    sid_b = _session(b)
    t = f"b fuer admin {secrets.token_hex(3)}"
    _post(client, kb, f"session:{sid_b}", t)
    _sperren(client, kadm, b)
    assert t not in _texte(client, kadm, f"session:{sid_b}")
    assert client.get(f"/api/sessions/{sid_b}", headers=kadm).status_code == 404
    assert sid_b not in _feed_ids(client, kadm)


def test_admins_sind_nicht_blockierbar(client):
    """06.12.2026: Admins lassen sich nicht blockieren (sonst entzoege sich ein Nutzer der Moderation); eine alte Sperre
    gegen einen Admin zaehlt nicht — der Admin sieht weiter alles von diesem Nutzer."""
    from app import models
    from app.db import SessionLocal
    (adm, kadm), (b, kb) = _konto(client, "adm2", admin=True), _konto(client, "b2")
    r = client.post("/api/chat/block", headers=kb, json={"user_id": adm})
    assert r.status_code == 403
    db = SessionLocal()
    try:
        db.add(models.UserBlock(blocker_id=b, blocked_id=adm))      # Altbestand
        db.commit()
    finally:
        db.close()
    sid_b = _session(b)
    t = f"b trotz sperre {secrets.token_hex(3)}"
    _post(client, kb, f"session:{sid_b}", t)
    assert t in _texte(client, kadm, f"session:{sid_b}")
    assert client.get(f"/api/sessions/{sid_b}", headers=kadm).status_code == 200
