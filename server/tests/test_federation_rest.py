"""REST-Schnittstelle Stufe 1 (AUFTRAG-6): Schluessel, REST-Fahrer, Upload, Netz-Eintrag, Zustimmungen, ETag."""
import datetime as _dt_ab
_AB2000 = _dt_ab.date(2000, 1, 1)   # Stichtag (stichtag.py): Test-Partner beidseitig bestaetigt, ohne Grenze
import math
from datetime import datetime, timedelta, timezone

import pytest


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)


BASIS = "/api/fed/rest/v1"


@pytest.fixture
def rest(client, tmp_path, monkeypatch):
    """Federation an (hier.test), ein Anbieter mit Schluessel."""
    from app.db import SessionLocal
    from app.federation import konfig, rest as R
    monkeypatch.setenv("FED_INSTANZ", "hier.test")
    monkeypatch.setenv("FED_SCHLUESSEL", str(tmp_path / "k.pem"))
    monkeypatch.setenv("FED_ANSTOSS", "0")
    monkeypatch.setenv("FED_DM_SOFORT", "0")
    konfig.privat.cache_clear()
    konfig.schluessel_erzeugen()
    # Seit 21.11.2026 geht ohne „Ja … weltweite Ranglisten" nichts raus; die Tests hier pruefen den REST-Weg und gehen vom
    # Teilen aus (die Regel selbst: test_federation.py test_ja_*, der Widerruf hier: test_einwilligung_register_*)
    from app.federation import jugend
    monkeypatch.setattr(jugend, "ohne_ja_ids", lambda db: set())
    monkeypatch.setattr(jugend, "hat_ja", lambda u: True)
    db = SessionLocal()
    for m in (R.FedRestSession, R.FedRestFahrer, R.FedRestSchluessel, R.FedRestAnbieter):
        db.query(m).delete()
    db.commit()
    a = R.anbieter_anlegen(db, "Testplattform")
    k = R.schluessel_anlegen(db, a)
    b = R.anbieter_anlegen(db, "Andere")
    k2 = R.schluessel_anlegen(db, b)
    db.commit()
    yield {"db": db, "h": {"Authorization": f"Bearer {k}"}, "h2": {"Authorization": f"Bearer {k2}"}, "anbieter": a}
    # Aufraeumen: REST-Fahrer samt Sessions loeschen — sonst halten ihre Laeufe in spaeteren Tests Community-Rekorde
    # (test_ortverbergen_ausgaenge erwartet den Rekord bei seiner eigenen Session).
    from app import loeschung, models
    from app.api.sessions import _geocode_arbeiter
    _geocode_arbeiter().submit(lambda: None).result(timeout=30)      # Hintergrund-Ort fertig, bevor geloescht wird
    db.rollback()
    for (uid,) in db.query(R.FedRestFahrer.user_id).all():
        u = db.get(models.User, uid)
        if u is not None:
            loeschung.konto_loeschen(db, u)
    from app.api import community
    community._rec_cache.clear()          # Rekorde/Bestenlisten der Test-Fahrer nicht in spaetere Tests tragen
    R._LISTEN_CACHE.clear()
    db.close()
    konfig.privat.cache_clear()


def gpx(start: datetime, laeufe: int = 4) -> bytes:
    """Synthetische Pumpfoil-Fahrt: je Lauf 40 s mit ~4,5 m/s, dazwischen 30 s Stillstand (1 Hz)."""
    lat, lon = 54.3, 10.1
    pkt, t = [], start
    richtung = 0.0
    for _ in range(laeufe):
        for _ in range(30):                      # Stillstand
            pkt.append((t, lat, lon)); t += timedelta(seconds=1)
        for i in range(40):                      # Lauf, leicht kurvig
            richtung += 0.05
            lat += 4.5 * math.cos(richtung) / 111_320
            lon += 4.5 * math.sin(richtung) / (111_320 * math.cos(math.radians(lat)))
            pkt.append((t, lat, lon)); t += timedelta(seconds=1)
    pts = "".join(f'<trkpt lat="{la:.7f}" lon="{lo:.7f}"><time>{tt.strftime("%Y-%m-%dT%H:%M:%SZ")}</time></trkpt>'
                  for tt, la, lo in pkt)
    return (f'<?xml version="1.0"?><gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
            f'<trk><type>pumpfoil</type><trkseg>{pts}</trkseg></trk></gpx>').encode()


def _hoch(client, h, eid, start, fremd_id=None, warten=60):
    data = {"warten": str(warten), **({"fremd_id": fremd_id} if fremd_id else {})}
    return client.post(f"{BASIS}/fahrer/{eid}/sessions", headers=h, data=data,
                       files={"datei": ("fahrt.gpx", gpx(start), "application/gpx+xml")})


def _s(r):
    """Session aus der Upload-Antwort (mit warten fertig ausgewertet)."""
    assert r.status_code == 200, r.text
    return r.json()["session"]


def test_schluessel_pruefen_und_rotieren(client, rest):
    from app.federation import rest as R
    assert client.get(f"{BASIS}/info").status_code == 401
    assert client.get(f"{BASIS}/info", headers={"Authorization": "Bearer pfk_xx_falsch"}).status_code == 401
    r = client.get(f"{BASIS}/info", headers=rest["h"])
    assert r.status_code == 200 and r.json()["anbieter"] == "Testplattform" and "gpx" in r.json()["formate"]
    db = rest["db"]
    zweiter = R.schluessel_anlegen(db, rest["anbieter"])
    db.commit()
    assert client.get(f"{BASIS}/info", headers=rest["h"]).status_code == 200      # beide gueltig
    R.schluessel_anlegen(db, rest["anbieter"])                                     # dritter -> aeltester faellt weg
    db.commit()
    assert client.get(f"{BASIS}/info", headers=rest["h"]).status_code == 401
    assert client.get(f"{BASIS}/info", headers={"Authorization": f"Bearer {zweiter}"}).status_code == 200


def test_fahrer_ohne_login_und_getrennt_je_anbieter(client, rest):
    r = client.put(f"{BASIS}/fahrer/abc-1", headers=rest["h"], json={"name": "Rest Fahrer", "land": "de"})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["land"] == "DE" and f["netzweit"] is False and f["sessions"] == 0
    from app import models
    u = rest["db"].get(models.User, f["fahrer_id"])
    assert u.email.endswith("@rest.pumpfoil.org")          # stumme Platzhalter-Domain (bis 21.11.2026 @rest.invalid)
    # kein Login moeglich (niemand kennt das Passwort, die Adresse ist nicht zustellbar)
    assert client.post("/api/auth/login", json={"email": u.email, "password": ""}).status_code in (400, 401, 422)
    # anderer Anbieter sieht den Fahrer nicht
    assert client.get(f"{BASIS}/fahrer/abc-1", headers=rest["h2"]).status_code == 404
    # Aendern = derselbe Fahrer
    r2 = client.put(f"{BASIS}/fahrer/abc-1", headers=rest["h"], json={"name": "Neu"})
    assert r2.json()["fahrer_id"] == f["fahrer_id"] and r2.json()["name"] == "Neu"


def test_upload_auswertung_netz_und_idempotent(client, rest):
    from app.federation.stufe1 import ERLAUBT
    client.put(f"{BASIS}/fahrer/f1", headers=rest["h"], json={"name": "Upload Test"})
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)
    r = _hoch(client, rest["h"], "f1", start, fremd_id="plattform-77")
    assert r.json()["neu"] is True and r.json()["status"] == "fertig"
    s = _s(r)
    assert s["status"] == "analyzed" and s["fremd_id"] == "plattform-77"
    assert (s["laeufe"] or 0) >= 1, s
    netz = s["netz"]
    assert netz is not None and set(netz) <= ERLAUBT["session"]
    assert netz["netzweit"] is False and netz["ort"] is None and netz["spot"] is None    # ohne Spot in der Aufnahme
    assert not netz["start"].endswith(":00:00Z")    # Netz-Privatsphaere Vorgabe an (01.12.2026): genaue Uhrzeit
    # gleiche fremd_id -> dieselbe Session, kein zweiter Import
    r2 = _hoch(client, rest["h"], "f1", start, fremd_id="plattform-77")
    assert _s(r2)["id"] == s["id"] and r2.json()["neu"] is False
    assert len(client.get(f"{BASIS}/fahrer/f1/sessions", headers=rest["h"]).json()) == 1
    # fremder Anbieter kommt nicht an die Session
    assert client.get(f"{BASIS}/sessions/{s['id']}", headers=rest["h2"]).status_code == 404
    # Netz-Abfrage kennt sie lokal
    assert client.get(f"{BASIS}/netz/session/{s['session_uuid']}", headers=rest["h"]).json() == {"bekannt": True, "lokal": True}


