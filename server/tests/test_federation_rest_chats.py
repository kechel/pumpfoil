"""REST: Community-/Spot-/Team-Chats im Namen des Fahrers (04.12.2026, rest_chats.py)."""
import secrets

from test_federation_rest import BASIS, rest  # noqa: F401


def _fahrer(client, h, eid):
    r = client.put(f"{BASIS}/fahrer/{eid}", headers=h, json={"name": f"Chat {eid}"})
    assert r.status_code == 200, r.text


def _uid(db, eid):
    from app.federation.rest import FedRestFahrer
    return db.query(FedRestFahrer.user_id).filter_by(externe_id=eid).scalar()


def test_community_und_spot_chat_lesen_schreiben_bearbeiten(client, rest):
    db, h = rest["db"], rest["h"]
    for f in ("ch-a", "ch-b"):
        _fahrer(client, h, f)
    raum = "global:main"
    r = client.post(f"{BASIS}/fahrer/ch-a/chat", headers=h, params={"raum": raum}, json={"text": "Moin zusammen"})
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    r = client.post(f"{BASIS}/fahrer/ch-b/chat", headers=h, params={"raum": raum}, json={"text": "Moin!", "reply_to": mid})
    assert r.status_code == 200, r.text
    liste = client.get(f"{BASIS}/fahrer/ch-a/chat", headers=h, params={"raum": raum, "after": mid - 1}).json()
    assert [m["text"] for m in liste][:2] == ["Moin zusammen", "Moin!"]
    # bearbeiten/loeschen nur eigene, like + melden, Lesestand, Abo, verlassen
    assert client.patch(f"{BASIS}/fahrer/ch-b/chat/nachricht/{mid}", headers=h, json={"text": "x"}).status_code in (403, 404)
    r = client.patch(f"{BASIS}/fahrer/ch-a/chat/nachricht/{mid}", headers=h, json={"text": "Moin allerseits"})
    assert r.status_code == 200, r.text
    assert client.post(f"{BASIS}/fahrer/ch-b/chat/nachricht/{mid}/like", headers=h).json().get("liked") is True
    assert client.post(f"{BASIS}/fahrer/ch-b/chat/nachricht/{mid}/melden", headers=h).status_code == 200
    assert client.post(f"{BASIS}/fahrer/ch-b/chat/gelesen", headers=h, params={"raum": raum},
                       json={"bis": mid}).status_code == 200
    assert client.post(f"{BASIS}/fahrer/ch-b/chat/abo", headers=h, params={"raum": raum}, json={"an": True}).status_code == 200
    z = client.get(f"{BASIS}/fahrer/ch-b/chat/zustand", headers=h, params={"raum": raum}).json()
    assert z.get("push") is True, z
    assert client.get(f"{BASIS}/fahrer/ch-b/chats", headers=h).status_code == 200
    # Spot-Chat (Name mit Leerzeichen als Query-Parameter) und die Spot-Liste
    spot = f"spot:Teststeg {secrets.token_hex(2)}"
    assert client.post(f"{BASIS}/fahrer/ch-a/chat", headers=h, params={"raum": spot}, json={"text": "Wasser ok"}).status_code == 200
    assert any("Wasser ok" == m["text"] for m in client.get(f"{BASIS}/fahrer/ch-b/chat", headers=h, params={"raum": spot}).json())
    assert client.get(f"{BASIS}/fahrer/ch-b/chats/spots", headers=h).status_code == 200
    assert client.post(f"{BASIS}/fahrer/ch-b/chat/verlassen", headers=h, params={"raum": spot}).status_code == 200
    # loeschen (eigene), ungueltige Eingaben
    assert client.delete(f"{BASIS}/fahrer/ch-a/chat/nachricht/{mid}", headers=h).status_code == 200
    assert client.get(f"{BASIS}/fahrer/ch-a/chat", headers=h, params={"raum": "quatsch"}).status_code == 400
    assert client.post(f"{BASIS}/fahrer/ch-a/chat", headers=h, params={"raum": raum}, json={"text": " "}).status_code == 422
    # anderer Anbieter kennt den Fahrer nicht
    assert client.get(f"{BASIS}/fahrer/ch-a/chats", headers=rest["h2"]).status_code == 404


def test_team_chat_nur_mitglieder_ereignis_und_blockieren(client, rest):
    from app import models
    from app.federation import ereignisse as E, rest_nachrichten
    from app.federation.ereignisse import FedRestEreignis
    E._ANBIETER_DA[0] = 0.0                     # 60-s-Merker „Anbieter da?" aus frueheren Tests vergessen
    db, h = rest["db"], rest["h"]
    for f in ("tc-l", "tc-m", "tc-x"):
        _fahrer(client, h, f)
    r = client.post(f"{BASIS}/fahrer/tc-l/teams", headers=h, json={"name": f"Chatteam {secrets.token_hex(3)}"})
    assert r.status_code == 200, r.text
    slug = r.json()["slug"]
    tm = db.query(models.Team).filter_by(slug=slug).one()
    assert client.post(f"{BASIS}/teams/{tm.id}/freigabe", headers=h, json={"ok": True}).status_code == 200
    client.put(f"{BASIS}/fahrer/tc-l/teams/{slug}", headers=h, json={"anmeldungen_zulassen": True,
                                                                    "automatisch_akzeptieren": True})
    assert client.post(f"{BASIS}/fahrer/tc-m/teams/{slug}/beitreten", headers=h).json()["status"] == "aktiv"
    raum = f"team:{tm.id}"
    # Nicht-Mitglied: kein Zugriff (wie im Web)
    assert client.get(f"{BASIS}/fahrer/tc-x/chat", headers=h, params={"raum": raum}).status_code == 403
    assert client.post(f"{BASIS}/fahrer/tc-x/chat", headers=h, params={"raum": raum}, json={"text": "hi"}).status_code == 403
    # Mitglied abonniert, Leitung schreibt -> Ereignis `chat` fuer das Mitglied (nicht fuer die Leitung selbst)
    assert client.post(f"{BASIS}/fahrer/tc-m/chat/abo", headers=h, params={"raum": raum}, json={"an": True}).status_code == 200
    r = client.post(f"{BASIS}/fahrer/tc-l/chat", headers=h, params={"raum": raum}, json={"text": "Training Samstag"})
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    vorher = db.query(FedRestEreignis.id).filter(FedRestEreignis.art == "chat").count()
    rest_nachrichten.melden(db)
    db.expire_all()
    neu = [e for e in db.query(FedRestEreignis).filter(FedRestEreignis.art == "chat").order_by(FedRestEreignis.id)][vorher:]
    import json
    daten = [json.loads(e.daten_json) for e in neu]
    assert [(d["externe_id"], d["raum"], d["nachricht_id"]) for d in daten] == [("tc-m", raum, mid)], daten
    rest_nachrichten.melden(db)                                        # nicht doppelt
    assert db.query(FedRestEreignis.id).filter(FedRestEreignis.art == "chat").count() == vorher + 1
    # Blockieren: Liste, setzen, aufheben
    lid = _uid(db, "tc-l")
    assert client.put(f"{BASIS}/fahrer/tc-m/blockiert/{lid}", headers=h).json().get("blocked") is True
    assert any(b.get("user_id") == lid or b.get("id") == lid for b in client.get(f"{BASIS}/fahrer/tc-m/blockiert", headers=h).json())
    assert client.delete(f"{BASIS}/fahrer/tc-m/blockiert/{lid}", headers=h).json().get("blocked") is False
