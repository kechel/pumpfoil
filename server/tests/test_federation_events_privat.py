"""Review 01.12.2026, Teil B/E (Events): B1 knoten-lokale Events bleiben auf dem Knoten, federationsweite Bestenlisten nur
mit Einwilligung; B2 Event-Daten nach Netz-Privatsphaere; B12 Team-Events an Gast-Heimaten nur mit Einwilligung; Rest
aus Runde 1 (erneutes Stufe-2-Ja nach auto_beenden, Melde-Frist mit der echten Wartezeit)."""
import base64
import json
from datetime import datetime, timedelta, timezone

import pytest

from fed_hilfe import PARTNER, _konto, _signiert, fed  # noqa: F401
from test_federation import _event_eintrag, _event_klar, _partner_paket  # Hilfen (keine Tests)


_ANGELEGT: dict[str, list[int]] = {"sessions": [], "events": []}


@pytest.fixture(autouse=True)
def _aufraeumen():
    """Die Test-DB bleibt ueber den ganzen Lauf bestehen: eigene Sessions entfernen und eigene Events als geloescht
    markieren — sonst zaehlen sie in knoten-globalen Events und Event-Listen anderer Tests mit."""
    yield
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        if _ANGELEGT["sessions"]:
            db.query(models.AnalysisResult).filter(models.AnalysisResult.session_id.in_(_ANGELEGT["sessions"])).delete()
            db.query(models.Session).filter(models.Session.id.in_(_ANGELEGT["sessions"])).delete()
        if _ANGELEGT["events"]:
            for e in db.query(models.TeamEvent).filter(models.TeamEvent.id.in_(_ANGELEGT["events"])):
                e.geloescht_am = datetime.now(timezone.utc)
        db.commit()
    finally:
        _ANGELEGT["sessions"].clear()
        _ANGELEGT["events"].clear()
        db.close()


@pytest.fixture
def ohne_ja_echt(monkeypatch):
    """Die echte Regel „ohne Ja geht nichts raus" (vor `fed` anfordern — das Fixture schaltet sie sonst ab)."""
    from app.federation import jugend
    monkeypatch.setattr(jugend, "_echt_ohne_ja", True, raising=False)


def _offiziell(client, db, monkeypatch, mail, fed_weit=True, grace_min=240, start=None, ende=None):
    from app import models
    from app.federation.modelle import FedEventEinstellung, FedPartner
    jetzt = datetime.now(timezone.utc)
    uid, h = _konto(client, mail, mail.split("@")[0][:20])
    slug = client.post("/api/teams", headers=h, json={"name": "Offiziell " + mail[:10]}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    e = models.TeamEvent(team_id=t.id, titel="Privat-Event", start=start or jetzt - timedelta(days=1),
                         ende=ende or jetzt + timedelta(days=1), zeitzone="Europe/Berlin",
                         tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False,
                                                  "nur_brett": False, "foil_band": "all"}]),
                         summen_json=json.dumps(["sessions", "distance_m", "aktive"]), global_event=True)
    db.add(e)
    db.commit()
    _ANGELEGT["events"].append(e.id)
    if fed_weit:
        db.add(FedEventEinstellung(event_id=e.id, fed_weit=True, grace_min=grace_min, name_bleibt=False, einsprueche=False,
                                   echte_spur_top=0, fassung=0))
        for p in db.query(FedPartner).filter(FedPartner.nur_relay.isnot(True)):
            p.stufe_max = max(p.stufe_max or 1, 2)
        db.commit()
    return t, e, uid, h


def _session(db, uid, uuid, wert, start, dauer_min=30, segs=None, detection="model", hz=25):
    """Community-sichtbare Session mit Wert (Bestweite) und Ort."""
    from app import models
    s = models.Session(user_id=uid, session_uuid=uuid, started_at=start, ended_at=start + timedelta(minutes=dauer_min),
                       is_pumpfoil=True, status="analyzed", sport_class="pumpfoil", place_name="Heimsee",
                       place_lat=47.12345, place_lon=9.54321, accel_hz=hz)
    db.add(s)
    db.flush()
    db.add(models.AnalysisResult(session_id=s.id, algo_version="t", num_runs=len(segs or []) or 3, foiling_distance_m=wert * 2,
                                 best_distance_m=wert, detection=detection, segments_json=json.dumps(segs or [])))
    db.commit()
    _ANGELEGT["sessions"].append(s.id)
    return s


def _ja(client, h):
    assert client.put("/api/fed/global", headers=h, json={"fed_global": True}).status_code == 200


