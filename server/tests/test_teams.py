"""Teams (31.10.2026, docs/TEAMS.md): Sichtbarkeit, Beitritt, Rechte, Freigabe, Bestenlisten, Loeschen."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone


def _konto(client, mail: str, name: str | None = None) -> tuple[int, dict]:
    r = client.post("/api/auth/register", json={"email": mail, "password": "supersecret"})
    kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
    if name:
        client.put("/api/auth/me", headers=kopf, json={"display_name": name})
    me = client.get("/api/auth/me", headers=kopf).json()
    return me["id"], kopf


def _laeufe_json(dists: list, pumps: list, dauern: list) -> str:
    """Laeufe passend zu den Summen-Spalten (Event-Wertung je Lauf, app/event_laeufe.py, rechnet aus segments_json)."""
    import json as _j
    out, t = [], 60.0
    for d, p, du in zip(dists, pumps, dauern):
        out.append({"t_start_session_ms": t * 1000, "t_end_session_ms": (t + du) * 1000, "distance_m": d,
                    "duration_s": du, "pumps": p})
        t += du + 300
    return _j.dumps(out)


def _session(uid: int, pumps: int, tage: int = 1, dist: float = 100.0, sport: str = "pumpfoil") -> int:
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        t = datetime.now(timezone.utc) - timedelta(days=tage)
        s = models.Session(session_uuid=secrets.token_hex(16), user_id=uid, started_at=t,
                           ended_at=t + timedelta(minutes=40), sport=sport, sport_class=sport,
                           is_pumpfoil=True, status="analyzed", data_quality="ok")
        db.add(s)
        db.commit()
        rest = max(300.0 - dist, 2.0) / 2
        db.add(models.AnalysisResult(session_id=s.id, algo_version="test", detection="model", num_runs=3,
                                     pump_count=pumps, foiling_distance_m=dist + 2 * rest, best_distance_m=dist,
                                     segments_json=_laeufe_json([dist, rest, rest],
                                                                [pumps - 2 * (pumps // 3), pumps // 3, pumps // 3],
                                                                [30.0, 20.0, 20.0])))
        db.commit()
        return s.id
    finally:
        db.close()


def _team(client, kopf, name: str) -> str:
    r = client.post("/api/teams", headers=kopf, json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()["slug"]


def _admin(client, mail: str) -> dict:
    from app import models
    from app.db import SessionLocal
    uid, kopf = _konto(client, mail)
    db = SessionLocal()
    try:
        db.get(models.User, uid).is_admin = True
        db.commit()
    finally:
        db.close()
    return kopf


def test_slug_aus_namen():
    from app import teams as T
    assert T.slug_aus("Illmensee Pumper") == "illmensee-pumper"
    assert T.slug_aus("Jäns Größte Crew!") == "jaens-groesste-crew"
    assert T.slug_aus("Lanškroun Dlouhý rybník") == "lanskroun-dlouhy-rybnik"
    assert T.slug_fehler("ab") == "slug_laenge"
    assert T.slug_fehler("admin") == "slug_reserviert"
    assert T.slug_fehler("a_b") == "slug_zeichen"
    assert T.slug_fehler("-abc") == "slug_zeichen"
    assert T.slug_fehler("illmeseepumper") is None
    assert T.initialen("Jan Kechel") == "JK" and T.initialen("ozelot") == "OZ" and T.initialen("") == "?"


def test_unbestaetigtes_team_fuer_fremde_unsichtbar(client):
    (_, ka), (_, kb) = _konto(client, "tm-a1@t.de"), _konto(client, "tm-b1@t.de")
    slug = _team(client, ka, "Geheimteam Eins")
    assert client.get(f"/api/teams/{slug}", headers=ka).json()["meine_rolle"] == "leiter"
    assert client.get(f"/api/teams/{slug}", headers=kb).status_code == 404
    assert client.post(f"/api/teams/{slug}/beitreten", headers=kb).status_code == 404
    assert slug not in {t["slug"] for t in client.get("/api/teams/liste", headers=kb).json()}
    assert client.get(f"/api/public/teams/{slug}").status_code == 404


def test_einladungslinks_join_und_apply(client):
    (_, ka), (ib, kb), (ic, kc) = (_konto(client, "tm-a2@t.de"), _konto(client, "tm-b2@t.de"),
                                   _konto(client, "tm-c2@t.de"))
    slug = _team(client, ka, "Linkteam Zwei")
    links = client.get(f"/api/teams/{slug}/einladungen", headers=ka).json()
    assert set(links) == {"join", "apply"} and links["join"] != links["apply"]
    # Derselbe Link bei erneutem Abruf (anzeigbar), auch nach Neustart der Abfrage.
    assert client.get(f"/api/teams/{slug}/einladungen", headers=ka).json() == links
    d = client.get(f"/api/teams/einladung/{links['join']}", headers=kb).json()
    assert d["art"] == "join" and d["slug"] == slug
    assert client.post(f"/api/teams/einladung/{links['join']}", headers=kb).json()["status"] == "aktiv"
    assert client.post(f"/api/teams/einladung/{links['apply']}", headers=kc).json()["status"] == "angefragt"
    # Anfrage: sieht das Team, aber keine Bestenlisten.
    assert client.get(f"/api/teams/{slug}", headers=kc).json()["mein_status"] == "angefragt"
    assert client.get(f"/api/teams/{slug}/bestenlisten", headers=kc).status_code == 403
    m = client.get(f"/api/teams/{slug}/mitglieder", headers=ka).json()
    assert [x["user_id"] for x in m["anfragen"]] == [ic]
    assert ib in {x["user_id"] for x in m["mitglieder"]}
    # Neu erzeugter Link: der alte gilt nicht mehr.
    neu = client.post(f"/api/teams/{slug}/einladungen/join/neu", headers=ka).json()["join"]
    assert neu != links["join"]
    assert client.get(f"/api/teams/einladung/{links['join']}", headers=kc).status_code == 404


def test_rechte_moderator(client):
    (_, ka), (ib, kb), (ic, kc), (idd, kd) = (_konto(client, "tm-a3@t.de"), _konto(client, "tm-b3@t.de"),
                                              _konto(client, "tm-c3@t.de"), _konto(client, "tm-d3@t.de"))
    slug = _team(client, ka, "Rechteteam Drei")
    links = client.get(f"/api/teams/{slug}/einladungen", headers=ka).json()
    for k in (kb, kc):
        client.post(f"/api/teams/einladung/{links['join']}", headers=k)
    client.post(f"/api/teams/einladung/{links['apply']}", headers=kd)
    assert client.put(f"/api/teams/{slug}/mitglieder/{ib}/rolle", headers=ka, json={"rolle": "moderator"}).status_code == 200
    # Moderator: annehmen ja, Einstellungen nein, Moderatoren/Leiter entfernen nein.
    assert client.get(f"/api/teams/{slug}", headers=kb).json()["anfragen_offen"] == 1    # Badge fuer Moderatoren
    assert client.get(f"/api/teams/{slug}", headers=kc).json()["anfragen_offen"] == 0    # Mitglieder sehen nichts
    anfrage = client.get(f"/api/teams/{slug}/mitglieder", headers=kb).json()["anfragen"][0]
    assert anfrage["user_id"] == idd and anfrage["profil"]["sessions"] == 0   # Spots/Sportarten fuer die Pruefung
    assert client.post(f"/api/teams/{slug}/mitglieder/{idd}/annehmen", headers=kb).status_code == 200
    assert client.put(f"/api/teams/{slug}", headers=kb, json={"name": "Gekapert"}).status_code == 403
    # Rollen aendern darf nur die Leitung, auch nicht der Moderator (Jan, 01.11.2026).
    assert client.put(f"/api/teams/{slug}/mitglieder/{ic}/rolle", headers=kb, json={"rolle": "moderator"}).status_code == 403
    assert client.put(f"/api/teams/{slug}/mitglieder/{ib}/rolle", headers=kb, json={"rolle": "leiter"}).status_code == 403
    assert client.post(f"/api/teams/{slug}/einladungen/join/neu", headers=kb).status_code == 403
    assert client.delete(f"/api/teams/{slug}/mitglieder/{idd}", headers=kb).status_code == 200
    # Events darf der Moderator anlegen und loeschen, ein einfaches Mitglied nicht (01.11.2026).
    from datetime import datetime, timedelta, timezone
    jetzt = datetime.now(timezone.utc)
    ev = {"titel": "Mod-Event", "start": (jetzt + timedelta(days=1)).isoformat(), "ende": (jetzt + timedelta(days=2)).isoformat(),
          "tafeln": [{"kennzahl": "distance", "sportart": "pumpfoil"}]}
    r = client.post(f"/api/teams/{slug}/events", headers=kb, json=ev)
    assert r.status_code == 200, r.text
    assert client.post(f"/api/teams/{slug}/events", headers=kc, json=ev).status_code == 403
    assert client.delete(f"/api/teams/{slug}/events/{r.json()['id']}", headers=kb).status_code == 200
    # Einfaches Mitglied darf gar nichts verwalten.
    assert client.get(f"/api/teams/{slug}/einladungen", headers=kc).status_code == 403
    assert client.delete(f"/api/teams/{slug}/mitglieder/{ib}", headers=kc).status_code == 403
    # Leiter kann nicht austreten, ohne zu uebergeben.
    assert client.post(f"/api/teams/{slug}/austreten", headers=ka).status_code == 409
    assert client.put(f"/api/teams/{slug}/mitglieder/{ic}/rolle", headers=ka, json={"rolle": "leiter"}).status_code == 200
    assert client.get(f"/api/teams/{slug}", headers=kc).json()["meine_rolle"] == "leiter"
    assert client.get(f"/api/teams/{slug}", headers=ka).json()["meine_rolle"] == "moderator"


def test_freigabe_nur_fuer_den_auftritt(client):
    (_, ka), (_, kb) = _konto(client, "tm-a4@t.de"), _konto(client, "tm-b4@t.de")
    adm = _admin(client, "tm-adm4@t.de")
    slug = _team(client, ka, "Freigabeteam Vier")
    client.put(f"/api/teams/{slug}", headers=ka, json={"beschreibung": "Wir pumpen.", "oeffentlich": True})
    assert client.post(f"/api/teams/{slug}/freigabe", headers=ka).json()["freigabe"] == "wartet"
    assert client.get("/api/admin/pending", headers=adm).json()["teams"] >= 1
    q = client.get("/api/admin/teams", headers=adm).json()
    tid = next(x["id"] for x in q if x["neu"]["slug"] == slug)
    assert client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True}).json()["freigabe"] == "frei"
    # Jetzt sichtbar fuer Fremde, in der Liste und ohne Login.
    assert client.get(f"/api/teams/{slug}", headers=kb).json()["name"] == "Freigabeteam Vier"
    eintrag = next(t for t in client.get("/api/teams/liste", headers=kb).json() if t["slug"] == slug)
    assert eintrag["sportarten"] == ["pumpfoil"]   # aus den Standard-Bestenlisten, ohne Doppelte
    assert client.get(f"/api/public/teams/{slug}").status_code == 200
    # Umbenennen: intern sofort, aussen erst nach neuer Freigabe; alte Adresse fuehrt weiter hin.
    r = client.put(f"/api/teams/{slug}", headers=ka, json={"name": "Neuer Name Vier", "slug": "neuer-name-vier"})
    assert r.json()["freigabe"] == "wartet" and r.json()["name"] == "Neuer Name Vier"
    aussen = client.get(f"/api/teams/{slug}", headers=kb).json()
    assert aussen["name"] == "Freigabeteam Vier" and aussen["slug"] == slug
    assert client.get("/api/teams/neuer-name-vier", headers=kb).json()["name"] == "Freigabeteam Vier"
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})
    assert client.get(f"/api/teams/{slug}", headers=kb).json()["slug"] == "neuer-name-vier"
    # Alte Adresse bleibt gesperrt, auch fuer andere.
    assert client.post("/api/teams", headers=kb, json={"name": "Dieb", "slug": slug}).status_code == 409


def test_bestenliste_bester_je_person_und_gastform(client):
    (ia, ka), (ib, kb) = _konto(client, "tm-a5@t.de", "Anna Alpha"), _konto(client, "tm-b5@t.de", "Bert")
    (ic, _kc) = _konto(client, "tm-c5@t.de")
    adm = _admin(client, "tm-adm5@t.de")
    slug = _team(client, ka, "Tafelteam Fuenf")
    links = client.get(f"/api/teams/{slug}/einladungen", headers=ka).json()
    client.post(f"/api/teams/einladung/{links['join']}", headers=kb)
    sa1, _sa2 = _session(ia, 500, tage=2), _session(ia, 200, tage=1)
    _session(ib, 300)
    _session(ic, 9999)                      # kein Mitglied -> zaehlt nicht
    client.put(f"/api/teams/{slug}/tafeln", headers=ka, json=[{"kennzahl": "session_pumps"}, {"kennzahl": "sum_pumps"}])
    d = client.get(f"/api/teams/{slug}/bestenlisten?period=30d", headers=kb).json()
    best, summe = d["tafeln"]
    assert [(z["user_id"], z["value"]) for z in best["zeilen"]] == [(ia, 500), (ib, 300)]
    assert best["zeilen"][0]["session_id"] == sa1 and best["zeilen"][0]["rang"] == 1
    assert [(z["user_id"], z["value"]) for z in summe["zeilen"]] == [(ia, 700), (ib, 300)]
    # Oeffentlich + freigegeben -> Gastform ohne Session/Spot/Avatar/Datum.
    client.put(f"/api/teams/{slug}", headers=ka, json={"oeffentlich": True})
    client.post(f"/api/teams/{slug}/freigabe", headers=ka)
    tid = next(x["id"] for x in client.get("/api/admin/teams", headers=adm).json() if x["neu"]["slug"] == slug)
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})
    g = client.get(f"/api/public/teams/{slug}?period=30d").json()
    z = g["tafeln"][0]["zeilen"][0]
    assert set(z) == {"rang", "name", "initialen", "value"} and z["initialen"] == "AA"
    # Nicht oeffentlich -> ohne Login weg, und Fremde sehen die Bestenlisten nicht.
    client.put(f"/api/teams/{slug}", headers=ka, json={"oeffentlich": False})
    assert client.get(f"/api/public/teams/{slug}").status_code == 404
    _ix, kx = _konto(client, "tm-x5@t.de")
    assert client.get(f"/api/teams/{slug}/bestenlisten", headers=kx).status_code == 403


def test_beitreten_knopf_zwei_schalter(client):
    (_, ka), (_, kb), (_, kc) = (_konto(client, "tm-a6@t.de"), _konto(client, "tm-b6@t.de"),
                                 _konto(client, "tm-c6@t.de"))
    adm = _admin(client, "tm-adm6@t.de")
    slug = _team(client, ka, "Knopfteam Sechs")
    client.post(f"/api/teams/{slug}/freigabe", headers=ka)
    tid = next(x["id"] for x in client.get("/api/admin/teams", headers=adm).json() if x["neu"]["slug"] == slug)
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})
    assert client.post(f"/api/teams/{slug}/beitreten", headers=kb).json()["status"] == "angefragt"
    client.put(f"/api/teams/{slug}", headers=ka, json={"automatisch_akzeptieren": True})
    assert client.post(f"/api/teams/{slug}/beitreten", headers=kc).json()["status"] == "aktiv"
    client.put(f"/api/teams/{slug}", headers=ka, json={"anmeldungen_zulassen": False})
    _i, kd = _konto(client, "tm-d6@t.de")
    assert client.post(f"/api/teams/{slug}/beitreten", headers=kd).status_code == 403


def test_loeschen_nur_mit_namen(client):
    (_, ka), (_, kb) = _konto(client, "tm-a7@t.de"), _konto(client, "tm-b7@t.de")
    slug = _team(client, ka, "Loeschteam Sieben")
    assert client.post(f"/api/teams/{slug}/loeschen", headers=ka, json={"name": "falsch"}).status_code == 422
    assert client.post(f"/api/teams/{slug}/loeschen", headers=ka, json={"name": "loeschteam  sieben"}).status_code == 200
    assert client.get(f"/api/teams/{slug}", headers=ka).status_code == 404
    assert client.post("/api/teams", headers=kb, json={"name": "Nachfolger", "slug": slug}).status_code == 409


def test_konto_loeschen_uebergibt_leitung(client):
    from app import loeschung, models
    from app.db import SessionLocal
    (ia, ka), (ib, kb) = _konto(client, "tm-a8@t.de"), _konto(client, "tm-b8@t.de")
    slug = _team(client, ka, "Erbteam Acht")
    solo = _team(client, ka, "Soloteam Acht")
    links = client.get(f"/api/teams/{slug}/einladungen", headers=ka).json()
    client.post(f"/api/teams/einladung/{links['join']}", headers=kb)
    db = SessionLocal()
    try:
        loeschung.konto_loeschen(db, db.get(models.User, ia))
    finally:
        db.close()
    assert client.get(f"/api/teams/{slug}", headers=kb).json()["meine_rolle"] == "leiter"
    db = SessionLocal()
    try:
        assert db.query(models.Team).filter_by(slug=solo).first() is None
    finally:
        db.close()


def test_unter_13_keine_teams(client):
    from app import models
    from app.db import SessionLocal
    ia, ka = _konto(client, "tm-a9@t.de")
    db = SessionLocal()
    try:
        db.get(models.User, ia).social_allowed = False
        db.commit()
    finally:
        db.close()
    assert client.get("/api/teams/mine", headers=ka).status_code == 403


# ------------------------------------------------------------------ Stufe 2 (31.10.2026) ----

def _team_mit(client, ka, kb, name):
    slug = _team(client, ka, name)
    links = client.get(f"/api/teams/{slug}/einladungen", headers=ka).json()
    client.post(f"/api/teams/einladung/{links['join']}", headers=kb)
    return slug, links


def test_team_chat_nur_fuer_aktive_mitglieder(client):
    (_, ka), (ib, kb), (_, kc), (_, kd) = (_konto(client, "tc-a1@t.de"), _konto(client, "tc-b1@t.de"),
                                           _konto(client, "tc-c1@t.de"), _konto(client, "tc-d1@t.de"))
    slug, links = _team_mit(client, ka, kb, "Chatteam Eins")
    scope = client.get(f"/api/teams/{slug}", headers=kb).json()["chat_scope"]
    assert scope and scope.startswith("team:")
    r = client.post(f"/api/chat?scope={scope}", headers=kb, json={"text": "Hallo Team"})
    assert r.status_code == 200, r.text
    assert [m["text"] for m in client.get(f"/api/chat?scope={scope}", headers=ka).json()] == ["Hallo Team"]
    # Fremde und offene Anfragen: kein Zugriff.
    assert client.get(f"/api/chat?scope={scope}", headers=kc).status_code == 403
    client.post(f"/api/teams/einladung/{links['apply']}", headers=kd)
    assert client.post(f"/api/chat?scope={scope}", headers=kd, json={"text": "rein?"}).status_code == 403
    assert client.get(f"/api/teams/{slug}", headers=kd).json()["chat_scope"] is None
    # Nie in der Entdeckungsliste fuer Fremde.
    assert scope not in {r["scope"] for r in client.get("/api/chat/active?limit=20", headers=kc).json()}
    # Ausgetreten: weg aus „Meine Chats", kein Lesen mehr.
    assert scope in {r["scope"] for r in client.get("/api/chat/rooms", headers=kb).json()}
    client.post(f"/api/teams/{slug}/austreten", headers=kb)
    assert scope not in {r["scope"] for r in client.get("/api/chat/rooms", headers=kb).json()}
    assert client.get(f"/api/chat?scope={scope}", headers=kb).status_code == 403


def test_team_loeschen_ist_weich_und_endgueltig_nimmt_chat_mit(client):
    from app import models
    from app import teams as T
    from app.db import SessionLocal
    (_, ka), (_, kb) = _konto(client, "tc-a2@t.de"), _konto(client, "tc-b2@t.de")
    slug, _l = _team_mit(client, ka, kb, "Chatteam Zwei")
    scope = client.get(f"/api/teams/{slug}", headers=ka).json()["chat_scope"]
    client.post(f"/api/chat?scope={scope}", headers=ka, json={"text": "eins"})
    client.post(f"/api/teams/{slug}/loeschen", headers=ka, json={"name": "Chatteam Zwei"})
    # Weich (01.11.2026): ueberall weg, Chat zu, aber noch in der DB.
    assert slug not in {t["slug"] for t in client.get("/api/teams/mine", headers=kb).json()}
    assert client.get(f"/api/chat?scope={scope}", headers=kb).status_code == 403
    db = SessionLocal()
    try:
        t = db.query(models.Team).filter_by(slug=slug).one()
        assert t.geloescht_am is not None
        assert db.query(models.ChatMessage).filter_by(scope=scope).count() == 1
        # Endgueltig (spaeterer Papierkorb) nimmt den Chat mit.
        T.team_loeschen(db, t)
        db.commit()
        assert db.query(models.ChatMessage).filter_by(scope=scope).count() == 0
        assert db.query(models.ChatRoomState).filter_by(scope=scope).count() == 0
    finally:
        db.close()


def test_statistik_summen(client):
    (ia, ka), (ib, kb) = _konto(client, "tc-a3@t.de"), _konto(client, "tc-b3@t.de")
    slug, _l = _team_mit(client, ka, kb, "Statteam Drei")
    _session(ia, 100)
    _session(ib, 50)
    d = client.get(f"/api/teams/{slug}/statistik?period=30d", headers=kb).json()
    assert d["sessions"] == 2 and d["pumps"] == 150 and d["runs"] == 6 and d["aktive"] == 2 and d["mitglieder"] == 2
    _ix, kx = _konto(client, "tc-x3@t.de")
    assert client.get(f"/api/teams/{slug}/statistik", headers=kx).status_code == 404


def test_logbuch_nur_bei_echtem_rekord(client):
    from app import models, teams as T
    from app.db import SessionLocal
    (ia, ka), (ib, kb) = _konto(client, "tc-a4@t.de", "Alma"), _konto(client, "tc-b4@t.de", "Ben")
    slug, _l = _team_mit(client, ka, kb, "Logteam Vier")
    client.put(f"/api/teams/{slug}/tafeln", headers=ka, json=[{"kennzahl": "session_pumps"}, {"kennzahl": "sum_pumps"}])
    _session(ia, 100)

    def lauf():
        db = SessionLocal()
        try:
            T._cache.clear()
            T.logbuch_snapshot(db)
        finally:
            db.close()

    lauf()
    lb = client.get(f"/api/teams/{slug}/logbuch", headers=kb).json()
    assert {(e["kennzahl"], e["user_id"], e["vorher_user_id"]) for e in lb} == {("session_pumps", ia, None), ("sum_pumps", ia, None)}
    # Nichts Neues -> kein Eintrag.
    lauf()
    assert len(client.get(f"/api/teams/{slug}/logbuch", headers=kb).json()) == 2
    # Alma waechst in der Summe allein weiter: kein Eintrag. Ben bricht den Session-Rekord: Eintrag.
    _session(ia, 20)
    _session(ib, 110)          # Bestwert 110 > 100, Summe 110 < 120
    lauf()
    lb = client.get(f"/api/teams/{slug}/logbuch", headers=kb).json()
    assert len(lb) == 3 and lb[0]["kennzahl"] == "session_pumps" and lb[0]["user_id"] == ib
    assert lb[0]["vorher_user_id"] == ia and lb[0]["vorher_wert"] == 100 and lb[0]["wert"] == 110
    # Ben ueberholt in der Summe (110 + 100 > 120): Eintrag fuer sum_pumps.
    _session(ib, 100)
    lauf()
    lb = client.get(f"/api/teams/{slug}/logbuch", headers=kb).json()
    assert lb[0]["kennzahl"] == "sum_pumps" and lb[0]["user_id"] == ib and lb[0]["vorher_user_id"] == ia
    db = SessionLocal()
    try:
        assert db.query(models.TeamRekord).filter_by(team_id=client.get(f"/api/teams/{slug}", headers=ka).json()["id"]).count() == 2
    finally:
        db.close()


# ------------------------------------------------------------------ Stufe 3: Events ----

def test_event_fenster_einfrieren_abzeichen(client):
    from app import loeschung, models, teams as T
    from app.db import SessionLocal
    (ia, ka), (ib, kb) = _konto(client, "te-a1@t.de", "Eva"), _konto(client, "te-b1@t.de", "Finn")
    (_ix, kx) = _konto(client, "te-x1@t.de")
    adm = _admin(client, "te-adm1@t.de")
    slug, _l = _team_mit(client, ka, kb, "Eventteam Eins")
    jetzt = datetime.now(timezone.utc)
    start, ende = jetzt - timedelta(days=3), jetzt - timedelta(hours=2)
    _session(ia, 300, tage=5)                 # vor dem Fenster -> zaehlt nicht
    _session(ia, 120, tage=2)
    _session(ib, 200, tage=2)
    body = {"titel": "Pump-Wochenende", "start": start.isoformat(), "ende": ende.isoformat(),
            "zeitzone": "Europe/Berlin", "tafeln": [{"kennzahl": "session_pumps"}]}
    assert client.post(f"/api/teams/{slug}/events", headers=kb, json=body).status_code == 403
    r = client.post(f"/api/teams/{slug}/events", headers=ka, json=body)
    assert r.status_code == 200, r.text
    eid = r.json()["id"]
    # Ende vorbei, aber < 24 h: noch Auswertung (live gerechnet).
    ev = next(e for e in client.get(f"/api/teams/{slug}/events", headers=kb).json() if e["id"] == eid)
    assert ev["status"] == "auswertung"
    assert [(z["user_id"], z["value"]) for z in ev["tafeln"][0]["zeilen"]] == [(ib, 200), (ia, 120)]
    assert client.get(f"/api/teams/{slug}/events", headers=kx).status_code == 404
    # 24 h nach dem Ende einfrieren -> spaetere Sessions im Fenster aendern nichts mehr.
    db = SessionLocal()
    try:
        e = db.get(models.TeamEvent, eid)
        assert T.event_einfrieren(db, e, jetzt=ende + timedelta(hours=25)) is True
        db.commit()
    finally:
        db.close()
    _session(ia, 999, tage=2)
    ev = next(e for e in client.get(f"/api/teams/{slug}/events", headers=kb).json() if e["id"] == eid)
    assert ev["status"] == "beendet" and ev["tafeln"][0]["zeilen"][0]["user_id"] == ib
    assert client.put(f"/api/teams/{slug}/events/{eid}", headers=ka, json=body).status_code == 409
    # Abzeichen erst, wenn das Team freigegeben ist.
    assert client.get(f"/api/community/foiler/{ib}", headers=ka).json()["team_abzeichen"] == []
    client.post(f"/api/teams/{slug}/freigabe", headers=ka)
    tid = next(x["id"] for x in client.get("/api/admin/teams", headers=adm).json() if x["neu"]["slug"] == slug)
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})
    abz = client.get(f"/api/community/foiler/{ib}", headers=ka).json()["team_abzeichen"]
    assert [(a["rang"], a["event"], a["team"]) for a in abz] == [(1, "Pump-Wochenende", "Eventteam Eins")]
    # Kontoloeschung entfernt die Zeile aus dem eingefrorenen Ergebnis, Eva rueckt auf.
    db = SessionLocal()
    try:
        loeschung.konto_loeschen(db, db.get(models.User, ib))
    finally:
        db.close()
    ev = next(e for e in client.get(f"/api/teams/{slug}/events", headers=ka).json() if e["id"] == eid)
    assert [(z["user_id"], z["rang"]) for z in ev["tafeln"][0]["zeilen"]] == [(ia, 1)]
    # Eingefroren: ueber die API nicht loeschbar (Jan, 09.11.2026), nur von Hand in der DB.
    assert client.get(f"/api/community/foiler/{ia}", headers=ka).json()["team_abzeichen"]
    assert client.delete(f"/api/teams/{slug}/events/{eid}", headers=ka).status_code == 409
    # Weich geloescht (von Hand): aus Liste und Abzeichen weg, in der DB noch da; ebenso das ganze Team.
    db = SessionLocal()
    try:
        db.get(models.TeamEvent, eid).geloescht_am = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()
    assert eid not in {e["id"] for e in client.get(f"/api/teams/{slug}/events", headers=ka).json()}
    assert client.get(f"/api/community/foiler/{ia}", headers=ka).json()["team_abzeichen"] == []
    db = SessionLocal()
    try:
        assert db.get(models.TeamEvent, eid).geloescht_am is not None
    finally:
        db.close()
    client.post(f"/api/teams/{slug}/loeschen", headers=ka, json={"name": "Eventteam Eins"})
    assert client.get(f"/api/public/teams/{slug}").status_code == 404
    assert slug not in {t["slug"] for t in client.get("/api/teams/liste", headers=ka).json()}


def test_event_nur_an_spots_und_pruefungen(client):
    from app import models
    from app.db import SessionLocal
    (ia, ka), (ib, kb) = _konto(client, "te-a2@t.de"), _konto(client, "te-b2@t.de")
    slug, _l = _team_mit(client, ka, kb, "Eventteam Zwei")
    db = SessionLocal()
    try:
        sp = models.Spot(name="Eventsee Zwei", name_source="manual")
        db.add(sp)
        db.commit()
        spot_id = sp.id
    finally:
        db.close()
    s_am_spot = _session(ia, 50, tage=1)
    _session(ib, 500, tage=1)
    db = SessionLocal()
    try:
        db.get(models.Session, s_am_spot).spot_id = spot_id
        db.commit()
    finally:
        db.close()
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Nur am See", "start": (jetzt - timedelta(days=2)).isoformat(),
            "ende": (jetzt + timedelta(days=1)).isoformat(), "tafeln": [{"kennzahl": "session_pumps"}],
            "spot_ids": [spot_id]}
    eid = client.post(f"/api/teams/{slug}/events", headers=ka, json=body).json()["id"]
    ev = next(e for e in client.get(f"/api/teams/{slug}/events", headers=kb).json() if e["id"] == eid)
    assert ev["status"] == "laeuft" and [z["user_id"] for z in ev["tafeln"][0]["zeilen"]] == [ia]
    # Ende vor Start, ohne Zeitzone, unbekannte Kennzahl: abgelehnt.
    schlecht = dict(body, ende=(jetzt - timedelta(days=3)).isoformat())
    assert client.post(f"/api/teams/{slug}/events", headers=ka, json=schlecht).status_code == 422
    ohne_tz = dict(body, start="2026-11-12T10:00:00", ende="2026-11-13T18:00:00")
    assert client.post(f"/api/teams/{slug}/events", headers=ka, json=ohne_tz).status_code == 422
    assert client.post(f"/api/teams/{slug}/events", headers=ka, json=dict(body, tafeln=[{"kennzahl": "x"}])).status_code == 422
    assert client.delete(f"/api/teams/{slug}/events/{eid}", headers=ka).status_code == 200


def _png(w: int, h: int) -> bytes:
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), (30, 80, 160)).save(b, format="PNG")
    return b.getvalue()


def test_teambild_pruefung_freigabe_und_entfernen(client):
    (_, ka), (_, kb) = _konto(client, "tm-a-bn@t.de"), _konto(client, "tm-b-bn@t.de")
    adm = _admin(client, "tm-adm-bn@t.de")
    slug = _team(client, ka, "Bannerteam")
    hoch = lambda w, h: client.post(f"/api/teams/{slug}/banner", headers=ka,   # noqa: E731
                                    files={"file": ("b.png", _png(w, h), "image/png")})
    assert hoch(600, 200).json()["detail"] == "bild_zu_klein"
    assert hoch(1000, 800).json()["detail"] == "bild_zu_hoch"
    assert client.post(f"/api/teams/{slug}/banner", headers=kb,
                       files={"file": ("b.png", _png(1600, 500), "image/png")}).status_code in (403, 404)
    r = hoch(2400, 750).json()
    assert r["banner_url"] and r["banner_fokus"] == "50,50"
    client.put(f"/api/teams/{slug}", headers=ka, json={"oeffentlich": True, "banner_fokus": "30,70"})
    client.post(f"/api/teams/{slug}/freigabe", headers=ka)
    tid = next(x["id"] for x in client.get("/api/admin/teams", headers=adm).json() if x["neu"]["slug"] == slug)
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})
    aussen = client.get(f"/api/public/teams/{slug}").json()
    assert aussen["banner_url"] == r["banner_url"] and aussen["banner_fokus"] == "30,70"
    # Fokus aendern braucht keine neue Freigabe; ein neues Bild schon.
    assert client.put(f"/api/teams/{slug}", headers=ka, json={"banner_fokus": "50,20"}).json()["freigabe"] == "frei"
    neu = hoch(1600, 500).json()["banner_url"]
    assert client.get(f"/api/public/teams/{slug}").json()["banner_url"] == r["banner_url"]
    assert client.get(f"/api/teams/{slug}", headers=ka).json()["banner_url"] == neu
    # Entfernen wirkt sofort auch aussen.
    client.delete(f"/api/teams/{slug}/banner", headers=ka)
    assert client.get(f"/api/public/teams/{slug}").json()["banner_url"] is None


def test_eventbild_einzeln_und_oeffentlich(client):
    from datetime import datetime, timedelta, timezone
    (_, ka), (_, kb) = _konto(client, "te-a-bn@t.de"), _konto(client, "te-b-bn@t.de")
    adm = _admin(client, "te-adm-bn@t.de")
    slug = _team(client, ka, "Eventbildteam")
    jetzt = datetime.now(timezone.utc)
    ev = client.post(f"/api/teams/{slug}/events", headers=ka, json={
        "titel": "Bild-Event", "start": (jetzt + timedelta(days=1)).isoformat(), "ende": (jetzt + timedelta(days=2)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "sportart": "pumpfoil"}]}).json()
    r = client.post(f"/api/teams/{slug}/events/{ev['id']}/banner", headers=ka, files={"file": ("b.png", _png(1600, 500), "image/png")})
    assert r.status_code == 200 and r.json()["banner_url"]
    assert client.put(f"/api/teams/{slug}/events/{ev['id']}/banner", headers=ka, json={"fokus": "20,80"}).json()["banner_fokus"] == "20,80"
    assert client.get(f"/api/teams/{slug}/events/{ev['id']}", headers=ka).json()["banner_url"] == r.json()["banner_url"]
    # Ohne oeffentliches, freigegebenes Team: kein oeffentliches Event.
    assert client.get(f"/api/public/teams/{slug}/events/{ev['id']}").status_code == 404
    client.put(f"/api/teams/{slug}", headers=ka, json={"oeffentlich": True})
    client.post(f"/api/teams/{slug}/freigabe", headers=ka)
    tid = next(x["id"] for x in client.get("/api/admin/teams", headers=adm).json() if x["neu"]["slug"] == slug)
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})
    pub = client.get(f"/api/public/teams/{slug}/events/{ev['id']}").json()
    assert pub["event"]["titel"] == "Bild-Event" and pub["event"]["banner_url"] == r.json()["banner_url"]   # ohne Freigabe (Jan)
    assert client.delete(f"/api/teams/{slug}/events/{ev['id']}/banner", headers=ka).json()["banner_url"] is None


def test_event_ohne_datei_uploads(client):
    """Je Event einstellbar: von Hand hochgeladene Dateien (fit-/imp-) zaehlen nicht, Kontoverknuepfungen schon."""
    from datetime import datetime, timedelta, timezone
    from app import models
    from app.db import SessionLocal
    (ia, ka), (ib, kb) = _konto(client, "te-a-of@t.de", "Uhr Ute"), _konto(client, "te-b-of@t.de", "Datei Dirk")
    slug, _l = _team_mit(client, ka, kb, "Dateiteam")
    sa, sb = _session(ia, 100, tage=1, dist=150.0), _session(ib, 100, tage=1, dist=300.0)
    db = SessionLocal()
    try:
        db.get(models.Session, sa).session_uuid = "suunto-" + secrets.token_hex(8)   # Kontoverknuepfung
        db.get(models.Session, sb).session_uuid = "fit-" + secrets.token_hex(8)      # Datei von Hand
        db.commit()
    finally:
        db.close()
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Ohne Dateien", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt - timedelta(hours=1)).isoformat(),
            "tafeln": [{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False}]}
    mit = client.post(f"/api/teams/{slug}/events", headers=ka, json=body).json()
    ohne = client.post(f"/api/teams/{slug}/events", headers=ka, json={**body, "ohne_dateien": True}).json()
    assert {z["user_id"] for z in mit["tafeln"][0]["zeilen"]} == {ia, ib}
    assert [z["user_id"] for z in ohne["tafeln"][0]["zeilen"]] == [ia] and ohne["ohne_dateien"] is True
    assert mit["teambild_zeigen"] is True                       # Standard: Teambild als Rueckfall
    assert client.post(f"/api/teams/{slug}/events", headers=ka, json={**body, "teambild_zeigen": False}).json()["teambild_zeigen"] is False


def test_event_gesamtsummen(client):
    """Gesamtsummen ueber alle Teilnehmer (01.11.2026): nur die angeklickten, auch fuer Gaeste, beim Einfrieren fest."""
    from app import models, teams as T
    from app.db import SessionLocal
    (ia, ka), (ib, kb) = _konto(client, "te-a-sum@t.de", "Summen Sara"), _konto(client, "te-b-sum@t.de", "Summen Sven")
    slug, _l = _team_mit(client, ka, kb, "Summenteam")
    _session(ia, 300, tage=6)                 # vor dem Fenster
    _session(ia, 120, tage=2)
    _session(ib, 200, tage=2)
    jetzt = datetime.now(timezone.utc)
    ende = jetzt - timedelta(hours=2)
    body = {"titel": "Summen", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": ende.isoformat(),
            "tafeln": [{"kennzahl": "session_pumps", "accel_only": False}]}
    assert client.post(f"/api/teams/{slug}/events", headers=ka, json={**body, "summen": ["quatsch"]}).status_code == 422
    leer = client.post(f"/api/teams/{slug}/events", headers=ka, json=body).json()
    assert leer["summen_auswahl"] == [] and leer["summen"] == {}
    ev = client.post(f"/api/teams/{slug}/events", headers=ka,
                     json={**body, "summen": ["aktive", "pumps", "distance_m"]}).json()
    assert ev["summen_auswahl"] == ["pumps", "distance_m", "aktive"]
    assert ev["summen"] == {"pumps": 320, "distance_m": 600.0, "aktive": 2}
    # Abwaehlen per PUT
    r = client.put(f"/api/teams/{slug}/events/{ev['id']}", headers=ka, json={**body, "summen": ["runs"]})
    assert r.json()["summen"] == {"runs": 6}
    db = SessionLocal()
    try:
        e = db.get(models.TeamEvent, ev["id"])
        assert T.event_einfrieren(db, e, jetzt=ende + timedelta(hours=25)) is True
        db.commit()
    finally:
        db.close()
    _session(ib, 50, tage=2)
    fest = client.get(f"/api/teams/{slug}/events/{ev['id']}", headers=kb).json()
    assert fest["status"] == "beendet" and fest["summen"] == {"runs": 6}


def test_event_austritt_nach_ende_aendert_nichts(client):
    """Jan, 01.11.2026: wer nach dem Event austritt, bleibt in den Bestenlisten; wer danach beitritt, kommt nicht hinein.
    Waehrend das Event laeuft, zaehlt die aktuelle Mitgliederliste."""
    (ia, ka), (ib, kb), (ic, kc) = (_konto(client, "te-a-aus@t.de", "Aus Anna"), _konto(client, "te-b-aus@t.de", "Aus Ben"),
                                    _konto(client, "te-c-aus@t.de", "Aus Cem"))
    slug, links = _team_mit(client, ka, kb, "Austrittteam")
    _session(ia, 120, tage=2)
    _session(ib, 200, tage=2)
    _session(ic, 500, tage=2)
    jetzt = datetime.now(timezone.utc)
    tafel = [{"kennzahl": "session_pumps", "accel_only": False}]
    vorbei = client.post(f"/api/teams/{slug}/events", headers=ka, json={
        "titel": "Vorbei", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt - timedelta(hours=1)).isoformat(),
        "tafeln": tafel, "summen": ["pumps", "aktive"]}).json()
    laeuft = client.post(f"/api/teams/{slug}/events", headers=ka, json={
        "titel": "Laeuft", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": tafel}).json()
    assert client.post(f"/api/teams/{slug}/austreten", headers=kb).status_code == 200
    client.post(f"/api/teams/einladung/{links['join']}", headers=kc)

    def zeilen(eid):
        ev = client.get(f"/api/teams/{slug}/events/{eid}", headers=ka).json()
        return [z["user_id"] for z in ev["tafeln"][0]["zeilen"]], ev
    ids, ev = zeilen(vorbei["id"])
    assert ids == [ib, ia] and ev["summen"] == {"pumps": 320, "aktive": 2}
    assert zeilen(laeuft["id"])[0] == [ic, ia]


def test_event_verlaengert_zaehlt_wieder_aktuelle_mitglieder(client):
    """Jan, 02.11.2026: Ende eines vorbeigegangenen Events verlaengert — wer nach dem alten Ende beigetreten war, fehlte."""
    (ia, ka), (ib, kb) = _konto(client, "te-a-verl@t.de", "Verl Anna"), _konto(client, "te-b-verl@t.de", "Verl Ben")
    slug = _team(client, ka, "Verlaengerteam")
    links = client.get(f"/api/teams/{slug}/einladungen", headers=ka).json()
    _session(ia, 120, tage=2)
    _session(ib, 300, tage=2)
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Verlaengert", "start": (jetzt - timedelta(days=3)).isoformat(),
            "ende": (jetzt - timedelta(hours=1)).isoformat(), "tafeln": [{"kennzahl": "session_pumps", "accel_only": False}]}
    ev = client.post(f"/api/teams/{slug}/events", headers=ka, json=body).json()
    client.post(f"/api/teams/einladung/{links['join']}", headers=kb)      # Beitritt NACH dem Ende -> Teilnehmer festgehalten
    zeilen = lambda: [z["user_id"] for z in client.get(f"/api/teams/{slug}/events/{ev['id']}", headers=ka).json()["tafeln"][0]["zeilen"]]
    assert zeilen() == [ia]
    body["ende"] = (jetzt + timedelta(days=1)).isoformat()
    assert client.put(f"/api/teams/{slug}/events/{ev['id']}", headers=ka, json=body).status_code == 200
    assert zeilen() == [ib, ia]


def test_event_nur_gesamtsummen(client):
    """Ein Event darf ganz ohne Bestenliste sein, wenn Gesamtsummen gewaehlt sind; dann eigene Sportart/Bewegungsdaten."""
    (ia, ka), (ib, kb) = _konto(client, "te-a-nur@t.de", "Nur Nora"), _konto(client, "te-b-nur@t.de", "Nur Nepomuk")
    slug, _l = _team_mit(client, ka, kb, "Nur-Summen-Team")
    from app import models
    from app.db import SessionLocal
    _session(ia, 120, tage=2)
    sb = _session(ib, 200, tage=2)
    db = SessionLocal()
    try:
        db.query(models.AnalysisResult).filter_by(session_id=sb).one().detection = "gps_only"
        db.commit()
    finally:
        db.close()
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Gemeinsam pumpen", "start": (jetzt - timedelta(days=3)).isoformat(),
            "ende": (jetzt + timedelta(days=1)).isoformat(), "tafeln": []}
    r = client.post(f"/api/teams/{slug}/events", headers=ka, json=body)
    assert r.status_code == 422 and r.json()["detail"] == "event_leer"
    assert client.post(f"/api/teams/{slug}/events", headers=ka,
                       json={**body, "summen": ["pumps"], "summen_sportart": "quatsch"}).status_code == 422
    ev = client.post(f"/api/teams/{slug}/events", headers=ka, json={**body, "summen": ["pumps", "aktive"]}).json()
    assert ev["tafeln"] == [] and ev["summen"] == {"pumps": 320, "aktive": 2} and ev["summen_sportart"] == "pumpfoil"
    # Nur mit Bewegungsdaten: Nepomuks GPS-only-Session faellt raus
    r = client.put(f"/api/teams/{slug}/events/{ev['id']}", headers=ka,
                   json={**body, "summen": ["pumps"], "summen_accel_only": True}).json()
    assert r["summen_accel_only"] is True and r["summen"] == {"pumps": 120}


def test_community_aktuelle_events(client, monkeypatch):
    """Community-Seite: laufende und bald beginnende Events — seit 06.11.2026 NUR globale (aus dem offiziellen Team);
    Team-Events stehen nur auf der Teamseite."""
    (_ia, ka), (_ib, kb), (_ic, kc) = (_konto(client, "te-a-com@t.de"), _konto(client, "te-b-com@t.de"),
                                       _konto(client, "te-c-com@t.de"))
    slug, _l = _team_mit(client, ka, kb, "Communityteam")
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    _freigeben(client, _admin(client, "te-adm-com@t.de"), ka, slug)   # das offizielle Team ist freigegeben
    jetzt = datetime.now(timezone.utc)
    tafel = [{"kennzahl": "sum_pumps"}]

    def ev(titel, start, ende, glob=True):
        return client.post(f"/api/teams/{slug}/events", headers=ka, json={
            "titel": titel, "start": (jetzt + start).isoformat(), "ende": (jetzt + ende).isoformat(), "tafeln": tafel,
            "global_event": glob}).json()["id"]
    laeuft = ev("Laeuft", timedelta(hours=-1), timedelta(days=1))
    bald = ev("Bald", timedelta(days=2), timedelta(days=3))
    ev("Spaeter", timedelta(days=5), timedelta(days=6))       # Vorschau 10 Tage (19.11.2026)
    ev("Zu spaet", timedelta(days=11), timedelta(days=12))    # mehr als 10 Tage hin: noch nicht
    ev("Vorbei", timedelta(days=-3), timedelta(hours=-1))
    ev("Fertig", timedelta(days=-3), timedelta(hours=-60))    # 2,5 Tage nach Ende: noch zu sehen (3 Tage, 09.11.2026)
    ev("Alt", timedelta(days=-5), timedelta(hours=-73))       # mehr als 3 Tage nach Ende: weg
    ev("Intern", timedelta(hours=-1), timedelta(days=1), glob=False)
    for kopf in (kb, kc):   # auch Fremde: globale Events gelten fuer alle
        liste = client.get("/api/teams/liste/events", headers=kopf).json()
        titel = [(e["titel"], e["status"], e["global"]) for e in liste if e["team"]["slug"] == slug]
        # Beendet, aber noch nicht eingefroren („Results pending") bleibt stehen (08.11.2026).
        assert [x[0] for x in titel] == ["Laeuft", "Vorbei", "Fertig", "Bald", "Spaeter"] and {laeuft, bald}
        assert titel[0][1:] == ("laeuft", True) and titel[1][1:] == ("auswertung", True) and titel[3][1:] == ("kommend", True)


def test_event_uebersicht_seitenweise(client, monkeypatch):
    """Alle Events, seitenweise: laufende, dann kommende, dann vergangene (zuletzt beendete zuerst) — nur globale."""
    (_ia, ka), (_ib, kb) = _konto(client, "te-a-ueb@t.de"), _konto(client, "te-b-ueb@t.de")
    slug, _l = _team_mit(client, ka, kb, "Uebersichtteam")
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    jetzt = datetime.now(timezone.utc)

    def ev(titel, start, ende, glob=True):
        client.post(f"/api/teams/{slug}/events", headers=ka, json={
            "titel": titel, "start": (jetzt + start).isoformat(), "ende": (jetzt + ende).isoformat(),
            "tafeln": [{"kennzahl": "sum_pumps"}], "global_event": glob})
    ev("Alt", timedelta(days=-9), timedelta(days=-8))
    ev("Spaet", timedelta(days=9), timedelta(days=10))
    ev("Neu vorbei", timedelta(days=-3), timedelta(days=-2))
    ev("Laeuft", timedelta(hours=-1), timedelta(hours=5))
    ev("Bald", timedelta(days=1), timedelta(days=2))
    ev("Team intern", timedelta(hours=-1), timedelta(hours=5), glob=False)

    def titel(n):
        """Alle Seiten durchblaettern (wie das Endlos-Scrollen). Nur die erste Seite reichte im vollen Lauf nicht: globale
        Events frueherer Tests (laufende, kommende, juengst beendete) stehen davor und schoben die vergangenen hier hinaus."""
        aus, offset = [], 0
        while True:
            seite = client.get(f"/api/teams/liste/events/alle?offset={offset}&n={n}", headers=kb).json()
            aus += [e["titel"] for e in seite if e["team"]["slug"] == slug]
            if len([e for e in seite if not e.get("heimat")]) < n:   # Partner-Kacheln (nur Seite 1) zaehlen nicht mit
                return aus
            offset += n
    assert titel(50) == ["Laeuft", "Bald", "Spaet", "Neu vorbei", "Alt"]
    assert titel(2) == ["Laeuft", "Bald", "Spaet", "Neu vorbei", "Alt"]      # Seitengrenzen verlieren/doppeln nichts


def test_globales_event_alle_teamwertung_und_teamfilter(client, monkeypatch):
    """Globales Event (06.11.2026): jeder mit passenden Sessions zaehlt, ohne Beitritt; Team-Rangliste aus den besten N
    Mitgliedern freigegebener Teams mit oeffentlichen Bestenlisten; Filter „mein Team"; nur im offiziellen Team."""
    adm = _admin(client, "glob-adm@t.de")
    (io, ko) = _konto(client, "glob-off@t.de", "Offiziell Olga")
    (ia, ka), (ib, kb), (ic, kc) = (_konto(client, "glob-a@t.de", "Gina A"), _konto(client, "glob-b@t.de", "Gabi B"),
                                    _konto(client, "glob-c@t.de", "Gert C"))
    offiziell = _team(client, ko, "Pumpfoil Offiziell")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    client.put(f"/api/teams/{offiziell}", headers=ko, json={"oeffentlich": False})   # intern reicht
    # Ein normales Team mit A und B, freigegeben und oeffentlich; C in keinem Team.
    slug, _l = _team_mit(client, ka, kb, "Globalteam")
    _freigeben(client, adm, ka, slug)
    _session(ia, 300, tage=1)
    _session(ib, 100, tage=1)
    _session(ic, 500, tage=1)
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Pump-November", "start": (jetzt - timedelta(days=2)).isoformat(),
            "ende": (jetzt + timedelta(days=1)).isoformat(),
            "tafeln": [{"kennzahl": "sum_pumps", "accel_only": False}], "global_event": True, "team_wertung_n": 1}
    # Ein normales Team darf nicht global
    assert client.post(f"/api/teams/{slug}/events", headers=ka, json=body).status_code == 403
    ev = client.post(f"/api/teams/{offiziell}/events", headers=ko, json=body)
    assert ev.status_code == 200, ev.text
    eid = ev.json()["id"]
    # C (in keinem Team, nicht Mitglied des offiziellen) sieht das Event und steht darin.
    sicht = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=kc)
    assert sicht.status_code == 200, sicht.text
    tf = sicht.json()["tafeln"][0]
    unsere = {"Gert C", "Gina A", "Gabi B"}   # andere Tests legen auch Sessions im Fenster an
    namen = [(z["name"], z["value"]) for z in tf["zeilen"] if z["name"] in unsere]
    assert namen == [("Gert C", 500), ("Gina A", 300), ("Gabi B", 100)]
    # Team-Rangliste: beste 1 -> 300 (nicht 400); das offizielle Team steht nicht darin.
    assert [(x["slug"], x["value"], x["fahrer"], x["teilnehmer"]) for x in tf["teams"]] == [(slug, 300, 1, 2)]
    # Filter „mein Team": nur A und B, Rang aus der Gesamtwertung.
    mein = client.get(f"/api/teams/{offiziell}/events/{eid}?team={slug}", headers=ka).json()["tafeln"][0]["zeilen"]
    raenge = {z["name"]: z["rang"] for z in tf["zeilen"]}
    assert [(z["name"], z["rang"]) for z in mein] == [("Gina A", raenge["Gina A"]), ("Gabi B", raenge["Gabi B"])]
    # Community: global, das offizielle Team selbst taucht nicht in „Alle Teams" auf.
    assert any(e["id"] == eid and e["global"] for e in client.get("/api/teams/liste/events", headers=kc).json())
    assert offiziell not in {t["slug"] for t in client.get("/api/teams/liste", headers=kc).json()}
    # Gast-Link funktioniert, obwohl das offizielle Team nicht oeffentlich ist.
    assert client.get(f"/api/public/teams/{offiziell}/events/{eid}").status_code == 200
    # Ein Team-Event des offiziellen Teams (nicht global) bleibt fuer Fremde zu.
    intern = client.post(f"/api/teams/{offiziell}/events", headers=ko,
                         json={**body, "titel": "Intern", "global_event": False}).json()["id"]
    assert client.get(f"/api/teams/{offiziell}/events/{intern}", headers=kc).status_code == 403


