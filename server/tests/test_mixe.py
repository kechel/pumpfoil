"""Musik-Mixe der Media-Ansicht (24.11.2026, app/api/mixe.py): speichern, teilen, laden — und vor allem pruefen, denn
aus einem geteilten Mix wird bei anderen Strudel-Code."""
from __future__ import annotations


def _konto(client, kennung):
    r = client.post("/api/auth/register", json={"email": f"{kennung}@test.de", "password": "supersecret"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


CFG = {"vorlage": "klavier", "fxLaut": 0.5, "fx": {"topSpeed": True, "boese": True},
       "stimmen": [{"name": "Melodie", "instrument": "pf_piano", "muster": "melodie", "wann": "lauf", "ton": "tempo",
                    "laut": "puls", "farbe": "fest", "pan": "carve", "dichte": "tempo", "oktave": 4, "lautstaerke": 0.6}]}


def test_speichern_teilen_laden(client):
    a, b = _konto(client, "mix-a"), _konto(client, "mix-b")
    m = client.post("/api/media/mixe", json={"name": "Mein Piano", "cfg": CFG}, headers=a).json()
    assert m["cfg"]["vorlage"] == "klavier" and m["cfg"]["stimmen"][0]["ton"] == "tempo"
    assert "boese" not in m["cfg"]["fx"]                       # unbekannte Felder fallen weg
    assert client.get("/api/media/mixe/community", headers=b).json() == []   # noch nicht geteilt
    client.post(f"/api/media/mixe/{m['id']}/publish?published=true", headers=a)
    liste = client.get("/api/media/mixe/community", headers=b).json()
    assert [x["name"] for x in liste] == ["Mein Piano"] and liste[0]["eigen"] is False
    client.post(f"/api/media/mixe/{m['id']}/geladen", headers=b)
    client.post(f"/api/media/mixe/{m['id']}/geladen", headers=a)   # eigenes Laden zaehlt nicht
    assert client.get("/api/media/mixe", headers=a).json()[0]["geladen"] == 1
    client.post(f"/api/media/mixe/{m['id']}/exportiert", headers=b)
    client.post(f"/api/media/mixe/{m['id']}/exportiert", headers=a)   # eigener Export zaehlt nicht
    assert client.get("/api/media/mixe/community", headers=b).json()[0]["exportiert"] == 1
    # Fremde koennen weder aendern noch loeschen
    assert client.put(f"/api/media/mixe/{m['id']}", json={"name": "x", "cfg": CFG}, headers=b).status_code == 404
    assert client.delete(f"/api/media/mixe/{m['id']}", headers=b).status_code == 404
    assert client.delete(f"/api/media/mixe/{m['id']}", headers=a).status_code == 204


def test_pruefung_gegen_code_einschleusung(client):
    a = _konto(client, "mix-c")
    boese = {"vorlage": "x'); hush(); //", "fxLaut": "viel",
             "stimmen": [{"name": "a\n}); fetch('//evil')//", "instrument": "pf_piano'); hush();//",
                          "muster": "melodie; x", "wann": "lauf", "ton": "D.x", "oktave": 99, "lautstaerke": 7}]}
    m = client.post("/api/media/mixe", json={"name": "Böse\nZeile", "cfg": boese}, headers=a).json()
    v = m["cfg"]["stimmen"][0]
    assert "\n" not in v["name"] and "\n" not in m["name"]
    assert v["instrument"] == "synth:triangle" and v["muster"] == "melodie" and v["ton"] == "akkorde"
    assert v["oktave"] == 6 and v["lautstaerke"] == 1.0
    assert m["cfg"]["vorlage"] == "techno" and m["cfg"]["fxLaut"] == 0.8


def test_klang_und_global_felder():
    """Klang je Stimme und globale Einstellungen (28.11.2026): bekannte Werte bleiben, alles andere faellt weg."""
    from app.api.mixe import pruefe_cfg
    cfg = pruefe_cfg({
        "vorlage": "livecoding", "bpm": 999, "tonart": "F#", "skala": "minor:pentatonic", "folge": "pop",
        "intensitaet": "tempo",
        "stimmen": [{"name": "Lead", "instrument": "synth:sawtooth", "muster": "euklid", "euklid": "5,8",
                     "echo": 0.4, "sweep": 2, "zufall": -1, "hall": 0.7, "ab": 0.5, "schicht": "pf_sax",
                     "schichtPegel": 0.3, "zerhacken": 4, "phaser": "x"},
                    {"name": "Böse", "schicht": "kit:synth\");evil(", "euklid": "9,9", "ab": 0.3, "zerhacken": 3}],
        "tonart_extra": "x",
    })
    assert cfg["vorlage"] == "livecoding" and cfg["bpm"] == 200 and cfg["tonart"] == "F#"
    assert cfg["skala"] == "minor:pentatonic" and cfg["folge"] == "pop" and cfg["intensitaet"] == "tempo"
    a, b = cfg["stimmen"]
    assert a["muster"] == "euklid" and a["euklid"] == "5,8" and a["echo"] == 0.4 and a["sweep"] == 1
    assert "zufall" not in a and "phaser" not in a and a["hall"] == 0.7 and a["ab"] == 0.5
    assert a["schicht"] == "pf_sax" and a["schichtPegel"] == 0.3 and a["zerhacken"] == 4
    for k in ("schicht", "euklid", "ab", "zerhacken"):
        assert k not in b
    # alter Mix ohne neue Felder: unveraendert schlank
    alt = pruefe_cfg({"vorlage": "techno", "stimmen": [{"name": "Kick", "instrument": "kit:synth"}]})
    assert set(alt) == {"vorlage", "stimmen", "fx", "fxLaut"}
    assert set(alt["stimmen"][0]) == {"id", "name", "instrument", "muster", "wann", "ton", "laut", "farbe", "pan",
                                      "dichte", "oktave", "lautstaerke", "stumm", "solo"}