def _an(db, uid, eid, gastgeber="hier.test"):
    """Teilnahme „an" direkt in die Tabelle (Altbestand/Umgehung — der Weg ueber die API ist gesperrt)."""
    from app.federation.modelle import FedEventTeilnahme
    db.add(FedEventTeilnahme(user_id=uid, gastgeber=gastgeber, event_id=eid, wert="an", zeit=datetime.now(timezone.utc)))
    db.commit()


# ------------------------------------------------------------------ B1
def test_b1_fedweit_bestenliste_nur_eingewilligte_mit_netzprivat(ohne_ja_echt, client, fed, monkeypatch):
    """Federationsweites Event: in Bestenliste und Export nur eigene Fahrer mit Ja (Stufe >= 1), nie unter 16 — auch wenn
    ein Eintrag „an" in der Tabelle steht. Exportierte Zeilen tragen die Netz-Privatsphaere (Ort aus -> kein Spot, Startzeit
    aus -> volle Stunde). Unter 16 kann auch beim eigenen Event nicht mitmachen."""
    from app import models, teams as T
    db = fed["db"]
    t, e, _, _ = _offiziell(client, db, monkeypatch, "b1-leit@example.org")
    beginn = (datetime.now(timezone.utc) - timedelta(hours=3)).replace(minute=37, second=0, microsecond=0)
    ja, hja = _konto(client, "b1-ja@example.org", "BEinsJa")
    ohne, hohne = _konto(client, "b1-ohne@example.org", "BEinsOhne")
    jung, hjung = _konto(client, "b1-jung@example.org", "BEinsJung")
    _ja(client, hja)
    _ja(client, hjung)                                       # Ja vor der Altersangabe
    db.get(models.User, jung).age_bracket = "13-15"
    db.commit()
    pfad = f"/api/fed/event/hier.test/{e.id}/teilnahme"
    assert client.put(pfad, headers=hja, json={"an": True}).json()["teilnahme"] == "an"
    assert client.put(pfad, headers=hjung, json={"an": True}).status_code == 403    # auch beim eigenen Event
    _an(db, ohne, e.id)
    _an(db, jung, e.id)
    for uid, uuid, w in ((ja, "b1-s-ja", 300.0), (ohne, "b1-s-ohne", 400.0), (jung, "b1-s-jung", 500.0)):
        _session(db, uid, uuid, w, beginn)
    T._cache.clear()
    namen = {z["name"] for z in T.event_berechnen(db, t, e)[0]["zeilen"]}
    assert namen == {"BEinsJa"}, namen
    lokal = next(z for z in T.event_berechnen(db, t, e)[0]["zeilen"] if z["name"] == "BEinsJa")
    assert lokal["spot"] and lokal["started_at"][14:16] == "37"
    # Netz-Privatsphaere des Fahrers aus -> Export ohne Spot, volle Stunde
    assert client.put("/api/fed/netz-privat", headers=hja, json={"ort": False, "uhrzeit": False}).status_code == 200
    T._cache.clear()
    pf = "/fed/v1/events"
    ev = client.get(pf, headers=_signiert(fed["key"], "GET", pf)).json()
    d = next(x for x in ev["events"] if x["titel"] == "Privat-Event")
    assert d.get("paket")
    zeilen = d["tafeln"][0]["zeilen"]
    assert [z["name"] for z in zeilen] == ["BEinsJa"], zeilen
    assert zeilen[0]["spot"] is None and zeilen[0].get("tz") is None and zeilen[0]["started_at"][14:16] == "00"
    assert "user_id" not in zeilen[0] and "session_id" not in zeilen[0]


def test_b1_knoten_lokale_events_nicht_ins_netz_auch_nicht_weiter(client, fed, monkeypatch):
    """Knoten-lokales Event: nicht in /fed/v1/events. Eine gespeicherte Kopie OHNE Paket (aelterer Knoten) wird weder
    gezeigt noch weitergereicht; mit Paket schon."""
    from app.federation import events as fev
    from app.federation.modelle import FedFremdEvent, FedPartner
    db, p = fed["db"], fed["partner"]
    _offiziell(client, db, monkeypatch, "b1l-leit@example.org", fed_weit=False)
    pf = "/fed/v1/events"
    assert client.get(pf, headers=_signiert(fed["key"], "GET", pf)).json()["events"] == []
    weiter = FedPartner(ausliefern_ab=datetime(2000, 1, 1).date(), ab_gegen=datetime(2000, 1, 1).date(), instanz="weiter.test",
                        basis_url="https://weiter.test", schluessel=p.schluessel, aktiv=True)
    db.add(weiter)
    db.query(FedFremdEvent).delete()
    kurz = {"id": 9, "titel": "Lokal alt", "team": {}}
    db.add(FedFremdEvent(partner_id=p.id, event_id=9, gastgeber=PARTNER, via_json="[]",
                         daten_json=json.dumps({"id": 9, "titel": "Lokal alt", "tafeln": [], "kurz": kurz})))
    db.add(FedFremdEvent(partner_id=p.id, event_id=10, gastgeber=PARTNER, via_json="[]",
                         daten_json=json.dumps({"id": 10, "titel": "Fed", "tafeln": [], "kurz": {**kurz, "id": 10, "titel": "Fed"},
                                                "paket": {"inhalt": "x", "sig": "y"}})))
    db.commit()
    assert [k["titel"] for k in fev.kacheln_global(db)] == ["Fed"]
    assert [x["titel"] for x in fev.relay_dazu(db, {"events": []}, weiter)["events"]] == ["Fed"]
    assert fev.detail(db, 1, PARTNER, 9) is None
    db.query(FedFremdEvent).delete()
    db.delete(weiter)
    db.commit()


