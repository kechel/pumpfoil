"""REST-Erweiterungen (02.12.2026): Fahrer in ein eigenes Konto umwandeln (rest_konto.py) und Nachrichten an
REST-Fahrer (rest_nachrichten.py: Ereignis `nachricht`, GET/POST /fahrer/{id}/nachrichten)."""
import re
from datetime import datetime, timedelta, timezone

import pytest

from fed_hilfe import _konto, _sichtbare_session
from test_federation_rest import BASIS, _hoch, _s, rest  # noqa: F401


def _fahrer(client, h, eid, **extra):
    r = client.put(f"{BASIS}/fahrer/{eid}", headers=h, json={"name": f"Erw {eid}", **extra})
    assert r.status_code == 200, r.text
    return r.json()["fahrer_id"]


def _ereignisse(client, h, art):
    return [e for e in client.get(f"{BASIS}/ereignisse?limit=500", headers=h).json()["ereignisse"] if e["art"] == art]


@pytest.fixture
def post(monkeypatch):
    """Mailversand abfangen: [(an, betreff, text)]."""
    from app import mailer
    gesendet = []
    monkeypatch.setattr(mailer, "send_email", lambda to, subj, body: gesendet.append((to, subj, body)) or True)
    return gesendet


def _token(body: str) -> str:
    return re.search(r"/reset\?token=([A-Za-z0-9_\-]+)", body).group(1)


# ------------------------------------------------------------------ 1) Umwandlung in ein eigenes Konto
def test_konto_umwandeln_ganzer_ablauf(client, rest, post):
    from app import models
    from app.federation import stufe1
    from app.federation.register import FedEinwilligung
    db, h = rest["db"], rest["h"]
    uid = _fahrer(client, h, "kw-1")
    s = _s(_hoch(client, h, "kw-1", datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc), fremd_id="kw-fit-1"))
    assert client.post(f"{BASIS}/fahrer/kw-1/einwilligung", headers=h,
                       json={"art": "netzweit", "wert": "erteilt"}).status_code == 200
    assert client.get(f"{BASIS}/fahrer/kw-1/konto", headers=h).json() == {"status": "keins"}

    r = client.post(f"{BASIS}/fahrer/kw-1/konto", headers=h, json={"email": "Umwandlung-KW1@Example.org"})
    assert r.status_code == 202, r.text
    k = r.json()
    assert k["status"] == "eingeladen" and k["email"] == "umwandlung-kw1@example.org" and k["mail_versandt"] is True
    assert len(post) == 1 and post[0][0] == "umwandlung-kw1@example.org"
    token = _token(post[0][2])
    # bis zur Bestaetigung bleibt alles wie bisher
    assert client.get(f"{BASIS}/fahrer/kw-1", headers=h).status_code == 200
    assert client.get(f"{BASIS}/fahrer/kw-1/konto", headers=h).json()["status"] == "eingeladen"
    db.expire_all()
    assert db.get(models.User, uid).email.endswith("@rest.pumpfoil.org")

    r = client.post("/api/auth/reset-password", json={"token": token, "new_password": "eigenes-pw-123"})
    assert r.status_code == 200, r.text
    # normales Konto: Anmeldung mit der Adresse, dieselbe user_id, Sessions und Register bleiben
    r = client.post("/api/auth/login", json={"email": "umwandlung-kw1@example.org", "password": "eigenes-pw-123"})
    assert r.status_code == 200, r.text
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["id"] == uid
    db.expire_all()
    u = db.get(models.User, uid)
    assert db.get(models.Session, s["id"]).user_id == uid and not db.get(models.Session, s["id"]).deleted
    assert db.query(FedEinwilligung).filter_by(user_id=uid, art="netzweit").count() >= 1
    assert "rest_anbieter" not in (u.settings_json or "")
    # Herkunft der alten Session bleibt „rest", der Fahrer traegt kein „ueber <Anbieter>" mehr
    sessions, nutzer = stufe1.aktueller_stand(db, nur_nutzer={uid})
    assert [d["herkunft"] for d in sessions.values()] == ["rest"]
    assert all("anbieter" not in n for n in nutzer.values())
    # fuer den Anbieter ist der Fahrer weg
    r = client.get(f"{BASIS}/fahrer/kw-1", headers=h)
    assert r.status_code == 410 and r.json()["status"] == "umgewandelt" and r.json()["fahrer_id"] == uid
    assert client.get(f"{BASIS}/fahrer/kw-1/sessions", headers=h).status_code == 404
    assert client.get(f"{BASIS}/sessions/{s['id']}", headers=h).status_code == 404
    assert client.delete(f"{BASIS}/fahrer/kw-1", headers=h).status_code == 404
    assert client.put(f"{BASIS}/fahrer/kw-1", headers=h, json={"name": "Neu"}).status_code == 409
    ev = _ereignisse(client, h, "fahrer_umgewandelt")
    assert len(ev) == 1 and ev[0]["externe_id"] == "kw-1" and ev[0]["fahrer_id"] == uid
    assert _ereignisse(client, rest["h2"], "fahrer_umgewandelt") == []          # nur der eigene Anbieter
    # derselbe Link geht nicht zweimal
    assert client.post("/api/auth/reset-password", json={"token": token, "new_password": "x" * 10}).status_code == 400
    # Aufraeumen (die Fixture loescht nur noch verknuepfte REST-Fahrer)
    from app import loeschung
    loeschung.konto_loeschen(db, u)


