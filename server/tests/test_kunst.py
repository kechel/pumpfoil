"""GPS-Kunst-Event (18.11.2026, app/kunst.py): Runden, Einreichen, anonyme Galerie, Herzen, Aufloesung, Moderation."""
import json
import math
import secrets
from datetime import datetime, timedelta, timezone

from app import kunst as K


def _nutzer(name: str, admin: bool = False) -> tuple[int, dict]:
    """Direkt in der DB (die Registrierung ist gedrosselt) + Token."""
    from app import models
    from app.db import SessionLocal
    from app.security import create_access_token
    db = SessionLocal()
    try:
        u = models.User(email=f"{name}-{secrets.token_hex(3)}@t.de", password_hash="x",
                        display_name=f"{name}{secrets.token_hex(2)}", is_admin=admin)
        db.add(u); db.commit()
        return u.id, {"Authorization": f"Bearer {create_access_token(u.id)}"}
    finally:
        db.close()


def _session(uid: int, start: datetime, sport: str = "pumpfoil") -> tuple[int, str]:
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        uuid = secrets.token_hex(16)
        s = models.Session(session_uuid=uuid, user_id=uid, started_at=start, ended_at=start + timedelta(minutes=30),
                           sport="pumpfoil", sport_class=sport, status="analyzed")
        db.add(s); db.flush()
        # Ein Lauf ueber alles: gezeichnet wird nur auf dem Foil.
        db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=1,
                                     segments_json='[{"t_start_session_ms": 0, "t_end_session_ms": 1000000000}]'))
        db.commit()
        return s.id, uuid
    finally:
        db.close()


def _kreis(n=120, r_m=60.0):
    """GPS-Punkte eines Kreises (t ms, lat, lon)."""
    lat0, lon0 = 54.0, 10.0
    out = []
    for i in range(n):
        w = 2 * math.pi * i / n
        out.append([i * 1000, lat0 + r_m * math.sin(w) / 110_540.0,
                    lon0 + r_m * math.cos(w) / (111_320.0 * math.cos(math.radians(lat0))), 4.0])
    return out


def _event(start: datetime, ende: datetime, global_event: bool = True) -> int:
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        t = models.Team(name=f"Kunst {secrets.token_hex(3)}", slug=f"kunst-{secrets.token_hex(4)}")
        db.add(t); db.flush()
        e = models.TeamEvent(team_id=t.id, titel="Advent", start=start, ende=ende, tafeln_json="[]", vorlage=K.VORLAGE,
                             kunst_json='{"runden_tage": 7, "abstimmen_tage": 2}', global_event=global_event)
        db.add(e); db.commit()
        return e.id
    finally:
        db.close()


def _verschieben(eid: int, tage: float):
    """Event in die Vergangenheit schieben (Phasen weiterschalten, ohne die Uhr zu verstellen)."""
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        e = db.get(models.TeamEvent, eid)
        e.start, e.ende = e.start - timedelta(days=tage), e.ende - timedelta(days=tage)
        db.commit()
    finally:
        db.close()


def test_runden_teilen_das_fenster():
    from app import models
    a = datetime(2026, 11, 29, tzinfo=timezone.utc)
    e = models.TeamEvent(start=a, ende=a + timedelta(days=28), kunst_json='{"runden_tage": 7, "abstimmen_tage": 2}')
    r = K.runden(e, jetzt=a + timedelta(days=8))
    assert [x["nr"] for x in r] == [1, 2, 3, 4]
    assert [x["phase"] for x in r] == ["abstimmen", "einreichen", "kommt", "kommt"]
    assert r[-1]["ende"] == a + timedelta(days=28)
    # 10 Tage mit 3-Tages-Runden: der Rest (1 Tag) haengt an der letzten Runde -> 3 Runden, die letzte 4 Tage.
    e10 = models.TeamEvent(start=a, ende=a + timedelta(days=10), kunst_json='{"runden_tage": 3, "abstimmen_tage": 3}')
    r10 = K.runden(e10)
    assert len(r10) == 3 and r10[-1]["ende"] - r10[-1]["start"] == timedelta(days=4)
    # Keine Nachfrist: direkt nach Rundenende ist Abstimmung.
    assert K.runden(e, jetzt=a + timedelta(days=7, minutes=1))[0]["phase"] == "abstimmen"
    # Ein Event ueber eine Woche = eine Runde.
    e1 = models.TeamEvent(start=a, ende=a + timedelta(days=7), kunst_json='{"runden_tage": 7}')
    assert len(K.runden(e1)) == 1


