"""Melden netzweit, pseudonym (sozial_netz meldung_in, 02.12.2026, Jan: „melden auch ueber das netzwerk nicht direkt").

„Sieht nicht nach Pumpfoil aus" (Jan 02.12.2026: „der fahrer selber kann dann entscheiden und solange bleibt das ueberall
unsichtbar … abstellen kann man das nicht, auch nicht in lvl1"), „unangemessen" und Kommentar-Melden reisen wie Likes und
Kommentare ueber Abgleich + Relay zur Heimat der Session — nie mit Name oder Konto-ID des Melders, auch ohne Ja."""
import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import _konto, _pub_b64, _sichtbare_session, einspielen, eintrag, fed, kn  # noqa: F401  (Fixture)


def _ja(db, uid, an=True):
    from app import models
    u = db.get(models.User, uid)
    s = json.loads(u.settings_json or "{}")
    s["fed_global"] = an
    u.settings_json = json.dumps(s)
    db.commit()
    return u


def test_melder_seite_speichert_pseudonym_auch_ohne_ja(client, fed, monkeypatch):  # noqa: F811
    """Eigener Fahrer ohne Ja meldet eine Partner-Session: nichts live verschickt, im Stand nur das Pseudonym; der
    Partner-Schalter „Likes & Kommentare" sperrt Melden nicht; Melde-Sperre schon."""
    from app import models
    from app.federation import ausgabe, signatur, sozial, sozial_netz
    from app.federation.modelle import FedAenderung, FedFremdSession
    db, p = fed["db"], fed["partner"]
    u = kn("np-fremd")
    p.interaktionen = False
    db.add(FedFremdSession(partner_id=p.id, session_uuid=u, remote_user_id="9", sport="pumpfoil", daten_json="{}"))
    db.commit()
    uid, h = _konto(client, "np-melder@example.org", "NpMelder")
    _ja(db, uid, False)
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: (_ for _ in ()).throw(AssertionError("live")))
    assert client.post(f"/api/fed/session/{u}/nicht-pumpfoil", headers=h, json={"note": "Motorboot"}).status_code == 200
    assert client.post(f"/api/fed/session/{u}/vote?art=inappropriate", headers=h).json()["my_inappropriate"] is True
    pseudo = sozial._melder(db.get(models.User, uid))["id"]
    st = sozial_netz.meldung_in_stand(db)
    assert st[f"{u}:np:{pseudo}"] == {"session": u, "art": "nicht_pumpfoil", "note": "Motorboot"}
    assert f"{u}:un:{pseudo}" not in st                # „Melden" = dieselbe Meldung (24.12.2026)
    db.add(sozial_netz.FedMeldung(user_id=uid, session_uuid=u, art="un"))      # Altbestand von davor
    db.commit()
    ausgabe.aktualisieren(db)
    e = db.query(FedAenderung).filter_by(art="meldung_in", schluessel=f"{u}:np:{pseudo}").one()
    assert "NpMelder" not in e.daten_json and json.loads(e.daten_json)["beleg"]
    # Zuruecknehmen „unangemessen" -> Loeschmarke
    assert client.post(f"/api/fed/session/{u}/vote?art=inappropriate", headers=h).status_code == 200
    assert db.query(sozial_netz.FedMeldung).filter_by(user_id=uid, session_uuid=u, art="un").count() == 0
    ausgabe.aktualisieren(db)
    assert db.query(FedAenderung).filter_by(art="loeschung_meldung_in", schluessel=f"{u}:un:{pseudo}").count() == 1
    # Melde-Sperre: 403, und vorhandene Meldungen fallen aus dem Stand
    m = db.get(models.User, uid)
    m.flag_blocked = True
    db.commit()
    assert client.post(f"/api/fed/session/{u}/nicht-pumpfoil", headers=h, json={}).status_code == 403
    assert not [k for k in sozial_netz.meldung_in_stand(db) if k.startswith(u + ":")]


