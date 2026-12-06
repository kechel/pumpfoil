"""REST-Erweiterungen (Jan 02.12.2026): Events per REST verwalten, eigene Messung ohne Datei, Recht
„Federation-Events verwalten" (Review C Punkt 7)."""
import secrets
from datetime import datetime, timedelta, timezone

from test_federation_rest import BASIS, _rest_event, rest  # noqa: F401

TAFEL = [{"kennzahl": "distance", "sportart": "pumpfoil", "accel_only": False}]


def _fahrer(client, h, eid):
    r = client.put(f"{BASIS}/fahrer/{eid}", headers=h, json={"name": f"Ev {eid}"})
    assert r.status_code == 200, r.text
    return r.json()


def _uid(db, eid):
    from app.federation.rest import FedRestFahrer
    return db.query(FedRestFahrer.user_id).filter_by(externe_id=eid).scalar()


def _admin(client, db, mail):
    from app import models
    r = client.post("/api/auth/register", json={"email": mail, "password": "testtest9", "display_name": mail.split("@")[0]})
    assert r.status_code in (200, 201), r.text
    uid = int(r.json().get("user", {}).get("id") or db.query(models.User.id).filter_by(email=mail).scalar())
    db.get(models.User, uid).is_admin = True
    db.commit()
    return uid, {"Authorization": f"Bearer {r.json()['access_token']}"}


# ------------------------------------------------------------------------------------------- 1) Events per REST
def test_team_events_per_rest_anlegen_aendern_vorschlagen_loeschen(client, rest, monkeypatch):
    """Leitung (REST-Fahrer) legt im Namen des Fahrers ueber die Web-Routen an, aendert, schlaegt als globales Event vor,
    liest Ergebnisse, loescht; ein einfaches Mitglied darf das nicht. Vorschlag entscheiden: nur Master-Token."""
    from app import models
    db, h = rest["db"], rest["h"]
    _fahrer(client, h, "ev-l")
    _fahrer(client, h, "ev-m")
    r = client.post(f"{BASIS}/fahrer/ev-l/teams", headers=h, json={"name": f"Evteam {secrets.token_hex(3)}"})
    assert r.status_code == 200, r.text
    slug = r.json()["slug"]
    tm = db.query(models.Team).filter_by(slug=slug).one()
    assert client.post(f"{BASIS}/teams/{tm.id}/freigabe", headers=h, json={"ok": True}).status_code == 200
    client.put(f"{BASIS}/fahrer/ev-l/teams/{slug}", headers=h, json={"anmeldungen_zulassen": True,
                                                                    "automatisch_akzeptieren": True})
    assert client.post(f"{BASIS}/fahrer/ev-m/teams/{slug}/beitreten", headers=h).json()["status"] == "aktiv"
    jetzt = datetime.now(timezone.utc)
    ev = {"titel": "REST-Event", "start": (jetzt + timedelta(days=5)).isoformat(),
          "ende": (jetzt + timedelta(days=6)).isoformat(), "zeitzone": "Europe/Berlin", "tafeln": TAFEL}
    # Mitglied ohne Rolle: 403 wie im Web
    r = client.post(f"{BASIS}/fahrer/ev-m/teams/{slug}/events", headers=h, json=ev)
    assert r.status_code == 403 and r.json()["detail"] == "nur_verwalter"
    # globales Event nur im offiziellen Team (Web-Regel bleibt)
    assert client.post(f"{BASIS}/fahrer/ev-l/teams/{slug}/events", headers=h,
                       json={**ev, "global_event": True}).status_code == 403
    r = client.post(f"{BASIS}/fahrer/ev-l/teams/{slug}/events", headers=h, json=ev)
    assert r.status_code == 200, r.text
    eid = r.json()["id"]
    assert eid in [e["id"] for e in client.get(f"{BASIS}/fahrer/ev-l/teams/{slug}/events", headers=h).json()]
    r = client.put(f"{BASIS}/fahrer/ev-l/teams/{slug}/events/{eid}", headers=h, json={**ev, "titel": "REST-Event neu"})
    assert r.status_code == 200 and r.json()["titel"] == "REST-Event neu", r.text
    # Ergebnis/Bestenlisten lesbar (auch fuer das Mitglied)
    d = client.get(f"{BASIS}/fahrer/ev-m/teams/{slug}/events/{eid}", headers=h).json()
    assert d["titel"] == "REST-Event neu" and isinstance(d["tafeln"], list) and d["tafeln"][0]["kennzahl"] == "distance"
    # Vorschlag als globales Event (Vorlauf 3 Tage) — und der fremde Anbieter kommt nicht an den Fahrer
    assert client.post(f"{BASIS}/fahrer/ev-l/teams/{slug}/events/{eid}/vorschlag", headers=rest["h2"]).status_code == 404
    r = client.post(f"{BASIS}/fahrer/ev-l/teams/{slug}/events/{eid}/vorschlag", headers=h)
    assert r.status_code == 200 and r.json()["vorschlag"]["status"] == "vorgeschlagen", r.text
    assert eid in [v["id"] for v in client.get(f"{BASIS}/event-vorschlaege", headers=h).json()]
    # Entscheiden: Anbieter-Schluessel -> 403 (Recht „Federation-Events verwalten" nur ueber den Master-Token)
    r = client.post(f"{BASIS}/event-vorschlaege/{eid}", headers=h, json={"annehmen": True})
    assert r.status_code == 403 and r.json()["detail"] == "fed_events_recht"
    master = "m" * 40
    monkeypatch.setenv("FED_REST_MASTER", master)
    hm = {"Authorization": f"Bearer {master}"}
    r = client.post(f"{BASIS}/event-vorschlaege/{eid}", headers=hm, json={"annehmen": False, "notiz": "Noch nicht"})
    assert r.status_code == 200 and r.json()["vorschlag"]["status"] == "abgelehnt", r.text
    # Loeschen (weich) — danach 404
    assert client.delete(f"{BASIS}/fahrer/ev-l/teams/{slug}/events/{eid}", headers=h).json() == {"ok": True}
    assert client.get(f"{BASIS}/fahrer/ev-l/teams/{slug}/events/{eid}", headers=h).status_code == 404


