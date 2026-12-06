"""Stufe 2 netzweit (20.11.2026): Details nur ueber Stufe-2-Verbindungen, signiert von der Heimat, ohne Puls."""
import datetime as _dt_ab
_AB2000 = _dt_ab.date(2000, 1, 1)   # Stichtag (stichtag.py): Test-Partner beidseitig bestaetigt, ohne Grenze
import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import PARTNER, _kn, _konto, _pub_b64, _sichtbare_session, eintrag, fed, kn  # noqa: F401


def _sig(key, inhalt):
    return {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}


def _beleg(key, heimat, art, k, d):
    from app.federation import kanon, reihenfolge
    return _sig(key, kanon.text({**d, "heimat": heimat, "art": art, "schluessel": k, "signiert": reihenfolge.jetzt()}))


def _alle(db, an):
    """Ganzes Relay-Log seitenweise (01.12.2026): der Abgleich gibt auch Fahrer frueherer Tests aus — mit nur den ersten
    100 Eintraegen fehlte der eigene je nach Reihenfolge der Tests."""
    from app.federation import relay2
    aus, ab = [], 0
    while True:
        r = relay2.ausgabe(db, ab, 1000, an)
        aus += r["eintraege"]
        if not r.get("mehr"):
            return aus
        ab = r["bis"]


@pytest.fixture
def netz(fed, monkeypatch):
    """Zusatz: weitergereichte Heimat fern.test (eigener Schluessel), Partner andere.test nur Stufe 1."""
    from app.federation import events as fev, relay2
    from app.federation.modelle import FedPartner
    db = fed["db"]
    db.query(relay2.FedRelayLog).delete()
    for i in ("fern.test", "andere.test"):
        db.query(FedPartner).filter_by(instanz=i).delete()
    fed["partner"].stufe_max = 2
    s1 = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="andere.test", basis_url="https://andere.test", schluessel=_pub_b64(Ed25519PrivateKey.generate()),
                    stufe_max=1)
    db.add(s1)
    db.commit()
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern.test" else None)
    return {**fed, "fern": fern, "s1": s1}


