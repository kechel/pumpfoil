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