def test_linie_normiert_und_dreht():
    striche = K.linie(_kreis(), 0, 10**9, 90)
    assert len(striche) == 1
    lin = striche[0]
    xs, ys = [p[0] for p in lin], [p[1] for p in lin]
    assert 0 <= min(xs) and max(xs) <= K.BOX and 0 <= min(ys) and max(ys) <= K.BOX
    assert max(xs) - min(xs) > 800          # eingepasst
    # Geschlossene Schleife (Anfang == Ende) darf nicht auf zwei Punkte schrumpfen.
    zu = _kreis(); zu.append([zu[-1][0] + 1000, zu[0][1], zu[0][2], 4.0])
    assert len(K.linie(zu, 0, 10**9, 0)[0]) > 20
    # Nur auf dem Foil: zwei Laeufe -> zwei Striche, das Stueck dazwischen (Weg an Land) faellt weg.
    zwei = K.linie(_kreis(), 0, 10**9, 0, fenster=[(0, 40_000), (80_000, 119_000)])
    assert len(zwei) == 2
    assert K.laeufe('[{"t_start_session_ms": 5, "t_end_session_ms": 9}, {"t_start_ms": 1}]') == [(5, 9)]
    try:
        K.linie(_kreis()[:5], 0, 10**9, 0)
        assert False
    except ValueError as ex:
        assert str(ex) == "zu_wenig_punkte"