def test_team_herkunft_land_kontinent_erde(client):
    """Herkunft je Team (03.11.2026): Land, Kontinent mit k:-Praefix oder die ganze Erde; ohne Freigabe sofort sichtbar."""
    _, kopf = _konto(client, "herkunft@t.de")
    slug = _team(client, kopf, "Herkunft Test")
    for rein, raus in (("pl", "PL"), ("k:EU", "k:eu"), ("k:earth", "k:earth"), ("", None)):
        r = client.put(f"/api/teams/{slug}", headers=kopf, json={"land": rein})
        assert r.status_code == 200, r.text
        assert client.get(f"/api/teams/{slug}", headers=kopf).json()["land"] == raus
    assert client.put(f"/api/teams/{slug}", headers=kopf, json={"land": "k:mars"}).status_code == 422
    assert client.put(f"/api/teams/{slug}", headers=kopf, json={"land": "POL"}).status_code == 422


def _freigeben(client, adm, ka, slug):
    client.put(f"/api/teams/{slug}", headers=ka, json={"oeffentlich": True})
    client.post(f"/api/teams/{slug}/freigabe", headers=ka)
    tid = next(x["id"] for x in client.get("/api/admin/teams", headers=adm).json() if x["neu"]["slug"] == slug)
    client.post(f"/api/admin/teams/{tid}", headers=adm, json={"ok": True})


