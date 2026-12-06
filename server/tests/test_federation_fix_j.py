"""Runde J (01.12.2026, Grundsatz Jan „drei Wahlen": Einwilligung und Technik muessen exakt uebereinstimmen; ohne
Einwilligung geht nichts von einem Fahrer raus und es gibt keine serveruebergreifende Interaktion).

1 Gast-Anmeldung + Gaeste beim Partner + DM-Kopie an die Heimat · 2 Kommentare an Partner (sozial._stand) ·
3 fedweit.wartet_auf auch auf Knoten mit Event-Daten · 4 konten_stand nur mit Ja (Widerruf/Loeschung kommen an) ·
5 Aufnahmeantrag ohne AVV hoechstens Stufe 2 · 6 Event-Bausteine · 8 Bild-Skripte · 9 Netz-Summen nur mit Ja ·
10 Stufe 2 ohne „Ausruestung"."""
import json
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from fed_hilfe import fk, PARTNER, _konto, _signiert, _sichtbare_session, eintrag, fed  # noqa: F401


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



@pytest.fixture
def ohne_ja_echt(monkeypatch):
    """Die echte Regel „ohne Ja geht nichts raus" (vor `fed` anfordern — das Fixture schaltet sie sonst ab)."""
    from app.federation import jugend
    monkeypatch.setattr(jugend, "_echt_ohne_ja", True, raising=False)


_SIDS: list[int] = []


@pytest.fixture(autouse=True)
def _aufraeumen():
    """Gemeinsame Test-DB: eigene Sessions samt Likes/Kommentaren wieder weg (zaehlen sonst in Events anderer Tests)."""
    yield
    if not _SIDS:
        return
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        for M in (models.SessionLike, models.AnalysisResult):
            db.query(M).filter(M.session_id.in_(_SIDS)).delete(synchronize_session=False)
        db.query(models.ChatMessage).filter(models.ChatMessage.scope.in_([f"session:{i}" for i in _SIDS])).delete(
            synchronize_session=False)
        db.query(models.Session).filter(models.Session.id.in_(_SIDS)).delete(synchronize_session=False)
        db.commit()
    finally:
        _SIDS.clear()
        db.close()


def _session(db, uid, uuid, tage=30):
    s = _sichtbare_session(db, uid, uuid)
    s.started_at = datetime.now(timezone.utc) - timedelta(days=tage)
    db.commit()
    _SIDS.append(s.id)
    return s


def _setze(db, uid, **werte):
    from app import models
    u = db.get(models.User, uid)
    s = json.loads(u.settings_json or "{}")
    s.update(werte)
    u.settings_json = json.dumps(s)
    db.commit()
    return u


def _bestaetigung(fed, state, sub, **extra):
    jetzt = datetime.now(timezone.utc)
    c = {"iss": PARTNER, "sub": sub, "aud": "hier.test", "iat": jetzt, "exp": jetzt + timedelta(minutes=2),
         "jti": secrets.token_urlsafe(12), "state": state, "name": f"Gast{sub}", "land": "DE", **extra}
    return jwt.encode(c, fed["key"], algorithm="EdDSA")


def _gast_login(client, fed, sub, **extra) -> dict:
    client.cookies.clear()
    r = client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False)
    state = r.cookies.get("fed_anmelde_state") or client.cookies.get("fed_anmelde_state")
    client.cookies.set("fed_anmelde_state", state)
    r = client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={_bestaetigung(fed, state, sub, **extra)}",
                   follow_redirects=False)
    assert r.status_code == 303, r.text
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.headers['location'].split('#token=')[1]}"}