def _fern_session(netz, uuid):
    from app.federation import relay2, stufe1
    uuid = kn(uuid, "fern.test")
    d = {"session_uuid": uuid, "nutzer": "77", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil", "netzweit": True}
    e = {"herkunft": "fern.test", "art": "session", "schluessel": uuid,
         "daten": {**d, "beleg": _sig(netz["fern"], stufe1._beleg_inhalt("fern.test", uuid, d))}}
    assert relay2.einspielen(netz["db"], [e], von=netz["partner"]) == 1


def _fern_details(netz, uuid, key=None, art="details", inhalt=None):
    uuid = kn(uuid, "fern.test")
    d = inhalt if inhalt is not None else ({"session_uuid": uuid, "laeufe": [{"dauer_s": 30}], "dauer_s": 600,
                                            "lauf_tempo": [{"p": [[8.4, 49.0, 4.0], [8.4001, 49.0, 5.0]], "hr": [150, 151]}]}
                                           if art == "details" else {"at": "2026-11-20T08:00:00+00:00"})
    return {"herkunft": "fern.test", "art": art, "schluessel": uuid,
            "daten": {"netzweit": True, "beleg": _beleg(key or netz["fern"], "fern.test", art, uuid, d)}}


def test_relay_details_nur_von_stufe2_partner_und_mit_beleg(netz):
    from app.federation import relay2
    from app.federation.modelle import FedFremdSession
    db = netz["db"]
    _fern_session(netz, "dn-1")
    # ueber einen Stufe-1-Partner: verworfen
    assert relay2.einspielen(db, [_fern_details(netz, "dn-1")], von=netz["s1"]) == 0
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("dn-1", "fern.test")).one().details_json is None
    # gefaelschter Beleg (Schluessel des Weiterreichers): verworfen
    assert relay2.einspielen(db, [_fern_details(netz, "dn-1", key=netz["key"])], von=netz["partner"]) == 0
    # echt, ueber Stufe-2-Partner: gespeichert; Puls bleibt (seit 01.12.2026 federationsweit, wenn die Heimat ihn schickt)
    assert relay2.einspielen(db, [_fern_details(netz, "dn-1")], von=netz["partner"]) == 1
    det = json.loads(db.query(FedFremdSession).filter_by(session_uuid=kn("dn-1", "fern.test")).one().details_json)
    assert det["dauer_s"] == 600 and det["lauf_tempo"][0]["hr"] == [150, 151] and "heimat" not in det
    # Details ohne Session (Stufe 1) gibt es nicht
    assert relay2.einspielen(db, [_fern_details(netz, "dn-ohne")], von=netz["partner"]) == 0
    # Weitergeben: an Stufe-2-Partner ja, an Stufe-1-Partner nie
    arten_s2 = {e["art"] for e in _alle(db, PARTNER.replace("partner", "x"))}
    assert "details" not in arten_s2                                      # unbekannter Knoten = kein Stufe-2-Partner
    db.query(type(netz["s1"])).filter_by(id=netz["s1"].id).update({"stufe_max": 2})
    db.commit()
    assert "details" in {e["art"] for e in _alle(db, "andere.test")}
    db.query(type(netz["s1"])).filter_by(id=netz["s1"].id).update({"stufe_max": 1})
    db.commit()
    assert "details" not in {e["art"] for e in _alle(db, "andere.test")}
    # Rueckruf: signierte Loeschmarke entfernt die Details und wird weitergereicht; alter Beleg danach ohne Wirkung
    alt = _fern_details(netz, "dn-1")
    assert relay2.einspielen(db, [_fern_details(netz, "dn-1", art="loeschung_details")], von=netz["partner"]) == 1
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("dn-1", "fern.test")).one().details_json is None
    assert relay2.einspielen(db, [alt], von=netz["partner"]) == 0
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("dn-1", "fern.test")).one().details_json is None


def test_heimat_gibt_an_alle_s2_partner_und_signiert(client, netz):
    from app.federation import details_netz, relay2, stufe1, stufe2
    from app.federation.ausgabe import _hash
    from app.federation.modelle import FedAenderung
    from app import models
    db = netz["db"]
    uid, h = _konto(client, "dn-heimat@b.de", "DnHeimat")
    _sichtbare_session(db, uid, "dn-h-1")
    r = client.put("/api/fed/details-netzweit", json={"an": True}, headers=h)
    assert r.status_code == 200 and r.json() == {"details_netzweit": True, "fed_global": True}
    db.expire_all()
    assert details_netz.zustimmung(db.get(models.User, uid))
    # der PUT hat die Ausgabe schon angestossen (ausgabe.aktualisieren)
    a = db.query(FedAenderung).filter_by(art="details", schluessel=_kn(db, "dn-h-1")).all()
    assert [x.partner_id for x in a] == [netz["partner"].id]           # S2-Partner ja, Stufe-1-Partner nein
    d = json.loads(a[0].daten_json)
    assert d["netzweit"] is True and d["netzweit_beleg"]["inhalt"]
    # Nur die eigene Session zaehlen: der neue Fixture-Schluessel loest einen Vollabgleich aus, und der gibt auch Details
    # von Fahrern frueherer Tests mit Stufe 2 netzweit aus (im vollen Lauf ein zweiter Eintrag).
    eigen = [e for e in _alle(db, PARTNER) if e["art"] == "details" and e["schluessel"] == _kn(db, "dn-h-1")]
    assert len(eigen) == 1
    assert _alle(db, "andere.test") == [e for e in _alle(db, "andere.test") if e["art"] != "details"]
    # Widerruf von „netzweit" nimmt Details netzweit mit; Ausgabe: signierte Loeschmarke im Relay-Log + an den Partner
    assert client.put("/api/fed/global", json={"fed_global": False}, headers=h).status_code == 200
    db.expire_all()
    assert not details_netz.zustimmung(db.get(models.User, uid))
    assert any(e["art"] == "loeschung_details" for e in _alle(db, PARTNER))
    lo = db.query(FedAenderung).filter_by(art="loeschung_details", schluessel=_kn(db, "dn-h-1")).one()
    assert json.loads(lo.daten_json)["netzweit_beleg"]["inhalt"]


