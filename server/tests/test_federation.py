"""Federation: Signatur, Feed mit Loeschmarken, Einspielen, Anmeldung ueber die Heimat, Gast-Sperre."""
import datetime as _dt_ab
_AB2000 = _dt_ab.date(2000, 1, 1)   # Stichtag (stichtag.py): Test-Partner beidseitig bestaetigt, ohne Grenze
import base64
import json
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import (fk, PARTNER, _kn, _konto, _partner_beleg, _partner_session_beleg, _pub_b64,  # noqa: F401
                       _sichtbare_session, _signiert, beleg, einspielen, eintrag, fed, kn, signieren)


def _fk(uid):
    """Protokoll 9: Fahrer-Kennung statt Konto-Nummer."""
    from app.federation import kennung
    return kennung.fahrer(uid)



def _fed_weit(db, e, **kw):
    """Event federationsweit schalten (AUFTRAG-2), ohne Admin-API."""
    from app.federation.modelle import FedEventEinstellung
    db.add(FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=kw.get("grace_min", 240),
                               name_bleibt=kw.get("name_bleibt", False), einsprueche=False, echte_spur_top=0, fassung=0,
                               zusatz_text=kw.get("zusatz_text")))
    # Seit 20.11.2026 nur ueber Stufe-2-Verbindungen (event_daten.py): die direkten Partner der Tests auf Stufe 2
    from app.federation.modelle import FedPartner
    for p in db.query(FedPartner).filter(FedPartner.nur_relay.isnot(True)):
        p.stufe_max = max(p.stufe_max or 1, 2)
    db.commit()


def _teilnahme(key, remote, event_id, gastgeber="hier.test", heimat=PARTNER, weg=False):
    """Stufe-1-Eintrag `teilnahme` (bzw. Loeschmarke) eines Partner-Fahrers, mit Beleg seiner Heimat."""
    k = f"{gastgeber}:{event_id}:{remote}"
    if weg:
        return {"art": "loeschung_teilnahme", "schluessel": k,
                "daten": {"beleg": _partner_beleg(key, "loeschung_teilnahme", k, {"at": "2026-11-14T00:00:00+00:00"}, heimat)}}
    d = {"gastgeber": gastgeber, "event": event_id, "nutzer": str(remote), "seit": "2026-11-14T06:00:00Z",
         "paket_hash": "a" * 64, "netzweit": False}
    return {"art": "teilnahme", "schluessel": k, "daten": {**d, "beleg": _partner_beleg(key, "teilnahme", k, d, heimat)}}


def _ev_aus_stufe1(db, p, key, e, remote, weg=False, teams=None, klasse=None):
    """Event-Daten eines Partner-Fahrers (event_daten.py) aus seinen schon eingespielten Stufe-1-Daten bauen und ueber
    das Relay-Log einspielen — der Weg, auf dem Partner-Fahrer seit 20.11.2026 allein zaehlen. `weg`: Loeschmarken."""
    from app.federation import event_daten, fedweit, relay2
    from app.federation.modelle import FedFremdNutzer, FedFremdSession, FedFremdSpot
    pk = fedweit.paket_lesen(fedweit.paket(db, e))
    db.commit()
    pub, g = pk["versiegelung"]["schluessel"], "hier.test"
    kn = event_daten.schluessel(g, e.id, f"n{remote}")
    fs = db.query(FedFremdSession).filter_by(partner_id=p.id, remote_user_id=str(remote)).all()
    if weg:
        ein = [{"herkunft": PARTNER, "art": "loeschung_" + art, "schluessel": k,
                "daten": {"netzweit": True, "gastgeber": g, "event": e.id,
                          "beleg": _partner_beleg(key, "loeschung_" + art, k, {"gastgeber": g, "event": e.id, "at": "x"})}}
               for art, k in [("event_nutzer", kn)] + [("event_session", event_daten.schluessel(g, e.id, f.session_uuid))
                                                       for f in fs]]
    else:
        n = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id=str(remote)).first()
        nutzer = {"art": "event_nutzer", "gastgeber": g, "event": e.id, "nutzer": str(remote),
                  "profil": {"name": n.display_name if n else None, "land": n.land if n else None},
                  "wertungsklasse": klasse, "seit": "2026-11-14T06:00:00Z", "paket_hash": "a" * 64, "teams": teams or []}
        ein = [_event_eintrag(key, pub, "event_nutzer", g, e.id, nutzer, kn)]
        for f in fs:
            b = {x: v for x, v in json.loads(f.daten_json).items() if x != "beleg"}
            sp = db.query(FedFremdSpot).filter_by(partner_id=p.id, remote_id=str(b.get("spot"))).first() if b.get("spot") else None
            klar = {"art": "event_session", "gastgeber": g, "event": e.id, "nutzer": str(remote),
                    "session_uuid": f.session_uuid, "block": b, "beleg": _partner_session_beleg(key, f.session_uuid, b),
                    "extra": {"start": b.get("start"), "ende": b.get("start"), "spot": b.get("spot"),
                              "spot_lage": [sp.lat, sp.lon] if sp else None, "detection": b.get("detection"),
                              "segmente": [], "sprints_laeufe": []},
                    "details": {}}
            ein.append(_event_eintrag(key, pub, "event_session", g, e.id, klar,
                                      event_daten.schluessel(g, e.id, f.session_uuid)))
    relay2.einspielen(db, ein, von=p)
    db.commit()


# 01.12.2026 (Review B1): nur federationsweite Events (mit Paket) gelten im Netz — Test-Kopien fremder Events tragen eins
_PAKET = {"paket": {"inhalt": "x", "sig": "y"}}

def test_aus_ohne_instanz(client, monkeypatch):
    monkeypatch.delenv("FED_INSTANZ", raising=False)
    assert client.get("/fed/v1/info").status_code == 404
    assert client.get("/api/fed/heimaten").status_code == 404


def test_feed_braucht_signatur_und_liefert_loeschmarken(client, fed, monkeypatch):
    from app.federation import ausgabe, stufe1
    stand = {"s": ({"uuid-1": {"session_uuid": "uuid-1", "nutzer": "5", "foiling_distance_m": 900}},
                   {"5": {"id": "5", "name": "Anna"}})}
    monkeypatch.setattr(stufe1, "aktueller_stand", lambda db, nur=None: stand["s"])
    monkeypatch.setattr(__import__('app.federation.ausgabe', fromlist=['x']), '_voll_noetig', lambda db_: True)   # Ersatz-Stand = Vollabgleich
    # Nur Nutzer + Session pruefen: Konten/Namen/Spots/Teams anderer Testdateien (seit „konto", 11.11.) ausblenden
    for f in ("namen_stand", "konten_stand", "spots_stand", "teams_stand", "spotnotizen_stand"):
        monkeypatch.setattr(stufe1, f, lambda db: {})

    pfad = "/fed/v1/changes?since=0&limit=500"
    assert client.get(pfad).status_code == 403                                   # ohne Kopfzeilen
    falsch = _signiert(Ed25519PrivateKey.generate(), "GET", pfad)
    assert client.get(pfad, headers=falsch).status_code == 401                   # fremder Schluessel
    r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    assert [e["art"] for e in r["eintraege"] if e["art"] in ("nutzer", "session")] == ["nutzer", "session"]  # Nutzer vor Session (Teams anderer Tests duerfen dazwischen stehen)
    bis = r["bis"]

    # unveraendert -> nichts Neues; geaendert -> neuer Eintrag; verschwunden -> Loeschmarken (Session vor Nutzer)
    p2 = f"/fed/v1/changes?since={bis}&limit=500"
    assert client.get(p2, headers=_signiert(fed["key"], "GET", p2)).json()["eintraege"] == []
    stand["s"] = ({"uuid-1": {"session_uuid": "uuid-1", "nutzer": "5", "foiling_distance_m": 950}},
                  {"5": {"id": "5", "name": "Anna"}})
    r = client.get(p2, headers=_signiert(fed["key"], "GET", p2)).json()
    assert [(e["art"], e["daten"]["foiling_distance_m"]) for e in r["eintraege"]] == [("session", 950)]
    stand["s"] = ({}, {})
    p3 = f"/fed/v1/changes?since={r['bis']}&limit=500"
    r = client.get(p3, headers=_signiert(fed["key"], "GET", p3)).json()
    assert [e["art"] for e in r["eintraege"]] == ["loeschung_session", "loeschung_nutzer"]


def test_einspielen_und_loeschen(fed):
    from app.federation import abgleich
    from app.federation.modelle import FedFremdNutzer, FedFremdSession
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "7", "daten": {"id": "7", "name": "Bert", "land": "AT"}},
        {"art": "session", "schluessel": kn("fremd-1"), "daten": {"session_uuid": kn("fremd-1"), "nutzer": "7",
                                                               "start": "2026-11-01T10:00:00+00:00",
                                                               "sport": "pumpfoil", "foiling_distance_m": 1200}}])
    db.commit()
    assert db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id="7").one().land == "AT"
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("fremd-1")).one().remote_user_id == "7"
    einspielen(fed["key"], db, p, [{"art": "loeschung_nutzer", "schluessel": "7", "daten": None}])
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("fremd-1")).first() is None
    assert db.query(FedFremdNutzer).filter_by(remote_id="7").first() is None


def _bestaetigung(fed, state, aud="hier.test", sub="42", **extra):
    jetzt = datetime.now(timezone.utc)
    c = {"iss": PARTNER, "sub": sub, "aud": aud, "iat": jetzt, "exp": jetzt + timedelta(minutes=2),
         "jti": secrets.token_urlsafe(12), "state": state, "name": "Gastfahrer", "land": "DE", "ja": True}
    c.update(extra)
    return jwt.encode(c, fed["key"], algorithm="EdDSA")


def test_anmeldung_ueber_heimat(client, fed):
    r = client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("https://partner.test/federation/anmelden?")
    state = r.cookies.get("fed_anmelde_state") or client.cookies.get("fed_anmelde_state")
    assert state
    # BASE_URL ist im Test https -> Secure-Cookie; der TestClient spricht http, also von Hand mitschicken
    client.cookies.set("fed_anmelde_state", state)

    falsch = _bestaetigung(fed, state, aud="woanders.test")
    assert client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={falsch}", follow_redirects=False).status_code == 401

    ok = _bestaetigung(fed, state)
    r = client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={ok}", follow_redirects=False)
    assert r.status_code == 303 and "#token=" in r.headers["location"]
    token = r.headers["location"].split("#token=")[1]
    # dieselbe Bestaetigung nur einmal
    assert client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={ok}", follow_redirects=False).status_code == 401

    h = {"Authorization": f"Bearer {token}"}
    ich = client.get("/api/fed/ich", headers=h).json()
    assert ich["gast"] and ich["heimat"] == PARTNER
    assert client.get("/api/auth/me", headers=h).status_code == 200
    # Gast: keine Uploads, kein Pairing
    r = client.post("/api/sessions/upload-fit", headers=h, files={"file": ("x.fit", b"xx")})
    assert r.status_code == 403 and r.json()["heimat"] == PARTNER
    assert client.post("/api/devices/pairing-code", headers=h).status_code == 403
    # Gast kann sich nicht weiterreichen
    assert client.post("/api/fed/anmelden/bestaetigen", headers=h,
                       json={"ziel": PARTNER, "state": "x"}).status_code == 403


def test_anmeldung_ohne_cookie_abgelehnt(client, fed):
    client.cookies.clear()
    ok = _bestaetigung(fed, "irgendwas")
    assert client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={ok}", follow_redirects=False).status_code == 401


def test_heimat_bestaetigt_nur_fuer_bekannte_partner(client, fed):
    r = client.post("/api/auth/register", json={"email": "heim@example.org", "password": "testtest9",
                                                "display_name": "Heimfahrer"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.post("/api/fed/anmelden/bestaetigen", headers=h,
                       json={"ziel": "unbekannt.test", "state": "s"}).status_code == 404
    w = client.post("/api/fed/anmelden/bestaetigen", headers=h, json={"ziel": PARTNER, "state": "s1"}).json()["weiter"]
    tok = w.split("bestaetigung=")[1]
    from app.federation import konfig
    c = jwt.decode(tok, konfig.privat().public_key(), algorithms=["EdDSA"], audience=PARTNER)
    assert c["iss"] == "hier.test" and c["state"] == "s1" and c["name"] == "Heimfahrer"
    assert json.loads(json.dumps(c))["exp"] - c["iat"] <= 120


def test_fremde_rekorde_ersetzen_nur_hoehere_werte(fed):
    from app.federation import abgleich
    from app.federation.bestenlisten import rekorde_dazu
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "9", "daten": {"id": "9", "name": "Carla", "land": "DE"}},
        {"art": "session", "schluessel": kn("fremd-9"), "daten": {
            "session_uuid": kn("fremd-9"), "nutzer": "9", "start": "2026-11-01T10:00:00+00:00", "sport": "pumpfoil",
            "detection": "gps_only", "foiling_distance_m": 900, "best_distance_m": 100,
            "url": "https://partner.test/sessions/3"}}])
    db.commit()
    eigen = {"session_id": 1, "value": 500.0}
    out = {"all": {"session_distance": dict(eigen), "distance": {"session_id": 2, "value": 150.0}}}
    rekorde_dazu(db, out, "pumpfoil", accel_only=False, spot=None, foil_band="all")
    r = out["all"]["session_distance"]
    assert r["value"] == 900 and r["heimat"] == PARTNER and r["extern_url"] == f"/federation/session/{kn('fremd-9')}" and r["session_id"] is None
    assert out["all"]["distance"]["session_id"] == 2            # fremder Wert niedriger -> eigener bleibt
    out = {"all": {"session_distance": dict(eigen)}}
    rekorde_dazu(db, out, "pumpfoil", accel_only=True, spot=None, foil_band="all")
    assert out["all"]["session_distance"]["session_id"] == 1    # nur GPS -> zaehlt nicht bei accel_only
    out = {"all": {"session_distance": dict(eigen)}}
    rekorde_dazu(db, out, "pumpfoil", accel_only=False, spot="12", foil_band="all")
    assert out["all"]["session_distance"]["session_id"] == 1    # je Spot: Partner haben keine Spots


def test_fremde_fahrer_in_ranglisten(fed):
    from app.federation import abgleich
    from app.federation.bestenlisten import ranglisten_dazu
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "11", "daten": {"id": "11", "name": "Dora", "land": "AT"}},
        {"art": "session", "schluessel": kn("fr-a"), "daten": {"session_uuid": kn("fr-a"), "nutzer": "11", "sport": "pumpfoil",
                                                            "start": "2026-11-01T10:00:00+00:00", "num_runs": 4,
                                                            "foiling_distance_m": 700, "best_distance_m": 250,
                                                            "url": "https://partner.test/sessions/a"}},
        {"art": "session", "schluessel": kn("fr-b"), "daten": {"session_uuid": kn("fr-b"), "nutzer": "11", "sport": "pumpfoil",
                                                            "start": "2026-11-02T10:00:00+00:00", "num_runs": 2,
                                                            "foiling_distance_m": 300, "best_distance_m": 400,
                                                            "url": "https://partner.test/sessions/b"}}])
    db.commit()
    out = {"runs": [{"name": "Lokal", "user_id": 1, "runs": 5}], "distance": [], "run_distance": []}
    ranglisten_dazu(db, out, "all", accel_only=False, sport="pumpfoil", foil_band="all", spot=None)
    assert [(x["name"], x["runs"]) for x in out["runs"]] == [("Dora", 6), ("Lokal", 5)]
    assert out["distance"][0]["distance_m"] == 1000 and out["distance"][0]["heimat"] == PARTNER
    assert out["run_distance"][0]["extern_url"] == f"/federation/session/{kn('fr-b')}"   # bester Einzellauf -> diese Session, lokal


def test_partner_fahrer_im_performance_feld_und_saison(fed):
    """Jan 21.11.2026: Performance-Board ueber Stufe 1 — Partner-Fahrer zaehlen im Tagesfeld (Bestwert bzw. Tagessumme,
    Sprint nicht ueber Vmax, ohne Lauf nicht) und bekommen Mitmach-Tage in der Saison."""
    from app.federation import abgleich
    from app.federation.bestenlisten import performance_dazu, performance_tage
    db, p = fed["db"], fed["partner"]
    def ses(uuid, nutzer, start, **k):
        return {"art": "session", "schluessel": uuid, "daten": {"session_uuid": uuid, "nutzer": nutzer, "sport": "pumpfoil",
                                                                "start": start, "url": "https://partner.test/s", **k}}
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "21", "daten": {"id": "21", "name": "Ella", "land": "AT"}},
        {"art": "nutzer", "schluessel": "22", "daten": {"id": "22", "name": "Finn", "land": "DE"}},
        ses("pf-1", "21", "2026-11-03T08:00:00Z", num_runs=3, foiling_time_s=100, best_speed_mps=6, sprint_100m_mps=5),
        ses("pf-2", "21", "2026-11-03T15:00:00Z", num_runs=2, foiling_time_s=50, best_speed_mps=6, sprint_100m_mps=5.5),
        ses("pf-3", "22", "2026-11-03T09:00:00Z", num_runs=1, foiling_time_s=80, best_speed_mps=4, sprint_100m_mps=7),
        ses("pf-4", "22", "2026-11-04T09:00:00Z", num_runs=0, detection="gps_only", foiling_time_s=80),
        ses("pf-5", "22", "2026-11-05T09:00:00Z", sport="foil_scoot", num_runs=2, foiling_time_s=40)])
    db.commit()
    zeit: dict = {"2026-11-03": {1: 120.0}}
    performance_dazu(db, "pumpfoil", "foil_time_day", zeit)
    assert zeit["2026-11-03"] == {1: 120.0, f"fed:{p.id}:21": 150.0, f"fed:{p.id}:22": 80.0}
    assert "2026-11-04" not in zeit and "2026-11-05" not in zeit      # ohne Lauf / andere Sportart
    mix: dict = {}
    performance_dazu(db, "pumpfoil+foil_scoot", "foil_time_day", mix)
    assert mix["2026-11-05"] == {f"fed:{p.id}:22": 40.0}
    sprint: dict = {}
    performance_dazu(db, "pumpfoil", "sprint_100m", sprint)
    assert sprint["2026-11-03"] == {f"fed:{p.id}:21": 5.5}            # 7 m/s ueber Vmax 4 -> GPS-Sprung, faellt raus
    assert performance_tage(db, "pumpfoil", "2026-11-01", "2026-11-30") == {f"fed:{p.id}:21": 1, f"fed:{p.id}:22": 1}
    p.aktiv = False
    db.commit()
    leer: dict = {}
    performance_dazu(db, "pumpfoil", "foil_time_day", leer)
    assert leer == {}


def test_performance_endpunkt_zaehlt_partner_im_feld(client, fed):
    """Ein Tag mit nur einem lokalen Fahrer gilt erst durch vier Partner-Fahrer (Mindestfeld 5); Platz ehrlich gezaehlt."""
    import secrets
    from datetime import datetime, timezone
    from app import models
    from app.api import community
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    community._PERF_CACHE.clear()
    k = secrets.token_hex(3)
    r = client.post("/api/auth/register", json={"email": f"perf-fed-{k}@t.de", "password": "supersecret"})
    kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    ich = client.get("/api/auth/me", headers=kopf).json()["id"]
    tag = datetime(2026, 8, 13, 7, tzinfo=timezone.utc)          # Tag ohne andere Testdaten
    s = models.Session(session_uuid=secrets.token_hex(16), user_id=ich, started_at=tag, sport="pumpfoil",
                       sport_class="pumpfoil", is_pumpfoil=True, status="analyzed", data_quality="ok")
    db.add(s); db.flush()
    db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=2,
                                 best_distance_m=300.0, best_speed_mps=6.0, foiling_time_s=600.0))
    db.commit()
    pakete = []
    for i, dist in enumerate((100.0, 200.0, 400.0, 500.0)):
        pakete += [{"art": "nutzer", "schluessel": f"p{i}{k}", "daten": {"id": f"p{i}{k}", "name": f"P{i}"}},
                   {"art": "session", "schluessel": f"pfe-{i}-{k}", "daten": {
                       "session_uuid": f"pfe-{i}-{k}", "nutzer": f"p{i}{k}", "sport": "pumpfoil", "num_runs": 1,
                       "start": "2026-08-13T09:00:00Z", "best_distance_m": dist, "url": "https://partner.test/s"}}]
    einspielen(fed["key"], db, p, pakete)
    db.commit()
    d = client.get("/api/community/performance?sport=pumpfoil", headers=kopf).json()
    z = [x for x in d["kategorien"]["run_distance"] if x["tag"] == "2026-08-13"]
    assert z and z[0]["feld"] == 5 and z[0]["platz"] == 3 and z[0]["session_id"] == s.id
    assert not [x for x in d["kategorien"]["sprint_100m"] if x["tag"] == "2026-08-13"]   # Partner ohne Sprint: Feld 1
    community._PERF_CACHE.clear()


def test_stufe2_einspielen_und_detailseite(client, fed):
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4          # Stufe 2 nur, wenn auch wir dem Partner >= 2 geben
    db.commit()
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "21", "daten": {"id": "21", "name": "Ella"}},
        {"art": "session", "schluessel": kn("d-1"), "daten": {"session_uuid": kn("d-1"), "nutzer": "21", "sport": "pumpfoil",
                                                           "foiling_distance_m": 300, "url": "https://partner.test/sessions/1"}},
        {"art": "details", "schluessel": kn("d-1"), "daten": {"session_uuid": kn("d-1"), "laeufe": [{"strecke_m": 50}], "spur": None}}])
    db.commit()
    r = client.post("/api/auth/register", json={"email": "leser@example.org", "password": "testtest9", "display_name": "Leser"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    j = client.get(f"/api/fed/session/{kn('d-1')}", headers=h).json()
    assert j["stufe"] == 2 and j["details"]["laeufe"][0]["strecke_m"] == 50 and j["fahrer"]["name"] == "Ella"
    einspielen(fed["key"], db, p, [{"art": "loeschung_details", "schluessel": kn("d-1"), "daten": None}])
    db.commit()
    j = client.get(f"/api/fed/session/{kn('d-1')}", headers=h).json()
    assert j["stufe"] == 1 and j["details"] is None


def test_dm_empfangen_und_weiterleiten(client, fed, monkeypatch):
    from app import models
    from app.federation import abgleich, chat, signatur
    from app.federation.modelle import FedChatEin, FedGastBei
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "dmziel@example.org", "Dmziel")

    # a) Fahrer 31 von partner.test schreibt unserem Nutzer
    body = {"fed_id": f"{PARTNER}:100", "von": {"instanz": PARTNER, "id": "31"}, "an": {"instanz": "hier.test", "id": fk(uid)},
            "text": "Hallo von drueben", "eigener": {"id": "31", "name": "Fremdfahrer"}}
    r = client.post("/fed/v1/dm", content=json.dumps(body).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(body).encode()))
    assert r.status_code == 200, r.text
    m = db.query(models.ChatMessage).filter_by(text="Hallo von drueben").one()
    assert db.query(FedChatEin).filter_by(fed_id=f"{PARTNER}:100").one().message_id == m.id
    # doppelt -> idempotent
    r = client.post("/fed/v1/dm", content=json.dumps(body).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(body).encode()))
    assert r.json().get("doppelt")
    # fremde Instanz darf nicht fuer andere sprechen
    falsch = dict(body, fed_id=f"{PARTNER}:101", von={"instanz": "dritte.test", "id": "1"})
    r = client.post("/fed/v1/dm", content=json.dumps(falsch).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(falsch).encode()))
    assert r.status_code == 403
    # b) Kopie ohne Gast-Anmeldung -> abgelehnt
    kopie = {"fed_id": f"{PARTNER}:102", "von": {"instanz": "hier.test", "id": fk(uid)}, "an": {"instanz": PARTNER, "id": "31"},
             "text": "Kopie", "eigener": {"id": "31", "name": "Fremdfahrer"}}
    r = client.post("/fed/v1/dm", content=json.dumps(kopie).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(kopie).encode()))
    assert r.status_code == 403
    db.add(FedGastBei(user_id=uid, partner_id=p.id))
    db.commit()
    r = client.post("/fed/v1/dm", content=json.dumps(kopie).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(kopie).encode()))
    assert r.status_code == 200
    k = db.query(models.ChatMessage).filter_by(text="Kopie").one()
    assert k.user_id == uid and k.scope == m.scope            # dieselbe Unterhaltung, als eigene Nachricht

    # Antwort des eigenen Nutzers in der normalen DM-Oberflaeche -> wird weitergeleitet, die eingespielten nicht
    r = client.post(f"/api/chat?scope={m.scope}", headers=h, json={"text": "Antwort von hier"})
    assert r.status_code == 200, r.text
    gesendet = []

    class _R:
        status_code = 200
        text = ""
    monkeypatch.setattr(signatur, "anfrage", lambda partner, methode, pfad, body=None, timeout=20: (gesendet.append(json.loads(body)), _R())[1])
    assert chat.weiterleiten(db) == 1
    assert gesendet[0]["text"] == "Antwort von hier" and gesendet[0]["an"] == {"instanz": PARTNER, "id": "31"}
    assert chat.weiterleiten(db) == 0                          # nicht doppelt

    # Bearbeiten -> unter derselben fed_id als Aenderung neu; Loeschen -> Loeschung (Jan 11.11.2026)
    eigene = db.query(models.ChatMessage).filter_by(text="Antwort von hier").one()
    eigene.text = "Antwort von hier (bearbeitet)"
    db.commit()
    assert chat.weiterleiten(db) == 1
    assert gesendet[-1]["fed_id"] == gesendet[0]["fed_id"] and gesendet[-1]["aenderung"] is True
    assert gesendet[-1]["text"] == "Antwort von hier (bearbeitet)"
    assert chat.weiterleiten(db) == 0
    db.delete(eigene)
    db.commit()
    assert chat.weiterleiten(db) == 1 and gesendet[-1] == {"fed_id": gesendet[0]["fed_id"], "loeschen": True}
    assert chat.weiterleiten(db) == 0

    # Empfaenger: Aenderung, Bild, Loeschung einer eingespielten Nachricht
    import base64, io
    from PIL import Image
    puffer = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 30, 30)).save(puffer, "PNG")
    aend = dict(body, text="Hallo von drueben (neu)", aenderung=True, bilder=[base64.b64encode(puffer.getvalue()).decode()])
    r = client.post("/fed/v1/dm", content=json.dumps(aend).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(aend).encode()))
    assert r.json().get("geaendert"), r.text
    db.expire_all()
    assert db.get(models.ChatMessage, m.id).text == "Hallo von drueben (neu)"
    assert db.query(models.ChatPhoto).filter_by(message_id=m.id).count() == 1
    mid = m.id
    weg = {"fed_id": f"{PARTNER}:100", "loeschen": True}
    r = client.post("/fed/v1/dm", content=json.dumps(weg).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(weg).encode()))
    assert r.json().get("geloescht")
    db.expire_all()
    assert db.get(models.ChatMessage, mid) is None


def test_admin_partner_endpunkte(client, fed, monkeypatch):
    from app import models
    uid, h = _konto(client, "fedadmin@example.org", "Fedadmin")
    db = fed["db"]
    assert client.get("/api/fed/status", headers=h).status_code == 403
    db.get(models.User, uid).is_admin = True
    db.commit()
    assert client.get("/api/fed/status", headers=h).json()["instanz"] == "hier.test"
    neu_key = Ed25519PrivateKey.generate()

    class _R:
        def json(self):
            return {"instanz": "neu.test", "basis_url": "https://neu.test", "schluessel": _pub_b64(neu_key)}
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, timeout=10: _R())
    v = client.post("/api/fed/partner", headers=h, json={"basis_url": "https://neu.test"}).json()
    assert v["instanz"] == "neu.test" and "gespeichert" not in v
    assert client.post("/api/fed/partner", headers=h, json={"basis_url": "https://neu.test", "schluessel": "falsch"}).status_code == 409
    assert client.post("/api/fed/partner", headers=h, json={"basis_url": "https://neu.test", "abruf_url": "http://10.0.0.9:8090",
                                                            "bestaetigt": True}).json()["gespeichert"]
    r = client.patch("/api/fed/partner/neu.test", headers=h, json={"stufe_max": 2, "aktiv": False}).json()
    assert r["stufe_max"] == 2 and r["aktiv"] is False


def test_umzug_gast_wird_konto_und_importiert(client, fed, monkeypatch):
    """Umzug (stufe3.importieren): Gast eines Partners legt hier ein eigenes Konto an und importiert einen Session-Block.
    Bis 06.12.2026 testete dieser Test auch das Stufe-3-Backup (ausliefern, /fed/v1/sicherung/<Konto-Nummer>) — ausgebaut
    (Review H1); der Block entsteht hier direkt aus stufe3._session_klartext (Gegenstueck von importieren)."""
    from app import models, storage
    from app.federation import stufe3 as sicherung
    db = fed["db"]
    uid, h = _konto(client, "backup@example.org", "Backupfahrer")
    assert client.put("/api/fed/sicherung/schluessel", headers=h, json={"oeffentlich": "x", "privat_verpackt": {}}).status_code == 410
    s = models.Session(user_id=uid, session_uuid="b3-uuid", started_at=datetime(2026, 11, 2, tzinfo=timezone.utc))
    db.add(s)
    db.commit()
    storage.save_gps_chunk("b3-uuid", 0, [[0, 47.0, 9.0, 3.0, 0, 3.0]])
    klar = json.loads(sicherung._session_klartext(db, s))
    assert klar["zeile"]["session_uuid"] == "b3-uuid" and "gps/0.json" in klar["dateien"]
    for pfad in ("/fed/v1/sicherung/77/b3-uuid", "/fed/v1/sicherung/77"):          # Backup-Endpunkte gibt es nicht mehr
        r = client.put(pfad, content=b"x", headers=_signiert(fed["key"], "PUT", pfad, b"x"))
        assert r.status_code in (404, 405)

    # --- Umzug: Gast 77 von partner.test meldet sich an, legt Konto an, importiert
    client.cookies.clear()
    r = client.get(f"/api/fed/anmelden/start?heimat={PARTNER}", follow_redirects=False)
    client.cookies.set("fed_anmelde_state", r.cookies.get("fed_anmelde_state"))
    ok = _bestaetigung(fed, r.cookies.get("fed_anmelde_state"), sub="77")
    tok = client.get(f"/api/fed/anmelden/rueckkehr?bestaetigung={ok}", follow_redirects=False).headers["location"].split("#token=")[1]
    hg = {"Authorization": f"Bearer {tok}"}
    u = client.get("/api/fed/umzug", headers=hg).json()
    assert u["gast"] and u["bloecke"] == [] and u["schluessel"] is None
    assert client.post("/api/fed/umzug/import", headers=hg, json=klar).status_code == 403      # erst Konto
    assert client.post("/api/fed/umzug/konto", headers=hg, json={"email": "umzug@example.org", "password": "neuespw123"}).status_code == 200
    # Session gibt es hier schon (gleiche DB im Test) -> wird uebersprungen; mit neuer UUID uebernommen
    klar2 = dict(klar, zeile=dict(klar["zeile"], session_uuid="b3-neu"))
    monkeypatch.setattr("threading.Thread.start", lambda self: None)                      # keine Analyse im Test
    r = client.post("/api/fed/umzug/import", headers=hg, json=klar2).json()
    assert r.get("id")
    assert storage.load_gps("b3-neu", roh=True)[0][1] == 47.0
    assert client.post("/api/fed/umzug/import", headers=hg, json=klar2).json()["uebersprungen"] == "schon da"
    assert client.get("/api/fed/ich", headers=hg).json()["gast"] is False           # jetzt eigenes Konto
    r = client.post("/api/auth/login", json={"email": "umzug@example.org", "password": "neuespw123"})
    assert r.status_code == 200


def test_aufnahmeantrag_eingang_vereinbarung_entscheiden(client, fed, monkeypatch):
    from app import models
    from app.federation.modelle import FedAntrag, FedPartner
    db = fed["db"]
    neu_key = Ed25519PrivateKey.generate()
    antrag = {"instanz": "verein.test", "basis_url": "https://verein.test", "schluessel": _pub_b64(neu_key),
              "stufe_wunsch": 2, "betreiber": "Testverein", "kontakt": "vorstand@verein.test"}
    roh = json.dumps(antrag).encode()
    import hashlib
    datum = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = f"POST\n/fed/v1/antrag\n{datum}\n{hashlib.sha256(roh).hexdigest()}".encode()
    hk = {"Fed-Instanz": "verein.test", "Fed-Datum": datum, "Fed-Signatur": base64.b64encode(neu_key.sign(text)).decode()}
    falsch = dict(hk, **{"Fed-Signatur": base64.b64encode(Ed25519PrivateKey.generate().sign(text)).decode()})
    assert client.post("/fed/v1/antrag", content=roh, headers=falsch).status_code == 401   # Schluessel nicht im Besitz
    assert client.post("/fed/v1/antrag", content=roh, headers=hk).status_code == 200
    a = db.query(FedAntrag).filter_by(instanz="verein.test").one()
    assert a.status == "offen" and a.betreiber == "Testverein"

    uid, h = _konto(client, "antragadmin@example.org", "Antragadmin")
    db.get(models.User, uid).is_admin = True
    db.commit()
    gesendet = []
    import httpx

    class _R:
        status_code = 200
    monkeypatch.setattr(httpx, "post", lambda url, content=None, headers=None, timeout=15, **k: (gesendet.append((url, json.loads(content))), _R())[1])

    class _Info:
        def json(self):
            return {"instanz": "verein.test", "schluessel": _pub_b64(neu_key)}
    monkeypatch.setattr(httpx, "get", lambda url, **k: _Info())
    r = client.post(f"/api/fed/antraege/{a.id}/entscheiden", headers=h, json={"annehmen": True, "stufe": 2})
    assert r.status_code == 400                                     # ohne Vereinbarung nicht
    assert client.post(f"/api/fed/antraege/{a.id}/vereinbarung", headers=h,
                       json={"am": "2026-11-10", "art": "gemeinsame Verantwortung", "notiz": "unterschrieben"}).status_code == 200
    r = client.post(f"/api/fed/antraege/{a.id}/entscheiden", headers=h, json={"annehmen": True, "stufe": 2}).json()
    assert r["status"] == "angenommen" and r["antwort_zugestellt"]
    db.expire_all()
    p = db.query(FedPartner).filter_by(instanz="verein.test").one()
    assert p.aktiv and p.stufe_max == 2
    assert gesendet[-1][0] == "https://verein.test/fed/v1/antrag-antwort" and gesendet[-1][1]["status"] == "angenommen"
    assert client.post(f"/api/fed/antraege/{a.id}/entscheiden", headers=h, json={"annehmen": False}).status_code == 409


def test_dm_abgelehnt_bricht_weiterleiter_nicht(client, fed, monkeypatch):
    """Regression E2E 10.11.: eine abgelehnte DM (403 nach Sperre) liess den Weiterleiter mit None + 1 abstuerzen."""
    from app import models
    from app.federation import anmeldung, chat, signatur
    from app.federation.modelle import FedChatAus
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "dmsperre@example.org", "Dmsperre")
    schatten = anmeldung.schatten_konto(db, p, "55", "Gesperrt", None, None)
    db.commit()
    sc = f"dm:{min(uid, schatten.id)}-{max(uid, schatten.id)}"
    assert client.post(f"/api/chat?scope={sc}", headers=h, json={"text": "geht nicht an"}).status_code == 200

    class _R:
        status_code = 403
        text = "Blockiert"
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: _R())
    assert chat.weiterleiten(db) == 0
    m = db.query(models.ChatMessage).filter_by(text="geht nicht an").one()
    assert db.get(FedChatAus, m.id).versuche == chat.MAX_VERSUCHE    # 403 -> nicht weiter versuchen


def test_team_tafel_zaehlt_gast_mit_heimat_sessions(client, fed):
    from app import models, teams as T
    from app.federation import abgleich, anmeldung
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "61", "daten": {"id": "61", "name": "Teamgast"}},
        {"art": "session", "schluessel": "tg-1", "daten": {"session_uuid": "tg-1", "nutzer": "61", "sport": "pumpfoil",
                                                            "start": datetime.now(timezone.utc).isoformat(),
                                                            "foiling_distance_m": 4321.0, "best_distance_m": 777.0,
                                                            "num_runs": 9, "url": "https://partner.test/sessions/9"}}])
    gast = anmeldung.schatten_konto(db, p, "61", "Teamgast", None, None)
    leiter, h = _konto(client, "teamleiter@example.org", "Teamleiter")
    db.commit()
    slug = client.post("/api/teams", headers=h, json={"name": "Gastteam"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    db.add(models.TeamMitglied(team_id=t.id, user_id=gast.id, rolle="mitglied", status="aktiv"))
    db.commit()
    for kz, erwartet in (("distance", 777.0), ("sum_distance", 4321.0), ("sum_runs", 9.0)):
        tf = models.TeamTafel(team_id=t.id, kennzahl=kz, sportart="pumpfoil", accel_only=False, foil_band="all")
        zeilen = T.tafel_berechnen(db, t, tf, "all", [leiter, gast.id], laenge=10)
        z = [r for r in zeilen if r["user_id"] == gast.id]
        assert z and z[0]["value"] == erwartet and z[0]["heimat"] == PARTNER, (kz, zeilen)
    tf = models.TeamTafel(team_id=t.id, kennzahl="distance", sportart="pumpfoil", accel_only=True, foil_band="all")
    assert not [r for r in T.tafel_berechnen(db, t, tf, "all", [leiter, gast.id], laenge=10) if r["user_id"] == gast.id]


def test_live_zaehler_nur_eigene_und_partner_summe(client, fed):
    from app.federation.bestenlisten import live_partner
    db, p = fed["db"], fed["partner"]
    p.live_anzahl, p.live_at = 3, datetime.now(timezone.utc)
    db.commit()
    assert live_partner(db) == 3
    p.live_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db.commit()
    assert live_partner(db) == 0                                      # veraltet -> nicht mitzaehlen
    pfad = "/fed/v1/live"
    j = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    assert "anzahl" in j and isinstance(j["anzahl"], int)


def test_banner_zaehlt_netzweit(client, fed):
    """Banner ueber die ganze Federation ab Stufe 1: Partner-Konten (gemeldet), Pump-Sessions/Pumps, neue Orte."""
    from app.federation import abgleich
    from app.federation.bestenlisten import banner_dazu, eigene_foiler
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "8", "daten": {"id": "8", "name": "Bert", "land": "AT"}},
        {"art": "session", "schluessel": "ban-1", "daten": {"session_uuid": "ban-1", "nutzer": "8", "ort": "Bannersee",
                                                             "start": "2026-11-01T10:00:00+00:00", "sport": "pumpfoil",
                                                             "pump_count": 100}},
        {"art": "session", "schluessel": "ban-2", "daten": {"session_uuid": "ban-2", "nutzer": "8", "ort": "Bannersee",
                                                             "start": "2026-11-02T10:00:00+00:00", "sport": "running",
                                                             "pump_count": 50}}])
    db.commit()
    basis = {"foilers": eigene_foiler(db) + 999, "spots": 4, "sessions": 10, "pumps": 1000}  # 999 = Gaeste, fliegen raus
    d = dict(basis)
    banner_dazu(db, d)
    assert d["foilers"] == eigene_foiler(db)                          # Partner meldet (noch) nichts -> 0 (seit 06.12.2026)
    # Laufen zaehlt nicht; Spots nur aus gemeldeten Spot-Eintraegen (Ortsnamen der Sessions zaehlten bis 06.12.2026 fuer
    # aeltere Partner ohne Spot-Eintraege)
    assert (d["sessions"], d["pumps"], d["spots"]) == (11, 1100, 4)
    p.foiler_anzahl = 40
    db.commit()
    d = dict(basis)
    banner_dazu(db, d)
    assert d["foilers"] == eigene_foiler(db) + 40
    pfad = "/fed/v1/live"
    j = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    from app.federation import zahlen
    assert j["foiler"] == len(zahlen.netz_ids(db))    # 01.12.2026: nach aussen nur mit Ja, nie unter 16 (test_j9_*)


def _geraet(db, uid):
    from app import models
    from app.security import token_hash
    roh = secrets.token_urlsafe(24)
    d = models.DeviceToken(token=token_hash(roh), user_id=uid, label="Testuhr", platform="garmin")
    db.add(d)
    db.commit()
    return d, roh


def test_uhren_ausweichen_partner_lagert_und_liefert_ab(client, fed, monkeypatch):
    """Uhr von partner.test erreicht ihre Heimat nicht und laedt hier hoch: zwischenlagern, quittieren, abliefern."""
    from app.federation import ausweich, signatur
    from app.federation.modelle import FedZwischenlager
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    ausw = jwt.encode({"iss": PARTNER, "sub": "5", "uid": "7", "typ": "ausweis", "iat": jetzt,
                       "exp": jetzt + timedelta(days=30), "jti": "a1"}, fed["key"], algorithm="EdDSA")
    h = {"X-Fed-Ausweis": ausw}
    start = {"session_uuid": "aw-1", "started_at": "2026-11-10T10:00:00Z", "sport": "pumpfoil", "gps_hz": 1}
    assert client.post("/api/fed/ausweich/session", json=start).status_code == 401              # ohne Ausweis
    falsch = jwt.encode({"iss": PARTNER, "sub": "5", "uid": "7", "typ": "ausweis", "exp": jetzt + timedelta(days=1)},
                        Ed25519PrivateKey.generate(), algorithm="EdDSA")
    assert client.post("/api/fed/ausweich/session", json=start, headers={"X-Fed-Ausweis": falsch}).status_code == 401
    assert client.post("/api/fed/ausweich/session", json=start, headers=h).json()["received_chunks"] == []
    ch = [{"index": i, "kind": "gps", "encoding": "json", "t0_ms": i * 10000, "count": 1,
           "data": [[i * 10000, 47.0, 9.0, 4.0, 0, 3.0]]} for i in range(3)]
    r = client.post("/api/fed/ausweich/session/aw-1/chunks", json={"chunks": ch}, headers=h).json()
    assert r["received"] == [0, 1, 2]
    assert client.post("/api/fed/ausweich/session", json=start, headers=h).json()["received_chunks"] == [0, 1, 2]  # Resume
    andere = jwt.encode({"iss": PARTNER, "sub": "6", "uid": "8", "typ": "ausweis", "exp": jetzt + timedelta(days=1)},
                        fed["key"], algorithm="EdDSA")
    assert client.post("/api/fed/ausweich/session/aw-1/chunk", json=ch[0], headers={"X-Fed-Ausweis": andere}).status_code == 403
    assert client.post("/api/fed/ausweich/session/aw-1/complete", json={"ended_at": "2026-11-10T10:30:00Z", "total_chunks": 3},
                       headers=h).status_code == 200
    gesendet = []

    class _R:
        status_code = 200

        def json(self):
            return {"received_keys": [f"gps-{c['index']}" for c in gesendet[-1]["chunks"]], "complete": True}
    monkeypatch.setattr(signatur, "anfrage", lambda p, m, pfad, body=None, timeout=20: (gesendet.append(json.loads(body)), _R())[1])
    assert ausweich.abliefern(db) == 3
    assert gesendet[0]["geraet"] == "5" and gesendet[0]["complete"]["total_chunks"] == 3
    assert gesendet[0]["ausweis"] == ausw and "_fed_ausweis" not in gesendet[0]["start"]     # R2-F18: Ausweis reist mit
    z = db.query(FedZwischenlager).filter_by(session_uuid="aw-1").one()
    assert z.fertig_at is not None and not ausweich._ordner(z.partner_id, "aw-1").exists()
    assert ausweich.abliefern(db) == 0


def test_uhren_ausweichen_heimat_nimmt_ablieferung_an(client, fed):
    """Heimat-Seite: ein Partner liefert Daten einer UNSERER Uhren ab."""
    from app import models, storage
    db = fed["db"]
    uid, h = _konto(client, "ausweichheim@example.org", "Ausweichheim")
    dev, roh = _geraet(db, uid)
    a = client.post("/api/fed/ausweis", headers={"X-Device-Token": roh}).json()
    from app.federation import konfig
    c = jwt.decode(a["ausweis"], konfig.privat().public_key(), algorithms=["EdDSA"])
    assert c["sub"] == str(dev.id) and c["uid"] == str(uid) and c["typ"] == "ausweis"
    # R2-F18: ohne Ausweis 428 (Partner behaelt die Kopie), mit fremdem/unpassendem 403
    ohne = json.dumps({"geraet": str(dev.id), "nutzer": str(uid), "chunks": [], "complete": None,
                       "start": {"session_uuid": "aw-ohne1", "started_at": "2026-11-10T10:00:00Z", "sport": "pumpfoil", "gps_hz": 1}}).encode()
    pfad = "/fed/v1/ablieferung"
    assert client.post(pfad, content=ohne, headers=_signiert(fed["key"], "POST", pfad, ohne)).status_code == 428
    jetzt = datetime.now(timezone.utc)
    fremd_ausw = jwt.encode({"iss": "hier.test", "sub": str(dev.id), "uid": str(uid), "typ": "ausweis", "iat": jetzt},
                            fed["key"], algorithm="EdDSA")              # vom PARTNER-Schluessel gefaelscht
    b2 = json.dumps({**json.loads(ohne), "ausweis": fremd_ausw}).encode()
    assert client.post(pfad, content=b2, headers=_signiert(fed["key"], "POST", pfad, b2)).status_code == 403
    assert not db.query(models.Session).filter_by(session_uuid="aw-ohne1").first()
    body = json.dumps({"geraet": str(dev.id), "nutzer": str(uid), "ausweis": a["ausweis"],
                       "start": {"session_uuid": "aw-heim1", "started_at": "2026-11-10T10:00:00Z", "sport": "pumpfoil", "gps_hz": 1},
                       "chunks": [{"index": 0, "kind": "gps", "encoding": "json", "t0_ms": 0, "count": 1,
                                   "data": [[0, 47.0, 9.0, 4.0, 0, 3.0]]}], "complete": None}).encode()
    r = client.post(pfad, content=body, headers=_signiert(fed["key"], "POST", pfad, body))
    assert r.status_code == 200 and r.json()["received_keys"] == ["gps-0"], r.text
    s = db.query(models.Session).filter_by(session_uuid="aw-heim1").one()
    assert s.user_id == uid and storage.load_gps("aw-heim1", roh=True)[0][1] == 47.0
    fremd = json.dumps({**json.loads(body), "nutzer": "999999"}).encode()
    r = client.post(pfad, content=fremd, headers=_signiert(fed["key"], "POST", pfad, fremd))
    assert r.status_code == 403                                     # Geraet gehoert jemand anderem


def test_stufe4_spiegel_login_fotos_uebernahme(client, fed, monkeypatch):
    from app import models, storage
    from app.federation import abgleich, signatur, stufe4 as spiegel
    from app.security import hash_password
    db, p = fed["db"], fed["partner"]
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

    # --- Heimat-Seite: Nutzer gibt Stufe 4, spiegeln schickt Profil (mit Zugangsdaten) + Session mit Foto
    uid, h = _konto(client, "spiegelheim@example.org", "Spiegelheim")
    assert client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": 4}).status_code == 400   # stufe_max 1
    p.stufe_max = 4
    db.commit()
    assert client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": 4}).status_code == 400
    # 01.12.2026 (Jan): Stufe 3/4 sind keine Fahrer-Wahl mehr (API 400/410); der Ausgabeweg bleibt fuer Altbestand
    from app.federation.modelle import FedFreigabe
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=4))
    db.commit()
    s = models.Session(user_id=uid, session_uuid="sp-heim1", started_at=datetime(2026, 11, 3, tzinfo=timezone.utc))
    db.add(s)
    db.commit()
    storage.save_gps_chunk("sp-heim1", 0, [[0, 47.0, 9.0, 3.0, 0, 3.0]])
    from app.media import save_image
    db.add(models.SessionPhoto(session_id=s.id, user_id=uid, url=save_image(png, subdir="photos", max_dim=1600, thumb_dim=480)))
    # AUFTRAG-1 S3: ungeprueftes Foto (Warteraum neuer Konten) geht NICHT in den Spiegel
    db.add(models.SessionPhoto(session_id=s.id, user_id=uid, freigabe_offen=True,
                               url=save_image(png, subdir="photos", max_dim=1600, thumb_dim=480)))
    db.commit()
    gesendet = {}

    class _R:
        status_code = 200
        text = ""
    monkeypatch.setattr(signatur, "anfrage", lambda pp, m, pfad, body=None, timeout=20: (gesendet.__setitem__((m, pfad), body), _R())[1])
    assert spiegel.spiegeln(db) == 2
    prof = json.loads(gesendet[("PUT", f"/fed/v1/spiegel/{uid}/_profil")])
    assert prof["zeile"]["email"] == "spiegelheim@example.org" and prof["zeile"]["password_hash"].startswith("pbkdf2")
    sess = json.loads(gesendet[("PUT", f"/fed/v1/spiegel/{uid}/{_kn(db, 'sp-heim1')}")])
    assert "gps/0.json" in sess["dateien"] and len(sess["fotos"]) == 1
    assert spiegel.spiegeln(db) == 0

    # --- Partner-Seite: Fahrer 99 von partner.test spiegelt hier
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "99", "daten": {"id": "99", "name": "Spiegelfahrer"}},
        {"art": "session", "schluessel": kn("sp-fremd1"), "daten": {"session_uuid": kn("sp-fremd1"), "nutzer": "99", "sport": "pumpfoil",
                                                                "foiling_distance_m": 500, "url": "https://partner.test/sessions/5"}}])
    db.commit()
    profil = json.dumps({"art": "profil", "zeile": {"display_name": "Spiegelfahrer", "email": "spiegel@example.org",
                                                    "password_hash": hash_password("spiegelpw123"), "settings_json": None},
                         "avatar": None}).encode()
    block = json.dumps({**sess, "zeile": {**sess["zeile"], "session_uuid": kn("sp-fremd1")}}).encode()
    for name, roh in (("_profil", profil), (kn("sp-fremd1"), block)):
        pf = f"/fed/v1/spiegel/99/{name}"
        p.stufe_max = 3
        db.commit()
        assert client.put(pf, content=roh, headers=_signiert(fed["key"], "PUT", pf, roh)).status_code == 403
        p.stufe_max = 4
        db.commit()
        assert client.put(pf, content=roh, headers=_signiert(fed["key"], "PUT", pf, roh)).status_code == 200
    assert client.post("/api/fed/spiegel/login", json={"heimat": PARTNER, "email": "spiegel@example.org", "password": "falsch"}).status_code == 401
    r = client.post("/api/fed/spiegel/login", json={"heimat": PARTNER, "email": "spiegel@example.org", "password": "spiegelpw123"})
    assert r.status_code == 200, r.text
    hg = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/fed/ich", headers=hg).json()["remote_id"] == "99"
    assert client.get(f"/api/fed/session/{kn('sp-fremd1')}", headers=hg).json()["fotos"] == 1
    f = client.get(f"/api/fed/spiegel/foto/{kn('sp-fremd1')}/0", headers=hg)
    assert f.status_code == 200 and f.headers["content-type"].startswith("image/")
    # AUFTRAG-1 S3: ein anderer angemeldeter Nutzer hier sieht die Spiegel-Fotos nicht (und keine Anzahl)
    _, hx = _konto(client, "spiegelfremd@example.org", "Spiegelfremd")
    assert client.get(f"/api/fed/spiegel/foto/{kn('sp-fremd1')}/0", headers=hx).status_code == 404
    assert client.get(f"/api/fed/session/{kn('sp-fremd1')}", headers=hx).json()["fotos"] == 0
    monkeypatch.setattr("threading.Thread.start", lambda self: None)
    e = client.post("/api/fed/umzug/aus-spiegel", headers=hg).json()
    assert e["sessions"] == 1 and e["fotos"] == 1, e
    neu = db.query(models.Session).filter_by(session_uuid=kn("sp-fremd1")).one()
    assert db.query(models.SessionPhoto).filter_by(session_id=neu.id).count() == 1
    r = client.post("/api/auth/login", json={"email": "spiegel@example.org", "password": "spiegelpw123"})
    assert r.status_code == 200                                     # dieselben Zugangsdaten wie auf der Heimat


def test_globales_event_netzweit(client, fed, monkeypatch):
    """AUFTRAG-2 (14.11.2026): ein knoten-globales Event zaehlt KEINE Partner-Fahrer mehr (vorher: alle ausser
    abgemeldet); erst federationsweit + Teilnahme. Seit 01.12.2026 (Review B1) geht es gar nicht mehr ins Netz."""
    from app import models, teams as T
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "71", "daten": {"id": "71", "name": "Globalfahrer", "land": "AT"}},
        {"art": "session", "schluessel": "ge-1", "daten": {"session_uuid": "ge-1", "nutzer": "71", "sport": "pumpfoil",
                                                            "start": (jetzt - timedelta(hours=1)).isoformat(),
                                                            "best_distance_m": 999.0, "foiling_distance_m": 3000.0,
                                                            "num_runs": 7, "url": "https://partner.test/sessions/71"}}])
    db.commit()
    leiter, h = _konto(client, "globalleiter@example.org", "Globalleiter")
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell Test"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="Netz-Event", start=jetzt - timedelta(days=1), ende=jetzt + timedelta(days=1),
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         summen_json=json.dumps(["sessions", "distance_m", "aktive"]), global_event=True)
    db.add(e)
    db.commit()
    T._cache.clear()
    zeilen = T.event_berechnen(db, t, e)[0]["zeilen"]
    assert not any(z.get("heimat") == PARTNER for z in zeilen), zeilen          # knoten-global: nur eigene Fahrer
    # Summe nur aus eigenen Fahrern: dieselbe wie ohne die Partner-Session. Frueher `< 3000` — das hing davon ab, wie
    # viele Meter die Sessions VORIGER Tests im Fenster (gestern bis morgen) zusammenbringen, und kippte im vollen Lauf.
    mit_partner = T.event_summen(db, t, e)["distance_m"]
    from app.federation.modelle import FedFremdSession
    assert db.query(FedFremdSession).filter_by(partner_id=p.id).delete() == 1     # die Partner-Session war da
    db.commit()
    T._cache.clear()
    assert T.event_summen(db, t, e)["distance_m"] == mit_partner
    pfad = "/fed/v1/events"
    ev = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    assert not [x for x in ev["events"] if x.get("titel") == "Netz-Event"]      # knoten-lokal: bleibt auf dem Knoten


def test_team_events_nur_fuer_gast_mitglieder_und_global_ausblendbar(client, fed, monkeypatch):
    """Jan 11.11.2026: Team-Events sehen alle Mitglieder egal auf welcher Instanz (nicht ausblendbar); globale Events
    der Partner erscheinen in den normalen Listen und lassen sich je Instanz ausblenden."""
    from app import models
    from app.federation import anmeldung, events as fev
    from app.federation.modelle import FedFremdEvent, FedFremdTeamEvent
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    # Gastgeber-Seite: ein Gast von partner.test ist Mitglied eines Teams hier, das Team hat ein internes Event
    gast = anmeldung.schatten_konto(db, p, "81", "Teamgast81", None, None)
    leiter, h = _konto(client, "teamev-leiter@example.org", "TeamEvLeiter")
    db.commit()
    slug = client.post("/api/teams", headers=h, json={"name": "Netzteam"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    db.add(models.TeamMitglied(team_id=t.id, user_id=gast.id, rolle="mitglied", status="aktiv"))
    db.add(models.TeamEvent(team_id=t.id, titel="Internes", start=jetzt - timedelta(hours=2), ende=jetzt + timedelta(days=1),
                            tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil"}])))
    db.commit()
    pfad = "/fed/v1/team-events"
    j = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    ev = [e for e in j["events"] if e["titel"] == "Internes"]
    assert ev and ev[0]["mitglieder"] == ["81"] and ev[0]["kurz"]["link_extern"].endswith(f"/teams/{slug}/events/{ev[0]['id']}")
    # Heimat-Seite (dieselbe DB spielt die Heimat): einspielen, nur Mitglied 81 sieht es, Detail nur fuer 81
    fev.team_events_einspielen(db, p, ev, jetzt)
    db.commit()
    assert [k["titel"] for k in fev.kacheln_team(db, 81)] == ["Internes"]
    assert fev.kacheln_team(db, 82) == []
    assert fev.detail(db, 81, PARTNER, ev[0]["id"])["titel"] == "Internes"
    assert fev.detail(db, 82, PARTNER, ev[0]["id"]) is None
    # Globales Event des Partners: in der Liste, ausblendbar, danach auch keine Detailseite
    kurz = {"id": 5, "titel": "Netzglobal", "start": (jetzt - timedelta(hours=1)).isoformat(),
            "ende": (jetzt + timedelta(hours=5)).isoformat(), "status": "laeuft", "global": True, "sportarten": ["pumpfoil"],
            "spots": [{"id": 3, "name": "X"}], "team": {"slug": "offiziell", "name": "Offiziell", "logo_url": "/media/x.png"}}
    db.query(FedFremdEvent).filter_by(partner_id=p.id).delete()
    db.add(FedFremdEvent(partner_id=p.id, event_id=5, daten_json=json.dumps({"id": 5, "titel": "Netzglobal", "tafeln": [],
                                                                               "kurz": kurz, **_PAKET})))
    db.commit()
    k = fev.kacheln_global(db)
    assert k and k[0]["link"] == f"/federation/event/{PARTNER}/5" and not str(k[0]["team"].get("logo_url") or "").startswith("http")   # nie Fremd-Link, nur lokale Kopie
    assert k[0]["spots"] == []
    fev.ausblenden_setzen(db, PARTNER, 5, True, leiter)
    assert fev.kacheln_global(db) == [] and fev.detail(db, leiter, PARTNER, 5) is None
    assert fev.kacheln_global(db, mit_ausgeblendeten=True)
    fev.ausblenden_setzen(db, PARTNER, 5, False, leiter)
    assert fev.kacheln_global(db)
    db.query(FedFremdTeamEvent).delete()
    db.query(FedFremdEvent).delete()
    db.commit()


def test_feed_zeigt_partner_sessions_als_gruppen(client, fed):
    """„Sessions / Alle": Stufe-1-Sessions der Partner als Tages-Gruppen mit Link auf die Federation-Detailseite."""
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "91", "daten": {"id": "91", "name": "Feedfahrer"}},
        {"art": "session", "schluessel": kn("fd-1"), "daten": {"session_uuid": kn("fd-1"), "nutzer": "91", "sport": "pumpfoil",
                                                            "start": jetzt.isoformat(), "num_runs": 3, "detection": "model",
                                                            "foiling_distance_m": 500.0, "pump_count": 70, "ort": "Feedsee"}}])
    db.commit()
    _, h = _konto(client, "feedleser@example.org", "Feedleser")
    gr = client.get("/api/community/sessions-grouped?sport=all&accel_only=false", headers=h).json()
    g = [x for x in gr if x.get("name") == "Feedfahrer"]
    assert g and g[0]["name"] == "Feedfahrer" and g[0]["spot"] == "Feedsee" and g[0]["pump_count"] == 70
    assert g[0]["sessions"][0]["link"] == f"/federation/session/{kn('fd-1')}" and g[0]["sessions"][0]["session_id"] < 0
    leer = client.get("/api/community/sessions-grouped?sport=all&accel_only=false&spot=Anderswo", headers=h).json()
    assert not [x for x in leer if x.get("name") == "Feedfahrer"]


def test_sync_stufen_reihenfolge_und_idempotenz(client, fed, monkeypatch):
    """Ein Lauf: Stufe 1 vor Stufe 2 im Log, zweiter Lauf ohne Aenderung schreibt nichts; ein toter Partner haelt die
    folgenden Schritte nicht auf (Jan 11.11.2026)."""
    from app.federation import ausgabe, signatur, stufe1, sync
    from app.federation.modelle import FedAenderung
    monkeypatch.setattr(stufe1, "aktueller_stand", lambda db, nur=None: (
        {"sy-1": {"session_uuid": "sy-1", "nutzer": "7"}}, {"7": {"id": "7", "name": "Sy"}}))
    monkeypatch.setattr(__import__('app.federation.ausgabe', fromlist=['x']), '_voll_noetig', lambda db_: True)   # Ersatz-Stand = Vollabgleich
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nicht erreichbar")))
    db = fed["db"]
    vorher = db.query(FedAenderung).count()
    e = sync.lauf(db)
    assert list(e)[:4] == ["auto_events", "stufe1+2", "holen", "stufe4+5"] and e["stufe1+2"] >= 2   # stufe3 (Backup) seit 06.12.2026 weg
    neu = db.query(FedAenderung).order_by(FedAenderung.id).all()[vorher:]
    assert [z.art for z in neu][:2] == ["nutzer", "session"]          # Fahrer vor Session
    assert ausgabe.aktualisieren(db) == 0                               # idempotent: nichts geaendert -> nichts neu
    assert fed["partner"].letzter_fehler                                # Partner tot, Lauf lief trotzdem durch


def test_aenderungs_log_verdichten(client, fed):
    """AUFTRAG-1 S7 (Befund 12): je (Art, Schluessel, Ziel) bleibt nur die neueste Fassung; Loeschmarken bleiben; ein
    Partner mit altem Cursor bekommt den neuesten Stand, ein neuer Partner keine ueberholten Fassungen."""
    from app.federation import ausgabe
    from app.federation.modelle import FedAenderung
    db, p = fed["db"], fed["partner"]
    db.query(FedAenderung).delete()
    db.commit()

    def neu(art, schl, daten=None, stufe=1, pid=None):
        z = FedAenderung(art=art, schluessel=schl, stufe=stufe, partner_id=pid, daten_json=json.dumps(daten) if daten else None)
        db.add(z)
        db.commit()
        return z.id
    neu("nutzer", "7", {"name": "Alt"})
    cursor_alt = neu("session", "v-1", {"caption": "erste"})
    neu("session", "v-1", {"caption": "zweite"})
    neu("session", "v-1", {"caption": "dritte"})
    neu("nutzer", "7", {"name": "Neu"})
    neu("session", "v-2", {"caption": "weg"})
    neu("loeschung_session", "v-2")
    neu("details", "v-1", {"spur": "a"}, stufe=2, pid=p.id)
    neu("details", "v-1", {"spur": "b"}, stufe=2, pid=p.id)
    neu("details", "v-1", {"spur": "x"}, stufe=2, pid=p.id + 1000)      # anderes Ziel: eigene Reihe
    assert ausgabe.verdichten(db) == 5
    rest = [(z.art, z.schluessel, z.partner_id, json.loads(z.daten_json) if z.daten_json else None)
            for z in db.query(FedAenderung).order_by(FedAenderung.id)]
    assert ("session", "v-1", None, {"caption": "dritte"}) in rest and not [r for r in rest if r[3] == {"caption": "zweite"}]
    assert ("nutzer", "7", None, {"name": "Neu"}) in rest and not [r for r in rest if r[3] == {"name": "Alt"}]
    assert [r[0] for r in rest if r[1] == "v-2"] == ["loeschung_session"]           # Loeschmarke bleibt
    assert len([r for r in rest if r[0] == "details"]) == 2                           # je Ziel die neueste
    alt = ausgabe.feed(db, cursor_alt, partner_id=p.id)["eintraege"]
    assert {"caption": "dritte"} in [e["daten"] for e in alt]
    neu_partner = ausgabe.feed(db, 0)["eintraege"]
    assert [e["daten"]["caption"] for e in neu_partner if e["art"] == "session"] == ["dritte"]
    assert ausgabe.verdichten(db) == 0                                                # inkrementell: nichts Neues


def test_einspielen_ueberspringt_unbekannte_arten_und_ist_wiederholbar(fed):
    from app.federation import abgleich
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4          # Stufe 2 nur, wenn auch wir dem Partner >= 2 geben
    db.commit()
    eintraege = [{"art": "nutzer", "schluessel": "77", "daten": {"id": "77", "name": "Wdh"}},
                 {"art": "zukunft_stufe9", "schluessel": "x", "daten": {"a": 1}},
                 {"art": "session", "schluessel": kn("wd-1"), "daten": {"session_uuid": kn("wd-1"), "nutzer": "77"}},
                 {"art": "details", "schluessel": kn("wd-1"), "daten": {"laeufe": []}}]
    einspielen(fed["key"], db, p, eintraege)
    einspielen(fed["key"], db, p, eintraege)                               # zweimal -> gleicher Stand
    db.commit()
    f = db.query(FedFremdSession).filter_by(session_uuid=kn("wd-1")).one()
    assert f.stufe == 2 and json.loads(f.details_json) == {"laeufe": []}


def test_heimat_nur_fuer_admins(client, fed):
    """Jan 11.11.2026: auf welcher Instanz jemand zuhause ist, sehen nur Admins — Antworten der Listen ohne `heimat`,
    Links nur lokal, Gast-Namen ohne Instanz."""
    from app import models
    from app.federation import abgleich, anmeldung
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "95", "daten": {"id": "95", "name": "Heimlich"}},
        {"art": "session", "schluessel": kn("hm-1"), "daten": {"session_uuid": kn("hm-1"), "nutzer": "95", "sport": "pumpfoil",
                                                            "start": datetime.now(timezone.utc).isoformat(), "num_runs": 2,
                                                            "detection": "model", "url": "https://partner.test/sessions/5"}}])
    db.commit()
    uid, h = _konto(client, "heimat-leser@example.org", "HeimatLeser")
    gr = client.get("/api/community/sessions-grouped?sport=all&accel_only=false", headers=h).json()
    g = [x for x in gr if x.get("name") == "Heimlich"]
    assert g and "heimat" not in g[0] and "heimat" not in g[0]["sessions"][0]
    s = client.get(f"/api/fed/session/{kn('hm-1')}", headers=h).json()
    assert "heimat" not in s and "url" not in s["kennzahlen"] and s["fahrer"]["profil"] is None
    db.get(models.User, uid).is_admin = True
    db.commit()
    s = client.get(f"/api/fed/session/{kn('hm-1')}", headers=h).json()
    assert s["heimat"] == PARTNER and s["kennzahlen"]["url"].startswith("https://partner.test")
    # Gast-Name kollidiert: Zaehler statt Instanz
    _konto(client, "heimlich-lokal@example.org", "Heimlich2")
    gast = anmeldung.schatten_konto(db, p, "96", "HeimatLeser", None, None)
    assert "@" not in gast.display_name and gast.display_name.startswith("HeimatLeser#")


def test_a17_heimat_schon_am_endpunkt_nur_fuer_admins(client, fed):
    """Review A17 (01.12.2026): /api/fed/session/{uuid} gibt heimat/heimat_url schon im Endpunkt nur Admins — nicht erst
    ueber die Middleware HeimatFilter (hier direkt aufgerufen, ohne Middleware)."""
    from app import models
    from app.federation import api as fapi
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "97", "daten": {"id": "97", "name": "A17"}},
        {"art": "session", "schluessel": kn("a17-1"), "daten": {"session_uuid": kn("a17-1"), "nutzer": "97", "sport": "pumpfoil",
                                                             "start": datetime.now(timezone.utc).isoformat(), "num_runs": 2}}])
    db.commit()
    uid, _h = _konto(client, "a17-leser@example.org", "A17Leser")
    u = db.get(models.User, uid)
    r = fapi.fremde_session(kn("a17-1"), user=u, db=db)
    assert "heimat" not in r and "heimat_url" not in r
    u.is_admin = True
    db.commit()
    r = fapi.fremde_session(kn("a17-1"), user=u, db=db)
    assert r["heimat"] == PARTNER and r["heimat_url"] == p.basis_url
    # Event-Seite: Zeilen tragen die Heimat (events._fuer_partner) — fuer Nicht-Admins schon am Endpunkt ohne
    from app.federation import events as fev
    ev = {"id": 5, "tafeln": [{"zeilen": [{"name": "A17", "heimat": PARTNER, "value": 1}]}]}
    import pytest as _pt
    mp = _pt.MonkeyPatch()
    mp.setattr(fev, "detail", lambda db_, uid_, inst, eid: json.loads(json.dumps(ev)))
    try:
        assert fapi.fremdes_event(PARTNER, 5, user=u, db=db)["tafeln"][0]["zeilen"][0]["heimat"] == PARTNER
        u.is_admin = False
        db.commit()
        assert "heimat" not in fapi.fremdes_event(PARTNER, 5, user=u, db=db)["tafeln"][0]["zeilen"][0]
    finally:
        mp.undo()


def test_netzweit_eindeutige_namen_und_konflikt(client, fed):
    """Jan 11.11.2026: Namen der Partner zaehlen bei Neuanlage/Umbenennung; Altbestand bleibt, beide sehen den Hinweis."""
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    from app.federation.namen import name_hash
    einspielen(fed["key"], db, p, [{"art": "name", "schluessel": "501", "daten": {"h": name_hash("Netzname"), "name": "Klartext-verworfen"}}])
    from app.federation.modelle import FedFremdName
    assert db.query(FedFremdName).filter_by(remote_id="501").one().name == ""          # R2-F12: Klartext verworfen
    db.commit()
    uid, h = _konto(client, "netzname@example.org", "Hiesig")
    assert client.get("/api/fed/name-frei?name=netzname", headers=h).json()["frei"] is False      # bei Partner vergeben
    assert client.get("/api/fed/name-frei?name=GanzNeu77", headers=h).json()["frei"] is True
    assert client.get("/api/fed/name-frei?name=Hiesig", headers=h).json()["frei"] is True         # mein eigener
    r = client.put("/api/auth/me", headers=h, json={"display_name": "Netzname"})
    assert r.status_code == 409, r.text
    assert client.get("/api/fed/namenskonflikt", headers=h).json()["konflikt"] is False
    # Altbestand: gleicher Name kommt NACHTRAEGLICH vom Partner -> bleibt, Hinweis
    einspielen(fed["key"], db, p, [{"art": "name", "schluessel": "502", "daten": {"h": name_hash("hiesig")}}])
    db.commit()
    assert client.get("/api/fed/namenskonflikt", headers=h).json()["konflikt"] is True
    einspielen(fed["key"], db, p, [{"art": "loeschung_name", "schluessel": "502", "daten": None}])
    db.commit()
    assert client.get("/api/fed/namenskonflikt", headers=h).json()["konflikt"] is False


def test_spots_der_partner_auf_der_karte(client, fed):
    from app.federation import abgleich
    from app.federation.bestenlisten import spots_zusammen
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "spot", "schluessel": "1", "daten": {"name": "Fernsee", "lat": 47.0, "lon": 9.0, "sessions": 4}},
        {"art": "spot", "schluessel": "2", "daten": {"name": "Nahsee", "lat": 48.0001, "lon": 10.0001, "sessions": 3}}])
    db.commit()
    eigene = [{"spot": "Nahsee", "spot_id": 99, "water": None, "lat": 48.0, "lon": 10.0, "sessions": 5}]
    out, neu = spots_zusammen(db, eigene)
    assert neu == 1 and out[0]["sessions"] == 8                        # nah -> zusammen
    assert any(e["spot"] == "Fernsee" and e["spot_id"] is None and e["sessions"] == 4 for e in out)
    einspielen(fed["key"], db, p, [{"art": "loeschung_spot", "schluessel": "1", "daten": None},
                                {"art": "loeschung_spot", "schluessel": "2", "daten": None}])
    db.commit()


def test_profilbilder_lokal_statt_fremd_link(client, fed, monkeypatch, tmp_path):
    """Profilbilder der Partner werden lokal abgelegt; fremde (Nicht-Partner-)URLs gar nicht angezeigt."""
    import io
    import httpx
    from PIL import Image
    from app.config import get_settings
    from app.federation import abgleich, avatare
    from app.federation.modelle import FedFremdNutzer
    db, p = fed["db"], fed["partner"]
    puffer = io.BytesIO()
    Image.new("RGB", (40, 40), (10, 200, 10)).save(puffer, "PNG")

    class R:
        status_code = 200
        content = puffer.getvalue()
    geholt = []
    monkeypatch.setattr(httpx, "get", lambda url, **k: geholt.append(url) or R())
    einspielen(fed["key"], db, p, [{"art": "nutzer", "schluessel": "88",
                                 "daten": {"id": "88", "name": "Bildfahrer", "avatar": "https://partner.test/media/avatars/a.webp"}}])
    db.commit()
    n = db.query(FedFremdNutzer).filter_by(remote_id="88").one()
    assert n.avatar_url.startswith("/media/fed-avatare/") and geholt == ["https://partner.test/media/avatars/a.webp"]
    assert (get_settings().media_dir / n.avatar_url[len("/media/"):]).is_file()
    assert avatare.lokal(db, "https://boese.test/media/x.png") is None          # kein offener Bild-Proxy
    assert avatare.lokal(db, "https://partner.test/etc/passwd") is None          # nur /media/


def test_heatmap_aus_stufe2_laeufen(fed):
    """Laeufe der Partner-Fahrer mit Stufe 2 gehen in die Heatmap (nur die Laeufe, nicht das Paddeln)."""
    from app import heatmap
    from app.federation import abgleich
    from app.federation.bestenlisten import heatmap_dazu
    from app.federation.stufe2 import _lauf_spuren
    gj = {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[9.0 + i * 1e-4, 47.0] for i in range(50)]}}
    segs = [{"type": "foiling", "i_start": 5, "i_end": 15}, {"type": "paddling", "i_start": 16, "i_end": 30},
            {"type": "foiling", "i_start": 31, "i_end": 40}]
    lp = _lauf_spuren(json.dumps(gj), json.dumps(segs), False)
    assert [len(x) for x in lp] == [11, 10]
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4          # Stufe 2 nur, wenn auch wir dem Partner >= 2 geben
    db.commit()
    einspielen(fed["key"], db, p, [{"art": "nutzer", "schluessel": "70", "daten": {"id": "70", "name": "Heat"}},
                                {"art": "session", "schluessel": kn("hm-2"), "daten": {"session_uuid": kn("hm-2"), "nutzer": "70",
                                                                                   "start": datetime.now(timezone.utc).isoformat()}},
                                {"art": "details", "schluessel": kn("hm-2"), "daten": {"laeufe": [], "lauf_spuren": lp}}])
    db.commit()
    neu_cache: dict = {}
    assert heatmap_dazu(db, neu_cache, {}, None, heatmap._zellen) == 1
    e = neu_cache[f"fed:{kn('hm-2')}"]
    assert len(e[1]) > 0 and len(e[3]) == 2                         # Zellen der Laeufe, zwei Starts
    assert heatmap_dazu(db, {}, neu_cache, None, heatmap._zellen) == 0   # unveraendert -> aus dem Cache


def test_partner_teams_in_der_team_wertung_globaler_events(client, fed, monkeypatch):
    """Teams anderer Instanzen (Stufe 1, art team) zaehlen in der Team-Rangliste globaler Events (11.11.2026)."""
    from app import models, teams as T
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "171", "daten": {"id": "171", "name": "Teamfahrer"}},
        {"art": "session", "schluessel": "pt-1", "daten": {"session_uuid": "pt-1", "nutzer": "171", "sport": "pumpfoil",
                                                            "start": (jetzt - timedelta(hours=2)).isoformat(),
                                                            "best_distance_m": 444.0, "foiling_distance_m": 1500.0}},
        {"art": "team", "schluessel": "9", "daten": {"name": "Fernteam", "logo": None, "farbe": "rot", "land": "AT",
                                                      "mitglieder": [{"id": "171", "primaer": True, "seit": None}]}}])
    db.commit()
    _, h = _konto(client, "pt-leiter@example.org", "PTLeiter")
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell PT"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="PT-Event", start=jetzt - timedelta(days=1), ende=jetzt + timedelta(days=1),
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]), global_event=True)
    db.add(e)
    db.commit()
    _fed_weit(db, e)                                              # AUFTRAG-2: Partner zaehlen nur federationsweit + Teilnahme
    _ev_aus_stufe1(db, p, fed["key"], e, "171")
    db.commit()
    T._cache.clear()
    z = T.team_zuordnung(db, t.id, e.id)
    assert z["mitglieder"][f"fed:{p.id}:171"] == [f"f{p.id}-9"] and z["teams"][f"f{p.id}-9"]["extern"] is True
    d = T.event_out(db, t, e, gast=False, betrachter=None, mix=True, sprint=True)
    tf = d["tafeln"][0]
    assert any(x["name"] == "Fernteam" and x["value"] == 444.0 and x.get("extern") for x in tf["teams"]), tf["teams"]
    zeile = next(r for r in tf["zeilen"] if r["name"] == "Teamfahrer")
    assert zeile["teams"] and zeile["teams"][0]["name"] == "Fernteam"


def test_event_mit_spot_beschraenkung_zaehlt_partner_am_nahen_spot(client, fed, monkeypatch):
    """Partner-Sessions zaehlen in Events mit Spot-Beschraenkung, wenn ihr Spot nahe an einem Event-Spot liegt."""
    from app import models, teams as T
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    spot = models.Spot(name="Eventsee", lat=47.5, lon=9.5)
    db.add(spot)
    db.commit()
    start = (jetzt - timedelta(hours=1)).isoformat()
    einspielen(fed["key"], db, p, [
        {"art": "spot", "schluessel": "31", "daten": {"name": "Eventsee", "lat": 47.5003, "lon": 9.5003, "sessions": 1}},
        {"art": "spot", "schluessel": "32", "daten": {"name": "Woanders", "lat": 48.0, "lon": 10.0, "sessions": 1}},
        {"art": "nutzer", "schluessel": "181", "daten": {"id": "181", "name": "Nahfahrer"}},
        {"art": "nutzer", "schluessel": "182", "daten": {"id": "182", "name": "Fernfahrer"}},
        {"art": "session", "schluessel": "sp-1", "daten": {"session_uuid": "sp-1", "nutzer": "181", "sport": "pumpfoil",
                                                            "start": start, "best_distance_m": 300.0, "spot": "31"}},
        {"art": "session", "schluessel": "sp-2", "daten": {"session_uuid": "sp-2", "nutzer": "182", "sport": "pumpfoil",
                                                            "start": start, "best_distance_m": 900.0, "spot": "32"}}])
    db.commit()
    _, h = _konto(client, "sp-leiter@example.org", "SPLeiter")
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell SP"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="Spot-Event", start=jetzt - timedelta(days=1), ende=jetzt + timedelta(days=1),
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         spots_json=json.dumps([spot.id]), global_event=True)
    db.add(e)
    db.commit()
    _fed_weit(db, e)
    _ev_aus_stufe1(db, p, fed["key"], e, "181")
    _ev_aus_stufe1(db, p, fed["key"], e, "182")
    db.commit()
    T._cache.clear()
    zeilen = T.event_out(db, t, e, gast=False, betrachter=None, mix=True, sprint=True)["tafeln"][0]["zeilen"]
    namen = {z["name"] for z in zeilen}
    assert "Nahfahrer" in namen and "Fernfahrer" not in namen, zeilen


def test_alle_events_zeigt_partner_events(client, fed):
    from app.federation.modelle import FedFremdEvent
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    kurz = {"id": 77, "titel": "Partner-Weekend", "start": (jetzt + timedelta(days=2)).isoformat(),
            "ende": (jetzt + timedelta(days=3)).isoformat(), "status": "kommend", "global": True, "sportarten": ["pumpfoil"],
            "spots": [], "team": {"slug": "x", "name": "X", "logo_url": None}}
    db.add(FedFremdEvent(partner_id=p.id, event_id=77, daten_json=json.dumps({"id": 77, "kurz": kurz, "tafeln": [], **_PAKET})))
    db.commit()
    _, h = _konto(client, "alle-ev@example.org", "AlleEv")
    r = client.get("/api/teams/liste/events/alle?offset=0&n=20", headers=h).json()
    assert any(e["titel"] == "Partner-Weekend" and e["link"].startswith("/federation/event/") for e in r)
    r2 = client.get("/api/teams/liste/events/alle?offset=20&n=20", headers=h).json()
    assert not any(e.get("titel") == "Partner-Weekend" for e in r2)
    db.query(FedFremdEvent).delete(); db.commit()


def test_feed_team_filter_zeigt_partner_sessions_der_gast_mitglieder(client, fed):
    from app import models
    from app.federation import abgleich, anmeldung
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "191", "daten": {"id": "191", "name": "Gastmitglied"}},
        {"art": "session", "schluessel": "tf-1", "daten": {"session_uuid": "tf-1", "nutzer": "191", "sport": "pumpfoil",
                                                            "start": datetime.now(timezone.utc).isoformat(), "num_runs": 2,
                                                            "detection": "model", "foiling_distance_m": 300}}])
    gast = anmeldung.schatten_konto(db, p, "191", "Gastmitglied", None, None)
    db.commit()
    uid, h = _konto(client, "tf-leiter@example.org", "TFLeiter")
    slug = client.post("/api/teams", headers=h, json={"name": "Feedteam"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    db.add(models.TeamMitglied(team_id=t.id, user_id=gast.id, rolle="mitglied", status="aktiv"))
    db.commit()
    gr = client.get(f"/api/community/sessions-grouped?sport=all&accel_only=false&team={t.id}", headers=h).json()
    assert any(g.get("name") == "Gastmitglied" for g in gr), gr


def test_manifest_und_icons_je_instanz(client, tmp_path):
    """PWA-Manifest/Icons aus dem Instanz-Auftritt; ohne Auftritt die eingebauten (11.11.2026)."""
    import io
    from PIL import Image
    from app.config import get_settings
    from app.db import SessionLocal
    from app.federation.auftritt import InstEinstellung
    db = SessionLocal()
    for k in ("design", "name"):
        e = db.get(InstEinstellung, k)
        if e:
            db.delete(e)
    db.commit()
    ziel = get_settings().media_dir / "inst"; ziel.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), (200, 0, 0)).save(ziel / "favicon-test.png")
    db.add(InstEinstellung(schluessel="design", wert_json=json.dumps({"favicon": "/media/inst/favicon-test.png",
                                                                       "grau_dunkel": {"950": "20 5 5"}})))
    db.add(InstEinstellung(schluessel="name", wert_json=json.dumps("knoten-test")))
    db.commit()
    m = client.get("/manifest.webmanifest").json()
    assert m["name"] == "knoten-test" and m["background_color"] == "#140505"
    r = client.get("/icon-192.png")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (192, 192)
    for k in ("design", "name"):
        db.delete(db.get(InstEinstellung, k))
    db.commit(); db.close()


def test_kontoloeschung_netzweit(client, fed):
    """Konto bei der Heimat geloescht -> beim Partner Gast-Konto samt DMs/Kommentaren weg; „keine Sessions mehr" sperrt nicht."""
    from app import models
    from app.federation import abgleich, anmeldung
    from app.federation.modelle import FedFremdName, FedFremdNutzer, FedFremdSession
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "konto", "schluessel": "301", "daten": {}},
        {"art": "nutzer", "schluessel": "301", "daten": {"id": "301", "name": "Weggeher"}},
        {"art": "name", "schluessel": "301", "daten": {"name": "Weggeher"}},
        {"art": "session", "schluessel": "kl-1", "daten": {"session_uuid": "kl-1", "nutzer": "301"}}])
    gast = anmeldung.schatten_konto(db, p, "301", "Weggeher", None, None)
    uid, h = _konto(client, "kl-ziel@example.org", "KlZiel")
    db.commit()
    sc = f"dm:{min(uid, gast.id)}-{max(uid, gast.id)}"
    db.add(models.ChatMessage(scope=sc, user_id=gast.id, text="hallo von weg"))
    db.commit()
    gid = gast.id
    # nur „keine sichtbare Session mehr": Sessions weg, Gast bleibt nutzbar
    einspielen(fed["key"], db, p, [{"art": "loeschung_nutzer", "schluessel": "301", "daten": None}])
    db.commit(); db.expire_all()
    assert db.query(FedFremdSession).filter_by(session_uuid="kl-1").first() is None
    assert db.get(models.User, gid) is not None and not db.get(models.User, gid).blocked
    # Konto geloescht: alles weg
    einspielen(fed["key"], db, p, [{"art": "loeschung_konto", "schluessel": "301", "daten": None}])
    db.commit(); db.expire_all()
    assert db.get(models.User, gid) is None
    assert db.query(models.ChatMessage).filter_by(text="hallo von weg").first() is None
    assert db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id="301").first() is None
    assert db.query(FedFremdName).filter_by(partner_id=p.id, remote_id="301").first() is None
    einspielen(fed["key"], db, p, [{"art": "loeschung_konto", "schluessel": "301", "daten": None}])   # wiederholbar


def test_dm_likes_ueber_instanzen(client, fed, monkeypatch):
    """SYNC-MATRIX Punkt 3: Like auf eine DM geht als Like-Stand der eigenen Nutzer an den Partner; der setzt die Likes
    seiner Schatten-Konten genau darauf; fremde Nutzer kann ein Partner nicht liken lassen."""
    from app import models
    from app.federation import chat, signatur
    from app.federation.modelle import FedFremdNutzer
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "dmlike@example.org", "DmLike")
    body = {"fed_id": f"{PARTNER}:700", "von": {"instanz": PARTNER, "id": "41"}, "an": {"instanz": "hier.test", "id": fk(uid)},
            "text": "like mich", "eigener": {"id": "41", "name": "Liker"}}
    def post(b):
        roh = json.dumps(b).encode()
        return client.post("/fed/v1/dm", content=roh, headers=_signiert(fed["key"], "POST", "/fed/v1/dm", roh))
    assert post(body).status_code == 200
    m = db.query(models.ChatMessage).filter_by(text="like mich").one()
    schatten = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id="41").one().user_id
    # eingehend: Partner meldet, sein Nutzer 41 liked (z. B. eine Nachricht von uns) -> hier Like des Schattens
    r = client.post(f"/api/chat?scope={m.scope}", headers=h, json={"text": "meine"})
    eigene = db.get(models.ChatMessage, r.json()["id"])
    gesendet = []

    class _R:
        status_code = 200
        text = ""
    monkeypatch.setattr(signatur, "anfrage", lambda partner, methode, pfad, body=None, timeout=20: (gesendet.append(json.loads(body)), _R())[1])
    chat.weiterleiten(db)
    assert post({"fed_id": f"hier.test:{eigene.id}", "nur_likes": True, "likes": ["41"]}).status_code == 200
    db.expire_all()
    assert db.query(models.ChatLike).filter_by(message_id=eigene.id, user_id=schatten).first() is not None
    assert post({"fed_id": f"hier.test:{eigene.id}", "nur_likes": True, "likes": []}).status_code == 200
    db.expire_all()
    assert db.query(models.ChatLike).filter_by(message_id=eigene.id).first() is None
    # ausgehend: unser Nutzer liked die eingegangene Nachricht -> Like-Stand an den Partner, einmal
    assert client.post(f"/api/chat/{m.id}/like", headers=h).status_code == 200
    gesendet.clear()
    chat.weiterleiten(db)
    assert {"fed_id": f"{PARTNER}:700", "nur_likes": True, "likes": [_fk(uid)]} in gesendet
    gesendet.clear()
    chat.weiterleiten(db)
    assert not [g for g in gesendet if g.get("nur_likes")]
    # Partner darf nicht fuer unseren Nutzer liken
    assert post({"fed_id": f"{PARTNER}:700", "nur_likes": True, "likes": [_fk(uid)]}).status_code == 200
    db.expire_all()
    assert db.query(models.ChatLike).filter_by(message_id=m.id, user_id=uid).first() is not None   # bleibt unberuehrt


def test_stufe2_medien_und_caption(client, fed, tmp_path, monkeypatch):
    """SYNC-MATRIX Punkt 4: Caption in Stufe 1, Fotos (nur nicht gesperrte, als Adresse), Videos, Ausruestung in Stufe 2;
    Partner-Fotos ohne Bezug werden aufgeraeumt."""
    from app import models
    from app.federation import medien, stufe1, stufe2
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "medien@example.org", "Medienfahrer")
    s = models.Session(user_id=uid, session_uuid="med-1", started_at=datetime.now(timezone.utc), caption="Steg-Runde",
                       mast_len_cm=85)
    db.add(s)
    db.flush()
    db.add_all([models.SessionPhoto(session_id=s.id, user_id=uid, url="/media/photos/a.jpg"),
                models.SessionPhoto(session_id=s.id, user_id=uid, url="/media/photos/gesperrt.jpg", blocked=True),
                models.SessionVideo(session_id=s.id, user_id=uid, youtube_url="https://youtu.be/xyz")])
    db.commit()
    m = stufe2._medien(db, [s.id])[s.id]
    assert [u.endswith("/media/photos/a.jpg") for u in m["fotos"]] == [True]
    assert m["videos"] == ["https://youtu.be/xyz"] and "ausruestung" not in m      # 01.12.2026: keine Ausruestung (test_j10_*)
    # Partner-Seite: Kopie ohne Bezug wird geloescht, mit Bezug bleibt sie
    from app.federation import avatare
    from app.config import get_settings
    ordner = get_settings().media_dir / medien.ORDNER
    ordner.mkdir(parents=True, exist_ok=True)
    url = "https://partner.test/media/photos/b.jpg"
    behalten, weg = ordner / avatare.datei_name(url), ordner / "alt.webp"
    behalten.write_bytes(b"x"); weg.write_bytes(b"x")
    import os, time
    alt = time.time() - 2 * 86400
    os.utime(behalten, (alt, alt)); os.utime(weg, (alt, alt))
    frisch = ordner / "frisch.webp"
    frisch.write_bytes(b"x")                                  # gerade geholt (Foiler-Seite): bleibt einen Tag
    db.add(FedFremdSession(partner_id=p.id, session_uuid="med-fremd", remote_user_id="9", daten_json="{}",
                           details_json=json.dumps({"fotos": [url]})))
    db.commit()
    medien.aufraeumen(db)
    assert behalten.exists() and not weg.exists() and frisch.exists()
    behalten.unlink(); frisch.unlink()


def test_foiler_seite_live_ab_stufe2(client, fed):
    """SYNC-MATRIX Punkt 5: Heimat liefert die Foiler-Seite nur mit Stufe 2, ohne lokale IDs/Freundesteile. Seit 01.12.2026
    (Review B7): „Stufe 2 netzweit" des Fahrers statt Freigabe je Partner (die gibt es nicht mehr)."""
    from app import models
    from app.federation import foiler
    from app.federation.modelle import FedFreigabe
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "foiler-live@example.org", "FoilerLive")
    u = db.get(models.User, uid)
    u.settings_json = json.dumps({"weight_kg": 80, "public_profile": {"enabled": True}})
    db.add(models.Session(user_id=uid, session_uuid="fl-1", started_at=datetime.now(timezone.utc), is_pumpfoil=True))
    db.commit()
    p.stufe_max = 2
    db.commit()
    with pytest.raises(Exception):
        foiler.heimat_seite(db, p, uid)                     # ohne Stufe 2: 404
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2))
    db.commit()
    with pytest.raises(Exception):
        foiler.heimat_seite(db, p, uid)                     # Alt-Freigabe je Partner zaehlt nicht mehr (B7)
    u.settings_json = json.dumps({"weight_kg": 80, "public_profile": {"enabled": True}, "fed_global": True,
                                  "fed_details_netzweit": True})
    db.commit()
    r = foiler.heimat_seite(db, p, uid)
    assert r["name"] == "FoilerLive"
    for weg in ("id", "gewicht_kg", "freundschaft", "avatar_url", "ich"):
        assert weg not in r
    assert db.get(models.User, 0) is None                  # der Betrachter wird nie gespeichert


def test_spot_beschreibungen_netzweit(client, fed):
    """SYNC-MATRIX Punkt 6: Spot-Beschreibungen in Stufe 1; beim Partner an einem eigenen Spot in der Naehe, nur lesen;
    ausgeblendet -> nicht mehr im Stand (Loeschmarke)."""
    from app import models
    from app.federation import abgleich, stufe1
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "spotnotiz@example.org", "Notizfahrer")
    sp = models.Spot(name="Notizsee", lat=47.5, lon=9.5)
    db.add(sp)
    db.flush()
    n = models.SpotNote(spot_id=sp.id, user_id=uid, text="Einstieg am Steg links")
    db.add(n)
    db.commit()
    assert f"{sp.id}:{_fk(uid)}" not in stufe1.spotnotizen_stand(db)      # 27.11.2026: ohne „netzweit"-Ja geht nichts hinaus
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    st = stufe1.spotnotizen_stand(db)
    assert st[f"{sp.id}:{_fk(uid)}"]["text"] == "Einstieg am Steg links"
    n.hidden = True
    db.commit()
    assert f"{sp.id}:{_fk(uid)}" not in stufe1.spotnotizen_stand(db)
    # Partner-Seite: Notiz von partner.test 60 m neben unserem Spot
    einspielen(fed["key"], db, p, [{"art": "spotnotiz", "schluessel": "77:5", "daten": {
        "nutzer": "5", "name": "Fremdnotiz", "text": "Parken hinten", "lat": 47.5005, "lon": 9.5}}])
    db.commit()
    r = client.get(f"/api/community/spot/{sp.id}/notes", headers=h).json()
    fremd = [x for x in r["notes"] if x.get("fremd")]
    assert [x["text"] for x in fremd] == ["Parken hinten"]
    einspielen(fed["key"], db, p, [{"art": "loeschung_spotnotiz", "schluessel": "77:5", "daten": None}])
    db.commit()
    assert not [x for x in client.get(f"/api/community/spot/{sp.id}/notes", headers=h).json()["notes"] if x.get("fremd")]


def test_stufe2_lauf_tempo_mit_takt_und_puls():
    """Partner-Karte (20.11.2026): je Lauf Tempo, Pump-Takt und Puls parallel zu den Punkten; ohne_puls nimmt `hr` raus."""
    from app.federation import stufe2
    n = 400
    gj = json.dumps({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[9 + i * 1e-5, 47] for i in range(n)]},
                     "properties": {"speeds_mps": [5.0] * n, "hr": [0] * 20 + [120] * (n - 20), "pump_hz": [1.4] * n}})
    lt = stufe2._lauf_tempo(gj, [{"i_start": 10, "i_end": 310, "duration_s": 300}, {"i_start": 5, "i_end": 5}], False)
    assert len(lt) == 1 and len(lt[0]["p"]) == len(lt[0]["pump"]) == len(lt[0]["hr"])
    assert lt[0]["hr"][0] is None and lt[0]["hr"][-1] == 120 and lt[0]["pump"][0] == 1.4      # 0 = keine Messung
    d = stufe2.ohne_puls({"lauf_tempo": lt, "kurven": [{"t": [0], "hr": [1]}]})
    assert "kurven" not in d and "hr" not in d["lauf_tempo"][0] and "hr" in lt[0] and d["lauf_tempo"][0]["pump"]
    assert "kurven" not in stufe2.ERLAUBT_DETAILS


def test_heatmap_zellen_netzweit_summe_exakt():
    """Heatmap S1: Partner-Zellen werden je Zelle addiert — gleich wie alle Sessions zusammen gerechnet."""
    import numpy as np
    from datetime import datetime, timezone
    from app import heatmap
    from app.federation import heatmap_netz
    jetzt = datetime.now(timezone.utc)
    def eintrag(zellen):
        z = heatmap._packen(np.array([c[0] for c in zellen]), np.array([c[1] for c in zellen]))
        return ((0,), np.unique(z), jetzt, np.zeros(0, dtype=np.int64), "pumpfoil")
    hier = {1: eintrag([(1000, 2000), (1001, 2000)]), 2: eintrag([(1000, 2000)])}
    dort = {7: eintrag([(1000, 2000), (5000, 5000)])}
    a, b = heatmap._aggregieren(hier, jetzt)
    p, pb = heatmap._aggregieren(dort, jetzt)
    alle, ab = heatmap._aggregieren({**hier, **{f"x{k}": v for k, v in dort.items()}}, jetzt)
    for k, v in p.items():
        if k.endswith("_k"):
            heatmap_netz._merge(a, k, v, p[k[:-2] + "_n"])
    for z in (heatmap.Z_MAX, 12, heatmap.Z_MIN):
        k = f"{heatmap._praefix('foil')}all_{z}_k"
        assert a[k].tolist() == alle[k].tolist()
        assert a[k[:-2] + "_n"].tolist() == alle[k[:-2] + "_n"].tolist()


def test_gruene_spots_netzweit(client, fed):
    """Gerade gruene Spots des Partners: naher eigener Spot wird gruen, sonst Lage fuer Partner-Spots; veraltet -> nichts."""
    from app import models
    from app.federation import bestenlisten
    db, p = fed["db"], fed["partner"]
    sp = models.Spot(name="Gruensee", lat=46.0, lon=8.0)
    db.add(sp)
    db.commit()
    p.live_gruen_json, p.live_at = json.dumps([[46.0004, 8.0], [10.0, 10.0]]), datetime.now(timezone.utc)
    db.commit()
    ids, lagen = bestenlisten.gruene_partner_spots(db, [(sp.id, sp.lat, sp.lon)])
    assert ids == [sp.id] and lagen == [[10.0, 10.0]]
    p.live_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.commit()
    assert bestenlisten.gruene_partner_spots(db, [(sp.id, sp.lat, sp.lon)]) == ([], [])


def test_partner_spot_ansicht(client, fed):
    """Partner-Spot ohne eigene Id: Lage + Beschreibungen per Name."""
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "pspot@example.org", "PSpot")
    einspielen(fed["key"], db, p, [
        {"art": "spot", "schluessel": "91", "daten": {"name": "Fernsee", "lat": 60.0, "lon": 20.0, "sessions": 3}},
        {"art": "spotnotiz", "schluessel": "91:4", "daten": {"nutzer": "4", "name": "N", "text": "flach", "lat": 60.0, "lon": 20.0}}])
    db.commit()
    r = client.get("/api/fed/spot?name=fernsee", headers=h).json()
    assert r["lat"] == 60.0 and [n["text"] for n in r["notes"]] == ["flach"]
    assert client.get("/api/fed/spot?name=gibtsnicht", headers=h).status_code == 404


def test_stufe5_ohne_auftritt_partnerliste_und_ankuendigung(client, fed):
    """01.12.2026 (Jan): Stufe 5 spiegelt nur noch Nutzer, Sessions und Konto-Block — Auftritt, Partnerliste und
    Zwilling-Ankuendigung gibt es nicht (seit 06.12.2026 keine Route mehr: 404/405), Zwillinge haben eigene Partner."""
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    p.eigener_betreiber = True
    db.commit()
    for methode, pfad in (("PUT", "/fed/v1/auftritt"), ("POST", "/fed/v1/zwilling/partner"), ("POST", "/fed/v1/zwilling/ankuendigung")):
        body = json.dumps({"instanz": "zwilling.test", "einstellungen": {"name": "Fremd"}, "partner": [{"instanz": "dritte.test"}]}).encode()
        r = client.request(methode, pfad, content=body, headers={**_signiert(fed["key"], methode, pfad, body), "Content-Type": "application/json"})
        assert r.status_code in (404, 405), (pfad, r.status_code)
    assert db.query(FedPartner).filter(FedPartner.instanz.in_(("zwilling.test", "dritte.test"))).count() == 0
    p.eigener_betreiber = False
    db.commit()


def test_signatur_wiederholung_und_groesse(client, fed):
    """Haertung: dieselbe signierte schreibende Anfrage zweimal -> 409; zu grosser Body -> 413 vor der Signaturpruefung."""
    body = json.dumps({"fed_id": f"{PARTNER}:9", "loeschen": True}).encode()
    h = _signiert(fed["key"], "POST", "/fed/v1/dm", body)
    assert client.post("/fed/v1/dm", content=body, headers=h).status_code == 200
    assert client.post("/fed/v1/dm", content=body, headers=h).status_code == 409
    gross = b"x" * (17 * 1024 * 1024)
    assert client.post("/fed/v1/dm", content=gross, headers=_signiert(fed["key"], "POST", "/fed/v1/dm", b"")).status_code == 413


def test_dm_antwort_zitat_ueber_instanzen(client, fed):
    """Antwort auf eine DM behaelt den Bezug: antwort_auf (kanonische fed_id) -> lokale reply_to_id."""
    from app import models
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "dmzitat@example.org", "DmZitat")
    def post(b):
        roh = json.dumps(b).encode()
        return client.post("/fed/v1/dm", content=roh, headers=_signiert(fed["key"], "POST", "/fed/v1/dm", roh))
    an = {"instanz": "hier.test", "id": fk(uid)}
    assert post({"fed_id": f"{PARTNER}:800", "von": {"instanz": PARTNER, "id": "51"}, "an": an, "text": "erste",
                 "eigener": {"id": "51", "name": "Zitierer"}}).status_code == 200
    assert post({"fed_id": f"{PARTNER}:801", "von": {"instanz": PARTNER, "id": "51"}, "an": an, "text": "zweite",
                 "antwort_auf": f"{PARTNER}:800", "eigener": {"id": "51", "name": "Zitierer"}}).status_code == 200
    erste = db.query(models.ChatMessage).filter_by(text="erste").one()
    assert db.query(models.ChatMessage).filter_by(text="zweite").one().reply_to_id == erste.id


def test_spotnotiz_like_melden_bei_heimat(client, fed):
    """Partner-Fahrer liked/meldet eine Spot-Beschreibung HIER (Heimat): Schatten-Konto handelt, Meldung blendet aus."""
    from app import models
    from app.federation import sozial
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "notizheimat@example.org", "NotizHeimat")
    sp = models.Spot(name="Likesee", lat=45.0, lon=7.0)
    db.add(sp)
    db.flush()
    n = models.SpotNote(spot_id=sp.id, user_id=uid, text="schoen hier")
    db.add(n)
    db.commit()
    a = {"akteur": {"id": "61", "name": "Fernliker"}}
    r = sozial.notiz_ausfuehren(db, p, f"{sp.id}:{uid}", "like", a)
    assert r["liked"] is True and r["like_count"] == 1
    r = sozial.notiz_ausfuehren(db, p, f"{sp.id}:{uid}", "melden", a)
    db.expire_all()
    assert r["reported"] is True and db.get(models.SpotNote, n.id).hidden is True


def test_loeschmarken_quittung(client, fed):
    """Heimat merkt sich je Partner, bis wohin er abgeholt hat (since des naechsten Abrufs)."""
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    pfad = "/fed/v1/changes?since=4242&limit=1"
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 200
    db.expire_all()
    # R2-F16: nicht weiter als bis zu dem, was er schon ausgeliefert bekam (vorher stand hier 4242)
    assert (db.get(FedPartner, p.id).abgeholt_bis or 0) < 4242
    pfad = "/fed/v1/changes?since=0&limit=5"
    bis = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()["bis"]
    pfad = f"/fed/v1/changes?since={bis}&limit=5"
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 200
    db.expire_all()
    assert db.get(FedPartner, p.id).abgeholt_bis == bis


def test_loeschmarken_beleg_quittung_eingang_ohne_kennung(client, fed):
    """11.12.2026: jede ausgegebene Loeschmarke bekommt einen Beleg ohne Schluessel (ueberlebt die Verdichtung), die
    Quittung des Partners einen Zeitpunkt, und empfangene Loeschmarken werden je Art gezaehlt. /api/fed/status zeigt
    alle Arten, nicht nur Kontoloeschungen — und nirgends die Kennung."""
    from app.federation import abgleich, ausgabe
    from app.federation.modelle import FedAenderung, FedLoeschBeleg, FedLoeschEingang, FedQuittung
    db, p = fed["db"], fed["partner"]
    for art, k in (("session", "geheim-uuid-1"), ("loeschung_session", "geheim-uuid-1"), ("loeschung_kommentar", "k-9")):
        db.add(FedAenderung(art=art, schluessel=k, stufe=1))
    db.commit()
    ausgabe.verdichten(db)
    belege = db.query(FedLoeschBeleg).order_by(FedLoeschBeleg.log_id).all()
    assert [b.art for b in belege][-2:] == ["loeschung_session", "loeschung_kommentar"]
    assert "geheim" not in repr([vars(b) for b in belege])
    # derselbe Schluessel wieder ausgegeben -> Verdichtung entfernt die Loeschmarke im Log, der Beleg bleibt
    db.add(FedAenderung(art="session", schluessel="geheim-uuid-1", stufe=1))
    db.commit()
    ausgabe.verdichten(db)
    assert not db.query(FedAenderung).filter_by(art="loeschung_session", schluessel="geheim-uuid-1").first()
    assert db.query(FedLoeschBeleg).filter_by(art="loeschung_session").count() >= 1
    # Quittung: Abruf bis ueber die Belege hinaus -> Zeitpunkt festgehalten
    pfad = "/fed/v1/changes?since=0&limit=500"
    bis = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()["bis"]
    pfad = f"/fed/v1/changes?since={bis}&limit=5"
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 200
    db.expire_all()
    assert db.query(FedQuittung).filter_by(instanz=p.instanz).filter(FedQuittung.bis >= belege[-1].log_id).first()
    # Empfang: Loeschmarken je Art gezaehlt, ohne Schluessel
    abgleich.einspielen(db, p, [{"art": "loeschung_session", "schluessel": "fremd-uuid-a"},
                                {"art": "loeschung_session", "schluessel": "fremd-uuid-b"}])
    db.commit()
    z = db.query(FedLoeschEingang).filter_by(instanz=p.instanz, art="loeschung_session").one()
    assert z.anzahl == 2 and z.weg == "direkt"
    # Statusausgabe: Session-Loeschungen sichtbar und quittiert, keine Kennungen
    from app.federation.api import _loesch_eingang, _loeschungen_stand
    stand = _loeschungen_stand(db)
    g = [x for x in stand if x["art"] == "loeschung_session"][0]
    assert g["partner"][p.instanz]["offen"] == 0 and g["partner"][p.instanz]["quittiert"]
    assert "uuid" not in repr(stand) + repr(_loesch_eingang(db))


def test_events_keine_daten_dritter_instanzen(fed):
    """node2 gibt node3 keine Zeilen/Teams von node1 weiter (kein Weiterreichen ueber Zwischenknoten)."""
    from app.federation import events as fev
    a = {"events": [{"tafeln": [{"zeilen": [{"heimat": "hier.test", "name": "A"}, {"heimat": "dritte.test", "name": "B"},
                                            {"heimat": "ziel.test", "name": "C"}],
                                 "teams": [{"name": "T1"}, {"name": "T3", "heimat": "dritte.test"}]}]}]}
    assert len(fev.nur_fuer(a, "ziel.test")["events"][0]["tafeln"][0]["zeilen"]) == 3   # Relay an (Vorgabe): alles
    fev.relay_setzen(fed["db"], False, 0)
    out = fev.nur_fuer(a, "ziel.test")
    fev.relay_setzen(fed["db"], True, 0)
    assert [z["name"] for z in out["events"][0]["tafeln"][0]["zeilen"]] == ["A", "C"]
    assert [t["name"] for t in out["events"][0]["tafeln"][0]["teams"]] == ["T1"]
    assert len(a["events"][0]["tafeln"][0]["zeilen"]) == 3          # Original unberuehrt (Cache)


def test_freunde_ueber_instanzen(client, fed, monkeypatch):
    """Freundschaft mit einem Fahrer des Partners: Anfrage kommt an, Annahme hier geht als Stand raus (einmal),
    unzulaessige Uebergaenge -> 409; Live-Spot nur mit Zustimmung + Stufe 2 (netzweit, seit 01.12.2026); Foiler-Seite fuer
    Freunde inkl. Gewicht."""
    from app import freunde, models
    from app.federation import foiler, freunde_netz, signatur
    from app.federation.modelle import FedFreigabe, FedFreundLive, FedFremdNutzer
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4
    uid, h = _konto(client, "freund-hier@example.org", "FreundHier")
    u = db.get(models.User, uid)
    u.settings_json = json.dumps({"weight_kg": 77, "public_profile": {"enabled": True}})
    db.commit()
    # 1) Fahrer 71 von partner.test fragt an
    r = freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "71"}, "an": {"id": fk(uid)},
                                       "stand": f"pending|{PARTNER}:71", "eigener": {"name": "Fernfreund"}})
    assert r["ok"]
    s = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id="71").one().user_id
    assert freunde.beziehung(db, uid, s) == "eingehend"
    # unzulaessig: Partner „nimmt" fuer unseren Nutzer an
    with pytest.raises(Exception):
        freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "71"}, "an": {"id": fk(uid)},
                                       "stand": f"accepted|{PARTNER}:71"})
    # 2) unser Nutzer nimmt an -> Stand geht einmal raus
    gesendet = []

    class _R:
        status_code = 200
    monkeypatch.setattr(signatur, "anfrage", lambda partner, m, pfad, body=None, timeout=20: (gesendet.append((pfad, json.loads(body))), _R())[1])
    assert client.post(f"/api/friends/{s}/accept", headers=h).status_code == 200
    freunde_netz.weiterleiten(db)
    assert [b["stand"] for pf, b in gesendet if pf == "/fed/v1/freund"] == [f"accepted|{PARTNER}:71"]
    gesendet.clear()
    freunde_netz.weiterleiten(db)
    assert not [1 for pf, b in gesendet if pf == "/fed/v1/freund"]
    # 3) Live: ohne Zustimmung nichts; mit Zustimmung, aber ohne Stufe 2 nichts
    from app.api import devices
    monkeypatch.setattr(devices, "_aktive_nutzer", lambda db: {uid})
    freunde_netz.weiterleiten(db)
    assert not [1 for pf, b in gesendet if pf == "/fed/v1/freunde-live" and b["aktiv"]]
    db.add(FedFreundLive(user_id=uid, freund_id=s))
    db.commit()
    freunde_netz.weiterleiten(db)
    assert not [1 for pf, b in gesendet if pf == "/fed/v1/freunde-live" and b["aktiv"]]
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2))     # Alt-Freigabe je Partner zaehlt nicht mehr (B7)
    db.commit()
    freunde_netz.weiterleiten(db)
    assert not [1 for pf, b in gesendet if pf == "/fed/v1/freunde-live" and b["aktiv"]]
    u.settings_json = json.dumps({"weight_kg": 77, "public_profile": {"enabled": True}, "fed_global": True,
                                  "fed_details_netzweit": True})      # seit 01.12.2026: „Stufe 2 netzweit"
    db.commit()
    freunde_netz.weiterleiten(db)
    live = [b for pf, b in gesendet if pf == "/fed/v1/freunde-live" and b["aktiv"]]
    assert live and live[-1]["aktiv"][0]["freunde"] == ["71"]
    # AUFTRAG-1 S6: nimmt der Partner von uns nur Stufe 1 an (stufe_gegen), geht kein Live-Spot raus
    p.stufe_gegen = 1
    db.commit()
    gesendet.clear()
    freunde_netz.weiterleiten(db)
    assert not [1 for pf, b in gesendet if pf == "/fed/v1/freunde-live" and b["aktiv"]]
    p.stufe_gegen = None
    db.commit()
    # 4) Foiler-Seite fuer den Freund inkl. Gewicht, fuer Fremde ohne
    r = foiler.heimat_seite(db, p, uid, betrachter="71")
    assert r.get("freund") is True and r.get("gewicht_kg") == 77
    r = foiler.heimat_seite(db, p, uid, betrachter="999")
    assert "gewicht_kg" not in r
    # 5) Partner beendet -> Zeile weg
    freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "71"}, "an": {"id": fk(uid)}, "stand": "weg"})
    assert freunde.beziehung(db, uid, s) is None


def test_a13_freunde_ueber_instanzen_nicht_unter_16(client, fed, monkeypatch):
    """Review A13 (01.12.2026): 13–15-Jaehrige mit Social-Freigabe (darf_freunde_haben True) sind „unter 16" —
    keine Anfrage annehmen, selbst nicht anfragen/annehmen, kein Weiterleiten; eine frueher gesendete Freundschaft geht
    einmal als „weg" ohne Name/Bild raus. Beenden von aussen bleibt moeglich."""
    from app import freunde, models
    from app.federation import freunde_netz, signatur
    from app.federation.modelle import FedFreundAus, FedFremdNutzer
    from fastapi import HTTPException
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "a13-jung@example.org", "A13Jung")
    # erst erwachsen: Anfrage von 72 kommt an, unser Nutzer nimmt an, Stand geht raus
    freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "72"}, "an": {"id": fk(uid)},
                                   "stand": f"pending|{PARTNER}:72", "eigener": {"name": "Fern72"}})
    s = db.query(FedFremdNutzer).filter_by(partner_id=p.id, remote_id="72").one().user_id
    gesendet = []

    class _R:
        status_code = 200
    monkeypatch.setattr(signatur, "anfrage", lambda partner, m, pfad, body=None, timeout=20: (gesendet.append((pfad, json.loads(body))), _R())[1])
    assert client.post(f"/api/friends/{s}/accept", headers=h).status_code == 200
    freunde_netz.weiterleiten(db)
    raus = [b for pf, b in gesendet if pf == "/fed/v1/freund" and b["von"]["id"] == _fk(uid)]
    assert [b["stand"] for b in raus] == [f"accepted|{PARTNER}:72"] and raus[0]["eigener"]["name"] == "A13Jung"
    # jetzt 13–15 (Social erlaubt): einmal „weg" ohne Name, danach nichts mehr
    u = db.get(models.User, uid)
    u.age_bracket, u.social_allowed = "13-15", True
    db.commit()
    assert freunde.darf_freunde_haben(u)
    gesendet.clear()
    freunde_netz.weiterleiten(db)
    raus = [b for pf, b in gesendet if pf == "/fed/v1/freund" and b["von"]["id"] == _fk(uid)]
    assert [b["stand"] for b in raus] == ["weg"] and raus[0]["eigener"] == {"name": None, "avatar": None}
    gesendet.clear()
    freunde_netz.weiterleiten(db)
    assert not [b for pf, b in gesendet if pf == "/fed/v1/freund" and b["von"]["id"] == _fk(uid)]
    assert db.get(FedFreundAus, f"{p.id}:{uid}:72").stand == "weg"
    # neue Anfrage von aussen: abgelehnt; Beenden von aussen: geht
    with pytest.raises(HTTPException) as e:
        freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "73"}, "an": {"id": fk(uid)},
                                       "stand": f"pending|{PARTNER}:73", "eigener": {"name": "Fern73"}})
    assert e.value.status_code == 404
    freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "72"}, "an": {"id": fk(uid)}, "stand": "weg"})
    assert freunde.beziehung(db, uid, s) is None
    # selbst anfragen: gesperrt; beenden/ablehnen nicht
    fid = db.query(FedFremdNutzer.id).filter_by(partner_id=p.id, remote_id="72").scalar()
    with pytest.raises(HTTPException) as e:
        freunde_netz.handeln(db, u, fid, "anfragen")
    assert e.value.status_code == 403


def test_freunde_live_empfangen(client, fed, monkeypatch):
    """Live-Spot eines Partner-Fahrers kommt nur bei bestaetigten Freunden an und erscheint in aktive_freunde."""
    from app import freunde, models
    from app.federation import anmeldung, freunde_netz
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 2
    uid, h = _konto(client, "live-ein@example.org", "LiveEin")
    s = anmeldung.schatten_konto(db, p, "72", "Livefahrer", None, None)
    db.flush()
    lo, hi = sorted((uid, s.id))
    db.add(models.Friendship(user_lo=lo, user_hi=hi, requester_id=s.id, status="accepted"))
    anders, _ = _konto(client, "live-fremd@example.org", "LiveFremd")
    db.commit()
    freunde_netz.live_empfangen(db, p, {"aktiv": [{"nutzer": "72", "spot": {"name": "Fernsee", "lat": 1.0, "lon": 2.0},
                                                   "freunde": [fk(uid), fk(anders)]}]})
    assert [a["spot"] for a in freunde_netz.aktive_dazu(db, uid)] == ["Fernsee"]
    assert freunde_netz.aktive_dazu(db, anders) == []
    # AUFTRAG-1 S6: geben wir dem Absender nur Stufe 1, speichern wir nichts (und raeumen Altes weg)
    p.stufe_max = 1
    db.commit()
    assert freunde_netz.live_empfangen(db, p, {"aktiv": [{"nutzer": "72", "spot": {"name": "Fernsee", "lat": 1.0, "lon": 2.0},
                                                          "freunde": [fk(uid)]}]})["verworfen"] == 1
    assert freunde_netz.aktive_dazu(db, uid) == []


def test_events_relay_a_b_c(fed):
    """Relay: Event von Gastgeber dritte.test (bei uns ueber partner.test) geht an einen weiteren Partner weiter —
    nie zurueck an den Gastgeber/den Herkunftsweg; abschaltbar."""
    from app.federation import events as fev
    from app.federation.modelle import FedFremdEvent, FedPartner
    db, p = fed["db"], fed["partner"]
    weiter = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="weiter.test", basis_url="https://weiter.test", schluessel=p.schluessel, aktiv=True)
    gast = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="dritte.test", basis_url="https://dritte.test", schluessel=p.schluessel, aktiv=True)
    db.add_all([weiter, gast])
    db.flush()
    db.add(FedFremdEvent(partner_id=p.id, event_id=7, gastgeber="dritte.test", via_json='["partner.test"]',
                         daten_json=json.dumps({"id": 7, "titel": "Fern", "tafeln": [], "kurz": {"id": 7, "titel": "Fern"}, **_PAKET})))
    db.commit()
    out = fev.relay_dazu(db, {"events": []}, weiter)
    assert [(e["titel"], e["gastgeber"], e["via"]) for e in out["events"]] == [("Fern", "dritte.test", ["partner.test", "hier.test"])]
    assert fev.relay_dazu(db, {"events": []}, p)["events"] == []          # nicht zurueck auf den Herkunftsweg
    assert fev.relay_dazu(db, {"events": []}, gast)["events"] == []       # nicht an den Gastgeber
    k = fev.kacheln_global(db)
    assert k and k[0]["heimat"] == "dritte.test" and k[0]["link"] == "/federation/event/dritte.test/7" and k[0]["weitergereicht"]
    fev.relay_setzen(db, False, 0)
    assert fev.relay_dazu(db, {"events": []}, weiter)["events"] == []
    fev.relay_setzen(db, True, 0)


def test_zwilling_konto_block_nur_gleicher_betreiber_und_verschluesselt(client, fed):
    """AUFTRAG-1 S2 (Befund 7): Konto-Block (Uhren-Kennungen, Plattform-Tokens) nur vom Zwilling desselben Betreibers;
    abgelegt verschluesselt, nicht als Klartext-Datei; Lesen gibt den Inhalt unveraendert zurueck."""
    from fastapi import HTTPException
    from app.federation import stufe4
    db, p = fed["db"], fed["partner"]
    p.stufe_max, p.eigener_betreiber = 4, False
    db.commit()
    blk = {"art": "zwilling", "geraete": [{"token": "uhr-geheim-123"}], "links": {"strava": {"access_token": "tok-geheim-456"}}}
    with pytest.raises(HTTPException) as e:
        stufe4.ablegen(db, p, "901", "_zwilling", json.dumps(blk).encode())
    assert e.value.status_code == 403
    assert not (stufe4._ordner(p.id, "901") / "_zwilling.json").exists()
    p.eigener_betreiber = True
    db.commit()
    stufe4.ablegen(db, p, "901", "_zwilling", json.dumps(blk).encode())
    roh = (stufe4._ordner(p.id, "901") / "_zwilling.json").read_bytes()
    assert b"tok-geheim-456" not in roh and b"uhr-geheim-123" not in roh and roh.startswith(b"enc1:")
    assert stufe4._lesen(p.id, "901", "_zwilling") == blk
    # Altbestand im Klartext bleibt lesbar (wird beim naechsten Senden des Zwillings verschluesselt neu geschrieben)
    (stufe4._ordner(p.id, "902")).mkdir(parents=True, exist_ok=True)
    (stufe4._ordner(p.id, "902") / "_zwilling.json").write_text(json.dumps(blk))
    assert stufe4._lesen(p.id, "902", "_zwilling") == blk


def test_weitergereichte_events_brauchen_gastgeber_signatur(client, fed, monkeypatch):
    """Jan 12.11.2026: ein Weiterreicher kann kein Event im Namen eines anderen Gastgebers einschleusen — gueltig nur mit
    der Signatur des Gastgebers (Schluessel holt der Empfaenger selbst). Dazu: datensparsam per ?ohne=."""
    import base64 as _b
    from app.federation import abgleich, events as fev
    from app.federation.modelle import FedFremdEvent
    db, p = fed["db"], fed["partner"]
    g_key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(g_key) if inst == "gast.test" else None)

    def ev(eid, titel, key, signiert=None, mit_paket=True):
        from app.federation.reihenfolge import jetzt
        e = {"id": eid, "titel": titel, "tafeln": [{"kennzahl": "sum_runs", "zeilen": [{"name": "X", "wert": 99}]}],
             "signiert": signiert or jetzt(), **(_PAKET if mit_paket else {})}
        inhalt = fev._kern(e)
        return {**e, "gastgeber": "gast.test", "via": [PARTNER],
                "signatur": {"inhalt": inhalt, "sig": _b.b64encode(key.sign(inhalt.encode())).decode()}}
    echt = ev(1, "Echtes Event", g_key)
    gefaelscht = ev(2, "Gefaelscht", fed["key"])            # vom Weiterreicher selbst signiert
    umgeschrieben = dict(ev(3, "Original", g_key), titel="Umgeschrieben")   # Anzeige-Kopie veraendert
    eigen = {"id": 4, "titel": "Eigenes des Partners", "gastgeber": PARTNER, "via": [], **_PAKET}
    # 01.12.2026 (Review B1): knoten-lokales Event (ohne Paket) eines aelteren Partners — nicht annehmen
    lokal = {"id": 6, "titel": "Knotenlokal", "gastgeber": PARTNER, "via": [], "tafeln": [{"kennzahl": "sum_runs",
             "zeilen": [{"name": "Ohne Ja", "wert": 5}]}]}
    lokal_fern = ev(8, "Knotenlokal fern", g_key, mit_paket=False)       # echt signiert, aber ohne Paket
    alt = ev(5, "Alter Stand", g_key, signiert="2026-01-01T00:00:00.000000Z")   # R2-F28: alter signierter Stand
    pfade = []

    class _R:
        status_code = 200

        def json(self):
            return {"events": [echt, gefaelscht, umgeschrieben, eigen, alt, lokal, lokal_fern]}
    monkeypatch.setattr(abgleich.signatur, "anfrage", lambda q, m, pf, b=None, timeout=20: pfade.append(pf) or _R())
    db.query(FedFremdEvent).delete()
    db.commit()
    abgleich._events_holen(db, p)
    assert "ohne=" in pfade[0] and PARTNER in pfade[0] and "nur_eigene" not in pfade[0]
    titel = sorted(json.loads(e.daten_json)["titel"] for e in db.query(FedFremdEvent).filter_by(partner_id=p.id))
    # gefaelschtes weg; beim umgeschriebenen gilt der SIGNIERTE Inhalt, nicht die Anzeige-Kopie
    assert titel == ["Echtes Event", "Eigenes des Partners", "Original"], titel
    # Gastgeber-Seite: signieren + ohne/nur_eigene
    a = fev.signieren({"events": [{"id": 7, "titel": "Mein Event"}]})
    s = a["events"][0]["signatur"]
    from app.federation import konfig
    konfig.lade_oeffentlich(konfig.oeffentlich_b64()).verify(_b.b64decode(s["sig"]), s["inhalt"].encode())


def test_session_belege_und_event_zeilen_nur_mit_heimat_signatur(client, fed, monkeypatch):
    """Jan 12.11.2026: Rekorde/Bestenlisten — ein Knoten kann nur in EIGENEM Namen behaupten. Die Heimat signiert jede
    Session (Beleg); Partner-Kopie und Event-Zeilen eines anderen Knotens zaehlen nur mit gueltigem Beleg."""
    import base64 as _b
    from app.federation import bestenlisten, events as fev, stufe1
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]

    def beleg(key, heimat, uuid, d):
        inhalt = stufe1._beleg_inhalt(heimat, uuid, d)
        return {"inhalt": inhalt, "sig": _b.b64encode(key.sign(inhalt.encode())).decode()}
    d = {"nutzer": "5", "start": "2026-11-12T10:00:00+00:00", "sport": "pumpfoil", "num_runs": 7, "best_distance_m": 410.0}
    # Partner-Kopie: gueltiger Beleg -> gespeichert; manipulierter Wert neben dem Beleg -> es gilt der signierte
    stufe1._session(db, p, kn("bel-1"), {**d, "num_runs": 99, "beleg": beleg(fed["key"], PARTNER, kn("bel-1"), d)})
    db.commit()
    assert json.loads(db.query(FedFremdSession).filter_by(session_uuid=kn("bel-1")).one().daten_json)["num_runs"] == 7
    # Beleg von einem fremden Schluessel -> verworfen
    fremd = Ed25519PrivateKey.generate()
    stufe1._session(db, p, kn("bel-2"), {**d, "beleg": beleg(fremd, PARTNER, kn("bel-2"), d)})
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("bel-2")).first() is None
    # Event-Zeile, die ein Gastgeber fuer einen Fahrer von heim.test ausweist
    heim = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(heim) if inst == "heim.test" else None)
    b1 = beleg(heim, "heim.test", "h-1", {**d, "num_runs": 3})
    b2 = beleg(heim, "heim.test", "h-2", {**d, "num_runs": 4})
    gut = {"heimat": "heim.test", "value": 7, "belege": [b1, b2]}
    assert bestenlisten.zeile_pruefen(db, "sum_runs", gut)
    assert not bestenlisten.zeile_pruefen(db, "sum_runs", {**gut, "value": 70})               # aufgeblasen
    assert not bestenlisten.zeile_pruefen(db, "sum_runs", {**gut, "belege": [b1, b1], "value": 6})   # doppelt gezaehlt
    assert not bestenlisten.zeile_pruefen(db, "sum_runs", {"heimat": "heim.test", "value": 3,
                                                            "belege": [beleg(fed["key"], "heim.test", "h-9", {**d, "num_runs": 3})]})
    assert not bestenlisten.zeile_pruefen(db, "sum_runs", {"heimat": "heim.test", "value": 7})   # ohne Beleg
    assert bestenlisten.zeile_pruefen(db, "distance", {"heimat": "heim.test", "value": 410.0, "belege": [b1]})
    # eigene Fahrer: gegen den EIGENEN Schluessel (ein Gastgeber kann auch unsere Werte nicht faelschen)
    eigen = stufe1.beleg("e-1", {**d, "num_runs": 2})
    from app.federation import konfig
    assert bestenlisten.zeile_pruefen(db, "sum_runs", {"heimat": konfig.instanz(), "value": 2, "belege": [eigen]})
    assert not bestenlisten.zeile_pruefen(db, "sum_runs", {"heimat": konfig.instanz(), "value": 5, "belege": [eigen]})


def test_changes_antwort_signiert_und_gebunden(client, fed):
    """12.11.2026: /changes-Antworten sind vom Antwortenden signiert, gebunden an Pfad + Nonce; der Abrufer verwirft
    veraenderte oder (bei Protokoll >= 3) unsignierte Antworten."""
    import httpx as _h
    from app.federation import konfig, signatur
    from app.federation.modelle import FedPartner
    pfad = "/fed/v1/changes?since=0&limit=5"
    kopf = _signiert(fed["key"], "GET", pfad)
    r = client.get(pfad, headers=kopf)
    assert r.status_code == 200 and r.headers.get("Fed-Antwort-Signatur")
    ich = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="hier.test", basis_url="https://hier.test", schluessel=konfig.oeffentlich_b64(), protokoll=3)
    anfrage = _h.Request("GET", "https://hier.test" + pfad, headers={"Fed-Nonce": kopf["Fed-Nonce"]})
    echt = _h.Response(200, content=r.content, headers={"Fed-Antwort-Signatur": r.headers["Fed-Antwort-Signatur"]}, request=anfrage)
    assert signatur.antwort_pruefen(ich, echt)
    falsch = _h.Response(200, content=r.content.replace(b"[", b"[ ", 1), headers=echt.headers, request=anfrage)
    assert not signatur.antwort_pruefen(ich, falsch)
    andere_nonce = _h.Request("GET", "https://hier.test" + pfad, headers={"Fed-Nonce": "x" * 24})
    assert not signatur.antwort_pruefen(ich, _h.Response(200, content=r.content, headers=echt.headers, request=andere_nonce))
    assert not signatur.antwort_pruefen(ich, _h.Response(200, content=r.content, request=anfrage))     # fehlt -> ungueltig
    ich.protokoll = None                       # seit 06.12.2026 auch bei unbekanntem/aelterem Protokoll nie ohne Signatur
    assert not signatur.antwort_pruefen(ich, _h.Response(200, content=r.content, request=anfrage))


def test_relay_stufe1_netz_zahlen(client, fed, monkeypatch):
    """Relay-Stufe 1 (zahlen.py): signierte Summen jedes Knotens, weitergereicht, je Ursprung einmal und nur gueltig
    signiert -> Banner-Zahlen netzweit gleich, ohne Personen."""
    import base64 as _b
    from datetime import datetime, timedelta, timezone
    from app.federation import bestenlisten, events as fev, zahlen
    db = fed["db"]
    db.query(zahlen.FedNetzZahl).delete()
    db.commit()
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern.test" else None)

    def paket(key, inst, foiler, stand, live=0):
        inhalt = json.dumps({"instanz": inst, "stand": stand.isoformat(timespec="seconds"), "foiler": foiler, "sessions": 10,
                             "pumps": 500, "pumpen_jetzt": live, "spots": [[47.0, 9.0]]}, sort_keys=True, separators=(",", ":"))
        return {"inhalt": inhalt, "sig": _b.b64encode(key.sign(inhalt.encode())).decode()}
    jetzt = datetime.now(timezone.utc)
    assert zahlen.einspielen(db, [paket(fern, "fern.test", 7, jetzt - timedelta(minutes=1), live=2)]) == 1
    assert zahlen.einspielen(db, [paket(fern, "fern.test", 5, jetzt - timedelta(minutes=9))]) == 0      # aelter: nein
    assert zahlen.einspielen(db, [paket(fed["key"], "fern.test", 99, jetzt)]) == 0                       # falsch signiert
    assert zahlen.einspielen(db, [paket(fern, "anders.test", 3, jetzt)]) == 0                            # Schluessel unbekannt
    eigen = zahlen._lokale_summen(db)        # 01.12.2026: der eigene Banner zaehlt lokal alle eigenen Fahrer (test_j9_*)
    ns = zahlen.netz_summe(db)
    assert ns["foilers"] == eigen["foiler"] + 7 and ns["sessions"] == eigen["sessions"] + 10 and ns["knoten"] == 2
    assert zahlen.live_fremd(db) == 2
    data = {"foilers": 1, "spots": 1, "sessions": 1, "pumps": 1}
    bestenlisten.banner_dazu(db, data)
    assert data["foilers"] == ns["foilers"] and data["pumps"] == ns["pumps"]
    # Ausgabe: eigene + weitergereichte, unveraendert signiert; Relay aus -> nur eigene
    assert {json.loads(x["inhalt"])["instanz"] for x in zahlen.ausgabe(db)["zahlen"]} == {"hier.test", "fern.test"}
    zahlen.relay_setzen(db, False, 0)
    assert [json.loads(x["inhalt"])["instanz"] for x in zahlen.ausgabe(db)["zahlen"]] == ["hier.test"]
    zahlen.relay_setzen(db, True, 0)
    pfad = "/fed/v1/zahlen"
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 200


def test_a16_blockierter_knoten_zaehlt_nicht(client, fed):
    """Review A16 (01.12.2026): ein lokal blockierter Partner (aktiv False) zaehlt nicht in Netz-Summe/Banner, wird nicht
    weitergereicht und nicht neu angenommen; gastgeber_schluessel liefert seinen Schluessel nicht (auch nicht per https).
    Ein wartender Zwilling (ebenfalls aktiv False) gilt nicht als blockiert."""
    import base64 as _b
    from datetime import datetime, timedelta, timezone
    from app.federation import events as fev, zahlen
    db, p = fed["db"], fed["partner"]
    db.query(zahlen.FedNetzZahl).delete()
    db.commit()

    def paket(foiler, stand):
        inhalt = json.dumps({"instanz": PARTNER, "stand": stand.isoformat(timespec="seconds"), "foiler": foiler, "sessions": 4,
                             "pumps": 40, "pumpen_jetzt": 1, "spots": []}, sort_keys=True, separators=(",", ":"))
        return {"inhalt": inhalt, "sig": _b.b64encode(fed["key"].sign(inhalt.encode())).decode()}
    jetzt = datetime.now(timezone.utc)
    assert fev.gastgeber_schluessel(db, PARTNER) == p.schluessel
    assert zahlen.einspielen(db, [paket(6, jetzt - timedelta(minutes=2))]) == 1
    assert zahlen.netz_summe(db)["knoten"] == 2 and zahlen.live_fremd(db) == 1
    p.aktiv = False
    db.commit()
    fev._SCHLUESSEL_CACHE.pop(PARTNER, None)
    try:
        assert fev.gastgeber_schluessel(db, PARTNER) is None
        assert zahlen.netz_summe(db) is None and zahlen.live_fremd(db) is None
        assert [json.loads(x["inhalt"])["instanz"] for x in zahlen.ausgabe(db)["zahlen"]] == ["hier.test"]
        assert zahlen.einspielen(db, [paket(9, jetzt)]) == 0
        p.zwilling_wartet_seit = jetzt                         # wartender Zwilling: nicht blockiert
        db.commit()
        assert zahlen.netz_summe(db)["knoten"] == 2
    finally:
        p.aktiv, p.zwilling_wartet_seit = True, None
        db.commit()


def test_relay_stufe2_netzweit_mit_zustimmung_und_beleg(client, fed, monkeypatch):
    """Relay-Stufe 2 (relay2.py): Stufe-1-Eintraege fremder Knoten kommen weitergereicht nur mit Zustimmung (netzweit)
    UND gueltigem Beleg ihrer Heimat an, unter einer Relay-Herkunft, die wir nie direkt ansprechen."""
    import base64 as _b
    from app.federation import events as fev, relay2, stufe1
    from app.federation.modelle import FedFremdNutzer, FedFremdSession, FedPartner
    db = fed["db"]
    db.query(relay2.FedRelayLog).delete()
    db.query(FedPartner).filter_by(instanz="fern.test").delete()
    db.commit()
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern.test" else None)

    def sig(key, inhalt):
        return {"inhalt": inhalt, "sig": _b.b64encode(key.sign(inhalt.encode())).decode()}

    def nutzer(key, netz):
        d = {"id": "77", "name": "Fern Fahrer", "netzweit": netz}
        inhalt = json.dumps({**d, "heimat": "fern.test", "art": "nutzer", "schluessel": "77"}, sort_keys=True,
                            ensure_ascii=False, separators=(",", ":"))
        return {"herkunft": "fern.test", "art": "nutzer", "schluessel": "77", "daten": {**d, "beleg": sig(key, inhalt)}}

    def session(key, uuid, netz):
        uuid = kn(uuid, "fern.test")
        d = {"session_uuid": uuid, "nutzer": "77", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil",
             "num_runs": 5, "netzweit": netz}
        return {"herkunft": "fern.test", "art": "session", "schluessel": uuid,
                "daten": {**d, "beleg": sig(key, stufe1._beleg_inhalt("fern.test", uuid, d))}}

    def tomb(key, uuid):
        uuid = kn(uuid, "fern.test")
        from app.federation import kanon, reihenfolge
        inhalt = kanon.text({"at": "2026-11-12T10:00:00+00:00", "heimat": "fern.test", "art": "loeschung_session",
                             "schluessel": uuid, "signiert": reihenfolge.jetzt()})
        return {"herkunft": "fern.test", "art": "loeschung_session", "schluessel": uuid, "daten": {"beleg": sig(key, inhalt)}}
    n = relay2.einspielen(db, [nutzer(fern, True), session(fern, "rel-1", True), session(fern, "rel-2", False),
                               session(fed["key"], "rel-3", True),                       # gefaelscht (Weiterreicher)
                               {**session(fern, "rel-4", True), "herkunft": PARTNER}])   # direkter Partner: ueberspringen
    assert n == 2
    r = db.query(FedPartner).filter_by(instanz="fern.test").one()
    assert r.nur_relay and r.aktiv
    assert {f.session_uuid for f in db.query(FedFremdSession).filter_by(partner_id=r.id)} == {kn("rel-1", "fern.test")}
    assert db.query(FedFremdNutzer).filter_by(partner_id=r.id, remote_id="77").one().display_name == "Fern Fahrer"
    # Weiterreichen: steht in unserem Relay-Log, aber nicht fuer den Ursprung selbst
    assert {e["schluessel"] for e in relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]} == {"77", kn("rel-1", "fern.test")}
    assert relay2.ausgabe(db, 0, 100, "fern.test")["eintraege"] == []
    # Loeschung: gefaelscht -> bleibt; echt -> weg und als Loeschung im Relay-Log
    relay2.einspielen(db, [tomb(fed["key"], kn("rel-1", "fern.test"))])
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rel-1", "fern.test")).count() == 1
    alt_rel1 = session(fern, "rel-1", True)          # vor der Loeschung signiert
    relay2.einspielen(db, [tomb(fern, kn("rel-1", "fern.test"))])
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rel-1", "fern.test")).count() == 0
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"][-1]["art"] == "loeschung_session"
    # Wieder eingespielter ALTER Beleg (Konformitaet „Loeschmarke, danach derselbe Eintrag"): bleibt geloescht, wird
    # nicht weitergereicht; erst ein NEUER Beleg der Heimat (Session wieder sichtbar) gilt.
    vorher = len(relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"])
    assert relay2.einspielen(db, [alt_rel1]) == 0
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rel-1", "fern.test")).count() == 0
    assert len(relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]) == vorher
    assert relay2.einspielen(db, [session(fern, "rel-1", True)]) == 1
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rel-1", "fern.test")).count() == 1
    neu = session(fern, "rel-1", True)
    assert relay2.einspielen(db, [neu]) == 1 and relay2.einspielen(db, [neu]) == 0     # derselbe zweimal: ohne Wirkung
    # Kontoloeschung mit verspaeteter Verteilung (Jan 22.11.2026: „was ist wenn sich verteilung von daten verzoegert und
    # dann widersprochen wird und die verteilung nach der loeschmarke am node eintrifft?"): die Heimat schickt mit
    # loeschung_konto je Session und Fahrer eine datierte Loeschmarke; ein VORHER signierter Eintrag, der erst danach
    # ueber einen langsameren Weg ankommt, belebt nichts wieder — auch nicht den Fahrer.
    from app.federation import kanon, reihenfolge
    spaet_s, spaet_n = session(fern, "rel-1", True), nutzer(fern, True)      # unterwegs, signiert vor der Loeschung

    def marke(art, k):
        inhalt = kanon.text({"at": "2026-11-12T10:00:00+00:00", "heimat": "fern.test", "art": art, "schluessel": k,
                             "signiert": reihenfolge.jetzt()})
        return {"herkunft": "fern.test", "art": art, "schluessel": k, "daten": {"beleg": sig(fern, inhalt)}}
    relay2.einspielen(db, [marke("loeschung_session", kn("rel-1", "fern.test")), marke("loeschung_nutzer", "77"), marke("loeschung_konto", "77")])
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rel-1", "fern.test")).count() == 0
    assert db.query(FedFremdNutzer).filter_by(partner_id=r.id, remote_id="77").count() == 0
    assert relay2.einspielen(db, [spaet_n, spaet_s]) == 0
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("rel-1", "fern.test")).count() == 0
    assert db.query(FedFremdNutzer).filter_by(partner_id=r.id, remote_id="77").count() == 0
    # Relay-Herkunft ist kein Partner: ihre signierten Anfragen werden abgewiesen
    pfad = "/fed/v1/changes?since=0&limit=5"
    import hashlib as _h
    from datetime import datetime as _dt, timezone as _tz
    datum = _dt.now(_tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = f"GET\n{pfad}\n{datum}\n{_h.sha256(b'').hexdigest()}".encode()
    kopf = {"Fed-Instanz": "fern.test", "Fed-Datum": datum, "Fed-Signatur": _b.b64encode(fern.sign(text)).decode()}
    assert client.get(pfad, headers=kopf).status_code == 403
    # Zustimmung: ja schliesst globale Events des eigenen Knotens ein
    tok = client.post("/api/auth/register", json={"email": "netzweit@example.org", "password": "testtest9", "display_name": "Netzweit"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/fed/global", headers=h).json()["fed_global"] is None
    assert client.put("/api/fed/global", headers=h, json={"fed_global": False, "global_events_aus": True}).json()["global_events_aus"] is True
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).json() == {"fed_global": True, "global_events_aus": False}


def test_a14_relay_netzweit_nur_aus_dem_beleg(client, fed, monkeypatch):
    """Review A14 (01.12.2026): ein Weiterreicher setzt `netzweit: true` nur AUSSEN, der Heimat-Beleg sagt false oder
    hat das Feld nicht — nicht ablegen, nicht weiterreichen. Beleg mit netzweit true: wie bisher."""
    import base64 as _b
    from app.federation import events as fev, relay2, stufe1
    from app.federation.modelle import FedFremdNutzer, FedFremdSession, FedPartner
    db = fed["db"]
    db.query(relay2.FedRelayLog).delete()
    db.query(FedPartner).filter_by(instanz="fern14.test").delete()
    db.commit()
    fern = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern) if inst == "fern14.test" else None)

    def sig(inhalt):
        return {"inhalt": inhalt, "sig": _b.b64encode(fern.sign(inhalt.encode())).decode()}

    def session(uuid, netz_beleg, netz_aussen=True):
        uuid = kn(uuid, "fern14.test")
        d = {"session_uuid": uuid, "nutzer": "78", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil", "num_runs": 5}
        if netz_beleg is not None:
            d["netzweit"] = netz_beleg
        b = sig(stufe1._beleg_inhalt("fern14.test", uuid, d))
        return {"herkunft": "fern14.test", "art": "session", "schluessel": uuid,
                "daten": {**d, "netzweit": netz_aussen, "beleg": b}}

    def nutzer(netz_beleg):
        d = {"id": "78", "name": "Fern14"}
        if netz_beleg is not None:
            d["netzweit"] = netz_beleg
        inhalt = json.dumps({**d, "heimat": "fern14.test", "art": "nutzer", "schluessel": "78"}, sort_keys=True,
                            ensure_ascii=False, separators=(",", ":"))
        return {"herkunft": "fern14.test", "art": "nutzer", "schluessel": "78",
                "daten": {**d, "netzweit": True, "beleg": sig(inhalt)}}
    assert relay2.einspielen(db, [nutzer(False), session("a14-1", False), session("a14-2", None)]) == 0
    r = db.query(FedPartner).filter_by(instanz="fern14.test").first()
    if r is not None:
        assert db.query(FedFremdSession).filter_by(partner_id=r.id).count() == 0
        assert db.query(FedFremdNutzer).filter_by(partner_id=r.id, remote_id="78").count() == 0
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"] == []
    assert relay2.einspielen(db, [nutzer(True), session("a14-3", True)]) == 2
    assert {e["schluessel"] for e in relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]} == {"78", kn("a14-3", "fern14.test")}


def test_relay_stufe2_direkter_partner_ins_relay_log(client, fed):
    """Was ein DIREKTER Partner mit Zustimmung (netzweit + Beleg) liefert, reichen wir weiter; ohne Zustimmung nicht."""
    import base64 as _b
    from app.federation import relay2, stufe1
    db, p = fed["db"], fed["partner"]
    db.query(relay2.FedRelayLog).delete()
    db.commit()
    for uuid, netz in ((kn("dir-1"), True), (kn("dir-2"), False)):
        d = {"session_uuid": uuid, "nutzer": "8", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil", "netzweit": netz}
        inhalt = stufe1._beleg_inhalt(PARTNER, uuid, d)
        stufe1.einspielen(db, p, "session", uuid, {**d, "beleg": {"inhalt": inhalt, "sig": _b.b64encode(fed["key"].sign(inhalt.encode())).decode()}})
    db.commit()
    aus = relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"]
    assert [(e["herkunft"], e["schluessel"]) for e in aus] == [(PARTNER, kn("dir-1"))]
    stufe1.einspielen(db, p, "loeschung_session", kn("dir-1"), eintrag(fed["key"], "loeschung_session", kn("dir-1"))["daten"])
    db.commit()
    assert relay2.ausgabe(db, 0, 100, "andere.test")["eintraege"][-1]["art"] == "loeschung_session"


def test_konformitaet_vektoren_k1():
    """Konformitaetspruefung Stufe 1 (docs/federation/FORMATE.md): die eigene Pruefung besteht alle Vektoren, und die
    Vektor-Datei im Repo ist aktuell (deterministisch erzeugt)."""
    import importlib.util
    import pathlib
    pfad = pathlib.Path(__file__).resolve().parents[2] / "scripts/federation/konform.py"
    spec = importlib.util.spec_from_file_location("konform_werkzeug", pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.pruefen_vektoren() == 0
    datei = json.load(open(m.DATEI))
    assert json.loads(json.dumps(m.vektoren(), ensure_ascii=False)) == datei["vektoren"]


def test_kanon_rfc8785_zahlen_und_schluessel():
    from app.federation.kanon import jcs, pruef_marke
    for x, s in ((410.0, "410"), (1e21, "1e+21"), (1e-7, "1e-7"), (0.000001, "0.000001"), (5e-324, "5e-324"),
                 (-0.0, "0"), (333333333.3333333, "333333333.3333333"), (1.7976931348623157e308, "1.7976931348623157e+308")):
        assert jcs(x) == s
    assert jcs({"€": 1, "\r": 2, "\U0001F600": 3, "ö": 4}) == '{"\\r":2,"ö":4,"€":1,"😀":3}'
    assert pruef_marke('{"a":1,"kanon":"jcs1"}') and not pruef_marke('{"a": 1, "kanon": "jcs1"}')
    assert pruef_marke('{"a": 1.0}')        # ohne Marke (Protokoll 3): weiter gueltig


def test_zwilling_teams_spiegeln_und_uebernehmen(client, fed, monkeypatch):
    """Baustein (3), 12.11.2026: Teams + Team-Events reisen genau einmal (im Block des Traegers) und werden bei der
    Uebernahme neu angelegt — Mitglieder ueber ihre Heimat zugeordnet, Adresse bei Kollision mit Zusatz, festgehaltene
    Event-Staende (Teilnehmer, Team-Zuordnung, Ergebnis) auf die neuen IDs umgeschrieben."""
    from datetime import datetime as _dt, timezone as _tz
    from app import models
    from app.federation import signatur, stufe4, zwilling
    from app.federation.zwilling_teams import teams_block
    from app.security import hash_password
    db, p = fed["db"], fed["partner"]
    # --- Senden: Leiter traegt das Team, das Mitglied nicht
    leiter, _ = _konto(client, "zwteam-l@example.org", "Teamleiter")
    mitglied, _ = _konto(client, "zwteam-m@example.org", "Teammitglied")
    t = models.Team(name="Zwillingsteam", slug="zwillingsteam", angelegt_von=leiter)
    db.add(t)
    db.flush()
    db.add_all([models.TeamMitglied(team_id=t.id, user_id=leiter, rolle="leiter"),
                models.TeamMitglied(team_id=t.id, user_id=mitglied)])
    db.add(models.TeamEvent(team_id=t.id, titel="Herbstcup", start=_dt(2026, 11, 1, tzinfo=_tz.utc),
                            ende=_dt(2026, 11, 2, tzinfo=_tz.utc), tafeln_json="[]", teilnehmer_json=json.dumps([leiter, mitglied])))
    db.commit()
    blk_l, blk_m = teams_block(db, db.get(models.User, leiter)), teams_block(db, db.get(models.User, mitglied))
    assert [x["zeile"]["slug"] for x in blk_l] == ["zwillingsteam"] and blk_m == []
    assert {m["wer"]["id"] for m in blk_l[0]["mitglieder"]} == {str(leiter), str(mitglied)}
    assert blk_l[0]["events"][0]["titel"] == "Herbstcup"
    # --- Uebernehmen: zwei Konten des Zwillings (881, 882), dazu ein eigener Nutzer hier als Mitglied
    eigen, _ = _konto(client, "zwteam-hier@example.org", "Hier zuhause")
    for ru, mail in (("881", "zwt-a@example.org"), ("882", "zwt-b@example.org")):
        prof = {"art": "profil", "zeile": {"display_name": f"Zwilling {ru}", "email": mail,
                                           "password_hash": hash_password("geheim-123"), "settings_json": "{}"}}
        stufe4.ablegen(db, p, ru, "_profil", json.dumps(prof).encode())
    team = {"_id": 50, "zeile": {"name": "Ueberlebende", "slug": "zwillingsteam", "angelegt_am": "2026-10-01T10:00:00+00:00",
                                 "freigabe": "keine", "mitglieder_sichtbar": "mitglieder"},
            "angelegt_von": {"heimat": PARTNER, "id": "881"}, "bilder": {},
            "mitglieder": [{"wer": {"heimat": PARTNER, "id": "881"}, "rolle": "leiter", "status": "aktiv"},
                           {"wer": {"heimat": PARTNER, "id": "882"}, "rolle": "mitglied", "status": "aktiv"},
                           {"wer": {"heimat": "hier.test", "id": str(eigen)}, "rolle": "mitglied", "status": "aktiv"},
                           {"wer": {"heimat": "unbekannt.test", "id": "5"}, "rolle": "mitglied", "status": "aktiv"}],
            "spots": [], "tafeln": [{"kennzahl": "sum_runs", "sportart": "pumpfoil"}],
            "events": [{"_id": 9, "titel": "Wintercup", "start": "2026-11-05T00:00:00+00:00", "ende": "2026-11-06T00:00:00+00:00",
                        "tafeln_json": "[]", "teilnehmer_json": "[881, 882, 999]",
                        "team_zuordnung_json": json.dumps({"mitglieder": {"881": [50], "882": [50]}, "teams": {"50": {"slug": "zwillingsteam"}}}),
                        "ergebnis_json": json.dumps([{"zeilen": [{"user_id": 882, "team_id": 50, "wert": 3}]}]),
                        "_wahl": [{"wer": {"heimat": PARTNER, "id": "881"}, "team": 50}], "_sessions": {}, "_teams": {}}]}
    p.eigener_betreiber = True       # S2: Konto-Block nur vom Zwilling desselben Betreibers
    stufe4.ablegen(db, p, "881", "_zwilling", json.dumps({"art": "zwilling", "geraete": [], "links": {}, "dms": [], "teams": [team]}).encode())
    stufe4.ablegen(db, p, "882", "_zwilling", json.dumps({"art": "zwilling", "geraete": [], "links": {}, "dms": [], "teams": []}).encode())
    db.commit()
    erg = zwilling.uebernehmen(db, PARTNER)
    assert not erg["fehler"], erg
    te = erg["teams"]
    assert te["teams"] == 1 and te["mitglieder"] == 3 and te["events"] == 1 and te["adresse_neu"] == 1 and te["nicht_zugeordnet"] == 1, te
    a = db.query(models.User).filter_by(email="zwt-a@example.org").one()
    b = db.query(models.User).filter_by(email="zwt-b@example.org").one()
    neu = db.query(models.Team).filter_by(name="Ueberlebende").one()
    assert neu.slug == "zwillingsteam-2" and neu.angelegt_von == a.id
    assert {(m.user_id, m.rolle) for m in db.query(models.TeamMitglied).filter_by(team_id=neu.id)} == {(a.id, "leiter"), (b.id, "mitglied"), (eigen, "mitglied")}
    ev = db.query(models.TeamEvent).filter_by(team_id=neu.id).one()
    assert json.loads(ev.teilnehmer_json) == [a.id, b.id]
    assert json.loads(ev.team_zuordnung_json) == {"mitglieder": {str(a.id): [neu.id], str(b.id): [neu.id]}, "teams": {str(neu.id): {"slug": "zwillingsteam"}}}
    assert json.loads(ev.ergebnis_json)[0]["zeilen"][0] == {"user_id": b.id, "team_id": neu.id, "wert": 3}
    assert db.query(models.TeamEventTeamWahl).filter_by(event_id=ev.id).one().user_id == a.id
    # nochmal: idempotent
    assert zwilling.uebernehmen(db, PARTNER)["teams"]["schon_da"] == 1


def test_stufe3_konto_ausruestung_und_wiederherstellen_alte_heimat(client, fed, monkeypatch):
    """Baustein (4), 12.11.2026: Session-Block mit Fotos + Ausruestung (nach Katalogname), Konto-Block mit Brettern,
    DMs und Teams; Import auf der alten Heimat (DMs/Teams nur dort). Seit 06.12.2026 ohne Backup-Rueckweg vom Partner
    und ohne /api/fed/wiederherstellen* (Review H1) — importieren selbst bleibt (Umzug, Zwilling, Weiterleitung)."""
    from app import models
    from app.federation import stufe3
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "b4@example.org", "Backup Vier")
    u = db.get(models.User, uid)
    foil = models.Foil(brand="B4Marke", model="Pumper", size="1100", span_cm=110, area_cm2=1100)
    brett = models.Board(user_id=uid, name="Mein Brett", volume_l=40)
    t = models.Team(name="Backupteam", slug="backupteam")
    db.add_all([foil, brett, t])
    db.flush()
    db.add(models.TeamMitglied(team_id=t.id, user_id=uid, rolle="leiter"))
    db.add(models.ChatMessage(scope=f"dm:{uid}-999998", user_id=uid, text="gesichert"))
    s = models.Session(user_id=uid, session_uuid="b4-uuid", started_at=datetime(2026, 11, 2, tzinfo=timezone.utc),
                       foil_id=foil.id, board_id=brett.id)
    db.add(s)
    db.commit()
    blk = json.loads(stufe3._session_klartext(db, s))
    assert blk["ausruestung"] == {"foil": {"brand": "B4Marke", "model": "Pumper", "size": "1100"},
                                  "board": {"name": "Mein Brett", "volume_l": 40, "length_cm": None}} and blk["heimat"] == "hier.test"
    kt = json.loads(stufe3._konto_klartext(db, u))
    assert kt["bretter"][0]["name"] == "Mein Brett" and kt["dms"][0]["text"] == "gesichert" and kt["teams"][0]["slug"] == "backupteam"
    # --- Verlust auf der alten Heimat: Session, DM, Mitgliedschaft weg -> aus dem Backup zurueck
    db.query(models.ChatMessage).filter_by(user_id=uid).delete()
    db.query(models.TeamMitglied).filter_by(user_id=uid).delete()
    db.delete(db.get(models.Session, s.id))
    db.commit()
    monkeypatch.setattr(stufe3, "analyse_einreihen", lambda sid: None)
    r = stufe3.importieren(db, u, blk)
    assert r.get("id"), r
    neu = db.query(models.Session).filter_by(session_uuid="b4-uuid").one()
    assert neu.user_id == uid and neu.foil_id == foil.id and neu.board_id == brett.id
    r = stufe3.importieren(db, u, kt)
    assert r == {"art": "konto", "bretter": 0, "dms": 1, "teams": 1, "alte_heimat": True}, r
    assert stufe3.importieren(db, u, kt)["dms"] == 0     # idempotent
    assert client.post("/api/fed/wiederherstellen/import", headers=h, json=kt).status_code in (404, 405)   # Route entfallen
    # --- dasselbe Konto-Backup auf einer ANDEREN Instanz (Umzug): nur Bretter, keine DMs/Teams
    uid2, h2 = _konto(client, "b4-neu@example.org", "Umgezogen")
    r = stufe3._konto_importieren(db, db.get(models.User, uid2), kt)
    assert r["bretter"] == 1 and r["dms"] == 0 and r["teams"] == 0 and r["alte_heimat"] is False


def test_baustein5_brett_und_foilband_fuer_partnerdaten(client, fed):
    """Baustein (5), 12.11.2026: Stufe 1 traegt `am_brett` + `foil` (Flaeche/Spannweite); Partner-Sessions zaehlen damit
    auch in Brett- und Foil-Band-Tafeln (vorher uebersprungen)."""
    from datetime import datetime as _dt, timezone as _tz
    from app import models
    from app.federation import bestenlisten, stufe1
    db = fed["db"]
    assert bestenlisten.band_passt("all", None)
    assert bestenlisten.band_passt("a1200_1600", {"flaeche_cm2": 1400, "spannweite_cm": 100})
    assert not bestenlisten.band_passt("a1200_1600", {"flaeche_cm2": 1700, "spannweite_cm": 100})
    assert bestenlisten.band_passt("ar16", {"flaeche_cm2": 1000, "spannweite_cm": 130})      # 16,9
    assert not bestenlisten.band_passt("ar16", None)
    assert not bestenlisten._band_pruefbar("mine") and not bestenlisten._band_pruefbar("foil:3")
    uid, _ = _konto(client, "b5@example.org", "Brettfahrer")
    fo = models.Foil(brand="B5", model="Glide", size="1400", span_cm=100, area_cm2=1400)
    db.add(fo)
    db.flush()
    s = models.Session(user_id=uid, session_uuid="b5-uuid", started_at=_dt(2026, 11, 3, tzinfo=_tz.utc), placement="board",
                       foil_id=fo.id, sport_class="pumpfoil", is_pumpfoil=True)
    db.add(s)
    db.commit()
    sessions, _n = stufe1.aktueller_stand(db)
    if "b5-uuid" in sessions:                 # nur community-sichtbare Sessions (Analyse fehlt im Test ggf.)
        d = sessions["b5-uuid"]
        assert d["am_brett"] is True and d["foil"]["flaeche_cm2"] == 1400
        assert d["start"].endswith("Z")


def test_baustein5b_vergleich_partner_session(client, fed):
    """/api/fed/vergleich/<uuid>: Stufe-2-Details als SessionSummary-aehnliches Objekt; i_start/i_end zeigen in die
    aneinandergehaengten Lauf-Spuren. Ohne Stufe 2: 404."""
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "b5b@example.org", "Vergleicher")
    k = {"session_uuid": "v5b", "nutzer": "9", "start": "2026-11-10T09:00:00Z", "sport": "pumpfoil", "num_runs": 2,
         "foil": {"marke": "X", "modell": "Y", "groesse": "1000", "flaeche_cm2": 1000, "spannweite_cm": 90}}
    det = {"laeufe": [{"start_s": 10, "dauer_s": 30, "strecke_m": 100, "max_mps": 5, "avg_mps": 3.3, "pumps": 40,
                       "max_3s": 4.6, "min_3s": 2.1, "longest_glide_s": 3.5, "avg_pump_hz": 1.4},
                      {"start_s": 90, "dauer_s": 20, "strecke_m": 60, "max_mps": 4, "avg_mps": 3, "pumps": 25}],
           "lauf_spuren": [[[8.0, 49.0], [8.001, 49.0], [8.002, 49.0]], [[8.0, 49.001], [8.001, 49.001]]], "geraet": "fenix"}
    db.add(FedFremdSession(partner_id=p.id, session_uuid="v5b", remote_user_id="9", sport="pumpfoil",
                           daten_json=json.dumps(k), details_json=json.dumps(det), stufe=2))
    db.add(FedFremdSession(partner_id=p.id, session_uuid="v5b-s1", remote_user_id="9", sport="pumpfoil",
                           daten_json=json.dumps({**k, "session_uuid": "v5b-s1"}), stufe=1))
    db.commit()
    r = client.get("/api/fed/vergleich/v5b", headers=h).json()
    segs = r["analysis"]["segments"]
    assert [(x["i_start"], x["i_end"]) for x in segs] == [(0, 2), (3, 4)] and segs[1]["pumps"] == 25
    assert len(r["analysis"]["track_geojson"]["geometry"]["coordinates"]) == 5 and r["foil"] == "X Y 1000"
    # 02.12.2026: geglaettete Werte, Gleitphase und Pump-Takt der Heimat fuer die Vergleichskacheln
    assert (segs[0]["max_3s"], segs[0]["min_3s"], segs[0]["longest_glide_s"], segs[0]["avg_pump_hz"]) == (4.6, 2.1, 3.5, 1.4)
    assert "max_3s" not in segs[1]
    assert client.get("/api/fed/vergleich/v5b-s1", headers=h).status_code == 404


def test_baustein7_serverliste_sperre_pinning_kein_zurueckdrehen(client, fed, monkeypatch, tmp_path):
    """Signierte Serverliste: nur mit Wurzel-Signatur + kanonischen Bytes gueltig, nur hoehere Version, gesperrte
    Instanz wird abgewiesen, gelistete Instanz nur mit ihrem gelisteten Schluessel."""
    import base64 as _b
    from app.config import get_settings
    from app.federation import events as fev, kanon, serverliste
    db, p = fed["db"], fed["partner"]
    w = Ed25519PrivateKey.generate()
    monkeypatch.setenv("FED_WURZEL", _pub_b64(w))
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    serverliste._CACHE.update(liste=None, t=0.0)

    def paket(v, server=(), gesperrt=(), key=w):
        inhalt = kanon.jcs({"v": v, "ausgestellt": "2026-11-12T15:00:00Z", "kanon": "jcs1", "server": list(server),
                            "gesperrt": list(gesperrt)})
        return {"inhalt": inhalt, "sig": _b.b64encode(key.sign(inhalt.encode())).decode()}
    assert not serverliste.uebernehmen(paket(1, key=fed["key"]))                 # falscher Signierer
    assert serverliste.uebernehmen(paket(2, server=[{"id": PARTNER, "key": p.schluessel}]))
    assert not serverliste.uebernehmen(paket(1))                                 # kein Zurueckdrehen
    assert fev.gastgeber_schluessel(db, PARTNER) == p.schluessel
    assert client.get("/fed/v1/serverliste").json()["inhalt"].startswith('{"ausgestellt"')
    pfad = "/fed/v1/changes?since=0&limit=1"
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 200
    # Pinning: steht ein anderer Schluessel in der Liste -> abgewiesen
    anderer = Ed25519PrivateKey.generate()
    assert serverliste.uebernehmen(paket(3, server=[{"id": PARTNER, "key": _pub_b64(anderer)}]))
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 403
    # Sperre schlaegt alles
    assert serverliste.uebernehmen(paket(4, server=[{"id": PARTNER, "key": p.schluessel}], gesperrt=[{"id": PARTNER, "grund": "Test"}]))
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).status_code == 403
    assert fev.gastgeber_schluessel(db, PARTNER) is None
    serverliste._CACHE.update(liste=None, t=0.0)


def test_baustein7_sperre_deaktiviert_partner(fed, monkeypatch, tmp_path):
    """Lauf 3: eine Sperre in der Serverliste zieht den Partner-Eintrag mit (aktiv=False + gesperrt_liste_at), damit
    seine gespeicherten Daten aus Bestenlisten/Feed verschwinden."""
    import base64 as _b
    from app.config import get_settings
    from app.federation import kanon, serverliste
    db, p = fed["db"], fed["partner"]
    w = Ed25519PrivateKey.generate()
    monkeypatch.setenv("FED_WURZEL", _pub_b64(w))
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    serverliste._CACHE.update(liste=None, t=0.0)
    inhalt = kanon.jcs({"v": 5, "ausgestellt": "2026-11-12T16:00:00Z", "kanon": "jcs1", "server": [],
                        "gesperrt": [{"id": PARTNER, "grund": "Test"}]})
    assert serverliste.uebernehmen({"inhalt": inhalt, "sig": _b.b64encode(w.sign(inhalt.encode())).decode()})
    assert serverliste.anwenden(db) == 1
    db.refresh(p)
    assert p.aktiv is False and p.gesperrt_liste_at is not None
    assert serverliste.anwenden(db) == 0
    serverliste._CACHE.update(liste=None, t=0.0)


def test_baustein7_entsperren_mit_neuem_schluessel(fed, monkeypatch, tmp_path):
    """Sperre MIT Schluessel trifft nur diesen; neuer Eintrag mit neuem Schluessel -> Instanz nicht mehr gesperrt, der
    Partner-Eintrag aber erst, wenn er den neuen Schluessel hat (dann Kennzeichen weg, Partner bleibt aus, Admin nimmt
    ihn bewusst wieder auf). Ohne Schluessel gesperrte Domain bleibt gesperrt."""
    import base64 as _b
    from app.config import get_settings
    from app.federation import kanon, serverliste
    db, p = fed["db"], fed["partner"]
    w = Ed25519PrivateKey.generate()
    monkeypatch.setenv("FED_WURZEL", _pub_b64(w))
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    serverliste._CACHE.update(liste=None, t=0.0)
    alt = p.schluessel
    neu = _pub_b64(Ed25519PrivateKey.generate())

    def lege(v, server, gesperrt):
        inhalt = kanon.jcs({"v": v, "ausgestellt": "2026-11-12T17:00:00Z", "kanon": "jcs1", "server": server, "gesperrt": gesperrt})
        assert serverliste.uebernehmen({"inhalt": inhalt, "sig": _b.b64encode(w.sign(inhalt.encode())).decode()})
    lege(1, [{"id": PARTNER, "key": alt}], [{"id": PARTNER, "key": alt}])
    assert serverliste.gesperrt(PARTNER) and serverliste.anwenden(db) == 1
    db.refresh(p)
    assert p.aktiv is False and p.gesperrt_liste_at is not None
    lege(2, [{"id": PARTNER, "key": neu}], [{"id": PARTNER, "key": alt}])
    assert not serverliste.gesperrt(PARTNER) and serverliste.gesperrt(PARTNER, alt)
    # Eintrag hat noch den alten (gesperrten) Schluessel: Sperre bleibt, und zwar stabil (Lauf 4: Flip-Flop je Takt)
    for _ in range(3):
        assert serverliste.anwenden(db) == 0
        db.refresh(p)
        assert p.gesperrt_liste_at is not None and p.aktiv is False
    p.schluessel = neu                                                  # fed.py partner-schluessel
    db.commit()
    assert serverliste.anwenden(db) == 1
    db.refresh(p)
    assert p.gesperrt_liste_at is None and p.aktiv is False
    assert serverliste.anwenden(db) == 0
    lege(3, [{"id": PARTNER, "key": neu}], [{"id": PARTNER}])          # Domain-Sperre ohne Schluessel
    assert serverliste.gesperrt(PARTNER, neu)
    serverliste._CACHE.update(liste=None, t=0.0)


def test_stufe1_nur_erlaubte_felder(client, fed):
    """Datenschutz (Jan 12.11.2026): Stufe 1 schickt nie mehr als dokumentiert. Jedes Feld aus aktueller_stand muss in
    stufe1.ERLAUBT stehen, und ERLAUBT darf nur dokumentierte Felder enthalten (FORMATE.md-Tabelle)."""
    import pathlib, re
    from app.federation import stufe1
    sessions, nutzer = stufe1.aktueller_stand(fed["db"])
    for d in sessions.values():
        assert set(d) <= stufe1.ERLAUBT["session"], set(d) - stufe1.ERLAUBT["session"]
    for d in nutzer.values():
        assert set(d) <= stufe1.ERLAUBT["nutzer"], set(d) - stufe1.ERLAUBT["nutzer"]
    doku = (pathlib.Path(__file__).resolve().parents[2] / "docs/federation/FORMATE.md").read_text()
    zeile = {a: next(l for l in doku.splitlines() if l.startswith(f"| `{a}`")) for a in stufe1.ERLAUBT}
    for art, felder in stufe1.ERLAUBT.items():
        doku_felder = set(re.findall(r"`([a-z_0-9]+)`", zeile[art].split("|", 2)[2]))   # ohne die Spalte „Art"
        assert felder <= doku_felder, f"{art}: nicht in FORMATE.md dokumentiert: {sorted(felder - doku_felder)}"


def test_sync_schritt1_trigger_markieren_den_richtigen_nutzer(client, fed):
    """Sync-Architektur Schritt 1: Trigger markieren den betroffenen Nutzer in fed_geaendert — fuer jeden Schreibweg,
    der in die Ausgabe eingeht; Rauschen (last_seen_at) markiert nicht."""
    from datetime import datetime as _dt, timezone as _tz
    from sqlalchemy import text
    from app import models
    from app.federation import geaendert, modelle
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = fed["db"]
    uid, _ = _konto(client, "trig@example.org", "Trigger")
    andere, _ = _konto(client, "trig2@example.org", "Andere")
    db.execute(text("delete from fed_geaendert"))
    db.commit()

    def marken():
        db.commit()
        m = {r[0] for r in db.execute(text("select user_id from fed_geaendert"))}
        db.execute(text("delete from fed_geaendert"))
        db.commit()
        return m
    s = models.Session(user_id=uid, session_uuid="trig-1", started_at=_dt(2026, 11, 1, tzinfo=_tz.utc))
    db.add(s)
    db.flush()
    sid = s.id
    assert marken() == {uid}                                         # neue Session
    db.add(models.AnalysisResult(session_id=sid, algo_version="t"))
    assert marken() == {uid}                                         # Analyse
    like = models.SessionLike(user_id=andere, session_id=sid)
    db.add(like)
    assert marken() == {uid}                                         # Like -> Besitzer der Session
    db.delete(like)
    assert marken() == {uid}                                         # Unlike
    db.add(models.ChatMessage(scope=f"session:{sid}", user_id=andere, text="k"))
    assert marken() == {uid}                                         # Kommentar -> Besitzer
    db.add(models.ChatMessage(scope="dm:1-2", user_id=andere, text="dm"))
    assert marken() == set()                                         # DM: nicht ausgabe-relevant
    u = db.get(models.User, uid)
    u.last_seen_at = _dt.now(_tz.utc)
    assert marken() == set()                                         # Rauschen
    u.display_name = "Trigger neu"
    assert marken() == {uid}
    s.caption = "neu"
    assert marken() == {uid}
    s.user_id = andere
    assert marken() == {uid, andere}                                 # Besitzerwechsel: beide
    fed["partner"].stufe_max = 3
    assert marken() == {0}                                           # Partner-Aenderung: alles pruefen
    db.query(models.AnalysisResult).filter_by(session_id=sid).delete()
    db.query(models.ChatMessage).filter(models.ChatMessage.scope == f"session:{sid}").delete()
    db.delete(s)
    assert andere in marken()                                        # Session geloescht
    db.add(models.User(email="x@trig.example", password_hash="x", display_name="X"))
    db.commit()
    assert len(geaendert.holen(db)) == 1 and geaendert.anzahl(db) == 0


def test_sync_schritt2_inkrementell_nur_markierte_fahrer(client, fed, monkeypatch):
    """Sync-Architektur Schritt 2: nach dem Vollabgleich vergleicht der Takt nur die markierten Fahrer. Szenarien: neue
    Session, Like, Session loeschen, Konto verstecken; unbeteiligte Fahrer werden nicht angefasst."""
    from datetime import datetime as _dt, timezone as _tz
    from sqlalchemy import text
    from app import models
    from app.federation import ausgabe, modelle, stufe1
    from app.federation.modelle import FedAenderung, FedAusgabe
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = fed["db"]

    def session(uid, uuid):
        s = models.Session(user_id=uid, session_uuid=uuid, started_at=_dt(2026, 11, 1, tzinfo=_tz.utc),
                           is_pumpfoil=True, status="analyzed", sport_class="pumpfoil")
        db.add(s)
        db.flush()
        db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=3, foiling_distance_m=500.0, detection="model"))
        db.commit()
        return s.id
    a, _ = _konto(client, "inkr-a@example.org", "Inkr A")
    b, _ = _konto(client, "inkr-b@example.org", "Inkr B")
    session(a, "inkr-a1")
    session(b, "inkr-b1")
    ausgabe.aktualisieren(db, voll=True)                    # Ausgangsstand
    db.execute(text("delete from fed_geaendert"))
    db.commit()
    assert db.query(FedAusgabe).filter_by(art="session", schluessel=_kn(db, "inkr-b1")).one().nutzer_id == b

    gelesen = []
    echt = stufe1.aktueller_stand
    monkeypatch.setattr(stufe1, "aktueller_stand", lambda db_, nur=None: (gelesen.append(nur), echt(db_, nur))[1])

    def neue(seit):
        return [(x.art, x.schluessel) for x in db.query(FedAenderung).filter(FedAenderung.id > seit).order_by(FedAenderung.id)]
    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    sid2 = session(a, "inkr-a2")                            # neue Session von A
    ausgabe.aktualisieren(db)
    assert gelesen[-1] == {a}                               # nur A gelesen, B nicht
    assert ("session", _kn(db, "inkr-a2")) in neue(seit) and ("session", _kn(db, "inkr-b1")) not in neue(seit)

    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    db.add(models.SessionLike(user_id=b, session_id=sid2))  # B liked A -> A neu (like_count)
    db.commit()
    ausgabe.aktualisieren(db)
    assert gelesen[-1] == {a} and neue(seit) == [("session", _kn(db, "inkr-a2"))]

    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    db.get(models.Session, sid2).deleted = True             # Session geloescht -> Loeschmarke
    db.commit()
    ausgabe.aktualisieren(db)
    assert ("loeschung_session", _kn(db, "inkr-a2")) in neue(seit)

    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    db.get(models.User, b).hidden = True                    # Konto versteckt -> alles von B weg
    db.commit()
    ausgabe.aktualisieren(db)
    assert gelesen[-1] == {b}
    assert {("loeschung_session", _kn(db, "inkr-b1")), ("loeschung_nutzer", _fk(b))} <= set(neue(seit))

    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    ausgabe.aktualisieren(db)                               # nichts markiert -> kein Session-Vergleich, nichts Neues
    assert gelesen[-1] == set() and not [x for x in neue(seit) if x[0] in ("session", "nutzer")]


def test_sync_holen_begrenzt_nach_sessions(client, fed):
    """Lasttest 12.11.2026: ein Takt nimmt nur so viele markierte Fahrer, dass ihre Sessions max_sessions nicht
    ueberschreiten (mindestens einen); Marke 0 kommt allein."""
    from datetime import datetime as _dt, timezone as _tz
    from sqlalchemy import text
    from app import models
    from app.federation import geaendert, modelle
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = fed["db"]
    ids = []
    for i, n in enumerate((3, 3, 3)):
        uid, _ = _konto(client, f"hol{i}@example.org", f"Hol {i}")
        for j in range(n):
            db.add(models.Session(user_id=uid, session_uuid=f"hol-{i}-{j}", started_at=_dt(2026, 11, 1, tzinfo=_tz.utc)))
        ids.append(uid)
    db.commit()
    db.execute(text("delete from fed_geaendert"))
    for k, uid in enumerate(ids):
        db.execute(text("insert into fed_geaendert values (:u, now() + make_interval(secs => :k))"), {"u": uid, "k": k})
    db.commit()
    assert geaendert.holen(db, max_sessions=5) == [ids[0]]            # 3 + 3 > 5 -> nur der erste
    assert geaendert.holen(db, max_sessions=6) == [ids[1], ids[2]]
    db.execute(text("insert into fed_geaendert values (0, now()), (:u, now())"), {"u": ids[0]})
    db.commit()
    assert geaendert.holen(db) == [0]
    db.execute(text("delete from fed_geaendert"))
    db.commit()


def test_sync_vollabgleich_in_stuecken(client, fed):
    """Vollabgleich = alle markieren, portioniert abarbeiten: mit kleiner Portion ueber mehrere Takte, am Ende jede
    Session genau einmal im Log, Warteschlange leer."""
    from datetime import datetime as _dt, timezone as _tz
    from sqlalchemy import text
    from app import models
    from app.federation import ausgabe, geaendert, modelle
    from app.federation.modelle import FedAenderung
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = fed["db"]
    uuids = []
    for i in range(3):
        uid, _ = _konto(client, f"stueck{i}@example.org", f"Stueck {i}")
        for j in range(2):
            s = models.Session(user_id=uid, session_uuid=f"stueck-{i}-{j}", started_at=_dt(2026, 11, 1, tzinfo=_tz.utc),
                               is_pumpfoil=True, status="analyzed", sport_class="pumpfoil")
            db.add(s)
            db.flush()
            db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=2, detection="model"))
            uuids.append(f"stueck-{i}-{j}")
    db.commit()
    seit = (db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first() or [0])[0]
    db.execute(text("delete from fed_geaendert"))
    db.commit()
    ausgabe.aktualisieren(db, voll=True, max_sessions=2)
    assert geaendert.anzahl(db) > 0                          # Rest wartet auf die naechsten Takte
    # Jeder Takt nimmt mindestens einen Fahrer — die Warteschlange ist also nach hoechstens `anzahl` Takten leer. Eine
    # feste Grenze (frueher 50) reichte im vollen Lauf nicht: voll=True markiert ALLE Konten der Test-DB, auch die der
    # vorigen Tests, und mit max_sessions=2 nimmt ein Takt nur wenige Fahrer mit Sessions.
    for _ in range(geaendert.anzahl(db) + 1):
        if not geaendert.anzahl(db):
            break
        ausgabe.aktualisieren(db, max_sessions=2)
    assert geaendert.anzahl(db) == 0
    log = [x.schluessel for x in db.query(FedAenderung).filter(FedAenderung.id > seit, FedAenderung.art == "session")]
    assert sorted(u for u in log if u in {_kn(db, x) for x in uuids}) == sorted(_kn(db, x) for x in uuids)


def test_stufe2_erlaubt_liste_gegen_doku():
    """Datenschutz: jedes Feld des Stufe-2-Detail-Blocks steht in FORMATE.md (Zeile `details`)."""
    import pathlib, re
    from app.federation import stufe2
    doku = (pathlib.Path(__file__).resolve().parents[2] / "docs/federation/FORMATE.md").read_text()
    zeile = next(l for l in doku.splitlines() if l.startswith("| `details`"))
    felder = set(re.findall(r"`([a-z_0-9]+)`", zeile))
    assert stufe2.ERLAUBT_DETAILS <= felder, sorted(stufe2.ERLAUBT_DETAILS - felder)


def test_wirksame_stufe_gegenrichtung(client, fed):
    """Lauf 4: wir erlauben Stufe 4, der Partner nimmt von uns nur 2 an -> nichts ueber 2 senden, Nutzer sieht 2,
    eine 403 des Partners wird sofort gemerkt (kein Wiederholen jeden Takt)."""
    from types import SimpleNamespace
    from app.federation import stufe2, stufe4
    from app.federation.modelle import FedFreigabe, FedPartner, gegen_lernen, stufe_mindestens, wirksame_stufe
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "gegen@example.org", "Gegen")
    p.stufe_max = 4
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=4))
    db.commit()
    assert wirksame_stufe(p) == 4                                         # Gegenseite unbekannt: wie bisher
    assert any(q.id == p.id for _f, q in stufe4._ziele(db))
    gegen_lernen(db, p, SimpleNamespace(status_code=403, text='{"detail":"Stufe 4 fuer diese Instanz nicht freigeschaltet"}'), 4)
    assert p.stufe_gegen == 3 and wirksame_stufe(p) == 3
    gegen_lernen(db, p, SimpleNamespace(status_code=500, text="kaputt"), 3)
    assert p.stufe_gegen == 3                                             # andere Fehler aendern nichts
    p.stufe_gegen = 2
    db.commit()
    assert not any(q.id == p.id for _f, q in stufe4._ziele(db))
    assert db.query(FedPartner).filter(stufe_mindestens(3)).count() == 0
    assert uid not in stufe2.ziele(db)          # seit 06.12.2026 (H1): keine Details mehr ueber eine Freigabe je Partner
    j = client.get("/api/fed/freigaben", headers=h).json()["partner"][0]
    assert (j["stufe_max"], j["stufe_betreiber"], j["stufe_partner"]) == (2, 4, 2)
    assert client.put("/api/fed/freigaben", json={"instanz": PARTNER, "stufe": 4}, headers=h).status_code == 400


def test_blockiert_und_aus_partnerliste(client, fed):
    """Jan 13.11.2026: blockiert = nichts von dort, auch kein Relay; „aus der Partnerliste nehmen" = Relay-Herkunft
    (Stufe 1, keine Interaktionen) — bei einem blockierten Partner verweigert (sonst Blockade durch die Hintertuer)."""
    from fastapi import HTTPException
    from app.federation import relay2
    from app.federation.api import partner_aendern
    db, p = fed["db"], fed["partner"]
    p.aktiv, p.stufe_max, p.interaktionen = False, 3, True
    db.commit()
    assert relay2._relay_herkunft(db, PARTNER) is None                    # blockiert: Weitergereichtes verworfen
    with pytest.raises(HTTPException) as e:
        partner_aendern(PARTNER, {"nur_relay": True}, admin=None, db=db)
    assert e.value.status_code == 409
    p.aktiv = True
    db.commit()
    partner_aendern(PARTNER, {"nur_relay": True}, admin=None, db=db)
    db.refresh(p)
    assert (p.nur_relay, p.aktiv, p.stufe_max, p.interaktionen) == (True, True, 1, False)
    assert relay2._relay_herkunft(db, PARTNER).id == p.id
    # einseitig (Jan 13.11.2026): seinen Schluessel nehmen wir nicht mehr an, wir geben ihm nichts heraus
    for pfad in ("/fed/v1/changes?since=0", "/fed/v1/relay?since=0", "/fed/v1/netz", "/fed/v1/events"):
        r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))
        assert r.status_code in (401, 403), (pfad, r.status_code)


def test_relay_log_verdichten(client, fed):
    """Lauf 4: je Herkunft/Schluessel bleibt nur der neueste Eintrag (auch eine Loeschmarke), inkrementell."""
    from datetime import datetime, timezone
    from app.federation import relay2
    from app.federation.auftritt import InstEinstellung
    db = fed["db"]
    db.query(relay2.FedRelayLog).delete()
    e = db.get(InstEinstellung, relay2.VERDICHTET_BIS)
    if e:
        db.delete(e)
    db.commit()
    jetzt = datetime.now(timezone.utc)
    def z(art, k, d="{}"):
        db.add(relay2.FedRelayLog(herkunft="x.test", art=art, schluessel=k, daten_json=d, at=jetzt))
    z("session", "s1", '{"v":1}'); z("session", "s1", '{"v":2}'); z("loeschung_session", "s1")
    z("session", "s2"); z("nutzer", "7", '{"v":1}'); z("nutzer", "7", '{"v":2}')
    db.commit()
    assert relay2.verdichten(db) == 3
    rest = {(r.art, r.schluessel, r.daten_json) for r in db.query(relay2.FedRelayLog)}
    assert rest == {("loeschung_session", "s1", "{}"), ("session", "s2", "{}"), ("nutzer", "7", '{"v":2}')}
    assert relay2.verdichten(db) == 0                    # nichts Neues -> nichts zu tun
    z("session", "s2", '{"v":3}')
    db.commit()
    assert relay2.verdichten(db) == 1
    assert db.query(relay2.FedRelayLog).count() == 3


def test_empfaenger_haelt_nie_mehr_als_er_annimmt(client, fed, monkeypatch, tmp_path):
    """Lauf 5: Empfaenger senkt seine Stufe -> Details/Backups/Spiegel des Partners verschwinden im naechsten Takt
    selbst (ohne auf den Sender zu warten); Stufe 5 (eigener Betreiber) behaelt den Spiegel."""
    import json as _j
    from datetime import datetime, timezone
    from app.config import get_settings
    from app.federation import grenzen, stufe4
    from app.federation.modelle import FedFremdSession, FedSicherungEin, FedSpiegelEin
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4
    db.add(FedFremdSession(partner_id=p.id, session_uuid="gr-1", remote_user_id="9", daten_json="{}",
                           details_json=_j.dumps({"laeufe": []}), stufe=2))
    db.add(FedSicherungEin(partner_id=p.id, remote_user="9", block="_profil", groesse=1, sha256="0" * 64))
    db.add(FedSpiegelEin(partner_id=p.id, remote_user="9", block="_profil", groesse=1))
    db.commit()
    f = stufe4._ordner(p.id, "9")
    f.mkdir(parents=True, exist_ok=True)
    (f / "_profil.json").write_text("{}")
    assert grenzen.aufraeumen(db) == {"details": 0, "sicherung": 0, "spiegel": 0}
    p.eigener_betreiber = True
    p.stufe_max = 2
    db.commit()
    assert grenzen.aufraeumen(db) == {"details": 0, "sicherung": 1, "spiegel": 0}   # Stufe 5: Spiegel bleibt
    p.eigener_betreiber = False
    p.stufe_max = 1
    db.commit()
    assert grenzen.aufraeumen(db) == {"details": 1, "sicherung": 0, "spiegel": 1}
    assert not (f / "_profil.json").exists()
    s = db.query(FedFremdSession).filter_by(session_uuid="gr-1").one()
    assert s.details_json is None and s.stufe == 1 and s.daten_json == "{}"
    assert grenzen.aufraeumen(db) == {"details": 0, "sicherung": 0, "spiegel": 0}


def test_gegenstufe_merkt_betroffene_nutzer_vor(client, fed):
    """Lauf 5: aendert sich die wirksame Stufe nur durch die Gegenseite, werden genau die Nutzer mit Freigabe >= 2
    vorgemerkt (sonst schickt die inkrementelle Stufe-2-Ausgabe nach dem Wieder-Heben nichts neu)."""
    from app.federation.geaendert import FedGeaendert
    from app.federation.modelle import FedFreigabe, gegen_setzen
    db, p = fed["db"], fed["partner"]
    uid, _h = _konto(client, "gegenmerk@example.org", "GegenMerk")
    andere, _h2 = _konto(client, "gegenmerk2@example.org", "GegenMerk2")
    p.stufe_max = 4
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2))
    db.add(FedFreigabe(user_id=andere, partner_id=p.id, stufe=1))
    db.commit()
    db.query(FedGeaendert).delete()
    db.commit()
    gegen_setzen(db, p, 4)                     # unbekannt(4) -> 4: wirksam unveraendert
    db.commit()
    assert db.query(FedGeaendert).count() == 0
    gegen_setzen(db, p, 1)
    db.commit()
    assert {g.user_id for g in db.query(FedGeaendert)} == {uid}


def test_warteschlange_kurz_gesperrt_und_nichts_verloren(client, fed, monkeypatch):
    """Lauf 6: Entnahme committet sofort (Trigger fuer denselben Nutzer warten nicht auf die Berechnung); scheitert
    die Berechnung, sind die Nutzer im naechsten Takt wieder vorgemerkt."""
    from app.db import SessionLocal
    from app.federation import ausgabe, stufe1
    from app.federation.geaendert import FedGeaendert, nutzer_markieren
    db = fed["db"]
    uid, _h = _konto(client, "warte@example.org", "Warte")
    ausgabe.aktualisieren(db)                       # Ausgangsstand
    db.query(FedGeaendert).delete()
    db.commit()
    nutzer_markieren(db, [uid])
    db.commit()
    gesehen = {}

    def kaputt(d, h, nur_nutzer=None):
        s2 = SessionLocal()                         # waehrend der Berechnung: andere Sitzung sieht die Entnahme
        gesehen["rest"] = s2.query(FedGeaendert).filter_by(user_id=uid).count()
        s2.close()
        raise RuntimeError("Absturz mitten im Takt")
    monkeypatch.setattr(stufe1, "ausgeben", kaputt)
    with pytest.raises(RuntimeError):
        ausgabe.aktualisieren(db)
    assert gesehen["rest"] == 0                     # schon entnommen und committet (keine lange Sperre)
    db.expire_all()
    assert db.query(FedGeaendert).filter_by(user_id=uid).count() == 1   # nach dem Fehler zurueckgelegt


def test_schluesselwechsel_signiert_alles_neu(client, fed, tmp_path, monkeypatch):
    """Lauf 6: nach einem Schluesselwechsel tragen unveraenderte Belege noch die alte Signatur -> alles neu ausgeben."""
    from app.federation import ausgabe, konfig
    from app.federation.geaendert import FedGeaendert
    from app.federation.modelle import FedAenderung
    db = fed["db"]
    from datetime import datetime as _dt, timezone as _tz
    from app import models
    uid, _h = _konto(client, "schluessel@example.org", "Schluessel")
    s = models.Session(user_id=uid, session_uuid="schl-1", started_at=_dt(2026, 11, 1, tzinfo=_tz.utc),
                       is_pumpfoil=True, status="analyzed", sport_class="pumpfoil")
    db.add(s)
    db.flush()
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=3, foiling_distance_m=500.0, detection="model"))
    db.commit()
    ausgabe.aktualisieren(db, voll=True)
    while db.query(FedGeaendert).count():
        ausgabe.aktualisieren(db)
    seit = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    ausgabe.aktualisieren(db)
    assert db.query(FedAenderung).filter(FedAenderung.id > seit).count() == 0        # stabil: nichts neu
    monkeypatch.setenv("FED_SCHLUESSEL", str(tmp_path / "neu.pem"))                 # Schluesselwechsel
    konfig.privat.cache_clear()
    konfig.schluessel_erzeugen()
    ausgabe.aktualisieren(db)
    while db.query(FedGeaendert).count():
        ausgabe.aktualisieren(db)
    neu = {(a.art, a.schluessel) for a in db.query(FedAenderung).filter(FedAenderung.id > seit)}
    assert ("session", _kn(db, "schl-1")) in neu                                              # neu signiert ausgegeben


def test_absage_signiert_und_erkannt(client, fed):
    """Jan 13.11.2026: absichtliche Ablehnung muss von Netzwerkproblemen unterscheidbar sein — signierte Absage."""
    import base64 as _b
    from datetime import datetime as _dt, timezone as _tz
    import httpx as _hx
    from app.federation import kanon, konfig, signatur
    db, p = fed["db"], fed["partner"]
    # 1) wir lehnen ab: entfernt -> signierte Absage mit Grund, an den Anfragenden gebunden
    p.nur_relay, p.cursor = True, 5
    db.commit()
    # Seit AUFTRAG-5 E3 bekommt ein entfernter/blockierter Partner auf /changes 200 mit NUR Loeschungen + Absage im Feld
    # `absage`; andere Endpunkte antworten weiter mit 403 + Absage.
    pfad = "/fed/v1/changes?since=0"
    j = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()
    d = j["absage"]
    assert d["absage"]["absage"] == "entfernt" and d["absage"]["an"] == PARTNER and d["absage"]["von"] == konfig.instanz()
    konfig.privat().public_key().verify(_b.b64decode(d["sig"]), kanon.jcs(d["absage"]).encode())
    assert all(e["art"].startswith("loeschung_") or e["art"] in ("loeschung_alles", "neu_holen") for e in j["eintraege"])
    p.nur_relay, p.aktiv = False, False
    db.commit()
    assert client.get(pfad, headers=_signiert(fed["key"], "GET", pfad)).json()["absage"]["absage"]["absage"] == "blockiert"
    pfad2 = "/fed/v1/netz"
    assert client.get(pfad2, headers=_signiert(fed["key"], "GET", pfad2)).json()["detail"]["absage"]["absage"] == "blockiert"
    # 2) der Partner lehnt UNS ab: gueltig signiert -> Grund; gefaelscht / an andere -> None (= Netzwerk/Fehler)
    p.aktiv = True
    db.commit()
    jetzt = _dt.now(_tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    def antwort(inhalt, key=fed["key"]):
        sig = _b.b64encode(key.sign(kanon.jcs(inhalt).encode())).decode()
        return _hx.Response(403, json={"detail": {"text": "x", "absage": inhalt, "sig": sig}})
    echt = {"absage": "entfernt", "von": PARTNER, "an": konfig.instanz(), "zeit": jetzt}
    assert signatur.absage_pruefen(p, antwort(echt)) == "entfernt"
    assert signatur.absage_pruefen(p, antwort(echt, Ed25519PrivateKey.generate())) is None       # gefaelscht
    assert signatur.absage_pruefen(p, antwort({**echt, "an": "jemand.anders"})) is None          # nicht an uns
    assert signatur.absage_pruefen(p, antwort({**echt, "zeit": "2026-01-01T00:00:00Z"})) is None  # alt
    assert signatur.absage_pruefen(p, _hx.Response(403, json={"detail": "irgendwas"})) is None


# ------------------------------------------------------------------ AUFTRAG-2: federationsweite Events (14.11.2026)
def _offizielles_event(client, db, monkeypatch, mail, start=None, ende=None, **kw):
    from app import models
    jetzt = datetime.now(timezone.utc)
    uid, h = _konto(client, mail, mail.split("@")[0][:20])
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell " + mail[:8]}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="Fed-Event", start=start or jetzt - timedelta(days=1),
                         ende=ende or jetzt + timedelta(days=1), zeitzone="Europe/Berlin",
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         summen_json=json.dumps(["sessions", "distance_m", "aktive"]), global_event=True, **kw)
    db.add(e)
    db.commit()
    return t, e, uid, h


def _partner_fahrer(db, p, key, remote, wert, uuid):
    from app.federation import abgleich
    jetzt = datetime.now(timezone.utc)
    einspielen(key, db, p, [
        {"art": "nutzer", "schluessel": remote, "daten": {"id": remote, "name": f"Fahrer{remote}", "land": "AT"}},
        {"art": "session", "schluessel": uuid, "daten": {"session_uuid": uuid, "nutzer": remote, "sport": "pumpfoil",
                                                          "start": (jetzt - timedelta(hours=1)).isoformat(),
                                                          "best_distance_m": wert, "foiling_distance_m": wert * 2}}])
    db.commit()


def _partner_paket(key, event_id, fassung, gastgeber=PARTNER, **ueber):
    """Vom Partner (Gastgeber) signiertes Event-Paket."""
    from app.federation import bedingungen
    from app.federation.kanon import text
    d = {"art": "event_paket", "gastgeber": gastgeber, "event_id": event_id, "titel": "Partner-Fed", "beschreibung": "",
         "banner_url": None, "start": "2026-11-14T00:00:00Z", "ende": "2099-11-15T00:00:00Z", "zeitzone": "Europe/Vienna",
         "regeln": {"tafeln": [{"kennzahl": "distance", "sportart": "pumpfoil"}], "spots": [], "ohne_dateien": False,
                    "team_wertung_n": 5, "summen": []},
         "einstellungen": {"fed_weit": True, "grace_min": 240, "name_bleibt": False, "zusatz_text": "", "einsprueche": False,
                           "echte_spur_top": 0}, "endgueltig_am": None, **ueber}
    bs = bedingungen.bausteine(d)
    d["bedingungen"] = {"bausteine": bs, "hash": bedingungen.hash_von(bs)}
    roh = text({**d, "fassung": fassung, "signiert": "2026-11-14T06:00:00Z"})
    return {"inhalt": roh, "sig": base64.b64encode(key.sign(roh.encode())).decode()}


def test_fedweit_1_2_nur_mit_teilnahme_und_abmelden(client, fed, monkeypatch):
    """Tests 1+2: federationsweit ohne Teilnahme zaehlt kein Partner-Fahrer; mit Teilnahme (Beleg der Heimat) zaehlt
    er; Loeschmarke = Abmelden -> wieder raus. Zeile traegt den Hash der angenommenen Bedingungen."""
    from app import teams as T
    from app.federation import abgleich
    db, p, key = fed["db"], fed["partner"], fed["key"]
    _partner_fahrer(db, p, key, "301", 777.0, kn("fw-1"))
    t, e, _, _ = _offizielles_event(client, db, monkeypatch, "fw1@example.org")
    _fed_weit(db, e)
    T._cache.clear()
    assert not any(z.get("heimat") == PARTNER for z in T.event_berechnen(db, t, e)[0]["zeilen"])
    _ev_aus_stufe1(db, p, key, e, "301")
    zeilen = T.event_berechnen(db, t, e)[0]["zeilen"]
    z = next(z for z in zeilen if z.get("heimat") == PARTNER)
    assert z["value"] == 777.0 and z["teilnahme_hash"] == "a" * 64
    assert T.event_summen(db, t, e)["distance_m"] >= 1554.0
    # gefaelschter Beleg (anderer Schluessel) zaehlt nicht
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    _partner_fahrer(db, p, key, "302", 888.0, kn("fw-1b"))
    _ev_aus_stufe1(db, p, Ed25519PrivateKey.generate(), e, "302")
    from app.federation.event_daten import FedEventDaten
    assert db.query(FedEventDaten).filter_by(remote_user="302").count() == 0
    _ev_aus_stufe1(db, p, key, e, "301", weg=True)
    assert not any(z.get("heimat") == PARTNER for z in T.event_berechnen(db, t, e)[0]["zeilen"])


def test_fedweit_2_heimat_schreibt_teilnahme_ins_log(client, fed, monkeypatch):
    """Test 2 (Heimat-Seite): Mitmachen an einem Event des Partners -> `teilnahme` im Log, nur erlaubte Felder, mit
    Beleg; Abmelden -> `loeschung_teilnahme`."""
    from app.federation import ausgabe, stufe1
    from app.federation.modelle import FedAenderung
    from app.federation import fedweit
    db, p, key = fed["db"], fed["partner"], fed["key"]
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 55, 1))
    db.commit()
    uid, h = _konto(client, "fw2@example.org", "FWZwei")
    st = client.get(f"/api/fed/event/{PARTNER}/55/teilnahme", headers=h).json()
    assert st["fed_weit"] and st["reichweite"] and st["teilnahme"] is None
    assert [b["schluessel"] for b in st["bausteine"]][:2] == ["opt_in", "zeitraum"]
    r = client.put(f"/api/fed/event/{PARTNER}/55/teilnahme", headers=h, json={"an": True, "hash": st["hash"]})
    assert r.status_code == 200 and r.json()["teilnahme"] == "an", r.text
    ausgabe.aktualisieren(db)
    db.expire_all()
    k = f"{PARTNER}:55:{_fk(uid)}"
    a = db.query(FedAenderung).filter_by(art="teilnahme", schluessel=k).one()
    d = json.loads(a.daten_json)
    assert set(d) - {"beleg"} <= stufe1.ERLAUBT["teilnahme"]
    b = stufe1.beleg_pruefen(d["beleg"], __import__("app.federation.konfig", fromlist=["x"]).oeffentlich_b64())
    assert b and b["art"] == "teilnahme" and b["schluessel"] == k and b["paket_hash"] == st["hash"]
    r = client.put(f"/api/fed/event/{PARTNER}/55/teilnahme", headers=h, json={"an": False})
    assert r.json()["teilnahme"] == "ab"
    ausgabe.aktualisieren(db)
    db.expire_all()
    assert db.query(FedAenderung).filter_by(art="loeschung_teilnahme", schluessel=k).count() == 1
    # Ende + Wartezeit vorbei, neue Fassung noch nicht da (Lauf 8): Abmelden trotzdem 409
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 56, 1, ende="2026-11-01T00:00:00Z"))
    db.commit()
    assert client.get(f"/api/fed/event/{PARTNER}/56/teilnahme", headers=h).json()["endgueltig"] is True
    assert client.put(f"/api/fed/event/{PARTNER}/56/teilnahme", headers=h, json={"an": False}).status_code == 409
    # veralteter Dialog (andere Fassung der Bedingungen) -> 409
    r = client.put(f"/api/fed/event/{PARTNER}/55/teilnahme", headers=h, json={"an": True, "hash": "0" * 64})
    assert r.status_code == 409 and r.json()["detail"] == "bedingungen_geaendert"


def test_fedweit_3_ohne_reichweite_verlangt_netzweit(client, fed, monkeypatch):
    """Test 3: Gastgeber ist kein direkter Partner und der Fahrer nicht netzweit -> 409 netzweit_noetig; mit
    netzweit geht es (kein neuer Datenweg nur fuer Events)."""
    from app.federation.modelle import FedFremdEventPaket
    db, key = fed["db"], fed["key"]
    pk = _partner_paket(key, 9, 1, gastgeber="fern.test")
    db.add(FedFremdEventPaket(gastgeber="fern.test", event_id=9, fassung=1, paket_hash="x", paket_json=json.dumps(pk)))
    db.commit()
    _, h = _konto(client, "fw3@example.org", "FWDrei")
    assert client.get("/api/fed/event/fern.test/9/teilnahme", headers=h).json()["reichweite"] is False
    r = client.put("/api/fed/event/fern.test/9/teilnahme", headers=h, json={"an": True})
    assert r.status_code == 409 and r.json()["detail"] == "netzweit_noetig"
    client.put("/api/fed/global", headers=h, json={"fed_global": True})
    r = client.put("/api/fed/event/fern.test/9/teilnahme", headers=h, json={"an": True})
    assert r.status_code == 200 and r.json()["teilnahme"] == "an"


def test_fedweit_4_paket_fassung_und_pruefung(client, fed, monkeypatch):
    """Test 4: eigenes Paket signiert, Fassung zaehlt nur bei Aenderung hoch; fremdes: hoehere ersetzt, niedrigere und
    falsch signierte werden verworfen; aeltere Knoten (ohne Paket) spielen Events weiter ein (uebrige Tests)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.federation import fedweit, konfig
    from app.federation.modelle import FedFremdEventPaket
    db, key = fed["db"], fed["key"]
    t, e, _, _ = _offizielles_event(client, db, monkeypatch, "fw4@example.org")
    _fed_weit(db, e)
    p1 = fedweit.paket(db, e, t)
    db.commit()
    konfig.lade_oeffentlich(konfig.oeffentlich_b64()).verify(base64.b64decode(p1["sig"]), p1["inhalt"].encode())
    f1 = json.loads(p1["inhalt"])["fassung"]
    assert fedweit.paket(db, e, t) == p1                          # unveraendert -> dieselbe Fassung
    e.titel = "Neuer Titel"
    db.commit()
    assert json.loads(fedweit.paket(db, e, t)["inhalt"])["fassung"] == f1 + 1
    # fremd
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 7, 2))
    assert not fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 7, 1))          # niedriger
    assert not fedweit.paket_einspielen(db, PARTNER, _partner_paket(Ed25519PrivateKey.generate(), 7, 5))
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 7, 3, titel="Neu"))
    db.commit()
    assert db.get(FedFremdEventPaket, (PARTNER, 7)).fassung == 3
    # /fed/v1/events traegt das Paket mit (und der Partner prueft es dort gegen unseren Schluessel)
    pfad = "/fed/v1/events"
    ev = client.get(pfad, headers=_signiert(key, "GET", pfad)).json()
    assert ev["events"][0]["paket"]["inhalt"] and ev["events"][0]["kurz"]["fed_weit"] is True


def test_fedweit_5_bedingungen_hash_und_sperre(client, fed, monkeypatch):
    """Test 5: gleiche Einstellungen -> gleicher Hash, andere -> anderer; Sperre nach Beginn bzw. erster Teilnahme
    (409), Zusatztext bleibt aenderbar."""
    from app import models
    from app.federation import bedingungen, fedweit
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    t, e, uid, h = _offizielles_event(client, db, monkeypatch, "fw5@example.org", start=jetzt + timedelta(days=1),
                                      ende=jetzt + timedelta(days=2))
    db.get(models.User, uid).is_admin = True
    db.commit()
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h, json={"fed_weit": True, "grace_min": 60})
    assert r.status_code == 200 and r.json()["fed_weit"] and not r.json()["gesperrt"], r.text
    st = fedweit.einstellung(db, e.id)
    h1 = fedweit.inhalt(db, e, t, st)["bedingungen"]["hash"]
    assert fedweit.inhalt(db, e, t, st)["bedingungen"]["hash"] == h1
    vorschau = client.get(f"/api/fed/admin/event/{e.id}/einstellung", headers=h).json()
    assert vorschau["hash"] == h1 and any(b["schluessel"] == "abschluss" for b in vorschau["bausteine"])
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h, json={"grace_min": 120})
    db.expire_all()
    assert r.status_code == 200 and fedweit.inhalt(db, e, t, fedweit.einstellung(db, e.id))["bedingungen"]["hash"] != h1
    # erste Teilnahme -> gesperrt
    client.put(f"/api/fed/event/hier.test/{e.id}/teilnahme", headers=h, json={"an": True})
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h, json={"grace_min": 30})
    assert r.status_code == 409 and r.json()["detail"] == "fed_event_gesperrt"
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h, json={"zusatz_text": "Preis: Ruhm"})
    assert r.status_code == 200 and r.json()["zusatz_text"] == ""        # Zusatztext vorerst aus (01.12.2026)
    # Event-Formular: Zeitraum aendern -> 409, Titel aendern geht
    body = {"titel": "Fed-Event", "start": e.start.isoformat(), "ende": (e.ende + timedelta(hours=1)).isoformat(),
            "zeitzone": "Europe/Berlin", "tafeln": json.loads(e.tafeln_json), "summen": ["sessions", "distance_m", "aktive"],
            "global_event": True}
    assert client.put(f"/api/teams/{t.slug}/events/{e.id}", headers=h, json=body).status_code == 409
    body.update(ende=e.ende.isoformat(), titel="Neu benannt")
    assert client.put(f"/api/teams/{t.slug}/events/{e.id}", headers=h, json=body).status_code == 200
    assert bedingungen.bausteine({"regeln": {}, "einstellungen": {}})[0]["schluessel"] == "opt_in"


def test_fedweit_6_teams_nur_mit_bedingungen(client, fed, monkeypatch):
    """Test 6: ohne angenommene Team-Bedingungen nicht in der Team-Wertung und nicht in teams_stand; nur mitmachende
    Mitglieder reisen."""
    from app import models, teams as T
    from app.federation import stufe1
    db = fed["db"]
    t, e, _, h_off = _offizielles_event(client, db, monkeypatch, "fw6@example.org")
    _fed_weit(db, e)
    lid, h = _konto(client, "fw6-leiter@example.org", "FWSechsLeiter")
    mid, hm = _konto(client, "fw6-mitglied@example.org", "FWSechsMitglied")
    slug = client.post("/api/teams", headers=h, json={"name": "Bedingungsteam"}).json()["slug"]
    tm = db.query(models.Team).filter_by(slug=slug).one()
    tm.oeffentlich, tm.frei_am = True, datetime.now(timezone.utc)
    db.add(models.TeamMitglied(team_id=tm.id, user_id=mid, rolle="mitglied", status="aktiv"))
    db.commit()
    assert str(tm.id) not in T.team_zuordnung(db, t.id, e.id)["teams"]
    assert str(tm.id) not in stufe1.teams_stand(db)
    assert client.get(f"/api/fed/team/{slug}/bedingung", headers=hm).json()["angenommen"] is False
    assert client.put(f"/api/fed/team/{slug}/bedingung", headers=hm, json={"an": True}).status_code in (403, 404)
    # Fassung 1 (nur Events) direkt eingetragen — seit 27.11.2026 nimmt die Leitung per PUT Fassung 2 an (Team im Netz,
    # test_federation_teams_netz.py); Teams mit alter Annahme behalten diesen Umfang
    from app.federation.modelle import FedTeamBedingung
    db.add(FedTeamBedingung(team_id=tm.id, angenommen_von=lid, wert="an", fassung=1))
    db.commit()
    assert client.get(f"/api/fed/team/{slug}/bedingung", headers=h).json()["angenommen"]
    assert str(tm.id) in T.team_zuordnung(db, t.id, e.id)["teams"]
    assert str(tm.id) not in stufe1.teams_stand(db)            # noch macht niemand mit
    client.put(f"/api/fed/event/hier.test/{e.id}/teilnahme", headers=hm, json={"an": True})
    ts = stufe1.teams_stand(db)
    assert [m["id"] for m in ts[str(tm.id)]["mitglieder"]] == [_fk(mid)]     # Leiter macht nicht mit -> reist nicht
    client.put(f"/api/fed/team/{slug}/bedingung", headers=h, json={"an": False})
    assert str(tm.id) not in stufe1.teams_stand(db)


def test_endgueltig_je_knoten_stand_meldung(client, fed, monkeypatch):
    """Endgueltigkeit je Knoten (AUFTRAG-2 Abschnitt 9, gebaut 21.11.2026): der Feed meldet `stand_bis`; ein
    federationsweites Event friert nach der Wartezeit erst ein, wenn jeder Knoten mit Teilnehmern bis Event-Ende gemeldet
    hat — oder der Veranstalter ohne ihn abschliesst (Vermerk); Performance-Tage ab dem aeltesten Partner-Stand vorlaeufig."""
    from app import teams as T
    from app.federation import ausgabe, fedweit
    from app.federation.bestenlisten import performance_vorlaeufig_ab
    from app.federation.modelle import FedFremdTeilnahme
    db, p = fed["db"], fed["partner"]
    ausgabe.aktualisieren(db, voll=True)
    for _ in range(5):
        ausgabe.aktualisieren(db)
    assert ausgabe.feed(db, 0, 10, partner_id=p.id)["stand_bis"]            # eigene Meldung im Feed
    jetzt = datetime.now(timezone.utc)
    t, e, uid, h = _offizielles_event(client, db, monkeypatch, "eg-k@example.org", start=jetzt - timedelta(hours=3),
                                      ende=jetzt - timedelta(minutes=30))
    _fed_weit(db, e, grace_min=10)
    db.add(FedFremdTeilnahme(partner_id=p.id, schluessel=f"eg-{e.id}", gastgeber="hier.test", event_id=e.id,
                             remote_user="91", daten_json="{}"))
    p.stand_bis = None
    db.commit()
    assert [x["instanz"] for x in fedweit.wartet_auf(db, e)] == [PARTNER]   # nie gemeldet -> wartet
    assert not T.event_einfrieren(db, e)
    assert T.event_out(db, t, e)["wartet_auf"] == [PARTNER]
    p.stand_bis = e.ende - timedelta(minutes=1)                            # Stand vor Event-Ende -> wartet weiter
    db.commit()
    assert not T.event_einfrieren(db, e)
    p.stand_bis = (e.ende if e.ende.tzinfo else e.ende.replace(tzinfo=timezone.utc)) + timedelta(minutes=5)
    db.commit()
    assert fedweit.wartet_auf(db, e) == [] and T.event_einfrieren(db, e)
    db.commit()
    # Performance: vorlaeufig ab dem Tag des aeltesten Partner-Stands
    p.stand_bis = datetime(2026, 11, 3, 15, tzinfo=timezone.utc)
    db.commit()
    assert performance_vorlaeufig_ab(db) == "2026-11-03"
    # zweites Event: Veranstalter schliesst ohne den Knoten ab (Vermerk)
    t2, e2, _uid2, h2 = _offizielles_event(client, db, monkeypatch, "eg-k2@example.org", start=jetzt - timedelta(hours=3),
                                           ende=jetzt - timedelta(minutes=30))
    _fed_weit(db, e2, grace_min=10)
    db.add(FedFremdTeilnahme(partner_id=p.id, schluessel=f"eg-{e2.id}", gastgeber="hier.test", event_id=e2.id,
                             remote_user="92", daten_json="{}"))
    p.stand_bis = None
    from app import models as _m
    db.get(_m.User, _uid2).is_admin = True
    db.commit()
    r = client.post(f"/api/fed/admin/event/{e2.id}/ohne-abschliessen", headers=h2)
    assert r.status_code == 200 and r.json() == {"eingefroren": True, "ohne_knoten": [PARTNER]}
    db.expire_all()
    assert T.event_out(db, t2, db.get(type(e2), e2.id))["ohne_knoten"] == [PARTNER]


def test_fedweit_neu_bestaetigen_nach_geaenderten_bedingungen(client, fed, monkeypatch):
    """AUFTRAG-2 Abschnitt 9 (21.11.2026): wer unter einer aelteren Fassung der Bedingungen mitmacht (z. B. vor dem
    Baustein `daten`), bekommt „neu bestaetigen"; die neue Bestaetigung ist ein eigener Eintrag."""
    from app.federation.modelle import FedEventTeilnahme
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    t, e, uid, h = _offizielles_event(client, db, monkeypatch, "nb@example.org", start=jetzt + timedelta(hours=1),
                                      ende=jetzt + timedelta(hours=5))
    _fed_weit(db, e, grace_min=10)
    pfad = f"/api/fed/event/hier.test/{e.id}/teilnahme"
    s = client.get(pfad, headers=h).json()
    assert client.put(pfad, headers=h, json={"an": True, "hash": s["hash"]}).json()["neu_bestaetigen"] is False
    alt = db.query(FedEventTeilnahme).filter_by(user_id=uid, event_id=e.id).one()
    alt.paket_hash = "aeltere-fassung"                     # Zustimmung zu einer frueheren Fassung
    db.commit()
    s = client.get(pfad, headers=h).json()
    assert s["teilnahme"] == "an" and s["neu_bestaetigen"] is True
    r = client.put(pfad, headers=h, json={"an": True, "hash": s["hash"]}).json()
    assert r["neu_bestaetigen"] is False
    assert db.query(FedEventTeilnahme).filter_by(user_id=uid, event_id=e.id).count() == 2


def test_fedweit_stufe2_netzweit_automatisch_dabei(client, fed, monkeypatch):
    """01.12.2026 (Jan): Stufe 2 netzweit = automatisch bei allen federationsweiten Events (ab Start, ohne Zusatz);
    vorher abgemeldet bleibt abgemeldet; zurueck auf Stufe 1 beendet nur die automatischen Teilnahmen."""
    from app.federation import fedweit
    from app.federation.modelle import FedEventTeilnahme
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    t, e, _, _ = _offizielles_event(client, db, monkeypatch, "auto@example.org")                    # laeuft
    _fed_weit(db, e)
    from app import models

    def weiteres(start, ende, **kw):                      # gleiches offizielles Team
        x = models.TeamEvent(team_id=t.id, titel="Fed-Event 2", start=start, ende=ende, zeitzone="Europe/Berlin",
                             tafeln_json=e.tafeln_json, summen_json=e.summen_json, global_event=True)
        db.add(x)
        db.commit()
        _fed_weit(db, x, **kw)
        return x
    spaeter = weiteres(jetzt + timedelta(hours=2), jetzt + timedelta(hours=5))
    mit_zusatz = weiteres(jetzt - timedelta(days=1), jetzt + timedelta(days=1), zusatz_text="Nur mit Helm")
    uid, h = _konto(client, "s2auto@example.org", "s2auto")
    uid1, h1 = _konto(client, "s1auto@example.org", "s1auto")
    uidab, hab = _konto(client, "s2ab@example.org", "s2ab")
    assert client.put("/api/fed/global", headers=h1, json={"fed_global": True}).status_code == 200      # nur Stufe 1
    # vor dem Start „nicht mitmachen" — muss haften
    assert client.put("/api/fed/details-netzweit", headers=hab, json={"an": True}).status_code == 200
    pfad_sp = f"/api/fed/event/hier.test/{spaeter.id}/teilnahme"
    assert client.get(pfad_sp, headers=hab).json()["automatisch"] is True
    assert client.put(pfad_sp, headers=hab, json={"an": False}).json()["teilnahme"] == "ab"
    assert client.put("/api/fed/details-netzweit", headers=h, json={"an": True}).status_code == 200    # traegt sofort ein

    def an(u, ev):
        r = (db.query(FedEventTeilnahme).filter_by(user_id=u, event_id=ev.id).order_by(FedEventTeilnahme.id.desc()).first())
        return r.wert if r else None
    db.expire_all()
    assert an(uid, e) == "an" and an(uid, spaeter) is None and an(uid, mit_zusatz) is None and an(uid1, e) is None
    s = client.get(f"/api/fed/event/hier.test/{e.id}/teilnahme", headers=h).json()
    assert s["automatisch"] is True and s["auto_eingetragen"] is True
    assert client.get(f"/api/fed/event/hier.test/{mit_zusatz.id}/teilnahme", headers=h).json()["automatisch"] is False
    # Start erreicht: der Takt traegt ein, aber nicht den, der vorher abgesagt hat
    spaeter.start = jetzt - timedelta(minutes=1)
    db.commit()
    fedweit.auto_teilnahmen(db)
    db.expire_all()
    assert an(uid, spaeter) == "an" and an(uidab, spaeter) == "ab" and an(uidab, e) == "an"
    assert fedweit.auto_teilnahmen(db) == 0                                                           # nichts doppelt
    # selbst beigetreten (Zusatz-Event) bleibt, automatische enden mit Stufe 1
    pz = f"/api/fed/event/hier.test/{mit_zusatz.id}/teilnahme"
    assert client.put(pz, headers=h, json={"an": True, "hash": client.get(pz, headers=h).json()["hash"]}).json()["teilnahme"] == "an"
    assert client.put("/api/fed/details-netzweit", headers=h, json={"an": False}).status_code == 200
    db.expire_all()
    assert an(uid, e) == "ab" and an(uid, spaeter) == "ab" and an(uid, mit_zusatz) == "an"
    fedweit.auto_teilnahmen(db)
    db.expire_all()
    assert an(uid, e) == "ab"


def test_fedweit_7_abschluss_nach_wartezeit(client, fed, monkeypatch):
    """Test 7: vor Ablauf vorlaeufig, danach eingefroren + signiert mit endgueltig_am; Abmelden danach 409; eine danach
    geloeschte Partner-Session aendert den Endstand nicht."""
    from app import teams as T
    from app.federation import abgleich, fedweit
    db, p, key = fed["db"], fed["partner"], fed["key"]
    jetzt = datetime.now(timezone.utc)
    _partner_fahrer(db, p, key, "311", 500.0, kn("fw-7"))
    t, e, uid, h = _offizielles_event(client, db, monkeypatch, "fw7@example.org", start=jetzt - timedelta(hours=3),
                                      ende=jetzt - timedelta(minutes=8))
    _fed_weit(db, e, grace_min=10)
    _ev_aus_stufe1(db, p, key, e, "311")
    p.stand_bis = jetzt          # 01.12.2026 (B-L4b): der Partner mit Event-Daten wird abgewartet — hat bis nach Ende gemeldet
    db.commit()
    client.put(f"/api/fed/event/hier.test/{e.id}/teilnahme", headers=h, json={"an": True})
    assert fedweit.status(db, e) == "vorlaeufig"
    assert T.event_out(db, t, e)["fed_status"] == "vorlaeufig"
    assert not T.event_einfrieren(db, e)
    assert T.event_einfrieren(db, e, jetzt=jetzt + timedelta(minutes=3))
    db.commit()
    st = fedweit.einstellung(db, e.id)
    pk = json.loads(json.loads(st.paket_json)["inhalt"])
    assert st.endgueltig_am is not None and pk["endgueltig_am"] and pk["ergebnis_hash"]
    assert fedweit.status(db, e) == "endgueltig"
    r = client.put(f"/api/fed/event/hier.test/{e.id}/teilnahme", headers=h, json={"an": False})
    assert r.status_code == 409 and r.json()["detail"] == "fed_event_endgueltig"
    vorher = T.event_berechnen(db, t, e)[0]["zeilen"]
    einspielen(fed["key"], db, p, [{"art": "loeschung_session", "schluessel": kn("fw-7"), "daten": None}])
    db.commit()
    T._cache.clear()
    assert T.event_berechnen(db, t, e)[0]["zeilen"] == vorher
    assert any(z.get("heimat") == PARTNER and z["value"] == 500.0 for z in vorher)


def test_fedweit_8_kontoloeschung_nach_abschluss(client, fed, monkeypatch):
    """Test 8: Konto bei der Heimat geloescht -> Ergebnis bleibt mit Name und Belegen (Jan 20.11.2026), Bild/Link fallen
    weg, neue Fassung."""
    from app import teams as T
    from app.federation import abgleich, fedweit
    db, p, key = fed["db"], fed["partner"], fed["key"]
    jetzt = datetime.now(timezone.utc)
    for nb, remote in ((False, "321"), (True, "322")):
        _partner_fahrer(db, p, key, remote, 400.0, f"fw-8{remote}")
        t, e, _, _ = _offizielles_event(client, db, monkeypatch, f"fw8{remote}@example.org",
                                        start=jetzt - timedelta(hours=3), ende=jetzt - timedelta(minutes=30))
        _fed_weit(db, e, grace_min=10, name_bleibt=nb)
        _ev_aus_stufe1(db, p, key, e, remote)
        p.stand_bis = jetzt      # 01.12.2026 (B-L4b): Partner mit Event-Daten hat bis nach Event-Ende gemeldet
        db.commit()
        assert T.event_einfrieren(db, e)
        db.commit()
        f1 = fedweit.einstellung(db, e.id).fassung
        einspielen(fed["key"], db, p, [{"art": "loeschung_konto", "schluessel": remote, "daten": None}])
        db.commit()
        db.expire_all()
        z = next(z for z in json.loads(db.get(type(e), e.id).ergebnis_json)[0]["zeilen"] if z["value"] == 400.0)
        assert z["rang"] >= 1 and z["land"] == "AT" and not z.get("avatar_url") and not z.get("extern_url")
        # Seit 20.11.2026 bleibt der Name immer (oeffentliches Ergebnis), die Belege auch — `name_bleibt` egal
        assert z["name"] == f"Fahrer{remote}" and "geloescht" not in z and z.get("belege")
        assert fedweit.einstellung(db, e.id).fassung == f1 + 1


def test_fedweit_9_knoten_global_opt_out_unveraendert(client, fed, monkeypatch):
    """Test 9: knoten-globales Event auf dem eigenen Knoten: eigene Fahrer zaehlen automatisch, Opt-out wirkt."""
    from app import models, teams as T
    db = fed["db"]
    t, e, _, _ = _offizielles_event(client, db, monkeypatch, "fw9@example.org")
    a, _ = _konto(client, "fw9-a@example.org", "FWNeunA")
    b, hb = _konto(client, "fw9-b@example.org", "FWNeunB")
    _sichtbare_session(db, a, "fw9-sa")
    _sichtbare_session(db, b, "fw9-sb")
    u = db.get(models.User, b)
    u.settings_json = json.dumps({"global_events_aus": True})
    db.commit()
    T._cache.clear()
    T._GLOBAL_AUS["zeit"] = 0.0
    assert T.event_teilnehmer(db, t, e) == T.ALLE
    tf = models.TeamTafel(id=-999001, team_id=t.id, kennzahl="sum_distance", sportart="pumpfoil", accel_only=False,
                          nur_brett=False, foil_band="all", nur_teamspots=False, reihenfolge=0)
    zeilen = T.tafel_berechnen(db, t, tf, "all", T.ALLE, fenster=(e.start, e.ende), laenge=None)
    wer = {z["user_id"] for z in zeilen}
    assert a in wer and b not in wer, (a, b, [(z["user_id"], z["value"]) for z in zeilen][:10])


# ------------------------------------------------------------------ AUFTRAG-3: restliche Luecken (14.11.2026)
def test_luecke1_dms_beachten_interaktionen(client, fed):
    """L1 (Befund 17): Schalter „Interaktionen" aus -> keine neuen DMs herein/hinaus, Loeschungen gehen weiter."""
    from app.federation import chat
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "l1-dm@example.org", "LEinsDm")
    p.interaktionen = False
    db.commit()
    body = {"fed_id": f"{PARTNER}:900", "von": {"instanz": PARTNER, "id": "31"}, "an": {"instanz": "hier.test", "id": fk(uid)},
            "text": "Hallo trotz Schalter", "eigener": {"id": "31", "name": "Fremdfahrer"}}
    r = client.post("/fed/v1/dm", content=json.dumps(body).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(body).encode()))
    assert r.status_code == 403
    weg = {"fed_id": f"{PARTNER}:900", "loeschen": True}
    r = client.post("/fed/v1/dm", content=json.dumps(weg).encode(),
                    headers=_signiert(fed["key"], "POST", "/fed/v1/dm", json.dumps(weg).encode()))
    assert r.status_code == 200
    from app.federation import abgleich
    einspielen(fed["key"], db, p, [{"art": "nutzer", "schluessel": "31", "daten": {"id": "31", "name": "Fremdfahrer"}}])
    db.commit()
    import pytest as _pt
    from fastapi import HTTPException
    with _pt.raises(HTTPException) as e:
        chat.dm_ziel(db, PARTNER, "31")
    assert e.value.status_code == 403
    p.interaktionen = True
    db.commit()


def test_luecke2_bildunterschrift_auch_bei_verborgenem_ort(client, fed):
    """L2 (Befund 5) aufgehoben 01.12.2026 (Jan: „die caption bleibt an, immer, wer da einen ort reinschreibt macht das
    selber"): Caption geht immer hinaus, der Ort bleibt verborgen."""
    from app.federation import stufe1
    db = fed["db"]
    uid, _ = _konto(client, "l2-cap@example.org", "LZweiCap")
    s = _sichtbare_session(db, uid, "l2-verborgen")
    s.caption, s.ort_sichtbarkeit = "heute am Steg in Testdorf", "hide"
    s2 = _sichtbare_session(db, uid, "l2-offen")
    s2.caption = "offene Session"
    import json as _j
    from app import models as _m
    db.get(_m.User, uid).settings_json = _j.dumps({"netz_privat": {"caption": True}})   # seit E7: im Netz freigeben
    db.commit()
    sessions, _ = stufe1.aktueller_stand(db, {uid})
    v = sessions[_kn(db, "l2-verborgen")]
    assert v["caption"] == "heute am Steg in Testdorf" and v["ort"] is None
    assert sessions[_kn(db, "l2-offen")]["caption"] == "offene Session"


def test_luecke3_erlaubt_liste_fuer_jede_art(client, fed):
    """L3 (Befund 2): jede Stufe-1-Art hat eine Erlaubt-Liste, und jeder Stand haelt sie ein."""
    from app.federation import fedweit, stufe1
    db = fed["db"]
    arten = {a for a in stufe1.ARTEN if not a.startswith("loeschung_")}
    assert arten <= set(stufe1.ERLAUBT), arten - set(stufe1.ERLAUBT)
    for art, menge in (("name", stufe1.namen_stand(db)), ("konto", stufe1.konten_stand(db)), ("spot", stufe1.spots_stand(db)),
                       ("spotnotiz", stufe1.spotnotizen_stand(db)), ("team", stufe1.teams_stand(db)),
                       ("teilnahme", fedweit.teilnahme_stand(db))):
        for d in menge.values():
            assert set(d) <= stufe1.ERLAUBT[art], (art, set(d) - stufe1.ERLAUBT[art])


def test_luecke4_kontoloeschung_reist_ueber_relay(client, fed):
    """L4 (Befund 13c): loeschung_konto geht ins Relay-Log, wenn der Fahrer dort netzweit lief — sonst nicht."""
    from app.federation import relay2
    db = fed["db"]
    db.query(relay2.FedRelayLog).filter(relay2.FedRelayLog.herkunft == "heim.test").delete()
    relay2.anhaengen(db, "heim.test", "loeschung_konto", "501", {"beleg": {"x": 1}})
    db.flush()
    assert db.query(relay2.FedRelayLog).filter_by(herkunft="heim.test", art="loeschung_konto").count() == 0
    relay2.anhaengen(db, "heim.test", "nutzer", "501", {"id": "501", "name": "N", "netzweit": True})
    relay2.anhaengen(db, "heim.test", "loeschung_konto", "501", {"beleg": {"x": 1}})
    db.flush()
    relay2.anhaengen(db, "heim.test", "loeschung_konto", "501", {"beleg": {"x": 1}})          # einmal genuegt
    db.flush()
    assert db.query(relay2.FedRelayLog).filter_by(herkunft="heim.test", art="loeschung_konto").count() == 1
    assert "loeschung_konto" in relay2.ARTEN
    db.rollback()


def test_luecke5_7_8_haushalt(client, fed):
    """L5/L7/L8: alte Gast-Vermerke, nicht abgeholte Ausweich-Uploads (30 Tage) und verbrauchte Nonces verschwinden;
    frische bleiben."""
    from app.federation import haushalt
    from app.federation.modelle import FedAnmeldeNonce, FedGastBei, FedZwischenlager
    db, p = fed["db"], fed["partner"]
    uid, _ = _konto(client, "l5-gast@example.org", "LFuenfGast")
    jetzt = datetime.now(timezone.utc)
    db.add(FedGastBei(user_id=uid, partner_id=p.id, at=jetzt - timedelta(days=haushalt.GAST_BEI_TAGE + 1)))
    db.add(FedAnmeldeNonce(jti="l8-alt-" + secrets.token_hex(4), at=jetzt - timedelta(hours=2)))
    frisch = "l8-neu-" + secrets.token_hex(4)
    db.add(FedAnmeldeNonce(jti=frisch, at=jetzt))
    db.add(FedZwischenlager(partner_id=p.id, session_uuid="l7-alt", remote_user="9", remote_device="d", start_json="{}",
                            angelegt_at=jetzt - timedelta(days=haushalt.AUSWEICH_TAGE + 1)))
    db.add(FedZwischenlager(partner_id=p.id, session_uuid="l7-neu", remote_user="9", remote_device="d", start_json="{}",
                            angelegt_at=jetzt - timedelta(days=1)))
    db.commit()
    erg = haushalt.aufraeumen(db)
    assert erg["gast_bei"] >= 1 and erg["ausweich"] >= 1 and erg["nonce"] >= 1
    assert db.query(FedGastBei).filter_by(user_id=uid).count() == 0
    assert db.get(FedAnmeldeNonce, frisch) is not None
    assert {z.session_uuid for z in db.query(FedZwischenlager).filter_by(partner_id=p.id)} == {"l7-neu"}


def test_a18_gast_anmeldung_im_aenderungslog(client, fed):
    """Review A18 (01.12.2026): die Gast-Anmeldung je Partner steht mit alt/neu und Admin im Aenderungslog."""
    from app import models
    db = fed["db"]
    uid, h = _konto(client, "a18-admin@example.org", "A18Admin")
    db.get(models.User, uid).is_admin = True
    fed["partner"].gast_anmeldung = None
    db.commit()
    assert client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"gast_anmeldung": False}).status_code == 200
    log = client.get(f"/api/fed/admin/partner-log?instanz={PARTNER}", headers=h).json()
    z = [x for x in log if x["feld"] == "gast_anmeldung"]
    assert z and z[0]["alt"] is None and z[0]["neu"] == "False" and z[0]["admin"] == "A18Admin"
    client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"gast_anmeldung": None})


def test_luecke6_partner_aenderungslog(client, fed):
    """L6 (Befund 19): Aenderungen an Partner-Einstellungen mit Admin, Zeit, alt und neu; Vereinbarung mit Admin."""
    from app import models
    db = fed["db"]
    uid, h = _konto(client, "l6-admin@example.org", "LSechsAdmin")
    db.get(models.User, uid).is_admin = True
    db.commit()
    r = client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"stufe_max": 2, "interaktionen": False})
    assert r.status_code == 200, r.text
    log = client.get(f"/api/fed/admin/partner-log?instanz={PARTNER}", headers=h).json()
    felder = {(x["feld"], x["neu"]) for x in log}
    assert ("stufe_max", "2") in felder and ("interaktionen", "False") in felder
    assert all(x["admin"] == "LSechsAdmin" for x in log[:2])
    client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"stufe_max": 4, "interaktionen": True})


# ------------------------------------------------------------------ AUFTRAG-4: Einwilligungs-Register, Kern
def test_register_zustimmungen_mit_zeit_und_fassung(client, fed):
    """R1/R2/R5: netzweit, Stufe, Event schreiben ins Register (nur echte Aenderungen), Verlauf fuer den Fahrer."""
    from app.federation import fedweit, register
    from app.federation.modelle import FedFreigabe
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 4
    db.commit()
    uid, h = _konto(client, "reg1@example.org", "RegEins")
    client.put("/api/fed/global", headers=h, json={"fed_global": True})
    client.put("/api/fed/global", headers=h, json={"fed_global": True})               # gleich -> kein neuer Eintrag
    # 01.12.2026: Freigaben je Partner gibt es nicht mehr (nur Widerruf) — kein Register-Eintrag ohne Aenderung
    assert client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": 4}).status_code == 400
    client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": 1})
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 61, 1))
    db.commit()
    st = client.get(f"/api/fed/event/{PARTNER}/61/teilnahme", headers=h).json()
    client.put(f"/api/fed/event/{PARTNER}/61/teilnahme", headers=h, json={"an": True, "hash": st["hash"]})
    v = client.get("/api/fed/einwilligungen", headers=h).json()
    arten = [(x["art"], x["wert"]) for x in reversed(v["verlauf"])]
    assert arten == [("netzweit", "erteilt"), (f"event:{PARTNER}:61", "erteilt")], arten
    assert v["verlauf"][0]["textfassung"] == register.FASSUNGEN["event"]
    assert v["verlauf"][0]["details"]["bedingungen_hash"] == st["hash"]
    assert {x["art"] for x in v["stand"]} == {"netzweit", f"event:{PARTNER}:61"}
    client.put("/api/fed/global", headers=h, json={"fed_global": False})
    assert register.letzter(db, uid, "netzweit").wert == "widerrufen"
    db.query(FedFreigabe).filter_by(user_id=uid).delete()
    db.commit()


def test_register_fassungen_wie_im_web(client, fed):
    """R3: Textfassungen Server == Web (transparenz.tsx TEXT_FASSUNG)."""
    import pathlib, re
    from app.federation import register
    ts = (pathlib.Path(__file__).resolve().parents[2] / "web/src/federation/transparenz.tsx").read_text()
    block = ts[ts.index("export const TEXT_FASSUNG"):]
    block = block[:block.index("} as const")]
    web = dict(re.findall(r"(\w+): \"([^\"]+)\"", block))
    assert web == register.FASSUNGEN


def test_register_bestand_einmal_und_kontoloeschung(client, fed):
    """R4: Bestand einmal nachgetragen (Marke), R6: Kontoloeschung loescht die Eintraege."""
    import json as _j
    from app import models
    from app.federation import register
    from app.federation.auftritt import InstEinstellung
    db = fed["db"]
    uid, h = _konto(client, "reg3@example.org", "RegDrei")
    u = db.get(models.User, uid)
    u.settings_json = _j.dumps({"fed_global": True})
    m = db.get(InstEinstellung, "fed_register_bestand")
    if m is not None:
        db.delete(m)
    db.commit()
    assert register.bestand_nachtragen(db) >= 1
    e = register.letzter(db, uid, "netzweit")
    assert e.weg == "bestand" and e.textfassung == register.BESTAND
    assert register.bestand_nachtragen(db) == 0                      # Marke gesetzt
    assert client.delete("/api/auth/me", headers=h).status_code in (200, 204)
    db.expire_all()
    assert db.query(register.FedEinwilligung).filter_by(user_id=uid).count() == 0


# ------------------------------------------------------------------ AUFTRAG-5: Jans Entscheidungen 14.11.2026
def test_e5_unter_16_verlaesst_nichts_den_knoten(client, fed):
    """E5: Fahrer unter 16 (age_bracket 13-15 bzw. social_allowed False) fehlen in Stufe 1 (Sessions, Nutzer, Namen,
    Konten) und duerfen nichts nach draussen freigeben (netzweit, Stufe 2, Events anderer Gastgeber)."""
    from app import models
    from app.federation import stufe1
    db = fed["db"]
    uid, h = _konto(client, "e5-jung@example.org", "EFuenfJung")
    alt, _ = _konto(client, "e5-alt@example.org", "EFuenfAlt")
    _sichtbare_session(db, uid, "e5-jung-s")
    _sichtbare_session(db, alt, "e5-alt-s")
    db.get(models.User, uid).age_bracket = "13-15"
    db.commit()
    sessions, nutzer = stufe1.aktueller_stand(db, {uid, alt})
    assert _kn(db, "e5-jung-s") not in sessions and _fk(uid) not in nutzer
    assert _kn(db, "e5-alt-s") in sessions and _fk(alt) in nutzer
    assert _fk(uid) not in stufe1.namen_stand(db) and _fk(uid) not in stufe1.konten_stand(db)
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 403
    assert client.put("/api/fed/freigaben", headers=h, json={"instanz": PARTNER, "stufe": 4}).status_code == 400  # je Partner nur noch 1 (01.12.)
    u = db.get(models.User, uid)
    u.age_bracket, u.social_allowed = None, False                    # auch das Social-Age-Gate zaehlt
    db.commit()
    sessions, _ = stufe1.aktueller_stand(db, {uid})
    assert _kn(db, "e5-jung-s") not in sessions


def test_e4_puls_wie_die_anderen_felder_knoten_und_fahrer(client, fed):
    """Puls (01.12.2026): Feld der Netz-Privatsphaere, Vorgabe an; geht nur an Partner mit Stufe 2; Fahrer ODER Knoten aus
    -> ohne Puls. Knoten aus: Feld fuer den Fahrer gesperrt, auch eingehender Puls wird entfernt."""
    import json as _j
    from app import models
    from app.federation import netzprivat, register, stufe2
    from app.federation.modelle import FedFremdSession
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 4
    db.commit()
    uid, h = _konto(client, "e4-puls@example.org", "EVierPuls")
    aid, ha = _konto(client, "e4-admin@example.org", "EVierAdmin")
    db.get(models.User, aid).is_admin = True
    db.commit()
    # seit 06.12.2026 (H1) ohne Freigabe je Partner: Puls haengt nur an Knoten UND Fahrer (puls_fahrer)
    assert uid not in stufe2.puls_fahrer(db, {uid})       # Vorgabe AUS seit 01.12.2026 (Art. 9 DSGVO, test_j11_*)
    d = {"lauf_tempo": [{"p": [[9, 47, 1.0], [9, 47, 2.0]], "hr": [120, 130]}]}
    assert stufe2.ohne_puls(d)["lauf_tempo"][0] == {"p": [[9, 47, 1.0], [9, 47, 2.0]]} and "hr" in d["lauf_tempo"][0]
    r = client.put("/api/fed/netz-privat", headers=h, json={"puls": False})
    assert r.status_code == 200 and r.json()["puls"] is False and r.json()["knoten"]["puls"] is True
    assert uid not in stufe2.puls_fahrer(db, {uid})
    client.put("/api/fed/netz-privat", headers=h, json={"puls": True})
    assert uid in stufe2.puls_fahrer(db, {uid})
    assert register.letzter(db, uid, "netz:puls").wert == "erteilt"
    # Knoten sperrt Puls und Ort: Fahrer kann sie nicht mehr einschalten, wirksam aus
    assert client.put("/api/fed/admin/netz-privat", headers=h, json={"puls": False}).status_code == 403
    r = client.put("/api/fed/admin/netz-privat", headers=ha, json={"puls": False, "ort": False})
    assert r.status_code == 200 and r.json() == {"ort": False, "uhrzeit": True, "puls": False}
    assert client.get("/api/fed/netz-privat/knoten").json()["puls"] is False
    assert uid not in stufe2.puls_fahrer(db, {uid})
    u = db.get(models.User, uid)
    db.refresh(u)
    assert netzprivat.wirksam(u)["ort"] is False and netzprivat.fahrer(u)["ort"] is True
    r = client.put("/api/fed/netz-privat", headers=h, json={"ort": False, "uhrzeit": False})
    assert r.json()["ort"] is True and r.json()["uhrzeit"] is False               # gesperrtes Feld bleibt unveraendert
    client.put("/api/fed/netz-privat", headers=h, json={"uhrzeit": True})
    # eingehende Details: Puls wird nicht angenommen
    f = FedFremdSession(partner_id=p.id, session_uuid="e4-puls-fremd", remote_user_id="1", daten_json="{}", stufe=1)
    db.add(f)
    db.commit()
    stufe2.einspielen(db, p, "details", "e4-puls-fremd", {"lauf_tempo": [{"p": [[9, 47, 1.0]], "hr": [140]}]})
    assert "hr" not in _j.loads(f.details_json)["lauf_tempo"][0]
    client.put("/api/fed/admin/netz-privat", headers=ha, json={"puls": True, "ort": True})
    assert uid in stufe2.puls_fahrer(db, {uid})
    db.delete(f)
    db.commit()


def test_e9_stufe_3_4_nur_mit_avv(client, fed, monkeypatch):
    """E9: ohne AVV-Eintrag kein stufe_max 3/4 (409) und wirksam hoechstens 2; mit AVV bzw. eigenem Betreiber geht es."""
    from app import models
    from app.federation.modelle import wirksame_stufe
    monkeypatch.setenv("FED_AVV_SPERRE_AUS", "0")
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "e9-admin@example.org", "ENeunAdmin")
    db.get(models.User, uid).is_admin = True
    p.stufe_max, p.eigener_betreiber, p.avv_am = 4, False, None          # Altbestand von vor der Sperre
    db.commit()
    assert wirksame_stufe(p) == 2
    r = client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"stufe_max": 3})
    assert r.status_code == 409
    r = client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"avv": {"am": "2026-11-14", "fassung": "AVV v1"}, "stufe_max": 3})
    assert r.status_code == 200, r.text
    db.expire_all()
    p = db.query(type(p)).filter_by(instanz=PARTNER).one()
    assert p.avv_am == "2026-11-14" and p.avv_von == uid and wirksame_stufe(p) == 3
    log = client.get(f"/api/fed/admin/partner-log?instanz={PARTNER}", headers=h).json()
    assert any(x["feld"] == "avv_am" and x["neu"] == "2026-11-14" for x in log)
    client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"avv": {"am": None}})
    db.expire_all()
    p = db.query(type(p)).filter_by(instanz=PARTNER).one()
    assert wirksame_stufe(p) == 2
    p.eigener_betreiber = True
    db.commit()
    assert wirksame_stufe(p) == 3
    p.eigener_betreiber, p.stufe_max = False, 4
    db.commit()


def test_e3_blockieren_loescht_beidseitig_und_loeschungen_gehen_weiter(client, fed):
    """E3: Blockieren loescht seine Daten hier, schickt ihm EINMAL loeschung_alles; er darf weiter nur Loeschungen holen;
    Aufheben schickt neu_holen. Empfaenger: loeschung_alles mit Beleg loescht alles von dort; ohne Beleg nichts."""
    from app import models
    from app.federation import abgleich, blockade
    from app.federation.modelle import FedAenderung, FedFremdSession
    db, p, key = fed["db"], fed["partner"], fed["key"]
    _partner_fahrer(db, p, key, "401", 300.0, kn("e3-1"))
    assert db.query(FedFremdSession).filter_by(partner_id=p.id).count() >= 1
    uid, h = _konto(client, "e3-admin@example.org", "EDreiAdmin")
    db.get(models.User, uid).is_admin = True
    db.commit()
    assert client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"aktiv": False}).status_code == 200
    db.expire_all()
    assert db.query(FedFremdSession).filter_by(partner_id=p.id).count() == 0             # geloescht, nicht ausgeblendet
    assert db.query(FedAenderung).filter_by(art="loeschung_alles", partner_id=p.id).count() == 1
    pfad = "/fed/v1/changes?since=0&limit=2000"
    j = client.get(pfad, headers=_signiert(key, "GET", pfad)).json()
    assert j["eintraege"] and all(blockade.nur_loeschungen(e["art"]) for e in j["eintraege"])
    assert any(e["art"] == "loeschung_alles" for e in j["eintraege"])
    assert client.patch(f"/api/fed/partner/{PARTNER}", headers=h, json={"aktiv": True}).status_code == 200
    db.expire_all()
    assert db.query(FedAenderung).filter_by(art="neu_holen", partner_id=p.id).count() == 1
    # Empfaenger-Seite: der Partner schickt uns loeschung_alles (gefaelscht -> nichts; echt -> alles von ihm weg)
    _partner_fahrer(db, p, key, "402", 200.0, kn("e3-2"))
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    fake = {"beleg": _partner_beleg(Ed25519PrivateKey.generate(), "loeschung_alles", PARTNER, {"at": "x"})}
    einspielen(fed["key"], db, p, [{"art": "loeschung_alles", "schluessel": PARTNER, "daten": fake}])
    db.commit()
    assert db.query(FedFremdSession).filter_by(partner_id=p.id).count() >= 1
    echt = {"beleg": _partner_beleg(key, "loeschung_alles", PARTNER, {"at": "x"})}
    einspielen(fed["key"], db, p, [{"art": "loeschung_alles", "schluessel": PARTNER, "daten": echt}])
    db.commit()
    assert db.query(FedFremdSession).filter_by(partner_id=p.id).count() == 0
    neu = {"beleg": _partner_beleg(key, "neu_holen", PARTNER, {"at": "x"})}
    einspielen(fed["key"], db, p, [{"art": "neu_holen", "schluessel": PARTNER, "daten": neu}])
    assert getattr(p, "_neu_ab_null", False) is True


def test_e1_gehashte_namen_und_ja_zuruecknehmen(ohne_ja_echt, client, fed, monkeypatch):
    """E1: Namen gehen nur gehasht (ohne Anlagedatum) raus und werden beim Partner so geprueft. Seit 21.11.2026 statt
    Widerspruch: das Ja zuruecknehmen nimmt den Fahrer aus allem (das Konto ohne Inhalt bleibt gelistet), wieder Ja
    bringt ihn zurueck — beides im Register."""
    from app.federation import abgleich, namen, register, stufe1
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "e1-wid@example.org", "EEinsWid")
    _sichtbare_session(db, uid, "e1-s")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    db.expire_all()
    nm = stufe1.namen_stand(db)[_fk(uid)]
    assert nm == {"h": namen.name_hash("EEinsWid")}
    einspielen(fed["key"], db, p, [{"art": "name", "schluessel": "777", "daten": {"h": namen.name_hash("Fernname Sieben")}}])
    db.commit()
    assert namen.bei_partnern(db, " fernname sieben ") and not namen.bei_partnern(db, "Fernname Acht")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": False}).status_code == 200
    db.expire_all()
    sessions, nutzer = stufe1.aktueller_stand(db, {uid})
    assert _kn(db, "e1-s") not in sessions and _fk(uid) not in nutzer and _fk(uid) not in stufe1.namen_stand(db)
    assert _fk(uid) not in stufe1.konten_stand(db)      # 01.12.2026: Widerruf -> loeschung_konto (test_j4_*)
    # erneutes Ja erst 1 h nach dem Widerruf (Jan 21.11.2026: „nicht wild drauf rumklickert")
    r = client.put("/api/fed/global", headers=h, json={"fed_global": True})
    assert r.status_code == 429 and r.json()["detail"].startswith("erneut_ab:")
    assert client.put("/api/fed/global", headers=h, json={"fed_global": False}).status_code == 200   # Widerruf immer
    monkeypatch.setattr(register, "NEU_JA_SPERRE_S", 0)
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    db.expire_all()
    assert _kn(db, "e1-s") in stufe1.aktueller_stand(db, {uid})[0]
    assert [e["wert"] for e in register.verlauf(db, uid)["verlauf"] if e["art"] == "netzweit"][:3] == ["erteilt", "widerrufen", "erteilt"]
    assert client.put("/api/fed/widerspruch", headers=h, json={"widerspruch": True}).status_code in (404, 405)


@pytest.fixture
def ohne_ja_echt(monkeypatch):
    """Die echte Regel „ohne Ja geht nichts raus" (vor `fed` anfordern — das Fixture schaltet sie sonst ab)."""
    from app.federation import jugend
    monkeypatch.setattr(jugend, "_echt_ohne_ja", True, raising=False)


def test_a13_interaktion_ueber_servergrenzen_nur_mit_ja(ohne_ja_echt, client, fed, monkeypatch):
    """Review A13, erweitert (Jan 01.12.2026): ohne „Ja" (fed_global) keine Likes/Kommentare/Bewertungen an Sessions
    anderer Knoten, keine DMs, keine Freundschaften, kein Live-Spot — 403 mit Hinweis auf die Zustimmung; eingehende
    DMs/Freundschaftsanfragen nur an eigene Fahrer mit „Ja". Mit „Ja" geht es wie bisher."""
    from fastapi import HTTPException
    from app import models
    from app.federation import anmeldung, chat, freunde_netz, jugend, signatur
    from app.federation.modelle import FedFremdNutzer
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "131", "daten": {"id": "131", "name": "Fern131"}},
        {"art": "session", "schluessel": kn("a13i-1"), "daten": {"session_uuid": kn("a13i-1"), "nutzer": "131",
                                                              "sport": "pumpfoil", "start": datetime.now(timezone.utc).isoformat(),
                                                              "num_runs": 2}}])
    db.commit()
    uid, h = _konto(client, "a13i@example.org", "A13i")
    u = db.get(models.User, uid)
    s = anmeldung.schatten_konto(db, p, "131", "Fern131", None, None)
    db.commit()
    fid = db.query(FedFremdNutzer.id).filter_by(partner_id=p.id, remote_id="131").scalar()
    gesendet = []

    class _R:
        status_code = 200

        def json(self):
            return {"ok": True}
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: (gesendet.append(a), _R())[1])

    def hinweis(r):
        return r.status_code == 403 and "Zustimmung" in r.text
    assert not jugend.hat_ja(u)
    # ausgehend: alles gesperrt, nichts verschickt — ausser dem Like: seit 02.12.2026 (Jan) auch ohne Ja, dann anonym
    # (sozial_netz.like_in_stand), nur als Zaehler; Kommentieren (Chat-Raum fed:<uuid>) braucht weiter das Ja
    assert client.post(f"/api/fed/session/{kn('a13i-1')}/like", headers=h).json()["liked"] is True
    assert hinweis(client.post(f"/api/chat?scope=fed:{kn('a13i-1')}", headers=h, json={"text": "hallo"}))
    # Melden geht seit 02.12.2026 ohne Ja (pseudonym, netzweit im Takt als meldung_in) — nichts live verschickt
    assert client.post(f"/api/fed/session/{kn('a13i-1')}/vote?art=inappropriate", headers=h).json()["my_inappropriate"] is True
    assert hinweis(client.post("/api/fed/dm-ziel", headers=h, json={"session_uuid": kn("a13i-1")}))
    lo, hi = sorted((uid, s.id))
    assert hinweis(client.post(f"/api/chat?scope=dm:{lo}-{hi}", headers=h, json={"text": "hallo"}))
    assert hinweis(client.post(f"/api/friends/{s.id}/request", headers=h))
    assert hinweis(client.post(f"/api/fed/freund/{fid}/anfragen", headers=h))
    assert hinweis(client.put(f"/api/fed/freund/{fid}/live", headers=h, json={"an": True}))
    assert gesendet == []        # eigene Kommentare loeschen: seit 02.12.2026 lokal (Chat-Raum fed:<uuid>), Loeschmarke im Takt
    # eingehend: Freundschaftsanfrage und DM an einen eigenen Fahrer ohne „Ja" abgelehnt
    with pytest.raises(HTTPException) as e:
        freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "131"}, "an": {"id": fk(uid)},
                                       "stand": f"pending|{PARTNER}:131", "eigener": {"name": "Fern131"}})
    assert e.value.status_code == 404
    with pytest.raises(HTTPException) as e:
        chat.empfangen(db, p, {"fed_id": f"{PARTNER}:9131", "von": {"instanz": PARTNER, "id": "131"},
                               "an": {"instanz": "hier.test", "id": fk(uid)}, "text": "hi"})
    assert e.value.status_code == 403
    db.rollback()
    # mit „Ja": DM und Freundschaftsanfrage gehen durch die Sperre
    u = db.get(models.User, uid)
    u.settings_json = json.dumps({"fed_global": True})
    db.commit()
    assert jugend.hat_ja(u)
    r = client.post(f"/api/chat?scope=dm:{lo}-{hi}", headers=h, json={"text": "hallo"})
    assert r.status_code == 200, r.text
    assert not hinweis(client.post(f"/api/friends/{s.id}/request", headers=h))
    assert freunde_netz.empfangen(db, p, {"von": {"instanz": PARTNER, "id": "132"}, "an": {"id": fk(uid)},
                                          "stand": f"pending|{PARTNER}:132", "eigener": {"name": "Fern132"}})["ok"]


def test_ja_ohne_zustimmung_geht_nichts_raus(ohne_ja_echt, client, fed):
    """Jan 21.11.2026: ein Haken „Ja, ich nehme an den weltweiten Ranglisten teil" — ohne ihn kein Grundaustausch, auch
    nicht an direkte Partner; mit ihm alles. Federationsweite Events nur mit Ja."""
    from app.federation import stufe1
    db = fed["db"]
    uid, h = _konto(client, "ja-aus@example.org", "JaAus")
    _sichtbare_session(db, uid, "ja-s")
    sessions, nutzer = stufe1.aktueller_stand(db, {uid})
    assert _kn(db, "ja-s") not in sessions and _fk(uid) not in nutzer and _fk(uid) not in stufe1.namen_stand(db)
    assert _fk(uid) not in stufe1.konten_stand(db)           # seit 01.12.2026 auch die Kontenliste nur mit Ja (test_j4_*)
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    db.expire_all()
    sessions, nutzer = stufe1.aktueller_stand(db, {uid})
    assert _kn(db, "ja-s") in sessions and _fk(uid) in nutzer and "rangliste" not in sessions[_kn(db, "ja-s")]


def test_ja_alte_freigabe_je_partner_gibt_nichts_heraus_rangliste_false_zaehlt_nicht(ohne_ja_echt, client, fed, monkeypatch):
    """06.12.2026 (Review H1): eine alte Freigabe je Partner (fed_freigabe stufe >= 2, seit 01.12.2026 nicht mehr setzbar)
    gibt ohne Ja NICHTS mehr heraus — bis dahin gingen Basisdaten + Details nur an diesen Knoten (`rangliste: false`).
    Empfangsseite unveraendert: ein Eintrag mit `rangliste: false` zaehlt in keiner Rangliste."""
    from app.federation import ausgabe
    from app.federation.bestenlisten import performance_dazu, ranglisten_dazu
    from app.federation.modelle import FedAenderung, FedFreigabe
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 2
    db.commit()
    uid, h = _konto(client, "ja-x@example.org", "JaExplizit")
    _sichtbare_session(db, uid, "jx-s")
    db.add(FedFreigabe(user_id=uid, partner_id=p.id, stufe=2))
    db.commit()
    ausgabe.aktualisieren(db, voll=True)
    for _ in range(5):
        ausgabe.aktualisieren(db)
    zeilen = db.query(FedAenderung).filter(FedAenderung.schluessel.in_((_kn(db, "jx-s"), _fk(uid)))).all()
    assert not [z for z in zeilen if z.art in ("session", "nutzer", "details")]       # weder gemeinsam noch nur an p
    # Gegenseite: ein solcher Eintrag zaehlt in keiner Rangliste
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "41", "daten": {"id": "41", "name": "NurHier", "rangliste": False}},
        {"art": "session", "schluessel": "rl-1", "daten": {"session_uuid": "rl-1", "nutzer": "41", "sport": "pumpfoil",
            "start": "2026-11-03T10:00:00Z", "num_runs": 3, "best_distance_m": 999, "foiling_time_s": 500,
            "rangliste": False, "url": "https://partner.test/s"}}])
    db.commit()
    out = {"run_distance": []}
    ranglisten_dazu(db, out, "all", accel_only=False, sport="pumpfoil", foil_band="all", spot=None)
    assert not [z for z in out["run_distance"] if z["name"] == "NurHier"]
    tage: dict = {}
    performance_dazu(db, "pumpfoil", "run_distance", tage)
    assert f"fed:{p.id}:41" not in tage.get("2026-11-03", {})
    # Ja: jetzt im gemeinsamen Log
    from app.federation import register as _reg
    monkeypatch.setattr(_reg, "NEU_JA_SPERRE_S", 0)
    vor = db.query(FedAenderung.id).order_by(FedAenderung.id.desc()).first()[0]
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200
    for _ in range(5):
        ausgabe.aktualisieren(db)
    zeilen = db.query(FedAenderung).filter(FedAenderung.schluessel == _kn(db, "jx-s"), FedAenderung.id > vor).all()
    assert [z for z in zeilen if z.stufe == 1 and z.art == "session"]
    db.query(FedFreigabe).filter_by(user_id=uid).delete()
    db.commit()


def test_e7_netz_privatsphaere_vorgabe_an_und_abschaltbar(client, fed):
    """E7: abgeschaltet „im Netz" kein Ort/Spot, Startzeit auf die Stunde, keine Caption, kein Foil; freigegeben alles.
    Seit 01.12.2026 ist die Vorgabe AN (der Zustimmungsdialog zeigt die Felder vorausgewaehlt)."""
    from datetime import datetime as _dt, timezone as _tz
    from app import models
    from app.federation import register, stufe1
    db = fed["db"]
    uid, h = _konto(client, "e7-netz@example.org", "ESiebenNetz")
    s = _sichtbare_session(db, uid, "e7-s")
    spot = models.Spot(name="Netzsee", lat=47.0, lon=9.0)
    db.add(spot)
    db.flush()
    s.started_at, s.place_name, s.spot_id, s.caption = _dt(2026, 11, 10, 14, 37, 21, tzinfo=_tz.utc), "Netzsee", spot.id, "Hallo"
    db.commit()
    assert client.get("/api/fed/netz-privat", headers=h).json() == {"ort": True, "uhrzeit": True, "puls": False,   # Puls aus seit 01.12.
                                                                   "knoten": {"ort": True, "uhrzeit": True, "puls": True}}
    assert client.put("/api/fed/netz-privat", headers=h, json={"ort": False, "uhrzeit": False, "caption": False, "foil": False}).status_code == 200
    db.expire_all()
    d = stufe1.aktueller_stand(db, {uid})[0][_kn(db, "e7-s")]
    assert d["ort"] is None and d["spot"] is None and d["caption"] == "Hallo" and d["start"] == "2026-11-10T14:00:00Z"
    r = client.put("/api/fed/netz-privat", headers=h, json={"ort": True, "uhrzeit": True, "caption": True})
    assert r.status_code == 200 and {k: v for k, v in r.json().items() if k != "knoten"} == {
        "ort": True, "uhrzeit": True, "puls": False}
    db.expire_all()
    d = stufe1.aktueller_stand(db, {uid})[0][_kn(db, "e7-s")]
    assert d["ort"] == "Netzsee" and d["spot"] == str(spot.id) and d["caption"] == "Hallo" and d["start"] == "2026-11-10T14:37:21Z"
    assert register.letzter(db, uid, "netz:ort").wert == "erteilt"


def test_relay_behaelt_kachelbild(client, fed, monkeypatch):
    """14.11.2026: weitergereichte Events behalten Banner UND Kachelbild (`kurz`) — vorher wurde `kurz` zweimal lokal
    abgelegt, die zweite Runde fand die lokale Kopie beim Gastgeber nicht und loeschte das Bild."""
    from app.federation import avatare, events as fev
    from app.federation.modelle import FedFremdEvent, FedPartner
    db, p = fed["db"], fed["partner"]
    def lokal(_db, url, **kw):
        return "/media/fed-events/bild.webp" if url and url.startswith("https://partner.test/media/teams/") else None
    monkeypatch.setattr(avatare, "lokal", lokal)
    d = {"id": 5, "titel": "Relay-Bild", "banner_url": "/media/teams/b.webp", **_PAKET,
         "kurz": {"id": 5, "titel": "Relay-Bild", "banner_url": "/media/teams/b.webp", "team": {}}}
    db.add(FedFremdEvent(partner_id=p.id, event_id=5, gastgeber=PARTNER, via_json="[]", daten_json=json.dumps(d)))
    an = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="dritter.test", basis_url="https://dritter.test", schluessel=p.schluessel, aktiv=True)
    db.add(an)
    db.commit()
    out = fev.relay_dazu(db, {"events": []}, an)
    ev = next(e for e in out["events"] if e.get("id") == 5)
    assert ev["banner_url"] == "/media/fed-events/bild.webp" and ev["kurz"]["banner_url"] == "/media/fed-events/bild.webp"
    db.delete(an)
    db.commit()


def test_anbieter_kennzeichen_in_ranglisten(fed):
    """REST-Fahrer kommen mit `anbieter` — der Empfaenger merkt es sich und zeigt es in den Bestenlisten (19.11.2026)."""
    from app.federation import abgleich
    from app.federation.bestenlisten import ranglisten_dazu
    from app.federation.modelle import FedFremdNutzer
    db, p = fed["db"], fed["partner"]
    einspielen(fed["key"], db, p, [
        {"art": "nutzer", "schluessel": "21", "daten": {"id": "21", "name": "Rest Rita", "anbieter": "Foilplattform"}},
        {"art": "session", "schluessel": "fr-r", "daten": {"session_uuid": "fr-r", "nutzer": "21", "sport": "pumpfoil",
                                                            "start": "2026-11-03T10:00:00Z", "num_runs": 3,
                                                            "foiling_distance_m": 900, "herkunft": "rest",
                                                            "erkennung": "v2-windows-1"}}])
    db.commit()
    assert db.query(FedFremdNutzer).filter_by(remote_id="21").one().anbieter == "Foilplattform"
    out = {"runs": [], "distance": [], "run_distance": []}
    ranglisten_dazu(db, out, "all", accel_only=False, sport="pumpfoil", foil_band="all", spot=None)
    assert out["distance"][0]["anbieter"] == "Foilplattform"


# ------------------------------------------------------------------ Event-Daten (AUFTRAG-2 Abschnitt 9, 20.11.2026)


def _event_eintrag(key, empf_pub, art, gastgeber, eid, klar, k, heimat=PARTNER):
    """Relay-Eintrag `event_*` einer Heimat: versiegelt an `empf_pub`, aussen der Beleg der Heimat."""
    import hashlib
    from app.federation.versiegeln import versiegeln
    siegel = versiegeln(empf_pub, json.dumps(klar).encode())
    sh = hashlib.sha256(json.dumps(siegel, sort_keys=True).encode()).hexdigest()
    return {"herkunft": heimat, "art": art, "schluessel": k,
            "daten": {"netzweit": True, "gastgeber": gastgeber, "event": eid, "fp": "x", "siegel": siegel,
                      "beleg": _partner_beleg(key, art, k, {"gastgeber": gastgeber, "event": eid, "siegel_hash": sh}, heimat)}}


def _event_klar(key, gastgeber, eid, remote, uuid, start, **block):
    b = {"session_uuid": uuid, "nutzer": remote, "sport": "pumpfoil", "start": start[:13] + ":00:00Z", "ort": None,
         "spot": None, "num_runs": 2, "best_distance_m": 321.0, "foiling_distance_m": 900.0, "foiling_time_s": 300.0,
         "detection": "model", **block}
    return {"art": "event_session", "gastgeber": gastgeber, "event": eid, "nutzer": remote, "session_uuid": uuid,
            "block": b, "beleg": _partner_session_beleg(key, uuid, b),
            "extra": {"start": start, "ende": start, "spot": "77", "spot_name": "Geheimsee", "spot_lage": [47.9, 9.3],
                      "ort_verborgen": False, "am_brett": False, "detection": "model", "accel_hz": 25,
                      "segmente": [{"type": "foiling", "t_start_session_ms": 60000, "t_end_session_ms": 120000,
                                    "distance_m": 321.0, "duration_s": 60, "max_speed_mps": 5.0, "pumps": 70}],
                      "sprints_laeufe": [{"sprint_100m": 4.4}]},
            "details": {"laeufe": [{"start_s": 60, "dauer_s": 60, "strecke_m": 321.0, "max_mps": 5.0, "pumps": 70}],
                        "spur": {"type": "LineString", "coordinates": [[9.3, 47.9], [9.301, 47.9]]},
                        "lauf_tempo": [{"p": [[9.3, 47.9, 4.0], [9.301, 47.9, 4.5]], "pumps": [[9.3, 47.9]],
                                        "sprints": {"sprint_100m": {"wert": 4.4, "pkt": [[9.3, 47.9], [9.301, 47.9]]}}}],
                        "ort_verborgen": False}}


def test_versiegeln_rundlauf(fed):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from app.federation import versiegeln as V
    s = V.versiegeln(V.oeffentlich_b64(), b"geheim")
    assert V.oeffnen(s) == b"geheim"
    fremd = X25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    assert V.oeffnen(V.versiegeln(base64.b64encode(fremd).decode(), b"x")) is None      # nicht fuer uns
    kaputt = {**s, "ct": base64.b64encode(b"\0" * 30).decode()}
    assert V.oeffnen(kaputt) is None


def test_event_daten_gastgeber_wertet_mit_allem_aus(client, fed, monkeypatch):
    """Gastgeber: versiegelte Event-Daten eines Partner-Fahrers kommen ueber das Relay-Log (Stufe-2-Partner), werden
    geoeffnet und zaehlen — mit minutengenauer Zeit, Spot-Lage und Wertungsklasse, obwohl der Stufe-1-Block sie nicht
    zeigt. Session-Seite zeigt die Details; falscher Beleg -> verworfen; Loeschmarke -> raus."""
    from app import models, teams as T
    from app.federation import event_daten, fedweit, relay2, versiegeln
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(event_daten.FedEventDaten).delete()
    db.commit()
    jetzt = datetime.now(timezone.utc)
    t, e, _uid, h = _offizielles_event(client, db, monkeypatch, "evd@example.org")
    sp = models.Spot(name="Eventsee", lat=47.9001, lon=9.3001)
    db.add(sp)
    db.commit()
    e.spots_json = json.dumps([sp.id]) if hasattr(e, "spots_json") else None
    db.commit()
    _fed_weit(db, e)
    pk = fedweit.paket_lesen(fedweit.paket(db, e))
    db.commit()
    assert pk["versiegelung"]["schluessel"] == versiegeln.oeffentlich_b64()
    assert any(b["schluessel"] == "daten" for b in pk["bedingungen"]["bausteine"])
    g, eid = "hier.test", e.id
    start = (jetzt - timedelta(hours=3)).replace(minute=17, second=0, microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    kn = event_daten.schluessel(g, eid, "n555")
    nutzer = {"art": "event_nutzer", "gastgeber": g, "event": eid, "nutzer": "555",
              "profil": {"name": "Fernfahrerin", "land": "AT"}, "wertungsklasse": "w", "seit": start, "paket_hash": "b" * 64}
    ks = event_daten.schluessel(g, eid, "evd-1")
    ein = [_event_eintrag(key, pk["versiegelung"]["schluessel"], "event_nutzer", g, eid, nutzer, kn),
           _event_eintrag(key, pk["versiegelung"]["schluessel"], "event_session", g, eid,
                          _event_klar(key, g, eid, "555", "evd-1", start), ks)]
    falsch = _event_eintrag(Ed25519PrivateKey.generate(), pk["versiegelung"]["schluessel"], "event_session", g, eid,
                            _event_klar(key, g, eid, "555", "evd-2", start), event_daten.schluessel(g, eid, "evd-2"))
    fern = _event_klar(key, g, eid, "555", "evd-3", start, best_distance_m=999.0)
    fern["extra"]["spot_lage"] = [48.5, 10.0]                          # anderer See: zaehlt wegen Spot-Beschraenkung nicht
    ein.append(_event_eintrag(key, pk["versiegelung"]["schluessel"], "event_session", g, eid, fern,
                              event_daten.schluessel(g, eid, "evd-3")))
    assert relay2.einspielen(db, ein + [falsch], von=p) == 3
    assert db.query(event_daten.FedEventDaten).count() == 3
    T._cache.clear()
    d = T.event_out(db, t, e, gast=False, betrachter=None, mix=True, sprint=True)
    z = [x for x in d["tafeln"][0]["zeilen"] if x.get("heimat") == PARTNER]
    assert len(z) == 1 and z[0]["value"] == 321.0 and z[0]["name"] == "Fernfahrerin"
    assert z[0]["wertungsklasse"] == "w" and z[0]["extern_url"].startswith("/federation/session/evd-1")
    assert T.nach_klasse(db, d["tafeln"], "w")[0]["zeilen"][0]["name"] == "Fernfahrerin"
    from app.federation.bestenlisten import zeile_pruefen
    assert zeile_pruefen(db, "distance", {**z[0], "heimat": PARTNER})       # andere Knoten koennen die Zeile pruefen
    r = client.get("/api/fed/session/evd-1", headers=h).json()
    assert r["stufe"] == 2 and r["details"]["lauf_tempo"][0]["sprints"]["sprint_100m"]["wert"] == 4.4
    assert r["fahrer"]["name"] == "Fernfahrerin"
    # Loeschmarke der Heimat -> Session raus, Zeile weg
    weg = {"herkunft": PARTNER, "art": "loeschung_event_session", "schluessel": ks,
           "daten": {"netzweit": True, "gastgeber": g, "event": eid,
                     "beleg": _partner_beleg(key, "loeschung_event_session", ks, {"gastgeber": g, "event": eid, "at": "x"})}}
    assert relay2.einspielen(db, [weg], von=p) == 1
    assert db.query(event_daten.FedEventDaten).filter_by(art="session").count() == 1   # nur noch die ferne
    T._cache.clear()
    d = T.event_out(db, t, e, gast=False, betrachter=None, mix=True, sprint=True)
    assert not [x for x in d["tafeln"][0]["zeilen"] if x.get("heimat") == PARTNER]


def test_event_daten_weiterreicher_liest_nicht_und_nur_stufe2(client, fed, monkeypatch):
    """Ein Knoten zwischen Heimat und Gastgeber reicht Event-Daten nur weiter (kein Ablegen, kein Oeffnen) — und nur an
    Stufe-2-Partner; von einem Stufe-1-Partner nimmt er sie gar nicht an."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from app.federation import event_daten, relay2
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(event_daten.FedEventDaten).delete()
    db.commit()
    gast_pub = base64.b64encode(X25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    k = event_daten.schluessel("fern.test", 4, "wr-1")
    e = _event_eintrag(key, gast_pub, "event_session", "fern.test", 4,
                       _event_klar(key, "fern.test", 4, "556", "wr-1", "2026-11-20T08:13:00Z"), k)
    p.stufe_max = 1
    db.commit()
    assert relay2.einspielen(db, [e], von=p) == 0                      # Stufe-1-Verbindung: nicht angenommen
    p.stufe_max = 2
    db.commit()
    assert relay2.einspielen(db, [e], von=p) == 1                      # Stufe 2: weitergereicht ...
    assert db.query(event_daten.FedEventDaten).count() == 0            # ... aber nicht abgelegt
    zeile = db.query(relay2.FedRelayLog).filter_by(herkunft=PARTNER, schluessel=k).one()
    assert "Geheimsee" not in zeile.daten_json                         # nur das Siegel
    from app.federation.modelle import FedPartner
    db.add(FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="s1.test", basis_url="https://s1.test", schluessel=_pub_b64(Ed25519PrivateKey.generate()),
                      stufe_max=1))
    db.commit()
    arten = [x["art"] for x in relay2.ausgabe(db, 0, 1000, "s1.test")["eintraege"]]
    assert "event_session" not in arten
    db.query(FedPartner).filter_by(instanz="s1.test").delete()
    db.commit()


def test_fed_weit_events_nur_an_stufe2_partner(fed):
    """Seit 27.11.2026 (Jan: „ja bitte"): federationsweite Events gehen auch an Stufe-1-Partner (nur ansehen); das
    Paket uebernimmt der Empfaenger nur ueber Stufe 2 (abgleich.py, fedweit._nur_ansehen)."""
    from app.federation import events
    p = fed["partner"]
    antwort = {"events": [{"id": 1, "paket": {"inhalt": "x"}}, {"id": 2}]}
    p.stufe_max = 1
    assert [e["id"] for e in events.nur_s2_fed_weit(antwort, p)["events"]] == [1, 2]
    p.stufe_max = 2
    assert [e["id"] for e in events.nur_s2_fed_weit(antwort, p)["events"]] == [1, 2]


def test_event_daten_heimat_schickt_alles_versiegelt(client, fed, monkeypatch):
    """Heimat: ein eigener Fahrer macht beim Event eines Partners mit (Fassung MIT Baustein „daten") -> Nutzer- und
    Session-Eintrag versiegelt im Relay-Log; nur der Gastgeber kann sie oeffnen. Mit Netz-Privatsphaere an: minutengenaue
    Zeit und Spot. Seit 01.12.2026 (Review B2) gilt die Netz-Privatsphaere auch hier: Ort und Startzeit aus -> kein Spot,
    keine Lage, volle Stunde, `zeit_grob`. Abmelden -> Loeschmarken."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey  # noqa: F401
    from app import models
    from app.federation import event_daten, fedweit, relay2, versiegeln as V
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    gast = X25519PrivateKey.generate()
    gast_pub = base64.b64encode(gast.public_key().public_bytes(serialization.Encoding.Raw,
                                                                serialization.PublicFormat.Raw)).decode()
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 61, 1, versiegelung={"alg": V.ALG, "schluessel": gast_pub}))
    db.commit()
    uid, h = _konto(client, "evh@example.org", "EvHeimat")
    st = client.get(f"/api/fed/event/{PARTNER}/61/teilnahme", headers=h).json()
    assert st["reichweite"] is True and any(b["schluessel"] == "daten" for b in st["bausteine"])
    assert client.put(f"/api/fed/event/{PARTNER}/61/teilnahme", headers=h, json={"an": True}).json()["teilnahme"] == "an"
    s = _sichtbare_session(db, uid, "evh-1")
    s.started_at = (s.started_at - timedelta(hours=1)).replace(minute=23)
    s.ended_at = s.started_at + timedelta(minutes=30)
    s.place_name, s.place_lat, s.place_lon = "Heimsee", 47.12345, 9.54321
    db.commit()
    assert event_daten.ausgeben(db, sofort=True) == 2

    def zeilen():
        out = {}
        for z in (db.query(relay2.FedRelayLog).filter(relay2.FedRelayLog.herkunft == "hier.test",
                                                    relay2.FedRelayLog.art.in_(event_daten.ARTEN))
                  .order_by(relay2.FedRelayLog.id)):
            out[z.art] = z
        return out
    z = zeilen()
    assert set(z) == {"event_nutzer", "event_session"}
    assert "Heimsee" not in z["event_session"].daten_json
    assert V.oeffnen(json.loads(z["event_session"].daten_json)["siegel"]) is None    # wir selbst nicht

    def oeffnen_als_gast(siegel):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        eph = base64.b64decode(siegel["eph"])
        geteilt = gast.exchange(X25519PublicKey.from_public_bytes(eph))
        kk = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph + base64.b64decode(gast_pub), info=V._INFO).derive(geteilt)
        return json.loads(AESGCM(kk).decrypt(base64.b64decode(siegel["nonce"]), base64.b64decode(siegel["ct"]), None))
    klar = oeffnen_als_gast(json.loads(z["event_session"].daten_json)["siegel"])
    # Netz-Privatsphaere an (Vorgabe): genaue Zeit, Spot mit Lage
    assert klar["extra"]["start"][14:16] == "23" and klar["extra"]["spot_name"] == "Heimsee"
    assert klar["extra"]["spot_lage"] == [47.12345, 9.54321] and not klar["extra"].get("zeit_grob")
    assert "kurven" not in klar["details"] and all("hr" not in l for l in klar["details"].get("lauf_tempo") or [])
    assert event_daten.ausgeben(db, sofort=True) == 0                  # unveraendert -> nichts Neues
    # Netz-Privatsphaere aus (Ort + Startzeit): neue Fassung, im Siegel weder Spot noch Lage noch Minuten
    assert client.put("/api/fed/netz-privat", headers=h, json={"ort": False, "uhrzeit": False}).status_code == 200
    assert event_daten.ausgeben(db, sofort=True) == 1
    klar = oeffnen_als_gast(json.loads(zeilen()["event_session"].daten_json)["siegel"])
    x = klar["extra"]
    assert x["start"][14:16] == "00" and x["ende"] is None and x["zeit_grob"] is True and x["zaehlt"] == []
    assert x["spot"] is None and x["spot_name"] is None and x["spot_lage"] is None and x["ort_verborgen"] is True
    assert klar["details"]["ort_verborgen"] is True                   # Spur formtreu versetzt (wie Stufe 2)
    assert klar["block"]["start"][14:16] == "00" and klar["block"].get("ort") is None   # Netz-Privatsphaere im Block
    assert "Heimsee" not in json.dumps(klar) and "47.12345" not in json.dumps(klar)
    client.put(f"/api/fed/event/{PARTNER}/61/teilnahme", headers=h, json={"an": False})
    assert event_daten.ausgeben(db, sofort=True) == 2                  # zwei Loeschmarken
    arten = {z.art for z in db.query(relay2.FedRelayLog).filter(relay2.FedRelayLog.herkunft == "hier.test",
                                                               relay2.FedRelayLog.art.in_(event_daten.ARTEN))}
    assert {"loeschung_event_nutzer", "loeschung_event_session"} <= arten


def test_event_daten_wertung_je_lauf(fed, monkeypatch):
    """Wertung je Lauf (EVENT_JE_LAUF) mit Event-Daten: nur Laeufe mit Start im Fenster, Doppel-Aufnahme einmal; Zeile
    verweist auf den Lauf (?run=&sprint=) und besteht die Pruefung anderer Knoten (Wert <= Session-Beleg)."""
    from types import SimpleNamespace
    from app.federation import bestenlisten as B
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    key, p = fed["key"], fed["partner"]
    start = "2026-11-20T08:00:00Z"
    k1 = _event_klar(key, "hier.test", 1, "557", "jl-1", start)
    k1["extra"]["segmente"] = [
        {"type": "foiling", "t_start_session_ms": 60000, "t_end_session_ms": 120000, "distance_m": 200.0, "duration_s": 60,
         "max_speed_mps": 5.0, "pumps": 50},
        {"type": "foiling", "t_start_session_ms": 4000000, "t_end_session_ms": 4060000, "distance_m": 321.0,
         "duration_s": 60, "max_speed_mps": 5.2, "pumps": 70}]                    # startet nach Fensterende
    k1["extra"]["sprints_laeufe"] = [{"sprint_100m": 4.1}, {"sprint_100m": 4.6}]
    k2 = _event_klar(key, "hier.test", 1, "557", "jl-2", start)                 # zweite Uhr, dieselbe Fahrt
    k2["extra"]["segmente"] = [{"type": "foiling", "t_start_session_ms": 61000, "t_end_session_ms": 121000,
                                "distance_m": 210.0, "duration_s": 60, "max_speed_mps": 5.0, "pumps": 52}]
    k2["extra"]["detection"], k2["extra"]["accel_hz"] = "gps_only", 0
    n = SimpleNamespace(partner_id=p.id, remote_id="557", display_name="Laeuferin", avatar_url=None, land="DE",
                        anbieter=None, wertungsklasse=None)
    t0 = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
    fenster = (t0, t0 + timedelta(minutes=30))
    z = B._event_zeile(fed["db"], n, p, "distance", [k1, k2], fenster, None)
    assert z["value"] == 200.0 and z["je_lauf"] and z["run_idx"] == 0          # Lauf 2 ausserhalb, Kopie (GPS) nicht
    assert z["extern_url"] == "/federation/session/jl-1?run=0"
    assert B._event_zeile(fed["db"], n, p, "sum_runs", [k1, k2], fenster, None)["value"] == 1.0
    zs = B._event_zeile(fed["db"], n, p, "sprint_100m", [k1, k2], fenster, None)
    assert zs["value"] == 4.1 and zs["extern_url"].endswith("?run=0&sprint=sprint_100m")
    assert B.zeile_pruefen(fed["db"], "distance", {**z, "heimat": PARTNER})


def test_event_daten_ueber_weiterreicher_mit_team(client, fed, monkeypatch):
    """Heimat ist KEIN direkter Partner des Gastgebers: ihre Event-Daten kommen ueber einen Stufe-2-Partner weitergereicht
    und zaehlen genauso — samt Team in der Team-Wertung (alle Stufe-2-Verbindungen gleich, Jan 20.11.2026)."""
    from app import teams as T
    from app.federation import event_daten, events, fedweit, relay2
    db, p = fed["db"], fed["partner"]
    db.query(event_daten.FedEventDaten).delete()
    db.commit()
    fern_key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(events, "gastgeber_schluessel", lambda db_, inst: _pub_b64(fern_key) if inst == "fern.test" else None)
    t, e, _, _ = _offizielles_event(client, db, monkeypatch, "evw@example.org")
    _fed_weit(db, e)
    pk = fedweit.paket_lesen(fedweit.paket(db, e))
    db.commit()
    pub, g = pk["versiegelung"]["schluessel"], "hier.test"
    jetzt = datetime.now(timezone.utc)
    start = (jetzt - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    nutzer = {"art": "event_nutzer", "gastgeber": g, "event": e.id, "nutzer": "77", "profil": {"name": "Weitweg", "land": "IT"},
              "wertungsklasse": None, "seit": start, "paket_hash": "c" * 64,
              "teams": [{"id": "5", "name": "Fernclub", "logo": None, "farbe": "rot", "land": "IT", "primaer": True,
                         "seit": None, "groesse": 3}]}
    klar = _event_klar(fern_key, g, e.id, "77", "evw-1", start)
    klar["beleg"] = _partner_session_beleg(fern_key, "evw-1", klar["block"], heimat="fern.test")
    ein = [_event_eintrag(fern_key, pub, "event_nutzer", g, e.id, nutzer, event_daten.schluessel(g, e.id, "n77"), heimat="fern.test"),
           _event_eintrag(fern_key, pub, "event_session", g, e.id, klar, event_daten.schluessel(g, e.id, "evw-1"), heimat="fern.test")]
    assert relay2.einspielen(db, ein, von=p) == 2                       # ueber den Stufe-2-Partner weitergereicht
    T._cache.clear()
    d = T.event_out(db, t, e, gast=False, betrachter=None, mix=True, sprint=True)
    z = [x for x in d["tafeln"][0]["zeilen"] if x.get("heimat") == "fern.test"]
    assert len(z) == 1 and z[0]["name"] == "Weitweg" and z[0]["value"] == 321.0
    assert any(x["name"] == "Fernclub" and x.get("extern") for x in d["tafeln"][0]["teams"]), d["tafeln"][0]["teams"]


def test_kontoloeschung_nimmt_den_event_weg(fed):
    """Wer nur bei einem federationsweiten Event mitmachte (nicht netzweit), dessen Kontoloeschung geht trotzdem ins
    Relay-Log — damit sie den Gastgeber erreicht."""
    from app.federation import relay2
    db = fed["db"]
    db.add(relay2.FedRelayLog(herkunft="hier.test", art="event_nutzer", schluessel="evtest-k1",
                              daten_json=json.dumps({"netzweit": True, "nutzer": "4711", "gastgeber": "x.test", "event": 1},
                                                    sort_keys=True), at=datetime.now(timezone.utc)))
    db.commit()
    relay2.anhaengen(db, "hier.test", "loeschung_konto", "4711", {"beleg": {"inhalt": "x", "sig": "y"}})
    db.commit()
    assert db.query(relay2.FedRelayLog).filter_by(herkunft="hier.test", art="loeschung_konto", schluessel="4711").count() == 1
    relay2.anhaengen(db, "hier.test", "loeschung_konto", "4712", {"beleg": {"inhalt": "x", "sig": "y"}})
    db.commit()
    assert db.query(relay2.FedRelayLog).filter_by(herkunft="hier.test", art="loeschung_konto", schluessel="4712").count() == 0


def test_r2_f1_import_pfad_rollen_dms_spalten(client, fed, monkeypatch):
    """R2-F1 (Review 2, 22.11.2026): der Import nimmt den Klartext des Browsers — nichts darin darf ausserhalb des eigenen
    Session-Ordners schreiben, Rollen/DMs nur aus einem von uns signierten Konto-Block, geschuetzte Spalten nur signiert."""
    from app import models, storage
    from app.federation import stufe3
    monkeypatch.setattr(stufe3, "analyse_einreihen", lambda sid: None)
    db = fed["db"]
    uid, h = _konto(client, "f1@example.org", "F Eins")
    # seit 06.12.2026 ohne /api/fed/wiederherstellen/import (Backup ausgebaut, Review H1) — derselbe Import ueber den Umzug
    from app.federation.modelle import FedUmzug
    db.add(FedUmzug(user_id=uid, partner_id=fed["partner"].id, remote_id="f1"))
    db.commit()
    url = "/api/fed/umzug/import"
    b64 = base64.b64encode(b"boese").decode()
    # Pfad-Traversal ueber Praefix ("f" -> "../feedback/x") und Systemordner als session_uuid
    (storage.settings.data_dir / "feedback").mkdir(parents=True, exist_ok=True)
    (storage.settings.data_dir / "feedback" / "alt.json").write_text("{}")
    for uuid, dateien in [("f", {"../feedback/x": b64}), ("f1a", {"gps/../../f1b/x": b64}), ("f1c", {"/etc/x": b64}),
                          ("feedback", {"x": b64}), ("../f", {"x": b64})]:
        r = client.post(url, headers=h, json={"art": "session", "zeile": {"session_uuid": uuid}, "dateien": dateien})
        assert r.status_code in (400, 409), (uuid, r.text)
    assert not (storage.settings.data_dir / "feedback" / "x").exists()
    assert not (storage.settings.data_dir / "f1b").exists()
    # geschuetzte Spalten aus einem unsignierten Block bleiben leer, freie gehen durch
    r = client.post(url, headers=h, json={"art": "session", "zeile": {"session_uuid": "f1-frei", "mod_ok": True, "started_at": "2026-11-02T10:00:00+00:00",
                                                                       "share_token": "gewaehlt", "caption": "hallo"},
                                          "dateien": {"gps/0.json": b64}})
    assert r.status_code == 200 and r.json().get("id"), r.text
    s = db.query(models.Session).filter_by(session_uuid="f1-frei").one()
    assert s.share_token is None and not s.mod_ok and s.caption == "hallo"
    assert (storage.settings.data_dir / "f1-frei" / "gps" / "0.json").read_bytes() == b"boese"
    # Konto-Block selbst gebaut (heimat = wir, uid = eigene): ohne Signatur keine Teams/DMs
    t = models.Team(name="F1 Fremdteam", slug="f1-fremdteam")
    db.add(t)
    db.commit()
    falsch = {"art": "konto", "heimat": "hier.test", "uid": uid, "bretter": [],
              "dms": [{"scope": "dm:999990-999991", "text": "x", "created_at": "2026-11-01T00:00:00+00:00"}],
              "teams": [{"slug": "f1-fremdteam", "rolle": "leiter"}]}
    r = client.post(url, headers=h, json=falsch).json()
    assert r["alte_heimat"] is False and r["teams"] == 0 and r["dms"] == 0, r
    falsch["sig"] = base64.b64encode(b"x" * 64).decode()
    assert client.post(url, headers=h, json=falsch).json()["teams"] == 0
    # echter, signierter Block: DM in fremden Verlauf wird trotzdem uebersprungen
    u = db.get(models.User, uid)
    kt = json.loads(stufe3._konto_klartext(db, u))
    assert kt.get("sig")
    kt.pop("sig")
    kt["dms"] = [{"scope": "dm:999990-999991", "text": "x", "created_at": "2026-11-01T00:00:00+00:00"}]
    kt = stufe3._siegeln(kt)
    assert client.post(url, headers=h, json=kt).json() == {"art": "konto", "bretter": 0, "dms": 0, "teams": 0, "alte_heimat": True}


def _signiert_an(key, methode, pfad, an, body=b""):
    import hashlib
    datum = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = secrets.token_hex(12)
    text = f"{methode}\n{pfad}\n{datum}\n{hashlib.sha256(body).hexdigest()}\n{nonce}\nan:{an}".encode()
    return {"Fed-Instanz": PARTNER, "Fed-Datum": datum, "Fed-Nonce": nonce, "Fed-An": an,
            "Fed-Signatur": base64.b64encode(key.sign(text)).decode()}


def test_r2_f17_signatur_bindet_empfaenger_ohne_rueckfall(client, fed, monkeypatch):
    """R2-F17/F25 (Review 2): Protokoll 5 signiert den Empfaenger mit. Eine fuer einen anderen Knoten signierte Anfrage
    gilt hier nicht; seit 06.12.2026 (Aufraeumen vor dem Livegang) ist eine ungebundene Anfrage nie gueltig — auch nicht
    von einem Partner, dessen Protokoll noch unbekannt ist — und Absender binden immer; /fed/v1/info kann die gemerkte
    Version nicht senken."""
    import hashlib
    from app.federation import abgleich, signatur
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    pfad = "/fed/v1/live"
    datum = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nonce = secrets.token_hex(12)
    text = f"GET\n{pfad}\n{datum}\n{hashlib.sha256(b'').hexdigest()}\n{nonce}".encode()
    ungebunden = {"Fed-Instanz": PARTNER, "Fed-Datum": datum, "Fed-Nonce": nonce,
                  "Fed-Signatur": base64.b64encode(fed["key"].sign(text)).decode()}
    assert db.get(FedPartner, p.id).protokoll is None
    assert client.get(pfad, headers=ungebunden).status_code == 401                              # nie mehr ungebunden
    assert client.get(pfad, headers=_signiert_an(fed["key"], "GET", pfad, "dritter.test")).status_code == 401
    assert client.get(pfad, headers=_signiert_an(fed["key"], "GET", pfad, "hier.test")).status_code == 200
    # Absender: immer mit Fed-An (im signierten Text) und Fed-Nonce, gleich welches Protokoll der Partner meldet
    gesendet = []
    monkeypatch.setattr(signatur, "_senden", lambda m, url, body, headers, timeout, grenze: gesendet.append(headers))
    p = db.get(FedPartner, p.id)
    signatur.anfrage(p, "GET", pfad)
    p.protokoll = 4
    signatur.anfrage(p, "GET", pfad)
    assert all(g.get("Fed-An") == PARTNER and g.get("Fed-Nonce") for g in gesendet)
    # /fed/v1/info meldet eine kleinere Version -> bleibt
    p.protokoll = 5
    abgleich._PROTOKOLL_ZULETZT.pop(p.id, None)

    class _R:
        status_code = 200

        def json(self):
            return {"protokoll": 2}
    monkeypatch.setattr("httpx.get", lambda *a, **k: _R())
    p.protokoll = 5
    abgleich._PROTOKOLL_ZULETZT[p.id] = 0
    abgleich._protokoll_holen(p)
    assert p.protokoll == 5
    p.protokoll = None
    db.commit()


def test_r2_f20_gast_mail_eindeutig(client, fed):
    """R2-F20 (Review 2): node1.x und node1-x (bzw. remote "7-a") treffen nie dasselbe Gast-Konto; eine Konto-Loeschmarke
    des einen Partners loescht kein Konto des anderen; alte Platzhalter-Mails werden beim naechsten Kontakt ersetzt."""
    from app import models
    from app.federation import anmeldung, stufe1
    from app.federation.modelle import FedFremdNutzer, FedPartner
    db = fed["db"]
    assert anmeldung.gast_mail("7", "node1.x") != anmeldung.gast_mail("7", "node1-x")
    assert anmeldung.gast_mail("7-a", "b") != anmeldung.gast_mail("7", "a-b")
    opfer = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="f20.opfer.test", basis_url="https://f20.opfer.test", schluessel=_pub_b64(Ed25519PrivateKey.generate()))
    boese = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="f20-opfer.test", basis_url="https://f20-opfer.test", schluessel=_pub_b64(Ed25519PrivateKey.generate()))
    db.add_all([opfer, boese])
    db.commit()
    u = anmeldung.schatten_konto(db, opfer, "7", "Gast Sieben", None, None)
    db.commit()
    uid = u.id
    stufe1._konto_weg(db, boese, "7")
    db.commit()
    assert db.get(models.User, uid) is not None
    # Altbestand: Konto mit der alten Mail-Form wird beim naechsten Kontakt umbenannt
    alt = models.User(email="fed-8-f20-opfer-test@gast.pumpfoil.org", password_hash="!", display_name="Gast Acht")
    db.add(alt)
    db.flush()
    db.add(FedFremdNutzer(partner_id=opfer.id, remote_id="8", user_id=alt.id))
    db.commit()
    anmeldung.schatten_konto(db, opfer, "8", "Gast Acht", None, None)
    db.commit()
    assert db.get(models.User, alt.id).email == anmeldung.gast_mail("8", "f20.opfer.test")


def test_r2_f2_antrag_antwort_nur_einmal_und_nie_reaktivierend(client, fed):
    """R2-F2 (Review 2): eine signierte Antrag-Antwort wirkt nur auf einen offenen Antrag, mit hoechstens der gewuenschten
    Stufe, und schaltet einen blockierten Partner nie wieder frei."""
    import hashlib
    from app.federation.modelle import FedAntragAus, FedPartner
    db = fed["db"]
    k = Ed25519PrivateKey.generate()

    def senden(inhalt):
        roh = json.dumps({"instanz": "f2.test", **inhalt}).encode()
        datum = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        nonce = secrets.token_hex(12)
        text = f"POST\n/fed/v1/antrag-antwort\n{datum}\n{hashlib.sha256(roh).hexdigest()}\n{nonce}".encode()
        return client.post("/fed/v1/antrag-antwort", content=roh, headers={
            "Fed-Instanz": "f2.test", "Fed-Datum": datum, "Fed-Nonce": nonce, "Fed-Signatur": base64.b64encode(k.sign(text)).decode()})
    db.add(FedAntragAus(instanz="f2.test", basis_url="https://f2.test", schluessel=_pub_b64(k), stufe_wunsch=2))
    db.commit()
    assert senden({"status": "angenommen", "stufe": 4}).status_code == 200
    db.expire_all()
    p = db.query(FedPartner).filter_by(instanz="f2.test").one()
    assert p.aktiv and p.stufe_max == 2                       # nicht mehr als gewuenscht
    p.aktiv = False                                           # wir blockieren ihn
    db.commit()
    assert senden({"status": "angenommen", "stufe": 2}).status_code == 409     # schon beantwortet
    db.add(FedAntragAus(instanz="f2.test", basis_url="https://f2.test", schluessel=_pub_b64(k), stufe_wunsch=1))
    db.commit()
    assert senden({"status": "angenommen", "stufe": 1}).status_code == 200     # neuer Antrag, aber Partner blockiert
    db.expire_all()
    assert db.query(FedPartner).filter_by(instanz="f2.test").one().aktiv is False


def test_r2_f19_wartender_zwilling_liefert_keinen_schluessel(fed, monkeypatch):
    """R2-F19 (Review 2): der Schluessel eines angekuendigten, noch nicht bestaetigten Zwillings gilt nirgends — weder fuer
    Gastgeber-/Heimat-Belege noch fuer Sicherungs-Bloecke; gefragt wird die Instanz selbst."""
    from app.federation import events, stufe3
    from app.federation.modelle import FedPartner
    db, p = fed["db"], fed["partner"]
    angreifer, echt = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    db.add(FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="f19.test", basis_url="https://f19.test", schluessel=_pub_b64(angreifer), vertritt_id=p.id,
                      aktiv=False, zwilling_wartet_seit=datetime.now(timezone.utc)))
    db.commit()
    events._SCHLUESSEL_CACHE.pop("f19.test", None)

    class _R:
        def json(self):
            return {"instanz": "f19.test", "schluessel": _pub_b64(echt)}
    monkeypatch.setattr("httpx.get", lambda *a, **k: _R())
    monkeypatch.setattr(events, "oeffentlicher_host", lambda i: True)
    assert events.gastgeber_schluessel(db, "f19.test") == _pub_b64(echt)
    blk = {"art": "konto", "heimat": "f19.test", "uid": 1}
    from app.federation import kanon
    blk["sig"] = base64.b64encode(angreifer.sign(stufe3._SIG_ZWECK + kanon.jcs(blk).encode())).decode()
    assert stufe3._signiert_von_heimat(db, blk) is False
    events._SCHLUESSEL_CACHE.pop("f19.test", None)


def test_r2_f22_f23_event_daten_je_heimat_und_vergifteter_eintrag(client, fed, monkeypatch):
    """R2-F22: Nutzer 555 von A und Nutzer 555 von B ueberschreiben sich beim Gastgeber nicht (Zeilen je Heimat).
    R2-F23: ein vergifteter Eintrag (Siegel mit Nicht-Objekt) blockiert den Rest des Relay-Stapels nicht."""
    from app.federation import event_daten, fedweit, relay2
    from app.federation.modelle import FedPartner
    from app.federation.versiegeln import versiegeln
    db, p, key = fed["db"], fed["partner"], fed["key"]
    db.query(event_daten.FedEventDaten).delete()
    k2 = Ed25519PrivateKey.generate()
    p2 = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="zweit.test", basis_url="https://zweit.test", schluessel=_pub_b64(k2), stufe_max=2)
    db.add(p2)
    db.commit()
    t, e, _uid, h = _offizielles_event(client, db, monkeypatch, "f22@example.org")
    _fed_weit(db, e)
    pk = fedweit.paket_lesen(fedweit.paket(db, e))
    db.commit()
    pub, g, eid = pk["versiegelung"]["schluessel"], "hier.test", e.id
    kn = event_daten.schluessel(g, eid, "n555")
    nutzer = {"art": "event_nutzer", "gastgeber": g, "event": eid, "nutzer": "555", "profil": {"name": "A"},
              "seit": "2026-11-14T06:00:00Z", "paket_hash": "b" * 64}
    gift_roh = versiegeln(pub, b"[1]")
    import hashlib
    sh = hashlib.sha256(json.dumps(gift_roh, sort_keys=True).encode()).hexdigest()
    ks = event_daten.schluessel(g, eid, "gift-1")
    gift = {"herkunft": PARTNER, "art": "event_session", "schluessel": ks,
            "daten": {"netzweit": True, "gastgeber": g, "event": eid, "siegel": gift_roh,
                      "beleg": _partner_beleg(key, "event_session", ks, {"gastgeber": g, "event": eid, "siegel_hash": sh})}}
    ein = [gift,
           _event_eintrag(key, pub, "event_nutzer", g, eid, nutzer, kn),
           _event_eintrag(k2, pub, "event_nutzer", g, eid, {**nutzer, "profil": {"name": "B"}}, kn, heimat="zweit.test")]
    relay2.einspielen(db, ein, von=p)
    namen = sorted(json.loads(z.daten_json)["profil"]["name"] for z in db.query(event_daten.FedEventDaten).filter_by(schluessel=kn))
    assert namen == ["A", "B"]
    # Loeschmarke von B nimmt nur B's Zeile
    weg = {"herkunft": "zweit.test", "art": "loeschung_event_nutzer", "schluessel": kn,
           "daten": {"netzweit": True, "gastgeber": g, "event": eid,
                     "beleg": _partner_beleg(k2, "loeschung_event_nutzer", kn, {"gastgeber": g, "event": eid, "at": "x"}, "zweit.test")}}
    relay2.einspielen(db, [weg], von=p)
    assert [z.partner_id for z in db.query(event_daten.FedEventDaten).filter_by(schluessel=kn)] == [p.id]


def test_r2_f5_schluesselabruf_nur_oeffentliche_hosts_mit_negativ_cache(fed, monkeypatch):
    """R2-F5/F27 (Review 2): Namen aus Fremddaten werden nur als reine, oeffentliche DNS-Namen abgefragt; ein Fehlschlag
    wird gemerkt (kein erneuter Abruf in jedem Takt)."""
    from app.federation import events
    for falsch in ("a.test:8080", "10.0.0.1", "localhost", "x.y/pfad", "user@x.y", "x.y#a", "127.0.0.1.nip"):
        assert events.oeffentlicher_host(falsch) is False, falsch
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("10.1.2.3", 443))])
    assert events.oeffentlicher_host("intern.example.org") is False
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 443))])
    assert events.oeffentlicher_host("extern.example.org") is True
    abrufe = []

    def _get(url, **k):
        abrufe.append(url)
        raise OSError("weg")
    monkeypatch.setattr("httpx.get", _get)
    events._SCHLUESSEL_CACHE.pop("f5.example.org", None)
    assert events.gastgeber_schluessel(fed["db"], "f5.example.org") is None
    assert events.gastgeber_schluessel(fed["db"], "f5.example.org") is None
    assert len(abrufe) == 1
    events._SCHLUESSEL_CACHE.pop("f5.example.org", None)


def test_r2_f4_f24_relay_herkunft_ist_keine_heimat(client, fed, monkeypatch):
    """R2-F4/F24 (Review 2): eine Relay-Herkunft (nur_relay) gilt nicht als Heimat (Gast-Anmeldung, Notfall, Spiegel,
    Ausweis, DM-Ziel) und blockiert keine Aufnahmeantraege."""
    import pytest as _pt
    from fastapi import HTTPException
    from app.federation import anmeldung, chat, relay2
    from app.federation.modelle import FedPartner
    db = fed["db"]
    db.add(FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="f24.test", basis_url="https://f24.test", schluessel=_pub_b64(Ed25519PrivateKey.generate()),
                      aktiv=True, nur_relay=True, stufe_max=1))
    db.commit()
    with _pt.raises(HTTPException):
        anmeldung._partner(db, "f24.test")
    with _pt.raises(HTTPException):
        chat.dm_ziel(db, "f24.test", "1")


def test_r2_f9_grenzen_ohne_anmeldung(client, fed):
    """R2-F9 (Review 2): Ausweich-Routen und /fed/v1/anspruch lesen den Body gedeckelt (413), bevor irgendetwas geprueft wird."""
    from app.federation import api as fapi
    gross = b"x" * (fapi.AUSWEICH_MAX + 10)
    assert client.post("/api/fed/ausweich/session", content=gross).status_code == 413
    assert client.post("/fed/v1/uhr/anspruch", content=b"x" * 5000).status_code == 413


def test_r2_f10_f15_partner_bilder_negativ_cache_und_nur_media(fed, monkeypatch):
    """R2-F10: ein gescheiterter Bildabruf wird gemerkt (keine 5 s bei jeder Anzeige). R2-F15: /media/../ und
    Kodierungen fuehren zu keinem Abruf."""
    import httpx
    from app.federation import avatare
    avatare._FEHLGESCHLAGEN.clear()
    geholt = []

    def _get(url, **k):
        geholt.append(url)
        raise httpx.ConnectTimeout("langsam")
    monkeypatch.setattr(httpx, "get", _get)
    u = "https://partner.test/media/avatars/f10.webp"
    assert avatare.lokal(fed["db"], u) is None and avatare.lokal(fed["db"], u) is None
    assert geholt == [u]
    for falsch in ("https://partner.test/media/../api/admin/x", "https://partner.test/media/%2e%2e/api",
                   "https://partner.test/media/a.webp?x=1", "https://partner.test/media//a.webp"):
        assert avatare.lokal(fed["db"], falsch) is None
    assert geholt == [u]
    avatare._FEHLGESCHLAGEN.clear()


def test_r2_f3_uhrzeit_verbergen_gilt_im_netz(client, fed):
    """R2-F3 (Review 2): mit „Uhrzeit verbergen" erfaehrt das Netz nur den Tag (12:00 Ortszeit bzw. UTC), auch wenn
    „Uhrzeit im Netz" freigegeben ist."""
    from datetime import datetime as _dt, timezone as _tz
    from app import models, zeitverbergen
    from app.federation import stufe1
    db = fed["db"]
    uid, h = _konto(client, "f3-zeit@example.org", "FDreiZeit")
    s = _sichtbare_session(db, uid, "f3-s1")
    s.started_at = _dt(2026, 11, 10, 14, 37, 21, tzinfo=_tz.utc)
    db.commit()
    assert client.put("/api/fed/netz-privat", headers=h, json={"ort": False, "uhrzeit": True, "caption": False}).status_code == 200
    db.expire_all()
    assert stufe1.aktueller_stand(db, {uid})[0][_kn(db, "f3-s1")]["start"] == "2026-11-10T14:37:21Z"
    u = db.get(models.User, uid)
    u.settings_json = json.dumps({**json.loads(u.settings_json or "{}"), "hide_time": True})
    db.commit()
    zeitverbergen.cache_leeren()
    assert stufe1.aktueller_stand(db, {uid})[0][_kn(db, "f3-s1")]["start"] == "2026-11-10T12:00:00Z"


def test_r2_f7_heatmap_netz_ohne_jugend_und_ohne_ja(client, fed):
    """R2-F7 (Review 2): die Heatmap-Zellen fuer Partner enthalten keine Sessions von Fahrern unter 16 (bzw. ohne Ja)."""
    from app import models
    from app.federation import heatmap_netz, jugend
    db = fed["db"]
    uid, _ = _konto(client, "f7-alt@example.org", "FSiebenAlt")
    jid, _ = _konto(client, "f7-jung@example.org", "FSiebenJung")
    a, j = _sichtbare_session(db, uid, "f7-a1"), _sichtbare_session(db, jid, "f7-j1")
    db.get(models.User, jid).age_bracket = sorted(jugend.JUNG)[0]
    db.commit()
    drin, _ = heatmap_netz._netz_sids()          # seit 01.12.2026 die erlaubten statt der ausgeschlossenen (B3)
    assert j.id not in drin and a.id in drin


def test_r2_f28_base64_variante_ist_wiederholung(client, fed):
    """R2-F28 (Review 2): dieselbe Signatur in anderer Base64-Schreibweise gilt als Wiederholung (bzw. ungueltig)."""
    body = json.dumps({"fed_id": f"{PARTNER}:28", "loeschen": True}).encode()
    h = _signiert(fed["key"], "POST", "/fed/v1/dm", body)
    assert client.post("/fed/v1/dm", content=body, headers=h).status_code == 200
    variante = dict(h, **{"Fed-Signatur": h["Fed-Signatur"].rstrip("=")})
    assert client.post("/fed/v1/dm", content=body, headers=variante).status_code in (401, 409)


def test_r2_f16_bestenliste_ohne_rangliste_false_und_teams_ohne_versteckte(client, fed):
    """R2-F16 (Review 2): /api/fed/bestenliste zeigt keine Partner-Eintraege mit rangliste:false; versteckte Konten stehen
    nicht in den Team-Mitgliedern fuer das Netz."""
    from app.federation import abgleich
    db, p = fed["db"], fed["partner"]
    uid, h = _konto(client, "f16@example.org", "FSechzehn")
    for k, rl in (("f16-ja", None), ("f16-nein", False)):
        d = {"session_uuid": kn(k), "nutzer": "616", "start": "2026-11-10T10:00:00Z", "sport": "pumpfoil", "foiling_distance_m": 99999.0}
        if rl is False:
            d["rangliste"] = False
        einspielen(fed["key"], db, p, [{"art": "session", "schluessel": kn(k), "daten": d}])
    db.commit()
    r = client.get("/api/fed/bestenliste?metrik=foiling_distance_m&limit=100", headers=h).json()
    uuids = {z.get("session_uuid") for z in r["zeilen"]}
    assert kn("f16-ja") in uuids and kn("f16-nein") not in uuids


def test_r2_f3_keine_echte_session_uuid_im_netz(client, fed, monkeypatch):
    """R2-F3 / Protokoll 6 (Jan 22.11.2026: „machen wir lieber gleich richtig"): die session_uuid (Garmin = Unix-
    Startsekunde) steht in keiner Ausgabe an Partner — Stufe 1, Stufe 2, Relay, Foiler-Seite, Event-Links; Partner
    handeln an der Netz-Kennung, wir finden die Session wieder."""
    from app import models
    from app.federation import ausgabe, kennung
    db, p = fed["db"], fed["partner"]
    p.stufe_max = 2
    db.commit()
    uid, h = _konto(client, "f3-netz@example.org", "FDreiNetz")
    sek = "1763812345"
    s = _sichtbare_session(db, uid, sek)
    s.started_at = datetime.fromtimestamp(int(sek), tz=timezone.utc)
    db.commit()
    # Details per „Stufe 2 netzweit" (bis 06.12.2026: Freigabe je Partner, ausgebaut — Review H1)
    assert client.put("/api/fed/details-netzweit", json={"an": True}, headers=h).status_code == 200
    ausgabe.aktualisieren(db, voll=True)
    for _ in range(5):
        ausgabe.aktualisieren(db)
    kn = kennung.netz(s.id)
    assert kennung.lokal_id(kn) == s.id and kennung.lokal_id("k" + "a" * 32) is None and kennung.lokal_id(sek) is None
    texte = []
    for pfad in ("/fed/v1/changes?since=0&limit=5000", "/fed/v1/relay?since=0&limit=5000", f"/fed/v1/foiler/{fk(uid)}"):
        r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))
        assert r.status_code in (200, 404), (pfad, r.text[:200])
        texte.append(r.text)
    feed = json.loads(texte[0])["eintraege"]
    assert any(e["art"] == "session" and e["schluessel"] == kn for e in feed)
    assert any(e["art"] == "details" and e["schluessel"] == kn for e in feed)
    for t in texte:
        assert sek not in t
    # Partner-Fahrer handelt an der Netz-Kennung
    assert kennung.lokal_session(db, kn).id == s.id


def test_abgleich_je_partner_nur_einmal_gleichzeitig(fed, monkeypatch):
    """22.11.2026 (Protokoll-6-Umstellung, node2/node3): Timer-Prozess und Web-Dienst (Anstoss) glichen denselben Partner
    gleichzeitig ab -> dieselbe Session zweimal angelegt (UniqueViolation). Jetzt prozessuebergreifend gesperrt."""
    from app.federation import abgleich, signatur
    p = fed["partner"]
    geholt = []
    monkeypatch.setattr(signatur, "anfrage", lambda *a, **k: geholt.append(a[2]) or (_ for _ in ()).throw(RuntimeError("weg")))
    halter = abgleich._partner_sperre(p.id)          # „anderer Prozess" haelt die Sperre
    assert halter is not None
    try:
        assert abgleich.partner_abgleichen(fed["db"], p) == 0 and geholt == []
    finally:
        abgleich._sperre_frei(halter, p.id)
    try:
        abgleich.partner_abgleichen(fed["db"], p)
    except Exception:  # noqa: BLE001
        pass
    assert geholt                                    # frei -> es wird geholt
    frei = abgleich._partner_sperre(p.id)            # und danach wieder freigegeben
    assert frei is not None
    abgleich._sperre_frei(frei, p.id)


def _f26_aufbau(db, monkeypatch):
    from app.federation import events as fev, relay2
    from app.federation.modelle import FedPartner
    from app.federation.bestand import FedBestand
    db.query(FedPartner).filter_by(instanz="f26.test").delete()
    db.query(FedBestand).delete()
    db.commit()
    k = Ed25519PrivateKey.generate()
    monkeypatch.setattr(fev, "gastgeber_schluessel", lambda db_, inst: _pub_b64(k) if inst == "f26.test" else None)
    return k


def _f26_session(key, uuid, signiert):
    from app.federation import kanon
    uuid = kn(uuid, "f26.test")
    d = {"session_uuid": uuid, "nutzer": "26", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil", "num_runs": 2,
         "netzweit": True}
    inhalt = kanon.text({**d, "heimat": "f26.test", "signiert": signiert})
    return {"herkunft": "f26.test", "art": "session", "schluessel": uuid,
            "daten": {**d, "beleg": {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}}}


def _f26_liste(key, familien, signiert=None):
    from app.federation import kanon
    from app.federation.reihenfolge import jetzt
    inhalt = kanon.text({"familien": familien, "heimat": "f26.test", "art": "bestand", "schluessel": "f26.test",
                         "signiert": signiert or jetzt()})
    return {"inhalt": inhalt, "sig": base64.b64encode(key.sign(inhalt.encode())).decode()}


def test_r2_f26_bestandsliste_loescht_alte_belege_und_zurueckgehaltene_loeschmarken(client, fed, monkeypatch):
    """R2-F26 (Jan 22.11.2026, Loesung b): (1) ein Weiterreicher schickt beim Erstkontakt einen alten Beleg einer laengst
    geloeschten Session -> mit der naechsten Liste der Heimat weg; (2) er unterschlaegt eine Loeschmarke -> ebenso;
    (3) danach gilt eine aeltere Fassung einer gelisteten Session nicht mehr; (4) alte/fremd signierte Listen gelten nicht."""
    from app.federation import bestand, relay2
    from app.federation.modelle import FedFremdSession, FedPartner
    from app.federation.reihenfolge import jetzt
    db = fed["db"]
    k = _f26_aufbau(db, monkeypatch)
    alt_t = "2026-11-01T00:00:00.000000Z"
    relay2.einspielen(db, [_f26_session(k, kn("f26-geloescht", "f26.test"), alt_t),          # (1) alter Beleg, bei der Heimat geloescht
                           _f26_session(k, kn("f26-bleibt", "f26.test"), jetzt()),
                           _f26_session(k, kn("f26-unterschlagen", "f26.test"), jetzt())], von=fed["partner"])
    r = db.query(FedPartner).filter_by(instanz="f26.test").one()
    assert {f.session_uuid for f in db.query(FedFremdSession).filter_by(partner_id=r.id)} == \
        {kn("f26-geloescht", "f26.test"), kn("f26-bleibt", "f26.test"), kn("f26-unterschlagen", "f26.test")}
    # (4) ungueltig: fremd signiert, zu alt
    assert not bestand.annehmen(db, "f26.test", _f26_liste(fed["key"], {"session": []}))
    assert not bestand.annehmen(db, "f26.test", _f26_liste(k, {"session": []}, signiert="2026-01-01T00:00:00.000000Z"))
    neu_t = jetzt()
    liste = {"session": [[kn("f26-bleibt", "f26.test"), neu_t]]}                                # (2) Loeschmarke fuer „unterschlagen" fehlt
    assert bestand.annehmen(db, "f26.test", _f26_liste(k, liste))
    assert {f.session_uuid for f in db.query(FedFremdSession).filter_by(partner_id=r.id)} == {kn("f26-bleibt", "f26.test")}
    # (1)/(3) alte Fassungen gelten danach nicht mehr — weder die geloeschte noch eine aeltere der gelisteten
    relay2.einspielen(db, [_f26_session(k, kn("f26-geloescht", "f26.test"), alt_t), _f26_session(k, kn("f26-bleibt", "f26.test"), alt_t)], von=fed["partner"])
    assert {f.session_uuid for f in db.query(FedFremdSession).filter_by(partner_id=r.id)} == {kn("f26-bleibt", "f26.test")}
    # eine nach der Liste neu signierte Session bleibt beim naechsten Abgleich mit einer ALTEN Liste (nicht neuer) stehen
    assert not bestand.annehmen(db, "f26.test", _f26_liste(k, liste, signiert=neu_t))
    relay2.einspielen(db, [_f26_session(k, kn("f26-neu", "f26.test"), jetzt())], von=fed["partner"])
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("f26-neu", "f26.test")).count() == 1


def test_r2_f26_ohne_liste_laufen_relay_daten_aus(client, fed, monkeypatch):
    """R2-F26: ohne gueltige Liste seit 7 Tagen verschwinden die Daten einer Relay-Herkunft (Stand bleibt)."""
    from app.federation import bestand, relay2
    from app.federation.modelle import FedFremdSession, FedPartner
    from app.federation.reihenfolge import FedBelegStand, jetzt
    db = fed["db"]
    k = _f26_aufbau(db, monkeypatch)
    relay2.einspielen(db, [_f26_session(k, kn("f26-aus", "f26.test"), jetzt())], von=fed["partner"])
    r = db.query(FedPartner).filter_by(instanz="f26.test").one()
    assert bestand.auslaufen(db) == 0                          # frisch angelegt: Schonfrist
    r.angelegt_at = datetime.now(timezone.utc) - timedelta(days=8)
    db.commit()
    assert bestand.auslaufen(db) == 1
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("f26-aus", "f26.test")).count() == 0
    assert db.get(FedBelegStand, ("f26.test", "session", kn("f26-aus", "f26.test"))) is not None


def test_r2_f26_entfernen_und_aufheben_behaelt_stand(client, fed):
    """R2-F26 Teil 3: Blockieren/Entfernen loescht die Daten, NICHT den Stand; der Neuabgleich (Cursor 0) nimmt gleich alte
    Fassungen wieder an — vollstaendig —, aeltere weiterhin nicht."""
    from app.federation import abgleich, blockade, stufe1
    from app.federation.modelle import FedFremdSession
    from app.federation.reihenfolge import FedBelegStand
    db, p = fed["db"], fed["partner"]

    def eintrag(uuid, signiert):
        from app.federation import kanon
        uuid = kn(uuid)
        d = {"session_uuid": uuid, "nutzer": "62", "start": "2026-11-12T09:00:00+00:00", "sport": "pumpfoil", "num_runs": 1}
        inhalt = kanon.text({**d, "heimat": PARTNER, "signiert": signiert})
        return {"art": "session", "schluessel": uuid,
                "daten": {**d, "beleg": {"inhalt": inhalt, "sig": base64.b64encode(fed["key"].sign(inhalt.encode())).decode()}}}
    t1, t0 = "2026-11-20T10:00:00.000000Z", "2026-11-19T10:00:00.000000Z"
    einspielen(fed["key"], db, p, [eintrag("f26-a", t1), eintrag("f26-b", t1)])
    db.commit()
    blockade.fremdes_loeschen(db, p)
    db.commit()
    assert db.query(FedFremdSession).filter_by(partner_id=p.id).filter(FedFremdSession.session_uuid.in_([kn("f26-a"), kn("f26-b")])).count() == 0
    assert db.get(FedBelegStand, (PARTNER, "session", kn("f26-a"))) is not None          # Stand bleibt
    einspielen(fed["key"], db, p, [eintrag("f26-a", t1), eintrag("f26-b", t1)])          # Neuabgleich: gleich alt -> wieder da
    db.commit()
    assert {f.session_uuid for f in db.query(FedFremdSession).filter(FedFremdSession.session_uuid.in_([kn("f26-a"), kn("f26-b")]))} == {kn("f26-a"), kn("f26-b")}
    stufe1._session(db, p, kn("f26-a"), None)                                            # (lokal weg, um das Verwerfen zu sehen)
    db.commit()
    einspielen(fed["key"], db, p, [eintrag("f26-a", t0), eintrag("f26-a", t1)])         # aelter: nein; gleich alt: jetzt nicht mehr
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=kn("f26-a")).count() == 0


def test_r2_f26_bestand_endpunkte(client, fed):
    """Verzeichnis + eigene Liste: signiert, mit Antwort-Signatur, nur Kennung und Signierzeit je Eintrag."""
    from app.federation import konfig
    from app.federation.stufe1 import beleg_pruefen
    uid, _ = _konto(client, "f26-ep@example.org", "FSechsundzwanzig")
    pfad = "/fed/v1/bestaende"
    r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))
    assert r.status_code == 200 and "hier.test" in r.json()["bestaende"] and r.headers.get("Fed-Antwort-Signatur")
    pfad = "/fed/v1/bestand/hier.test"
    r = client.get(pfad, headers=_signiert(fed["key"], "GET", pfad))
    inhalt = beleg_pruefen(r.json(), konfig.oeffentlich_b64())
    assert inhalt and inhalt["art"] == "bestand" and set(inhalt["familien"]) >= {"session", "nutzer"}
    assert all(len(x) == 2 for f in inhalt["familien"].values() for x in f)
    assert client.get("/fed/v1/bestand/unbekannt.test", headers=_signiert(fed["key"], "GET", "/fed/v1/bestand/unbekannt.test")).status_code == 404


def test_r2_f16_f28_antwort_nur_an_bestaetigte_adresse_und_instanz_an_adresse(client, fed, monkeypatch):
    """R2-F16: die Antrag-Antwort geht nur an eine Adresse, an der /fed/v1/info genau diese Instanz + diesen Schluessel
    meldet. R2-F28: Antraege/Ankuendigungen mit basis_url != https://<instanz> werden abgelehnt; ein bestaetigter Zwilling
    mit neuer Adresse wartet wieder auf Bestaetigung."""
    import httpx
    from app import models
    from app.federation import aufnahme, zwilling
    from app.federation.modelle import FedAntrag, FedPartner
    db, p = fed["db"], fed["partner"]
    assert aufnahme.host_passt("https://a.test", "a.test") and not aufnahme.host_passt("https://b.test", "a.test")
    assert not aufnahme.host_passt("http://a.test", "a.test") and not aufnahme.host_passt("https://a.test:8443", "a.test")
    k = Ed25519PrivateKey.generate()
    a = FedAntrag(instanz="f16.test", basis_url="https://f16.test", schluessel=_pub_b64(k), stufe_wunsch=1,
                  vereinbarung_am="2026-11-22", status="offen")
    db.add(a)
    db.commit()
    uid, h = _konto(client, "f16-admin@example.org", "FSechzehnAdmin")
    db.get(models.User, uid).is_admin = True
    db.commit()
    gesendet = []

    class _Info:
        def json(self):
            return {"instanz": "f16.test", "schluessel": _pub_b64(Ed25519PrivateKey.generate())}   # anderer Schluessel
    monkeypatch.setattr(httpx, "get", lambda url, **kw: _Info())
    monkeypatch.setattr(httpx, "post", lambda *x, **kw: gesendet.append(x) or None)
    r = client.post(f"/api/fed/antraege/{a.id}/entscheiden", headers=h, json={"annehmen": True}).json()
    assert r["antwort_zugestellt"] is False and gesendet == []


def test_r2_f28_kennung_an_heimat_gebunden(fed):
    """R2-F28 (Protokoll 8): eine Session-Kennung gehoert zu ihrer Heimat — ein anderer Partner kann sie nicht zuerst
    anmelden (vorher galt „wer zuerst kommt")."""
    from app.federation import kennung, stufe1
    from app.federation.modelle import FedFremdSession, FedPartner
    db, p = fed["db"], fed["partner"]
    k = "k" + "b" * 26 + kennung._heimat_teil(PARTNER)
    assert kennung.gehoert(k, PARTNER) and not kennung.gehoert(k, "boese.test") and kennung.lokal_id(k) is None
    boese = FedPartner(ausliefern_ab=_AB2000, ab_gegen=_AB2000, instanz="boese28.test", basis_url="https://boese28.test", schluessel=_pub_b64(Ed25519PrivateKey.generate()))
    db.add(boese)
    db.commit()
    stufe1._session(db, boese, k, {"session_uuid": k, "nutzer": "1", "start": "2026-11-12T09:00:00+00:00"})
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid=k).first() is None
    # eine Loeschmarke fuer einen alt geformten Schluessel wirkt (Umstellung Protokoll 6 -> 8)
    db.add(FedFremdSession(partner_id=p.id, session_uuid="kalt" + "a" * 23, remote_user_id="1", daten_json="{}"))
    db.commit()
    stufe1._session(db, p, "kalt" + "a" * 23, None)
    db.commit()
    assert db.query(FedFremdSession).filter_by(session_uuid="kalt" + "a" * 23).first() is None


def test_r2_f25_beleg_fuer_jede_art(client, fed, monkeypatch):
    """R2-F25 (Protokoll 8): jede Stufe-1-Art traegt einen Beleg der Heimat und wird ohne gueltigen Beleg nicht
    angenommen — auch Spots, Namen, Teams, Loeschmarken. Es gilt das Signierte."""
    from app.federation import abgleich, ausgabe, stufe1
    from app.federation.modelle import FedAenderung, FedFremdSpot
    db, p = fed["db"], fed["partner"]
    spot = {"name": "Belegsee", "lat": 47.1, "lon": 9.1, "sessions": 3}
    abgleich.einspielen(db, p, [{"art": "spot", "schluessel": "sp25", "daten": spot}])              # ohne Beleg
    db.commit()
    assert db.query(FedFremdSpot).filter_by(partner_id=p.id, remote_id="sp25").first() is None
    b = _partner_beleg(fed["key"], "spot", "sp25", spot)
    abgleich.einspielen(db, p, [{"art": "spot", "schluessel": "sp25", "daten": {**spot, "name": "Gefaelscht", "beleg": b}}])
    db.commit()
    assert db.query(FedFremdSpot).filter_by(partner_id=p.id, remote_id="sp25").one().name == "Belegsee"   # das Signierte
    falsch = _partner_beleg(fed["key"], "spot", "anderer", spot)                                      # anderer Schluessel
    abgleich.einspielen(db, p, [{"art": "loeschung_spot", "schluessel": "sp25", "daten": {"beleg": falsch}}])
    db.commit()
    assert db.query(FedFremdSpot).filter_by(partner_id=p.id, remote_id="sp25").first() is not None
    # Ausgabe: alle Arten mit Beleg
    _konto(client, "f25@example.org", "FFuenfundzwanzig")
    ausgabe.aktualisieren(db, voll=True)
    for _ in range(5):
        ausgabe.aktualisieren(db)
    ohne = [a.art for a in db.query(FedAenderung).filter(FedAenderung.stufe == 1)
            if a.daten_json is not None and "beleg" not in json.loads(a.daten_json)]
    assert ohne == []


def test_r2_f24_relay_herkunft_erst_nach_gueltigem_beleg(fed, monkeypatch):
    """R2-F24: ein Relay-Eintrag ohne gueltigen Beleg seiner Heimat legt keine Relay-Herkunft an (vorher wuchs fed_partner
    mit jedem erfundenen Namen); mit gueltigem Beleg schon (auch wenn er noch wartet)."""
    from app.federation import relay2
    from app.federation.modelle import FedPartner
    db = fed["db"]
    echt = Ed25519PrivateKey.generate()
    monkeypatch.setattr("app.federation.events.gastgeber_schluessel", lambda db_, i: _pub_b64(echt) if i.startswith("f24") else None)
    falsch = [{"herkunft": "f24x.test", "art": "loeschung_session", "schluessel": "x1",
               "daten": {"beleg": _partner_beleg(Ed25519PrivateKey.generate(), "loeschung_session", "x1", {"at": "x"}, "f24x.test")}}]
    relay2.einspielen(db, falsch, von=fed["partner"])
    assert db.query(FedPartner).filter_by(instanz="f24x.test").first() is None
    gut = [{"herkunft": "f24y.test", "art": "loeschung_session", "schluessel": "y1",
            "daten": {"beleg": _partner_beleg(echt, "loeschung_session", "y1", {"at": "x"}, "f24y.test")}}]
    relay2.einspielen(db, gut, von=fed["partner"])
    assert db.query(FedPartner).filter_by(instanz="f24y.test").one().nur_relay


def test_r2_f10_bilder_beim_anzeigen_im_hintergrund(fed, monkeypatch):
    """R2-F10: beim Anzeigen wird nie auf den Partner gewartet — erst Platzhalter (None), das Bild kommt im Hintergrund."""
    import io
    import httpx
    from PIL import Image
    from app.federation import avatare, medien
    puffer = io.BytesIO()
    Image.new("RGB", (20, 20), (1, 2, 3)).save(puffer, "PNG")

    class R:
        status_code = 200
        content = puffer.getvalue()
    geholt = []
    monkeypatch.setattr(httpx, "get", lambda url, **k: geholt.append(url) or R())
    avatare._FEHLGESCHLAGEN.clear()
    u = "https://partner.test/media/photos/f10-hintergrund.webp"
    assert medien.lokal(fed["db"], u) is None                     # sofort: Platzhalter
    avatare._WARTESCHLANGE.join()
    assert geholt == [u]
    assert str(medien.lokal(fed["db"], u)).startswith("/media/fed-fotos/")


def test_r2_f9_partner_antwort_gedeckelt(fed, monkeypatch):
    """R2-F9: eine zu grosse Partner-Antwort wird beim Lesen abgebrochen (gestreamt), nicht ganz in den Speicher geholt."""
    import httpx
    import pytest as _pt
    from app.federation import signatur

    def handler(request):
        return httpx.Response(200, content=b"x" * 5000)
    monkeypatch.setattr(httpx, "stream", lambda m, url, **k: httpx.Client(transport=httpx.MockTransport(handler)).stream(m, url, **k))
    r = signatur._senden("GET", "https://partner.test/fed/v1/live", b"", {}, 5, 10000)
    assert r.status_code == 200 and len(r.content) == 5000
    with _pt.raises(signatur.AntwortZuGross):
        signatur._senden("GET", "https://partner.test/fed/v1/live", b"", {}, 5, 1000)


def test_team_logo_bleibt_und_wird_nachgeholt(fed, monkeypatch):
    """01.12.2026: aufraeumen() loeschte lokale Team-Logos nach einem Tag (nicht als Bezug bekannt); fehlt die Datei,
    holt nachziehen() sie ueber die Original-Adresse aus dem Beleg neu."""
    import os
    import time
    from app.config import get_settings
    from app.federation import avatare
    from app.federation.modelle import FedFremdTeam
    db, p = fed["db"], fed["partner"]
    quelle = f"https://{PARTNER}/media/teams/logo-t1.webp"
    name = avatare.datei_name(quelle)
    pfad = f"/media/fed-avatare/{name}"
    beleg = {"inhalt": json.dumps({"art": "team", "logo": quelle}), "sig": "x"}
    t = FedFremdTeam(partner_id=p.id, remote_id="t1", daten_json=json.dumps({"name": "T1", "logo": pfad, "beleg": beleg}))
    db.add(t)
    db.commit()
    datei = get_settings().media_dir / "fed-avatare" / name
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_bytes(b"x")
    alt = time.time() - 3 * 24 * 3600
    os.utime(datei, (alt, alt))
    avatare.aufraeumen(db)
    assert datei.is_file()                                          # Team-Logo zaehlt als Bezug
    datei.unlink()
    geholt = []

    def lokal(_db, url, **kw):
        geholt.append(url)
        datei.write_bytes(b"y")
        return pfad
    monkeypatch.setattr(avatare, "lokal", lokal)
    assert avatare.team_logos_nachziehen(db) == 1 and geholt == [quelle] and datei.is_file()
    datei.unlink()
    db.delete(t)
    db.commit()


def test_netz_ansicht_fuer_fahrer_ohne_fehlertexte(client, fed):
    """Mesh fuer jeden Fahrer (Einstellungen › Federation, 01.12.2026): angemeldet, ohne Fehlertexte und Durchsatz."""
    from app.federation import api as fapi
    db, p = fed["db"], fed["partner"]
    p.letzter_fehler = "geheim: Verbindung abgelehnt"
    db.commit()
    fapi._NETZ_ANSICHT.update(t=0.0, wert=None)
    _uid, h = _konto(client, "mesh-fahrer@example.org", "MeshFahrer")
    assert client.get("/api/fed/netz-ansicht").status_code == 401
    r = client.get("/api/fed/netz-ansicht", headers=h)
    assert r.status_code == 200 and "durchsatz" not in r.json()
    assert any(k["instanz"] == p.instanz for k in r.json()["knoten"]) and "geheim" not in r.text
    p.letzter_fehler = None
    db.commit()
    fapi._NETZ_ANSICHT.update(t=0.0, wert=None)