def test_team_vergleich_beste_n(client):
    """Team-Bestenlisten (03.11.2026): je Kennzahl Summe der besten N Fahrer; nur freigegebene, oeffentliche Teams."""
    from app import models
    from app.db import SessionLocal
    adm = _admin(client, "tv-adm@t.de")
    konten = [_konto(client, f"tv-{i}@t.de") for i in range(3)]
    db = SessionLocal()
    db.query(models.RateEvent).delete()                       # Registrieren ist auf 5 je Stunde begrenzt
    db.commit()
    db.close()
    konten += [_konto(client, f"tv-{i}@t.de") for i in range(3, 6)]
    (ia, ka), (ib, kb), (ic, kc), (id_, kd), (ie, ke), (ig, kg) = konten
    gross = _team(client, ka, "Vergleich Gross")
    links = client.get(f"/api/teams/{gross}/einladungen", headers=ka).json()
    for k in (kb, kc, kd):
        client.post(f"/api/teams/einladung/{links['join']}", headers=k)
    klein = _team(client, ke, "Vergleich Klein")
    privat = _team(client, kg, "Vergleich Privat")          # nie freigegeben -> taucht nicht auf
    _freigeben(client, adm, ka, gross)
    _freigeben(client, adm, ke, klein)
    for uid, p in ((ia, 400), (ib, 300), (ic, 200), (id_, 100), (ie, 600), (ig, 5000)):
        _session(uid, p)
    _session(ia, 50, tage=40)                                 # ausserhalb von 30 Tagen

    def stand(top):
        d = client.get(f"/api/teams/liste/vergleich?period=30d&top={top}", headers=kb).json()
        assert d["top"] == top
        return {x["slug"]: x for x in d["teams"]}

    s3 = stand(3)
    assert privat not in s3
    assert s3[gross]["pumps"] == 900 and s3[gross]["pumps_fahrer"] == 3 and s3[gross]["aktive"] == 4
    assert s3[klein]["pumps"] == 600 and s3[klein]["sessions"] == 1 and s3[klein]["runs"] == 3
    s5 = stand(5)
    assert s5[gross]["pumps"] == 1000 and s5[gross]["sessions"] == 4 and s5[gross]["distance_m"] == 1200.0
    assert client.get("/api/teams/liste/vergleich?top=7", headers=kb).json()["top"] == 5   # nur 3/5/10
    # Je Sportart (05.11.2026): eine Foil-Scoot-Session zaehlt nur dort, nicht bei Pumpfoil.
    _session(ie, 77, sport="foil_scoot")
    assert stand(5)[klein]["pumps"] == 600
    d = client.get("/api/teams/liste/vergleich?period=30d&top=5&sport=foil_scoot", headers=kb).json()
    assert d["sport"] == "foil_scoot" and {x["slug"]: x["pumps"] for x in d["teams"]} == {klein: 77}
    assert client.get("/api/teams/liste/vergleich?sport=quatsch", headers=kb).json()["sport"] == "pumpfoil"