def test_einwilligung_register_widerruf_und_wieder_ja(client, rest, monkeypatch):
    from app.federation.register import FedEinwilligung
    client.put(f"{BASIS}/fahrer/f2", headers=rest["h"], json={"name": "Zustimmung"})
    s = _s(_hoch(client, rest["h"], "f2", datetime.now(timezone.utc) - timedelta(hours=5)))
    from app.federation.register import FASSUNGEN
    # 01.12.2026 (Review A8): eine veraltete/erfundene Textfassung wird abgelehnt (wie bei den Teams)
    r = client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"],
                    json={"art": "netzweit", "wert": "erteilt", "zeitpunkt": "2026-11-19T10:00:00Z", "textfassung": "t1"})
    assert r.status_code == 409 and FASSUNGEN["netzweit"] in r.json()["detail"]
    r = client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"],
                    json={"art": "netzweit", "wert": "erteilt", "zeitpunkt": "2026-11-19T10:00:00Z",
                          "textfassung": FASSUNGEN["netzweit"]})
    assert r.status_code == 200 and r.json()["netzweit"] is True
    assert client.get(f"{BASIS}/sessions/{s['id']}", headers=rest["h"]).json()["netz"]["netzweit"] is True
    client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"], json={"art": "netz:ort", "wert": "erteilt"})
    e = rest["db"].query(FedEinwilligung).filter_by(user_id=r.json()["fahrer_id"]).order_by(FedEinwilligung.id).all()
    # 01.12.2026: das erste Ja haelt die Netz-Privatsphaere je Feld ausdruecklich fest (wie der Web-Zustimmungsdialog)
    assert [x.art for x in e] == ["netzweit", "netz:ort", "netz:uhrzeit", "netz:puls", "netz:fahrtbild", "netz:ort"]
    assert all(x.weg == "rest" for x in e) and '"beim_ja": true' in e[1].details_json
    assert e[0].textfassung == FASSUNGEN["netzweit"] and "Testplattform" in e[0].details_json
    assert all('"ip"' not in (x.details_json or "") for x in e)            # keine IP im Register (Review A1)
    # Widerruf des Ja (seit 21.11.2026 der einzige Weg raus; den Widerspruch gibt es nicht mehr) und wieder zurueck
    w = client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "widerrufen"})
    assert w.status_code == 200 and w.json()["netzweit"] is False and "widerspruch_stufe1" not in w.json()
    assert client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"],
                       json={"art": "widerspruch_stufe1", "wert": "erteilt"}).status_code == 400
    j = client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "erteilt"})
    assert j.status_code == 429 and j.json()["detail"].startswith("erneut_ab:")     # erneutes Ja erst nach 1 h
    from app.federation import register as _reg
    monkeypatch.setattr(_reg, "NEU_JA_SPERRE_S", 0)
    j = client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "erteilt"})
    assert j.status_code == 200 and j.json()["netzweit"] is True
    assert [x.wert for x in rest["db"].query(FedEinwilligung).filter_by(user_id=r.json()["fahrer_id"], art="netzweit")
            .order_by(FedEinwilligung.id)] == ["erteilt", "widerrufen", "erteilt"]
    assert client.post(f"{BASIS}/fahrer/f2/einwilligung", headers=rest["h"],
                       json={"art": "gibtsnicht", "wert": "erteilt"}).status_code == 400


def test_bestenlisten_etag_und_loeschen(client, rest):
    client.put(f"{BASIS}/fahrer/f3", headers=rest["h"], json={"name": "Bestenliste"})
    s = _s(_hoch(client, rest["h"], "f3", datetime.now(timezone.utc) - timedelta(hours=2)))
    r = client.get(f"{BASIS}/bestenlisten?period=all&sport=all", headers=rest["h"])
    assert r.status_code == 200 and r.headers.get("ETag")
    assert client.get(f"{BASIS}/bestenlisten?period=all&sport=all",
                      headers={**rest["h"], "If-None-Match": r.headers["ETag"]}).status_code == 304
    assert client.get(f"{BASIS}/rekorde?sport=pumpfoil", headers=rest["h"]).status_code == 200
    assert client.get(f"{BASIS}/bestenlisten?period=quatsch", headers=rest["h"]).status_code == 400
    assert client.delete(f"{BASIS}/sessions/{s['id']}", headers=rest["h"]).json() == {"geloescht": True}
    assert client.get(f"{BASIS}/sessions/{s['id']}", headers=rest["h"]).status_code == 404
    assert client.delete(f"{BASIS}/fahrer/f3", headers=rest["h"]).json() == {"geloescht": True}
    assert client.get(f"{BASIS}/fahrer/f3", headers=rest["h"]).status_code == 404


def test_upload_im_hintergrund_und_fehler(client, rest):
    import time
    client.put(f"{BASIS}/fahrer/f4", headers=rest["h"], json={"name": "Async"})
    r = _hoch(client, rest["h"], "f4", datetime.now(timezone.utc) - timedelta(hours=7), warten=0)
    assert r.status_code in (200, 202), r.text
    uid = r.json()["upload_id"]
    for _ in range(120):
        st = client.get(f"{BASIS}/uploads/{uid}", headers=rest["h"])
        if st.status_code == 200:
            break
        time.sleep(0.5)
    assert st.json()["status"] == "fertig" and st.json()["session"]["laeufe"] >= 1
    assert client.get(f"{BASIS}/uploads/{uid}", headers=rest["h2"]).status_code == 404     # fremder Anbieter
    # kaputte Datei -> Fehler im Auftrag, kein 500 ohne Grund
    kaputt = client.post(f"{BASIS}/fahrer/f4/sessions", headers=rest["h"], data={"warten": "30"},
                         files={"datei": ("x.fit", b"\x00kein fit", "application/octet-stream")})
    assert kaputt.status_code == 422 and kaputt.json()["status"] == "fehler" and kaputt.json()["fehler"]


def test_gleicher_name_wird_durchnummeriert(client, rest):
    a = client.put(f"{BASIS}/fahrer/n1", headers=rest["h"], json={"name": "Doppelt"}).json()
    b = client.put(f"{BASIS}/fahrer/n2", headers=rest["h2"], json={"name": "Doppelt"})
    assert b.status_code == 200 and b.json()["name"] != a["name"] and b.json()["name"].startswith("Doppelt")


def test_kopflos_nur_admins_und_api(client, rest, monkeypatch):
    """FED_HEADLESS=1: Federation/REST/Health offen, Registrierung zu, sonstige /api nur fuer Admins; Master-Token."""
    import secrets
    from app import models
    from app.security import create_access_token, hash_password
    monkeypatch.setenv("FED_HEADLESS", "1")
    master = secrets.token_urlsafe(40)
    monkeypatch.setenv("FED_REST_MASTER", master)
    assert client.get("/api/health").status_code == 200
    assert client.get(f"{BASIS}/info", headers={"Authorization": f"Bearer {master}"}).json()["anbieter"] == "Betreiber"
    assert client.get(f"{BASIS}/info", headers={"Authorization": f"Bearer {master[:-1]}x"}).status_code == 401
    assert client.post("/api/auth/register", json={"email": "neu@x.de", "password": "geheim1234"}).status_code == 403
    assert client.get("/api/community/stats").status_code == 401
    assert client.get("/api/inst/auftritt").status_code == 200      # 27.11.2026: Logo/Farben auch kopflos
    db = rest["db"]
    def konto(admin):
        u = models.User(email=f"k-{secrets.token_hex(4)}@x.de", password_hash=hash_password("pw123456"),
                        display_name=f"K{secrets.token_hex(3)}", is_admin=admin)
        db.add(u); db.commit()
        return {"Authorization": f"Bearer {create_access_token(u.id)}"}, u
    h_admin, ua = konto(True)
    h_nutzer, un = konto(False)
    assert client.get("/api/auth/me", headers=h_admin).status_code == 200
    assert client.get("/api/auth/me", headers=h_nutzer).status_code == 401
    assert client.post("/api/auth/login", json={"email": ua.email, "password": "pw123456"}).status_code == 200
    # Stufe 1: keine Links auf Seiten, die es nicht gibt
    client.put(f"{BASIS}/fahrer/k1", headers={"Authorization": f"Bearer {master}"}, json={"name": "Kopflos"})
    s = _s(_hoch(client, {"Authorization": f"Bearer {master}"}, "k1", datetime.now(timezone.utc) - timedelta(hours=9)))
    assert s["netz"]["url"] is None
    for u in (ua, un):
        db.delete(db.get(models.User, u.id))
    db.commit()


def test_herkunft_erkennung_anbieter_im_netz(client, rest):
    from app.federation import stufe1
    from app import models
    client.put(f"{BASIS}/fahrer/h1", headers=rest["h"], json={"name": "Herkunft"})
    s = _s(_hoch(client, rest["h"], "h1", datetime.now(timezone.utc) - timedelta(hours=11)))
    assert s["netz"]["herkunft"] == "rest" and s["netz"]["erkennung"]
    u = rest["db"].query(models.Session).get(s["id"]).user_id
    _sess, nutzer = stufe1.aktueller_stand(rest["db"], nur_nutzer={u})
    assert nutzer[_fk(u)]["anbieter"] == "Testplattform"
    assert stufe1.herkunft("fit-abc", False) == "datei" and stufe1.herkunft("garmin-1", False) == "verknuepfung"
    assert stufe1.herkunft("0123abcd", False) == "app" and stufe1.herkunft("merge-x", False) == "zusammengefuehrt"