# ------------------------------------------------------------------ 1 Gast-Anmeldung braucht die Einwilligung
def test_j1_gast_anmeldung_braucht_einwilligung(ohne_ja_echt, client, fed):
    """Heimat: ohne fed_global True keine Bestaetigung (vorher nur Altersgrenze); mit Ja traegt das Token „ja"."""
    from app.federation import konfig
    db = fed["db"]
    uid, h = _konto(client, "j1-heim@example.org", "JEinsHeim")
    r = client.post("/api/fed/anmelden/bestaetigen", headers=h, json={"ziel": PARTNER, "state": "s" * 20})
    assert r.status_code == 403                                   # ohne Fix: 200 (Name/Bild an den Partner)
    _setze(db, uid, fed_global=False)
    assert client.post("/api/fed/anmelden/bestaetigen", headers=h, json={"ziel": PARTNER, "state": "s" * 20}).status_code == 403
    _setze(db, uid, fed_global=True)
    r = client.post("/api/fed/anmelden/bestaetigen", headers=h, json={"ziel": PARTNER, "state": "s" * 20})
    assert r.status_code == 200, r.text
    c = jwt.decode(r.json()["weiter"].split("bestaetigung=")[1], konfig.privat().public_key(), algorithms=["EdDSA"],
                   audience=PARTNER)
    assert c["ja"] is True
    from app import models
    u = db.get(models.User, uid)
    u.age_bracket = "13-15"                                       # Altersgrenze gilt weiter
    db.commit()
    assert client.post("/api/fed/anmelden/bestaetigen", headers=h, json={"ziel": PARTNER, "state": "s" * 20}).status_code == 403


def test_j1_gast_beim_partner_unterliegt_interaktionssperre(ohne_ja_echt, client, fed):
    """Partner: ein Gast darf nur mit von der Heimat bestaetigter Einwilligung interagieren, und nur mit hiesigen
    Fahrern, die selbst eingewilligt haben (Likes, Kommentare, DMs, Freundschaft). Vorher war ein Gast immer frei."""
    from app.federation import api
    db = fed["db"]
    ja, _ = _konto(client, "j1-ja@example.org", "JEinsJa")
    nein, _ = _konto(client, "j1-nein@example.org", "JEinsNein")
    _setze(db, ja, fed_global=True)
    s_ja, s_nein = _session(db, ja, "j1-s-ja"), _session(db, nein, "j1-s-nein")

    hg = _gast_login(client, fed, "j1-g1", ja=True)
    assert client.get("/api/fed/global", headers=hg).json()["gast_ja"] is True
    r = client.post(f"/api/community/sessions/{s_nein.id}/like", headers=hg)
    assert r.status_code == 403 and r.json()["detail"] == api.ZIEL_OHNE_JA        # ohne Fix: 200
    r = client.post(f"/api/chat?scope=session:{s_nein.id}", headers=hg, json={"text": "hallo"})
    assert r.status_code == 403 and r.json()["detail"] == api.ZIEL_OHNE_JA
    gid = client.get("/api/auth/me", headers=hg).json()["id"]
    r = client.post(f"/api/chat?scope=dm:{min(gid, nein)}-{max(gid, nein)}", headers=hg, json={"text": "hallo"})
    assert r.status_code == 403 and r.json()["detail"] == api.ZIEL_OHNE_JA
    r = client.post(f"/api/friends/{nein}/request", headers=hg)
    assert r.status_code == 403 and r.json()["detail"] == api.ZIEL_OHNE_JA
    # mit einem hiesigen Fahrer, der eingewilligt hat: geht
    assert client.post(f"/api/community/sessions/{s_ja.id}/like", headers=hg).status_code == 200
    r = client.post(f"/api/chat?scope=session:{s_ja.id}", headers=hg, json={"text": "schoen"})
    assert r.status_code == 200, r.text

    # Bestaetigung ohne Claim „ja": seit 06.12.2026 keine Anmeldung mehr (bis dahin: Anmeldung ja, Interaktion nein —
    # Uebergang fuer aeltere Heimaten, entfallen)
    client.cookies.clear()
    r = client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False)
    state = r.cookies.get("fed_anmelde_state") or client.cookies.get("fed_anmelde_state")
    client.cookies.set("fed_anmelde_state", state)
    r = client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={_bestaetigung(fed, state, 'j1-g2')}", follow_redirects=False)
    assert r.status_code == 403
    client.cookies.clear()
    # ein vorhandenes Gast-Konto ohne Vermerk (Altbestand) bleibt fuer Interaktionen gesperrt
    from app import models
    from app.federation import anmeldung
    g = db.get(models.User, gid)
    anmeldung.gast_ja_setzen(g, False)
    db.commit()
    assert client.get("/api/fed/global", headers=hg).json()["gast_ja"] is False
    r = client.post(f"/api/community/sessions/{s_ja.id}/like", headers=hg)
    assert r.status_code == 403 and r.json()["detail"] == api.GAST_OHNE_JA
    assert client.post("/api/fed/dm-ziel", headers=hg, json={"heimat": PARTNER, "remote_id": "9"}).status_code == 403