# ------------------------------------------------------------------ B2 Gastgeber
def _klar_grob(key, sid, start_stunde, zaehlt, segs, **block):
    k = _event_klar(key, "hier.test", 1, "558", sid, start_stunde, **block)
    k["extra"].update({"start": start_stunde, "ende": None, "zeit_grob": True, "zaehlt": zaehlt, "segmente": segs,
                       "spot": None, "spot_name": None, "spot_lage": None, "ort_verborgen": True})
    return k


def test_b2_gastgeber_wertet_grobe_zeit_nach_heimat(fed, monkeypatch):
    """Startzeit im Netz aus: die Heimat schickt die volle Stunde + `zeit_grob` + `zaehlt`. Der Gastgeber zaehlt die
    Session, obwohl die volle Stunde vor dem Event-Beginn liegt (die Heimat hat „ganz im Zeitraum" geprueft), und nimmt
    je Lauf genau die Laeufe aus `zaehlt` (Doppel-Aufnahme einmal) — in beiden Wertungsarten."""
    from types import SimpleNamespace
    from app.federation import bestenlisten as B, event_daten
    key, p, db = fed["key"], fed["partner"], fed["db"]
    t0 = datetime(2026, 11, 20, 8, 30, tzinfo=timezone.utc)
    fenster = (t0, t0 + timedelta(hours=1))
    seg = [{"type": "foiling", "t_start_session_ms": 60000, "t_end_session_ms": 120000, "distance_m": 321.0,
            "duration_s": 60, "max_speed_mps": 5.0, "pumps": 70}]
    k1 = _klar_grob(key, "gz-1", "2026-11-20T08:00:00Z", [0], seg)
    k2 = _klar_grob(key, "gz-2", "2026-11-20T08:00:00Z", [], [dict(seg[0], distance_m=330.0)])   # Kopie: zaehlt nicht
    n = SimpleNamespace(partner_id=p.id, remote_id="558", display_name="Grobe", avatar_url=None, land="DE", anbieter=None,
                        wertungsklasse=None)
    monkeypatch.setattr(event_daten, "sessions_von", lambda db_, eid, n_: [k1, k2])
    monkeypatch.delenv("EVENT_JE_LAUF", raising=False)
    ks = B.event_sessions(db, n, 1, "pumpfoil", fenster)
    assert len(ks) == 2                                     # je Session: beide ganz im Zeitraum (laut Heimat)
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    ks = B.event_sessions(db, n, 1, "pumpfoil", fenster, je_lauf=True)
    z = B._event_zeile(db, n, p, "distance", ks, fenster, None)
    assert z["value"] == 321.0 and z["run_idx"] == 0        # die Kopie (330) zaehlt nicht, wie die Heimat sagt
    assert B._event_zeile(db, n, p, "sum_runs", ks, fenster, None)["value"] == 1.0
    # genaue Zeit (ohne zeit_grob) vor dem Beginn zaehlt weiterhin nicht
    k3 = _event_klar(key, "hier.test", 1, "558", "gz-3", "2026-11-20T08:00:00Z")
    monkeypatch.setattr(event_daten, "sessions_von", lambda db_, eid, n_: [k3])
    monkeypatch.delenv("EVENT_JE_LAUF", raising=False)
    assert B.event_sessions(db, n, 1, "pumpfoil", fenster) == []


# ------------------------------------------------------------------ B2 Heimat
def _als_gast_oeffnen(gast, gast_pub, siegel):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from app.federation import versiegeln as V
    eph = base64.b64decode(siegel["eph"])
    geteilt = gast.exchange(X25519PublicKey.from_public_bytes(eph))
    kk = HKDF(algorithm=hashes.SHA256(), length=32, salt=eph + base64.b64decode(gast_pub), info=V._INFO).derive(geteilt)
    return json.loads(AESGCM(kk).decrypt(base64.b64decode(siegel["nonce"]), base64.b64decode(siegel["ct"]), None))


