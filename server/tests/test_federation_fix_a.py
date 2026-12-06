"""Review 01.12.2026, Liste A (A2–A7): Loopholes bei Einwilligung, Event-Ablauf, Referee Board und Netz-Privatsphaere.

A1/A8 (REST) stehen in test_federation_rest.py (dort liegt das Anbieter-Fixture)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from fed_hilfe import _konto, _sichtbare_session, fed  # noqa: F401


@pytest.fixture
def ohne_ja_echt(monkeypatch):
    """Die echte Regel „ohne Ja geht nichts raus" (vor `fed` anfordern — das Fixture schaltet sie sonst ab)."""
    from app.federation import jugend
    monkeypatch.setattr(jugend, "_echt_ohne_ja", True, raising=False)


def _event(client, db, monkeypatch, mail, start=None, ende=None, fed_weit=True, grace_min=240, admin=False):
    """Globales Event des offiziellen Teams (wie test_federation._offizielles_event), optional federationsweit."""
    from app import models
    from app.federation.modelle import FedEventEinstellung, FedPartner
    jetzt = datetime.now(timezone.utc)
    uid, h = _konto(client, mail, mail.split("@")[0][:20])
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell " + mail[:10]}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="Fed-Event", start=start or jetzt - timedelta(days=1),
                         ende=ende or jetzt + timedelta(days=1), zeitzone="Europe/Berlin",
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         summen_json=json.dumps(["sessions", "distance_m", "aktive"]), global_event=True)
    db.add(e)
    if admin:
        db.get(models.User, uid).is_admin = True
    db.commit()
    if fed_weit:
        db.add(FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=grace_min, name_bleibt=False, einsprueche=False,
                                   echte_spur_top=0, fassung=0))
        for p in db.query(FedPartner).filter(FedPartner.nur_relay.isnot(True)):
            p.stufe_max = max(p.stufe_max or 1, 2)
        db.commit()
    return t, e, uid, h


def _letzte_teilnahme(db, uid, eid):
    from app.federation.modelle import FedEventTeilnahme
    db.expire_all()
    r = (db.query(FedEventTeilnahme).filter_by(user_id=uid, event_id=eid).order_by(FedEventTeilnahme.id.desc()).first())
    return r.wert if r else None


# ------------------------------------------------------------------ A2
def test_a2_mitmachen_mit_netzweit_jugend_und_1h_sperre(ohne_ja_echt, client, fed, monkeypatch):
    """„Mitmachen" mit `netzweit` erteilt das Ja nur mit Jugendsperre und 1-h-Sperre (wie /api/fed/global)."""
    from app import models
    from app.federation import register
    db = fed["db"]
    _t, e, _, _ = _event(client, db, monkeypatch, "a2-gast@example.org")
    pfad = f"/api/fed/event/hier.test/{e.id}/teilnahme"
    jung, hj = _konto(client, "a2-jung@example.org", "AZweiJung")
    db.get(models.User, jung).age_bracket = "13-15"
    db.commit()
    r = client.put(pfad, headers=hj, json={"an": True, "netzweit": True})
    assert r.status_code == 403
    db.expire_all()
    assert json.loads(db.get(models.User, jung).settings_json or "{}").get("fed_global") is not True
    assert register.letzter(db, jung, "netzweit") is None and _letzte_teilnahme(db, jung, e.id) is None
    # Erwachsen, eben widerrufen -> 429 statt stillem neuem Ja
    uid, h = _konto(client, "a2-hin@example.org", "AZweiHin")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    assert client.put("/api/fed/global", headers=h, json={"fed_global": False}).status_code == 200
    r = client.put(pfad, headers=h, json={"an": True, "netzweit": True})
    assert r.status_code == 429 and r.json()["detail"].startswith("erneut_ab:")
    assert register.letzter(db, uid, "netzweit").wert == "widerrufen"
    # ohne Sperre: Ja + Teilnahme mit einem Klick, im Register mit Grund
    monkeypatch.setattr(register, "NEU_JA_SPERRE_S", 0)
    r = client.put(pfad, headers=h, json={"an": True, "netzweit": True})
    assert r.status_code == 200 and r.json()["teilnahme"] == "an"
    db.expire_all()
    z = register.letzter(db, uid, "netzweit")
    assert z.wert == "erteilt" and json.loads(z.details_json)["grund"] == f"event:hier.test:{e.id}"


