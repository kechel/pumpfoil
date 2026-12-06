"""Einrichtung schreibend, Datenschutz-Vorlage, Weiterleitung (Verteiler -> Heimat) — 20.11.2026."""
import json

import pytest

from fed_hilfe import PARTNER, _konto, fed  # noqa: F401


@pytest.fixture(autouse=True)
def _aufraeumen():
    yield
    from app.db import SessionLocal
    from app.federation.auftritt import InstEinstellung
    db = SessionLocal()
    db.query(InstEinstellung).filter(InstEinstellung.schluessel.in_(("fed_verteiler", "fed_weiterleitung_annehmen"))).delete(
        synchronize_session=False)
    db.commit()
    db.close()


def _admin(client, mail):
    from app import models
    from app.db import SessionLocal
    uid, h = _konto(client, mail, mail.split("@")[0])
    db = SessionLocal()
    db.get(models.User, uid).is_admin = True
    db.commit()
    db.close()
    return uid, h


def test_einrichtung_schreiben(client, fed, tmp_path, monkeypatch):
    from app.federation import einrichtung
    monkeypatch.setenv("FED_EINRICHTUNG_DATEI", str(tmp_path / "einrichtung.env"))
    _uid, h = _admin(client, "einr-admin@b.de")
    r = client.put("/api/fed/admin/einrichtung", headers=h,
                   json={"werte": {"SMTP_HOST": "mail.beispiel.test", "SMTP_PASS": "geheim123", "OAUTH_GOOGLE_CLIENT_SECRET": "x"}})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["neustart_noetig"] is True
    felder = {f["name"]: f for b in d["bereiche"] for f in b.get("felder", [])}
    assert felder["SMTP_HOST"]["wert"] == "mail.beispiel.test" and felder["SMTP_HOST"]["wartet"]
    assert felder["SMTP_PASS"]["wert"] is None and felder["SMTP_PASS"]["gesetzt"] and felder["SMTP_PASS"]["geheim"]
    assert "geheim123" not in r.text                                   # nie zurueck
    datei = (tmp_path / "einrichtung.env").read_text()
    assert "SMTP_PASS=geheim123" in datei and oct((tmp_path / "einrichtung.env").stat().st_mode)[-3:] == "600"
    # nur bekannte Namen, keine JWT/Token-Schluessel, keine Zeilenumbrueche
    assert client.put("/api/fed/admin/einrichtung", headers=h, json={"werte": {"PATH": "/x"}}).status_code == 400
    assert client.put("/api/fed/admin/einrichtung", headers=h, json={"werte": {"JWT_SECRET": "x"}}).status_code == 400
    assert client.put("/api/fed/admin/einrichtung", headers=h, json={"werte": {"SMTP_HOST": "a\nB=1"}}).status_code == 400
    # leer = entfernen
    client.put("/api/fed/admin/einrichtung", headers=h, json={"werte": {"SMTP_HOST": ""}})
    assert "SMTP_HOST" not in einrichtung.datei_lesen()
    # Weiterleitungs-Adressen zum Eintragen beim Anbieter
    b = {x["bereich"]: x for x in client.get("/api/fed/admin/einrichtung", headers=h).json()["bereiche"]}
    assert b["Login Google"]["redirect"].endswith("/api/auth/oauth/google/callback")
    assert b["Garmin Connect"]["redirect"].endswith("/api/integrations/garmin/callback")
    assert b["Datenschutz"]["status"] in ("fehlt", "teil", "ok")
    # Nicht-Admins nie
    _u, h2 = _konto(client, "einr-nutzer@b.de", "EinrNutzer")
    assert client.get("/api/fed/admin/einrichtung", headers=h2).status_code in (401, 403)


def test_datenschutz_vorlage_je_einstellung(client, fed):
    from app.federation import weiterleitung
    _uid, h = _admin(client, "ds-admin@b.de")
    t = client.get("/api/fed/admin/datenschutz-vorlage.md", headers=h).text
    assert "Stufe 1: Bestenlisten" in t and "weltweiten Ranglisten" in t and "Stufe 2: zusaetzlich" in t and "(wir als Verteiler)" not in t
    assert "ueber einen anderen Knoten zu uns" not in t                    # annehmen: Vorgabe AUS (stillgelegt)
    weiterleitung.schalter_setzen(fed["db"], weiterleitung.SCHALTER_VERTEILER, True, 1)
    t = client.get("/api/fed/admin/datenschutz-vorlage.md", headers=h).text
    assert "(wir als Verteiler)" in t


