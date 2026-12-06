"""Stichtag je Verbindung (30.11.2026, stichtag.py): Sessions erst ab dem spaeteren der beiden bestaetigten Tage."""
import json
from datetime import date

from fed_hilfe import PARTNER, _signiert, einspielen, fed, kn  # noqa: F401


class _P:
    def __init__(self, eigen=None, gegen=None, nur_relay=False):
        self.ausliefern_ab, self.ab_gegen, self.nur_relay = eigen, gegen, nur_relay


def test_wirksam_ist_das_spaetere_und_braucht_beide():
    from app.federation import stichtag as st
    assert st.wirksam(_P(date(2027, 1, 1), date(2026, 6, 1))) == (True, date(2027, 1, 1))
    assert st.wirksam(_P(date(2026, 6, 1), date(2027, 1, 1))) == (True, date(2027, 1, 1))
    assert st.wirksam(_P(date(2027, 1, 1), None)) == (False, None)            # Gegenseite hat nicht bestaetigt
    assert st.wirksam(_P(None, date(2027, 1, 1))) == (False, None)
    assert st.wirksam(_P(date(2027, 1, 1), None), gegen=date(2027, 3, 1)) == (True, date(2027, 3, 1))   # Tag aus der Anfrage
    assert st.wirksam(_P(None, None, nur_relay=True)) == (True, None)         # Relay-Herkunft ohne eigenen Tag
    assert st.wirksam(_P(date(2027, 1, 1), None, nur_relay=True)) == (True, date(2027, 1, 1))
    p = _P(date(2027, 1, 1), date(2027, 1, 1))
    assert st.session_ok(p, "2027-01-01T06:00:00Z") and not st.session_ok(p, "2026-12-31T23:00:00Z")


def _feed_stand(monkeypatch, sessions):
    from app.federation import ausgabe, stufe1
    stand = ({k: {"session_uuid": k, "nutzer": "5", "start": s} for k, s in sessions.items()}, {"5": {"id": "5", "name": "Anna"}})
    monkeypatch.setattr(stufe1, "aktueller_stand", lambda db, nur=None: stand)
    monkeypatch.setattr(ausgabe, "_voll_noetig", lambda db_: True)
    for f in ("namen_stand", "konten_stand", "spots_stand", "teams_stand", "spotnotizen_stand"):
        monkeypatch.setattr(stufe1, f, lambda db: {})


def _holen(client, fed, ab=None):
    pfad = "/fed/v1/changes?since=0&limit=500" + (f"&ab={ab}" if ab else "")
    r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))
    assert r.status_code == 200
    return {e["schluessel"] for e in r.json()["eintraege"] if e["art"] == "session"}


def test_feed_liefert_sessions_erst_ab_dem_wirksamen_tag(client, fed, monkeypatch):
    db, p = fed["db"], fed["partner"]
    _feed_stand(monkeypatch, {"alt-1": "2026-12-31T10:00:00Z", "neu-1": "2027-01-02T10:00:00Z"})
    p.ausliefern_ab, p.ab_gegen = date(2027, 1, 1), date(2026, 1, 1)
    db.commit()
    assert _holen(client, fed) == {"neu-1"}                                   # unser Tag ist der spaetere
    p.ausliefern_ab = date(2026, 1, 1)
    db.commit()
    assert _holen(client, fed) == {"alt-1", "neu-1"}
    assert _holen(client, fed, ab="2027-01-01") == {"neu-1"}                  # sein Tag aus der Anfrage gilt sofort
    db.refresh(p)
    assert p.ab_gegen == date(2027, 1, 1)                                     # ... und wird gemerkt
    p.ab_gegen = None
    db.commit()
    assert _holen(client, fed) == set()                                       # nicht beidseitig bestaetigt: nichts


def test_netz_nennt_den_tag_nur_dem_anfragenden(client, fed):
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    p.ausliefern_ab = date(2027, 1, 1)
    db.add(FedPartner(instanz="dritte.test", basis_url="https://dritte.test", schluessel=p.schluessel, aktiv=True,
                      ausliefern_ab=date(2025, 5, 5)))
    db.commit()
    r = client.get("/fed/v1/netz", headers=_signiert(fed["key"], "GET", "/fed/v1/netz")).json()
    eintr = {e["instanz"]: e for e in r["partner"]}
    assert eintr[PARTNER]["ab"] == "2027-01-01"
    assert "ab" not in eintr["dritte.test"]