def test_a2_team_beitritt_sperren_und_weg(ohne_ja_echt, client, fed, monkeypatch):
    """Team-Beitritt bei einem anderen Knoten erteilt „netzweit" nur mit Jugend-/1-h-Sperre; Weg + Anbieter im Register."""
    from types import SimpleNamespace
    from app import models
    from app.federation import register, relay2, teams_beitritt
    db = fed["db"]
    t = SimpleNamespace(remote_id="77")
    p = SimpleNamespace(instanz="partner.test")
    monkeypatch.setattr(teams_beitritt, "_team_eintrag", lambda db_, fid: (t, p, {"beitritt": "offen", "name": "T"}))
    monkeypatch.setattr(relay2, "s2_erreichbar", lambda db_, inst: True)
    jung, _ = _konto(client, "a2t-jung@example.org", "AZweiTJung")
    uj = db.get(models.User, jung)
    uj.age_bracket = "under13"
    db.commit()
    with pytest.raises(Exception) as fehler:
        teams_beitritt.setzen(db, uj, 1, True, weg="rest", extra={"anbieter": "X"})
    assert getattr(fehler.value, "status_code", None) == 403
    db.rollback()
    uid, h = _konto(client, "a2t-hin@example.org", "AZweiTHin")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    assert client.put("/api/fed/global", headers=h, json={"fed_global": False}).status_code == 200
    u = db.get(models.User, uid)
    db.refresh(u)
    with pytest.raises(Exception) as fehler:
        teams_beitritt.setzen(db, u, 1, True, weg="rest", extra={"anbieter": "Testplattform"})
    assert getattr(fehler.value, "status_code", None) == 429
    db.rollback()
    monkeypatch.setattr(register, "NEU_JA_SPERRE_S", 0)
    teams_beitritt.setzen(db, u, 1, True, weg="rest", extra={"anbieter": "Testplattform"})
    db.expire_all()
    z = register.letzter(db, uid, "netzweit")
    assert z.wert == "erteilt" and z.weg == "rest" and json.loads(z.details_json) == {"grund": "team_beitritt",
                                                                                      "anbieter": "Testplattform"}
    assert register.letzter(db, uid, "team_netz:partner.test:77").weg == "rest"


# ------------------------------------------------------------------ A3
def test_a3_absage_auf_stufe1_haftet_bei_spaeterem_stufe2(client, fed, monkeypatch):
    """„Nicht mitmachen" ohne Vorgeschichte wird auch auf Stufe 1 gemerkt — Stufe 2 netzweit traegt danach nicht ein."""
    from app.federation import fedweit
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    _t, laeuft, _, _ = _event(client, db, monkeypatch, "a3-gast@example.org")
    from app import models
    spaeter = models.TeamEvent(team_id=laeuft.team_id, titel="Spaeter", start=jetzt + timedelta(hours=2),
                               ende=jetzt + timedelta(hours=6), zeitzone="Europe/Berlin", tafeln_json=laeuft.tafeln_json,
                               summen_json=laeuft.summen_json, global_event=True)
    db.add(spaeter)
    db.commit()
    from app.federation.modelle import FedEventEinstellung
    db.add(FedEventEinstellung(event_id=spaeter.id, fed_weit=True, grace_min=240, name_bleibt=False, einsprueche=False,
                               echte_spur_top=0, fassung=0))
    db.commit()
    uid, h = _konto(client, "a3-s1@example.org", "ADreiStufe1")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200      # nur Stufe 1
    for ev in (laeuft, spaeter):
        pfad = f"/api/fed/event/hier.test/{ev.id}/teilnahme"
        assert client.get(pfad, headers=h).json()["automatisch"] is False
        assert client.put(pfad, headers=h, json={"an": False}).json()["teilnahme"] == "ab"
    assert client.put("/api/fed/details-netzweit", headers=h, json={"an": True}).status_code == 200   # traegt sofort ein
    assert _letzte_teilnahme(db, uid, laeuft.id) == "ab"
    spaeter.start = jetzt - timedelta(minutes=1)
    db.commit()
    fedweit.auto_teilnahmen(db)
    assert _letzte_teilnahme(db, uid, spaeter.id) == "ab" and _letzte_teilnahme(db, uid, laeuft.id) == "ab"
    # Gegenprobe: wer nichts gesagt hat, wird eingetragen
    uid2, h2 = _konto(client, "a3-s2@example.org", "ADreiStufe2")
    assert client.put("/api/fed/details-netzweit", headers=h2, json={"an": True}).status_code == 200
    assert _letzte_teilnahme(db, uid2, laeuft.id) == "an"