def _gast(client, fed, remote="501"):
    """Gast-Konto eines Fahrers der Partner-Instanz (wie nach der Anmeldung ueber die Heimat) + Token."""
    from app.federation import anmeldung
    from app.security import create_access_token
    u = anmeldung.schatten_konto(fed["db"], fed["partner"], remote, "Gast Fahrer", "DE", None)
    fed["db"].commit()
    return u, {"Authorization": f"Bearer {create_access_token(u.id)}"}


def test_gast_sperre_und_zustimmung(client, fed):
    from app.federation import weiterleitung
    u, h = _gast(client, fed)
    assert client.post("/api/devices/pairing-code", headers=h).status_code == 403          # gesperrt wie bisher
    assert client.put("/api/fed/weiterleitung", headers=h, json={"an": True}).status_code == 409   # kein Verteiler
    weiterleitung.schalter_setzen(fed["db"], weiterleitung.SCHALTER_VERTEILER, True, 1)
    assert client.get("/api/fed/weiterleitung", headers=h).json() == {"verteiler": True, "gast": True,
                                                                      "heimat": PARTNER, "weiterleitung": False}
    assert client.put("/api/fed/weiterleitung", headers=h, json={"an": True}).json() == {"weiterleitung": True}
    assert client.post("/api/devices/pairing-code", headers=h).status_code == 200          # jetzt erlaubt
    _x, h2 = _konto(client, "kein-gast@b.de", "KeinGast")
    assert client.put("/api/fed/weiterleitung", headers=h2, json={"an": True}).status_code == 400


def test_weiterleitung_abliefern_und_annehmen(client, fed, monkeypatch):
    """Verteiler liefert die fertige Session eines Gasts an dessen Heimat; die Heimat legt sie beim richtigen Konto an,
    der Verteiler loescht seine Kopie. Ein Prozess, beide Rollen: der signierte Aufruf geht direkt an annehmen()."""
    from app import models, storage
    from app.federation import signatur, weiterleitung
    from datetime import datetime, timedelta, timezone
    db, p = fed["db"], fed["partner"]
    heimat_uid, _h = _konto(client, "wl-heimat@b.de", "WlHeimat")           # das Konto „bei der Heimat"
    u, h = _gast(client, fed, remote=str(heimat_uid))
    weiterleitung.schalter_setzen(db, weiterleitung.SCHALTER_VERTEILER, True, 1)
    weiterleitung.schalter_setzen(db, weiterleitung.SCHALTER_ANNEHMEN, True, 1)
    client.put("/api/fed/weiterleitung", headers=h, json={"an": True})
    jetzt = datetime.now(timezone.utc)
    s = models.Session(user_id=u.id, session_uuid="wl-1", started_at=jetzt - timedelta(hours=1), ended_at=jetzt,
                       status="analyzed", sport_class="pumpfoil")
    db.add(s)
    db.commit()
    d = storage.ensure_session_dir("wl-1")
    (d / "meta.json").write_text(json.dumps({"x": 1}))
    gesendet = {}

    class Antwort:
        def __init__(self, code, j):
            self.status_code, self._j, self.text = code, j, json.dumps(j)

        def json(self):
            return self._j

    def anfrage(partner, methode, pfad, body, timeout=0):
        j = json.loads(body)
        gesendet.update(j)
        j["block"]["heimat"] = partner.instanz                                  # aus Sicht der Heimat: Absender = Partner
        j["block"]["zeile"]["session_uuid"] = "wl-1-heimat"                     # ein Prozess: sonst Kollision mit der Kopie
        try:
            return Antwort(200, weiterleitung.annehmen(db, partner, j))
        except Exception as exc:  # noqa: BLE001
            return Antwort(getattr(exc, "status_code", 500), {"detail": str(exc)})
    monkeypatch.setattr(signatur, "anfrage", anfrage)
    db.expire_all()                                   # Zustimmung kam ueber die API (andere DB-Sitzung)
    assert weiterleitung.abliefern(db) == 1, (gesendet.get("nutzer"), weiterleitung._kandidaten(db))
    assert gesendet["nutzer"] == str(heimat_uid) and "meta.json" in gesendet["block"]["dateien"]
    neu = db.query(models.Session).filter_by(session_uuid="wl-1-heimat").one()
    assert neu.user_id == heimat_uid
    assert db.query(models.Session).filter_by(session_uuid="wl-1").first() is None           # Kopie beim Verteiler weg
    assert not storage.session_dir("wl-1").exists()
    # Heimat lehnt ab (Schalter aus) -> Session bleibt beim Verteiler, wird gemerkt und nicht in jedem Takt neu versucht
    weiterleitung.schalter_setzen(db, weiterleitung.SCHALTER_ANNEHMEN, False, 1)
    db.add(models.Session(user_id=u.id, session_uuid="wl-2", started_at=jetzt - timedelta(hours=1), ended_at=jetzt,
                          status="analyzed", sport_class="pumpfoil"))
    db.commit()
    assert weiterleitung.abliefern(db) == 0
    assert db.query(models.Session).filter_by(session_uuid="wl-2").first() is not None
    assert db.query(weiterleitung.FedWeiterleitungAbgelehnt).count() == 1
    assert weiterleitung.abliefern(db) == 0 and len(weiterleitung._kandidaten(db)) == 0


