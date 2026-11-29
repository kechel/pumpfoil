"""Kunst-Vorlagen der Media-Ansicht (29.11.2026, app/api/kunstvorlagen.py): speichern, teilen, laden, pruefen."""
from __future__ import annotations


def _konto(client, kennung):
    r = client.post("/api/auth/register", json={"email": f"{kennung}@test.de", "password": "supersecret"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


CFG = {"stil": "neon", "grund": "transparent", "farbe": "fahrer", "breite": 1.4, "tropfenSpur": 0.3,
       "richtung": "aussen", "fahrerFarben": ["#ff0000", "#00FF00"], "verlaufQuelle": "strecke", "klecks": True, "boese": 1}


def test_speichern_teilen_laden(client):
    a, b = _konto(client, "kunst-a"), _konto(client, "kunst-b")
    v = client.post("/api/media/kunst", json={"name": "Neon", "cfg": CFG}, headers=a).json()
    assert v["cfg"]["stil"] == "neon" and v["cfg"]["grund"] == "transparent" and v["cfg"]["richtung"] == "aussen"
    assert v["cfg"]["fahrerFarben"] == ["#ff0000", "#00ff00"] and "boese" not in v["cfg"]
    assert client.get("/api/media/kunst/community", headers=b).json() == []
    client.post(f"/api/media/kunst/{v['id']}/publish?published=true", headers=a)
    liste = client.get("/api/media/kunst/community", headers=b).json()
    assert [x["name"] for x in liste] == ["Neon"] and liste[0]["eigen"] is False
    client.post(f"/api/media/kunst/{v['id']}/geladen", headers=b)
    client.post(f"/api/media/kunst/{v['id']}/geladen", headers=a)      # eigenes Laden zaehlt nicht
    client.post(f"/api/media/kunst/{v['id']}/exportiert", headers=b)
    eigen = client.get("/api/media/kunst", headers=a).json()[0]
    assert eigen["geladen"] == 1 and eigen["exportiert"] == 1
    assert client.put(f"/api/media/kunst/{v['id']}", json={"name": "x", "cfg": CFG}, headers=b).status_code == 404
    assert client.delete(f"/api/media/kunst/{v['id']}", headers=b).status_code == 404
    assert client.delete(f"/api/media/kunst/{v['id']}", headers=a).status_code == 204


def test_pruefung():
    from app.api.kunstvorlagen import pruefe_cfg
    c = pruefe_cfg({"stil": "x');", "breite": 99, "trocknen": "lang", "fahrerFarben": ["red", "#12345g", "#abcdef", 5],
                    "seed": 1e9, "puls": "ja", "form": "kaleido6"})
    assert "stil" not in c and c["breite"] == 3 and c["trocknen"] == 1 and c["fahrerFarben"] == ["#abcdef"]
    assert c["seed"] == 9999 and c["puls"] is True and c["form"] == "kaleido6"