def test_konto_kollision_neu_senden_zuruecknehmen(client, rest, post, monkeypatch):
    db, h = rest["db"], rest["h"]
    _konto(client, "vergeben-kw2@example.org", "Vergeben KW")
    _fahrer(client, h, "kw-2")
    _fahrer(client, h, "kw-3")
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "VERGEBEN-kw2@example.org"}).status_code == 409
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "x@rest.pumpfoil.org"}).status_code == 400
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "keine-adresse"}).status_code == 422
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=rest["h2"], json={"email": "a@example.org"}).status_code == 404
    assert post == []
    # Einladung, neu senden (alter Link ungueltig), eine offene Einladung reserviert die Adresse
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "kw2@example.org"}).status_code == 202
    alt = _token(post[-1][2])
    assert client.post(f"{BASIS}/fahrer/kw-3/konto", headers=h, json={"email": "kw2@example.org"}).status_code == 409
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "kw2-neu@example.org"}).status_code == 202
    neu = _token(post[-1][2])
    assert client.post("/api/auth/reset-password", json={"token": alt, "new_password": "x" * 10}).status_code == 400
    assert client.get(f"{BASIS}/fahrer/kw-2/konto", headers=h).json()["email"] == "kw2-neu@example.org"
    # zuruecknehmen: Link ungueltig, Fahrer bleibt REST-Fahrer
    r = client.delete(f"{BASIS}/fahrer/kw-2/konto", headers=h)
    assert r.json() == {"status": "keins", "zurueckgenommen": True}
    assert client.post("/api/auth/reset-password", json={"token": neu, "new_password": "x" * 10}).status_code == 400
    assert client.get(f"{BASIS}/fahrer/kw-2", headers=h).status_code == 200
    assert client.delete(f"{BASIS}/fahrer/kw-2/konto", headers=h).json()["zurueckgenommen"] is False
    # Grenze: 3 je Stunde (zwei schon verbraucht)
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "kw2-3@example.org"}).status_code == 202
    assert client.post(f"{BASIS}/fahrer/kw-2/konto", headers=h, json={"email": "kw2-4@example.org"}).status_code == 429
    # Kollision erst beim Setzen (Adresse inzwischen anderweitig registriert) -> 409, nichts geaendert
    letzt = _token(post[-1][2])
    _konto(client, "kw2-3@example.org", "Schneller KW")
    assert client.post("/api/auth/reset-password", json={"token": letzt, "new_password": "x" * 10}).status_code == 409
    assert client.get(f"{BASIS}/fahrer/kw-2", headers=h).status_code == 200
    # kopfloser Knoten: keine Anmeldung fuer Fahrer
    monkeypatch.setenv("FED_HEADLESS", "1")
    assert client.post(f"{BASIS}/fahrer/kw-3/konto", headers=h, json={"email": "kw3@example.org"}).status_code == 409


# ------------------------------------------------------------------ 2) Nachrichten an REST-Fahrer
def _alt(db, *uids):
    """Konten aelter als 24 h (sonst greift die strengere Chat-Drossel fuer neue Konten)."""
    from app import models
    for uid in uids:
        db.get(models.User, uid).created_at = datetime.now(timezone.utc) - timedelta(days=3)
    db.commit()


def _dm(a, b):
    x, y = sorted([a, b])
    return f"dm:{x}-{y}"


