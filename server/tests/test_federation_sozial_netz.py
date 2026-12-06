"""Likes und Kommentare netzweit synchronisiert (sozial_netz.py, 02.12.2026, Jan: „warum wird das nicht einfach mit
gesynct und dann lokal ganz normal angezeigt?"). Kommentare nur mit Ja; Likes ohne Ja anonym, nur als Zaehler."""
import json
from datetime import datetime, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _konto, _pub_b64, _sichtbare_session, einspielen, eintrag, fed, kn  # noqa: F401  (Fixture)


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



def _ja(db, uid, an=True):
    from app import models
    u = db.get(models.User, uid)
    s = json.loads(u.settings_json or "{}")
    s["fed_global"] = an
    u.settings_json = json.dumps(s)
    db.commit()
    return u


def test_heimat_uebernimmt_kommentar_und_like_mit_hausrecht(client, fed):  # noqa: F811
    """Wir sind Heimat: kommentar_in/like_in eines Partner-Fahrers landen als Gast-Kommentar/-Like an unserer Session,
    erscheinen in unserem Netz-Stand (mit `ursprung`), Bearbeiten/Loeschen wirken; Kommentare aus -> nicht uebernommen;
    anonymer Like zaehlt, steht aber nicht in „Wer hat geliked"."""
    from app import models
    from app.federation import kennung, sozial_netz
    db, p, key = fed["db"], fed["partner"], fed["key"]
    uid, h = _konto(client, "sn-heim@example.org", "SnHeim")
    _ja(db, uid)
    s = _sichtbare_session(db, uid, "sn-heim-1")
    u = kennung.netz(s.id)
    kk = f"{u}:7"
    d = {"session": u, "nutzer": "55", "name": "SnFern", "text": "hallo", "zeit": datetime.now(timezone.utc).isoformat()}
    einspielen(key, db, p, [{"art": "kommentar_in", "schluessel": kk, "daten": d}])
    m = db.query(models.ChatMessage).filter_by(scope=f"session:{s.id}").one()
    assert m.text == "hallo"
    st = sozial_netz.kommentar_stand(db)
    assert st[f"{u}:{m.id}"]["ursprung"] == {"heimat": p.instanz, "schluessel": kk}
    assert st[f"{u}:{m.id}"]["autor"]["id"] == "55"
    einspielen(key, db, p, [{"art": "kommentar_in", "schluessel": kk, "daten": {**d, "text": "hallo besser"}}])
    db.expire_all()
    assert db.get(models.ChatMessage, m.id).text == "hallo besser"
    einspielen(key, db, p, [{"art": "loeschung_kommentar_in", "schluessel": kk}])
    assert db.query(models.ChatMessage).filter_by(scope=f"session:{s.id}").count() == 0
    # Hausrecht: Kommentare aus -> nicht uebernommen
    eig = db.get(models.User, uid)
    eig.settings_json = json.dumps({**json.loads(eig.settings_json or "{}"), "comments_off": True})
    db.commit()
    einspielen(key, db, p, [{"art": "kommentar_in", "schluessel": f"{u}:8", "daten": {**d, "text": "zu spaet"}}])
    assert db.query(models.ChatMessage).filter_by(scope=f"session:{s.id}").count() == 0
    # anonymer Like: zaehlt, keine Person
    lk = f"{u}:m-abcdef0123456789abcdef01"
    einspielen(key, db, p, [{"art": "like_in", "schluessel": lk, "daten": {"session": u, "anonym": True}}])
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 1
    liker = db.get(models.User, db.query(models.SessionLike.user_id).filter_by(session_id=s.id).scalar())
    assert liker.hidden is True and not liker.display_name
    assert client.get(f"/api/community/sessions/{s.id}/likes", headers=h).json() == []
    einspielen(key, db, p, [{"art": "like_in", "schluessel": f"{u}:56", "daten": {"session": u, "nutzer": "56", "name": "SnFern2"}}])
    db.commit()                                       # abgleich.einspielen committet der Aufrufer (abgleich.holen)
    assert [x["name"] for x in client.get(f"/api/community/sessions/{s.id}/likes", headers=h).json()] == ["SnFern2"]
    einspielen(key, db, p, [{"art": "loeschung_like_in", "schluessel": lk}])
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 1
    # Anzahl ohne Ja (06.12.2026): <session>:anonym traegt n Likes, aendern/weg passt die Zahl an, nie in „Wer"
    ak = f"{u}:anonym"
    einspielen(key, db, p, [{"art": "like_in", "schluessel": ak, "daten": {"session": u, "anonym": 3}}])
    db.commit()
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 4
    assert [x["name"] for x in client.get(f"/api/community/sessions/{s.id}/likes", headers=h).json()] == ["SnFern2"]
    einspielen(key, db, p, [{"art": "like_in", "schluessel": ak, "daten": {"session": u, "anonym": 1}}])
    db.commit()
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 2
    einspielen(key, db, p, [{"art": "like_in", "schluessel": ak, "daten": {"session": u, "anonym": True}}])   # kein int
    db.commit()
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 1
    einspielen(key, db, p, [{"art": "like_in", "schluessel": ak, "daten": {"session": u, "anonym": 2}}])
    einspielen(key, db, p, [{"art": "loeschung_like_in", "schluessel": ak}])
    db.commit()
    assert db.query(models.SessionLike).filter_by(session_id=s.id).count() == 1