def test_events_meiner_teams(client, monkeypatch):
    """Community unter den globalen (06.11.2026): Team-Events der eigenen Teams, nicht die fremder, keine globalen."""
    (_ia, ka), (_ib, kb), (_ic, kc) = (_konto(client, "te-a-mei@t.de"), _konto(client, "te-b-mei@t.de"),
                                       _konto(client, "te-c-mei@t.de"))
    slug, _l = _team_mit(client, ka, kb, "Meineteam")
    jetzt = datetime.now(timezone.utc)

    def ev(titel, start, ende):
        client.post(f"/api/teams/{slug}/events", headers=ka, json={
            "titel": titel, "start": (jetzt + start).isoformat(), "ende": (jetzt + ende).isoformat(),
            "tafeln": [{"kennzahl": "sum_pumps"}]})
    ev("Spaeter", timedelta(days=20), timedelta(days=21))
    ev("Laeuft", timedelta(hours=-1), timedelta(hours=5))
    ev("Gestern vorbei", timedelta(days=-2), timedelta(days=-1))
    ev("Lange vorbei", timedelta(days=-20), timedelta(days=-19))
    titel = [e["titel"] for e in client.get("/api/teams/liste/events/meine", headers=kb).json()]
    assert titel == ["Laeuft", "Spaeter", "Gestern vorbei"]
    assert client.get("/api/teams/liste/events/meine", headers=kc).json() == []


