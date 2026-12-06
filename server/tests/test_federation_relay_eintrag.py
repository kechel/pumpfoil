"""Relay-Herkunft in der Admin-Liste (02.12.2026, Jan: „warum werden auf node 1 unter partners der node 5 angezeigt?").
Automatisch angelegte Relay-Eintraege (nur_relay) sind keine Partner: blockieren muss wirken, „Als Partner eintragen“
macht daraus einen echten Partner."""
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _konto, _pub_b64, fed  # noqa: F401  (Fixture)


def test_relay_herkunft_blockieren_und_eintragen(client, fed, monkeypatch):  # noqa: F811
    from app import models
    from app.federation import relay2
    from app.federation.modelle import FedPartner
    db = fed["db"]
    uid, h = _konto(client, "relayadmin@example.org", "Relayadmin")
    db.get(models.User, uid).is_admin = True
    k = Ed25519PrivateKey.generate()
    p = FedPartner(instanz="fern.test", basis_url="https://fern.test", schluessel=_pub_b64(k), aktiv=True, nur_relay=True,
                   stufe_max=1, interaktionen=False, ausliefern_ab=None)
    db.add(p)
    db.commit()
    assert relay2._relay_herkunft(db, "fern.test").id == p.id
    st = client.get("/api/fed/status", headers=h).json()
    assert next(x for x in st["partner"] if x["instanz"] == "fern.test")["nur_relay"] is True

    # blockieren: Relay von dort wird verworfen
    assert client.patch("/api/fed/partner/fern.test", headers=h, json={"aktiv": False}).status_code == 200
    db.expire_all()
    assert relay2._relay_herkunft(db, "fern.test") is None
    # blockiert -> nicht als Partner eintragbar
    class _R:
        def json(self):
            return {"instanz": "fern.test", "basis_url": "https://fern.test", "schluessel": _pub_b64(k)}
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, timeout=10: _R())
    assert client.post("/api/fed/partner", headers=h, json={"basis_url": "https://fern.test", "bestaetigt": True}).status_code == 409
    assert client.patch("/api/fed/partner/fern.test", headers=h, json={"aktiv": True}).status_code == 200

    # „Als Partner eintragen“: nur_relay weg, Stichtag gesetzt, Relay-Weg nicht mehr zustaendig
    assert client.post("/api/fed/partner", headers=h, json={"basis_url": "https://fern.test", "bestaetigt": True}).json()["gespeichert"]
    db.expire_all()
    p = db.query(FedPartner).filter_by(instanz="fern.test").one()
    assert (p.nur_relay, p.aktiv, p.cursor) == (False, True, 0) and p.ausliefern_ab is not None
    assert relay2._relay_herkunft(db, "fern.test") is None


def test_sozial_bei_relay_herkunft_nicht_anfragen(client, fed, monkeypatch):  # noqa: F811
    """02.12.2026: Likes/Kommentare einer Session, die ueber Relay kam, nicht bei deren Heimat anfragen (die antwortet nur
    mit einer signierten Absage, die als [object Object] auf der Seite stand) — klarer Text statt Anfrage."""
    from app.federation import signatur
    from app.federation.modelle import FedFremdSession, FedPartner
    db = fed["db"]
    r = FedPartner(instanz="relay-sozial.example.org", basis_url="https://relay-sozial.example.org",
                   schluessel=_pub_b64(Ed25519PrivateKey.generate()), aktiv=True, stufe_max=2, nur_relay=True)
    db.add(r)
    db.flush()
    db.add(FedFremdSession(partner_id=r.id, session_uuid="rs-1", remote_user_id="3", sport="pumpfoil", daten_json="{}"))
    db.commit()
    _, h = _konto(client, "rs-leser@example.org", "RsLeser")
    gerufen = []
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: gerufen.append(a) or None)
    # seit 02.12.2026 synchronisiert (sozial_netz.py): Zahl + eigener Like aus den lokalen Daten, auch bei Relay-Sessions
    x = client.get("/api/fed/session/rs-1/sozial", headers=h)
    assert x.status_code == 200 and x.json() == {"like_count": 0, "liked": False, "my_inappropriate": False}
    assert gerufen == []


def test_changes_und_relay_seite_nach_groesse_gedeckelt(fed, monkeypatch):  # noqa: F811
    """02.12.2026: 500 grosse Stufe-2-Eintraege ergaben > 16 MB je Seite — der Empfaenger verwarf sie jede Minute.
    Jetzt endet eine Seite, sobald MAX_SEITE_BYTES erreicht ist (mindestens ein Eintrag), `mehr` bleibt gesetzt."""
    import json as _json
    from datetime import datetime, timezone
    from app.federation import ausgabe, relay2
    from app.federation.modelle import FedAenderung
    from app.federation.relay2 import FedRelayLog
    db = fed["db"]
    monkeypatch.setattr(ausgabe, "MAX_SEITE_BYTES", 2500)
    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).limit(1).scalar() or 0
    rseit = db.query(FedRelayLog.id).order_by(FedRelayLog.id.desc()).limit(1).scalar() or 0
    gross = _json.dumps({"x": "y" * 1000})
    for i in range(5):
        db.add(FedAenderung(art="session", schluessel=f"gross-{i}", stufe=1, daten_json=gross))
        db.add(FedRelayLog(herkunft="weit.example.org", art="session", schluessel=f"rgross-{i}", daten_json=gross,
                           at=datetime.now(timezone.utc)))
    db.commit()
    d = ausgabe.feed(db, seit, 500)
    assert len(d["eintraege"]) == 2 and d["mehr"] is True
    d2 = ausgabe.feed(db, d["bis"], 500)
    assert [e["schluessel"] for e in d2["eintraege"]][:1] == ["gross-2"]
    r = relay2.ausgabe(db, rseit, 500, "anderer.example.org")
    assert 1 <= len(r["eintraege"]) <= 2 and r["mehr"] is True