# ------------------------------------------------------------------ A4
def test_a4_laufendes_knoten_global_nicht_auf_federationsweit(client, fed, monkeypatch):
    """Nach dem Start bleibt ein knoten-globales Event knoten-global (409); vor dem Start geht das Umschalten."""
    from app.federation import fedweit
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    _t, e, _uid, h = _event(client, db, monkeypatch, "a4-laeuft@example.org", fed_weit=False, admin=True)
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h, json={"fed_weit": True})
    assert r.status_code == 409 and r.json()["detail"] == "fed_event_gesperrt"
    db.expire_all()
    assert not fedweit.ist_fed_weit(db, e)
    fedweit.standard_fed_weit(db, e, _uid)                   # Vorgabe bei Annahme: bleibt lokal, kein Fehler
    db.commit()
    assert not fedweit.ist_fed_weit(db, e)
    _t2, e2, _uid2, h2 = _event(client, db, monkeypatch, "a4-kommt@example.org", start=jetzt + timedelta(hours=3),
                                ende=jetzt + timedelta(hours=6), fed_weit=False, admin=True)
    r = client.put(f"/api/fed/admin/event/{e2.id}/einstellung", headers=h2, json={"fed_weit": True})
    assert r.status_code == 200 and r.json()["fed_weit"] is True


# ------------------------------------------------------------------ A5
def test_a5_einfrieren_fail_closed(client, fed, monkeypatch):
    """Wirft `wartet_auf`, wird NICHT eingefroren (vorher fail-open)."""
    from app import teams as T
    from app.federation import fedweit
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    _t, e, _, _ = _event(client, db, monkeypatch, "a5@example.org", start=jetzt - timedelta(hours=5),
                         ende=jetzt - timedelta(hours=2), grace_min=10)

    def kaputt(db_, e_):
        raise RuntimeError("Test: Partner-Tabelle weg")
    monkeypatch.setattr(fedweit, "wartet_auf", kaputt)
    assert T.event_einfrieren(db, e) is False and e.eingefroren_am is None
    monkeypatch.setattr(fedweit, "wartet_auf", lambda db_, e_: [])
    assert T.event_einfrieren(db, e) is True and e.ergebnis_json
    db.commit()


# ------------------------------------------------------------------ A6
def test_a6_referee_nach_endgueltig_gesperrt(client, fed, monkeypatch):
    """Federationsweit + festgeschrieben: Referee Board aendert nichts mehr (409); knoten-global innerhalb 24 h weiter."""
    from app import models, referee as R, teams as T
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    t, e, uid, h = _event(client, db, monkeypatch, "a6@example.org", start=jetzt - timedelta(hours=8),
                          ende=jetzt - timedelta(hours=6), grace_min=10, admin=True)
    s = _sichtbare_session(db, uid, "a6-s")
    assert T.event_einfrieren(db, e)
    db.commit()
    k = models.EventKorrektur(event_id=e.id, session_id=s.id, user_id=uid, lauf_start_ms=0, grund="messfehler",
                              status="offen", erstellt_von=uid)
    db.add(k)
    db.commit()
    assert R.wirkung_erlaubt(e) is True and R.wirkung_erlaubt(e, db) is False
    b = client.get(f"/api/teams/{t.slug}/events/{e.id}/referee", headers=h)
    assert b.status_code == 200 and b.json()["wirkung_erlaubt"] is False
    r = client.patch(f"/api/teams/{t.slug}/events/{e.id}/referee/{k.id}", headers=h, json={"status": "veroeffentlicht"})
    assert r.status_code == 409 and r.json()["detail"] == "frist_abgelaufen"
    db.expire_all()
    assert db.get(models.EventKorrektur, k.id).status == "offen"
    # knoten-global (nicht federationsweit): 24-h-Frist wie bisher
    _t2, e2, _u2, _h2 = _event(client, db, monkeypatch, "a6-lokal@example.org", start=jetzt - timedelta(hours=8),
                               ende=jetzt - timedelta(hours=6), fed_weit=False)
    assert T.event_einfrieren(db, e2)
    db.commit()
    assert R.wirkung_erlaubt(e2, db) is True


