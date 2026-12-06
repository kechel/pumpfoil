"""Wurzel 2-von-3 + Betreiber-Manifest + Netzvereinbarung/Nicht-EU (Review C1/C17, Jan 02.12.2026).

Nur Testschluessel (tmp_path), nie echte Wurzelschluessel."""
import base64
import importlib.util
import json
import pathlib
import sys

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from fed_hilfe import PARTNER, _konto, _pub_b64, fed  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _modul(name, datei):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/federation" / datei)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _pem(tmp_path, name, k):
    f = tmp_path / name
    f.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return str(f)


def _liste(v, **mehr):
    from app.federation import kanon
    return kanon.jcs({"v": v, "ausgestellt": "2026-12-02T10:00:00Z", "kanon": "jcs1", "server": [], "gesperrt": [], **mehr})


def _sigs(inhalt, *keys):
    return [{"key": _pub_b64(k), "sig": base64.b64encode(k.sign(inhalt.encode())).decode()} for k in keys]


@pytest.fixture
def drei(monkeypatch, tmp_path):
    """Drei Test-Wurzelschluessel fest „im Code" (WURZELN), keine Einzel-Wurzel, eigene Listen-Datei."""
    from app.config import get_settings
    from app.federation import serverliste
    ks = [Ed25519PrivateKey.generate() for _ in range(3)]
    monkeypatch.setattr(serverliste, "WURZELN", tuple(_pub_b64(k) for k in ks))
    monkeypatch.delenv("FED_WURZEL", raising=False)
    monkeypatch.delenv("FED_WURZELN", raising=False)
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    serverliste._CACHE.update(liste=None, t=0.0)
    serverliste._DOK_CACHE.clear()
    yield ks
    serverliste._CACHE.update(liste=None, t=0.0)
    serverliste._DOK_CACHE.clear()


@pytest.fixture(autouse=True)
def _manifest_weg():
    yield
    from app.db import SessionLocal
    from app.federation.auftritt import InstEinstellung
    db = SessionLocal()
    db.query(InstEinstellung).filter_by(schluessel="manifest").delete()
    db.commit()
    db.close()


# ------------------------------------------------------------------ 2-von-3
def test_liste_zwei_von_drei_gueltig_eine_ungueltig(drei):
    from app.federation import serverliste
    k1, k2, k3 = drei
    fremd = Ed25519PrivateKey.generate()
    assert serverliste.modus() == "2-von-3" and serverliste.konfiguriert()
    i1 = _liste(1)
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, k1)})                    # 1 von 3
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, k1, k1)})                # derselbe zweimal
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, k1, fremd)})             # falscher Schluessel
    assert not serverliste.uebernehmen({"inhalt": i1, "sig": base64.b64encode(k1.sign(i1.encode())).decode()})  # Einzelsig.
    falsch = [{"key": _pub_b64(k2), "sig": _sigs(i1, k1)[0]["sig"]}] + _sigs(i1, k1)               # Signatur unter falschem Namen
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": falsch})
    assert serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, k1, k2)})                    # 2 von 3
    i2 = _liste(2)
    assert serverliste.uebernehmen({"inhalt": i2, "sigs": _sigs(i2, k3, k2, fremd)})             # 2 von 3 + Fremder
    assert serverliste.aktuell()["v"] == 2
    # veraenderter Inhalt nach dem Signieren
    i3 = _liste(3)
    assert not serverliste.uebernehmen({"inhalt": i3.replace('"v":3', '"v":4'), "sigs": _sigs(i3, k1, k2)})
    # kein Zurueckdrehen auch mit 3 Signaturen
    assert not serverliste.uebernehmen({"inhalt": i1, "sigs": _sigs(i1, k1, k2, k3)})


def test_uebergang_einzelsignatur_nur_vor_livegang(drei, monkeypatch):
    from app.federation import serverliste
    test = Ed25519PrivateKey.generate()
    monkeypatch.setenv("FED_WURZEL", _pub_b64(test))
    i1 = _liste(1)
    alt = {"inhalt": i1, "sig": base64.b64encode(test.sign(i1.encode())).decode()}
    assert serverliste.modus() == "uebergang"
    assert serverliste.pruefen(alt) is not None                      # VOR_LIVEGANG: alte Einzelsignatur gilt noch
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", False)
    assert serverliste.pruefen(alt) is None                          # nach dem Livegang nicht mehr
    assert serverliste.modus() == "2-von-3"
    # nach dem Livegang auch keine Wurzeln mehr aus der .env
    monkeypatch.setattr(serverliste, "WURZELN", ())
    monkeypatch.setenv("FED_WURZELN", ",".join(_pub_b64(k) for k in drei))
    assert serverliste.wurzeln() == () and not serverliste.konfiguriert()
    monkeypatch.setattr(serverliste, "VOR_LIVEGANG", True)
    assert len(serverliste.wurzeln()) == 3