def test_j1_dm_kopie_an_heimat_nur_mit_einwilligung(ohne_ja_echt, client, fed):
    """Heimat: die Kopie einer Nachricht, die der eigene Fahrer als Gast beim Partner schrieb, nur mit seinem Ja."""
    from app.federation.modelle import FedGastBei
    db, p = fed["db"], fed["partner"]
    uid, _ = _konto(client, "j1-kopie@example.org", "JEinsKopie")
    db.add(FedGastBei(user_id=uid, partner_id=p.id))
    db.commit()

    def kopie(n):
        body = {"fed_id": f"{PARTNER}:j1-{n}", "von": {"instanz": "hier.test", "id": fk(uid)},
                "an": {"instanz": PARTNER, "id": "31"}, "text": f"Kopie {n}", "eigener": {"id": "31", "name": "Drueben"}}
        b = json.dumps(body).encode()
        return client.post("/fed/v1/dm", content=b, headers=_signiert(fed["key"], "POST", "/fed/v1/dm", b))

    assert kopie(1).status_code == 403                            # ohne Fix: 200 (nach Widerruf landete die Kopie hier)
    _setze(db, uid, fed_global=True)
    assert kopie(2).status_code == 200


# ------------------------------------------------------------------ 2 Kommentare an Partner nur von Eingewilligten
def test_j2_kommentare_an_partner_nur_mit_einwilligung(ohne_ja_echt, client, fed):
    """Kommentare im Netz (seit 02.12.2026 synchronisiert, sozial_netz.kommentar_stand): Name/Text von Kommentierenden
    ohne Ja oder unter 16 gehen nicht raus (auch nicht als Zitat-Ziel); Gaeste (kamen mit Ja ihrer Heimat) schon."""
    from app import models
    from app.federation import anmeldung, kennung, sozial_netz
    db, p = fed["db"], fed["partner"]
    eig, _ = _konto(client, "j2-eig@example.org", "JZweiEig")
    nein, _ = _konto(client, "j2-nein@example.org", "JZweiNein")
    jung, _ = _konto(client, "j2-jung@example.org", "JZweiJung")
    _setze(db, eig, fed_global=True)
    _setze(db, jung, fed_global=True)
    db.get(models.User, jung).age_bracket = "13-15"
    db.commit()
    s = _session(db, eig, "j2-s")
    gast = anmeldung.schatten_konto(db, p, "j2-77", "JZweiGast", "DE", None)
    db.commit()
    sc = f"session:{s.id}"
    m_nein = models.ChatMessage(scope=sc, user_id=nein, text="geheim nein")
    db.add(m_nein)
    db.flush()
    for uid, text, antwort in ((eig, "vom Eigner", m_nein.id), (jung, "geheim jung", None), (gast.id, "vom Gast", None)):
        db.add(models.ChatMessage(scope=sc, user_id=uid, text=text, reply_to_id=antwort))
    db.commit()
    st = sozial_netz.kommentar_stand(db)
    uuid = kennung.netz(s.id)
    meine = [d for k, d in st.items() if k.startswith(uuid + ":")]
    assert sorted(d["text"] for d in meine) == ["vom Eigner", "vom Gast"]
    assert "JZweiNein" not in json.dumps(meine) and "JZweiJung" not in json.dumps(meine) and "geheim" not in json.dumps(meine)
    assert all(d["antwort_auf"] is None for d in meine)
    gd = next(d for d in meine if d["text"] == "vom Gast")
    assert gd["autor"]["heimat"] == p.instanz and gd["autor"]["id"] == "j2-77"