def test_globales_event_opt_out(client, monkeypatch):
    """Profil › Privatsphaere „nicht an globalen Events teilnehmen" (06.11.2026): fehlt in Bestenliste und Summen."""
    from app import teams as T
    adm = _admin(client, "glob-opt-adm@t.de")
    (_io, ko) = _konto(client, "glob-opt-off@t.de", "Opt Offiziell")
    (ia, ka), (ib, kb) = _konto(client, "glob-opt-a@t.de", "Opt Anna"), _konto(client, "glob-opt-b@t.de", "Opt Bert")
    offiziell = _team(client, ko, "Opt Offiziell Team")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    _session(ia, 300, tage=1)
    _session(ib, 200, tage=1)
    jetzt = datetime.now(timezone.utc)
    ev = client.post(f"/api/teams/{offiziell}/events", headers=ko, json={
        "titel": "Opt", "start": (jetzt - timedelta(days=2)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "sum_pumps", "accel_only": False}], "global_event": True}).json()
    namen = lambda: {z["name"] for z in client.get(f"/api/teams/{offiziell}/events/{ev['id']}", headers=ka).json()["tafeln"][0]["zeilen"]}
    assert {"Opt Anna", "Opt Bert"} <= namen()
    assert client.put("/api/settings", headers=kb, json={"global_events_aus": True}).status_code == 200
    T._GLOBAL_AUS["zeit"] = 0.0
    T._cache.clear()
    assert "Opt Bert" not in namen() and "Opt Anna" in namen()


def test_globales_event_endstand_fest(client, monkeypatch):
    """Endstand fest (08.11.2026, Jan: „der snapshot muss alles snapshotten"): wer nach dem Ende eines globalen Events
    austritt oder das Team umstellt, aendert weder Team-Rangliste noch Wappen; eingefroren auch Spots und Eventbild."""
    from app import models, teams as T
    from app.db import SessionLocal
    db = SessionLocal()
    db.query(models.RateEvent).delete()                       # Registrieren ist auf 5 je Stunde begrenzt
    db.commit()
    db.close()
    adm = _admin(client, "fest-adm@t.de")
    (_io, ko) = _konto(client, "fest-off@t.de", "Fest Olga")
    (ia, ka), (ib, kb) = _konto(client, "fest-a@t.de", "Fest A"), _konto(client, "fest-b@t.de", "Fest B")
    offiziell = _team(client, ko, "Fest Offiziell")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    slug, _l = _team_mit(client, ka, kb, "Festteam")
    client.put(f"/api/teams/{slug}", headers=ka, json={"land": "de"})
    _freigeben(client, adm, ka, slug)
    _session(ia, 300, tage=1)
    _session(ib, 100, tage=1)
    jetzt = datetime.now(timezone.utc)
    ende = jetzt - timedelta(hours=2)
    body = {"titel": "Fest-Wochenende", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": ende.isoformat(),
            "tafeln": [{"kennzahl": "sum_pumps", "accel_only": False}], "global_event": True, "team_wertung_n": 0}
    eid = client.post(f"/api/teams/{offiziell}/events", headers=ko, json=body).json()["id"]

    def stand():
        tf = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["tafeln"][0]
        team = next(x for x in tf["teams"] if x["slug"] == slug)
        wappen = {z["name"]: [w["slug"] for w in z["teams"]] for z in tf["zeilen"] if z["name"] in ("Fest A", "Fest B")}
        return team["value"], team["teilnehmer"], team["land"], wappen

    vorher = stand()
    assert vorher == (400, 2, "DE", {"Fest A": [slug], "Fest B": [slug]})
    # Nach dem Ende: B tritt aus, das Team stellt das Land um — Auswertung und Endstand bleiben.
    assert client.post(f"/api/teams/{slug}/austreten", headers=kb).status_code == 200
    client.put(f"/api/teams/{slug}", headers=ka, json={"land": "pl"})
    assert stand() == vorher
    db = SessionLocal()
    try:
        assert T.event_einfrieren(db, db.get(models.TeamEvent, eid), jetzt=ende + timedelta(hours=25)) is True
        db.commit()
    finally:
        db.close()
    assert stand() == vorher
    # Eingefroren: Eventbild nicht mehr aenderbar.
    assert client.put(f"/api/teams/{offiziell}/events/{eid}/banner", headers=ko,
                      json={"fokus": "10,10"}).status_code == 409
    assert client.delete(f"/api/teams/{offiziell}/events/{eid}/banner", headers=ko).status_code == 409


def test_event_kachel_bild(client, monkeypatch):
    """Kachel-Bild (10.11.2026): Eventbild, sonst Teambild (wenn das Event es zeigt), sonst keins."""
    (_ia, ka), (_ib, kb) = _konto(client, "te-a-bild@t.de"), _konto(client, "te-b-bild@t.de")
    slug, _l = _team_mit(client, ka, kb, "Bildteam")
    monkeypatch.setenv("TEAM_GLOBAL", slug)
    jetzt = datetime.now(timezone.utc)

    def ev(titel, **extra):
        return client.post(f"/api/teams/{slug}/events", headers=ka, json={
            "titel": titel, "start": (jetzt - timedelta(hours=1)).isoformat(),
            "ende": (jetzt + timedelta(days=1)).isoformat(), "tafeln": [{"kennzahl": "sum_pumps"}],
            "global_event": True, **extra}).json()["id"]
    eig, team, ohne = ev("Eigenes"), ev("Teambild"), ev("Ohne", teambild_zeigen=False)
    from app.db import SessionLocal
    from app import models
    db = SessionLocal()
    t = db.query(models.Team).filter(models.Team.slug == slug).one()
    t.banner_url, t.banner_fokus = "/media/teams/team.webp", "20,30"
    e = db.get(models.TeamEvent, eig)
    e.banner_url, e.banner_fokus = "/media/teams/event.webp", "60,40"
    db.commit()
    db.close()
    liste = {x["id"]: x for x in client.get("/api/teams/liste/events", headers=ka).json()}
    assert (liste[eig]["banner_url"], liste[eig]["banner_fokus"]) == ("/media/teams/event.webp", "60,40")
    assert (liste[team]["banner_url"], liste[team]["banner_fokus"]) == ("/media/teams/team.webp", "20,30")
    assert liste[ohne]["banner_url"] is None