def test_werkzeug_wurzel_drei_teilsignieren_zusammenfuehren(drei, tmp_path, monkeypatch):
    from app.federation import serverliste
    sl = _modul("sl_wurzel", "serverliste.py")
    with pytest.raises(SystemExit):
        sl.wurzel_drei(str(ROOT / "server" / "tmp-wurzel-test"))                  # im Repo: Abbruch
    assert not (ROOT / "server" / "tmp-wurzel-test").exists()
    sl.wurzel_drei(str(tmp_path / "w"))
    pems = sorted((tmp_path / "w").glob("wurzel-*.pem"))
    assert len(pems) == 3 and all(oct(p.stat().st_mode)[-3:] == "600" for p in pems)
    with pytest.raises(SystemExit):
        sl.wurzel_drei(str(tmp_path / "w"))                                         # nie ueberschreiben
    erzeugt = [sl._pub(serialization.load_pem_private_key(p.read_bytes(), None)) for p in pems]
    monkeypatch.setattr(serverliste, "WURZELN", tuple(erzeugt))
    roh = tmp_path / "roh.json"
    roh.write_text(json.dumps({"inhalt": _liste(5)}))
    sl.teilsignieren(str(roh), [str(pems[0])], str(tmp_path / "a.json"))
    sl.teilsignieren(str(roh), [str(pems[2])], str(tmp_path / "b.json"))
    a = json.loads((tmp_path / "a.json").read_text())
    assert serverliste.pruefen(a) is None                                           # eine Teilsignatur reicht nicht
    sl.zusammenfuehren([str(tmp_path / "a.json"), str(tmp_path / "b.json")], str(tmp_path / "c.json"))
    c = json.loads((tmp_path / "c.json").read_text())
    assert len(c["sigs"]) == 2 and serverliste.pruefen(c)["v"] == 5
    # anderer Inhalt: zusammenfuehren bricht ab
    anders = tmp_path / "d.json"
    anders.write_text(json.dumps({"inhalt": _liste(6), "sigs": []}))
    with pytest.raises(SystemExit):
        sl.zusammenfuehren([str(tmp_path / "a.json"), str(anders)], str(tmp_path / "e.json"))


def test_paketliste_zwei_von_drei_und_paket_pruefen(client, fed, drei, tmp_path, monkeypatch):
    """Paket-Freigabe (seit 02.12.2026 Arbeitsschluessel): die Wurzel (zwei Schluessel) setzt ihn in der Liste ein, die
    Paketliste signiert er; paket-pruefen.py prueft die Liste 2-von-3 und die Paketliste gegen den Arbeitsschluessel."""
    from app.federation import kanon, serverliste
    k1, k2, k3 = drei
    sl = _modul("sl_wurzel2", "serverliste.py")
    arbeit = Ed25519PrivateKey.generate()
    alt = tmp_path / "alt.json"
    i = kanon.jcs({"v": 800, "ausgestellt": "2026-12-02T10:00:00Z", "kanon": "jcs1", "server": [], "gesperrt": [],
                   "arbeit": [{"key": _pub_b64(arbeit), "zweck": ["pakete"]}]})
    alt.write_text(json.dumps({"inhalt": i, "sigs": _sigs(i, k1, k3)}))
    assert serverliste.uebernehmen(json.loads(alt.read_text()))
    zipf = tmp_path / "knoten.zip"
    zipf.write_bytes(b"PK\x03\x04 paket 2v3")
    neu = tmp_path / "neu.json"
    sl.paket_freigeben(str(alt), str(zipf), "abc1234", "https://example.org/k.zip", str(neu), _pem(tmp_path, "a.pem", arbeit))
    p = json.loads(neu.read_text())
    assert "sig" not in p and len(p["sigs"]) == 1
    assert serverliste.einspielen(p) == "pakete" and serverliste.pakete() is not None
    j = client.get("/fed/v1/pakete").json()
    s = client.get("/fed/v1/serverliste").json()
    pp = _modul("pp_wurzel", "paket-pruefen.py")
    import urllib.request

    class _R:
        def __init__(self, b): self.b = b
        def read(self): return self.b
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda url, timeout=0: _R(json.dumps(s if url.endswith("/serverliste") else j).encode()))
    drei_pub = [x for k in drei for x in ("--wurzel", _pub_b64(k))]
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://n.test", *drei_pub])
    assert pp.main() == 0
    andere = [x for _ in range(3) for x in ("--wurzel", _pub_b64(Ed25519PrivateKey.generate()))]
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://n.test", *andere])
    assert pp.main() == 1
    # nur EIN Wurzelschluessel bei 2-von-3-Liste: keine Einzelsignatur da -> abgelehnt
    monkeypatch.setattr(sys, "argv", ["x", str(zipf), "--knoten", "https://n.test", "--wurzel", _pub_b64(k1)])
    assert pp.main() == 1
    serverliste._pfad().unlink(missing_ok=True)
    serverliste._dok_pfad("pakete").unlink(missing_ok=True)
    serverliste._DOK_CACHE.clear()