def test_begrenzung_je_anbieter(client, rest):
    from app.federation import rest as R
    a = rest["anbieter"]
    a.max_anfragen_min = 3
    rest["db"].commit()
    R._DROSSEL.clear()
    codes = [client.get(f"{BASIS}/info", headers=rest["h"]).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    r = client.get(f"{BASIS}/info", headers=rest["h"])
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert client.get(f"{BASIS}/info", headers=rest["h2"]).status_code == 200      # anderer Anbieter unberuehrt
    a.max_anfragen_min = 600
    rest["db"].commit()
    R._DROSSEL.clear()


def test_admin_rest_seite(client, rest):
    import secrets
    from app import models
    from app.security import create_access_token
    db = rest["db"]
    adm = models.User(email=f"adm-{secrets.token_hex(3)}@x.de", password_hash="x", display_name=f"Adm{secrets.token_hex(2)}",
                      is_admin=True)
    nutz = models.User(email=f"nu-{secrets.token_hex(3)}@x.de", password_hash="x", display_name=f"Nu{secrets.token_hex(2)}")
    db.add_all([adm, nutz]); db.commit()
    ha = {"Authorization": f"Bearer {create_access_token(adm.id)}"}
    assert client.get("/api/fed/admin/rest-anbieter",
                      headers={"Authorization": f"Bearer {create_access_token(nutz.id)}"}).status_code == 403
    neu = client.post("/api/fed/admin/rest-anbieter", headers=ha, json={"name": "Neue Plattform", "tage": 30}).json()
    k1 = neu["schluessel"]
    assert client.get(f"{BASIS}/info", headers={"Authorization": f"Bearer {k1}"}).json()["anbieter"] == "Neue Plattform"
    aid = neu["anbieter"]["id"]
    k2 = client.post(f"/api/fed/admin/rest-anbieter/{aid}/schluessel", headers=ha, json={}).json()["schluessel"]
    liste = {a["name"]: a for a in client.get("/api/fed/admin/rest-anbieter", headers=ha).json()["anbieter"]}
    assert len([s for s in liste["Neue Plattform"]["schluessel"] if not s["widerrufen"]]) == 2
    praefix = k1.split("_")[1]
    assert client.delete(f"/api/fed/admin/rest-anbieter/schluessel/{praefix}", headers=ha).status_code == 200
    assert client.get(f"{BASIS}/info", headers={"Authorization": f"Bearer {k1}"}).status_code == 401
    assert client.patch(f"/api/fed/admin/rest-anbieter/{aid}", headers=ha, json={"aktiv": False}).json()["aktiv"] is False
    assert client.get(f"{BASIS}/info", headers={"Authorization": f"Bearer {k2}"}).status_code == 403
    assert client.post("/api/fed/admin/rest-anbieter", headers=ha, json={"name": "Betreiber"}).status_code == 400
    for u in (adm, nutz):
        db.delete(db.get(models.User, u.id))
    db.commit()


def test_api_doku(client, rest):
    r = client.get(f"{BASIS}/doku.md", headers=rest["h"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert "attachment" in r.headers["content-disposition"]
    t = r.text
    assert "hier.test" in t and "{instanz}" not in t and "{basis}" not in t and "A2A-Anweisung" in t
    assert client.get(f"{BASIS}/doku.md").status_code == 401
    # jeder Endpunkt der Schnittstelle steht in der Doku
    from app.federation import rest as R
    for route in R.router.routes:
        pfad = route.path.split("{")[0].rstrip("/")
        assert pfad in t, f"{route.path} fehlt in rest_doku.md"


def test_stufe2_ueber_rest(client, rest):
    import json as _json
    import secrets
    from app.federation.modelle import FedFremdSession, FedFreigabe, FedPartner
    from app.federation.register import FedEinwilligung
    db = rest["db"]
    p = db.query(FedPartner).filter_by(instanz="s2partner.test").first()
    if p is None:
        p = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="s2partner.test", basis_url="https://s2partner.test", schluessel="x" * 44, stufe_max=2)
        db.add(p); db.commit()
    client.put(f"{BASIS}/fahrer/z1", headers=rest["h"], json={"name": "Stufe Zwei"})
    s = _s(_hoch(client, rest["h"], "z1", datetime.now(timezone.utc) - timedelta(hours=13)))
    # (1) eigene Details immer
    d = client.get(f"{BASIS}/sessions/{s['id']}/details", headers=rest["h"]).json()
    from app.federation import kennung
    assert d["session_uuid"] == kennung.netz(s["id"]) and len(d["laeufe"]) >= 1 and "lauf_tempo" in d and "kurven" not in d
    assert client.get(f"{BASIS}/sessions/{s['id']}/details", headers=rest["h2"]).status_code == 404
    # (2) Freigaben: seit 01.12.2026 (Review A9) nur noch der Widerruf — Stufe 2 je Partner -> 400, `puls` ignoriert
    body = {"instanz": "s2partner.test", "stufe": 2, "puls": True, "textfassung": "stufe-1"}
    partner = {x["instanz"]: x for x in client.get(f"{BASIS}/netz/partner", headers=rest["h"]).json()}
    assert partner["s2partner.test"]["stufe2_moeglich"] is True
    r = client.put(f"{BASIS}/fahrer/z1/freigaben", headers=rest["h"], json=body)
    assert r.status_code == 400 and "netzweit" in r.json()["detail"]
    uid = client.get(f"{BASIS}/fahrer/z1", headers=rest["h"]).json()["fahrer_id"]
    assert db.query(FedFreigabe).filter_by(user_id=uid, partner_id=p.id).first() is None
    # Alt-Bestand (Stufe 2 + Puls je Partner von vor dem 01.12.): Widerruf mit Stufe 1 raeumt beides weg
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2, puls=True))
    for art in ("stufe:s2partner.test", "puls:s2partner.test"):
        db.add(FedEinwilligung(user_id=uid, art=art, wert="erteilt", zeit=datetime.now(timezone.utc), textfassung="alt", weg="rest"))
    db.commit()
    assert client.get(f"{BASIS}/fahrer/z1", headers=rest["h"]).json()["freigaben"][0]["puls"] is True
    r = client.put(f"{BASIS}/fahrer/z1/freigaben", headers=rest["h"], json={"instanz": "s2partner.test", "stufe": 1, "puls": True})
    assert r.status_code == 200 and r.json() == {"instanz": "s2partner.test", "stufe": 1, "puls": False}
    arten = [(e.art, e.wert) for e in db.query(FedEinwilligung).filter_by(user_id=uid).order_by(FedEinwilligung.id)][2:]
    assert sorted(arten) == [("puls:s2partner.test", "widerrufen"), ("stufe:s2partner.test", "widerrufen")], arten
    assert client.put(f"{BASIS}/fahrer/z1/freigaben", headers=rest["h"], json={"instanz": "gibtsnicht.test", "stufe": 1}).status_code == 404
    # (3) Details eines Partner-Fahrers
    uuid_ = "s2-" + secrets.token_hex(6)
    db.add(FedFremdSession(partner_id=p.id, session_uuid=uuid_, remote_user_id="7", stufe=2, daten_json="{}",
                           details_json=_json.dumps({"session_uuid": uuid_, "laeufe": [{"dauer_s": 30}], "geheim": 1})))
    db.commit()
    dd = client.get(f"{BASIS}/netz/session/{uuid_}/details", headers=rest["h"]).json()
    assert dd["heimat"] == "s2partner.test" and dd["laeufe"] == [{"dauer_s": 30}] and "geheim" not in dd
    assert client.get(f"{BASIS}/netz/session/gibtsnicht/details", headers=rest["h"]).status_code == 404
    db.query(FedFremdSession).filter_by(session_uuid=uuid_).delete(); db.commit()


def test_ereignisse_und_webhook(client, rest, monkeypatch):
    """Upload -> upload.fertig nur fuer den eigenen Anbieter; Webhook: HMAC-signierter Anstoss mit der hoechsten ID."""
    import httpx
    from app.federation import ereignisse as E
    E._ANBIETER_DA[0] = 0.0
    monkeypatch.setenv("FED_WEBHOOK_INTERN_OK", "1")
    gesendet = []

    class Antwort:
        status_code = 200
    monkeypatch.setattr(httpx, "post", lambda url, content, timeout, headers, **k: gesendet.append((url, content, headers)) or Antwort())
    assert client.put(f"{BASIS}/webhook", headers=rest["h"], json={"url": "ftp://example.org/hook"}).status_code == 400
    w = client.put(f"{BASIS}/webhook", headers=rest["h"], json={"url": "http://127.0.0.1:9/hook"}).json()
    geheim = w["geheim"]
    stand = client.get(f"{BASIS}/ereignisse?since=0", headers=rest["h"]).json()["bis"]
    client.put(f"{BASIS}/fahrer/e1", headers=rest["h"], json={"name": "Ereignis"})
    s = _s(_hoch(client, rest["h"], "e1", datetime.now(timezone.utc) - timedelta(hours=15), fremd_id="ev-1"))
    eig = client.get(f"{BASIS}/ereignisse?since={stand}", headers=rest["h"]).json()
    fertig = [e for e in eig["ereignisse"] if e["art"] == "upload.fertig"]
    assert fertig and fertig[-1]["fremd_id"] == "ev-1" and fertig[-1]["session_id"] == s["id"]
    # anderer Anbieter sieht das Upload-Ereignis nicht
    andere = client.get(f"{BASIS}/ereignisse?since={stand}", headers=rest["h2"]).json()["ereignisse"]
    assert not [e for e in andere if e["art"].startswith("upload.")]
    # Webhook-Anstoss: signiert, mit hoechster ID
    E.zustellen()
    assert gesendet
    url, body, kopf = gesendet[-1]
    import json as _j
    assert _j.loads(body)["bis"] >= fertig[-1]["id"]
    assert kopf["X-Pumpfoil-Signatur"] == "sha256=" + E.signatur(geheim, kopf["X-Pumpfoil-Zeit"], body)
    n = len(gesendet)
    E.zustellen()
    assert len(gesendet) == n                       # nichts Neues -> kein zweiter Anstoss
    assert client.delete(f"{BASIS}/webhook", headers=rest["h"]).json() == {"url": None}


