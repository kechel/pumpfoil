"""Tempo-Verteilung (01.12.2026): Liste der Foils mit Community-Vergleich, Sportart-Filter, eigene Sportarten."""
from test_placement_board import _konto


def test_foils_liste_und_sportart(client):
    auth = _konto(client, "tempo-foils@example.com")
    r = client.get("/api/tempo/foils?sport=pumpfoil", headers=auth)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), list)
    assert all(set(x) == {"id", "label", "fahrer"} and x["fahrer"] >= 3 for x in r.json())
    e = client.get("/api/tempo/eigen?sport=wingfoil", headers=auth)
    assert e.status_code == 200 and e.json()["sportarten"] == []
    assert client.get("/api/tempo/foil/999999999?sport=wingfoil", headers=auth).status_code == 404


def test_merk_foils_in_den_einstellungen(client):
    from app import models
    from app.db import SessionLocal
    auth = _konto(client, "tempo-merk@example.com")
    db = SessionLocal()
    f = db.query(models.Foil.id).first()
    db.close()
    ids = [f[0]] if f else []
    r = client.put("/api/settings", headers=auth, json={"tempo_merk_foils": ids + [999999999, "x", True]})
    assert r.status_code == 200, r.text
    assert client.get("/api/settings", headers=auth).json()["tempo_merk_foils"] == ids