def _gast_schluessel():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    gast = X25519PrivateKey.generate()
    pub = base64.b64encode(gast.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return gast, pub


def test_b2_heimat_startzeit_aus_nur_ganz_im_zeitraum_mit_zaehlt(client, fed, monkeypatch):
    """Startzeit aus: nur Sessions ganz im Event-Zeitraum gehen hin (die ueber den Beginn nicht), mit voller Stunde, ohne
    Ende und mit `zaehlt` (Doppel-Aufnahme der zweiten Uhr: kein Lauf). Ort bleibt an (Spot + Lage da)."""
    from app.federation import event_daten, fedweit, relay2, versiegeln as V
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    gast, pub = _gast_schluessel()
    beginn = (datetime.now(timezone.utc) - timedelta(hours=5)).replace(minute=30, second=0, microsecond=0)
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 62, 1, start=iso(beginn), ende=iso(beginn + timedelta(hours=3)),
                                                                versiegelung={"alg": V.ALG, "schluessel": pub}))
    db.commit()
    uid, h = _konto(client, "b2z@example.org", "BZweiZeit")
    assert client.put(f"/api/fed/event/{PARTNER}/62/teilnahme", headers=h, json={"an": True}).json()["teilnahme"] == "an"
    assert client.put("/api/fed/netz-privat", headers=h, json={"uhrzeit": False}).status_code == 200
    seg = [{"type": "foiling", "t_start_session_ms": 60000, "t_end_session_ms": 120000, "distance_m": 300.0,
            "duration_s": 60, "max_speed_mps": 5.0, "pumps": 60}]
    innen = _session(db, uid, "b2z-innen", 300.0, beginn + timedelta(minutes=17), segs=seg)
    _session(db, uid, "b2z-kopie", 290.0, beginn + timedelta(minutes=17, seconds=2), segs=seg, detection="gps_only", hz=0)
    _session(db, uid, "b2z-rand", 500.0, beginn - timedelta(minutes=10), segs=seg)        # ueber den Beginn
    db.query(relay2.FedRelayLog).filter(relay2.FedRelayLog.herkunft == "hier.test").delete()
    db.commit()
    event_daten.ausgeben(db, sofort=True)
    klar = [_als_gast_oeffnen(gast, pub, json.loads(z.daten_json)["siegel"])
            for z in db.query(relay2.FedRelayLog).filter_by(herkunft="hier.test", art="event_session")]
    from app.federation import kennung
    je = {k["session_uuid"]: k for k in klar}
    assert set(je) == {kennung.netz(innen.id), kennung.netz(innen.id + 1)}, set(je)     # der Rand-Fall fehlt
    x = je[kennung.netz(innen.id)]["extra"]
    assert x["start"][14:16] == "00" and x["ende"] is None and x["zeit_grob"] is True and x["zaehlt"] == [0]
    assert je[kennung.netz(innen.id + 1)]["extra"]["zaehlt"] == []                      # Kopie (GPS) zaehlt nicht
    assert x["spot_name"] == "Heimsee" and x["spot_lage"] == [47.12345, 9.54321]          # Ort war an