def test_rueckruf_ereignisse_beim_empfaenger(client, rest):
    """Loeschmarke einer Partner-Session / Kontoloeschung / zurueckgezogene Details -> rueckruf.* an alle Anbieter."""
    import secrets
    from app.federation import ereignisse as E, stufe1, stufe2
    from app.federation.modelle import FedFremdNutzer, FedFremdSession, FedPartner
    E._ANBIETER_DA[0] = 0.0
    db = rest["db"]
    p = db.query(FedPartner).filter_by(instanz="rr.test").first()
    if p is None:
        p = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="rr.test", basis_url="https://rr.test", schluessel="y" * 44, stufe_max=2)
        db.add(p); db.commit()
    stand = client.get(f"{BASIS}/ereignisse?since=0&limit=500", headers=rest["h2"]).json()["bis"]
    u1, u2 = "rr-" + secrets.token_hex(4), "rr-" + secrets.token_hex(4)
    db.add(FedFremdNutzer(partner_id=p.id, remote_id="77", display_name="RR"))
    db.add_all([FedFremdSession(partner_id=p.id, session_uuid=u1, remote_user_id="77", daten_json="{}", details_json='{"x":1}', stufe=2),
                FedFremdSession(partner_id=p.id, session_uuid=u2, remote_user_id="77", daten_json="{}")])
    db.commit()
    stufe2.einspielen(db, p, "loeschung_details", u1, None)
    stufe1.einspielen(db, p, "loeschung_session", u2, None)
    db.commit()
    arten = [e["art"] for e in client.get(f"{BASIS}/ereignisse?since={stand}&limit=500", headers=rest["h2"]).json()["ereignisse"]]
    assert "rueckruf.details" in arten
    stufe1._rueckruf_fahrer(db, p, "77"); db.commit()
    ev = client.get(f"{BASIS}/ereignisse?since={stand}&limit=500", headers=rest["h"]).json()["ereignisse"]
    fahrer = [e for e in ev if e["art"] == "rueckruf.fahrer"]
    assert fahrer and fahrer[-1]["heimat"] == "rr.test" and u1 in fahrer[-1]["sessions"]
    db.query(FedFremdSession).filter_by(partner_id=p.id).delete(); db.query(FedFremdNutzer).filter_by(partner_id=p.id).delete()
    db.commit()


def test_rest_fahrer_platzhalter_mail_gueltig_und_ohne_versand(client, rest):
    """21.11.2026: `@rest.invalid` brach /api/auth/me ab (ProfileOut lehnt reservierte Endungen ab). Jetzt wie die Gaeste
    eine echte, stumme Domain; alte Konten werden umgestellt; der Mailversand schickt an beide nie etwas."""
    from app import mailer, models
    from app.federation import rest as R
    from app.security import create_access_token
    r = client.put(f"{BASIS}/fahrer/pm1", headers=rest["h"], json={"name": "Platzhalter"})
    u = rest["db"].get(models.User, r.json()["fahrer_id"])
    assert u.email.endswith("@rest.pumpfoil.org")
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {create_access_token(u.id)}"})
    assert me.status_code == 200 and me.json()["email"] == u.email
    u.email = u.email.replace("rest.pumpfoil.org", "rest.invalid")
    rest["db"].commit()
    assert R.alte_mails_umstellen(rest["db"]) >= 1
    rest["db"].refresh(u)
    assert u.email.endswith("@rest.pumpfoil.org") and R.alte_mails_umstellen(rest["db"]) == 0
    assert mailer.send_email(u.email, "x", "y") is False
    assert mailer.send_email("fed-1-node2@gast.pumpfoil.org", "x", "y") is False


def test_r2_f14_webhook_nur_globale_ziele(monkeypatch):
    """R2-F14 (Review 2): Webhook-Ziele nur mit oeffentlichen Adressen (auch 100.64/10 ist intern)."""
    import pytest as _pt
    from app.federation import ereignisse as E
    monkeypatch.delenv("FED_WEBHOOK_INTERN_OK", raising=False)
    for ip in ("100.64.1.1", "10.0.0.1", "169.254.1.1", "192.0.2.1"):
        monkeypatch.setattr("socket.getaddrinfo", lambda *a, ip=ip, **k: [(0, 0, 0, "", (ip, 443))])
        with _pt.raises(ValueError):
            E.url_pruefen("https://hook.example.org/x")
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 443))])
    assert E.url_pruefen("https://hook.example.org/x") == "https://hook.example.org/x"


def test_heatmap_ueber_rest(client, rest, monkeypatch):
    """Heatmap (Stufe 1) ueber REST: dieselben Zellen wie die Spot-Karte, ETag/304, Schluessel Pflicht, Parameter geprueft."""
    from app import heatmap
    zellen = {"z": 14, "cells": [[8650, 5280, 3]], "max": 3, "stand": "2026-11-27T03:45:00+00:00", "sessions": 3}
    gesehen = {}

    def abfragen(period, z, w, s, e, n, art="foil", sport="all"):
        gesehen.update(period=period, z=z, art=art, sport=sport)
        return dict(zellen)
    monkeypatch.setattr(heatmap, "abfragen", abfragen)
    assert client.get(f"{BASIS}/heatmap").status_code == 401
    r = client.get(f"{BASIS}/heatmap?period=30d&z=10&w=9&s=47&e=10&n=48&art=start&sport=pumpfoil", headers=rest["h"])
    assert r.status_code == 200 and r.json() == zellen
    assert gesehen == {"period": "30d", "z": 10, "art": "start", "sport": "pumpfoil"}
    r2 = client.get(f"{BASIS}/heatmap?period=30d&z=10&w=9&s=47&e=10&n=48&art=start&sport=pumpfoil",
                    headers={**rest["h"], "If-None-Match": r.headers["ETag"]})
    assert r2.status_code == 304
    assert client.get(f"{BASIS}/heatmap?art=spur", headers=rest["h"]).status_code == 400
    assert client.get(f"{BASIS}/heatmap?period=year", headers=rest["h"]).status_code == 400


def test_teams_ueber_rest(client, rest):
    """Jan 27.11.2026: alle Team-Funktionen per REST — als Fahrer des Anbieters an dieselben Team-Routen, dazu Team im
    Netz (Bedingungen der Leitung, Zustimmung je Mitglied mit Weg rest) und die Freigabe durch den Betreiber."""
    import secrets
    from app import models
    from app.federation import stufe1
    from app.federation.register import FedEinwilligung
    db, h = rest["db"], rest["h"]
    for eid, name in (("rt-l", "RestLeiter"), ("rt-m", "RestMitglied")):
        assert client.put(f"{BASIS}/fahrer/{eid}", headers=h, json={"name": name}).status_code == 200
    name = f"Restteam {secrets.token_hex(3)}"
    r = client.post(f"{BASIS}/fahrer/rt-l/teams", headers=h, json={"name": name})
    assert r.status_code == 200, r.text
    slug = r.json()["slug"]
    assert slug in [t["slug"] for t in client.get(f"{BASIS}/fahrer/rt-l/teams", headers=h).json()]
    assert client.post(f"{BASIS}/fahrer/rt-l/teams", headers=rest["h2"], json={"name": "x"}).status_code == 404  # fremder Anbieter
    r = client.put(f"{BASIS}/fahrer/rt-l/teams/{slug}", headers=h,
                   json={"anmeldungen_zulassen": True, "automatisch_akzeptieren": True, "beschreibung": "Ueber REST"})
    assert r.status_code == 200, r.text
    tm = db.query(models.Team).filter_by(slug=slug).one()
    assert client.post(f"{BASIS}/teams/{tm.id}/freigabe", headers=h, json={"ok": True}).json()["freigabe"] == "frei"
    # Mitglied: Zustimmung (veraltete Fassung abgelehnt), dann beitreten
    assert client.put(f"{BASIS}/fahrer/rt-m/teams/{slug}/netz", headers=h, json={"textfassung": "team-netz-0"}).status_code == 409
    z = client.put(f"{BASIS}/fahrer/rt-m/teams/{slug}/netz", headers=h,
                   json={"textfassung": "team-netz-2", "zeitpunkt": "2026-11-27T19:00:00Z"}).json()
    assert z == {"im_netz": False, "mitglied": False, "zugestimmt": False}
    assert client.post(f"{BASIS}/fahrer/rt-m/teams/{slug}/beitreten", headers=h).json()["status"] == "aktiv"
    r = client.put(f"{BASIS}/fahrer/rt-l/teams/{slug}/bedingung", headers=h, json={"an": True}).json()
    assert r["angenommen"] and r["angenommen_fassung"] == 2
    assert client.get(f"{BASIS}/fahrer/rt-m/teams/{slug}/netz", headers=h).json() == {"im_netz": True, "mitglied": True, "zugestimmt": True, "netzweit": False}
    db.expire_all()                                  # Freigabe lief in einer anderen DB-Sitzung
    e = stufe1.teams_stand(db)[str(tm.id)]
    assert e["beschreibung"] == "Ueber REST" and {m["name"] for m in e["mitglieder"]} == {"RestLeiter", "RestMitglied"}
    reg = db.query(FedEinwilligung).filter(FedEinwilligung.art == f"team_netz:{tm.id}", FedEinwilligung.weg == "rest").one()
    assert '"anbieter": "Testplattform"' in reg.details_json
    # Mitgliederliste ueber die Team-Route; Netz-Teams-Liste geht (hier ohne Partner leer)
    assert len(client.get(f"{BASIS}/fahrer/rt-l/teams/{slug}/mitglieder", headers=h).json()["mitglieder"]) == 2
    assert client.get(f"{BASIS}/fahrer/rt-l/netz/teams", headers=h).json() == []
    # austreten -> nicht mehr in der Liste im Netz
    assert client.post(f"{BASIS}/fahrer/rt-m/teams/{slug}/austreten", headers=h).status_code == 200
    assert {m["name"] for m in stufe1.teams_stand(db)[str(tm.id)]["mitglieder"]} == {"RestLeiter"}