def test_einreichen_galerie_herzen_aufloesung(client, monkeypatch):
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))      # eine Runde, laeuft
    (ia, ka), (ib, kb), (ic, kc) = _nutzer("A"), _nutzer("B"), _nutzer("C")
    _mod, km = _nutzer("Mod", admin=True)
    gps = {}
    for uid in (ia, ib, ic):
        sid, uuid = _session(uid, jetzt - timedelta(hours=3))
        gps[uuid] = _kreis()
    sid_wing, uuid_w = _session(ia, jetzt - timedelta(hours=2), sport="wingfoil")
    gps[uuid_w] = _kreis()
    _sid_schnee, uuid_s = _session(ia, jetzt - timedelta(hours=1), sport="snowkite")
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))

    # Kandidaten: alle Sportarten zaehlen (Jan 18.11.: „ALL sports … auch land") — Wingfoil wie Snowkite; die Snowkite-
    # Session hat hier keine GPS-Punkte und faellt deshalb raus.
    kand = client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=ka).json()
    assert sid_wing in [k["id"] for k in kand] and len(kand) == 2
    sp = client.get(f"/api/kunst/{eid}/spur/{sid_wing}", headers=ka).json()
    assert len(sp["punkte"]) == 120
    assert client.get(f"/api/kunst/{eid}/spur/{sid_wing}", headers=kb).status_code == 404   # fremde Session

    ids = {}
    for uid, kopf in ((ia, ka), (ib, kb), (ic, kc)):
        sid = next(k["id"] for k in client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=kopf).json())
        r = client.post(f"/api/kunst/{eid}/bild", headers=kopf, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                     "bis_ms": 200000, "drehung": 45})
        assert r.status_code == 200, r.text
        ids[uid] = r.json()["id"]
    # Austauschen: dieselbe id, kein zweites Bild.
    r = client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": sid_wing, "von_ms": 0,
                                                               "bis_ms": 200000, "drehung": 0})
    assert r.json()["id"] == ids[ia]

    d = client.get(f"/api/kunst/{eid}", headers=kb).json()
    r1 = d["runden"][0]
    assert r1["phase"] == "einreichen" and r1["anzahl"] == 3
    assert r1["galerie"] == [] and r1["eigen"]                    # Teilnehmer: Galerie erst ab der Abstimmung
    g_mod = client.get(f"/api/kunst/{eid}", headers=km).json()["runden"][0]["galerie"]
    assert len(g_mod) == 3 and all("name" not in g and "user_id" not in g for g in g_mod)   # oben anonym
    # Admins (01.12.2026): Fahrer, Session und Zeitfenster im eigenen Feld `admin`, fuer den Link zum Kunst-Reiter
    adm = {g["admin"]["user_id"]: g["admin"] for g in g_mod}
    assert set(adm) == {ia, ib, ic} and adm[ib]["von_ms"] == 0 and adm[ib]["bis_ms"] == 200000 and adm[ib]["name"]
    # Herzen gibt es erst in der Abstimmung.
    assert client.post(f"/api/kunst/bild/{ids[ia]}/herz", headers=kb).status_code == 409

    _verschieben(eid, 6.5)          # Runde vorbei -> Abstimmung
    assert client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": sid_wing, "von_ms": 0,
                                                                  "bis_ms": 200000}).status_code == 409
    assert client.post(f"/api/kunst/bild/{ids[ib]}/herz", headers=kb).status_code == 422      # eigenes
    assert client.post(f"/api/kunst/bild/{ids[ia]}/herz", headers=kb).json() == {"herz": True, "uebrig": 2}
    assert client.post(f"/api/kunst/bild/{ids[ia]}/herz", headers=kc).status_code == 200
    assert client.post(f"/api/kunst/bild/{ids[ic]}/herz", headers=ka).status_code == 200
    # Zwischenstand verborgen: keine Herzenzahl, keine Namen.
    g = client.get(f"/api/kunst/{eid}", headers=kc).json()["runden"][0]
    assert "ergebnis" not in g and all("herzen" not in x and "admin" not in x for x in g["galerie"])
    # Admins sehen den Zwischenstand schon (Jan 07.12.2026): Herzen je Bild im Feld `admin`
    ga = {x["admin"]["user_id"]: x["admin"]["herzen"] for x in client.get(f"/api/kunst/{eid}", headers=km).json()["runden"][0]["galerie"]}
    assert ga == {ia: 2, ib: 0, ic: 1}
    # Moderation: entfernen nimmt das Bild aus Galerie und Wertung, nur fuer Moderatoren.
    assert client.post(f"/api/kunst/bild/{ids[ib]}/entfernen", headers=ka, json={"grund": "verboten"}).status_code == 403
    assert client.post(f"/api/kunst/bild/{ids[ib]}/entfernen", headers=km, json={"grund": "Symbol nach 86a"}).status_code == 200
    eigen_b = client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0]["eigen"]
    assert eigen_b["entfernt"] == "Symbol nach 86a"

    _verschieben(eid, 3)            # Abstimmung vorbei -> Aufloesung
    erg = client.get(f"/api/kunst/{eid}", headers=kc).json()["runden"][0]["ergebnis"]
    assert [(z["bild_id"], z["platz"], z["herzen"]) for z in erg] == [(ids[ia], 1, 2), (ids[ic], 2, 1)]
    assert erg[0]["name"] and erg[0]["session_id"]
    assert all("admin" not in z for z in erg)                      # Teilnehmer: kein Zeitfenster
    erg_adm = client.get(f"/api/kunst/{eid}", headers=km).json()["runden"][0]["ergebnis"]   # Admins (20.12.2026): Art-Link
    assert {z["bild_id"]: z["admin"]["bis_ms"] for z in erg_adm} == {ids[ia]: 200000, ids[ic]: 200000}


def test_team_event_nur_fuer_mitglieder(client):
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6), global_event=False)
    _ix, kx = _nutzer("X")
    assert client.get(f"/api/kunst/{eid}", headers=kx).status_code == 404