def test_vorschlag_per_master_annehmen_wird_federationsweit(client, rest, monkeypatch):
    from app import models
    from app.federation import eventrecht, fedweit
    db, h = rest["db"], rest["h"]
    _admin(client, db, f"inh-{secrets.token_hex(3)}@example.org")       # es gibt sicher einen Admin
    _fahrer(client, h, "ev-v")
    slug = client.post(f"{BASIS}/fahrer/ev-v/teams", headers=h, json={"name": f"Vteam {secrets.token_hex(3)}"}).json()["slug"]
    tm = db.query(models.Team).filter_by(slug=slug).one()
    client.post(f"{BASIS}/teams/{tm.id}/freigabe", headers=h, json={"ok": True})
    jetzt = datetime.now(timezone.utc)
    e = models.TeamEvent(team_id=tm.id, titel="V", start=jetzt + timedelta(days=5), ende=jetzt + timedelta(days=9),
                         tafeln_json="[]", vorschlag_status="vorgeschlagen")
    db.add(e)
    db.commit()
    master = "n" * 40
    monkeypatch.setenv("FED_REST_MASTER", master)
    r = client.post(f"{BASIS}/event-vorschlaege/{e.id}", headers={"Authorization": f"Bearer {master}"},
                    json={"annehmen": True, "fed_weit": True})
    assert r.status_code == 200 and r.json()["global"] is True, r.text
    db.expire_all()
    e = db.get(models.TeamEvent, e.id)
    assert fedweit.ist_fed_weit(db, e) and e.vorschlag_entschieden_von == eventrecht.inhaber_id(db)