# ------------------------------------------------------------------ Review 01.12.2026, Liste A (A1, A8)
def _rest_event(client, db, monkeypatch, mail):
    """Laufendes federationsweites Event des offiziellen Teams (wie test_federation._offizielles_event + _fed_weit)."""
    import json
    from app import models
    from app.federation.modelle import FedEventEinstellung
    jetzt = datetime.now(timezone.utc)
    r = client.post("/api/auth/register", json={"email": mail, "password": "testtest9", "display_name": mail.split("@")[0]})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell " + mail[:10]}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="Fed-Event", start=jetzt - timedelta(days=1), ende=jetzt + timedelta(days=1),
                         zeitzone="Europe/Berlin", global_event=True,
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         summen_json=json.dumps(["sessions", "distance_m", "aktive"]))
    db.add(e)
    db.commit()
    db.add(FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=240, name_bleibt=False, einsprueche=False,
                               echte_spur_top=0, fassung=0))
    db.commit()
    return e


def _teilnahme_wert(db, uid, eid):
    from app.federation.modelle import FedEventTeilnahme
    db.expire_all()
    r = db.query(FedEventTeilnahme).filter_by(user_id=uid, event_id=eid).order_by(FedEventTeilnahme.id.desc()).first()
    return r.wert if r else None


def test_a1_rest_widerruf_mit_folgen_ohne_ip(client, rest, monkeypatch):
    """A1: Widerruf ueber REST hat dieselben Folgen wie im Web — Stufe 2 netzweit zurueck beendet automatische
    Event-Teilnahmen, „netzweit" zurueck meldet von nicht endgueltigen Events ab. Register: Weg rest, keine IP."""
    from app import models
    from app.federation import fedweit
    from app.federation.register import FASSUNGEN, FedEinwilligung
    db, h = rest["db"], rest["h"]
    e = _rest_event(client, db, monkeypatch, "a1-gast@example.org")
    uid = client.put(f"{BASIS}/fahrer/a1", headers=h, json={"name": "AEinsRest"}).json()["fahrer_id"]
    r = client.post(f"{BASIS}/fahrer/a1/einwilligung", headers=h,
                    json={"art": "details_netzweit", "wert": "erteilt", "textfassung": FASSUNGEN["details_netzweit"]})
    assert r.status_code == 200 and r.json()["netzweit"] is True and r.json()["details_netzweit"] is True
    assert _teilnahme_wert(db, uid, e.id) == "an"                                 # automatisch dabei (Stufe 2)
    r = client.post(f"{BASIS}/fahrer/a1/einwilligung", headers=h, json={"art": "details_netzweit", "wert": "widerrufen"})
    assert r.status_code == 200 and r.json()["details_netzweit"] is False and r.json()["netzweit"] is True
    assert _teilnahme_wert(db, uid, e.id) == "ab"                                 # vorher blieb sie „an"
    # selbst beigetreten, dann „netzweit" ueber REST zurueck -> abgemeldet (netzweit_folgen)
    u = db.get(models.User, uid)
    db.refresh(u)
    fedweit.setzen(db, u, "hier.test", e.id, True)
    assert _teilnahme_wert(db, uid, e.id) == "an"
    r = client.post(f"{BASIS}/fahrer/a1/einwilligung", headers=h, json={"art": "netzweit", "wert": "widerrufen"})
    assert r.status_code == 200 and r.json()["netzweit"] is False
    assert _teilnahme_wert(db, uid, e.id) == "ab"
    regs = db.query(FedEinwilligung).filter_by(user_id=uid).order_by(FedEinwilligung.id).all()
    netz = [x for x in regs if x.art in ("netzweit", "details_netzweit")]
    assert [(x.art, x.wert) for x in netz] == [("netzweit", "erteilt"), ("details_netzweit", "erteilt"),
                                               ("details_netzweit", "widerrufen"), ("netzweit", "widerrufen")]
    assert all(x.weg == "rest" and "Testplattform" in x.details_json for x in netz)
    assert all('"ip"' not in (x.details_json or "") for x in regs)
    assert [x.weg for x in regs if x.art == f"event:hier.test:{e.id}"][-1] == "rest"


def test_a8_info_textfassung_upload_reihenfolge(client, rest):
    """A8: /info nennt genau die angenommenen Arten (netz:puls ja, netz:caption/foil nicht mehr); veraltete Textfassung
    409; Upload prueft den Schluessel, bevor die Datei gelesen wird."""
    from app.federation.register import FASSUNGEN
    h = rest["h"]
    i = client.get(f"{BASIS}/info", headers=h).json()
    assert i["einwilligung_arten"] == ["netzweit", "details_netzweit", "netz:ort", "netz:uhrzeit", "netz:puls", "netz:fahrtbild"]
    client.put(f"{BASIS}/fahrer/a8", headers=h, json={"name": "AAchtRest"})
    for art in i["einwilligung_arten"]:
        r = client.post(f"{BASIS}/fahrer/a8/einwilligung", headers=h,
                        json={"art": art, "wert": "erteilt", "textfassung": FASSUNGEN[art.split(":")[0]]})
        assert r.status_code == 200, (art, r.text)
    assert client.post(f"{BASIS}/fahrer/a8/einwilligung", headers=h,
                       json={"art": "netz:ort", "wert": "erteilt", "textfassung": "netz-1"}).status_code == 409
    r = client.post(f"{BASIS}/fahrer/a8/einwilligung", headers=h, json={"art": "netz:puls", "wert": "widerrufen"})
    assert r.status_code == 200 and r.json()["netz_privat"]["puls"] is False
    for art in ("netz:caption", "netz:foil"):
        assert client.post(f"{BASIS}/fahrer/a8/einwilligung", headers=h, json={"art": art, "wert": "erteilt"}).status_code == 400
    # falscher Schluessel + kaputtes Formular: 401 (vorher las FastAPI zuerst das Formular -> 422)
    falsch = {"Authorization": "Bearer pfk_xx_falsch"}
    assert client.post(f"{BASIS}/fahrer/a8/sessions", headers=falsch, data={"warten": "0"}).status_code == 401
    assert client.post(f"{BASIS}/fahrer/a8/sessions", headers=falsch,
                       files={"datei": ("x.gpx", b"<gpx/>", "application/gpx+xml")}).status_code == 401
    assert client.post(f"{BASIS}/fahrer/a8/sessions", headers=h, data={"warten": "0"}).status_code == 422


def test_a8_team_proxy_auf_kopflosem_knoten(client, rest, monkeypatch):
    """A8: der Team-Proxy geht auch mit FED_HEADLESS=1 (interne Marke im ASGI-Scope); von aussen bleibt /api/teams zu."""
    import secrets
    monkeypatch.setenv("FED_HEADLESS", "1")
    h = rest["h"]
    assert client.put(f"{BASIS}/fahrer/kt-l", headers=h, json={"name": "KopflosLeiter"}).status_code == 200
    r = client.post(f"{BASIS}/fahrer/kt-l/teams", headers=h, json={"name": f"Kopflosteam {secrets.token_hex(3)}"})
    assert r.status_code == 200, r.text
    slug = r.json()["slug"]
    assert slug in [t["slug"] for t in client.get(f"{BASIS}/fahrer/kt-l/teams", headers=h).json()]
    assert client.get(f"{BASIS}/fahrer/kt-l/teams/{slug}/mitglieder", headers=h).status_code == 200
    assert client.get(f"{BASIS}/fahrer/kt-l/netz/teams", headers=h).status_code == 200
    # von aussen (ohne Marke) mit einem Fahrer-Token: weiter 401
    from app.federation import rest as R
    from app.security import create_access_token
    uid = rest["db"].query(R.FedRestFahrer.user_id).filter_by(externe_id="kt-l").scalar()
    fahrer = {"Authorization": f"Bearer {create_access_token(uid)}"}
    assert client.get("/api/teams/mine", headers=fahrer).status_code == 401
    assert client.get("/api/teams/mine", headers={**fahrer, "pumpfoil.rest_teams_intern": "1"}).status_code == 401