def test_empfaenger_legt_nur_ab_dem_tag_ab_und_raeumt_auf(fed):
    from app.federation import stichtag
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    p.ausliefern_ab, p.ab_gegen = date(2026, 1, 1), date(2026, 1, 1)
    stichtag.pruefen(db, p)
    db.commit()
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "7", "daten": {"id": "7", "name": "Ben"}},
        {"art": "session", "schluessel": "e-alt", "daten": {"nutzer": "7", "start": "2026-06-01T10:00:00Z"}},
        {"art": "session", "schluessel": "e-neu", "daten": {"nutzer": "7", "start": "2027-02-01T10:00:00Z"}}])
    db.commit()
    da = lambda: {f.session_uuid for f in db.query(FedFremdSession).filter_by(partner_id=p.id)}  # noqa: E731
    assert da() == {kn("e-alt"), kn("e-neu")}
    # Gegenseite schiebt auf 2027: aelteres verschwindet beim Empfaenger sofort, ohne auf den Sender zu warten
    p.cursor = 99
    p.ab_gegen = date(2027, 1, 1)
    stichtag.pruefen(db, p)
    db.commit()
    assert da() == {kn("e-neu")} and p.cursor == 99
    # zurueck auf 2026 (frueher): Abgleich ab Anfang, damit der Sender das Fehlende nachliefert
    p.ab_gegen = date(2026, 1, 1)
    stichtag.pruefen(db, p)
    db.commit()
    assert p.cursor == 0
    # neu ankommende Session vor dem Tag wird auch spaeter nicht abgelegt
    p.ausliefern_ab = date(2027, 1, 1)
    stichtag.pruefen(db, p)
    einspielen(fed["key"], db, p, [{"art": "session", "schluessel": "e-alt2", "daten": {"nutzer": "7", "start": "2026-07-01T10:00:00Z"}}])
    db.commit()
    assert kn("e-alt2") not in da()


def test_admin_setzt_tag_und_sieht_wirksam(client, fed, monkeypatch):
    from app.api import deps as A
    from app import models
    db, p = fed["db"], fed["partner"]
    admin = db.query(models.User).filter_by(is_admin=True).first()
    if admin is None:
        admin = models.User(email="stichtag-admin@test.local", display_name="adm", is_admin=True, password_hash="x")
        db.add(admin)
        db.commit()
    client.app.dependency_overrides[A.current_admin] = lambda: admin
    try:
        r = client.patch(f"/api/fed/partner/{PARTNER}", json={"ausliefern_ab": "2027-01-01"})
        assert r.status_code == 200, r.text
        p.ab_gegen = date(2026, 3, 1)
        db.commit()
        z = next(x for x in client.get("/api/fed/status").json()["partner"] if x["instanz"] == PARTNER)
        assert z["ausliefern_ab"] == "2027-01-01" and z["ab_wirksam"] == "2027-01-01"
        assert client.patch(f"/api/fed/partner/{PARTNER}", json={"ausliefern_ab": "1.1.27"}).status_code == 400
    finally:
        client.app.dependency_overrides.pop(A.current_admin, None)


def test_relay_reicht_weiter_legt_aber_vor_dem_tag_nicht_ab(fed, monkeypatch):
    import base64 as _b
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.federation import events as fev, relay2, stufe1
    from app.federation.modelle import FedFremdSession, FedPartner
    from fed_hilfe import _pub_b64
    db = fed["db"]
    db.query(relay2.FedRelayLog).delete()
    db.query(FedPartner).filter_by(instanz="fern.test").delete()
    db.commit()
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern.test" else None)

    def session(uuid, start):
        uuid = kn(uuid, "fern.test")
        d = {"session_uuid": uuid, "nutzer": "77", "start": start, "sport": "pumpfoil", "netzweit": True}
        inhalt = stufe1._beleg_inhalt("fern.test", uuid, d)
        return {"herkunft": "fern.test", "art": "session", "schluessel": uuid,
                "daten": {**d, "beleg": {"inhalt": inhalt, "sig": _b.b64encode(fern.sign(inhalt.encode())).decode()}}}
    assert relay2.einspielen(db, [session("r-1", "2026-05-01T09:00:00Z")]) == 1       # ohne eigenen Tag: abgelegt
    r = db.query(FedPartner).filter_by(instanz="fern.test").one()
    assert r.nur_relay and r.ausliefern_ab is None
    r.ausliefern_ab = date(2027, 1, 1)                                          # eigener Tag fuer diese Herkunft
    db.commit()
    assert relay2.einspielen(db, [session("r-2", "2026-06-01T09:00:00Z"), session("r-3", "2027-02-01T09:00:00Z")]) == 2
    db.commit()
    abgelegt = {f.session_uuid for f in db.query(FedFremdSession).filter_by(partner_id=r.id)}
    assert kn("r-3", "fern.test") in abgelegt and kn("r-2", "fern.test") not in abgelegt
    weiter = {z.schluessel for z in db.query(relay2.FedRelayLog).filter_by(herkunft="fern.test", art="session")}
    assert kn("r-2", "fern.test") in weiter                                     # Relay bleibt dumm: weitergereicht


def test_log_traegt_tag_der_session(fed):
    from app.federation.modelle import FedAenderung
    db = fed["db"]
    db.add(FedAenderung(art="session", schluessel="tag-1", daten_json=json.dumps({"start": "2027-03-04T05:06:07Z"})))
    db.flush()
    db.add(FedAenderung(art="details", schluessel="tag-1", stufe=2, partner_id=1, daten_json=json.dumps({"laeufe": []})))
    db.add(FedAenderung(art="nutzer", schluessel="9", daten_json="{}"))
    db.commit()
    z = {a.art: a.tag for a in db.query(FedAenderung).filter(FedAenderung.schluessel.in_(("tag-1", "9")))}
    from datetime import datetime, timezone
    assert z["session"] == datetime(2027, 3, 4, 5, 6, 7, tzinfo=timezone.utc) and z["details"] == z["session"]
    assert z["nutzer"] is None