def test_anlegen_ueber_den_event_dialog(client):
    """Vorlage „gpskunst" braucht keine Bestenliste; Runden-Einstellungen kommen mit zurueck."""
    _uid, kopf = _nutzer("Leiter")
    r = client.post("/api/teams", headers=kopf, json={"name": f"Kunstteam {secrets.token_hex(3)}"})
    assert r.status_code == 200, r.text
    slug = r.json()["slug"]
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Advent", "start": jetzt.isoformat(), "ende": (jetzt + timedelta(days=28)).isoformat(),
            "tafeln": [], "vorlage": "gpskunst", "kunst_runden_tage": 7, "kunst_abstimmen_tage": 2}
    ev = client.post(f"/api/teams/{slug}/events", headers=kopf, json=body)
    assert ev.status_code == 200, ev.text
    assert ev.json()["kunst"] == {"runden_tage": 7, "abstimmen_tage": 2, "test": False, "phasen": {}, "test_sessions": []}
    d = client.get(f"/api/kunst/{ev.json()['id']}", headers=kopf).json()
    assert len(d["runden"]) == 4 and d["teilnehmen"] and d["moderieren"]
    # Ohne Vorlage bleibt eine leere Bestenliste verboten.
    assert client.post(f"/api/teams/{slug}/events", headers=kopf, json={**body, "vorlage": None}).status_code == 422


def test_testmodus_nur_admin_alte_sessions_und_phasen(client, monkeypatch):
    """Testmodus (Jan 18.11.): Sessions der letzten 60 Tage zaehlen, Phasen von Hand — beides nur fuer Admins."""
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(hours=1), jetzt + timedelta(days=20))      # 3 Runden, Runde 1 laeuft
    (ia, ka), (ib, kb) = _nutzer("A"), _nutzer("B")
    _adm, kadm = _nutzer("Adm", admin=True)
    gps = {}
    alt, uuid = _session(ia, jetzt - timedelta(days=30))                       # weit vor der Runde
    gps[uuid] = _kreis()
    sb, uuid_b = _session(ib, jetzt - timedelta(days=10))
    gps[uuid_b] = _kreis()
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
    assert client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=ka).json() == []
    assert client.post(f"/api/kunst/{eid}/test", headers=ka, json={"test": True}).status_code == 403
    assert client.post(f"/api/kunst/{eid}/test", headers=kadm, json={"test": True}).json()["test"] is True
    assert [k["id"] for k in client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=ka).json()] == [alt]
    for kopf, sid in ((ka, alt), (kb, sb)):
        assert client.post(f"/api/kunst/{eid}/bild", headers=kopf, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                        "bis_ms": 10**9}).status_code == 200
    # Runde 1 sofort in die Abstimmung, dann ins Ergebnis.
    assert client.post(f"/api/kunst/{eid}/phase", headers=ka, json={"runde": 1, "phase": "abstimmen"}).status_code == 403
    client.post(f"/api/kunst/{eid}/phase", headers=kadm, json={"runde": 1, "phase": "abstimmen"})
    r1 = client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0]
    assert r1["phase"] == "abstimmen"
    bild_a = next(g["id"] for g in r1["galerie"] if not g["eigen"])
    assert client.post(f"/api/kunst/bild/{bild_a}/herz", headers=kb).status_code == 200
    client.post(f"/api/kunst/{eid}/phase", headers=kadm, json={"runde": 1, "phase": "fertig"})
    erg = client.get(f"/api/kunst/{eid}", headers=ka).json()["runden"][0]["ergebnis"]
    assert erg[0]["bild_id"] == bild_a and erg[0]["herzen"] == 1
    # Aus: Phasen verworfen, wieder nach der Uhr.
    client.post(f"/api/kunst/{eid}/test", headers=kadm, json={"test": False})
    assert client.get(f"/api/kunst/{eid}", headers=ka).json()["runden"][0]["phase"] == "einreichen"