def test_ersatzbild_hochladen_netz_und_anzeige(client, rest, tmp_path):
    """03.12.2026: Ersatzzeichnung je Session per REST; Stufe 2 traegt sie, mit gps=false ohne Spur; Anzeige-Endpunkt."""
    import io
    from PIL import Image
    from app.federation import ersatzbild, stufe2
    client.put(f"{BASIS}/fahrer/f9", headers=rest["h"], json={"name": "Zeichnung"})
    s = _s(_hoch(client, rest["h"], "f9", datetime.now(timezone.utc) - timedelta(hours=2)))
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (30, 120, 200)).save(buf, "PNG")
    url = f"{BASIS}/sessions/{s['id']}/ersatzbild"
    # SVG und Unsinn werden abgelehnt, fremder Anbieter kommt nicht dran
    r = client.put(url, headers=rest["h"], files={"datei": ("x.svg", b"<svg onload='x'></svg>", "image/svg+xml")})
    assert r.status_code == 422
    assert client.put(url, headers=rest["h2"], files={"datei": ("a.png", buf.getvalue(), "image/png")}).status_code == 404
    r = client.put(url, headers=rest["h"], files={"datei": ("a.png", buf.getvalue(), "image/png")}, data={"gps": "false"})
    assert r.status_code == 200, r.text
    assert r.json()["gps"] is False and r.json()["ersatzbild"].startswith("/media/fed-ersatz/")
    e = ersatzbild.je_session(rest["db"], [s["id"]])[s["id"]]
    d = ersatzbild.fuer_details({"spur": {"type": "LineString"}, "lauf_spuren": [[[1, 2]]], "lauf_tempo": [{"p": []}],
                                 "vorschau": "x", "laeufe": [1]}, e)
    assert d["ohne_gps"] is True and d["spur"] is None and d["lauf_spuren"] == [] and d["lauf_tempo"] == []
    assert d["laeufe"] == [1] and d["ersatzbild"].endswith(e["url"])
    assert {"ersatzbild", "ohne_gps"} <= stufe2.ERLAUBT_DETAILS
    # mit GPS: Zeichnung dazu, Spur bleibt
    client.put(url, headers=rest["h"], files={"datei": ("a.png", buf.getvalue(), "image/png")})
    e = ersatzbild.je_session(rest["db"], [s["id"]])[s["id"]]
    assert e["gps"] is True and "ohne_gps" not in ersatzbild.fuer_details({"spur": {"x": 1}}, e)
    assert client.delete(url, headers=rest["h"]).json()["geloescht"] is True
    assert ersatzbild.je_session(rest["db"], [s["id"]]) == {}


def test_quelle_geraet_und_ersatzbild_in_stufe1(client, rest):
    """03.12.2026 (nennung.py): Herkunft + Geraet als feste Felder in Stufe 1, per REST beim Upload oder PATCH gesetzt;
    Links/zu lang -> 422; die Ersatzzeichnung reist schon in Stufe 1 mit."""
    import io
    from PIL import Image
    from app.federation import kennung, nennung, stufe1
    client.put(f"{BASIS}/fahrer/f10", headers=rest["h"], json={"name": "Herkunft"})
    start = datetime.now(timezone.utc) - timedelta(hours=3)
    r = client.post(f"{BASIS}/fahrer/f10/sessions", headers=rest["h"],
                    data={"warten": "60", "quelle": "FoilApp", "geraet": "Garmin fēnix 9"},
                    files={"datei": ("fahrt.gpx", gpx(start), "application/gpx+xml")})
    s = _s(r)
    assert s["meta"]["quelle"] == "FoilApp" and s["meta"]["geraet"] == "Garmin fēnix 9"
    # Regeln: kein Link, hoechstens 40 Zeichen — und nichts wird halb geaendert
    url = f"{BASIS}/sessions/{s['id']}"
    for falsch in ("foilapp.example", "https://x", "a" * 41, "x\u0007y"):
        r = client.patch(url, headers=rest["h"], json={"quelle": falsch, "caption": "nie"})
        assert r.status_code == 422, (falsch, r.text)
    assert client.get(url, headers=rest["h"]).json()["meta"]["caption"] != "nie"
    r = client.patch(url, headers=rest["h"], json={"geraet": "  Garmin   fēnix 8  "})
    assert r.status_code == 200 and r.json()["meta"] == {**r.json()["meta"], "quelle": "FoilApp", "geraet": "Garmin fēnix 8"}
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), (0, 0, 0)).save(buf, "PNG")
    assert client.put(f"{url}/ersatzbild", headers=rest["h"], files={"datei": ("a.png", buf.getvalue(), "image/png")},
                      data={"gps": "false"}).status_code == 200
    rest["db"].expire_all()
    sessions, _ = stufe1.aktueller_stand(rest["db"])
    d = sessions[kennung.netz(s["id"])]
    assert d["quelle"] == "FoilApp" and d["geraet"] == "Garmin fēnix 8"
    assert d["ersatzbild"].startswith("http") and "/media/fed-ersatz/" in d["ersatzbild"]
    assert set(d) <= stufe1.ERLAUBT["session"]
    # leeren: "" bzw. null
    r = client.patch(url, headers=rest["h"], json={"quelle": "", "geraet": None})
    assert r.json()["meta"]["quelle"] is None and r.json()["meta"]["geraet"] is None
    assert nennung.je_session(rest["db"], [s["id"]]) == {}
    # Empfaenger zeigt nur, was den Regeln entspricht
    assert nennung.anzeigen("Garmin Edge 1040") == "Garmin Edge 1040"
    assert nennung.anzeigen("klick www.x.de") is None and nennung.anzeigen(5) is None