def test_b2_heimat_ort_aus_spot_event_schickt_keine_sessions(client, fed, monkeypatch):
    """Ort aus beim Knoten (Admin-Sperre): bei einem Event mit Spot-Beschraenkung gehen keine Sessions hin (sie koennten
    nie zaehlen), der Teilnehmer schon; ohne Spot-Beschraenkung gehen sie ohne Spot und Lage."""
    from app.federation import event_daten, fedweit, netzprivat, relay2, versiegeln as V
    db, p, key = fed["db"], fed["partner"], fed["key"]
    p.stufe_max = 2
    db.commit()
    gast, pub = _gast_schluessel()
    jetzt = datetime.now(timezone.utc)
    spots = [{"id": 5, "name": "Partnersee", "lat": 47.0, "lon": 9.0}]
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(
        key, 63, 1, versiegelung={"alg": V.ALG, "schluessel": pub},
        regeln={"tafeln": [{"kennzahl": "distance", "sportart": "pumpfoil"}], "spots": spots, "ohne_dateien": False,
                "team_wertung_n": 5, "summen": []}))
    assert fedweit.paket_einspielen(db, PARTNER, _partner_paket(key, 64, 1, versiegelung={"alg": V.ALG, "schluessel": pub}))
    db.commit()
    uid, h = _konto(client, "b2o@example.org", "BZweiOrt")
    for eid in (63, 64):
        assert client.put(f"/api/fed/event/{PARTNER}/{eid}/teilnahme", headers=h, json={"an": True}).json()["teilnahme"] == "an"
    _session(db, uid, "b2o-1", 300.0, jetzt - timedelta(hours=2))
    db.query(relay2.FedRelayLog).filter(relay2.FedRelayLog.herkunft == "hier.test").delete()
    db.commit()
    admin = _konto(client, "b2o-admin@example.org", "BZweiAdmin")[0]
    netzprivat.knoten_setzen(db, admin, {"ort": False})
    db.commit()
    try:
        event_daten.ausgeben(db, sofort=True)
        zeilen = db.query(relay2.FedRelayLog).filter_by(herkunft="hier.test").all()
        je_event = {}
        for z in zeilen:
            je_event.setdefault(json.loads(z.daten_json)["event"], []).append(z.art)
        assert sorted(je_event[63]) == ["event_nutzer"]                         # Spot-Event: keine Session
        assert sorted(je_event[64]) == ["event_nutzer", "event_session"]
        s = next(z for z in zeilen if z.art == "event_session")
        x = _als_gast_oeffnen(gast, pub, json.loads(s.daten_json)["siegel"])
        assert x["extra"]["spot"] is None and x["extra"]["spot_lage"] is None and x["extra"]["spot_name"] is None
        assert x["extra"]["start"][14:16] != "" and not x["extra"].get("zeit_grob")           # Startzeit war an
        assert x["details"]["ort_verborgen"] is True
    finally:
        netzprivat.knoten_setzen(db, admin, {"ort": True})
        db.commit()


def test_b2_event_daten_nie_puls(fed, monkeypatch):
    """Event-Daten tragen nie Puls — auch wenn Fahrer und Knoten Puls im Netz erlauben (Details ohne `hr`/`kurven`)."""
    from types import SimpleNamespace
    from app.federation import event_daten, stufe2
    roh = {"session_uuid": "x", "laeufe": [], "lauf_tempo": [{"p": [[9.3, 47.9, 4.0]], "hr": [140]}], "kurven": [1],
           "ort_verborgen": False}
    monkeypatch.setattr(stufe2, "_details", lambda s, ar, verborgen, medien=None: dict(roh))
    d = event_daten._details(fed["db"], SimpleNamespace(), SimpleNamespace(), False)
    assert "kurven" not in d and all("hr" not in l for l in d["lauf_tempo"])


def test_event_daten_ersatzbild_ohne_gps_wie_stufe2(fed, monkeypatch):
    """03.12.2026 (Hinweis eines Plattform-Partners): gps=false gilt auch auf dem Event-Weg — keine Spur, Laufspuren,
    Punkte oder Vorschau an den Gastgeber, stattdessen die Zeichnung; Geraet wie in Stufe 1."""
    from types import SimpleNamespace
    from app.federation import ersatzbild, event_daten, modelle, nennung, stufe2
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db = fed["db"]
    roh = {"session_uuid": "x", "laeufe": [{"dauer_s": 40}], "spur": {"type": "LineString", "coordinates": [[9.3, 47.9]]},
           "lauf_spuren": [[[9.3, 47.9]]], "lauf_tempo": [{"p": [[9.3, 47.9, 4.0]]}], "vorschau": "abc",
           "geraet": "Watch7,12 · watchOS 26.6", "ort_verborgen": False}
    monkeypatch.setattr(stufe2, "_details", lambda s, ar, verborgen, medien=None: dict(roh))
    db.add(ersatzbild.FedSessionErsatzbild(session_id=987654, datei="abc.webp", gps=False))
    nennung.setzen(db, 987654, quelle="FoilApp", geraet="Garmin fēnix 9")
    db.commit()
    s = SimpleNamespace(id=987654, device_id=None, session_uuid="fit-x", device_model=None)
    d = event_daten._details(db, s, SimpleNamespace(), False)
    assert d["ohne_gps"] is True and d["spur"] is None and d["lauf_spuren"] == [] and d["lauf_tempo"] == []
    assert d["vorschau"] is None and d["laeufe"] == [{"dauer_s": 40}]
    assert d["ersatzbild"].endswith("/media/fed-ersatz/abc.webp") and d["geraet"] == "Garmin fēnix 9"
    # mit GPS: Spur bleibt, Zeichnung dazu
    db.get(ersatzbild.FedSessionErsatzbild, 987654).gps = True
    db.commit()
    d = event_daten._details(db, s, SimpleNamespace(), False)
    assert d["spur"] and "ohne_gps" not in d and d["ersatzbild"].endswith("abc.webp")