def test_gast_anmeldung_abschaltbar(client, fed, monkeypatch):
    """Vorgabe AUS (ohne FED_GAST_VORGABE), je Richtung schaltbar, je Partner ueberschreibbar; Login zeigt nur Erlaubtes."""
    from app.federation import anmeldung
    from app.federation.auftritt import InstEinstellung
    monkeypatch.delenv("FED_GAST_VORGABE", raising=False)
    db, p = fed["db"], fed["partner"]
    db.query(InstEinstellung).filter(InstEinstellung.schluessel.in_(("fed_gast_rein", "fed_gast_raus"))).delete(
        synchronize_session=False)
    p.gast_anmeldung = None
    db.commit()
    try:
        assert not anmeldung.erlaubt(db, p, "rein") and not anmeldung.erlaubt(db, p, "raus")
        assert client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False).status_code == 403
        assert client.get("/api/fed/heimaten").json() == []
        _uid, h = _admin(client, "gast-admin@b.de")
        assert client.put("/api/fed/admin/gast", headers=h, json={"rein": True}).json() == {"rein": True, "raus": False}
        assert client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False).status_code == 303
        assert [x["instanz"] for x in client.get("/api/fed/heimaten").json()] == [PARTNER]
        # je Partner: nein schlaegt die Vorgabe
        assert client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"gast_anmeldung": False}).status_code == 200
        db.expire_all()
        assert client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False).status_code == 403
        # raus: Bestaetigen fuer unsere Fahrer
        _u, hu = _konto(client, "gast-raus@b.de", "GastRaus")
        r = client.post("/api/fed/anmelden/bestaetigen", headers=hu, json={"ziel": PARTNER, "state": "x" * 20})
        assert r.status_code == 403
        client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"gast_anmeldung": True})
        r = client.post("/api/fed/anmelden/bestaetigen", headers=hu, json={"ziel": PARTNER, "state": "x" * 20})
        assert r.status_code == 200 and "bestaetigung=" in r.json()["weiter"]
    finally:
        db.query(InstEinstellung).filter(InstEinstellung.schluessel.in_(("fed_gast_rein", "fed_gast_raus"))).delete(
            synchronize_session=False)
        p.gast_anmeldung = None
        db.commit()


def test_a12_gast_sperre_uhr_integrationen_transfer_geraet(client, fed):
    """Review A12 (01.12.2026): Gaeste koppeln auch ueber /api/fed/uhr/koppeln keine Uhr, verknuepfen keine Hersteller-
    Konten (Start und Abschluss, auch ohne Anmeldung per state), nehmen keine Uebertragung an, und eine Uhr eines Gasts
    laedt per X-Device-Token nicht hoch. Normale Konten und Hersteller-Webhooks sind nicht betroffen."""
    import pytest as _pt
    from fastapi import HTTPException
    from app import models
    from app.api import strava
    from app.federation import uhr_kopplung
    from app.security import new_token, token_hash
    db = fed["db"]
    u, h = _gast(client, fed, remote="512")
    _n, hn = _konto(client, "a12-normal@b.de", "A12Normal")

    def gast_403(r):
        return r.status_code == 403 and "Gast-Konto" in r.text

    assert gast_403(client.post("/api/fed/uhr/koppeln", headers=h, json={"code": "ABC234"}))
    assert not gast_403(client.post("/api/fed/uhr/koppeln", headers=hn, json={"code": "ABC234"}))
    with _pt.raises(HTTPException) as e:                                  # auch direkt (REST-Weg)
        uhr_kopplung.koppeln(db, u, "ABC234")
    assert e.value.status_code == 403
    # Kontoverknuepfungen: Start, Abschluss mit Anmeldung, Abschluss ohne Anmeldung (state im Body)
    assert gast_403(client.get("/api/integrations/strava/connect", headers=h))
    assert not gast_403(client.get("/api/integrations/strava/connect", headers=hn))
    assert gast_403(client.post("/api/integrations/strava/abschliessen", headers=h, json={"code": "x"}))
    assert gast_403(client.post("/api/integrations/strava/abschliessen-bestaetigt",
                                json={"code": "x", "state": strava._state_for(u.id) + "~app"}))
    r = client.post("/api/integrations/strava/abschliessen-bestaetigt", json={"code": None, "state": strava._state_for(_n)})
    assert not gast_403(r) and r.status_code != 422, r.text           # Body kommt unversehrt bei der Route an
    assert client.get("/api/integrations/strava/status", headers=h).status_code == 200   # lesen/trennen bleibt offen
    assert not gast_403(client.post("/api/integrations/polar/webhook", content=b"{}"))  # Webhook ohne Nutzer
    # Uebertragung annehmen
    assert gast_403(client.post("/api/transfers/999999/accept", headers=h))
    assert not gast_403(client.post("/api/transfers/999999/accept", headers=hn))
    # Uhr eines Gasts (z. B. vor der Sperre gekoppelt) laedt per Geraete-Token nicht hoch
    roh, roh_n = new_token(), new_token()
    db.add(models.DeviceToken(token=token_hash(roh), user_id=u.id, label="a12-gast"))
    db.add(models.DeviceToken(token=token_hash(roh_n), user_id=_n, label="a12-normal"))
    db.commit()
    assert gast_403(client.post("/api/ingest/session", headers={"X-Device-Token": roh}, json={}))
    assert not gast_403(client.post("/api/ingest/session", headers={"X-Device-Token": roh_n}, json={}))