def test_formbild_ebenen_in_stufe1(client, rest):
    """03.12.2026 (formbild.py): Bild der Fahrtform je Session, Ebenen als eigene Bilder, in Stufe 1 als `bilder`;
    nur Form (WebP mit Transparenz), neu nur bei geaendertem Stand."""
    import io
    from PIL import Image
    from app.federation import formbild, kennung, modelle, stufe1
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    client.put(f"{BASIS}/fahrer/f11", headers=rest["h"], json={"name": "Form"})
    client.post(f"{BASIS}/fahrer/f11/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "erteilt"})
    s = _s(_hoch(client, rest["h"], "f11", datetime.now(timezone.utc) - timedelta(hours=4)))
    db = rest["db"]
    db.expire_all()
    assert formbild.nachziehen(db, je_takt=500) >= 1
    b = formbild.je_session(db, [s["id"]])[s["id"]]
    assert "form" in b and "mini" in b and set(b) <= set(formbild.ALLE)
    from app.config import get_settings
    datei = get_settings().media_dir / b["form"].removeprefix("/media/")
    img = Image.open(io.BytesIO(datei.read_bytes()))
    assert img.format == "WEBP" and img.mode == "RGBA" and img.size[0] == formbild.BREITE
    vorher = {z.session_id: z.stand for z in db.query(formbild.FedSessionFormbild)}
    n2 = formbild.nachziehen(db, je_takt=500)
    nachher = {z.session_id: z.stand for z in db.query(formbild.FedSessionFormbild)}
    assert n2 == 0, {k: (vorher.get(k), v) for k, v in nachher.items() if vorher.get(k) != v}   # unveraendert -> nichts neu
    db.expire_all()
    sessions, _ = stufe1.aktueller_stand(db)
    d = sessions[kennung.netz(s["id"])]
    assert d["bilder"]["form"].startswith("http") and "/media/fed-form/" in d["bilder"]["form"]
    assert set(d) <= stufe1.ERLAUBT["session"]
    # nur Zeichnung (gps=false): keine Fahrtform in Stufe 1 — die Form der Spur bleibt beim Knoten
    buf = io.BytesIO()
    Image.new("RGBA", (200, 100), (0, 0, 0, 0)).save(buf, "PNG")
    assert client.put(f"{BASIS}/sessions/{s['id']}/ersatzbild", headers=rest["h"], data={"gps": "false"},
                      files={"datei": ("z.png", buf.getvalue(), "image/png")}).status_code == 200
    db.expire_all()
    sessions, _ = stufe1.aktueller_stand(db)
    d = sessions[kennung.netz(s["id"])]
    assert "bilder" not in d and d["ersatzbild"].startswith("http")
    from app.federation import ersatzbild as _e
    assert _e.je_session(db, [s["id"]])[s["id"]]["url"].endswith(".webp")
    from PIL import Image as _I
    from app.config import get_settings as _gs
    w = _I.open(_gs().media_dir / _e.je_session(db, [s["id"]])[s["id"]]["url"].removeprefix("/media/"))
    assert w.mode == "RGBA"                                   # Transparenz bleibt (Hell/Dunkel)


def test_fahrtbild_vorgabe_fahrer_und_gps_beim_upload(client, rest):
    """03.12.2026: Bild der Fahrtform nur, wenn erlaubt — Session gps=false (schon beim Upload) sperrt immer, sonst die
    Wahl des Fahrers (einmalig, REST /fahrer/{id}/fahrtbild), ohne Wahl die Vorgabe des Knotens."""
    from app.federation import formbild, kennung, modelle, nennung, stufe1
    from app import models
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = rest["db"]
    client.put(f"{BASIS}/fahrer/f12", headers=rest["h"], json={"name": "Wahl"})
    client.post(f"{BASIS}/fahrer/f12/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "erteilt"})
    s1 = _s(_hoch(client, rest["h"], "f12", datetime.now(timezone.utc) - timedelta(hours=5), fremd_id="w1"))
    r = client.post(f"{BASIS}/fahrer/f12/sessions", headers=rest["h"], data={"warten": "60", "fremd_id": "w2", "gps": "false"},
                    files={"datei": ("fahrt.gpx", gpx(datetime.now(timezone.utc) - timedelta(hours=7)), "application/gpx+xml")})
    s2 = _s(r)
    assert s2["meta"]["gps"] is False
    db.expire_all()
    formbild.nachziehen(db, je_takt=500)

    def bilder():
        db.expire_all()
        st, _ = stufe1.aktueller_stand(db)
        return "bilder" in st[kennung.netz(s1["id"])], "bilder" in st[kennung.netz(s2["id"])]
    assert bilder() == (True, False)                               # Vorgabe an; s2 mit gps=false nie
    admin = db.query(models.User).filter_by(is_admin=True).first() or db.query(models.User).first()
    # das Ja hat die Vorgabe (an) als eigene Wahl festgehalten — zurueck auf die Vorgabe, dann wirkt der Knoten
    assert client.put(f"{BASIS}/fahrer/f12/fahrtbild", headers=rest["h"], json={"an": None}).json()["eigen"] is None
    formbild.knoten_setzen(db, admin.id, False)
    assert bilder() == (False, False)                              # Vorgabe des Knotens aus
    r = client.put(f"{BASIS}/fahrer/f12/fahrtbild", headers=rest["h"], json={"an": True})
    assert r.json() == {"an": True, "eigen": True, "vorgabe": False}
    assert bilder() == (True, False)                               # Fahrer waehlt selbst an — gps=false bleibt
    assert client.put(f"{BASIS}/fahrer/f12/fahrtbild", headers=rest["h"], json={"an": None}).json()["an"] is False
    assert client.put(f"{BASIS}/fahrer/f12/fahrtbild", headers=rest["h"], json={"an": "ja"}).status_code == 422
    formbild.knoten_setzen(db, admin.id, True)
    # PATCH gps=false wirkt auch nachtraeglich, Details ohne Spur
    assert client.patch(f"{BASIS}/sessions/{s1['id']}", headers=rest["h"], json={"gps": False}).json()["meta"]["gps"] is False
    assert bilder() == (False, False)
    from app.federation import ersatzbild
    d = ersatzbild.ohne_spur({"spur": {"x": 1}, "lauf_spuren": [[1]], "laeufe": [1]})
    assert d["spur"] is None and d["ohne_gps"] is True and d["laeufe"] == [1]
    assert nennung.je_session(db, [s1["id"]])[s1["id"]]["gps"] is False


def test_rest_sozial_kommentare_likes_melden(client, rest):
    """03.12.2026 (rest_sozial.py): Kommentare lesen/schreiben/loeschen, Likes setzen/zuruecknehmen, melden — als Fahrer
    ueber dieselben Web-Routen; Partner-Sessions ueber die Netz-Kennung (Raum fed:<kennung>)."""
    client.put(f"{BASIS}/fahrer/f13", headers=rest["h"], json={"name": "Sozial A"})
    client.put(f"{BASIS}/fahrer/f14", headers=rest["h"], json={"name": "Sozial B"})
    for f in ("f13", "f14"):
        client.post(f"{BASIS}/fahrer/{f}/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "erteilt"})
    s = _s(_hoch(client, rest["h"], "f13", datetime.now(timezone.utc) - timedelta(hours=6), fremd_id="soz1"))
    sid = s["id"]
    # B kommentiert A's Session, A antwortet
    r = client.post(f"{BASIS}/fahrer/f14/kommentare/{sid}", headers=rest["h"], json={"text": "Starke Runde!"})
    assert r.status_code == 200, r.text
    kid = r.json()["id"]
    r = client.post(f"{BASIS}/fahrer/f13/kommentare/{sid}", headers=rest["h"], json={"text": "Danke", "reply_to": kid})
    assert r.status_code == 200, r.text
    liste = client.get(f"{BASIS}/fahrer/f13/kommentare/{sid}", headers=rest["h"]).json()
    assert [m["text"] for m in liste][-2:] == ["Starke Runde!", "Danke"]
    assert client.post(f"{BASIS}/fahrer/f13/kommentare/{sid}", headers=rest["h"], json={"text": " "}).status_code == 422
    # Likes: setzen, wiederholen (unveraendert), zuruecknehmen
    r = client.put(f"{BASIS}/fahrer/f14/likes/{sid}", headers=rest["h"])
    assert r.status_code == 200 and r.json().get("liked") is True, r.text
    assert client.put(f"{BASIS}/fahrer/f14/likes/{sid}", headers=rest["h"]).json() == {"liked": True, "unveraendert": True}
    r = client.delete(f"{BASIS}/fahrer/f14/likes/{sid}", headers=rest["h"])
    assert r.status_code == 200 and r.json().get("liked") is False, r.text
    # melden (A meldet B's Kommentar), loeschen nur den eigenen
    assert client.post(f"{BASIS}/fahrer/f13/kommentare/nachricht/{kid}/melden", headers=rest["h"]).status_code == 200
    antwort = [m for m in client.get(f"{BASIS}/fahrer/f13/kommentare/{sid}", headers=rest["h"]).json() if m["text"] == "Danke"][0]
    # fremder Kommentar unter fremder Session: nicht loeschbar; der Inhaber darf unter seiner Session alles (Hausrecht)
    assert client.delete(f"{BASIS}/fahrer/f14/kommentare/nachricht/{antwort['id']}", headers=rest["h"]).status_code in (403, 404)
    assert client.delete(f"{BASIS}/fahrer/f13/kommentare/nachricht/{kid}", headers=rest["h"]).status_code == 200
    assert client.get(f"{BASIS}/fahrer/f13/kommentare/kein-gueltiger-wert!", headers=rest["h"]).status_code in (400, 404)
    # 06.12.2026: Session melden per REST — unangemessen (an/aus, wiederholbar), nicht Pumpfoil (einmal, nicht zurueck)
    url = f"{BASIS}/fahrer/f14/meldungen/{sid}"
    r = client.put(url, headers=rest["h"])
    assert r.status_code == 200, r.text
    assert client.put(url, headers=rest["h"]).json() == {"gemeldet": True, "unveraendert": True}
    assert client.delete(url, headers=rest["h"]).status_code == 200
    assert client.delete(url, headers=rest["h"]).json() == {"gemeldet": False, "unveraendert": True}
    r = client.put(url + "?art=nicht_pumpfoil", headers=rest["h"], json={"note": "sieht nach Laufen aus"})
    assert r.status_code == 200, r.text
    assert client.put(url + "?art=nicht_pumpfoil", headers=rest["h"]).json()["unveraendert"] is True
    assert client.delete(url + "?art=nicht_pumpfoil", headers=rest["h"]).status_code == 405
    assert client.put(url + "?art=quatsch", headers=rest["h"]).status_code == 400
    assert client.put(f"{BASIS}/fahrer/f13/meldungen/{sid}?art=nicht_pumpfoil", headers=rest["h"]).status_code == 400  # eigene
    # 06.12.2026: Profilbild per REST setzen und wieder entfernen (wie im Web)
    import io
    from PIL import Image
    png = io.BytesIO()
    Image.new("RGB", (32, 32), (0, 120, 200)).save(png, "PNG")
    r = client.post(f"{BASIS}/fahrer/f14/avatar", headers=rest["h"], files={"file": ("a.png", png.getvalue(), "image/png")})
    assert r.status_code == 200 and r.json()["avatar_url"], r.text
    r = client.delete(f"{BASIS}/fahrer/f14/avatar", headers=rest["h"])
    assert r.status_code == 200 and r.json()["avatar_url"] is None, r.text
    assert client.delete(f"{BASIS}/fahrer/f14/avatar", headers=rest["h"]).status_code == 200


def test_pumps_laut_anbieter(client, rest):
    """03.12.2026 (fremdpumps.py): Pumps der Plattform nur, wenn wir selbst keine Zahl haben — gekennzeichnet
    (pumps_quelle); per REST je Runde setzbar; Stufe-2-Laeufe ohne eigene Pumps bekommen die Runden in ihrem Zeitfenster."""
    from app.federation import fremdpumps, kennung, modelle, stufe1
    from app import models
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = rest["db"]
    client.put(f"{BASIS}/fahrer/f15", headers=rest["h"], json={"name": "Pumpzahl"})
    client.post(f"{BASIS}/fahrer/f15/einwilligung", headers=rest["h"], json={"art": "netzweit", "wert": "erteilt"})
    s = _s(_hoch(client, rest["h"], "f15", datetime.now(timezone.utc) - timedelta(hours=8), fremd_id="pz1"))
    url = f"{BASIS}/sessions/{s['id']}"
    assert client.patch(url, headers=rest["h"], json={"pumps_laut_anbieter": [{"start_s": 5, "ende_s": 2}]}).status_code == 422
    runden = [{"start_s": 30, "ende_s": 70, "pumps": 40}, {"start_s": 100, "ende_s": 140, "pumps": 35}]
    r = client.patch(url, headers=rest["h"], json={"pumps_laut_anbieter": runden})
    assert r.status_code == 200 and r.json()["meta"]["pumps_laut_anbieter"] == [{**x, "start_s": float(x["start_s"]), "ende_s": float(x["ende_s"])} for x in runden]
    ar = db.query(models.AnalysisResult).filter_by(session_id=s["id"]).one()
    db.expire_all()
    st, _ = stufe1.aktueller_stand(db)
    d = st[kennung.netz(s["id"])]
    assert not ar.pump_count                                # GPX ohne Beschleunigung: keine eigene Pump-Zahl
    if True:
        assert d["pump_count"] == 75 and d["pumps_quelle"]
    else:
        assert "pumps_quelle" not in d                      # eigene Zahl geht vor
    laeufe = [{"start_s": 25, "dauer_s": 50}, {"start_s": 95, "dauer_s": 50}, {"start_s": 300, "dauer_s": 10}]
    assert fremdpumps.je_lauf(fremdpumps.je_session(db, [s["id"]])[s["id"]], laeufe) == [40, 35, None]
    assert client.patch(url, headers=rest["h"], json={"pumps_laut_anbieter": None}).json()["meta"]["pumps_laut_anbieter"] is None


def test_land_entfernen_testfahrer_und_eigene_zeile(client, rest):
    """04.12.2026 (Wuensche eines Plattform-Partners): "land": "" entfernt das Land (vorher 422), `test` = Testfahrer
    (users.hidden, fuer andere unsichtbar), /bestenlisten?fahrer= fuellt `me`."""
    from app import models
    f = client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test", "land": "AT"}).json()
    assert f["land"] == "AT" and f["test"] is False
    r = client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test", "land": ""})
    assert r.status_code == 200, r.text
    assert r.json()["land"] is None
    assert client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test"}).json()["land"] is None
    assert client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test", "land": "1x"}).status_code == 400
    r = client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test", "test": True}).json()
    assert r["test"] is True
    rest["db"].expire_all()
    assert rest["db"].get(models.User, f["fahrer_id"]).hidden is True
    # fehlt = unveraendert, false = wieder sichtbar
    assert client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test"}).json()["test"] is True
    assert client.put(f"{BASIS}/fahrer/lt-1", headers=rest["h"], json={"name": "Land Test", "test": False}).json()["test"] is False
    # eigene Zeile: Antwort traegt `me`; unbekannter Fahrer -> 404
    b = client.get(f"{BASIS}/bestenlisten?period=all&sport=all&fahrer=lt-1", headers=rest["h"])
    assert b.status_code == 200 and "me" in b.json()["listen"]
    assert client.get(f"{BASIS}/bestenlisten?period=all&sport=all&fahrer=gibtsnicht", headers=rest["h"]).status_code == 404


def test_freunde_per_rest_und_bestenlisten_filter(client, rest):
    """04.12.2026: Freundschaften als Fahrer per REST; /bestenlisten mit freunde=true (nur mit fahrer) und region."""
    a = client.put(f"{BASIS}/fahrer/fr-a", headers=rest["h"], json={"name": "Freund A", "land": "PL"}).json()
    b = client.put(f"{BASIS}/fahrer/fr-b", headers=rest["h"], json={"name": "Freund B"}).json()
    r = client.post(f"{BASIS}/fahrer/fr-a/freunde/{b['fahrer_id']}/anfragen", headers=rest["h"])
    assert r.status_code == 200, r.text
    assert any(x["user_id"] == a["fahrer_id"] for x in client.get(f"{BASIS}/fahrer/fr-b/freunde", headers=rest["h"]).json()["eingehend"])
    assert client.post(f"{BASIS}/fahrer/fr-b/freunde/{a['fahrer_id']}/annehmen", headers=rest["h"]).status_code == 200
    assert any(x["user_id"] == b["fahrer_id"] for x in client.get(f"{BASIS}/fahrer/fr-a/freunde", headers=rest["h"]).json()["freunde"])
    assert client.post(f"{BASIS}/fahrer/fr-a/freunde/{b['fahrer_id']}/quatsch", headers=rest["h"]).status_code == 400
    assert client.post(f"{BASIS}/fahrer/fr-a/freunde/{a['fahrer_id']}/anfragen", headers=rest["h"]).status_code == 400
    # Filter
    assert client.get(f"{BASIS}/bestenlisten?freunde=true", headers=rest["h"]).status_code == 400
    j = client.get(f"{BASIS}/bestenlisten?fahrer=fr-a&freunde=true&period=all&sport=all", headers=rest["h"]).json()
    assert j["freunde"] is True and "freunde" in j["listen"]
    j = client.get(f"{BASIS}/bestenlisten?region=pl&period=all&sport=all", headers=rest["h"]).json()
    assert j["region"] == "PL"
    assert client.get(f"{BASIS}/rekorde?region=k:eu", headers=rest["h"]).status_code == 200
    assert client.post(f"{BASIS}/fahrer/fr-a/freunde/{b['fahrer_id']}/beenden", headers=rest["h"]).status_code == 200
    assert client.get(f"{BASIS}/fahrer/fr-a/freunde", headers=rest["h"]).json()["freunde"] == []


def test_unten_neu_mit_partnern_und_partner_freund():
    """04.12.2026: Rang unter Platz 10 zaehlt Partner-Fahrer mit; wer durch Partner aus den ersten 10 rutscht, steht
    darunter; ein Partner-Freund (Schatten-Konto in fids) steht dort mit echtem Rang."""
    from app.federation.bestenlisten import _unten_neu
    flat = [{"user_id": i, "name": f"L{i}", "distance_m": 100.0 - i, "_tag": "2026-12-01"} for i in range(1, 13)]
    neu = [{"user_id": None, "heimat": "p.test", "name": "PA", "distance_m": 99.5, "_fid": 901, "_tag": "2026-12-01"},
           {"user_id": None, "heimat": "p.test", "name": "PB", "distance_m": 98.5, "_fid": 902, "_tag": "2026-12-01"},
           {"user_id": None, "heimat": "p.test", "name": "PC", "distance_m": 50.0, "_fid": 903, "_tag": "2026-12-01"}]
    alt = flat[:10]
    out = {"distance": sorted(alt + neu, key=lambda x: -x["distance_m"])[:10],
           "me": {"distance": {**flat[11], "rank": 12}}, "freunde": {"distance": [{**flat[10], "rank": 11}]}}
    # ich = L12; Freunde: L9 (rutscht durch PA/PB aus den ersten 10), L11, Partner PC; L1 ist Freund, steht aber oben
    _unten_neu(out, "distance", "distance_m", alt, neu, flat, 12, {9, 11, 1, 903})
    assert out["me"]["distance"]["rank"] == 14                       # 11 lokale + 2 Partner davor
    assert [(x["name"], x["rank"]) for x in out["freunde"]["distance"]] == [("L9", 11), ("L11", 13), ("PC", 15)]


def test_testfahrer_ohne_namens_hash_und_konto(client, rest):
    """04.12.2026 (Rueckmeldung Plattform-Partner): test:true haelt auch Namens-Hash und Konto-Kennung zurueck, nicht nur
    Sessions — ein Uebungsfahrer mit netzweit-Ja ging sonst mit `name`/`konto` an die Partner."""
    from app import models
    from app.federation import kennung, stufe1
    f = client.put(f"{BASIS}/fahrer/tf-1", headers=rest["h"], json={"name": "Uebung Tf"}).json()
    uid = f["fahrer_id"]
    u = rest["db"].get(models.User, uid)
    import json as _j
    s = _j.loads(u.settings_json or "{}")
    s["fed_global"] = True
    u.settings_json = _j.dumps(s)
    rest["db"].commit()
    k = kennung.fahrer(uid)
    assert k in stufe1.namen_stand(rest["db"]) and k in stufe1.konten_stand(rest["db"])
    r = client.put(f"{BASIS}/fahrer/tf-1", headers=rest["h"], json={"name": "Uebung Tf", "test": True})
    assert r.status_code == 200 and r.json()["test"] is True, r.text
    rest["db"].expire_all()
    assert rest["db"].get(models.User, uid).hidden is True
    import importlib
    from app.federation import jugend
    importlib.reload(jugend)            # die REST-Fixture ersetzt ohne_ja_ids durch eine leere Menge
    assert k not in stufe1.namen_stand(rest["db"]) and k not in stufe1.konten_stand(rest["db"])