# ------------------------------------------------------------------ B12
def test_b12_team_events_an_gast_heimat_nur_eingewilligte(ohne_ja_echt, client, fed, monkeypatch):
    """Team-Events an die Heimat eines Gast-Mitglieds: Zeilen lokaler Mitglieder nur mit Ja, nie unter 16, mit
    Netz-Privatsphaere (Startzeit aus -> volle Stunde)."""
    from app import models, teams as T
    from app.federation import anmeldung
    db, p = fed["db"], fed["partner"]
    jetzt = datetime.now(timezone.utc)
    gast = anmeldung.schatten_konto(db, p, "881", "TeamGastB12", None, None)
    leiter, h = _konto(client, "b12-leit@example.org", "BZwoelfLeit")
    ja, hja = _konto(client, "b12-ja@example.org", "BZwoelfJa")
    ohne, _ = _konto(client, "b12-ohne@example.org", "BZwoelfOhne")
    jung, hjung = _konto(client, "b12-jung@example.org", "BZwoelfJung")
    _ja(client, hja)
    _ja(client, hjung)
    db.get(models.User, jung).age_bracket = "13-15"
    db.commit()
    assert client.put("/api/fed/netz-privat", headers=hja, json={"uhrzeit": False}).status_code == 200
    slug = client.post("/api/teams", headers=h, json={"name": "B12 Team"}).json()["slug"]
    t = db.query(models.Team).filter_by(slug=slug).one()
    for uid in (gast.id, ja, ohne, jung):
        db.add(models.TeamMitglied(team_id=t.id, user_id=uid, rolle="mitglied", status="aktiv"))
    ev_b12 = models.TeamEvent(team_id=t.id, titel="B12 intern", start=jetzt - timedelta(hours=6), ende=jetzt + timedelta(days=1),
                              tafeln_json=json.dumps([{"kennzahl": "distance", "sportart": "pumpfoil"}]))
    db.add(ev_b12)
    db.commit()
    _ANGELEGT["events"].append(ev_b12.id)
    beginn = (jetzt - timedelta(hours=3)).replace(minute=41, second=0, microsecond=0)
    for uid, uuid, w in ((ja, "b12-ja", 300.0), (ohne, "b12-ohne", 400.0), (jung, "b12-jung", 500.0)):
        _session(db, uid, uuid, w, beginn)
    T._cache.clear()
    pf = "/fed/v1/team-events"
    ev = next(x for x in client.get(pf, headers=_signiert(fed["key"], "GET", pf)).json()["events"] if x["titel"] == "B12 intern")
    zeilen = ev["tafeln"][0]["zeilen"]
    assert [z["name"] for z in zeilen] == ["BZwoelfJa"], zeilen
    assert zeilen[0]["started_at"][14:16] == "00" and zeilen[0]["spot"]            # Ort an, Startzeit aus


# ------------------------------------------------------------------ Rest Runde 1
def test_auto_beenden_dann_wieder_stufe2_traegt_wieder_ein(client, fed, monkeypatch):
    """Stufe 2 zurueck (auto_beenden) und wieder an: laufende Events wieder automatisch — nur nicht, wo der Fahrer selbst
    abgesagt hat (auch nach dem automatischen „ab" ausdruecklich „Nicht mitmachen")."""
    from app import models
    from app.federation import details_netz, fedweit, register
    from app.federation.modelle import FedEventTeilnahme
    db = fed["db"]
    t, e, _, _ = _offiziell(client, db, monkeypatch, "r1-leit@example.org")
    e2 = models.TeamEvent(team_id=t.id, titel="Zweites", start=e.start, ende=e.ende, zeitzone="Europe/Berlin",
                          tafeln_json=e.tafeln_json, summen_json=e.summen_json, global_event=True)
    db.add(e2)
    db.commit()
    _ANGELEGT["events"].append(e2.id)
    from app.federation.modelle import FedEventEinstellung
    db.add(FedEventEinstellung(event_id=e2.id, fed_weit=True, grace_min=240, name_bleibt=False, einsprueche=False,
                               echte_spur_top=0, fassung=0))
    db.commit()
    uid, h = _konto(client, "r1-fahrer@example.org", "RestEins")

    def wert(ev):
        db.expire_all()
        r = db.query(FedEventTeilnahme).filter_by(user_id=uid, event_id=ev.id).order_by(FedEventTeilnahme.id.desc()).first()
        return r.wert if r else None

    def stufe2(an):
        u = db.get(models.User, uid)
        db.refresh(u)
        details_netz.zustimmung_setzen(db, u, an)

    stufe2(True)
    assert wert(e) == "an" and wert(e2) == "an"
    stufe2(False)
    assert wert(e) == "ab" and wert(e2) == "ab"
    # beim zweiten Event sagt der Fahrer jetzt selbst ab — das zaehlt als eigene Absage
    r = client.put(f"/api/fed/event/hier.test/{e2.id}/teilnahme", headers=h, json={"an": False})
    assert r.status_code == 200 and r.json()["teilnahme"] == "ab"
    assert json.loads(register.letzter(db, uid, f"event:hier.test:{e2.id}").details_json)["grund"] == "selbst"
    stufe2(True)
    assert wert(e) == "an"                                   # wieder automatisch dabei
    assert wert(e2) == "ab"                                  # eigene Absage haftet
    # Der naechste Abgleich-Takt traegt diesen Fahrer nirgends nach. Nur fuer ihn gefragt: ohne `nur` zaehlten auch
    # Fahrer und laufende Events frueherer Tests mit (im vollen Lauf 10 statt 0).
    assert fedweit.auto_teilnahmen(db, nur={uid}) == 0