def test_a6_neu_festschreiben_mit_langer_wartezeit(client, fed, monkeypatch):
    """neu_festschreiben nimmt die echte Wartezeit (> 240 min) — vorher eingefroren OHNE ergebnis_json. Schreibt
    event_einfrieren nicht neu, bleibt der alte Endstand."""
    from app import referee as R, teams as T
    from app.federation import fedweit
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    t, e, _, _ = _event(client, db, monkeypatch, "a6-lang@example.org", start=jetzt - timedelta(hours=14),
                        ende=jetzt - timedelta(hours=11), grace_min=600)
    assert T.event_einfrieren(db, e)
    db.commit()
    alt = e.eingefroren_am
    e.ergebnis_json = '"alter Endstand"'                     # Marke: wird wirklich neu geschrieben?
    R.neu_festschreiben(db, t, e)
    assert e.ergebnis_json not in (None, '"alter Endstand"') and e.eingefroren_am == alt
    monkeypatch.setattr(fedweit, "wartet_auf", lambda db_, e_: [{"instanz": "partner.test", "stand_bis": None}])
    vorher = e.ergebnis_json
    R.neu_festschreiben(db, t, e)
    assert e.ergebnis_json == vorher and e.eingefroren_am == alt
    db.commit()


# ------------------------------------------------------------------ A7
def test_a7_beim_ja_alle_felder_ausdruecklich_gesperrte_aus(client, fed):
    """Beim Ja (`beim_ja`): ort, uhrzeit, puls ausdruecklich gespeichert und je Feld im Register (auch unveraendert an —
    vorher stand die Puls-Zustimmung nirgends); ein vom Knoten gesperrtes Feld als aus — es wird nicht wirksam, wenn der
    Betreiber es spaeter freigibt."""
    from app import models
    from app.federation import netzprivat, register
    db = fed["db"]
    aid, _ = _konto(client, "a7-admin@example.org", "ASiebenAdmin")
    netzprivat.knoten_setzen(db, aid, {"puls": False})
    db.commit()
    try:
        uid, h = _konto(client, "a7@example.org", "ASieben")
        assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
        r = client.put("/api/fed/netz-privat", headers=h, json={"ort": True, "uhrzeit": True, "puls": True, "beim_ja": True})
        assert r.status_code == 200 and {k: v for k, v in r.json().items() if k != "knoten"} == {
            "ort": True, "uhrzeit": True, "puls": False}
        db.expire_all()
        u = db.get(models.User, uid)
        assert json.loads(u.settings_json)["netz_privat"] == {"ort": True, "uhrzeit": True, "puls": False}
        for f in ("ort", "uhrzeit"):
            x = register.letzter(db, uid, f"netz:{f}")
            assert x.wert == "erteilt" and json.loads(x.details_json) == {"beim_ja": True}
            assert x.textfassung == register.FASSUNGEN["netz"]
        z = register.letzter(db, uid, "netz:puls")
        assert z.wert == "widerrufen" and json.loads(z.details_json) == {"beim_ja": True, "knoten_gesperrt": True}
        # Betreiber gibt Puls frei: fuer diesen Fahrer bleibt er aus (nie eingewilligt)
        netzprivat.knoten_setzen(db, aid, {"puls": True})
        db.commit()
        assert netzprivat.wirksam(u)["puls"] is False
        # eigene Wahl „Puls aus" beim Ja steht ebenfalls im Register (ohne Knoten-Vermerk)
        uid2, h2 = _konto(client, "a7b@example.org", "ASiebenB")
        client.put("/api/fed/global", headers=h2, json={"fed_global": True})
        client.put("/api/fed/netz-privat", headers=h2, json={"ort": True, "uhrzeit": True, "puls": False, "beim_ja": True})
        db.expire_all()
        z2 = register.letzter(db, uid2, "netz:puls")
        assert z2.wert == "widerrufen" and json.loads(z2.details_json) == {"beim_ja": True}
        assert register.letzter(db, uid2, "netz:ort").wert == "erteilt"
        # ohne beim_ja (Tabelle in den Einstellungen): unveraendert -> nichts Neues im Register
        n = db.query(register.FedEinwilligung).filter_by(user_id=uid).count()
        client.put("/api/fed/netz-privat", headers=h, json={"ort": True, "uhrzeit": True})
        assert db.query(register.FedEinwilligung).filter_by(user_id=uid).count() == n
    finally:
        netzprivat.knoten_setzen(db, aid, {"ort": True, "uhrzeit": True, "puls": True})
        db.commit()