def test_direkter_partner_reicht_weiter(netz):
    """Details eines direkten S2-Partners mit netzweit_beleg landen in UNSEREM Relay-Log; von einem S1-Partner nicht."""
    from app.federation import relay2, stufe1, stufe2
    db, p = netz["db"], netz["partner"]
    d = {"session_uuid": kn("dn-d-1"), "nutzer": "8", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil", "netzweit": True}
    stufe1.einspielen(db, p, "session", kn("dn-d-1"), {**d, "beleg": _sig(netz["key"], stufe1._beleg_inhalt(PARTNER, kn("dn-d-1"), d))})
    db.commit()
    det = {"session_uuid": kn("dn-d-1"), "laeufe": [], "dauer_s": 100}
    nb = _beleg(netz["key"], PARTNER, "details", kn("dn-d-1"), det)
    stufe2.einspielen(db, p, "details", kn("dn-d-1"), {**det, "netzweit": True, "netzweit_beleg": nb})
    db.commit()
    aus = [e for e in _alle(db, "weiter.test")]
    # weiter.test ist kein S2-Partner -> sieht nichts; als S2-Partner gefragt (andere.test hochgestuft) -> sieht es
    assert not any(e["art"] == "details" for e in aus)
    db.query(type(netz["s1"])).filter_by(id=netz["s1"].id).update({"stufe_max": 2})
    db.commit()
    s2 = [e for e in _alle(db, "andere.test") if e["art"] == "details"]
    assert [(e["herkunft"], e["schluessel"]) for e in s2] == [(PARTNER, kn("dn-d-1"))]
    # gespeichert ohne den Transport-Beleg
    from app.federation.modelle import FedFremdSession
    assert "netzweit_beleg" not in json.loads(db.query(FedFremdSession).filter_by(session_uuid=kn("dn-d-1")).one().details_json)


def test_register_textfassung_passt():
    import pathlib, re
    from app.federation.register import FASSUNGEN
    ts = (pathlib.Path(__file__).resolve().parents[2] / "web/src/federation/transparenz.tsx").read_text()
    assert re.search(r'details_netzweit: "' + re.escape(FASSUNGEN["details_netzweit"]) + '"', ts)


def test_details_vor_der_session_warten(netz):
    """Lauf 16/17: beim Abgleich ab Anfang (verdichtetes Log) kommen Details vor ihrer Session — sie warten und gelten,
    sobald die Session da ist; direkt wie weitergereicht."""
    from app.federation import relay2, stufe1, stufe2
    from app.federation.modelle import FedFremdSession
    db, p = netz["db"], netz["partner"]
    # direkt
    stufe2.einspielen(db, p, "details", kn("dn-w-1"), {"session_uuid": kn("dn-w-1"), "laeufe": [], "dauer_s": 42})
    db.commit()
    assert db.query(stufe2.FedDetailsWartend).filter_by(session_uuid=kn("dn-w-1")).count() == 1
    d = {"session_uuid": kn("dn-w-1"), "nutzer": "8", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil"}
    stufe1.einspielen(db, p, "session", kn("dn-w-1"), {**d, "beleg": _sig(netz["key"], stufe1._beleg_inhalt(PARTNER, kn("dn-w-1"), d))})
    db.commit()
    assert json.loads(db.query(FedFremdSession).filter_by(session_uuid=kn("dn-w-1")).one().details_json)["dauer_s"] == 42
    assert db.query(stufe2.FedDetailsWartend).filter_by(session_uuid=kn("dn-w-1")).count() == 0
    # weitergereicht: Details zuerst, dann die Session -> angewandt UND weitergereicht
    assert relay2.einspielen(db, [_fern_details(netz, "dn-w-2")], von=p) == 0
    _fern_session(netz, "dn-w-2")
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("dn-w-2", "fern.test")).one().details_json
    db.query(type(netz["s1"])).filter_by(id=netz["s1"].id).update({"stufe_max": 2})
    db.commit()
    assert ("fern.test", kn("dn-w-2", "fern.test"), "details") in {(e["herkunft"], e["schluessel"], e["art"])
                                                   for e in _alle(db, "andere.test")}
    # Loeschmarke vor der Session raeumt das Wartende weg
    stufe2.einspielen(db, p, "details", kn("dn-w-3"), {"session_uuid": kn("dn-w-3"), "laeufe": []})
    stufe2.einspielen(db, p, "loeschung_details", kn("dn-w-3"), None)
    db.commit()
    assert db.query(stufe2.FedDetailsWartend).filter_by(session_uuid=kn(kn("dn-w-3"))).count() == 0


def test_a15_partner_s2_wirksame_stufe(netz):
    """Review A15 (01.12.2026): Stufe-2-Wege (Details, Event-Daten, Beitritte, S2-Signal) nur, wenn die WIRKSAME Stufe 2
    ist — gibt der Partner uns nur 1 (stufe_gegen), weder ausgeben noch annehmen. Ohne stufe_gegen (alter Partner) gilt
    unsere stufe_max wie bisher."""
    from app.federation import relay2
    from app.federation.details_netz import partner_s2
    db, p = netz["db"], netz["partner"]
    _fern_session(netz, "a15-1")
    assert partner_s2(p) and p.stufe_gegen is None                # alter Partner: wie bisher
    p.stufe_gegen = 1
    db.commit()
    assert not partner_s2(p)
    assert relay2.einspielen(db, [_fern_details(netz, "a15-1")], von=p) == 0              # nicht annehmen
    assert not [e for e in _alle(db, PARTNER) if e["art"] in relay2.NUR_S2]                # nicht ausgeben
    p.stufe_gegen = 2
    db.commit()
    assert partner_s2(p)
    assert relay2.einspielen(db, [_fern_details(netz, "a15-1")], von=p) == 1
    assert [e for e in _alle(db, PARTNER) if e["art"] == "details"]
    p.stufe_gegen = None
    db.commit()


def test_a19_knoten_mit_puls_aus_reicht_puls_belege_nicht_weiter(netz):
    """Review A19 (01.12.2026): ein Knoten mit Puls aus legt Detail-Belege MIT Puls nicht ins Relay-Log (weder aus dem
    Relay noch vom direkten Partner), haelt sie wartend nicht roh, sondern nur geprueft ohne Puls; Belege ohne Puls
    laufen wie bisher. Schaltet er Puls aus, nimmt puls_entfernen schon weitergereichte Puls-Belege aus dem Log."""
    from app.federation import netzprivat, relay2, stufe1, stufe2
    from app.federation.auftritt import InstEinstellung
    from app.federation.modelle import FedFremdSession
    db, p = netz["db"], netz["partner"]
    netz["s1"].stufe_max = 2                                  # andere.test als Stufe-2-Abnehmer unseres Relay-Logs
    db.commit()

    def im_log(uuid, herkunft="fern.test"):
        return any(e["art"] == "details" and e["herkunft"] == herkunft and e["schluessel"] == kn(uuid, herkunft)
                   for e in _alle(db, "andere.test"))

    def det(uuid):
        return json.loads(db.query(FedFremdSession).filter_by(session_uuid=kn(uuid, "fern.test")).one().details_json)
    vorher = db.get(InstEinstellung, netzprivat.SCHLUESSEL)
    vorher = vorher.wert_json if vorher is not None else None
    netzprivat.knoten_setzen(db, 0, {"puls": True})
    db.commit()
    try:
        # Puls an: Beleg mit Puls geht weiter (wie bisher); dann aus -> puls_entfernen nimmt ihn aus dem Log
        _fern_session(netz, "a19-0")
        assert relay2.einspielen(db, [_fern_details(netz, "a19-0")], von=p) == 1 and im_log("a19-0")
        netzprivat.knoten_setzen(db, 0, {"puls": False})
        stufe2.puls_entfernen(db)
        db.commit()
        assert not im_log("a19-0") and "hr" not in det("a19-0")["lauf_tempo"][0]
        # Puls aus: Beleg mit Puls angewandt (ohne Puls), nicht weitergereicht
        _fern_session(netz, "a19-1")
        assert relay2.einspielen(db, [_fern_details(netz, "a19-1")], von=p) == 1
        assert "hr" not in det("a19-1")["lauf_tempo"][0] and det("a19-1")["dauer_s"] == 600 and not im_log("a19-1")
        # Beleg ohne Puls: weitergereicht wie bisher
        _fern_session(netz, "a19-2")
        ohne = {"session_uuid": kn("a19-2", "fern.test"), "laeufe": [], "dauer_s": 300}
        assert relay2.einspielen(db, [_fern_details(netz, "a19-2", inhalt=ohne)], von=p) == 1 and im_log("a19-2")
        # wartend (Details vor der Session): nicht roh, sondern geprueft ohne Puls; danach angewandt, nicht weiter
        assert relay2.einspielen(db, [_fern_details(netz, "a19-3")], von=p) == 0
        w = db.query(stufe2.FedDetailsWartend).filter_by(session_uuid=kn("a19-3", "fern.test")).one()
        assert '"hr"' not in w.daten_json and '"beleg"' not in w.daten_json and "vorgeprueft" in w.daten_json
        _fern_session(netz, "a19-3")
        db.commit()
        assert det("a19-3")["dauer_s"] == 600 and "hr" not in det("a19-3")["lauf_tempo"][0] and not im_log("a19-3")
        # direkter Partner: netzweit_beleg mit Puls nicht ins Relay-Log; ohne Puls ja
        for uuid, mit in (("a19-d1", True), ("a19-d2", False)):
            d = {"session_uuid": kn(uuid), "nutzer": "8", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil",
                 "netzweit": True}
            stufe1.einspielen(db, p, "session", kn(uuid), {**d, "beleg": _sig(netz["key"], stufe1._beleg_inhalt(PARTNER, kn(uuid), d))})
            dd = {"session_uuid": kn(uuid), "laeufe": [], "dauer_s": 100,
                  "lauf_tempo": [{"p": [[8.4, 49.0, 4.0]], **({"hr": [140]} if mit else {})}]}
            stufe2.einspielen(db, p, "details", kn(uuid), {**dd, "netzweit": True,
                                                           "netzweit_beleg": _beleg(netz["key"], PARTNER, "details", kn(uuid), dd)})
            db.commit()
        assert not im_log("a19-d1", PARTNER) and im_log("a19-d2", PARTNER)
        # direkt wartend: ohne Puls aufgehoben
        stufe2.einspielen(db, p, "details", kn("a19-d3"), {"session_uuid": kn("a19-d3"), "laeufe": [],
                                                           "lauf_tempo": [{"p": [[8.4, 49.0, 4.0]], "hr": [140]}]})
        db.commit()
        assert '"hr"' not in db.query(stufe2.FedDetailsWartend).filter_by(session_uuid=kn("a19-d3")).one().daten_json
    finally:
        if vorher is None:
            db.query(InstEinstellung).filter_by(schluessel=netzprivat.SCHLUESSEL).delete()
        else:
            db.get(InstEinstellung, netzprivat.SCHLUESSEL).wert_json = vorher
        db.commit()
        netzprivat._CACHE.update(t=0.0, wert=None)