# ------------------------------------------------------------------ Manifest
def _admin(client, mail):
    from app import models
    from app.db import SessionLocal
    uid, h = _konto(client, mail, mail.split("@")[0])
    db = SessionLocal()
    db.get(models.User, uid).is_admin = True
    db.commit()
    db.close()
    return uid, h


GUT = {"betreiber_name": "Testbetrieb", "kontakt_datenschutz": "datenschutz@beispiel.test", "rechtsraum": "DE",
       "hosting_land": "DE", "stufen": [1, 2], "avv_bereit": False}


def test_manifest_signiert_regeln_und_annahme(client, fed):
    from app.federation import konfig, manifest
    _uid, h = _admin(client, "manifest-admin@b.de")
    assert client.get("/fed/v1/manifest").status_code == 404
    assert client.get("/fed/v1/info").json()["manifest"] is None
    # Nicht-EU ohne Grundlage: abgelehnt; Stufe 3 ohne AVV-Bereitschaft: abgelehnt
    r = client.put("/api/fed/admin/manifest", headers=h, json={"wert": {**GUT, "hosting_land": "US"}})
    assert r.status_code == 400 and "EU/EWR" in r.json()["detail"]
    assert client.put("/api/fed/admin/manifest", headers=h, json={"wert": {**GUT, "stufen": [1, 2, 3]}}).status_code == 400
    assert client.put("/api/fed/admin/manifest", headers=h, json={"wert": {**GUT, "rechtsraum": "Deutschland"}}).status_code == 400
    r = client.put("/api/fed/admin/manifest", headers=h,
                   json={"wert": {**GUT, "hosting_land": "ch", "drittland_grundlage": "angemessenheit"}})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["signiert"]["hosting_land"] == "CH" and d["signiert"]["eu_ewr"] is False
    assert d["signiert"]["drittland"]["grundlage"] == "angemessenheit" and d["fehlt"] == ["vereinbarung"]
    paket = client.get("/fed/v1/manifest").json()
    assert client.get("/fed/v1/info").json()["manifest"] == manifest.hash_von(paket)
    eigen = konfig.oeffentlich_b64()
    assert manifest.pruefen(paket, eigen, "hier.test")["betreiber"]["name"] == "Testbetrieb"
    assert manifest.pruefen(paket, _pub_b64(fed["key"]), "hier.test") is None               # falscher Schluessel
    assert manifest.pruefen(paket, eigen, "andere.test") is None                          # falsche Instanz
    falsch = {**paket, "inhalt": paket["inhalt"].replace('"CH"', '"DE"')}
    assert manifest.pruefen(falsch, eigen, "hier.test") is None                           # veraendert
    # Annahme: nur aktuelle Fassung mit passendem Text-Hash
    v = d["vereinbarung"]
    assert v["fassung"] == manifest.VEREINBARUNG_FASSUNG and "nv-3" in v["de"] and "nv-3" in v["en"]
    assert client.post("/api/fed/admin/manifest/annehmen", headers=h, json={"fassung": v["fassung"], "sha256": "0" * 64}).status_code == 400
    r = client.post("/api/fed/admin/manifest/annehmen", headers=h, json={"fassung": v["fassung"], "sha256": v["sha256"]})
    assert r.status_code == 200 and r.json()["fehlt"] == []
    neu = client.get("/fed/v1/manifest").json()
    assert json.loads(neu["inhalt"])["vereinbarung"]["fassung"] == "nv-3" and manifest.hash_von(neu) != manifest.hash_von(paket)
    # Speichern behaelt die Annahme; zurueck in die EU loescht die Drittland-Angabe
    r = client.put("/api/fed/admin/manifest", headers=h, json={"wert": {**GUT, "drittland_grundlage": "andere"}})
    assert r.json()["fehlt"] == [] and r.json()["signiert"]["drittland"] is None
    # nur Admins
    _u, h2 = _konto(client, "manifest-kein-admin@b.de", "keinadmin")
    assert client.get("/api/fed/admin/manifest", headers=h2).status_code == 403