def test_testmodus_feste_zusatz_sessions(client, monkeypatch):
    """Testmodus: feste Zusatz-Sessions (kunst_json test_sessions) zaehlen ausserhalb jedes Fensters, stehen oben —
    nur fuer ihren Besitzer, und nur solange der Testmodus an ist (Jan 22.11.2026, Werbevideo)."""
    from app import models
    from app.db import SessionLocal
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(hours=1), jetzt + timedelta(days=20))
    (ia, ka), (ib, kb) = _nutzer("A"), _nutzer("B")
    _adm, kadm = _nutzer("Adm", admin=True)
    uralt, u1 = _session(ia, jetzt - timedelta(days=200))
    neu, u2 = _session(ia, jetzt - timedelta(days=3))
    gps = {u1: _kreis(), u2: _kreis()}
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
    client.post(f"/api/kunst/{eid}/test", headers=kadm, json={"test": True})
    with SessionLocal() as db:
        e = db.get(models.TeamEvent, eid)
        e.kunst_json = json.dumps({**json.loads(e.kunst_json or "{}"), "test_sessions": [uralt]})
        db.commit()
    assert [k["id"] for k in client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=ka).json()] == [uralt, neu]
    assert client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=kb).json() == []
    assert client.post(f"/api/kunst/{eid}/bild", headers=kb, json={"runde": 1, "session_id": uralt, "von_ms": 0,
                                                                  "bis_ms": 10**9}).status_code == 422
    assert client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": uralt, "von_ms": 0,
                                                                  "bis_ms": 10**9}).status_code == 200
    client.post(f"/api/kunst/{eid}/test", headers=kadm, json={"test": False})
    assert uralt not in [k["id"] for k in client.get(f"/api/kunst/{eid}/kandidaten?runde=1", headers=ka).json()]


def test_karte_erst_nach_aufloesung(client, monkeypatch):
    """Echter Track zum Bild: erst im Ergebnis, Norden oben (Koordinaten wie gemessen), fuer Fremde nicht vorher."""
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    (ia, ka), (ib, kb) = _nutzer("A"), _nutzer("B")
    sid, uuid = _session(ia, jetzt - timedelta(hours=2))
    gps = {uuid: _kreis()}
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
    bid = client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                 "bis_ms": 10**9, "drehung": 90}).json()["id"]
    assert client.get(f"/api/kunst/bild/{bid}/karte", headers=kb).status_code == 409
    assert client.get(f"/api/kunst/bild/{bid}/karte", headers=ka).status_code == 200    # eigenes immer
    _verschieben(eid, 9)
    k = client.get(f"/api/kunst/bild/{bid}/karte", headers=kb).json()["striche"]
    assert len(k) == 1 and abs(k[0][0][0] - 54.0) < 0.01          # echte Breite, nicht gedreht/normiert
    assert client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0]["ergebnis"][0]["karte"] is True


def test_karte_als_bild(client, monkeypatch):
    """Kartenbild vom Server (19.11.2026): dieselben Sperren wie /karte, PNG zurueck; ohne Kacheln (Test ohne Netz)
    bleibt der Hintergrund Nachtblau statt zu scheitern; falsche Ebene -> 400."""
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    (ia, ka), (ib, kb) = _nutzer("A"), _nutzer("B")
    sid, uuid = _session(ia, jetzt - timedelta(hours=2))
    gps = {uuid: _kreis()}
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
    monkeypatch.setattr("app.maptiles.hintergrund", lambda *a, **k: None)
    bid = client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                 "bis_ms": 10**9, "drehung": 0}).json()["id"]
    assert client.get(f"/api/kunst/bild/{bid}/karte.png", headers=kb).status_code == 409
    assert client.get(f"/api/kunst/bild/{bid}/karte.png?ebene=x", headers=ka).status_code == 400
    _verschieben(eid, 9)
    r = client.get(f"/api/kunst/bild/{bid}/karte.png", headers=kb)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    assert client.get(f"/api/kunst/bild/{bid}/karte.png", headers=kb).content == r.content   # aus dem Cache


