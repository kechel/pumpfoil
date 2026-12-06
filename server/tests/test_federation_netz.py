"""Netzbild jenseits der direkten Partner (19.11.2026): Kanten aus den gemerkten /fed/v1/netz-Antworten."""
import json
from types import SimpleNamespace


def test_netz_kanten_zweiter_ring_und_tiefe(monkeypatch):
    from app.federation import api, serverliste
    monkeypatch.setattr(serverliste, "gesperrt", lambda i, k=None: i == "boese.test")
    node3 = SimpleNamespace(instanz="node3", netz_json=json.dumps({
        "partner": [{"instanz": "node1"}, {"instanz": "node4"}, {"instanz": "boese.test"}],
        "kanten": [{"a": "node4", "b": "node5", "tiefe": 1}, {"a": "x", "b": "y", "tiefe": 6}]}))
    node2 = SimpleNamespace(instanz="node2", netz_json=json.dumps({"partner": [{"instanz": "node3"}],
                                                                    "kanten": [{"a": "node4", "b": "node5", "tiefe": 3}]}))
    kaputt = SimpleNamespace(instanz="nodeX", netz_json="{kaputt")
    k = {(e["a"], e["b"]): e["tiefe"] for e in api.netz_kanten([node3, node2, kaputt])}
    assert k[("node3", "node4")] == 1 and k[("node1", "node3")] == 1 and k[("node2", "node3")] == 1
    assert k[("node4", "node5")] == 2                      # kuerzester Weg zaehlt (ueber node3), nicht 4 ueber node2
    assert ("x", "y") not in k                             # 6 + 1 > NETZ_TIEFE
    assert not any("boese.test" in e for e in k)           # gesperrte Knoten erscheinen nicht


def test_durchsatz_zaehlen_schreiben_uebersicht(client):
    from app.db import SessionLocal
    from app.federation import durchsatz as D
    db = SessionLocal()
    try:
        D.schreiben()                                         # Reste frueherer Tests aus dem Puffer
        db.query(D.FedDurchsatz).delete(); db.commit()
        D.zaehlen("Partner.Test", "raus", anfragen=3, bytes_=3000, eintraege=30)
        D.zaehlen("partner.test", "raus", anfragen=1, bytes_=1000, eintraege=10)
        D.zaehlen("partner.test", "rein", anfragen=2, bytes_=500)
        D.zaehlen(None, "raus", anfragen=99)                 # ohne Partner: nicht gezaehlt
        assert D.schreiben() == 2
        D.zaehlen("partner.test", "raus", eintraege=5)       # zweiter Schreibvorgang addiert
        D.schreiben(db)
        u = D.uebersicht(db)["partner.test"]
        assert u["5"]["raus"] == {"anfragen": 0.8, "bytes": 800, "eintraege": 9.0}     # 4 / 4000 / 45 je 5 min
        assert u["1440"]["rein"]["anfragen"] == round(2 / 1440, 2)
    finally:
        db.close()