def test_nachrichten_ereignisse_lesen_schreiben(client, rest):
    from app import models
    from app.federation import rest_nachrichten as N
    db, h = rest["db"], rest["h"]
    r_id = _fahrer(client, h, "na-1")
    w_id, wh = _konto(client, "web-na1@example.org", "Web NA")
    x_id, xh = _konto(client, "dritt-na1@example.org", "Dritt NA")
    _alt(db, r_id, w_id, x_id)
    s_r = _sichtbare_session(db, r_id, "na-sess-r")
    s_w = _sichtbare_session(db, w_id, "na-sess-w")
    # Kommentar des REST-Fahrers unter W's Session (wie frueher geschrieben) — W antwortet darauf
    k_r = models.ChatMessage(scope=f"session:{s_w.id}", user_id=r_id, text="Starke Runde")
    db.add(k_r)
    db.commit()
    assert client.post(f"/api/chat?scope={_dm(w_id, r_id)}", headers=wh, json={"text": "Hallo REST"}).status_code == 200
    k_w = client.post(f"/api/chat?scope=session:{s_r.id}", headers=wh, json={"text": "Schoene Session"}).json()
    assert client.post(f"/api/chat?scope=session:{s_w.id}", headers=wh,
                       json={"text": "Danke dir", "reply_to": k_r.id}).status_code == 200
    assert client.post(f"/api/chat?scope=session:{s_w.id}", headers=wh, json={"text": "Allgemein"}).status_code == 200
    assert client.post(f"/api/chat?scope={_dm(w_id, x_id)}", headers=wh, json={"text": "Privat an X"}).status_code == 200
    db.expire_all()
    assert N.melden(db) == 3
    assert N.melden(db) == 0                                  # nichts doppelt
    ev = _ereignisse(client, h, "nachricht")
    assert sorted(e["typ"] for e in ev) == ["dm", "kommentar", "kommentar_antwort"]
    assert all(e["externe_id"] == "na-1" and e["von"]["name"] == "Web NA" and e["richtung"] == "ein" for e in ev)
    je = {e["typ"]: e for e in ev}
    assert je["dm"]["text"] == "Hallo REST" and je["dm"]["an_user_id"] == r_id and je["dm"]["session_id"] is None
    assert je["kommentar"]["session_id"] == s_r.id and je["kommentar_antwort"]["antwort_auf"] == k_r.id
    assert "Privat an X" not in str(ev) and "Allgemein" not in str(ev)
    assert _ereignisse(client, rest["h2"], "nachricht") == []         # nur der eigene Anbieter

    # Lesen mit Paging: drei eingehende + der eigene Kommentar
    alle = client.get(f"{BASIS}/fahrer/na-1/nachrichten", headers=h).json()
    assert [(n["richtung"], n["typ"]) for n in alle["nachrichten"]] == [
        ("aus", "kommentar"), ("ein", "dm"), ("ein", "kommentar"), ("ein", "kommentar_antwort")]
    seite = client.get(f"{BASIS}/fahrer/na-1/nachrichten?limit=2", headers=h).json()
    assert seite["mehr"] is True and len(seite["nachrichten"]) == 2
    rest2 = client.get(f"{BASIS}/fahrer/na-1/nachrichten?seit={seite['bis']}", headers=h).json()
    assert rest2["mehr"] is False and len(rest2["nachrichten"]) == 2
    assert client.get(f"{BASIS}/fahrer/na-1/nachrichten", headers=rest["h2"]).status_code == 404

    # Schreiben im Namen des Fahrers: DM und Antwort auf einen Kommentar
    r = client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h, json={"an_user_id": w_id, "text": "Danke fuer die DM"})
    assert r.status_code == 200, r.text
    assert r.json()["richtung"] == "aus" and r.json()["typ"] == "dm" and r.json()["an_user_id"] == w_id
    sicht_w = client.get(f"/api/chat?scope={_dm(w_id, r_id)}", headers=wh).json()
    assert [m["text"] for m in sicht_w] == ["Hallo REST", "Danke fuer die DM"]
    r = client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h, json={"antwort_auf": k_w["id"], "text": "Merci"})
    assert r.status_code == 200, r.text
    assert r.json()["typ"] == "kommentar" and r.json()["session_id"] == s_r.id and r.json()["antwort_auf"] == k_w["id"]
    assert client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h, json={"text": "x"}).status_code == 400
    assert client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h,
                       json={"text": "x", "an_user_id": w_id, "antwort_auf": k_w["id"]}).status_code == 400
    privat = db.query(models.ChatMessage).filter_by(text="Privat an X").one()
    assert client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h,
                       json={"antwort_auf": privat.id, "text": "mitlesen?"}).status_code == 404
    assert client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h,
                       json={"an_user_id": r_id, "text": "an mich"}).status_code == 400
    db.expire_all()
    assert N.melden(db) == 0                                  # eigene Nachrichten sind kein Ereignis

    # ausgeblendete Nachrichten kommen nicht an
    m = models.ChatMessage(scope=_dm(x_id, r_id), user_id=x_id, text="ausgeblendet", hidden=True)
    db.add(m)
    db.commit()
    assert N.melden(db) == 0
    assert "ausgeblendet" not in str(client.get(f"{BASIS}/fahrer/na-1/nachrichten", headers=h).json())

    # Blockieren wie im Web: keine Nachrichten in beide Richtungen, alte verschwinden aus der Liste
    assert client.post("/api/chat/block", headers=wh, json={"user_id": r_id}).status_code == 200
    r = client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h, json={"an_user_id": w_id, "text": "trotzdem"})
    assert r.status_code == 403
    assert client.post(f"/api/chat?scope=session:{s_r.id}", headers=wh, json={"text": "neu"}).status_code == 403
    assert all(n["von"]["user_id"] != w_id
               for n in client.get(f"{BASIS}/fahrer/na-1/nachrichten", headers=h).json()["nachrichten"])

    # Social-Freigabe: unter 13 kein Chat (wie require_social im Web)
    _fahrer(client, h, "na-1", altersgruppe="under13")
    r = client.post(f"{BASIS}/fahrer/na-1/nachrichten", headers=h, json={"an_user_id": x_id, "text": "hallo"})
    assert r.status_code == 403 and "social_disabled" in r.text