# ------------------------------------------------------------------ 3 wartet_auf: auch Knoten mit Event-Daten
def test_j3_wartet_auf_knoten_mit_event_daten(fed, monkeypatch):
    """Ein Knoten, von dem nur Event-Daten (noch keine Stufe-1-Teilnahme) fuer dieses Event da sind, wird abgewartet."""
    from types import SimpleNamespace
    from app.federation import fedweit
    from app.federation.event_daten import FedEventDaten
    db, p = fed["db"], fed["partner"]
    eid = 970000 + secrets.randbelow(9999)
    ende = datetime.now(timezone.utc) - timedelta(hours=1)
    monkeypatch.setattr(fedweit, "einstellung", lambda db_, i: SimpleNamespace(fed_weit=True, abschluss_erzwungen_am=None))
    e = SimpleNamespace(id=eid, ende=ende)
    p.stand_bis = None
    db.commit()
    assert fedweit.wartet_auf(db, e) == []
    db.add(FedEventDaten(schluessel=f"evj3{eid}", event_id=eid, partner_id=p.id, art="nutzer", remote_user="5",
                         daten_json="{}", at=datetime.now(timezone.utc)))
    db.commit()
    try:
        assert [x["instanz"] for x in fedweit.wartet_auf(db, e)] == [PARTNER]       # ohne Fix: [] -> „endgueltig"
        p.stand_bis = ende + timedelta(minutes=1)
        db.commit()
        assert fedweit.wartet_auf(db, e) == []
    finally:
        db.query(FedEventDaten).filter_by(event_id=eid).delete()
        db.commit()


# ------------------------------------------------------------------ 4 Kontenliste nur mit Ja
def _konto_marken(db, uid):
    from app.federation.modelle import FedAenderung
    return [a.art for a in db.query(FedAenderung).filter(FedAenderung.schluessel == _fk(uid),
                                                         FedAenderung.art.in_(("konto", "loeschung_konto")))
            .order_by(FedAenderung.id)]


def test_j4_kontenliste_nur_mit_ja_widerruf_und_loeschung_kommen_an(ohne_ja_echt, client, fed, monkeypatch):
    """konten_stand nennt nur Konten mit Ja (nie unter 16, nie Gaeste). Widerruf und Loeschung erzeugen loeschung_konto;
    ein neues Ja nach dem Widerruf fuehrt das Konto wieder, die spaetere Loeschung kommt wieder an."""
    from app import models
    from app.federation import ausgabe, register, stufe1
    db = fed["db"]
    monkeypatch.setattr(register, "NEU_JA_SPERRE_S", 0)
    ohne, _ = _konto(client, "j4-ohne@example.org", "JVierOhne")
    uid, h = _konto(client, "j4-ja@example.org", "JVierJa")
    assert _fk(ohne) not in stufe1.konten_stand(db)                 # ohne Fix: drin (Kennung aller Konten)
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    db.expire_all()
    assert _fk(uid) in stufe1.konten_stand(db)
    ausgabe.aktualisieren(db, voll=True)
    db.commit()
    assert _konto_marken(db, uid) == ["konto"] and _konto_marken(db, ohne) == []
    # Widerruf -> Loeschmarke (beim Partner: alles weg, wie bei der Kontoloeschung)
    assert client.put("/api/fed/global", headers=h, json={"fed_global": False}).status_code == 200
    db.expire_all()
    ausgabe.aktualisieren(db, voll=True)
    db.commit()
    assert _konto_marken(db, uid) == ["konto", "loeschung_konto"]
    # neues Ja, dann echte Loeschung: beide Marken kommen
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    db.expire_all()
    ausgabe.aktualisieren(db, voll=True)
    db.commit()
    from app.loeschung import konto_loeschen
    konto_loeschen(db, db.get(models.User, uid))
    db.expire_all()
    ausgabe.aktualisieren(db, voll=True)
    db.commit()
    assert _konto_marken(db, uid) == ["konto", "loeschung_konto", "konto", "loeschung_konto"]
    # unter 16 mit Ja: nicht in der Liste
    j, hj = _konto(client, "j4-jung@example.org", "JVierJung")
    _setze(db, j, fed_global=True)
    db.get(models.User, j).age_bracket = "13-15"
    db.commit()
    assert _fk(j) not in stufe1.konten_stand(db)