def test_heimat_wendet_meldung_ueber_relay_an_und_nimmt_zurueck(client, fed):  # noqa: F811
    """Wir sind Heimat: meldung_in einer Relay-Herkunft (Melder auf einem Knoten, der nicht unser Partner ist) wirkt wie
    eine lokale Meldung — „nicht Pumpfoil" und „unangemessen" (seit 24.12.2026 dasselbe) setzen needs_classification, Kommentar-Meldung
    zaehlt; der Melder ist ein verborgenes Konto ohne Namen; Loeschmarken nehmen Meldungen zurueck."""
    from app import models
    from app.federation import kennung, relay2
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    rk = Ed25519PrivateKey.generate()
    db.add(FedPartner(instanz="melder-fern.test", basis_url="https://melder-fern.test", schluessel=_pub_b64(rk),
                      aktiv=True, nur_relay=True, stufe_max=1, interaktionen=False))
    db.commit()
    uid, _ = _konto(client, "np-heim@example.org", "NpHeim")
    _ja(db, uid)
    s = _sichtbare_session(db, uid, "np-heim-1")
    sid = s.id
    nk = kennung.netz(sid)
    k_uid, _ = _konto(client, "np-kommentator@example.org", "NpKommentator")
    km = models.ChatMessage(scope=f"session:{sid}", user_id=k_uid, text="Kommentar")
    db.add(km)
    db.commit()
    kid = km.id
    pseudo = "m-0123456789abcdef01234567"

    def rein(art, k, d):
        e = eintrag(rk, art, k, d, heimat="melder-fern.test", herkunft=True)
        e["daten"]["netzweit"] = True
        assert relay2.einspielen(db, [e], von=p) == 1
        db.commit()
    rein("meldung_in", f"{nk}:un:{pseudo}", {"session": nk, "art": "unangemessen"})
    rein("meldung_in", f"{nk}:k{kid}:{pseudo}", {"session": nk, "art": "kommentar", "kommentar": f"{nk}:{kid}"})
    rein("meldung_in", f"{nk}:np:{pseudo}", {"session": nk, "art": "nicht_pumpfoil", "note": "kein Foil"})
    db.expire_all()
    s = db.get(models.Session, sid)
    assert s.needs_classification is True and not s.flagged
    flag = db.query(models.SessionFlag).filter_by(session_id=sid).one()
    melder = db.get(models.User, flag.user_id)
    assert melder.hidden is True and not melder.display_name and flag.note == "kein Foil"
    assert db.get(models.ChatMessage, kid).report_count == 1
    # zuruecknehmen
    rein("loeschung_meldung_in", f"{nk}:un:{pseudo}", None)
    assert db.query(models.SessionFlag).filter_by(session_id=sid).count() == 1      # „np" desselben Melders steht noch
    rein("loeschung_meldung_in", f"{nk}:k{kid}:{pseudo}", None)
    rein("loeschung_meldung_in", f"{nk}:np:{pseudo}", None)
    db.expire_all()
    assert db.get(models.Session, sid).flagged is False
    assert db.get(models.ChatMessage, kid).report_count == 0
    assert db.query(models.SessionFlag).filter_by(session_id=sid).count() == 0


def test_kommentar_melden_an_spiegel_reist_als_meldung(client, fed):  # noqa: F811
    """Eigener Fahrer meldet einen gespiegelten Kommentar an einer Partner-Session: im Stand steht die Kennung des
    Kommentars bei der Heimat, nie die lokale Nachrichten-ID oder der Name des Melders."""
    from app import models
    from app.federation import sozial, sozial_netz
    from app.federation.modelle import FedFremdSession
    db, p, key = fed["db"], fed["partner"], fed["key"]
    u = kn("np-spiegel")
    db.add(FedFremdSession(partner_id=p.id, session_uuid=u, remote_user_id="4", sport="pumpfoil", daten_json="{}"))
    db.commit()
    einspielen(key, db, p, [{"art": "kommentar", "schluessel": f"{u}:31",
                             "daten": {"session": u, "autor": {"heimat": p.instanz, "id": "8", "name": "NpAutor"},
                                       "text": "doof", "zeit": "2026-12-02T10:00:00+00:00"}}])
    db.commit()
    m = db.query(models.ChatMessage).filter_by(scope=f"fed:{u}").one()
    uid, h = _konto(client, "np-km@example.org", "NpKm")
    _ja(db, uid)
    r = client.post(f"/api/chat/{m.id}/report", headers=h)
    assert r.status_code == 200, r.text
    pseudo = sozial._melder(db.get(models.User, uid))["id"]
    st = {k: d for k, d in sozial_netz.meldung_in_stand(db).items() if k.startswith(u + ":")}
    assert st == {f"{u}:k31:{pseudo}": {"session": u, "art": "kommentar", "kommentar": f"{u}:31"}}


def test_kommentare_aus_reist_mit_und_schliesst_den_kasten(client, fed):  # noqa: F811
    """„Kommentare aus" des Inhabers steht im Stufe-1-Eintrag; beim Partner lehnt der Chat-Raum fed:<uuid> dann ab und
    die Session-Ansicht meldet comments_off wie lokal."""
    from app.federation import kennung, stufe1
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    uid, _ = _konto(client, "np-aus@example.org", "NpAus")
    u = _ja(db, uid)
    u.settings_json = json.dumps({**json.loads(u.settings_json), "comments_off": True})
    db.commit()
    s = _sichtbare_session(db, uid, "np-aus-1")
    sess, _ = stufe1.aktueller_stand(db, nur_nutzer={uid})
    assert sess[kennung.netz(s.id)]["kommentare_aus"] is True
    f = kn("np-aus-fremd")
    db.add(FedFremdSession(partner_id=p.id, session_uuid=f, remote_user_id="4", sport="pumpfoil",
                           daten_json=json.dumps({"kommentare_aus": True, "num_runs": 1})))
    db.commit()
    vid, h = _konto(client, "np-aus-v@example.org", "NpAusV")
    _ja(db, vid)
    r = client.post(f"/api/chat?scope=fed:{f}", headers=h, json={"text": "hallo"})
    assert r.status_code == 403 and "abgeschaltet" in r.text
    a = client.get(f"/api/fed/session-ansicht/{f}", headers=h)
    assert a.status_code == 200, a.text
    assert a.json()["comments_off"] is True