def test_shadowban_bilder_und_herzen(client, monkeypatch):
    """Versteckte/gesperrte Konten (Jan 19.11.2026, „shadow ban richtig"): ihre Bilder und Herzen zaehlen fuer andere nicht
    und erscheinen nirgends (Galerie, Anzahl, Aufloesung, Einzelabruf); der Betroffene selbst sieht alles wie immer."""
    from app.db import SessionLocal
    from app import models
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    (ia, ka), (ib, kb), (ic, kc) = _nutzer("A"), _nutzer("B"), _nutzer("C")
    gps = {}
    bid = {}
    for uid, k in ((ia, ka), (ib, kb), (ic, kc)):
        sid, uuid = _session(uid, jetzt - timedelta(hours=2))
        gps[uuid] = _kreis()
        monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
        bid[uid] = client.post(f"/api/kunst/{eid}/bild", headers=k, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                          "bis_ms": 10**9, "drehung": 0}).json()["id"]
    db = SessionLocal(); db.get(models.User, ic).hidden = True; db.commit(); db.close()   # C ist versteckt
    _verschieben(eid, 6.5)                                                                 # Abstimmung
    gal_b = client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0]
    assert {g["id"] for g in gal_b["galerie"]} == {bid[ia], bid[ib]} and gal_b["anzahl"] == 2
    gal_c = client.get(f"/api/kunst/{eid}", headers=kc).json()["runden"][0]
    assert {g["id"] for g in gal_c["galerie"]} == set(bid.values()) and gal_c["anzahl"] == 3   # merkt nichts
    assert client.post(f"/api/kunst/bild/{bid[ic]}/herz", headers=kb).status_code == 404
    assert client.post(f"/api/kunst/bild/{bid[ib]}/herz", headers=kc).status_code == 200      # C herzt B
    assert client.post(f"/api/kunst/bild/{bid[ia]}/herz", headers=kb).status_code == 200      # B herzt A
    _verschieben(eid, 3)                                                                   # fertig
    erg_b = client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0]["ergebnis"]
    assert [(z["bild_id"], z["herzen"]) for z in erg_b] == [(bid[ia], 1), (bid[ib], 0)]    # C-Herz zaehlt nicht
    erg_c = client.get(f"/api/kunst/{eid}", headers=kc).json()["runden"][0]["ergebnis"]
    assert {z["bild_id"]: z["herzen"] for z in erg_c} == {bid[ia]: 1, bid[ib]: 1, bid[ic]: 0}  # eigene Sicht vollstaendig


def test_admin_karte_vor_aufloesung(client, monkeypatch):
    """Admins duerfen schon beim Einreichen/Abstimmen in die Kartenansicht (Jan 19.11.2026); andere erst im Ergebnis."""
    from app.db import SessionLocal
    from app import models
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    (ia, ka), (ib, kb), (ic, kc) = _nutzer("A"), _nutzer("B"), _nutzer("C")
    sid, uuid = _session(ia, jetzt - timedelta(hours=2))
    gps = {uuid: _kreis()}
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
    monkeypatch.setattr("app.maptiles.hintergrund", lambda *a, **k: None)
    db = SessionLocal(); db.get(models.User, ic).is_admin = True; db.commit(); db.close()
    bid = client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                 "bis_ms": 10**9, "drehung": 0}).json()["id"]
    assert client.get(f"/api/kunst/bild/{bid}/karte.png", headers=kb).status_code == 409
    assert client.get(f"/api/kunst/bild/{bid}/karte.png", headers=kc).status_code == 200
    gal = client.get(f"/api/kunst/{eid}", headers=kc).json()["runden"][0]["galerie"]
    assert gal and gal[0]["karte"] is True                                   # Admin sieht die Galerie schon beim Einreichen
    assert "karte" not in client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0].get("galerie", [{}])[0] \
        if client.get(f"/api/kunst/{eid}", headers=kb).json()["runden"][0]["galerie"] else True


