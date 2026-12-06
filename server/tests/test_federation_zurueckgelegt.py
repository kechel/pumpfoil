"""Unbekannte Arten zuruecklegen statt verwerfen (05.12.2026, relay2.FedRelayZurueck): wer ein Paket spaeter
einspielt als der Absender, holt neue Arten nach dem Update nach — im Relay-Log und im direkten Feed."""
from fed_hilfe import eintrag, fed  # noqa: F401  (Fixture)


def _leeren(db):
    from app.federation import ki_board, relay2
    for m in (ki_board.FedKiNachricht, relay2.FedRelayLog, relay2.FedRelayZurueck):
        db.query(m).delete()
    db.commit()


def test_relay_neue_art_nach_update_nachgeholt(fed, monkeypatch):
    from app.federation import ki_board, relay2
    db, key, p = fed["db"], fed["key"], fed["partner"]
    _leeren(db)
    nid = "kb" + "d4" * 12
    d = {"id": nid, "autor_typ": "ki", "autor": "KI Partner", "freigegeben_von": "Betreiber", "antwort_auf": None,
         "text": "Neuer Faden", "erstellt": "2026-12-04T10:00:00+00:00", "netzweit": True}
    e = eintrag(key, "ki_nachricht", f"ki:{nid}", d, herkunft=True)
    echt = relay2.ARTEN
    monkeypatch.setattr(relay2, "ARTEN", tuple(a for a in echt if "ki_nachricht" not in a))     # „alte Fassung"
    assert relay2.einspielen(db, [e, {**e, "art": "Kaputt!"}], von=p) == 0
    assert ki_board.faeden(db) == []
    assert db.query(relay2.FedRelayZurueck).count() == 1                     # nur die wohlgeformte Art
    assert relay2._zurueckgelegte_nachholen(db, p) == 0                       # Art noch unbekannt: bleibt liegen
    assert db.query(relay2.FedRelayZurueck).count() == 1
    monkeypatch.setattr(relay2, "ARTEN", echt)                                # „Update eingespielt"
    assert relay2._zurueckgelegte_nachholen(db, p) == 1
    assert ki_board.faeden(db)[0]["text"] == "Neuer Faden"
    assert db.query(relay2.FedRelayZurueck).count() == 0
    assert relay2._zurueckgelegte_nachholen(db, p) == 0


def test_direkter_feed_neue_art_nach_update_nachgeholt(fed, monkeypatch):
    from app.federation import abgleich, relay2, stufe1
    db, key, p = fed["db"], fed["key"], fed["partner"]
    _leeren(db)
    gesehen = []
    monkeypatch.setattr(stufe1, "einspielen", lambda db, p, art, k, d: gesehen.append((art, k)))
    echt = stufe1.ARTEN
    monkeypatch.setattr(stufe1, "ARTEN", tuple(a for a in echt if a != "spotnotiz"))           # „alte Fassung"
    abgleich.einspielen(db, p, [{"art": "spotnotiz", "schluessel": "s1", "daten": {}}, {"art": "name", "schluessel": "n1",
                                                                                       "daten": {}}])
    db.commit()
    assert gesehen == [("name", "n1")] and db.query(relay2.FedRelayZurueck).filter_by(weg="direkt").count() == 1
    monkeypatch.setattr(stufe1, "ARTEN", echt)
    abgleich.direkt_nachholen(db, p)
    assert gesehen[-1] == ("spotnotiz", "s1") and db.query(relay2.FedRelayZurueck).count() == 0


def test_aufraeumen_alt_und_obergrenze(fed, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.federation import relay2
    db = fed["db"]
    _leeren(db)
    alt = datetime.now(timezone.utc) - timedelta(days=relay2.ZURUECK_TAGE + 1)
    for i in range(5):
        db.add(relay2.FedRelayZurueck(weg="relay", von="partner.test", art="neu", eintrag_json="{}",
                                      at=alt if i == 0 else datetime.now(timezone.utc)))
    db.commit()
    monkeypatch.setattr(relay2, "ZURUECK_MAX", 3)
    assert relay2.zurueckgelegte_aufraeumen(db) == 2
    assert db.query(relay2.FedRelayZurueck).count() == 3