# ------------------------------------------------------------------------------------ 2) eigene Messung ohne Datei
def _messung(client, h, eid, **extra):
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    body = {"start": (jetzt - timedelta(hours=2)).isoformat(), "ende": (jetzt - timedelta(hours=1)).isoformat(),
            "sport": "pumpfoil", "num_runs": 9, "foiling_distance_m": 99_000.0, "foiling_time_s": 3000.0,
            "max_speed_mps": 9.0, "best_distance_m": 42_000.0, "best_duration_s": 2500.0,
            "spur": [[0, 54.3, 10.1, 4.2], [1000, 54.30004, 10.1, 4.5], [2000, 54.30008, 10.1]], **extra}
    return client.post(f"{BASIS}/fahrer/{eid}/messungen", headers=h, json=body)


def test_messung_sichtbar_beim_fahrer_aber_nie_in_wertung_oder_netz(client, rest):
    from app import models
    from app.analysis import run_analysis
    from app.api import community
    from app.federation import kennung, stufe1
    from app.security import create_access_token
    db, h = rest["db"], rest["h"]
    _fahrer(client, h, "ms-1")
    uid = _uid(db, "ms-1")
    r = _messung(client, h, "ms-1", fremd_id="m-1")
    assert r.status_code == 201, r.text
    s = r.json()["session"]
    assert r.json()["neu"] and s["eigene_messung"] is True and s["netz"] is None and s["laeufe"] == 9
    sid = s["id"]
    # wiederholbar ueber fremd_id
    r2 = _messung(client, h, "ms-1", fremd_id="m-1")
    assert r2.status_code == 200 and r2.json()["neu"] is False and r2.json()["session"]["id"] == sid
    assert [x["eigene_messung"] for x in client.get(f"{BASIS}/fahrer/ms-1/sessions", headers=h).json()] == [True]
    # eigene Liste und Session-Seite (als der Fahrer) mit Kennzeichnung
    hu = {"Authorization": f"Bearer {create_access_token(uid)}"}
    liste = client.get("/api/sessions?filter=pump", headers=hu).json()
    assert [(x["id"], x["data_quality"]) for x in liste] == [(sid, "betreiber")]
    d = client.get(f"/api/sessions/{sid}", headers=hu)
    assert d.status_code == 200 and d.json()["data_quality"] == "betreiber", d.text
    # Gegenprobe: nie in Stufe 1, Community, Bestenlisten, Spot, eigenen Summen
    sessions, _n = stufe1.aktueller_stand(db, nur_nutzer={uid})
    assert kennung.netz(sid) not in sessions
    S = models.Session
    assert community._community(db.query(S.id), None, accel_only=False, sport="all").filter(S.id == sid).all() == []
    bl = client.get(f"{BASIS}/bestenlisten?period=all", headers=h).json()
    assert "Ev ms-1" not in str(bl) and str(sid) not in str(bl.get("zeilen", ""))
    st = client.get("/api/sessions/stats?accel_only=false", headers=hu).json()
    assert st["foiling_km"] == 0 and st["count"] == 0 and st["records"]["distance"]["session_id"] is None
    db.expire_all()
    assert db.get(S, sid).spot_id is None
    # Wert nicht wegnehmbar (Besitzer/REST-PATCH) und nie neu ausgewertet
    r = client.patch(f"{BASIS}/sessions/{sid}", headers=h, json={"data_quality": "ok"})
    assert r.status_code == 409 and r.json()["detail"] == "eigene_messung"
    assert client.patch(f"{BASIS}/sessions/{sid}", headers=h, json={"sport": "wingfoil"}).status_code == 200
    db.expire_all()
    ar = run_analysis(db, db.get(S, sid))
    assert ar.num_runs == 9 and ar.foiling_distance_m == 99_000.0 and db.get(S, sid).data_quality == "betreiber"
    # Loeschen ueber das vorhandene DELETE /sessions/{sid}
    assert client.delete(f"{BASIS}/sessions/{sid}", headers=h).json() == {"geloescht": True}
    assert client.get(f"{BASIS}/fahrer/ms-1/sessions", headers=h).json() == []


