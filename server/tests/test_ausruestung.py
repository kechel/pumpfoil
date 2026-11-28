"""Weitere Ausruestung (Wing, Kite, Segel …, 28.11.2026, app/api/ausruestung.py): eigene Liste, an der Session,
Standard je Sportart als Schnappschuss."""
import json
from types import SimpleNamespace

from test_placement_board import _konto, _session


def test_liste_anlegen_aendern_loeschen(client):
    auth = _konto(client, "ausr-1@example.com")
    r = client.post("/api/ausruestung", headers=auth, json={"typ": "wing", "name": "Mein Wing", "groesse": 5.04})
    assert r.status_code == 200, r.text
    w = r.json()
    assert w["groesse"] == 5.0 and w["typ"] == "wing"
    assert client.post("/api/ausruestung", headers=auth, json={"typ": "boot", "name": "x"}).status_code == 400
    assert client.post("/api/ausruestung", headers=auth, json={"typ": "kite", "name": " "}).status_code == 400
    # Paddel hat keine Groesse
    p = client.post("/api/ausruestung", headers=auth, json={"typ": "paddel", "name": "Paddel", "groesse": 2}).json()
    assert p["groesse"] is None
    d = client.get("/api/ausruestung", headers=auth).json()
    assert {e["id"] for e in d["eintraege"]} == {w["id"], p["id"]}
    assert [t["id"] for t in d["typen"]][-1] == "sonstiges"
    r = client.put(f"/api/ausruestung/{w['id']}", headers=auth, json={"typ": "wing", "name": "Wing neu", "groesse": 4.2})
    assert r.json()["name"] == "Wing neu" and r.json()["groesse"] == 4.2
    # fremde Eintraege sind unsichtbar und unveraenderbar
    fremd = _konto(client, "ausr-2@example.com")
    assert client.get("/api/ausruestung", headers=fremd).json()["eintraege"] == []
    assert client.put(f"/api/ausruestung/{w['id']}", headers=fremd, json={"typ": "wing", "name": "x"}).status_code == 404
    assert client.delete(f"/api/ausruestung/{w['id']}", headers=fremd).status_code == 404


def test_an_der_session_und_loeschen_traegt_aus(client):
    auth = _konto(client, "ausr-3@example.com")
    s = _session(client, auth, "ausr-uuid-1")
    w = client.post("/api/ausruestung", headers=auth, json={"typ": "wing", "name": "Wing", "groesse": 5}).json()
    k = client.post("/api/ausruestung", headers=auth, json={"typ": "kite", "name": "Kite", "groesse": 9}).json()
    r = client.patch(f"/api/sessions/{s['id']}/meta", headers=auth, json={"ausruestung_ids": [k["id"], w["id"]]})
    assert r.status_code == 200, r.text
    a = client.get(f"/api/sessions/{s['id']}", headers=auth).json()["setup"]["ausruestung"]
    assert [x["typ"] for x in a] == ["wing", "kite"]          # in Typ-Reihenfolge
    # fremde ID abgelehnt
    fremd = _konto(client, "ausr-4@example.com")
    f = client.post("/api/ausruestung", headers=fremd, json={"typ": "wing", "name": "F"}).json()
    assert client.patch(f"/api/sessions/{s['id']}/meta", headers=auth,
                        json={"ausruestung_ids": [f["id"]]}).status_code == 400
    # Standard je Sportart, dann Loeschen: aus Session und Standard ausgetragen
    assert client.put("/api/settings", headers=auth,
                      json={"equipment_je_sport": {"wingfoil": {"ausruestung": [w["id"], f["id"]]}}}).status_code == 200
    assert client.get("/api/settings", headers=auth).json()["equipment_je_sport"] == {"wingfoil": {"ausruestung": [w["id"]]}}
    assert client.delete(f"/api/ausruestung/{w['id']}", headers=auth).status_code == 200
    a = client.get(f"/api/sessions/{s['id']}", headers=auth).json()["setup"]["ausruestung"]
    assert [x["id"] for x in a] == [k["id"]]
    assert client.get("/api/settings", headers=auth).json().get("equipment_je_sport") in ({}, {"wingfoil": {}}, None)
    # leere Liste = nichts eingetragen
    client.patch(f"/api/sessions/{s['id']}/meta", headers=auth, json={"ausruestung_ids": []})
    assert "ausruestung" not in (client.get(f"/api/sessions/{s['id']}", headers=auth).json()["setup"] or {})


def _user(st):
    return SimpleNamespace(settings_json=json.dumps(st))


def test_standard_je_sportart_beim_anlegen_und_umstellen():
    from app.equipment_sport import beim_anlegen, umstellen
    st = {"equipment_je_sport": {"wingfoil": {"ausruestung": [3]}, "kitefoil": {"ausruestung": [7, 5]}}}
    assert beim_anlegen(_user(st), "wingfoil", {"foil_id": 1})["ausruestung_json"] == "[3]"
    assert "ausruestung_json" not in beim_anlegen(_user(st), "pumpfoil", {"foil_id": 1})
    # unberuehrt -> Standard der neuen Sportart
    s = SimpleNamespace(foil_id=None, board_id=None, stab_id=None, mast_len_cm=None, ausruestung_json="[3]")
    assert umstellen(s, _user(st), "wingfoil", "kitefoil") == ["ausruestung_json"] and s.ausruestung_json == "[5, 7]"
    # unberuehrt, neue Sportart ohne Standard -> leer (kein Wing an einer SUP-Session)
    umstellen(s, _user(st), "kitefoil", "sup")
    assert s.ausruestung_json is None
    # von Hand gewaehlt -> bleibt
    s2 = SimpleNamespace(foil_id=None, board_id=None, stab_id=None, mast_len_cm=None, ausruestung_json="[9]")
    assert umstellen(s2, _user(st), "wingfoil", "kitefoil") == [] and s2.ausruestung_json == "[9]"