def test_partner_manifest_holen_drittland_hinweis_und_serverliste(client, fed, drei, monkeypatch, tmp_path):
    """Partner-Manifest: mit SEINEM Schluessel geprueft, Fahrer sehen „ausserhalb der EU"; Serverliste referenziert den Hash."""
    from datetime import datetime, timezone
    from app.federation import kanon, manifest, serverliste
    db, p = fed["db"], fed["partner"]
    m = {**GUT, "hosting_land": "US", "rechtsraum": "US", "drittland_grundlage": "standardvertragsklauseln"}
    inhalt = kanon.jcs(manifest.inhalt_bauen(m, datetime(2026, 12, 2, tzinfo=timezone.utc), PARTNER, p.schluessel))
    gut = {"inhalt": inhalt, "sig": base64.b64encode(fed["key"].sign(inhalt.encode())).decode()}
    h = manifest.hash_von(gut)
    import httpx

    class _A:
        def __init__(self, j): self.status_code, self.content, self._j = 200, json.dumps(j).encode(), j
        def json(self): return self._j
    falsch = {"inhalt": inhalt, "sig": base64.b64encode(Ed25519PrivateKey.generate().sign(inhalt.encode())).decode()}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _A(falsch))
    assert manifest.holen(db, p, h) is False and p.manifest_json is None                  # fremd signiert: nicht uebernommen
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _A(gut))
    assert manifest.holen(db, p, h) is True and manifest.holen(db, p, h) is False         # zweites Mal: gleicher Stand
    _u, hh = _konto(client, "manifest-fahrer@b.de", "fahrer")
    e = client.get("/api/fed/empfaenger", headers=hh).json()
    assert [x["instanz"] for x in e["drittland"]] == [PARTNER] and e["drittland"][0]["hosting_land"] == "US"
    # Werkzeug: Server mit Manifest in die Liste, Hash/Land landen im Eintrag
    k1, k2, _k3 = drei
    sl = _modul("sl_wurzel3", "serverliste.py")
    alt = tmp_path / "alt.json"
    i = _liste(900)
    alt.write_text(json.dumps({"inhalt": i, "sigs": _sigs(i, k1, k2)}))
    mf = tmp_path / "m.json"
    mf.write_text(json.dumps(gut))
    neu = tmp_path / "neu.json"
    sl.server_eintragen(str(alt), PARTNER, "https://partner.test", p.schluessel, None, str(neu),
                        [_pem(tmp_path, "1.pem", k1), _pem(tmp_path, "2.pem", k2)], manifest_datei=str(mf))
    assert serverliste.uebernehmen(json.loads(neu.read_text()))
    ein = serverliste.eintrag_von(PARTNER)
    assert ein["manifest"] == h and ein["eu"] is False and ein["region"] == "US" and ein["drittland"] == "standardvertragsklauseln"
    assert ein["betreiber"] == "Testbetrieb" and manifest.liste_stimmt(PARTNER, h) is True
    assert manifest.liste_stimmt(PARTNER, "f" * 64) is False
    # falscher Schluessel fuer das Manifest: Werkzeug bricht ab
    with pytest.raises(SystemExit):
        sl.server_eintragen(str(alt), PARTNER, "https://partner.test", _pub_b64(Ed25519PrivateKey.generate()), None,
                            str(tmp_path / "x.json"), [_pem(tmp_path, "1.pem", k1), _pem(tmp_path, "2.pem", k2)],
                            manifest_datei=str(mf))
    # ohne Partner-Manifest kennt der Knoten das Land weiter aus der signierten Liste
    p.manifest_json = None
    db.commit()
    la = manifest.land(db, PARTNER, p)
    assert la["quelle"] == "serverliste" and la["hosting_land"] == "US" and la["eu"] is False
    serverliste._pfad().unlink(missing_ok=True)


def test_netzvereinbarung_fassung_in_beiden_texten():
    from app.federation import manifest
    for sp in ("de", "en"):
        t = manifest.vereinbarung_text(sp)
        assert manifest.VEREINBARUNG_FASSUNG in t.splitlines()[0]
        assert "rechtlich" not in t.lower() and "legal review" not in t.lower()      # keine Pruef-Marken
    assert len(manifest.vereinbarung_sha256()) == 64