def test_primaeres_team_und_wahl_je_event(client, monkeypatch):
    """Primaeres Team (10.11.2026): wer in zwei Teams ist, zaehlt in globalen Events nur fuer eines — ohne Wahl das
    groessere, sonst das primaere, je Event ueberschreibbar bis zum Ende."""
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    db.query(models.RateEvent).delete()                       # Registrieren ist begrenzt
    db.commit()
    db.close()
    adm = _admin(client, "prim-adm@t.de")
    (_io, ko) = _konto(client, "prim-off@t.de")
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    (ia, ka), (ib, kb), (ic, kc), (id_, kd) = (_konto(client, "prim-a@t.de", "Pia A"), _konto(client, "prim-b@t.de"),
                                               _konto(client, "prim-c@t.de"), _konto(client, "prim-d@t.de"))
    offiziell = _team(client, ko, "Prim Offiziell")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    gross, _l = _team_mit(client, kb, ka, "Prim Gross")      # B leitet, A ist drin
    client.post(f"/api/teams/einladung/{client.get(f'/api/teams/{gross}/einladungen', headers=kb).json()['join']}",
                headers=kc)                                    # 3 Mitglieder
    klein, _l2 = _team_mit(client, kd, ka, "Prim Klein")      # 2 Mitglieder, A auch hier
    _freigeben(client, adm, kb, gross)
    _freigeben(client, adm, kd, klein)
    _session(ia, 300, tage=1)
    jetzt = datetime.now(timezone.utc)
    ev = client.post(f"/api/teams/{offiziell}/events", headers=ko, json={
        "titel": "Prim-Event", "start": (jetzt - timedelta(days=2)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "sum_pumps", "accel_only": False}], "global_event": True, "team_wertung_n": 1}).json()
    eid = ev["id"]

    def teams_mit_a():
        tf = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["tafeln"][0]
        return sorted(x["slug"] for x in tf["teams"] if x["slug"] in (gross, klein) and x["value"] == 300)

    # ohne Wahl: das groessere Team
    assert teams_mit_a() == [gross]
    mine = {x["slug"]: x for x in client.get("/api/teams/mine", headers=ka).json()}
    assert mine[gross]["primaer"] and not mine[klein]["primaer"] and mine[klein]["wertbar"]
    # primaeres Team setzen
    assert client.put(f"/api/teams/{klein}/primaer", headers=ka).status_code == 200
    assert teams_mit_a() == [klein]
    # Wahl fuer dieses Event schlaegt das primaere Team
    mt = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["mein_team"]
    tid_gross = next(x["id"] for x in mt["auswahl"] if x["slug"] == gross)
    assert mt["effektiv"] != tid_gross and mt["aenderbar"]
    r = client.put(f"/api/teams/{offiziell}/events/{eid}/mein-team", headers=ka, json={"team_id": tid_gross})
    assert r.status_code == 200 and r.json()["effektiv"] == tid_gross
    assert teams_mit_a() == [gross]
    # zurueck auf das primaere
    client.put(f"/api/teams/{offiziell}/events/{eid}/mein-team", headers=ka, json={"team_id": None})
    assert teams_mit_a() == [klein]
    # das primaere Team verlassen -> automatisch wieder das andere (Jan, 10.11.2026)
    assert client.post(f"/api/teams/{klein}/austreten", headers=ka).status_code == 200
    assert teams_mit_a() == [gross]
    assert {x["slug"]: x["primaer"] for x in client.get("/api/teams/mine", headers=ka).json()}[gross]
    # fremdes Team geht nicht
    fremd = _team(client, kc, "Prim Fremd")
    tid_fremd = client.get(f"/api/teams/{fremd}", headers=kc).json()["id"]
    assert client.put(f"/api/teams/{offiziell}/events/{eid}/mein-team", headers=ka,
                      json={"team_id": tid_fremd}).status_code == 409
    # 6 h vor dem Ende nicht mehr aenderbar (Jan, 10.11.2026) — auch nicht ueber das primaere Team
    db = SessionLocal()
    e = db.get(models.TeamEvent, eid)
    e.ende = jetzt + timedelta(hours=5)
    db.commit()
    db.close()
    r = client.put(f"/api/teams/{offiziell}/events/{eid}/mein-team", headers=ka, json={"team_id": tid_gross})
    assert r.status_code == 409 and r.json()["detail"] == "teamwahl_geschlossen"
    # wieder in Klein, primaeres Team auf Klein: dieses Event bleibt bei Gross (festgeschrieben)
    client.post(f"/api/teams/einladung/{_l2['join']}", headers=ka)
    assert client.put(f"/api/teams/{klein}/primaer", headers=ka).status_code == 200
    assert teams_mit_a() == [gross]
    assert client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["mein_team"]["aenderbar"] is False


def test_primaer_markierung_auch_fuer_nicht_zaehlende_teams(client, monkeypatch):
    """Jan, 11.11.2026: der Stern ist nur eine Markierung — waehlbar an jedem Team mit aktiver Mitgliedschaft ausser dem
    offiziellen. Zaehlt das markierte in globalen Events nicht (nicht freigegeben), gilt dort weiter die Standardregel."""
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    adm = _admin(client, "mark-adm@t.de")
    (_io, ko) = _konto(client, "mark-off@t.de")
    (ia, ka), (ib, kb) = _konto(client, "mark-a@t.de"), _konto(client, "mark-b@t.de")
    offiziell = _team(client, ko, "Mark Offiziell")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    client.post(f"/api/teams/einladung/{client.get(f'/api/teams/{offiziell}/einladungen', headers=ko).json()['join']}",
                headers=ka)
    frei, _l = _team_mit(client, kb, ka, "Mark Frei")
    _freigeben(client, adm, kb, frei)
    privat = _team(client, ka, "Mark Privat")                 # nicht freigegeben -> zaehlt nicht
    mine = {x["slug"]: x for x in client.get("/api/teams/mine", headers=ka).json()}
    assert mine[frei]["primaer"] and mine[privat]["waehlbar"] and not mine[privat]["wertbar"]
    assert not mine[offiziell]["waehlbar"]
    assert client.put(f"/api/teams/{privat}/primaer", headers=ka).status_code == 200
    mine = {x["slug"]: x for x in client.get("/api/teams/mine", headers=ka).json()}
    assert mine[privat]["primaer"] and not mine[frei]["primaer"]
    db = SessionLocal()
    try:
        from app.teams import meine_wertbaren
        assert meine_wertbaren(db, ia)["effektiv"] == db.query(models.Team.id).filter_by(slug=frei).scalar()
    finally:
        db.close()
    assert client.put(f"/api/teams/{offiziell}/primaer", headers=ka).status_code == 409


def test_primaer_wird_gespeichert_und_wechselt_nicht_still(client, monkeypatch):
    """Jan, 11.11.2026: das primaere Team wird gespeichert, sobald es eine Rolle spielt — wird waehrend eines laufenden
    Events ein anderes Team groesser oder tritt man einem groesseren bei, bleibt die Zuordnung."""
    from app import models
    from app.db import SessionLocal
    import secrets as _s
    _z = _s.token_hex(3)
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    adm = _admin(client, f"fest{_z}-adm@t.de")
    (_io, ko) = _konto(client, f"fest{_z}-off@t.de")
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    (ia, ka), (ib, kb), (ic, kc) = _konto(client, f"fest{_z}-a@t.de"), _konto(client, f"fest{_z}-b@t.de"), _konto(client, f"fest{_z}-c@t.de")
    offiziell = _team(client, ko, f"Fest Offiziell {_z}")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    erst, _l = _team_mit(client, kb, ka, f"Fest Erst {_z}")          # A ist in „Erst" (2 Mitglieder)
    _freigeben(client, adm, kb, erst)
    _session(ia, 300, tage=1)
    jetzt = datetime.now(timezone.utc)
    ev = client.post(f"/api/teams/{offiziell}/events", headers=ko, json={
        "titel": "Fest-Event", "start": (jetzt - timedelta(days=2)).isoformat(), "ende": (jetzt + timedelta(days=2)).isoformat(),
        "tafeln": [{"kennzahl": "sum_pumps", "accel_only": False}], "global_event": True, "team_wertung_n": 1}).json()
    eid = ev["id"]
    eigene: set = {erst}

    def team_von_a():
        tf = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["tafeln"][0]
        return [x["slug"] for x in tf["teams"] if x["value"] == 300 and x["slug"] in eigene]

    assert team_von_a() == [erst]
    # 1. A tritt mitten im Event einem GROESSEREN, freigegebenen Team bei -> bleibt bei „Erst" (gespeichert)
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    (_id, kd), (_ie, ke) = _konto(client, f"fest{_z}-d@t.de"), _konto(client, f"fest{_z}-e@t.de")
    gross = _team(client, kc, f"Fest Gross {_z}")
    eigene.add(gross)
    for k in (kd, ke):
        client.post(f"/api/teams/einladung/{client.get(f'/api/teams/{gross}/einladungen', headers=kc).json()['join']}", headers=k)
    _freigeben(client, adm, kc, gross)                          # 3 Mitglieder
    client.post(f"/api/teams/einladung/{client.get(f'/api/teams/{gross}/einladungen', headers=kc).json()['join']}", headers=ka)
    mine = {x["slug"]: x for x in client.get("/api/teams/mine", headers=ka).json()}
    assert mine[erst]["primaer_gewaehlt"] and not mine[gross]["primaer"]
    assert team_von_a() == [erst]
    # 2. „Gross" waechst weiter -> nichts aendert sich
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    (_if, kf) = _konto(client, f"fest{_z}-f@t.de")
    client.post(f"/api/teams/einladung/{client.get(f'/api/teams/{gross}/einladungen', headers=kc).json()['join']}", headers=kf)
    assert team_von_a() == [erst]
    # 3. „Erst" verlassen -> das groesste der verbleibenden wird gespeichert
    assert client.post(f"/api/teams/{erst}/austreten", headers=ka).status_code == 200
    mine = {x["slug"]: x for x in client.get("/api/teams/mine", headers=ka).json()}
    assert mine[gross]["primaer_gewaehlt"]
    assert team_von_a() == [gross]


def test_referee_board_vier_augen_und_wirkung(client, monkeypatch):
    """Referee Board (16.11.2026): Entwurf ohne Wirkung, Veroeffentlichen nur aus „zur Pruefung" (ein Referee reicht), dann faellt der
    Lauf aus der Wertung und steht oeffentlich; Aufheben bringt ihn zurueck. Nicht-Referees sehen das Board nicht."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    adm1 = _admin(client, "ref-adm1@t.de")
    adm2 = _admin(client, "ref-adm2@t.de")
    (_io, ko) = _konto(client, "ref-off@t.de", "Ref Offiziell")
    (ia, ka) = _konto(client, "ref-a@t.de", "Ref Anna")
    offiziell = _team(client, ko, "Ref Offiziell Team")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm1, ko, offiziell)
    sid = _session(ia, 300, tage=1, dist=150.0)
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{offiziell}/events", headers=ko, json={
        "titel": "Ref", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}], "global_event": True}).json()["id"]

    def wert():
        T._cache.clear()
        z = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["tafeln"][0]["zeilen"]
        return next((r["value"] for r in z if r["name"] == "Ref Anna"), None)
    assert wert() == 150.0
    assert client.get(f"/api/teams/{offiziell}/events/{eid}/referee", headers=ka).status_code == 403
    board = client.get(f"/api/teams/{offiziell}/events/{eid}/referee", headers=adm1).json()
    kand = next(k for k in board["kandidaten"] if k["session_id"] == sid)
    k = client.post(f"/api/teams/{offiziell}/events/{eid}/referee", headers=adm1, json={
        "session_id": sid, "lauf_start_ms": kand["lauf_start_ms"], "grund": "messfehler",
        "kommentar_oeffentlich": "GPS-Sprung", "notiz_intern": "nur intern"}).json()
    assert k["status"] == "entwurf" and wert() == 150.0                       # Entwurf wirkt nicht
    url = f"/api/teams/{offiziell}/events/{eid}/referee/{k['id']}"
    assert client.patch(url, headers=adm1, json={"status": "veroeffentlicht"}).status_code == 409   # erst zur Pruefung
    assert client.patch(url, headers=adm1, json={"status": "offen"}).json()["status"] == "offen"
    assert client.post(url + "/kommentare", headers=adm2, json={"text": "sehe ich auch so"}).json()["kommentare"][0]["text"]
    pub = client.patch(url, headers=adm1, json={"status": "veroeffentlicht"}).json()   # allein moeglich (Jan)
    assert pub["status"] == "veroeffentlicht" and pub["wirkung"]["vorher"]
    assert wert() == 75.0                                                      # naechstbester Lauf (rest = 75 m)
    oeff = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()["korrekturen"]
    assert oeff[0]["kommentar_oeffentlich"] == "GPS-Sprung" and "notiz_intern" not in oeff[0]
    assert client.patch(url, headers=adm1, json={"grund": "sonstiges"}).status_code == 409          # Grund fest
    b = client.patch(url, headers=adm1, json={"kommentar_oeffentlich": "GPS-Sprung bei 1:20"}).json()   # Kommentar: ja
    assert b["bearbeitet_am"] and b["kommentare"][-1]["text"].startswith("[oeffentlich vorher] GPS-Sprung")
    assert client.patch(url, headers=adm1, json={"status": "aufgehoben"}).json()["status"] == "aufgehoben"
    assert wert() == 150.0


def test_referee_nach_festschreiben_frist(client, monkeypatch):
    """Festgeschriebenes Event: Veroeffentlichen schreibt den Endstand neu (Festschreib-Zeit bleibt); nach 24 h nicht mehr."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    adm1 = _admin(client, "reff-adm1@t.de")
    adm2 = _admin(client, "reff-adm2@t.de")
    (_io, ko) = _konto(client, "reff-off@t.de", "Reff Offiziell")
    (ia, ka) = _konto(client, "reff-a@t.de", "Reff Anna")
    offiziell = _team(client, ko, "Reff Offiziell Team")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm1, ko, offiziell)
    sid = _session(ia, 300, tage=2, dist=150.0)
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{offiziell}/events", headers=ko, json={
        "titel": "Reff", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt - timedelta(hours=6)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}], "global_event": True}).json()["id"]
    ev = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()      # friert ein (Ende + 4 h vorbei)
    assert next(r["value"] for r in ev["tafeln"][0]["zeilen"] if r["name"] == "Reff Anna") == 150.0
    db = SessionLocal(); fest = db.get(models.TeamEvent, eid).eingefroren_am; db.close()
    assert fest is not None
    kand = next(k for k in client.get(f"/api/teams/{offiziell}/events/{eid}/referee", headers=adm1).json()["kandidaten"]
                if k["session_id"] == sid)
    k = client.post(f"/api/teams/{offiziell}/events/{eid}/referee", headers=adm1, json={
        "session_id": sid, "lauf_start_ms": kand["lauf_start_ms"], "grund": "andere_sportart"}).json()
    url = f"/api/teams/{offiziell}/events/{eid}/referee/{k['id']}"
    client.patch(url, headers=adm1, json={"status": "offen"})
    assert client.patch(url, headers=adm2, json={"status": "veroeffentlicht"}).status_code == 200
    T._cache.clear()
    ev = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=ka).json()
    assert next(r["value"] for r in ev["tafeln"][0]["zeilen"] if r["name"] == "Reff Anna") == 75.0
    db = SessionLocal(); e = db.get(models.TeamEvent, eid)
    assert e.eingefroren_am == fest
    e.eingefroren_am = jetzt - timedelta(hours=25); db.commit(); db.close()            # Frist abgelaufen
    assert client.patch(url, headers=adm1, json={"status": "aufgehoben"}).status_code == 409
    assert client.patch(url, headers=adm1, json={"kommentar_oeffentlich": "spaet"}).status_code == 409   # auch Kommentar