def test_j4_partner_loescht_gast_konto_bei_loeschmarke(fed):
    """Partner-Seite: loeschung_konto (seit 01.12.2026 auch beim Widerruf) loescht das Gast-Konto des Fahrers."""
    from app import models
    from app.federation import anmeldung, stufe1
    db, p = fed["db"], fed["partner"]
    gast = anmeldung.schatten_konto(db, p, "j4-88", "JVierGast", "DE", None)
    db.commit()
    gid = gast.id
    e = eintrag(fed["key"], "loeschung_konto", "j4-88")
    assert stufe1.einspielen(db, p, e["art"], e["schluessel"], e["daten"])
    db.commit()
    db.expire_all()
    from app.federation.modelle import FedFremdNutzer
    assert db.get(models.User, gid) is None and not db.query(FedFremdNutzer).filter_by(remote_id="j4-88").first()


def test_j4_relay_zweite_kontoloeschung_nach_neuem_ja(fed):
    """relay2.anhaengen: eine zweite loeschung_konto nach einem neuen netzweiten Eintrag geht wieder ins Relay-Log
    (vorher galt „schon einmal geloescht" fuer immer — die echte Loeschung nach Widerruf + neuem Ja ging verloren)."""
    from app.federation.relay2 import FedRelayLog, anhaengen
    db = fed["db"]
    h, k = "j4-relay.test", "4711"
    try:
        for art, d in (("nutzer", {"netzweit": True, "n": 1}), ("loeschung_konto", {}),
                       ("loeschung_konto", {}),                       # doppelt: nicht noch einmal
                       ("nutzer", {"netzweit": True, "n": 2}), ("loeschung_konto", {})):
            anhaengen(db, h, art, k, d)
            db.flush()                                                # Sitzung ohne Autoflush (wie im Abgleich)
        db.commit()
        assert db.query(FedRelayLog).filter_by(herkunft=h, schluessel=k, art="loeschung_konto").count() == 2   # ohne Fix: 1
    finally:
        db.query(FedRelayLog).filter_by(herkunft=h).delete()
        db.commit()


# ------------------------------------------------------------------ 5 Aufnahmeantrag ohne AVV hoechstens Stufe 2
def test_j5_aufnahme_ohne_avv_hoechstens_stufe_2(client, fed, monkeypatch):
    """Angenommener Antrag mit Stufe 3/4: ohne AVV wird stufe_max 2 (wie nimmt_an/avv_ok); mit AVV-Sperre aus bleibt 4."""
    from app import models
    from app.federation import aufnahme
    from app.federation.modelle import FedAntrag, FedPartner
    db = fed["db"]
    monkeypatch.delenv("FED_AVV_SPERRE_AUS", raising=False)
    monkeypatch.setattr(aufnahme, "adresse_bestaetigt", lambda *a, **k: False)      # keine Antwort ins Netz
    uid, _ = _konto(client, "j5-admin@example.org", "JFuenfAdmin")
    admin = db.get(models.User, uid)
    angelegt = []
    try:
        for inst, wunsch, sperre_aus, soll in (("j5a.test", 4, False, 2), ("j5b.test", 3, False, 2),
                                               ("j5c.test", 2, False, 2), ("j5d.test", 4, True, 4)):
            if sperre_aus:
                monkeypatch.setenv("FED_AVV_SPERRE_AUS", "1")
            a = FedAntrag(instanz=inst, basis_url=f"https://{inst}", schluessel="A" * 44, stufe_wunsch=wunsch,
                          status="offen", vereinbarung_am="2026-12-01")
            db.add(a)
            db.commit()
            angelegt.append(inst)
            aufnahme.entscheiden(db, a.id, {"annehmen": True}, admin)
            db.expire_all()
            assert db.query(FedPartner).filter_by(instanz=inst).one().stufe_max == soll, inst   # ohne Fix: 4/3
            assert db.get(FedAntrag, a.id).stufe == soll
    finally:
        db.query(FedAntrag).filter(FedAntrag.instanz.in_(angelegt)).delete(synchronize_session=False)
        db.query(FedPartner).filter(FedPartner.instanz.in_(angelegt)).delete(synchronize_session=False)
        db.commit()