def test_lauf_werte_passen_zu_den_strichen():
    """Zaehler beim Abspielen: je Strich der Linie eine Dauer und Laenge, gleiche Aufteilung wie `linie`."""
    gps = [[i * 1000, 54.0 + i * 1e-4, 10.0, 4.0] for i in range(60)]           # ~11 m je Punkt nach Norden
    fenster = [(0, 19_000), (30_000, 59_000)]
    l = K.linie(gps, 0, 10**9, 0, fenster=fenster)
    w = K.lauf_werte(gps, 0, 10**9, fenster)
    assert len(w) == len(l) == 2
    assert w[0]["s"] == 19.0 and w[1]["s"] == 29.0
    assert 200 < w[0]["m"] < 220 and 310 < w[1]["m"] < 330


def test_ort_verbergen_gilt_auch_in_der_aufloesung(client, monkeypatch):
    """„Ort verbergen" (Jan 19.11.2026): Karte und Spotname zeigen Point Nemo fuer ALLE, auch den Fahrer selbst — das
    echte Kartenbild wird nie gerendert, also kann es auch kein Cache ausliefern."""
    from app.db import SessionLocal
    from app import models, ortverbergen
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    (ia, ka), (ib, kb), (ic, kc) = _nutzer("A"), _nutzer("B"), _nutzer("C")
    sid, uuid = _session(ia, jetzt - timedelta(hours=2))
    gps = {uuid: _kreis()}
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
    mitten: list = []
    monkeypatch.setattr("app.maptiles.hintergrund", lambda lo, lu, ll, lr, *a, **k: mitten.append((lo + lu) / 2))
    db = SessionLocal()
    db.get(models.User, ic).is_admin = True
    sp = models.Spot(name="Geheimsee Testspot", name_source="manual", lat=54.0, lon=10.0)
    db.add(sp); db.flush()
    s = db.get(models.Session, sid)
    s.spot_id, s.place_name, s.ort_sichtbarkeit = sp.id, sp.name, "hide"
    db.commit(); db.close()
    bid = client.post(f"/api/kunst/{eid}/bild", headers=ka, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                 "bis_ms": 10**9, "drehung": 0}).json()["id"]
    gal = client.get(f"/api/kunst/{eid}", headers=kc).json()["runden"][0]["galerie"]
    assert gal and gal[0]["karte"] is True                     # Admin vor der Aufloesung: Karte ja, aber Point Nemo
    _verschieben(eid, 9)
    for kopf in (ka, kb, kc):                                  # Fahrer, Fremder, Admin
        z = client.get(f"/api/kunst/{eid}", headers=kopf).json()["runden"][0]["ergebnis"][0]
        assert z["karte"] is True and z["spot"] == ortverbergen.NEMO_NAME and "Geheimsee" not in json.dumps(z)
        k = client.get(f"/api/kunst/bild/{bid}/karte", headers=kopf).json()["striche"]
        assert all(abs(p[0] - ortverbergen.NEMO_LAT) < 0.01 and abs(p[1] - ortverbergen.NEMO_LON) < 0.01
                   for st in k for p in st)
        assert abs((max(p[0] for p in k[0]) - min(p[0] for p in k[0])) - 2 * 60 / 111195) < 1e-4   # formtreu (r 60 m)
        assert client.get(f"/api/kunst/bild/{bid}/karte.png", headers=kopf).status_code == 200
    assert len(mitten) == 1 and abs(mitten[0] - ortverbergen.NEMO_LAT) < 0.1   # einmal gerendert, nur an Point Nemo