def test_messung_pruefungen(client, rest):
    h = rest["h"]
    _fahrer(client, h, "ms-2")
    assert _messung(client, h, "ms-2", sport="motorrad").status_code == 422
    assert _messung(client, h, "ms-2", spur=[[0, 99, 10]]).status_code == 422
    jetzt = datetime.now(timezone.utc)
    assert _messung(client, h, "ms-2", start=jetzt.isoformat(), ende=(jetzt - timedelta(hours=1)).isoformat()).status_code == 422
    assert _messung(client, rest["h2"], "ms-2").status_code == 404           # fremder Anbieter
    assert _messung(client, h, "ms-2", spur=None).status_code == 201         # Spur optional


# ------------------------------------------------------------------- 3) Recht „Federation-Events verwalten"
def test_recht_federation_events_verwalten(client, rest, monkeypatch):
    """Admin ohne Recht: 403 bei Federationsweit-Einstellung und Vorschlag-Annahme; mit Recht 200; Vergabe nur durch
    Berechtigte, ins Admin-Protokoll; dem Inhaber nicht entziehbar."""
    from app import models
    from app import teams as T
    from app.federation import eventrecht
    db = rest["db"]
    e = _rest_event(client, db, monkeypatch, f"er-{secrets.token_hex(3)}@example.org")
    e.start = datetime.now(timezone.utc) + timedelta(days=2)
    e.ende = datetime.now(timezone.utc) + timedelta(days=3)
    db.commit()
    a1, h1 = _admin(client, db, f"er-a1-{secrets.token_hex(3)}@example.org")
    a2, h2 = _admin(client, db, f"er-a2-{secrets.token_hex(3)}@example.org")
    # Gegenprobe: Admin ohne Recht (und nicht Knoten-Inhaber)
    monkeypatch.setenv("FED_INHABER_ID", "0")
    assert not eventrecht.hat_recht(db, db.get(models.User, a1))
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h1, json={"grace_min": 120})
    assert r.status_code == 403 and r.json()["detail"] == "fed_events_recht"
    assert client.post(f"/api/fed/admin/event/{e.id}/ohne-abschliessen", headers=h1).status_code == 403
    assert client.put(f"/api/fed/admin/event-recht/{a2}", headers=h1, json={"an": True}).status_code == 403
    assert not T.global_verwalter(db, db.get(models.User, a1))
    vt = models.TeamEvent(team_id=e.team_id, titel="Vorschlag", start=e.start, ende=e.ende, tafeln_json="[]",
                          vorschlag_status="vorgeschlagen")
    db.add(vt)
    db.commit()
    r = client.post(f"/api/admin/teams/event-vorschlaege/{vt.id}", headers=h1, json={"annehmen": True})
    assert r.status_code == 403
    # Inhaber vergibt (FED_INHABER_ID), Protokoll
    monkeypatch.setenv("FED_INHABER_ID", str(a2))
    liste = client.get("/api/fed/admin/event-recht", headers=h2).json()
    assert liste["ich"] and {x["user_id"]: x["inhaber"] for x in liste["admins"]}[a2] is True
    assert client.put(f"/api/fed/admin/event-recht/{a1}", headers=h2, json={"an": True}).json()["recht"] is True
    db.expire_all()
    log = db.query(models.AdminAudit).filter_by(action=eventrecht.AKTION, target_id=a1).order_by(models.AdminAudit.id.desc()).first()
    assert log is not None and log.admin_id == a2 and log.detail == "erteilt"
    r = client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h1, json={"grace_min": 120})
    assert r.status_code == 200, r.text
    assert client.put(f"/api/fed/admin/event-recht/{a2}", headers=h1, json={"an": False}).status_code == 409   # Inhaber
    # Entziehen wirkt sofort
    assert client.put(f"/api/fed/admin/event-recht/{a1}", headers=h2, json={"an": False}).json()["recht"] is False
    assert client.put(f"/api/fed/admin/event/{e.id}/einstellung", headers=h1, json={"grace_min": 90}).status_code == 403
    db.expire_all()
    assert db.query(models.AdminAudit).filter_by(action=eventrecht.AKTION, target_id=a1, detail="entzogen").count() == 1
    # Aufraeumen: offener Vorschlag wuerde sonst in test_teams.test_global_vorschlagen mitgezaehlt (geteilte Test-DB)
    db.delete(db.get(models.TeamEvent, vt.id))
    db.commit()