# ------------------------------------------------------------------ 9 Netz-Summen nur ueber Fahrer mit Einwilligung
def test_j9_netz_summen_nur_mit_einwilligung(ohne_ja_echt, client, fed, monkeypatch):
    """zahlen: das signierte Paket und /fed/v1/live zaehlen nur Fahrer mit Ja, nie unter 16, keine Gaeste; der eigene
    Banner (lokale Summen) zaehlt weiter alle eigenen Fahrer."""
    from app import models
    from app.api import devices
    from app.federation import anmeldung, zahlen
    db, p = fed["db"], fed["partner"]
    ja, _ = _konto(client, "j9-ja@example.org", "JNeunJa")
    ohne, _ = _konto(client, "j9-ohne@example.org", "JNeunOhne")
    jung, _ = _konto(client, "j9-jung@example.org", "JNeunJung")
    _setze(db, ja, fed_global=True)
    _setze(db, jung, fed_global=True)
    db.get(models.User, jung).age_bracket = "13-15"
    gast = anmeldung.schatten_konto(db, p, "j9-5", "JNeunGast", "DE", None)
    db.commit()
    ids = zahlen.netz_ids(db)
    assert ja in ids and not {ohne, jung, gast.id} & ids
    monkeypatch.setattr(devices, "_aktive_nutzer", lambda db_: {ja, ohne, jung})
    vor_n, vor_l = zahlen._eigene_summen(db), zahlen._eigene_summen(db, netz=False)
    _session(db, ohne, "j9-s-ohne")
    _session(db, ja, "j9-s-ja")
    n, l = zahlen._eigene_summen(db), zahlen._eigene_summen(db, netz=False)
    assert n["sessions"] == vor_n["sessions"] + 1                 # nur die Session mit Ja (ohne Fix: +2)
    assert l["sessions"] == vor_l["sessions"] + 2                 # eigener Banner: alle
    assert n["foiler"] == len(ids) and l["foiler"] >= n["foiler"] + 2
    assert n["pumpen_jetzt"] == 1 and l["pumpen_jetzt"] == 3      # ohne Fix: 3 im Paket
    r = client.get("/fed/v1/live", headers=_signiert(fed["key"], "GET", "/fed/v1/live"))
    assert r.status_code == 200, r.text
    assert r.json()["anzahl"] == 1 and r.json()["foiler"] == len(zahlen.netz_ids(db))


# ------------------------------------------------------------------ 6 Event-Bausteine sagen die Wahrheit
def test_j6_event_bausteine_empfaenger_abmelden_referee(fed):
    """Federationsweit: `empfaenger` mit `netz` (an alle Partner, Stufe 1 nur Anzeige), `dauerhaft` bis Ende + Wartezeit,
    `automatisch` mit Referee Board bis endgueltig; Texte Web/REST gleich (test_texte_wie_im_web), Fassung -3."""
    from pathlib import Path
    from app.federation import bedingungen, texte
    from app.federation.register import FASSUNGEN
    bs = {b["schluessel"]: b["parameter"] for b in
          bedingungen.bausteine({"einstellungen": {"fed_weit": True, "grace_min": 60}, "regeln": {}})}
    assert bs["empfaenger"] == {"alle": True, "netz": True}                  # ohne Fix: s2 („nur Stufe-2-Server")
    assert bs["dauerhaft"] == {"bis_ende_wartezeit": True} and bs["automatisch"] == {"referee": True}
    t = texte.baustein_text({"schluessel": "empfaenger", "parameter": bs["empfaenger"]})
    assert "alle Server im Pumpfoil-Netz" in t and "nur über Stufe 1 verbunden" in t and "nur an den Gastgeber" in t
    assert "Ende des Events plus Wartezeit" in texte.baustein_text({"schluessel": "dauerhaft", "parameter": bs["dauerhaft"]})
    assert "Referee Board" in texte.baustein_text({"schluessel": "automatisch", "parameter": {"referee": True}}, "de")
    # aeltere Gastgeber (s2) behalten den Text, dem dort zugestimmt wurde
    assert "Nur dort ist das Event zu sehen" in texte.baustein_text({"schluessel": "empfaenger", "parameter": {"s2": True}})
    assert "Abschluss" in texte.baustein_text({"schluessel": "dauerhaft", "parameter": {}})
    assert FASSUNGEN["event"] == "event-bausteine-3"
    # Web-Texte seit 06.12.2026 im Federation-Woerterbuch (i18n/de.ts)
    web = (Path(__file__).resolve().parents[2] / "web/src/federation/i18n/de.ts").read_text(encoding="utf-8")
    assert "Abmelden geht bis zum endgültigen Abschluss." not in web and "Abmelden geht bis zum Ende des Events plus Wartezeit." in web