def test_unter_13_kann_nicht_einreichen_herzen_melden(client, monkeypatch):
    """R2-T4 (Security-Review 22.11.2026): der Kunst-Router hatte kein Age-Gate. Ansehen bleibt, Schreiben nicht."""
    from app import models
    from app.db import SessionLocal
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    (ik, kk) = _nutzer("Kind")
    sid, uuid = _session(ik, jetzt - timedelta(hours=3))
    monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: _kreis())
    db = SessionLocal()
    try:
        db.get(models.User, ik).social_allowed = False
        db.commit()
    finally:
        db.close()
    r = client.post(f"/api/kunst/{eid}/bild", headers=kk, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                "bis_ms": 200000, "drehung": 0})
    assert r.status_code == 403 and r.json()["detail"] == "social_disabled", r.text
    assert client.delete(f"/api/kunst/{eid}/bild?runde=1", headers=kk).status_code == 403
    assert client.post("/api/kunst/bild/1/herz", headers=kk).status_code == 403
    assert client.post("/api/kunst/bild/1/melden", headers=kk, json={"grund": "x"}).status_code == 403


def test_riesige_spur_wird_vor_rdp_ausgeduennt():
    """R2-T5 (Security-Review 22.11.2026): sehr viele Punkte -> vorher ausduennen, statt quadratisch zu rechnen."""
    import time
    from app import kunst as K
    n = 200_000
    # Zickzack (jeder zweite Punkt versetzt) -> Douglas-Peucker findet ueberall Abweichungen = schlechtester Fall
    gps = [[i * 10, 47.0 + 0.002 * math.sin(i / 5000.0) + (i % 2) * 2e-5, 9.0 + 0.002 * math.cos(i / 5000.0)]
           for i in range(n)]
    t0 = time.monotonic()
    z = K.linie(gps, 0, n * 10, 0)
    assert time.monotonic() - t0 < 4 and z and sum(len(st) for st in z) <= K.LINIE_MAX_PUNKTE


def test_herzen_parallel_nicht_ueber_die_grenze(client, monkeypatch):
    """R2-T8 (Security-Review 22.11.2026): parallele Herz-POSTs kamen ueber HERZEN_JE_RUNDE."""
    from concurrent.futures import ThreadPoolExecutor
    from app import kunst as K, models
    from app.db import SessionLocal
    jetzt = datetime.now(timezone.utc)
    eid = _event(jetzt - timedelta(days=1), jetzt + timedelta(days=6))
    gps = {}
    bilder = []
    for i in range(K.HERZEN_JE_RUNDE + 3):
        uid, kopf = _nutzer(f"P{i}")
        sid, uuid = _session(uid, jetzt - timedelta(hours=3))
        gps[uuid] = _kreis()
        monkeypatch.setattr("app.api.kunst.storage.load_gps", lambda u: gps.get(u, []))
        r = client.post(f"/api/kunst/{eid}/bild", headers=kopf, json={"runde": 1, "session_id": sid, "von_ms": 0,
                                                                      "bis_ms": 200000, "drehung": 0})
        assert r.status_code == 200, r.text
        bilder.append(r.json()["id"])
    _verschieben(eid, 6.5)
    wid, kw = _nutzer("Waehler")
    with ThreadPoolExecutor(len(bilder)) as ex:
        list(ex.map(lambda b: client.post(f"/api/kunst/bild/{b}/herz", headers=kw), bilder))
    db = SessionLocal()
    try:
        assert db.query(models.KunstHerz).filter_by(event_id=eid, user_id=wid).count() == K.HERZEN_JE_RUNDE
    finally:
        db.close()


def test_ganze_fahrt_bei_sportarten_mit_gesamt_profil():
    """SUP-Foil & Co. (Sportprofil hauptzahl=gesamt): die ganze Fahrt ist das Stueck, auch ohne erkannte Laeufe
    (07.12.2026: SUP-Foil-Sessions ohne Laeufe fehlten in der Auswahl der Runde)."""
    from types import SimpleNamespace
    from app.api import kunst as KA
    for sport in ("sup_paddle", "wingfoil", "efoil"):
        assert KA._laeufe(None, SimpleNamespace(sport_class=sport, id=0)) == [(0, KA.GANZE_FAHRT_BIS)]
    assert KA.GANZE_FAHRT_BIS < 2**53