def test_spiegel_ueber_relay_und_eigener_kommentar(client, fed):  # noqa: F811
    """Wir sind weder Heimat noch Verfasser: Kommentar einer Relay-Herkunft (Heimat der Session) landet im lokalen
    Chat-Raum fed:<uuid>, geht ins eigene Relay-Log weiter, Loeschmarke der Heimat entfernt ihn. Bestaetigt die Heimat
    unseren EIGENEN Kommentar (ursprung), entsteht keine Kopie."""
    from app import models
    from app.federation import relay2, sozial_netz
    from app.federation.modelle import FedFremdSession, FedPartner
    db, p = fed["db"], fed["partner"]
    rk = Ed25519PrivateKey.generate()
    r = FedPartner(instanz="fern-heim.test", basis_url="https://fern-heim.test", schluessel=_pub_b64(rk), aktiv=True,
                   nur_relay=True, stufe_max=1)
    db.add(r)
    db.flush()
    u = kn("sn-relay", "fern-heim.test")
    db.add(FedFremdSession(partner_id=r.id, session_uuid=u, remote_user_id="3", sport="pumpfoil", daten_json="{}"))
    db.commit()
    k = f"{u}:41"
    d = {"session": u, "autor": {"heimat": "dritt.test", "id": "9", "name": "SnDritt"}, "text": "von weit",
         "zeit": "2026-12-02T10:00:00+00:00"}
    e = eintrag(rk, "kommentar", k, d, heimat="fern-heim.test", herkunft=True)
    e["daten"]["netzweit"] = True
    assert relay2.einspielen(db, [e], von=p) == 1
    m = db.query(models.ChatMessage).filter_by(scope=f"fed:{u}").one()
    assert m.text == "von weit" and db.get(models.User, m.user_id).display_name
    assert db.query(relay2.FedRelayLog).filter_by(herkunft="fern-heim.test", art="kommentar", schluessel=k).count() == 1
    weg = eintrag(rk, "loeschung_kommentar", k, None, heimat="fern-heim.test", herkunft=True)
    weg["daten"]["netzweit"] = True
    relay2.einspielen(db, [weg], von=p)
    assert db.query(models.ChatMessage).filter_by(scope=f"fed:{u}").count() == 0
    # eigener Kommentar (mit Ja) -> kommentar_in; Bestaetigung der Heimat erzeugt keine Kopie
    uid, h = _konto(client, "sn-eigen@example.org", "SnEigen")
    _ja(db, uid)
    rr = client.post(f"/api/chat?scope=fed:{u}", headers=h, json={"text": "mein Senf"})
    assert rr.status_code == 200, rr.text
    mid = rr.json()["id"]
    st = sozial_netz.kommentar_in_stand(db)
    assert st[f"{u}:{mid}"]["text"] == "mein Senf" and st[f"{u}:{mid}"]["nutzer"] == _fk(uid)
    echo = eintrag(rk, "kommentar", f"{u}:77", {"session": u, "autor": {"heimat": "fern-heim.test", "id": "x"},
                                                "text": "mein Senf", "ursprung": {"heimat": "hier.test", "schluessel": f"{u}:{mid}"}},
                   heimat="fern-heim.test", herkunft=True)
    echo["daten"]["netzweit"] = True
    relay2.einspielen(db, [echo], von=p)
    assert db.query(models.ChatMessage).filter_by(scope=f"fed:{u}").count() == 1
    assert db.query(sozial_netz.FedKommentar).filter_by(art="eigen", chat_message_id=mid).count() == 1
    assert f"{u}:{mid}" in sozial_netz.kommentar_in_stand(db)          # eigener bleibt im eigenen Stand


def test_ausgabe_ohne_ja_like_anonym_kommentar_nicht(client, fed, monkeypatch):  # noqa: F811
    """Eigene Fahrer: Like ohne Ja reist nur als Pseudonym (keine Konto-ID, kein Name), Kommentieren ohne Ja geht nicht;
    beides steht nach dem Takt mit Beleg im Log (Stufe 1 + Relay)."""
    from app.federation import ausgabe, jugend, sozial_netz
    from app.federation.modelle import FedAenderung, FedFremdSession
    db, p = fed["db"], fed["partner"]
    u = kn("sn-aus")
    db.add(FedFremdSession(partner_id=p.id, session_uuid=u, remote_user_id="4", sport="pumpfoil", daten_json="{}"))
    db.commit()
    uid, h = _konto(client, "sn-nein@example.org", "SnNein")
    _ja(db, uid, False)
    monkeypatch.setattr(jugend, "hat_ja", lambda x: False)
    assert client.post(f"/api/fed/session/{u}/like", headers=h).json()["liked"] is True
    assert client.post(f"/api/chat?scope=fed:{u}", headers=h, json={"text": "ohne Ja"}).status_code == 403
    st = sozial_netz.like_in_stand(db)
    (k, d), = [(k, d) for k, d in st.items() if k.startswith(u + ":")]
    # 06.12.2026: nur die Anzahl je Session, kein Pseudonym je Fahrer (Jan: „keine Kennung")
    assert k == f"{u}:anonym" and d == {"session": u, "anonym": 1}
    uid2, h2 = _konto(client, "sn-nein2@example.org", "SnNein2")
    _ja(db, uid2, False)
    assert client.post(f"/api/fed/session/{u}/like", headers=h2).json()["liked"] is True
    assert sozial_netz.like_in_stand(db)[f"{u}:anonym"] == {"session": u, "anonym": 2}
    assert client.post(f"/api/fed/session/{u}/like", headers=h2).json()["liked"] is False
    ausgabe.aktualisieren(db)
    e = db.query(FedAenderung).filter_by(art="like_in", schluessel=k).one()
    assert "SnNein" not in e.daten_json and json.loads(e.daten_json)["beleg"]
    # Zuruecknehmen -> Loeschmarke
    assert client.post(f"/api/fed/session/{u}/like", headers=h).json()["liked"] is False
    ausgabe.aktualisieren(db)
    assert db.query(FedAenderung).filter_by(art="loeschung_like_in", schluessel=k).count() == 1