def test_netzweit_widerruf_ist_keine_eigene_absage(client, fed, monkeypatch):
    """Widerruf „netzweit" meldet ab (netzweit_folgen), ist aber keine Absage fuer das Event: spaeter Stufe 2 -> dabei."""
    from app import models
    from app.federation import details_netz, fedweit, register, relay2
    db = fed["db"]
    _t, e, _, _ = _offiziell(client, db, monkeypatch, "r1n-leit@example.org")
    uid, h = _konto(client, "r1n-fahrer@example.org", "RestNetz")
    assert client.put(f"/api/fed/event/hier.test/{e.id}/teilnahme", headers=h, json={"an": True}).json()["teilnahme"] == "an"
    u = db.get(models.User, uid)
    relay2.netzweit_folgen(db, u)
    assert fedweit._letzte(db, uid, "hier.test", e.id).wert == "ab"
    assert json.loads(register.letzter(db, uid, f"event:hier.test:{e.id}").details_json)["grund"] == fedweit.AB_GRUND_NETZWEIT
    db.refresh(u)
    details_netz.zustimmung_setzen(db, u, True)
    db.expire_all()
    assert fedweit._letzte(db, uid, "hier.test", e.id).wert == "an"


def test_melden_offen_mit_der_wartezeit_des_events(client, fed, monkeypatch):
    """Melden zur Pruefung bis Ende + Wartezeit DIESES Events (federationsweit z. B. 10 h), nicht fest Ende + 4 h."""
    from app import referee as R
    db = fed["db"]
    jetzt = datetime.now(timezone.utc)
    _t, e, _, _ = _offiziell(client, db, monkeypatch, "melden@example.org", grace_min=600,
                             start=jetzt - timedelta(days=1), ende=jetzt - timedelta(hours=5))
    assert R.melden_offen(e, db) is True                    # Ende + 10 h noch nicht erreicht
    assert R.melden_offen(e) is False                       # alte Aufrufer ohne db: Ende + 4 h (Vorgabe)
    _t2, e2, _, _ = _offiziell(client, db, monkeypatch, "melden2@example.org", fed_weit=False,
                               start=jetzt - timedelta(days=1), ende=jetzt - timedelta(hours=5))
    assert R.melden_offen(e2, db) is False                  # knoten-lokal: normale 4 h


def test_chat_personensuche_findet_partner_fahrer(ohne_ja_echt, client, fed):
    """03.12.2026: Fahrer anderer Server ohne Schatten-Konto in der Chat-Suche (/api/fed/personen) — nur mit Ja, nur bei
    eingeschalteten Interaktionen; Klick (dm-ziel mit fid) legt das Schatten-Konto an, danach steht er in der normalen
    Suche und nicht mehr hier."""
    from app.federation import modelle
    from app.federation.modelle import FedFremdNutzer
    modelle._schema_ok = False
    modelle.schema_nachziehen()
    db, p = fed["db"], fed["partner"]
    db.add(FedFremdNutzer(partner_id=p.id, remote_id="77", display_name="Suchbar Fernfahrer"))
    db.commit()
    _, h = _konto(client, "suche-a@example.org", "SucheA")
    r0 = client.get("/api/fed/personen?q=suchbar", headers=h)
    assert r0.json() == [] and r0.headers.get("Fed-Hinweis") == "ohne_ja"           # ohne Ja nichts, aber mit Hinweis
    _ja(client, h)
    rr = client.get("/api/fed/personen?q=suchbar", headers=h)
    r = rr.json()
    assert [x["display_name"] for x in r] == ["Suchbar Fernfahrer"] and "heimat" not in r[0] and "Fed-Hinweis" not in rr.headers
    p.interaktionen = False
    db.commit()
    assert client.get("/api/fed/personen?q=suchbar", headers=h).json() == []
    p.interaktionen, p.interaktionen_gegen = True, False      # die Gegenseite erlaubt keine Chats mit uns
    db.commit()
    assert client.get("/api/fed/personen?q=suchbar", headers=h).json() == []
    assert client.post("/api/fed/dm-ziel", headers=h, json={"fid": r[0]["fid"]}).status_code == 403
    p.interaktionen_gegen = None                               # unbekannt (aeltere Fassung): wie bisher erlaubt
    db.commit()
    uid = client.post("/api/fed/dm-ziel", headers=h, json={"fid": r[0]["fid"]}).json()["user_id"]
    assert uid and client.get("/api/fed/personen?q=suchbar", headers=h).json() == []
    assert any(x["id"] == uid for x in client.get("/api/chat/users?q=suchbar", headers=h).json())