def test_teilnehmer_melden_einmal_je_lauf(client, monkeypatch):
    """Teilnehmer markieren Laeufe ANDERER zur Pruefung (16.11.2026): Entwurf im Board, nur einmal je Lauf, nicht den eigenen,
    nur wer in der Wertung steht, nur bis zum Festschreiben."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    adm = _admin(client, "mel-adm@t.de")
    (_io, ko) = _konto(client, "mel-off@t.de", "Mel Offiziell")
    (ia, ka), (ib, kb), (ic, kc) = (_konto(client, "mel-a@t.de", "Mel Anna"), _konto(client, "mel-b@t.de", "Mel Bert"),
                                    _konto(client, "mel-c@t.de", "Mel Carl"))
    offiziell = _team(client, ko, "Mel Offiziell Team")
    monkeypatch.setenv("TEAM_GLOBAL", offiziell)
    _freigeben(client, adm, ko, offiziell)
    sa = _session(ia, 300, tage=1, dist=150.0)
    _session(ib, 300, tage=1, dist=120.0)
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{offiziell}/events", headers=ko, json={
        "titel": "Mel", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}], "global_event": True}).json()["id"]
    T._cache.clear()
    ev = client.get(f"/api/teams/{offiziell}/events/{eid}", headers=kb).json()
    assert ev["melden"]["erlaubt"] is True
    assert client.get(f"/api/teams/{offiziell}/events/{eid}", headers=kc).json()["melden"]["erlaubt"] is False   # nicht in Wertung
    z = next(r for r in ev["tafeln"][0]["zeilen"] if r["name"] == "Mel Anna")
    url = f"/api/teams/{offiziell}/events/{eid}/melden"
    body = {"session_id": sa, "run_idx": z["run_idx"], "grund": "andere_sportart", "text": "sieht nach Wing aus"}
    assert client.post(url, headers=ka, json=body).status_code == 409                # eigener Lauf
    assert client.post(url, headers=kc, json=body).status_code == 403                # nicht in der Wertung
    r = client.post(url, headers=kb, json=body)
    assert r.status_code == 200 and [sa, z["run_idx"]] in r.json()["gemeldet"] and [sa, z["run_idx"]] in r.json()["gesperrt"]
    assert client.post(url, headers=kb, json=body).status_code == 409                # nur einmal je Lauf
    board = client.get(f"/api/teams/{offiziell}/events/{eid}/referee", headers=adm).json()
    k = board["korrekturen"][0]
    assert k["status"] == "entwurf" and k["von_teilnehmer"] and k["notiz_intern"] == "sieht nach Wing aus"
    db = SessionLocal(); e = db.get(models.TeamEvent, eid); e.ende = jetzt - timedelta(hours=5); db.commit(); db.close()
    assert client.post(url, headers=kb, json={**body, "run_idx": 0}).status_code == 409   # nach Ende + 4 h vorbei


def test_festschreiben_haelt_stand_fest(client, monkeypatch):
    """Endstand nachvollziehbar (16.11.2026): beim Festschreiben Regel-Fassung, Wertungsregel, Erkennungs-Versionen."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    db = SessionLocal(); db.query(models.RateEvent).delete(); db.commit(); db.close()
    (ia, ka), (ib, kb) = _konto(client, "stand-a@t.de", "Stand A"), _konto(client, "stand-b@t.de", "Stand B")
    slug, _l = _team_mit(client, ka, kb, "Standteam")
    _session(ia, 300, tage=2, dist=150.0)
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{slug}/events", headers=ka, json={
        "titel": "Stand", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt - timedelta(hours=6)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}]}).json()["id"]
    ev = client.get(f"/api/teams/{slug}/events/{eid}", headers=ka).json()
    st = ev["stand"]
    assert st and st["regeln"] == T.REGELN_STAND and st["wertung"] == "je-lauf-1" and sum(st["erkennung"].values()) == 1
    assert any(a["key"] == "referee" for a in st["regeln_text"]["abschnitte"])     # Wortlaut (Englisch) mit festgehalten


def test_event_mehrerer_teams(client, monkeypatch):
    """Events unter mehreren Teams (16.11.2026): einladen + annehmen, dann zaehlen die Mitglieder des eingeladenen Teams,
    Team-Wertung wie global; sichtbar nur fuer Beteiligte; Entfernen nimmt sie wieder heraus."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    db = SessionLocal(); db.query(models.RateEvent).delete(); db.commit(); db.close()
    (ia, ka), (ib, kb), (ic, kc) = (_konto(client, "mt-a@t.de", "MT Anna"), _konto(client, "mt-b@t.de", "MT Bert"),
                                    _konto(client, "mt-c@t.de", "MT Carl"))
    ta, tb = _team(client, ka, "MT Gastgeber"), _team(client, kb, "MT Gast")
    _team(client, kc, "MT Fremd")
    _session(ia, 300, tage=1, dist=150.0)
    _session(ib, 300, tage=1, dist=120.0)
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{ta}/events", headers=ka, json={
        "titel": "Liga", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}]}).json()["id"]

    def namen(k):
        T._cache.clear()
        r = client.get(f"/api/teams/{ta}/events/{eid}", headers=k)
        return r.status_code, ({z["name"] for z in r.json()["tafeln"][0]["zeilen"]} if r.status_code == 200 else None)
    assert namen(ka) == (200, {"MT Anna"})
    assert client.post(f"/api/teams/{ta}/events/{eid}/teams", headers=kb, json={"team": tb}).status_code in (403, 404)   # nur Gastgeber
    tbs = client.post(f"/api/teams/{ta}/events/{eid}/teams", headers=ka, json={"team": tb}).json()["teams_beteiligt"]
    assert [x["status"] for x in tbs] == ["ausrichtend", "eingeladen"]
    assert namen(ka)[1] == {"MT Anna"}                                     # erst nach dem Annehmen
    def marker(k, slug):
        return next(x["anfragen"] for x in client.get("/api/teams/mine", headers=k).json() if x["slug"] == slug)
    assert marker(kb, tb) == 1                                             # Einladung zaehlt beim Team-Marker mit
    einl = client.get(f"/api/teams/{tb}/event-einladungen", headers=kb).json()
    assert einl[0]["event_id"] == eid and einl[0]["status"] == "eingeladen"
    assert client.post(f"/api/teams/{tb}/event-einladungen/{eid}", headers=kb, json={"annehmen": True}).json()["status"] == "angenommen"
    assert marker(kb, tb) == 0
    assert namen(ka)[1] == {"MT Anna", "MT Bert"} and namen(kb)[1] == {"MT Anna", "MT Bert"}
    assert namen(kc)[0] == 404                                             # fremdes Team sieht es nicht
    ev = client.get(f"/api/teams/{ta}/events/{eid}", headers=kb).json()
    assert ev["mehrteam"] and {x["slug"] for x in ev["tafeln"][0]["teams"]} == {ta, tb}
    liste_b = client.get(f"/api/teams/{tb}/events", headers=kb).json()
    assert any(x["id"] == eid and x["team_slug"] == ta for x in liste_b)    # auf der Seite des Gast-Teams, verlinkt zum Gastgeber
    assert any(x["id"] == eid for x in client.get("/api/teams/liste/events/meine", headers=kb).json())
    client.delete(f"/api/teams/{ta}/events/{eid}/teams/{tb}", headers=ka)
    assert namen(ka)[1] == {"MT Anna"} and namen(kb)[0] in (403, 404)


def test_session_events_nur_passende_sportart(client, monkeypatch):
    """Event-Badge an der Session nur, wenn das Event eine Tafel oder Summen fuer DEREN Sportart hat (16.11.2026: eine
    Wingfoil-Session bekam das Badge, weil das Event Pumpfoil-Gesamtsummen hatte)."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    ia, ka = _konto(client, "se-a@t.de", "SE Anna")
    ta = _team(client, ka, "SE Team")
    pf = _session(ia, 30, tage=1)
    wf = _session(ia, 30, tage=1, sport="wingfoil")
    jetzt = datetime.now(timezone.utc)
    r = client.post(f"/api/teams/{ta}/events", headers=ka, json={
        "titel": "Sprint", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}], "summen": ["aktive"]})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        eid = r.json()["id"]
        assert eid in [x["id"] for x in T.session_events(db, db.get(models.Session, pf), ia)]
        assert eid not in [x["id"] for x in T.session_events(db, db.get(models.Session, wf), ia)]
    finally:
        db.close()