def test_nachrichten_ueber_servergrenzen(client, rest, monkeypatch):
    """Fahrer anderer Server: DMs nur mit „Ja" des REST-Fahrers (Interaktionssperre), in beide Richtungen."""
    from app import models
    from app.federation import anmeldung, chat, jugend, relay2
    from app.federation import rest_nachrichten as N
    from app.federation.modelle import FedFremdNutzer, FedPartner
    monkeypatch.setattr(jugend, "hat_ja", lambda u: relay2.zustimmung(u) is True)      # echte Regel
    db, h = rest["db"], rest["h"]
    r_id = _fahrer(client, h, "nf-1")
    _alt(db, r_id)
    p = FedPartner(instanz="rest-nachricht.test", basis_url="https://rest-nachricht.test", schluessel="x")
    db.add(p)
    db.commit()
    try:
        g = anmeldung.schatten_konto(db, p, "nf-77", "Fern NF", "DE", None)
        db.commit()
        d = {"fed_id": f"{p.instanz}:1", "von": {"instanz": p.instanz, "id": "nf-77"},
             "an": {"instanz": "hier.test", "id": r_id}, "text": "Gruss von drueben", "eigener": {"name": "Fern NF"}}
        # ohne Ja: weder schreiben noch annehmen
        r = client.post(f"{BASIS}/fahrer/nf-1/nachrichten", headers=h, json={"an_user_id": g.id, "text": "hi"})
        assert r.status_code == 403 and r.json()["detail"] == jugend.INTERAKTION_HINWEIS
        with pytest.raises(Exception):
            chat.empfangen(db, p, d)
        db.rollback()
        # mit Ja: beides
        assert client.post(f"{BASIS}/fahrer/nf-1/einwilligung", headers=h,
                           json={"art": "netzweit", "wert": "erteilt"}).status_code == 200
        db.expire_all()
        assert chat.empfangen(db, p, d)["ok"] is True
        assert N.melden(db) == 1
        ev = [e for e in _ereignisse(client, h, "nachricht") if e["externe_id"] == "nf-1"]
        assert len(ev) == 1 and ev[0]["von"]["anderer_knoten"] is True and ev[0]["text"] == "Gruss von drueben"
        r = client.post(f"{BASIS}/fahrer/nf-1/nachrichten", headers=h, json={"antwort_auf": ev[0]["nachricht_id"],
                                                                           "text": "Gruss zurueck"})
        assert r.status_code == 200, r.text
        assert r.json()["an_user_id"] == g.id and r.json()["antwort_auf"] == ev[0]["nachricht_id"]
    finally:
        from app import loeschung
        db.rollback()
        for n in db.query(FedFremdNutzer).filter_by(partner_id=p.id).all():
            u = db.get(models.User, n.user_id)
            db.delete(n)
            db.commit()
            if u is not None:
                loeschung.konto_loeschen(db, u)
        db.delete(db.get(FedPartner, p.id))
        db.commit()