def test_a20_datenschutz_vorlage_stand_0112(client, fed):
    """Review A20 (01.12.2026): Vorlage auf dem Zielbild — drei Wahlmoeglichkeiten, Foil/Bildunterschrift immer, nur Ort
    und Startzeit einschraenkbar (volle Stunde), Puls Teil der Details nur mit Knoten-Haken, Stufe 2 = automatisch bei
    federationsweiten Events, knoten-lokale Events nicht im Netz; alte Aussagen weg; Knoten-Sperren im Text."""
    from app.federation import netzprivat
    from app.federation.auftritt import InstEinstellung
    _uid, h = _admin(client, "a20-admin@b.de")
    db = fed["db"]
    vorher = db.get(InstEinstellung, netzprivat.SCHLUESSEL)
    vorher = vorher.wert_json if vorher is not None else None
    try:
        netzprivat.knoten_setzen(db, 0, {"ort": True, "uhrzeit": True, "puls": True})
        db.commit()
        t = client.get("/api/fed/admin/datenschutz-vorlage.md", headers=h).text
        for soll in ("nicht teilnehmen", "immer die Ausruestung (Foil, Stabilisator, Mast, Brett) und die Bildunterschrift", "volle Stunde",
                     "automatisch dabei", "gehen nicht ins Netz",
                     # 01.12.2026 (Runde J, Punkt 11): Puls nur ausdruecklich, Vorgabe aus
                     "Dein Puls je Spurpunkt geht nur mit, wenn du ihn", "ist dort nicht vorausgewaehlt",
                     "Vorgabe: Ort und Startzeit an, Puls aus",
                     "Stufen 3 und 4) waehlst du nicht selbst", "nicht liken, kommentieren"):
            assert soll in t, soll
        for alt in ("nur, wenn du\n  sie in den Federation-Einstellungen", "Startzeit auf die volle Stunde)",
                    "nie netzweit", "Einwilligung je Partner", "Ausruestung. ", "Vorgabe ist an"):
            assert alt not in t, alt
        netzprivat.knoten_setzen(db, 0, {"ort": False, "uhrzeit": False, "puls": False})
        db.commit()
        t = client.get("/api/fed/admin/datenschutz-vorlage.md", headers=h).text
        assert "Puls gibt dieser Knoten nicht ins Netz" in t and "Ort und Spot gibt dieser Knoten grundsaetzlich nicht" in t
        assert "genaue Startzeit gibt dieser Knoten grundsaetzlich nicht" in t
        assert "Puls gibt dieser Knoten grundsaetzlich nicht ins Netz (hier kannst du dafuer nicht einwilligen)" in t
    finally:
        if vorher is None:
            db.query(InstEinstellung).filter_by(schluessel=netzprivat.SCHLUESSEL).delete()
        else:
            db.get(InstEinstellung, netzprivat.SCHLUESSEL).wert_json = vorher
        db.commit()
        netzprivat._CACHE.update(t=0.0, wert=None)