def test_global_vorschlagen(client, monkeypatch):
    """Als globales Event vorschlagen (16.11.2026): freigegebenes Team schlaegt vor (>= 3 Tage vor Start), Admin nimmt an
    -> global, bleibt beim Team (promoted_by), Wertung gesperrt bis auf Beschreibung; Referee = Team + Moderation des
    offiziellen Teams; Team-Wertung zaehlt das ausrichtende Team mit; Marker bis die Leitung das Event oeffnet."""
    from app import models, teams as T
    from app.db import SessionLocal
    monkeypatch.setenv("EVENT_JE_LAUF", "1")
    db = SessionLocal(); db.query(models.RateEvent).delete(); db.commit(); db.close()
    adm = _admin(client, "gv-adm@t.de")
    (ia, ka), (io, ko), (ib, kb) = (_konto(client, "gv-a@t.de", "GV Anna"), _konto(client, "gv-o@t.de", "GV Olga"),
                                    _konto(client, "gv-b@t.de", "GV Bert"))
    ta = _team(client, ka, "GV Ausrichter")
    og = _team(client, ko, "GV Offiziell")
    monkeypatch.setenv("TEAM_GLOBAL", og)
    jetzt = datetime.now(timezone.utc)
    body = {"titel": "Herbst-Cup", "start": (jetzt + timedelta(days=5)).isoformat(),
            "ende": (jetzt + timedelta(days=7)).isoformat(), "tafeln": [{"kennzahl": "distance", "accel_only": False}]}
    eid = client.post(f"/api/teams/{ta}/events", headers=ka, json=body).json()["id"]
    url = f"/api/teams/{ta}/events/{eid}/vorschlag"
    assert client.post(url, headers=ka).json()["detail"] == "team_nicht_frei"          # erst freigegebenes Team
    _freigeben(client, adm, ka, ta)
    kurz = client.post(f"/api/teams/{ta}/events", headers=ka, json={**body, "start": (jetzt + timedelta(days=1)).isoformat()}).json()["id"]
    assert client.post(f"/api/teams/{ta}/events/{kurz}/vorschlag", headers=ka).json()["detail"] == "vorschlag_vorlauf"
    assert client.post(url, headers=kb).status_code in (403, 404)                        # nur Leitung/Moderation
    assert client.post(url, headers=ka).json()["vorschlag"]["status"] == "vorgeschlagen"
    assert client.get("/api/admin/teams/event-vorschlaege", headers=ka).status_code == 403
    vs = client.get("/api/admin/teams/event-vorschlaege", headers=adm).json()
    assert [v["id"] for v in vs] == [eid] and vs[0]["team"]["slug"] == ta
    assert client.get("/api/admin/pending", headers=adm).json()["teams"] >= 1
    # zurueckziehen und erneut
    assert client.delete(url, headers=ka).json()["vorschlag"] is None
    assert client.post(url, headers=ka).status_code == 200
    r = client.post(f"/api/admin/teams/event-vorschlaege/{eid}", headers=adm, json={"annehmen": True, "notiz": "Super"}).json()
    assert r["global"] and r["vorschlag"]["status"] == "angenommen"

    def marker():
        return next(x["anfragen"] for x in client.get("/api/teams/mine", headers=ka).json() if x["slug"] == ta)
    assert marker() == 1
    ev = client.get(f"/api/teams/{ta}/events/{eid}", headers=ka).json()
    assert ev["global"] and ev["promoted_by"]["slug"] == ta and ev["vorschlag"]["notiz"] == "Super"
    assert marker() == 0                                                                  # gesehen
    # fuer alle sichtbar (auch Nichtmitglieder), in der globalen Uebersicht mit promoted_by
    assert client.get(f"/api/teams/{ta}/events/{eid}", headers=kb).status_code == 200
    alle = client.get("/api/teams/liste/events", headers=kb).json()
    eintrag = next(x for x in (alle if isinstance(alle, list) else alle.get("events", [])) if x["id"] == eid)
    assert eintrag["promoted_by"]["slug"] == ta and eintrag["team"]["slug"] == ta
    # gesperrt: Titel bleibt, Beschreibung aendert sich; Loeschen nur Admin
    neu = client.put(f"/api/teams/{ta}/events/{eid}", headers=ka,
                     json={**body, "titel": "Anders", "beschreibung": "Neu", "global_event": True}).json()
    assert neu["titel"] == "Herbst-Cup" and neu["beschreibung"] == "Neu" and neu["global"]
    assert client.delete(f"/api/teams/{ta}/events/{eid}", headers=ka).json()["detail"] == "promoted"
    # Referee: Leitung des Teams + Leitung/Moderation des offiziellen Teams, nicht ein einfaches Mitglied
    db = SessionLocal()
    try:
        from app import referee as R
        e = db.get(models.TeamEvent, eid); t = db.get(models.Team, e.team_id)
        refs = R.referee_ids(db, t, e)
        assert ia in refs and io in refs and ib not in refs
        assert T.global_ausser(db, e) == T.offizielles_team_id(db) != t.id
    finally:
        db.close()
    # Ablehnen mit Begruendung
    e2 = client.post(f"/api/teams/{ta}/events", headers=ka, json=body).json()["id"]
    client.post(f"/api/teams/{ta}/events/{e2}/vorschlag", headers=ka)
    r = client.post(f"/api/admin/teams/event-vorschlaege/{e2}", headers=adm, json={"annehmen": False, "notiz": "Zu kurz"}).json()
    assert not r["global"] and r["vorschlag"]["status"] == "abgelehnt"
    assert marker() == 1


def test_referee_nur_sessions_aus_dem_event(client, monkeypatch):
    """R2-T1 (Security-Review 22.11.2026): ein Referee (jede Teamleitung ist Referee ihrer Events) konnte gegen jede
    fremde Session eine Korrektur anlegen (Push an den Fahrer, Name auf der Event-Seite). Jetzt nur Sessions von
    Teilnehmern im Zeitfenster."""
    from app.db import SessionLocal
    from app import models
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    (_il, kl) = _konto(client, "t1-leit@t.de", "T1 Leitung")
    (ifr, _kf) = _konto(client, "t1-fremd@t.de", "T1 Fremd")
    slug = _team(client, kl, "T1 Team")
    fremd = _session(ifr, 300, tage=1, dist=150.0)
    jetzt = datetime.now(timezone.utc)
    r = client.post(f"/api/teams/{slug}/events", headers=kl, json={
        "titel": "T1", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}]})
    assert r.status_code == 200, r.text
    eid = r.json()["id"]
    from app import event_laeufe as EL
    db = SessionLocal()
    try:
        s = db.get(models.Session, fremd)
        trim = int(s.trim_start_ms or 0)
        ab = next(EL.lauf_ms(g, trim)[0] for _k, _a, _b, g in EL._laeufe(s.started_at, s.result.segments_json, trim)
                  if EL.lauf_ms(g, trim))
    finally:
        db.close()
    r = client.post(f"/api/teams/{slug}/events/{eid}/referee", headers=kl, json={
        "session_id": fremd, "lauf_start_ms": int(ab), "grund": "messfehler"})
    assert r.status_code == 422 and r.json()["detail"] == "kein_lauf", r.text
    db = SessionLocal()
    try:
        assert db.query(models.EventKorrektur).filter_by(session_id=fremd).count() == 0
    finally:
        db.close()


def test_event_anlegen_aendern_beachten_uhrzeit_verbergen(client):
    """R2-T2 (Security-Review 22.11.2026): POST/PUT eines Events gaben die Bestenlisten mit der echten Startzeit der
    Mitglieder-Sessions zurueck, auch bei „Uhrzeit verbergen"."""
    from app import models, zeitverbergen
    from app.db import SessionLocal
    db = SessionLocal()
    db.query(models.RateEvent).delete()
    db.commit()
    db.close()
    (_il, kl) = _konto(client, "t2-leit@t.de", "T2 Leitung")
    (im, km) = _konto(client, "t2-mit@t.de", "T2 Mitglied")
    slug, _l = _team_mit(client, kl, km, "T2 Team")
    client.put("/api/settings", headers=km, json={"hide_time": True})
    zeitverbergen.cache_leeren()
    sid = _session(im, 300, tage=1, dist=150.0)
    db = SessionLocal()
    try:
        echt = db.get(models.Session, sid).started_at.astimezone(timezone.utc).strftime("%H:%M:%S")
    finally:
        db.close()
    jetzt = datetime.now(timezone.utc)
    ev = {"titel": "T2", "start": (jetzt - timedelta(days=3)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
          "tafeln": [{"kennzahl": "distance", "accel_only": False}]}

    def zeiten(j):
        out = []
        def lauf(x):
            if isinstance(x, dict):
                if x.get("session_id") == sid and x.get("started_at"):
                    out.append(datetime.fromisoformat(x["started_at"]).astimezone(timezone.utc).strftime("%H:%M:%S"))
                for v in x.values():
                    lauf(v)
            elif isinstance(x, list):
                for v in x:
                    lauf(v)
        lauf(j)
        return out
    r = client.post(f"/api/teams/{slug}/events", headers=kl, json=ev)
    assert r.status_code == 200, r.text
    z = zeiten(r.json())
    assert z and echt not in z, z
    r = client.put(f"/api/teams/{slug}/events/{r.json()['id']}", headers=kl, json=dict(ev, titel="T2b"))
    assert r.status_code == 200, r.text
    z = zeiten(r.json())
    assert z and echt not in z, z


def test_anfrage_profil_beachtet_ort_verbergen():
    """R2-T3 (Security-Review 22.11.2026): das Profil zur Beitrittsanfrage nannte der Teamleitung echte Spotnamen,
    auch fuer verborgene Sessions. Jetzt zaehlen sie als Point Nemo; ausdruecklich gezeigte bleiben sichtbar."""
    import json as _json
    from app import models, ortverbergen, teams as T
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        u = models.User(email=f"t3-{secrets.token_hex(3)}@t.de", password_hash="x", display_name=f"T3 {secrets.token_hex(3)}",
                        settings_json=_json.dumps({"hide_location": True}))
        db.add(u)
        db.commit()
        t = datetime.now(timezone.utc) - timedelta(days=1)
        for i, (ort, sicht) in enumerate((("Geheimweiher", None), ("Geheimweiher", "hide"), ("Offener See", "show"))):
            db.add(models.Session(session_uuid=secrets.token_hex(16), user_id=u.id, started_at=t + timedelta(hours=i),
                                  ended_at=t + timedelta(hours=i, minutes=30), sport="pumpfoil", status="analyzed",
                                  place_name=ort, ort_sichtbarkeit=sicht, data_quality="ok"))
        db.commit()
        spots = {x["name"]: x["n"] for x in T.anfrage_profil(db, u.id)["spots"]}
        assert spots == {ortverbergen.NEMO_NAME: 2, "Offener See": 1}, spots
    finally:
        db.close()


def test_ics_text_ohne_steuerzeichen():
    """R2-T6 (Security-Review 22.11.2026): ein einzelnes CR blieb in der Beschreibung stehen."""
    from app.api.teams import _ics_text
    t = _ics_text("a\rDTSTART:1\x00b\r\nc;d,e\\")
    assert "\r" not in t and "\n" not in t and "\x00" not in t
    assert t == "a\\nDTSTART:1b\\nc\;d\\,e\\\\"


def test_event_einladung_verraet_keine_internen_teamdaten(client):
    """R2-T7 (Security-Review 22.11.2026): die Einladung per Adresse fand freigegebene Teams auch unter ihrer noch nicht
    freigegebenen neuen Adresse, und die Liste zeigte Name/Logo interner Teams, bevor sie zugesagt hatten."""
    from app import models
    from app.db import SessionLocal
    db = SessionLocal(); db.query(models.RateEvent).delete(); db.commit(); db.close()
    adm = _admin(client, "t7-adm@t.de")
    (_ia, ka), (_ib, kb), (_ic, kc) = (_konto(client, "t7-a@t.de"), _konto(client, "t7-b@t.de"), _konto(client, "t7-c@t.de"))
    ta = _team(client, ka, "T7 Gastgeber")
    tb = _team(client, kb, "T7 Oeffentlich")
    _freigeben(client, adm, kb, tb)
    assert client.put(f"/api/teams/{tb}", headers=kb, json={"name": "T7 Geheimer Neuname"}).status_code == 200
    neu = next(x["slug"] for x in client.get("/api/teams/mine", headers=kb).json() if x["name"] == "T7 Geheimer Neuname") \
        if any(x["name"] == "T7 Geheimer Neuname" for x in client.get("/api/teams/mine", headers=kb).json()) else None
    tc = _team(client, kc, "T7 Intern")
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{ta}/events", headers=ka, json={
        "titel": "T7", "start": (jetzt - timedelta(days=1)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}]}).json()["id"]
    url = f"/api/teams/{ta}/events/{eid}/teams"
    if neu and neu != tb:
        assert client.post(url, headers=ka, json={"team": neu}).status_code == 404
    tbs = client.post(url, headers=ka, json={"team": tb}).json()["teams_beteiligt"]
    assert all("Geheimer" not in (x["name"] or "") for x in tbs), tbs
    tbs = client.post(url, headers=ka, json={"team": tc}).json()["teams_beteiligt"]
    intern = next(x for x in tbs if x["slug"] == tc)
    assert intern["name"] == tc and intern["logo_url"] is None, intern


def test_referee_push_eigener_schalter(client, monkeypatch):
    """Jan 22.11.2026 (zu R2-T9): Admins bekommen Pruefbitten aller Events — ok, solange man sie im Profil getrennt
    ausschalten kann. Dabei nachgezogen: der Schalter „comment" wurde beim Speichern verworfen."""
    from app import models, referee as R
    from app.db import SessionLocal
    gesendet = []
    monkeypatch.setattr("app.push.push_enabled", lambda: True)
    monkeypatch.setattr("app.push.send_push", lambda db, uid, *a, **k: gesendet.append(uid))
    db = SessionLocal(); db.query(models.RateEvent).delete(); db.commit(); db.close()
    (il, kl) = _konto(client, "rp-leit@t.de")
    (im, km) = _konto(client, "rp-mod@t.de")
    slug, links = _team_mit(client, kl, km, "RP Team")
    db = SessionLocal()
    try:
        t = db.query(models.Team).filter_by(slug=slug).one()
        db.query(models.TeamMitglied).filter_by(team_id=t.id, user_id=im).update({"rolle": "moderator", "status": "aktiv"})
        db.commit()
    finally:
        db.close()
    r = client.put("/api/settings", headers=km, json={"notify_prefs": {"referee": False, "comment": False}})
    assert r.status_code == 200 and r.json()["notify_prefs"]["referee"] is False and r.json()["notify_prefs"]["comment"] is False
    jetzt = datetime.now(timezone.utc)
    eid = client.post(f"/api/teams/{slug}/events", headers=kl, json={
        "titel": "RP", "start": (jetzt - timedelta(days=1)).isoformat(), "ende": (jetzt + timedelta(days=1)).isoformat(),
        "tafeln": [{"kennzahl": "distance", "accel_only": False}]}).json()["id"]
    db = SessionLocal()
    try:
        t = db.query(models.Team).filter_by(slug=slug).one()
        e = db.get(models.TeamEvent, eid)
        R.referees_benachrichtigen(db, t, e, ausser=-1)
    finally:
        db.close()
    assert il in gesendet and im not in gesendet, gesendet