# ------------------------------------------------------------------ 10 Stufe 2 ohne Ausruestung
def test_j10_stufe2_details_ohne_ausruestung(client, fed):
    """Die Stufe-2-Details tragen keine Ausruestung mehr (Jan: „nicht mitschicken"); der Zustimmungstext nennt sie nicht."""
    from app.federation import stufe2, texte
    from app.federation.register import FASSUNGEN
    db = fed["db"]
    uid, _ = _konto(client, "j10@example.org", "JZehn")
    s = _session(db, uid, "j10-s")
    s.mast_len_cm = 85
    db.commit()
    m = stufe2._medien(db, [s.id])[s.id]
    assert "ausruestung" not in m                                     # ohne Fix: {"mast_cm": 85}
    assert "Ausrüstung" not in texte.tx("de", "consent.detailsNetzweit")
    assert "equipment" not in texte.tx("en", "consent.detailsNetzweit")
    assert FASSUNGEN["details_netzweit"] == "details-netzweit-11"


# ------------------------------------------------------------------ 11 Puls nie vorausgewaehlt
def test_j11_puls_vorgabe_aus_nur_ausdruecklich(client, fed):
    """Ohne eigene Wahl ist Puls aus (Ort/Startzeit an); beim Ja ohne Puls -> Register netz:puls „widerrufen", mit
    ausdruecklichem Haken -> „erteilt" und wirksam. Knoten-Vorgabe bleibt „erlaubt"."""
    from app import models
    from app.federation import netzprivat, register
    db = fed["db"]
    a, _ = _konto(client, "j11-a@example.org", "JElfA")
    b, hb = _konto(client, "j11-b@example.org", "JElfB")
    ua = db.get(models.User, a)
    assert netzprivat.fahrer(ua) == {"ort": True, "uhrzeit": True, "puls": False}      # ohne Fix: puls True
    assert netzprivat._sauber({}) == {"ort": True, "uhrzeit": True, "puls": True}       # Knoten: nur Freigabe
    netzprivat.fahrer_setzen(db, ua, {"ort": True, "uhrzeit": True}, beim_ja=True)
    db.refresh(ua)
    assert netzprivat.fahrer(ua)["puls"] is False and register.letzter(db, a, "netz:puls").wert == "widerrufen"
    assert register.letzter(db, a, "netz:ort").wert == "erteilt"
    r = client.put("/api/fed/netz-privat", headers=hb, json={"ort": True, "uhrzeit": True, "puls": True, "beim_ja": True})
    assert r.status_code == 200, r.text
    ub = db.get(models.User, b)
    db.refresh(ub)
    assert netzprivat.fahrer(ub)["puls"] is True and register.letzter(db, b, "netz:puls").wert == "erteilt"
    if netzprivat.knoten(db)["puls"]:
        assert netzprivat.wirksam(ub)["puls"] is True and netzprivat.wirksam(ua)["puls"] is False