def test_auftritt_im_ersten_frame(client, fed):
    """03.12.2026: die Einstiegsseite traegt den Auftritt des Knotens schon im ersten Frame (Design-CSS inline, Daten als
    JSON, theme-color, Titel, Klasse inst-eigen) — sonst blitzte pumpfoil.org auf. design_css = auftritt.ts designCss
    (Referenz unten aus der TS-Fassung erzeugt). Ohne Auftritt bleibt die Datei unveraendert."""
    import json as _json
    from app.federation import auftritt as A
    d = {"akzent": {"400": "34 197 94", "700": "21 128 61"}, "grau_dunkel": {"950": "2 6 23"},
         "grau_hell": {"50": "248 250 252"}, "radius": 12.0, "linie": 1.0, "basis": 16.0, "schrift": "/media/inst/f.woff2"}
    assert A.design_css(d) == ':root{--b-400: 34 197 94;--b-700: 21 128 61;--r-lg: 8.000399999999999px;--r-xl: 12px;--r-2xl: 15.9996px;--line: 1px;--basis: 16px;--font-inst: "InstSchrift";}body{background-color:rgb(var(--b-700))}html.theme-light body{background-color:rgb(var(--b-400))}#titlebar-tint{background:rgb(var(--b-700))}html.theme-light #titlebar-tint{background:rgb(var(--b-400))}.nav-active{color:rgb(var(--b-400))}html.theme-light .nav-active{color:rgb(var(--b-700))}html.theme-light .text-brand-200,html.theme-light .text-brand-300,html.theme-light .text-brand-400{color:rgb(var(--b-700))}:root:not(.theme-light){--s-950: 2 6 23;}html.theme-light{--s-50: 248 250 252;}@font-face{font-family:"InstSchrift";src:url("/media/inst/f.woff2");font-display:swap;}'
    db = fed["db"]
    db.query(A.InstEinstellung).filter(A.InstEinstellung.schluessel.in_(["design", "name"])).delete(synchronize_session=False)
    db.commit()
    roh = '<html lang="de"><head><meta name="theme-color" content="#22d3ee" /><title>Pumpfoil — x</title></head><body></body></html>'
    assert A.index_html(db, roh) is None
    db.add(A.InstEinstellung(schluessel="design", wert_json=_json.dumps(d)))
    db.add(A.InstEinstellung(schluessel="name", wert_json=_json.dumps("node9</script>")))
    db.commit()
    s = A.index_html(db, roh)
    assert '<html lang="de" class="inst-eigen">' in s and 'content="#020617"' in s
    assert "<title>node9&lt;/script&gt;</title>" in s and '<style id="inst-auftritt">:root{--b-400' in s
    daten = s.split('id="inst-auftritt-daten">')[1].split("</script>")[0]
    assert _json.loads(daten.replace("<\\/", "</"))["name"] == "node9</script>"
    db.query(A.InstEinstellung).filter(A.InstEinstellung.schluessel.in_(["design", "name"])).delete(synchronize_session=False)
    db.commit()


def test_personensuche_ohne_partner_kein_hinweis(ohne_ja_echt, client, fed):
    """06.12.2026 (Pruefung „was aendert sich auf pumpfoil.org"): ohne aktiven Partner mit Interaktionen gibt es niemanden
    zu finden — dann auch nicht bei jeder Suche den Hinweis „Fahrer anderer Server erst mit Ja"."""
    db, p = fed["db"], fed["partner"]
    p.aktiv = False
    db.commit()
    try:
        _, h = _konto(client, "suche-ohne-partner@example.org", "SucheOhne")
        r = client.get("/api/fed/personen?q=irgendwer", headers=h)
        assert r.json() == [] and "Fed-Hinweis" not in r.headers
    finally:
        p.aktiv = True
        db.commit()
