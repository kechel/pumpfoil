"""Sportarten im Austausch je Knoten (20.11.2026): raus filtert den Soll-Stand (Umklassifizieren -> Loeschmarke),
rein verwirft fremde Sessions anderer Sportarten, Einstellung aendern hat die dokumentierten Folgen."""
import pytest

from fed_hilfe import _kn, _konto, _sichtbare_session, einspielen, fed, kn  # noqa: F401  (Fixture)


@pytest.fixture(autouse=True)
def _zuruecksetzen():
    yield
    from app.db import SessionLocal
    from app.federation.auftritt import InstEinstellung
    db = SessionLocal()
    db.query(InstEinstellung).filter_by(schluessel="fed_sportarten").delete()
    db.commit()
    db.close()


def test_raus_filter_und_umklassifizieren(client, fed):
    from app.federation import sportarten, stufe1
    db = fed["db"]
    uid, _h = _konto(client, "sport-raus@b.de", "Sportraus")
    s = _sichtbare_session(db, uid, "sport-raus-1")
    sessions, _n = stufe1.aktueller_stand(db, nur_nutzer={uid})
    assert _kn(db, "sport-raus-1") in sessions                        # Vorgabe: alle Sportarten
    sportarten.setzen(db, ["pumpfoil"], None)
    assert _kn(db, "sport-raus-1") in stufe1.aktueller_stand(db, nur_nutzer={uid})[0]
    s.sport_class = "wingfoil"                                # nachtraeglich umklassifiziert
    db.commit()
    assert _kn(db, "sport-raus-1") not in stufe1.aktueller_stand(db, nur_nutzer={uid})[0]
    sportarten.setzen(db, ["pumpfoil", "wingfoil"], None)
    assert _kn(db, "sport-raus-1") in stufe1.aktueller_stand(db, nur_nutzer={uid})[0]


def test_umklassifizieren_gibt_loeschmarke(client, fed):
    """Ende zu Ende ueber die Ausgabe: erst `session`, nach dem Wechsel auf eine nicht erlaubte Sportart `loeschung_session`."""
    from app.federation import sportarten, stufe1
    from app.federation.ausgabe import _hash
    from app.federation.modelle import FedAenderung
    db = fed["db"]
    uid, _h = _konto(client, "sport-loesch@b.de", "Sportloesch")
    s = _sichtbare_session(db, uid, "sport-loesch-1")
    sportarten.setzen(db, ["pumpfoil"], None)
    stufe1.ausgeben(db, _hash, nur_nutzer={uid})
    db.commit()
    assert db.query(FedAenderung).filter_by(art="session", schluessel=_kn(db, "sport-loesch-1")).count() == 1
    s.sport_class = "kitefoil"
    db.commit()
    stufe1.ausgeben(db, _hash, nur_nutzer={uid})
    db.commit()
    assert db.query(FedAenderung).filter_by(art="loeschung_session", schluessel=_kn(db, "sport-loesch-1")).count() == 1


def test_rein_verwirft_andere_sportarten(fed):
    from app.federation import abgleich, sportarten
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    sportarten.setzen(db, None, ["pumpfoil"])
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "9", "daten": {"id": "9", "name": "Wing", "land": "DE"}},
        {"art": "session", "schluessel": kn("rein-wing"), "daten": {"session_uuid": kn("rein-wing"), "nutzer": "9",
                                                                 "start": "2026-11-01T10:00:00Z", "sport": "wingfoil"}},
        {"art": "session", "schluessel": kn("rein-pump"), "daten": {"session_uuid": kn("rein-pump"), "nutzer": "9",
                                                                 "start": "2026-11-01T12:00:00Z", "sport": "pumpfoil"}}])
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rein-wing")).first() is None
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rein-pump")).first() is not None


def test_rein_enger_loescht_vorhandene_weiter_setzt_cursor_zurueck(fed):
    from app.federation import abgleich, sportarten
    from app.federation.modelle import FedFremdSession, FedPartner
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "8", "daten": {"id": "8", "name": "Kite", "land": "DE"}},
        {"art": "session", "schluessel": kn("eng-kite"), "daten": {"session_uuid": kn("eng-kite"), "nutzer": "8",
                                                                "start": "2026-11-02T10:00:00Z", "sport": "kitefoil"}}])
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("eng-kite")).first() is not None
    p.cursor = 77
    db.commit()
    r = sportarten.setzen(db, None, ["pumpfoil"])
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("eng-kite")).first() is None
    assert any("entfernt" in f for f in r["folgen"])
    assert db.get(FedPartner, p.id).cursor == 77              # enger: kein neuer Abgleich noetig
    r = sportarten.setzen(db, None, None)                     # wieder alle -> ab Anfang
    assert db.get(FedPartner, p.id).cursor == 0
    assert any("ab Anfang" in f for f in r["folgen"])


def test_setzen_prueft(fed):
    from app.federation import sportarten
    with pytest.raises(ValueError):
        sportarten.setzen(fed["db"], ["quidditch"], None)
    with pytest.raises(ValueError):
        sportarten.setzen(fed["db"], [], None)


def test_admin_api(client, fed, monkeypatch):
    from app import models
    from app.db import SessionLocal
    uid, h = _konto(client, "sport-admin@b.de", "Sportadmin")
    db = SessionLocal()
    db.get(models.User, uid).is_admin = True
    db.commit()
    db.close()
    r = client.get("/api/fed/admin/sportarten", headers=h).json()
    assert r["raus"] is None and r["rein"] is None and "wingfoil" in r["bekannt"]
    r = client.put("/api/fed/admin/sportarten", json={"raus": ["pumpfoil"], "rein": None}, headers=h)
    assert r.status_code == 200 and r.json()["raus"] == ["pumpfoil"]
    assert client.put("/api/fed/admin/sportarten", json={"raus": ["x"]}, headers=h).status_code == 400
